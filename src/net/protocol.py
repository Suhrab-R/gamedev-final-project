"""The message formats shared by the host and the clients.

Two channels are used:

TCP (reliable, ordered) for things that must arrive, sent as one JSON
object per line ("newline-delimited JSON"):

  client -> host
    choose_character   {"character": "<character id>", "name": "<the player's name>"}

  host -> client
    welcome            {"id", "team", "token", "udp_port"}   sent once on join
    roster             {"players": [{"id", "team", "character", "name", "is_host", "x", "y"}, ...]}
                       sent whenever someone joins, leaves or picks a character
    level              {"level": {"platforms", "enemies", "flag"}, "lobby"}   (core/level.py)
                       sent on join and whenever the host changes the level;
                       lobby is true while everyone waits for the host to start
    level_complete     {"player", "team", "seconds", "next"}   a player reached the flag;
                       after that many seconds everyone goes on to the next level
                       (next true) or back to the start of this one (next false)

UDP (fast, may lose or reorder packets) for data sent every frame, packed as
compact binary with the struct module:

  client -> host   input      the keys the player is holding (direction, jump, run, grab)
  host -> client   snapshot   the cameras, every player's position, facing, jump count, speed, on-ground flag,
                              lives, escape presses left and pose, every enemy's position, AI state, kind, direction,
                              and every item's position and kind, how far into the level
                              it is (where the moving platforms are), how far up each
                              retracting wall is and which pressure plates are pressed

A lost UDP packet is simply replaced by the next one a frame later, so
nothing ever stalls waiting for a resend (which is what TCP would do).

"connected" / "disconnected" are local-only events that the networking
threads put in a queue; they are never sent over the network.
"""

import json
import socket
import struct

# ----------------------------------------------------------------------
# TCP messages (JSON)
# ----------------------------------------------------------------------

WELCOME = "welcome"
ROSTER = "roster"
CHOOSE_CHARACTER = "choose_character"
LEVEL = "level"
LEVEL_COMPLETE = "level_complete"
CONNECTED = "connected"
DISCONNECTED = "disconnected"


def encode(message):
    """Turn a message dict into the bytes sent over the TCP socket."""
    return (json.dumps(message, separators=(",", ":")) + "\n").encode("utf-8")


class MessageReader:
    """Rebuilds messages from a TCP byte stream.

    TCP does not keep message boundaries: one recv() can return half a
    message or several at once. Bytes are buffered until a full line
    (one complete message) has arrived.
    """

    def __init__(self):
        self._buffer = b""

    def feed(self, data):
        """Add received bytes and return every complete message in them."""
        self._buffer += data
        messages = []
        while b"\n" in self._buffer:
            line, self._buffer = self._buffer.split(b"\n", 1)
            if not line.strip():
                continue
            try:
                messages.append(json.loads(line))
            except (json.JSONDecodeError, UnicodeDecodeError):
                pass  # ignore a malformed message instead of crashing
        return messages


# ----------------------------------------------------------------------
# UDP packets (binary)
# ----------------------------------------------------------------------

# The first byte of every UDP packet says what kind it is.
PACKET_INPUT = 1
PACKET_SNAPSHOT = 2
# A client's ping (for the F3 overlay, net/stats.py): the host sends the same
# packet straight back, and the time it took to return is the ping.
PACKET_PING = 3

# struct format codes: "<" little-endian with no padding, B = uint8,
# H = uint16, h = int16, I = uint32, b = int8, f = float32, ? = bool.
INPUT_PACKET = struct.Struct("<BIIbbB")  # packet type, player's token, sequence number, input x, input y, buttons
PING_PACKET = struct.Struct("<BId")  # packet type, player's token, the client's clock when it was sent (seconds)
# packet type, frame number, player count, enemy count, item count, then the cameras: how
# far a runner level's course has scrolled past the (still) screen,
# and each team's camera height (world y at the top of their screen), blue
# then red. Then the level's moving parts: the level time (seconds; every
# screen works out where the moving platforms are from it, see
# core/level.py moving_platform_at), the wall count and the plate count.
SNAPSHOT_HEADER = struct.Struct("<BIBBBffffBB")
# player id, x, y, facing (1 or -1), jump count, horizontal speed (whole
# pixels per second), on the ground, blinking (just died, or protected; drawn
# blinking), lives left, jump presses left to break free while carried (0 =
# not carried), pose (what the sprite shows: its index in
# entities.player.POSES). The speed sets how fast the run animation plays.
SNAPSHOT_PLAYER = struct.Struct("<HffbBh??BBB")
# enemy id, x, y, AI state (its index in entities.enemy.STATES), kind (its
# index in core.level.ENEMY_KINDS), direction it walks (1 right, -1 left; the
# sprite faces that way).
SNAPSHOT_ENEMY = struct.Struct("<HffBBb")
# item id, x, y, kind (its index in core.level.ITEM_KINDS).
SNAPSHOT_ITEM = struct.Struct("<HffB")
# how far up a retracting wall is: 0 (all the way down) to 255 (all the way up).
SNAPSHOT_WALL = struct.Struct("<B")
# whether a pressure plate is pressed.
SNAPSHOT_PLATE = struct.Struct("<?")

