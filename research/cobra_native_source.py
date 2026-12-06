"""Resolve trusted existing Cobra assets, then write a private local manifest.

Source paths are read-only inputs; the generated manifest always uses the
strict local-component contract enforced by validate_arcade. No source INI,
manifest, dongle, SRAM or media is edited.
"""
import os
from pathlib import Path, PureWindowsPath
import struct

from platforms.windows_launch import _local_path
from platforms.windows_paths import checked_relative, overlap, relative_parts
from platforms.windows_profiles import _read_ini, _copy_file, validate_arcade, validate_ini


def source_reference(value, *, windows):
    """Match PCSX2x6's append semantics for a leading directory separator.

    VMManager uses Path::AppendDirectory for subdir and Path::Combine for
    asset names. PathAppendString collapses a leading separator when the
    base already ends in one. It does not replace the base with a drive root.
    Explicit drive-qualified paths remain supported for private source copies.
    """
    if not value or '\x00' in value:
        raise ValueError('empty path')
    win = PureWindowsPath(value)
    if (len(value) >= 2 and all(c in '/\\' for c in value[:2])) or (win.drive and not win.is_absolute()):
        raise ValueError('network or drive-relative path unsupported')
    if win.drive and not windows:
        raise ValueError('Windows drive path requires Windows')
    if not win.drive and (value.startswith('\\') or (windows and value.startswith('/'))):
        return value[1:] or '.'
    return value


def source_path(base, value, field, *, directory=False):
    """Resolve an explicit local source path, including PCSX2x6 separators."""
    try:
        reference = source_reference(value, windows=os.name == 'nt')
        candidate = Path(reference.replace('\\', os.sep))
        path = Path(os.path.abspath(base / candidate))
        return _local_path(path, directory=directory)
    except (OSError, ValueError) as exc:
        raise ValueError(f'Cobra source {field}={value!r}: {exc}') from exc


def source_folder(data, cfg, key, default):
    # Upstream LoadPathFromSettings combines an empty value with the base;
    # only an absent setting selects its built-in default.
    base = data/'inis' if key.casefold() in ('debuggerlayouts', 'debuggersettings') else data
    raw = cfg.get('Folders', key, fallback=default)
    try:
        ref = source_reference(raw or '.', windows=os.name == 'nt')
        return Path(os.path.abspath(base / Path(ref.replace('\\', os.sep))))
    except ValueError as exc:
        raise ValueError(f'Folders/{key}={raw!r}: {exc}') from exc


def write_ini(path, cfg):
    with path.open('w', encoding='utf-8', newline='') as f:
        cfg.write(f, space_around_delimiters=False)


def copy_external_files(source, target, *, bios=False):
    """Import only immediate BIOS/support files or INIs, never an external tree."""
    source = _local_path(source, directory=True)
    for p in source.iterdir():
        if bios:
            if not p.is_file():
                continue
            size = p.stat().st_size
            if not 0 < size <= 32*1024*1024:
                continue
            if p.suffix.lower() not in ('.bin', '.rom', '.rom0', '.rom1', '.rom2', '.8g', '.7d', '.nvm', '.mec') and size not in (512*1024, 2*1024*1024, 4*1024*1024, 8*1024*1024):
                continue
        elif p.suffix.lower() != '.ini':
            continue
        p = _local_path(p)
        dest = checked_relative(target, p.name)
        _copy_file(p, dest, p.stat())


