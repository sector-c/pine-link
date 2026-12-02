"""Research-only GT3 two-VM keyboard steering helper.

Only use after visual confirmation BOTH guests are at the racing HUD.
PCSX2 Pad1: K=Cross (throttle), A=LLeft, D=LRight. This is an
open-loop steering *experiment*, NOT autonomous lane tracking. Real race
progress must still be visually verified, and keys always release on exit.
"""
import argparse
import ctypes
import json
import time
from contextlib import ExitStack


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


def drive(pads, seconds, direction='left', period=1.2, pulse=0.15,
          clock=time.monotonic, sleep=time.sleep):
    """Throttle both and give simultaneous short, explicit steering pulses.

    This does not auto-detect walls. With no feedback, use only for bounded
    experiments and review live frames before attempting longer races.
    """
    if len(pads) != 2:
        raise ValueError('two independently controlled guests required')
    if not (0 < seconds <= 120 and 0 < pulse < period and period <= 10):
        raise ValueError('invalid bounded pulse parameters')
    steering = {'left': 'A', 'right': 'D'}[direction]
    end = clock() + seconds
    events = []
    try:
        for pad in pads:
            pad.set('K', True)
        next_pulse = clock()
        while clock() < end:
            now = clock()
            is_turning = (now - next_pulse) < pulse
            if now - next_pulse >= period:
                next_pulse += period * (int((now-next_pulse)//period)+1)
                is_turning = (now - next_pulse) < pulse
            for pad in pads:
                pad.set(steering, is_turning)
            sleep(min(.04, max(0, end - clock())))
        events.append({'type': 'bounded_drive_completed', 'seconds': seconds,
                       'direction': direction, 'pulse': pulse, 'period': period})
    finally:
        for pad in pads:
            for key in (steering, 'K'):
                pad.set(key, False)
    return events


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--display', nargs=2, default=[':191', ':192'])
    p.add_argument('--seconds', type=float, required=True)
    p.add_argument('--direction', choices=['left', 'right'], default='left')
    p.add_argument('--period', type=float, default=1.2)
    p.add_argument('--pulse', type=float, default=.15)
    p.add_argument('--confirmed-race-huds', action='store_true',
                   help='required: operator visually checked both original GT3 race HUDs')
    args = p.parse_args()
    if not args.confirmed_race_huds:
        p.error('refusing to send input without --confirmed-race-huds')
    with ExitStack() as stack:
        pads = [stack.enter_context(X11Pad(name)) for name in args.display]
        events = drive(pads, args.seconds, args.direction, args.period, args.pulse)
    print(json.dumps(events, indent=2))


if __name__ == '__main__':
    main()
