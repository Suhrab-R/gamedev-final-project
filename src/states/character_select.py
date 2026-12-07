"""Pick a character (after the title screen).

Every character is shown twice, in two rows: its blue version on top and
its red version underneath. (The two colors were the teams of the
multiplayer version that was cut; both are kept as a choice.)

A / D or LEFT / RIGHT moves along a row, W / S or UP / DOWN switches row,
ENTER or SPACE picks the highlighted card and goes on to the how-to-play
screen. ESC goes back to the title screen.
"""

from pyray import *

from core.state_machine import GameState
from entities.player import COLORS, hitbox_size
from states.how_to_play import HowToPlayState
from states.title import HINT_COLOR, TITLE_COLOR, TITLE_OUTLINE_COLOR
from ui.draw import MUTED_TEXT_COLOR, PLAYER_COLORS, TEXT_COLOR
from ui.menu import MENU_GROUND_HEIGHT, PANEL_COLOR, PANEL_OUTLINE_COLOR, SHADOW_COLOR, draw_menu_background
from ui.text import draw_text_centered, draw_text_outlined

# Layout of the character cards
CARD_WIDTH = 220
CARD_HEIGHT = 260
CARD_GAP = 40
FIRST_ROW_TOP = 160
ROW_GAP = 34
PREVIEW_HEIGHT = 140  # the character is drawn bigger here than in game
CARD_ROUNDNESS = 0.12
SELECTED_GROW = 8  # pixels the selected card grows on every side
SELECTED_CARD_COLOR = Color(255, 248, 225, 255)


class CharacterSelectState(GameState):
    def enter(self):
        # Start on the card picked last time (e.g. after quitting a run).
        self.column = self.game.character_index
        self.row = COLORS.index(self.game.color)

    def update(self, dt):
        game = self.game
        if is_key_pressed(KeyboardKey.KEY_ESCAPE):
            game.audio.play("menu_back")
            game.back_to_title()
            return

        count = len(game.characters)
        before = (self.column, self.row)
        if is_key_pressed(KeyboardKey.KEY_LEFT) or is_key_pressed(KeyboardKey.KEY_A):
            self.column = (self.column - 1) % count
        if is_key_pressed(KeyboardKey.KEY_RIGHT) or is_key_pressed(KeyboardKey.KEY_D):
            self.column = (self.column + 1) % count
        if (is_key_pressed(KeyboardKey.KEY_UP) or is_key_pressed(KeyboardKey.KEY_W)
                or is_key_pressed(KeyboardKey.KEY_DOWN) or is_key_pressed(KeyboardKey.KEY_S)):
            self.row = 1 - self.row  # only two rows, so up and down both switch
        if (self.column, self.row) != before:
            game.audio.play("menu_move")
        if is_key_pressed(KeyboardKey.KEY_ENTER) or is_key_pressed(KeyboardKey.KEY_SPACE):
            game.audio.play("menu_select")
            game.character_index = self.column
            game.color = COLORS[self.row]
            game.states.change(HowToPlayState(game))

    def render(self):
        game = self.game
        width = game.screen_width
        draw_menu_background(width, game.screen_height)
        draw_text_outlined("CHOOSE YOUR CHARACTER", width / 2, 50, 64, TITLE_COLOR, TITLE_OUTLINE_COLOR, 4,
                           shadow=6)
        for row, color in enumerate(COLORS):
            self._draw_row(row, color, FIRST_ROW_TOP + row * (CARD_HEIGHT + ROW_GAP), width)
        draw_text_centered("A / D and W / S to choose,   ENTER or SPACE to confirm,   ESC to go back",
                           width / 2, game.screen_height - MENU_GROUND_HEIGHT / 2 - 11, 22, HINT_COLOR)

    def _draw_row(self, row, color, top, screen_width):
        """One row of cards: every character in one color."""
        characters = self.game.characters
        # Keep the in-game hitbox's proportions, just scaled up.
        width, height = hitbox_size(self.game.settings)
        preview_width = PREVIEW_HEIGHT * width / height
        total_width = len(characters) * CARD_WIDTH + (len(characters) - 1) * CARD_GAP
        left = (screen_width - total_width) / 2

        for column, character in enumerate(characters):
            card_x = left + column * (CARD_WIDTH + CARD_GAP)
            is_selected = column == self.column and row == self.row
            card = Rectangle(card_x, top, CARD_WIDTH, CARD_HEIGHT)
            if is_selected:
                # Bigger, warmer and outlined in the character's color.
                card = Rectangle(card.x - SELECTED_GROW, card.y - SELECTED_GROW,
                                 card.width + 2 * SELECTED_GROW, card.height + 2 * SELECTED_GROW)
            draw_rectangle_rounded(Rectangle(card.x, card.y + 6, card.width, card.height), CARD_ROUNDNESS, 10,
                                   SHADOW_COLOR)
            draw_rectangle_rounded(card, CARD_ROUNDNESS, 10, SELECTED_CARD_COLOR if is_selected else PANEL_COLOR)
            if is_selected:
                draw_rectangle_rounded_lines_ex(card, CARD_ROUNDNESS, 10, 6, PLAYER_COLORS[color])
            else:
                draw_rectangle_rounded_lines_ex(card, CARD_ROUNDNESS, 10, 2, PANEL_OUTLINE_COLOR)

            preview_x = card_x + (CARD_WIDTH - preview_width) / 2
            self.game.draw_player_character(character["id"], preview_x, top + 35, preview_width,
                                            PREVIEW_HEIGHT, color)
            name_color = TEXT_COLOR if is_selected else MUTED_TEXT_COLOR
            draw_text_centered(character["name"], card_x + CARD_WIDTH / 2, top + CARD_HEIGHT - 62, 30, name_color,
                               bold=True)
