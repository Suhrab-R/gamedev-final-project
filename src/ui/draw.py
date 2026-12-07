"""Colors and drawing helpers used by every screen.

The player's hitbox is a width x height upright rectangle, and the
character's sprite (core/assets.py) is drawn standing in it, its idle
frame as big as fits (draw_character_frame). A character or enemy whose picture is missing is drawn as a plain
shape filling its hitbox instead. Items are shapes filling theirs (a green
ball, a grey bomb, an orange pill).
"""

import random

from pyray import *

from core.level import BALL, BOMB, CANNON_BARREL, CHASER, RETRACT_DOWN, RETRACT_LEFT, RETRACT_RIGHT, STUN
from entities.enemy import CHASE
from entities.player import COLOR_BLUE, COLOR_RED
from ui.text import draw_text, measure_text

BACKGROUND_COLOR = Color(222, 240, 252, 255)  # very light sky blue (the menus)
TEXT_COLOR = Color(35, 35, 45, 255)
MUTED_TEXT_COLOR = Color(110, 110, 125, 255)

# The two versions of every character (picked on the character select
# screen), for highlights and for a character whose picture is missing.
PLAYER_COLORS = {
    COLOR_BLUE: Color(45, 110, 230, 255),
    COLOR_RED: Color(220, 55, 55, 255),
}
PLAYER_OUTLINE_COLORS = {
    COLOR_BLUE: Color(20, 50, 120, 255),
    COLOR_RED: Color(110, 20, 20, 255),
}

# The sky behind the level: a sky blue that gets a little deeper towards the
# top of the screen, a sun, and clouds (see make_clouds / draw_sky).
SKY_TOP_COLOR = Color(92, 168, 235, 255)
SKY_BOTTOM_COLOR = Color(165, 214, 248, 255)
# Near clouds are white; far ones fade a little towards the sky's blue.
CLOUD_NEAR_COLOR = (255, 255, 255)
CLOUD_FAR_COLOR = (214, 234, 250)
CLOUD_SHADE = 0.9  # a cloud's underside is its color times this (a bit darker)
# Every cloud has its own depth: it moves up and down this many times as fast
# as the level (smaller = farther away, smaller and paler).
CLOUD_DEPTH_NEAR = 0.6
CLOUD_DEPTH_FAR = 0.25
# About how many clouds are on screen at once.
CLOUDS_PER_SCREEN = 3.5
# The sun: where it sits on the screen, from the top-right corner (it's so
# far away it never moves).
SUN_X, SUN_Y = 280, 150
SUN_RADIUS = 46
SUN_COLOR = Color(255, 226, 100, 255)
SUN_CENTER_COLOR = Color(255, 244, 175, 255)
SUN_GLOW_COLOR = Color(255, 252, 225, 150)  # at the middle; it fades to nothing at the edge

# The level: the ground, the platforms and the flag. (The block grid is only
# drawn in the level editor.)
GRID_COLOR = Color(215, 216, 228, 255)
GROUND_COLOR = Color(150, 105, 70, 255)
GROUND_TOP_COLOR = Color(90, 160, 70, 255)

# One-way platforms are wooden planks; solid ones are grey stone.
PLATFORM_COLOR = Color(176, 124, 84, 255)
PLATFORM_TOP_COLOR = Color(222, 178, 120, 255)
SOLID_COLOR = Color(120, 120, 135, 255)
SOLID_TOP_COLOR = Color(160, 160, 175, 255)
SOLID_OUTLINE_COLOR = Color(60, 60, 72, 255)

# Decorations (see-through, no collision): a warm amber, easy to spot on the
# sky blue without hiding anything behind it.
DECORATION_COLOR = Color(255, 165, 20, 140)

FLAG_POLE_COLOR = Color(90, 90, 100, 255)
FLAG_COLOR = Color(40, 180, 70, 255)
FLAG_OUTLINE_COLOR = Color(15, 90, 35, 255)

# Enemies without a picture are squares: regular ones are brown, chasers
# purple, and a chaser turns red while it chases someone (so players can see
# it coming). With a picture, a chasing chaser gets a red "!" picture over its
# head instead.
REGULAR_ENEMY_COLOR = Color(150, 95, 55, 255)
CHASER_COLOR = Color(120, 60, 150, 255)
CHASING_COLOR = Color(220, 30, 40, 255)
ENEMY_OUTLINE_COLOR = Color(60, 0, 8, 255)

