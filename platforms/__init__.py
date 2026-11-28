import sys
from .base import UnsupportedPlatformError

def get_backend(platform=None):
    platform = sys.platform if platform is None else platform
    if platform.startswith('linux'):
        from .linux import LinuxBackend
        return LinuxBackend()
    if platform == 'win32':
        from .windows import WindowsBackend
        return WindowsBackend()
    raise UnsupportedPlatformError(f'Unsupported host platform: {platform}')