def relocate_profile_ini(source, data):
    """Normalize only an owned copy; keep ordinary emulator settings intact.

    Relative and absolute in-tree folders retain the copied contents. External
    or root-wide folders become isolated local directories. Import BIOS files
    and external per-game/input INIs; do not import external caches or saves.
    """
    if overlap(source, data):
        raise ValueError('profile copy must be independent of source')
    path = data/'inis/PCSX2.ini'
    cfg = _read_ini(path)
    if not cfg.has_section('Folders'):
        cfg.add_section('Folders')
    for key, default in (('Bios','bios'), ('MemoryCards','memcards'), ('GameSettings','gamesettings'), ('InputProfiles','inputprofiles')):
        if not cfg.has_option('Folders', key):
            cfg.set('Folders', key, default)
    reserved = data/'pinelink-relocated-folders'
    reserved.mkdir()
    targets = {}
    for i, key in enumerate(tuple(cfg['Folders'])):
        old = source_folder(source, cfg, key, '')
        debug = key.casefold() in ('debuggerlayouts', 'debuggersettings')
        oldbase = source/'inis' if debug else source
        newbase = data/'inis' if debug else data
        if oldbase in old.parents:
            relative = old.relative_to(oldbase).as_posix()
            try:
                target = checked_relative(newbase, relative, directory=True)
            except ValueError:
                target = None
        else:
            target = None
        if target is None:
            target = newbase/'pinelink-relocated-folders'/f'folder-{i}'
            target.mkdir(parents=True)
            kind = key.casefold()
            if kind == 'bios':
                copy_external_files(old, target, bios=True)
            elif kind in ('gamesettings', 'inputprofiles') and old.exists():
                copy_external_files(old, target)
        else:
            target.mkdir(parents=True, exist_ok=True)
        cfg['Folders'][key] = target.relative_to(newbase).as_posix()
        targets[key.casefold()] = target
    # The manifest will select its exact private slot 1 and optional slot 2.
    # Other inherited absolute/parent-relative card names must never escape.
    if cfg.has_section('MemoryCards'):
        for key, value in list(cfg['MemoryCards'].items()):
            if key.casefold().endswith('filename') and value:
                try:
                    relative_parts(value)
                except ValueError:
                    cfg['MemoryCards'][key] = ''
    # A configured BIOS can be a qualified path rather than a basename.
    if cfg.has_option('Filenames', 'BIOS') and cfg['Filenames']['BIOS']:
        value = cfg['Filenames']['BIOS']
        # Read the original folder config: the current one is already relocated.
        original = _read_ini(source/'inis/PCSX2.ini')
        oldbios = source_folder(source, original, 'Bios', 'bios')
        try:
            parts = relative_parts(value)
        except ValueError:
            parts = ()
        # Stock PCSX2 falls back to BIOS discovery if a simple configured
        # filename is absent. Only nonlocal/nested names need rewriting.
        if len(parts) != 1:
            bios = source_path(oldbios, value, 'Filenames/BIOS')
            target = checked_relative(targets['bios'], bios.name)
            if not target.exists():
                _copy_file(bios, target, bios.stat())
            elif target.read_bytes() != bios.read_bytes():
                raise ValueError('private BIOS filename collision')
            cfg['Filenames']['BIOS'] = bios.name
            for ext in ('.nvm','.mec'):
                side = bios.with_suffix(ext)
                dest = target.with_suffix(ext)
                if side.exists() and not dest.exists():
                    side = _local_path(side)
                    _copy_file(side, dest, side.stat())
    write_ini(path, cfg)
    validate_ini(data, path)
    # Normalize copied per-game INIs too. Folder settings are global; retain
    # the copied main configuration rather than stale source path overrides.
    for directory in {data/'inis', data/'gamesettings', targets['gamesettings']}:
        if not directory.is_dir():
            continue
        for item in directory.rglob('*.ini'):
            if item == path:
                continue
            extra = _read_ini(item)
            changed = False
            for section in list(extra.sections()):
                if section.casefold() == 'folders':
                    extra.remove_section(section)
                    changed = True
                elif section.casefold() == 'memorycards':
                    for key in list(extra[section]):
                        if key.casefold().endswith('filename'):
                            del extra[section][key]
                            changed = True
            if changed:
                write_ini(item, extra)
            validate_ini(data, item)
    return targets


