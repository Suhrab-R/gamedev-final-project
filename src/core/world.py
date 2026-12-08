"""The game world: the level, the player, the enemies and the items, and the
rules that tie them together. The playing screen (states/playing.py) gives
it the keys held each frame and calls step(); then it draws what's here.

Camera: it only moves up and down (the level is one screen wide) and
follows the player, up when they climb and down when they fall, but with a
"dead zone": while the player's top is between CAMERA_BAND_TOP and
CAMERA_BAND_BOTTOM of the screen it holds still, so small jumps don't move
it. Once they go past one of those lines it moves just enough to keep them
on it.
The one exception is the scroller section: while its course scrolls, the
camera holds still on it (scroller "camera_floor"), and it goes back to
following the player once the course has ended.
Nothing resets the player when they fall: like Only Up, missing a jump can
drop them a long way, all the way back to the start if nothing catches them.

Enemies (entities/enemy.py): landing on one from above stomps it (it's gone
for good) and bounces the player up. Holding jump while landing on it gives
a big bounce, like in Mario, higher than a normal jump (physics
stomp_bounce_held_speed), so stomping can reach ledges a jump can't. Touching
it any other way knocks the player back and up, away from it (settings.json
enemy.knockback_*), so they may fall off the platform.

Walkers come from the level's spawners (drawn as cannons, solid blocks the
player can stand on): while a spawner is on screen it shoots out a walking
goblin every "interval" seconds (the first as soon as it
comes into view; spawners off screen don't spawn). A walker walks one way
at enemy.walker_speed and never turns: it walks off platform edges and
falls, and is deleted once it drops out of the bottom of the view or walks
into a wall (the side of the screen or of a solid block).

The scroller section (core/level.py): partway up, a band where the
obstacles slide in from the right. Its course starts scrolling when the
player first stands on its floor or an obstacle, speeds up steadily from
start_speed to end_speed, and stops once it reaches its end (for good). If
the player falls back down below its floor before that, it starts over from
the beginning, ready for the next try. While the player (or an item) is in
the band, everything they do is measured against the sliding world
(ground_vx, see entities/physics.py): standing still drifts them left with
it, and the section's own "physics" values replace the level's.

Moving parts (core/level.py): moving platforms glide back and forth as a
function of level_time (seconds into the level), and carry whatever stands
on them. Pressure plates are pressed by the player or an item standing on
them, and every retracting wall linked to a pressed plate goes away (sinks
into the floor, or slides sideways for a floor that opens) at
mechanisms.wall_speed, and comes back once none of its plates is pressed,
even if the player is in the way (they get pushed out of it).

Items (entities/item.py, entities/carry.py): the player picks them up and
throws them with L. One that falls out of the bottom of the view (where it
would be hard to find again) goes back to its start spot, so a puzzle that
needs it can still be finished; one resting on a platform below the view
stays where it is.

Reaching the flag wins: finished becomes True and the run's time stops.

Sounds: the world doesn't play sounds itself. When something worth hearing
happens (a jump, a stomp, a wall starting to move...) it adds that sound's
name (core/audio.py SOUNDS) to sound_events, and the playing screen plays
and clears them after every step. Things off screen make no sound.
"""

from core.level import (
    RETRACT_DOWN, all_platforms, flag_now, platforms_at, platforms_in_view, rects_overlap, scroller_platform_range,
    walker_spawn_x, wall_travel,
)
from entities.carry import drop_held, update_carrying
from core.level import WALKER
from entities.enemy import Enemy, EnemyBrain
from entities.item import Item, item_size
from entities.physics import step_item, step_player, step_walker
from entities.player import Player, choose_pose, collision_box, hitbox_size

# The longest step the simulation takes in one frame (seconds). If the game
# hitches, things move a bit less that frame instead of teleporting (or
# falling through the floor).
MAX_STEP_DT = 0.1

# The player stomps an enemy if, before this frame's move, their feet were no
# lower than this many pixels below the enemy's top (a little leeway, so
# landing right on its top edge still counts).
STOMP_LEEWAY = 4

# Fractions of the screen height, from the top (see the top of this file).
# Where the player's top is put when the camera jumps to them (at the start,
# and the editor's "place me").
CAMERA_LEAD = 0.45
# The dead zone: the camera doesn't move while the player's top is between these.
CAMERA_BAND_TOP = 0.35
CAMERA_BAND_BOTTOM = 0.6
# How quickly the camera catches up with where it should be: it covers this
# fraction of the remaining distance per second (more = snappier).
CAMERA_CATCH_UP = 8.0

