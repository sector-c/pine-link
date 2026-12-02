import unittest
from research.gt3.steer_race import drive

class FakeClock:
    def __init__(self): self.t = 0
    def now(self): return self.t
    def sleep(self, sec): self.t += sec

class FakePad:
    def __init__(self): self.pressed = set(); self.events = []
    def set(self, key, pressed):
        if pressed: self.pressed.add(key)
        else: self.pressed.discard(key)
        self.events.append((key, pressed))

class DrivingTests(unittest.TestCase):
    def test_both_throttle_and_steer(self):
        c = FakeClock(); pads = [FakePad(), FakePad()]
        result = drive(pads, .4, period=.2, pulse=.09, clock=c.now, sleep=c.sleep)
        self.assertEqual(result[0]['type'], 'bounded_drive_completed')
        for pad in pads:
            self.assertIn(('K', True), pad.events)
            self.assertIn(('A', True), pad.events)
            self.assertIn(('A', False), pad.events)
            self.assertEqual(pad.pressed, set())

    def test_right_steering(self):
        c = FakeClock(); pads = [FakePad(), FakePad()]
        drive(pads, .2, direction='right', period=.1, pulse=.05, clock=c.now, sleep=c.sleep)
        for pad in pads: self.assertIn(('D', True), pad.events)

    def test_reject_invalid_duration(self):
        with self.assertRaises(ValueError): drive([FakePad(), FakePad()], 121)

    def test_reject_single_pad(self):
        with self.assertRaises(ValueError): drive([FakePad()], 1)

    def test_releases_on_failure(self):
        c = FakeClock(); pads = [FakePad(), FakePad()]
        def fail(_): raise RuntimeError('interrupt')
        with self.assertRaises(RuntimeError):
            drive(pads, 1, clock=c.now, sleep=fail)
        for pad in pads: self.assertEqual(pad.pressed, set())

if __name__ == '__main__': unittest.main()
