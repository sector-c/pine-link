"""Fresh, private, per-cabinet copies for the WIN-05 qualification cohort.

Templates are user-owned, explicitly inactive, and never edited or removed.
Only generated roots can be discarded. A trusted parent and trusted emulator
are required; this is not a same-account sandbox or relay admission gate.
"""
import configparser
import os
from pathlib import Path
import shutil
import time
import uuid

from .windows_paths import (checked_relative, identity, local_directory,
                            overlap, relative_parts, scan_tree)
from .windows_profile import create_private_directory

_VOLATILE = {'logs', 'cache', 'caches', 'temp', 'tmp',
             '.pinelink-qualification.lock'}
_PRIVATE_ENV = {'TEMP': 'temp', 'TMP': 'temp', 'APPDATA': 'appdata',
                'LOCALAPPDATA': 'localappdata'}


def _read_ini(path):
    cfg = configparser.ConfigParser(interpolation=None, strict=True)
    cfg.optionxform = str
    with path.open(encoding='utf-8-sig') as f:
        cfg.read_file(f)
    for section in cfg.sections():
        names = list(cfg[section])
        if len({k.casefold() for k in names}) != len(names):
            raise ValueError(f'case-insensitive duplicate option in {path}')
    if cfg.defaults():
        raise ValueError(f'INI defaults are not supported: {path}')
    if len({s.casefold() for s in cfg.sections()}) != len(cfg.sections()):
        raise ValueError(f'case-insensitive duplicate section in {path}')
    return cfg


def validate_ini(root, path):
    cfg = _read_ini(path)
    for section in cfg.sections():
        if section.casefold() == 'folders':
            for value in cfg[section].values():
                checked_relative(root, value, directory=True)
        if section.casefold() == 'memorycards':
            for key, value in cfg[section].items():
                if key.casefold().endswith('filename') and value:
                    relative_parts(value)
    return cfg


def validate_arcade(root, game):
    """Restrict known PCSX2x6 manifest paths to the private game/profile tree."""
    if root not in game.parents:
        raise ValueError('arcade manifest and assets must be inside the cabinet template')
    cfg = _read_ini(game)
    gameid = cfg.get('game', 'gameid', fallback='')
    if not gameid:
        raise ValueError('arcade gameid required')
    if len(relative_parts(gameid)) != 1:
        raise ValueError('arcade gameid must be a simple component')
    for section in cfg.sections():
        for key, value in cfg[section].items():
            if key.casefold() in {'elf', 'subdir', 'dongle', 'card', 'mediasrc', 'sram'} and value:
                if len(relative_parts(value)) != 1:
                    raise ValueError(f'arcade {key} must be a local filename/component')
    # The emulator resolves these filenames relative to the manifest/subdir or
    # the profile memory-card directory. The entire template is copied.
    # Effective paths of the exact emulator build still require live proof.
    return cfg


def _stamp(info):
    return identity(info), info.st_size, info.st_mtime_ns


def _copy_file(source, destination, expected):
    with source.open('rb') as src:
        if _stamp(os.fstat(src.fileno())) != _stamp(expected):
            raise RuntimeError(f'template file changed: {source}')
        with destination.open('xb') as dst:
            shutil.copyfileobj(src, dst, length=1024*1024)
        if _stamp(os.fstat(src.fileno())) != _stamp(expected):
            raise RuntimeError(f'template file changed during copy: {source}')


def _copy_tree(source, destination):
    entries = scan_tree(source)
    for rel, directory, info in sorted(entries, key=lambda e: len(e[0].parts)):
        if rel.parts[0].casefold() in _VOLATILE:
            continue
        target = destination / rel
        if directory:
            target.mkdir()
        else:
            _copy_file(source / rel, target, info)
    after = scan_tree(source)
    before_stamps = {rel: (directory, _stamp(info)) for rel, directory, info in entries}
    after_stamps = {rel: (directory, _stamp(info)) for rel, directory, info in after}
    if before_stamps != after_stamps:
        raise RuntimeError('template tree changed while provisioning')


