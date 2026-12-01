"""Fail-closed JVS P1 START rising-edge gate for future PINE observation.

Consume ONLY a verified original guest JVS player-1 switch word. Never feed
host keyboard, SDL, PS2 pad, gun pedal or trigger events. This gate does not
discover that word: a real guest source must be qualified before live wiring.
"""
JVS_P1_START = 0x0080  # PCSX2x6 ACJV::JVS_BTN_START (READ_INP_SWITCH P1)


class JvsP1StartGate:
    def __init__(self):
        self.reset()

    def reset(self):
        self._waiting = False
        self._released_since_wait = False
        self._fired = False
        self._was_pressed = False

    def sample(self, p1_switches, *, reader_waiting, guest_verified):
        """Fire once per WAITING cycle on a new JVS P1 Start edge.

        The game's original 0x33 WAITING reply must already have reached
        Cobra. A Start held *before* WAITING cannot initiate insertion.
        """
        if guest_verified is not True or reader_waiting is not True:
            self.reset()
            return False
        if type(p1_switches) is not int or not 0 <= p1_switches <= 0xffff:
            self.reset()
            raise ValueError('unverified or invalid JVS P1 switch sample')
        pressed = bool(p1_switches & JVS_P1_START)
        if not self._waiting:
            self._waiting = True
            self._released_since_wait = not pressed
            self._was_pressed = pressed
            return False
        if not pressed:
            self._released_since_wait = True
        emit = (self._released_since_wait and not self._fired
                and pressed and not self._was_pressed)
        if emit:
            self._fired = True
        self._was_pressed = pressed
        return emit
