"""Offline checks of opt-in original GT3 first-PFIM/topology ordering.

The native game is not running in these tests. The guest status writes are
simulated to exercise host sequencing, not game patches or a fake live pass.
"""
import unittest
from engines.ee_rpc_relay import PFIM
from research.gt3.full_resident_host import MemoryPeer, _LateWorkerHost
from research.gt3.mailbox_host import MailboxLayout, MAGIC
from tests.test_gt3_full_resident_host import FakePine


class InitialTopologyCompletionTests(unittest.TestCase):
    def setUp(self):
        self.now = [0.0]
        self.p = [FakePine(), FakePine()]
        self.peers = tuple(MemoryPeer(p) for p in self.p)
        self.layouts = (MailboxLayout(0x1802000), MailboxLayout(0x1812000))
        self.host = _LateWorkerHost(self.peers, layouts=self.layouts,
                                    early_topology_status=True,
                                    gate_first_pfim_until_topology=True,
                                    clock=lambda: self.now[0])

    def ready(self, i):
        p, layout = self.p[i], self.layouts[i]
        p.words_[layout.proof] = MAGIC
        p.words_[layout.proof + 4] = 1
        p.words_[layout.proof + 8] = 1

    def request(self, i, rid=1):
        p, addr = self.p[i], self.layouts[i].slots[0]
        # Genuine first-PFIM shape: selector zero, eight-byte key payload.
        for off, word in ((0, 1), (4, rid), (8, 0), (12, 8),
                          (16, 0), (20, 0), (24, 0),
                          (32, 0x00000240), (36, 0)):
            p.words_[addr + off] = word

    def status(self, i):
        self.p[i].words_[0x004AB238] = 2
        self.p[i].words_[0x004AB23C] = 3

    def test_default_does_not_hold_first_reply(self):
        self.host = _LateWorkerHost(self.peers, layouts=self.layouts)
        self.ready(0)
        self.request(0)
        self.host.step()
        self.assertEqual(self.p[0].words_[self.layouts[0].slots[0]+24], 1)
        self.assertEqual(self.host.completed, 1)

    def test_first_reply_held_until_own_native_status_valid(self):
        self.ready(0)
        self.request(0)
        self.host.step()
        self.assertEqual(self.p[0].words_[self.layouts[0].slots[0]+24], 0)
        self.assertEqual(self.p[0].words_[self.layouts[0].event], 1)
        self.assertEqual(self.host.first_pfim_waits, 1)
        self.assertEqual(self.host.first_pfim_topology_ready, 0)
        self.status(0)
        self.now[0] = .02
        self.host.step()
        self.assertEqual(self.p[0].words_[self.layouts[0].slots[0]+24], 1)
        self.assertEqual(self.host.completed, 1)
        self.assertEqual(self.host.first_pfim_topology_ready, 1)
        self.assertEqual(self.host.first_pfim_timeouts, 0)
        self.assertEqual(self.host.completions_for(0), ())
        self.assertFalse(self.host.faulted)

    def test_each_peer_independent_and_second_worker_not_required(self):
        self.ready(0)
        self.request(0)
        self.host.step()
        self.assertFalse(self.host.ready[id(self.peers[1])])
        self.status(0)
        self.host.step()
        self.assertEqual(self.host.completed, 1)
        self.ready(1)
        self.request(1)
        self.host.step()
        self.assertEqual(self.p[1].words_[self.layouts[1].slots[0]+24], 0)
        self.status(1)
        self.host.step()
        self.assertEqual(self.p[1].words_[self.layouts[1].slots[0]+24], 1)
        self.assertEqual(self.host.first_pfim_topology_ready, 2)
        self.assertEqual(self.host.completed, 2)

    def test_bounded_timeout_releases_same_real_completion_without_native_write(self):
        self.ready(0)
        self.request(0)
        self.host.step()
        self.now[0] = 2.01
        self.host.step()
        self.assertEqual(self.p[0].words_[self.layouts[0].slots[0]+24], 1)
        self.assertEqual(self.host.first_pfim_timeouts, 1)
        self.assertEqual(self.host.first_pfim_topology_ready, 0)
        self.assertNotIn(0x004AB238, [a for a, _ in self.p[0].written])
        self.assertNotIn(0x004AB23C, [a for a, _ in self.p[0].written])

    def test_generation_change_with_held_reply_fails_closed(self):
        self.ready(0)
        self.request(0)
        self.host.step()
        self.host.bus.generation = 1
        with self.assertRaisesRegex(RuntimeError, 'reset while first PFIM'):
            self.host.step()
        self.assertTrue(self.host.faulted)
        self.assertEqual(self.host._first_pfim_held, {})

    def test_reject_gate_without_early_status_and_bad_type(self):
        with self.assertRaises(ValueError):
            _LateWorkerHost(self.peers, gate_first_pfim_until_topology=True)
        with self.assertRaises(ValueError):
            _LateWorkerHost(self.peers, gate_first_pfim_until_topology=1,
                            early_topology_status=True)


if __name__ == '__main__':
    unittest.main()
