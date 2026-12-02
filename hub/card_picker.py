"""Portable player-card picker backend used by CLI/UI, never by game logic.

The shared per-game card library and this slot's private controls are visible. The reader itself
decides WHEN a requested card can enter the head. No PINE writes occur here.
"""
# SPDX-License-Identifier: GPL-3.0-only
import json
import os
from pathlib import Path
import tempfile

from adapters.reader.card_inventory import CardInventory, valid_saved_name
from adapters.reader.card_layout import CardLayout
from .reader_paths import reader_cards_dir, reader_slot_dir

MAX_LABELS_BYTES = 8192


class CardPicker:
    def __init__(self, state_dir, protocol_id, slot):
        self.directory = reader_slot_dir(state_dir, protocol_id, slot)
        if self.directory.is_symlink():
            raise ValueError('refusing linked cabinet state directory')
        self.directory.mkdir(parents=True, exist_ok=True)
        self.cards_directory = reader_cards_dir(state_dir, protocol_id, slot)
        self.inventory = CardInventory(self.cards_directory)
        self.layouts = CardLayout(self.cards_directory)
        self.labels_path = self.cards_directory / 'card_labels.json'

    def current_selection(self):
        """Best-effort last accepted selection from the current reader."""
        status = self.directory / 'selected_card.current'
        if status.is_symlink():
            return None
        try:
            if not status.is_file() or status.stat().st_size > 64:
                return None
            name = status.read_text(encoding='ascii').strip()
            if name == 'blank':
                return name
            self.inventory.load(name)
            return name
        except (OSError, ValueError, UnicodeError):
            return None

    def _labels(self):
        if self.labels_path.is_symlink():
            return {}
        try:
            if not self.labels_path.is_file() or self.labels_path.stat().st_size > MAX_LABELS_BYTES:
                return {}
            record = json.loads(self.labels_path.read_text(encoding='utf-8'))
        except (OSError, ValueError, UnicodeError):
            return {}
        if (not isinstance(record, dict) or record.get('schema') != 'pine-card-labels-v1' or
                not isinstance(record.get('labels'), dict)):
            return {}
        return {name: label for name, label in record['labels'].items()
                if valid_saved_name(name) and self._valid_label(label)}

    @staticmethod
    def _valid_label(label):
        return isinstance(label, str) and 1 <= len(label) <= 32 and label.isprintable()

    def choices(self):
        labels = self._labels()
        result = [('blank', 'Blank / New Player')]
        for name in self.inventory.names():
            result.append((name, labels.get(name, 'Player ' + name.split('.')[-1])))
        return tuple(result)

    def cycle(self, current, delta=1):
        choices = self.choices()
        names = [name for name, _ in choices]
        index = names.index(current) if current in names else 0
        return choices[(index + delta) % len(choices)]

    def request(self, name):
        """Queue one selection; the reader enforces the original 0x33 state."""
        if name != 'blank':
            self.inventory.load(name)
        marker = self.directory / 'select_card.request'
        if marker.is_symlink():
            raise ValueError('refusing symlink card-selection request')
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='ascii',
                                             prefix='.pine-select-', dir=self.directory,
                                             delete=False) as stream:
                tmp = stream.name
                stream.write(name + '\n')
                stream.flush()
                os.fsync(stream.fileno())
            if marker.is_symlink():
                raise ValueError('refusing symlink card-selection request')
            os.replace(tmp, marker)
            tmp = None
        finally:
            if tmp is not None:
                os.unlink(tmp)

    def _physical_request(self, filename, body):
        """Atomically queue an operator action, never an original UART command."""
        marker = self.directory / filename
        if marker.is_symlink():
            raise ValueError('refusing symlink physical card request')
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='wb', dir=self.directory,
                                             prefix='.pine-physical-', delete=False) as stream:
                temporary = stream.name
                stream.write(body)
                stream.flush()
                os.fsync(stream.fileno())
            if marker.is_symlink():
                raise ValueError('refusing symlink physical card request')
            os.replace(temporary, marker)
            temporary = None
        finally:
            if temporary is not None:
                os.unlink(temporary)

    def insert(self, name=None):
        """Simulate human insertion when the original 0x33 is waiting.

        A selection alone NEVER moves the card. Without an explicit name use
        the slot's persisted default, or a physical blank if the library is
        empty. An unregistered blank does not fabricate any magnetic tracks.
        """
        if name is None:
            name = self.current_selection()
            if name is None:
                if self.inventory.names():
                    raise ValueError('choose a registered player card first')
                name = 'blank'
        if name != 'blank':
            self.inventory.load(name)
        # A player physically inserting a saved card also makes that player
        # the active one for this cabinet's subsequent magnetic rewrites.
        # The reader consumes this selection first, then the insertion, on
        # the same original 0x33 enquiry.  A standalone --card-swap still
        # never inserts anything.
        self.request(name)
        self._physical_request('insert_card.request', (name + '\n').encode('ascii'))
        return name

    def insert_selected_from_jvs(self):
        """Queue the selected saved card once, without overriding a user request.

        The verified PINE bridge observes the original 0x33 WAITING response
        and a fresh JVS P1 Start edge before calling this method. The picker
        itself must not fabricate blank stock or modify a card file.
        """
        name = self.current_selection()
        if name is None or name == 'blank' or not valid_saved_name(name):
            return False
        self.inventory.load(name)
        # A start-press request belongs to exactly one original 0x33 read.
        # It cannot leak into a later game or clobber a queued manual action.
        manual = self.directory / 'insert_card.request'
        marker = self.directory / 'insert_card.jvs.request'
        if manual.is_symlink() or manual.exists() or marker.is_symlink() or marker.exists():
            return False
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='wb', dir=self.directory,
                                             prefix='.pine-jvs-start-', delete=False) as stream:
                temporary = stream.name
                stream.write((name + '\n').encode('ascii'))
                stream.flush()
                os.fsync(stream.fileno())
            if (manual.is_symlink() or manual.exists() or
                    marker.is_symlink() or marker.exists()):
                return False
            # The full file becomes visible ONLY IF the marker does not
            # already exist. os.replace() would overwrite a manual request.
            try:
                os.link(temporary, marker)
            except FileExistsError:
                return False
            return True
        finally:
            if temporary is not None:
                os.unlink(temporary)

    def remove(self):
        """Take an ejected card from the slot (only meaningful at R=0x34)."""
        self._physical_request('remove_card.request', b'')

    def design_pool(self):
        """Available SVG filenames in this one cabinet's local designs/."""
        return self.layouts.pool()

    def design_for(self, name):
        """Read UI metadata; no card write, no renderer, no PINE request."""
        self.inventory.load(name)
        return self.layouts.assignment(name)

    def set_card_design(self, name, design):
        """Persist player override for the next PNG render/print cycle."""
        return self.layouts.override(name, design)

    def set_nickname(self, name, nickname):
        """Human-readable UI metadata, never modifies the magnetic track."""
        if not valid_saved_name(name):
            raise ValueError('only saved player cards can have nicknames')
        self.inventory.load(name)
        nickname = nickname.strip() if isinstance(nickname, str) else None
        if not self._valid_label(nickname):
            raise ValueError('nickname must have 1..32 printable characters')
        labels = self._labels()
        labels[name] = nickname
        record = json.dumps({'schema': 'pine-card-labels-v1', 'labels': labels},
                            ensure_ascii=False, sort_keys=True, indent=2).encode('utf-8')
        if len(record) > MAX_LABELS_BYTES:
            raise ValueError('too many card nicknames')
        if self.labels_path.is_symlink():
            raise ValueError('refusing symlink card nickname file')
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(mode='wb', dir=self.directory,
                                             prefix='.pine-labels-', delete=False) as stream:
                tmp = stream.name
                stream.write(record)
                stream.flush()
                os.fsync(stream.fileno())
            if self.labels_path.is_symlink():
                raise ValueError('refusing symlink card nickname file')
            os.replace(tmp, self.labels_path)
            tmp = None
        finally:
            if tmp is not None:
                os.unlink(tmp)
