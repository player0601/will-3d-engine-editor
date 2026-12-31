import re

RULES = {
    "door": dict(
        title="door (doorDOOR, gs_shared/door.cpp)",
        does="Opens when a player (or, unless told CLOSE, an NPC) comes within radOpen, closes again when "
             "nobody is near. Locked doors say \"locked\" when you are within 3 units.",
        seqs=[("OPEN", "plays forward when it opens"), ("CLOSE", "plays when it closes")],
        start="Starts at the END of CLOSE. That frame must be the closed pose, or the door stands "
              "half open when the level loads.",
        keys="[DOOR] nmbLocks, radOpen (18), isOneWay, isOpenOnce, isOpen, isOpenForever",
        cmds="cmd = OPEN / CLOSE / UNLOCK / LOCK",
        notes="OPEN is stretched to the length of CLOSE, so give them the same frame count. "
              "Without OPEN or CLOSE the game does not crash: the door never moves at all."),
    "button": dict(
        title="button (bttnBUTTON, gs_shared/button.cpp) - levers and switches",
        does="Pushed by the player's use key (or shot, with isCanShoot). PUSH fires its IActions "
             "(ON_ACTIVATE); POP brings it back (ON_DEACTIVATE).",
        seqs=[("PUSH", "plays when used"), ("POP", "plays when it springs back")],
        start="Starts in POP at the time PUSH lasts - with equal lengths that is the END of POP, "
              "which must be the rest pose.",
        keys="[BUTTON] nmbLocks, isPushOnce, isCanShoot",
        cmds="cmd = PUSH / POP / UNLOCK",
        notes="Give PUSH and POP the same length, else the lever starts part-way through POP."),
    "dynamic": dict(
        title="dynamic (dynDYNAMIC, gs/dynamic.cpp) - lifts, gears, moving props",
        does="Plays its first sequence from level start (looped) unless the sheet says otherwise; "
             "scripts start any named sequence.",
        seqs=[],
        start="First sequence, at its start frame.",
        keys="[DYNAMIC] isStartAnim (Yes when it has sequences), isCycleAnim (Yes); "
             "[DYN_PROP] PLACE_GROUND, PLACE_GROUND_EVERY_FRAME, PLACE_GROUND_ON_WATER",
        cmds="cmd = START with s1_name = \"<SEQUENCE>\", STOP, TOGGLE",
        notes="A START naming a sequence that does not exist is ignored. A lift wants isStartAnim = No "
              "and isCycleAnim = No, then START \"UP\" / \"DOWN\" from a button."),
    "sob_niche": dict(
        title="sob_niche (wrsobNICHE, Sources/sob_niche.cpp) - breakable walls, steps, bridges",
        does="Breaks into nPiece pieces when it gets ACTIVATE or UNLOCK, or when damaged. The pieces "
             "fall and fade.",
        seqs=[],
        start="No animation is played.",
        keys="[NICHE] nPiece, distFromEdge (1.2 walls, 0.05 floors), tex (broken faces), SoundBreak, "
             "SoundBreakRadMin (15), SoundBreakRadMax (80)",
        cmds="cmd = ACTIVATE or UNLOCK breaks it",
        notes="Sequences are ignored. Keep it a single closed mesh so the pieces look solid."),
    "sob_blade": dict(
        title="sob_blade (wrsobBLADE, Sources/sob_blade.cpp) - spinning / swinging blades",
        does="A dynamic that plays its first sequence in a loop and kills (5000 damage) while deadly: "
             "anyone within 5 units of the anchor and less than 1 unit from the blade's plane, or inside "
             "a killArea outline. TOGGLE stops it at the end of the sequence and starts it again.",
        seqs=[("(first)", "the spin / swing, looped - shipped: ROTATE 0-49 over 1000 ms")],
        start="First sequence, looping from level start.",
        keys="[SOB_BLADE] isForwAxisX / isForwAxisY (the plane the blade turns in; Z by default), "
             "killArea (an object whose outline is the kill zone), trackObj + killRangeMin/Max "
             "(deadly while that part is inside the range, moving down the axis)",
        cmds="cmd = TOGGLE",
        notes="Without trackObj it is deadly from the sequence's action frame 1 to action frame 2 "
              "(1_3's blades: 2-14, 15-27, 28-40, 39-2 so they take turns). Class setup > Spinning "
              "blade writes those. A blade with NO sequence crashes the game at load, and so does a "
              "trackObj naming a part that does not exist."),
    "dyn_destroy": dict(
        title="dyn_destroy (dstrDESTROY, gs_shared/dyn_destroy.cpp) - breakable props",
        does="Takes damage until [DESTROY] damage (2) is used up, then breaks: the first sequence "
             "plays once as the debris animation, stays 5 s, fades over 1 s.",
        seqs=[],
        start="First sequence at frame 0 (if any).",
        keys="[DESTROY] damage, isPlaceGround, iniSpeed, iniMomentum",
        cmds="-",
        notes="Nodes named geom_debris and geom_debris_left are hidden until it breaks."),
    "cinema": dict(
        title="cinema (cinDATA_ENTITY) - a cutscene", does="See the cinematic camera editor (F7).",
        seqs=[("ANIM", "the frame span of the level's camera path")], start="-",
        keys="[CINEMA] nmbLocks, isSuspendAction; [FRAME_n] actions", cmds="UNLOCK starts it", notes=""),
    "water": dict(title="water", does="A water surface with waves.", seqs=[], start="-",
                  keys="[WATER], [FOG], [CAUSTICS], [REFLECTION]", cmds="-",
                  notes="Fog and caustics live on their own nodes' scripts (Node script pane)."),
    "lava": dict(title="lava", does="A lava surface with waves and blobs.", seqs=[], start="-",
                 keys="[WATER], [LAVA], [FOG]", cmds="-",
                 notes="The fog volume's [PTE_SHADER] is on the &dom_&fog node - edit it in the Node script pane."),
    "": dict(title="static prop (no class)", does="Just geometry that can be placed as an actor.",
             seqs=[("IDLE", "gives it a bounding volume so it can be hit")], start="-", keys="-",
             cmds="-", notes=""),
}


