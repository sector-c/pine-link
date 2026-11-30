"""Explicit owned Windows qualification of prepared portable Cobra cabinets."""
import argparse
import configparser
from dataclasses import dataclass
import json
import os
from pathlib import Path, PureWindowsPath
import sys
import threading
import time
import uuid

from cabinet_preflight import inspect, parse
from cabinet_prepare import checked, stamp, create_dir, digest, config, encoded, set_value
from cobra_sram import load_table, inspect as inspect_sram
from cobra_dongle import dongle_table


@dataclass(frozen=True)
class PortablePlan:
    argv: tuple
    profile: Path
    port: int
    data_root: Path


def local_component(value):
    if (not value or value in ('.', '..') or PureWindowsPath(value).anchor or
            any(c in value for c in '/\\:<>|?*"') or value[-1] in ' .'):
        raise ValueError('expected a local filename or directory component')
    return value


def read_metadata(group):
    return json.loads(checked(group/'pine_session.json').read_text(encoding='utf-8'))


def resolve_reference(base, reference):
    # Only the read-only CHD locator can traverse outside the group.
    # The normalized target is checked separately before opening.
    if not isinstance(reference, str) or not reference or '\x00' in reference:
        raise ValueError('invalid media reference')
    raw = Path(reference)
    if raw.anchor and not raw.is_absolute():
        raise ValueError('ambiguous media reference')
    if os.name != 'nt' and PureWindowsPath(reference).drive:
        raise ValueError('foreign drive path; supply --media on this computer')
    candidate = raw if raw.is_absolute() else base/raw
    return Path(os.path.abspath(candidate))


def media_records(metadata):
    if metadata.get('schema') == 2:
        return (metadata['media'],) * 2
    records = metadata['media']
    if not isinstance(records, list) or len(records) != 2 or any(
            r.get('storage') not in ('external', 'embedded') for r in records):
        raise ValueError('invalid per-cabinet media records')
    if len({r['storage'] for r in records}) != 1:
        raise ValueError('mixed embedded/external media records unsupported')
    if len({r['sha256'] for r in records}) != 1:
        raise ValueError('cabinet CHD SHA-256 mismatch')
    return tuple(records)


def media_overrides(override):
    if isinstance(override, (list, tuple)):
        if len(override) != 2:
            raise ValueError('two media overrides required')
        return tuple(override)
    return (override, override)


def media_target(group, record, pcb, override=None):
    if record.get('storage') == 'embedded':
        expected = group/f'pine_cabinet_pcb{pcb}/pine_game/pine_media.chd'
        if override is not None or record['reference'] != expected.relative_to(group).as_posix():
            raise ValueError('embedded CHD must use its own cabinet path without override')
        path = checked(expected)
    else:
        try:
            path = checked(override if override is not None else resolve_reference(group, record['reference']))
        except FileNotFoundError as exc:
            raise ValueError('CHD not found; supply --media with its new path') from exc
        if group in path.parents:
            raise ValueError('expected external CHD outside prepared group')
    if path.suffix.casefold() != '.chd':
        raise ValueError('CHD required')
    return path


def verify_media(group, metadata, override=None):
    if metadata.get('schema') not in (2, 3):
        if override is not None:
            raise ValueError('legacy group has no media digest; prepare a new group to use --media')
        return None
    if metadata['schema'] == 2 and isinstance(override, (tuple, list)):
        raise ValueError('schema-2 accepts one shared CHD override')
    results = []
    for pcb, (record, replacement) in enumerate(zip(media_records(metadata), media_overrides(override)), 1):
        path = media_target(group, record, pcb, replacement)
        before = stamp(path)
        if results and path == results[0][0] and before == results[0][1]:
            actual = results[0][2]
        else:
            with path.open('rb') as src:
                if src.read(8) != b'MComprHD':
                    raise ValueError('CHD header mismatch')
                src.seek(0)
                actual = digest(src).hex()
        if actual != record['sha256']:
            raise ValueError('CHD SHA-256 differs from prepared media')
        if stamp(path) != before:
            raise RuntimeError('CHD changed during verification')
        results.append((path, before, actual))
    return results[0] if metadata['schema'] == 2 else tuple(results)


def media_bindings(metadata, verified):
    return (verified, verified) if metadata['schema'] == 2 else verified


