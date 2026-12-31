import math
import os
import re
import struct
import tkinter as tk
from tkinter import ttk, messagebox

import numpy as np

import wr_lgedit_core as core
import wr_tplanim as TA
import wr_nodes as ND
import wr_nightmap as NM

W = core.W
DAY, NIGHT, PATH = "SKY_DAY", "SKY_NIGHT", "Sun_path"
TAGS = "_&lt_&nc_&ln_&nf"
DEFAULTS = dict(dayTime=50.0, nightTime=80.0, transTime=10.0, curTime=25.0)
BLANK = "[ANIM_PROP]\nANIM_ST_EXCLUDE_HH = 1\n\n[LIGHTING]\nisSource=1\n"
ARC = ((-1250, -60, 250), (-800, 330, 160), (0, 640, 60), (800, 330, 160), (1250, -60, 250))
ROUND, STRIP = "seen from below (round picture)", "a strip around the horizon"
OWN = "(the pictures it has)"
DARK = "(the day picture made dark)"
KEEP, DOME, NOSKY = "Keep the sky it has", "New dome", "No sky"
SUN_KEEP, SUN_NEW, SUN_OFF = "Keep the path it has", "New path", "No sun"
WHEN = {"day": "Day only", "night": "Night only", "": "Always"}


def put_section(text, name, vals):
    lines = (text or "").replace("\r\n", "\n").rstrip().split("\n") if (text or "").strip() else []
    at = next((i for i, l in enumerate(lines) if l.strip().upper() == "[%s]" % name.upper()), None)
    if at is None:
        if vals is None:
            return "\n".join(lines) + ("\n" if lines else "")
        lines += ([""] if lines else []) + ["[%s]" % name]
        at = len(lines) - 1
    end = next((i for i in range(at + 1, len(lines)) if lines[i].strip().startswith("[")), len(lines))
    body = [l for l in lines[at + 1:end] if l.strip()]
    for k, v in (vals or {}).items():
        pat = re.compile(r"^\s*%s\s*=" % re.escape(k), re.I)
        body = [l for l in body if not pat.match(l)]
        if v is not None:
            body.append("%s = %s" % (k, v))
    tail = lines[end:]
    if vals is None or not body:
        out = lines[:at] + tail
    else:
        out = lines[:at + 1] + body + ([""] if tail else []) + tail
    text = "\n".join(out).strip()
    return text + "\n" if text else ""


def section(text, name):
    return {k.lower(): v for k, v in (core.sheet_sections(text).get(name.upper()) or {}).items()}


def script_of(doc, tpl):
    return (doc.tpl_script_edits or {}).get(tpl, (doc.tpl_scripts or {}).get(tpl, "")) or ""


def is_on(v):
    return str(v).strip().lower() in ("1", "yes", "true", "on")


def cycle_of(doc):
    dead = core.dropped_templates(doc)
    for tpl in list(doc.tpl_scripts or {}):
        if tpl not in dead and is_on(section(script_of(doc, tpl), "DAY_NIGHT").get("isdaynight", "")):
            return tpl
    return None


def settings_of(doc, tpl):
    got = section(script_of(doc, tpl), "DAY_NIGHT") if tpl else {}
    out = {}
    for k, d in DEFAULTS.items():
        try:
            out[k] = float(got.get(k.lower(), d))
        except ValueError:
            out[k] = d
    return out, is_on(got.get("isflare", "0" if got else "1"))


def part(doc, tpl, stem):
    return next((a for a in doc.actor_meshes or () if a.actor == tpl and not a.external
                 and (a.shown_node or "").startswith(stem)), None) if tpl else None


def has_path(doc, tpl):
    tree = ND.template_tree(doc, tpl) if tpl else None
    return tree is not None and any(n.name.startswith(PATH) for n in ND.walk(tree, tpl))


def dn_hides(view, am):
    if not view:
        return False
    return (am.shown_node or "").startswith(NIGHT if view == "day" else DAY)


def night_layer(doc, name):
    for lay in (doc.tex_layers or {}).values():
        if len(lay) > 1 and lay[0].lower() == (name or "").strip().lower():
            return lay[1]
    return name


def sky_like(doc, o):
    if o.is_domain or not o.faces:
        return False
    names = [o.name] + [doc.tex_name(t) for t in set(o.face_tex_ids or ()) | {o.global_tex_id} if t is not None]
    return any(w in (n or "").lower() for n in names for w in ("sky", "nebo"))


