"""Read-only, owned Windows GT3 USA 1.10 startup qualification.

This is deliberately NOT a writable GT3 installer. It proves private profile,
Job Object and TCP connection ownership plus original-code/initial-state
observations before any later Windows native-adapter qualification.
"""
import argparse
import configparser
import json
from pathlib import Path
import sys
import time

from pine_go import Pine
from platforms.windows_cohort import QualificationCohort, CohortWindowsBackend
from platforms.windows_launch import prepare_launches
from platforms.windows_paths import scan_tree
from research.gt3.observe_stock import EXPECTED_IDENTITY, SIGNATURES, WATCHES

_INFO = b'\x0c\x0d\x0e\x0f'
_FORBIDDEN = ('EnableCheats', 'EnablePatches', 'EnableWidescreenPatches',
              'EnableNoInterlacingPatches', 'SaveStateOnShutdown')


def gt3_launch_plans(executable, pairs, *, automatic_ports=False):
    """Read-only exact-profile preflight for a fixed Windows GT3 cohort."""
    if automatic_ports:
        raise ValueError('Windows GT3 requires fixed, independently configured PINE ports')
    plans = prepare_launches(executable, pairs)
    if 'pcsx2x6' in Path(plans[0].argv[0]).name.casefold():
        raise ValueError('GT3 qualification requires retail PCSX2, not PCSX2x6')
    for plan in plans:
        if plan.data_root is not None or Path(plan.argv[-1]).suffix.casefold() != '.iso':
            raise ValueError('Windows GT3 accepts only original retail ISO media')
        cfg = configparser.ConfigParser(interpolation=None, strict=True)
        cfg.optionxform = str
        with (plan.profile/'inis'/'PCSX2.ini').open(encoding='utf-8-sig') as handle:
            cfg.read_file(handle)
        for key in _FORBIDDEN:
            if not cfg.has_option('EmuCore', key) or cfg.getboolean('EmuCore', key):
                raise ValueError(f'explicitly disabled GT3 setting required: {key}')
        if cfg.getboolean('UI', 'StartPaused', fallback=False):
            raise ValueError('GT3 must initialize normally before emulator pause')
        for rel, is_dir, _ in scan_tree(plan.profile, ignore_root_lock=True):
            if (not is_dir and len(rel.parts) > 1 and
                    rel.parts[0].casefold() == 'gamesettings' and rel.suffix.casefold() == '.ini'):
                raise ValueError('GT3 per-game INI override requires separate qualification')
    return plans


class OwnedGt3Reader(Pine):
    """Pinned, observed, read-only PINE connection to an owned Windows job."""
    def __init__(self, process, backend):
        super().__init__(str(process.port), backend=backend)
        self.process = process
        self._verified_epoch = None

    def open_verified(self):
        if self._verified_epoch is not None:
            raise RuntimeError('GT3 PINE reader is single use')
        with self._lock:
            self._connect()
        try:
            epoch, identity, owned = self.connection_process_snapshot()
            if identity != self.process.identity or owned is not True or self.process.poll() is not None:
                raise RuntimeError('GT3 TCP peer is not the original owned emulator process')
            self.pin_connection(epoch)
            self._verified_epoch = epoch
            self.check()
        except BaseException:
            self.close()
            raise

    def check(self):
        if (self._verified_epoch is None or self.process.poll() is not None or
                self.connection_process_snapshot() !=
                (self._verified_epoch, self.process.identity, True) or
                not self.connection_is_pinned(self._verified_epoch)):
            raise RuntimeError('GT3 Windows PINE process/connection ownership lost')

    def call(self, command):
        if not (command == _INFO or
                (command and len(command) % 5 == 0 and
                 all(command[i] == 2 for i in range(0, len(command), 5)))):
            raise RuntimeError('Windows GT3 preflight refuses all guest writes')
        self.check()
        return super().call(command)


