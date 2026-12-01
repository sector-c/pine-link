# SPDX-License-Identifier: GPL-3.0-only
"""Host-compiled *same C source* RPC callback tests, not emulator execution.

Cross-compilation checks instruction-set correctness; native ctypes tests
independently check the C handler's byte-level semantics and default fail-closed
behavior. No PINE connection is opened and no guest executable is patched.
"""
import ctypes
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools.build_iop_rpc_bridge import SOURCE


class Mailbox(ctypes.Structure):
    _fields_ = (
        [(name, ctypes.c_uint32) for name in
         ('magic', 'version', 'generation', 'token', 'tx_head', 'tx_tail',
          'rx_head', 'rx_tail', 'faults')] +
        [('reserved', ctypes.c_uint32 * 7),
         ('tx_data', ctypes.c_uint8 * 256),
         ('rx_data', ctypes.c_uint8 * 256)]
    )


@unittest.skipUnless(shutil.which('clang'), 'host C compiler unavailable')
class HostBridgeCallbacks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='pine-iop-rpc-host-')
        cls.addClassCleanup(cls.temp.cleanup)
        libpath = Path(cls.temp.name) / 'bridge.so'
        cmd = ['clang', '-shared', '-fPIC', '-O2', '-Wall', '-Wextra', '-Werror',
               '-o', str(libpath), str(SOURCE)]
        x = subprocess.run(cmd, capture_output=True, text=True)
        if x.returncode:
            raise RuntimeError(f'failed to compile test C: {x.stderr}')
        cls.dll = ctypes.CDLL(str(libpath))
        for sym in ('pine_init_rw_rpc', 'pine_tx_rpc', 'pine_rx_rpc'):
            fn = getattr(cls.dll, sym)
            fn.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
            fn.restype = ctypes.c_void_p

    def setUp(self):
        self.m = Mailbox()
        self.m.magic = 0x44524950
        self.m.version = 1
        self.m.generation = 0x1234
        self.m.token = 0x9876
        ctypes.c_void_p.in_dll(self.dll, 'pine_mailbox_ptr').value = ctypes.addressof(self.m)
        ctypes.c_uint32.in_dll(self.dll, 'pine_expected_generation').value = 0x1234
        ctypes.c_uint32.in_dll(self.dll, 'pine_expected_token').value = 0x9876
        self.addCleanup(lambda: setattr(ctypes.c_void_p.in_dll(self.dll, 'pine_mailbox_ptr'), 'value', None))

    def test_init_rw_sends_original_init_plus_enq_and_returns_null(self):
        self.assertIsNone(self.dll.pine_init_rw_rpc(0, None, 0))
        self.assertEqual(self.m.tx_head, 10)
        self.assertEqual(bytes(self.m.tx_data[:10]), bytes.fromhex('02071000000031032505'))
        self.assertEqual(self.m.faults, 0)

    def test_original_tx_and_rx_callback_contract(self):
        request = ctypes.create_string_buffer(bytes.fromhex('0206800000000385'))
        self.assertEqual(self.dll.pine_tx_rpc(0, request, 8), ctypes.addressof(request))
        self.assertEqual(bytes(self.m.tx_data[:8]), bytes.fromhex('0206800000000385'))
        reply = bytes.fromhex('06020610a1303303b7')
        for i, value in enumerate(reply):
            self.m.rx_data[i] = value
        self.m.rx_head = len(reply)
        buf = ctypes.create_string_buffer(64)
        self.assertEqual(self.dll.pine_rx_rpc(0, buf, 256), ctypes.addressof(buf))
        self.assertEqual(buf.raw[:len(reply)+1], bytes((len(reply),)) + reply)
        self.assertEqual(self.m.rx_tail, len(reply))
        self.assertEqual(self.m.faults, 0)

    def test_bad_token_disables_init_and_rx(self):
        ctypes.c_uint32.in_dll(self.dll, 'pine_expected_token').value = 1
        self.dll.pine_init_rw_rpc(0, None, 0)
        self.assertEqual(self.m.tx_head, 0)
        reply = ctypes.create_string_buffer(16)
        self.assertEqual(self.dll.pine_rx_rpc(0, reply, 16), ctypes.addressof(reply))
        self.assertEqual(reply.raw[0], 0)
        self.assertEqual(self.m.rx_tail, 0)

    def test_full_queue_refuses_init_without_partial_payload(self):
        self.m.tx_head = 253
        self.assertIsNone(self.dll.pine_init_rw_rpc(0, None, 0))
        self.assertEqual(self.m.tx_head, 253)
        self.assertEqual(self.m.faults & 1, 1)
        self.assertEqual(bytes(self.m.tx_data[:10]), bytes(10))

    def test_rx_256_bytes_is_split_255_plus_one(self):
        for i in range(256):
            self.m.rx_data[i] = i
        self.m.rx_head = 256
        first = ctypes.create_string_buffer(260)
        self.dll.pine_rx_rpc(0, first, 256)
        self.assertEqual(first.raw[:256], bytes((255,)) + bytes(range(255)))
        self.assertEqual(self.m.rx_tail, 255)
        second = ctypes.create_string_buffer(260)
        self.dll.pine_rx_rpc(0, second, 256)
        self.assertEqual(second.raw[:2], b'\x01\xff')
        self.assertEqual(self.m.rx_tail, 256)


if __name__ == '__main__':
    unittest.main()
