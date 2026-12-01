"""Reject loader-incompatible MIPS relocation streams before live GT3 tests.

The stock PS2 IOP IRX loader consumes HI16 and the immediately following
LO16 as one pair; a standalone LO16 is ignored. Clang/LLD emit additional
LO16 uses of the same LUI, and the original DA09 packer dropped them without
fixing their addresses. The experimentally repaired packer emits R_MIPS_16
for these additional references, which the IOP loader processes directly.

This test qualifies relocation *encoding*, not full arbitrary-load-base
semantics or a successful multiplayer race.
"""
from collections import Counter
from pathlib import Path
from shutil import which
import struct
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
PROBE=ROOT/'research/gt3/iop_live_probe'


def relocation_stream(data):
    shoff=struct.unpack_from('<I',data,32)[0]
    count=struct.unpack_from('<H',data,48)[0]
    shsize=struct.unpack_from('<H',data,46)[0]
    shstridx=struct.unpack_from('<H',data,50)[0]
    assert shsize==40 and shoff+count*40<=len(data)
    rows=[struct.unpack_from('<10I',data,shoff+i*40) for i in range(count)]
    root=rows[shstridx]
    names=data[root[4]:root[4]+root[5]]
    for row in rows:
        name=names[row[0]:].split(b'\0',1)[0].decode('ascii')
        if not name.startswith('.rel.'):
            continue
        assert row[5]%8==0
        yield name,[
            struct.unpack_from('<II',data,offset)
            for offset in range(row[4],row[4]+row[5],8)
        ]


class OriginalIopRelocationTests(unittest.TestCase):
    def test_packed_irx_never_contains_ignored_standalone_lo16(self):
        if not which('clang') or not which('ld.lld'):
            self.skipTest('MIPS-I toolchain unavailable')
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/'irx'
            proc=subprocess.run(['sh',str(PROBE/'build_probe.sh'),str(dest)],
                    cwd=ROOT,capture_output=True,text=True,timeout=90)
            self.assertEqual(proc.returncode,0,proc.stderr)
            elf=(dest/'probe.elf').read_bytes()
            irx=(dest/'PDI1394.IRX').read_bytes()
            original=list(relocation_stream(elf))
            packed=list(relocation_stream(irx))
            self.assertTrue(original)
            self.assertEqual([x[0] for x in original],[x[0] for x in packed])
            repairs=0
            for (name,original_rels),(_,packed_rels) in zip(original,packed):
                self.assertEqual(len(original_rels),len(packed_rels),name)
                for i,((offset,source),(out_addr,out_info)) in enumerate(zip(original_rels,packed_rels)):
                    self.assertEqual(offset,out_addr)
                    original_type=source&255
                    actual_type=out_info&255
                    if original_type==6 and (i==0 or (original_rels[i-1][1]&255)!=5):
                        self.assertEqual(actual_type,1,
                                         'unrelocated original LO16 at '+hex(offset))
                        repairs+=1
                    else:
                        self.assertEqual(original_type,actual_type,
                                         'incorrect relocation at '+hex(offset))
                    if actual_type==5:
                        self.assertLess(i+1,len(packed_rels))
                        self.assertEqual(packed_rels[i+1][1]&255,6)
            self.assertGreater(repairs,0,'regression fixture needs reused HI16')
            import json
            meta=json.loads((dest/'pack.json').read_text())
            self.assertEqual(repairs,sum(meta['standalone_lo16_repaired'].values()))

    def test_loader_16_bit_addend_changes_without_mutating_opcode(self):
        base=0x000bff30
        original_word=0x8c214a80 # lw $at,0x4a80($at)
        adjusted=(original_word&0xffff0000)|((base+0x4a80)&0xffff)
        self.assertEqual(adjusted,0x8c2149b0)
        self.assertEqual((adjusted>>16),(original_word>>16))
        self.assertEqual((base+0x4a80)&0xffffffff,0x000c49b0)


if __name__=='__main__':
    unittest.main()
