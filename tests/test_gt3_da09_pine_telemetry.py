"""PINE telemetry must distinguish published and acknowledged native callbacks."""
import unittest
from engines.ee_rpc_relay import RpcBus
from research.gt3.mailbox_host import MailboxHost
from tests.test_gt3_mailbox_host import Fake


class PineTelemetryTests(unittest.TestCase):
    def test_inflight_age_and_ack_count_are_per_peer(self):
        clock=[100.]
        a,b=Fake(),Fake()
        bus=RpcBus((b'PINE0001',b'PINE0002'),clock=lambda:clock[0])
        host=MailboxHost((a,b),bus=bus)
        host.step()
        clock[0]=100.125
        rows=host.traffic_snapshot()['peers']
        self.assertEqual([r['pfwe_inflight'] for r in rows],[True,True])
        self.assertEqual([r['pfwe_ack_age_ms'] for r in rows],[125.,125.])
        self.assertEqual([r['callbacks_acknowledged'] for r in rows],[0,0])
        a.put(a.layout.event,bytes(4))
        host.step()
        rows=host.traffic_snapshot()['peers']
        self.assertEqual(rows[0]['callbacks_acknowledged'],1)
        self.assertIsNone(rows[0]['pfwe_ack_age_ms'])
        self.assertEqual(rows[1]['callbacks_acknowledged'],0)
        self.assertEqual(rows[1]['pfwe_ack_age_ms'],125.)
        self.assertEqual(rows[1]['pfwe_inflight_generation'],0)
        self.assertFalse(host.faulted)


if __name__ == '__main__': unittest.main()
