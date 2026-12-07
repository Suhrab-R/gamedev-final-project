"""The Player entity.

The game world (core/world.py) owns the one Player and moves it with
entities.physics.step_player() every frame.
"""

from dataclasses import dataclass

# Every character comes in a blue and a red version (picked on the character
# select screen). Left over from the cut multiplayer plan, where they were
# the two teams' colors.
COLOR_BLUE = "blue"
COLOR_RED = "red"
COLORS = (COLOR_BLUE, COLOR_RED)


# What the player's sprite shows. The world picks one every frame
# (choose_pose); ui/animation.py turns it into a frame.
POSE_IDLE = "idle"              # standing still
POSE_RUN = "run"                # moving on the ground
POSE_CARRY = "carry"            # holding something overhead, standing still or in the air
POSE_CARRY_WALK = "carry_walk"  # holding something overhead, moving on the ground
POSE_JUMP = "jump"              # in the air, going up
POSE_FALL = "fall"              # in the air, coming down
POSE_THROW = "throw"            # just threw something (for carry.throw_pose_seconds)
POSES = (POSE_IDLE, POSE_RUN, POSE_CARRY, POSE_CARRY_WALK, POSE_JUMP, POSE_FALL, POSE_THROW)

# Moving slower than this (pixels per second, compared to what they stand
# on) counts as standing still, so a player easing to a stop doesn't keep
# running on the spot.
MOVING_SPEED = 20


def choose_pose(player):
    """The pose the player's sprite should show right now."""
    if player.throw_pose_left > 0:
        return POSE_THROW
    carrying = player.carrying is not None
    if not player.on_ground:
        if carrying:
            return POSE_CARRY
        return POSE_JUMP if player.vy < 0 else POSE_FALL
    moving = abs(player.vx - player.ground_vx) > MOVING_SPEED
    if carrying:
        return POSE_CARRY_WALK if moving else POSE_CARRY
    return POSE_RUN if moving else POSE_IDLE


def hitbox_size(settings):
    """(width, height) of the player's hitbox, in pixels.

    Every character has the same size (settings.json -> player): the base
    width x height times scale. Changing scale alone makes the player bigger
    or smaller while keeping their shape; the hitbox and the sprite change
    together. The sprite is drawn standing in this box, as big as fits
    without stretching (see ui/draw.py draw_character_frame), so what you see
    is what collides.
    """
    player = settings["player"]
    return player["width"] * player["scale"], player["height"] * player["scale"]


def collision_box(player, settings):
    """(top, height) of the box the player collides with right now, as world
    y values. The x and width are always the hitbox's.

    Usually it's just the hitbox (player.y, hitbox height). While carrying
    something, the box also covers what's above their head, so the held
    thing can't go through a platform when they jump. player.y is always the
    top of the normal hitbox, so the rest of the game doesn't need to know.
    """
    _, height = hitbox_size(settings)
    if player.carrying is not None:
        return player.y - player.held_height, height + player.held_height
    return player.y, height


@dataclass
class Player:
    character: str  # a character id from data/characters.json
    color: str = COLOR_BLUE  # which version of the character's sprites (COLORS)
    x: float = 0.0  # top-left corner of the hitbox
    y: float = 0.0
    facing: int = 1  # 1 = facing right, -1 = facing left
    # Goes up by 1 every time the player jumps; the world (core/world.py)
    # turns a change into a jump sound.
    jump_count: int = 0
    pose: str = POSE_IDLE  # what the sprite shows (see choose_pose)

    # The keys the player is holding right now (states/playing.py sets them).
    input_x: int = 0  # -1 left (A), 0, 1 right (D)
    input_y: int = 0  # -1 up (W), 0, 1 down (S): picks the throw (entities/carry.py)
    jump_held: bool = False  # space
    run_held: bool = False  # shift
    grab_held: bool = False  # L: pick up / carry / throw (see entities/carry.py)

    # Physics state (see entities/physics.py).
    vx: float = 0.0  # pixels per second; positive is right
    vy: float = 0.0  # pixels per second; positive is down
    on_ground: bool = False
    jump_rising: bool = False  # rising from a jump with jump still held (weak gravity)
    jump_was_held: bool = False  # jump_held last frame, to detect a fresh press
    jump_buffer_left: float = 0.0  # seconds a recent jump press stays usable (jump buffering)
    standing_on: int | None = None  # index of the platform the player is standing on, if any
    air_speed_cap: float = 0.0  # top speed while in the air, fixed at the moment of leaving the ground
    # How fast (px/s, + = right) the world under the player is moving: in the
    # scroller section everything slides left, everywhere else it's 0.
    ground_vx: float = 0.0
    flying: bool = False  # the level editor's fly mode (moves freely, no gravity or collisions)

    # Carrying (entities/carry.py).
    grab_was_held: bool = False  # grab_held last frame, to detect a fresh press of L
    carrying: int | None = None  # id of the item held above their head, or None
    held_height: float = 0.0  # how tall what they're carrying is (set when they pick it up)
    # Seconds left showing the throw pose after throwing something.
    throw_pose_left: float = 0.0
