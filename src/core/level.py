"""The level: the layout file data/level1.json.

There is one big level: a vertical climb, one screen wide, that the camera
follows up and down. It has:

    platforms  [{"x", "y", "width", "height", "solid"}]   pixels, x/y = top-left corner
               solid false = one-way (jump up through it, land on top),
               solid true  = solid from every side (you can only get on top from above)
               A platform can also have "move": {"to_x", "to_y"} (and optionally
               "speed", pixels per second; settings.json mechanisms.moving_platform_speed
               if left out): it glides back and forth between x, y and
               to_x, to_y forever, slowing down to turn round at each end.
               The player and items standing on it ride along.
    enemies    [{"platform", "x", "kind"}]   platform = index into platforms,
               x = the center of where it starts, kind = "regular" (only walks back and forth)
               or "chaser" (also chases the player when they land on its platform)
    spawners   [{"x", "y", "direction", "interval"}]   enemy spawners: a
               cannon (a solid block, see spawner_cannon) standing at y,
               centered on x. While it's on screen, a walking goblin comes
               out of its barrel every interval seconds (the first as soon as
               it comes into view) and walks in direction (1 = right,
               -1 = left). Walkers never turn: they walk off platform edges
               and fall, and are gone once they drop out of the bottom of the
               view or walk into a wall (core/world.py).
    flag       {"x", "y"} or null   top-left corner; touching it wins the game.
               If it stands in the scroller section, x is along the
               section's course and it slides in with it (see flag_now).
    decorations [{"x", "y", "width", "height"}]   see-through rectangles that
               don't collide with anything, for drawing arrows and other
               hints out of blocks
    items      [{"x", "y", "kind"}]   things the player can pick up and throw
               (entities/carry.py), x/y = top-left corner of where it starts.
               kind is one of ITEM_KINDS: "ball" (green, no effect, for
               puzzles), "bomb" (grey) or "stun" (an orange pill). Bombs and
               stun pills have no effect yet either.
    walls      [{"x", "y", "width", "height", "retract"}]   retracting walls:
               solid blocks (the box is the wall all the way out) that go
               away while a pressure plate linked to them is pressed, and
               come back when it's let go, whatever is in the way (it gets
               pushed aside, or lifted if it's on top). retract says which
               way (see wall_now): "down" (the default) sinks it into
               whatever is under it; "left" or "right" slides it towards
               that end, for a floor that opens. An optional "distance"
               (pixels) makes it only go back that far (see wall_travel).
    plates     [{"x", "y", "width", "walls"}]   pressure plates: y = the top of
               the platform (or ground) they lie on. Standing on one (the
               player or an item) presses it; walls = the indexes of the walls it lowers.
    physics    (optional) {"walk_speed": ..., ...}   movement values for this
               level, replacing the same ones in settings.json "physics".
    scroller   (optional) the scroller section, or null (see below)

The scroller section is a band partway up the climb where the camera still
only moves up and down, but the obstacles slide in from the right and move
left, speeding up along a long "course", like a side-scrolling runner. Its
floor runs across the screen except for an entry gap at the left edge: the
player jumps up through the gap to get in, and an obstacle pushing them left
pushes them back down through it. It has:

    floor_y    world y of the top of its floor (the floor is as thick as the
               ground strip, world.ground_height)
    height     how far above the floor the section reaches: while the
               player's feet are between there and the bottom of the floor,
               the section's physics values apply (while the course is
               scrolling, everything above the floor counts, see core/world.py)
    gap        how wide the entry gap at the left edge is, in pixels
    length     how long the course is (how far it scrolls), in pixels
    camera_floor  while the course scrolls, the camera stops following the
               player and stays put with the floor's top this far down the
               screen (a fraction of the screen height, e.g. 0.6)
    scroll     {"start_speed", "end_speed"}   pixels per second; the obstacles
               speed up steadily from one to the other over the course
    physics    (optional) movement values used only inside the section
               (e.g. faster walking, so the player can keep up)
    platforms  [{"x", "y", "width", "height", "solid"}]   its obstacles: x is
               along the course (an obstacle at course x is on screen at
               x - how far the course has scrolled), y is a normal world y
    pits       [{"x", "width"}]   stretches of the course with no floor:
               falling in drops the player back down into the climb
    decorations  like the level's, but along the course (they slide too)

The section starts scrolling when the player first stands on its floor or
one of its obstacles, and starts over (back to the beginning of the course)
whenever they fall back down below its floor. Once the course has scrolled
to its end it stays there (core/world.py).
"""

