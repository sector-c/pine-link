"""Private, per-reader-session mailbox for a single original read operation."""
import os
from pathlib import Path
import secrets
import tempfile


def _read(path):
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 64:
            return None
        token = path.read_text(encoding='ascii').strip()
        return token if len(token) == 32 and all(c in '0123456789abcdef' for c in token) else None
    except (OSError, UnicodeError):
        return None


def _write(path, token):
    tmp = None
    try:
        if path.is_symlink():
            return False
        with tempfile.NamedTemporaryFile(mode='w', encoding='ascii', dir=path.parent,
                                         delete=False) as stream:
            tmp = Path(stream.name)
            stream.write(token + '\n')
        os.replace(tmp, path)
        return True
    except OSError:
        return False
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass


class UiInsertMailbox:
    def __init__(self, directory):
        directory = Path(directory)
        self.offer = directory / 'ui-read.offer'
        self.pulse = directory / 'ui-read.shot'
        self.token = None

    def cancel(self):
        self.token = None
        for path in (self.offer, self.pulse):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass

    def begin(self):
        self.cancel()
        token = secrets.token_hex(16)
        if _write(self.offer, token):
            self.token = token

    def offered(self):
        return _read(self.offer)

    def shoot(self, token):
        if token is None or token != self.offered():
            return False
        return _write(self.pulse, token)

    def consume(self):
        token = _read(self.pulse)
        if token is None:
            return False
        try:
            self.pulse.unlink()
        except OSError:
            return False
        return self.token is not None and token == self.token
