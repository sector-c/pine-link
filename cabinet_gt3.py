"""Relocatable Linux GT3 disposable cabinet groups; no relay or guest changes."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sys

from cabinet_prepare import (checked, config, create_dir, digest, encoded,
                             media_reference, set_value, stamp, SETTINGS)
from cabinet_settings import settings_inventory, EXTRA_TUNING
from cabinet_launch import resolve_reference
from cabinet_migrate import inventory, copy_checked, write_new
from cabinet_preflight import FOLDERS
from platforms.windows_paths import component, overlap, scan_tree
from platforms import get_backend

METADATA = 'pine_gt3_group.json'
PENDING = 'pine_run_pending.json'
LOCK = 'pine_group.lock'


def file_hash(path):
    before = stamp(path)
    with path.open('rb') as handle:
        value = digest(handle).hex()
    if stamp(path) != before:
        raise RuntimeError('GT3 asset changed during verification')
    return value


def validate_folders(cfg):
    for key in FOLDERS:
        default = {'UserResources': 'resources', 'Snapshots': 'snaps', 'Savestates': 'sstates', 'MemoryCards': 'memcards'}.get(key, key.lower())
        if cfg.get('Folders', key, fallback=default) != default:
            raise ValueError(f'GT3 template uses non-default folder: {key}')
    for key, value in cfg.items('Folders') if cfg.has_section('Folders') else ():
        if key not in FOLDERS:
            raise ValueError(f'unsupported GT3 folder key: {key}')


def private_root(path):
    root = checked(path, True)
    info = root.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError('GT3 generated group requires private current-user directories')
    return root


def profile_settings(root, *, extra_tuning=False):
    ini = checked(root/'inis/PCSX2.ini')
    text = ini.read_text(encoding='utf-8-sig')
    source = config(text, {'Folders', 'Filenames', 'MemoryCards', 'EmuCore'})
    # External assets require the existing explicit launcher.
    validate_folders(source)
    cfg = config(text, SETTINGS | (EXTRA_TUNING if extra_tuning else set()))
    for section in cfg.sections():
        for key in list(cfg[section]):
            if key.casefold().endswith(('path', 'directory', 'filename')) or key.casefold() in ('mainwindowgeometry', 'mainwindowstate'):
                del cfg[section][key]
    bios = source.get('Filenames', 'BIOS', fallback='')
    component(bios)
    checked(root/'bios'/bios)
    set_value(cfg, 'Filenames', 'BIOS', bios)
    if source.has_section('MemoryCards'):
        for key, value in source['MemoryCards'].items():
            if key.casefold().endswith('filename') and value:
                component(value)
            set_value(cfg, 'MemoryCards', key, value)
    for key, value in {'EnablePINE':'true', 'EnableCheats':'false', 'EnablePatches':'false',
                       'EnableWidescreenPatches':'false', 'EnableNoInterlacingPatches':'false',
                       'SaveStateOnShutdown':'false'}.items():
        set_value(cfg, 'EmuCore', key, value)
    for key in ('StartPaused', 'PauseOnFocusLoss'):
        set_value(cfg, 'UI', key, 'false')
    return cfg, settings_inventory(text, cfg, root)


def prepare(output, executable, isos, templates, *, confirmed=False, embed_media=False, extra_tuning=False):
    if not sys.platform.startswith('linux') or not confirmed:
        raise ValueError('Linux and explicitly stopped disposable template confirmation required')
    output = Path(output).absolute()
    checked(output.parent, True)
    component(output.name)
    if not output.name.startswith('pine_') or output.exists() or output.is_symlink():
        raise ValueError('new pine_ GT3 group required')
    exe = checked(executable)
    if not os.access(exe, os.X_OK):
        raise ValueError('executable PCSX2 required')
    roots = tuple(checked(p, True) for p in templates)
    if not 2 <= len(roots) <= 8 or any(overlap(a,b) for i,a in enumerate(roots) for b in roots[i+1:]):
        raise ValueError('2..8 independent template directories required')
    if len(isos) == 1:
        isos = tuple(isos)*len(roots)
    if len(isos) != len(roots):
        raise ValueError('one ISO or one ISO per cabinet required')
    isos = tuple(checked(p) for p in isos)
    if any(p.suffix.casefold() != '.iso' for p in isos):
        raise ValueError('GT3 ISO files required')
    if any(overlap(output, p) for p in (*roots, exe, *isos)):
        raise ValueError('destination must be outside all original files and profiles')
    hashes = {p: file_hash(p) for p in set(isos)}
    if len(set(hashes.values())) != 1:
        raise ValueError('GT3 ISO SHA-256 mismatch')
    snapshots = [inventory(root) for root in roots]
    configs = [profile_settings(root, extra_tuning=extra_tuning) for root in roots]
    create_dir(output)
    write_new(output/PENDING, b'{"preparation_incomplete":true}\n')
    rows = []
    for i, (root, iso, snapshot, (cfg, report)) in enumerate(zip(roots, isos, snapshots, configs), 1):
        profile = output/f'pine_gt3_cabinet{i}'
        create_dir(profile)
        for rel, (directory, expected) in sorted(snapshot.items(), key=lambda x: len(x[0].parts)):
            if rel == Path('.') or rel.parts[0] not in ('bios', 'memcards'):
                continue
            target = profile/rel
            if directory:
                target.mkdir()
            else:
                copy_checked(root/rel, target, expected)
        (profile/'inis').mkdir()
        set_value(cfg, 'EmuCore', 'PINESlot', 28010+i)
        write_new(profile/'inis/PCSX2.ini', encoded(cfg))
        selected = iso
        if embed_media:
            selected = profile/'pine_game.iso'
            from cabinet_migrate import signature
            copy_checked(iso, selected, signature(iso.stat()))
        rows.append({'profile': profile.relative_to(output).as_posix(),
                     'iso': media_reference(selected, output), 'embedded': embed_media,
                     'sha256': hashes[iso], 'settings_inventory': report})
    if any(inventory(root) != snap for root,snap in zip(roots,snapshots)):
        raise RuntimeError('GT3 template changed during copy')
    metadata = {'schema':1, 'game':'gt3.u.110', 'disposable':True,
                'executable':media_reference(exe, output), 'cabinets':rows,
                'native_gameplay_qualified':False}
    write_new(output/METADATA, json.dumps(metadata, indent=2).encode('utf-8'))
    resolve_group(output, allow_pending=True)
    (output/PENDING).unlink()
    return metadata


def resolve_group(group, *, allow_pending=False):
    group = private_root(group)
    if not group.name.startswith('pine_'):
        raise ValueError('GT3 pine_ group required')
    if not allow_pending and ((group/PENDING).exists() or (group/PENDING).is_symlink()):
        raise ValueError('GT3 group has unresolved pending run or preparation')
    metadata = json.loads(checked(group/METADATA).read_text(encoding='utf-8'))
    if (metadata.get('schema') != 1 or metadata.get('game') != 'gt3.u.110' or
            metadata.get('disposable') is not True or not 2 <= len(metadata['cabinets']) <= 8):
        raise ValueError('unsupported GT3 cabinet group')
    exe = checked(resolve_reference(group, metadata['executable']))
    if not os.access(exe, os.X_OK) or group in exe.parents:
        raise ValueError('external executable PCSX2 required')
    profiles, isos, hashes = [], [], {}
    for i,row in enumerate(metadata['cabinets'],1):
        expected = f'pine_gt3_cabinet{i}'
        if row['profile'] != expected:
            raise ValueError('GT3 profile path mismatch')
        profile = private_root(group/expected)
        for rel,directory,info in scan_tree(profile):
            if rel.parts[0].casefold() == 'gamesettings' and not directory and rel.suffix.casefold() == '.ini':
                raise ValueError('GT3 per-game overrides require separate qualification')
        # Generated INIs must retain their isolation and original-game gates.
        cfg = config(checked(profile/'inis/PCSX2.ini').read_text(encoding='utf-8-sig'), {'Folders','Filenames','MemoryCards','EmuCore'})
        validate_folders(cfg)
        if not cfg.getboolean('EmuCore','EnablePINE',fallback=False) or cfg.getint('EmuCore','PINESlot') != 28010+i:
            raise ValueError('GT3 cabinet PINE settings changed')
        for key in ('EnableCheats','EnablePatches','EnableWidescreenPatches','EnableNoInterlacingPatches','SaveStateOnShutdown'):
            if cfg.getboolean('EmuCore',key,fallback=True):
                raise ValueError('GT3 managed compatibility setting changed')
        component(cfg.get('Filenames','BIOS'))
        checked(profile/'bios'/cfg.get('Filenames','BIOS'))
        if cfg.has_section('MemoryCards'):
            for key,value in cfg['MemoryCards'].items():
                if key.casefold().endswith('filename') and value:
                    component(value)
        iso = checked(resolve_reference(group,row['iso']))
        if iso.suffix.casefold() != '.iso' or (row['embedded'] is True and iso != profile/'pine_game.iso') or (row['embedded'] is False and group in iso.parents) or type(row['embedded']) is not bool:
            raise ValueError('invalid GT3 ISO binding')
        if iso not in hashes:
            hashes[iso] = file_hash(iso)
        if hashes[iso] != row['sha256']:
            raise ValueError('GT3 ISO SHA-256 mismatch')
        profiles.append(profile); isos.append(iso)
    if len(set(hashes.values())) != 1:
        raise ValueError('GT3 ISO SHA-256 mismatch')
    return exe, tuple(isos), tuple(profiles)


@contextmanager
def group_lease(group):
    if not sys.platform.startswith('linux'):
        raise ValueError('GT3 cabinet groups currently require Linux')
    group = private_root(group)
    if not group.name.startswith('pine_'):
        raise ValueError('GT3 pine_ group required')
    backend = get_backend()
    # This guards cooperating PiNE.LINK launchers, not manually started VMs.
    lock = backend.lock_profile(group/LOCK)
    try:
        resolved = resolve_group(group)
        write_new(group/PENDING, b'{"managed_run":true}\n')
        completed = []
        yield resolved, completed
        if completed == [0]:
            (group/PENDING).unlink()
    finally:
        backend.unlock_profile(lock)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--pcsx2', type=Path, required=True)
    p.add_argument('--iso', type=Path, nargs='+', required=True)
    p.add_argument('--profiles', type=Path, nargs='+', required=True)
    p.add_argument('--confirm-inactive-disposable', action='store_true', required=True)
    p.add_argument('--embed-media', action='store_true')
    p.add_argument('--copy-extra-tuning', action='store_true')
    args = p.parse_args(argv)
    try:
        report = prepare(args.output, args.pcsx2, args.iso, args.profiles,
                         confirmed=args.confirm_inactive_disposable, embed_media=args.embed_media,
                         extra_tuning=args.copy_extra_tuning)
        print(json.dumps(report, indent=2))
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        p.exit(1, f'GT3 cabinet preparation rejected: {exc}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
