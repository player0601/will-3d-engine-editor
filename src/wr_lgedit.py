"""
wr_lgedit.py - Will Rock .lg LEVEL EDITOR (v1)

A companion to the Will Rock TPL/LG viewer. Where the viewer only *shows*
levels, this edits them: place and snap mesh boxes, assign textures, add domain
trigger volumes, place SNIA anchors/actors, and write the entity property-sheet
"scripts" ([TELEPORT], [DOMAIN], [ON_COMPLETE], [BUTTON], [TRAMPOLINE], …) that
drive the game. Saving goes through the same obj_to_lg writer that already
produces in-game-loadable files, so what you build here loads in the game.

----------------------------------------------------------------------------
HOW IT'S PUT TOGETHER
----------------------------------------------------------------------------
  wr_lgedit_core.py   the document model (EditorDoc) + the byte-accurate LG
                      reader and the obj_to_lg-backed writer. All format
                      knowledge lives there; this file is only UI.
  obj_to_lg.py        the proven chunk serializer (imported by the core).
  tpl_parser_ver4.py  the viewer's parser - NOT imported at runtime (it needs
                      OpenGL/PIL/numpy); the core inlines the few byte scans it
                      needs so the editor runs headless-friendly.

----------------------------------------------------------------------------
THE VIEWPORT (left)
----------------------------------------------------------------------------
An OpenGL fly-through view of the level. Improved camera vs. the viewer:

  Look around ...... Right-drag
  Fly .............. W/A/S/D + Space/C while the RIGHT button is held.
                     Shift sprints, Ctrl creeps. Motion accelerates and
                     coasts; it is integrated on a 16 ms timer rather than
                     stepped once per key repeat.
  Fly speed ........ Mouse wheel
  Pan .............. Middle-drag
  Select ........... Left-click. Shift+click toggles one thing in or out of
                     the selection; Ctrl+drag rubber-bands; Ctrl+Shift+drag
                     rubber-bands additively; Alt+click sees domains only.
  Frame all / sel .. F / G, and the Frame / Top / Iso buttons

Undo / Redo ....... Ctrl+Z / Ctrl+Y (or Ctrl+Shift+Z), and Edit ▸ Undo / Redo,
                    which names the operation and greys itself out when the
                    stack is empty. Every viewport transform - move, rotate,
                    scale, on objects, SNIAs, lights and LPTA meshes - is one
                    undo step.

Every shortcut goes through ONE dispatcher keyed on the PHYSICAL key, not on
forty literal bindings and not on the keysym. Two bugs died there. Caps Lock
turns the keysym "z" into "Z", so <Control-z> silently stopped firing and the
next Ctrl+Y correctly reported "nothing to redo". And a non-Latin keyboard
layout - Russian, Serbian, any of them - makes the keysym Cyrillic, so not one
letter shortcut fired and WASD stopped flying the camera. keysym is the
CHARACTER; event.keycode is the KEY, and for the letter and digit block it
keeps its US value under every layout (X11 evdev codes, Windows virtual-key
codes). Tools ▸ Keyboard shortcuts lists every binding and rebinds any of
them; the bindings are data, which is what made that possible.

THERE IS NO ORBIT AND NO WHEEL ZOOM. Right-drag to look and WASD to fly is one
camera and it covers everything; orbiting a focus point you cannot see is the
other, and having both meant the same gesture did different things depending on
a mode with nothing on screen to show it. The wheel therefore has ONE meaning
at all times: it sets the fly speed.

What is left is measured rather than guessed:
  * Panning went through a bare dist*0.0018, which took no account of the field
    of view or the height of the window, so the same drag moved the scene by
    different amounts on different displays. It is now exact: one pixel of
    mouse travel is one pixel of scene travel at the focus plane.
  * Fly speed was dist*0.06 - but `dist` does not change while you fly, so the
    stride was frozen at whatever it happened to be when you started. It is a
    speed you set with the wheel now, scaled by the level's own size, so the
    default is sane in a corridor and in a canyon alike.
  Frame all ........ F            (fit the whole level in view)
  Frame selection .. G
  Top / Front / Side 1 / 2 / 3   (snap to orthographic views)

Marker layers - each has its own toggle, and the View menu shows which are on:
  Grid ............. ' (quote)
  Domains .......... D           (the cyan trigger volumes)
  SNIA gizmos ...... S           (anchors, spawns, item and actor placements)
  Light gizmos ..... L
  LPTA actors ...... A
  Level lights ..... Shift+L     (preview the level's own lighting)
  SNIA facing ...... View ▸ SNIA facing arrows
  Pick domains only  Shift+D     (or hold Alt while clicking)

Each SNIA draws an arrow along the direction the engine will read from it.
Player spawns (`start_pos*`) are drawn green, so you can see which way the
player will be looking without loading the level. Moving or rotating a SNIA
also re-places any LPTA actor it instances - the viewport picks the change up
on the next frame, because the instance matrix is what positions the actor's
meshes, not the template.

Gizmos are drawn at a fixed SCREEN size, so a marker is the same size however
far away it is - near ones no longer swamp the view and zooming out no longer
turns a populated level into a solid mat of stars. Unselected markers are drawn
small and dim; the selected one is full size, amber, and always on top.
View ▸ Gizmo size… sets the pixel size; View ▸ Dim unselected gizmos turns the
dimming off.

Transparency and the object-name flags are honoured, because in Saber3D both
live in places an editor easily misses. A texture's own alpha channel decides
whether a surface blends (View ▸ Texture transparency, Shift+T): solids draw
first, blended surfaces are then sorted back-to-front with depth writes off,
and a hard mask is alpha-tested in the solid pass instead. Without that, a
DXT3/DXT5 cut-out composites over whatever was in the frame at the time and
then rejects the wall behind it on depth - which is the "black background"
those textures used to draw with.

The flags in an object's NAME are read too (View ▸ Object-name flags,
Shift+N). Saber3D has no per-object render fields: the level says `&ln` for
unlit, `&ds` for double-sided, `&tra_128` for a blend, `&atu_1.05` for a
scrolling UV, all inside the name, and the engine picks them up with strstr at
load. `NEBO&ds&ln&lt&nc&vis_` is a real shipped sky. Help ▸ Scripting
reference lists the whole vocabulary; Tools ▸ Validate level reports which
ones a level uses and flags anything that looks like one but isn't.

Meshes draw UNLIT: the diffuse texture, with the baked lightmap multiplied
over it. That is what the game does. The editor used to add a fixed-function
headlight over the top, using one normal per triangle, which faceted flat
panels and drew a seam down the middle of every wall whose two triangles
disagreed -- shading the game never shows. Level lights only ever fed the
BAKE, so the only place they belong in the viewport is View > Preview level
lights, which is still there and still turns itself on while you have a light
selected.

Domain volumes draw as translucent cyan boxes extruded to their [DOMAIN]
height, back-to-front with depth writes off so overlapping volumes read as
overlapping. Selection highlights in amber.

Click a shape to select it, or use the tree. Shift+click adds it to the
selection (click it again to drop it). Ctrl+drag rubber-bands; Ctrl+Shift+drag
rubber-bands into what is already selected. Select > Similar (Shift+G) grows
the selection to everything of the same kind -- same texture for a mesh, same
template for a SNIA or LPTA node, same type for a light.

----------------------------------------------------------------------------
GEOMETRY AUTHORING  (Object menu, and the toolbar's Geometry button)
----------------------------------------------------------------------------
  Array …................ count + spacing along an axis, or a 2-axis grid.
                          Blank spacing butts the copies edge to edge.
  Place N copies … Ctrl+D the two-question version of Array.
  Mirror … ....... Ctrl+M across X/Y/Z through a chosen pivot. Winding is
                          flipped back automatically, so the copy stays solid
                          rather than inside out.
  Align … ............... min / centre / max, to the active item or to the
                          selection's own bounds.
  Snap selection to active  object-to-object placement: stand things on a
                          surface, or butt them against a face. Grid snapping
                          cannot do this - real surfaces are rarely on round
                          numbers.
  Set origin … .......... bbox centre / vertex centroid / world / base. The
                          origin is the pivot Array, Mirror and Rotate use.
                          Editor-side only: the .lg format stores level
                          vertices in world space and has nowhere to put it.
                          Set it to Base right after an .obj import so a prop
                          arrays and mirrors while staying on its floor.
  Recalculate normals ... orients each CONNECTED SHELL outward from its own
                          centroid, so a mesh holding several brushes is fixed
                          brush by brush. Manual Flip is still there for
                          concave shells the centroid test can't judge.
  Join / Separate ....... merge a selection into one mesh, or split a mesh
              Ctrl+J / Ctrl+Shift+J   into its loose parts. Join groups the
                          merged faces by material, so joining sixty tiles
                          that alternate between two textures gives two
                          texture runs rather than sixty.
  Tidy texture runs ..... the same regrouping on a mesh you already have.
  UV editor … ........... see and edit the UV pool, per texture run, over the
                          texture itself. Projections, fit, unweld.

The inspector also takes exact numbers: centre and size are absolute, while
Rotate X/Y/Z and Scale X/Y/Z apply a delta about the object's pivot and reset
afterwards (there is no stored transform to overwrite - level vertices are
world-space).

----------------------------------------------------------------------------
SELECTION (Select menu)
----------------------------------------------------------------------------
  By name pattern … Ctrl+Shift+F   globs: &dom_ai_*   Actor_flame_*   *_lod?
                             (a pattern with no wildcard matches as substring)
  By texture … ............. finds objects using it on ANY pass or ANY face,
                             not just as their primary diffuse
  All / None / Invert

----------------------------------------------------------------------------
FACE MODE (Shift+F) AND VERTEX MODE (Shift+V)
----------------------------------------------------------------------------
Two sub-modes of the same idea: stop selecting whole objects and start
selecting parts of one. Only one is on at a time; turning one on turns the
other off.

FACE MODE. A click takes ONE TRIANGLE. Shift+click adds or removes one,
Alt+click takes the connected piece. (It used to take the connected piece on
a plain click, which on a shipped level where a whole room is welded into one
node lit up the entire object and told you nothing.) The inspector then lists
every selected triangle: its index, its three vertex indices, its texture and
its detail layer.

VERTEX MODE. Every vertex of the selected object is drawn, the selected ones
picked out, with depth testing off so the ones round the back are visible too
- a heightfield you are shaping from above is mostly back-facing.

  click ................. one vertex
  Shift / Ctrl + click .. add or remove one
  Alt + click ........... the whole connected island
  Ctrl + drag ........... box-select
  drag ON the selection . move it, with the Move tool and the X/Y axis keys
                          (dragging anywhere else picks instead, so a
                          mis-aimed drag never silently deforms the mesh)

The panel lists every selected vertex with its exact position, and takes
numbers back: Move by, Set to, Flatten Y. Select All / None / Invert / Grow /
Shrink / Same height, and Smooth, Snap to a grid and Weld.

Weld merges vertices within a tolerance and DROPS any triangle that collapses
to a line - one that draws as nothing and then makes the lightmap packer chase
a chart with no area in it.

----------------------------------------------------------------------------
MULTI-TEXTURED MESHES AND THE DETAIL LAYER
----------------------------------------------------------------------------
One mesh can carry several textures. The file holds them as RUNS: a face
range (05 01) plus that range's own material list, laid end to end, so faces
sharing a material have to be CONTIGUOUS. lev_2_1_amph's obj347&fl is five
textures in exactly five runs, and no shipped mesh has more runs than it has
distinct materials.

That is why Join and "set texture on faces" regroup the faces afterwards.
Painting a checkerboard onto a 2048-triangle grid otherwise makes 129 runs of
it, and a reader with a sane cap on the split count throws the whole block
away and reads the mesh back as single-textured.

Each run can also carry a DETAIL LAYER: a second texture (`det_02` and
friends) tiled at its own UV scale, 1x to 8x, with a blend factor around 0.4
to 1.2. It is what stops a big flat wall reading as a big flat wall up close,
and 26,221 of the 29,842 shipped meshes have one. View ▸ Detail textures
draws it (off by default - it is subtle, and having it on makes a diffuse
texture or a lightmap bake harder to judge on its own).

The detail layer is carried through everything that rebuilds a mesh - join,
separate, split, delete faces, subdivide - because an edited object used to
come out without it, which is a surface going visibly flatter than its
neighbours for no reason anyone could see.

----------------------------------------------------------------------------
UV EDITOR (Object ▸ UV editor…)
----------------------------------------------------------------------------
The 0..1 square with the run's texture in it, the triangles on top, and the
UV points you can grab. The run picker is the first control because a UV that
looks wrong is usually a UV belonging to a run you were not looking at; every
face outside the chosen run is dimmed.

  drag a point .......... move it (and everything selected with it)
  drag empty space ...... box-select, Shift adds
  Planar down X/Y/Z ..... write UVs straight from world position, at a chosen
                          "1 tile every N units". What a floor wants.
  Box ................... the same, but each face picks its axis from its own
                          normal - no stretching where a surface turns over.
                          What rock and terrain want.
  Fit 0..1 .............. scale the run into the square, aspect kept
  Unweld ................ give this run its own UV points, so the next edit
                          stops at the edge of it instead of dragging the
                          island it is joined to. That is what putting a seam
                          in means here.
  Scale / Rot / Flip .... the ordinary nudges

Nothing has to be unwrapped. Level geometry is boxes, ramps and irregular
ground, and a projection at the right tiling is how the shipped levels are
mapped - none of them has an unwrap a seam-cutter would recognise.

----------------------------------------------------------------------------
TOOLS
----------------------------------------------------------------------------
  Validate level ... F8   scripts, orphan references, duplicate names,
                          geometry sanity, texture use, and the collision
                          chunk - full report in the log.
  Check references ...... just the orphan pass: objName=/anchor= targets that
                          name nothing in this level. The engine resolves
                          these by name at load and a miss is not always
                          survivable, so this catches the failure you cannot
                          see in the viewport.
  Find and replace texture …  across the whole level or just the selection.
  Optimise texture list … compacts the texture table: folds duplicate names
                          onto one slot and drops slots nothing references.
                          Every index in the level moves with it - object
                          fields, the material passes inside objects kept as
                          raw bytes, the passes inside every LPTA template,
                          and the lightmap page table - because the engine
                          indexes textures by position and does not
                          bounds-check the lookup.
                          The cautious pass keeps unreferenced names (a script
                          or a sibling level may still want them); the
                          thorough pass removes them.

----------------------------------------------------------------------------
ANIMATE PARTS  (Actors ▸ Animate parts…, F9)
----------------------------------------------------------------------------
Keyframes the way the cinematic camera editor does: pick an actor, click one
of its parts in the viewport, pose it with the handles or G / R / Alt+S and
press K. Keys hold move / turn / scale from the part's rest pose; between keys
the part glides (flowing, ease at keys, linear, step) and turns about its
pivot. Apply bakes one key per frame (the shipped format), binds parts that
had no animation key, grows the bounding volumes over the whole motion and
saves the sparse keys in <level>.lpta.json so they stay editable.

----------------------------------------------------------------------------
KEYFRAMES  (Actors ▸ Keyframe editor (raw tracks)…)
----------------------------------------------------------------------------
Reads and rewrites the animation of any LPTA template in the level - lifts,
doors, grates, cinema cameras. Three panes:

  Keyframes .. per animated node, the position / rotation / scale tracks, one
               row per key. Add, edit and delete keys; set the base transform
               the node sits at when no track drives it.
  Sequences .. the named frame ranges scripts start with cmd="START" and
               s1_name="<NAME>". An end frame BELOW the start plays backwards,
               which is how the shipped CLOSE sequences are authored. Adding
               or removing one keeps the bounding-volume list in step: the
               engine refuses a template whose volume count differs from its
               sequence count, and a refused template aborts the level load.
  Author ..... generators - slide, rotate, scale over time, resample, reverse,
               retime. They write dense tracks (one key per frame), matching
               how the shipped animations are authored.

Apply rebuilds the whole template rather than patching it: every chunk stores
an absolute end offset, so a single extra key would invalidate everything
after it. The rebuilt template replaces the original on save.

----------------------------------------------------------------------------
TURNING A MESH INTO AN ACTOR  (Actors menu)
----------------------------------------------------------------------------
  Convert selection to LPTA actor …
        A scene mesh is geometry and nothing else. An LPTA actor is the same
        geometry authored AT THE ORIGIN, wrapped in the node chain, instanced
        by a SNIA that carries the placement, and drivable by sequences,
        scripts and keyframes - which is how doors, lifts, grates and
        cinematics exist at all. The conversion recentres the vertices and
        hands the pivot to the SNIA; leaving them in world space is the one
        mistake that matters, because the SNIA matrix is then applied on top
        of coordinates that already contain it and the actor jumps by its own
        distance from the origin the first time it moves.
        A `dynamic` conversion is seeded with OPEN/CLOSE sequences and a
        [DYNAMIC] sheet, so it is ready to animate in the keyframe editor.

  Turn an LPTA actor or .tpl model into objects
        The inverse, for editing geometry that only exists inside a template or a model file.

  A newly placed actor appears immediately. doc.actor_meshes is built once at
  load, so a template made during the session had no entry in it and stayed
  invisible until the level was saved and reopened - which is the other half of
  "the LPTAs aren't visible". Every command that creates or rewrites a template
  now re-reads the preview from what the document holds (serialised and parsed
  by the same reader the load path uses, so the preview shows what the FILE
  will say) and frames whatever is new.

  Frame the LPTA actors  Shift+A, and Show ONLY the LPTA actors
        LPTAs are the level's doors, grates, lifts and levers: small things
        standing inside much larger architecture. With lev_2_4_cages framed,
        its 157 actor meshes cover 741 of 480,000 pixels - which is what
        "the LPTAs aren't visible at all" actually means. These two find them.
        Selecting a SNIA and pressing G frames the actor it placed, not the
        anchor point.

WHAT AN LPTA EDIT NOW REACHES
  An instance's position, script, class, scale and rotation are compared
  against the source on save and written when they differ. They used to be
  gated on an `edited` flag that no code path in the editor ever set, so every
  one of those edits was silently discarded and reloaded as the original.
  Lights were gated the same way, with the same result.

  Dragging an actor MESH now rewrites its template: the vertices are mapped
  back through the placement matrix into template space and the mesh node is
  rebuilt, keeping the node's name, matrix and animation binding. A template
  is only rebuilt when something in it actually changed, so a no-op save is
  still byte-identical.

----------------------------------------------------------------------------
THE TREE (top-right) & INSPECTOR (bottom-right)
----------------------------------------------------------------------------
The tree lists Textures, Objects (mesh + domain), SNIA instances, Lights and
LPTA actors - the last of those grouped by template, with a row per mesh under
it, and all of them selectable (they used to be inert labels, so the only way
to reach an actor was to find one of its meshes in the viewport). A ⚙ on the
template row means it carries a behaviour script. Select an item to load it into the inspector, where you can edit:

  Objects .... name, position (snapped), size, texture, texture stretch U/V
               (2 = twice as big, on every face of the object), the FC flag, the
               collision toggle, and the property-sheet script.
  Domains .... same, but the script pane is pre-seeded with a [DOMAIN]/[TELEPORT]
               template and the footprint stays a flat 4-vertex quad.
  LPTA ....... position, plus the TEMPLATE SCRIPT - see below. Reachable from
               the actor's mesh or from any SNIA that instances it (effects and
               triggers often have no mesh to click).
  SNIA ....... name, tpl, class, position, scale, FACING, and script.
               A SNIA whose scale is not 1.0 draws a world-space ring at that
               radius, so scaling one is visible rather than just a number
               changing; the actor meshes it places follow on the next frame.
               Scale is uniform (a SNIA matrix has one scale, so there is
               nothing to stretch) and both it and the heading have buttons and
               a slider that apply as you move them - ×2, ÷2, reset; +Z/+X/-Z/
               -X and ±15°. The Rotate tool (3) now turns a selected SNIA's
               facing as you drag, not just its position, so you can aim one by
               eye; the Scale tool (4) works on it too, which it used to
               refuse outright.
               TPL and Class autocomplete: type `item_` and the rest of the
               first alphabetical match appears in dim text - Tab or → accepts,
               ↓/↑ walk the other matches, Esc dismisses, and a name the
               catalogue has never heard of is left exactly as typed. The line
               under the field says what the suggestion is (+25 Health, and so
               on). The tpl list is the pickup and enemy catalogue plus the
               templates THIS level carries.
               "Facing (° about Y, 0 = +Z)" is the direction the engine reads:
               animINST::SetPosDir_XZ builds the instance matrix through
               MakeLCS2WCS_VZ, so the direction lives on the matrix's Z axis,
               and gsPLAYER's spawn code takes GetPos+GetDir straight off
               `start_pos`. 0 faces +Z, 90 faces +X. The line under the field
               spells the vector out, and says so when the instance is a
               player spawn. (This field used to read the matrix's X axis and
               write back a negated angle, so the number was neither the
               in-game facing nor something you could type back unchanged.)
  Lights ..... type, position, RGB, near/far.

Snapping: tick "Grid snap" and pick a step from the list (default 1). Every
drag then moves in whole steps FROM WHERE THE THING IS, so parts that fit
together keep fitting, also when they are not on the grid. Numbers typed in the
side panel are used exactly. The viewport grid is drawn at that step. Change the step without typing: the mouse wheel over the
list, the half / x2 buttons, or the [ and ] keys. Shift+' turns grid snap on or
off; holding Ctrl while dragging does the opposite of the box. "To grid"
(Ctrl+') moves the selection onto the grid: meshes by their lowest corner,
SNIAs and lights by their position. Many shipped levels are built turned away
from the grid (1_1 by about 13 degrees). The Grid button next to the step fits
the grid to the selection (Ctrl+Shift+') or to the level's main walls: moving,
nudging, snapping, new objects and prefabs then follow those walls. The level
itself does not change. Nudge (arrow keys, PgUp / PgDn) moves by
the Nudge value, which by default follows the snap step. SCALING honours it too, which it did not
before: geometry grows by whole steps from the size it has, and its edges move by
whole steps too: the middle stays where it is and both sides move one step each.
A SNIA, which has no size, snaps its MULTIPLIER by the step read as a
fraction - 1.0 gives whole multiples, 0.25 gives quarters.

Two rules keep that honest. A UNIFORM scale takes one factor from the largest
axis and applies it to all three, so the box stays the shape it was instead of
coming apart into three separately-rounded axes. And with snap on each side
moves as far as the mouse does, in whole steps, so a thin plate snaps like
everything else. It cannot get thinner than one step allows: hold Ctrl for that.

----------------------------------------------------------------------------
SELECTING THINGS
----------------------------------------------------------------------------
Clicking runs a colour-index pass in PRIORITY TIERS, not one pass over
everything at once:

  1. markers - SNIA anchors and lights - at their real ~18-pixel hit size.
     The hit area used to be a world-space quad up to 60 units across, which
     at any normal camera distance sat in front of the wall behind it, so
     clicks meant for geometry landed on whatever anchor happened to be near.
     You hit a marker by pointing at it now, not by being near it.
  2. solid geometry: scene meshes and LPTA actor meshes.
  3. domains - and only those the camera is NOT standing inside. Fly into a
     trigger volume and it used to fill the whole pick buffer, so every click
     anywhere in the level selected that one domain.

WHAT IS CLICKABLE - Select ▸ What is clickable. A TICKED kind can be clicked;
unticking one makes it click-through. "Everything" and "Nothing" set them all
at once, and "Only …" leaves exactly one on. rotunda has 459 objects, 18
anchors and 29 lights in the same space; narrowing this is the difference
between navigating and fighting the mouse.

This menu is built twice - once on the menu bar, once on the toolbar's Select
button - and each build used to create its own fresh set of Tk variables into
the same slot, orphaning the first menu's. The menu-bar ticks were then wired
to variables nothing updated: Everything and Nothing changed the filter and
left every tick where it was, and toggling a tick showed the opposite of what
it had set. Both menus now drive one shared set, and a toggle reads its state
from the tick you just clicked rather than re-deriving it. Rubber-band select
honours the filter too, which it never did.

FACE SELECTION - Shift+F, or Select ▸ Faces. A shipped level welds several
pieces into one scene node: lev_1_2_vase_temple does it 117 times, so
"select the object" hands you a wall, a floor and three columns at once. In
face mode a click takes the CONNECTED PIECE under the cursor - flood-filled
across shared vertex indices - and Shift+click takes the single triangle and
toggles it. Then Select ▸ Faces ▸ Split selected faces into a new object makes
that piece its own object with its own UVs, per-face textures and lightmap
UVs, and you can move, retexture or delete it on its own. The same menu grows
a selection to its whole piece, takes every face sharing a texture, sets a
texture on the selection, or deletes it.

HELPER MESHES - nav areas, ban areas and motion splines ship inline with the
real geometry, wearing the level's `white` placeholder because nobody was ever
meant to see them. Drawn solid they read as a missing texture:
lev_3_1_plateau's is a 236-unit white slab across the middle of the map, and
lev_6_2_courtyard has three. The editor now draws them as translucent violet
volumes, which is what they are - the engine hands them to scnDOMAIN, the same
class the &dom_ triggers use. View ▸ Helper meshes as volumes turns that off
if you want to see them as geometry.

DOMAIN-ONLY PICKING - Shift+D, or hold Alt while clicking. Alt is bound as its
own event pattern rather than read off the modifier mask, because bit 0x0008 is
Tk's Mod1 and on Windows Mod1 is what NUM LOCK sets - testing the raw mask made
every click look like Alt+click for anyone with num lock on, so the editor
selected nothing but domains and the toggle looked broken. Clicks then select
trigger volumes and nothing else, including the one you are standing in, which
the tier rule above deliberately skips. (The pick shape gained a floor and a
ceiling for this: a domain used to be an open-ended tube, so from inside it,
looking down - the normal way to work - the ray left through the missing floor
and the click found nothing.)

Face culling is off for the pick, so a surface whose winding the level authored
the other way round is still clickable rather than invisible to the cursor.

----------------------------------------------------------------------------
EFFECT CLASSES  (Help ▸ Effect classes)
----------------------------------------------------------------------------
A SNIA's `class` is what turns it into behaviour: sfx_flame makes a torch,
sob_geyser makes a geyser, sob_tra_button makes a power-up button. wr_sfxclasses
carries 42 of them, read out of the engine and checked against the shipped
.tpl files, and Tools ▸ Validate level uses it.

Three things it knows, all of which the game will let you get wrong in silence:

  THE NODES a class looks up by name. wrsfxFLAME's first act is
  objFindNameN(root, "FLAME", 5), and it returns the moment that misses --
  no flame, no light, no log line. Classes with a virtual ProcessINIT are
  worse: dynDYNAMIC::ProcessMsg throws the return value away, so a failed init
  is indistinguishable from a successful one. The entity is created, sits in
  the level, and does nothing. Only sob_blade and sob_spike log anything.
  exact and prefix are checked separately, because objFindName is a full
  compare and objFindNameN is not -- which is what lets the shipped node
  FLAME_&bbv_&lt_&ln_&ds answer for "FLAME" while a node called emitter_1 does
  NOT answer for "emitter".

  THE SECTIONS a class reads. sfx_water_stream.tpl ships a [STREAM] section
  with a height in it. wrsfxWATER reads [WATER] height and [WATER] size, and
  the string "STREAM" does not occur anywhere in the engine binary. That
  section has never been read by anything. The validator says so.

  THE VALUE TYPES, which follow from the getter. GetInt is sscanf("%d") and
  nothing else, so [FLAME] isDayNight = Yes reads as ABSENT and the flame
  quietly loses its sparks and smoke; GetBool takes yes/no as well as 1/0.

A few readings worth having in advance:

  sfx_altar_fireball  [ALTAR] sourceName names an INSTANCE, and it is read off
                      the NPC's sheet, not the altar's. Missing, the fallback
                      is the world origin at y=5 -- the fireball flies in from
                      the corner of the map.
  sob_tra_button      [TRA_BUTTON] nameEffect is compared with stricmp against
                      exactly quad_damage, unholy_armor and slow_motion.
  sfx_portal          wrsfxPORTAL::Enable sets its enabled bit with |= 1 on
                      both branches and never clears it, so a portal can be
                      opened once. That is an engine bug and no level can fix
                      it.
  sob_tra_camera      needs camera_qd, camera_ua AND camera_sm even in a level
                      that only sells one power-up.

Templates that live in the level are checked straight away. Everything sfx_* is
a standalone .tpl in the install's database folder, so set File ▸ Set game
folder and those get checked too.

----------------------------------------------------------------------------
PLAYING AN ANIMATION  (Actors ▸ Preview animation, F9 for the keyframe table)
----------------------------------------------------------------------------
Doors, lifts, buttons and geysers carry their whole animation in the level and
the editor used to show one frozen frame of it. Actors ▸ Preview animation
lists everything with a populated E8 02 track, and plays it in the viewport.

A template concatenates every sequence into ONE track, so lev_8_3_lift's
Actor_lift is not two animations but one 781-frame curve with MOVE at 0..319
and FULL_MOVE at 320..780. Pick the sequence in the dialog or you get both
back to back.

Playback is batched, not rebuilt. wranim.pose_objects_np samples the pose into
float32 arrays; wrglanim batches the topology once at attach and then, per
frame, gathers the posed vertices and issues a handful of glDrawArrays. The
level PLACEMENT never enters that loop -- it goes on the GL matrix stack, since
it is constant for the whole playback. Without NumPy it falls back to posing in
Python and rebuilding, which is slower and still correct.

The lightmap comes with it. wrglanim batches a second set of vertex arrays
keyed by lightmap atlas and modulates them over the diffuse pass with
DST_COLOR x ZERO, exactly as the static path does -- without that an actor
went flat and white the moment you pressed play, because only the diffuse
pass had been ported to the fast renderer. Nodes flagged &ln are left out of
those batches, since the engine does not light them either.

Stopping puts every vertex back exactly as the file stores it. The preview
never writes to the document, so there is nothing to undo and nothing to
save. Opening or creating a level stops it too: it holds a template span into
the OLD level's bytes and the old level's meshes, so left running it kept
drawing the previous level's actor over the new one.

----------------------------------------------------------------------------
WHY THE VIEWPORT IS FAST
----------------------------------------------------------------------------
Four things, in the order they mattered.

OFF-SCREEN GEOMETRY IS SKIPPED. Five frustum planes are derived from the
camera basis each frame and every object's cached bounding box is tested
against them. Standing inside lev_2_2_city that skips 1041 of 1276 objects
and halves the frame time; framed on the whole level it skips nothing, which
is correct. View > Skip what is off screen turns it off if you ever need to
prove something is being drawn. The far plane is deliberately not tested --
the projection uses 1e6 and testing it could only disagree with the
projection.

MARKERS ARE ONE DRAW CALL. A SNIA anchor is six axis lines, a point, an arrow
and sometimes a ring; lev_2_2_city has 352 of them and 79 lights. Emitted one
at a time that is eleven thousand glBegin/glEnd pairs and sixteen thousand
glVertex3f calls a frame, each one a Python call through PyOpenGL, and it
cost 19 ms -- more than every mesh in the level put together. They now go
into two float32 arrays and two glDrawArrays. The selected one still draws
the long way: it is one object, it wants a heavier outline, and it turns the
depth test off so you can see it through a wall.

DOMAINS AND VOLUMES TOO. The same treatment: one array for the translucent
quads, one for the outlines, and a fog volume's triangle list built once
instead of walked twice a frame in Python.

THE GRID IS COMPILED. Up to 1602 vertices that only change when the step or
the camera-distance bracket does, rebuilt every frame for 4 ms. It is a
display list now, keyed on those two things.

Together, on lev_2_2_city: 54 ms a frame down to 12 from inside the level,
and the Python share of that from 26 ms to 5.

----------------------------------------------------------------------------
SCENE NODE IDS, AND THE COLLISION CRASH
----------------------------------------------------------------------------
Every node in the scene tree carries a u16 id, and the ids are not decoration.
scnSCENE::InitLevel sizes its id -> node pointer table by the NUMBER OF NODES
and fills it with objMakePtrListID, which gives up on the whole remaining walk
the moment it meets an id that is negative or >= that count:

    sVar1 = node->id;
    if (param_3 <= sVar1) return 0;
    if (sVar1 < 0)        return 0;
    param_2[sVar1] = node;

One bad id therefore does not lose one slot, it leaves every node after it
NULL. Nothing complains at load time. The bill arrives in collision, where the
21 02 list stores a node id per occupied voxel and cdtCOLL_SCN::GetID2Ptr is an
unchecked array read whose result cdtCOLL_SCN_INST::RefineIndList dereferences
at +8 - so a NULL slot is an access violation the first time anything touches
the geometry.

The editor used to keep each surviving node's id and give new objects
max(id) + 1. Delete four objects, add two, and the count falls below the
highest id. That is exactly what one exported level shipped: 58 nodes carrying
ids up to 63, six of them out of range, two more duplicated, 52 of 58 table
slots filled. Saving now renumbers every node densely 0..N-1 in tree order,
which is precisely what every stock level already is - so a save is a no-op on
a healthy level and a repair on a broken one. Tools ▸ Validate level reports
the condition, and a level whose ids are wrong on disk is never re-saved with
its old collision chunk.

----------------------------------------------------------------------------
WHY AN ACTOR CAN BE INVISIBLE IN GAME
----------------------------------------------------------------------------
The editor draws an actor from its vertices. The engine doesn't: it culls
against the bounding volume in the template's 02F9 list (animTPL::AbvInit).
So a volume that doesn't contain the mesh means an actor that looks right in
every view here and never appears in game.

That is what the editor used to write. build_template's `bounds` defaulted to
the caves cinematic's placeholder - a 0.022-unit cube, correct for a template
with no geometry at all - so every actor the editor created got a bounding
volume smaller than a texel. The volume is now built from the mesh, and for an
animated actor from the whole swept path, which is what the shipped data does:
Actor_lift's mesh is 133 units tall and its volume is 264.7, because that is
how far the lift travels.

Tools ▸ Validate level runs the engine's own template reader (sioReadTemplate,
step for step) over the file and reports any template it would reject, plus
any volume smaller than its mesh. A rejected template is worth knowing about:
_sioReadTplList gives up on the first one, so ONE bad template costs the level
every actor it has.

----------------------------------------------------------------------------
WHY AN ACTOR CAN HAVE NO COLLISION
----------------------------------------------------------------------------
The same volume. A collision query against an actor runs IsectRayInst ▸
abvBVOL::IsectRay over the volumes in the template's 02F9 list - so the
bounding volume IS the collision shape. And sioReadBVolList demands exactly
ONE VOLUME PER SEQUENCE, which means a template with no sequences carries no
volumes and there is nothing to touch: it draws, and you walk straight through.

The shipped levels split along exactly that line. Of their 171 templates with
geometry, everything you bump into, push, ride or stand on has sequences -
door 61, dynamic 20, button 16, sob_tra_button 12, sob_niche 8, sob_geyser 5,
sob_tra_altar 4, sob_katapult 2, sob_spike 1 - and everything you walk through
or fall into does not: lava 8, water 7, sob_tree 5, sob_grass 4,
sfx_waterfall 2.

So Convert to LPTA gives a solid prop one IDLE sequence, which is what earns it
a volume. The shipped minimum for a solid static is Actor_broken_step_01 and
its siblings in lev_10_3_stairs: one sequence named UNHIDE over frames 0..1 in
30 ms. Water and lava classes are left without one on purpose.

----------------------------------------------------------------------------
SAVING
----------------------------------------------------------------------------
File ▸ Save writes a .lg and immediately round-trip-verifies it (obj_to_lg's
verifier), reporting the top-level chunk tags and object/snia/light counts in
the log so you can confirm it matches a real level's structure before loading
it in-game.

Three things that used to make a saved level unloadable, all fixed:

  SCENE NODE TERMINATORS. _sioReadObj does not use a node's end offset to find
  where the node stops - it reads chunks in a loop and breaks on tag 1, and
  skips anything it doesn't recognise. So a child node with no 01 00 after it,
  or a stray 01 00 among a node's children, leaves every offset valid and
  desynchronises the engine. Adding an object appended a node with no
  terminator; deleting one removed the node but left its terminator behind.
  What the reader then swallowed was 01 EA and 01 B8 - the template list and
  the instance list - so the geometry drew perfectly and every actor and every
  SNIA was gone. Terminators are now re-derived on save, an already-damaged
  file is repaired the first time you re-save it, and File ▸ Validate reports
  the fault by name.

  NAMED SELECTIONS (1D 02). The level's object groups used to be replaced with
  an empty list the moment the geometry changed - lev_2_2_city's 9 groups
  (1,225 members), lev_2_4_cages' 5 (3,743). They are now preserved through
  every edit. Members naming deleted objects are harmless: the engine sorts
  each list by name and only ever searches it.

  MATERIAL PASSES. The two floats after a pass's texture id are its U and V
  SCALE, not a marker. Treating "both are 1.0" as the way to recognise a pass
  found only 72% of them - 3,219 of city's 4,442 - and the ones it missed were
  the multi-texture and lightmap passes, exactly the ones a cross-level actor
  import has to remap. 30 of city's 37 actors imported into a fresh level with
  a texture index still pointing into city's list, and txmMANAGER::GetListNmb
  indexes that array with no bounds check. A pass is now recognised by its
  chunk header (19 bytes), which matches the chunk-tree walk exactly on all
  fifteen levels here.

----------------------------------------------------------------------------
FOG, WATER AND LAVA VOLUMES
----------------------------------------------------------------------------
These are LPTA actors, not domains - they are geometry inside a template, and
a domain cannot carry a texture at all. Drawn as ordinary actor meshes they
came out as flat, opaque, untextured slabs: lev_mpdm_4_cave's Lava_Floor was a
sheet of white paper laid across the cave.

What it really is, is the top of a fog volume, and its colour is in the
TEMPLATE's own [FOG] block. They are now drawn translucent (50%) in that
colour, unlit and two-sided, so you can see the level through them and see
where the fog reaches. They follow the Actors layer (A).

The colour comes from psSHEET::GetColor, which is worth stating exactly
because the four-number form is not what you would guess:

    color = 213, 69, 10        ->  R,G,B  with alpha 255   (cave's lava)
    color = 170, 0, 0, 0       ->  ALPHA FIRST, then R,G,B (shipped PROJ_SHD:
                                   black at 170/255)

An LPTA-carried volume gets its own colour in the theme ("Fog / water / lava
volumes carried by an LPTA", pink by default) rather than borrowing the domain
cyan - it is not a trigger and should not look like one.

----------------------------------------------------------------------------
LIGHTMAPS: MORE THAN ONE PAGE
----------------------------------------------------------------------------
A level that will not fit in one atlas gets another. That is what the shipped
levels do - lev_mpdm_6_towers carries six pages, lev_6_1_cave three,
lev_2_3_gallery two - and the bake now does it too instead of packing
everything into one atlas at two texels per surface and warning you that it
will look blocky.

Page N of level L is the texture slot "L_0_N" carrying the layer "L_0_N_0",
written to disk as "L_0_N_0.pct". The bake writes one .pct per page and the
game needs all of them.

One constraint shapes the packing: A WHOLE OBJECT LANDS ON ONE PAGE. Its
lightmap is bound by a single 0A 01 texture assignment, so charts are packed
in per-object groups rather than one at a time. The texel density is derived
from the total chart area divided across the pages you allow, so raising the
page limit really does give each surface more texels rather than spreading the
same charts thinner. On lev_2_3_gallery at 512: one page gives a median of 2
texels per surface, five pages give 4.

The limit is in the bake dialog. Set it to 1 for the old single-page
behaviour.

----------------------------------------------------------------------------
WHY A LIGHTMAP LOOKS SCRAMBLED
----------------------------------------------------------------------------
Three separate readers used to find lightmap data by scanning for a two-byte
tag. All three are chain walks now, and all three had produced exactly the
symptom you would expect.

THE UV POOL. The rule was "the last VALID 03 01 block in the object", with
sanity guards bolted on because the tag turns up inside float payload and
inside neighbouring chunks' end offsets. The guards are not enough.
lev_2_3_gallery has eight identical stair meshes; seven read correctly and the
eighth found a phantom block whose count read as a perfectly plausible 20. Its
51 faces then indexed up to 104 into a 20-entry pool, and the pool held world
coordinates rather than UVs - u up to 528. That is the black banding across
the steps. The split block holds its UV sets in order, so walking to them has
no contest to win.

THE PER-FACE PASSES. A face is three chunks in a row - FF 00 with the vertex
triple, 00 01 with one UV triple per pass, 01 00 to close it - each with its
own end offset. The old reader scanned for FF 00 and stepped by a stride
derived from the pass count. One face where that step lands wrong
resynchronises on whatever FF 00 it finds next, which may be payload.
lev_6_1_cave's obj416_#61_$1_$1_$1_$1 lost exactly one face that way: face 44
of 100 came back as "no lightmap pass" while its neighbours either side read
fine, so one polygon of the cave wall rendered unlit.

AND WHEN ONE FACE FAILS, THE WHOLE MESH USED TO GO DARK. A lightmap was
all-or-nothing: any face whose triple would not read dropped the entire pool,
because a pool that is genuinely wrong makes every face fail and that check
caught it. lev_mpdm_6_towers' LAVA has 2224 faces and one that would not read,
and the whole lava surface lost its bake over it. The rule now distinguishes
the two: nothing usable, or more than 5% of the faces failing, still drops the
pool; a handful are marked and skipped while the rest keep their lighting.

----------------------------------------------------------------------------
WHY A TRIGGER DOES NOTHING
----------------------------------------------------------------------------
Tools ▸ Why is my trigger not firing? There are three ways a level can be
wrong here, and the engine reports none of them. No error, no log line, no
visible difference at load - the message is simply dropped.

1. THE COMMAND ISN'T ONE THE TARGET'S CLASS HANDLES

An [ON_ACTIVATE] / [ON_COMPLETE] sends message 0x3F8 with a command NAME, and
each class compares it against a short list. A name it doesn't recognise falls
off the end of the if-chain:

    door      OPEN, CLOSE          doorDOOR::ProcessMsg @00543B40
    dynamic   START, STOP, TOGGLE
    button    PUSH, POP
    item      PICK, UNLOCK

plus LOCK and UNLOCK on everything, which entIACTIVE_OBJ::PreProcessMsg
handles before the class ever sees the message.

So cmd="START" with s1_name="CLOSE" is the DYNAMIC form and does nothing at
all to a door, which wants cmd="CLOSE" and no s1_name. This one is nasty
because the door still opens when the player walks up to it, so the trigger
looks like it fired.

2. THE TARGET DOESN'T EXIST

Also silent. Tools ▸ Check script references finds these, and the trigger
check names the closest existing object when the miss looks like a typo.

3. THE VOLUME'S NAME ISN'T ONE A SYSTEM CLAIMS

A domain is not a type. Each system walks the scene at load and claims objects
whose NAME contains its own substring - that test is the only thing that makes
a volume a domain:

    &dom_snd   &dom_mus   &dom_vis    &dom_arena   &dom_ai   &dom_act
    &dom_clean &dom_tpt   &dom_kill   &dom_msg     &dom_secret

Eleven tests, all &dom_, all case-sensitive strstr. An untextured trigger quad
with any other name is claimed by nothing. It still loads, its property sheet
is still parsed, and then nothing ever looks at it again.

The shipped levels are full of these: 307 objects carrying exactly a domain's
flag word (fc 0x39) and no texture, named poly56, ai_mino_1st_area_01,
tpt_area. lev_1_5_atrium has seven marking where its minotaurs were meant to
appear - all seven inside the footprint of the &dom_ai_mino_1st_atrium spawner
that does work. One of them, ai_bird_area_atrium, even carries a complete
[AI_SPAWN] sheet the engine never reads, because the name has no &dom_ai in it.

They draw in grey rather than the usual trigger blue, and selecting one offers
a rename that makes it claimable.

----------------------------------------------------------------------------
INVISIBLE COLLISION - &plrc, &aic, &h
----------------------------------------------------------------------------
A box that stops the player and that enemies walk straight through is not a
bug, it is a name:

    &plrc    stops the PLAYER only
    &aic     stops ENEMIES only
    &h       stops everyone
    &nc      stops nobody - and beats all of the above

All four are invisible in game. gsLVL_SYSTEM::SetExtraObjFlags @0051FF80 sets
0x1008 for &plrc and &aic, and the 0x8 keeps the object out of the render list.

The asymmetry is the interesting part. plrCDT_REFINE::IsInclObj @00422570
returns 1 for any name containing &plrc BEFORE it looks at the flags;
aiCDT_REFINE::IsInclObj @00533B40 is the exact mirror for &aic. Neither one
knows about the other's tag, so a &plrc box falls through the AI's filter to
the generic flag test - which it fails, because its flags are 0x1008. Put both
tags in one name to stop everyone, or use &h, whose 0x11008 carries the
0x10000 override bit both filters accept.

lev_5_1_plateau's S3DActor5 has one: a node called cube1657&plrc, an
eight-vertex box, drawn by nothing. Selecting an object or an actor node whose
name carries one of these tags now says which of them it stops.

----------------------------------------------------------------------------
WHAT A SAVE KEEPS, AND WHAT IT REGENERATES
----------------------------------------------------------------------------
Saving a level you loaded does NOT rebuild it from scratch. An object whose
geometry you have not touched is copied out of the source file byte for byte,
because regenerating it loses things the editor does not model: the second UV
pool, the per-face per-pass UV triples, the lightmap pass, and - on a shipped
level - the group nodes in the scene tree that carry their own transforms.

That fast path used to swallow edits. Only a geometry change ever marked an
object as edited, so changing an object's SCRIPT, its NAME or its fc looked
like it worked - the inspector showed the new value, the log said "Updated
object" - and then the file came back with the old one and nothing reported a
problem. Those three fields are now patched into the copied bytes instead, so
they save while the material structure stays untouched. Nothing needs a flag
set: the fields are compared against the bytes they were read from, so any
future edit path is covered whether or not it remembers.

A save with nothing changed is still byte-for-byte identical to the file it
was loaded from. That is the test the whole design is held to.

SCRIPTS BELONG TO ONE OBJECT

A property sheet is an FD 00 chunk on the object's own node. Searching an
object's span for the BA 01 tag instead finds sheets that belong to the node
AFTER it: thirty objects in lev_3_1_plateau were shown an [AI_SPAWN] block
belonging to a different mesh, and 323 across the shipped levels in total.
Pressing Apply on one of those would have written the borrowed script onto it
for real. Scripts are now read from the node's own chain.

fc - THE FLAG WORD

fc is a small bitfield: 0 is a plain mesh, 9 a group, 0x39 a domain, and the
shipped levels only ever use 0, 1, 4, 5, 8, 9, 13, 56 and 57. Reading it by
searching for the FC 00 tag lands inside neighbouring chunks' END OFFSETS -
920 objects across the shipped levels were being given the wrong value, and
because is_domain tests fc == 0x39, some of them were the wrong KIND of
object. It is read from the node's own chain now.

If a level was saved by an older build, the wrong value is in the file and
saving again preserves it faithfully. Tools ▸ Validate level lists any fc
that cannot be a flag word, and decodes it when it turns out to be four bytes
of ASCII - one object in a test level carried 0x385F656E, which is 'ne_8',
four characters of its own name. Set it to 0 in the inspector and save.

----------------------------------------------------------------------------
DOMAIN COLOURS - EACH TYPE IS ITS OWN
----------------------------------------------------------------------------
A trigger volume's job is in its NAME, not in any flag. The engine claims each
one with a plain substring test - gsDOMAIN_LIST_MUS::IsAddObj is literally
strstr(name, "&dom_mus") - so there is one class per prefix:

  &dom_act / &dom_action   action, runs a script          orange
  &dom_ai                  enemy spawn / AI area          red-orange
  &dom_arena               arena encounter (STAGE_n)      crimson
  &dom_clean               cleanup volume                 grey
  &dom_kill                instant death                  red
  &dom_msg                 on-screen message              amber
  &dom_mus                 music tempo change             purple
  &dom_secret              secret found                   gold
  &dom_snd                 ambient sound                  teal
  &dom_tpt                 teleport                       green
  &dom_vis                 visibility portal              violet
  &dom (no suffix)         generic                        light blue

Every one of those is a theme key, so a theme can repaint the lot; the generic
domain keeps the light blue the editor always used. Matching is LONGEST PREFIX
FIRST, which is why &dom_ai_zevs_bolts is an AI volume and &dom_action_medusa
is an action one - shortest-first would file both in the wrong place.

----------------------------------------------------------------------------
MUSIC PREVIEW
----------------------------------------------------------------------------
Level ▸ Music preview. A level has three tracks and a rule for moving between
them, all in the scene sheet:

    [MUSIC]
    soft  = "Indoor_Soft"      (softMusic is the same key, spelled long)
    hard  = "Indoor_Hard"
    fight = "Indoor_Fight"
    cur   = "Indoor_Soft"      which one starts

A &dom_mus volume carries its own [MUSIC] cur = , and that one names a TEMPO
- soft, hard or fight - not a filename. gsDOMAIN_LIST_MUS::SetMusicTempo is a
three-way stricmp against exactly those three words; anything else is ignored
and the domain does nothing, silently.

The fade is the engine's. _sndSYSTEM::UpdateMusic ramps the outgoing track
down and switches when its timer passes two seconds. It never crossfades, and
asking for the tempo already playing does nothing at all - which is why
walking back and forth over a domain edge does not restart the music. The
preview reproduces all three behaviours.

AND THE 2.0 IS NOT A TWO-SECOND FADE. Time it in game: walk into an s1_tempo
domain and the outgoing track is gone in about half a second, then there is a
second and a half of silence before the next one starts. The 2.0 in
UpdateMusic is when the SWITCH happens; the audible ramp is over long before
it. FADE OUT, GAP and FADE IN at the bottom of the preview are all editable
in seconds and remembered between sessions, and "Game default" puts back
0.5 / 1.5 / 0. Fade in is 0 because there is none - the incoming track starts
at full volume - but it is there because what people are usually judging is
how the change FEELS walking across a domain edge.

Tracks are mp3s in <game>/sounds/music. Add a folder to look in as well -
a mods folder, or a work-in-progress folder - from the preview; the list is
remembered. Every track must be CONSTANT 128 KBPS: the decoder the game builds
its DirectShow graph around plays anything else at the wrong speed or not at
all. The preview reads the mp3 frame headers itself and says so before you
ship it.

Audio needs a backend. pygame gives the real fade; ffplay, mpg123, mplayer or
afplay on PATH will play the tracks but cannot change volume mid-stream, so
the fade becomes a hard stop. With neither, the preview runs silently and
still reports missing files, wrong bitrates and domains that name no tempo -
which is most of what it is for.

----------------------------------------------------------------------------
ENEMIES: HOW A CLASS NAME WORKS
----------------------------------------------------------------------------
An enemy class name is A PREFIX PLUS SUFFIXES, and that is not a naming
convention, it is the lookup. entRegisterClass takes a last argument that
every ai_ class passes 0, and _entFindClass then compares with strncmp over
the REGISTERED name's length. So "ai_cyclop" matches ai_cyclop_mini - and it
also matches ai_cyclops_mini, which is why both spellings are in the shipped
levels and both work. lev_2_4_cages even has an "ai_skel-spear" with a
hyphen: the prefix still resolves so it spawns, but the _spear test misses
and it turns up with the default weapon.

The suffixes are independent strstr tests inside each class's
ParseNameClass, so they COMBINE AND THEIR ORDER DOES NOT MATTER.
ai_glad_knife_sniper_fat and ai_glad_knife_fat_sniper are the same enemy and
the levels use both.

  _sniper   any WR enemy. Sight out to 800 and it holds position.
  _niche    any WR enemy. Hidden until triggered. Needs a waypoint, and the
            engine logs "AI '_niche' actor '%s' has no waypoint" if it has
            none.
  _mini     cyclops, Hephaestus, Medusa, Zeus. Half scale, AND NOT A BOSS.
  _fat      gladiators. Slower, tougher, bigger.
  _sword _spear _flexible   skeletons: which weapon.
  _lay _grave               skeletons: starts lying down / climbs out.
  _gen2     minotaur: the red one. [AI_MINO] isRed = 1 does the same.
  _atrium   minotaur: the lev_1_5_atrium variant.
  _walk _stairs             Atlas and Discobolus statues.

THERE ARE EXACTLY FOUR BOSSES, and the game says so in a flag rather than in
a list: 0x40000 at +0x44f, set by aiCYCLOP, aiGEFEST_GENERIC, aiMEDUSA and
aiZEVS, each only when the name does NOT contain _mini. aiNPC::ProcessTERM
hands it to aiPLANNER::SetBoss, which is what puts the boss health bar on
screen (boss_cyclop_4x4, boss_gefest_4x4, boss_meduza_4x4, boss_zeus_4x4).
Nothing else in the game is a boss, and a _mini never is.

Three of the four need setting up and one does not; Add > script templates
has the shipped script for each. Medusa is the easy one - a plain SNIA plus
[AI_MEDUSA] navHeight. The cyclops needs [AI_PROP] navArea naming a mesh he
is allowed to walk in. Zeus starts locked and his [ON_COMPLETE] chain drives
the whole ending. Hephaestus is the odd one out: NO LEVEL IN THE SHIPPED SET
ACTUALLY PLACES ONE. lev_4_3_hephaestus and lev_7_4_city both UNLOCK a
"&dom_ai_gefest" that is not in the file, so the template offered for him is
reconstructed from the cyclops, which is his closest relative in the code.

----------------------------------------------------------------------------
THE NODE THAT DOES NOT MOVE IS THE ONE THAT WAS IN THE WRONG PLACE
----------------------------------------------------------------------------
An actor's mesh nodes split two ways: the ones bound to an animation key,
and the ones that just sit there - a door's frame, a cage's posts, the wall
a door is set into. The animation system hands back a world matrix for the
first kind and nothing for the second, and "nothing" was being taken as "no
transform at all".

It is not. A node's vertices are in its OWN space, and getting them into the
actor takes its LOCAL->ACTOR matrix, the one composed up the node chain.
Skipping it drew every static node as though it hung straight off the actor
root. Wherever that chain was identity - most actors - nothing was wrong,
which is why this survived so long. Wherever it was not, the mesh was
somewhere else: lev_4_3_hephaestus' door frames landed square ACROSS their
own doorways, 9 units out, and lev_mpdm_2_city's Actor_fence_01 was 717
units away.

Across the 48 shipped levels it moved 314 meshes in 30 of them. It showed up
whenever the animation path ran - posing on load, the single-actor preview,
and now Play every animation - and never at rest, because at rest the editor
draws the level's own copy, which was always right. So "it is fine until you
press play" was exactly the symptom.

----------------------------------------------------------------------------
HOW FAST A SEQUENCE PLAYS
----------------------------------------------------------------------------
An E6 02 sequence entry is a name, then a START frame, an END frame, and a
DURATION IN MILLISECONDS. That third float is the speed control, and a
bigger number is a slower animation. The engine keeps it at animSEQ+0x50,
multiplies by 0.001 the moment it reads it, and animSEQ::TimeToFrame maps
elapsed seconds linearly onto the frame span. So:

    fps = |end - start| * 1000 / duration_ms

and it is PER SEQUENCE. Across the 48 shipped levels, 1155 sequences run at
anything from 3.17 to 200 fps and only 155 of them are at 30. lev_10_1_lava's
doors even OPEN in 1900 ms and CLOSE in 2100, so they shut slightly slower
than they open. Playing everything at a fixed 30 was wrong for seven
sequences in eight, and it is now taken from the file - the Speed box in
Actors > Preview animation shows what the file asked for, and unticking
"The file's own speed" pins your own number instead.

END BELOW START IS NOT A MISTAKE. It is how a sequence is marked as running
BACKWARDS, and 408 of the 1155 do - every door's CLOSE among them. Those used
to be dropped from the sequence list entirely; they now appear, and they play
backwards, counting down from the top of the range.

----------------------------------------------------------------------------
KEYFRAMES WITHOUT TYPING NUMBERS
----------------------------------------------------------------------------
A position key stores an OFFSET FROM THE NODE'S REST POSITION, which is not a
number anyone knows off the top of their head. So the keyframe editor has a
second way to author one:

    tick AUTO-KEY, set the frame, drag the object where it belongs, and the
    key is written from where you put it. Then step the frame and do it
    again.

"Key here, then step" (or K) does the same thing on demand and advances the
frame by the step box, so the loop is: drag, K, drag, K. The frame and step
fields are next to the checkbox. Auto-key fires on a viewport drag and on a
nudge, and it is dropped the moment the window closes.

The position channel is the one it works on, because a viewport move is a
position and nothing else.

----------------------------------------------------------------------------
SUBDIVIDE, AND TERRAIN
----------------------------------------------------------------------------
Object > Subdivide splits every triangle into four at its edge midpoints. The
midpoints are SHARED between the triangles that meet at an edge, which is the
whole trick - without that the mesh comes apart along every edge. UVs are cut
the same way, so a texture that looked right still does.

Counts only land on 4x steps: a 4-vertex plane can be 4, 9, 25, 81, 289 and
nothing between, so asking for 256 gets you 289 - the nearest reachable one,
not the largest that fits. The lightmap UVs are dropped, because they indexed
a chart laid out for the old triangles; re-bake to relight.

Object > New terrain grid builds a regular grid of quads AS AN ORDINARY MESH.
The engine has no terrain type and does not need one - lev_2_2_city's ground
is already exactly this. 32 divisions is 1089 vertices, which is a reasonable
place to start.

Then shape it BY HAND in vertex mode (V): box-select a patch, drag it on the
Y axis, or type an exact height into the vertex panel. Subdivide again where
you want more resolution. That is how Will Rock's own terrain was built -
lev_1_1_outdoor's cliffs are 32 separate irregular meshes of 71 triangles
each, hand-triangulated, not a heightfield anyone painted.

The grid is recognised from its VERTICES rather than from a flag, because
there is nowhere in a .lg to keep one. That turns out better anyway: a grid
somebody else built in Blender and imported is recognised the same way.

----------------------------------------------------------------------------
PLAYING EVERYTHING AT ONCE
----------------------------------------------------------------------------
Actors > Play every animation in the level. Two modes, and the difference is
what the scripts say rather than what has an animation track.

dynDYNAMIC::ProcessINIT reads two keys and BOTH DEFAULT TO 1:

    isStartAnim = 1   start the animation as soon as the level loads
    isCycleAnim = 1   and loop it

So a `dynamic` with no [DYNAMIC] block at all is already moving when you walk
in - that is "self-playing", and it is what the rotunda's blades are (37 of
its 50 animated actors). isStartAnim = 0 makes it wait for a START; a door or
a lift is not in this set because it waits to be triggered. The other mode
plays everything with a track, trigger or no trigger.

Each actor wraps its own track at its own length, because nothing in the game
synchronises them either.

----------------------------------------------------------------------------
UNLOCKING THINGS ON A DELAY
----------------------------------------------------------------------------
Actors ▸ Preview domain unlocks, and Level ▸ Build the key-unlocks-domains
demo, which lays out a level with one domain of every type and an item_key
that opens them one after another.

An [ON_COMPLETE] fires when its owner finishes - the item is taken, the kills
are done. It can name nine targets, objName plus objName_1 .. objName_8, and
send them all one command. THE DELAY IS PER SECTION, NOT PER TARGET.
entIACTIVE_OBJ::ParseIActionData reads the objName list in a loop and then,
once, outside that loop, reads a single `delay`. So this does not stagger
anything:

    [ON_COMPLETE]                    ← wrong
    objName   = "&dom_tpt_a"
    objName_1 = "&dom_tpt_b"
    cmd       = "UNLOCK"
    delay     = 1
    delay_1   = 3                    ← read by nothing

and this does:

    [ON_COMPLETE]                    ← right
    objName = "&dom_tpt_a"
    cmd     = "UNLOCK"

    [ON_COMPLETE_1]
    objName = "&dom_tpt_b"
    cmd     = "UNLOCK"
    delay   = 3

The preview replays the schedule and FLASHES each volume as its delay elapses
- a pulse toward white - because an unlocked domain looks exactly like a
locked one otherwise, and there is no other way to see the sequence without
launching the game. "Re-stagger this script" rewrites an owner's sections with
an even spacing.

----------------------------------------------------------------------------
THEMES
----------------------------------------------------------------------------
Tools ▸ Themes. Click a theme to try it at once. Every colour can be changed on
its own: the window, the 3D view and each kind of domain. "Save as my theme" keeps
your version under its own name, Cancel puts everything back the way it was. The
choice is restored on the next launch.

Fonts are deliberately NOT themeable: a theme that could change the font could
also make the editor unreadable, and there would be no way back from inside it.

----------------------------------------------------------------------------
START_POS - WHERE THE PLAYER APPEARS
----------------------------------------------------------------------------
Every level needs one. gsPLAYER reads the spawn straight off the instance:

    animINST::GetPos(inst, &player.pos)
    animINST::GetDir(inst, &player.dir)      // the matrix's Z axis

so a level with no start_pos has nowhere to put the player and cannot be
entered. File ▸ New now places one on the floor it generates, facing +Z, and
File ▸ Validate says so if a level has none.

MULTIPLE SPAWNS are for Fragmatch and Treasure Hunt: place as many as you want
and the game picks one. Only the `start_pos` PREFIX matters - the shipped
levels number them every way there is:

    lev_mpdm_2_city   start_pos01 … start_pos20
    lev_mpdm_4_cave   start_pos, start_pos1 … start_pos24
    lev_mpdm_5_lom    start_pos_1 … start_pos_20

A spawn point takes NO SCRIPT, no tpl and no class. Not one of the 66 spawns
across the levels here carries any of them - it is a position and a facing and
nothing else. Use the facing arrow (View ▸ SNIA facing arrows) to see which way
a player will be looking, and the inspector's Face buttons to aim it.

----------------------------------------------------------------------------
PICKUPS ARE ANCHORS
----------------------------------------------------------------------------
Add ▸ item pickup places a SNIA with class 'item' and the tpl you choose, and
nothing else - no LPTA template. The engine draws a STOCK pickup from its tpl
name (item_medkit3 is the same big medkit in every level), so a template for
one is loaded and then ignored while your geometry sits in the file doing
nothing. Object ▸ convert to LPTA refuses a stock pickup name for that reason.

A CUSTOM pickup is different and is a shipped pattern: keep class 'item', give
it a name of its own, and supply your own model. lev_1_4_corridors does exactly
that with Actor_STG_Ammo01…15 - eight class-'item' instances that DO have
templates. So the rule is about the stock NAME, not the class.

The full pickup table, with what each one actually grants, is in
Tools ▸ Scripting reference.

----------------------------------------------------------------------------
THE TEMPLATE SCRIPT - WHERE AN ACTOR'S BEHAVIOUR LIVES
----------------------------------------------------------------------------
A door is not a door because of its geometry. It is a door because of the
01BA property sheet inside its TEMPLATE:

    [DOOR]
    nmbLocks = 0
    radOpen = 20
    isOneWay = 1

    [SOUND]
    name = "object_gates_open"
    animSeq = "OPEN"

193 of the 209 templates in the shipped levels carry one. Select an LPTA mesh
- or any SNIA that instances it - and the inspector's "Template script" pane
edits it. The section picker is ordered by what that CLASS actually uses
(a door offers DOOR, SOUND_CHN, SOUND, SOUND_1, ON_ACTIVATE… first), "Add
section" pastes a skeleton with the section's real keys and what each does,
and the dropdown below carries whole working sheets lifted from the shipped
templates.

It is the template's sheet, so every instance of that template changes at
once. That is usually what you want - nine doors, one behaviour.

  ONE SHEET WINS, AND IT IS NOT A PER-KEY FALLBACK

    int animINST::GetBool(inst, section, key, out) {
        sheet = inst->propertySheet;
        if (sheet != NULL || (sheet = inst->tpl->propertySheet) != NULL)
            return psSHEET::GetBool(sheet, section, key, out);
        return 0;
    }

  The template's sheet is read ONLY when the instance has none at all. Give
  an instance a script with one unrelated section and every section of the
  template's is ignored - and _sioReadPSheet allocates a sheet for any 01BA
  it reads, so even an empty instance script shadows the template. Across the
  twelve shipped levels, 184 instances name a scripted template and not one
  of them carries its own sheet. File ▸ Validate reports any place you have
  created that situation, and the log says so when you apply a script.

----------------------------------------------------------------------------
IMPORTING AN ACTOR (.wra) - HOW ITS TEXTURES ARE RESOLVED
----------------------------------------------------------------------------
A material pass stores an INDEX into the level's texture list, never a name.
city's wooddet1 is index 23 THERE and means nothing anywhere else, so an
index is not something that can travel. The name is. Export therefore records
{index: name} for every pass the actor references, and import resolves each
one against the list of the level you are editing right now:

  the name is already in this level  →  reuse that slot's id
  the name is new                    →  append it, and use the new id
  no usable name                     →  this level's "white" slot (added if
                                        the level hasn't got one)
  a source-level lightmap page       →  the pass is removed, not rebound

Nothing is ever left holding the source level's id. That last point is the
whole game: GetListNmb is three instructions with no bounds check and no sign
check, so an index past the end reads unmapped memory and -1 reads
this+0x14C. A pass drawn in white is a visible, fixable mistake; a pass
holding index 43 in a nine-texture level is a crash on load.

The white fallback also rescues .wra files exported by an older build, whose
recorded map is missing every pass the old scanner couldn't see. Import ▸ the
log line says how many passes were merged by name, how many lightmap passes
were dropped, and how many landed on white.

The level's GLOBAL property sheet (chunk 1E 02) is now carried through whole.
The editor only models its [MUSIC] section, and it used to write back that
section alone - so on a level whose sheet starts with something else, saving
silently deleted the rest. lev_10_4_zeus opens with

    [DYNAMIC]
    isStartAnim=No
    isCycleAnim=No

before its [MUSIC] block, and lev_2_1_amph carries an [AI_PROP] section after
it; both used to be lost on export. The original text is now kept and only the
[MUSIC] section is substituted, so a level you never touched the music on saves
byte-identical.

----------------------------------------------------------------------------
WHY A DIFFUSE TEXTURE LOOKS SHUFFLED
----------------------------------------------------------------------------
Same family of bug as the lightmap one above, one layer lower down. Before an
object's UVs can be read at all, the reader has to decide which of two face
LAYOUTS the object uses, and that decision was made by a test that read the
u32 at +2 as a SIZE:

    pos + 6 + size <= len(data)

It is an absolute END OFFSET. Read as a size it passes only while the file is
more than about twice as long as the offset - which is to say, for objects in
the first half of the file, and not for the ones after. When it failed,
detection fell through to the other layout, whose reader skips 14 bytes and
strides 10 where this one skips 10 and strides 6. The diffuse read then landed
on the SECOND pass triple of each face, which indexes the LIGHTMAP pool, and
the object came back wearing another texture's coordinates - polySurface1019_#7
in mpdm_5_lom, polySurface508_#27 in mpdm_3_quarry, Gate_#39 in 10_3, and 48
more across the shipped levels. Fixing the test to compare against the end
offset moves all 51 back onto the right layout, and no object in any shipped
level now indexes past its own UV pool.

----------------------------------------------------------------------------
WHY TREE LEAVES LOOK WRONG, AND ALWAYS WILL
----------------------------------------------------------------------------
This one is not a bug in the file and cannot be fixed by editing it. A
sob_tree's leaves are flat cards, and wrsobTREE::InitLeaves turns every child
of a node whose name starts with "leaves_root" into a BILLBOARD at load time:
the card is rotated so its local +Z faces the camera, every frame. It also
marks them double-sided, shadowless and non-colliding.

So the orientation baked into the file is the orientation the artist happened
to model in, and the game never draws them that way. Neither does their
lightmap: the bake belongs to a surface that then turns to face you, so the
lit side wanders. lev_4_2_plateau has 88 such cards - 37 on oak1 alone - and
31 of them carry no name flag at all, which is why nothing in the file marks
them out.

View ▸ billboards (key b) turns the cards to face the viewport camera, so you
see what the player sees. A leaves_root whose own name contains "_v" gets the
upright variant instead - flag 0x2000 zeroes the view vector's Y, so the card
spins about Y and never tips. A node named &bb or &bbv asks for the same
treatment by name, anywhere in the level, tree or not.

----------------------------------------------------------------------------
EFFECTS THAT ANIMATE THEMSELVES
----------------------------------------------------------------------------
Some classes attach an objMOD_TEX_FRAME_ANIM at INIT and walk a sprite sheet
by OFFSETTING the node's UVs - sfx_flame's FLAME node (8 columns of 4, 30
cells, 1.5s) and wr_ui_cherep's cherep node (4x4, 16 cells, 2s) are the two
in the shipped data, and ui.lg has both. View ▸ animate effects plays them.

Two details are worth knowing if you author one. First, the offset is ADDED
to the node's existing UVs, so a sheet only works if the node was modelled
against cell 0. Second, the step is the FRAME size in texels, not the grid
pitch: the flame's 30 frames are 60x120 in a 512x512 image, and stepping by
1/8 and 1/4 instead of 60/512 and 120/512 would drift by the margins the
artist left round each cell. The engine picks each instance's starting phase
at random, so two flames side by side are never in step; the preview uses a
hash of the instance name instead, which is out of step in the same way and
does not shimmer differently every time you open the level.

----------------------------------------------------------------------------
TRAMPOLINES: HEIGHT IS A RISE, NOT A SPEED
----------------------------------------------------------------------------
    [TRAMPOLINE]
    height = 30
    speedXZ = 12
    target = Actor_trampoline_02

trmpTRAMPOLINE::GetSpeedThrow solves vy = sqrt(2 * g * height), so `height` is
the APEX RISE in world units - the pad throws you thirty units up, and means
the same thirty whatever gravity is.

WHAT HAPPENS AFTER THAT IS ONE ARC, NOT A TURN. With a target set, the engine
calls cgmGetThrowSpeed_H, which solves the flight time from vy and the height
difference - the larger root of y0 + vy·t - g·t²/2 = y1 - and then divides the
horizontal distance by that time. The result is a single parabola that peaks
`height` above the pad and comes down ON the target. It does not go up and
then travel across. speedXZ is not even read while a target is set: the source
reads it only in the `else` branch where GetStr(target) failed.

Without a target the same vy is combined with the pad's own facing (the Z axis
of its instance matrix) times speedXZ, and the arc returns to the pad's own
height after 2·vy/g seconds - so the range is speedXZ · 2·vy/g, and a pad with
no speedXZ is a straight-up bounce. Gravity is the player's 30 units/s² (2
underwater, 0 while flying - plrPLAYER::ProcessINIT and the medium switch at
the end of ProcessPhysics), and it sets the timing; the apex is `height`
whatever it is.

View ▸ trampolines draws exactly that parabola, with a ring at the apex, an
arrow head on the way up, a cross where you land, and a circle of radius
randShift around the landing point when one is set.

THE FAILURE CASE IS WORTH KNOWING. The quadratic has no root when the target
sits MORE than `height` above the pad, and the engine's response is to leave
the horizontal speed at zero - you go straight up and the target is never
reached. Nothing in the file marks that pad as broken, so the preview draws it
in the warning colour with a dashed line to the target it cannot make, and the
inspector says why.

Leave height out and the engine derives it from the HORIZONTAL distance to the
target: under 20 units gives 15, over 60 gives 30, and in between it ramps
(d - 20) * 0.375 + 15. All 102 pads across the ten shipped levels that have
them set it outright, so the derived form is there for yours. randShift
scatters the landing point. The inspector spells out which of these is in play
for the selected pad.

----------------------------------------------------------------------------
REBAKING A LEVEL THE DEVELOPERS ALREADY LIT
----------------------------------------------------------------------------
Their lights are in the file, so a rebake starts from the same data they had.
What it does NOT have is their baker, so the job is to get as close as the
evidence allows and be honest about the rest. Measured against the shipped
lev_4_3_hephaestus pages - sampling each atlas texel at the world point its
own face maps it to - four things were wrong, and they were worth more than
any amount of guessing at constants:

THE SHADOW CASTERS ARE THE LIGHTS AT near 10000. hephaestus has three
(sun_light1_1 and two ref_lights) against sixteen local fills at near 15,
far 45. Shadowing every light buries the level; shadowing none loses its
shape. Shadowing only these three scores better than either, and it is what
you said the convention was.

THE SKY IS NOT A SHADOW CASTER. The NEBO dome is a shell over the whole level
carrying `&ln`, and with it in the occluder set it blocked the sun for 148 of
862 sample points - more than any building. `&ln` is objOBJ flag 8, "excluded
from lighting", so it is not part of the lit world at all: it now neither
receives light nor blocks it, and nor does anything marked `&ns`.

THE FALLOFF IS LINEAR. pteSPOT::GetColor @00118091 is an inlined lerp from 1
at the light to 0 at the radius - no inverse square, no smoothstep. Squaring
it, which is what this baker did, made every fill light fall short of the
surfaces the shipped atlas has lit.

AND A DIRECT-LIGHTING BAKE IS NOT WHAT THEY MADE. Theirs has indirect bounce:
where our shadow ray says "occluded", their atlas still averages 0.33/0.36/0.49
against an ambient floor of 0.13/0.17/0.27 - about half the light is still
arriving. Two knobs in the bake dialog stand in for it. "Light kept in shadow"
(0.5) carries that fraction through a blocked ray, and "Exposure" (0.8) scales
the direct term; both were fitted against the shipped pages, and the error
surface is flat enough around them that nudging either is reasonable.

One more thing mattered as much as any of the lighting. A chart per triangle
pair - 9805 of them for 281 objects - spends the atlas on gutters, and the
result is a mosaic. Faces that share an edge, a normal and a plane are now
one chart, and each chart gets a 3x3 blur inside its own rectangle (never
across a seam), which is what removes the staircase from a shadow edge four
texels wide. The developers' density, measured off their pages, is 0.92
texels per world unit - the same ballpark as ours; theirs looked smooth
because its values change gradually, and now so do ours.

Bake ▸ the page limit now defaults to the number of pages the level already
has, so a rebake of a shipped level lands at its original texel density
instead of spreading thinner over more pages.

WHAT IS STILL NOT THE SAME: their bake has real indirect light, so it has
soft local contrast we approximate with a flat fraction. Expect a rebake to
read as the same lighting in the same colours, not as a pixel match.

----------------------------------------------------------------------------
THE SHADOW CASTERS ARE A LIGHTING RIG, NOT SUNS
----------------------------------------------------------------------------
The lights at near=10000 are the ones the artists marked as shadow casters,
and the convention holds across all seventeen shipped levels that have been
checked: every one of them sits at 10000 exactly, between none and twelve per
level (lev_2_3_gallery has twelve, five levels have none).

What they are NOT is suns over the level. In every level they stand OUTSIDE
its bounds - a ring around it, and frequently BELOW it: lev_2_5_coliseum's sit
at y=-191, y=+201, y=+385, y=-300 around a level whose floor is at y=-28. Each
one therefore lights the side of the level it faces and the level's own body
blocks the rest. Measured by casting a ray from every sampled face toward the
light:

    lev_4_3_hephaestus  sun_light1_1     21%% of the faces that point at it
                        ref_light32_2     5%%
                        ref_light32_1     3%%
    lev_2_3_gallery     best of twelve   40%%
    lev_4_2_plateau     light32           0%%

Treating them as directional suns instead of point lights changes almost
nothing (3%% -> 5%% on hephaestus): it is the geometry in the way, not the
distance. So there is no fix here, only a fact - and the fact is why HARD
SHADOWS ARE NOW OFF BY DEFAULT in the bake dialog. Switching on twelve
casters that each reach a sliver of the level stacks twelve hard-edged
slivers, which is exactly the weird lighting you would be exporting.

When shadows are on they are cast from the WHOLE level: every object blocks
light, whether it receives any or not, except the backdrops the engine marks
`&ln`.

WHICH LIGHTS CAST - and this is the one that used to look broken. "Hard
shadows from" is now a choice, and the dialog prints how many lights each
setting would actually use in the level in front of you:

    none      no hard shadows. The default.
    ticked    every light whose own "casts hard shadows" box is ticked.
    authors   the shipped convention: a near radius out at 10000.
    all       every light in the level.

"authors" was the only rule there was, and it is meaningless in a level you
built yourself, because nothing the editor places has a near anywhere near
10000. So ticking "Cast hard shadows" in your own level did nothing at all
and there was no way to tell. Use "ticked" for your own lights; "authors" is
for re-baking a shipped level the way its artists set it up.

----------------------------------------------------------------------------
LIGHTING A MODELLED SURFACE
----------------------------------------------------------------------------
Charts are the patches the atlas is cut into, and until now a chart was one
flat surface: faces were grouped only when they lay in the SAME PLANE. That
is right for a wall and useless for anything sculpted. An imported terrain
grid has no two quads coplanar, so every quad became its own chart - 1257 of
them on one 512 atlas, five texels each - and the result reads as horizontal
streaks rather than lighting. The old exporter's levelTerrainTest atlas is
exactly that.

Faces that merely FACE THE SAME WAY are now grouped as well, up to about 57
degrees from the region's average normal, and the same terrain becomes 133
charts of real size. A texel in one of those is placed on the actual triangle
under it, not on the region's average plane, so its shadow ray starts on the
surface and its normal is the surface's.

Nothing about a flat level changes: the coplanar pass still claims walls and
floors first, and only what it leaves over reaches this.

----------------------------------------------------------------------------
IMPORTING A MESH
----------------------------------------------------------------------------
Add ▸ Import mesh reads .obj and .fbx (binary and ASCII), and the result is
ONE object that can use SEVERAL textures - which is what a level object is.
lev_2_1_amph's `obj347&fl` is 300 faces drawing from five textures in five
contiguous runs; an import is built the same way, with the faces sorted by
texture so the runs come out contiguous.

What it keeps that the old .obj reader threw away:

  UVs        `vt` per corner, flipped in v - Wavefront and FBX put v=0 at the
             bottom of the image, the engine puts it at the top.
  MATERIALS  `usemtl` per face, and the .mtl beside the file maps each
             material to its `map_Kd` texture. A material whose texture name
             the level ALREADY has binds to that slot instead of adding a
             second one.

The dialog reports what it found, which textures the level does not have yet,
a scale suggestion, and a Z-up to Y-up toggle for files out of Blender or Max.

----------------------------------------------------------------------------
THE OBJECTS TAB
----------------------------------------------------------------------------
Next to Textures: ready-made objects, starting with the sky.

The dome is sized to the level, drawn from the inside, and named
`NEBO_&ln_&lt_&nc_&ds` - unlit, no collision, double-sided. Without those it
bakes into the lightmap, shadows the whole level from above, or stops the
player.

It needs a 2:1 .pct: u wraps once around the horizon, v runs horizon to
zenith, which is why the game's sky textures are 1024x512 and 512x256. Set
your texture folder to the game's and search "sky" in the Textures tab - the
panel lists whatever the open level already has, sky-looking names first.

The ring's seam column is duplicated (103 vertices rather than the shipped
97). Closing the circle back onto vertex 0 reuses its u=0, so the last
segment ran the whole image backwards across one slice of sky.

----------------------------------------------------------------------------
FRAMES: WHAT A SEQUENCE'S LENGTH MEANS, AND WHERE IT STARTS
----------------------------------------------------------------------------
A sequence from frame A to frame B is |B - A| frames, not |B - A| + 1, and
the files say so. Take every shipped sequence that carries a duration (671 of
them) and divide its frame span by its seconds: the commonest answer is
exactly 30.00 fps, for 90 sequences, with a second cluster at exactly 60.00.
Counting the endpoints as well gives 31.0 and 60.5, which are not frame rates
anyone picks. So a door whose track runs 0..30 is a 30-frame door; the
inspector used to call it 31.

WHERE AN ACTOR STANDS WHEN IT IS NOT PLAYING is a separate question, and the
file does not always answer it well. lev_10_1_lava's Actor_cage sits 17.5
units above its real position on its static node matrices and drops into
place as soon as it is posed one frame into its own track - which is what
the game does, because it steps the animation before the first draw.

ANIM_START_FRAME_DEBUG is that frame and it DEFAULTS TO 0 - which is not the
same as off. Posing at frame 0 is what fixes the cage; on lev_10_1_lava it
moves 13 meshes, and frame 0 and frame 1 agree on every one of them, so the
editor does not need to step anybody's animation forward to get the right
answer. Actors > Animation start frame changes the number or switches posing
off entirely, and it takes effect on the next open, because posing replaces
vertices. A mesh is only moved when the pose differs by more than 0.05 units,
so the sampler's numerical noise is not mistaken for a pose, and a mesh you
have moved by hand is never touched.

----------------------------------------------------------------------------
STOPPING PART-WAY THROUGH AN ANIMATION
----------------------------------------------------------------------------
Someone asked how Will Rock's doors reverse without finishing their
animation, when a game like Serious Sam cannot, and whether anything else in
the game does it. There are TWO answers, because there are two different
things an interrupted animation can do, and the engine has both.

WHAT MAKES EITHER POSSIBLE is that an animation here is a CURSOR, not a state
machine. animINST::SetAnimSeq @004c4e81 writes its third argument straight
into inst->animTime with no clamp and no snap, and the owner decides whether
to advance it at all. Any frame is therefore a valid place to be.

FREEZING - dynDYNAMIC and everything registered under its $DYN class id
(0x2444594e): `dynamic`, `sob_blade`, `sob_geyser`, `sob_niche`, `sob_spike`,
`sob_tra_altar`, `sob_tra_camera`. STOP clears the running bit and does NOT
touch the cursor; dynDYNAMIC::ProcessFRAME @189875 only calls AdvanceTime
while that bit is set, so the instance stops being advanced and holds the
exact frame it was on. TOGGLE resumes it with SetAnimSeq(sameSeq, sameTime).
lev_mpdm_1_rotunda is the demonstration: Actor_button_03 and _04 send TOGGLE
to its six sob_blades and to blade_cylinder, and the blades stop dead
wherever they happen to be. Across the 48 shipped levels that is 150 dynamic
instances, 92 sob_blades and 54 sob_niches.

REVERSING - doorDOOR, and only doorDOOR. A door has one track: every OPEN /
CLOSE pair in the shipped levels (127 of them) is the same frames run
backwards, OPEN a..b and CLOSE b..a. On a direction change
doorDOOR::ProcessFRAME @0054401f calls

    SetAnimSeq(inst, otherSeq, duration - inst->animTime)

handing the new sequence the MIRROR of how far the old one got, so half open
becomes half closed and the door carries on from where it is. ProcessINIT
makes that safe by overwriting the OPEN sequence's duration in the template
with the CLOSE one's when they differ. Of the 77 SetAnimSeq call sites in the
engine, exactly two use this form and both are in doorDOOR.

AND WHAT CANNOT DO EITHER: bttnBUTTON (`button`, `sob_tra_button`) has the
door's exact layout - PUSH and POP, the same two sequence-index fields, the
same state flags, 47 instances in the shipped levels - but every switch
passes a literal 0.0, so a button caught mid-push restarts its pop from frame
0 and snaps. Everything else - the projectiles, the effects, the AI - plays
from the start.

The inspector says which of the three an actor does.

----------------------------------------------------------------------------
CTRL+ENTER APPLIES
----------------------------------------------------------------------------
Every SNIA and LPTA field needs Apply before it means anything - which is
right, half-typed values should not reach the document - but it put a mouse
trip at the end of every edit. Ctrl+Enter runs the same Apply the button does,
from anywhere, and it deliberately still fires while you are typing: the
moment you want it is with the caret still in the field you just changed. In
an Entry, plain Enter already applied; this is for the script box, where
Enter has to insert a newline.

----------------------------------------------------------------------------
BAKING, AND EDITING A BIG LEVEL, GOT FASTER
----------------------------------------------------------------------------
Three things were quadratic-ish in all but name:

THE SHADOW RAY collected every triangle whose cell touched the ray's bounding
box. For a sun 300 units away that box is most of the level, so each texel
tested thousands of triangles. It now walks the grid cell by cell along the
ray and returns on the first blocker: lev_4_3_hephaestus went from over ten
minutes to about a minute, with the same 2.4 million rays.

THE LIGHT LOOP ran every light against every texel. Two tests per chart --
the chart's box against the light's sphere, and the chart's plane against the
light -- throw out the sixteen fills before the inner loop sees them.

AND EVERY EDIT DEEP-COPIED THE DOCUMENT for undo: 0.83 s per add, delete or
drag in lev_6_3_temple, and again on the undo itself. Nothing writes into a
vertex or face list any more (an edit builds a new list and assigns it), so
the snapshot copies the entities and SHARES their geometry. Undo snapshot
0.83 s -> 0.01 s, delete 0.97 s -> 0.06 s.

----------------------------------------------------------------------------
WHEN THE VIEWPORT SCRAMBLES AND STAYS SCRAMBLED
----------------------------------------------------------------------------
GL state is global and it is STICKY: it survives to the next frame. So an
unbalanced state change is not a glitch for the rest of that frame, it is a
glitch forever.

That is what "turning fog off with actors on wrecks the viewer" was. The
translucent skin drawn for a fog/water/lava volume switched depth WRITES off
and never switched them back - _gstate_reset looks like the thing that would,
but it only forgets the cached enable/disable bookkeeping and the depth mask
was never part of it. Everything drawn after the lava in lev_mpdm_6_towers
therefore wrote no depth, and so did every frame after that one. The reason it
looked like a FOG bug is the giveaway: the fog pass ends with its own
glDepthMask(GL_TRUE), so while fog was on it quietly repaired the damage each
frame, and the moment you turned fog off there was nothing left to repair it.

Fixed at the source, and each frame now also STARTS from a known state - depth
mask on, blend and stipple off, fill mode, GL_LESS - so the next unbalanced
call anyone writes cannot outlive the frame that made it. There is a test that
scrambles all four deliberately before a frame and checks the frame after is
unaffected, and one that fuzzes 120 combinations of the view toggles over a
level with lava and one with water.

----------------------------------------------------------------------------
LAVA AND WATER ACTORS, AND THE COLOUR PICKER
----------------------------------------------------------------------------
A fog/water/lava actor used to be drawn as a translucent coloured box with
wireframe edges INSTEAD of its mesh, so you could not see its texture, its
lightmap or its real shape. That was deliberate - it shows where a volume
starts and ends - but it is the wrong default for a surface the player walks
up to. It is now View ▸ "Lava/water actors as coloured volumes", off by
default.

Lights are edited with a colour picker: drag the ring on the saturation and
brightness square, pick the hue on the strip beside it, or type R G B - each
side follows the other, and the light in the viewport follows both as you
drag. The square is one image rather than a few hundred canvas rectangles,
which is the difference between selecting a light costing 117 ms and 39 ms.

The outliner has its own scrollbar and takes the mouse wheel, and the split
between it and the inspector is draggable. The inspector takes the wheel
anywhere inside it now, including over a label or an entry - the canvas is
covered by its own children, and the wheel used to reach only the gaps. Its
resize handler also set the frame width from inside its own <Configure>
handler, which fired the handler again: that feedback loop is the judder when
the panel moves.

----------------------------------------------------------------------------
`dom_` IS NOT `&dom` - AND NINE BUILDINGS WERE HIDING BEHIND IT
----------------------------------------------------------------------------
Two things make an object a trigger volume rather than geometry, and a third
one that used to be in the test was wrong.

`&dom` anywhere in the name is the engine's own rule: eleven IsAddObj
functions, each a strstr for a "&dom_..." substring, and nothing else claims a
volume. fc == 0x39 is the other: bit 0x8 of that word keeps the object out of
the render list, so it is invisible IN GAME, and all 372 such objects in the
shipped levels are untextured, unlit trigger polygons.

A BARE `dom_` PREFIX IS NEITHER. Without the ampersand nothing claims the
object and the name is just a name the artist picked. Seventeen objects across
four shipped levels are named that way and are ordinary architecture -
lev_2_2_city's dom_fin_#65 is a 45-vertex, 41-face building with a diffuse
texture and a lightmap page, and that level has nine of them. Treating the
prefix as a domain kept all nine out of the mesh pass and drew them as
translucent boxes, which is what "some objects are missing in 2_2" was.

It was costing them their lighting as well. The mesh writer refuses a lightmap
material pass on anything that reads as a domain - correctly, since a trigger
is not a lit surface - so every save of lev_2_2_city dropped those nine
objects' lightmap pools on the way out.

----------------------------------------------------------------------------
OPENING ONE LEVEL AFTER ANOTHER
----------------------------------------------------------------------------
Replacing the document is not just dropping a reference. Several caches in
the viewport are keyed by id(), and CPython hands the addresses of the objects
it has just collected straight back to the next level's - so a cache entry
left over from the previous level does not go stale quietly, it gets given to
a new mesh. Opening plateau and forest alternately, eighteen meshes were
drawing the other level's billboard cards by the third pass, and the cache
itself grew by a level's worth every time.

File ▸ Open and File ▸ New now clear all of them in one place, and the
billboard cache carries a geometry stamp in its key as well, so a recycled
address cannot be believed even if an entry did survive. The fog/water/lava
skin had the same shape of bug for a different reason: it is keyed by ACTOR
NAME and invalidated by a counter that only moves when the volumes inside one
document change - and a freshly loaded level starts that counter at the value
the cache was already holding, so a fog level's skin followed you into the
next level and painted any actor that happened to share a name.

Two related fixes while the lid was off. The pick pass now draws billboards
WHERE THEY ARE DRAWN - it was painting the file's vertices into the pick
buffer while the screen showed the rotated card, so clicking a leaf card
selected nothing and clicking the empty space beside it selected the card.
And the effects clock used to invalidate every display list in the level
fifteen times a second to advance two flames; it now drops only the animated
nodes' own lists.

----------------------------------------------------------------------------
WHEN DOMAINS PILE UP
----------------------------------------------------------------------------
A busy level is a wall of translucent boxes stacked five deep and nothing is
readable. View ▸ declutter domains (shift+V) has four controls, all reversible
and none of them touching the file:

  HIDE BY KIND     most of the time you want one kind and the other eleven
                   are noise; this is the single biggest win.
  HEIGHT SLICE     keep only the volumes whose vertical slab crosses one Y
                   band, so two floors of triggers stop drawing on top of
                   each other.
  SOLO SELECTION   the selected volume and nothing else.
  EDGES ONLY       every volume still draws, as a wireframe - the fill is
                   what makes a stack opaque, not the count.

They compose, and the per-kind colours from the theme stay in force under all
of them, so what survives a filter is still identifiable at a glance.
"""

import os
from wr_sheets import tpl_sheets
from wr_views import HideMixin, ViewsMixin, PlayHereMixin, shown
from wr_autosave import AutosaveMixin
from wr_modelcheck import ModelCheckMixin
import sys
import math
import colorsys
import copy
import threading
import time
import collections
import traceback

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import wr_lgedit_core as core

try:
    import wr_authoring as AUTH
except Exception:
    AUTH = None

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

try:
    from OpenGL import GL
    try:
        from OpenGL import GLU
    except Exception:
        GLU = None
    _HAS_GL = True
except Exception:
    _HAS_GL = False

try:
    from pyopengltk import OpenGLFrame
    _HAS_GLFRAME = True
except Exception:
    _HAS_GLFRAME = False


THEME = {
    "bg_main":     "#0f1a0f",
    "bg_panel":    "#0a140a",
    "bg_panel2":   "#081208",
    "bg_canvas":   "#000000",
    "bg_field":    "#0c140c",
    "bg_button":   "#1a2e1a",
    "bg_button2":  "#162614",
    "fg_text":     "#c8e8c0",
    "fg_label":    "#a8d0a0",
    "fg_dim":      "#5a7a54",
    "accent":      "#ffbb33",
    "wire":        "#44aa55",
    "domain":      "#33bbdd",
    "dom_act":     "#ffa23a",
    "dom_ai":      "#ff6b4a",
    "dom_arena":   "#ff3d6e",
    "dom_clean":   "#9aa5b1",
    "dom_kill":    "#e02020",
    "dom_msg":     "#ffd166",
    "dom_mus":     "#b06bff",
    "dom_secret":  "#f7b733",
    "dom_snd":     "#35d0a0",
    "dom_tpt":     "#4ade80",
    "dom_vis":     "#8a7dff",
    "dom_unclaimed": "#7a7f88",
    "snia":        "#ffe066",
    "domain_lpta": "#ff66cc",
    "helper":      "#9a7bd6",
    "camera":      "#66e0ff",
    "grid":        "#1e3a1e",
    "warn":        "#ff8800",
    "font":        ("Consolas", 10),
    "font_small":  ("Consolas", 9),
    "font_head":   ("Consolas", 11, "bold"),
}

_THEME_DEFAULTS = dict(THEME)

GETTING_STARTED = """\
════════════════════════════════════════════════════════════════════════════
  START HERE
════════════════════════════════════════════════════════════════════════════

You have just opened the editor and there is a stone floor in front of you.
That is a new level: one floor object and one start_pos, which is where the
player appears. It is already playable.

----------------------------------------------------------------------------
1.  MOVING AROUND
----------------------------------------------------------------------------
  Hold the RIGHT mouse button and move the mouse to look around.
  While it is held, W A S D fly, Space goes up, C goes down.
  Shift sprints, Ctrl creeps. The mouse WHEEL sets how fast you fly.
  Middle-drag slides the view sideways.
  F frames the whole level. G frames whatever is selected.

  Flying accelerates and coasts to a stop. It used to move one fixed step per
  key REPEAT, so the speed you got was your operating system's repeat rate: a
  pause, then a burst, then nothing between repeats.

  There is no orbit and the wheel does not zoom. Fly instead - it is the same
  camera the game uses and it does not get lost.

  KEYBOARD LAYOUTS: every shortcut is matched by the PHYSICAL key, so they all
  keep working on a Cyrillic, Serbian or any other non-Latin layout. Tk reports
  the CHARACTER a key produces, and on those layouts W does not produce "w" -
  which is why none of the shortcuts used to fire at all. Tools ▸ Keyboard
  shortcuts lists every binding and lets you reassign any of them: pick a row,
  press the keys you want, Backspace to unbind.

----------------------------------------------------------------------------
2.  THE FIVE THINGS A LEVEL IS MADE OF
----------------------------------------------------------------------------
  MESH OBJECTS   The walls, floors and props you can walk on. Add ▸ Mesh.
                 These are the level's own geometry.

  DOMAINS        Invisible boxes that DO something when you walk into them:
                 teleports, triggers, AI areas, music zones. They have no
                 texture and never will - they are volumes, not surfaces.
                 Add ▸ Domain.

  SNIA ANCHORS   A named point with a position and a direction. On its own it
                 is a marker (start_pos is one). Give it a tpl name and it
                 becomes a pickup, an enemy, or a placed actor. Add ▸ SNIA.

  LIGHTS         Only used when you BAKE a lightmap; the game reads the baked
                 texture, not the lights. Add ▸ Light.

  LPTA ACTORS    Doors, buttons, lifts, water, fog - anything that moves or
                 behaves. An actor is a TEMPLATE (its meshes, its animation,
                 its behaviour script) plus a SNIA that places it. One
                 template, as many placements as you like.
                 Actors ▸ Preview animation plays one, so you can see the
                 door open instead of reading its keyframe table.

  EFFECTS        A SNIA with a `class` on it: sfx_flame, sob_geyser,
                 sfx_portal. The class is C++ behaviour in the engine, and
                 each one needs particular NODE NAMES in its template. Get
                 one wrong and the game says nothing at all - it creates the
                 entity and the entity does nothing. Help ▸ Effect classes
                 lists what each needs; Tools ▸ Validate level checks it.

----------------------------------------------------------------------------
3.  A FIRST LEVEL, IN ORDER
----------------------------------------------------------------------------
  1. Block it out.       Add ▸ Mesh for floors and walls. Select something and
                         press W to move it, E to rotate, R to scale. The Step
                         box is your grid - everything snaps to it.

  2. Texture it.         The Textures tab lists the level's texture slots.
                         Select an object, click a texture. Tools ▸ Set game
                         folder… first, so the editor can find the real images.

  3. Put the player in.  A start_pos is already there. Move it where you want
                         to begin, and use the Face buttons to aim it - the
                         green arrow is the direction you will be looking.

  4. Add something that  Add ▸ Actor imports a door, button or lift from
     moves.              another level (a .wra file). Its behaviour lives in
                         the template script, in the inspector.

  5. Add pickups.        Add ▸ item pickup. These are anchors - the game draws
                         them itself, they need no geometry from you.

  6. Light it.           Add ▸ Light, then Lightmap ▸ Bake. Until you bake,
                         the level is lit flat.

  7. Check it.           File ▸ Validate. It reads the level the way the ENGINE
                         does and tells you what would break.

  8. Save.               File ▸ Save. Every save is verified before it is
                         written.

----------------------------------------------------------------------------
4.  PLEASE READ THIS BEFORE YOU EDIT A SHIPPED LEVEL
----------------------------------------------------------------------------
  You can OPEN any of the game's own levels, look at everything in them, and
  copy actors out of them. That all works.

  What is NOT ready is editing the GEOMETRY of a level the game shipped.

  Moving, scaling, deleting or retexturing the mesh objects in a dev level is
  not supported yet. The editor will let you do it and will write a file, and
  that file may load - but the level's original geometry carries data the
  editor does not fully model, and the results are not trustworthy. Treat a
  dev level as read-only reference.

  What IS safe on a dev level:
    - opening it and flying around it
    - reading and editing scripts, template scripts and the music
    - moving, aiming and scaling SNIA instances and lights
    - exporting actors out of it into your own level
    - splitting a welded node into pieces with face mode (Shift+F). This only
      re-cuts geometry that is already there and the halves keep their UVs,
      per-face textures and lightmap UVs - but it does count as a geometry
      edit, so the same caution applies to what you do with the pieces.

  For your OWN levels - anything you built here from File ▸ New - geometry
  editing is fully supported.

----------------------------------------------------------------------------
5.  WHEN SOMETHING LOOKS WRONG
----------------------------------------------------------------------------
  File ▸ Validate is the first thing to try. It checks the things that
  actually break a level: chunk structure, the scene tree the way the engine
  reads it, every LPTA template through the engine's own template reader,
  texture indices, spawn points, and script keys that are read as numbers.

  The LOG panel at the bottom right says what every action did.

  If clicking selects the wrong thing, Select ▸ What is clickable narrows it
  down - or turns selection off entirely so you can just fly. If it selects
  too MUCH - a whole room instead of one column - the level welded those
  pieces into one node; Shift+F and click takes just the piece you pointed at.

  If a shortcut does nothing, check your keyboard layout is not the problem
  (it should not be - they are matched by physical key) and then look at
  Tools ▸ Keyboard shortcuts, where you can reassign anything.

  If an actor's LIGHTING looks wrong -- shadows in the wrong place, a texture
  that seems to come from somewhere else on the atlas -- that was a real bug
  and it is fixed. An LPTA node can contain child nodes, and the lightmap UV
  pool was being read by scanning to the end of the SUBTREE, so a parent took
  its innermost grandchild's pool: lev_10_4_zeus's Actor_Throne has a
  1360-face mesh that was indexing a 126-entry pool. 268 of the 2730 actor
  meshes in the shipped levels were affected. The scan now stops at the first
  child, and a pool whose indices do not fit is dropped rather than used.

  A second bug hid behind that one, and it is also fixed. Faces were found by
  searching for the FF 00 tag and then stepping two bytes past each hit -- but
  a UV index of 255 with a zero high byte writes those exact two bytes INSIDE
  the material block, so the search landed mid-material and every later face
  shifted by one. The result was a mesh whose lightmap was not out of range,
  just scrambled: the throne read the atlas one face out of step the whole way
  along. Both readers now share one walk that steps over the material block by
  its own length instead of hunting for the next tag, which corrected a further
  276 of the 2711 actor meshes -- 47 in lev_9_4_courtyard alone, including the
  Trojan horse.

  Do not judge a lightmap by whether neighbouring faces agree at a shared
  vertex. An actor's lightmap pool holds one entry per face CORNER (a 1128-face
  mesh carries 3384 entries, indexed 0,1,2 / 3,4,5 / ...), so faces on opposite
  sides of a chart seam are supposed to disagree, and a low agreement score
  means nothing on its own. The honest check is to draw the UV triangles over
  the .pct atlas and see whether they land on its baked islands.

  If an object shows as WHITE and you know it is textured, that was a
  material-run bug and it is fixed. An object's 04 01 block is a list of pairs
  -- an 05 01 giving (first_face, count) and an 0B 01 holding that run's
  texture ids -- and it was being read by scanning for the 0A 01 tag. A run
  length or start of 266 is stored as the bytes 0A 01 00 00, which IS that tag.
  lev_3_1_plateau's obj407_1& has a 266-face first run and a second starting at
  face 266, so the scan hit both length fields, read a texture id out of the
  bytes after them, threw those away as out of range, and filed the real ids as
  LIGHTMAPS. The object came back with no texture, fell through to `white`, and
  was then hidden by the helper rule below. It is 376 faces of cliff wearing
  skaly_0977 and skaly_0980. The block is now walked as a chunk chain, and the
  runs are read for both face modes rather than only mode 1 -- which also
  recovered lev_mpdm_1_rotunda's staircase and lev_2_4_cages' two spiral steps.

  If a big untextured white surface is in the way, check its NAME before
  assuming it is a helper. The editor used to hide any mesh whose every
  material was the level's `white` placeholder, on the reasoning that nobody
  textures what nobody sees. That was wrong: lev_3_1_plateau's obj407_1& is
  376 faces of white and lev_mpdm_1_rotunda's lestn_01_&fl is a staircase, and
  neither is a helper. The engine has no such rule either -- SetExtraObjFlags
  hides a mesh for `&dom` or `&h` in its name and never looks at its material.
  So a helper is now a mesh some AI_PROP navArea / navBanCross key points at,
  or one whose name says so AND which was never textured. View ▸ Helper meshes
  as volumes controls how those are shown; anything else that is white is
  simply untextured, which is worth knowing rather than hiding.

  If WATER OR LAVA does not render at all, that was a face-block bug and it is
  fixed. The 06 01 block was found by scanning for its tag bytes, and `06 01`
  turns up inside vertex floats just as readily as `FF 00` does inside UV data.
  lev_3_1_plateau's river, grid6_, has 837 vertices and a false hit 384 bytes
  before the real block; the reader took a face count of 225,129,879 out of the
  middle of a coordinate and gave up, so the mesh loaded with 837 verts and no
  faces. Both readers now walk the chunk chain from the vertex block instead --
  every chunk carries its own end offset, so the next sibling needs no
  searching. Six actor meshes across the shipped levels were affected.

  A fog whose `color` has a FOURTH number is scaled by it. lev_3_1_plateau
  writes `color = 255, 14, 30, 44` with farIntensity 0.95; read without the
  alpha that is a near-opaque red fog over a blue river, and with it the faint
  warm tint the level actually has. Marked inferred, not confirmed: ShadeVert
  packs the vertex colour with four ftol() calls whose arguments the decompile
  lost, so where alpha enters the blend cannot be read directly -- only that it
  is carried into the shader rather than dropped, and that this is the reading
  the levels match.

  COLLISION ONLY ON ONE SIDE - you fall through a floor from above but stand
  on it from below. That is a collision chunk missing a whole FACING, and it
  is now reported. Tools ▸ Validate level compares the 22 02 fine list against
  the geometry and names any object whose up- or down-facing faces are all
  absent. A handful of faces missing is the exact voxel walk doing its job on
  a grazing triangle; a whole facing is a broken chunk.

  The reason a broken chunk STAYS broken is worth knowing: save_lg re-emits
  the source 1F 02 chunk verbatim unless the geometry was edited. That is the
  right default - the shipped chunks are better than anything generated, and
  rebuilding a big level costs seconds - but it means loading and saving a
  bad level gives you the same bad level, however many times you do it. Tools
  ▸ Rebuild collision throws the old chunk away and regenerates it from the
  geometry on the next save, without you having to nudge a vertex to fake an
  edit.

  KEYFRAMES: IF THE BOX DOES NOT MOVE, it is almost certainly not bound. An
  animation key does NOT name the node it drives. The node points at the key,
  through its own 00FA field, and a key nothing points at is written to the
  file, passes every check, and is never played. lev_8_3_lift's
  Actor_button_01 has three mesh nodes and only one of them (sphere8) is wired
  up; keys authored against the other two do nothing at all. The keyframe
  editor now says so: the key picker lists the NODES each key drives and
  labels an unbound key "no node (inert)", the status line warns when the key
  you are editing is one of those, and "Bind node to this key" writes the 00FA
  field so it starts playing.

  And you no longer type coordinates blind. A key's XYZ is a LOCAL offset from
  the node's base, composed with the node's matrix and the SNIA placement
  before anything reaches the screen, so the numbers on their own mean very
  little - and nothing at all about the SHAPE of the motion. The Keyframes tab
  is now a graph editor, laid out the way every animation tool settled on:

      a RULER       frames across the top, with the playhead on it. Drag it to
                    scrub; the viewport preview follows.
      a DOPE SHEET  one row per channel - position, rotation, scale - with a
                    diamond per key. This is the TIMING: drag a diamond
                    sideways to retime a key without touching its value.
      a CURVE view  value against frame, one coloured line per component in
                    the usual X red / Y green / Z blue. This is the SHAPE:
                    drag a square to change one component of one key.
      a MOTION PATH the same curve drawn in the 3D viewport in world space,
                    with a marker on every key and a hot marker at the
                    playhead. This is WHERE, and it is the part that was
                    missing.

  Double-click adds a key, Delete removes the selection, ctrl-drag snaps to
  whole frames, right-drag pans, the wheel zooms (shift+wheel on the curve
  zooms the value axis), and a rubber band selects. The editor's own "How
  this works" tab walks through the four things that have to line up - the
  key, the node BINDING, the sequence and the bounding volume - in the order
  they bite. "Take value from
  selection" still goes the other way: move an object to where you want the
  key, press it, and the offset is measured for you.

  No bezier handles, deliberately. The engine's spline evaluator walks a
  channel-2 track linearly - wranim samples it that way and so does this
  editor - so drawing handles would be inventing an interpolation the format
  cannot store.

  THE CUTSCENE CAMERA has its own gizmo: a body box with a lens frustum,
  built in the camera's own basis so it points where the shot points, plus an
  up spike so roll is readable. It is drawn at the camera's position on the
  FIRST FRAME of each cutscene rather than at the cinematic SNIA's anchor,
  which is 739 units away in lev_6_1_cave and tells you nothing. The whole
  camera path is drawn with it: the eye track bright, the look-at track
  dimmed, a tick at every key and a sight line joining the two every few keys,
  which is what makes the aim readable. It draws through geometry, because a
  shot framed from inside a wall still needs to be findable. View ▸ Cutscene
  camera + path turns it off.

  CUTSCENES -- Actors ▸ Cinematic camera to play them, Actors ▸ Add cinematic
  camera to make one. A cinematic actor has no geometry and
  an empty animation list, so it used to show as an empty template. Its three
  parts are apart: the camera PATH is a single 03AC chunk on the LEVEL that
  every cutscene there slices (03AD base matrix, 03AE field of view, 03B1 eye
  spline, 03B2 look-at spline); the frame SPAN is the template's animation
  sequence, which also fixes the rate -- 90 frames over 5000 ms is 18 fps, and
  every cutscene has its own; and the SCRIPT is the template's [FRAME_<n>]
  sections, one per frame at which a fade, cut, sound, spawn or entity command
  fires. The dialog lists them, plays the camera through the viewport and
  scrubs it, and shows what fires when.

  Adding one writes all three pieces, because any missing piece is silent: the
  template, a SNIA instance of it (without which the class is never created and
  the template is simply never read), and a camera path IF the level has none.
  A level that already has a path keeps it -- every cutscene there slices the
  same 03AC chunk, so replacing it would move every other shot in the level.

  THE SHOT IS YOURS. It used to write an orbit and only an orbit, so the one
  thing "add a cinematic camera" could not do was author the shot you wanted.
  Four kinds now:

    viewport   starts where the viewport camera is, then asks you to fly to
               where the shot should END and takes that. Compose by flying;
               this is the one to use.
    dolly      a straight move between two points you type
    hold       locked off, looking at one point -- a cutscene that just
               watches a door open is a shot
    orbit      circles a point, which is what it always did

----------------------------------------------------------------------------
MOVING GEOMETRY (Actors ▸ Add moving object…)
----------------------------------------------------------------------------
Select the meshes you want to move, then open it. They leave the scene and
become the LPTA actor's geometry. With nothing selected you get a plain box,
which is the fallback rather than the point.

WHAT DRIVES IT and HOW IT MOVES are separate questions, because in the
shipped data they are. lev_mpdm_2_city has all four side by side:

  null760          door     OPEN 0-30, CLOSE reversed, 500 ms, ONE CUBE and
                            NO SCRIPT AT ALL. This is the door class reused
                            as an obstacle: doorDOOR::ProcessFRAME tests the
                            player against the default radOpen every frame
                            and the block gets out of the way. Nothing was
                            written to make that happen.
  Actor_door_01    door     six meshes, OPEN over 1900 ms and CLOSE over
                            2100 ms -- the two sequences carry their own
                            durations, so a door can close slower than it
                            opens.
  Actor_fence_01   dynamic  OPEN 0-30, CLOSE 31-60 FORWARD. The return here
                            is a second forward range, not a reversal.
  Actor_button_01  button   PUSH 0-29, POP reversed.
  Actor_fence_29   dynamic  no animation list at all - a static LPTA.

So: pick the class for how it should be driven, then say whether it slides,
turns or both, how long each direction takes, and whether the return plays
the forward keys backwards or is its own range. Both return styles ship, so
both are offered.

`door` needs no script. `dynamic` gets [DYNAMIC] isStartAnim / isCycleAnim
and optionally a domain that sends it START.

  A new cutscene is created with nmbLocks = 1, so it waits rather than playing
  on load. Point some object's [ON_COMPLETE] at it with cmd = "UNLOCK" and that
  is what starts it; the dialog will wire a chosen object up for you, adding a
  numbered [ON_COMPLETE_n] rather than overwriting one the object already has.
  A key pickup is the usual trigger: pick up item_key, its picks complete, its
  ON_COMPLETE unlocks the shot, the shot plays.

  MIND THE COUNT. An ON_COMPLETE fires when its owner's counter reaches zero,
  and the counter is invisible unless you read the sheet. [ITEM] nmbPicks is
  the one that catches people: it also sets isMoveUponUnlock, so a SINGLE item
  relocates after each pickup and has to be collected that many times.
  lev_1_2_vase_temple's Actor_key is one key with nmbPicks = 6 - hang a
  cutscene off it and picking the key up once does nothing at all, six times
  is what it wants. [IACTIVE] nmbLocks is the same idea for UNLOCKs. Tools ▸
  Validate level now lists both under "what has to happen first". It reports
  the number rather than judging it: nmbLocks is also driven by AI spawn
  progression that never appears as an UNLOCK in any sheet, so a count with no
  visible unlocker is perfectly normal and calling it unreachable was wrong.

  W A S D belong to the CAMERA, and only while the right mouse button is held.
  Pressing them with an object selected does not move the object and is not
  meant to -- nudging is on the arrow keys and Page Up / Page Down. The four
  view toggles that used to share those letters have moved off them, so nothing
  is bound twice: domain volumes D→V, SNIA gizmos S→H, LPTA actors A→K, face
  culling C→U.

  THE TOOLS ARE ON 1 2 3 4 (select, move, rotate, scale), not Q W E R. They
  were on Q W E R, which put Move on W -- a camera key, so the one tool you
  reach for most had a shortcut that could never fire. The digit row collides
  with nothing. Tools ▸ Keyboard shortcuts reassigns any of it.

  If a LAVA OR WATER POOL is capped by a slab of the noIcon placeholder, that
  was the editor drawing a fog volume as geometry, and it is fixed. A `lava` or
  `water` SNIA's template holds nodes of three kinds, and waterLIQUID sorts
  them by name at load with a case-sensitive strstr:

      ...&fog...     a ground-fog VOLUME, handed to a pteFOG_GROUND shader.
                     Never drawn -- which is why nobody minded that the artist
                     left it on noIcon.
      ...&caust...   caustics. Dropped outright at load.
      anything else  a liquid SURFACE, animated from the [WATER] sheet.

  The editor now hides the first two and draws the fog as the slab it is: the
  node's own footprint, running down from it by [PTE_SHADER] depth, in the
  shader's own colour. Stand inside one and the viewport hazes over the way the
  game does. lev_6_1_cave's four pools are 213, 69, 10 -- the orange over the
  lava. View ▸ Ground fog volumes turns all of it off.

  The parameters are NOT on the template. They are on the fog node's own
  property sheet, under [PTE_SHADER] with type = "fog", which is the generic
  route pteMANAGER::CreateShader uses for every shader class. Searching a level
  for a [FOG] section finds nothing; Help ▸ Effect classes lists the keys.

  If an EFFECT does nothing in game - a torch that never lights, a geyser
  that never erupts, a portal that opens once - the cause is almost always a
  node name its class could not find, or a script key of the wrong type.
  Neither one is reported by the game. Tools ▸ Validate level reports both,
  and Help ▸ Effect classes says what that class wanted.

  Help ▸ Controls / help is the full reference. Help ▸ Scripting reference is
  every section, key and value the engine understands, taken from the levels
  themselves.
"""

GL_CYAN = (0.30, 0.78, 0.95)

THEMEABLE = [
    ("camera",     "Cameras"),
    ("bg_main",    "Window background"),
    ("bg_panel",   "Panel background"),
    ("bg_panel2",  "Panel background, alternate"),
    ("bg_canvas",  "Empty space in the 3D view"),
    ("bg_field",   "Text field background"),
    ("bg_button",  "Button"),
    ("bg_button2", "Button, pressed"),
    ("fg_text",    "Text"),
    ("fg_label",   "Labels"),
    ("fg_dim",     "Dimmed text and hints"),
    ("accent",     "Selection / active"),
    ("wire",       "Mesh wireframe"),
    ("domain",     "Domains (no type suffix)"),
    ("dom_act",    "Domains: action / script trigger (&dom_act)"),
    ("dom_ai",     "Domains: enemy spawn / AI area (&dom_ai)"),
    ("dom_arena",  "Domains: arena encounter (&dom_arena)"),
    ("dom_clean",  "Domains: cleanup (&dom_clean)"),
    ("dom_kill",   "Domains: instant death (&dom_kill)"),
    ("dom_msg",    "Domains: on-screen message (&dom_msg)"),
    ("dom_mus",    "Domains: music tempo change (&dom_mus)"),
    ("dom_secret", "Domains: secret found (&dom_secret)"),
    ("dom_snd",    "Domains: ambient sound (&dom_snd)"),
    ("dom_tpt",    "Domains: teleport (&dom_tpt)"),
    ("dom_vis",    "Domains: visibility portal (&dom_vis)"),
    ("dom_unclaimed", "Trigger-shaped volumes NO engine system claims"),
    ("domain_lpta", "Fog / water / lava volumes carried by an LPTA"),
    ("helper",     "Helper meshes (nav areas, splines)"),
    ("snia",       "SNIA anchors"),
    ("grid",       "Grid"),
    ("warn",       "Warnings"),
]

THEMES = {
    "Terminal green": {},
    "Slate": {
        "bg_main": "#171a1f", "bg_panel": "#12151a", "bg_panel2": "#0e1116",
        "bg_canvas": "#000000", "bg_field": "#1b1f26", "bg_button": "#252b34",
        "bg_button2": "#1e232b", "fg_text": "#d5dae2", "fg_label": "#aab3c0",
        "fg_dim": "#6b7686", "accent": "#5fb0ff", "wire": "#6c7a8c",
        "domain": "#37c2a8", "domain_lpta": "#ff70c8", "snia": "#ffd166",
        "dom_act": "#ffa94d", "dom_ai": "#ff7a5c", "dom_arena": "#ff5c86",
        "dom_clean": "#8e99a6", "dom_kill": "#f0453f", "dom_msg": "#ffd98a",
        "dom_mus": "#a98bff", "dom_secret": "#ffc250", "dom_snd": "#4fe0b8",
        "dom_tpt": "#5fe08c", "dom_vis": "#8fa0ff", "dom_unclaimed": "#6f757e",
        "camera": "#66e0ff",
        "helper": "#9d8cff",
        "grid": "#2a303a",
        "warn": "#ff9f43",
    },
    "Amber CRT": {
        "bg_main": "#1a1206", "bg_panel": "#140e04", "bg_panel2": "#100b03",
        "bg_canvas": "#000000", "bg_field": "#1c1408", "bg_button": "#33240c",
        "bg_button2": "#291d09", "fg_text": "#ffcf8a", "fg_label": "#e0ac5f",
        "fg_dim": "#8a6b3a", "accent": "#7fd6ff", "wire": "#c08f3c",
        "domain": "#6fd7c8", "domain_lpta": "#ff7ad0", "snia": "#ffe9a0",
        "dom_act": "#ffb066", "dom_ai": "#ff8f6b", "dom_arena": "#ff7096",
        "dom_clean": "#a7b0ba", "dom_kill": "#ff5a4a", "dom_msg": "#ffe1a3",
        "dom_mus": "#c0a6ff", "dom_secret": "#ffcf72", "dom_snd": "#6fe8c8",
        "dom_tpt": "#7fe8a0", "dom_vis": "#a4b4ff", "dom_unclaimed": "#8b929b",
        "camera": "#2f9fd0",
        "helper": "#c0a6ff",
        "grid": "#3a2a10",
        "warn": "#ff7043",
    },
    "Paper": {
        "bg_main": "#eceae4", "bg_panel": "#e2e0d8", "bg_panel2": "#d8d5cc",
        "bg_canvas": "#000000", "bg_field": "#ffffff", "bg_button": "#d2cfc5",
        "bg_button2": "#c4c1b6", "fg_text": "#23252a", "fg_label": "#43464d",
        "fg_dim": "#7b7f88", "accent": "#c2410c", "warn": "#b45309",
        "wire": "#8a8f96", "grid": "#333333",
    },
}


LIGHTMAP_BAKE_DEFAULTS = {"keep": 0.0, "expose": 1.0, "ambient": 0.0, "gap": 1.5,
                          "density": 4.0, "soften": "light",
                          "unlimited": False, "model": 2}


def lightmap_saved_settings(saved, look=None):
    out = dict(LIGHTMAP_BAKE_DEFAULTS)
    saved = dict(saved or {})
    for k in ("keep", "expose", "ambient", "gap"):
        saved.pop(k, None)
    out.update(saved)
    out.update(look or {})
    out["unlimited"] = False
    out["model"] = LIGHTMAP_BAKE_DEFAULTS["model"]
    return out


SCRIPT_TEMPLATES = {
    "Teleport (entry)":
        '[TELEPORT]\nanchor="DEST_ANCHOR"\nnmbLocks = 0\n\n[DOMAIN]\nheight = 16',
    "Teleport (locked exit)":
        '[TELEPORT]\nanchor="RETURN_ANCHOR"\nnmbLocks = 1\n\n[DOMAIN]\nheight = 16',
    "Teleport + unlock on enter":
        '[TELEPORT]\nanchor="DEST_ANCHOR"\nnmbLocks = 0\n\n[DOMAIN]\nheight = 16\n\n'
        '[ON_COMPLETE]\ncmd = "UNLOCK"\nobjName = "TARGET&dom_tpt"',
    "Domain (bare volume)":
        '[DOMAIN]\nheight = 16',
    "Button (reset / toggle)":
        '[BUTTON]\nisPushOnce=No\n\n[ON_START]\ncmd = "ACTIVATE"\n'
        'objName = "TARGET_A"\nobjName_1 = "TARGET_B"\n\n[DOMAIN]\nheight = 16',
    "Trampoline (SNIA)":
        '[TRAMPOLINE]\nheight = 30\ntarget = "OTHER_TRAMPOLINE"',
    "Music zone (global)":
        '[MUSIC]\nsoft="hall_soft"\nhard="hall_fight"\nfight="hall_fight"\ncur="soft"',
    "AI spawn zone (&dom_ai_*)":
        '[IACTIVE]\nnmbLocks=1\n\n[AI_SPAWN]\ntimeOppSpawn=1\noppClass="ai_mino"\n'
        'nSpawnFirst=8\nnMaxSimultSame=8\nnKillComplete=25\nnSpawn=25',
    "AI spawn + message + unlock":
        '[IACTIVE]\nnmbLocks=1\n\n[AI_SPAWN]\ntimeOppSpawn=1\noppClass="ai_mino"\n'
        'nSpawnFirst=8\nnMaxSimultSame=8\nnKillComplete=25\nnSpawn=25\n\n'
        '[ON_ACTIVATE]\nnAction=1\nobjName = "msg"\ncmd = "SHOW"\n'
        's1_id = "LIN_W_message_id"\ndelay = 1.8\n\n'
        '[ON_COMPLETE]\nobjName="TARGET"\ncmd="UNLOCK"\ndelay=5\n\n'
        '[ON_COMPLETE_1]\nobjName="&dom_ai_next"\ncmd="UNLOCK"\ndelay=30\n\n'
        '[ON_COMPLETE_2]\nobjName = "music"\ncmd = "SET"\ns1_tempo = "hard"\ndelay = 1',
    "Item pickup → unlock (SNIA)":
        '[ON_COMPLETE]\nobjName="&dom_ai_mino"\nobjName_1="&dom_ai_bird"\ncmd="UNLOCK"\ndelay = 0\n\n'
        '[ON_COMPLETE_1]\nobjName = "music"\ncmd = "SET"\ns1_tempo = "fight"\ndelay = 1\n\n'
        '[ON_COMPLETE_2]\nobjName = "msg"\ncmd = "SHOW"\ns1_id = "LIN_W_get_weapon"\ndelay = 0.3',
    "Ammo/actor lock (SNIA)":
        '[IACTIVE]\nnmbLocks=1',
    "Message show (ON_ACTION)":
        '[ON_ACTION]\nnAction=1\nobjName = "msg"\ncmd = "SHOW"\n'
        's1_id = "LIN_W_message_id"\ndelay = 1.0',
    "Music set tempo (s1_tempo = soft | hard | fight)":
        '[ON_COMPLETE]\nobjName = "music"\ncmd = "SET"\ns1_tempo = "hard"\ndelay = 1',
    "Level-exit teleport":
        '[TELEPORT]\nsceneName = "lev_1_1_outdoor"\nisLevelComplete = Yes\n'
        'nmbLocks = 2\n\n[DOMAIN]\nheight = 16',
    "AI spawn → unlock exit + key":
        '[AI_SPAWN]\ntimeOppSpawn=.3\noppClass="ai_mino"\nnSpawnFirst=2\n'
        'nSpawn=10\nnKillComplete=10\n\n'
        '[ON_COMPLETE]\nobjName="&dom_tpt_end"\nobjName_1="keytofinish"\ncmd="UNLOCK"',
    "Locked trigger → unlock target":
        '[IACTIVE]\nnmbLocks=1\n\n[ON_UNLOCK]\nobjName="&dom_tpt_end"\ncmd="UNLOCK"',
}

MUSIC_TRACKS = [
    "City_Soft", "City_Hard", "City_Fight",
    "Greek_Soft", "Greek_Hard", "Greek_Fight",
    "Indoor_Soft", "Indoor_Hard", "Indoor_Fight",
    "dungeon_soft", "Dungeon_Fight",
    "hall_soft", "hall_fight",
    "waterfall_soft", "waterfall_hard",
    "stonemine",
]
MUSIC_TRACKS_LC = {t.lower(): t for t in MUSIC_TRACKS}

MUSIC_FAMILIES = {
    "City":      {"soft": "City_Soft",      "hard": "City_Hard",      "fight": "City_Fight"},
    "Greek":     {"soft": "Greek_Soft",     "hard": "Greek_Hard",     "fight": "Greek_Fight"},
    "Indoor":    {"soft": "Indoor_Soft",    "hard": "Indoor_Hard",    "fight": "Indoor_Fight"},
    "Dungeon":   {"soft": "dungeon_soft",   "hard": "waterfall_hard", "fight": "Dungeon_Fight"},
    "Hall":      {"soft": "hall_soft",      "hard": "hall_fight",     "fight": "hall_fight"},
    "Waterfall": {"soft": "waterfall_soft", "hard": "waterfall_hard", "fight": None},
    "Stonemine": {"soft": "stonemine",      "hard": None,             "fight": None},
}


def _music_sheet(fam, cur="soft", long_keys=False, extra=""):
    slots = MUSIC_FAMILIES[fam]
    k = (lambda n: n + "Music") if long_keys else (lambda n: n)
    lines = ["[MUSIC]"]
    for slot in ("soft", "hard", "fight"):
        t = slots.get(slot)
        if t:
            lines.append('%s = "%s"' % (k(slot), t))
    lines.append('%s = "%s"' % (k("cur"), cur))
    return "\n".join(lines) + (("\n\n" + extra) if extra else "")


MUSIC_PRESETS = {"(none)": ""}
for _fam in MUSIC_FAMILIES:
    _have = [s for s in ("soft", "hard", "fight") if MUSIC_FAMILIES[_fam].get(s)]
    _note = "" if len(_have) == 3 else "  [%s only]" % "/".join(_have)
    MUSIC_PRESETS["%s - start soft%s" % (_fam, _note)] = _music_sheet(_fam, "soft")
    if MUSIC_FAMILIES[_fam].get("hard"):
        MUSIC_PRESETS["%s - start hard%s" % (_fam, _note)] = _music_sheet(_fam, "hard")
del _fam, _have, _note


if AUTH is not None:
    for _k, (_script, _help) in AUTH.PATTERNS.items():
        SCRIPT_TEMPLATES[_k] = _script
    SCRIPT_TEMPLATE_HELP = {_k: _h for _k, (_s, _h) in AUTH.PATTERNS.items()}
    del _k, _script, _help
else:
    SCRIPT_TEMPLATE_HELP = {}


KEY_LETTER_X11 = {
    10: "1", 11: "2", 12: "3", 13: "4", 14: "5", 15: "6", 16: "7", 17: "8",
    18: "9", 19: "0", 20: "minus", 21: "equal",
    24: "q", 25: "w", 26: "e", 27: "r", 28: "t", 29: "y", 30: "u", 31: "i",
    32: "o", 33: "p", 34: "bracketleft", 35: "bracketright",
    38: "a", 39: "s", 40: "d", 41: "f", 42: "g", 43: "h", 44: "j", 45: "k",
    46: "l", 47: "semicolon", 48: "apostrophe", 49: "grave",
    52: "z", 53: "x", 54: "c", 55: "v", 56: "b", 57: "n", 58: "m",
    59: "comma", 60: "period", 61: "slash", 65: "space",
}

KEY_LETTER_WIN = dict(
    [(c, chr(c).lower()) for c in range(0x41, 0x5B)]
    + [(c, chr(c)) for c in range(0x30, 0x3A)]
    + [(0x20, "space"), (0xBA, "semicolon"), (0xBB, "equal"), (0xBC, "comma"),
       (0xBD, "minus"), (0xBE, "period"), (0xBF, "slash"), (0xC0, "grave"),
       (0xDB, "bracketleft"), (0xDD, "bracketright"), (0xDE, "apostrophe")])

KEY_MODIFIER_KEYSYMS = {
    "Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R",
    "Meta_L", "Meta_R", "Super_L", "Super_R", "Caps_Lock", "Num_Lock",
    "Scroll_Lock", "ISO_Level3_Shift", "Mode_switch",
}

SHOW_FACE_TOOL = True
SHOW_AXIS_BUTTONS = False

KEY_PLAIN_KEYSYMS = {
    "space", "Left", "Right", "Up", "Down", "Prior", "Next", "Home", "End",
    "Delete", "BackSpace", "Return", "Escape", "Tab", "Insert",
    "apostrophe", "comma", "period", "slash", "semicolon", "grave",
    "bracketleft", "bracketright", "minus", "equal", "plus",
}
KEY_PLAIN_KEYSYMS |= {"F%d" % i for i in range(1, 13)}
KEY_PLAIN_KEYSYMS |= {"KP_%s" % k for k in
                      ("Add", "Subtract", "Multiply", "Divide", "Enter")}

KEY_ACTIONS = [
    ("file", "new",            "New level",                  "ctrl+n"),
    ("file", "open",           "Open level",                 "ctrl+o"),
    ("file", "save",           "Save",                       "ctrl+s"),
    ("file", "save_as",        "Save as",                    "ctrl+shift+s"),
    ("file", "playtest",       "Playtest level (box_test)",  "F5"),
    ("file", "play_here",      "Play from here",             "F6"),
    ("file", "playtest_opts",  "Playtest options",           "shift+F5"),
    ("edit", "undo",           "Undo",                       "ctrl+z"),
    ("edit", "redo",           "Redo",                       "ctrl+y"),
    ("edit", "redo_alt",       "Redo (alternate)",           "ctrl+shift+z"),
    ("edit", "copy",           "Copy",                       "ctrl+c"),
    ("edit", "paste",          "Paste",                      "ctrl+v"),
    ("edit", "delete",         "Delete selection",           "Delete"),
    ("edit", "duplicate",      "Duplicate \u00d7N",             "ctrl+d"),
    ("edit", "join",           "Join selected",              "ctrl+j"),
    ("edit", "separate",       "Separate selected",          "ctrl+shift+j"),
    ("edit", "mirror",         "Mirror",                     "ctrl+m"),
    ("tool", "tool_select",    "Select tool",                "1"),
    ("tool", "tool_move",      "Move tool",                  "2"),
    ("tool", "tool_rotate",    "Rotate tool",                "3"),
    ("tool", "tool_scale",     "Scale tool",                 "4"),
    ("tool", "axis_xz",        "Axis: XZ (ground)",          "x"),
    ("tool", "axis_y",         "Axis: Y (up)",               "y"),
    ("tool", "scale_x",        "Scale axis X",               "shift+x"),
    ("tool", "scale_y",        "Scale axis Y",               "shift+y"),
    ("tool", "scale_z",        "Scale axis Z",               "shift+z"),
    ("tool", "scale_all",      "Scale uniformly",            "shift+u"),
    ("tool", "rot_x",          "Rotate about X",             "alt+x"),
    ("tool", "rot_y",          "Rotate about Y",             "alt+y"),
    ("tool", "rot_z",          "Rotate about Z",             "alt+z"),
    ("sel",  "select_all",     "Select all",                 "ctrl+a"),
    ("sel",  "select_similar", "Select similar",             "shift+g"),
    ("sel",  "find_focus",     "Find in the level list",     "ctrl+f"),
    ("sel",  "select_pattern", "Select by name pattern",     "ctrl+shift+f"),
    ("sel",  "pick_domains",   "Pick DOMAINS only",          "shift+d"),
    ("sel",  "face_mode",      "Face-selection mode",        "shift+f"),
    ("sel",  "vert_mode",      "Vertex-selection mode",      "shift+v"),
    ("view", "frame_all",      "Frame all",                  "f"),
    ("view", "frame_sel",      "Frame selection",            "period"),
    ("view", "frame_actors",   "Frame LPTA actors",          "shift+a"),
    ("view", "hide_sel",       "Hide the selection",         "ctrl+h"),
    ("view", "hide_others",    "Show only the selection",    "shift+h"),
    ("view", "hide_none",      "Show everything hidden",     "alt+h"),
    ("view", "views",          "Camera views",               "ctrl+grave"),
] + [("view", "view_go_%d" % i, "Go to camera view %d" % i, "ctrl+%d" % i) for i in range(1, 5)
     ] + [("view", "view_keep_%d" % i, "Keep this camera view as %d" % i, "ctrl+shift+%d" % i) for i in range(1, 5)] + [
    ("view", "toggle_domains", "Show domain volumes",        "v"),
    ("view", "toggle_billboards", "Billboards face the camera", "b"),
    ("view", "domain_declutter", "Domains: declutter\u2026",     "alt+v"),
    ("view", "toggle_textures", "Show textures",             "t"),
    ("view", "toggle_cull",    "Face culling",               "u"),
    ("view", "toggle_lights",  "Light gizmos",               "l"),
    ("view", "light_preview",  "Preview level lights",       "shift+l"),
    ("view", "toggle_snias",   "SNIA gizmos",                "h"),
    ("view", "toggle_actors",  "LPTA actors",                "k"),
    ("view", "toggle_lm",      "Lightmap",                   "m"),
    ("view", "toggle_lm_mult", "Lightmap multiply",          "n"),
    ("view", "toggle_transp",  "Texture transparency",       "shift+t"),
    ("view", "toggle_flags",   "Object-name flags",          "shift+n"),
    ("view", "toggle_grid",    "Grid",                       "apostrophe"),
    ("move", "nudge_left",     "Nudge \u2212X",                 "Left"),
    ("move", "nudge_right",    "Nudge +X",                   "Right"),
    ("move", "nudge_fwd",      "Nudge forward",              "Up"),
    ("move", "nudge_back",     "Nudge back",                 "Down"),
    ("move", "nudge_up",       "Nudge +Y",                   "Prior"),
    ("move", "nudge_down",     "Nudge \u2212Y",                 "Next"),
    ("move", "snap_smaller",   "Snap step: smaller",         "bracketleft"),
    ("move", "snap_bigger",    "Snap step: bigger",          "bracketright"),
    ("move", "snap_toggle",    "Grid snap on / off",         "shift+apostrophe"),
    ("move", "snap_to_grid",   "Move selection onto the grid", "ctrl+apostrophe"),
    ("move", "grid_fit",       "Fit the grid to the selection", "ctrl+shift+apostrophe"),
    ("edit", "apply_inspector", "Apply inspector changes",    "ctrl+Return"),
    ("misc", "validate",       "Validate level",             "F8"),
    ("misc", "keyframes",      "Animate parts (pose & key)", "F9"),
    ("misc", "cine_editor",    "Cinematic camera editor",    "F7"),
    ("misc", "reference",      "Scripting reference",        "F1"),
]

SNAP_STEPS = ("0.125", "0.25", "0.5", "1", "2", "4", "5", "8", "10", "16",
              "25", "32", "50", "64", "100", "128", "256")

KEY_GROUPS = [("file", "File"), ("edit", "Edit"), ("tool", "Tools"),
              ("sel", "Selection"), ("view", "View"), ("move", "Nudge"),
              ("misc", "Other")]

FLY_ACTIONS = [
    ("fly_fwd",   "Fly forward",  "w"),
    ("fly_back",  "Fly back",     "s"),
    ("fly_left",  "Fly left",     "a"),
    ("fly_right", "Fly right",    "d"),
    ("fly_up",    "Fly up",       "space"),
    ("fly_down",  "Fly down",     "c"),
]


KEY_WASD_NOTE = """W A S D (and Space / C) fly the CAMERA whenever the viewport has
the keyboard (click it once); holding the right mouse button adds mouse look.
They never fire while you type in a field or with Ctrl / Alt held. Pressing
them with an object selected does not move the object: nudging is on the
arrow keys and Page Up / Page Down.

Because of that, the four view toggles that used to sit on those letters have
moved off them, so nothing is bound twice:

    domain volumes   D -> V        SNIA gizmos     S -> H
    LPTA actors      A -> K        face culling    C -> U

The Q W E R tool cluster stays where it is; W is the move TOOL, not a nudge,
and it only ever conflicts with flying while the right button is down.
Tools > Keyboard shortcuts reassigns any of it."""

if not SHOW_FACE_TOOL:
    KEY_ACTIONS = [r for r in KEY_ACTIONS if r[1] != "face_mode"]

DEFAULT_KEYBINDS = dict([(a, k) for _g, a, _l, k in KEY_ACTIONS]
                        + [(a, k) for a, _l, k in FLY_ACTIONS])


def key_base(e):
    ks = e.keysym or ""
    if ks in KEY_MODIFIER_KEYSYMS:
        return ks
    if len(ks) == 1 and ks.isascii() and ks.isalnum():
        return ks.lower()
    if ks in KEY_PLAIN_KEYSYMS:
        return ks
    code = getattr(e, "keycode", 0) or 0
    table = KEY_LETTER_WIN if sys.platform.startswith("win") else KEY_LETTER_X11
    return table.get(code) or ks


def key_token(e, alt=False):
    base = key_base(e)
    if not base or base in KEY_MODIFIER_KEYSYMS:
        return None
    mods = []
    st = getattr(e, "state", 0) or 0
    if st & 0x0004:
        mods.append("ctrl")
    if alt:
        mods.append("alt")
    if st & 0x0001:
        mods.append("shift")
    return "+".join(mods + [base])


def key_label(token):
    if not token:
        return "\u2014"
    parts = token.split("+")
    pretty = {"ctrl": "Ctrl", "alt": "Alt", "shift": "Shift",
              "apostrophe": "'", "space": "Space", "Prior": "PgUp",
              "Next": "PgDn", "Delete": "Del", "grave": "`",
              "comma": ",", "period": ".", "slash": "/", "minus": "-",
              "equal": "=", "semicolon": ";", "bracketleft": "[",
              "bracketright": "]"}
    out = []
    for i, x in enumerate(parts):
        if x in pretty:
            out.append(pretty[x])
        elif len(x) == 1:
            out.append(x.upper())
        else:
            out.append(x)
    return "+".join(out)


PICK_KINDS = ("objects", "snias", "lights", "domains", "lptas")
PICK_LABELS = {"objects": "Mesh objects", "snias": "SNIA anchors",
               "lights": "Lights", "domains": "Domains (trigger volumes)",
               "lptas": "LPTA actor meshes"}


def _safe_swatch(label, var):
    try:
        label.configure(bg=var.get().strip() or "#000000")
    except Exception:
        pass


def _catalog_pairs(key):
    try:
        return list(AUTH.CATALOG.get(key, ())) if AUTH else []
    except Exception:
        return []


def _snia_tpl_vocab(doc=None):
    pairs = []
    pairs += [(n, "pickup - " + d) for n, d in _catalog_pairs("items")]
    pairs += [(n, "engine template - " + d)
              for n, d in _catalog_pairs("engine_tpls")]
    try:
        import wr_runtime as _RTV
        _etpl = list(_RTV.ENEMY_TEMPLATES)
        _eby = {}
        for _c, _t in _RTV.CLASS_TEMPLATE.items():
            _eby.setdefault(_t, []).append(_c)
    except Exception:
        _etpl, _eby = [], {}
    for n in _etpl:
        cl = _eby.get(n)
        pairs.append((n, "enemy template - " + (
            "the file behind class %s; put the variant (_sniper, _fat ...) "
            "in Class" % " / ".join(sorted(cl)) if cl else
            "placed with an empty class, as a statue or prop")))
    names = {n for n, _d in pairs}
    if doc is not None:
        for n in sorted(tpl_sheets(doc)):
            if n not in names:
                pairs.append((n, "an LPTA template in this level"))
                names.add(n)
        for s in (getattr(doc, "snias", None) or []):
            t = (s.tpl or "").strip()
            if t and t not in names:
                pairs.append((t, "already used in this level"))
                names.add(t)
    return [n for n, _d in pairs], dict(pairs)


def _snia_cls_vocab():
    pairs = list(_catalog_pairs("classes"))
    seen = {n for n, _d in pairs}
    try:
        import wr_runtime as _RTV
        enemy = dict(_catalog_pairs("enemies"))
        for n in sorted(set(_RTV.SHIPPED_ENEMY_CLASSES) | set(enemy)):
            if n in seen:
                continue
            d = _RTV.describe_class(n)
            if n in enemy:
                d = enemy[n] + (" (" + d + ")" if d else "")
            pairs.append((n, "enemy - " + (d or "enemy class")))
            seen.add(n)
    except Exception:
        pass
    return [n for n, _d in pairs], dict(pairs)


def _template_choices():
    grouped = sorted(k for k in SCRIPT_TEMPLATES if " / " in k)
    plain = sorted(k for k in SCRIPT_TEMPLATES if " / " not in k)
    return grouped + plain


SCRIPT_CMDS = ["ACTIVATE", "DEACTIVATE", "LOCK", "UNLOCK", "USE_KEY", "PICK", "CLEAN",
               "SHOW", "STOP", "SET", "TOGGLE"]
SCRIPT_SECTIONS = ["TELEPORT", "DOMAIN", "IACTIVE", "AI_SPAWN", "ON_ACTION",
                   "ON_START", "ON_COMPLETE", "ON_COMPLETE_1", "ON_COMPLETE_2",
                   "ON_ACTIVATE", "ON_DEACTIVATE", "BUTTON", "TRAMPOLINE",
                   "MUSIC", "PORTAL", "DOOR"]


RT_BB_Y_ONLY = "y"

CAMERA_GIZMO_PX = 46.0
CAMERA_GIZMO_MAX_WORLD = 14.0


class Camera:

    def __init__(self):
        self.focus = [0.0, 0.0, 0.0]
        self.dist = 200.0
        self.yaw = math.radians(35)
        self.pitch = math.radians(55)
        self.fov = 55.0
        self.near = 0.5
        self.far = 1e6

    def eye(self):
        cp = math.cos(self.pitch)
        x = self.focus[0] + self.dist * cp * math.sin(self.yaw)
        y = self.focus[1] + self.dist * math.sin(self.pitch)
        z = self.focus[2] + self.dist * cp * math.cos(self.yaw)
        return (x, y, z)

    def orbit(self, dyaw, dpitch):
        self.yaw += dyaw
        self.pitch += dpitch
        lim = math.radians(89)
        self.pitch = max(-lim, min(lim, self.pitch))

    def world_per_pixel(self, view_h):
        view_h = max(1, int(view_h or 1))
        return 2.0 * self.dist * math.tan(math.radians(self.fov) * 0.5) / view_h

    def pan(self, dx, dy, view_h=None):
        ex, ey, ez = self.eye()
        fx, fy, fz = self.focus
        fwd = _norm((fx - ex, fy - ey, fz - ez))
        right = _norm(_cross(fwd, (0, 1, 0)))
        up = _cross(right, fwd)
        scale = (self.world_per_pixel(view_h) if view_h
                 else self.dist * 0.0018)
        for i in range(3):
            self.focus[i] += (-dx * right[i] + dy * up[i]) * scale

    ORBIT_SWEEP_DEG = 180.0

    def orbit_px(self, dx, dy, view_w, view_h):
        k = math.radians(self.ORBIT_SWEEP_DEG)
        self.orbit(dx * k / max(1, view_w), -dy * k / max(1, view_h))

    def zoom(self, factor):
        self.dist = max(0.05, min(1e6, self.dist * factor))

    def basis(self):
        ex, ey, ez = self.eye()
        fx, fy, fz = self.focus
        fwd = _norm((fx - ex, fy - ey, fz - ez))
        right = _norm(_cross(fwd, (0, 1, 0)))
        up = _cross(right, fwd)
        return fwd, right, up

    def look(self, dyaw, dpitch):
        eye = self.eye()
        self.yaw += dyaw
        self.pitch += dpitch
        lim = math.radians(89)
        self.pitch = max(-lim, min(lim, self.pitch))
        cp = math.cos(self.pitch)
        self.focus = [
            eye[0] - self.dist * cp * math.sin(self.yaw),
            eye[1] - self.dist * math.sin(self.pitch),
            eye[2] - self.dist * cp * math.cos(self.yaw),
        ]

    def fly(self, direction, step):
        for i in range(3):
            self.focus[i] += direction[i] * step

    def set_ortho_view(self, which):
        views = {
            "top":   (math.radians(0),  math.radians(89)),
            "front": (math.radians(0),  math.radians(2)),
            "side":  (math.radians(90), math.radians(2)),
            "iso":   (math.radians(35), math.radians(35)),
        }
        if which in views:
            self.yaw, self.pitch = views[which]

    def frame(self, lo, hi):
        self.focus = [(lo[0] + hi[0]) * 0.5, (lo[1] + hi[1]) * 0.5,
                      (lo[2] + hi[2]) * 0.5]
        span = max(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2], 1.0)
        self.dist = span * 1.6


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _norm(v):
    m = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if m < 1e-9:
        return (0.0, 0.0, 1.0)
    return (v[0] / m, v[1] / m, v[2] / m)


if _HAS_GLFRAME:
    _ViewportBase = OpenGLFrame
else:
    _ViewportBase = tk.Canvas


def _domain_colour(o, flash=0.0, doc=None):
    try:
        import wr_domtype
        key = (wr_domtype.kind_in(doc, o) if doc is not None
               else wr_domtype.kind_of(getattr(o, "name", "")))
    except Exception:
        key = "domain"
    col = _hex_rgb(THEME.get(key) or THEME["domain"])
    if flash > 0:
        f = max(0.0, min(1.0, flash))
        col = tuple(c + (1.0 - c) * f for c in col)
    return col


from wr_domtype import held as _held
from wr_domdraw import rim as _dom_rim, DomainDrawMixin
from wr_vertmode import VertModeGL as _VertModeGL
from wr_ranges import RangesGL as _RangesGL


class Viewport(_VertModeGL, _RangesGL, _ViewportBase):

    def __init__(self, master, app):
        self.app = app
        self.cam = Camera()
        self.use_gl = _HAS_GL and _HAS_GLFRAME
        self.show_grid = True
        self.show_domains = True
        self.show_fog = True
        self.show_cameras = True
        self.grid_step = 10.0
        self._last = None
        self._drag_mode = None
        self._mouse = (0, 0)
        self._gl_ready = False
        self._pick_request = None
        self._ctrl_held = False
        self._shift_held = False
        self._frustum = None
        self._bbox_cache = {}
        self._vol_arrays = {}
        self._world = None
        self._world_stale = set()
        self._dom_cache = {}
        self._cen_cache = {}
        self._culled = 0
        self.frustum_cull = True
        self._fly_held = set()
        self._fly_pending = {}
        self._fly_vel = [0.0, 0.0, 0.0]
        self._fly_job = None
        self._fly_last = 0.0
        self._fly_boost = False
        self._fly_slow = False
        self.fly_map = dict((k, a) for a, _l, k in FLY_ACTIONS)
        self._box_add = False
        self._alt_held = False
        self.fly_speed = 1.0
        self._vol_cache = None
        self._vol_gen_seen = object()
        self._fly_unit_key = None
        self._fly_unit_val = 1.0
        self._redraw_pending = False
        self._box = None
        self._gl_tex = {}
        self._tex_dead = []
        self._tex_alpha = {}
        self._amode = {}
        self._amode_gen = None
        self._pct_cache = None
        self._png_cache = {}
        self._dlist = {}
        self._adlist = {}
        self._lmlist = {}
        self._geo_last = None
        self._ftsum_cache = {}
        self._item_anchor = {}
        self._spark_stamp = None
        self._spark_cache = []
        self._tex_gen = 0
        self._fs = None
        self._nf_cache = {}
        if self.use_gl:
            super().__init__(master, width=900, height=700)
            self.animate = 0
        else:
            super().__init__(master, width=900, height=700,
                             bg=THEME["bg_canvas"], highlightthickness=0)
        try:
            self.configure(takefocus=1)
        except Exception:
            pass
        self._bind_events()

    def request_redraw(self):
        if not self.use_gl:
            self._draw_2d()
            return
        if not self._gl_ready:
            return
        if self._redraw_pending:
            return
        self._redraw_pending = True
        try:
            self.after_idle(self._do_repaint)
        except Exception:
            self._redraw_pending = False

    def _do_repaint(self):
        self._redraw_pending = False
        if not self._gl_ready or getattr(self, "_hold", False):
            return
        try:
            self.tkExpose(None)
        except Exception:
            pass

    def _bind_events(self):
        self.bind("<ButtonPress-1>", self._on_down)
        self.bind("<Alt-ButtonPress-1>", self._on_down_alt)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_up)
        self.bind("<ButtonPress-2>", self._on_mid_down)
        self.bind("<B2-Motion>", self._on_mid_drag)
        self.bind("<ButtonPress-3>", self._on_right_down)
        self.bind("<B3-Motion>", self._on_right_drag)
        self.bind("<ButtonRelease-3>", self._on_right_up)
        self.bind("<MouseWheel>", self._on_wheel)
        self.bind("<Button-4>", lambda e: self._on_wheel_btn(e, True))
        self.bind("<Button-5>", lambda e: self._on_wheel_btn(e, False))
        self.bind("<Motion>", self._track)
        self.bind("<KeyPress>", self._on_fly_press)
        self.bind("<KeyRelease>", self._on_fly_release)

    def _fly_unit(self):
        doc = self.app.doc
        key = id(doc), len(doc.objects)
        if getattr(self, "_fly_unit_key", None) == key:
            return self._fly_unit_val
        span = 0.0
        try:
            xs = [v[0] for o in doc.objects for v in o.verts]
            ys = [v[1] for o in doc.objects for v in o.verts]
            zs = [v[2] for o in doc.objects for v in o.verts]
            if xs:
                span = max(max(xs) - min(xs), max(ys) - min(ys),
                           max(zs) - min(zs))
        except Exception:
            span = 0.0
        if span <= 1e-6:
            span = max(1.0, self.cam.dist)
        self._fly_unit_key = key
        self._fly_unit_val = max(0.25, span / 120.0)
        return self._fly_unit_val

    def _on_right_down(self, e):
        try:
            self.focus_set()
        except Exception:
            pass
        if getattr(self, "_modal", None):
            EM.vp_modal_end(self, False)
            self._rlast = None
            return "break"
        self._rlast = (e.x, e.y)

    def _front_face(self, o, fi, eye):
        f = o.faces[fi]
        c = [sum(o.verts[v][k] for v in f[:3]) / 3.0 for k in range(3)]
        n = ME_face_normal(o, fi)
        return sum(n[k] * (eye[k] - c[k]) for k in range(3)) > 0

    def _face_box_select(self, box, add=False):
        on = self.app.em_object()
        objs = [e for e in self.app.selected if isinstance(e, (core.EdObject, core.EdActorMesh)) and e.verts and e.faces]
        if on is None and not objs:
            return
        if on is not None:
            objs = [e for e in objs if e is not on and e.is_domain == on.is_domain] + [on] \
                if isinstance(on, core.EdObject) and all(isinstance(e, core.EdObject) for e in objs) \
                else [e for e in objs if e is not on] + [on]
        old = dict((id(e), ids) for e, ids in self.app.face_parts()) if add else {}
        parts = []
        for o in objs:
            got = self._faces_in_box(o, box) | old.pop(id(o), set())
            if got:
                parts.append((o, got))
        parts = [p for p in self.app.face_parts() if id(p[0]) in old] + parts
        self.app.face_sel = None
        for o, got in parts:
            self.app.face_put(o, got)
        if parts:
            keep = on if any(o is on for o, _g in parts) else parts[-1][0]
            ids = next(g for o, g in parts if o is keep)
            self.app.face_sel = None
            self.app._face_rest = [p for p in parts if p[0] is not keep]
            self.app._face_on = (keep, ids)
            self.app.edit_keep(keep)
        self.app.build_inspector()
        self.request_redraw()
        self.app.log("box: %s selected" % self.app.face_count())

    def _faces_in_box(self, o, box):
        x0, x1 = sorted((box[0], box[2]))
        y0, y1 = sorted((box[1], box[3]))
        eye = self.cam.eye()
        through = getattr(self.app, "select_through", False)
        got = set()
        for fi, f in enumerate(o.faces):
            if max(f[:3]) >= len(o.verts):
                continue
            c = [sum(o.verts[v][k] for v in f[:3]) / 3.0 for k in range(3)]
            if not through and not self._front_face(o, fi, eye):
                continue
            p = self._project(*c)
            if p and x0 <= p[0] <= x1 and y0 <= p[1] <= y1:
                got.add(fi)
        return got

    def _on_right_drag(self, e):
        if not getattr(self, "_rlast", None):
            return
        dx = e.x - self._rlast[0]
        dy = e.y - self._rlast[1]
        self._rlast = (e.x, e.y)
        k = math.radians(self.cam.ORBIT_SWEEP_DEG) * getattr(
            self, "look_sens", 1.0)
        w = max(1, self.winfo_width()); h = max(1, self.winfo_height())
        iy = -1.0 if getattr(self, "invert_y", False) else 1.0
        self.cam.look(dx * k / w, -dy * iy * k / h)
        self.request_redraw()

    def _fly_mods(self, e):
        self._fly_boost = bool(e.state & 0x0001)
        self._fly_slow = bool(e.state & 0x0004)

    def _on_right_up(self, e):
        self._rlast = None

    FLY_ACCEL = 14.0
    FLY_DAMP = 11.0
    FLY_TICK_MS = 16
    _REPEAT_GRACE_MS = 40

    def _fly_dirs(self):
        fwd, right, up = self.cam.basis()
        return {
            "fly_fwd": fwd,
            "fly_back": tuple(-c for c in fwd),
            "fly_left": tuple(-c for c in right),
            "fly_right": right,
            "fly_up": (0.0, 1.0, 0.0),
            "fly_down": (0.0, -1.0, 0.0),
        }

    def _fly_action(self, e):
        tok = key_token(e)
        if tok is None:
            return None
        m = getattr(self, "fly_map", None) or {}
        act = m.get(tok)
        if act is None and tok and "+" in tok:
            act = m.get(tok.rsplit("+", 1)[-1])
        return act

    def _on_fly_press(self, e):
        if self.app._typing() or getattr(self, "_modal", None):
            return None
        if ((getattr(self.app, "face_mode", False) or getattr(self.app, "vert_mode", False))
                and not getattr(self, "_rlast", None)):
            return None
        if not getattr(self, "_rlast", None) and (e.state & 0x0004 or e.state & 0x20000):
            return None
        act = self._fly_action(e)
        self._fly_mods(e)
        if act is None:
            return None
        pending = self._fly_pending.pop(act, None)
        if pending is not None:
            try:
                self.after_cancel(pending)
            except Exception:
                pass
        self._fly_held.add(act)
        self._fly_start()
        return "break"

    def _on_fly_release(self, e):
        act = self._fly_action(e)
        if act is None or act not in self._fly_held:
            return None
        old = self._fly_pending.pop(act, None)
        if old is not None:
            try:
                self.after_cancel(old)
            except Exception:
                pass
        self._fly_pending[act] = self.after(
            self._REPEAT_GRACE_MS, lambda a=act: self._fly_lift(a))
        return "break"

    def _fly_lift(self, act):
        self._fly_pending.pop(act, None)
        self._fly_held.discard(act)

    def _fly_start(self):
        if self._fly_job is None:
            self._fly_last = time.time()
            self._fly_job = self.after(self.FLY_TICK_MS, self._fly_tick)

    def _fly_stop(self):
        if self._fly_job is not None:
            try:
                self.after_cancel(self._fly_job)
            except Exception:
                pass
            self._fly_job = None
        self._fly_held.clear()
        self._fly_vel = [0.0, 0.0, 0.0]

    def _fly_tick(self):
        self._fly_job = None
        now = time.time()
        dt = min(0.1, max(0.0, now - getattr(self, "_fly_last", now)))
        self._fly_last = now
        held = set(self._fly_held)
        dirs = self._fly_dirs()
        want = [0.0, 0.0, 0.0]
        for act in held:
            d = dirs.get(act)
            if d:
                for i in range(3):
                    want[i] += d[i]
        n = math.sqrt(sum(c * c for c in want))
        if n > 1e-6:
            want = [c / n for c in want]
        speed = self._fly_unit() * self.fly_speed * 26.0
        if self._fly_boost:
            speed *= getattr(self, "fly_boost_mul", 3.5)
        if self._fly_slow:
            speed *= getattr(self, "fly_slow_mul", 0.28)
        vel = self._fly_vel
        for i in range(3):
            target = want[i] * speed
            k = self.FLY_ACCEL if n > 1e-6 else self.FLY_DAMP
            vel[i] += (target - vel[i]) * min(1.0, k * dt)
        moving = sum(abs(v) for v in vel) > speed * 1e-3
        if moving:
            for i in range(3):
                self.cam.focus[i] += vel[i] * dt
            self.request_redraw()
        else:
            self._fly_vel = [0.0, 0.0, 0.0]
        if held or moving:
            self._fly_job = self.after(self.FLY_TICK_MS, self._fly_tick)

    def _track(self, e):
        self._mouse = (e.x, e.y)
        md = getattr(self, "_modal", None)
        if md:
            md["fine"] = bool(e.state & 0x0001)
            md["snap"] = bool(e.state & 0x0004)
            EM.vp_modal_motion(self, e.x, e.y)
        elif self.app.stamp is not None:
            self.request_redraw()
        elif WH.mode(self.app):
            try:
                WH.hover(self, e.x, e.y)
            except Exception:
                pass

    def _on_down_alt(self, e):
        return self._on_down(e, alt=True)

    _double_ms = None
    _second = False
    _press = None

    def _is_second(self, e):
        if self._double_ms is None:
            self._double_ms = 400
            try:
                import ctypes
                self._double_ms = max(200, min(600, ctypes.windll.user32.GetDoubleClickTime()))
            except Exception:
                pass
        t, was = getattr(e, "time", None), self._press
        if t is not None and was is not None and 0 <= t - was[0] <= self._double_ms \
                and abs(e.x - was[1]) + abs(e.y - was[2]) <= 8:
            return True
        self._press = None if t is None else (t, e.x, e.y)
        return False

    def _on_down(self, e, alt=False):
        try:
            self.focus_set()
        except Exception:
            pass
        self._second = self._is_second(e)
        if self._second and self.app.stamp is not None and not getattr(self, "_modal", None):
            self._last = self._drag_mode = None
            return "break"
        if getattr(self, "_modal", None):
            self._last = None
            self._drag_mode = None
            EM.vp_modal_end(self, True)
            return "break"
        if self.app.stamp is not None:
            self._last = None
            self._drag_mode = None
            self.app.stamp_click(e.x, e.y)
            return "break"
        self._last = (e.x, e.y)
        self._down = (e.x, e.y)
        self._moved = False
        self._ctrl_held = bool(e.state & 0x0004)
        self._shift_held = bool(e.state & 0x0001)
        self._alt_held = bool(alt)
        if not alt and not self._ctrl_held and WH.mode(self.app):
            try:
                if WH.start_drag(self, e.x, e.y, self._shift_held, False):
                    self._drag_mode = "handle"
                    self._moved = False
                    return
            except Exception:
                pass
        tool = self.app.tool
        sel = self.app.selection
        transformable = isinstance(sel, (core.EdObject, core.EdSnia,
                                         core.EdLight))
        if getattr(self.app, "face_mode", False):
            if self._ctrl_held:
                self._drag_mode = "fbox"
                self._box = (e.x, e.y, e.x, e.y)
                self._box_add = self._shift_held
            else:
                self._drag_mode = "click"
            return
        if getattr(self.app, "vert_mode", False):
            if self._ctrl_held:
                self._drag_mode = "vbox"
                self._box = (e.x, e.y, e.x, e.y)
                self._box_add = self._shift_held
            elif (tool == "move" and not self._shift_held and self.app.vm_ids()
                  and self._vert_hit(e.x, e.y, only_selected=True) is not None
                  and self.app.vm_start_drag(self, e.x, e.y)):
                self._drag_mode = "handle"
            else:
                self._drag_mode = "vclick"
            return
        if self._ctrl_held:
            self._drag_mode = "box"
            self._box = (e.x, e.y, e.x, e.y)
            self._box_add = self._shift_held
        elif self._shift_held:
            self._drag_mode = "pickadd"
        elif tool in ("move", "rotate", "scale") and transformable:
            self._drag_mode = "xform"
            self._xform_begin(sel, e.x, e.y)
        else:
            self._drag_mode = "click"

    def _on_drag(self, e):
        if self._drag_mode == "handle":
            WH.drag(self, e.x, e.y, e.state & 0x0001, e.state & 0x0004)
            return
        if not self._last:
            return
        dx, dy = e.x - self._last[0], e.y - self._last[1]
        if abs(e.x - self._down[0]) + abs(e.y - self._down[1]) > (8 if self._second else 2):
            self._moved = True
        self._last = (e.x, e.y)
        if self._drag_mode in ("box", "vbox", "fbox"):
            x0, y0, _x, _y = self._box
            self._box = (x0, y0, e.x, e.y)
        elif self._drag_mode == "pan":
            _ps = getattr(self, "pan_speed", 1.0)
            self.cam.pan(dx * _ps, dy * _ps, self.winfo_height())
        elif self._drag_mode == "xform" and self._moved:
            self._xform_update(e.x, e.y, dx, dy)
        self.request_redraw()

    def _on_up(self, e):
        if self._drag_mode == "handle":
            self._drag_mode = None
            self._last = None
            WH.end_drag(self)
            self.after_idle(self.app.build_inspector)
            return
        if self._second and self._drag_mode is not None and not self._moved:
            if self._drag_mode == "xform":
                self._xform_cancel()
            self._drag_mode = self._last = self._box = None
            self.request_redraw()
            return
        if self._drag_mode == "fbox":
            box = getattr(self, "_box", None)
            self._box = None
            if box and self._moved:
                self._face_box_select(box, add=getattr(self, "_box_add", False))
            elif box:
                self.pick(e.x, e.y)
            self._drag_mode = None
            self._last = None
            self.request_redraw()
            return
        if self._drag_mode == "vbox":
            box = getattr(self, "_box", None)
            self._box = None
            if box and self._moved:
                self._vert_box_select(box, add=getattr(self, "_box_add", False))
            elif box:
                self._vert_click(e.x, e.y)
            self._drag_mode = None
            self._last = None
            self.request_redraw()
            return
        if self._drag_mode == "vclick":
            if not self._moved:
                self._vert_click(e.x, e.y)
            self._drag_mode = None
            self._last = None
            self.request_redraw()
            return
        if self._drag_mode == "box":
            box = getattr(self, "_box", None)
            self._box = None
            if box and self._moved:
                self._box_select(box, add=getattr(self, "_box_add", False))
            elif box:
                self.pick(e.x, e.y)
            self._drag_mode = None
            self._last = None
            self.request_redraw()
            return
        if self._drag_mode == "pickadd":
            if not self._moved:
                self.pick(e.x, e.y)
            self._drag_mode = None
            self._last = None
            self.request_redraw()
            return
        if self._drag_mode == "click" and not self._moved:
            self.pick(e.x, e.y)
        elif self._drag_mode == "xform" and not self._moved:
            self._xform_cancel()
            self.pick(e.x, e.y)
        elif self._drag_mode == "xform" and self._moved:
            self.app.doc.dirty = True
            self.app.fire_autokey()
            self.after_idle(self.app.build_inspector)
        self._drag_mode = None
        self._last = None

    def _on_mid_down(self, e):
        self._last = (e.x, e.y)
        self._drag_mode = "pan"

    def _on_mid_drag(self, e):
        if not self._last:
            return
        dx, dy = e.x - self._last[0], e.y - self._last[1]
        self._last = (e.x, e.y)
        _ps = getattr(self, "pan_speed", 1.0)
        self.cam.pan(dx * _ps, dy * _ps, self.winfo_height())
        self.request_redraw()

    def _on_wheel(self, e):
        up = getattr(e, "delta", 0) > 0
        step = 1.12
        if e.state & 0x0001:
            step = 1.45
        elif e.state & 0x0004:
            step = 1.03
        if getattr(self, "_rlast", None):
            self.fly_speed = max(0.02, min(50.0,
                                           self.fly_speed * (1.25 if up else 0.8)))
            self.app.log("Fly speed: %.2f x" % self.fly_speed)
            return
        self.fly_speed = max(0.02, min(50.0,
                                       self.fly_speed * (1.25 if up else 0.8)))
        self.app.log("Fly speed: %.2f x" % self.fly_speed)

    def _on_wheel_btn(self, e, up):
        class _E(object):
            pass
        ev = _E()
        ev.delta = 120 if up else -120
        ev.state = getattr(e, "state", 0)
        return self._on_wheel(ev)


    def initgl(self):
        GL.glClearColor(*(_hex_rgb(THEME["bg_canvas"]) + (1.0,)))
        GL.glClearDepth(1.0)
        GL.glEnable(GL.GL_DEPTH_TEST)
        GL.glDepthFunc(GL.GL_LESS)
        GL.glShadeModel(GL.GL_SMOOTH)
        GL.glEnable(GL.GL_LIGHTING)
        GL.glEnable(GL.GL_LIGHT0)
        GL.glLightfv(GL.GL_LIGHT0, GL.GL_POSITION, [0.6, 1.0, 0.8, 0.0])
        GL.glLightfv(GL.GL_LIGHT0, GL.GL_DIFFUSE, [0.75, 0.75, 0.85, 1.0])
        GL.glLightfv(GL.GL_LIGHT0, GL.GL_AMBIENT, [0.22, 0.22, 0.26, 1.0])
        GL.glLightfv(GL.GL_LIGHT0, GL.GL_SPECULAR, [0.0, 0.0, 0.0, 1.0])
        GL.glEnable(GL.GL_COLOR_MATERIAL)
        GL.glColorMaterial(GL.GL_FRONT_AND_BACK, GL.GL_AMBIENT_AND_DIFFUSE)
        GL.glEnable(GL.GL_NORMALIZE)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        self._gl_ready = True

    def redraw(self):
        if not self.use_gl:
            return
        if self._pick_request is not None:
            xy = self._pick_request
            self._pick_request = None
            try:
                if getattr(self.app, "face_mode", False) or getattr(self.app, "vert_mode", False):
                    self._do_face_pick(*xy)
                else:
                    self._do_gl_pick(*xy)
            except Exception:
                pass
        self._draw_gl()

    _GL_LIGHT_SLOTS = None

    def _light_slots(self):
        if self.__class__._GL_LIGHT_SLOTS is None:
            slots = []
            for i in range(8):
                nm = "GL_LIGHT%d" % i
                if hasattr(GL, nm):
                    slots.append(getattr(GL, nm))
            self.__class__._GL_LIGHT_SLOTS = slots
        return self.__class__._GL_LIGHT_SLOTS

    def _preview_lights(self):
        doc = self.app.doc
        lights = [l for l in (doc.lights or [])
                  if str(getattr(l, "ltype", "")).lower() not in ("ambient", "amb")]
        n = len(self._light_slots())
        if len(lights) <= n:
            return lights
        fx, fy, fz = self.cam.focus
        sel = self.app.selection
        rest = [l for l in lights if l is not sel]
        rest.sort(key=lambda l: ((l.pos[0] - fx) ** 2 + (l.pos[1] - fy) ** 2
                                 + (l.pos[2] - fz) ** 2))
        keep = ([sel] if sel in lights else []) + rest
        return keep[:n]

    def _apply_preview_lights(self):
        slots = self._light_slots()
        if not getattr(self.app, "light_preview", False) or not slots:
            return False
        lights = self._preview_lights()
        if not lights:
            return False

        amb = [0.0, 0.0, 0.0]
        for l in (self.app.doc.lights or []):
            if str(getattr(l, "ltype", "")).lower() in ("ambient", "amb"):
                amb = [amb[i] + (l.rgb[i] / 255.0) for i in range(3)]
        GL.glLightModelfv(GL.GL_LIGHT_MODEL_AMBIENT,
                          [min(1.0, amb[0]) + 0.05, min(1.0, amb[1]) + 0.05,
                           min(1.0, amb[2]) + 0.06, 1.0])

        for i, slot in enumerate(slots):
            if i >= len(lights):
                GL.glDisable(slot)
                continue
            l = lights[i]
            r, g, b = [c / 255.0 for c in l.rgb[:3]]
            GL.glEnable(slot)
            GL.glLightfv(slot, GL.GL_POSITION,
                         [l.pos[0], l.pos[1], l.pos[2], 1.0])
            GL.glLightfv(slot, GL.GL_DIFFUSE, [r, g, b, 1.0])
            GL.glLightfv(slot, GL.GL_AMBIENT, [0.0, 0.0, 0.0, 1.0])
            GL.glLightfv(slot, GL.GL_SPECULAR, [0.0, 0.0, 0.0, 1.0])
            far = float(getattr(l, "far", 0.0) or 0.0) or 1000.0
            GL.glLightf(slot, GL.GL_CONSTANT_ATTENUATION, 1.0)
            GL.glLightf(slot, GL.GL_LINEAR_ATTENUATION, 1.5 / far)
            GL.glLightf(slot, GL.GL_QUADRATIC_ATTENUATION, 2.0 / (far * far))
        return True

    def _restore_default_light(self):
        for i, slot in enumerate(self._light_slots()):
            if i:
                GL.glDisable(slot)
        GL.glLightModelfv(GL.GL_LIGHT_MODEL_AMBIENT, [0.2, 0.2, 0.2, 1.0])
        GL.glEnable(GL.GL_LIGHT0)
        GL.glLightfv(GL.GL_LIGHT0, GL.GL_POSITION, [0.6, 1.0, 0.8, 0.0])
        GL.glLightfv(GL.GL_LIGHT0, GL.GL_DIFFUSE, [0.75, 0.75, 0.85, 1.0])
        GL.glLightfv(GL.GL_LIGHT0, GL.GL_AMBIENT, [0.22, 0.22, 0.26, 1.0])
        GL.glLightfv(GL.GL_LIGHT0, GL.GL_SPECULAR, [0.0, 0.0, 0.0, 1.0])
        GL.glLightf(GL.GL_LIGHT0, GL.GL_CONSTANT_ATTENUATION, 1.0)
        GL.glLightf(GL.GL_LIGHT0, GL.GL_LINEAR_ATTENUATION, 0.0)
        GL.glLightf(GL.GL_LIGHT0, GL.GL_QUADRATIC_ATTENUATION, 0.0)

    def _setup_projection(self):
        w = max(1, self.winfo_width())
        h = max(1, self.winfo_height())
        GL.glViewport(0, 0, w, h)
        aspect = w / float(h)

        GL.glMatrixMode(GL.GL_PROJECTION)
        GL.glLoadMatrixf(_perspective(self.cam.fov, aspect,
                                      getattr(self.cam, "near", 0.5),
                                      getattr(self.cam, "far", 1e6)))

        GL.glMatrixMode(GL.GL_MODELVIEW)
        ex, ey, ez = self.cam.eye()
        fx, fy, fz = self.cam.focus
        GL.glLoadMatrixf(_look_at((ex, ey, ez), (fx, fy, fz), (0, 1, 0)))

    CULL_MARGIN = 1.0

    def _build_frustum(self):
        w = max(1, self.winfo_width())
        h = max(1, self.winfo_height())
        aspect = w / float(h)
        ex, ey, ez = self.cam.eye()
        fx, fy, fz = self.cam.focus
        fwd = _norm((fx - ex, fy - ey, fz - ez))
        right = _norm(_cross(fwd, (0.0, 1.0, 0.0)))
        up = _cross(right, fwd)
        t = math.tan(math.radians(self.cam.fov) * 0.5)
        T = t * aspect
        planes = [
            ((-fwd[0], -fwd[1], -fwd[2]), -getattr(self.cam, "near", 0.5)),
            ((right[0] - fwd[0] * T, right[1] - fwd[1] * T,
              right[2] - fwd[2] * T), 0.0),
            ((-right[0] - fwd[0] * T, -right[1] - fwd[1] * T,
              -right[2] - fwd[2] * T), 0.0),
            ((up[0] - fwd[0] * t, up[1] - fwd[1] * t,
              up[2] - fwd[2] * t), 0.0),
            ((-up[0] - fwd[0] * t, -up[1] - fwd[1] * t,
              -up[2] - fwd[2] * t), 0.0),
        ]
        self._frustum = (planes, (ex, ey, ez))
        return self._frustum

    def _bbox_cached(self, o):
        c = self._bbox_cache
        key = id(o)
        vs = o.verts
        stamp = (len(vs), vs[0] if vs else None, vs[-1] if vs else None)
        got = c.get(key)
        if got is not None and got[0] == stamp and got[3] is o:
            return got[1], got[2]
        if not vs:
            return None, None
        xs = [v[0] for v in vs]
        ys = [v[1] for v in vs]
        zs = [v[2] for v in vs]
        lo = (min(xs), min(ys), min(zs))
        hi = (max(xs), max(ys), max(zs))
        c[key] = (stamp, lo, hi, o)
        return lo, hi

    def _visible(self, o, extra_hi=0.0):
        if not self.frustum_cull:
            return True
        fr = self._frustum
        if fr is None:
            return True
        lo, hi = self._bbox_cached(o)
        if lo is None:
            return True
        if getattr(o, "billboard", None):
            cx = (lo[0] + hi[0]) * 0.5
            cy = (lo[1] + hi[1]) * 0.5
            cz = (lo[2] + hi[2]) * 0.5
            dx, dz = (hi[0] - lo[0]) * 0.5, (hi[2] - lo[2]) * 0.5
            dy = (hi[1] - lo[1]) * 0.5
            rad = math.sqrt(dx * dx + dz * dz)
            if getattr(o, "billboard", None) != RT_BB_Y_ONLY:
                rad = math.sqrt(dx * dx + dy * dy + dz * dz)
                lo = (cx - rad, cy - rad, cz - rad)
                hi = (cx + rad, cy + rad, cz + rad)
            else:
                lo = (cx - rad, lo[1], cz - rad)
                hi = (cx + rad, hi[1], cz + rad)
        m = self.CULL_MARGIN
        lo = (lo[0] - m, lo[1] - m, lo[2] - m)
        hi = (hi[0] + m, hi[1] + m + extra_hi, hi[2] + m)
        planes, eye = fr
        ex, ey, ez = eye
        for (nx, ny, nz), lim in planes:
            mn = ((lo[0] if nx > 0 else hi[0]) * nx
                  + (lo[1] if ny > 0 else hi[1]) * ny
                  + (lo[2] if nz > 0 else hi[2]) * nz
                  - (ex * nx + ey * ny + ez * nz))
            if mn > lim:
                return False
        return True

    def _free_dead_textures(self):
        if self._tex_dead:
            dead = [int(t) for t in self._tex_dead if t]
            self._tex_dead = []
            if dead:
                GL.glDeleteTextures(dead)

    def _level_texture_names(self):
        doc = self.app.doc
        used, names = set(), []
        for o in list(doc.objects) + list(doc.actor_meshes):
            if getattr(o, "is_domain", False) or getattr(o, "tex_names", None):
                continue
            used.update(o.face_tex_ids or ())
            used.add(getattr(o, "tex_id", None))
            used.add(o.global_tex_id)
        for t in sorted(t for t in used if isinstance(t, int) and 0 <= t < len(doc.textures)):
            names.append(doc.tex_name(t))
        if getattr(self.app, "show_lightmap", False):
            for n in sorted(set(o.lm_tex_name for o in doc.objects if o.lm_tex_name)):
                names.append(n)
        return list(dict.fromkeys(n for n in names if n))

    def load_level_textures(self, tell):
        if not (self.use_gl and self._gl_ready and getattr(self.app, "show_textures", False)):
            return
        self.tkMakeCurrent()
        self._free_dead_textures()
        names = self._level_texture_names()
        for i, n in enumerate(names):
            if not i % 4:
                tell(float(i) / len(names), "Loading textures  %d / %d" % (i, len(names)))
                self.tkMakeCurrent()
            self._gl_texture_for(n)

    def _draw_gl(self):
        self._free_dead_textures()
        self._in_frame = True
        app = self.app
        was = (getattr(app, "light_preview", False), getattr(app, "show_lightmap", False))
        self._lit_now = self._lit_on()
        if self._lit_now:
            self._lit_begin(app.doc)
            app.light_preview = app.show_lightmap = False
        try:
            self._draw_frame()
        finally:
            self._in_frame = False
            if self._lit_now:
                app.light_preview, app.show_lightmap = was

    def _draw_frame(self):
        GL.glDepthMask(GL.GL_TRUE)
        GL.glDisable(GL.GL_BLEND)
        GL.glDisable(GL.GL_LINE_STIPPLE)
        GL.glPolygonMode(GL.GL_FRONT_AND_BACK, GL.GL_FILL)
        GL.glDepthFunc(GL.GL_LESS)
        GL.glClearColor(*(_hex_rgb(THEME["bg_canvas"]) + (1.0,)))
        GL.glClear(GL.GL_COLOR_BUFFER_BIT | GL.GL_DEPTH_BUFFER_BIT)
        self._setup_projection()
        if not self._apply_preview_lights():
            self._restore_default_light()
        if getattr(self.app, "face_cull", True):
            GL.glEnable(GL.GL_CULL_FACE)
            GL.glCullFace(GL.GL_BACK)
            GL.glFrontFace(GL.GL_CCW)
        else:
            GL.glDisable(GL.GL_CULL_FACE)
        self._gstate_reset()
        selset = set(id(e) for e in self.app.selected_entities())
        doc = self.app.doc
        self._frame_state()
        self._build_frustum()
        self._culled = 0
        self._ext_now = self._ems_now = None
        try:
            moved = []
            if core.sync_actor_placements(doc, moved):
                self.drop_object_lists(moved)
        except Exception:
            pass

        solo = (getattr(self.app, "isolate_actors", False)
                and getattr(self.app, "show_actors", True)
                and doc.actor_meshes)

        blended = []
        eye = self.cam.eye()
        helpers_as_solid = not getattr(self.app, "show_helpers", True)
        fog_vols = self._fog_volumes() if self.show_fog else []
        fog_on = False
        if fog_vols:
            here = self._fog_for_eye(fog_vols, eye)
            if here is not None:
                fog_on = self._fog_apply(here)
        solid = selset if getattr(self.app, "face_mode", False) else frozenset()
        self._objects_pass(doc, solid, eye, helpers_as_solid, blended, solo)
        pv = getattr(self.app, "anim_preview", None)
        pv_skip = self._preview_skip(pv)
        dnv = getattr(self.app, "dn_view", None)
        if getattr(self.app, "show_actors", True):
            self._level_emitters()
            for am in doc.actor_meshes:
                if id(am) in pv_skip:
                    continue
                if getattr(am, "role", None) in ("fog", "caust"):
                    continue
                if getattr(am, "hidden", False) or getattr(am, "fx_hidden", False) or (dnv and dn_hides(dnv, am)):
                    continue
                if id(am) in self._vis_off:
                    continue
                if not self._visible(am):
                    self._culled += 1
                    continue
                mode, alpha = self._actor_alpha_mode(am)
                if mode == "blend":
                    blended.append((self._depth_key(am, eye), am, alpha))
                    continue
                self._actor_gl(am, selected=(id(am) in solid),
                               amode=mode, alpha=alpha)
        if self._lit_now:
            self._lit_pass(doc)
        wr_runway.light_pass(self)
        for am in self._ext_visible(self._external_meshes()):
            if self.app.hide_ext(am):
                continue
            mode, alpha = self._actor_alpha_mode(am)
            if mode == "blend":
                blended.append((self._depth_key(am, eye), am, alpha))
                continue
            self._actor_gl(am, selected=False, amode=mode, alpha=alpha)
        if pv is not None:
            for _p in (getattr(pv, "previews", None) or [pv]):
                self._preview_gl(_p)
        if blended:
            GL.glEnable(GL.GL_BLEND)
            GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
            GL.glDepthMask(GL.GL_FALSE)
            self._gstate_reset()
            _add = False
            for _d, o, alpha in sorted(blended, key=lambda t: -t[0]):
                want = getattr(o, "blend_mode", None) == "add"
                if want != _add:
                    GL.glBlendFunc(GL.GL_SRC_ALPHA,
                                   GL.GL_ONE if want
                                   else GL.GL_ONE_MINUS_SRC_ALPHA)
                    _add = want
                if isinstance(o, core.EdActorMesh):
                    self._actor_gl(o, selected=(id(o) in solid),
                                   amode="blend", alpha=alpha)
                else:
                    self._mesh_gl(o, selected=(id(o) in solid),
                                  amode="blend", alpha=alpha)
            GL.glDepthMask(GL.GL_TRUE)
            GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
            GL.glDisable(GL.GL_BLEND)
        self._sfx_particles_gl()
        wr_runway.glow_pass(self)

        GL.glDisable(GL.GL_LIGHTING)
        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glDisable(GL.GL_CULL_FACE)
        self._gstate_reset()
        if self.show_grid:
            self._grid_gl()
        if getattr(self.app, "show_snias", True):
            self._snia_batch([s for s in doc.snias if shown(s)] if self.app.hidden_count else doc.snias, selset)
        for s in doc.snias:
            if id(s) in selset:
                self._snia_gl(s, selected=True)
        self._motion_path_gl()
        if getattr(self.app, "show_trampolines", True):
            self._trampoline_gl()
        if getattr(self.app, "show_lights", True):
            self._light_batch([x for x in doc.lights if shown(x)] if self.app.hidden_count else doc.lights, selset)
        for lg in doc.lights:
            if id(lg) in selset:
                self._light_gl(lg, selected=True)
        try:
            wr_standin.draw(self, doc, GL)
        except Exception:
            pass
        if self.show_domains:
            self._domains_pass(doc, selset, eye,
                               not helpers_as_solid and not solo)
        if fog_vols:
            GL.glEnable(GL.GL_BLEND)
            GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
            GL.glDisable(GL.GL_CULL_FACE)
            GL.glDepthMask(GL.GL_FALSE)
            self._fog_batch(fog_vols)
            GL.glDepthMask(GL.GL_TRUE)
            GL.glDisable(GL.GL_BLEND)
            self._gstate_reset()
        if fog_on:
            GL.glDisable(GL.GL_FOG)
        if selset and not solid:
            wr_seloutline.outline(self, _hex_rgb(THEME["accent"]), helpers_as_solid)
        GL.glEnable(GL.GL_LIGHTING)
        if getattr(self, "show_cameras", True):
            self._camera_path_gl()
            sun_path_gl(self, GL)
            for nm, ceye, ctgt, _cin in self._camera_gizmos():
                self._camera_gizmo_gl(nm, ceye, ctgt,
                                      selected=(nm == getattr(
                                          getattr(self.app, "_cine", None),
                                          "name", None)))
        self._item_spark_gl()
        self._face_overlay_gl()
        self._vert_overlay_gl()
        self._ranges_gl()
        self.app.stamp_draw()
        try:
            WH.draw_gl(self)
        except Exception:
            pass
        self._box_overlay_gl()

    def _objects_pass(self, doc, selset, eye, helpers_as_solid, blended, solo):
        import wr_domtype as _DT
        for o in doc.objects:
            if o.is_domain or solo or _DT.is_area(doc, o):
                continue
            if getattr(o, "helper", False) and not helpers_as_solid:
                continue
            if not self._visible(o):
                self._culled += 1
                continue
            mode, alpha = self._obj_alpha_mode(o)
            if mode == "blend":
                blended.append((self._depth_key(o, eye), o, alpha))
                continue
            self._mesh_gl(o, selected=(id(o) in selset), amode=mode, alpha=alpha)

    def _domains_pass(self, doc, selset, eye, with_helpers):
        import wr_domtype as _DT
        doms = [o for o in doc.objects if o.is_domain or _DT.is_area(doc, o)]
        if with_helpers:
            doms += [o for o in doc.objects
                     if getattr(o, "helper", False) and not o.is_domain]
        if doms:
            GL.glEnable(GL.GL_BLEND)
            GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
            GL.glDisable(GL.GL_CULL_FACE)
            GL.glDepthMask(GL.GL_FALSE)
            doms = [o for o in doms
                    if self._visible(o, extra_hi=_script_height(o.script))]
            doms = self._domain_filter(doms)
            doms.sort(key=lambda d: -self._depth_key(d, eye))
            self._domain_batch(doms, selset)
            GL.glDepthMask(GL.GL_TRUE)
            GL.glDisable(GL.GL_BLEND)
            self._gstate_reset()

    def _pick_near(self, items, sx, sy):
        return items

    def _near_emitters(self, ems, eye, reach):
        near = []
        for e in ems:
            a = e.anchor()
            d = math.sqrt(sum((a[i] - eye[i]) ** 2 for i in range(3))) if eye is not None else 0.0
            if d <= reach:
                near.append((d, e))
        return sorted(near, key=lambda x: x[0])

    def _lit_on(self):
        return False

    def _lit_begin(self, doc):
        pass

    def _lit_pass(self, doc):
        pass

    def _gizmo_hits(self, items, sx, sy):
        return []

    def _ext_visible(self, got):
        out = []
        for am in got:
            if not am.faces:
                continue
            if self._visible(am):
                out.append(am)
            else:
                self._culled += 1
        return out

    def _particles_draw(self, SP, e, t, budget, R, U, tint):
        if R is None:
            self._ps_now = SP.particles(e, t, budget=budget)
            return len(self._ps_now)
        dsp = getattr(e, "draw_spec", None) or e.spec
        self._particle_quads(self._ps_now, dsp, e.cs, R, U, tint)
        return len(self._ps_now)

    def _box_overlay_gl(self):
        box = getattr(self, "_box", None)
        if not box:
            return
        w = max(1, self.winfo_width())
        h = max(1, self.winfo_height())
        GL.glDisable(GL.GL_LIGHTING)
        GL.glDisable(GL.GL_DEPTH_TEST)
        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glMatrixMode(GL.GL_PROJECTION)
        GL.glPushMatrix()
        GL.glLoadIdentity()
        GL.glOrtho(0, w, h, 0, -1, 1)
        GL.glMatrixMode(GL.GL_MODELVIEW)
        GL.glPushMatrix()
        GL.glLoadIdentity()
        x0, y0, x1, y1 = box
        GL.glEnable(GL.GL_BLEND)
        GL.glColor4f(1.0, 0.73, 0.2, 0.18)
        GL.glBegin(GL.GL_QUADS)
        GL.glVertex2f(x0, y0); GL.glVertex2f(x1, y0)
        GL.glVertex2f(x1, y1); GL.glVertex2f(x0, y1)
        GL.glEnd()
        GL.glColor4f(1.0, 0.73, 0.2, 0.95)
        GL.glLineWidth(1.0)
        GL.glBegin(GL.GL_LINE_LOOP)
        GL.glVertex2f(x0, y0); GL.glVertex2f(x1, y0)
        GL.glVertex2f(x1, y1); GL.glVertex2f(x0, y1)
        GL.glEnd()
        GL.glPopMatrix()
        GL.glMatrixMode(GL.GL_PROJECTION)
        GL.glPopMatrix()
        GL.glMatrixMode(GL.GL_MODELVIEW)
        GL.glEnable(GL.GL_DEPTH_TEST)
        GL.glEnable(GL.GL_LIGHTING)

    def _gizmo_len(self, x, y, z, pixels=None):
        if pixels is None:
            pixels = getattr(self.app, "gizmo_px", 13.0)
        h = max(1, self.winfo_height())
        ex, ey, ez = self.cam.eye()
        fx, fy, fz = self.cam.focus
        fwd = _norm((fx - ex, fy - ey, fz - ez))
        depth = (x - ex) * fwd[0] + (y - ey) * fwd[1] + (z - ez) * fwd[2]
        if depth <= 1e-4:
            return None
        t = math.tan(math.radians(self.cam.fov) / 2.0)
        return max(1e-4, (2.0 * depth * t) * (float(pixels) / h))

    def _gizmo_lines_gl(self, verts, colors, width):
        if not verts:
            return
        v, c = _f32(verts), _f32(colors)
        if v is None:
            return self._gizmo_lines_slow(verts, colors, width)
        GL.glLineWidth(width)
        GL.glEnableClientState(GL.GL_VERTEX_ARRAY)
        GL.glEnableClientState(GL.GL_COLOR_ARRAY)
        GL.glVertexPointer(3, GL.GL_FLOAT, 0, v)
        GL.glColorPointer(3, GL.GL_FLOAT, 0, c)
        GL.glDrawArrays(GL.GL_LINES, 0, len(verts) // 3)
        GL.glDisableClientState(GL.GL_COLOR_ARRAY)
        GL.glDisableClientState(GL.GL_VERTEX_ARRAY)
        GL.glLineWidth(1.0)

    def _gizmo_lines_slow(self, verts, colors, width):
        GL.glLineWidth(width)
        GL.glBegin(GL.GL_LINES)
        for i in range(0, len(verts) - 2, 3):
            GL.glColor3f(colors[i], colors[i + 1], colors[i + 2])
            GL.glVertex3f(verts[i], verts[i + 1], verts[i + 2])
        GL.glEnd()
        GL.glLineWidth(1.0)

    def _gizmo_points_gl(self, verts, colors, size):
        if not verts:
            return
        v, c = _f32(verts), _f32(colors)
        if v is None:
            return
        GL.glPointSize(size)
        GL.glEnableClientState(GL.GL_VERTEX_ARRAY)
        GL.glEnableClientState(GL.GL_COLOR_ARRAY)
        GL.glVertexPointer(3, GL.GL_FLOAT, 0, v)
        GL.glColorPointer(3, GL.GL_FLOAT, 0, c)
        GL.glDrawArrays(GL.GL_POINTS, 0, len(verts) // 3)
        GL.glDisableClientState(GL.GL_COLOR_ARRAY)
        GL.glDisableClientState(GL.GL_VERTEX_ARRAY)
        GL.glPointSize(1.0)

    def _gizmo_scale(self):
        h = max(1, self.winfo_height())
        ex, ey, ez = self.cam.eye()
        fx, fy, fz = self.cam.focus
        fwd = _norm((fx - ex, fy - ey, fz - ez))
        t = math.tan(math.radians(self.cam.fov) / 2.0)
        px = float(getattr(self.app, "gizmo_px", 13.0))
        return (ex, ey, ez), fwd, (2.0 * t) * (px / h)

    def _snia_batch(self, snias, selset):
        eye, fwd, k = self._gizmo_scale()
        ex, ey, ez = eye
        fwx, fwy, fwz = fwd
        fs, fc, lw = self._gizmo_style(False)
        base = _hex_rgb(THEME["snia"])
        col = (base[0] * fc, base[1] * fc, base[2] * fc)
        arrow = (col[0] * 0.85, col[1] * 0.85, col[2] * 0.55)
        spawn_col = (0.45, 1.0, 0.55)
        facing = bool(getattr(self.app, "show_snia_facing", True))
        lv, lc, pv, pc = [], [], [], []
        for s in snias:
            if id(s) in selset:
                continue
            x, y, z = s.pos
            depth = (x - ex) * fwx + (y - ey) * fwy + (z - ez) * fwz
            if depth <= 1e-4:
                continue
            L = max(1e-4, depth * k) * fs
            lv.extend((x - L, y, z, x + L, y, z,
                       x, y - L, z, x, y + L, z,
                       x, y, z - L, x, y, z + L))
            lc.extend(col * 6)
            pv.extend((x, y, z))
            pc.extend(col)
            sc = float(getattr(s, "scale", 1.0) or 1.0)
            if abs(sc - 1.0) > 1e-3:
                rad = max(0.05, sc)
                prev = (x + rad, y, z)
                for i in range(1, 25):
                    a = i * _RING_STEP
                    cur = (x + math.cos(a) * rad, y, z + math.sin(a) * rad)
                    lv.extend(prev)
                    lv.extend(cur)
                    lc.extend(col * 2)
                    prev = cur
            if not facing:
                continue
            fx, fy, fz = core.snia_forward(s)
            AL = L * 2.1
            hx, hy, hz = x + fx * AL, y + fy * AL, z + fz * AL
            c2 = (spawn_col if (s.name or "").lower().startswith("start_pos")
                  else arrow)
            lv.extend((x, y, z, hx, hy, hz))
            lc.extend(c2 * 2)
            rx, ry, rz = -fz, 0.0, fx
            rl = math.sqrt(rx * rx + ry * ry + rz * rz)
            if rl <= 1e-6:
                continue
            rx, ry, rz = rx / rl, ry / rl, rz / rl
            bx = hx - fx * L * 0.8
            by = hy - fy * L * 0.8
            bz = hz - fz * L * 0.8
            lv.extend((hx, hy, hz,
                       bx + rx * L * 0.45, by + ry * L * 0.45,
                       bz + rz * L * 0.45,
                       hx, hy, hz,
                       bx - rx * L * 0.45, by - ry * L * 0.45,
                       bz - rz * L * 0.45))
            lc.extend(c2 * 4)
        self._gizmo_lines_gl(lv, lc, lw)
        self._gizmo_points_gl(pv, pc, 3.5)

    def _light_batch(self, lights, selset):
        eye, fwd, k = self._gizmo_scale()
        ex, ey, ez = eye
        fwx, fwy, fwz = fwd
        fs, fc, lw = self._gizmo_style(False)
        extra = not getattr(self.app, "gizmo_dim", True)
        lv, lc = [], []
        for lg in lights:
            if id(lg) in selset:
                continue
            x, y, z = lg.pos
            depth = (x - ex) * fwx + (y - ey) * fwy + (z - ez) * fwz
            if depth <= 1e-4:
                continue
            L = max(1e-4, depth * k) * fs
            r, g, b = (max(0.0, min(1.0, c / 255.0 if abs(c) > 1 else c)) for c in lg.rgb)
            col = (max(r, 0.4) * fc, max(g, 0.4) * fc, max(b, 0.2) * fc)
            dirs = [(1, 0, 0), (0, 1, 0), (0, 0, 1)]
            if extra:
                dirs += [(0.7, 0.7, 0), (0.7, -0.7, 0),
                         (0, 0.7, 0.7), (0, 0.7, -0.7)]
            for dx, dy, dz in dirs:
                lv.extend((x - dx * L, y - dy * L, z - dz * L,
                           x + dx * L, y + dy * L, z + dz * L))
                lc.extend(col * 2)
        self._gizmo_lines_gl(lv, lc, lw)

    def _gizmo_style(self, selected):
        if selected:
            return 1.0, 1.0, 2.4
        if getattr(self.app, "gizmo_dim", True):
            return 0.62, 0.82, 1.4
        return 1.0, 1.0, 2.0

    def _light_gl(self, lg, selected=False):
        x, y, z = lg.pos
        base = self._gizmo_len(x, y, z)
        if base is None:
            return
        fs, fc, lw = self._gizmo_style(selected)
        L = base * fs
        if selected:
            GL.glColor3f(*_hex_rgb(THEME["accent"]))
        else:
            r, g, b = (max(0.0, min(1.0, c / 255.0 if abs(c) > 1 else c)) for c in lg.rgb)
            GL.glColor3f(max(r, 0.4) * fc, max(g, 0.4) * fc, max(b, 0.2) * fc)
        GL.glLineWidth(lw)
        GL.glBegin(GL.GL_LINES)
        for dx, dy, dz in ((1, 0, 0), (0, 1, 0), (0, 0, 1)):
            GL.glVertex3f(x - dx * L, y - dy * L, z - dz * L)
            GL.glVertex3f(x + dx * L, y + dy * L, z + dz * L)
        if selected or not getattr(self.app, "gizmo_dim", True):
            for dx, dy, dz in ((0.7, 0.7, 0), (0.7, -0.7, 0),
                               (0, 0.7, 0.7), (0, 0.7, -0.7)):
                GL.glVertex3f(x - dx * L, y - dy * L, z - dz * L)
                GL.glVertex3f(x + dx * L, y + dy * L, z + dz * L)
        GL.glEnd()
        GL.glLineWidth(1.0)

    VOLUME_ALPHA = 0.5

    def _volume_of(self, am):
        gen = getattr(self.app.doc, "_vol_gen", None)
        cache = getattr(self, "_vol_cache", None)
        if getattr(self, "_vol_doc", None) is not self.app.doc:
            cache = None
            self._vol_doc = self.app.doc
        if cache is None or gen is not self._vol_gen_seen:
            try:
                cache = core.volume_templates(self.app.doc)
            except Exception:
                cache = {}
            self._vol_cache = cache
            self._vol_gen_seen = gen
        return cache.get(am.actor)

    def _volume_gl(self, am, vol, selected):
        kind, (r, g, b) = vol
        a = float(getattr(self.app, "volume_alpha", self.VOLUME_ALPHA))
        GL.glDisable(GL.GL_LIGHTING)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        GL.glDisable(GL.GL_CULL_FACE)
        GL.glDepthMask(GL.GL_FALSE)
        if selected:
            r, g, b = _hex_rgb(THEME["accent"])
            a = min(0.85, a + 0.25)
        GL.glColor4f(r, g, b, a)
        tri, lin = self._volume_arrays(am)
        if tri is not None:
            GL.glEnableClientState(GL.GL_VERTEX_ARRAY)
            GL.glVertexPointer(3, GL.GL_FLOAT, 0, tri)
            GL.glDrawArrays(GL.GL_TRIANGLES, 0, len(tri) // 3)
            GL.glColor4f(min(1.0, r * 1.4 + 0.1), min(1.0, g * 1.4 + 0.1),
                         min(1.0, b * 1.4 + 0.1), min(1.0, a + 0.35))
            GL.glLineWidth(1.0)
            GL.glVertexPointer(3, GL.GL_FLOAT, 0, lin)
            GL.glDrawArrays(GL.GL_LINES, 0, len(lin) // 3)
            GL.glDisableClientState(GL.GL_VERTEX_ARRAY)
        GL.glDepthMask(GL.GL_TRUE)
        GL.glDisable(GL.GL_BLEND)
        GL.glColor4f(1.0, 1.0, 1.0, 1.0)
        self._gstate_reset()

    def _volume_arrays(self, am):
        c = self._vol_arrays
        key = id(am)
        stamp = (len(am.verts), len(am.faces),
                 am.verts[0] if am.verts else None,
                 am.verts[-1] if am.verts else None)
        got = c.get(key)
        if got is not None and got[0] == stamp and got[3] is am:
            return got[1], got[2]
        nv = len(am.verts)
        tri, lin = [], []
        for f in am.faces:
            if f[0] >= nv or f[1] >= nv or f[2] >= nv:
                continue
            a, b, d = am.verts[f[0]], am.verts[f[1]], am.verts[f[2]]
            tri.extend(a); tri.extend(b); tri.extend(d)
            lin.extend(a); lin.extend(b)
            lin.extend(b); lin.extend(d)
            lin.extend(d); lin.extend(a)
        t, l = _f32(tri), _f32(lin)
        if t is None:
            return None, None
        c[key] = (stamp, t, l, am)
        return t, l
        GL.glDepthMask(GL.GL_TRUE)
        if getattr(self.app, "face_cull", True):
            GL.glEnable(GL.GL_CULL_FACE)

    def _frame_offset(self, am):
        su, sv = self._scroll_offset(am)
        fa = getattr(am, "frame_anim", None)
        if fa is None or not getattr(self.app, "fx_animate", False):
            return (su, sv)
        fu, fv = self._flip_offset(am, fa)
        return (fu + su, fv + sv)

    _SCROLL_CACHE = {}

    def _scroll_offset(self, o):
        if not getattr(self.app, "fx_animate", False):
            return (0.0, 0.0)
        name = getattr(o, "node", None) or getattr(o, "name", "") or ""
        if "&at" not in name:
            return (0.0, 0.0)
        sc = self._SCROLL_CACHE.get(name)
        if sc is None:
            try:
                import wr_nameflags as NF
                sc = [(u, v) for (u, v, st) in NF.uv_scroll(name) if st == 0]
                sc = sc[0] if sc else (0.0, 0.0)
            except Exception:
                sc = (0.0, 0.0)
            self._SCROLL_CACHE[name] = sc
        if sc == (0.0, 0.0):
            return sc
        if not isinstance(o, core.EdActorMesh) and self._draws_lightmap(o):
            return (0.0, 0.0)
        t = float(getattr(self.app, "fx_time", 0.0))
        return ((sc[0] * t) % 1.0, (sc[1] * t) % 1.0)

    def _draws_lightmap(self, o):
        fs = getattr(self, "_fs", None) or self._frame_state()
        if not (fs[0] and getattr(self.app, "show_lightmap", False)):
            return False
        if isinstance(o, core.EdActorMesh):
            return bool(getattr(o, "lm_tex_name", "") and o.lm_uv_points
                        and len(o.lm_face_uvs or ()) == len(o.faces)
                        and "&ln" not in o.shown_node.lower())
        try:
            return self._lm_usable(o)
        except Exception:
            return False

    def _flip_offset(self, am, fa):
        try:
            import wr_runtime as RT
            t = float(getattr(self.app, "fx_time", 0.0))
            d = fa.as_dict()
            idx = RT.frame_index(d, t, getattr(am, "anim_phase", 0.0))
            tw, th = self._tex_size_for(am)
            if not (tw and th):
                span = self._uv_span(am)
                if span:
                    return (span[0] * (idx % fa.cols),
                            span[1] * (idx // fa.cols))
            u0, v0, _du, _dv = RT.frame_cell(fa, idx, tw, th)
            return (u0, v0)
        except Exception:
            return (0.0, 0.0)

    def _uv_span(self, am):
        pts = getattr(am, "uv_points", None)
        if not pts or len(pts) < 2:
            return None
        us = [p[0] for p in pts]
        vs = [p[1] for p in pts]
        du, dv = max(us) - min(us), max(vs) - min(vs)
        if du <= 1e-6 or dv <= 1e-6 or du > 1.0 or dv > 1.0:
            return None
        return (du, dv)

    def _external_meshes(self):
        if not getattr(self.app, "show_ext_tpl", True):
            return ()
        hold = getattr(self, "_in_frame", False)
        if hold and getattr(self, "_ext_now", None) is not None:
            return self._ext_now
        try:
            got = core.external_meshes(self.app.doc)
        except Exception:
            return ()
        self._ext_now = got if hold else None
        if got is not getattr(self, "_ext_last", None):
            self._ext_last = got
            self._prune_mesh_caches(got)
        return got


    def clear_light_probe(self):
        self._probe = None
        self._probe_doc = None
        self._probe_tints = {}

    def _light_probe(self):
        doc = self.app.doc
        stamp = (getattr(self, "_tex_gen", 0),
                 len(getattr(doc, "objects", ()) or ()))
        if (getattr(self, "_probe_doc", None) is doc
                and getattr(self, "_probe_stamp", None) == stamp):
            return self._probe
        self._probe = None
        self._probe_doc = doc
        self._probe_stamp = stamp
        self._probe_tints = {}
        if doc is None:
            return None
        try:
            import wr_lightprobe as _LPR
            import wrtexload
            self._ensure_tex_caches()

            def _img(nm):
                return wrtexload.load_texture_image(nm, self._png_cache,
                                                    self._pct_cache)
            pr = _LPR.build(doc, _img)
            self._probe = pr if pr else None
        except Exception:
            self._probe = None
        return self._probe

    def _probe_tint(self, am):
        if getattr(self, "_lit_now", False) and self._in_frame and getattr(am, "external", False) and am.verts:
            return self._lit_tint(am)
        if not getattr(self.app, "show_probe_light", True):
            return None
        if not getattr(am, "external", False):
            return getattr(am, "light_tint", None)
        if getattr(am, "no_probe", False):
            return None
        pr = self._light_probe()
        if pr is None:
            return None
        key = id(am)
        got = self._probe_tints.get(key)
        if got is not None and got[0] is am:
            return got[1]
        anc = getattr(am, "probe_anchor", None)
        if anc is not None:
            x, y, z = float(anc[0]), float(anc[1]) + 0.25, float(anc[2])
        else:
            vs = am.verts
            if not vs:
                self._probe_tints[key] = (am, None)
                return None
            n = len(vs)
            x = sum(v[0] for v in vs) / n
            z = sum(v[2] for v in vs) / n
            y = min(v[1] for v in vs) + 0.05
        got = pr.tint(x, y, z)
        self._probe_tints[key] = (am, got)
        return got

    def _prune_mesh_caches(self, ext):
        live = set(id(m) for m in (self.app.doc.actor_meshes or ()))
        live |= set(id(m) for m in ext)
        bb = getattr(self, "_bbcache", None)
        if bb:
            for k in [k for k in bb if k not in live]:
                bb.pop(k, None)
        for _c in (getattr(self, "_probe_tints", None),
                   getattr(self, "_item_anchor", None)):
            if _c:
                for k in [k for k in _c if k not in live]:
                    _c.pop(k, None)
        dl = getattr(self, "_adlist", None)
        if dl:
            for k in [k for k in dl if k not in live]:
                got = dl.pop(k, None)
                if got:
                    try:
                        GL.glDeleteLists(got[0], 1)
                    except Exception:
                        pass

    def _tex_size_for(self, am):
        doc = self.app.doc
        tid = am.global_tex_id
        if tid is None and am.face_tex_ids:
            tid = next((t for t in am.face_tex_ids if t is not None), None)
        if tid is None or doc is None:
            return (0, 0)
        names = getattr(am, "tex_names", None)
        nm = (names[tid] if (names and 0 <= tid < len(names))
              else doc.tex_name(tid))
        try:
            self._ensure_tex_caches()
            import wrtexload
            im = wrtexload.load_texture_image(nm,
                                              self._png_cache,
                                              self._pct_cache)
            return im.size if im is not None else (0, 0)
        except Exception:
            return (0, 0)

    def _billboard_gl(self, am):
        mode = getattr(am, "billboard", None)
        if not mode or not getattr(self.app, "show_billboards", True) or not am.verts:
            return None
        eye = self.cam.eye() if hasattr(self.cam, "eye") else None
        if eye is None:
            return None
        _wm = getattr(am, "world_mat", None)
        pivot = ((_wm[12], _wm[13], _wm[14])
                 if (_wm and len(_wm) >= 15) else None)
        skey = (len(am.verts), am.verts[0], am.verts[-1], pivot)
        stat = getattr(self, "_bbstat", None)
        if stat is None:
            stat = self._bbstat = {}
        st = stat.get(id(am))
        if st is None or st[0] != skey or st[2] is not am:
            try:
                import wr_runtime as RT
                st = (skey, RT.billboard_static(am.verts, pivot), am)
            except Exception:
                return None
            stat[id(am)] = st
        try:
            import wr_runtime as RT
            return RT.billboard_gl_matrix(st[1], eye, mode)
        except Exception:
            return None

    def _billboard_verts(self, am):
        mode = getattr(am, "billboard", None)
        if not mode or not getattr(self.app, "show_billboards", True):
            return None
        eye = self.cam.eye() if hasattr(self.cam, "eye") else None
        if eye is None:
            return None
        _wm = getattr(am, "world_mat", None)
        pivot = ((_wm[12], _wm[13], _wm[14])
                 if (_wm and len(_wm) >= 15) else None)
        key = (round(eye[0], 1), round(eye[1], 1), round(eye[2], 1), mode,
               len(am.verts), len(am.faces),
               am.verts[0] if am.verts else None,
               am.verts[-1] if am.verts else None, pivot)
        cache = getattr(self, "_bbcache", None)
        if cache is None:
            cache = self._bbcache = {}
        hit = cache.get(id(am))
        if hit and hit[0] == key and hit[-1] is am:
            return hit[1]
        try:
            import wr_runtime as RT
            out = RT.apply_billboard(am.verts, eye, mode,
                                     pivot=pivot)
        except Exception:
            return None
        cache[id(am)] = (key, out, am)
        return out

    def _actor_gl(self, am, selected=False, amode="opaque", alpha=1.0):
        if getattr(am, "seq_verts", None):
            return self._seq_actor_gl(am, selected, amode, alpha)
        if (getattr(am, "role", None) == "surface" and not selected
                and getattr(self.app, "fx_animate", False)
                and getattr(self.app, "show_liquid_anim", True)):
            try:
                import wr_liquid as LQ
                P = LQ.surface_anim(self.app.doc, am)
            except Exception:
                P = None
            if P:
                return self._liquid_gl(am, P, amode, alpha)
        _bbm = self._billboard_gl(am)
        if _bbm is not None:
            GL.glPushMatrix()
            GL.glMultMatrixf(_bbm)
            try:
                return self._actor_gl_body(am, selected, amode, alpha, None)
            finally:
                GL.glPopMatrix()
        mot = self._item_motion_gl(am)
        if mot is None:
            return self._actor_gl_body(am, selected, amode, alpha, None)
        cx, cz, dy, yaw = mot
        GL.glPushMatrix()
        GL.glTranslatef(cx, dy, cz)
        GL.glRotatef(yaw, 0.0, 1.0, 0.0)
        GL.glTranslatef(-cx, 0.0, -cz)
        try:
            return self._actor_gl_body(am, selected, amode, alpha, None)
        finally:
            GL.glPopMatrix()

    def _liquid_gl(self, am, P, amode, alpha):
        import wr_liquid as LQ
        import wr_sfxpreview as SP
        t = float(getattr(self.app, "fx_time", 0.0))
        lv = am.local_verts or am.verts
        wm = am.world_mat
        vs = am.verts
        if len(lv) != len(vs) or not wm or len(wm) < 16:
            lv, wm = None, None
        try:
            eye = self.cam.eye()
            c = vs[0] if vs else (0.0, 0.0, 0.0)
            far = math.sqrt(sum((c[i] - eye[i]) ** 2 for i in range(3)))
        except Exception:
            far = 0.0
        if far > P["maxdistupdate"] + self._radius_of(am):
            t_w = 0.0
        else:
            t_w = t
        amp = P["maxamp"]
        if amp > 1e-4 and lv is not None:
            wts = (LQ.rim_weights(am, P["fixdistance"])
                   if P["isfixboundary"] else [1.0] * len(lv))
            fx, ft = P["freqxz"], P["freqtime"]
            out = []
            for i, (x, y, z) in enumerate(lv):
                n = SP.noise3(fx * x, ft * t_w, fx * z)
                y2 = y + amp * wts[i] * (n + 1.0) * 0.5
                out.append((x * wm[0] + y2 * wm[4] + z * wm[8] + wm[12],
                            x * wm[1] + y2 * wm[5] + z * wm[9] + wm[13],
                            x * wm[2] + y2 * wm[6] + z * wm[10] + wm[14]))
            vs = out
        uvp = am.uv_points or []
        fuv = am.face_uvs or []
        if len(fuv) != len(am.faces):
            fuv = None

        def uvs_for(su, sv, wob):
            out = []
            ua = P["maxampuv"] if wob else 0.0
            f, ft = P["freqxzuv"], P["freqtimeuv"]
            for (u, v) in uvp:
                if ua > 1e-4:
                    fu, fv = u - math.floor(u), v - math.floor(v)
                    n1 = SP.noise3(f * fu, ft * t, f * fv)
                    n2 = SP.noise3(f * fu + 17.3, ft * t, f * fv + 5.1)
                    u = u + ua * (n1 + 1.0) * 0.5
                    v = v + ua * (n2 + 1.0) * 0.5
                out.append((u + su * t, v + sv * t))
            return out
        doc = self.app.doc
        _tn = getattr(am, "tex_names", None)
        gid = am.global_tex_id
        if gid is None and am.face_tex_ids:
            gid = am.face_tex_ids[0]
        own = ((_tn[gid] if _tn and gid is not None and 0 <= gid < len(_tn)
                else (doc.tex_name(gid) if gid is not None else "")) or "")
        base = LQ.seq_texture(P["tex_base"], P["texanimtimebase"], t) or own
        tex = self._gl_texture_for(base) or self._gl_texture_for(own)
        tint = self._probe_tint(am)

        def draw(uv, color):
            GL.glColor4f(*color)
            GL.glBegin(GL.GL_TRIANGLES)
            n = len(vs)
            for fi, f in enumerate(am.faces):
                ti = fuv[fi] if fuv else f[:3]
                for k in range(3):
                    vi = f[k]
                    if vi >= n:
                        continue
                    j = ti[k] if k < len(ti) else vi
                    if uv and 0 <= j < len(uv):
                        GL.glTexCoord2f(*uv[j])
                    GL.glVertex3f(*vs[vi])
            GL.glEnd()

        GL.glDisable(GL.GL_LIGHTING)
        GL.glDisable(GL.GL_CULL_FACE)
        if amode != "opaque":
            GL.glEnable(GL.GL_BLEND)
            GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        c = tint or (1.0, 1.0, 1.0)
        if tex:
            GL.glEnable(GL.GL_TEXTURE_2D)
            GL.glBindTexture(GL.GL_TEXTURE_2D, tex)
        draw(uvs_for(P["scrolluspeedbase"], P["scrollvspeedbase"], True),
             (c[0], c[1], c[2], alpha))
        if self._draws_lightmap(am) and getattr(self.app, "lightmap_multiply",
                                                False):
            lmt = self._gl_texture_for(getattr(am, "lm_tex_name", ""))
            if lmt:
                GL.glEnable(GL.GL_BLEND)
                GL.glBlendFunc(GL.GL_DST_COLOR, GL.GL_ZERO)
                GL.glDepthFunc(GL.GL_LEQUAL)
                GL.glBindTexture(GL.GL_TEXTURE_2D, lmt)
                lmp, lmf = am.lm_uv_points, am.lm_face_uvs
                GL.glColor4f(1.0, 1.0, 1.0, 1.0)
                GL.glBegin(GL.GL_TRIANGLES)
                n = len(vs)
                for fi, f in enumerate(am.faces):
                    ti = lmf[fi]
                    for k in range(3):
                        if f[k] < n and ti[k] < len(lmp):
                            GL.glTexCoord2f(*lmp[ti[k]])
                            GL.glVertex3f(*vs[f[k]])
                GL.glEnd()
                GL.glDepthFunc(GL.GL_LESS)
        det = LQ.seq_texture(P["tex_det"], P["texanimtimedet"], t)
        dtex = self._gl_texture_for(det) if det else 0
        if dtex:
            GL.glEnable(GL.GL_TEXTURE_2D)
            GL.glBindTexture(GL.GL_TEXTURE_2D, dtex)
            GL.glEnable(GL.GL_BLEND)
            GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE if P["isadditivedet"]
                           else GL.GL_ONE_MINUS_SRC_ALPHA)
            try:
                _dm = bool(GL.glGetBooleanv(GL.GL_DEPTH_WRITEMASK))
            except Exception:
                _dm = True
            GL.glDepthMask(GL.GL_FALSE)
            GL.glDepthFunc(GL.GL_LEQUAL)
            draw(uvs_for(P["scrolluspeeddet"], P["scrollvspeeddet"], False),
                 (1.0, 1.0, 1.0, alpha))
            GL.glDepthFunc(GL.GL_LESS)
            GL.glDepthMask(GL.GL_TRUE if _dm else GL.GL_FALSE)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        GL.glColor4f(1.0, 1.0, 1.0, 1.0)
        self._gstate_reset()

    def _radius_of(self, am):
        vs = am.verts
        if not vs:
            return 0.0
        xs = [v[0] for v in vs]
        zs = [v[2] for v in vs]
        return 0.5 * math.sqrt((max(xs) - min(xs)) ** 2
                               + (max(zs) - min(zs)) ** 2)

    def _seq_verts_now(self, am):
        out = self._seq_verts_raw(am)
        vs = am.verts or []
        ref = getattr(am, "_seq_ref", None)
        if ref is None or ref[0] is not am.seq_verts or len(ref[1]) != len(vs):
            am._seq_ref = (am.seq_verts, list(vs))
            return out
        if out is vs or not vs:
            return out
        n = float(len(vs))
        d = tuple(sum(v[k] for v in vs) / n - sum(v[k] for v in ref[1]) / n for k in range(3))
        if max(abs(c) for c in d) < 1e-6:
            return out
        return [(p[0] + d[0], p[1] + d[1], p[2] + d[2]) for p in out]

    def _seq_verts_raw(self, am):
        sv = am.seq_verts
        dur = float(getattr(am, "seq_dur", 0.0) or 0.0)
        if (not getattr(self.app, "fx_animate", False) or dur <= 0
                or len(sv) < 2):
            return am.verts
        t = float(getattr(self.app, "fx_time", 0.0))
        x = ((t + float(getattr(am, "anim_phase", 0.0) or 0.0)) % dur) / dur
        f = x * (len(sv) - 1)
        i = int(f)
        j = min(i + 1, len(sv) - 1)
        w = f - i
        a, b = sv[i], sv[j]
        if w < 1e-6 or len(a) != len(b):
            return a
        return [(p[0] + (q[0] - p[0]) * w, p[1] + (q[1] - p[1]) * w,
                 p[2] + (q[2] - p[2]) * w) for p, q in zip(a, b)]

    def _seq_actor_gl(self, am, selected, amode, alpha):
        vs = self._seq_verts_now(am)
        if not vs:
            return
        x0 = min(v[0] for v in vs)
        x1 = max(v[0] for v in vs)
        y0 = min(v[1] for v in vs)
        y1 = max(v[1] for v in vs)
        z0 = min(v[2] for v in vs)
        z1 = max(v[2] for v in vs)
        if max(x1 - x0, y1 - y0, z1 - z0) < 1e-4:
            return
        fs = getattr(self, "_fs", None) or self._frame_state()
        tex_on = fs[0]
        self._gstate(lighting=False, cull=False,
                     blend=(amode != "opaque"),
                     alpha_test=(amode == "cutout"))
        if amode == "cutout":
            GL.glAlphaFunc(GL.GL_GREATER, 0.5)
        orig = am.verts
        am.verts = vs
        try:
            _bb = self._billboard_verts(am)
            if _bb is not None:
                am.verts = _bb
            self._emit_actor(am, tex_on, selected, alpha, frame_offset=True,
                             tint=self._probe_tint(am))
        finally:
            am.verts = orig
        self._gstate(lighting=False)

    def _item_motion_gl(self, am):
        sheet = getattr(am, "item_sheet", None)
        if not sheet or not getattr(self.app, "fx_animate", False):
            return None
        try:
            import wr_runtime as RT
            t = float(getattr(self.app, "fx_time", 0.0))
            dy, yaw = RT.item_motion(sheet, t, getattr(am, "anim_phase", 0.0))
        except Exception:
            return None
        if abs(dy) < 1e-6 and abs(yaw) < 1e-6:
            return None
        anc = self._item_anchor.get(id(am))
        if anc is not None and anc[2] is am:
            anc = anc[:2]
        else:
            anc = None
        if anc is None:
            wm = getattr(am, "world_mat", None)
            if wm and len(wm) >= 15:
                anc = (wm[12], wm[14])
            elif am.verts:
                n = float(len(am.verts))
                anc = (sum(v[0] for v in am.verts) / n,
                       sum(v[2] for v in am.verts) / n)
            else:
                return None
            self._item_anchor[id(am)] = (anc[0], anc[1], am)
        return (anc[0], anc[1], dy, yaw)

    def _item_spark_gl(self):
        if not getattr(self.app, "fx_animate", False):
            return
        if not getattr(self.app, "show_item_spark", True):
            return
        if getattr(self.app, "show_sfx_particles", True):
            return
        spots = self._spark_spots()
        if not spots:
            return
        t = float(getattr(self.app, "fx_time", 0.0))
        GL.glDisable(GL.GL_LIGHTING)
        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glDepthMask(GL.GL_FALSE)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE)
        GL.glLineWidth(1.6)
        GL.glBegin(GL.GL_LINES)
        for cx, cy, cz, ph in spots:
            L = self._gizmo_len(cx, cy, cz, pixels=9.0)
            if L is None:
                continue
            k = 0.45 + 0.55 * abs(math.sin((t + ph) * 3.1))
            GL.glColor4f(1.0, 0.92, 0.45, k)
            r = L * (0.6 + 0.9 * k)
            for dx, dy, dz in ((r, 0, 0), (0, r, 0), (0, 0, r),
                               (r * 0.5, r * 0.5, 0)):
                GL.glVertex3f(cx - dx, cy - dy, cz - dz)
                GL.glVertex3f(cx + dx, cy + dy, cz + dz)
        GL.glEnd()
        GL.glLineWidth(1.0)
        GL.glDepthMask(GL.GL_TRUE)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        self._gstate_reset()

    def _spark_spots(self):
        ext = self._external_meshes()
        stamp = (len(ext), id(ext[0]) if ext else 0,
                 id(ext[-1]) if ext else 0)
        if getattr(self, "_spark_stamp", None) == stamp:
            return self._spark_cache
        out, seen = [], set()
        for m in ext:
            if not getattr(m, "item_sheet", None) or m.inst_name in seen:
                continue
            seen.add(m.inst_name)
            vs = m.verts
            if not vs:
                continue
            n = float(len(vs))
            out.append((sum(v[0] for v in vs) / n,
                        sum(v[1] for v in vs) / n,
                        sum(v[2] for v in vs) / n,
                        getattr(m, "anim_phase", 0.0)))
        self._spark_stamp = stamp
        self._spark_cache = out
        return out

    def _item_verts(self, am):
        sheet = getattr(am, "item_sheet", None)
        if not sheet or not getattr(self.app, "fx_animate", False):
            return None
        try:
            import wr_runtime as RT
            t = float(getattr(self.app, "fx_time", 0.0))
            dy, yaw = RT.item_motion(sheet, t, getattr(am, "anim_phase", 0.0))
        except Exception:
            return None
        if abs(dy) < 1e-6 and abs(yaw) < 1e-6:
            return None
        wm = getattr(am, "world_mat", None)
        if wm and len(wm) >= 15:
            cx, cz = wm[12], wm[14]
        else:
            cx = sum(v[0] for v in am.verts) / float(len(am.verts))
            cz = sum(v[2] for v in am.verts) / float(len(am.verts))
        a = math.radians(yaw)
        ca, sa = math.cos(a), math.sin(a)
        out = []
        for (x, y, z) in am.verts:
            lx, lz = x - cx, z - cz
            out.append((cx + lx * ca + lz * sa, y + dy,
                        cz - lx * sa + lz * ca))
        return out

    def _actor_gl_body(self, am, selected, amode, alpha, _bb):
        if getattr(self.app, "show_volumes", False):
            vol = self._volume_of(am)
            if vol is not None:
                self._volume_gl(am, vol, selected)
                return

        fs = getattr(self, "_fs", None) or self._frame_state()
        tex_on, lit, _nf, _lm, _lmm, culled, _det, _tg = fs
        unlit, two_sided = self._nf_flags(am.shown_node)
        if getattr(am, "external", False):
            two_sided = True

        self._gstate(lighting=bool(lit and not selected and not unlit),
                     cull=(culled and not two_sided),
                     blend=(amode != "opaque"),
                     alpha_test=(amode == "cutout"))
        if amode == "cutout":
            GL.glAlphaFunc(GL.GL_GREATER, 0.5)

        _tint = self._probe_tint(am)
        key = (fs, bool(selected), amode, round(float(alpha), 3),
               len(am.verts), len(am.faces),
               am.verts[0] if am.verts else None,
               am.verts[-1] if am.verts else None,
               _bb[0] if _bb else None, _bb[-1] if _bb else None,
               _tint)

        if getattr(am, "uv_warp_local", None):
            self._portal_view_gl(am, tex_on, selected, alpha, _tint)
            self._gstate(lighting=False)
            return
        _fu, _fv = self._frame_offset(am)
        _texmat = abs(_fu) > 1e-9 or abs(_fv) > 1e-9
        if _texmat:
            self._tex_shift_gl(_fu, _fv, True)
        try:
            cached = self._adlist.get(id(am))
            if cached and cached[1] == key and cached[-1] is am:
                GL.glCallList(cached[0])
            else:
                if cached:
                    try:
                        GL.glDeleteLists(cached[0], 1)
                    except Exception:
                        pass
                lid = GL.glGenLists(1)
                GL.glNewList(lid, GL.GL_COMPILE_AND_EXECUTE)
                self._emit_actor(am, tex_on, selected, alpha,
                                 frame_offset=False, tint=_tint)
                GL.glEndList()
                self._adlist[id(am)] = (lid, key, am)
        finally:
            if _texmat:
                self._tex_shift_gl(0.0, 0.0, False)

        self._gstate(lighting=False)


    PARTICLE_BUDGET = 1200
    PARTICLE_REACH = 220.0

    def _particle_fallback_tex(self):
        tex = getattr(self, "_pfx_fallback", None)
        if tex:
            return tex
        n = 32
        buf = bytearray(n * n * 4)
        for j in range(n):
            for i in range(n):
                dx = (i + 0.5) / n * 2.0 - 1.0
                dy = (j + 0.5) / n * 2.0 - 1.0
                r = math.sqrt(dx * dx + dy * dy)
                a = max(0.0, 1.0 - r)
                a = a * a
                k = (j * n + i) * 4
                buf[k] = buf[k + 1] = buf[k + 2] = 255
                buf[k + 3] = int(255 * a)
        tex = GL.glGenTextures(1)
        GL.glBindTexture(GL.GL_TEXTURE_2D, tex)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER,
                           GL.GL_LINEAR)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER,
                           GL.GL_LINEAR)
        GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA, n, n, 0, GL.GL_RGBA,
                        GL.GL_UNSIGNED_BYTE, bytes(buf))
        self._pfx_fallback = tex
        return tex

    def _level_emitters(self):
        hold = getattr(self, "_in_frame", False)
        if hold and getattr(self, "_ems_now", None) is not None:
            return self._ems_now
        try:
            got = core.level_effect_emitters(self.app.doc)
        except Exception:
            got = []
        try:
            got = got + emitters_now(self.app)
        except Exception:
            pass
        self._ems_now = got if hold else None
        return got

    def sfx_emitters(self):
        show_items = getattr(self.app, "show_item_spark", True)
        ext = self._external_meshes()
        key = (show_items, frozenset(getattr(self.app, "_hide_owners", ()) or ()))
        got = getattr(self, "_ext_ems", None)
        if got is not None and got[0] is ext and got[1] == key:
            return got[2] + self._level_emitters()
        out = []
        for am in ext:
            if self.app.hide_ext(am):
                continue
            ems = getattr(am, "sfx_emitters", None)
            if ems:
                if show_items:
                    out.extend(ems)
                else:
                    out.extend(e for e in ems if e.name != "item_sparks")
        self._ext_ems = (ext, key, out)
        return out + self._level_emitters()

    PARTICLE_TOTAL = 6000

    def _particle_quads(self, ps, dsp, cs, R, U, tint):
        import numpy as np
        n = len(ps)
        if not n:
            return
        P = np.array([(q.x, q.y, q.z) for q in ps], dtype=np.float64)
        hw = np.array([q.hw for q in ps])[:, None]
        hh = np.array([q.hh for q in ps])[:, None]
        Rv = np.tile(np.array(R, dtype=np.float64), (n, 1))
        Uv = np.tile(np.array(U, dtype=np.float64), (n, 1))
        if dsp.streak:
            V = np.array([q.vel or (0.0, 0.0, 0.0) for q in ps])
            su = V @ np.array(R)
            sv = V @ np.array(U)
            L = np.sqrt(su * su + sv * sv)
            ok = L > 1e-6
            su = np.where(ok, su / np.where(ok, L, 1.0), 0.0)
            sv = np.where(ok, sv / np.where(ok, L, 1.0), 1.0)
            Uv = su[:, None] * np.array(R) + sv[:, None] * np.array(U)
            Rv = sv[:, None] * np.array(R) - su[:, None] * np.array(U)
        corners = ((-1, -1), (1, -1), (1, 1), (-1, 1))
        uvc = ((0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0))
        verts = np.empty((n, 4, 3))
        for i, (cu, cv) in enumerate(corners):
            verts[:, i, :] = Rv * (cu * hw) + Uv * (cv * hh)
        if dsp.squash is not None:
            C = np.array(cs or ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0),
                                (0.0, 0.0, 1.0)), dtype=np.float64)
            S = np.diag(np.array(dsp.squash, dtype=np.float64))
            M = C.T @ S @ C
            verts = verts @ M.T
        verts += P[:, None, :]
        ang = np.radians(np.array([q.angle for q in ps]))[:, None]
        ca, sa = np.cos(ang), np.sin(ang)
        ssu = np.array([q.su for q in ps])[:, None]
        ssv = np.array([q.sv for q in ps])[:, None]
        du = np.array([c[0] - 0.5 for c in uvc])[None, :]
        dv = np.array([c[1] - 0.5 for c in uvc])[None, :]
        uu = (du * ca - dv * sa) / ssu + 0.5
        vv = (du * sa + dv * ca) / ssv + 0.5
        if dsp.flip:
            cols, rows = dsp.flip[0], dsp.flip[1]
            fr = np.array([q.frame for q in ps])[:, None]
            uu = (fr % cols) / float(cols) + uu / cols
            vv = (fr // cols) / float(rows) + vv / rows
        uv = np.stack([uu, vv], axis=-1)
        if tint is None:
            col = np.array([(q.r, q.g, q.b, q.a) for q in ps])
        else:
            col = np.array([(tint[0], tint[1], tint[2], q.a) for q in ps])
        col = np.repeat(col[:, None, :], 4, axis=1)
        va = np.ascontiguousarray(verts.reshape(-1, 3), dtype=np.float32)
        ta = np.ascontiguousarray(uv.reshape(-1, 2), dtype=np.float32)
        cla = np.ascontiguousarray(col.reshape(-1, 4), dtype=np.float32)
        GL.glEnableClientState(GL.GL_VERTEX_ARRAY)
        GL.glEnableClientState(GL.GL_TEXTURE_COORD_ARRAY)
        GL.glEnableClientState(GL.GL_COLOR_ARRAY)
        try:
            GL.glVertexPointer(3, GL.GL_FLOAT, 0, va)
            GL.glTexCoordPointer(2, GL.GL_FLOAT, 0, ta)
            GL.glColorPointer(4, GL.GL_FLOAT, 0, cla)
            GL.glDrawArrays(GL.GL_QUADS, 0, 4 * n)
        finally:
            GL.glDisableClientState(GL.GL_COLOR_ARRAY)
            GL.glDisableClientState(GL.GL_TEXTURE_COORD_ARRAY)
            GL.glDisableClientState(GL.GL_VERTEX_ARRAY)

    def _sfx_particles_gl(self):
        if not getattr(self.app, "show_sfx_particles", True):
            return
        ems = self.sfx_emitters()
        if not ems:
            return
        try:
            import wr_sfxpreview as SP
        except Exception:
            return
        t = (float(getattr(self.app, "fx_time", 0.0))
             if getattr(self.app, "fx_animate", False) else 0.0)
        try:
            eye = self.cam.eye()
        except Exception:
            eye = None
        mv = GL.glGetFloatv(GL.GL_MODELVIEW_MATRIX)
        try:
            flat = [float(x) for row in mv for x in row]
        except TypeError:
            flat = [float(x) for x in mv]
        R = (flat[0], flat[4], flat[8])
        U = (flat[1], flat[5], flat[9])
        F = (flat[2], flat[6], flat[10])
        near = self._near_emitters(ems, eye, self.PARTICLE_REACH)
        GL.glDisable(GL.GL_LIGHTING)
        GL.glDisable(GL.GL_CULL_FACE)
        GL.glEnable(GL.GL_BLEND)
        GL.glDepthMask(GL.GL_FALSE)
        GL.glEnable(GL.GL_TEXTURE_2D)
        drawn = 0
        left = self.PARTICLE_TOTAL
        for _d, e in near:
            if left <= 0:
                break
            most = min(self.PARTICLE_BUDGET, left)
            n = self._particles_draw(SP, e, t, most, None, None, None)
            if not n:
                continue
            left -= n
            tex = self._gl_texture_for(e.texture) if e.texture else 0
            tint = None
            if not tex:
                tex = self._particle_fallback_tex()
                tint = e.fallback
            GL.glBindTexture(GL.GL_TEXTURE_2D, tex)
            GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_S,
                               GL.GL_CLAMP_TO_EDGE)
            GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_T,
                               GL.GL_CLAMP_TO_EDGE)
            GL.glBlendFunc(GL.GL_SRC_ALPHA,
                           GL.GL_ONE if e.additive
                           else GL.GL_ONE_MINUS_SRC_ALPHA)
            self._particles_draw(SP, e, t, most, R, U, tint)
            GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_S,
                               GL.GL_REPEAT)
            GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_T,
                               GL.GL_REPEAT)
            drawn += n
        self._particles_drawn = drawn
        GL.glDepthMask(GL.GL_TRUE)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        GL.glDisable(GL.GL_BLEND)
        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glColor4f(1.0, 1.0, 1.0, 1.0)
        self._gstate_reset()

    def _portal_view_gl(self, am, tex_on, selected, alpha, tint):
        try:
            import wr_sfxpreview as SP
        except Exception:
            return
        self._emit_actor(am, tex_on, selected, alpha, frame_offset=False,
                         tint=tint)
        if selected or not tex_on:
            return
        lv = am.uv_warp_local
        if not lv or len(lv) != len(am.verts):
            return
        gltex = self._gl_texture_for(am.portal_tex or "")
        if not gltex:
            return
        t = (float(getattr(self.app, "fx_time", 0.0))
             if getattr(self.app, "fx_animate", False) else 0.0)
        uvs = SP.portal_uvs(lv, t)
        als = SP.portal_alphas(lv, t)
        GL.glDisable(GL.GL_LIGHTING)
        GL.glEnable(GL.GL_TEXTURE_2D)
        GL.glBindTexture(GL.GL_TEXTURE_2D, gltex)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        GL.glDepthMask(GL.GL_FALSE)
        GL.glDepthFunc(GL.GL_LEQUAL)
        GL.glDisable(GL.GL_CULL_FACE)
        vs = am.verts
        n = len(vs)
        GL.glBegin(GL.GL_TRIANGLES)
        for f in am.faces:
            if len(f) < 3:
                continue
            for i in f[:3]:
                if i >= n:
                    break
                GL.glColor4f(1.0, 1.0, 1.0, als[i] * alpha)
                GL.glTexCoord2f(uvs[i][0], uvs[i][1])
                GL.glVertex3f(*vs[i])
        GL.glEnd()
        GL.glDepthFunc(GL.GL_LESS)
        GL.glDepthMask(GL.GL_TRUE)
        GL.glColor4f(1.0, 1.0, 1.0, 1.0)
        self._gstate_reset()

    def _emit_actor(self, am, tex_on, selected, alpha=1.0,
                    frame_offset=True, tint=False):
        doc = self.app.doc
        lit = bool(getattr(self.app, "light_preview", False))
        _fu, _fv = self._frame_offset(am) if frame_offset else (0.0, 0.0)
        uvp = am.uv_points or []
        has_uv = bool(am.face_uvs) and len(am.face_uvs) == len(am.faces) and uvp

        _tnames = getattr(am, "tex_names", None)
        ntex = len(_tnames) if _tnames else len(doc.textures)

        def _tex_name_of(tid):
            if _tnames:
                return _tnames[tid] if 0 <= tid < len(_tnames) else ""
            return doc.tex_name(tid)

        def _tid(fi):
            if am.face_tex_ids and fi < len(am.face_tex_ids):
                t = am.face_tex_ids[fi]
                if t is not None and 0 <= t < ntex:
                    return t
            g = am.global_tex_id
            return g if (g is not None and 0 <= g < ntex) else None

        want_lm = tex_on and getattr(self.app, "show_lightmap", False)
        lm_ok = (want_lm and not selected
                 and getattr(am, "lm_tex_name", "")
                 and am.lm_uv_points
                 and len(am.lm_face_uvs) == len(am.faces)
                 and "&ln" not in am.shown_node.lower())
        if lm_ok and not getattr(self.app, "lightmap_multiply", False):
            self._emit_actor_lightmap(am, multiply=False)
            return

        _tint = self._probe_tint(am) if tint is False else tint

        batches = {}
        for fi in range(len(am.faces)):
            batches.setdefault(_tid(fi) if tex_on else None, []).append(fi)

        for tid, fis in batches.items():
            gltex = (self._gl_texture_for(_tex_name_of(tid))
                     if (tex_on and tid is not None and has_uv) else 0)
            if gltex and not selected:
                GL.glEnable(GL.GL_TEXTURE_2D)
                GL.glBindTexture(GL.GL_TEXTURE_2D, gltex)
                _c = _tint or (1.0, 1.0, 1.0)
                GL.glColor4f(_c[0], _c[1], _c[2], alpha)
            else:
                GL.glDisable(GL.GL_TEXTURE_2D)
                _c = (_hex_rgb(THEME["accent"]) if selected
                      else (0.62, 0.48, 0.80))
                if _tint and not selected:
                    _c = (_c[0] * _tint[0], _c[1] * _tint[1],
                          _c[2] * _tint[2])
                GL.glColor4f(_c[0], _c[1], _c[2], alpha)
            GL.glBegin(GL.GL_TRIANGLES)
            for fi in fis:
                f = am.faces[fi]
                nv = len(am.verts)
                if f[0] >= nv or f[1] >= nv or f[2] >= nv:
                    continue
                v0, v1, v2 = am.verts[f[0]], am.verts[f[1]], am.verts[f[2]]
                if lit:
                    GL.glNormal3f(*_face_normal(v0, v1, v2))
                uv = am.face_uvs[fi] if has_uv else None
                for k, v in ((0, v0), (1, v1), (2, v2)):
                    if gltex and uv is not None:
                        ui = uv[k]
                        if ui is not None and 0 <= ui < len(uvp):
                            _t = uvp[ui]
                            GL.glTexCoord2f(_t[0] + _fu, _t[1] + _fv)
                    GL.glVertex3f(*v)
            GL.glEnd()
            GL.glDisable(GL.GL_TEXTURE_2D)

        if lm_ok:
            self._emit_actor_lightmap(am, multiply=True)

    def _emit_actor_lightmap(self, am, multiply):
        GL.glMatrixMode(GL.GL_TEXTURE)
        GL.glPushMatrix()
        GL.glLoadIdentity()
        GL.glMatrixMode(GL.GL_MODELVIEW)
        self._emit_lightmap(am, multiply=multiply)
        GL.glMatrixMode(GL.GL_TEXTURE)
        GL.glPopMatrix()
        GL.glMatrixMode(GL.GL_MODELVIEW)

    def _tex_shift_gl(self, u, v, on):
        units = [GL.GL_TEXTURE0]
        if getattr(self.app, "show_lightmap", False):
            units.insert(0, GL.GL_TEXTURE1)
        GL.glMatrixMode(GL.GL_TEXTURE)
        for unit in units:
            if len(units) > 1:
                GL.glActiveTexture(unit)
            if on:
                GL.glPushMatrix()
                GL.glTranslatef(u, v, 0.0)
            else:
                GL.glPopMatrix()
        GL.glMatrixMode(GL.GL_MODELVIEW)

    def _grid_gl(self):
        step = float(getattr(self.app, "snap", 0.0) or 0.0) or self.grid_step
        ext = max(200.0, self.cam.dist * 2.0)
        while ext / step > 120:
            step *= 2.0
        n = min(400, int(ext / step))
        key = (round(step, 4), round(ext, 1), n, THEME["grid"])
        cached = getattr(self, "_grid_list", None)
        GL.glDisable(GL.GL_DEPTH_TEST)
        GL.glColor3f(*_hex_rgb(THEME["grid"]))
        frame = GF.get(self.app)
        GL.glPushMatrix()
        if frame:
            GL.glTranslatef(*frame[1])
            GL.glRotatef(-frame[0], 0.0, 1.0, 0.0)
        if cached and cached[1] == key:
            GL.glCallList(cached[0])
            GL.glPopMatrix()
            GL.glEnable(GL.GL_DEPTH_TEST)
            return
        if cached:
            try:
                GL.glDeleteLists(cached[0], 1)
            except Exception:
                pass
        lid = GL.glGenLists(1)
        GL.glNewList(lid, GL.GL_COMPILE_AND_EXECUTE)
        GL.glBegin(GL.GL_LINES)
        for i in range(-n, n + 1):
            x = i * step
            GL.glVertex3f(x, 0, -ext); GL.glVertex3f(x, 0, ext)
            GL.glVertex3f(-ext, 0, x); GL.glVertex3f(ext, 0, x)
        GL.glEnd()
        GL.glEndList()
        GL.glPopMatrix()
        self._grid_list = (lid, key)
        GL.glEnable(GL.GL_DEPTH_TEST)

    def _ensure_tex_caches(self):
        if self._pct_cache is not None:
            return
        self._png_cache = {}
        self._pct_cache = {}
        IMG = (".png", ".jpg", ".jpeg", ".bmp", ".tga", ".dds", ".tif", ".tiff")
        roots = []
        _lvl = getattr(self.app.doc, "source_path", None)
        _lvl_dir = os.path.dirname(os.path.abspath(_lvl)) if _lvl else None
        for r in (self.app.pj_sub("textures"), getattr(self.app, "tex_root", None),
                  getattr(self.app, "tex_root_pct", None),
                  _lvl_dir):
            if r and os.path.isdir(r) and r not in roots:
                roots.append(r)
        for root in roots:
            for dirpath, _d, files in os.walk(root):
                for fn in files:
                    nm, ext = os.path.splitext(fn)
                    e = ext.lower()
                    if e in IMG:
                        self._png_cache.setdefault(nm.lower(), os.path.join(dirpath, fn))
                    elif e == ".pct":
                        self._pct_cache.setdefault(nm.lower(), os.path.join(dirpath, fn))

    def texture_report(self):
        self._pct_cache = None
        self._ensure_tex_caches()
        return (len(self._png_cache), len(self._pct_cache))

    def _gl_texture_for(self, tex_name):
        if not tex_name:
            return 0
        if getattr(self.app, "dn_view", None) == "night":
            tex_name = night_layer(self.app.doc, tex_name)
        key = tex_name.strip().lower()
        if key in self._gl_tex:
            return self._gl_tex[key]
        self._ensure_tex_caches()
        gl_tex = 0
        img = None
        try:
            import wrtexload
            img = wrtexload.load_texture_image(tex_name, self._png_cache,
                                               self._pct_cache)
        except Exception:
            img = None
        if img is not None:
            try:
                if img.mode != "RGBA":
                    img = img.convert("RGBA")
                try:
                    import wrtexload as _wtx
                    self._tex_alpha[key] = _wtx.alpha_class(tex_name, img)
                except Exception:
                    pass
                cap = int(getattr(self.app, "max_texture_px", 1024) or 0)
                if cap and max(img.size) > cap:
                    r = float(cap) / max(img.size)
                    size = (max(1, int(img.size[0] * r)),
                            max(1, int(img.size[1] * r)))
                    try:
                        from PIL import Image as _PImg
                        img = img.resize(size, _PImg.LANCZOS)
                    except Exception:
                        img = img.resize(size)
                w, h = img.size
                gl_tex = GL.glGenTextures(1)
                GL.glBindTexture(GL.GL_TEXTURE_2D, gl_tex)
                GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA, w, h, 0,
                                GL.GL_RGBA, GL.GL_UNSIGNED_BYTE, img.tobytes())
                try:
                    GL.glGenerateMipmap(GL.GL_TEXTURE_2D)
                    GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER,
                                       GL.GL_LINEAR_MIPMAP_LINEAR)
                except Exception:
                    GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER,
                                       GL.GL_LINEAR)
                GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER,
                                   GL.GL_LINEAR)
                _cu = _cv = False
                try:
                    import wrtexload as _wtx2
                    _pp = self._pct_cache.get(key)
                    if _pp:
                        _cu, _cv = _wtx2.pct_clamp(_pp)
                except Exception:
                    pass
                GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_S,
                                   GL.GL_CLAMP_TO_EDGE if _cu else GL.GL_REPEAT)
                GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_T,
                                   GL.GL_CLAMP_TO_EDGE if _cv else GL.GL_REPEAT)
                try:
                    GL.glTexParameterf(GL.GL_TEXTURE_2D,
                                       GL.GL_TEXTURE_MAX_ANISOTROPY_EXT, 16.0)
                except Exception:
                    pass
            except Exception:
                gl_tex = 0
            if gl_tex:
                try:
                    import wrtexload
                    wrtexload.forget(tex_name)
                except Exception:
                    pass
        self._gl_tex[key] = gl_tex
        return gl_tex

    def register_texture_file(self, name, path):
        try:
            self._ensure_tex_caches()
            key = os.path.splitext(os.path.basename(str(name)))[0].lower()
            ext = os.path.splitext(path)[1].lower()
            if ext == ".pct":
                self._pct_cache[key] = path
            else:
                self._png_cache[key] = path
            self._tex_dead.append(self._gl_tex.pop(key, None))
            self._tex_gen = getattr(self, "_tex_gen", 0) + 1
            self.invalidate_display_lists()
            try:
                import wrtexload
                wrtexload.clear_cache()
            except Exception:
                pass
            self.request_redraw()
        except Exception:
            self.invalidate_textures()

    def invalidate_textures(self):
        self._tex_gen = getattr(self, "_tex_gen", 0) + 1
        self._tex_dead.extend(self._gl_tex.values())
        self._gl_tex.clear()
        self._tex_alpha.clear()
        self._pct_cache = None
        self._png_cache = {}
        self.invalidate_display_lists()
        try:
            import wrtexload
            wrtexload.clear_cache()
        except Exception:
            pass


    def _depth_key(self, o, eye):
        vs = o.verts
        if not vs:
            return 0.0
        n = len(vs)
        cx = sum(v[0] for v in vs) / n
        cy = sum(v[1] for v in vs) / n
        cz = sum(v[2] for v in vs) / n
        dx, dy, dz = cx - eye[0], cy - eye[1], cz - eye[2]
        return dx * dx + dy * dy + dz * dz

    def _frame_state(self):
        app = self.app
        st = (bool(getattr(app, "show_textures", False)),
              bool(getattr(app, "light_preview", False)),
              bool(getattr(app, "show_nameflags", True)),
              bool(getattr(app, "show_lightmap", False)),
              bool(getattr(app, "lightmap_multiply", False)),
              bool(getattr(app, "face_cull", True)),
              bool(getattr(app, "show_detail", False)),
              getattr(self, "_tex_gen", 0))
        if st != getattr(self, "_fs", None):
            self._fs = st
            self._nf_cache = {}
        return st

    def _gstate(self, lighting=None, cull=None, blend=None, alpha_test=None):
        cur = getattr(self, "_gs", None)
        if cur is None:
            cur = self._gs = {}
        for name, want, cap in (("lighting", lighting, GL.GL_LIGHTING),
                                ("cull", cull, GL.GL_CULL_FACE),
                                ("blend", blend, GL.GL_BLEND),
                                ("alpha_test", alpha_test, GL.GL_ALPHA_TEST)):
            if want is None or cur.get(name) == want:
                continue
            if want:
                GL.glEnable(cap)
                if name == "lighting":
                    GL.glEnable(GL.GL_LIGHT0)
            else:
                GL.glDisable(cap)
            cur[name] = want

    def _gstate_reset(self):
        self._gs = {}

    def _nf_flags(self, name):
        c = getattr(self, "_nf_cache", None)
        if c is None:
            c = self._nf_cache = {}
        got = c.get(name)
        if got is None:
            if self._fs[2]:
                try:
                    import wr_nameflags as NF
                    got = (bool(NF.unlit(name or "")),
                           bool(NF.double_sided(name or "")))
                except Exception:
                    got = (False, False)
            else:
                got = (False, False)
            c[name] = got
        return got

    def _amode_key(self):
        return (getattr(self, "_tex_gen", 0),
                bool(getattr(self.app, "show_transparency", True)),
                bool(getattr(self.app, "show_nameflags", True)),
                bool(getattr(self.app, "show_textures", False)))

    def _amode_cached(self, ent, compute):
        gen = self._amode_key()
        if gen != self._amode_gen:
            self._amode.clear()
            self._amode_gen = gen
        if len(self._amode) > 50000:
            self._amode.clear()
        got = self._amode.get(id(ent))
        if got is None or got[0] is not ent:
            got = (ent, compute(ent))
            self._amode[id(ent)] = got
        return got[1]

    def _actor_alpha_mode(self, am):
        return self._amode_cached(am, self._actor_alpha_mode_uncached)

    def _actor_alpha_mode_uncached(self, am):
        if not getattr(self.app, "show_transparency", True):
            return ("opaque", 1.0)
        if getattr(am, "blend_mode", None) == "add":
            return ("blend", 1.0)
        alpha, mode = 1.0, "opaque"
        try:
            import wr_nameflags as NF
            tr = NF.transparency(am.shown_node)
        except Exception:
            tr = None
        if tr is not None:
            alpha = tr[1] / 255.0
            mode = "blend" if alpha < 0.999 else "opaque"
            if tr[0] == 0x40:
                am.blend_mode = "add"
                mode = "blend"
        if getattr(self.app, "show_textures", False):
            try:
                import wrtexload
                doc = self.app.doc
                ids = set(am.face_tex_ids or [])
                if isinstance(am.global_tex_id, int):
                    ids.add(am.global_tex_id)
                own = getattr(am, "tex_names", None)
                for t in ids:
                    if own:
                        if not (isinstance(t, int) and 0 <= t < len(own)):
                            continue
                        nm = own[t] or ""
                    else:
                        if not (isinstance(t, int)
                                and 0 <= t < len(doc.textures)):
                            continue
                        nm = doc.tex_name(t)
                    if not self._gl_texture_for(nm):
                        continue
                    cls, _cov = self._tex_alpha.get(nm.strip().lower(),
                                                    (None, None))
                    if cls == wrtexload.ALPHA_BLEND:
                        mode = "blend"
                    elif cls == wrtexload.ALPHA_CUTOUT and mode != "blend":
                        mode = "cutout"
            except Exception:
                pass
        return (mode, alpha)

    def _obj_alpha_mode(self, o):
        return self._amode_cached(o, self._obj_alpha_mode_uncached)

    def _obj_alpha_mode_uncached(self, o):
        if o.is_domain:
            return ("opaque", 1.0)
        if not getattr(self.app, "show_transparency", True):
            return ("opaque", 1.0)
        alpha = 1.0
        mode = "opaque"
        try:
            import wr_nameflags as NF
            tr = NF.transparency(o.name)
        except Exception:
            tr = None
        if tr is not None:
            alpha = tr[1] / 255.0
            mode = "blend" if alpha < 0.999 else "opaque"
        if getattr(self.app, "show_textures", False):
            try:
                import wrtexload
                doc = self.app.doc
                names = set()
                for t in (set(o.face_tex_ids or ()) | {o.tex_id, o.global_tex_id}
                          | set(o.extra_tex_ids or ())):
                    if isinstance(t, int) and 0 <= t < len(doc.textures):
                        names.add(doc.tex_name(t))
                for nm in names:
                    if not self._gl_texture_for(nm):
                        continue
                    cls, _cov = self._tex_alpha.get(nm.strip().lower(),
                                                    (None, None))
                    if cls is None:
                        continue
                    if cls == wrtexload.ALPHA_BLEND:
                        mode = "blend"
                    elif cls == wrtexload.ALPHA_CUTOUT and mode != "blend":
                        mode = "cutout"
            except Exception:
                pass
        return (mode, alpha)

    def _mesh_gl(self, o, selected=False, amode="opaque", alpha=1.0):
        editing = bool(selected and getattr(self.app, "face_mode", False))
        if editing:
            selected = False
        fs = getattr(self, "_fs", None) or self._frame_state()
        tex_on, lit, _nf, _lm, _lmm, culled, _det, _tg = fs
        unlit, two_sided = self._nf_flags(o.name)

        self._gstate(lighting=bool(lit and not selected and not unlit),
                     cull=(culled and not two_sided),
                     blend=(amode != "opaque"),
                     alpha_test=(amode == "cutout"))
        if amode == "cutout":
            GL.glAlphaFunc(GL.GL_GREATER, 0.5)

        key = (fs, bool(selected), amode, round(float(alpha), 3),
               self._geo_stamp(o))
        _su, _sv = self._scroll_offset(o)
        _texmat = abs(_su) > 1e-9 or abs(_sv) > 1e-9
        if _texmat:
            GL.glMatrixMode(GL.GL_TEXTURE)
            GL.glPushMatrix()
            GL.glTranslatef(_su, _sv, 0.0)
            GL.glMatrixMode(GL.GL_MODELVIEW)
        cached = self._dlist.get(id(o))
        if cached and cached[1] == key and cached[-1] is o:
            GL.glCallList(cached[0])
        else:
            if cached:
                try:
                    GL.glDeleteLists(cached[0], 1)
                except Exception:
                    pass
            lid = GL.glGenLists(1)
            GL.glNewList(lid, GL.GL_COMPILE_AND_EXECUTE)
            self._emit_mesh(o, tex_on, selected, alpha=alpha)
            GL.glEndList()
            self._dlist[id(o)] = (lid, key, o)
        if _texmat:
            GL.glMatrixMode(GL.GL_TEXTURE)
            GL.glPopMatrix()
            GL.glMatrixMode(GL.GL_MODELVIEW)

        self._gstate(lighting=False)
        if editing:
            self._edit_wire_gl(o)
        if selected:
            GL.glColor3f(*_hex_rgb(THEME["accent"]))
            GL.glPolygonMode(GL.GL_FRONT_AND_BACK, GL.GL_LINE)
            GL.glBegin(GL.GL_TRIANGLES)
            for f in o.faces:
                for vi in (f[0], f[1], f[2]):
                    if 0 <= vi < len(o.verts):
                        GL.glVertex3f(*o.verts[vi])
            GL.glEnd()
            GL.glPolygonMode(GL.GL_FRONT_AND_BACK, GL.GL_FILL)

    def _edit_wire_gl(self, o):
        nv = len(o.verts)
        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        GL.glEnable(GL.GL_POLYGON_OFFSET_LINE)
        GL.glPolygonOffset(-1.0, -1.0)
        GL.glDepthFunc(GL.GL_LEQUAL)
        GL.glPolygonMode(GL.GL_FRONT_AND_BACK, GL.GL_LINE)
        GL.glLineWidth(1.0)
        GL.glColor4f(0.05, 0.05, 0.05, 0.85)
        GL.glBegin(GL.GL_TRIANGLES)
        for f in o.faces:
            if f[0] < nv and f[1] < nv and f[2] < nv:
                GL.glVertex3f(*o.verts[f[0]])
                GL.glVertex3f(*o.verts[f[1]])
                GL.glVertex3f(*o.verts[f[2]])
        GL.glEnd()
        GL.glPolygonMode(GL.GL_FRONT_AND_BACK, GL.GL_FILL)
        GL.glPointSize(4.0)
        GL.glColor4f(0.1, 0.1, 0.1, 1.0)
        GL.glBegin(GL.GL_POINTS)
        for v in o.verts:
            GL.glVertex3f(*v)
        GL.glEnd()
        GL.glPointSize(1.0)
        GL.glDisable(GL.GL_POLYGON_OFFSET_LINE)
        GL.glDepthFunc(GL.GL_LESS)

    def _geo_stamp(self, o):
        ft = o.face_tex_ids
        return (len(o.verts), len(o.faces), o.tex_id, o.global_tex_id,
                o.verts[0] if o.verts else None,
                o.verts[-1] if o.verts else None,
                len(ft or ()), (ft[0] if ft else None),
                (ft[-1] if ft else None), self._ftsum(ft))

    def _ftsum(self, ft):
        if not ft:
            return 0
        c = self._ftsum_cache
        got = c.get(id(ft))
        if got is not None and got[0] is ft:
            return got[1]
        total = sum(t for t in ft if t)
        c[id(ft)] = (ft, total)
        if len(c) > 4096:
            c.clear()
            c[id(ft)] = (ft, total)
        return total

    def _emit_mesh(self, o, tex_on, selected, alpha=1.0):
        want_lm  = tex_on and getattr(self.app, "show_lightmap", False)
        multiply = getattr(self.app, "lightmap_multiply", False)
        lm_ok    = want_lm and not selected and self._lm_usable(o)

        if lm_ok and not multiply:
            self._emit_lightmap(o, multiply=False)
            return

        self._emit_diffuse(o, tex_on, selected, alpha=alpha)

        if (tex_on and not selected and o.face_tex2
                and getattr(self.app, "show_detail", False)):
            self._emit_detail(o, alpha=alpha)

        if lm_ok and multiply:
            self._emit_lightmap(o, multiply=True)

    def _lm_usable(self, o):
        return (not o.is_domain
                and bool(o.lm_tex_name)
                and bool(o.lm_face_uvs) and len(o.lm_face_uvs) == len(o.faces)
                and bool(o.lm_uv_points)
                and "&ln" not in (o.name or "").lower())

    def _emit_diffuse(self, o, tex_on, selected, alpha=1.0):
        doc = self.app.doc
        lit = bool(getattr(self.app, "light_preview", False))
        uvp = o.uv_points if o.uv_points else [(0, 0), (1, 0), (1, 1), (0, 1)]
        has_fuv = bool(o.face_uvs) and len(o.face_uvs) == len(o.faces)

        def _tid_for(fi):
            if o.face_tex_ids and fi < len(o.face_tex_ids):
                t = o.face_tex_ids[fi]
                if t is not None and t >= 0:
                    return t
            if o.global_tex_id is not None and o.global_tex_id >= 0:
                return o.global_tex_id
            return o.tex_id

        batches = {}
        for fi in range(len(o.faces)):
            batches.setdefault(_tid_for(fi) if tex_on else None, []).append(fi)

        for tid, fis in batches.items():
            gltex = self._gl_texture_for(doc.tex_name(tid)) if (tex_on and tid is not None) else 0
            if gltex and not selected:
                GL.glEnable(GL.GL_TEXTURE_2D)
                GL.glBindTexture(GL.GL_TEXTURE_2D, gltex)
                GL.glColor4f(1.0, 1.0, 1.0, alpha)
            else:
                GL.glDisable(GL.GL_TEXTURE_2D)
                _c = _hex_rgb(THEME["accent"]) if selected else (0.72, 0.72, 0.84)
                GL.glColor4f(_c[0], _c[1], _c[2], alpha)
            GL.glBegin(GL.GL_TRIANGLES)
            for fi in fis:
                f = o.faces[fi]
                nv = len(o.verts)
                if f[0] >= nv or f[1] >= nv or f[2] >= nv:
                    continue
                v0, v1, v2 = o.verts[f[0]], o.verts[f[1]], o.verts[f[2]]
                if lit:
                    GL.glNormal3f(*_face_normal(v0, v1, v2))
                if has_fuv:
                    uv = o.face_uvs[fi]
                elif len(f) >= 6:
                    uv = (f[3], f[4], f[5])
                else:
                    uv = None
                uv_ok = (gltex and uv is not None
                         and all(u is not None and 0 <= u < len(uvp) for u in uv))
                if uv_ok:
                    GL.glTexCoord2f(*uvp[uv[0]]); GL.glVertex3f(*v0)
                    GL.glTexCoord2f(*uvp[uv[1]]); GL.glVertex3f(*v1)
                    GL.glTexCoord2f(*uvp[uv[2]]); GL.glVertex3f(*v2)
                else:
                    GL.glVertex3f(*v0); GL.glVertex3f(*v1); GL.glVertex3f(*v2)
            GL.glEnd()
            GL.glDisable(GL.GL_TEXTURE_2D)

    def _emit_detail(self, o, alpha=1.0):
        f2 = o.face_tex2
        if not f2:
            return
        doc = self.app.doc
        uvp = o.uv_points or [(0, 0), (1, 0), (1, 1), (0, 1)]
        has_fuv = bool(o.face_uvs) and len(o.face_uvs) == len(o.faces)
        nv = len(o.verts)
        batches = {}
        for fi in range(min(len(o.faces), len(f2))):
            p = f2[fi]
            if p:
                batches.setdefault(p[0], []).append(fi)
        if not batches:
            return
        GL.glDisable(GL.GL_LIGHTING)
        GL.glDepthMask(GL.GL_FALSE)
        GL.glDepthFunc(GL.GL_LEQUAL)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_DST_COLOR, GL.GL_SRC_COLOR)
        GL.glEnable(GL.GL_TEXTURE_2D)
        for (_chan, tid, su, sv, blend) in batches:
            fis = batches[(_chan, tid, su, sv, blend)]
            gltex = self._gl_texture_for(doc.tex_name(tid))
            if not gltex:
                continue
            GL.glBindTexture(GL.GL_TEXTURE_2D, gltex)
            k = max(0.0, min(1.0, float(blend) * 0.5))
            g = 0.5 + k * 0.5
            GL.glColor4f(g, g, g, alpha)
            GL.glBegin(GL.GL_TRIANGLES)
            for fi in fis:
                f = o.faces[fi]
                if f[0] >= nv or f[1] >= nv or f[2] >= nv:
                    continue
                uv = o.face_uvs[fi] if has_fuv else (
                    (f[3], f[4], f[5]) if len(f) >= 6 else None)
                if uv is None or not all(u is not None and 0 <= u < len(uvp)
                                         for u in uv):
                    continue
                for k2 in range(3):
                    u, v = uvp[uv[k2]]
                    GL.glTexCoord2f(u * su, v * sv)
                    GL.glVertex3f(*o.verts[f[k2]])
            GL.glEnd()
        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glDisable(GL.GL_BLEND)
        GL.glDepthFunc(GL.GL_LESS)
        GL.glDepthMask(GL.GL_TRUE)
        GL.glEnable(GL.GL_LIGHTING)

    def _emit_lightmap(self, o, multiply):
        gltex = self._gl_texture_for(o.lm_tex_name)
        if not gltex:
            return
        lmp = o.lm_uv_points
        nlm = len(lmp)
        nv = len(o.verts)
        mix = float(getattr(self.app, "lightmap_mix", 1.0))
        mix = max(0.0, min(1.0, mix))

        GL.glDisable(GL.GL_LIGHTING)
        GL.glEnable(GL.GL_TEXTURE_2D)
        GL.glBindTexture(GL.GL_TEXTURE_2D, gltex)
        GL.glColor4f(1.0, 1.0, 1.0, 1.0)
        if multiply:
            GL.glDepthMask(GL.GL_FALSE)
            GL.glDepthFunc(GL.GL_LEQUAL)
            GL.glEnable(GL.GL_BLEND)
            faded = False
            if mix < 0.999:
                try:
                    GL.glColor4f(mix, mix, mix, mix)
                    GL.glBlendFuncSeparate(
                        GL.GL_DST_COLOR, GL.GL_ONE_MINUS_SRC_ALPHA,
                        GL.GL_ZERO, GL.GL_ONE)
                    faded = True
                except Exception:
                    GL.glColor4f(1.0, 1.0, 1.0, 1.0)
            if not faded:
                GL.glBlendFunc(GL.GL_DST_COLOR, GL.GL_ZERO)
        else:
            GL.glDisable(GL.GL_BLEND)

        amask = self._alpha_masks(o)
        if amask:
            if not multiply:
                GL.glEnable(GL.GL_ALPHA_TEST)
                GL.glAlphaFunc(GL.GL_GREATER, 0.5)
            for dtex, fis in amask:
                self._lm_masked_pass(o, gltex, dtex, fis, inspect=not multiply)
            if not multiply:
                GL.glDisable(GL.GL_ALPHA_TEST)
            _masked = set(fi for _d, fis in amask for fi in fis)
        else:
            _masked = ()
        if len(_masked) < len(o.faces):
            GL.glBegin(GL.GL_TRIANGLES)
            for fi, f in enumerate(o.faces):
                if f[0] >= nv or f[1] >= nv or f[2] >= nv or fi in _masked:
                    continue
                lu = o.lm_face_uvs[fi] if fi < len(o.lm_face_uvs) else None
                if not lu or not all(u is not None and 0 <= u < nlm
                                     for u in lu):
                    continue
                v0, v1, v2 = o.verts[f[0]], o.verts[f[1]], o.verts[f[2]]
                GL.glTexCoord2f(*lmp[lu[0]]); GL.glVertex3f(*v0)
                GL.glTexCoord2f(*lmp[lu[1]]); GL.glVertex3f(*v1)
                GL.glTexCoord2f(*lmp[lu[2]]); GL.glVertex3f(*v2)
            GL.glEnd()

        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glDepthMask(GL.GL_TRUE)
        GL.glDepthFunc(GL.GL_LESS)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)

    def _alpha_masks(self, o):
        doc = self.app.doc
        _tn = getattr(o, "tex_names", None)
        uvp = o.uv_points or []
        fuv = o.face_uvs or []
        if not uvp or len(fuv) != len(o.faces):
            return None

        def name_of(t):
            if t is None:
                return ""
            if _tn:
                return _tn[t] if 0 <= t < len(_tn) else ""
            return doc.tex_name(t) if 0 <= t < len(doc.textures) else ""
        g = getattr(o, "global_tex_id", None)
        if g is None:
            g = getattr(o, "tex_id", None)
        groups = {}
        for fi in range(len(o.faces)):
            t = None
            if o.face_tex_ids and fi < len(o.face_tex_ids):
                t = o.face_tex_ids[fi]
            if t is None or t < 0:
                t = g
            nm = name_of(t)
            if not nm:
                continue
            groups.setdefault(nm, []).append(fi)
        out = []
        for nm, fis in groups.items():
            gl = self._gl_texture_for(nm)
            cls = self._tex_alpha.get(nm.strip().lower(), ("opaque", 0.0))
            if gl and cls and cls[0] in ("blend", "cutout"):
                out.append((gl, fis))
        return out or None

    def _lm_masked_pass(self, o, lmtex, dtex, fis, inspect=False):
        lmp, lmf = o.lm_uv_points, o.lm_face_uvs
        uvp, fuv = o.uv_points, o.face_uvs
        nv, nlm, nuv = len(o.verts), len(lmp), len(uvp)
        try:
            GL.glActiveTexture(GL.GL_TEXTURE1)
            GL.glEnable(GL.GL_TEXTURE_2D)
            GL.glBindTexture(GL.GL_TEXTURE_2D, dtex)
            GL.glTexEnvi(GL.GL_TEXTURE_ENV, GL.GL_TEXTURE_ENV_MODE,
                         GL.GL_COMBINE)
            GL.glTexEnvfv(GL.GL_TEXTURE_ENV, GL.GL_TEXTURE_ENV_COLOR,
                          (1.0, 1.0, 1.0, 1.0))
            GL.glTexEnvi(GL.GL_TEXTURE_ENV, GL.GL_COMBINE_RGB,
                         GL.GL_REPLACE if inspect else GL.GL_INTERPOLATE)
            GL.glTexEnvi(GL.GL_TEXTURE_ENV, GL.GL_SOURCE0_RGB,
                         GL.GL_PREVIOUS)
            GL.glTexEnvi(GL.GL_TEXTURE_ENV, GL.GL_SOURCE1_RGB,
                         GL.GL_CONSTANT)
            GL.glTexEnvi(GL.GL_TEXTURE_ENV, GL.GL_SOURCE2_RGB,
                         GL.GL_TEXTURE)
            GL.glTexEnvi(GL.GL_TEXTURE_ENV, GL.GL_OPERAND2_RGB,
                         GL.GL_SRC_ALPHA)
            GL.glTexEnvi(GL.GL_TEXTURE_ENV, GL.GL_COMBINE_ALPHA,
                         GL.GL_REPLACE)
            GL.glTexEnvi(GL.GL_TEXTURE_ENV, GL.GL_SOURCE0_ALPHA,
                         GL.GL_TEXTURE)
            GL.glActiveTexture(GL.GL_TEXTURE0)
            GL.glBindTexture(GL.GL_TEXTURE_2D, lmtex)
            GL.glBegin(GL.GL_TRIANGLES)
            for fi in fis:
                f = o.faces[fi]
                lu = lmf[fi] if fi < len(lmf) else None
                du = fuv[fi]
                if (f[0] >= nv or f[1] >= nv or f[2] >= nv or not lu
                        or not all(u is not None and 0 <= u < nlm
                                   for u in lu[:3])
                        or not all(0 <= u < nuv for u in du[:3])):
                    continue
                for k in range(3):
                    GL.glMultiTexCoord2f(GL.GL_TEXTURE0, *lmp[lu[k]])
                    GL.glMultiTexCoord2f(GL.GL_TEXTURE1, *uvp[du[k]])
                    GL.glVertex3f(*o.verts[f[k]])
            GL.glEnd()
        finally:
            GL.glActiveTexture(GL.GL_TEXTURE1)
            GL.glTexEnvi(GL.GL_TEXTURE_ENV, GL.GL_TEXTURE_ENV_MODE,
                         GL.GL_MODULATE)
            GL.glDisable(GL.GL_TEXTURE_2D)
            GL.glActiveTexture(GL.GL_TEXTURE0)

    def forget_document(self):
        self._bbcache = {}
        self._vol_cache = None
        self._vol_doc = None
        self._vol_gen_seen = None
        self._nf_cache = {}
        self._frustum = None
        self.invalidate_display_lists()

    def animated_meshes(self):
        out = [am for am in (self.app.doc.actor_meshes or ())
               if getattr(am, "frame_anim", None) is not None]
        out += [am for am in self._external_meshes()
                if getattr(am, "frame_anim", None) is not None
                or getattr(am, "item_sheet", None)
                or getattr(am, "seq_verts", None)
                or getattr(am, "uv_warp_local", None)
                or getattr(am, "sfx_emitters", None)]
        return out

    def invalidate_animated_lists(self):
        cache = self._adlist
        if not cache:
            return
        for am in self.animated_meshes():
            got = cache.pop(id(am), None)
            if got:
                try:
                    GL.glDeleteLists(got[0], 1)
                except Exception:
                    pass

    def drop_object_lists(self, objs):
        self._geo_last = None
        self._sel_shape = None
        for o in objs:
            for cache in (self._dlist, self._adlist, self._lmlist):
                got = cache.pop(id(o), None)
                if got:
                    try:
                        GL.glDeleteLists(got[0], 1)
                    except Exception:
                        pass
            self._bbox_cache.pop(id(o), None)
            self._amode.pop(id(o), None)
            self._vol_arrays.pop(id(o), None)
            self._dom_cache.pop(id(o), None)
            self._cen_cache.pop(id(o), None)
            self._world_stale.add(id(o))
            (getattr(self, "_lit_cache", None) or {}).pop(id(o), None)
        self._vsc = None
        self._pv_skip = None

    def adopt_lists(self, old, new):
        if _FD is None:
            self.invalidate_display_lists()
            return
        self._vsc = None
        self._pv_skip = None
        self._vol_arrays.clear()
        self._bbox_cache.clear()
        self._amode.clear()
        sig = _FD.same_geometry
        for cache, a, b in ((self._dlist, old[0], new[0]), (self._lmlist, old[0], new[0]),
                            (self._adlist, old[1], new[1])):
            had = {}
            for o in a:
                got = cache.get(id(o))
                if got is not None and got[-1] is o:
                    had[sig(o)] = (id(o), got)
            for o in b:
                hit = had.pop(sig(o), None)
                if hit is not None:
                    cache.pop(hit[0], None)
                    prev = cache.pop(id(o), None)
                    if prev is not None and prev[0] != hit[1][0]:
                        GL.glDeleteLists(prev[0], 1)
                    cache[id(o)] = hit[1][:-1] + (o,)
            for k, got in had.values():
                if cache.get(k) is got:
                    cache.pop(k)
                    GL.glDeleteLists(got[0], 1)

    def invalidate_display_lists(self):
        self._world = None
        self._world_stale = set()
        self._dom_cache = {}
        self._cen_cache = {}
        self._amode.clear()
        self._amode_gen = None
        self._bbox_cache.clear()
        self._vol_arrays.clear()
        self._pv_skip = None
        self._vsc = None
        self._geo_last = None
        for cache in (self._dlist, self._adlist, self._lmlist):
            for lid, *_k in cache.values():
                try:
                    GL.glDeleteLists(lid, 1)
                except Exception:
                    pass
            cache.clear()

    def _domain_filter(self, doms):
        app = self.app
        if getattr(app, "domain_solo", False):
            sel = set(id(o) for o in (app.selected or []))
            if sel:
                return [o for o in doms if id(o) in sel]
        hidden = getattr(app, "domain_kinds_hidden", None) or ()
        if hidden:
            try:
                import wr_domtype as DT
                doms = [o for o in doms if DT.kind_of(o.name) not in hidden]
            except Exception:
                pass
        sl = getattr(app, "domain_slice", None)
        if sl:
            lo_y, hi_y = sl
            out = []
            for o in doms:
                lo, _hi = self._bbox_cached(o)
                if lo is None:
                    continue
                y0 = lo[1]
                y1 = y0 + _script_height(o.script)
                if y1 >= lo_y and y0 <= hi_y:
                    out.append(o)
            doms = out
        return doms

    def _domain_flash(self, o):
        tl = getattr(self.app, "_unlock_timeline", None)
        if tl is None:
            return 0.0
        try:
            return tl.flash_for(getattr(o, "name", ""))
        except Exception:
            return 0.0

    def _domain_batch(self, doms, selset):
        qv, qc, lv, lc = [], [], [], []
        edges_only = bool(getattr(self.app, "domain_edges_only", False))
        slow = []
        for o in doms:
            if id(o) in selset or (getattr(o, "helper", False)
                                   and not o.is_domain):
                slow.append(o)
                continue
            corners = [(v[0], v[2]) for v in o.verts[:4]]
            if len(corners) < 4:
                continue
            lo, _hi = self._bbox_cached(o)
            if lo is None:
                continue
            y0 = lo[1]
            y1 = y0 + _script_height(o.script)
            col = _domain_colour(o, self._domain_flash(o), self.app.doc)
            fill = (col[0], col[1], col[2],
                    0.0 if edges_only else 0.22)
            edge = (col[0], col[1], col[2], 0.95)
            for (ax, az), (bx, bz) in zip(corners, corners[1:] + corners[:1]):
                qv.extend((ax, y0, az, bx, y0, bz, bx, y1, bz, ax, y1, az))
                qc.extend(fill * 4)
            qv.extend((corners[0][0], y1, corners[0][1],
                       corners[1][0], y1, corners[1][1],
                       corners[2][0], y1, corners[2][1],
                       corners[3][0], y1, corners[3][1]))
            qc.extend(fill * 4)
            for yy in (y0, y1):
                for (ax, az), (bx, bz) in zip(corners,
                                              corners[1:] + corners[:1]):
                    lv.extend((ax, yy, az, bx, yy, bz))
                    lc.extend(edge * 2)
        if not edges_only:
            self._rgba_array_gl(GL.GL_QUADS, qv, qc)
        self._rgba_array_gl(GL.GL_LINES, lv, lc)
        for o in slow:
            self._domain_gl(o, selected=(id(o) in selset))

    def _fog_volumes(self):
        doc = self.app.doc
        if doc is None:
            return []
        key = id(doc)
        if getattr(self, "_fogv_key", None) == key:
            return self._fogv
        vols = []
        try:
            import wr_liquid
            vols = wr_liquid.fog_volumes(doc)
        except Exception:
            vols = []
        self._fogv_key = key
        self._fogv = vols
        return vols

    def _fog_batch(self, vols):
        qv, qc, lv, lc = [], [], [], []
        for vol in vols:
            am = vol["mesh"]
            if not am.verts or not am.faces:
                continue
            r, g, b = vol["rgb"]
            a = float(vol.get("alpha", 1.0))
            y1, y0 = vol["top_y"], vol["floor_y"]
            top = (r, g, b, 0.30 * a)
            bot = (r, g, b, 0.10 * a)
            edge = (r, g, b, 0.85)
            for f in am.faces:
                try:
                    a, bb, c = (am.verts[f[0]], am.verts[f[1]], am.verts[f[2]])
                except (IndexError, TypeError):
                    continue
                for yy, col in ((y1, top), (y0, bot)):
                    qv.extend((a[0], yy, a[2], bb[0], yy, bb[2],
                               c[0], yy, c[2], c[0], yy, c[2]))
                    qc.extend(col * 4)
                                                            
            for (px, pz), (nx, nz) in self._boundary_edges(am):
                qv.extend((px, y0, pz, nx, y0, nz, nx, y1, nz, px, y1, pz))
                qc.extend(bot * 2 + top * 2)
                lv.extend((px, y1, pz, nx, y1, nz))
                lc.extend(edge * 2)
        self._rgba_array_gl(GL.GL_QUADS, qv, qc)
        self._rgba_array_gl(GL.GL_LINES, lv, lc)

    @staticmethod
    def _boundary_edges(am):
        seen = {}
        for f in am.faces:
            tri = f[:3]
            for i in range(3):
                a, b = tri[i], tri[(i + 1) % 3]
                k = (a, b) if a < b else (b, a)
                seen[k] = seen.get(k, 0) + 1
        out = []
        for (a, b), n in seen.items():
            if n != 1:
                continue
            try:
                va, vb = am.verts[a], am.verts[b]
            except (IndexError, TypeError):
                continue
            out.append(((va[0], va[2]), (vb[0], vb[2])))
        return out

    def _fog_for_eye(self, vols, eye):
        best = None
        for vol in vols:
            if not (vol["floor_y"] <= eye[1] <= vol["top_y"]):
                continue
            am = vol["mesh"]
            if not self._point_in_footprint(am, eye[0], eye[2]):
                continue
            if best is None or vol["top_y"] > best["top_y"]:
                best = vol
        return best

    @staticmethod
    def _point_in_footprint(am, x, z):
        for f in am.faces:
            try:
                a, b, c = am.verts[f[0]], am.verts[f[1]], am.verts[f[2]]
            except (IndexError, TypeError):
                continue
            d = ((b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2]))
            if abs(d) < 1e-9:
                continue
            w0 = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / d
            w1 = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / d
            w2 = 1.0 - w0 - w1
            if w0 >= -1e-6 and w1 >= -1e-6 and w2 >= -1e-6:
                return True
        return False

    def _fog_apply(self, vol):
        p = vol["params"]
        r, g, b = vol["rgb"]
        a = float(vol.get("alpha", 1.0))
        near_i = max(0.0, min(1.0, float(p.get("nearintensity", 0.0)) * a))
        far_i = max(0.0, min(1.0, float(p.get("farintensity", 0.8)) * a))
        if far_i <= near_i:
            return False
        reach = max(float(p.get("fardist", 8.0)), self._fog_reach(vol))
        span = reach / (far_i - near_i)
        start = -span * near_i
        GL.glFogi(GL.GL_FOG_MODE, GL.GL_LINEAR)
        GL.glFogfv(GL.GL_FOG_COLOR, (r, g, b, 1.0))
        GL.glFogf(GL.GL_FOG_START, start)
        GL.glFogf(GL.GL_FOG_END, start + span)
        GL.glEnable(GL.GL_FOG)
        return True

    @staticmethod
    def _fog_reach(vol):
        vs = vol["mesh"].verts
        if not vs:
            return 0.0
        xs = [v[0] for v in vs]
        zs = [v[2] for v in vs]
        dx = max(xs) - min(xs)
        dz = max(zs) - min(zs)
        return math.hypot(dx, dz)

    def _motion_path_gl(self):
        preview_gl(self.app)
        maker_gl(self.app)
        piv = getattr(self.app, "motion_pivot", None)
        if piv is not None:
            s = max(2.0, self.cam.dist * 0.012)
            GL.glDisable(GL.GL_DEPTH_TEST)
            GL.glLineWidth(2.0)
            cv = []
            for k in range(3):
                a = list(piv)
                b = list(piv)
                a[k] -= s
                b[k] += s
                cv.extend(a)
                cv.extend(b)
            self._rgba_array_gl(GL.GL_LINES, cv, [0.2, 0.9, 1.0, 1.0] * 6)
            GL.glPointSize(8.0)
            self._rgba_array_gl(GL.GL_POINTS, list(piv), [0.2, 0.9, 1.0, 1.0])
            GL.glPointSize(1.0)
            GL.glLineWidth(1.0)
            GL.glEnable(GL.GL_DEPTH_TEST)
        mp = getattr(self.app, "motion_path", None)
        if not mp or len(mp) < 2:
            return
        hot = getattr(self.app, "motion_path_frame", None)
        c = _hex_rgb(THEME["accent"])
        line = (c[0], c[1], c[2], 0.95)
        keyc = (1.0, 1.0, 1.0, 1.0)
        lv, lc = [], []
        prev = None
        for _f, v in mp:
            if prev is not None:
                lv.extend(prev)
                lv.extend(v)
                lc.extend(line * 2)
            prev = v
        GL.glDisable(GL.GL_DEPTH_TEST)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        GL.glLineWidth(2.2)
        self._rgba_array_gl(GL.GL_LINES, lv, lc)
        keys = getattr(self.app, "motion_path_keys", None) or []
        if keys:
            pv, pc = [], []
            for v in keys:
                pv.extend(v)
                pc.extend(keyc)
            GL.glPointSize(7.0)
            self._rgba_array_gl(GL.GL_POINTS, pv, pc)
        if hot is not None:
            best = min(mp, key=lambda t: abs(t[0] - hot))[1]
            GL.glPointSize(11.0)
            self._rgba_array_gl(GL.GL_POINTS, list(best),
                                [1.0, 0.35, 0.15, 1.0])
        GL.glPointSize(1.0)
        GL.glLineWidth(1.0)
        GL.glDisable(GL.GL_BLEND)
        GL.glEnable(GL.GL_DEPTH_TEST)

    def _trampoline_gl(self):
        doc = self.app.doc
        if doc is None:
            return
        try:
            import wr_runtime as RT
            rows = RT.trampolines(doc)
        except Exception:
            return
        if not rows:
            return
        col = _hex_rgb(THEME.get("dom_act") or "#ffa23a")
        bad = _hex_rgb(THEME.get("warn") or THEME.get("danger") or "#ff5a5a")
        selset = set(id(o) for o in (self.app.selected or []))
        selacts = set(o.inst_name for o in (self.app.selected or [])
                      if isinstance(o, core.EdActorMesh))
        GL.glDisable(GL.GL_LIGHTING)
        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glDepthFunc(GL.GL_LEQUAL)
        for sn, params, apex, tgt in rows:
            hot = (id(sn) in selset or sn.name in selacts
                   or (tgt is not None and (id(tgt) in selset or tgt.name in selacts)))
            if params.get("kind") == "katapult" and tgt is None:
                continue
            try:
                start = RT.throw_start(doc, sn)
                sol = RT.launch_solution(
                    start, apex,
                    target_pos=(tgt.pos if tgt is not None else None),
                    speedxz=params["speedxz"], facing=RT.pad_facing(sn))
                pts = RT.launch_path(start, sol, 28 if hot else 16)
                top = RT.apex_point(start, sol)
            except Exception:
                continue
            c = _hex_rgb(THEME["accent"]) if hot else (
                bad if not sol["solved"] else col)
            GL.glColor3f(*c)
            GL.glLineWidth(3.0 if hot else 2.0)
            GL.glBegin(GL.GL_LINE_STRIP)
            for q in pts:
                GL.glVertex3f(*q)
            GL.glEnd()

            h = max(1.0, apex * 0.12)
            GL.glBegin(GL.GL_LINE_LOOP)
            for k in range(12):
                a = k * math.pi / 6.0
                GL.glVertex3f(top[0] + math.cos(a) * h, top[1],
                              top[2] + math.sin(a) * h)
            GL.glEnd()
            if len(pts) > 2:
                ax, ay, az = pts[1]
                bx, by, bz = pts[2]
                dx, dy, dz = bx - ax, by - ay, bz - az
                L = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
                dx, dy, dz = dx / L, dy / L, dz / L
                px, pz = -dz, dx
                GL.glBegin(GL.GL_LINES)
                for sgn in (1.0, -1.0):
                    GL.glVertex3f(bx, by, bz)
                    GL.glVertex3f(bx - dx * h + px * h * 0.6 * sgn,
                                  by - dy * h,
                                  bz - dz * h + pz * h * 0.6 * sgn)
                GL.glEnd()

            lx, ly, lz = pts[-1]
            GL.glBegin(GL.GL_LINES)
            GL.glVertex3f(lx - h, ly, lz)
            GL.glVertex3f(lx + h, ly, lz)
            GL.glVertex3f(lx, ly, lz - h)
            GL.glVertex3f(lx, ly, lz + h)
            GL.glEnd()
            if params["randshift"]:
                r = float(params["randshift"])
                GL.glBegin(GL.GL_LINE_LOOP)
                for k in range(16):
                    a = k * math.pi / 8.0
                    GL.glVertex3f(lx + math.cos(a) * r, ly,
                                  lz + math.sin(a) * r)
                GL.glEnd()

            if tgt is not None and not sol["solved"]:
                GL.glLineWidth(1.0)
                GL.glEnable(GL.GL_LINE_STIPPLE)
                GL.glLineStipple(2, 0x3333)
                GL.glBegin(GL.GL_LINES)
                GL.glVertex3f(*start)
                GL.glVertex3f(tgt.pos[0], tgt.pos[1], tgt.pos[2])
                GL.glEnd()
                GL.glDisable(GL.GL_LINE_STIPPLE)
        GL.glLineWidth(1.0)
        GL.glDepthFunc(GL.GL_LESS)
        self._gstate_reset()

    def _camera_gizmos(self):
        doc = self.app.doc
        if doc is None:
            return []
        key = (id(doc), getattr(self.app, "_cine_frame", None))
        if getattr(self, "_camgiz_key", None) == key:
            return self._camgiz
        out = []
        try:
            path = self.app._camera_path()
            cins = self.app._cinematics()
        except Exception:
            path, cins = None, []
        if path:
            live = getattr(self.app, "_cine", None)
            frame = getattr(self.app, "_cine_frame", None)
            for c in cins:
                f = frame if (live is not None and live.name == c.name
                              and frame is not None) else c.start
                got = path.sample(f)
                if got:
                    out.append((c.name, got[0], got[1], True))
            if not cins:
                got = path.sample(path.frame_range()[0])
                if got:
                    out.append(("(camera path)", got[0], got[1], True))
        self._camgiz_key = key
        self._camgiz = out
        return out

    def _camera_path_gl(self):
        try:
            path = self.app._camera_path()
        except Exception:
            path = None
        if not path or not path.eye:
            return
        c = _hex_rgb(THEME.get("camera", "#66e0ff"))
                                                                         
                                                                         
                                    
        col = (c[0], c[1], c[2], 0.95)
        dim = (c[0] * 0.5, c[1] * 0.5, c[2] * 0.5, 0.75)
        sight = (c[0] * 0.8, c[1] * 0.8, c[2] * 0.8, 0.45)
        lv, lc = [], []
        prev = None
        for _f, v in path.eye:
            if prev is not None:
                lv.extend(prev)
                lv.extend(v)
                lc.extend(col * 2)
            prev = v
        prev = None
        for _f, v in path.target:
            if prev is not None:
                lv.extend(prev)
                lv.extend(v)
                lc.extend(dim * 2)
            prev = v
        n = min(len(path.eye), len(path.target))
        step = max(1, n // 16)
        for i in range(0, n, step):
            lv.extend(path.eye[i][1])
            lv.extend(path.target[i][1])
            lc.extend(sight * 2)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        GL.glLineWidth(1.6)
        self._rgba_array_gl(GL.GL_LINES, lv, lc)
        pv, pc = [], []
        for _f, v in path.eye:
            pv.extend(v)
            pc.extend(col)
        GL.glPointSize(4.0)
        self._rgba_array_gl(GL.GL_POINTS, pv, pc)
        GL.glDisable(GL.GL_BLEND)
        GL.glPointSize(1.0)
        GL.glLineWidth(1.0)

    def _camera_gizmo_gl(self, name, eye, target, selected=False):
        ex, ey, ez = eye
        px = float(getattr(self.app, "camera_gizmo_px", CAMERA_GIZMO_PX))
        base = self._gizmo_len(ex, ey, ez, pixels=px)
        if base is None:
            return
        cap = float(getattr(self.app, "camera_gizmo_max",
                            CAMERA_GIZMO_MAX_WORLD))
        if cap > 0.0:
            base = min(base, cap)
        L = base * (1.35 if selected else 1.0)
        fx, fy, fz = (target[0] - ex, target[1] - ey, target[2] - ez)
        fl = math.sqrt(fx * fx + fy * fy + fz * fz)
        if fl < 1e-6:
            fx, fy, fz = 0.0, 0.0, 1.0
        else:
            fx, fy, fz = fx / fl, fy / fl, fz / fl
        rx, ry, rz = fz, 0.0, -fx
        rl = math.sqrt(rx * rx + ry * ry + rz * rz)
        if rl < 1e-6:
            rx, ry, rz = 1.0, 0.0, 0.0
        else:
            rx, ry, rz = rx / rl, ry / rl, rz / rl
        ux = ry * fz - rz * fy
        uy = rz * fx - rx * fz
        uz = rx * fy - ry * fx

        def P(a, b, c):
            return (ex + rx * a + ux * b + fx * c,
                    ey + ry * a + uy * b + fy * c,
                    ez + rz * a + uz * b + fz * c)

        col = (_hex_rgb(THEME["accent"]) if selected
               else _hex_rgb(THEME.get("camera", "#66e0ff")))
        GL.glColor3f(*col)
        GL.glLineWidth(2.4 if selected else 1.8)
        if selected:
            GL.glDisable(GL.GL_DEPTH_TEST)
        else:
            GL.glEnable(GL.GL_DEPTH_TEST)

        w, h, d = L * 0.55, L * 0.40, L * 0.75
        body = [P(-w, -h, -d), P(w, -h, -d), P(w, h, -d), P(-w, h, -d),
                P(-w, -h, 0.0), P(w, -h, 0.0), P(w, h, 0.0), P(-w, h, 0.0)]
        GL.glBegin(GL.GL_LINES)
        for a, b in ((0, 1), (1, 2), (2, 3), (3, 0),
                     (4, 5), (5, 6), (6, 7), (7, 4),
                     (0, 4), (1, 5), (2, 6), (3, 7)):
            GL.glVertex3f(*body[a])
            GL.glVertex3f(*body[b])
                                                   
        fw, fh, fd = L * 1.05, L * 0.78, L * 1.7
        cone = [P(-fw, -fh, fd), P(fw, -fh, fd), P(fw, fh, fd), P(-fw, fh, fd)]
        apex = P(0.0, 0.0, 0.0)
        for c in cone:
            GL.glVertex3f(*apex)
            GL.glVertex3f(*c)
        for i in range(4):
            GL.glVertex3f(*cone[i])
            GL.glVertex3f(*cone[(i + 1) % 4])
                                                      
        GL.glVertex3f(*P(0.0, h, -d * 0.5))
        GL.glVertex3f(*P(0.0, h * 2.2, -d * 0.5))
        GL.glEnd()
        GL.glPointSize(5.0 if selected else 3.5)
        GL.glBegin(GL.GL_POINTS)
        GL.glVertex3f(ex, ey, ez)
        GL.glEnd()
        GL.glPointSize(1.0)
        GL.glLineWidth(1.0)
        GL.glEnable(GL.GL_DEPTH_TEST)

    def _rgba_array_gl(self, mode, verts, colors):
        if not verts:
            return
        v, c = _f32(verts), _f32(colors)
        if v is None:
            return
        GL.glEnableClientState(GL.GL_VERTEX_ARRAY)
        GL.glEnableClientState(GL.GL_COLOR_ARRAY)
        GL.glVertexPointer(3, GL.GL_FLOAT, 0, v)
        GL.glColorPointer(4, GL.GL_FLOAT, 0, c)
        GL.glDrawArrays(mode, 0, len(verts) // 3)
        GL.glDisableClientState(GL.GL_COLOR_ARRAY)
        GL.glDisableClientState(GL.GL_VERTEX_ARRAY)

    def _domain_gl(self, o, selected=False):
        if getattr(o, "helper", False) and not o.is_domain:
            self._helper_gl(o, selected)
            return
        h = _script_height(o.script)
        lo, hi = o.bbox()
        y0 = lo[1]
        y1 = y0 + h
        col = (_hex_rgb(THEME["accent"]) if selected
               else _domain_colour(o, self._domain_flash(o), self.app.doc))
        rim = _dom_rim(o)
        if not rim:
            return
        at = [(v[0], v[2]) for v in o.verts]
        GL.glColor4f(col[0], col[1], col[2], 0.22)
        GL.glBegin(GL.GL_QUADS)
        for a, b in rim:
            (ax, az), (bx, bz) = at[a], at[b]
            GL.glVertex3f(ax, y0, az); GL.glVertex3f(bx, y0, bz)
            GL.glVertex3f(bx, y1, bz); GL.glVertex3f(ax, y1, az)
        GL.glEnd()
        GL.glBegin(GL.GL_TRIANGLES)
        for f in o.faces or ():
            for i in f[:3]:
                GL.glVertex3f(at[i][0], y1, at[i][1])
        GL.glEnd()
        GL.glColor4f(col[0], col[1], col[2], 0.95)
        GL.glBegin(GL.GL_LINES)
        for yy in (y0, y1):
            for a, b in rim:
                GL.glVertex3f(at[a][0], yy, at[a][1])
                GL.glVertex3f(at[b][0], yy, at[b][1])
        GL.glEnd()

    def _helper_gl(self, o, selected=False):
        col = (_hex_rgb(THEME["accent"]) if selected
               else _hex_rgb(THEME["helper"]))
        if not o.faces or not o.verts:
            if len(o.verts) >= 2:
                GL.glColor4f(col[0], col[1], col[2], 0.9)
                GL.glLineWidth(2.0 if selected else 1.0)
                GL.glBegin(GL.GL_LINE_STRIP)
                for v in o.verts:
                    GL.glVertex3f(*v)
                GL.glEnd()
            return
        nv = len(o.verts)
        GL.glColor4f(col[0], col[1], col[2], 0.30 if selected else 0.16)
        GL.glBegin(GL.GL_TRIANGLES)
        for f in o.faces:
            for vi in (f[0], f[1], f[2]):
                if 0 <= vi < nv:
                    GL.glVertex3f(*o.verts[vi])
        GL.glEnd()
        GL.glColor4f(col[0], col[1], col[2], 0.85 if selected else 0.5)
        GL.glLineWidth(2.0 if selected else 1.0)
        GL.glBegin(GL.GL_LINES)
        for f in o.faces:
            for i0, i1 in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
                if 0 <= i0 < nv and 0 <= i1 < nv:
                    GL.glVertex3f(*o.verts[i0]); GL.glVertex3f(*o.verts[i1])
        GL.glEnd()
        GL.glLineWidth(1.0)

    def _snia_gl(self, s, selected=False):
        x, y, z = s.pos
        base = self._gizmo_len(x, y, z)
        if base is None:
            return
        fs, fc, lw = self._gizmo_style(selected)
        L = base * fs
        if selected:
            col = _hex_rgb(THEME["accent"])
        else:
            c = _hex_rgb(THEME["snia"])
            col = (c[0] * fc, c[1] * fc, c[2] * fc)
        if selected:
            GL.glDisable(GL.GL_DEPTH_TEST)
        GL.glColor3f(*col)
        GL.glLineWidth(lw)
        GL.glBegin(GL.GL_LINES)
        GL.glVertex3f(x - L, y, z); GL.glVertex3f(x + L, y, z)
        GL.glVertex3f(x, y - L, z); GL.glVertex3f(x, y + L, z)
        GL.glVertex3f(x, y, z - L); GL.glVertex3f(x, y, z + L)
        GL.glEnd()
        GL.glPointSize(5.0 if selected else 3.5)
        GL.glBegin(GL.GL_POINTS)
        GL.glVertex3f(x, y, z)
        GL.glEnd()
        GL.glPointSize(1.0)

        sc = float(getattr(s, "scale", 1.0) or 1.0)
        if abs(sc - 1.0) > 1e-3 or selected:
            rad = max(0.05, sc)
            GL.glLineWidth(max(1.0, lw * 0.8))
            for plane in ((0, 2), (0, 1)) if selected else ((0, 2),):
                GL.glBegin(GL.GL_LINE_LOOP)
                for i in range(24):
                    a = i * math.pi / 12.0
                    dx = math.cos(a) * rad
                    dy = math.sin(a) * rad
                    if plane == (0, 2):
                        GL.glVertex3f(x + dx, y, z + dy)
                    else:
                        GL.glVertex3f(x + dx, y + dy, z)
                GL.glEnd()

        if getattr(self.app, "show_snia_facing", True):
            fx, fy, fz = core.snia_forward(s)
            AL = L * 2.1
            hx, hy, hz = x + fx * AL, y + fy * AL, z + fz * AL
            spawn = (s.name or "").lower().startswith("start_pos")
            if selected:
                GL.glColor3f(*_hex_rgb(THEME["accent"]))
            elif spawn:
                GL.glColor3f(0.45, 1.0, 0.55)
            else:
                GL.glColor3f(col[0] * 0.85, col[1] * 0.85, col[2] * 0.55)
            GL.glLineWidth(lw + (1.2 if spawn or selected else 0.4))
            GL.glBegin(GL.GL_LINES)
            GL.glVertex3f(x, y, z); GL.glVertex3f(hx, hy, hz)
            GL.glEnd()
            ux, uy, uz = 0.0, 1.0, 0.0
            rx = fy * uz - fz * uy
            ry = fz * ux - fx * uz
            rz = fx * uy - fy * ux
            rl = math.sqrt(rx * rx + ry * ry + rz * rz)
            if rl > 1e-6:
                rx, ry, rz = rx / rl, ry / rl, rz / rl
                bx, by, bz = hx - fx * L * 0.8, hy - fy * L * 0.8, hz - fz * L * 0.8
                GL.glBegin(GL.GL_LINES)
                GL.glVertex3f(hx, hy, hz)
                GL.glVertex3f(bx + rx * L * 0.45, by + ry * L * 0.45, bz + rz * L * 0.45)
                GL.glVertex3f(hx, hy, hz)
                GL.glVertex3f(bx - rx * L * 0.45, by - ry * L * 0.45, bz - rz * L * 0.45)
                GL.glEnd()

        GL.glLineWidth(1.0)
        GL.glEnable(GL.GL_DEPTH_TEST)

    def _screen_ray(self, sx, sy):
        w = max(1, self.winfo_width()); h = max(1, self.winfo_height())
        nx = (2.0 * sx / w) - 1.0
        ny = 1.0 - (2.0 * sy / h)
        aspect = w / float(h)
        t = math.tan(math.radians(self.cam.fov) / 2.0)
        ex, ey, ez = self.cam.eye()
        fx, fy, fz = self.cam.focus
        fwd = _norm((fx - ex, fy - ey, fz - ez))
        right = _norm(_cross(fwd, (0, 1, 0)))
        up = _cross(right, fwd)
        dx = nx * t * aspect
        dy = ny * t
        d = _norm((fwd[0] + dx * right[0] + dy * up[0],
                   fwd[1] + dx * right[1] + dy * up[1],
                   fwd[2] + dx * right[2] + dy * up[2]))
        return (ex, ey, ez), d

    def _ground_hit(self, sx, sy, plane_y):
        (ox, oy, oz), (dx, dy, dz) = self._screen_ray(sx, sy)
        if abs(dy) < 1e-6:
            return None
        tt = (plane_y - oy) / dy
        if tt < 0:
            return None
        return (ox + dx * tt, plane_y, oz + dz * tt)

    def _view_plane_hit(self, sx, sy, point, normal):
        (ox, oy, oz), d = self._screen_ray(sx, sy)
        den = d[0] * normal[0] + d[1] * normal[1] + d[2] * normal[2]
        if abs(den) < 1e-9:
            return None
        num = ((point[0] - ox) * normal[0] + (point[1] - oy) * normal[1]
               + (point[2] - oz) * normal[2])
        t = num / den
        if t < 0:
            return None
        return (ox + d[0] * t, oy + d[1] * t, oz + d[2] * t)

    def _drag_hit(self, sx, sy):
        hit = self._ground_hit(sx, sy, self._xf_plane_y)
        if hit is not None:
            return hit
        n = getattr(self, "_xf_view_normal", None)
        p = getattr(self, "_xf_pivot", None)
        if n is None or p is None:
            return None
        return self._view_plane_hit(sx, sy, p, n)

    def _xform_begin(self, sel, sx, sy):
        if any(isinstance(e, core.EdNode) for e in self.app.selected_entities()):
            ents = [e for e in self.app.with_node_parts(self.app.selected_entities()) if not isinstance(e, core.EdNode)]
            self.app.set_selection(ents)
            if not ents:
                return
            sel = ents[-1]
        self.app.push_undo("transform")
        self._xf_prev_dirty = getattr(self.app.doc, "geometry_dirty", False)
        if any(isinstance(t, core.EdObject)
               for t in self.app.selected_entities()):
            self.app.doc.mark_geometry_dirty()
        self._xf_targets = self.app.selected_entities()
        if sel not in self._xf_targets:
            self._xf_targets = [sel]
        c = _entity_center(sel)
        self._xf_plane_y = c[1]
        _, vd = self._screen_ray(sx, sy)
        self._xf_view_normal = vd
        self._xf_pivot = (c[0], c[1], c[2])
        hit = self._ground_hit(sx, sy, self._xf_plane_y)
        if hit is None:
            hit = self._view_plane_hit(sx, sy, self._xf_pivot, vd)
        self._xf_start_hit = hit or (c[0], c[1], c[2])
        self._xf_state = []
        for t in self._xf_targets:
            if isinstance(t, core.EdObject):
                lo, hi = t.bbox()
                self._xf_state.append({
                    "center": _entity_center(t),
                    "size": (hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]),
                    "axes": wr_ownaxes.raw(t),
                    "verts": list(t.verts)})
            elif isinstance(t, core.EdActorMesh):
                self._xf_state.append({"center": _entity_center(t),
                                       "verts": list(t.verts or []),
                                       "pos": _entity_center(t), "scale": 1.0, "rot": ()})
            else:
                self._xf_state.append({"center": _entity_center(t),
                                       "pos": tuple(t.pos),
                                       "scale": getattr(t, "scale", 1.0),
                                       "rot": tuple(getattr(t, "rot", ())
                                                    or ())})
        cs = [st["center"] for st in self._xf_state] or [c]
        self._xf_pivot = (sum(p[0] for p in cs) / len(cs),
                          sum(p[1] for p in cs) / len(cs),
                          sum(p[2] for p in cs) / len(cs))
        self._rot_angle = 0.0
        self._xf_group = self._scale_group()

    def _scale_group(self):
        if len(self._xf_targets) < 2 or getattr(self.app, "tool", "") != "scale":
            return None
        import wr_xform as X
        tg = X.collect(self.app)
        return X.prepared(tg) if len(tg.items) > 1 and tg._whole() else None

    def _scale_together(self, tg, mode, factor, snap, reach):
        import wr_xform as X
        import wr_editmode as EM
        axes = {"x": (0,), "y": (1,), "z": (2,), "xz": (0, 2)}.get(mode, (None,))
        frame = tg.frame()
        size = max(EM._size_along(dict(targets=tg, frame=frame), k) for k in axes)
        f = GF.scale_steps(size, factor, snap, reach)
        pivot = tg.pivot("scale")
        for k in axes:
            tg.apply("scale", pivot, f, axis=k, frame=frame)
            if len(axes) > 1:
                tg = X.prepared(X.Targets([dict(i) for i in tg.items], self.app))
        self.drop_object_lists(tg._whole())

    def _xf_off(self):
        rest = pose_snap(self.app, self._xf_targets, "move")
        return GF.into(self.app, rest[0]) if rest is not None else (0.0, 0.0, 0.0)

    def _xform_cancel(self):
        try:
            if getattr(self.app, "_undo", None):
                self.app._undo.pop()
        except Exception:
            pass
        try:
            self.app.doc.geometry_dirty = getattr(self, "_xf_prev_dirty", False)
        except Exception:
            pass
        self._xf_targets = []
        self._xf_state = []

    def _xform_update(self, sx, sy, ddx, ddy):
        tool = self.app.tool
        axis = getattr(self.app, "axis_mode", "xz")
        snap = float(getattr(self.app, "snap", 0.0) or 0.0)
        if tool == "move":
            if axis == "y":
                st0 = self._xf_state[0] if self._xf_state else {}
                piv = st0.get("center") or self.cam.focus
                if st0.get("verts"):
                    vs = st0["verts"]
                    piv = (sum(v[0] for v in vs) / len(vs), min(v[1] for v in vs), sum(v[2] for v in vs) / len(vs))
                ex = self.cam.eye()
                ref = max(1e-3, math.sqrt(sum((piv[k] - ex[k]) ** 2 for k in range(3))) * 0.1)
                p0 = self._project(*piv)
                p1 = self._project(piv[0], piv[1] + ref, piv[2])
                if p0 and p1 and abs(p1[1] - p0[1]) > 1e-3:
                    wdy = (sy - self._down[1]) / (p1[1] - p0[1]) * ref
                else:
                    wdy = (self._down[1] - sy) * self.cam.dist * 0.0025
                if getattr(self, "_shift_held", False):
                    wdy *= 0.1
                if snap > 0:
                    wdy = GF.whole(wdy, snap, self._xf_off()[1])
                for t, st in zip(self._xf_targets, self._xf_state):
                    if isinstance(t, core.EdObject):
                        t.verts = [(x, y + wdy, z) for (x, y, z) in st["verts"]]
                    elif isinstance(t, core.EdActorMesh):
                        t.verts = [(x, y + wdy, z) for (x, y, z) in st["verts"]]
                        self.drop_object_lists([t])
                    else:
                        p = st["center"]
                        t.pos = (p[0], p[1] + wdy, p[2])
                return
            hit = self._drag_hit(sx, sy)
            if hit is None:
                return
            wdx = hit[0] - self._xf_start_hit[0]
            wdz = hit[2] - self._xf_start_hit[2]
            if snap > 0:
                wdx, _y, wdz = GF.whole_steps(self.app, (wdx, 0.0, wdz), snap, (0, 2), self._xf_off())
            for t, st in zip(self._xf_targets, self._xf_state):
                if isinstance(t, core.EdObject):
                    base = st["verts"]
                    t.verts = [(x + wdx, y, z + wdz) for (x, y, z) in base]
                elif isinstance(t, core.EdActorMesh):
                    t.verts = [(x + wdx, y, z + wdz) for (x, y, z) in st["verts"]]
                    self.drop_object_lists([t])
                else:
                    p = st["center"]
                    t.pos = (p[0] + wdx, p[1], p[2] + wdz)
        elif tool == "scale" and all(isinstance(t, core.EdLight)
                                     for t in self._xf_targets):
            return
        elif tool == "scale":
            total_dy = (self._down[1] - sy)
            total_dx = (sx - self._down[0])
            drive = total_dy if abs(total_dy) >= abs(total_dx) else total_dx
            factor = max(0.05, 1.0 + drive * 0.01)
            from wr_editmode import px_size
            reach = drive * px_size(self, self._xf_pivot)
            mode = getattr(self.app, "scale_axis", "all")
            fx = fy = fz = 1.0
            if mode == "all":
                fx = fy = fz = factor
            elif mode == "x":
                fx = factor
            elif mode == "y":
                fy = factor
            elif mode == "z":
                fz = factor
            elif mode == "xz":
                fx = fz = factor
            if getattr(self, "_xf_group", None):
                self._scale_together(self._xf_group, mode, factor, snap, reach)
                return
            on = getattr(self.app, "own_axes_on", True)
            for t, st in zip(self._xf_targets, self._xf_state):
                if isinstance(t, core.EdObject):
                    cx, cy, cz = st["center"]
                    sx0, sy0, sz0 = st.get("size", (0.0, 0.0, 0.0))
                    own = wr_ownaxes.axes(t) if on and mode != "all" else None
                    if own:
                        sx0, sy0, sz0 = wr_ownaxes.sizes(st["verts"], own)
                    gx, gy, gz = fx, fy, fz
                    if snap > 0:
                        if mode in ("all", "xz"):
                            ref = max(sx0, sz0, sy0 if mode == "all" else 0.0)
                            k = GF.scale_steps(ref, factor, snap, reach)
                            gx = k if fx != 1.0 else 1.0
                            gy = k if fy != 1.0 else 1.0
                            gz = k if fz != 1.0 else 1.0
                        else:
                            gx = GF.scale_steps(sx0, fx, snap, reach) if mode == "x" else 1.0
                            gy = GF.scale_steps(sy0, fy, snap, reach) if mode == "y" else 1.0
                            gz = GF.scale_steps(sz0, fz, snap, reach) if mode == "z" else 1.0
                    t.verts = [wr_ownaxes.point(v, (cx, cy, cz), (gx, gy, gz), own) for v in st["verts"]]
                elif hasattr(t, "scale"):
                    v = st["scale"] * factor
                    if snap > 0:
                        step = snap if snap < 1.0 else 1.0 / max(1.0, snap)
                        v = round(v / step) * step
                    t.scale = max(0.01, round(v, 6))
        elif tool == "rotate":
            total_dx = sx - self._down[0]
            total_dy = sy - self._down[1]
            drag = total_dx if abs(total_dx) >= abs(total_dy) else -total_dy
            ang = math.radians(drag * 0.5)
            step = float(getattr(self.app, "rot_snap", 0.0) or 0.0)
            if step > 0.0:
                inc = math.radians(step)
                ang = round(ang / inc) * inc
            self._rot_angle = math.degrees(ang)
            ca, sa = math.cos(ang), math.sin(ang)
            rax = getattr(self.app, "rot_axis", "y")
            spot = wr_hinge.spot_now(self.app, wr_hinge.turn_meshes(self.app))
            rax = rax if rax in ("x", "y", "z") else spot[1] if spot and spot[1] else "y"
            for t, st in zip(self._xf_targets, self._xf_state):
                cx, cy, cz = st["center"]
                piv = spot[0] if spot else (self._xf_pivot if len(self._xf_targets) > 1
                                            else (cx, cy, cz))
                if isinstance(t, core.EdObject):
                    t.verts = [_rot_point(v, piv, rax, ca, sa)
                               for v in st["verts"]]
                    t.own_axes = wr_ownaxes.turned(
                        st["axes"], lambda d: _rot_point(d, (0.0, 0.0, 0.0), rax, ca, sa))
                elif isinstance(t, core.EdSnia):
                    t.pos = _rot_point(st.get("pos", t.pos), piv, rax, ca, sa)
                    if st.get("rot"):
                        t.rot = _rot_basis(st["rot"], rax, ca, sa)
                elif isinstance(t, core.EdLight):
                    t.pos = _rot_point(st.get("pos", t.pos), piv, rax, ca, sa)

    def pick(self, sx, sy):
        if self.use_gl:
            self._pick_request = (sx, sy)
            self.request_redraw()
        else:
            self._pick_2d(sx, sy)

    def _project(self, wx, wy, wz):
        w = max(1, self.winfo_width())
        h = max(1, self.winfo_height())
        ex, ey, ez = self.cam.eye()
        fx, fy, fz = self.cam.focus
        fwd = _norm((fx - ex, fy - ey, fz - ez))
        right = _norm(_cross(fwd, (0, 1, 0)))
        up = _cross(right, fwd)
        r = (wx - ex, wy - ey, wz - ez)
        cz = _dot(r, fwd)
        if cz <= 1e-4:
            return None
        cx, cy = _dot(r, right), _dot(r, up)
        t = math.tan(math.radians(self.cam.fov) / 2.0)
        aspect = w / float(h)
        return (((cx / cz) / (t * aspect) + 1.0) * 0.5 * w,
                (1.0 - (cy / cz) / t) * 0.5 * h)


    VERT_PICK_RADIUS = 9

    def _vert_screen(self, o):
        stamp = (id(o), id(o.verts), len(o.verts), self._cam_stamp(),
                 self.winfo_width(), self.winfo_height(),
                 o.verts[0] if o.verts else None,
                 o.verts[-1] if o.verts else None)
        got = getattr(self, "_vsc", None)
        if got is not None and got[0] == stamp:
            return got[1]
        w, h = self.winfo_width(), self.winfo_height()
        out = []
        for i, v in enumerate(o.verts):
            p = self._project(v[0], v[1], v[2])
            if p and -32 <= p[0] <= w + 32 and -32 <= p[1] <= h + 32:
                out.append((i, p[0], p[1]))
        self._vsc = (stamp, out)
        return out

    def _cam_stamp(self):
        c = self.cam
        return (round(c.yaw, 3), round(c.pitch, 3), round(c.dist, 4),
                tuple(round(x, 3) for x in c.focus))

    def _vert_box_select(self, box, add=False):
        o = self._vert_object()
        if o is None:
            return
        x0, y0, x1, y1 = box
        lo_x, hi_x = min(x0, x1), max(x0, x1)
        lo_y, hi_y = min(y0, y1), max(y0, y1)
        hits = set(i for i, px, py in self._vert_screen(o)
                   if lo_x <= px <= hi_x and lo_y <= py <= hi_y)
        if not getattr(self.app, "select_through", False) and o.faces:
            eye = self.cam.eye()
            nv = len(o.verts)
            front = set()
            for fi, f in enumerate(o.faces):
                if max(f[:3]) < nv and self._front_face(o, fi, eye):
                    front.update(f[:3])
            hits &= front
        self.app.vert_set(o, hits, add=add)

    def _box_select(self, box, add=False):
        x0, y0, x1, y1 = box
        lo_x, hi_x = min(x0, x1), max(x0, x1)
        lo_y, hi_y = min(y0, y1), max(y0, y1)
        hits = []
        for ent in self._pickables(respect_filter=True):
            c = _entity_center(ent)
            p = self._project(c[0], c[1], c[2])
            if p and lo_x <= p[0] <= hi_x and lo_y <= p[1] <= hi_y:
                hits.append(ent)
        if add:
            keep = list(self.app.selected)
            for h in hits:
                if h not in keep:
                    keep.append(h)
            self.app.set_selection(keep)
            self.app.log("Box-select added %d, %d selected."
                         % (len(hits), len(keep)))
        else:
            self.app.set_selection(hits)
            self.app.log("Box-selected %d item(s)." % len(hits))

    def _pickables(self, respect_filter=False):
        f = (getattr(self.app, "pick_filter", None) or set()
             ) if respect_filter else set(PICK_KINDS)
        items = []
        for o in self.app.doc.objects:
            if self._domlike(o):
                if not self.show_domains or "domains" not in f:
                    continue
            elif "objects" not in f:
                continue
            items.append(o)
        if getattr(self.app, "show_snias", True) and "snias" in f:
            for s in self.app.doc.snias:
                items.append(s)
        if getattr(self.app, "show_lights", True) and "lights" in f:
            for lg in self.app.doc.lights:
                items.append(lg)
        if getattr(self.app, "show_actors", True) and "lptas" in f:
            items += list(self.app.doc.actor_meshes)
        return [e for e in items if shown(e)] if self.app.hidden_count else items


    def _pick_tiers(self):
        got = self._pick_tiers_all()
        if not self.app.hidden_count:
            return got
        return [(k, [e for e in items if shown(e)]) for k, items in got]

    @_held
    def _pick_tiers_all(self):
        doc = self.app.doc
        fx = []
        if getattr(self.app, "show_actors", True):
            eye = self.cam.eye()
            for am in (doc.actor_meshes or ()):
                if getattr(am, "role", None) not in ("fog", "caust"):
                    continue
                if getattr(am, "fx_hidden", False) or not am.verts:
                    continue
                if self._verts_contain(am.verts, eye):
                    continue
                fx.append(am)
        if getattr(self.app, "domain_pick", False) or self._alt_held:
            return [("domain", [o for o in doc.objects if self._domlike(o)] + fx)]

        f = getattr(self.app, "pick_filter", None) or set()
        gizmos = []
        if "snias" in f and getattr(self.app, "show_snias", True):
            gizmos += list(doc.snias)
        if "lights" in f and getattr(self.app, "show_lights", True):
            gizmos += list(doc.lights)

        solid = []
        if "objects" in f:
            solid += [o for o in doc.objects if not self._domlike(o)]
        if "lptas" in f and getattr(self.app, "show_actors", True):
            solid += [am for am in doc.actor_meshes
                      if getattr(am, "role", None) not in ("fog", "caust")
                      and not getattr(am, "fx_hidden", False)
                      and not dn_hides(getattr(self.app, "dn_view", None), am)]

        domains = []
        if "domains" in f and self.show_domains:
            eye = self.cam.eye()
            for o in doc.objects:
                if not self._domlike(o):
                    continue
                if self._domain_contains(o, eye):
                    continue
                domains.append(o)
        if "lptas" in f:
            domains += fx
        return [("gizmo", gizmos), ("solid", solid), ("domain", domains)]

    def _verts_contain(self, verts, p, pad=1.0):
        lo = [min(v[k] for v in verts) - pad for k in range(3)]
        hi = [max(v[k] for v in verts) + pad for k in range(3)]
        return all(lo[k] <= p[k] <= hi[k] for k in range(3))

    def _domain_contains(self, o, p, pad=1.0):
        if not o.verts:
            return False
        lo, hi = o.bbox()
        h = _script_height(o.script)
        y0 = lo[1] - pad
        y1 = lo[1] + h + pad
        return (lo[0] - pad <= p[0] <= hi[0] + pad
                and y0 <= p[1] <= y1
                and lo[2] - pad <= p[2] <= hi[2] + pad)

    def _pick_pass(self, items, sx, sy, gizmo=False):
        if not gizmo:
            items = self._pick_near(items, sx, sy)
        if not items:
            return None
        GL.glDisable(GL.GL_LIGHTING)
        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glDisable(GL.GL_BLEND)
        GL.glDisable(GL.GL_DITHER)
        GL.glDisable(GL.GL_CULL_FACE)
        for _cap in ("GL_MULTISAMPLE", "GL_POLYGON_SMOOTH", "GL_LINE_SMOOTH",
                     "GL_FOG", "GL_ALPHA_TEST"):
            try:
                GL.glDisable(getattr(GL, _cap))
            except Exception:
                pass
        for _unit in (GL.GL_TEXTURE,):
            GL.glMatrixMode(_unit)
            GL.glLoadIdentity()
        GL.glMatrixMode(GL.GL_MODELVIEW)
        GL.glShadeModel(GL.GL_FLAT)
        GL.glEnable(GL.GL_DEPTH_TEST)
        GL.glDepthFunc(GL.GL_LESS)
        GL.glDepthMask(GL.GL_TRUE)
        GL.glColorMask(GL.GL_TRUE, GL.GL_TRUE, GL.GL_TRUE, GL.GL_TRUE)
        GL.glClearColor(0.0, 0.0, 0.0, 1.0)
        GL.glClear(GL.GL_COLOR_BUFFER_BIT | GL.GL_DEPTH_BUFFER_BIT)
        self._setup_projection()
        for idx, it in enumerate(items):
            r, g, b = _id_to_rgb(idx + 1)
            GL.glColor3ub(r, g, b)
            if gizmo:
                self._pick_draw_gizmo(it)
            elif isinstance(it, core.EdActorMesh):
                self._pick_draw_actor(it)
            else:
                self._pick_draw_object(it)
        GL.glFlush()
        GL.glFinish()
        h = max(1, self.winfo_height())
        gl_y = h - sy - 1
        pid = 0
        try:
            GL.glPixelStorei(GL.GL_PACK_ALIGNMENT, 1)
            data = GL.glReadPixels(sx, gl_y, 1, 1, GL.GL_RGB, GL.GL_UNSIGNED_BYTE)
        except Exception:
            data = None
        if data is not None:
            try:
                if isinstance(data, (bytes, bytearray)):
                    r, g, b = data[0], data[1], data[2]
                else:
                    arr = data
                    while (hasattr(arr, "__len__") and len(arr)
                           and hasattr(arr[0], "__len__")):
                        arr = arr[0]
                    r, g, b = int(arr[0]), int(arr[1]), int(arr[2])
                pid = _rgb_to_id(r, g, b)
            except Exception:
                pid = 0
        return items[pid - 1] if 1 <= pid <= len(items) else None

    def _read_pick_id(self, sx, sy):
        GL.glFlush()
        GL.glFinish()
        h = max(1, self.winfo_height())
        gl_y = h - sy - 1
        try:
            GL.glPixelStorei(GL.GL_PACK_ALIGNMENT, 1)
            data = GL.glReadPixels(sx, gl_y, 1, 1, GL.GL_RGB, GL.GL_UNSIGNED_BYTE)
        except Exception:
            return 0
        try:
            if isinstance(data, (bytes, bytearray)):
                r, g, b = data[0], data[1], data[2]
            else:
                arr = data
                while (hasattr(arr, "__len__") and len(arr)
                       and hasattr(arr[0], "__len__")):
                    arr = arr[0]
                r, g, b = int(arr[0]), int(arr[1]), int(arr[2])
            return _rgb_to_id(r, g, b)
        except Exception:
            return 0

    def _face_pick_pass(self, o, sx, sy):
        faces = o.faces or []
        verts = o.verts or []
        if not faces or not verts:
            return None
        GL.glDisable(GL.GL_LIGHTING)
        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glDisable(GL.GL_BLEND)
        GL.glDisable(GL.GL_DITHER)
        GL.glDisable(GL.GL_CULL_FACE)
        GL.glShadeModel(GL.GL_FLAT)
        GL.glEnable(GL.GL_DEPTH_TEST)
        GL.glDepthFunc(GL.GL_LESS)
        GL.glClearColor(0.0, 0.0, 0.0, 1.0)
        GL.glClear(GL.GL_COLOR_BUFFER_BIT | GL.GL_DEPTH_BUFFER_BIT)
        self._setup_projection()
        nv = len(verts)
        GL.glBegin(GL.GL_TRIANGLES)
        for fi, f in enumerate(faces):
            if f[0] >= nv or f[1] >= nv or f[2] >= nv:
                continue
            r, g, b = _id_to_rgb(fi + 1)
            GL.glColor3ub(r, g, b)
            GL.glVertex3f(*verts[f[0]])
            GL.glVertex3f(*verts[f[1]])
            GL.glVertex3f(*verts[f[2]])
        GL.glEnd()
        pid = self._read_pick_id(sx, sy)
        return (pid - 1) if 1 <= pid <= len(faces) else None

    def _do_face_pick(self, sx, sy):
        picked = None
        try:
            doc = self.app.doc
            items = [o for o in doc.objects if not o.is_domain and o.verts and o.faces
                     and not getattr(o, "hidden", False)]
            _emd = self.app.em_object() if hasattr(self.app, "em_object") else None
            if _emd is not None and getattr(_emd, "is_domain", False):
                items = [_emd]
            if getattr(self.app, "show_actors", True):
                items += [a for a in (doc.actor_meshes or ()) if a.verts and a.faces
                          and not getattr(a, "fx_hidden", False) and shown(a)
                          and not dn_hides(getattr(self.app, "dn_view", None), a)
                          and getattr(a, "role", None) not in ("fog", "caust")]
            picked = self._pick_pass(items, sx, sy)
            if picked is None:
                self.after_idle(self.app.clear_face_selection)
                return
            fi = self._face_pick_pass(picked, sx, sy)
        finally:
            GL.glShadeModel(GL.GL_SMOOTH)
            try:
                GL.glEnable(GL.GL_MULTISAMPLE)
            except Exception:
                pass
            GL.glEnable(GL.GL_BLEND)
            GL.glEnable(GL.GL_DITHER)
            if getattr(self.app, "face_cull", True):
                GL.glEnable(GL.GL_CULL_FACE)
        if fi is None:
            return
        single = (getattr(self, "_ctrl_held", False)
                  or getattr(self, "_shift_held", False))
        island = bool(getattr(self, "_alt_held", False))
        self.after_idle(lambda o=picked, i=fi, sg=single, il=island:
                        self.app.face_click(o, i, single=sg, island=il))

    def _preview_skip(self, pv):
        if pv is None:
            return frozenset()
        got = getattr(self, "_pv_skip", None)
        if got is not None and got[0] is pv:
            return got[1]
        ids = frozenset(id(m) for m in pv.meshes)
        self._pv_skip = (pv, ids)
        return ids

    def _preview_textures(self, pv):
        doc = self.app.doc
        out = {}
        if not getattr(self.app, "show_textures", False):
            return out
        for o in pv.objects:
            ids = set()
            g = o.get("global_tex_id")
            if isinstance(g, int) and g >= 0:
                ids.add(g)
            for f in o["faces"]:
                if len(f) > 3 and isinstance(f[3], int) and f[3] >= 0:
                    ids.add(f[3])
            for t in ids:
                if t in out:
                    continue
                try:
                    out[t] = self._gl_texture_for(doc.tex_name(t)) or 0
                except Exception:
                    out[t] = 0
        return out

    def _preview_lm_textures(self, pv):
        if not (getattr(self.app, "show_textures", False)
                and getattr(self.app, "show_lightmap", False)):
            return {}
        out = {}
        for nm in pv.lightmap_names():
            try:
                out[nm] = self._gl_texture_for(nm) or 0
            except Exception:
                out[nm] = 0
        return {k: v for k, v in out.items() if v}

    def _preview_gl(self, pv):
        lit = bool(getattr(self.app, "light_preview", False))
        if getattr(pv, "renderer", None) is not None:
            self._gstate_reset()
            try:
                pv.draw(self._preview_textures(pv), lighting=lit,
                        lm_textures=self._preview_lm_textures(pv),
                        lm_multiply=bool(getattr(self.app,
                                                 "lightmap_multiply", True)))
            except Exception:
                pv.renderer = None
            self._gstate_reset()
            if pv.renderer is not None:
                return
        try:
            for am, wv in pv.posed_world(getattr(self.app, "anim_frame", 0.0)):
                am.verts = wv
        except Exception:
            return
        for am in pv.meshes:
            mode, alpha = self._actor_alpha_mode(am)
            self._actor_gl(am, selected=False, amode=mode, alpha=alpha)

    def _face_overlay_gl(self):
        for o, ids in self.app.face_parts():
            self._face_overlay_one(o, ids)

    def _face_overlay_one(self, o, ids):
        if not ids or not o.verts:
            return
        col = _hex_rgb(THEME["accent"])
        GL.glDisable(GL.GL_LIGHTING)
        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        GL.glDepthFunc(GL.GL_ALWAYS if getattr(self.app, "select_through", False)
                       else GL.GL_LEQUAL)
        GL.glEnable(GL.GL_POLYGON_OFFSET_FILL)
        GL.glPolygonOffset(-2.0, -2.0)
        nv = len(o.verts)
        tris = []
        for fi in ids:
            if not (0 <= fi < len(o.faces)):
                continue
            f = o.faces[fi]
            if f[0] >= nv or f[1] >= nv or f[2] >= nv:
                continue
            tris.append((o.verts[f[0]], o.verts[f[1]], o.verts[f[2]]))
        GL.glColor4f(col[0], col[1], col[2], 0.15)
        GL.glBegin(GL.GL_TRIANGLES)
        for t in tris:
            GL.glVertex3f(*t[0]); GL.glVertex3f(*t[1]); GL.glVertex3f(*t[2])
        GL.glEnd()
        GL.glDisable(GL.GL_POLYGON_OFFSET_FILL)
        GL.glEnable(GL.GL_POLYGON_OFFSET_LINE)
        GL.glPolygonOffset(-3.0, -3.0)
        GL.glPolygonMode(GL.GL_FRONT_AND_BACK, GL.GL_LINE)
        GL.glLineWidth(2.0)
        GL.glColor4f(col[0], col[1], col[2], 1.0)
        GL.glBegin(GL.GL_TRIANGLES)
        for t in tris:
            GL.glVertex3f(*t[0]); GL.glVertex3f(*t[1]); GL.glVertex3f(*t[2])
        GL.glEnd()
        GL.glPolygonMode(GL.GL_FRONT_AND_BACK, GL.GL_FILL)
        GL.glLineWidth(1.0)
        GL.glDisable(GL.GL_POLYGON_OFFSET_LINE)
        GL.glDepthFunc(GL.GL_LESS)
        GL.glDisable(GL.GL_BLEND)
        self._gstate_reset()

    def _do_gl_pick(self, sx, sy):
        picked = None
        last = getattr(self, "_last_pick_xy", None)
        again = (last is not None and abs(last[0] - sx) <= 4 and abs(last[1] - sy) <= 4
                 and not getattr(self, "_ctrl_held", False) and not getattr(self, "_shift_held", False))
        self._last_pick_xy = (sx, sy)
        try:
            hits = []
            for label, items in self._pick_tiers():
                h = self._pick_pass(items, sx, sy, gizmo=(label == "gizmo"))
                near = self._gizmo_hits(items, sx, sy) if label == "gizmo" else []
                new = [x for x in near + [h] if x is not None and not any(x is y for y in hits)]
                new = [x for i, x in enumerate(new) if not any(x is y for y in new[:i])]
                hits += new
                if label == "gizmo" and len(new) > 1 and not again:
                    self.app.log("%d markers here: %s. Click the same spot again for the next one."
                                 % (len(new), ", ".join(x.name or "?" for x in new[:6]) + (", ..." if len(new) > 6 else "")))
                if new and not again:
                    break
            if hits:
                picked = hits[0]
                cur = getattr(self.app, "selection", None)
                if again and cur in hits:
                    picked = hits[(hits.index(cur) + 1) % len(hits)]
        finally:
            GL.glShadeModel(GL.GL_SMOOTH)
            GL.glEnable(GL.GL_BLEND)
            GL.glEnable(GL.GL_DITHER)
            GL.glEnable(GL.GL_LIGHTING)
            if getattr(self.app, "face_cull", True):
                GL.glEnable(GL.GL_CULL_FACE)
        add = (getattr(self, "_ctrl_held", False)
               or getattr(self, "_shift_held", False))
        if picked is not None:
            self.after_idle(
                lambda it=picked, a=add: self.app.select_entity(it, additive=a))
        elif not add:
            self.after_idle(self.app.clear_selection)

    def _domlike(self, o):
        try:
            import wr_domtype as _DT
            return o.is_domain or _DT.is_area(self.app.doc, o)
        except Exception:
            return o.is_domain

    def _pick_draw_object(self, o):
        if self._domlike(o):
            h = _script_height(o.script)
            lo, hi = o.bbox()
            y0, y1 = lo[1], lo[1] + h
            corners = [(v[0], v[2]) for v in o.verts[:4]]
            if len(corners) < 4:
                return
            GL.glBegin(GL.GL_QUADS)
            for (ax, az), (bx, bz) in zip(corners, corners[1:] + corners[:1]):
                GL.glVertex3f(ax, y0, az); GL.glVertex3f(bx, y0, bz)
                GL.glVertex3f(bx, y1, bz); GL.glVertex3f(ax, y1, az)
            for yy in (y0, y1):
                for (ax, az) in corners:
                    GL.glVertex3f(ax, yy, az)
            GL.glEnd()
        else:
            GL.glBegin(GL.GL_TRIANGLES)
            for f in o.faces:
                for vi in (f[0], f[1], f[2]):
                    if 0 <= vi < len(o.verts):
                        GL.glVertex3f(*o.verts[vi])
            GL.glEnd()

    GIZMO_PICK_PX = 9.0

    def _pick_draw_gizmo(self, s):
        x, y, z = s.pos
        L = self._gizmo_len(x, y, z, pixels=self.GIZMO_PICK_PX)
        if L is None:
            return
        ex, ey, ez = self.cam.eye()
        fx, fy, fz = self.cam.focus
        dx, dy, dz = fx - ex, fy - ey, fz - ez
        dl = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
        dx, dy, dz = dx / dl, dy / dl, dz / dl
        rx, ry, rz = dz, 0.0, -dx
        rl = math.sqrt(rx * rx + rz * rz) or 1.0
        rx, rz = rx / rl, rz / rl
        ux = ry * dz - rz * dy
        uy = rz * dx - rx * dz
        uz = rx * dy - ry * dx
        GL.glBegin(GL.GL_QUADS)
        for sxx, syy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            GL.glVertex3f(x + (rx * sxx + ux * syy) * L,
                          y + (0.0 * sxx + uy * syy) * L,
                          z + (rz * sxx + uz * syy) * L)
        GL.glEnd()

    def _pick_draw_actor(self, am):
        verts = self._billboard_verts(am) or am.verts
        GL.glBegin(GL.GL_TRIANGLES)
        for f in am.faces:
            for vi in (f[0], f[1], f[2]):
                if 0 <= vi < len(verts):
                    GL.glVertex3f(*verts[vi])
        GL.glEnd()

    def _pick_2d(self, sx, sy):
        tf = self._t2d()
        if tf is None:
            return
        T, _s = tf
        hits = []
        for o in self.app.doc.objects:
            if self._domlike(o) and not self.show_domains:
                continue
            lo, hi = o.bbox()
            x0, y0 = T(lo[0], lo[2]); x1, y1 = T(hi[0], hi[2])
            if min(x0, x1) <= sx <= max(x0, x1) and min(y0, y1) <= sy <= max(y0, y1):
                area = abs(x1 - x0) * abs(y1 - y0)
                hits.append((0 if self._domlike(o) else 1, area, o))
        for s in self.app.doc.snias:
            px, pz = T(s.pos[0], s.pos[2])
            if abs(px - sx) <= 6 and abs(pz - sy) <= 6:
                hits.append((-1, 0, s))
        if getattr(self.app, "show_lights", True):
            for lg in self.app.doc.lights:
                px, pz = T(lg.pos[0], lg.pos[2])
                if abs(px - sx) <= 6 and abs(pz - sy) <= 6:
                    hits.append((-1, 0, lg))
        add = (getattr(self, "_ctrl_held", False)
               or getattr(self, "_shift_held", False))
        if not hits:
            if not add:
                self.app.clear_selection()
            return
        hits.sort(key=lambda t: (t[0], t[1]))
        self.app.select_entity(hits[0][2], additive=add)

    def _t2d(self):
        w = self.winfo_width() or 900
        h = self.winfo_height() or 700
        pts = [(v[0], v[2]) for o in self.app.doc.objects for v in o.verts]
        if not pts:
            return None
        xs = [p[0] for p in pts]; zs = [p[1] for p in pts]
        minx, maxx, minz, maxz = min(xs), max(xs), min(zs), max(zs)
        pad = 40
        s = min((w - 2 * pad) / max(1e-6, maxx - minx),
                (h - 2 * pad) / max(1e-6, maxz - minz))

        def T(x, z):
            return (pad + (x - minx) * s, pad + (z - minz) * s)
        return T, s

    def _draw_2d(self):
        self.delete("all")
        w = self.winfo_width() or 900
        h = self.winfo_height() or 700
        doc = self.app.doc
        tf = self._t2d()
        if tf is None:
            self.create_text(w / 2, h / 2, text="empty level - add a box",
                             fill=THEME["fg_dim"], font=THEME["font"])
            return
        T, s = tf
        pts = [(v[0], v[2]) for o in doc.objects for v in o.verts]
        xs = [p[0] for p in pts]; zs = [p[1] for p in pts]
        minx, maxx, minz, maxz = min(xs), max(xs), min(zs), max(zs)
        pad = 40
        if self.show_grid:
            gs = self.grid_step
            gx = minx - (minx % gs)
            while gx <= maxx:
                x0, _ = T(gx, minz)
                self.create_line(x0, pad, x0, h - pad, fill="#12240f")
                gx += gs
            gz = minz - (minz % gs)
            while gz <= maxz:
                _, z0 = T(minx, gz)
                self.create_line(pad, z0, w - pad, z0, fill="#12240f")
                gz += gs
        sel = self.app.selection
        for o in doc.objects:
            if self._domlike(o) and not self.show_domains:
                continue
            lo, hi = o.bbox()
            x0, y0 = T(lo[0], lo[2]); x1, y1 = T(hi[0], hi[2])
            if self._domlike(o):
                outline = THEME["accent"] if sel is o else "#33bbdd"
                self.create_rectangle(x0, y0, x1, y1, outline=outline,
                                      fill="", dash=(3, 2), width=2)
            else:
                outline = THEME["accent"] if sel is o else THEME["wire"]
                fill = "#1c3a1c" if sel is not o else "#3a3316"
                self.create_rectangle(x0, y0, x1, y1, outline=outline,
                                      fill=fill, width=2)
            self.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=o.name,
                             fill=THEME["fg_label"], font=THEME["font_small"])
        for sn in doc.snias:
            px, pz = T(sn.pos[0], sn.pos[2])
            col = THEME["accent"] if sel is sn else THEME["snia"]
            self.create_oval(px - 4, pz - 4, px + 4, pz + 4, outline=col, width=2)
            self.create_text(px + 8, pz, text=sn.name, anchor="w",
                             fill=col, font=THEME["font_small"])
        for am in doc.actor_meshes:
            lo, hi = am.bbox()
            x0, y0 = T(lo[0], lo[2]); x1, y1 = T(hi[0], hi[2])
            self.create_rectangle(x0, y0, x1, y1, outline="#9e7bcc", fill="",
                                  width=1)

    def frame_all(self):
        pts = [v for o in self.app.doc.objects for v in o.verts]
        pts += [v for am in self.app.doc.actor_meshes for v in am.verts]
        if not pts:
            self.request_redraw()
            return
        lo = (min(p[0] for p in pts), min(p[1] for p in pts), min(p[2] for p in pts))
        hi = (max(p[0] for p in pts), max(p[1] for p in pts), max(p[2] for p in pts))
        self.cam.frame(lo, hi)
        self.request_redraw()

    def frame_selection(self):
        o = self.app.selection
        if isinstance(o, core.EdObject) and o.verts:
            lo, hi = o.bbox()
            self.cam.frame(lo, hi)
        elif isinstance(o, core.EdActorMesh) and o.verts:
            vs = o.verts
            self.cam.frame(tuple(min(v[i] for v in vs) for i in range(3)),
                           tuple(max(v[i] for v in vs) for i in range(3)))
        elif isinstance(o, core.EdNode) and node_bounds(self.app.doc, o):
            self.cam.frame(*node_bounds(self.app.doc, o))
        elif isinstance(o, core.EdSnia):
            vs = [v for am in self.app.doc.actor_meshes_for(o) for v in am.verts]
            if vs:
                self.cam.frame(tuple(min(v[i] for v in vs) for i in range(3)),
                               tuple(max(v[i] for v in vs) for i in range(3)))
            else:
                p = o.pos
                self.cam.frame((p[0] - 10, p[1] - 10, p[2] - 10),
                               (p[0] + 10, p[1] + 10, p[2] + 10))
        elif isinstance(o, core.EdLight):
            p = o.pos
            self.cam.frame((p[0] - 10, p[1] - 10, p[2] - 10),
                           (p[0] + 10, p[1] + 10, p[2] + 10))
        self.request_redraw()

    def frame_actors(self):
        pts = [v for am in self.app.doc.actor_meshes for v in am.verts]
        if not pts:
            return False
        self.cam.frame(tuple(min(p[i] for p in pts) for i in range(3)),
                       tuple(max(p[i] for p in pts) for i in range(3)))
        self.request_redraw()
        return True


SHADOW_LIGHT_NAME = "Actor_PROJ_SHD_Source"
SHADOW_LIGHT_SHEET = ("[PROJ_SHD]\nisSource = 1\ncolor = 170, 0, 0, 0\n\n"
                      "[LIGHTING]\nisSource=1\n\n[SPECULAR]\nisSource=1\n")


def shadow_light_pos(x, y, z):
    return (x - 390.0, y + 660.0, z + 170.0)


def _id_to_rgb(i):
    return (i & 0xFF, (i >> 8) & 0xFF, (i >> 16) & 0xFF)


def _rgb_to_id(r, g, b):
    return r | (g << 8) | (b << 16)


def _perspective(fov_deg, aspect, near, far):
    f = 1.0 / math.tan(math.radians(fov_deg) / 2.0)
    nf = 1.0 / (near - far)
    return [
        f / aspect, 0.0, 0.0, 0.0,
        0.0, f, 0.0, 0.0,
        0.0, 0.0, (far + near) * nf, -1.0,
        0.0, 0.0, (2.0 * far * near) * nf, 0.0,
    ]


def _look_at(eye, center, up):
    fwd = _norm((center[0] - eye[0], center[1] - eye[1], center[2] - eye[2]))
    s = _norm(_cross(fwd, up))
    u = _cross(s, fwd)
    return [
        s[0], u[0], -fwd[0], 0.0,
        s[1], u[1], -fwd[1], 0.0,
        s[2], u[2], -fwd[2], 0.0,
        -_dot(s, eye), -_dot(u, eye), _dot(fwd, eye), 1.0,
    ]


def _face_normal(a, b, c):
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    m = math.sqrt(nx * nx + ny * ny + nz * nz)
    if m < 1e-9:
        return (0.0, 1.0, 0.0)
    return (nx / m, ny / m, nz / m)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _rot_point(p, pivot, axis, ca, sa):
    if not isinstance(axis, str):
        v = wr_hinge.spin_vec(tuple(p[i] - pivot[i] for i in range(3)), axis, ca, sa)
        return tuple(pivot[i] + v[i] for i in range(3))
    x, y, z = p
    cx, cy, cz = pivot
    rx, ry, rz = x - cx, y - cy, z - cz
    if axis == "x":
        return (cx + rx, cy + ry * ca - rz * sa, cz + ry * sa + rz * ca)
    if axis == "z":
        return (cx + rx * ca - ry * sa, cy + rx * sa + ry * ca, cz + rz)
    return (cx + rx * ca - rz * sa, cy + ry, cz + rx * sa + rz * ca)


def _rot_basis(rot9, axis, ca, sa):
    r = list(rot9)
    out = []
    for i in (0, 3, 6):
        x, y, z = r[i], r[i + 1], r[i + 2]
        if not isinstance(axis, str):
            out += list(wr_hinge.spin_vec((x, y, z), axis, ca, sa))
        elif axis == "x":
            out += [x, y * ca - z * sa, y * sa + z * ca]
        elif axis == "z":
            out += [x * ca - y * sa, x * sa + y * ca, z]
        else:
            out += [x * ca - z * sa, y, x * sa + z * ca]
    return tuple(out)


def _entity_center(ent):
    if isinstance(ent, core.EdObject):
        return ent.center()
    if isinstance(ent, core.EdSnia):
        return ent.pos
    if isinstance(ent, (core.EdLight, core.EdNode)):
        return ent.pos
    if isinstance(ent, core.EdActorMesh):
        return ent.center()
    if hasattr(ent, "bbox"):
        lo, hi = ent.bbox()
        return ((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2)
    return (0.0, 0.0, 0.0)


def _unique_name(name, existing):
    return core.unique_name(name, existing)


def _clean_stem(name):
    try:
        import wr_nameflags as NF
        return NF.strip(name) or (name or "obj")
    except Exception:
        return (name or "obj").split("&")[0].strip(" _-") or "obj"


try:
    import numpy as _np
except Exception:
    _np = None


_RING_STEP = math.pi / 12.0


try:
    import wr_fastdraw as _FD
    if GL is None:
        _FD = None
except Exception:
    _FD = None


def _f32(seq):
    if _np is None:
        return None
    return _np.asarray(seq, dtype=_np.float32)


def _hex_rgb(h):
    h = h.lstrip("#")
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


def _script_height(script):
    for line in (script or "").splitlines():
        s = line.strip().replace(" ", "")
        if s.lower().startswith("height="):
            try:
                return float(s.split("=", 1)[1])
            except Exception:
                return 16.0
    return 16.0


class FlowFrame(ttk.Frame):

    def __init__(self, master, padx=1, pady=2, **kw):
        ttk.Frame.__init__(self, master, **kw)
        self._items = []
        self._padx = padx
        self._pady = pady
        self._last_w = -1
        self._rows = 1
        self.bind("<Configure>", self._on_configure)

    def add(self, w, gap=0):
        if gap:
            self._items.append((None, gap))
        self._items.append((w, 0))
        self._last_w = -1
        return w

    def add_gap(self, px=12):
        self._items.append((None, px))

    def _on_configure(self, ev=None):
        w = self.winfo_width()
        if w == self._last_w or w <= 1:
            return
        self._last_w = w
        self.reflow(w)

    def reflow(self, width=None):
        width = width or self.winfo_width()
        if width <= 1:
            return
        width = max(60, width - getattr(self, "_reserve_right", 0))
        x = self._padx
        y = self._pady
        row_h = 0
        rows = 1
        pending_gap = 0
        line = []

        def settle():
            for w, wx, top, wide, high in line:
                try:
                    w.place(x=wx, y=top + (row_h - high) // 2, width=wide, height=high)
                except Exception:
                    pass
            line.clear()

        for widget, gap in self._items:
            if widget is None:
                pending_gap += gap
                continue
            try:
                ww = max(1, widget.winfo_reqwidth())
                wh = max(1, widget.winfo_reqheight())
            except Exception:
                continue
            step = pending_gap
            if x > self._padx and (x + step + ww) > (width - self._padx):
                settle()
                x = self._padx
                y += row_h + self._pady
                row_h = 0
                rows += 1
                step = 0
            x += step
            pending_gap = 0
            line.append((widget, x, y, ww, wh))
            x += ww + self._padx
            row_h = max(row_h, wh)
        settle()
        self._rows = rows
        total = y + row_h + self._pady
        try:
            if int(self.cget("height") or 0) != int(total):
                self.configure(height=int(total))
        except Exception:
            pass


class ObjectPanel(ttk.Frame):

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.skylbl = None
        try:
            import wr_objectlib as OL
        except Exception:
            OL = None
        self._OL = OL

        ttk.Label(self, text="READY-MADE OBJECTS",
                  font=THEME["font_head"]).pack(anchor="w", padx=6,
                                                pady=(6, 2))
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        self.listbox = tk.Listbox(body, height=5, bg=THEME["bg_field"],
                                  fg=THEME["fg_text"], borderwidth=0,
                                  highlightthickness=1,
                                  selectbackground=THEME["accent"],
                                  exportselection=False)
        self.listbox.pack(side="top", fill="x")
        for e in (OL.CATALOGUE if OL else ()):
            self.listbox.insert("end", e["label"])
        self.listbox.bind("<<ListboxSelect>>", lambda _e: self._show())

        self.detail = tk.Text(body, height=7, wrap="word",
                              bg=THEME["bg_panel2"], fg=THEME["fg_dim"],
                              font=THEME["font_small"], borderwidth=0)
        self.detail.pack(side="top", fill="both", expand=True, pady=(6, 6))
        self.detail.configure(state="disabled")

        row = ttk.Frame(body)
        row.pack(side="top", fill="x")
        ttk.Label(row, text="Texture").pack(side="left")
        self.tex = ttk.Combobox(row, width=20)
        self.tex.pack(side="left", fill="x", expand=True, padx=(6, 0))
        self.hint = ttk.Label(body, text="", font=THEME["font_small"],
                              foreground=THEME["fg_dim"], wraplength=250,
                              justify="left")
        self.hint.pack(side="top", anchor="w", pady=(2, 0))
        self.skylbl = ttk.Label(body, text="", font=THEME["font_small"],
                                foreground=THEME["fg_dim"], wraplength=250,
                                justify="left")
        self.skylbl.pack(side="top", anchor="w", pady=(0, 6))
        ttk.Button(body, text="Prefabs and parts from levels\u2026",
                   command=lambda: self.app.parts_dialog()).pack(side="bottom", fill="x", pady=(4, 0))
        ttk.Button(body, text="Add to level",
                   command=self.add_selected).pack(side="top", fill="x")

        if OL and OL.CATALOGUE:
            self.listbox.selection_set(0)
        self.refresh()

    def refresh(self):
        doc = getattr(self.app, "doc", None)
        names = list(getattr(doc, "textures", None) or [])
        OL = self._OL
        skies = OL.sky_textures(doc) if (OL and doc is not None) else []
        self.tex["values"] = skies + [n for n in names if n not in skies]
        cur = self.tex.get()
        if skies and not (OL and OL.is_sky_texture(cur)):
            self.tex.set(skies[0])
        elif cur not in names:
            self.tex.set(names[0] if names else "")
        n_sky = len(skies)
        if getattr(self, "skylbl", None) is not None:
            self.skylbl.config(
                text=("%d sky texture%s in this level" % (n_sky, "" if n_sky == 1
                                                          else "s"))
                if n_sky else "No sky texture in this level - set your texture "
                              "folder to the game's, then search 'sky' in the "
                              "Textures tab.")
        self._show()

    def _entry(self):
        OL = self._OL
        if not OL:
            return None
        sel = self.listbox.curselection()
        if not sel:
            return None
        i = sel[0]
        return OL.CATALOGUE[i] if i < len(OL.CATALOGUE) else None

    def _show(self):
        e = self._entry()
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        if e:
            self.detail.insert("1.0", e["detail"])
            self.hint.config(text="Texture: %s" % e.get("tex_hint", ""))
            try:
                self.tex.configure(
                    state="normal" if e.get("needs_tex", True) else "disabled")
            except Exception:
                pass
        else:
            self.detail.insert("1.0", "No ready-made objects are available.")
            self.hint.config(text="")
        self.detail.configure(state="disabled")

    def add_selected(self):
        e = self._entry()
        if e is None:
            return
        app = self.app
        needs_tex = e.get("needs_tex", True)
        name = (self.tex.get() or "").strip()
        if needs_tex and not name:
            messagebox.showwarning(
                "Add object",
                "Give it a texture name first.\n\n"
                "It does not have to exist yet - the name is added to the "
                "level's texture list, and the file is resolved from your "
                "texture folder when it is drawn.")
            return
        app.push_undo("add %s" % e["key"])
        try:
            if needs_tex:
                made = e["add"](app.doc, tex=name)
            else:
                made = e["add"](app.doc, centre=app.vp.cam.focus)
        except Exception as exc:
            messagebox.showerror("Add object", "%s\n\n%s"
                                 % (exc, traceback.format_exc()))
            return
        made = list(made) if isinstance(made, (list, tuple)) else [made]
        made = [o for o in made if o is not None]
        if not made:
            app.log("Nothing was added.")
            return
        app.doc.dirty = True
        app.refresh_tree()
        app.select_entity(made[0])
        if len(made) > 1:
            app.set_selection(made)
        app.vp.invalidate_display_lists()
        app.vp.request_redraw()
        nv = sum(len(o.verts) for o in made)
        nf = sum(len(o.faces) for o in made)
        los = [o.bbox() for o in made]
        lo = [min(b[0][i] for b in los) for i in range(3)]
        hi = [max(b[1][i] for b in los) for i in range(3)]
        app.log("Added %s - %d object%s, %d verts, %d faces, "
                "%.0f x %.0f x %.0f units."
                % (", ".join(o.name for o in made),
                   len(made), "" if len(made) == 1 else "s", nv, nf,
                   hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]))
        if needs_tex and name not in (app.doc.textures or []):
            app.log("  '%s' was added to the level's texture list." % name)
        if not needs_tex:
            app.log("  It brought its own textures (%s) and its detail pass. "
                    "Re-bake the lightmap when you are done placing it."
                    % ", ".join(sorted({app.doc.tex_name(t)
                                        for o in made
                                        for t in (o.face_tex_ids or [])
                                        if t is not None})))


class TexturePanel(ttk.Frame):

    CELL_W = 104
    CELL_H = 124
    THUMB = 88

    def __init__(self, master, app):
        super().__init__(master)
        self.app = app
        self.index = None
        self._thumbs = {}
        self._failed = set()
        self._cells = []
        self._items = {}
        self._pending = False
        self._queue = collections.deque()
        self._done = collections.deque()
        self._queued = set()
        self._worker_running = False
        self._draining = False

        bar = ttk.Frame(self)
        bar.pack(side="top", fill="x", padx=4, pady=(4, 2))
        self.q = tk.StringVar()
        e = ttk.Entry(bar, textvariable=self.q)
        e.pack(side="left", fill="x", expand=True)
        e.bind("<KeyRelease>", lambda _ev: self.relayout())
        self.folder = tk.StringVar(value="(all)")
        self.fbox = ttk.Combobox(bar, textvariable=self.folder, width=12,
                                 state="readonly", values=("(all)",))
        self.fbox.pack(side="left", padx=(4, 0))
        self.fbox.bind("<<ComboboxSelected>>", lambda _ev: self.relayout())

        wrap = ttk.Frame(self)
        wrap.pack(side="top", fill="both", expand=True)
        self.canvas = tk.Canvas(wrap, bg=THEME["bg_panel"],
                                highlightthickness=0)
        self.sb = ttk.Scrollbar(wrap, orient="vertical",
                                command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._on_scroll)
        self.sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _ev: self.relayout())
        self.canvas.bind("<MouseWheel>",
                         lambda ev: (self.canvas.yview_scroll(
                             int(-ev.delta / 120), "units"), self._schedule()))
        self.canvas.bind("<Button-4>",
                         lambda ev: (self.canvas.yview_scroll(-1, "units"),
                                     self._schedule()))
        self.canvas.bind("<Button-5>",
                         lambda ev: (self.canvas.yview_scroll(1, "units"),
                                     self._schedule()))
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<Button-3>", self._on_right_click)

        self.status = ttk.Label(self, text="No game folder set.",
                                font=THEME["font_small"],
                                foreground=THEME["fg_dim"])
        self.status.pack(side="bottom", fill="x", padx=6, pady=(0, 4))

    def set_index(self, index):
        self.index = index
        vals = ["(all)"] + [f or "(root)" for f in (index.folders if index else [])]
        try:
            self.fbox.configure(values=vals)
        except Exception:
            pass
        self.relayout()

    def _query(self):
        f = self.folder.get()
        if f == "(all)":
            f = None
        elif f == "(root)":
            f = ""
        return self.q.get(), f

    def relayout(self):
        self.canvas.delete("all")
        self._items.clear()
        self._cells = []
        if self.index is None or not len(self.index):
            idx = getattr(self.app, "tex_index", None)
            if idx is not None and len(idx):
                self.index = idx
                try:
                    self.fbox.configure(
                        values=["(all)"] + [f or "(root)" for f in idx.folders])
                except Exception:
                    pass
        if not self.index or not len(self.index):
            self.status.configure(
                text="No textures indexed. Game > Set game folder…")
            self.canvas.configure(scrollregion=(0, 0, 0, 0))
            return
        q, folder = self._query()
        rows = list(self.index.filtered(q, folder))
        if folder is None:
            import wrtexload as WTX
            have = set(r[0].lower() for r in rows)
            rows = [(nm, "builtin:" + nm, "built in") for key, (nm, rgba) in WTX.BUILTIN.items()
                    if rgba and key not in have and (q or "").strip().lower() in key] + rows
        w = max(self.canvas.winfo_width(), self.CELL_W)
        cols = max(1, w // self.CELL_W)
        for i, (name, path, _rel) in enumerate(rows):
            self._cells.append((name, path,
                                (i % cols) * self.CELL_W,
                                (i // cols) * self.CELL_H))
        rowsn = (len(rows) + cols - 1) // cols
        self.canvas.configure(scrollregion=(0, 0, cols * self.CELL_W,
                                            max(1, rowsn) * self.CELL_H))
        self.status.configure(
            text="%d texture%s%s" % (len(rows), "" if len(rows) == 1 else "s",
                                     "  (filtered)" if (q or folder is not None)
                                     else ""))
        self._refresh_visible()

    def _on_scroll(self, *a):
        self.sb.set(*a)
        self._schedule()

    def _schedule(self):
        if not self._pending:
            self._pending = True
            self.after(20, self._refresh_visible)

    def _visible_span(self):
        top = self.canvas.canvasy(0)
        return top - self.CELL_H, top + self.canvas.winfo_height() + self.CELL_H

    def _refresh_visible(self):
        self._pending = False
        if not self._cells:
            return
        lo, hi = self._visible_span()

        keep_lo, keep_hi = lo - self.CELL_H * 6, hi + self.CELL_H * 6
        for path, (rid, tid, iid, cy) in list(self._items.items()):
            if cy < keep_lo or cy > keep_hi:
                for k in (rid, tid, iid):
                    if k:
                        self.canvas.delete(k)
                del self._items[path]

        want = []
        for (name, path, cx, cy) in self._cells:
            if cy + self.CELL_H < lo or cy > hi or path in self._items:
                continue
            rid = self.canvas.create_rectangle(
                cx + 4, cy + 4, cx + self.CELL_W - 4, cy + self.THUMB + 4,
                outline=THEME["bg_canvas"], fill=THEME["bg_canvas"])
            tid = self.canvas.create_text(
                cx + self.CELL_W / 2, cy + self.THUMB + 16,
                text=(name if len(name) <= 15 else name[:14] + "\u2026"),
                fill=THEME["fg_text"], font=THEME["font_small"],
                width=self.CELL_W - 6)
            iid = None
            img = self._thumbs.get(path)
            if img is not None:
                iid = self.canvas.create_image(
                    cx + self.CELL_W / 2, cy + 4 + self.THUMB / 2, image=img)
            elif path not in self._failed:
                want.append((path, cx, cy))
            self._items[path] = (rid, tid, iid, cy)

        if want:
            self._request_decode(want)

    def _request_decode(self, want):
        for item in want:
            if item[0] not in self._queued:
                self._queued.add(item[0])
                self._queue.append(item)
        if not self._worker_running:
            self._worker_running = True
            threading.Thread(target=self._worker, daemon=True).start()
        if not self._draining:
            self._draining = True
            self.after(30, self._drain)

    def _worker(self):
        import wr_gamedir as G
        import wrtexload as WTX
        while True:
            try:
                path, cx, cy = self._queue.popleft()
            except IndexError:
                break
            try:
                if path.startswith("builtin:"):
                    pil = WTX.builtin_image(path[8:], self.THUMB)
                else:
                    pil = G.load_thumbnail(path, self.THUMB)
            except Exception:
                pil = None
            self._done.append((path, pil))
        self._worker_running = False

    def _drain(self):
        self._draining = False
        n = 0
        while self._done and n < 12:
            path, pil = self._done.popleft()
            self._queued.discard(path)
            if pil is None:
                self._failed.add(path)
                continue
            try:
                from PIL import ImageTk
                img = ImageTk.PhotoImage(pil)
            except Exception:
                self._failed.add(path)
                continue
            self._thumbs[path] = img
            ent = self._items.get(path)
            if ent:
                rid, tid, iid, cy = ent
                if iid is None:
                    for (nm, p2, cx2, cy2) in self._cells:
                        if p2 == path:
                            iid = self.canvas.create_image(
                                cx2 + self.CELL_W / 2,
                                cy2 + 4 + self.THUMB / 2, image=img)
                            self._items[path] = (rid, tid, iid, cy)
                            break
            n += 1
        if self._done or self._queue or self._worker_running:
            self._draining = True
            self.after(30, self._drain)

    def _cell_at(self, ev):
        x = self.canvas.canvasx(ev.x)
        y = self.canvas.canvasy(ev.y)
        for (name, path, cx, cy) in self._cells:
            if cx <= x < cx + self.CELL_W and cy <= y < cy + self.CELL_H:
                return name, path
        return None, None

    def _on_right_click(self, ev):
        name, path = self._cell_at(ev)
        if not name:
            return
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="Add '%s' to texture list" % name,
                      command=lambda: self.app.add_texture_to_list(name))
        m.add_command(label="Apply to selection",
                      command=lambda: self.app.apply_texture_to_selection(name))
        m.add_command(label="Recolour a copy\u2026",
                      command=lambda: self.app.new_texture_dialog("recolour a texture", name))
        m.add_command(label="New texture\u2026", command=lambda: self.app.new_texture_dialog())
        m.add_command(label="Text texture\u2026", command=lambda: self.app.text_texture_dialog())
        if name.lower() in self.app.tt_specs():
            m.add_command(label="Edit this text\u2026", command=lambda: self.app.text_texture_dialog(name))
        m.add_command(label="Plain colour\u2026", command=lambda: self.app.plain_color_dialog())
        m.add_separator()
        m.add_command(label="Copy name",
                      command=lambda: (self.clipboard_clear(),
                                       self.clipboard_append(name)))
        m.add_command(label=path if len(path) < 60 else "…" + path[-58:],
                      state="disabled")
        try:
            m.tk_popup(ev.x_root, ev.y_root)
        finally:
            m.grab_release()

    def _on_click(self, ev):
        x = self.canvas.canvasx(ev.x)
        y = self.canvas.canvasy(ev.y)
        for (name, path, cx, cy) in self._cells:
            if cx <= x < cx + self.CELL_W and cy <= y < cy + self.CELL_H:
                self.app.apply_texture_to_selection(name)
                return


from wr_editmode import EditModeMixin, SeparateMixin, FaceToolsMixin
from wr_cinecam_ui import CineCamMixin
from wr_tools2 import Tools2Mixin, NodeScriptMixin, PlaytestOptsMixin
import wr_tools2 as T2
import wr_editmode as EM
import wr_gridfit as GF
from wr_gridfit import GridFitMixin
from wr_vertmode import drop_unused as ME_drop_unused
import wr_handles as WH
from wr_rotate import RotateMixin
import wr_ownaxes
import wr_hinge
import wr_seloutline
import wr_standin
from wr_hinge import HingeMixin, preview_gl
import wr_loadwin as LW
from wr_newtex import NewTexMixin
from wr_texttex import TextTexMixin
from wr_flagsui import FlagsMixin
import wr_vertmode as VM
from wr_unstretch import UnstretchMixin
from wr_soundsync import SoundSyncMixin
from wr_maker import MakerMixin, preview_gl as maker_gl
from wr_scenenodes import SceneNodesMixin, place_nodes, bounds as node_bounds
from wr_pools import LiquidMixin
from wr_particles import ParticleMixin, emitters_now
import wr_runway
from wr_runway import RunwayMixin
from wr_outcut import CutMixin
from wr_editmode import pose_snap
from wr_actorui import ActorEditMixin
from wr_floorlight import FloorLightMixin
from wr_addmodel import TplModelMixin
from wr_tplobj import ModelToObjectsMixin
from wr_sound import SoundMixin
from wr_ranges import RangesMixin
from wr_themeui import ThemeMixin, MenuBar
from wr_parts import PartsMixin
from wr_nodes import NodesMixin
from wr_daynight import DayNightMixin, dn_hides, night_layer, sun_path_gl
from wr_search import SearchMixin
from wr_vertmode import VertModeMixin
from wr_project import ProjectMixin, project_of
from wr_extrafiles import ExtraFilesMixin
import wr_extrafiles as XF
from wr_meshops import MeshOpsMixin
from wr_meshops2 import MeshOps2Mixin
from wr_meshedit import face_normal as ME_face_normal

try:
    from wr_kfui import KeyframeMixin
except Exception:
    class KeyframeMixin(object):
        def keyframe_editor(self):
            messagebox.showerror("Keyframes",
                                 "wr_kfui.py is missing from the editor folder.")


try:
    from wr_kfpose_ui import PoseKeyMixin
except Exception:
    class PoseKeyMixin(object):
        def pose_editor(self):
            messagebox.showerror("Animate parts",
                                 "wr_kfpose_ui.py is missing from the editor folder.")


def _shallow_entities(seq):
    out = []
    for e in (seq or []):
        try:
            out.append(copy.copy(e))
        except Exception:
            out.append(e)
    return out


if _FD is not None:
    _FD.install(Viewport, globals(), GL)


class EditorApp(ModelToObjectsMixin, GridFitMixin, SceneNodesMixin, TplModelMixin, UnstretchMixin, ActorEditMixin, FloorLightMixin, FlagsMixin, NewTexMixin, TextTexMixin, SoundMixin, RangesMixin, VertModeMixin, MeshOpsMixin, MeshOps2Mixin, KeyframeMixin, PoseKeyMixin, EditModeMixin, SeparateMixin, CineCamMixin, FaceToolsMixin, Tools2Mixin, NodeScriptMixin, PlaytestOptsMixin, ThemeMixin, SearchMixin, PartsMixin, NodesMixin, DayNightMixin, RotateMixin, HingeMixin, SoundSyncMixin, MakerMixin, DomainDrawMixin, LiquidMixin, ParticleMixin, RunwayMixin, CutMixin, ProjectMixin, ExtraFilesMixin,
                HideMixin, ViewsMixin, PlayHereMixin, AutosaveMixin, ModelCheckMixin):
    def __init__(self, root):
        self.root = root
        self.doc = core.EditorDoc()
        self.selection = None
        self.selected = []
        self.tool = "select"
        self.show_handles = True
        self.autokey = None
        self.pose_key_hook = None
        self.motion_pivot = None
        self.clipboard = []
        self._undo = []
        self._redo = []
        self._undo_limit = 40
        self.snap = 1.0
        self.snap_size = 1.0
        self.nudge_step = None
        self.tex_root = self._load_tex_root()
        self.tex_root_pct = self._load_tex_root("tex_root_pct")
        self.show_handles = bool(self._load_cfg_value("show_handles", True))
        self.game_root = self._load_cfg_value("game_root", None)
        self._music_folders = list(
            self._load_cfg_value("music_folders", None) or ())
        self.game_dirs = {}
        self.tex_index = None
        self.pj_setup()
        try:
            import wrtexload
            wrtexload.set_source_preference(
                str(self._load_cfg_value("tex_prefer", "larger")).lower())
        except Exception:
            pass
        self.show_detail = False
        self.show_textures = True
        self.show_lighting = True
        self.show_lights = True
        self.show_snias = True
        self.gizmo_px = 13.0
        self.camera_gizmo_px = CAMERA_GIZMO_PX
        self.camera_gizmo_max = CAMERA_GIZMO_MAX_WORLD
        self.gizmo_dim = True
        self.panel_width = 440
        self.show_actors = True
        self.isolate_actors = False
        self.show_snia_facing = True
        self.domain_pick = False
        self.pick_filter = set(PICK_KINDS)
        self.show_volumes = False
        self.show_billboards = True
        self.show_trampolines = True
        self.show_ext_tpl = True
        self.show_item_spark = True
        self.show_probe_light = True
        self.ext_tpl_all = False
        self.fx_animate = False
        self.fx_time = 0.0
        self.domain_kinds_hidden = set()
        self.domain_edges_only = False
        self.domain_slice = None
        self.show_helpers = True
        self.volume_alpha = 0.5
        self.keybinds = self._load_keybinds()
        try:
            import wr_animpreview as _AP
            _sf = self._load_cfg_value("anim_start_frame", "unset",
                                       own_only=True)
            if (_sf != "unset" and _sf is not None
                    and abs(float(_sf) - 1.0) < 1e-9
                    and not self._load_cfg_value("anim_start_frame_owned",
                                                 False, own_only=True)):
                _sf = 0.0
                self._save_cfg_value("anim_start_frame", 0.0)
                self._save_cfg_value("anim_start_frame_owned", True)
            if _sf != "unset":
                _AP.ANIM_START_FRAME_DEBUG = (None if _sf is None
                                              else float(_sf))
        except Exception:
            pass
        self.face_mode = False
        self.face_sel = None
        self.vert_mode = False
        self.vert_sel = None
        self.motion_path = None
        self.motion_path_keys = None
        self.motion_path_frame = None
        self.anim_preview = None
        self.anim_frame = 0.0
        self.anim_playing = False
        self.anim_fps = 30.0
        self.anim_use_file_fps = True
        self.anim_reverse = False
        self.anim_loop = True
        self.anim_range = None
        self._anim_job = None
        self._anim_last = 0.0
        self.anchor_prefix = self._load_cfg_value(
            "anchor_prefix", core.ANCHOR_PREFIX_DEFAULT, want=str,
            own_only=True) or core.ANCHOR_PREFIX_DEFAULT
        self._theme_boot()
        self.theme_name = self._load_cfg_value(
            "ui_theme", "Terminal green", want=str, own_only=True)
        if self.theme_name not in THEMES:
            self.theme_name = "Terminal green"
        _tc = self._load_cfg_value("ui_theme_custom", {}, want=dict,
                                   own_only=True) or {}
        self.theme_custom = {k: v for k, v in _tc.items()
                             if k in _THEME_DEFAULTS and isinstance(v, str)}
        self.max_texture_px = 1024
        self.show_transparency = True
        self.show_nameflags = True
        self.face_cull = False
        self.show_lightmap = False
        self.lightmap_multiply = True
        self.lightmap_mix = 1.0
        self.show_verts = False
        self.axis_mode = "xz"
        self.rot_axis = "y"
        self.rot_snap = 45.0
        self.light_preview = False
        self.light_preview_auto = True
        self.scale_axis = "all"
        self.own_axes_on = bool(self._load_cfg_value("own_axes_on", True))
        root.title("Will 3D Engine - EDITOR v0.99.1 (beta)")
        if (self.theme_name and self.theme_name != "Terminal green")\
                or self.theme_custom:
            _base = dict(_THEME_DEFAULTS)
            _base.update(THEMES.get(self.theme_name) or {})
            _base.update(self.theme_custom)
            for _k, _v in _base.items():
                if _k in _THEME_DEFAULTS and not _k.startswith("font"):
                    THEME[_k] = _v
        root.report_callback_exception = self._callback_failed
        root.configure(bg=THEME["bg_main"])
        root.geometry("1400x860")
        self._style()
        self._build_menu()
        self._build_layout()
        self._new_level(seed=True)
        self._bind_keys()
        self.autosave_start()

    def _snapshot(self, label=""):
        return {
            "objects":  _shallow_entities(self.doc.objects),
            "snias":    _shallow_entities(self.doc.snias),
            "nodes":    _shallow_entities(self.doc.nodes),
            "lights":   _shallow_entities(self.doc.lights),
            "textures": list(self.doc.textures),
            "lptas":          _shallow_entities(getattr(self.doc, "lptas", [])),
            "actor_meshes":   _shallow_entities(getattr(self.doc,
                                                        "actor_meshes", [])),
            "pending_actors": list(getattr(self.doc, "pending_actors", [])),
            "pending_tpl_chunks": list(self.doc.pending_tpl_chunks or []),
            "lightmap_names": list(getattr(self.doc, "lightmap_names", [])),
            "tables": {k: dict(getattr(self.doc, k, None) or {}) for k in
                       ("tpl_renames", "tpl_drops", "tpl_script_edits", "node_script_edits",
                        "tpl_scripts", "tpl_overrides", "tex_layers", "tpl_preview_src")},
            "plain": {k: getattr(self.doc, k, None) for k in ("music", "global_sheet", "camera_chunk")},
            "label": label,
        }

    def push_undo(self, label=""):
        try:
            snap = self._snapshot(label)
        except Exception:
            return
        self.doc.dirty = True
        self._undo.append(snap)
        if len(self._undo) > self._undo_limit:
            self._undo.pop(0)
        self._redo.clear()

    def _restore(self, snap):
        keep, group, marks = self.vm_keep(), self.group_mark(), self.faces_mark()
        hid = self.hide_mark()
        had = (self.doc.objects, self.doc.actor_meshes or [])
        same_tex = self.doc.textures == snap["textures"] and self.doc.lightmap_names == snap["lightmap_names"]
        self.doc.objects  = snap["objects"]
        self.doc.snias    = snap["snias"]
        self.doc.nodes    = snap["nodes"]
        self.doc.lights   = snap["lights"]
        self.doc.textures = snap["textures"]
        self.doc.lptas          = snap["lptas"]
        self.doc.actor_meshes   = snap["actor_meshes"]
        self.doc.pending_actors = list(snap["pending_actors"])
        self.doc.pending_tpl_chunks = list(snap["pending_tpl_chunks"])
        self.doc.lightmap_names = list(snap["lightmap_names"])
        for k, t in snap["tables"].items():
            setattr(self.doc, k, dict(t))
        for k, t in snap["plain"].items():
            setattr(self.doc, k, t)
        self._cins_key = self._campath_key = None
        self.hide_back(hid)
        label = snap["label"]
        self.selection = None
        self.selected = []
        self.face_sel = None
        self.vert_sel = None
        self.doc.dirty = True
        self.refresh_tree()
        for w in self.inspector.winfo_children():
            w.destroy()
        if same_tex:
            self.vp.adopt_lists(had, (self.doc.objects, self.doc.actor_meshes or []))
        else:
            self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        self.vm_back(keep)
        self.group_back(group)
        self.faces_back(marks)
        return label

    def undo(self):
        if not self._undo:
            self.log("Nothing to undo.")
            return
        entry = self._undo.pop()
        label = entry.get("label", "")
        self._redo.append(self._snapshot(label))
        self._restore(entry)
        self.log("Undo%s" % (": " + label if label else ""))

    def redo(self):
        if not self._redo:
            self.log("Nothing to redo. (Undo something first - Ctrl+Z, or "
                     "Edit \u25b8 Undo.)")
            return
        entry = self._redo.pop()
        label = entry.get("label", "")
        self._undo.append(self._snapshot(label))
        self._restore(entry)
        self.log("Redo%s" % (": " + label if label else ""))

    def clear_selection(self):
        self.selection = None
        self.selected = []
        for w in self.inspector.winfo_children():
            w.destroy()
        try:
            self.tree.selection_remove(self.tree.selection())
        except Exception:
            pass
        self.vp.request_redraw()

    def selected_entities(self):
        live = self._live_ids()
        if self.selected:
            keep = [e for e in self.selected if id(e) in live]
            if len(keep) != len(self.selected):
                self.selected = keep
                if self.selection is not None and id(self.selection) not in live:
                    self.selection = keep[-1] if keep else None
            if keep:
                return list(keep)
        if self.selection is not None and id(self.selection) not in live:
            self.selection = None
        return [self.selection] if self.selection else []

    def _live_ids(self):
        doc = self.doc
        ext = []
        try:
            ext = self.vp._external_meshes()
        except Exception:
            ext = []
        lists = (doc.objects, doc.snias, doc.lights, doc.actor_meshes or (),
                 ext, doc.nodes)
        stamp = (id(doc),) + tuple(
            (id(l), len(l), id(l[0]) if l else 0, id(l[-1]) if l else 0)
            for l in lists)
        hit = getattr(self, "_live_cache", None)
        if hit and hit[0] == stamp:
            return hit[1]
        ids = set()
        for lst in lists:
            ids.update(id(x) for x in lst)
        self._live_cache = (stamp, ids)
        return ids

    def _resolve_live(self, obj):
        if obj is None or id(obj) in self._live_ids():
            return obj
        nm = getattr(obj, "name", None)
        pools = {core.EdObject: self.doc.objects, core.EdSnia: self.doc.snias,
                 core.EdLight: self.doc.lights, core.EdNode: self.doc.nodes}
        for cls, pool in pools.items():
            if isinstance(obj, cls) and nm:
                for x in pool:
                    if x.name == nm:
                        return x
        if isinstance(obj, core.EdActorMesh):
            for x in (self.doc.actor_meshes or ()):
                if x.actor == obj.actor and x.node == obj.node:
                    return x
        return None

    def _cfg_path(self):
        return os.path.join(_HERE, "wr_lgedit_config.json")

    def _load_cfg_value(self, key, default=None, want=None, own_only=False):
        import json
        paths = [self._cfg_path()]
        if not own_only:
            paths.append(os.path.join(_HERE, "viewer_config.json"))
        for p in paths:
            try:
                with open(p) as fh:
                    c = json.load(fh)
                if key in c:
                    v = c[key]
                    if want is not None and not isinstance(v, want):
                        continue
                    return v
            except Exception:
                pass
        return default

    def _load_tex_root(self, key="tex_root"):
        import json
        for p in (self._cfg_path(), os.path.join(_HERE, "viewer_config.json")):
            try:
                with open(p) as fh:
                    c = json.load(fh)
                root = c.get(key)
                if not root and key == "tex_root":
                    root = c.get("tpl_dir")
                if root and os.path.isdir(root):
                    return root
            except Exception:
                pass
        return None

    def _save_cfg_value(self, key, val):
        import json
        cfg = {}
        try:
            with open(self._cfg_path()) as fh:
                cfg = json.load(fh) or {}
        except Exception:
            cfg = {}
        cfg[key] = val
        try:
            core.write_file(self._cfg_path(), json.dumps(cfg, indent=1).encode("utf-8"))
            return True
        except Exception:
            return False

    def keybind_dialog(self):
        win = tk.Toplevel(self.root)
        win.title("Keyboard shortcuts")
        win.configure(bg=THEME["bg_panel"])
        top = ttk.Frame(win)
        top.pack(fill="both", expand=True, padx=10, pady=10)

        ttk.Label(top, font=THEME["font_small"], text=(
            "Select a row, then press the combination you want.\n"
            "Matched by physical key, so they work on any layout.")
        ).pack(anchor="w", pady=(0, 8))

        cols = ("action", "key")
        tv = ttk.Treeview(top, columns=cols, show="tree headings", height=20)
        tv.heading("action", text="Action")
        tv.heading("key", text="Shortcut")
        tv.column("#0", width=120, stretch=False)
        tv.column("action", width=260, stretch=True)
        tv.column("key", width=150, stretch=False)
        sb = ttk.Scrollbar(top, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")

        rows = {}

        def refill():
            for iid in tv.get_children(""):
                tv.delete(iid)
            rows.clear()
            groups = {}
            for gid, act, label, _d in KEY_ACTIONS:
                groups.setdefault(gid, []).append((act, label))
            groups.setdefault("fly", []).extend(
                (a, lab) for a, lab, _d in FLY_ACTIONS)
            names = dict(KEY_GROUPS)
            names["fly"] = "Camera (hold right mouse)"
            for gid, gname in list(KEY_GROUPS) + [("fly", names["fly"])]:
                if gid not in groups:
                    continue
                gi = tv.insert("", "end", text=gname, open=True)
                for act, label in groups[gid]:
                    iid = tv.insert(gi, "end", text="",
                                    values=(label,
                                            key_label(self.keybinds.get(act))))
                    rows[iid] = act
        refill()

        side = ttk.Frame(win)
        state = {"arm": None}
        status = ttk.Label(side, font=THEME["font_small"], text="")

        def on_sel(_e=None):
            sel = tv.selection()
            act = rows.get(sel[0]) if sel else None
            state["arm"] = act
            if act:
                status.configure(text="Press a key for this action, "
                                      "or Backspace to unbind.")
            else:
                status.configure(text="")

        def on_key(e):
            act = state.get("arm")
            if not act:
                return "break"
            base = key_base(e)
            if not base or base in KEY_MODIFIER_KEYSYMS:
                return "break"
            if base == "BackSpace":
                self.set_keybind(act, None)
            else:
                tok = key_token(e, alt=bool(e.state & 0x20000))
                if tok is None:
                    return "break"
                self.set_keybind(act, tok)
            sel = tv.selection()
            refill()
            for iid, a in rows.items():
                if a == act:
                    tv.selection_set(iid)
                    tv.see(iid)
                    break
            status.configure(text="%s = %s" % (
                act, key_label(self.keybinds.get(act))))
            return "break"

        tv.bind("<<TreeviewSelect>>", on_sel)
        tv.bind("<KeyPress>", on_key)
        tv.bind("<Alt-KeyPress>", on_key)

        side.pack(fill="x", padx=10, pady=(0, 10))
        status.pack(side="left")

        def reset_all():
            if not messagebox.askyesno(
                    "Reset shortcuts",
                    "Put every shortcut back to its default?", parent=win):
                return
            self.keybinds = dict(DEFAULT_KEYBINDS)
            self.rebuild_keymap()
            self._save_cfg_keybinds()
            refill()
        ttk.Button(side, text="Close", command=win.destroy).pack(side="right")
        ttk.Button(side, text="Reset all", command=reset_all).pack(
            side="right", padx=(0, 6))
        try:
            win.transient(self.root)
            tv.focus_set()
        except Exception:
            pass

    def preferences_dialog(self):
        win = tk.Toplevel(self.root)
        win.title("Preferences")
        win.configure(bg=THEME["bg_panel"])
        frm = ttk.Frame(win)
        frm.pack(fill="both", expand=True, padx=10, pady=10)
        frm.columnconfigure(1, weight=1)

        ttk.Label(frm, text="Name for new SNIA anchors").grid(
            row=0, column=0, sticky="w")
        v = tk.StringVar(value=getattr(self, "anchor_prefix", None)
                         or core.ANCHOR_PREFIX_DEFAULT)
        e = tk.Entry(frm, textvariable=v, width=26, bg=THEME["bg_field"],
                     fg=THEME["fg_text"], insertbackground=THEME["fg_text"])
        e.grid(row=0, column=1, sticky="we", padx=(6, 0))
        ttk.Label(frm, text="Add \u25b8 SNIA anchor offers this, numbered.\n"
                            "Saber3D's own levels use S3D_Actor_*; the default\n"
                            "here is the Will Rock engine equivalent.",
                  font=THEME["font_small"], foreground=THEME["fg_dim"],
                  justify="left").grid(row=1, column=0, columnspan=2,
                                       sticky="w", pady=(2, 8))

        keep_auto = self.autosave_row(frm, 2)

        def save():
            keep_auto()
            nm = v.get().strip() or core.ANCHOR_PREFIX_DEFAULT
            self.anchor_prefix = nm
            ok = self._save_cfg_value("anchor_prefix", nm)
            self.log("New anchors will be named '%s...'%s"
                     % (nm, "" if ok else "  (could not write the config file)"))
            win.destroy()

        bar = ttk.Frame(frm)
        bar.grid(row=4, column=0, columnspan=2, sticky="we")
        ttk.Button(bar, text="Save", command=save).pack(side="left")
        ttk.Button(bar, text="Reset to default",
                   command=lambda: v.set(core.ANCHOR_PREFIX_DEFAULT)).pack(
            side="left", padx=4)
        ttk.Button(bar, text="Cancel", command=win.destroy).pack(side="right")
        win.bind("<Escape>", lambda e: win.destroy())

    def _save_tex_roots(self):
        import json
        cfg = {}
        try:
            with open(self._cfg_path()) as fh:
                cfg = json.load(fh) or {}
        except Exception:
            cfg = {}
        cfg["tex_root"] = self.tex_root
        cfg["tex_root_pct"] = self.tex_root_pct
        cfg["game_root"] = getattr(self, "game_root", None)
        cfg["music_folders"] = list(getattr(self, "_music_folders", ()) or ())
        try:
            core.write_file(self._cfg_path(), json.dumps(cfg, indent=1).encode("utf-8"))
        except Exception:
            pass

    def _style(self):
        st = ttk.Style()
        try:
            st.theme_use("clam")
        except Exception:
            pass
        self._apply_ttk_style(st)

    def _build_menu(self):
        m = tk.Menu(self.root)
        fm = tk.Menu(m, tearoff=0)
        fm.add_command(label="New level", command=self.on_new, accelerator="Ctrl+N")
        fm.add_command(label="Open .lg…", command=self.on_open, accelerator="Ctrl+O")
        fm.add_command(label="Save .lg…", command=self.on_save, accelerator="Ctrl+S")
        fm.add_separator()
        fm.add_command(label="Level projects (mods folder)…", command=self.projects_dialog)
        fm.add_command(label="Extra files…", command=self.extra_files_dialog)
        fm.add_separator()
        fm.add_command(label="Playtest level", command=self.on_playtest, accelerator="F5")
        fm.add_command(label="Play from here (start where the camera is)", command=self.play_from_here, accelerator="F6")
        fm.add_command(label="Playtest options…", command=self.playtest_options_dialog, accelerator="Shift+F5")
        fm.add_command(label="Open an earlier playtest copy…", command=self.open_old_playtest)
        fm.add_command(label="Open an autosaved copy…", command=self.autosave_pick)
        fm.add_command(label="Set playtest exe (box_test.exe)…", command=self.set_playtest_exe)
        fm.add_separator()
        fm.add_command(label="Quit", command=self.on_quit)
        m.add_cascade(label="File", menu=fm)

        em = tk.Menu(m, tearoff=0, postcommand=self._sync_edit_menu)
        em.add_command(label="Undo", command=self.undo, accelerator="Ctrl+Z")
        em.add_command(label="Redo", command=self.redo,
                       accelerator="Ctrl+Y / Ctrl+Shift+Z")
        em.add_separator()
        em.add_command(label="Copy", command=self.copy_selection,
                       accelerator="Ctrl+C")
        em.add_command(label="Paste", command=self.paste_clipboard,
                       accelerator="Ctrl+V")
        em.add_command(label="Delete", command=self.delete_selected,
                       accelerator="Del")
        self._edit_menu = em
        m.add_cascade(label="Edit", menu=em)

        gm = tk.Menu(m, tearoff=0)
        gm.add_command(label="Set game folder…", command=self.set_game_root)
        gm.add_command(label="Rescan textures", command=self.rescan_textures)
        m.add_cascade(label="Game", menu=gm)

        am = tk.Menu(m, tearoff=0)
        am.add_command(label="Add mesh box", command=self.add_box_dialog)
        am.add_command(label="Add domain trigger", command=self.add_domain_dialog)
        am.add_command(label="Draw a domain (click its corners)\u2026", command=self.draw_domain_dialog)
        am.add_command(label="Visibility rooms\u2026", command=self.vis_dialog)
        am.add_command(label="Water or lava\u2026", command=self.liquid_dialog)
        am.add_command(label="Cut out a shape (click its corners)\u2026", command=self.cut_dialog)
        am.add_command(label="Add a model (.tpl)\u2026", command=lambda: self.add_tpl_actor_dialog())
        am.add_command(label="Animate a model (.tpl)\u2026", command=self.animate_tpl_dialog)
        am.add_command(label="Add SNIA anchor", command=self.add_snia_dialog)
        am.add_command(label="Add item pickup…", command=self.add_pickup_dialog)
        am.add_command(label="Add light", command=self.add_light_dialog)
        am.add_command(label="Add shadow light (PROJ_SHD)", command=self.add_shadow_light)
        am.add_command(label="Add texture…", command=self.add_texture_dialog)
        am.add_command(label="New texture\u2026", command=lambda: self.new_texture_dialog())
        am.add_command(label="Text texture\u2026", command=lambda: self.text_texture_dialog())
        am.add_command(label="Plain coloured object\u2026", command=lambda: self.plain_color_dialog(True))
        am.add_command(label="Sound or sound domain\u2026", command=lambda: self.sound_browser(0))
        am.add_separator()
        am.add_command(label="Prefabs and parts (doors, lifts, breaking steps, scenery)\u2026",
                       command=self.parts_dialog)
        am.add_command(label="Import actor from library (.wra)…",
                       command=self.import_actor_dialog)
        am.add_command(label="Export actor to library (.wra)…",
                       command=self.export_actor_dialog)
        m.add_cascade(label="Add", menu=am)

        lvm = tk.Menu(m, tearoff=0)
        lvm.add_command(label="Scene properties / music…",
                        command=self.scene_props_dialog)
        lvm.add_command(label="Music preview…",
                        command=self.music_preview_dialog)
        lvm.add_command(label="Sounds and music (listen, add your own)\u2026",
                        command=lambda: self.sound_browser(0))
        lvm.add_separator()
        lvm.add_command(label="Build the key-unlocks-domains demo",
                        command=self.build_unlock_demo_cmd)
        m.add_cascade(label="Level", menu=lvm)

        om = tk.Menu(m, tearoff=0)
        self._fill_geometry_menu(om)
        m.add_cascade(label="Object", menu=om)

        selm = tk.Menu(m, tearoff=0)
        self._fill_select_menu(selm)
        m.add_cascade(label="Select", menu=selm)

        vm = tk.Menu(m, tearoff=0)
        vm.add_command(label="Frame all (F)", command=lambda: self.vp.frame_all())
        vm.add_command(label="Frame selection (G)", command=lambda: self.vp.frame_selection())
        vm.add_separator()
        for lbl, key in (("Top", "top"), ("Front", "front"),
                         ("Side", "side"), ("Iso", "iso")):
            vm.add_command(label=lbl, command=lambda k=key: self._set_view(k))
        vm.add_separator()
        vv_pre = getattr(self, "_view_vars", None) or {}
        self._view_vars = {
            "grid":    tk.BooleanVar(value=True),
            "domains": tk.BooleanVar(value=True),
            "snias":   tk.BooleanVar(value=True),
            "lights":  tk.BooleanVar(value=True),
            "actors":  tk.BooleanVar(value=True),
            "textures": tk.BooleanVar(value=True),
            "detail": tk.BooleanVar(value=False),
            "vertmode": tk.BooleanVar(value=False),
            "showverts": tk.BooleanVar(value=False),
            "cull":    tk.BooleanVar(value=False),
            "lightmap": tk.BooleanVar(value=False),
            "lm_mult": tk.BooleanVar(value=True),
            "preview": tk.BooleanVar(value=False),
            "gizmo_dim": tk.BooleanVar(value=True),
            "transp":  tk.BooleanVar(value=True),
            "nameflags": tk.BooleanVar(value=True),
            "isolate": tk.BooleanVar(value=False),
            "facing":  tk.BooleanVar(value=True),
            "dompick": tk.BooleanVar(value=False),
            "helpers": tk.BooleanVar(value=True),
            "fog": tk.BooleanVar(value=True),
            "cameras": tk.BooleanVar(value=True),
            "facemode": tk.BooleanVar(value=False),
            "frustum": tk.BooleanVar(value=True),
            "billboards": tk.BooleanVar(value=True),
            "trampolines": tk.BooleanVar(value=True),
            "exttpl": tk.BooleanVar(value=True),
            "exttplall": tk.BooleanVar(value=False),
            "itemspark": tk.BooleanVar(value=True),
            "probelight": tk.BooleanVar(value=True),
            "playerprev": tk.BooleanVar(value=False),
            "enemyfloor": tk.BooleanVar(value=False),
            "fxanim": tk.BooleanVar(value=False),
            "sfxpart": tk.BooleanVar(value=True),
            "volskin": tk.BooleanVar(value=False),
            "listen": tk.BooleanVar(value=False),
        }
        for _k, _on in self.rg_state().items():
            self._view_vars[_k] = tk.BooleanVar(value=_on)
        self._view_vars.update(vv_pre)
        V = self._view_vars
        vm.add_checkbutton(label="Grid (')", variable=V["grid"],
                           command=self._toggle_grid)
        if "handles" not in V:
            V["handles"] = tk.BooleanVar(value=bool(getattr(self, "show_handles", True)))
        vm.add_checkbutton(label="Move / rotate / scale handles", variable=V["handles"],
                           command=self._toggle_handles)
        vm.add_checkbutton(label="Domain volumes (V)", variable=V["domains"],
                           command=self._toggle_domains)
        vm.add_checkbutton(label="SNIA anchor gizmos (H)", variable=V["snias"],
                           command=self._toggle_snias)
        vm.add_checkbutton(label="Light gizmos (L)", variable=V["lights"],
                           command=self._toggle_lights)
        vm.add_checkbutton(label="LPTA actors (K)", variable=V["actors"],
                           command=self._toggle_actors)
        vm.add_checkbutton(label="Helper meshes as volumes (nav areas, splines)",
                           variable=V["helpers"], command=self._toggle_helpers)
        vm.add_checkbutton(label="Ground fog volumes (lava, water)",
                           variable=V["fog"], command=self._toggle_fog)
        vm.add_checkbutton(label="Cutscene camera + path",
                           variable=V["cameras"], command=self._toggle_cameras)
        vm.add_checkbutton(label="Billboards face the camera (&bb, tree leaves)",
                           variable=V["billboards"],
                           command=self._toggle_billboards)
        vm.add_checkbutton(label="Trampoline and catapult throws",
                           variable=V["trampolines"],
                           command=self._toggle_trampolines)
        vm.add_checkbutton(
            label="Effects from the game folder (sfx_* templates)",
            variable=V["exttpl"], command=self._toggle_ext_tpl)
        vm.add_checkbutton(
            label="   ...and the pickups and enemies too (rough)",
            variable=V["exttplall"], command=self._toggle_ext_tpl_scope)
        vm.add_checkbutton(
            label="   ...with a pickup's sparkle (wrITEM_SPARKS)",
            variable=V["itemspark"], command=self._toggle_item_spark)
        vm.add_checkbutton(
            label="   ...lit by the floor's baked lightmap",
            variable=V["probelight"], command=self._toggle_probe_light)
        vm.add_command(label="Template pose (animation frame)...",
                       command=self.ext_tpl_frame_dialog)
        vm.add_checkbutton(
            label="Player model on start_pos (feet on the floor)",
            variable=V["playerprev"], command=self._toggle_player_preview)
        vm.add_checkbutton(
            label="Enemies stand on the floor (feet on the floor)",
            variable=V["enemyfloor"], command=self._toggle_enemy_floor)
        _skm = tk.Menu(vm, tearoff=0)
        self._player_skin_var = tk.IntVar(value=0)
        try:
            import wr_runtime as _RTS
            _skins = _RTS.PLAYER_SKINS
        except Exception:
            _skins = ()
        for _i, (_ui, _nm, _node, _sw) in enumerate(_skins):
            _skm.add_radiobutton(
                label="%s  (%s)" % (_nm, _ui), value=_i,
                variable=self._player_skin_var,
                command=lambda i=_i: self.set_player_skin(i))
        vm.add_cascade(label="   ...player skin", menu=_skm)
        vm.add_checkbutton(label="Animate effect textures (flame, skull)",
                           variable=V["fxanim"], command=self._toggle_fx_anim)
        vm.add_checkbutton(
            label="Effect particles (portal fire, statue lightning)",
            variable=V["sfxpart"], command=self._toggle_sfx_particles)
        vm.add_checkbutton(label="Lava/water actors as coloured volumes",
                           variable=V["volskin"], command=self._toggle_volskin)
        vm.add_command(label="Domains: declutter\u2026",
                       command=self.domain_view_dialog)
        vm.add_separator()
        for _k, _lab in (("ranges", "Ranges of the selection (door, sound, light, kill...)"),
                         ("ranges_all", "   ...of everything in the level"),
                         ("links", "Links of the selection (what it triggers, what triggers it)"),
                         ("links_all", "   ...of everything in the level"),
                         ("sizes", "Size of the selection, distance between two things")):
            vm.add_checkbutton(label=_lab, variable=V[_k], command=lambda k=_k: self.rg_toggle(k))
        vm.add_command(label="Player size marker here (on / off)", command=self.rg_player_marker)
        vm.add_checkbutton(label="Hear the level while flying", variable=V["listen"],
                           command=lambda: self.snd_listen(bool(self._view_vars["listen"].get())))
        vm.add_separator()
        vm.add_checkbutton(label="Dim unselected gizmos", variable=V["gizmo_dim"],
                           command=self._toggle_gizmo_dim)
        vm.add_command(label="Gizmo size…", command=self.gizmo_size_dialog)
        vm.add_command(label="Texture memory…", command=self.texture_budget_dialog)
        vm.add_separator()
        vm.add_checkbutton(label="Texture transparency (Shift+T)", variable=V["transp"],
                           command=self._toggle_transparency)
        vm.add_checkbutton(label="Object-name flags: &ln, &ds (Shift+N)",
                           variable=V["nameflags"], command=self._toggle_nameflags)
        vm.add_checkbutton(label="SNIA facing arrows", variable=V["facing"],
                           command=self._toggle_facing)
        vm.add_checkbutton(label="Pick DOMAINS only (Shift+D)",
                           variable=V["dompick"],
                           command=self._toggle_domain_pick)
        vm.add_separator()
        vm.add_checkbutton(label="Textures (T)", variable=V["textures"],
                           command=self._toggle_textures)
        vm.add_checkbutton(label="Detail textures (2nd pass)",
                           variable=V["detail"], command=self._toggle_detail)
        vm.add_checkbutton(label="Face culling (U) - match the game",
                           variable=V["cull"], command=self._toggle_cull)
        vm.add_checkbutton(label="Skip what is off screen (frustum culling)",
                           variable=V["frustum"],
                           command=self._toggle_frustum_cull)
        vm.add_checkbutton(label="Lightmap (M)", variable=V["lightmap"],
                           command=self._toggle_lightmap)
        vm.add_checkbutton(label="Lightmap multiply / baked shading (N)",
                           variable=V["lm_mult"],
                           command=self._toggle_lightmap_multiply)
        vm.add_command(label="Lightmap strength…",
                       command=self.lightmap_mix_dialog)
        vm.add_checkbutton(label="Preview level lights (Shift+L)",
                           variable=V["preview"],
                           command=self._toggle_light_preview)
        vm.add_separator()
        vm.add_command(label="Hide the selection", command=self.hide_selected, accelerator="Ctrl+H")
        vm.add_command(label="Show only the selection", command=self.hide_others, accelerator="Shift+H")
        vm.add_command(label="Show everything hidden", command=self.hide_none, accelerator="Alt+H")
        vm.add_separator()
        vm.add_command(label="Camera views…", command=self.views_dialog, accelerator="Ctrl+`")
        vm.add_command(label="Camera settings (FOV, clipping, speeds)…",
                       command=self.camera_settings_dialog)
        vm.add_command(label="Reset view (if objects vanish)",
                       command=self.reset_view_flags)
        vm.add_separator()
        vm.add_command(label="Set image-texture folder…", command=self.set_texture_folder)
        vm.add_command(label="Set .pct texture folder…", command=self.set_texture_folder_pct)
        m.add_cascade(label="View", menu=vm)

        am = tk.Menu(m, tearoff=0)
        am.add_command(label="Add moving object…", command=self.add_moving_object)
        am.add_command(label="Add cinematic camera…", command=self.add_cinematic)
        am.add_separator()
        am.add_command(label="Frame the LPTA actors", command=self.frame_actors_cmd,
                       accelerator="Shift+A")
        am.add_checkbutton(label="Show ONLY the LPTA actors",
                           variable=V["isolate"], command=self._toggle_isolate)
        am.add_separator()
        am.add_command(label="Convert selection to LPTA actor…",
                       command=self.object_to_lpta_dialog)
        am.add_command(label="Make buttons, lifts, altars and more…", command=self.maker_dialog)
        am.add_command(label="Water or lava…", command=self.liquid_dialog)
        am.add_command(label="Particles: smoke, steam, fire, sparks…", command=self.particle_dialog)
        am.add_command(label="Running lights…", command=self.runway_dialog)
        am.add_command(label="Connect what is selected (what it starts)…", command=self.connect_dialog)
        am.add_command(label="My own messages…", command=self.messages_dialog)
        am.add_command(label="All the game's texts and voice lines…", command=self.texts_dialog)
        am.add_command(label="Mixed enemy wave…", command=self.wave_dialog)
        am.add_command(label="Make a swinging door…", command=self.door_dialog)
        am.add_command(label="Match animation to sound…", command=self.sound_sync_dialog)
        am.add_command(label="Turn an LPTA actor or .tpl model into objects…",
                       command=self.lpta_to_object_cmd)
        am.add_command(label="Light from the floor under it", command=self.floor_light_selected)
        am.add_command(label="Full brightness (undo floor light)", command=lambda: self.floor_light_selected(False))
        am.add_command(label="Actor parts (delete, rename, move, add)\u2026",
                       command=self.actor_parts_dialog)
        am.add_separator()
        am.add_command(label="Day and night\u2026", command=self.daynight_dialog)
        am.add_separator()
        am.add_command(label="Animate parts (pose & key)…", command=self.pose_editor,
                       accelerator="F9")
        am.add_command(label="Keyframe editor (raw tracks)…", command=self.keyframe_editor)
        am.add_separator()
        am.add_command(label="Preview animation…", command=self.animation_dialog)
        am.add_command(label="Preview domain unlocks…",
                       command=self.unlock_preview_dialog)
        am.add_command(label="Cinematic camera editor (keyframes)…  F7", command=self.cine_editor)
        am.add_command(label="Links: who targets whom…", command=self.link_tree)
        am.add_command(label="Cinematic camera: view the level's path…", command=self.cinema_dialog)
        am.add_command(label="Add cinematic camera…",
                       command=self.add_cinema_dialog)
        am.add_command(label="Play the selected actor",
                       command=self.preview_selected_actor)
        am.add_command(label="Play every animation in the level…",
                       command=self.play_level_dialog)
        am.add_command(label="Animation start frame…",
                       command=self.anim_start_frame_dialog)
        am.add_command(label="Stop preview", command=self.stop_preview)
        m.add_cascade(label="Actors", menu=am)

        lm = tk.Menu(m, tearoff=0)
        lm.add_command(label="Bake lightmap (whole level)…",
                       command=self.bake_lightmap_dialog)
        lm.add_command(label="Bake edited / new objects only…",
                       command=self.bake_incremental_dialog)
        lm.add_separator()
        lm.add_command(label="Day and night\u2026", command=self.daynight_dialog)
        lm.add_command(label="Export lightmap .pct only…",
                       command=self.export_lightmap_pct)
        lm.add_separator()
        lm.add_command(label="Remove lightmaps from level", command=self.remove_lightmaps)
        lm.add_separator()
        lm.add_command(label="What can I edit in this level?",
                       command=self.editability_report)
        m.add_cascade(label="Lightmap", menu=lm)

        tm = tk.Menu(m, tearoff=0)
        tm.add_command(label="Validate level", command=self.validate_level_cmd,
                       accelerator="F8")
        tm.add_command(label="Check script references (orphans)",
                       command=self.check_references_cmd)
        tm.add_command(label="Why is my trigger not firing?…",
                       command=self.trigger_check_cmd)
        tm.add_command(label="Check models (.tpl)…", command=self.model_check_dialog)
        tm.add_command(label="Rebuild collision", command=self.rebuild_collision)
        tm.add_separator()
        tm.add_command(label="Optimise texture list…",
                       command=self.optimize_textures_dialog)
        tm.add_command(label="Find and replace texture…",
                       command=self.replace_texture_dialog)
        tm.add_separator()
        tm.add_command(label="Add an AI encounter…",
                       command=self.insert_enemy_dialog)
        tm.add_command(label="Scripting reference…",
                       command=lambda: self.scripting_reference())
        tm.add_separator()
        tm.add_command(label="Themes…", command=self.theme_dialog)
        tm.add_command(label="Keyboard shortcuts…",
                       command=self.keybind_dialog)
        tm.add_command(label="Animation start frame…",
                       command=self.anim_start_frame_dialog)
        tm.add_command(label="Preferences…", command=self.preferences_dialog)
        m.add_cascade(label="Tools", menu=tm)

        hm = tk.Menu(m, tearoff=0)
        hm.add_command(label="Start here - what do I do?",
                       command=self._getting_started)
        hm.add_command(label="Effect classes (what each one needs)…",
                       command=self.effect_reference)
        hm.add_separator()
        hm.add_command(label="Controls / help", command=self._help)
        hm.add_separator()
        hm.add_command(label="Scripting reference…", accelerator="F1",
                       command=lambda: self.scripting_reference())
        hm.add_command(label="  Sections and keys",
                       command=lambda: self.scripting_reference("SECTIONS"))
        hm.add_command(label="  Enemy classes",
                       command=lambda: self.scripting_reference("ai_"))
        hm.add_command(label="  Item / pickup TPLs",
                       command=lambda: self.scripting_reference("item_"))
        hm.add_command(label="  Commands",
                       command=lambda: self.scripting_reference("COMMANDS"))
        hm.add_command(label="  How the pieces connect",
                       command=lambda: self.scripting_reference("HOW THE PIECES"))
        m.add_cascade(label="Help", menu=hm)
        self.menubar = MenuBar(self.root, m)

    def _build_layout(self):
        outer = ttk.Frame(self.root)
        outer.pack(fill="both", expand=True)

        self.toolbars = ttk.Frame(outer)
        self.toolbars.pack(side="top", fill="x")

        tb0 = FlowFrame(self.toolbars)
        tb0.pack(side="top", fill="x")
        tb0.add(ttk.Label(tb0, text="Tool:"))
        self._tool_btns = {}
        for key, label in (("select", "Select (1)"), ("move", "Move (2)"),
                           ("rotate", "Rotate (3)"), ("scale", "Scale (4)")):
            b = ttk.Button(tb0, text=label, width=11,
                           command=lambda k=key: self.set_tool(k))
            tb0.add(b)
            self._tool_btns[key] = b
        if SHOW_AXIS_BUTTONS:
            tb0.add(ttk.Label(tb0, text="Axis:"), gap=10)
        self._axis_btns = {}
        for key, label in (("xz", "X/Z (X)"), ("y", "Y (Y)")):
            b = ttk.Button(tb0, text=label, width=8,
                           command=lambda k=key: self.set_axis(k))
            if SHOW_AXIS_BUTTONS:
                tb0.add(b)
            self._axis_btns[key] = b
        if SHOW_AXIS_BUTTONS:
            tb0.add(ttk.Label(tb0, text="Stretch:"), gap=10)
        self._sax_btns = {}
        for key, label in (("all", "Uniform"), ("x", "X"), ("y", "Y"),
                           ("z", "Z"), ("xz", "XZ")):
            b = ttk.Button(tb0, text=label, width=7 if key == "all" else 4,
                           command=lambda k=key: self.set_scale_axis(k))
            if SHOW_AXIS_BUTTONS:
                tb0.add(b)
            self._sax_btns[key] = b
        self.own_axes_var = tk.BooleanVar(value=self.own_axes_on)
        tb0.add(ttk.Checkbutton(tb0, text="Own axes", variable=self.own_axes_var, command=self.toggle_own_axes), gap=10)
        tb0.add(ttk.Label(tb0, text="Rot:"), gap=10)
        self._rax_btns = {}
        for key, label in (("x", "X"), ("y", "Y"), ("z", "Z")):
            b = ttk.Button(tb0, text=label, width=3,
                           command=lambda k=key: self.set_rot_axis(k))
            tb0.add(b)
            self._rax_btns[key] = b
        self.edge_axis_on = bool(self._load_cfg_value("edge_axis_on", False))
        self.edge_axis_var = tk.BooleanVar(value=self.edge_axis_on)
        tb0.add(ttk.Checkbutton(tb0, text="Pick edge", variable=self.edge_axis_var, command=self.toggle_edge_axis))
        tb0.add(ttk.Label(tb0, text="Step°"), gap=6)
        self.rot_snap_var = tk.StringVar(value="45")
        rs = ttk.Combobox(tb0, textvariable=self.rot_snap_var, width=5,
                          values=("0", "5", "15", "22.5", "30", "45", "90"))
        tb0.add(rs)
        rs.bind("<<ComboboxSelected>>", lambda ev: self._apply_rot_snap())
        rs.bind("<Return>", lambda ev: self._apply_rot_snap())

        tb = FlowFrame(self.toolbars)
        tb.pack(side="top", fill="x")

        grp = ttk.Frame(tb0)
        self.snap_on_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(grp, text="Snap", variable=self.snap_on_var,
                        command=self._apply_snap).pack(side="left")
        self.snap_var = tk.StringVar(value="1")
        e = ttk.Combobox(grp, textvariable=self.snap_var, width=4,
                         values=SNAP_STEPS)
        e.pack(side="left", padx=(2, 0))
        self._snap_combo = e
        for ev_name in ("<<ComboboxSelected>>", "<Return>", "<FocusOut>"):
            e.bind(ev_name, lambda ev: self._apply_snap())
        e.bind("<MouseWheel>", lambda ev: (self._step_snap(1 if ev.delta > 0 else -1), "break")[1])
        ttk.Button(grp, text="½", width=2,
                   command=lambda: self._step_snap(-1)).pack(side="left", padx=(2, 0))
        ttk.Button(grp, text="×2", width=2,
                   command=lambda: self._step_snap(1)).pack(side="left")
        gb = ttk.Menubutton(grp, text="Grid", width=12)
        gb["menu"] = self.grid_fit_menu(grp, gb)
        gb.pack(side="left", padx=(4, 0))
        ttk.Label(grp, text="Nudge").pack(side="left", padx=(6, 2))
        self.nudge_var = tk.StringVar(value="= snap")
        en = ttk.Combobox(grp, textvariable=self.nudge_var, width=6,
                          values=("= snap", "0.1", "0.25", "0.5", "1", "2",
                                  "5", "10", "25", "50", "100"))
        en.pack(side="left")
        for ev_name in ("<<ComboboxSelected>>", "<Return>", "<FocusOut>"):
            en.bind(ev_name, lambda ev: self._apply_nudge())
        grp.update_idletasks()
        tb0.add(grp, gap=18)
        prim_mb = ttk.Menubutton(tb, text="＋ Mesh", width=7)
        prim_menu = tk.Menu(prim_mb, tearoff=0)
        for kind in ("box", "plane", "cylinder", "cone", "sphere", "disc", "tube",
                     "battlements", "stairs", "spiral stairs", "arch"):
            prim_menu.add_command(label=kind.capitalize(),
                                  command=lambda k=kind: self.add_primitive_dialog(k))
        prim_menu.add_separator()
        prim_menu.add_command(label="Edit primitive (rebuild with new settings)…",
                              command=self.edit_primitive)
        prim_menu.add_separator()
        prim_menu.add_command(label="Import mesh (.obj / .fbx)…",
                              command=self.import_obj_dialog)
        prim_mb["menu"] = prim_menu
        tb.add(prim_mb)
        for txt, cmd in (("＋ Domain", self.add_domain_dialog),
                         ("＋ Actor", self.add_actor_dialog),
                         ("＋ SNIA", self.add_snia_dialog),
                         ("＋ Light", self.add_light_dialog)):
            tb.add(ttk.Button(tb, text=txt, command=cmd, width=9))

        geo_mb = ttk.Menubutton(tb, text="Geometry", width=9)
        geo_menu = tk.Menu(geo_mb, tearoff=0)
        self._fill_geometry_menu(geo_menu)
        geo_mb["menu"] = geo_menu
        tb.add(geo_mb, gap=10)
        for txt, cmd in (("Array…", self.array_dialog),
                         ("Mirror…", self.mirror_dialog),
                         ("Align…", self.align_dialog),
                         ("Dup ×N…", self.place_copies_dialog)):
            tb.add(ttk.Button(tb, text=txt, command=cmd, width=9))

        sel_mb = ttk.Menubutton(tb, text="Select", width=7)
        sel_menu = tk.Menu(sel_mb, tearoff=0)
        self._fill_select_menu(sel_menu)
        sel_mb["menu"] = sel_menu
        tb.add(sel_mb, gap=10)

        for txt, cmd in (("Frame", lambda: self.vp.frame_all()),
                         ("Top", lambda: self._set_view("top")),
                         ("Iso", lambda: self._set_view("iso"))):
            tb.add(ttk.Button(tb, text=txt, command=cmd, width=7), gap=10 if txt == "Frame" else 0)

        self._toolstrips = (tb0, tb)
        self.root.after_idle(self._reflow_toolbars)
        self.root.after(120, self._reflow_toolbars)

        self.split = ttk.PanedWindow(outer, orient="horizontal")
        self.split.pack(fill="both", expand=True)

        left = ttk.Frame(self.split)
        self.vp = Viewport(left, self)
        self.vp.pack(side="top", fill="both", expand=True)
        try:
            _camcfg = self._load_cfg_value("camera", want=dict, own_only=True)
            if _camcfg:
                self.apply_camera_settings(_camcfg)
        except Exception:
            pass

        right = ttk.Frame(self.split)

        self.split.add(left, weight=1)
        self.split.add(right, weight=0)

        def _init_sash(_e=None):
            try:
                w = self.split.winfo_width()
                if w < 600:
                    return
                self.split.sashpos(0, max(320, w - self.panel_width))
                self.split.unbind("<Configure>", self._sash_bind)
                self._sash_bind = None
            except Exception:
                pass
        self._sash_bind = self.split.bind("<Configure>", _init_sash, add="+")
        self.root.after(200, _init_sash)

        logf = ttk.Frame(right)
        logf.pack(side="bottom", fill="x", padx=6, pady=(0, 6))
        ttk.Label(right, text="LOG", font=THEME["font_head"]).pack(
            side="bottom", anchor="w", padx=6)
        logsb = ttk.Scrollbar(logf, orient="vertical")
        logsb.pack(side="right", fill="y")
        self.logbox = tk.Text(logf, height=8, bg=THEME["bg_panel2"],
                              fg=THEME["fg_dim"], font=THEME["font_small"],
                              borderwidth=0, wrap="word",
                              yscrollcommand=logsb.set)
        self.logbox.pack(side="left", fill="both", expand=True)
        logsb.configure(command=self.logbox.yview)

        self.side_tabs = ttk.Notebook(right)
        self.side_tabs.pack(side="top", fill="both", expand=True)
        lvl_tab = ttk.Frame(self.side_tabs)
        self.side_tabs.add(lvl_tab, text="Level")
        tex_tab = ttk.Frame(self.side_tabs)
        self.side_tabs.add(tex_tab, text="Textures")
        self.texpanel = TexturePanel(tex_tab, self)
        self.texpanel.pack(fill="both", expand=True)
        obj_tab = ttk.Frame(self.side_tabs)
        self.side_tabs.add(obj_tab, text="Objects")
        self.objpanel = ObjectPanel(obj_tab, self)
        self.objpanel.pack(fill="both", expand=True)

        right = lvl_tab
        panes = ttk.PanedWindow(right, orient="vertical")
        panes.pack(fill="both", expand=True, padx=6, pady=(0, 2))
        tree_wrap = ttk.Frame(panes)
        panes.add(tree_wrap, weight=2)
        self.build_search(tree_wrap)
        self.tree = ttk.Treeview(tree_wrap, height=12, show="tree")
        tree_sb = ttk.Scrollbar(tree_wrap, orient="vertical",
                                command=self.tree.yview)
        self.tree.configure(yscrollcommand=tree_sb.set)
        tree_sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self.tree.bind("<Control-Double-Button-1>", lambda _e: "break")

        def _tree_wheel(e):
            self.tree.yview_scroll(-3 if (getattr(e, "delta", 0) > 0
                                          or getattr(e, "num", 0) == 4)
                                   else 3, "units")
            return "break"
        for _seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.tree.bind(_seq, _tree_wheel)

        insp_outer = ttk.Frame(panes)
        panes.add(insp_outer, weight=3)
        ttk.Label(insp_outer, text="INFO",
                  font=THEME["font_head"]).pack(anchor="w", pady=(4, 0))
        insp_wrap = ttk.Frame(insp_outer)
        insp_wrap.pack(fill="both", expand=True)
        insp_canvas = tk.Canvas(insp_wrap, bg=THEME["bg_panel"], highlightthickness=0,
                                borderwidth=0)
        insp_scroll = ttk.Scrollbar(insp_wrap, orient="vertical",
                                    command=insp_canvas.yview)
        insp_canvas.configure(yscrollcommand=insp_scroll.set)
        insp_scroll.pack(side="right", fill="y")
        insp_canvas.pack(side="left", fill="both", expand=True)
        self.inspector = ttk.Frame(insp_canvas)
        _win = insp_canvas.create_window((0, 0), window=self.inspector, anchor="nw")

        _last = {"box": None, "w": -1}

        def _resize(_e=None):
            box = insp_canvas.bbox("all")
            if box != _last["box"]:
                _last["box"] = box
                insp_canvas.configure(scrollregion=box)
            w = insp_canvas.winfo_width()
            if w != _last["w"]:
                _last["w"] = w
                insp_canvas.itemconfigure(_win, width=w)
        self.inspector.bind("<Configure>", _resize)
        insp_canvas.bind("<Configure>", _resize)

        def _wheel(e):
            insp_canvas.yview_scroll(-1 if (getattr(e, "delta", 0) > 0
                                            or getattr(e, "num", 0) == 4)
                                     else 1, "units")
            return "break"
        for _seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            insp_canvas.bind(_seq, _wheel)
        self._insp_wheel = _wheel
        self._insp_canvas = insp_canvas


    def _reflow_toolbars(self):
        for strip in getattr(self, "_toolstrips", ()):
            try:
                strip.reflow(strip.winfo_width() or self.root.winfo_width())
            except Exception:
                pass

    def _typing(self):
        try:
            w = self.root.focus_get()
        except Exception:
            return False
        return isinstance(w, (tk.Entry, tk.Text, ttk.Entry, ttk.Combobox))

    def _guard(self, fn):
        def _h(e=None):
            if self._typing():
                return
            fn()
            return "break"
        return _h

    def _ctrl_actions(self):
        return {
            ("n", False): self.on_new,
            ("o", False): self.on_open,
            ("s", False): self.on_save_instant,
            ("s", True):  self.on_save,
            ("z", False): self.undo,
            ("z", True):  self.redo,
            ("y", False): self.redo,
            ("y", True):  self.redo,
        }

    def _on_ctrl_key(self, e):
        k = (e.keysym or "").lower()
        shift = bool(e.state & 0x0001)
        fn = self._ctrl_actions().get((k, shift))
        if fn is None:
            return None
        fn()
        return "break"

    def _sync_edit_menu(self):
        em = getattr(self, "_edit_menu", None)
        if em is None:
            return
        try:
            u = self._undo[-1]["label"] if self._undo else ""
            r = self._redo[-1]["label"] if self._redo else ""
            em.entryconfigure(0, label="Undo" + (" " + u if u else ""),
                              state=("normal" if self._undo else "disabled"))
            em.entryconfigure(1, label="Redo" + (" " + r if r else ""),
                              state=("normal" if self._redo else "disabled"))
        except Exception:
            pass

    def apply_inspector(self):
        fn = getattr(self, "_current_apply", None)
        if fn is None:
            self.log("Nothing to apply - no entity selected.")
            return
        try:
            fn()
        except Exception as e:
            messagebox.showerror("Apply failed", str(e))
            return
        nm = getattr(getattr(self, "selection", None), "name", None)
        self.log("Applied changes to '%s'." % nm if nm else "Applied changes.")

    def _key_handlers(self):
        return {
            "new": self.on_new, "open": self.on_open,
            "play_here": self.play_from_here, "hide_sel": self.hide_selected, "hide_others": self.hide_others,
            "hide_none": self.hide_none, "views": self.views_dialog,
            **{"view_go_%d" % i: lambda i=i: self.view_go(i - 1) for i in range(1, 5)},
            **{"view_keep_%d" % i: lambda i=i: self.view_keep(i - 1) for i in range(1, 5)},
            "save": self.on_save_instant, "playtest": self.on_playtest, "playtest_opts": self.playtest_options_dialog, "save_as": self.on_save,
            "undo": self.undo, "redo": self.redo, "redo_alt": self.redo,
            "copy": self.copy_selection, "paste": self.paste_clipboard,
            "delete": self.delete_selected,
            "apply_inspector": self.apply_inspector,
            "duplicate": self.place_copies_dialog,
            "cine_editor": self.cine_editor, "join": self.join_selected, "separate": self.separate_selected,
            "mirror": self.mirror_dialog,
            "tool_select": lambda: self.set_tool("select"),
            "tool_move": lambda: self.set_tool("move"),
            "tool_rotate": lambda: self.set_tool("rotate"),
            "tool_scale": lambda: self.set_tool("scale"),
            "axis_xz": lambda: self.set_axis("xz"),
            "axis_y": lambda: self.set_axis("y"),
            "scale_x": lambda: self.set_scale_axis("x"),
            "scale_y": lambda: self.set_scale_axis("y"),
            "scale_z": lambda: self.set_scale_axis("z"),
            "scale_all": lambda: self.set_scale_axis("all"),
            "rot_x": lambda: self.set_rot_axis("x"),
            "rot_y": lambda: self.set_rot_axis("y"),
            "rot_z": lambda: self.set_rot_axis("z"),
            "select_all": self.select_all,
            "select_similar": self.select_similar,
            "find_focus": self.find_focus,
            "select_pattern": self.select_by_pattern_dialog,
            "pick_domains": self._toggle_domain_pick,
            "face_mode": self._toggle_face_mode,
            "vert_mode": self._toggle_vert_mode,
            "uv_editor": self.uv_editor,
            "frame_all": lambda: self.vp.frame_all(),
            "frame_sel": lambda: self.vp.frame_selection(),
            "frame_actors": self.frame_actors_cmd,
            "toggle_domains": self._toggle_domains,
            "toggle_billboards": self._toggle_billboards,
            "domain_declutter": self.domain_view_dialog,
            "toggle_textures": self._toggle_textures,
            "toggle_cull": self._toggle_cull,
            "toggle_lights": self._toggle_lights,
            "light_preview": self._toggle_light_preview,
            "toggle_snias": self._toggle_snias,
            "toggle_actors": self._toggle_actors,
            "toggle_lm": self._toggle_lightmap,
            "toggle_lm_mult": self._toggle_lightmap_multiply,
            "toggle_transp": self._toggle_transparency,
            "toggle_flags": self._toggle_nameflags,
            "toggle_grid": self._toggle_grid,
            "snap_smaller": lambda: self._step_snap(-1),
            "snap_bigger": lambda: self._step_snap(1),
            "snap_toggle": self.toggle_grid_snap,
            "snap_to_grid": self.snap_selection_to_grid,
            "grid_fit": self.grid_fit_selection,
            "nudge_left": lambda: self._nudge(-1, 0, 0),
            "nudge_right": lambda: self._nudge(1, 0, 0),
            "nudge_fwd": lambda: self._nudge_fwd(-1),
            "nudge_back": lambda: self._nudge_fwd(1),
            "nudge_up": lambda: self._nudge(0, 1, 0),
            "nudge_down": lambda: self._nudge(0, -1, 0),
            "validate": self.validate_level_cmd,
            "keyframes": self.pose_editor,
            "reference": self.scripting_reference,
        }

    NO_GUARD_ACTIONS = {"save", "save_as", "undo", "redo", "redo_alt",
                        "new", "open", "apply_inspector"}

    def rebuild_keymap(self):
        self._keymap = {}
        for act, tok in (self.keybinds or {}).items():
            if tok:
                self._keymap[tok] = act
        self._fly_map = {}
        for act, _lab, _dflt in FLY_ACTIONS:
            tok = (self.keybinds or {}).get(act)
            if tok:
                self._fly_map[tok] = act
        vp = getattr(self, "vp", None)
        if vp is not None:
            vp.fly_map = self._fly_map

    def _bind_keys(self):
        self.root.bind("<KeyPress>", self._dispatch_key)
        self.root.bind("<Alt-KeyPress>", lambda e: self._dispatch_key(e, alt=True))
        self.rebuild_keymap()
        self.set_tool("select")
        self.set_scale_axis("all")
        self.set_rot_axis("y")
        if self.game_root:
            try:
                self.set_game_root(self.game_root, quiet=True)
            except Exception:
                pass

    def _dispatch_key(self, e, alt=False):
        tok = key_token(e, alt=alt)
        if tok is None:
            return None
        hook = getattr(self, "pose_key_hook", None)
        if (hook is not None and tok in ("k", "shift+k") and not self._typing()
                and not getattr(self.vp, "_modal", None)):
            try:
                hook(tok == "shift+k")
            except Exception:
                self.log("Pose key failed:\n%s" % traceback.format_exc())
            return "break"
        if self.stamp is not None and not self._typing() and self.stamp_key(tok):
            return "break"
        if not self._typing() or getattr(self.vp, "_modal", None):
            try:
                if self.em_key(tok):
                    return "break"
            except Exception:
                self.log("Edit mode key %s failed:\n%s" % (key_label(tok), traceback.format_exc()))
                return "break"
        act = (getattr(self, "_keymap", None) or {}).get(tok)
        if act is None:
            return None
        if self._typing() and act not in self.NO_GUARD_ACTIONS:
            return None
        fn = self._key_handlers().get(act)
        if fn is None:
            return None
        try:
            fn()
        except Exception:
            self.log("Shortcut %s failed:\n%s" % (key_label(tok),
                                                  traceback.format_exc()))
        return "break"

    def _load_keybinds(self):
        saved = self._load_cfg_value("ui_keybinds", {}, want=dict,
                                     own_only=True) or {}
        binds = dict(DEFAULT_KEYBINDS)
        for k, v in saved.items():
            if k in DEFAULT_KEYBINDS and (v is None or isinstance(v, str)):
                binds[k] = v or None
        return binds

    def set_keybind(self, action, token):
        if token:
            for a, t in list(self.keybinds.items()):
                if t == token and a != action:
                    self.keybinds[a] = None
        self.keybinds[action] = token or None
        self.rebuild_keymap()
        self._save_cfg_keybinds()

    def _save_cfg_keybinds(self):
        diff = {a: t for a, t in self.keybinds.items()
                if t != DEFAULT_KEYBINDS.get(a)}
        try:
            self._save_cfg_value("ui_keybinds", diff)
        except Exception:
            pass

    def _nudge_fwd(self, sign):
        if self.axis_mode == "y":
            self._nudge(0, -sign, 0)
        else:
            self._nudge(0, 0, sign)

    def toggle_own_axes(self):
        self.own_axes_on = bool(self.own_axes_var.get())
        self._save_cfg_value("own_axes_on", self.own_axes_on)
        self.build_inspector()
        self.vp.request_redraw()
        self.log("Stretch follows the object's own directions." if self.own_axes_on
                 else "Stretch follows the world's X / Y / Z: a tilted object gets slanted.")

    def set_scale_axis(self, mode):
        self.scale_axis = mode
        for k, b in getattr(self, "_sax_btns", {}).items():
            try:
                b.state(["pressed"] if k == mode else ["!pressed"])
            except Exception:
                pass
        names = {"all": "uniform", "x": "X only", "y": "Y only",
                 "z": "Z only", "xz": "X+Z (footprint)"}
        self.log("Stretch axis: %s" % names.get(mode, mode))

    def set_axis(self, mode):
        self.axis_mode = mode
        for k, b in getattr(self, "_axis_btns", {}).items():
            try:
                b.state(["pressed"] if k == mode else ["!pressed"])
            except Exception:
                pass
        self.log("Axis: %s" % ("Y (vertical)" if mode == "y" else "X/Z (ground)"))

    def set_rot_axis(self, mode):
        self.rot_axis = mode
        for k, b in getattr(self, "_rax_btns", {}).items():
            try:
                b.state(["pressed"] if k == mode else ["!pressed"])
            except Exception:
                pass
        self.log("Rotate axis: %s" % mode.upper())

    def _new_actor_name(self, stem):
        used = {s.name for s in self.doc.snias}
        i = 1
        while "%s_%d" % (stem, i) in used:
            i += 1
        return "%s_%d" % (stem, i)

    def add_moving_object(self, vals=None):
        try:
            import wr_tplanim as TA
        except Exception as e:
            messagebox.showerror("Actors", "Cannot load the template writer:\n%s" % e)
            return

        sel = [o for o in self.selected_entities()
               if isinstance(o, core.EdObject) and not o.is_domain and o.faces]
        what = ("the %d selected object(s)" % len(sel) if sel
                else "a new box (nothing is selected)")
        if vals is None:
            vals = self._form("Add moving object", [
                (None, "Geometry: %s.\nSelect meshes before opening this to "
                       "animate your own.\n" % what, "note", None, None),
                ("name", "Actor name", "str",
                 self._new_actor_name("Actor_mover"), None),
                ("size", "Box size (only if nothing is selected)", "float",
                 120.0, None),
                (None, "WHAT DRIVES IT\n"
                       "  door     " + TA.CLASS_NOTES["door"] + "\n"
                       "  dynamic  " + TA.CLASS_NOTES["dynamic"] + "\n"
                       "  button   " + TA.CLASS_NOTES["button"] + "\n"
                       "  static   " + TA.CLASS_NOTES["static"],
                 "note", None, None),
                ("cls", "Class", "choice", "door", TA.MOTION_CLASSES),
                ("start", "dynamic: play it on level load", "bool", False, None),
                ("loop", "dynamic: loop it", "bool", False, None),
                ("trigger", "dynamic: add a domain that sends START", "bool",
                 True, None),
                (None, "HOW IT MOVES. Leave the move at 0,0,0 and give an\n"
                       "angle to turn it instead; both together is fine.",
                 "note", None, None),
                ("mx", "Move X", "float", 0.0, None),
                ("my", "Move Y", "float", -220.0, None),
                ("mz", "Move Z", "float", 0.0, None),
                ("axis", "Turn about", "choice", "y", ("x", "y", "z")),
                ("deg", "Turn (degrees)", "float", 0.0, None),
                ("secs", "Duration (seconds)", "float", 1.0, None),
                ("back", "Return takes (seconds, 0 = same)", "float", 0.0,
                 None),
                (None, "The return sequence can be the forward one played\n"
                       "backwards (null760, Actor_button_01) or a second\n"
                       "forward range (Actor_fence_01). Both ship.",
                 "note", None, None),
                ("rev", "Return by playing it backwards", "bool", True, None),
            ])
        if not vals:
            return

        name = str(vals["name"]).strip() or self._new_actor_name("Actor_mover")
        cls = str(vals["cls"])
        secs = max(0.05, float(vals["secs"]))
        back = float(vals["back"] or 0.0)
        self.push_undo("add moving object")

        objs = sel
        c = self.vp.cam.focus
        if not objs:
            h = max(1.0, float(vals["size"])) * 0.5
            tmp = core.EditorDoc()
            tmp.add_box(name + "_mesh", -h, h, 0.0, h * 2.0, -h, h,
                        tex=(self.doc.textures[1] if len(self.doc.textures) > 1
                             else (self.doc.textures[0] if self.doc.textures
                                   else "white")))
            objs = tmp.objects
            origin = (c[0], 0.0, c[2])
        else:
            lo, hi = objs[0].bbox()
            for o in objs[1:]:
                a, b = o.bbox()
                lo = tuple(min(lo[i], a[i]) for i in range(3))
                hi = tuple(max(hi[i], b[i]) for i in range(3))
            origin = ((lo[0] + hi[0]) * 0.5, lo[1], (lo[2] + hi[2]) * 0.5)

        seq = TA.CLASS_SEQ_NAMES.get(cls, ("MOVE", "BACK"))
        frames = max(2, int(round(secs * 30.0)))
        mv = (float(vals["mx"]), float(vals["my"]), float(vals["mz"]))
        deg = float(vals["deg"] or 0.0)
        ax = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0),
              "z": (0.0, 0.0, 1.0)}[str(vals["axis"])]

        if sel:
            local = []
            for o in objs:
                k = copy.copy(o)
                k.verts = [tuple(v[i] - origin[i] for i in range(3))
                           for v in o.verts]
                k.edited = True
                local.append(k)
            objs = local

        tpl = TA.motion_template(
            name, objs, frames=frames, duration_ms=secs * 1000.0,
            back_duration_ms=(back * 1000.0 if back > 0 else None),
            move=mv, rot_axis=(ax if abs(deg) > 1e-9 else None),
            rot_degrees=deg, seq_names=seq,
            reverse_return=bool(vals["rev"]),
            animate=(cls != "static"),
            cls=("" if cls == "static" else cls))
        self.doc.pending_tpl_chunks = list(
            getattr(self.doc, "pending_tpl_chunks", []) or []) + [tpl]

        script = ""
        if cls == "dynamic":
            script = ("[DYNAMIC]\nisStartAnim = %d\nisCycleAnim = %d\n"
                      % (1 if vals["start"] else 0, 1 if vals["loop"] else 0))
        self.doc.add_snia(name, origin[0], origin[1], origin[2],
                          tpl=name, cls=cls, script=script)

        if sel:
            for o in sel:
                if o in self.doc.objects:
                    self.doc.objects.remove(o)

        made = [name]
        if cls == "dynamic" and vals["trigger"]:
            tn = "&dom_action_" + name
            self.doc.add_domain_quad(tn, origin[0] - 120, origin[0] + 120,
                                     origin[2] + 160, origin[2] + 300,
                                     y=origin[1] + 0.05,
                                     script="[DOMAIN]\nheight = 100\n\n"
                                            + TA.trigger_script(name, "START",
                                                                seq[0]))
            made.append(tn)
        self.doc.mark_geometry_dirty()
        self.doc.dirty = True
        self.refresh_tree(); self.vp.invalidate_display_lists(); self.vp.request_redraw()
        how = []
        if any(abs(x) > 1e-9 for x in mv):
            how.append("moves (%g, %g, %g)" % mv)
        if abs(deg) > 1e-9:
            how.append("turns %g° about %s" % (deg, str(vals["axis"]).upper()))
        if cls == "static":
            how = ["does not move"]
        self.log("Added %s '%s': %s, %s over %.2fs%s."
                 % (cls, name, "/".join(seq) if cls != "static" else "no track",
                    " and ".join(how) or "no motion", secs,
                    ", %d mesh(es) from the selection" % len(sel) if sel else ""))
        if cls == "door":
            self.log("  no script: the door class opens it on proximity by "
                     "itself. [DOOR] radOpen / isOneWay / isOpenForever tune it.")
        elif cls == "dynamic" and len(made) > 1:
            self.log("  trigger: %s (sends START %s)" % (made[-1], seq[0]))
        self.log("  the template is written into the level's 01EA list on save")
        self.refresh_actor_preview()
        return name

    def refresh_actor_preview(self, frame=None, quiet=False):
        before = {(a.actor, a.node) for a in (self.doc.actor_meshes or [])}
        try:
            n = core.refresh_actor_meshes(self.doc)
        except Exception as e:
            self.log("LPTA preview could not be refreshed: %s" % e)
            return 0
        after = [a for a in self.doc.actor_meshes
                 if (a.actor, a.node) not in before]
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        self.refresh_tree()
        if after and frame is not False:
            pts = [v for a in after for v in a.verts]
            if pts:
                self.vp.cam.frame(
                    tuple(min(p[i] for p in pts) for i in range(3)),
                    tuple(max(p[i] for p in pts) for i in range(3)))
                self.vp.request_redraw()
        if not quiet:
            self.log("LPTA preview: %d mesh(es)%s"
                     % (n, (", %d new - framed" % len(after)) if after else ""))
        return n

    def frame_actors_cmd(self):
        if not self.vp.frame_actors():
            messagebox.showinfo(
                "LPTA actors",
                "This level has no LPTA actor geometry to frame.\n\n"
                "Instances whose template lives in the game's actor library "
                "rather than in the .lg (enemies, pickups, sfx_flame) have no "
                "mesh here - only the levels' own doors, lifts, grates and "
                "levers do.")
            return
        n = len(self.doc.actor_meshes)
        self.log("Framed %d LPTA actor mesh(es) from %d template(s)."
                 % (n, len({a.actor for a in self.doc.actor_meshes})))

    def _toggle_isolate(self):
        self.isolate_actors = not self.isolate_actors
        self._sync_view_var("isolate", self.isolate_actors)
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        self.log("Showing %s"
                 % ("ONLY the LPTA actors" if self.isolate_actors
                    else "the whole level"))

    def object_to_lpta_dialog(self):
        sel = [e for e in self.selected_entities()
               if isinstance(e, core.EdObject) and not e.is_domain]
        if not sel:
            messagebox.showinfo(
                "Convert to LPTA",
                "Select one or more scene meshes first.\n\n"
                "Domains cannot be converted: the engine reads their flat "
                "footprint directly and they are never instanced.")
            return
        import wr_classguide as CG
        vals = CG.convert_dialog(self, len(sel),
                                 self._new_actor_name("Actor_" + _clean_stem(sel[0].name)),
                                 [c for c, _d in core.LPTA_CLASSES])
        if not vals or not vals["name"].strip():
            return
        cls = "" if vals["cls"].startswith("(") else vals["cls"]
        add_fog = False
        if cls in ("lava", "water"):
            add_fog = messagebox.askyesno(
                "Fog node",
                "Add a fog node to this %s actor?\n\n"
                "The stock lava in 6_1 has one (&dom_&fog_...): it tints and\n"
                "fogs the view near and under the surface. You can edit its\n"
                "colour and strength later in the node script." % cls)
        self.push_undo("convert to LPTA")
        parts = []
        if vals.get("combine") and len(sel) > 1:
            if vals["keep"]:
                import copy as _cp
                for o in sel:
                    cp = _cp.copy(o)
                    cp.verts, cp.faces = list(o.verts), list(o.faces)
                    self.doc.objects.append(cp)
            pages = {}
            for o in sel:
                pages.setdefault(core.lightmap_page(o), []).append(o)
            joined = []
            for group in pages.values():
                one = group[0] if len(group) == 1 else core.join_objects(self.doc, group)[0]
                if one is None:
                    self.log("Convert to LPTA: could not combine the selection.")
                    return
                joined.append(one)
            sel, parts = joined[:1], joined[1:]
            if parts:
                self.log("  %d parts, so every lightmap stays" % len(joined))
            vals["keep"] = False
        made = []
        for i, o in enumerate(sel):
            nm = vals["name"].strip() if len(sel) == 1 else\
                "%s_%02d" % (vals["name"].strip(), i + 1)
            try:
                tn, sn = core.object_to_lpta(
                    self.doc, o, name=nm, cls=cls,
                    keep_object=bool(vals["keep"]),
                    at_origin=bool(vals["origin"]),
                    fog=add_fog, parts=parts,
                    script=(vals["script"] + "\n") if vals.get("script") else None)
            except Exception as e:
                self.log("Convert to LPTA: %s - %s" % (o.name, e))
                continue
            made.append((tn, sn))
        if not made:
            return
        self.doc.mark_geometry_dirty()
        self.refresh_actor_preview()
        self.build_inspector()
        for tn, sn in made:
            self.log("LPTA: %s at (%.1f, %.1f, %.1f)%s"
                     % ((tn,) + tuple(sn.pos)
                        + ((" [%s]" % cls) if cls else "",)))
        self.log("  written into the level's 01EA template list on save")
        if cls in ("door", "button", "dynamic", "sob_blade"):
            self.log("  animate it with F9 (Animate parts)")

    def lpta_to_object_cmd(self):
        sel = self.models_selected()
        if sel and any(self.outside_model(s) for s in sel):
            self.model_to_objects()
            return
        if not sel:
            messagebox.showinfo("Bake LPTA",
                                "Select an LPTA actor or a .tpl model first.")
            return
        self.push_undo("bake LPTA to objects")
        total = 0
        for s in sel:
            made = core.lpta_to_object(self.doc, s)
            total += len(made)
            if made:
                self.log("Baked %s -> %d object(s): %s"
                         % (s.name, len(made),
                            ", ".join(o.name for o in made[:6])))
            else:
                self.log("Bake LPTA: %s has no mesh nodes to bake." % s.name)
        if not total:
            return
        self.log("  the actor and its model were removed from the level")
        self.refresh_actor_preview(frame=False)
        self.build_inspector()

    def add_cinematic(self, vals=None):
        try:
            import wr_tplanim as TA
        except Exception as e:
            messagebox.showerror("Actors", "Cannot load the template writer:\n%s" % e)
            return

        cam = self.vp.cam
        eye = cam.eye()
        foc = tuple(cam.focus)
        if vals is None:
            vals = self._form("Add cinematic camera", [
                (None, "The shot is appended to the level's camera path; the\n"
                       "cinema actor selects its frame range. Earlier shots\n"
                       "are untouched.", "note", None, None),
                ("name", "Cinema actor name", "str",
                 self._new_actor_name("Actor_cinematic"), None),
                (None, "SHOT\n"
                       "  viewport   starts where the viewport camera is now,\n"
                       "             ends where you move it to next. The one\n"
                       "             to use - compose it by flying.\n"
                       "  dolly      a straight move between two points you\n"
                       "             type, looking at the focus point.\n"
                       "  hold       locked off, looking at the focus point.\n"
                       "  orbit      circles the focus point.",
                 "note", None, None),
                ("shot", "Kind", "choice", "viewport",
                 ("viewport", "dolly", "hold", "orbit")),
                ("secs", "Shot length (seconds)", "float", 5.0, None),
                (None, "viewport / dolly: where it starts. Prefilled with the\n"
                       "viewport camera, so leaving these alone is right.",
                 "note", None, None),
                ("ex", "Start eye X", "float", round(eye[0], 1), None),
                ("ey", "Start eye Y", "float", round(eye[1], 1), None),
                ("ez", "Start eye Z", "float", round(eye[2], 1), None),
                (None, "dolly: where it ends. 'viewport' asks you to move the\n"
                       "camera and confirm instead.", "note", None, None),
                ("fx", "End eye X", "float", round(eye[0], 1), None),
                ("fy", "End eye Y", "float", round(eye[1], 1), None),
                ("fz", "End eye Z", "float", round(eye[2], 1), None),
                (None, "What it looks at, for every kind.", "note", None, None),
                ("tx", "Look at X", "float", round(foc[0], 1), None),
                ("ty", "Look at Y", "float", round(foc[1], 1), None),
                ("tz", "Look at Z", "float", round(foc[2], 1), None),
                (None, "orbit only.", "note", None, None),
                ("radius", "Orbit radius", "float", 420.0, None),
                ("height", "Orbit height above the target", "float", 180.0,
                 None),
                ("turns", "Orbit turns", "float", 1.0, None),
                ("trigger", "Add a domain that unlocks it", "bool", True, None),
            ])
        if not vals:
            return
        name = str(vals["name"]).strip() or self._new_actor_name("Actor_cinematic")
        secs = max(0.2, float(vals["secs"]))
        shot = str(vals["shot"])
        frames = max(2, int(round(secs * 24.0)))
        e0 = (float(vals["ex"]), float(vals["ey"]), float(vals["ez"]))
        e1 = (float(vals["fx"]), float(vals["fy"]), float(vals["fz"]))
        tg = (float(vals["tx"]), float(vals["ty"]), float(vals["tz"]))

        if shot == "viewport":
            if not messagebox.askyesno(
                    "Compose the shot",
                    "The shot STARTS at the viewport camera's position now.\n\n"
                    "Move the camera to where the shot should END, then press "
                    "Yes.\n\nNo = use the start position for both (a locked-off "
                    "shot)."):
                e1 = e0
            else:
                e1 = self.vp.cam.eye()
                tg = tuple(self.vp.cam.focus)

        self.push_undo("add cinematic")
        c = tg
        if shot == "orbit":
            new_pos, new_tgt = TA.orbit_samples(
                tg, max(1.0, float(vals["radius"])), float(vals["height"]),
                frames=frames, turns=float(vals["turns"] or 1.0))
        elif shot == "hold":
            new_pos, new_tgt = TA.hold_samples(e0, tg, frames=frames)
        else:
            new_pos, new_tgt = TA.dolly_samples(e0, e1, tg, tg, frames=frames)
        cur_pos, cur_tgt, fov, mtx = self._current_camera_path(TA)
        pos, tgt, f0, f1 = TA.append_shot(cur_pos, cur_tgt, new_pos, new_tgt)
        self.doc.camera_chunk = TA.camera_chunk(pos, tgt, fov_deg=fov,
                                                matrix=mtx)

        tpl = TA.cinema_template(name, f0, f1, duration_ms=secs * 1000.0)
        self.doc.pending_tpl_chunks = list(
            getattr(self.doc, "pending_tpl_chunks", []) or []) + [tpl]
        self.doc.add_snia(name, c[0], 0.0, c[2], tpl=name, cls="cinema")
        tn = None
        if vals.get("trigger", True):
            tn = "&dom_action_" + name
            self.doc.add_domain_quad(tn, c[0] - 120, c[0] + 120,
                                     c[2] - 300, c[2] - 160, y=c[1] + 0.05,
                                     script="[DOMAIN]\nheight = 100\n\n"
                                            + TA.cinema_trigger_script(name))
        self.doc.mark_geometry_dirty()
        self.doc.dirty = True
        self.refresh_actor_preview(frame=False, quiet=True)
        _how = {"viewport": "viewport move", "dolly": "dolly",
                "hold": "locked-off hold", "orbit": "orbit"}.get(shot, shot)
        self.log("Added cinematic '%s': %d-frame %s, %.1fs, frames %d..%d "
                 "of the level's camera path." % (name, frames, _how, secs,
                                                  f0, f1))
        if tn:
            self.log("  trigger: %s  (sends UNLOCK - a cinema starts locked)"
                     % tn)
        if cur_pos:
            self.log("  appended to the existing camera path (%d keys -> %d); "
                     "earlier shots are untouched." % (len(cur_pos), len(pos)))

    def _current_camera_path(self, TA):
        cam = getattr(self.doc, "camera_chunk", None)
        if cam is not None:
            try:
                blob = cam.to_bytes(0)
                m, fov, p, t, _fv, _rl = TA.parse_camera(blob, 0, len(blob))
                return p, t, fov, m
            except Exception:
                pass
        src = getattr(self.doc, "_source_bytes", None)
        if src:
            try:
                s, e = core._find_toplevel(src, b"\xAC\x03")
                if s is not None:
                    m, fov, p, t, _fv, _rl = TA.parse_camera(src, s, e)
                    return p, t, fov, m
            except Exception:
                pass
        return [], [], 60.0, None

    def set_game_root(self, path=None, quiet=False):
        import wr_gamedir as G
        if path is None:
            init = self.game_root or G.find_default_root() or os.getcwd()
            path = filedialog.askdirectory(
                title="Select the Will Rock folder (the one containing bin, "
                      "scenes, textures)", initialdir=init)
            if not path:
                return
        if not G.looks_like_game_root(path):
            if not messagebox.askyesno(
                    "Game folder",
                    "That folder doesn't look like a Will Rock install -- I "
                    "can't see a textures/ or scenes/ subfolder.\n\nUse it "
                    "anyway?"):
                return
        self.game_root = path
        self.game_dirs = G.layout(path)
        core.set_tpl_search_root(path)
        tex = self.game_dirs.get("textures")
        if tex:
            self.tex_root_pct = tex
        self._save_tex_roots()
        self.pj_mods()
        missing = [k for k, v in self.game_dirs.items() if not v]
        if not quiet:
            self.log("Game folder: %s" % path)
            for k in ("scenes", "textures", "database", "bin"):
                self.log("   %-9s %s" % (k, self.game_dirs.get(k) or "(missing)"))
            if missing:
                self.log("   not found: %s" % ", ".join(missing))
        self.vp.invalidate_textures()
        self.rescan_textures()

    def add_texture_to_list(self, tex_name):
        before = len(self.doc.textures)
        if tex_name.strip().lower() not in [t.lower() for t in self.doc.textures]:
            self.push_undo("add texture")
        tid = self.doc.tex_id(tex_name)
        if len(self.doc.textures) > before:
            self.doc.dirty = True
            self.refresh_tree()
            self.log("Added '%s' to the texture list (slot %d)." % (tex_name, tid))
        else:
            self.log("'%s' is already in the texture list (slot %d)."
                     % (tex_name, tid))

    def apply_texture_to_selection(self, tex_name):
        tex_name = self.nt_repeat_picked(tex_name)
        n, what = self.nt_assign(tex_name)
        if n:
            self.log("Applied '%s' to %d %s." % (tex_name, n, what))
        else:
            self.log("Texture '%s' -- select an object first to apply it." % tex_name)

    def rescan_textures(self):
        import wr_gamedir as G
        root = (self.game_dirs.get("textures") if self.game_dirs
                else None) or self.tex_root_pct
        if not root:
            self.log("No texture folder set -- use Game > Set game folder…")
            return
        if self.tex_index is None:
            self.tex_index = G.TextureIndex()
        self.log("Scanning textures under %s …" % root)

        def done(n):
            def ui():
                self.log("   %d textures indexed in %d folder(s)"
                         % (n, len(self.tex_index.folders)))
                if getattr(self, "texpanel", None):
                    self.texpanel.set_index(self.tex_index)
            try:
                self.root.after(0, ui)
            except Exception:
                pass
        self.tex_index.scan(root, extra_roots=(self.tex_root,), on_done=done, first=self.pj_sub("textures"))

    def _toggle_light_preview(self, quiet=False):
        self.light_preview = not self.light_preview
        self._sync_view_var("preview", self.light_preview)
        self.light_preview_auto = False
        if not quiet:
            self.log("Level-light preview: %s%s"
                     % ("on" if self.light_preview else "off",
                        "  (all lights, no shadows: bake for the real thing)"
                        if self.light_preview else ""))
        self.vp.request_redraw()

    def _auto_light_preview(self):
        if not self.light_preview_auto:
            return
        want = isinstance(getattr(self, "selection", None), core.EdLight) and not self.doc.tex_layers
        if want != self.light_preview:
            self.light_preview = want
            vp = getattr(self, "vp", None)
            if vp is not None:
                vp.request_redraw()

    def _apply_rot_snap(self):
        try:
            v = float(self.rot_snap_var.get())
        except ValueError:
            self.log("Rotation step must be a number (0 = free).")
            return
        self.rot_snap = max(0.0, v)
        self.log("Rotation step: %s"
                 % ("free" if self.rot_snap <= 0 else "%g°" % self.rot_snap))

    def _toggle_cull(self):
        self.face_cull = not self.face_cull
        self._sync_view_var("cull", self.face_cull)
        self.vp.request_redraw()
        self.log("Face culling: %s%s" % (
            "ON" if self.face_cull else "off",
            "  (hides inconsistently-wound back faces - brushes may look broken)"
            if self.face_cull else "  (shows all faces - matches the viewer)"))

    def _toggle_actors(self):
        self.show_actors = not self.show_actors
        self._sync_view_var("actors", self.show_actors)
        self.vp.request_redraw()
        self.log("LPTA actors: %s" % ("shown" if self.show_actors else "hidden"))

    def _toggle_frustum_cull(self):
        vp = self.vp
        vp.frustum_cull = not vp.frustum_cull
        self._sync_view_var("frustum", vp.frustum_cull)
        vp.request_redraw()
        self.log("Off-screen skipping: %s%s"
                 % ("on" if vp.frustum_cull else "off",
                    "" if vp.frustum_cull else
                    " - every object is submitted every frame"))

    def domain_view_dialog(self):
        import wr_domtype as DT
        doc = self.doc
        counts = DT.counts(doc)
        total = sum(counts.values())

        win = tk.Toplevel(self.root)
        win.title("Domains: declutter")
        win.configure(bg=THEME["bg_panel"])
        win.transient(self.root)
        frm = ttk.Frame(win)
        frm.pack(fill="both", expand=True, padx=10, pady=10)

        ttk.Label(frm, text="%d trigger volume(s) in this level" % total,
                  font=THEME["font_head"]).pack(anchor="w")
        ttk.Label(frm, text="A view filter. Nothing is moved or saved.",
                  font=THEME["font_small"], wraplength=380,
                  foreground=THEME["fg_dim"]).pack(anchor="w", pady=(0, 6))

        hidden = set(getattr(self, "domain_kinds_hidden", None) or ())
        vars_ = {}
        grid = ttk.Frame(frm)
        grid.pack(fill="x")
        row = 0
        for key in DT.KEYS:
            n = counts.get(key, 0)
            if not n:
                continue
            v = tk.BooleanVar(value=(key not in hidden))
            vars_[key] = v
            sw = tk.Frame(grid, width=14, height=14,
                          bg=THEME.get(key) or DT.DEFAULT_COLOURS.get(key))
            sw.grid(row=row, column=0, padx=(0, 6), pady=1)
            ttk.Checkbutton(grid, text="%-34s %3d" % (DT.LABELS.get(key, key), n),
                            variable=v,
                            command=lambda: self._apply_domain_filter(vars_)
                            ).grid(row=row, column=1, sticky="w")
            row += 1
        if not vars_:
            ttk.Label(grid, text="(none)").grid(row=0, column=0, sticky="w")

        bar = ttk.Frame(frm)
        bar.pack(fill="x", pady=(6, 0))

        def set_all(on):
            for v in vars_.values():
                v.set(on)
            self._apply_domain_filter(vars_)
        ttk.Button(bar, text="All", command=lambda: set_all(True)).pack(
            side="left")
        ttk.Button(bar, text="None", command=lambda: set_all(False)).pack(
            side="left", padx=4)

        def only_selected_kind():
            sel = [o for o in (self.selected or [])
                   if isinstance(o, core.EdObject) and o.is_domain]
            if not sel:
                messagebox.showinfo("Declutter",
                                    "Select a domain first, then this hides "
                                    "every kind except its own.")
                return
            keep = {DT.kind_of(o.name) for o in sel}
            for k, v in vars_.items():
                v.set(k in keep)
            self._apply_domain_filter(vars_)
        ttk.Button(bar, text="Only the selected kind",
                   command=only_selected_kind).pack(side="left", padx=(10, 0))

        ttk.Separator(frm, orient="horizontal").pack(fill="x", pady=8)

        eo = tk.BooleanVar(value=bool(getattr(self, "domain_edges_only", False)))

        def _edges():
            self.domain_edges_only = bool(eo.get())
            self.vp.request_redraw()
            self.log("Domain fill: %s" % ("OFF, edges only"
                                          if self.domain_edges_only else "on"))
        ttk.Checkbutton(frm, text="Edges only \u2014 drop the translucent fill",
                        variable=eo, command=_edges).pack(anchor="w")
        ttk.Label(frm, text="The fill is what makes a stack unreadable: five "
                            "volumes at 22% alpha is an opaque fog. The edges "
                            "alone still show you every box.",
                  font=THEME["font_small"], foreground=THEME["fg_dim"],
                  wraplength=380, justify="left").pack(anchor="w",
                                                       pady=(0, 6))

        solo = tk.BooleanVar(value=bool(getattr(self, "domain_solo", False)))

        def _solo():
            self.domain_solo = bool(solo.get())
            self.vp.request_redraw()
        ttk.Checkbutton(frm, text="Solo \u2014 draw only the SELECTED volume",
                        variable=solo, command=_solo).pack(anchor="w")

        ttk.Separator(frm, orient="horizontal").pack(fill="x", pady=8)

        sl = getattr(self, "domain_slice", None)
        use_slice = tk.BooleanVar(value=bool(sl))
        yv = tk.DoubleVar(value=(sl[0] + sl[1]) / 2.0 if sl else 0.0)
        bandv = tk.DoubleVar(value=(sl[1] - sl[0]) / 2.0 if sl else 20.0)

        def _slice(*_a):
            if use_slice.get():
                y, b = float(yv.get()), max(0.5, float(bandv.get()))
                self.domain_slice = (y - b, y + b)
            else:
                self.domain_slice = None
            self.vp.request_redraw()

        ttk.Checkbutton(frm, text="Height slice \u2014 only volumes crossing a "
                                  "Y band", variable=use_slice,
                        command=_slice).pack(anchor="w")
        srow = ttk.Frame(frm)
        srow.pack(fill="x")
        ttk.Label(srow, text="Y").pack(side="left")
        tk.Scale(srow, from_=-400, to=400, resolution=1, orient="horizontal",
                 variable=yv, command=_slice, bg=THEME["bg_panel"],
                 fg=THEME["fg_text"], troughcolor=THEME["bg_field"],
                 highlightthickness=0, length=180).pack(side="left")
        ttk.Label(srow, text="\u00b1").pack(side="left")
        tk.Scale(srow, from_=1, to=200, resolution=1, orient="horizontal",
                 variable=bandv, command=_slice, bg=THEME["bg_panel"],
                 fg=THEME["fg_text"], troughcolor=THEME["bg_field"],
                 highlightthickness=0, length=120).pack(side="left")

        def at_camera():
            yv.set(round(self.vp.cam.focus[1], 1))
            use_slice.set(True)
            _slice()
        ttk.Button(frm, text="Slice at the camera",
                   command=at_camera).pack(anchor="w", pady=(4, 0))

    def _apply_domain_filter(self, vars_):
        self.domain_kinds_hidden = {k for k, v in vars_.items() if not v.get()}
        self.vp.request_redraw()
        shown = sum(1 for v in vars_.values() if v.get())
        self.log("Domains: showing %d of %d kind(s)" % (shown, len(vars_)))

    def _toggle_billboards(self):
        self.show_billboards = not getattr(self, "show_billboards", True)
        self._sync_view_var("billboards", self.show_billboards)
        self.vp._bbcache = {}
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        n = sum(1 for m in (self.doc.actor_meshes or [])
                if getattr(m, "billboard", None))
        self.log("Billboards: %s (%d card(s) in this level turn to face the "
                 "player)" % ("ON" if self.show_billboards else "off", n))

    def _toggle_sfx_particles(self):
        self.show_sfx_particles = not getattr(self, "show_sfx_particles",
                                              True)
        self._sync_view_var("sfxpart", self.show_sfx_particles)
        self.vp.request_redraw()
        self.log("Effect particles: %s (%d emitter(s) in this level)"
                 % ("on" if self.show_sfx_particles else "off",
                    len(self.vp.sfx_emitters())))

    def _toggle_fx_anim(self):
        self.fx_animate = not getattr(self, "fx_animate", False)
        self._sync_view_var("fxanim", self.fx_animate)
        n = len(self.vp.animated_meshes())
        self.log("Effect animation: %s (%d node(s) in this level)"
                 % ("ON" if self.fx_animate else "off", n))
        if self.fx_animate:
            self._fx_last = time.time()
            self._fx_tick()
        else:
            self.vp.invalidate_display_lists()
            self.vp.request_redraw()

    def _fx_tick(self):
        if not getattr(self, "fx_animate", False):
            return
        now = time.time()
        self.fx_time += max(0.0, now - getattr(self, "_fx_last", now))
        self._fx_last = now
        self.vp.request_redraw()
        self.root.after(66, self._fx_tick)

    def anim_start_frame_dialog(self):
        try:
            import wr_animpreview as AP
        except Exception as e:
            messagebox.showerror("Animation", str(e))
            return
        cur = AP.ANIM_START_FRAME_DEBUG
        vals = self._form("Animation start frame", [
            (None, "An animated actor is drawn posed at this frame of\n"
                   "its own track. 0 is the default, and is NOT the same\n"
                   "as off: frame 0 of the track is not the file's static\n"
                   "matrices, and posing is what puts lev_10_1_lava's\n"
                   "Actor_cage back on the ground.\n"
                   "Reopen the level for a change to take effect.",
             "note", None, None),
            ("on", "Pose animated actors", "bool", cur is not None, None),
            ("frame", "ANIM_START_FRAME_DEBUG", "float",
             0.0 if cur is None else float(cur), None),
        ])
        if not vals:
            return
        if not vals["on"]:
            AP.ANIM_START_FRAME_DEBUG = None
            self._save_cfg_value("anim_start_frame", None)
            self.log("Animation posing OFF \u2014 reopen the level to see the "
                     "actors on their static matrices.")
            return
        AP.ANIM_START_FRAME_DEBUG = float(vals["frame"])
        self._save_cfg_value("anim_start_frame", AP.ANIM_START_FRAME_DEBUG)
        self._save_cfg_value("anim_start_frame_owned", True)
        n = 0
        try:
            n = AP.pose_actor_meshes(self.doc)
        except Exception as e:
            self.log("Re-posing failed: %s" % e)
        self.vp.forget_document()
        self.vp.request_redraw()
        self.log("Animation start frame %g \u2014 %d actor mesh(es) moved."
                 % (AP.ANIM_START_FRAME_DEBUG, n))

    def _toggle_volskin(self):
        self.show_volumes = not getattr(self, "show_volumes", False)
        self._sync_view_var("volskin", self.show_volumes)
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        self.log("Lava/water actors drawn as %s."
                 % ("coloured volumes" if self.show_volumes
                    else "their own textured mesh"))

    def _toggle_ext_tpl(self):
        self.show_ext_tpl = not getattr(self, "show_ext_tpl", True)
        self._sync_view_var("exttpl", self.show_ext_tpl)
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        if self.show_ext_tpl and not getattr(self, "game_root", None):
            self.log("Game-folder templates: on, but no game folder is set - "
                     "File > Set game folder.")
            return
        n = 0
        if self.show_ext_tpl:
            try:
                n = len(core.external_meshes(self.doc))
            except Exception:
                n = 0
        self.log("Game-folder templates: %s"
                 % ("on, %d mesh(es) previewed" % n
                    if self.show_ext_tpl else "off"))

    def _toggle_item_spark(self):
        self.show_item_spark = not getattr(self, "show_item_spark", True)
        self._sync_view_var("itemspark", self.show_item_spark)
        self.vp.request_redraw()
        self.log("Pickup sparkle marker: %s"
                 % ("on" if self.show_item_spark else "off"))

    def _toggle_player_preview(self):
        on = not core.PLAYER_PREVIEW["on"]
        core.set_player_preview(on=on)
        self._sync_view_var("playerprev", on)
        if on and not getattr(self, "game_root", None):
            self.log("Player model on start_pos: needs a game folder "
                     "(Settings > Game folder) to read player_mp.tpl from.")
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        self.log("Player model on start_pos: %s" % ("on" if on else "off"))

    CAMERA_DEFAULTS = {
        "fov": 55.0, "near": 0.5, "far": 1e6, "look_sens": 1.0,
        "invert_y": False, "pan_speed": 1.0, "fly_speed": 1.0,
        "fly_boost_mul": 3.5, "fly_slow_mul": 0.28,
    }

    def _camera_settings(self):
        vp, cam = self.vp, self.vp.cam
        return {"fov": cam.fov, "near": getattr(cam, "near", 0.5),
                "far": getattr(cam, "far", 1e6),
                "look_sens": getattr(vp, "look_sens", 1.0),
                "invert_y": bool(getattr(vp, "invert_y", False)),
                "pan_speed": getattr(vp, "pan_speed", 1.0),
                "fly_speed": getattr(vp, "fly_speed", 1.0),
                "fly_boost_mul": getattr(vp, "fly_boost_mul", 3.5),
                "fly_slow_mul": getattr(vp, "fly_slow_mul", 0.28)}

    def apply_camera_settings(self, cfg, save=False):
        d = dict(self.CAMERA_DEFAULTS)
        d.update(cfg or {})
        vp, cam = self.vp, self.vp.cam

        def f(k, lo, hi):
            try:
                return max(lo, min(hi, float(d[k])))
            except (TypeError, ValueError):
                return self.CAMERA_DEFAULTS[k]
        cam.fov = f("fov", 10.0, 150.0)
        cam.near = f("near", 0.001, 100.0)
        cam.far = max(cam.near * 10.0, f("far", 1.0, 1e7))
        vp.look_sens = f("look_sens", 0.05, 10.0)
        vp.invert_y = bool(d.get("invert_y"))
        vp.pan_speed = f("pan_speed", 0.05, 20.0)
        vp.fly_speed = f("fly_speed", 0.02, 50.0)
        vp.fly_boost_mul = f("fly_boost_mul", 1.0, 50.0)
        vp.fly_slow_mul = f("fly_slow_mul", 0.01, 1.0)
        if save:
            self._save_cfg_value("camera", self._camera_settings())
        vp.request_redraw()

    def camera_settings_dialog(self):
        cur = self._camera_settings()
        vals = self._form("Camera settings", [
            (None, "The editor camera only -- nothing here is saved into "
                   "the level.", "note", None, None),
            ("fov", "Field of view (vertical, degrees)", "float",
             "%.1f" % cur["fov"], None),
            ("near", "Near clip plane", "float", "%g" % cur["near"], None),
            ("far", "Far clip plane", "float", "%g" % cur["far"], None),
            (None, "Raise the near plane or lower the far one if distant "
                   "surfaces flicker; lower near to get closer to small "
                   "things.", "note", None, None),
            ("look_sens", "Mouse look sensitivity (x)", "float",
             "%.2f" % cur["look_sens"], None),
            ("invert_y", "Invert mouse Y", "bool", cur["invert_y"], None),
            ("pan_speed", "Pan speed (x)", "float",
             "%.2f" % cur["pan_speed"], None),
            ("fly_speed", "Fly speed (x, the mouse wheel sets this too)",
             "float", "%.2f" % cur["fly_speed"], None),
            ("fly_boost_mul", "Shift: fly faster by (x)", "float",
             "%.2f" % cur["fly_boost_mul"], None),
            ("fly_slow_mul", "Ctrl: fly slower by (x)", "float",
             "%.2f" % cur["fly_slow_mul"], None),
            ("reset", "Reset everything to the defaults", "bool", False,
             None),
        ])
        if not vals:
            return
        if vals.pop("reset", False):
            vals = dict(self.CAMERA_DEFAULTS)
        self.apply_camera_settings(vals, save=True)
        c = self._camera_settings()
        self.log("Camera: FOV %.0f, clip %g..%g, look x%.2f%s, pan x%.2f, "
                 "fly x%.2f" % (c["fov"], c["near"], c["far"], c["look_sens"],
                                " (inverted)" if c["invert_y"] else "",
                                c["pan_speed"], c["fly_speed"]))

    def _toggle_enemy_floor(self):
        on = not core.ENEMY_FLOOR["on"]
        core.set_enemy_floor(on)
        self._sync_view_var("enemyfloor", on)
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        self.log("Enemies on the floor: %s" % ("on" if on else "off"))

    def set_player_skin(self, index):
        core.set_player_preview(skin=index)
        try:
            self._player_skin_var.set(core.PLAYER_PREVIEW["skin"])
        except Exception:
            pass
        try:
            import wr_runtime as _RTS
            ui, nm, node, _sw = _RTS.PLAYER_SKINS[core.PLAYER_PREVIEW["skin"]]
            self.log("Player skin: %s (%s, body %s)" % (nm, ui, node))
        except Exception:
            pass
        if not core.PLAYER_PREVIEW["on"]:
            self._toggle_player_preview()
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()

    def _toggle_probe_light(self):
        self.show_probe_light = not getattr(self, "show_probe_light", True)
        self._sync_view_var("probelight", self.show_probe_light)
        self.vp.clear_light_probe()
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        self.log("Preview lighting from the lightmap: %s"
                 % ("on" if self.show_probe_light else "off"))

    def ext_tpl_frame_dialog(self):
        cur = core.EXTERNAL_TPL_FRAME[0]
        vals = self._form("Template pose", [
            (None, "Blank or 'auto' poses each template at its own standing\n"
                   "frame: the first frame of whatever it calls IDLE, or ANIM\n"
                   "for a prop with one sequence, or its lowest-numbered\n"
                   "sequence.\n\n"
                   "'rest' leaves the node matrices alone, which is the pose\n"
                   "the model was built in.\n\n"
                   "A NUMBER poses everything at that absolute frame. Frame 0\n"
                   "is rarely what you want: for ai_mino it is the first frame\n"
                   "of APPEAR, with the minotaur still underground.",
             "note", None, None),
            ("frame", "Frame (auto / rest / a number)", "str",
             "auto" if cur is None else str(cur), None),
        ])
        if not vals:
            return
        core.set_external_tpl_frame(vals["frame"])
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        got = core.EXTERNAL_TPL_FRAME[0]
        self.log("Template pose: %s"
                 % ("each template's own idle frame" if got is None
                    else ("the rest pose" if got == "rest"
                          else "frame %g" % got)))

    def _toggle_ext_tpl_scope(self):
        self.ext_tpl_all = not getattr(self, "ext_tpl_all", False)
        core.set_external_tpl_scope("all" if self.ext_tpl_all else "sfx")
        self._sync_view_var("exttplall", self.ext_tpl_all)
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        n = 0
        try:
            n = len(core.external_meshes(self.doc))
        except Exception:
            pass
        self.log("Game-folder templates: %s, %d mesh(es)"
                 % ("everything" if self.ext_tpl_all else "sfx_* only", n))

    def _toggle_trampolines(self):
        self.show_trampolines = not getattr(self, "show_trampolines", True)
        self._sync_view_var("trampolines", self.show_trampolines)
        self.vp.request_redraw()

    def _toggle_cameras(self):
        self.vp.show_cameras = not self.vp.show_cameras
        self._sync_view_var("cameras", self.vp.show_cameras)
        self.vp.request_redraw()
        try:
            n = len(self.vp._camera_gizmos())
        except Exception:
            n = 0
        self.log("Cutscene cameras: %s (%d in this level)"
                 % ("shown" if self.vp.show_cameras else "off", n))

    def _toggle_fog(self):
        self.vp.show_fog = not self.vp.show_fog
        self._sync_view_var("fog", self.vp.show_fog)
        self.vp.request_redraw()
        try:
            n = len(self.vp._fog_volumes())
        except Exception:
            n = 0
        self.log("Ground fog: %s (%d volume(s) in this level)"
                 % ("shown" if self.vp.show_fog else "off", n))

    def _toggle_helpers(self):
        self.show_helpers = not self.show_helpers
        self._sync_view_var("helpers", self.show_helpers)
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        n = sum(1 for o in self.doc.objects if getattr(o, "helper", False))
        self.log("Helper meshes: %s (%d in this level)"
                 % ("shown as volumes" if self.show_helpers
                    else "drawn as ordinary geometry", n))

    def _toggle_detail(self):
        self.show_detail = not getattr(self, "show_detail", False)
        self._sync_view_var("detail", self.show_detail)
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        n = sum(1 for o in (self.doc.objects or []) if o.face_tex2)
        self.log("Detail textures: %s  (%d object(s) in this level carry one)"
                 % ("ON" if self.show_detail else "off", n))

    def _sync_view_var(self, key, value):
        v = getattr(self, "_view_vars", {}).get(key)
        if v is not None:
            try:
                v.set(bool(value))
            except Exception:
                pass

    def _toggle_lights(self):
        self.show_lights = not self.show_lights
        self._sync_view_var("lights", self.show_lights)
        self.vp.request_redraw()
        self.log("Light gizmos: %s" % ("shown" if self.show_lights else "hidden"))

    def _toggle_snias(self):
        self.show_snias = not self.show_snias
        self._sync_view_var("snias", self.show_snias)
        self.vp.request_redraw()
        self.log("SNIA gizmos: %s" % ("shown" if self.show_snias else "hidden"))

    def _toggle_gizmo_dim(self):
        self.gizmo_dim = not self.gizmo_dim
        self._sync_view_var("gizmo_dim", self.gizmo_dim)
        self.vp.request_redraw()
        self.log("Unselected gizmos: %s"
                 % ("dimmed" if self.gizmo_dim else "full brightness"))

    def gizmo_size_dialog(self):
        vals = self._form("Gizmo size", [
            (None, "Marker size in SCREEN PIXELS. Gizmos are drawn at a fixed\n"
                   "pixel size regardless of distance, so this is the size you\n"
                   "actually get, at any zoom level.", "note", None, None),
            ("px", "Markers (SNIAs, lights)", "float",
             getattr(self, "gizmo_px", 13.0), None),
            (None, "A camera is a box, a frustum and an up spike, so it needs\n"
                   "more room than a marker's three crossed lines to read as\n"
                   "a camera at all.", "note", None, None),
            ("campx", "Cameras", "float",
             getattr(self, "camera_gizmo_px", CAMERA_GIZMO_PX), None),
            (None, "Fixed pixel size has no upper bound in WORLD units, so a\n"
                   "camera you have flown a long way from is still drawn 46px\n"
                   "across - which at that distance is a frustum the size of a\n"
                   "building. This caps how big it may get in world units;\n"
                   "past the cap it shrinks with perspective like anything\n"
                   "else. 0 turns the cap off.", "note", None, None),
            ("camcap", "Camera cap (world units)", "float",
             getattr(self, "camera_gizmo_max", CAMERA_GIZMO_MAX_WORLD), None),
        ])
        if not vals:
            return
        self.gizmo_px = max(2.0, min(200.0, vals["px"]))
        self.camera_gizmo_px = max(4.0, min(400.0, vals["campx"]))
        self.camera_gizmo_max = max(0.0, min(10000.0, vals["camcap"]))
        self.vp.request_redraw()
        self.log("Gizmo size: markers %g px, cameras %g px, camera cap %s"
                 % (self.gizmo_px, self.camera_gizmo_px,
                    ("%g units" % self.camera_gizmo_max)
                    if self.camera_gizmo_max else "off"))

    def lightmap_mix_dialog(self):
        vals = self._form("Lightmap strength", [
            (None, "The viewport multiplies the baked lightmap over the\n"
                   "diffuse, which is what the engine does. At 100% you see\n"
                   "the bake at full strength - the in-game look, and the\n"
                   "default. Lower it to let the diffuse through: at 0% the\n"
                   "lightmap pass does nothing and you are looking at the\n"
                   "textures alone.\n\n"
                   "This is a VIEW setting. It changes nothing in the file\n"
                   "and nothing about what gets baked or exported.",
             "note", None, None),
            ("pct", "Lightmap strength (%)", "float",
             round(float(getattr(self, "lightmap_mix", 1.0)) * 100.0, 1),
             None),
        ])
        if not vals:
            return
        self.lightmap_mix = max(0.0, min(1.0, vals["pct"] / 100.0))
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        self.log("Lightmap strength: %.0f%% (%s)"
                 % (self.lightmap_mix * 100.0,
                    "the engine's own look" if self.lightmap_mix >= 0.999
                    else ("diffuse only" if self.lightmap_mix <= 0.001
                          else "part-way toward diffuse only")))

    def _toggle_transparency(self):
        self.show_transparency = not self.show_transparency
        self._sync_view_var("transp", self.show_transparency)
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        self.log("Texture transparency: %s"
                 % ("on" if self.show_transparency else "off (everything opaque)"))

    def _toggle_facing(self):
        self.show_snia_facing = not self.show_snia_facing
        self._sync_view_var("facing", self.show_snia_facing)
        self.vp.request_redraw()
        self.log("SNIA facing arrows: %s"
                 % ("on" if self.show_snia_facing else "off"))

    def set_pick_filter(self, kinds):
        self.pick_filter = set(kinds)
        for k, v in (getattr(self, "_pick_vars", None) or {}).items():
            try:
                v.set(k in self.pick_filter)
            except Exception:
                pass
        self.vp.request_redraw()
        if not self.pick_filter:
            self.log("Clicking selects nothing - navigate freely.\n"
                     "  Select \u25b8 What is clickable \u25b8 Everything.")
        else:
            self.log("Clickable: %s"
                     % ", ".join(PICK_LABELS[k] for k in PICK_KINDS
                                 if k in self.pick_filter))

    def _toggle_pick_kind(self, kind):
        v = (getattr(self, "_pick_vars", None) or {}).get(kind)
        f = set(self.pick_filter)
        want = bool(v.get()) if v is not None else (kind not in f)
        if want:
            f.add(kind)
        else:
            f.discard(kind)
        self.set_pick_filter(f)

    def _toggle_domain_pick(self):
        self.domain_pick = not self.domain_pick
        self._sync_view_var("dompick", self.domain_pick)
        self.vp.request_redraw()
        self.log("Domain-only picking: %s%s"
                 % ("ON" if self.domain_pick else "off",
                    "  (clicks select trigger volumes and nothing else)"
                    if self.domain_pick else ""))

    def _toggle_nameflags(self):
        self.show_nameflags = not self.show_nameflags
        self._sync_view_var("nameflags", self.show_nameflags)
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        self.log("Object-name flags: %s"
                 % ("honoured" if self.show_nameflags else "ignored"))

    def texture_budget_dialog(self):
        try:
            import wrtexload
            n, px, budget = wrtexload.cache_stats()
        except Exception:
            n, px, budget = 0, 0, 0
        vals = self._form("Texture memory", [
            (None, "Decoded images are cached in memory and uploaded to the\n"
                   "graphics card. Both are bounded: the cache evicts the\n"
                   "least recently used image, and an oversized texture is\n"
                   "downscaled before upload.\n\n"
                   "Currently caching %d image(s), %.1f MP."
                   % (n, px / 1e6), "note", None, None),
            ("cap", "Largest uploaded texture (pixels per side)", "int",
             getattr(self, "max_texture_px", 1024), None),
            ("mp", "Decode cache budget (megapixels)", "float",
             "%.0f" % (budget / 1e6), None),
        ])
        if not vals:
            return
        self.max_texture_px = max(0, min(8192, int(vals["cap"])))
        try:
            import wrtexload
            wrtexload.set_cache_budget(max(0.0, vals["mp"]) * 1e6)
        except Exception:
            pass
        self.vp.invalidate_textures()
        self.vp.request_redraw()
        self.log("Texture memory: uploads capped at %d px, decode cache %.0f MP."
                 % (self.max_texture_px, max(0.0, vals["mp"])))

    def _toggle_lightmap(self):
        self.show_lightmap = not self.show_lightmap
        self._sync_view_var("lightmap", self.show_lightmap)
        self.vp.request_redraw()
        self.log("Lightmap: %s" % ("on" if self.show_lightmap else "off"))

    def _toggle_lightmap_multiply(self):
        self.lightmap_multiply = not self.lightmap_multiply
        self._sync_view_var("lm_mult", self.lightmap_multiply)
        self.vp.request_redraw()
        self.log("Lightmap multiply (baked shading): %s"
                 % ("on" if self.lightmap_multiply else "off"))

    def reset_view_flags(self):
        self.show_textures = True
        self.show_lighting = True
        self.show_lightmap = True
        self.lightmap_multiply = False
        self.show_snias = True
        self.show_lights = True
        self.show_actors = True
        self.show_helpers = True
        self.vp.show_grid = True
        self.vp.show_domains = True
        for k, v in (("textures", True), ("lightmap", True), ("lm_mult", False),
                     ("snias", True), ("lights", True), ("actors", True),
                     ("grid", True), ("domains", True), ("helpers", True)):
            self._sync_view_var(k, v)
        self.vp.invalidate_textures()
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        self.log("View reset - geometry should be visible.")


    def terrain_target(self, sel=None):
        try:
            import wr_terrain as T
        except Exception:
            return None
        sel = self.selection if sel is None else sel
        if isinstance(sel, core.EdObject) and T.terrain_of(sel) is not None:
            return sel
        grids = [o for o in (self.doc.objects or [])
                 if not o.is_domain and T.terrain_of(o) is not None]
        return grids[0] if len(grids) == 1 else None

    def terrain_add_dialog(self):
        import wr_terrain as T
        c = self.vp.cam.focus
        vals = self._form("Add a terrain", [
            (None, "A regular grid of quads, saved as an ordinary mesh -\n"
                   "the engine has no terrain type and does not need one.\n"
                   "Divisions is per side, so 32 is 1089 vertices.\n"
                   "Shape it in Vertex mode (V): box-select and drag, or\n"
                   "type heights in. Object > Subdivide adds more of them.",
             "note", None, None),
            ("name", "Name", "str",
             self.doc.unique_object_name("terrain", stem=True), None),
            ("size", "Size (units across)", "float", 256.0, None),
            ("div", "Divisions per side", "int", 32, None),
            ("cx", "Centre X", "float", round(float(c[0]), 1), None),
            ("cz", "Centre Z", "float", round(float(c[2]), 1), None),
            ("y", "Height", "float", round(float(c[1]), 1), None),
            ("tiles", "Texture tiles across", "float", 8.0, None),
            ("tex", "Texture", "choice",
             (self.doc.textures[0] if self.doc.textures else "white"),
             list(self.doc.textures) or ["white"]),
        ])
        if not vals:
            return
        div = max(1, min(256, int(vals["div"])))
        self.push_undo("add terrain")
        o = T.add_terrain(self.doc, str(vals["name"]).strip() or "terrain",
                          vals["cx"], vals["cz"], max(1.0, vals["size"]),
                          div, vals["y"], tex=vals["tex"],
                          uv_tiles=max(0.01, vals["tiles"]))
        self._select_new(o)
        self.vp.frame_selection()
        self.log("Added terrain '%s': %d x %d quads, %d verts."
                 % (o.name, div, div, len(o.verts)))

    def subdivide_dialog(self):
        import wr_terrain as T
        sel = [e for e in self.selected_entities()
               if isinstance(e, core.EdObject) and e.verts and e.faces]
        if not sel:
            messagebox.showinfo("Subdivide", "Select a mesh object first.")
            return
        o = sel[0]
        vals = self._form("Subdivide", [
            (None, "Every triangle is split into four at its edge midpoints,\n"
                   "shared with the neighbours so nothing comes apart.\n"
                   "Counts only land on 4x steps, so a target picks the\n"
                   "nearest reachable one.",
             "note", None, None),
            (None, "%s: %d verts, %d triangles"
                   % (o.name, len(o.verts), len(o.faces)), "note", None, None),
            ("how", "Amount", "choice", "target vertex count",
             ["target vertex count", "passes"]),
            ("target", "Target vertices", "int", 256, None),
            ("passes", "Passes", "int", 1, None),
        ])
        if not vals:
            return
        self.push_undo("subdivide")
        done = 0
        for ob in sel:
            if vals["how"].startswith("target"):
                n, nv = T.subdivide_object(ob, target_verts=max(
                    4, int(vals["target"])))
            else:
                n, nv = T.subdivide_object(ob, passes=max(
                    0, min(8, int(vals["passes"]))))
            if n:
                done += 1
                self.log("  %s: %d pass(es) -> %d verts, %d tris"
                         % (ob.name, n, nv, len(ob.faces)))
        if not done:
            self.log("Nothing to subdivide (already at the target, or too "
                     "large).")
            return
        self.doc.mark_geometry_dirty()
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        self.refresh_tree()
        self.log("  lightmap UVs were dropped - re-bake to relight.")

    def set_tool(self, tool):
        self.tool = tool
        for k, b in getattr(self, "_tool_btns", {}).items():
            try:
                b.state(["pressed"] if k == tool else ["!pressed"])
            except Exception:
                pass
        self.log("Tool: %s" % tool)
        self._bind_inspector_wheel()
        self.vp.request_redraw()

    def _apply_nudge(self):
        txt = str(self.nudge_var.get()).strip().lower()
        if not txt or "snap" in txt:
            self.nudge_step = None
            self.nudge_var.set("= snap")
            return
        try:
            self.nudge_step = abs(float(txt)) or None
        except Exception:
            self.nudge_step = None
            self.nudge_var.set("= snap")

    def _nudge_amount(self):
        st = getattr(self, "nudge_step", None)
        if st:
            return st
        return getattr(self, "snap_size", None) or 1.0

    def fire_autokey(self):
        cb = getattr(self, "autokey", None)
        if cb is None:
            return
        try:
            cb()
        except Exception:
            self.autokey = None

    def _nudge(self, sx, sy, sz):
        ents = self.selected_entities()
        if not ents:
            return
        self.push_undo("nudge")
        if any(isinstance(e, core.EdObject) for e in ents):
            self.doc.mark_geometry_dirty()
        st = self._nudge_amount()
        ents = self.with_node_parts(ents)
        dx, dy, dz = GF.out(self, (sx * st, sy * st, sz * st))
        for ent in ents:
            if isinstance(ent, core.EdObject):
                ent.translate(dx, dy, dz)
                ent.edited = True
                ent.raw_bytes = None
            elif isinstance(ent, core.EdSnia):
                ent.pos = (ent.pos[0] + dx, ent.pos[1] + dy, ent.pos[2] + dz)
            elif isinstance(ent, core.EdLight):
                ent.pos = (ent.pos[0] + dx, ent.pos[1] + dy, ent.pos[2] + dz)
            elif isinstance(ent, core.EdActorMesh):
                ent.translate(dx, dy, dz)
        self.vp.drop_object_lists([e for e in ents if isinstance(e, (core.EdObject, core.EdActorMesh))])
        self.doc.dirty = True
        self.build_inspector()
        self.fire_autokey()
        self.vp.request_redraw()

    def copy_selection(self):
        import copy
        ents = self.selected_entities()
        self.clipboard = [copy.deepcopy(e) for e in ents
                          if isinstance(e, (core.EdObject, core.EdSnia, core.EdLight))]
        if self.clipboard:
            self.log("Copied %d item(s)." % len(self.clipboard))

    def paste_clipboard(self):
        import copy
        if not self.clipboard:
            return
        self.push_undo("paste")
        new_sel = []
        off = 0.0
        for e in self.clipboard:
            c = copy.deepcopy(e)
            if isinstance(c, core.EdObject):
                c.name = _unique_name(c.name, [o.name for o in self.doc.objects])
                c.translate(off, 0, off)
                self.doc.objects.append(c)
            elif isinstance(c, core.EdSnia):
                c.name = _unique_name(c.name, [s.name for s in self.doc.snias])
                c.pos = (c.pos[0] + off, c.pos[1], c.pos[2] + off)
                self.doc.snias.append(c)
            elif isinstance(c, core.EdLight):
                c.name = _unique_name(c.name, [l.name for l in self.doc.lights])
                c.pos = (c.pos[0] + off, c.pos[1], c.pos[2] + off)
                self.doc.lights.append(c)
            new_sel.append(c)
        self.doc.dirty = True
        self.selected = new_sel
        self.selection = new_sel[-1] if new_sel else None
        self.refresh_tree()
        self.build_inspector()
        self.vp.request_redraw()
        self.log("Pasted %d item(s)." % len(new_sel))

    def on_save_instant(self):
        if self.doc.source_path:
            self._do_save(self.doc.source_path)
        else:
            self.on_save()

    def _log_cols(self):
        try:
            w = self.logbox.winfo_width()
        except Exception:
            return 52
        if w <= 1:
            return 52
        c = getattr(self, "_logcols_cache", None)
        if c and c[0] == w:
            return c[1]
        try:
            import tkinter.font as _tkfont
            adv = _tkfont.Font(font=self.logbox.cget("font")).measure("0") or 8
        except Exception:
            adv = 8
        cols = max(24, int((w - 8) / adv))
        self._logcols_cache = (w, cols)
        return cols

    def log(self, msg):
        cols = self._log_cols()
        out = []
        for raw in str(msg).split("\n"):
            if len(raw) <= cols:
                out.append(raw)
                continue
            body = raw.lstrip()
            lead = raw[:len(raw) - len(body)]
            cont = lead + "  "
            line = lead
            first = True
            for w in body.split(" "):
                if not w:
                    continue
                if first:
                    line += w
                    first = False
                elif len(line) + 1 + len(w) <= cols:
                    line += " " + w
                else:
                    out.append(line)
                    line = cont + w
            out.append(line)
        self.logbox.insert("end", "\n".join(out) + "\n")
        self.logbox.see("end")

    def _reset_history(self):
        self.hide_reset()
        self.views_changed()
        self._undo.clear()
        self._redo.clear()
        self.selection = None
        self.selected = []
        self.clipboard = []
        self.face_sel = None
        self.motion_path = None
        self.motion_path_keys = None
        self.motion_path_frame = None
        try:
            self.stop_preview(quiet=True)
        except Exception:
            self.anim_preview = None
        try:
                                                                             
                                                                           
                                                                             
                                                                         
                           
            self._cine_playing = False
            self._cine = None
            self._cine_saved = None
            self._cine_slider = None
            self._campath_key = None
            self._campath = None
            self._cins_key = None
            self._cins = None
        except Exception:
            pass
        try:
            self.vp._fogv_key = None
            self.vp._fogv = []
        except Exception:
            pass
        try:
            for w in self.inspector.winfo_children():
                w.destroy()
        except Exception:
            pass
        try:
            self.vp.forget_document()
            self.vp.request_redraw()
        except Exception:
            pass

    def _new_level(self, seed=False):
        self.doc = core.EditorDoc()
        self.pj_changed()
        self.motion_path = None
        self._reset_history()
        if seed:
            self.doc.textures = ["stone_w", "white"]
            self.doc.add_box("Floor", 0, 60, -0.5, 0, 0, 60, tex="stone_w")
            self.doc.add_snia("start_pos", 30.0, 1.0, 30.0)
            self.doc.add_snia(SHADOW_LIGHT_NAME, *shadow_light_pos(30.0, 0.0, 30.0),
                              script=SHADOW_LIGHT_SHEET)
            self.doc.dirty = False
        self.refresh_tree()
        self.vp.frame_all()
        self.log("New level. %d object(s), %d spawn point(s)."
                 % (len(self.doc.objects), len(self.doc.snias)))

    def on_new(self):
        if self._confirm_discard():
            self._new_level(seed=True)
            self.grid_fit_opened()

    def _offer_offset_fix(self, path):
        doc = self.doc
        n = getattr(doc, "_offset_fixes", 0) or 0
        if getattr(doc, "_offset_fix_failed", False):
            self.log("  ! some chunk end offsets in this file are stale and could not all be "
                     "worked out (it was edited outside the editor). Saving it from here can cut "
                     "text short: keep a copy of the file first.")
            messagebox.showwarning(
                "Level edited outside the editor",
                "This file was changed by a tool that did not update its chunk sizes, and the "
                "editor could not work all of them out.\n\nSaving it from here can cut scripts "
                "short. Keep a copy of the file, or undo the outside edit and make it in the "
                "editor's script pane instead.")
        if not n:
            return
        old = getattr(doc, "_disk_bytes", None)
        nb = core.count_changed_bytes(old, doc._source_bytes) if old else 0
        self.log("  %d chunk end offsets in this file were stale (the level was edited by a "
                 "tool that did not update them). The game reads chunks in order and ignores "
                 "them; the editor corrected them in memory, so every SNIA and LPTA is read."
                 % n)
        if not messagebox.askyesno(
                "Stale chunk offsets (optional fix)",
                "%d chunk end offsets in this level are stale. The game does not use them, "
                "so the level plays fine as it is, but other tools may lose SNIAs, LPTAs or "
                "objects when reading it. The editor has corrected them in memory.\n\n"
                "Write the corrected offsets into the file now?\n\n"
                "Only the offset numbers change (%d bytes); every object, SNIA, LPTA, light, "
                "texture and script stays byte for byte the same. A backup is kept as "
                "%s.\n\nSaving the level from the editor also writes them."
                % (n, nb, os.path.basename(path) + ".pre_offsets")):
            return
        try:
            bak = path + ".pre_offsets"
            if not os.path.exists(bak):
                with open(bak, "wb") as fh:
                    fh.write(old)
            with open(path, "wb") as fh:
                fh.write(doc._source_bytes)
            doc._disk_bytes = None
            self.log("  wrote the corrected offsets to %s (backup %s)"
                     % (os.path.basename(path), os.path.basename(bak)))
        except Exception as e:
            messagebox.showerror(
                "Could not write the file",
                "%s\n\nIf the level is under Program Files, Windows may block writing "
                "there; copy it somewhere else, or run the editor as administrator. "
                "The level stays corrected in memory either way." % e)

    def _load_level(self, path):
        win = LW.for_file(self.root, "Opening level", path, THEME)
        vp = self.vp
        vp._hold = True
        try:
            doc = core.load_lg(path, win.step)
            self.doc = doc
            self.pj_changed()
            try:
                T2.prim_load(self.doc, path)
            except Exception:
                pass
            win.step(0.51, "Filling the lists")
            self._reset_history()
            vp.invalidate_textures()
            self.refresh_tree()
            vp.frame_all()
            try:
                vp.load_level_textures(lambda p, t: win.step(0.56 + 0.17 * p, t))
            except Exception:
                pass
            self.grid_fit_opened(path)
            win.step(0.73, "Drawing the level")
            vp._hold = False
            vp._do_repaint()
            win.step(1.0, "Done")
        finally:
            vp._hold = False
            win.close()
            vp.request_redraw()

    def open_old_playtest(self):
        import wr_playtest as PT
        if not self._confirm_discard():
            return
        path = filedialog.askopenfilename(title="Earlier playtest copies (newest 20 of each level)",
                                          initialdir=PT.old_dir(), filetypes=[("Will Rock level", "*.lg")])
        if not path:
            return
        try:
            self._load_level(path)
            self.doc.source_path = None
            self.doc.dirty = True
            self.log("Opened the copy %s. Save it under a name of your own." % os.path.basename(path))
        except Exception as e:
            messagebox.showerror("Open failed", "%s\n\n%s" % (e, traceback.format_exc()))

    def on_open(self):
        if not self._confirm_discard():
            return
        path = filedialog.askopenfilename(
            title="Open Will Rock .lg",
            filetypes=[("Will Rock level", "*.lg"), ("All files", "*.*")])
        if not path:
            return
        try:
            self._load_level(path)
            self.log("Opened %s" % os.path.basename(path))
            self.log("  %d objects, %d SNIA, %d lights, %d LPTA, %d textures" % (
                len(self.doc.objects), len(self.doc.snias),
                len(self.doc.lights), len(self.doc.lptas), len(self.doc.textures)))
            if self.doc.actor_meshes:
                self.log("  %d LPTA actor meshes positioned in world space" %
                         len(self.doc.actor_meshes))
            if self.doc.lightmap_names:
                self.log("  lightmap atlas: %s" % ", ".join(self.doc.lightmap_names[:3]))
            self._offer_offset_fix(path)
            rep = getattr(self.doc, "_repaired_objects", []) or []
            if rep:
                self.log("  ! %d object(s) had BROKEN chunk offsets on disk "
                         "and were repaired:" % len(rep))
                self.log("      %s" % ", ".join(rep[:10])
                         + (" ..." if len(rep) > 10 else ""))
                self.log("    Save the level to write the corrected structure.")
                messagebox.showwarning(
                    "Level repaired on load",
                    "%d object(s) in this level had corrupt chunk offsets - the "
                    "cause of levels that crash the game once they get big "
                    "enough.\n\nThey have been marked for regeneration. SAVE the "
                    "level to write the repaired version." % len(rep))
            warn = getattr(self.doc, "_load_warn", None)
            if warn:
                self.log("  note: " + warn)
            perr = getattr(core, "PARSER_ERROR", None)
            if perr:
                self.log("  ! tpl_parser_ver4 unavailable (%s)" % perr)
                self.log("    using byte-level fallback; actor textures may be "
                         "less accurate.")
        except Exception as e:
            messagebox.showerror("Open failed", "%s\n\n%s" % (e, traceback.format_exc()))

    def _lightmap_params(self):
        cur = getattr(self.doc, "smooth_angle", None)
        if cur is None:
            try:
                import wr_lightmap_export as _LX
                cur = _LX.DEFAULT_SMOOTH_ANGLE
            except Exception:
                cur = 60.0
        _mem = lightmap_saved_settings(self._load_cfg_value(
            "lightmap_bake", {}, want=dict, own_only=True), getattr(self.doc, "bake_look", None))
        _keep, _expose = float(_mem["keep"]), float(_mem["expose"])
        _n = {"none": 0, "flagged": 0, "marked": 0, "all": 0, "original": 0}
        try:
            import wr_lightmap_export as _LX
            for _k in ("flagged", "marked", "all", "original"):
                _n[_k] = len(_LX.shadow_casters(self.doc, _k))
        except Exception:
            pass
        _reach = {}
        try:
            import wr_lightmap_export as _LX
            for _k in ("marked", "flagged"):
                if _n[_k]:
                    _reach[_k] = _LX.caster_reach(self.doc, samples=200,
                                                  policy=_k)
        except Exception:
            pass

        def _pct(k):
            r = _reach.get(k) or []
            return max([x[1] for x in r] or [0.0])

        _default = "original" if _n["original"] else "none"

        _lines = ["Hard shadows - which lights cast one. This level:",
                  "   original  like the shipped levels: local lights and   %d"
                  % _n["original"],
                  "             the main sun; dim fill suns cast none",
                  "   none      off"]
        _lines.append("   ticked    lights with the box ticked   %d%s"
                      % (_n["flagged"],
                         "   reaches %.0f%% of the geometry" % _pct("flagged")
                         if _n["flagged"] else ""))
        _lines.append("   authors   near == far >= 1000          %d%s"
                      % (_n["marked"],
                         "   reaches %.0f%% of the geometry" % _pct("marked")
                         if _n["marked"] else ""))
        _lines.append("   all       every light                  %d" % _n["all"])
        _lines.append("")
        _lines.append("A sun is a light with near == far >= 1000 (no falloff).")
        _lines.append("Light ▸ Make this a lightmap sun sets it.")
        _shadow_note = "\n".join(_lines)
        vals = self._form("Bake lightmap", [
            (None, "512 matches every shipped lightmap. Density is fitted to\n"
                   "the atlas, so bigger means sharper, not more coverage.",
             "note", None, None),
            ("size", "Atlas size (px)", "int", 512, None),
            (None, _shadow_note, "note", None, None),
            ("casters", "Hard shadows from", "choice", _default,
             ("original", "none", "ticked", "authors", "all")),
            (None, "Smoothing blends normals across faces meeting at less\n"
                   "than this angle, also between objects whose corners\n"
                   "touch. 0 = fully faceted.",
             "note", None, None),
            ("smooth", "Smoothing angle (deg)", "float", cur, None),
            (None, "LPTA actors always cast into the bake. Ticked, they get\n"
                   "the light too, like in the shipped levels. Parts named\n"
                   "&ln stay unlit.",
             "note", None, None),
            ("actors", "Light the LPTA actors too", "bool", True, None),
            (None, "auto keeps the game's sharpness and starts another page\n"
                   "whenever the last one is full. Each page is its own .pct.\n"
                   "A number is a limit: a big level gets blurrier to fit.",
             "note", None, None),
            ("pages", "Lightmap pages", "choice", "auto",
             ("auto", "1", "2", "3", "4", "5", "6", "8", "12", "16")),
            (None, "Contrast. The shipped levels use 0 / 1.0 / 0: shadows\n"
                   "get no light from the blocked lamp, lights are at their\n"
                   "own strength, and only the level's Ambient light is added.\n"
                   "'Kept in shadow' lets some light through a shadow, and\n"
                   "through walls too: a sun outside then lights the rooms.\n"
                   "Exposure scales every lamp, Ambient floor adds extra.\n"
                   "These three are remembered for this level only.",
             "note", None, None),
            ("keep", "Light kept in shadow (0-1)", "float", _keep, None),
            ("expose", "Exposure", "float", _expose, None),
            ("ambient", "Ambient floor (0-1)", "float",
             float(_mem["ambient"]), None),
            (None, "Things closer to a surface than this cast no shadow on it.\n"
                   "The shipped lightmaps do the same. Without it, beams,\n"
                   "trims and touching blocks leave dark blotches.\n"
                   "If light shows under a thin wall, lower it (0 = off).\n"
                   "Remembered for this level only.",
             "note", None, None),
            ("gap", "Shadows start at (units)", "float", float(_mem["gap"]), None),
            (None, "Sharpness. The game bakes at 1 texel per world unit;\n"
                   "a small level has room for more, and gets up to this\n"
                   "many on one page (1 = always the game's density).",
             "note", None, None),
            ("density", "Max texels per unit", "float",
             float(_mem["density"]), None),
            (None, "Softening blurs shadow edges and the small steps\n"
                   "between texels. off = sharp, heavy = blurriest.",
             "note", None, None),
            ("soften", "Softening", "choice", str(_mem["soften"]),
             ("off", "light", "heavy")),
            (None, "Reach. A lightmap sun (near == far >= 1000) always\n"
                   "reaches everything. This makes EVERY omni light reach\n"
                   "every surface at full strength (no falloff). Leave it off\n"
                   "for the game's own levels: torches would turn the whole\n"
                   "level yellow and wash out the shadows. It is off again\n"
                   "for the next level.",
             "note", None, None),
            ("unlimited", "Every light has unlimited reach", "bool",
             bool(getattr(self.doc, "bake_unlimited", False)), None),
        ], side_help=True)
        if not vals:
            return None
        ang = max(0.0, min(180.0, vals["smooth"]))
        self.doc.smooth_angle = ang
        _pol = {"none": "none", "ticked": "flagged", "original": "original",
                "authors": "marked", "all": "all"}.get(
                    str(vals.get("casters", "none")), "none")
        _mem = dict(model=LIGHTMAP_BAKE_DEFAULTS["model"],
                    keep=max(0.0, min(1.0, float(vals["keep"]))),
                    expose=max(0.0, min(8.0, float(vals["expose"]))),
                    ambient=max(0.0, min(1.0, float(vals["ambient"]))),
                    gap=max(0.0, min(50.0, float(vals["gap"]))),
                    density=max(1.0, min(16.0, float(vals["density"]))),
                    soften=str(vals["soften"]))
        self.doc.bake_unlimited = bool(vals["unlimited"])
        self.doc.bake_look = {k: _mem[k] for k in ("keep", "expose", "ambient", "gap")}
        try:
            self._save_cfg_value("lightmap_bake", _mem)
        except Exception:
            pass
        return self._bake_kwargs(_mem, dict(
            size=max(64, min(4096, vals["size"])),
            shadows=(_pol != "none"), caster_policy=_pol,
            smooth_angle=ang,
            bake_actors=bool(vals["actors"]),
            max_pages=None if vals["pages"] == "auto" else int(vals["pages"])))

    def _bake_kwargs(self, mem, base=None):
        m = lightmap_saved_settings(mem, getattr(self.doc, "bake_look", None))
        a = float(m["ambient"])
        if float(m["keep"]) > 0:
            self.log("  ! light kept in shadow is %g: that much of every lamp and sun also goes through walls"
                     " (0 = like the game)" % float(m["keep"]))
        if abs(float(m["expose"]) - 1.0) > 1e-6 or a > 0:
            self.log("  ! exposure %g, ambient floor %g (the game uses 1 and 0)" % (float(m["expose"]), a))
        out = dict(base or {})
        out.update(
            shadow_keep=float(m["keep"]), light_scale=float(m["expose"]),
            shadow_gap=float(m["gap"]),
            ambient=(a, a, min(1.0, a * 1.2)),
            soften={"off": 0, "light": 1, "heavy": 2}.get(
                str(m["soften"]), 1),
            max_density=float(m["density"]))
        if getattr(self.doc, "bake_unlimited", False):
            out["unlimited_all"] = True
            self.log("  ! every light has unlimited reach for this bake: lamps light the whole level")
        return out

    def _with_bake_window(self, path, fn):
        win = LW.BakeWindow(self.root, os.path.basename(path), THEME)
        self.vp._hold = True
        try:
            return fn(win)
        finally:
            self.vp._hold = False
            win.close()
            self.vp.request_redraw()

    def _run_bake(self, level_name):
        try:
            import wr_lightmap_export as LX
        except Exception as e:
            messagebox.showerror("Lightmap", "Cannot load the baker:\n%s" % e)
            return None
        twice = LX.doubled_objects(self.doc)
        if twice:
            names = ", ".join(o.name for o in twice[:8]) + (" ..." if len(twice) > 8 else "")
            got = messagebox.askyesnocancel(
                "Doubled objects",
                "%d object(s) lie exactly on top of an identical one:\n%s\n\n"
                "The lightmap darkens those spots twice, so they look too dark.\n"
                "Delete the extra copies before baking? (Undo brings them back.)"
                % (len(twice), names))
            if got is None:
                return None
            if got:
                self.set_selection(twice)
                self.delete_selected()
        params = self._lightmap_params()
        if params is None:
            return None
        lit = LX.bakeable_objects(self.doc)
        if not lit:
            messagebox.showwarning(
                "Lightmap",
                "Nothing to bake: this level has no lit geometry.\n"
                "(Domain triggers are skipped -- they're invisible volumes.)")
            return None
        if not self.doc.lights:
            if not messagebox.askyesno(
                    "Lightmap",
                    "This level has no lights, so every surface will bake to\n"
                    "the flat ambient colour. Bake anyway?"):
                return None
        self.log("Baking lightmap for %d object(s)…" % len(lit))
        before = self._snapshot("bake lightmap")
        t0 = time.time()
        try:
            atlas, size, layer, stats = self._with_bake_window(
                level_name, lambda win: LX.bake_doc(
                    self.doc, level_name=level_name, progress=win, runner=win.run, **params))
        except LW.BF.Cancelled:
            self.log("  cancelled; the lightmap was not changed")
            return None
        except Exception as e:
            messagebox.showerror("Bake failed", "%s\n\n%s"
                                 % (e, traceback.format_exc()))
            return None
        self._undo = (self._undo + [before])[-self._undo_limit:]
        self._redo.clear()
        self.doc.dirty = True
        self.log("  done in %.1f seconds%s" % (
            time.time() - t0, "" if LW.BF.lib() else " (slow way: wr_bakefast.dll is missing or did not load)"))
        self.log("  atlas %dx%d, %d charts, ~%d texels per surface"
                 % (size, size, stats["charts"], stats.get("median_texels", 0)))
        _occl = stats.get("actor_occluders", 0)
        if _occl:
            _al = stats.get("actors_lit", 0)
            self.log("  %d LPTA actor mesh(es) cast shadows into the bake%s"
                     % (_occl,
                        ("; %d also received light - their templates are "
                         "rebuilt on save" % _al) if _al else
                        " (they receive none - tick 'Light the LPTA actors "
                        "too' to change that)"))
        ang = stats.get("smooth_angle")
        if ang:
            self.log("  smooth shading: %d of %d chart(s) blended at %g deg "
                     "(the rest keep hard edges)"
                     % (stats.get("smoothed_charts", 0), stats["charts"], ang))
        else:
            self.log("  smooth shading OFF - every surface bakes faceted.")
        _pages = stats.get("pages", 1)
        if _pages > 1:
            self.log("  it did not fit in one atlas, so it used %d pages: %s"
                     % (_pages, ", ".join(stats.get("page_layers", []))))
            self.log("    each page is its own .pct; the game needs all.")
        if stats.get("coarser"):
            self.log("  %d object(s) are bigger than a whole page and got fewer texels; split them for sharper light"
                     % stats["coarser"])
        if stats.get("degraded"):
            self.log("  ! only a couple of texels per surface across\n"
                     "    %d page(s) - raise the page limit or size."
                     % _pages)
        self.log("  slot '%s' (id %d) -> layer '%s'"
                 % (stats["slot"], stats["slot_id"], stats["layer"]))
        self.refresh_tree()
        self.vp.request_redraw()
        return atlas, size, layer, stats

    def bake_lightmap_dialog(self):
        path = filedialog.asksaveasfilename(
            title="Bake lightmap and save level as…", defaultextension=".lg",
            initialfile=os.path.basename(self.doc.source_path or "level.lg"), initialdir=self.pj_dir(),
            filetypes=[("Will Rock level", "*.lg")])
        if not path:
            return
        got = self._run_bake(path)
        if not got:
            return
        atlas, size, layer, stats = got
        import wr_lightmap_export as LX
        pct_dir = os.path.dirname(os.path.abspath(path)) or "."
        own = project_of(path)
        if own:
            pct_dir = os.path.join(own, "textures", "lm")
        elif self.tex_root_pct and messagebox.askyesno(
                "Lightmap",
                "Write %s.pct into the game's lightmap folder\n(%s)\n\n"
                "instead of next to the level?" % (layer, LX.lightmap_folder(self.tex_root_pct))):
            pct_dir = LX.lightmap_folder(self.tex_root_pct)
        try:
            written = []
            for ln, rgba in stats.get("atlases") or [(layer, atlas)]:
                if self.tex_root_pct and pct_dir == LX.lightmap_folder(self.tex_root_pct):
                    old = LX.move_old_copy(self.tex_root_pct, ln)
                    if old:
                        self.log("  replaced the older copy %s" % old)
                pct_path, n = LX.write_atlas(rgba, size, ln, pct_dir)
                self.log("  wrote %s (%d bytes)" % (pct_path, n))
                self.vp.register_texture_file(ln, pct_path)
                written.append(ln)
        except Exception as e:
            messagebox.showerror("Lightmap", "Could not write the .pct:\n%s" % e)
            return
        self._do_save(path)
        self.log("  the game needs %s in its textures\\lm folder to show this%s"
                 % (", ".join("%s.pct" % w for w in written),
                    "; Playtest copies it there" if own else ""))

    def remove_lightmaps(self):
        import wr_lightmap_export as LX
        left = LX.leftover_slots(self.doc)
        if not LX.has_lightmaps(self.doc) and not left:
            self.log("This level has no lightmaps.")
            return
        if LX.has_lightmaps(self.doc) and not messagebox.askyesno(
                "Remove lightmaps",
                "This takes all baked light and shadow out of the level.\n"
                "Until you bake again the game draws every surface at full\n"
                "brightness, as if it had a plain white lightmap.\n\n"
                "The .pct files stay on disk and Undo brings everything back.\n"
                "Remove the lightmaps?"):
            return
        self.push_undo("Remove lightmaps")
        n_obj, n_act, names, n_tex, kept = LX.remove_lightmaps(self.doc)
        self.vp.clear_light_probe()
        self.vp.invalidate_display_lists()
        self.refresh_tree()
        self.vp.request_redraw()
        self.log("Removed the lightmaps from %d object(s) and %d actor mesh(es). Undo brings them back."
                 % (n_obj, n_act))
        self.log("  took %d lightmap slot(s) out of the texture list" % n_tex)
        if kept:
            self.log("  %d slot(s) stay as 'white': textures were added after them" % kept)
        if names:
            self.log("  save the level to keep this; the .pct files stay on disk: %s" % ", ".join(names))

    def bake_incremental_dialog(self):
        try:
            import wr_lightmap_export as LX
        except Exception as e:
            messagebox.showerror("Lightmap", "Cannot load the baker:\n%s" % e)
            return
        todo = LX.objects_needing_light(self.doc)
        if not todo:
            messagebox.showinfo(
                "Bake edited objects",
                "Nothing needs lighting: every object already has lightmap "
                "UVs and none has been edited since it was baked.\n\n"
                "Edit or add some geometry first, or use the whole-level bake "
                "to re-light everything.")
            return
        sel = [o for o in self.selected_entities() if isinstance(o, core.EdObject)]
        pages = LX.existing_pages(self.doc)
        names = [o.name for o in (self.doc.objects[i] for i in todo)]
        vals = self._form("Bake edited / new objects", [
            (None, "This level already has %d baked lightmap page(s).\n"
                   "The objects below get their own NEW page; every other\n"
                   "object keeps the lighting it already has."
                   % len(pages), "note", None, None),
            (None, "To light: %s%s"
                   % (", ".join(names[:6]),
                      (" … (%d total)" % len(names)) if len(names) > 6 else ""),
             "note", None, None),
            ("scope", "Objects", "choice",
             "Edited and new (%d)" % len(todo),
             ["Edited and new (%d)" % len(todo)]
             + (["Selection only (%d)" % len(sel)] if sel else [])),
            ("size", "Atlas size for the new page (px)", "int", 512, None),
            (None, "Hard shadows use the whole level as occluders.\n"
                   "'original' = like the shipped levels (local lights and\n"
                   "the main sun); 'ticked' = lights with the box ticked;\n"
                   "'authors' = the near-10000 suns; 'all' = every light.",
             "note", None, None),
            ("casters", "Hard shadows from", "choice", "original",
             ("original", "none", "ticked", "authors", "all")),
            ("smooth", "Smoothing angle (deg, 0 = faceted)", "float",
             getattr(self.doc, "smooth_angle", None) or 60.0, None),
        ])
        if not vals:
            return
        idx = todo
        if vals["scope"].startswith("Selection"):
            byid = {id(o): i for i, o in enumerate(self.doc.objects)}
            idx = [byid[id(o)] for o in sel if id(o) in byid]
            if not idx:
                messagebox.showinfo("Bake edited objects", "Nothing selected.")
                return
        path = filedialog.asksaveasfilename(
            title="Save the level with the new lightmap page as…",
            defaultextension=".lg",
            initialfile=os.path.basename(self.doc.source_path or "level.lg"), initialdir=self.pj_dir(),
            filetypes=[("Will Rock level", "*.lg")])
        if not path:
            return
        self.push_undo("incremental lightmap bake")
        self.log("Baking %d object(s) onto a new lightmap page…" % len(idx))
        try:
            atlas, size, layer, stats = self._with_bake_window(path, lambda win: LX.bake_doc_incremental(
                self.doc, indices=idx, level_name=path,
                size=max(64, min(4096, vals["size"])),
                shadows=(str(vals.get("casters", "none")) != "none"),
                caster_policy={"none": "none", "ticked": "flagged",
                               "original": "original",
                               "authors": "marked", "all": "all"}.get(
                                   str(vals.get("casters", "none")), "none"),
                smooth_angle=max(0.0, min(180.0, vals["smooth"])),
                progress=win, runner=win.run,
                **self._bake_kwargs(self._load_cfg_value(
                    "lightmap_bake", {}, want=dict, own_only=True))))
        except LW.BF.Cancelled:
            self.log("  cancelled; the lightmap was not changed")
            return
        except Exception as e:
            messagebox.showerror("Bake failed",
                                 "%s\n\n%s" % (e, traceback.format_exc()))
            return
        self.log("  new page(s): %s" % ", ".join(stats.get("page_layers",
                                                            [layer])))
        self.log("  lit %d object(s); %d left exactly as they were"
                 % (stats["objects"], stats["untouched_objects"]))
        if stats["existing_pages"]:
            self.log("  pages kept intact: %s" % ", ".join(stats["existing_pages"]))
        pct_dir = os.path.dirname(os.path.abspath(path)) or "."
        own = project_of(path)
        if own:
            pct_dir = os.path.join(own, "textures", "lm")
        elif self.tex_root_pct and messagebox.askyesno(
                "Lightmap",
                "Write %s.pct into the game's lightmap folder\n(%s)\n\n"
                "No writes it next to the level instead."
                % (layer, LX.lightmap_folder(self.tex_root_pct))):
            pct_dir = LX.lightmap_folder(self.tex_root_pct)
        try:
            for ln, rgba in stats.get("atlases") or [(layer, atlas)]:
                if self.tex_root_pct and pct_dir == LX.lightmap_folder(self.tex_root_pct):
                    old = LX.move_old_copy(self.tex_root_pct, ln)
                    if old:
                        self.log("  replaced the older copy %s" % old)
                pct_path, n = LX.write_atlas(rgba, size, ln, pct_dir)
                self.log("  wrote %s (%d bytes)" % (pct_path, n))
                self.vp.register_texture_file(ln, pct_path)
        except Exception as e:
            messagebox.showerror("Lightmap", "Could not write the .pct:\n%s" % e)
            return
        self._do_save(path)
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()

    def editability_report(self):
        try:
            import wr_lightmap_export as LX
            pages = LX.existing_pages(self.doc)
            todo = LX.objects_needing_light(self.doc)
        except Exception:
            pages, todo = [], []
        d = self.doc
        lit = sum(1 for o in d.objects
                  if o.lm_uv_points and o.lm_face_uvs)
        L = []
        L.append("═══ WHAT CAN I EDIT? ═══")
        L.append("  %d objects (%d lightmapped), %d SNIA, %d lights,"
                 % (len(d.objects), lit, len(d.snias), len(d.lights)))
        L.append("  %d embedded actors, lightmap pages: %s"
                 % (len(d.lptas),
                    ", ".join(n for _s, n, _l in pages) if pages else "none"))
        L.append("")
        L.append("  LIVE - takes effect at once:")
        L.append("    instances, scripts, domains, textures,")
        L.append("    new geometry, actors and templates.")
        L.append("")
        if pages:
            L.append("  BAKED - needs a re-bake to show:")
            L.append("    light position, colour and range; moved or")
            L.append("    resized geometry keeps its old lighting.")
            L.append("")
            if todo:
                L.append("  %d object(s) need lighting." % len(todo))
            L.append("  Lightmap ▸ Bake edited / new objects only")
            L.append("    lights just those on a new page and leaves")
            L.append("    the artists' bake alone.")
            L.append("  Lightmap ▸ Bake lightmap (whole level)")
            L.append("    relights everything with this editor's model.")
        else:
            L.append("  No baked lightmap - lights are free to edit,")
            L.append("  but nothing lights the level until you bake.")
        L.append("")
        L.append("  Always kept on save: collision, the light block,")
        L.append("  named selections, actors, unmodelled chunks.")
        for ln in L:
            self.log(ln)
        messagebox.showinfo(
            "What can I edit?",
            ("This level's lighting is BAKED into %d atlas page(s).\n\n"
             "Instances, scripts, domains, textures and new geometry are fully "
             "editable. Light changes and moved geometry need a re-bake.\n\n"
             "Use Lightmap ▸ Bake edited / new objects only to light just what "
             "you changed, on a new page, without losing the original bake.\n\n"
             "Full details are in the log." % len(pages)) if pages else
            ("This level has no baked lightmap - everything is editable. "
             "Bake one to light the geometry.\n\nDetails are in the log."))

    def export_lightmap_pct(self):
        got = self._run_bake(self.doc.source_path or "level.lg")
        if not got:
            return
        atlas, size, layer, stats = got
        import wr_lightmap_export as LX
        d = filedialog.askdirectory(title="Write %s.pct to…" % layer)
        if not d:
            return
        try:
            for ln, rgba in stats.get("atlases") or [(layer, atlas)]:
                pct_path, n = LX.write_atlas(rgba, size, ln, d)
                self.log("Wrote %s (%d bytes)" % (pct_path, n))
                self.vp.register_texture_file(ln, pct_path)
        except Exception as e:
            messagebox.showerror("Lightmap", "Could not write the .pct:\n%s" % e)
            return
        self.log("  ! the .lg was NOT saved - the new lightmap UVs\n"
                 "    only reach the game once you save it")

    def on_save(self):
        path = filedialog.asksaveasfilename(
            title="Save Will Rock .lg", defaultextension=".lg",
            initialfile=os.path.basename(self.doc.source_path or "level.lg"), initialdir=self.pj_dir(),
            filetypes=[("Will Rock level", "*.lg")])
        if not path:
            return
        self._do_save(path)

    def set_playtest_exe(self, path=None):
        import wr_playtest as PT
        if not path:
            path = filedialog.askopenfilename(
                title="Find " + PT.EXE_NAME, initialfile=PT.EXE_NAME,
                filetypes=[("Will Rock rebuild", PT.EXE_NAME), ("Programs", "*.exe")])
        if not path:
            return None
        self.playtest_exe = os.path.abspath(path)
        self._save_cfg_value("playtest_exe", self.playtest_exe)
        self.log("Playtest exe: %s" % self.playtest_exe)
        return self.playtest_exe

    def on_playtest(self, here=None):
        import wr_playtest as PT
        if getattr(self, "_playtest_proc", None) is not None and self._playtest_proc.poll() is None:
            self.log("Playtest: the game is still running; close it first.")
            return
        if not self.confirm_discard_script():
            return
        root = getattr(self, "game_root", None)
        if not root:
            messagebox.showwarning("Playtest", "Set the game folder first (the Will Rock install with "
                                   "scenes, textures and bin\\willrock.ini).")
            self.set_game_root()
            root = getattr(self, "game_root", None)
            if not root:
                return
        exe = PT.find_exe(root, getattr(self, "playtest_exe", None)
                          or self._load_cfg_value("playtest_exe", None))
        if not exe:
            messagebox.showinfo("Playtest", "Point the editor at %s (the decompiled game build)." % PT.EXE_NAME)
            exe = self.set_playtest_exe()
            if not exe:
                return
        if not core.has_ground(self.doc):
            self.log("Playtest: " + core.NO_GROUND.replace("\n\n", " "))
            messagebox.showwarning("Playtest", core.NO_GROUND)
            return
        if here is None and self.playtest_opts()["engine"] == "game" and self.playtest_opts().get("at_camera"):
            import wr_views as VW
            if VW.floor_under(self.doc, self.vp.cam.eye()) is not None:
                return self.play_from_here()
            self.log("Playtest: no floor under the camera, so the game starts at start_pos.")
        path = PT.playtest_path(self.doc)
        if here is None:
            PT.keep_old(path)
        else:
            path = path[:-len("_playtest.lg")] + "_here.lg"
        try:
            win = LW.for_doc(self.root, "Saving the playtest copy", path, THEME, self.doc)
            try:
                back = here() if here is not None else None
                try:
                    blob = core.save_lg_copy(self.doc, path, win.step)
                finally:
                    if back is not None:
                        back()
                win.step(1.0, "Done")
            finally:
                win.close()
        except Exception as e:
            self.log("Playtest: save failed: %s: %s" % (type(e).__name__, e))
            messagebox.showerror("Playtest", "The level could not be saved for the playtest:\n\n%s" % e)
            return
        if self.pj_dir() and self.pj_put(self.pj_dir(), ask=False) is None:
            return
        self.log("Playtest: saved %s (%d bytes); checking it with the game's loader..." % (path, len(blob)))
        for w in getattr(self.doc, "_tex_warnings", []):
            self.log("  ! " + w)
        self.doc._tex_warnings = []
        self.root.update_idletasks()
        ok, summary, errors, out = PT.check_level(exe, root, path)
        self.log("Playtest: " + summary)
        for l in errors[:40]:
            self.log("  " + l)
        if not ok:
            detail = "\n".join(errors[:15]) or "\n".join(out[-15:])
            messagebox.showerror("Will Rock", "The game cannot run this level: %s.\n\n%s\n\n"
                                 "(See the log for the whole list.)" % (summary, detail))
            return

        def ended(code):
            def show():
                self.log("Playtest: the game %s." % PT.describe_exit(code))
                self.play_report(root, bool(_game))
                if code and (code & 0xFFFFFFFF) >= 0xC0000000:
                    messagebox.showerror("Will Rock", "The game %s while playing this level."
                                         % PT.describe_exit(code))
            try:
                self.root.after(0, show)
            except Exception:
                pass
        try:
            if os.path.isfile(PT.marks_path()):
                os.remove(PT.marks_path())
            _env, _win = self.playtest_env_now()
            _game = PT.find_game_exe(root) if self.playtest_opts()["engine"] == "game" else None
            if self.playtest_opts()["engine"] == "game" and not _game:
                self.log("Playtest: %s was not found, so the test build is used." % PT.GAME_NAME)
            if _game:
                _skip = sorted(k for k in _env if k.startswith(("WR_NOF", "WR_NOSP")))
                if _skip:
                    self.log("  ! some playtest options work only in the test build (File > Playtest options)")
                _g = self.playtest_opts().get("weapons")
                _env = {k: v for k, v in _env.items() if k in ("WR_GOD", "WR_DBGINFO", "WR_NOAI")}
                _env.update({"WR_GUNS": "all"} if _g == "all" else {"WR_GUNS": "shovel"} if _g == "shovel only"
                            else {"WR_GUNS": "none"} if _g == "no weapons" else {})
                exe = _game
            _env["WR_MARKS"] = PT.marks_path()
            _env.setdefault("WR_DBGINFO", "0")
            self._playtest_proc = (PT.launch_game if _game else PT.launch)(
                exe, root, path, on_exit=ended, env_extra=_env, windowed=_win)
            _said = ["%s=%s" % kv for kv in sorted(_env.items()) if kv[0] != "WR_MARKS" and kv != ("WR_DBGINFO", "0")]
            if _said:
                self.log("Playtest options: %s" % ", ".join(_said))
        except OSError as e:
            messagebox.showerror("Playtest", "Could not start %s:\n\n%s" % (exe, e))
            return
        self.log("Playtest: started %s" % os.path.basename(exe))

    def _do_save(self, path):
        if not self.confirm_discard_script():
            return
        try:
            win = LW.for_doc(self.root, "Saving level", path, THEME, self.doc)
            try:
                was = self.doc.source_path
                blob = core.save_lg(self.doc, path, win.step)
                win.step(0.92, "Checking the file")
                try:
                    XF.carry(was, path)
                except OSError as _xe:
                    self.log("  (extra files not copied: %s)" % _xe)
                try:
                    T2.prim_save(self.doc, path)
                except Exception as _pe:
                    self.log("  (primitive settings not saved: %s)" % _pe)
                rep = core.verify_blob(blob)
                win.step(0.96, "Checking the engine limits")
                try:
                    _lim = core.check_engine_limits(self.doc)
                except Exception as _le:
                    _lim = []
                    self.log("  (engine limit check failed: %s)" % _le)
                _ground = core.blob_has_ground(blob)
                win.step(1.0, "Done")
            finally:
                win.close()
            self.log("Saved %s (%d bytes)" % (os.path.basename(path), len(blob)))
            self.views_saved(was, path)
            if project_of(path) != getattr(self, "_pj_last", None):
                self.pj_changed()
            self._pj_memo = None
            for _sev, _msg in _lim:
                self.log("  %s %s" % ("!!" if _sev == "over" else "! ", _msg))
            _over = [m for s, m in _lim if s == "over"]
            if _over:
                messagebox.showwarning(
                    "Engine limit exceeded",
                    "The level was saved, but it goes past what the game engine can hold:\n\n- "
                    + "\n- ".join(_over[:10])
                    + ("\n\n...and %d more (see the log)." % (len(_over) - 10) if len(_over) > 10 else ""))
            for w in getattr(self.doc, "_tex_warnings", []):
                self.log("  ! " + w)
            self.doc._tex_warnings = []

            probs = getattr(self.doc, "_structure_problems", []) or []
            if probs:
                self.log("  !! STRUCTURE CHECK FAILED - %d bad chunk offset(s):"
                         % len(probs))
                for p in probs[:8]:
                    self.log("       " + p)
                if len(probs) > 8:
                    self.log("       ... and %d more" % (len(probs) - 8))
                messagebox.showerror(
                    "Level structure is broken",
                    "The saved file has %d chunk(s) whose end offset doesn't "
                    "line up with its parent.\n\n"
                    "The editor can still re-open it, but the ENGINE follows "
                    "these offsets and will crash on load.\n\n"
                    "Re-opening this file will repair the affected objects "
                    "automatically (they get regenerated instead of copied "
                    "verbatim). Details are in the log." % len(probs))
            else:
                self.log("  structure check: %d bytes, all chunk offsets tile "
                         "correctly." % len(blob))
            if "error" in rep:
                self.log("  VERIFY ERROR: " + rep["error"])
            else:
                tags = " ".join(t for t, _ in rep["toplevel"])
                need = ["0155", "00F0", "01B8", "021D"]
                ok = all(t in tags for t in need)
                self.log("  tags: " + tags)
                self.log("  meshes=%d snia=%d lights=%d  structure_ok=%s" % (
                    len([o for o in rep["objects"] if o["nf"]]),
                    len(rep["snia"]), rep["lights"], ok))
            if not _ground:
                self.log("  !! " + core.NO_GROUND.replace("\n\n", " "))
                messagebox.showwarning("Saved, but it will not load", "The file is saved.\n\n" + core.NO_GROUND)
        except Exception as e:
            messagebox.showerror("Save failed", "%s\n\n%s" % (e, traceback.format_exc()))

    def unapplied_keys(self):
        w = getattr(self, "_pose_window", None)
        return w is not None and any(r.dirty for r in w.rigs.values())

    def _ask_to_save(self, title, verb):
        keys = self.unapplied_keys()
        if not (self.doc.dirty or keys or self.has_unapplied_script()):
            return True
        ans = messagebox.askyesnocancel(
            title,
            "%s has changes that are not saved.%s\n\n"
            "Yes  = Save and %s\nNo   = %s and lose them\nCancel = Go back"
            % (os.path.basename(self.doc.source_path or "The new level"),
               "\nThe keys in Animate parts are not applied yet; Yes applies them too." if keys else "",
               verb, verb.capitalize()))
        if ans is None:
            return False
        if ans:
            self.doc.dirty = True
            if keys:
                self._pose_window.apply()
            self.on_save_instant()
            return not self.doc.dirty
        return True

    def on_quit(self):
        if self._ask_to_save("Save before closing?", "close"):
            self.root.destroy()

    def _confirm_discard(self):
        return self._ask_to_save("Save this level first?", "go on")

    def _callback_failed(self, kind, value, tb):
        text = "".join(traceback.format_exception(kind, value, tb))
        sys.stderr.write(text)
        path = os.path.join(os.path.dirname(self._cfg_path()), "wr_lgedit_errors.txt")
        try:
            import time
            old = ""
            if os.path.isfile(path):
                with open(path, encoding="utf-8", errors="replace") as fh:
                    old = fh.read()[-200000:]
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(old + time.strftime("%Y-%m-%d %H:%M:%S\n") + text + "\n")
        except OSError:
            pass
        try:
            self.log("  !! Something went wrong: %s. Details are in %s" % (value or kind.__name__, os.path.basename(path)))
        except Exception:
            pass

    def refresh_tree(self):
        try:
            if getattr(self, "objpanel", None) is not None:
                self.objpanel.refresh()
        except Exception:
            pass
        self.tree.delete(*self.tree.get_children())
        self._tree_map = {}

        tex = self.tree.insert("", "end", text="Textures (%d)" % len(self.doc.textures), open=False)
        for i, t in enumerate(self.doc.textures):
            self.tree.insert(tex, "end", text="%d  %s" % (i, t))

        obj = self.tree.insert("", "end", text="Objects (%d)" % len(self.doc.objects), open=True)
        for o in self.doc.objects:
            tag = "◆ domain" if o.is_domain else "▣ mesh"
            iid = self.tree.insert(obj, "end", text="%s   %s%s" % (o.name, tag, "" if shown(o) else "   (hidden)"))
            self._tree_map[iid] = o

        place_nodes(self.doc)
        if self.doc.nodes:
            gr = self.tree.insert("", "end", text="Groups with a script (%d)" % len(self.doc.nodes), open=True)
            for n in self.doc.nodes:
                iid = self.tree.insert(gr, "end", text="\u29c9 %s" % n.name)
                self._tree_map[iid] = n

        sn = self.tree.insert("", "end", text="SNIA (%d)" % len(self.doc.snias), open=True)
        for s in self.doc.snias:
            iid = self.tree.insert(sn, "end", text="⌖ %s%s" % (s.name, "" if shown(s) else "   (hidden)"))
            self._tree_map[iid] = s

        lt = self.tree.insert("", "end", text="Lights (%d)" % len(self.doc.lights), open=False)
        for lg in self.doc.lights:
            iid = self.tree.insert(lt, "end", text="✦ %s (%s)" % (lg.name, lg.ltype))
            self._tree_map[iid] = lg

        by_tpl = {}
        for m in (self.doc.actor_meshes or []):
            by_tpl.setdefault(m.actor, []).append(m)
        pv = getattr(self.doc, "tpl_preview_src", None) or {}
        pv_snia = {}
        if pv:
            try:
                ext = self.vp._external_meshes()
            except Exception:
                ext = ()
            for s in self.doc.snias:
                if (s.tpl or "") in pv and s.tpl not in by_tpl:
                    ms = [m for m in ext if getattr(m, "inst_name", "") == s.name]
                    if ms:
                        by_tpl[s.tpl] = ms
                        pv_snia[s.tpl] = s
        if by_tpl or self.doc.lptas:
            lp = self.tree.insert("", "end",
                                  text="LPTA actors (%d)" % max(len(by_tpl),
                                                                len(self.doc.lptas)),
                                  open=False)
            scripted = tpl_sheets(self.doc)
            for tn in sorted(by_tpl):
                ms = by_tpl[tn]
                mark = "\u2699" if (scripted.get(tn) or "").strip() else "\u25a8"
                src = pv.get(tn)
                iid = self.tree.insert(
                    lp, "end",
                    text="%s %s  (%d mesh%s%s)" % (mark, self.doc.tpl_shown(tn), len(ms),
                                                   "" if len(ms) == 1 else "es",
                                                   (", from %s" % os.path.basename(src)) if src else ""))
                self._tree_map[iid] = pv_snia.get(tn) or ms[0]
                if tn in pv_snia:
                    continue
                for m in ms:
                    sub = self.tree.insert(lp if False else iid, "end",
                                           text="\u25a1 %s" % m.shown_node)
                    self._tree_map[sub] = m
            for a in self.doc.lptas:
                if a.name in by_tpl:
                    continue
                self.tree.insert(lp, "end", text="\u2699 %s (raw)" % a.name)

        if self.doc.lightmap_names:
            lm = self.tree.insert("", "end",
                                  text="Lightmaps (%d)" % len(self.doc.lightmap_names), open=False)
            for nm in self.doc.lightmap_names:
                self.tree.insert(lm, "end", text="\u2600 %s" % nm)
        self.find_filter()

    def _on_tree_select(self, _e):
        sel = self.tree.selection()
        if not sel:
            return
        rows = [e for e in (self._tree_map.get(i) for i in sel) if e is not None]
        if len(rows) > 1:
            self._tree_echo = None
            if {id(e) for e in rows} == {id(e) for e in self.selected}:
                return
            old = {id(e) for e in self.selected}
            self.selected = rows
            self.selection = next((e for e in rows if id(e) not in old), rows[-1])
            self._tree_many = True
            self.build_inspector()
            self.vp.request_redraw()
            return
        obj = self._tree_map.get(sel[0])
        echo, self._tree_echo = getattr(self, "_tree_echo", None), None
        if obj is not None and echo is obj and self.selection is obj:
            return
        if obj is not None:
            if obj not in self.selected or getattr(self, "_tree_many", False):
                self.selected = [obj]
            self._tree_many = False
            self.selection = obj
            self.build_inspector()
            self.vp.request_redraw()

    def build_inspector(self):
        self._auto_light_preview()
        for w in self.inspector.winfo_children():
            w.destroy()
        self._current_apply = None
        self._ac_hint = None
        self._script_widget = None
        self._script_entity = None
        self._script_committed = ""
        o = self.selection
        if isinstance(o, core.EdObject):
            self._inspect_object(o)
        elif isinstance(o, core.EdSnia):
            self._inspect_snia(o)
        elif isinstance(o, core.EdLight):
            self._inspect_light(o)
        elif isinstance(o, core.EdActorMesh):
            self._inspect_actor(o)
        elif isinstance(o, core.EdNode):
            self._inspect_node(o)
        self._bind_inspector_wheel()

    def _bind_inspector_wheel(self):
        fn = getattr(self, "_insp_wheel", None)
        if fn is None:
            return
        for w in self._walk(self.inspector):
            if isinstance(w, (tk.Text, tk.Listbox)):
                continue
            for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                try:
                    w.bind(seq, fn)
                except Exception:
                    pass

    def register_script_widget(self, widget, entity, getter):
        self._script_widget = widget
        self._script_entity = entity
        self._script_committed = getter()
        try:
            import wr_scriptassist as SA
            SA.attach(self, widget, entity)
        except Exception:
            pass
        try:
            import wr_scriptnum as SN
            self._script_copy_next = SN.attach(self, widget)
        except Exception:
            self._script_copy_next = None

    def has_unapplied_script(self):
        w = getattr(self, "_script_widget", None)
        if w is None:
            return False
        try:
            if not w.winfo_exists():
                return False
            cur = w.get("1.0", "end").strip()
        except Exception:
            return False
        return cur != (getattr(self, "_script_committed", "") or "").strip()

    def confirm_discard_script(self):
        if not self.has_unapplied_script():
            return True
        ent = getattr(self, "_script_entity", None)
        nm = getattr(ent, "name", "this entity")
        ans = messagebox.askyesnocancel(
            "Unapplied script changes",
            "The script for '%s' has been edited but NOT applied.\n\n"
            "Yes  = Apply the changes now\n"
            "No   = Discard them\n"
            "Cancel = Go back" % nm)
        if ans is None:
            return False
        if ans:
            fn = getattr(self, "_current_apply", None)
            if fn:
                fn()
        return True

    def _register_apply(self, fn):
        def _wrapped(_inner=fn):
            _inner()
            w = getattr(self, "_script_widget", None)
            if w is not None:
                try:
                    if w.winfo_exists():
                        self._script_committed = w.get("1.0", "end").strip()
                except Exception:
                    pass
        self._current_apply = _wrapped

        def _on_return(_e=None):
            if self._current_apply:
                self._current_apply()
            return "break"
        for w in self._walk(self.inspector):
            if isinstance(w, tk.Entry) and not getattr(w, "_own_return", False):
                w.bind("<Return>", _on_return)

    def _walk(self, parent):
        for c in parent.winfo_children():
            yield c
            yield from self._walk(c)

    def _row(self, parent, label, value, r, choices=None, describe=None):
        ttk.Label(parent, text=label).grid(row=r, column=0, sticky="w", pady=1)
        var = tk.StringVar(value=str(value))
        e = tk.Entry(parent, textvariable=var, bg=THEME["bg_field"],
                     fg=THEME["fg_text"], insertbackground=THEME["fg_text"], width=22)
        e.grid(row=r, column=1, sticky="we", pady=1)
        if choices:
            self._attach_autocomplete(e, var, choices, describe)
        return var

    def _attach_autocomplete(self, entry, var, choices, describe=None):
        items = sorted({c for c in choices if c}, key=lambda s: s.lower())
        state = {"matches": [], "i": 0, "typed": None}

        ghost = tk.Label(entry, text="", bg=THEME["bg_field"],
                         fg=THEME["fg_dim"], font=THEME["font_small"],
                         bd=0, padx=0)
        hint = getattr(self, "_ac_hint", None)

        def clear(_e=None):
            state["matches"] = []
            try:
                state["typed"] = var.get()
            except Exception:
                state["typed"] = None
            ghost.config(text="")
            ghost.place_forget()
            if hint is not None:
                hint.config(text="")

        def recompute(_e=None):
            cur = var.get()
            if cur == state["typed"] and _e is not None:
                return
            state["typed"] = cur
            if not cur:
                clear()
                return
            low = cur.lower()
            m = [c for c in items if c.lower().startswith(low) and c != cur]
            state["matches"] = m
            state["i"] = 0
            show()

        def show():
            m = state["matches"]
            if not m:
                clear()
                return
            pick = m[state["i"] % len(m)]
            tail = pick[len(var.get()):]
            ghost.config(text=tail + ("  (%d/%d ⇥)" % (state["i"] % len(m) + 1,
                                                       len(m)) if len(m) > 1
                                      else "  ⇥"))
            try:
                x = entry.winfo_width()
                ghost.place(relx=0, rely=0.5, anchor="w",
                            x=min(4 + 7 * len(var.get()), max(4, x - 60)))
            except Exception:
                pass
            if hint is not None and describe:
                hint.config(text=describe.get(pick, "")[:110])

        def accept(_e=None):
            m = state["matches"]
            if not m:
                return None
            var.set(m[state["i"] % len(m)])
            entry.icursor("end")
            clear()
            state["typed"] = var.get()
            return "break"

        def cycle(step):
            def go(_e=None):
                if not state["matches"]:
                    return None
                state["i"] += step
                show()
                return "break"
            return go

        entry.bind("<KeyRelease>", recompute, add="+")
        entry.bind("<Tab>", accept, add="+")
        entry.bind("<Right>", lambda e: accept(e) if state["matches"]
                   and entry.index("insert") == len(var.get()) else None,
                   add="+")
        entry.bind("<Down>", cycle(1), add="+")
        entry.bind("<Up>", cycle(-1), add="+")
        entry.bind("<Escape>", clear, add="+")
        entry.bind("<FocusOut>", clear, add="+")
        return entry

    def _panel_frame(self, title, subtitle=None):
        box = ttk.Frame(self.inspector)
        box.pack(fill="x", padx=2, pady=(2, 6))
        box.columnconfigure(1, weight=1)
        ttk.Label(box, text=title, font=THEME["font_small"],
                  foreground=THEME["accent"]).grid(row=0, column=0,
                                                   columnspan=4, sticky="w")
        if subtitle:
            ttk.Label(box, text=subtitle, font=THEME["font_small"],
                      foreground=THEME["fg_dim"]).grid(row=1, column=0,
                                                       columnspan=4, sticky="w")
        return box

    def _vertex_panel(self, o):
        import wr_meshedit as ME
        vs = self.vert_selection()
        ids = (sorted(i for i in vs.ids if 0 <= i < len(o.verts))
               if vs is not None and vs.obj is o else [])
        box = self._panel_frame(
            "VERTEX MODE  -  %d of %d selected" % (len(ids), len(o.verts)),
            "click a vertex, Ctrl+drag box, Alt+click piece, G / R / S move it")
        self._through_check(box)

        lb = tk.Listbox(box, height=7, bg=THEME["bg_field"], fg=THEME["fg_text"],
                        font=THEME["font_small"], selectmode="extended",
                        exportselection=False,
                        highlightthickness=0, bd=0)
        lb.grid(row=2, column=0, columnspan=4, sticky="we", pady=(3, 3))
        sb = ttk.Scrollbar(box, orient="vertical", command=lb.yview)
        sb.grid(row=2, column=4, sticky="ns", pady=(3, 3))
        lb.config(yscrollcommand=sb.set)
        shown = ids[:400]
        for i in shown:
            v = o.verts[i]
            lb.insert("end", "%5d   %10.3f %10.3f %10.3f" % (i, v[0], v[1], v[2]))
        if len(ids) > len(shown):
            lb.insert("end", "   … and %d more" % (len(ids) - len(shown)))
        self._vert_listbox = lb

        def _isolate(_e=None):
            sel = [shown[k] for k in lb.curselection() if k < len(shown)]
            if sel:
                self.vert_set(o, sel)
        lb.bind("<Double-Button-1>", _isolate)

        b = ME.bounds(o, ids)
        if b:
            lo, hi, mid = b
            ttk.Label(box, text="centre  %.3f  %.3f  %.3f" % mid,
                      font=THEME["font_small"]).grid(row=3, column=0,
                                                     columnspan=4, sticky="w")
            ttk.Label(box, text="size    %.3f  %.3f  %.3f"
                      % (hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]),
                      font=THEME["font_small"],
                      foreground=THEME["fg_dim"]).grid(row=4, column=0,
                                                       columnspan=4, sticky="w")

        row = ttk.Frame(box)
        row.grid(row=5, column=0, columnspan=5, sticky="we", pady=(4, 0))
        mv = {}
        for k, ax in enumerate("XYZ"):
            ttk.Label(row, text=ax).pack(side="left")
            var = tk.StringVar(value="0")
            e = tk.Entry(row, textvariable=var, width=7, bg=THEME["bg_field"],
                         fg=THEME["fg_text"], insertbackground=THEME["fg_text"])
            e.pack(side="left", padx=(1, 5))
            mv[k] = var

        def _num(k, dflt=0.0):
            try:
                return float(mv[k].get())
            except Exception:
                return dflt

        def _move():
            n = self._vert_op("move vertices",
                              lambda ob, i: ME.move(ob, i, _num(0), _num(1),
                                                    _num(2)))
            if n:
                self.log("Moved %d vertices." % n)

        def _setto():
            done = 0
            for k in range(3):
                try:
                    val = float(mv[k].get())
                except Exception:
                    continue
                if mv[k].get().strip() == "":
                    continue
                done += self._vert_op("set vertex axis",
                                      lambda ob, i, a=k, v=val:
                                      ME.set_axis(ob, i, a, v),
                                      rebuild=False) or 0
            self.build_inspector()
            self.log("Set %d coordinate(s)." % done)

        br = ttk.Frame(box)
        br.grid(row=6, column=0, columnspan=5, sticky="we", pady=(3, 0))
        ttk.Button(br, text="Move by", width=9, command=_move).pack(side="left")
        ttk.Button(br, text="Set to", width=8, command=_setto).pack(side="left",
                                                                    padx=3)
        ttk.Button(br, text="Flatten Y", width=10,
                   command=self.vert_flatten).pack(side="left")

        br2 = ttk.Frame(box)
        br2.grid(row=7, column=0, columnspan=5, sticky="we", pady=(3, 0))
        ttk.Button(br2, text="All", width=5,
                   command=lambda: self.vert_set(o, ME.select_all(o))).pack(
                       side="left")
        ttk.Button(br2, text="None", width=6,
                   command=lambda: self.vert_set(o, ())).pack(side="left", padx=2)
        ttk.Button(br2, text="Invert", width=7,
                   command=lambda: self.vert_set(o, ME.invert(o, ids))).pack(
                       side="left")
        ttk.Button(br2, text="Grow", width=6,
                   command=lambda: self.vert_set(o, ME.grow(o, ids))).pack(
                       side="left", padx=2)
        ttk.Button(br2, text="Shrink", width=7,
                   command=lambda: self.vert_set(o, ME.shrink(o, ids))).pack(
                       side="left")

        br3 = ttk.Frame(box)
        br3.grid(row=8, column=0, columnspan=5, sticky="we", pady=(3, 0))
        ttk.Button(br3, text="Same height", width=12,
                   command=lambda: self.vert_set(
                       o, ME.select_same_height(o, ids))).pack(side="left")
        ttk.Button(br3, text="Smooth", width=8,
                   command=self.vert_smooth).pack(side="left", padx=2)
        ttk.Button(br3, text="Snap…", width=7,
                   command=self.vert_snap_dialog).pack(side="left")
        ttk.Button(br3, text="Weld…", width=7,
                   command=self.vert_weld_dialog).pack(side="left", padx=2)
        try:
            self.build_vert_tools(box, o, 9)
        except Exception:
            self.log("Vertex tools panel failed:\n%s" % traceback.format_exc())

    def _single_faces_button(self, f, o, r):
        if self.face_mode or self.vert_mode or getattr(o, "external", False) or getattr(o, "is_domain", False):
            return r
        ttk.Button(f, text="Texture single faces\u2026", command=self.single_faces_cmd).grid(
            row=r, column=0, columnspan=2, sticky="we", pady=(2, 4))
        return r + 1

    def single_faces_cmd(self):
        if not self.face_mode:
            self._toggle_face_mode()
        self.log("Click a face (Shift+click adds more, Alt+click takes the whole piece), then pick a texture "
                 "in the FACE MODE panel and press Set on faces. Clicking a picture in the Textures tab "
                 "works too. Shift+F leaves face mode.")

    def _face_panel(self, o):
        fs = getattr(self, "face_sel", None)
        ids = sorted(fs[1]) if (fs and fs[0] is o) else []
        parts = self.face_parts()
        total = sum(len(i) for _e, i in parts)
        box = self._panel_frame(
            "FACE MODE  -  %d selected on %d objects" % (total, len(parts)) if len(parts) > 1 else
            "FACE MODE  -  %d of %d selected" % (len(ids), len(o.faces)),
            "click one triangle · Shift+click adds · Alt+click the piece")
        self._through_check(box)
        lb = tk.Listbox(box, height=6, bg=THEME["bg_field"], fg=THEME["fg_text"],
                        font=THEME["font_small"], exportselection=False,
                        highlightthickness=0, bd=0)
        lb.grid(row=2, column=0, columnspan=4, sticky="we", pady=(3, 3))
        sb = ttk.Scrollbar(box, orient="vertical", command=lb.yview)
        sb.grid(row=2, column=4, sticky="ns", pady=(3, 3))
        lb.config(yscrollcommand=sb.set)
        base = o.global_tex_id if o.global_tex_id is not None else getattr(o, "tex_id", 0)
        for fi in ids[:400]:
            f = o.faces[fi]
            t = (o.face_tex_ids[fi] if (o.face_tex_ids and fi < len(o.face_tex_ids)
                                        and o.face_tex_ids[fi] is not None)
                 else base)
            two = getattr(o, "face_tex2", None) or ()
            t2 = two[fi] if fi < len(two) else None
            lb.insert("end", "%5d  v %-14s %s%s"
                      % (fi, "%d,%d,%d" % (f[0], f[1], f[2]),
                         self.doc.tex_name(t),
                         ("  +%s" % self.doc.tex_name(t2[0][1])) if t2 else ""))
        if len(ids) > 400:
            lb.insert("end", "   … and %d more" % (len(ids) - 400))
        if len(parts) > 1:
            for k, (e, i) in enumerate([(o, ids)] + [p for p in parts if p[0] is not o]):
                lb.insert(k, "%s: %d of %d" % (e.name, len(i), len(e.faces)))
        self._face_listbox = lb
        vs = set()
        for fi in ids:
            vs.update(o.faces[fi][:3])
        ttk.Label(box, text="%d vertices, %d UV points"
                  % (len(vs), len(set().union(*[
                      set(o.face_uvs[fi]) for fi in ids
                      if o.face_uvs and fi < len(o.face_uvs)]) or set())),
                  font=THEME["font_small"],
                  foreground=THEME["fg_dim"]).grid(row=3, column=0,
                                                   columnspan=4, sticky="w")
        try:
            self.build_face_tools(box, o, 4)
        except Exception:
            self.log("Face tools panel failed:\n%s" % traceback.format_exc())

    def _through_check(self, box):
        if not hasattr(self, "select_through"):
            try:
                self.select_through = bool(self._load_cfg_value("select_through", False))
            except Exception:
                self.select_through = False
        v = tk.BooleanVar(value=self.select_through)

        def flip():
            self.select_through = bool(v.get())
            self.vp.request_redraw()
            try:
                self._save_cfg_value("select_through", self.select_through)
            except Exception:
                pass
            self.log("Box select: %s" % ("through the object - back faces and hidden vertices too"
                                         if self.select_through else "only what faces you"))
        ttk.Checkbutton(self.inspector, text="Select through (box select takes the back side too)",
                        variable=v, command=flip).pack(before=box, anchor="w", padx=2, pady=(2, 0))

    def _domain_kind_pane(self, f, o, r):
        try:
            import wr_domtype as DT
        except Exception:
            return r
        key = DT.kind_of(o.name or "")
        note = DT.note(key)
        role = DT.sub_role(self.doc, o)
        if role and key in (DT.GENERIC, DT.UNCLAIMED):
            key, note = "dom_sub", role + "\n\n" + DT.note("dom_sub")
        elif role:
            note = role + ("\n\n" + note if note else "")
        ttk.Label(f, text=DT.LABELS.get(key, "Sub-area of a domain"), font=THEME["font_small"],
                  foreground=THEME["accent"]).grid(
                      row=r, column=0, columnspan=2, sticky="w"); r += 1
        if note:
            ttk.Label(f, text=note, font=THEME["font_small"],
                      foreground=THEME["fg_dim"], wraplength=250,
                      justify="left").grid(
                          row=r, column=0, columnspan=2, sticky="w",
                          pady=(0, 4)); r += 1
        owner = None
        if o.is_domain and DT.kind_of(o.name or "") not in (DT.GENERIC, DT.UNCLAIMED):
            owner, label = o.name, "Add an area under this domain"
        else:
            for d, _k, how in DT.owners_of(self.doc, o):
                if how == "child":
                    owner, label = d.name, "Add another area under %s" % d.name
                    break
        if owner:
            ttk.Button(f, text=label, command=lambda: self.add_sub_area(owner, o)).grid(
                row=r, column=0, columnspan=2, sticky="we", pady=(0, 4)); r += 1
        return r

    def add_sub_area(self, owner, near):
        lo, hi = near.bbox() if near.verts else ((0, 0, 0), (4, 0, 4))
        cx, cz = (lo[0] + hi[0]) / 2.0, (lo[2] + hi[2]) / 2.0
        hx = max(1.0, (hi[0] - lo[0]) * 0.25)
        hz = max(1.0, (hi[2] - lo[2]) * 0.25)
        self.push_undo("add domain area")
        a = self.doc.add_domain_quad("poly1", cx - hx, cx + hx, cz - hz, cz + hz,
                                     y=lo[1] + 0.05, script="")
        a.parent_name = owner
        self.doc.dirty = True
        try:
            self.vp.invalidate_display_lists()
            self.vp.request_redraw()
        except Exception:
            pass
        self.log("Added '%s' under %s. Move and scale it where it should work; it is saved "
                 "inside %s, so the game uses it as that domain's area." % (a.name, owner, owner))
        self.select_entity(a)

    def _inspect_object(self, o):
        if self.vert_mode:
            self._vertex_panel(o)
        elif self.face_mode and SHOW_FACE_TOOL:
            self._face_panel(o)
        f = ttk.Frame(self.inspector)
        f.pack(fill="both", expand=True)
        f.columnconfigure(1, weight=1)
        r = 0
        name_v = self._row(f, "Name", o.name, r); r += 1
        try:
            import wr_domtype as _DT
            _area = _DT.is_area(self.doc, o)
        except Exception:
            _area = False
        r = self._node_owner_pane(f, o, r)
        if _area:
            r = self._domain_kind_pane(f, o, r)
        if o.is_domain:
            r = self._domain_kind_pane(f, o, r)
        else:
            ttk.Button(f, text="Flags\u2026  (glass, glow, no collision, player wall, moving texture)",
                       command=self.flags_dialog).grid(row=r, column=0, columnspan=2, sticky="we", pady=(2, 4)); r += 1
        r = self.snd_pane(f, o, r)
        c = o.center(); lo, hi = o.bbox()
        cx = self._row(f, "Center X", round(c[0], 3), r); r += 1
        cy = self._row(f, "Center Y", round(c[1], 3), r); r += 1
        cz = self._row(f, "Center Z", round(c[2], 3), r); r += 1
        _own = wr_ownaxes.axes(o) if self.own_axes_on and o.verts else None
        _sz0 = wr_ownaxes.sizes(o.verts, _own) if _own else (hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2])
        sx = self._row(f, "Size X", round(_sz0[0], 3), r); r += 1
        sy = self._row(f, "Size Y", round(_sz0[1], 3), r); r += 1
        sz = self._row(f, "Size Z", round(_sz0[2], 3), r); r += 1

        ttk.Label(f, text="Texture").grid(row=r, column=0, sticky="w")
        tex_v = tk.StringVar(value=self.doc.tex_name(o.tex_id))
        tex_cb = ttk.Combobox(f, textvariable=tex_v, values=self.doc.textures,
                              width=20)
        tex_cb.grid(row=r, column=1, sticky="we"); r += 1
        r = self._single_faces_button(f, o, r)

        ttk.Label(f, text="Extra textures").grid(row=r, column=0, sticky="w")
        extra_v = tk.StringVar(value=", ".join(self.doc.tex_name(t) for t in o.extra_tex_ids))
        extra_e = tk.Entry(f, textvariable=extra_v, bg=THEME["bg_field"],
                           fg=THEME["fg_text"], insertbackground=THEME["fg_text"], width=22)
        extra_e.grid(row=r, column=1, sticky="we"); r += 1
        ttk.Label(f, text="(comma-separated texture names)",
                  font=THEME["font_small"]).grid(row=r, column=0, columnspan=2, sticky="w"); r += 1

        runs = core._face_runs_mtl(o)
        if len(runs) > 1 or any(e for (_b, _n, _t, e) in runs):
            lines = []
            for (b, n, t, e) in runs[:8]:
                s = "  %s  %d face%s" % (self.doc.tex_name(t), n,
                                         "" if n == 1 else "s")
                if e:
                    s += "  + %s  x%g" % (self.doc.tex_name(e[0][1]), e[0][2])
                lines.append(s)
            if len(runs) > 8:
                lines.append("  … and %d more run(s)" % (len(runs) - 8))
            ttk.Label(f, text="Texture runs (%d)" % len(runs),
                      font=THEME["font_small"],
                      foreground=THEME["accent"]).grid(
                row=r, column=0, columnspan=2, sticky="w", pady=(4, 0)); r += 1
            ttk.Label(f, text="\n".join(lines), font=THEME["font_small"],
                      justify="left").grid(row=r, column=0, columnspan=2,
                                           sticky="w"); r += 1
            ttk.Button(f, text="UV editor…", command=self.uv_editor).grid(
                row=r, column=0, columnspan=2, sticky="we", pady=(2, 4)); r += 1

        ttk.Label(f, text="- transform (applied on Apply, then reset) -",
                  font=THEME["font_small"], foreground=THEME["fg_dim"]).grid(
            row=r, column=0, columnspan=2, sticky="w", pady=(8, 1)); r += 1
        rot_x = self._row(f, "Rotate X°", 0.0, r); r += 1
        rot_y = self._row(f, "Rotate Y° (yaw)", 0.0, r); r += 1
        rot_z = self._row(f, "Rotate Z°", 0.0, r); r += 1
        scl_x = self._row(f, "Scale ×X", 1.0, r); r += 1
        scl_y = self._row(f, "Scale ×Y", 1.0, r); r += 1
        scl_z = self._row(f, "Scale ×Z", 1.0, r); r += 1

        piv = o.pivot()
        ttk.Label(f, text="pivot: (%.2f, %.2f, %.2f)%s"
                          % (piv[0], piv[1], piv[2],
                             "" if o.origin is not None else "  [bbox centre]"),
                  font=THEME["font_small"],
                  foreground=THEME["fg_dim"]).grid(row=r, column=0,
                                                   columnspan=2, sticky="w")
        r += 1
        ttk.Button(f, text="Set origin…", command=self.set_origin_dialog).grid(
            row=r, column=0, columnspan=2, sticky="we", pady=(0, 4)); r += 1

        uv_u = self._row(f, "Texture stretch U", 1.0, r); r += 1
        uv_v = self._row(f, "Texture stretch V", 1.0, r); r += 1
        fc_v = self._row(f, "FC flag", o.fc, r); r += 1

        collide_var = tk.BooleanVar(value=o.collide)
        ttk.Checkbutton(f, text="Include in collision", variable=collide_var).grid(
            row=r, column=0, columnspan=2, sticky="w"); r += 1

        kind, n_out, n_in = o.winding()
        if kind == "solid":
            wtxt = "SOLID block - faces point OUT (you cannot walk inside)"
        elif kind == "hollow":
            wtxt = "HOLLOW room - faces point IN (you can walk inside)"
        else:
            wtxt = "flat surface"
        ttk.Label(f, text="Geometry: " + wtxt,
                  font=THEME["font_small"]).grid(row=r, column=0, columnspan=2,
                                                 sticky="w"); r += 1

        def _flip():
            self.push_undo("flip normals")
            o.flip_normals()
            self.doc.dirty = True
            self.vp.invalidate_display_lists()
            self.vp.request_redraw()
            k2, _a, _b = o.winding()
            self.log("Flipped '%s' -> now %s." % (o.name, k2))
            self.build_inspector()

        ttk.Button(f, text="Flip normals (solid \u2194 hollow)",
                   command=_flip).grid(row=r, column=0, columnspan=2,
                                       sticky="we", pady=(0, 4)); r += 1

        def _recalc():
            self.push_undo("recalculate normals")
            n = core.recalc_normals_outward(o)
            o.edited = True
            o.raw_bytes = None
            if n:
                self.doc.mark_geometry_dirty()
            self.doc.dirty = True
            self.vp.invalidate_display_lists()
            self.vp.request_redraw()
            shells = len(core.connected_shells(o))
            self.log("Recalculated '%s': %d face(s) flipped across %d shell(s)."
                     % (o.name, n, shells))
            self.build_inspector()

        ttk.Button(f, text="Recalculate normals (outward, per shell)",
                   command=_recalc).grid(row=r, column=0, columnspan=2,
                                         sticky="we", pady=(0, 4)); r += 1

        _sm = "" if o.smooth_angle is None else ("%g" % o.smooth_angle)
        smooth_v = self._row(f, "Smooth angle (bake)", _sm, r); r += 1
        ttk.Label(f, text="blank = use the bake's angle;  0 = faceted",
                  font=THEME["font_small"],
                  foreground=THEME["fg_dim"]).grid(row=r, column=0,
                                                   columnspan=2, sticky="w")
        r += 1

        ttk.Label(f, text="Script (property sheet)").grid(row=r, column=0, columnspan=2, sticky="w", pady=(6, 0)); r += 1
        tmpl = ttk.Combobox(f, values=_template_choices(), width=28)
        tmpl.grid(row=r, column=0, columnspan=2, sticky="we"); r += 1
        script_txt = tk.Text(f, height=8, bg=THEME["bg_field"], fg=THEME["fg_text"],
                             insertbackground=THEME["fg_text"], font=THEME["font_small"],
                             wrap="none")
        script_txt.grid(row=r, column=0, columnspan=2, sticky="we"); r += 1
        script_txt.insert("1.0", o.script)
        self.register_script_widget(script_txt, o, lambda: o.script)
        _dirty_lbl = ttk.Label(f, text="", foreground=THEME["warn"],
                               font=THEME["font_small"])
        _dirty_lbl.grid(row=r, column=0, columnspan=2, sticky="w"); r += 1

        def _mark_dirty(_e=None):
            if script_txt.get("1.0", "end").strip() != (o.script or "").strip():
                _dirty_lbl.config(text="\u25cf UNAPPLIED script changes - press Apply (or Enter)")
            else:
                _dirty_lbl.config(text="")
        script_txt.bind("<KeyRelease>", _mark_dirty)

        def insert_tmpl(_e=None):
            key = tmpl.get()
            if key not in SCRIPT_TEMPLATES:
                return
            existing = script_txt.get("1.0", "end").strip()
            if existing and not messagebox.askyesno(
                    "Replace script?",
                    "Replace the current script with the '%s' template?" % key):
                return
            script_txt.delete("1.0", "end")
            script_txt.insert("1.0", SCRIPT_TEMPLATES[key])
            note = SCRIPT_TEMPLATE_HELP.get(key)
            if note:
                self.log("Template '%s':" % key)
                for _ln in note.split(". "):
                    if _ln.strip():
                        self.log("    " + _ln.strip().rstrip(".") + ".")
        _tb = ttk.Frame(f)
        _tb.grid(row=r, column=0, columnspan=2, sticky="we"); r += 1
        ttk.Button(_tb, text="Insert template", command=insert_tmpl).pack(
            side="left", expand=True, fill="x")
        ttk.Button(_tb, text="+ AI encounter",
                   command=self.insert_enemy_dialog).pack(side="left")
        ttk.Button(_tb, text="Reference",
                   command=lambda: self.scripting_reference()).pack(side="left")
        ttk.Button(_tb, text="Copy +1",
                   command=lambda: (self._script_copy_next or (lambda: None))()).pack(side="left")

        _c0 = o.center()
        _txt0 = {id(w): str(w.get()).strip() for w in (cx, cy, cz, sx, sy, sz)}

        def _edited(w):
            return str(w.get()).strip() != _txt0[id(w)]

        def apply():
            try:
                self.push_undo("edit object")
                o.name = name_v.get().strip() or o.name
                ncx, ncy, ncz = (float(w.get()) if _edited(w) else v0
                                 for w, v0 in ((cx, _c0[0]), (cy, _c0[1]), (cz, _c0[2])))
                nsx, nsy, nsz = (max(0.01, float(w.get())) if _edited(w) else v0
                                 for w, v0 in ((sx, _sz0[0]), (sy, _sz0[1]), (sz, _sz0[2])))
                moved = any(_edited(w) for w in (cx, cy, cz))
                resized = any(_edited(w) for w in (sx, sy, sz))
                if o.is_domain and len(o.verts) == 4 and not _own and (moved or resized):
                    y = o.verts[0][1]
                    o.verts = [
                        (ncx - nsx / 2, y, ncz - nsz / 2),
                        (ncx + nsx / 2, y, ncz - nsz / 2),
                        (ncx + nsx / 2, y, ncz + nsz / 2),
                        (ncx - nsx / 2, y, ncz + nsz / 2)]
                elif resized:
                    fx = nsx / max(1e-6, _sz0[0])
                    fy = nsy / max(1e-6, _sz0[1])
                    fz = nsz / max(1e-6, _sz0[2])
                    if _own:
                        fx, fy, fz = (1.0 if s < 1e-4 else k for s, k in zip(_sz0, (fx, fy, fz)))
                    o.verts = [wr_ownaxes.point(v, _c0, (fx, fy, fz), _own) for v in o.verts]
                    o.translate(ncx - _c0[0], ncy - _c0[1], ncz - _c0[2])
                    o.edited = True
                    self.doc.mark_geometry_dirty()
                elif moved:
                    o.translate(ncx - _c0[0], ncy - _c0[1], ncz - _c0[2])
                    o.edited = True
                    self.doc.mark_geometry_dirty()
                _su = float(uv_u.get() or 1.0)
                _sv = float(uv_v.get() or 1.0)
                if (_su, _sv) != (1.0, 1.0) and o.uv_points:
                    if _su <= 0 or _sv <= 0:
                        raise ValueError("Texture stretch must be above zero.")
                    self._apply_uv(o, o.uv_points, 1.0 / _su, 1.0 / _sv)
                    o.edited = True
                    o.raw_bytes = None
                    self.doc.mark_geometry_dirty()
                    self.log("  texture stretched x%g sideways, x%g up" % (_su, _sv))

                rx = float(rot_x.get() or 0.0)
                ry = float(rot_y.get() or 0.0)
                rz = float(rot_z.get() or 0.0)
                kx = float(scl_x.get() or 1.0)
                ky = float(scl_y.get() or 1.0)
                kz = float(scl_z.get() or 1.0)
                if abs(kx) < 1e-9 or abs(ky) < 1e-9 or abs(kz) < 1e-9:
                    raise ValueError("Scale factors cannot be zero "
                                     "(that collapses the mesh to a plane).")
                if rx or ry or rz or (kx, ky, kz) != (1.0, 1.0, 1.0):
                    pv = o.pivot()
                    if (kx, ky, kz) != (1.0, 1.0, 1.0):
                        o.verts = [wr_ownaxes.point(v, pv, (kx, ky, kz), _own) for v in o.verts]
                        if (kx * ky * kz) < 0:
                            o.flip_normals()
                    for ax, ang in (("x", rx), ("y", ry), ("z", rz)):
                        if ang:
                            o.rotate(ax, ang, pivot=pv)
                    o.edited = True
                    o.raw_bytes = None
                    self.doc.mark_geometry_dirty()
                    self.log("  transform: rot(%g, %g, %g)  scale(%g, %g, %g)"
                             % (rx, ry, rz, kx, ky, kz))
                _old_t = o.tex_id
                _name = tex_v.get().strip()
                if _name.lower() != (self.doc.tex_name(_old_t) or "").lower():
                    _name = self.nt_repeat(_name, [(o, range(len(o.faces)))])
                o.tex_id = self.doc.tex_id(_name)
                if o.tex_id != _old_t and o.face_tex_ids:
                    o.face_tex_ids = [o.tex_id if (t == _old_t or t is None
                                                   or t < 0) else t
                                      for t in o.face_tex_ids]
                extras = [self.doc.tex_id(nm.strip()) for nm in extra_v.get().split(",")
                          if nm.strip()]
                o.extra_tex_ids = extras
                _sa = smooth_v.get().strip()
                if not _sa:
                    o.smooth_angle = None
                else:
                    o.smooth_angle = max(0.0, min(180.0, float(_sa)))
                o.fc = int(float(fc_v.get()))
                o.collide = collide_var.get()
                o.script = script_txt.get("1.0", "end").strip()
                for _w in core.validate_script(o.script):
                    self.log("  script: " + _w)
                self.doc.dirty = True
                self.refresh_tree()
                self.vp.invalidate_display_lists()
                self.vp.request_redraw()
                self.log("Updated object '%s'." % o.name)
                self.build_inspector()
            except Exception as e:
                messagebox.showerror("Apply failed", str(e))

        self._register_apply(apply)
        ttk.Button(f, text="Apply changes", command=lambda: self._current_apply()).grid(
            row=r, column=0, columnspan=2, sticky="we", pady=4); r += 1
        ttk.Button(f, text="Delete object", command=self.delete_selected).grid(
            row=r, column=0, columnspan=2, sticky="we"); r += 1
        r = self._unclaimed_pane(f, o, r)
        r = self._collision_tag_pane(f, o.name, r)

    def _collision_tag_pane(self, f, name, r):
        try:
            import wr_trigger as TG
        except Exception:
            return r
        tags = TG.collision_tags(name)
        if not tags:
            return r
        who = TG.collision_audience(name)
        ttk.Separator(f, orient="horizontal").grid(
            row=r, column=0, columnspan=2, sticky="we", pady=(8, 4)); r += 1
        ttk.Label(f, text="Invisible in game - stops %s" % who,
                  font=THEME["font_head"]).grid(
                      row=r, column=0, columnspan=2, sticky="w"); r += 1
        for tag, short, detail in tags:
            ttk.Label(f, text="%s  %s" % (tag, short),
                      font=THEME["font_small"]).grid(
                          row=r, column=0, columnspan=2, sticky="w"); r += 1
            ttk.Label(f, text=detail, font=THEME["font_small"],
                      foreground=THEME["fg_dim"], wraplength=250,
                      justify="left").grid(row=r, column=0, columnspan=2,
                                           sticky="w"); r += 1
        return r

    def _unclaimed_pane(self, f, o, r):
        try:
            import wr_trigger as TG
        except Exception:
            return r
        if TG.claimed_by(o.name) or int(o.fc) not in TG.HELPER_FC:
            return r
        if TG._has_texture(o):
            return r
        try:
            import wr_domtype as DT
            if DT.owners_of(self.doc, o):
                return r
        except Exception:
            pass

        ttk.Separator(f, orient="horizontal").grid(
            row=r, column=0, columnspan=2, sticky="we", pady=(10, 4)); r += 1
        ttk.Label(f, text="No engine system claims this volume",
                  font=THEME["font_head"],
                  foreground=THEME["warn"]).grid(
                      row=r, column=0, columnspan=2, sticky="w"); r += 1
        ttk.Label(f, text="Invisible and non-colliding, but no system "
                          "claims it: every one matches on the NAME, and all "
                          "eleven start with &dom_ .",
                  font=THEME["font_small"], wraplength=250,
                  justify="left").grid(row=r, column=0, columnspan=2,
                                       sticky="w"); r += 1

        pick = ttk.Combobox(f, state="readonly", width=22,
                            values=[p for p, _s, _w in TG.DOMAIN_CLAIMS])
        pick.set("&dom_ai")
        pick.grid(row=r, column=0, sticky="w")

        def make_claimable():
            pfx = pick.get()
            if not pfx:
                return
            new = self.doc.unique_object_name(TG.suggest_name(o.name, pfx))
            self.push_undo("rename to a claimed volume")
            old_name = o.name
            o.name = new
            self.doc.dirty = True
            self.log("Renamed %s to %s - %s will claim it now."
                     % (old_name, new,
                        (TG.claimed_by(new) or ("", "?", ""))[1]))
            self.refresh_tree()
            self.vp.request_redraw()
            self.build_inspector()

        ttk.Button(f, text="Rename so it is claimed",
                   command=make_claimable).grid(row=r, column=1, sticky="we")
        r += 1
        return r

    def _apply_uv(self, o, base_uv, su, sv):
        pts = list(base_uv)
        if not pts:
            return
        cu = (min(p[0] for p in pts) + max(p[0] for p in pts)) * 0.5
        cv = (min(p[1] for p in pts) + max(p[1] for p in pts)) * 0.5
        o.uv_points = [(cu + (u - cu) * su, cv + (v - cv) * sv) for (u, v) in pts]

    def _inspect_snia(self, s):
        f = ttk.Frame(self.inspector)
        f.pack(fill="both", expand=True)
        f.columnconfigure(1, weight=1)
        r = 0
        nm = self._row(f, "Name", s.name, r); r += 1
        self._ac_hint = ttk.Label(f, text="", foreground=THEME["fg_dim"],
                                  font=THEME["font_small"], wraplength=250,
                                  justify="left")
        _tv, _td = _snia_tpl_vocab(self.doc)
        _cv, _cd = _snia_cls_vocab()
        tpl = self._row(f, "TPL", self.doc.tpl_shown(s.tpl), r, choices=_tv, describe=_td); r += 1
        cls = self._row(f, "Class", s.cls, r, choices=_cv, describe=_cd); r += 1
        self._ac_hint.grid(row=r, column=0, columnspan=2, sticky="w"); r += 1
        try:
            _tp = core.tpl_field_problem(s)
        except Exception:
            _tp = None
        if _tp:
            ttk.Label(f, text=_tp, foreground=THEME["warn"],
                      font=THEME["font_small"], wraplength=250,
                      justify="left").grid(row=r, column=0, columnspan=2,
                                           sticky="w"); r += 1

            def _move_to_class():
                self.push_undo("move class out of TPL")
                if not (s.cls or "").strip():
                    s.cls = s.tpl
                s.tpl = ""
                self.doc.dirty = True
                self.log("SNIA '%s': class %r, TPL left empty so the engine "
                         "asks the class for its template."
                         % (s.name, s.cls))
                self.refresh_tree()
                self.vp.request_redraw()
                self.build_inspector()
            ttk.Button(f, text="Move it to Class", command=_move_to_class).grid(
                row=r, column=0, columnspan=2, sticky="we"); r += 1
        r = self.snd_pane(f, s, r)
        px = self._row(f, "Pos X", round(s.pos[0], 3), r); r += 1
        py = self._row(f, "Pos Y", round(s.pos[1], 3), r); r += 1
        pz = self._row(f, "Pos Z", round(s.pos[2], 3), r); r += 1
        sc = self._row(f, "Scale", s.scale, r); r += 1
        _pos0 = tuple(s.pos)
        _pos_txt0 = tuple(str(w.get()).strip() for w in (px, py, pz))
        _sc_txt0 = str(sc.get()).strip()
        yaw = self._row(f, "Facing (\u00b0 about Y, 0 = +Z)", round(s.yaw, 1), r); r += 1
        _fx, _fy, _fz = core.snia_forward(s)
        _fwd_lbl = ttk.Label(f, text="faces %+.2f %+.2f %+.2f%s"
                             % (_fx, _fy, _fz,
                                "   \u2190 player spawn direction"
                                if (s.name or "").lower().startswith("start_pos")
                                else ""),
                             foreground=THEME["fg_dim"], font=THEME["font_small"])
        _fwd_lbl.grid(row=r, column=0, columnspan=2, sticky="w"); r += 1

        def _refresh_fwd():
            fx, fy, fz = core.snia_forward(s)
            _fwd_lbl.config(text="faces %+.2f %+.2f %+.2f%s"
                            % (fx, fy, fz,
                               "   \u2190 player spawn direction"
                               if (s.name or "").lower().startswith("start_pos")
                               else ""))

        _last = [None, 0.0]

        def _step(kind, slide):
            now = time.time()
            if not slide or _last[0] != kind or now - _last[1] > 1.0:
                self.push_undo(kind)
            _last[:] = [kind if slide else None, now]

        def _set_scale(v, slide=False):
            _step("scale actor", slide)
            s.scale = max(0.01, round(float(v), 4))
            sc.set(round(s.scale, 4))
            self.doc.dirty = True
            self.vp.request_redraw()

        def _set_head(deg, slide=False):
            _step("turn actor", slide)
            core.set_snia_heading(s, float(deg) % 360.0)
            yaw.set(round(s.yaw, 1))
            _refresh_fwd()
            self.doc.dirty = True
            self.vp.request_redraw()

        sbar = ttk.Frame(f)
        sbar.grid(row=r, column=0, columnspan=2, sticky="we", pady=(4, 0)); r += 1
        ttk.Label(sbar, text="Scale", width=7).pack(side="left")
        for lbl, fac in (("\u00f72", 0.5), ("\u00f71.1", 1 / 1.1),
                         ("1", None), ("\u00d71.1", 1.1), ("\u00d72", 2.0)):
            ttk.Button(sbar, text=lbl, width=5,
                       command=(lambda fc=fac:
                                _set_scale(1.0 if fc is None
                                           else s.scale * fc))).pack(side="left")
        sld = ttk.Scale(f, from_=0.05, to=6.0, orient="horizontal")
        sld.set(float(s.scale or 1.0))
        sld.grid(row=r, column=0, columnspan=2, sticky="we"); r += 1
        sld.configure(command=lambda v: _set_scale(v, True))
        ttk.Label(f, text="uniform only \u2014 a SNIA matrix has one scale, so "
                          "there is nothing to stretch",
                  font=THEME["font_small"], foreground=THEME["fg_dim"],
                  wraplength=250, justify="left").grid(
            row=r, column=0, columnspan=2, sticky="w"); r += 1

        hbar = ttk.Frame(f)
        hbar.grid(row=r, column=0, columnspan=2, sticky="we", pady=(4, 0)); r += 1
        ttk.Label(hbar, text="Face", width=7).pack(side="left")
        for lbl, d in (("+Z", 0), ("+X", 90), ("-Z", 180), ("-X", 270)):
            ttk.Button(hbar, text=lbl, width=4,
                       command=lambda dd=d: _set_head(dd)).pack(side="left")
        ttk.Button(hbar, text="\u21ba15", width=5,
                   command=lambda: _set_head(s.yaw - 15)).pack(side="left")
        ttk.Button(hbar, text="15\u21bb", width=5,
                   command=lambda: _set_head(s.yaw + 15)).pack(side="left")
        hsld = ttk.Scale(f, from_=0.0, to=359.0, orient="horizontal")
        hsld.set(float(s.yaw))
        hsld.grid(row=r, column=0, columnspan=2, sticky="we"); r += 1
        hsld.configure(command=lambda v: _set_head(v, True))
        ttk.Label(f, text="or pick the Rotate tool (3) and drag it in the "
                          "viewport \u2014 the arrow follows",
                  font=THEME["font_small"], foreground=THEME["fg_dim"],
                  wraplength=250, justify="left").grid(
            row=r, column=0, columnspan=2, sticky="w"); r += 1

        ttk.Label(f, text="Script").grid(row=r, column=0, columnspan=2, sticky="w", pady=(6, 0)); r += 1
        tmpl = ttk.Combobox(f, values=_template_choices(), width=28)
        tmpl.grid(row=r, column=0, columnspan=2, sticky="we"); r += 1
        script_txt = tk.Text(f, height=7, bg=THEME["bg_field"], fg=THEME["fg_text"],
                             insertbackground=THEME["fg_text"], font=THEME["font_small"])
        script_txt.grid(row=r, column=0, columnspan=2, sticky="we"); r += 1
        script_txt.insert("1.0", s.script)
        self.register_script_widget(script_txt, s, lambda: s.script)
        _dirty_lbl = ttk.Label(f, text="", foreground=THEME["warn"],
                               font=THEME["font_small"])
        _dirty_lbl.grid(row=r, column=0, columnspan=2, sticky="w"); r += 1

        def _mark_dirty(_e=None):
            if script_txt.get("1.0", "end").strip() != (s.script or "").strip():
                _dirty_lbl.config(text="\u25cf UNAPPLIED script changes - press Apply (or Enter)")
            else:
                _dirty_lbl.config(text="")
        script_txt.bind("<KeyRelease>", _mark_dirty)

        def insert_tmpl(_e=None):
            key = tmpl.get()
            if key not in SCRIPT_TEMPLATES:
                return
            existing = script_txt.get("1.0", "end").strip()
            if existing and not messagebox.askyesno(
                    "Replace script?",
                    "Replace the current script with the '%s' template?" % key):
                return
            script_txt.delete("1.0", "end")
            script_txt.insert("1.0", SCRIPT_TEMPLATES[key])
            note = SCRIPT_TEMPLATE_HELP.get(key)
            if note:
                self.log("Template '%s':" % key)
                for _ln in note.split(". "):
                    if _ln.strip():
                        self.log("    " + _ln.strip().rstrip(".") + ".")
        _tb2 = ttk.Frame(f)
        _tb2.grid(row=r, column=0, columnspan=2, sticky="we"); r += 1
        ttk.Button(_tb2, text="Insert template", command=insert_tmpl).pack(
            side="left", expand=True, fill="x")
        ttk.Button(_tb2, text="Reference",
                   command=lambda: self.scripting_reference()).pack(side="left")
        ttk.Button(_tb2, text="Copy +1",
                   command=lambda: (self._script_copy_next or (lambda: None))()).pack(side="left")

        def apply():
            try:
                self.push_undo("edit SNIA")
                _refs = self.actor_rename(s, nm.get().strip() or s.name)
                if _refs:
                    self.log("  %d script line(s) that named it follow" % _refs)
                s.tpl = self.doc.tpl_source(tpl.get().strip())
                s.cls = cls.get().strip()
                s.pos = tuple(float(w.get()) if str(w.get()).strip() != t0 else v0
                              for w, t0, v0 in zip((px, py, pz), _pos_txt0, _pos0))
                if str(sc.get()).strip() != _sc_txt0:
                    s.scale = float(sc.get())
                try:
                    _y = float(yaw.get())
                    if abs(_y - s.yaw) > 1e-3:
                        s.set_yaw(_y)
                except ValueError:
                    pass
                s.script = script_txt.get("1.0", "end").strip()
                for _w in core.validate_script(s.script):
                    self.log("  script: " + _w)
                self.doc.dirty = True
                self.refresh_tree(); self.vp.request_redraw()
                self.log("Updated SNIA '%s'." % s.name)
            except Exception as e:
                messagebox.showerror("Apply failed", str(e))

        self._register_apply(apply)
        ttk.Button(f, text="Apply changes", command=lambda: self._current_apply()).grid(
            row=r, column=0, columnspan=2, sticky="we", pady=4); r += 1
        ttk.Button(f, text="Delete SNIA", command=self.delete_selected).grid(
            row=r, column=0, columnspan=2, sticky="we"); r += 1

        r = self._tpl_anim_pane(f, s, r)
        r = self._floor_light_pane(f, s, r)
        r = self._trampoline_pane(f, s, r)
        r = self._tpl_script_pane(f, (s.tpl or "").strip(), r)

    def _trampoline_pane(self, f, s, r):
        try:
            import wr_runtime as RT
        except Exception:
            return r
        params = RT.throw_params(self.doc, s)
        if params is None:
            return r
        kata = params["kind"] == "katapult"
        tgt = None
        if params["target"]:
            tgt = next((o for o in (self.doc.snias or [])
                        if o.name == params["target"]), None)
        apex = params["height"]
        if tgt is not None and not params["height_explicit"]:
            apex = RT.derived_height(math.hypot(tgt.pos[0] - s.pos[0],
                                                tgt.pos[2] - s.pos[2]))
        try:
            sol = RT.launch_solution(
                RT.throw_start(self.doc, s), apex, target_pos=(tgt.pos if tgt is not None else None),
                speedxz=params["speedxz"], facing=RT.pad_facing(s))
        except Exception:
            sol = None
        ttk.Separator(f, orient="horizontal").grid(
            row=r, column=0, columnspan=2, sticky="we", pady=(8, 4)); r += 1
        ttk.Label(f, text="Catapult" if kata else "Trampoline", font=THEME["font_head"]).grid(
            row=r, column=0, columnspan=2, sticky="w"); r += 1
        if not kata and not RT.is_trampoline(s):
            ttk.Label(f, text="This sheet is dead. The launch comes from the "
                              "trampoline CLASS, and this SNIA is tpl %r / "
                              "class %r - neither says trampoline, so nothing "
                              "ever reads the numbers below and no arc is "
                              "drawn for it."
                              % ((getattr(s, "tpl", "") or ""),
                                 (getattr(s, "cls", "") or "")),
                      font=THEME["font_small"], foreground=THEME["warn"],
                      wraplength=250, justify="left").grid(
                          row=r, column=0, columnspan=2, sticky="w"); r += 1
        if params["target"] and tgt is None and not kata:
            ttk.Label(f, text="target = %s - no SNIA of that name, so the pad "
                              "falls back to a straight-up bounce."
                              % params["target"],
                      font=THEME["font_small"], foreground=THEME["warn"],
                      wraplength=250, justify="left").grid(
                          row=r, column=0, columnspan=2, sticky="w"); r += 1
        for line in RT.describe_trampoline(params, apex, tgt, sol):
            warn = line.startswith("BUT ")
            ttk.Label(f, text=line, font=THEME["font_small"],
                      foreground=(THEME["warn"] if warn else THEME["fg_dim"]),
                      wraplength=250, justify="left").grid(
                          row=r, column=0, columnspan=2, sticky="w"); r += 1
        return r

    def _inspect_actor(self, am):
        if self.vert_mode:
            self._vertex_panel(am)
        elif self.face_mode and SHOW_FACE_TOOL and not am.external:
            self._face_panel(am)
        f = ttk.Frame(self.inspector)
        f.pack(fill="both", expand=True)
        f.columnconfigure(1, weight=1)
        r = 0
        r = self.actor_pane(f, am, r)

        ids = list(am.face_tex_ids or [])
        cur_id = ids[0] if ids else (am.global_tex_id or 0)
        cur_tex = self.doc.textures[cur_id] if 0 <= cur_id < len(self.doc.textures) else ""
        ttk.Label(f, text="Texture").grid(row=r, column=0, sticky="w")
        tv = tk.StringVar(value=cur_tex)
        tcb = ttk.Combobox(f, textvariable=tv, values=list(self.doc.textures))
        tcb.grid(row=r, column=1, sticky="we"); r += 1
        if len(set(ids)) > 1:
            ttk.Label(f, text="(this mesh uses %d textures; setting one replaces all)" % len(set(ids)),
                      font=THEME["font_small"]).grid(row=r, column=0, columnspan=2, sticky="w"); r += 1

        def apply_tex(_e=None):
            name = str(tv.get()).strip()
            if not name:
                return
            self.push_undo("actor texture")
            tid = self.doc.tex_id(name)
            am.face_tex_ids = [tid] * max(1, len(am.faces or ids or [0]))
            am.global_tex_id = tid
            am.edited = True
            self.doc.mark_geometry_dirty()
            self.doc.dirty = True
            try:
                self.vp.drop_object_lists([am])
            except Exception:
                try:
                    self.vp.invalidate_display_lists()
                except Exception:
                    pass
            self.vp.request_redraw()
            self.log("Actor mesh '%s' texture set to %s (saved into its template)." % (am.name, name))

        tcb.bind("<<ComboboxSelected>>", apply_tex)
        tcb.bind("<Return>", apply_tex)
        ttk.Button(f, text="Apply texture to the whole part", command=apply_tex).grid(
            row=r, column=0, columnspan=2, sticky="we", pady=(2, 0)); r += 1
        r = self._single_faces_button(f, am, r)

        r = self._floor_light_pane(f, next(iter(self.actor_snias(am)), None), r)
        r = self._anim_preview_pane(f, am.actor, r)
        r = self._tpl_script_pane(f, am.actor, r)
        r = self._node_script_pane(f, am, r)

    def _actor_class_for(self, actor_name):
        for s in (self.doc.snias or []):
            if (s.tpl or "") == actor_name and s.cls:
                return s.cls
        return actor_name or ""

    def _anim_preview_pane(self, f, actor_name, r):
        try:
            import wr_animpreview as AP
            rows = {nm: (n, seqs) for nm, n, seqs in AP.animated_actors(self.doc)}
        except Exception:
            return r
        got = rows.get(actor_name)
        if not got:
            return r
        n, seqs = got
        ttk.Separator(f, orient="horizontal").grid(
            row=r, column=0, columnspan=2, sticky="we", pady=(8, 4)); r += 1
        ttk.Label(f, text="Animation: %d frames%s"
                  % (n, ("  (%s)" % ", ".join(seqs)) if seqs else ""),
                  font=THEME["font_small"]).grid(
                      row=r, column=0, columnspan=2, sticky="w"); r += 1
        try:
            import wr_animpreview as _AP
            _sf = _AP.ANIM_START_FRAME_DEBUG
        except Exception:
            _sf = None
        if _sf:
            ttk.Label(f, text="posed at frame %g (Tools \u25b8 animation "
                              "start frame)" % _sf,
                      font=THEME["font_small"],
                      foreground=THEME["fg_dim"]).grid(
                          row=r, column=0, columnspan=2, sticky="w"); r += 1
        try:
            import wr_runtime as _RT
            _cls = self._actor_class_for(actor_name)
            _kind = _RT.anim_interrupt(_cls, seqs)
            _note = _RT.INTERRUPT_NOTE.get(_kind)
        except Exception:
            _note = None
        if _note:
            ttk.Label(f, text=_note, font=THEME["font_small"],
                      foreground=THEME["fg_dim"], wraplength=250,
                      justify="left").grid(
                          row=r, column=0, columnspan=2, sticky="w"); r += 1
        bar = ttk.Frame(f)
        bar.grid(row=r, column=0, columnspan=2, sticky="we", pady=2); r += 1
        ttk.Button(bar, text="▶ Play",
                   command=lambda a=actor_name: self.preview_actor(a)).pack(
                       side="left")
        ttk.Button(bar, text="■ Stop", command=self.stop_preview).pack(
            side="left", padx=4)
        ttk.Button(bar, text="Controls…",
                   command=self.animation_dialog).pack(side="left")
        return r

    def _tpl_script_pane(self, f, tpl_name, r):
        doc = self.doc
        scripts = tpl_sheets(doc)
        if tpl_name not in scripts:
            return r
        cls = ""
        for s in (doc.snias or []):
            if (s.tpl or "") == tpl_name:
                cls = s.cls or ""
                break
        if not cls:
            try:
                import wr_keyframe as _KF
                src = getattr(doc, "_source_bytes", None) or b""
                for _n, _c, _s, _e in _KF.template_blocks(src):
                    if _n == tpl_name:
                        cls = _c
                        break
            except Exception:
                pass

        cur = getattr(doc, "tpl_script_edits", {}).get(
            tpl_name, scripts.get(tpl_name, ""))

        ttk.Separator(f, orient="horizontal").grid(
            row=r, column=0, columnspan=2, sticky="we", pady=(10, 4)); r += 1
        ttk.Label(f, text="Template script  (%s)" % (cls or "no class"),
                  font=THEME["font_head"]).grid(
            row=r, column=0, columnspan=2, sticky="w"); r += 1
        ttk.Label(f, text="The actor's behaviour, shared by every instance of\n"
                          "'%s'. Editing it changes them all." % tpl_name,
                  font=THEME["font_small"], foreground=THEME["fg_dim"],
                  justify="left").grid(row=r, column=0, columnspan=2,
                                       sticky="w"); r += 1

        txt = tk.Text(f, height=14, bg=THEME["bg_field"], fg=THEME["fg_text"],
                      insertbackground=THEME["fg_text"],
                      font=THEME["font_small"], wrap="none")
        txt.grid(row=r, column=0, columnspan=2, sticky="we"); r += 1
        txt.insert("1.0", cur)

        dirty = ttk.Label(f, text="", foreground=THEME["warn"],
                          font=THEME["font_small"])
        dirty.grid(row=r, column=0, columnspan=2, sticky="w"); r += 1

        def _mark(_e=None):
            cur = tpl_sheets(doc).get(tpl_name, "")
            dirty.config(text="● UNAPPLIED template-script changes - "
                              "press Apply script"
                         if txt.get("1.0", "end").strip() != (cur or "").strip()
                         else "")
        txt.bind("<KeyRelease>", _mark)

        try:
            import wr_authoring as _A
            secs = _A.tpl_sections_for(cls)
            tmpls = sorted(_A.TPL_SCRIPT_TEMPLATES)
        except Exception:
            _A, secs, tmpls = None, [], []

        bar = ttk.Frame(f)
        bar.grid(row=r, column=0, columnspan=2, sticky="we"); r += 1
        sec = ttk.Combobox(bar, values=secs, width=18, state="readonly")
        sec.pack(side="left")

        def add_section():
            name = sec.get()
            if not name or _A is None:
                return
            block = _A.tpl_section_block(name)
            body = txt.get("1.0", "end").rstrip()
            txt.delete("1.0", "end")
            txt.insert("1.0", (body + "\n\n" if body else "") + block)
            _mark()
        ttk.Button(bar, text="Add section", command=add_section).pack(
            side="left", padx=(4, 0))

        bar2 = ttk.Frame(f)
        bar2.grid(row=r, column=0, columnspan=2, sticky="we", pady=(2, 0)); r += 1
        tsel = ttk.Combobox(bar2, values=tmpls, width=30, state="readonly")
        tsel.pack(side="left", fill="x", expand=True)

        def use_template():
            key = tsel.get()
            if not key or _A is None:
                return
            if txt.get("1.0", "end").strip() and not messagebox.askyesno(
                    "Replace the script?",
                    "Replace this template's whole script with '%s'?" % key):
                return
            txt.delete("1.0", "end")
            txt.insert("1.0", _A.TPL_SCRIPT_TEMPLATES[key])
            _mark()
        ttk.Button(bar2, text="Use", command=use_template).pack(
            side="left", padx=(4, 0))

        import wr_classguide as _CG
        import wr_classrules as _CR
        bar3 = ttk.Frame(f)
        bar3.grid(row=r, column=0, columnspan=2, sticky="we", pady=(2, 0)); r += 1
        ttk.Button(bar3, text="What does '%s' need?" % (cls or "static"),
                   command=lambda c=cls: _CG.show_guide(self, c)).pack(side="left")

        def use_starter(c=cls):
            s = _CR.starter(c)
            if not s:
                self.log("Class '%s' needs no sheet." % (c or "static"))
                return
            if txt.get("1.0", "end").strip() and not messagebox.askyesno(
                    "Replace the script?",
                    "Replace this template's script with the working '%s' sheet "
                    "from the shipped levels?" % c):
                return
            txt.delete("1.0", "end")
            txt.insert("1.0", s)
            _mark()
        ttk.Button(bar3, text="Working sheet", command=use_starter).pack(
            side="left", padx=(4, 0))
        ttk.Button(bar3, text="Match to sound\u2026", command=lambda: self.sound_sync_dialog(tpl_name)).pack(
            side="left", padx=(4, 0))

        def apply_script():
            new = txt.get("1.0", "end").strip()
            warns = core.validate_script(new)
            for w in warns:
                self.log("  template script: " + w)
            self.push_undo("edit template script")
            doc.tpl_script_edits[tpl_name] = new
            doc.dirty = True
            dirty.config(text="")
            self.vp.request_redraw()
            self.log("Template '%s' script updated (%d chars)%s."
                     % (tpl_name, len(new),
                        ", %d warning(s)" % len(warns) if warns else ""))
            shadow = [i for i, t in core.instances_shadowing_template(doc)
                      if t == tpl_name]
            if shadow:
                self.log("  !! %d instance(s) have their own script,\n"
                         "     which replaces this one whole: %s"
                         % (len(shadow), ", ".join(shadow[:6])))
        ttk.Button(f, text="Apply script", command=apply_script).grid(
            row=r, column=0, columnspan=2, sticky="we", pady=(4, 0)); r += 1
        return r

    def _colour_picker(self, parent, rgb, r, on_change=None):
        SQ, HUE_W, H = 132, 16, 132
        box = ttk.Frame(parent)
        box.grid(row=r, column=0, columnspan=2, sticky="w", pady=(4, 2))
        sq = tk.Canvas(box, width=SQ, height=H, highlightthickness=1,
                       highlightbackground=THEME["fg_dim"], bd=0,
                       cursor="crosshair")
        sq.grid(row=0, column=0, rowspan=3)
        strip = tk.Canvas(box, width=HUE_W, height=H, highlightthickness=1,
                          highlightbackground=THEME["fg_dim"], bd=0,
                          cursor="sb_v_double_arrow")
        strip.grid(row=0, column=1, rowspan=3, padx=(6, 8))
        swatch = tk.Canvas(box, width=44, height=44, highlightthickness=1,
                           highlightbackground=THEME["fg_dim"], bd=0)
        swatch.grid(row=0, column=2, sticky="nw")
        hexlbl = ttk.Label(box, text="", font=THEME["font_small"],
                           foreground=THEME["fg_dim"])
        hexlbl.grid(row=1, column=2, sticky="nw")

        fields = ttk.Frame(box)
        fields.grid(row=3, column=0, columnspan=3, sticky="w", pady=(5, 0))
        vars_ = []
        for i, lbl in enumerate(("R", "G", "B")):
            ttk.Label(fields, text=lbl, font=THEME["font_small"]).grid(
                row=0, column=i * 2, sticky="w", padx=(0, 3))
            v = tk.StringVar(value=str(int(rgb[i]) if i < len(rgb) else 0))
            e = tk.Entry(fields, textvariable=v, width=5,
                         bg=THEME["bg_field"], fg=THEME["fg_text"],
                         insertbackground=THEME["fg_text"])
            e.grid(row=0, column=i * 2 + 1, sticky="w", padx=(0, 12))
            vars_.append(v)

        state = {"h": 0.0, "s": 0.0, "v": 1.0, "busy": False}

        def _clamp255(x):
            return 0 if x < 0 else (255 if x > 255 else int(x))

        def read_rgb():
            out = []
            for v in vars_:
                try:
                    out.append(_clamp255(float(v.get())))
                except (TypeError, ValueError):
                    out.append(0)
            return tuple(out)

        def typed_rgb():
            out = []
            for v in vars_:
                try:
                    out.append(int(max(-4080.0, min(4080.0, float(v.get())))))
                except (TypeError, ValueError):
                    out.append(0)
            return tuple(out)

        def paint_square():
            n = 33
            step = SQ // n
            rows = []
            for j in range(n):
                val = 1.0 - (j + 0.5) / n
                cells = []
                for i in range(n):
                    sat = (i + 0.5) / n
                    rr, gg, bb = colorsys.hsv_to_rgb(state["h"], sat, val)
                    cells.append("#%02x%02x%02x" % (int(rr * 255),
                                                    int(gg * 255),
                                                    int(bb * 255)))
                rows.append("{" + " ".join(cells) + "}")
            img = state.get("img")
            if img is None:
                img = state["img"] = tk.PhotoImage(width=n, height=n)
                sq.create_image(0, 0, image=img, anchor="nw", tags="sq")
                sq.scale("sq", 0, 0, 1, 1)
            img.put(" ".join(rows))
            sq.delete("sqz")
            zoom = state.get("zoom")
            if zoom is None or zoom.width() != SQ:
                zoom = state["zoom"] = img.zoom(max(1, step))
            else:
                zoom.blank()
                zoom.put(" ".join(rows))
                zoom = state["zoom"] = img.zoom(max(1, step))
            sq.delete("sq")
            sq.create_image(0, 0, image=zoom, anchor="nw", tags="sq")
            state["zoomref"] = zoom
            sq.tag_lower("sq")

        def paint_strip():
            strip.delete("all")
            n = 44
            step = H / float(n)
            for j in range(n):
                hh = (j + 0.5) / n
                rr, gg, bb = colorsys.hsv_to_rgb(hh, 1.0, 1.0)
                strip.create_rectangle(0, j * step, HUE_W, (j + 1) * step + 1,
                                       outline="", fill="#%02x%02x%02x"
                                       % (int(rr * 255), int(gg * 255),
                                          int(bb * 255)))

        def paint_marks():
            sq.delete("ring")
            x = state["s"] * SQ
            y = (1.0 - state["v"]) * H
            edge = "#000000" if state["v"] > 0.55 else "#ffffff"
            sq.create_oval(x - 6, y - 6, x + 6, y + 6, outline=edge, width=2,
                           tags="ring")
            strip.delete("mark")
            y = state["h"] * H
            strip.create_line(0, y, HUE_W, y, fill="#ffffff", width=2,
                              tags="mark")
            strip.create_line(0, y, HUE_W, y, fill="#000000", width=1,
                              tags="mark")
            rgb_now = read_rgb()
            swatch.delete("all")
            swatch.create_rectangle(0, 0, 44, 44, outline="",
                                    fill="#%02x%02x%02x" % rgb_now)
            hexlbl.config(text="#%02X%02X%02X" % rgb_now)

        def push_from_state():
            state["busy"] = True
            rr, gg, bb = colorsys.hsv_to_rgb(state["h"], state["s"],
                                             state["v"])
            for v, c in zip(vars_, (rr, gg, bb)):
                v.set(str(int(round(c * 255))))
            state["busy"] = False
            paint_marks()
            if on_change:
                on_change(read_rgb())

        def pull_from_fields(*_a):
            if state["busy"]:
                return
            rr, gg, bb = read_rgb()
            h, sv, vv = colorsys.rgb_to_hsv(rr / 255.0, gg / 255.0, bb / 255.0)
            if sv > 1e-4:
                state["h"] = h
            state["s"], state["v"] = sv, vv
            paint_square()
            paint_marks()
            if on_change:
                on_change(typed_rgb())

        def on_sq(ev):
            state["s"] = min(1.0, max(0.0, ev.x / float(SQ)))
            state["v"] = min(1.0, max(0.0, 1.0 - ev.y / float(H)))
            push_from_state()

        def on_strip(ev):
            state["h"] = min(0.9999, max(0.0, ev.y / float(H)))
            paint_square()
            push_from_state()

        for seq in ("<Button-1>", "<B1-Motion>"):
            sq.bind(seq, on_sq)
            strip.bind(seq, on_strip)
        for v in vars_:
            v.trace_add("write", pull_from_fields)

        paint_strip()
        pull_from_fields()
        return vars_[0], vars_[1], vars_[2], pull_from_fields

    def _inspect_light(self, lg):
        f = ttk.Frame(self.inspector)
        f.pack(fill="both", expand=True)
        f.columnconfigure(1, weight=1)
        r = 0
        nm = self._row(f, "Name", lg.name, r); r += 1
        ty = self._row(f, "Type (omni/spot/ambient)", lg.ltype, r,
                       choices=("omni", "spot", "ambient", "direct"),
                       describe={"omni": "point light, radiates in all "
                                         "directions",
                                 "spot": "cone",
                                 "ambient": "flat fill, no falloff",
                                 "direct": "directional / sun"}); r += 1
        px = self._row(f, "Pos X", round(lg.pos[0], 3), r); r += 1
        py = self._row(f, "Pos Y", round(lg.pos[1], 3), r); r += 1
        pz = self._row(f, "Pos Z", round(lg.pos[2], 3), r); r += 1
        _lg_pos0 = tuple(lg.pos)
        _lg_txt0 = tuple(str(w.get()).strip() for w in (px, py, pz))
        ttk.Label(f, text="Colour").grid(row=r, column=0, sticky="w",
                                         pady=(6, 0)); r += 1

        def _live(rgb):
            lg.rgb = rgb
            self.vp.request_redraw()

        rr, gg, bb, _refresh = self._colour_picker(f, lg.rgb, r, _live)
        r += 1
        nr = self._row(f, "Near", lg.near, r); r += 1
        fr = self._row(f, "Far", lg.far, r); r += 1
        cast = tk.BooleanVar(value=bool(getattr(lg, "cast_shadows", True)))
        ttk.Checkbutton(f, text="Casts hard shadows when baked",
                        variable=cast).grid(row=r, column=0, columnspan=2,
                                            sticky="w", pady=(4, 0)); r += 1
        ttk.Label(f, text="Baking only. Used when the bake's 'Hard\n"
                          "shadows from' is 'original' or 'ticked'.",
                  font=THEME["font_small"], foreground=THEME["fg_dim"],
                  justify="left").grid(row=r, column=0, columnspan=2,
                                       sticky="w", pady=(0, 4)); r += 1
        if getattr(lg, "flags", 0) & 0xC00 == 0x400 and not lg.targets:
            ttk.Label(f, text="Lights nothing: it is set to light only the\n"
                              "objects on its list, and the list is empty.",
                      font=THEME["font_small"], foreground=THEME["fg_dim"],
                      justify="left").grid(row=r, column=0, columnspan=2,
                                           sticky="w", pady=(0, 4)); r += 1
        if getattr(lg, "flags", 0) & 0xC00 and lg.targets:
            ttk.Label(f, text=("Lights every object except the %d on its list."
                               if lg.flags & 0x800 else
                               "Lights only the %d objects on its list.") % len(lg.targets),
                      font=THEME["font_small"], foreground=THEME["fg_dim"],
                      justify="left").grid(row=r, column=0, columnspan=2,
                                           sticky="w", pady=(0, 4)); r += 1
        unl = tk.BooleanVar(value=bool(getattr(lg, "unlimited", False)))
        ttk.Checkbutton(f, text="Unlimited reach when baked (no falloff)",
                        variable=unl).grid(row=r, column=0, columnspan=2,
                                           sticky="w"); r += 1
        ttk.Label(f, text="Lights every surface at full strength however\n"
                          "far away. A lightmap sun already does.",
                  font=THEME["font_small"], foreground=THEME["fg_dim"],
                  justify="left").grid(row=r, column=0, columnspan=2,
                                       sticky="w", pady=(0, 4)); r += 1

        try:
            import lightmap_baker as _LB
            _is_src = _LB.light_is_lightmap_source(lg)
            _thr = _LB.LIGHTMAP_SOURCE_NEAR
        except Exception:
            _is_src, _thr = False, 10000.0
        ttk.Label(f, text=("LIGHTMAP SOURCE - this light bakes hard shadows"
                           if _is_src else
                           "Not a lightmap source - it fills, it does not "
                           "bake shadows"),
                  font=THEME["font_small"],
                  foreground=(THEME["accent"] if _is_src else THEME["fg_dim"])
                  ).grid(row=r, column=0, columnspan=2, sticky="w"); r += 1
        ttk.Label(f, text="The authors' mark is near == far (10000 in 114 of\n"
                          "the 115 shipped ones): no falloff, one intensity\n"
                          "everywhere it reaches. That is what a bake source\n"
                          "is, and what a fill light never is.",
                  font=THEME["font_small"], foreground=THEME["fg_dim"],
                  justify="left").grid(row=r, column=0, columnspan=2,
                                       sticky="w"); r += 1

        def _make_sun():
            self.push_undo("lightmap sun")
            lg.near = lg.far = float(_thr)
            lg.cast_shadows = True
            self.doc.dirty = True
            self.vp.request_redraw()
            self.build_inspector()
            self.log("'%s' is now a lightmap sun: near = far = %g, casting "
                     "hard shadows into the bake." % (lg.name, _thr))

        if not _is_src:
            ttk.Button(f, text="Make this a lightmap sun (hard shadows)",
                       command=_make_sun).grid(row=r, column=0, columnspan=2,
                                               sticky="we", pady=(2, 6))
            r += 1

        def apply():
            try:
                self.push_undo("edit light")
                lg.name = nm.get().strip() or lg.name
                lg.ltype = ty.get().strip() or "omni"
                lg.pos = tuple(float(w.get()) if str(w.get()).strip() != t0 else v0
                               for w, t0, v0 in zip((px, py, pz), _lg_txt0, _lg_pos0))
                lg.rgb = (int(float(rr.get())), int(float(gg.get())), int(float(bb.get())))
                lg.near = float(nr.get()); lg.far = float(fr.get())
                lg.cast_shadows = bool(cast.get())
                lg.unlimited = bool(unl.get())
                self.doc.dirty = True
                self.refresh_tree(); self.vp.request_redraw()
                self.log("Updated light '%s'." % lg.name)
            except Exception as e:
                messagebox.showerror("Apply failed", str(e))

        self._register_apply(apply)
        ttk.Button(f, text="Apply changes", command=lambda: self._current_apply()).grid(
            row=r, column=0, columnspan=2, sticky="we", pady=4); r += 1
        ttk.Button(f, text="Delete light", command=self.delete_selected).grid(
            row=r, column=0, columnspan=2, sticky="we"); r += 1

    def add_box_dialog(self):
        name = simpledialog.askstring(
            "Add box", "Object name:",
            initialvalue=self.doc.unique_object_name("Box", stem=True))
        if not name:
            return
        self.push_undo("add")
        o = self.doc.add_box(name, 0, 20, 0, 10, 0, 20,
                             tex=self.doc.textures[0] if self.doc.textures else "white")
        self._select_new(o)

    MUSIC_PRESETS = dict(MUSIC_PRESETS)

    def scene_props_dialog(self):
        win = tk.Toplevel(self.root)
        win.title("Scene properties (music)")
        win.configure(bg=THEME["bg_panel"])
        win.transient(self.root)

        ttk.Label(win, text="Global scene property sheet (the 1E 02 chunk).",
                  wraplength=420).grid(row=0, column=0, columnspan=2, sticky="w", padx=8,
                         pady=(8, 2))

        ttk.Label(win, text="Preset").grid(row=1, column=0, sticky="w", padx=8)
        pv = tk.StringVar(value="(none)")
        pcb = ttk.Combobox(win, textvariable=pv, state="readonly", width=30,
                           values=list(self.MUSIC_PRESETS.keys()))
        pcb.grid(row=1, column=1, sticky="we", padx=8, pady=2)

        txt = tk.Text(win, width=54, height=14, bg=THEME["bg_field"],
                      fg=THEME["fg_text"], insertbackground=THEME["fg_text"],
                      font=THEME["font_small"], wrap="none")
        txt.grid(row=2, column=0, columnspan=2, sticky="we", padx=8, pady=4)
        txt.insert("1.0", self.doc.music or "")

        def _apply_preset(_e=None):
            key = pv.get()
            if key not in self.MUSIC_PRESETS:
                return
            cur = txt.get("1.0", "end").strip()
            if cur and not messagebox.askyesno(
                    "Replace?", "Replace the current scene sheet with the "
                                "'%s' preset?" % key):
                return
            txt.delete("1.0", "end")
            txt.insert("1.0", self.MUSIC_PRESETS[key])
        pcb.bind("<<ComboboxSelected>>", _apply_preset)

        ttk.Label(win, text="Tracks are sound-bank names; 'cur' picks the "
                            "one that starts.",
                  font=THEME["font_small"], wraplength=420).grid(
            row=3, column=0, columnspan=2, sticky="w", padx=8)

        def _ok():
            self.push_undo("scene properties")
            self.doc.music = txt.get("1.0", "end").strip()
            self.doc.dirty = True
            self.log("Scene sheet: %s"
                     % ("set (%d chars)" % len(self.doc.music)
                        if self.doc.music else "cleared"))
            win.destroy()

        ttk.Button(win, text="Apply", command=_ok).grid(
            row=4, column=0, columnspan=2, sticky="we", padx=8, pady=8)

    def music_preview_dialog(self):
        import wr_music as MU
        import wr_musicplay as MP

        pv = getattr(self, "_music_preview", None)
        if pv is None:
            _f = getattr(self, "_music_fades", None) or (
                self._load_cfg_value("music_fade_out", MU.FADE_OUT_SECONDS,
                                     want=(int, float), own_only=True),
                self._load_cfg_value("music_fade_gap", MU.FADE_GAP_SECONDS,
                                     want=(int, float), own_only=True),
                self._load_cfg_value("music_fade_in", MU.FADE_IN_SECONDS,
                                     want=(int, float), own_only=True))
            pv = MP.MusicPreview(root=getattr(self, "game_root", None),
                                 extra_dirs=list(getattr(
                                     self, "_music_folders", ())),
                                 fade_out=_f[0], gap=_f[1], fade_in=_f[2])
            self._music_preview = pv
        pv.root = getattr(self, "game_root", None)
        start = pv.load_level(self.doc.music or "")

        win = tk.Toplevel(self.root)
        win.title("Music preview")
        win.configure(bg=THEME["bg_panel"])
        win.transient(self.root)
        frm = ttk.Frame(win)
        frm.pack(fill="both", expand=True, padx=10, pady=10)

        ttk.Label(frm, text="The level's three tracks, and how it switches",
                  font=THEME["font_head"], wraplength=520).pack(anchor="w")
        ttk.Label(frm, text="A \u0026dom_mus volume names a TEMPO (soft / hard / "
                            "fight), not a file. The engine fades out, then "
                            "in \u2014 it never crossfades.",
                  font=THEME["font_small"], wraplength=520,
                  justify="left").pack(anchor="w", pady=(0, 6))

        info = tk.Text(frm, height=12, width=66, wrap="none",
                       bg=THEME["bg_field"], fg=THEME["fg_text"],
                       font=THEME["font_small"], relief="flat")
        info.pack(fill="both", expand=True)

        def refresh():
            info.delete("1.0", "end")
            for line in pv.status_lines():
                info.insert("end", line + "\n")
            doms = MU.music_domains(self.doc)
            info.insert("end", "\n")
            if not doms:
                info.insert("end", "No &dom_mus volumes in this level.\n")
            else:
                info.insert("end", "%d music domain(s):\n" % len(doms))
                for o, tempo in doms:
                    info.insert("end", "  %-30s -> %s\n"
                                % (o.name,
                                   tempo or "NO [MUSIC] cur= : does nothing"))

        refresh()

        row = ttk.Frame(frm)
        row.pack(fill="x", pady=(8, 0))

        def switch(t):
            pv.set_tempo(t)
            self._music_tick()
            refresh()

        for t in MU.TEMPOS:
            ttk.Button(row, text=t.capitalize(),
                       command=lambda t=t: switch(t), width=8).pack(side="left")
        ttk.Button(row, text="\u25b6 Play",
                   command=lambda: (pv.start(start or "soft"),
                                    self._music_tick(), refresh())).pack(
                                        side="left", padx=(10, 0))
        ttk.Button(row, text="\u25a0 Stop",
                   command=lambda: (pv.stop(), refresh())).pack(side="left",
                                                                padx=4)

        row2 = ttk.Frame(frm)
        row2.pack(fill="x", pady=(6, 0))

        def add_folder():
            d = filedialog.askdirectory(
                title="Folder of .mp3 tracks (a mods folder, for example)")
            if not d:
                return
            if pv.add_folder(d):
                self._music_folders = list(pv.extra_dirs)
                pv.load_level(self.doc.music or "")
                self.log("Music: also looking in %s" % d)
            refresh()

        ttk.Button(row2, text="Add a folder of tracks\u2026",
                   command=add_folder).pack(side="left")
        ttk.Button(row2, text="List every track found",
                   command=lambda: self._music_list_dialog(pv)).pack(
                       side="left", padx=4)

        vol = tk.DoubleVar(value=pv.base_volume)
        tk.Scale(frm, from_=0.0, to=1.0, resolution=0.05, orient="horizontal",
                 variable=vol, label="Volume", showvalue=False,
                 bg=THEME["bg_panel"], fg=THEME["fg_text"],
                 troughcolor=THEME["bg_field"], highlightthickness=0,
                 command=lambda v: pv.set_volume(float(v))).pack(fill="x",
                                                                 pady=(6, 0))

        row3 = ttk.Frame(frm)
        row3.pack(fill="x", pady=(6, 0))
        fo = tk.StringVar(value="%g" % pv.fade_out)
        gp = tk.StringVar(value="%g" % pv.gap)
        fi = tk.StringVar(value="%g" % pv.fade_in)

        def _fades(*_a):
            try:
                o, g, i = float(fo.get()), float(gp.get()), float(fi.get())
            except ValueError:
                return
            pv.set_fades(o, i, g)
            self._music_fades = (pv.fade_out, pv.gap, pv.fade_in)
            self._save_cfg_value("music_fade_out", pv.fade_out)
            self._save_cfg_value("music_fade_gap", pv.gap)
            self._save_cfg_value("music_fade_in", pv.fade_in)
            refresh()

        ents = []
        for lab, var in (("Fade out", fo), ("Gap", gp), ("Fade in", fi)):
            ttk.Label(row3, text=lab).pack(side="left")
            e = tk.Entry(row3, textvariable=var, width=5,
                         bg=THEME["bg_field"], fg=THEME["fg_text"],
                         insertbackground=THEME["fg_text"])
            e.pack(side="left", padx=(4, 10))
            ents.append(e)
        ttk.Button(row3, text="Apply", command=_fades).pack(side="left")

        def _game_default():
            fo.set("%g" % MU.FADE_OUT_SECONDS)
            gp.set("%g" % MU.FADE_GAP_SECONDS)
            fi.set("%g" % MU.FADE_IN_SECONDS)
            _fades()

        ttk.Button(row3, text="Game default",
                   command=_game_default).pack(side="left", padx=4)
        for _e in ents:
            _e.bind("<Return>", _fades)
            _e.bind("<FocusOut>", _fades)
        ttk.Label(frm, text="Seconds. The game fades out over 0.5, waits 1.5, "
                            "then starts the next track at full volume.",
                  font=THEME["font_small"], wraplength=520,
                  foreground=THEME["fg_dim"],
                  justify="left").pack(anchor="w", pady=(2, 0))

        self._music_refresh = refresh
        win.protocol("WM_DELETE_WINDOW",
                     lambda: (setattr(self, "_music_refresh", None),
                              win.destroy()))

    def _music_list_dialog(self, pv):
        rows = pv.available_tracks()
        win = tk.Toplevel(self.root)
        win.title("Tracks found")
        win.configure(bg=THEME["bg_panel"])
        t = tk.Text(win, width=78, height=min(24, max(6, len(rows) + 4)),
                    wrap="none", bg=THEME["bg_field"], fg=THEME["fg_text"],
                    font=THEME["font_small"], relief="flat")
        t.pack(fill="both", expand=True, padx=8, pady=8)
        if not rows:
            t.insert("end", "Nothing found.\n\n"
                            "Set the game folder (File > Set game folder) so "
                            "sounds/music is searched, or add a folder of "
                            "your own from the music preview.\n")
        for nm, path, probe in rows:
            t.insert("end", "%-28s %s\n" % (nm, probe["note"]))
        t.configure(state="disabled")

    def _music_tick(self):
        pv = getattr(self, "_music_preview", None)
        if pv is None:
            return
        now = time.time()
        last = getattr(self, "_music_last", None)
        self._music_last = now
        dt = 0.033 if last is None else max(0.0, now - last)
        pv.tick(dt)
        r = getattr(self, "_music_refresh", None)
        if r is not None:
            try:
                r()
            except Exception:
                self._music_refresh = None
        if pv.fade.pending is not None:
            self.root.after(33, self._music_tick)
        else:
            self._music_last = None

    def add_actor_dialog(self):
        doc = self.doc
        cat = doc.actor_catalog()
        if not cat:
            self.add_tpl_actor_dialog()
            return
        win = tk.Toplevel(self.root); win.title("Add actor")
        win.configure(bg=THEME["bg_panel"]); win.transient(self.root)
        ttk.Label(win, text="Copy something already in this level:").grid(
            row=0, column=0, columnspan=2, sticky="w", padx=8, pady=(8, 2))
        choices = []
        for key in sorted(cat):
            for s in cat[key]:
                nm = len(doc.actor_meshes_for(s))
                tag = ("LPTA mesh x%d" % nm) if nm else (
                    "external %s.tpl" % (s.tpl or "?")
                    if doc.snia_uses_external_tpl(s) else "no mesh")
                choices.append(("%s - %s  [%s]" % (doc.snia_describe(s), s.name, tag), s))
        lookup = dict(choices)
        var = tk.StringVar(value=choices[0][0])
        cb = ttk.Combobox(win, textvariable=var, width=48, state="readonly",
                          values=[c[0] for c in choices])
        cb.grid(row=1, column=0, columnspan=2, sticky="we", padx=8, pady=2)
        ttk.Label(win, text="Name").grid(row=2, column=0, sticky="w", padx=8)
        name_v = tk.StringVar()
        tk.Entry(win, textvariable=name_v, width=30, bg=THEME["bg_field"],
                 fg=THEME["fg_text"], insertbackground=THEME["fg_text"]).grid(
            row=2, column=1, sticky="we", padx=8, pady=2)
        pos_v = []
        for i, ax in enumerate("XYZ"):
            ttk.Label(win, text="Pos %s" % ax).grid(row=3+i, column=0, sticky="w", padx=8)
            v = tk.StringVar(value="0")
            tk.Entry(win, textvariable=v, width=12, bg=THEME["bg_field"],
                     fg=THEME["fg_text"], insertbackground=THEME["fg_text"]).grid(
                row=3+i, column=1, sticky="w", padx=8)
            pos_v.append(v)

        def _sync(_e=None):
            s = lookup[var.get()]
            name_v.set(core._unique_snia_name(s.name, [x.name for x in doc.snias]))
            for v, c in zip(pos_v, s.pos):
                v.set("%.2f" % c)
        cb.bind("<<ComboboxSelected>>", _sync); _sync()

        def _place():
            s = lookup[var.get()]
            try:
                p = tuple(float(v.get()) for v in pos_v)
            except ValueError:
                p = s.pos
            self.push_undo("add actor")
            ns = doc.clone_actor(s, name=name_v.get().strip() or None, pos=p)
            _src_tpl = (getattr(s, "tpl", "") or "").strip() or s.name
            if core.clone_actor_template(doc, _src_tpl, ns.name):
                ns.tpl = ns.name
            self.refresh_actor_preview(frame=False, quiet=True)
            self.refresh_tree(); self.select_entity(ns)
            self.vp.invalidate_display_lists()
            self.vp.request_redraw()
            self.log("Added %s '%s'." % (doc.snia_describe(ns), ns.name))
            win.destroy()
        ttk.Button(win, text="Add", command=_place).grid(
            row=7, column=0, columnspan=2, sticky="we", padx=8, pady=8)

    def export_actor_dialog(self):
        import wr_actorlib as AL
        path = filedialog.askopenfilename(
            title="Level to take an actor FROM",
            filetypes=[("Will Rock level", "*.lg"), ("All files", "*.*")])
        if not path:
            return
        try:
            acts = AL.list_actors(path)
        except Exception as e:
            messagebox.showerror("Export failed", str(e)); return
        if not acts:
            messagebox.showinfo("No actors", "That level has no LPTA actors."); return
        win = tk.Toplevel(self.root); win.title("Export actor")
        win.configure(bg=THEME["bg_panel"])
        ttk.Label(win, text="Actor to export:").grid(row=0, column=0, columnspan=2,
                                                     sticky="w", padx=8, pady=(8, 2))
        labels = ["%s  [%s]  %.1f KB" % (n, c or "-", s/1024.0) for (n, c, s) in acts]
        var = tk.StringVar(value=labels[0])
        ttk.Combobox(win, textvariable=var, width=46, state="readonly",
                     values=labels).grid(row=1, column=0, columnspan=2,
                                         sticky="we", padx=8)

        def _go():
            nm = acts[labels.index(var.get())][0]
            out = filedialog.asksaveasfilename(
                title="Save actor library file", defaultextension=".wra",
                initialfile="%s.wra" % nm, filetypes=[("WR actor", "*.wra")])
            if not out:
                return
            try:
                h = AL.export_actor(path, nm, out)
                self.log("Exported '%s': %d part(s), %d texture(s), %s"
                         % (h["name"], h.get("n_parts", 0), h.get("n_textures", 0),
                            "animated" if h.get("has_anim") else "static"))
                messagebox.showinfo("Exported", "%s\n\nparts: %d\ntextures: %d"
                                    % (h["name"], h.get("n_parts", 0),
                                       h.get("n_textures", 0)))
                win.destroy()
            except Exception as e:
                messagebox.showerror("Export failed", str(e))
        ttk.Button(win, text="Export…", command=_go).grid(
            row=2, column=0, columnspan=2, sticky="we", padx=8, pady=8)

    def import_actor_dialog(self):
        import wr_actorlib as AL
        path = filedialog.askopenfilename(
            title="Actor library file",
            filetypes=[("WR actor", "*.wra"), ("All files", "*.*")])
        if not path:
            return
        try:
            pack = AL.read_wra(path); header = pack["meta"]
        except Exception as e:
            messagebox.showerror("Import failed", str(e)); return
        win = tk.Toplevel(self.root); win.title("Import actor")
        win.configure(bg=THEME["bg_panel"])
        ttk.Label(win, text="%s   [%s]   from %s"
                  % (header.get("name"), header.get("class") or "-",
                     header.get("source") or "?")).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=8, pady=(8, 2))
        bits = ["%s mesh chunks" % header.get("n_vertex_chunks", "?"),
                "animated" if header.get("has_anim") else "static",
                "%d texture(s)" % header.get("n_textures", 0)]
        if header.get("n_parts"):
            bits.append("%d part(s): %s" % (header["n_parts"],
                                            ", ".join(header.get("parts", []))))
        if header.get("has_rotation"):
            bits.append("has rotation")
        ttk.Label(win, text="  |  ".join(bits), font=THEME["font_small"]).grid(
            row=1, column=0, columnspan=2, sticky="w", padx=8, pady=(0, 6))
        ttk.Label(win, text="Name").grid(row=2, column=0, sticky="w", padx=8)
        name_v = tk.StringVar(value=header.get("name", "Actor"))
        tk.Entry(win, textvariable=name_v, width=28, bg=THEME["bg_field"],
                 fg=THEME["fg_text"], insertbackground=THEME["fg_text"]).grid(
            row=2, column=1, sticky="we", padx=8, pady=2)
        pos_v = []
        for i, ax in enumerate("XYZ"):
            ttk.Label(win, text="Pos %s" % ax).grid(row=3+i, column=0, sticky="w", padx=8)
            v = tk.StringVar(value="0")
            tk.Entry(win, textvariable=v, width=12, bg=THEME["bg_field"],
                     fg=THEME["fg_text"], insertbackground=THEME["fg_text"]).grid(
                row=3+i, column=1, sticky="w", padx=8)
            pos_v.append(v)

        def _go():
            try:
                p = tuple(float(v.get()) for v in pos_v)
            except ValueError:
                p = (0.0, 0.0, 0.0)
            try:
                self.push_undo("import actor")
                s = AL.inject_actor(self.doc, path,
                                    name=name_v.get().strip() or None, pos=p)
                self.refresh_tree(); self.select_entity(s); self.vp.request_redraw()
                self.log("Imported '%s' - geometry, animation, %d texture(s)%s "
                         "merged. Save to keep it."
                         % (s.name, header.get("n_textures", 0),
                            (" and %d part(s)" % header["n_parts"])
                            if header.get("n_parts") else ""))
                for rep in (getattr(self.doc, "_actor_tex_reports", []) or []):
                    if rep.get("merged"):
                        self.log("  textures merged into this level: %s"
                                 % ", ".join(rep["merged"]))
                    if rep.get("lightmap_passes_removed"):
                        self.log("  removed %d lightmap pass(es) - they index\n"
                                 "     an atlas this level does not have"
                                 % rep["lightmap_passes_removed"])
                    if rep.get("sent_to_white"):
                        self.log("  %d pass(es) had no texture (index %s)\n"
                                 "     and now point at 'white'."
                                 % (rep["sent_to_white"],
                                    rep.get("unresolved_indices") or "?"))
                    for pb in rep.get("problems", []):
                        self.log("  !! " + pb)
                bad = [pb for rep in (getattr(self.doc, "_actor_tex_reports", []) or [])
                       for pb in rep.get("problems", [])]
                self.doc._actor_tex_reports = []
                if bad:
                    messagebox.showerror(
                        "Actor texture indices are wrong",
                        "\n\n".join(bad) + "\n\nThis actor should not be "
                        "shipped in the level as-is.")

                warns = getattr(self.doc, "_actor_warnings", [])
                if warns:
                    for w in warns:
                        self.log("  ! " + w)
                    self.doc._actor_warnings = []
                    messagebox.showwarning(
                        "Script references disabled",
                        "This actor's scripts pointed at objects that do not "
                        "exist in this level (e.g. the lift door activates "
                        "'&dom_vis_00').\n\nThose references were blanked out - "
                        "the game would otherwise CRASH on load.\n\n"
                        "The actor still works; only those hooks are inactive.")
                win.destroy()
            except Exception as e:
                messagebox.showerror("Import failed",
                                     "%s\n\n%s" % (e, traceback.format_exc()))
        ttk.Button(win, text="Import", command=_go).grid(
            row=7, column=0, columnspan=2, sticky="we", padx=8, pady=8)

    def add_domain_dialog(self):
        import wr_domtype as DT
        kinds = list(DT.ADD_KINDS)
        labels = ["%s  -  %s" % (p, l) for p, l, _s in kinds]
        win = tk.Toplevel(self.root)
        win.title("Add domain")
        win.configure(bg=THEME["bg_panel"])
        win.transient(self.root)
        frm = ttk.Frame(win)
        frm.pack(fill="both", expand=True, padx=10, pady=8)
        frm.columnconfigure(1, weight=1)
        ttk.Label(frm, text="Type").grid(row=0, column=0, sticky="w", padx=(0, 8))
        kv = tk.StringVar(value=labels[0])
        cb = ttk.Combobox(frm, textvariable=kv, values=labels, state="readonly", width=44)
        cb.grid(row=0, column=1, sticky="we", pady=2)
        ttk.Label(frm, text="Name").grid(row=1, column=0, sticky="w", padx=(0, 8))
        nv = tk.StringVar()
        tk.Entry(frm, textvariable=nv, bg=THEME["bg_field"], fg=THEME["fg_text"],
                 insertbackground=THEME["fg_text"]).grid(row=1, column=1, sticky="we", pady=2)
        ttk.Label(frm, text="Size / shape").grid(row=2, column=0, sticky="w", padx=(0, 8))
        szf = ttk.Frame(frm)
        szf.grid(row=2, column=1, sticky="w", pady=2)
        sv = tk.StringVar(value="8")
        tk.Entry(szf, textvariable=sv, width=8, bg=THEME["bg_field"], fg=THEME["fg_text"],
                 insertbackground=THEME["fg_text"]).pack(side="left")
        shv = tk.StringVar(value="box")
        ttk.Combobox(szf, textvariable=shv, values=list(core.DOMAIN_SHAPES), state="readonly",
                     width=10).pack(side="left", padx=6)
        ttk.Label(szf, text="reshape later: select it, Tab", font=THEME["font_small"],
                  foreground=THEME["fg_dim"]).pack(side="left")
        note = ttk.Label(frm, text="", font=THEME["font_small"], foreground=THEME["fg_dim"],
                         justify="left", wraplength=420)
        note.grid(row=3, column=0, columnspan=2, sticky="w", pady=(4, 2))
        txt = tk.Text(frm, height=14, width=56, bg=THEME["bg_field"], fg=THEME["fg_text"],
                      insertbackground=THEME["fg_text"])
        txt.grid(row=4, column=0, columnspan=2, sticky="nsew")
        frm.rowconfigure(4, weight=1)
        state = {"auto": "", "ok": False}

        def on_kind(_e=None):
            i = labels.index(kv.get())
            pfx, _lbl, scr = kinds[i]
            if not nv.get().strip() or nv.get() == state["auto"]:
                stem = pfx + "_" if pfx != "&dom" else "&dom_"
                state["auto"] = self.doc.unique_object_name(stem + "01")
                nv.set(state["auto"])
            txt.delete("1.0", "end")
            txt.insert("1.0", scr)
            n = DT.note(DT.kind_of(pfx + "_x") if pfx != "&dom" else DT.GENERIC)
            note.config(text=(n.split("\n\n")[0] if n else ""))

        cb.bind("<<ComboboxSelected>>", on_kind)
        on_kind()

        def ok(_e=None):
            state["ok"] = True
            state["name"] = nv.get().strip()
            state["script"] = txt.get("1.0", "end").strip() + "\n"
            state["shape"] = shv.get()
            try:
                state["size"] = max(0.5, float(sv.get()))
            except ValueError:
                state["size"] = 8.0
            win.destroy()

        bar = ttk.Frame(frm)
        bar.grid(row=5, column=0, columnspan=2, sticky="e", pady=(6, 0))
        ttk.Button(bar, text="Draw its outline instead\u2026", command=lambda: (
            win.destroy(), self.draw_domain_dialog())).pack(side="left", padx=4)
        ttk.Button(bar, text="Add", command=ok).pack(side="left", padx=4)
        ttk.Button(bar, text="Cancel", command=win.destroy).pack(side="left")
        win.grab_set()
        self.root.wait_window(win)
        if not state["ok"] or not state.get("name"):
            return
        name = state["name"]
        if "&dom" not in name.lower():
            name = "&dom_" + name
        h = 16.0
        for line in state["script"].splitlines():
            if line.strip().lower().startswith("height") and "=" in line:
                try:
                    h = float(line.split("=", 1)[1].strip().rstrip("f."))
                except ValueError:
                    pass
                break
        hit = self._surface_under_view()
        c = hit if hit is not None else self.vp.cam.focus
        step = float(getattr(self, "snap", 1.0) or 1.0)
        cx, _cy, cz = GF.snap_point(self, c, step, (0, 2))
        hs = state["size"] * 0.5
        self.push_undo("add")
        o = self.doc.add_domain_shape(self.doc.unique_object_name(name), state.get("shape", "box"),
                                      cx, cz, hs, y=c[1] + 0.05, script=state["script"])
        self.grid_new_object(o)
        self._select_new(o)
        self.log("Added domain '%s'." % o.name)

    def _database_dir(self):
        dirs = getattr(self, "game_dirs", None) or {}
        cands = [dirs.get("database")]
        root = getattr(self, "game_root", None)
        if root:
            cands.append(os.path.join(root, "database"))
        sp = getattr(self.doc, "source_path", None)
        if sp:
            cands.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(sp))), "database"))
        for c in cands:
            if c and os.path.isdir(c):
                return c
        return None

    def add_snia_dialog(self):
        stem = (getattr(self, "anchor_prefix", None)
                or core.ANCHOR_PREFIX_DEFAULT)
        name = simpledialog.askstring("Add SNIA anchor", "Name:",
                                      initialvalue=self.doc.unique_snia_name(stem, stem=True))
        if not name:
            return
        self.push_undo("add")
        s = self.doc.add_snia(name, 0, 1, 0)
        self._select_new(s)

    def build_unlock_demo_cmd(self):
        import wr_domtype as DT
        import wr_unlock as UN

        if not messagebox.askyesno(
                "Build the unlock demo",
                "Replace the current level with a demo level?\n\n"
                "It gets a floor, a spawn point, one domain of every type, "
                "and an item_key that unlocks them in sequence."):
            return
        self._new_level(seed=True)
        doc = self.doc

        kinds = [k for k in DT.KEYS if k not in (DT.GENERIC, DT.UNCLAIMED)]
        made = []
        span, gap = 10.0, 4.0
        cols = 4
        for i, key in enumerate(kinds):
            prefix = None
            for pfx, kk, _lbl in DT.DOMAIN_KINDS:
                if kk == key:
                    prefix = pfx if prefix is None or len(pfx) < len(prefix) \
                        else prefix
            nm = "%s_demo" % (prefix or "&dom")
            cx = (i % cols) * (span + gap)
            cz = (i // cols) * (span + gap)
            o = doc.add_domain_quad(nm, cx, cx + span, cz, cz + span,
                                    y=0.05, height=12,
                                    script="[DOMAIN]\nheight = 12\nnmbLocks = 1")
            made.append(o)

        xs = [v[0] for o in made for v in o.verts]
        zs = [v[2] for o in made for v in o.verts]
        key_x = (min(xs) + max(xs)) / 2.0 if xs else 0.0
        key_z = (max(zs) + 12.0) if zs else 12.0
        script = UN.build_unlock_sequence([o.name for o in made],
                                          cmd="UNLOCK", first_delay=0.0,
                                          step=UN.DEFAULT_DELAY_STEP)
        k = doc.add_snia("item_key_demo", key_x, 1.0, key_z,
                         tpl="item_key", cls="item", script=script)
        doc.dirty = True
        self._reset_history()
        self.refresh_tree()
        self.vp.frame_all()
        self.log("Unlock demo: %d domains, one item_key, %d ON_COMPLETE "
                 "sections spaced %.1fs apart."
                 % (len(made), len(made), UN.DEFAULT_DELAY_STEP))
        self.log("  Actors > Preview domain unlocks... to watch it run.")
        self._select_new(k)

    def unlock_preview_dialog(self):
        import wr_unlock as UN

        owners = []
        for sn in self.doc.snias:
            if UN.parse_actions(getattr(sn, "script", "") or ""):
                owners.append(("SNIA", sn))
        for o in self.doc.objects:
            if UN.parse_actions(getattr(o, "script", "") or ""):
                owners.append(("object", o))
        if not owners:
            messagebox.showinfo(
                "Preview domain unlocks",
                "Nothing in this level has an [ON_COMPLETE] section.\n\n"
                "Level > Build the key-unlocks-domains demo makes one to "
                "try, or add the sections to a pickup's script yourself.")
            return

        win = tk.Toplevel(self.root)
        win.title("Preview domain unlocks")
        win.configure(bg=THEME["bg_panel"])
        win.transient(self.root)
        frm = ttk.Frame(win)
        frm.pack(fill="both", expand=True, padx=10, pady=10)

        ttk.Label(frm, text="Replay a pickup's unlock sequence",
                  font=THEME["font_head"]).pack(anchor="w")
        ttk.Label(frm, text="One delay per [ON_COMPLETE_n], for all of its "
                            "targets. Staggering needs one section per step.",
                  font=THEME["font_small"], wraplength=500,
                  justify="left").pack(anchor="w", pady=(0, 6))

        lb = tk.Listbox(frm, height=min(8, len(owners)), width=52,
                        bg=THEME["bg_field"], fg=THEME["fg_text"],
                        selectbackground=THEME["accent"],
                        selectforeground=THEME["bg_main"],
                        font=THEME["font_small"], exportselection=False)
        for kind, ob in owners:
            lb.insert("end", "%-8s %s" % (kind, ob.name))
        lb.pack(fill="x")
        lb.selection_set(0)

        info = tk.Text(frm, height=12, width=62, wrap="none",
                       bg=THEME["bg_field"], fg=THEME["fg_text"],
                       font=THEME["font_small"], relief="flat")
        info.pack(fill="both", expand=True, pady=(6, 0))

        def selected():
            i = (lb.curselection() or [0])[0]
            return owners[i][1]

        def show(_e=None):
            ob = selected()
            tl = UN.UnlockTimeline(getattr(ob, "script", "") or "")
            self._unlock_timeline = None
            info.delete("1.0", "end")
            info.insert("end", "%s\n\n" % ob.name)
            for line in tl.schedule_lines():
                info.insert("end", line + "\n")
            warns = UN.warnings_for(getattr(ob, "script", "") or "")
            if warns:
                info.insert("end", "\n")
                for w in warns:
                    info.insert("end", "  ! %s\n" % w)
            names = {o.name for o in self.doc.objects}
            unknown = sorted({t for _w, tg, _c, _s in
                              [(a, b, c, d) for a, b, c, d in tl.events]
                              for t in tg} - names)
            if unknown:
                info.insert("end", "\nTargets not in this level:\n")
                for u in unknown:
                    info.insert("end", "  %s\n" % u)
            self.vp.redraw()
        show()
        lb.bind("<<ListboxSelect>>", show)

        def play():
            ob = selected()
            self._unlock_timeline = UN.UnlockTimeline(
                getattr(ob, "script", "") or "")
            self._unlock_last = None
            self.log("Unlock preview: %s (%.1fs)"
                     % (ob.name, self._unlock_timeline.duration))
            self._unlock_tick()

        def stop():
            self._unlock_timeline = None
            self.vp.redraw()

        btns = ttk.Frame(frm)
        btns.pack(fill="x", pady=(8, 0))
        ttk.Button(btns, text="▶ Play", command=play).pack(side="left")
        ttk.Button(btns, text="■ Stop", command=stop).pack(side="left",
                                                                padx=4)
        ttk.Button(btns, text="Re-stagger this script…",
                   command=lambda: self._restagger_dialog(selected(),
                                                          show)).pack(
                                                              side="left",
                                                              padx=(12, 0))
        win.protocol("WM_DELETE_WINDOW", lambda: (stop(), win.destroy()))

    def _unlock_tick(self):
        tl = getattr(self, "_unlock_timeline", None)
        if tl is None:
            return
        now = time.time()
        last = getattr(self, "_unlock_last", None)
        self._unlock_last = now
        dt = 0.033 if last is None else max(0.0, now - last)
        for sec, targets, cmd in tl.tick(dt):
            self.log("  %5.2fs  %s -> %s %s"
                     % (tl.t, sec, cmd, ", ".join(targets)))
        self.vp.redraw()
        if tl.done:
            self._unlock_timeline = None
            self._unlock_last = None
            self.log("  unlock sequence finished")
            self.vp.redraw()
            return
        self.root.after(33, self._unlock_tick)

    def _restagger_dialog(self, ob, after):
        import wr_unlock as UN
        acts = UN.parse_actions(getattr(ob, "script", "") or "")
        targets = [t for _s, tg, _c, _d in acts for t in tg]
        if not targets:
            return
        step = simpledialog.askfloat(
            "Re-stagger", "Seconds between unlocks:",
            initialvalue=UN.DEFAULT_DELAY_STEP, minvalue=0.0, maxvalue=120.0)
        if step is None:
            return
        self.push_undo("re-stagger unlocks")
        ob.script = UN.build_unlock_sequence(targets, cmd=acts[0][2] or "UNLOCK",
                                             step=step)
        self.doc.dirty = True
        self.log("Re-staggered %d unlock(s) on %s at %.2fs apart"
                 % (len(targets), ob.name, step))
        after()

    def add_pickup_dialog(self):
        names, desc = (( [n for n, _d in AUTH.CATALOG["items"]],
                         dict(AUTH.CATALOG["items"])) if AUTH else ([], {}))
        win = tk.Toplevel(self.root)
        win.title("Add item pickup")
        win.configure(bg=THEME["bg_panel"])
        frm = ttk.Frame(win)
        frm.pack(fill="both", expand=True, padx=10, pady=10)
        frm.columnconfigure(1, weight=1)
        ttk.Label(frm, text="Pickup (tpl)").grid(row=0, column=0, sticky="w")
        v = tk.StringVar(value="item_medkit")
        e = tk.Entry(frm, textvariable=v, width=26, bg=THEME["bg_field"],
                     fg=THEME["fg_text"], insertbackground=THEME["fg_text"])
        e.grid(row=0, column=1, sticky="we", padx=(6, 0))
        self._ac_hint = ttk.Label(frm, text="", foreground=THEME["fg_dim"],
                                  font=THEME["font_small"], wraplength=320,
                                  justify="left")
        self._attach_autocomplete(e, v, names, desc)
        self._ac_hint.grid(row=1, column=0, columnspan=2, sticky="w",
                           pady=(2, 6))
        lbf = ttk.Frame(frm)
        lbf.grid(row=2, column=0, columnspan=2, sticky="nsew")
        lbf.columnconfigure(0, weight=1)
        lbf.rowconfigure(0, weight=1)
        lb = tk.Listbox(lbf, height=12, width=100, bg=THEME["bg_field"],
                        fg=THEME["fg_text"], font=THEME["font_small"],
                        exportselection=False)
        ysb = ttk.Scrollbar(lbf, orient="vertical", command=lb.yview)
        xsb = ttk.Scrollbar(lbf, orient="horizontal", command=lb.xview)
        lb.configure(yscrollcommand=ysb.set, xscrollcommand=xsb.set)
        lb.grid(row=0, column=0, sticky="nsew")
        ysb.grid(row=0, column=1, sticky="ns")
        xsb.grid(row=1, column=0, sticky="we")
        for n in names:
            lb.insert("end", "%-22s %s" % (n, desc.get(n, "")))
        frm.rowconfigure(2, weight=1)

        def _pick(_e=None):
            if not lb.curselection():
                return
            n = lb.get(lb.curselection()[0]).split()[0]
            v.set(n)
            self._ac_hint.configure(text=desc.get(n, ""))
        lb.bind("<<ListboxSelect>>", _pick)

        def place():
            tpl = v.get().strip()
            if not tpl:
                return
            self.push_undo("add pickup")
            s_ = self.doc.add_snia(tpl, 0.0, 1.0, 0.0, tpl=tpl, cls="item")
            win.destroy()
            self._select_new(s_)
            self.log("Placed pickup '%s' (%s).\n"
                     "  An anchor - the engine supplies the model."
                     % (s_.name, desc.get(tpl, "not in the catalogue")))
        bar = ttk.Frame(frm)
        bar.grid(row=3, column=0, columnspan=2, sticky="we", pady=(8, 0))
        ttk.Button(bar, text="Place", command=place).pack(side="left")
        ttk.Button(bar, text="Cancel", command=win.destroy).pack(side="right")
        win.bind("<Escape>", lambda ev: win.destroy())

    def add_shadow_light(self):
        import re
        for s in self.doc.snias:
            if re.search(r"\[PROJ_SHD\][^\[]*isSource\s*=\s*(1|yes)", s.script or "", re.I):
                self._select_new(s)
                self.log("This level already has a shadow light: %s. The game uses one." % s.name)
                return
        pts = [v for o in self.doc.objects for v in o.verts]
        if pts:
            c = [(min(p[i] for p in pts) + max(p[i] for p in pts)) * 0.5 for i in range(3)]
        else:
            c = [0.0, 0.0, 0.0]
        self.push_undo("add")
        s = self.doc.add_snia(SHADOW_LIGHT_NAME, *shadow_light_pos(*c),
                              script=SHADOW_LIGHT_SHEET)
        self._select_new(s)
        self.log("Added %s. Shadows fall away from it; move it to change their direction." % s.name)

    def add_light_dialog(self):
        name = simpledialog.askstring("Add light", "Name:",
                                      initialvalue=self.doc.unique_light_name("Light", stem=True))
        if not name:
            return
        self.push_undo("add")
        lg = self.doc.add_light(name, 0, 30, 0)
        self._select_new(lg)

    def add_texture_dialog(self):
        import wrtexload as WTX
        name = simpledialog.askstring(
            "Add texture", "Texture name (a game file), or one built into the game:\n"
            "white, black, whiteLM, detailNeutral")
        if not name:
            return
        name = WTX.BUILTIN.get(name.strip().lower(), (name,))[0]
        self.push_undo("add texture")
        self.doc.tex_id(name.strip())
        self.refresh_tree()
        self.log("Added texture '%s'." % name.strip())

    def add_primitive_dialog(self, kind):
        import wr_primitives as PR
        if kind in PR.KINDS:
            return self._add_param_primitive(kind)
        name = simpledialog.askstring(
            "Add %s" % kind, "Object name:",
            initialvalue=self.doc.unique_object_name(kind.capitalize(), stem=True))
        if not name:
            return
        self.push_undo("add")
        tex = self.doc.textures[0] if self.doc.textures else "white"
        o = self.doc.add_primitive(kind, name, 0, 5, 0, 5, tex=tex)
        self._select_new(o)
        self.log("Added %s '%s'." % (kind, name))

    def _add_param_primitive(self, kind):
        import wr_primitives as PR
        import wr_meshedit as ME
        _fn, params = PR.KINDS[kind]
        mem = self._load_cfg_value("prim_" + kind.replace(" ", "_"), {}, want=dict) or {}
        rows = [("name", "Name", "str",
                 self.doc.unique_object_name(kind.title().replace(" ", ""), stem=True), None)]
        size_keys = ("w", "h", "d", "r", "height", "width", "depth", "size", "thickness")
        dflts = {key: dflt for key, _l, dflt in params}
        for key, label, dflt in params:
            got = mem.get(key, dflt)
            if key in size_keys:
                try:
                    if float(got) <= 0:
                        got = dflt
                except (TypeError, ValueError):
                    got = dflt
            rows.append((key, label, "int" if isinstance(dflt, int) else "float", got, None))
        rows.append((None, "Texture size: world units one texture repeat covers.\n"
                           "0 = the whole picture on every side (doors, signs).\n"
                           "The mesh is placed on the surface in the middle of the view, snapped to the grid.",
                     "note", None, None))
        rows.append(("texsize", "Texture size (units)", "float", float(mem.get("texsize", 4.0)), None))
        vals = self._form("Add %s" % kind, rows)
        if not vals or not str(vals.get("name") or "").strip():
            return
        bad = [k for k in dflts if k in size_keys and float(vals.get(k) or 0) <= 0]
        if bad:
            names = ", ".join(lbl for k, lbl, _d in params if k in bad)
            if not messagebox.askyesno(
                    "Size is 0",
                    "%s is 0 (or less).\n\nA %s with a 0 size is flat or a single point, so it is "
                    "invisible in the viewport and in the game.\n\nUse the default size instead?"
                    % (names, kind)):
                return
            for k in bad:
                vals[k] = dflts[k]
        try:
            self._save_cfg_value("prim_" + kind.replace(" ", "_"),
                                 {k: vals[k] for k in vals if k != "name"})
        except Exception:
            pass
        v, f = PR.build(kind, **vals)
        if not v or not f:
            self.log("Nothing to build with those values.")
            return
        step = float(getattr(self, "snap", 1.0) or 1.0)
        hit = self._surface_under_view()
        if hit is not None:
            fx, _y, fz = GF.snap_point(self, hit, step, (0, 2))
            fy = hit[1] - min(p[1] for p in v)
        else:
            fx, fy, fz = GF.snap_point(self, self.vp.cam.focus, step)
        v = [(x + fx, y + fy, z + fz) for x, y, z in v]
        self.push_undo("add")
        tex = self.doc.textures[0] if self.doc.textures else "white"
        o = core.EdObject(self.doc.unique_object_name(vals["name"].strip()), v, list(f),
                          [(0.0, 0.0)], tex_id=self.doc.tex_id(tex))
        self._prim_uvs(o, vals)
        self.doc.objects.append(o)
        self.doc.mark_geometry_dirty()
        self.prim_remember(o, kind, vals)
        self.grid_new_object(o)
        self._select_new(o)
        self.log("Added %s '%s' (%d faces) at %.1f %.1f %.1f - Tab to edit its faces."
                 % (kind, o.name, len(o.faces), fx, fy, fz))

    def _surface_under_view(self, x=None, y=None):
        vp = self.vp
        try:
            (ox, oy, oz), (dx, dy, dz) = vp._screen_ray(vp.winfo_width() / 2.0 if x is None else x,
                                                        vp.winfo_height() / 2.0 if y is None else y)
        except Exception:
            return None
        best = None
        inv = [1.0 / c if abs(c) > 1e-12 else 1e30 for c in (dx, dy, dz)]
        o3 = (ox, oy, oz)
        for o in self.doc.objects:
            if o.is_domain or getattr(o, "helper", False) or not o.faces or not o.verts:
                continue
            lo, hi = o.bbox()
            t0, t1 = 0.0, best if best is not None else 1e30
            ok = True
            for i in range(3):
                a = (lo[i] - o3[i]) * inv[i]
                b = (hi[i] - o3[i]) * inv[i]
                if a > b:
                    a, b = b, a
                t0 = max(t0, a)
                t1 = min(t1, b)
                if t0 > t1:
                    ok = False
                    break
            if not ok:
                continue
            V = o.verts
            for f in o.faces:
                ax, ay, az = V[f[0]]
                bx, by, bz = V[f[1]]
                cx, cy, cz = V[f[2]]
                e1 = (bx - ax, by - ay, bz - az)
                e2 = (cx - ax, cy - ay, cz - az)
                px = dy * e2[2] - dz * e2[1]
                py = dz * e2[0] - dx * e2[2]
                pz = dx * e2[1] - dy * e2[0]
                det = e1[0] * px + e1[1] * py + e1[2] * pz
                if abs(det) < 1e-9:
                    continue
                idet = 1.0 / det
                sx, sy, sz = ox - ax, oy - ay, oz - az
                u = (sx * px + sy * py + sz * pz) * idet
                if u < 0.0 or u > 1.0:
                    continue
                qx = sy * e1[2] - sz * e1[1]
                qy = sz * e1[0] - sx * e1[2]
                qz = sx * e1[1] - sy * e1[0]
                w = (dx * qx + dy * qy + dz * qz) * idet
                if w < 0.0 or u + w > 1.0:
                    continue
                t = (e2[0] * qx + e2[1] * qy + e2[2] * qz) * idet
                if t > 1e-4 and (best is None or t < best):
                    best = t
        if best is None:
            return None
        return (ox + dx * best, oy + dy * best, oz + dz * best)

    def import_obj_dialog(self):
        path = filedialog.askopenfilename(
            title="Import mesh",
            filetypes=[("Mesh files", "*.obj *.fbx"),
                       ("Wavefront OBJ", "*.obj"),
                       ("Autodesk FBX", "*.fbx"),
                       ("All files", "*.*")])
        if not path:
            return
        try:
            import wr_meshimport as MI
        except Exception as e:
            messagebox.showerror("Import failed", "Cannot load the importer:\n%s" % e)
            return
        try:
            mesh = MI.load_mesh(path)
        except Exception as e:
            messagebox.showerror("Import failed", "%s\n\n%s"
                                 % (e, traceback.format_exc()))
            return
        if not mesh.verts or not mesh.faces:
            messagebox.showerror("Import failed", "No geometry in that file.")
            return

        mats = [m for m in dict.fromkeys(mesh.face_mats) if m]
        want = mesh.texture_names
        have = set(t.lower() for t in self.doc.textures)
        missing = [t for t in want if t.lower() not in have]
        lines = [MI.mesh_stats(mesh)]
        if mats:
            lines.append("Materials: " + ", ".join(
                ("%s -> %s" % (m, mesh.materials.get(m, m)))
                for m in mats[:5])
                + (" …" if len(mats) > 5 else ""))
        if missing:
            lines.append("Not in this level yet: " + ", ".join(missing[:5])
                         + (" …" if len(missing) > 5 else ""))
        _fit = MI.fit_scale(mesh, 40.0)
        vals = self._form("Import mesh", [
            (None, "\n".join(lines), "note", None, None),
            ("name", "Object name", "str",
             self.doc.unique_object_name(mesh.name, stem=True), None),
            (None, "Blender and Max are Z-up; the engine is Y-up. Turn this\n"
                   "off only if the mesh comes in lying on its side.",
             "note", None, None),
            ("swapyz", "Convert Z-up to Y-up", "bool", False, None),
            (None, "Scale %.3g makes it about 40 units across, which is a\n"
                   "room. 1 keeps the file's own units." % (_fit or 1.0),
             "note", None, None),
            ("scale", "Scale", "float", 1.0, None),
            ("keepmats", "Keep per-face materials", "bool", True, None),
        ])
        if not vals:
            return
        MI.transform(mesh, scale=float(vals["scale"] or 1.0),
                     swap_yz=bool(vals["swapyz"]))
        if not vals["keepmats"]:
            mesh.face_mats = [None] * len(mesh.faces)
        self.push_undo("import mesh")
        tex = self.doc.textures[0] if self.doc.textures else "white"
        o = self.doc.add_mesh_import(mesh, name=str(vals["name"]).strip() or None,
                                     tex=tex)
        if o is None:
            messagebox.showerror("Import failed", "No geometry found.")
            return
        hit = self._surface_under_view()
        if hit is not None and o.verts:
            lo, hi = o.bbox()
            step = float(getattr(self, "snap", 1.0) or 1.0)
            at = GF.snap_point(self, hit, step, (0, 2))
            cx = at[0] - (lo[0] + hi[0]) * 0.5
            cz = at[2] - (lo[2] + hi[2]) * 0.5
            o.translate(cx, hit[1] - lo[1], cz)
        ntex = len(set(o.face_tex_ids)) if o.face_tex_ids else 1
        nv, nf = len(o.verts), len(o.faces)
        pieces = [o]
        if core.needs_engine_split(o):
            if messagebox.askyesno(
                    "Mesh too big for one object",
                    "%s has %d faces / %d drawn vertices.\n\nThe engine draws at most 5000 "
                    "vertices per object, and a lightmap bake adds more. Split it into "
                    "pieces of up to %d faces? (Recommended)"
                    % (o.name, nf, core._object_draw_verts(o), core.SPLIT_MAX_FACES)):
                pieces = core.split_for_engine(self.doc, o)
        self.selected = list(pieces)
        self._select_new(pieces[-1])
        self.selected = list(pieces)
        self.refresh_tree()
        self.vp.invalidate_textures()
        self.vp.frame_selection()
        self.log("Imported '%s': %d verts, %d faces, %d texture%s%s."
                 % (o.name, nv, nf, ntex, "" if ntex == 1 else "s",
                    (" - split into %d objects" % len(pieces)) if len(pieces) > 1 else ""))
        if missing:
            self.log("  added texture slot(s): %s" % ", ".join(missing))


    def _form(self, title, fields, side_help=False):
        win = tk.Toplevel(self.root)
        win.title(title)
        win.configure(bg=THEME["bg_panel"])
        win.transient(self.root)
        win.resizable(True, True)
        frm = ttk.Frame(win)
        frm.pack(fill="both", expand=True, padx=10, pady=8)
        frm.columnconfigure(1, weight=1)

        vars_ = {}
        r = 0
        tip, helps = "", []

        def helped(text, *ws):
            if side_help:
                helps.append(text)
                for w_ in ws:
                    for ev_ in ("<Enter>", "<FocusIn>"):
                        w_.bind(ev_, lambda _e, s=text: side.configure(text=s), add="+")

        if side_help:
            box = ttk.Frame(frm)
            box.grid(row=0, column=2, rowspan=99, sticky="nw", padx=(18, 0))
            side = ttk.Label(box, font=THEME["font_small"],
                             foreground=THEME["fg_dim"], justify="left")
            side.pack(anchor="nw")
        for key, label, kind, default, opts in fields:
            if kind == "note" and side_help:
                tip = label
                continue
            if kind == "note":
                ttk.Label(frm, text=label, font=THEME["font_small"],
                          foreground=THEME["fg_dim"], justify="left").grid(
                    row=r, column=0, columnspan=2, sticky="w", pady=(4, 2))
                r += 1
                continue
            if kind == "bool":
                v = tk.BooleanVar(value=bool(default))
                w = ttk.Checkbutton(frm, text=label, variable=v)
                w.grid(row=r, column=0, columnspan=2, sticky="w", pady=2)
                helped(tip, w)
                vars_[key] = (v, kind)
                r += 1
                continue
            name = ttk.Label(frm, text=label)
            name.grid(row=r, column=0, sticky="w", pady=2, padx=(0, 8))
            v = tk.StringVar(value=str(default))
            if kind == "choice":
                _vals = list(opts or ())
                _w = min(60, max(20, max((len(str(x)) for x in _vals),
                                         default=20) + 2))
                w = ttk.Combobox(frm, textvariable=v, values=_vals,
                                 width=_w, state="readonly")
            else:
                w = tk.Entry(frm, textvariable=v, width=22,
                             bg=THEME["bg_field"], fg=THEME["fg_text"],
                             insertbackground=THEME["fg_text"])
            w.grid(row=r, column=1, sticky="we", pady=2)
            helped(tip, name, w)
            vars_[key] = (v, kind)
            r += 1
        if helps:
            wide = high = 0
            for s in helps:
                side.configure(text=s)
                wide = max(wide, side.winfo_reqwidth())
                high = max(high, side.winfo_reqheight())
            box.configure(width=wide, height=high)
            box.pack_propagate(False)
            side.configure(text=helps[0])

        out = {}
        state = {"ok": False}

        def _ok(_e=None):
            try:
                for k, (v, kind) in vars_.items():
                    raw = v.get()
                    if kind == "float":
                        out[k] = float(raw)
                    elif kind == "int":
                        out[k] = int(float(raw))
                    elif kind == "bool":
                        out[k] = bool(raw)
                    else:
                        out[k] = str(raw).strip()
            except ValueError as ex:
                messagebox.showerror("Invalid value", str(ex), parent=win)
                return
            state["ok"] = True
            win.destroy()

        def _cancel(_e=None):
            win.destroy()

        btns = ttk.Frame(frm)
        btns.grid(row=r, column=0, columnspan=2, sticky="we", pady=(10, 0))
        ttk.Button(btns, text="OK", command=_ok).pack(side="right", padx=2)
        ttk.Button(btns, text="Cancel", command=_cancel).pack(side="right", padx=2)
        win.bind("<Return>", _ok)
        win.bind("<Escape>", _cancel)
        win.update_idletasks()
        try:
            x = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_width()) // 2
            y = self.root.winfo_rooty() + 120
            win.geometry("+%d+%d" % (max(0, x), max(0, y)))
        except Exception:
            pass
        win.grab_set()
        win.focus_set()
        self.root.wait_window(win)
        return out if state["ok"] else None

    def _sel_objects(self, need=1, what="object"):
        objs = [e for e in self.selected_entities()
                if isinstance(e, core.EdObject)]
        if len(objs) < need:
            messagebox.showinfo(
                "Nothing to work on",
                "Select at least %d %s%s first."
                % (need, what, "" if need == 1 else "s"))
            return None
        return objs

    def _after_geometry_change(self, msg, select=None):
        self.doc.dirty = True
        self.refresh_tree()
        if select is not None:
            self.selected = list(select)
            self.selection = self.selected[-1] if self.selected else None
        self.build_inspector()
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        self.log(msg)

    def array_dialog(self):
        objs = self._sel_objects(1)
        if not objs:
            return
        vals = self._form("Array", [
            (None, "Duplicate the selection along an axis.\n"
                   "Leave spacing blank to butt copies edge to edge.",
             "note", None, None),
            ("axis",   "Axis",              "choice", "x", ("x", "y", "z")),
            ("count",  "Count (incl. original)", "int", 4, None),
            ("spacing", "Spacing (blank = size)", "str", "", None),
            (None, "Optional second axis makes a grid:", "note", None, None),
            ("axis2",  "2nd axis",          "choice", "(none)",
             ("(none)", "x", "y", "z")),
            ("count2", "2nd count",         "int", 1, None),
            ("spacing2", "2nd spacing (blank = size)", "str", "", None),
        ])
        if not vals:
            return
        sp = vals["spacing"].strip()
        sp2 = vals["spacing2"].strip()
        axis2 = vals["axis2"] if vals["axis2"] in ("x", "y", "z") else None
        try:
            spacing = float(sp) if sp else None
            spacing2 = float(sp2) if sp2 else 0.0
        except ValueError:
            messagebox.showerror("Array", "Spacing must be a number (or blank).")
            return
        if vals["count"] < 1 or vals["count"] > 4000:
            messagebox.showerror("Array", "Count must be between 1 and 4000.")
            return
        self.push_undo("array")
        made = core.array_objects(self.doc, objs, axis=vals["axis"],
                                  count=vals["count"], spacing=spacing,
                                  axis2=axis2, count2=vals["count2"],
                                  spacing2=spacing2)
        if not made:
            self.log("Array: nothing to do (count 1).")
            return
        self._after_geometry_change(
            "Array: %d copy/copies of %d object(s) along %s%s."
            % (len(made), len(objs), vals["axis"],
               (" x %s" % axis2) if axis2 else ""),
            select=made)

    def place_copies_dialog(self):
        objs = self._sel_objects(1)
        if not objs:
            return
        lo, hi = core.objects_bbox(objs)
        vals = self._form("Place N copies", [
            (None, "Quick array. Spacing defaults to the selection's own\n"
                   "size on that axis, so copies land edge to edge.",
             "note", None, None),
            ("n",    "How many COPIES", "int", 3, None),
            ("axis", "Along axis",      "choice", "x", ("x", "y", "z")),
            ("spacing", "Spacing (blank = size)", "str", "", None),
        ])
        if not vals or vals["n"] < 1:
            return
        sp = vals["spacing"].strip()
        try:
            spacing = float(sp) if sp else None
        except ValueError:
            messagebox.showerror("Place copies", "Spacing must be a number.")
            return
        self.push_undo("place copies")
        made = core.array_objects(self.doc, objs, axis=vals["axis"],
                                  count=vals["n"] + 1, spacing=spacing)
        self._after_geometry_change(
            "Placed %d copy/copies along %s." % (len(made), vals["axis"]),
            select=made)

    def mirror_dialog(self):
        objs = self._sel_objects(1)
        if not objs:
            return
        lo, hi = core.objects_bbox(objs)
        cen = [(lo[k] + hi[k]) * 0.5 for k in range(3)]
        vals = self._form("Mirror", [
            (None, "Mirroring reverses face winding, so normals are flipped\n"
                   "back automatically - the copy stays solid, not inside out.",
             "note", None, None),
            ("axis",  "Across axis", "choice", "x", ("x", "y", "z")),
            ("pivot", "Pivot",       "choice", "Selection centre",
             ("Selection centre", "Each object's own origin",
              "World origin (0,0,0)", "Custom value…")),
            ("value", "Custom pivot value", "str", round(cen[0], 3), None),
            ("copy",  "Keep the originals (mirror a COPY)", "bool", True, None),
        ])
        if not vals:
            return
        axis = vals["axis"]
        ai = {"x": 0, "y": 1, "z": 2}[axis]
        pivot = None
        pivot_mode = "selection"
        if vals["pivot"].startswith("Each"):
            pivot_mode = "each"
        elif vals["pivot"].startswith("World"):
            pivot = (0.0, 0.0, 0.0)
        elif vals["pivot"].startswith("Custom"):
            try:
                p = [0.0, 0.0, 0.0]
                p[ai] = float(vals["value"])
                pivot = tuple(p)
            except ValueError:
                messagebox.showerror("Mirror", "Custom pivot must be a number.")
                return
        self.push_undo("mirror")
        done = core.mirror_objects(self.doc, objs, axis=axis, pivot=pivot,
                                   copy=bool(vals["copy"]),
                                   pivot_mode=pivot_mode)
        self._after_geometry_change(
            "Mirrored %d object(s) across %s%s (normals flipped)."
            % (len(done), axis.upper(), " as copies" if vals["copy"] else ""),
            select=done)

    def align_dialog(self):
        ents = [e for e in self.selected_entities()
                if isinstance(e, (core.EdObject, core.EdSnia, core.EdLight))]
        if len(ents) < 2:
            messagebox.showinfo("Align", "Select two or more items to align.")
            return
        active = self.selection if self.selection in ents else None
        vals = self._form("Align", [
            (None, "Align on one axis. 'Active' is the item you selected\n"
                   "last (%s)." % (getattr(active, "name", "none"),),
             "note", None, None),
            ("axis", "Axis",     "choice", "x", ("x", "y", "z")),
            ("mode", "Edge",     "choice", "center", ("min", "center", "max")),
            ("ref",  "Align to", "choice", "Active item",
             ("Active item", "Selection bounds")),
        ])
        if not vals:
            return
        ref = active if vals["ref"].startswith("Active") else None
        if ref is None and vals["ref"].startswith("Active"):
            messagebox.showinfo("Align", "No active item - using selection bounds.")
        self.push_undo("align")
        n = core.align_objects(self.doc, ents, axis=vals["axis"],
                               mode=vals["mode"], ref=ref)
        self._after_geometry_change(
            "Aligned %d item(s): %s %s." % (n, vals["axis"].upper(), vals["mode"]))

    def set_origin_dialog(self):
        objs = self._sel_objects(1)
        if not objs:
            return
        vals = self._form("Set origin", [
            (None, "The origin is the pivot Array, Mirror and Rotate work\n"
                   "about. It is an editor-side value - the .lg format stores\n"
                   "level vertices in world space and has nowhere to put it.",
             "note", None, None),
            ("mode", "Set to", "choice", "Bounding-box centre",
             ("Bounding-box centre", "Geometry (vertex centroid)",
              "World origin (0,0,0)", "Base (bottom centre)",
              "Clear (use bbox centre)")),
        ])
        if not vals:
            return
        self.push_undo("set origin")
        m = vals["mode"]
        for o in objs:
            if m.startswith("Geometry"):
                o.set_origin("geometry")
            elif m.startswith("World"):
                o.set_origin("world")
            elif m.startswith("Base"):
                lo, hi = o.bbox()
                o.set_origin("point", ((lo[0] + hi[0]) * 0.5, lo[1],
                                       (lo[2] + hi[2]) * 0.5))
            elif m.startswith("Clear"):
                o.set_origin("clear")
            else:
                o.set_origin("bbox")
        self.doc.dirty = True
        self.build_inspector()
        self.vp.request_redraw()
        self.log("Origin set on %d object(s): %s" % (len(objs), m))

    def snap_to_active_dialog(self):
        ents = [e for e in self.selected_entities()
                if isinstance(e, (core.EdObject, core.EdSnia, core.EdLight))]
        active = self.selection
        if len(ents) < 2 or active is None:
            messagebox.showinfo(
                "Snap to active",
                "Select the items to move, then Ctrl-click the target LAST "
                "(it becomes the active item).")
            return
        vals = self._form("Snap selection to active", [
            (None, "Moves everything else onto '%s'.\n"
                   "Object-to-object, so it works on surfaces that don't\n"
                   "sit on round numbers." % getattr(active, "name", "?"),
             "note", None, None),
            ("mode", "Placement", "choice", "base",
             ("center", "base", "top", "min_x", "max_x", "min_z", "max_z")),
            ("gap",  "Gap",       "float", 0.0, None),
        ])
        if not vals:
            return
        self.push_undo("snap to active")
        n = core.snap_to_active(self.doc, ents, active, mode=vals["mode"],
                                gap=vals["gap"])
        self._after_geometry_change(
            "Snapped %d item(s) to '%s' (%s)."
            % (n, getattr(active, "name", "?"), vals["mode"]))

    def recalc_normals_selected(self):
        objs = self._sel_objects(1)
        if not objs:
            return
        self.push_undo("recalculate normals")
        n = core.recalc_normals(self.doc, objs)
        if not n:
            self.log("Normals: already outward on %d object(s)." % len(objs))
            self.vp.request_redraw()
            return
        self._after_geometry_change(
            "Recalculated normals: %d face(s) flipped across %d object(s)."
            % (n, len(objs)))

    def join_selected(self):
        if self.face_mode and self.face_parts():
            return self.face_merge()
        sel = self._sel_objects(2, "mesh")
        if not sel:
            return
        groups = core.join_groups(sel)
        doms = [g[0] for g in groups if g[0].is_domain]
        groups = [g for g in groups if not g[0].is_domain]
        joinable = [g for g in groups if len(g) >= 2]
        left = [g[0] for g in groups if len(g) < 2] + doms
        if not joinable:
            lines = ["  %s: %s" % (o.name, core.join_kind_text(o)) for o in sel[:12]]
            messagebox.showinfo(
                "Join objects",
                "Nothing to join: no two selected objects are the same kind.\n\n"
                "Join only merges meshes with the same name tags (&nc, &fl, ...), "
                "FC flag and collision, so a no-collision part does not become "
                "solid and a solid part does not lose collision. Domains are "
                "never joined (each one is its own trigger volume).\n\n"
                + "\n".join(lines))
            return
        objs = [o for g in joinable for o in g]
        kinds = ""
        if len(joinable) > 1 or left:
            kinds = ("\n\nThe selection has different kinds of objects, so it "
                     "becomes %d merged object%s:\n" % (len(joinable), "" if len(joinable) == 1 else "s")
                     + "\n".join("  %d x %s (%s)" % (len(g), g[0].name, core.join_kind_text(g[0]))
                                 for g in joinable))
            if left:
                kinds += ("\nLeft as they are: %s%s"
                          % (", ".join(o.name for o in left[:6]),
                             " ..." if len(left) > 6 else ""))
        nv = sum(len(o.verts) for o in objs)
        nf = sum(len(o.faces) for o in objs)
        mats = set()
        for o in objs:
            base = o.global_tex_id if o.global_tex_id is not None else o.tex_id
            for fi in range(len(o.faces)):
                t = (o.face_tex_ids[fi]
                     if (o.face_tex_ids and fi < len(o.face_tex_ids)
                         and o.face_tex_ids[fi] is not None) else base)
                t2 = o.face_tex2[fi] if (o.face_tex2
                                         and fi < len(o.face_tex2)) else None
                mats.add((t, t2))
        warn = ""
        if len(mats) > core.MAX_TEXTURE_RUNS:
            warn += ("\n\nWARNING: that is %d different materials, so the "
                     "merged mesh needs %d texture runs. The engine draws "
                     "runs 0 to 6 and returns on the rest, so %d of them "
                     "would never appear."
                     % (len(mats), len(mats), len(mats) - core.MAX_TEXTURE_RUNS))
        elif len(mats) > core.SHIPPED_MAX_RUNS:
            warn += ("\n\nNote: %d different materials, so %d texture runs. "
                     "No shipped mesh has more than %d."
                     % (len(mats), len(mats), core.SHIPPED_MAX_RUNS))
        if nv > core.SHIPPED_MAX_VERTS or nf > core.SHIPPED_MAX_FACES:
            warn += ("\n\nNote: %d vertices and %d triangles. The biggest "
                     "shipped mesh is %d / %d."
                     % (nv, nf, core.SHIPPED_MAX_VERTS, core.SHIPPED_MAX_FACES))
        pages = set((o.lm_tex_id, o.lm_tex_name) for o in objs)
        if len(pages) > 1:
            warn += ("\n\nThese meshes use %d different lightmap pages, so "
                     "the bake cannot be merged with them - the result will "
                     "need re-baking." % len(pages))
        scripts = set((o.script or "") for o in objs)
        if len(scripts) > 1:
            warn += ("\n\nThe objects have %d different scripts; each merged "
                     "object keeps the script of its first object."
                     % len(scripts))
        if not messagebox.askyesno(
                "Join objects",
                "Merge %d objects?%s\n\n"
                "The originals are replaced. Extra texture passes of all of "
                "them are combined on the result.%s"
                % (len(objs), kinds, warn)):
            return
        self.push_undo("join")
        made = []
        logs = []
        for g in joinable:
            merged, had_lm = core.join_objects(self.doc, g)
            if merged is None:
                continue
            made.append(merged)
            runs = len(core._face_runs_mtl(merged))
            logs.append("Joined %d objects into '%s' (%d verts, %d tris, %d texture run%s)."
                        % (len(g), merged.name, len(merged.verts), len(merged.faces),
                           runs, "" if runs == 1 else "s"))
            if getattr(core.join_objects, "lightmap_merged", False):
                logs.append("  the lightmap came along: %d atlas UVs, every face "
                            "still on the patch it was baked onto."
                            % len(merged.lm_uv_points))
            elif had_lm:
                logs.append("  lightmap dropped (the sources did not share one "
                            "page) - re-bake.")
        if not made:
            self.log("Join: nothing merged.")
            return
        for _o, sev, msg in core.engine_limits_report(self.doc):
            if _o in made:
                logs.append("  %s: %s %s" % (_o.name, "!!" if sev == "error" else "note:", msg))
        if nf > core.SHIPPED_MAX_FACES:
            logs.insert(0, "  If the sides are flat, Shape > More tools > Merge flat faces takes out the "
                           "triangles they do not need.")
        if left:
            logs.append("Not joined (different kind or domain): %s"
                        % ", ".join(o.name for o in left[:8]))
        for ln in logs[:-1]:
            self.log(ln)
        self._after_geometry_change(logs[-1], select=made)

    def regroup_selected(self):
        objs = self._sel_objects(1, "mesh")
        if not objs:
            return
        self.push_undo("regroup")
        made, msg = core.regroup_pieces(self.doc, objs)
        if not made:
            self.log("Regroup: " + (msg or "nothing changed."))
            messagebox.showinfo("Regroup pieces", msg or "Nothing changed.")
            return
        lm = sum(1 for m in made if m.lm_face_uvs and len(m.lm_face_uvs) == len(m.faces))
        for m in made:
            lo, hi = m.bbox()
            self.log("  %s: %d tris, %.0f x %.0f x %.0f, lightmap %s"
                     % (m.name, len(m.faces), hi[0] - lo[0], hi[1] - lo[1],
                        hi[2] - lo[2],
                        "kept" if m.lm_face_uvs and len(m.lm_face_uvs) == len(m.faces)
                        else "none"))
            for _o, sev, emsg in core.engine_limits_report(self.doc):
                if _o is m:
                    self.log("    %s %s" % ("!!" if sev == "error" else "note:", emsg))
        self._after_geometry_change(
            "Regrouped into %d piece%s (lightmap kept on %d). Each building is now "
            "one object; click it to select it."
            % (len(made), "" if len(made) == 1 else "s", lm),
            select=made)

    def separate_selected(self):
        return self.separate_dialog()

    def _separate_by_shells(self):
        objs = self._sel_objects(1, "mesh")
        if not objs:
            return
        preview = sum(max(0, len(core.connected_shells(o)) - 1) for o in objs)
        if preview == 0:
            messagebox.showinfo(
                "Separate",
                "Every selected object is already a single connected shell.\n\n"
                "Shells are found by shared VERTEX INDEX, so pieces that only "
                "touch in space are already separate - and a mesh whose "
                "duplicate corner vertices were never welded may split into "
                "more pieces than it looks like it should.")
            return
        self.push_undo("separate")
        made = []
        for o in list(objs):
            made += core.separate_object(self.doc, o)
        self._after_geometry_change(
            "Separated into %d object(s)." % len(made), select=made)

    def _fill_geometry_menu(self, gm):
        gm.add_command(label="Prefabs and parts\u2026", command=self.parts_dialog)
        gm.add_command(label="Save selection as prefab\u2026", command=self.prefab_save_dialog)
        gm.add_separator()
        gm.add_command(label="Stretch / resize to exact size…", command=self.stretch_dialog)
        gm.add_command(label="Boolean: subtract (last selected cuts the others)…",
                       command=lambda: self.csg_dialog("subtract"))
        gm.add_command(label="Boolean: union…", command=lambda: self.csg_dialog("union"))
        gm.add_command(label="Boolean: intersect…", command=lambda: self.csg_dialog("intersect"))
        gm.add_command(label="Cut out a shape (click its corners)…", command=self.cut_dialog)
        gm.add_command(label="Separate (loose parts / nearby / grid)…", command=self.separate_dialog)
        self.fill_mesh_ops_menu(gm)
        gm.add_separator()
        gm.add_command(label="Array…", command=self.array_dialog)
        gm.add_command(label="Place N copies…", command=self.place_copies_dialog)
        gm.add_command(label="Mirror…", command=self.mirror_dialog)
        gm.add_separator()
        gm.add_command(label="Align…", command=self.align_dialog)
        gm.add_command(label="Snap selection to active…",
                       command=self.snap_to_active_dialog)
        gm.add_command(label="Set origin…", command=self.set_origin_dialog)
        gm.add_command(label="Set rotation to zero (placed actors)", command=self.straighten_selected)
        gm.add_command(label="Straighten to the grid", command=self.grid_straighten)
        gm.add_command(label="Plain colour\u2026", command=lambda: self.plain_color_dialog())
        gm.add_command(label="Fit texture to sides\u2026", command=self.fit_texture_dialog)
        gm.add_command(label="Fix stretched texture\u2026", command=self.unstretch_dialog)
        gm.add_command(label="Object flags (glass, glow, player wall, moving texture)\u2026",
                       command=self.flags_dialog)
        gm.add_separator()
        gm.add_command(label="Recalculate normals (outward)",
                       command=self.recalc_normals_selected)
        gm.add_command(label="Flip normals (selection)",
                       command=self.flip_normals_selected)
        gm.add_separator()
        gm.add_command(label="Join selected objects (or picked faces) into one", command=self.join_selected)
        gm.add_command(label="Separate by loose parts",
                       command=self.separate_selected)
        gm.add_command(label="Regroup pieces into buildings (whole connected parts)",
                       command=self.regroup_selected)
        gm.add_separator()
        gm.add_command(label="Subdivide…", command=self.subdivide_dialog)
        gm.add_command(label="New terrain grid…",
                       command=self.terrain_add_dialog)
        gm.add_separator()
        gm.add_command(label="UV editor…", command=self.uv_editor)
        gm.add_command(label="Tidy texture runs",
                       command=self.tidy_runs_selected)

    def flip_normals_selected(self):
        objs = self._sel_objects(1)
        if not objs:
            return
        self.push_undo("flip normals")
        for o in objs:
            o.flip_normals()
            o.edited = True
            o.raw_bytes = None
        self.doc.mark_geometry_dirty()
        self._after_geometry_change("Flipped normals on %d object(s)." % len(objs))


    def select_by_pattern_dialog(self):
        vals = self._form("Select by name", [
            (None, "Wildcards: *  ?  [abc]\n"
                   "e.g.  &dom_ai_*    Actor_flame_*    *_lod?\n"
                   "A pattern with no wildcard is matched as a substring.",
             "note", None, None),
            ("pattern", "Name pattern", "str", "&dom_ai_*", None),
            ("objects", "Objects (meshes + domains)", "bool", True, None),
            ("snias",   "SNIA instances",             "bool", True, None),
            ("lights",  "Lights",                     "bool", False, None),
            ("add",     "Add to the current selection", "bool", False, None),
        ])
        if not vals or not vals["pattern"]:
            return
        kinds = tuple(k for k, on in (("object", vals["objects"]),
                                      ("snia", vals["snias"]),
                                      ("light", vals["lights"])) if on)
        if not kinds:
            self.log("Select by name: no entity kinds ticked.")
            return
        hits = [h for h in core.select_by_pattern(self.doc, vals["pattern"], kinds=kinds) if shown(h)]
        if vals["add"]:
            cur = self.selected_entities()
            hits = cur + [h for h in hits if h not in cur]
        if not hits:
            self.log("Select by name: no match for %r." % vals["pattern"])
            return
        self.set_selection(hits)
        self.log("Selected %d item(s) matching %r." % (len(hits), vals["pattern"]))

    def select_by_texture_dialog(self):
        names = [t for t in self.doc.textures if t]
        cur = ""
        sel = [e for e in self.selected_entities() if isinstance(e, core.EdObject)]
        if sel:
            cur = self.doc.tex_name(sel[0].tex_id)
        vals = self._form("Select by texture", [
            (None, "Finds objects that use this texture on ANY pass or ANY\n"
                   "face - not just as their primary diffuse, so multi-\n"
                   "material walls are found too.", "note", None, None),
            ("tex", "Texture", "choice", cur or (names[0] if names else ""),
             names),
            ("add", "Add to the current selection", "bool", False, None),
        ])
        if not vals or not vals["tex"]:
            return
        hits = [h for h in core.select_by_texture(self.doc, vals["tex"]) if shown(h)]
        if vals["add"]:
            base = self.selected_entities()
            hits = base + [h for h in hits if h not in base]
        if not hits:
            self.log("Select by texture: nothing uses %r." % vals["tex"])
            return
        self.set_selection(hits)
        self.log("Selected %d object(s) using %r." % (len(hits), vals["tex"]))

    def preview_actor(self, actor_name, seq=None):
        import wr_animpreview as AP
        self.stop_preview(quiet=True)
        try:
            pv = AP.ActorPreview(self.doc, actor_name)
        except AP.PreviewUnavailable as ex:
            self.log("Cannot preview %s: %s" % (actor_name, ex))
            messagebox.showinfo("Preview animation",
                                "%s\n\n%s" % (actor_name, ex))
            return None
        fast = pv.attach_gl()
        self.anim_preview = pv
        self.anim_range = None
        self.set_preview_sequence(seq)
        _lo, _hi = self.anim_range or (pv.frame_min, pv.frame_max)
        self.anim_frame = _hi if self.anim_reverse else _lo
        pv.set_frame(self.anim_frame)
        self.vp.invalidate_display_lists()
        self.log("Preview %s - %s%s" % (actor_name, pv.summary(),
                                        "" if fast else
                                        "  (slow path: no NumPy/GL batching)"))
        self.play_preview(True)
        return pv

    def play_level_dialog(self):
        import wr_animpreview as AP
        every = [nm for nm, _n, _s in AP.animated_actors(self.doc)]
        if not every:
            messagebox.showinfo("Play every animation",
                                "Nothing in this level carries an animation "
                                "track.")
            return
        selfp = AP.self_playing_actors(self.doc)
        vals = self._form("Play every animation", [
            (None, "A `dynamic` actor starts its animation on load and\n"
                   "loops it unless its script says otherwise - both\n"
                   "[DYNAMIC] isStartAnim and isCycleAnim default to 1.\n"
                   "Those are the ones already moving in the level; a door\n"
                   "or a lift waits to be triggered.",
             "note", None, None),
            ("which", "Play", "choice",
             "Self-playing only (%d)" % len(selfp),
             ["Self-playing only (%d)" % len(selfp),
              "Every animated actor (%d)" % len(every)]),
            ("fps", "Frames per second", "float", float(self.anim_fps), None),
        ])
        if not vals:
            return
        only = vals["which"].startswith("Self")
        if only and not selfp:
            messagebox.showinfo(
                "Play every animation",
                "Nothing in this level plays on its own - every animated "
                "actor here waits to be triggered.")
            return
        self.stop_preview(quiet=True)
        pv = AP.LevelPreview(self.doc, only_self_playing=only)
        if not len(pv):
            messagebox.showinfo("Play every animation",
                                "None of them could be loaded:\n%s"
                                % "\n".join("%s: %s" % f
                                            for f in pv.failed[:6]))
            return
        pv.attach_gl()
        self.anim_preview = pv
        self.anim_range = None
        self.anim_fps = max(1.0, float(vals["fps"]))
        self.anim_frame = 0.0
        self.anim_loop = True
        self._pv_skip = None
        self.vp.invalidate_display_lists()
        self.log("Playing %s." % pv.summary())
        for nm, why in pv.failed[:4]:
            self.log("  skipped %s: %s" % (nm, why))
        self.play_preview(True)

    def set_preview_sequence(self, name):
        pv = self.anim_preview
        if pv is None:
            return
        self.anim_reverse = False
        if not name:
            self.anim_range = None
            if self.anim_use_file_fps:
                try:
                    r = pv.track_fps()
                except Exception:
                    r = None
                if r:
                    self.anim_fps = r
            return
        info = None
        try:
            info = pv.sequence_info(name)
        except Exception:
            info = None
        for nm, a, b in pv.sequences():
            if nm != name:
                continue
            self.anim_range = (a, b)
            if info and self.anim_use_file_fps and info.get("fps"):
                self.anim_fps = info["fps"]
            self.anim_reverse = bool(info and info.get("reverse"))
            start = b if self.anim_reverse else a
            self.anim_frame = start
            pv.set_frame(start)
            return
        self.anim_range = None

    def play_preview(self, on=True):
        pv = self.anim_preview
        if pv is None:
            return
        self.anim_playing = bool(on)
        if self._anim_job is not None:
            try:
                self.root.after_cancel(self._anim_job)
            except Exception:
                pass
            self._anim_job = None
        if self.anim_playing:
            self._anim_last = time.time()
            self._anim_job = self.root.after(16, self._anim_tick)
        self.vp.request_redraw()

    def _anim_tick(self):
        self._anim_job = None
        pv = self.anim_preview
        if pv is None or not self.anim_playing:
            return
        now = time.time()
        dt = min(0.25, max(0.0, now - self._anim_last))
        self._anim_last = now
        if hasattr(pv, "previews"):
            self.anim_frame = pv.step(dt, self.anim_fps)
            self.vp.request_redraw()
            self._anim_job = self.root.after(16, self._anim_tick)
            return
        lo, hi = self.anim_range or (pv.frame_min, pv.frame_max)
        span = max(1e-6, hi - lo)
        if getattr(self, "anim_reverse", False):
            f = self.anim_frame - dt * self.anim_fps
            if f < lo:
                if self.anim_loop:
                    f = hi - ((hi - f) % span)
                else:
                    f = lo
                    self.anim_playing = False
        else:
            f = self.anim_frame + dt * self.anim_fps
            if f > hi:
                if self.anim_loop:
                    f = lo + ((f - lo) % span)
                else:
                    f = hi
                    self.anim_playing = False
        self.anim_frame = pv.set_frame(f)
        if getattr(self, "_anim_slider", None) is not None:
            try:
                self._anim_slider.set(self.anim_frame)
            except Exception:
                pass
        self.vp.request_redraw()
        if self.anim_playing:
            self._anim_job = self.root.after(16, self._anim_tick)

    def scrub_preview(self, frame):
        pv = self.anim_preview
        if pv is None:
            return
        self.anim_frame = pv.set_frame(frame)
        self.vp.request_redraw()

    def stop_preview(self, quiet=False):
        pv = self.anim_preview
        self.anim_playing = False
        if self._anim_job is not None:
            try:
                self.root.after_cancel(self._anim_job)
            except Exception:
                pass
            self._anim_job = None
        self.anim_preview = None
        self.anim_range = None
        if pv is not None:
            try:
                pv.restore()
            except Exception:
                pass
            self.vp.invalidate_display_lists()
            self.vp.request_redraw()
            self._pv_skip = None
            if not quiet:
                self.log("Preview stopped - %s is back at its stored pose."
                         % pv.actor)

    def _preview_actor_for_selection(self):
        sel = getattr(self, "selection", None)
        if isinstance(sel, core.EdActorMesh):
            return sel.actor
        if isinstance(sel, core.EdSnia):
            tpl = (sel.tpl or "").strip()
            for am in (self.doc.actor_meshes or []):
                if am.actor == tpl or am.inst_name == sel.name:
                    return am.actor
            return tpl or None
        return None

    def preview_selected_actor(self):
        nm = self._preview_actor_for_selection()
        if not nm:
            self.log("Select an LPTA actor mesh or the SNIA that places it.")
            return
        self.preview_actor(nm)

    def animation_dialog(self):
        import wr_animpreview as AP
        rows = AP.animated_actors(self.doc)
        if not rows:
            messagebox.showinfo(
                "Preview animation",
                "Nothing in this level carries an animation track.\n\n"
                "An actor is animated when its template has a populated "
                "E8 02 list - doors, lifts, buttons, geysers. A static prop "
                "has none.")
            return
        win = tk.Toplevel(self.root)
        win.title("Animation preview")
        win.configure(bg=THEME["bg_panel"])
        frm = ttk.Frame(win)
        frm.pack(fill="both", expand=True, padx=10, pady=10)

        ttk.Label(frm, text="Animated actors in this level",
                  font=THEME["font_head"]).pack(anchor="w")
        lb = tk.Listbox(frm, height=min(12, len(rows)), width=52,
                        bg=THEME["bg_field"], fg=THEME["fg_text"],
                        selectbackground=THEME["accent"],
                        selectforeground=THEME["bg_main"],
                        font=THEME["font_small"], exportselection=False)
        for nm, n, seqs in rows:
            lb.insert("end", "%-22s %4d frames   %s"
                      % (nm, n, ", ".join(seqs) if seqs else "(unnamed)"))
        lb.pack(fill="both", expand=True, pady=(4, 6))
        lb.selection_set(0)

        seq_var = tk.StringVar(value="(whole track)")
        seq_box = ttk.Combobox(frm, textvariable=seq_var, state="readonly",
                               width=28)
        row2 = ttk.Frame(frm)
        row2.pack(fill="x")
        ttk.Label(row2, text="Sequence").pack(side="left")
        seq_box.pack(in_=row2, side="left", padx=(6, 0))

        def fill_seqs(_e=None):
            i = (lb.curselection() or [0])[0]
            names = ["(whole track)"] + list(rows[i][2])
            seq_box["values"] = names
            seq_var.set(names[1] if len(names) > 1 else names[0])
            _show_rate()

        def _show_rate(_e=None):
            i = (lb.curselection() or [0])[0]
            sq = seq_var.get()
            txt = ""
            try:
                import wranim as _WA
                import wr_keyframe as _KF
                src = getattr(self.doc, "_source_bytes", None)
                want = rows[i][0]
                for _nm, _cls, a, b in _KF.template_blocks(src or b""):
                    if _nm != want:
                        continue
                    for q in _WA.parse_sequences(src, (a, b)):
                        if sq.startswith("(") or q["name"] == sq:
                            txt += ("%s: %.0f frames in %.0f ms = %.2f fps%s\n"
                                    % (q["name"], q["span"], q["duration_ms"],
                                       q["fps"],
                                       "  (backwards)" if q["reverse"] else ""))
                    break
            except Exception:
                txt = ""
            rate_lbl.configure(text=txt.strip() or " ")

        rate_lbl = ttk.Label(frm, text=" ", font=THEME["font_small"],
                             foreground=THEME["fg_dim"], justify="left",
                             wraplength=430)
        rate_lbl.pack(anchor="w", pady=(2, 0))
        seq_box.bind("<<ComboboxSelected>>", _show_rate)
        fill_seqs()
        lb.bind("<<ListboxSelect>>", fill_seqs)

        sl = tk.Scale(frm, from_=0, to=100, orient="horizontal",
                      showvalue=True, resolution=0.5,
                      bg=THEME["bg_panel"], fg=THEME["fg_text"],
                      troughcolor=THEME["bg_field"],
                      highlightthickness=0, label="Frame",
                      command=lambda v: self.scrub_preview(float(v)))
        sl.pack(fill="x", pady=(6, 0))
        self._anim_slider = sl

        spd = ttk.Frame(frm)
        spd.pack(fill="x", pady=(4, 0))
        usefile = tk.BooleanVar(value=self.anim_use_file_fps)
        ttk.Checkbutton(spd, text="The file's own speed", variable=usefile,
                        command=lambda: setattr(self, "anim_use_file_fps",
                                                bool(usefile.get()))
                        ).pack(side="left")
        ttk.Label(spd, text="  or").pack(side="left")
        fps = tk.StringVar(value="%g" % self.anim_fps)
        e = ttk.Entry(spd, textvariable=fps, width=7)
        e.pack(side="left", padx=(6, 2))
        ttk.Label(spd, text="fps").pack(side="left", padx=(0, 10))
        loop = tk.BooleanVar(value=self.anim_loop)
        ttk.Checkbutton(spd, text="Loop", variable=loop,
                        command=lambda: setattr(self, "anim_loop",
                                                bool(loop.get()))
                        ).pack(side="left")
        ttk.Label(frm, text="Each sequence carries a duration in ms, and that "
                            "is its speed - a bigger number is slower. Only "
                            "155 of the 1155 shipped sequences run at 30 fps.",
                  font=THEME["font_small"], foreground=THEME["fg_dim"],
                  wraplength=430, justify="left").pack(anchor="w",
                                                       pady=(2, 0))

        def load(_e=None):
            i = (lb.curselection() or [0])[0]
            self.anim_use_file_fps = bool(usefile.get())
            try:
                self.anim_fps = max(0.1, float(fps.get()))
            except ValueError:
                self.anim_fps = 30.0
            self.anim_loop = bool(loop.get())
            nm = rows[i][0]
            sq = seq_var.get()
            pv = self.preview_actor(nm, None if sq.startswith("(") else sq)
            if pv is None:
                return
            fps.set("%g" % round(self.anim_fps, 2))
            lo, hi = self.anim_range or (pv.frame_min, pv.frame_max)
            sl.configure(from_=lo, to=hi)
            sl.set(hi if getattr(self, "anim_reverse", False) else lo)

        lb.bind("<Double-Button-1>", load)
        btns = ttk.Frame(frm)
        btns.pack(fill="x", pady=(8, 0))
        ttk.Button(btns, text="▶ Play", command=load).pack(side="left")
        ttk.Button(btns, text="⏸ Pause",
                   command=lambda: self.play_preview(False)).pack(
                       side="left", padx=4)
        ttk.Button(btns, text="■ Stop",
                   command=self.stop_preview).pack(side="left")
        ttk.Button(btns, text="Close",
                   command=win.destroy).pack(side="right")

        def on_close():
            self._anim_slider = None
            win.destroy()
        win.protocol("WM_DELETE_WINDOW", on_close)
        try:
            win.transient(self.root)
        except Exception:
            pass

    def _camera_path(self):
        ov = getattr(self, "_cine_override", None)
        if ov is not None:
            return ov
        doc = self.doc
        if doc is None:
            return None
        chunk = getattr(doc, "camera_chunk", None)
        cbytes = None
        if chunk is not None:
            try:
                cbytes = (chunk.to_bytes() if hasattr(chunk, "to_bytes")
                          else bytes(chunk))
            except Exception:
                cbytes = None
        key = (id(doc), id(chunk), len(cbytes) if cbytes else 0)
        if getattr(self, "_campath_key", None) == key:
            return self._campath
        path = None
        try:
            import wr_cinema as CN
            if cbytes:
                path = CN.read_camera_path(cbytes)
            if path is None:
                src = getattr(doc, "_source_bytes", None)
                if not src and getattr(doc, "source_path", None):
                    src = open(doc.source_path, "rb").read()
                if src:
                    path = CN.read_camera_path(src)
        except Exception:
            path = None
        self._campath_key = key
        self._campath = path
        return path

    def _cinematics(self):
        doc = self.doc
        if doc is None:
            return []
        if getattr(self, "_cins_key", None) == id(doc):
            return self._cins
        out = []
        try:
            import wr_cinema as CN
            src = getattr(doc, "_source_bytes", None)
            if not src and getattr(doc, "source_path", None):
                src = open(doc.source_path, "rb").read()
            out = CN.cinematics(doc, src)
        except Exception:
            out = []
        self._cins_key = id(doc)
        self._cins = out
        return out

    def cinema_goto(self, frame):
        path = self._camera_path()
        if not path:
            return False
        got = path.sample(float(frame))
        if not got:
            return False
        (ex, ey, ez), (tx, ty, tz) = got
        dx, dy, dz = ex - tx, ey - ty, ez - tz
        dist = math.sqrt(dx * dx + dy * dy + dz * dz)
        cam = self.vp.cam
        cam.focus = [tx, ty, tz]
        if dist > 1e-4:
            cam.dist = dist
            cam.pitch = math.asin(max(-1.0, min(1.0, dy / dist)))
            cam.yaw = math.atan2(dx, dz)
        cam.fov = float(path.fov or 60.0)
        self._cine_frame = float(frame)
        self.vp.request_redraw()
        return True

    def play_cinema(self, cin=None, on=True):
        if cin is not None:
            self._cine = cin
            self._cine_frame = cin.start
        if not getattr(self, "_cine", None):
            return
        self._cine_playing = bool(on)
        if on:
            self._cine_last = time.time()
            self._cine_tick()

    def stop_cinema(self, restore=True):
        self._cine_playing = False
        self._cine = None
        saved = getattr(self, "_cine_saved", None)
        if restore and saved is not None:
            cam = self.vp.cam
            cam.focus, cam.dist, cam.yaw, cam.pitch, cam.fov = saved
            self.vp.request_redraw()
        self._cine_saved = None

    def _cine_tick(self):
        if not getattr(self, "_cine_playing", False):
            return
        cin = getattr(self, "_cine", None)
        if cin is None:
            return
        now = time.time()
        dt = now - getattr(self, "_cine_last", now)
        self._cine_last = now
        f = getattr(self, "_cine_frame", cin.start) + dt * cin.fps()
        if f >= cin.end:
            if getattr(self, "anim_loop", True):
                f = cin.start
            else:
                f = cin.end
                self._cine_playing = False
        self.cinema_goto(f)
        sl = getattr(self, "_cine_slider", None)
        if sl is not None:
            try:
                sl.set(f)
            except Exception:
                pass
        if self._cine_playing:
            self.root.after(33, self._cine_tick)

    def add_cinema_dialog(self):
        import wr_cinema as CN
        doc = self.doc
        if doc is None:
            return
        src = getattr(doc, "_source_bytes", None)
        path = self._camera_path()
        lo, hi = path.frame_range() if path else (0.0, 60.0)
        names = [""] + sorted(
            {getattr(s, "name", "") for s in (doc.snias or [])
             if getattr(s, "name", "")})
        r = self._form("Add cinematic camera", [
            ("name", "Name", "str", CN._unique_cinema_name(doc), None),
            ("frames", "Length in frames", "int",
             "%d" % int(min(60, max(1, hi - lo)) or 60), None),
            ("ms", "Duration (ms)", "float", "2500", None),
            ("locks", "nmbLocks (0 plays at once)", "int", "1", None),
            ("trig", "Unlocked by (object's ON_COMPLETE)", "choice", "", names),
            ("note",
             ("This level HAS a camera path (%d keys, frames %.0f-%.0f); the "
              "new shot will slice it." % (len(path.eye), lo, hi)) if path else
             "This level has NO camera path, so one will be written: an orbit "
             "around the level centre. Every later cutscene shares it.",
             "note", "", None),
        ])
        if not r:
            return
        self.push_undo("add cinematic")
        sn, _tpl, made = CN.add_cinematic(
            doc, name=r["name"] or None, frames=max(1, int(r["frames"])),
            duration_ms=max(1.0, float(r["ms"])),
            nmb_locks=max(0, int(r["locks"])))
        self.log("Added cinematic %s (%s)"
                 % (sn.name, "new camera path written" if made
                    else "slicing the level's existing path"))
        trig = (r.get("trig") or "").strip()
        if trig:
            for other in (doc.snias or []):
                if getattr(other, "name", "") != trig:
                    continue
                other.script = CN.unlock_script(sn.name,
                                                getattr(other, "script", ""))
                doc.dirty = True
                self.log("  %s now unlocks it on ON_COMPLETE" % trig)
                break
        elif int(r["locks"]) > 0:
            self.log("  note: nmbLocks is %d - something must send\n"
                     "     it UNLOCK before it plays"
                     % int(r["locks"]))
        self._cins_key = None
        self._campath_key = None
        self.refresh_tree()
        self.vp.request_redraw()

    def cinema_dialog(self):
        import wr_cinema as CN
        path = self._camera_path()
        cins = self._cinematics()
        if not path:
            messagebox.showinfo(
                "Cinematic camera",
                "This level has no camera path.\n\n"
                "A cutscene camera lives in the level's single 03AC chunk - "
                "a base matrix, a field of view, and two splines (the eye and "
                "the point it looks at). Levels without a cutscene have no "
                "such chunk at all.")
            return
        lo, hi = path.frame_range()
        win = tk.Toplevel(self.root)
        win.title("Cinematic camera")
        win.configure(bg=THEME["bg_panel"])
        frm = ttk.Frame(win)
        frm.pack(fill="both", expand=True, padx=10, pady=10)

        ttk.Label(frm, text="Camera path: %d keys, frames %.0f-%.0f, %.1f° FOV"
                            % (len(path.eye), lo, hi, path.fov),
                  font=THEME["font_head"]).pack(anchor="w")
        ttk.Label(frm, text="Every cutscene in the level is a slice of this "
                            "one path.",
                  font=THEME["font_small"]).pack(anchor="w", pady=(0, 6))

        rows = [("(whole path)", lo, hi, 30.0, None)]
        for c in cins:
            rows.append((c.name, c.start, c.end, c.fps(), c))
        lb = tk.Listbox(frm, height=min(10, len(rows)), width=58,
                        bg=THEME["bg_field"], fg=THEME["fg_text"],
                        selectbackground=THEME["accent"],
                        selectforeground=THEME["bg_main"],
                        font=THEME["font_small"], exportselection=False)
        for nm, a, b, f, c in rows:
            lb.insert("end", "%-22s frames %5.0f-%-5.0f  %5.1f fps  %s"
                      % (nm, a, b, f,
                         ("%d action frames" % len(c.actions)) if c else ""))
        lb.pack(fill="both", expand=True, pady=(0, 6))
        lb.selection_set(1 if len(rows) > 1 else 0)

        info = tk.Text(frm, height=7, width=58, wrap="none",
                       bg=THEME["bg_field"], fg=THEME["fg_text"],
                       font=THEME["font_small"], relief="flat")
        info.pack(fill="both", expand=True, pady=(0, 6))

        sl = tk.Scale(frm, from_=lo, to=hi, orient="horizontal",
                      showvalue=True, resolution=0.5,
                      bg=THEME["bg_panel"], fg=THEME["fg_text"],
                      troughcolor=THEME["bg_field"],
                      highlightthickness=0, label="Frame",
                      command=lambda v: self.cinema_goto(float(v)))
        sl.pack(fill="x")
        self._cine_slider = sl

        def show(_e=None):
            i = (lb.curselection() or [0])[0]
            nm, a, b, f, c = rows[i]
            sl.configure(from_=a, to=b)
            info.delete("1.0", "end")
            if c is None:
                info.insert("end", "The whole camera path, unsliced.\n")
            else:
                info.insert("end", "%s  (template %s)\n" % (c.name, c.tpl))
                info.insert("end", "%.0f frames over %.0f ms = %.1f fps\n\n"
                                   % (c.frames, c.duration_ms, c.fps()))
                for fr, keys in c.actions:
                    info.insert("end", "  frame %-6.0f %s\n"
                                % (fr, ", ".join(k for k, _v in keys)))
                    for k, v in keys:
                        d = CN.describe_action(k)
                        if d:
                            info.insert("end", "      %-22s = %-14s %s\n"
                                        % (k, v, d))
            self.cinema_goto(a)
            sl.set(a)
        lb.bind("<<ListboxSelect>>", show)

        def start():
            if getattr(self, "_cine_saved", None) is None:
                cam = self.vp.cam
                self._cine_saved = (list(cam.focus), cam.dist, cam.yaw,
                                    cam.pitch, cam.fov)
            i = (lb.curselection() or [0])[0]
            nm, a, b, f, c = rows[i]
            if c is None:
                c = CN.Cinematic("(whole path)", "", a, b,
                                 (b - a) / 30.0 * 1000.0, [], "")
            self.play_cinema(c, True)

        loop = tk.BooleanVar(value=getattr(self, "anim_loop", True))
        btns = ttk.Frame(frm)
        btns.pack(fill="x", pady=(8, 0))
        ttk.Button(btns, text="▶ Play", command=start).pack(side="left")
        ttk.Button(btns, text="⏸ Pause",
                   command=lambda: self.play_cinema(None, False)).pack(
                       side="left", padx=4)
        ttk.Button(btns, text="■ Stop",
                   command=lambda: self.stop_cinema(True)).pack(side="left")
        ttk.Checkbutton(btns, text="Loop", variable=loop,
                        command=lambda: setattr(self, "anim_loop",
                                                bool(loop.get()))
                        ).pack(side="left", padx=10)
        ttk.Button(btns, text="Close",
                   command=lambda: (self.stop_cinema(True), win.destroy())
                   ).pack(side="right")

        show()

        def on_close():
            self._cine_slider = None
            self.stop_cinema(True)
            win.destroy()
        win.protocol("WM_DELETE_WINDOW", on_close)
        try:
            win.transient(self.root)
        except Exception:
            pass

    def effect_reference(self):
        try:
            import wr_sfxclasses as SC
            lines = list(SC.reference_lines())
            for _mod in ("wr_liquid", "wr_cinema"):
                try:
                    lines += ["", "=" * 74, ""] + __import__(
                        _mod).reference_lines()
                except Exception:
                    pass
            body = "\n".join(lines)
        except Exception as ex:
            body = "The class catalogue is unavailable: %s" % ex
        self._text_window("Effect and special-object classes", body)

    def _toggle_face_mode(self):
        self.face_mode = not self.face_mode
        if self.face_mode and self.vert_mode:
            self._toggle_vert_mode()
        if not self.face_mode:
            self.face_sel = None
        self._sync_view_var("facemode", self.face_mode)
        self.vp.request_redraw()
        self.build_inspector()
        self.log("Face selection: %s%s" % (
            "ON" if self.face_mode else "off",
            "  - click takes ONE triangle, Shift+click adds, "
            "Alt+click takes the connected piece" if self.face_mode else ""))

    def clear_face_selection(self):
        if self.vert_mode:
            if self.vm_ids() and not getattr(self.vp, "_shift_held", False):
                self.vert_set(self.vm_object(), (), msg="none")
            return
        if getattr(self, "face_sel", None):
            self.face_sel = None
            self.vp.request_redraw()
            self.build_inspector()

    def face_click(self, o, fi, single=False, island=False):
        single = bool(single)
        if single and not self.vert_mode and not getattr(self, "paint_tex", None):
            if not any(e is o for e in self.selected):
                self.selected = list(self.selected) + [o]
        elif self.edit_outside(o) and not getattr(self, "paint_tex", None):
            self.log("%s is not one of the %d selected, so it was left alone. Tab leaves edit mode."
                     % (o.name, len(self.selected)))
            return
        if self.vert_mode:
            self.vm_surface_click(o, fi, add=single, island=island)
            return
        if isinstance(o, core.EdActorMesh):
            self.edit_keep(o)
        if getattr(self, "paint_tex", None) and self.ft_paint_click(o, fi, island):
            return
        parts = self.face_parts()
        ids = next((i for e, i in parts if e is o), None)
        want = core.face_shell_of(o, fi) if island else {fi}
        if ids is not None and (single or island):
            ids = ids - want if want <= ids else ids | want
        else:
            ids = set(want)
            if not single:
                parts = []
        parts = [p for p in parts if p[0] is not o] + ([(o, ids)] if ids else [])
        self._face_on, self._face_rest = (parts[-1], parts[:-1]) if parts else (None, [])
        self.edit_keep(parts[-1][0] if parts else o)
        self.build_inspector()
        self.vp.request_redraw()
        self.log("%s: %d of %d faces selected%s" % (o.name, len(ids), len(o.faces), "  (together %s)" % self.face_count()
                                                    if len(parts) > 1 else ""))


    def _toggle_show_verts(self):
        self.show_verts = not getattr(self, "show_verts", False)
        self._sync_view_var("showverts", self.show_verts)
        self.vp.request_redraw()
        self.log("Vertices on selected objects: %s"
                 % ("shown" if self.show_verts else
                    "hidden (vertex mode still shows them)"))

    def vert_flatten(self):
        import wr_meshedit as ME
        vs = self.vert_selection()
        if vs is None or not vs.ids:
            self.log("Select some vertices first.")
            return
        ys = [vs.obj.verts[i][1] for i in vs.ids]
        y = sum(ys) / len(ys)
        n = self._vert_op("flatten vertices",
                          lambda o, i: ME.set_axis(o, i, 1, y))
        self.log("Flattened %d vertices to y = %.3f." % (n or 0, y))

    def vert_smooth(self):
        import wr_meshedit as ME
        import wr_terrain as T
        vs = self.vert_selection()
        grid = vs is not None and T.terrain_of(vs.obj) is not None
        axes = (1,) if grid else (0, 1, 2)
        n = self._vert_op("smooth vertices",
                          lambda o, i: ME.smooth(o, i, 0.5, axes))
        if n:
            self.log("Relaxed %d vertices%s."
                     % (n, " (height only - this is a terrain grid)"
                        if grid else ""))

    def vert_snap_dialog(self):
        import wr_meshedit as ME
        vals = self._form("Snap vertices to a grid", [
            (None, "Rounds each selected vertex onto a grid. Useful for\n"
                   "making a hand-built terrain line up with what it meets.",
             "note", None, None),
            ("step", "Grid step (units)", "float", 1.0, None),
            ("x", "Snap X", "bool", True, None),
            ("y", "Snap Y", "bool", True, None),
            ("z", "Snap Z", "bool", True, None),
        ])
        if not vals:
            return
        axes = tuple(a for a, k in ((0, "x"), (1, "y"), (2, "z")) if vals[k])
        if not axes:
            return
        n = self._vert_op("snap vertices",
                          lambda o, i: GF.snap_verts(self, o, i, float(vals["step"]), axes))
        self.log("Snapped %d vertices to %g." % (n or 0, vals["step"]))

    def vert_weld_dialog(self):
        import wr_meshedit as ME
        vs = self.vert_selection()
        if vs is None:
            self.log("Vertex mode: pick an object first.")
            return
        vals = self._form("Weld vertices", [
            (None, "Merges vertices that sit within the tolerance of each\n"
                   "other and drops any triangle that collapses to a line.\n"
                   "With nothing selected it welds the whole object.",
             "note", None, None),
            ("tol", "Tolerance (units)", "float", 0.001, None),
        ])
        if not vals:
            return
        o = vs.obj
        ids = vs.ids or None
        self.push_undo("weld vertices")
        before = len(o.verts)
        merged, dropped = ME.weld(o, ids, float(vals["tol"]))
        self.vert_sel = ME.VertSel(o, ())
        self.doc.dirty = True
        self.doc.mark_geometry_dirty()
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        self.build_inspector()
        self.refresh_tree()
        self.log("Welded '%s': %d vertices merged (%d -> %d), %d face(s) dropped."
                 % (o.name, merged, before, len(o.verts), dropped))

    def _vert_op(self, label, fn, rebuild=True):
        vs = self.vert_selection()
        if vs is None or not vs.ids:
            self.log("Select some vertices first (Vertex mode, Shift+V).")
            return None
        self.push_undo(label)
        vs.obj.verts = list(vs.obj.verts)
        if label != "smooth vertices":
            VM.turn_corners(vs.obj, vs.ids)
        base = list(vs.obj.verts)
        n = fn(vs.obj, vs.ids)
        self.us_after_move(vs.obj, base)
        self.doc.dirty = True
        self.doc.mark_geometry_dirty()
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        if rebuild:
            self.build_inspector()
        self.refresh_tree()
        return n

    def face_select_same_texture(self):
        if not self.face_sel:
            self.log("Pick a face first.")
            return

        def same(o, ids):
            ft = o.face_tex_ids or []
            base = o.global_tex_id if o.global_tex_id is not None else getattr(o, "tex_id", 0)

            def tid(i):
                t = ft[i] if i < len(ft) else None
                return base if t is None else t
            want = set(tid(i) for i in ids)
            return set(i for i in range(len(o.faces)) if tid(i) in want)
        self.em_all(same, "same texture")

    def face_select_shell(self):
        if self.face_sel:
            self.em_all(lambda o, ids: set().union(*[core.face_shell_of(o, i) for i in list(ids)[:64]]), "connected")

    def face_separate(self):
        parts = [(o, ids) for o, ids in self.face_parts() if isinstance(o, core.EdObject)]
        if not parts:
            self.log("Pick some faces first.")
            return
        if all(len(ids) >= len(o.faces) for o, ids in parts):
            self.log("That is the whole object - nothing to split off.")
            return
        self.push_undo("separate faces")
        made = []
        for o, ids in parts:
            n = o if len(ids) >= len(o.faces) else core.split_faces(self.doc, o, ids)
            if n is not None:
                made.append(n)
        text = "Split %s into %s" % (self.face_count(), ", ".join(n.name for n in made))
        self.face_sel = None
        self._after_geometry_change(text, select=made)

    def face_merge(self):
        every = self.face_parts()
        parts = [(o, ids) for o, ids in every if isinstance(o, core.EdObject) and not o.is_domain]
        if len(parts) < len(every):
            self.log("Domains and model parts cannot be merged, they stay as they are.")
        if len(parts) < 2:
            self.log("Merge: pick faces on two or more objects first (Shift+click). P splits faces off one object.")
            return None
        parts.sort(key=lambda p: -len(p[1]))
        main = parts[0][0]
        ask = []
        if any(core.join_kind(o) != core.join_kind(main) for o, _i in parts):
            ask.append("These objects have different flags or collision:\n"
                       + "\n".join("  %s: %s" % (o.name, core.join_kind_text(o)) for o, _i in parts[:10])
                       + "\nThe merged object gets those of %s." % main.name)
        mats = {core._face_mtl(o, i) for o, ids in parts for i in ids}
        if len(mats) > core.MAX_TEXTURE_RUNS:
            ask.append("That is %d different textures. The game draws %d on one object, so some faces would not show."
                       % (len(mats), core.MAX_TEXTURE_RUNS))
        if ask and not messagebox.askyesno("Merge picked faces", "\n\n".join(ask) + "\n\nMerge anyway?"):
            return None
        had = any(o.lm_uv_points or o.lm_face_uvs for o, _i in parts)
        self.push_undo("merge faces")
        pieces = [o if len(ids) >= len(o.faces) else core.split_faces(self.doc, o, ids) for o, ids in parts]
        for o, _i in parts:
            if not any(o is p for p in pieces):
                ME_drop_unused(o)
        text = self.face_count()
        made, _lm = core.join_objects(self.doc, [p for p in pieces if p is not None], name=main.name)
        self.face_sel = None
        if made is None:
            self.log("Merge: nothing was merged.")
            return None
        self._after_geometry_change("Merged %s into one object: %s." % (text, made.name), select=[made])
        self.em_all(lambda o, _i: range(len(o.faces)), "Merged")
        if had and not getattr(core.join_objects, "lightmap_merged", False):
            self.log("  its lightmap was dropped, the parts did not share one page. Bake again.")
        for o, sev, msg in core.engine_limits_report(self.doc):
            if o is made:
                self.log("  %s: %s %s" % (o.name, "!!" if sev == "error" else "note:", msg))
        return made

    def face_delete(self):
        self.em_delete()

    def face_assign_texture(self):
        fs = getattr(self, "face_sel", None)
        if not fs:
            return
        o, ids = fs
        ft = o.face_tex_ids or []
        fi = min(ids)
        cur = ft[fi] if fi < len(ft) and ft[fi] is not None else o.global_tex_id
        if cur is None:
            cur = getattr(o, "tex_id", 0)
        got = self._form("Texture for %s" % self.face_count(), [
            ("name", "Texture", "choice", self.doc.tex_name(cur), sorted(self.doc.textures, key=str.lower)),
            (None, "Only textures already in this level are listed. To use another one,\n"
                   "keep the faces selected and click it in the Textures tab.", "note", None, None)])
        if got and got["name"]:
            self.ft_apply_texture(o, got["name"])

    def _vsel_obj(self):
        vs = self.vert_selection()
        if vs is not None:
            return vs.obj, sorted(vs.ids)
        sel = self.selection
        if isinstance(sel, core.EdObject) and not sel.is_domain:
            return sel, []
        self.log("Select a mesh object first.")
        return None, []

    def _vsel_all(self):
        import wr_meshedit as ME
        o, _ = self._vsel_obj()
        if o:
            self.vert_set(o, ME.select_all(o))

    def _vsel_none(self):
        o, _ = self._vsel_obj()
        if o:
            self.vert_set(o, ())

    def _vsel_invert(self):
        import wr_meshedit as ME
        o, ids = self._vsel_obj()
        if o:
            self.vert_set(o, ME.invert(o, ids))

    def _vsel_grow(self):
        import wr_meshedit as ME
        o, ids = self._vsel_obj()
        if o:
            self.vert_set(o, ME.grow(o, ids))

    def _vsel_shrink(self):
        import wr_meshedit as ME
        o, ids = self._vsel_obj()
        if o:
            self.vert_set(o, ME.shrink(o, ids))

    def _vsel_height(self):
        import wr_meshedit as ME
        o, ids = self._vsel_obj()
        if o and ids:
            self.vert_set(o, ME.select_same_height(o, ids))

    def tidy_runs_selected(self):
        objs = [e for e in self.selected_entities()
                if isinstance(e, core.EdObject) and not e.is_domain and e.faces]
        if not objs:
            self.log("Select a mesh object first.")
            return
        self.push_undo("tidy texture runs")
        total_b = total_a = 0
        for o in objs:
            b, a = core.tidy_face_runs(o)
            total_b += b
            total_a += a
        self.face_sel = None
        self._after_geometry_change(
            "Tidied %d mesh(es): %d texture run(s) became %d."
            % (len(objs), total_b, total_a), select=objs)

    def uv_editor(self):
        sel = self.selection
        if not isinstance(sel, core.EdObject) or sel.is_domain or not sel.faces:
            messagebox.showinfo("UV editor", "Select a mesh object first.")
            return
        try:
            import wr_uvedit as UV
        except Exception as e:
            messagebox.showerror("UV editor", "Could not open: %s" % e)
            return
        win = UV.open_for(self, sel)
        runs = core._face_runs_mtl(sel)
        self.log("UV editor: '%s', %d UV points, %d texture run(s)."
                 % (sel.name, len(sel.uv_points or []), len(runs)))
        return win

    def _fill_face_menu(self, fm):
        vv = getattr(self, "_view_vars", None)
        if vv is None:
            vv = self._view_vars = {}
        if "facemode" not in vv:
            vv["facemode"] = tk.BooleanVar(value=bool(self.face_mode))
        fm.add_checkbutton(label="Face selection mode",
                           variable=vv["facemode"],
                           command=self._toggle_face_mode)
        fm.add_separator()
        fm.add_command(label="Grow to connected piece",
                       command=self.face_select_shell)
        fm.add_command(label="Select all faces with the same texture",
                       command=self.face_select_same_texture)
        fm.add_separator()
        fm.add_command(label="Split selected faces into a new object",
                       command=self.face_separate)
        fm.add_command(label="Set texture on selected faces…",
                       command=self.face_assign_texture)
        fm.add_command(label="Delete selected faces",
                       command=self.face_delete)
        fm.add_separator()
        fm.add_command(label="Clear face selection",
                       command=self.clear_face_selection)

    def select_similar(self):
        seeds = list(self.selected) or ([self.selection] if self.selection else [])
        if not seeds:
            self.log("Select something first, then Select \u25b8 Similar.")
            return
        doc = self.doc
        want_tex, want_tpl, want_actor, want_lt = set(), set(), set(), set()
        for e in seeds:
            if isinstance(e, core.EdObject):
                want_tex.add(e.global_tex_id if e.global_tex_id is not None
                             else e.tex_id)
            elif isinstance(e, core.EdSnia):
                want_tpl.add((e.tpl or "", e.cls or ""))
            elif isinstance(e, core.EdActorMesh):
                want_actor.add(e.actor)
            elif isinstance(e, core.EdLight):
                want_lt.add(str(e.ltype).lower())
        hits = []
        for o in doc.objects:
            t = o.global_tex_id if o.global_tex_id is not None else o.tex_id
            if t in want_tex:
                hits.append(o)
        for sn in doc.snias:
            if (sn.tpl or "", sn.cls or "") in want_tpl:
                hits.append(sn)
        for am in doc.actor_meshes:
            if am.actor in want_actor:
                hits.append(am)
        for lg in doc.lights:
            if str(lg.ltype).lower() in want_lt:
                hits.append(lg)
        hits = [h for h in hits if shown(h)]
        for e in seeds:
            if e not in hits:
                hits.append(e)
        self.set_selection(hits)
        self.log("Selected %d similar item(s)." % len(hits))

    def select_all(self):
        ents = [e for e in list(self.doc.objects) + list(self.doc.snias) + list(self.doc.lights) if shown(e)]
        self.set_selection(ents)
        self.log("Selected all %d item(s)%s." % (len(ents), " that are not hidden" if self.hidden_count else ""))

    def select_none(self):
        self.clear_selection()
        self.log("Selection cleared.")

    def select_invert(self):
        cur = set(id(e) for e in self.selected_entities())
        ents = [e for e in (list(self.doc.objects) + list(self.doc.snias)
                            + list(self.doc.lights)) if id(e) not in cur and shown(e)]
        self.set_selection(ents)
        self.log("Inverted selection: %d item(s)." % len(ents))

    def _fill_select_menu(self, sm):
        pm = tk.Menu(sm, tearoff=0)
        pv = getattr(self, "_pick_vars", None)
        if not pv:
            pv = self._pick_vars = {
                k: tk.BooleanVar(value=(k in self.pick_filter))
                for k in PICK_KINDS}
        for k in PICK_KINDS:
            pm.add_checkbutton(label=PICK_LABELS[k], variable=pv[k],
                               onvalue=True, offvalue=False,
                               command=lambda kk=k: self._toggle_pick_kind(kk))
        pm.add_separator()
        pm.add_command(label="Everything",
                       command=lambda: self.set_pick_filter(PICK_KINDS))
        pm.add_command(label="Nothing (navigate only)",
                       command=lambda: self.set_pick_filter(()))
        pm.add_separator()
        for k in PICK_KINDS:
            pm.add_command(label="Only %s" % PICK_LABELS[k].lower(),
                           command=lambda kk=k: self.set_pick_filter((kk,)))
        sm.add_cascade(label="What is clickable", menu=pm)
        sm.add_command(label="Doubled objects (extra copies in the same spot)",
                       command=self.select_doubled)
        sm.add_separator()
        if SHOW_FACE_TOOL:
            fm = tk.Menu(sm, tearoff=0)
            self._fill_face_menu(fm)
            sm.add_cascade(label="Faces (Shift+F)", menu=fm)
        vm = tk.Menu(sm, tearoff=0)
        self._fill_vert_menu(vm)
        sm.add_cascade(label="Vertices (Shift+V)", menu=vm)
        sm.add_separator()
        sm.add_command(label="Similar to selection (Shift+G)",
                       command=self.select_similar)
        sm.add_command(label="By name pattern…",
                       command=self.select_by_pattern_dialog)
        sm.add_command(label="By texture…", command=self.select_by_texture_dialog)
        sm.add_separator()
        sm.add_command(label="All", command=self.select_all)
        sm.add_command(label="None", command=self.select_none)
        sm.add_command(label="Invert", command=self.select_invert)


    def rebuild_collision(self):
        if self.doc is None:
            return
        n = sum(1 for o in self.doc.objects
                if o.collide and not o.is_domain
                and not getattr(o, "no_collision", False))
        if not n:
            messagebox.showinfo("Collision",
                                "This level has no collidable geometry.")
            return
        self.doc.mark_geometry_dirty()
        self.doc.dirty = True
        self.log("Collision will be rebuilt on the next save (%d collidable "
                 "object(s), grid %s)."
                 % (n, "auto" if getattr(self.doc, "auto_grid", True)
                    else str(self.doc.grid)))
        try:
            src = getattr(self.doc, "_source_bytes", None)
            if src:
                bad = [ln for ln in core.collision_coverage_lines(self.doc, src)
                       if "facing" in ln]
                if bad:
                    self.log("  the current chunk is missing whole facings:")
                    for ln in bad[:6]:
                        self.log("  " + ln.strip())
        except Exception:
            pass

    def validate_level_cmd(self):
        self.log("")
        self.log("═══ VALIDATE LEVEL ═══")
        src = None
        if self.doc.source_path and os.path.isfile(self.doc.source_path):
            try:
                with open(self.doc.source_path, "rb") as fh:
                    src = fh.read()
            except Exception:
                src = None
        try:
            lines = core.validate_level(self.doc, source_bytes=src)
        except Exception as ex:
            self.log("Validation failed: %r" % (ex,))
            traceback.print_exc()
            return
        for ln in lines:
            self.log(ln)
        faults = self.model_check_level()
        for nm, bad, _w in faults:
            for t in bad:
                self.log("  !! model %s - %s" % (nm, t))
        self.log("═══ end ═══")
        tail = lines[-1] if lines else ""
        if faults:
            messagebox.showwarning("Validate level", "%d model(s) this level uses have faults that can crash the game:"
                                   "\n\n%s\n\n%s\n\nThe full report is in the log pane."
                                   % (len(faults), ", ".join(f[0] for f in faults[:8]), tail))
        elif "No warnings" in tail:
            messagebox.showinfo("Validate level",
                                "No problems found.\n\nFull report is in the log.")
        else:
            messagebox.showwarning(
                "Validate level",
                "%s\n\nThe full report is in the log pane." % tail)

    def check_references_cmd(self):
        orphans = core.find_orphan_references(self.doc)
        self.log("")
        self.log("═══ REFERENCE CHECK ═══")
        if not orphans:
            self.log("  every objName=/anchor= target resolves.")
            messagebox.showinfo("References", "All script references resolve.")
            return
        for owner, key, val, ln in orphans:
            self.log("  '%s' line %d: %s=\"%s\" - no such object/SNIA"
                     % (owner, ln, key, val))
        messagebox.showwarning(
            "References",
            "%d script reference(s) point at objects this level does not "
            "contain.\n\nThe engine resolves these by name at load and a miss "
            "is not always survivable.\n\nDetails are in the log." % len(orphans))

    def trigger_check_cmd(self):
        import wr_trigger as TG
        doc = self.doc
        self.log("")
        self.log("═══ TRIGGER CHECK ═══")
        n = 0

        cmds = TG.check_commands(doc)
        if cmds:
            n += len(cmds)
            self.log("Commands the target will never see (%d):" % len(cmds))
            for own, sec, _t, c, why in cmds:
                self.log("  %s [%s] cmd=\"%s\"" % (own, sec, c))
                for line in TG._wrap(why, 70):
                    self.log("      " + line)
        else:
            self.log("Commands: every one lands on something that handles it.")

        orph = core.find_orphan_references(doc)
        if orph:
            n += len(orph)
            self.log("")
            self.log("Targets that do not exist (%d):" % len(orph))
            names = TG._known_names(doc)
            for owner, key, val, ln in orph:
                near = TG.nearest_name(val, names)
                self.log("  %s line %d: %s=\"%s\"%s"
                         % (owner, ln, key, val,
                            "   did you mean %s ?" % near if near else ""))

        vols = TG.unclaimed_volumes(doc)
        if vols:
            self.log("")
            self.log("Trigger-shaped volumes no system claims (%d):"
                     % len(vols))
            self.log("  A domain is not a type. Each system claims volumes "
                     "whose NAME contains")
            self.log("  its own substring, and all eleven of them start with "
                     "&dom_ :")
            self.log("    " + "  ".join(p for p, _s, _w in TG.DOMAIN_CLAIMS))
            for o, why in vols:
                self.log("  %-30s %s" % (o.name, why))
                if "starts working" in why:
                    n += 1

        self.log("")
        if n:
            self.log("%d thing(s) that will not do what the script says." % n)
            messagebox.showwarning(
                "Trigger check",
                "%d trigger problem(s).\n\nThe engine reports none of these: a "
                "command a class does not handle, a target name that does not "
                "exist and a volume no system claims are all dropped "
                "silently.\n\nDetails are in the log." % n)
        else:
            self.log("Nothing wrong found.")
            messagebox.showinfo("Trigger check",
                                "Every command lands, every target resolves, "
                                "and every trigger volume is claimed.")

    def replace_texture_dialog(self):
        names = [t for t in self.doc.textures if t]
        if not names:
            messagebox.showinfo("Replace texture", "This level has no textures.")
            return
        sel = [e for e in self.selected_entities() if isinstance(e, core.EdObject)]
        cur = self.doc.tex_name(sel[0].tex_id) if sel else names[0]
        vals = self._form("Find and replace texture", [
            (None, "Repoints every reference - primary, extra passes and\n"
                   "per-face ids - from one texture to another.",
             "note", None, None),
            ("old",   "Replace",    "choice", cur, names),
            ("new",   "With",       "str", "", None),
            ("scope", "Across",     "choice",
             "Whole level" if not sel else "Selection only",
             ("Whole level", "Selection only")),
        ])
        if not vals or not vals["new"]:
            return
        scope = sel if vals["scope"].startswith("Selection") else None
        if scope is not None and not scope:
            messagebox.showinfo("Replace texture", "Nothing selected.")
            return
        self.push_undo("replace texture")
        n_obj, n_face = core.replace_texture(self.doc, vals["old"], vals["new"],
                                             objs=scope)
        if not n_obj:
            self.log("Replace texture: nothing referenced %r." % vals["old"])
            return
        self.doc.dirty = True
        self.refresh_tree()
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        self.build_inspector()
        self.log("Replaced %r -> %r on %d object(s)%s."
                 % (vals["old"], vals["new"], n_obj,
                    (" (%d per-face refs)" % n_face) if n_face else ""))

    def optimize_textures_dialog(self):
        n0 = len(self.doc.textures)
        use = core.texture_usage(self.doc)
        unref = [t for i, t in enumerate(self.doc.textures) if i not in use]
        dups = {}
        for t in self.doc.textures:
            k = (t or "").strip().lower()
            dups[k] = dups.get(k, 0) + 1
        n_dup = sum(v - 1 for v in dups.values() if v > 1)

        vals = self._form("Optimise texture list", [
            (None, "%d slot(s): %d referenced, %d unreferenced, %d duplicate "
                   "name(s)." % (n0, len(use), len(unref), n_dup),
             "note", None, None),
            ("dedupe", "Fold duplicate names onto one slot", "bool", True, None),
            ("prune",  "Remove slots nothing references", "bool", True, None),
            ("hard",   "Thorough (also drop unreferenced non-standard names)",
             "bool", False, None),
            (None, "The cautious pass keeps any unreferenced name that is not\n"
                   "one of the engine's standards - a script or a sibling level\n"
                   "can still name a texture this file does not use.\n"
                   "The thorough pass removes them; check the level afterwards.",
             "note", None, None),
        ])
        if not vals:
            return
        plan = core.plan_texture_optimize(
            self.doc, dedupe=vals["dedupe"], prune=vals["prune"],
            aggressive=vals["hard"])
        names, remap, report = plan
        if len(names) == n0 and not any(k != v for k, v in remap.items()):
            self.log("Optimise textures: nothing to change (%d slot(s))." % n0)
            for line in report:
                self.log("  " + line)
            return
        if not messagebox.askyesno(
                "Optimise texture list",
                "%d slot(s) become %d.\n\n%s\n\nApply?"
                % (n0, len(names), "\n".join(report[:12]))):
            return
        self.push_undo("optimise textures")
        n = core.apply_texture_optimize(self.doc, names, remap)
        self.log("Optimise textures: %d -> %d slot(s), %d reference(s) "
                 "renumbered." % (n0, len(names), n))
        for line in report:
            self.log("  " + line)
        self.refresh_tree()
        self.vp.invalidate_textures()
        self.vp.request_redraw()
        self.build_inspector()


    def scripting_reference(self, filter_text=""):
        if AUTH is None:
            messagebox.showinfo(
                "Scripting reference",
                "wr_authoring.py is not available, so the reference can't be "
                "shown. The script templates still work.")
            return
        win = tk.Toplevel(self.root)
        win.title("Will Rock scripting reference")
        win.configure(bg=THEME["bg_panel"])
        win.geometry("900x720")

        top = ttk.Frame(win)
        top.pack(fill="x", padx=6, pady=(6, 2))
        ttk.Label(top, text="Find:").pack(side="left", padx=(0, 4))
        q = tk.StringVar(value=filter_text)
        ent = tk.Entry(top, textvariable=q, bg=THEME["bg_field"],
                       fg=THEME["fg_text"], insertbackground=THEME["fg_text"])
        ent.pack(side="left", fill="x", expand=True)
        ttk.Label(top, text="(section, key, enemy, item or command)",
                  font=THEME["font_small"],
                  foreground=THEME["fg_dim"]).pack(side="left", padx=6)

        body = ttk.Frame(win)
        body.pack(fill="both", expand=True, padx=6, pady=4)
        sb = ttk.Scrollbar(body, orient="vertical")
        txt = tk.Text(body, wrap="none", bg=THEME["bg_panel2"],
                      fg=THEME["fg_text"], font=THEME["font_small"],
                      borderwidth=0, yscrollcommand=sb.set)
        sb.config(command=txt.yview)
        sb.pack(side="right", fill="y")
        txt.pack(side="left", fill="both", expand=True)
        txt.tag_configure("hit", foreground=THEME["accent"])
        txt.tag_configure("head", foreground=THEME["fg_label"])

        all_lines = AUTH.reference_lines()
        try:
            import wr_nameflags as _NF
            all_lines += ["", "=" * 72] + _NF.reference_lines()
        except Exception:
            pass

        def render(*_a):
            needle = q.get().strip().lower()
            txt.config(state="normal")
            txt.delete("1.0", "end")
            if not needle:
                shown = all_lines
            else:
                shown = []
                block = []
                keep = False
                for ln in all_lines:
                    starts_block = (ln.startswith("[") or ln.startswith("=")
                                    or (ln and not ln.startswith(" ")))
                    if starts_block:
                        if keep:
                            shown.extend(block)
                            shown.append("")
                        block = [ln]
                        keep = needle in ln.lower()
                    else:
                        block.append(ln)
                        if needle in ln.lower():
                            keep = True
                if keep:
                    shown.extend(block)
                if not shown:
                    shown = ["  no match for %r" % q.get()]
            for ln in shown:
                start = txt.index("end-1c")
                txt.insert("end", ln + "\n")
                if ln.startswith("[") or ln.startswith("="):
                    txt.tag_add("head", start, txt.index("end-1c"))
                elif needle and needle in ln.lower():
                    txt.tag_add("hit", start, txt.index("end-1c"))
            txt.config(state="disabled")

        q.trace_add("write", render)
        render()
        ent.focus_set()
        ttk.Button(win, text="Close", command=win.destroy).pack(pady=(0, 6))
        win.bind("<Escape>", lambda e: win.destroy())

    def insert_enemy_dialog(self, vals=None):
        if AUTH is None:
            return
        w = getattr(self, "_script_widget", None)
        if w is None or not w.winfo_exists():
            messagebox.showinfo(
                "Add an encounter",
                "Select the domain (or object) whose script you want to edit "
                "first - this drops the encounter into its script pane.")
            return
        rows = list(AUTH.CATALOG["enemies"])
        if vals is not None:
            return self._emit_encounter(w, dict(vals))

        win = tk.Toplevel(self.root)
        win.title("Add an AI encounter")
        win.configure(bg=THEME["bg_panel"])
        win.transient(self.root)
        win.geometry("760x560")
        win.minsize(560, 420)
        frm = ttk.Frame(win)
        frm.pack(fill="both", expand=True, padx=10, pady=10)
        frm.columnconfigure(0, weight=1)
        frm.columnconfigure(1, weight=2)
        frm.rowconfigure(1, weight=1)

        ttk.Label(frm, text="Builds an [AI_SPAWN] block and appends it to the "
                            "script pane you have open. Put it on a mesh whose "
                            "name contains &dom_ai - the engine claims the "
                            "volume by that name.",
                  font=THEME["font_small"], foreground=THEME["fg_dim"],
                  wraplength=720, justify="left").grid(
            row=0, column=0, columnspan=2, sticky="we", pady=(0, 6))

        lb = tk.Listbox(frm, bg=THEME["bg_field"], fg=THEME["fg_text"],
                        selectbackground=THEME["accent"],
                        selectforeground=THEME["bg_main"],
                        font=THEME["font_small"], exportselection=False,
                        activestyle="none")
        for n, _d in rows:
            lb.insert("end", n)
        lb.grid(row=1, column=0, sticky="nsew", padx=(0, 8))
        lb.selection_set(0)

        desc = tk.Text(frm, wrap="word", bg=THEME["bg_panel2"],
                       fg=THEME["fg_text"], font=THEME["font_small"],
                       borderwidth=0, height=8)
        desc.grid(row=1, column=1, sticky="nsew")

        def _show(_e=None):
            i = (lb.curselection() or [0])[0]
            n, d = rows[i]
            desc.configure(state="normal")
            desc.delete("1.0", "end")
            desc.insert("1.0", "%s\n\n%s" % (n, d))
            desc.configure(state="disabled")

        lb.bind("<<ListboxSelect>>", _show)
        _show()

        opts = ttk.Frame(frm)
        opts.grid(row=2, column=0, columnspan=2, sticky="we", pady=(8, 0))
        for c in range(4):
            opts.columnconfigure(c, weight=1)
        fields = [
            ("total", "Total to spawn", "8"),
            ("first", "Spawn immediately", "3"),
            ("same", "Max alive at once", "4"),
            ("every", "Seconds between spawns", "1.0"),
            ("kills", "Kills to complete (0 = total)", "0"),
            ("height", "Domain height", "16.0"),
        ]
        vars_ = {}
        for i, (k, lab, dflt) in enumerate(fields):
            r, c = divmod(i, 2)
            ttk.Label(opts, text=lab).grid(row=r, column=c * 2, sticky="w",
                                           pady=2, padx=(0, 6))
            v = tk.StringVar(value=dflt)
            tk.Entry(opts, textvariable=v, width=10, bg=THEME["bg_field"],
                     fg=THEME["fg_text"],
                     insertbackground=THEME["fg_text"]).grid(
                row=r, column=c * 2 + 1, sticky="w", pady=2, padx=(0, 16))
            vars_[k] = v
        ttk.Label(opts, text="Placement").grid(row=3, column=0, sticky="w",
                                               padx=(0, 6))
        dist = tk.StringVar(value="even")
        ttk.Combobox(opts, textvariable=dist, state="readonly", width=12,
                     values=[n for n, _d in AUTH.CATALOG["distrib"]]).grid(
            row=3, column=1, sticky="w")
        locked = tk.BooleanVar(value=True)
        ttk.Checkbutton(opts, text="Start locked (needs an UNLOCK to begin)",
                        variable=locked).grid(row=3, column=2, columnspan=2,
                                              sticky="w")

        state = {"ok": False, "i": 0}

        def _ok():
            state["i"] = (lb.curselection() or [0])[0]
            state["ok"] = True
            win.destroy()

        bar = ttk.Frame(frm)
        bar.grid(row=3, column=0, columnspan=2, sticky="we", pady=(10, 0))
        ttk.Button(bar, text="Insert", command=_ok).pack(side="left")
        ttk.Button(bar, text="Cancel", command=win.destroy).pack(side="right")
        win.bind("<Return>", lambda _e: _ok())
        win.bind("<Escape>", lambda _e: win.destroy())
        lb.focus_set()
        win.grab_set()
        self.root.wait_window(win)
        if not state["ok"]:
            return

        def _num(key, cast, dflt):
            try:
                return cast(vars_[key].get())
            except ValueError:
                return dflt

        vals = {
            "enemy": rows[state["i"]][0],
            "total": _num("total", int, 8),
            "first": _num("first", int, 3),
            "same": _num("same", int, 4),
            "every": _num("every", float, 1.0),
            "kills": _num("kills", int, 0),
            "height": _num("height", float, 16.0),
            "dist": dist.get(),
            "locked": bool(locked.get()),
        }
        return self._emit_encounter(w, vals)

    def _emit_encounter(self, w, vals):
        if not vals:
            return
        cls = str(vals["enemy"]).split("   -")[0].strip()
        kills = vals["kills"] or vals["total"]
        parts = ["[DOMAIN]", "height = %g" % vals["height"], ""]
        if vals["locked"]:
            parts += ["[IACTIVE]", "nmbLocks=1", ""]
        parts += ["[AI_SPAWN]",
                  'oppClass="%s"' % cls,
                  "nSpawn=%d" % vals["total"],
                  "nSpawnFirst=%d" % vals["first"],
                  "nMaxSimultSame=%d" % vals["same"],
                  "timeOppSpawn=%g" % vals["every"],
                  "nKillComplete=%d" % kills,
                  'distrib="%s"' % vals["dist"]]
        block = "\n".join(parts)
        cur = w.get("1.0", "end").strip()
        w.delete("1.0", "end")
        w.insert("1.0", (cur + "\n\n" + block) if cur else block)
        self.log("Inserted an %s encounter (%d enemies, %d to complete)."
                 % (cls, vals["total"], kills))
        if vals["locked"]:
            self.log("  it starts LOCKED - something must send it "
                     'cmd="UNLOCK" or it will never fire.')
        self.log("  remember to press Apply.")

    def _select_new(self, obj):
        self.selection = obj
        self.selected = [obj]
        self.doc.dirty = True
        self.refresh_tree()
        self.build_inspector()
        self.vp.request_redraw()

    def select_doubled(self):
        import wr_lightmap_export as LX
        twice = LX.doubled_objects(self.doc)
        self.set_selection(twice)
        self.log("%d extra copies lie on top of an identical object.%s"
                 % (len(twice), " They are selected, Del removes them." if twice else ""))

    def delete_selected(self):
        ents = self.with_node_parts(self.selected_entities())
        if not ents or self.part_delete_offer(ents):
            return
        self.push_undo("delete")
        if any(isinstance(e, core.EdObject) for e in ents):
            self.doc.mark_geometry_dirty()
        n = 0
        snias = [e for e in ents if isinstance(e, core.EdSnia)]
        meshes = [e for e in ents if isinstance(e, core.EdActorMesh)]
        named = []
        if snias or meshes:
            try:
                import wr_ranges as RG
                named = list(RG.all_links(self.doc))
            except Exception:
                named = []
        gone, dead, stale = core.remove_actors(self.doc, snias, meshes)
        n += len(gone) or len(dead)
        for o in ents:
            if isinstance(o, core.EdObject) and o in self.doc.objects:
                self.doc.objects.remove(o); n += 1
            elif isinstance(o, core.EdNode):
                self.doc.nodes[:] = [x for x in self.doc.nodes if x is not o]; n += 1
                self.doc.geometry_dirty = True
            elif isinstance(o, core.EdLight) and o in self.doc.lights:
                self.doc.lights.remove(o); n += 1
        if stale:
            core.refresh_actor_meshes(self.doc)
            self.vp.invalidate_display_lists()
        self.selection = None
        self.selected = []
        self.doc.dirty = True
        self.refresh_tree()
        for w in self.inspector.winfo_children():
            w.destroy()
        self.vp.request_redraw()
        self.log("Deleted %d item(s)." % n)
        if dead:
            self.log("  the model%s went too: %s"
                     % ("" if len(dead) == 1 else "s",
                        ", ".join(self.doc.tpl_shown(x) for x in sorted(dead)[:8])))
        left = {id(e) for e in list(self.doc.snias) + list(self.doc.objects) + list(self.doc.nodes)}
        names = {e.name.lower() for e in list(self.doc.snias) + list(self.doc.objects) + list(self.doc.nodes)}
        lost = sorted({"%s (%s)" % (src.name, what) for src, dst, _nm, what in named
                       if dst is not None and id(src) in left and id(dst) not in left
                       and dst.name.lower() not in names})
        if lost:
            self.log("  still named by: %s%s. Those script lines point at nothing now."
                     % (", ".join(lost[:6]), ", and %d more" % (len(lost) - 6) if len(lost) > 6 else ""))

    TREE_MOST = 400

    def tree_show(self):
        many = 1 < len(self.selected) <= self.TREE_MOST
        want = {id(e) for e in self.selected} if many else {id(self.selection)}
        rows = [iid for iid, e in getattr(self, "_tree_map", {}).items() if e is not None and id(e) in want]
        if not rows:
            return
        main = next((r for r in rows if self._tree_map[r] is self.selection), rows[-1])
        self._tree_echo = self.selection
        self._tree_many = many
        self.tree.selection_set(rows if many else [main])
        self.tree.see(main)

    def set_selection(self, ents):
        self.selected = list(ents)
        self.selection = self.selected[-1] if self.selected else None
        self.tree_show()
        self.build_inspector()
        self.vp.request_redraw()

    def select_entity(self, obj, additive=False):
        live = self._resolve_live(obj)
        if live is None and obj is not None:
            self.log("That belongs to a level that is no longer open.")
            return
        obj = live
        if obj is not getattr(self, "selection", None):
            if not self.confirm_discard_script():
                return
        """Called by the viewport when the user clicks a shape. With additive
        (Ctrl held) the entity is toggled in/out of the multi-selection;
        otherwise it becomes the sole selection."""
        if additive:
            if obj in self.selected:
                self.selected.remove(obj)
                self.selection = self.selected[-1] if self.selected else None
            else:
                self.selected.append(obj)
                self.selection = obj
        else:
            self.selected = [obj]
            self.selection = obj
        self.tree_show()
        self.build_inspector()
        self.vp.request_redraw()

    def _set_view(self, key):
        self.vp.cam.set_ortho_view(key)
        self.vp.request_redraw()

    def _toggle_handles(self):
        self.show_handles = not getattr(self, "show_handles", True)
        self._sync_view_var("handles", self.show_handles)
        try:
            self._save_cfg_value("show_handles", self.show_handles)
        except Exception:
            pass
        self.vp.request_redraw()
        self.log("Transform handles: %s (pick the Move 2 / Rotate 3 / Scale 4 tool, then drag an arrow, ring or cube)"
                 % ("on" if self.show_handles else "off"))

    def _toggle_grid(self):
        self.vp.show_grid = not self.vp.show_grid
        self._sync_view_var("grid", self.vp.show_grid)
        self.vp.request_redraw()

    def _toggle_domains(self):
        self.vp.show_domains = not self.vp.show_domains
        self._sync_view_var("domains", self.vp.show_domains)
        self.vp.request_redraw()

    def _toggle_textures(self):
        self.show_textures = not self.show_textures
        self._sync_view_var("textures", self.show_textures)
        if self.show_textures and not self.tex_root:
            self.log("No texture folder set - use View ▸ Set texture folder.")
        self.vp.request_redraw()

    def set_texture_folder(self):
        d = filedialog.askdirectory(
            title="Image textures folder (png/jpg/bmp/tga/dds) - e.g. 'Will Rock Textures'")
        if not d:
            return
        self.tex_root = d
        self._save_tex_roots()
        self._reload_textures()

    def set_texture_folder_pct(self):
        d = filedialog.askdirectory(
            title="Native .pct textures folder - e.g. <game>/textures")
        if not d:
            return
        self.tex_root_pct = d
        self._save_tex_roots()
        self._reload_textures()

    def _reload_textures(self):
        self.vp.invalidate_textures()
        self.show_textures = True
        n_img, n_pct = self.vp.texture_report()
        self.log("Texture folders:")
        self.log("   images : %s" % (self.tex_root or "(not set)"))
        self.log("   .pct   : %s" % (self.tex_root_pct or "(not set)"))
        self.log("Found %d image files, %d .pct files." % (n_img, n_pct))
        if n_img == 0 and n_pct == 0:
            self.log("  !! NO texture files found in those folders.")
            self.vp.request_redraw()
            return
        import wrtexload as WTX
        want = [t for t in self.doc.textures if t and t.strip().lower() not in WTX.BUILTIN]
        miss = []
        for t in want:
            if not self.vp._gl_texture_for(t):
                miss.append(t)
        ok = len(want) - len(miss)
        self.log("Resolved %d/%d level textures." % (ok, len(want)))
        try:
            import wrtexload
            _n, _px, _budget = wrtexload.cache_stats()
            self.log("   decode cache: %d image(s), %.1f MP of %.0f MP; "
                     "GL uploads capped at %d px"
                     % (_n, _px / 1e6, _budget / 1e6,
                        getattr(self, "max_texture_px", 1024)))
        except Exception:
            pass
        if miss:
            self.log("  MISSING: %s" % ", ".join(miss[:8]))
            have = sorted(list(self.vp._png_cache.keys()) + list(self.vp._pct_cache.keys()))
            self.log("  cache has e.g.: %s" % ", ".join(have[:8]))
        self.vp.request_redraw()

    def _apply_snap(self, quiet=False):
        try:
            v = float(str(self.snap_var.get()).strip())
        except Exception:
            v = getattr(self, "snap_size", 1.0) or 1.0
        if v <= 0:
            v = getattr(self, "snap_size", 1.0) or 1.0
            self.snap_on_var.set(False)
        self.snap_size = v
        self.snap_var.set("%g" % v)
        on = bool(self.snap_on_var.get())
        old = (getattr(self, "snap", None), getattr(self, "_snap_was_on", None))
        self.snap = v if on else 0.0
        self._snap_was_on = on
        if getattr(self, "vp", None) is not None:
            self.vp.request_redraw()
        if not quiet and old != (self.snap, on):
            self.log("Grid snap %s, step %g%s" % (
                "on" if on else "off", v,
                "" if on else " (hold Ctrl while dragging to snap anyway)"))

    def _step_snap(self, direction):
        cur = getattr(self, "snap_size", None) or 1.0
        vals = [float(s) for s in SNAP_STEPS]
        if direction > 0:
            nxt = next((s for s in vals if s > cur + 1e-9), cur * 2.0)
        else:
            nxt = next((s for s in reversed(vals) if s < cur - 1e-9), cur * 0.5)
        self.snap_var.set("%g" % nxt)
        self._apply_snap()

    def toggle_grid_snap(self):
        self.snap_on_var.set(not self.snap_on_var.get())
        self._apply_snap()

    def snap_selection_to_grid(self):
        ents = self.selected_entities()
        if not ents:
            self.log("To grid: select something first.")
            return
        st = getattr(self, "snap_size", None) or 1.0
        self.push_undo("snap to grid")
        n = 0
        for ent in ents:
            if isinstance(ent, core.EdObject):
                if not ent.verts:
                    continue
                lo = GF.low(self, ent.verts)
                d = GF.out(self, tuple(core.snap(lo[i], st) - lo[i] for i in range(3)))
                if any(abs(c) > 1e-9 for c in d):
                    ent.translate(*d)
                    ent.edited = True
                    ent.raw_bytes = None
                    n += 1
            elif isinstance(ent, (core.EdSnia, core.EdLight)):
                p = GF.snap_point(self, ent.pos, st)
                if any(abs(a - b) > 1e-9 for a, b in zip(p, ent.pos)):
                    ent.pos = p
                    n += 1
        if any(isinstance(e, core.EdObject) for e in ents):
            self.doc.mark_geometry_dirty()
            self.vp.drop_object_lists([e for e in ents if isinstance(e, core.EdObject)])
        self.doc.dirty = True
        self.build_inspector()
        self.fire_autokey()
        self.vp.request_redraw()
        self.log("To grid: moved %d of %d item(s) onto the %g grid "
                 "(meshes by their lowest corner, the rest by position)."
                 % (n, len(ents), st))

    def _getting_started(self):
        self._text_window("Will Rock level editor - start here", GETTING_STARTED)

    def _text_window(self, title, body):
        import wr_helpwin as HW
        return HW.open_help(self.root, title, body, THEME)

    def _help(self):
        import wr_helpwin as HW
        return HW.open_help(self.root, "Will Rock level editor - help", __doc__ or "", THEME, whats_new=True)


def main():
    if not _HAS_GLFRAME:
        print("[wr_lgedit] pyopengltk not found - using the 2D top-down canvas "
              "fallback. For the 3D viewport install: pip install pyopengltk PyOpenGL")
    root = tk.Tk()
    app = EditorApp(root)
    root.protocol("WM_DELETE_WINDOW", app.on_quit)
    root.mainloop()


if __name__ == "__main__":
    main()