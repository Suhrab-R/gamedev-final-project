"""Connect to the host and pick a character (after the title screen).

The host has already put the player on a team, so the characters are shown
in that team's color. After the player confirms a character, a name box
appears under the cards and the highlight moves to it (ESC moves it back to
the cards to pick another character). ENTER with a name
typed sends both to the host, and the game moves to PlayingState (the
lobby) once the host's player list shows they were accepted.

While still connecting, ESC goes back to the join screen, and so does a
failed connection (with the reason). Once connected, ESC asks "Leave the
game?" first.
"""

from pyray import *

from core.state_machine import GameState
from entities.player import NAME_CHARACTERS, NAME_MAX_LENGTH, hitbox_size
from states.playing import PlayingState
from ui.draw import (
    BACKGROUND_COLOR, MUTED_TEXT_COLOR, TEAM_COLORS, TEXT_COLOR,
    draw_disconnected_overlay, draw_text_centered,
)
from ui.menu import LeavePrompt, TextBox

# Layout of the character cards
CARD_WIDTH = 220
CARD_HEIGHT = 260
CARD_GAP = 40
CARD_TOP = 230
PREVIEW_HEIGHT = 140  # the shape is drawn bigger here than in game
NAME_BOX_WIDTH = 360
NAME_BOX_HEIGHT = 60


