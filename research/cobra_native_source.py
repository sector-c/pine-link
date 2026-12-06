"""Resolve trusted existing Cobra assets, then write a private local manifest.

Source paths are read-only inputs; the generated manifest always uses the
strict local-component contract enforced by validate_arcade. No source INI,
manifest, dongle, SRAM or media is edited.
"""
import hashlib
import os
from pathlib import Path, PureWindowsPath
import struct

from platforms.windows_launch import _local_path
from platforms.windows_paths import checked_relative, overlap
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


def check_sram(path, role):
    raw = path.read_bytes()
    if len(raw) != 32768:
        raise RuntimeError(f'32 KiB native SRAM required: {path}')
    if not all(struct.unpack_from('<I', raw, b+0x1354)[0] == 0xaa55aa55 and
               struct.unpack_from('<I', raw, b+0x1bc)[0] == role for b in (0, 0x1360)):
        raise RuntimeError(f'prepare native PCB{role+1} SRAM before launch: {path}')
    return raw


def inspect_source(data, manifest, role):
    manifest = _local_path(manifest)
    cfg = _read_ini(manifest)
    if (cfg.get('game', 'gameid', fallback='').upper() != 'NM00021' or
            cfg.get('game', 'platform', fallback='') != '256'):
        raise RuntimeError('original NM00021 System 256 manifest required')
    subdir = cfg.get('data', 'subdir', fallback='NM00021')
    base = source_path(manifest.parent, subdir or '.', 'subdir', directory=True)
    ini = validate_ini(data, data/'inis/PCSX2.ini')
    cards = checked_relative(data, ini.get('Folders', 'MemoryCards', fallback='memcards'), directory=True)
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
    return target