import json
import math

from core.settings import DATA_DIR

REGULAR = "regular"
CHASER = "chaser"
ENEMY_KINDS = (REGULAR, CHASER)  # the kinds a level places on a platform
WALKER = "walker"  # comes from a spawner, walks one way only (not placed on platforms)

# Every kind of item. The level editor's item tool cycles through them in this order.
BALL = "ball"  # a plain green ball, no effect: for puzzles
BOMB = "bomb"  # grey, a bit bigger than the ball (no effect yet)
STUN = "stun"  # an orange pill, as tall as the ball but wider (no effect yet)
ITEM_KINDS = (BALL, BOMB, STUN)

# The flag's size in blocks (world.block_size): a pole one block wide, three tall.
FLAG_WIDTH_BLOCKS = 1
FLAG_HEIGHT_BLOCKS = 3

# Which way a retracting wall goes away while its plate is pressed: down
# into what it stands on (an upright wall, the default), or sideways towards
# its left or right end (a floor or bridge that slides open).
RETRACT_DOWN = "down"
RETRACT_LEFT = "left"
RETRACT_RIGHT = "right"
WALL_RETRACTS = (RETRACT_DOWN, RETRACT_LEFT, RETRACT_RIGHT)

# A spawner's interval (seconds) if its file entry leaves it out.
DEFAULT_SPAWN_INTERVAL = 4.0
# Every spawner is drawn as a cannon (a solid block) that its walkers come
# out of: this wide and tall, with its barrel sticking out this far in front.
CANNON_WIDTH = 48
CANNON_HEIGHT = 40
CANNON_BARREL = 10

# What a scroller section uses for anything its file leaves out.
SCROLLER_DEFAULTS = {
    "height": 400,
    "gap": 160,
    "length": 12000,
    # While the course scrolls the camera stays still, with the floor's top
    # this far down the screen (a fraction of its height). Following the
    # player normally puts it about 0.43 down, so 0.6 is a bit higher up,
    # showing more of the section above the floor.
    "camera_floor": 0.6,
    "scroll": {"start_speed": 200, "end_speed": 340},
}

# How far the scroller's floor reaches past the ends of the course, so there
# is always floor on screen before the course starts and after it ends.
FLOOR_OVERHANG = 20000


def level_path(file_name):
    return DATA_DIR / file_name


def load_level(file_name):
    """Read a level file from data/, filling in anything left out (see clean_level).

    Raises OSError or ValueError (json.JSONDecodeError is one) if the file
    can't be read or isn't valid JSON.
    """
    with open(level_path(file_name), encoding="utf-8") as file:
        return clean_level(json.load(file))


def _clean_platform(data):
    platform = {
        "x": data["x"], "y": data["y"], "width": data["width"], "height": data["height"],
        "solid": bool(data.get("solid", False)),
    }
    move = data.get("move")
    if isinstance(move, dict) and "to_x" in move and "to_y" in move:
        platform["move"] = {"to_x": move["to_x"], "to_y": move["to_y"]}
        if move.get("speed", 0) > 0:
            platform["move"]["speed"] = move["speed"]
    return platform


def _clean_boxes(boxes):
    return [{"x": box["x"], "y": box["y"], "width": box["width"], "height": box["height"]} for box in boxes]


