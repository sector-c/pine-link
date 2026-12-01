"""Exhaustive static-data bound proof for the source-reflected IOP TX routine.

This is NOT an execution proof for a live, concurrently running/recompiled VM.
"""
import unittest

from .stock_uart_tx_index_model import CAPACITY, model_tx_drain


class TxDrainInvariantTests(unittest.TestCase):
    def test_all_possible_valid_cursor_pairs_remain_in_range(self):
        count=0
        for budget in (16,82,96,128,255):
            for writer in range(CAPACITY):
                for drain in range(CAPACITY):
                    next_drain, sent = model_tx_drain(writer,drain,budget)
                    self.assertTrue(0 <= next_drain < CAPACITY)
                    self.assertTrue(0 <= sent <= budget)
                    count+=1
        self.assertEqual(count,327680)

    def test_original_function_wraps_and_never_returns_265(self):
        self.assertEqual(model_tx_drain(253,73,96),(169,96))
        self.assertEqual(model_tx_drain(78,169,96),(9,96))
        self.assertEqual(model_tx_drain(78,253,96),(78,81))

    def test_unmodified_and_patched_budgets_reject_corrupt_starting_index(self):
        for budget in (16,82,96,128,255):
            with self.assertRaises(ValueError):
                model_tx_drain(78,265,budget)
            with self.assertRaises(ValueError):
                model_tx_drain(265,78,budget)

    def test_empty_or_exactly_full_boundary(self):
        self.assertEqual(model_tx_drain(0,0,255),(0,0))
        self.assertEqual(model_tx_drain(0,255,96),(0,1))
        self.assertEqual(model_tx_drain(255,0,255),(255,255))


if __name__ == '__main__':
    unittest.main()
