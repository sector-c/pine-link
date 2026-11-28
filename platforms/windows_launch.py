"""Read-only preflight for stock PCSX2/PCSX2X6 Windows launch arguments.

Does not launch, change settings, reserve ports, or authorize guest writes.
Existing profile ACL/parent trust and effective emulator paths require separate proof.
"""
import configparser
from dataclasses import dataclass
from pathlib import Path
import stat
import os
import re
from .windows_paths import checked_relative, scan_tree
from .windows_profiles import validate_ini, validate_arcade


@dataclass(frozen=True)
class LaunchPlan:
    argv: tuple[str, ...]
    profile: Path
    port: int
    data_root: Path | None = None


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


def identify_emulator(path):
    """Resolve an explicit executable or a single recognized executable in a local install.

    Do not search PATH, recurse, guess between variants, or launch probes.
    Names are discovery hints, not binary fingerprints or trust evidence.
    """
    path = Path(path)
    if path.is_dir():
        directory = _local_path(path, directory=True)
        pattern = re.compile(r'pcsx2(?:x6)?(?:[-_](?:qt|qtx64|x64|avx2|sse4|sse4[._]1))*\.exe', re.I)
        candidates = sorted(p for p in directory.iterdir() if pattern.fullmatch(p.name))
        if len(candidates) != 1:
            raise ValueError('installation must contain exactly one recognized emulator executable')
        path = candidates[0]
    executable = _local_path(path)
    if executable.suffix.lower() != '.exe':
        raise ValueError('Windows emulator executable required')
    return executable


def _cobra_data_root(root, game):
    """Stock PCSX2x6 0.2.22 appends PCSX2x6 to -datapath.

    The cabinet wrapper remains the lock/environment root. The actual emulator
    data directory is a distinct child, not the wrapper's flat inis folder.
    """
    if game.suffix.casefold() != '.acgame':
        return None, None
    manifest = validate_arcade(root, game)
    if manifest.get('game', 'gameid', fallback='').upper() != 'NM00021':
        return None, None
    data = _local_path(root/'PCSX2x6', directory=True)
    if (root/'inis'/'PCSX2.ini').exists():
        raise ValueError('ambiguous Cobra data root: use cabinet/PCSX2x6/inis/PCSX2.ini')
    return data, manifest


def _validate_cobra_assets(data, game, manifest, ini):
    """Check the paths used by stock 0.2.22; never create or alter game data."""
    if ini.getboolean('UI', 'StartPaused', fallback=False):
        raise ValueError('Cobra cold startup requires StartPaused disabled')
    subdir = manifest.get('data', 'subdir', fallback='NM00021')
    basedir = checked_relative(game.parent, subdir, directory=True) if subdir else game.parent
    if not basedir.is_dir():
        raise ValueError('Cobra game asset directory missing')
    for key, default in (('elf', 'boot.elf'), ('mediasrc', 'NM00021.chd')):
        asset = checked_relative(basedir, manifest.get('data', key, fallback=default))
        if not asset.is_file() or asset.stat().st_size == 0:
            raise ValueError(f'Cobra {key} missing or empty')
    sram = checked_relative(basedir, manifest.get('data', 'sram', fallback='sram.bin'))
    # ACSRAM::ReadFile initializes a blank buffer when absent. A short existing
    # file must not be silently treated as fresh (0.2.22 may overwrite it).
    if sram.exists() and (not sram.is_file() or sram.stat().st_size != 32768):
        raise ValueError('existing Cobra SRAM must be exactly 32768 bytes')
    memcards = checked_relative(data, ini.get('Folders', 'MemoryCards', fallback='memcards'),
                                directory=True)
    for key, default in (('dongle', 'NM00021.ps2'), ('card', '')):
        name = manifest.get('data', key, fallback=default)
        if key == 'card' and not name:
            continue
        asset = checked_relative(memcards, name)
        if not asset.is_file() or asset.stat().st_size == 0:
            raise ValueError(f'Cobra {key} missing or empty')


def prepare_launches(executable, profiles_and_games, *, automatic_ports=False):
    """Preflight an explicit two-to-eight cabinet cohort; no side effects."""
    exe = identify_emulator(executable)
    if any((exe.parent/name).exists() or (exe.parent/name).is_symlink()
           for name in ('portable.txt', 'portable.ini')):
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
        cobra_data, cobra_manifest = _cobra_data_root(root, game)
        data = cobra_data if cobra_data is not None else root
        ini = _local_path(data/'inis'/'PCSX2.ini')
        cfg = configparser.ConfigParser(interpolation=None, strict=True)
        with ini.open(encoding='utf-8-sig') as handle:
            cfg.read_file(handle)
        if not cfg.getboolean('EmuCore', 'EnablePINE', fallback=False):
            raise ValueError('PINE must be enabled in each profile')
        port = cfg.getint('EmuCore', 'PINESlot', fallback=0)
        if not 1 <= port <= 65535 or (not automatic_ports and any(p.port == port for p in plans)):
            raise ValueError('explicit distinct TCP PINE ports required')
        # The lock itself is checked by the native exclusive handle primitive.
        # Once held, Windows may refuse metadata access to that one file.
        for rel, directory, _ in scan_tree(root, ignore_root_lock=True):
            candidate = root/rel
            if not directory and data in candidate.parents and candidate.suffix.casefold() == '.ini':
                if candidate.relative_to(data).parts[0].casefold() in {'inis', 'gamesettings'}:
                    validate_ini(data, candidate)
        if cobra_manifest is not None:
            _validate_cobra_assets(data, game, cobra_manifest, cfg)
        argv = (str(exe), '-batch', '-datapath', str(root), '-nofullscreen', '--', str(game))
        plans.append(LaunchPlan(argv, root, port, cobra_data))
    for plan in plans:
        game = Path(plan.argv[-1])
        if any(other.profile in game.parents for other in plans if other is not plan):
            raise ValueError('game path overlaps another writable cabinet profile')
        if game.suffix.lower() == '.acgame':
            validate_arcade(plan.profile, game)
    return tuple(plans)


def set_disposable_port(plan, port):
    """Change only PINESlot in a locked, explicitly disposable profile.

    Keep the original file object/ACL; a failed edit must abort launch.
    Other settings and the original line endings are preserved.
    """
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('invalid reserved port')
    data = plan.data_root if plan.data_root is not None else plan.profile
    ini = _local_path(data/'inis'/'PCSX2.ini')
    with ini.open('r+b') as handle:
        before = handle.read()
        section = None
        changed = 0
        lines = before.splitlines(keepends=True)
        for i, line in enumerate(lines):
            header = re.fullmatch(rb'\s*\[([^\]]+)\]\s*', line.removeprefix(b'\xef\xbb\xbf'))
            if header:
                section = header[1]
            if section != b'EmuCore':
                continue
            match = re.fullmatch(rb'([ \t]*PINESlot[ \t]*=[ \t]*)([0-9]+)([ \t]*(?:\r\n|\n|\r)?)', line)
            if match:
                if int(match[2]) != plan.port:
                    raise RuntimeError('PINE slot changed before allocation')
                lines[i] = match[1] + str(port).encode('ascii') + match[3]
                changed += 1
        if changed != 1:
            raise ValueError('expected exactly one explicit EmuCore/PINESlot line')
        after = b''.join(lines)
        handle.seek(0)
        handle.write(after)
        handle.truncate()
        handle.flush()
        os.fsync(handle.fileno())
