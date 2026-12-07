"""The two ways this computer can be in a game: hosting it or joining it.

Game and the states talk to either kind of session through the same small
set of methods, so they work the same whether this computer is the host or a
client:

    update(dt)                       networking (and, for the host, the server) for one frame
    send_input(input_x, input_y, jump_held, run_held, grab_held)   the keys held this frame
    choose_character(character_id, name)
    stats_lines()                    connection stats for the F3 overlay (net/stats.py)
    close()

and read the same attributes:

    players            player id -> Player
    enemies            enemy id -> Enemy
    items              item id -> Item (only the ones on screen or in play)
    level              platforms, enemies and flag (core/level.py)
    in_lobby           True while everyone waits in the lobby for the host to start
    completed_by_id   id of the player who reached the flag, or None
    completed_team     that player's team
    complete_time_left seconds until everyone goes on to the next level (or back to the start)
    completed_next     True if a next level follows, False if the level starts over
    camera_y           team -> world y at the top of that team's screen
    scroll_x           how far a runner level's course has scrolled past the screen
    is_host            True for HostSession
    my_id, my_team     None until this computer has a player
    disconnect_reason  None while everything is fine
    address            the "ip:port" shown on screen
    has_positions      True once player positions are coming in
"""

from collections import deque

from core.level import ENEMY_KINDS, ITEM_KINDS, clean_level, load_level
from entities.enemy import STATES, Enemy
from entities.item import Item
from entities.player import POSES, TEAM_BLUE, TEAM_RED, TEAMS, Player
from net import protocol
from net.client import NetworkClient
from net.game_server import GameServer, get_lan_ip
from net.stats import PING_HISTORY, PING_INTERVAL, RateCounter, WorkTimer, ms, now


