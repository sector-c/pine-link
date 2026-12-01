"""Authenticated private loopback transport for the supervised Windows card reader.

Windows Python installations do not consistently expose AF_UNIX, even when the
OS supports Unix-domain sockets. Use a TCP server bound ONLY to 127.0.0.1 with
an ephemeral OS-assigned port, discovered through a private rendezvous file.
A random per-session secret prevents unrelated localhost clients from issuing
card operations. This is not a general network listener.
"""
# SPDX-License-Identifier: GPL-3.0-only

import hmac
import os
from pathlib import Path
import secrets
import socket
import tempfile
import time

HOST = '127.0.0.1'
TOKEN_BYTES = 32
READY = b'\x06'


def new_secret(path):
    """Create a one-use 256-bit token without replacing an existing file."""
    secret = secrets.token_bytes(TOKEN_BYTES)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(secret)
    return secret


def read_secret(path):
    data = Path(path).read_bytes()
    if len(data) != TOKEN_BYTES:
        raise ValueError('invalid reader session secret')
    return data


def record_port(path, port):
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('invalid reader loopback port')
    target = Path(path)
    if target.exists():
        raise FileExistsError('reader rendezvous file already exists')
    # The supervisor checks for existence as its READY marker. Never expose
    # a zero-byte or partial file while the child is still writing the port.
    fd, temporary = tempfile.mkstemp(prefix='.reader-port-', dir=target.parent)
    try:
        with os.fdopen(fd, 'w', encoding='ascii') as stream:
            stream.write(str(port) + '\n')
            stream.flush()
            os.fsync(stream.fileno())
        if target.exists():
            raise FileExistsError('reader rendezvous file already exists')
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_port(path):
    raw = Path(path).read_text(encoding='ascii').strip()
    if not raw.isdecimal() or not 1 <= int(raw) <= 65535:
        raise ValueError('invalid reader rendezvous port')
    return int(raw)


def _read_exact(sock, size):
    data = bytearray()
    while len(data) < size:
        chunk = sock.recv(size-len(data))
        if not chunk:
            raise ConnectionError('reader authentication connection closed')
        data.extend(chunk)
    return bytes(data)


def connect_reader(port, secret_file, *, timeout=3.0):
    """Authenticate before exposing reader I/O to the guest bridge."""
    token = read_secret(secret_file)
    client = socket.create_connection((HOST, port), timeout=timeout)
    try:
        client.sendall(token)
        if _read_exact(client, 1) != READY:
            raise ConnectionError('reader authentication failed')
        client.setblocking(False)
        return client
    except BaseException:
        client.close()
        raise


def accept_reader(server, secret_file, *, timeout=90.0):
    """Accept one authenticated local client, rejecting unauthorized peers."""
    token = read_secret(secret_file)
    deadline = time.monotonic() + timeout
    server.settimeout(1.0)
    while time.monotonic() < deadline:
        try:
            client, address = server.accept()
        except socket.timeout:
            continue
        try:
            if address[0] != HOST:
                raise ConnectionError('non-loopback reader peer')
            client.settimeout(3.0)
            if not hmac.compare_digest(_read_exact(client, TOKEN_BYTES), token):
                raise ConnectionError('invalid reader token')
            client.sendall(READY)
            client.settimeout(None)
            return client
        except (OSError, ConnectionError):
            client.close()
    raise TimeoutError('reader authentication timeout')
