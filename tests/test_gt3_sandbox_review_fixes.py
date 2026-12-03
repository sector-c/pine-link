"""Regression tests for the sandbox-review fixes (sampling retry, frame order, pause clock)."""
import struct
import unittest

from engines.ee_rpc_relay import RpcBus, PFIS, selector, FUTURE
from research.gt3.mailbox_host import MailboxHost, SLOT, REPLY
from research.gt3.fileless_dynamic_cohort import PausableClock
from tests.test_gt3_mailbox_host import Fake


class TornOnce(Fake):
    """Returns a changed header on the Nth header read, once."""
    def __init__(self, tear_at):
        super().__init__(); self.reads = 0; self.tear_at = tear_at
    def block(self, a, n):
        raw = super().block(a, n)
        if n == 28 and a == SLOT[0]:
            self.reads += 1
            if self.reads == self.tear_at:
                return raw[:4] + struct.pack('<I', 0x7fffffff) + raw[8:]
        return raw


class SamplingRaceTests(unittest.TestCase):
    def _run(self, tear_at):
        a, b = TornOnce(tear_at), Fake()
        host = MailboxHost((a, b))
        a.request(0, 1, 0, b'abcdefgh')
        host.step()                         # torn sample: skipped, not fatal
        self.assertFalse(host.faulted)
        self.assertEqual(host.submitted, 0)
        self.assertEqual(host.sample_retries, 1)
        host.step()                         # clean resample: submitted
        self.assertEqual(host.submitted, 1)
        self.assertEqual(host.traffic_snapshot()['peers'][0]['sample_retries'], 1)

    def test_torn_header_after_payload_read_is_retried(self):
        self._run(tear_at=2)

    def test_changed_during_preflight_is_retried(self):
        self._run(tear_at=3)

    def test_poison_still_fatal(self):
        a, b = Fake(), Fake(); host = MailboxHost((a, b))
        a.put(SLOT[0], struct.pack('<I', 4))
        self.assertRaises(RuntimeError, host.step)
        self.assertTrue(host.faulted)


class FutureFrameOrderTests(unittest.TestCase):
    def test_future_frame_keeps_queue_order(self):
        t = [0.0]
        bus = RpcBus((b'PINE0001', b'PINE0002'), clock=lambda: t[0])
        # Peer 1 queues frames 5 and 6 for peer 0 (mode 3 = steady state).
        bus.peers[1].members.add(0); bus.peers[0].members.add(1)
        bus.peers[0].queues[1].extend([(5, b'A' * 124), (6, b'B' * 124)])
        # Peer 0 asks for seq 5 (wants n == 4): first frame is a future one.
        bus.submit(0, 2, PFIS, selector(2, 5), b'x' * 124)
        c = bus.completions(0)
        self.assertEqual(len(c), 1)
        self.assertEqual(struct.unpack_from('<I', c[0].payload)[0], FUTURE)
        self.assertEqual([n for n, _ in bus.peers[0].queues[1]], [5, 6])


class PausableClockTests(unittest.TestCase):
    def test_clock_stops_while_paused(self):
        t = [100.0]; c = PausableClock(lambda: t[0])
        self.assertEqual(c(), 100.0)
        c.set_paused(True); t[0] = 130.0
        self.assertEqual(c(), 100.0)
        c.set_paused(False); t[0] = 131.0
        self.assertEqual(c(), 101.0)

    def test_pfis_deadline_does_not_expire_during_pause(self):
        t = [0.0]; c = PausableClock(lambda: t[0])
        bus = RpcBus((b'PINE0001', b'PINE0002'), timeout=3.0, clock=c)
        bus.peers[0].members.add(1)
        bus.submit(0, 2, PFIS, selector(2, 5), b'x' * 124)
        c.set_paused(True); t[0] = 30.0; bus.tick()
        self.assertEqual(bus.completions(0), ())
        c.set_paused(False); t[0] = 34.0; bus.tick()
        self.assertEqual(len(bus.completions(0)), 1)   # expires only after 3 s of unpaused time


if __name__ == '__main__':
    unittest.main()