_SND = ('[SOUND_CHN]\nminDist = 20\nmaxDist = 60\n\n'
        '[SOUND]\nname = "%s"\nisInfLoop = 0\nisSkipSame = 1\nanimSeq = "%s"\n\n'
        '[SOUND_1]\nname = "%s"\nisInfLoop = 0\nisSkipSame = 1\nanimSeq = "%s"\n')

STARTER = {
    "door": ("[DOOR]\nnmbLocks = 0\nisOpenOnce = 0\nradOpen = 10\n\n"
             + _SND % ("object_door_open_2", "OPEN", "object_door_close_2", "CLOSE")),
    "button": ('[BUTTON]\nisPushOnce = 1\n\n'
               '[ON_ACTIVATE]\nobjName = "Actor_door_1"\ncmd = "UNLOCK"\n\n'
               '[ON_ACTIVATE_1]\nobjName = "Actor_door_1"\ncmd = "OPEN"\n\n'
               + _SND % ("object_lever", "PUSH", "object_lever", "POP")),
    "dynamic": "[DYNAMIC]\nisStartAnim = Yes\nisCycleAnim = Yes\n",
    "sob_niche": ("[IACTIVE]\nnmbLocks = 1\n\n[NICHE]\ndistFromEdge = 0\nnPiece = 15\n"
                  "SoundBreak = wall_crash_medusa\nSoundBreakRadMin = 80\nSoundBreakRadMax = 250\n"),
    "sob_blade": ('[SOB_BLADE]\nisForwAxisX = Yes\n\n[SOUND_CHN]\nminDist = 3\nmaxDist = 10\n\n'
                  '[SOUND]\nname = "puzzle_blade"\nisInfLoop = Yes\nisSkipSame = Yes\nanimSeq = "ROTATE"\n'
                  'actionFrame = 0\n'),
    "dyn_destroy": "[DESTROY]\ndamage = 2\nisPlaceGround = Yes\n",
    "water": ('[WATER]\nmaxAmp = 0.1\nfreqXZ = 0.5\nfreqTime = 2.2\nmaxDistUpdate = 60.0\n'
              'scrollUSpeedBase = 0.05\nscrollVSpeedBase = 0.0\nscrollUSpeedDet = 0.0\nscrollVSpeedDet = 0.05\n'
              'nTexBase = 30\nnameTexBase = "water"\nnTexDet = 30\nnameTexDet = "water_blik"\n'
              'isAdditiveDet = Yes\ntexAnimTimeBase = 1.2\ntexAnimTimeDet = 1.2\n\n'
              '[REFLECTION]\ntex = "emap_water"\nblendCoeff = .16\nblendType = "add"\nsphRadius = 150\ngamma = 0.5\n\n'
              '[CAUSTICS]\nminDist = 1\nmaxDist = 30\nisDistBBox = Yes\ndensity = 0.05\n'),
    "lava": ('[WATER]\nmaxAmp = 1\nfreqXZ = 1\nfreqTime = 0.15\nmaxDistUpdate = 60.0\n'
             'maxAmpUV = 0.1\nfreqXZUV = 1\nfreqTimeUV = 0.15\n'
             '_scrollUSpeedBase = -0.05\n_scrollVSpeedBase = 0.25\n_scrollUSpeedDet = 0.05\n_scrollVSpeedDet = 0.25\n'
             '_nTexBase = 30\n_nameTexBase = "water"\n_nTexDet = 30\n_nameTexDet = "water_blik"\n'
             '_isAdditiveDet = No\n_texAnimTimeBase = 2.f\n_texAnimTimeDet = 2.f\n'),
    "cinema": "",
    "": "",
}

