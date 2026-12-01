# SPDX-License-Identifier: GPL-3.0-only
"""Read-only, code-guarded recovery of Cobra EX custom printer glyph packets.

Cobra builds complete 81-byte 0x7A frames in EE RAM before submitting them
through the original 256-byte IOP UART TX ring. Live PINE snapshots can tear a
frame while the guest reuses that ring. Capture the original checked EE frame
proactively, while it still exists, rather than rereading the overwritten TX
ring or consulting a debug log. No guest memory writes or guessed glyphs.

The instruction fingerprint is specific to verified Cobra EX (NM00021); JP
requires a separately observed fingerprint before enabling this recovery.
"""
import struct
import time

FONT_SOURCE = 0x00CED570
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

    def __init__(self, profile_id, *, max_age=5):
        self.profile_id = profile_id
        self.max_age = max_age
        self.verified = None
        self.frames = {}
        self.captures = 0
        self.recoveries = 0

    def _enabled(self, peer):
        if self.verified is None:
            if self.profile_id != 'cobra.ex':
                self.verified = False
            else:
                actual = tuple(peer.words(EX_CODE))
                self.verified = actual == tuple(EX_CODE.values())
        return self.verified

    @staticmethod
    def _source_frame(peer):
        addresses = range(FONT_SOURCE, FONT_SOURCE + FONT_WORDS * 4, 4)
        return struct.pack('<21I', *peer.words(addresses))[:FONT_BYTES]

    def sample(self, peer, *, now=None):
        """Poll before the UART TX ring; only retain a stable checked frame."""
        if not self._enabled(peer):
            return False
        if now is None:
            now = time.monotonic()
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
