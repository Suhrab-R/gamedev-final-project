"""The how-to-play screen.

It's shown in two places:
- between the character select screen and the level: ENTER (the START GAME
  box) starts the run; ESC goes back to the character select screen.
- from the pause menu's HOW TO PLAY (back_to = the paused playing screen):
  ENTER or ESC (the BACK box) goes back to the run, still paused.

The screen teaches the game with a row of cards (CARDS below): each has a
picture (assets/sprites/how_to_play/<picture>.png, loaded once in
core/assets.py), a title, the keys it uses drawn as little keycaps, and a
short description.
"""

from pyray import *

from core.state_machine import GameState
from states.playing import PlayingState
from states.title import HINT_COLOR, TITLE_COLOR, TITLE_OUTLINE_COLOR
from ui.draw import draw_flag
from ui.menu import (BUTTON_OUTLINE_COLOR, BUTTON_TEXT_COLOR, MENU_GROUND_HEIGHT,
                     draw_menu_background, draw_menu_box, draw_panel)
from ui.text import draw_text, draw_text_centered, draw_text_outlined, measure_text

BOX_WIDTH = 420
BOX_HEIGHT = 76

# The cards, left to right. Each one:
#   title    shown under the picture
#   picture  the file name in assets/sprites/how_to_play/ (without .png)
#   keys     rows of (keys, what they do), drawn as keycaps + a label
#   text     the description under the keys (wrapped to the card's width)
CARDS = [
    {"title": "MOVE & JUMP", "picture": "move",
     "keys": [(["A", "D"], "move"), (["SHIFT"], "run"), (["SPACE"], "jump")],
     "text": "Hold SPACE to jump higher."},
    {"title": "GOBLINS", "picture": "enemies",
     "keys": [(["SPACE"], "hold = big bounce")],
     "text": "Goblins knock you back if they touch you. Land on top of one to stomp it!"},
    {"title": "GREEN BALLS", "picture": "green_balls",
     "keys": [(["L"], "pick up / throw")],
     "text": "Green balls help you solve puzzles and get higher."},
    {"title": "WATCH THE GAPS", "picture": "gaps",
     "keys": [],
     "text": "There are no checkpoints: miss a jump and you can fall a long way back down."},
    {"title": "REACH THE TOP", "picture": "flag",
     "keys": [],
     "text": "Climb all the way up to the flag to win. The clock is running, so go for your best time!"},
]

# Card layout (canvas pixels). The pictures are made 240 x 240, so they're
# drawn at their own size, PICTURE_MARGIN in from the card's edges.
CARD_WIDTH = 280
CARD_HEIGHT = 490
CARD_GAP = 24
CARDS_TOP = 135
PICTURE_SIZE = 240
PICTURE_MARGIN = (CARD_WIDTH - PICTURE_SIZE) // 2
PICTURE_SKY_COLOR = Color(135, 200, 240, 255)  # stands in for a missing picture
CARD_TITLE_SIZE = 30
CARD_TEXT_SIZE = 22
CARD_TEXT_COLOR = Color(70, 85, 115, 255)
LINE_HEIGHT = 27  # pixels from one line of the description to the next

# Keycaps: a rounded white key on a darker base, so it looks pressed-in-able.
KEY_HEIGHT = 32
KEY_PADDING = 11  # pixels of key on each side of its letters
KEY_TEXT_SIZE = 20
KEY_GAP = 6  # between two keys in one row
KEY_ROW_HEIGHT = 40  # from one row of keys to the next
KEY_COLOR = Color(255, 255, 255, 255)
KEY_BASE_COLOR = Color(170, 180, 200, 255)
KEY_DEPTH = 4  # how far the darker base shows below the key