STEPS = {
    "door": [
        "Animate it: F9, key the closed pose at frame 0 and the open pose later, then "
        "Sequences > Make from my keys (writes OPEN and CLOSE with the same length).",
        "It opens BY ITSELF when a player comes within radOpen units, and closes when nobody is near. "
        "That is how every shipped door works.",
        "To open it from a lever or trigger instead: nmbLocks = 1 here, and the lever sends "
        "cmd = \"UNLOCK\" (then cmd = \"OPEN\") to this actor's name.",
        "isOpenOnce = 1: shuts behind you for good. isOpenForever = 1: stays open. isOneWay = 1: opens from the front only.",
        "Keep the spawn point outside radOpen, or the door opens the moment the level loads.",
        "The mesh is solid by itself; nothing extra is needed for collision.",
        "Sounds: [SOUND] plays with OPEN, [SOUND_1] with CLOSE (any sound bank name)."],
    "button": [
        "Animate it: F9, rest pose at frame 0, pushed pose later, Sequences > Make from my keys "
        "(PUSH and POP of the same length).",
        "The player pulls it with the use key. [ON_ACTIVATE] runs when pushed, [ON_DEACTIVATE] when it pops back.",
        "Put the target's name in objName (objName_1, objName_2... for more) and the command in cmd: "
        "UNLOCK / OPEN for doors, START with s1_name = \"NAME\" for a dynamic, ACTIVATE for a domain.",
        "More actions: [ON_ACTIVATE_1], [ON_ACTIVATE_2]..., each can have delay = seconds.",
        "isPushOnce = 1: it stays down after one use."],
    "dynamic": [
        "Animate it in F9 and name the sequences (Sequences > Add...).",
        "isStartAnim = Yes plays the first sequence from level start, isCycleAnim = Yes loops it.",
        "For a lift or anything triggered: isStartAnim = No, isCycleAnim = No, and a lever or trigger sends "
        "cmd = \"START\" with s1_name = \"UP\" (the sequence name)."],
    "sob_niche": [
        "Breakable wall, step or bridge. Keep it one closed mesh.",
        "It breaks into nPiece pieces when its locks run out: with nmbLocks = 1 one cmd = \"UNLOCK\" "
        "(or ACTIVATE) from a trigger or lever breaks it. It also breaks from damage.",
        "No animation is needed; sequences are ignored.",
        "SoundBreak is the sound bank name played when it breaks."],
    "sob_blade": [
        "Animate the spin or swing in F9 as ONE sequence (ROTATE). A blade with no sequence crashes the game.",
        "isForwAxisX / isForwAxisY: the plane the blade turns in (Z when neither).",
        "Deadly frames: Keyframe editor (raw tracks) > Class setup > Spinning blade sets them.",
        "cmd = \"TOGGLE\" stops and restarts it."],
    "dyn_destroy": [
        "Breakable prop: takes damage until damage is used up, then plays its first sequence once as debris, "
        "stays 5 s, fades.",
        "Parts named geom_debris / geom_debris_left stay hidden until it breaks."],
    "water": [
        "Make a flat mesh at the water level. [WATER] waves it, [REFLECTION] and [CAUSTICS] are optional.",
        "Underwater fog lives on a separate child node named like &fog_&dom (see 1_5 Actor_pool / 2_2 Actor_water); "
        "without it there is just a surface.",
        "Water is walked through: no collision volume is wanted."],
    "lava": [
        "Make a flat mesh at the lava level. [WATER] waves it.",
        "The fog / burning volume is a separate child node &dom_&fog_<name> with its own [FOG] "
        "(see lev_10_1 Lava); edit it in the Node script pane.",
        "[LAVA] nameEmitter needs a particle domain of that name in the level (shipped: Lava_piziri&dom).",
        "Lava is walked into: no collision volume is wanted."],
    "cinema": ["Make cutscenes with the cinematic camera editor (F7) instead."],
    "": ["Just geometry placed as an actor. It gets an IDLE sequence so it can be hit; no sheet needed."],
}


