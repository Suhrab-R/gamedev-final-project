"""Which frame of their sprite each player shows.

The host picks every player's pose each frame (entities/player.py
choose_pose) and sends it in snapshots, so this only has to turn a pose into
a frame (core/assets.py SINGLE_FRAMES and CYCLES):

    idle         idle
    run          run1, run2, ... looping (as many as the character has)
    carry        carry
    carry_walk   carry_walk1, carry_walk2, ... looping
    jump / fall  jump / fall
    throw        throw
    ball         ball, spinning fast the way they were thrown
    curled       ball, rolling as they move (landed in a gap too low to stand up)

The cycles move on by distance, not time: one whole cycle (two steps, left
foot then right) every CYCLE_DISTANCE pixels moved, however many frames
the cycle has. So walking animates slower than running, the feet roughly
keep pace with the ground, and a character with an 8-frame cycle steps at
the same pace as one with 4 frames (just more smoothly). Each screen does this itself
from the speed in the snapshots; nothing extra is sent.
"""

import math

from entities.player import POSE_BALL, POSE_CARRY_WALK, POSE_CURLED, POSE_RUN

CYCLE_POSES = (POSE_RUN, POSE_CARRY_WALK)  # poses that loop through numbered frames

CYCLE_DISTANCE = 88  # pixels moved per whole cycle (two steps): walking ~2.8 cycles a second, running ~5.6
BALL_SPIN_SPEED = 1800  # degrees per second a thrown (curled-up) player spins (5 turns a second)
# A curled player rolls instead: it turns as far as a wheel this wide would
# for the distance moved (360 degrees per circumference), so it stops when they stop.
ROLL_DIAMETER = 30  # pixels
ROLL_DEGREES_PER_PIXEL = 360 / (math.pi * ROLL_DIAMETER)


class PlayerAnimator:
    """Remembers, per player, how far along their run cycle they are and
    how far their ball has spun."""

    def __init__(self):
        self.distance = {}  # player id -> pixels moved since they started running
        self.spin = {}  # player id -> degrees the ball has turned

    def update(self, players, dt):
        """Move every player's animation on by one frame (dt seconds)."""
        for player in players:
            # Speed compared to what they stand on (a moving runner
            # platform carrying you doesn't make your legs move). On the host
            # these are the server's own players, so ground_vx is real; a
            # client's vx is already relative and its ground_vx is 0.
            speed = player.vx - player.ground_vx
            if player.pose in CYCLE_POSES:
                self.distance[player.id] = self.distance.get(player.id, 0.0) + abs(speed) * dt
            else:
                self.distance[player.id] = 0.0  # start the cycle from its first frame next time
            if player.pose == POSE_BALL:
                # Spin forwards: clockwise when flying right, anticlockwise left.
                direction = (1 if speed > 0 else -1) if speed != 0 else player.facing
                self.spin[player.id] = (self.spin.get(player.id, 0.0) + direction * BALL_SPIN_SPEED * dt) % 360
            elif player.pose == POSE_CURLED:
                # Roll: speed is signed, so it rolls clockwise going right.
                self.spin[player.id] = (self.spin.get(player.id, 0.0) + speed * dt * ROLL_DEGREES_PER_PIXEL) % 360
            else:
                self.spin[player.id] = 0.0

        # Forget players who have left.
        ids = {player.id for player in players}
        for table in (self.distance, self.spin):
            for player_id in list(table):
                if player_id not in ids:
                    del table[player_id]

    def frame_for(self, player):
        """(frame name, cycle progress, rotation in degrees) to draw this player with.

        For a cycle (run, carry_walk), cycle progress is how many whole
        cycles they've gone through (e.g. 2.25 = a quarter into the third);
        the drawing turns it into one of that character's frames (ui/draw.py
        draw_character_frame). For anything else it's 0."""
        if player.pose in CYCLE_POSES:
            return player.pose, self.distance.get(player.id, 0.0) / CYCLE_DISTANCE, 0.0
        if player.pose in (POSE_BALL, POSE_CURLED):
            return "ball", 0, self.spin.get(player.id, 0.0)
        return player.pose, 0, 0.0
