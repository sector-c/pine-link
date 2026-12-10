"""Host-independent tests of the opt-in Windows preparation contract."""
import tempfile
from pathlib import Path
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from . import automatic_windows as w


class WindowsPreparationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.inspect=patch.object(w.entry,'inspect_elf',side_effect=lambda path:path.read_bytes()).start()
        self.addCleanup(patch.stopall)

    def template(self, role):
        src=self.root/f'source{role}';src.mkdir()
        exe=src/'pcsx2-qt.exe';exe.write_bytes(b'test')
        (src/'inis').mkdir()
        (src/'inis'/'PCSX2.ini').write_text('[UI]\nStartPaused=false\n[EmuCore]\nPINESlot=28011\n[JVS]\nLightgunLinkAs2P=false\n[Hotkeys]\nTogglePause=Keyboard/P\n')
        game_root=self.root/f'game{role}';game_root.mkdir()
        game=game_root/'NM00032.acgame'
        game.write_text('[game]\ngameid=NM00032\nplatform=super256\n[data]\nsubdir=NM00032\nelf=TC4LOAD\nmediasrc=NM00032.chd\n')
        data=game_root/'NM00032';data.mkdir()
        (data/'TC4LOAD').write_bytes(b'original')
        (data/'NM00032.chd').write_bytes(b'HDD')
        (data/'sram.bin').write_bytes(b'sram')
        return exe,game

    def test_copies_are_independent_and_roles_complementary(self):
        copies=[];sources=[]
        for role in (0,1):
            exe,game=self.template(role);sources.append(exe)
            root=self.root/f'copy{role}';root.mkdir()
            copies.append(w.prepare(root,exe,game,role,28011+role))
        plans=w.plans_for(copies,[28011,28012])
        self.assertEqual([p.port for p in plans],[28011,28012])
        self.assertTrue(all('-portable' in p.argv for p in plans))
        self.assertFalse(copies[0][2].samefile(copies[1][2]))
        for exe in sources:
            self.assertIn('StartPaused=false',(exe.parent/'inis'/'PCSX2.ini').read_text())
        copied_sram=copies[0][2].parent/'sram.bin'
        copied_sram.write_bytes(b'changed')
        self.assertEqual((self.root/'game0'/'NM00032'/'sram.bin').read_bytes(),b'sram')

    def test_wrong_platform_rejected(self):
        _,game=self.template(0)
        game.write_text(game.read_text().replace('super256','system256'))
        with self.assertRaisesRegex(RuntimeError,'Super 256'):w.game_elf(game.parent,game)

    def test_nested_portable_layout_not_guessed(self):
        exe,game=self.template(0)
        nested=exe.parent/'PCSX2x6'/'inis';nested.mkdir(parents=True)
        (nested/'PCSX2.ini').write_text('')
        root=self.root/'copy';root.mkdir()
        with self.assertRaisesRegex(RuntimeError,'flat portable'):w.prepare(root,exe,game,0,28011)

    def test_shim_is_exact_qualified_bytes(self):
        self.assertEqual(len(w.qualified_shim()),360)

    def test_nonblocking_shim_is_pinned_and_marked(self):
        from .live_rpc_handoff import NONBLOCKING_MARK
        shim=w.qualified_shim('nonblocking')
        self.assertEqual(len(shim),536);self.assertIn(NONBLOCKING_MARK,shim)
        self.assertNotIn(NONBLOCKING_MARK,w.qualified_shim('poll'))
        with self.assertRaises(RuntimeError):w.qualified_shim('blocking')

    def test_backend_requires_explicit_owned_pair(self):
        cohort=SimpleNamespace(state='running',plans=[])
        with self.assertRaisesRegex(RuntimeError,'explicit owned'):
            w.TC4QualificationBackend(cohort,confirmed=True)
        with self.assertRaisesRegex(RuntimeError,'explicit owned'):
            w.TC4QualificationBackend(cohort)