# Items, until they get pictures: (fill, outline) for each kind.
ITEM_COLORS = {
    BALL: (Color(70, 190, 80, 255), Color(20, 95, 35, 255)),     # green: no effect, for puzzles
    BOMB: (Color(125, 125, 135, 255), Color(45, 45, 55, 255)),   # grey
    STUN: (Color(255, 150, 40, 255), Color(150, 70, 0, 255)),    # orange pill
}

# Retracting walls: darker, bluer stone than solid platforms, with a green
# stripe (the pressure plates' green) along the edge that moves (the top of
# an upright wall, the far end of a sliding floor), so they stand out as
# something that can move, and something a plate opens.
WALL_COLOR = Color(85, 95, 125, 255)
WALL_TOP_COLOR = Color(160, 230, 150, 255)  # the plates' green, so players link the two
WALL_OUTLINE_COLOR = Color(40, 45, 65, 255)
# Pressure plates: a thin light green slab that goes flat and a deeper green when pressed.
PLATE_COLOR = Color(160, 230, 150, 255)
PLATE_PRESSED_COLOR = Color(70, 170, 80, 255)
PLATE_OUTLINE_COLOR = Color(40, 100, 45, 255)
PLATE_HEIGHT = 8  # pixels it sticks up above the floor
PLATE_PRESSED_HEIGHT = 3

OUTLINE_THICKNESS = 3.0


def draw_sprite_in_box(texture, x, y, width, height, facing=1, tint=WHITE):
    """Draw a picture standing in the width x height box at (x, y): as big as
    fits without stretching it, centered sideways, its bottom on the box's
    bottom (so the feet are where the hitbox's feet are).

    Sprites face right; facing -1 mirrors it to face left. tint multiplies
    its colors (WHITE = unchanged; a lower alpha makes it see-through).
    """
    scale = min(width / texture.width, height / texture.height)
    drawn_width = texture.width * scale
    drawn_height = texture.height * scale
    destination = Rectangle(x + (width - drawn_width) / 2, y + height - drawn_height, drawn_width, drawn_height)
    # A negative source width tells raylib to read the picture right-to-left,
    # which mirrors it.
    source = Rectangle(0, 0, texture.width * (1 if facing >= 0 else -1), texture.height)
    draw_texture_pro(texture, source, destination, Vector2(0, 0), 0.0, tint)


def draw_character_frame(frames, frame, x, y, width, height, facing=1, tint=WHITE, progress=0.0):
    """Draw one frame of a character's animation for the width x height
    hitbox at (x, y).

    frames: core/assets.py's {name -> Texture, or [Texture, ...] for a
    cycle}. For a cycle ("run", "carry_walk"), progress (how many whole
    cycles so far, see ui/animation.py) picks the picture, whether the cycle
    has 4 frames or 8. A missing frame is drawn as "idle". Every frame is drawn at the scale that makes the idle
    frame fit the hitbox, so the character stays the same size whatever it
    does (a frame with arms up or a leg out just reaches outside the box).
    Frames are made with the body in the middle and the feet at the bottom,
    so they line up on the hitbox's bottom middle.
    """
    idle = frames["idle"]
    texture = frames.get(frame, idle)
    if isinstance(texture, list):  # a cycle: the fraction of the way through it picks the frame
        texture = texture[int(progress * len(texture)) % len(texture)]
    scale = min(width / idle.width, height / idle.height)
    drawn_width = texture.width * scale
    drawn_height = texture.height * scale
    # A negative source width mirrors the picture (sprites face right).
    source = Rectangle(0, 0, texture.width * (1 if facing >= 0 else -1), texture.height)
    destination = Rectangle(x + width / 2 - drawn_width / 2, y + height - drawn_height, drawn_width, drawn_height)
    draw_texture_pro(texture, source, destination, Vector2(0, 0), 0.0, tint)


