"""Playing the level: one run, from the bottom to the flag.

Each frame the held keys go to the game world (core/world.py), the world
moves on, and everything is drawn through a camera that follows the player
up and down, in front of the sky (ui/draw.py draw_sky). The HUD shows a
stopwatch for the run in the top-left corner and a progress bar on the left
(how far up the player is, from the ground to the flag, with their
character's head on it).

ESC opens the pause menu (ui/menu.py PauseMenu): continue, settings or how
to play (those screens come back here, the run still paused) or quit to
the title screen. R restarts the run straight away: back to the bottom with
the stopwatch at 0. Both keys are shown under the stopwatch. Reaching the
flag goes to the win screen with the run's time.

Sound: after each step this plays the sounds the world asked for
(world.sound_events, see core/world.py) and the footsteps (_play_footsteps).
The in-game music plays the whole time (music).

The level editor (editor/level_editor.py, E to toggle) is a development
tool for building the level.
"""

from pyray import *

from core.level import flag_now, flag_rect, in_view, load_level, scroller_decorations
from core.state_machine import GameState
from core.world import World
from editor.level_editor import LevelEditor
from entities.item import item_size
from entities.player import hitbox_size
from states.win import WinState
from ui.animation import CYCLE_DISTANCE, CYCLE_POSES, PlayerAnimator
from ui.draw import (
    BACKGROUND_COLOR, MUTED_TEXT_COLOR, PLAYER_COLORS, TEXT_COLOR,
    draw_cannon, draw_enemy, draw_item, draw_level, draw_progress_bar, draw_sky, format_time, make_clouds,
)
from ui.menu import KEY_HEIGHT, PauseMenu, draw_keycap, draw_panel, keycap_width
from ui.text import draw_text_centered, draw_text_outlined, measure_text

# The stopwatch's box in the top-left corner.
TIMER_X, TIMER_Y = 20, 18
TIMER_WIDTH, TIMER_HEIGHT = 166, 84

# The key hints under the stopwatch, straight on the sky: (key, what it does).
KEY_HINTS = (("ESC", "Pause"), ("R", "Restart"))
HINTS_GAP = 16  # between the stopwatch's box and the first row
HINTS_ROW_HEIGHT = 44
HINTS_TEXT_SIZE = 22
HINTS_LABEL_X = 76  # where the labels start, from the stopwatch's left edge (past the widest key)
HINTS_OUTLINE_COLOR = Color(255, 255, 255, 255)  # keeps the labels readable over clouds and platforms

# Footsteps: one every STEP_LENGTH pixels the player moves on the screen
# while running (two per run cycle, ui/animation.py), but never closer
# together than MIN_STEP_GAP seconds (about as often as a normal sprint).
STEP_LENGTH = CYCLE_DISTANCE / 2
MIN_STEP_GAP = 0.085

# The progress bar runs from PROGRESS_BAR_TOP pixels down the screen (below
# the stopwatch and key hints, leaving room for its little flag) to
# PROGRESS_BAR_MARGIN of the screen height up from the bottom.
PROGRESS_BAR_TOP = 270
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
    music = "game"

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
        # The pause menu's SETTINGS and HOW TO PLAY leave this screen and come
        # back to it: the run (and everything below) carries on where it was.
        if self.started:
            return
        self.started = True
        # Which key of each direction pair (A/D, W/S) was pressed most recently.
        self.last_pressed_x = 1
        self.last_pressed_y = 1
        # Footsteps (see _play_footsteps): pixels moved since the last one,
        # where the player was last frame, and seconds until one may play again.
        self.step_distance = 0.0
        self.last_player_x = self.world.player.x
        self.step_gap_left = 0.0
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
        choice = self.pause_menu.update(game.audio)
        if choice == PauseMenu.SETTINGS:
            from states.settings import SettingsState  # (imports this file)
            game.states.change(SettingsState(game, back_to=self))
            return
        elif choice == PauseMenu.HOW_TO_PLAY:
            from states.how_to_play import HowToPlayState  # (imports this file)
            game.states.change(HowToPlayState(game, back_to=self))
            return
        elif choice == PauseMenu.QUIT:
            game.back_to_title()
            return
        if self.pause_menu.open:
            return
        if is_key_pressed(KeyboardKey.KEY_R):
            # Restart: a brand new run of the level (the music carries on).
            restart = PlayingState(game)
            if restart.load_error is None:
                game.states.change(restart)
            else:
                game.show_notice(restart.load_error)  # the level file is broken: keep this run
            return
        world.set_input(*self._read_input())
        self.editor.update(dt)
        world.step(dt)
        self.animator.update(world.player, dt)
        self._play_sounds(dt)
        if world.finished:
            game.states.change(WinState(game, world.run_time))

    def _play_sounds(self, dt):
        """Play what happened this step (world.sound_events), then the footsteps."""
        for name in self.world.sound_events:
            self.game.audio.play(name)
        self.world.sound_events.clear()
        self._play_footsteps(dt)

    def _play_footsteps(self, dt):
        """A footstep every STEP_LENGTH pixels the player moves on the screen
        while running on the ground.

        It goes by how far they move on the screen, not compared to the ground
        under them (which the run animation uses): in the scroller section,
        sprinting against the sliding ground moves them slowly on the screen,
        and steps at full sprint pace sounded far too fast for that. Running
        with the ground is fast on the screen, so MIN_STEP_GAP caps it."""
        player = self.world.player
        moved = abs(player.x - self.last_player_x)
        self.last_player_x = player.x
        self.step_gap_left -= dt
        if player.pose not in CYCLE_POSES or not player.on_ground:
            self.step_distance = 0.0  # the next run starts its steps from scratch
            return
        self.step_distance += min(moved, STEP_LENGTH)  # (ignores a jump in position, e.g. "place me")
        if self.step_distance >= STEP_LENGTH:
            self.step_distance -= STEP_LENGTH
            if self.step_gap_left <= 0:
                self.game.audio.play("step")
                self.step_gap_left = MIN_STEP_GAP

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
        flag_area = flag_now(level, game.settings, world.scroll_x)  # slides with the scroller's course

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
        self._draw_key_hints()
        self._draw_progress()

    def _draw_key_hints(self):
        """[ESC] Pause and [R] Restart under the stopwatch (no box: the
        labels have a thin white outline instead, to stand out from the sky)."""
        row_top = TIMER_Y + TIMER_HEIGHT + HINTS_GAP
        for key, label in KEY_HINTS:
            # Each key centered in the space before the labels, so they line up.
            key_x = TIMER_X + (HINTS_LABEL_X - keycap_width(key)) / 2 + 2
            draw_keycap(int(key_x), row_top, key)
            label_center = TIMER_X + HINTS_LABEL_X + measure_text(label, HINTS_TEXT_SIZE, bold=True) / 2
            draw_text_outlined(label, label_center, row_top + (KEY_HEIGHT - HINTS_TEXT_SIZE) / 2,
                               HINTS_TEXT_SIZE, TEXT_COLOR, HINTS_OUTLINE_COLOR, 2)
            row_top += HINTS_ROW_HEIGHT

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
        bottom = game.screen_height * (1 - PROGRESS_BAR_MARGIN)
        draw_progress_bar(PROGRESS_BAR_X, PROGRESS_BAR_TOP, bottom, progress, head, PLAYER_COLORS[player.color])
