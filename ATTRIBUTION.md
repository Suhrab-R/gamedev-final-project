# Attribution

This file records all generative-AI assistance and all external material used in this project. It will be updated as the project develops.


## Assets
| asset (file) | source (URL) | author | licence | changes you made (with/without AI) |
|---|---|---|---|---|
| `assets/sprites/characters/knight/`, `ninja/`, `robot/`, `wizard/` (every frame, blue and red) | none: made for this game from my own prompts with OpenAI ChatGPT (the idle sprites and the running and carrying sheets) and Google Gemini (the jump, fall, throw and carry poses) | Suhrab Roeen, using ChatGPT and Gemini | my own AI-generated art | Anthropic Claude (Claude Code) cut the frames out of the generated sheets, removed the backgrounds, resized them and matched their colors to the idle sprites, made the red versions from the blue ones, and lined the frames up so the running looks steady. It also redrew the robot's front arm so it swings while running. |
| `assets/sprites/enemies/goblin/goblin_idle.png`, `assets/sprites/enemies/goblin_chaser/goblin_chaser_idle.png` | none: made for this game from my own prompt with OpenAI ChatGPT | Suhrab Roeen, using ChatGPT | my own AI-generated art | Anthropic Claude (Claude Code) cut the two goblins out of the middle row of the generated sheet, removed the background and shrank them to pixel-art size. |
| `assets/sprites/effects/exclamation.png` | none: made for this game | Anthropic Claude (Claude Code) | made for this game | Drawn pixel by pixel by Claude at my request, to show over a goblin that is chasing the player. |
| `assets/fonts/Fredoka-SemiBold.ttf`, `assets/fonts/Fredoka-Bold.ttf` (licence in `assets/fonts/OFL.txt`) | https://fonts.google.com/specimen/Fredoka | The Fredoka Project Authors | SIL Open Font License 1.1 | Anthropic Claude (Claude Code) made the fixed SemiBold and Bold font files from Google Fonts' variable Fredoka file; the letter shapes are unchanged. |




## Code

| Assistant | File(s) | How it was used |
| --- | --- | --- |
| OpenAI Codex | `src/main.py` | Created the basic Python + Raylib starter file, converting the supplied Odin/Raylib code from the discord to Python |
| Anthropic Claude | `docs/gdd.md` | Filled in the provided GDD template fields after being given an extensive knowledge about the ideas and plans for the game. Afterwards a good amount of the fields were edited by myself, **Suhrab Roeen**. Claude was mainly used to create the structure |
| Anthropic Claude (Claude Code) | `src/main.py` | Rewrote the starter file into a single movable square (arrow keys/WASD, kept inside the window) with separate `update` and `render` functions and comments. |
| Anthropic Claude (Claude Code) | `src/` (all packages), `src/main.py`, `data/settings.json`, `data/characters.json` | Built a game state machine with a character select state and a playing state, and loaded the tuning values and characters from JSON files. Organized `src/` into `core/`, `entities/`, `states/` and `ui/` packages. |
| Anthropic Claude (Claude Code) | `src/entities/physics.py` (new), `src/core/assets.py` (new), `src/core/game.py`, `src/core/settings.py`, `src/entities/player.py`, `src/states/`, `src/ui/draw.py`, `data/settings.json` | Replaced top-down movement with New Super Mario Bros. Wii-style platformer physics as I described them (walking and running speed-up, skids, air momentum, a jump that goes higher when held), with all values in `data/settings.json` and F5 to reload them while playing. Added an asset loader that loads everything once at startup, and the WASD / SPACE / SHIFT controls. |
| Anthropic Claude (Claude Code) | `src/entities/player.py`, `data/characters.json` | Added a fourth selectable character. |
| Anthropic Claude (Claude Code) | `src/entities/enemy.py` (new), `src/entities/physics.py`, `src/entities/player.py`, `src/states/playing.py`, `src/ui/draw.py`, `data/settings.json` | Built the CP4 enemy from my design: it patrols its platform and switches to chasing the player when they land on it (steering toward them and braking under them), run by the game's state machine class. Added one-way platforms loaded from a level data file and enemy tuning values in the settings file. |
| Anthropic Claude (Claude Code) | `src/core/level.py` (new), `src/entities/`, `src/states/playing.py`, `src/ui/draw.py`, `src/core/game.py`, `data/settings.json` | Built a runner section from my design, where obstacles slide in from the right and speed up over time, with pits and its own movement values; also wrote a first obstacle layout for it, which I then rewrote. Added solid platforms, regular and chasing enemies, a goal flag, a progress tracker, see-through decorations, and a window that scales to fit any screen (F11 for fullscreen). |
| Anthropic Claude (Claude Code) | `src/entities/carry.py` (new), `src/entities/item.py` (new), `src/states/title.py` (new), `src/ui/menu.py` (new), `src/entities/`, `src/core/`, `src/states/`, `src/ui/draw.py`, `data/settings.json` | Built from my design: a New Super Mario Bros. Wii-style pick-up and throw on the L key (lift an item, then throw it forward, up or diagonally, or set it down) and stomping enemies by landing on them. Added a title screen (start, settings placeholder, quit). |
| Anthropic Claude (Claude Code) | `src/ui/animation.py` (new), `src/core/assets.py`, `src/core/game.py`, `src/core/level.py`, `src/entities/`, `src/states/playing.py`, `src/ui/draw.py`, `data/settings.json`, `data/characters.json` | Added my characters' and enemies' sprites with running, jumping and carrying animations, and a setting to resize the player. From my design: new items, moving platforms, and walls opened by pressure plates. |
| Anthropic Claude (Claude Code) | `src/core/world.py` (new), `src/states/how_to_play.py` (new), `src/states/win.py` (new), `src/ui/text.py` (new), `src/core/`, `src/entities/`, `src/states/`, `src/ui/`, `src/main.py`, `data/settings.json` | Turned the game into a single-player climb at my request, with the runner section moved inside the one level, cannons that shoot walking goblins, a higher bounce when holding jump on a stomp, knockback from enemies. Also added a pause menu, how-to-play and win screens, a timer, a progress bar, a sky background with clouds, and a new font and menu look. |

<!-- Example:
| Assistant name | File or feature | What the assistant generated, changed, explained, or helped debug. |
-->