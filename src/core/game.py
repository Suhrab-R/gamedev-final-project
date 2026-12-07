"""The game application.

Game owns the window, the session (hosting or joining, see net/session.py)
and the state machine that decides which screen is active.

The game opens on the title screen with no session. Picking HOST there
(host_game) or joining from the join screen (join_game) starts one; leaving
the game (back_to_title) closes it again, so a player can go back and host
or join another game without restarting.

Screen size: the game is always drawn onto a fixed-size "canvas" of
world.width x world.height pixels (an off-screen RenderTexture), and that
canvas is then stretched to fit the real window. So every position in the
game is in canvas pixels, and the game looks the same on a 1080p laptop, a
1440p monitor, a resized window or fullscreen; only the stretch changes.
"""

from pyray import *

from core.assets import Assets
from core.settings import reload_settings
from core.state_machine import StateMachine
from net.session import ClientSession, HostSession
from net.stats import RateCounter, ms
from states.join import JoinState
from states.title import GAME_NAME, TitleState
from ui.draw import draw_character, draw_character_frame, draw_notice, draw_stats_lines
from ui.menu import ctrl_held

NOTICE_SECONDS = 2.5  # how long the "settings reloaded" message stays up
# If the window's shape differs from the canvas's by less than this (1%), the
# canvas is stretched to fill it exactly instead of getting black bars; a
# stretch that small can't be seen.
MAX_INVISIBLE_STRETCH = 0.01