class HowToPlayState(GameState):
    def __init__(self, game, back_to=None):
        """back_to: the paused PlayingState to return to, when opened from
        the pause menu (None when it comes before the run)."""
        super().__init__(game)
        self.back_to = back_to

    @property
    def music(self):
        """The in-game music when opened from the pause menu (it keeps
        playing), the menu music otherwise."""
        return "game" if self.back_to is not None else "menu"

    def update(self, dt):
        game = self.game
        if self.back_to is not None:
            if is_key_pressed(KeyboardKey.KEY_ESCAPE) or is_key_pressed(KeyboardKey.KEY_ENTER):
                game.audio.play("menu_back")
                game.states.change(self.back_to)
            return
        if is_key_pressed(KeyboardKey.KEY_ESCAPE):
            game.audio.play("menu_back")
            from states.character_select import CharacterSelectState  # (imports this file)
            game.states.change(CharacterSelectState(game))
            return
        if is_key_pressed(KeyboardKey.KEY_ENTER):
            game.audio.play("menu_select")
            playing = PlayingState(game)
            if playing.load_error is not None:
                game.show_notice(playing.load_error)  # the level file is broken: stay here
                return
            game.states.change(playing)

    def render(self):
        game = self.game
        middle = game.screen_width / 2
        draw_menu_background(game.screen_width, game.screen_height)
        draw_text_outlined("HOW TO PLAY", middle, 46, 72, TITLE_COLOR, TITLE_OUTLINE_COLOR, 4, shadow=6)
        # The cards, side by side and centered as a group.
        row_width = len(CARDS) * CARD_WIDTH + (len(CARDS) - 1) * CARD_GAP
        left = middle - row_width / 2
        for index, card in enumerate(CARDS):
            self._draw_card(card, left + index * (CARD_WIDTH + CARD_GAP), CARDS_TOP)
        box_top = CARDS_TOP + CARD_HEIGHT + 40
        if self.back_to is not None:
            label, hint = "BACK", "ENTER or ESC to go back to the game"
        else:
            label, hint = "START GAME", "ENTER to start,   ESC to go back to the character select"
        draw_menu_box(middle - BOX_WIDTH / 2, box_top, BOX_WIDTH, BOX_HEIGHT, label, True)
        draw_text_centered(hint, middle, game.screen_height - MENU_GROUND_HEIGHT / 2 - 11, 22, HINT_COLOR)

    def _draw_card(self, card, x, y):
        """One card with its top-left corner at (x, y): picture, title,
        rows of keycaps, then the wrapped description."""
        x, y = int(x), int(y)
        draw_panel(x, y, CARD_WIDTH, CARD_HEIGHT, roundness=0.06)

        # The picture, with a thin outline round it.
        picture_x, picture_y = x + PICTURE_MARGIN, y + PICTURE_MARGIN
        texture = self.game.assets.how_to_play_pictures.get(card["picture"])
        if texture is not None:
            draw_texture(texture, picture_x, picture_y, WHITE)
        else:
            # No picture file yet: plain sky (with the flag on the flag card).
            draw_rectangle(picture_x, picture_y, PICTURE_SIZE, PICTURE_SIZE, PICTURE_SKY_COLOR)
            if card["picture"] == "flag":
                draw_flag(picture_x + 90, picture_y + 50, 80, 140)
        draw_rectangle_lines_ex(Rectangle(picture_x, picture_y, PICTURE_SIZE, PICTURE_SIZE),
                                2, BUTTON_OUTLINE_COLOR)

        center_x = x + CARD_WIDTH / 2
        line_y = picture_y + PICTURE_SIZE + 14
        draw_text_centered(card["title"], center_x, line_y, CARD_TITLE_SIZE, BUTTON_TEXT_COLOR, bold=True)
        line_y += CARD_TITLE_SIZE + 14

        for keys, label in card["keys"]:
            _draw_key_row(keys, label, center_x, line_y)
            line_y += KEY_ROW_HEIGHT
        if card["keys"]:
            line_y += 6  # a little space between the keys and the text

        for line in _wrap(card["text"], PICTURE_SIZE, CARD_TEXT_SIZE):
            draw_text_centered(line, center_x, line_y, CARD_TEXT_SIZE, CARD_TEXT_COLOR)
            line_y += LINE_HEIGHT


def _key_width(key):
    """How wide the keycap for this key's name is."""
    return int(measure_text(key, KEY_TEXT_SIZE, bold=True)) + 2 * KEY_PADDING


def _draw_key_row(keys, label, center_x, top):
    """A row like [A] [D] move, centered on center_x with its top at top."""
    label_gap = 10  # between the last key and the label
    width = (sum(_key_width(key) for key in keys) + KEY_GAP * (len(keys) - 1)
             + label_gap + measure_text(label, CARD_TEXT_SIZE))
    x = int(center_x - width / 2)
    for key in keys:
        key_width = _key_width(key)
        # The darker base first, a few pixels lower, then the white key on it.
        draw_rectangle_rounded(Rectangle(x, top + KEY_DEPTH, key_width, KEY_HEIGHT), 0.3, 6, KEY_BASE_COLOR)
        key_box = Rectangle(x, top, key_width, KEY_HEIGHT)
        draw_rectangle_rounded(key_box, 0.3, 6, KEY_COLOR)
        draw_rectangle_rounded_lines_ex(key_box, 0.3, 6, 2, BUTTON_OUTLINE_COLOR)
        draw_text_centered(key, x + key_width / 2, top + (KEY_HEIGHT - KEY_TEXT_SIZE) / 2,
                           KEY_TEXT_SIZE, BUTTON_TEXT_COLOR, bold=True)
        x += key_width + KEY_GAP
    x += label_gap - KEY_GAP
    draw_text(label, x, top + (KEY_HEIGHT - CARD_TEXT_SIZE) / 2 + 1, CARD_TEXT_SIZE, CARD_TEXT_COLOR)


def _wrap(text, max_width, size):
    """Split text into lines no wider than max_width pixels, breaking
    between words (one word too long for a line gets a line of its own)."""
    lines = []
    line = ""
    for word in text.split():
        candidate = word if not line else line + " " + word
        if line and measure_text(candidate, size) > max_width:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line:
        lines.append(line)
    return lines
