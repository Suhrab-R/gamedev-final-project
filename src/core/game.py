"""The game application.

Game owns the window and the state machine that decides which screen is
active: title -> character select -> how to play -> playing -> win (see
states/). The playing screen owns the game world (core/world.py) for one run.

Screen size: the game is always drawn onto a fixed-size "canvas" of
world.width x world.height pixels (an off-screen RenderTexture), and that
canvas is then stretched to fit the real window. So every position in the
game is in canvas pixels, and the game looks the same on a 1080p laptop, a
1440p monitor, a resized window or fullscreen; only the stretch changes.
"""

from pyray import *

from core.assets import Assets
from core.audio import Audio
from core.settings import load_volume, reload_settings
from core.state_machine import StateMachine
from states.title import GAME_NAME, TitleState
from ui.draw import draw_character, draw_character_frame, draw_notice
from ui.text import load_fonts, unload_fonts

NOTICE_SECONDS = 2.5  # how long the "settings reloaded" message stays up
# If the window's shape differs from the canvas's by less than this (1%), the
# canvas is stretched to fill it exactly instead of getting black bars; a
# stretch that small can't be seen.
MAX_INVISIBLE_STRETCH = 0.01


class Game:
    def __init__(self, settings, characters, level_file):
        """level_file: the level in data/ that a run plays (see main.py)."""
        self.settings = settings
        self.characters = characters
        self.level_file = level_file
        # The character picked on the character select screen: its place in
        # characters and its color, remembered so the screen starts there next time.
        self.character_index = 0
        self.color = "blue"
        self._quit = False  # set by quit(): the main loop ends after this frame
        # The canvas size (see the top of this file). Everything is drawn in
        # these units, whatever size the real window is. It's fixed once the
        # game starts, so editing world width/height needs a restart.
        self.screen_width = settings["world"]["width"]
        self.screen_height = settings["world"]["height"]
        self.states = StateMachine()
        self.assets = None  # loaded in run(), once the window exists
        self.audio = None  # sound effects and music (core/audio.py), loaded in run()
        self.canvas = None  # the RenderTexture everything is drawn on, made in run()

        # A short message shown at the bottom of the screen (e.g. after F5).
        self.notice = ""
        self.notice_time_left = 0.0

    def draw_player_character(self, character_id, x, y, width, height, color, facing=1,
                              frame="idle", progress=0.0):
        """Draw a character's sprite, in its blue or red version, standing in
        the width x height box at (x, y), facing right (1) or left (-1),
        showing one frame of its animation (see ui/animation.py; "idle" by
        default; progress picks the picture within a cycle like "run").

        A character whose pictures are missing is drawn as a blue or red
        rectangle instead.
        """
        frames = self.assets.character_frames_for(character_id, color)
        if frames is None:
            draw_character(x, y, width, height, color)
            return
        draw_character_frame(frames, frame, x, y, width, height, facing, WHITE, progress)

    def show_notice(self, text):
        """Show a short message at the bottom of the screen for a few seconds."""
        self.notice = text
        self.notice_time_left = NOTICE_SECONDS

    def chosen_character(self):
        """The id of the character picked on the character select screen."""
        return self.characters[self.character_index]["id"]

    def back_to_title(self):
        self.states.change(TitleState(self))

    def quit(self):
        """Close the game at the end of this frame."""
        self._quit = True

    def run(self):
        set_config_flags(ConfigFlags.FLAG_WINDOW_RESIZABLE)
        init_window(self.screen_width, self.screen_height, GAME_NAME)
        # By default raylib closes the window when ESC is pressed. ESC means
        # "back" in this game instead (the title screen uses it to quit).
        set_exit_key(KeyboardKey.KEY_NULL)
        self._size_window_to_monitor()
        set_target_fps(self.settings["client"]["fps"])
        init_audio_device()
        set_master_volume(self.settings["audio"]["master_volume"])
        # Load every picture, sound and music track once, now that the window
        # and the audio device exist (see core/assets.py and core/audio.py).
        self.assets = Assets(self.characters)
        self.audio = Audio(self.settings, load_volume())
        load_fonts()  # the game's font (ui/text.py)
        self.canvas = load_render_texture(self.screen_width, self.screen_height)
        self._apply_canvas_filter()
        self.states.change(TitleState(self))

        # Main loop. Update first (the current screen reads this frame's keys
        # and, while playing, moves the world on), then draw the result.
        while not window_should_close() and not self._quit:
            dt = get_frame_time()
            if is_key_pressed(KeyboardKey.KEY_F11):
                # "Borderless" fullscreen: a window covering the whole screen.
                # (Real fullscreen would switch the monitor's resolution.)
                toggle_borderless_windowed()
            self._check_settings_reload(dt)
            self.states.update(dt)
            # The music the current screen wants (its "music": "menu", "game" or None).
            self.audio.update_music(self.states.current.music)

            # Draw the game onto the canvas, then stretch the canvas to the window.
            begin_texture_mode(self.canvas)
            self.states.render()
            if self.notice_time_left > 0:
                draw_notice(self.notice, self.screen_width, self.screen_height)
            end_texture_mode()

            begin_drawing()
            clear_background(BLACK)  # shows as bars if the window's shape differs
            self._draw_canvas_to_window()
            end_drawing()

        unload_render_texture(self.canvas)
        self.assets.unload()
        self.audio.unload()
        unload_fonts()
        close_audio_device()
        close_window()

    def _size_window_to_monitor(self):
        """Open the window at the same share of the screen on every monitor.

        display.window_screen_fraction is how much of the monitor's height the
        window takes (0.639 = 920 px on a 1440p monitor, so exactly 1:1 with
        the canvas there, and 690 px on a 1080p one),
        so the game looks the same size on both. The window can then be
        resized by dragging, but not below min_window_scale x the canvas size,
        where the text would get too small to read.
        """
        display = self.settings["display"]
        monitor = get_current_monitor()
        monitor_width = get_monitor_width(monitor)
        monitor_height = get_monitor_height(monitor)

        scale = monitor_height * display["window_screen_fraction"] / self.screen_height
        # Never wider than 90% of the screen, for unusually narrow monitors.
        scale = min(scale, monitor_width * 0.9 / self.screen_width)
        width = int(self.screen_width * scale)
        height = int(self.screen_height * scale)

        set_window_size(width, height)
        set_window_position((monitor_width - width) // 2, (monitor_height - height) // 2)
        min_scale = display["min_window_scale"]
        set_window_min_size(int(self.screen_width * min_scale), int(self.screen_height * min_scale))

    def _apply_canvas_filter(self):
        """How the canvas is stretched: smooth (bilinear) or sharp (point).

        Smooth keeps text and thin lines readable at any window size but makes
        pixel art a little soft; sharp keeps pixels crisp but at sizes that
        aren't whole multiples some pixels come out wider than others.
        """
        if self.settings["display"]["smooth_scaling"]:
            set_texture_filter(self.canvas.texture, TextureFilter.TEXTURE_FILTER_BILINEAR)
        else:
            set_texture_filter(self.canvas.texture, TextureFilter.TEXTURE_FILTER_POINT)

    def mouse_position(self):
        """The mouse position in canvas pixels (the same units as the game),
        whatever size the window is. Can be outside the canvas (over a bar)."""
        canvas_area = self._canvas_area()
        mouse = get_mouse_position()
        x = (mouse.x - canvas_area.x) * self.screen_width / canvas_area.width
        y = (mouse.y - canvas_area.y) * self.screen_height / canvas_area.height
        return x, y

    def _draw_canvas_to_window(self):
        # The negative height flips the canvas: OpenGL stores render
        # textures upside down.
        source = Rectangle(0, 0, self.screen_width, -self.screen_height)
        # Copy the canvas's colors straight onto the window, ignoring its
        # alpha (see-through-ness). Drawing something see-through onto the
        # canvas (e.g. a decoration) also makes the canvas
        # itself partly see-through there; blended normally, the window's
        # black would then show through and darken it.
        rl_set_blend_factors(RL_ONE, RL_ZERO, RL_FUNC_ADD)  # new color = canvas color
        begin_blend_mode(BlendMode.BLEND_CUSTOM)
        draw_texture_pro(self.canvas.texture, source, self._canvas_area(), Vector2(0, 0), 0, WHITE)
        end_blend_mode()

    def _canvas_area(self):
        """Where in the window the canvas is drawn: as big as fits, keeping
        its shape, centered (any leftover space becomes black bars)."""
        window_width = get_screen_width()
        window_height = get_screen_height()
        scale_x = window_width / self.screen_width
        scale_y = window_height / self.screen_height

        if abs(scale_x - scale_y) / scale_y < MAX_INVISIBLE_STRETCH:
            # Nearly the same shape (e.g. a 16:9 screen, since the canvas
            # can't be exactly 16:9 in whole pixels): fill the window exactly.
            # Keeping the shape perfectly would leave a fraction-of-a-pixel
            # gap that shows as a thin dark line along the edges.
            width = window_width
            height = window_height
        else:
            scale = min(scale_x, scale_y)
            width = round(self.screen_width * scale)
            height = round(self.screen_height * scale)
        return Rectangle((window_width - width) // 2, (window_height - height) // 2, width, height)

    def _check_settings_reload(self, dt):
        """F5 re-reads data/settings.json, for tuning without restarting."""
        self.notice_time_left -= dt
        if not is_key_pressed(KeyboardKey.KEY_F5):
            return
        error = reload_settings(self.settings)
        set_master_volume(self.settings["audio"]["master_volume"])
        self._apply_canvas_filter()
        self.show_notice(error or "Reloaded data/settings.json")
