"""Menu pieces shared by the screens: menu boxes, the text box and the
"Leave the game?" prompt.

Everything is keyboard-only: W / S or UP / DOWN move between boxes, ENTER
picks one, ESC goes back.
"""

from pyray import *

from ui.draw import TEXT_COLOR, draw_text_centered

BOX_COLOR = Color(255, 255, 255, 235)
BOX_OUTLINE_COLOR = Color(150, 160, 180, 255)
SELECTED_COLOR = Color(45, 110, 230, 255)
ERROR_COLOR = Color(200, 40, 40, 255)
DIM_COLOR = Color(20, 20, 28, 210)


def draw_menu_box(x, y, width, height, label, selected):
    """One box of a menu, with its label in the middle. The selected box
    gets a thick colored outline and a marker on each side."""
    box = Rectangle(x, y, width, height)
    draw_rectangle_rec(box, BOX_COLOR)
    if selected:
        draw_rectangle_lines_ex(box, 5, SELECTED_COLOR)
        draw_text(">", int(x + 20), int(y + height / 2 - 15), 30, SELECTED_COLOR)
        draw_text("<", int(x + width - 36), int(y + height / 2 - 15), 30, SELECTED_COLOR)
    else:
        draw_rectangle_lines_ex(box, 2, BOX_OUTLINE_COLOR)
    draw_text_centered(label, x + width / 2, y + height / 2 - 15, 30, SELECTED_COLOR if selected else TEXT_COLOR)


def move_selection(selected, count):
    """W / S or UP / DOWN moves the highlighted box (wrapping around)."""
    if is_key_pressed(KeyboardKey.KEY_W) or is_key_pressed(KeyboardKey.KEY_UP):
        selected = (selected - 1) % count
    if is_key_pressed(KeyboardKey.KEY_S) or is_key_pressed(KeyboardKey.KEY_DOWN):
        selected = (selected + 1) % count
    return selected


def ctrl_held():
    return is_key_down(KeyboardKey.KEY_LEFT_CONTROL) or is_key_down(KeyboardKey.KEY_RIGHT_CONTROL)


class TextBox:
    """A one-line box to type in, with Ctrl+V to paste and BACKSPACE to delete.

    Only characters in allowed can be typed or pasted (anything else, such as
    the spaces or line break that come along when copying from Discord, is
    dropped).
    """

    def __init__(self, text="", allowed=None, max_length=60):
        self.allowed = allowed
        self.max_length = max_length
        self.text = ""
        self._add(text)

    def update(self):
        if ctrl_held():
            # Ctrl + a key doesn't type a character, so the typing below can't clash with this.
            if is_key_pressed(KeyboardKey.KEY_V):
                self._add(get_clipboard_text() or "")
        else:
            # Every character typed since last frame (get_char_pressed gives
            # them one at a time, then 0 when there are no more).
            code = get_char_pressed()
            while code > 0:
                self._add(chr(code))
                code = get_char_pressed()
        # Holding BACKSPACE keeps deleting (the "repeat" fires while it's held).
        if is_key_pressed(KeyboardKey.KEY_BACKSPACE) or is_key_pressed_repeat(KeyboardKey.KEY_BACKSPACE):
            self.text = self.text[:-1]

    def _add(self, text):
        for character in text:
            if self.allowed is None or character in self.allowed:
                self.text += character
        self.text = self.text[:self.max_length]

    def draw(self, x, y, width, height, placeholder="", outline_color=SELECTED_COLOR, outline_thickness=3):
        box = Rectangle(x, y, width, height)
        draw_rectangle_rec(box, RAYWHITE)
        draw_rectangle_lines_ex(box, outline_thickness, outline_color)
        text_y = int(y + height / 2 - 15)
        if self.text:
            draw_text(self.text, int(x + 16), text_y, 30, TEXT_COLOR)
        else:
            draw_text(placeholder, int(x + 16), text_y, 30, LIGHTGRAY)
        # A blinking cursor after the text.
        if int(get_time() * 2) % 2 == 0:
            cursor_x = x + 18 + measure_text(self.text, 30)
            draw_rectangle(int(cursor_x), text_y, 3, 30, TEXT_COLOR)


class LeavePrompt:
    """ESC while in a game asks "Leave the game?" before going back to the
    title screen. While it's open the game behind it carries on, but this
    computer's keys don't reach it."""

    def __init__(self, is_host):
        self.is_host = is_host
        self.open = False

    def update(self):
        """Call every frame. Returns True once the player has confirmed leaving."""
        if not self.open:
            if is_key_pressed(KeyboardKey.KEY_ESCAPE):
                self.open = True
            return False
        if is_key_pressed(KeyboardKey.KEY_ENTER):
            return True
        if is_key_pressed(KeyboardKey.KEY_ESCAPE):
            self.open = False
        return False

    def draw(self, screen_width, screen_height):
        if not self.open:
            return
        draw_rectangle(0, 0, screen_width, screen_height, Color(0, 0, 0, 120))
        box_width, box_height = 640, 190
        x = screen_width / 2 - box_width / 2
        y = screen_height / 2 - box_height / 2
        draw_rectangle(int(x), int(y), box_width, box_height, DIM_COLOR)
        draw_text_centered("LEAVE THE GAME?", screen_width / 2, y + 24, 44, RAYWHITE)
        if self.is_host:
            draw_text_centered("You're the host: this ends the game for everyone.",
                               screen_width / 2, y + 84, 22, Color(255, 170, 170, 255))
        draw_text_centered("ENTER = leave,   ESC = stay", screen_width / 2, y + 130, 26, LIGHTGRAY)
