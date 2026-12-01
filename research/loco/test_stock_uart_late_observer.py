"""Synthetic proof that stale Cobra UART history never counts as a live retry.

All cases use read-only PINE-like word snapshots. No emulator, game media,
card bytes, IOP patches or receive-ring writes are required.
"""
import unittest

from . import stock_uart_bridge_probe as b
from . import stock_uart_late_observer as late


class FakeReadOnlyPeer:
    def __init__(self):
        self.epoch = 14
        self.pinned = True
        self.status = 0
        self.calls = 0
        self.ring = bytearray(256)
        self.code = dict(b.CODE_WORDS)
        self.m = dict(state=0x004E2111,tx_ptr=b.TX_BUF,tx_cap=b.TX_CAP,
                      tx_cons=0,tx_prod=0,rx_ptr=b.RX_BUF,rx_cap=b.RX_CAP,
                      rx_cons=0,rx_prod=0)
        self.bad_ring_snapshot = False
        self.ring_reads = 0
        self.globals_reads = 0
        self.disturb_cursors_once = False

    def connection_is_pinned(self, epoch):
        return self.pinned and epoch == self.epoch

    def vm_status(self):
        return self.status

    def words(self, addresses):
        addresses = tuple(addresses)
        self.calls += 1
        global_offsets = dict(zip((0,0x10,0x14,0x18,0x1c,0x20,0x24,0x28,0x2c),
                           ('state','tx_ptr','tx_cap','tx_cons','tx_prod',
                            'rx_ptr','rx_cap','rx_prod','rx_cons')))
        if b.IOP+b.GLOBAL in addresses:
            self.globals_reads += 1
            if self.disturb_cursors_once and self.globals_reads == 2:
                self.m['tx_cons'] = (self.m['tx_cons']+1)%256
                self.disturb_cursors_once = False
        if any(b.IOP+b.TX_BUF<=address<b.IOP+b.TX_BUF+256 for address in addresses):
            self.ring_reads += 1
            if self.bad_ring_snapshot and self.ring_reads == 2:
                self.ring[0] ^= 1
        values = []
        for addr in addresses:
            off=addr-b.IOP
            if off in self.code:
                values.append(self.code[off])
            elif b.GLOBAL<=off<b.GLOBAL+0x30:
                values.append(self.m[global_offsets[off-b.GLOBAL]])
            elif b.TX_BUF<=off<b.TX_BUF+256:
                values.append(int.from_bytes(
                    bytes(self.ring[(off-b.TX_BUF+i)%256] for i in range(4)), 'little'))
            else:
                raise AssertionError(f'unexpected read: {addr:08x}')
        return tuple(values)

    def append(self, payload, *, consumed=True):
        for value in payload:
            self.ring[self.m['tx_prod']] = value
            self.m['tx_prod'] = (self.m['tx_prod']+1)%256
        if consumed:
            self.m['tx_cons'] = self.m['tx_prod']

    def write_words(self, *args):
        raise AssertionError('read-only witness must never write guest RAM')


