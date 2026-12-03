"""Research-only image recognition of GT3 USA 1.10 Arcade I.LINK Battle.

Image evidence is observational, never an admission substitute for live PINE
identity, original code, allocator ownership or stock-VM process checks.
Requires a PIL RGB screenshot with the specific 1024x768 Xvfb window layout
where GT3 renders at 640x448 starting at (98,47). Refuse other layouts.
"""

def _count_red(image, bounds, min_r, delta_green, delta_blue):
    left, top, right, bottom = bounds
    pixels = image.load()
    count = 0
    for y in range(top, bottom, 2):
        for x in range(left, right, 2):
            r, g, b = pixels[x, y][:3]
            count += r > min_r and r > g + delta_green and r > b + delta_blue
    return count * 4


def classify_arcade(image):
    """Only permit controller confirmation when the orange I.LINK row is visible."""
    if image.size != (1024, 768):
        return {'arcade': False, 'ilink_highlight': False,
                'reason': 'unsupported fixed Xvfb screenshot geometry'}
    # Permanent red ARCADE MODE title. Attract/track menus lack this signature.
    red_title = _count_red(image, (155, 70, 500, 140), 135, 65, 55)
    # Red-orange menu selection band at the final i.LINK Battle item.
    red_ilink = _count_red(image, (200, 525, 450, 565), 120, 35, 25)
    # The GT3 red title screen has more red coverage than Arcade's banner.
    arcade = 3000 < red_title < 11000
    return {'arcade': arcade, 'ilink_highlight': arcade and red_ilink > 2500,
            'title_red_pixels_estimate': red_title,
            'ilink_orange_pixels_estimate': red_ilink}