def _configure(root, slot):
    ini = root/'inis'/'PCSX2.ini'
    cfg = validate_ini(root, ini)
    if not cfg.has_section('EmuCore'):
        raise ValueError('template must contain the EmuCore section')
    for key in ('EnablePINE', 'PINESlot'):
        for existing in tuple(cfg['EmuCore']):
            if existing.casefold() == key.casefold():
                del cfg['EmuCore'][existing]
    cfg['EmuCore']['EnablePINE'] = 'true'
    cfg['EmuCore']['PINESlot'] = str(slot)
    with ini.open('w', encoding='utf-8', newline='') as f:
        cfg.write(f, space_around_delimiters=False)
    for dirname in {'temp', 'appdata', 'localappdata', 'logs', 'cache', 'memcards'}:
        (root/dirname).mkdir(exist_ok=True)
    # Game-specific INIs can also override folders and memory-card names.
    for rel, directory, _ in scan_tree(root):
        if not directory and rel.suffix.casefold() == '.ini' and rel.parts[0].casefold() in {'inis', 'gamesettings'}:
            validate_ini(root, root/rel)


class GeneratedProfiles:
    """One unique group, never adopts an existing directory.

    Call discard only after all associated jobs and locks are confirmed closed.
    Default caller policy is to retain generated data for recovery/inspection.
    """
    def __init__(self, parent, *, create=create_private_directory, name=None):
        self.parent = local_directory(parent)
        self.root = create(self.parent, 'pinelink-'+uuid.uuid4().hex if name is None else name)
        self._identity = identity(self.root.stat())
        self._create = create
        self.pairs = ()
        self.environments = {}
        self._used = False
        self._discarded = False

    def provision(self, templates_and_games):
        if self._used or self._discarded:
            raise RuntimeError('fresh generated profile group required')
        self._used = True
        pairs = tuple(templates_and_games)
        if not 2 <= len(pairs) <= 8:
            raise ValueError('two to eight templates and games required')
        sources = []
        for template, game in pairs:
            source = local_directory(template)
            if overlap(source, self.root):
                raise ValueError('template overlaps generated group')
            game = Path(game)
            if not game.is_absolute() or '..' in game.parts:
                raise ValueError('absolute game path required')
            game_parent = local_directory(game.parent)
            game = checked_relative(game_parent, game.name)
            if not game.is_file():
                raise ValueError('game file required')
            if game.suffix.casefold() not in {'.iso', '.chd', '.acgame'}:
                raise ValueError('ISO, CHD or arcade manifest required')
            if game.suffix.casefold() == '.acgame':
                validate_arcade(source, game)
            sources.append((source, game))
        generated = []
        for index, (source, game) in enumerate(sources):
            root = self._create(self.root, f'cabinet-{index+1}')
            _copy_tree(source, root)
            _configure(root, 28011+index)
            if source in game.parents:
                game = root/game.relative_to(source)
                if not game.is_file():
                    raise ValueError('game is absent from generated copy')
            elif any(other in game.parents for other, _ in sources):
                raise ValueError('game overlaps another cabinet template')
            if game.suffix.casefold() == '.acgame':
                validate_arcade(root, game)
            scan_tree(root)
            generated.append((root, game))
            self.environments[root] = {key: str(root/name) for key, name in _PRIVATE_ENV.items()}
        self.pairs = tuple(generated)
        return self.pairs

    def discard(self, *, cleanup_confirmed=False, attempts=5, sleep=time.sleep):
        if self._discarded:
            return
        if cleanup_confirmed is not True:
            raise RuntimeError('confirmed job and lock disposal required')
        if type(attempts) is not int or not 1 <= attempts <= 10:
            raise ValueError('invalid cleanup retry count')
        for attempt in range(attempts):
            root = local_directory(self.root)
            if root.parent != self.parent or identity(root.stat()) != self._identity:
                raise RuntimeError('generated group identity changed; refusing deletion')
            scan_tree(root)
            try:
                shutil.rmtree(root)
            except PermissionError:
                if attempt+1 == attempts:
                    raise
                sleep(.1*(attempt+1))
            else:
                self._discarded = True
                return
