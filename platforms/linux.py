from pathlib import Path
import sys
import os
import socket
import stat
import struct
import subprocess
from .transport import DIR_PREFIX, Target, connect_tcp
from .process import ProcessIdentity
from .base import Capabilities

def process_identity(pid):
    if type(pid) is not int or pid <= 0:
        return None
    try:
        boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        fields = Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()
        if not boot or fields[0] in ('Z', 'X', 'x'):
            return None
        return ProcessIdentity(pid, int(fields[19]), boot)
    except (OSError, ValueError, IndexError):
        return None



class LinuxBackend:
    capabilities = Capabilities(process_identity=True, unix_discovery=True, peer_identity=True,
                                managed_launch=True, profile_locking=True, private_file_permissions=True)
    process_identity = staticmethod(process_identity)
    def reset_key(self):
        import select
        return sys.stdin.isatty() and bool(select.select([sys.stdin], [], [], 0)[0]) and sys.stdin.readline().strip().lower() in ('r', 'reset')
    def reset_hint(self):
        return ' then Enter'

    def connect(self, endpoint):
        if endpoint.isdecimal():
            return connect_tcp(endpoint)
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            s.settimeout(2)
            s.connect(endpoint)
        except BaseException:
            s.close()
            raise
        return s

    def peer_pid(self, connection):
        if connection.family == socket.AF_UNIX and hasattr(socket, 'SO_PEERCRED'):
            try:
                return self._credentials(connection)[0]
            except (OSError, struct.error):
                pass
        return None

    @staticmethod
    def _credentials(connection):
        return struct.unpack('3i', connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))

    def verify_peer(self, connection, pid):
        peer, uid, _ = self._credentials(connection)
        return peer == pid and uid == os.getuid()

    @staticmethod
    def _socket_target(path):
        try:
            st = path.lstat()
        except FileNotFoundError:
            return None
        if not stat.S_ISSOCK(st.st_mode):
            return None
        return Target(str(path), ('unix', st.st_dev, st.st_ino))

    def socket_key(self, path):
        st = Path(path).lstat()
        if not stat.S_ISSOCK(st.st_mode):
            raise RuntimeError('expected private Unix socket, not symlink/file')
        return st.st_dev, st.st_ino

    def resolve_endpoint(self, slot):
        if slot.isdecimal():
            return Target(slot, ('tcp', int(slot)))
        if not slot.startswith(DIR_PREFIX):
            return self._socket_target(Path(slot))
        root = Path(slot[len(DIR_PREFIX):])
        try:
            if root.is_symlink():
                raise ValueError('configured socket directory replaced by symlink')
            candidates = [target for path in root.glob('pcsx2.sock*')
                          if (target := self._socket_target(path)) is not None]
        except FileNotFoundError:
            return None
        if len(candidates) > 1:
            raise ValueError('ambiguous PINE sockets in configured directory')
        return candidates[0] if candidates else None

    def private_sockets(self, runtime, *, recursive=False):
        paths = runtime.rglob('pcsx2.sock*') if recursive else runtime.glob('pcsx2.sock*')
        return [p for p in paths if self._socket_target(p) is not None]

    def clear_sockets(self, runtime):
        for path in self.private_sockets(runtime):
            path.unlink()

    def runtime_slot(self, runtime):
        return DIR_PREFIX + str(runtime)

    def launch(self, command, runtime, *, data=None, root=None, **kwargs):
        env = dict(os.environ, TMPDIR=str(runtime), XDG_RUNTIME_DIR=str(runtime))
        if data is not None:
            env.update(XDG_DATA_HOME=str(data), XDG_CONFIG_HOME=str(root/'config'),
                       XDG_CACHE_HOME=str(root/'cache'))
        return subprocess.Popen(command, env=env, start_new_session=True, **kwargs)

    def lock_profile(self, path):
        import fcntl
        fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BaseException:
            os.close(fd)
            raise
        return fd

    def unlock_profile(self, handle):
        os.close(handle)

    def private_umask(self):
        return os.umask(0o077)

    def restore_umask(self, previous):
        os.umask(previous)
