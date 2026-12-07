"""Sound effects and music: loaded once at startup, played by name.

Every sound effect and music track is loaded a single time when the game
starts (Game.run, after the audio device opens) and shared by every screen,
like the pictures in core/assets.py. Screens just ask for a sound by name:
    game.audio.play("jump")

Sound effects (assets/sounds/, see SOUNDS below): a sound can have several
recordings of the same thing (e.g. five footsteps); each time it plays one
is picked at random, and some also get a slightly random pitch, so
something heard over and over (footsteps) doesn't sound robotic.

Music (assets/music/, see MUSIC below): one track plays at a time, looping.
Each screen says which track it wants with a "music" attribute ("menu",
"game" or None for silence) and Game calls update_music() every frame,
which switches track when the screen changes. (Music is streamed from the
file bit by bit instead of loaded whole, so raylib needs that call every
frame to keep feeding it.)

Volume: the player sets two levels from 0 to 5 on the settings screen
(states/settings.py), one for sound effects and one for music; they're
saved in a small file (core/settings.py save_volume) so they're kept the
next time the game starts. Level 5 (the default) plays at the loudest
volume in settings.json "audio" (sfx_volume / music_volume, a normal,
comfortable level, not full blast), and each level below that is quieter
(see level_gain). settings.json's master_volume scales everything.
"""

import random
from pathlib import Path

from pyray import *

from core.settings import save_volume

# src/core/audio.py -> parents[2] is the repository root.
ASSETS_DIR = Path(__file__).resolve().parents[2] / "assets"
SOUNDS_DIR = ASSETS_DIR / "sounds"
MUSIC_DIR = ASSETS_DIR / "music"

MAX_LEVEL = 5  # volume levels go from 0 (off) to this (the loudest)


def _numbered(prefix, count):
    """["prefix_000.ogg", "prefix_001.ogg", ...]: count numbered recordings."""
    return [f"{prefix}_{number:03d}.ogg" for number in range(count)]


# Sound name (used in the code) -> (files in assets/sounds/, volume, pitch spread).
#   volume: how loud this sound is compared to the others (0 to 1), to even
#     out recordings that are louder or quieter than the rest.
#   pitch spread: each play gets a random pitch up to this much higher or
#     lower (0.08 = +/-8%), for sounds heard many times in a row.
# Where the sounds come from: see ATTRIBUTION.md (Kenney.nl and
# OpenGameArt, all CC0; the flag's from Mixkit (free licence); the jump was
# made for this game: a square wave sweeping up in pitch, the classic
# platformer jump).
# Avoid sounds that are mostly deep bass (a soft thud, a low boom): laptop
# speakers and many headphones can't play those, so they come out silent.
SOUNDS = {
    # The player
    "step": (_numbered("footstep_grass", 5), 0.55, 0.08),       # each footstep while running
    "jump": (["jump.wav"], 0.3, 0.03),
    "stomp": (_numbered("impactPunch_medium", 5), 0.8, 0.06),   # landing on a goblin: a thump...
    "stomp_bounce": (["pepSound1.ogg"], 0.35, 0.05),            # ... and a springy bounce with it
    "hit": (_numbered("impactPunch_heavy", 5), 0.6, 0.06),      # a goblin knocking you back
    "pick_up": (["pluck_001.ogg"], 0.6, 0.0),
    "throw": (["cloth1.ogg"], 1.0, 0.06),
    "flag": (["mixkit-game-level-completed-2059.wav"], 0.4, 0.0),  # reaching the flag
    # The level
    "ball_land": (_numbered("impactSoft_medium", 5), 0.35, 0.08),  # a thrown ball hitting the ground
    "wall_open": (["doorOpen_000.ogg"], 0.45, 0.0),             # a retracting wall going away
    "wall_close": (["doorClose_000.ogg"], 0.45, 0.0),           # ... and coming back
    "plate_down": (["switch_003.ogg"], 0.5, 0.0),               # a pressure plate pressed
    "plate_up": (["switch_002.ogg"], 0.6, 0.0),                 # ... and let go
    "spawn": (["pop.wav"], 0.5, 0.06),                          # a cannon shooting out a goblin
    # Menus
    "menu_move": (["select_001.ogg"], 0.5, 0.0),                # the highlight moving
    "menu_select": (["confirmation_001.ogg"], 0.35, 0.0),       # ENTER on a button
    "menu_back": (["back_001.ogg"], 0.6, 0.0),                  # ESC / going back
}

# Sounds played lower (or higher) than they were recorded: 1 = as recorded,
# 0.75 = deeper. The cannon's pop, deeper, sounds more like a cannon.
BASE_PITCH = {"spawn": 0.75}

