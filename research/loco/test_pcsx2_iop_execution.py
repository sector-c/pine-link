"""IOP startup mode evidence is advisory, not permission for guest writes."""
import os
from pathlib import Path
import tempfile
import unittest
from .pcsx2_iop_execution import inspect_linux_iop_mode, _read_mode


class IopModeTests(unittest.TestCase):
    def make_profile(self,root,*,interp=True,log_interp=True):
        root=Path(root);(root/'inis').mkdir(parents=True,exist_ok=True)
        (root/'logs').mkdir(exist_ok=True)
        (root/'inis'/'PCSX2.ini').write_text('[EmuCore/CPU/Recompiler]\nEnableIOP = '+('false' if interp else 'true')+'\n')
        (root/'logs'/'emulog.txt').write_text('PCSX2x6 v0.2.22\n'+(
            '[Unsafe Settings] IOP Recompiler is not enabled\n' if log_interp else ''))
        return root/'inis'/'PCSX2.ini',root/'logs'/'emulog.txt'

    def test_interpreter_requires_both_config_and_original_emulator_log(self):
        with tempfile.TemporaryDirectory() as td:
            ini,log=self.make_profile(td)
            self.assertEqual(_read_mode(ini,log,process_start_wall=ini.stat().st_mtime,
                          expected_uid=os.getuid()).mode,'interpreter')

    def test_jit_setting_is_not_misreported_as_interpreter(self):
        with tempfile.TemporaryDirectory() as td:
            ini,log=self.make_profile(td,interp=False,log_interp=False)
            self.assertEqual(_read_mode(ini,log,process_start_wall=ini.stat().st_mtime,
                          expected_uid=os.getuid()).mode,'recompiler')

    def test_disagreement_fails_closed(self):
        for setting,logged in ((True,False),(False,True)):
            with self.subTest(setting=setting,logged=logged),tempfile.TemporaryDirectory() as td:
                ini,log=self.make_profile(td,interp=setting,log_interp=logged)
                self.assertEqual(_read_mode(ini,log,process_start_wall=ini.stat().st_mtime,
                                 expected_uid=os.getuid()).mode,'unverified')

    def test_config_changed_after_boot_is_not_attestation(self):
        with tempfile.TemporaryDirectory() as td:
            ini,log=self.make_profile(td)
            self.assertEqual(_read_mode(ini,log,process_start_wall=ini.stat().st_mtime-5,
                             expected_uid=os.getuid()).mode,'unverified')

    def test_stale_log_and_unknown_executable_are_refused(self):
        with tempfile.TemporaryDirectory() as td:
            ini,log=self.make_profile(td)
            log.write_text('PCSX2 unknown\nIOP Recompiler is not enabled\n')
            self.assertEqual(_read_mode(ini,log,process_start_wall=ini.stat().st_mtime,
                             expected_uid=os.getuid()).mode,'unverified')

    def test_symlinked_ini_is_refused(self):
        with tempfile.TemporaryDirectory() as td:
            ini,log=self.make_profile(td)
            backup=ini.parent/'saved.ini';ini.rename(backup);ini.symlink_to(backup)
            self.assertEqual(_read_mode(ini,log,process_start_wall=backup.stat().st_mtime,
                             expected_uid=os.getuid()).mode,'unverified')

    def test_wrong_generation_before_proc_inspection(self):
        self.assertEqual(inspect_linux_iop_mode(1,0).mode,'unverified')

    def test_truncated_proc_stat_refused(self):
        with tempfile.TemporaryDirectory() as td:
            proc=Path(td)/'111';proc.mkdir();(proc/'stat').write_text('111 (pcsx2) S 0')
            self.assertEqual(inspect_linux_iop_mode(111,20,proc_root=td).mode,'unverified')


if __name__=='__main__':unittest.main()
