"""Minimal built-in C1231LR-compatible Cobra card transport.

Implements the narrow packet/status and magnetic track behavior observed during
Cobra EX/JP service-menu qualification. This is independently maintained Python
code, not a YACardEmu executable or a replacement for a physical card reader.
The caller must still pass the independently verified PiNE.LINK writer admission.
"""
# SPDX-License-Identifier: GPL-3.0-only

import argparse
import os
import re
from pathlib import Path
import socket
import sys
import tempfile

from .card_inventory import CardInventory, valid_saved_name
from .card_locks import try_lock_card
from .card_layout import CardLayout
from .ui_insert import UiInsertMailbox

STX, ETX, ENQ, ACK, NACK = 0x02, 0x03, 0x05, 0x06, 0x15
TRACK_BYTES = 69
MAX_FRAME = 260


def frame(command, position=0x30, error=0x30, state=0x30, data=b''):
    """Return the observed C1231LR STX/count/command/status/data/ETX/XOR wire frame."""
    body = bytes((command, position, error, state)) + data
    count = len(body) + 2
    if count > 255:
        raise ValueError('C1231LR reply exceeds one-byte length')
    content = bytes((count,)) + body + bytes((ETX,))
    check = 0
    for value in content:
        check ^= value
    return bytes((STX,)) + content + bytes((check,))


