WILL 3D ENGINE - EDITOR  v0.99.1 (beta)
Level editor for Will Rock
==============================================================

WHAT YOU NEED
--------------------------------------------------------------
- Windows 10 or 11
- Will Rock installed (the folder with bin, scenes and textures)
- Python 3.13, 64-bit. Newer versions may not work, because one
  of the needed packages (pygame) may not support them yet.
- Internet, once, for the install step


HOW TO INSTALL
--------------------------------------------------------------
1. Unzip the whole folder somewhere you can write to, like
   Documents or the Desktop. Not inside Program Files, and don't
   start it from inside the zip.

2. Install Python 3.13 from
      https://www.python.org/downloads/windows/
   Pick a 3.13 version, "Windows installer (64-bit)".
   In the first window tick "Add python.exe to PATH", then click
   Install Now.

3. Double-click  install.bat
   It downloads what the editor needs: numpy, Pillow, PyOpenGL,
   pyopengltk and pygame. Wait until it says it is done.


HOW TO RUN
--------------------------------------------------------------
1. Double-click  run_editor.bat
   A black window opens too. Leave it open, it shows errors.

2. The first time: Game > Set game folder...
   Choose your Will Rock folder, the one that has bin, scenes and
   textures inside. The editor remembers it.

3. File > Open, and pick a level (.lg) from the scenes folder.
   Make a copy of an original level before you change it, and save
   your own levels under a new name.

4. Press F5 to play the level, or F6 to start where the camera is.
   F5 starts WillRock_game.exe, the rebuilt game. It runs from a
   folder called editor_play in your game folder, with its own
   settings and saves. File > Playtest options has the test build,
   which can start at the camera and show debug info.


GOOD TO KNOW
--------------------------------------------------------------
- Unsaved work is copied to the autosave folder every 3 minutes:
  File > Open an autosaved copy.
- File > Level projects keeps a level with its own textures and
  sounds in one folder, and makes a zip to share.
- Help menu: start here, all the keys, and what is new.
- Actors > Make buttons, lifts, altars and more
    Make a button, lift, sliding door or breaking wall from the
    object you selected, or place an altar, jump pad, catapult...
- Place one / Place several
    "Place one" stops after one click. "Place several" goes on
    until you press Esc. R turns it, PageUp and PageDown raise and
    lower it.
- Actors > Connect what is selected
    Choose what a button, door or trigger starts.
- Bake the lightmap again after you add objects, or they stay
  unlit.


IF SOMETHING GOES WRONG
--------------------------------------------------------------
"Python was not found"
    Install Python again and tick "Add python.exe to PATH".

"No module named ..."
    Run install.bat again.

install.bat shows an error about pygame or numpy
    You probably have a different Python version. Install 3.13.

The 3D view is flat, seen from the top
    pyopengltk is missing. Run install.bat again.

Everything is white or has no textures
    Set the game folder: Game > Set game folder...

Windows warns about box_test.exe or WillRock_game.exe
    They are not signed, so Windows doesn't know them. They are
    only used for F5. The editor works without them.

Start over with fresh settings
    Close the editor and delete wr_lgedit_config.json.


UPDATING FROM AN OLDER VERSION
--------------------------------------------------------------
Unzip into a new folder. To keep your settings and prefabs, copy
wr_lgedit_config.json and the prefabs folder from the old one.
