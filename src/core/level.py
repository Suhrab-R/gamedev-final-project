"""Levels: the layout files data/level1.json, data/level2.json, ...

Every level has:

    mode       "climb"  (level 1): the teams climb up, each with its own camera
               "runner" (level 2): the screen stays still and the obstacles
               slide in from the right; players dodge them
    platforms  [{"x", "y", "width", "height", "solid"}]   pixels, x/y = top-left corner
               solid false = one-way (jump up through it, land on top),
               solid true  = solid from every side (you can only get on top from above)
               A platform can also have "move": {"to_x", "to_y"} (and optionally
               "speed", pixels per second; settings.json mechanisms.moving_platform_speed
               if left out): it glides back and forth between x, y and
               to_x, to_y forever, slowing down to turn round at each end.
               Players and items standing on it ride along.
    enemies    [{"platform", "x", "kind"}]   platform = index into platforms,
               x = the center of where it starts, kind = "regular" (only walks back and forth)
               or "chaser" (also chases players who land on its platform)
    flag       {"x", "y"} or null   top-left corner; touching it completes the level
    decorations [{"x", "y", "width", "height"}]   see-through rectangles that
               don't collide with anything, for drawing arrows and other
               hints to players out of blocks
    items      [{"x", "y", "kind"}]   things players can pick up and throw
               (entities/carry.py), x/y = top-left corner of where it starts.
               kind is one of ITEM_KINDS: "ball" (green, no effect, for
               puzzles), "bomb" (grey) or "stun" (an orange pill). Bombs and
               stun pills have no effect yet either.
    walls      [{"x", "y", "width", "height"}]   retracting walls: solid blocks
               (the box is the wall fully up) that sink down into whatever is
               under them while a pressure plate linked to them is pressed,
               and come back up when it's let go. Only the part above the
               wall's bottom edge is ever there, so it disappears into the
               platform it stands on instead of poking out underneath.
    plates     [{"x", "y", "width", "walls"}]   pressure plates: y = the top of
               the platform (or ground) they lie on. Standing on one (a player
               or an item) presses it; walls = the indexes of the walls it lowers.
    lives      (optional) "infinite" or a number: how many lives players have
               in this level. Left out = settings.json player.lives.
    physics    (optional) {"walk_speed": ..., ...}   movement values for this
               level only, replacing the same ones in settings.json "physics".
               It can also have "left_speed_multiplier": moving left is that
               many times faster (1.2 = 20% faster)

A runner level's platforms are its obstacles, laid out along a long course:
an obstacle at course x reaches the screen once the course has scrolled far
enough (it is drawn at x - scroll_x). So obstacles come in the order they
are placed along the course. A runner level also has:

    length     how long the course is (how far it scrolls), in pixels
    scroll     {"start_speed", "end_speed"}   pixels per second; the obstacles
               speed up steadily from one to the other over the course
    pits       [{"x", "width"}]   stretches of the course with no ground: fall in
               and you go back to the last platform you stood on
    split      {"y", "height", "until"}   the middle floor that keeps the teams
               apart: blue runs on top of it, red on the ground below. It
               slides away like an obstacle, ending "until" of the way through
               the course (0.72 = 72%); after that both teams share the screen.
    world_moves  true: the ground and the middle floor slide left with the
               obstacles, and players move compared to that moving world
               (standing still carries you left; the left edge of the screen
               pushes you along). false (the default): only the obstacles
               move, and players move at speeds on the screen.

Only the host reads the file. It sends the level to every client in a message, so
everyone plays the same level even if their own copy of the file differs.
"""

import json
import math

from core.settings import DATA_DIR

CLIMB = "climb"
RUNNER = "runner"

REGULAR = "regular"
CHASER = "chaser"
ENEMY_KINDS = (REGULAR, CHASER)  # snapshots send the kind as its index in this tuple

# Every kind of item. Add new kinds to the end (snapshots send the kind as
# its index in this tuple, and the level editor's item tool cycles through them).
BALL = "ball"  # the test item: a plain circle, no effect yet
BOMB = "bomb"  # grey, a bit bigger than the ball (no effect yet)
STUN = "stun"  # an orange pill, as tall as the ball but wider (no effect yet)
ITEM_KINDS = (BALL, BOMB, STUN)

INFINITE = "infinite"  # a level's "lives" when players can't run out

# The flag's size in blocks (world.block_size): a pole one block wide, three tall.
FLAG_WIDTH_BLOCKS = 1
FLAG_HEIGHT_BLOCKS = 3

