# SPDX-License-Identifier: GPL-3.0-only
"""Single-lease original-code-guarded Cobra EX IOP TX transmit-budget tests."""
import unittest
from .stock_uart_tx_budget import (
    IOP, GUARDED_WORDS, IopTxBudget, TxBudgetRejected,
)


class Guest:
    def __init__(self, *, failure=None):
        self.memory={addr:original for addr,original,_ in GUARDED_WORDS}
        self.writes=[]
        self.failure=failure

    def words(self, addresses):
        return tuple(self.memory[addr] for addr in addresses)

    def write_words(self, entries):
        entries=list(entries)
        self.writes.append(entries)
        if self.failure == 'before':
            raise RuntimeError('PINE disconnected before write')
        if self.failure == 'partial':
            self.memory[entries[0][0]]=entries[0][1]
            raise RuntimeError('PINE disconnected during write')
        for address,value in entries:
            self.memory[address]=value


class TxBudgetTests(unittest.TestCase):
    def test_verified_original_ex_can_install_and_remains_checked(self):
        g=Guest()
        adapter=IopTxBudget('cobra.ex')
        adapter.install(g)
        self.assertEqual(g.writes,[[(addr,new) for addr,_,new in GUARDED_WORDS]])
        self.assertTrue(adapter.installed)
        self.assertTrue(adapter.verify(g))
        self.assertEqual(len(g.memory),3)
        with self.assertRaisesRegex(TxBudgetRejected,'twice'):
            adapter.install(g)

    def test_jp_is_not_assumed_identical(self):
        with self.assertRaisesRegex(TxBudgetRejected,'only qualified for Cobra EX'):
            IopTxBudget('cobra.jp')

    def test_rejects_any_unrecognized_or_existing_patch_without_writes(self):
        for index in range(3):
            g=Guest()
            g.memory[GUARDED_WORDS[index][0]]=GUARDED_WORDS[index][2]
            with self.subTest(index=index), self.assertRaisesRegex(
                    TxBudgetRejected,'unknown or already-modified'):
                IopTxBudget('cobra.ex').install(g)
            self.assertEqual(g.writes,[])

    def test_partial_commit_must_not_replay_or_claim_success(self):
        g=Guest(failure='partial'); adapter=IopTxBudget('cobra.ex')
        with self.assertRaisesRegex(RuntimeError,'during write'):
            adapter.install(g)
        self.assertFalse(adapter.installed)
        self.assertEqual(len(g.writes),1)
        with self.assertRaisesRegex(TxBudgetRejected,'unknown or already-modified'):
            adapter.install(g)
        self.assertEqual(len(g.writes),1)

    def test_code_reload_fails_guest_generation_check(self):
        g=Guest();adapter=IopTxBudget('cobra.ex');adapter.install(g)
        g.memory[GUARDED_WORDS[1][0]]=GUARDED_WORDS[1][1]
        with self.assertRaisesRegex(TxBudgetRejected,'code changed'):
            adapter.verify(g)

    def test_preserves_unchanged_memory_on_prewrite_failure(self):
        g=Guest(failure='before');adapter=IopTxBudget('cobra.ex')
        with self.assertRaises(RuntimeError):
            adapter.install(g)
        self.assertEqual(tuple(g.words(addr for addr,_,_ in GUARDED_WORDS)),
                         tuple(old for _,old,_ in GUARDED_WORDS))


if __name__ == '__main__':
    unittest.main()
