"""GT3 boot integration must not silently enable an experimental route."""
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from hub.cli import main


class StartupCliTests(unittest.TestCase):
    def test_requires_workspace_for_startup_observation(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            main(['--gt3-startup-observe','--check-config'])
        self.assertEqual(error.exception.code, 2)

    def test_requires_explicit_research_consent(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                main(['--gt3-game-workspace',tmp,'--gt3-prepare-iso',
                      str(Path(tmp)/'gt3.iso'),'--check-config'])
        self.assertEqual(error.exception.code, 2)

    def test_observation_check_config_performs_no_staging(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            self.assertEqual(main(['--gt3-game-workspace',tmp,
                                   '--gt3-startup-observe','--check-config']),0)
            self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_bad_slot_or_orphan_consent_rejected_before_ipc(self):
        for args in ([ '--gt3-prepare-slot', '9'],
                     [ '--gt3-prepare-experimental' ],
                     [ '--gt3-profile-source', '/missing']):
            with self.subTest(args=args),redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    main(args + ['--check-config'])
                self.assertEqual(error.exception.code,2)


if __name__ == '__main__': unittest.main()
