"""No live game data: host wrapper and late-worker latching failures."""
import struct
import unittest

from research.gt3.full_resident_host import (
    MemoryPeer, _LateWorkerHost, FullResidentHost, FullHostFault)
from research.gt3.mailbox_host import MailboxLayout, MAGIC
from engines.ee_rpc_relay import Callback, STATUS, MESSAGE
from research.gt3.hook_audit import AuditRejected
from tests.test_gt3_reloc_hooks import guest_elf


class FakePine:
    def __init__(self):
        self.words_ = {}
        self.written = []

    def words(self, addresses):
        return tuple(self.words_.get(a, 0) for a in addresses)

    def block(self, address, n):
        return b''.join(struct.pack('<I',v)
                        for v in self.words(range(address,address+n,4)))

    def write_words(self, items):
        for address, word in items:
            self.written.append((address,word))
            self.words_[address] = word


class LateWorkerTests(unittest.TestCase):
    def setUp(self):
        self.p1, self.p2 = FakePine(),FakePine()
        self.io1,self.io2=MemoryPeer(self.p1), MemoryPeer(self.p2)
        self.host=_LateWorkerHost((self.io1,self.io2))
        self.a=MailboxLayout(0x1802000)
        self.b=MailboxLayout(0x1812000)

    def test_prebind_both_peers_are_not_falsely_ready(self):
        self.host.verify(self.io1,self.a)
        self.host.verify(self.io2,self.b)
        self.assertFalse(self.host.ready[id(self.io1)])
        self.assertFalse(self.host.ready[id(self.io2)])

    def test_magic_then_worker_heartbeat(self):
        self.p1.words_[self.a.proof]=MAGIC
        self.p1.words_[self.a.proof+4]=2
        self.host.verify(self.io1,self.a)
        self.assertFalse(self.host.ready[id(self.io1)])
        self.p1.words_[self.a.proof+4]=1
        self.p1.words_[self.a.proof+8]=123
        self.host.verify(self.io1,self.a)
        self.assertTrue(self.host.ready[id(self.io1)])
        self.assertEqual(self.host.heartbeats[id(self.io1)],123)

    def test_callbacks_wait_for_both_workers_but_rpc_can_continue(self):
        self.assertFalse(self.host.can_publish_callback(self.io1,self.a))
        for pine,layout,io in ((self.p1,self.a,self.io1),(self.p2,self.b,self.io2)):
            pine.words_[layout.proof]=MAGIC
            pine.words_[layout.proof+4]=1
            pine.words_[layout.proof+8]=10
            self.host.verify(io,layout)
            self.assertEqual(self.host.can_publish_callback(io,layout),
                             all(self.host.ready.values()))
        self.assertTrue(self.host.can_publish_callback(self.io1,self.a))
        self.assertTrue(self.host.can_publish_callback(self.io2,self.b))

    def test_default_does_not_admit_early_topology(self):
        self.p1.words_[self.a.proof] = MAGIC
        self.p1.words_[self.a.proof+4] = 1
        self.p1.words_[self.a.proof+8] = 1
        self.host.verify(self.io1, self.a)
        self.host.events[0].append(Callback(STATUS, b'initial topology'))
        self.assertFalse(self.host.can_publish_callback(self.io1, self.a))
        with self.assertRaises(ValueError):
            _LateWorkerHost((self.io1, self.io2), early_topology_status=1)

    def test_first_ready_worker_can_receive_only_initial_topology(self):
        self.host.early_topology_status = True  # research-only opt in
        # The other peer has not yet made its first PFIM request.
        self.p1.words_[self.a.proof] = MAGIC
        self.p1.words_[self.a.proof+4] = 1
        self.p1.words_[self.a.proof+8] = 1
        self.host.verify(self.io1, self.a)
        self.assertFalse(self.host.ready[id(self.io2)])
        self.assertFalse(self.host.can_publish_callback(self.io1, self.a))
        self.host.events[0].append(Callback(STATUS, b'topology'))
        self.host.events[1].append(Callback(STATUS, b'topology'))
        self.assertTrue(self.host.can_publish_callback(self.io1, self.a))
        self.assertFalse(self.host.can_publish_callback(self.io2, self.b))
        self.host.events[0].popleft()
        self.host.events[0].append(Callback(MESSAGE, b'key'))
        self.assertFalse(self.host.can_publish_callback(self.io1, self.a))
        self.host.events[0].append(Callback(STATUS, b'topology'))
        self.assertFalse(self.host.can_publish_callback(self.io1, self.a))

    def test_host_publishes_initial_status_only_to_ready_peer(self):
        self.host.early_topology_status = True  # research-only opt in
        self.p1.words_[self.a.proof] = MAGIC
        self.p1.words_[self.a.proof+4] = 1
        self.p1.words_[self.a.proof+8] = 1
        self.host.layouts = (self.a, self.b)
        self.host.step()
        self.assertEqual(self.p1.words_.get(self.a.event), 1)
        self.assertEqual(self.p1.words_.get(self.a.event+4), STATUS)
        self.assertEqual(self.p2.words_.get(self.b.event, 0), 0)
        self.assertFalse(self.host.ready[id(self.io2)])
        # No duplicate event until the native guest retires the mailbox.
        self.host.step()
        self.assertEqual(self.p1.words_.get(self.a.event), 1)
        # Starting peer 2's actual worker permits its own queued status.
        self.p2.words_[self.b.proof] = MAGIC
        self.p2.words_[self.b.proof+4] = 1
        self.p2.words_[self.b.proof+8] = 1
        self.host.step()
        self.assertEqual(self.p2.words_.get(self.b.event), 1)
        self.assertEqual(self.p2.words_.get(self.b.event+4), STATUS)

    def test_later_generation_never_bypasses_peer_readiness(self):
        self.host.early_topology_status = True  # research-only opt in
        self.p1.words_[self.a.proof] = MAGIC
        self.p1.words_[self.a.proof+4] = 1
        self.p1.words_[self.a.proof+8] = 1
        self.host.verify(self.io1, self.a)
        self.host.events[0].append(Callback(STATUS, b'late topology'))
        self.host.bus.generation = 1
        self.assertFalse(self.host.can_publish_callback(self.io1, self.a))
        self.p2.words_[self.b.proof] = MAGIC
        self.p2.words_[self.b.proof+4] = 1
        self.p2.words_[self.b.proof+8] = 1
        self.host.verify(self.io2, self.b)
        self.assertTrue(self.host.can_publish_callback(self.io1, self.a))
        self.assertTrue(self.host.can_publish_callback(self.io2, self.b))

    def test_worker_disappearance_does_not_revert_to_prebind(self):
        self.p1.words_[self.a.proof]=MAGIC
        self.host.verify(self.io1,self.a)
        self.p1.words_[self.a.proof]=0
        with self.assertRaisesRegex(FullHostFault,'disappeared'):
            self.host.verify(self.io1,self.a)

    def test_ready_worker_cannot_be_silently_reset(self):
        self.p1.words_[self.a.proof]=MAGIC
        self.p1.words_[self.a.proof+4]=1
        self.p1.words_[self.a.proof+8]=7
        self.host.verify(self.io1,self.a)
        self.p1.words_[self.a.proof+4]=0
        with self.assertRaisesRegex(FullHostFault,'no longer ready'):
            self.host.verify(self.io1,self.a)

    def test_worker_poison_and_regressing_heartbeat(self):
        self.p1.words_[self.a.proof]=MAGIC
        self.p1.words_[self.a.proof+4]=1
        self.p1.words_[self.a.proof+8]=8
        self.host.verify(self.io1,self.a)
        self.p1.words_[self.a.proof+8]=4
        with self.assertRaisesRegex(FullHostFault,'regressed'):
            self.host.verify(self.io1,self.a)
        self.p1.words_[self.a.proof+4]=4
        with self.assertRaisesRegex(FullHostFault,'poisoned readiness'):
            self.host.verify(self.io1,self.a)


class MemoryIOTests(unittest.TestCase):
    def test_mailbox_write_is_word_aligned_and_exact(self):
        pine=FakePine()
        io=MemoryPeer(pine)
        io.write_block(0x1802000,struct.pack('<3I',3,4,5))
        self.assertEqual(io.block(0x1802000,12),struct.pack('<3I',3,4,5))
        self.assertEqual(io.read(0x1802004),4)
        with self.assertRaises(FullHostFault):
            io.write_block(0x1802000,b'\x01\x02')
        with self.assertRaises(FullHostFault):
            io.block(0x1802001,8)

    def test_without_opt_in_no_host_created(self):
        with self.assertRaisesRegex(ValueError,'disposable'):
            FullResidentHost((FakePine(),FakePine()),(b'',b''),{},explicitly_disposable=False)

    def test_malformed_guest_rejected_before_pine_writes(self):
        p1,p2=FakePine(),FakePine()
        with self.assertRaises((AuditRejected, ValueError)):
            FullResidentHost((p1,p2),(guest_elf(),guest_elf()),
                             {'changes':[]},explicitly_disposable=True)
        self.assertFalse(p1.written)
        self.assertFalse(p2.written)


if __name__=='__main__':
    unittest.main()
