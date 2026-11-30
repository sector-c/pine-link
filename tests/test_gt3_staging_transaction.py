"""Failure-injection tests on synthetic guest memory only."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from research.gt3.adapter_preparation import InstallRejected, Prepared
from research.gt3.staging_transaction import Stage, StagingTransaction
from research.gt3 import managed_install as m
from tests.test_gt3_managed_install import Peer


class StagingTransactionTests(unittest.TestCase):
    def setUp(self):
        self.peer = Peer()
        self.plan = Prepared(self.peer, SimpleNamespace(base=0x1801000), b'elf',
                             b'\x01\0\0\0' * 256, ((0x100000, 0, 1),))
        self.tx = StagingTransaction(self.plan)
        self.guard = Mock()
        self.reserve = Mock()
        self.write = Mock(side_effect=m._write_block)

    def run_stage(self, confirmed=True):
        return self.tx.run(disposable_confirmed=confirmed, guard=self.guard,
                           original=m._original, reserve=self.reserve,
                           write_block=self.write)

    def test_requires_disposable_containment(self):
        with self.assertRaisesRegex(InstallRejected, 'disposable'):
            self.run_stage(False)
        self.assertEqual(self.tx.status.stage, Stage.NEW)
        self.guard.assert_not_called()
        self.reserve.assert_not_called()
        self.assertFalse(self.peer.writes)

    def test_complete_stage_and_no_replay(self):
        status = self.run_stage()
        self.assertEqual(status.stage, Stage.VERIFIED)
        self.assertTrue(status.writes_possible)
        self.assertIsNone(status.failed_stage)
        self.assertEqual(self.peer.mem[0x100000], 1)
        self.assertEqual(self.peer.block(self.plan.allocation.base, len(self.plan.code)), self.plan.code)
        self.assertEqual(self.peer.block(self.plan.allocation.base + 0x1000, 0x7000), bytes(0x7000))
        previous = list(self.peer.writes)
        with self.assertRaisesRegex(InstallRejected, 'single use'):
            self.run_stage()
        self.assertEqual(self.peer.writes, previous)

    def test_original_mismatch_is_prewrite_failure(self):
        self.peer.mem[0x100000] = 4
        with self.assertRaises(InstallRejected):
            self.run_stage()
        self.assertEqual(self.tx.status.failed_stage, Stage.PREFLIGHT)
        self.assertFalse(self.tx.status.writes_possible)
        self.reserve.assert_not_called()

    def test_reservation_failure_uncertain_even_without_ack(self):
        self.reserve.side_effect = OSError('lost reservation reply')
        with self.assertRaises(OSError):
            self.run_stage()
        self.assertEqual(self.tx.status.failed_stage, Stage.RESERVATION)
        self.assertTrue(self.tx.status.writes_possible)
        self.write.assert_not_called()
        with self.assertRaises(InstallRejected):
            self.run_stage()
        self.reserve.assert_called_once()

    def test_guard_failure_before_reserve_never_writes(self):
        self.guard.side_effect = (None, RuntimeError('lost ownership'))
        with self.assertRaisesRegex(RuntimeError, 'ownership'):
            self.run_stage()
        self.assertEqual(self.tx.status.failed_stage, Stage.RESERVATION)
        self.assertFalse(self.tx.status.writes_possible)
        self.reserve.assert_not_called()

    def test_guard_failure_between_code_chunks(self):
        self.guard.side_effect = (None, None, None, RuntimeError('lost pause'))
        with self.assertRaisesRegex(RuntimeError, 'pause'):
            self.run_stage()
        self.assertEqual(self.tx.status.failed_stage, Stage.CODE)
        self.assertTrue(self.tx.status.writes_possible)
        self.write.assert_called_once()
        self.assertEqual(self.peer.mem.get(0x100000, 0), 0)

    def test_mailbox_failure_prevents_hooks(self):
        def fail(p, addr, data):
            if addr >= self.plan.allocation.base + 0x1000:
                raise OSError('mailbox write failed')
            m._write_block(p, addr, data)
        self.write.side_effect = fail
        with self.assertRaises(OSError):
            self.run_stage()
        self.assertEqual(self.tx.status.failed_stage, Stage.MAILBOX)
        self.assertTrue(self.tx.status.writes_possible)
        self.assertEqual(self.peer.mem.get(0x100000, 0), 0)

    def test_hook_partial_write_does_not_rollback(self):
        original = self.peer.write_words
        def fail(rows):
            rows = tuple(rows)
            original(rows)
            if rows == ((0x100000, 1),):
                raise OSError('lost hook reply')
        self.peer.write_words = fail
        with self.assertRaises(OSError):
            self.run_stage()
        self.assertEqual(self.tx.status.failed_stage, Stage.HOOKS)
        self.assertTrue(self.tx.status.writes_possible)
        self.assertEqual(self.peer.mem[0x100000], 1)

    def test_hook_readback_failure_is_not_success(self):
        original = self.peer.write_words
        def fail(rows):
            rows = tuple(rows)
            if rows != ((0x100000, 1),):
                original(rows)
        self.peer.write_words = fail
        with self.assertRaisesRegex(InstallRejected, 'readback'):
            self.run_stage()
        self.assertEqual(self.tx.status.failed_stage, Stage.VERIFY)
        self.assertTrue(self.tx.status.writes_possible)


if __name__ == '__main__':
    unittest.main()
