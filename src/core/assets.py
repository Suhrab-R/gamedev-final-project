"""Loads the game's pictures and sounds from assets/ once, at startup.

Everything is loaded a single time when the window opens and shared by
every screen and every player that uses it, instead of being loaded each
time it's drawn or played. Textures need the window (OpenGL) and sounds the
audio device opened first, so Game.run() creates this right after opening
both, and unload() frees them all before they close.

Sprite files (one set of frames per character per team, one picture per enemy kind):
    assets/sprites/characters/<character id>/<character id>_<team>_<frame>.png
        e.g. characters/knight/knight_blue_idle.png, ninja/ninja_red_run2.png
        (the frames are listed in SINGLE_FRAMES and CYCLES below)
    assets/sprites/enemies/<enemy name>/<enemy name>_idle.png
        e.g. enemies/goblin/goblin_idle.png (see ENEMY_SPRITES below)
    assets/sprites/effects/exclamation.png  (over a chaser that is chasing)
Every character needs its idle frame; any other frame that's missing is
drawn as the idle one instead (see ui/animation.py).
Every sprite faces RIGHT; the game mirrors it to face left.
"""

from pathlib import Path

from pyray import *

from core.level import ENEMY_KINDS
from entities.player import TEAMS

# src/core/assets.py -> parents[2] is the repository root.
ASSETS_DIR = Path(__file__).resolve().parents[2] / "assets"
SPRITES_DIR = ASSETS_DIR / "sprites"

# The frames a character can have (see ui/animation.py for when each shows).
# Single pictures:
SINGLE_FRAMES = ("idle", "carry", "jump", "fall", "throw", "ball")
# Looping cycles, numbered from 1: run1.png, run2.png, ... as many as there
# are files (so a longer cycle needs no code change, just more pictures).
CYCLES = ("run", "carry_walk")
MAX_CYCLE_FRAMES = 16

# Enemy kind (as level files name it) -> the name of its picture.
ENEMY_SPRITES = {
    "regular": "goblin",
    "chaser": "goblin_chaser",
}

# Sound name (used in code) -> file in assets/. Empty for now: the game
# already asks for a "jump" sound on every jump (states/playing.py), so
# adding e.g. "jump": "audio/jump.wav" here is all a jump sound needs.
SOUND_FILES = {}


class Assets:
    def __init__(self, characters):
        """characters: the list from data/characters.json (each has an "id")."""
        # (character id, team) -> {name -> Texture for a single frame, or
        # name -> [Texture, ...] for a cycle}. A character without an idle
        # picture is left out and drawn as a plain rectangle.
        self.character_frames = {}
        for character in characters:
            character_id = character["id"]
            folder = SPRITES_DIR / "characters" / character_id
            for team in TEAMS:
                prefix = folder / f"{character_id}_{team}"
                idle = self._load_texture(Path(f"{prefix}_idle.png"))
                if idle is None:
                    continue
                frames = {"idle": idle}
                # Missing animation frames are fine: the idle one is shown instead.
                for name in SINGLE_FRAMES[1:]:
                    path = Path(f"{prefix}_{name}.png")
                    if path.exists():
                        texture = self._load_texture(path)
                        if texture is not None:
                            frames[name] = texture
                for name in CYCLES:
                    cycle = []
                    for number in range(1, MAX_CYCLE_FRAMES + 1):
                        path = Path(f"{prefix}_{name}{number}.png")
                        if not path.exists():
                            break  # the cycle is every numbered file up to the first gap
                        texture = self._load_texture(path)
                        if texture is not None:
                            cycle.append(texture)
                    if cycle:
                        frames[name] = cycle
                self.character_frames[(character_id, team)] = frames

        # Enemy kind ("regular" / "chaser") -> Texture.
        self.enemy_textures = {}
        for kind in ENEMY_KINDS:
            name = ENEMY_SPRITES[kind]
            texture = self._load_texture(SPRITES_DIR / "enemies" / name / f"{name}_idle.png")
            if texture is not None:
                self.enemy_textures[kind] = texture

        # The red "!" drawn over a chaser while it chases someone.
        self.chase_alert = self._load_texture(SPRITES_DIR / "effects" / "exclamation.png")

        # Sound name -> Sound, loaded once and played whenever needed.
        self.sounds = {}
        for name, file_name in SOUND_FILES.items():
            sound = load_sound(str(ASSETS_DIR / file_name))
            if sound.frameCount == 0:
                print(f"Could not load {file_name}; that sound will be silent.")
                continue
            self.sounds[name] = sound

    @staticmethod
    def _load_texture(path):
        """Load one picture, or return None (with a message) if it can't be."""
        if not path.exists():
            print(f"Missing picture {path}; drawing a plain shape instead.")
            return None
        texture = load_texture(str(path))
        if texture.id == 0:
            print(f"Could not load {path}; drawing a plain shape instead.")
            return None
        # Pixel art: keep every pixel a sharp square when it's scaled up
        # (bilinear filtering would blur the edges between pixels).
        set_texture_filter(texture, TextureFilter.TEXTURE_FILTER_POINT)
        return texture

    def character_frames_for(self, character_id, team):
        """{frame name -> Texture} for this character in this team's colors
        (always has "idle"), or None if it has no pictures."""
        return self.character_frames.get((character_id, team))

    def enemy_texture(self, kind):
        """The picture for this kind of enemy, or None."""
        return self.enemy_textures.get(kind)

    def play(self, name):
        """Play a loaded sound by name (e.g. "jump"); does nothing if it isn't loaded."""
        sound = self.sounds.get(name)
        if sound is not None:
            play_sound(sound)

    def unload(self):
        """Free every picture and sound. Call once, before closing the window and audio."""
        textures = list(self.enemy_textures.values())
        for frames in self.character_frames.values():
            for value in frames.values():
                textures.extend(value if isinstance(value, list) else [value])
        if self.chase_alert is not None:
            textures.append(self.chase_alert)
        for texture in textures:
            unload_texture(texture)
        self.character_frames.clear()
        self.enemy_textures.clear()
        for sound in self.sounds.values():
            unload_sound(sound)
        self.sounds.clear()
