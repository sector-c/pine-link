"""Windows scaffold: loopback TCP and existing console reset only."""
from .base import Capability, PlatformBackend
from .terminal import windows_reset_key


class WindowsBackend(PlatformBackend):
    name = 'windows'
    capabilities = frozenset({Capability.LOCAL_TCP, Capability.TERMINAL_RESET})

    def reset_key(self, stdin):
        return windows_reset_key(stdin)

    def reset_prompt(self):
        return 'Reset protocol: press R'
