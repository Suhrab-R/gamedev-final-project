# Sky High: Architecture

Sky High is written in Python with raylib (the `pyray` API). The code is in `src/`, split into four packages:

| Package | What it holds |
|---|---|
| `core/` | The window and main loop, the screen state machine, the game world and its rules, level loading, settings, pictures and sound |
| `states/` | One class per screen: title, character select, how to play, playing, settings, win |
| `entities/` | The things in the world (player, enemies, items) and how they move (physics, carrying, enemy AI) |
| `ui/` | Drawing: the sky, platforms, characters, menus, the HUD, text and animation |

The diagrams below are written in Mermaid, so GitHub and VS Code draw them from the text in this file.

## 1. Overview

How the parts connect. An arrow from A to B means "A uses B". Rectangles are code (its folder is in brackets); yellow cylinders are files on disk.

```mermaid
%%{init: {"themeVariables": {"lineColor": "#8a8a8a"}}}%%
flowchart TB
    game["Game (core/)<br/>window, main loop, canvas<br/>started by main.py"]

    sm["StateMachine (core/)<br/>the current screen"]
    setpy["settings.py (core/)<br/>reads and writes the JSON files"]

    menus["Title, CharacterSelect, HowToPlay,<br/>Settings, Win (states/)"]
    playing["PlayingState (states/)<br/>keys in, World step, draw, sounds"]

    world["World (core/)<br/>everything in the run<br/>and the game's rules"]
    level["level.py (core/)<br/>loads and checks the level"]
    ents["entities/<br/>Player, physics, carrying,<br/>Enemy + EnemyBrain, Item"]
    ui["ui/<br/>sky, platforms, menus,<br/>HUD, animation, text"]
    audio["Audio (core/)<br/>sounds, music, volume"]
    res["Assets + fonts (core/, ui/)<br/>loaded once at start"]

    cfg[("settings.json<br/>characters.json")]
    vol[("volume.json")]
    lvl[("level1.json")]
    files[("assets/<br/>sprites, sounds,<br/>music, fonts")]

    game --> sm
    game --> setpy
    game --> audio
    game --> res
    sm --> menus
    sm --> playing
    playing --> world
    playing --> level
    playing --> ui
    playing --> audio
    menus --> ui
    menus --> audio
    world --> ents
    world --> level
    ui --> res
    setpy --> cfg
    setpy --> vol
    audio --> setpy
    level --> lvl
    res --> files
    audio --> files

    classDef file fill:#fff4c2,stroke:#b8962e,color:#333
    class cfg,vol,lvl,files file
```

`World` doesn't use `Audio`. It lists what happened in `world.sound_events`, and `PlayingState` plays those sounds (see section 3).

## 2. Screens (game states)

`Game` keeps one `StateMachine` (`core/state_machine.py`). Each screen is a `GameState` with `enter`, `exit`, `update(dt)` and `render()`. Calling `states.change(new_state)` switches screens.

```mermaid
%%{init: {"themeVariables": {"lineColor": "#8a8a8a"}}}%%
flowchart LR
    title["Title"] -- "START GAME" --> select["Character select"]
    select -- "ENTER" --> howto["How to play"]
    howto -- "ENTER" --> playing["Playing"]
    playing -- "reach the flag" --> win["Win"]
    win -- "ENTER" --> title

    title -- "SETTINGS" --> settings["Settings"]
    settings -- "BACK" --> title
    title -- "QUIT" --> quit(["closes the game"])

    playing -- "R: new run" --> playing
    playing -- "ESC" --> pause{{"Pause menu<br/>(inside Playing)"}}
    pause -- "CONTINUE" --> playing
    pause -- "SETTINGS or<br/>HOW TO PLAY" --> side["Settings / How to play<br/>back_to = this run"]
    side -- "BACK: same run" --> pause
    pause -- "QUIT" --> title
```

- ESC goes back one screen: from character select to the title, and from how to play to character select. On the title screen ESC quits.
- The **pause menu** isn't a separate state. It's a `PauseMenu` (`ui/menu.py`) inside `PlayingState`, and the world doesn't step while it's open.
- When Settings or How to Play is opened from the pause menu, it gets the paused `PlayingState` as `back_to` and goes back to it. `PlayingState.enter()` only sets up the first time, so the run carries on where it was.
- Each state has a `music` attribute: `"menu"`, `"game"` or none. Every frame `Game` asks `Audio` to play the current state's music.

