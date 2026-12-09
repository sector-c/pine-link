"""Non-blocking completion build: the guest fast path (cobra_fast_path.S) in an
emulated MIPS CPU with the model kernel of test_cobra_handoff_blocking, and the
host rings (Rings, Service.ring_*) against a model guest memory.

Offline only. Builds are checked against the committed .hex files when clang
and llvm-objcopy are installed.
"""
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from arcade_profiles import EX, JP
from research.cobra_host_contract import Service, address, align, pack
from research.cobra_runtime_trial import (NONBLOCKING, RING, RING_RX, RING_SLOT, RING_TX, Rings,
                                          fast_path, layout_for, ring_image)
from research.test_cobra_handoff_blocking import LOCK, MASK, PROFILES, Machine, shim, uc

HERE = Path(__file__).parent
CLANG = ['clang', '-target', 'mipsel-linux-gnu', '-march=mips3', '-mabi=32', '-mno-abicalls', '-fno-pic']


def nb(rev, **kw):
    return Machine(rev, build='nonblocking', ring=ring_image(PROFILES[rev][0], 0), **kw)


def ring_word(m, off): return m.r(0xc0000+off)


def send_request(m, n=100, fill=0xab):
    raw = pack(1, 0, n, 1000, 8020)+address(1)+bytes([fill])*n
    raw = raw.ljust(align(36+n), b'\0'); m.u.mem_write(m.tx+64, raw); return raw


@unittest.skipUnless(shutil.which('clang') and shutil.which('llvm-objcopy') and shutil.which('llvm-nm'), 'MIPS clang toolchain not installed')
class BuildTests(unittest.TestCase):
    def test_hex_matches_source_and_unlock_offset(self):
        for rev in ('ex', 'jp'):
            with tempfile.TemporaryDirectory() as td:
                d = ['-DCBR_JP'] if rev == 'jp' else []; o = Path(td)/'nb.o'
                subprocess.run([*CLANG, *d, '-c', str(HERE/'cobra_handoff_nonblocking.S'), '-o', str(o)], check=True)
                subprocess.run(['llvm-objcopy', '-O', 'binary', '--only-section=.text', str(o), str(Path(td)/'nb.bin')], check=True)
                syms = {l.split()[2]: int(l.split()[0], 16) for l in subprocess.run(['llvm-nm', str(o)], capture_output=True, text=True, check=True).stdout.splitlines() if len(l.split()) == 3}
                self.assertEqual((Path(td)/'nb.bin').read_bytes().hex(), (HERE/f'cobra_handoff_nonblocking_{rev}.hex').read_text())
                self.assertEqual(syms['handler'], NONBLOCKING.handler)
                off = syms['unlock']-syms['resume']; f = Path(td)/'fp.o'
                subprocess.run([*CLANG, *d, f'-DUNLOCK_OFF={off}', '-c', str(HERE/'cobra_fast_path.S'), '-o', str(f)], check=True)
                subprocess.run(['llvm-objcopy', '-O', 'binary', '--only-section=.text', str(f), str(Path(td)/'fp.bin')], check=True)
                self.assertEqual((Path(td)/'fp.bin').read_bytes().hex(), (HERE/f'cobra_fast_path_{rev}.hex').read_text())


class LayoutTests(unittest.TestCase):
    def test_layout_and_ring_image(self):
        for profile, rev in ((EX, 'EX'), (JP, 'JP')):
            self.assertEqual(layout_for(profile, shim(rev, 'nonblocking')), NONBLOCKING)
            img = ring_image(profile, 1)
            self.assertEqual(img[:16], bytes(16))
            self.assertEqual(img[0x40:0x40+28], pack(-500, 0)+address(0)+pack(8020))
            self.assertEqual(img[0x80:], fast_path(profile))
            self.assertLess(len(img), RING_TX)


