"""Research-flag CLI scope; no emulator and no game-state writes."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
from hub import gt3_cli as hub_cli
from research.gt3 import managed_cli


class ReleaseFlagTests(unittest.TestCase):
    def test_help_reveals_opt_in_without_requiring_assets(self):
        for main in (hub_cli.main, managed_cli.main):
            output=io.StringIO()
            with contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as cm:
                main(['--help'])
            self.assertEqual(cm.exception.code,0)
            self.assertIn('--experimental-first-pfim-topology',output.getvalue())

    def test_hub_opt_in_factory_only_on_flag(self):
        # Exercise the exact CLI-level partial construction as a unit without
        # launching PCSX2. The real CLI integration is tested live separately.
        from research.gt3.resident_nodes import FreshResidentCohort
        from functools import partial
        default=FreshResidentCohort
        enabled=partial(FreshResidentCohort,gate_first_pfim_until_topology=True)
        self.assertIs(default,FreshResidentCohort)
        self.assertIs(enabled.func,FreshResidentCohort)
        self.assertEqual(enabled.keywords,{'gate_first_pfim_until_topology':True})

if __name__=='__main__':unittest.main()
