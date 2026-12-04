"""Loads the game's sounds from assets/ once, at startup.

Everything is loaded a single time when the window opens and shared by
every screen and every player that uses it, instead of being loaded each
time it plays. Sounds need the audio device opened first
(init_audio_device()), so Game.run() creates this right after opening the
window and audio, and unload() frees them all before they close.

Characters and enemies are drawn as plain shapes for now (see ui/draw.py),
so there are no images to load yet.
"""

from pathlib import Path

from pyray import *

# src/core/assets.py -> parents[2] is the repository root.
ASSETS_DIR = Path(__file__).resolve().parents[2] / "assets"

# Sound name (used in code) -> file in assets/. Empty for now: the game
# already asks for a "jump" sound on every jump (states/playing.py), so
# adding e.g. "jump": "audio/jump.wav" here is all a jump sound needs.
SOUND_FILES = {}


class Assets:
    def __init__(self):
        # Sound name -> Sound, loaded once and played whenever needed.
        self.sounds = {}
        for name, file_name in SOUND_FILES.items():
            sound = load_sound(str(ASSETS_DIR / file_name))
            if sound.frameCount == 0:
                print(f"Could not load {file_name}; that sound will be silent.")
                continue
            self.sounds[name] = sound

    def play(self, name):
        """Play a loaded sound by name (e.g. "jump"); does nothing if it isn't loaded."""
        sound = self.sounds.get(name)
        if sound is not None:
            play_sound(sound)

    def unload(self):
        """Free every sound. Call once, before closing the audio device."""
        for sound in self.sounds.values():
            unload_sound(sound)
        self.sounds.clear()
