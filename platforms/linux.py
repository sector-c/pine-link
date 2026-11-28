"""Linux backend: preserve existing process and transport ownership checks."""
import os
from pathlib import Path
import socket
import stat
import struct
import subprocess

from .base import Capability, PeerCredentials, PlatformBackend, PlatformError, ProcessIdentity
from .locking import linux_lock_profile
from .process import linux_process_fields
from .profile import linux_private_environment, linux_private_socket_paths
from .terminal import linux_reset_key
from .transport import connect_unix


class LinuxBackend(PlatformBackend):
    name = 'linux'
    capabilities = frozenset(Capability)

    def connect_unix(self, endpoint, timeout=2):
        return connect_unix(endpoint, timeout)

    def socket_identity(self, path):
        try:
            st = Path(path).lstat()
        except FileNotFoundError:
            return None
        if not stat.S_ISSOCK(st.st_mode):
            return None
        return st.st_dev, st.st_ino

    def peer_credentials(self, sock):
        if not hasattr(socket, 'SO_PEERCRED') or sock.family != getattr(socket, 'AF_UNIX', None):
            return None
        try:
            return PeerCredentials(*struct.unpack('3i', sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)))
        except (OSError, struct.error):
            return None

    def process_identity(self, pid):
        fields = linux_process_fields(pid)
        return ProcessIdentity(*fields) if fields is not None else None

    def verify_owned_peer(self, sock, process, endpoint, expected_key):
        credentials = self.peer_credentials(sock)
        if (credentials is None or credentials.pid != process.pid or credentials.uid != os.getuid()
                or self.socket_identity(endpoint) != expected_key or expected_key is None):
            raise PlatformError('PINE peer is not the owned emulator process')

    def private_socket_paths(self, runtime, *, recursive=False, reject_symlinks=True):
        return linux_private_socket_paths(runtime, recursive=recursive, reject_symlinks=reject_symlinks)

    def private_environment(self, runtime, *, data=None, root=None):
        return linux_private_environment(runtime, data=data, root=root)

    def launch(self, argv, **kwargs):
        return subprocess.Popen(argv, start_new_session=True, **kwargs)

    def lock_profile(self, path):
        return linux_lock_profile(path)

    def close_profile_lock(self, lock):
        os.close(lock)

    def private_umask(self):
        return os.umask(0o077)

    def restore_umask(self, previous):
        os.umask(previous)

    def reset_key(self, stdin):
        return linux_reset_key(stdin)

    def reset_prompt(self):
        return 'Reset protocol: press R then Enter'