class C1231LR:
    """One independent reader process using a shared per-game card library."""

    def __init__(self, directory, *, print_capture=False, print_sink=None, selected_card=None,
                 slot_directory=None, event_callback=None, auto_insert_selected=True, font_source=None, ui_insert_dir=None):
        self.event_callback = event_callback
        self.directory = Path(directory)  # shared inventory and artwork
        self.slot_directory = Path(slot_directory) if slot_directory is not None else self.directory
        if self.slot_directory.is_symlink():
            raise ValueError('refusing symlink reader slot directory')
        self.slot_directory.mkdir(parents=True, exist_ok=True)
        self.inventory = CardInventory(self.directory)
        self.layouts = CardLayout(self.directory)
        self._dispensed_design = None
        self._issued_new_stock = False
        self.layout_errors = 0
        if selected_card is not None and selected_card != 'blank' and not valid_saved_name(selected_card):
            raise ValueError('selected card must be blank or a numbered player card')
        self.selected_card = (selected_card if selected_card is not None
                              else self._restore_selected_card())
        self.auto_selection_enabled = self.selected_card is not None
        # An owned saved player is automatically offered only after the
        # original game has observed WAITING_FOR_CARD for a real 0x33 read.
        # Blank stock and unselected readers still require an explicit action.
        self.auto_insert_selected = auto_insert_selected is True
        self.ui_insert = UiInsertMailbox(ui_insert_dir) if ui_insert_dir is not None else None
        self._card_lock = None
        self._loaded_name = None
        self._loaded_original = None
        self.position = 0x30       # no card
        self.current = 0x10
        self.state = 0x30
        self.error = 0x30
        self.polls = 0
        self.tracks = [b'', b'', b'']
        self.read_data = b''
        self.read_pending = False
        self.waiting_existing_card = False
        self.blank_read_pending = False
        self.read_mode = 0x30
        self.read_track = 0
        self.cleaning_insert_armed = False
        self.cleaning_step = 0
        self.dirty = False
        # Printer protocol state is intentionally independent of file output.
        # Glyphs are 24x24 monochrome images (72 bytes per slot). No print
        # image or personal card contents are written by the head simulator.
        self.fonts = {}
        self.print_cycles = 0
        self.printer_active = False
        self.printer_error_pending = False
        self.eject_empty = False
        self.print_queue = []
        self.print_conditions = None
        self.pending_print = None
        self.print_layers = []
        self.capture_incomplete = False
        self.print_sink = print_sink
        if print_capture and self.print_sink is None:
            # A capture worker is optional. Failure to launch one must not
            # prevent a magnetic reader from starting.
            try:
                from .print_jobs import PrintJobSink
                self.print_sink = PrintJobSink(self.directory, font_source=font_source)
            except (OSError, RuntimeError):
                self.print_sink = None
        self._publish_selected_card()
        if self.selected_card is not None:
            self._card_event('SELECTED', self.selected_card)

    def _card_event(self, action, name=None):
        # Diagnostic metadata only, NEVER magnetic track/print bytes.
        callback = self.event_callback
        if callback is not None:
            try:
                callback(action, name or '-')
            except Exception:
                # Diagnostics are not part of a magnetic card transaction.
                # A failed logger must never change the ACK or persistence.
                pass

    def _print_snapshot(self):
        """Freeze all queued lines and each printable glyph definition."""
        if len(self.print_queue) > 64:
            self.capture_incomplete = True
            return None
        glyphs = {str(slot): list(data) for slot, data in self.fonts.items()}
        return [dict(line, glyphs=glyphs) for line in self.print_queue]

    def _commit_card(self):
        if not self.dirty:
            return
        payload = b''.join(self.tracks)
        if not payload or len(payload) % TRACK_BYTES:
            raise ValueError('refusing an incomplete virtual card')
        existing_player = self._loaded_name is not None and self.auto_selection_enabled
        if not existing_player:
            # A newly dispensed card, or a research/manual inserted card,
            # creates a separate snapshot. Only explicit managed selection
            # authorizes in-place updates; preserve qualified JP service
            # transfer/restore's non-destructive manual insertion behavior.
            name = self.inventory.create(payload)
            self._card_event('CREATED', name)
            # A newly issued player's card must also stay leased while its
            # asynchronous print image is being generated. File allocation
            # itself is exclusive; locking is best-effort after persistence.
            if self._card_lock is None:
                try:
                    self._card_lock = try_lock_card(self.directory, name)
                except (OSError, ValueError):
                    pass  # Artwork safety must not undo a magnetic save.
            if (self._issued_new_stock or self.selected_card is None or
                    self.selected_card == 'blank'):
                # Original 0xB0 is a new player's purchase: select the newly
                # issued card, without overwriting the old player's card.
                # Standalone manual research snapshots preserve selection.
                self.selected_card = name
                self.auto_selection_enabled = True
                self._publish_selected_card()
                self._card_event('SELECTED', name)
        else:
            # A rewritten inserted card stays with its original player.
            name = self._loaded_name
            self.inventory.update(name, self._loaded_original, payload)
            self._card_event('UPDATED', name)
        # Sidecar artwork is independent of the original magnetic write.
        # Failure to write metadata cannot pretend the reader rejected a
        # successfully completed original 0x53 card operation.
        try:
            if not existing_player:
                if self._dispensed_design is not None:
                    self.layouts.remember(name, self._dispensed_design)
                elif self._loaded_name is not None:
                    # Manual research insertion makes a NEW numbered
                    # snapshot; retain its source artwork, not a new draw.
                    previous = self.layouts.assignment(self._loaded_name)
                    if previous is not None:
                        self.layouts.remember(name, previous['design'], source='inherited')
        except (OSError, ValueError, RuntimeError, TimeoutError):
            self.layout_errors += 1
        self._dispensed_design = None
        self._issued_new_stock = False
        self.dirty = False
        self.tracks = [b'', b'', b'']
        self._loaded_name = None
        self._loaded_original = None
        if self.print_sink is not None and not self.capture_incomplete:
            try:
                lock_kwargs = ({'card_lock': self._card_lock}
                               if self._card_lock is not None and
                               getattr(self.print_sink, 'supports_card_lock', False)
                               else {})
                if self.print_layers:
                    # A successfully printed card has a fresh job; the sink
                    # also creates/replaces its paired PNG asynchronously.
                    if existing_player:
                        self.print_sink.submit(self.directory / name, self.print_layers,
                                               replace_existing=True, **lock_kwargs)
                    else:
                        self.print_sink.submit(self.directory / name, self.print_layers,
                                               **lock_kwargs)
                elif hasattr(self.print_sink, 'refresh'):
                    # Magnetic-only updates still refresh an assigned SVG
                    # or existing print source, without fabricating 0x7C.
                    self.print_sink.refresh(self.directory / name, **lock_kwargs)
            except Exception:
                # Rendering is optional; never change original card ACK.
                pass
        self.print_layers = []

    def select_card(self, filename):
        """Choose the next real card read without inventing a guest request."""
        if (self.position != 0x30 or
                not (self.state == 0x30 or
                     self.current == 0x33 and self.waiting_existing_card) or
                filename != 'blank' and not valid_saved_name(filename)):
            return False
        if filename != 'blank':
            try:
                self.inventory.load(filename)
            except (OSError, ValueError):
                return False
        self.selected_card = filename
        self.auto_selection_enabled = True
        self._publish_selected_card()
        self._card_event('SELECTED', filename)
        return True

    def _restore_selected_card(self):
        status = self.slot_directory / 'selected_card.current'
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

    def _release_card_lock(self):
        lock, self._card_lock = self._card_lock, None
        if lock is not None:
            lock.close()

    def _publish_selected_card(self):
        """Best-effort UI metadata, never part of a magnetic ACK or game state."""
        target = self.slot_directory / 'selected_card.current'
        if target.is_symlink():
            return
        if self.selected_card is None:
            # Clear stale selection from an earlier managed reader session.
            try:
                target.unlink(missing_ok=True)
            except OSError:
                pass
            return
        name = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='ascii',
                                             dir=self.slot_directory, prefix='.pine-current-',
                                             delete=False) as stream:
                name = stream.name
                stream.write(self.selected_card + '\n')
            if not target.is_symlink():
                os.replace(name, target)
                name = None
        except OSError:
            pass
        finally:
            if name is not None:
                try:
                    os.unlink(name)
                except OSError:
                    pass

    def _consume_selection_marker(self):
        marker = self.slot_directory / 'select_card.request'
        if marker.is_symlink() or self.position != 0x30:
            return
        if not (self.state == 0x30 or
                self.current == 0x33 and self.waiting_existing_card):
            return
        try:
            if not marker.is_file() or marker.stat().st_size > 64:
                return
            selection = marker.read_text(encoding='ascii').strip()
        except (OSError, UnicodeError):
            return
        try:
            marker.unlink()
        except OSError:
            return
        self.select_card(selection)

    def close(self):
        # The native reference flushes a newly dispensed card when its model
        # exits. Do not discard a complete, acknowledged track on disconnect.
        try:
            self._commit_card()
        finally:
            if self.ui_insert is not None:
                self.ui_insert.cancel()
            self._release_card_lock()
            if self.print_sink is not None:
                try:
                    self.print_sink.close()
                except Exception:
                    pass

    def request(self, packet):
        """Process one checked request frame or an ENQ; return reply bytes."""
        if packet == bytes((ENQ,)):
            return self._enquiry()
        if len(packet) < 8 or packet[0] != STX or packet[1] != len(packet) - 2 or packet[-2] != ETX:
            return bytes((NACK,))
        checksum = 0
        for value in packet[1:]:
            checksum ^= value
        if checksum:
            return bytes((NACK,))
        cmd = packet[2]
        if self.ui_insert is not None:
            self.ui_insert.cancel()
        args = packet[6:-2]  # discard the three host-status bytes
        # Preempting an eject completes any previous physical ejection.
        if self.current == 0x80 and self.dirty:
            self._commit_card()
            self.position = 0x30
            self._release_card_lock()
        self.current = cmd
        self.polls = 0
        self.state = 0x30
        self.error = 0x30
        self.read_data = b''
        self.read_pending = False
        self.waiting_existing_card = False
        self.blank_read_pending = False
        self.read_mode = 0x30
        self.read_track = 0
        self.cleaning_insert_armed = False
        self.cleaning_step = 0
        self.printer_active = False
        self.printer_error_pending = False
        self.pending_print = None
        self.eject_empty = False
        if cmd == 0x10:  # initialize
            self.print_conditions = None
            if self.dirty:
                self._commit_card()
            self._release_card_lock()
            self._issued_new_stock = False
            self.position = 0x30
            self.print_queue.clear()
            self.print_layers.clear()
            self.capture_incomplete = False
            self._dispensed_design = None
        elif cmd == 0xB0:  # dispense: native Cobra helper settles to R/W head
            if self.position == 0x30:
                self._issued_new_stock = True
                self.position = 0x31
                self.tracks = [b'', b'', b'']
                self.dirty = False
                self._loaded_name = None
                self._loaded_original = None
                self.print_queue.clear()
                self.print_layers.clear()
                self.capture_incomplete = False
                # The physical card stock's artwork is chosen at dispense,
                # never on a returning player's read or at every print pass.
                try:
                    self._dispensed_design = self.layouts.draw()
                except (OSError, ValueError):
                    self._dispensed_design = None
                    self.layout_errors += 1
        elif cmd == 0x53:  # write 69 bytes to selected track
            if (self.position != 0x31 or len(args) < 3 or
                    args[0] != 0x30 or args[2] not in (0x30, 0x31, 0x32) or
                    len(args[3:]) != TRACK_BYTES):
                self.error = 0x38  # illegal request
            else:
                self.tracks[args[2] - 0x30] = bytes(args[3:])
                self.dirty = True
        elif cmd == 0x33:  # native two-enquiry read; optionally capture a saved card
            if len(args) < 3 or args[0] not in (0x30, 0x31, 0x32) or args[2] not in (0x30, 0x31, 0x32):
                self.error = 0x38
            else:
                self.read_mode = args[0]
                self.read_track = args[2] - 0x30
                if self.position == 0x30:
                    # No card is present yet. Cobra must receive an actual
                    # RUNNING and WAITING response before a saved selected
                    # player can be automatically inserted on a later ENQ.
                    self.waiting_existing_card = True
                    self.state = 0x33
                elif self.read_mode != 0x32 and not self.tracks[self.read_track]:
                    self.error = 0x31
                else:
                    self.read_data = (b'' if self.read_mode == 0x32
                                      else self.tracks[self.read_track])
                    self.read_pending = True
                    self.state = 0x33
        elif cmd == 0xA0:  # cleaning uses the virtual maintenance card
            # Preserve RUNNING and WAITING_FOR_CARD before automatic insertion.
            self.state = 0x33
        elif cmd == 0x80:  # eject; status advances on following ENQs
            # With no card in the transport there is nothing to move: the
            # eject completes on the first ENQ. Reporting RUNNING with
            # R=30 (no card) made Cobra resend 0x80 at name entry and then
            # wait forever without polling (Experiment 4, runs L1 and u1).
            self.eject_empty = self.position == 0x30
            self.state = 0x33
        elif cmd == 0x7A:  # register font, even before a card is dispensed
            # The reference reader accepts registration without card motion.
            # It ignores unrecognized font lengths rather than guessing data.
            if len(args) == 73:
                self.fonts[args[0]] = bytes(args[1:])
        elif cmd == 0x7B:  # image print; no card is P=0x35 at first ENQ
            if self.position == 0x30:
                self.error = 0x35
                self.state = 0x33
                self.printer_error_pending = True
        elif cmd == 0x7C:  # queued/instant text printing
            if len(args) < 3:
                self.error = 0x41
                self.state = 0x33
                self.printer_error_pending = True
            elif self.position == 0x30:
                self.error = 0x35
                self.state = 0x33
                self.printer_error_pending = True
            else:
                # The original Printer::QueuePrintLine clears/appends before
                # "print now"; a wait request still moves the head but
                # produces no completed artwork on its own.
                if args[1] == 0x30:
                    self.print_queue.clear()
                line = dict(mode=chr(args[0]), bufferControl=chr(args[1]),
                            offset=args[2], data=list(args[3:]))
                if self.print_conditions is not None:
                    line['printConditionsRaw'] = list(self.print_conditions)
                self.print_queue.append(line)
                if len(self.print_queue) > 64 or args[0] not in (0x30, 0x31) or args[1] not in (0x30, 0x31):
                    self.capture_incomplete = True
                if args[0] == 0x30 and not self.capture_incomplete:
                    self.pending_print = self._print_snapshot()
                self.printer_active = True
        elif cmd == 0x7D:  # erase printed surface, same head-motion sequence
            if self.position == 0x30:
                self.error = 0x35
                self.state = 0x33
                self.printer_error_pending = True
            else:
                self.printer_active = True
        elif cmd == 0x7E:  # barcode checks card presence on second ENQ
            self.state = 0x33
        elif cmd == 0x78:
            self.print_conditions = bytes(args)
        elif cmd in (0x20, 0x40, 0xC0, 0xC1, 0xF5):
            # Single-step controls: no card transport or printed-file output.
            pass
        else:
            self.state = 0x32  # illegal command, not silent success
        return bytes((ACK,))

    def insert_existing_card(self, filename):
        """Insert a checked saved card only while original 0x33 is waiting."""
        if not (self.current == 0x33 and self.waiting_existing_card
                and self.position == 0x30 and valid_saved_name(filename)):
            return False
        lock = try_lock_card(self.directory, filename)
        if lock is None:
            return False
        try:
            payload = self.inventory.load(filename)
        except (OSError, ValueError):
            lock.close()
            return False
        tracks = [payload[i:i + TRACK_BYTES]
                  for i in range(0, len(payload), TRACK_BYTES)]
        while len(tracks) < 3:
            tracks.append(b'')
        if self.read_mode != 0x32 and not tracks[self.read_track]:
            lock.close()
            return False
        self._card_lock = lock
        self.tracks = tracks
        self._loaded_name = filename
        self._loaded_original = payload
        self._dispensed_design = None
        if self.auto_selection_enabled:
            self.selected_card = filename
            self._publish_selected_card()
        self.dirty = False
        self.position = 0x31
        self.waiting_existing_card = False
        self._card_event('INSERTED', filename)
        self.read_data = (b'' if self.read_mode == 0x32
                          else tracks[self.read_track])
        self.read_pending = True
        self.polls = 0
        self.state = 0x33
        return True

    def insert_blank_card(self):
        """Insert unrecorded stock without fabricating magnetic data."""
        if not (self.current == 0x33 and self.waiting_existing_card
                and self.position == 0x30):
            return False
        self.tracks = [b'', b'', b'']
        self._loaded_name = self._loaded_original = None
        self._dispensed_design = None
        self.dirty = False
        self.position = 0x31
        self.waiting_existing_card = False
        self._card_event('INSERTED', 'blank')
        self.read_data = b''
        # Report physical insertion and a running read before its result.
        self.blank_read_pending = True
        self.read_pending = False
        self.error = 0x30
        self.state = 0x33
        self.polls = 0
        return True

    def _consume_insertion_requests(self):
        """Optional explicit operator handoff, polled only while waiting.

        A selection never places a card in the reader at boot. An original
        0x33 must reach WAITING before a saved selected card is automatically
        inserted; a queued operator insertion overrides that default.
        Original 0x80 triggers eject; optional
        removal simply models the user taking the card after it reaches R=34.
        These marker files are private to one cabinet and never form guest
        UART commands.
        """
        self._consume_selection_marker()
        if self.current == 0x33 and self.waiting_existing_card:
            # A selected filename is not a physical insertion at boot.
            # The original guest must receive a WAITING response first.
            marker = self.slot_directory / 'insert_card.request'
            if not marker.is_symlink():
                try:
                    name = (marker.read_text(encoding='ascii').strip()
                            if marker.is_file() and marker.stat().st_size <= 64 else None)
                except (OSError, UnicodeError):
                    name = None
                if name is not None:
                    if name != 'blank' and not valid_saved_name(name):
                        # Reject malformed operator requests, but leave a
                        # legitimate busy player's request queued.
                        try:
                            marker.unlink()
                        except OSError:
                            pass
                        return
                    accepted = (self.insert_blank_card() if name == 'blank'
                                else self.insert_existing_card(name))
                    # Retain a busy player's request so another cabinet can
                    # finish its card operation before this reader inserts.
                    if accepted:
                        try:
                            marker.unlink()
                        except OSError:
                            pass
                    return
            if (self.ui_insert is not None and self.state == 0x34 and self.polls >= 2
                    and self.ui_insert.consume()):
                if (not marker.exists() and not marker.is_symlink() and
                        self.selected_card is not None and valid_saved_name(self.selected_card)):
                    if self.insert_existing_card(self.selected_card):
                        self.ui_insert.cancel()
                return
            # After at least one WAITING reply has reached Cobra, simulate
            # its player reinserting the persistently selected saved card.
            # Do NOT automatically insert a blank, guess an unselected card,
            # or override an explicit pending request (including a busy card).
            if (self.auto_insert_selected and self.auto_selection_enabled and
                    self.state == 0x34 and self.polls >= 2 and
                    self.selected_card is not None and self.selected_card != 'blank' and
                    valid_saved_name(self.selected_card) and not marker.exists() and
                    not marker.is_symlink()):
                self.insert_existing_card(self.selected_card)
        if self.current == 0x80 and self.position == 0x34:
            marker = self.slot_directory / 'remove_card.request'
            if not marker.is_symlink():
                try:
                    if marker.is_file() and marker.stat().st_size == 0:
                        marker.unlink()
                        self.position = 0x30
                        self._release_card_lock()
                except OSError:
                    pass
        if self.current == 0xA0 and self.state == 0x34:
            # The maintenance card is virtual and independent of player data.
            # Preserve compatibility with explicit legacy insertion markers.
            marker = self.slot_directory / 'cleaning_card.insert'
            try:
                if not marker.is_symlink() and marker.is_file():
                    marker.unlink()
            except OSError:
                pass
            self.insert_cleaning_card()

    def insert_cleaning_card(self):
        """Explicit, one-shot simulated cleaning-card insertion.

        Called automatically while the game waits for a cleaning card.
        This does NOT create magnetic track data or a card.bin file.
        """
        if (self.current != 0xA0 or self.position != 0x30 or
                self.cleaning_insert_armed or self.state != 0x34):
            return False
        self.cleaning_insert_armed = True
        return True

    def _enquiry(self):
        self._consume_insertion_requests()
        self.polls += 1
        if self.current == 0x33 and self.waiting_existing_card and self.polls >= 2:
            self.state = 0x34  # first ENQ stays RUNNING, then WAITING
            if self.polls == 2:
                if self.ui_insert is not None:
                    self.ui_insert.begin()
                self._card_event('WAITING', self.selected_card)
        if self.current == 0x33 and self.blank_read_pending:
            if self.polls == 1:
                self.state = 0x33  # R=31 P=30 S=33
            elif self.polls == 2:
                self.error = 0x30 if self.read_mode == 0x32 else 0x31
                self.state = 0x33  # latch error while still RUNNING
            else:
                self.state = 0x30
                self.blank_read_pending = False
        if self.current == 0x33 and self.read_pending:
            if self.polls == 1:
                self.state = 0x33
            elif self.polls >= 2:
                self.state = 0x30
                self.read_pending = False
        if self.current == 0xA0:
            if self.polls == 1:
                self.state = 0x33
            elif not self.cleaning_insert_armed and self.cleaning_step == 0:
                self.state = 0x34  # WAITING_FOR_CARD; not ILLEGAL_COMMAND
            else:
                self.cleaning_step += 1
                self.state = 0x33
                if self.cleaning_step == 1:
                    self.position = 0x31
                elif self.cleaning_step == 2:
                    self.position = 0x32
                elif self.cleaning_step == 3:
                    self.position = 0x34
                else:
                    self.position = 0x30
                    self.state = 0x30
                    self.cleaning_insert_armed = False
        if self.printer_error_pending:
            # CardIo::SetPError clears runningCommand but does not reset
            # S::RUNNING_COMMAND until the *next* enquiry.
            if self.polls >= 2:
                self.state = 0x30
                self.printer_error_pending = False
        if self.printer_active and self.current in (0x7C, 0x7D):
            # YACardEmu calls 0x7C/0x7D at steps 0,1,2:
            # first ENQ thermal head, second return to magnetic head,
            # third still BUSY, fourth reports NO_JOB.
            if self.polls == 1:
                self.position = 0x32
                self.state = 0x33
            elif self.polls in (2, 3):
                self.position = 0x31
                self.state = 0x33
            else:
                self.position = 0x31
                self.state = 0x30
                self.printer_active = False
                self.print_cycles += 1
                if self.current == 0x7C and self.pending_print is not None:
                    if len(self.print_layers) + len(self.pending_print) > 64:
                        self.capture_incomplete = True
                    else:
                        self.print_layers.extend(
                            dict(line, printCycle=self.print_cycles,
                                 **({'executionConditionsRaw': list(self.print_conditions)}
                                    if self.print_conditions is not None else {}))
                            for line in self.pending_print)
                elif self.current == 0x7D:
                    self.print_layers.clear()
                self.pending_print = None
        if self.current == 0x7E:
            # Barcode handler checks card presence in step 1; it remains
            # RUNNING_COMMAND through the step 2 terminal enquiry.
            if self.polls == 2 and self.position == 0x30:
                self.error = 0x38
            if self.polls >= 4:
                self.state = 0x30
        if self.current == 0x80 and self.eject_empty and self.position == 0x30:
            if self.polls == 1:
                self._card_event('REMOVED', self.selected_card)
                self._issued_new_stock = False
                self._release_card_lock()
                self._dispensed_design = None
            self.state = 0x30
        elif self.current == 0x80:
            if self.polls == 3 and self.position == 0x31:
                self._commit_card()
                self.position = 0x34  # eject position
                self._card_event('EJECTED', self.selected_card)
            elif self.polls >= 4:
                self.position = 0x30
                if self.polls == 4:
                    self._card_event('REMOVED', self.selected_card)
                self._issued_new_stock = False
                self._release_card_lock()
                self._dispensed_design = None
            if self.polls >= 5:
                self.state = 0x30
        payload = (self.read_data if self.current == 0x33 and
                   self.polls >= 2 and not self.read_pending else b'')
        result = frame(self.current, self.position, self.error, self.state, payload)
        # The reader does not return the same magnetic readback twice.
        if payload:
            self.read_data = b''
        return result


