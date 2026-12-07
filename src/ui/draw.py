"""Colors and drawing helpers used by every screen.

Every character's hitbox is the same width x height upright rectangle, and
each character's sprite (core/assets.py) is drawn standing in it, its idle
frame as big as fits (draw_character_frame). A character or enemy whose picture is missing is drawn as a plain
shape filling its hitbox instead. Items are shapes filling theirs (a green
ball, a grey bomb, an orange pill).
"""

from pyray import *

from core.level import BALL, BOMB, CHASER, STUN
from entities.enemy import CHASE
from entities.player import TEAM_BLUE, TEAM_RED

BACKGROUND_COLOR = Color(222, 240, 252, 255)  # very light sky blue
TEXT_COLOR = Color(35, 35, 45, 255)
MUTED_TEXT_COLOR = Color(110, 110, 125, 255)

TEAM_COLORS = {
    TEAM_BLUE: Color(45, 110, 230, 255),
    TEAM_RED: Color(220, 55, 55, 255),
}
TEAM_OUTLINE_COLORS = {
    TEAM_BLUE: Color(20, 50, 120, 255),
    TEAM_RED: Color(110, 20, 20, 255),
}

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

# Retracting walls: darker, bluer stone than solid platforms, with a stripe
# along the top, so they stand out as something that can move.
WALL_COLOR = Color(85, 95, 125, 255)
WALL_TOP_COLOR = Color(235, 190, 40, 255)
WALL_OUTLINE_COLOR = Color(40, 45, 65, 255)
# Pressure plates: a thin yellow slab that goes flat and green when pressed.
PLATE_COLOR = Color(235, 190, 40, 255)
PLATE_PRESSED_COLOR = Color(90, 200, 90, 255)
PLATE_OUTLINE_COLOR = Color(90, 70, 10, 255)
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


def draw_character_frame(frames, frame, x, y, width, height, facing=1, tint=WHITE, rotation=0.0, progress=0.0):
    """Draw one frame of a character's animation for the width x height
    hitbox at (x, y).

    frames: core/assets.py's {name -> Texture, or [Texture, ...] for a
    cycle}. For a cycle ("run", "carry_walk"), progress (how many whole
    cycles so far, see ui/animation.py) picks the picture, whether the cycle
    has 4 frames or 8. A missing frame is drawn as "idle". Every frame is drawn at the scale that makes the idle
    frame fit the hitbox, so the character stays the same size whatever it
    does (a frame with arms up or a leg out just reaches outside the box).
    Frames are made with the body in the middle and the feet at the bottom,
    so they line up on the hitbox's bottom middle. The curled-up "ball" is
    centered in the hitbox instead and turned by rotation degrees.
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
    if frame == "ball":
        # Rotate around its middle: draw_texture_pro turns the picture around
        # `origin`, measured from the destination's corner, so the
        # destination's position is where the middle goes.
        destination = Rectangle(x + width / 2, y + height / 2, drawn_width, drawn_height)
        origin = Vector2(drawn_width / 2, drawn_height / 2)
        draw_texture_pro(texture, source, destination, origin, rotation, tint)
        return
    destination = Rectangle(x + width / 2 - drawn_width / 2, y + height - drawn_height, drawn_width, drawn_height)
    draw_texture_pro(texture, source, destination, Vector2(0, 0), 0.0, tint)


def draw_character(x, y, width, height, team, faint=False):
    """Draw a team-colored rectangle filling the width x height box at (x, y)
    (for a character whose picture is missing).

    faint draws it see-through (a just-respawned player blinks between the two).
    """
    box = Rectangle(x, y, width, height)
    alpha = 0.3 if faint else 1.0
    draw_rectangle_rec(box, color_alpha(TEAM_COLORS[team], alpha))
    draw_rectangle_lines_ex(box, OUTLINE_THICKNESS, color_alpha(TEAM_OUTLINE_COLORS[team], alpha))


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


def draw_level(world, platforms, decorations, flag_area, view_left=0, ground_strip=True, plates=()):
    """Draw the ground strip along the bottom, the decorations, the platforms
    (retracting walls included), the pressure plates and the flag.

    platforms and decorations are the ones to draw (in level coordinates),
    flag_area is the flag's (x, y, width, height) or None if there's no flag,
    and view_left is the level x at the left of the screen (runner levels
    scroll), so the ground covers whatever part of the level is on screen.
    ground_strip=False leaves the strip out: runner levels' ground comes in
    pieces (with gaps for pits) among the platforms instead. plates is a
    list of (plate, pressed).
    """
    if ground_strip:
        ground_top = world["height"] - world["ground_height"]
        left = int(view_left)
        draw_rectangle(left, ground_top, world["width"] + 1, world["ground_height"], GROUND_COLOR)
        draw_rectangle(left, ground_top, world["width"] + 1, 7, GROUND_TOP_COLOR)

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
    if height <= 0:
        return  # a retracting wall that's all the way down
    if platform.get("wall"):
        # Only the part above its bottom edge exists (core/level.py
        # wall_now), so it looks like it sinks into the platform under it.
        draw_rectangle(x, y, width, height, WALL_COLOR)
        draw_rectangle(x, y, width, min(5, height), WALL_TOP_COLOR)
        draw_rectangle_lines_ex(Rectangle(x, y, width, height), 2.0, WALL_OUTLINE_COLOR)
    elif platform.get("ground"):  # a piece of a runner level's ground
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


def draw_infinity(center_x, center_y, size, color):
    """An infinity sign (two loops side by side), size pixels wide. Drawn
    with shapes because the game's font has no infinity character."""
    thickness = max(2.0, size / 10)
    # The loops overlap by one line's thickness, so they join in the middle.
    radius = (size + thickness) / 4
    for side in (-1, 1):
        loop_x = center_x + side * (radius - thickness / 2)
        draw_ring(Vector2(loop_x, center_y), radius - thickness, radius, 0, 360, 36, color)


