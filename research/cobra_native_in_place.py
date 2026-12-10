"""Opt-in native beta launch using the user's existing portable cabinets.

Only the four startup settings needed by the current cold handoff are
temporarily changed. Original INI bytes are journaled before any write and
restored only after owned processes have been disposed. Game assets are used
in place and may change; this is not the isolated qualification mode.
"""
import configparser
import csv
import io
import os
from pathlib import Path
import re
import subprocess
import time

from platforms.windows_job import launch_owned_job
from platforms.windows_launch import LaunchPlan, _local_path
from platforms.windows_paths import local_directory, overlap
from research.cobra_native_preparation import data_root
from research.cobra_native_source import inspect_source

_HEADER = re.compile(r'^\s*\[([^\]]+)\]\s*(?:[;#].*)?$')
_OPTION = re.compile(r'^\s*([^=;#]+?)\s*=(.*)$')
_STARTUP = {
    'UI': {'StartPaused': 'true', 'PauseOnFocusLoss': 'false'},
    'EmuCore': {'SaveStateOnShutdown': 'false'},
    'Hotkeys': {'TogglePause': 'Keyboard/Space'},
}


def _sections(raw):
    """Split without normalizing any unrelated PCSX2 list-valued entries."""
    text = raw.decode('utf-8-sig')
    sections = [('', [])]
    for line in text.splitlines(keepends=True):
        header = _HEADER.fullmatch(line.rstrip('\r\n'))
        if header:
            sections.append((header.group(1).strip(), [line]))
        else:
            sections[-1][1].append(line)
    return sections


def _option(line):
    match = _OPTION.fullmatch(line.rstrip('\r\n'))
    if not match:
        return None
    return match.group(1).strip().casefold(), match.group(2).strip()


def selected_ini(path):
    """Read only source folder and PINE scalars, not the rest of PCSX2.ini."""
    wanted = {'Folders': ('MemoryCards',), 'EmuCore': ('EnablePINE', 'PINESlot')}
    cfg = configparser.ConfigParser(interpolation=None)
    for name, keys in wanted.items():
        matches = [lines for section, lines in _sections(path.read_bytes())
                   if section.casefold() == name.casefold()]
        if len(matches) > 1:
            raise ValueError(f'ambiguous {name} section in {path}')
        if not matches:
            continue
        cfg.add_section(name)
        for key in keys:
            values = [item[1] for line in matches[0][1:]
                      if (item := _option(line)) and item[0] == key.casefold()]
            if len(values) > 1:
                raise ValueError(f'ambiguous {name}/{key} in {path}')
            if values:
                cfg.set(name, key, values[0])
    return cfg


def startup_ini(raw, startup=None):
    """Set only trial-specific keys; preserve comments, lists and BOM."""
    startup = _STARTUP if startup is None else startup
    sections = _sections(raw)
    newline = '\r\n' if b'\r\n' in raw else '\n'
    for name, values in startup.items():
        matches = [lines for section, lines in sections
                   if section.casefold() == name.casefold()]
        if len(matches) > 1:
            raise ValueError(f'ambiguous startup section: {name}')
        if not matches:
            lines = [f'[{name}]{newline}']
            sections.append((name, lines))
        else:
            lines = matches[0]
        keys = {key.casefold() for key in values}
        lines[1:] = [line for line in lines[1:]
                     if not ((item := _option(line)) and item[0] in keys)]
        if not lines[-1].endswith(('\r', '\n')):
            lines[-1] += newline
        lines.extend(f'{key}={value}{newline}' for key, value in values.items())
    result = ''
    for _, lines in sections:
        if lines and result and not result.endswith(('\n', '\r')):
            result += newline
        result += ''.join(lines)
    return (b'\xef\xbb\xbf' if raw.startswith(b'\xef\xbb\xbf') else b'') + result.encode('utf-8')


def portable_data(root):
    """Stock 0.2.22 -portable uses AppRoot plus portable.txt's optional path."""
    root = local_directory(root)
    marker = root/'portable.txt'
    value = _local_path(marker).read_text(encoding='utf-8').strip() if marker.exists() else ''
    if value not in ('', 'PCSX2x6', 'PCSX2x6\\', 'PCSX2x6/'):
        raise ValueError(f'unsupported portable.txt data path: {marker}')
    actual = root/'PCSX2x6' if value else root
    if data_root(root) != actual:
        raise ValueError(f'portable data root does not match existing INI: {root}')
    return actual


class EmulatorsActive(RuntimeError):
    """The process listing still contains a selected emulator image name."""


def process_image(pid):
    """Read the executable path of a listed process; None only if it exited."""
    import ctypes as c
    from ctypes import wintypes as w
    k = c.WinDLL('kernel32', use_last_error=True)
    for name, args, result in (
            ('OpenProcess', [w.DWORD, w.BOOL, w.DWORD], w.HANDLE),
            ('QueryFullProcessImageNameW', [w.HANDLE, w.DWORD, w.LPWSTR, c.POINTER(w.DWORD)], w.BOOL),
            ('WaitForSingleObject', [w.HANDLE, w.DWORD], w.DWORD),
            ('CloseHandle', [w.HANDLE], w.BOOL)):
        fn = getattr(k, name)
        fn.argtypes, fn.restype = args, result
    handle = k.OpenProcess(0x1000 | 0x100000, False, pid)
    if not handle:
        error = c.get_last_error()
        if error == 87:
            return None
        raise c.WinError(error)
    try:
        if k.WaitForSingleObject(handle, 0) == 0:
            return None
        name = c.create_unicode_buffer(32768)
        size = w.DWORD(len(name))
        if not k.QueryFullProcessImageNameW(handle, 0, name, c.byref(size)):
            error = c.get_last_error()
            if k.WaitForSingleObject(handle, 0) == 0:
                return None
            raise c.WinError(error)
        return Path(name.value)
    finally:
        k.CloseHandle(handle)


