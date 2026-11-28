"""Offline machine-code validation of 11 reversible, original-SIF GT3 landings."""
import copy
import json
from pathlib import Path
import struct
import unittest

from research.gt3.hook_audit import AuditRejected
from research.gt3.sif_passthrough import EXPECTED_NAMES, SITES, manifest

PLAN=json.loads((Path(__file__).resolve().parents[1]/'research/gt3/native-patch-plan.json').read_text())


def synthetic_elf(base=0x01801000, mutate=None, omitted=None):
    raw=bytearray(0x900)
    raw[:6]=b'\x7fELF\x01\x01'
    struct.pack_into('<HHI',raw,16,2,8,1)
    struct.pack_into('<II',raw,24,base,52)
    struct.pack_into('<I',raw,32,0x800)
    struct.pack_into('<HHHHHH',raw,40,52,32,1,40,3,0)
    struct.pack_into('<8I',raw,52,1,0x80,base,base,0x400,0x400,5,64)
    names=bytearray(b'\0')
    syms=bytearray(16)
    mb=base+0x1000
    for i,(address,_,target) in enumerate(SITES):
        name=EXPECTED_NAMES[i]
        off=i*32
        instr=[0x3c0c0000 | (mb>>16)]
        if mb&0xffff:instr.append(0x358c0000 | (mb&0xffff))
        counter=0xb90+4*i
        instr.extend((0x8d8d0000|counter,0x25ad0001,
                      0xad8d0000|counter,0x08000000 | ((target>>2)&0x3ffffff),0))
        for j,word in enumerate(instr):
            struct.pack_into('<I',raw,0x80+off+j*4,word)
        if name==omitted:
            continue
        noff=len(names)
        names.extend(name.encode()+b'\0')
        syms.extend(struct.pack('<IIIBBH',noff,base+off,0,0,0,1))
    if mutate is not None:
        offset=0x80+32*mutate+4*4
        struct.pack_into('<I',raw,offset,0)
    raw[0x500:0x500+len(names)]=names
    raw[0x700:0x700+len(syms)]=syms
    struct.pack_into('<10I',raw,0x800+40,0,2,0,0,0x700,len(syms),2,0,4,16)
    struct.pack_into('<10I',raw,0x800+80,0,3,0,0,0x500,len(names),0,0,1,0)
    return bytes(raw)


class SifPassThroughTests(unittest.TestCase):
    def test_exact_eleven_scoped_original_sif_sites(self):
        output=manifest(synthetic_elf(),PLAN)
        self.assertEqual(output['driver_sites_verified'],11)
        self.assertTrue(output['original_sif_preserved'])
        self.assertFalse(output['safe_for_production'])
        self.assertFalse(output['live_write_approved'])
        self.assertEqual(len(set(x['counter'] for x in output['hooks'])),11)
        self.assertEqual(sum(x['reason']=='rpc_call' for x in output['hooks']),7)
        self.assertEqual(sum(x['reason']=='rpc_check' for x in output['hooks']),4)

    def test_relocation_changes_landings_not_original_calls(self):
        a=manifest(synthetic_elf(0x01801000),PLAN)
        b=manifest(synthetic_elf(0x01d205c0),PLAN)
        self.assertNotEqual(a['hooks'][0]['proposed'],b['hooks'][0]['proposed'])
        self.assertEqual([x['original'] for x in a['hooks']],
                         [x['original'] for x in b['hooks']])

    def test_original_signature_change_rejected(self):
        p=copy.deepcopy(PLAN)
        next(x for x in p['changes'] if x['reason']=='rpc_call')['original']='0x00000000'
        with self.assertRaisesRegex(AuditRejected,'original SIF target mismatch'):
            manifest(synthetic_elf(),p)

    def test_machine_code_change_rejected(self):
        with self.assertRaisesRegex(AuditRejected,'machine code mismatch'):
            manifest(synthetic_elf(mutate=3),PLAN)

    def test_missing_landing_symbol_rejected(self):
        with self.assertRaisesRegex(AuditRejected,'missing guest symbols'):
            manifest(synthetic_elf(omitted=EXPECTED_NAMES[1]),PLAN)

    def test_missing_original_call_site_rejected(self):
        p=copy.deepcopy(PLAN)
        p['changes']=[x for x in p['changes'] if x['address']!='0x0026EA00']
        with self.assertRaisesRegex(AuditRejected,'wrong set'):
            manifest(synthetic_elf(),p)


if __name__=='__main__':
    unittest.main()