PROGRESS_BAR_COLOR = Color(255, 255, 255, 200)
PROGRESS_BAR_OUTLINE_COLOR = Color(70, 80, 100, 255)


def draw_progress_bar(center_x, top, bottom, progress_by_team):
    """A vertical bar from the start (bottom) to the flag (top), with each
    team's arrow beside it pointing in at the bar: blue on the left, red on
    the right.

    progress_by_team: team -> 0.0 (start) .. 1.0 (at the flag), or None for
    a team with nobody in the game (no arrow is drawn).
    """
    bar_width = 10
    bar = Rectangle(center_x - bar_width / 2, top, bar_width, bottom - top)
    draw_rectangle_rec(bar, PROGRESS_BAR_COLOR)
    draw_rectangle_lines_ex(bar, 2, PROGRESS_BAR_OUTLINE_COLOR)
    # A small flag above the bar marks the goal end.
    draw_flag(center_x - 4, top - 34, 22, 30)

    arrow_length = 22
    arrow_half_height = 11
    gap = 4  # between the arrow's tip and the bar
    for team, progress in progress_by_team.items():
        if progress is None:
            continue
        y = bottom - progress * (bottom - top)
        if team == TEAM_BLUE:
            tip_x = center_x - bar_width / 2 - gap  # on the left, pointing right
            base_x = tip_x - arrow_length
            # draw_triangle wants its corners counter-clockwise (as seen on screen).
            corners = (Vector2(base_x, y - arrow_half_height), Vector2(base_x, y + arrow_half_height),
                       Vector2(tip_x, y))
        else:
            tip_x = center_x + bar_width / 2 + gap  # on the right, pointing left
            base_x = tip_x + arrow_length
            corners = (Vector2(base_x, y + arrow_half_height), Vector2(base_x, y - arrow_half_height),
                       Vector2(tip_x, y))
        draw_triangle(*corners, TEAM_COLORS[team])
        draw_triangle_lines(*corners, TEAM_OUTLINE_COLORS[team])


def draw_runner_progress_bar(left, right, floor_y, floor_height, progress):
    """The runner level's progress bar: lying inside the middle floor (the
    floor_height-tall strip at floor_y) from left (start) to right (end of
    the course). Both teams are at the same point (they dodge the same
    obstacles), so blue's arrow sits above the bar pointing down at it and
    red's below pointing up, side by side."""
    center_y = floor_y + floor_height / 2
    bar_height = 8
    bar = Rectangle(left, center_y - bar_height / 2, right - left, bar_height)
    draw_rectangle_rec(bar, PROGRESS_BAR_COLOR)
    draw_rectangle_lines_ex(bar, 2, PROGRESS_BAR_OUTLINE_COLOR)
    draw_flag(right + 6, center_y - 22, 18, 26)  # the goal end

    x = left + progress * (right - left)
    half_width = 9
    gap = 2  # between an arrow's tip and the bar
    top_of_bar = center_y - bar_height / 2
    bottom_of_bar = center_y + bar_height / 2
    arrow_length = (floor_height - bar_height) / 2 - gap - 1  # fits inside the floor
    # draw_triangle wants its corners counter-clockwise (as seen on screen).
    blue = (Vector2(x - half_width, top_of_bar - gap - arrow_length), Vector2(x, top_of_bar - gap),
            Vector2(x + half_width, top_of_bar - gap - arrow_length))
    red = (Vector2(x + half_width, bottom_of_bar + gap + arrow_length), Vector2(x, bottom_of_bar + gap),
           Vector2(x - half_width, bottom_of_bar + gap + arrow_length))
    for team, corners in ((TEAM_BLUE, blue), (TEAM_RED, red)):
        draw_triangle(*corners, TEAM_COLORS[team])
        draw_triangle_lines(*corners, TEAM_OUTLINE_COLORS[team])


