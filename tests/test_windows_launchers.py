"""Windows double-click launcher safety and CLI argument regression tests."""
from pathlib import Path
from unittest.mock import patch
import contextlib
import io
import unittest

ROOT = Path(__file__).resolve().parents[1]
FILES = {
    "TEST_COBRA_EX_READER.cmd": ("--reader-auto --confirm-disposable --seconds 600 --slots 28011",),
    "TEST_COBRA_JP_READER.cmd": ("--reader-auto --confirm-disposable --seconds 600 --slots 28012",),
    "TEST_COBRA_EX_LINK.cmd": ("--cobra-windows-qualification --confirm-disposable --seconds 180 --slots 28011 28012",),
}

class LauncherTests(unittest.TestCase):
    def test_launchers_keep_window_open_and_find_python(self):
        for name, (flags,) in FILES.items():
            with self.subTest(name=name):
                code = (ROOT / name).read_text(encoding="utf-8")
                self.assertIn('pushd "%~dp0"', code)
                self.assertIn("where py >nul 2>&1", code)
                self.assertIn("where python >nul 2>&1", code)
                self.assertIn("pause >nul", code)
                self.assertIn("py -3 pine_link.py " + flags, code)
                self.assertIn("python pine_link.py " + flags, code)
                self.assertNotIn("--reader-auto --cobra-windows-qualification", code)

    def test_launchers_are_valid_bounded_windows_cli_configs(self):
        from hub import cli
        for name, (flags,) in FILES.items():
            with self.subTest(name=name), patch.object(cli.sys, 'platform', 'win32'):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(cli.main(flags.split() + ["--check-config"]), 0)


if __name__ == "__main__":
    unittest.main()
