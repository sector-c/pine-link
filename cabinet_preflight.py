"""Read-only Cobra cabinet configuration preflight; never authorizes relay or writes."""
import argparse
import configparser
import json
import ntpath
import os
import posixpath
from pathlib import Path, PureWindowsPath

FOLDERS = ('Bios', 'MemoryCards', 'Snapshots', 'Savestates', 'Logs', 'Cheats',
           'Patches', 'UserResources', 'Cache', 'Textures', 'InputProfiles',
           'Videos', 'DebuggerLayouts', 'DebuggerSettings', 'GameSettings', 'Covers')


def parse(text, sections=None):
    cfg = configparser.ConfigParser(interpolation=None)
    if sections is not None:
        # Qt stores repeated list keys in unrelated sections (e.g. GameList).
        # Keep strict parsing for the settings this scanner actually consumes.
        selected, active = [], False
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith('[') and stripped.endswith(']'):
                active = stripped[1:-1] in sections
            if active:
                selected.append(line)
        text = '\n'.join(selected)
    cfg.read_string(text)
    return cfg


def full(path, base, windows, *, absolute=True):
    mod = ntpath if windows else posixpath
    if not path or '\x00' in path:
        raise ValueError('empty or invalid path')
    if windows:
        p = PureWindowsPath(path)
        if p.drive and not p.is_absolute() or p.root and not p.drive:
            raise ValueError('drive-relative or root-relative Windows path')
        if p.is_absolute() and not absolute:
            raise ValueError('absolute manifest field unsupported by emulator')
    elif mod.isabs(path) and not absolute:
        raise ValueError('absolute manifest field unsupported by emulator')
    result = mod.normpath(mod.join(base, path))
    if not (PureWindowsPath(result).is_absolute() if windows else mod.isabs(result)):
        raise ValueError('absolute resolved path required')
    return result


def portable_root(installation):
    root = Path(installation).resolve(strict=True)
    txt, ini = root / 'portable.txt', root / 'portable.ini'
    if not (txt.is_file() or ini.is_file()):
        raise ValueError('portable marker missing; use explicit INI and data root')
    relative = txt.read_text(encoding='utf-8-sig').strip() if txt.is_file() else ''
    if Path(relative).is_absolute() or PureWindowsPath(relative).anchor:
        raise ValueError('absolute portable.txt path unsupported')
    data = (root / relative).resolve(strict=True)
    if data != root and root not in data.parents:
        raise ValueError('portable data root escapes installation')
    return data


def inspect(ini, manifest, root, manifest_path, windows):
    mod = ntpath if windows else posixpath
    root = full(root, '', windows)
    manifest_path = full(manifest_path, '', windows)
    cfg, game = parse(ini, {'EmuCore', 'Folders', 'UI', 'MemoryCards', 'Filenames'}), parse(manifest)
    if game.get('game', 'gameid').upper() != 'NM00021':
        raise ValueError('only Cobra NM00021 is supported by this preflight')
    if not cfg.has_section('EmuCore'):
        raise ValueError('EmuCore section missing')
    parent = mod.dirname(manifest_path)
    subdir = game.get('data', 'subdir', fallback='NM00021')
    base = full(subdir, parent, windows, absolute=False) if subdir else parent
    folders = {key: full(cfg.get('Folders', key, fallback=key.lower()), root, windows)
               for key in FOLDERS}
    # PCSX2 uses resources, snaps and sstates as the corresponding defaults.
    for key, default in {'UserResources': 'resources', 'Snapshots': 'snaps',
                         'Savestates': 'sstates'}.items():
        if not cfg.has_option('Folders', key):
            folders[key] = full(default, root, windows)
    assets = {'chd': full(game.get('data', 'mediasrc', fallback='NM00021.chd'), base, windows),
              'elf': full(game.get('data', 'elf', fallback='boot.elf'), base, windows, absolute=False),
              'sram': full(game.get('data', 'sram', fallback='sram.bin'), base, windows, absolute=False)}
    if not assets['chd'].lower().endswith('.chd'):
        raise ValueError('only CHD media is supported by this preflight')
    for key, default in (('dongle', 'NM00021.ps2'), ('card', '')):
        name = game.get('data', key, fallback=default)
        if name:
            assets[key] = full(name, folders['MemoryCards'], windows, absolute=False)
    bios = cfg.get('Filenames', 'BIOS', fallback='')
    if bios:
        assets['bios'] = full(bios, folders['Bios'], windows, absolute=False)
    if cfg.has_section('MemoryCards'):
        for name, value in cfg.items('MemoryCards'):
            if name.endswith('_filename') and value:
                assets['configured_' + name] = full(value, folders['MemoryCards'], windows, absolute=False)
    port = cfg.getint('EmuCore', 'PINESlot', fallback=28011)
    if not 1 <= port <= 65535:
        raise ValueError('PINE slot outside 1..65535')
    return {'data_root': root, 'manifest': manifest_path, 'title': game.get('game', 'name', fallback=''),
            'folders': folders, 'assets': assets, 'pine_enabled': cfg.getboolean('EmuCore', 'EnablePINE', fallback=False),
            'pine_slot': port, 'start_paused': cfg.getboolean('UI', 'StartPaused', fallback=False)}