def _handle_client(client, model):
    """Reader packet framing is independent of the local socket transport."""
    pending = bytearray()
    while True:
        chunk = client.recv(4096)
        if not chunk:
            break
        pending.extend(chunk)
        if len(pending) > 16384:
            raise ValueError('reader request backlog exceeded limit')
        while pending:
            if pending[0] == ENQ:
                n = 1
            elif pending[0] == STX:
                if len(pending) < 2:
                    break
                n = pending[1] + 2
                if n < 8 or n > MAX_FRAME:
                    raise ValueError('invalid reader request size')
            else:
                del pending[0]
                continue
            if len(pending) < n:
                break
            packet = bytes(pending[:n]); del pending[:n]
            client.sendall(model.request(packet))


def serve(sock_path, card_dir, *, print_capture=False, selected_card=None, slot_directory=None,
          event_callback=None, auto_insert_selected=True, font_source=None, ui_insert_dir=None):
    """Serve a single supervised local client and stop on disconnect."""
    model = C1231LR(card_dir, print_capture=print_capture, selected_card=selected_card,
                    slot_directory=slot_directory, event_callback=event_callback,
                    auto_insert_selected=auto_insert_selected, font_source=font_source, ui_insert_dir=ui_insert_dir)
    address = Path(sock_path)
    if not hasattr(socket, 'AF_UNIX'):
        raise RuntimeError('local Unix-domain sockets are required for built-in reader')
    if len(os.fsencode(str(address))) >= 107:
        raise ValueError('reader socket path too long')
    bound = False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
            # The supervisor gives each reader a fresh private temporary dir.
            if address.exists():
                raise FileExistsError(f'reader socket already exists: {address}')
            server.bind(str(address))
            bound = True
            server.listen(1)
            print('READER MODEL READY', flush=True)
            with server.accept()[0] as client:
                _handle_client(client, model)
    finally:
        model.close()
        if bound:
            try:
                address.unlink(missing_ok=True)
            except OSError:
                pass


