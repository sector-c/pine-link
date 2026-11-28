"""Offline evidence accounting; no emulator or original game data."""
import json
import unittest

from engines.ee_rpc_relay import RpcBus, selector, STATUS, MESSAGE
from research.gt3.mailbox_host import MailboxHost, SLOT
from tests.test_gt3_mailbox_host import Fake
from tests.test_gt3_relay_faults import BrokenWriter


class TrafficTests(unittest.TestCase):
    def setUp(self):
        self.now=0.0
        self.a,self.b=Fake(),Fake()
        self.bus=RpcBus((b'PINE0001',b'PINE0002'),clock=lambda:self.now)
        self.host=MailboxHost((self.a,self.b),bus=self.bus)

    def row(self,i=0):
        return self.host.traffic_snapshot()['peers'][i]

    def test_separate_lanes_and_peers(self):
        self.a.request(0,1,0,b'abcdefgh')
        self.b.request(1,1,selector(0,1),b'B'*124)
        self.host.step()
        self.assertEqual(self.row()['pfim_requests'],1)
        self.assertEqual(self.row()['pfim_completions_published'],1)
        self.assertEqual(self.row()['pfis_requests'],0)
        self.assertEqual(self.row(1)['pfis_requests'],1)
        self.assertEqual(self.row(1)['pfis_completions_published'],1)
        self.assertEqual(self.row(1)['pfis_frames_submitted'],1)
        self.assertEqual(self.row(1)['callbacks_published_by_selector'],
                         {f'0x{STATUS:08x}':1})
        self.b.put(self.b.layout.event,bytes(4))
        self.host.step()
        self.assertEqual(self.row(1)['callbacks_published_by_selector'],
                         {f'0x{STATUS:08x}':1,f'0x{MESSAGE:08x}':1})
        snap=self.host.traffic_snapshot()
        json.dumps(snap)
        snap['peers'][0]['pfim_requests']=99
        self.assertEqual(self.row()['pfim_requests'],1)

    def begin_wait(self):
        # Register peer B as A's remote transaction member, then wait
        # for B's sequence zero frame. None is supplied.
        self.a.request(0,1,0xc8000000,b'')
        self.host.step()
        self.a.request(1,1,selector(1,1),b'A'*124)
        self.host.step()
        self.assertEqual(self.row()['pfis_requests'],1)
        self.assertEqual(self.row()['pfis_completions_published'],0)

    def test_timeout_is_not_frame_success(self):
        self.begin_wait()
        self.now=4.0
        self.host.step()
        self.assertEqual(self.row()['pfis_completions_published'],1)
        self.assertEqual(self.row()['pfis_failure_replies'],1)
        self.assertEqual(self.row()['pfis_frames_submitted'],0)
        self.assertEqual(self.row()['pfis_cancelled_replies'],0)

    def test_reset_cancellation_is_counted_separately(self):
        self.begin_wait()
        self.b.request(0,1,0x40000000,b'')
        self.host.step()
        self.assertEqual(self.host.traffic_snapshot()['topology_generation'],1)
        self.assertEqual(self.row()['pfis_failure_replies'],1)
        self.assertEqual(self.row()['pfis_cancelled_replies'],1)
        self.assertEqual(self.row()['pfis_frames_submitted'],0)

    def test_failed_publication_never_counts_as_completion(self):
        a,b=BrokenWriter(),Fake()
        host=MailboxHost((a,b))
        a.request(0,1,0,b'abcdefgh')
        with self.assertRaises(OSError):
            host.step()
        row=host.traffic_snapshot()['peers'][0]
        self.assertEqual(row['pfim_requests'],1)
        self.assertEqual(row['pfim_completions_published'],0)


if __name__=='__main__':
    unittest.main()
