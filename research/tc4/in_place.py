"""TC4 native beta from the user's existing portable cabinets (no copies).

Same journaled, startup-only INI override as the Cobra native beta
(research.cobra_native_in_place.InPlacePair). Game assets are used in place.
"""
from research.cobra_native_in_place import selected_ini
from research.cobra_native_source import source_folder, source_path
from platforms.windows_launch import _local_path
from platforms.windows_profiles import _read_ini


def startup(role):
    """Keys the paused cold handoff needs; Link as 2P only on cabinet 2."""
    return {'UI': {'StartPaused': 'true', 'PauseOnFocusLoss': 'false'},
            'EmuCore': {'SaveStateOnShutdown': 'false'},
            'Hotkeys': {'FrameAdvance': 'Keyboard/N', 'TogglePause': 'Keyboard/Space'},
            'JVS': {'LightgunLinkAs2P': 'true' if role else 'false'}}


def inspect_source(data, manifest, role, *, ini_reader=selected_ini):
    """Resolve the manifest's own paths (relative or absolute), as PCSX2x6 does."""
    # PCSX2 itself writes repeated keys (e.g. GameList/RecursivePaths), so read
    # only the folder keys we need instead of parsing the whole INI strictly.
    manifest = _local_path(manifest)
    cfg = _read_ini(manifest)
    if (cfg.get('game', 'gameid', fallback='').upper() != 'NM00032' or
            cfg.get('game', 'platform', fallback='').lower() != 'super256'):
        raise RuntimeError('original NM00032 System Super 256 manifest required')
    base = source_path(manifest.parent, cfg.get('data', 'subdir', fallback='NM00032') or '.', 'subdir', directory=True)
    cards = _local_path(source_folder(data, ini_reader(data/'inis/PCSX2.ini'), 'MemoryCards', 'memcards'), directory=True)
    assets = {}
    for key, folder, required in (('elf', base, True), ('mediasrc', base, True),
                                  ('dongle', cards, True), ('sram', base, False)):
        value = cfg.get('data', key, fallback='')
        if not value:
            if required:
                raise ValueError(f'TC4 manifest needs data/{key}: {manifest}')
            continue
        path = source_path(folder, value, key)
        if path.stat().st_size == 0:
            raise ValueError(f'TC4 source {key} is empty: {path}')
        assets[key] = path
    return cfg, assets
