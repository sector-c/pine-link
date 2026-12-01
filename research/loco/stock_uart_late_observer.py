"""Read-only witness for *new* original Cobra 0x10 initialization retries.

This module DOES NOT authorize RX writes, IOP patching, reader-model
replies, or hot attachment. A witnessed TX retry is necessary evidence,
not proof that the EE game's timeout/reader callback still awaits a reply.

Use only on a hub-pinned PINE lease or a separately isolated read-only
research VM. No PINE reset fence exists: an unannounced reset remains unsafe.
"""
# SPDX-License-Identifier: GPL-3.0-only
from dataclasses import dataclass
import time

from . import stock_uart_bridge_probe as original

# Limit the maximum new TX observed in one polling interval. An entire
# 256-byte revolution would be ambiguous because indexes are modulo 256.
MAX_NEW_BYTES = 64


@dataclass(frozen=True)
class LateInitSample:
    kind: str
    tx_producer: int = -1
    tx_consumer: int = -1
    retries: int = 0
    observed_at: float = 0.0
    # A conservative handoff hint for a *single* complete new 0x10 frame.
    # This is NOT an authorization to publish anything to the guest.
    new_init_start: int = -1
    new_init_count: int = 0


class LateInitWitness:
    """Observe only future TX movements relative to the first verified sample.

    The bridge's existing try_attach must NOT be used to replay packets from
    an already-consumed TX buffer. This observer has no writer interface.
    """

    def __init__(self, peer, pinned_epoch, *, clock=time.monotonic):
        self.peer = peer
        self.epoch = pinned_epoch
        self.clock = clock
        self.previous = None
        self.pending = bytearray()
        self.retries = 0
        self.initialized_at = None
        self.last_new_retry_at = None
        self.samples = 0

    def _pinned(self):
        if not self.peer.connection_is_pinned(self.epoch):
            raise original.BridgeRejected('late-init witness lost pinned PINE epoch')

    def _state(self):
        self._pinned()
        vm = self.peer.vm_status()
        if vm == 2:
            raise original.BridgeRejected('late-init witness VM shut down')
        if vm == 1:
            # We cannot prove that an operator pause didn't include a
            # same-process reset. Before baseline is fine; afterward, a
            # paused/resumed guest needs a new owner generation fence.
            if self.previous is not None:
                raise original.BridgeRejected('late-init witness VM paused after baseline')
            return None
        if vm != 0:
            raise original.BridgeRejected('late-init witness VM status unknown')
        # A not-yet-loaded module returns a nonmatching state marker below.
        # Malformed PINE responses or short snapshots must be HARD failures,
        # never silently reclassified as waiting-for-boot.
        before = original._read_globals(self.peer)
        if before['state'] != 0x004E2111:
            if self.previous is not None:
                # A module disappearing/reinitializing is *not* a fresh
                # init retry. Never carry prior ring cursors across it.
                raise original.BridgeRejected('late-init original UART vanished after baseline')
            return False
        original._check_globals(before)
        original._check_original_code(self.peer)
        after = original._read_globals(self.peer)
        if before != after:
            return 'unstable'
        # A reader response already present is another owner's activity,
        # never an invitation for PiNE.LINK to join.
        if before['rx_prod'] != 0 or before['rx_cons'] != 0:
            raise original.BridgeRejected('late-init witness found prior UART RX activity')
        return before

    def _new_tx(self, start, count):
        offsets = tuple((start+i) % original.TX_CAP for i in range(count))
        aligned = tuple(sorted(set(offset & ~3 for offset in offsets)))
        addresses = tuple(original.IOP+original.TX_BUF+offset for offset in aligned)
        first = self.peer.words(addresses)
        second = self.peer.words(addresses)
        if len(first) != len(aligned) or first != second:
            return None
        words = dict(zip(aligned, first))
        return bytes((words[offset & ~3] >> (8*(offset & 3))) & 255
                     for offset in offsets)

    def sample(self):
        """Return a diagnostic observation, never an attachment permission."""
        self.samples += 1
        state = self._state()
        if state is None:
            return LateInitSample('paused')
        if state is False:
            return LateInitSample('waiting-for-original-uart')
        if state == 'unstable':
            return LateInitSample('unstable-snapshot')
        m = state
        now = self.clock()
        if self.previous is None:
            # An existing outstanding TX frame could be partially transmitted.
            # Wait for the original UART to catch up; do not assume any bytes
            # currently in the ring belong to the upcoming reader session.
            if m['tx_cons'] != m['tx_prod']:
                return LateInitSample('tx-outstanding-at-start',
                                      m['tx_prod'], m['tx_cons'])
            self.previous = m
            self.initialized_at = now
            return LateInitSample('baseline-only', m['tx_prod'],m['tx_cons'],
                                  observed_at=now)
        old = self.previous
        if m['tx_cons'] != old['tx_cons'] and m['tx_prod'] == old['tx_prod']:
            # Delayed consumption can be legitimate. It cannot prove a new
            # initialized frame, so record it without raising a false event.
            self.previous = m
            return LateInitSample('consumer-only',m['tx_prod'],m['tx_cons'],
                                  self.retries,now)
        distance = (m['tx_prod']-old['tx_prod']) % original.TX_CAP
        if distance == 0:
            return LateInitSample('unchanged',m['tx_prod'],m['tx_cons'],
                                  self.retries,now)
        if distance > MAX_NEW_BYTES:
            raise original.BridgeRejected('late-init TX jump is ambiguous')
        fragment = self._new_tx(old['tx_prod'],distance)
        if fragment is None:
            return LateInitSample('unstable-tx-ring',m['tx_prod'],m['tx_cons'],
                                  self.retries,now)
        if original._read_globals(self.peer) != m:
            return LateInitSample('unstable-cursors',m['tx_prod'],m['tx_cons'],
                                  self.retries,now)
        # If the STX frame spans multiple stable samples, the original
        # message begins at the earlier fragment, not the most recent cursor.
        frame_start = (old['tx_prod'] - len(self.pending)) % original.TX_CAP
        combined = self.pending + fragment
        expected = original.INIT
        completed = 0
        while len(combined) >= len(expected):
            if combined[:len(expected)] != expected:
                raise original.BridgeRejected('late-init saw non-initialization UART traffic')
            del combined[:len(expected)]
            completed += 1
        if not expected.startswith(combined):
            raise original.BridgeRejected('late-init frame prefix mismatch')
        self.pending = combined
        self.previous = m
        self.retries += completed
        if completed:
            self.last_new_retry_at = now
        # A pending tail, more than one observed frame, or unconsumed TX
        # cannot be forwarded as a single exact reader request. The bridge
        # may inspect this hint only after all independent owner checks.
        single = (completed == 1 and not combined and
                  m['tx_prod'] == m['tx_cons'])
        return LateInitSample('witnessed-new-init' if completed else 'partial-new-tx',
                              m['tx_prod'],m['tx_cons'],self.retries,now,
                              frame_start if single else -1, completed)
