"""Research-only bounded GT3 two-VM keyboard driving helper.

Use only after both guests are visibly at their race HUDs. PCSX2 Pad1's
recorded keyboard mapping: K=Cross/throttle, A=analog left, D=analog right.
The default controller is open-loop: duty cycle is NOT a speed limit.
An optional fresh, externally observed speed feed can enforce throttle cuts.
Inputs are released on normal exit and on Python exceptions.
"""
import argparse
import ctypes
import json
import math
import time
from contextlib import ExitStack
from pathlib import Path


class X11Pad:
    def __init__(self, display):
        self.display = display
        self._x = ctypes.CDLL('libX11.so.6')
        self._t = ctypes.CDLL('libXtst.so.6')
        self._x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        self._x.XOpenDisplay.restype = ctypes.c_void_p
        self._x.XCloseDisplay.argtypes = [ctypes.c_void_p]
        self._x.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        self._x.XKeysymToKeycode.restype = ctypes.c_uint
        self._x.XStringToKeysym.argtypes = [ctypes.c_char_p]
        self._x.XStringToKeysym.restype = ctypes.c_ulong
        self._x.XFlush.argtypes = [ctypes.c_void_p]
        self._t.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
        self._t.XTestFakeKeyEvent.restype = ctypes.c_int
        self._d = self._x.XOpenDisplay(display.encode())
        if not self._d:
            raise RuntimeError('display not available: ' + display)
        self.held = set()
        self._codes = {}

    def _keycode(self, name):
        if name not in self._codes:
            sym = self._x.XStringToKeysym(name.encode('ascii'))
            code = self._x.XKeysymToKeycode(self._d, sym)
            if not sym or not code:
                raise RuntimeError('unknown X11 keysym: ' + name)
            self._codes[name] = code
        return self._codes[name]

    def set(self, key, pressed):
        if bool(pressed) == (key in self.held):
            return
        rc = self._t.XTestFakeKeyEvent(self._d, self._keycode(key), int(bool(pressed)), 0)
        if rc != 1:
            raise RuntimeError('XTest refused key: ' + key)
        self._x.XFlush(self._d)
        if pressed:
            self.held.add(key)
        else:
            self.held.remove(key)

    def close(self):
        try:
            for key in tuple(self.held):
                self.set(key, False)
        finally:
            self._x.XCloseDisplay(self._d)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()



def read_speed_feedback(path, now=time.time, max_age=1.5):
    """Read the latest atomic JSON speed sample from an independent observer.

    Format: {"timestamp": UNIX_SECONDS, "speed_mph": [mph_for_1, mph_for_2]}.
    This function does not read from the PINE socket or use OCR.
    The producer must replace the file atomically after observing *both* HUDs.
    Stale/invalid data raises, causing drive() to release all keys.
    """
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    stamp = float(data['timestamp'])
    age = now() - stamp
    if not math.isfinite(age) or not (0 <= age <= max_age):
        raise ValueError('speed feedback stale or timestamp in future')
    speeds = data['speed_mph']
    if not isinstance(speeds, list) or len(speeds) != 2 or any(
        isinstance(v, bool) or not isinstance(v, (int, float)) or
        not math.isfinite(v) or v < 0 or v > 300 for v in speeds
    ):
        raise ValueError('speed feedback requires two finite 0..300 mph values')
    return tuple(float(v) for v in speeds)


def _on_phase(elapsed, period, on_fraction):
    """Periodic positive phase, independent of absolute clock time."""
    return elapsed % period < period * on_fraction


