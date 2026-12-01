"""Safety-relevant native patch acceptance and refusal checks only."""
import struct
import unittest
from types import SimpleNamespace
from research.gt3.pnach_vsync_activation import render_vsync_activation,ActivationRejected
from research.gt3.observe_stock import SIGNATURES, WATCHES
from research.gt3.native_boundary import _CONTEXT, _FIELDS, _ORIGINAL_PFWE, _PFWE

class ActivationTests(unittest.TestCase):
    def setUp(self):
        base=0x00afc440
        code=bytearray(2736)
        for off in range(0,len(code),4):struct.pack_into('<I',code,off,(off+0x1000)|0x3c000000)
        original={0x00800000+4*i:i+2 for i in range(11)}
        replacements={a:v+100 for a,v in original.items()}
        hooks=[(0x00120000+i*4,0x11000000+i,0x22000000+i) for i in range(14)]
        self.plan=SimpleNamespace(allocation=SimpleNamespace(base=base,original=original,replacements=replacements),code=bytes(code),hooks=hooks)
        self.watches=(0,9753904,0,0,0)

    def render(self):return render_vsync_activation(self.plan,watches=self.watches)

    def initial_ram(self,patch):
        d={}
        for row in patch.text.splitlines()[1:]:
            _,_,s,typ,value=row.split(',');addr=int(s,16);v=int(value,16)
            if addr >> 28 != 0xd:break
            pa=addr & 0x0fffffff;wa=pa & ~3
            if pa&2:d[wa]=(d.get(wa,0)&0xffff)|((v&0xffff)<<16)
            else:d[wa]=(d.get(wa,0)&0xffff0000)|(v&0xffff)
        return d

    def apply(self,patch,ram):
        ops=[(int(x.split(',')[2],16),int(x.split(',')[4],16)) for x in patch.text.splitlines()[1:]]
        i=0
        while i<len(ops):
            addr,v=ops[i];a=addr & 0x0fffffff
            if addr>>28==0xd:
                existing=ram.get(a&~3,0);half=(existing>>(16 if a&2 else 0))&0xffff
                if half != (v&0xffff):i += (v>>24)+1;continue
            elif addr>>28==2:ram[a]=v
            else:raise AssertionError('bad patch opcode')
            i+=1

    def test_native_activation_and_repeat_one_shot(self):
        p=self.render();mem=self.initial_ram(p)
        self.assertEqual(p.hook_count,14);self.assertLessEqual(p.conditions+15,255)
        self.assertEqual(p.marker,0x00afd438)
        self.assertEqual(mem[self.plan.allocation.base+0xffc],5)
        self.apply(p,mem)
        self.assertEqual(mem[p.marker],1)
        self.assertTrue(all(mem[a]==v for a,v in [(x,z) for x,_,z in self.plan.hooks]))
        old=dict(mem);self.apply(p,mem);self.assertEqual(mem,old)

    def test_guest_original_handler_changed_refuses_every_hook(self):
        p=self.render();mem=self.initial_ram(p)
        mem[_CONTEXT+_FIELDS['server_handler']]=0x00261000
        before=dict(mem);self.apply(p,mem);self.assertEqual(mem,before)

    def test_incomplete_stage_refuses_every_hook(self):
        p=self.render();mem=self.initial_ram(p)
        mem[self.plan.allocation.base+0xffc]=2
        before=dict(mem);self.apply(p,mem);self.assertEqual(mem,before)

    def test_heap_changed_refuses_every_hook(self):
        p=self.render();mem=self.initial_ram(p)
        a=next(iter(self.plan.allocation.replacements))
        mem[a]^=0x100
        before=dict(mem);self.apply(p,mem);self.assertEqual(mem,before)

    def test_executable_changed_refuses_every_hook(self):
        p=self.render();mem=self.initial_ram(p)
        mem[self.plan.allocation.base+0x200]^=1
        before=dict(mem);self.apply(p,mem);self.assertEqual(mem,before)

    def test_reject_bad_profile(self):
        with self.assertRaises(ActivationRejected):render_vsync_activation(self.plan,watches=(1,9753904,0,0,0))
        with self.assertRaises(ActivationRejected):render_vsync_activation(self.plan,watches=self.watches,stage_count=4)
        self.plan.code=self.plan.code[:-4]
        with self.assertRaises(ActivationRejected):self.render()

if __name__=='__main__':unittest.main()
