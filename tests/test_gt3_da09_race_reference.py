"""Source-only comparison with actual DA09 captured race evidence."""
import json
import unittest
from research.gt3.da09_race_reference import evaluate_trace_bytes, verify_trace


class Da09RaceReferenceTests(unittest.TestCase):
    @staticmethod
    def trace(pfis=4):
        rows = [dict(kind='begin', timeout=20)]
        for t, a, b in ((0, 0, 0), (1, 1, 1), (3, pfis, pfis)):
            rows.append(dict(kind='sample', t=t,
                             requests=[{'pfim': 12, 'pfis': a}, {'pfim': 11, 'pfis': b}],
                             iop=[{'pfis_failures': 0, 'pfwe_overflow': 0}] * 2,
                             connected=['connected', 'connected']))
        return ('\n'.join(json.dumps(row) for row in rows)+'\n').encode()

    def test_trace_summary_is_measured_not_inferred(self):
        got=evaluate_trace_bytes(self.trace())
        self.assertEqual(got['samples'],3)
        self.assertEqual(got['first_both_pfis_seconds'],1)
        self.assertEqual(got['pfis_requests'],[4,4])
        self.assertEqual(got['last_sample_seconds'],3)
        self.assertEqual(got['pfis_failures'],[0,0])

    def test_exact_baseline_rejects_mismatch(self):
        raw=self.trace()
        reference=evaluate_trace_bytes(raw)
        self.assertEqual(verify_trace(raw,reference),reference)
        with self.assertRaisesRegex(ValueError,'mismatch'):
            verify_trace(self.trace(pfis=5),reference)

    def test_malformed_trace_fail_closed(self):
        with self.assertRaises(ValueError): evaluate_trace_bytes(b'bad')
        with self.assertRaises(ValueError): evaluate_trace_bytes(b'')


if __name__ == '__main__':
    unittest.main()
