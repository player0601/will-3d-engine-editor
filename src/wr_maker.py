import math
import os
import re
import tkinter as tk
from tkinter import ttk

import wr_lgedit_core as core
import wr_hinge as H
import wr_parts as PT
import wr_ranges as RG
import wr_sound as SND
import wr_soundsync as SS
from wr_sheets import tpl_sheets

try:
    from OpenGL import GL
except Exception:
    GL = None

NOTHING = "(nothing yet)"
WAYS = ("up", "down", "left", "right", "away from me", "towards me")
PUSHES = ("pushes in", "pushes down", "lever, swings sideways", "lever, swings towards me",
          "lever, around the edge I picked")
RUNS = ("a button or a trigger sends it", "the player steps on it", "goes back and forth all the time")
SPINS = ("like a top", "like a wheel facing me", "like a roller")
BREAKS = ("it is shot", "only a button or a trigger breaks it", "the player steps on it")

FROM_OBJECT = (("button", "Button or lever"), ("lift", "Lift or moving platform"), ("slide", "Sliding door"),
               ("spin", "Something that spins"), ("blade", "Spinning blade that kills"),
               ("wall", "Wall, floor or bridge that breaks"), ("crate", "Crate or pot that breaks when shot"))
STOCK = (("pad", "Jump pad"), ("barrel", "Exploding barrel"), ("vase_dark_1", "Vase, dark"),
         ("vase_light_1", "Vase, light"), ("tripod", "Fire bowl"), ("sfx_flame", "Flame"),
         ("sfx_fountain", "Fountain water"))
KAT_FRAME = ("Box16", "Box20", "Box20_1", "Box12", "Loft2", "Box09", "Box08", "Box13", "Box18", "Box21", "Box02", "Box17",
             "Box17_1", "Box20_3", "Box20_2")
KAT_BASE = "katapult_postament"
GAME = (("altar", "Power-up altar (buys with gold)", "", ()),
        ("g_lever", "Wall lever", "lev_2_4_cages", ("Actor_switch_01",)),
        ("g_button", "Stone button", "lev_3_2_altar", ("Actor_button_03",)),
        ("g_wheel", "Turning wheel", "lev_1_3_rotunda", ("Actor_lustra_button_1", "cyl58_1_#14_$1")),
        ("g_kat", "Catapult with its button and target", "lev_2_3_gallery",
         ("Actor_katapulta", "Actor_katapulta_button", "Actor_katapult_target") + KAT_FRAME),
        ("g_blade", "Swinging blade", "lev_1_3_rotunda", ("S3DActor_blade_01",)),
        ("g_spear", "Spears", "lev_3_2_altar", ("Actor_spear_21",)),
        ("g_geyser", "Geyser", "lev_6_1_cave", ("pCylinder6_2",)))
ALTAR_LEVELS = ("lev_10_3_stairs", "lev_8_6_cyl", "lev_1_5_atrium", "lev_10_2_battle", "lev_2_5_coliseum")
LINKED = ("button", "g_lever", "g_button", "g_wheel")

ABOUT = {
    "button": "The player presses it with the use key. It starts, opens or breaks what you pick below.",
    "lift": "Carries the player. The outline in the view shows where it goes.",
    "slide": "Opens by itself when the player comes near. Select two objects for a door in two halves.",
    "spin": "Turns around its middle all the time, or around the edge you picked.",
    "blade": "Kills whoever is in line with it, up to 5 units from its middle. It has to stand straight in the level.",
    "wall": "Breaks into stones that fly off. Use one closed object.",
    "crate": "Breaks into pieces after enough damage.",
    "pad": "Throws the player up, or over to a landing spot that you can move.",
    "altar": "All three power-ups with their buttons, taken from the game. It costs gold, like in the game.",
    "barrel": "The game's own barrel.", "tripod": "The game's own fire bowl. It can be shot to pieces.",
    "sfx_flame": "Only the fire, no model.", "sfx_fountain": "Only the water, no model.",
    "g_kat": "Press the button to load it. Move the target point to choose where it throws. The platform is 4.4 high, so it needs stairs or a ramp.",
    "g_geyser": "Throws the player up when it bursts.",
}


def sheet_of(doc, e):
    own = e.script or ""
    if not isinstance(e, core.EdSnia) or SND.sections(own):
        return own
    return tpl_sheets(doc).get(e.tpl or e.name, "") or own


def set_sheet(doc, e, text):
    model = (e.tpl or e.name) if isinstance(e, core.EdSnia) else None
    alone = model and sum(1 for s in doc.snias if (s.tpl or s.name) == model) == 1
    if alone and not SND.sections(e.script or "") and model in tpl_sheets(doc) and model in PT.embedded(doc):
        doc.tpl_script_edits[model] = text
    else:
        e.script = text
        if not isinstance(e, core.EdNode):
            e.edited = True
    doc.dirty = True


def kind_of(e):
    return "domain" if isinstance(e, (core.EdObject, core.EdNode)) else (e.cls or e.tpl or "").lower()


class System(object):

    script, tpl = "", ""

    def __init__(self, name):
        self.name = self.cls = name


def find(doc, name):
    got = next((e for e in list(doc.snias) + list(doc.objects) + list(doc.nodes) if e.name == name), None)
    return System(name) if got is None and name in ("music", "msg") else got


def is_item(k):
    return k == "item" or k.startswith(("item_", "pwp_"))


def is_enemy(k):
    return k.startswith("ai_")


def sequences_of(doc, e):
    import wr_kfpose as KP
    name = e.tpl or e.name
    src = KP.template_sources(doc).get(name)
    if src is None:
        return []
    try:
        return [s.name for s in KP.Rig(name, src[0], *src[1:]).anim.sequences]
    except Exception:
        return []


TARGETS = ("door", "dynamic", "button", "sob_niche", "sob_blade", "cinema", "sfx_flame", "sfx_portal",
           "sob_katapult", "sob_spike", "trampoline")
DOMAINS = ("&dom_ai", "&dom_act", "&dom_tpt", "&dom_kill", "&dom_msg")
WORDS = {"dynamic": "moves", "sob_niche": "breaks", "sob_blade": "blade", "cinema": "cutscene", "sfx_flame": "fire",
         "sfx_portal": "portal", "sob_katapult": "catapult", "sob_spike": "spikes", "&dom_ai": "enemies",
         "&dom_act": "trigger", "&dom_tpt": "teleport", "&dom_kill": "death area", "&dom_msg": "message",
         "trampoline": "jump pad"}


