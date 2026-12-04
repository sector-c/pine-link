"""Persistent discovery hub; no automatic guest installation."""
import argparse
import configparser
import math
import os
from pathlib import Path
import sys
import threading
import time

from protocol_registry import scan
from .config import DEFAULT_CONFIG, read_settings
from .manager import HubManager
from .reader_paths import default_reader_state_dir, parse_reader_card_selections
from .console import ShutdownController, WindowsKeys


from platforms import get_backend

_windows_keys = WindowsKeys()


def _gt3_startup_module(parser):
    """Import the legacy GT3 HostFS startup adapter or stop with a clear error.

    adapters.gt3.startup still imports names (GAME_CRC, GAME_SERIAL, PATCH_TEXT,
    check_original_irx, LoaderRejected) that research.gt3.data_only_iop_loader
    no longer exports, so this route crashed with ImportError at startup.
    """
    try:
        import adapters.gt3.startup as startup
    except ImportError as exc:
        parser.error('GT3 HostFS startup route is unavailable (adapters.gt3.startup is out of '
                     'sync with research.gt3.data_only_iop_loader: ' + str(exc) + '). '
                     'Use: pine_link.py --gt3 --adapter native-allocator-test')
    return startup

def reset_key():
    if sys.platform == 'win32':
        return 'r' in _windows_keys.poll()
    return get_backend().reset_key()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('endpoints', nargs='*', help='legacy explicit endpoints (up to eight)')
    slots = parser.add_mutually_exclusive_group()
    slots.add_argument('--slot', type=int, metavar='A1', help='base port for eight consecutive slots (default 7651)')
    slots.add_argument('--slots', nargs='+', metavar='PORT', help='explicit ordered ports or Unix sockets (up to eight)')
    parser.add_argument('--config', type=Path)
    parser.add_argument('--protocol-dir', type=Path)
    parser.add_argument('--scan-interval', type=float)
    parser.add_argument('--retry-initial', type=float)
    parser.add_argument('--retry-max', type=float)
    parser.add_argument('--protocol-grace', type=float, help='seconds to retain an empty protocol lock')
    cobra = parser.add_mutually_exclusive_group()
    cobra.add_argument('--windows-normal', action='store_true',
                       help='normal Windows Start.cmd hub with Cobra readers, prints and EX link')
    cobra.add_argument('--cobra-auto', dest='cobra_auto', action='store_true', default=None)
    cobra.add_argument('--cobra-observe-only', dest='cobra_auto', action='store_false')
    cobra.add_argument('--cobra-windows-qualification', action='store_true',
                       help='explicit experimental Windows EX direct hub session')
    parser.add_argument('--confirm-disposable', action='store_true',
                        help='explicit consent for disposable Windows Cobra or reader qualification')
    parser.add_argument('--gt3-direct-observe', action='store_true',
                        help='read-only monitoring of independently running original GT3 (Linux)')
    parser.add_argument('--reader-auto', action='store_true',
                        help='opt in to protocol-permitted Cobra EX/JP C1231LR readers (Linux or Windows)')
    parser.add_argument('--reader-exe', type=Path,
                        help='optional legacy external reader executable (built-in Python model is default)')
    parser.add_argument('--reader-state-dir', type=Path,
                        help='persistent per-slot virtual-card storage directory')
    parser.add_argument('--reader-insert-mode', choices=('ui', 'manual', 'automatic'), default=None,
                        help='Cobra insertion: shoot YES (EX/JP), explicit card-insert, or automatic behavior')
    parser.add_argument('--reader-trace-cards', action='store_true',
                        help='test-only safe tracing of Cobra card commands and R/P/S states')
    parser.add_argument('--reader-capture-prints', action='store_true',
                        help='capture completed 0x7C print data with each virtual card')
    parser.add_argument('--reader-font-source', choices=('auto','hardware','pack','fallback'), default=None,
                        help='renderer font source: auto=ROM dumps, then pack, then BIZ fallback')
    parser.add_argument('--reader-cooldown', type=float, default=3.0,
                        help='seconds after detach before trying a new guest generation (default: 3)')
    parser.add_argument('--reader-card', action='append', default=[], metavar='SLOT:CARD',
                        help='select blank or a numbered player card for one cabinet; repeat per slot')
    parser.add_argument('--gt3-game-workspace', type=Path,
                        help='per-slot GT3 game data directory for experimental boot staging')
    parser.add_argument('--gt3-prepare-iso', type=Path,
                        help='one-time original GT3 ISO staging before game boot (research-only)')
    parser.add_argument('--gt3-profile-source', type=Path,
                        help='existing PCSX2 settings/BIOS source; copy into private per-game profile')
    parser.add_argument('--gt3-prepare-slot', type=int, default=1,
                        help='GT3 workspace logical slot A1..A8 (default A1)')
    parser.add_argument('--gt3-prepare-experimental', action='store_true',
                        help='explicit consent to original-module HostFS staging, NOT multiplayer')
    parser.add_argument('--gt3-startup-observe', action='store_true',
                        help='monitor both GT3 startup orders; never enables guest writes')
    parser.add_argument('--seconds', type=float, help='optional bounded run')
    parser.add_argument('--check-config', action='store_true', help='show resolved hub configuration without IPC')
    args = parser.parse_args(argv)
    if args.windows_normal:
        if sys.platform != 'win32':
            parser.error('normal Windows startup requires native Windows')
        if args.cobra_windows_qualification:
            parser.error('use normal Windows startup or explicit qualification, not both')
        # Select the existing combined path; no new writer or PINE client.
        args.cobra_windows_qualification = True
        args.cobra_auto = False  # Linux-only INI opt-in must not leak into Windows.
        args.reader_auto = True
        args.reader_capture_prints = True
        args.reader_trace_cards = True
    if args.gt3_prepare_iso is not None or args.gt3_startup_observe or args.gt3_profile_source is not None:
        if args.gt3_game_workspace is None:
            parser.error('GT3 boot staging/observation requires --gt3-game-workspace')
        if sys.platform != 'linux':
            parser.error('experimental GT3 HostFS startup integration is Linux-only')
    if args.gt3_prepare_iso is not None and not args.gt3_prepare_experimental:
        parser.error('GT3 original-loader staging requires --gt3-prepare-experimental')
    if args.gt3_prepare_experimental and args.gt3_prepare_iso is None:
        parser.error('--gt3-prepare-experimental requires --gt3-prepare-iso')
    if args.gt3_prepare_slot not in range(1,9):
        parser.error('--gt3-prepare-slot must be in 1..8')
    if args.seconds is not None and (not math.isfinite(args.seconds) or args.seconds <= 0):
        parser.error('positive finite runtime required')
    if args.gt3_direct_observe and sys.platform != 'linux':
        parser.error('--gt3-direct-observe requires Linux Unix PINE transport')
    if args.reader_auto:
        if sys.platform not in ('linux','win32'):
            parser.error('--reader-auto requires Linux or Windows')
        if sys.platform == 'win32' and not (args.confirm_disposable or args.windows_normal):
            parser.error('experimental Windows reader requires --confirm-disposable')
        if args.cobra_windows_qualification and args.reader_exe is not None:
            parser.error('combined Windows Cobra qualification requires the built-in reader')
        if args.cobra_auto and sys.platform != 'linux':
            parser.error('dual-reader Cobra multiplayer is Linux-only experimental')
        if args.reader_insert_mode in ('ui', 'manual') and args.reader_exe is not None:
            parser.error('UI/manual card insertion requires bundled reader; omit --reader-exe or choose automatic')
        if args.reader_trace_cards and args.reader_exe is not None:
            parser.error('--reader-trace-cards requires the bundled reader')
        if args.reader_font_source is not None and args.reader_exe is not None:
            parser.error('--reader-font-source requires the bundled reader')
        if args.reader_capture_prints and args.reader_exe is not None:
            parser.error('--reader-capture-prints requires the bundled reader (omit --reader-exe)')
        if args.reader_card and args.reader_exe is not None:
            parser.error('--reader-card requires the bundled reader (omit --reader-exe)')
        if not math.isfinite(args.reader_cooldown) or not 0 <= args.reader_cooldown <= 60:
            parser.error('--reader-cooldown must be finite 0..60')
    elif args.reader_exe is not None or args.reader_state_dir is not None or args.reader_cooldown != 3.0 or args.reader_capture_prints or args.reader_trace_cards or args.reader_card or args.reader_insert_mode is not None or args.reader_font_source is not None:
        parser.error('reader options require --reader-auto')
    if args.cobra_windows_qualification:
        if sys.platform != 'win32':
            parser.error('Cobra Windows qualification requires native Windows')
        if not (args.confirm_disposable or args.windows_normal):
            parser.error('Windows qualification requires --confirm-disposable')
        if args.seconds is not None and not 1 <= args.seconds <= 1800:
            parser.error('bounded Windows qualification requires --seconds 1..1800')
    elif args.confirm_disposable and not (args.reader_auto and sys.platform == 'win32'):
        parser.error('--confirm-disposable is only for Windows Cobra or reader qualification')
    if args.endpoints and (args.slot is not None or args.slots is not None):
        parser.error('positional endpoints cannot be combined with --slot or --slots')
    windows_store = None
    try:
        settings = read_settings(args.config or DEFAULT_CONFIG,
                                 endpoints=args.slots if args.slots is not None else args.endpoints,
                                 base_slot=args.slot,
                                 interval=args.scan_interval, retry_initial=args.retry_initial,
                                 retry_max=args.retry_max, protocol_dir=args.protocol_dir,
                                 required=args.config is not None, protocol_grace=args.protocol_grace,
                                 cobra_auto=args.cobra_auto)
        selected_cards = parse_reader_card_selections(args.reader_card, settings.slot_ids)
        if args.check_config:
            print(settings)
            return 0
        if args.gt3_prepare_iso is not None:
            prepare_slot = _gt3_startup_module(parser).prepare_slot
            try:
                prepared_gt3 = prepare_slot(args.gt3_prepare_iso, args.gt3_game_workspace,
                                            args.gt3_prepare_slot, confirm_disposable=True)
            except (OSError, ValueError) as exc:
                parser.error(str(exc))
            print('GT3 PREPARED:', prepared_gt3.directory,
                  'original IOP module only; multiplayer adapter not installed', flush=True)
            print('GT3 PRIVATE ISO:', prepared_gt3.iso, flush=True)
            print('GT3 PATCH:', prepared_gt3.patch, flush=True)
            args.gt3_startup_observe = True
        if args.gt3_profile_source is not None:
            _startup = _gt3_startup_module(parser)
            inspect_slot = _startup.inspect_slot
            prepare_private_pcsx2_profile = _startup.prepare_private_pcsx2_profile
            try:
                target = inspect_slot(args.gt3_game_workspace, args.gt3_prepare_slot)
                index = settings.slot_ids.index(args.gt3_prepare_slot)
                port = int(settings.endpoints[index])
                home = prepare_private_pcsx2_profile(target, args.gt3_profile_source,
                                                       pine_port=port)
            except (OSError, ValueError, IndexError, TypeError) as exc:
                parser.error('cannot create isolated GT3 PCSX2 profile: ' + str(exc))
            print('GT3 PRIVATE PROFILE:', home,
                  '(Linux XDG_CONFIG_HOME; original PCSX2 profile unchanged)',flush=True)
            args.gt3_startup_observe = True
        if args.reader_auto and (settings.cobra_auto or args.cobra_windows_qualification):
            if (args.reader_exe is not None or
                    (settings.cobra_auto and sys.platform != 'linux')):
                parser.error('combined Cobra link and readers require supported platform and built-in reader')
            # Normal discovery may scan eight slots; the existing cohort
            # admission still requires exactly two selected matching guests.
            if not args.windows_normal and len(settings.endpoints) != 2:
                parser.error('combined Cobra link and readers require exactly two PINE endpoints')
        if args.cobra_windows_qualification:
            from adapters.cobra.windows_session import WindowsStore
            windows_store = WindowsStore(Path(os.environ['LOCALAPPDATA']))
        hub = HubManager(settings.endpoints, interval=settings.interval,
                         retry_initial=settings.retry_initial, retry_max=settings.retry_max,
                         registry_provider=lambda: scan(settings.protocol_dir),
                         slot_ids=settings.slot_ids, protocol_grace=settings.protocol_grace,
                         windows_cobra_qualification=args.cobra_windows_qualification,
                          reader_qualification=args.reader_auto, beta=args.windows_normal)
    except (ValueError, OSError, KeyError, configparser.Error) as exc:
        parser.error(str(exc))
    from .legacy_auto import RetailPairAdmission
    retail_admission = RetailPairAdmission(hub, lambda: scan(settings.protocol_dir),
                                           deadline=(time.monotonic() + args.seconds
                                                     if args.seconds is not None else float('inf')))
    admission = None
    if (windows_store is not None and not args.reader_auto) or (settings.cobra_auto and not args.reader_auto):
        from .cobra_direct import DirectCobraAdmission
        admission = DirectCobraAdmission(hub, windows_store=windows_store)
    reader_auto = None
    if args.reader_auto and not args.check_config:
        from .reader_auto import ReaderAuto
        try:
            reader_auto = ReaderAuto(args.reader_exe,
                                     args.reader_state_dir if args.reader_state_dir is not None
                                     else default_reader_state_dir(),
                                     cooldown=args.reader_cooldown, hub=hub,
                                      permission_provider=lambda: scan(settings.protocol_dir),
                                      print_capture=args.reader_capture_prints,
                                      font_source=args.reader_font_source,
                                      selected_cards=selected_cards,
                                      trace_cards=args.reader_trace_cards,
                                       insert_mode=(args.reader_insert_mode or
                                                    ('automatic' if args.reader_exe is not None else 'ui')))
        except (OSError, ValueError) as exc:
            hub.close()
            parser.error(str(exc))
    combined = None
    if args.reader_auto and (settings.cobra_auto or args.cobra_windows_qualification):
        from .cobra_reader_pair import CobraReaderPairAdmission
        combined = CobraReaderPairAdmission(hub, reader_auto, windows_store=windows_store)
    gt3_observer = None
    if args.gt3_direct_observe:
        from adapters.gt3.observer import DirectGt3Observer
        gt3_observer = DirectGt3Observer(hub)
    gt3_startup = None
    if args.gt3_startup_observe:
        Gt3StartupSupervisor = _gt3_startup_module(parser).Gt3StartupSupervisor
        gt3_startup = Gt3StartupSupervisor(hub, args.gt3_game_workspace, settings.slot_ids)
    shutdown = threading.Event()
    try:
        with ShutdownController(shutdown):
            try:
                if args.windows_normal:
                    print('Windows automatic detection beta: TC2/TC3/SS2, Cobra, RRV. '
                          'GT3 requires owned managed startup; arcade TC3/TC4 are diagnostic only.', flush=True)
                    print('COBRA: use independent disposable cabinet profiles; cold-boot after starting PiNE.LINK. '
                          'Do not reset/load savestates or run competing PINE clients. '
                          'Fully close both emulators before another linked session.', flush=True)
                print('PiNE.LINK automatic hub (' + ('experimental Cobra link+two readers' if combined else 'experimental Cobra auto enabled' if admission else 'retail auto / arcade discovery') + ')', flush=True)
                for node in hub.snapshot():
                    print('ENDPOINT', node.slot, node.endpoint, node.lifecycle, flush=True)
                if sys.stdin.isatty():
                    print('Reset protocol: press R' + get_backend().reset_hint(), flush=True)
                def report(events):
                    for event in events:
                        print(event.kind.upper(), event.endpoint, event.session or '', event.detail, flush=True)
                    if not hub.closed and reset_key():
                        hub.request_protocol_reset()
                    elif not hub.closed and not shutdown.is_set() and time.monotonic() < deadline:
                        retail_admission.advance()
                        # Readers start before the direct Cobra role admission.
                        # They retain their already-pinned PINE sockets when
                        # both authenticated leases become one relay cohort.
                        if reader_auto:
                            reader_auto.advance(hub.snapshot(), hub.protocol_snapshot())
                        if combined:
                            combined.advance()
                        if admission:
                            admission.advance()
                        if gt3_observer:
                            for row in gt3_observer.advance():
                                print('GT3 DIRECT', row.slot, row.endpoint, row.state, row.detail,
                                      '(read-only; installation disabled)', flush=True)
                        if gt3_startup:
                            for row in gt3_startup.advance():
                                print('GT3 STARTUP', row.slot, row.state,
                                      row.detail, '(no automatic guest writes)', flush=True)
                deadline = time.monotonic() + args.seconds if args.seconds is not None else float('inf')
                return hub.run(shutdown, deadline, report)
            finally:
                if gt3_startup:
                    gt3_startup.close()
                try:
                    if reader_auto:
                        reader_auto.close()
                finally:
                    hub.close()
    finally:
        # Also cover handler installation failure.
        hub.close()


if __name__ == '__main__':
    raise SystemExit(main())
