"""Offline paired cabinet setup; create a new directory, never edit source SRAM.

Both emulators must be stopped. Each output belongs to a separate writable
profile; this tool cannot enforce later emulator-side file ownership.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path

from cobra_sram import assign_pair, inspect, load_table


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write_owned(path, data, created):
    """Track ownership only after exclusive creation succeeds."""
    with path.open('xb') as out:
        created.append(path)
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    if path.read_bytes() != data:
        raise RuntimeError('output verification failed')


def prepare_pair(first, second, directory, table, revision):
    """Preserve distinct roles; for duplicates retain first and change second.

    Input paths may be identical (one clean template). Outputs are independent
    newly created files. The original files are retained as reversible backups.
    """
    if revision not in ('ex', 'jp'):
        raise ValueError('unsupported revision')
    first, second, directory = map(Path, (first, second, directory))
    source = (first.read_bytes(), second.read_bytes())
    output = assign_pair(*source, table)
    roles = tuple(inspect(image, table) for image in output)
    # Validate everything before creating a directory. mkdir(exist_ok=False)
    # rejects existing directories, symlinks and concurrent invocations.
    directory.mkdir(mode=0o700)
    created = []
    try:
        cabinets = []
        for i, (original, image, role) in enumerate(zip(source, output, roles), 1):
            name = f'endpoint-{i}-pcb{role}.bin'
            path = directory / name
            write_owned(path, image, created)
            cabinets.append({'endpoint_index': i, 'pcb': role, 'file': name,
                             'source_sha256': digest(original), 'sha256': digest(image),
                             'source_pcb': inspect(original, table)})
        if first.read_bytes() != source[0] or second.read_bytes() != source[1]:
            raise RuntimeError('source SRAM changed during preparation; stop both emulators')
        manifest = {'format': 1, 'revision': revision, 'cabinets': cabinets,
                    'scope': 'offline copies only; source SRAM revision and language not inferred'}
        path = directory / 'cabinet-pair.json'
        write_owned(path, (json.dumps(manifest, indent=2) + '\n').encode('utf-8'), created)
        return manifest
    except BaseException:
        # Remove only our newly created outputs, never inputs or unrelated paths.
        for path in reversed(created):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
        try:
            directory.rmdir()
        except OSError:
            pass
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision', choices=('ex', 'jp'), required=True)
    parser.add_argument('--elf', type=Path, required=True)
    parser.add_argument('first', type=Path)
    parser.add_argument('second', type=Path)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        table = load_table(args.elf.read_bytes(), args.revision)
        manifest = prepare_pair(args.first, args.second, args.output_dir, table, args.revision)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f'Cobra pair rejected: {exc}\n')
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
