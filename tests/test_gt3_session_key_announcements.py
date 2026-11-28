"""Offline checks of the opt-in session-key hypothesis and reset boundary."""
import struct
import unittest
from engines.ee_rpc_relay import RpcBus, PFIM, MESSAGE, STATUS, RESET
from research.gt3.session_key_announcements import SessionKeyAnnouncements, OBSERVED_KEY
from research.gt3.mailbox_host import MailboxHost, EVENT, SLOT
from tests.test_gt3_mailbox_host import Fake

GUIDS=(b'PINE0001',b'PINE0002')


class KeyPolicyTests(unittest.TestCase):
    def test_exact_key_only_per_sender_per_generation(self):
        p=SessionKeyAnnouncements()
        self.assertTrue(p.forward(0,0,OBSERVED_KEY))
        self.assertFalse(p.forward(0,0,OBSERVED_KEY))
        self.assertTrue(p.forward(0,1,OBSERVED_KEY))
        self.assertFalse(p.forward(0,1,OBSERVED_KEY))
        self.assertTrue(p.forward(1,0,OBSERVED_KEY))
        self.assertEqual((p.forwarded,p.coalesced),(3,2))

    def test_changed_key_is_not_dropped(self):
        p=SessionKeyAnnouncements()
        changed=bytes.fromhex('4003000000000000')
        for data in (OBSERVED_KEY,changed,changed,OBSERVED_KEY):
            self.assertTrue(p.forward(0,0,data))
        self.assertFalse(p.forward(0,0,OBSERVED_KEY))

    def test_non_key_and_other_groups_never_dropped(self):
        p=SessionKeyAnnouncements()
        for data in (b'abcdefgh', bytes.fromhex('4102000000000000')):
            self.assertTrue(p.forward(0,0,data))
            self.assertTrue(p.forward(0,0,data))

    def test_generation_regression_and_bad_inputs(self):
        p=SessionKeyAnnouncements()
        p.forward(1,0,OBSERVED_KEY)
        with self.assertRaises(RuntimeError):
            p.forward(0,0,OBSERVED_KEY)
        for args in ((True,0,OBSERVED_KEY),(1,8,OBSERVED_KEY),(1,0,b'short')):
            with self.assertRaises(ValueError): p.forward(*args)

    def test_normal_bus_unmodified(self):
        bus=RpcBus(GUIDS)
        for i in range(2): bus.callbacks(i)
        for rid in range(1,5): bus.submit(0,rid,PFIM,0,OBSERVED_KEY)
        self.assertEqual(len(bus.completions(0)),4)
        self.assertEqual(len(bus.callbacks(1)),4)

    def test_opt_in_preserves_every_completion(self):
        policy=SessionKeyAnnouncements()
        bus=RpcBus(GUIDS,control_policy=policy)
        for i in range(2): bus.callbacks(i)
        for rid in range(1,5): bus.submit(0,rid,PFIM,0,OBSERVED_KEY)
        self.assertEqual([c.request_id for c in bus.completions(0)],[1,2,3,4])
        events=bus.callbacks(1)
        self.assertEqual(len(events),1)
        self.assertEqual(events[0].selector,MESSAGE)
        self.assertEqual(events[0].payload,struct.pack('<I',1)+OBSERVED_KEY)
        bus.submit(1,1,PFIM,0x40000000)
        self.assertEqual(bus.generation,1)
        for i in range(2): bus.callbacks(i)
        bus.submit(0,5,PFIM,0,OBSERVED_KEY)
        self.assertEqual(len(bus.callbacks(1)),1)

    def test_nonzero_control_selectors_remain_transparent(self):
        policy=SessionKeyAnnouncements()
        bus=RpcBus(GUIDS,control_policy=policy)
        for i in range(2): bus.callbacks(i)
        for rid,sel in enumerate((0,1,1,0,0x3fffffff),1):
            bus.submit(0,rid,PFIM,sel,OBSERVED_KEY)
        self.assertEqual([c.request_id for c in bus.completions(0)],list(range(1,6)))
        events=bus.callbacks(1)
        self.assertEqual(len(events),4)
        self.assertTrue(all(e.selector==MESSAGE and
                            e.payload==struct.pack('<I',1)+OBSERVED_KEY for e in events))
        self.assertEqual((policy.forwarded,policy.coalesced),(1,1))

    def test_other_selectors_do_not_replace_selector_zero_key(self):
        policy=SessionKeyAnnouncements()
        bus=RpcBus(GUIDS,control_policy=policy)
        for i in range(2): bus.callbacks(i)
        for rid,sel,data in ((1,0,OBSERVED_KEY),
                             (2,1,bytes.fromhex('4003000000000000')),
                             (3,0,OBSERVED_KEY)):
            bus.submit(0,rid,PFIM,sel,data)
        self.assertEqual(len(bus.completions(0)),3)
        self.assertEqual(len(bus.callbacks(1)),2)
        self.assertEqual(policy.coalesced,1)

    def test_refresh_is_a_real_request_not_timer_injection(self):
        now=[0.0]
        policy=SessionKeyAnnouncements(refresh_seconds=1.0,clock=lambda:now[0])
        bus=RpcBus(GUIDS,control_policy=policy,clock=lambda:now[0])
        for i in range(2): bus.callbacks(i)
        bus.submit(0,1,PFIM,0,OBSERVED_KEY)
        self.assertEqual(len(bus.callbacks(1)),1)
        now[0]=0.75
        bus.submit(0,2,PFIM,0,OBSERVED_KEY)
        self.assertEqual(len(bus.callbacks(1)),0)
        now[0]=1.0
        bus.tick()
        self.assertEqual(len(bus.callbacks(1)),0)
        bus.submit(0,3,PFIM,0,OBSERVED_KEY)
        self.assertEqual(len(bus.callbacks(1)),1)
        self.assertEqual([c.request_id for c in bus.completions(0)],[1,2,3])

    def test_refresh_is_scoped_per_peer_and_generation(self):
        now=[0.0]
        p=SessionKeyAnnouncements(refresh_seconds=1.0,clock=lambda:now[0])
        self.assertTrue(p.forward(0,0,OBSERVED_KEY))
        self.assertTrue(p.forward(0,1,OBSERVED_KEY))
        self.assertFalse(p.forward(0,0,OBSERVED_KEY))
        self.assertTrue(p.forward(1,0,OBSERVED_KEY))
        self.assertFalse(p.forward(1,0,OBSERVED_KEY))
        now[0]=1.0
        self.assertTrue(p.forward(1,0,OBSERVED_KEY))
        self.assertTrue(p.forward(1,1,OBSERVED_KEY))

    def test_refresh_validation_and_clock_regression(self):
        for value in (0,-1,True,float('nan'),float('inf'),31):
            with self.subTest(value=value),self.assertRaises(ValueError):
                SessionKeyAnnouncements(refresh_seconds=value)
        now=[1.0]
        p=SessionKeyAnnouncements(refresh_seconds=1.0,clock=lambda:now[0])
        self.assertTrue(p.forward(0,0,OBSERVED_KEY))
        now[0]=0.5
        with self.assertRaisesRegex(RuntimeError,'regressing'):
            p.forward(0,0,OBSERVED_KEY)

    def test_synthetic_echo_storm_is_bounded(self):
        p=SessionKeyAnnouncements()
        bus=RpcBus(GUIDS,control_policy=p)
        for i in range(2): bus.callbacks(i)
        for n in range(1,1001):
            for i in range(2):
                bus.submit(i,n,PFIM,0,OBSERVED_KEY)
                self.assertEqual(len(bus.completions(i)),1)
                bus.callbacks(i)
        self.assertEqual(p.forwarded,2)
        self.assertEqual(p.coalesced,1998)


class ResetBoundaryTests(unittest.TestCase):
    def test_unsent_stale_events_discarded_but_published_state_unchanged(self):
        a,b=Fake(),Fake()
        h=MailboxHost((a,b))
        a.request(0,1,0,OBSERVED_KEY)
        h.step()
        self.assertEqual(b.read(EVENT+4),STATUS)
        self.assertEqual(b.read(EVENT),1)
        self.assertEqual(len(h.events[1]),1)
        a.request(0,2,0x40000000,b'')
        h.step()
        self.assertEqual(h.stale_callbacks_discarded,1)
        self.assertEqual(b.read(EVENT),1)
        self.assertEqual(b.read(EVENT+4),STATUS)
        self.assertEqual([x.selector for x in h.events[1]],[RESET,STATUS])
        b.put(EVENT,bytes(4))
        h.step()
        self.assertEqual(b.read(EVENT+4),RESET)
        b.put(EVENT,bytes(4))
        h.step()
        self.assertEqual(b.read(EVENT+4),STATUS)

if __name__=='__main__': unittest.main()
