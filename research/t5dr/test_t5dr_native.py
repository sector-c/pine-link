"""Tekken 5 DR native link: shim images, install checks and the mailbox host.

The guest side of a call is simulated in fake memory exactly as the shared
shim publishes it (research/libnet/libnet_handoff.S, mailbox-table contract):
claim a slot (+40 context, +44 buffer), write op and sizes, then the sequence.
"""
import hashlib
import shutil
import struct
import unittest

from research.t5dr import t5dr_native as t5
from research.t5dr.t5dr_native import (IMAGES, M_ACK, M_BUF, M_CTX, M_FAULT, M_OP, M_REPLY, M_RESULT, M_SEND,
                                       M_SEQ, REVISIONS, SLOT_BYTES, TABLE, AttachFailed, Router, pack)

TED1, TEDL = REVISIONS


class FakePine:
    """Guest memory. The host must go through kseg0 (t5.A); the test helpers use physical addresses."""
    def __init__(self):
        self.mem = {}

    @staticmethod
    def phys(a):
        return a & 0x1fffffff

    def read(self, a):
        return self.mem.get(self.phys(a), 0)

    def words(self, addrs):
        return tuple(self.mem.get(self.phys(a), 0) for a in addrs)

    def block(self, a, n):
        return struct.pack(f'<{n // 4}I', *self.words(range(a, a + n, 4)))

    def write_words(self, entries):
        for a, v in entries:
            self.mem[self.phys(a)] = v

    def load(self, a, data):
        data = data.ljust((len(data) + 3) & ~3, b'\0')
        self.write_words((a + i, struct.unpack_from('<I', data, i)[0]) for i in range(0, len(data), 4))


class HostPine(FakePine):
    """The host's view: every access must carry the kseg0 base."""
    def __init__(self, mem):
        self.mem = mem

    def _check(self, a):
        assert a & t5.A, hex(a)

    def words(self, addrs):
        addrs = tuple(addrs)
        for a in addrs:
            self._check(a)
        return super().words(addrs)

    def block(self, a, n):
        self._check(a)
        return super().block(a, n)

    def write_words(self, entries):
        entries = tuple(entries)
        for a, _ in entries:
            self._check(a)
        super().write_words(entries)


