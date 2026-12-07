"""The host's in-game level editor (a development tool, not part of the game).

Press E while hosting to switch edit mode on or off. In edit mode:

    1  one-way platform   drag with the left mouse button to draw it
    2  solid platform     drag to draw it
    3  regular enemy      click on (or just above) a platform
    4  chaser enemy       click on (or just above) a platform
    5  flag               click where it should stand (there is only one)
    6  place me           click to put your own character there (on the platform under the mouse)
    7  decoration         drag to draw a see-through block with no collision, for
                          building arrows and other hints for players out of blocks
    8  pit                runner levels: drag sideways to remove the ground there
                          (right-click in the gap to fill it back in)
    9  item               click to place an item that players can pick up and throw
                          (on the platform under the mouse, or it falls from there).
                          Press 9 again to switch to the next kind of item.
    TAB                   switch to the second page of tools (and back):
      1  moving platform  drag to draw it, then click where it should travel to
                          (press 1 again to switch between one-way and solid).
                          Mouse wheel over a moving platform: faster / slower
      2  retracting wall  drag to draw it, standing on a platform: it sinks into
                          the platform while a pressure plate linked to it is pressed
      3  pressure plate   click on a platform (or the ground) to lay one there; it
                          stays selected, so click walls to link / unlink them
                          to it (lines show the links). Click a plate to select it
    Ctrl + drag           move a platform (its enemies come with it), decoration, wall,
                          enemy, item or the flag
    Right-click           delete what's under the mouse (a platform takes its enemies
                          with it). Where a decoration and a platform overlap, the
                          decoration is picked while tool 7 is selected.
    M                     mirror mode: placing, moving and deleting platforms and
                          enemies also does the same for the other team (so do
                          walls, moving platforms and pressure plates; linking a
                          wall to a plate also links the two copies). Climb
                          levels: on the other side of the middle line. Runner
                          levels: in the same spot in the other lane, up to
                          where the lanes merge. (The flag isn't mirrored;
                          there's only one.)

Runner levels: while edit mode is on the screen stops scrolling, and the
arrow keys or the mouse wheel move along the course (SHIFT = faster, HOME =
back to the start). Leaving edit mode carries on scrolling from there.

F (in or out of edit mode) toggles fly mode: WASD flies your character
through everything, SHIFT flies faster, and your team's camera follows you
down as well as up.

Everything snaps to half a block, except platform heights, which snap to a
quarter block so platforms can be thinner (hold ALT to place exactly at the
mouse instead). Moving platforms wait at their starts while edit mode is on. In edit mode an outline follows the mouse showing exactly where
the selected tool will put things. Every change is saved to the level's file
in data/ (e.g. data/level2.json) straight away and sent to every player, so
they see it instantly. The editor also watches that file, so saving it from
a text editor reloads the level too (with or without edit mode on).
"""

import copy
import os

from pyray import *

from core.level import (
    CHASER, ITEM_KINDS, REGULAR, RUNNER, clean_level, flag_rect, level_path, load_level, save_level, split_end_x,
)
from entities.item import item_size
from entities.player import hitbox_size
from ui.draw import PLATE_HEIGHT, TEXT_COLOR, draw_grid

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
# The second page of tools (TAB): the level's moving parts.
PAGE_TWO_TOOLS = {
    KeyboardKey.KEY_ONE: "moving platform",
    KeyboardKey.KEY_TWO: "retracting wall",
    KeyboardKey.KEY_THREE: "pressure plate",
}
PAGES = (TOOLS, PAGE_TWO_TOOLS)
# Drawn by dragging out a box.
DRAG_TOOLS = ("one-way platform", "solid platform", "decoration", "pit", "moving platform", "retracting wall")
PLATE_WIDTH_BLOCKS = 1  # how wide a new pressure plate is
SPEED_STEP = 10  # px/s per mouse wheel notch, for a moving platform's speed
MIN_SPEED = 10
FILE_CHECK_SECONDS = 0.5  # how often to look for outside changes to the level file
SCROLL_SPEED = 900  # runner levels: how fast the arrow keys move along the course (px/s)
SCROLL_FAST_SPEED = 3000  # with SHIFT held
WHEEL_STEP = 200  # pixels per mouse wheel notch

