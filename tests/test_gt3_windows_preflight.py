"""Synthetic Windows GT3 ownership/preflight gates; no emulator or guest writes."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from research.gt3 import windows_preflight as m
from research.gt3.observe_stock import EXPECTED_IDENTITY, SIGNATURES, WATCHES


class WindowsGt3GateTests(unittest.TestCase):
    def test_exact_paused_original_and_pristine_rpc_state(self):
        reader = Mock()
        reader.info.return_value = (EXPECTED_IDENTITY, 1)
        def words(addresses):
            if addresses == tuple(a for a, _ in SIGNATURES):
                return tuple(v for _, v in SIGNATURES)
            if addresses == tuple(a for _, a in WATCHES):
                return (0, 0x9a1000, 0, 0, 0)
            raise AssertionError('unexpected access')
        reader.words.side_effect = words
        native = m.verify_paused_unconnected_gt3(reader)
        self.assertEqual(native['node_count'], 0)
        reader.write_words.assert_not_called()
        reader.call.assert_not_called()

    def test_rejects_running_vm_before_any_guest_write(self):
        reader = Mock()
        reader.info.return_value = (EXPECTED_IDENTITY, 0)
        with self.assertRaisesRegex(RuntimeError, 'paused'):
            m.verify_paused_unconnected_gt3(reader)
        reader.words.assert_not_called()

    def test_rejects_network_already_started(self):
        reader = Mock()
        reader.info.return_value = (EXPECTED_IDENTITY, 1)
        reader.words.side_effect = lambda addresses: (
            tuple(v for _, v in SIGNATURES)
            if addresses == tuple(a for a, _ in SIGNATURES)
            else (0, 0x9a1000, 1, 2, 3))
        with self.assertRaisesRegex(RuntimeError, 'not yet connected'):
            m.verify_paused_unconnected_gt3(reader)

    def test_refuses_guest_writes_without_connecting(self):
        process = SimpleNamespace(port=28011)
        backend = Mock()
        reader = m.OwnedGt3Reader(process, backend)
        with self.assertRaisesRegex(RuntimeError, 'guest writes'):
            reader.call(b'\x06' + b'\x00'*8)
        backend.connect.assert_not_called()

    def test_pins_exact_original_process_generation(self):
        identity = object()
        process = SimpleNamespace(port=28011, identity=identity, poll=Mock(return_value=None))
        backend = Mock()
        backend.full_process_evidence = True
        backend.connect.return_value = Mock()
        backend.peer_process_evidence.return_value = (identity, True)
        reader = m.OwnedGt3Reader(process, backend)
        reader.open_verified()
        reader.check()
        backend.peer_process_evidence.return_value = (object(), True)
        with self.assertRaisesRegex(RuntimeError, 'ownership lost'):
            reader.check()
        reader.close()

    def test_refuses_foreign_peer_and_closes_socket(self):
        identity = object()
        process = SimpleNamespace(port=28011, identity=identity, poll=Mock(return_value=None))
        backend = Mock()
        backend.full_process_evidence = True
        backend.connect.return_value = Mock()
        backend.peer_process_evidence.return_value = (object(), False)
        reader = m.OwnedGt3Reader(process, backend)
        with self.assertRaisesRegex(RuntimeError, 'not the original owned'):
            reader.open_verified()
        backend.connect.return_value.close.assert_called_once()

    def test_plan_rejects_enabled_patch_setting(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ini = root/'inis'/'PCSX2.ini'
            ini.parent.mkdir()
            ini.write_text('[EmuCore]\n' + '\n'.join(f'{k}=false' for k in m._FORBIDDEN) + '\n')
            plans = (SimpleNamespace(argv=('C:/PCSX2/pcsx2-qt.exe','--','C:/gt3.iso'),
                                     profile=root, port=28011, data_root=None),)
            with patch.object(m, 'prepare_launches', return_value=plans), \
                 patch.object(m, 'scan_tree', return_value=()):
                self.assertEqual(m.gt3_launch_plans('exe', (('a','b'),)), plans)
                ini.write_text(ini.read_text().replace('EnableCheats=false','EnableCheats=true'))
                with self.assertRaisesRegex(ValueError, 'EnableCheats'):
                    m.gt3_launch_plans('exe', (('a','b'),))

    def test_preflight_disposes_owned_jobs_on_failure(self):
        cohort = Mock()
        cohort.plans = tuple(SimpleNamespace(port=p) for p in (28011,28012))
        processes = [SimpleNamespace(pid=i, port=p, identity=object())
                     for i,p in enumerate((28011,28012),1)]
        cohort.cabinet_process.side_effect = processes
        reader = Mock()
        reader.open_verified.side_effect = RuntimeError('foreign PINE peer')
        with patch.object(m.sys,'platform','win32'), \
             patch.object(m,'gt3_launch_plans'), \
             patch.object(m,'CohortWindowsBackend'), \
             self.assertRaisesRegex(RuntimeError,'foreign PINE peer'):
            m.run_windows_preflight('pcsx2.exe','game.iso',['p1','p2'],confirmed=True,
                 pause_confirmation=lambda _: None, cohort_factory=lambda *a,**k: cohort,
                 reader_factory=lambda *a: reader)
        cohort.close.assert_called_once()
        reader.close.assert_called_once()

    def test_read_only_success_does_not_claim_windows_multiplayer(self):
        cohort = Mock()
        cohort.plans = tuple(SimpleNamespace(port=p) for p in (28011,28012))
        processes = [SimpleNamespace(pid=i, port=p, identity=object())
                     for i,p in enumerate((28011,28012),1)]
        cohort.cabinet_process.side_effect = processes
        reader = Mock()
        with patch.object(m.sys,'platform','win32'), \
             patch.object(m,'gt3_launch_plans'), \
             patch.object(m,'CohortWindowsBackend'), \
             patch.object(m,'verify_paused_unconnected_gt3', return_value={'node_count':0}):
            report = m.run_windows_preflight('pcsx2.exe','game.iso',['p1','p2'],confirmed=True,
                 pause_confirmation=lambda _: None, cohort_factory=lambda *a,**k: cohort,
                 reader_factory=lambda *a: reader)
        self.assertFalse(report['qualified_for_guest_writes'])
        self.assertEqual(len(report['endpoints']), 2)
        self.assertEqual(reader.open_verified.call_count, 2)
        cohort.close.assert_called_once()

    def test_reader_close_error_still_disposes_owned_jobs(self):
        cohort = Mock()
        cohort.plans = (SimpleNamespace(port=28011), SimpleNamespace(port=28012))
        cohort.cabinet_process.side_effect = [SimpleNamespace(pid=1, port=28011, identity=object()),
                                                SimpleNamespace(pid=2, port=28012, identity=object())]
        reader = Mock()
        reader.close.side_effect = OSError('broken socket')
        with patch.object(m.sys, 'platform', 'win32'), \
             patch.object(m, 'gt3_launch_plans'), \
             patch.object(m, 'CohortWindowsBackend'), \
             patch.object(m, 'verify_paused_unconnected_gt3', return_value={}):
            with self.assertRaisesRegex(RuntimeError, 'reader closure'):
                m.run_windows_preflight('pcsx2.exe','game.iso',['p1','p2'],confirmed=True,
                    pause_confirmation=lambda _: None, cohort_factory=lambda *a, **k: cohort,
                    reader_factory=lambda *a: reader)
        cohort.close.assert_called_once()

    def test_no_unconfirmed_disposable_launch(self):
        with patch.object(m.sys,'platform','win32'), self.assertRaisesRegex(ValueError, 'confirmation'):
            m.run_windows_preflight('pcsx2.exe','gt3.iso',['a','b'])

if __name__ == '__main__':
    unittest.main()
