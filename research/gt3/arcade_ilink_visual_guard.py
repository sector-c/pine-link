"""Research-only visual admission for GT3 USA 1.10 Arcade -> I.LINK.

The original 1024x768 Linux/Xvfb software-renderer research profile is
required. Color thresholds were measured from actual fresh screenshots.
A GUI observation is NOT a substitute for guest memory readback or PINE identity.

This module never sends an input or performs guest writes. It rejects unknown
frames rather than guessing how many Down keypresses were accepted.
"""
from dataclasses import dataclass

WIDTH, HEIGHT = 1024, 768
MENU_Y = (187, 248, 308, 368, 428, 488, 550)
ILINK_INDEX = 6


class AmbiguousArcadeFrame(ValueError):
    pass


@dataclass(frozen=True)
class ArcadeSelection:
    index: int
    scores: tuple
    header_score: int

    @property
    def ilink_highlighted(self):
        return self.index == ILINK_INDEX


def _count_pixels(image, rect, accept):
    region = image.crop(rect).convert('RGB')
    pixels = (region.get_flattened_data() if hasattr(region, 'get_flattened_data')
              else region.getdata())
    return sum(bool(accept(r, g, b)) for r, g, b in pixels)


def inspect_arcade_selection(image):
    """Classify an original screen by orange label, fail closed on ambiguity.

    Pixel ROI is *strictly* for an observed 1024x768 window. Another layout,
    renderer, translation or scaled PCSX2 window must use new evidence/ROIs.
    """
    if image.size != (WIDTH, HEIGHT):
        raise AmbiguousArcadeFrame('unknown screenshot size')
    header = _count_pixels(image, (145, 78, 350, 147),
                           lambda r, g, b: r > 148 and r > g + 80 and r > b + 78)
    if header < 3500:
        raise AmbiguousArcadeFrame('not an attested Arcade Mode menu frame')
    scores = tuple(_count_pixels(image, (217, y-16, 506, y+17),
                                  lambda r, g, b: (r > 150 and r > 1.38 * g and
                                                    g > 60 and g > 1.45 * b))
                   for y in MENU_Y)
    high = max(scores)
    idx = scores.index(high)
    runner_up = max((v for i, v in enumerate(scores) if i != idx), default=0)
    if high < 500 or high < runner_up * 2.5:
        raise AmbiguousArcadeFrame('selected menu row is ambiguous')
    return ArcadeSelection(idx, scores, header)


def next_button(observation):
    """Return a *suggested* single input, never send it ourselves."""
    if not isinstance(observation, ArcadeSelection):
        raise AmbiguousArcadeFrame('missing screen observation')
    if observation.index == ILINK_INDEX:
        return None
    return 'Down' if observation.index < ILINK_INDEX else 'Up'
