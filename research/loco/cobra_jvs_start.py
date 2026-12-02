"""Observe original Cobra JVS P1 Start through the already-leased PINE client.

Read-only EE observation. Never modifies the game, synthesizes a JVS packet,
or competes for a second PINE connection. The only action is asking the
current cabinet's picker to enqueue its selected saved card for the physical
C1231LR reader after the original game's WAITING status.
"""
# SPDX-License-Identifier: GPL-3.0-only
import time

# 32-bit-aligned EE reads; the switch halfword is in bits 16..31.
# Original CBRLOAD disassembly: EX 0x002AAF58, JP 0x002AB0D8.
# JVS P1 Start = 0x0080; game's byte-swapped halfword = 0x8000.
# EX: src 0x00CF8532, dst 0x00CF8B12.
# JP: src 0x00CF8732, dst 0x00CF8D12.
SWITCH_WORDS = {
    'cobra.ex': (0x00CF8530, 0x00CF8B10),
    'cobra.jp': (0x00CF8730, 0x00CF8D10),
}
START_MASK = 0x8000
CONVERSION_MASK = 0xFFFC


class JvsStartCardGate:
    """Gate a saved-card insertion behind a fresh Start press while waiting."""

    def __init__(self, profile_id, queue_insert, *, interval=0.02, clock=time.monotonic):
        if profile_id not in SWITCH_WORDS or not callable(queue_insert):
            raise ValueError('unsupported Cobra revision or absent card action')
        if not 0.005 <= interval <= 0.1:
            raise ValueError('JVS polling interval outside safe bounds')
        self.profile_id = profile_id
        self.addresses = SWITCH_WORDS[profile_id]
        self.queue_insert = queue_insert
        self.interval = interval
        self.clock = clock
        self.queued = 0
        self.reset()

    def reset(self):
        self.waiting = False
        self.released_while_waiting = False
        self.last_poll = None
        self.read_failures = 0

    def on_delivered_reader_status(self, frame):
        """Respond only to a status ACTUALLY published into guest RX memory."""
        if len(frame) < 8 or frame[0] != 2:
            return
        command, position, state = frame[2], frame[3], frame[5]
        if command == 0x33 and position == 0x30 and state == 0x34:
            if not self.waiting:
                self.waiting = True
                self.released_while_waiting = False
                self.last_poll = None
        elif command != 0x33 or position != 0x30 or state == 0x30:
            # Insertion, eject/another command, or completed read.
            self.reset()

    def poll(self, peer):
        if not self.waiting:
            return False
        now = self.clock()
        if self.last_poll is not None and now - self.last_poll < self.interval:
            return False
        self.last_poll = now
        try:
            source, target = peer.words(self.addresses)
            if type(source) is not int or type(target) is not int:
                return False
            source = (source >> 16) & 0xFFFF
            target = (target >> 16) & 0xFFFF
            # Original Cobra's JVS parser copies this halfword while clearing
            # low bits 0/1. Reject stale, unrelated or mismatched EE values.
            if (source & CONVERSION_MASK) != target:
                return False
            down = bool(source & START_MASK)
        except (OSError, RuntimeError, ValueError, EOFError, TimeoutError):
            # Unavailable input never causes insertion or affects UART ACKs.
            self.read_failures += 1
            return False
        if not down:
            self.released_while_waiting = True
            return False
        if not self.released_while_waiting:
            return False
        self.released_while_waiting = False  # one action per fresh press
        try:
            queued = self.queue_insert() is True
        except (OSError, RuntimeError, ValueError):
            queued = False
        if queued:
            self.waiting = False
            self.queued += 1
            print('READER JVS START INSERT REQUESTED',
                  f'profile={self.profile_id}', flush=True)
        return queued