PREVIEW_COLOR = Color(40, 120, 255, 255)
ENEMY_START_COLOR = Color(200, 40, 40, 255)
ITEM_START_COLOR = Color(190, 120, 0, 255)
MIRROR_LINE_COLOR = Color(160, 60, 200, 255)
MOVE_PATH_COLOR = Color(0, 150, 130, 255)  # a moving platform's path and far end
LINK_COLOR = Color(200, 120, 0, 140)  # a pressure plate's links to its walls
SELECTED_LINK_COLOR = Color(230, 60, 0, 255)
PANEL_COLOR = Color(255, 255, 255, 225)


class LevelEditor:
    def __init__(self, game):
        self.game = game
        self.active = False
        self.mirror = False
        self.tool = "one-way platform"
        self.item_kind = ITEM_KINDS[0]  # which kind of item the item tool places
        self.page = 0  # which page of tools the number keys pick from (TAB switches)
        self.moving_solid = False  # whether the moving platform tool makes solid platforms
        # A moving platform that has been drawn and is waiting for a click on
        # where it travels to, or None.
        self.pending_move = None
        self.selected_plate = None  # index of the pressure plate whose links clicks change
        self.drag_start = None  # where a platform drag started (snapped), or None
        # During Ctrl + drag: (what, index, grab offset x, grab offset y, index of its mirror or None)
        self.moving = None
        self.file_check_left = FILE_CHECK_SECONDS
        self.watched_file = game.session.level_file
        self.file_time = self._file_time()

    # ------------------------------------------------------------------
    # Every frame
    # ------------------------------------------------------------------

    def update(self, dt):
        self._watch_file(dt)
        session = self.game.session
        if is_key_pressed(KeyboardKey.KEY_F):
            session.set_flying(not session.is_flying())
            self.game.show_notice("Fly mode on (WASD, SHIFT = faster, F to stop)" if session.is_flying()
                                  else "Fly mode off")
        if is_key_pressed(KeyboardKey.KEY_E):
            self.active = not self.active
            self.drag_start = self.moving = self.pending_move = None
            session.set_scroll_paused(self.active)  # a runner level holds still while editing
            self.game.show_notice("Edit mode on (E to leave)" if self.active else "Edit mode off")
        if not self.active:
            return
        mouse_x, mouse_y = self._mouse()
        wheel = get_mouse_wheel_move()
        moving_index = self._moving_platform_at(mouse_x, mouse_y) if self.tool == "moving platform" else None
        if wheel != 0 and moving_index is not None:
            self._change_speed(moving_index, wheel)
            wheel = 0  # used up: don't scroll the course too
        if self.level["mode"] == RUNNER:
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
                if tool != self.tool:
                    self.pending_move = None
                    self.selected_plate = None
                self.tool = tool
        if is_key_pressed(KeyboardKey.KEY_M):
            self.mirror = not self.mirror
            self.game.show_notice("Mirror mode on" if self.mirror else "Mirror mode off")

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
                self.drag_start = (self._snap(mouse_x), self._snap(mouse_y))
            elif "enemy" in self.tool:
                self._place_enemy(mouse_x, mouse_y, REGULAR if self.tool == "regular enemy" else CHASER)
            elif self.tool == "flag":
                self._place_flag(mouse_x, mouse_y)
            elif self.tool == "item":
                self._place_item(mouse_x, mouse_y)
            elif self.tool == "pressure plate":
                self._click_plate_tool(mouse_x, mouse_y)
            else:
                self._place_me(mouse_x, mouse_y)

        if is_mouse_button_released(MouseButton.MOUSE_BUTTON_LEFT):
            if self.drag_start is not None:
                self._finish_box(mouse_x, mouse_y)
            elif self.moving is not None:
                self._finish_move(mouse_x, mouse_y)

    def _scroll_course(self, dt, wheel):
        """Runner levels: arrow keys / mouse wheel move along the course."""
        shift = is_key_down(KeyboardKey.KEY_LEFT_SHIFT) or is_key_down(KeyboardKey.KEY_RIGHT_SHIFT)
        speed = SCROLL_FAST_SPEED if shift else SCROLL_SPEED
        x = self.game.session.scroll_x
        if is_key_down(KeyboardKey.KEY_RIGHT):
            x += speed * dt
        if is_key_down(KeyboardKey.KEY_LEFT):
            x -= speed * dt
        x -= wheel * WHEEL_STEP  # wheel up = back toward the start
        if is_key_pressed(KeyboardKey.KEY_HOME):
            x = 0
        self.game.session.set_scroll(x)

    def render_background(self):
        """In edit mode, a block grid behind the level to line things up with.
        Drawn through the camera, like render_world."""
        if self.active:
            draw_grid(self.game.settings["world"], self.game.session.scroll_x, self._camera_y())

    def render_world(self):
        """The editor's markers in the level (drawn through the camera)."""
        if not self.active:
            return
        mouse_x, mouse_y = self._mouse()
        top = self._camera_y()
        if self.level["mode"] == RUNNER:
            # Where the lanes merge (mirror mode stops copying past here).
            line_x = split_end_x(self.level)
            draw_line_ex(Vector2(line_x, top), Vector2(line_x, top + self.game.screen_height), 2, MIRROR_LINE_COLOR)
            draw_text("lanes merge", int(line_x) + 6, int(top) + 140, 18, MIRROR_LINE_COLOR)
        elif self.mirror:
            line_x = self._mirror_line()
            draw_line_ex(Vector2(line_x, top), Vector2(line_x, top + self.game.screen_height), 2, MIRROR_LINE_COLOR)

        # Where each enemy starts (they walk away from it while playing),
        # since that's what moving and deleting enemies works with.
        for index in range(len(self.level["enemies"])):
            x, y, size, _ = self._enemy_rect(index)
            draw_rectangle_lines_ex(Rectangle(x, y, size, size), 2, ENEMY_START_COLOR)
        # Where each item starts (players may have carried it away since).
        for item in self.level["items"]:
            width, height = item_size(self.game.settings, item["kind"])
            draw_rectangle_lines_ex(Rectangle(item["x"], item["y"], width, height), 2, ITEM_START_COLOR)
        self._draw_moving_paths()
        self._draw_plate_links()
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
            x, y, width, height = self._platform_rect(*self.drag_start, mouse_x, mouse_y)
            if self.tool == "pit":  # a pit only has a left and right: show it across the ground
                world = self.game.settings["world"]
                y, height = world["height"] - world["ground_height"], world["ground_height"]
            draw_rectangle_lines_ex(Rectangle(x, y, width, height), 2, PREVIEW_COLOR)
        if self.moving is not None:
            x, y, width, height = self._moved_rect(mouse_x, mouse_y)
            draw_rectangle_lines_ex(Rectangle(x, y, width, height), 2, PREVIEW_COLOR)
        if self.drag_start is None and self.moving is None:
            self._draw_cursor_preview(mouse_x, mouse_y)

    def _draw_cursor_preview(self, mouse_x, mouse_y):
        """Show where a click with the selected tool would put things (after
        snapping), so there are no surprises."""
        tool = self.tool
        if tool in DRAG_TOOLS:
            # A crosshair on the snapped point a drag would start from.
            x, y = self._snap(mouse_x), self._snap(mouse_y)
            draw_line_ex(Vector2(x - 10, y), Vector2(x + 10, y), 2, PREVIEW_COLOR)
            draw_line_ex(Vector2(x, y - 10), Vector2(x, y + 10), 2, PREVIEW_COLOR)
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
        else:
            index = self._platform_under(mouse_x, mouse_y)
            if "enemy" in tool:
                index = self._platform_under(mouse_x, mouse_y, still_only=True)
                if index is None or self.level["mode"] == RUNNER:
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
                feet_y = self.level["platforms"][index]["y"] if index is not None else mouse_y
                box = (mouse_x - width / 2, feet_y - height, width, height)
        draw_rectangle_lines_ex(Rectangle(*box), 2, PREVIEW_COLOR)

    def render(self):
        """The help panel (fixed on the screen, only in edit mode)."""
        if self.active:
            self._draw_help()

    # ------------------------------------------------------------------
    # Placing, moving and deleting
    # ------------------------------------------------------------------

    def _finish_box(self, mouse_x, mouse_y):
        """A drag has ended: add the platform or decoration it drew."""
        x, y, width, height = self._platform_rect(*self.drag_start, mouse_x, mouse_y)
        self.drag_start = None
        level = self._copy_level()
        if self.tool == "pit":
            if level["mode"] != RUNNER:
                self.game.show_notice("Pits are only for runner levels")
                return
            level["pits"].append({"x": x, "width": width})
            self._apply(level, "Added a pit")
            return
        box = {"x": x, "y": y, "width": width, "height": height}
        if self.tool == "moving platform":
            # Not added yet: the next click says where it travels to.
            self.pending_move = dict(box, solid=self.moving_solid)
            self.game.show_notice("Now click where it should travel to (right-click to cancel)")
            return
        if self.tool == "decoration":
            kind = "decorations"
        elif self.tool == "retracting wall":
            kind = "walls"
        else:
            kind = "platforms"
            box["solid"] = self.tool == "solid platform"
        level[kind].append(box)
        mirrored = self._mirror_box(x, y, width, height)
        if self.mirror and mirrored is not None and mirrored != (x, y):
            level[kind].append(dict(box, x=mirrored[0], y=mirrored[1]))
        self._apply(level, f"Added a {self.tool}")

    def _place_enemy(self, mouse_x, mouse_y, kind):
        if self.level["mode"] == RUNNER:
            self.game.show_notice("Runner levels don't have enemies (yet)")
            return
        index = self._platform_under(mouse_x, mouse_y, still_only=True)
        if index is None:
            self.game.show_notice("Click on or just above a platform that doesn't move to put an enemy there")
            return
        level = self._copy_level()
        x = self._snap(mouse_x)
        level["enemies"].append({"platform": index, "x": x, "kind": kind})
        if self.mirror:
            mirrored = self._mirror_enemy_spot(x, self.level["platforms"][index]["y"])
            if mirrored is not None:
                level["enemies"].append({"platform": mirrored[1], "x": mirrored[0], "kind": kind})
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
        level = self._copy_level()
        x, y = self._item_spot(mouse_x, mouse_y, self.item_kind)
        level["items"].append({"x": x, "y": y, "kind": self.item_kind})
        width, height = item_size(self.game.settings, self.item_kind)
        mirrored = self._mirror_box(x, y, width, height)
        if self.mirror and mirrored is not None and mirrored != (x, y):
            level["items"].append({"x": mirrored[0], "y": mirrored[1], "kind": self.item_kind})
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
        start = self._mirror_box(box["x"], box["y"], box["width"], box["height"])
        end = self._mirror_box(to_x, to_y, box["width"], box["height"])
        if self.mirror and start is not None and end is not None and start != (box["x"], box["y"]):
            level["platforms"].append(dict(box, x=start[0], y=start[1], move={"to_x": end[0], "to_y": end[1]}))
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
            link = wall not in level["plates"][self.selected_plate]["walls"]  # clicking a linked wall unlinks it
            pairs = [(self.selected_plate, wall)]
            if self.mirror:
                # The other team's copy of the plate gets the same change for
                # the other team's copy of the wall.
                mirror_plate = self._mirror_plate(self.selected_plate)
                mirror_wall = self._mirror_index("walls", wall)
                if mirror_plate is not None and mirror_wall is not None:
                    pairs.append((mirror_plate, mirror_wall))
            for plate_index, wall_index in pairs:
                links = level["plates"][plate_index]["walls"]
                if link and wall_index not in links:
                    links.append(wall_index)
                elif not link and wall_index in links:
                    links.remove(wall_index)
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
        mirrored = self._mirror_plate_spot(x, y, width)
        if self.mirror and mirrored is not None:
            level["plates"].append({"x": mirrored[0], "y": mirrored[1], "width": width, "walls": []})
        self._apply(level, "Added a pressure plate: now click walls to link them")

    def _mirror_plate_spot(self, x, floor_y, width):
        """Where the other team's copy of a plate at x on the floor at floor_y
        goes: (x, floor y), or None if it has no copy."""
        mirrored = self._mirror_box(x, floor_y - PLATE_HEIGHT, width, PLATE_HEIGHT)
        if mirrored is None or mirrored == (x, floor_y - PLATE_HEIGHT):
            return None
        return mirrored[0], mirrored[1] + PLATE_HEIGHT

    def _mirror_plate(self, index):
        """The index of the plate that is index's mirror image, or None."""
        plate = self.level["plates"][index]
        mirrored = self._mirror_plate_spot(plate["x"], plate["y"], plate["width"])
        if mirrored is None:
            return None
        for other, candidate in enumerate(self.level["plates"]):
            if (other != index and candidate["width"] == plate["width"]
                    and abs(candidate["x"] - mirrored[0]) < 0.5 and abs(candidate["y"] - mirrored[1]) < 0.5):
                return other
        return None

    def _place_flag(self, mouse_x, mouse_y):
        level = self._copy_level()
        _, _, width, height = flag_rect({"x": 0, "y": 0}, self.game.settings)
        # The mouse is where the bottom middle of the pole goes.
        level["flag"] = {"x": self._snap(mouse_x - width / 2), "y": self._snap(mouse_y) - height}
        self._apply(level, "Moved the flag")

    def _place_me(self, mouse_x, mouse_y):
        """Put the host's character at the mouse: standing on the platform
        under it if there is one, otherwise with its feet at the mouse."""
        width, height = hitbox_size(self.game.settings)
        index = self._platform_under(mouse_x, mouse_y)
        feet_y = self.level["platforms"][index]["y"] if index is not None else mouse_y
        # Players are in screen positions; a runner level's course is scrolled by scroll_x.
        screen_x = mouse_x - self.game.session.scroll_x
        self.game.session.place_my_player(screen_x - width / 2, feet_y - height)

    def _delete_at(self, x, y):
        level = self._copy_level()
        enemy = self._enemy_at(x, y)
        if enemy is not None:
            doomed = {enemy}
            if self.mirror:
                doomed.add(self._mirror_enemy(enemy))
            level["enemies"] = [e for i, e in enumerate(level["enemies"]) if i not in doomed]
            self._apply(level, "Deleted an enemy")
        elif self._item_at(x, y) is not None:
            item = self._item_at(x, y)
            doomed = {item}
            if self.mirror:
                doomed.add(self._mirror_item(item))
            level["items"] = [it for i, it in enumerate(level["items"]) if i not in doomed]
            self._apply(level, "Deleted an item")
        elif self._plate_at(x, y) is not None:
            doomed = {self._plate_at(x, y)}
            if self.mirror:
                doomed.add(self._mirror_plate(self._plate_at(x, y)))
            level["plates"] = [plate for i, plate in enumerate(level["plates"]) if i not in doomed]
            self.selected_plate = None
            self._apply(level, "Deleted a pressure plate")
        elif self._wall_at(x, y) is not None:
            doomed = {self._wall_at(x, y)}
            if self.mirror:
                doomed.add(self._mirror_index("walls", self._wall_at(x, y)))
            doomed.discard(None)
            level["walls"] = [w for i, w in enumerate(level["walls"]) if i not in doomed]
            # Plates forget the deleted walls, and links to later walls move
            # down one per deleted wall before them.
            for plate in level["plates"]:
                plate["walls"] = [i - sum(1 for d in doomed if d < i) for i in plate["walls"] if i not in doomed]
            self._apply(level, "Deleted a wall")
        elif self._flag_at(x, y):
            level["flag"] = None
            self._apply(level, "Deleted the flag")
        elif self._pit_at(x, y) is not None:
            del level["pits"][self._pit_at(x, y)]
            self._apply(level, "Filled in a pit")
        elif self._decoration_picked(x, y) is not None:
            decoration = self._decoration_picked(x, y)
            doomed = {decoration}
            if self.mirror:
                doomed.add(self._mirror_decoration(decoration))
            level["decorations"] = [d for i, d in enumerate(level["decorations"]) if i not in doomed]
            self._apply(level, "Deleted a decoration")
        else:
            platform = self._platform_at(x, y)
            if platform is None:
                return
            doomed = {platform}
            if self.mirror:
                doomed.add(self._mirror_platform(platform))
            doomed.discard(None)
            # A platform's enemies go with it, and enemies on later platforms
            # now point at a lower index (one lower per deleted platform before theirs).
            level["platforms"] = [p for i, p in enumerate(level["platforms"]) if i not in doomed]
            level["enemies"] = [dict(e, platform=e["platform"] - sum(1 for d in doomed if d < e["platform"]))
                                for e in level["enemies"] if e["platform"] not in doomed]
            self._apply(level, "Deleted a platform")

    def _start_move(self, x, y):
        """Grab whatever is under the mouse (an enemy first, then an item, the flag, a decoration, a platform)."""
        enemy = self._enemy_at(x, y)
        if enemy is not None:
            self.moving = ("enemy", enemy, 0, 0, self._mirror_enemy(enemy) if self.mirror else None)
            return
        item = self._item_at(x, y)
        if item is not None:
            self.moving = ("item", item, 0, 0, self._mirror_item(item) if self.mirror else None)
            return
        level = self.level
        if self._flag_at(x, y):
            self.moving = ("flag", None, x - level["flag"]["x"], y - level["flag"]["y"], None)
            return
        decoration = self._decoration_picked(x, y)
        if decoration is not None:
            data = level["decorations"][decoration]
            mirror = self._mirror_decoration(decoration) if self.mirror else None
            self.moving = ("decoration", decoration, x - data["x"], y - data["y"], mirror)
            return
        wall = self._wall_at(x, y)
        if wall is not None:
            data = level["walls"][wall]
            mirror = self._mirror_index("walls", wall) if self.mirror else None
            self.moving = ("wall", wall, x - data["x"], y - data["y"], mirror)
            return
        platform = self._platform_at(x, y)
        if platform is not None:
            data = level["platforms"][platform]
            mirror = self._mirror_platform(platform) if self.mirror else None
            self.moving = ("platform", platform, x - data["x"], y - data["y"], mirror)

    def _finish_move(self, mouse_x, mouse_y):
        what, index, _, _, mirror = self.moving
        x, y, width, _ = self._moved_rect(mouse_x, mouse_y)
        self.moving = None
        level = self._copy_level()
        if what == "platform":
            self._move_platform(level, index, x, y)
            height = level["platforms"][index]["height"]
            mirrored = self._mirror_box(x, y, width, height)
            if mirror is not None and mirrored is not None:
                self._move_platform(level, mirror, *mirrored)
        elif what in ("decoration", "wall"):
            boxes = level[what + "s"]
            boxes[index].update(x=x, y=y)
            mirrored = self._mirror_box(x, y, width, boxes[index]["height"])
            if mirror is not None and mirrored is not None:
                boxes[mirror].update(x=mirrored[0], y=mirrored[1])
        elif what == "flag":
            level["flag"] = {"x": x, "y": y}
        elif what == "item":
            level["items"][index].update(x=x, y=y)
            height = item_size(self.game.settings, level["items"][index]["kind"])[1]
            mirrored = self._mirror_box(x, y, width, height)
            if mirror is not None and mirrored is not None:
                level["items"][mirror].update(x=mirrored[0], y=mirrored[1])
        else:
            platform = self._platform_under(mouse_x, mouse_y, still_only=True)
            if platform is None:
                self.game.show_notice("Enemies have to go on a platform that doesn't move")
                return
            level["enemies"][index].update(platform=platform, x=self._snap(mouse_x))
            mirrored = self._mirror_enemy_spot(self._snap(mouse_x), self.level["platforms"][platform]["y"])
            if mirror is not None and mirrored is not None:
                level["enemies"][mirror].update(platform=mirrored[1], x=mirrored[0])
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
        """Use the changed level: save it, send it to everyone, say what happened."""
        level = clean_level(level)
        save_level(level, self.game.session.level_file)
        self.file_time = self._file_time()  # our own save isn't an outside change
        self.game.session.set_level(level)
        self.game.show_notice(message)

    # ------------------------------------------------------------------
    # Mirror mode
    # ------------------------------------------------------------------

    def _mirror_line(self):
        """Climb levels: the x of the middle line things are mirrored across
        (snapped, so mirrored things stay on the grid)."""
        return self._snap(self.game.settings["world"]["width"] / 2)

    def _mirror_box(self, x, y, width, height):
        """Where the other team's copy of a width x height box at (x, y) goes,
        as its new (x, y), or None if it has no copy.

        Climb levels: flipped across the middle line. Runner levels: the same
        spot in the other lane (moved down or up by the distance between the
        two lanes' floors), but only before the lanes merge.
        """
        level = self.level
        if level["mode"] != RUNNER:
            return 2 * self._mirror_line() - x - width, y
        if x + width > split_end_x(level):
            return None  # the lanes have merged: both teams share this part
        world = self.game.settings["world"]
        lane_gap = (world["height"] - world["ground_height"]) - level["split"]["y"]
        if y < level["split"]["y"]:
            return x, y + lane_gap  # top lane -> bottom lane
        return x, y - lane_gap  # bottom lane -> top lane

    def _mirror_enemy_spot(self, x, platform_y):
        """Where the copy of an enemy standing at x on a platform whose top is
        platform_y goes: (x, platform index), or None if there's nowhere."""
        size = self.game.settings["enemy"]["size"]
        mirrored = self._mirror_box(x - size / 2, platform_y - size, size, size)
        if mirrored is None:
            return None
        mirror_x = mirrored[0] + size / 2
        mirror_feet = mirrored[1] + size
        if (mirror_x, mirror_feet) == (x, platform_y):
            return None  # it would land on itself
        platform = self._platform_under(mirror_x, mirror_feet)
        return (mirror_x, platform) if platform is not None else None

    def _mirror_platform(self, index):
        """The index of the platform that is index's mirror image, or None."""
        return self._mirror_index("platforms", index)

    def _mirror_decoration(self, index):
        """The index of the decoration that is index's mirror image, or None."""
        return self._mirror_index("decorations", index)

    def _mirror_index(self, kind, index):
        """The index of the box in level[kind] that is the mirror image of box index, or None."""
        box = self.level[kind][index]
        mirrored = self._mirror_box(box["x"], box["y"], box["width"], box["height"])
        if mirrored is None:
            return None
        wanted = dict(box, x=mirrored[0], y=mirrored[1])
        for other, candidate in enumerate(self.level[kind]):
            if other != index and candidate == wanted:
                return other
        return None

    def _mirror_item(self, index):
        """The index of the item that is index's mirror image, or None."""
        item = self.level["items"][index]
        width, height = item_size(self.game.settings, item["kind"])
        mirrored = self._mirror_box(item["x"], item["y"], width, height)
        if mirrored is None:
            return None
        for other, candidate in enumerate(self.level["items"]):
            if (other != index and candidate["kind"] == item["kind"]
                    and abs(candidate["x"] - mirrored[0]) < 0.5 and abs(candidate["y"] - mirrored[1]) < 0.5):
                return other
        return None

    def _mirror_enemy(self, index):
        """The index of the enemy that is index's mirror image, or None."""
        enemy = self.level["enemies"][index]
        x, y, size, _ = self._enemy_rect(index)
        mirrored = self._mirror_box(x, y, size, size)
        if mirrored is None:
            return None
        for other in range(len(self.level["enemies"])):
            other_x, other_y, _, _ = self._enemy_rect(other)
            if (other != index and self.level["enemies"][other]["kind"] == enemy["kind"]
                    and abs(other_x - mirrored[0]) < 0.5 and abs(other_y - mirrored[1]) < 0.5):
                return other
        return None

    # ------------------------------------------------------------------
    # Watching data/level.json for changes made outside the game
    # ------------------------------------------------------------------

    def _watch_file(self, dt):
        self.file_check_left -= dt
        if self.file_check_left > 0:
            return
        self.file_check_left = FILE_CHECK_SECONDS
        if self.game.session.level_file != self.watched_file:
            # The game moved on to another level (e.g. out of the lobby): watch its file now.
            self.watched_file = self.game.session.level_file
            self.file_time = self._file_time()
            return
        file_time = self._file_time()
        if file_time == self.file_time:
            return
        self.file_time = file_time
        try:
            level = load_level(self.game.session.level_file)
        except (OSError, ValueError, KeyError, TypeError) as error:
            # Probably saved halfway through an edit; keep the old level.
            self.game.show_notice(f"level.json not loaded: {error}")
            return
        self.game.session.set_level(level)
        self.game.show_notice(f"Reloaded data/{self.game.session.level_file}")

    def _file_time(self):
        try:
            return os.path.getmtime(level_path(self.game.session.level_file))
        except OSError:
            return None

    # ------------------------------------------------------------------
    # Finding things in the level
    # ------------------------------------------------------------------

    @property
    def level(self):
        return self.game.session.level

    def _camera_y(self):
        session = self.game.session
        return session.camera_y.get(session.my_team, 0.0)

    def _mouse(self):
        """The mouse position in the level (the screen position plus the camera)."""
        x, y = self.game.mouse_position()
        return x + self.game.session.scroll_x, y + self._camera_y()

    def _copy_level(self):
        # A deep copy, so the level everyone is playing isn't changed until _apply().
        return copy.deepcopy(self.level)

    def _snap(self, value, blocks=0.5):
        """Round to the nearest half block (or that many blocks), so things
        line up easily. While ALT is held, only to the nearest whole pixel
        (exactly at the mouse)."""
        if is_key_down(KeyboardKey.KEY_LEFT_ALT) or is_key_down(KeyboardKey.KEY_RIGHT_ALT):
            return round(value)
        step = self.game.settings["world"]["block_size"] * blocks
        snapped = round(value / step) * step
        # 200 instead of 200.0, so level.json stays tidy.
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
        """Where the thing being moved would end up: (x, y, width, height)."""
        what, index, offset_x, offset_y, _ = self.moving
        if what in ("platform", "decoration", "wall"):
            platform = self.level[what + "s"][index]
            return (self._snap(mouse_x - offset_x), self._snap(mouse_y - offset_y),
                    platform["width"], platform["height"])
        if what == "flag":
            _, _, width, height = flag_rect(self.level["flag"], self.game.settings)
            return self._snap(mouse_x - offset_x), self._snap(mouse_y - offset_y), width, height
        if what == "item":
            kind = self.level["items"][index]["kind"]
            return (*self._item_spot(mouse_x, mouse_y, kind), *item_size(self.game.settings, kind))
        size = self.game.settings["enemy"]["size"]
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
        walls = self.level["walls"]
        for index in reversed(range(len(walls))):
            w = walls[index]
            if _inside(x, y, w["x"], w["y"], w["width"], w["height"]):
                return index
        return None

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
        flag = self.level["flag"]
        return flag is not None and _inside(x, y, *flag_rect(flag, self.game.settings))

    def _pit_at(self, x, y):
        """Runner levels: the index of the pit under the mouse (clicking in the
        gap, at or below the ground's top), or None."""
        if self.level["mode"] != RUNNER:
            return None
        world = self.game.settings["world"]
        if y < world["height"] - world["ground_height"]:
            return None
        for index, pit in enumerate(self.level["pits"]):
            if pit["x"] <= x <= pit["x"] + pit["width"]:
                return index
        return None

    def _decoration_picked(self, x, y):
        """The decoration a click at (x, y) means, or None. If a platform is
        also there, the platform wins unless the decoration tool is selected."""
        decorations = self.level["decorations"]
        for index in reversed(range(len(decorations))):
            d = decorations[index]
            if _inside(x, y, d["x"], d["y"], d["width"], d["height"]):
                if self.tool == "decoration" or self._platform_at(x, y) is None:
                    return index
                return None
        return None

    def _platform_at(self, x, y):
        """The index of the platform under the mouse (the newest, if they overlap), or None."""
        platforms = self.level["platforms"]
        for index in reversed(range(len(platforms))):
            p = platforms[index]
            if _inside(x, y, p["x"], p["y"], p["width"], p["height"]):
                return index
        return None

    def _platform_under(self, x, y, still_only=False):
        """The platform something clicked at (x, y) would stand on: the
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
        lines = ["EDIT MODE  (E to leave)", f"TAB: tools page {self.page + 1} / {len(PAGES)}"]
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
        if self.level["mode"] == RUNNER:
            lines += ["Arrows / wheel: scroll", "  (SHIFT faster, HOME = start)"]
        lines += ["Left: place / drag a platform", "Ctrl + drag: move", "Right-click: delete",
                  "ALT: no snapping",
                  f"M: mirror mode ({'ON' if self.mirror else 'off'})",
                  f"F: fly mode ({'ON' if self.game.session.is_flying() else 'off'})"]

        font_size = 18
        line_height = 22
        x, y = 20, 130
        width = max(measure_text(line, font_size) for line in lines) + 20
        draw_rectangle(x - 10, y - 10, width, len(lines) * line_height + 14, PANEL_COLOR)
        for number, line in enumerate(lines):
            color = PREVIEW_COLOR if line.startswith(">") or "ON" in line else TEXT_COLOR
            draw_text(line, x, y + number * line_height, font_size, color)


def _inside(px, py, x, y, width, height):
    return x <= px <= x + width and y <= py <= y + height
