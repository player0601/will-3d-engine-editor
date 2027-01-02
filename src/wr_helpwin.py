import re
import tkinter as tk
from tkinter import ttk

WHATS_NEW = """WHAT'S NEW
----------------------------------------------------------------------------
GRID SNAP
  A drag now always moves by whole steps from where the thing is. It used to pull the lowest corner
             onto the grid, so a part that was not on the grid slipped out of its place. The same for
             resizing. Scale keeps the middle in place and moves both sides by one step. White square:
             right or up = bigger, left or down = smaller. Numbers typed in the side panel are no longer rounded to the grid
  Ctrl+'     To grid puts the selection on the grid when you want that

RUNNING LIGHTS
  Actors > Running lights: a light that jumps from lamp to lamp and flashes at each one. Press the
             button, click where the lamps go on floors, walls or ceilings, then Enter. Click a lamp
             and then its new place to move it, Backspace takes the last one back, Esc cancels
             Colour, speed, brightness, glow, extra lamps between, there and back, rounded corners.
             It runs in the 3D view as in the game. It is always on, scripts cannot stop it, and the
             game shows the glow of 10 at once

PARTICLES
  Actors > Particles: smoke, steam, fire, gas, sparks, torch fire and water. Pick one, set its
             direction and if it comes in puffs, then click in the 3D view. You see it live before
             and after placing. Click one in the list to change it. Gas can rise from a whole object.
             Colour, size and speed of smoke, steam, fire, gas and sparks are fixed in the game

LIGHTS AND SPEED
  Lights     clicking a light no longer changes how a baked level looks. Markers on the same spot:
             click again for the next one
  Shift+L    Preview level lights shows all lights on every wall, close to a bake without shadows
  Speed      effects outside the view cost nothing now, big levels with everything on run faster

AUTOSAVE, PLAY FROM HERE, MODEL CHECK, HIDE, CAMERA VIEWS
  Autosave   every 3 minutes a copy of unsaved work goes to the autosave folder of the editor, the
             newest 5 of each level. Your level file is never touched. If the editor did not close
             properly, it offers the copy next time. File > Open an autosaved copy. The time is in
             Tools > Preferences, 0 turns it off
  F6         Play from here: starts the game where the camera is, with enemies and scripts on
  F4         in the game marks what you look at. When you close the game the editor lists the marks:
             click one and it is selected, with the camera where you stood
  Playtest options (Shift+F5) now work in the rebuilt game: see what you look at (object, face,
             texture, solid or not, invisible walls in front), domains, scripts, collision, enemies
  Class box  suggests 16 more classes: blade traps, waterfalls, smoke, steam, portals...
  Ctrl+H     hides the selection, Shift+H shows only the selection, Alt+H shows everything again.
             Hidden things cannot be clicked, but they are still in the level and get saved
  Ctrl+`     Camera views. Ctrl+Shift+1 to 4 keep a view, Ctrl+1 to 4 go there, more in the window
  Tools > Check models (.tpl) finds faults that crash the game, such as bone weights that do not fit
             the points. Validate level (F8) looks at the models the level uses, too

SAFER SAVING, MORE UNDO
  Saving writes a new file first, so a full disk or a crash cannot ruin the old level
  New and Open ask to save, and count keys and scripts you have not applied yet
  Undo now covers music, the cutscene camera, baking, Add mesh box, Add texture and the size and
  facing buttons of actors
  If something goes wrong it is written to wr_lgedit_errors.txt in the editor folder
  Showing all ranges and links is about 12 times faster

PROJECTS - one folder per level
  File > Level projects. Each level gets a folder in the mods folder of the game (the editor makes
  it), with its textures, lightmaps and sounds inside. Everything you make goes there by itself.
  Make this level a project                     copies a level and the files of yours it uses
  Playtest (F5)                                 copies the project's files into the game first
  Put in the game / Take out of the game        same by hand, with the level. A game file that gets
                                                replaced is kept aside and comes back
  Share as zip                                  only what others need: unzip into the game folder
  Export to folder                              the same as loose files, into the [Export] folder of willrock.ini
                                                or one you pick

PLAYTEST IN THE REBUILT GAME
  F5 now starts WillRock_game.exe, which plays like Will Rock 1.2. It runs from a folder called
  editor_play in the game folder with its own copy of willrock.ini, so your settings stay as they are.
  File > Playtest options goes back to the test build (start at the camera, no enemies, debug info)

EXTRA FILES
  File > Extra files. Choose what is saved beside a level (.lmopts, .prims, .cine, .lpta, .tplsrc), if it
  goes into a folder called editor_files instead, and what goes along when you share or export

LIGHTMAP BAKE, ROTATION
  Dark blotches around beams, trims and touching blocks are gone. Things closer than 1.5 units cast
  no shadow, like in the shipped lightmaps ("Shadows start at" in the bake window, 0 = off)
  Lightmap pages: auto                          keeps the game's sharpness and adds another page
                                                whenever the last one is full
  Light the LPTA actors too                     ticked from the start
  Rotation step                                 45 degrees from the start. 0 = free. Angles typed in
                                                the properties are used exactly as typed

SPEED
  Big levels draw several times faster, most of all with lightmaps on. Dragging, clicking,
  dropping and undo no longer rebuild the whole level
  Opening level after level no longer keeps filling the memory
  Big levels open about three times faster, with a window that shows the progress

MESH TOOLS - more of what Blender has
  Ctrl+E while editing, or Geometry > Mesh tools. The main ones have buttons in the panels.
  With nothing picked, most of them work on the whole object.
 Cut
  Bevel (Ctrl+B)                                cuts or rounds sharp edges: the ones between
                                                the picked vertices, or around the picked faces
  Loop cut (Ctrl+R)                             vertex mode: pick both ends of an edge, the cut
                                                goes across it and all the way around
  Cut with a plane (K in face mode)             saws straight through, keep both or one half
  Subdivide                                     splits faces into smaller ones, no cracks
  Merge flat faces                              removes cuts that do nothing, for fewer faces
 Build
  Curved extrude                                pulls faces out along a curve: bent corridors,
                                                arches, pipe elbows, rings
  Inset / raise by an exact amount              same width on every side, optional height, and
                                                every flat side by itself if you tick it
  Poke                                          a point in the middle of a side: spikes, pits
  Fill holes, Give it thickness                 closes open ends, makes a thin sheet solid
  Mirror one half onto the other                model one half, get the other for free
  Pipe along the picked edges                   cables, rails and trims that follow edges
  Bars along every edge                         grates, cages, window frames
 Shape
  Bend, Twist, Taper                            with extra cuts first, so a plain box bends too
  Push or pull along the surface                makes a pipe fatter or thinner
  Make it round, Roughen                        balls from boxes, rocks and uneven ground
 Select
  Edge loop (Alt+L), Sharp edges                vertex mode. Sharp edges, then Ctrl+B
  Faces facing the same way                     face mode
  They keep the texture. Bake the lightmap again afterwards, new faces have no light yet

DRAW A DOMAIN, VISIBILITY ROOMS
  Add > Draw a domain                           choose what it does, press Draw it, then click the
                                                corners on the floor going round the edge. Enter or
                                                the first corner again finishes, Backspace takes the
                                                last corner back, Esc cancels
  Enemies that walk somewhere first             "They walk to" > I will click the place. It makes a
                                                waypoint they go to
  Spawn areas                                   "Spawn area of a domain". Enemies then appear there
                                                and not all over the domain
  Add > Visibility rooms                        the game draws only the room the camera is in and the
                                                rooms linked to it
   1. Draw a room                               one for each room, corridor and yard. Let them touch
                                                or overlap in doorways, leave no gaps
   2. Work out the links                        looks from every room to every other one and links what
                                                can be seen. Doors count as open. Change links by
                                                clicking names in the right list
   3. Check                                     objects never drawn, floor outside every room, names
                                                that do not exist. Click a line to go to it
   4. Always draw the selected objects          for the sky and other things seen from everywhere
  Show only what the game would draw            fly through the level and see what disappears

WATER AND LAVA
  Add > Water or lava                           press Draw it, click the corners of the pool going
                                                round the edge. Choose if you click on the bottom
                                                of the pool or on its edge
  Fill the pool I click in                      one click on the bottom. The surface spreads until it
                                                meets the walls, any shape, like the acid in 7_1
  Fill the selected flat object                 a plane (or any flat object, holes too) becomes the
                                                surface
  Depth                                         empty measures down to the floor. Below about 2 the
                                                player swims, and dives
  Waves, flow, colour, how far you see          pick one or type your own numbers
  Lava, or acid                                 kills on touch by itself. Fireballs and haze are
                                                optional, the sound area is made with it
  Change the selected one                       click a water or lava, the window shows its values,
                                                change them and press it. Works on the game's own too
  The game allows 30 of them in one level. Bake the lightmap afterwards

CUT OUT A SHAPE
  Add > Cut out a shape                         select meshes, domains, water or lava, press Draw the
                                                shape, click the corners. Cuts a hole, keeps only the
                                                inside, or only cuts the lines
  Dig a pit                                     a depth gives the hole walls and a bottom, ready for
                                                water. Meshes only
  Whole faces only                              removes faces and cuts none, for a stepped edge

PREFABS AND PARTS
  Add or Object > Prefabs and parts             take doors, lifts, breaking steps, buttons or
                                                scenery out of any level in the scenes folder,
                                                with the triggers they work with, or place your
                                                own saved prefabs
  Placing                                       choose Place one (stops after one click) or
                                                Place several (until you press Esc). R turns
                                                90 degrees, Shift+R 15, PageUp / PageDown raise
                                                or lower. Every copy gets its own
                                                names, so its triggers move only that copy
  Object > Save selection as prefab             keeps it in the editor's prefabs folder, for any
                                                level. It offers to take connected triggers too
  After placing                                 bake the lightmap again, copies come unlit

FIND, THEMES, THROWS
  Ctrl+F, or the Find box over the level list    type part of a name, class, texture or
                                                script word and the list shows only what
                                                fits. Several words must all fit. Enter
                                                goes to the next one, Esc clears it
  Ctrl+Shift+F                                  select by name pattern (was Ctrl+F)
  Tools > Themes                                click a theme to try it at once, change any
                                                colour, save your own. Four new themes. The
                                                empty space in the 3D view is black now
  Trampolines and sob_katapult                  the link to the target is the real flight
                                                path, with its height and time. Click the
                                                target to see what throws you there
  Del on an LPTA actor                          removes the actor and its model. The log
                                                names scripts that still mention it
  Lightmap smoothing                            now also blends between separate objects whose
                                                corners touch, like a floor made of planes
  Select > Doubled objects                      finds extra copies lying in the same spot.
                                                They bake too dark, so the bake offers to
                                                delete them first
  Texture single faces (right panel)            works on objects and on actor parts: click
                                                faces, pick a texture, Set on faces. Or click
                                                a picture in the Textures tab

FLAGS AND ACTORS
  A level needs at least one solid object, or the game crashes while loading it. Saving,
  Playtest and Validate level now warn about that
  Flags button (right panel), or Geometry menu  tick what an object should do: glass,
                                                glow, bright, both sides, invisible wall
                                                for the player or enemies, moving texture.
                                                Works on objects and actor parts, and on
                                                several at once
  Click an actor                                change its name, class, model name, place,
                                                facing, scale and part name. Scripts that
                                                named it follow the new name
  ACTORS ONLY: Facing (&bb &bbv), picture sheets (&atf) and sliding textures (&atu &atv)
  do nothing on normal objects, so the window turns the object into an actor.
  The game's own levels also use &tra &trb &h &plrc &aic only on actors. Fine on normal
  objects: &ds &ln &nc &nf &fl &vis.
  Converting an object to an actor (or back) now keeps its lightmap and flags.

VERTEX MODE - now with the same keys as the face editor
  A  Alt+A  Ctrl+I  L  Ctrl+=  Ctrl+-           all, none, invert, linked, grow, shrink
  G R S then X Y Z                              grab, rotate, scale, lock an axis
  E  F  K  M                                    extrude open edges, make a face, cut
                                                edges, merge
  Shift+D  P  X                                 duplicate, separate, delete
  O                                             soft move: nearby vertices follow
  J                                             turn the diagonal between two triangles.
                                                Corners of a moved outline turn by
                                                themselves, so they no longer sink in
  U                                             unstretch the texture on the faces around the
                                                selection. Or tick "Keep textures from
                                                stretching" and it happens after every move
  Shift+F  Tab                                  to face mode with the selection, leave

TEXTURES AND COLOURS
  Geometry > Fix stretched texture              lays stretched faces out flat at the normal
                                                texture size, upright or following the faces
                                                next to them
  Actors > Make buttons, lifts, altars and more buttons, levers, lifts, sliding doors, blades, breaking
                                                walls and crates from your own objects; altars, jump
                                                pads, barrels, catapults placed by clicking
  Actors > Connect what is selected             choose what a button, door, area or pickup starts
  Actors > Match animation to sound             makes OPEN, CLOSE and the others exactly as long
                                                as the sound they play. Also in F9, Sequences,
                                                where Play now plays the sound too
  Geometry > Fit texture to sides               the whole picture on every flat side, so a
                                                door or a sign is not cut off. Also Texture
                                                size 0 when adding a mesh
  Add > New texture                             make one from a picture or a pattern
  Add > Text texture                            type words, pick a font, colour each letter,
                                                see-through or solid background
  Add > Plain coloured object                   solid, see-through or bright; no mirror
  Object > Plain colour                         the same on a selected object
  Right click in the texture panel              recolour a copy, new texture

SOUNDS
  Add > Sound or sound domain                   bring in a sound and place it
  Level > Sounds and music                      listen to them, set the music
  View > Hear the level while flying            domains play as you enter them

VIEW: RANGES AND LINKS
  Door opening distance, sound and light ranges, kill areas, who triggers what,
  sizes and a player size marker

MIRROR LIGHT BEAM (sfx_mirrors, level 5_3)
  Hidden until something sends it UNLOCK, then the beam and glow stay on

LIGHTMAPS GO TO textures\\lm
  Baking now writes the lightmap into textures\\lm, like the game's own ones. An older copy
  of the same lightmap in textures is moved there and replaced. The first time a file there is replaced, the original is
  kept beside it as .pct.bak

CUT A NEW FACE INTO THE MIDDLE OF A SIDE
  Tab on the object, click the side, press Whole flat side in the panel, then I. Move the
  mouse toward the middle and click. The texture stays where it was. Then E pushes the
  new face in or out, X deletes it and leaves a hole

EDIT MODE (Tab on a selected mesh) - Blender keys
  click / Shift+click / Alt+click / Ctrl+drag   select faces, add, connected piece, box
  A  Alt+A  Ctrl+I  L  Ctrl+=  Ctrl+-           all, none, invert, linked, grow, shrink
  G R S then X Y Z                              grab, rotate, scale, lock an axis
                                                (Shift fine, Ctrl snap, click/Enter OK,
                                                right click/Esc cancel)
  E  I  Shift+D  X  Alt+N  P  U                 extrude, inset, duplicate, delete, flip,
                                                separate, re-project UVs
  The face panel has TEXTURE (set, paint by clicking) and UV tools (offset, rotate,
  scale, flip, fit, auto-texturize).

OBJECTS
  G move, R rotate, Alt+S scale (the same modal keys as edit mode).
  Move / Rotate / Scale tools (2 3 4) show HANDLES: drag an arrow, ring or cube.
  The square between the arrows moves on the ground. View > Move / rotate / scale
  handles turns them off. Frame selection moved to "." (period).
  Stretching a rotated object follows its own sides, so it keeps its shape. A flat
  plane has no handle for its thickness. Untick Own axes in the toolbar to stretch
  along the world's X / Y / Z instead, which slants it. With snap on, everything
  moves in whole steps from where it is, so parts and copies stay lined up.
  W A S D fly without the right mouse button (not in edit mode, not with Ctrl/Alt).

GEOMETRY MENU
  Stretch / resize to an exact size, Boolean subtract / union / intersect (select the
  object(s) to change, then the cutter LAST), Separate by loose parts / nearby pieces /
  grid (shipped levels group faces by texture, so one object can be scattered).

+ MESH
  box, plane, cylinder, cone, sphere, tube, battlements, stairs, spiral stairs, arch -
  each with its own settings, placed at the view centre. Edit primitive rebuilds the
  selected one with new settings (kept in <level>.lg.prims.json, see File > Extra files).

CINEMATIC CAMERA EDITOR (F7)
  Key the viewport camera (K), smooth or eased curves, cuts, FOV and roll keys, new
  cutscenes, play and look through. Apply bakes one key per frame into the level.
  Music sync tools (tick it on the left): the song's BPM shows bars and beats on the
  timeline and keys snap to them.

SCRIPTS
  Every script box autocompletes (Ctrl+Space, or just type): sections after [, keys for
  the current section, names of things in the level, commands, Yes/No. Problems are
  underlined - hover the line to read why. Actors show the TEMPLATE script and the
  selected NODE's own script (a lava's fog lives on its &dom_&fog node).

ANIMATE PARTS (F9) - keyframes like the camera editor
  Pick an actor, click a part in the viewport, pose it with the handles (or G R Alt+S)
  and press K. Keys are sparse; between them the part glides (flowing, ease at keys,
  linear or step) and turns about its Pivot (centre, a side for a hinge, or custom).
  Scrub or play in the viewport, motion path and pivot shown. Auto-key, Type values,
  Loop (with whole turns for blades), Make sequences from keys. Apply bakes one key per
  frame into the level and keeps your keys in <level>.lpta.json. Works on your own
  objects too: Actors > Convert selection to LPTA actor first.

ACTORS
  Convert selection to LPTA actor can combine several meshes into ONE actor.
  Keyframe editor (raw tracks) > Class setup explains what the class does, which
  sequences it needs, checks them, and sets up a swinging / sliding door, lever or lift
  in one click.
  Actors > Links: who targets whom.

PLAYTEST (F5)
  Saves a copy and starts the bundled box_test.exe in that level. File > Playtest options
  (Shift+F5): start where the editor camera is, god mode, no enemies, all weapons / the
  level's start weapons / shovel only, window or full screen, no fog / spots / flashes,
  and which parts of the DEBUG INFO overlay show (domains in 3D and the ones you are in,
  their scripts, player, weapon, enemies, crosshair target, frame rate, collision).
  F3 in the game hides / shows the overlay.
"""


