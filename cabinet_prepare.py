"""Copy-only Cobra cabinet preparation; no emulator launch or relay admission."""
import argparse
import configparser
import io
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat

from cabinet_preflight import FOLDERS, inspect, portable_root
from cabinet_settings import EXTRA_TUNING, settings_inventory
from cobra_sram import load_table, prepare as prepare_sram
from cobra_dongle import dongle_table

RUNTIME_DIRS = ('resources', 'platforms', 'QTPlugins', 'imageformats', 'styles', 'translations',
                'iconengines', 'tls', 'multimedia', 'networkinformation', 'generic',
                'sqldrivers', 'audio', 'bearer', 'mediaservice')
SETTINGS = {'UI', 'EmuCore/GS', 'SPU2/Output', 'InputSources', 'Hotkeys', 'Pad',
            'JVS', 'RawInput', *(f'Pad{i}' for i in range(1, 9)), 'USB1', 'USB2'}


def checked(path, directory=False, allow_empty=False):
    path = Path(path).absolute()
    if '..' in path.parts or str(path).startswith('\\\\'):
        raise ValueError('local absolute path without traversal required')
    for part in (*reversed(path.parents), path):
        st = part.lstat()
        if stat.S_ISLNK(st.st_mode) or getattr(st, 'st_file_attributes', 0) & 0x400:
            raise ValueError(f'linked or reparse path refused: {part}')
    if directory:
        if not path.is_dir():
            raise ValueError(f'directory required: {path}')
    elif not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or (not allow_empty and st.st_size == 0):
        raise ValueError(f'nonempty independent regular file required: {path}')
    return path.resolve(strict=True)


def digest(handle):
    result = hashlib.sha256()
    for chunk in iter(lambda: handle.read(1024 * 1024), b''):
        result.update(chunk)
    return result.digest()


def media_reference(path, base):
    """Prefer relative paths on the same volume; other drives need absolute paths."""
    try:
        return Path(os.path.relpath(path, base)).as_posix()
    except ValueError:  # Windows different drives
        return Path(path).as_posix()


def stamp(path):
    st = path.stat()
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)


def config(text, sections=None):
    if sections is not None:
        lines, keep = [], False
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith('[') and stripped.endswith(']'):
                keep = stripped[1:-1] in sections
            if keep:
                lines.append(line)
        text = '\n'.join(lines)
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.optionxform = str
    cfg.read_string(text)
    if cfg.defaults() or len({s.casefold() for s in cfg.sections()}) != len(cfg.sections()):
        raise ValueError('ambiguous configuration sections')
    for section in cfg.sections():
        if len({k.casefold() for k in cfg[section]}) != len(cfg[section]):
            raise ValueError('ambiguous configuration keys')
    return cfg


def set_value(cfg, section, key, value):
    if not cfg.has_section(section):
        cfg.add_section(section)
    for old in list(cfg[section]):
        if old.casefold() == key.casefold():
            del cfg[section][old]
    cfg[section][key] = str(value)


def encoded(cfg):
    out = io.StringIO()
    cfg.write(out, space_around_delimiters=False)
    return out.getvalue().encode('utf-8')


def runtime_files(exe):
    """Copy selected program files only, not the original installation's state."""
    root = exe.parent
    yield exe, Path(exe.name)
    # Qt6 uses qt.conf to locate its plugin tree. PCSX2x6 Windows packages
    # commonly keep qwindows.dll under QTPlugins/platforms, not platforms/.
    # Keep both together, without rewriting paths or touching source files.
    qt_config = root / 'qt.conf'
    if qt_config.exists() or qt_config.is_symlink():
        yield checked(qt_config), Path(qt_config.name)
    for path in sorted(root.iterdir()):
        if path.suffix.casefold() == '.dll':
            yield checked(path), Path(path.name)
    for name in RUNTIME_DIRS:
        folder = root / name
        if not folder.exists() and not folder.is_symlink():
            continue
        checked(folder, True)
        for parent, dirs, files in os.walk(folder, followlinks=False):
            for d in dirs:
                checked(Path(parent)/d, True)
            for f in files:
                path = checked(Path(parent)/f)
                yield path, path.relative_to(root)


