"""The how-to-play screen.

It's shown in two places:
- between the character select screen and the level: ENTER (the START GAME
  box) starts the run; ESC goes back to the character select screen.
- from the pause menu's HOW TO PLAY (back_to = the paused playing screen):
  ENTER or ESC (the BACK box) goes back to the run, still paused.

For now it only has its heading; the explanation of the controls and
mechanics goes in the empty space under it later.
"""

from pyray import *

from core.state_machine import GameState
from states.playing import PlayingState
from states.title import HINT_COLOR, TITLE_COLOR, TITLE_OUTLINE_COLOR
from ui.menu import MENU_GROUND_HEIGHT, draw_menu_background, draw_menu_box, draw_panel
from ui.text import draw_text_centered, draw_text_outlined

BOX_WIDTH = 420
BOX_HEIGHT = 76
# The panel the explanation will go on.
PANEL_WIDTH = 1100
PANEL_TOP = 150
PANEL_HEIGHT = 470


class HowToPlayState(GameState):
    def __init__(self, game, back_to=None):
        """back_to: the paused PlayingState to return to, when opened from
        the pause menu (None when it comes before the run)."""
        super().__init__(game)
        self.back_to = back_to

    def update(self, dt):
        game = self.game
        if self.back_to is not None:
            if is_key_pressed(KeyboardKey.KEY_ESCAPE) or is_key_pressed(KeyboardKey.KEY_ENTER):
                game.states.change(self.back_to)
            return
        if is_key_pressed(KeyboardKey.KEY_ESCAPE):
            from states.character_select import CharacterSelectState  # (imports this file)
            game.states.change(CharacterSelectState(game))
            return
        if is_key_pressed(KeyboardKey.KEY_ENTER):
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
        # The explanation goes on this panel (to be written).
        draw_panel(middle - PANEL_WIDTH / 2, PANEL_TOP, PANEL_WIDTH, PANEL_HEIGHT, roundness=0.06)
        box_top = PANEL_TOP + PANEL_HEIGHT + 40
        if self.back_to is not None:
            label, hint = "BACK", "ENTER or ESC to go back to the game"
        else:
            label, hint = "START GAME", "ENTER to start,   ESC to go back to the character select"
        draw_menu_box(middle - BOX_WIDTH / 2, box_top, BOX_WIDTH, BOX_HEIGHT, label, True)
        draw_text_centered(hint, middle, game.screen_height - MENU_GROUND_HEIGHT / 2 - 11, 22, HINT_COLOR)