# Bits of the input packet's buttons byte (several can be set at once).
BUTTON_JUMP = 1
BUTTON_RUN = 2
BUTTON_GRAB = 4  # L: pick up / carry (entities/carry.py)

# Big enough for any packet we send (20 players is about 200 bytes).
MAX_PACKET_SIZE = 2048


def pack_input(token, sequence, input_x, input_y, jump_held, run_held, grab_held):
    buttons = 0
    if jump_held:
        buttons |= BUTTON_JUMP
    if run_held:
        buttons |= BUTTON_RUN
    if grab_held:
        buttons |= BUTTON_GRAB
    return INPUT_PACKET.pack(PACKET_INPUT, token, sequence, input_x, input_y, buttons)


def unpack_input(data):
    """Return (token, sequence, input_x, input_y, jump_held, run_held, grab_held), or None if malformed."""
    try:
        _, token, sequence, input_x, input_y, buttons = INPUT_PACKET.unpack(data)
    except struct.error:
        return None
    return (token, sequence, input_x, input_y, bool(buttons & BUTTON_JUMP), bool(buttons & BUTTON_RUN),
            bool(buttons & BUTTON_GRAB))


def pack_ping(token, sent_time):
    return PING_PACKET.pack(PACKET_PING, token, sent_time)


def unpack_ping(data):
    """Return (token, sent_time), or None if malformed."""
    try:
        _, token, sent_time = PING_PACKET.unpack(data)
    except struct.error:
        return None
    return token, sent_time


def pack_snapshot(frame, cameras, players, enemies, items, mechanisms):
    """cameras: (camera x, blue camera y, red camera y).
    players: list of (player_id, x, y, facing, jump_count, vx, on_ground, blinking, lives, escape_presses_left,
                      pose_index).
    enemies: list of (enemy_id, x, y, state_index, kind_index, direction).
    items: list of (item_id, x, y, kind_index).
    mechanisms: (level time, [how far up each wall is, 0 to 1], [whether each plate is pressed]).
    All players come first, then all enemies, all items, all walls and all plates."""
    level_time, wall_raised, plates_pressed = mechanisms
    data = SNAPSHOT_HEADER.pack(PACKET_SNAPSHOT, frame, len(players), len(enemies), len(items), *cameras,
                                level_time, len(wall_raised), len(plates_pressed))
    for player in players:
        data += SNAPSHOT_PLAYER.pack(*player)
    for enemy in enemies:
        data += SNAPSHOT_ENEMY.pack(*enemy)
    for item in items:
        data += SNAPSHOT_ITEM.pack(*item)
    for raised in wall_raised:
        data += SNAPSHOT_WALL.pack(round(min(max(raised, 0.0), 1.0) * 255))
    for pressed in plates_pressed:
        data += SNAPSHOT_PLATE.pack(pressed)
    return data


def unpack_snapshot(data):
    """Return (frame, cameras, players, enemies, items, mechanisms), or None if the packet is malformed."""
    try:
        (_, frame, player_count, enemy_count, item_count, scroll_x, blue_camera, red_camera,
         level_time, wall_count, plate_count) = SNAPSHOT_HEADER.unpack_from(data, 0)
        offset = SNAPSHOT_HEADER.size
        players = []
        for _ in range(player_count):
            players.append(SNAPSHOT_PLAYER.unpack_from(data, offset))
            offset += SNAPSHOT_PLAYER.size
        enemies = []
        for _ in range(enemy_count):
            enemies.append(SNAPSHOT_ENEMY.unpack_from(data, offset))
            offset += SNAPSHOT_ENEMY.size
        items = []
        for _ in range(item_count):
            items.append(SNAPSHOT_ITEM.unpack_from(data, offset))
            offset += SNAPSHOT_ITEM.size
        wall_raised = []
        for _ in range(wall_count):
            wall_raised.append(SNAPSHOT_WALL.unpack_from(data, offset)[0] / 255)
            offset += SNAPSHOT_WALL.size
        plates_pressed = []
        for _ in range(plate_count):
            plates_pressed.append(SNAPSHOT_PLATE.unpack_from(data, offset)[0])
            offset += SNAPSHOT_PLATE.size
    except struct.error:
        return None
    return (frame, (scroll_x, blue_camera, red_camera), players, enemies, items,
            (level_time, wall_raised, plates_pressed))


def make_udp_socket(port=0):
    """Create a non-blocking UDP socket bound to port (0 = any free port)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("", port))
    sock.setblocking(False)
    # Windows quirk: if a packet we sent earlier hit a closed port, the next
    # recvfrom() raises ConnectionResetError. Turn that behaviour off.
    if hasattr(socket, "SIO_UDP_CONNRESET"):
        sock.ioctl(socket.SIO_UDP_CONNRESET, False)
    return sock
