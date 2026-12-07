"""The Player entity.

The host's server owns the real Player objects and moves them with
entities.physics.step_player(). Clients keep copies built from the host's
roster and snapshots, and only draw them.
"""

from dataclasses import dataclass

TEAM_BLUE = "blue"
TEAM_RED = "red"
TEAMS = (TEAM_BLUE, TEAM_RED)


# The most characters a player's name can have (it's shown above their
# character, so it has to stay short enough to read in a crowd).
NAME_MAX_LENGTH = 10
# What a name can contain: every character the game's font can draw (plain
# letters, digits, spaces and symbols). Words aren't filtered.
NAME_CHARACTERS = "".join(chr(code) for code in range(32, 127))


def clean_name(name, player_id):
    """A name as it's used in the game: only characters the font can draw, at
    most NAME_MAX_LENGTH long, no spaces at the ends. An empty one (which the
    name box doesn't allow, but a modified client could send) becomes "Player N"."""
    name = "".join(character for character in str(name) if character in NAME_CHARACTERS)
    name = name[:NAME_MAX_LENGTH].strip()
    return name or f"Player {player_id}"


# What a player's sprite shows. The host picks one for every player every
# frame (choose_pose) and sends it in snapshots (as its index in POSES), so
# every screen shows the same thing; ui/animation.py turns it into a frame.
POSE_IDLE = "idle"              # standing still (also while being carried)
POSE_RUN = "run"                # moving on the ground
POSE_CARRY = "carry"            # holding something overhead, standing still or in the air
POSE_CARRY_WALK = "carry_walk"  # holding something overhead, moving on the ground
POSE_JUMP = "jump"              # in the air, going up
POSE_FALL = "fall"              # in the air, coming down
POSE_THROW = "throw"            # just threw something (for carry.throw_pose_seconds)
POSE_BALL = "ball"              # thrown: curled into a ball, spinning, until they land or hit something
POSE_CURLED = "curled"          # landed from a throw somewhere too low to stand up: still a ball, rolling
POSES = (POSE_IDLE, POSE_RUN, POSE_CARRY, POSE_CARRY_WALK, POSE_JUMP, POSE_FALL, POSE_THROW, POSE_BALL,
         POSE_CURLED)

# Moving slower than this (pixels per second, compared to what they stand
# on) counts as standing still, so a player easing to a stop doesn't keep
# running on the spot.
MOVING_SPEED = 20


def choose_pose(player):
    """The pose a player's sprite should show right now (host only: it
    needs vy, which clients don't get)."""
    if player.carried_by is not None:
        return POSE_IDLE
    if player.thrown:
        return POSE_BALL
    if player.curled:
        return POSE_CURLED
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


def other_team(team):
    return TEAM_RED if team == TEAM_BLUE else TEAM_BLUE


def hitbox_size(settings):
    """(width, height) of every player's hitbox, in screen pixels.

    Every character has the same size (settings.json -> player): the base
    width x height times scale. Changing scale alone makes players bigger or
    smaller while keeping their shape; the hitbox and the sprite change
    together. The sprite is drawn standing in this box, as big as fits
    without stretching (see ui/draw.py draw_sprite_in_box), so what you see
    is what collides.
    """
    player = settings["player"]
    return player["width"] * player["scale"], player["height"] * player["scale"]


def collision_box(player, settings):
    """(top, height) of the box this player collides with right now, as
    screen y values. The x and width are always the hitbox's.

    Usually it's just the hitbox (player.y, hitbox height). Two states change it:
    - Carrying something: the box also covers what's above their head, so
      they're two characters tall (a player held up) and the held thing
      can't go through a platform when they jump.
    - Thrown or curled up: they're a ball half as tall, centered where their
      body is, so a thrown player fits through gaps too low to walk through.
    player.y is always the top of the normal, standing hitbox, so the rest of
    the game doesn't need to know about either.
    """
    _, height = hitbox_size(settings)
    if player.thrown or player.curled:
        return player.y + height * BALL_TOP, height * BALL_HEIGHT
    if player.carrying is not None:
        # A held player is a whole hitbox tall; an item is as tall as its kind.
        return player.y - player.held_height, height + player.held_height
    return player.y, height


# A ball (thrown or curled up) is this share of the hitbox's height, and its
# top is this far down the hitbox: the middle half of the body.
BALL_HEIGHT = 0.5
BALL_TOP = (1 - BALL_HEIGHT) / 2