MORE = {"sfx_altar": "altar effect", "sfx_mirrors": "mirror beam"}


def targets(doc, skip=None, every=False):
    out = []
    for s in doc.snias:
        k = kind_of(s)
        if s is skip:
            continue
        if k in TARGETS:
            out.append((s.name, WORDS.get(k, k)))
        elif every and (k in MORE or is_item(k) or is_enemy(k)):
            out.append((s.name, MORE.get(k) or ("pickup" if is_item(k) else "enemy")))
    for o in list(doc.objects) + list(doc.nodes):
        low = o.name.lower()
        k = next((p for p in DOMAINS if p in low), None)
        if o is skip:
            continue
        if "&eio_aiw" in low:
            out.append((o.name, "enemy wave"))
        elif k:
            out.append((o.name, WORDS[k]))
        elif every and "&dom_vis" in low:
            out.append((o.name, "visibility room"))
    if every:
        out += [("music", "the level's music"), ("msg", "text on the screen")]
    return sorted(out, key=lambda t: (t[1], t[0].lower()))


def effects(doc, e, every=False):
    got = _effects(doc, e)
    if not every or e is None or isinstance(e, System):
        return got
    got = got + [("takes one lock off it", [("UNLOCK", "")], [], None)]
    if not any(c[0] == "LOCK" for x in got for c in x[1]):
        got = got + [("puts a lock on it", [("LOCK", "")], [], None)]
    return got + [("stops what it starts from working", [("DISABLE_IACTION", "")], [], None),
                  ("lets what it starts work again", [("ENABLE_IACTION", "")], [], None)]


def _effects(doc, e):
    if e is None:
        return []
    k = kind_of(e)
    if isinstance(e, System):
        if e.name == "msg":
            return [("shows a text", [("SHOW", "")], [], None)]
        return [("changes to the %s music" % w, [("SET", "", ('s1_tempo = "%s"' % w,))], [], None)
                for w in ("fight", "hard", "soft")]
    if is_enemy(k):
        return [("lets it attack, it stands still before", [("UNLOCK", "")], [], "lock"),
                ("wakes it up", [("ACTIVATE", "")], [], None),
                ("lets it see the player, it is blind before", [("ACTIVATE_PLR_VISIBILITY", "")], [], "blind")]
    if is_item(k):
        return [("makes it appear", [("UNLOCK", "")], [], "lock")]
    if k == "sfx_mirrors":
        return [("starts the beam", [("UNLOCK", "")], [], None)]
    if k == "domain":
        low = e.name.lower()
        if "&eio_aiw" in low:
            return [("lets the wave come", [("UNLOCK", "")], [], "lock")]
        if "&dom_vis" in low:
            return [("shows it, hides it when it is over", [("ACTIVATE", "")], [("DEACTIVATE", "")], None),
                    ("shows it", [("ACTIVATE", "")], [], None), ("hides it", [("DEACTIVATE", "")], [], None)]
        if "&dom_ai" in low:
            return [("lets the enemies come", [("UNLOCK", "")], [], "lock"),
                    ("sends more of them at once", [("SPAWN", "")], [], None)]
        if "&dom_act" in low:
            return [("sets it off", [("ACTIVATE", "")], [], None), ("unlocks it", [("UNLOCK", "")], [], "lock")]
        return [("switches it on", [("UNLOCK", "")], [], "lock")]
    if k == "door":
        return [("unlocks and opens it", [("UNLOCK", ""), ("OPEN", "")], [], "lock"),
                ("opens it, shuts it when used again", [("OPEN", "")], [("CLOSE", "")], None),
                ("locks it", [("LOCK", "")], [("UNLOCK", "")], None)]
    if k == "sob_niche":
        return [("breaks it", [("UNLOCK", "")], [], "lock")]
    if k == "sob_blade":
        return [("stops it, starts it when used again", [("TOGGLE", "")], [("TOGGLE", "")], None)]
    if k == "cinema":
        return [("starts the cutscene", [("UNLOCK", "")], [], "lock")]
    if k == "button":
        return [("presses it", [("PUSH", "")], [("POP", "")], None)]
    if k == "trampoline":
        return [("switches it on", [("UNLOCK", "")], [], "lock")]
    if k in ("sfx_flame", "sfx_portal", "sfx_altar"):
        return [("starts it, stops it when used again", [("START", "")], [("STOP", "")], None),
                ("starts it", [("START", "")], [], None), ("stops it", [("STOP", "")], [], None)]
    out, seqs = [], sequences_of(doc, e)
    if len(seqs) == 2:
        out.append(("plays %s, then %s when used again" % tuple(seqs), [("START", seqs[0])], [("START", seqs[1])],
                    "still"))
    out += [("plays %s" % s, [("START", s)], [], "still") for s in seqs]
    out.append(("stops it, starts it when used again", [("TOGGLE", "")], [("TOGGLE", "")], None))
    return out


DONE = "ON_COMPLETE"
ON, OFF = "ON_ACTIVATE", "ON_DEACTIVATE"
EVENTS = {
    "button": (("it is pressed", ON, OFF), ("it comes back up", OFF, None)),
    "door": (("it opens", ON, OFF), ("it is shut again", OFF, None), ("it has shut for good behind the player", DONE, None)),
    "sfx_flame": (("it starts to burn", ON, OFF), ("it goes out", OFF, None)),
    "sfx_portal": (("it opens", ON, OFF), ("it closes", OFF, None)),
    "sob_blade": (("it starts to swing", "ON_START", "ON_STOP"), ("it stops", "ON_STOP", None)),
    "dynamic": (("its animation has ended", DONE, None), ("it starts to move", "ON_START", "ON_STOP"),
                ("it stops", "ON_STOP", None)),
    "sob_katapult": (("it has thrown", DONE, None),), "sob_niche": (("it breaks", DONE, None),),
    "dyn_destroy": (("it breaks", DONE, None),), "trampoline": (("it throws somebody", DONE, None),),
}
DOM_EVENTS = (
    ("&eio_aiw", (("all its enemies are dead", DONE, None), ("the last enemy has come", OFF, None))),
    ("&dom_act", (("the player walks in", ON, OFF), ("the player leaves", OFF, None))),
    ("&dom_vis", (("it becomes visible", ON, OFF), ("it is hidden", OFF, None))),
    ("&dom_ai", (("enough of them are dead", DONE, None), ("the first enemy comes", ON, None),
                 ("each time an enemy comes", "ON_START", None), ("each time one is killed", "ON_ACTION", None),
                 ("the last enemy has come", OFF, None))),
    ("&dom_tpt", (("somebody is teleported", "ON_ACTION", None),)),
    ("&dom_msg", (("the text is shown", DONE, None),)),
    ("&dom_secret", (("the secret is found", DONE, None),)),
)
LOCKS = (("its last lock comes off", "ON_UNLOCK", None), ("each time it is unlocked", "ON_UNLOCK_CMD", None),
         ("it gets its first lock", "ON_LOCK", None), ("each time it is locked", "ON_LOCK_CMD", None))


