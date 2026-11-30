"""Persistent 4-bit PiNE.LINK slot catalog (00=automatic, 01..15=saved).

The first supported creator is Cobra EX/JP. It delegates all game-asset and
owned-private-cabinet preparation to the existing copy-only Cabinet Manager.
No emulator is launched, no guest memory is written, and existing profiles
are never overwritten or silently adopted.
"""
import argparse
import configparser
import json
import os
from pathlib import Path
import re
import sys

from cabinet_prepare import build_plan, checked, create_dir, provision

DEFAULT_ROOT = Path(__file__).resolve().parent / 'profiles'
SCHEMA = 1
SLOT_COUNT = 15
GAMES = {'cobra-ex': ('ex', 'pine_cobra_ex'),
         'cobra-jp': ('jp', 'pine_cobra_jp')}


def normalized_slot(value):
    """Treat slot labels as decimal; 00 is a sentinel, never an install slot."""
    raw = str(value)
    if not re.fullmatch(r'(?:0?[1-9]|1[0-5])', raw):
        raise ValueError('profile slots are decimal 01 through 15; 00 is automatic mode')
    return f'{int(raw):02d}'


def lights(slot):
    """Four indicator outputs ordered by weights 1, 2, 4, 8 (LSB first)."""
    n = int(normalized_slot(slot))
    return [bool(n & (1 << bit)) for bit in range(4)]


def _root(path, *, create=False):
    root = Path(path).absolute()
    if root.exists() or root.is_symlink():
        return checked(root, directory=True)
    if create:
        checked(root.parent, directory=True)
        create_dir(root)
        return checked(root, directory=True)
    return root


def _read_profile(root, slot):
    directory = root / normalized_slot(slot)
    if not directory.exists() and not directory.is_symlink():
        return None
    checked(directory, directory=True)
    metadata_path = directory/'profile.json'
    if not metadata_path.exists() and not metadata_path.is_symlink():
        return {'slot': directory.name, 'status': 'incomplete',
                'indicator_mask': int(directory.name),
                'lights': lights(directory.name)}
    with checked(metadata_path).open(encoding='utf-8') as handle:
        metadata = json.load(handle)
    expected = GAMES.get(metadata.get('game'))
    if (metadata.get('schema') != SCHEMA or metadata.get('slot') != directory.name or
            metadata.get('indicator_mask') != int(directory.name) or
            metadata.get('lights') != lights(directory.name) or
            expected is None or metadata.get('cabinet_group') != expected[1] or
            metadata.get('status') != 'prepared'):
        raise ValueError('saved cabinet profile metadata is unrecognized or altered')
    group = directory / expected[1]
    checked(group, directory=True)
    checked(group/'pine_session.json')
    return metadata


def catalog(root=DEFAULT_ROOT):
    """Read-only scan of 15 possible slots, including incomplete reservations."""
    root = _root(root)
    return [(_read_profile(root, f'{n:02d}') or
             {'slot': f'{n:02d}', 'status': 'empty', 'indicator_mask': n,
              'lights': lights(n)}) for n in range(1, SLOT_COUNT + 1)]


