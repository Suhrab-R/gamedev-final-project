"""The settings screen: sound effect and music volume.

Opened from the title screen's SETTINGS, or the pause menu's SETTINGS
(back_to = the paused playing screen, which it goes back to, still paused).

    SOUND EFFECTS   [-]  # # # # #  [+]
    MUSIC           [-]  # # # # #  [+]
                  [ BACK ]

Each volume is a level from 0 (off) to 5 (the loudest, the default), shown
as five boxes, filled up to the level. Everything is done with the keyboard:
W / S (or UP / DOWN) move between the rows, A / D (or LEFT / RIGHT) move
between the - and + of a row, and ENTER (or SPACE) presses the highlighted
one. ESC (or BACK) goes back. The levels are saved as soon as they change
(core/audio.py change_level), so they're kept next time the game starts.
"""

from pyray import *

from core.audio import MAX_LEVEL
from core.state_machine import GameState
from states.title import HINT_COLOR, TITLE_COLOR, TITLE_OUTLINE_COLOR
from ui.menu import (BUTTON_OUTLINE_COLOR, BUTTON_TEXT_COLOR, MENU_GROUND_HEIGHT, SELECTED_COLOR, SELECTED_GROW,
                     SELECTED_OUTLINE_COLOR, SELECTED_TEXT_COLOR, draw_menu_background, draw_menu_box, draw_panel,
                     move_selection)
from ui.text import draw_text, draw_text_centered, draw_text_outlined

# The rows: (label, which volume it sets in core/audio.py), then the BACK button.
VOLUME_ROWS = (("SOUND EFFECTS", "sfx"), ("MUSIC", "music"))
BACK_ROW = len(VOLUME_ROWS)
MINUS, PLUS = 0, 1  # the columns of a volume row

# Layout (canvas pixels)
PANEL_WIDTH = 860
PANEL_TOP = 190
PANEL_HEIGHT = 290
FIRST_ROW_TOP = PANEL_TOP + 55  # the top of the first row of buttons
ROW_SPACING = 120
LABEL_X = 50  # from the panel's left edge
LABEL_SIZE = 36
BUTTON_SIZE = 70  # the - and + buttons are squares this big
CONTROLS_X = 400  # where the - button starts, from the panel's left edge
LEVEL_BOX_WIDTH = 36
LEVEL_BOX_HEIGHT = 50
LEVEL_BOX_GAP = 10
CONTROL_GAP = 24  # between the - button, the boxes and the + button
SIGN_LENGTH = 26  # the - and + signs are drawn as bars this long...
SIGN_THICKNESS = 6  # ... and this thick (the font's own - and + are tiny)
EMPTY_BOX_COLOR = Color(225, 230, 240, 255)
BACK_WIDTH = 420
BACK_HEIGHT = 76