def own_events(e):
    k = kind_of(e)
    if k == "domain":
        low = e.name.lower()
        return next((v for p, v in DOM_EVENTS if p in low), ())
    if k in EVENTS:
        return EVENTS[k]
    if is_item(k):
        return (("it is picked up", DONE, None),)
    if is_enemy(k):
        return (("it is dead", DONE, None),)
    return ()


def events(doc, e):
    from wr_connect import FRAME, SCENE, SCENE_END
    out = list(own_events(e))
    k = kind_of(e)
    if k == "cinema":
        out += [(SCENE_END, "FRAME_LAST", None), (SCENE, "FRAME_", None)]
    elif k != "domain" and sequences_of(doc, e):
        out.append((FRAME, "ON_ACTION_FRAME", None))
    return out + list(LOCKS)


def events_of(e):
    got = own_events(e)
    return got[0][1:] if got else ("ON_UNLOCK", None)


def strip_actions(script, events):
    out, keep = [], True
    for ln in (script or "").replace("\r\n", "\n").split("\n"):
        m = re.match(r"^\s*\[\s*([^\]]+?)\s*\]", ln)
        if m:
            keep = re.sub(r"_\d+$", "", m.group(1).upper()) not in events
        if keep:
            out.append(ln)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip() + "\n"


def add_action(script, event, target, cmd, seq="", delay=0.0, extra=(), prefix=False, cond=None, times=None):
    many = [target] if isinstance(target, str) else list(target)
    rows = [('objName_%d' % i if i else "objName", '"%s"' % n) for i, n in enumerate(many)] + [("cmd", '"%s"' % cmd)]
    if prefix:
        rows.append(("isPartialName", "Yes"))
    if seq:
        rows.append(("s1_AnimSeq", '"%s"' % seq))
    rows += [tuple(p.strip() for p in x.split("=", 1)) for x in extra]
    if delay > 0:
        rows.append(("delay", "%g" % delay))
    if times is not None:
        rows.append(("nAction", "%d" % times))
    if cond is not None:
        rows.append(("condNmbLocks", "%d" % cond))
    if event.startswith("FRAME_"):
        kv = next((k for n, k in SND.sections(script or "") if n == event), {})
        i = 0
        while any(k.startswith("command_%d_" % i if i else "command_cmd") for k in kv):
            i += 1
        for k, v in reversed(rows):
            script = SND.set_key(script or "", event, ("command_%d_" % i if i else "command_") + k, v)
        return script
    used = {n.upper() for n, _k in SND.sections(script or "")}
    i, name = 0, event
    while name.upper() in used:
        i += 1
        name = re.sub(r"_(0*\d+)$", r"_0\1", name) if event.startswith("ON_ACTION_FRAME") else "%s_%d" % (event, i)
    s = (script or "").rstrip("\n")
    return s + "%s[%s]\n" % ("\n\n" if s else "", name) + "".join("%s = %s\n" % r for r in rows)


def locks_of(doc, e):
    if e is None or isinstance(e, System):
        return 0
    return int(max([SND._num(kv, "nmblocks", 0.0) for _n, kv in SND.sections(sheet_of(doc, e))] or [0]))


def _locked(script):
    return any(SND._num(kv, "nmblocks", 0.0) > 0 for _n, kv in SND.sections(script))


def prepare(doc, e, how, locks=None):
    if e is None or isinstance(e, System):
        return
    s = sheet_of(doc, e)
    if how == "blind":
        set_sheet(doc, e, SND.set_key(s, "AI_PROP", "isPlrNoVisibility", "Yes"))
    elif how == "lock" and (not _locked(s) or locks and locks != locks_of(doc, e)):
        have = next((n for n, kv in SND.sections(s) if "nmblocks" in kv), None)
        set_sheet(doc, e, SND.set_key(s, have or ("DOOR" if kind_of(e) == "door" else "IACTIVE"), "nmbLocks",
                                      "%d" % (locks or 1)))
    elif how == "still" and kind_of(e) == "dynamic":
        kv = next((k for n, k in SND.sections(s) if n == "DYNAMIC"), {})
        if "isstartanim" not in kv or SND._yes(kv, "isstartanim"):
            set_sheet(doc, e, SND.set_key(s, "DYNAMIC", "isStartAnim", "No"))


def link(doc, src, target, label=None, delay=0.0, replace=False, event=None, prefix=None, locks=None, extra=(),
         cond=None, times=None):
    names = [target] if isinstance(target, str) else list(target)
    e = find(doc, names[0]) if names else None
    got = effects(doc, e, event is not None)
    pick = next((x for x in got if x[0] == label), got[0] if got else None)
    if pick is None:
        return None
    on, off = event or events_of(src)
    s = sheet_of(doc, src)
    if replace and not on.startswith("FRAME_"):
        gone = {on} if on.startswith("ON_ACTION_FRAME") else {on, off}
        s = strip_actions(s, {re.sub(r"_\d+$", "", x.upper()) for x in gone if x})
    to = prefix or (names if len(names) > 1 else names[0])
    for ev, cmds in ((on, pick[1]), (off, pick[2])):
        for c in cmds if ev else ():
            s = add_action(s, ev, to, c[0], c[1], delay, tuple(c[2:3][0] if c[2:3] else ()) + (tuple(extra) if ev == on else ()),
                           bool(prefix), cond, times)
    set_sheet(doc, src, s)
    if prefix:
        names = [x.name for x in list(doc.snias) + list(doc.objects) + list(doc.nodes) if x.name.startswith(prefix)]
    for n in names:
        prepare(doc, find(doc, n), pick[3], locks)
    return pick[0]