KEEP = {"LPTA", "SNIA", "UV", "UVS", "AI", "LG", "TPL", "CSG", "MP", "SP", "FX", "IACTION", "IACTIONS",
        "F1", "F5", "F7", "F8", "F9", "GL", "OBJ", "FBX", "WRA", "PCT", "DXT", "LOD", "ID", "XYZ"}


def _nice(h):
    out = []
    for i, w in enumerate(h.split(" ")):
        core = w.strip("()[],.:;'\"-")
        if core.upper() in KEEP or any(ch.isdigit() for ch in core):
            out.append(w)
        elif i == 0:
            out.append(w[:1].upper() + w[1:].lower())
        else:
            out.append(w.lower())
    return " ".join(out)


def _is_heading(lines, i):
    s = lines[i].rstrip()
    if not s or s[0] in " \t" or len(s) > 72:
        return False
    letters = [c for c in s if c.isalpha()]
    if len(letters) < 3:
        return False
    if s != s.upper():
        return False
    if set(s.strip()) <= set("-=_ "):
        return False
    nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
    prv = lines[i - 1].strip() if i > 0 else ""
    dashed = lambda t: len(t) >= 6 and set(t) <= set("-=")
    return dashed(nxt) or dashed(prv) or not prv


def open_help(root, title, body, theme, whats_new=False):
    if whats_new:
        body = WHATS_NEW + "\n\n" + HOWTO + "\n\n" + body
    win = tk.Toplevel(root)
    win.title(title)
    win.configure(bg=theme["bg_panel"])
    win.geometry("1060x720")
    top = ttk.Frame(win)
    top.pack(fill="x", padx=6, pady=(6, 2))
    ttk.Label(top, text="Search").pack(side="left")
    q = tk.StringVar()
    ent = tk.Entry(top, textvariable=q, width=34, bg=theme["bg_field"], fg=theme["fg_text"],
                   insertbackground=theme["fg_text"])
    ent.pack(side="left", padx=4)
    count = ttk.Label(top, text="", foreground=theme["fg_dim"])
    main = ttk.Frame(win)
    main.pack(fill="both", expand=True, padx=6, pady=4)
    toc = tk.Listbox(main, width=34, bg=theme["bg_field"], fg=theme["fg_text"],
                     selectbackground=theme["accent"], exportselection=False, activestyle="none",
                     font=theme["font_small"])
    toc.pack(side="left", fill="y")
    sb = ttk.Scrollbar(main, orient="vertical")
    txt = tk.Text(main, wrap="none", bg=theme["bg_panel2"], fg=theme["fg_text"], font=theme["font_small"],
                  borderwidth=0, yscrollcommand=sb.set, padx=10, pady=6)
    sb.config(command=txt.yview)
    sb.pack(side="right", fill="y")
    txt.pack(side="left", fill="both", expand=True, padx=(6, 0))
    txt.insert("1.0", body)
    txt.tag_configure("head", foreground=theme["accent"], font=theme.get("font_head", theme["font_small"]))
    txt.tag_configure("hit", background="#5a4a12")
    txt.tag_configure("cur", background="#b38a16", foreground="#000000")
    lines = body.split("\n")
    heads = []
    for i in range(len(lines)):
        if _is_heading(lines, i):
            heads.append((i + 1, lines[i].strip()))
            txt.tag_add("head", "%d.0" % (i + 1), "%d.end" % (i + 1))
    for _ln, h in heads:
        toc.insert("end", _nice(h))
    txt.config(state="disabled")

    def jump(_e=None):
        sel = toc.curselection()
        if not sel:
            return
        ln = heads[sel[0]][0]
        txt.yview_moveto(0)
        txt.see("%d.0" % ln)
        txt.yview("%d.0" % ln)
    toc.bind("<<ListboxSelect>>", jump)

    state = {"hits": [], "i": -1, "q": ""}

    def find(direction=1):
        s = q.get().strip()
        if not s:
            return
        if s != state["q"]:
            txt.tag_remove("hit", "1.0", "end")
            hits = []
            start = "1.0"
            while True:
                pos = txt.search(s, start, stopindex="end", nocase=True)
                if not pos:
                    break
                end = "%s+%dc" % (pos, len(s))
                txt.tag_add("hit", pos, end)
                hits.append((pos, end))
                start = end
            state.update(hits=hits, i=-1, q=s)
        hits = state["hits"]
        if not hits:
            count.config(text="no match")
            return
        state["i"] = (state["i"] + direction) % len(hits)
        a, b = hits[state["i"]]
        txt.tag_remove("cur", "1.0", "end")
        txt.tag_add("cur", a, b)
        txt.see(a)
        count.config(text="%d of %d" % (state["i"] + 1, len(hits)))
        ln = int(a.split(".")[0])
        k = max([j for j, (hl, _h) in enumerate(heads) if hl <= ln] or [None]) if heads else None
        if k is not None:
            toc.selection_clear(0, "end")
            toc.selection_set(k)
            toc.see(k)
    ent.bind("<Return>", lambda _e: find(1))
    ent.bind("<Shift-Return>", lambda _e: find(-1))
    ttk.Button(top, text="Next", command=lambda: find(1)).pack(side="left")
    ttk.Button(top, text="Prev", command=lambda: find(-1)).pack(side="left", padx=(4, 0))
    count.pack(side="left", padx=8)
    ttk.Button(top, text="Close", command=win.destroy).pack(side="right")
    win.bind("<Control-f>", lambda _e: (ent.focus_set(), ent.select_range(0, "end")))
    win.bind("<Escape>", lambda _e: win.destroy())
    ent.focus_set()
    return win