def extent(doc):
    pts = [v for o in doc.objects if not o.is_domain and o.verts and not sky_like(doc, o) for v in o.verts]
    if not pts:
        pts = [s.pos for s in doc.snias] or [(0.0, 0.0, 0.0)]
    p = np.array(pts, float)
    lo, hi = p.min(0), p.max(0)
    return (lo + hi) / 2, lo, hi, float(np.hypot(*(hi - lo)[[0, 2]]) / 2)


def dome(doc, layout, repeats=4, rings=8, around=32):
    mid, lo, hi, half = extent(doc)
    r = max(700.0, half * 1.25)
    high = max(r * 0.6, (hi[1] - lo[1]) * 1.3)
    base = lo[1] - 60.0
    rim = math.radians(92.0)
    verts, uv, faces = [], [], []
    for i in range(rings + 1):
        z = rim * i / rings
        for k in range(around):
            a = 2 * math.pi * k / around
            verts.append((mid[0] + r * math.sin(z) * math.cos(a), base + high * math.cos(z),
                          mid[2] + r * math.sin(z) * math.sin(a)))
    for i in range(rings + 1):
        z = i / rings
        for k in range(around + 1):
            a = 2 * math.pi * k / around
            if layout == ROUND:
                uv.append((0.5 + 0.478 * z * math.cos(a), 0.5 + 0.478 * z * math.sin(a)))
            else:
                uv.append((float(repeats) * k / around, 0.01 + 0.98 * z))
    for i in range(rings):
        for k in range(around):
            n = (k + 1) % around
            a, b, c, d = i * around + k, i * around + n, (i + 1) * around + n, (i + 1) * around + k
            s = around + 1
            ua, ub, uc, ud = i * s + k, i * s + k + 1, (i + 1) * s + k + 1, (i + 1) * s + k
            if i:
                faces.append((a, c, b, ua, uc, ub))
            faces.append((a, d, c, ua, ud, uc))
    return verts, faces, uv


def sky_object(name, verts, faces, uv, tex):
    o = core.EdObject(name, [tuple(map(float, v)) for v in verts], [tuple(f) for f in faces],
                      uv_points=[tuple(p) for p in uv], tex_id=tex)
    o.face_tex_ids = [tex] * len(faces)
    o.global_tex_id = tex
    return o


def sky_from(src, name, tex, own=False):
    verts, uv, faces, worn = [], [], [], []
    for s in src if isinstance(src, list) else [src]:
        rows = s.face_uvs if len(s.face_uvs or ()) == len(s.faces) else None
        v0, u0 = len(verts), len(uv)
        verts += list(s.verts)
        uv += list(s.uv_points)
        for i, f in enumerate(s.faces):
            u = rows[i] if rows else f[3:6] if len(f) >= 6 else (0, 1, 2)
            faces.append(tuple(v0 + k for k in f[:3]) + tuple(u0 + k for k in u[:3]))
            t = s.face_tex_ids[i] if i < len(s.face_tex_ids or ()) else s.global_tex_id
            worn.append(tex if t is None or t < 0 else t)
    o = sky_object(name, verts, faces, uv, tex)
    if own:
        o.face_tex_ids = worn
    return o


def own_picture(doc, like):
    for o in like if isinstance(like, list) else []:
        for t in list(o.face_tex_ids or ()) + [o.global_tex_id]:
            if t is not None and t >= 0:
                return doc.tex_name(t)
    return "sky_day"


def arc(doc, turn=0.0, high=640.0, tilt=0.0):
    mid = extent(doc)[0]
    a = math.radians(turn)
    b = math.radians(tilt)
    c, s = math.cos(a), math.sin(a)
    keys = []
    for x, y, z in ARC:
        y *= high / 640.0 if y > 0 else 1.0
        y, z = y * math.cos(b) - z * math.sin(b), y * math.sin(b) + z * math.cos(b)
        keys.append(np.array((mid[0] + x * c - z * s, y, mid[2] + x * s + z * c)))
    out = []
    for i, k in enumerate(keys):
        p, n = keys[max(i - 1, 0)], keys[min(i + 1, len(keys) - 1)]
        t = (n - p) / (6.0 if 0 < i < len(keys) - 1 else 3.0)
        out += [k - t, k, k + t]
    return out