def build_plan(executables, manifest, cbrload, revision, output, slots=(28011, 28012), *, media_paths=None, embed_media=False, extra_tuning=False, manifest_pcb2=None):
    if len(executables) != 2 or len(slots) != 2 or len(set(slots)) != 2 or any(not 1 <= p <= 65535 for p in slots):
        raise ValueError('two executables and distinct valid PINE slots required')
    if revision not in ('auto', 'jp', 'ex'):
        raise ValueError('unsupported Cobra revision')
    output = Path(output).absolute()
    checked(output.parent, True)
    if not output.name.startswith('pine_') or output.exists() or output.is_symlink():
        raise ValueError('new pine_ output directory required')
    manifests = (checked(manifest), checked(manifest_pcb2 or manifest))
    sources = {path: stamp(path) for path in manifests}
    table = None
    if cbrload is not None:
        cbrload = checked(cbrload)
        sources[cbrload] = stamp(cbrload)
        table = load_table(cbrload.read_bytes(), revision)
    if media_paths is not None and len(media_paths) != 2:
        raise ValueError("two explicit media paths required")
    files, cabinets, media, records = {}, [], [], []
    def add(path, value):
        if path in files:
            raise ValueError(f'generated path collision: {path}')
        files[path] = value
        if isinstance(value, Path):
            sources.setdefault(value, stamp(value))
    for pcb, (executable, slot) in enumerate(zip(executables, slots), 1):
        exe = checked(executable)
        if exe.suffix.casefold() != '.exe':
            raise ValueError('explicit Windows PCSX2x6 executable required')
        for marker in (exe.parent/'portable.ini', exe.parent/'portable.txt'):
            if marker.exists() or marker.is_symlink():
                checked(marker, allow_empty=True)
        root = checked(portable_root(exe.parent), True)
        if output == root or root in output.parents or output in root.parents or exe.parent in output.parents:
            raise ValueError('output must be outside original emulator installations')
        ini = checked(root/'inis'/'PCSX2.ini')
        sources[ini] = stamp(ini)
        text = ini.read_text(encoding='utf-8-sig')
        manifest = manifests[pcb-1]
        original = manifest.read_text(encoding='utf-8-sig')
        state = inspect(text, original, str(root), str(manifest), os.name == 'nt')
        if media_paths is not None:
            state['assets']['chd'] = media_paths[pcb-1]
        assets = {k: checked(v) for k, v in state['assets'].items() if not k.startswith('configured_')}
        if not all(k in assets for k in ('bios', 'dongle', 'sram', 'elf', 'chd')):
            raise ValueError('explicit BIOS, dongle, SRAM, ELF and CHD required')
        chd = assets['chd']
        with chd.open('rb') as handle:
            if handle.read(8) != b'MComprHD':
                raise ValueError('CHD header mismatch')
        media.append(chd)
        sources[chd] = stamp(chd)
        src_dongle = assets['dongle']
        sources.setdefault(src_dongle, stamp(src_dongle))
        if cbrload is None:
            revision, table = dongle_table(src_dongle.read_bytes(), revision)
        src_sram = assets['sram']
        sources.setdefault(src_sram, stamp(src_sram))
        sram = prepare_sram(src_sram.read_bytes(), table, pcb)
        directory = Path(f'pine_cabinet_pcb{pcb}')
        name = f'pine_NM00021_pcb{pcb}.acgame'
        dongle = f'pine_dongle_pcb{pcb}.ps2'
        sram_name = f'pine_sram_pcb{pcb}.bin'
        game_dir = directory/'pine_game'
        for source, relative in runtime_files(exe):
            add(directory/relative, source)
        add(directory/'portable.ini', b'')
        add(directory/'bios'/assets['bios'].name, assets['bios'])
        for extension in ('.nvm', '.mec'):
            sidecar = assets['bios'].with_suffix(extension)
            if sidecar.exists() or sidecar.is_symlink():
                add(directory/'bios'/sidecar.name, checked(sidecar))
        add(directory/'memcards'/dongle, assets['dongle'])
        if 'card' in assets:
            add(directory/'memcards'/f'pine_card_pcb{pcb}.ps2', assets['card'])
        add(game_dir/'boot.elf', assets['elf'])
        add(game_dir/sram_name, sram)
        selected = output/game_dir/'pine_media.chd' if embed_media else chd
        if embed_media:
            add(game_dir/'pine_media.chd', chd)
        records.append({'reference': media_reference(selected, output), 'storage': 'embedded' if embed_media else 'external'})
        game = config(original)
        for key, value in {'subdir': 'pine_game', 'elf': 'boot.elf', 'mediasrc': media_reference(selected, output/game_dir),
                           'sram': sram_name, 'dongle': dongle,
                           'card': f'pine_card_pcb{pcb}.ps2' if 'card' in assets else ''}.items():
            set_value(game, 'data', key, value)
        add(directory/name, encoded(game))
        cfg = config(text, SETTINGS | (EXTRA_TUNING if extra_tuning else set()))
        # UI window placement is tied to the original display topology.
        # Keeping it can move the window offscreen after a portable relocation.
        if cfg.has_section('UI'):
            for key in list(cfg['UI']):
                if key.casefold() in ('mainwindowgeometry', 'mainwindowstate'):
                    del cfg['UI'][key]
        # Do not inherit custom external dump, bezel or font paths.
        for section in cfg.sections():
            for key in list(cfg[section]):
                if key.casefold().endswith(('path', 'directory', 'filename')):
                    del cfg[section][key]
        for key in FOLDERS:
            set_value(cfg, 'Folders', key, {'Bios': 'bios', 'MemoryCards': 'memcards',
                       'UserResources': 'resources', 'Snapshots': 'snaps', 'Savestates': 'sstates'}.get(key, key.lower()))
        for key, value in {'EnablePINE': 'true', 'PINESlot': slot, 'SaveStateOnShutdown': 'false'}.items():
            set_value(cfg, 'EmuCore', key, value)
        for key in ('StartPaused', 'PauseOnFocusLoss'):
            set_value(cfg, 'UI', key, 'false')
        set_value(cfg, 'Filenames', 'BIOS', assets['bios'].name)
        set_value(cfg, 'MemoryCards', 'Slot1_Filename', dongle)
        set_value(cfg, 'MemoryCards', 'Slot2_Filename', f'pine_card_pcb{pcb}.ps2' if 'card' in assets else '')
        add(directory/'inis'/'PCSX2.ini', encoded(cfg))
        cabinets.append({'pcb': pcb, 'slot': slot, 'directory': directory.as_posix(),
                         'manifest': (directory/name).as_posix(),
                         'settings_inventory': settings_inventory(text, cfg, root),
                         'argv': [(directory/exe.name).as_posix(), '-batch', '-nofullscreen', '--', (directory/name).as_posix()]})
    shared = os.path.samefile(*media)
    if media_paths is None and not shared:
        raise ValueError('selected cabinets must reference the same CHD')
    hashes = []
    for path in media:
        if hashes and path == media[0]:
            hashes.append(hashes[0])
            continue
        with path.open('rb') as handle:
            hashes.append(digest(handle).hex())
        if stamp(path) != sources[path]:
            raise RuntimeError('CHD changed during preparation preview')
    if len(set(hashes)) != 1:
        raise ValueError('cabinet CHD SHA-256 mismatch')
    schema = 3 if embed_media or not shared else 2
    for record, sha in zip(records, hashes):
        record['sha256'] = sha
    report = {'schema': schema, 'revision': revision, 'cabinets': cabinets,
              'media': records if schema == 3 else {'reference': records[0]['reference'], 'sha256': hashes[0]},
              'files_to_create': [str(p) for p in files], 'shared_chd_copied': False, 'embedded_chd_copies': 2 if embed_media else 0,
              'ready_for_relay': False, 'native_windows_qualified': False,
              'limitations': ['Selected settings and runtime files only; per-game INIs and extra plugins not copied',
                              ('Local dongle executable and native checksum table verified; emulator version not proven'
                               if cbrload is None else 'Research ELF verified independently; dongle association and emulator version not proven'),
                              'No process ownership, port reservation or live launch qualification']}
    if any(stamp(path) != before for path, before in sources.items()):
        raise RuntimeError('source changed during preparation preview')
    return report, files, sources