# A body's bottom within this many pixels of a pressure plate's top presses
# it (if it's over the plate and standing on something).
PLATE_REACH = 2

# A ball only makes a landing sound if it hits the ground at least this fast
# (px/s), so one rolling off a tiny step or set down gently stays quiet.
ITEM_LAND_SOUND_SPEED = 150


class World:
    def __init__(self, settings, level, character, color):
        self.settings = settings
        self.player = Player(character=character, color=color)
        self.level = None  # set below (core/level.py)
        self.enemies = {}  # enemy id -> Enemy (the level's and the walkers)
        # enemy id -> EnemyBrain (AI state machine), for the level's enemies
        # (walkers have none: they just walk).
        self.enemy_brains = {}
        self._next_enemy_id = 1
        # Per spawner: seconds until it makes its next walker (0 = as soon as it's on screen).
        self.spawn_timers = []
        self.items = {}  # item id -> Item
        # The world y at the top of the screen. 0 = looking at the bottom of
        # the level; it goes negative as the camera rises.
        self.camera_y = 0.0
        # The scroller section (see the top of this file): how far its course
        # has scrolled (an obstacle at course x is on screen at x - scroll_x),
        # whether it's moving, and whether it has reached its end for good.
        # The level editor pauses it while it's open (scroll_paused).
        self.scroll_x = 0.0
        self.scrolling = False
        self.scroll_done = False
        self.scroll_paused = False
        # The level's moving parts: seconds into the level, how far up each
        # retracting wall is (0 to 1) and whether each pressure plate is pressed.
        self.level_time = 0.0
        self.wall_raised = []
        self.plates_pressed = []
        # The run: seconds since it started (the stopwatch), and whether the
        # player has reached the flag (the stopwatch stops then).
        self.run_time = 0.0
        self.finished = False
        # Names of the sounds to play for this step (see the top of this file).
        self.sound_events = []
        # The player hitbox size last frame, to notice it changing (see _follow_player_size).
        self._hitbox_size = None
        self.set_level(level)
        self._put_player_at_start()

    # ------------------------------------------------------------------
    # Called by the playing screen and the level editor
    # ------------------------------------------------------------------

    def set_input(self, input_x, input_y, jump_held, run_held, grab_held):
        """The keys the player is holding this frame."""
        player = self.player
        player.input_x = input_x
        player.input_y = input_y
        player.jump_held = jump_held
        player.run_held = run_held
        player.grab_held = grab_held

    def set_level(self, level):
        """Use a new level: remake its enemies and items, moving parts back
        to their starts. The player stays where they are, so the level can be
        changed while playing (the level editor uses this)."""
        self.level = level
        self.level_time = 0.0
        self.wall_raised = [1.0] * len(level["walls"])
        self.wall_speeds = [0.0] * len(level["walls"])  # how fast each wall's top moves (see _move_walls)
        self.plates_pressed = [False] * len(level["plates"])
        self._walls_going_back = set()  # walls going back last frame (to hear them start moving)
        self.spawn_timers = [0.0] * len(level["spawners"])
        self.scroll_x = min(self.scroll_x, self._scroll_end())
        self._create_enemies()
        self._create_items()

    def place_player(self, x, y):
        """Put the player at (x, y), standing still (the level editor's "place me").
        The camera jumps there too."""
        drop_held(self.player, self.items)
        self.player.x, self.player.y = x, y
        _stop(self.player)
        self.camera_y = self._camera_on_player()

    def set_flying(self, flying):
        """Turn the level editor's fly mode on or off."""
        drop_held(self.player, self.items)
        self.player.flying = flying
        _stop(self.player)

    def set_scroll(self, x):
        """Scroll the scroller section's course to x (the level editor uses this)."""
        self.scroll_x = min(max(x, 0.0), self._scroll_end())

    def platforms_now(self):
        """Every platform (core/level.py all_platforms) where it is right now."""
        return all_platforms(self.level, self.settings, self.level_time, self.wall_raised, self.scroll_x,
                             self.wall_speeds)

    def in_scroller(self, top, height):
        """True if a body whose box is height tall with its top at y = top is
        in the scroller section's band (its feet between the top of the band
        and the bottom of the section's floor).

        While the course is scrolling the band has no top: everything above
        the floor counts. Otherwise a high jump that went above the band
        would leave the sliding world mid-air, and the player's speed on the
        screen would suddenly jump to the right by the whole scroll speed
        (and drop back again on the way down)."""
        scroller = self.level["scroller"]
        if scroller is None:
            return False
        feet = top + height
        floor_bottom = scroller["floor_y"] + self.settings["world"]["ground_height"]
        if feet > floor_bottom:
            return False
        if self.scrolling and not self.scroll_done:
            return True
        return feet >= scroller["floor_y"] - scroller["height"]

    # ------------------------------------------------------------------
    # One frame
    # ------------------------------------------------------------------

    def step(self, dt):
        """Move everything on by dt seconds."""
        dt = min(dt, MAX_STEP_DT)
        player = self.player
        self._follow_player_size()

        # The scroller section first: how fast its world slides this frame,
        # and who is in it (they slide with it).
        world_speed = self._scroll(dt)
        box_top, box_height = collision_box(player, self.settings)
        player_in_scroller = self.in_scroller(box_top, box_height)
        _set_ground_speed(player, -world_speed if player_in_scroller and not player.flying else 0.0)
        for item in self.items.values():
            if not item.carried:
                item_height = item_size(self.settings, item.kind)[1]
                _set_ground_speed(item, -world_speed if self.in_scroller(item.y, item_height) else 0.0)

        # Moving platforms, pressure plates and retracting walls, then every
        # platform where it is now. Only the ones in (or near) the view are
        # checked against the player.
        self._update_mechanisms(dt)
        platforms_now = self.platforms_now()
        world = self.settings["world"]
        platforms = platforms_in_view(platforms_now, self.camera_y, world["width"], world["height"])

        # Where the player's feet were before they move, to tell a stomp
        # (coming down onto an enemy from above) from walking into it.
        feet_before = box_top + box_height
        jumps_before = player.jump_count
        step_player(player, dt, self._physics_settings(player_in_scroller), platforms)
        if player.jump_count != jumps_before:
            self.sound_events.append("jump")

        # Picking up, carrying and throwing (entities/carry.py), now that the
        # player has moved, then the items nobody is holding.
        carrying_before = player.carrying
        update_carrying(player, self.items, self.settings, platforms)
        if carrying_before is None and player.carrying is not None:
            self.sound_events.append("pick_up")
        elif carrying_before is not None and player.carrying is None:
            self.sound_events.append("throw")
        self._update_items(dt, platforms_now)
        self._update_camera(dt)

        for brain in self.enemy_brains.values():
            brain.update(dt)
        self._update_walkers(dt, platforms_now)
        self._update_spawners(dt)
        self._stomp_enemies(feet_before)
        self._check_enemy_touches()

        player.throw_pose_left = max(0.0, player.throw_pose_left - dt)
        player.pose = choose_pose(player)

        if not self.finished:
            self.run_time += dt
            if self._player_at_flag():
                self.finished = True
                self.sound_events.append("flag")

    def _physics_settings(self, in_scroller):
        """settings.json with the level's own "physics" values on top, and
        the scroller section's on top of that while the player is in it.
        Rebuilt every frame, so F5 still works."""
        overrides = dict(self.level["physics"])
        if in_scroller:
            overrides.update(self.level["scroller"]["physics"])
        if not overrides:
            return self.settings
        return dict(self.settings, physics=dict(self.settings["physics"], **overrides))

    def _follow_player_size(self):
        """If the player size changed (player.scale + F5), keep the player's
        feet where they were and grow/shrink them around their middle.
        Positions are the hitbox's top-left corner, so without this a taller
        hitbox would push the feet below the platform (and through one-way
        platforms)."""
        width, height = hitbox_size(self.settings)
        if self._hitbox_size is not None and (width, height) != self._hitbox_size:
            old_width, old_height = self._hitbox_size
            self.player.x += (old_width - width) / 2
            self.player.y += old_height - height
        self._hitbox_size = (width, height)

    # ------------------------------------------------------------------
    # The camera
    # ------------------------------------------------------------------

    def _camera_on_player(self):
        """The camera_y that puts the player CAMERA_LEAD of the screen from
        the top (never below the bottom of the level, y 0)."""
        return min(0.0, self.player.y - self.settings["world"]["height"] * CAMERA_LEAD)

    def _camera_locked(self):
        """True while the camera holds still on the scroller section: from
        when its course starts scrolling until it reaches its end (then the
        camera follows the player again) or the player falls back below it
        (that resets the course, see _scroll). Not in the editor's fly mode."""
        return self.scrolling and not self.scroll_done and not self.player.flying

    def _update_camera(self, dt):
        """Ease the camera toward where it should be (see the top of this
        file). camera_y is the world y at the top of the screen, so
        smaller = higher up."""
        screen_height = self.settings["world"]["height"]
        player = self.player
        if self._camera_locked():
            # Held still on the scroller section, its floor camera_floor of the way down.
            scroller = self.level["scroller"]
            target = scroller["floor_y"] - screen_height * scroller["camera_floor"]
        else:
            target = self.camera_y  # inside the dead zone: stay put
            on_screen = (player.y - self.camera_y) / screen_height  # where their top is (0 = top)
            if on_screen < CAMERA_BAND_TOP:
                target = player.y - screen_height * CAMERA_BAND_TOP  # above it: go up
            elif on_screen > CAMERA_BAND_BOTTOM:
                target = player.y - screen_height * CAMERA_BAND_BOTTOM  # below it: go down
        target = min(0.0, target)  # never below the bottom of the level
        self.camera_y += (target - self.camera_y) * min(1.0, CAMERA_CATCH_UP * dt)

    def _on_screen(self, y, height=0.0):
        """True if something from world y down to y + height is (partly) in view."""
        return y + height >= self.camera_y and y <= self.camera_y + self.settings["world"]["height"]

    def _scroll_end(self):
        """How far the scroller section's course scrolls in total (0 without one)."""
        scroller = self.level["scroller"]
        return scroller["length"] if scroller is not None else 0.0

    def _scroll(self, dt):
        """Start, run, stop or reset the scroller section (see the top of
        this file). Returns how fast its world slides this frame (px/s, 0
        while it's still)."""
        scroller = self.level["scroller"]
        if scroller is None or self.scroll_done:
            return 0.0
        player = self.player
        floor_bottom = scroller["floor_y"] + self.settings["world"]["ground_height"]
        if player.y > floor_bottom:
            # Fell back down below the section (or never got in): the course
            # waits at its beginning for the next try.
            self.scrolling = False
            self.scroll_x = 0.0
            return 0.0
        if not self.scrolling:
            # It starts once the player stands on its floor or an obstacle.
            first, end = scroller_platform_range(self.level)
            if player.standing_on is None or not first <= player.standing_on < end:
                return 0.0
            self.scrolling = True
        if self.scroll_paused:
            return 0.0  # the level editor is open
        end = self._scroll_end()
        progress = self.scroll_x / end if end > 0 else 1.0
        speed = scroller["scroll"]["start_speed"] + (scroller["scroll"]["end_speed"]
                                                     - scroller["scroll"]["start_speed"]) * progress
        before = self.scroll_x
        self.scroll_x = min(self.scroll_x + speed * dt, end)
        if self.scroll_x >= end:
            self.scroll_done = True  # the end of the course: it stays here
        return (self.scroll_x - before) / dt if dt > 0 else 0.0

    # ------------------------------------------------------------------
    # Moving platforms, pressure plates and retracting walls
    # ------------------------------------------------------------------

    def _update_mechanisms(self, dt):
        """Move the moving platforms on by dt (carrying whatever stands on
        them), then see which pressure plates are pressed and move the walls."""
        before = platforms_at(self.level, self.settings, self.level_time)
        if self.scroll_paused:
            # The level editor is open: moving platforms wait at their
            # starts, where the editor shows them.
            self.level_time = 0.0
        else:
            self.level_time += dt
        after = platforms_at(self.level, self.settings, self.level_time)
        self._carry_riders(before, after)
        self._press_plates()
        self._move_walls(dt)

    def _carry_riders(self, before, after):
        """Move the player and every item standing on a moving platform by as
        much as the platform moved this frame, so they ride along with it.
        (Only their position: jumping off doesn't keep the platform's speed.)"""
        for rider in self._riders():
            index = rider.standing_on
            if not rider.on_ground or index is None or index >= len(before) or "move" not in before[index]:
                continue
            rider.x += after[index]["x"] - before[index]["x"]
            rider.y += after[index]["y"] - before[index]["y"]

    def _riders(self):
        """Everything that rides along on a moving platform or wall it's
        standing on: the player (unless flying), loose items and walkers."""
        riders = [] if self.player.flying else [self.player]
        riders += [item for item in self.items.values() if not item.carried]
        riders += [enemy for enemy in self.enemies.values() if enemy.kind == WALKER]
        return riders

    def _bodies(self):
        """(x, top, width, height, on_ground) of the player and every item,
        for pressing plates and blocking walls."""
        bodies = []
        player = self.player
        if not player.flying:
            width, _ = hitbox_size(self.settings)
            top, height = collision_box(player, self.settings)
            bodies.append((player.x, top, width, height, player.on_ground))
        for item in self.items.values():
            if not item.carried:
                item_width, item_height = item_size(self.settings, item.kind)
                bodies.append((item.x, item.y, item_width, item_height, item.on_ground))
        return bodies

    def _press_plates(self):
        """A plate is pressed while the player or an item stands on it: on
        the ground, bottom at the plate's top, overlapping it sideways."""
        bodies = self._bodies()
        before = self.plates_pressed
        self.plates_pressed = []
        for index, plate in enumerate(self.level["plates"]):
            pressed = any(on_ground and abs(top + height - plate["y"]) <= PLATE_REACH
                          and x < plate["x"] + plate["width"] and x + width > plate["x"]
                          for x, top, width, height, on_ground in bodies)
            self.plates_pressed.append(pressed)
            # A click when it goes down or comes back up.
            if index < len(before) and pressed != before[index] and self._on_screen(plate["y"]):
                self.sound_events.append("plate_down" if pressed else "plate_up")

    def _move_walls(self, dt):
        """Every wall linked to a pressed plate goes back (down, or sideways
        for a sliding floor, see core/level.py wall_now), as far as it goes;
        the rest come back out, whatever is in the way.

        Whatever stands on top of an upright wall moves up or down with its
        top, so the player can ride it. Something it rises into from below
        lands on top of it (its top's speed goes to the collision code as
        wall_speeds), and something beside it gets pushed out to the side."""
        lowered = set()
        for plate, pressed in zip(self.level["plates"], self.plates_pressed):
            if pressed:
                lowered.update(plate["walls"])
        first_wall = scroller_platform_range(self.level)[1]  # walls come after these in all_platforms
        riders = self._riders()
        self.wall_speeds = []
        for index, wall in enumerate(self.level["walls"]):
            travel = wall_travel(wall)
            # The fraction of the way it moves this frame, at wall_speed px/s.
            step = self.settings["mechanisms"]["wall_speed"] * dt / travel if travel > 0 else 1.0
            before = self.wall_raised[index]
            # A sound when it starts going back, or starts coming out again
            # (not when it's already all the way there).
            if self._on_screen(wall["y"], wall["height"]):
                if index in lowered and index not in self._walls_going_back and before > 0:
                    self.sound_events.append("wall_open")
                elif index not in lowered and index in self._walls_going_back and before < 1:
                    self.sound_events.append("wall_close")
            if index in lowered:
                self.wall_raised[index] = max(0.0, before - step)
            else:
                self.wall_raised[index] = min(1.0, before + step)
            top_speed = 0.0
            if wall.get("retract", RETRACT_DOWN) == RETRACT_DOWN and dt > 0:
                # How far its top moved down this frame (negative = up).
                top_moved = (before - self.wall_raised[index]) * travel
                top_speed = top_moved / dt
                for rider in riders:
                    if rider.on_ground and rider.standing_on == first_wall + index:
                        rider.y += top_moved
            self.wall_speeds.append(top_speed)
        self._walls_going_back = lowered

    # ------------------------------------------------------------------
    # Items
    # ------------------------------------------------------------------

    def _create_items(self):
        """Make the level's items, each at its starting spot."""
        drop_held(self.player, self.items)  # what they held is being remade
        self.items.clear()
        for item_id, data in enumerate(self.level["items"], start=1):
            self.items[item_id] = Item(id=item_id, kind=data["kind"], x=data["x"], y=data["y"],
                                       start_x=data["x"], start_y=data["y"])

    def _update_items(self, dt, platforms_now):
        """Move every item nobody is carrying (falling, landing, riding)."""
        world = self.settings["world"]
        for item in self.items.values():
            if item.carried:
                continue  # on the player's head (entities/carry.py puts it there)
            size = item_size(self.settings, item.kind)
            # The platforms around the item itself (it can be far from the camera).
            view_top = item.y - world["height"] / 2
            platforms = platforms_in_view(platforms_now, view_top, world["width"], world["height"])
            physics = self._physics_settings(self.in_scroller(item.y, size[1]))
            was_on_ground, fall_speed = item.on_ground, item.vy
            step_item(item, dt, physics, size, platforms)
            if (item.on_ground and not was_on_ground and fall_speed >= ITEM_LAND_SOUND_SPEED
                    and self._on_screen(item.y, size[1])):
                self.sound_events.append("ball_land")
            if not item.on_ground and item.y > self.camera_y + world["height"]:
                # Falling out of the bottom of the view: back to its start spot.
                _put_item_back(item)

    # ------------------------------------------------------------------
    # Enemies
    # ------------------------------------------------------------------

    def _create_enemies(self):
        """Make the level's enemies (each brain puts its enemy at its start).
        Walkers from before are cleared away too."""
        self.enemies.clear()
        self.enemy_brains.clear()
        size = self.settings["enemy"]["size"]
        for data in self.level["enemies"]:
            platform = self.level["platforms"][data["platform"]]
            enemy = Enemy(id=self._new_enemy_id(), platform=data["platform"], kind=data["kind"], size=size)
            self.enemies[enemy.id] = enemy
            self.enemy_brains[enemy.id] = EnemyBrain(enemy, platform, data["x"], self.player, self.settings)

    def _new_enemy_id(self):
        enemy_id = self._next_enemy_id
        self._next_enemy_id += 1
        return enemy_id

    def _update_spawners(self, dt):
        """Every spawner on screen counts down, and makes a walker when it
        reaches 0 (then starts again from its interval). One off screen waits
        at 0, so it spawns as soon as it comes into view."""
        screen_height = self.settings["world"]["height"]
        size = self.settings["enemy"]["size"]
        for index, spawner in enumerate(self.level["spawners"]):
            if not self.camera_y <= spawner["y"] <= self.camera_y + screen_height:
                self.spawn_timers[index] = 0.0
                continue
            self.spawn_timers[index] -= dt
            if self.spawn_timers[index] > 0:
                continue
            self.spawn_timers[index] = spawner["interval"]
            walker = Enemy(id=self._new_enemy_id(), platform=None, kind=WALKER, size=size,
                           x=walker_spawn_x(spawner, size) - size / 2, y=spawner["y"] - size,
                           direction=spawner["direction"])
            self.enemies[walker.id] = walker
            self.sound_events.append("spawn")  # (spawners only work on screen, see above)

    def _update_walkers(self, dt, platforms_now):
        """Move every walker on (see the top of this file), deleting the ones
        that walked into a wall or dropped out of the bottom of the view."""
        world = self.settings["world"]
        speed = self.settings["enemy"]["walker_speed"]
        for enemy in list(self.enemies.values()):  # a copy, since walkers get deleted
            if enemy.kind != WALKER:
                continue
            enemy.vx = enemy.direction * speed
            # The platforms around the walker itself.
            platforms = platforms_in_view(platforms_now, enemy.y - world["height"] / 2, world["width"],
                                          world["height"])
            hit_wall = step_walker(enemy, dt, self.settings, platforms)
            if hit_wall or enemy.y > self.camera_y + world["height"]:
                del self.enemies[enemy.id]

    def _stomp_enemies(self, feet_before):
        """If the player came down onto an enemy from above this frame, they
        stomp it: the enemy is removed and the player bounces up off it.
        feet_before: where the player's feet were before this frame's move."""
        player = self.player
        if player.flying:
            return
        width, _ = hitbox_size(self.settings)
        box_top, box_height = collision_box(player, self.settings)
        for enemy in self.enemies.values():
            overlaps = rects_overlap(player.x, box_top, width, box_height, enemy.x, enemy.y, enemy.size, enemy.size)
            # Their feet were above the enemy's top before the move, and now
            # they overlap it: they came down onto it.
            if overlaps and feet_before <= enemy.y + STOMP_LEEWAY:
                self.enemy_brains.pop(enemy.id, None)
                del self.enemies[enemy.id]
                self._bounce_off(enemy)
                self.sound_events += ["stomp", "stomp_bounce"]
                return  # one stomp per frame (the bounce moved them off it)

    def _bounce_off(self, enemy):
        """Bounce the player up off the enemy they just stomped, like Mario.
        Holding jump makes it a big bounce, higher than a normal jump: it
        starts faster (stomp_bounce_held_speed) and rises with the same weak
        "held jump" gravity as a real jump for as long as jump stays held
        (entities/physics.py). Without jump it's a small hop."""
        player = self.player
        physics = self._physics_settings(False)["physics"]
        box_top, box_height = collision_box(player, self.settings)
        player.y -= box_top + box_height - enemy.y  # on its top, not inside it
        if player.jump_held:
            player.vy = -physics["stomp_bounce_held_speed"]
        else:
            player.vy = -physics["stomp_bounce_speed"]
        player.jump_rising = player.jump_held
        player.on_ground = False
        player.standing_on = None

    def _check_enemy_touches(self):
        """An enemy touching the player (other than a stomp, above) knocks them back."""
        player = self.player
        if player.flying:
            return
        width, _ = hitbox_size(self.settings)
        top, height = collision_box(player, self.settings)  # taller while carrying (entities/player.py)
        for enemy in self.enemies.values():
            if rects_overlap(player.x, top, width, height, enemy.x, enemy.y, enemy.size, enemy.size):
                self._knock_back(enemy)
                self.sound_events.append("hit")
                return

    def _knock_back(self, enemy):
        """Throw the player back and up, away from the enemy that hit them,
        maybe off the platform. What they carry falls from their head."""
        player = self.player
        tuning = self.settings["enemy"]
        width, _ = hitbox_size(self.settings)
        player_center = player.x + width / 2
        enemy_center = enemy.x + enemy.size / 2
        if player_center != enemy_center:
            direction = 1 if player_center > enemy_center else -1
        else:
            direction = -player.facing  # straight on top of each other: backwards
        drop_held(player, self.items)
        player.vx = player.ground_vx + direction * tuning["knockback_speed_x"]
        player.vy = -tuning["knockback_speed_y"]
        # Let the knockback carry them even though it's faster than they could run in the air.
        player.air_speed_cap = max(player.air_speed_cap, tuning["knockback_speed_x"])
        player.on_ground = False
        player.standing_on = None
        player.jump_rising = False

    # ------------------------------------------------------------------
    # Start and finish
    # ------------------------------------------------------------------

    def _put_player_at_start(self):
        """The player standing on the ground at the start spot, camera at the bottom."""
        _, height = hitbox_size(self.settings)
        world = self.settings["world"]
        self.player.x = self.settings["spawn"]["x"]
        self.player.y = world["height"] - world["ground_height"] - height
        _stop(self.player)
        self.camera_y = 0.0

    def _player_at_flag(self):
        """True if the player is touching the flag (False if there's no flag)."""
        # Where it is now: in the scroller section it slides in with the course.
        flag_area = flag_now(self.level, self.settings, self.scroll_x)
        if flag_area is None or self.player.flying:
            return False
        width, height = hitbox_size(self.settings)
        return rects_overlap(self.player.x, self.player.y, width, height, *flag_area)


def _set_ground_speed(body, world_vx):
    """Tell the physics how fast the world under the player or an item moves
    (ground_vx): -the scroll speed in the scroller section, 0 everywhere else.
    Their speed changes by as much as the world's does, so their speed
    compared to the world stays the same (e.g. when it speeds up, or they
    step into or out of the section)."""
    body.vx += world_vx - body.ground_vx
    body.ground_vx = world_vx


def _stop(player):
    """Clear the player's movement, e.g. after moving them somewhere new."""
    player.vx = player.vy = 0.0
    player.on_ground = False
    player.standing_on = None
    player.jump_rising = False
    player.jump_buffer_left = 0.0
    player.ground_vx = 0.0


def _put_item_back(item):
    """Put an item back at its start spot from the level file, still (it
    falls onto whatever is under it from there, like at the start)."""
    item.x, item.y = item.start_x, item.start_y
    item.vx = item.vy = item.ground_vx = 0.0
    item.on_ground = False
    item.standing_on = None
