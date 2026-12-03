"""GT3 original AI control-source byte: exclusively synthetic tests."""
import os
from pathlib import Path
import struct
import unittest
from types import SimpleNamespace

from research.gt3.native_race_ai_takeover import (
    AITakeoverRejected,inspect_local_player,enable_owned_cohort_ai,
    ACTIVE_GAME_OBJECT,REQUESTED_GAME_OBJECT,CAR_BOX_GLOBAL,COURSE_GLOBAL,
    BOXES_OFFSET,COURSE_OFFSET,CAR_ZERO_OFFSET,
    DYNAMIC_STATE_OFFSET,DRIVER_OFFSET,CTRL_MODE_OFFSET)


class FakePine:
    def __init__(self, base):
        self.mem={}
        self.dc=base
        self.boxes=base+BOXES_OFFSET
        self.course=base+0x18000
        self.org=base+0x19000
        self.race=base+0x1A000
        self.car=base+CAR_ZERO_OFFSET
        self.addr=self.car+DYNAMIC_STATE_OFFSET+DRIVER_OFFSET
        self.mem.update({
            ACTIVE_GAME_OBJECT:self.race,REQUESTED_GAME_OBJECT:self.race,
            CAR_BOX_GLOBAL:self.boxes,COURSE_GLOBAL:self.course,
            self.race:0x00333b18,self.dc+COURSE_OFFSET:self.course,
            self.car:self.org,self.car+4:self.dc,
            self.org+0x3c:self.race,self.race+4:self.org,self.race+8:self.dc,
            self.addr&~3:0, self.car+DYNAMIC_STATE_OFFSET+CTRL_MODE_OFFSET:0})
        self.calls=[]
    def words(self, addresses):return tuple(self.mem.get(a,0) for a in addresses)
    def call(self,cmd):
        op,addr,v=struct.unpack('<BIB',cmd)
        self.calls.append((op,addr,v))
        if op!=4 or addr!=self.addr:raise AssertionError('wrong write opcode/address')
        a=addr&~3
        self.mem[a]=(self.mem[a]&~(255<<((addr&3)*8)))|(v<<((addr&3)*8))
        return b''

class AITakeoverTests(unittest.TestCase):
    def setUp(self):
        self.p=[FakePine(0x00800000+i*0x100000) for i in (0,1)]
        self.proc=[SimpleNamespace(pid=100+i) for i in (0,1)]
        self.owner=lambda p,process:None
        self.kw=dict(explicitly_disposable=True,both_race_scenes_verified=True,
                     installed_statuses=(2,2),workers_ready=(True,True),
                     owner=self.owner,sleep=lambda s:None)
    def enable(self,**kw):return enable_owned_cohort_ai(self.p,self.proc,**(self.kw|kw))
    def test_complete_two_guest_ai_switch_writes_only_driver_bytes(self):
        result=self.enable()
        self.assertEqual(result['control_source'],1)
        for p in self.p:
            self.assertEqual(p.calls,[(4,p.addr,1)])
            self.assertEqual(p.mem[p.addr&~3],0x100)
        self.assertFalse(result['production_ready'] or result['results_verified'])
    def test_repeated_installation_is_idempotent(self):
        self.enable()
        self.enable()
        self.assertTrue(all(len(p.calls)==1 for p in self.p))
    def test_not_in_race_refuses_any_write(self):
        with self.assertRaises(AITakeoverRejected):self.enable(both_race_scenes_verified=False)
        self.assertFalse(any(p.calls for p in self.p))
    def test_installation_status_required(self):
        with self.assertRaises(AITakeoverRejected):self.enable(installed_statuses=(2,0))
        self.assertFalse(any(p.calls for p in self.p))
    def test_original_org_and_conductor_chain_required(self):
        invalids=[(ACTIVE_GAME_OBJECT,0),(REQUESTED_GAME_OBJECT,0),
                  (CAR_BOX_GLOBAL,0),(COURSE_GLOBAL,0),
                  (self.p[1].race,0),(self.p[1].car+4,0),
                  (self.p[1].org+0x3c,0),(self.p[1].race+8,0),
                  (self.p[1].dc+COURSE_OFFSET,0)]
        for addr,bad in invalids:
            with self.subTest(addr=hex(addr)):
                self.p=[FakePine(0x00800000+i*0x100000) for i in (0,1)]
                self.p[1].mem[addr]=bad
                with self.assertRaises(AITakeoverRejected):self.enable()
                self.assertFalse(any(p.calls for p in self.p))
    def test_not_player_and_nonpad_modes_rejected(self):
        for word in (1,0x200,0x10000,0x10200):
            with self.subTest(word=hex(word)):
                self.p=[FakePine(0x00800000+i*0x100000) for i in (0,1)]
                self.p[1].mem[self.p[1].addr&~3]=word
                if word==0x100:
                    continue
                with self.assertRaises(AITakeoverRejected):self.enable()
                self.assertFalse(any(p.calls for p in self.p))
    def test_stale_observation_refuses_without_writes(self):
        p=self.p[1]; original=p.words; calls=[0]
        def changed(addrs):
            calls[0]+=1
            if calls[0]==7:p.mem[p.org+0x3c]=0
            return original(addrs)
        p.words=changed
        with self.assertRaises(AITakeoverRejected):self.enable()
        self.assertFalse(any(x.calls for x in self.p))
    def test_single_byte_does_not_overwrite_siblings(self):
        for p in self.p:p.mem[p.addr&~3]=0xAA000000
        self.enable()
        for p in self.p:self.assertEqual(p.mem[p.addr&~3],0xAA000100)
    def test_race_objects_can_reside_above_native_allocator_limit(self):
        self.p=[FakePine(0x01fc0000),FakePine(0x01fd0000)]
        self.enable()
        self.assertTrue(all(p.mem[p.addr&~3]==0x100 for p in self.p))
    def test_core_original_machine_words(self):
        source=os.environ.get('GT3_ORIGINAL_CORE_DECODED')
        if not source:self.skipTest('private original decoded CORE not available')
        data=Path(source).read_bytes()
        self.assertEqual(struct.unpack_from('<I',data,0x001E3C08-0x100000)[0],0x820203E9)
        self.assertEqual(struct.unpack_from('<I',data,0x001F2B68-0x100000)[0],0x240316DC)
        self.assertEqual(struct.unpack_from('<I',data,0x001F2B70-0x100000)[0],0x244200C8)

if __name__=='__main__':unittest.main()
