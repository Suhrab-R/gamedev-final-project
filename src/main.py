"""Game entry point.

Everyone starts on the title screen. Only a game started with --host offers
HOST there (that computer runs the server everyone else connects to); every
player can JOIN LOBBY by typing or pasting the host's address:
    python src/main.py --host                   # the title screen offers HOST
    python src/main.py                          # join from the title screen
    python src/main.py --server 192.168.1.20    # the join box starts with this address
"""

import argparse

from core.game import Game
from core.settings import load_characters, load_settings

# Level files in data/. Everyone waits in the lobby (a flat area to practice
# moving in) until the host presses ENTER. Then the levels are played in this
# order: when someone reaches a level's flag, everyone goes on to the next one.
LOBBY_LEVEL = "lobby.json"
LEVELS = ["level1.json", "level2.json"]


def main():
    settings = load_settings()
    characters = load_characters()

    parser = argparse.ArgumentParser(description="Host or join a game.")
    parser.add_argument("--host", action="store_true",
                        help="offer HOST on the title screen (host the game on this computer)")
    parser.add_argument("--server", default="",
                        help="the host's address to start the join screen's box with")
    parser.add_argument("--port", type=int, default=settings["network"]["port"],
                        help="port to host on, and to join when the address has none (default from data/settings.json)")
    args = parser.parse_args()

    # Only the host reads the level files; it sends each level to everyone else.
    Game(settings, characters, args.port, args.host, LOBBY_LEVEL, LEVELS, args.server).run()


if __name__ == "__main__":
    main()