def axes(eye, meshes):
    w = H.width_dir(meshes)
    lo, hi = H._bounds(meshes)
    n = (-w[2], 0.0, w[0])
    if H._dot(n, ((lo[0] + hi[0]) * 0.5 - eye[0], 0.0, (lo[2] + hi[2]) * 0.5 - eye[2])) < 0:
        n = tuple(-c for c in n)
    return n, (-n[2], 0.0, n[0])


def heading(way, n, right):
    def neg(v):
        return tuple(-c for c in v)
    return {"up": (0.0, 1.0, 0.0), "down": (0.0, -1.0, 0.0), "left": neg(right), "right": right,
            "away from me": n, "towards me": neg(n)}[way]


def about(axis, deg):
    a = math.radians(deg)
    c, s, t = math.cos(a), math.sin(a), 1.0 - math.cos(a)
    x, y, z = axis
    return ((t * x * x + c, t * x * y - s * z, t * x * z + s * y),
            (t * x * y + s * z, t * y * y + c, t * y * z - s * x),
            (t * x * z - s * y, t * y * z + s * x, t * z * z + c))


def turn_keys(axis, deg, f0, f1, ease):
    import wr_kfpose as KP
    k = H.world_axis(axis)
    if k is not None:
        one = [0.0, 0.0, 0.0]
        one[{1: 0, 0: 1, 2: 2}[k]] = deg * (1.0 if axis[k] > 0 else -1.0)
        return [(f0, (0.0, 0.0, 0.0)), (f1, tuple(one))], "ease at keys" if ease else "linear"
    out, last = [], (0.0, 0.0, 0.0)
    n = max(8, int(abs(deg) / 6.0))
    for i in range(n + 1):
        t = i / float(n)
        last = KP.nearest_euler(KP.rc_euler(about(axis, deg * (t * t * (3 - 2 * t) if ease else t))), last)
        out.append((f0 + (f1 - f0) * t, last))
    return out, "linear"


def put_keys(p, pivot, keys, mode):
    p.pivot_mode = "custom"
    p.pivot_custom = tuple(pivot)
    p.mode = mode
    for f, move, turn in keys:
        p.set_key(f, move, turn, (1.0, 1.0, 1.0))


def build(app, groups, name, cls, script, seqs, at, events=None):
    import wr_kfpose as KP
    import wr_kfpose_ui as UI
    doc = app.doc
    meshes = [m for g in groups for m in g["meshes"]]
    used = set()
    for m in meshes[1:]:
        stem, i = m.name, 1
        while m.name in used or m.name == name:
            i += 1
            m.name = "%s_%d" % (stem, i)
        used.add(m.name)
    first = meshes[0]
    first.origin = tuple(at)
    local = {id(m): [tuple(v[k] - at[k] for k in range(3)) for v in m.verts] for m in meshes}
    name, snia = core.object_to_lpta(doc, first, name=name, cls=cls, parts=meshes[1:], script=script, sequences=seqs)
    if not any(g.get("keys") for g in groups):
        tpl_sheets(doc)
        return name, snia
    cls, buf, where, origin = KP.template_sources(doc)[name]
    rig = KP.Rig(name, cls, buf, where, origin)
    cut = first.name.find("&")
    nodes = {id(m): m.name for m in meshes[1:]}
    nodes[id(first)] = name if cut < 0 else first.name if cut == 0 else name + first.name[cut:]
    verts = {}
    for g in groups:
        for m in g["meshes"]:
            ni = rig.node_index(nodes[id(m)])
            p = rig.part(ni)
            p.local_verts = verts[ni] = local[id(m)]
            put_keys(p, [g["pivot"][k] - at[k] for k in range(3)], g["keys"], g["mode"])
    for i, v in (events or {}).items():
        rig.anim.sequences[0].events[i] = v
    UI.commit_rig(app, rig, verts)
    KP.write_sidecar(doc, {name: rig})
    tpl_sheets(doc)
    return name, snia


def box_shape(lo, hi):
    v = [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    f = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4),
         (1, 5, 7), (1, 7, 3)]
    return {"verts": [list(p) for p in v], "faces": [list(t) for t in f], "tex": ""}


def stock(app, what, height=20.0, spot=True):
    doc = app.doc
    shown = []
    try:
        for m in core.external_tpl_meshes(doc, core.EdSnia("x", what, "", (0.0, 0.0, 0.0))) or []:
            if m.verts and m.faces:
                shown.append({"verts": [list(v) for v in m.verts], "faces": [list(f[:3]) for f in m.faces], "tex": ""})
    except Exception:
        shown = []
    shown = shown or [box_shape((-1.0, 0.0, -1.0), (1.0, 2.0, 1.0))]

    def row(n, t, p, s):
        return {"name": n, "tpl": t, "cls": "", "pos": list(p), "scale": 1.0, "script": s,
                "rot": list(core.EdSnia.IDENTITY)}

    if what == "trampoline":
        s = "[TRAMPOLINE]\nheight = %g\n" % height
        rows = [row("Actor_jump_pad", what, (0, 0, 0), s + ('target = "Actor_jump_spot"\n' if spot else ""))]
        if spot:
            rows.append(row("Actor_jump_spot", "", (0, 0, 15), ""))
    else:
        s = {"sfx_flame": '[FLAME]\nisStartSFX = Yes\nisLight = No\nsize = 0.4\n\n[SOUND_CHN]\nminDist = 5\n'
                          'maxDist = 11\n\n[SOUND]\nname = "object_flame"\nisInfLoop = 1\nisSkipSame = 0\n'
                          'isStartPlay = 1\n'}.get(what, "")
        rows = [row("Actor_" + what.replace("sfx_", ""), what, (0, 0, 0), s)]
    pts = [v for m in shown for v in m["verts"]]
    lo, hi = [min(p[k] for p in pts) for k in range(3)], [max(p[k] for p in pts) for k in range(3)]
    return {"version": 1, "name": what, "base": [0.0, lo[1], 0.0], "lo": lo, "hi": hi,
            "objects": [], "snias": rows, "lights": [], "models": {}, "shown": shown}


