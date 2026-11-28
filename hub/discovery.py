"""Resolve only explicitly configured local PINE slots; no network scanning."""
from dataclasses import dataclass
import os
from pathlib import Path
from platforms import Capability, get_backend

DIR_PREFIX = 'unix-dir:'


@dataclass(frozen=True)
class Target:
    address: str
    key: tuple


def normalize_endpoint(value):
    value = os.fspath(value)
    if not isinstance(value, str) or not value or '\0' in value:
        raise ValueError('invalid local endpoint')
    if value.isdecimal():
        port = int(value)
        if not 1 <= port <= 65535:
            raise ValueError('invalid local PINE port')
        return str(port)
    if value.startswith(DIR_PREFIX):
        root = value[len(DIR_PREFIX):]
        if not root:
            raise ValueError('empty Unix socket directory')
        return DIR_PREFIX + os.path.realpath(root)
    # A path is never treated as a hostname or remote TCP endpoint.
    return os.path.realpath(value)


def _socket_target(path):
    key = get_backend().socket_identity(path)
    if key is None:
        return None  # ignore missing sockets, regular files and symlinks
    return Target(str(path), ('unix', *key))


def resolve_endpoint(slot):
    if slot.isdecimal():
        return Target(slot, ('tcp', int(slot)))
    get_backend().require(Capability.UNIX_SOCKET)
    if not slot.startswith(DIR_PREFIX):
        return _socket_target(Path(slot))
    root = Path(slot[len(DIR_PREFIX):])
    try:
        if root.is_symlink():
            raise ValueError('configured socket directory replaced by symlink')
        candidates = [target for path in root.glob('pcsx2.sock*')
                      if (target := _socket_target(path)) is not None]
    except FileNotFoundError:
        return None
    if len(candidates) > 1:
        raise ValueError('ambiguous PINE sockets in configured directory')
    return candidates[0] if candidates else None
