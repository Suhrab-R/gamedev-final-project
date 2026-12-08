## Demo video: https://youtu.be/2yTlcS5ackw

# Sky High

A single-player 2D platformer about one long climb into the sky. Jump your way up floating platforms to the flag at the top, stomp goblins, and use weights and pressure plates to solve puzzles. There are no checkpoints, so a missed jump can drop you a long way back down. A timer tracks how long your climb takes.

Made in Python with [raylib](https://www.raylib.com/) for CSCI 4160U (Game Development).

## How to run

### Requirements

- Python 3.12 (tested on 3.12.10; 3.11 also works). Download it from [python.org](https://www.python.org/downloads/) or install it on macOS with `brew install python@3.12`.
- A keyboard. The game doesn't use the mouse or a controller.

### 1. Get the code

Clone the repo, or download it with **Code → Download ZIP** on GitHub and unzip it.

```bash
git clone https://github.com/Suhrab-R/sky-high.git
cd sky-high
```

### 2. Set up a virtual environment (first time only)

The virtual environment keeps the game's packages separate from everything else on your computer, so the versions can't conflict. The only package the game needs is `raylib` (listed in `requirements.txt`).

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**Windows (PowerShell)**

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If PowerShell says running scripts is disabled, run this once and then try again:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

### 3. Run the game

With the virtual environment active (you'll see `(.venv)` at the start of the prompt), run this from the repo's folder:

```bash
python src/main.py
```

The next time, you only need to activate the environment again (`source .venv/bin/activate` or `.venv\Scripts\Activate.ps1`) and run `python src/main.py`.

The game opens in a window sized to your screen. Press **F11** for fullscreen. The window can also be resized, and the game scales to fit.

## Controls

### Playing

| Key | Action |
|---|---|
| A / D | Move left / right |
| SHIFT (hold) | Run |
| SPACE | Jump (hold to jump higher) |
| Land on a goblin | Stomp it (hold SPACE as you land for a jump boost) |
| L (hold) | Pick up and carry items |
| Release L | Throw it forward |
| W + Release L | Throw it straight up |
| W + A or D + Release L | Throw it diagonally up |
| S + Release L | Set it down |
| R | Restart the climb from the bottom |
| ESC | Pause menu: continue, settings, how to play, or quit to the title screen |
| F11 | Fullscreen on / off |

### Menus

| Key | Action |
|---|---|
| W / S, A / D | Move the selection (A / D also picks - or + on the volume rows in Settings) |
| ENTER (or SPACE on character select) | Choose |
| ESC | Go back (quits from the title screen) |

After you pick a character, a how-to-play screen shows the controls with pictures, and you can open it again from the pause menu.

## Settings and saved data

- **Sound effect and music volume** are set in **Settings** (title screen or pause menu) and saved to `data/volume.json`, so they're kept between launches.
- **Tuning values** (movement and jump physics, enemy speeds, knockback, throw strength, sound levels and more) are in `data/settings.json`. Edit the file and press **F5** while the game is running to reload it, with no restart. Canvas size and frame rate only change after a restart.
- **The level** (platforms, enemies, items, walls, plates, cannons, the scrolling section and the flag) is in `data/level1.json`.

## Project layout

```
src/        the game's code (main.py starts it)
  core/       window and main loop, screens, the game world and its rules, level loading, settings, pictures and sound
  states/     one file per screen: title, character select, how to play, playing, settings, win
  entities/   the player, enemies and items, physics, carrying and throwing, enemy AI
  ui/         drawing: sky, platforms, menus, HUD, text, animation
assets/     sprites, sounds, music and fonts
data/       settings.json, characters.json, level1.json
docs/       design document (gdd.md), architecture diagram (architecture.md), postmortem (postmortem.md)
store/      store page (store.md), trailer and screenshots
```

## More

- [docs/gdd.md](docs/gdd.md): game design document
- [docs/architecture.md](docs/architecture.md): how the code fits together
- [docs/postmortem.md](docs/postmortem.md): postmortem
- [store/store.md](store/store.md): store page, trailer and screenshots
- [ATTRIBUTION.md](ATTRIBUTION.md): every third-party asset and all AI use
