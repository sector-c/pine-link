"""Synthetic-only resident PFIM host tests; no emulator connections."""
import unittest

from research.gt3.persistent_pfim_host import ResidentPfimHost, ResidentFault, State
from research.gt3.sif_passthrough import SITES

MAILBOX = 0x0098ff00
HOOKS = tuple((a, 0x0c130000 + i) for i, (a, _, _) in enumerate(SITES))


class Guest:
    def __init__(self, mb=MAILBOX):
        self.mb = mb
        self.mem = {a:w for a, w in HOOKS}
        self.mem.update({mb+i*4:0 for i in range(8)})
        self.ident = ('pbpx-95503','8aa991b0','1.10')
        self.status = 1
        self.writes = []
        self.fail_write = False

    def info(self):
        return self.ident, self.status

    def words(self, addrs):
        return tuple(self.mem.get(a, 0) for a in addrs)

    def write_words(self, items):
        for a, v in items:
            if self.fail_write:
                raise OSError('PINE uncertain send')
            self.writes.append((a, v))
            self.mem[a] = v

    def publish(self, rid, selector=0, payload=(0x240, 0)):
        for i,v in enumerate((1, rid, selector, len(payload)*4, 0, 0, 0, 0)):
            self.mem[self.mb+i*4] = v
        for i,v in enumerate(payload):
            self.mem[self.mb+32+i*4] = v

    def retire(self):
        self.mem[self.mb] = 0

    def poison(self):
        self.mem[self.mb] = 4


def service(a,b):
    return ResidentPfimHost(((a,a.mb),(b,b.mb)),
                             verified_hooks=(HOOKS,HOOKS))


class ResidentHostTests(unittest.TestCase):
    def setUp(self):
        self.a,self.b = Guest(),Guest()
        self.host=service(self.a,self.b)
        self.host.attach()
        self.a.status=self.b.status=0

    def test_two_vms_with_identical_virtual_mailbox_addresses(self):
        self.a.publish(1)
        self.b.publish(1, 0x40000000, ())
        self.assertEqual(self.host.poll(),2)
        self.assertEqual(self.a.words((self.a.mb+24,)),(1,))
        self.assertEqual(self.b.words((self.b.mb+24,)),(1,))
        self.assertEqual([a for a,_ in self.a.writes],
                         [self.a.mb+20,self.a.mb+24])
        self.assertEqual([a for a,_ in self.b.writes],
                         [self.b.mb+20,self.b.mb+24])
        self.assertFalse(self.host.status()['multiplayer_confirmed'])
        self.assertFalse(self.host.status()['native_free_authorized'])

    def test_repeated_sync_and_abandoned_nowait(self):
        self.a.publish(1);self.host.poll()
        self.a.retire();self.host.poll()
        self.a.publish(2,0x40000000,());self.host.poll()
        self.assertEqual(self.a.words((self.a.mb,)),(1,))
        self.host.poll()
        self.a.publish(3);self.host.poll()
        self.assertEqual([e['request_id'] for e in self.host.events
                          if e['peer']==0],[1,2,3])

    def test_state_last_publication_window_is_not_lost_request(self):
        self.a.mem[self.a.mb+4]=1
        self.a.mem[self.a.mb+8]=0
        self.a.mem[self.a.mb+12]=8
        self.a.mem[self.a.mb+32]=0x240
        self.a.mem[self.a.mb+36]=0
        self.assertEqual(self.host.poll(),0)
        self.assertEqual(self.host.state,State.RUNNING)
        self.assertFalse(self.a.writes)
        self.a.mem[self.a.mb]=1
        self.assertEqual(self.host.poll(),1)
        self.assertEqual(self.a.mem[self.a.mb+24],1)

    def test_idle_request_id_skip_still_faults(self):
        self.a.mem[self.a.mb+4]=2
        with self.assertRaisesRegex(ResidentFault,'skipped'):
            self.host.poll()
        self.assertFalse(self.a.writes)

    def test_poison_second_guest_blocks_first(self):
        self.a.publish(1);self.b.poison()
        with self.assertRaisesRegex(ResidentFault,'poisoned'):
            self.host.poll()
        self.assertEqual(self.host.state,State.FAULTED)
        self.assertFalse(self.a.writes)
        self.b.retire()
        with self.assertRaises(ResidentFault):self.host.poll()

    def test_untraced_control_payload_rejected_without_publication(self):
        self.a.publish(1, payload=(0, 0))
        with self.assertRaisesRegex(ResidentFault,'unqualified real PFIM control payload'):
            self.host.poll()
        self.assertEqual(self.host.state,State.FAULTED)
        self.assertFalse(self.a.writes)
        self.assertFalse(self.b.writes)

    def test_unknown_selector_rejected(self):
        self.a.publish(1,0xc0000000,())
        with self.assertRaisesRegex(ResidentFault,'unqualified'):
            self.host.poll()
        self.assertFalse(self.a.writes)

    def test_uncertain_pine_write_never_retried(self):
        self.a.publish(1);self.a.fail_write=True
        with self.assertRaises(OSError):self.host.poll()
        self.a.fail_write=False
        with self.assertRaises(ResidentFault):self.host.poll()

    def test_unauthorized_code_or_identity(self):
        self.a.mem[HOOKS[0][0]]=0;self.a.publish(1)
        with self.assertRaisesRegex(ResidentFault,'hooks altered'):
            self.host.poll()
        self.assertFalse(self.a.writes)

    def test_request_id_zero_rejected(self):
        self.a.publish(0)
        with self.assertRaises(ResidentFault):self.host.poll()

    def test_busy_initial_guest_refused(self):
        a,b=Guest(),Guest();a.publish(1)
        s=service(a,b)
        with self.assertRaisesRegex(ResidentFault,'not idle'):
            s.attach()
        self.assertEqual(s.state,State.FAULTED)

    def test_torn_second_guest_blocks_all_writes(self):
        self.a.publish(1);self.b.publish(1)
        original=self.b.words
        times=0
        def torn(addrs):
            nonlocal times
            v=original(addrs);times+=1
            if times>1 and tuple(addrs)==tuple(self.b.mb+i*4 for i in range(8)):
                return (4,)+v[1:]
            return v
        self.b.words=torn
        with self.assertRaises(ResidentFault):self.host.poll()
        self.assertFalse(self.a.writes)

    def test_cannot_detach_while_guest_alive(self):
        with self.assertRaisesRegex(ResidentFault,'while guests may execute'):
            self.host.close_after_guest_disposal()
        self.host.close_after_guest_disposal(all_guest_processes_exited=True)
        with self.assertRaises(ResidentFault):self.host.poll()
        with self.assertRaises(RuntimeError):
            self.host.close_after_guest_disposal(all_guest_processes_exited=True)


if __name__=='__main__':
    unittest.main()
