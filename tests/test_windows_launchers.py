"""Windows Start.cmd shell entry point and preserved CLI option regressions."""
from pathlib import Path
from unittest.mock import patch
import contextlib
import io
import unittest

ROOT = Path(__file__).resolve().parents[1]
OBSOLETE = (
    "TEST_COBRA_ALL.cmd",
    "TEST_COBRA_LINK.cmd",
    "TEST_COBRA_READER.cmd",
    "START_RRV_NATIVE.cmd",
    "START_TC3_NATIVE.cmd",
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

    def test_deprecated_test_launchers_are_removed(self):
        self.assertFalse((ROOT / "beta-tests").exists())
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
