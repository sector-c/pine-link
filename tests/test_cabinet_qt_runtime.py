"""Qt runtime preservation for private Cobra cabinet copies."""
import tempfile
import unittest
from pathlib import Path

from cabinet_prepare import checked, runtime_files


class QtRuntimePackagingTests(unittest.TestCase):
    def test_qt_conf_and_qtplugins_platform_dll_follow_executable(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            exe = root/'pcsx2-qt.exe'
            exe.write_bytes(b'owned executable fixture')
            (root/'qt.conf').write_text('[Paths]\nPlugins=QTPlugins\n')
            plugin = root/'QTPlugins'/'platforms'/'qwindows.dll'
            plugin.parent.mkdir(parents=True)
            plugin.write_bytes(b'qt platform fixture')
            (root/'QTPlugins'/'imageformats').mkdir()
            (root/'QTPlugins'/'imageformats'/'qjpeg.dll').write_bytes(b'image plugin')
            expected = {Path('pcsx2-qt.exe'), Path('qt.conf'),
                        Path('QTPlugins/platforms/qwindows.dll'),
                        Path('QTPlugins/imageformats/qjpeg.dll')}
            result = dict((dest, source) for source, dest in runtime_files(exe))
            self.assertEqual(set(result), expected)
            self.assertEqual(result[Path('qt.conf')].read_bytes(), b'[Paths]\nPlugins=QTPlugins\n')
            self.assertEqual(result[Path('QTPlugins/platforms/qwindows.dll')].read_bytes(), b'qt platform fixture')

    def test_optional_qt_metadata_absent_does_not_break_other_emulators(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            exe = root/'pcsx2x6.exe'
            exe.write_bytes(b'exe fixture')
            (root/'libEGL.dll').write_bytes(b'dll fixture')
            result = {dest for _, dest in runtime_files(exe)}
            self.assertEqual(result, {Path('pcsx2x6.exe'), Path('libEGL.dll')})

    def test_qt_plugin_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            exe = root/'pcsx2-qt.exe'
            exe.write_bytes(b'exe fixture')
            (root/'QTPlugins').mkdir()
            target = root/'target.dll'
            target.write_bytes(b'not an independent fixture')
            try:
                (root/'QTPlugins'/'qwindows.dll').symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest('host cannot create file symlinks')
            with self.assertRaises(ValueError):
                list(runtime_files(exe))


if __name__ == '__main__':
    unittest.main()