# What a runner level uses for anything its file leaves out.
RUNNER_DEFAULTS = {
    "length": 12000,
    "scroll": {"start_speed": 160, "end_speed": 280},
    "split": {"y": 400, "height": 40, "until": 0.72},
}


def level_path(file_name):
    return DATA_DIR / file_name


def load_level(file_name):
    """Read a level file from data/, filling in anything left out (see clean_level).

    Raises OSError or ValueError (json.JSONDecodeError is one) if the file
    can't be read or isn't valid JSON.
    """
    with open(level_path(file_name), encoding="utf-8") as file:
        return clean_level(json.load(file))


def clean_level(level):
    """Return a copy of level with defaults filled in and broken entries dropped.

    This lets the level file be edited by hand: a platform without "solid" is
    one-way, an enemy without "x" starts in the middle of its platform, and an
    enemy whose platform doesn't exist is left out instead of crashing.
    """
    platforms = []
    for data in level.get("platforms", []):
        platform = {
            "x": data["x"], "y": data["y"], "width": data["width"], "height": data["height"],
            "solid": bool(data.get("solid", False)),
        }
        move = data.get("move")
        if isinstance(move, dict) and "to_x" in move and "to_y" in move:
            platform["move"] = {"to_x": move["to_x"], "to_y": move["to_y"]}
            if move.get("speed", 0) > 0:
                platform["move"]["speed"] = move["speed"]
        platforms.append(platform)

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
    decorations = [{"x": d["x"], "y": d["y"], "width": d["width"], "height": d["height"]}
                   for d in level.get("decorations", [])]
    # An item without a kind (or with an unknown one) becomes the first kind.
    items = [{"x": i["x"], "y": i["y"], "kind": i.get("kind") if i.get("kind") in ITEM_KINDS else ITEM_KINDS[0]}
             for i in level.get("items", [])]

    walls = [{"x": w["x"], "y": w["y"], "width": w["width"], "height": w["height"]}
             for w in level.get("walls", [])]
    # A plate's links only keep walls that exist.
    plates = [{"x": p["x"], "y": p["y"], "width": p["width"],
               "walls": [i for i in p.get("walls", []) if isinstance(i, int) and 0 <= i < len(walls)]}
              for p in level.get("plates", [])]
    lives = level.get("lives")
    if lives != INFINITE and not (isinstance(lives, int) and lives > 0):
        lives = None  # use settings.json's player.lives

    cleaned = {"mode": RUNNER if level.get("mode") == RUNNER else CLIMB,
               "platforms": platforms, "enemies": enemies, "flag": flag,
               "decorations": decorations, "items": items, "walls": walls, "plates": plates,
               "lives": lives, "physics": dict(level.get("physics", {}))}
    if cleaned["mode"] == RUNNER:
        cleaned["pits"] = [{"x": pit["x"], "width": pit["width"]} for pit in level.get("pits", [])]
        cleaned["length"] = level.get("length", RUNNER_DEFAULTS["length"])
        cleaned["scroll"] = dict(RUNNER_DEFAULTS["scroll"], **level.get("scroll", {}))
        cleaned["split"] = dict(RUNNER_DEFAULTS["split"], **level.get("split", {}))
        cleaned["world_moves"] = bool(level.get("world_moves", False))
    return cleaned


def save_level(level, file_name):
    """Write the level to its file in data/, one platform or enemy per line
    so it stays easy to read and edit by hand."""
    def json_list(items):
        if not items:
            return "[]"
        return "[\n" + ",\n".join("    " + json.dumps(item) for item in items) + "\n  ]"

    lines = [f'  "mode": {json.dumps(level["mode"])}']
    if level["lives"] is not None:
        lines.append(f'  "lives": {json.dumps(level["lives"])}')
    if level["physics"]:
        lines.append(f'  "physics": {json.dumps(level["physics"])}')
    if level["mode"] == RUNNER:
        lines += [f'  "length": {json.dumps(level["length"])}',
                  f'  "scroll": {json.dumps(level["scroll"])}',
                  f'  "split": {json.dumps(level["split"])}',
                  f'  "world_moves": {json.dumps(level["world_moves"])}',
                  f'  "pits": {json_list(level["pits"])}']
    lines += [f'  "platforms": {json_list(level["platforms"])}',
              f'  "enemies": {json_list(level["enemies"])}',
              f'  "decorations": {json_list(level["decorations"])}',
              f'  "items": {json_list(level["items"])}',
              f'  "walls": {json_list(level["walls"])}',
              f'  "plates": {json_list(level["plates"])}',
              f'  "flag": {json.dumps(level["flag"])}']
    with open(level_path(file_name), "w", encoding="utf-8") as file:
        file.write("{\n" + ",\n".join(lines) + "\n}\n")