class CharacterSelectState(GameState):
    def enter(self):
        self.selected = 0
        self.confirmed = False  # True once the choice is sent to the host
        self.name_box = None  # the name box (a TextBox) while it's open
        self.leave_prompt = LeavePrompt(self.game.session.is_host)

    def update(self, dt):
        game = self.game
        session = game.session
        me = game.my_player()

        if session.my_id is None:
            # Still connecting. A failed connection, or ESC, goes back to the join screen.
            if session.disconnect_reason:
                game.back_to_join(session.disconnect_reason)
            elif is_key_pressed(KeyboardKey.KEY_ESCAPE):
                game.back_to_join(None)
            return

        if session.disconnect_reason:
            # The host has gone: ENTER goes back to the title screen.
            if is_key_pressed(KeyboardKey.KEY_ENTER):
                game.back_to_title()
            return

        if self.name_box is not None:
            self._update_name_box()
            return

        # ESC: "Leave the game?" While it's open, the keys don't pick characters.
        if self.leave_prompt.update():
            game.back_to_title()
            return
        if self.leave_prompt.open:
            return

        # The host accepted the choice: go into the game.
        if me is not None and me.character is not None:
            game.states.change(PlayingState(game))
            return

        # Nothing more to do after confirming.
        if self.confirmed:
            return

        count = len(game.characters)
        if is_key_pressed(KeyboardKey.KEY_LEFT) or is_key_pressed(KeyboardKey.KEY_A):
            self.selected = (self.selected - 1) % count
        if is_key_pressed(KeyboardKey.KEY_RIGHT) or is_key_pressed(KeyboardKey.KEY_D):
            self.selected = (self.selected + 1) % count
        if is_key_pressed(KeyboardKey.KEY_ENTER) or is_key_pressed(KeyboardKey.KEY_SPACE):
            # Character picked: now the name. (It starts with the last name
            # typed, e.g. after leaving a game and joining another.)
            self.name_box = TextBox(game.player_name, allowed=NAME_CHARACTERS, max_length=NAME_MAX_LENGTH)

    def _update_name_box(self):
        """Typing a name. ESC closes the box (back to picking a character);
        ENTER, once something is typed, sends the character and name to the host."""
        game = self.game
        if is_key_pressed(KeyboardKey.KEY_ESCAPE):
            self.name_box = None
            return
        self.name_box.update()
        game.player_name = self.name_box.text
        name = self.name_box.text.strip()
        if is_key_pressed(KeyboardKey.KEY_ENTER) and name:
            game.session.choose_character(game.characters[self.selected]["id"], name)
            self.name_box = None
            self.confirmed = True

    def render(self):
        game = self.game
        session = game.session
        width, height = game.screen_width, game.screen_height
        clear_background(BACKGROUND_COLOR)

        if session.my_id is None:
            # Still waiting for the host's welcome message (or hosting failed).
            if session.disconnect_reason:
                draw_disconnected_overlay(session.disconnect_reason, width, height)
            else:
                draw_text_centered(f"Connecting to the game at {session.address}...",
                                   width / 2, height / 2 - 15, 30, TEXT_COLOR)
                draw_text_centered("ESC to cancel", width / 2, height / 2 + 30, 22, MUTED_TEXT_COLOR)
            return

        team = session.my_team
        team_color = TEAM_COLORS[team]

        # Header: title, team banner and host notice
        draw_text_centered("CHOOSE YOUR CHARACTER", width / 2, 60, 40, TEXT_COLOR)
        draw_text_centered(f"You are on TEAM {team.upper()}", width / 2, 120, 30, team_color)
        me = game.my_player()
        if me is not None and me.is_host:
            draw_text_centered(f"You are hosting. Players join with the address  {session.address}   "
                               "(Ctrl+C to copy)", width / 2, 160, 22, MUTED_TEXT_COLOR)

        self._draw_cards(team, width)

        # Under the cards: the name box while typing a name, otherwise the
        # controls (or a waiting message after confirming).
        if self.name_box is not None:
            self._draw_name_box(team, width)
        else:
            if self.confirmed:
                footer = "Waiting for the host..."
            else:
                footer = "A / D or LEFT / RIGHT to choose,  ENTER or SPACE to confirm"
            draw_text_centered(footer, width / 2, CARD_TOP + CARD_HEIGHT + 60, 22, TEXT_COLOR)

        self.leave_prompt.draw(width, height)
        if session.disconnect_reason:
            draw_disconnected_overlay(session.disconnect_reason, width, height)

    def _draw_name_box(self, team, screen_width):
        """The name box under the character cards, with the selection
        highlight (the team-colored outline) on it while it's open."""
        top = CARD_TOP + CARD_HEIGHT + 40
        draw_text_centered("ENTER YOUR NAME", screen_width / 2, top, 30, TEXT_COLOR)
        box_x = screen_width / 2 - NAME_BOX_WIDTH / 2
        box_y = top + 45
        self.name_box.draw(box_x, box_y, NAME_BOX_WIDTH, NAME_BOX_HEIGHT, "Your name",
                           outline_color=TEAM_COLORS[team], outline_thickness=6)
        count = f"{len(self.name_box.text)} / {NAME_MAX_LENGTH}"
        draw_text(count, int(box_x + NAME_BOX_WIDTH - measure_text(count, 18)), int(box_y + NAME_BOX_HEIGHT + 8), 18,
                  MUTED_TEXT_COLOR)
        draw_text_centered("ENTER to join the lobby,   ESC to pick another character",
                           screen_width / 2, box_y + NAME_BOX_HEIGHT + 40, 22, TEXT_COLOR)

    def _draw_cards(self, team, screen_width):
        characters = self.game.characters
        # Keep the in-game hitbox's proportions, just scaled up.
        width, height = hitbox_size(self.game.settings)
        preview_width = PREVIEW_HEIGHT * width / height
        total_width = len(characters) * CARD_WIDTH + (len(characters) - 1) * CARD_GAP
        left = (screen_width - total_width) / 2

        for index, character in enumerate(characters):
            card_x = left + index * (CARD_WIDTH + CARD_GAP)
            is_selected = index == self.selected
            card = Rectangle(card_x, CARD_TOP, CARD_WIDTH, CARD_HEIGHT)

            draw_rectangle_rec(card, RAYWHITE)
            if is_selected and self.name_box is None:
                draw_rectangle_lines_ex(card, 6, TEAM_COLORS[team])  # the highlight: picking a character
            elif is_selected:
                # The highlight is on the name box now; a thin outline still
                # shows which character was picked.
                draw_rectangle_lines_ex(card, 3, TEAM_COLORS[team])
            else:
                draw_rectangle_lines_ex(card, 2, LIGHTGRAY)

            preview_x = card_x + (CARD_WIDTH - preview_width) / 2
            preview_y = CARD_TOP + 35
            self.game.draw_player_character(character["id"], preview_x, preview_y, preview_width,
                                            PREVIEW_HEIGHT, team)

            name_color = TEXT_COLOR if is_selected else MUTED_TEXT_COLOR
            draw_text_centered(character["name"], card_x + CARD_WIDTH / 2,
                               CARD_TOP + CARD_HEIGHT - 60, 26, name_color)
