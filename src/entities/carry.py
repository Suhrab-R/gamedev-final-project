"""Picking up, carrying and throwing players and items, like New Super Mario Bros. Wii.

Controls (the key is L, so the other hand keeps moving, running and jumping):

    press L     while standing on something and touching (or right next to) a
                player or an item: lift it above your head. You can still
                walk, run and jump while carrying it.
    let go of L throw it. What's held at that moment picks the throw:
                    S held          set it down where you stand
                    W held          throw it straight up
                    W + A or D      throw it diagonally up, that way
                    otherwise       the normal throw: forward (the way you're facing)

Anyone can pick up anyone, teammates or opponents. A carried player can't
move; pressing jump (SPACE) carry.escape_presses times (3), at any speed,
breaks them free with a little hop. A thrown player has no control until
they land or hit a wall or ceiling (entities/physics.py). Thrown players
and items pass through other players without doing anything (for now).

Nobody can pick up a player who is carrying something or being carried,
so there are no towers of players.

While carrying, a player collides as one tall box covering them and what
they hold (entities/player.py collision_box), so a held player can't be
carried up through a platform. For the same reason nothing can be picked
up with something solid right above the carrier's head.

All the distances and speeds are in settings.json ("carry"), so they can be
retuned without touching the code. Only the host runs this (GameServer);
clients just draw everyone where the snapshots say.
"""

from core.level import rects_overlap
from entities.item import item_size
from entities.physics import overlaps_solid
from entities.player import hitbox_size

PLAYER = "player"
ITEM = "item"


def update_carrying(players, items, settings, platforms_by_team):
    """Run one frame of carrying, after the players have moved.

    players / items: the server's id -> Player / id -> Item dicts.
    platforms_by_team: team -> the platforms that team collides with this
    frame, to check there's room before letting go of something.
    """
    for player in players.values():
        if player.carried_by is not None:
            _try_to_escape(player, players, settings)

    for player in players.values():
        if player.carrying is not None and not player.grab_held:
            _let_go_by_keys(player, players, items, settings, platforms_by_team[player.team])

    for player in players.values():
        pressed = player.grab_held and not player.grab_was_held  # a fresh press of L
        if pressed and _can_pick_up(player):
            _pick_up_nearest(player, players, items, settings, platforms_by_team[player.team])
        player.grab_was_held = player.grab_held

    # Whatever is held goes on top of the holder's head, wherever they moved to.
    for player in players.values():
        thing = held_thing(player, players, items)
        if thing is not None:
            _put_above_head(player, thing, _size_of(player.carrying[0], thing, settings), settings)


def held_thing(player, players, items):
    """The Player or Item this player is carrying, or None."""
    if player.carrying is None:
        return None
    kind, thing_id = player.carrying
    return (players if kind == PLAYER else items).get(thing_id)


def drop_everything(player, players, items):
    """End any carrying this player is part of, leaving everything where it
    is: what they hold falls from their head, and if someone holds them,
    they're let go. Used when a player respawns, runs out of lives, leaves
    the game, or is moved by the level editor."""
    thing = held_thing(player, players, items)
    if thing is not None:
        thing.carried_by = None
        thing.vx = thing.ground_vx  # still compared to the (maybe moving) world
        thing.vy = 0.0
        if player.carrying[0] == PLAYER:
            thing.escape_presses_left = 0
            thing.thrown = False
    player.carrying = None
    if player.carried_by is not None:
        holder = players.get(player.carried_by)
        if holder is not None:
            holder.carrying = None
        player.carried_by = None
        player.escape_presses_left = 0
    player.thrown = False
    player.curled = False


# ----------------------------------------------------------------------
# Picking up
# ----------------------------------------------------------------------

def _can_pick_up(player):
    """Only a player standing on something with their hands free can pick
    something up (not mid-jump, not while carried or flying)."""
    return (player.in_play and player.on_ground and player.carrying is None and player.carried_by is None
            and not player.flying and not player.curled)


