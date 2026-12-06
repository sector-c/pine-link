import os
import struct
import unittest
from threading import Thread

from engines.system2x6_tc4 import FrameAssembler, decode_data
from .native_boundary import (inspect_elf, chain, TX_FREE, TX_QUEUE, RX_FREE, RX_BUSY, FLAGS, SOCKET)
from .socket_provider import SocketProvider, ProviderFault, Cabinet, IPS, PORT, SIZE
from .socket_caller_replay import (NativeModel, connected_pair, settle, experiment, ERR, PING, HELLO_HI, HELLO_LO, MASK)


def initialize(p,c):
    for lane in ('interface','tx','rx'):p.bind(c,lane)
    p.configure(c,IPS[c.role],'255.255.255.0',IPS[1-c.role])
    p.resolve(c,IPS[1-c.role]);h=p.create(c,0,PORT,0).result
    p.open(c,h);return h


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.time=0.0
        self.p=SocketProvider(1,capacity=2,receive_budget=1,clock=lambda:self.time)
        self.a,self.b=self.p.cabinets
        self.ha,self.hb=[initialize(self.p,c) for c in (self.a,self.b)]

    def test_opaque_copy_even_for_unrecognized_payload(self):
        data=bytearray(b'\xff'*SIZE)
        self.assertEqual(self.p.send(self.a,self.ha,IPS[1],PORT,data).result,SIZE)
        data[0]=0
        ticket=self.p.begin_receive(self.b,self.hb,SIZE)
        self.assertEqual(self.p.poll_receive(self.b,ticket).payload,b'\xff'*SIZE)

    def test_pending_rx_does_not_block_tx(self):
        ticket=self.p.begin_receive(self.a,self.ha,SIZE)
        self.assertIsNone(self.p.poll_receive(self.a,ticket))
        # A can send while A's receive remains pending. Exercise different
        # threads on the same host provider, not a simulated guest scheduler.
        outcomes=[]
        def worker(): outcomes.append(self.p.send(self.a,self.ha,IPS[1],PORT,b'A'*SIZE).result)
        t=Thread(target=worker);t.start();t.join(1)
        self.assertFalse(t.is_alive());self.assertEqual(outcomes,[SIZE])
        other=self.p.begin_receive(self.b,self.hb,SIZE)
        self.assertEqual(self.p.poll_receive(self.b,other).payload,b'A'*SIZE)
        self.p.send(self.b,self.hb,IPS[0],PORT,b'B'*SIZE)
        self.assertEqual(self.p.poll_receive(self.a,ticket).payload,b'B'*SIZE)

    def test_no_replay_and_ticket_is_role_bound(self):
        a=self.p.begin_receive(self.a,self.ha,SIZE);b=self.p.begin_receive(self.b,self.hb,SIZE)
        with self.assertRaisesRegex(ProviderFault,'ticket'):self.p.poll_receive(self.b,a)
        self.p.send(self.a,self.ha,IPS[1],PORT,b'X'*SIZE)
        self.p.poll_receive(self.b,b)
        with self.assertRaisesRegex(ProviderFault,'ticket'):self.p.poll_receive(self.b,b)
        self.assertIsNone(self.p.poll_receive(self.a,a))

    def test_expiry_invalidates_pair_not_native_timeout_result(self):
        a=self.p.begin_receive(self.a,self.ha,SIZE)
        self.time=1.0
        with self.assertRaisesRegex(ProviderFault,'timeout ABI'):self.p.poll_receive(self.a,a)
        with self.assertRaises(ProviderFault):self.p.send(self.b,self.hb,IPS[0],PORT,b'X'*SIZE)

    def test_queue_full_faults_without_replay(self):
        for _ in range(2):self.p.send(self.a,self.ha,IPS[1],PORT,b'X'*SIZE)
        with self.assertRaisesRegex(ProviderFault,'queue exhausted'):self.p.send(self.a,self.ha,IPS[1],PORT,b'Y'*SIZE)
        self.assertEqual(self.p.sent,[2,0]);self.assertEqual(self.p.received,[0,0])

    def test_close_reopen_does_not_reuse_handle_or_requests(self):
        old=self.p.begin_receive(self.a,self.ha,SIZE)
        other=self.p.begin_receive(self.b,self.hb,SIZE)
        self.p.send(self.b,self.hb,IPS[0],PORT,b'X'*SIZE)
        self.p.close(self.a,self.ha)
        h=initialize(self.p,self.a);self.assertNotEqual(h,self.ha)
        new=self.p.begin_receive(self.a,h,SIZE)
        with self.assertRaisesRegex(ProviderFault,'ticket'):self.p.poll_receive(self.a,old)
        with self.assertRaisesRegex(ProviderFault,'ticket'):self.p.poll_receive(self.b,other)
        self.assertIsNone(self.p.poll_receive(self.a,new))

    def test_initial_send_before_peer_open_is_counted(self):
        p=SocketProvider(2);a,b=p.cabinets;h=initialize(p,a)
        self.assertEqual(p.send(a,h,IPS[1],PORT,b'Q'*SIZE).result,SIZE)
        hb=initialize(p,b)
        self.assertEqual(p.dropped_before_open,[1,0])
        self.assertIsNone(p.poll_receive(b,p.begin_receive(b,hb,SIZE)))

    def test_foreign_generation_and_bad_configuration(self):
        with self.assertRaisesRegex(ProviderFault,'foreign'):self.p.bind(Cabinet(0,1),'tx')
        p=SocketProvider(2);a=p.cabinets[0];p.bind(a,'interface')
        with self.assertRaisesRegex(ProviderFault,'configuration'):p.configure(a,IPS[1],'255.255.255.0',IPS[0])

    def test_wrong_size_wrong_destination_and_overlapping_receive(self):
        for action in ('size','destination','overlap'):
            p=SocketProvider(2);a,b=p.cabinets;h=initialize(p,a);initialize(p,b)
            with self.subTest(action=action),self.assertRaises(ProviderFault):
                if action=='size':p.send(a,h,IPS[1],PORT,b'x')
                elif action=='destination':p.send(a,h,IPS[0],PORT,b'x'*SIZE)
                else:p.begin_receive(a,h,SIZE);p.begin_receive(a,h,SIZE)

    def test_open_requires_interface_resolution_and_create(self):
        p=SocketProvider(2);a=p.cabinets[0]
        with self.assertRaisesRegex(ProviderFault,'out of order'):p.create(a,0,PORT,0)