def create_dir(path):
    if os.name == 'nt':
        from platforms.windows_profile import create_private_directory
        create_private_directory(path.parent, path.name)
    else:
        path.mkdir(mode=0o700)


def provision(output, report, files, sources):
    output = Path(output).absolute()
    if any(stamp(checked(p)) != expected for p, expected in sources.items()):
        raise RuntimeError('source changed before preparation')
    if not output.name.startswith('pine_') or report.get('schema') not in (2, 3) or any(c['directory'] != f'pine_cabinet_pcb{i}' for i, c in enumerate(report['cabinets'], 1)):
        raise ValueError('output does not match preparation plan')
    if any(p.is_absolute() or '..' in p.parts for p in files):
        raise ValueError('invalid generated relative path')
    create_dir(output)
    for cabinet in report['cabinets']:
        create_dir(output/cabinet['directory'])
    # No automatic deletion on failure: preserve evidence; metadata is written last.
    for relative, value in files.items():
        target = output/relative
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as out:
            if isinstance(value, Path):
                with checked(value).open('rb') as src:
                    shutil.copyfileobj(src, out)
            else:
                out.write(value)
            out.flush()
            os.fsync(out.fileno())
        if isinstance(value, Path):
            if target.stat().st_size != sources[value][2]:
                raise RuntimeError('copied size mismatch')
            with target.open('rb') as copied, checked(value).open('rb') as original:
                if digest(copied) != digest(original):
                    raise RuntimeError('copied digest mismatch')
        elif target.read_bytes() != value:
            raise RuntimeError('generated content mismatch')
    if any(stamp(checked(p)) != expected for p, expected in sources.items()):
        raise RuntimeError('source changed during preparation; incomplete output retained')
    with (output/'pine_session.json').open('x', encoding='utf-8') as out:
        json.dump(report, out, indent=2)
        out.flush()
        os.fsync(out.fileno())


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--emulators', nargs=2, type=Path, required=True)
    p.add_argument('--manifest', type=Path, required=True)
    p.add_argument('--manifest-pcb2', type=Path, help='optional independent PCB2 manifest and SRAM')
    p.add_argument('--cbrload', type=Path, help='legacy research-only ELF verification override')
    p.add_argument('--revision', choices=('auto', 'jp', 'ex'), default='auto')
    p.add_argument('--output', type=Path, default=Path(__file__).resolve().parent/'pine_cabinets')
    p.add_argument('--slots', type=int, nargs=2, default=(28011, 28012))
    p.add_argument('--media', type=Path, nargs=2, metavar=('PCB1', 'PCB2'), help='explicit compatible source CHDs, one per cabinet')
    p.add_argument('--copy-extra-tuning', action='store_true', help='copy selected CPU, speedhack, gamefix and SPU2 tuning (experimental)')
    p.add_argument('--embed-media', action='store_true', help='copy a private CHD into each cabinet')
    p.add_argument('--prepare', action='store_true')
    p.add_argument('--confirm-inactive', action='store_true')
    args = p.parse_args(argv)
    if args.prepare and not args.confirm_inactive:
        p.error('stop both source emulators and confirm inactive before copying')
    try:
        report, files, sources = build_plan(args.emulators, args.manifest, args.cbrload,
                                           args.revision, args.output, args.slots, media_paths=args.media, embed_media=args.embed_media, extra_tuning=args.copy_extra_tuning, manifest_pcb2=args.manifest_pcb2)
        if args.prepare:
            provision(args.output, report, files, sources)
        print(json.dumps(report, indent=2))
    except (OSError, ValueError, RuntimeError, configparser.Error) as exc:
        p.exit(1, f'Cabinet preparation rejected: {exc}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
