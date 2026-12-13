"""Windows Start.cmd shell entry point and preserved CLI option regressions."""
from pathlib import Path
from unittest.mock import patch
import contextlib
import io
import unittest

ROOT = Path(__file__).resolve().parents[1]
OBSOLETE = (
    "TEST_COBRA_EX_READER.cmd",
    "TEST_COBRA_JP_READER.cmd",
    "TEST_COBRA_PRINT.cmd",
    "TEST_COBRA_EX_LINK.cmd",
)
RESEARCH_FLAGS = (
    "--reader-auto --confirm-disposable --seconds 600 --slots 28011",
    "--reader-auto --confirm-disposable --seconds 600 --slots 28012",
    "--cobra-windows-qualification --confirm-disposable --slots 28011 28012",
)


class LauncherTests(unittest.TestCase):
    def test_legacy_launcher_preserves_hub_and_optional_flags(self):
        source = (ROOT / "START_RELAY.cmd").read_text(encoding="utf-8")
        self.assertIn('pushd "%~dp0"', source)
        self.assertIn("where py >nul 2>&1", source)
        self.assertIn("where python >nul 2>&1", source)
        self.assertIn('py -3 "pine_link.py" %PINE_DEFAULT_ARGS% %*', source)
        self.assertIn('python "pine_link.py" %PINE_DEFAULT_ARGS% %*', source)
        self.assertIn("title PiNE.LINK", source)
        self.assertIn("pause >nul", source)
        self.assertIn('if not "%EXITCODE%"=="0"', source)
        self.assertNotIn("--reader-auto", source)
        self.assertNotIn("--cobra-auto", source)
        self.assertNotIn("--confirm-disposable", source)
        self.assertNotIn("--cobra-windows-qualification", source)
        self.assertNotIn("--seconds 600", source)

    def test_default_native_launcher_and_compatibility_alias(self):
        source = (ROOT / "Start.cmd").read_text()
        for command in ('py -3 -m research.native_attach %*',
                        'python -m research.native_attach %*'):
            self.assertIn(command, source)
        self.assertNotIn('"pine_link.py"', source)
        self.assertIn('PINE_COBRA_NATIVE_COMPLETION=nonblocking', source)
        self.assertIn('where python', source)
        self.assertIn('exit /b %EXITCODE%', source)
        alias = (ROOT / "START_NATIVE.cmd").read_text()
        self.assertIn('call "%~dp0Start.cmd" %*', alias)
        self.assertIn('exit /b %ERRORLEVEL%', alias)

    def test_legacy_helpers_do_not_send_hub_options_to_native(self):
        for name in ('TEST_COBRA_ALL.cmd', 'TEST_COBRA_LINK.cmd',
                     'TEST_COBRA_READER.cmd', 'beta-tests/launch_pair.py'):
            source = (ROOT / name).read_text()
            self.assertIn('START_RELAY.cmd', source, name)
            self.assertNotIn('"%~dp0Start.cmd"', source, name)

    def test_windows_cobra_all_is_unbounded_two_reader_ex_qualification(self):
        source=(ROOT / 'TEST_COBRA_ALL.cmd').read_text(encoding='utf-8')
        for term in ('--cobra-windows-qualification', '--reader-auto',
                     '--reader-capture-prints', '--reader-trace-cards',
                     '--confirm-disposable',
                     '--slots 28011 28012', 'choice /C YN'):
            with self.subTest(term=term):
                self.assertIn(term,source)
        self.assertNotIn('--seconds',source)
        self.assertNotIn('--cobra-auto',source)

    def test_cobra_all_autostarts_two_portable_instances_after_hub(self):
        source = (ROOT / "TEST_COBRA_ALL.cmd").read_text(encoding="utf-8")
        for term in (
                r"C:\Games\Emulators\SYS2x6\pcsx2-qt.exe",
                r"C:\Games\Emulators\SYS2x6-P2\pcsx2-qt.exe",
                r"D:\Gaming\ROMs\ARCADE\SYS2X6",
                r"NM00021-EX.acgame", r"NM00021-EX-2P.acgame",
                r"Player2\NM00021-EX-2P.acgame",
                r"_ACGAME\NM00021-EX-2P.acgame",
                r"--slots 28011 28012",
                '-portable -- "%COBRA_P1_ACGAME%"',
                '-portable -- "%COBRA_P2_ACGAME%"',
                'tasklist /FI "IMAGENAME eq pcsx2-qt.exe"',
                'choice /C YN',
        ):
            with self.subTest(term=term):
                self.assertIn(term, source)
        hub = source.index('start "PiNE.LINK Cobra EX"')
        p1 = source.index('start "Cobra EX PCB1"')
        p2 = source.index('start "Cobra EX PCB2"')
        self.assertLess(hub, p1)
        self.assertLess(p1, p2)
        self.assertLess(source.index(':already_running'), len(source))
        self.assertNotIn('-datapath', source)
        self.assertNotIn('--cobra-auto', source)

    def test_cobra_all_clears_choice_errorlevel_before_each_start(self):
        # CHOICE /C YN returns 1 for Y. Windows START preserves the prior
        # ERRORLEVEL on success; without this reset, the first start is
        # misreported as a failure and PCB1/PCB2 never boot.
        source = (ROOT / "TEST_COBRA_ALL.cmd").read_text(encoding="utf-8")
        lines = source.splitlines()
        self.assertIn('choice /C YN', source)
        self.assertIn('if errorlevel 2 exit /b 0', source)
        for title, failure in (
                ('PiNE.LINK Cobra EX', 'pine_start_failed'),
                ('Cobra EX PCB1', 'p1_start_failed'),
                ('Cobra EX PCB2', 'p2_start_failed'),
        ):
            with self.subTest(title=title):
                line = next(i for i, item in enumerate(lines)
                            if item.startswith('start "' + title + '"'))
                self.assertEqual(lines[line - 1].strip(), 'call :reset_errorlevel')
                self.assertEqual(lines[line + 1].strip(),
                                 'if errorlevel 1 goto :' + failure)
        self.assertIn(':reset_errorlevel\nrem START does not clear', source)
        self.assertTrue(source.rstrip().endswith('exit /b 0'))

    def test_cobra_link_autostarts_two_ex_cabinets_without_readers(self):
        source = (ROOT / "TEST_COBRA_LINK.cmd").read_text(encoding="utf-8")
        for term in (
                r"C:\Games\Emulators\SYS2x6\pcsx2-qt.exe",
                r"C:\Games\Emulators\SYS2x6-P2\pcsx2-qt.exe",
                r"D:\Gaming\ROMs\ARCADE\SYS2X6",
                r"NM00021-EX.acgame", r"NM00021-EX-2P.acgame",
                r"Player2\NM00021-EX-2P.acgame",
                r"_ACGAME\NM00021-EX-2P.acgame",
                "--cobra-windows-qualification --confirm-disposable --slots 28011 28012",
                '-portable -- "%COBRA_P1_ACGAME%"',
                '-portable -- "%COBRA_P2_ACGAME%"',
                'tasklist /FI "IMAGENAME eq pcsx2-qt.exe"',
                'if errorlevel 2 exit /b 0',
                'choice /C YN',
        ):
            with self.subTest(term=term):
                self.assertIn(term, source)
        for flag in ('--reader-auto', '--reader-capture-prints', '--reader-trace-cards',
                     '--cobra-auto', '-datapath'):
            with self.subTest(disallowed=flag):
                self.assertNotIn(flag, source)
        lines = source.splitlines()
        indices = []
        for title, failure in (
                ('PiNE.LINK Cobra EX link-only', 'pine_start_failed'),
                ('Cobra EX PCB1', 'p1_start_failed'),
                ('Cobra EX PCB2', 'p2_start_failed'),
        ):
            with self.subTest(title=title):
                line = next(i for i, text in enumerate(lines)
                            if text.startswith('start "' + title + '"'))
                self.assertEqual(lines[line - 1].strip(), 'call :reset_errorlevel')
                self.assertEqual(lines[line + 1].strip(),
                                 'if errorlevel 1 goto :' + failure)
                indices.append(line)
        self.assertEqual(indices, sorted(indices))
        self.assertEqual(len(indices), 3)
        self.assertIn('timeout /T 2 /NOBREAK >nul', source)
        self.assertTrue(source.rstrip().endswith('exit /b 0'))
        self.assertNotIn('--seconds',source)
        self.assertNotIn('call "%~dp0Start.cmd" --cobra-windows-qualification', source)

    def test_windows_qualification_accepts_unbounded_default_and_explicit_bounds(self):
        from hub import cli
        with patch.object(cli.sys, 'platform', 'win32'):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main([
                    '--cobra-windows-qualification', '--confirm-disposable',
                    '--slots', '28011', '28012', '--check-config']), 0)
                self.assertEqual(cli.main([
                    '--cobra-windows-qualification', '--confirm-disposable',
                    '--seconds', '120', '--slots', '28011', '28012',
                    '--check-config']), 0)
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    cli.main(['--cobra-windows-qualification', '--confirm-disposable',
                              '--seconds', '1801', '--check-config'])

    def test_cobra_launchers_distinguish_reader_startup_guidance(self):
        link = (ROOT / "TEST_COBRA_LINK.cmd").read_text(encoding="utf-8")
        combined = (ROOT / "TEST_COBRA_ALL.cmd").read_text(encoding="utf-8")
        self.assertIn('native reader-off settings', link)
        self.assertIn('acknowledge it natively if offered', link)
        self.assertIn('Keep native reader settings enabled', combined)
        self.assertIn('do not skip it', combined)
        self.assertIn('CARD R/W LINK ERROR', link)
        self.assertIn('CARD R/W LINK ERROR', combined)

    def test_reader_test_launcher_combines_capture_and_trace(self):
        launcher=(ROOT / "TEST_COBRA_READER.cmd").read_text(encoding="utf-8")
        self.assertIn("--reader-auto", launcher)
        self.assertIn("--reader-trace-cards", launcher)
        self.assertIn("--reader-capture-prints", launcher)
        self.assertIn("--confirm-disposable", launcher)
        self.assertIn("--slots 28011", launcher)

    def test_deprecated_test_launchers_are_removed(self):
        for name in OBSOLETE:
            with self.subTest(name=name):
                self.assertFalse((ROOT / name).exists())

    def test_start_cmd_default_entry_supports_windows_config_only(self):
        from hub import cli
        with patch.object(cli.sys, 'platform', 'win32'):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(['--check-config']), 0)

    def test_research_modes_remain_available_through_main_entry(self):
        """Removing obsolete .cmd wrappers must not remove their CLI options."""
        from hub import cli
        for flags in RESEARCH_FLAGS:
            with self.subTest(flags=flags), patch.object(cli.sys, 'platform', 'win32'):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(cli.main(flags.split() + ["--check-config"]), 0)


if __name__ == "__main__":
    unittest.main()