def game_part(app, key, extra=()):
    memo = app.__dict__.setdefault("_game_parts", {})
    if (key, extra) in memo:
        return dict(memo[key, extra])
    _k, label, level, names = next(g for g in GAME if g[0] == key)
    names += extra
    d = (getattr(app, "game_dirs", None) or {}).get("scenes")
    root = getattr(app, "game_root", None)
    d = d or (os.path.join(root, "scenes") if root else None)
    if not d or not os.path.isdir(d):
        raise ValueError("Set the game folder first (Game > Set game folder).")
    for lev in (level,) if level else ALTAR_LEVELS:
        path = os.path.join(d, lev + ".lg")
        if not os.path.isfile(path):
            continue
        src = core.load_lg(path)
        if key == "altar":
            a = next((s for s in src.snias if s.cls == "sob_tra_altar"), None)
            if a is None:
                continue
            b = sorted((s for s in src.snias if s.cls == "sob_tra_button"), key=lambda s: math.dist(s.pos, a.pos))
            ents = [a] + b[:3]
        else:
            ents = [find(src, names[0])]
            for n in names[1:] if ents[0] is not None else ():
                same = [e for e in list(src.snias) + list(src.objects) if e.name == n]
                ents += sorted(same, key=lambda e: math.dist(RG.place(e), ents[0].pos))[:1]
            if len(ents) < len(names):
                continue
        pf = PT.capture(src, ents, name=label, fresh=True, colour=app.part_colour)
        memo[key, extra] = pf
        return dict(pf)
    raise ValueError("The game level %s.lg is not in the scenes folder." % (level or ALTAR_LEVELS[0]))


def preview_gl(app):
    win = getattr(app, "_maker_win", None)
    lines = win.ghost() if win is not None else None
    if not lines:
        return
    GL.glDisable(GL.GL_DEPTH_TEST)
    GL.glDisable(GL.GL_TEXTURE_2D)
    GL.glLineWidth(2.0)
    GL.glColor3f(0.2, 0.9, 1.0)
    GL.glBegin(GL.GL_LINES)
    for a, b in lines:
        GL.glVertex3f(*a)
        GL.glVertex3f(*b)
    GL.glEnd()
    GL.glLineWidth(1.0)
    GL.glColor3f(1.0, 1.0, 1.0)
    GL.glEnable(GL.GL_DEPTH_TEST)