def draw_character(x, y, width, height, color):
    """Draw a blue or red rectangle filling the width x height box at (x, y)
    (for a character whose picture is missing)."""
    box = Rectangle(x, y, width, height)
    draw_rectangle_rec(box, PLAYER_COLORS[color])
    draw_rectangle_lines_ex(box, OUTLINE_THICKNESS, PLAYER_OUTLINE_COLORS[color])


def draw_grid(world, view_left, view_top):
    """A faint block grid (block_size), to line things up by eye, covering
    the screen's worth of world whose top-left corner is (view_left, view_top)."""
    block = world["block_size"]
    first_x = int(view_left // block) * block  # the grid lines at or before the view's edges
    first_y = int(view_top // block) * block
    right = int(view_left + world["width"])
    bottom = int(view_top + world["height"])
    for grid_x in range(first_x, right + 1, block):
        draw_line(grid_x, first_y, grid_x, bottom, GRID_COLOR)
    for grid_y in range(first_y, bottom + 1, block):
        draw_line(first_x, grid_y, right, grid_y, GRID_COLOR)


def make_clouds(screen_width, screen_height, level_top, seed=7):
    """Scatter clouds over the whole sky of a level, each with its own
    random shape and depth, at spots that are the same every run (seed).
    level_top is the highest world y the camera can show.

    Returns a list of clouds, farthest first (the drawing order), each a
    dict: x, y (where it is on screen while the camera is at the bottom of
    the level), depth (see CLOUD_DEPTH_NEAR), puffs [(x, y, radius)] from
    its middle, color and shade (its underside)."""
    rng = random.Random(seed)
    climb = max(0.0, -level_top)  # how far up the camera can go
    average_depth = (CLOUD_DEPTH_NEAR + CLOUD_DEPTH_FAR) / 2
    count = max(3, round(CLOUDS_PER_SCREEN * (climb * average_depth + screen_height) / screen_height))
    clouds = []
    for index in range(count):
        depth = rng.uniform(CLOUD_DEPTH_FAR, CLOUD_DEPTH_NEAR)
        # Spread evenly up the climb: cloud number index sits about
        # index / count of the way up (with some randomness), from just above
        # the ground to the top of the sky this cloud's depth passes through.
        fraction = (index + rng.uniform(0.1, 0.9)) / count
        bottom = screen_height * 0.7
        top = -climb * depth - screen_height * 0.1
        y = bottom + (top - bottom) * fraction
        # Across the screen (partly off either edge is fine), not right
        # beside either of the last two clouds, so they don't pile up.
        recent = [cloud["x"] for cloud in clouds[-2:]]
        for _ in range(20):
            x = rng.uniform(-60, screen_width + 60)
            if all(abs(x - other) > screen_width / 4 for other in recent):
                break
        # Near clouds are bigger and whiter than far ones.
        nearness = (depth - CLOUD_DEPTH_FAR) / (CLOUD_DEPTH_NEAR - CLOUD_DEPTH_FAR)
        size = (0.7 + 0.9 * nearness) * rng.uniform(0.85, 1.2)
        rgb = [far + (near - far) * nearness for near, far in zip(CLOUD_NEAR_COLOR, CLOUD_FAR_COLOR)]
        clouds.append({"x": x, "y": y, "depth": depth, "puffs": _cloud_puffs(rng, size),
                       "color": Color(*[int(c) for c in rgb], 255),
                       "shade": Color(*[int(c * CLOUD_SHADE) for c in rgb], 255)})
    clouds.sort(key=lambda cloud: cloud["depth"])  # far ones first, so near ones cover them
    return clouds


def _cloud_puffs(rng, size):
    """A random cloud shape: the circles ("puffs") it's made of, as
    (x, y, radius) from its middle. Three kinds: a heap (big in the middle),
    a long flat streak, or a small one of a few puffs.

    Each puff is placed so it overlaps the one before it by a good part of
    their size, so a cloud is always one connected shape (never a row of
    separate balls), and they all sit on a shared flat bottom line."""
    kind = rng.choice(("heap", "heap", "streak", "small"))
    count = {"heap": rng.randint(4, 6), "streak": rng.randint(5, 7), "small": rng.randint(3, 4)}[kind]
    radii = []
    for index in range(count):
        middle = 1 - abs(index / (count - 1) - 0.5) * 2  # 1 in the middle, 0 at the ends
        if kind == "heap":
            radius = 18 + 22 * middle
        elif kind == "streak":
            radius = 13 + 7 * middle
        else:
            radius = 14 + 6 * middle
        radii.append(radius * rng.uniform(0.85, 1.15) * size)
    # Side by side, each center this fraction of the two radii from the last.
    xs = [0.0]
    for left, right in zip(radii, radii[1:]):
        xs.append(xs[-1] + (left + right) * rng.uniform(0.5, 0.65))
    middle_x = (xs[0] + xs[-1]) / 2
    bottom = max(radii) * 0.35  # the flat bottom line, a little below the middle
    return [(x - middle_x, bottom - radius, radius) for x, radius in zip(xs, radii)]


def draw_sky(screen_width, screen_height, clouds, camera_y, drift=0.0):
    """The sky behind the level, in screen pixels (draw it first, outside
    the camera): the blue, the sun, then every cloud that's on screen. Each
    cloud shifts its own depth times as far as the level when the camera
    moves, so far clouds drift by slower than near ones.

    drift (pixels) slides the clouds sideways, wrapping round the screen
    (the menus pass the time, so their clouds float by slowly)."""
    draw_rectangle_gradient_v(0, 0, screen_width, screen_height, SKY_TOP_COLOR, SKY_BOTTOM_COLOR)
    _draw_sun(screen_width)
    wrap = screen_width + 2 * CLOUD_WRAP_MARGIN
    for cloud in clouds:
        screen_y = cloud["y"] - camera_y * cloud["depth"]
        if not -150 < screen_y < screen_height + 150:
            continue
        x = cloud["x"]
        if drift:
            x = (x + drift * cloud["depth"] + CLOUD_WRAP_MARGIN) % wrap - CLOUD_WRAP_MARGIN
        _draw_cloud(cloud, x, screen_y)


CLOUD_WRAP_MARGIN = 220  # drifting clouds wrap round this far past the screen's edges


def _draw_sun(screen_width):
    """A soft glow (fading out from the middle) around a yellow disc with a
    paler middle, SUN_X from the screen's right edge."""
    center = Vector2(screen_width - SUN_X, SUN_Y)
    draw_circle_gradient(center, SUN_RADIUS * 2.4, SUN_GLOW_COLOR,
                         Color(SUN_GLOW_COLOR.r, SUN_GLOW_COLOR.g, SUN_GLOW_COLOR.b, 0))
    draw_circle_v(center, SUN_RADIUS, SUN_COLOR)
    draw_circle_v(center, SUN_RADIUS * 0.72, SUN_CENTER_COLOR)


def _draw_cloud(cloud, x, y):
    """One cloud with its middle at (x, y): its puffs over a darker copy of
    them shifted down a little, which shows as a shaded underside."""
    for puff_x, puff_y, radius in cloud["puffs"]:
        draw_circle_v(Vector2(x + puff_x, y + puff_y + max(3.0, radius * 0.22)), radius, cloud["shade"])
    for puff_x, puff_y, radius in cloud["puffs"]:
        draw_circle_v(Vector2(x + puff_x, y + puff_y), radius, cloud["color"])


def draw_level(world, platforms, decorations, flag_area, plates=()):
    """Draw the ground strip along the bottom, the decorations, the platforms
    (retracting walls and the scroller section's floor included), the
    pressure plates and the flag.

    platforms and decorations are the ones to draw (in world positions),
    flag_area is the flag's (x, y, width, height) or None if there's no flag,
    and plates is a list of (plate, pressed).
    """
    ground_top = world["height"] - world["ground_height"]
    draw_rectangle(0, ground_top, world["width"] + 1, world["ground_height"], GROUND_COLOR)
    draw_rectangle(0, ground_top, world["width"] + 1, 7, GROUND_TOP_COLOR)

    # Decorations first, so they sit behind the platforms instead of tinting them.
    for decoration in decorations:
        draw_rectangle(int(decoration["x"]), int(decoration["y"]), int(decoration["width"]),
                       int(decoration["height"]), DECORATION_COLOR)
    for platform in platforms:
        draw_platform(platform)
    for plate, pressed in plates:
        draw_plate(plate, pressed)
    if flag_area is not None:
        draw_flag(*flag_area)


def draw_platform(platform):
    x, y, width, height = int(platform["x"]), int(platform["y"]), int(platform["width"]), int(platform["height"])
    if height <= 0 or width <= 0 or platform.get("cannon"):
        # A retracting wall that's all the way down, or a scroller floor
        # piece cut away. (Spawner cannons are drawn by draw_cannon.)
        return
    if platform.get("wall"):
        # Only the part that's still out is drawn (core/level.py wall_now),
        # so it looks like it sinks into the platform under it (or slides
        # into its end). The green stripe is on the edge that moves.
        draw_rectangle(x, y, width, height, WALL_COLOR)
        retract = platform.get("retract", RETRACT_DOWN)
        if retract == RETRACT_LEFT:
            draw_rectangle(x + width - min(5, width), y, min(5, width), height, WALL_TOP_COLOR)
        elif retract == RETRACT_RIGHT:
            draw_rectangle(x, y, min(5, width), height, WALL_TOP_COLOR)
        else:
            draw_rectangle(x, y, width, min(5, height), WALL_TOP_COLOR)
        draw_rectangle_lines_ex(Rectangle(x, y, width, height), 2.0, WALL_OUTLINE_COLOR)
    elif platform.get("ground"):  # a piece of the scroller section's floor
        draw_rectangle(x, y, width, height, GROUND_COLOR)
        draw_rectangle(x, y, width, 7, GROUND_TOP_COLOR)
    elif platform["solid"]:
        draw_rectangle(x, y, width, height, SOLID_COLOR)
        draw_rectangle(x, y, width, 5, SOLID_TOP_COLOR)
        draw_rectangle_lines_ex(Rectangle(x, y, width, height), 2.0, SOLID_OUTLINE_COLOR)
    else:
        draw_rectangle(x, y, width, height, PLATFORM_COLOR)
        draw_rectangle(x, y, width, 5, PLATFORM_TOP_COLOR)


def draw_plate(plate, pressed):
    """A pressure plate lying on its floor (its y is the floor's top)."""
    height = PLATE_PRESSED_HEIGHT if pressed else PLATE_HEIGHT
    box = Rectangle(plate["x"], plate["y"] - height, plate["width"], height)
    draw_rectangle_rec(box, PLATE_PRESSED_COLOR if pressed else PLATE_COLOR)
    draw_rectangle_lines_ex(box, 1.0, PLATE_OUTLINE_COLOR)


def draw_flag(x, y, width, height):
    """A goal flag filling the width x height box: a pole with a ball on top
    and a green pennant pointing right."""
    pole_x = x + width * 0.25
    ball_radius = width * 0.15
    draw_rectangle(int(pole_x - 2), int(y + ball_radius), 4, int(height - ball_radius), FLAG_POLE_COLOR)
    draw_circle(int(pole_x), int(y + ball_radius), ball_radius, FLAG_POLE_COLOR)
    top = Vector2(pole_x + 2, y + ball_radius * 2)
    bottom = Vector2(pole_x + 2, y + ball_radius * 2 + height * 0.3)
    tip = Vector2(x + width, y + ball_radius * 2 + height * 0.15)
    draw_triangle(top, bottom, tip, FLAG_COLOR)  # points must go counter-clockwise
    draw_triangle_lines(top, bottom, tip, FLAG_OUTLINE_COLOR)


ALERT_GAP = 4  # pixels between the top of a chasing enemy and its "!"


def draw_enemy(enemy, size, texture=None, alert_texture=None):
    """Draw an enemy in its size x size hitbox: its picture facing the way it
    walks, with the "!" picture (alert_texture) over a chaser that is chasing
    someone. Without a picture: a square colored by its kind, red while a
    chaser is chasing."""
    chasing = enemy.kind == CHASER and enemy.state == CHASE
    if texture is not None:
        draw_sprite_in_box(texture, enemy.x, enemy.y, size, size, enemy.direction)
        if chasing and alert_texture is not None:
            # Same pixel size as the enemy's picture, so the two match.
            scale = min(size / texture.width, size / texture.height)
            width = alert_texture.width * scale
            height = alert_texture.height * scale
            draw_sprite_in_box(alert_texture, enemy.x + size / 2 - width / 2, enemy.y - ALERT_GAP - height,
                               width, height)
        return
    if enemy.kind != CHASER:
        color = REGULAR_ENEMY_COLOR
    elif enemy.state == CHASE:
        color = CHASING_COLOR
    else:
        color = CHASER_COLOR
    box = Rectangle(enemy.x, enemy.y, size, size)
    draw_rectangle_rec(box, color)
    draw_rectangle_lines_ex(box, OUTLINE_THICKNESS, ENEMY_OUTLINE_COLOR)


def draw_item(item, width, height):
    """Draw an item filling its width x height hitbox: a pill (a rectangle
    with round ends) for a stun pill, a circle for anything else."""
    color, outline = ITEM_COLORS.get(item.kind, ITEM_COLORS[BALL])
    if item.kind == STUN:
        box = Rectangle(item.x, item.y, width, height)
        draw_rectangle_rounded(box, 1.0, 12, outline)
        inner = Rectangle(item.x + OUTLINE_THICKNESS, item.y + OUTLINE_THICKNESS,
                          width - 2 * OUTLINE_THICKNESS, height - 2 * OUTLINE_THICKNESS)
        draw_rectangle_rounded(inner, 1.0, 12, color)
        return
    radius = min(width, height) / 2
    center = Vector2(item.x + width / 2, item.y + height / 2)
    draw_circle_v(center, radius, outline)
    draw_circle_v(center, radius - OUTLINE_THICKNESS, color)


PROGRESS_BAR_COLOR = Color(255, 255, 255, 200)
PROGRESS_BAR_OUTLINE_COLOR = Color(70, 80, 100, 255)


# The part of a character's idle picture shown as their head on the progress
# bar (from the top): the four characters' necks are 30-43% of the way down.
HEAD_FRACTION = 0.4
HEAD_HEIGHT = 30  # pixels the head is drawn on the progress bar


def draw_progress_bar(x, top, bottom, progress, head_texture, color):
    """A vertical bar from the start (bottom) to the flag (top), with a small
    flag above it and the player's head beside it at their progress
    (0.0 = start, 1.0 = at the flag), with a little arrow pointing at the bar.

    head_texture is the character's idle picture (only its top HEAD_FRACTION
    is drawn); None draws a circle in color instead.
    """
    bar_width = 10
    bar = Rectangle(x - bar_width / 2, top, bar_width, bottom - top)
    draw_rectangle_rec(bar, PROGRESS_BAR_COLOR)
    draw_rectangle_lines_ex(bar, 2, PROGRESS_BAR_OUTLINE_COLOR)
    draw_flag(x - 4, top - 34, 22, 30)  # the goal end

    y = bottom - progress * (bottom - top)
    # A small arrow on the right of the bar, pointing left at it, with the head after it.
    tip_x = x + bar_width / 2 + 3
    base_x = tip_x + 10
    # draw_triangle wants its corners counter-clockwise (as seen on screen).
    corners = (Vector2(base_x, y + 7), Vector2(base_x, y - 7), Vector2(tip_x, y))
    draw_triangle(*corners, color)
    draw_triangle_lines(*corners, PROGRESS_BAR_OUTLINE_COLOR)
    head_left = base_x + 3
    if head_texture is None:
        draw_circle_v(Vector2(head_left + HEAD_HEIGHT / 2, y), HEAD_HEIGHT / 2, color)
        return
    source_height = head_texture.height * HEAD_FRACTION
    scale = HEAD_HEIGHT / source_height
    source = Rectangle(0, 0, head_texture.width, source_height)
    destination = Rectangle(head_left, y - HEAD_HEIGHT / 2, head_texture.width * scale, HEAD_HEIGHT)
    draw_texture_pro(head_texture, source, destination, Vector2(0, 0), 0.0, WHITE)


def format_time(seconds):
    """A stopwatch time like 1:05 (minutes and seconds)."""
    minutes, seconds = divmod(int(seconds), 60)
    return f"{minutes}:{seconds:02d}"


def draw_notice(text, screen_width, screen_height):
    """A short message in a dark rounded box near the bottom of the screen."""
    font_size = 22
    padding_x, padding_y = 22, 10
    width = measure_text(text, font_size) + padding_x * 2
    box = Rectangle((screen_width - width) / 2, screen_height - 74, width, font_size + padding_y * 2 + 4)
    draw_rectangle_rounded(box, 1.0, 12, Color(25, 35, 60, 215))
    draw_text(text, box.x + padding_x, box.y + padding_y, font_size, RAYWHITE)


# Spawner cannons (core/level.py spawner_cannon): dark iron on a wooden base,
# with the enemy's head on the side so players can tell what comes out.
CANNON_COLOR = Color(60, 66, 82, 255)
CANNON_HIGHLIGHT_COLOR = Color(98, 106, 128, 255)
CANNON_OUTLINE_COLOR = Color(25, 28, 38, 255)
CANNON_BASE_COLOR = Color(140, 92, 56, 255)
CANNON_RIM_COLOR = Color(200, 170, 80, 255)
CANNON_BADGE_COLOR = Color(240, 228, 195, 255)  # the light circle the head is on
CANNON_HEAD_FRACTION = 0.5  # the top of the goblin's picture shown as its head


def draw_cannon(cannon, enemy_texture=None):
    """An enemy spawner's cannon filling its box (cannon from
    core/level.py spawner_cannon): a body on a wooden base, a barrel sticking
    out the way its walkers go, and the enemy's head painted on the body
    (enemy_texture is its picture; None = no head)."""
    x, y, width, height = cannon["x"], cannon["y"], cannon["width"], cannon["height"]
    direction = cannon["direction"]
    base_height = height * 0.25
    body = Rectangle(x, y, width, height - base_height)
    # The barrel: from the body's middle out past its front side.
    barrel_height = body.height * 0.62
    barrel_y = y + (body.height - barrel_height) / 2
    barrel_length = width / 2 + CANNON_BARREL
    barrel_x = x + width / 2 if direction > 0 else x + width / 2 - barrel_length
    barrel = Rectangle(barrel_x, barrel_y, barrel_length, barrel_height)
    draw_rectangle_rounded(barrel, 0.4, 6, CANNON_OUTLINE_COLOR)
    draw_rectangle_rounded(Rectangle(barrel.x + 2, barrel.y + 2, barrel.width - 4, barrel.height - 4),
                           0.4, 6, CANNON_COLOR)
    mouth_x = barrel_x + barrel_length - 5 if direction > 0 else barrel_x
    draw_rectangle_rec(Rectangle(mouth_x, barrel_y, 5, barrel_height), CANNON_RIM_COLOR)
    # The body and its wooden base.
    draw_rectangle_rounded(body, 0.3, 6, CANNON_OUTLINE_COLOR)
    draw_rectangle_rounded(Rectangle(x + 2, y + 2, width - 4, body.height - 4), 0.3, 6, CANNON_COLOR)
    draw_rectangle_rec(Rectangle(x + 5, y + 4, width - 10, 4), CANNON_HIGHLIGHT_COLOR)
    base = Rectangle(x - 2, y + height - base_height, width + 4, base_height)
    draw_rectangle_rec(base, CANNON_BASE_COLOR)
    draw_rectangle_lines_ex(base, 2, CANNON_OUTLINE_COLOR)
    # The enemy's head on a round light badge on the body, facing the way
    # the cannon shoots.
    badge_center = Vector2(x + width / 2, y + body.height / 2)
    badge_radius = body.height * 0.4
    draw_circle_v(badge_center, badge_radius + 2, CANNON_OUTLINE_COLOR)
    draw_circle_v(badge_center, badge_radius, CANNON_BADGE_COLOR)
    if enemy_texture is not None:
        source_height = enemy_texture.height * CANNON_HEAD_FRACTION
        head_height = badge_radius * 1.5
        head_width = enemy_texture.width * head_height / source_height
        source = Rectangle(0, 0, enemy_texture.width * (1 if direction > 0 else -1), source_height)
        destination = Rectangle(badge_center.x - head_width / 2, badge_center.y - head_height / 2,
                                head_width, head_height)
        draw_texture_pro(enemy_texture, source, destination, Vector2(0, 0), 0.0, WHITE)
