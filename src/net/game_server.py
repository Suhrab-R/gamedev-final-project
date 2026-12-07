"""The game server, which runs inside the host's game (a "listen server").

There is no separate server program: the host's Game calls step() once per
frame. The server owns the real Player objects. Every frame it moves each
player using the keys they are holding, then sends every player's position
to every client over UDP. Who is on which team, which character they picked
and who is host is sent over TCP as a "roster" whenever it changes.

The host's own player lives here too; its keys come straight from the host's
keyboard (set_input) instead of over the network, and the host's screen draws
these Player objects directly.

Team rule: a new player joins the smaller team. When the teams are even, the
host gets a random team and after that teams alternate (blue, red, blue, ...
or red, blue, red, ...).

The server also owns the level (core/level.py): it sends it to every client
over TCP when they join and whenever it changes (set_level), and it runs
the enemies' AI (entities/enemy.py) every frame after moving the players;
their positions, AI states and kinds go out in the same snapshots. A
player who lands on an enemy from above stomps it, like in Mario: the enemy
is gone until the level starts over, and the player bounces off it (higher
while holding jump). If an enemy touches a player any other way, that
player dies: they lose a life and respawn (see "Respawning" below). If a player reaches the flag, everyone is
told "level complete", and a few seconds later the level is finished:
HostSession then takes everyone to the next level (or, after the last
level, the game goes back to the start of it).

Cameras: each team has its own camera, which only moves up and down (the
level is a vertical climb). It rises to keep the team's highest player in
view and never scrolls back down, so a team that climbs ahead doesn't drag
the other team's view up with it. A player who falls below their team's
camera dies. The cameras' heights go out in every snapshot; each screen
draws with its own team's camera.

Respawning (climb levels): a player who died (fell out of their team's view
or touched an enemy) comes back next to their lowest teammate who is
standing on something, on the same platform, so they rejoin the team. If
they were already lower than everyone (their last platform is the lowest),
or no teammate is standing anywhere in view, they go back to the last
platform they stood on instead.

Runner levels (level 2) work differently: the screen stays still and the
course scrolls past it (scroll_x), so the obstacles slide in from the right,
speeding up along the course. Players walk freely between the screen's edges
and the top of the screen is a ceiling. Standing on an obstacle carries you
along with it. With the level's "world_moves" on, the ground moves too:
everyone is carried left with the whole world and moves compared to it
(see step_player's move_with_ground), and the left edge pushes you along. An obstacle can push a player past the left edge; once it has
pushed them more than halfway off, they drop back in a quarter of the way
across the screen. Enemies aren't used in runner levels.

Lives: every player starts with the level's "lives" (settings.json
player.lives if the level doesn't say). Dying (falling below the camera,
touching an enemy, falling down a pit, being knocked off the screen) costs a
life; at 0 the player is out of the level. If everyone is out, the level
starts over with full lives. A level with "lives": "infinite" never takes
any (level 1).

Moving parts (core/level.py): moving platforms glide back and forth as a
function of level_time (seconds into the level), and carry whoever stands
on them. Pressure plates are pressed by any player or item standing on
them, and every retracting wall linked to a pressed plate sinks into the
floor (at mechanisms.wall_speed) and rises again once none of its plates is
pressed (not while something is in its way). level_time, how far up each
wall is and which plates are pressed go out in every snapshot.

The lobby: the game starts in a waiting lobby (in_lobby, a level like any
other, data/lobby.json) where players practice moving while everyone joins.
There, falling doesn't cost a life, and enemies and the flag don't reset
anyone. When the host starts the game, start_level() takes everyone to the
first level.

After every respawn a player blinks on every screen for
player.hit_flash_seconds, so everyone sees they died (it doesn't protect
them). Respawning can also make a player invulnerable for
player.respawn_invulnerable_seconds (0 = off): enemies can't touch them, in
runner levels they pass through obstacles (but still land on the floors),
and they blink while it lasts.

Carrying (entities/carry.py): players pick up, carry and throw each other
and the level's items with L. The server runs it every frame right after
the players move. A carried player isn't moved by the physics (they ride on
their holder's head), and respawning, running out of lives or leaving ends
any carrying that player was part of. Items (entities/item.py) come from
the level file; the server moves the ones nobody holds. In a runner level an
item waits at its spot on the course until it scrolls onto the screen, and
is gone for good (until the level starts over) once it falls down a pit or
drifts off the left edge.
"""

import queue
import random
import socket
import threading

from core.level import (
    ENEMY_KINDS, INFINITE, ITEM_KINDS, RUNNER, VIEW_MARGIN, all_platforms, flag_rect, platforms_at,
    platforms_in_view, rects_overlap, split_end_x, wall_now,
)
from entities.carry import ITEM, drop_everything, update_carrying
from entities.enemy import STATES, Enemy, EnemyBrain
from entities.item import Item, item_size
from entities.physics import overlaps_solid, step_item, step_player
from entities.player import (POSES, TEAM_BLUE, TEAM_RED, TEAMS, Player, choose_pose, clean_name, collision_box,
                             hitbox_size, other_team)
from net import protocol
from net.stats import RateCounter
from net.server_connection import ClientConnection

# The longest step the simulation takes in one frame (seconds). If the host's
# game hitches, players move a bit less that frame instead of teleporting
# (or falling through the ground).
MAX_STEP_DT = 0.1

# A player stomps an enemy if, before this frame's move, their feet were no
# lower than this many pixels below the enemy's top (a little leeway, so
# landing right on its top edge still counts).
STOMP_LEEWAY = 4

# How long the "level complete" banner shows before everyone goes back to the start.
LEVEL_COMPLETE_SECONDS = 3.0

# The camera keeps the team's highest player at least this far down from the
# top of the screen (a fraction of the screen height), so you can see what's
# above you.
CAMERA_LEAD = 0.35
# How quickly a camera catches up with where it should be: it covers this
# fraction of the remaining distance per second (more = snappier).
CAMERA_CATCH_UP = 8.0

# In a runner level, a player pushed this far off the left edge (a fraction
# of their width) is out, and comes back this far across the screen (a
# fraction of its width), dropping in from this many blocks above their floor.
RUNNER_KNOCKED_OUT = 0.5
RUNNER_RESPAWN_X = 0.25
RUNNER_RESPAWN_DROP_BLOCKS = 2

# Respawning next to a teammate: this many pixels between the two of them.
RESPAWN_GAP = 4
# Respawning on a platform with an enemy on it: if the enemy is closer than
# this many blocks, the player goes to the far end of the platform instead.
RESPAWN_ENEMY_CLEARANCE_BLOCKS = 2

# A player's or item's bottom within this many pixels of a pressure plate's
# top presses it (if it's over the plate and standing on something).
PLATE_REACH = 2