def plan(cabinets, windows):
    if len(cabinets) != 2:
        raise ValueError('exactly two cabinets required')
    mod = ntpath if windows else posixpath
    def key(value):
        return mod.normcase(mod.normpath(value))
    def same(a, b):
        return key(a) == key(b)
    def overlaps(a, b):
        try:
            return mod.commonpath([key(a), key(b)]) in (key(a), key(b))
        except ValueError:
            return False
    a, b = cabinets
    issues = []
    if overlaps(a['data_root'], b['data_root']):
        issues.append('cabinet data roots overlap')
    # Compare all directory pairs: different setting names can alias one tree.
    for left, lp in a['folders'].items():
        for right, rp in b['folders'].items():
            if overlaps(lp, rp):
                issues.append(f'cabinet folder overlap: {left} / {right}')
    for left, lp in a['folders'].items():
        if overlaps(lp, b['data_root']):
            issues.append(f'cabinet 1 folder overlaps cabinet 2 root: {left}')
    for right, rp in b['folders'].items():
        if overlaps(rp, a['data_root']):
            issues.append(f'cabinet 2 folder overlaps cabinet 1 root: {right}')
    def writable(name):
        return name in ('sram', 'dongle', 'card') or name.startswith('configured_')
    for left, lp in a['assets'].items():
        for right, rp in b['assets'].items():
            if (writable(left) or writable(right)) and same(lp, rp):
                issues.append(f'shared writable asset: {left} / {right}')
    if a['pine_slot'] == b['pine_slot']:
        issues.append('duplicate PINE slot')
    for i, c in enumerate(cabinets, 1):
        if not c['pine_enabled']:
            issues.append(f'cabinet {i}: PINE disabled')
        if c['start_paused']:
            issues.append(f'cabinet {i}: StartPaused enabled')
    return {'schema': 1, 'mode': 'read-only lexical preflight', 'cabinets': cabinets,
            'issues': issues, 'shared_chd': same(a['assets']['chd'], b['assets']['chd']),
            'shared_elf': same(a['assets']['elf'], b['assets']['elf']),
            'proposed_slots': [28011, 28012],
            'proposed_generated_names': {
                'root': 'pine_cabinets', 'metadata': 'pine_session.json',
                'cabinets': [{'directory': f'pine_cabinet_pcb{i}',
                              'manifest': f'pine_NM00021_pcb{i}.acgame',
                              'sram': f'pine_sram_pcb{i}.bin',
                              'dongle': f'pine_dongle_pcb{i}.ps2'} for i in (1, 2)]},
            'ready_to_launch': False,
            'limitations': ['No filesystem alias, media, revision or SRAM validation',
                            'No port reservation, process ownership or cabinet role verification',
                            'No files changed; generated cabinet preparation not implemented']}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument('--portable', nargs=2, metavar='INSTALLATION')
    group.add_argument('--cabinet', nargs=2, action='append', metavar=('INI', 'DATA_ROOT'))
    p.add_argument('--manifest', type=Path, required=True)
    p.add_argument('--manifest-path', help='logical original path for offline inspection')
    p.add_argument('--windows-paths', action='store_true', help='offline Windows path interpretation')
    args = p.parse_args(argv)
    try:
        windows = args.windows_paths or os.name == 'nt'
        if args.portable:
            if args.windows_paths and os.name != 'nt':
                raise ValueError('portable discovery requires native paths')
            roots = [portable_root(x) for x in args.portable]
            pairs = [(root / 'inis' / 'PCSX2.ini', str(root)) for root in roots]
        else:
            pairs = [(Path(ini), root) for ini, root in args.cabinet]
        if len(pairs) != 2:
            raise ValueError('provide exactly two cabinets')
        manifest = args.manifest.read_text(encoding='utf-8-sig')
        logical = args.manifest_path or str(args.manifest.resolve())
        result = plan([inspect(ini.read_text(encoding='utf-8-sig'), manifest, root, logical, windows)
                       for ini, root in pairs], windows)
        print(json.dumps(result, indent=2))
        return 2 if result['issues'] else 0
    except (OSError, ValueError, configparser.Error) as exc:
        p.exit(1, f'Cabinet preflight rejected: {exc}\n')


if __name__ == '__main__':
    raise SystemExit(main())
