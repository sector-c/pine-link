"""Host callback cancellation: synthetic samples and real hub lease path."""
import unittest
from dataclasses import replace

from hub.gt3_native_lifecycle import NativeLifecycleDriver
from research.gt3.callback_retirement import CallbackLedger
from research.gt3.native_session_lifecycle import Continuity
from research.gt3.pfwe_ack_evidence import AckRejected
from research.gt3.observe_stock import EXPECTED_IDENTITY
from tests.test_gt3_native_session_lifecycle import sample, EXPECTED
import tests.test_hub_gt3_native_lifecycle as fixture


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.generation = EXPECTED['generation']
        self.ledger = CallbackLedger(self.generation)
        self.row = Continuity('active', 8, 0, self.generation, heartbeat_advanced=True)
        self.ledger.observe(sample(), self.row, 1)

    def test_invalidate_is_idempotent_and_revokes_pending(self):
        ticket = self.ledger.expect(self.ledger.scope, 1, 1)
        self.ledger.invalidate()
        self.ledger.invalidate()
        self.assertEqual(self.ledger.abandoned, 1)
        self.assertIsNone(self.ledger.pending)
        self.assertIsNone(self.ledger.receipt)
        self.assertIsNone(self.ledger.scope)
        with self.assertRaises(AckRejected):
            self.ledger.expect(ticket.scope, 1, 2)

    def test_generation_written_before_id_is_not_completion(self):
        ticket = self.ledger.expect(self.ledger.scope, 1, 1)
        self.ledger.observe(sample(returned_generation=self.generation, event_state=1),
                            self.row, 2)
        self.assertIs(self.ledger.pending, ticket)
        self.assertIsNone(self.ledger.receipt)
        self.ledger.observe(sample(returned_generation=self.generation, returned_id=1),
                            self.row, 3)
        self.assertIs(self.ledger.receipt, ticket)

    def test_invalid_clock_retires_pending(self):
        for now in (float('nan'), float('inf'), .5, True):
            with self.subTest(now=now):
                ledger = CallbackLedger(self.generation)
                ledger.observe(sample(), self.row, 1)
                ledger.expect(ledger.scope, 1, 1)
                with self.assertRaises(AckRejected):
                    ledger.check(now)
                self.assertEqual(ledger.abandoned, 1)
                self.assertIsNone(ledger.pending)


class HubGenerationTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture.NativeLifecycleHubTests('test_same_process_reset_discards_old_observation_and_lease')
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)

    def test_protocol_reset_does_not_forget_generation(self):
        f = self.f
        sid = f.tracking_start(); f.track_one()
        f.hub.request_protocol_reset(); f.tick(); f.assert_retired(sid)
        # Arbitration intentionally holds the old game until it leaves.
        f.client.metadata = f.other.metadata = None
        f.tick(.1)
        f.client.metadata = f.other.metadata = (EXPECTED_IDENTITY, 0)
        f.tick(.1)
        f.token = f.hub.snapshot()[0].token
        f.driver = NativeLifecycleDriver(f.new_driver().guard, f.read, track_callbacks=True)
        with self.assertRaisesRegex(ValueError, 'generation already used'):
            f.start()
        self.assertIsNone(f.client.pinned)
        # Read-only observation remains possible without callback authority.
        f.driver = f.new_driver(); f.start(); f.tick(.1)
        self.assertIsNotNone(f.driver.latest)
        self.assertIsNone(f.driver.callback_scope)

    def test_replacement_generation_accepts_own_ack(self):
        f = self.f
        sid = f.tracking_start(); old = f.track_one()
        f.hub.stop_session(sid); f.tick(.1)
        f.token = f.hub.snapshot()[0].token
        f.evidence = replace(f.evidence, generation=old.generation+1, heartbeat=7)
        f.driver = f.new_driver(generation=old.generation+1)
        f.tracking_start(); new = f.track_one()
        f.evidence = replace(f.evidence, returned_id=new.sequence,
                             returned_generation=new.generation, heartbeat=9)
        f.tick(.1)
        self.assertIs(f.driver.callback_receipt, new)
        self.assertIsNone(f.driver.pending_callback)
        self.assertFalse(f.driver.latest.write_authorized)


class MailboxRetirementTests(unittest.TestCase):
    def setUp(self):
        from research.gt3.mailbox_host import MailboxHost
        from tests.test_gt3_mailbox_host import Fake
        self.a, self.b = Fake(), Fake()
        self.host = MailboxHost((self.a, self.b))
        # First STATUS is already guest-owned; MESSAGE is still queued.
        self.a.request(0, 1, 0, b'abcdefgh')
        self.host.step()
        self.assertTrue(self.host.events[1])
        # Set up a pending PFIS plus a host-only bus callback/completion.
        from engines.ee_rpc_relay import PFIM, PFIS, selector
        self.host.bus.submit(0, 10, PFIM, 0xc8000000, b'')
        self.host.bus.submit(0, 11, PFIS, selector(1, 1), b'A'*124)
        self.assertIsNotNone(self.host.bus.peers[0].pending)
        self.writes = (list(self.a.writes), list(self.b.writes))
        self.mem = (bytes(self.a.mem), bytes(self.b.mem))

    def assert_purged(self):
        self.assertTrue(self.host.faulted and self.host.bus.closed)
        self.assertFalse(self.host.active or self.host.last or any(self.host.events))
        for peer in self.host.bus.peers:
            self.assertIsNone(peer.pending)
            self.assertFalse(peer.callbacks or peer.completions or peer.outstanding)
            self.assertFalse(any(peer.queues.values()))
        self.assertEqual((self.a.writes, self.b.writes), self.writes)
        self.assertEqual((bytes(self.a.mem), bytes(self.b.mem)), self.mem)

    def test_explicit_retirement_discards_host_work_only(self):
        self.host.retire()
        self.assert_purged()
        count = self.host.stale_callbacks_discarded
        self.host.retire()
        self.assertEqual(self.host.stale_callbacks_discarded, count)
        with self.assertRaisesRegex(RuntimeError, 'session faulted'):
            self.host.step()
        self.assert_purged()

    def test_closed_bus_cannot_publish_queued_callback(self):
        self.host.bus.close()
        with self.assertRaisesRegex(RuntimeError, 'session faulted'):
            self.host.step()
        self.assert_purged()

    def test_guest_generation_loss_clears_host_queue(self):
        import struct
        self.host._token_by_peer_id[id(self.b)] = 0x12345678
        self.b.put(self.b.layout.proof+0x18, struct.pack('<I', 0x87654321))
        self.mem = (bytes(self.a.mem), bytes(self.b.mem))
        with self.assertRaisesRegex(RuntimeError, 'generation mismatch'):
            self.host.step()
        self.assert_purged()
