"""Run original C++ shim against Python bridge and a fake serial responder."""
import os
import shutil
import select
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from loco.pty_bridge import LoCoPTYBridge

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(sys.platform=='linux' and shutil.which('g++'), 'requires Linux and g++')
class NativeTransportTests(unittest.TestCase):
    def test_compiled_emulator_shim_to_reader(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp)/'shim_test'
            subprocess.run(['g++','-std=c++17','-Wall','-Wextra','-Werror','-pthread',
                            '-I'+str(ROOT/'emulator/tests/stubs'), '-I'+str(ROOT/'emulator'),
                            str(ROOT/'emulator/tests/test_loco_device_client.cpp'),'-o',str(exe)],
                           check=True, timeout=30, capture_output=True)
            with LoCoPTYBridge() as bridge:
                with subprocess.Popen([str(exe),str(bridge.socket_path)],
                                      stdout=subprocess.PIPE,stderr=subprocess.PIPE) as client:
                    reader = os.open(bridge.slave_path, os.O_RDWR|os.O_NOCTTY|os.O_NONBLOCK)
                    try:
                        data=bytearray()
                        for _ in range(30):
                            ready,_,_ = select.select([reader],[],[],.1)
                            if ready:
                                data.extend(os.read(reader,64))
                                if len(data)>=9:break
                        self.assertEqual(bytes(data),bytes.fromhex('02 07 10 00 00 00 31 03 25'))
                        self.assertEqual(os.write(reader,b'\x06'),1)
                        out,err=client.communicate(timeout=5)
                        self.assertEqual(client.returncode,0,err.decode())
                        self.assertIn(b'PASS native shim',out)
                    finally:
                        os.close(reader)

if __name__=='__main__':unittest.main()
