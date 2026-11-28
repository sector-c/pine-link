"""Single selection point for host services."""
import sys

from .base import Capability, PlatformBackend, PlatformError, UnsupportedCapability


def get_backend(platform=None):
    platform = sys.platform if platform is None else platform
    if platform.startswith('linux'):
        from .linux import LinuxBackend
        return LinuxBackend()
    if platform == 'win32':
        from .windows import WindowsBackend
        return WindowsBackend()
    # Preserve portable local TCP; never supply unverified ownership.
    return PlatformBackend()


__all__ = ['Capability', 'PlatformBackend', 'PlatformError', 'UnsupportedCapability', 'get_backend']