def _pick_up_nearest(carrier, players, items, settings, platforms):
    """Lift the closest player or item touching the carrier (or within
    carry.reach pixels of them), if there is one and there's room for it
    above the carrier's head (platforms: what the carrier collides with)."""
    width, height = hitbox_size(settings)
    reach = settings["carry"]["reach"]
    # The carrier's hitbox grown by reach on every side: anything overlapping it counts as touching.
    grab_x, grab_y = carrier.x - reach, carrier.y - reach
    grab_width, grab_height = width + 2 * reach, height + 2 * reach
    center_x, center_y = carrier.x + width / 2, carrier.y + height / 2

    candidates = []  # (distance squared between centers, kind, the thing)
    for other in players.values():
        if (other is carrier or not other.in_play or other.flying or other.carried_by is not None
                or other.carrying is not None):
            continue
        if rects_overlap(grab_x, grab_y, grab_width, grab_height, other.x, other.y, width, height):
            distance = (other.x + width / 2 - center_x) ** 2 + (other.y + height / 2 - center_y) ** 2
            candidates.append((distance, PLAYER, other))
    for item in items.values():
        if item.carried_by is not None or item.waiting:
            continue
        item_width, item_height = item_size(settings, item.kind)
        if rects_overlap(grab_x, grab_y, grab_width, grab_height, item.x, item.y, item_width, item_height):
            distance = ((item.x + item_width / 2 - center_x) ** 2
                        + (item.y + item_height / 2 - center_y) ** 2)
            candidates.append((distance, ITEM, item))
    if not candidates:
        return

    _, kind, thing = min(candidates, key=lambda candidate: candidate[0])
    thing_width, thing_height = _size_of(kind, thing, settings)
    if overlaps_solid(carrier.x + width / 2 - thing_width / 2, carrier.y - thing_height,
                      thing_width, thing_height, platforms):
        return  # a low ceiling: no room to lift it
    carrier.carrying = (kind, thing.id)
    carrier.held_height = thing_height  # their collision box grows by this much (entities/player.py)
    thing.carried_by = carrier.id
    thing.vx = thing.vy = 0.0
    thing.on_ground = False
    thing.standing_on = None
    if kind == PLAYER:
        # max(1, ...): with 0 in settings.json they'd never be able to escape.
        thing.escape_presses_left = max(1, settings["carry"]["escape_presses"])
        thing.thrown = False
        thing.curled = False  # lifted up whole, as an upright player
        thing.jump_rising = False
        thing.jump_buffer_left = 0.0
    print(f"Player {carrier.id} picked up {kind} {thing.id}.")


def _put_above_head(carrier, thing, thing_size, settings):
    """Place a carried thing centered on top of the carrier's head, moving
    with them."""
    width, _ = hitbox_size(settings)
    thing_width, thing_height = thing_size
    thing.x = carrier.x + width / 2 - thing_width / 2
    thing.y = carrier.y - thing_height
    thing.vx = carrier.vx
    thing.vy = 0.0
    thing.ground_vx = carrier.ground_vx
    if hasattr(thing, "facing"):  # a held player faces the way their holder faces (items don't face)
        thing.facing = carrier.facing


# ----------------------------------------------------------------------
# Escaping and letting go
# ----------------------------------------------------------------------

def _try_to_escape(player, players, settings):
    """A carried player breaks free after enough fresh presses of jump. They
    pop out of the holder's hands with a small hop and can move straight away."""
    if player.jump_held and not player.jump_was_held:
        player.escape_presses_left -= 1
    # The physics doesn't run for a carried player, so remember the button here
    # (otherwise the next press wouldn't count as fresh).
    player.jump_was_held = player.jump_held
    if player.escape_presses_left > 0:
        return
    holder = players.get(player.carried_by)
    if holder is not None:
        holder.carrying = None
    player.carried_by = None
    player.escape_presses_left = 0
    player.vy = -settings["carry"]["escape_hop_speed"]
    print(f"Player {player.id} broke free.")