def verify_paused_unconnected_gt3(reader):
    """Conservative observations, not proof of guest thread/JIT quiescence."""
    if reader.info() != (EXPECTED_IDENTITY, 1):
        raise RuntimeError('exact original GT3 USA 1.10 paused identity required')
    addresses = tuple(address for address, _ in SIGNATURES)
    expected = tuple(word for _, word in SIGNATURES)
    if reader.words(addresses) != expected or reader.words(addresses) != expected:
        raise RuntimeError('original GT3 code signatures changed')
    watches = tuple(address for _, address in WATCHES)
    values = reader.words(watches)
    if values != reader.words(watches):
        raise RuntimeError('changing GT3 native watch state')
    state, driver, sequence, count, mask = values
    if state != 0 or driver == 0 or sequence != 0 or count != 0 or mask != 0:
        raise RuntimeError('GT3 must be initialized and not yet connected through i.LINK')
    if reader.info() != (EXPECTED_IDENTITY, 1) or reader.words(addresses) != expected:
        raise RuntimeError('GT3 revision or code changed during preflight')
    reader.check()
    return dict(zip((name for name, _ in WATCHES), values))


def run_windows_preflight(executable, iso, profiles, *, confirmed=False, timeout=90,
                          pause_confirmation=input, cohort_factory=QualificationCohort,
                          reader_factory=OwnedGt3Reader):
    """Launch, observe and dispose a fixed Windows cohort; NEVER write guest RAM."""
    if sys.platform != 'win32':
        raise RuntimeError('native Windows is required for owned GT3 qualification')
    if confirmed is not True:
        raise ValueError('explicit disposable profile/process confirmation required')
    if type(timeout) is not int or not 5 <= timeout <= 300:
        raise ValueError('startup timeout must be 5..300 seconds')
    profiles = tuple(Path(profile).absolute() for profile in profiles)
    iso = Path(iso).absolute()
    if not 2 <= len(profiles) <= 8 or len(set(profiles)) != len(profiles):
        raise ValueError('2..8 distinct private GT3 profiles required')
    executable = Path(executable).absolute()
    pairs = tuple((profile, iso) for profile in profiles)
    # Evaluate the same exact plan again inside start(), after locks are held.
    gt3_launch_plans(executable, pairs)
    cohort = cohort_factory(executable, pairs, preflight=gt3_launch_plans)
    readers = []
    try:
        cohort.start()
        deadline = time.monotonic() + timeout
        for plan in cohort.plans:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError('GT3 owned Windows listener readiness deadline expired')
            cohort.wait_ready(plan.port, timeout=remaining)
        pause_confirmation('Pause every GT3 VM with the emulator pause control BEFORE i.LINK Battle; press Enter to verify: ')
        backend = CohortWindowsBackend(cohort, strict_discovery=True)
        results = []
        for plan in cohort.plans:
            process = cohort.cabinet_process(plan.port)
            reader = reader_factory(process, backend)
            readers.append(reader)
            reader.open_verified()
            values = verify_paused_unconnected_gt3(reader)
            results.append({'port': plan.port, 'pid': process.pid,
                            'revision': '.'.join(EXPECTED_IDENTITY), 'native': values})
        for reader in readers:
            reader.check()
        return {'mode': 'windows-gt3-read-only', 'qualified_for_guest_writes': False,
                'endpoints': results}
    finally:
        reader_errors = []
        for reader in readers:
            try:
                reader.close()
            except BaseException as exc:
                reader_errors.append(exc)
        # Never let a socket-close failure skip job-tree disposal.
        # Preserve locks and fail closed if ANY job cannot be proven stopped.
        cohort.close()
        if reader_errors:
            raise RuntimeError('GT3 PINE reader closure unconfirmed') from reader_errors[0]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pcsx2', type=Path, required=True)
    parser.add_argument('--iso', type=Path, required=True)
    parser.add_argument('--profiles', type=Path, nargs='+', required=True)
    parser.add_argument('--confirm-disposable', action='store_true', required=True,
                        help='allow owned Windows jobs to be terminated on exit/failure')
    parser.add_argument('--startup-timeout', type=int, default=90)
    args = parser.parse_args(argv)
    try:
        report = run_windows_preflight(args.pcsx2, args.iso, args.profiles,
                    confirmed=args.confirm_disposable, timeout=args.startup_timeout)
        print(json.dumps(report, indent=2))
        return 0
    except KeyboardInterrupt:
        return 130
    except (OSError, RuntimeError, ValueError, TimeoutError) as exc:
        parser.exit(1, f'Windows GT3 read-only qualification failed: {exc}\n')


if __name__ == '__main__':
    raise SystemExit(main())
