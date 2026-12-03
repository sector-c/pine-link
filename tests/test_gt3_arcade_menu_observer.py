"""Snapshot-backed diagnostic classifications for the live no-pnach runner."""
import unittest
import os
from pathlib import Path
from PIL import Image
from research.gt3.arcade_menu_observer import classify_arcade

ROOT = Path(os.environ.get('GT3_ARCADE_SCREENSHOT_ROOT', '/tmp/gt3-fileless-dual-serial-v2'))

class ArcadeMenuObserverTests(unittest.TestCase):
    def test_classification_of_previous_disposable_live_snapshots(self):
        examples = [('highlight-0.png',True,False),
                    ('ready-0.png',True,True),
                    ('after-allocator-and-arm-0.png',False,False)]
        if not all((ROOT/name).exists() for name,_,_ in examples):
            self.skipTest('research screenshots unavailable')
        for name, arcade, highlighted in examples:
            with self.subTest(name=name):
                actual=classify_arcade(Image.open(ROOT/name).convert('RGB'))
                self.assertEqual((actual['arcade'],actual['ilink_highlight']),
                                 (arcade,highlighted))

    def test_original_red_main_title_not_arcade_menu(self):
        title=Path('/tmp/gt3-fileless-one-installer/first-check0.png')
        if not title.exists():self.skipTest('single original-title screenshot unavailable')
        self.assertFalse(classify_arcade(Image.open(title).convert('RGB'))['arcade'])

    def test_black_screen_never_treated_as_arcade(self):
        image=Image.new('RGB',(1024,768),'black')
        self.assertEqual(classify_arcade(image)['ilink_highlight'],False)

    def test_wrong_resolution_refused(self):
        image=Image.new('RGB',(640,448),'red')
        self.assertFalse(classify_arcade(image)['arcade'])

if __name__=='__main__':unittest.main()
