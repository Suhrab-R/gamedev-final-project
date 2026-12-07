"""The game's font, and the text drawing every screen uses.

The font is Fredoka (assets/fonts/, SIL Open Font License, see OFL.txt
there): a rounded, friendly font, in SemiBold for normal text and Bold for
titles and buttons. draw_text() and measure_text() here take the same
arguments as raylib's own ones (which use raylib's small built-in pixel
font), so a screen just imports these after "from pyray import *" and the
names point here instead.

A font is turned into a picture of its letters once, at a fixed pixel size,
and text is drawn by scaling that picture. Scaling it down a lot makes the
letters grainy, so each font is loaded at a few sizes and every piece of
text uses the smallest one that is at least as big as it (FONT_SIZES).
"""

import pyray as rl

from core.assets import ASSETS_DIR

FONTS_DIR = ASSETS_DIR / "fonts"
REGULAR_FILE = "Fredoka-SemiBold.ttf"
BOLD_FILE = "Fredoka-Bold.ttf"
FONT_SIZES = (24, 48, 96, 160)  # the sizes each font is loaded at (pixels)
# Extra space between letters, as a fraction of the text size.
LETTER_SPACING = 0.02

# The characters loaded from the font: the usual 95 ASCII ones (space to ~)
# plus a dotless i, so the title can put a green ball where the i's dot goes
# (states/title.py). Other characters would draw as "?".
DOTLESS_I = "ı"
CHARACTERS = [chr(code) for code in range(32, 127)] + [DOTLESS_I]
# A C array of their code numbers for raylib, kept in this variable so it
# stays alive (an array made inline would be freed before raylib reads it).
_CODEPOINTS = rl.ffi.new("int[]", [ord(character) for character in CHARACTERS])

# (bold, size) -> Font, filled by load_fonts(). Empty = raylib's built-in font.
_fonts = {}


def load_fonts():
    """Load the fonts (after the window exists; core/game.py does it once).
    A missing font file falls back to raylib's built-in font."""
    for bold, file_name in ((False, REGULAR_FILE), (True, BOLD_FILE)):
        path = FONTS_DIR / file_name
        if not path.exists():
            print(f"Font missing, using the built-in one: {path}")
            continue
        for size in FONT_SIZES:
            font = rl.load_font_ex(str(path), size, rl.ffi.cast("int *", _CODEPOINTS), len(CHARACTERS))
            # Smooth scaling, so letters drawn a bit smaller than loaded stay clean.
            rl.set_texture_filter(font.texture, rl.TextureFilter.TEXTURE_FILTER_BILINEAR)
            _fonts[(bold, size)] = font


def unload_fonts():
    for font in _fonts.values():
        rl.unload_font(font)
    _fonts.clear()


def _font(size, bold):
    """The loaded font closest above size (or the biggest one)."""
    for loaded_size in FONT_SIZES:
        if loaded_size >= size and (bold, loaded_size) in _fonts:
            return _fonts[(bold, loaded_size)]
    biggest = [font for (is_bold, _), font in sorted(_fonts.items()) if is_bold == bold]
    return biggest[-1] if biggest else rl.get_font_default()


def draw_text(text, x, y, size, color, bold=False):
    """Draw text with its top-left corner at (x, y), size pixels tall."""
    rl.draw_text_ex(_font(size, bold), text, rl.Vector2(x, y), size, size * LETTER_SPACING, color)


def measure_text(text, size, bold=False):
    """How wide text is when drawn at size (pixels)."""
    return rl.measure_text_ex(_font(size, bold), text, size, size * LETTER_SPACING).x


def draw_text_centered(text, center_x, y, size, color, bold=False):
    """Draw text horizontally centered on center_x, its top at y."""
    draw_text(text, center_x - measure_text(text, size, bold) / 2, y, size, color, bold)


def draw_text_outlined(text, center_x, y, size, color, outline_color, thickness, shadow=0, bold=True):
    """Big centered text with an outline all round it (and optionally a
    drop shadow shadow pixels down), for titles: the text drawn in the
    outline color at 8 small offsets, then on top in its own color."""
    left = center_x - measure_text(text, size, bold) / 2
    if shadow:
        for dx, dy in _OFFSETS:
            draw_text(text, left + dx * thickness, y + shadow + dy * thickness, size, rl.Color(0, 0, 0, 70), bold)
    for dx, dy in _OFFSETS:
        draw_text(text, left + dx * thickness, y + dy * thickness, size, outline_color, bold)
    draw_text(text, left, y, size, color, bold)


_OFFSETS = ((-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1))