def _let_go_by_keys(carrier, players, items, settings, platforms):
    """L was let go: set down, or throw up, diagonally or forward, depending
    on the direction keys held (see the top of this file)."""
    thing = held_thing(carrier, players, items)
    kind = carrier.carrying[0]
    carrier.carrying = None
    if thing is None:
        return  # it's gone (e.g. that player left the game)
    thing.carried_by = None
    carry = settings["carry"]
    thing_width, thing_height = _size_of(kind, thing, settings)
    _put_above_head(carrier, thing, (thing_width, thing_height), settings)  # where the carrier is now
    width, height = hitbox_size(settings)

    # Thrown things keep moving with whatever the carrier stands on (a
    # runner level's moving world), plus the throw.
    thing.ground_vx = carrier.ground_vx
    thing.vy = 0.0
    if carrier.input_y > 0:  # S: set it down
        thing.vx = carrier.ground_vx
        thrown = False
    elif carrier.input_y < 0 and carrier.input_x == 0:  # W: straight up
        thing.vx = carrier.ground_vx
        thing.vy = -carry["up_throw_speed"]
        thrown = True
    elif carrier.input_y < 0:  # W + A/D: diagonally up, that way
        direction = carrier.input_x
        if kind == PLAYER:
            thing.facing = direction  # faces the way they fly, and still does when they land
        thing.vx = (carrier.ground_vx + _forward_momentum(carrier, direction)
                    + direction * carry["diagonal_throw_speed_x"])
        thing.vy = -carry["diagonal_throw_speed_y"]
        thrown = True
    else:  # the normal throw: forward
        direction = carrier.input_x if carrier.input_x != 0 else carrier.facing
        if kind == PLAYER:
            thing.facing = direction  # faces the way they fly, and still does when they land
        momentum = _forward_momentum(carrier, direction)
        thing.vx = carrier.ground_vx + momentum + direction * carry["throw_speed_x"]
        # Like NSMBW, a throw from standing still goes out flat and drops
        # straight away; the faster the carrier moves, the more it's lifted
        # into an arc (all of throw_speed_y from walking speed up).
        lift = min(1.0, abs(momentum) / settings["physics"]["walk_speed"])
        thing.vy = -carry["throw_speed_y"] * lift
        thrown = True

    # A throw starts from above the carrier's head. Setting down, or a throw
    # with something solid right above the carrier (a low ceiling), starts
    # from where the carrier stands instead, feet on the same floor, so the
    # thing never ends up stuck inside a block.
    if not thrown or overlaps_solid(thing.x, thing.y, thing_width, thing_height, platforms):
        thing.x = carrier.x + width / 2 - thing_width / 2
        thing.y = carrier.y + height - thing_height

    if thrown:
        carrier.throw_pose_left = carry["throw_pose_seconds"]  # show the throw pose for a moment
    if kind == PLAYER:
        thing.escape_presses_left = 0
        thing.thrown = thrown  # no control until they land (entities/physics.py)
        thing.jump_was_held = thing.jump_held  # a jump held through the throw isn't a fresh press
    how = "set down" if not thrown else "threw"
    print(f"Player {carrier.id} {how} {kind} {thing.id}.")


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------

def _forward_momentum(carrier, direction):
    """How fast the carrier is moving in the throw's direction (compared to
    what they stand on), added to a sideways throw. Without it the throw
    always had the same speed, so a running carrier nearly kept up with what
    they threw and it landed right in front of them. Moving the other way
    (turning round to throw) adds nothing, so a backwards throw isn't weaker."""
    return direction * max(0.0, (carrier.vx - carrier.ground_vx) * direction)


def _size_of(kind, thing, settings):
    """(width, height) of a player's or an item's hitbox."""
    if kind == PLAYER:
        return hitbox_size(settings)
    return item_size(settings, thing.kind)