def launch_plans(group, cbrload=None, *, media_override=None, verified=None, bound=None):
    group = checked(group, True)
    if not group.name.startswith('pine_'):
        raise ValueError('prepared pine_ group required')
    metadata = read_metadata(group)
    revision = metadata.get('revision')
    rows = metadata.get('cabinets')
    if metadata.get('schema') not in (1, 2, 3) or revision not in ('jp', 'ex') or not isinstance(rows, list) or len(rows) != 2:
        raise ValueError('unsupported preparation metadata')
    schema = metadata['schema']
    if schema in (2, 3):
        verified = verified or verify_media(group, metadata, media_override)
        records = media_records(metadata)
        bindings = media_bindings(metadata, verified)
        for pcb, (record, binding, override) in enumerate(zip(records, bindings, media_overrides(media_override)), 1):
            selected, selected_stamp, media_hash = binding
            if (stamp(checked(selected)) != selected_stamp or media_hash != record['sha256'] or
                    selected != media_target(group, record, pcb, override)):
                raise ValueError('verified media binding changed')
    elif media_override is not None or bound is not None:
        raise ValueError('legacy group has no media digest; prepare a new group to use --media')
    table = load_table(checked(cbrload).read_bytes(), revision) if cbrload is not None else None
    plans, media, identities = [], [], set()
    for pcb, row in enumerate(rows, 1):
        root = checked(group/f'pine_cabinet_pcb{pcb}', True)
        relative_root = Path(f'pine_cabinet_pcb{pcb}')
        if row['pcb'] != pcb or Path(row['directory']) != (relative_root if schema in (2, 3) else root):
            raise ValueError('cabinet metadata does not match prepared path')
        name = f'pine_NM00021_pcb{pcb}.acgame'
        manifest = checked(root/name)
        if Path(row['manifest']) != (relative_root/name if schema in (2, 3) else manifest):
            raise ValueError('manifest metadata mismatch')
        exe = checked(root/local_component(Path(row['argv'][0]).name))
        if exe.suffix.casefold() != '.exe' or Path(row['argv'][0]) != (relative_root/exe.name if schema in (2, 3) else exe):
            raise ValueError('prepared executable metadata mismatch')
        marker = checked(root/'portable.ini', allow_empty=True)
        if marker.stat().st_size or (root/'portable.txt').exists() or (root/'portable.txt').is_symlink():
            raise ValueError('prepared portable data root changed')
        ini = checked(root/'inis'/'PCSX2.ini').read_text(encoding='utf-8-sig')
        game_text = manifest.read_text(encoding='utf-8-sig')
        state = inspect(ini, game_text, str(root), str(manifest), os.name == 'nt')
        cfg = parse(ini, {'Folders', 'MemoryCards', 'Filenames', 'EmuCore', 'UI', 'EmuCore/GS', 'DEV9/Hdd'})
        game = parse(game_text)
        expected = {'subdir': 'pine_game', 'elf': 'boot.elf', 'sram': f'pine_sram_pcb{pcb}.bin',
                    'dongle': f'pine_dongle_pcb{pcb}.ps2'}
        if any(game.get('data', k, fallback='') != v for k, v in expected.items()):
            raise ValueError('prepared private game paths changed')
        if game.get('data', 'media', fallback='').upper() != 'HDD':
            raise ValueError('expected Cobra HDD CHD')
        card = game.get('data', 'card', fallback='')
        if card not in ('', f'pine_card_pcb{pcb}.ps2'):
            raise ValueError('prepared private save card changed')
        if not cfg.has_section('Folders'):
            raise ValueError('prepared folders missing')
        for value in cfg['Folders'].values():
            local_component(value)
        if cfg.get('Folders', 'Bios', fallback='') != 'bios' or cfg.get('Folders', 'MemoryCards', fallback='') != 'memcards':
            raise ValueError('prepared BIOS or memory-card directory changed')
        local_component(cfg.get('Filenames', 'BIOS'))
        for key, value in cfg.items('MemoryCards'):
            if key.endswith('_filename') and value:
                local_component(value)
        if (cfg.getboolean('DEV9/Hdd', 'HddEnable', fallback=False) or
                cfg.getboolean('EmuCore', 'SaveStateOnShutdown', fallback=False) or
                any(cfg.get(section, key, fallback='') for section, key in
                    (('EmuCore', 'BlockDumpSaveDirectory'), ('EmuCore/GS', 'HWDumpDirectory'), ('EmuCore/GS', 'SWDumpDirectory')))):
            raise ValueError('unsupported writable emulator override')
        if not state['pine_enabled'] or state['start_paused'] or state['pine_slot'] != row['slot']:
            raise ValueError('prepared PINE or pause settings changed')
        for path in state['folders'].values():
            if root not in Path(path).parents:
                raise ValueError('external writable folder refused')
        for key, value in state['assets'].items():
            if key != 'chd' and root not in Path(value).parents:
                raise ValueError('external private asset refused')
        for key in ('elf', 'sram', 'dongle', 'bios', 'card'):
            if key not in state['assets'] and key == 'card':
                continue
            path = checked(state['assets'][key])
            identity = (path.stat().st_dev, path.stat().st_ino)
            if identity in identities:
                raise ValueError('duplicate private file identity')
            identities.add(identity)
        if cbrload is None:
            _, table = dongle_table(Path(state['assets']['dongle']).read_bytes(), revision)
        if inspect_sram(Path(state['assets']['sram']).read_bytes(), table) != pcb:
            raise ValueError('prepared cabinet SRAM role changed')
        settings_dir = Path(state['folders']['GameSettings'])
        if settings_dir.exists() and any(settings_dir.rglob('*.ini')):
            raise ValueError('per-game settings overrides require separate qualification')
        raw_media = game.get('data', 'mediasrc')
        if schema in (2, 3):
            # Compare the template's stored locator, even if the old drive is gone.
            if resolve_reference(root/'pine_game', raw_media) != resolve_reference(group, records[pcb-1]['reference']):
                raise ValueError('expected original external CHD locator')
            chd = bindings[pcb-1][0]
            if bound is not None:
                target = checked(bound[pcb-1])
                if target.parent != root or not target.name.startswith('pine_launch_') or target.suffix != '.acgame':
                    raise ValueError('invalid generated launch manifest')
                replacement = config(game_text)
                set_value(replacement, 'data', 'mediasrc', chd.as_posix())
                if target.read_bytes() != encoded(replacement):
                    raise ValueError('generated launch manifest changed')
                manifest = target
            elif media_override is None and checked(state['assets']['chd']) != chd:
                raise ValueError('expected original external CHD')
        else:
            chd = checked(state['assets']['chd'])
            if not Path(raw_media).is_absolute() or chd != Path(row['chd']) or group in chd.parents:
                raise ValueError('expected original external CHD')
        with chd.open('rb') as src:
            if chd.suffix.casefold() != '.chd' or src.read(8) != b'MComprHD':
                raise ValueError('CHD header mismatch')
        media.append(chd)
        plans.append(PortablePlan((str(exe), '-batch', '-nofullscreen', '--', str(manifest)), root, row['slot'], root))
    if plans[0].port == plans[1].port or (schema != 3 and not os.path.samefile(*media)):
        raise ValueError('distinct PINE slots and shared CHD required')
    return revision, tuple(plans)


