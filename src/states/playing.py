"""Playing the level: one run, from the bottom to the flag.

Each frame the held keys go to the game world (core/world.py), the world
moves on, and everything is drawn through a camera that follows the player
up and down, in front of the sky (ui/draw.py draw_sky). The HUD shows a
stopwatch for the run in the top-left corner and a progress bar on the left
(how far up the player is, from the ground to the flag, with their
character's head on it).

ESC opens the pause menu (ui/menu.py PauseMenu): continue, settings, how to
play (that screen comes back here, the run still paused) or quit to the
title screen. Reaching the flag goes to the win screen with the run's time.

The level editor (editor/level_editor.py, E to toggle) is a development
tool for building the level.
"""

from pyray import *

from core.level import flag_rect, in_view, load_level, scroller_decorations
from core.state_machine import GameState
from core.world import World
from editor.level_editor import LevelEditor
from entities.item import item_size
from entities.player import hitbox_size
from states.win import WinState
from ui.animation import PlayerAnimator
from ui.draw import (
    BACKGROUND_COLOR, MUTED_TEXT_COLOR, PLAYER_COLORS, TEXT_COLOR,
    draw_cannon, draw_enemy, draw_item, draw_level, draw_progress_bar, draw_sky, format_time, make_clouds,
)
from ui.menu import SETTINGS_NOTICE, PauseMenu, draw_panel
from ui.text import draw_text_centered

# The stopwatch's box in the top-left corner.
TIMER_X, TIMER_Y = 20, 18
TIMER_WIDTH, TIMER_HEIGHT = 150, 84

# The progress bar runs from this far down the screen to this far up (fractions of its height).
PROGRESS_BAR_MARGIN = 0.17
PROGRESS_BAR_X = 34  # its middle, from the left edge of the screen


def read_axis(negative_key, positive_key, last_pressed):
    """Return (value, last_pressed) for one axis made of two opposite keys.

    value is -1, 0 or 1. If both keys are held, the one pressed most recently
    wins (instead of them cancelling out to 0), so holding D and then also
    pressing A turns you around. last_pressed (-1 or 1) remembers which key
    went down last; pass back the returned one next frame.
    """
    if is_key_pressed(negative_key):
        last_pressed = -1
    if is_key_pressed(positive_key):
        last_pressed = 1

    negative_held = is_key_down(negative_key)
    positive_held = is_key_down(positive_key)
    if negative_held and positive_held:
        return last_pressed, last_pressed
    if negative_held:
        return -1, last_pressed
    if positive_held:
        return 1, last_pressed
    return 0, last_pressed


