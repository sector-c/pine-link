"""HostFS IOP mock is explicitly a simulator, not a compatible GT3 IRX."""
import os
import tempfile
import unittest
from pathlib import Path
from adapters.gt3.hostfs_bridge import (
    BridgeRejected, Frame, HostBridge, Mailbox, SimulatedIop, TX_NAME, RX_NAME,
    FILE_BYTES, SLOT_BYTES, K_READY, K_HELLO_ACK, K_PONG,
    ZERO_ID, ensure_mailboxes,
)


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.t = [100.0]
        self.clock = lambda: self.t[0]

    def test_records_and_crc_guard_torn_writes(self):
        frame = Frame(K_READY, 1, 0, b'a'*16, ZERO_ID)
        self.assertEqual(len(frame.encode()), SLOT_BYTES)
        self.assertEqual(Frame.decode(frame.encode()), frame)
        for offset in (0, 11, 47, 63, SLOT_BYTES-1):
            broken = bytearray(frame.encode())
            broken[offset] ^= 1
            self.assertIsNone(Frame.decode(bytes(broken)))
        with self.assertRaises(BridgeRejected):
            Frame(K_READY, 0, 0, b'a'*16, ZERO_ID)

    def test_host_first_then_guest_boot(self):
        host = HostBridge(self.root, clock=self.clock)
        self.assertEqual(host.poll(), 'awaiting-adapter')
        guest = SimulatedIop(self.root)
        guest.boot()
        self.assertEqual(host.poll(), 'awaiting-ack')
        self.assertTrue(guest.poll())
        self.assertEqual(host.poll(), 'connected')
        self.assertTrue(guest.poll())
        self.assertEqual(host.poll(), 'connected')
        host.send(b'PFIS-frame-1')
        guest.poll()
        self.assertEqual(host.poll(), 'connected')
        guest.data(b'PFIM-control-2')
        host.poll()
        self.assertEqual(host.receive(), (b'PFIM-control-2',))

    def test_guest_boots_before_pinelink_and_connects_later(self):
        guest = SimulatedIop(self.root)
        guest.boot()
        host = HostBridge(self.root, clock=self.clock)
        self.assertEqual(host.poll(), 'awaiting-ack')
        self.assertTrue(guest.poll())
        self.assertEqual(host.poll(), 'connected')
        self.assertEqual(host.guest_id, guest.guest_id)

    def test_idle_ping_refreshes_original_hostfs_liveness(self):
        guest = SimulatedIop(self.root)
        guest.boot()
        host = HostBridge(self.root, clock=self.clock, timeout=3.0)
        self.assertEqual(host.poll(), 'awaiting-ack')
        guest.poll()
        self.assertEqual(host.poll(), 'connected')
        guest.poll(); host.poll()
        for _ in range(20):
            self.t[0] += 0.9
            host.ping()
            self.assertTrue(guest.poll())
            self.assertEqual(host.poll(), 'connected')
        self.assertGreater(self.t[0], 115)

    def test_idle_ping_refuses_unconnected_generation(self):
        host = HostBridge(self.root, clock=self.clock)
        with self.assertRaises(BridgeRejected):
            host.ping()

    def test_host_restart_does_not_require_guest_restart(self):
        guest = SimulatedIop(self.root)
        guest.boot()
        host = HostBridge(self.root, clock=self.clock)
        host.poll(); guest.poll(); host.poll(); guest.poll(); host.poll()
        old_host_id, guest_id = host.host_id, guest.guest_id
        # Deliberately do not send guest CLOSE, resembling a host crash.
        restarted = HostBridge(self.root, clock=self.clock)
        self.assertNotEqual(restarted.host_id, old_host_id)
        self.assertEqual(restarted.poll(), 'awaiting-ack')
        guest.poll()
        self.assertEqual(restarted.poll(), 'connected')
        self.assertEqual(restarted.guest_id, guest_id)

    def test_guest_reset_discards_old_host_session(self):
        guest = SimulatedIop(self.root)
        guest.boot()
        host = HostBridge(self.root, clock=self.clock)
        host.poll(); guest.poll(); host.poll()
        original_id = guest.guest_id
        restarted_guest = SimulatedIop(self.root)
        restarted_guest.boot()
        self.assertNotEqual(restarted_guest.guest_id, original_id)
        self.assertEqual(host.poll(), 'awaiting-ack')
        with self.assertRaises(BridgeRejected):
            host.send(b'old-session')
        restarted_guest.poll()
        self.assertEqual(host.poll(), 'connected')
        self.assertEqual(host.guest_id, restarted_guest.guest_id)

    def test_stale_guest_record_cannot_prove_live_adapter(self):
        guest = SimulatedIop(self.root)
        guest.boot()
        host = HostBridge(self.root, clock=self.clock)
        self.assertEqual(host.poll(), 'awaiting-ack')
        # Guest is gone. Nothing can echo new host nonce, so no connection.
        for _ in range(3):
            self.assertNotEqual(host.poll(), 'connected')
        with self.assertRaises(BridgeRejected):
            host.send(b'not-connected')

    def test_invalid_hello_ack_from_old_host_or_generation_fails(self):
        guest = SimulatedIop(self.root)
        guest.boot()
        host = HostBridge(self.root, clock=self.clock)
        host.poll()
        # Simulate a guest that mistakenly echoes the previous host ID.
        guest._send(K_HELLO_ACK, host._challenge, ack=host._hello_seq)
        self.assertNotEqual(host.poll(), 'connected')
        guest.poll()
        self.assertEqual(host.poll(), 'connected')

    def test_timeout_blocks_frames_without_killing_guest(self):
        guest = SimulatedIop(self.root)
        guest.boot()
        host = HostBridge(self.root, clock=self.clock, timeout=2)
        host.poll(); guest.poll(); host.poll()
        self.t[0] += 2.01
        self.assertEqual(host.poll(), 'stale-reconnect-required')
        with self.assertRaises(BridgeRejected):
            host.send(b'late')
        guest.boot()  # software can request a new handshake after link loss
        self.assertEqual(host.poll(), 'awaiting-ack')
        guest.poll()
        self.assertEqual(host.poll(), 'connected')

    def test_corrupt_newest_slot_falls_back_to_verified_previous(self):
        mb = Mailbox(self.root)
        first = Frame(K_READY, 1, 0, b'a'*16, ZERO_ID)
        mb.write(TX_NAME, first)
        mb.write(TX_NAME, Frame(K_READY, 2, 0, b'b'*16, ZERO_ID))
        self.assertEqual(mb.read(TX_NAME).guest_id, b'b'*16)
        with (self.root/TX_NAME).open('r+b') as f:
            f.seek(0)
            f.write(b'corruption')
        self.assertEqual(mb.read(TX_NAME), first)

    def test_mailbox_sizes_preserved_across_host_restart(self):
        ensure_mailboxes(self.root)
        mb = Mailbox(self.root)
        mb.write(TX_NAME, Frame(K_READY, 1, 0, b'a'*16, ZERO_ID))
        ensure_mailboxes(self.root)
        self.assertEqual((self.root/TX_NAME).stat().st_size, FILE_BYTES)
        self.assertEqual(mb.read(TX_NAME).seq, 1)
        (self.root/RX_NAME).write_bytes(b'short')
        with self.assertRaises(BridgeRejected):
            ensure_mailboxes(self.root)

    def test_two_guests_isolated_even_same_process_host(self):
        roots = [self.root/'one', self.root/'two']
        for p in roots: p.mkdir()
        guests = [SimulatedIop(p) for p in roots]
        hosts = [HostBridge(p,clock=self.clock) for p in roots]
        for g in guests: g.boot()
        for h in hosts: h.poll()
        for g in guests: g.poll()
        for h in hosts: self.assertEqual(h.poll(), 'connected')
        guests[0].data(b'only-one')
        hosts[0].poll()
        self.assertEqual(hosts[0].receive(), (b'only-one',))
        self.assertEqual(hosts[1].receive(), ())


if __name__ == '__main__':
    unittest.main()
