import json
import struct
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock
from virtual_nodes import VirtualBus
from protocol_registry import load
from engines.ee_ring_relay import RingRelay
from engines.node_binding import NodeSession

PROFILE = Path(__file__).resolve().parents[1] / 'protocols' / 'tc3.u.protocol'


class AllocationTests(unittest.TestCase):
    def test_six_nodes_and_peer_lookup(self):
        bus = VirtualBus.allocate(range(28011, 28017))
        self.assertEqual([n.physical_id for n in bus.nodes], list(range(6)))
        self.assertEqual([n.bus_address for n in bus.nodes], list(range(0xFFC0, 0xFFC6)))
        self.assertEqual(bus.peers(bus.nodes[0]), bus.nodes[1:])

    def test_limits_and_broadcast_reserved(self):
        self.assertEqual(VirtualBus.allocate(range(1, 64)).nodes[-1].physical_id, 62)
        for endpoints, ids in [([], None), (range(1, 65), None), ([1], [63]), ([1, 2], [0, 0]), ([1], [True]), ([1, 2], [0])]:
            with self.assertRaises(ValueError):
                VirtualBus.allocate(endpoints, ids=ids)

    def test_duplicate_endpoint_alias(self):
        for endpoints in [('28011', '028011'), ('/tmp/pcsx2.sock', '/tmp/../tmp/pcsx2.sock')]:
            with self.assertRaises(ValueError):
                VirtualBus.allocate(endpoints)

    def test_explicit_and_offset_allocations(self):
        self.assertEqual([n.physical_id for n in VirtualBus.allocate([1, 2], first_node=4).nodes], [4, 5])
        self.assertEqual([n.physical_id for n in VirtualBus.allocate([1, 2], ids=[5, 2]).nodes], [5, 2])


class BindingTests(unittest.TestCase):
    def setUp(self):
        self.p = load(PROFILE)
        self.engine = RingRelay(self.p)
        self.c = self.p.node
        self.pub = self.p.memory['published_node']
        self.a, self.am = self.endpoint('28011')
        self.b, self.bm = self.endpoint('28012')
        self.session = NodeSession(self.p, (self.a, self.b), self.engine.check)
        self.shutdown = threading.Event()

    def endpoint(self, name):
        p = Mock(endpoint=name)
        p.info.return_value = self.p.identity, 0
        mem = dict(self.p.signatures)
        mem.update({self.c['address']: self.c['original'], self.pub: self.c['native_id']})
        p.read.side_effect = mem.__getitem__
        def write(raw):
            op, addr, value = struct.unpack('<BII', raw)
            self.assertEqual((op, addr), (6, self.c['address']))
            mem[addr] = value
            mem[self.pub] = next((n for n, w in self.c['replacements'].items() if w == value), self.c['native_id'])
        p.call.side_effect = write
        return p, mem

    def activate(self):
        return self.session.activate(self.shutdown, time.monotonic() + 1)

    def test_activate_verify_restore(self):
        self.assertTrue(self.activate())
        self.a.call.assert_not_called()
        self.assertEqual(self.bm[self.pub], 1)
        self.session.verify()
        self.session.close()
        self.assertEqual(self.bm[self.c['address']], self.c['original'])
        self.assertEqual(self.b.call.call_count, 2)

    def test_all_peers_preflight_before_writes(self):
        self.bm[self.pub] = 7
        with self.assertRaises(RuntimeError): self.activate()
        self.a.call.assert_not_called(); self.b.call.assert_not_called()

    def test_drift_detected(self):
        self.assertTrue(self.activate())
        self.bm[self.pub] = 0
        with self.assertRaises(RuntimeError): self.session.verify()
        self.session.close()
        self.assertEqual(self.bm[self.c['address']], self.c['original'])

    def test_write_error_after_guest_applied(self):
        write = self.b.call.side_effect
        def fail_after_write(raw):
            write(raw)
            raise OSError('reply lost')
        self.b.call.side_effect = fail_after_write
        with self.assertRaises(OSError): self.activate()
        self.b.call.side_effect = write
        self.session.close()
        self.assertEqual(self.bm[self.c['address']], self.c['original'])

    def test_unconfirmed_restore(self):
        self.assertTrue(self.activate())
        self.b.info.return_value = ('different', '12345678', '1.00'), 0
        with self.assertRaises(RuntimeError): self.session.close()
        self.assertEqual(self.b.call.call_count, 1)

    def test_cancel_before_write(self):
        self.shutdown.set()
        self.assertFalse(self.activate())
        self.session.close()
        self.a.call.assert_not_called(); self.b.call.assert_not_called()

    def test_legacy_schema_equivalence(self):
        raw = json.loads(PROFILE.read_text())
        raw['schema_version'] = 1
        raw['node_assignment'] = {'primary_id': 0, 'secondary_id': 1, 'secondary_patch': {'address': '0x001D1148', 'original': '0x3042003F', 'replacement': '0x24020001'}}
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'legacy.protocol'; p.write_text(json.dumps(raw))
            self.assertEqual(load(p).node, self.c)

    def test_bad_binding_rejected(self):
        for change in ('broadcast', 'missing', 'extra', 'original', 'strategy'):
            raw = json.loads(PROFILE.read_text()); node = raw['node_assignment']; binding = node['binding']
            if change == 'broadcast': node['first_node'] = 62
            if change == 'missing': binding['replacements'] = {}
            if change == 'extra': binding['replacements']['2'] = '0x24020002'
            if change == 'original': binding['replacements']['1'] = binding['original']
            if change == 'strategy': node['strategy'] = 'unknown'
            with tempfile.TemporaryDirectory() as tmp:
                p = Path(tmp) / 'bad.protocol'; p.write_text(json.dumps(raw))
                with self.assertRaises(ValueError): load(p)


if __name__ == '__main__': unittest.main()
