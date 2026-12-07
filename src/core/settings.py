"""Loads the JSON data files in data/.

The game calls these once at startup, so tuning values
can be changed by editing the files instead of the code. settings.json can
also be re-read while the game runs (F5, see reload_settings).
"""

import json
import sys
from pathlib import Path

# src/core/settings.py -> parents[2] is the repository root.
DATA_DIR = Path(__file__).resolve().parents[2] / "data"

# The player's volume levels (the settings screen), kept between launches.
# Written by the game itself, so it's not part of the repository (.gitignore).
# In a packaged build (sys.frozen) the data folder is unpacked fresh every
# launch, so the file goes next to the game's .exe instead.
VOLUME_FILE = "volume.json"
DEFAULT_VOLUME = {"sfx": 5, "music": 5}  # 0 to 5 (core/audio.py), 5 = the loudest


def load_json(file_name):
    """Read one JSON file from the data folder."""
    with open(DATA_DIR / file_name, encoding="utf-8") as file:
        return json.load(file)


def load_settings():
    """World, player, enemy, physics and display tuning values."""
    return load_json("settings.json")


def reload_settings(settings):
    """Re-read settings.json into the existing settings dict.

    The new values are copied into the same dict object (not a new one),
    so the game, the server and the physics, which all hold this dict, see
    them straight away without being told.

    Returns None on success, or an error message if the file couldn't be
    used; then the old values are kept so a typo can't crash the game.
    """
    try:
        new_settings = load_settings()
    except (OSError, json.JSONDecodeError) as error:
        return f"settings.json not reloaded: {error}"

    # Every value the game uses must still be there, or the next frame
    # would crash looking for it.
    for section, values in settings.items():
        for key in values:
            if key not in new_settings.get(section, {}):
                return f"settings.json not reloaded: missing \"{section}\" -> \"{key}\""

    for section, values in new_settings.items():
        settings.setdefault(section, {}).update(values)
    return None


def load_characters():
    """The list of selectable characters (id and display name)."""
    return load_json("characters.json")["characters"]


def _volume_path():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent / VOLUME_FILE
    return DATA_DIR / VOLUME_FILE


def load_volume():
    """The saved volume levels {"sfx": 0-5, "music": 0-5}, or the defaults
    (both 5) if nothing has been saved yet or the file is broken."""
    volume = dict(DEFAULT_VOLUME)
    try:
        with open(_volume_path(), encoding="utf-8") as file:
            saved = json.load(file)
        for key in volume:
            if isinstance(saved.get(key), int):
                volume[key] = max(0, min(saved[key], 5))
    except (OSError, ValueError, AttributeError):
        pass  # no file yet (or a broken one): use the defaults
    return volume


def save_volume(volume):
    """Save the volume levels (called whenever they change). If the file
    can't be written the game carries on; they just won't be remembered."""
    try:
        with open(_volume_path(), "w", encoding="utf-8") as file:
            json.dump(volume, file)
    except OSError as error:
        print(f"Could not save the volume: {error}")