def arc_line(pts, steps=12):
    p = [np.array(v, float) for v in pts]
    out = []
    for i in range(0, len(p) // 3 - 1):
        a, b, c, d = p[3 * i + 1], p[3 * i + 2], p[3 * i + 3], p[3 * i + 4]
        for k in range(steps + 1):
            t = k / float(steps)
            out.append(a * (1 - t) ** 3 + b * 3 * t * (1 - t) ** 2 + c * 3 * t * t * (1 - t) + d * t ** 3)
    return out


def path_points(doc, tpl):
    tree = ND.template_tree(doc, tpl) if tpl else None
    n = next((n for n in ND.walk(tree, tpl) if n.name.startswith(PATH)), None) if tree is not None else None
    if n is None or not n.verts:
        return []
    raw = bytes(ND.kid(n.chunk, ND.VERTS).payload)
    p = np.frombuffer(raw[4:4 + 12 * n.verts], "<f4").reshape(-1, 3).astype(float)
    m = np.array(ND.matrix_of(n.chunk)).reshape(4, 4) @ ND.parent_frame(doc, tpl, tree)[1]
    return [tuple(v) for v in (np.hstack([p, np.ones((len(p), 1))]) @ m)[:, :3]]


def path_node(pts):
    n = TA._node(PATH, 0)
    n.kids.insert(1, W.Chunk(ND.VERTS, struct.pack("<I", len(pts)) + b"".join(struct.pack("<3f", *p) for p in pts)))
    return n


def set_when(doc, lt, when):
    if lt.period == when:
        return False
    vals = {"isDay": "1" if when == "day" else None, "isNight": "1" if when == "night" else None}
    lt.script = put_section(lt.script, "DAY_NIGHT", vals if when else None)
    if not when:
        lt.layer, lt.targets = 0, []
    doc.lights_dirty = True
    return True


def make_lights(doc, turn=0.0):
    mid, lo, hi, half = extent(doc)
    k = max(1.0, half / 150.0)
    a = math.radians(turn)
    c, s = math.cos(a), math.sin(a)
    made = []
    for name, (x, y, z), rgb, kind, when in (
            ("day_sun_lm", (-250, 420, 180), (255, 236, 200), "omni", "day"),
            ("day_sky", (0, 60, 10), (92, 104, 128), "ambient", "day"),
            ("night_moon_lm", (260, 380, -140), (70, 92, 150), "omni", "night"),
            ("night_sky", (0, 60, -10), (16, 20, 38), "ambient", "night")):
        x, y, z = x * k, y * k, z * k
        lt = doc.add_light(name, float(mid[0] + x * c - z * s), float(lo[1] + y), float(mid[2] + x * s + z * c),
                           rgb=rgb, ltype=kind, near=10000.0, far=10000.0)
        set_when(doc, lt, when)
        made.append(lt)
    doc.lights_dirty = True
    return made


def new_carrier(doc):
    taken = set(doc.tpl_scripts or {}) | {a.actor for a in doc.actor_meshes or ()} | {s.name for s in doc.snias}
    name = "Actor_SUN"
    k = 2
    while name in taken:
        name, k = "Actor_SUN_%d" % k, k + 1
    mid, lo, hi, _h = extent(doc)
    tree = TA.build_template(name, [], [], [], cls="", script=BLANK)
    doc.pending_tpl_chunks = list(doc.pending_tpl_chunks or []) + [tree]
    doc.tpl_scripts[name] = BLANK
    doc.add_snia(name, float(mid[0]), float(hi[1] + 60.0), float(mid[2]), tpl=name, cls="")
    return name


def build(doc, tpl, opts):
    said = []
    old = cycle_of(doc)
    if tpl is None or ND.template_tree(doc, tpl) is None:
        tpl = new_carrier(doc)
        said.append("new actor %s" % tpl)
    if old and old != tpl:
        remove(doc, old, lights=False)
        said.append("the cycle moved here from %s" % old)
    if not any((s.tpl or s.name) == tpl for s in doc.snias):
        mid, lo, hi, _h = extent(doc)
        doc.add_snia(doc.unique_snia_name(tpl), float(mid[0]), float(hi[1] + 60.0), float(mid[2]), tpl=tpl)
    vals = {"isDayNight": "1", "isFlare": "1" if opts["sun"] != SUN_OFF else "0"}
    vals.update({k: "%g" % opts[k] for k in DEFAULTS})
    doc.tpl_script_edits[tpl] = put_section(script_of(doc, tpl), "DAY_NIGHT", vals)
    for s in doc.snias:
        if (s.tpl or s.name) == tpl and (s.script or "").strip():
            s.script = put_section(s.script, "DAY_NIGHT", vals)

    add, drop, gone = [], [], []
    day_am, night_am = part(doc, tpl, DAY), part(doc, tpl, NIGHT)
    shape = opts["sky"]
    if shape == NOSKY:
        drop += [a for a in (day_am, night_am) if a is not None]
    else:
        ids = {k: doc.tex_id(own_picture(doc, shape) if opts[k] == OWN else opts[k]) for k in ("day", "night")}
        if shape == KEEP and (day_am or night_am):
            for am, other, stem, tex in ((day_am, night_am, DAY, ids["day"]), (night_am, day_am, NIGHT, ids["night"])):
                if am is None:
                    add.append(sky_from(other, stem + TAGS, tex))
                elif set(am.face_tex_ids or [am.global_tex_id]) != {tex}:
                    am.face_tex_ids = [tex] * len(am.faces)
                    am.global_tex_id = tex
                    am.edited = True
        else:
            drop += [a for a in (day_am, night_am) if a is not None]
            if isinstance(shape, list):
                gone = shape
                add += [sky_from(shape, DAY + TAGS, ids["day"], own=opts["day"] == OWN), sky_from(shape, NIGHT + TAGS, ids["night"])]
            else:
                v, f, uv = dome(doc, opts["layout"], opts["repeats"])
                add += [sky_object(DAY + TAGS, v, f, uv, ids["day"]), sky_object(NIGHT + TAGS, v, f, uv, ids["night"])]
            said.append("sky built")
    tree = ND.template_tree(doc, tpl)
    home, frame = ND.parent_frame(doc, tpl, tree)
    names = {a.node for a in drop}
    for n in ND.walk(tree, tpl):
        if n.name in names or (n.name.startswith(PATH) and opts["sun"] != SUN_KEEP):
            ND.drop(n)
    for o in add:
        o.verts = [tuple(float(c) for c in v) for v in ND.to_local(frame, o.verts)]
        ND.hang(home.chunk, TA.mesh_node(o, 0))
    if opts["sun"] == SUN_NEW:
        ND.hang(home.chunk, path_node(ND.to_local(frame, arc(doc, opts["turn"], opts["high"], opts.get("tilt", 0.0)))))
        said.append("sun path built")
    ND.store_tree(doc, tpl, tree)
    if gone:
        doc.objects[:] = [o for o in doc.objects if not any(o is g for g in gone)]
        doc.mark_geometry_dirty()
        said.append("%s became the sky" % ", ".join(g.name for g in gone))
    if opts["lights"]:
        said.append("lights " + ", ".join(l.name for l in make_lights(doc, opts["turn"])))
    doc.dirty = True
    return tpl, said


def remove(doc, tpl, lights=True):
    doc.tpl_script_edits[tpl] = put_section(script_of(doc, tpl), "DAY_NIGHT", None)
    for s in doc.snias:
        if (s.tpl or s.name) == tpl and s.script:
            s.script = put_section(s.script, "DAY_NIGHT", None)
    tree = ND.template_tree(doc, tpl)
    for n in ND.walk(tree, tpl):
        if not n.locked and n.name.startswith((NIGHT, PATH)):
            ND.drop(n)
    ND.store_tree(doc, tpl, tree)
    if lights:
        doc.lights[:] = [l for l in doc.lights if l.period != "night"]
        for l in doc.lights:
            set_when(doc, l, "")
        twice = {n for v in (doc.tex_layers or {}).values() for n in v[1:]}
        doc.tex_layers = {k: v[:1] for k, v in (doc.tex_layers or {}).items()}
        doc.lightmap_names = [n for n in doc.lightmap_names if n not in twice]
        doc.lights_dirty = doc.lightmap_dirty = True
    doc.dirty = True


def sun_path_gl(view, GL):
    pts = getattr(view.app, "dn_path", None)
    if not pts:
        return
    GL.glDisable(GL.GL_TEXTURE_2D)
    GL.glDisable(GL.GL_LIGHTING)
    GL.glLineWidth(2.0)
    GL.glColor4f(1.0, 0.85, 0.3, 1.0)
    GL.glBegin(GL.GL_LINE_STRIP)
    for p in pts:
        GL.glVertex3f(*p)
    GL.glEnd()
    GL.glLineWidth(1.0)


class DayNightMixin(object):

    dn_view = None
    dn_path = None

    def daynight_dialog(self):
        w = getattr(self, "_dn_win", None)
        if w is not None and w.winfo_exists():
            w.lift()
            return w
        self._dn_win = DayNightWindow(self)
        return self._dn_win

    def dn_show(self, view):
        self.dn_view = view or None
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()


class DayNightWindow(tk.Toplevel):

    def __init__(self, app):
        import wr_lgedit as L
        super().__init__(app.root)
        self.app, self.T, self.doc, self.pics = app, L.THEME, app.doc, {}
        self.title("Day and night")
        self.transient(app.root)
        f = ttk.Frame(self)
        f.pack(fill="both", expand=True, padx=8, pady=8)
        f.columnconfigure(0, weight=1)
        f.columnconfigure(1, weight=1)
        self.state_label = ttk.Label(f, text="", font=self.T["font_head"])
        self.state_label.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
        self.v = {}
        a = self.box(f, "Time", 1, 0)
        self.combo(a, "carrier", "Actor that runs it", [], 0)
        self.entry(a, "dayTime", "Day lasts (seconds)", 1)
        self.entry(a, "nightTime", "Night lasts (seconds)", 2)
        self.entry(a, "transTime", "Dawn and dusk fade (seconds)", 3)
        self.entry(a, "curTime", "Starts at (seconds into the day)", 4)
        b = self.box(f, "Sun with lens flare", 1, 1)
        self.combo(b, "sun", "Sun", [SUN_KEEP, SUN_NEW, SUN_OFF], 0)
        self.entry(b, "turn", "Turn the path (degrees)", 1, "0")
        self.entry(b, "high", "Height at noon", 2, "640")
        self.entry(b, "tilt", "Lean to the side (degrees)", 3, "0")
        self.small(b, "The yellow line in the 3D view is the way the sun goes, from dawn to dusk. "
                      "The game draws the sun only within about 1000 units of the player.", 4)
        for k in ("sun", "turn", "high", "tilt"):
            self.v[k].trace_add("write", lambda *_a: self.show_path())
        c = self.box(f, "Sky", 2, 0)
        self.combo(c, "sky", "Sky", [], 0)
        self.combo(c, "day", "Day picture", [], 1, edit=True)
        self.combo(c, "night", "Night picture", [], 2, edit=True)
        self.combo(c, "layout", "The pictures are", [ROUND, STRIP], 3)
        self.entry(c, "repeats", "Repeats around (strip only)", 4, "4")
        row = ttk.Frame(c)
        row.grid(row=5, column=0, columnspan=2, sticky="we", pady=4)
        self.thumb = {}
        for k in ("day", "night"):
            self.thumb[k] = tk.Label(row, bd=0, bg=self.T["bg_field"], width=14, height=6)
            self.thumb[k].pack(side="left", padx=(0, 6))
            self.v[k].trace_add("write", lambda *_a, k=k: self.paint(k))
        d = self.box(f, "Lights", 2, 1)
        d.columnconfigure(0, weight=1)
        self.list = ttk.Treeview(d, columns=("when",), height=8, selectmode="extended")
        self.list.heading("#0", text="Light", anchor="w")
        self.list.heading("when", text="Shines", anchor="w")
        self.list.column("#0", width=190)
        self.list.column("when", width=90)
        self.list.grid(row=0, column=0, columnspan=2, sticky="nsew")
        bar = ttk.Scrollbar(d, command=self.list.yview)
        bar.grid(row=0, column=2, sticky="ns")
        self.list.configure(yscrollcommand=bar.set)
        row = ttk.Frame(d)
        row.grid(row=1, column=0, columnspan=3, sticky="we", pady=4)
        for text, w in (("Day only", "day"), ("Night only", "night"), ("Always", "")):
            ttk.Button(row, text=text, command=lambda w=w: self.when(w)).pack(side="left", padx=(0, 4))
        self.v["lights"] = tk.BooleanVar(value=False)
        ttk.Checkbutton(d, text="Add a sun, a moon and two sky glows on Apply", variable=self.v["lights"]).grid(
            row=2, column=0, columnspan=3, sticky="w")
        self.small(d, "With new lights, shadows and light change only after a lightmap bake on one page. For a level "
                      "that already has its lightmap, use this instead:", 3)
        n = ttk.LabelFrame(d, text="Night lightmap from the level's own")
        n.grid(row=4, column=0, columnspan=3, sticky="we", pady=(4, 0), ipadx=4, ipady=2)
        n.columnconfigure(1, weight=1)
        mem = app._load_cfg_value("night_lightmap", {}, want=dict) or {}
        self.entry(n, "bright", "Brightness at night (%)", 0, "%g" % mem.get("bright", NM.DEFAULTS["bright"]))
        self.entry(n, "blue", "Blue tint (%)", 1, "%g" % mem.get("blue", NM.DEFAULTS["blue"]))
        self.v["keep"] = tk.BooleanVar(value=bool(mem.get("keep", NM.DEFAULTS["keep"])))
        ttk.Checkbutton(n, text="Torches and other small warm lights stay lit", variable=self.v["keep"]).grid(
            row=2, column=0, columnspan=2, sticky="w")
        self.b_night = ttk.Button(n, text="Make the night lightmap", command=self.night_map)
        self.b_night.grid(row=3, column=0, columnspan=2, sticky="w", pady=(2, 0))
        row = ttk.Frame(f)
        row.grid(row=3, column=0, columnspan=2, sticky="we", pady=(8, 0))
        ttk.Label(row, text="Show in the 3D view").pack(side="left")
        self.view = tk.StringVar(value={"day": "Day", "night": "Night"}.get(app.dn_view, "Both"))
        for k in ("Both", "Day", "Night"):
            ttk.Radiobutton(row, text=k, value=k, variable=self.view, command=self.switch).pack(side="left", padx=4)
        row = ttk.Frame(f)
        row.grid(row=4, column=0, columnspan=2, sticky="we", pady=(8, 0))
        ttk.Button(row, text="Apply", command=self.apply).pack(side="left")
        ttk.Button(row, text="Bake lightmap…", command=self.bake).pack(side="left", padx=4)
        ttk.Button(row, text="Actor parts…", command=lambda: app.actor_parts_dialog(self.tpl)).pack(side="left")
        self.b_del = ttk.Button(row, text="Remove the cycle", command=self.take_off)
        self.b_del.pack(side="left", padx=4)
        ttk.Button(row, text="Close", command=self.destroy).pack(side="right")
        self.bind("<Escape>", lambda _e: self.destroy())
        self.fill()

    def destroy(self):
        self.app.dn_path = None
        self.app.vp.request_redraw()
        super().destroy()

    def switch(self):
        self.app.dn_show({"Day": "day", "Night": "night"}.get(self.view.get()))

    def bake(self):
        self.app.bake_lightmap_dialog()
        if self.winfo_exists():
            self.lights()
            self.switch()

    def dark_sky(self, opts):
        import wrtexload
        app, vp = self.app, self.app.vp
        name = own_picture(app.doc, opts["sky"]) if opts["day"] == OWN else opts["day"]
        vp._ensure_tex_caches()
        im = wrtexload.load_texture_image(name, vp._png_cache, vp._pct_cache)
        if im is None:
            raise ValueError("The sky picture %s was not found." % name)
        at = (vp._pct_cache or {}).get(name.lower())
        if not at and not app.tex_root_pct and not app.pj_dir():
            raise ValueError("Set the game folder first.")
        folder = app.pj_folder("textures") or (os.path.dirname(at) if at else app.tex_root_pct)
        pic = NM.darken(np.asarray(im.convert("RGB")), NM.night_colour(self.number("bright", 0) * 0.6, self.number("blue", 0)))
        for n, p in NM.write([(name + "_night", pic)], folder):
            vp.register_texture_file(n, p)
            app.log("  wrote %s" % p)
        return name + "_night"

    def night_map(self):
        app = self.app
        doc = app.doc
        try:
            opts = dict(NM.DEFAULTS, bright=self.number("bright", 0), blue=self.number("blue", 0), keep=self.v["keep"].get())
        except ValueError as ex:
            return messagebox.showerror("Day and night", str(ex), parent=self)
        import wrtexload
        vp = app.vp
        vp._ensure_tex_caches()
        plain, _moving = NM.pages_of(doc)
        at = next((vp._pct_cache[n.lower()] for _i, n in plain if n.lower() in (vp._pct_cache or {})), None)
        folder = app.pj_folder("textures", "lm") or (
            os.path.dirname(at) if at else os.path.join(app.tex_root_pct, "lm") if app.tex_root_pct else None)
        if folder is None:
            return messagebox.showerror("Day and night", "Set the game folder first.", parent=self)
        app.push_undo("night lightmap")
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            files, said = NM.build(doc, lambda n: wrtexload.load_texture_image(n, vp._png_cache, vp._pct_cache), opts)
            made = NM.write(files, folder)
        except (ValueError, OSError) as ex:
            app.undo()
            return messagebox.showerror("Day and night", str(ex), parent=self)
        finally:
            self.configure(cursor="")
        for n, p in made:
            vp.register_texture_file(n, p)
            app.log("  wrote %s" % p)
        app._save_cfg_value("night_lightmap", {k: opts[k] for k in ("bright", "blue", "keep")})
        app.log("Night lightmap made%s. Save the level to use it." % (": " + "; ".join(said) if said else ""))
        self.v["lights"].set(False)
        self.lights()
        self.view.set("Night")
        app.show_lightmap = True
        self.switch()
        app.refresh_tree()

    def box(self, parent, title, r, c):
        b = ttk.LabelFrame(parent, text=title)
        b.grid(row=r, column=c, sticky="nsew", padx=3, pady=3, ipadx=4, ipady=2)
        b.columnconfigure(1, weight=1)
        return b

    def entry(self, parent, key, label, r, value=""):
        ttk.Label(parent, text=label).grid(row=r, column=0, sticky="w", padx=(0, 6))
        self.v[key] = tk.StringVar(value=value)
        ttk.Entry(parent, textvariable=self.v[key], width=9).grid(row=r, column=1, sticky="w", pady=1)

    def combo(self, parent, key, label, values, r, edit=False):
        ttk.Label(parent, text=label).grid(row=r, column=0, sticky="w", padx=(0, 6))
        self.v[key] = tk.StringVar(value=values[0] if values else "")
        cb = ttk.Combobox(parent, textvariable=self.v[key], values=values, width=28,
                          state="normal" if edit else "readonly")
        cb.grid(row=r, column=1, sticky="we", pady=1)
        setattr(self, "cb_" + key, cb)

    def small(self, parent, text, r):
        ttk.Label(parent, text=text, font=self.T["font_small"], foreground=self.T["fg_dim"], justify="left",
                  wraplength=290).grid(row=r, column=0, columnspan=3, sticky="w", pady=(4, 0))

    def pictures(self):
        vp = self.app.vp
        vp._ensure_tex_caches()
        have = {n.lower(): n for n in self.app.doc.textures if n}
        for c in (vp._png_cache, vp._pct_cache):
            for n in c or ():
                if "sky" in n or "nebo" in n:
                    have.setdefault(n, n)
        return sorted(n for k, n in have.items() if "sky" in k or "nebo" in k), have

    def fill(self):
        doc = self.doc = self.app.doc
        self.tpl = cycle_of(doc)
        self.state_label.configure(text="The cycle runs on %s" % doc.tpl_shown(self.tpl) if self.tpl
                                   else "This level has no day and night yet. Set it up and press Apply.")
        placed = {s.tpl or s.name for s in doc.snias}
        own = sorted(n for n in (doc.tpl_scripts or {}) if n in placed and "sun" in n.lower())
        if self.tpl and self.tpl not in own:
            own.insert(0, self.tpl)
        self.carriers = [None] + own
        self.carrier_names = ["A new actor"] + [doc.tpl_shown(n) for n in own]
        self.cb_carrier.configure(values=self.carrier_names)
        self.v["carrier"].set(self.carrier_names[self.carriers.index(self.tpl) if self.tpl else 1 if own else 0])
        vals, flare = settings_of(doc, self.tpl)
        for k, x in vals.items():
            self.v[k].set("%g" % x)
        if not self.tpl:
            self.v["transTime"].set("4")
        carrier = self.carrier()
        path = has_path(doc, carrier)
        self.cb_sun.configure(values=([SUN_KEEP] if path else []) + [SUN_NEW, SUN_OFF])
        self.v["sun"].set(SUN_OFF if self.tpl and not flare else SUN_KEEP if path else SUN_NEW)
        day, night = part(doc, carrier, DAY), part(doc, carrier, NIGHT)
        self.skies = [(KEEP, KEEP)] if day or night else []
        like = [o for o in doc.objects if sky_like(doc, o)]
        if len(like) > 1:
            self.skies.append(("Use the level's own sky (%d objects)" % len(like), like))
        self.skies += [("Use the object %s%s" % (o.name, " (%d)" % (i + 1) if len(like) > 1 else ""), [o])
                       for i, o in enumerate(like)]
        self.skies += [(DOME, DOME), (NOSKY, NOSKY)]
        self.cb_sky.configure(values=[n for n, _o in self.skies])
        self.v["sky"].set(NOSKY if self.tpl and not (day or night or like) else self.skies[0][0])
        sky, have = self.pictures()
        if like and not day:
            sky = [OWN] + sky
        for k, am, want in (("day", day, ("sky_day_dome", "sky_day")), ("night", night, ("sky_night", "sky_night_dome") if like and not night else
                               ("sky_night_dome", "sky_night"))):
            getattr(self, "cb_" + k).configure(values=sky if k == "day" else [DARK] + [s for s in sky if s != OWN])
            ids = [t for t in (am.face_tex_ids or [am.global_tex_id]) if t is not None] if am is not None else []
            self.v[k].set(doc.tex_name(ids[0]) if ids
                          else next((have[w] for w in want if w in have), sky[0] if sky else ""))
        if like and not day:
            self.v["day"].set(OWN)
            self.v["night"].set(DARK)
        self.v["layout"].set(ROUND if "dome" in self.v["day"].get().lower() else STRIP)
        baked = bool(NM.pages_of(doc)[0])
        self.v["lights"].set(not baked and not any(l.period for l in doc.lights))
        self.b_night.configure(state="normal" if baked else "disabled")
        self.b_del.configure(state="normal" if self.tpl else "disabled")
        self.lights()
        self.show_path()

    def lights(self):
        self.list.delete(*self.list.get_children())
        for i, l in enumerate(self.app.doc.lights):
            self.list.insert("", "end", iid=str(i), text=l.name, values=(WHEN[l.period],))

    def carrier(self):
        got = self.v["carrier"].get()
        return self.carriers[self.carrier_names.index(got)] if got in self.carrier_names else None

    def when(self, w):
        if self.app.doc is not self.doc:
            return self.fill()
        rows = [int(i) for i in self.list.selection()]
        if not rows:
            return
        self.app.push_undo("light day or night")
        for i in rows:
            set_when(self.app.doc, self.app.doc.lights[i], w)
        self.app.doc.dirty = True
        self.lights()

    def paint(self, key):
        try:
            from PIL import ImageTk
            import wrtexload
            vp = self.app.vp
            im = wrtexload.load_texture_image(self.v[key].get(), vp._png_cache, vp._pct_cache)
            im = im.convert("RGB").resize((96, 96))
            self.pics[key] = ImageTk.PhotoImage(im, master=self)
            self.thumb[key].configure(image=self.pics[key], width=96, height=96)
        except Exception:
            self.thumb[key].configure(image="", width=14, height=6)

    def number(self, key, least=None):
        try:
            x = float(self.v[key].get().replace(",", "."))
        except ValueError:
            raise ValueError("'%s' is not a number." % self.v[key].get())
        if least is not None and x < least:
            raise ValueError("%g is too small there, use %g or more." % (x, least))
        return x

    def show_path(self):
        try:
            if self.v["sun"].get() == SUN_NEW:
                pts = arc(self.app.doc, self.number("turn"), self.number("high"), self.number("tilt"))
            elif self.v["sun"].get() == SUN_KEEP:
                pts = path_points(self.app.doc, self.carrier())
            else:
                pts = []
        except ValueError:
            return
        self.app.dn_path = [tuple(p) for p in arc_line(pts)] if pts else None
        self.app.vp.request_redraw()

    def options(self):
        o = {k: self.number(k, m) for k, m in (("dayTime", 1), ("nightTime", 1), ("transTime", 0.1), ("curTime", 0),
                                              ("high", 10), ("turn", None), ("tilt", None), ("repeats", 1))}
        if o["transTime"] * 2 > min(o["dayTime"], o["nightTime"]):
            raise ValueError("The fade is too long: it can be at most half of the day and half of the night.")
        o["sun"], o["layout"] = self.v["sun"].get(), self.v["layout"].get()
        o["repeats"] = round(o["repeats"])
        o["sky"] = dict(self.skies)[self.v["sky"].get()]
        o["day"], o["night"] = self.v["day"].get().strip(), self.v["night"].get().strip()
        if o["sky"] != NOSKY and not (o["day"] and o["night"]):
            raise ValueError("Choose a day picture and a night picture.")
        o["lights"] = self.v["lights"].get()
        return o

    def apply(self):
        app = self.app
        if app.doc is not self.doc:
            return self.fill()
        try:
            opts = self.options()
        except ValueError as ex:
            return messagebox.showerror("Day and night", str(ex), parent=self)
        if isinstance(opts["sky"], list) and {id(o) for o in opts["sky"]} - {id(o) for o in app.doc.objects}:
            return self.fill()
        if opts["night"] == DARK and opts["sky"] != NOSKY:
            try:
                opts["night"] = self.dark_sky(opts)
            except (ValueError, OSError) as ex:
                return messagebox.showerror("Day and night", str(ex), parent=self)
        app.push_undo("day and night")
        tpl, said = build(app.doc, self.carrier(), opts)
        app.parts_changed()
        app.log("Day and night runs on %s%s." % (app.doc.tpl_shown(tpl), ": " + "; ".join(said) if said else ""))
        kinds = {l.period for l in app.doc.lights}
        if not {"day", "night"} <= kinds:
            app.log("  no day and night lights yet: the sky will change, the light on the level will not. "
                    "Press Make the night lightmap for that.")
        elif not any(len(v) > 1 for v in (app.doc.tex_layers or {}).values()):
            app.log("  bake the lightmap now (Lightmap > Bake lightmap), so the light changes with the sky.")
        self.fill()

    def take_off(self):
        if self.app.doc is not self.doc:
            return self.fill()
        if self.tpl is None or not messagebox.askyesno(
                "Remove the cycle", "Take day and night out of this level?\n\nThe night sky, the sun path and the "
                "night lights go. The day sky and the day lights stay.", parent=self):
            return
        self.app.push_undo("remove day and night")
        remove(self.app.doc, self.tpl)
        self.view.set("Both")
        self.app.dn_show(None)
        self.app.parts_changed()
        self.app.log("Day and night removed.")
        self.fill()