class LateInitWitnessTests(unittest.TestCase):
    def setup(self):
        p=FakeReadOnlyPeer()
        watcher=late.LateInitWitness(p,14,clock=lambda:123.4)
        return p,watcher

    def test_observes_new_init_after_original_empty_baseline(self):
        p,w=self.setup()
        self.assertEqual(w.sample().kind,'baseline-only')
        p.append(b.INIT)
        result=w.sample()
        self.assertEqual(result.kind,'witnessed-new-init')
        self.assertEqual(result.retries,1)
        self.assertEqual(result.new_init_start,0)
        self.assertEqual(result.new_init_count,1)
        self.assertEqual(result.tx_consumer,9)
        self.assertEqual(result.observed_at,123.4)
        self.assertEqual(w.sample().kind,'unchanged')
        self.assertEqual(w.retries,1)

    def test_late_exact_second_retry_supplies_original_ring_start_only(self):
        p,w=self.setup()
        p.append(b.INIT)
        self.assertEqual(w.sample().kind,'baseline-only')
        p.append(b.INIT)
        result=w.sample()
        self.assertEqual((result.new_init_start,result.tx_producer),(9,18))
        self.assertEqual(result.new_init_count,1)
        self.assertEqual(w.sample().new_init_start,-1)

    def test_fragmented_second_retry_preserves_first_byte_cursor(self):
        p,w=self.setup()
        p.append(b.INIT)
        w.sample()
        p.append(b.INIT[:4])
        self.assertEqual(w.sample().new_init_start,-1)
        p.append(b.INIT[4:])
        result=w.sample()
        self.assertEqual((result.new_init_start,result.tx_producer),(9,18))

    def test_incomplete_or_unconsumed_retry_is_not_single_handoff_hint(self):
        p,w=self.setup()
        w.sample()
        p.append(b.INIT,consumed=False)
        result=w.sample()
        self.assertEqual(result.kind,'witnessed-new-init')
        self.assertEqual(result.new_init_count,1)
        self.assertEqual(result.new_init_start,-1)

    def test_stale_init_at_nine_nine_does_not_count(self):
        p,w=self.setup()
        p.append(b.INIT)
        self.assertEqual(w.sample().kind,'baseline-only')
        self.assertEqual(w.sample().kind,'unchanged')
        self.assertEqual(w.retries,0)
        p.append(b.INIT)
        self.assertEqual(w.sample().kind,'witnessed-new-init')
        self.assertEqual(w.retries,1)

    def test_multiple_original_retries_within_one_poll(self):
        p,w=self.setup()
        p.append(b.INIT)
        w.sample()
        p.append(b.INIT*3)
        result=w.sample()
        self.assertEqual(result.kind,'witnessed-new-init')
        self.assertEqual(result.retries,3)
        self.assertEqual(result.new_init_start,-1)
        self.assertEqual(result.new_init_count,3)
        self.assertEqual(result.tx_producer,36)

    def test_partial_frame_not_promoted_until_whole_checksum_valid_packet(self):
        p,w=self.setup()
        w.sample()
        p.append(b.INIT[:3])
        self.assertEqual(w.sample().kind,'partial-new-tx')
        self.assertEqual(w.retries,0)
        p.append(b.INIT[3:6])
        self.assertEqual(w.sample().kind,'partial-new-tx')
        self.assertEqual(w.retries,0)
        p.append(b.INIT[6:])
        self.assertEqual(w.sample().kind,'witnessed-new-init')
        self.assertEqual(w.retries,1)

    def test_wraparound_reads_only_new_bytes(self):
        p,w=self.setup()
        p.m['tx_cons']=p.m['tx_prod']=252
        self.assertEqual(w.sample().kind,'baseline-only')
        p.append(b.INIT)
        self.assertEqual(w.sample().kind,'witnessed-new-init')
        self.assertEqual(w.retries,1)
        self.assertEqual(p.m['tx_prod'],5)

    def test_initial_queued_tx_is_not_treated_as_new(self):
        p,w=self.setup()
        p.append(b.INIT,consumed=False)
        self.assertEqual(w.sample().kind,'tx-outstanding-at-start')
        self.assertIsNone(w.previous)
        p.m['tx_cons']=9
        self.assertEqual(w.sample().kind,'baseline-only')
        self.assertEqual(w.retries,0)

    def test_unrecognized_data_is_fail_closed(self):
        p,w=self.setup()
        w.sample()
        p.append(b'\x05')
        with self.assertRaisesRegex(b.BridgeRejected,'prefix mismatch'):
            w.sample()

    def test_checksum_mismatch_is_not_a_valid_retry(self):
        p,w=self.setup()
        w.sample()
        bad=bytearray(b.INIT)
        bad[-1]^=1
        p.append(bad)
        with self.assertRaisesRegex(b.BridgeRejected,'non-initialization'):
            w.sample()

    def test_large_tx_gap_is_ambiguous(self):
        p,w=self.setup()
        w.sample()
        p.append(b.INIT*8)
        with self.assertRaisesRegex(b.BridgeRejected,'ambiguous'):
            w.sample()

    def test_late_writer_out_of_range_tx_index_never_becomes_a_witness(self):
        p,w=self.setup()
        p.append(b.INIT)
        self.assertEqual(w.sample().kind,'baseline-only')
        p.m.update(tx_cons=6,tx_prod=306)
        with self.assertRaisesRegex(b.BridgeRejected,'invalid TX cursors'):
            w.sample()
        self.assertEqual(w.retries,0)
        # A later normalized cursor does not retroactively validate any
        # traffic missed while the guest was outside the bounded ring.
        p.m.update(tx_cons=87,tx_prod=66)
        with self.assertRaises(b.BridgeRejected):
            w.sample()
        self.assertEqual(w.retries,0)

    def test_late_rx_consumer_nonzero_is_still_competing_owner(self):
        p,w=self.setup()
        p.append(b.INIT)
        w.sample()
        p.m.update(rx_cons=9,rx_prod=9)
        p.append(b.INIT)
        with self.assertRaisesRegex(b.BridgeRejected,'prior UART RX activity'):
            w.sample()
        self.assertEqual(w.retries,0)

    def test_prior_reader_rx_forbids_new_attachment_evidence(self):
        p,w=self.setup()
        p.m['rx_prod']=8
        with self.assertRaisesRegex(b.BridgeRejected,'prior UART RX'):
            w.sample()

    def test_new_rx_traffic_after_baseline_is_not_owned(self):
        p,w=self.setup()
        w.sample()
        p.m['rx_cons']=8
        with self.assertRaisesRegex(b.BridgeRejected,'prior UART RX'):
            w.sample()

    def test_unverified_original_code_forbids_observation(self):
        p,w=self.setup()
        p.code[0x05F270]^=1
        with self.assertRaisesRegex(b.BridgeRejected,'fingerprint'):
            w.sample()

    def test_vm_pause_resume_and_shutdown(self):
        p,w=self.setup()
        p.status=1
        self.assertEqual(w.sample().kind,'paused')
        self.assertIsNone(w.previous)
        p.status=0
        self.assertEqual(w.sample().kind,'baseline-only')
        p.status=2
        with self.assertRaisesRegex(b.BridgeRejected,'shut down'):
            w.sample()

    def test_short_pine_global_reply_is_not_treated_as_boot_wait(self):
        p,w=self.setup()
        original_words=p.words

        def broken_words(addresses):
            addresses=tuple(addresses)
            if b.IOP+b.GLOBAL in addresses:
                return (0,)  # A failed PINE snapshot, not missing module.
            return original_words(addresses)

        p.words=broken_words
        with self.assertRaisesRegex(b.BridgeRejected,'short original UART global'):
            w.sample()

    def test_missing_uart_module_can_later_initialize(self):
        p,w=self.setup()
        p.m['state']=0
        self.assertEqual(w.sample().kind,'waiting-for-original-uart')
        self.assertIsNone(w.previous)
        p.m['state']=0x004E2111
        self.assertEqual(w.sample().kind,'baseline-only')

    def test_module_disappearing_after_baseline_invalidates_retry_epoch(self):
        p,w=self.setup()
        self.assertEqual(w.sample().kind,'baseline-only')
        p.m['state']=0
        with self.assertRaisesRegex(b.BridgeRejected,'vanished after baseline'):
            w.sample()
        self.assertEqual(w.retries,0)

    def test_pause_after_baseline_refuses_unfenced_resume(self):
        p,w=self.setup()
        self.assertEqual(w.sample().kind,'baseline-only')
        p.status=1
        with self.assertRaisesRegex(b.BridgeRejected,'paused after baseline'):
            w.sample()
        self.assertEqual(w.retries,0)

    def test_pine_epoch_loss_is_rejected(self):
        p,w=self.setup()
        w.sample()
        p.epoch=15
        with self.assertRaisesRegex(b.BridgeRejected,'pinned PINE epoch'):
            w.sample()

    def test_global_snapshot_change_discards_candidate(self):
        p,w=self.setup()
        p.disturb_cursors_once=True
        self.assertEqual(w.sample().kind,'unstable-snapshot')
        self.assertIsNone(w.previous)
        self.assertEqual(w.sample().kind,'tx-outstanding-at-start')
        p.m['tx_cons']=p.m['tx_prod']
        self.assertEqual(w.sample().kind,'baseline-only')

    def test_ring_content_mutation_rejected_before_cursors_are_advanced(self):
        p,w=self.setup()
        w.sample()
        p.append(b.INIT)
        p.bad_ring_snapshot=True
        self.assertEqual(w.sample().kind,'unstable-tx-ring')
        self.assertEqual(w.retries,0)
        self.assertEqual(w.previous['tx_prod'],0)


if __name__ == '__main__':
    unittest.main()