# Track name -> (file in assets/music/, volume compared to the other tracks).
# Both by Kevin MacLeod (incompetech.com), CC BY 4.0: see ATTRIBUTION.md.
MUSIC = {
    "menu": ("easy_lemon.mp3", 0.75),
    "game": ("floating_cities.mp3", 1.0),
}


def level_gain(level):
    """How loud a volume level (0 to 5) is, from 0 (silent) to 1 (level 5).

    Our ears hear loudness on a curve, not a straight line: with a straight
    line (level 1 = 20%) the low levels would all sound nearly as loud as
    each other. Raising it to the power 1.5 spreads the levels out more
    evenly: 1 = 9%, 2 = 25%, 3 = 46%, 4 = 72%, 5 = 100%."""
    return (max(0, min(level, MAX_LEVEL)) / MAX_LEVEL) ** 1.5


class Audio:
    def __init__(self, settings, volume):
        """settings: settings.json. volume: {"sfx": level, "music": level}
        (0 to 5) from core/settings.py load_volume."""
        self.settings = settings
        self.sfx_level = volume["sfx"]
        self.music_level = volume["music"]

        # Sound name -> [Sound, ...] (its recordings).
        self.sounds = {}
        for name, (files, _, _) in SOUNDS.items():
            loaded = [sound for sound in (_load_sound(SOUNDS_DIR / file) for file in files) if sound is not None]
            if loaded:
                self.sounds[name] = loaded

        # Track name -> Music (a stream that reads the file as it plays).
        self.music = {}
        for name, (file, _) in MUSIC.items():
            path = MUSIC_DIR / file
            if not path.exists():
                print(f"Missing music {path}; that track will be silent.")
                continue
            track = load_music_stream(str(path))
            if track.frameCount == 0:
                print(f"Could not load {path}; that track will be silent.")
                continue
            track.looping = True
            self.music[name] = track
        self.current_track = None  # the name of the track playing now (None = silence)

    # ------------------------------------------------------------------
    # Sound effects
    # ------------------------------------------------------------------

    def play(self, name):
        """Play a sound effect by name (see SOUNDS). Does nothing if it
        didn't load or the sound effect volume is 0."""
        recordings = self.sounds.get(name)
        if not recordings or self.sfx_level == 0:
            return
        _, volume, pitch_spread = SOUNDS[name]
        sound = random.choice(recordings)
        set_sound_volume(sound, volume * self.settings["audio"]["sfx_volume"] * level_gain(self.sfx_level))
        set_sound_pitch(sound, BASE_PITCH.get(name, 1.0) + random.uniform(-pitch_spread, pitch_spread))
        play_sound(sound)

    # ------------------------------------------------------------------
    # Music
    # ------------------------------------------------------------------

    def update_music(self, wanted):
        """Call every frame with the track the current screen wants ("menu",
        "game" or None). Starts it from the beginning if it isn't the one
        playing (stopping the old one), and keeps it streaming."""
        if wanted != self.current_track:
            if self.current_track in self.music:
                stop_music_stream(self.music[self.current_track])
            self.current_track = wanted
            if wanted in self.music:
                play_music_stream(self.music[wanted])
        if self.current_track in self.music:
            track = self.music[self.current_track]
            set_music_volume(track, MUSIC[self.current_track][1] * self._music_gain())
            update_music_stream(track)

    def _music_gain(self):
        return self.settings["audio"]["music_volume"] * level_gain(self.music_level)

    # ------------------------------------------------------------------
    # Volume levels (the settings screen)
    # ------------------------------------------------------------------

    def change_level(self, which, change):
        """Turn the "sfx" or "music" level up (change = 1) or down (-1),
        staying within 0 to 5, and save the new levels."""
        if which == "sfx":
            self.sfx_level = max(0, min(self.sfx_level + change, MAX_LEVEL))
        else:
            self.music_level = max(0, min(self.music_level + change, MAX_LEVEL))
        save_volume({"sfx": self.sfx_level, "music": self.music_level})

    def unload(self):
        """Free every sound and track. Call once, before closing the audio device."""
        for recordings in self.sounds.values():
            for sound in recordings:
                unload_sound(sound)
        self.sounds.clear()
        for track in self.music.values():
            stop_music_stream(track)
            unload_music_stream(track)
        self.music.clear()


def _load_sound(path):
    """Load one sound effect, or return None (with a message) if it can't be."""
    if not path.exists():
        print(f"Missing sound {path}; it will be silent.")
        return None
    sound = load_sound(str(path))
    if sound.frameCount == 0:
        print(f"Could not load {path}; it will be silent.")
        return None
    return sound