@dataclass
class Player:
    id: int
    team: str
    character: str | None = None  # None until the player picks a character
    name: str = ""  # typed in after picking a character; shown above them
    x: float = 0.0  # top-left corner of the hitbox
    y: float = 0.0
    is_host: bool = False
    facing: int = 1  # 1 = facing right, -1 = facing left
    # Goes up by 1 every time this player jumps (wrapping 255 -> 0). Sent in
    # snapshots; a screen plays the jump sound when it sees the number change.
    jump_count: int = 0
    # Lives left (settings.json "player.lives" to start). At 0 the player is
    # out: no longer in the level. Sent in snapshots for the HUD.
    lives: int = 0
    # While someone carries this player: how many more jump presses it
    # takes to break free (0 = not being carried). Sent in snapshots, so the
    # carried player's screen can say how many are left.
    escape_presses_left: int = 0
    # What the sprite shows (one of POSES; see choose_pose). Sent in snapshots.
    pose: str = POSE_IDLE

    # Server only: the keys this player is holding right now, and the sequence
    # number of the newest input packet (older, late ones are ignored).
    input_x: int = 0  # -1 left (A), 0, 1 right (D)
    input_y: int = 0  # -1 up (W), 0, 1 down (S); not used by the physics yet
    jump_held: bool = False  # space
    run_held: bool = False  # shift
    grab_held: bool = False  # L: pick up / carry (see entities/carry.py)
    last_input_seq: int = 0

    # Physics state (see entities/physics.py). The host's server owns it;
    # vx and on_ground are also sent to clients in snapshots (vx sets how
    # fast the run animation plays, see ui/animation.py).
    vx: float = 0.0  # pixels per second; positive is right
    on_ground: bool = False
    # Just respawned (server only): obstacles and enemies can't hurt them.
    invulnerable: bool = False
    # Just died and respawned, or protected: drawn blinking. Sent in
    # snapshots, so every screen can make them blink.
    blinking: bool = False
    # Server only from here down.
    vy: float = 0.0  # pixels per second; positive is down
    jump_rising: bool = False  # rising from a jump with jump still held (weak gravity)
    jump_was_held: bool = False  # jump_held last frame, to detect a fresh press
    jump_buffer_left: float = 0.0  # seconds a recent jump press stays usable (jump buffering)
    standing_on: int | None = None  # index of the platform the player is standing on, if any
    air_speed_cap: float = 0.0  # top speed while in the air, fixed at the moment of leaving the ground
    # The last platform the player stood on (None = the ground) and where on
    # it (how far their left edge was from the platform's left end, so it
    # still works if the platform moves), so respawning can put them back there.
    last_platform: int | None = None
    last_platform_offset: float = 0.0
    # How fast (px/s, + = right) the thing the player is standing on is moving:
    # a runner level's obstacles move left, everything else is still (0). In
    # the air it keeps the value from what they jumped or walked off.
    ground_vx: float = 0.0
    flying: bool = False  # the level editor's fly mode (moves freely, no gravity or collisions)
    invulnerable_left: float = 0.0  # seconds of respawn protection left (see GameServer)
    hit_flash_left: float = 0.0  # seconds of blinking left after dying (look only, no protection)
    # Carrying (entities/carry.py).
    grab_was_held: bool = False  # grab_held last frame, to detect a fresh press of L
    # What this player holds above their head: ("player", id), ("item", id) or None.
    carrying: tuple | None = None
    held_height: float = 0.0  # how tall what they're carrying is (set when they pick it up)
    carried_by: int | None = None  # id of the player holding this one, or None
    # Just thrown: flying through the air with no control until they land
    # or hit a wall or ceiling (entities/physics.py).
    thrown: bool = False
    # Landed (or hit something) after a throw in a gap too low to stand up
    # in: they can move again but stay a half-height ball until there's
    # room above them, then stand up on their own (entities/physics.py).
    curled: bool = False
    # Seconds left showing the throw pose after throwing something.
    throw_pose_left: float = 0.0

    @property
    def in_play(self):
        """True while this player is in the level: has picked a character and
        still has lives left."""
        return self.character is not None and self.lives > 0

    def to_roster_dict(self):
        """The fields sent over TCP in a roster message."""
        return {
            "id": self.id,
            "team": self.team,
            "character": self.character,
            "name": self.name,
            "is_host": self.is_host,
            "x": self.x,
            "y": self.y,
        }

    def apply_roster_dict(self, data):
        """Copy the fields from a roster message into this player.

        Positions are left alone: they come from the much more frequent UDP
        snapshots (see ClientSession._apply_roster for the one exception).
        """
        self.team = data["team"]
        self.character = data["character"]
        self.name = data.get("name", "")
        self.is_host = data["is_host"]

