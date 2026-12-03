"""Synthetic tests for fail-closed screenshot parsing (no game art committed)."""
import unittest
try:
    from PIL import Image, ImageDraw
except ImportError:  # Pillow is optional in non-visual headless CI.
    Image = ImageDraw = None
from research.gt3.arcade_ilink_visual_guard import (
    inspect_arcade_selection, next_button, AmbiguousArcadeFrame, MENU_Y)


def screen(selected=None, header=True):
    image=Image.new('RGB',(1024,768),(37,35,48))
    draw=ImageDraw.Draw(image)
    if header:draw.rectangle((152,90,344,138),fill=(240,32,30))
    if selected is not None:
        y=MENU_Y[selected]
        draw.rectangle((250,y-12,450,y+12),fill=(232,140,25))
    return image


@unittest.skipUnless(Image is not None, "Pillow is required only for GUI visual test")
class ArcadeVisualGuardTests(unittest.TestCase):
    def test_every_menu_row_classifies(self):
        for selected in range(7):
            with self.subTest(selected=selected):
                obs=inspect_arcade_selection(screen(selected))
                self.assertEqual(obs.index,selected)
                self.assertEqual(obs.ilink_highlighted,selected==6)
                self.assertEqual(next_button(obs),None if selected==6 else 'Down')

    def test_not_arcade_rejected_even_with_orange_row(self):
        with self.assertRaises(AmbiguousArcadeFrame):
            inspect_arcade_selection(screen(6,header=False))

    def test_unselected_menu_rejected(self):
        with self.assertRaises(AmbiguousArcadeFrame):
            inspect_arcade_selection(screen())

    def test_multiple_orange_rows_rejected(self):
        image=screen(6)
        ImageDraw.Draw(image).rectangle((250,MENU_Y[4]-12,450,MENU_Y[4]+12),fill=(232,140,25))
        with self.assertRaises(AmbiguousArcadeFrame):
            inspect_arcade_selection(image)

    def test_unknown_resolution_rejected(self):
        with self.assertRaises(AmbiguousArcadeFrame):
            inspect_arcade_selection(screen(6).resize((800,600)))

    def test_missing_or_untrusted_observation_not_a_keypress(self):
        with self.assertRaises(AmbiguousArcadeFrame):next_button(None)


if __name__=='__main__':unittest.main()
