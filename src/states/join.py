"""The join screen: type or paste the host's address, then JOIN or BACK.

The host's game shows its address (e.g. 192.168.1.20:5555) and can copy it
with Ctrl+C, to send it on Discord; players paste it here with Ctrl+V. Just
the IP works too (then the default port is used).

    ENTER   join (goes to the character select screen, which shows
            "Connecting..." until the host answers)
    ESC     back to the title screen

If joining fails (wrong address, no one hosting there), the game comes back
here with the reason shown and the address still typed in, so it can be fixed.
"""

import string

from pyray import *

from core.state_machine import GameState
from states.character_select import CharacterSelectState
from ui.draw import BACKGROUND_COLOR, MUTED_TEXT_COLOR, TEXT_COLOR, draw_text_centered
from ui.menu import ERROR_COLOR, TextBox, draw_menu_box

# What an address can contain: an IP (192.168.1.20), a computer's name
# (localhost) and a port after a colon.
ADDRESS_CHARACTERS = string.ascii_letters + string.digits + ".:-"

BOX_WIDTH = 620
BOX_HEIGHT = 70
BUTTON_WIDTH = 290
BUTTON_HEIGHT = 70


def parse_address(text, default_port):
    """Turn "192.168.1.20" or "192.168.1.20:5555" into (host, port, error).
    error is None if the address is usable, else a message to show."""
    text = text.strip()
    if not text:
        return None, None, "Type or paste the host's address first."
    if ":" not in text:
        return text, default_port, None
    host, port_text = text.rsplit(":", 1)
    if not host or not port_text.isdigit() or not 1 <= int(port_text) <= 65535:
        return None, None, "That address doesn't look right. It should look like 192.168.1.20:5555"
    return host, int(port_text), None


class JoinState(GameState):
    def __init__(self, game, error=None):
        super().__init__(game)
        self.error = error  # why the last try didn't work, or None

    def enter(self):
        # Starts with the last address tried (or --server's), so a typo can be fixed.
        self.address = TextBox(self.game.join_address, allowed=ADDRESS_CHARACTERS)

    def update(self, dt):
        game = self.game
        if is_key_pressed(KeyboardKey.KEY_ESCAPE):
            game.back_to_title()
            return
        self.address.update()
        game.join_address = self.address.text
        if is_key_pressed(KeyboardKey.KEY_ENTER):
            host, port, error = parse_address(self.address.text, game.port)
            if error is not None:
                self.error = error
                return
            game.join_game(host, port)
            game.states.change(CharacterSelectState(game))

    def render(self):
        game = self.game
        middle = game.screen_width / 2
        clear_background(BACKGROUND_COLOR)
        draw_text_centered("JOIN A LOBBY", middle, 140, 56, TEXT_COLOR)
        draw_text_centered("Enter the host's address", middle, 240, 22, MUTED_TEXT_COLOR)
        draw_text_centered("Ctrl+V to paste", middle, 272, 22, MUTED_TEXT_COLOR)

        box_top = 330
        self.address.draw(middle - BOX_WIDTH / 2, box_top, BOX_WIDTH, BOX_HEIGHT, "e.g. 192.168.1.20:5555")
        if self.error:
            draw_text_centered(self.error, middle, box_top + BOX_HEIGHT + 20, 22, ERROR_COLOR)

        # Each button has its own key, so neither is highlighted.
        buttons_top = box_top + BOX_HEIGHT + 80
        gap = BOX_WIDTH - 2 * BUTTON_WIDTH
        draw_menu_box(middle - BOX_WIDTH / 2, buttons_top, BUTTON_WIDTH, BUTTON_HEIGHT, "JOIN (ENTER)", False)
        draw_menu_box(middle - BOX_WIDTH / 2 + BUTTON_WIDTH + gap, buttons_top, BUTTON_WIDTH, BUTTON_HEIGHT,
                      "BACK (ESC)", False)
