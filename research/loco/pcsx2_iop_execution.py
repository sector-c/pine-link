"""Read-only, Linux-only PCSX2x6 IOP interpreter evidence for research trials.

The process identity is supplied by a previously VERIFIED PINE peer. This
checks process-owned startup artifacts; it never changes emulator settings
or claims to provide atomic guest-execution or reset synchronization.
"""
# SPDX-License-Identifier: GPL-3.0-only
import configparser
from dataclasses import dataclass
import os
from pathlib import Path
import time


@dataclass(frozen=True)
class IopModeEvidence:
    mode: str  # 'interpreter', 'recompiler', or 'unverified'
    reason: str


def _parse_environ(data):
    items = {}
    if len(data) > (1 << 20):
        raise ValueError('oversized process environment')
    for item in data.split(b'\0'):
        if not item or b'=' not in item:
            continue
        k, v = item.split(b'=', 1)
        if k in (b'HOME', b'XDG_CONFIG_HOME'):
            items[k.decode('ascii')] = os.fsdecode(v)
    return items


def _start_ticks(proc):
    # /proc/PID/stat uses "(command name)" containing spaces. Parse only
    # after the LAST parenthesis. Kernel field 22 => remainder field 19.
    stat = (proc / 'stat').read_text(encoding='ascii')
    closing = stat.rfind(')')
    if closing < 0:
        raise ValueError('malformed Linux proc stat')
    fields = stat[closing+2:].split()
    if len(fields) <= 19:
        raise ValueError('truncated Linux proc stat')
    return int(fields[19])


def _read_mode(ini, emulog, *, process_start_wall, expected_uid):
    if ini.is_symlink() or emulog.is_symlink():
        return IopModeEvidence('unverified', 'linked profile artifact')
    if not ini.is_file() or not emulog.is_file():
        return IopModeEvidence('unverified', 'missing startup artifacts')
    for p in (ini, emulog):
        st = p.stat()
        if st.st_uid != expected_uid or st.st_size > 1024*1024:
            return IopModeEvidence('unverified', 'untrusted or oversized startup file')
    # Reject config edited after process boot. A small tolerance covers
    # filesystem clock resolution, not a running-mode reconfiguration.
    if ini.stat().st_mtime > process_start_wall + 0.8:
        return IopModeEvidence('unverified', 'config modified after process start')
    if emulog.stat().st_mtime < process_start_wall - 0.8:
        return IopModeEvidence('unverified', 'emulator log predates process')
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(ini, encoding='utf-8')
    if not parser.has_option('EmuCore/CPU/Recompiler', 'EnableIOP'):
        return IopModeEvidence('unverified', 'IOP setting missing')
    setting = parser.getboolean('EmuCore/CPU/Recompiler','EnableIOP')
    # A log can change during a run; additionally require its own mode
    # admission record rather than relying solely on an editable INI.
    log = emulog.read_text(encoding='utf-8', errors='replace')
    if 'PCSX2x6 v0.2.22' not in log:
        return IopModeEvidence('unverified', 'unsupported executable log identity')
    if not setting:
        if '[Unsafe Settings] IOP Recompiler is not enabled' not in log:
            return IopModeEvidence('unverified', 'interpreter not confirmed by emulator')
        return IopModeEvidence('interpreter', 'profile and emulator log agree')
    if '[Unsafe Settings] IOP Recompiler is not enabled' in log:
        return IopModeEvidence('unverified', 'conflicting IOP execution evidence')
    return IopModeEvidence('recompiler', 'profile enables JIT; not a late-patch authorization')


def inspect_linux_iop_mode(pid, expected_start_ticks, *, proc_root=Path('/proc'),
                           uptime=None, wall_time=None, hz=None):
    """Read evidence only; never grant a writer lease or patch a JIT guest.

    The expected process generation MUST come from the trusted hub identity,
    not an arbitrary PID from an untrusted game, file, or the caller alone.
    """
    if not isinstance(pid,int) or pid <= 0 or not isinstance(expected_start_ticks,int) or expected_start_ticks <= 0:
        return IopModeEvidence('unverified', 'invalid corroborated process identity')
    proc = Path(proc_root)/str(pid)
    try:
        initial_ticks = _start_ticks(proc)
        if initial_ticks != expected_start_ticks:
            return IopModeEvidence('unverified', 'process generation mismatch')
        env = _parse_environ((proc/'environ').read_bytes())
        config_home = env.get('XDG_CONFIG_HOME') or (
            os.path.join(env['HOME'],'.config') if env.get('HOME') else None)
        if not config_home or not Path(config_home).is_absolute():
            return IopModeEvidence('unverified', 'unknown absolute PCSX2 config directory')
        config_root = Path(config_home)/'PCSX2x6'
        start_wall = ((wall_time if wall_time is not None else time.time()) -
                      (uptime if uptime is not None else float(Path('/proc/uptime').read_text().split()[0])) +
                      initial_ticks / (hz if hz is not None else os.sysconf('SC_CLK_TCK')))
        owner=(proc/'status').read_text(encoding='ascii')
        uid_line=next((line for line in owner.splitlines() if line.startswith('Uid:')),None)
        if uid_line is None:raise ValueError('missing process UID')
        expected_uid=int(uid_line.split()[1])
        result = _read_mode(config_root/'inis'/'PCSX2.ini',config_root/'logs'/'emulog.txt',
                            process_start_wall=start_wall,expected_uid=expected_uid)
        if _start_ticks(proc) != initial_ticks:
            return IopModeEvidence('unverified','process changed during inspection')
        return result
    except (OSError,ValueError,UnicodeError,configparser.Error,KeyError,OverflowError):
        return IopModeEvidence('unverified','process or configuration evidence unavailable')
