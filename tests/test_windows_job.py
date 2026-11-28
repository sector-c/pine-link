import sys
import tempfile
import time
from pathlib import Path
import unittest

from platforms.windows_job import launch_owned_job
from platforms.windows_native import process_identity


class JobContractTests(unittest.TestCase):
    def test_rejects_relative_or_missing_executable(self):
        with tempfile.TemporaryDirectory() as directory:
            for command in ([], ['python'], [str(Path(directory)/'missing.exe')]):
                with self.subTest(command=command), self.assertRaises(ValueError):
                    launch_owned_job(command, cwd=directory)


@unittest.skipUnless(sys.platform == 'win32', 'requires native Windows')
class NativeJobTests(unittest.TestCase):
    def test_root_and_descendant_cleanup(self):
        code = ('import pathlib,subprocess,sys,time; '
                'p=subprocess.Popen([sys.executable,"-c","import time; time.sleep(60)"]); '
                'pathlib.Path("child.pid").write_text(str(p.pid)); time.sleep(60)')
        with tempfile.TemporaryDirectory() as directory:
            job = launch_owned_job([sys.executable, '-c', code], cwd=directory)
            try:
                marker = Path(directory)/'child.pid'
                deadline = time.monotonic()+10
                while (not marker.exists() or not marker.read_text()) and time.monotonic()<deadline:
                    time.sleep(.02)
                child = int(marker.read_text())
                self.assertIsNotNone(job.root_identity())
                self.assertEqual(job.root_identity(), process_identity(job.pid))
                self.assertIsNotNone(process_identity(child))
                self.assertEqual(job.active_count(), 2)
                self.assertIsNone(job.root_exit_code())
            finally:
                job.close()
            self.assertIsNone(process_identity(job.pid))
            self.assertIsNone(process_identity(child))
            self.assertEqual(job.active_count(), 0)
            self.assertIsNone(job.root_identity())
            job.close()
