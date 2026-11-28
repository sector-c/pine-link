"""Host services; capabilities are not authorization to write guest memory."""
from dataclasses import dataclass
from enum import Enum
from .transport import connect_tcp


class Capability(str, Enum):
    LOCAL_TCP = 'local-tcp'
    UNIX_SOCKET = 'unix-socket'
    PROCESS_IDENTITY = 'process-identity'
    PEER_CREDENTIALS = 'peer-credentials'
    PRIVATE_RUNTIME = 'private-runtime'
    PROFILE_LOCK = 'profile-lock'
    MANAGED_LAUNCH = 'managed-launch'
    TERMINAL_RESET = 'terminal-reset'


class PlatformError(RuntimeError):
    """Host backend failure."""


class UnsupportedCapability(PlatformError):
    pass


@dataclass(frozen=True)
class ProcessIdentity:
    pid: int
    start_ticks: int
    boot_id: str


@dataclass(frozen=True)
class PeerCredentials:
    pid: int
    uid: int
    gid: int


class PlatformBackend:
    name = 'unsupported'
    capabilities = frozenset({Capability.LOCAL_TCP})

    def supports(self, *capabilities):
        return all(c in self.capabilities for c in capabilities)

    def require(self, *capabilities):
        missing = [c.value for c in capabilities if c not in self.capabilities]
        if missing:
            raise UnsupportedCapability(f'{self.name}: unavailable host capabilities: ' + ', '.join(missing))

    def connect(self, endpoint, timeout=2):
        endpoint = str(endpoint)
        if endpoint.isdecimal():
            return connect_tcp(endpoint, timeout)
        return self.connect_unix(endpoint, timeout)

    def connect_unix(self, endpoint, timeout=2):
        self.require(Capability.UNIX_SOCKET)
        raise NotImplementedError

    def socket_identity(self, path):
        self.require(Capability.UNIX_SOCKET)
        raise NotImplementedError

    def peer_credentials(self, sock):
        return None

    def peer_pid(self, sock):
        credentials = self.peer_credentials(sock)
        return credentials.pid if credentials is not None else None

    def process_identity(self, pid):
        # Missing evidence is never a positive identity.
        return None

    def verify_owned_peer(self, sock, process, endpoint, expected_key):
        self.require(Capability.PEER_CREDENTIALS)
        raise NotImplementedError

    def private_socket_paths(self, runtime, *, recursive=False, reject_symlinks=True):
        self.require(Capability.PRIVATE_RUNTIME)
        raise NotImplementedError

    def private_environment(self, runtime, *, data=None, root=None):
        self.require(Capability.PRIVATE_RUNTIME)
        raise NotImplementedError

    def launch(self, argv, **kwargs):
        self.require(Capability.MANAGED_LAUNCH)
        raise NotImplementedError

    def lock_profile(self, path):
        self.require(Capability.PROFILE_LOCK)
        raise NotImplementedError

    def close_profile_lock(self, lock):
        self.require(Capability.PROFILE_LOCK)
        raise NotImplementedError

    def private_umask(self):
        self.require(Capability.PRIVATE_RUNTIME)
        raise NotImplementedError

    def restore_umask(self, previous):
        self.require(Capability.PRIVATE_RUNTIME)
        raise NotImplementedError

    def reset_key(self, stdin):
        return False

    def reset_prompt(self):
        self.require(Capability.TERMINAL_RESET)
        raise NotImplementedError