## 3. One frame

`Game.run()` is the main loop. Updating and drawing are kept separate: `update` changes the game, and `render` only draws it.

```mermaid
%%{init: {"themeVariables": {"lineColor": "#8a8a8a"}}}%%
flowchart TB
    start(["Frame starts: dt = time since last frame"]) --> keys["F11 / F5 checks (Game)"]
    keys --> update["states.update(dt): the current screen"]
    update --> music["audio.update_music(current screen's music)"]
    music --> render["states.render() onto the 1636x920 canvas"]
    render --> window["Canvas scaled into the window (black bars if the shape differs)"]
    window -- "next frame" --> start
```

While playing, `PlayingState.update` does this:

```mermaid
%%{init: {"themeVariables": {"lineColor": "#8a8a8a"}}}%%
flowchart TB
    pause{"Pause menu open?"} -- yes --> stop(["nothing moves"])
    pause -- no --> input["Read the keys (A/D, W/S, SPACE, SHIFT, L)<br/>world.set_input(...)"]
    input --> step["world.step(dt)"]
    step --> animate["PlayerAnimator picks the frame"]
    animate --> sounds["Play world.sound_events + footsteps"]
    sounds --> won{"world.finished?"}
    won -- yes --> win(["change to WinState"])
```

Order of the steps inside `World.step(dt)` (`core/world.py`):

```mermaid
%%{init: {"themeVariables": {"lineColor": "#8a8a8a"}}}%%
flowchart TB
    a["1. Scroller section: slide its world,<br/>who is in it moves with it"] --> b
    b["2. Mechanisms: moving platforms carry riders,<br/>plates pressed, walls open/close"] --> c
    c["3. Platforms in view<br/>(only these are checked for collisions)"] --> d
    d["4. step_player: run/jump physics + collisions"] --> e
    e["5. update_carrying: pick up / throw,<br/>then the free items fall and land"] --> f
    f["6. Camera follows the player (dead zone)"] --> g
    g["7. Enemies: chaser/regular brains,<br/>walkers, spawner cannons"] --> h
    h["8. Stomps (landing on an enemy),<br/>then touches (knockback)"] --> i
    i["9. Pose, timer, flag reached?"]
```

The world never plays sounds itself. It adds names like `"jump"` or `"stomp"` to `world.sound_events`, and `PlayingState` plays them. This keeps the game rules separate from raylib's audio, so a `World` can be stepped in a test with no window or sound device.

## 4. Enemy AI

Each chaser or regular goblin has an `EnemyBrain` (`entities/enemy.py`) that runs its own small `StateMachine`. It is the same class the screens use.

```mermaid
%%{init: {"themeVariables": {"lineColor": "#8a8a8a"}}}%%
flowchart LR
    spawn(["level start"]) --> patrol["PATROL<br/>walk at patrol_speed,<br/>turn at the platform's ends"]
    patrol -- "player lands on its platform<br/>(chasers only)" --> chase["CHASE<br/>seek the player, with 'arrive' braking<br/>(chase_speed, chase_acceleration,<br/>arrive_distance)"]
    chase -- "player left the platform" --> patrol
```

- **Regular** goblins only patrol.
- **Chasers** show a red "!" while chasing.
- **Walkers** come out of spawner cannons and have no brain. They walk one way, fall off edges and are removed once they leave the view.
- All the speeds are read from `settings.json` every frame, so F5 retunes them while the game runs.

## Design decisions

- **Entities are data in collections.** `World` keeps `enemies`, `enemy_brains` and `items` in dictionaries keyed by id. The level's platforms, walls, plates and spawners are lists loaded from `level1.json`. Adding content means editing the data file, not the code.
- **Tuning lives in data files.** The physics, enemy speeds, knockback, carry and throw strengths, and the audio mix all come from `settings.json`. F5 reloads it while the game runs. The scroller's speed ramp is in `level1.json`.
- **Assets are loaded once.** `Assets`, `Audio` and the fonts are created when the game starts and shared by every screen, and unloaded when it closes.
- **The world is kept apart from the screen.** `World` holds the rules and doesn't draw, read keys or play sounds. `PlayingState` connects it to the keyboard, the screen and the speakers.
- **Fixed canvas.** Everything is drawn at 1636×920 onto a render texture, which is then scaled to fit the window. The game looks the same on a 1080p laptop and a 1440p monitor, and F11 fullscreen just scales it up.
