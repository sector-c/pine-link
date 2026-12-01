"""Read-only original Cobra JP EE reader-retry state corroborator.

Original JP CBR1 getter instruction words were read directly from a running
unmodified guest. The GP base was independently recovered as 0x005A20F0
from the stock PCSX2x6 v0.2.22 emulated EE GPRs, read-only. These offsets
are NOT derived from Cobra EX or a guessed GP.

Observations:
  EE GP+signed 0x9410: 0 before init, 1 over all 5 original 0x10 retries,
                       0 after timed-out retries; 6 during answered init.
  EE GP+signed 0x9404: 0 while waiting, FF after unanswered timeout;
                       30 after successful initial ACK/status.
The other two getter fields also became 30 after an accepted reader.

Correlated transitions are NOT a VM reset fence, not an EE waiting-state
proof, and NEVER authorize RX writes, IOP code modifications, late joins,
or a session takeover. An existing owner must remain the only writer.
"""
# SPDX-License-Identifier: GPL-3.0-only
from dataclasses import dataclass
import time

from . import stock_uart_bridge_probe as uart

JP_GP_RESEARCH = 0x005A20F0
# Exact four original JP CBR1 getters. For this revision lw v0, offset(gp).
JP_GETTERS = (
    (0x002EAA20, 0x8F829410),
    (0x002EAA30, 0x8F829408),
    (0x002EAA40, 0x8F829404),
    (0x002EAA50, 0x8F829400),
)
# Report in the order: 0x9410, 0x9404, 0x9408, 0x9400.
EE_FIELDS = (0x0059B500, 0x0059B4F4, 0x0059B4F8, 0x0059B4F0)


@dataclass(frozen=True)
class JpEeRetrySnapshot:
    phase: str
    fields: tuple = ()
    tx_writer: int = -1
    tx_drain: int = -1
    rx_writer: int = -1
    rx_drain: int = -1
    observed_at: float = 0.0


class JpEeRetryObserver:
    """Never writes and never returns a production admission decision."""

    def __init__(self, peer, pinned_epoch, *, profile_id='cobra.jp',
                 clock=time.monotonic):
        if profile_id != 'cobra.jp':
            raise ValueError('original JP CBR1 EE getter evidence is not EX evidence')
        self.peer = peer
        self.epoch = pinned_epoch
        self.clock = clock

    def _pin(self):
        if not self.peer.connection_is_pinned(self.epoch):
            raise uart.BridgeRejected('JP EE observer lost PINE process epoch')

    def sample(self):
        self._pin()
        state = self.peer.vm_status()
        if state == 1:
            return JpEeRetrySnapshot('paused')
        if state != 0:
            raise uart.BridgeRejected('JP EE observer VM not running')
        before = uart._read_globals(self.peer)
        if before['state'] != 0x004E2111:
            return JpEeRetrySnapshot('waiting-original-uart')
        uart._check_globals(before)
        uart._check_original_code(self.peer)

        actual = tuple(self.peer.words(address for address, _ in JP_GETTERS))
        if actual != tuple(expected for _, expected in JP_GETTERS):
            raise uart.BridgeRejected('unknown original Cobra JP EE reader getters')

        a = tuple(self.peer.words(EE_FIELDS))
        b = tuple(self.peer.words(EE_FIELDS))
        after = uart._read_globals(self.peer)
        self._pin()
        if self.peer.vm_status() != 0:
            raise uart.BridgeRejected('JP EE observer VM state changed during sample')
        if len(a) != 4 or len(b) != 4 or any(
                not isinstance(v, int) or not 0 <= v <= 0xFFFFFFFF
                for v in a + b):
            raise uart.BridgeRejected('invalid JP EE field sample')
        if before != after or a != b:
            return JpEeRetrySnapshot('unstable-snapshot')
        tx_writer, tx_drain = after['tx_cons'], after['tx_prod']
        rx_writer, rx_drain = after['rx_prod'], after['rx_cons']
        fields = a
        if rx_writer != 0 or rx_drain != 0:
            phase = 'existing-reader-traffic'
        elif fields == (1, 0, 0, 0):
            # Still only candidate evidence; timeout may race the sample.
            phase = 'retry-active-candidate'
        elif fields == (0, 0xFF, 0, 0):
            phase = 'unanswered-retries-exhausted'
        elif fields == (0, 0, 0, 0) and tx_writer == tx_drain == 0:
            phase = 'pre-first-init'
        else:
            phase = 'unclassified'
        return JpEeRetrySnapshot(
            phase, fields, tx_writer, tx_drain, rx_writer, rx_drain,
            self.clock())
