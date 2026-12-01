"""Safe shared per-revision Cobra magnetic card inventory.

card.bin is a zero-byte blank-card marker, NEVER a fabricated magnetic track.
Registered cards are card.bin.1 ... card.bin.999. Legacy first-card files are
migrated to the next free numbered name without overwriting any player file.
Only the virtual reader writes card tracks; PINE peers never see file paths.
"""
# SPDX-License-Identifier: GPL-3.0-only
import os
from pathlib import Path
import re
import tempfile

TRACK_BYTES = 69
VALID_SIZES = (69, 138, 207)
SAVED_NAME = re.compile(r"card\.bin\.[1-9][0-9]{0,2}\Z")


def valid_saved_name(name):
    return isinstance(name, str) and SAVED_NAME.fullmatch(name) is not None


def _check_payload(data):
    if not isinstance(data, bytes) or len(data) not in VALID_SIZES:
        raise ValueError("Cobra card requires one to three complete 69-byte tracks")


def _atomic_replace(path, contents):
    name = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", dir=path.parent,
                                         prefix=".pine-card-", delete=False) as stream:
            name = stream.name
            stream.write(contents)
            stream.flush()
            os.fsync(stream.fileno())
        if path.is_symlink():
            raise ValueError("refusing symlink card destination")
        os.replace(name, path)
        name = None
    finally:
        if name is not None:
            try:
                os.unlink(name)
            except FileNotFoundError:
                pass


class CardInventory:
    def __init__(self, directory):
        self.directory = Path(directory)
        if self.directory.is_symlink():
            raise ValueError("refusing symlink card directory")
        self.directory.mkdir(parents=True, exist_ok=True)
        self._initialize_blank_template()

    def _initialize_blank_template(self):
        blank = self.directory / "card.bin"
        if blank.is_symlink():
            raise ValueError("legacy card is a symbolic link")
        if blank.exists():
            if not blank.is_file():
                raise ValueError("reserved blank card must be a regular file")
            size = blank.stat().st_size
            if size:
                if size not in VALID_SIZES:
                    raise ValueError("legacy card.bin is not a complete magnetic card")
                # Hardlink first ensures no partial/missing player card at the
                # moment of migration. The original remains until successful.
                for i in range(1, 1000):
                    dest = self.directory / f"card.bin.{i}"
                    if dest.is_symlink():
                        continue
                    try:
                        os.link(blank, dest, follow_symlinks=False)
                    except FileExistsError:
                        continue
                    except OSError:
                        # exFAT/FAT portable card folders may not support
                        # hardlinks. Exclusive complete copy is the fallback;
                        # the old source is retained until verification.
                        payload = blank.read_bytes()
                        _check_payload(payload)
                        created = False
                        try:
                            with dest.open('xb') as stream:
                                created = True
                                stream.write(payload)
                                stream.flush()
                                os.fsync(stream.fileno())
                            if dest.read_bytes() != payload:
                                raise RuntimeError('legacy card migration verification failed')
                        except FileExistsError:
                            continue
                        except BaseException:
                            if created:
                                dest.unlink(missing_ok=True)
                            raise
                    os.unlink(blank)
                    break
                else:
                    raise RuntimeError("no free card name for legacy migration")
        try:
            with blank.open("xb"):
                pass
        except FileExistsError:
            if blank.is_symlink() or not blank.is_file() or blank.stat().st_size != 0:
                raise ValueError("card.bin must remain the blank template")

    def load(self, filename):
        if not valid_saved_name(filename):
            raise ValueError("not a numbered player card")
        path = self.directory / filename
        if path.is_symlink() or not path.is_file():
            raise ValueError("card missing, unsafe or not a regular file")
        data = path.read_bytes()
        _check_payload(data)
        return data

    def names(self):
        return tuple(name for name in
                     sorted((p.name for p in self.directory.iterdir()
                             if valid_saved_name(p.name)),
                            key=lambda name: int(name.split(".")[-1]))
                     if self._is_valid_name(name))

    def _is_valid_name(self, name):
        try:
            self.load(name)
            return True
        except (OSError, ValueError):
            return False

    def create(self, payload):
        _check_payload(payload)
        for i in range(1, 1000):
            name = f"card.bin.{i}"
            target = self.directory / name
            created = False
            try:
                with target.open("xb") as stream:
                    created = True
                    stream.write(payload)
                    stream.flush()
                    os.fsync(stream.fileno())
            except FileExistsError:
                continue
            except BaseException:
                if created:
                    target.unlink(missing_ok=True)
                raise
            return name
        raise RuntimeError("virtual player-card directory full")

    def update(self, filename, expected_original, payload):
        """Save to the same player card; preserve the previous track in .bak.

        Never follow symlinks, overwrite a concurrently changed file or reuse
        an unverified old file. The two atomic writes are not one transaction:
        on interruption a complete old card remains in .bak.
        """
        _check_payload(expected_original)
        _check_payload(payload)
        current = self.load(filename)
        if current != expected_original:
            raise RuntimeError("selected player card changed since insertion")
        if current == payload:
            return
        target = self.directory / filename
        backup = self.directory / (filename + ".bak")
        if backup.is_symlink():
            raise ValueError("refusing symbolic-link card backup")
        _atomic_replace(backup, current)
        # Protect against an external edit between backup and replacement.
        if self.load(filename) != current:
            raise RuntimeError("selected card changed during backup")
        _atomic_replace(target, payload)
