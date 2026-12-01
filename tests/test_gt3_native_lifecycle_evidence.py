"""Real collector, independent offline candidate, synthetic transport only."""
import shutil
import unittest

from hub.gt3_native_lifecycle import NativeLifecycleDriver
from research.gt3.build_guest import Arena
from research.gt3.mailbox_host import MAGIC
from research.gt3.native_lifecycle_evidence import NativeEvidenceCollector
from research.gt3.native_session_lifecycle import LifecycleLost, NativeSessionContinuity
from research.gt3.native_boundary import _CONTEXT, _FIELDS
import tests.test_hub_gt3_native_lifecycle as hub_fixture


@unittest.skipUnless(shutil.which('clang') and shutil.which('ld.lld'), 'MIPS build tools required')
class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.guard = NativeSessionContinuity(pid=1,starttime=2,inode=3,
                    generation=0x8c21f539,handler=0x9338d0)
        self.arena = Arena(0x933580,0x8000)
        self.collector = NativeEvidenceCollector(self.guard,self.arena,0x4b2c80)
        self.memory = dict(self.collector._static)
        self.active = (self.guard.handler,MAGIC,1,7,0,1,21,self.guard.generation,1,0,0,0,0)
        self.memory.update(zip(self.collector._runtime,self.active))
        self.read_sizes = []

    def read(self, addresses):
        self.read_sizes.append(len(addresses))
        return tuple(self.memory[a] for a in addresses)

    def test_active_and_read_budget(self):
        evidence = self.collector(self.read)
        row = self.guard.observe(evidence)
        self.assertEqual(row.phase,'active')
        self.assertFalse(row.write_authorized)
        self.assertLessEqual(max(self.read_sizes),128)
        self.assertEqual(len(self.collector._static),1028)
        self.assertEqual(sum(self.read_sizes),2*1028+26)

    def test_prelink_then_active(self):
        self.memory.update(zip(self.collector._runtime,(0x26e5c0,)+(0,)*12))
        self.assertEqual(self.guard.observe(self.collector(self.read)).phase,'installed-prelink')
        self.memory.update(zip(self.collector._runtime,self.active))
        self.assertEqual(self.guard.observe(self.collector(self.read)).phase,'active')

    def test_static_loss_including_tail_not_just_prefix(self):
        for addr in (0x26c3ac,0x26ea00,self.arena.base-8,
                     self.arena.base+3952-4,self.arena.mailbox+0xb40,
                     _CONTEXT+_FIELDS['server_id']):
            with self.subTest(addr=hex(addr)):
                before = self.memory[addr]
                self.memory[addr] ^= 1
                with self.assertRaisesRegex(LifecycleLost,'differs'):
                    self.collector(self.read)
                self.memory[addr] = before

    def test_worker_invalid_or_stopping(self):
        for ix,v in ((1,0),(2,2),(4,1),(5,2),(7,0),(8,0),(10,123),(11,4),(12,7)):
            with self.subTest(ix=ix):
                addr=self.collector._runtime[ix]
                old=self.memory[addr]
                self.memory[addr]=v
                with self.assertRaises(LifecycleLost):
                    self.collector(self.read)
                self.memory[addr]=old

    def test_double_read_catches_static_loss_after_runtime(self):
        def read(addresses):
            result=self.read(addresses)
            if addresses==self.collector._runtime:
                self.memory[self.arena.base+32]=0xffffffff
            return result
        with self.assertRaisesRegex(LifecycleLost,'differs'):
            self.collector(read)

    def test_intrasample_heartbeat_and_ack_regressions(self):
        for ix in (3,9):
            with self.subTest(ix=ix):
                rows=list(self.active)
                rows[9]=2;rows[10]=self.guard.generation
                self.memory.update(zip(self.collector._runtime,rows))
                def read(addresses):
                    result=self.read(addresses)
                    if addresses==self.collector._runtime:
                        self.memory[addresses[ix]]-=1
                    return result
                with self.assertRaisesRegex(LifecycleLost,'counters'):
                    self.collector(read)

    def test_invalid_response_and_guard_pairing(self):
        with self.assertRaisesRegex(LifecycleLost,'malformed'):
            self.collector(lambda _: ())
        other=NativeSessionContinuity(pid=1,starttime=2,inode=3,
                   generation=self.guard.generation,handler=self.guard.handler)
        with self.assertRaisesRegex(ValueError,'same pinned guard'):
            NativeLifecycleDriver(other,self.collector)


# Reuse the real hub fixture without importing its TestCase into discovery.
@unittest.skipUnless(shutil.which('clang') and shutil.which('ld.lld'), 'MIPS build tools required')
class CollectorHubTests(unittest.TestCase):
    def test_live_reader_path_with_synthetic_memory_loss(self):
        # This fixture exercises pinned PINE word reads through HubManager;
        # it does not represent a real emulator.
        fixture=hub_fixture.NativeLifecycleHubTests('test_same_process_reset_discards_old_observation_and_lease')
        fixture.setUp()
        try:
            collector=NativeEvidenceCollector(fixture.driver.guard,Arena(0x933580,0x8000),0x4b2c80)
            fixture.driver.sampler=collector
            memory=dict(collector._static)
            memory.update(zip(collector._runtime,(fixture.driver.guard.handler,MAGIC,1,7,0,1,21,
                          fixture.driver.guard.generation,1,0,0,0,0)))
            fixture.client.words=lambda addresses: tuple(memory[a] for a in addresses)
            sid=fixture.start(); fixture.tick()
            self.assertEqual(fixture.driver.latest.phase,'active')
            memory[collector.arena.base]^=1
            fixture.tick(.2)
            fixture.assert_released(sid)
        finally:
            fixture.doCleanups()
