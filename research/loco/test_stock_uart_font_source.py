# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic font frames and historical torn-edge shapes; no game artwork."""
import struct
import unittest

from . import stock_uart_font_source as f


def glyph(slot=3, seed=17):
    bitmap = bytes(((i * 37 + seed) & 255) for i in range(72))
    out = bytearray(f.FONT_HEADER + bytes((slot,)) + bitmap + b'\x03\x00')
    check = 0
    for b in out[1:-1]:
        check ^= b
    out[-1] = check
    return bytes(out)


class Peer:
    def __init__(self, frame, *, correct_code=True, profile_id='cobra.ex'):
        self.profile_id = profile_id
        self.frame = frame
        self.correct_code = correct_code
        self.queries = 0

    def words(self, addresses):
        addresses = tuple(addresses)
        self.queries += 1
        code, source = f.REVISION_LAYOUT[self.profile_id]
        if addresses == tuple(code):
            words = list(code.values())
            if not self.correct_code:
                words[0] ^= 1
            return words
        assert addresses == tuple(range(source, source + 84, 4))
        return struct.unpack('<21I', self.frame + b'\x00' * 3)


class FontRecoveryTests(unittest.TestCase):
    def test_proactive_capture_restores_large_torn_middle(self):
        complete = glyph(12)
        p = Peer(complete)
        sampler = f.FontSampler('cobra.ex')
        self.assertTrue(sampler.sample(p, now=5))
        damaged = bytearray(complete)
        damaged[25:71] = bytes(46)  # observed overwritten-middle pattern
        self.assertFalse(f.checked_font(damaged))
        self.assertEqual(sampler.recover(bytes(damaged), now=7), complete)
        self.assertEqual(sampler.recoveries, 1)
        self.assertEqual(sampler.captures, 1)

    def test_never_guesses_wrong_or_old_artwork(self):
        complete = glyph(8)
        sampler = f.FontSampler('cobra.ex')
        self.assertTrue(sampler.sample(Peer(complete), now=4))
        bad = bytearray(complete)
        bad[30:61] = bytes(31)
        self.assertIsNone(sampler.recover(bytes(bad), now=12))
        self.assertIsNone(sampler.recover(bytes(bad), now=3))
        bad[6] = 9
        self.assertIsNone(sampler.recover(bytes(bad), now=5))
        bad[6] = 8
        bad[-3] ^= 1
        self.assertIsNone(sampler.recover(bytes(bad), now=5))
        self.assertIsNone(sampler.recover(complete, now=5))

    def test_missing_code_guard_disables_recovery(self):
        sampler = f.FontSampler('cobra.ex')
        self.assertFalse(sampler.sample(Peer(glyph(), correct_code=False), now=1))
        self.assertEqual(sampler.frames, {})
        self.assertIsNone(sampler.recover(glyph(), now=2))

    def test_jp_uses_own_verified_code_and_source(self):
        frame = glyph(7)
        sampler = f.FontSampler('cobra.jp')
        self.assertTrue(sampler.sample(Peer(frame, profile_id='cobra.jp'), now=1))
        torn = bytearray(frame)
        torn[31:66] = bytes(35)
        self.assertEqual(sampler.recover(bytes(torn), now=1.1), frame)
        self.assertEqual(sampler.recoveries, 1)

    def test_unverified_jp_fingerprint_fails_closed(self):
        sampler = f.FontSampler('cobra.jp')
        self.assertFalse(sampler.sample(Peer(glyph(), profile_id='cobra.jp', correct_code=False), now=1))
        self.assertEqual(sampler.frames, {})

    def test_sampling_is_bounded(self):
        peer = Peer(glyph())
        sampler = f.FontSampler('cobra.ex')
        self.assertTrue(sampler.sample(peer, now=1))
        queries = peer.queries
        self.assertFalse(sampler.sample(peer, now=1.002))
        self.assertEqual(peer.queries, queries)
        self.assertFalse(sampler.sample(peer, now=1.01))
        self.assertGreater(peer.queries, queries)

    def test_redefinition_replaces_only_same_slot(self):
        first = glyph(4, seed=1)
        second = glyph(4, seed=2)
        peer = Peer(first)
        sampler = f.FontSampler('cobra.ex')
        self.assertTrue(sampler.sample(peer, now=1))
        self.assertFalse(sampler.sample(peer, now=2))
        peer.frame = second
        self.assertTrue(sampler.sample(peer, now=3))
        self.assertEqual(sampler.captures, 2)
        bad = bytearray(first)
        bad[30] ^= 1
        self.assertIsNone(sampler.recover(bytes(bad), now=4))
        bad = bytearray(second)
        bad[30] ^= 1
        self.assertEqual(sampler.recover(bytes(bad), now=4), second)


if __name__ == '__main__':
    unittest.main()
