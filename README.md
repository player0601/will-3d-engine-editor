# Will 3D Engine Editor

A level editor for **Will Rock** (Saber Interactive, 2003). It opens the game's own levels (`.lg`), changes them or
starts new ones, bakes the light and starts the level in the game with one key.

**Version 0.99 (beta).** You need your own copy of Will Rock. No game models, textures, sounds or levels are included.

<!-- a screenshot of the editor: put it in docs/images and write ![The editor](docs/images/editor.jpg) here -->

## What it does

- **Building:** boxes, planes, stairs, arches, tubes and terrain, with bevel, loop cut, extrude, bend, mirror and more
- **Gameplay:** draw areas where enemies appear, place enemies and items, make doors, lifts, buttons, traps, jump pads
- **Water, lava and acid:** click inside a pool and it fills up to the walls
- **Light:** bakes lightmaps, on all processor cores
- **Cutscenes and animation:** key the camera and objects, with curves, sound and music
- **Models:** put any of the game's models in a level, choose the skin and starting animation, and make new animations
- **Speed:** visibility rooms, so big levels run well
- **Parts:** take doors, lifts and scenery out of the game's levels and use them in yours
- **Playtest:** F5 starts your level
- **Projects:** a level with its own textures and sounds in one folder, shared as a zip

## Install

1. Download the zip from [Releases](../../releases) and unzip it, for example in Documents (not in Program Files).
2. Install [Python 3.13, 64-bit](https://www.python.org/downloads/windows/) and tick **Add python.exe to PATH**.
3. Double-click `install.bat`. It downloads numpy, Pillow, PyOpenGL, pyopengltk and pygame.
4. Double-click `run_editor.bat`.
5. The first time: **Game > Set game folder...** and choose the Will Rock folder.

If something goes wrong, see the end of [readme.txt](readme.txt).

## Your first change

1. **File > Open**, pick a level from the `scenes` folder, and save it under a new name straight away.
2. Add a box and drag it where you want it.
3. Click a texture in the Textures tab to put it on the box.
4. Bake the lightmap, so the box is lit like the rest.
5. Press **F5** to play.

The **Help** menu has all the keys and longer guides.

## From the source

The release zip has three extra files that are not in the repository:

- `wr_bakefast.dll` makes light baking fast. Without it, baking still works, only slowly. To build it (64-bit GCC):

  ```sh
  gcc -O3 -ffp-contract=off -std=c11 -shared -static -s -o wr_bakefast.dll wr_bakefast.c
  ```

- `box_test\WillRock_game.exe` is what F5 starts: the rebuilt game from the
  [Will Rock source reconstruction](https://github.com/player0601/WillRock-Reconstruction).
- `box_test\box_test.exe` checks the level first, and is the test build with debug info. Without it, F5 does not work.

The editor starts with `python wr_lgedit.py`.

## Known limits

- The F5 game is a rebuild of the real one, so try your level in the original too.
- Python newer than 3.13 may not work yet, because of pygame.

What changed: [CHANGELOG.md](CHANGELOG.md).

## Legal

[MIT licence](LICENSE) for the editor. Will Rock is (c) Saber Interactive / Ubisoft; this is a fan project, not
affiliated with or endorsed by either. Levels made from the game's own levels contain their work.
