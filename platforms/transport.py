"""Resolve only explicitly configured local PINE slots; no network scanning."""
from dataclasses import dataclass
import os
from pathlib import Path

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
        if not 1 <= port <= 65535 or value != str(port):
            raise ValueError('invalid local PINE port')
        return str(port)
    if value.startswith(DIR_PREFIX):
        root = value[len(DIR_PREFIX):]
        if not root:
            raise ValueError('empty Unix socket directory')
        return DIR_PREFIX + os.path.realpath(root)
    # A path is never treated as a hostname or remote TCP endpoint.
    return os.path.realpath(value)


def connect_tcp(endpoint, *, timeout=2):
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.settimeout(timeout)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        s.connect(('127.0.0.1', int(endpoint)))
    except BaseException:
        s.close()
        raise
    return s
