"""The Item entity: something lying in the level that players can pick up
and throw (see entities/carry.py).

Items come from the level file's "items" list (core/level.py). There are
three kinds: "ball" (a green ball with no effect, for puzzles), "bomb" (grey)
and "stun" (an orange pill); bombs and stun pills have no effect yet. Each
kind has its own width x height hitbox (settings.json -> item -> the kind).

The host's server owns the real Item objects and moves them with
entities.physics.step_item(). Clients keep copies built from snapshots and
only draw them.
"""

from dataclasses import dataclass

from core.level import BALL


def item_size(settings, kind):
    """(width, height) of an item of this kind's hitbox, in screen pixels."""
    width, height = settings["item"][kind]
    return width, height


@dataclass
class Item:
    id: int
    kind: str = BALL
    x: float = 0.0  # top-left corner of the hitbox (same coordinates as players)
    y: float = 0.0
    # Server only from here down.
    # Where the level file puts it (level coordinates: a runner level's
    # course x), so the level can put it back there when it starts over.
    start_x: float = 0.0
    start_y: float = 0.0
    vx: float = 0.0  # pixels per second; positive is right / down
    vy: float = 0.0
    on_ground: bool = False
    standing_on: int | None = None  # index of the platform it rests on, if any
    # How fast what it rests on is moving (like Player.ground_vx): once it
    # has landed it moves along with that.
    ground_vx: float = 0.0
    carried_by: int | None = None  # id of the player holding it above their head
    # Runner levels: True until the course has scrolled it onto the screen.
    # Until then it just waits at its spot on the course (no physics), so it
    # can't fall while the platform under it is still far off screen.
    waiting: bool = False