def starter(cls):
    return STARTER.get((cls or "").strip().lower(), "")


def guide(cls):
    c = (cls or "").strip().lower()
    r = RULES.get(c)
    lines = []
    if r:
        lines += [r["title"], "", r["does"], ""]
    steps = STEPS.get(c)
    if steps:
        lines.append("WHAT TO DO")
        for i, s in enumerate(steps, 1):
            lines.append("%d. %s" % (i, s))
        lines.append("")
    if r:
        lines += ["SHEET KEYS: " + r["keys"], "COMMANDS IT TAKES: " + r["cmds"]]
        if r["notes"]:
            lines += ["", r["notes"]]
    return "\n".join(lines) if lines else "No notes for '%s' yet." % cls


def rule(cls):
    return RULES.get((cls or "").strip().lower())


def _sheet_value(script, section, key):
    sec = None
    for raw in (script or "").splitlines():
        s = raw.strip()
        if s.startswith("[") and s.endswith("]"):
            sec = s[1:-1].strip().upper()
            continue
        if sec == section.upper() and "=" in s:
            k, v = s.split("=", 1)
            if k.strip().lower() == key.lower():
                return v.strip().strip('"')
    return None


def check(anim, cls, script="", bound_keys=None, node_names=None):
    out = []
    c = (cls or "").strip().lower()
    seqs = {(s.name or "").upper(): s for s in (anim.sequences if anim else [])}
    has_keys = bool(anim and any(not k.is_empty() for k in anim.keys))
    if bound_keys is not None and has_keys and not bound_keys:
        out.append(("warn", "No node is bound to any animation key, so nothing visibly moves "
                            "(Keyframes tab: Bind node to this key)."))
    if c == "door":
        for nm in ("OPEN", "CLOSE"):
            if nm not in seqs:
                out.append(("error", "No %s sequence: the door will never move in the game." % nm))
        if "OPEN" in seqs and "CLOSE" in seqs:
            o, cl = seqs["OPEN"], seqs["CLOSE"]
            if abs(cl.end - o.start) > 1e-3:
                out.append(("error", "CLOSE ends at frame %g but OPEN starts at %g: the door starts at the end "
                                     "of CLOSE, so it will stand part-open. Use 'Fix rest pose'." % (cl.end, o.start)))
            if abs(abs(o.end - o.start) - abs(cl.end - cl.start)) > 1e-3:
                out.append(("warn", "OPEN and CLOSE have different frame counts; the game stretches OPEN to "
                                    "CLOSE's length."))
            if not has_keys:
                out.append(("warn", "The sequences exist but no key moves anything (try a preset)."))
    elif c == "button":
        for nm in ("PUSH", "POP"):
            if nm not in seqs:
                out.append(("error", "No %s sequence: the lever will never move in the game." % nm))
        if "PUSH" in seqs and "POP" in seqs:
            p, q = seqs["PUSH"], seqs["POP"]
            if abs(q.end - p.start) > 1e-3:
                out.append(("error", "POP ends at frame %g but PUSH starts at %g: the lever starts part-pushed."
                                     % (q.end, p.start)))
            if abs(p.duration_ms - q.duration_ms) > 1:
                out.append(("warn", "PUSH lasts %g ms and POP %g ms: the game starts POP at PUSH's length, so "
                                    "make them equal." % (p.duration_ms, q.duration_ms)))
    elif c == "dynamic":
        if not seqs:
            out.append(("info", "No sequences: it stands still (fine for a prop)."))
        else:
            first = anim.sequences[0]
            sa = _sheet_value(script, "DYNAMIC", "isStartAnim")
            if sa is None or sa.lower() in ("yes", "1", "true"):
                out.append(("info", "Plays %s at level start (looped unless isCycleAnim = No). For a lift set "
                                    "[DYNAMIC] isStartAnim = No." % first.name))
    elif c == "sob_niche":
        if seqs and has_keys:
            out.append(("info", "sob_niche ignores animation; the sequences do nothing."))
        if _sheet_value(script, "NICHE", "nPiece") is None:
            out.append(("info", "[NICHE] nPiece not set: the engine default is used."))
    elif c == "sob_blade":
        if not seqs:
            out.append(("error", "No sequence: the game writes into the first sequence at load and CRASHES."))
        track = _sheet_value(script, "SOB_BLADE", "trackObj")
        if track and bound_keys is not None and node_names is not None and track not in node_names:
            out.append(("error", "trackObj = \"%s\" is not a part of this actor: the game CRASHES at load." % track))
        if not track and anim is not None and anim.sequences:
            ev = anim.sequences[0].events
            if not ev[0] and not ev[1]:
                out.append(("warn", "No deadly window (action frames 1 and 2 are both 0) and no trackObj: "
                                    "the blade never hurts anyone. Use Class setup > Spinning blade."))
            else:
                out.append(("info", "Deadly from frame %d to frame %d of %s." % (ev[0], ev[1], anim.sequences[0].name)))
    elif c == "dyn_destroy":
        if not seqs:
            out.append(("info", "No sequence: it breaks without a debris animation."))
    if anim is not None:
        for p in anim.validate():
            out.append(("error" if "will not load" in p else "warn", p))
    if not out:
        out.append(("ok", "Everything this class needs is there."))
    return out


def text(cls):
    r = rule(cls)
    if r is None:
        return "Class '%s': no notes for it yet." % cls
    lines = [r["title"], "", "WHAT IT DOES", "  " + r["does"], ""]
    if r["seqs"]:
        lines.append("SEQUENCES IT NEEDS")
        for nm, why in r["seqs"]:
            lines.append("  %-6s %s" % (nm, why))
        lines.append("")
    lines += ["AT LEVEL START", "  " + r["start"], "", "SHEET KEYS", "  " + r["keys"], "",
              "COMMANDS (IActions targeting it)", "  " + r["cmds"]]
    if r["notes"]:
        lines += ["", "NOTES", "  " + r["notes"]]
    return "\n".join(lines)
