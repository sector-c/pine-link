"""Experimental Cobra EX/JP late retry owner using the *real* OwnerBridge.

Research-only and NOT selected by hub/reader_auto.py. This joins a single
newly witnessed 0x10 request only for a separately verified Linux PCSX2x6
IOP-interpreter process. It is not a reset fence, general JIT hot patch,
Windows feature, or production card-reader admission path.

The standalone lab model demonstrated the transport. This adapter still
requires isolated native live qualification with the bundled reader.
"""
# SPDX-License-Identifier: GPL-3.0-only

import time

from . import stock_uart_bridge_probe as uart
from .pcsx2_iop_execution import inspect_linux_iop_mode
from .stock_uart_bridge_owner import OwnerBridge
from .stock_uart_late_observer import LateInitWitness
from .stock_uart_tx_budget import IopTxBudget
from arcade_profiles import identify
from platforms.linux import process_identity

# The original 16-byte limit leaves 81-byte font transfers stuck without
# the stock emulator's missing UART TX-empty interrupt. The 96-byte
# bounded research profile was live-tested in the IOP interpreter only.
LAB_TX_BUDGET = 96


class LabIopTxBudget(IopTxBudget):
    """Identical three-word original-source guard, with a 96-byte lab budget."""

    def __init__(self, profile_id):
        super().__init__(profile_id)
        self.guarded_words = tuple((address, original,
                                    (patched & 0xffff0000) | LAB_TX_BUDGET)
                                   for address, original, patched in self.guarded_words)


class InterpreterLateOwnerBridge(OwnerBridge):
    """Opt-in, never automatically dispatched; witness only *new* 0x10.

    The caller MUST already own one pinned, generation-checked PINE lease
    and corroborate the complete expected_process_identity with the hub's
    verified SO_PEERCRED Linux process identity before constructing this object.
    """

    def __init__(self, peer, reader, epoch, *, profile_id, expected_process_identity,
                 mode_inspector=inspect_linux_iop_mode):
        if profile_id not in ('cobra.ex', 'cobra.jp'):
            raise uart.BridgeRejected('late reader needs an exact Cobra EX/JP fingerprint')
        if (expected_process_identity is None or
                type(getattr(expected_process_identity, 'pid', None)) is not int or
                type(getattr(expected_process_identity, 'start_ticks', None)) is not int or
                not getattr(expected_process_identity, 'boot_id', None) or
                expected_process_identity.pid <= 0 or expected_process_identity.start_ticks <= 0):
            raise uart.BridgeRejected('late reader needs a verified process generation')
        super().__init__(peer, reader, epoch, profile_id=profile_id,
                         coalesce_status=True,
                         enable_iop_uart_tx_budget=False,
                         expected_process=None)
        self.witness = LateInitWitness(peer, epoch)
        self.mode_inspector = mode_inspector
        self.expected_process_identity = expected_process_identity
        self.tx_budget = LabIopTxBudget(profile_id)
        self.late_retry_start = None
        self.step_phase = 'late-retry-readonly-witness'

    def try_attach(self):
        """Make one bounded, separately authorized experimental handoff.

        The ordinary owner's early try_attach() is deliberately NOT called;
        its first-boot-only cursor assumptions cannot authorize late join.
        On any failure after the one-shot IOP code write, the caller must
        quarantine this guest. Never replay a partial commit.
        """
        if self.accepted:
            raise uart.BridgeRejected('late reader cannot reattach a previous guest')
        self.step_phase = 'late-retry-readonly-witness'
        sample = self.witness.sample()
        if (sample.kind != 'witnessed-new-init' or
                sample.new_init_count != 1 or sample.new_init_start < len(uart.INIT) or
                sample.new_init_start > 4*len(uart.INIT)):
            return False
        # The original game retries roughly once per second. A witnessed
        # byte pattern does not remain an admissible event indefinitely.
        # Timeouts are explicit, never an invitation to answer an older
        # request. This gate runs before any guest-memory write.
        if (sample.observed_at <= 0 or
                not 0 <= time.monotonic()-sample.observed_at <= 0.55):
            raise uart.BridgeRejected('late reader original init witness is stale')
        # The first transmitted frame is deliberately ignored. The prior
        # TX data must have been fully consumed and the new nine bytes
        # must have been independently witnessed on the same PINE epoch.
        self.step_phase = 'late-retry-owner-verification'
        pid = self._verified_peer_pid()
        proc = process_identity(pid)
        if proc != self.expected_process_identity:
            raise uart.BridgeRejected('late reader process generation changed')
        mode = self.mode_inspector(pid, proc.start_ticks)
        if mode.mode != 'interpreter':
            raise uart.BridgeRejected('late IOP patch requires corroborated interpreter mode')
        identity = identify(self.peer)
        if identity.id != self.profile_id:
            raise uart.BridgeRejected('late reader guest executable fingerprint changed')
        self._verify_connection()
        if self.peer.vm_status() != 0:
            raise uart.BridgeRejected('late reader guest is not running')
        before = uart._read_globals(self.peer)
        uart._check_globals(before)
        uart._check_original_code(self.peer)
        if (before['tx_prod'] != sample.tx_producer or
                before['tx_cons'] != sample.tx_producer or
                before['rx_prod'] or before['rx_cons']):
            raise uart.BridgeRejected('late reader UART changed after the witnessed retry')
        ee = self._ee_queue()
        if ee[2] != 0:
            raise uart.BridgeRejected('late reader EE outgoing queue is not idle')
        if uart._read_globals(self.peer) != before:
            raise uart.BridgeRejected('late reader UART prepatch snapshot unstable')
        # This is the ONLY guest writer operation during initial handoff.
        # Lab source guard rejects changed/unrecognized source instructions,
        # then installs three words and reads them back, without modifying
        # any original queue cursors or EE card states.
        self.step_phase = 'late-retry-research-iop-commit'
        self.tx_budget.install(self.peer)
        self._verify_connection()
        if (self._verified_peer_pid() != pid or self.peer.vm_status() != 0 or
                uart._read_globals(self.peer) != before):
            raise uart.BridgeRejected('late reader guest changed during IOP patch commit')
        self.prev_rx = before
        self.ee_previous = ee
        self.initial_pid = pid
        self.tx_cursor = sample.new_init_start
        self.last_fingerprint = time.monotonic()
        self.late_retry_start = sample.new_init_start
        self.accepted = True
        self.step_phase = 'late-retry-owner-attached'
        print('OWNER_EXPERIMENTAL_LATE_RETRY_ATTACHED',
              f'profile={self.profile_id}',f'pid={pid}',
              f'original_tx_cursor={self.tx_cursor}',
              f'budget={LAB_TX_BUDGET}',flush=True)
        return True
