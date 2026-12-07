"""Picking up, carrying and throwing items, like New Super Mario Bros. Wii.

Controls (the key is L, so the other hand keeps moving, running and jumping):

    press L     while standing on something and touching (or right next to)
                an item: lift it above your head. You can still walk, run
                and jump while carrying it.
    let go of L throw it. What's held at that moment picks the throw:
                    S held          set it down where you stand
                    W held          throw it straight up
                    W + A or D      throw it diagonally up, that way
                    otherwise       the normal throw: forward (the way you're facing)

While carrying, the player collides as one tall box covering them and what
they hold (entities/player.py collision_box), so the item can't be carried
up through a platform. For the same reason nothing can be picked up with
something solid right above the player's head.

All the distances and speeds are in settings.json ("carry"), so they can be
retuned without touching the code.
"""

from core.level import rects_overlap
from entities.item import item_size
from entities.physics import overlaps_solid
from entities.player import hitbox_size


def update_carrying(player, items, settings, platforms):
    """Run one frame of carrying, after the player has moved.

    items: the world's id -> Item dict. platforms: what the player collides
    with this frame, to check there's room before lifting or throwing.
    """
    if player.carrying is not None and not player.grab_held:
        _let_go_by_keys(player, items, settings, platforms)

    pressed = player.grab_held and not player.grab_was_held  # a fresh press of L
    if pressed and _can_pick_up(player):
        _pick_up_nearest(player, items, settings, platforms)
    player.grab_was_held = player.grab_held

    # What's held goes on top of the player's head, wherever they moved to.
    item = held_item(player, items)
    if item is not None:
        _put_above_head(player, item, item_size(settings, item.kind), settings)


def held_item(player, items):
    """The Item the player is carrying, or None."""
    if player.carrying is None:
        return None
    return items.get(player.carrying)


def drop_held(player, items):
    """Let go of whatever the player holds, leaving it where it is (it falls
    from their head). Used when they get hit or are moved by the level editor."""
    item = held_item(player, items)
    if item is not None:
        item.carried = False
        item.vx = item.ground_vx  # still compared to the (maybe moving) world
        item.vy = 0.0
    player.carrying = None


# ----------------------------------------------------------------------
# Picking up
# ----------------------------------------------------------------------

def _can_pick_up(player):
    """Only a player standing on something with their hands free can pick
    something up (not mid-jump, not while flying)."""
    return player.on_ground and player.carrying is None and not player.flying


def _pick_up_nearest(player, items, settings, platforms):
    """Lift the closest item touching the player (or within carry.reach
    pixels of them), if there is one and there's room for it above their head."""
    width, height = hitbox_size(settings)
    reach = settings["carry"]["reach"]
    # The player's hitbox grown by reach on every side: anything overlapping it counts as touching.
    grab_x, grab_y = player.x - reach, player.y - reach
    grab_width, grab_height = width + 2 * reach, height + 2 * reach
    center_x, center_y = player.x + width / 2, player.y + height / 2

    nearest = None
    nearest_distance = None
    for item in items.values():
        item_width, item_height = item_size(settings, item.kind)
        if not rects_overlap(grab_x, grab_y, grab_width, grab_height, item.x, item.y, item_width, item_height):
            continue
        # Distance squared between the two centers (no need for the square root to compare).
        distance = (item.x + item_width / 2 - center_x) ** 2 + (item.y + item_height / 2 - center_y) ** 2
        if nearest is None or distance < nearest_distance:
            nearest, nearest_distance = item, distance
    if nearest is None:
        return

    item_width, item_height = item_size(settings, nearest.kind)
    if overlaps_solid(player.x + width / 2 - item_width / 2, player.y - item_height,
                      item_width, item_height, platforms):
        return  # a low ceiling: no room to lift it
    player.carrying = nearest.id
    player.held_height = item_height  # the collision box grows by this much (entities/player.py)
    nearest.carried = True
    nearest.vx = nearest.vy = 0.0
    nearest.on_ground = False
    nearest.standing_on = None


def _put_above_head(player, item, size, settings):
    """Place a carried item centered on top of the player's head, moving with them."""
    width, _ = hitbox_size(settings)
    item_width, item_height = size
    item.x = player.x + width / 2 - item_width / 2
    item.y = player.y - item_height
    item.vx = player.vx
    item.vy = 0.0
    item.ground_vx = player.ground_vx


# ----------------------------------------------------------------------
# Letting go
# ----------------------------------------------------------------------

def _let_go_by_keys(player, items, settings, platforms):
    """L was let go: set down, or throw up, diagonally or forward, depending
    on the direction keys held (see the top of this file)."""
    item = held_item(player, items)
    player.carrying = None
    if item is None:
        return
    item.carried = False
    carry = settings["carry"]
    item_width, item_height = item_size(settings, item.kind)
    _put_above_head(player, item, (item_width, item_height), settings)  # where the player is now
    width, height = hitbox_size(settings)

    # Thrown things keep moving with the world under the player (the
    # scroller section's sliding world), plus the throw.
    item.ground_vx = player.ground_vx
    item.vy = 0.0
    if player.input_y > 0:  # S: set it down
        item.vx = player.ground_vx
        thrown = False
    elif player.input_y < 0 and player.input_x == 0:  # W: straight up
        item.vx = player.ground_vx
        item.vy = -carry["up_throw_speed"]
        thrown = True
    elif player.input_y < 0:  # W + A/D: diagonally up, that way
        direction = player.input_x
        item.vx = player.ground_vx + _forward_momentum(player, direction) + direction * carry["diagonal_throw_speed_x"]
        item.vy = -carry["diagonal_throw_speed_y"]
        thrown = True
    else:  # the normal throw: forward
        direction = player.input_x if player.input_x != 0 else player.facing
        momentum = _forward_momentum(player, direction)
        item.vx = player.ground_vx + momentum + direction * carry["throw_speed_x"]
        # Like NSMBW, a throw from standing still goes out flat and drops
        # straight away; the faster the player moves, the more it's lifted
        # into an arc (all of throw_speed_y from walking speed up).
        lift = min(1.0, abs(momentum) / settings["physics"]["walk_speed"])
        item.vy = -carry["throw_speed_y"] * lift
        thrown = True

    # A throw starts from above the player's head. Setting down, or a throw
    # with something solid right above the player (a low ceiling), starts
    # from where the player stands instead, on the same floor, so the item
    # never ends up stuck inside a block.
    if not thrown or overlaps_solid(item.x, item.y, item_width, item_height, platforms):
        item.x = player.x + width / 2 - item_width / 2
        item.y = player.y + height - item_height

    if thrown:
        player.throw_pose_left = carry["throw_pose_seconds"]  # show the throw pose for a moment


def _forward_momentum(player, direction):
    """How fast the player is moving in the throw's direction (compared to
    the world under them), added to a sideways throw. Without it the throw
    always had the same speed, so a running player nearly kept up with what
    they threw and it landed right in front of them. Moving the other way
    (turning round to throw) adds nothing, so a backwards throw isn't weaker."""
    return direction * max(0.0, (player.vx - player.ground_vx) * direction)