def check_sram(path, role):
    raw = path.read_bytes()
    if len(raw) != 32768:
        raise RuntimeError(f'32 KiB native SRAM required: {path}')
    if not all(struct.unpack_from('<I', raw, b+0x1354)[0] == 0xaa55aa55 and
               struct.unpack_from('<I', raw, b+0x1bc)[0] == role for b in (0, 0x1360)):
        raise RuntimeError(f'prepare native PCB{role+1} SRAM before launch: {path}')
    return raw


def inspect_source(data, manifest, role, *, ini_reader=_read_ini):
    manifest = _local_path(manifest)
    cfg = _read_ini(manifest)
    if (cfg.get('game', 'gameid', fallback='').upper() != 'NM00021' or
            cfg.get('game', 'platform', fallback='') != '256'):
        raise RuntimeError('original NM00021 System 256 manifest required')
    subdir = cfg.get('data', 'subdir', fallback='NM00021')
    base = source_path(manifest.parent, subdir or '.', 'subdir', directory=True)
    ini = ini_reader(data/'inis/PCSX2.ini')
    cards = source_folder(data, ini, 'MemoryCards', 'memcards')
    try:
        cards = _local_path(cards, directory=True)
    except (OSError, ValueError) as exc:
        raise ValueError(f'Cobra source Folders/MemoryCards={str(cards)!r}: {exc}') from exc
    assets = {}
    for key, default, folder in (('elf', 'boot.elf', base),
                                 ('mediasrc', 'NM00021.chd', base),
                                 ('sram', 'sram.bin', base),
                                 ('dongle', 'NM00021.ps2', cards),
                                 ('card', '', cards)):
        value = cfg.get('data', key, fallback=default)
        if key == 'card' and not value:
            continue
        path = source_path(folder, value, key)
        if path.stat().st_size == 0:
            raise ValueError(f'Cobra source {key} is empty: {path}')
        assets[key] = path
    check_sram(assets['sram'], role)
    return cfg, assets


def copy_manifest(root, data, cfg, assets):
    """Copy selected original files, not an entire external ROM directory."""
    if any(overlap(root, p) for p in assets.values()):
        raise ValueError('private output overlaps source game assets')
    folder = root/'pinelink-cobra-game'
    folder.mkdir()
    game = folder/'assets'
    game.mkdir()
    ini = validate_ini(data, data/'inis/PCSX2.ini')
    cards = checked_relative(data, ini.get('Folders', 'MemoryCards', fallback='memcards'), directory=True)
    cards.mkdir(parents=True, exist_ok=True)
    cfg.set('data', 'subdir', 'assets')
    names = {'elf': 'boot.elf', 'mediasrc': 'media.chd', 'sram': 'sram.bin',
             'dongle': 'pinelink-native-dongle.ps2', 'card': 'pinelink-native-card.ps2'}
    for key, path in assets.items():
        # Use the source media's extension, not a fabricated file format.
        name = 'media'+path.suffix.lower() if key == 'mediasrc' else names[key]
        dest = (cards if key in ('dongle', 'card') else game)/name
        _copy_file(path, dest, path.stat())
        cfg.set('data', key, name)
    target = folder/'cobra.acgame'
    with target.open('x', encoding='utf-8', newline='') as f:
        cfg.write(f, space_around_delimiters=False)
    validate_arcade(root, target)
    if not ini.has_section('MemoryCards'):
        ini.add_section('MemoryCards')
    for slot, key in ((1, 'dongle'), (2, 'card')):
        setting = f'Slot{slot}_Filename'
        for existing in tuple(ini['MemoryCards']):
            if existing.casefold() == setting.casefold():
                del ini['MemoryCards'][existing]
        ini['MemoryCards'][setting] = cfg.get('data', key, fallback='')
    write_ini(data/'inis/PCSX2.ini', ini)
    validate_ini(data, data/'inis/PCSX2.ini')
    return target
