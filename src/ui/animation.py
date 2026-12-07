"""Which frame of their sprite the player shows.

The world picks the player's pose each frame (entities/player.py
choose_pose), so this only has to turn a pose into a frame (core/assets.py
SINGLE_FRAMES and CYCLES):

    idle         idle
    run          run1, run2, ... looping (as many as the character has)
    carry        carry
    carry_walk   carry_walk1, carry_walk2, ... looping
    jump / fall  jump / fall
    throw        throw

The cycles move on by distance, not time: one whole cycle (two steps, left
foot then right) every CYCLE_DISTANCE pixels moved, however many frames
the cycle has. So walking animates slower than running, the feet roughly
keep pace with the ground, and a character with an 8-frame cycle steps at
the same pace as one with 4 frames (just more smoothly).
"""

from entities.player import POSE_CARRY_WALK, POSE_RUN

CYCLE_POSES = (POSE_RUN, POSE_CARRY_WALK)  # poses that loop through numbered frames

CYCLE_DISTANCE = 88  # pixels moved per whole cycle (two steps): walking ~2.8 cycles a second, running ~5.6


class PlayerAnimator:
    """Remembers how far along their run cycle the player is."""

    def __init__(self):
        self.distance = 0.0  # pixels moved since they started running

    def update(self, player, dt):
        """Move the animation on by one frame (dt seconds)."""
        if player.pose in CYCLE_POSES:
            # Speed compared to the world under them (the scroller section
            # sliding them along doesn't make their legs move).
            self.distance += abs(player.vx - player.ground_vx) * dt
        else:
            self.distance = 0.0  # start the cycle from its first frame next time

    def frame_for(self, player):
        """(frame name, cycle progress) to draw the player with.

        For a cycle (run, carry_walk), cycle progress is how many whole
        cycles they've gone through (e.g. 2.25 = a quarter into the third);
        the drawing turns it into one of that character's frames (ui/draw.py
        draw_character_frame). For anything else it's 0."""
        if player.pose in CYCLE_POSES:
            return player.pose, self.distance / CYCLE_DISTANCE
        return player.pose, 0.0