class HostSession:
    """This computer runs the server inside the game, and plays on it."""

    is_host = True

    def __init__(self, settings, characters, lobby_file, level_files, port):
        # The level being played, e.g. "lobby.json"; the level editor saves to it.
        self.level_file = lobby_file
        # The levels in the order they're played, e.g. ["level1.json", "level2.json"],
        # and which of them is being played (None while in the lobby).
        self.level_files = level_files
        self.level_index = None
        self.server = GameServer(settings, characters, load_level(lobby_file), port, in_lobby=True)
        self.lan_ip = get_lan_ip()  # shown on screen so others know what to join
        self.address = f"{self.lan_ip}:{port}"
        # The host draws the server's real players directly, no network in between.
        self.players = self.server.players
        self.enemies = self.server.enemies
        self.items = self.server.items
        self.my_id = None
        self.my_team = None
        self.disconnect_reason = None
        self.has_positions = True
        self._work = WorkTimer()  # time server.step takes each frame (F3 overlay)

        try:
            self.server.start()
        except OSError:
            self.disconnect_reason = f"Can't host: port {port} is already in use. Is a game already hosting here?"
            return
        me = self.server.add_local_player()
        self.my_id = me.id
        self.my_team = me.team

    @property
    def level(self):
        return self.server.level

    @property
    def in_lobby(self):
        return self.server.in_lobby

    def start_game(self):
        """Leave the lobby: everyone goes to the first level. Returns an error
        message if the level file can't be loaded (everyone stays in the lobby)."""
        return self._start_level(0)

    def _start_level(self, index):
        """Take everyone to level number index in level_files. Returns an
        error message if its file can't be loaded (nothing changes then)."""
        file_name = self.level_files[index]
        try:
            level = load_level(file_name)
        except (OSError, ValueError, KeyError, TypeError) as error:
            return f"Can't start: data/{file_name} didn't load ({error})"
        self.level_index = index
        self.level_file = file_name  # the editor now edits this level
        # The server needs to know whether a level follows this one, so the
        # "level complete" banner can say what happens next.
        self.server.has_next_level = index + 1 < len(self.level_files)
        self.server.start_level(level)
        return None

    def _go_to_next_level(self):
        """Someone finished the level and the banner is over: on to the next level."""
        error = self._start_level(self.level_index + 1)
        if error is not None:
            print(error)
            self.server.start_level(self.server.level)  # can't go on: play this one again

    @property
    def completed_next(self):
        return self.server.has_next_level

    @property
    def completed_by_id(self):
        return self.server.completed_by.id if self.server.completed_by is not None else None

    @property
    def completed_team(self):
        return self.server.completed_by.team if self.server.completed_by is not None else None

    @property
    def complete_time_left(self):
        return self.server.complete_time_left

    @property
    def camera_y(self):
        return self.server.camera_y

    @property
    def scroll_x(self):
        return self.server.scroll_x

    # The level's moving parts (see GameServer._update_mechanisms).
    @property
    def level_time(self):
        return self.server.level_time

    @property
    def wall_raised(self):
        return self.server.wall_raised

    @property
    def plates_pressed(self):
        return self.server.plates_pressed

    # The level editor's tools (only the host has the editor).

    def set_level(self, level):
        """Swap in a new level for everyone."""
        self.server.set_level(level)

    def place_my_player(self, x, y):
        self.server.place_player(self.my_id, x, y)

    def is_flying(self):
        return self.server.players[self.my_id].flying

    def set_flying(self, flying):
        self.server.set_flying(self.my_id, flying)

    def set_scroll_paused(self, paused):
        self.server.scroll_paused = paused

    def set_scroll(self, x):
        self.server.set_scroll(x)

    def update(self, dt):
        if self.disconnect_reason is None:
            started = now()
            self.server.step(dt)
            # How long the game logic and networking took (for the F3 overlay).
            self._work.add(now() - started)
            if self.server.level_finished:
                self.server.level_finished = False
                self._go_to_next_level()

    def send_input(self, input_x, input_y, jump_held, run_held, grab_held):
        self.server.set_input(self.my_id, input_x, input_y, jump_held, run_held, grab_held)

    def stats_lines(self):
        """The host's lines on the F3 overlay. Every client gets one update
        per host frame, so a low host FPS makes the game choppy for everyone;
        "work" is the part of each frame the game logic and networking take
        (a frame at 60 FPS has 16.7 ms). Then one line per client: how
        steadily its key presses are arriving here."""
        server = self.server
        lines = [
            f"Hosting | game work {ms(self._work.average, 1)} avg, {ms(self._work.worst, 1)} worst",
            f"Sending {server.snapshot_size} bytes per update, {server.bytes_sent.per_second / 1024:.1f} KB/s in all",
        ]
        for player_id, rate in server.input_rates.items():
            rate.update()
            player = self.players.get(player_id)
            name = (player.name if player is not None else "") or f"P{player_id}"
            lines.append(f"  {name}: {rate.per_second} key updates/s, longest gap {ms(rate.longest_gap)}")
        return lines

    def choose_character(self, character_id, name):
        self.server.choose_character(self.my_id, character_id, name)

    def close(self):
        self.server.stop()


