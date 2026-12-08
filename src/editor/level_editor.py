"""The in-game level editor (a development tool, not part of the game).

Press E while playing to switch edit mode on or off. In edit mode:

    1  one-way platform   drag with the left mouse button to draw it
    2  solid platform     drag to draw it
    3  regular enemy      click on (or just above) a platform
    4  chaser enemy       click on (or just above) a platform
    5  flag               click where it should stand (there is only one)
    6  place me           click to put your character there (on the platform under the mouse)
    7  decoration         drag to draw a see-through block with no collision, for
                          building arrows and other hints out of blocks
    8  pit                scroller section only: drag sideways along its floor to
                          remove the floor there (right-click in the gap to fill it back in)
    9  item               click to place an item that the player can pick up and throw
                          (on the platform under the mouse, or it falls from there).
                          Press 9 again to switch to the next kind of item.
    TAB                   switch to the second page of tools (and back):
      1  moving platform  drag to draw it, then click where it should travel to
                          (press 1 again to switch between one-way and solid).
                          Mouse wheel over a moving platform: faster / slower
      2  retracting wall  drag to draw it: it goes away while a pressure plate linked
                          to it is pressed. Press 2 again to switch how new ones go:
                          sink down into the platform under it, or slide left / right
                          (a floor that opens). Edit mode shows an arrow on each wall
      3  pressure plate   click on a platform (or the ground) to lay one there; it
                          stays selected, so click walls to link / unlink them
                          to it (lines show the links). Click a plate to select it
      4  scroller floor   click to put the scroller section's floor there (everything
                          in the section moves with it); makes the section if
                          the level has none
      5  enemy spawner    click on a platform: walking goblins appear there every few
                          seconds while it's on screen (press 5 again to switch the
                          way they walk). Mouse wheel over a spawner: interval
                          longer / shorter
      6  partial wall     like the retracting wall (press 6 again to switch the way
                          it goes), but it only goes back part of the way: half its
                          length to start with. Mouse wheel over a wall: further /
                          less far. Edit mode shows where it stops (dashed outline)
    Ctrl + drag           move a platform (its enemies come with it), decoration, wall,
                          enemy, spawner, item or the flag
    Right-click           delete what's under the mouse (a platform takes its enemies
                          with it). Where a decoration and a platform overlap, the
                          decoration is picked while tool 7 is selected.

The scroller section (core/level.py): with the mouse inside its band
(outlined in edit mode), platforms, decorations and pits are added to the
section's course instead of the climb, so they slide past with it. The
arrow keys, or the mouse wheel over the band, move along the course (SHIFT
= faster, HOME = back to the start); leaving edit mode carries on from
there. Moving platforms, walls, plates, enemies, spawners and items only go in the climb.

F (in or out of edit mode) toggles fly mode: WASD flies your character
through everything, SHIFT flies faster.

Everything snaps to half a block, except platform heights, which snap to a
quarter block so platforms can be thinner (hold ALT to place exactly at the
mouse instead). Moving platforms wait at their starts while edit mode is on.
In edit mode an outline follows the mouse showing exactly where the
selected tool will put things. Every change is saved to the level's file in
data/ straight away and used at once. The editor also watches that file, so
saving it from a text editor reloads the level too (with or without edit mode on).
"""

import copy
import os

from pyray import *

from core.level import (
    CHASER, ITEM_KINDS, REGULAR, RETRACT_DOWN, RETRACT_LEFT, RETRACT_RIGHT, SCROLLER_DEFAULTS, WALL_RETRACTS,
    clean_level, flag_in_scroller, flag_now, flag_rect, level_path, load_level, save_level, wall_length, wall_now,
    wall_travel,
)
from entities.item import item_size
from entities.player import hitbox_size
from ui.draw import PLATE_HEIGHT, TEXT_COLOR, draw_grid
from ui.text import draw_text, measure_text

TOOLS = {
    KeyboardKey.KEY_ONE: "one-way platform",
    KeyboardKey.KEY_TWO: "solid platform",
    KeyboardKey.KEY_THREE: "regular enemy",
    KeyboardKey.KEY_FOUR: "chaser enemy",
    KeyboardKey.KEY_FIVE: "flag",
    KeyboardKey.KEY_SIX: "place me",
    KeyboardKey.KEY_SEVEN: "decoration",
    KeyboardKey.KEY_EIGHT: "pit",
    KeyboardKey.KEY_NINE: "item",
}
# The second page of tools (TAB): the level's moving parts and the scroller section.
PAGE_TWO_TOOLS = {
    KeyboardKey.KEY_ONE: "moving platform",
    KeyboardKey.KEY_TWO: "retracting wall",
    KeyboardKey.KEY_THREE: "pressure plate",
    KeyboardKey.KEY_FOUR: "scroller floor",
    KeyboardKey.KEY_FIVE: "enemy spawner",
    KeyboardKey.KEY_SIX: "partial wall",
}
PAGES = (TOOLS, PAGE_TWO_TOOLS)
# Drawn by dragging out a box.
DRAG_TOOLS = ("one-way platform", "solid platform", "decoration", "pit", "moving platform", "retracting wall",
              "partial wall")
WALL_TOOLS = ("retracting wall", "partial wall")  # both draw walls; 2 / 6 again switches the way they go
# Drag tools that can draw in the scroller section's band.
SCROLLER_TOOLS = ("one-way platform", "solid platform", "decoration", "pit")
PLATE_WIDTH_BLOCKS = 1  # how wide a new pressure plate is
SPEED_STEP = 10  # px/s per mouse wheel notch, for a moving platform's speed
MIN_SPEED = 10
INTERVAL_STEP = 0.5  # seconds per mouse wheel notch, for a spawner's interval
MIN_INTERVAL = 0.5
DISTANCE_STEP = 20  # px per mouse wheel notch, for how far a partial wall goes back
FILE_CHECK_SECONDS = 0.5  # how often to look for outside changes to the level file
SCROLL_SPEED = 900  # how fast the arrow keys move along the scroller's course (px/s)
SCROLL_FAST_SPEED = 3000  # with SHIFT held
WHEEL_STEP = 200  # pixels per mouse wheel notch

PREVIEW_COLOR = Color(40, 120, 255, 255)
ENEMY_START_COLOR = Color(200, 40, 40, 255)
ITEM_START_COLOR = Color(190, 120, 0, 255)
SPAWNER_COLOR = Color(200, 40, 140, 255)
SCROLLER_COLOR = Color(160, 60, 200, 255)  # the scroller section's band
MOVE_PATH_COLOR = Color(0, 150, 130, 255)  # a moving platform's path and far end
LINK_COLOR = Color(200, 120, 0, 140)  # a pressure plate's links to its walls
SELECTED_LINK_COLOR = Color(230, 60, 0, 255)
PLATE_LINK_ARROW_COLOR = Color(170, 240, 160, 255)  # the arrow on a wall showing which way it goes
PANEL_COLOR = Color(255, 255, 255, 225)