def clean_level(level):
    """Return a copy of level with defaults filled in and broken entries dropped.

    This lets the level file be edited by hand: a platform without "solid" is
    one-way, an enemy without "x" starts in the middle of its platform, and an
    enemy whose platform doesn't exist is left out instead of crashing.
    """
    platforms = [_clean_platform(data) for data in level.get("platforms", [])]

    enemies = []
    for data in level.get("enemies", []):
        index = data.get("platform")
        if not isinstance(index, int) or not 0 <= index < len(platforms):
            continue
        platform = platforms[index]
        if "move" in platform:
            continue  # enemies only walk on platforms that stay put
        kind = data.get("kind", CHASER)
        enemies.append({
            "platform": index,
            "x": data.get("x", platform["x"] + platform["width"] / 2),
            "kind": kind if kind in ENEMY_KINDS else CHASER,
        })

    flag = level.get("flag")
    if flag is not None:
        flag = {"x": flag["x"], "y": flag["y"]}
    # An item without a kind (or with an unknown one) becomes the first kind.
    items = [{"x": i["x"], "y": i["y"], "kind": i.get("kind") if i.get("kind") in ITEM_KINDS else ITEM_KINDS[0]}
             for i in level.get("items", [])]

    spawners = [{"x": data["x"], "y": data["y"], "direction": 1 if data.get("direction", 1) >= 0 else -1,
                 "interval": data.get("interval", DEFAULT_SPAWN_INTERVAL)}
                for data in level.get("spawners", []) if data.get("interval", DEFAULT_SPAWN_INTERVAL) > 0]

    raw_walls = level.get("walls", [])
    walls = []
    for box, data in zip(_clean_boxes(raw_walls), raw_walls):
        box["retract"] = data.get("retract") if data.get("retract") in WALL_RETRACTS else RETRACT_DOWN
        if isinstance(data.get("distance"), (int, float)) and data["distance"] > 0:
            box["distance"] = data["distance"]  # only goes back this far (see wall_travel)
        walls.append(box)
    # A plate's links only keep walls that exist.
    plates = [{"x": p["x"], "y": p["y"], "width": p["width"],
               "walls": [i for i in p.get("walls", []) if isinstance(i, int) and 0 <= i < len(walls)]}
              for p in level.get("plates", [])]

    return {"platforms": platforms, "enemies": enemies, "flag": flag,
            "decorations": _clean_boxes(level.get("decorations", [])), "items": items,
            "walls": walls, "plates": plates, "spawners": spawners, "physics": dict(level.get("physics", {})),
            "scroller": clean_scroller(level.get("scroller"))}


def clean_scroller(scroller):
    """The scroller section with defaults filled in, or None if there isn't one."""
    if not isinstance(scroller, dict) or "floor_y" not in scroller:
        return None
    cleaned = {"floor_y": scroller["floor_y"]}
    for key in ("height", "gap", "length", "camera_floor"):
        cleaned[key] = scroller.get(key, SCROLLER_DEFAULTS[key])
    cleaned["scroll"] = dict(SCROLLER_DEFAULTS["scroll"], **scroller.get("scroll", {}))
    cleaned["physics"] = dict(scroller.get("physics", {}))
    # Obstacles don't move by themselves (they already slide with the course).
    cleaned["platforms"] = [{key: value for key, value in _clean_platform(data).items() if key != "move"}
                            for data in scroller.get("platforms", [])]
    cleaned["pits"] = [{"x": pit["x"], "width": pit["width"]} for pit in scroller.get("pits", [])]
    cleaned["decorations"] = _clean_boxes(scroller.get("decorations", []))
    return cleaned


