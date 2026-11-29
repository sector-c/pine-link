"""Offline paced PFIS research; synthetic payloads, never live gameplay proof."""
import struct
import unittest
from engines.ee_rpc_relay import RpcBus, PFIM, PFIS, FRAME, DEPTH, FAILURE, selector

def payload(peer, seq):
    return struct.pack('<II', 100 + peer, seq).ljust(FRAME, b'\x00')

def initialized(clock):
    bus = RpcBus((b'PINE0001', b'PINE0002'), clock=clock)
    for i in range(2):
        bus.callbacks(i)
        for n in range(2):
            bus.submit(i, n, PFIM, 0xc0000000 | n << 27)
        bus.completions(i)
    return bus

def paced_trial(speeds, frames=600, phase_ms=0):
    """Single outstanding native-shaped request per synthetic peer.
    Requested rates are not measured emulator FPS; virtual time is wall time.
    """
    now = [0]
    bus = initialized(lambda: now[0] / 1000)
    periods = [1000 / (60 * s) for s in speeds]
    due = [0., float(phase_ms)]
    seq = [1, 1]
    pending = [False, False]
    done = [0, 0]
    max_queue = 0
    max_wait_ms = [0, 0]
    submitted_at = [0, 0]
    for ms in range(60000):
        now[0] = ms
        for i in range(2):
            if seq[i] <= frames and not pending[i] and ms >= due[i]:
                n = seq[i]
                bus.submit(i, n + 2, PFIS, selector(0 if n == 1 else 1, n), payload(i,n))
                pending[i] = True
                submitted_at[i] = ms
                due[i] = ms + periods[i]
        bus.tick()
        for i in range(2):
            for c in bus.completions(i):
                n = seq[i]
                if not pending[i] or c.request_id != n + 2 or not c.submitted or c.cancelled:
                    raise AssertionError(('unexpected completion', i, n, c.request_id, bus.timeouts))
                if n > 1:
                    expected = payload(i,n-1) + payload(1-i,n-1)
                    if c.payload[:2*FRAME] != expected:
                        raise AssertionError(('frame mismatch', i, n))
                pending[i] = False
                max_wait_ms[i] = max(max_wait_ms[i], ms-submitted_at[i])
                done[i] += 1
                seq[i] += 1
        max_queue = max(max_queue, *(len(q) for p in bus.peers for q in p.queues.values()))
        if done == [frames, frames]:
            return dict(speeds=speeds, completed=done, elapsed_ms=ms, max_queue=max_queue,
                        max_wait_ms=max_wait_ms, timeouts=bus.timeouts, generation=bus.generation)
    raise AssertionError(('virtual trial deadline exceeded', done))

class SpeedBenchTests(unittest.TestCase):
    def test_matched_and_asymmetric(self):
        for rates in ((1,1),(1.5,1.5),(2,2),(3,3),(1,2),(2,1)):
            with self.subTest(rates=rates):
                result = paced_trial(rates, phase_ms=7)
                print('OFFLINE PACING', result, flush=True)
                self.assertEqual(result['completed'], [600,600])
                self.assertEqual(result['timeouts'], [0,0])
                self.assertEqual(result['generation'], 0)
                self.assertLessEqual(result['max_queue'], DEPTH)

    def test_missing_peer_wall_clock_timeout(self):
        now = [0.]
        bus = initialized(lambda: now[0])
        bus.submit(0, 3, PFIS, selector(1,2), payload(0,2))
        now[0] = 2.99
        bus.tick()
        self.assertEqual(bus.completions(0), ())
        now[0] = 3.01
        bus.tick()
        c, = bus.completions(0)
        self.assertFalse(c.submitted)
        self.assertEqual(struct.unpack_from('<I', c.payload)[0], FAILURE)
        self.assertEqual(bus.timeouts, [1,0])

    def test_reset_pending_frame(self):
        bus = initialized(lambda: 0.)
        bus.submit(0, 3, PFIS, selector(1,2), payload(0,2))
        bus.submit(1, 3, PFIM, 0x40000000)
        c, = bus.completions(0)
        self.assertTrue(c.cancelled)
        self.assertFalse(c.submitted)
        self.assertEqual(bus.generation, 1)
        self.assertTrue(all(not q for p in bus.peers for q in p.queues.values()))

if __name__ == '__main__':
    unittest.main()
