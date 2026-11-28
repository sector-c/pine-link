"""Read-only preflight for stock PCSX2/PCSX2X6 Windows launch arguments.

Does not launch, change settings, reserve ports, or authorize guest writes.
Existing profile ACL/parent trust and effective emulator paths require separate proof.
"""
import configparser
from dataclasses import dataclass
from pathlib import Path
import stat


@dataclass(frozen=True)
class LaunchPlan:
    argv: tuple[str, ...]
    profile: Path
    port: int


def _local_path(path, *, directory=False):
    path = Path(path)
    if not path.is_absolute() or '..' in path.parts or str(path).startswith('\\\\'):
        raise ValueError('absolute local path required')
    for part in (*reversed(path.parents), path):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise ValueError('symlink or reparse path not accepted')
    if directory:
        if not path.is_dir():
            raise ValueError('directory required')
    elif not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError('independent regular file required')
    return path.resolve(strict=True)


def prepare_launches(executable, profiles_and_games):
    """Preflight an explicit two-to-eight cabinet cohort; no side effects."""
    exe = _local_path(executable)
    if exe.suffix.lower() != '.exe':
        raise ValueError('Windows emulator executable required')
    if (exe.parent/'portable.txt').exists() or (exe.parent/'portable.txt').is_symlink():
        raise ValueError('portable marker conflicts with explicit data paths')
    pairs = tuple(profiles_and_games)
    if not 2 <= len(pairs) <= 8:
        raise ValueError('two to eight explicit cabinets required')
    plans = []
    for profile, game in pairs:
        root = _local_path(profile, directory=True)
        if any(root == p.profile or root in p.profile.parents or p.profile in root.parents for p in plans):
            raise ValueError('distinct non-nested profiles required')
        if root == exe.parent or root in exe.parents or exe.parent in root.parents:
            raise ValueError('profile overlaps emulator installation')
        game = _local_path(game)
        if game.suffix.lower() not in ('.iso', '.chd', '.acgame'):
            raise ValueError('explicit ISO, CHD or arcade game configuration required')
        ini = _local_path(root/'inis'/'PCSX2.ini')
        cfg = configparser.ConfigParser(interpolation=None, strict=True)
        with ini.open(encoding='utf-8-sig') as handle:
            cfg.read_file(handle)
        if not cfg.getboolean('EmuCore', 'EnablePINE', fallback=False):
            raise ValueError('PINE must be enabled in each profile')
        port = cfg.getint('EmuCore', 'PINESlot', fallback=0)
        if not 1 <= port <= 65535 or any(p.port == port for p in plans):
            raise ValueError('explicit distinct TCP PINE ports required')
        if cfg.has_section('Folders'):
            for folder in cfg['Folders'].values():
                if not folder or Path(folder).is_absolute() or '..' in Path(folder).parts:
                    raise ValueError('profile folder must be local to its data path')
                target = root/folder
                if target.exists():
                    target = _local_path(target, directory=True)
                else:
                    target = target.resolve()
                if root not in target.parents:
                    raise ValueError('profile folder escapes data path')
        argv = (str(exe), '-batch', '-datapath', str(root), '-nofullscreen', '--', str(game))
        plans.append(LaunchPlan(argv, root, port))
    return tuple(plans)