class Game:
    def __init__(self, settings, characters, port, can_host, lobby_level, levels, join_address=""):
        """port: the port to host on, and to join when an address has no port.
        can_host: whether the title screen offers HOST (the game was started with --host).
        lobby_level, levels: the level files a hosted game plays (see main.py).
        join_address: what the join screen's address box starts with (--server)."""
        self.settings = settings
        self.characters = characters
        self.port = port
        self.can_host = can_host
        self.lobby_level = lobby_level
        self.levels = levels
        self.join_address = join_address  # the join screen keeps this up to date with what's typed
        self.player_name = ""  # the last name typed, so the name box starts with it next time
        self.session = None  # set by host_game() or join_game(); None on the title and join screens
        self._quit = False  # set by quit(): the main loop ends after this frame
        # The canvas size (see the top of this file). Everything is drawn in
        # these units, whatever size the real window is. It's fixed once the
        # game starts, so editing world width/height needs a restart.
        self.screen_width = settings["world"]["width"]
        self.screen_height = settings["world"]["height"]
        self.states = StateMachine()
        self.assets = None  # loaded in run(), once the window exists
        self.canvas = None  # the RenderTexture everything is drawn on, made in run()

        # A short message shown at the bottom of the screen (e.g. after F5).
        self.notice = ""
        self.notice_time_left = 0.0

        # F3 shows connection stats (net/stats.py), to find out where lag comes from.
        self.show_stats = False
        self.frame_rate = RateCounter()  # frames drawn: per_second = FPS, longest_gap = slowest frame

    def draw_player_character(self, character_id, x, y, width, height, team, faint=False, facing=1,
                              frame="idle", rotation=0.0, progress=0.0):
        """Draw a character's sprite, in its team's colors, standing in the
        width x height box at (x, y), facing right (1) or left (-1), showing
        one frame of its animation (see ui/animation.py; "idle" by default;
        progress picks the picture within a cycle like "run").

        faint draws it see-through (a just-respawned player blinks between the
        two). A character whose pictures are missing is drawn as a
        team-colored rectangle instead.
        """
        frames = self.assets.character_frames_for(character_id, team)
        if frames is None:
            draw_character(x, y, width, height, team, faint)
            return
        tint = color_alpha(WHITE, 0.3 if faint else 1.0)
        draw_character_frame(frames, frame, x, y, width, height, facing, tint, rotation, progress)

    def show_notice(self, text):
        """Show a short message at the bottom of the screen for a few seconds."""
        self.notice = text
        self.notice_time_left = NOTICE_SECONDS

    def my_player(self):
        """This computer's own Player, or None until it has one."""
        if self.session is None:
            return None
        return self.session.players.get(self.session.my_id)

    # ------------------------------------------------------------------
    # Hosting, joining and leaving (called by the screens)
    # ------------------------------------------------------------------

    def host_game(self):
        """Start hosting on self.port. Returns None if it worked, or a message
        saying why not (e.g. the port is already in use)."""
        session = HostSession(self.settings, self.characters, self.lobby_level, self.levels, self.port)
        if session.disconnect_reason:
            session.close()
            return session.disconnect_reason
        self.session = session
        return None

    def join_game(self, address, port):
        """Start joining the host at address:port. Connecting happens in the
        background; the character select screen waits for it."""
        self.session = ClientSession(address, port)

    def back_to_title(self, message=None):
        """Leave any game (for the host this ends it for everyone) and go to the title screen."""
        self._close_session()
        self.states.change(TitleState(self, message))

    def back_to_join(self, error):
        """Joining didn't work: back to the join screen, saying why."""
        self._close_session()
        self.states.change(JoinState(self, error))

    def quit(self):
        """Close the game at the end of this frame."""
        self._quit = True

    def _close_session(self):
        if self.session is not None:
            self.session.close()
            self.session = None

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
        # Load every picture and sound once, now that the window and the audio
        # device exist (see core/assets.py).
        self.assets = Assets(self.characters)
        self.canvas = load_render_texture(self.screen_width, self.screen_height)
        self._apply_canvas_filter()
        self.states.change(TitleState(self))

        # Main loop. Update first (the current state reads this frame's keys and
        # sends them, then the session runs the network and, on the host, the
        # server), then draw the result.
        while not window_should_close() and not self._quit:
            dt = get_frame_time()
            self.frame_rate.add()
            if is_key_pressed(KeyboardKey.KEY_F3):
                self.show_stats = not self.show_stats
            if is_key_pressed(KeyboardKey.KEY_F11):
                # "Borderless" fullscreen: a window covering the whole screen.
                # (Real fullscreen would switch the monitor's resolution.)
                toggle_borderless_windowed()
            self._check_settings_reload(dt)
            self._check_copy_address()
            self.states.update(dt)
            if self.session is not None:  # (a screen may have just left the game)
                self.session.update(dt)

            # Draw the game onto the canvas, then stretch the canvas to the window.
            begin_texture_mode(self.canvas)
            self.states.render()
            if self.show_stats:
                self._draw_stats()
            if self.notice_time_left > 0:
                draw_notice(self.notice, self.screen_width, self.screen_height)
            end_texture_mode()

            begin_drawing()
            clear_background(BLACK)  # shows as bars if the window's shape differs
            self._draw_canvas_to_window()
            end_drawing()

        self._close_session()
        unload_render_texture(self.canvas)
        self.assets.unload()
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
        # canvas (a decoration, a blinking player) also makes the canvas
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

    def _draw_stats(self):
        """The F3 overlay: this computer's FPS and slowest frame, then the
        session's connection stats (net/session.py stats_lines)."""
        rate = self.frame_rate
        lines = [f"{rate.per_second} FPS, slowest frame {ms(rate.longest_gap)}  (F3 to hide)"]
        if self.session is not None:
            lines += self.session.stats_lines()
        draw_stats_lines(lines, self.screen_height)

    def _check_copy_address(self):
        """Ctrl+C while hosting copies the address players join with (e.g.
        192.168.1.20:5555), ready to paste into Discord."""
        if self.session is None or not self.session.is_host:
            return
        if ctrl_held() and is_key_pressed(KeyboardKey.KEY_C):
            set_clipboard_text(self.session.address)
            self.show_notice(f"Copied {self.session.address}")

    def _check_settings_reload(self, dt):
        """F5 re-reads data/settings.json, for tuning without restarting.

        Physics runs on the host, so press F5 in the host's window to change
        speeds and jumps for everyone. A client's own file only changes how
        that client draws things.
        """
        self.notice_time_left -= dt
        if not is_key_pressed(KeyboardKey.KEY_F5):
            return
        error = reload_settings(self.settings)
        set_master_volume(self.settings["audio"]["master_volume"])
        self._apply_canvas_filter()
        self.show_notice(error or "Reloaded data/settings.json")
