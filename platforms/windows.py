import sys
from .base import Capabilities, UnsupportedPlatformError
from .transport import Target, connect_tcp
from . import windows_native

class WindowsBackend:
    # The managed hub must not admit writable sessions from an unqualified
    # TCP transport. Legacy explicitly configured PINE clients are unchanged.
    observation_only = True
    full_process_evidence = True
    capabilities = Capabilities(process_identity=True, profile_locking=True)
    def process_identity(self, pid):
        return windows_native.process_identity(pid)
    def watch_process(self, pid, *, expected=None):
        from .windows_process import open_process_watch
        return open_process_watch(pid, expected=expected)

    def reset_key(self):
        if not sys.stdin.isatty():
            return False
        import msvcrt
        if not msvcrt.kbhit():
            return False
        key = msvcrt.getwch()
        if key in ('\x00', '\xe0'):
            msvcrt.getwch()  # consume the scan code, not a reset command
            return False
        return key.lower() == 'r'
    def reset_hint(self):
        return ''

    def connect(self, endpoint):
        if not endpoint.isdecimal():
            raise UnsupportedPlatformError('Unix PINE transport unavailable on this backend')
        return connect_tcp(endpoint)

    def peer_pid(self, connection):
        return None  # legacy PID-only interface is intentionally unverified

    def peer_process_evidence(self, connection):
        from .windows_peer import observe_peer
        return observe_peer(connection), False

    def resolve_endpoint(self, slot):
        if slot.isdecimal():
            return Target(slot, ('tcp', int(slot)))
        raise UnsupportedPlatformError('Unix PINE discovery unavailable on this backend')

    @staticmethod
    def _unavailable(*args, **kwargs):
        raise UnsupportedPlatformError('Verified managed emulator operation unavailable on this backend')

    socket_key = verify_peer = private_sockets = clear_sockets = runtime_slot = _unavailable
    launch = _unavailable

    def lock_profile(self, path):
        return windows_native.lock_profile(path)

    def unlock_profile(self, handle):
        handle.close()

    private_umask = restore_umask = _unavailable
