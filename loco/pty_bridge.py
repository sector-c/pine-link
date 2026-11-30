"""Linux-only local Unix socket <-> PTY bridge for an external ACUART reader.

One instance serves one virtual cabinet. It never inspects card payloads, does
not open a network port, and does not write to user-supplied card files.
"""
import argparse
import errno
import os
import pty
import select
import socket
import sys
import tempfile
import termios
import threading
import tty
from pathlib import Path

_MAX_PENDING = 65536
_CHUNK = 4096


class LoCoPTYBridge:
    def __init__(self, socket_path=None):
        if os.name != 'posix' or sys.platform != 'linux':
            raise OSError('PTY bridge is Linux-only')
        self._requested_path = Path(socket_path) if socket_path is not None else None
        self._temporary = None
        self._server = None
        self._master = None
        self._slave = None
        self._thread = None
        self._stop = threading.Event()
        self.socket_path = None
        self._bound_inode = None
        self.slave_path = None

    def start(self):
        if self._server is not None:
            raise RuntimeError('bridge already started')
        try:
            if self._requested_path is None:
                self._temporary = tempfile.TemporaryDirectory(prefix='pine-loco-')
                path = Path(self._temporary.name) / 'reader.sock'
            else:
                path = self._requested_path
                if path.exists() or path.is_symlink():
                    raise FileExistsError('refusing to replace an existing socket path')
                if not path.parent.is_dir():
                    raise FileNotFoundError('socket parent directory does not exist')
            if len(os.fsencode(str(path))) >= 104:
                raise ValueError('Unix socket path exceeds supported length')
            self._master, self._slave = pty.openpty()
            tty.setraw(self._slave, when=termios.TCSANOW)
            os.set_blocking(self._master, False)
            self.slave_path = os.ttyname(self._slave)
            self._server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self._server.setblocking(False)
            self._server.bind(str(path))
            os.chmod(path, 0o600)
            self._server.listen(1)
            self.socket_path = path
            self._bound_inode = path.stat().st_ino
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name='pine-loco-pty', daemon=True)
            self._thread.start()
            return self
        except BaseException:
            self.stop()
            raise

    def _run(self):
        client = None
        pending_serial = bytearray()
        pending_client = bytearray()
        try:
            while not self._stop.is_set():
                reads = [self._server]
                writes = []
                if client is not None:
                    if len(pending_serial) < _MAX_PENDING:
                        reads.append(client)
                    if pending_client:
                        writes.append(client)
                    if len(pending_client) < _MAX_PENDING:
                        reads.append(self._master)
                    if pending_serial:
                        writes.append(self._master)
                ready_r, ready_w, _ = select.select(reads, writes, [], .04)
                if self._server in ready_r:
                    new_client, _ = self._server.accept()
                    new_client.setblocking(False)
                    if client is not None:
                        new_client.close()
                    else:
                        termios.tcflush(self._slave, termios.TCIOFLUSH)
                        client = new_client
                        pending_serial.clear()
                        pending_client.clear()
                if client is None:
                    continue
                disconnected = False
                try:
                    if client in ready_r:
                        data = client.recv(min(_CHUNK, _MAX_PENDING - len(pending_serial)))
                        if not data:
                            disconnected = True
                        else:
                            pending_serial.extend(data)
                    if self._master in ready_r:
                        data = os.read(self._master, min(_CHUNK, _MAX_PENDING - len(pending_client)))
                        if data:
                            pending_client.extend(data)
                    if self._master in ready_w and pending_serial:
                        del pending_serial[:os.write(self._master, pending_serial)]
                    if client in ready_w and pending_client:
                        del pending_client[:client.send(pending_client)]
                except (BrokenPipeError, ConnectionResetError, BlockingIOError, OSError) as e:
                    if isinstance(e, BlockingIOError):
                        continue
                    if isinstance(e, OSError) and e.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
                        continue
                    disconnected = True
                if disconnected:
                    client.close()
                    client = None
                    pending_client.clear()
                    pending_serial.clear()
                    termios.tcflush(self._slave, termios.TCIOFLUSH)
        finally:
            if client is not None:
                client.close()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
            if self._thread.is_alive():
                raise RuntimeError('LoCo PTY relay did not stop')
            self._thread = None
        if self._server is not None:
            self._server.close()
            self._server = None
        for key in ('_master', '_slave'):
            fd = getattr(self, key)
            if fd is not None:
                os.close(fd)
                setattr(self, key, None)
        if self.socket_path is not None:
            try:
                if (not self.socket_path.is_symlink() and
                        self.socket_path.stat().st_ino == self._bound_inode):
                    self.socket_path.unlink()
            except FileNotFoundError:
                pass
            self.socket_path = None
            self._bound_inode = None
        if self._temporary is not None:
            self._temporary.cleanup()
            self._temporary = None

    def __enter__(self):
        return self.start()

    def __exit__(self, *_):
        self.stop()


def main(argv=None):
    parser = argparse.ArgumentParser(description='Linux-only local LoCo UART bridge')
    parser.add_argument('--socket', help='private Unix-domain endpoint (default: temporary socket)')
    args = parser.parse_args(argv)
    try:
        with LoCoPTYBridge(args.socket) as bridge:
            print('PCSX2x6 ACUART socket:', bridge.socket_path, flush=True)
            print('YACardEmu serialpath:', bridge.slave_path, flush=True)
            print('Press Ctrl+C to stop.', flush=True)
            threading.Event().wait()
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