class SettingsState(GameState):
    def __init__(self, game, back_to=None):
        """back_to: the paused PlayingState to return to, when opened from
        the pause menu (None when opened from the title screen)."""
        super().__init__(game)
        self.back_to = back_to
        self.row = 0
        self.column = PLUS

    @property
    def music(self):
        """The in-game music when opened from the pause menu (it keeps
        playing), the menu music otherwise."""
        return "game" if self.back_to is not None else "menu"

    def update(self, dt):
        game = self.game
        if is_key_pressed(KeyboardKey.KEY_ESCAPE):
            self._go_back()
            return
        # W / S: the row (with its own tick sound).
        self.row = move_selection(self.row, len(VOLUME_ROWS) + 1, game.audio)
        # A / D: - or + (only the volume rows have two).
        if self.row != BACK_ROW:
            column = self.column
            if is_key_pressed(KeyboardKey.KEY_A) or is_key_pressed(KeyboardKey.KEY_LEFT):
                column = MINUS
            if is_key_pressed(KeyboardKey.KEY_D) or is_key_pressed(KeyboardKey.KEY_RIGHT):
                column = PLUS
            if column != self.column:
                self.column = column
                game.audio.play("menu_move")

        if not (is_key_pressed(KeyboardKey.KEY_ENTER) or is_key_pressed(KeyboardKey.KEY_SPACE)):
            return
        if self.row == BACK_ROW:
            self._go_back()
            return
        _, which = VOLUME_ROWS[self.row]
        game.audio.change_level(which, -1 if self.column == MINUS else 1)
        # A sound at the new volume, so the player hears what they picked
        # (the music changes straight away too).
        game.audio.play("menu_select")

    def _go_back(self):
        game = self.game
        game.audio.play("menu_back")
        if self.back_to is not None:
            game.states.change(self.back_to)
        else:
            game.back_to_title()

    def render(self):
        game = self.game
        middle = game.screen_width / 2
        draw_menu_background(game.screen_width, game.screen_height)
        draw_text_outlined("SETTINGS", middle, 60, 72, TITLE_COLOR, TITLE_OUTLINE_COLOR, 4, shadow=6)

        panel_left = int(middle - PANEL_WIDTH / 2)
        draw_panel(panel_left, PANEL_TOP, PANEL_WIDTH, PANEL_HEIGHT)
        levels = {"sfx": game.audio.sfx_level, "music": game.audio.music_level}
        for index, (label, which) in enumerate(VOLUME_ROWS):
            top = FIRST_ROW_TOP + index * ROW_SPACING
            self._draw_volume_row(panel_left, top, label, levels[which], index)

        back_top = PANEL_TOP + PANEL_HEIGHT + 50
        draw_menu_box(middle - BACK_WIDTH / 2, back_top, BACK_WIDTH, BACK_HEIGHT, "BACK", self.row == BACK_ROW)
        draw_text_centered("W / S and A / D to choose,   ENTER to press,   ESC to go back", middle,
                           game.screen_height - MENU_GROUND_HEIGHT / 2 - 11, 22, HINT_COLOR)

    def _draw_volume_row(self, panel_left, top, label, level, row):
        """One row: its label, the - button, the level boxes and the + button."""
        draw_text(label, panel_left + LABEL_X, top + (BUTTON_SIZE - LABEL_SIZE) / 2, LABEL_SIZE,
                  BUTTON_TEXT_COLOR, bold=True)
        x = panel_left + CONTROLS_X
        _draw_sign_button(x, top, False, self.row == row and self.column == MINUS)
        x += BUTTON_SIZE + CONTROL_GAP

        # MAX_LEVEL boxes, the first `level` of them filled in.
        box_top = top + (BUTTON_SIZE - LEVEL_BOX_HEIGHT) / 2
        for number in range(MAX_LEVEL):
            box = Rectangle(x, box_top, LEVEL_BOX_WIDTH, LEVEL_BOX_HEIGHT)
            filled = number < level
            draw_rectangle_rounded(box, 0.3, 6, SELECTED_COLOR if filled else EMPTY_BOX_COLOR)
            draw_rectangle_rounded_lines_ex(box, 0.3, 6, 2, SELECTED_OUTLINE_COLOR if filled else BUTTON_OUTLINE_COLOR)
            x += LEVEL_BOX_WIDTH + LEVEL_BOX_GAP
        x += CONTROL_GAP - LEVEL_BOX_GAP

        _draw_sign_button(x, top, True, self.row == row and self.column == PLUS)


def _draw_sign_button(x, top, plus, selected):
    """A square - or + button (yellow and bigger when highlighted)."""
    draw_menu_box(x, top, BUTTON_SIZE, BUTTON_SIZE, "", selected)
    length = SIGN_LENGTH + (SELECTED_GROW if selected else 0)
    color = SELECTED_TEXT_COLOR if selected else BUTTON_TEXT_COLOR
    center_x, center_y = x + BUTTON_SIZE / 2, top + BUTTON_SIZE / 2
    draw_rectangle_rec(Rectangle(center_x - length / 2, center_y - SIGN_THICKNESS / 2, length, SIGN_THICKNESS), color)
    if plus:
        draw_rectangle_rec(Rectangle(center_x - SIGN_THICKNESS / 2, center_y - length / 2, SIGN_THICKNESS, length),
                           color)
