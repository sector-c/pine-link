import unittest
import json
import tempfile
from pathlib import Path
from research.gt3.steer_race import drive, read_speed_feedback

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


class EdgePad:
    """Fake XTest pad with edge-triggered events just like X11Pad.set."""
    def __init__(self, clock):
        self.clock = clock
        self.pressed = set()
        self.events = []

    def set(self, key, pressed):
        if (key in self.pressed) == bool(pressed):
            return
        if pressed:
            self.pressed.add(key)
        else:
            self.pressed.discard(key)
        self.events.append((self.clock.now(), key, pressed))


class ControllerRegressions(unittest.TestCase):
    def test_steering_never_latches_between_periods(self):
        c = FakeClock()
        pads = [EdgePad(c), EdgePad(c)]
        drive(pads, 2.6, period=1.2, pulse=.15, clock=c.now, sleep=c.sleep)
        for pad in pads:
            on = [t for t,k,down in pad.events if k == 'A' and down]
            off = [t for t,k,down in pad.events if k == 'A' and not down]
            self.assertEqual(len(on), 3)
            self.assertEqual(len(off), 3)
            self.assertAlmostEqual(on[1], 1.2, delta=.03)
            self.assertAlmostEqual(off[1], 1.35, delta=.03)
            self.assertEqual(pad.pressed, set())

    def test_throttle_has_actual_coast_phases(self):
        c = FakeClock()
        pads = [EdgePad(c), EdgePad(c)]
        result = drive(pads, 1.5, throttle_period=.5, throttle_duty=.4,
                       clock=c.now, sleep=c.sleep)
        self.assertEqual(result[0]['throttle_duty'], .4)
        for pad in pads:
            on = [t for t,k,down in pad.events if k == 'K' and down]
            off = [t for t,k,down in pad.events if k == 'K' and not down]
            self.assertGreaterEqual(len(on), 3)
            self.assertGreaterEqual(len(off), 3)
            self.assertAlmostEqual(off[0], .2, delta=.03)
            self.assertAlmostEqual(on[1], .5, delta=.03)
            self.assertEqual(pad.pressed, set())

    def test_independent_steering_directions(self):
        c = FakeClock()
        pads = [EdgePad(c), EdgePad(c)]
        drive(pads, .2, directions=['right','straight'], period=.1,
              pulse=.05, clock=c.now, sleep=c.sleep)
        self.assertTrue(any(key=='D' and down for _,key,down in pads[0].events))
        self.assertFalse(any(key in ('A','D') and down
                             for _,key,down in pads[1].events))

    def test_speed_cutoffs_are_independent(self):
        c = FakeClock()
        pads = [EdgePad(c), EdgePad(c)]
        def speed():
            if c.t < .4: return (70., 30.)
            if c.t < .6: return (58., 75.)
            return (40., 35.)
        result = drive(pads, .8, period=.2, pulse=.04,
                       clock=c.now, sleep=c.sleep, max_speed_mph=65,
                       speed_feedback=speed, throttle_period=.1,
                       throttle_duty=.8)
        self.assertEqual(result[0]['speed_cap_entries'], [1,1])
        self.assertTrue(any(t >= .4 and key=='K' and down
                            for t,key,down in pads[0].events))
        self.assertTrue(any(t < .4 and key=='K' and down
                            for t,key,down in pads[1].events))
        for pad in pads: self.assertEqual(pad.pressed, set())

    def test_speed_cap_requires_fresh_external_speed_observer(self):
        with self.assertRaisesRegex(ValueError, 'requires'):
            drive([FakePad(),FakePad()], 1, max_speed_mph=65)

    def test_invalid_telemetry_releases_both_guests(self):
        c = FakeClock()
        pads = [EdgePad(c), EdgePad(c)]
        counter = {'n':0}
        def bad_after_two_samples():
            counter['n'] += 1
            return (45.,35.) if counter['n'] < 3 else (45.,None)
        with self.assertRaisesRegex(ValueError,'invalid two-guest'):
            drive(pads, 1, clock=c.now, sleep=c.sleep,
                  max_speed_mph=65, speed_feedback=bad_after_two_samples)
        for pad in pads: self.assertEqual(pad.pressed,set())

    def test_json_feedback_staleness_and_invalid_values(self):
        with tempfile.TemporaryDirectory() as td:
            filename = Path(td)/'speeds.json'
            filename.write_text(json.dumps({'timestamp':1000.,
                                            'speed_mph':[42,64]}))
            self.assertEqual(read_speed_feedback(filename,now=lambda:1000.6),
                             (42.,64.))
            with self.assertRaisesRegex(ValueError,'stale'):
                read_speed_feedback(filename,now=lambda:1003.)
            filename.write_text(json.dumps({'timestamp':1000.,
                                            'speed_mph':[50,True]}))
            with self.assertRaisesRegex(ValueError,'two finite'):
                read_speed_feedback(filename,now=lambda:1000.1)


if __name__ == '__main__': unittest.main()