def stock(rev, monkey):
    """Fake memory whose libnet span hashes as the original."""
    p = FakePine()
    lo, hi, _ = rev.span
    monkey.append((rev, rev.span, rev.caller_sha256))
    original = bytes(range(256)) * ((hi - lo) // 256 + 1)
    original = original[:hi - lo]
    p.load(lo, original)
    object.__setattr__(rev, 'span', (lo, hi, hashlib.sha256(original).hexdigest()))
    object.__setattr__(rev, 'caller_sha256', hashlib.sha256(original[:rev.routine - lo]).hexdigest())
    return p


class Guest:
    """Plays the shim's side of the mailbox table for one fake game."""
    def __init__(self, p):
        self.p, self.seq = p, {}

    def call(self, slot, op, req=b'', rsize=64, ctx=0x3825990 + 0x14, buf=None):
        base = TABLE + slot * SLOT_BYTES
        buf = buf or 0x01000000 + slot * 0x1000
        seq = self.p.read(base + M_SEQ) + 1
        req = req.ljust((len(req) + 63) & ~63, b'\0') if req else b''
        self.p.load(buf, req)
        self.p.write_words([(base + M_CTX, ctx), (base + M_BUF, buf), (base + M_OP, op),
                            (base + M_SEND, len(req)), (base + M_REPLY, rsize), (base + M_RESULT, 0),
                            (base + M_SEQ, seq)])
        return base, buf, seq

    def done(self, slot):
        base = TABLE + slot * SLOT_BYTES
        return self.p.read(base + M_ACK) == self.p.read(base + M_SEQ)

    def reply(self, slot, n=64):
        base = TABLE + slot * SLOT_BYTES
        return self.p.read(base + M_RESULT), self.p.block(self.p.read(base + M_BUF), n)

    def release(self, slot):
        self.p.write_words([(TABLE + slot * SLOT_BYTES + M_CTX, 0)])


class ImageTests(unittest.TestCase):
    def test_images_match_their_pins(self):
        for rev in REVISIONS:
            for mode in t5.MODES:
                code = t5.image(rev, mode)
                self.assertEqual(hashlib.sha256(code).hexdigest(), IMAGES[rev.build, mode])
                self.assertLessEqual(len(code), 624)

    @unittest.skipUnless(shutil.which('clang'), 'clang with MIPS support needed')
    def test_shared_source_reproduces_images(self):
        from research.libnet import build
        for rev in REVISIONS:
            for mode in t5.MODES:
                self.assertEqual(build.build(f't5dr_{rev.build}', mode), t5.image(rev, mode), (rev.build, mode))


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.saved = []

    def tearDown(self):
        for rev, span, caller in self.saved:
            object.__setattr__(rev, 'span', span)
            object.__setattr__(rev, 'caller_sha256', caller)

    def test_install_before_first_call_then_recognised_as_hooked(self):
        p = stock(TED1, self.saved)
        self.assertEqual(t5.running_revision(HostPine(p.mem), (TED1,)), (TED1, 'original'))
        t5.install_running(HostPine(p.mem), TED1, 'blocking')
        self.assertEqual(p.block(TED1.routine, 616), t5.image(TED1, 'blocking'))
        self.assertEqual(t5.running_revision(HostPine(p.mem), (TED1,)), (TED1, 'hooked'))
        self.assertEqual(t5.hooked_mode(HostPine(p.mem), TED1), 'blocking')

    def test_refuses_once_the_network_started(self):
        p = stock(TEDL, self.saved)
        p.write_words([(TEDL.interface_ctx + 0x10, t5.SERVICE)])
        with self.assertRaises(AttachFailed) as e:
            t5.install_running(HostPine(p.mem), TEDL)
        self.assertEqual(e.exception.code, 1)
        self.assertNotEqual(p.block(TEDL.routine, 616), t5.image(TEDL, 'blocking'))

    def test_refuses_a_busy_mailbox_table(self):
        p = stock(TED1, self.saved)
        p.write_words([(TABLE + 40, 1)])
        with self.assertRaises(AttachFailed) as e:
            t5.install_running(HostPine(p.mem), TED1)
        self.assertEqual(e.exception.code, 3)

    def test_refuses_code_still_loading(self):
        p = stock(TED1, self.saved)
        p.write_words([(TED1.span[0], 0xdeadbeef)])
        self.assertEqual(t5.running_revision(HostPine(p.mem), (TED1,)), (None, None))
        with self.assertRaises(AttachFailed):
            t5.install_running(HostPine(p.mem), TED1)


class HostTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.now = [0.0]
        self.router = Router(self.events.append, clock=lambda: self.now[0])
        self.cab_p, self.mon_p = FakePine(), FakePine()
        self.cab = self.router.add(0, HostPine(self.cab_p.mem), TED1)
        self.mon = self.router.add(1, HostPine(self.mon_p.mem), TEDL)
        self.c, self.m = Guest(self.cab_p), Guest(self.mon_p)

    def tick(self, dt=0.001):
        self.now[0] += dt
        self.router.tick()

    def test_addresses(self):
        self.assertEqual((self.cab.ip, self.mon.ip), ('192.168.23.1', '192.168.23.9'))
        self.m.call(0, 7, pack(0x80, 1) + bytes(t5.ip_bytes('192.168.23.9')), rsize=192)
        self.tick()
        result, body = self.m.reply(0, 64)
        self.assertEqual(result, 0)
        self.assertEqual(body[20:32].split(b'\0')[0], b'192.168.23.9')

    def test_reply_written_before_ack_and_slot_reused(self):
        base, buf, seq = self.c.call(3, 8, pack(0x100), rsize=1088)
        self.tick()
        self.assertTrue(self.c.done(3))
        self.assertEqual(self.c.reply(3, 8)[1], pack(1, t5.IFACE_ID))
        self.c.release(3)
        self.c.call(3, 0x35, pack(1))
        self.tick()
        self.assertEqual(self.c.reply(3, 8)[1], pack(0, 3))
        self.assertEqual(self.cab.calls, 2)

    def test_ignores_free_and_faulted_slots(self):
        base, _, _ = self.c.call(2, 8)
        self.c.release(2)
        self.tick()
        self.assertFalse(self.c.done(2))
        self.c.call(4, 8)
        self.cab_p.write_words([(TABLE + 4 * SLOT_BYTES + M_FAULT, 0xffffffff)])
        self.tick()
        self.assertFalse(self.c.done(4))
        self.assertEqual(self.router.stats()['slot_faults'], 1)

    def test_late_reply_is_dropped(self):
        # The monitor's accept waits; the call then ends (fault or restart) and
        # the slot is claimed again for something else: never answer into it.
        self.m.call(0, 1, pack(0, 2, 10009) + bytes(16) + pack(0))
        self.tick()
        self.m.release(0)
        self.m.call(0, 2, pack(1, 0xffffffff))      # accept: blocks
        self.tick()
        self.assertFalse(self.m.done(0))
        p = self.mon.pending[0]
        self.mon_p.write_words([(TABLE + M_SEQ, p.seq + 1)])   # a different call now owns the slot
        before = self.mon_p.block(p.buf, 64)
        self.mon.complete(p, 0, pack(0))
        self.assertEqual(self.mon_p.block(p.buf, 64), before)
        self.assertNotEqual(self.mon_p.read(TABLE + M_ACK), p.seq)
        self.assertEqual(self.mon.late, 1)

    def link(self):
        """Monitor listens (backlog open, then accept); the cabinet connects."""
        self.m.call(0, 1, pack(0, 2, 10009) + bytes(16) + pack(0))
        self.tick(); self.m.release(0)
        self.m.call(0, 2, pack(1, 0))                # backlog open: in progress at once
        self.tick()
        self.assertEqual(struct.unpack('<i', self.m.reply(0, 4)[1])[0], -500)
        self.m.release(0)
        self.m.call(0, 2, pack(1, 0xffffffff))       # accept: waits for a cabinet
        self.tick()
        self.assertFalse(self.m.done(0))
        token = pack(0) + bytes(reversed(t5.ip_bytes('192.168.23.9'))) + bytes(8)
        self.c.call(1, 1, pack(0, 1, 0xffffffff) + token + pack(10009))
        self.tick(); self.c.release(1)
        self.c.call(1, 2, pack(1, 30000))
        self.tick(); self.tick()
        self.assertTrue(self.c.done(1) and self.m.done(0))
        self.assertEqual(self.c.reply(1, 4)[1], pack(0))
        self.c.release(1); self.m.release(0)

    def test_accept_connect_info_and_stream(self):
        self.link()
        self.m.call(0, 19, pack(1, 1, 0x4c), rsize=0x4c + 0xc + 4)
        self.tick()
        info = self.m.reply(0, 12 + 0x4c)[1][12:]
        self.assertEqual(info[0x28:0x2c], bytes(reversed(t5.ip_bytes('192.168.23.1'))))
        self.assertEqual(struct.unpack_from('<I', info, 0x38)[0], 4)
        self.m.release(0)
        self.m.call(5, 4, pack(1, 0, 0x400, 0xffffffff), rsize=0x440)  # monitor recv: waits
        self.tick()
        self.assertFalse(self.m.done(5))
        self.c.call(2, 5, pack(1, 0, 5, 30000) + b'PInfo', rsize=64)
        self.tick(); self.tick()
        self.assertEqual(self.c.reply(2, 8)[1], pack(5, 0))
        self.assertEqual(self.m.reply(5, 16)[1][:13], pack(5, 0) + b'PInfo')
        self.assertEqual(self.router.stats()['bytes_c2m'], 5)

    def test_cabinet_close_ends_the_monitor_stream(self):
        self.link()
        self.m.call(5, 4, pack(1, 0, 0x400, 0xffffffff), rsize=0x440)
        self.tick()
        self.c.call(2, 3, pack(1, 0))
        self.tick(); self.tick()
        self.assertEqual(self.m.reply(5, 8)[1], pack(0, 0))

    def test_connect_with_no_listener_is_refused(self):
        token = pack(0) + bytes(reversed(t5.ip_bytes('192.168.23.9'))) + bytes(8)
        self.c.call(1, 1, pack(0, 1, 0xffffffff) + token + pack(10009))
        self.tick(); self.c.release(1)
        self.c.call(1, 2, pack(1, 30000))
        self.tick(); self.tick(t5.CONNECT_WAIT + 0.1); self.tick()
        self.assertEqual(self.c.reply(1, 4)[1], pack(-1))
        self.assertEqual(self.router.stats()['refused'], 1)

    def test_game_reset_ends_peer_streams(self):
        self.link()
        self.m.call(5, 4, pack(1, 0, 0x400, 0xffffffff), rsize=0x440)
        self.tick()
        self.router.remove(0)
        self.tick()
        self.assertEqual(self.m.reply(5, 8)[1], pack(0, 0))


class WatcherRegistrationTests(unittest.TestCase):
    def test_start_cmd_watcher_knows_tekken(self):
        from research import native_attach as na
        self.assertEqual(na.ILSOCK_SERIALS[t5.SERIAL], 't5dr')
        self.assertEqual(na.SERVE['t5dr'].__module__, 'research.t5dr.t5dr_attach')
        self.assertIn(t5.Revision, na.REVISION_TYPES)


if __name__ == '__main__':
    unittest.main()
