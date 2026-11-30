"""Explicit, isolated virtual-card persistence.

This is a storage primitive, not card issuance or Cobra format emulation.
The caller must obtain legitimate data from a game-side reader transport.
"""
import os
import tempfile
from pathlib import Path

TRACK_BYTES = 69
MAX_TRACKS = 3


class CardStore:
    def __init__(self, root):
        self.root = Path(root)

    @staticmethod
    def _slot(slot):
        if type(slot) is not int or not 1 <= slot <= 8:
            raise ValueError("slot must be an integer between 1 and 8")
        return f"slot-{slot:02d}"

    def _path(self, slot):
        return self.root / self._slot(slot) / "card.bin"

    def read(self, slot):
        path = self._path(slot)
        if path.is_symlink():
            raise ValueError("refusing symbolic-link card")
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            return None
        self._validate(data)
        return data

    @staticmethod
    def _validate(data):
        if not isinstance(data, bytes) or not (
            TRACK_BYTES <= len(data) <= TRACK_BYTES * MAX_TRACKS
            and len(data) % TRACK_BYTES == 0
        ):
            raise ValueError("card must contain one to three 69-byte tracks")

    def write(self, slot, data):
        """Write complete tracks atomically; keep previous revision as .bak."""
        path = self._path(slot)
        self._validate(data)
        if self.root.is_symlink():
            raise ValueError("refusing symbolic-link root")
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_symlink() or path.parent.is_symlink():
            raise ValueError("refusing symbolic-link card path")
        current = self.read(slot)
        if current == data:
            return
        if current is not None:
            self._atomic(path.with_suffix(".bin.bak"), current)
        self._atomic(path, data)

    @staticmethod
    def _atomic(path, data):
        name = None
        try:
            fd, name = tempfile.mkstemp(prefix=".loco-", dir=path.parent)
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, path)
        finally:
            if name is not None and os.path.exists(name):
                os.unlink(name)
