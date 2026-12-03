"""TC2/TC3 ring relay: one periodic verify per session, not one per direction."""
import threading
import unittest

from engines.ee_ring_relay import SharedVerifier


class Clock:
    def __init__(self): self.now = 0.0
    def __call__(self): return self.now


class SharedVerifierTests(unittest.TestCase):
    def test_once_per_interval_across_directions(self):
        clock = Clock(); calls = []
        v = SharedVerifier(lambda: calls.append(clock.now), 1.0, clock=clock)
        for _ in range(4):  # both directions, twice each
            v.maybe_verify()
        self.assertEqual(len(calls), 1)
        clock.now = 0.9; v.maybe_verify(); v.maybe_verify()
        self.assertEqual(len(calls), 1)
        clock.now = 1.1; v.maybe_verify(); v.maybe_verify()
        self.assertEqual(len(calls), 2)

    def test_failure_propagates_and_is_retried(self):
        clock = Clock(); n = [0]
        def verify():
            n[0] += 1
            raise RuntimeError('Game/revision changed')
        v = SharedVerifier(verify, 1.0, clock=clock)
        with self.assertRaisesRegex(RuntimeError, 'revision'):
            v.maybe_verify()
        with self.assertRaisesRegex(RuntimeError, 'revision'):
            v.maybe_verify()
        self.assertEqual(n[0], 2)

    def test_other_direction_does_not_wait_while_verifying(self):
        clock = Clock(); entered = threading.Event(); release = threading.Event()
        def verify():
            entered.set(); release.wait(2)
        v = SharedVerifier(verify, 1.0, clock=clock)
        t = threading.Thread(target=v.maybe_verify); t.start()
        self.assertTrue(entered.wait(2))
        v.maybe_verify()  # returns at once instead of blocking
        release.set(); t.join(2)
        self.assertEqual(v.count, 1)


if __name__ == '__main__':
    unittest.main()
