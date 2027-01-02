# Changelog

## 0.99.1 (beta) - 2 January 2027

### New

- Running lights: a light that jumps from lamp to lamp. Click where the lamps go, choose colour, speed and glow, and see
  it run in the 3D view. Actors > Running lights
- Particles: smoke, steam, fire, gas, sparks, torch fire and water, shown live before and after placing.
  Actors > Particles
- Play from here (F6): starts the game where the camera is
- Playtest options (Shift+F5) work in the rebuilt game: see which object, face and texture you look at, areas, scripts
  and collision, or play without enemies or weapons. F4 in the game marks what you look at, and the editor lists the
  marks when you close the game
- Autosave: a copy of unsaved work every 3 minutes, offered again if the editor did not close properly. Your level file
  is never touched
- Check models: finds faults in `.tpl` files that crash the game. Validate level (F8) looks at them too
- Turn a `.tpl` model into objects you can edit
- My own messages: write your own texts for a level
- Sequences in Animate parts, with bars on the timeline
- Camera views: keep views of a level and jump back to them
- Hide the selection (Ctrl+H), show only the selection (Shift+H), show everything again (Alt+H)
- Preview level lights (Shift+L): all lights on every wall, close to a bake without shadows
- 16 more classes in the Class box: blade traps, waterfalls, smoke, portals and more

### Better

- Grid snap: dragging moves things by whole steps from where they are. It used to pull the lowest corner onto the grid,
  so parts that were not on the grid slipped out of place. To grid (Ctrl+') still puts things on the grid
- Scale keeps the middle in place, both sides follow the mouse in whole steps, and thin objects snap too
- Several parts scale together as one piece
- Numbers typed in the side panel are used exactly as typed
- Big levels with effects and everything else shown run faster, and showing all ranges and links is about 12 times faster
- Undo also covers music, the cutscene camera, baking, Add mesh box, Add texture, and the size and facing of actors

### Fixed

- Saving writes a new file first, so a full disk or a crash cannot ruin the old level
- New and Open ask to save first, also for keys and scripts that were not applied yet
- Choosing another playtest exe emptied the settings
- Exporting a baked lightmap wrote only its first page
- Clicking a light is reliable, and no longer changes how a baked level looks
- Dragging inward in Scale could make the object bigger again

## 0.99 (beta)

The full list is in the editor's Help menu.

### New

- Level projects: every level in its own folder in `mods`, with its textures, lightmaps and sounds. Playtest copies them
  into the game, they can be taken out again, shared as a zip or exported to a folder
- F5 plays in the rebuilt game (WillRock_game.exe), which behaves like Will Rock 1.2. The test build is still there
- Extra files window: which side files are saved, where, and which go along when you share
- Mesh tools: bevel, loop cut, cut with a plane, subdivide, curved extrude, inset, bend, twist, mirror, pipes and more
- Draw areas by clicking their corners, with spawn areas and places enemies walk to
- Visibility rooms, with the links between them worked out for you
- Water, lava and acid: drawn, or filled into a pool with one click
- Cut out a shape, dig a pit
- Prefabs, and parts taken from any level: doors, lifts, breaking steps, scenery
- Makers for buttons, levers, lifts, sliding doors, breakable walls, altars and jump pads
- Find box, themes, flight paths of trampolines and catapults
- Flags window, and editing of actors: name, class, place, scale
- Models: add any `.tpl` to a level, pick its skin and starting animation, let it hold a weapon or item
- Animator: key a model's bones, start from its rest pose, preview with one key, save as a new animation
- Connect window: this button opens that door, this area starts that cutscene, without writing a script by hand
- Waves with different enemies, groups that run together, and help for every pickup
- A grid that fits turned levels, and Straighten to grid for objects and prefabs
- Merge the picked faces into one object (Ctrl+J)
- Offer to fix a texture that would not repeat

### Better

- Playtest skips the intro videos, and Esc closes the game
- An accidental double click no longer drops the selection, and faces can be picked on several objects
- Fewer buttons and gaps in the toolbar
- Lightmaps: dark blotches around beams and trims are gone, a new page is added when one is full;
  light runs smoothly over ground, rocks and columns, and shadows have soft edges
- Big levels draw several times faster and open about three times faster
- Rotated objects keep their shape when stretched, moved or duplicated

### Fixed

- Scripts with odd characters in them (two areas in lev_10_1_lava) looked empty and were lost when saving
- Joined objects with several materials no longer break the level in the game
- Saving no longer drops doors, water and other templates when their list cannot be rebuilt
