import unittest
from unittest.mock import Mock, patch
from platforms.process import ProcessIdentity
from tools import win04_pine_benchmark as benchmark


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.client.connection_snapshot.return_value = (1, None)
        self.identity = ProcessIdentity(123, 456, 'windows-filetime')
        self.client.connection_process_snapshot.return_value = (1, self.identity, False)
        self.pine = patch.object(benchmark, 'Pine', return_value=self.client)
        self.pine.start()
        self.addCleanup(self.pine.stop)

    def test_metadata_peer_and_bulk(self):
        result = benchmark.measure(28011, 3, 1, verify_peer=True, read_address=0x100000, words=16)
        self.assertEqual(result['observed_pid'], self.identity.pid)
        self.assertEqual(result['bulk_read']['words_per_request'], 16)
        self.assertGreater(result['peer_evidence']['requests_per_second'], 0)
        self.assertEqual(self.client.block.call_count, 4)
        self.client.block.assert_called_with(0x100000, 64)
        self.client.write_words.assert_not_called()
        self.client.close.assert_called_once_with()

    def test_peer_replacement_rejected_and_connection_closed(self):
        self.client.connection_process_snapshot.side_effect = [(1, self.identity, False),
            (1, ProcessIdentity(123, 457, 'windows-filetime'), False)]
        with self.assertRaisesRegex(RuntimeError, 'peer identity changed'):
            benchmark.measure(28011, 3, 1, verify_peer=True)
        self.client.close.assert_called_once_with()

    def test_unverified_peer_rejected(self):
        self.client.connection_process_snapshot.return_value = (1, None, False)
        with self.assertRaisesRegex(RuntimeError, 'initial peer identity unavailable'):
            benchmark.measure(28011, 3, 1, verify_peer=True)
        self.client.close.assert_called_once_with()
