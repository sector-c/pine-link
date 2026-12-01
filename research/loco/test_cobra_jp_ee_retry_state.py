"""Regression tests for advisory-only original JP EE retry state witnessing."""
import unittest

from . import stock_uart_bridge_probe as uart
from .cobra_jp_ee_retry_state import (
    JpEeRetryObserver, EE_FIELDS, JP_GETTERS, JP_GP_RESEARCH)


class FakeReadOnlyPeer:
    def __init__(self):
        self.pinned = True
        self.vm = 0
        self.calls = []
        self.mutate_ee_on_second_read = False
        self.ee_reads = 0
        self.registers = {}
        data = (0x004E2111, uart.TX_BUF, uart.TX_CAP, 0, 0,
                uart.RX_BUF, uart.RX_CAP, 0, 0)
        offsets = (0, 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24, 0x28, 0x2C)
        self.registers.update((uart.IOP + uart.GLOBAL + off, val)
                              for off, val in zip(offsets, data))
        self.registers.update((uart.IOP + offset, value)
                              for offset, value in uart.CODE_WORDS.items())
        self.registers.update(JP_GETTERS)
        self.registers.update((addr, 0) for addr in EE_FIELDS)

    def connection_is_pinned(self, epoch):
        return self.pinned and epoch == 41

    def vm_status(self):
        return self.vm

    def words(self, addresses):
        address_tuple = tuple(addresses)
        self.calls.append(address_tuple)
        if address_tuple == EE_FIELDS:
            self.ee_reads += 1
            if self.mutate_ee_on_second_read and self.ee_reads == 2:
                self.registers[EE_FIELDS[0]] = 0
        return tuple(self.registers.get(address, 0) for address in address_tuple)

    def counters(self, tx_writer=0, tx_drain=0, rx_writer=0, rx_drain=0):
        for off, val in ((0x18, tx_writer), (0x1C, tx_drain),
                         (0x28, rx_writer), (0x2C, rx_drain)):
            self.registers[uart.IOP + uart.GLOBAL + off] = val

    def fields(self, *values):
        assert len(values) == 4
        self.registers.update(zip(EE_FIELDS, values))


class JpEeRetryStateTests(unittest.TestCase):
    def setUp(self):
        self.peer = FakeReadOnlyPeer()
        self.obs = JpEeRetryObserver(self.peer, 41, clock=lambda: 42.5)

    def test_source_verified_original_jp_gp_addresses(self):
        self.assertEqual(JP_GP_RESEARCH, 0x005A20F0)
        for getter, expected in JP_GETTERS:
            offset = expected & 0xFFFF
            signed = offset - 65536 if offset & 0x8000 else offset
            self.assertIn(JP_GP_RESEARCH + signed, EE_FIELDS)

    def test_initial_original_uart_baseline(self):
        out = self.obs.sample()
        self.assertEqual(out.phase, 'pre-first-init')
        self.assertEqual(out.fields, (0, 0, 0, 0))
        self.assertEqual(out.observed_at, 42.5)

    def test_live_retry_candidate_not_a_writer_permission(self):
        self.peer.fields(1, 0, 0, 0)
        self.peer.counters(tx_writer=18, tx_drain=18)
        out = self.obs.sample()
        self.assertEqual(out.phase, 'retry-active-candidate')
        self.assertEqual((out.tx_writer, out.tx_drain), (18, 18))
        self.assertFalse(hasattr(self.obs, 'try_attach'))
        self.assertFalse(hasattr(self.obs, 'publish_reply'))

    def test_last_retry_timed_out_without_reader(self):
        self.peer.fields(0, 0xFF, 0, 0)
        self.peer.counters(tx_writer=45, tx_drain=45)
        self.assertEqual(self.obs.sample().phase,
                         'unanswered-retries-exhausted')

    def test_replied_reader_is_not_eligible_for_new_owner(self):
        self.peer.fields(6, 0x30, 0x30, 0x30)
        self.peer.counters(tx_writer=100, tx_drain=100,
                           rx_writer=9, rx_drain=9)
        self.assertEqual(self.obs.sample().phase,
                         'existing-reader-traffic')

    def test_unknown_state_is_never_treated_as_active_retry(self):
        self.peer.fields(2, 0, 0, 0)
        self.assertEqual(self.obs.sample().phase, 'unclassified')

    def test_mid_sample_guest_change_returns_unstable(self):
        self.peer.fields(1, 0, 0, 0)
        self.peer.mutate_ee_on_second_read = True
        self.assertEqual(self.obs.sample().phase, 'unstable-snapshot')

    def test_original_jp_getter_mismatch_fails_closed(self):
        self.peer.registers[JP_GETTERS[1][0]] = 0
        with self.assertRaisesRegex(uart.BridgeRejected, 'EE reader getters'):
            self.obs.sample()

    def test_original_iop_code_mismatch_fails_closed(self):
        self.peer.registers[uart.IOP + next(iter(uart.CODE_WORDS))] = 0
        with self.assertRaisesRegex(uart.BridgeRejected, 'fingerprint'):
            self.obs.sample()

    def test_out_of_bounds_uart_drain_is_not_normalized(self):
        self.peer.counters(tx_writer=6, tx_drain=306)
        with self.assertRaisesRegex(uart.BridgeRejected, 'invalid TX cursors'):
            self.obs.sample()

    def test_existing_rx_without_known_ee_values_is_also_owned(self):
        self.peer.counters(rx_writer=1, rx_drain=1)
        self.assertEqual(self.obs.sample().phase,
                         'existing-reader-traffic')

    def test_epoch_change_fails_closed(self):
        self.peer.pinned = False
        with self.assertRaisesRegex(uart.BridgeRejected, 'lost PINE'):
            self.obs.sample()

    def test_paused_vm_never_samples_guest_memory(self):
        self.peer.vm = 1
        self.assertEqual(self.obs.sample().phase, 'paused')
        self.assertFalse(self.peer.calls)

    def test_shutdown_vm_not_mistaken_for_missing_module(self):
        self.peer.vm = 2
        with self.assertRaisesRegex(uart.BridgeRejected, 'not running'):
            self.obs.sample()

    def test_uninitialized_module_is_not_retry_active(self):
        self.peer.registers[uart.IOP + uart.GLOBAL] = 0
        self.assertEqual(self.obs.sample().phase, 'waiting-original-uart')

    def test_cannot_apply_jp_evidence_to_ex(self):
        with self.assertRaisesRegex(ValueError, 'not EX evidence'):
            JpEeRetryObserver(self.peer, 41, profile_id='cobra.ex')


if __name__ == '__main__':
    unittest.main()
