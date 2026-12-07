"""The title screen: the first thing the player sees.

A sky scene like the game's (drifting clouds, the sun, grass along the
bottom), with wooden platforms climbing up both sides, a goblin on one of
them and every character standing on the grass: the blue versions on the
left, the red ones on the right. In the middle, the game's name and a
column of buttons, picked with W / S or UP / DOWN and ENTER:

    START GAME   choose a character, then play
    SETTINGS     the settings screen (sound effect and music volume)
    QUIT         close the game (so does ESC on this screen)
"""

from pyray import *

from core.state_machine import GameState
from entities.player import COLOR_BLUE, COLOR_RED
from ui.draw import draw_platform, draw_sprite_in_box
from ui.menu import MENU_GROUND_HEIGHT, draw_menu_background, draw_menu_box, move_selection
from ui.text import draw_text_centered, draw_text_outlined

# The game's name, shown big on this screen and in the window's title bar.
# A placeholder until the real name is decided.
GAME_NAME = "TEMP"

START = "START GAME"
SETTINGS = "SETTINGS"
QUIT = "QUIT"
OPTIONS = (START, SETTINGS, QUIT)

BOX_WIDTH = 420
BOX_HEIGHT = 76
BOX_GAP = 28
FIRST_BOX_TOP = 350

TITLE_COLOR = Color(255, 255, 255, 255)
TITLE_OUTLINE_COLOR = Color(30, 60, 120, 255)
HINT_COLOR = Color(255, 250, 235, 255)  # on the brown ground strip

# The scenery: wooden platforms up the left side (x, y, width), mirrored on
# the right side, so it looks like a climb.
SIDE_PLATFORMS = ((60, 580, 190), (270, 455, 150), (70, 330, 170), (290, 210, 130))
CHARACTER_SCALE = 2.0  # the characters on the grass, this many times their size in the game
CHARACTER_GAP = 100  # pixels between their left edges
GOBLIN_SIZE = 56
BALL_RADIUS = 15


class TitleState(GameState):
    def enter(self):
        self.selected = 0

    def update(self, dt):
        game = self.game
        if is_key_pressed(KeyboardKey.KEY_ESCAPE):
            game.quit()
            return
        self.selected = move_selection(self.selected, len(OPTIONS), game.audio)
        if not is_key_pressed(KeyboardKey.KEY_ENTER):
            return

        game.audio.play("menu_select")
        choice = OPTIONS[self.selected]
        # The screens are imported here: they lead back to this one (a
        # circular import otherwise).
        if choice == START:
            from states.character_select import CharacterSelectState
            game.states.change(CharacterSelectState(game))
        elif choice == SETTINGS:
            from states.settings import SettingsState
            game.states.change(SettingsState(game))
        else:
            game.quit()

    def render(self):
        game = self.game
        width, height = game.screen_width, game.screen_height
        middle = width / 2
        draw_menu_background(width, height)
        self._draw_scenery(width, height)

        draw_text_outlined(GAME_NAME, middle, 90, 150, TITLE_COLOR, TITLE_OUTLINE_COLOR, 6, shadow=10)
        draw_text_centered("(working title)", middle, 262, 24, TITLE_OUTLINE_COLOR)
        for index, option in enumerate(OPTIONS):
            y = FIRST_BOX_TOP + index * (BOX_HEIGHT + BOX_GAP)
            draw_menu_box(middle - BOX_WIDTH / 2, y, BOX_WIDTH, BOX_HEIGHT, option, index == self.selected)

        draw_text_centered("W / S to choose,   ENTER to select,   ESC to quit",
                           middle, height - MENU_GROUND_HEIGHT / 2 - 11, 22, HINT_COLOR)

    def _draw_scenery(self, width, height):
        """The platforms up both sides, a goblin and a green ball on them,
        and the characters standing on the grass."""
        game = self.game
        for x, y, platform_width in SIDE_PLATFORMS:
            for left in (x, width - x - platform_width):  # the left one and its mirror image
                draw_platform({"x": left, "y": y, "width": platform_width, "height": 20, "solid": False})

        # A goblin on the right side's second platform, facing the middle.
        x, y, platform_width = SIDE_PLATFORMS[1]
        goblin = game.assets.enemy_texture("regular")
        if goblin is not None:
            goblin_x = width - x - platform_width / 2 - GOBLIN_SIZE / 2
            draw_sprite_in_box(goblin, goblin_x, y - GOBLIN_SIZE, GOBLIN_SIZE, GOBLIN_SIZE, -1)
        # A green ball (the puzzle item) on the left side's top platform.
        x, y, platform_width = SIDE_PLATFORMS[3]
        center = Vector2(x + platform_width / 2, y - BALL_RADIUS)
        draw_circle_v(center, BALL_RADIUS, Color(20, 95, 35, 255))
        draw_circle_v(center, BALL_RADIUS - 3, Color(70, 190, 80, 255))

        # Every character on the grass: blue on the left facing right, red
        # on the right facing left.
        player = game.settings["player"]
        box_width = player["width"] * player["scale"] * CHARACTER_SCALE
        box_height = player["height"] * player["scale"] * CHARACTER_SCALE
        feet = height - MENU_GROUND_HEIGHT
        for index, character in enumerate(game.characters):
            left = 70 + index * CHARACTER_GAP
            game.draw_player_character(character["id"], left, feet - box_height, box_width, box_height,
                                       COLOR_BLUE, 1)
            game.draw_player_character(character["id"], width - left - box_width, feet - box_height,
                                       box_width, box_height, COLOR_RED, -1)
