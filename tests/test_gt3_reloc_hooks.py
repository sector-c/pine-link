import copy
import json
from pathlib import Path
import struct
import unittest

from research.gt3.hook_audit import AuditRejected
from research.gt3.reloc_hooks import proposed_rpc_hooks, guest_symbols, REQUIRED

PLAN = json.loads((Path(__file__).resolve().parents[1] / 'research/gt3/native-patch-plan.json').read_text())


def guest_elf(base=0x01801000, *, duplicate=False, outside=False):
    entries=list(REQUIRED)
    if duplicate:entries.append('rpc_call')
    raw=bytearray(0x380)
    raw[:6]=b'\x7fELF\x01\x01'
    struct.pack_into('<HHI',raw,16,2,8,1)
    struct.pack_into('<IIII',raw,24,base+0x20,52,0x280,0)
    struct.pack_into('<HHHHHH',raw,40,52,32,1,40,3,0)
    struct.pack_into('<8I',raw,52,1,0x80,base,base,0x40,0x40,5,64)
    names=bytearray(b'\0');syms=bytearray(b'\0'*16)
    for i,name in enumerate(entries):
        off=len(names);names.extend(name.encode()+b'\0')
        val=base+0x20 if name=='native_bind' else (base+0x28 if name=='native_worker' else base+i*8)
        if outside and name=='rpc_call':val=base+0x1000
        syms.extend(struct.pack('<IIIBBH',off,val,0,0,0,1))
    raw[0x100:0x100+len(syms)]=syms
    raw[0x200:0x200+len(names)]=names
    struct.pack_into('<10I',raw,0x280+40,0,2,0,0,0x100,len(syms),2,0,4,16)
    struct.pack_into('<10I',raw,0x280+80,0,3,0,0,0x200,len(names),0,0,1,0)
    return bytes(raw)


class RelocHooksTests(unittest.TestCase):
    def test_original_driver_scope_only(self):
        r=proposed_rpc_hooks(guest_elf(), PLAN)
        self.assertEqual(len(r['scoped_rpc_hooks']),11)
        self.assertFalse(r['safe_to_install'])
        self.assertEqual({x['symbol'] for x in r['scoped_rpc_hooks']},{'rpc_call','rpc_check'})
        self.assertTrue(all(int(x['address'],16)<0x26ed00 for x in r['scoped_rpc_hooks']))

    def test_uses_linked_symbols_not_legacy_offsets(self):
        a=proposed_rpc_hooks(guest_elf(0x01801000), PLAN)
        b=proposed_rpc_hooks(guest_elf(0x01d205c0), PLAN)
        self.assertNotEqual(a['scoped_rpc_hooks'][0]['proposed'],b['scoped_rpc_hooks'][0]['proposed'])
        self.assertNotEqual(a['guest_symbols']['native_bind'],b['guest_symbols']['native_bind'])

    def test_missing_symbol_rejected(self):
        elf=bytearray(guest_elf())
        elf[0x200+1:0x200+9]=b'unknown_'
        with self.assertRaises(AuditRejected):guest_symbols(elf)

    def test_duplicate_symbol_rejected(self):
        with self.assertRaisesRegex(AuditRejected,'duplicate'):
            guest_symbols(guest_elf(duplicate=True))

    def test_outside_code_rejected(self):
        with self.assertRaisesRegex(AuditRejected,'outside executable'):
            proposed_rpc_hooks(guest_elf(outside=True), PLAN)

    def test_invalid_elf_rejected(self):
        with self.assertRaises((AuditRejected,ValueError)):
            proposed_rpc_hooks(b'not-elf',PLAN)

    def test_tampered_original_call_target_rejected(self):
        p=copy.deepcopy(PLAN)
        p['changes'][0]['original']='0x0C0A2356'
        with self.assertRaisesRegex(AuditRejected,'original RPC call target'):
            proposed_rpc_hooks(guest_elf(),p)

    def test_incomplete_plan_rejected(self):
        p=copy.deepcopy(PLAN)
        p['changes']=[x for x in p['changes'] if x['reason']!='rpc_check']
        with self.assertRaisesRegex(AuditRejected,'11 distinct'):
            proposed_rpc_hooks(guest_elf(),p)


if __name__=='__main__':
    unittest.main()
