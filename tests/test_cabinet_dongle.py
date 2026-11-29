"""Synthetic dongle fixtures; not native gameplay or proprietary game data."""
import hashlib
import struct
import unittest
from unittest.mock import patch

import cabinet_prepare as cp
import cabinet_launch as cl
import cabinet_migrate as cm
import cobra_dongle as cd
import cobra_sram as cs
from tests import test_cabinet_prepare as fixtures


def card(elf, stride=528):
    # Deliberately noncontiguous FAT chain, root spans two clusters.
    raw = bytearray(16*1024)
    raw[:len(cd.MAGIC)] = cd.MAGIC
    struct.pack_into('<HH', raw, 0x28, 512, 2)
    struct.pack_into('<IIII', raw, 0x30, 16, 4, 12, 0)
    struct.pack_into('<I', raw, 0x50, 1)
    struct.pack_into('<I', raw, 1024, 2)
    fat = {0: 0x80000003, 3: cd.END, 1: 0x80000005, 5: cd.END}
    for index, value in fat.items():
        struct.pack_into('<I', raw, 2048+4*index, value)
    def entry(cluster, offset, name, size, first, mode):
        pos = (4+cluster)*1024+offset
        struct.pack_into('<H', raw, pos, mode)
        struct.pack_into('<I', raw, pos+4, size)
        struct.pack_into('<I', raw, pos+16, first)
        raw[pos+64:pos+64+len(name)] = name
    entry(0, 0, b'.', 3, 0, 0x8020)
    entry(0, 512, b'..', 0, 0, 0x8020)
    entry(3, 0, b'CBRLOAD', len(elf), 1, 0x8010)
    raw[5*1024:6*1024] = elf[:1024]
    raw[9*1024:9*1024+len(elf)-1024] = elf[1024:]
    return b''.join(raw[i:i+512]+bytes(stride-512) for i in range(0,len(raw),512))


class TestDongle(unittest.TestCase):
    setUp = fixtures.TestCabinetPrepare.setUp

    def setup_card(self):
        table = struct.pack('<256H', *self.table)
        self.elves = {r: bytes(r, 'ascii')+bytes(1020)+table for r in ('jp','ex')}
        self.addCleanup(patch.stopall)
        patch.dict(cs.ELFS, {r:(hashlib.sha256(e).hexdigest(),1022) for r,e in self.elves.items()}, clear=True).start()
        patch.object(cs,'TABLE_SHA256',hashlib.sha256(table).hexdigest()).start()
        self.elf.unlink()

    def test_both_revisions_and_page_formats(self):
        self.setup_card()
        for revision, elf in self.elves.items():
            for stride in (512,528):
                self.assertEqual(cd.dongle_table(card(elf,stride)),(revision,self.table))
                with self.assertRaisesRegex(ValueError,'revision differs'):
                    cd.dongle_table(card(elf,stride),'jp' if revision=='ex' else 'ex')

    def test_invalid_chain_and_unknown_executable(self):
        self.setup_card()
        raw=bytearray(card(self.elves['ex'],512))
        struct.pack_into('<I',raw,2048+4,0x80000001)
        with self.assertRaisesRegex(ValueError,'overlapping FAT'):
            cd.dongle_table(raw)
        wrong=bytearray(self.elves['ex']); wrong[-1]^=1
        with self.assertRaisesRegex(ValueError,'unrecognized'):
            cd.dongle_table(card(wrong))
        with self.assertRaises(ValueError):
            cd.dongle_table(b'bad')

    def test_checksum_table_digest_still_required(self):
        self.setup_card()
        with patch.object(cs,'TABLE_SHA256','0'*64):
            with self.assertRaisesRegex(ValueError,'lookup table mismatch'):
                cd.dongle_table(card(self.elves['jp']))

    def test_prepare_reopen_migrate_without_elf(self):
        self.setup_card()
        (self.cards/'original.ps2').write_bytes(card(self.elves['ex']))
        # Two independently calibrated fixtures: only selector/checksum may change.
        other=self.game/'second';other.mkdir()
        for name in ('boot.elf','cbr1-ha.chd'):
            (other/name).write_bytes((self.game/name).read_bytes())
        manifest=other/'NM00021.acgame'
        manifest.write_text(self.manifest.read_text().replace('mediasrc=cbr1-ha.chd','mediasrc=../cbr1-ha.chd'))
        image=bytearray(self.sram.read_bytes())
        for base in cs.RECORDS:
            image[base+0x200]=71
            struct.pack_into('<H',image,base+cs.CHECKSUM_OFFSET,cs.checksum(image[base:base+cs.CHECKSUM_OFFSET],self.table))
        (other/'sram.bin').write_bytes(image)
        before={p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        report,files,sources=cp.build_plan(self.exes,self.manifest,None,'auto',self.output,manifest_pcb2=manifest)
        self.assertEqual(report['revision'],'ex')
        cp.provision(self.output,report,files,sources)
        for pcb, original in enumerate((self.sram.read_bytes(),bytes(image)),1):
            generated=(self.output/f'pine_cabinet_pcb{pcb}/pine_game/pine_sram_pcb{pcb}.bin').read_bytes()
            self.assertEqual(cs.inspect(generated,self.table),pcb)
            allowed={base+offset for base in cs.RECORDS for offset in (cs.ROLE_OFFSET,cs.CHECKSUM_OFFSET,cs.CHECKSUM_OFFSET+1)}
            self.assertTrue({i for i,(a,b) in enumerate(zip(original,generated)) if a!=b} <= allowed)
        self.assertEqual({p:p.read_bytes() for p in before},before)
        for _ in range(2):
            self.assertEqual(cl.launch_plans(self.output)[0],'ex')
        destination=self.root/'pine_migrated'
        cm.migrate(self.output,destination,media=self.chd,confirmed=True)
        self.assertEqual(cl.launch_plans(destination)[0],'ex')
        bad=destination/'pine_cabinet_pcb2/pine_game/pine_sram_pcb2.bin'
        damaged=bytearray(bad.read_bytes());damaged[0x200]^=1;bad.write_bytes(damaged)
        with self.assertRaisesRegex(ValueError,'checksum'):
            cl.launch_plans(destination)

    def test_mixed_revisions_rejected_before_copy(self):
        self.setup_card()
        (self.cards/'original.ps2').write_bytes(card(self.elves['ex']))
        (self.cards/'other.ps2').write_bytes(card(self.elves['jp']))
        other=self.game/'other.acgame'
        other.write_text(self.manifest.read_text().replace('original.ps2','other.ps2'))
        with self.assertRaisesRegex(ValueError,'revision differs'):
            cp.build_plan(self.exes,self.manifest,None,'auto',self.output,manifest_pcb2=other)
        self.assertFalse(self.output.exists())

    def test_jp_reopen_and_dongle_tampering(self):
        self.setup_card()
        (self.cards/'original.ps2').write_bytes(card(self.elves['jp']))
        report,files,sources=cp.build_plan(self.exes,self.manifest,None,'auto',self.output)
        self.assertEqual(report['revision'],'jp')
        cp.provision(self.output,report,files,sources)
        for _ in range(2):
            self.assertEqual(cl.launch_plans(self.output)[0],'jp')
        target=self.output/'pine_cabinet_pcb2/memcards/pine_dongle_pcb2.ps2'
        target.write_bytes(card(self.elves['ex']))
        with self.assertRaisesRegex(ValueError,'revision differs'):
            cl.launch_plans(self.output)
