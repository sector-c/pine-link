import json
import threading
import unittest
from pathlib import Path

from engines import system246_tc3_ring_relay as tc3
from engines import system256_tc4_fingerprint as tc4
from hub.identification import explicit_link_title
from protocol_registry import load, scan

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / 'protocols' / 'tc3.nm00012.link.protocol'


class FakeVM:
    def __init__(self, region, side, endpoint):
        v = tc3.VARIANTS[region]
        self.m = v['memory']; self.endpoint = endpoint; self.mem = {}
        for a, w in v['signatures']:
            self.mem[a] = w
        self.mem[self.m['io_pointer']] = 0x01900000
        self.mem[self.m['io_type']] = 2
        self.mem[0x01900010] = (0x80 << 16) if side == 2 else 0
        self.mem[self.m['cabinet']] = 0
        self.lock = threading.Lock()

    def info(self): return (('nm00012', '00000000', ''), 0)
    def read(self, a): return self.mem.get(a, 0)
    def words(self, addrs): return tuple(self.read(a) for a in addrs)


class TC3Tests(unittest.TestCase):
    def test_profile_loads_and_is_pinned(self):
        p = load(PROFILE)
        self.assertEqual(p.identity, ('nm00012', '00000000', ''))
        self.assertEqual(p.engine, tc3.ENGINE)
        d = json.loads(PROFILE.read_text())
        d['variants']['ex']['memory']['transmit_buffer'] = '0x01DF4000'
        with self.assertRaises(ValueError):
            tc3.load_profile(PROFILE, d)

    def test_registry_accepts(self):
        r = scan(ROOT / 'protocols')
        self.assertFalse(r.issues)
        self.assertIn(('nm00012', '00000000', ''), r.entries)

    def test_fingerprint_regions(self):
        for region in ('jp', 'ex', 'us'):
            self.assertEqual(tc3.fingerprint(FakeVM(region, 1, 'a')), region)

    def test_fingerprint_accepts_own_node_patch(self):
        vm = FakeVM('ex', 2, 'b'); vm.mem[vm.m['node_patch']] = tc3.NODE_ONE
        self.assertEqual(tc3.fingerprint(vm), 'ex')

    def test_order_by_link_as(self):
        a, b = FakeVM('ex', 2, 'a'), FakeVM('ex', 1, 'b')
        self.assertEqual(tc3.TC3LinkRelay().order(a, b), (b, a))

    def test_same_side_rejected(self):
        with self.assertRaisesRegex(RuntimeError, 'Link as 2P'):
            tc3.TC3LinkRelay().order(FakeVM('ex', 1, 'a'), FakeVM('ex', 1, 'b'))

    def test_mixed_regions_rejected(self):
        with self.assertRaisesRegex(RuntimeError, 'cannot link'):
            tc3.TC3LinkRelay().order(FakeVM('jp', 1, 'a'), FakeVM('ex', 2, 'b'))

    def test_valid_group(self):
        recs = []
        for i in range(3):
            r = bytearray(492); r[1] = i; r[5] = 7
            r[491] = (1 + sum(r[2:491])) % 256; recs.append(bytes(r))
        self.assertTrue(tc3.valid_group(b''.join(recs)))
        self.assertFalse(tc3.valid_group(b''.join(recs[::-1])))

    def test_hub_hint(self):
        vm = FakeVM('ex', 1, 'a')
        self.assertIn('--tc3-link', explicit_link_title(vm, vm.info()))

    def test_tc4_fingerprint(self):
        class VM:
            def info(self): return (('nm00032', '00000000', ''), 0)
            def words(self, addrs): return tuple(dict(tc4.SIGNATURES).get(a, 0) for a in addrs)
        self.assertEqual(tc4.fingerprint(VM()), 'NM00032')
        self.assertIn('Time Crisis 4', explicit_link_title(VM(), VM().info()))


if __name__ == '__main__':
    unittest.main()
