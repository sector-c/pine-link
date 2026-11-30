"""Independent, read-only research lease: no guest or emulator writes."""
import unittest

from research.gt3.direct_resident_lease import DirectResidentLease, ResidentLost
from research.gt3.hook_transaction import IDENTITY
from research.gt3.mailbox_host import MAGIC
from research.gt3.native_boundary import _CONTEXT, _FIELDS

MAILBOX = 0x1802000
HANDLER = 0x1800100
GEN = 0xabcd0123


class FakePinned:
    def __init__(self):
        self.info_result = (IDENTITY, 0)
        self.mem = {
            _CONTEXT + _FIELDS['magic0']: 0xac1dcafe,
            _CONTEXT + _FIELDS['magic1']: 0xdeadbeaf,
            _CONTEXT + _FIELDS['server_handler']: HANDLER,
            MAILBOX + 0xb00: MAGIC,
            MAILBOX + 0xb04: 1,
            MAILBOX + 0xb08: 2,
            MAILBOX + 0xb14: 21,
            MAILBOX + 0xb18: GEN,
            MAILBOX + 0xb1c: 1,
            MAILBOX + 0xb20: 0,
            MAILBOX + 0xb24: 0,
            MAILBOX + 0xb28: 0,
            MAILBOX + 0xa00: 0,
        }
        self.verify_calls = self.read_calls = 0
        self.on_read = lambda _: None

    def verify(self):
        self.verify_calls += 1

    def info(self):
        return self.info_result

    def words(self, addresses):
        self.read_calls += 1
        self.on_read(self.read_calls)
        return tuple(self.mem[a] for a in addresses)


class ResidentLeaseTests(unittest.TestCase):
    def setUp(self):
        self.peer = FakePinned()
        self.lease = DirectResidentLease(self.peer, generation=GEN,
                                         handler=HANDLER, mailbox=MAILBOX)

    def test_heartbeat_qualification_never_authorizes_writes(self):
        first = self.lease.observe()
        self.assertEqual(first.state, 'waiting-heartbeat')
        self.assertFalse(first.write_authorized)
        self.peer.mem[MAILBOX + 0xb08] += 4
        second = self.lease.observe()
        self.assertEqual((second.state, second.thread), ('observed-active', 21))
        self.assertFalse(second.reset_epoch_proven)
        self.assertFalse(second.write_authorized)
        self.assertGreaterEqual(self.peer.verify_calls, 4)
        self.assertFalse(hasattr(self.peer, 'write_words'))

    def test_stalled_worker_loses_current_readiness(self):
        self.lease.observe()
        self.peer.mem[MAILBOX + 0xb08] += 1
        self.assertEqual(self.lease.observe().state, 'observed-active')
        self.assertEqual(self.lease.observe().state, 'waiting-heartbeat')
        self.assertFalse(self.lease.ready)

    def test_generation_loss_on_reset_is_sticky(self):
        self.lease.observe()
        self.peer.mem[MAILBOX + 0xb18] = 0
        with self.assertRaisesRegex(ResidentLost, 'generation'):
            self.lease.observe()
        self.peer.mem[MAILBOX + 0xb18] = GEN
        with self.assertRaisesRegex(ResidentLost, 'faulted'):
            self.lease.observe()

    def test_handler_replaced(self):
        self.lease.observe()
        self.peer.mem[_CONTEXT + _FIELDS['server_handler']] = 0x26e5c0
        with self.assertRaises(ResidentLost):
            self.lease.observe()

    def test_ready_lost(self):
        self.peer.mem[MAILBOX + 0xb04] = 0
        with self.assertRaises(ResidentLost):
            self.lease.observe()

    def test_worker_replacement(self):
        self.lease.observe()
        self.peer.mem[MAILBOX + 0xb14] = 22
        with self.assertRaisesRegex(ResidentLost, 'replaced'):
            self.lease.observe()

    def test_worker_heartbeat_regression(self):
        self.lease.observe()
        self.peer.mem[MAILBOX + 0xb08] = 1
        with self.assertRaisesRegex(ResidentLost, 'regressed'):
            self.lease.observe()

    def test_ack_regression(self):
        self.peer.mem[MAILBOX + 0xb20] = 2
        self.peer.mem[MAILBOX + 0xb24] = GEN
        self.lease.observe()
        self.peer.mem[MAILBOX + 0xb20] = 1
        with self.assertRaisesRegex(ResidentLost, 'regressed'):
            self.lease.observe()

    def test_fault_and_busy_mailbox_not_authorization(self):
        self.peer.mem[MAILBOX + 0xa00] = 1
        self.assertFalse(self.lease.observe().write_authorized)
        self.peer.mem[MAILBOX + 0xb28] = 4
        with self.assertRaises(ResidentLost):
            self.lease.observe()

    def test_vm_status_changed(self):
        self.lease.observe()
        self.peer.info_result = (IDENTITY, 1)
        with self.assertRaisesRegex(ResidentLost, 'running'):
            self.lease.observe()

    def test_rejected_when_transport_changed(self):
        def lost():
            raise RuntimeError('socket epoch changed')
        self.peer.verify = lost
        with self.assertRaisesRegex(ResidentLost, 'transport'):
            self.lease.observe()

    def test_concurrent_ownership_change(self):
        self.peer.on_read = lambda count: self.peer.mem.__setitem__(
            MAILBOX + 0xb14, 22) if count == 2 else None
        with self.assertRaisesRegex(ResidentLost, 'ownership'):
            self.lease.observe()

    def test_heartbeat_changes_during_read_are_valid(self):
        self.peer.on_read = lambda count: self.peer.mem.__setitem__(
            MAILBOX + 0xb08, 4) if count == 2 else None
        self.assertEqual(self.lease.observe().heartbeat, 4)

    def test_invalid_generation_and_mailbox(self):
        for generation in (0, -1, True, 2**32):
            with self.assertRaises(ValueError):
                DirectResidentLease(self.peer, generation=generation,
                                    handler=HANDLER, mailbox=MAILBOX)
        with self.assertRaises(ValueError):
            DirectResidentLease(self.peer, generation=GEN,
                                handler=HANDLER, mailbox=MAILBOX + 1)


if __name__ == '__main__':
    unittest.main()
