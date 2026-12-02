"""Read-only native Cobra ownership selection observer on the existing PINE lease.

Revision-specific fields derived from the original EX and JP ownership handlers.
"""
import time
from adapters.reader.ui_insert import UiInsertMailbox

PROFILES = {'cobra.ex': (0x75E690, 0x59A8F8, 0x59B040, 0x59B044,
                         0x59AFA8, 0x59AFAC, 0x59B410, 0x59B418, 0x75E770),
            'cobra.jp': (0x75E890, 0x59AAF8, 0x59B240, 0x59B244,
                         0x59B1A8, 0x59B1AC, 0x59B620, 0x59B628, 0x75E970)}
TRIGGER = 0x0800
OFFSCREEN = 0x0400


class CardUiGate:
    def __init__(self, profile, directory, *, clock=time.monotonic):
        self.addresses = PROFILES[profile]
        self.mailbox = UiInsertMailbox(directory)
        self.clock = clock
        self.queued = 0
        self.reset()

    def reset(self):
        self.waiting = False
        self.token = None
        self.released = False
        self.last_valid_aim = False
        self.last = None

    def delivered(self, frame):
        if frame[:6] == bytes.fromhex('020633303034'):
            if not self.waiting:
                self.waiting = True
                self.token = self.mailbox.offered()
        elif frame and frame[0] == 2:
            self.reset()

    @staticmethod
    def _valid_aim(sample):
        _, selection, x, y, flag_a, flag_b, _, _, phase = sample
        # Conservative bounds: reject the latched central dead zone and
        # offscreen positions. The original phase-28 handler uses X=1..309;
        # native gun position validity requires Y=1..447. Flag A is a
        # transient drawing-enable bit, not a persistent aim sensor.
        return phase == 28 and selection == 1 and 1 <= x <= 309 and 1 <= y <= 447 and flag_b & 0xff == 1

    def poll(self, peer):
        if not self.waiting or not self.token:
            return False
        now = self.clock()
        if self.last is not None and now - self.last < .003:
            return False
        gap = None if self.last is None else now - self.last
        self.last = now
        try:
            first = peer.words(self.addresses)
            ptr = first[6]
            if first[0] != 28 or first[8] != 28 or ptr % 4 or not 0x100000 <= ptr <= 0x1ffff90:
                self.released = False
                self.last_valid_aim = False
                return False
            # PINE batches are ordered, not atomic. Bracket current switches
            # with the native phase, pointer, selection and aim observations.
            raw, gun_x, gun_y, *second = peer.words((ptr + 0x10, ptr + 0x64, ptr + 0x68) + self.addresses)
            if second[0] != 28 or second[8] != 28 or second[6] != ptr:
                self.released = False
                self.last_valid_aim = False
                return False
            switches = raw >> 16
            held = bool(switches & TRIGGER)
            # The game maps raw JVS axes to 640x448. Reject a stale
            # smoothed YES position if the current raw aim has moved.
            instant_x = 639 - ((gun_x >> 16) * 640 // 65536)
            instant_y = (gun_y & 0xffff) * 448 // 65536
            edge = bool((first[7] | second[7]) & TRIGGER)
            aim_valid = (not switches & OFFSCREEN
                         and 1 <= instant_x <= 309 and 1 <= instant_y <= 447
                         and self._valid_aim(first) and self._valid_aim(second))
            if not held and not edge:
                self.released = True
                self.last_valid_aim = aim_valid
                return False
            fresh = self.released
            previously_aimed = self.last_valid_aim
            self.released = False
            self.last_valid_aim = False
            # Held rising edge also catches shots whose one-frame native
            # pressed pulse fell between PINE polls. Never fire on a hold
            # carried into the screen, or on moving a held gun onto YES.
            if (fresh and held and aim_valid
                    and (edge or (previously_aimed and gap is not None and gap <= .1))):
                if self.mailbox.shoot(self.token):
                    self.queued += 1
                    print('READER CARD UI SHOT INSERT REQUESTED', flush=True)
                    return True
        except (OSError, RuntimeError, ValueError, EOFError, TimeoutError, IndexError, TypeError):
            self.released = False
            self.last_valid_aim = False
        return False
