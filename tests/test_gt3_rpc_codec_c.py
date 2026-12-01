"""Freestanding PS2-targeted C SIF wire codec must match Python host codec."""
import ctypes
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from adapters.gt3.hostfs_rpc import RpcPacket, REQUEST, RESPONSE, EVENT
from engines.ee_rpc_relay import PFIM, PFIS, PFWE, STATUS, RESET, MESSAGE, FRAME, REPLY, selector

SOURCE = Path(__file__).resolve().parents[1]/'research/gt3/iop_gt3_rpc_wire.c'

class RpcMessage(ctypes.Structure):
    _fields_=[('kind',ctypes.c_uint32),('service',ctypes.c_uint32),
              ('request_id',ctypes.c_uint32),('selector',ctypes.c_uint32),
              ('size',ctypes.c_uint32),('payload',ctypes.c_uint8*1000)]

@unittest.skipUnless(shutil.which('clang'),'clang required')
class CompiledCCodecTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        so=Path(cls.temp.name)/'gt3codec.so'
        subprocess.run(['clang','-std=c11','-shared','-fPIC','-Wall','-Wextra','-Werror',
                        '-O2',str(SOURCE),'-o',str(so)],check=True)
        cls.lib=ctypes.CDLL(str(so))
        cls.lib.gt3_rpc_message_sizeof.restype=ctypes.c_uint
        cls.lib.gt3_rpc_decode.argtypes=[ctypes.c_void_p,ctypes.c_uint,ctypes.POINTER(RpcMessage)]
        cls.lib.gt3_rpc_decode.restype=ctypes.c_int
        cls.lib.gt3_rpc_encode.argtypes=[ctypes.POINTER(RpcMessage),ctypes.c_void_p,ctypes.c_uint]
        cls.lib.gt3_rpc_encode.restype=ctypes.c_int
    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()

    def test_original_gt3_packet_contracts_match(self):
        self.assertEqual(self.lib.gt3_rpc_message_sizeof(),ctypes.sizeof(RpcMessage))
        packets=[
            RpcPacket(REQUEST,PFIM,1,0,b'abcdefgh'),
            RpcPacket(REQUEST,PFIM,2,0xc8000000),
            RpcPacket(REQUEST,PFIS,3,selector(0,1),bytes(range(FRAME))),
            RpcPacket(REQUEST,PFIS,4,selector(1,2),bytes(range(FRAME))),
            RpcPacket(RESPONSE,PFIM,3,0),
            RpcPacket(RESPONSE,PFIS,4,0,b'q'*REPLY),
            RpcPacket(EVENT,PFWE,5,STATUS,b'x'*76),
            RpcPacket(EVENT,PFWE,6,MESSAGE,b'x'*12),
            RpcPacket(EVENT,PFWE,7,RESET),
        ]
        for src in packets:
            with self.subTest(kind=src.kind,service=hex(src.service),length=len(src.payload)):
                raw=src.encode(); output=RpcMessage()
                self.assertEqual(self.lib.gt3_rpc_decode(raw,len(raw),ctypes.byref(output)),0)
                self.assertEqual((output.kind,output.service,output.request_id,output.selector,output.size),
                                 (src.kind,src.service,src.request_id,src.selector,len(src.payload)))
                self.assertEqual(bytes(output.payload[:output.size]),src.payload)
                dest=ctypes.create_string_buffer(1024)
                n=self.lib.gt3_rpc_encode(ctypes.byref(output),dest,1024)
                self.assertEqual(dest.raw[:n],raw)

    def test_reject_partial_or_invalid_frame(self):
        packet=RpcPacket(RESPONSE,PFIS,7,0,b'x'*REPLY).encode()
        for bad in (packet[:-1], b'BAD!' + packet[4:],packet[:6]+b'\x01'+packet[7:]):
            row=RpcMessage()
            self.assertEqual(self.lib.gt3_rpc_decode(bad,len(bad),ctypes.byref(row)),-1)

    def test_bounded_output_refuses_truncation(self):
        row=RpcMessage(kind=RESPONSE,service=PFIS,request_id=8,selector=0,size=REPLY)
        data=ctypes.create_string_buffer(1024)
        self.assertEqual(self.lib.gt3_rpc_encode(ctypes.byref(row),data,1015),-1)
        self.assertEqual(self.lib.gt3_rpc_encode(ctypes.byref(row),data,1016),1016)

if __name__=='__main__':unittest.main()
