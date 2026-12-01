# SPDX-License-Identifier: GPL-3.0-only
"""Offline guest/host IOP ring ABI safety tests (NO emulator writes)."""
import struct
import unittest
from loco.iop_ring import IopRing, RingFault, TX_HEAD, TX_TAIL, RX_HEAD, RX_TAIL, GEN, TOKEN, SIZE

INIT=bytes.fromhex('020710000000310325')
STATUS=bytes.fromhex('020610a1303303b7')


class IopRingTests(unittest.TestCase):
    def setUp(self):
        self.r=IopRing(generation=0x1234,token=0x5678)

    def test_init_and_auth(self):
        s=self.r.snapshot()
        self.assertEqual(len(s),SIZE)
        self.assertEqual(s[:4],b'PIRD')
        self.assertEqual(struct.unpack_from('<II',s,8),(0x1234,0x5678))
        self.assertEqual(self.r._validate().queued_rx,0)

    def test_original_init_and_yacardemu_reply_model(self):
        self.r.simulated_guest_write_tx(INIT)
        self.assertEqual(self.r.simulated_host_take_tx(),INIT)
        self.r.simulated_host_write_rx(b'\x06'+STATUS)
        self.assertEqual(self.r.simulated_guest_read_rx(),bytes((9,))+b'\x06'+STATUS)
        self.assertEqual(self.r.simulated_guest_read_rx(),b'\x00')

    def test_partial_reads_and_no_duplicates(self):
        self.r.simulated_guest_write_tx(INIT*2)
        self.assertEqual(self.r.simulated_host_take_tx(4),INIT[:4])
        self.assertEqual(self.r.simulated_host_take_tx(),INIT[4:]*1+INIT)
        self.assertEqual(self.r.simulated_host_take_tx(),b'')

    def test_wraparound_preserves_order(self):
        self.r.simulated_guest_write_tx(bytes(range(240)))
        self.r.simulated_host_take_tx(240)
        payload=bytes(range(50))
        self.r.simulated_guest_write_tx(payload)
        self.assertEqual(self.r.simulated_host_take_tx(),payload)
        self.r.simulated_host_write_rx(bytes(range(250)))
        self.assertEqual(self.r.simulated_guest_read_rx(250),bytes((250,))+bytes(range(250)))
        self.r.simulated_host_write_rx(bytes(range(33)))
        self.assertEqual(self.r.simulated_guest_read_rx(),bytes((33,))+bytes(range(33)))

    def test_full_queue_rejects_loss(self):
        self.r.simulated_guest_write_tx(b'A'*256)
        with self.assertRaisesRegex(RingFault,'full'):
            self.r.simulated_guest_write_tx(b'B')
        self.assertEqual(self.r.simulated_host_take_tx(),b'A'*256)
        self.assertEqual(self.r.simulated_host_take_tx(),b'')

    def test_rx_exactly_256_returns_255_then_one(self):
        self.r.simulated_host_write_rx(bytes(range(256)))
        first=self.r.simulated_guest_read_rx()
        self.assertEqual(first[0],255)
        self.assertEqual(first[1:],bytes(range(255)))
        self.assertEqual(self.r.simulated_guest_read_rx(),b'\x01\xff')

    def test_stale_generation_cannot_consume_or_publish(self):
        struct.pack_into('<I',self.r.mem,GEN,0x1235)
        for op in [lambda:self.r.simulated_host_take_tx(),lambda:self.r.simulated_host_write_rx(b'Y'),lambda:self.r.simulated_guest_read_rx()]:
            with self.assertRaisesRegex(RingFault,'generation'):
                op()

    def test_token_mismatch_rejected(self):
        struct.pack_into('<I',self.r.mem,TOKEN,0)
        with self.assertRaisesRegex(RingFault,'token'):
            self.r.snapshot()

    def test_malformed_counters_rejected(self):
        struct.pack_into('<I',self.r.mem,TX_HEAD,257)
        with self.assertRaisesRegex(RingFault,'counters'):
            self.r.simulated_host_take_tx()

    def test_corrupt_magic_and_version_rejected(self):
        self.r.mem[0]=0
        with self.assertRaisesRegex(RingFault,'magic'):
            self.r.simulated_guest_write_tx(INIT)
        self.r.mem[0]=ord('P')
        struct.pack_into('<I',self.r.mem,4,999)
        with self.assertRaisesRegex(RingFault,'magic'):
            self.r.simulated_host_write_rx(b'\x06')

    def test_never_allow_256_byte_rpc_return(self):
        with self.assertRaises(ValueError):
            self.r.simulated_guest_read_rx(256)

    def test_rejected_operations_do_not_advance_heads(self):
        self.r.simulated_guest_write_tx(b'a'*254)
        head=struct.unpack_from('<I',self.r.mem,TX_HEAD)[0]
        with self.assertRaises(RingFault):self.r.simulated_guest_write_tx(b'xyz')
        self.assertEqual(struct.unpack_from('<I',self.r.mem,TX_HEAD)[0],head)

    def test_reject_invalid_generation(self):
        with self.assertRaises(ValueError):IopRing(generation=0,token=1)
        with self.assertRaises(ValueError):IopRing(generation=1,token=0)


if __name__=='__main__':unittest.main()
