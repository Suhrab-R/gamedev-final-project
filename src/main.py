"""Game entry point: python src/main.py (from the repository's folder).

The game starts on the title screen.
"""

from core.game import Game
from core.settings import load_characters, load_settings

# The level a run plays, in data/ (the level editor saves to it too).
LEVEL_FILE = "level1.json"


def main():
    settings = load_settings()
    characters = load_characters()
    Game(settings, characters, LEVEL_FILE).run()


if __name__ == "__main__":
    main()
