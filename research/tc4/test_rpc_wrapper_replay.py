"""Hash-pinned native EE marshalling tests; no live guest operations."""
import os
import unittest
from .native_boundary import inspect_elf, chain, TX_FREE, RX_FREE, RX_BUSY
from .rpc_wrapper_replay import (RpcNativeModel, connected, experiment, pack, ADDR,
    CONTEXTS, SP_IFACE, FLAGS, SOCKET, MASK, ERR, PING, IPS, PORT, SIZE, SocketProvider)
from engines.system2x6_tc4 import decode_data


@unittest.skipUnless(os.environ.get('TC4LOAD_ELF'),'locally supplied TC4LOAD required')
class WrapperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.elf=inspect_elf(os.environ['TC4LOAD_ELF'])

    def vm(self):return RpcNativeModel(self.elf,SocketProvider(1),0,100)

    def test_real_event_dispatch_and_ready(self):
        v=self.vm();v.prepare()
        self.assertEqual(v.event_dispatches,['event1','event3'])
        self.assertEqual(v.mem[FLAGS],0x419)
        self.assertEqual(v.get(0xc20ec0,16),ADDR[0])
        self.assertEqual(v.cstr(0xc20ed0),IPS[0])
        self.assertEqual([(r.op,r.send_size,r.receive_size) for r in v.rpc_log],[(35,0,64),(35,0,64),(9,64,64),(7,64,128)])

    def test_failed_info_does_not_set_ready(self):
        v=self.vm();v.bad_info=True;v.prepare()
        self.assertFalse(v.mem[FLAGS]&8);self.assertEqual(v.get(0xc20ec0,16),bytes(16))
        v.open();self.assertEqual(v.mem[SOCKET],MASK)
        self.assertNotIn(1,[r.op for r in v.rpc_log])

    def test_event_rpc_error_goes_to_native_recovery_branch(self):
        v=self.vm();v.rpc_failure=35;v.events=[3]
        self.assertEqual(v.poll_event(),'rpc-error');self.assertFalse(v.mem[FLAGS]&8)
        self.assertEqual(v.events,[3]);self.assertEqual(v.mem[SOCKET],MASK)

    def test_unknown_event_outside_table_is_ignored(self):
        v=self.vm();v.events=[11]
        self.assertIsNone(v.poll_event());self.assertEqual(v.mem[FLAGS],0x410)

    def test_native_open_and_resolution_envelopes(self):
        v=self.vm();v.prepare();v.open()
        self.assertEqual(v.mem[SOCKET],1);self.assertEqual(v.get(0xc20f1c,16),ADDR[1])
        self.assertEqual([(r.op,r.send_size,r.receive_size) for r in v.rpc_log[-3:]],[(6,64,64),(1,128,64),(2,64,64)])
        self.assertEqual(v.rpc_log[-1].request,pack(1,MASK))

    def test_failed_resolve_create_or_open_never_publishes_socket(self):
        for flag in ('fail_resolve','fail_create','fail_open'):
            with self.subTest(flag=flag):
                v=self.vm();v.prepare();setattr(v,flag,True);v.open()
                self.assertEqual(v.mem[SOCKET],MASK);self.assertFalse(v.mem[FLAGS]&0x20)

    def test_failed_open_invokes_original_close_wrapper(self):
        v=self.vm();v.prepare();v.fail_open=True;v.open()
        self.assertEqual([r.op for r in v.rpc_log[-3:]],[1,2,3])
        self.assertEqual(v.rpc_log[-1].request,pack(1,MASK))
        self.assertEqual(v.mem[SOCKET],MASK)
        self.assertEqual(v.provider._handles,[None,None])

    def test_rpc_failure_distinct_from_native_result(self):
        v=self.vm();v.prepare();v.rpc_failure=6;v.open()
        self.assertEqual(v.mem[SOCKET],MASK);self.assertFalse(v.mem[FLAGS]&0x20)
        self.assertEqual(v.calls[-1][-1],-0x21e)

    def test_native_buffer_size_guard_prevents_service_call(self):
        v=self.vm();v.prepare();ctx,_=CONTEXTS['tx'];v.mem[ctx+0x30]=32
        v.open();self.assertEqual(v.mem[SOCKET],MASK)
        self.assertNotIn(6,[r.op for r in v.rpc_log]);self.assertEqual(v.calls[-1][-1],-0x21e)

    def test_pending_receive_does_not_block_same_cabinet_transmit(self):
        p,a,b=connected(self.elf)
        self.assertFalse(a.receive());pending=a.rx_cpu;busy=a.mem[RX_BUSY]
        a.enqueue_data(9,b'a');a.send();self.assertTrue(b.receive())
        self.assertEqual(decode_data(b.consume()).payload,b'a');self.assertIs(a.rx_cpu,pending)
        self.assertEqual(a.mem[RX_BUSY],busy)
        b.enqueue_data(10,b'b');b.send();self.assertTrue(a.receive())
        self.assertEqual(decode_data(a.consume()).payload,b'b');self.assertIsNone(a.rx_cpu)
        a.audit();b.audit()
        tx=[r for r in a.rpc_log if r.op==14][-1];rx=[r for r in a.rpc_log if r.op==13][-1]
        self.assertEqual((tx.send_size,tx.receive_size,rx.send_size,rx.receive_size),(1152,64,64,1152))

    def test_negative_receive_result_uses_native_error_path(self):
        p,a,b=connected(self.elf);a.receive_override=-500
        self.assertTrue(a.receive());self.assertEqual(a.mem[ERR]&4,4);a.audit()

    def test_multi_block_byte_preservation(self):
        from engines.system2x6_tc4 import FrameAssembler
        p,a,b=connected(self.elf);assembler=FrameAssembler()
        for flags,payload in ((1,b'A'*0x3f0),(0x10002,b'B'*37)):
            a.enqueue_data(100,payload,flags);a.send();self.assertTrue(b.receive());result=assembler.push(b.consume())
        self.assertEqual(result,(100,b'A'*0x3f0+b'B'*37))

    def test_endurance_through_actual_wrapper_boundaries(self):
        result=experiment(self.elf,80)
        self.assertEqual(result['native_link_states'],[3,3]);self.assertEqual(result['native_errors'],[0,0])
        self.assertEqual(result['native_tx_free'],[60,60]);self.assertEqual(result['native_rx_free'],[59,59])
        self.assertEqual(result['native_rx_busy'],[1,1]);self.assertIsNone(result['provider_failure'])
