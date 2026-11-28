import sys
import os
from .base import Capabilities, UnsupportedPlatformError
from .transport import Target, connect_tcp

class WindowsBackend:
    capabilities = Capabilities()
    def process_identity(self, pid):
        return None  # no verified identity available
    def reset_key(self):
        if not sys.stdin.isatty():
            return False
        import msvcrt
        return msvcrt.kbhit() and msvcrt.getwch().lower() == 'r'
    def reset_hint(self):
        return ''

    def connect(self, endpoint):
        if not endpoint.isdecimal():
            raise UnsupportedPlatformError('Unix PINE transport unavailable on this backend')
        return connect_tcp(endpoint)

    def peer_pid(self, connection):
        return None

    def resolve_endpoint(self, slot):
        if slot.isdecimal():
            return Target(slot, ('tcp', int(slot)))
        raise UnsupportedPlatformError('Unix PINE discovery unavailable on this backend')

    @staticmethod
    def _unavailable(*args, **kwargs):
        raise UnsupportedPlatformError('Verified managed emulator operation unavailable on this backend')

    socket_key = verify_peer = private_sockets = clear_sockets = runtime_slot = _unavailable
    launch = lock_profile = unlock_profile = _unavailable

    def private_umask(self):
        return os.umask(0o077)  # Does not establish Windows ACL isolation.

    def restore_umask(self, previous):
        os.umask(previous)
