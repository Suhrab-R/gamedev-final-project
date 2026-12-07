"""Menu pieces shared by the screens: the sky backdrop, buttons, panels
and the pause menu.

Everything is keyboard-only: W / S or UP / DOWN move between buttons, ENTER
picks one, ESC goes back. Each makes a little sound (core/audio.py):
"menu_move", "menu_select" and "menu_back".
"""

from pyray import *

from ui.draw import GROUND_COLOR, GROUND_TOP_COLOR, MUTED_TEXT_COLOR, TEXT_COLOR, draw_sky, make_clouds
from ui.text import draw_text_centered, measure_text

# Buttons: white with dark text; the selected one is a warm yellow (like the
# sun), a little bigger, with dark brown text.
BUTTON_COLOR = Color(255, 255, 255, 245)
BUTTON_OUTLINE_COLOR = Color(120, 140, 175, 255)
BUTTON_TEXT_COLOR = Color(40, 55, 90, 255)
SELECTED_COLOR = Color(255, 200, 60, 255)
SELECTED_OUTLINE_COLOR = Color(150, 90, 20, 255)
SELECTED_TEXT_COLOR = Color(90, 45, 10, 255)
SHADOW_COLOR = Color(20, 40, 80, 70)
SHADOW_OFFSET = 6  # how far below a button or panel its shadow sits
BUTTON_ROUNDNESS = 0.45
SELECTED_GROW = 6  # pixels the selected button grows on every side

# Panels (the pause menu's square, boxes of text): a light whitish grey.
PANEL_COLOR = Color(240, 242, 247, 255)
PANEL_OUTLINE_COLOR = Color(150, 160, 185, 255)

# The menus' backdrop: the level's sky (clouds drifting by at this many
# pixels per second) over a strip of grass.
MENU_CLOUD_DRIFT = 18
MENU_GROUND_HEIGHT = 80
_menu_clouds = []  # made the first time a menu is drawn (see draw_menu_background)


def draw_menu_background(screen_width, screen_height):
    """The sky, sun and slowly drifting clouds, with a grassy ground strip
    along the bottom: the backdrop of every menu screen."""
    if not _menu_clouds:
        _menu_clouds.extend(make_clouds(screen_width, screen_height, -screen_height, seed=3))
    draw_sky(screen_width, screen_height, _menu_clouds, 0.0, get_time() * MENU_CLOUD_DRIFT)
    ground_top = screen_height - MENU_GROUND_HEIGHT
    draw_rectangle(0, ground_top, screen_width, MENU_GROUND_HEIGHT, GROUND_COLOR)
    draw_rectangle(0, ground_top, screen_width, 10, GROUND_TOP_COLOR)


def draw_panel(x, y, width, height, roundness=0.08):
    """A light grey rounded box with a soft shadow, to put text or buttons on."""
    draw_rectangle_rounded(Rectangle(x, y + SHADOW_OFFSET, width, height), roundness, 10, SHADOW_COLOR)
    panel = Rectangle(x, y, width, height)
    draw_rectangle_rounded(panel, roundness, 10, PANEL_COLOR)
    draw_rectangle_rounded_lines_ex(panel, roundness, 10, 2, PANEL_OUTLINE_COLOR)


def draw_menu_box(x, y, width, height, label, selected):
    """One button of a menu, with its label in the middle: white, or yellow
    and a little bigger when it's the selected one. Both have a soft shadow."""
    if selected:
        x, y = x - SELECTED_GROW, y - SELECTED_GROW
        width, height = width + 2 * SELECTED_GROW, height + 2 * SELECTED_GROW
    draw_rectangle_rounded(Rectangle(x, y + SHADOW_OFFSET, width, height), BUTTON_ROUNDNESS, 10, SHADOW_COLOR)
    button = Rectangle(x, y, width, height)
    draw_rectangle_rounded(button, BUTTON_ROUNDNESS, 10, SELECTED_COLOR if selected else BUTTON_COLOR)
    draw_rectangle_rounded_lines_ex(button, BUTTON_ROUNDNESS, 10, 4 if selected else 2,
                                    SELECTED_OUTLINE_COLOR if selected else BUTTON_OUTLINE_COLOR)
    font_size = 34 if selected else 30
    draw_text_centered(label, x + width / 2, y + height / 2 - font_size / 2, font_size,
                       SELECTED_TEXT_COLOR if selected else BUTTON_TEXT_COLOR, bold=True)


# Keycaps (a key's name on a little key, e.g. [ESC]): a rounded white key on
# a darker base, so it looks like it can be pressed. Used by the how-to-play
# cards and the game screen's key hints.
KEY_HEIGHT = 32
KEY_PADDING = 11  # pixels of key on each side of its letters
KEY_TEXT_SIZE = 20
KEY_COLOR = Color(255, 255, 255, 255)
KEY_BASE_COLOR = Color(170, 180, 200, 255)
KEY_DEPTH = 4  # how far the darker base shows below the key