class MakerWindow(tk.Toplevel):

    def __init__(self, app):
        from wr_lgedit import THEME
        super().__init__(app.root)
        self.app, self.T = app, THEME
        self.title("Make buttons, lifts, altars and more")
        self.configure(bg=THEME["bg_panel"])
        self.transient(app.root)
        self.resizable(False, False)
        self.v, self.boxes, self.names = {}, {}, {}
        self.kind = self.auto = self.seen = self.many = None
        self.eye = app.vp.cam.eye()
        f = ttk.Frame(self)
        f.pack(padx=10, pady=10)
        left = ttk.Frame(f)
        left.grid(row=0, column=0, sticky="n")
        self.list = ttk.Treeview(left, show="tree", selectmode="browse", height=26)
        self.list.column("#0", width=280)
        self.list.pack()
        for head, rows in (("From the object you selected", FROM_OBJECT), ("Click to place", STOCK),
                           ("Taken from the game's levels", [g[:2] for g in GAME])):
            top = self.list.insert("", "end", text=head, open=True)
            for key, label in rows:
                self.list.insert(top, "end", iid=key, text=label)
        self.list.bind("<<TreeviewSelect>>", lambda _e: None if self.list.selection() == (self.kind,) else self.pick())
        ttk.Button(left, text="Water or lava…", command=app.liquid_dialog).pack(fill="x", pady=(6, 0))
        ttk.Button(left, text="Particles…", command=app.particle_dialog).pack(fill="x", pady=(6, 0))
        ttk.Button(left, text="More parts from the levels…", command=app.parts_dialog).pack(fill="x", pady=(6, 0))
        self.side = ttk.Frame(f, width=400, height=500)
        self.side.grid(row=0, column=1, sticky="n", padx=(12, 0))
        self.side.grid_propagate(False)
        self.side.columnconfigure(1, weight=1)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _e: self.app.stamp_stop() if self.app.stamp else self.close())
        self.list.selection_set("button")
        self.watch()

    def close(self):
        self.app._maker_win = None
        if self.app.stamp:
            self.app.stamp_stop()
        self.destroy()
        self.app.vp.request_redraw()

    def watch(self):
        if not self.winfo_exists():
            return
        key = [id(m) for m in self.meshes()]
        if key != self.seen:
            self.seen, self.eye = key, self.app.vp.cam.eye()
            if self.kind == "slide" and "way" in self.v:
                self.v["way"].set("apart" if len(key) == 2 else "up")
            if self.kind:
                self.fresh()
        self.after(400, self.watch)

    def meshes(self):
        return [m for m in self.app.hinge_meshes() if isinstance(m, core.EdObject)]

    def row(self, key, label, value, choices=None):
        r = len(self.boxes) + 2
        var = tk.StringVar(value=value)
        ttk.Label(self.side, text=label).grid(row=r, column=0, sticky="w", pady=2)
        e = ttk.Entry(self.side, textvariable=var, width=26) if choices is None else ttk.Combobox(
            self.side, textvariable=var, values=choices, width=24, state="readonly")
        e.grid(row=r, column=1, sticky="we", padx=(10, 0), pady=2)
        self.v[key], self.boxes[key] = var, e
        var.trace_add("write", lambda *_a: self.changed(key))

    def tick(self, key, label, value):
        r = len(self.boxes) + 2
        var = tk.BooleanVar(value=value)
        e = ttk.Checkbutton(self.side, text=label, variable=var, command=lambda: self.changed(key))
        e.grid(row=r, column=1, sticky="w", padx=(10, 0), pady=1)
        self.v[key], self.boxes[key] = var, e

    def num(self, key, default=0.0):
        try:
            return float(self.v[key].get().replace(",", "."))
        except (ValueError, KeyError):
            return default

    def link_rows(self):
        self.row("to", "Works on", NOTHING, [NOTHING])
        self.row("does", "What it does", "", [])
        self.boxes["to"].configure(postcommand=self.fill_targets)
        self.fill_targets()

    def fill_targets(self):
        self.names = {"%s   (%s)" % t: t[0] for t in targets(self.app.doc)}
        self.boxes["to"].configure(values=[NOTHING] + list(self.names))

    def target(self):
        got = self.v["to"].get()
        return self.names.get(got, got) if got != NOTHING else None

    def pick(self):
        got = self.list.selection()
        key = got[0] if got else None
        if key is None or self.list.parent(key) == "":
            return
        if self.app.stamp:
            self.app.stamp_stop()
        for c in self.side.winfo_children():
            c.destroy()
        self.v, self.boxes, self.auto = {}, {}, None
        self.kind = None
        ttk.Label(self.side, text=self.list.item(key, "text")).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(self.side, text=ABOUT.get(key, "Click in the 3D view to place it."), wraplength=385, justify="left",
                  foreground=self.T["fg_dim"]).grid(row=1, column=0, columnspan=2, sticky="w", pady=(2, 8))
        getattr(self, "form_" + key, lambda: None)()
        if key in LINKED and key != "button":
            self.link_rows()
            self.tick("once", "Works only once", False)
        self.kind = key
        r = len(self.boxes) + 2
        self.note = ttk.Label(self.side, text="", foreground=self.T["fg_dim"], wraplength=385, justify="left")
        self.note.grid(row=r, column=0, columnspan=2, sticky="w", pady=(8, 0))
        made = key in dict(FROM_OBJECT)
        self.go = ttk.Button(self.side, text="Make it" if made else "Place it (click in the 3D view)",
                             command=self.make if made else self.stamp)
        self.go.grid(row=r + 2, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self.many = None if made else PT.place_choice(self.side, self.app)
        if self.many is not None:
            self.many.grid(row=r + 1, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self.fresh()

    def form_button(self):
        self.row("name", "Name", self.app._new_actor_name("Actor_button"))
        self.row("way", "How it moves", PUSHES[0], PUSHES)
        self.row("much", "How far", "")
        self.row("secs", "Takes (seconds)", "0.6")
        self.link_rows()
        self.tick("once", "Works only once", False)
        self.tick("shoot", "Can also be shot", False)
        self.tick("sound", "Sound", True)

    def form_lift(self):
        self.row("name", "Name", self.app._new_actor_name("Actor_lift"))
        self.row("way", "Moves", WAYS[0], WAYS)
        self.row("much", "How far", "")
        self.row("secs", "Takes (seconds)", "4")
        self.row("runs", "Moves when", RUNS[0], RUNS)
        self.row("wait", "Waits at each end (seconds)", "1")
        self.tick("sound", "Sound", True)

    def form_slide(self):
        self.row("name", "Name", self.app._new_actor_name("Actor_door"))
        self.row("way", "Slides", "apart" if len(self.meshes()) == 2 else "up", ("apart",) + WAYS)
        self.row("much", "How far", "")
        self.row("secs", "Takes (seconds)", "%.3f" % (H.sound_seconds(self.app, H.SOUNDS) or 1.9))
        self.row("rad", "Opens when you are this close", "10")
        self.tick("sound", "Sound", True)

    def form_spin(self):
        self.row("name", "Name", self.app._new_actor_name("Actor_spin"))
        self.row("way", "Turns", SPINS[0], SPINS)
        self.row("secs", "One turn takes (seconds)", "4")
        self.tick("back", "The other way round", False)

    def form_blade(self):
        self.row("name", "Name", self.app._new_actor_name("Actor_blade"))
        self.row("secs", "One turn takes (seconds)", "1")
        self.tick("back", "The other way round", False)
        self.tick("sound", "Sound", True)

    def form_wall(self):
        self.row("name", "Name", self.app._new_actor_name("Actor_break"))
        self.row("when", "Breaks when", BREAKS[0], BREAKS)
        self.row("pieces", "Pieces", "15")

    def form_crate(self):
        self.row("name", "Name", self.app._new_actor_name("Actor_crate"))
        self.row("hurt", "Damage it takes", "20")

    def form_pad(self):
        self.row("much", "Throws this high", "20")
        self.tick("spot", "Throws to a landing spot", True)

    def form_g_kat(self):
        self.tick("base", "With the wooden platform under it", True)

    def changed(self, key):
        if self.kind is None:
            return
        if key in ("way", "to"):
            self.fresh(key)
        self.app.vp.request_redraw()

    def default_far(self):
        ms, way = self.meshes(), self.v["way"].get()
        if not ms:
            return ""
        n, right = axes(self.eye, ms)
        if self.kind == "button":
            if way.startswith("lever"):
                return "60"
            a, b = H.span(ms, n if way == PUSHES[0] else (0.0, 1.0, 0.0))
            return "%.3g" % max(0.05, (b - a) * 0.6)
        if self.kind == "lift":
            return "6" if way in ("up", "down") else "10"
        a, b = H.span(ms[:1], right) if way == "apart" else H.span(ms, heading(way, n, right))
        return "%.4g" % max(0.5, b - a)

    def fresh(self, key=None):
        if "to" in self.v and key in (None, "to"):
            got = [x[0] for x in effects(self.app.doc, find(self.app.doc, self.target() or ""))]
            self.boxes["does"].configure(values=got)
            if self.v["does"].get() not in got:
                self.v["does"].set(got[0] if got else "")
        if "much" in self.v and "way" in self.v and self.v["much"].get() in ("", self.auto):
            self.auto = self.default_far()
            self.v["much"].set(self.auto)
        if self.kind in dict(FROM_OBJECT):
            ms = self.meshes()
            self.note.configure(text="Uses: %s" % (", ".join(m.name for m in ms[:4]) + (" ..." if len(ms) > 4 else ""))
                                if ms else "Select the object for it in the level first.")
            self.go.state(["!disabled" if ms else "disabled"])
        self.app.vp.request_redraw()

    def plan(self, ms):
        kind = self.kind
        n, right = axes(self.eye, ms)
        lo, hi = H._bounds(ms)
        mid = tuple((lo[k] + hi[k]) * 0.5 for k in range(3))
        foot = (mid[0], lo[1], mid[2])
        way = self.v["way"].get() if "way" in self.v else ""
        much = self.num("much")
        picked = H.spot_now(self.app, ms)
        out = []
        if kind == "button" and way.startswith("lever"):
            axis, at = n if way == PUSHES[2] else right, foot
            if way == PUSHES[4] and picked and picked[1]:
                at, axis = picked
            out.append(dict(meshes=ms, pivot=at, axis=axis, deg=much))
        elif kind in ("spin", "blade"):
            axis, at = {SPINS[1]: n, SPINS[2]: right}.get(way, (0.0, 1.0, 0.0)), mid
            if kind == "blade":
                thin = min(range(3), key=lambda k: hi[k] - lo[k])
                axis = tuple(1.0 if k == thin else 0.0 for k in range(3))
            elif picked and picked[1]:
                at, axis = picked
            out.append(dict(meshes=ms, pivot=at, axis=axis, deg=-360.0 if self.v["back"].get() else 360.0))
        elif way == "apart":
            a, b = H.span(ms, right)
            for m in ms:
                side = 1.0 if sum(H.span([m], right)) > a + b else -1.0
                out.append(dict(meshes=[m], pivot=foot, move=tuple(c * much * side for c in right)))
        elif way:
            d = {PUSHES[0]: n, PUSHES[1]: (0.0, -1.0, 0.0)}.get(way) or heading(way, n, right)
            out.append(dict(meshes=ms, pivot=foot, move=tuple(c * much for c in d)))
        else:
            out.append(dict(meshes=ms, pivot=foot))
        for g in out:
            g.setdefault("move", (0.0, 0.0, 0.0))
        return out, mid if kind in ("button", "spin", "blade") else foot

    def ghost(self):
        ms = self.meshes() if self.kind in dict(FROM_OBJECT) else []
        if not ms:
            return []
        out = []
        for g in self.plan(ms)[0]:
            if "axis" in g:
                p, ax = g["pivot"], g["axis"]
                rc = about(ax, 0.0 if abs(g["deg"]) >= 360.0 else g["deg"])
                a, b = H.span(g["meshes"], ax)
                c = H._dot(p, ax)
                out.append((tuple(p[k] + ax[k] * (a - c - 0.5) for k in range(3)),
                            tuple(p[k] + ax[k] * (b - c + 0.5) for k in range(3))))

                def put(v):
                    return tuple(p[i] + sum(rc[i][j] * (v[j] - p[j]) for j in range(3)) for i in range(3))
            elif any(g["move"]):
                def put(v):
                    return tuple(v[k] + g["move"][k] for k in range(3))
            else:
                continue
            for m in g["meshes"]:
                edges = H._sharp_edges(m) if len(m.faces) <= 200 else H._box_edges([m])
                out += [(put(a), put(b)) for a, b in edges]
        return out

    def loop_sound(self, script, seqs, name, near, far):
        if not self.v["sound"].get() or not self.app.snd_bank().path(name):
            return script
        for s in seqs:
            script = SS.set_sound(script, s, name)
            script = SND.set_key(script, SS.sounds_for(script, s)[0][1], "isInfLoop", "1")
        script = SND.set_key(script, "SOUND_CHN", "minDist", str(near))
        return SND.set_key(script, "SOUND_CHN", "maxDist", str(far))

    def make(self):
        app, doc, kind = self.app, self.app.doc, self.kind
        ms = self.meshes()
        if not ms:
            app.log("Select the object first.")
            return None
        if kind == "blade" and max(abs(H.width_dir(ms)[0]), abs(H.width_dir(ms)[2])) < 0.9999:
            app.log("The blade has to stand straight in the level (along X or Z) to kill in the right place.")
            return None
        if kind == "wall" and len(ms) > 1:
            app.log("Select one object for this. Join the parts first if there are more.")
            return None
        groups, at = self.plan(ms)
        secs = max(0.05, self.num("secs", 1.0))
        msec = secs * 1000.0
        F, none = 60, (0.0, 0.0, 0.0)
        events = seqs = dom = None
        waits = False
        for g in groups:
            if "axis" in g:
                keys, mode = turn_keys(g["axis"], g["deg"], 0, F, kind == "button")
                g["keys"], g["mode"] = [(f, none, t) for f, t in keys], mode
            elif any(g["move"]):
                g["keys"], g["mode"] = [(0, none, none), (F, g["move"], none)], "ease at keys"
        if kind == "button":
            cls, seqs = "button", [("PUSH", 0, F, msec), ("POP", F, 0, msec)]
            script = "[BUTTON]\nnmbLocks = 0\nisPushOnce = %d\nisCanShoot = %d\n" % (self.v["once"].get(),
                                                                                  self.v["shoot"].get())
            if self.v["sound"].get() and app.snd_bank().path("object_lever"):
                script = SS.set_sound(SS.set_sound(script, "PUSH", "object_lever"), "POP", "object_lever")
            waits = True
        elif kind == "lift":
            cls, runs = "dynamic", self.v["runs"].get()
            if runs == RUNS[2]:
                pause = max(0.0, self.num("wait"))
                w = int(round(F * pause / secs))
                for g in groups:
                    d = g["move"]
                    g["keys"] = [(0, none, none), (F, d, none)] + ([(F + w, d, none)] if w else []) \
                        + [(2 * F + w, none, none)] + ([(2 * F + 2 * w, none, none)] if w else [])
                seqs = [("MOVE", 0, 2 * (F + w), (secs + pause) * 2000.0)]
                script = "[DYNAMIC]\nisStartAnim = Yes\nisCycleAnim = Yes\n"
            else:
                seqs = [("GO", 0, F, msec), ("BACK", F, 0, msec)]
                script = "[DYNAMIC]\nisStartAnim = No\nisCycleAnim = No\n"
                waits = runs == RUNS[0]
                if runs == RUNS[1]:
                    lo, hi = H._bounds(ms)
                    dom = (lo, hi, max(0.0, groups[0]["move"][1]) + 4.0)
            script = self.loop_sound(script, [s[0] for s in seqs], "lift_move_loop", 20, 80)
        elif kind == "slide":
            cls, seqs = "door", [("OPEN", 0, F, msec), ("CLOSE", F, 0, msec)]
            script = H.door_script(self.num("rad", 10.0), bool(self.v["sound"].get()))
        elif kind == "spin":
            cls, seqs, script = "dynamic", [("ROTATE", 0, F, msec)], "[DYNAMIC]\nisStartAnim = Yes\nisCycleAnim = Yes\n"
        elif kind == "blade":
            cls, seqs, events = "sob_blade", [("ROTATE", 0, F, msec)], {0: 2, 1: 1}
            k = H.world_axis(groups[0]["axis"])
            script = "[SOB_BLADE]\n" + ("isForwAxis%s = Yes\n" % "XY"[k] if k < 2 else "isForwAxisX = No\n")
            script = self.loop_sound(script, ["ROTATE"], "puzzle_blade", 3, 10)
        elif kind == "wall":
            cls = "sob_niche"
            script = ("[IACTIVE]\nnmbLocks = %d\n\n[NICHE]\ndistFromEdge = 0\nnPiece = %d\n"
                      "SoundBreak = wall_crash_medusa\nSoundBreakRadMin = 15\nSoundBreakRadMax = 80\n"
                      % (self.v["when"].get() != BREAKS[0], max(2, int(self.num("pieces", 15)))))
            if self.v["when"].get() == BREAKS[2]:
                lo, hi = H._bounds(ms)
                dom = (lo, hi, 3.0)
        else:
            cls, seqs = "dyn_destroy", []
            script = "[DESTROY]\ndamage = %g\nisPlaceGround = No\n" % max(1.0, self.num("hurt", 20.0))
        to, does = (self.target(), self.v["does"].get()) if "to" in self.v else (None, None)
        app.push_undo("make " + dict(FROM_OBJECT)[kind].lower())
        name, snia = build(app, groups, self.v["name"].get().strip() or "Actor", cls, script, seqs, at, events)
        if dom:
            lo, hi, tall = dom
            d = doc.add_domain_quad("&dom_action_" + name.replace("Actor_", ""), lo[0], hi[0], lo[2], hi[2],
                                    y=hi[1] + 0.05, height=tall)
            text = "[DOMAIN]\nheight = %g\n\n[DOM_ACTION]\nisActive = Yes\nisActOnce = No\n" % tall
            if kind == "wall":
                d.script = add_action(text, "ON_ACTIVATE", name, "UNLOCK")
            else:
                text = add_action(text, "ON_ACTIVATE", name, "START", "GO")
                d.script = add_action(text, "ON_DEACTIVATE", name, "START", "BACK")
        if to:
            link(doc, snia, to, does)
        doc.mark_geometry_dirty()
        doc.dirty = True
        app.refresh_actor_preview(frame=False, quiet=True)
        mesh = next((a for a in doc.actor_meshes if a.actor == name), None)
        app.set_selection([mesh] if mesh is not None else [snia])
        app.build_inspector()
        app.log("%s made.%s" % (name, " When used it %s: %s." % (does, to) if to else
                                " Nothing uses it yet: make a button for it, or use Actors > Connect what is selected."
                                if waits and kind == "lift" else
                                " It starts nothing yet: Actors > Connect what is selected." if waits else ""))
        self.pick()
        return name

    def part(self):
        key = self.kind
        if key not in dict(STOCK):
            return game_part(self.app, key, (KAT_BASE,) if key == "g_kat" and self.v["base"].get() else ())
        if key == "pad":
            return stock(self.app, "trampoline", self.num("much", 20.0), self.v["spot"].get())
        return stock(self.app, key)

    def stamp(self):
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            pf = self.part()
        except Exception as ex:
            self.app.log(str(ex))
            self.note.configure(text=str(ex))
            return
        finally:
            self.configure(cursor="")
        if self.kind in LINKED:
            to, does, once = self.target(), self.v["does"].get(), self.v["once"].get()

            def after(made):
                doc = self.app.doc
                b = next(s for s in made if isinstance(s, core.EdSnia))
                s = strip_actions(sheet_of(doc, b), ("ON_ACTIVATE", "ON_DEACTIVATE"))
                set_sheet(doc, b, SND.set_key(s, "BUTTON", "isPushOnce", "1" if once else "0"))
                if to and find(doc, to) is not None:
                    link(doc, b, to, does)
            pf["after"] = after
        elif self.kind in dict(STOCK) and not getattr(self.app, "ext_tpl_all", False):
            def after(_made):
                if not getattr(self.app, "ext_tpl_all", False):
                    self.app._toggle_ext_tpl_scope()
            pf["after"] = after
        self.app.stamp_start(pf)
        self.note.configure(text="Click in the 3D view. R turns it, PageUp and PageDown raise and lower it, Esc %s."
                            % ("stops" if self.app.place_many() else "cancels"))


class MakerMixin(object):

    _maker_win = _connect_win = _wave_win = None

    def maker_dialog(self, kind=None):
        w = self._maker_win
        if w is None or not w.winfo_exists():
            w = self._maker_win = MakerWindow(self)
        w.lift()
        if kind:
            w.list.selection_set(kind)
            w.pick()
        return w

    def connect_source(self):
        for e in self.selected_entities():
            if isinstance(e, core.EdActorMesh):
                e = next(iter(self.actor_snias(e) or []), None)
            if isinstance(e, core.EdSnia) and (e.cls or e.tpl) or isinstance(e, core.EdNode) \
                    or isinstance(e, core.EdObject) and e.is_domain:
                return e
            if isinstance(e, core.EdObject):
                from wr_scenenodes import owner_of
                n = owner_of(self.doc, e)
                if n is not None:
                    return n
        return None

    def connect_dialog(self):
        from wr_connect import ConnectWindow
        src = self.connect_source()
        if src is None:
            self.log("Connect: select what should start something: a button, door, trigger area, pickup, enemy, ...")
            return None
        w = self._connect_win
        if w is not None and w.winfo_exists():
            w.destroy()
        w = self._connect_win = ConnectWindow(self, src)
        return w

    def messages_dialog(self):
        import wr_ownmsg
        self._messages = wr_ownmsg.MessageWindow(self)
        return self._messages

    def texts_dialog(self):
        import wr_ownmsg
        w = getattr(self, "_texts_win", None)
        if w is not None and w.winfo_exists():
            w.destroy()
        w = self._texts_win = wr_ownmsg.TextsWindow(self)
        return w

    def wave_dialog(self):
        from wr_connect import WaveWindow
        w = self._wave_win
        if w is None or not w.winfo_exists():
            w = self._wave_win = WaveWindow(self)
        w.lift()
        return w