HOWTO = """HOW TO: DAY AND NIGHT
----------------------------------------------------------------------------
  1. Actors > Day and night (also in the Lightmap menu).
  2. Set how long day, night and the fade last, pick the two sky pictures, press Apply.
     A level that has a sky of its own: choose "Use the level's own sky" to keep its shape.
  3. The yellow line is the way of the sun. Turn the path to choose where it rises.
  4. In the light list mark your own lights Day only, Night only or Always. The tick box adds
     a sun, a moon and two sky glows.
  5. Bake lightmap, so the light on the level changes too. Then save the level.
  6. For an original level that already has its lightmap do not bake. Press Make the night lightmap
     instead: it makes a darker, bluer copy of the level's own lightmap and joins several pages
     into one, because the game can fade only one. The original pictures are not changed.
  7. "Show in the 3D view" switches between the day and the night look. Nothing is saved by it.

HOW TO: ROTATE
----------------------------------------------------------------------------
  1. Select something and press 3. Three rings show: X red, Y green, Z blue.
  2. Drag a ring. The angle shows above it. It turns in steps of 45 degrees
     (Step on the toolbar, 0 = free). Shift is slow.
  3. Or press X, Y or Z to choose the axis (the thick ring) and drag the object itself.
  4. To turn around an edge (a door, a lid, a drawbridge, anything): tick Pick edge on the
     toolbar (off at first). The white dots are the edges. Click one and that edge is the axis, or drag from the dot to turn right away. The
     blue line shows it. A slanted edge gets its own ring, E. Press R to turn around it too.
     The dot in the middle goes back, and so does unticking Pick edge. In F9 the part then turns around that edge between its keys.
     Object > Set rotation to zero puts a placed actor back to its original direction.

HOW TO: CHANGE OR DELETE ONE PART OF AN ACTOR
----------------------------------------------------------------------------
  1. Click the part, press Delete and answer Yes for only that part, No for the whole actor.
     "Delete this part" in the panel does it without asking.
  2. Actors > Actor parts shows every part, also the ones you cannot see (Sun_path, empty ones).
     There you can rename, move, duplicate and delete them.
  3. To reshape a part: Copy out as object, edit the object, delete the old part, select the
     object and press Add selected object as a part. Give it the old name if the game needs it.

HOW TO: MAKE A CUTSCENE AND START IT
----------------------------------------------------------------------------
  1. Actors > Cinematic camera editor (keyframes) - or press F7.
  2. New cutscene...: give it a name, a length in frames and frames per second.
     nmbLocks = 1 means it waits until something sends it UNLOCK; 0 plays it as soon
     as the level starts.
  3. Fly the viewport camera to the first shot (W A S D, right mouse to look), press K.
     Move along the timeline (frame box or the curve ruler), fly to the next shot, K.
     "Look through the camera" plays it back in the viewport; Space plays and pauses.
  4. A hard jump between two shots: go to that frame and press Cut here.
  5. Apply to level, then save the level.
  6. START IT (only needed with nmbLocks = 1). Add > Add domain trigger, place the box
     where the player walks in, then in its Script box: Insert template >
     "Cinema / Cutscene trigger" and set objName to the cutscene's name
     (Actor_cinematic_1 ...). A cinema is started with cmd = "UNLOCK", not START.
     A lever or any ON_COMPLETE can send the same UNLOCK instead.
  7. Things that happen during the shot (fades, opening a gate) go in the cutscene's
     TEMPLATE script as [FRAME_n] blocks: select the cutscene's anchor (Actor_cinematic_N
     in the object list), and in its Template script box pick
     "Cutscene - fades and a mid-shot command" > Use. Change the frame numbers so they lie
     inside the cutscene's frame range, then Apply script.

HOW TO: CUT A CUTSCENE TO MUSIC
----------------------------------------------------------------------------
  1. F7, tick "Music sync tools" on the left, pick the cutscene, pick the Song.
  2. Type the BPM, or Tap along, or "Find it from the song". x2 / ÷2 if it is double
     or half. Turn on Click and press Space: the clicks must fall on the beat.
  3. "from (s)" = where in the song the cutscene starts. Stand on the first strong beat
     and press "Bar starts here" if the bars are counted from the wrong beat.
  4. Snap to bar / beat / half / quarter. Keys you drag, Shift+K and K while playing land
     on the beat. "Keys to beats" moves the keys you already have.
  5. Apply to level, then "Put the song in the cutscene", then save the level. That piece
     of the song is saved as a wav in the sounds folder: send it along with the level.

HOW TO: ANIMATE AN OBJECT WITH KEYFRAMES (F9)
----------------------------------------------------------------------------
  1. Your own object: select it, Actors > Convert selection to LPTA actor..., pick the
     class. A shipped actor (door, lift, lever) can be animated as it is.
  2. Press F9 (Actors > Animate parts). Pick the actor at the top left.
  3. Click the part in the viewport. Set its Pivot: "-X side" etc. for a hinge, "custom"
     for any point. The cyan cross in the viewport shows it.
  4. Frame 0: press K (keys the rest pose). Type 30 in Frame, rotate / move the part
     with the handles or G R Alt+S, press K. Repeat for more keys. Shift+K keys and
     steps forward by the step. Auto-key keys every finished move for you.
  5. Between keys: flowing (smooth through the keys), ease at keys (stops softly at each),
     linear, snap (waits, then jumps), slow start, slow stop, overshoot, bounce, spring.
     "From this key on" sets it for one key. Snap: frames / move / turn rounds your keys
     (turn 15 or 90 for doors). The cutscene window (F7) has the same choices, and its More
     menu can look at or fly around the selected thing, hold still and shake. Drag diamonds on the curve to retime, squares to change a value.
  6. Space plays it in the viewport. Make from keys writes the sequences the class
     needs (door OPEN / CLOSE, lever PUSH / POP, blade ROTATE, otherwise ANIM).
  7. Apply to level, then save the level. Your keys stay editable: F9 again later.
  Spinning blade: key frame 0, then Loop: last key = first with 1 whole turn.

HOW TO: MAKE A DOOR
----------------------------------------------------------------------------
  Quick way: select the door (or both wings of a double door), Actors > Make a swinging door.
     Choose the hinge side and which way it opens. The blue line is the hinge, the arc is
     the swing. Make door, save, done: it opens when the player comes near. F9 changes it.
  By hand:
  1. Build the door leaf from meshes (+ Mesh > box, or your own model).
  2. Select it (Shift+click to add more parts), Actors > Convert selection to LPTA
     actor..., Class = door, tick "Combine all selected into ONE actor" for several parts.
  3. F9 (Animate parts): Pivot = the hinge side, K at frame 0, rotate it open at frame
     30, K, Make from keys (OPEN / CLOSE). Or Actors > Keyframe editor (raw tracks) >
     Class setup > Swinging door (choose the hinge edge) or Sliding door. Either way
     the door rests closed. Apply to level. The checklist must show no red lines.
  4. Select the door's anchor (the actor's inspector: "Select the whole actor") and in
     its Script box: Insert template > "Door / Auto-opening, with sounds".
     radOpen = how close the player must be. For a locked door use
     "Door / Locked, needs a key" (nmbLocks = 1) and unlock it from a lever, a key
     pickup or a trigger.
  Why: the game needs sequences named exactly OPEN and CLOSE, starts the door at the
  END of CLOSE, and stretches OPEN to CLOSE's length. Without them it never moves.

HOW TO: MAKE A LEVER THAT OPENS SOMETHING
----------------------------------------------------------------------------
  1. Model the lever, Convert selection to LPTA actor..., Class = button.
  2. Keyframe editor (raw tracks) > Class setup > Lever / switch (PUSH / POP of the same length). Apply.
  3. Anchor script: Insert template > "Button / Lever that unlocks things", set objName
     to the door / lift / domain it should act on (autocomplete lists every name in the
     level). isPushOnce = 1 makes it a one-shot.

HOW TO: MAKE A LIFT
----------------------------------------------------------------------------
  1. Model the platform, Convert selection to LPTA actor..., Class = dynamic.
  2. Keyframe editor (raw tracks) > Class setup > Lift (up / down): sequences UP and DOWN, and the template sheet
     gets [DYNAMIC] isStartAnim = No / isCycleAnim = No so it waits. Apply.
  3. Start it from a lever or a trigger: [ON_ACTIVATE] objName = "<the lift>",
     cmd = "START", s1_name = "UP" (Insert template > "Dynamic / Trigger for a moving
     object" has the exact lines). Use s1_name = "DOWN" to bring it back.

HOW TO: MAKE A SPINNING OR SWINGING BLADE (SOB_BLADE)
----------------------------------------------------------------------------
  1. Model the blade with its pivot at the centre, Convert selection to LPTA actor...,
     Class = sob_blade.
  2. Keyframe editor (raw tracks) > Class setup > Spinning blade: frames per turn, the axis, and the DEADLY frames
     (it only kills between them). Apply.
  3. Nothing else is needed: it loops from level start. cmd = "TOGGLE" stops and starts
     it. A killArea object in [SOB_BLADE] widens the kill zone to that outline.
  Crashes to avoid: a blade with no sequence, and a trackObj naming a part that does not
  exist. Class setup checks both.
  Easiest alternative: Actors > Export actor to library (.wra) on a shipped blade
  (lev_1_3_rotunda's S3DActor_blade_01) and Import actor from library in your level.

HOW TO: MAKE A BREAKABLE WALL OR PROP
----------------------------------------------------------------------------
  Wall / steps / bridge (sob_niche): Convert selection to LPTA actor..., Class = sob_niche.
  Its sheet: Insert template > "Prop / Breakable niche" ([NICHE] nPiece = pieces,
  distFromEdge). It breaks on damage, or when sent cmd = "UNLOCK" / "ACTIVATE".
  Prop (dyn_destroy): Class = dyn_destroy. [DESTROY] damage = how much it takes. Its first
  sequence plays once as the debris animation; parts named geom_debris and
  geom_debris_left stay hidden until it breaks.

HOW TO: MAKE A TRIGGER VOLUME (MESSAGE, MUSIC, UNLOCK ANYTHING)
----------------------------------------------------------------------------
  Add > Add domain trigger, size it with the handles or Stretch / resize, then in the
  Script box Insert template > one of the "Trigger / ..." entries. isActOnce = Yes fires
  once. objName_1 .. objName_8 send the same cmd to more targets; [ON_ACTIVATE_1] sends
  a different one. Actors > Links: who targets whom shows every connection in the level.

HOW TO: PLAY AN ACTOR'S ANIMATION WHEN YOU WALK IN (&DOM_ACT)
----------------------------------------------------------------------------
  For LPTA actors of the class dynamic. The quick way:
  1. Add > Add domain trigger, kind "Action / script trigger" (&dom_action). Put it where the
     player walks.
  2. Select the domain, Actors > Connect what is selected (what it starts)...
     When = the player walks in, Works on = your actor, What it does = plays <animation>. Connect.
  By hand, in the domain's Script box:
     [DOM_ACTION]
     isActive = Yes
     isActOnce = Yes

     [ON_ACTIVATE]
     objName = "Actor_statue"
     cmd = "START"
     s1_name = "MOVE"
     b1_isLoop = No
     delay = 0

     isActOnce   Yes = works once, No = every time you walk in
     objName     the actor's anchor name, not the name of a part
     s1_name     the animation (sequence) name
     b1_isLoop   Yes = repeats. Left out = plays once
     delay       seconds to wait first
  And in the actor's own Script box, so that it waits for you (Connect writes this by itself):
     [DYNAMIC]
     isStartAnim = No
  Without that line its first animation runs from the level start.
  More:
  - Play another one afterwards: add [ON_ACTIVATE_1] with the same objName, the next s1_name and
    delay = the length of the first. Or put [ON_COMPLETE] with START in the actor's script: it
    runs when an animation that plays once has ended.
  - When the player leaves: the same lines under [ON_DEACTIVATE], with isActOnce = No.
  - cmd = "STOP" stops it where it is. cmd = "TOGGLE" stops it, and goes on when used again.
  - The sequence names are in the Keyframe editor (raw tracks), list Sequences.
  Nothing happens? The sequence name is wrong (the game says nothing), objName names a part, the
  domain has already worked once, or the actor is not dynamic. Other classes do not play a named
  sequence: door wants OPEN / CLOSE, button wants PUSH / POP, sob_blade wants TOGGLE, and enemies
  choose their own.

HOW TO: PLAY A SOUND WHEN AN ACTOR STARTS TO MOVE
----------------------------------------------------------------------------
  A sound domain (&dom_snd) cannot be locked: nmbLocks does nothing, it plays as soon as the
  player is inside. Give the sound to the dynamic actor instead, in its Script box:
     [SOUND_CHN]
     minDist = 15
     maxDist = 55

     [SOUND]
     name = "my_sound"
     action = "START"
     isInfLoop = No
     isDisable3D = Yes
  It plays when the actor is started, after the delay of the START, and plays to its end.
  action can also be STOP, COMPLETE, LOCK or UNLOCK.
  animSeq = "MOVE" instead of action plays it with that animation and cuts it off when the
  animation ends. isDisable3D = Yes sounds the same everywhere.

HOW TO: TURN A .TPL MODEL INTO OBJECTS YOU CAN EDIT
----------------------------------------------------------------------------
  Select the model in the level, then Actors > Turn an LPTA actor or .tpl model into objects, or the
  Turn into objects button under its animations.
  Pose: how it stands now, or any of its animations and how far into it.
  Make: one object per part (easier to edit) or one object. A very big model still becomes a few
  objects, because the game draws only 5000 corners per object.
  Its textures are added to the level's texture list. The .tpl file is not changed.
  The result is normal scenery: it no longer moves or acts. If the level has a lightmap, bake it again.

HOW TO: MAKE A TELEPORT OR LEVEL EXIT
----------------------------------------------------------------------------
  Add a domain trigger and Insert template > "Teleport / Within the level (to an anchor)" (add a SNIA
  anchor with the anchor name where the player should arrive), or "Teleport / Level exit (load another scene)"
  with sceneName = the next level. The locked variants wait for an UNLOCK.

HOW TO: EDIT AN ACTOR'S PARTS (UI.LG, DOORS, STATUES)
----------------------------------------------------------------------------
  An LPTA actor is a template of several parts placed by one anchor (SNIA). In ui.lg the
  parchment, logos and torches are all parts of the actor "Base".
  - Click a part to select just it. G / R / Alt+S or the handles move, turn or scale
    that part; Tab edits its faces (extrude, texture paint, UVs) like any mesh.
  - "Select the whole actor (its anchor)" in the part's inspector moves everything.
  - "Select all parts" selects every part, for moving them together inside the actor.
  - The template script (behaviour of every copy) and the part's own Node script are
    both in the inspector.
  - Save writes the changed parts back into the actor's template.
"""