@unittest.skipIf(uc is None, 'unicorn not installed')
class FastPathTests(unittest.TestCase):
    def test_send_completes_in_guest(self):
        for rev in PROFILES:
            m = nb(rev, ack_after=10**9)  # a host that never answers
            raw = send_request(m)
            self.assertEqual(m.call('tx', 14, send=len(raw), reply=64), 0)
            slot = 0xc0000+RING_TX
            self.assertEqual((ring_word(m, 0), m.r(slot)), (1, len(raw)))
            self.assertEqual(bytes(m.u.mem_read(slot+64, len(raw))), raw)
            self.assertEqual((m.r(m.tx+64), m.r(m.tx+68)), (100, 0))
            self.assertEqual(m.r(m.record('tx')), 0)  # mailbox untouched
            self.assertEqual(m.events, [('wait', LOCK), ('signal', LOCK)])

    def test_send_ring_wraps_and_full_ring_uses_mailbox(self):
        m = nb('EX', ack_after=2)
        for i in range(8):
            raw = send_request(m, fill=i); self.assertEqual(m.call('tx', 14, send=len(raw), reply=64), 0)
        self.assertEqual(ring_word(m, 0), 8)
        raw = send_request(m); self.assertEqual(m.call('tx', 14, send=len(raw), reply=64), 0)
        self.assertEqual((ring_word(m, 0), m.r(m.record('tx')), m.r(m.record('tx')+4)), (8, 1, 1))
        m.w(0xc0004, 8)  # host drained: the ring is used again, slot 0 reused
        raw = send_request(m, fill=0x5a); self.assertEqual(m.call('tx', 14, send=len(raw), reply=64), 0)
        self.assertEqual(ring_word(m, 0), 9)
        self.assertEqual(bytes(m.u.mem_read(0xc0000+RING_TX+64, len(raw))), raw)

    def test_receive_from_ring(self):
        for rev in PROFILES:
            m = nb(rev, ack_after=10**9)
            reply = (pack(5, 0)+address(1)+pack(8020)+b'hello').ljust(64, b'\0')
            slot = 0xc0000+RING_RX+3*RING_SLOT
            m.u.mem_write(slot, struct.pack('<I', 64)+bytes(60)+reply); m.w(0xc0008, 4); m.w(0xc000c, 3)
            self.assertEqual(m.call('rx', 13, send=64, reply=0x840), 0)
            self.assertEqual(bytes(m.u.mem_read(m.rx+64, 64)), reply)
            self.assertEqual((ring_word(m, 12), m.r(m.record('rx'))), (4, 0))
            self.assertEqual(m.events, [('wait', LOCK), ('signal', LOCK)])

    def test_empty_ring_and_other_ops_use_mailbox(self):
        for lane, op in (('rx', 13), ('rx', 8), ('tx', 0x1e)):
            m = nb('JP', ack_after=3)
            self.assertEqual(m.call(lane, op, send=64, reply=64), 0)
            rec = m.record(lane)
            self.assertEqual((m.r(rec), m.r(rec+4), m.r(rec+8)), (1, 1, op))
            self.assertEqual(ring_word(m, 12), 0)

    def test_oversized_buffered_reply_uses_mailbox(self):
        m = nb('EX', ack_after=3)
        m.u.mem_write(0xc0000+RING_RX, struct.pack('<I', 128)); m.w(0xc0008, 1)
        self.assertEqual(m.call('rx', 13, send=64, reply=64), 0)
        self.assertEqual((ring_word(m, 12), m.r(m.record('rx'))), (0, 1))

    def test_header_checks_kept(self):
        for ctx_word, value in ((0x10, 0x80001200), (0x30, 0x800)):
            m = nb('EX', ack_after=1); send_request(m); m.w(m.tx+ctx_word, value)
            self.assertEqual(m.call('tx', 14, send=192, reply=64), MASK)
            self.assertEqual((m.events, ring_word(m, 0)), ([], 0))


class Memory:
    """Model guest memory with the Pine calls Rings uses."""
    def __init__(self): self.m = {}
    def words(self, addresses): return tuple(self.m.get(a, 0) for a in addresses)
    def read(self, a): return self.m.get(a, 0)
    def block(self, a, n): return b''.join(struct.pack('<I', self.m.get(a+i, 0)) for i in range(0, n, 4))
    def write_words(self, entries):
        for a, w in entries: self.m[a] = w
    def put(self, a, raw):
        for i, (w,) in enumerate(struct.iter_unpack('<I', raw)): self.m[a+4*i] = w