@unittest.skipUnless(os.environ.get('TC4LOAD_ELF'),'local original ELF required')
class NativeCallerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.elf=inspect_elf(os.environ['TC4LOAD_ELF'])

    def test_cold_flags_do_not_create_socket(self):
        m=NativeModel(self.elf,SocketProvider(1),0,100);m.open()
        self.assertEqual(m.mem[SOCKET],MASK);self.assertEqual(m.mem[FLAGS],0x410)
        self.assertEqual(m.calls,[])

    def test_interface_events_then_native_open(self):
        m=NativeModel(self.elf,SocketProvider(1),0,100);m.prepare()
        self.assertEqual(m.mem[FLAGS],0x419);self.assertEqual(m.mem[SOCKET],MASK)
        m.open();self.assertEqual(m.mem[FLAGS],0x429);self.assertGreater(m.mem[SOCKET],0)
        self.assertEqual(len(chain(m.mem,TX_QUEUE)),1)
        self.assertEqual(struct.unpack_from('<7I',m.get(m.mem[TX_QUEUE],SIZE))[:6],(64,1,1,100,64,0))
        m.audit()

    def test_failed_resolve_create_open_do_not_publish(self):
        for fail in ('resolve','create','open'):
            m=NativeModel(self.elf,SocketProvider(1),0,100);m.prepare();setattr(m,'fail_'+fail,True)
            with self.subTest(fail=fail):
                m.open();self.assertEqual(m.mem[SOCKET],MASK);self.assertEqual(m.mem[FLAGS],0x419)
                self.assertEqual(m.mem[TX_QUEUE],0);m.audit()
                if fail=='open':self.assertIn(('open','0x2d8e38',0),m.calls)

    def test_native_hello_ack_timestamps_and_state(self):
        p,a,b=connected_pair(self.elf)
        for m in (a,b):
            self.assertEqual(m.state(),3)
            self.assertEqual((m.mem[HELLO_HI],m.mem[HELLO_LO]),(1,200));m.audit()
        self.assertEqual(b.mem[0xc20fb0],1)

    def test_full_replay(self):
        r=experiment(self.elf,240)
        self.assertEqual(r['native_link_states'],[3,3]);self.assertEqual(r['native_tx_free'],[60,60])
        self.assertEqual(r['native_rx_accounted'],[60,60]);self.assertEqual(r['native_errors'],[0,0]);self.assertEqual(r['ping_watchdog_after_reply'],0)
        self.assertGreaterEqual(min(r['datagrams_sent']),240)

    def test_multi_block_transport_preserves_bytes_and_native_queue(self):
        p,a,b=connected_pair(self.elf)
        settle(a,b)
        chunks=(bytes(range(252))*4,b'last')
        a.enqueue_data(77,chunks[0],1);a.enqueue_data(77,chunks[1],0x10002)
        a.send();b.receive();a.send();b.receive()
        self.assertEqual(len(chain(b.mem,0xc20fec)),2)
        ass=FrameAssembler();self.assertIsNone(ass.push(b.consume()));self.assertEqual(ass.push(b.consume()),(77,b''.join(chunks)))
        a.audit();b.audit()

    def test_native_rx_suspends_and_resumes_across_tx(self):
        p,a,b=connected_pair(self.elf);settle(a,b)
        # The native receive thread has taken an RX block and unlocked the
        # pool. Its actual caller remains suspended at RecvFrom, with its
        # own stack, while the main thread executes the native send path.
        self.assertFalse(a.receive());cpu=a.rx_cpu;busy=a.mem[RX_BUSY]
        self.assertFalse(a.pool_locked);self.assertNotEqual(busy,0)
        self.assertFalse(a.receive());self.assertIs(a.rx_cpu,cpu)
        self.assertEqual(a.mem[RX_BUSY],busy)
        a.enqueue_data(1,b'left');a.send();self.assertTrue(b.receive())
        self.assertEqual(decode_data(b.consume()).payload,b'left')
        self.assertIs(a.rx_cpu,cpu);self.assertEqual(a.mem[RX_BUSY],busy)
        b.enqueue_data(2,b'right');b.send();self.assertTrue(a.receive())
        self.assertIsNone(a.rx_cpu);self.assertEqual(a.mem[RX_BUSY],0)
        self.assertEqual(decode_data(a.consume()).payload,b'right');a.audit();b.audit()

    def test_native_timer_schedules_keepalive_and_retry(self):
        p,a,b=connected_pair(self.elf);settle(a,b)
        a.mem[PING]=59;a.watchdog();self.assertFalse(a.mem[TX_QUEUE])
        self.assertEqual(a.mem[PING],60)
        a.watchdog();self.assertTrue(a.mem[FLAGS]&0x100)
        self.assertEqual(struct.unpack_from('<I',a.get(a.mem[TX_QUEUE],SIZE),4)[0],7)
        a.send();b.receive();b.send();a.receive();self.assertEqual(a.mem[PING],0)
        # Start the next loss episode at the native counter threshold, not
        # by setting the connected bit. Original code queues a new HELLO.
        a.mem[PING]=120;a.watchdog();self.assertEqual(a.state(),2)
        b.tick=300
        a.send();b.receive();b.send();a.receive();a.send();b.receive()
        self.assertEqual(a.state(),3);self.assertEqual(b.state(),3)
        self.assertEqual(a.mem[HELLO_LO],300);a.audit();b.audit()

    def test_native_hello_retry_after_initial_udp_drop(self):
        p=SocketProvider(1);a=NativeModel(self.elf,p,0,100);b=NativeModel(self.elf,p,1,200)
        a.prepare();a.open();a.send();self.assertEqual(p.dropped_before_open,[1,0])
        self.assertEqual(a.state(),2)
        a.mem[0xc20fb8]=119;a.watchdog();self.assertTrue(a.mem[TX_QUEUE])
        b.prepare();b.open();a.send();b.send();a.receive();b.receive()
        a.send();b.receive();settle(a,b)
        self.assertEqual(a.state(),3);self.assertEqual(b.state(),3)

    def test_native_negative_500_is_error_not_idle(self):
        p,a,b=connected_pair(self.elf);a.receive_override=-500
        a.receive();self.assertEqual(a.mem[ERR]&4,4);self.assertEqual(a.mem[0xc20fac],MASK-499)
        a.audit()

    def test_native_watchdog_disconnects_and_queues_hello(self):
        p,a,b=connected_pair(self.elf)
        a.mem[PING]=120;a.watchdog()
        self.assertEqual(a.mem[FLAGS]&0x40,0);self.assertEqual(a.state(),2)
        self.assertEqual(a.mem[PING],0);self.assertEqual(len(chain(a.mem,TX_QUEUE)),1)
        a.audit()

if __name__=='__main__':unittest.main()
