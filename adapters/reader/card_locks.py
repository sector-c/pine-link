"""Per-card process locks for a shared Cobra card inventory.

A lock is owned by the reader process while a card is inserted, and can be
retained by the asynchronous print worker until its output is complete.
OS byte-range/advisory locks are released automatically on process exit, so
a crashed cabinet does not strand another cabinet's player card forever.
"""
# SPDX-License-Identifier: GPL-3.0-only
import os
from pathlib import Path
import threading

from .card_inventory import valid_saved_name


class CardLock:
    """OS-held card lease retained by the reader and pending print worker."""

    def __init__(self, handle):
        self.handle = handle
        self._guard = threading.Lock()
        self._holders = 1

    def retain(self):
        """Keep the card leased until an asynchronous print task finishes."""
        with self._guard:
            if self.handle is None:
                raise RuntimeError('cannot retain released card lease')
            self._holders += 1
        return self

    def close(self):
        with self._guard:
            if self.handle is None:
                return
            self._holders -= 1
            if self._holders:
                return
            handle, self.handle = self.handle, None
        try:
            if os.name == 'nt':
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            handle.close()


def try_lock_card(cards_dir, card_name):
    """Return CardLock or None if another reader holds this player's card."""
    if not valid_saved_name(card_name):
        raise ValueError('unsafe card lock name')
    lock_dir = Path(cards_dir) / '.card-locks'
    if lock_dir.is_symlink():
        raise ValueError('refusing symlink card-lock directory')
    lock_dir.mkdir(parents=True, exist_ok=True)
    path = lock_dir / (card_name + '.lock')
    if path.is_symlink():
        raise ValueError('refusing symlink card lock')
    # Existing lock files are harmless. Never delete them to release a lock:
    # removing a pathname would allow another process to lock a new inode.
    handle = path.open('a+b')
    try:
        if path.is_symlink():
            raise ValueError('refusing symlink card lock')
        if os.name == 'nt':
            import msvcrt
            if path.stat().st_size == 0:
                handle.write(bytes((0,)))
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    except OSError as exc:
        handle.close()
        # Windows reports byte-range contention as EACCES / EDEADLK.
        if getattr(exc, 'winerror', None) in (33, 36) or exc.errno in (11, 13, 35):
            return None
        raise
    except BaseException:
        handle.close()
        raise
    return CardLock(handle)
