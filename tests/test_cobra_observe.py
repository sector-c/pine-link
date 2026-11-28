import json
import unittest
from unittest.mock import patch
from arcade_profiles import JP
from engines.cobra_native_diagnostics import NativeInitSample
from engines.cobra_tx_observe import TxObservation
from cobra_observe import observe


class ObserveTests(unittest.TestCase):
    def test_reports_consistency_not_delivery(self):
        output = []
        native = NativeInitSample(11, 1, 0xc0060, 0xffffffff, 0)
        tx = TxObservation(10, 2, 12, 'digest')
        with patch('cobra_observe.identify', return_value=JP), \
                patch('cobra_observe.sample_native_init', return_value=native), \
                patch('cobra_observe.sample_tx', side_effect=[tx, None]):
            observe(object(), 2, 0, emit=output.append, sleep=lambda _: None)
        rows = list(map(json.loads, output))
        self.assertEqual(rows[0]['revision'], JP.id)
        self.assertEqual(rows[0]['tx']['counter'], 10)
        self.assertIsNone(rows[1]['tx'])
        self.assertEqual(rows[2]['tx_consistent'], 1)
        self.assertEqual(rows[2]['tx_rejected'], 1)
        self.assertIn('not delivery', rows[2]['qualification'])

    def test_invalid_bounds_and_failure(self):
        for n, delay in [(0, 0), (100001, 0), (1, -1), (1, float('nan'))]:
            with self.assertRaises(ValueError): observe(object(), n, delay)
        output = []
        with patch('cobra_observe.identify', return_value=JP), \
                patch('cobra_observe.sample_native_init', side_effect=RuntimeError('drift')):
            with self.assertRaises(RuntimeError): observe(object(), 1, 0, emit=output.append)
        self.assertEqual(output, [])