def create_profile(slot, *, game, emulators, manifest, root=DEFAULT_ROOT,
                   label=None, manifest_pcb2=None, media=None, ports=(28011, 28012),
                   confirm_inactive=False, preview=False):
    """Prepare one Cobra group inside a new numbered slot, never overwrite.

    Preview is read-only and does not reserve a slot. An interrupted real
    creation deliberately retains an incomplete slot for diagnosis rather
    than deleting possibly valuable generated assets.
    """
    slot = normalized_slot(slot)
    if game not in GAMES:
        raise ValueError('profile creation currently supports cobra-ex and cobra-jp only')
    if not preview and confirm_inactive is not True:
        raise ValueError('stop BOTH source emulators and pass --confirm-inactive')
    if label is not None and (not isinstance(label, str) or len(label) > 80 or
                              not label.strip() or not label.isprintable()):
        raise ValueError('profile label must be 1..80 printable characters')
    if len(emulators) != 2 or len(ports) != 2:
        raise ValueError('two source emulator paths and two PINE ports required')
    root = Path(root).absolute()
    # Do not allow a slot to be reused, even when it is only partly prepared.
    if (root/slot).exists() or (root/slot).is_symlink():
        raise FileExistsError(f'slot {slot} is occupied; never overwrite saved cabinet data')
    revision, dirname = GAMES[game]
    manifest = Path(manifest).absolute()
    emulators = tuple(Path(p).absolute() for p in emulators)
    manifest_pcb2 = Path(manifest_pcb2).absolute() if manifest_pcb2 else None
    media = Path(media).absolute() if media else None
    # Validate *all* original assets before reserving the numbered slot. A
    # missing dongle or CHD must not poison the user's only available slot.
    # Preview output must have an existing parent but is never created.
    parent = root if root.is_dir() else root.parent
    checked(parent, directory=True)
    preview_output = parent / f'pine_{game.replace("-", "_")}_preview_{slot}'
    report, files, sources = build_plan(
        emulators, manifest, None, revision, preview_output, tuple(ports),
        media_paths=(media, media) if media is not None else None,
        manifest_pcb2=manifest_pcb2)
    if preview:
        return {'slot': slot, 'indicator_mask': int(slot), 'lights': lights(slot),
                'status': 'preview', 'game': game, 'files_to_create': len(files),
                'revision': report['revision'], 'cabinet_group': dirname}
    root = _root(root, create=True)
    create_dir(root / slot)  # Exclusive reservation, including on Windows.
    output = root / slot / dirname
    try:
        # Re-resolve relative media locators and revalidate the assets for
        # the final slot-local output; no stale preview paths are persisted.
        report, files, sources = build_plan(
            emulators, manifest, None, revision, output, tuple(ports),
            media_paths=(media, media) if media is not None else None,
            manifest_pcb2=manifest_pcb2)
        provision(output, report, files, sources)
        record = {
            'schema': SCHEMA, 'slot': slot, 'indicator_mask': int(slot),
            'lights': lights(slot), 'status': 'prepared', 'game': game,
            'label': label.strip() if label else ('Cobra EX' if revision == 'ex' else 'Cobra JP'),
            'cabinet_group': dirname, 'revision': report['revision'],
            'pine_ports': list(ports),
            'resources': {'source_emulators': [str(p) for p in emulators],
                          'source_manifest': str(manifest),
                          'source_manifest_pcb2': str(manifest_pcb2) if manifest_pcb2 else None,
                          'external_media_override': str(media) if media else None},
            'qualification': 'not-tested-on-windows',
        }
        # Metadata is the final commit marker; no slot is considered ready
        # unless independent cabinet files have been verified and published.
        with (root/slot/'profile.json').open('x', encoding='utf-8') as stream:
            json.dump(record, stream, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        return record
    except BaseException:
        # No automatic cleanup of a reserved slot, profile or generated files.
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description='PiNE.LINK four-light profile slots: 00 automatic, 01..15 saved')
    parser.add_argument('--root', type=Path, default=DEFAULT_ROOT,
                        help='profile directory (default: profiles beside code)')
    commands = parser.add_subparsers(dest='action', required=True)
    listing = commands.add_parser('list', help='show all 15 slots and their 4-bit light patterns')
    listing.add_argument('--json', action='store_true')
    show = commands.add_parser('show', help='inspect one slot without starting emulators')
    show.add_argument('slot')
    create = commands.add_parser('create', help='prepare an isolated Cobra group in a free slot')
    create.add_argument('slot', help='01..15; 00 is reserved for automatic mode')
    create.add_argument('--game', choices=tuple(GAMES), required=True)
    create.add_argument('--label')
    create.add_argument('--emulators', nargs=2, type=Path, required=True, metavar=('PCB1', 'PCB2'))
    create.add_argument('--manifest', type=Path, required=True)
    create.add_argument('--manifest-pcb2', type=Path)
    create.add_argument('--media', type=Path, help='shared external CHD override')
    create.add_argument('--ports', nargs=2, type=int, default=(28011, 28012))
    create.add_argument('--confirm-inactive', action='store_true')
    create.add_argument('--preview', action='store_true')
    args = parser.parse_args(argv)
    try:
        if args.action == 'list':
            rows = catalog(args.root)
            if args.json:
                print(json.dumps({'automatic': {'slot': '00', 'lights': [False]*4},
                                  'profiles': rows}, indent=2))
            else:
                print('00 [....] AUTOMATIC / protocol discovery (reserved)')
                for row in rows:
                    indicators = ''.join('#' if x else '.' for x in row['lights'])
                    print(f"{row['slot']} [{indicators}] {row['status']} {row.get('label', '')}".rstrip())
        elif args.action == 'show':
            slot = normalized_slot(args.slot)
            entry = _read_profile(_root(args.root), slot)
            if entry is None:
                raise ValueError(f'slot {slot} is empty')
            print(json.dumps(entry, indent=2))
        else:
            entry = create_profile(args.slot, game=args.game, emulators=args.emulators,
                       manifest=args.manifest, root=args.root, label=args.label,
                       manifest_pcb2=args.manifest_pcb2, media=args.media,
                       ports=args.ports, confirm_inactive=args.confirm_inactive,
                       preview=args.preview)
            print(json.dumps(entry, indent=2))
    except (OSError, ValueError, RuntimeError, configparser.Error, UnicodeError,
            json.JSONDecodeError) as exc:
        parser.exit(1, f'Profile slot operation rejected: {exc}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