def require_inactive(exes, *, image_path=process_image):
    """Refuse active selected installations, not unrelated same-name copies."""
    output = subprocess.run(['tasklist.exe', '/FO', 'CSV', '/NH'], check=True,
                            capture_output=True, text=True).stdout
    names = {exe.name.casefold() for exe in exes}
    selected = {os.path.normcase(str(exe.resolve())) for exe in exes}
    for row in csv.reader(io.StringIO(output)):
        if not row or row[0].casefold() not in names:
            continue
        try:
            pid = int(row[1])
            path = image_path(pid)
            if path is None:
                continue
            matches = os.path.normcase(str(path.resolve())) in selected
        except (OSError, ValueError, IndexError) as exc:
            raise EmulatorsActive(f'cannot verify inactive emulator: {row[:2]}') from exc
        if matches:
            raise EmulatorsActive(f'close existing PCSX2 instance PID {pid}: {path}')


def wait_inactive(exes, inactive, *, timeout=8, clock=time.monotonic, sleep=time.sleep):
    """Allow Windows process-list teardown to settle; never write into a live VM."""
    deadline = clock() + timeout
    while True:
        try:
            inactive(exes)
            return
        except EmulatorsActive as exc:
            remaining = deadline - clock()
            if remaining <= 0:
                raise RuntimeError('emulator still listed after owned shutdown; original INI backups retained') from exc
            sleep(min(.2, remaining))


def _write(path, raw):
    # Retain the original file object and ACL. The backup is already durable.
    path = _local_path(path)
    with path.open('r+b') as handle:
        handle.write(raw)
        handle.truncate()
        handle.flush()
        os.fsync(handle.fileno())


class InPlacePair:
    """Own launch-time INI changes separately from the native RPC runtime."""
    def __init__(self, exes, games, ports, out, emit, *, inactive=require_inactive,
                 launch=launch_owned_job, inspect=inspect_source, startup=None):
        # inspect(data, manifest, role, ini_reader=...) -> (cfg, assets);
        # startup(role) -> {section: {key: value}} startup-only overrides.
        self.exes, self.games, self.ports = tuple(exes), tuple(games), tuple(ports)
        self.out, self.emit = out, emit
        self.inactive, self.launch_job = inactive, launch
        self.originals, self.touched = {}, []
        self.plans, self.assets = [], []
        if len(self.exes) != 2 or len(self.games) != 2 or len(self.ports) != 2:
            raise ValueError('exactly two cabinets required')
        if overlap(self.exes[0].parent, self.exes[1].parent) or self.games[0] == self.games[1]:
            raise ValueError('independent installations and manifests required')
        self.inactive(self.exes)
        for role, (exe, game, port) in enumerate(zip(self.exes, self.games, self.ports, strict=True)):
            data = portable_data(exe.parent)
            ini = _local_path(data/'inis/PCSX2.ini')
            cfg = selected_ini(ini)
            if not cfg.getboolean('EmuCore', 'EnablePINE', fallback=False) or cfg.getint('EmuCore', 'PINESlot', fallback=0) != port:
                raise ValueError(f'PCB{role+1} must already have PINE enabled on port {port}, as for the regular beta CMD')
            _, assets = inspect(data, game, role, ini_reader=selected_ini)
            self.assets.append(assets)
            original = ini.read_bytes()
            self.originals[ini] = (original, startup_ini(original, None if startup is None else startup(role)))
            self.plans.append(LaunchPlan((str(exe), '-portable', '-batch', '-nofullscreen', '--', str(game)),
                                         exe.parent, port, data))
            emit({'event': 'source_assets_resolved', 'role': role,
                  'assets': {key: str(value) for key, value in assets.items()}})
        writable = [assets[k] for assets in self.assets for k in ('sram', 'dongle', 'card') if k in assets]
        if len(set(writable)) != len(writable):
            raise ValueError('native beta requires independent writable SRAM and card files')
        self.plans = tuple(self.plans)
        self.started = False

    def preflight(self, *_):
        for ini, (original, _) in self.originals.items():
            if _local_path(ini).read_bytes() != original:
                raise RuntimeError(f'configuration changed before launch: {ini}')
        return self.plans

    def launch(self, argv, *, cwd):
        if not self.started:
            self.inactive(self.exes)
            self.preflight()
            # Journal BOTH originals before changing either. If the host is
            # interrupted, these files and the event log are recovery evidence.
            for i, (ini, (original, _)) in enumerate(self.originals.items(), 1):
                backup = self.out/f'PCB{i}-PCSX2.ini.original'
                with backup.open('xb') as handle:
                    handle.write(original)
                    handle.flush()
                    os.fsync(handle.fileno())
                self.emit({'event': 'ini_backup', 'source': str(ini), 'backup': str(backup)})
            for ini, (original, replacement) in self.originals.items():
                if _local_path(ini).read_bytes() != original:
                    raise RuntimeError(f'configuration changed before startup override: {ini}')
                self.touched.append(ini)
                _write(ini, replacement)
            self.started = True
        return self.launch_job(argv, cwd=cwd)

    def restore(self):
        if not self.touched:
            return
        wait_inactive(self.exes, self.inactive)
        errors = []
        for ini in tuple(self.touched):
            try:
                _write(ini, self.originals[ini][0])
                if ini.read_bytes() != self.originals[ini][0]:
                    raise RuntimeError('INI restoration readback failed')
                self.touched.remove(ini)
                self.emit({'event': 'ini_restored', 'source': str(ini)})
            except Exception as exc:
                errors.append(f'{ini}: {exc}')
        if errors:
            raise RuntimeError('; '.join(errors))