class LevelEditor:
    def __init__(self, game, world):
        self.game = game
        self.world = world
        self.active = False
        self.tool = "one-way platform"
        self.item_kind = ITEM_KINDS[0]  # which kind of item the item tool places
        self.page = 0  # which page of tools the number keys pick from (TAB switches)
        self.moving_solid = False  # whether the moving platform tool makes solid platforms
        self.spawner_direction = 1  # which way new spawners' walkers walk (1 = right, -1 = left)
        self.wall_retract = RETRACT_DOWN  # which way new retracting walls go away (core/level.py WALL_RETRACTS)
        self.show_help = True  # whether the help panel is drawn (H hides / shows it)
        # A moving platform that has been drawn and is waiting for a click on
        # where it travels to, or None.
        self.pending_move = None
        self.selected_plate = None  # index of the pressure plate whose links clicks change
        # Where a drag started (snapped), or None. In the scroller band it's
        # along the course: drag_shift is how far the course had scrolled
        # (0 outside the band), so screen x = course x - drag_shift.
        self.drag_start = None
        self.drag_shift = 0.0
        # During Ctrl + drag: (what, index, grab offset x, grab offset y, shift like drag_shift)
        self.moving = None
        self.file_check_left = FILE_CHECK_SECONDS
        self.file_time = self._file_time()

    # ------------------------------------------------------------------
    # Every frame
    # ------------------------------------------------------------------

    def update(self, dt):
        self._watch_file(dt)
        world = self.world
        if is_key_pressed(KeyboardKey.KEY_F):
            world.set_flying(not world.player.flying)
            self.game.show_notice("Fly mode on (WASD, SHIFT = faster, F to stop)" if world.player.flying
                                  else "Fly mode off")
        if is_key_pressed(KeyboardKey.KEY_E):
            self.active = not self.active
            self.drag_start = self.moving = self.pending_move = None
            world.scroll_paused = self.active  # the scroller section holds still while editing
            self.game.show_notice("Edit mode on (E to leave)" if self.active else "Edit mode off")
        if not self.active:
            return
        if is_key_pressed(KeyboardKey.KEY_H):
            self.show_help = not self.show_help
        mouse_x, mouse_y = self._mouse()
        wheel = get_mouse_wheel_move()
        moving_index = self._moving_platform_at(mouse_x, mouse_y) if self.tool == "moving platform" else None
        if wheel != 0 and moving_index is not None:
            self._change_speed(moving_index, wheel)
            wheel = 0  # used up: don't scroll the course too
        spawner_index = self._spawner_at(mouse_x, mouse_y) if self.tool == "enemy spawner" else None
        if wheel != 0 and spawner_index is not None:
            self._change_interval(spawner_index, wheel)
            wheel = 0
        wall_index = self._wall_at(mouse_x, mouse_y) if self.tool == "partial wall" else None
        if wheel != 0 and wall_index is not None:
            self._change_distance(wall_index, wheel)
            wheel = 0
        if not self._in_band(mouse_y):
            wheel = 0  # the wheel only scrolls the course over the band
        self._scroll_course(dt, wheel)

        if is_key_pressed(KeyboardKey.KEY_TAB):
            self.page = (self.page + 1) % len(PAGES)
            self.tool = next(iter(PAGES[self.page].values()))  # that page's first tool
            self.pending_move = self.selected_plate = None
            self.game.show_notice(f"Tools page {self.page + 1}")
        for key, tool in PAGES[self.page].items():
            if is_key_pressed(key):
                if tool == "item" and self.tool == "item":
                    # Already on the item tool: switch to the next kind of item.
                    next_kind = (ITEM_KINDS.index(self.item_kind) + 1) % len(ITEM_KINDS)
                    self.item_kind = ITEM_KINDS[next_kind]
                    self.game.show_notice(f"Item: {self.item_kind}")
                elif tool == "moving platform" and self.tool == "moving platform":
                    self.moving_solid = not self.moving_solid
                    self.game.show_notice("Moving platforms: " + ("solid" if self.moving_solid else "one-way"))
                elif tool == "enemy spawner" and self.tool == "enemy spawner":
                    self.spawner_direction = -self.spawner_direction
                    self.game.show_notice("Spawners: walkers go " + _direction_name(self.spawner_direction))
                elif tool in WALL_TOOLS and self.tool == tool:
                    next_retract = (WALL_RETRACTS.index(self.wall_retract) + 1) % len(WALL_RETRACTS)
                    self.wall_retract = WALL_RETRACTS[next_retract]
                    self.game.show_notice(f"New walls: {_retract_name(self.wall_retract)}")
                if tool != self.tool:
                    self.pending_move = None
                    self.selected_plate = None
                self.tool = tool

        ctrl = is_key_down(KeyboardKey.KEY_LEFT_CONTROL) or is_key_down(KeyboardKey.KEY_RIGHT_CONTROL)

        if is_mouse_button_pressed(MouseButton.MOUSE_BUTTON_RIGHT):
            if self.pending_move is not None:
                self.pending_move = None  # right-click cancels a moving platform that has no end yet
                self.game.show_notice("Moving platform cancelled")
            else:
                self._delete_at(mouse_x, mouse_y)
        elif is_mouse_button_pressed(MouseButton.MOUSE_BUTTON_LEFT):
            if self.pending_move is not None:
                self._finish_moving_platform(mouse_x, mouse_y)
            elif ctrl:
                self._start_move(mouse_x, mouse_y)
            elif self.tool in DRAG_TOOLS:
                self._start_drag(mouse_x, mouse_y)
            elif "enemy" in self.tool:
                self._place_enemy(mouse_x, mouse_y, REGULAR if self.tool == "regular enemy" else CHASER)
            elif self.tool == "flag":
                self._place_flag(mouse_x, mouse_y)
            elif self.tool == "item":
                self._place_item(mouse_x, mouse_y)
            elif self.tool == "pressure plate":
                self._click_plate_tool(mouse_x, mouse_y)
            elif self.tool == "scroller floor":
                self._place_scroller_floor(mouse_y)
            elif self.tool == "enemy spawner":
                self._place_spawner(mouse_x, mouse_y)
            else:
                self._place_me(mouse_x, mouse_y)

        if is_mouse_button_released(MouseButton.MOUSE_BUTTON_LEFT):
            if self.drag_start is not None:
                self._finish_box(mouse_x, mouse_y)
            elif self.moving is not None:
                self._finish_move(mouse_x, mouse_y)

    def _scroll_course(self, dt, wheel):
        """Arrow keys / mouse wheel move along the scroller section's course."""
        if self.level["scroller"] is None:
            return
        shift = is_key_down(KeyboardKey.KEY_LEFT_SHIFT) or is_key_down(KeyboardKey.KEY_RIGHT_SHIFT)
        speed = SCROLL_FAST_SPEED if shift else SCROLL_SPEED
        x = self.world.scroll_x
        if is_key_down(KeyboardKey.KEY_RIGHT):
            x += speed * dt
        if is_key_down(KeyboardKey.KEY_LEFT):
            x -= speed * dt
        x -= wheel * WHEEL_STEP  # wheel up = back toward the start
        if is_key_pressed(KeyboardKey.KEY_HOME):
            x = 0
        self.world.set_scroll(x)

    def render_background(self):
        """In edit mode, a block grid behind the level to line things up with.
        Drawn through the camera, like render_world."""
        if self.active:
            draw_grid(self.game.settings["world"], 0, self.world.camera_y)

    def render_world(self):
        """The editor's markers in the level (drawn through the camera)."""
        if not self.active:
            return
        mouse_x, mouse_y = self._mouse()
        self._draw_scroller_band()

        # Where each enemy starts (they walk away from it while playing),
        # since that's what moving and deleting enemies works with.
        for index in range(len(self.level["enemies"])):
            x, y, size, _ = self._enemy_rect(index)
            draw_rectangle_lines_ex(Rectangle(x, y, size, size), 2, ENEMY_START_COLOR)
        # Where each item starts (the player may have carried it away since).
        for item in self.level["items"]:
            width, height = item_size(self.game.settings, item["kind"])
            draw_rectangle_lines_ex(Rectangle(item["x"], item["y"], width, height), 2, ITEM_START_COLOR)
        self._draw_moving_paths()
        self._draw_wall_arrows()
        self._draw_plate_links()
        self._draw_spawners()
        if self.pending_move is not None:
            # The platform just drawn, and where it would travel to (centered on the mouse).
            box = self.pending_move
            end_x, end_y = self._move_end(box, mouse_x, mouse_y)
            draw_rectangle_lines_ex(Rectangle(box["x"], box["y"], box["width"], box["height"]), 2, MOVE_PATH_COLOR)
            draw_rectangle_lines_ex(Rectangle(end_x, end_y, box["width"], box["height"]), 2, PREVIEW_COLOR)
            draw_line_ex(Vector2(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2),
                         Vector2(end_x + box["width"] / 2, end_y + box["height"] / 2), 2, MOVE_PATH_COLOR)
            return

        if self.drag_start is not None:
            x, y, width, height = self._platform_rect(*self.drag_start, mouse_x + self.drag_shift, mouse_y)
            if self.tool == "pit" and self.level["scroller"] is not None:
                # A pit only has a left and right: show it across the section's floor.
                y, height = self.level["scroller"]["floor_y"], self.game.settings["world"]["ground_height"]
            draw_rectangle_lines_ex(Rectangle(x - self.drag_shift, y, width, height), 2, PREVIEW_COLOR)
        if self.moving is not None:
            x, y, width, height = self._moved_rect(mouse_x, mouse_y)
            draw_rectangle_lines_ex(Rectangle(x - self.moving[4], y, width, height), 2, PREVIEW_COLOR)
        if self.drag_start is None and self.moving is None:
            self._draw_cursor_preview(mouse_x, mouse_y)

    def _draw_scroller_band(self):
        """The scroller section's band (an outline), its entry gap and how far
        along its course the view is."""
        scroller = self.level["scroller"]
        if scroller is None:
            return
        world = self.game.settings["world"]
        top = scroller["floor_y"] - scroller["height"]
        bottom = scroller["floor_y"] + world["ground_height"]
        draw_rectangle_lines_ex(Rectangle(1, top, world["width"] - 2, bottom - top), 2, SCROLLER_COLOR)
        draw_line_ex(Vector2(scroller["gap"], scroller["floor_y"] - 30), Vector2(scroller["gap"], bottom),
                     2, SCROLLER_COLOR)
        draw_text(f"scroller section: course {int(self.world.scroll_x)} / {scroller['length']}  "
                  f"(arrows / wheel to scroll, HOME = start)", 10, int(top) + 6, 18, SCROLLER_COLOR)
        draw_text("entry gap", 6, int(scroller["floor_y"]) - 24, 16, SCROLLER_COLOR)

    def _draw_cursor_preview(self, mouse_x, mouse_y):
        """Show where a click with the selected tool would put things (after
        snapping), so there are no surprises."""
        tool = self.tool
        if tool in DRAG_TOOLS:
            # A crosshair on the snapped point a drag would start from.
            shift = self._shift_at(mouse_y)
            x, y = self._snap(mouse_x + shift) - shift, self._snap(mouse_y)
            draw_line_ex(Vector2(x - 10, y), Vector2(x + 10, y), 2, PREVIEW_COLOR)
            draw_line_ex(Vector2(x, y - 10), Vector2(x, y + 10), 2, PREVIEW_COLOR)
            return
        if tool == "scroller floor":
            y = self._snap(mouse_y)
            draw_line_ex(Vector2(0, y), Vector2(self.game.screen_width, y), 2, PREVIEW_COLOR)
            return
        if tool == "enemy spawner":
            if self._spawner_at(mouse_x, mouse_y) is not None:
                return  # the wheel changes that one's interval; nothing new goes here
            x, feet_y = self._spawner_spot(mouse_x, mouse_y)
            size = self.game.settings["enemy"]["size"]
            _draw_spawner_marker(x, feet_y, size, self.spawner_direction, PREVIEW_COLOR)
            return
        if tool == "flag":
            _, _, width, height = flag_rect({"x": 0, "y": 0}, self.game.settings)
            box = (self._snap(mouse_x - width / 2), self._snap(mouse_y) - height, width, height)
        elif tool == "item":
            width, height = item_size(self.game.settings, self.item_kind)
            box = (*self._item_spot(mouse_x, mouse_y, self.item_kind), width, height)
        elif tool == "pressure plate":
            spot = self._plate_spot(mouse_x, mouse_y)
            if (spot is None or self._plate_at(mouse_x, mouse_y) is not None
                    or self._wall_at(mouse_x, mouse_y) is not None):
                return  # a click here selects or links instead (or does nothing)
            x, y, width = spot
            box = (x, y - PLATE_HEIGHT, width, PLATE_HEIGHT)
        elif "enemy" in tool:
            index = self._platform_under(mouse_x, mouse_y, still_only=True)
            if index is None:
                # Nowhere to put an enemy here: a small red X.
                draw_line_ex(Vector2(mouse_x - 8, mouse_y - 8), Vector2(mouse_x + 8, mouse_y + 8), 2,
                             ENEMY_START_COLOR)
                draw_line_ex(Vector2(mouse_x - 8, mouse_y + 8), Vector2(mouse_x + 8, mouse_y - 8), 2,
                             ENEMY_START_COLOR)
                return
            size = self.game.settings["enemy"]["size"]
            top = self.level["platforms"][index]["y"]
            box = (self._snap(mouse_x) - size / 2, top - size, size, size)
        else:  # place me (same position as _place_me)
            width, height = hitbox_size(self.game.settings)
            box = (mouse_x - width / 2, self._feet_y_for_place_me(mouse_x, mouse_y) - height, width, height)
        draw_rectangle_lines_ex(Rectangle(*box), 2, PREVIEW_COLOR)

    def render(self):
        """The help panel (fixed on the screen, only in edit mode, unless H hid it)."""
        if self.active and self.show_help:
            self._draw_help()

    # ------------------------------------------------------------------
    # Placing, moving and deleting
    # ------------------------------------------------------------------

    def _start_drag(self, mouse_x, mouse_y):
        """Start drawing a box. In the scroller band, platforms, decorations
        and pits go on its course (so the drag is measured along the course)."""
        in_band = self._in_band(mouse_y)
        if in_band and self.tool not in SCROLLER_TOOLS:
            self.game.show_notice(f"A {self.tool} can't go in the scroller section")
            return
        if self.tool == "pit" and not in_band:
            self.game.show_notice("Pits only go in the scroller section's floor")
            return
        self.drag_shift = self._shift_at(mouse_y)
        self.drag_start = (self._snap(mouse_x + self.drag_shift), self._snap(mouse_y))

    def _finish_box(self, mouse_x, mouse_y):
        """A drag has ended: add the platform, decoration, wall or pit it drew."""
        x, y, width, height = self._platform_rect(*self.drag_start, mouse_x + self.drag_shift, mouse_y)
        in_band = self.drag_shift != 0.0 or self._in_band(self.drag_start[1])
        self.drag_start = None
        level = self._copy_level()
        box = {"x": x, "y": y, "width": width, "height": height}
        if self.tool == "pit":
            level["scroller"]["pits"].append({"x": x, "width": width})
            self._apply(level, "Added a pit")
            return
        if self.tool == "moving platform":
            # Not added yet: the next click says where it travels to.
            self.pending_move = dict(box, solid=self.moving_solid)
            self.game.show_notice("Now click where it should travel to (right-click to cancel)")
            return
        if self.tool == "decoration":
            kind = "decorations"
        elif self.tool in WALL_TOOLS:
            kind = "walls"
            box["retract"] = self.wall_retract
            if self.tool == "partial wall":
                # Starts going back half its length (whole half blocks, at least
                # one); the mouse wheel over it changes that.
                half = wall_length(box) / 2
                box["distance"] = max(DISTANCE_STEP, round(half / DISTANCE_STEP) * DISTANCE_STEP)
        else:
            kind = "platforms"
            box["solid"] = self.tool == "solid platform"
        target = level["scroller"] if in_band else level
        target[kind].append(box)
        self._apply(level, f"Added a {self.tool}" + (" to the scroller section" if in_band else ""))

    def _place_enemy(self, mouse_x, mouse_y, kind):
        index = self._platform_under(mouse_x, mouse_y, still_only=True)
        if index is None:
            self.game.show_notice("Click on or just above a climb platform that doesn't move to put an enemy there")
            return
        level = self._copy_level()
        level["enemies"].append({"platform": index, "x": self._snap(mouse_x), "kind": kind})
        self._apply(level, f"Added a {kind} enemy")

    def _item_spot(self, mouse_x, mouse_y, kind):
        """Where an item of this kind placed at the mouse starts (its top-left
        corner): standing on the platform under the mouse if there is one,
        otherwise centered on the mouse (it falls from there when the level starts)."""
        width, height = item_size(self.game.settings, kind)
        x = self._snap(mouse_x) - width / 2
        index = self._platform_under(mouse_x, mouse_y)
        if index is not None:
            return x, self.level["platforms"][index]["y"] - height
        return x, self._snap(mouse_y) - height / 2

    def _place_item(self, mouse_x, mouse_y):
        if self._in_band(mouse_y):
            self.game.show_notice("Items can't go in the scroller section")
            return
        level = self._copy_level()
        x, y = self._item_spot(mouse_x, mouse_y, self.item_kind)
        level["items"].append({"x": x, "y": y, "kind": self.item_kind})
        self._apply(level, f"Added a {self.item_kind} item")

    def _move_end(self, box, mouse_x, mouse_y):
        """Where a moving platform's far end goes for a click at the mouse:
        the platform centered on the mouse (snapped)."""
        return self._snap(mouse_x - box["width"] / 2), self._snap(mouse_y - box["height"] / 2)

    def _finish_moving_platform(self, mouse_x, mouse_y):
        """The click after drawing a moving platform: add it, travelling to here."""
        box = self.pending_move
        self.pending_move = None
        to_x, to_y = self._move_end(box, mouse_x, mouse_y)
        level = self._copy_level()
        level["platforms"].append(dict(box, move={"to_x": to_x, "to_y": to_y}))
        self._apply(level, "Added a moving platform")

    def _change_speed(self, index, wheel):
        """Mouse wheel over a moving platform: make it faster (up) or slower (down)."""
        level = self._copy_level()
        move = level["platforms"][index]["move"]
        speed = move.get("speed", self.game.settings["mechanisms"]["moving_platform_speed"])
        move["speed"] = max(MIN_SPEED, round(speed + wheel * SPEED_STEP))
        self._apply(level, f"Moving platform speed: {move['speed']} px/s")

    def _plate_spot(self, mouse_x, mouse_y):
        """Where a pressure plate laid at the mouse goes: (x, floor y, width)
        on the platform that doesn't move under the mouse, or on the ground
        strip; None if there's nothing to lay it on."""
        block = self.game.settings["world"]["block_size"]
        width = PLATE_WIDTH_BLOCKS * block
        index = self._platform_under(mouse_x, mouse_y, still_only=True)
        if index is not None:
            floor_y = self.level["platforms"][index]["y"]
        else:
            world = self.game.settings["world"]
            ground_y = world["height"] - world["ground_height"]
            if not ground_y - block <= mouse_y <= world["height"]:
                return None
            floor_y = ground_y
        return self._snap(mouse_x) - width / 2, floor_y, width

    def _click_plate_tool(self, mouse_x, mouse_y):
        """The pressure plate tool: click a plate to select it, click a wall
        to link it to (or unlink it from) the selected plate, or click on a
        platform to lay a new plate there (it's selected straight away)."""
        plate = self._plate_at(mouse_x, mouse_y)
        if plate is not None:
            self.selected_plate = None if plate == self.selected_plate else plate
            self.game.show_notice("Plate selected: click walls to link them" if self.selected_plate is not None
                                  else "Plate unselected")
            return
        wall = self._wall_at(mouse_x, mouse_y)
        if wall is not None:
            if self.selected_plate is None:
                self.game.show_notice("Select a pressure plate first (click it)")
                return
            level = self._copy_level()
            links = level["plates"][self.selected_plate]["walls"]
            link = wall not in links  # clicking a linked wall unlinks it
            if link:
                links.append(wall)
            else:
                links.remove(wall)
            self._apply(level, "Linked the wall" if link else "Unlinked the wall")
            return
        spot = self._plate_spot(mouse_x, mouse_y)
        if spot is None:
            self.selected_plate = None
            return
        x, y, width = spot
        level = self._copy_level()
        level["plates"].append({"x": x, "y": y, "width": width, "walls": []})
        self.selected_plate = len(level["plates"]) - 1
        self._apply(level, "Added a pressure plate: now click walls to link them")

    def _place_scroller_floor(self, mouse_y):
        """Put the scroller section's floor at the mouse: everything in the
        section moves up or down with it. Makes an empty section if the
        level has none."""
        level = self._copy_level()
        floor_y = self._snap(mouse_y)
        scroller = level["scroller"]
        if scroller is None:
            level["scroller"] = dict(SCROLLER_DEFAULTS, floor_y=floor_y, physics={}, platforms=[], pits=[],
                                     decorations=[])
            self._apply(level, "Added a scroller section")
            return
        dy = floor_y - scroller["floor_y"]
        scroller["floor_y"] = floor_y
        for box in scroller["platforms"] + scroller["decorations"]:
            box["y"] += dy
        self._apply(level, "Moved the scroller section")

    def _spawner_spot(self, mouse_x, mouse_y):
        """Where a spawner placed at the mouse goes: (center x, feet y), the
        feet on the platform under the mouse (or the ground strip) if there is
        one, otherwise at the mouse."""
        index = self._platform_under(mouse_x, mouse_y, still_only=True)
        if index is not None:
            return self._snap(mouse_x), self.level["platforms"][index]["y"]
        world = self.game.settings["world"]
        ground_y = world["height"] - world["ground_height"]
        if ground_y - world["block_size"] <= mouse_y <= world["height"]:
            return self._snap(mouse_x), ground_y
        return self._snap(mouse_x), self._snap(mouse_y)

    def _place_spawner(self, mouse_x, mouse_y):
        if self._in_band(mouse_y):
            self.game.show_notice("Spawners can't go in the scroller section")
            return
        if self._spawner_at(mouse_x, mouse_y) is not None:
            return  # one is already here (the wheel changes its interval)
        level = self._copy_level()
        x, y = self._spawner_spot(mouse_x, mouse_y)
        interval = self.game.settings["enemy"]["spawn_interval"]
        level["spawners"].append({"x": x, "y": y, "direction": self.spawner_direction, "interval": interval})
        self._apply(level, f"Added a spawner (walkers go {_direction_name(self.spawner_direction)}, "
                           f"every {interval} s)")

    def _change_interval(self, index, wheel):
        """Mouse wheel over a spawner: a longer (up) or shorter (down) wait between walkers."""
        level = self._copy_level()
        spawner = level["spawners"][index]
        spawner["interval"] = max(MIN_INTERVAL, round(spawner["interval"] + wheel * INTERVAL_STEP, 2))
        self._apply(level, f"Spawner: a walker every {spawner['interval']} s")

    def _change_distance(self, index, wheel):
        """Mouse wheel over a wall (partial wall tool): it goes back further
        (up) or less far (down). Going back its whole length makes it an
        ordinary retracting wall again."""
        level = self._copy_level()
        wall = level["walls"][index]
        length = wall_length(wall)
        distance = wall.get("distance", length) + wheel * DISTANCE_STEP
        distance = max(DISTANCE_STEP, min(length, round(distance)))
        if distance >= length:
            wall.pop("distance", None)
            message = "Wall goes back all the way"
        else:
            wall["distance"] = distance
            message = f"Wall goes back {distance} px of {round(length)}"
        self._apply(level, message)

    def _place_flag(self, mouse_x, mouse_y):
        level = self._copy_level()
        _, _, width, height = flag_rect({"x": 0, "y": 0}, self.game.settings)
        # The mouse is where the bottom middle of the pole goes.
        level["flag"] = self._flag_from_screen(level, self._snap(mouse_x - width / 2), self._snap(mouse_y) - height)
        self._apply(level, "Moved the flag")

    def _flag_from_screen(self, level, x, y):
        """The flag to store for one drawn with its top-left at screen (x, y):
        in the scroller section its x is along the course (core/level.py flag_now)."""
        flag = {"x": x, "y": y}
        if flag_in_scroller(flag, level, self.game.settings):
            flag["x"] += self.world.scroll_x
        return flag

    def _feet_y_for_place_me(self, mouse_x, mouse_y):
        """Where "place me" puts the feet: on top of whatever platform is under
        the mouse right now (the scroller's too), otherwise at the mouse."""
        reach = self.game.settings["world"]["block_size"]
        best = None
        for p in self.world.platforms_now():
            if p["x"] <= mouse_x <= p["x"] + p["width"] and p["y"] - reach <= mouse_y <= p["y"] + p["height"]:
                if best is None or p["y"] < best:
                    best = p["y"]
        return best if best is not None else mouse_y

    def _place_me(self, mouse_x, mouse_y):
        """Put the player's character at the mouse: standing on the platform
        under it if there is one, otherwise with its feet at the mouse."""
        width, height = hitbox_size(self.game.settings)
        self.world.place_player(mouse_x - width / 2, self._feet_y_for_place_me(mouse_x, mouse_y) - height)

    def _delete_at(self, x, y):
        level = self._copy_level()
        if self._in_band(y):
            self._delete_in_scroller(level, x + self.world.scroll_x, y)
            return
        enemy = self._enemy_at(x, y)
        if enemy is not None:
            del level["enemies"][enemy]
            self._apply(level, "Deleted an enemy")
        elif self._spawner_at(x, y) is not None:
            del level["spawners"][self._spawner_at(x, y)]
            self._apply(level, "Deleted a spawner")
        elif self._item_at(x, y) is not None:
            del level["items"][self._item_at(x, y)]
            self._apply(level, "Deleted an item")
        elif self._plate_at(x, y) is not None:
            del level["plates"][self._plate_at(x, y)]
            self.selected_plate = None
            self._apply(level, "Deleted a pressure plate")
        elif self._wall_at(x, y) is not None:
            doomed = self._wall_at(x, y)
            del level["walls"][doomed]
            # Plates forget the deleted wall, and links to later walls move down one.
            for plate in level["plates"]:
                plate["walls"] = [i - (1 if i > doomed else 0) for i in plate["walls"] if i != doomed]
            self._apply(level, "Deleted a wall")
        elif self._flag_at(x, y):
            level["flag"] = None
            self._apply(level, "Deleted the flag")
        elif self._decoration_picked(x, y) is not None:
            del level["decorations"][self._decoration_picked(x, y)]
            self._apply(level, "Deleted a decoration")
        else:
            platform = self._platform_at(x, y)
            if platform is None:
                return
            # A platform's enemies go with it, and enemies on later platforms
            # now point at an index one lower.
            del level["platforms"][platform]
            level["enemies"] = [dict(e, platform=e["platform"] - (1 if e["platform"] > platform else 0))
                                for e in level["enemies"] if e["platform"] != platform]
            self._apply(level, "Deleted a platform")

    def _delete_in_scroller(self, level, course_x, y):
        """Right-click in the scroller band (course_x: the mouse along the
        course): fill in a pit, or delete a decoration or an obstacle."""
        scroller = level["scroller"]
        if self._flag_at(course_x - self.world.scroll_x, y):
            level["flag"] = None
            self._apply(level, "Deleted the flag")
            return
        if y >= scroller["floor_y"]:
            for index, pit in enumerate(scroller["pits"]):
                if pit["x"] <= course_x <= pit["x"] + pit["width"]:
                    del scroller["pits"][index]
                    self._apply(level, "Filled in a pit")
                    return
        decoration = _box_at(scroller["decorations"], course_x, y)
        platform = _box_at(scroller["platforms"], course_x, y)
        if decoration is not None and (self.tool == "decoration" or platform is None):
            del scroller["decorations"][decoration]
            self._apply(level, "Deleted a decoration")
        elif platform is not None:
            del scroller["platforms"][platform]
            self._apply(level, "Deleted a scroller obstacle")

    def _start_move(self, x, y):
        """Grab whatever is under the mouse (an enemy first, then an item, the
        flag, a decoration, a wall, a platform)."""
        if self._flag_at(x, y):
            flag_x, flag_y, _, _ = flag_now(self.level, self.game.settings, self.world.scroll_x)
            self.moving = ("flag", None, x - flag_x, y - flag_y, 0.0)
            return
        if self._in_band(y):
            shift = self.world.scroll_x
            scroller = self.level["scroller"]
            decoration = _box_at(scroller["decorations"], x + shift, y)
            platform = _box_at(scroller["platforms"], x + shift, y)
            if decoration is not None and (self.tool == "decoration" or platform is None):
                box = scroller["decorations"][decoration]
                self.moving = ("scroller decoration", decoration, x + shift - box["x"], y - box["y"], shift)
            elif platform is not None:
                box = scroller["platforms"][platform]
                self.moving = ("scroller platform", platform, x + shift - box["x"], y - box["y"], shift)
            return
        enemy = self._enemy_at(x, y)
        if enemy is not None:
            self.moving = ("enemy", enemy, 0, 0, 0.0)
            return
        spawner = self._spawner_at(x, y)
        if spawner is not None:
            self.moving = ("spawner", spawner, 0, 0, 0.0)
            return
        item = self._item_at(x, y)
        if item is not None:
            self.moving = ("item", item, 0, 0, 0.0)
            return
        level = self.level
        decoration = self._decoration_picked(x, y)
        if decoration is not None:
            data = level["decorations"][decoration]
            self.moving = ("decoration", decoration, x - data["x"], y - data["y"], 0.0)
            return
        wall = self._wall_at(x, y)
        if wall is not None:
            data = level["walls"][wall]
            self.moving = ("wall", wall, x - data["x"], y - data["y"], 0.0)
            return
        platform = self._platform_at(x, y)
        if platform is not None:
            data = level["platforms"][platform]
            self.moving = ("platform", platform, x - data["x"], y - data["y"], 0.0)

    def _finish_move(self, mouse_x, mouse_y):
        what, index, _, _, _ = self.moving
        x, y, _, _ = self._moved_rect(mouse_x, mouse_y)
        self.moving = None
        level = self._copy_level()
        if what == "platform":
            self._move_platform(level, index, x, y)
        elif what in ("decoration", "wall"):
            level[what + "s"][index].update(x=x, y=y)
        elif what == "scroller platform":
            level["scroller"]["platforms"][index].update(x=x, y=y)
        elif what == "scroller decoration":
            level["scroller"]["decorations"][index].update(x=x, y=y)
        elif what == "flag":
            level["flag"] = self._flag_from_screen(level, x, y)
        elif what == "item":
            level["items"][index].update(x=x, y=y)
        elif what == "spawner":
            spawn_x, spawn_y = self._spawner_spot(mouse_x, mouse_y)
            level["spawners"][index].update(x=spawn_x, y=spawn_y)
        else:
            platform = self._platform_under(mouse_x, mouse_y, still_only=True)
            if platform is None:
                self.game.show_notice("Enemies have to go on a climb platform that doesn't move")
                return
            level["enemies"][index].update(platform=platform, x=self._snap(mouse_x))
        self._apply(level, f"Moved the {what}")

    @staticmethod
    def _move_platform(level, index, x, y):
        platform = level["platforms"][index]
        dx, dy = x - platform["x"], y - platform["y"]
        platform["x"], platform["y"] = x, y
        if "move" in platform:  # a moving platform's whole path moves with it
            platform["move"]["to_x"] += dx
            platform["move"]["to_y"] += dy
        for enemy in level["enemies"]:
            if enemy["platform"] == index:
                enemy["x"] += dx  # its enemies ride along

    def _apply(self, level, message):
        """Use the changed level: save it, use it straight away, say what happened."""
        level = clean_level(level)
        save_level(level, self.game.level_file)
        self.file_time = self._file_time()  # our own save isn't an outside change
        self.world.set_level(level)
        self.game.show_notice(message)

    # ------------------------------------------------------------------
    # Watching the level file for changes made outside the game
    # ------------------------------------------------------------------

    def _watch_file(self, dt):
        self.file_check_left -= dt
        if self.file_check_left > 0:
            return
        self.file_check_left = FILE_CHECK_SECONDS
        file_time = self._file_time()
        if file_time == self.file_time:
            return
        self.file_time = file_time
        try:
            level = load_level(self.game.level_file)
        except (OSError, ValueError, KeyError, TypeError) as error:
            # Probably saved halfway through an edit; keep the old level.
            self.game.show_notice(f"{self.game.level_file} not loaded: {error}")
            return
        self.world.set_level(level)
        self.game.show_notice(f"Reloaded data/{self.game.level_file}")

    def _file_time(self):
        try:
            return os.path.getmtime(level_path(self.game.level_file))
        except OSError:
            return None

    # ------------------------------------------------------------------
    # Finding things in the level
    # ------------------------------------------------------------------

    @property
    def level(self):
        return self.world.level

    def _mouse(self):
        """The mouse position in the level (the screen position plus the camera)."""
        x, y = self.game.mouse_position()
        return x, y + self.world.camera_y

    def _in_band(self, y):
        """True if world y is inside the scroller section's band (outlined in edit mode)."""
        scroller = self.level["scroller"]
        if scroller is None:
            return False
        bottom = scroller["floor_y"] + self.game.settings["world"]["ground_height"]
        return scroller["floor_y"] - scroller["height"] <= y <= bottom

    def _shift_at(self, y):
        """How far to shift a screen x to get the x to store: along the
        scroller's course inside its band (it has scrolled scroll_x), none elsewhere."""
        return self.world.scroll_x if self._in_band(y) else 0.0

    def _copy_level(self):
        # A deep copy, so the level being played isn't changed until _apply().
        return copy.deepcopy(self.level)

    def _snap(self, value, blocks=0.5):
        """Round to the nearest half block (or that many blocks), so things
        line up easily. While ALT is held, only to the nearest whole pixel
        (exactly at the mouse)."""
        if is_key_down(KeyboardKey.KEY_LEFT_ALT) or is_key_down(KeyboardKey.KEY_RIGHT_ALT):
            return round(value)
        step = self.game.settings["world"]["block_size"] * blocks
        snapped = round(value / step) * step
        # 200 instead of 200.0, so the level file stays tidy.
        return int(snapped) if float(snapped).is_integer() else snapped

    def _platform_rect(self, start_x, start_y, mouse_x, mouse_y):
        """The platform a drag from (start_x, start_y) to the mouse would make.
        Positions and widths snap to half a block, heights to a quarter block
        (so a platform can be a quarter block thin). At least half a block
        wide and a quarter block tall, so a click still makes one."""
        block = self.game.settings["world"]["block_size"]
        end_x = self._snap(mouse_x)
        x, width = min(start_x, end_x), max(abs(end_x - start_x), block / 2)
        if mouse_y >= start_y:
            # Dragged down: the top stays where the drag started.
            y, height = start_y, self._snap(mouse_y - start_y, 0.25)
        else:
            # Dragged up: the top is at the mouse, snapped like any position.
            y = self._snap(mouse_y)
            height = start_y - y
        return x, y, width, max(height, block / 4)

    def _moved_rect(self, mouse_x, mouse_y):
        """Where the thing being moved would end up: (x, y, width, height),
        along the course for something in the scroller section."""
        what, index, offset_x, offset_y, shift = self.moving
        boxes = {"platform": self.level["platforms"], "decoration": self.level["decorations"],
                 "wall": self.level["walls"]}
        if self.level["scroller"] is not None:
            boxes["scroller platform"] = self.level["scroller"]["platforms"]
            boxes["scroller decoration"] = self.level["scroller"]["decorations"]
        if what in boxes:
            box = boxes[what][index]
            return (self._snap(mouse_x + shift - offset_x), self._snap(mouse_y - offset_y),
                    box["width"], box["height"])
        if what == "flag":
            _, _, width, height = flag_rect(self.level["flag"], self.game.settings)
            return self._snap(mouse_x - offset_x), self._snap(mouse_y - offset_y), width, height
        if what == "item":
            kind = self.level["items"][index]["kind"]
            return (*self._item_spot(mouse_x, mouse_y, kind), *item_size(self.game.settings, kind))
        size = self.game.settings["enemy"]["size"]
        if what == "spawner":
            spawn_x, spawn_y = self._spawner_spot(mouse_x, mouse_y)
            return spawn_x - size / 2, spawn_y - size, size, size
        platform = self._platform_under(mouse_x, mouse_y)
        top = self.level["platforms"][platform]["y"] if platform is not None else mouse_y
        return self._snap(mouse_x) - size / 2, top - size, size, size

    def _enemy_rect(self, index):
        """Where enemy number index starts: (x, y, size, size)."""
        enemy = self.level["enemies"][index]
        size = self.game.settings["enemy"]["size"]
        top = self.level["platforms"][enemy["platform"]]["y"]
        return enemy["x"] - size / 2, top - size, size, size

    def _enemy_at(self, x, y):
        for index in reversed(range(len(self.level["enemies"]))):
            if _inside(x, y, *self._enemy_rect(index)):
                return index
        return None

    def _spawner_rect(self, index):
        """Where spawner number index makes its walkers: (x, y, size, size)."""
        spawner = self.level["spawners"][index]
        size = self.game.settings["enemy"]["size"]
        return spawner["x"] - size / 2, spawner["y"] - size, size, size

    def _spawner_at(self, x, y):
        for index in reversed(range(len(self.level["spawners"]))):
            if _inside(x, y, *self._spawner_rect(index)):
                return index
        return None

    def _item_at(self, x, y):
        """The index of the item whose starting spot is under the mouse (the newest first), or None."""
        items = self.level["items"]
        for index in reversed(range(len(items))):
            width, height = item_size(self.game.settings, items[index]["kind"])
            if _inside(x, y, items[index]["x"], items[index]["y"], width, height):
                return index
        return None

    def _wall_at(self, x, y):
        """The index of the retracting wall under the mouse (drawn fully up), or None."""
        return _box_at(self.level["walls"], x, y)

    def _plate_at(self, x, y):
        """The index of the pressure plate under the mouse (with a little room
        around it, since plates are thin), or None."""
        for index, plate in enumerate(self.level["plates"]):
            if _inside(x, y, plate["x"], plate["y"] - PLATE_HEIGHT - 4, plate["width"], PLATE_HEIGHT + 8):
                return index
        return None

    def _moving_platform_at(self, x, y):
        """The index of the moving platform under the mouse (at its start), or None."""
        index = self._platform_at(x, y)
        if index is not None and "move" in self.level["platforms"][index]:
            return index
        return None

    def _flag_at(self, x, y):
        """True if screen (x, y) is on the flag, where it is now."""
        flag_area = flag_now(self.level, self.game.settings, self.world.scroll_x)
        return flag_area is not None and _inside(x, y, *flag_area)

    def _decoration_picked(self, x, y):
        """The decoration a click at (x, y) means, or None. If a platform is
        also there, the platform wins unless the decoration tool is selected."""
        decoration = _box_at(self.level["decorations"], x, y)
        if decoration is not None and (self.tool == "decoration" or self._platform_at(x, y) is None):
            return decoration
        return None

    def _platform_at(self, x, y):
        """The index of the climb platform under the mouse (the newest, if they overlap), or None."""
        return _box_at(self.level["platforms"], x, y)

    def _platform_under(self, x, y, still_only=False):
        """The climb platform something clicked at (x, y) would stand on: the
        highest one at or below the mouse, within a block. None if there
        isn't one. still_only leaves out moving platforms."""
        reach = self.game.settings["world"]["block_size"]
        best = None
        for index, p in enumerate(self.level["platforms"]):
            if still_only and "move" in p:
                continue
            if p["x"] <= x <= p["x"] + p["width"] and p["y"] - reach <= y <= p["y"] + p["height"]:
                if best is None or p["y"] < self.level["platforms"][best]["y"]:
                    best = index
        return best

    # ------------------------------------------------------------------
    # Showing the moving parts
    # ------------------------------------------------------------------

    def _draw_moving_paths(self):
        """Each moving platform's far end (an outline) and the line it travels
        along, with its speed."""
        default_speed = self.game.settings["mechanisms"]["moving_platform_speed"]
        for platform in self.level["platforms"]:
            move = platform.get("move")
            if move is None:
                continue
            width, height = platform["width"], platform["height"]
            draw_rectangle_lines_ex(Rectangle(move["to_x"], move["to_y"], width, height), 2, MOVE_PATH_COLOR)
            draw_line_ex(Vector2(platform["x"] + width / 2, platform["y"] + height / 2),
                         Vector2(move["to_x"] + width / 2, move["to_y"] + height / 2), 2, MOVE_PATH_COLOR)
            draw_text(f"{move.get('speed', default_speed)} px/s", int(move["to_x"]), int(move["to_y"] - 20),
                      16, MOVE_PATH_COLOR)

    def _draw_spawners(self):
        """Each spawner: an outline where its walkers appear, an arrow the way
        they walk, and how often they come."""
        size = self.game.settings["enemy"]["size"]
        for spawner in self.level["spawners"]:
            _draw_spawner_marker(spawner["x"], spawner["y"], size, spawner["direction"], SPAWNER_COLOR)
            draw_text(f"every {spawner['interval']} s", int(spawner["x"] - size / 2), int(spawner["y"] - size - 40),
                      16, SPAWNER_COLOR)

    def _draw_wall_arrows(self):
        """An arrow in the middle of each retracting wall pointing the way it
        goes away (down, or towards the end a sliding floor slides into). A
        partial wall also gets a dashed outline of what's left of it when it
        has gone back as far as it goes, and how far that is."""
        for wall in self.level["walls"]:
            if "distance" in wall:
                left = wall_now(wall, 0.0)  # the wall as it is when it has gone back all it can
                _draw_dashed_rect(left["x"], left["y"], left["width"], left["height"], PLATE_LINK_ARROW_COLOR)
                draw_text(f"goes back {round(wall_travel(wall))} px", int(wall["x"]), int(wall["y"]) - 22, 16,
                          TEXT_COLOR)
            middle = Vector2(wall["x"] + wall["width"] / 2, wall["y"] + wall["height"] / 2)
            dx, dy = {RETRACT_LEFT: (-1, 0), RETRACT_RIGHT: (1, 0)}.get(wall["retract"], (0, 1))
            length = 14
            tail = Vector2(middle.x - dx * length, middle.y - dy * length)
            tip = Vector2(middle.x + dx * length, middle.y + dy * length)
            draw_line_ex(tail, tip, 3, PLATE_LINK_ARROW_COLOR)
            # The two short lines of the arrowhead, back from the tip at an angle.
            for side in (-1, 1):
                draw_line_ex(tip, Vector2(tip.x - dx * 8 + dy * 6 * side, tip.y - dy * 8 + dx * 6 * side), 3,
                             PLATE_LINK_ARROW_COLOR)

    def _draw_plate_links(self):
        """A line from each pressure plate to every wall it lowers (the
        selected plate's lines brighter), and a box round the selected plate."""
        walls = self.level["walls"]
        for index, plate in enumerate(self.level["plates"]):
            selected = index == self.selected_plate
            color = SELECTED_LINK_COLOR if selected else LINK_COLOR
            start = Vector2(plate["x"] + plate["width"] / 2, plate["y"] - PLATE_HEIGHT / 2)
            for wall_index in plate["walls"]:
                wall = walls[wall_index]
                end = Vector2(wall["x"] + wall["width"] / 2, wall["y"] + wall["height"] / 2)
                draw_line_ex(start, end, 3 if selected else 2, color)
            if selected:
                draw_rectangle_lines_ex(Rectangle(plate["x"] - 4, plate["y"] - PLATE_HEIGHT - 4,
                                                  plate["width"] + 8, PLATE_HEIGHT + 8), 2, SELECTED_LINK_COLOR)

    # ------------------------------------------------------------------
    # The help panel
    # ------------------------------------------------------------------

    def _draw_help(self):
        lines = ["EDIT MODE  (E to leave, H = hide this)", f"TAB: tools page {self.page + 1} / {len(PAGES)}"]
        for number, tool in enumerate(PAGES[self.page].values(), start=1):
            marker = ">" if tool == self.tool else " "
            if tool == "item":
                tool = f"item: {self.item_kind} (9 again = next kind)"
            elif tool == "moving platform":
                tool = f"moving platform: {'solid' if self.moving_solid else 'one-way'} (1 again = switch)"
            lines.append(f"{marker} {number}  {tool}")
        if self.tool == "moving platform":
            lines += ["Drag it out, then click its far end", "Wheel over one: faster / slower"]
        elif self.tool == "pressure plate":
            lines += ["Click a platform: new plate", "Click a plate: select it",
                      "Click a wall: link / unlink it"]
        elif self.tool == "scroller floor":
            lines += ["Click: put the scroller's floor here"]
        elif self.tool == "enemy spawner":
            lines += [f"Walkers go {_direction_name(self.spawner_direction)} (5 again = switch)",
                      "Wheel over one: interval"]
        elif self.tool in WALL_TOOLS:
            key = "2" if self.tool == "retracting wall" else "6"
            lines += [f"New walls: {_retract_name(self.wall_retract)}", f"  ({key} again = switch)"]
            if self.tool == "partial wall":
                lines += ["Wheel over a wall: how far it goes back"]
        if self.level["scroller"] is not None:
            lines += ["Scroller: arrows / wheel over it", "  (SHIFT faster, HOME = start)"]
        lines += ["Left: place / drag a platform", "Ctrl + drag: move", "Right-click: delete",
                  "ALT: no snapping",
                  f"F: fly mode ({'ON' if self.world.player.flying else 'off'})"]

        font_size = 18
        line_height = 22
        x, y = 90, 130  # right of the progress bar
        # measure_text (ui/text.py) gives a decimal width; draw_rectangle needs whole pixels.
        width = int(max(measure_text(line, font_size) for line in lines)) + 20
        draw_rectangle(x - 10, y - 10, width, len(lines) * line_height + 14, PANEL_COLOR)
        for number, line in enumerate(lines):
            color = PREVIEW_COLOR if line.startswith(">") or "ON" in line else TEXT_COLOR
            draw_text(line, x, y + number * line_height, font_size, color)


