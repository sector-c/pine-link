"""Live IRX SIF request-slot regression using compiled native C and real wire codec.

Runs the exact worker-owned relay, including asynchronous server calls; this
does not assert that GT3 or PCSX2 executed these host-side fixtures.
"""
import ctypes as c
from pathlib import Path
from shutil import which
import subprocess
import tempfile
import threading
import time
import unittest

from adapters.gt3.hostfs_rpc import RpcPacket, REQUEST, RESPONSE, EVENT as EVENT_KIND
from engines.ee_rpc_relay import PFIM, PFIS, PFWE, STATUS, FRAME, REPLY

ROOT=Path(__file__).resolve().parents[1]
CB1=c.CFUNCTYPE(c.c_int,c.c_void_p)
CB2=c.CFUNCTYPE(c.c_int,c.c_void_p,c.c_void_p,c.c_uint)
EVENT_CB=c.CFUNCTYPE(c.c_int,c.c_void_p,c.c_uint32,c.c_void_p,c.c_uint)
DELAY_CB=c.CFUNCTYPE(c.c_int,c.c_int)

class IO(c.Structure):
    _fields_=[('connected',CB1),('send',CB2),('poll',CB1),
              ('receive',CB2),('event',EVENT_CB),
              ('bridge',c.c_void_p),('event_ctx',c.c_void_p)]