def get_lan_ip():
    """Best guess at this computer's LAN address, for players to type in."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # Connecting a UDP socket sends nothing; it only makes the OS pick
        # the network interface it would use, which tells us our address.
        probe.connect(("8.8.8.8", 80))
        return probe.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        probe.close()


class GameServer:
    def __init__(self, settings, characters, level, port, in_lobby=False):
        self.port = port
        # True while level is the waiting lobby (see the top of this file).
        self.in_lobby = in_lobby
        self.settings = settings
        self.valid_characters = {character["id"] for character in characters}
        # The player hitbox size last frame, to notice it changing (see _follow_player_size).
        self._hitbox_size = None

        # TCP messages from all client threads land here; only the game loop reads it.
        self.inbox = queue.Queue()
        self.listener = None  # TCP socket new clients connect to
        self.udp = None  # UDP socket for inputs and snapshots
        self.frame = 0  # number of steps so far; stamped on snapshots
        # For the F3 overlay (net/stats.py): input packets arriving from each
        # client (player id -> RateCounter), and what the snapshots cost to send.
        self.input_rates = {}
        self.snapshot_size = 0  # bytes in the last snapshot
        self.bytes_sent = RateCounter()  # counts bytes, not packets: per_second = bytes per second

        self.players = {}  # player id -> Player (including the host's own player)
        self.connections = {}  # player id -> ClientConnection (remote players only)
        self.join_order = []  # player ids, oldest first
        self.player_id_by_token = {}  # UDP token -> player id
        self._next_id = 1

        self.level = None  # platforms, enemies and flag (core/level.py); set below
        self.enemies = {}  # enemy id -> Enemy
        self.enemy_brains = []  # one EnemyBrain (AI state machine) per enemy
        self.items = {}  # item id -> Item (things players can pick up and throw)
        # Who reached the flag (a Player) and how long until everyone goes
        # back to the start; None / 0 while the level is being played.
        self.completed_by = None
        self.complete_time_left = 0.0
        # Set by HostSession: whether another level follows this one.
        self.has_next_level = False
        # Becomes True when a level with a next level is finished (someone
        # reached the flag and the banner is over); HostSession then starts
        # the next level and sets it back to False.
        self.level_finished = False
        # Team -> the world y at the top of that team's screen. 0 = looking at
        # the bottom of the level; it goes negative as the camera rises.
        self.camera_y = {team: 0.0 for team in TEAMS}
        # Runner levels: how far the course has scrolled past the screen (an
        # obstacle at course x is on screen at x - scroll_x). The level
        # editor pauses the scrolling while it's open.
        self.scroll_x = 0.0
        self.scroll_paused = False
        # The level's moving parts (see the top of this file): seconds into
        # the level, how far up each retracting wall is (0 to 1) and whether
        # each pressure plate is pressed. set_level fills them in.
        self.level_time = 0.0
        self.wall_raised = []
        self.plates_pressed = []
        self.set_level(level)

    # ------------------------------------------------------------------
    # Starting, stepping and stopping (called by HostSession)
    # ------------------------------------------------------------------

    def start(self):
        """Open the network sockets. Raises OSError if the port is already in use."""
        # TCP and UDP both use the same port number (they don't clash).
        self.listener = socket.create_server(("", self.port))
        try:
            self.udp = protocol.make_udp_socket(self.port)
        except OSError:
            self.listener.close()
            raise
        threading.Thread(target=self._accept_loop, daemon=True).start()
        print(f"Hosting. Players join with the address  {get_lan_ip()}:{self.port}")

    def step(self, dt):
        """Run the server for one frame: read the network, move everyone, send positions."""
        dt = min(dt, MAX_STEP_DT)
        self._process_inbox()
        self._receive_inputs()
        self._update(dt)
        self._send_snapshots()
        self.frame += 1

    def stop(self):
        """Close everything. Clients see this as the host leaving."""
        for connection in self.connections.values():
            connection.close()
        if self.listener is not None:
            self.listener.close()
        if self.udp is not None:
            self.udp.close()

    # ------------------------------------------------------------------
    # The host's own player
    # ------------------------------------------------------------------

    def add_local_player(self):
        """Create the host's player. Returns it."""
        player = self._create_player()
        player.is_host = True
        self._broadcast_roster()
        print(f"Host is player {player.id}, team {player.team}.")
        return player

    def set_input(self, player_id, input_x, input_y, jump_held, run_held, grab_held):
        """Set the keys a player is holding (used for the host's own player)."""
        player = self.players.get(player_id)
        if player is not None:
            apply_input(player, input_x, input_y, jump_held, run_held, grab_held)

    def choose_character(self, player_id, character_id, name):
        """Give a player their character and name, and put them in the game."""
        player = self.players.get(player_id)
        if player is None or character_id not in self.valid_characters or player.character is not None:
            return  # unknown player or character, or already chosen
        player.character = character_id
        player.name = clean_name(name, player.id)
        player.lives = self._starting_lives()
        # The next free spot on the team's side: one per teammate already in the game.
        teammates_in_game = sum(1 for other in self.players.values()
                                if other is not player and other.team == player.team
                                and other.character is not None)
        player.x, player.y = self._spawn_position(player, teammates_in_game)
        player.vx = player.vy = 0.0
        self._broadcast_roster()
        print(f"Player {player.id} ({player.name}) chose {character_id}.")

    def set_level(self, level):
        """Use a new level: remake its enemies and items and send it to every client.

        Players stay where they are, so the level can be changed while
        playing (the host's level editor uses this). Items go back to their
        starting spots.
        """
        self.level = level
        self._reset_mechanisms()
        self.enemies.clear()
        self.enemy_brains.clear()
        self._create_enemies(level["enemies"])
        self._create_items()
        data = protocol.encode(self._level_message())
        for connection in self.connections.values():
            connection.send_encoded(data)

    def start_level(self, level):
        """Leave the lobby (or the last level) and start level from the
        beginning: everyone back at their spawn point with full lives."""
        self.in_lobby = False  # before set_level, which tells the clients
        self.completed_by = None
        self.complete_time_left = 0.0
        self.set_level(level)
        self._reset_to_start()
        print(f"Starting a {level['mode']} level.")

    def _level_message(self):
        """The TCP message that gives a client the level, and whether it's the lobby."""
        return {"type": protocol.LEVEL, "level": self.level, "lobby": self.in_lobby}

    def place_player(self, player_id, x, y):
        """Put a player at (x, y), standing still (the level editor's "place me").
        Their team's camera jumps there too, so they don't land below it."""
        player = self.players.get(player_id)
        if player is None:
            return
        drop_everything(player, self.players, self.items)
        player.x, player.y = x, y
        _stop(player)
        if self.level["mode"] != RUNNER:  # a runner level's camera never moves
            self.camera_y[player.team] = self._camera_target(player.y)

    def set_scroll(self, x):
        """Scroll a runner level's course to x (the level editor uses this)."""
        self.scroll_x = min(max(x, 0.0), self._scroll_end())

    def set_flying(self, player_id, flying):
        """Turn the level editor's fly mode on or off for one player."""
        player = self.players.get(player_id)
        if player is not None:
            drop_everything(player, self.players, self.items)
            player.flying = flying
            _stop(player)

    # ------------------------------------------------------------------
    # One frame of the server
    # ------------------------------------------------------------------

    def _accept_loop(self):
        """Background thread: accept new clients and hand them to the game loop."""
        while True:
            try:
                sock, address = self.listener.accept()
            except OSError:
                return  # listener was closed
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            connection = ClientConnection(sock, address, self.inbox)
            # Queue the "connected" event before starting the reader thread so it
            # is always processed before any message from this client.
            self.inbox.put((connection, {"type": protocol.CONNECTED}))
            connection.start()

    def _process_inbox(self):
        """Handle every TCP message that arrived since the last frame."""
        while True:
            try:
                connection, message = self.inbox.get_nowait()
            except queue.Empty:
                return

            kind = message.get("type")
            if kind == protocol.CONNECTED:
                self._add_remote_player(connection)
            elif kind == protocol.DISCONNECTED:
                self._remove_remote_player(connection.id)
            elif kind == protocol.CHOOSE_CHARACTER:
                self.choose_character(connection.id, message.get("character"), message.get("name", ""))

    def _receive_inputs(self):
        """Read every UDP input packet waiting and remember each player's held keys."""
        while True:
            try:
                data, address = self.udp.recvfrom(protocol.MAX_PACKET_SIZE)
            except BlockingIOError:
                return  # nothing left to read
            except OSError:
                continue  # a bad packet; skip it

            if data and data[0] == protocol.PACKET_PING:
                # A client measuring its ping: send the packet straight back.
                ping = protocol.unpack_ping(data)
                if ping is not None and ping[0] in self.player_id_by_token:
                    try:
                        self.udp.sendto(data, address)
                    except OSError:
                        pass
                continue
            if not data or data[0] != protocol.PACKET_INPUT:
                continue
            unpacked = protocol.unpack_input(data)
            if unpacked is None:
                continue
            token, sequence, input_x, input_y, jump_held, run_held, grab_held = unpacked

            # The token tells us which player sent this packet.
            player_id = self.player_id_by_token.get(token)
            if player_id is None:
                continue
            self.connections[player_id].udp_address = address  # where to send snapshots
            if player_id not in self.input_rates:
                self.input_rates[player_id] = RateCounter()
            self.input_rates[player_id].add()

            # UDP can deliver packets out of order. Only a newer packet than the
            # last one we used can change the held keys.
            player = self.players[player_id]
            if sequence > player.last_input_seq:
                player.last_input_seq = sequence
                apply_input(player, input_x, input_y, jump_held, run_held, grab_held)

    def _update_poses(self, dt):
        """Pick what every player's sprite shows this frame (see
        entities/player.py choose_pose), now that everything has moved."""
        for player in self.players.values():
            player.throw_pose_left = max(0.0, player.throw_pose_left - dt)
            player.pose = choose_pose(player)

    def _follow_player_size(self):
        """If the player size changed (player.scale + F5), keep every player's
        feet where they were and grow/shrink them around their middle.
        Positions are the hitbox's top-left corner, so without this a taller
        hitbox would push the feet below the platform (and through one-way
        platforms)."""
        width, height = hitbox_size(self.settings)
        if self._hitbox_size is not None and (width, height) != self._hitbox_size:
            old_width, old_height = self._hitbox_size
            for player in self.players.values():
                player.x += (old_width - width) / 2
                player.y += old_height - height
        self._hitbox_size = (width, height)

    def _update(self, dt):
        """Run every in-game player's physics with the keys they are holding,
        then carrying and the items, then let every enemy's AI react to where
        the players now are."""
        self._follow_player_size()
        runner = self.level["mode"] == RUNNER
        world_moves = runner and self.level["world_moves"]
        ceiling_y = None
        obstacle_speed = 0.0
        if runner:
            scrolled = self._scroll(dt)
            ceiling_y = 0.0  # the top of the screen
            obstacle_speed = scrolled / dt if dt > 0 else 0.0
            for player in self.players.values():
                self._set_ground_speed(player, world_moves, obstacle_speed, player.flying)
            for item in self.items.values():
                if not item.waiting:
                    self._set_ground_speed(item, world_moves, obstacle_speed)
        # Moving platforms, pressure plates and retracting walls, then every
        # platform where it is now.
        self._update_mechanisms(dt)
        platforms_now = self.platforms_now()
        # Each team only collides with the platforms in (or near) its own view:
        # its camera in a climb level, the one shared screen in a runner level.
        world = self.settings["world"]
        platforms_by_team = {}
        floors_only_by_team = {}
        for team in TEAMS:
            view_top = self.camera_y[team]
            platforms = platforms_in_view(platforms_now, self.scroll_x, view_top, world["width"], world["height"])
            platforms_by_team[team] = platforms
            # Runner levels: what an invulnerable player collides with, i.e.
            # only the floors (the middle floor comes after the obstacles).
            floors_only_by_team[team] = platforms
            if runner:
                obstacle_count = len(self.level["platforms"])
                floors_only_by_team[team] = [None] * obstacle_count + platforms[obstacle_count:]
        # The level can change some movement values for itself (its "physics"),
        # on top of settings.json. Rebuilt every frame so F5 still works.
        physics_settings = self.settings
        if self.level["physics"]:
            physics_settings = dict(self.settings, physics=dict(self.settings["physics"], **self.level["physics"]))
        # Where each moving player's feet were before they move, to tell a
        # stomp (coming down onto an enemy from above) from walking into it.
        feet_before = {}
        for player in self.players.values():
            if not player.in_play:
                continue  # still on the character select screen, or out of lives
            # The blink after dying counts down even while being carried.
            player.hit_flash_left = max(0.0, player.hit_flash_left - dt)
            player.blinking = player.invulnerable or player.hit_flash_left > 0
            if player.carried_by is not None:
                continue  # riding on someone's head (update_carrying puts them there)
            box_top, box_height = collision_box(player, self.settings)
            feet_before[player.id] = box_top + box_height
            player.invulnerable_left = max(0.0, player.invulnerable_left - dt)
            player.invulnerable = player.invulnerable_left > 0
            if player.invulnerable:
                solids = floors_only_by_team[player.team]
            else:
                solids = platforms_by_team[player.team]
            step_player(player, dt, physics_settings, solids, ceiling_y=ceiling_y, flat_floor=not runner,
                        move_with_ground=world_moves)
            if player.standing_on is not None:
                player.last_platform = player.standing_on
                # Where on it they stood (from its left end; both are in screen x here).
                player.last_platform_offset = player.x - solids[player.standing_on]["x"]
            elif player.on_ground:
                player.last_platform = None  # on the ground
        # Picking up, carrying and throwing (entities/carry.py), now that
        # everyone has moved, then the items nobody is holding.
        update_carrying(self.players, self.items, self.settings, platforms_by_team)
        self._update_items(dt, physics_settings, runner, world_moves, ceiling_y, obstacle_speed,
                           platforms_by_team[TEAM_BLUE], platforms_now)
        if runner:
            self._respawn_knocked_out_players()
        else:
            self._update_cameras(dt)
            self._respawn_players_below_camera()
        self._restart_if_everyone_is_out()
        for brain in self.enemy_brains:
            brain.update(dt)
        self._stomp_enemies(feet_before, physics_settings)
        self._update_poses(dt)

        if self.in_lobby:
            return  # just practice: enemies and the flag don't send anyone back

        if self.completed_by is not None:
            # Someone reached the flag: wait for the banner, then go on to
            # the next level, or start over if this is the last one.
            # (Enemies can't send anyone back during this time.)
            self.complete_time_left -= dt
            if self.complete_time_left <= 0:
                self.completed_by = None
                if self.has_next_level:
                    self.level_finished = True  # HostSession starts the next level
                else:
                    self._reset_to_start()
            return

        # An enemy touching a player (other than a stomp, above): that player dies.
        for brain in self.enemy_brains:
            caught = brain.touching_player()
            if caught is not None:
                print(f"Player {caught.id} touched enemy {brain.enemy.id}.")
                if self._lose_life(caught):
                    self._respawn_with_team(caught)

        winner = self._player_at_flag()
        if winner is not None:
            print(f"Player {winner.id} reached the flag: level complete.")
            self.completed_by = winner
            self.complete_time_left = LEVEL_COMPLETE_SECONDS
            data = protocol.encode({"type": protocol.LEVEL_COMPLETE, "player": winner.id,
                                    "team": winner.team, "seconds": LEVEL_COMPLETE_SECONDS,
                                    "next": self.has_next_level})
            for connection in self.connections.values():
                connection.send_encoded(data)

    def _set_ground_speed(self, body, world_moves, obstacle_speed, flying=False):
        """Runner levels: tell the physics how fast what a player or item
        stands on is moving (see ground_vx in entities/player.py)."""
        if world_moves:
            # The whole world moves left together, so everyone moves with
            # it: on the ground, on an obstacle or in the air. Their speed
            # changes by as much as the world's does, so their speed compared
            # to the world stays the same (e.g. when the world speeds up, or
            # someone respawns standing still).
            world_vx = 0.0 if flying else -obstacle_speed
            body.vx += world_vx - body.ground_vx
            body.ground_vx = world_vx
        # Otherwise only the obstacles move: obstacles move left, the ground
        # and the middle floor don't. (The middle floor comes after the
        # obstacles in the list.) In the air, keep the value from what they
        # jumped or walked off.
        elif flying:
            body.ground_vx = 0.0
        elif body.standing_on is not None and body.standing_on < len(self.level["platforms"]):
            body.ground_vx = -obstacle_speed
        elif body.on_ground:
            body.ground_vx = 0.0

    def _update_items(self, dt, physics_settings, runner, world_moves, ceiling_y, obstacle_speed,
                      runner_platforms, platforms_now):
        """Move every item nobody is carrying (falling, landing, sliding to a stop)."""
        world = self.settings["world"]
        for item in list(self.items.values()):  # a copy, since items can be removed
            size = item_size(self.settings, item.kind)
            if item.carried_by is not None:
                continue  # on someone's head (update_carrying puts it there)
            if item.waiting:
                # Runner levels: it waits at its spot on the course until
                # the course has scrolled it (almost) onto the screen.
                item.x = item.start_x - self.scroll_x
                if item.x > world["width"] + VIEW_MARGIN / 2:
                    continue
                item.waiting = False
                item.vx = item.ground_vx = -obstacle_speed if world_moves else 0.0  # moving with the world
            if runner:
                # The shared screen's platforms. No left wall: the moving
                # world carries a lying item off the left edge.
                platforms = runner_platforms
                x_bounds = (None, world["width"])
            else:
                # The platforms around the item itself (it can be far from
                # both teams' cameras), between the screen's edges.
                view_top = item.y - world["height"] / 2
                platforms = platforms_in_view(platforms_now, 0.0, view_top, world["width"], world["height"])
                x_bounds = None
            step_item(item, dt, physics_settings, size, platforms, x_bounds, ceiling_y, flat_floor=not runner,
                      move_with_ground=world_moves)
            if runner and (item.y > world["height"] or item.x + size[0] < 0):
                # Down a pit or off the left of the screen: gone until the level starts over.
                del self.items[item.id]

    def _scroll_end(self):
        """How far a runner level's course scrolls in total (its length)."""
        return self.level["length"]

    def _scroll(self, dt):
        """Scroll a runner level's course (move the obstacles left). It speeds
        up steadily from start_speed to end_speed over the course, and waits
        while nobody is in the game yet, while the editor is open and during
        "level complete". Returns how far it scrolled this frame."""
        in_game = any(p.in_play for p in self.players.values())
        if not in_game or self.scroll_paused or self.completed_by is not None:
            return 0.0
        scroll = self.level["scroll"]
        end = self._scroll_end()
        progress = self.scroll_x / end if end > 0 else 1.0
        speed = scroll["start_speed"] + (scroll["end_speed"] - scroll["start_speed"]) * progress
        before = self.scroll_x
        self.scroll_x = min(self.scroll_x + speed * dt, end)
        return self.scroll_x - before

    def _runner_floor_y(self, player, x):
        """The floor under screen x for this player in a runner level: blue
        runs on the middle floor (while it's still there), red on the ground."""
        world = self.settings["world"]
        if player.team == TEAM_BLUE and x + self.scroll_x < split_end_x(self.level):
            return self.level["split"]["y"]
        return world["height"] - world["ground_height"]

    def _respawn_knocked_out_players(self):
        """Runner levels: a player who fell down a pit goes back to the last
        platform they stood on. A player an obstacle has pushed more than
        halfway off the left edge of the screen drops back in a quarter of
        the way across."""
        width, height = hitbox_size(self.settings)
        world = self.settings["world"]
        for player in self.players.values():
            if not player.in_play or player.flying:
                continue
            if player.y > world["height"]:  # fallen all the way down a pit
                if self._lose_life(player):
                    self._respawn_from_pit(player)
                continue
            if player.x < -width * RUNNER_KNOCKED_OUT:
                if not self._lose_life(player):
                    continue
                player.x = world["width"] * RUNNER_RESPAWN_X
                drop = RUNNER_RESPAWN_DROP_BLOCKS * world["block_size"]
                player.y = self._runner_floor_y(player, player.x) - height - drop
                _stop(player)
                self._just_respawned(player)
                print(f"Player {player.id} was knocked off the screen: back in.")

    def _just_respawned(self, player):
        """Called after every respawn: the player blinks for player.hit_flash_seconds
        so everyone can see they died (look only), and is protected for
        player.respawn_invulnerable_seconds (see the top of this file)."""
        player_settings = self.settings["player"]
        player.hit_flash_left = player_settings["hit_flash_seconds"]
        player.invulnerable_left = player_settings["respawn_invulnerable_seconds"]
        player.invulnerable = player.invulnerable_left > 0  # 0 seconds = no protection at all
        player.blinking = player.invulnerable or player.hit_flash_left > 0

    def _lose_life(self, player):
        """Take a life from a player who is about to respawn. Returns True if
        they have lives left (so respawn them), False if they're now out."""
        drop_everything(player, self.players, self.items)  # let go of (or be let go by) anyone
        if self.in_lobby or self.level["lives"] == INFINITE:
            return True  # practice in the lobby is free, and so is dying in a level with infinite lives
        player.lives = max(0, player.lives - 1)
        if player.lives > 0:
            return True
        _stop(player)
        print(f"Player {player.id} is out of lives.")
        return False

    def _restart_if_everyone_is_out(self):
        """If every player in the game has run out of lives, start the level
        over with full lives (so a test run never gets stuck)."""
        in_game = [p for p in self.players.values() if p.character is not None]
        if in_game and not any(p.in_play for p in in_game):
            print("Everyone is out of lives: starting the level over.")
            self._reset_to_start()

    def _respawn_from_pit(self, player):
        """Stand a player who fell down a pit back on the last platform they
        stood on (where they stood on it), if it's still on screen. Otherwise
        they drop back in a quarter of the way across the screen."""
        width, height = hitbox_size(self.settings)
        world = self.settings["world"]
        platforms = self.platforms_now()
        index = player.last_platform
        platform = platforms[index] if index is not None and index < len(platforms) else None
        if platform is not None:
            # Where the platform is on screen now, cut to the screen's edges.
            left = max(platform["x"] - self.scroll_x, 0.0)
            right = min(platform["x"] + platform["width"] - self.scroll_x, world["width"])
            if right - left >= width:
                spot = platform["x"] - self.scroll_x + player.last_platform_offset
                player.x = min(max(spot, left), right - width)
                player.y = platform["y"] - height
                _stop(player)
                self._just_respawned(player)
                print(f"Player {player.id} fell down a pit: back on the last platform.")
                return
        player.x = world["width"] * RUNNER_RESPAWN_X
        player.y = self._runner_floor_y(player, player.x) - height - RUNNER_RESPAWN_DROP_BLOCKS * world["block_size"]
        _stop(player)
        self._just_respawned(player)
        print(f"Player {player.id} fell down a pit: dropped back in.")

    def _camera_target(self, player_y):
        """Where a camera showing a player at player_y should be: the player
        CAMERA_LEAD of the screen down from the top, but never below the
        bottom of the level (y 0)."""
        return min(0.0, player_y - self.settings["world"]["height"] * CAMERA_LEAD)

    def _update_cameras(self, dt):
        """Move each team's camera up to its highest player (never back down,
        except while someone on the team is flying, so fly mode can look around)."""
        for team in TEAMS:
            team_players = [p for p in self.players.values() if p.team == team and p.in_play]
            if not team_players:
                continue
            highest = min(team_players, key=lambda p: p.y)  # smaller y = higher up
            target = self._camera_target(highest.y)
            camera = self.camera_y[team]
            if target < camera or any(p.flying for p in team_players):
                # Ease toward the target instead of jumping there.
                camera += (target - camera) * min(1.0, CAMERA_CATCH_UP * dt)
            self.camera_y[team] = camera

    def _respawn_players_below_camera(self):
        """A player who has fallen out of the bottom of their team's view dies
        and respawns with their team (_respawn_with_team)."""
        screen_height = self.settings["world"]["height"]
        for player in self.players.values():
            if not player.in_play or player.flying:
                continue
            if player.y > self.camera_y[player.team] + screen_height:  # the top of their head is below the screen
                print(f"Player {player.id} fell below the camera.")
                if self._lose_life(player):
                    self._respawn_with_team(player)

    def _respawn_with_team(self, player):
        """Climb levels: bring a player who died back next to their lowest
        teammate who is standing on something in view, on the same platform.
        If they were already the lowest (their own last platform is lower than
        every standing teammate), or no teammate is standing in view, they go
        back to the last platform they stood on (_respawn_on_platform)."""
        width, height = hitbox_size(self.settings)
        world = self.settings["world"]
        camera_top = self.camera_y[player.team]
        camera_bottom = camera_top + world["height"]
        platforms = self.platforms_now()

        # Where the player's own last platform's top is (None if it's gone or out of view).
        own_top = None
        surface = self._surface(player.last_platform, platforms)
        if surface is not None and camera_top + height <= surface["y"] <= camera_bottom:
            own_top = surface["y"]

        # The lowest teammate standing on something (bigger y = lower), in view.
        lowest = None
        for teammate in self.players.values():
            if (teammate is player or teammate.team != player.team or not teammate.in_play
                    or not teammate.on_ground or teammate.carried_by is not None or teammate.thrown
                    or teammate.curled or teammate.flying):
                continue
            feet = teammate.y + height
            if camera_top + height <= feet <= camera_bottom and (lowest is None or teammate.y > lowest.y):
                lowest = teammate

        if lowest is not None and (own_top is None or lowest.y + height > own_top):
            surface = self._surface(lowest.standing_on, platforms)
            player.x = self._spot_next_to(lowest, surface, platforms)
            player.y = lowest.y  # their feet on the same floor
            _stop(player)
            _stand_on(player, lowest.standing_on)
            self._just_respawned(player)
            print(f"Player {player.id} respawned next to teammate {lowest.id}.")
            return
        self._respawn_on_platform(player)

    def _surface(self, index, platforms):
        """The platform (from platforms) with this index, or the ground strip
        along the bottom if index is None. None if there's no such platform."""
        if index is None:
            world = self.settings["world"]
            return {"x": 0, "y": world["height"] - world["ground_height"], "width": world["width"],
                    "height": world["ground_height"], "solid": True}
        if index >= len(platforms):
            return None
        return platforms[index]

    def _spot_next_to(self, teammate, surface, platforms):
        """The x for a player respawning beside teammate on surface: just
        behind them if that's on the platform and not inside a wall, else just
        in front, else right on top of them (players don't collide)."""
        width, height = hitbox_size(self.settings)
        world_width = self.settings["world"]["width"]
        behind = teammate.x - teammate.facing * (width + RESPAWN_GAP)
        ahead = teammate.x + teammate.facing * (width + RESPAWN_GAP)
        for x in (behind, ahead):
            on_surface = surface is None or (surface["x"] <= x and x + width <= surface["x"] + surface["width"])
            if (on_surface and 0 <= x <= world_width - width
                    and not overlaps_solid(x, teammate.y, width, height, platforms)):
                return x
        return teammate.x

    def _respawn_on_platform(self, player):
        """Stand the player on the last platform they were on (where they
        stood on it), or on the ground if that's where they last stood. If
        that's out of their team's view (the camera rose since), use a
        teammate's last platform instead, highest teammate first, and if none
        of those is in view either, the lowest platform in view."""
        width, height = hitbox_size(self.settings)
        platforms = self.platforms_now()
        camera_top = self.camera_y[player.team]
        camera_bottom = camera_top + self.settings["world"]["height"]

        teammates = sorted((p for p in self.players.values()
                            if p.team == player.team and p.in_play and p is not player),
                           key=lambda p: p.y)
        placed = False  # found a platform (or the ground) to put them on
        standing_on = None  # which platform that is (None = the ground)
        for candidate in [player] + teammates:
            platform = self._surface(candidate.last_platform, platforms)
            if platform is None:
                continue
            if camera_top + height <= platform["y"] <= camera_bottom:  # on screen, with room to stand
                left, right = platform["x"], platform["x"] + platform["width"] - width
                x = platform["x"] + candidate.last_platform_offset
                if candidate.last_platform is None:
                    x = candidate.x  # the ground: where they are now (straight up from where they fell)
                player.x = self._away_from_enemies(min(max(x, left), right), candidate.last_platform, left, right)
                player.y = platform["y"] - height
                placed = True
                standing_on = candidate.last_platform
                break
        else:
            # Nobody's last platform is in view (e.g. the one they fell off is
            # just below the bottom of the screen): the lowest platform in view.
            # (This used to drop them in at the top of the view, but then the
            # camera rose to follow them, so every miss put them higher.)
            spot = self._lowest_spot_in_view(player, platforms, camera_top, camera_bottom)
            if spot is not None:
                player.x, standing_on = spot
                player.y = self._surface(standing_on, platforms)["y"] - height
                placed = True
            else:
                # No platform in view at all: drop in at the camera's lead line,
                # the height the camera already keeps its highest player at, so
                # the camera doesn't rise to follow them.
                player.y = camera_top + self.settings["world"]["height"] * CAMERA_LEAD
        _stop(player)
        if placed:
            _stand_on(player, standing_on)
        self._just_respawned(player)
        print(f"Player {player.id} respawned on a platform.")

    def _lowest_spot_in_view(self, player, platforms, camera_top, camera_bottom):
        """The lowest platform (or the ground) in the team's view that a player
        fits on, as (x to stand at, platform index or None for the ground), or
        None if there isn't one. They go as close to where they fell as the
        platform allows; of two platforms equally low, the closer one wins.
        Retracting walls don't count, and neither does a spot inside a solid block."""
        width, height = hitbox_size(self.settings)
        best = None  # (top y, distance from the player, x, index)
        for index in [None] + list(range(len(platforms))):
            surface = self._surface(index, platforms)
            if surface is None or surface.get("wall") or surface["width"] < width:
                continue
            if not camera_top + height <= surface["y"] <= camera_bottom:
                continue  # not on screen, or no room to stand under the top of the view
            left, right = surface["x"], surface["x"] + surface["width"] - width
            x = self._away_from_enemies(min(max(player.x, left), right), index, left, right)
            if overlaps_solid(x, surface["y"] - height, width, height, platforms):
                continue  # a solid block sits on that part of the platform
            distance = abs(x - player.x)
            # Lower (bigger y) first, then closer.
            if best is None or surface["y"] > best[0] or (surface["y"] == best[0] and distance < best[1]):
                best = (surface["y"], distance, x, index)
        if best is None:
            return None
        return best[2], best[3]

    def _away_from_enemies(self, x, platform_index, left, right):
        """x, unless an enemy on that platform is close to it: then the end of
        the platform (between left and right) furthest from that enemy, so a
        player who died to an enemy isn't put straight back into it."""
        width, _ = hitbox_size(self.settings)
        clearance = RESPAWN_ENEMY_CLEARANCE_BLOCKS * self.settings["world"]["block_size"]
        for enemy in self.enemies.values():
            if enemy.platform != platform_index or platform_index is None:
                continue
            enemy_center = enemy.x + enemy.size / 2
            if abs(x + width / 2 - enemy_center) < clearance + width / 2:
                return left if abs(left + width / 2 - enemy_center) > abs(right + width / 2 - enemy_center) else right
        return x

    def _player_at_flag(self):
        """An in-game player touching the flag, or None (also if there's no flag)."""
        flag = self.level["flag"]
        if flag is None:
            return None
        if self.level["mode"] == RUNNER:
            flag = dict(flag, x=flag["x"] - self.scroll_x)  # it scrolls in like an obstacle
        width, height = hitbox_size(self.settings)
        for player in self.players.values():
            if player.in_play and rects_overlap(player.x, player.y, width, height,
                                                                  *flag_rect(flag, self.settings)):
                return player
        return None

    def _send_snapshots(self):
        """Send every in-game player's position, facing, jump count, speed and
        on-ground flag, and every enemy's position and AI state, to every client over UDP."""
        # vx is sent compared to what they stand on (for a walk animation later).
        in_game = [(p.id, p.x, p.y, p.facing, p.jump_count, round(p.vx - p.ground_vx), p.on_ground, p.blinking,
                    p.lives, p.escape_presses_left, POSES.index(p.pose))
                   for p in self.players.values() if p.character is not None]
        enemies = [(e.id, e.x, e.y, STATES.index(e.state), ENEMY_KINDS.index(e.kind), e.direction)
                   for e in self.enemies.values()]
        # Items still waiting further along a runner course aren't on screen yet.
        items = [(i.id, i.x, i.y, ITEM_KINDS.index(i.kind)) for i in self.items.values() if not i.waiting]
        cameras = (self.scroll_x, self.camera_y[TEAM_BLUE], self.camera_y[TEAM_RED])
        mechanisms = (self.level_time, self.wall_raised, self.plates_pressed)
        packet = protocol.pack_snapshot(self.frame, cameras, in_game, enemies, items, mechanisms)
        self.snapshot_size = len(packet)
        for connection in self.connections.values():
            if connection.udp_address is None:
                continue  # this client hasn't sent a UDP packet yet
            try:
                self.udp.sendto(packet, connection.udp_address)
                self.bytes_sent.add(len(packet))
            except OSError:
                pass  # UDP is best effort; the next snapshot follows next frame

    def _broadcast_roster(self):
        """Tell every client (over TCP) who is in the game and on which team."""
        message = {
            "type": protocol.ROSTER,
            "players": [player.to_roster_dict() for player in self.players.values()],
        }
        data = protocol.encode(message)  # encode once, send to everyone
        for connection in self.connections.values():
            connection.send_encoded(data)

    # ------------------------------------------------------------------
    # Lives, moving platforms, pressure plates and retracting walls
    # ------------------------------------------------------------------

    def _starting_lives(self):
        """How many lives every player starts this level with. A level with
        infinite lives still gives players the normal number (it just never
        takes any away), so in_play works the same."""
        lives = self.level["lives"]
        return lives if isinstance(lives, int) else self.settings["player"]["lives"]

    def _reset_mechanisms(self):
        """Moving platforms back to their starts, walls all the way up, plates not pressed."""
        self.level_time = 0.0
        self.wall_raised = [1.0] * len(self.level["walls"])
        self.plates_pressed = [False] * len(self.level["plates"])

    def platforms_now(self):
        """Every platform (core/level.py all_platforms) where it is right now."""
        return all_platforms(self.level, self.settings, self.level_time, self.wall_raised)

    def _update_mechanisms(self, dt):
        """Move the moving platforms on by dt (carrying whoever stands on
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
        """Move every player and item standing on a moving platform by as
        much as the platform moved this frame, so they ride along with it.
        (Only their position: jumping off doesn't keep the platform's speed.)"""
        riders = [p for p in self.players.values() if p.in_play and p.carried_by is None and not p.flying]
        riders += [i for i in self.items.values() if i.carried_by is None and not i.waiting]
        for rider in riders:
            index = rider.standing_on
            if not rider.on_ground or index is None or index >= len(before) or "move" not in before[index]:
                continue
            rider.x += after[index]["x"] - before[index]["x"]
            rider.y += after[index]["y"] - before[index]["y"]

    def _bodies(self):
        """(x, top, width, height, on_ground) of every player and item that can
        press a plate or block a wall, in level x (a runner level's course)."""
        width, _ = hitbox_size(self.settings)
        bodies = []
        for player in self.players.values():
            if player.in_play and player.carried_by is None and not player.flying:
                top, height = collision_box(player, self.settings)
                bodies.append((player.x + self.scroll_x, top, width, height, player.on_ground))
        for item in self.items.values():
            if item.carried_by is None and not item.waiting:
                item_width, item_height = item_size(self.settings, item.kind)
                bodies.append((item.x + self.scroll_x, item.y, item_width, item_height, item.on_ground))
        return bodies

    def _press_plates(self):
        """A plate is pressed while a player or item stands on it: on the
        ground, bottom at the plate's top, overlapping it sideways."""
        bodies = self._bodies()
        self.plates_pressed = []
        for plate in self.level["plates"]:
            pressed = any(on_ground and abs(top + height - plate["y"]) <= PLATE_REACH
                          and x < plate["x"] + plate["width"] and x + width > plate["x"]
                          for x, top, width, height, on_ground in bodies)
            self.plates_pressed.append(pressed)

    def _move_walls(self, dt):
        """Every wall linked to a pressed plate sinks down; the rest rise back
        up, unless a player or item is in the way of the part coming up."""
        walls = self.level["walls"]
        lowered = set()
        for plate, pressed in zip(self.level["plates"], self.plates_pressed):
            if pressed:
                lowered.update(plate["walls"])
        bodies = None  # only worked out if a wall needs to rise
        for index, wall in enumerate(walls):
            raised = self.wall_raised[index]
            step = self.settings["mechanisms"]["wall_speed"] * dt / wall["height"] if wall["height"] > 0 else 1.0
            if index in lowered:
                self.wall_raised[index] = max(0.0, raised - step)
            elif raised < 1.0:
                new_raised = min(1.0, raised + step)
                box = wall_now(wall, new_raised)
                if bodies is None:
                    bodies = self._bodies()
                blocked = any(rects_overlap(x, top, width, height, box["x"], box["y"], box["width"], box["height"])
                              for x, top, width, height, _ in bodies)
                if not blocked:
                    self.wall_raised[index] = new_raised

    # ------------------------------------------------------------------
    # Enemies
    # ------------------------------------------------------------------

    def _create_enemies(self, enemy_list):
        """Make the level's enemies (each brain puts its enemy at its start).
        Runner levels have none (their platforms slide past, enemies don't)."""
        if self.level["mode"] == RUNNER:
            return
        size = self.settings["enemy"]["size"]
        for enemy_id, data in enumerate(enemy_list, start=1):
            platform = self.level["platforms"][data["platform"]]
            enemy = Enemy(id=enemy_id, platform=data["platform"], kind=data["kind"], size=size)
            self.enemies[enemy_id] = enemy
            self.enemy_brains.append(EnemyBrain(enemy, platform, data["x"], self.players, self.settings))

    def _stomp_enemies(self, feet_before, physics_settings):
        """Every player who came down onto an enemy from above this frame
        stomps it: the enemy is removed (until the level starts over) and
        the player bounces up off it.

        feet_before: player id -> where their feet were before this frame's
        move (only players the physics moved, so not carried players).
        """
        width, _ = hitbox_size(self.settings)
        for brain in list(self.enemy_brains):  # a copy, since stomped enemies are removed
            enemy = brain.enemy
            for player in self.players.values():
                feet = feet_before.get(player.id)
                if feet is None or not player.in_play:
                    continue
                # Their collision box: a thrown player is a smaller ball (entities/player.py).
                box_top, box_height = collision_box(player, self.settings)
                overlaps = rects_overlap(player.x, box_top, width, box_height,
                                         enemy.x, enemy.y, enemy.size, enemy.size)
                # Their feet were above the enemy's top before the move, and
                # now they overlap it: they came down onto it.
                if overlaps and feet <= enemy.y + STOMP_LEEWAY:
                    self.enemy_brains.remove(brain)
                    del self.enemies[enemy.id]
                    self._bounce_off_enemy(player, enemy, physics_settings)
                    print(f"Player {player.id} stomped enemy {enemy.id}.")
                    break  # this enemy is gone; on to the next one

    def _bounce_off_enemy(self, player, enemy, physics_settings):
        """Bounce a player up off the enemy they just stomped, like Mario.
        Holding jump makes it a big bounce: the bounce uses the same weak
        "held jump" gravity as a real jump while jump is held (entities/physics.py)."""
        box_top, box_height = collision_box(player, self.settings)
        player.y -= box_top + box_height - enemy.y  # on its top (feet or ball bottom), not inside it
        player.vy = -physics_settings["physics"]["stomp_bounce_speed"]
        player.jump_rising = player.jump_held
        player.on_ground = False
        player.standing_on = None
        if player.thrown:
            # A thrown player who lands on an enemy gets control back
            # (still a ball until there's room to stand, entities/physics.py).
            player.thrown = False
            player.curled = True

    def _create_items(self):
        """Make the level's items, each at its starting spot. In a runner level
        they wait on the course until it scrolls them onto the screen."""
        self.items.clear()
        for item_id, data in enumerate(self.level["items"], start=1):
            self.items[item_id] = Item(id=item_id, kind=data["kind"], x=data["x"], y=data["y"],
                                       start_x=data["x"], start_y=data["y"],
                                       waiting=self.level["mode"] == RUNNER)
        for player in self.players.values():
            if player.carrying is not None and player.carrying[0] == ITEM:
                player.carrying = None  # the item they were holding was just remade

    def _reset_to_start(self):
        """Put the game back to the beginning: every in-game player back at
        their spawn point, standing still, every enemy back at its start,
        patrolling, and every item back where it started. The cameras go back
        first, since runner spawns depend on them."""
        for player in self.players.values():
            drop_everything(player, self.players, self.items)  # nobody is carrying anything any more
        for team in TEAMS:
            self.camera_y[team] = 0.0  # both cameras back to the bottom
        self.scroll_x = 0.0  # and a runner level back to the start of the course
        self._reset_mechanisms()
        slots = {team: 0 for team in TEAMS}  # spawn slots used so far, per team
        for player_id in self.join_order:  # oldest first, the same order they spawned in
            player = self.players[player_id]
            if player.character is None:
                continue  # still choosing a character; not in the game yet
            player.x, player.y = self._spawn_position(player, slots[player.team])
            slots[player.team] += 1
            _stop(player)
            player.lives = self._starting_lives()  # everyone back in, with full lives
            player.last_platform = None
            player.invulnerable_left = 0.0
            player.invulnerable = False
            player.hit_flash_left = 0.0
            player.blinking = False
        # Every enemy back at its start, stomped ones too.
        self.enemies.clear()
        self.enemy_brains.clear()
        self._create_enemies(self.level["enemies"])
        self._create_items()

    # ------------------------------------------------------------------
    # Players joining and leaving
    # ------------------------------------------------------------------

    def _create_player(self):
        """Make a new Player on the right team and add it to the game."""
        player = Player(id=self._next_id, team=self._pick_team())
        self._next_id += 1
        self.players[player.id] = player
        self.join_order.append(player.id)
        return player

    def _add_remote_player(self, connection):
        player = self._create_player()
        connection.id = player.id
        self.connections[player.id] = connection

        # A random token identifies this player's UDP packets.
        token = random.getrandbits(32)
        while token in self.player_id_by_token:
            token = random.getrandbits(32)
        connection.udp_token = token
        self.player_id_by_token[token] = player.id

        connection.send({
            "type": protocol.WELCOME,
            "id": player.id,
            "team": player.team,
            "token": token,
            "udp_port": self.port,
        })
        connection.send(self._level_message())
        self._broadcast_roster()
        print(f"Player {player.id} joined from {connection.address[0]}, team {player.team}.")

    def _remove_remote_player(self, player_id):
        if player_id not in self.connections:
            return
        connection = self.connections.pop(player_id)
        connection.close()
        drop_everything(self.players[player_id], self.players, self.items)
        self.player_id_by_token.pop(connection.udp_token, None)
        self.input_rates.pop(player_id, None)
        del self.players[player_id]
        self.join_order.remove(player_id)
        self._broadcast_roster()
        print(f"Player {player_id} left.")

    def _pick_team(self):
        blue_count = sum(1 for p in self.players.values() if p.team == TEAM_BLUE)
        red_count = len(self.players) - blue_count
        if blue_count < red_count:
            return TEAM_BLUE
        if red_count < blue_count:
            return TEAM_RED
        if not self.join_order:
            return random.choice(TEAMS)  # the very first player (the host): random team
        # Teams are even: put this player on the opposite team of the last joiner.
        last_player = self.players[self.join_order[-1]]
        return other_team(last_player.team)

    def _spawn_position(self, player, slot):
        """Spawn standing on the floor, at spawn spot number slot.

        Climb levels: on the ground on the team's side, blue from the left
        going right and red from the right going left. Runner levels: both
        teams from the left of the screen going right, blue on the middle
        floor and red on the ground. After per_row players the row starts
        over (players can overlap).
        """
        spawn = self.settings["spawn"]
        offset = (slot % spawn["per_row"]) * spawn["spacing_x"]
        height = hitbox_size(self.settings)[1]

        if self.level["mode"] == RUNNER:
            x = spawn["blue_x"] + offset
            return x, self._runner_floor_y(player, x) - height

        if player.team == TEAM_BLUE:
            x = spawn["blue_x"] + offset
        else:
            x = spawn["red_x"] - offset
        world = self.settings["world"]
        return x, world["height"] - world["ground_height"] - height


def _stop(player):
    """Clear a player's movement, e.g. after moving them somewhere new."""
    player.vx = player.vy = 0.0
    player.on_ground = False
    player.standing_on = None
    player.jump_rising = False
    player.jump_buffer_left = 0.0
    player.ground_vx = 0.0
    player.thrown = False
    player.curled = False


def _stand_on(player, platform_index):
    """Mark a player who was just put down on a platform (None = the ground)
    as standing on it. Then a moving platform carries them from the very
    next frame (GameServer._carry_riders); otherwise one going down would
    drop away under them and they'd hang in the air for a moment first."""
    player.on_ground = True
    player.standing_on = platform_index


def clamp_axis(value):
    """Turn an input value into -1, 0 or 1."""
    return max(-1, min(1, value))


def apply_input(player, input_x, input_y, jump_held, run_held, grab_held):
    """Store the keys a player is holding; the physics and carrying read them next step."""
    player.input_x = clamp_axis(input_x)
    player.input_y = clamp_axis(input_y)
    player.jump_held = bool(jump_held)
    player.run_held = bool(run_held)
    player.grab_held = bool(grab_held)
