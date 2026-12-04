"""Cobra shared card designs and per-revision overrides, never magnetic data.

Both cobra.ex and cobra.jp draw from games/cobra/designs/, with optional
revision-specific designs taking precedence by filename. Cards, layouts and
cabinet selection state remain in their original per-revision directories.
The reader selects art on a genuine 0xB0 dispense; SVG/PNG rendering never
runs in the UART callback.
"""
# SPDX-License-Identifier: GPL-3.0-only

import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import time

from .card_inventory import CardInventory, valid_saved_name

SCHEMA = 'pine-card-layout-v1'
LAYOUT_NAME = 'card_layout.json'
DESIGN_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,78}\.svg\Z')
MAX_META_BYTES = 131072
MAX_SVG_BYTES = 4194304


def valid_design_name(name):
    return isinstance(name, str) and DESIGN_NAME.fullmatch(name) is not None


def _same_file_content(a, b):
    """True only when both bounded design files can be read and are equal."""
    try:
        return a.stat().st_size == b.stat().st_size and a.read_bytes() == b.read_bytes()
    except OSError:
        return False


class CardLayout:
    """Design inventory and atomic, cross-process serialized card metadata."""

    def __init__(self, cards):
        self.cards = Path(cards)
        # Normal hub layout: slot-N/{cards,designs}. Standalone research
        # models may pass an arbitrary card directory; never inspect an
        # unrelated sibling in /tmp in that case.
        self.designs = (self.cards.parent / 'designs' if self.cards.name == 'cards'
                        else self.cards / 'designs')
        # EX and JP are revisions of Cobra, not distinct card-art families.
        # Preserve local designs for custom per-revision overrides, but share
        # the bundled stock art (and its matching PNG raster) in games/cobra/.
        self.shared_designs = (self.cards.parent.parent / 'cobra' / 'designs'
                               if self.cards.name == 'cards' and
                               self.cards.parent.name in ('cobra.ex', 'cobra.jp') and
                               self.cards.parent.parent.name == 'games' else None)
        self.path = self.cards / LAYOUT_NAME
        self.lock_path = self.cards / (LAYOUT_NAME + '.lock')
        if self.cards.is_symlink() or not self.cards.is_dir():
            raise ValueError('layout requires an existing non-symlink cards directory')
        # Offer a per-revision override folder without inventing any stock
        # art there; bundled Cobra designs live in the shared sibling folder.
        if self.cards.name == 'cards' and not self.designs.is_symlink():
            try:
                self.designs.mkdir(mode=0o700, exist_ok=True)
            except OSError:
                pass  # Optional artwork must never block the card reader.

    def _folders(self):
        """A revision-specific file shadows an identically named shared file."""
        return ((self.designs, self.shared_designs) if self.shared_designs is not None
                else (self.designs,))

    @staticmethod
    def _checked_folder(folder):
        if folder.is_symlink() or folder.parent.is_symlink():
            raise ValueError('refusing linked card design directory')
        if not folder.exists():
            return False
        if not folder.is_dir():
            raise ValueError('card design pool is not a directory')
        return True

    @staticmethod
    def _valid_file(path):
        if not valid_design_name(path.name) or path.is_symlink():
            return False
        try:
            return path.is_file() and 0 < path.stat().st_size <= MAX_SVG_BYTES
        except OSError:
            return False

    def pool(self):
        """Union of revision custom SVGs and shared Cobra stock designs."""
        names = set()
        for folder in self._folders():
            if self._checked_folder(folder):
                names.update(p.name for p in folder.iterdir() if self._valid_file(p))
        return tuple(sorted(names))

    def design_path(self, name):
        """Resolve the winning SVG safely; its PNG rendering lives beside it.

        A revision-specific SVG that is byte-identical to the shared one of
        the same name is a stale stock copy left by an older version (the
        bundled designs used to live in cobra.ex/ and cobra.jp/, without
        PNGs). It is not a customisation, so the shared design and its PNG
        win. A modified SVG still overrides the shared one.
        """
        if not valid_design_name(name):
            return None
        candidates = [folder / name for folder in self._folders()
                      if self._checked_folder(folder) and self._valid_file(folder / name)]
        if not candidates:
            return None
        if len(candidates) > 1 and _same_file_content(candidates[0], candidates[1]):
            return candidates[1]
        return candidates[0]

    def draw(self):
        """Select at original dispenser request time; None means no art pool."""
        names = self.pool()
        return secrets.choice(names) if names else None

    def _load(self):
        if self.path.is_symlink():
            raise ValueError('refusing linked card layout metadata')
        if not self.path.exists():
            return {}
        if not self.path.is_file() or self.path.stat().st_size > MAX_META_BYTES:
            raise ValueError('invalid card layout metadata file')
        data = json.loads(self.path.read_text(encoding='utf-8'))
        if (not isinstance(data, dict) or data.get('schema') != SCHEMA or
                not isinstance(data.get('cards'), dict)):
            raise ValueError('unsupported card layout metadata')
        cards = data['cards']
        if len(cards) > 999:
            raise ValueError('card layout metadata exceeds card inventory')
        for name, entry in cards.items():
            if (not valid_saved_name(name) or not isinstance(entry, dict) or
                    set(entry) != {'design', 'source'} or
                    not valid_design_name(entry.get('design')) or
                    entry.get('source') not in ('random', 'override', 'inherited')):
                raise ValueError('invalid card layout entry')
        return cards

    def assignment(self, name):
        if not valid_saved_name(name):
            raise ValueError('not a numbered player card')
        value = self._load().get(name)
        return dict(value) if value is not None else None

    def _write(self, entries):
        body = json.dumps({'schema': SCHEMA, 'cards': entries},
                          ensure_ascii=True, sort_keys=True, indent=2).encode('utf-8')
        if len(body) > MAX_META_BYTES:
            raise ValueError('card layout metadata limit exceeded')
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='wb', dir=self.cards,
                                             prefix='.pine-layout-', delete=False) as file:
                temporary = file.name
                file.write(body)
                file.flush()
                os.fsync(file.fileno())
            if self.path.is_symlink():
                raise ValueError('refusing linked card layout metadata')
            os.replace(temporary, self.path)
            temporary = None
        finally:
            if temporary is not None:
                Path(temporary).unlink(missing_ok=True)

    def _acquire(self, timeout=1.0):
        # Exclusive create works on Windows and Unix. In the C1231LR
        # original-eject path, timeout=0 avoids a one-second UART stall
        # if the GUI happens to own metadata. The GUI can wait briefly.
        deadline = time.monotonic() + timeout
        while True:
            try:
                fd = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.close(fd)
                return
            except FileExistsError:
                if time.monotonic() >= deadline:
                    raise TimeoutError('card layout is locked; do not remove a live lock')
                time.sleep(0.025)

    def _release(self):
        self.lock_path.unlink()

    def remember(self, name, design=None, *, source='random', lock_timeout=0):
        """Set only the FIRST assignment. Never overwrite player overrides.

        For a just-dispensed card, pass the layout selected at 0xB0, so adding
        new SVGs before ejection does not silently change the chosen design.
        """
        if not valid_saved_name(name):
            raise ValueError('not a numbered player card')
        if design is not None and not valid_design_name(design):
            raise ValueError('unsafe card design filename')
        if source not in ('random', 'inherited'):
            raise ValueError('unsupported automatic design source')
        if design is None:
            return None
        self._acquire(lock_timeout)
        try:
            entries = self._load()
            if name in entries:
                return dict(entries[name])
            # The B0-selected artwork is a property of that dispensed card.
            # Preserve its identity even if the user removes the SVG while
            # the card is in the printer: missing art is a renderer concern.
            if design is None:
                # If an explicitly dispensed card had no pool at 0xB0,
                # don't assign art created later while the card is in head.
                return None
            entries[name] = {'design': design, 'source': source}
            self._write(entries)
            return dict(entries[name])
        finally:
            self._release()

    def override(self, name, design):
        """UI-side override for an existing player card, without guest writes."""
        if not valid_saved_name(name) or not valid_design_name(design):
            raise ValueError('unsafe player card or design name')
        # Confirm the card really exists and is complete. This is metadata,
        # not a way to generate a synthetic 69-byte game track.
        CardInventory(self.cards).load(name)
        self._acquire()
        try:
            if design not in self.pool():
                raise ValueError('design not found in the revision or shared Cobra SVG pool')
            entries = self._load()
            entries[name] = {'design': design, 'source': 'override'}
            self._write(entries)
            return dict(entries[name])
        finally:
            self._release()