@unittest.skipUnless(which('clang'), 'Clang required for real compiled relay')
class OriginalSifLiveRelayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build=tempfile.TemporaryDirectory()
        out=Path(cls.build.name)/'relay.so'
        subprocess.run(['clang','-std=c11','-shared','-fPIC','-O2','-Wall',
                        '-Wextra','-Werror',
                        str(ROOT/'research/gt3/iop_gt3_rpc_wire.c'),
                        str(ROOT/'research/gt3/iop_gt3_sif_proxy.c'),
                        str(ROOT/'research/gt3/iop_live_probe/live_relay.c'),
                        '-o',str(out)],check=True)
        cls.so=out

    @classmethod
    def tearDownClass(cls):
        cls.build.cleanup()

    def setUp(self):
        # Each dlopen filename gets fresh BSS so poisoned states never reset.
        self.td=tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        fresh=Path(self.td.name)/'unique-relay.so'
        fresh.write_bytes(self.so.read_bytes())
        self.dll=c.CDLL(str(fresh))
        self.dll.gt3_live_open.argtypes=[c.POINTER(IO)]
        self.dll.gt3_live_call.argtypes=[
            c.c_uint32,c.c_uint32,c.c_void_p,c.c_uint,c.c_void_p,c.c_uint,DELAY_CB]
        self.dll.gt3_live_tick.restype=c.c_int
        self.dll.gt3_live_phase.restype=c.c_uint
        self.dll.gt3_live_fault.restype=c.c_uint
        self.connected=1
        self.outbound=[]
        self.inbound=[]
        self.events=[]
        self.auto_reply=True
        self.bad_id=False

        def send(_ctx,ptr,n):
            pkt=RpcPacket.decode(c.string_at(ptr,n))
            self.outbound.append(pkt)
            if self.auto_reply:
                payload=bytes((i%251 for i in range(REPLY))) if pkt.service==PFIS else b''
                rid=pkt.request_id+1 if self.bad_id else pkt.request_id
                self.inbound.append(RpcPacket(RESPONSE,pkt.service,rid,0,payload).encode())
            return 0
        def receive(_ctx,ptr,cap):
            if not self.inbound:return 0
            data=self.inbound.pop(0)
            if len(data)>cap:return -1
            c.memmove(ptr,data,len(data))
            return len(data)
        def event(_ctx,selector,ptr,n):
            self.events.append((selector,c.string_at(ptr,n)))
            return 0
        self.callbacks=(CB1(lambda _ctx:self.connected),CB2(send),
                        CB1(lambda _ctx:0),CB2(receive),EVENT_CB(event))
        self.ops=IO(*self.callbacks,c.c_void_p(1),None)
        self.delay=DELAY_CB(lambda _microseconds: self._delay())
        self.assertEqual(self.dll.gt3_live_open(c.byref(self.ops)),0)

    @staticmethod
    def _delay():
        time.sleep(0.0005)
        return 0

    def start_call(self,service,selector,content,cap=REPLY):
        results={}
        req=c.create_string_buffer(content) if content else None
        res=c.create_string_buffer(cap)
        def run():
            n=self.dll.gt3_live_call(service,selector,req,len(content),
                                     res,cap,self.delay)
            results['size']=n
            results['payload']=res.raw[:n] if n>=0 else None
        thread=threading.Thread(target=run,daemon=True)
        thread.start()
        return thread,results

    def drain(self,thread):
        for _ in range(5000):
            if not thread.is_alive():break
            result=self.dll.gt3_live_tick()
            if result<0:break
            time.sleep(.0002)
        thread.join(timeout=2)
        self.assertFalse(thread.is_alive(),'original SIF waiter never retired')

    def test_pfim_original_8_bytes_received_only_after_host_completion(self):
        thread,result=self.start_call(PFIM,0,b'abcdefgh')
        self.drain(thread)
        self.assertEqual(result['size'],0)
        self.assertEqual(result['payload'],b'')
        self.assertEqual(len(self.outbound),1)
        self.assertEqual(self.outbound[0].kind,REQUEST)
        self.assertEqual(self.outbound[0].service,PFIM)
        self.assertEqual(self.outbound[0].payload,b'abcdefgh')
        self.assertEqual(self.dll.gt3_live_phase(),0)

    def test_pfis_returns_exact_host_owned_992_bytes(self):
        data=bytes([0x96])*FRAME
        thread,result=self.start_call(PFIS,0x80000000,data)
        self.drain(thread)
        self.assertEqual(result['size'],REPLY)
        self.assertEqual(result['payload'],bytes(i%251 for i in range(REPLY)))
        self.assertEqual(self.outbound[0].payload,data)

    def test_host_status_bytes_deliver_verbatim_even_when_idle(self):
        content=b'PINE0001'+b'PINE0002'+bytes(48)+(
            (2).to_bytes(4,'little')+(3).to_bytes(4,'little')+bytes(4))
        self.assertEqual(len(content),76)
        self.inbound.append(RpcPacket(EVENT_KIND,PFWE,7,STATUS,content).encode())
        self.assertGreaterEqual(self.dll.gt3_live_tick(),0)
        self.assertEqual(self.events,[(STATUS,content)])
        self.assertEqual(self.dll.gt3_live_phase(),0)

    def test_second_sif_caller_cannot_replace_pending_request(self):
        self.auto_reply=False
        thread,result=self.start_call(PFIM,0,b'abcdefgh')
        for _ in range(3000):
            self.dll.gt3_live_tick()
            if self.outbound:break
            time.sleep(.0002)
        self.assertEqual(len(self.outbound),1)
        early=self.dll.gt3_live_call(PFIM,0,None,8,None,0,self.delay)
        self.assertEqual(early,-1)
        sent=self.outbound[0]
        self.inbound.append(RpcPacket(RESPONSE,PFIM,sent.request_id,0,b'').encode())
        self.drain(thread)
        self.assertEqual(result['size'],0)
        self.assertEqual(len(self.outbound),1)

    def test_wrong_request_id_poisoned_not_success(self):
        self.bad_id=True
        thread,result=self.start_call(PFIM,0,b'abcdefgh')
        self.drain(thread)
        self.assertEqual(result['size'],-1)
        self.assertGreater(self.dll.gt3_live_fault(),0)

    def test_not_connected_does_not_publish_request_or_poison_late_attach(self):
        self.connected=0
        req=c.create_string_buffer(b'abcdefgh')
        self.assertEqual(self.dll.gt3_live_call(PFIM,0,req,8,None,0,self.delay),-1)
        self.assertEqual(self.dll.gt3_live_fault(),0)
        self.connected=1
        thread,result=self.start_call(PFIM,0,b'abcdefgh')
        self.drain(thread)
        self.assertEqual(result['size'],0)

if __name__=='__main__':
    unittest.main()