class Layoutish:
    record, stride = 528, 36


class FakePeer:
    def __init__(self, role):
        self.p = Memory(); self.role = role; self.start = 0x80259a98; self.layout = Layoutish()


def open_service():
    s = Service()
    for role in (0, 1): s.phase[role] = 'open'; s.tx[role] = True
    return s


class HostRingTests(unittest.TestCase):
    def guest_send(self, peer, n, fill):
        raw = (pack(peer.role+1, 0, n, 1000, 8020)+address(1-peer.role)+bytes([fill])*n).ljust(align(36+n), b'\0')
        head = peer.p.read(RING); slot = RING+RING_TX+(head % 8)*RING_SLOT
        peer.p.put(slot+64, raw); peer.p.m[slot] = len(raw); peer.p.m[RING] = head+1

    def test_send_ring_to_peer_receive_ring_in_order(self):
        s = open_service(); a, b = FakePeer(0), FakePeer(1); ra, rb = Rings(a), Rings(b)
        for i in range(3): self.guest_send(a, 10+i, i)
        ra.tick(s); rb.tick(s)
        self.assertEqual((a.p.read(RING+4), s.sent[0], b.p.read(RING+8), s.received[1]), (3, 3, 3, 3))
        for i in range(3):
            slot = RING+RING_RX+i*RING_SLOT; n = 10+i
            self.assertEqual(b.p.read(slot), align(28+n))
            self.assertEqual(b.p.block(slot+64, 28+n+(-(28+n) % 4))[:28+n], pack(n, 0)+address(0)+pack(8020)+bytes([i])*n)
        self.assertTrue(rb.buffered())
        b.p.m[RING+12] = 3; self.assertFalse(rb.buffered())

    def test_receive_ring_holds_eight(self):
        s = open_service(); b = FakePeer(1); rb = Rings(b)
        for i in range(10): s.queue[1].append(bytes([i]))
        rb.tick(s)
        self.assertEqual((b.p.read(RING+8), len(s.queue[1])), (8, 2))
        b.p.m[RING+12] = 5; rb.tick(s)
        self.assertEqual((b.p.read(RING+8), len(s.queue[1])), (10, 0))

    def test_no_buffering_while_mailbox_receive_waits(self):
        s = open_service(); b = FakePeer(1); rb = Rings(b); s.queue[1].append(b'x')
        rec = b.start+528+36; b.p.m[rec] = 1  # seq 1, ack 0: a receive is pending
        rb.tick(s)
        self.assertEqual((b.p.read(RING+8), len(s.queue[1])), (0, 1))

    def test_mailbox_receive_yields_to_buffered_packets(self):
        from research.cobra_host_contract import Request
        s = open_service(); b = FakePeer(1); rb = Rings(b); s.ring_buffered = lambda role: rb.buffered()
        s.queue[1].append(b'one'); rb.tick(s); s.queue[1].append(b'two')
        raw = pack(2, 0, 2048, 1000).ljust(64, b'\0')
        reply = s.response(1, 'rx', Request(1, 0, 13, 64, align(28+2048), 0, 0), raw)
        self.assertEqual(struct.unpack_from('<i', reply)[0], -500)
        self.assertEqual((s.ring_yields[1], list(s.queue[1])), (1, [b'two']))
        b.p.m[RING+12] = 1  # the game took 'one' from the ring
        reply = s.response(1, 'rx', Request(2, 1, 13, 64, align(28+2048), 0, 0), raw)
        self.assertEqual(reply[28:31], b'two')

    def test_bad_send_and_foreign_counter_writes_retire(self):
        s = open_service(); a = FakePeer(0); ra = Rings(a)
        self.guest_send(a, 10, 1); a.p.m[RING+RING_TX+64] = 9  # wrong handle
        with self.assertRaises(RuntimeError): ra.tick(s)
        s = open_service(); a = FakePeer(0); ra = Rings(a); a.p.m[RING+4] = 2
        with self.assertRaises(RuntimeError): ra.tick(s)


if __name__ == '__main__':
    unittest.main()