def bind_manifests(plans, media):
    """New files only: keep original generated manifests and saved state intact."""
    token = uuid.uuid4().hex
    targets = []
    for plan, selected in zip(plans, media_overrides(media)):
        source = checked(plan.argv[-1])
        cfg = config(source.read_text(encoding='utf-8-sig'))
        set_value(cfg, 'data', 'mediasrc', selected.as_posix())
        target = plan.profile/f'pine_launch_{token}.acgame'
        payload = encoded(cfg)
        with target.open('xb') as out:
            out.write(payload)
            out.flush()
            os.fsync(out.fileno())
        if target.read_bytes() != payload:
            raise RuntimeError('generated launch manifest verification failed')
        targets.append(target)
    return tuple(targets)


def run_windows(group, cbrload, evidence, timeout, seconds, relay, media_override=None, *, ex_phase89=False):
    if sys.platform != 'win32':
        raise ValueError('native portable qualification requires Windows')
    if type(ex_phase89) is not bool or (ex_phase89 and not relay):
        raise ValueError('EX phase-89 requires explicit experimental relay confirmation')
    from platforms.windows_cohort import QualificationCohort, check_private_profile
    from platforms.windows_native import lock_profile
    from platforms.windows_paths import scan_tree
    from hub.console import ShutdownController
    from hub.cobra_qualification import read_only_check, relay_check
    from research.cobra_continuous_session import Startup
    from cabinet_ex_relay import make_relay
    from arcade_profiles import JP, EX

    group = checked(group, True)
    evidence = Path(evidence).absolute()
    checked(evidence.parent, True)
    if (not evidence.name.startswith('pine_') or evidence == group or group in evidence.parents or
            evidence in group.parents or evidence.exists() or evidence.is_symlink()):
        raise ValueError('new pine_ evidence directory outside prepared group required')
    check_private_profile(group)
    lease = lock_profile(group/'pine_group.lock')
    pending = group/'pine_run_pending.json'
    try:
        if pending.exists() or pending.is_symlink():
            raise RuntimeError('previous run not confirmed disposed; do not relaunch this group')
        metadata = read_metadata(group)
        verified = verify_media(group, metadata, media_override)
        revision, plans = launch_plans(group, cbrload, media_override=media_override, verified=verified)
        bound = None
        if verified is not None:
            for plan in plans:
                check_private_profile(plan.profile)
            bound = bind_manifests(plans, tuple(b[0] for b in media_bindings(metadata, verified)))
            revision, plans = launch_plans(group, cbrload, media_override=media_override, verified=verified, bound=bound)
        expected = JP if revision == 'jp' else EX
        # Resolve policy before starting any owned emulator; JP fails closed.
        selected_relay = make_relay(revision, phase89=ex_phase89) if relay else None
        def preflight(_executable, _pairs):
            current_revision, current = launch_plans(group, cbrload, media_override=media_override, verified=verified, bound=bound)
            if current_revision != revision or current != plans:
                raise RuntimeError('portable launch plan changed')
            for plan in current:
                scan_tree(plan.profile, ignore_root_lock=True)
            return current
        envs = {}
        for plan in plans:
            check_private_profile(plan.profile)
            private = plan.profile/'pine_runtime'
            private.mkdir(exist_ok=True)
            checked(private, True)
            env = dict(os.environ)
            for key in ('TEMP', 'TMP', 'APPDATA', 'LOCALAPPDATA'):
                target = private/key.lower()
                target.mkdir(exist_ok=True)
                checked(target, True)
                env[key] = str(target)
            envs[plan.profile] = env
        cohort = QualificationCohort(None, (), preflight=preflight, instance_env=envs)
        shutdown = threading.Event()
        create_dir(evidence)
        with pending.open('x', encoding='utf-8') as out:
            json.dump({'schema': 1, 'pid': os.getpid()}, out)
            out.flush()
            os.fsync(out.fileno())
        marker = stamp(pending)
        with ShutdownController(shutdown):
            try:
                cohort.start()
                deadline = time.monotonic() + timeout
                for plan in plans:
                    if shutdown.is_set():
                        return
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError('owned listener readiness deadline expired')
                    cohort.wait_ready(plan.port, timeout=remaining)
                if shutdown.is_set():
                    return
                report = read_only_check(cohort, shutdown, evidence=evidence/'pine_readiness', startup_timeout=timeout)
                if report['revision'] != expected.id or report['cabinet_endpoints'] != [str(p.port) for p in plans]:
                    raise RuntimeError('native revision or role differs from prepared group')
                if relay and not shutdown.is_set():
                    def startup(clients, profile=None):
                        if profile is not expected:
                            raise RuntimeError('native revision differs from prepared group')
                        return Startup(clients, profile=expected)
                    relay_check(cohort, shutdown, evidence=evidence/'pine_relay', confirmed=True,
                                seconds=seconds, startup_timeout=timeout, startup=startup,
                                relay=selected_relay)
            finally:
                cohort.close()
                if cohort.state != 'closed' or stamp(checked(pending)) != marker:
                    raise RuntimeError('cleanup or marker identity unconfirmed')
                pending.unlink()
    finally:
        lease.close()


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--group', type=Path, default=Path(__file__).resolve().parent/'pine_cabinets')
    p.add_argument('--media', type=Path, help='explicit relocated CHD; must match prepared SHA-256')
    p.add_argument('--cbrload', type=Path, help='legacy research-only ELF verification override')
    p.add_argument('--media-pcb2', type=Path, help='second CHD override for schema-3 external media')
    p.add_argument('--evidence', type=Path,
                   help='new pine_ evidence directory (default: unique folder beside script)')
    p.add_argument('--startup-timeout', type=int, default=130)
    p.add_argument('--seconds', type=int, default=180)
    p.add_argument('--confirm-experimental-launch', action='store_true', required=True)
    p.add_argument('--relay', action='store_true')
    p.add_argument('--confirm-experimental-relay', action='store_true')
    p.add_argument('--experimental-ex-phase89-barrier', action='store_true',
                   help='EX only: opt in to original phase-89 research barrier; requires confirmed relay')
    args = p.parse_args(argv)
    if args.experimental_ex_phase89_barrier and not (args.relay and args.confirm_experimental_relay):
        p.error('original EX phase-89 requires --relay and --confirm-experimental-relay')
    if args.relay != args.confirm_experimental_relay or not 1 <= args.startup_timeout <= 300 or not 1 <= args.seconds <= 1800:
        p.error('invalid bounds or missing explicit relay confirmation')
    if args.evidence is None:
        args.evidence = Path(__file__).resolve().parent / ('pine_evidence_' + uuid.uuid4().hex)
    if args.media_pcb2 is not None and args.media is None:
        p.error('--media-pcb2 requires --media')
    override = (args.media, args.media_pcb2) if args.media_pcb2 is not None else args.media
    try:
        run_windows(args.group, args.cbrload, args.evidence, args.startup_timeout, args.seconds, args.relay, override,
                    **({'ex_phase89': True} if args.experimental_ex_phase89_barrier else {}))
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, RuntimeError, configparser.Error, KeyError, TypeError) as exc:
        p.exit(1, f'Portable qualification rejected: {exc}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