def save_level(level, file_name):
    """Write the level to its file in data/, one platform, enemy etc. per
    line so it stays easy to read and edit by hand."""
    def json_list(items, indent="  "):
        if not items:
            return "[]"
        return "[\n" + ",\n".join(indent + "  " + json.dumps(item) for item in items) + "\n" + indent + "]"

    lines = []
    if level["physics"]:
        lines.append(f'  "physics": {json.dumps(level["physics"])}')
    lines += [f'  "platforms": {json_list(level["platforms"])}',
              f'  "enemies": {json_list(level["enemies"])}',
              f'  "decorations": {json_list(level["decorations"])}',
              f'  "items": {json_list(level["items"])}',
              f'  "walls": {json_list(level["walls"])}',
              f'  "plates": {json_list(level["plates"])}',
              f'  "spawners": {json_list(level["spawners"])}',
              f'  "flag": {json.dumps(level["flag"])}']
    scroller = level["scroller"]
    if scroller is None:
        lines.append('  "scroller": null')
    else:
        inner = [f'    "{key}": {json.dumps(scroller[key])}'
                 for key in ("floor_y", "height", "gap", "length", "camera_floor", "scroll", "physics")]
        inner += [f'    "{key}": {json_list(scroller[key], "    ")}' for key in ("pits", "platforms", "decorations")]
        lines.append('  "scroller": {\n' + ",\n".join(inner) + "\n  }")
    with open(level_path(file_name), "w", encoding="utf-8") as file:
        file.write("{\n" + ",\n".join(lines) + "\n}\n")


def moving_platform_at(platform, time, default_speed):
    """Where a moving platform is time seconds into the level: a copy of it
    with x and y moved, plus "vx" and "vy", how fast it's moving (px/s).

    It goes from its start (x, y) to (to_x, to_y) and back again forever,
    following a cosine curve: full speed in the middle, slowing down to turn
    round at each end, so riders aren't jolted. One trip there takes
    distance / speed seconds (speed is the average). A platform without
    "move" is returned as it is.
    """
    move = platform.get("move")
    if move is None:
        return platform
    dx = move["to_x"] - platform["x"]
    dy = move["to_y"] - platform["y"]
    distance = math.hypot(dx, dy)
    speed = move.get("speed", default_speed)
    if distance == 0 or speed <= 0:
        return dict(platform, vx=0.0, vy=0.0)
    period = 2 * distance / speed  # seconds for a trip there and back
    angle = 2 * math.pi * time / period
    along = (1 - math.cos(angle)) / 2  # 0 at the start, 1 at the far end
    rate = math.pi / period * math.sin(angle)  # how fast "along" changes, per second
    return dict(platform, x=platform["x"] + dx * along, y=platform["y"] + dy * along,
                vx=dx * rate, vy=dy * rate)


def platforms_at(level, settings, time):
    """The level's own platforms, the moving ones where they are time seconds in."""
    speed = settings["mechanisms"]["moving_platform_speed"]
    return [moving_platform_at(platform, time, speed) for platform in level["platforms"]]


def wall_now(wall, raised, top_speed=0.0):
    """A retracting wall as a solid platform, raised (0 = as far back as it
    goes, 1 = all the way out) of the way out. It shrinks towards the side it
    retracts to (its "retract"), keeping that edge where it is: a "down" wall
    shrinks from the top so it sinks into what it stands on; a "left" or
    "right" one (a sliding floor or bridge) shrinks towards its left or right
    end, as if sliding into the wall there. A wall with a "distance" only
    goes back that many pixels (see wall_travel).

    top_speed: how fast a "down" wall's top is moving this frame (px/s,
    negative = rising). It's given to the collision code as the platform's
    vy, like a moving platform's, so something it rises into lands on top
    of it instead of being shoved off the side."""
    x, y, width, height = wall["x"], wall["y"], wall["width"], wall["height"]
    retract = wall.get("retract", RETRACT_DOWN)
    gone = wall_travel(wall) * (1 - raised)  # how many pixels of it have gone back
    if retract == RETRACT_LEFT:
        width -= gone  # the left edge stays put
    elif retract == RETRACT_RIGHT:
        x += gone  # the right edge stays put
        width -= gone
    else:
        y += gone  # the bottom edge stays put
        height -= gone
    box = {"x": x, "y": y, "width": width, "height": height, "solid": True, "wall": True, "retract": retract}
    if retract == RETRACT_DOWN and top_speed:
        box["vy"] = top_speed
    return box


