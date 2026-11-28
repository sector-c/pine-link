"""Local transport primitives; PINE framing remains shared."""
import socket


def connect_tcp(endpoint, timeout):
    port = int(endpoint)
    if not 1 <= port <= 65535:
        raise ValueError('invalid local PINE port')
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.settimeout(timeout)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.connect(('127.0.0.1', port))
        return sock
    except BaseException:
        sock.close()
        raise


def connect_unix(endpoint, timeout):
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.settimeout(timeout)
        sock.connect(str(endpoint))
        return sock
    except BaseException:
        sock.close()
        raise