class ClientSession:
    """This computer joins a host over the network and draws what the host sends."""

    is_host = False

    def __init__(self, server_address, port):
        self.net = NetworkClient(server_address, port)
        self.address = f"{server_address}:{port}"
        self.players = {}  # built from the host's roster and snapshots
        self.enemies = {}  # built from snapshots
        self.items = {}  # built from snapshots
        self.my_id = None  # set when the host's welcome message arrives
        self.my_team = None
        self.disconnect_reason = None
        self.has_positions = False  # becomes True with the first snapshot
        # Empty until the host sends its level (right after the welcome).
        self.level = clean_level({})
        self.in_lobby = True  # the host says otherwise with the level
        self.completed_by_id = None
        self.completed_team = None
        self.complete_time_left = 0.0
        self.completed_next = False
        self.camera_y = {team: 0.0 for team in TEAMS}
        self.scroll_x = 0.0
        # The level's moving parts, from snapshots: how far into the level it
        # is (where the moving platforms are), how far up each retracting
        # wall is (0 to 1) and which pressure plates are pressed.
        self.level_time = 0.0
        self.wall_raised = []
        self.plates_pressed = []

        self._udp_token = None  # goes in every UDP packet we send
        self._input_seq = 0  # numbers our input packets so the host can ignore late ones
        self._latest_frame = -1  # frame number of the newest snapshot applied

        # For the F3 overlay (net/stats.py).
        self._snapshot_rate = RateCounter()  # snapshots arriving from the host
        self._missed = 0  # snapshots that never arrived (frame numbers skipped), this second
        self._late = 0  # snapshots that arrived after a newer one (thrown away), this second
        self._missed_shown = 0  # last second's counts, shown on the overlay
        self._late_shown = 0
        self._counts_start = now()
        self._next_ping = 0.0  # when to send the next ping
        self._pings = deque()  # (when it came back, round trip in seconds), last PING_HISTORY seconds

    def update(self, dt):
        self.complete_time_left = max(0.0, self.complete_time_left - dt)
        if self.complete_time_left == 0:
            self.completed_by_id = None

        # Read the network (net/client.py), then handle what arrived.
        self.net.update()
        # Messages: joining, roster changes, the level, disconnects
        for message in self.net.poll():
            kind = message.get("type")
            if kind == protocol.WELCOME:
                self.my_id = message["id"]
                self.my_team = message["team"]
                self._udp_token = message["token"]
            elif kind == protocol.ROSTER:
                self._apply_roster(message["players"])
            elif kind == protocol.LEVEL:
                self.level = clean_level(message["level"])
                self.in_lobby = message.get("lobby", False)
                # Until the next snapshot: walls up, plates not pressed.
                self.wall_raised = [1.0] * len(self.level["walls"])
                self.plates_pressed = [False] * len(self.level["plates"])
            elif kind == protocol.LEVEL_COMPLETE:
                self.completed_by_id = message["player"]
                self.completed_team = message["team"]
                self.complete_time_left = message["seconds"]
                self.completed_next = message.get("next", False)
            elif kind == protocol.DISCONNECTED:
                self.disconnect_reason = message["reason"]

        # UDP packets: position snapshots, and our pings coming back
        for packet in self.net.poll_udp():
            if packet[0] == protocol.PACKET_PING:
                self._ping_returned(packet)
                continue
            if packet[0] != protocol.PACKET_SNAPSHOT:
                continue
            unpacked = protocol.unpack_snapshot(packet)
            if unpacked is not None:
                self._snapshot_rate.add()
                self._apply_snapshot(*unpacked)
        self._send_ping_if_due()

    def _send_ping_if_due(self):
        """Every PING_INTERVAL seconds, send the host a ping (it comes straight back)."""
        if self._udp_token is None or now() < self._next_ping:
            return
        self._next_ping = now() + PING_INTERVAL
        self.net.send_udp(protocol.pack_ping(self._udp_token, now()))

    def _ping_returned(self, packet):
        ping = protocol.unpack_ping(packet)
        if ping is None:
            return
        returned = now()
        self._pings.append((returned, returned - ping[1]))
        while self._pings and returned - self._pings[0][0] > PING_HISTORY:
            self._pings.popleft()  # older than PING_HISTORY seconds

    def stats_lines(self):
        """A client's lines on the F3 overlay: how steadily the host's
        updates arrive (one per host frame, so this is about the host's FPS),
        the longest wait between two (a freeze), how many got lost or came
        too late, and the ping (time for a packet to reach the host and come back)."""
        self._snapshot_rate.update()
        if now() - self._counts_start >= 1.0:
            self._missed_shown, self._late_shown = self._missed, self._late
            self._missed = self._late = 0
            self._counts_start = now()
        rate = self._snapshot_rate
        lines = [f"From host: {rate.per_second} updates/s, longest gap {ms(rate.longest_gap)}, "
                 f"{self._missed_shown} skipped, {self._late_shown} out of order (last second)"]
        if self._pings:
            worst = max(round_trip for _, round_trip in self._pings)
            lines.append(f"Ping {ms(self._pings[-1][1])} (worst {ms(worst)} in the last {PING_HISTORY:.0f} s)")
        else:
            lines.append("Ping: no reply yet")
        return lines

    def send_input(self, input_x, input_y, jump_held, run_held, grab_held):
        """Send the held keys to the host. Called every frame while playing."""
        if self._udp_token is None:
            return
        self._input_seq += 1
        self.net.send_udp(protocol.pack_input(self._udp_token, self._input_seq,
                                              input_x, input_y, jump_held, run_held, grab_held))

    def choose_character(self, character_id, name):
        self.net.send({"type": protocol.CHOOSE_CHARACTER, "character": character_id, "name": name})

    def close(self):
        self.net.close()

    def _apply_roster(self, roster):
        """Make self.players match the host's list of who is connected."""
        seen_ids = set()
        for data in roster:
            player_id = data["id"]
            seen_ids.add(player_id)
            player = self.players.get(player_id)
            if player is None:
                player = Player(id=player_id, team=data["team"])
                self.players[player_id] = player
                just_spawned = True
            else:
                just_spawned = player.character is None and data["character"] is not None

            player.apply_roster_dict(data)
            # Use the roster's position only when a player first appears, so they
            # show up at their spawn point. After that, snapshots move them.
            if just_spawned:
                player.x = data["x"]
                player.y = data["y"]

        # Remove players who have left.
        for player_id in list(self.players):
            if player_id not in seen_ids:
                del self.players[player_id]

    def _apply_snapshot(self, frame, cameras, snapshot_players, snapshot_enemies, snapshot_items, mechanisms):
        """Put the cameras, every player, enemy and item exactly where the host says they are."""
        # UDP can deliver packets late or out of order; ignore anything older
        # than what we already have.
        if frame <= self._latest_frame:
            self._late += 1
            return
        if self._latest_frame >= 0:
            self._missed += frame - self._latest_frame - 1  # frame numbers we never got
        self._latest_frame = frame
        self.has_positions = True
        self.scroll_x, self.camera_y[TEAM_BLUE], self.camera_y[TEAM_RED] = cameras
        self.level_time, self.wall_raised, self.plates_pressed = mechanisms

        for (player_id, x, y, facing, jump_count, vx, on_ground, blinking, lives,
             escape_presses_left, pose_index) in snapshot_players:
            player = self.players.get(player_id)
            if player is not None:
                player.x = x
                player.y = y
                player.facing = facing
                player.jump_count = jump_count
                player.vx = vx
                player.on_ground = on_ground
                player.blinking = blinking
                player.lives = lives
                player.escape_presses_left = escape_presses_left
                player.pose = POSES[pose_index]

        # Enemies only really exist on the host; here we just mirror the snapshot.
        seen_ids = set()
        for enemy_id, x, y, state_index, kind_index, direction in snapshot_enemies:
            seen_ids.add(enemy_id)
            enemy = self.enemies.get(enemy_id)
            if enemy is None:
                enemy = Enemy(id=enemy_id, platform=None)
                self.enemies[enemy_id] = enemy
            enemy.x = x
            enemy.y = y
            enemy.state = STATES[state_index]
            enemy.kind = ENEMY_KINDS[kind_index]
            enemy.direction = direction
        for enemy_id in list(self.enemies):
            if enemy_id not in seen_ids:
                del self.enemies[enemy_id]

        # The same for items: only the ones in the snapshot exist.
        seen_ids = set()
        for item_id, x, y, kind_index in snapshot_items:
            seen_ids.add(item_id)
            item = self.items.get(item_id)
            if item is None:
                item = Item(id=item_id)
                self.items[item_id] = item
            item.x = x
            item.y = y
            item.kind = ITEM_KINDS[kind_index]
        for item_id in list(self.items):
            if item_id not in seen_ids:
                del self.items[item_id]
