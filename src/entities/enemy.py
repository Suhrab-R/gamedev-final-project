"""Enemies and their AI.

An enemy lives on one platform from data/level.json. There are two kinds
(core/level.py): a "regular" enemy only ever patrols, and a "chaser" also
chases. What an enemy does is decided by a state machine (the same
StateMachine class the game uses for its screens) with two states and two
transitions:

    PATROL --(chasers only: a player lands on the enemy's platform)----> CHASE
    CHASE  --(the target has left the platform and no one else is on it)--> PATROL

PATROL  Walks to one end of the platform, turns round and walks to the
        other end, forever (scripted waypoints: the two platform ends).
CHASE   Steers toward the target player along the platform ("seek"
        steering): it accelerates toward the player instead of instantly
        matching their position, so it turns round with a bit of momentum and
        a player can jump over it. As it gets close it brakes and stops right
        under the player ("arrive") instead of overshooting and swinging back.

Why this movement: the enemy only ever moves left and right along one flat
platform, so there is nothing to find a path around; pathfinding (A*) would
add nothing. Walking between the two ends is predictable, like a Koopa in
Mario, so players can learn its timing. Seek steering makes the chase react
to the player while speeding up and slowing down like the players' own
physics (it uses the same approach() helper). Both movements are clamped to
the platform's ends, so the enemy never walks off.

Landing on the enemy from above stomps it, like in Mario: it's gone until
the level starts over and the player bounces off (GameServer._stomp_enemies).
Touching it any other way (its square overlapping a player's hitbox, in
either state) sends the whole game back to the start: GameServer respawns
every player and brings every enemy back. Jumping over it or onto it is the way past.

Only the host runs this (GameServer). Clients just draw each enemy where the
host's snapshots say it is (a chaser's eyes turn red while it chases).
"""

from dataclasses import dataclass

from core.level import CHASER
from core.state_machine import StateMachine
from entities.physics import approach
from entities.player import collision_box, hitbox_size

PATROL = "patrol"
CHASE = "chase"
STATES = (PATROL, CHASE)  # snapshots send the state as its index in this tuple


@dataclass
class Enemy:
    id: int
    platform: int | None  # index of the platform it lives on (None on clients)
    kind: str = CHASER  # "regular" or "chaser" (core/level.py)
    x: float = 0.0  # top-left corner
    y: float = 0.0
    size: float = 40.0  # its hitbox is a size x size square
    vx: float = 0.0  # pixels per second; positive is right
    direction: int = 1  # 1 = moving/facing right, -1 = left
    state: str = PATROL  # name of the current AI state (sent to clients)


class EnemyState:
    """Base class for an enemy AI state. StateMachine calls enter/exit/update."""

    name = ""

    def __init__(self, brain):
        self.brain = brain

    def enter(self):
        # Record the state's name on the enemy so snapshots can send it.
        self.brain.enemy.state = self.name

    def exit(self):
        pass

    def update(self, dt):
        pass


class PatrolState(EnemyState):
    name = PATROL

    def update(self, dt):
        brain = self.brain
        enemy = brain.enemy

        # Transition (chasers only): a player has landed on my platform ->
        # chase them. A regular enemy never leaves this state.
        if enemy.kind == CHASER:
            target = brain.player_on_platform()
            if target is not None:
                brain.machine.change(ChaseState(brain, target.id))
                return

        # Movement: walk at a steady speed; at an end of the platform, turn round.
        enemy.vx = enemy.direction * brain.tuning["patrol_speed"]
        hit_end = brain.move(dt)
        if hit_end != 0:
            enemy.direction = -hit_end  # hit the left end (-1) -> walk right (1), and vice versa


class ChaseState(EnemyState):
    name = CHASE

    def __init__(self, brain, target_id):
        super().__init__(brain)
        self.target_id = target_id

    def update(self, dt):
        brain = self.brain
        enemy = brain.enemy
        tuning = brain.tuning

        target = brain.players.get(self.target_id)
        if target is None or not brain.is_on_or_above_platform(target):
            # The target fell off, walked off or left the game. Switch to
            # anyone else standing on the platform; if there's no one,
            # transition back to patrolling.
            target = brain.player_on_platform()
            if target is None:
                brain.machine.change(PatrolState(brain))
                return
            self.target_id = target.id

        # Movement (seek steering): work out the speed we want, then let
        # approach() change our speed toward it by at most chase_acceleration
        # per second, so turning round takes a moment.
        target_center = target.x + brain.player_width / 2
        offset = target_center - (enemy.x + enemy.size / 2)
        distance = abs(offset)
        # "Arrive": the distance needed to brake from full speed to a stop
        # (v^2 / 2a). Inside it we want to go proportionally slower, so we
        # stop right under the target instead of overshooting and swinging back.
        braking_distance = tuning["chase_speed"] ** 2 / (2 * tuning["chase_acceleration"])
        if distance <= tuning["arrive_distance"]:
            desired_speed = 0.0  # close enough: stand still (no jittering)
        else:
            desired_speed = tuning["chase_speed"] * min(1.0, distance / braking_distance)
        desired_vx = desired_speed if offset > 0 else -desired_speed
        enemy.vx = approach(enemy.vx, desired_vx, tuning["chase_acceleration"] * dt)
        if enemy.vx != 0:
            enemy.direction = 1 if enemy.vx > 0 else -1
        brain.move(dt)