class PlayingState(GameState):
    def __init__(self, game):
        """Load the level and make the world for a new run. If the level file
        can't be loaded, load_error says why (and the run can't start)."""
        super().__init__(game)
        self.world = None
        self.load_error = None
        self.started = False  # set by the first enter()
        try:
            level = load_level(game.level_file)
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.load_error = f"Can't start: data/{game.level_file} didn't load ({error})"
            return
        self.world = World(game.settings, level, game.chosen_character(), game.color)

    def enter(self):
        # The pause menu's HOW TO PLAY leaves this screen and comes back to
        # it: the run (and everything below) carries on where it was.
        if self.started:
            return
        self.started = True
        # Which key of each direction pair (A/D, W/S) was pressed most recently.
        self.last_pressed_x = 1
        self.last_pressed_y = 1
        # The jump_count we last played a jump sound for.
        self.heard_jump_count = self.world.player.jump_count
        self.editor = LevelEditor(self.game, self.world)
        self.pause_menu = PauseMenu()
        self.animator = PlayerAnimator()  # which animation frame the player shows (ui/animation.py)
        # The clouds in the sky (ui/draw.py make_clouds), and the level top
        # they were made for (remade if the level editor builds higher).
        self.clouds = []
        self.clouds_top = None

    def update(self, dt):
        game = self.game
        world = self.world
        # ESC: the pause menu (ui/menu.py). The game holds still while it's open.
        choice = self.pause_menu.update()
        if choice == PauseMenu.SETTINGS:
            game.show_notice(SETTINGS_NOTICE)
        elif choice == PauseMenu.HOW_TO_PLAY:
            from states.how_to_play import HowToPlayState  # (imports this file)
            game.states.change(HowToPlayState(game, back_to=self))
            return
        elif choice == PauseMenu.QUIT:
            game.back_to_title()
            return
        if self.pause_menu.open:
            return
        world.set_input(*self._read_input())
        self.editor.update(dt)
        world.step(dt)
        self.animator.update(world.player, dt)
        self._play_jump_sound()
        if world.finished:
            game.states.change(WinState(game, world.run_time))

    def _play_jump_sound(self):
        """Play the jump sound when the player's jump count has changed."""
        player = self.world.player
        if player.jump_count != self.heard_jump_count:
            self.game.assets.play("jump")  # silent until a jump sound is added (core/assets.py)
            self.heard_jump_count = player.jump_count

    def _read_input(self):
        """Return (input_x, input_y, jump_held, run_held, grab_held) for the keys held right now.

        WASD gives the direction (-1, 0 or 1 on each axis), SPACE is jump,
        either SHIFT is run and L is pick up / carry / throw (entities/carry.py).
        """
        input_x, self.last_pressed_x = read_axis(KeyboardKey.KEY_A, KeyboardKey.KEY_D, self.last_pressed_x)
        input_y, self.last_pressed_y = read_axis(KeyboardKey.KEY_W, KeyboardKey.KEY_S, self.last_pressed_y)
        jump_held = is_key_down(KeyboardKey.KEY_SPACE)
        run_held = is_key_down(KeyboardKey.KEY_LEFT_SHIFT) or is_key_down(KeyboardKey.KEY_RIGHT_SHIFT)
        grab_held = is_key_down(KeyboardKey.KEY_L)
        return input_x, input_y, jump_held, run_held, grab_held

    def render(self):
        game = self.game
        world = self.world
        clear_background(BACKGROUND_COLOR)
        self._draw_sky()

        # The world is drawn through a camera that only moves up and down:
        # something at world (x, y) appears on screen at (x, y - camera_y).
        camera = Camera2D(Vector2(0, 0), Vector2(0, world.camera_y), 0, 1)
        begin_mode_2d(camera)
        self.editor.render_background()
        level = world.level
        flag_area = flag_rect(level["flag"], game.settings) if level["flag"] is not None else None

        def on_screen(box):
            """Only draw what's in view, not the whole level."""
            return in_view(box["x"], box["y"], box["width"], box["height"],
                           0, world.camera_y, game.screen_width, game.screen_height)
        platforms = [p for p in world.platforms_now() if on_screen(p)]
        decorations = [d for d in level["decorations"] + scroller_decorations(level["scroller"], world.scroll_x)
                       if on_screen(d)]
        pressed = world.plates_pressed
        plates = [(plate, index < len(pressed) and pressed[index]) for index, plate in enumerate(level["plates"])]
        draw_level(game.settings["world"], platforms, decorations, flag_area, plates)
        # The enemy spawners' cannons (solid blocks in the platform list).
        walker_texture = game.assets.enemy_texture("walker")
        for platform in platforms:
            if platform.get("cannon"):
                draw_cannon(platform, walker_texture)

        size = game.settings["enemy"]["size"]
        for enemy in world.enemies.values():
            draw_enemy(enemy, size, game.assets.enemy_texture(enemy.kind), game.assets.chase_alert)
        for item in world.items.values():
            draw_item(item, *item_size(game.settings, item.kind))
        self._draw_player()
        self.editor.render_world()
        end_mode_2d()

        # Everything below stays put on the screen.
        self._draw_hud()
        self.editor.render()
        self.pause_menu.draw(game.screen_width, game.screen_height)

    def _draw_sky(self):
        """The sky blue and the clouds behind everything (fixed on the
        screen; the clouds drift slowly as the camera moves)."""
        game = self.game
        level_top = self._level_top()
        if level_top != self.clouds_top:
            self.clouds = make_clouds(game.screen_width, game.screen_height, level_top)
            self.clouds_top = level_top
        draw_sky(game.screen_width, game.screen_height, self.clouds, self.world.camera_y)

    def _level_top(self):
        """The highest world y the camera could show: a screen above the
        highest thing in the level (platform, wall, flag or the scroller section)."""
        level = self.world.level
        tops = [0.0] + [box["y"] for box in level["platforms"] + level["walls"]]
        if level["flag"] is not None:
            tops.append(level["flag"]["y"])
        if level["scroller"] is not None:
            tops.append(level["scroller"]["floor_y"] - level["scroller"]["height"])
        return min(tops) - self.game.screen_height

    def _draw_player(self):
        game = self.game
        player = self.world.player
        width, height = hitbox_size(game.settings)
        frame, progress = self.animator.frame_for(player)
        game.draw_player_character(player.character, player.x, player.y, width, height, player.color,
                                   player.facing, frame, progress)

    def _draw_hud(self):
        # The stopwatch (minutes:seconds) in a box in the top-left corner.
        draw_panel(TIMER_X, TIMER_Y, TIMER_WIDTH, TIMER_HEIGHT, roundness=0.3)
        middle = TIMER_X + TIMER_WIDTH / 2
        draw_text_centered("TIME", middle, TIMER_Y + 8, 20, MUTED_TEXT_COLOR, bold=True)
        draw_text_centered(format_time(self.world.run_time), middle, TIMER_Y + 30, 46, TEXT_COLOR, bold=True)
        self._draw_progress()

    def _draw_progress(self):
        """The progress bar on the left: how far the player has climbed from
        the ground to the flag (nothing to show without a flag)."""
        game = self.game
        world = self.world
        flag = world.level["flag"]
        if flag is None:
            return
        settings_world = game.settings["world"]
        _, height = hitbox_size(game.settings)
        start = settings_world["height"] - settings_world["ground_height"]  # feet on the ground = 0%
        _, flag_y, _, flag_height = flag_rect(flag, game.settings)
        goal = flag_y + flag_height  # feet at the bottom of the flag = 100%
        if goal >= start:
            return  # the flag is at (or below) ground level; there's no climb to show
        player = world.player
        progress = min(max((start - (player.y + height)) / (start - goal), 0.0), 1.0)
        frames = game.assets.character_frames_for(player.character, player.color)
        head = frames["idle"] if frames is not None else None
        margin = game.screen_height * PROGRESS_BAR_MARGIN
        draw_progress_bar(PROGRESS_BAR_X, margin, game.screen_height - margin, progress, head,
                          PLAYER_COLORS[player.color])
