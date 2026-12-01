"""GT3 startup slot integration with independently observed EE phases."""
import json
import tempfile
import unittest
from pathlib import Path
from dataclasses import dataclass
from types import SimpleNamespace

from adapters.gt3.startup import Gt3StartupSupervisor
from research.gt3.observe_stock import EXPECTED_IDENTITY


class PhaseStartupTests(unittest.TestCase):
    def test_running_original_gt3_phase_visible_without_adapter_admission(self):
        @dataclass
        class Node:
            slot: int = 1
            endpoint: str = '/tmp/owned-gt3-pine.sock'
            info: tuple = (EXPECTED_IDENTITY, 0)
            session: int = 0
            quarantined: bool = False
            discovery_issue: str = ''
            process_owned: bool = False
            connection_epoch: int = 7
            process: object = 987
            token: object = ('lease', 7)
        class Hub:
            def __init__(self):
                self.node = Node()
                self.calls = 0
            def snapshot(self):
                return [self.node]
            def observe_gt3_link_stage(self, endpoint, *, expected_token):
                self.calls += 1
                assert endpoint == self.node.endpoint and expected_token == self.node.token
                return SimpleNamespace(label='sif-clients-bound')
        with tempfile.TemporaryDirectory() as directory:
            hub = Hub()
            supervisor = Gt3StartupSupervisor(hub, Path(directory), slots=(1,))
            rows = supervisor.advance()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0].state, 'restart-required')
            self.assertEqual(rows[0].game_phase, 'sif-clients-bound')
            self.assertFalse(rows[0].host_connected)
            self.assertEqual(supervisor.advance(), ())
            self.assertEqual(hub.calls, 2)
            hub.observe_gt3_link_stage = lambda *a, **kw: (_ for _ in ()).throw(RuntimeError('lost IPC'))
            rows = supervisor.advance()
            self.assertEqual(rows[0].game_phase, 'unverified')
            self.assertEqual(rows[0].state, 'restart-required')
            supervisor.close()


if __name__ == '__main__':
    unittest.main()
