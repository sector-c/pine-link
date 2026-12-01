"""Reproduce race-v4 12:22 relay storm: two real GT3 guests sent 84/1884 PFIM.

Research-only opt-in: key refresh preserves every genuine original PFIM
completion while coalescing only identical observed session announcements.
This is a controlled experiment, not a claim of retail-equivalent behavior.
"""
import unittest
from engines.ee_rpc_relay import PFIM, RpcBus, MESSAGE
from research.gt3.session_key_announcements import OBSERVED_KEY, SessionKeyAnnouncements


class RaceV4KeyStorm(unittest.TestCase):
    def test_84_plus_1884_original_controls_do_not_overflow_waiting_peer(self):
        now = [0.0]
        clock = lambda: now[0]
        policy = SessionKeyAnnouncements(refresh_seconds=1.0, clock=clock)
        bus = RpcBus((b'PINE0001', b'PINE0002'), timeout=20.0,
                     clock=clock, control_policy=policy)
        for i in (0,1):
            bus.callbacks(i)  # consume initial STATUS
        numbers = [84, 1884]
        delivered = [0, 0]
        for n in range(max(numbers)):
            for i in (0,1):
                if n >= numbers[i]:
                    continue
                now[0] = n*0.02
                bus.submit(i,n+1,PFIM,0,OBSERVED_KEY)
                self.assertEqual([x.request_id for x in bus.completions(i)], [n+1])
                if n%100==0:
                    for j in (0,1):
                        received = bus.callbacks(j)
                        self.assertTrue(all(e.selector==MESSAGE for e in received))
                        delivered[j] += len(received)
                        self.assertLessEqual(len(received),4)
        for j in (0,1):
            delivered[j] += len(bus.callbacks(j))
        self.assertLessEqual(delivered[0],41)
        self.assertLessEqual(delivered[1],3)
        self.assertEqual(sum(delivered),policy.forwarded)
        self.assertEqual(policy.coalesced,1968-policy.forwarded)

    def test_changed_key_during_storm_is_not_suppressed(self):
        policy=SessionKeyAnnouncements(refresh_seconds=1.0,clock=lambda:0.)
        bus=RpcBus((b'PINE0001',b'PINE0002'),control_policy=policy)
        for i in (0,1):
            bus.callbacks(i)
        for rid,key in enumerate((OBSERVED_KEY,OBSERVED_KEY,
                                  bytes.fromhex('4003000000000000'),
                                  OBSERVED_KEY),1):
            bus.submit(0,rid,PFIM,0,key)
            self.assertEqual(len(bus.completions(0)),1)
        self.assertEqual(len(bus.callbacks(1)),3)


if __name__=='__main__':
    unittest.main()
