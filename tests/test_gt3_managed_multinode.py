"""Offline managed orchestration and launch tests; no real emulator processes."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from research.gt3 import managed_cli as cli, managed_install as m
from tests.test_gt3_managed_install import Peer
from tests.test_gt3_disposable_supervisor import FakeProcess


class ManagedMultinodeTests(unittest.TestCase):
    def setup_nodes(self, count):
        peers = tuple(Peer() for _ in range(count))
        processes = tuple(FakeProcess(stuck=(i == count - 1)) for i in range(count))
        plans = tuple(m.Prepared(p, SimpleNamespace(base=0x1801000), b'elf',
                                 b'\x01\0\0\0', ((0x100000, 0, 1),)) for p in peers)
        session = m.ManagedGt3Installation(peers, processes, explicitly_disposable=True)
        return peers, processes, plans, session

    def test_install_poll_and_dispose_every_supported_count(self):
        for count in range(2, 9):
            with self.subTest(nodes=count):
                peers, processes, plans, session = self.setup_nodes(count)
                host = Mock(faulted=False)
                host.stage.value = 'active'
                with patch.object(m, '_preflight', side_effect=plans) as preflight, \
                     patch.object(m, 'FullResidentHost', return_value=host) as factory, \
                     patch.object(m, 'apply_general') as allocation:
                    session.install()
                    self.assertEqual(preflight.call_count, count)
                    self.assertEqual(allocation.call_count, count)
                    self.assertEqual(factory.call_args.args[0], peers)
                    self.assertEqual(len(factory.call_args.args[1]), count)
                    self.assertTrue(all(p.mem[0x100000] == 1 for p in peers))
                    host.attach_while_paused.assert_called_once()
                    session.poll()
                    host.poll.assert_called_once()
                    writes = [list(p.writes) for p in peers]
                    result = session.dispose()
                    self.assertEqual(writes, [p.writes for p in peers])
                    self.assertTrue(result['all_guest_processes_exited'])
                    self.assertTrue(all(p.poll() is not None for p in processes))
                    self.assertEqual(processes[-1].killed, 1)
                    host.close_after_all_guest_processes_exit.assert_called_once_with(verified_all_exited=True)

    def test_eighth_preflight_failure_prevents_all_writes(self):
        peers, processes, plans, session = self.setup_nodes(8)
        with patch.object(m, '_preflight', side_effect=plans[:-1] + (m.InstallRejected('last guest rejected'),)):
            with self.assertRaisesRegex(m.InstallRejected, 'last guest rejected'):
                session.install()
        self.assertTrue(all(not p.writes for p in peers))
        self.assertTrue(all(p.poll() is not None for p in processes))

    def test_eighth_allocation_failure_disposes_all_including_patched_guests(self):
        peers, processes, plans, session = self.setup_nodes(8)
        host = Mock()
        with patch.object(m, '_preflight', side_effect=plans), \
             patch.object(m, 'FullResidentHost', return_value=host), \
             patch.object(m, 'apply_general', side_effect=[None] * 7 + [OSError('last allocation uncertain')]):
            with self.assertRaisesRegex(OSError, 'last allocation uncertain'):
                session.install()
        self.assertTrue(all(p.writes for p in peers[:7]))
        self.assertFalse(peers[-1].writes)
        self.assertTrue(all(p.poll() is not None for p in processes))
        host.attach_while_paused.assert_not_called()
        host.close_after_all_guest_processes_exit.assert_called_once_with(verified_all_exited=True)

    def test_invalid_counts_and_duplicates(self):
        for count in (0, 1, 9):
            with self.assertRaises(m.InstallRejected):
                m.ManagedGt3Installation([Peer() for _ in range(count)],
                                         [FakeProcess() for _ in range(count)], explicitly_disposable=True)
        p, q = Peer(), Peer()
        proc = FakeProcess()
        for peers, processes in (((p, p), (proc, FakeProcess())),
                                  ((p, q), (proc, proc)), ((p, q), (proc,))):
            with self.assertRaises(m.InstallRejected):
                m.ManagedGt3Installation(peers, processes, explicitly_disposable=True)
        p.endpoint = q.endpoint = 'duplicate'
        with self.assertRaisesRegex(m.InstallRejected, 'duplicate PINE endpoint'):
            m.ManagedGt3Installation((p, q), (proc, FakeProcess()), explicitly_disposable=True)

    def test_cli_launches_eight_private_endpoints(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            exe, iso = root / 'pcsx2', root / 'game.iso'
            exe.touch(); exe.chmod(0o700); iso.touch()
            profiles = [root / str(i) for i in range(9)]
            for p in profiles:
                p.mkdir()
            args = ['--pcsx2', str(exe), '--iso', str(iso), '--disposable', '--profiles']
            procs = [FakeProcess() for _ in range(8)]
            session = Mock()
            session.poll.side_effect = KeyboardInterrupt
            with patch.object(cli.sys, 'platform', 'linux'), \
                 patch.object(cli.subprocess, 'Popen', side_effect=procs) as launch, \
                 patch.object(cli, 'wait_socket', side_effect=lambda runtime, proc: runtime / 'pcsx2.sock') as discover, \
                 patch.object(cli, 'ManagedGt3Installation', return_value=session) as install, \
                 patch('builtins.input'), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(cli.main(args + [str(p) for p in profiles[:8]]), 0)
                self.assertEqual(launch.call_count, 8)
                self.assertEqual(discover.call_count, 8)
                peers, processes = install.call_args.args
                self.assertEqual(len({p.endpoint for p in peers}), 8)
                self.assertEqual(processes, procs)
                self.assertEqual(len({call.kwargs['env']['TMPDIR'] for call in launch.call_args_list}), 8)
                session.install.assert_called_once()
                session.dispose.assert_called_once()
                for bad in (profiles[:1], profiles, [profiles[0], profiles[1], profiles[0]]):
                    with self.assertRaises(SystemExit):
                        cli.main(args + [str(p) for p in bad])
                self.assertEqual(launch.call_count, 8)
