"""Linux private runtime layout; game-specific validation stays outside."""
import os
from pathlib import Path


def linux_private_environment(runtime, *, data=None, root=None):
    env = dict(os.environ, XDG_RUNTIME_DIR=str(runtime), TMPDIR=str(runtime))
    if data is not None:
        env['XDG_DATA_HOME'] = str(data)
    if root is not None:
        root = Path(root)
        env.update(XDG_CONFIG_HOME=str(root / 'config'), XDG_CACHE_HOME=str(root / 'cache'))
    return env


def linux_private_socket_paths(runtime, *, recursive=False, reject_symlinks=True):
    runtime = Path(runtime)
    paths = runtime.rglob('pcsx2.sock*') if recursive else runtime.glob('pcsx2.sock*')
    return [p for p in paths if (not reject_symlinks or not p.is_symlink()) and p.is_socket()]
