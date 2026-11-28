"""Synthetic coverage; does not qualify native Windows TCP or gameplay."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from hub.cobra_admission import _LeasedPine, _transport_matches
from hub.node import NodeToken
from platforms.process import ProcessIdentity


class CobraTransportTests(unittest.TestCase):
    def setUp(self):
        self.identity = ProcessIdentity(123, 456, 'test')
        self.token = NodeToken(0, 1, 7, self.identity, True)
        self.backend = SimpleNamespace(full_process_evidence=True, observation_only=False)
        self.client = Mock()
        self.client.endpoint = '28011'
        self.client._backend = self.backend
        self.client.connection_process_snapshot.return_value = (7, self.identity, True)
        self.client.connection_is_pinned.return_value = True
        self.pair = Mock()

    def test_full_evidence_uses_epoch_and_generation_not_pid_only(self):
        self.assertTrue(_transport_matches(self.client, self.token, self.backend))
        self.client.connection_snapshot.assert_not_called()
        for changed in ((8, self.identity, True),
                        (7, ProcessIdentity(123, 457, 'test'), True),
                        (7, self.identity, False), None):
            self.client.connection_process_snapshot.return_value = changed
            self.assertFalse(_transport_matches(self.client, self.token, self.backend))

    def test_observation_only_is_never_a_lease(self):
        self.backend.observation_only = True
        self.assertFalse(_transport_matches(self.client, self.token, self.backend))
        self.client.connection_process_snapshot.assert_not_called()

    def test_unowned_token_rejected(self):
        token = NodeToken(0, 1, 7, self.identity, False)
        self.assertFalse(_transport_matches(self.client, token, self.backend))

    @patch('hub.cobra_admission.socket_key', side_effect=AssertionError('Unix lookup'))
    def test_tcp_lease_does_not_touch_unix_socket(self, key):
        lease = _LeasedPine(self.client, self.pair, self.token)
        self.client.call.return_value = b'reply'
        self.assertEqual(lease.call(b'command'), b'reply')
        self.client.connection_is_pinned.return_value = False
        with self.assertRaises(RuntimeError):
            lease.call(b'command')
        self.client.call.assert_called_once_with(b'command')
        key.assert_not_called()

    @patch('hub.cobra_admission.socket_key')
    def test_linux_socket_replacement_still_rejected(self, key):
        self.backend.full_process_evidence = False
        self.client.endpoint = '/tmp/test-pine.sock'
        self.client.connection_snapshot.return_value = (7, self.identity.pid)
        key.return_value = (1, 2)
        lease = _LeasedPine(self.client, self.pair, self.token)
        lease.check()
        key.return_value = (1, 3)
        with self.assertRaises(RuntimeError):
            lease.call(b'command')
        self.client.call.assert_not_called()


if __name__ == '__main__':
    unittest.main()