def keycap_width(key):
    """How wide the keycap for this key's name is."""
    return int(measure_text(key, KEY_TEXT_SIZE, bold=True)) + 2 * KEY_PADDING


def draw_keycap(x, top, key):
    """Draw one keycap with its top-left corner at (x, top)."""
    width = keycap_width(key)
    # The darker base first, a few pixels lower, then the white key on it.
    draw_rectangle_rounded(Rectangle(x, top + KEY_DEPTH, width, KEY_HEIGHT), 0.3, 6, KEY_BASE_COLOR)
    key_box = Rectangle(x, top, width, KEY_HEIGHT)
    draw_rectangle_rounded(key_box, 0.3, 6, KEY_COLOR)
    draw_rectangle_rounded_lines_ex(key_box, 0.3, 6, 2, BUTTON_OUTLINE_COLOR)
    draw_text_centered(key, x + width / 2, top + (KEY_HEIGHT - KEY_TEXT_SIZE) / 2, KEY_TEXT_SIZE,
                       BUTTON_TEXT_COLOR, bold=True)


def move_selection(selected, count, audio):
    """W / S or UP / DOWN moves the highlighted box (wrapping around), with
    a tick from audio (core/audio.py) when it moves."""
    before = selected
    if is_key_pressed(KeyboardKey.KEY_W) or is_key_pressed(KeyboardKey.KEY_UP):
        selected = (selected - 1) % count
    if is_key_pressed(KeyboardKey.KEY_S) or is_key_pressed(KeyboardKey.KEY_DOWN):
        selected = (selected + 1) % count
    if selected != before:
        audio.play("menu_move")
    return selected


class PauseMenu:
    """The pause menu: ESC while playing opens it and the game holds still
    (states/playing.py). A light grey square in the middle of the screen
    with a column of boxes:

        CONTINUE GAME   close the menu and carry on (so does ESC)
        SETTINGS        the settings screen; going back from it returns here
        HOW TO PLAY     the how-to-play screen; the same
        QUIT            back to the title screen (the run is lost)
    """

    CONTINUE = "CONTINUE GAME"
    SETTINGS = "SETTINGS"
    HOW_TO_PLAY = "HOW TO PLAY"
    QUIT = "QUIT"
    OPTIONS = (CONTINUE, SETTINGS, HOW_TO_PLAY, QUIT)

    PANEL_SIZE = 560  # the square's width and height
    SHADE_COLOR = Color(10, 20, 45, 120)  # darkens the game behind it
    BOX_WIDTH = 400
    BOX_HEIGHT = 68
    BOX_GAP = 22

    def __init__(self):
        self.open = False
        self.selected = 0

    def update(self, audio):
        """Call every frame (audio: core/audio.py, for the menu sounds).
        Returns the option picked this frame that the playing screen has to
        act on (SETTINGS, HOW_TO_PLAY or QUIT), or None. Opening, closing and
        CONTINUE GAME are handled here."""
        if not self.open:
            if is_key_pressed(KeyboardKey.KEY_ESCAPE):
                self.open = True
                self.selected = 0
                audio.play("menu_select")
            return None
        if is_key_pressed(KeyboardKey.KEY_ESCAPE):
            self.open = False
            audio.play("menu_back")
            return None
        self.selected = move_selection(self.selected, len(self.OPTIONS), audio)
        if not is_key_pressed(KeyboardKey.KEY_ENTER):
            return None
        audio.play("menu_select")
        choice = self.OPTIONS[self.selected]
        if choice == self.CONTINUE:
            self.open = False
            return None
        return choice

    def draw(self, screen_width, screen_height):
        if not self.open:
            return
        draw_rectangle(0, 0, screen_width, screen_height, self.SHADE_COLOR)
        size = self.PANEL_SIZE
        left = screen_width / 2 - size / 2
        top = screen_height / 2 - size / 2
        draw_panel(left, top, size, size)
        draw_text_centered("PAUSED", screen_width / 2, top + 30, 52, TEXT_COLOR, bold=True)
        boxes_top = top + 122
        for index, option in enumerate(self.OPTIONS):
            y = boxes_top + index * (self.BOX_HEIGHT + self.BOX_GAP)
            draw_menu_box(screen_width / 2 - self.BOX_WIDTH / 2, y, self.BOX_WIDTH, self.BOX_HEIGHT,
                          option, index == self.selected)
        draw_text_centered("W / S and ENTER to pick,   ESC to continue",
                           screen_width / 2, top + size - 50, 20, MUTED_TEXT_COLOR)