class EnemyBrain:
    """Runs one enemy's state machine on the host. The enemy starts in PATROL."""

    def __init__(self, enemy, platform, start_center_x, players, settings):
        self.enemy = enemy
        self.platform = platform  # {"x", "y", "width", "height", "solid"} from level.json
        self.start_center_x = start_center_x  # where it starts (and goes back to on a reset)
        self.players = players  # the server's players (only read here)
        self.settings = settings
        self.machine = StateMachine()
        self.reset()

    def reset(self):
        """Put the enemy back at its start position on its platform, patrolling right."""
        enemy = self.enemy
        left_end = self.platform["x"]
        right_end = self.platform["x"] + self.platform["width"] - enemy.size
        start_x = self.start_center_x - enemy.size / 2
        enemy.x = min(max(start_x, left_end), right_end)  # kept on the platform
        enemy.y = self.platform["y"] - enemy.size  # standing on top of the platform
        enemy.vx = 0.0
        enemy.direction = 1
        self.machine.change(PatrolState(self))

    @property
    def tuning(self):
        # Read from settings every time, so F5 changes the speeds live.
        return self.settings["enemy"]

    @property
    def player_width(self):
        return hitbox_size(self.settings)[0]

    def update(self, dt):
        self._follow_size_setting()
        self.machine.update(dt)

    def _follow_size_setting(self):
        """Keep the enemy's size equal to settings.json's enemy size, still
        standing on its platform, so changing the size and pressing F5 takes
        effect straight away (otherwise it keeps the size it started the
        level with, and is drawn floating above or sunk into its platform)."""
        enemy = self.enemy
        size = self.tuning["size"]
        if enemy.size == size:
            return
        center_x = enemy.x + enemy.size / 2  # grow/shrink around its middle
        enemy.size = size
        left_end = self.platform["x"]
        right_end = self.platform["x"] + self.platform["width"] - size
        enemy.x = min(max(center_x - size / 2, left_end), right_end)
        enemy.y = self.platform["y"] - size

    def move(self, dt):
        """Move by vx, stopping at the platform's ends.

        Returns -1 if the left end was hit, 1 for the right end, 0 otherwise.
        """
        enemy = self.enemy
        left_end = self.platform["x"]
        right_end = self.platform["x"] + self.platform["width"] - enemy.size
        enemy.x += enemy.vx * dt
        if enemy.x <= left_end:
            enemy.x = left_end
            enemy.vx = 0.0
            return -1
        if enemy.x >= right_end:
            enemy.x = right_end
            enemy.vx = 0.0
            return 1
        return 0

    def player_on_platform(self):
        """The in-game player standing on this enemy's platform closest to it, or None."""
        on_platform = [player for player in self.players.values()
                       if player.in_play and player.standing_on == self.enemy.platform]
        if not on_platform:
            return None
        enemy_center = self.enemy.x + self.enemy.size / 2
        return min(on_platform, key=lambda player: abs(player.x + self.player_width / 2 - enemy_center))

    def touching_player(self):
        """An in-game player whose hitbox overlaps the enemy's square, or None.
        Players who just respawned (invulnerable) don't count."""
        enemy = self.enemy
        width, _ = hitbox_size(self.settings)
        for player in self.players.values():
            if not player.in_play or player.invulnerable:
                continue
            # The player's box right now (a thrown player is a smaller ball, see entities/player.py).
            top, height = collision_box(player, self.settings)
            if (player.x < enemy.x + enemy.size and player.x + width > enemy.x
                    and top < enemy.y + enemy.size and top + height > enemy.y):
                return player
        return None

    def is_on_or_above_platform(self, player):
        """True while the player is standing on the platform or in the air above it.

        Jumping (even right over the enemy) keeps the chase going. Walking or
        jumping off the side, or falling below the platform's top, ends it.
        """
        if not player.in_play:
            return False
        center = player.x + self.player_width / 2
        above_or_on = player.y + hitbox_size(self.settings)[1] <= self.platform["y"] + 1
        return self.platform["x"] <= center <= self.platform["x"] + self.platform["width"] and above_or_on
