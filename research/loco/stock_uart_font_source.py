# SPDX-License-Identifier: GPL-3.0-only
"""Read-only, code-guarded recovery of Cobra EX/JP custom printer glyph packets.

Cobra builds complete 81-byte 0x7A frames in EE RAM before submitting them
through the original 256-byte IOP UART TX ring. Live PINE snapshots can tear a
frame while the guest reuses that ring. Capture the original checked EE frame
proactively, while it still exists, rather than rereading the overwritten TX
ring or consulting a debug log. No guest memory writes or guessed glyphs.

EX and JP constructors were verified independently against live EE code dumps.
Neither a global offset guess nor a PINE connection epoch authorizes capture.
"""
import struct
import time

FONT_SOURCE = 0x00CED570  # EX; JP uses FONT_SOURCE + 0x200
FONT_BYTES = 81
FONT_WORDS = 21
FONT_HEADER = bytes.fromhex('024f7a000000')
# Original game's two 0x7A constructors and their shared staging destination.
EX_CODE = {
    0x002EB430: 0xA022D570,
    0x002EB434: 0x2402004F,
    0x002EB440: 0x2402007A,
    0x002EB474: 0xA022D5BF,
    0x002EB63C: 0xA022D570,
    0x002EB640: 0x2402004F,
    0x002EB64C: 0x2402007A,
    0x002EB68C: 0xA022D5BF,
}
# Independently disassembled from JP CBR1 EE executable.
# Both constructors relocate by +0x180 and both stage at EX source +0x200.
JP_CODE = {
    0x002EB5B0: 0xA022D770,
    0x002EB5B4: 0x2402004F,
    0x002EB5C0: 0x2402007A,
    0x002EB5F4: 0xA022D7BF,
    0x002EB7BC: 0xA022D770,
    0x002EB7C0: 0x2402004F,
    0x002EB7CC: 0x2402007A,
    0x002EB80C: 0xA022D7BF,
}
REVISION_LAYOUT = {
    'cobra.ex': (EX_CODE, FONT_SOURCE),
    'cobra.jp': (JP_CODE, FONT_SOURCE + 0x200),
}


def checked_font(frame):
    if (len(frame) != FONT_BYTES or not frame.startswith(FONT_HEADER)
            or frame[-2] != 3):
        return False
    checksum = 0
    for value in frame[1:]:
        checksum ^= value
    return checksum == 0


class FontSampler:
    """One generation's bounded, read-only font capture cache."""

    def __init__(self, profile_id, *, max_age=5, sample_interval=.004):
        self.profile_id = profile_id
        self.max_age = max_age
        self.sample_interval = sample_interval
        self.last_sample_at = None
        self.verified = None
        self.frames = {}
        self.captures = 0
        self.recoveries = 0

    def _enabled(self, peer):
        if self.verified is None:
            layout = REVISION_LAYOUT.get(self.profile_id)
            if layout is None:
                self.verified = False
            else:
                code, _ = layout
                actual = tuple(peer.words(code))
                self.verified = actual == tuple(code.values())
        return self.verified

    def _source_frame(self, peer):
        source = REVISION_LAYOUT[self.profile_id][1]
        addresses = range(source, source + FONT_WORDS * 4, 4)
        return struct.pack('<21I', *peer.words(addresses))[:FONT_BYTES]

    def sample(self, peer, *, now=None):
        """Poll before the UART TX ring; only retain a stable checked frame."""
        if not self._enabled(peer):
            return False
        if now is None:
            now = time.monotonic()
        if self.last_sample_at is not None and 0 <= now - self.last_sample_at < self.sample_interval:
            return False
        self.last_sample_at = now
        current = self._source_frame(peer)
        if not checked_font(current):
            return False
        slot = current[6]
        previous = self.frames.get(slot)
        if previous is not None and previous[0] == current:
            self.frames[slot] = current, now
            return False
        # The game can update staging between PINE word reads; refuse any
        # source that changes between independent observations.
        if self._source_frame(peer) != current:
            return False
        self.frames[slot] = current, now
        self.captures += 1
        return True

    def recover(self, torn, *, now=None):
        """Return an authentic cached packet only if its stable edges match."""
        if (self.verified is not True or len(torn) != FONT_BYTES
                or not torn.startswith(FONT_HEADER)):
            return None
        saved = self.frames.get(torn[6])
        if saved is None:
            return None
        frame, when = saved
        if now is None:
            now = time.monotonic()
        if (now < when or now - when > self.max_age or frame == torn
                or frame[:20] != torn[:20] or frame[-10:] != torn[-10:]):
            return None
        # Both code provenance and packet checksum were checked at capture.
        self.recoveries += 1
        return frame
