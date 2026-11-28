import struct
import unittest

from research.gt3.build_guest import Arena, load_segment
from research.gt3.paused_sif_transaction import (
    HookFault, HookState, PausedSifTransaction, IDENTITY)
from research.gt3.sif_passthrough import manifest
from tests.test_gt3_sif_passthrough import PLAN, synthetic_elf


class FakePine:
    def __init__(self, raw, base):
        self.base = base
        self.state = (IDENTITY, 1)
        self.raw = raw
        self.mem = {}
        self.writes = []
        self.fail_mid_write = False
        code = load_segment(raw, Arena(base, 0x8000))[1]
        for i, (v,) in enumerate(struct.iter_unpack('<I', code)):
            self.mem[base+4*i] = v
        self.mem.update({
            base-16:base-0x30, base-12:base+0x8010,
            base-8:0xffffffff, base-4:0xffffffff,
        })
        for h in manifest(raw, PLAN)['hooks']:
            self.mem[int(h['address'],16)] = int(h['original'],16)
            self.mem[int(h['counter'],16)] = 0

    def info(self):
        return self.state

    def words(self, addresses):
        return tuple(self.mem.get(x,0) for x in addresses)

    def block(self, addr, n):
        return b''.join(struct.pack('<I',self.mem.get(addr+i,0))
                        for i in range(0,n,4))

    def write_words(self, pairs):
        for i,(addr,word) in enumerate(pairs):
            self.writes.append((addr,word))
            self.mem[addr] = word
            if self.fail_mid_write and i == 3:
                self.fail_mid_write = False
                raise OSError('partial PINE write')


class PausedSifGuardTests(unittest.TestCase):
    def setUp(self):
        self.base=0x01801000
        self.raw=synthetic_elf(self.base)
        self.fake=FakePine(self.raw,self.base)
        self.t=PausedSifTransaction(self.fake,self.raw,PLAN,
                                    allow_disposable_writes=True)

    def test_requires_explicit_live_write_permission(self):
        with self.assertRaisesRegex(ValueError,'approval required'):
            PausedSifTransaction(self.fake,self.raw,PLAN)

    def test_native_header_code_and_original_all_gate_install(self):
        proof=self.t.preflight()
        self.assertEqual(proof['original_words'],11)
        self.assertFalse(proof['native_free_allowed'])
        self.assertEqual(self.fake.writes,[])

    def test_one_install_and_exact_restore(self):
        r=self.t.install()
        self.assertEqual(self.t.state,HookState.INSTALLED)
        self.assertEqual(r['installed'],11)
        self.assertFalse(r['cache_coherent'])
        self.assertEqual(len(self.fake.writes),11)
        self.assertEqual(self.t.counters(),(0,)*11)
        with self.assertRaisesRegex(HookFault,'preflight only'):
            self.t.install()
        restored=self.t.restore()
        self.assertEqual(self.t.state,HookState.RESTORED)
        self.assertEqual(restored['original_words_restored'],11)
        self.assertFalse(restored['native_free_allowed'])
        self.assertEqual(len(self.fake.writes),22)
        with self.assertRaises(HookFault):
            self.t.restore()

    def test_real_counter_can_be_observed_without_game_writes(self):
        self.t.install()
        self.fake.mem[self.t.hooks[0][3]]=1
        self.fake.mem[self.t.hooks[7][3]]=4
        n=len(self.fake.writes)
        self.assertEqual((self.t.counters()[0],self.t.counters()[7]),(1,4))
        self.assertEqual(len(self.fake.writes),n)

    def test_wrong_revision_does_not_write(self):
        self.fake.state=(('pbpx-95503','badbadbad','1.10'),1)
        with self.assertRaisesRegex(HookFault,'wrong GT3'):
            self.t.install()
        self.assertFalse(self.fake.writes)

    def test_unpaused_state_does_not_write(self):
        self.fake.state=(IDENTITY,0)
        with self.assertRaisesRegex(HookFault,'not paused'):
            self.t.install()
        self.assertFalse(self.fake.writes)

    def test_unowned_header_refused(self):
        self.fake.mem[self.base-8]=0
        with self.assertRaisesRegex(HookFault,'native-owned'):
            self.t.install()
        self.assertFalse(self.fake.writes)

    def test_code_change_refused(self):
        self.fake.mem[self.base]=0
        with self.assertRaisesRegex(HookFault,'code not loaded'):
            self.t.install()
        self.assertFalse(self.fake.writes)

    def test_stale_counter_refused(self):
        self.fake.mem[self.t.hooks[3][3]]=1
        with self.assertRaisesRegex(HookFault,'stale'):
            self.t.install()
        self.assertFalse(self.fake.writes)

    def test_wrong_original_instruction_refused(self):
        self.fake.mem[self.t.hooks[3][0]]=0x12345678
        with self.assertRaisesRegex(HookFault,'call-site'):
            self.t.install()
        self.assertFalse(self.fake.writes)

    def test_partial_pine_write_faults_even_if_rollback_readback_matches(self):
        self.fake.fail_mid_write=True
        with self.assertRaisesRegex(OSError,'partial PINE'):
            self.t.install()
        self.assertEqual(self.t.state,HookState.FAULTED)
        self.assertTrue(len(self.fake.writes)>11)
        self.assertEqual(self.fake.words([h[0] for h in self.t.hooks]),
                         tuple(h[1] for h in self.t.hooks))
        with self.assertRaises(HookFault):
            self.t.install()

    def test_refuse_restore_after_unknown_guest_site_change(self):
        self.t.install()
        self.fake.mem[self.t.hooks[0][0]]=0x12345678
        before=len(self.fake.writes)
        with self.assertRaisesRegex(HookFault,'call-site'):
            self.t.restore()
        self.assertEqual(self.t.state,HookState.FAULTED)
        self.assertEqual(len(self.fake.writes),before)

    def test_refuse_restoration_while_vm_running(self):
        self.t.install()
        self.fake.state=(IDENTITY,0)
        with self.assertRaisesRegex(HookFault,'not paused'):
            self.t.restore()
        self.assertEqual(self.t.state,HookState.FAULTED)

    def test_no_unsupported_extra_hook_can_pass_manifest(self):
        wrong=dict(PLAN)
        wrong['changes']=[*PLAN['changes'],{
            'reason':'rpc_call','address':'0x00271000',
            'original':'0x0C0A22DA','replacement':'0'}]
        with self.assertRaisesRegex(ValueError,'wrong set'):
            PausedSifTransaction(self.fake,self.raw,wrong,allow_disposable_writes=True)


if __name__=='__main__':
    unittest.main()