def draw_banner(title, subtitle, color, screen_width, screen_height):
    """A big message across the middle of the screen (e.g. "LEVEL COMPLETE!")."""
    height = 130
    top = screen_height / 2 - height / 2
    draw_rectangle(0, int(top), screen_width, height, Color(20, 20, 28, 230))
    draw_text_centered(title, screen_width / 2, top + 18, 56, color)
    draw_text_centered(subtitle, screen_width / 2, top + 86, 24, RAYWHITE)


def draw_own_marker(center_x, bottom_y, color):
    """A small triangle pointing down, its tip at (center_x, bottom_y): marks
    which character is ours."""
    half_width, height = 8, 11
    # draw_triangle wants its corners counter-clockwise (as seen on screen).
    corners = (Vector2(center_x - half_width, bottom_y - height), Vector2(center_x, bottom_y),
               Vector2(center_x + half_width, bottom_y - height))
    draw_triangle(*corners, color)
    draw_triangle_lines(*corners, TEXT_COLOR)


ESCAPE_DOT_COLOR = Color(255, 140, 0, 255)  # orange
ESCAPE_DOT_OUTLINE_COLOR = Color(120, 55, 0, 255)


def draw_escape_dots(center_x, center_y, count):
    """A row of count orange dots centered on (center_x, center_y): how many
    more SPACE presses a carried player needs to break free."""
    radius = 5
    spacing = 16  # between dot centers
    first_x = center_x - (count - 1) * spacing / 2
    for number in range(count):
        center = Vector2(first_x + number * spacing, center_y)
        draw_circle_v(center, radius + 1.5, ESCAPE_DOT_OUTLINE_COLOR)
        draw_circle_v(center, radius, ESCAPE_DOT_COLOR)


def draw_text_centered(text, center_x, y, font_size, color):
    """Draw text horizontally centered on center_x."""
    width = measure_text(text, font_size)
    draw_text(text, int(center_x - width / 2), int(y), font_size, color)


def draw_notice(text, screen_width, screen_height):
    """A short message in a dark box near the bottom of the screen."""
    font_size = 20
    padding = 10
    width = measure_text(text, font_size) + padding * 2
    x = (screen_width - width) / 2
    y = screen_height - 60
    draw_rectangle(int(x), int(y), int(width), font_size + padding * 2, Color(0, 0, 0, 190))
    draw_text(text, int(x + padding), int(y + padding), font_size, RAYWHITE)


def draw_stats_lines(lines, screen_height):
    """The F3 stats overlay: lines of small white text in a dark box at the
    bottom-left corner (out of the way of the HUD along the top)."""
    font_size = 18
    line_gap = 4
    padding = 8
    width = max(measure_text(line, font_size) for line in lines) + padding * 2
    height = len(lines) * (font_size + line_gap) - line_gap + padding * 2
    y = screen_height - height - 10
    draw_rectangle(10, int(y), int(width), int(height), Color(0, 0, 0, 200))
    for i, line in enumerate(lines):
        draw_text(line, 10 + padding, int(y + padding + i * (font_size + line_gap)), font_size, RAYWHITE)


def draw_disconnected_overlay(reason, screen_width, screen_height):
    """Dim the screen and explain that the connection to the server is gone."""
    draw_rectangle(0, 0, screen_width, screen_height, Color(0, 0, 0, 170))
    draw_text_centered(reason, screen_width / 2, screen_height / 2 - 30, 30, RAYWHITE)
    draw_text_centered("Press ENTER to go back to the title screen.",
                       screen_width / 2, screen_height / 2 + 15, 20, LIGHTGRAY)
