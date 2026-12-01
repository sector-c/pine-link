# SPDX-License-Identifier: GPL-3.0-only
"""Prove cooperative PiNE.READER detach before managed VM shutdown.

An unannounced GUI Reset can still race stock PINE memory operations.
The managed path requires BOTH a Linux pidfd exit event and a fresh, complete
bridge_detached log record written after the final bridge PINE step.
"""
import argparse
import json
import os
from pathlib import Path
import select
import signal
import stat

from pine_sol import Pine


class DetachRejected(RuntimeError):
    pass


def _bridge_process(pid):
    try:
        raw = (Path('/proc') / str(pid) / 'cmdline').read_bytes()
    except (OSError, ValueError):
        return False
    return b'research.loco.stock_uart_bridge_owner' in raw.split(b'\x00')


def _process_start_ticks(pid):
    try:
        tail = (Path('/proc') / str(pid) / 'stat').read_text().rsplit(')', 1)[1].split()
        return int(tail[19])
    except (OSError, IndexError, ValueError) as exc:
        raise DetachRejected('owner bridge process generation unavailable') from exc


def _pidfd_exited(fd, timeout):
    poller = select.poll()
    poller.register(fd, select.POLLIN | select.POLLHUP | select.POLLERR)
    events = poller.poll(max(1, int(timeout * 1000)))
    if not events:
        return False
    for _, flags in events:
        if flags & select.POLLERR:
            raise DetachRejected('pidfd failed while awaiting bridge exit')
        if flags & (select.POLLIN | select.POLLHUP):
            return True
    return False


def _new_detach_ack(fd, old_len):
    """Inspect appended, complete JSON records only. Reject stale markers."""
    os.lseek(fd, old_len, os.SEEK_SET)
    new = bytearray()
    while len(new) < 65536:
        chunk = os.read(fd, 65536 - len(new))
        if not chunk:
            break
        new.extend(chunk)
    if len(new) >= 65536 or not new or not new.endswith(b'\n'):
        raise DetachRejected('no complete fresh cooperative detach acknowledgment')
    for line in reversed(new.splitlines()):
        try:
            evidence = json.loads(line)
        except (ValueError, UnicodeError):
            continue
        if (evidence.get('status') == 'bridge_detached' and
                type(evidence.get('emulator_pid')) is int and
                evidence['emulator_pid'] > 1 and
                evidence.get('inherited_host_responses') == 0):
            return evidence
    raise DetachRejected('bridge exited without a fresh safe-detach acknowledgment')


def detach(pid, pine_endpoint, *, bridge_log, timeout=10.0,
           check_pid=_bridge_process, get_ticks=_process_start_ticks,
           pidfd_open=os.pidfd_open,
           send_signal=signal.pidfd_send_signal, wait_exit=_pidfd_exited,
           pine_factory=Pine):
    """Stop only the validated reader bridge; never signal PCSX2 itself."""
    path = Path(pine_endpoint)
    log_path = Path(bridge_log)
    if (type(pid) is not int or pid <= 1 or not path.is_absolute() or
            not log_path.is_absolute() or log_path.is_symlink() or
            not 0.2 <= timeout <= 30.0):
        raise DetachRejected('invalid owner bridge, PINE endpoint, log or timeout')
    if not check_pid(pid):
        raise DetachRejected('PID is not the qualified owner bridge; refusing to signal')
    original_ticks = get_ticks(pid)
    log_fd = os.open(log_path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
    try:
        log_stat = os.fstat(log_fd)
        if not stat.S_ISREG(log_stat.st_mode) or log_stat.st_uid != os.getuid():
            raise DetachRejected('bridge log ownership or file type invalid')
        old_len = log_stat.st_size
        fd = pidfd_open(pid)
        try:
            if not check_pid(pid) or get_ticks(pid) != original_ticks:
                raise DetachRejected('bridge generation changed before signal')
            send_signal(fd, signal.SIGTERM)
            if not wait_exit(fd, timeout):
                raise DetachRejected('bridge still active; emulator reset NOT safe')
        finally:
            os.close(fd)
        if log_path.stat().st_ino != log_stat.st_ino or log_path.stat().st_dev != log_stat.st_dev:
            raise DetachRejected('bridge log replaced after signal')
        ack = _new_detach_ack(log_fd, old_len)
    finally:
        os.close(log_fd)
    peer = pine_factory(str(path))
    try:
        info = peer.info()
        snapshot = peer.connection_snapshot()
        if snapshot is None or snapshot[1] != ack['emulator_pid']:
            raise DetachRejected('emulator peer does not match detached bridge')
    finally:
        peer.close()
    return dict(status='bridge_detached', vm_reset_permission='manual_only',
                emulator_pine_responsive=True, emulator_pid=ack['emulator_pid'],
                detached_bridge_start_ticks=original_ticks, pine_info=info)


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument('--bridge-pid', required=True, type=int)
    a.add_argument('--pine', required=True, type=Path)
    a.add_argument('--bridge-log', required=True, type=Path)
    a.add_argument('--timeout', type=float, default=10.0)
    args = a.parse_args(argv)
    try:
        result = detach(args.bridge_pid, args.pine, bridge_log=args.bridge_log,
                        timeout=args.timeout)
    except (OSError, EOFError, ValueError, RuntimeError) as exc:
        print(json.dumps(dict(status='reset_not_qualified', reason=str(exc))), flush=True)
        return 2
    print(json.dumps(result), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
