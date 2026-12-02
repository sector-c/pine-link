"""Read-only native relay telemetry in the existing GT3 managed hub."""
import unittest

from hub.gt3_pine_status import summarize_native_relay


class NativeRelayStatusTests(unittest.TestCase):
    def test_unattached_reports_no_proof(self):
        self.assertEqual(summarize_native_relay(None),
                         {'state':'not-attached','peers':[]})

    def test_accurate_inflight_and_native_pfwe_receipts(self):
        status={
            'stage':'active','native_workers_ready':[True,True],
            'traffic':{'topology_generation':2,'peers':[
                {'pfim_requests':23,'pfis_requests':101,
                 'pfis_completions_published':100,
                 'pfis_failure_replies':0,'pfis_future_replies':0,
                 'pfwe_pending':2,'pfwe_inflight':True,
                 'pfwe_ack_age_ms':17.1,'callbacks_acknowledged':9},
                {'pfim_requests':23,'pfis_requests':100,
                 'pfis_completions_published':100,
                 'pfis_failure_replies':1,'pfis_future_replies':0,
                 'pfwe_pending':0,'pfwe_inflight':False,
                 'pfwe_ack_age_ms':None,'callbacks_acknowledged':11}
            ]}
        }
        got=summarize_native_relay(status)
        self.assertEqual(got['topology_generation'],2)
        self.assertEqual(got['peers'][0]['pfis_inflight'],1)
        self.assertEqual(got['peers'][0]['pfwe_acknowledged'],9)
        self.assertEqual(got['peers'][0]['pfwe_ack_age_ms'],17.1)
        self.assertEqual(got['peers'][1]['pfis_inflight'],0)
        self.assertEqual(got['peers'][1]['pfis_failures'],1)
        self.assertTrue(all(p['native_worker_ready'] for p in got['peers']))
        self.assertEqual(status['traffic']['peers'][0]['pfis_requests'],101)

    def test_missing_legacy_fields_are_observational_not_success(self):
        got=summarize_native_relay({'stage':'active',
                                    'traffic':{'peers':[{'pfis_requests':5}]}})
        self.assertEqual(got['peers'][0]['pfis_inflight'],5)
        self.assertIsNone(got['peers'][0]['pfwe_acknowledged'])
        self.assertFalse(got['peers'][0]['native_worker_ready'])


if __name__ == '__main__':
    unittest.main()
