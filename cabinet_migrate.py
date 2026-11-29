"""Copy a stopped, trusted schema-2 Cobra snapshot into fresh private cabinets.

No source ACL changes, no source writes, no emulator launch. This is not
a live migration or a recovery operation for an outstanding run marker.
"""
import argparse
import configparser
import json
import os
from pathlib import Path
import re
import shutil
import sys

from cabinet_launch import launch_plans, read_metadata, verify_media, media_records, media_bindings
from cabinet_prepare import checked, config, create_dir, digest, encoded, media_reference, set_value
from platforms.windows_paths import scan_tree, component, overlap

CABINETS = ('pine_cabinet_pcb1', 'pine_cabinet_pcb2')
METADATA = 'pine_session.json'
PENDING = 'pine_run_pending.json'
GROUP_LOCK = 'pine_group.lock'
PROFILE_LOCK = '.pinelink-qualification.lock'


def signature(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def inventory(root):
    entries = scan_tree(root)
    return {Path('.'): (True, signature(root.stat())),
            **{rel: (directory, signature(info)) for rel, directory, info in entries}}


def omitted(relative):
    parts = relative.parts
    return (parts == (METADATA,) or parts == (GROUP_LOCK,) or
            (len(parts) == 2 and parts[0] in CABINETS and
             (parts[1] == PROFILE_LOCK or
              re.fullmatch(r'pine_launch_[0-9a-f]{32}\.acgame', parts[1]))))


def check_source(entries, embedded=()):
    if any(len(p.parts) == 1 and p.name.casefold() == PENDING for p in entries):
        raise ValueError('outstanding source run marker; migration refused')
    allowed = {*CABINETS, METADATA, GROUP_LOCK}
    for relative, (directory, _) in entries.items():
        if relative == Path('.'):
            continue
        if relative.parts[0] not in allowed:
            raise ValueError(f'unrecognized group entry: {relative}')
        if len(relative.parts) == 1 and directory != (relative.name in CABINETS):
            raise ValueError(f'unexpected group entry type: {relative}')
        if not directory and relative.suffix.casefold() == '.chd' and relative not in embedded:
            raise ValueError(f'CHD must remain external to cabinet snapshot: {relative}')
        if len(relative.parts) > 1 and relative.name.casefold() in (PENDING, GROUP_LOCK, PROFILE_LOCK):
            if not (len(relative.parts) == 2 and relative.name == PROFILE_LOCK and not directory):
                raise ValueError(f'unexpected nested control marker: {relative}')


def write_new(path, payload):
    with path.open('xb') as out:
        out.write(payload)
        out.flush()
        os.fsync(out.fileno())


def copy_checked(source, target, expected):
    source = checked(source, allow_empty=True)
    if signature(source.stat()) != expected:
        raise RuntimeError(f'source changed before copy: {source}')
    with source.open('rb') as src, target.open('xb') as out:
        shutil.copyfileobj(src, out)
        out.flush()
        os.fsync(out.fileno())
    with source.open('rb') as src, checked(target, allow_empty=True).open('rb') as copied:
        if digest(src) != digest(copied):
            raise RuntimeError(f'copy verification failed: {source}')
    if signature(source.stat()) != expected:
        raise RuntimeError(f'source changed during copy: {source}')


def migrate(source, destination, cbrload=None, media=None, *, confirmed=False):
    """Internal copy operation; CLI restricts it to native Windows.

    Caller must own and control the destination parent and use an offline
    snapshot, never a group accessible to a running emulator or launcher.
    """
    if not confirmed:
        raise ValueError('explicit stopped offline snapshot confirmation required')
    source = checked(source, True)
    destination = Path(destination).absolute()
    parent = checked(destination.parent, True)
    component(destination.name)
    destination = parent / destination.name
    if (not source.name.startswith('pine_') or not destination.name.startswith('pine_') or
            overlap(source, destination) or destination.exists() or destination.is_symlink()):
        raise ValueError('new non-overlapping pine_ destination required')
    entries = inventory(source)
    metadata = read_metadata(source)
    if metadata.get('schema') not in (2, 3):
        raise ValueError('only schema-2 or schema-3 Cobra groups can migrate; legacy groups are unchanged')
    records = media_records(metadata)
    embedded = tuple(Path(f'pine_cabinet_pcb{i}/pine_game/pine_media.chd')
                     for i, record in enumerate(records, 1) if record.get('storage') == 'embedded')
    check_source(entries, embedded)
    verified = verify_media(source, metadata, media)
    bindings = media_bindings(metadata, verified)
    targets = []
    for i, (record, binding) in enumerate(zip(records, bindings), 1):
        if record.get('storage') == 'embedded':
            targets.append(destination/f'pine_cabinet_pcb{i}/pine_game/pine_media.chd')
        else:
            if overlap(destination, binding[0]):
                raise ValueError('external media must remain external')
            targets.append(binding[0])
    revision, _ = launch_plans(source, cbrload, media_override=media, verified=verified)
    if inventory(source) != entries:
        raise RuntimeError('source changed before migration')

    # Reuse existing private directory provisioning and native root checks.
    # Never apply source ACLs or copy filesystem security descriptors.
    create_dir(destination)
    pending = destination / PENDING
    write_new(pending, b'{"schema":1,"migration_incomplete":true}\n')
    if os.name == 'nt':
        from platforms.windows_cohort import check_private_profile
        check_private_profile(destination)
    for cabinet in CABINETS:
        create_dir(destination / cabinet)
        if os.name == 'nt':
            check_private_profile(destination / cabinet)

    templates = {Path(row['manifest']): path for row, path in zip(metadata['cabinets'], targets)}
    copied, excluded = [], []
    for relative, (directory, expected) in sorted(entries.items(), key=lambda item: (len(item[0].parts), str(item[0]))):
        if relative == Path('.'):
            continue
        if omitted(relative):
            if directory:
                raise ValueError(f'control file is a directory: {relative}')
            excluded.append(relative.as_posix())
            continue
        target = destination / relative
        if directory:
            if relative.parts not in tuple((name,) for name in CABINETS):
                target.mkdir()
            continue
        copy_checked(source / relative, target, expected)
        if relative in templates:
            # Only the template's CHD locator is rewritten; no SRAM role
            # initialization, no emulator settings reset and no card edits.
            cfg = config(target.read_text(encoding='utf-8-sig'))
            set_value(cfg, 'data', 'mediasrc', media_reference(templates[relative], target.parent / 'pine_game'))
            with target.open('wb') as out:
                out.write(encoded(cfg))
                out.flush()
                os.fsync(out.fileno())
        copied.append(relative.as_posix())

    if inventory(source) != entries:
        raise RuntimeError('source changed during migration; incomplete destination retained')
    for record, path in zip(records, targets):
        record['reference'] = media_reference(path, destination)
    metadata['files_to_create'] = copied
    metadata['ready_for_relay'] = False
    metadata['native_windows_qualified'] = False
    metadata['migration'] = {'copied_files': len(copied), 'excluded_control_or_generated_files': excluded,
                             'native_gameplay_qualified': False}
    # The existing launcher refuses the pending marker even after metadata
    # appears. Leave it present on every failure until validation succeeds.
    write_new(destination / METADATA, json.dumps(metadata, indent=2).encode('utf-8'))
    scan_tree(destination)
    # Validate the persisted locator, not an override that could hide a bad rebind.
    dest_revision, _ = launch_plans(destination, cbrload)
    if dest_revision != revision or inventory(source) != entries:
        raise RuntimeError('migration validation failed; incomplete destination retained')
    if os.name == 'nt':
        check_private_profile(destination)
        for cabinet in CABINETS:
            check_private_profile(destination / cabinet)
    pending.unlink()
    return metadata


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--destination', type=Path, required=True)
    parser.add_argument('--cbrload', type=Path, help='legacy research-only ELF verification override')
    parser.add_argument('--media', type=Path)
    parser.add_argument('--media-pcb2', type=Path)
    parser.add_argument('--confirm-offline-snapshot', action='store_true', required=True,
                        help='confirm a stopped, trusted snapshot and a private destination parent')
    args = parser.parse_args(argv)
    if sys.platform != 'win32':
        parser.error('native Windows migration required')
    if args.media_pcb2 is not None and args.media is None:
        parser.error('--media-pcb2 requires --media')
    override = (args.media, args.media_pcb2) if args.media_pcb2 is not None else args.media
    try:
        result = migrate(args.source, args.destination, args.cbrload, override,
                         confirmed=args.confirm_offline_snapshot)
        print(json.dumps(result['migration'], indent=2))
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, configparser.Error) as exc:
        parser.exit(1, f'Cabinet migration rejected: {exc}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