def wall_length(wall):
    """How long a retracting wall is the way it moves: its height for a
    "down" wall, its width for a sideways one."""
    return wall["width"] if wall.get("retract", RETRACT_DOWN) != RETRACT_DOWN else wall["height"]


def wall_travel(wall):
    """How far (pixels) a retracting wall goes back while its plate is
    pressed: all of it, or only its "distance" if it has one (a wall that
    only partly opens)."""
    length = wall_length(wall)
    distance = wall.get("distance")
    return length if distance is None else min(distance, length)


def all_platforms(level, settings, time=0.0, wall_raised=None, scroll_x=0.0, wall_speeds=None):
    """Every platform the player collides with, in world positions, in this order:

    1. the level's own platforms (moving ones where they are time seconds in),
    2. the scroller section's obstacles, slid left by scroll_x,
    3. the scroller section's floor pieces (see scroller_floor),
    4. the retracting walls (each wall_raised[i] of the way out, None = all
       out; wall_speeds[i] = how fast its top moves, see wall_now),
    5. the enemy spawners' cannons (see spawner_cannon).

    The order and the count never change while playing, so a platform's index
    means the same platform every frame (enemies and items standing on
    platforms rely on that). settings is the whole settings.json.
    """
    platforms = platforms_at(level, settings, time)
    scroller = level["scroller"]
    if scroller is not None:
        platforms += [dict(obstacle, x=obstacle["x"] - scroll_x, scroller=True)
                      for obstacle in scroller["platforms"]]
        platforms += scroller_floor(scroller, settings["world"], scroll_x)
    for index, wall in enumerate(level["walls"]):
        raised = wall_raised[index] if wall_raised is not None and index < len(wall_raised) else 1.0
        speed = wall_speeds[index] if wall_speeds is not None and index < len(wall_speeds) else 0.0
        platforms.append(wall_now(wall, raised, speed))
    platforms += [spawner_cannon(spawner) for spawner in level["spawners"]]
    return platforms


def spawner_cannon(spawner):
    """The cannon an enemy spawner's walkers come out of: a solid block
    (the player can stand on it) standing on the spawner's spot, its middle
    at the spawner's x. Its barrel points the way its walkers go."""
    return {"x": spawner["x"] - CANNON_WIDTH / 2, "y": spawner["y"] - CANNON_HEIGHT,
            "width": CANNON_WIDTH, "height": CANNON_HEIGHT, "solid": True,
            "cannon": True, "direction": spawner["direction"]}


def walker_spawn_x(spawner, walker_size):
    """The middle x of a new walker: just in front of its cannon's barrel,
    so it doesn't start inside the (solid) cannon."""
    return spawner["x"] + spawner["direction"] * (CANNON_WIDTH / 2 + CANNON_BARREL + walker_size / 2)


def scroller_platform_range(level):
    """(first, end) indexes in all_platforms of the scroller section's
    obstacles and floor pieces (end not included); (0, 0) without one."""
    scroller = level["scroller"]
    first = len(level["platforms"])
    if scroller is None:
        return first, first
    return first, first + len(scroller["platforms"]) + len(scroller["pits"]) + 1