def serve_loopback(ready_file, secret_file, card_dir, *, print_capture=False, selected_card=None,
                   slot_directory=None, event_callback=None, auto_insert_selected=True, font_source=None, ui_insert_dir=None):
    """Windows-compatible localhost transport, authenticated per session."""
    from .loopback import HOST, accept_reader, record_port
    model = C1231LR(card_dir, print_capture=print_capture, selected_card=selected_card,
                    slot_directory=slot_directory, event_callback=event_callback,
                    auto_insert_selected=auto_insert_selected, font_source=font_source, ui_insert_dir=ui_insert_dir)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
            server.bind((HOST, 0))
            server.listen(1)
            record_port(ready_file, server.getsockname()[1])
            print('READER MODEL READY', flush=True)
            with accept_reader(server, secret_file) as client:
                _handle_client(client, model)
    finally:
        model.close()
        Path(ready_file).unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('socket', type=Path)
    parser.add_argument('cards', type=Path)
    parser.add_argument('--tcp-ready-file', type=Path)
    parser.add_argument('--auth-file', type=Path)
    parser.add_argument('--print-capture', action='store_true',
                        help='optionally spool completed card print data; no renderer needed')
    parser.add_argument('--font-source', choices=('auto','hardware','pack','fallback'), default=None,
                        help='printer font priority override; default auto (or PINE_PRINT_FONT_SOURCE)')
    parser.add_argument('--manual-insert', action='store_true',
                        help='require explicit insertion instead of auto-inserting selected cards')
    parser.add_argument('--ui-insert-dir', type=Path, help='private session UI shot mailbox')
    parser.add_argument('--card-events', action='store_true',
                        help='emit only card lifecycle action and numbered card filename')
    parser.add_argument('--slot-state-dir', type=Path,
                        help='private per-cabinet selection and insertion state')
    parser.add_argument('--selected-card', type=str, default=None,
                        help='blank or numbered player card for original 0x33 read')
    args = parser.parse_args(argv)
    event_cb = (lambda action, name: print(f'READER_CARD_EVENT {action} {name}',
                                           file=sys.stderr, flush=True)) if args.card_events else None
    try:
        if args.tcp_ready_file is not None:
            if args.auth_file is None or not args.tcp_ready_file.is_absolute() or not args.auth_file.is_absolute():
                parser.error('TCP reader requires absolute ready and auth files')
            serve_loopback(args.tcp_ready_file, args.auth_file, args.cards,
                           print_capture=args.print_capture, selected_card=args.selected_card,
                           slot_directory=args.slot_state_dir, event_callback=event_cb,
                           auto_insert_selected=not args.manual_insert, font_source=args.font_source,
                           ui_insert_dir=args.ui_insert_dir)
        else:
            if args.auth_file is not None:
                parser.error('auth file requires TCP reader mode')
            serve(args.socket, args.cards, print_capture=args.print_capture,
                  selected_card=args.selected_card, slot_directory=args.slot_state_dir,
                  event_callback=event_cb,
                  auto_insert_selected=not args.manual_insert, font_source=args.font_source,
                           ui_insert_dir=args.ui_insert_dir)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f'READER MODEL FAILED: {type(exc).__name__}', file=sys.stderr, flush=True)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
