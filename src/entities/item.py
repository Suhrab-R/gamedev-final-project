"""The Item entity: something lying in the level that the player can pick
up and throw (see entities/carry.py).

Items come from the level file's "items" list (core/level.py). There are
three kinds: "ball" (a green ball with no effect, for puzzles), "bomb" (grey)
and "stun" (an orange pill); bombs and stun pills have no effect yet. Each
kind has its own width x height hitbox (settings.json -> item -> the kind).

The game world (core/world.py) owns the Item objects and moves the ones
nobody is holding with entities.physics.step_item().
"""

from dataclasses import dataclass

from core.level import BALL


def item_size(settings, kind):
    """(width, height) of an item of this kind's hitbox, in pixels."""
    width, height = settings["item"][kind]
    return width, height


@dataclass
class Item:
    id: int
    kind: str = BALL
    x: float = 0.0  # top-left corner of the hitbox
    y: float = 0.0
    # Where the level file puts it, so it can go back there (see core/world.py).
    start_x: float = 0.0
    start_y: float = 0.0
    vx: float = 0.0  # pixels per second; positive is right / down
    vy: float = 0.0
    on_ground: bool = False
    standing_on: int | None = None  # index of the platform it rests on, if any
    # How fast the world under it is moving (like Player.ground_vx): once it
    # has landed it moves along with that.
    ground_vx: float = 0.0
    carried: bool = False  # held above the player's head
