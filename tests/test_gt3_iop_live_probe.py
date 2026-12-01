"""Research-only GT3 replacement IRX smoke/build checks; no PCSX2 required."""
from pathlib import Path
from shutil import which
import struct
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
PROBE=ROOT/'research/gt3/iop_live_probe'

class IopLiveProbeTests(unittest.TestCase):
    def test_original_gt3_sif_endpoints_and_packet_size(self):
        src=(PROBE/'probe.c').read_text()
        for exact in ('0x4D494650','0x53494650','0x45574650',
                      'sceSifSetRpcQueue','sceSifRegisterRpc',
                      'sceSifRpcLoop','sceSifCallRpc(&ee_pfwe,(int)selector,0',
                      'sizeof(G3Status)==76'):
            with self.subTest(symbol=exact):
                self.assertIn(exact,src)

    def test_stack_owned_host_status_does_not_fabricate_peers(self):
        src=(PROBE/'probe.c').read_text()
        self.assertIn('G3Status stack_status',src)
        self.assertIn('bytes[i]=i<count?slot->payload[i]:0',src)
        self.assertNotIn('static G3Status native_status',src)
        self.assertNotIn('node_count=1;',src)
        self.assertNotIn('node_count=2;',src)
        self.assertIn('gt3_live_call(G3_PFIM',src)
        self.assertIn('gt3_live_call(G3_PFIS',src)
        self.assertIn('sceSifRegisterRpc(&s1',src)
        self.assertIn('thread_pfwe',src)
        self.assertIn('#define PFWE_DEPTH 64u',src)
        self.assertIn('pfwe_tail=tail+1;',src)
        self.assertIn('pfwe_head=head+1;',src)
        self.assertIn('pfwe_overflow++',src)
        self.assertIn('slot->selector=selector;',src)
        self.assertIn('slot->payload[i]=payload[i]',src)
        self.assertNotIn('pfwe_phase!=0 || callback_failure',src)
        self.assertIn('PINEGT3.DBG',src)
        self.assertEqual(src.count('sceSifRpcLoop('),1)  # imported, explicit bounded polling
        self.assertIn('int tid=GetThreadId();',src)
        self.assertNotIn('int tid=(int)created_pfis_tid;',src)
        self.assertIn('sceSifGetNextRequest(&q1)',src)
        self.assertIn('sceSifExecRequest(req)',src)
        self.assertIn('sceSifRegisterRpc(&s0',src)
        self.assertIn('sceSifRegisterRpc(&s1',src)
        self.assertIn('pfim_storage[64+63]',src)
        self.assertIn('pfis_storage[1024+63]',src)
        self.assertIn('queue_polls[1]++',src)
        self.assertNotIn('thread_pfim(void* unused)',src)

    def test_no_ee_executable_patch_or_unowned_emulator_control(self):
        src='\n'.join((PROBE/f).read_text() for f in ('probe.c','imports.S'))
        for forbidden in ('vtlb_ramWrite','pnach','OpenProcess'):
            self.assertNotIn(forbidden,src)

    def test_build_produces_actual_mips_iop_irx_format(self):
        if not which('clang') or not which('ld.lld'):
            self.skipTest('MIPS clang and ld.lld build tools absent')
        with tempfile.TemporaryDirectory() as work:
            output=Path(work)/'disposable'
            proc=subprocess.run(['sh',str(PROBE/'build_probe.sh'),str(output)],
                                cwd=ROOT,capture_output=True,text=True,timeout=90)
            self.assertEqual(proc.returncode,0,proc.stderr)
            data=(output/'PDI1394.IRX').read_bytes()
            self.assertEqual(data[:4],b'\x7fELF')
            self.assertEqual(data[4:6],b'\x01\x01')
            self.assertEqual(struct.unpack_from('<HH',data,16),(0xff80,8))
            self.assertIn(b'pdi1394\0',data)
            self.assertIn(struct.pack('<I',0x41c00000),data)
            self.assertLess(len(data),65536)
            self.assertIn('sif_proxy.o',(PROBE/'build_probe.sh').read_text())
            self.assertIn('rpc_wire.o',(PROBE/'build_probe.sh').read_text())
            self.assertIn('live_relay.o',(PROBE/'build_probe.sh').read_text())
            self.assertTrue((output/'pack.json').is_file())
            self.assertIn('research test-only',(PROBE/'build_probe.sh').read_text().lower())

    def test_builder_never_overwrites_existing_output(self):
        if not which('clang') or not which('ld.lld'):
            self.skipTest('toolchain absent')
        with tempfile.TemporaryDirectory() as work:
            dest=Path(work)/'existing';dest.mkdir()
            marker=dest/'keep';marker.write_bytes(b'preserve')
            result=subprocess.run(['sh',str(PROBE/'build_probe.sh'),str(dest)],
                                  cwd=ROOT,capture_output=True,text=True,timeout=10)
            self.assertNotEqual(result.returncode,0)
            self.assertEqual(marker.read_bytes(),b'preserve')

if __name__=='__main__':
    unittest.main()
