import io
import json
import unittest
from engines.ee_rpc_relay import RpcBus
from research.gt3.mailbox_host import MailboxHost
from tests.test_gt3_mailbox_host import Fake
from research.gt3.post_frame_faults import (classify_requests, classify_native_sample,
                                             report_faults)

class PostFrameFaultTests(unittest.TestCase):
    def test_classify_pfis_and_reset_independently_in_same_batch(self):
        faults=classify_requests(((0,1,700,0x80000003), (1,0,4,0x40000000),
                                  (2,0,13,0)), 4, 4)
        self.assertEqual([f.kind for f in faults], ['fresh-PFIS-request','native-RESET-request'])
        self.assertEqual([f.peer for f in faults], [0,1])
        self.assertEqual([f.request_id for f in faults], [700,4])
        self.assertEqual([f.selector for f in faults], [0x80000003,0x40000000])

    def test_generation_mismatch_does_not_guess_request_kind(self):
        faults=classify_requests(((0,0,19,0x40000000),(1,1,25,0x80000003)),5,4)
        self.assertEqual([f.kind for f in faults], ['generation-mismatch']*2)
        self.assertEqual(classify_requests(((0,0,10,0),),4,4), ())

    def test_native_sample_reports_observed_fields_without_guessing_rpc(self):
        faults=classify_native_sample(2,4,state=1,sequence=486,expected_sequence=485,
            header=(1,850,0x800001e6,124,992,0,0),expected_header=(0,485,0,124,992,0,485),
            pfis_requests=485,expected_requests=485)
        self.assertEqual([f.kind for f in faults],
                         ['native-PFIS-request-queued','native-state-active',
                          'native-sequence-changed','PFIS-header-changed'])
        self.assertTrue(all(f.peer==2 for f in faults))
        self.assertEqual(faults[0].lane_header[1],850)

    def test_native_queued_reset_is_classified_before_rpc_poll(self):
        faults=classify_native_sample(0,4,state=1,sequence=485,expected_sequence=485,
            header=(0,485,0,124,992,0,485),expected_header=(0,485,0,124,992,0,485),
            pfis_requests=485,expected_requests=485,
            control_header=(1,1739,0x40000000,0,0,0,1738))
        self.assertEqual([f.kind for f in faults],
                         ['native-RESET-request-queued','native-state-active'])
        self.assertEqual((faults[0].request_id, faults[0].selector),(1739,0x40000000))

    def test_native_queued_pfis_has_request_id_and_selector(self):
        faults=classify_native_sample(1,4,state=0,sequence=485,expected_sequence=485,
            header=(1,486,0x800001e6,124,992,0,485),
            expected_header=(0,485,0x800001e5,124,992,0,485),
            pfis_requests=485,expected_requests=485)
        self.assertEqual([f.kind for f in faults],
                         ['native-PFIS-request-queued','PFIS-header-changed'])
        self.assertEqual((faults[0].request_id, faults[0].selector),(486,0x800001e6))

    def test_unchanged_sample_no_fault(self):
        self.assertEqual(classify_native_sample(0,4,state=0,sequence=485,expected_sequence=485,
            header=(0,485,0,124,992,0,485),expected_header=(0,485,0,124,992,0,485),
            pfis_requests=485,expected_requests=485), ())

    def test_real_mailbox_batch_preflight_blocks_any_guest_writes(self):
        class PreflightBus(RpcBus):
            def __init__(self):
                super().__init__((b'PINE0001',b'PINE0002'))
                self.faults=()
            def preflight_requests(self,requests):
                self.faults=classify_requests(requests,self.generation,self.generation)
                if self.faults:
                    self.abandon()
                    raise RuntimeError('classified post-frame control violation')
        a,b=Fake(),Fake()
        bus=PreflightBus()
        h=MailboxHost((a,b),bus=bus)
        a.request(0,1,0x40000000,b'')
        b.request(1,1,0x80000002,b'A'*124)
        with self.assertRaisesRegex(RuntimeError,'classified'):
            h.step()
        self.assertEqual([f.kind for f in bus.faults],
                         ['native-RESET-request','fresh-PFIS-request'])
        self.assertEqual([f.peer for f in bus.faults],[0,1])
        self.assertFalse(a.writes or b.writes)
        self.assertEqual(h.submitted,0)
        self.assertTrue(h.faulted and bus.closed)

    def test_report_stable_single_line_no_payload(self):
        faults=classify_requests(((0,1,701,0x80000002),), 4,4)
        sink=io.StringIO()
        line=report_faults(faults,acknowledged=True,sink=sink)
        self.assertEqual(sink.getvalue(), line+'\n')
        record=json.loads(line.split(' ',1)[1])
        self.assertEqual(record['schema'],1)
        self.assertTrue(record['acknowledged'])
        self.assertEqual(record['faults'][0]['request_id'],701)
        self.assertEqual(record['faults'][0]['source'],'rpc-admission')
        self.assertNotIn('payload',line)
        self.assertIsNone(report_faults((),acknowledged=False,sink=sink))

if __name__=='__main__':unittest.main()
