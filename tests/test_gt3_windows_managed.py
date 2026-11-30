"""Synthetic Windows GT3 experiment authorization, ownership and disposal."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pine_go import Pine
from research.gt3 import windows_managed as m


class WindowsNativeCandidateTests(unittest.TestCase):
    def test_missing_guest_write_consent_blocks_before_launch(self):
        with patch.object(m.sys, 'platform', 'win32'), \
             patch.object(m, 'cohort_factory', create=True) as factory:
            with self.assertRaisesRegex(ValueError, 'both disposable'):
                m.run_windows_experiment('exe', 'iso', ['p1', 'p2'],
                       confirmed_disposable=True)
            factory.assert_not_called()

    def test_missing_disposable_consent_blocks_before_launch(self):
        with patch.object(m.sys, 'platform', 'win32'), \
             self.assertRaisesRegex(ValueError, 'both disposable'):
            m.run_windows_experiment('exe', 'iso', ['p1','p2'],
                       confirmed_guest_writes=True)

    def test_non_windows_never_launches(self):
        with patch.object(m.sys, 'platform', 'linux'), \
             self.assertRaisesRegex(RuntimeError, 'native Windows'):
            m.run_windows_experiment('exe', 'iso', ['p1', 'p2'],
                       confirmed_disposable=True, confirmed_guest_writes=True)

    def test_missing_mips_compiler_is_early_rejection(self):
        with patch.object(m.sys, 'platform', 'win32'), patch.object(m.shutil, 'which', return_value=None), \
             patch.object(m, 'gt3_launch_plans') as preflight:
            with self.assertRaisesRegex(RuntimeError, 'Clang'):
                m.run_windows_experiment('exe', 'iso', ['p1', 'p2'],
                       confirmed_disposable=True, confirmed_guest_writes=True)
            preflight.assert_not_called()

    def test_writer_requires_consent_and_verifies_pinned_generation(self):
        process=SimpleNamespace(port=28011, identity=object(), poll=Mock(return_value=None))
        backend=Mock()
        backend.full_process_evidence=True
        backend.peer_process_evidence.return_value=(process.identity,True)
        with self.assertRaisesRegex(ValueError, 'authorization'):
            m.OwnedGt3Writer(process,backend)
        writer=m.OwnedGt3Writer(process,backend,confirmed=True)
        writer.open_verified()
        with patch.object(Pine,'call',return_value=b'') as real_call:
            writer.call(b'\x06\x00\x01\x02')
            real_call.assert_called_once_with(writer, b'\x06\x00\x01\x02')
        backend.peer_process_evidence.return_value=(object(),False)
        with patch.object(Pine,'call') as real_call:
            with self.assertRaisesRegex(RuntimeError, 'ownership lost'):
                writer.call(b'\x06\x00\x01\x02')
            real_call.assert_not_called()
        writer.close()

    @staticmethod
    def fake_cohort():
        cohort=Mock()
        cohort.plans=(SimpleNamespace(port=28011),SimpleNamespace(port=28012))
        cohort.cabinet_process.side_effect=[SimpleNamespace(port=28011,pid=1),
                                             SimpleNamespace(port=28012,pid=2)]
        cohort.state='running'
        cohort.close.side_effect=lambda: setattr(cohort, 'state', 'closed')
        return cohort

    @staticmethod
    def patch_environment():
        return (patch.object(m.sys,'platform','win32'),
                patch.object(m.shutil,'which',return_value='/llvm/clang'),
                patch.object(m,'gt3_launch_plans'),
                patch.object(m,'CohortWindowsBackend'),
                patch.object(m,'OwnedGt3Process'))

    def test_verified_cohort_enters_existing_installer_and_disposes(self):
        cohort=self.fake_cohort()
        writer=Mock()
        session=Mock()
        session.dispose.side_effect=lambda: setattr(session, 'state', 'closed')
        marker=Mock()
        ticks=iter([0,0,0,1,2,2,5,999])
        patches=self.patch_environment()
        for p in patches:p.start()
        try:
            with patch.object(m,'verify_paused_unconnected_gt3',return_value={}) as verify:
                result=m.run_windows_experiment('pcsx2.exe','gt3.iso',['a','b'],
                     confirmed_disposable=True,confirmed_guest_writes=True,seconds=1,
                     pause_confirmation=lambda _:None,cohort_factory=lambda *a,**k:cohort,
                     writer_factory=lambda *a,**k:writer,
                     session_factory=lambda *a,**k:session, marker_factory=lambda roots:marker,
                     clock=lambda:next(ticks),sleep=lambda _:None)
            self.assertEqual(result['nodes'],2)
            self.assertFalse(result['native_windows_gameplay_qualified'])
            self.assertEqual(writer.open_verified.call_count,2)
            self.assertEqual(verify.call_count,2)
            session.install.assert_called_once()
            session.dispose.assert_called_once()
            marker.arm.assert_called_once()
            marker.clear.assert_called_once()
            cohort.close.assert_called_once()
        finally:
            for p in reversed(patches):p.stop()

    def test_second_guest_identity_failure_does_not_authorize_writes(self):
        cohort=self.fake_cohort()
        writer=Mock()
        session_factory=Mock()
        patches=self.patch_environment()
        for p in patches:p.start()
        try:
            with patch.object(m,'verify_paused_unconnected_gt3',side_effect=[{},ValueError('different disc')]):
                with self.assertRaisesRegex(ValueError, 'different disc'):
                    m.run_windows_experiment('pcsx2.exe','gt3.iso',['a','b'],
                         confirmed_disposable=True,confirmed_guest_writes=True,
                         pause_confirmation=lambda _:None,cohort_factory=lambda *a,**k:cohort,
                         writer_factory=lambda *a,**k:writer,
                         session_factory=session_factory,marker_factory=lambda roots:Mock())
            session_factory.assert_not_called()
            writer.close.assert_called()
            cohort.close.assert_called_once()
        finally:
            for p in reversed(patches):p.stop()

    def test_native_install_failure_disposes_owned_cohort(self):
        cohort=self.fake_cohort()
        writer=Mock()
        session=Mock()
        marker=Mock()
        session.install.side_effect=OSError('native hook write uncertain')
        patches=self.patch_environment()
        for p in patches:p.start()
        try:
            with patch.object(m,'verify_paused_unconnected_gt3',return_value={}):
                with self.assertRaisesRegex(OSError, 'native hook write uncertain'):
                    m.run_windows_experiment('pcsx2.exe','gt3.iso',['a','b'],
                         confirmed_disposable=True,confirmed_guest_writes=True,
                         pause_confirmation=lambda _:None,cohort_factory=lambda *a,**k:cohort,
                         writer_factory=lambda *a,**k:writer,
                         session_factory=lambda *a,**k:session,marker_factory=lambda roots:marker)
            session.dispose.assert_called_once()
            marker.arm.assert_called_once()
            marker.clear.assert_not_called()
            cohort.close.assert_called_once()
        finally:
            for p in reversed(patches):p.stop()


    def test_durable_native_run_marker_lifecycle(self):
        with tempfile.TemporaryDirectory() as root:
            profiles=[Path(root)/name for name in ('a','b')]
            for profile in profiles:
                profile.mkdir()
            markers=m.PendingNativeRun(profiles)
            markers.arm()
            self.assertTrue(all((p/m.PendingNativeRun.NAME).is_file() for p in profiles))
            with self.assertRaisesRegex(RuntimeError, 'requires cleanup review'):
                m.PendingNativeRun(profiles)
            markers.clear()
            self.assertFalse(any((p/m.PendingNativeRun.NAME).exists() for p in profiles))

    def test_markers_not_cleared_if_cleanup_unconfirmed(self):
        cohort=self.fake_cohort()
        writer=Mock()
        marker=Mock()
        session=Mock()
        session.dispose.side_effect=OSError('owned job still alive')
        session.poll.side_effect=RuntimeError('session fault')
        patches=self.patch_environment()
        for p in patches:p.start()
        try:
            with patch.object(m,'verify_paused_unconnected_gt3',return_value={}):
                with self.assertRaisesRegex(RuntimeError, 'cleanup unconfirmed'):
                    m.run_windows_experiment('pcsx2.exe','gt3.iso',['a','b'],
                        confirmed_disposable=True,confirmed_guest_writes=True,
                        pause_confirmation=lambda _:None,cohort_factory=lambda *a,**k:cohort,
                        writer_factory=lambda *a,**k:writer,
                        session_factory=lambda *a,**k:session,marker_factory=lambda roots:marker)
            marker.arm.assert_called_once()
            marker.clear.assert_not_called()
            cohort.close.assert_called_once()
        finally:
            for p in reversed(patches):p.stop()

if __name__=='__main__':
    unittest.main()
