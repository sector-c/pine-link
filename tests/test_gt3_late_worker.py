"""Offline MIPS build verification: no emulator writes or real GT3 media."""
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from research.gt3.hook_audit import AuditRejected, _jal
from research.gt3.late_worker_plan import audited_late_entry
from research.gt3.reloc_hooks import guest_symbols
from research.gt3.build_guest import Arena, load_segment
from research.gt3.paused_pfim_bridge import PFIM_REAL_SITES
from research.gt3.full_driver_plan import integration_plan
import json

GUEST = Path(__file__).resolve().parents[1] / 'research/gt3/guest'


def build(base, temp):
    mailbox = base + 0x1000
    source = temp / 'combined.S'
    source.write_text(
        (GUEST/'native_adapter.S').read_text() + '\n' +
        (GUEST/'rpc_passthrough.inc.S').read_text() + '\n' +
        (GUEST/'late_worker_pfim.inc.S').read_text())
    obj, elf = temp/'late.o', temp/'late.elf'
    subprocess.run(
        ['clang','-target','mipsel-none-elf','-march=mips3','-mabi=32',
         '-mno-abicalls','-fno-pic','-DGT3_COOPERATIVE_STOP=1',
         f'-DMAILBOX_HI={mailbox>>16:#x}', f'-DMAILBOX_LO={mailbox&0xffff:#x}',
         '-c',str(source),'-o',str(obj)],check=True,capture_output=True)
    subprocess.run(
        ['ld.lld','-m','elf32ltsmip',f'--defsym=GUEST_BASE={base:#x}',
         '-T',str(GUEST/'native.ld'),str(obj),'-o',str(elf)],
        check=True,capture_output=True)
    return elf.read_bytes()


class LateWorkerTests(unittest.TestCase):
    def test_two_relocations_and_original_rpc_targets(self):
        with tempfile.TemporaryDirectory() as name:
            temp=Path(name)
            for base in (0x004b2c80,0x01801000):
                with self.subTest(base=hex(base)):
                    raw=build(base,temp)
                    entry=audited_late_entry(raw,base=base,mailbox=base+0x1000)
                    sy=guest_symbols(raw,required=('native_pfim_late_entry','rpc_call'))
                    self.assertEqual(entry,sy['native_pfim_late_entry'])
                    self.assertNotEqual(entry,sy['rpc_call'])
                    for site in PFIM_REAL_SITES:
                        self.assertNotEqual(_jal(entry,site),_jal(sy['rpc_call'],site))
                    self.assertLess(len(load_segment(raw,Arena(base,0x8000))[1]),0x1000)

    def test_full14_site_plan_changes_only_two_real_pfim_calls(self):
        plan=json.loads((GUEST.parent/'native-patch-plan.json').read_text())
        with tempfile.TemporaryDirectory() as name:
            base=0x004b2c80
            raw=build(base,Path(name))
            regular=integration_plan(raw,plan)
            late=integration_plan(raw,plan,worker_entry='late-pfim')
            self.assertEqual(len(late['hooks']),14)
            self.assertFalse(late['safe_to_install'])
            self.assertEqual(late['worker_entry'],'late-pfim')
            changed=[int(a['address'],16) for a,b in zip(
                regular['hooks'],late['hooks']) if a['proposed']!=b['proposed']]
            self.assertEqual(set(changed),set(PFIM_REAL_SITES))

    def test_rejects_wrong_mailbox(self):
        with tempfile.TemporaryDirectory() as name:
            base=0x004b2c80
            raw=build(base,Path(name))
            with self.assertRaisesRegex(AuditRejected,'admission gate'):
                audited_late_entry(raw,base=base,mailbox=base+0x2000)

    def test_missing_worker_helper_call_rejected(self):
        with tempfile.TemporaryDirectory() as name:
            base=0x004b2c80
            raw=build(base,Path(name))
            data=bytearray(raw)
            phoff=struct.unpack_from('<I',data,28)[0]
            segment_file=struct.unpack_from('<I',data,phoff+4)[0]
            code=load_segment(raw,Arena(base,0x8000))[1]
            late=guest_symbols(raw,required=('native_pfim_late_entry',))['native_pfim_late_entry']
            jal=_jal(0x00269c30,late).to_bytes(4,'little')
            pos=code.find(jal,late-base)
            self.assertGreaterEqual(pos,0)
            data[segment_file+pos:segment_file+pos+4]=bytes(4)
            with self.assertRaises(AuditRejected):
                audited_late_entry(bytes(data),base=base,mailbox=base+0x1000)


if __name__=='__main__': unittest.main()