def split_end_x(level):
    """Where a runner level's middle floor ends (the teams merge after it)."""
    return level["length"] * level["split"]["until"]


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


def wall_now(wall, raised):
    """A retracting wall as a solid platform, raised (0 = all the way down,
    1 = all the way up) of the way up. It shrinks from the top, keeping its
    bottom edge where it is, so it sinks into what it stands on."""
    height = wall["height"] * raised
    return {"x": wall["x"], "y": wall["y"] + wall["height"] - height, "width": wall["width"],
            "height": height, "solid": True, "wall": True}


def all_platforms(level, settings, time=0.0, wall_raised=None):
    """Every platform players collide with, where it is time seconds into the
    level: the level's own (moving ones moved), then in a runner level the
    middle floor and the ground, then the retracting walls (each
    wall_raised[i] of the way up; None = all up). The level's own come first,
    so enemy platform indexes still point at them.

    A runner level's ground is made of solid pieces with gaps where its pits
    are, so players can fall in (climb levels use the physics' flat floor).
    settings is the whole settings.json (for where the ground is and the
    moving platforms' speed).
    """
    platforms = platforms_at(level, settings, time)
    if level["mode"] == RUNNER:
        world = settings["world"]
        split = level["split"]
        middle_floor = {"x": -10000, "y": split["y"], "width": split_end_x(level) + 10000,
                        "height": split["height"], "solid": True}
        platforms = platforms + [middle_floor] + ground_pieces(level, world)
    walls = []
    for index, wall in enumerate(level["walls"]):
        raised = wall_raised[index] if wall_raised is not None and index < len(wall_raised) else 1.0
        walls.append(wall_now(wall, raised))
    return platforms + walls


def ground_pieces(level, world):
    """A runner level's ground: solid blocks along the bottom with a gap at
    each pit. Marked "ground" so they're drawn as ground, not as platforms."""
    top = world["height"] - world["ground_height"]
    pieces = []
    x = -10000  # well past the start of the course
    for pit in sorted(level["pits"], key=lambda pit: pit["x"]):
        if pit["x"] > x:
            pieces.append({"x": x, "y": top, "width": pit["x"] - x, "height": world["ground_height"],
                           "solid": True, "ground": True})
        x = max(x, pit["x"] + pit["width"])
    end = level["length"] + 20000  # well past the end of the course
    pieces.append({"x": x, "y": top, "width": end - x, "height": world["ground_height"],
                   "solid": True, "ground": True})
    return pieces


# How far outside the screen something can be and still count as "in view"
# (so things that are about to come on screen are already there).
VIEW_MARGIN = 200


def in_view(x, y, width, height, view_left, view_top, view_width, view_height):
    """True if the box at (x, y) is at least partly inside the view whose
    top-left corner is (view_left, view_top), give or take VIEW_MARGIN."""
    return (x + width >= view_left - VIEW_MARGIN and x <= view_left + view_width + VIEW_MARGIN
            and y + height >= view_top - VIEW_MARGIN and y <= view_top + view_height + VIEW_MARGIN)


def platforms_in_view(platforms, scroll_x, view_top, view_width, view_height):
    """Every platform (a list from all_platforms) where it is on screen, for the physics.

    Runner levels: the course has scrolled scroll_x to the left, so each
    platform is moved by that much. Climb levels: view_top is the team's
    camera height. Platforms outside the view are None instead, so the
    physics skips them rather than checking every player against the whole
    level every frame (so is a wall that's all the way down). The list keeps
    the same order and length, so a platform's index means the same
    platform every frame (enemies and "the last platform I stood on" rely on that).
    """
    result = []
    for platform in platforms:
        x = platform["x"] - scroll_x
        if platform["height"] <= 0 or not in_view(x, platform["y"], platform["width"], platform["height"],
                                                  0, view_top, view_width, view_height):
            result.append(None)
        elif scroll_x == 0:
            result.append(platform)  # not moved, so no copy needed
        else:
            result.append(dict(platform, x=x))
    return result


def flag_rect(flag, settings):
    """The flag's (x, y, width, height) in pixels."""
    block = settings["world"]["block_size"]
    return flag["x"], flag["y"], FLAG_WIDTH_BLOCKS * block, FLAG_HEIGHT_BLOCKS * block


def rects_overlap(ax, ay, aw, ah, bx, by, bw, bh):
    """True if two rectangles (top-left x, y, width, height) overlap."""
    return ax < bx + bw and ax + aw > bx and ay < by + bh and ay + ah > by