def _inside(px, py, x, y, width, height):
    return x <= px <= x + width and y <= py <= y + height


def _box_at(boxes, x, y):
    """The index of the last box in boxes (dicts with x, y, width, height)
    that (x, y) is inside, or None."""
    for index in reversed(range(len(boxes))):
        box = boxes[index]
        if _inside(x, y, box["x"], box["y"], box["width"], box["height"]):
            return index
    return None


def _direction_name(direction):
    return "right" if direction > 0 else "left"


def _retract_name(retract):
    """How the help panel and notices describe a wall's retract direction."""
    return {RETRACT_LEFT: "slide left (floor)", RETRACT_RIGHT: "slide right (floor)"}.get(retract, "sink down")


def _draw_dashed_rect(x, y, width, height, color, dash=8):
    """A rectangle outline drawn in short dashes."""
    corners = [(x, y), (x + width, y), (x + width, y + height), (x, y + height)]
    for (x1, y1), (x2, y2) in zip(corners, corners[1:] + corners[:1]):
        length = max(abs(x2 - x1), abs(y2 - y1))
        steps = int(length // (dash * 2)) + 1
        for step in range(steps):
            start = step * dash * 2 / length if length else 0
            end = min(1.0, (step * dash * 2 + dash) / length) if length else 0
            draw_line_ex(Vector2(x1 + (x2 - x1) * start, y1 + (y2 - y1) * start),
                         Vector2(x1 + (x2 - x1) * end, y1 + (y2 - y1) * end), 2, color)


def _draw_spawner_marker(center_x, feet_y, size, direction, color):
    """A spawner in edit mode: the outline of a walker standing there and an
    arrow above it pointing the way walkers go."""
    draw_rectangle_lines_ex(Rectangle(center_x - size / 2, feet_y - size, size, size), 2, color)
    arrow_y = feet_y - size - 12
    tip_x = center_x + direction * size / 2
    draw_line_ex(Vector2(center_x - direction * size / 2, arrow_y), Vector2(tip_x, arrow_y), 3, color)
    draw_line_ex(Vector2(tip_x, arrow_y), Vector2(tip_x - direction * 8, arrow_y - 6), 3, color)
    draw_line_ex(Vector2(tip_x, arrow_y), Vector2(tip_x - direction * 8, arrow_y + 6), 3, color)