def drive(pads, seconds, direction='left', period=1.2, pulse=0.15,
          clock=time.monotonic, sleep=time.sleep, throttle_period=0.7,
          throttle_duty=0.62, directions=None, max_speed_mph=None,
          speed_feedback=None, speed_hysteresis_mph=5.0):
    """Pulse/coast each throttle, independently steering the two consoles.

    directions is an optional two-element left/right/straight sequence. A
    speed cap only works with a fresh callable speed_feedback returning two
    speedometer observations, in mph. Lost telemetry fails closed. Never
    infer completed laps, a valid racing line, or synchronized cars here.
    """
    if len(pads) != 2:
        raise ValueError('two independently controlled guests required')
    if not (0 < seconds <= 120 and 0 < pulse < period <= 10):
        raise ValueError('invalid bounded steering pulse parameters')
    if not (0 < throttle_period <= 10 and 0 < throttle_duty < 1):
        raise ValueError('invalid throttle period or duty')
    steering_directions = list(directions) if directions is not None else [direction] * 2
    if len(steering_directions) != 2 or any(
        d not in ('left', 'right', 'straight') for d in steering_directions
    ):
        raise ValueError('expected two left/right/straight steering directions')
    if max_speed_mph is not None:
        if speed_feedback is None:
            raise ValueError('speed cap requires live external speed feedback')
        if not (math.isfinite(max_speed_mph) and max_speed_mph > 5 and
                0 < speed_hysteresis_mph < max_speed_mph):
            raise ValueError('invalid speed cap or hysteresis')
    steering_keys = {'left': 'A', 'right': 'D', 'straight': None}
    capped = [False, False]
    cutoff_counts = [0, 0]
    start = clock()
    end = start + seconds
    try:
        while clock() < end:
            elapsed = clock() - start
            if max_speed_mph is not None:
                speeds = speed_feedback()
                if len(speeds) != 2 or any(
                    isinstance(v, bool) or not isinstance(v, (int, float)) or
                    not math.isfinite(v) or v < 0 or v > 300 for v in speeds
                ):
                    raise ValueError('invalid two-guest speed feedback')
                for i, mph in enumerate(speeds):
                    if capped[i] and mph <= max_speed_mph - speed_hysteresis_mph:
                        capped[i] = False
                    elif not capped[i] and mph >= max_speed_mph:
                        capped[i] = True
                        cutoff_counts[i] += 1
            throttle_on = _on_phase(elapsed, throttle_period, throttle_duty)
            steer_on = elapsed % period < pulse
            for i, pad in enumerate(pads):
                steering_key = steering_keys[steering_directions[i]] if steer_on else None
                pad.set('A', steering_key == 'A')
                pad.set('D', steering_key == 'D')
                pad.set('K', throttle_on and not capped[i])
            sleep(min(.025, max(0, end - clock())))
    finally:
        # Independent cleanup: one broken display cannot prevent trying to
        # release the other guest's controls.
        for pad in pads:
            for key in ('A', 'D', 'K'):
                try:
                    pad.set(key, False)
                except Exception:
                    pass
    return [{'type': 'bounded_drive_completed', 'seconds': seconds,
             'directions': steering_directions, 'pulse': pulse,
             'period': period, 'throttle_period': throttle_period,
             'throttle_duty': throttle_duty,
             'feedback_mode': 'speed_cap' if max_speed_mph is not None else 'open_loop',
             'max_speed_mph': max_speed_mph,
             'speed_cap_entries': cutoff_counts}]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--display', nargs=2, default=[':191', ':192'])
    p.add_argument('--seconds', type=float, required=True)
    p.add_argument('--direction', choices=['left', 'right', 'straight'], default='left')
    p.add_argument('--directions', nargs=2, choices=['left', 'right', 'straight'])
    p.add_argument('--period', type=float, default=1.2)
    p.add_argument('--pulse', type=float, default=.15)
    p.add_argument('--throttle-period', type=float, default=.7)
    p.add_argument('--throttle-duty', type=float, default=.62)
    p.add_argument('--speed-feedback-json', type=Path,
                   help='fresh speed observations written atomically by separate HUD observer')
    p.add_argument('--max-speed-mph', type=float,
                   help='requires --speed-feedback-json; actual cap cuts throttle only')
    p.add_argument('--confirmed-race-huds', action='store_true',
                   help='required: operator visually checked both original GT3 race HUDs')
    args = p.parse_args()
    if not args.confirmed_race_huds:
        p.error('refusing to send input without --confirmed-race-huds')
    if (args.max_speed_mph is None) != (args.speed_feedback_json is None):
        p.error('both --max-speed-mph and --speed-feedback-json are required together')
    speed = (lambda: read_speed_feedback(args.speed_feedback_json)) if args.max_speed_mph is not None else None
    with ExitStack() as stack:
        pads = [stack.enter_context(X11Pad(name)) for name in args.display]
        events = drive(pads, args.seconds, args.direction, args.period, args.pulse,
                       throttle_period=args.throttle_period,
                       throttle_duty=args.throttle_duty,
                       directions=args.directions,
                       max_speed_mph=args.max_speed_mph, speed_feedback=speed)
    print(json.dumps(events, indent=2))


if __name__ == '__main__':
    main()
