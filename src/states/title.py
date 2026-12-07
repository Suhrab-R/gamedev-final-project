"""The title screen: the first thing every player sees.

A column of boxes, picked with W / S or UP / DOWN and ENTER:

    HOST         only when the game was started with --host: host a game on
                 this computer, then choose a character like everyone else
    JOIN LOBBY   type or paste the host's address (states/join.py)
    SETTINGS     not made yet ("coming soon")
    QUIT         close the game (so does ESC on this screen)
"""

from pyray import *

from core.state_machine import GameState
from states.character_select import CharacterSelectState
from states.join import JoinState
from ui.draw import BACKGROUND_COLOR, MUTED_TEXT_COLOR, TEXT_COLOR, draw_text_centered
from ui.menu import ERROR_COLOR, draw_menu_box, move_selection

# The game's name, shown big on this screen and in the window's title bar.
# A placeholder until the real name is decided.
GAME_NAME = "TEMP"

HOST = "HOST"
JOIN = "JOIN LOBBY"
SETTINGS = "SETTINGS"
QUIT = "QUIT"

BOX_WIDTH = 420
BOX_HEIGHT = 76
BOX_GAP = 24
FIRST_BOX_TOP = 330


class TitleState(GameState):
    def __init__(self, game, message=None):
        super().__init__(game)
        # Shown under the boxes, e.g. why hosting didn't work.
        self.message = message

    def enter(self):
        self.options = ([HOST] if self.game.can_host else []) + [JOIN, SETTINGS, QUIT]
        self.selected = 0

    def update(self, dt):
        game = self.game
        if is_key_pressed(KeyboardKey.KEY_ESCAPE):
            game.quit()
            return
        self.selected = move_selection(self.selected, len(self.options))
        if not is_key_pressed(KeyboardKey.KEY_ENTER):
            return

        choice = self.options[self.selected]
        if choice == HOST:
            error = game.host_game()
            if error is not None:
                self.message = error
                return
            game.states.change(CharacterSelectState(game))
        elif choice == JOIN:
            game.states.change(JoinState(game))
        elif choice == SETTINGS:
            game.show_notice("Settings are coming soon")
        else:
            game.quit()

    def render(self):
        game = self.game
        middle = game.screen_width / 2
        clear_background(BACKGROUND_COLOR)
        draw_text_centered(GAME_NAME, middle, 120, 120, TEXT_COLOR)
        draw_text_centered("(working title)", middle, 250, 22, MUTED_TEXT_COLOR)

        for index, option in enumerate(self.options):
            y = FIRST_BOX_TOP + index * (BOX_HEIGHT + BOX_GAP)
            draw_menu_box(middle - BOX_WIDTH / 2, y, BOX_WIDTH, BOX_HEIGHT, option, index == self.selected)

        bottom = FIRST_BOX_TOP + len(self.options) * (BOX_HEIGHT + BOX_GAP)
        if self.message:
            draw_text_centered(self.message, middle, bottom + 10, 22, ERROR_COLOR)
        draw_text_centered("W / S or UP / DOWN to choose,   ENTER to select,   ESC to quit",
                           middle, game.screen_height - 60, 22, MUTED_TEXT_COLOR)
