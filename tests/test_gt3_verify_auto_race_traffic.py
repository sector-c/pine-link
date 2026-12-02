import importlib.util
import unittest
from pathlib import Path

PATH=Path(__file__).resolve().parents[1]/'research'/'gt3'/'verify_auto_race_traffic.py'
SPEC=importlib.util.spec_from_file_location('verify_gt3_auto_race_traffic',PATH)
MOD=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)
verify=MOD.verify

def fixture():
    events=[{'event':name} for name in
            ('boot','boot','core_ready','core_ready','staged','staged','host_attached','retry_link_selected')]
    traffic={'peers':[{'pfim_requests':20,'pfis_requests':900,
                       'pfis_completions_published':900,'pfis_frames_submitted':900,
                       'pfis_failure_replies':0,'pfis_future_replies':0,
                       'pfis_cancelled_replies':0} for _ in range(2)]}
    events.extend([{'event':'complete','states':[[2],[2]],'faults':[],
                    'requests':1840,'completions':1840,'callbacks':50,
                    'traffic':traffic},{'event':'disposed'}])
    return events

class TestRaceGate(unittest.TestCase):
    def test_complete_positive(self):
        self.assertTrue(verify(fixture())['passed_protocol_traffic_gate'])
    def test_total_rpc_without_pfis_is_not_a_race(self):
        events=fixture();events[-2]['traffic']['peers'][0]['pfis_requests']=0
        self.assertFalse(verify(events)['passed_protocol_traffic_gate'])
    def test_missing_completion_fails(self):
        events=fixture();events[-2]['traffic']['peers'][1]['pfis_completions_published']=899
        self.assertFalse(verify(events)['passed_protocol_traffic_gate'])
    def test_future_pfis_fails(self):
        events=fixture();events[-2]['traffic']['peers'][1]['pfis_future_replies']=1
        self.assertFalse(verify(events)['passed_protocol_traffic_gate'])
    def test_host_fault_fails(self):
        events=fixture();events.insert(-1,{'event':'host_fault','error':'x'})
        self.assertFalse(verify(events)['passed_protocol_traffic_gate'])
    def test_incomplete_trace_fails(self):
        self.assertFalse(verify(fixture()[:-2])['passed_protocol_traffic_gate'])

if __name__=='__main__':unittest.main()