def scroller_floor(scroller, world, scroll_x):
    """The scroller section's floor, slid left by scroll_x: solid pieces with
    a gap at each pit. Each piece is cut off at the entry gap's right edge, so
    the gap at the left of the screen stays open whatever the scroll. Always
    one piece per pit plus one (pieces cut away completely get width 0), so
    the count never changes. Marked "ground" so they're drawn as ground."""
    top = scroller["floor_y"]
    pieces = []
    x = -FLOOR_OVERHANG  # course x where the next piece starts
    ends = [(pit["x"], pit["x"] + pit["width"]) for pit in sorted(scroller["pits"], key=lambda pit: pit["x"])]
    ends.append((scroller["length"] + FLOOR_OVERHANG, None))
    for pit_start, pit_end in ends:
        left = max(x - scroll_x, scroller["gap"])
        right = pit_start - scroll_x
        pieces.append({"x": left, "y": top, "width": max(0.0, right - left), "height": world["ground_height"],
                       "solid": True, "ground": True, "scroller": True})
        if pit_end is not None:
            x = max(x, pit_end)
    return pieces


def scroller_decorations(scroller, scroll_x):
    """The scroller section's decorations where they are on screen (slid left by scroll_x)."""
    if scroller is None:
        return []
    return [dict(decoration, x=decoration["x"] - scroll_x) for decoration in scroller["decorations"]]


# How far outside the screen something can be and still count as "in view"
# (so things that are about to come on screen are already there).
VIEW_MARGIN = 200


def in_view(x, y, width, height, view_left, view_top, view_width, view_height):
    """True if the box at (x, y) is at least partly inside the view whose
    top-left corner is (view_left, view_top), give or take VIEW_MARGIN."""
    return (x + width >= view_left - VIEW_MARGIN and x <= view_left + view_width + VIEW_MARGIN
            and y + height >= view_top - VIEW_MARGIN and y <= view_top + view_height + VIEW_MARGIN)


def platforms_in_view(platforms, view_top, view_width, view_height):
    """Every platform (a list from all_platforms) that is in (or near) the
    view whose top is at world y view_top, for the physics.

    Platforms outside the view are None instead, so the physics skips them
    rather than checking against the whole level every frame (so is a wall
    that's all the way down, or a floor piece cut away to nothing). The list
    keeps the same order and length, so a platform's index means the same
    platform every frame.
    """
    result = []
    for platform in platforms:
        if (platform["height"] <= 0 or platform["width"] <= 0
                or not in_view(platform["x"], platform["y"], platform["width"], platform["height"],
                               0, view_top, view_width, view_height)):
            result.append(None)
        else:
            result.append(platform)
    return result


def flag_in_scroller(flag, level, settings):
    """True if the flag stands in the scroller section's band (its foot
    between the top of the band and the bottom of the section's floor).
    Its x is then measured along the section's course, like the obstacles',
    so it slides in with them instead of hanging still on the screen."""
    scroller = level["scroller"]
    if flag is None or scroller is None:
        return False
    _, y, _, height = flag_rect(flag, settings)
    foot = y + height
    floor_bottom = scroller["floor_y"] + settings["world"]["ground_height"]
    return scroller["floor_y"] - scroller["height"] <= foot <= floor_bottom


def flag_now(level, settings, scroll_x):
    """The flag's (x, y, width, height) where it is now: slid left by
    scroll_x if it stands in the scroller section. None without a flag."""
    flag = level["flag"]
    if flag is None:
        return None
    x, y, width, height = flag_rect(flag, settings)
    if flag_in_scroller(flag, level, settings):
        x -= scroll_x
    return x, y, width, height


def flag_rect(flag, settings):
    """The flag's (x, y, width, height) in pixels, as stored in the level
    (along the course if it's in the scroller section: see flag_now)."""
    block = settings["world"]["block_size"]
    return flag["x"], flag["y"], FLAG_WIDTH_BLOCKS * block, FLAG_HEIGHT_BLOCKS * block


def rects_overlap(ax, ay, aw, ah, bx, by, bw, bh):
    """True if two rectangles (top-left x, y, width, height) overlap."""
    return ax < bx + bw and ax + aw > bx and ay < by + bh and ay + ah > by
