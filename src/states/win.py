"""The win screen, after the player reaches the flag: the run's time.
ENTER goes back to the title screen.

The music stops while the flag's sound (played as the player touches it)
finishes, then the menu music starts after QUIET_SECONDS."""

from pyray import *

from core.state_machine import GameState
from states.title import HINT_COLOR, TITLE_OUTLINE_COLOR
from ui.draw import MUTED_TEXT_COLOR, TEXT_COLOR, format_time
from ui.menu import MENU_GROUND_HEIGHT, draw_menu_background, draw_panel
from ui.text import draw_text_centered, draw_text_outlined

WIN_COLOR = Color(255, 205, 60, 255)  # gold
PANEL_WIDTH = 520
PANEL_HEIGHT = 200
PANEL_TOP = 400
QUIET_SECONDS = 4.0  # the flag's sound is about 3.5 s long


class WinState(GameState):
    def __init__(self, game, run_time):
        super().__init__(game)
        self.run_time = run_time  # seconds the run took
        self.time_here = 0.0  # seconds since this screen opened

    @property
    def music(self):
        """Silence while the flag's sound plays, then the menu music."""
        return "menu" if self.time_here >= QUIET_SECONDS else None

    def update(self, dt):
        self.time_here += dt
        if is_key_pressed(KeyboardKey.KEY_ENTER):
            self.game.audio.play("menu_select")
            self.game.back_to_title()

    def render(self):
        game = self.game
        middle = game.screen_width / 2
        draw_menu_background(game.screen_width, game.screen_height)
        draw_text_outlined("YOU WIN!", middle, 170, 140, WIN_COLOR, TITLE_OUTLINE_COLOR, 6, shadow=10)
        draw_panel(middle - PANEL_WIDTH / 2, PANEL_TOP, PANEL_WIDTH, PANEL_HEIGHT)
        draw_text_centered("You reached the top in", middle, PANEL_TOP + 30, 30, MUTED_TEXT_COLOR)
        draw_text_centered(format_time(self.run_time), middle, PANEL_TOP + 76, 96, TEXT_COLOR, bold=True)
        draw_text_centered("ENTER to go back to the title screen", middle,
                           game.screen_height - MENU_GROUND_HEIGHT / 2 - 11, 22, HINT_COLOR)
