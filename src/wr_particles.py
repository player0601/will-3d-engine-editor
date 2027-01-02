import math
import time
import tkinter as tk
from tkinter import ttk

import wr_lgedit_core as core
import wr_parts as PT
import wr_sfxpreview as SP
import wr_sound as SND

UP, FORWARD = 1, 2
GAME_MAX = 2000
ALWAYS, PUFFS = "all the time", "in puffs"
ITSELF = "(its own place)"


def steam():
    return SP.Spec(
        name="steam", source="peffSMOKE @0055DD40", texture="particle", rate=100.0, life=3.0,
        size_curve=[(0.0, 0.12), (1.0, 0.48)], alpha_curve=[(0.0, 0.0), (0.05, 135.0), (1.0, 10.0)],
        speed=2.5, speed_spread=0.7, cone=15.0, radius=0.17, radius_spread=0.17, drag=0.7, gravity=(0.0, 0.3, 0.0))


def smoke():
    return SP.Spec(
        name="smoke", source="peffSMOKE_ANIM @0055DF30", texture="part_smoke64", rate=100.0, life=4.0,
        size_curve=[(0.0, 0.1), (1.0, 0.3)], alpha_curve=[(0.0, 155.0), (1.0, 10.0)], flip=(8, 8, 4.0),
        speed=0.6, speed_spread=0.2, cone=35.0, radius=0.15, radius_spread=0.15, drag=0.5, gravity=(0.0, 0.4, 0.0),
        fallback=(0.3, 0.3, 0.3))


def gas():
    return SP.Spec(
        name="gas", source="peffGAS @0055E140", texture="particle", rate=300.0, life=2.5, size=0.16,
        alpha_curve=[(0.0, 0.0), (0.05, 135.0), (1.0, 10.0)], speed=3.0, speed_spread=1.0, cone=12.0,
        radius=0.17, radius_spread=0.17, drag=0.8, normal=True)


def flame():
    return SP.Spec(
        name="flame", source="peffFLAME @0055DB40", texture="particle", rate=150.0, life=2.5,
        size_curve=[(0.0, 0.3), (1.0, 0.1)], alpha_curve=[(0.0, 255.0), (0.33, 255.0), (0.75, 155.0), (1.0, 5.0)],
        color_curve=[(0.0, (1.0, 1.0, 137 / 255.0)), (0.33, (1.0, 1.0, 10 / 255.0)),
                     (0.75, (1.0, 75 / 255.0, 10 / 255.0)), (1.0, (1.0, 75 / 255.0, 10 / 255.0))],
        speed=1.5, speed_spread=0.75, cone=20.0, radius=0.3, radius_spread=0.3, fallback=(1.0, 0.6, 0.1))


def spark():
    return SP.Spec(
        name="spark", source="peffSPARKLE @0055E9B0", texture="particle", rate=200.0, life=0.15,
        size_curve=[(0.0, 0.02), (0.1, 0.012), (1.0, 0.005)], color=(1.0, 1.0, 0.0),
        alpha_curve=[(0.0, 255.0), (1.0, 0.0)], speed=0.9, speed_spread=0.15, fallback=(1.0, 1.0, 0.0))


class SparkEmitter(SP.Emitter):

    def spawn(self, k, born):
        x = (born + self.phase) / self.cycle
        i = math.floor(x + 1e-6)
        d = SP._cone(self.dir, 20.0, i, self.seed + 7)
        far = 3.0 * max(0.0, x - i) * self.cycle
        return tuple(self.pos[j] + d[j] * far for j in range(3)), d


class Kind(object):

    def __init__(self, label, about, axis=None, spec=None, live=0, tpl="", script=""):
        self.label, self.about, self.axis, self.spec, self.live = label, about, axis, spec, live
        self.tpl, self.script = tpl, script


KINDS = {
    "smoke": Kind("Smoke", "Dark smoke that rises slowly.", UP, smoke, 400),
    "steam": Kind("Steam", "White steam, a fast jet that slows down and spreads.", UP, steam, 300),
    "flame": Kind("Fire, particles", "Yellow to red fire. It gives no light and hurts nobody.", UP, flame, 375),
    "gas": Kind("Gas", "Pale specks. They can also rise from every face of an object, for example a floor or a pool.",
                UP, gas, 750),
    "spark": Kind("Sparks", "Tiny yellow sparks that fly off again and again, like a broken wire. You have to be close "
                  "to see them.", FORWARD, spark, 90),
    "sfx_flame": Kind("Torch fire", "The game's own torch flame. It can give light.", tpl="sfx_flame", live=0,
                      script='[FLAME]\nisStartSFX = Yes\nisLight = 0\n\n[SOUND_CHN]\nminDist = 5\nmaxDist = 11\n\n'
                             '[SOUND]\nname = "object_flame"\nisInfLoop = 1\nisSkipSame = 0\nisStartPlay = 1\n'),
    "sfx_water_stream": Kind("Water jet", "Water that pours out and splashes where it lands.", FORWARD,
                             tpl="sfx_water_stream", live=250, script="[WATER]\nheight = 2\nsize = 1\n"),
    "sfx_fountain": Kind("Fountain water", "Only the water, no model.", tpl="sfx_fountain", live=400),
}


def kind_key(e):
    c = (getattr(e, "cls", "") or getattr(e, "tpl", "") or "").strip().lower() if isinstance(e, core.EdSnia) else ""
    return c if c in KINDS else None


def aim(turn, tilt):
    h, t = math.radians(turn), math.radians(tilt)
    return math.sin(t) * math.sin(h), math.cos(t), math.sin(t) * math.cos(h)


def rot_for(axis, turn, tilt):
    h, t = math.radians(turn), math.radians(tilt)
    d = aim(turn, tilt)
    f = (math.cos(t) * math.sin(h), -math.sin(t), math.cos(t) * math.cos(h))
    y, z = (d, f) if axis == UP else (tuple(-c for c in f), d)
    x = (y[1] * z[2] - y[2] * z[1], y[2] * z[0] - y[0] * z[2], y[0] * z[1] - y[1] * z[0])
    return tuple(round(c, 7) + 0.0 for c in x + y + z)


def way_of(rot, axis):
    r = tuple(rot or core.EdSnia.IDENTITY)
    d = r[axis * 3:axis * 3 + 3]
    n = math.sqrt(sum(c * c for c in d))
    return tuple(c / n for c in d) if n > 1e-9 else (0.0, 1.0, 0.0)


def angles_of(rot, axis):
    d = way_of(rot, axis)
    tilt = math.degrees(math.acos(max(-1.0, min(1.0, d[1]))))
    if math.hypot(d[0], d[2]) < 1e-4:
        r = tuple(rot or core.EdSnia.IDENTITY)
        f = r[6:9] if axis == UP else tuple(-c for c in r[3:6])
        k = 1.0 if d[1] > 0 else -1.0
        return math.degrees(math.atan2(f[0] * k, f[2] * k)) % 360.0, tilt
    return math.degrees(math.atan2(d[0], d[2])) % 360.0, tilt


def timing(sheet):
    a = sheet.get("ANIM") or {}
    if "emittime" not in a or "delaytime" not in a:
        return None
    return max(0.0, core._sheet_float(a, "emittime", 1.0)), max(0.0, core._sheet_float(a, "delaytime", 1.0))


def source_name(sheet):
    return str((sheet.get("GEOM") or {}).get("object", "")).strip().strip('"').strip()


def make_emitters(key, pos, rot, script, doc=None, seed=0):
    kind = KINDS[key]
    if kind.spec is None:
        return []
    sheet = core.sheet_sections(script or "")
    way = way_of(rot, kind.axis)
    if key == "spark":
        return [SparkEmitter(spark(), pos=tuple(pos), dir=way, seed=seed + i * 31, phase=i * 0.09, cycle=0.28,
                             window=(0.0, 0.25)) for i in range(3)]
    spec, phase = kind.spec(), 0.0
    beat = timing(sheet)
    if beat:
        spec.anim = (beat[0], beat[1], True)
        phase = beat[0] * 0.9
    tris = None
    name = source_name(sheet) if key == "gas" and doc is not None else ""
    if name:
        o = next((x for x in doc.objects if x.name == name), None)
        if o is not None and o.faces:
            tris = [tuple(tuple(o.verts[i]) for i in f[:3]) for f in o.faces]
    return [SP.Emitter(spec, tris=tris, pos=tuple(pos), dir=way, seed=seed, phase=phase)]


def _mark(doc, name):
    o = next((x for x in doc.objects if x.name == name), None) if name else None
    return (id(o), len(o.faces), tuple(o.verts[0]), tuple(o.verts[-1])) if o is not None and o.verts else None


def level_emitters(doc, shown=None):
    old = getattr(doc, "_particle_memo", None) or {}
    now, out = {}, []
    for s in doc.snias:
        c = (s.cls or "").strip().lower()
        if c not in KINDS or KINDS[c].spec is None or (shown is not None and not shown(s)):
            continue
        name = source_name(core.sheet_sections(s.script or "")) if c == "gas" else ""
        key = (c, tuple(s.pos), tuple(s.rot), s.script or "", s.name, _mark(doc, name))
        got = old.get(key)
        if got is None:
            got = make_emitters(c, s.pos, s.rot, s.script, doc, sum(ord(ch) for ch in s.name or "") * 131)
        now[key] = got
        out += got
    doc._particle_memo = now
    return out


def stamp_emitters(app):
    st = getattr(app, "stamp", None)
    fx = st["pf"].get("fx") if isinstance(st, dict) else None
    if not fx or not st.get("at"):
        return []
    key = (fx, tuple(st["at"]), st["yaw"])
    memo = app.__dict__.get("_particle_ghost")
    if memo is None or memo[0] != key:
        r = fx[1]
        rot = tuple(c for i in (0, 3, 6) for c in PT.spin(r[i:i + 3], st["yaw"]))
        memo = app._particle_ghost = (key, make_emitters(fx[0], st["at"], rot, fx[2], app.doc, 5))
    return memo[1]


def emitters_now(app):
    vp = app.vp
    hide = getattr(app, "hidden_count", 0)
    return level_emitters(app.doc, (lambda s: not getattr(s, "hidden", False)) if hide else None) + stamp_emitters(app)


def box(r, h):
    v = [(x, y, z) for x in (-r, r) for y in (0.0, h) for z in (-r, r)]
    f = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4),
         (1, 5, 7), (1, 7, 3)]
    return [{"verts": [list(p) for p in v], "faces": [list(t) for t in f], "tex": ""}]


def prefab(key, name, rot, script):
    kind = KINDS[key]
    row = {"name": name, "tpl": kind.tpl, "cls": "" if kind.tpl else key, "pos": [0.0, 0.0, 0.0], "scale": 1.0,
           "script": script, "rot": list(rot)}
    return {"version": 1, "name": kind.label, "base": [0.0, 0.0, 0.0], "lo": [0.0, 0.0, 0.0], "hi": [0.0, 0.0, 0.0],
            "objects": [], "snias": [row], "lights": [], "models": {}, "shown": box(0.15, 0.3),
            "fx": (key, tuple(rot), script) if kind.spec is not None else None}


def drop_section(script, section):
    out, skip = [], False
    for line in (script or "").splitlines():
        t = line.strip()
        if t.startswith("["):
            skip = t.strip("[] \t").upper() == section
        if not skip:
            out.append(line)
    text = "\n".join(out).strip("\n")
    return text + "\n" if text else ""


def live_count(key, script):
    n = KINDS[key].live
    beat = timing(core.sheet_sections(script or ""))
    if beat and KINDS[key].spec is not None and key != "spark":
        sp = KINDS[key].spec()
        n = min(n, int(sp.rate * beat[0] * math.ceil(sp.life / max(0.05, beat[0] + beat[1]))))
    return n


class ParticleWindow(tk.Toplevel):

    def __init__(self, app):
        from wr_lgedit import THEME
        super().__init__(app.root)
        self.app, self.T = app, THEME
        self.title("Particles")
        self.configure(bg=THEME["bg_panel"])
        self.transient(app.root)
        self.resizable(False, False)
        self.v, self.kind, self.ent, self.seen, self.busy = {}, None, None, None, False
        self.last, self.later, self.listed = (None, 0.0), None, None
        f = ttk.Frame(self)
        f.pack(padx=10, pady=10)
        left = ttk.Frame(f)
        left.grid(row=0, column=0, sticky="n")
        ttk.Label(left, text="New effect").pack(anchor="w")
        self.list = ttk.Treeview(left, show="tree", selectmode="browse", height=len(KINDS))
        self.list.column("#0", width=210)
        self.list.pack()
        for key, k in KINDS.items():
            self.list.insert("", "end", iid=key, text=k.label)
        ttk.Label(left, text="In this level (click to change)").pack(anchor="w", pady=(10, 0))
        g = ttk.Frame(left)
        g.pack(fill="x")
        self.mine = ttk.Treeview(g, show="tree", selectmode="browse", height=9)
        self.mine.column("#0", width=195)
        bar = ttk.Scrollbar(g, command=self.mine.yview)
        self.mine.configure(yscrollcommand=bar.set)
        self.mine.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        self.side = ttk.Frame(f, width=390, height=430)
        self.side.grid(row=0, column=1, sticky="n", padx=(12, 0))
        self.side.grid_propagate(False)
        self.side.columnconfigure(1, weight=1)
        self.list.bind("<<TreeviewSelect>>", lambda _e: self.picked())
        self.mine.bind("<<TreeviewSelect>>", lambda _e: self.picked_mine())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _e: self.app.stamp_stop() if self.app.stamp else self.close())
        self.moving = not getattr(app, "fx_animate", False)
        if self.moving:
            app._toggle_fx_anim()
        if not getattr(app, "show_sfx_particles", True):
            app._toggle_sfx_particles()
        self.show("smoke")
        self.watch()

    def close(self):
        if self.later is not None:
            self.after_cancel(self.later)
            self.later = None
        self.app._particle_win = None
        if self.app.stamp:
            self.app.stamp_stop()
        if self.moving and getattr(self.app, "fx_animate", False):
            self.app._toggle_fx_anim()
        self.destroy()
        self.app.vp.request_redraw()

    def watch(self):
        if not self.winfo_exists():
            return
        e = self.app.selection
        e = e if kind_key(e) and any(s is e for s in self.app.doc.snias) else None
        mark = (id(e), e.cls, e.script, tuple(e.rot)) if e is not None else None
        if mark != self.seen:
            self.seen = mark
            self.ent = e
            if e is not None:
                self.show(kind_key(e), e)
            elif self.kind:
                self.notes()
        rows = tuple((s.name, kind_key(s), s.script) for s in self.app.doc.snias if kind_key(s))
        if rows != self.listed:
            self.listed = rows
            self.busy = True
            self.mine.delete(*self.mine.get_children())
            for i, (name, key, _s) in enumerate(rows):
                self.mine.insert("", "end", iid=str(i), text="%s   %s" % (name, KINDS[key].label))
            self.busy = False
            self.notes()
        self.mark_lists()
        self.after(300, self.watch)

    def mark_lists(self):
        self.busy = True
        if self.list.selection() != (self.kind,):
            self.list.selection_set(self.kind)
        got = [str(i) for i, r in enumerate(self.listed or ()) if self.ent is not None and r[0] == self.ent.name]
        if list(self.mine.selection()) != got[:1]:
            self.mine.selection_set(got[:1])
        self.update_idletasks()
        self.after_idle(self.unbusy)

    def unbusy(self):
        self.busy = False

    def picked(self):
        got = self.list.selection()
        if self.busy or not got or got[0] == self.kind:
            return
        if self.app.stamp:
            self.app.stamp_stop()
        if self.ent is not None:
            self.app.clear_selection()
            self.ent = self.seen = None
        self.show(got[0])

    def picked_mine(self):
        got = self.mine.selection()
        if self.busy or not got:
            return
        name = self.listed[int(got[0])][0]
        e = next((s for s in self.app.doc.snias if s.name == name and kind_key(s)), None)
        if e is None or e is self.ent:
            return
        self.app.select_entity(e)
        if self.app.selection is e:
            self.app.vp.frame_selection()

    def row(self, key, label, value, choices=None):
        r = len(self.v) + 2
        var = tk.StringVar(value=value)
        ttk.Label(self.side, text=label).grid(row=r, column=0, sticky="w", pady=2)
        e = ttk.Entry(self.side, textvariable=var, width=26) if choices is None else ttk.Combobox(
            self.side, textvariable=var, values=choices, width=24, state="readonly")
        e.grid(row=r, column=1, sticky="we", padx=(10, 0), pady=2)
        self.v[key] = var
        var.trace_add("write", lambda *_a: self.changed(key))
        return e

    def slide(self, key, label, value, top):
        r = len(self.v) + 2
        var = tk.DoubleVar(value=value)
        ttk.Label(self.side, text=label).grid(row=r, column=0, sticky="w", pady=2)
        g = ttk.Frame(self.side)
        g.grid(row=r, column=1, sticky="we", padx=(10, 0), pady=2)
        g.columnconfigure(0, weight=1)
        ttk.Scale(g, variable=var, from_=0.0, to=top).grid(row=0, column=0, sticky="we")
        n = ttk.Label(g, width=5, anchor="e", text="%d" % round(value))
        n.grid(row=0, column=1)
        self.v[key] = var
        var.trace_add("write", lambda *_a: (n.configure(text="%d" % round(var.get())), self.changed(key)))

    def num(self, key, default, least=0.0):
        try:
            return max(least, float(self.v[key].get().replace(",", ".")))
        except (ValueError, KeyError):
            return default

    def show(self, key, e=None):
        kind = KINDS[key]
        same = key == self.kind and e is not None
        focus = self.focus_get() if same else None
        script = (e.script if e is not None else None) or kind.script
        rot = e.rot if e is not None else rot_for(kind.axis, 0.0, 0.0 if kind.axis == UP else 90.0) if kind.axis \
            else core.EdSnia.IDENTITY
        want = self.values(key, rot, script)
        if same and focus is not None and want == self.values(key, self.rot(), self.script(script)):
            return
        for c in self.side.winfo_children():
            c.destroy()
        self.kind, self.v, self.base, self.rot0 = key, {}, script, tuple(rot)
        sheet = core.sheet_sections(script)
        self.head = ttk.Label(self.side, text=kind.label)
        self.head.grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(self.side, text=kind.about, wraplength=375, justify="left", foreground=self.T["fg_dim"]).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(2, 8))
        self.building = True
        if kind.axis:
            turn, tilt = angles_of(rot, kind.axis)
            self.slide("tilt", "Tilt (180 is down)", tilt, 180.0)
            self.slide("turn", "Turn", turn, 360.0)
        if kind.spec is not None and key != "spark":
            beat = timing(sheet)
            self.row("when", "It comes", PUFFS if beat else ALWAYS, (ALWAYS, PUFFS))
            on, off = beat or (0.5, 2.0)
            self.row("on", "Puff lasts (seconds)", "%g" % on)
            self.row("off", "Pause (seconds)", "%g" % off)
        if key == "gas":
            b = self.row("from", "Rises from", source_name(sheet) or ITSELF, [ITSELF])
            b.configure(postcommand=lambda: b.configure(values=[ITSELF] + self.sources()))
            ttk.Button(self.side, text="Click it in the view", command=self.wait_object).grid(
                row=40, column=1, sticky="w", padx=(10, 0), pady=2)
        if key == "sfx_water_stream":
            w = sheet.get("WATER") or {}
            self.row("height", "Falls this deep", "%g" % core._sheet_float(w, "height", 1.0))
            self.row("size", "Size", "%g" % core._sheet_float(w, "size", 1.0))
        if key == "sfx_flame":
            self.row("light", "Gives light", "yes" if str((sheet.get("FLAME") or {}).get("islight", "0")).strip() == "1"
                     else "no", ("no", "yes"))
        self.building = False
        self.note = ttk.Label(self.side, text="", foreground=self.T["fg_dim"], wraplength=375, justify="left")
        self.note.grid(row=50, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self.many = PT.place_choice(self.side, self.app)
        self.many.grid(row=51, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self.go = ttk.Button(self.side, text="", command=self.stamp)
        self.go.grid(row=52, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self.notes()

    def values(self, key, rot, script):
        sheet = core.sheet_sections(script)
        axis = KINDS[key].axis
        return ([round(c, 3) for c in way_of(rot, axis)] if axis else None, timing(sheet), source_name(sheet),
                sheet.get("WATER"), sheet.get("FLAME"))

    def sources(self):
        return sorted((o.name for o in self.app.doc.objects if o.faces and not o.is_domain), key=str.lower)

    def wait_object(self):
        ent, kind = self.ent, self.kind
        self.note.configure(text="Now click the object in the 3D view.")
        was = self.app.selection

        def look():
            if not self.winfo_exists() or self.kind != kind:
                return
            o = self.app.selection
            if o is was or not isinstance(o, core.EdObject) or o.is_domain:
                self.after(150, look)
                return
            if ent is not None and any(s is ent for s in self.app.doc.snias):
                self.app.select_entity(ent)
                self.ent = ent
            self.v["from"].set(o.name)
        self.seen = None
        self.after(150, look)

    def rot(self):
        axis = KINDS[self.kind].axis
        if not axis or "tilt" not in self.v:
            return self.rot0
        turn, tilt = self.v["turn"].get(), self.v["tilt"].get()
        if max(abs(a - b) for a, b in zip(aim(turn, tilt), way_of(self.rot0, axis))) < 1e-4:
            return self.rot0
        return rot_for(axis, round(turn), round(tilt))

    def script(self, base=None):
        s = self.base if base is None else base
        if "when" in self.v:
            if self.v["when"].get() == PUFFS:
                s = SND.set_key(s, "ANIM", "emitTime", "%g" % self.num("on", 0.5, 0.05))
                s = SND.set_key(s, "ANIM", "delayTime", "%g" % self.num("off", 2.0))
            else:
                s = drop_section(s, "ANIM")
        if "from" in self.v:
            name = self.v["from"].get()
            s = drop_section(s, "GEOM") if name == ITSELF else SND.set_key(s, "GEOM", "object", '"%s"' % name)
        if "height" in self.v:
            s = SND.set_key(s, "WATER", "height", "%g" % self.num("height", 1.0))
            s = SND.set_key(s, "WATER", "size", "%g" % self.num("size", 1.0, 0.05))
        if "light" in self.v:
            s = SND.set_key(s, "FLAME", "isLight", "1" if self.v["light"].get() == "yes" else "0")
        return s

    def changed(self, key):
        if getattr(self, "building", False):
            return
        rot, script = self.rot(), self.script()
        st = self.app.stamp
        if isinstance(st, dict) and st["pf"].get("particles"):
            st["pf"] = self.part()
            st["mouse"] = None
        e = self.ent
        if e is not None and any(s is e for s in self.app.doc.snias) \
                and (tuple(e.rot) != rot or (e.script or "") != script):
            now = time.time()
            if self.last[0] != (id(e), key) or now - self.last[1] > 1.5:
                self.app.push_undo("particles")
            self.last = ((id(e), key), now)
            e.rot, e.script, e.edited = rot, script, True
            self.app.doc.dirty = True
            self.seen = (id(e), e.cls, e.script, tuple(e.rot))
            if self.later is not None:
                self.after_cancel(self.later)
            self.later = self.after(500, self.settle)
        self.notes()
        self.app.vp.request_redraw()

    def settle(self):
        self.later = None
        if self.ent is not None and self.app.selection is self.ent:
            self.app.build_inspector()

    def notes(self):
        if not self.kind or not self.winfo_exists():
            return
        puffs = "when" in self.v and self.v["when"].get() == PUFFS
        for k in ("on", "off"):
            if k in self.v:
                self.side.grid_slaves(row=list(self.v).index(k) + 2, column=1)[0].state(
                    ["!disabled"] if puffs else ["disabled"])
        own = self.ent is not None
        self.head.configure(text="%s: %s" % ("Changing", self.ent.name) if own else "New: " + KINDS[self.kind].label)
        self.go.configure(text="Place another one like this" if own else "Place it (click in the 3D view)")
        total = sum(live_count(k, s) for _n, k, s in self.listed or ())
        text = "About %d particles at once. All effects of this level together: about %d." % (
            live_count(self.kind, self.script()), total)
        if total > GAME_MAX:
            text += " The game draws only %d at a time, so some go missing if all are in view." % GAME_MAX
        if self.app.stamp:
            text += "\nClick in the 3D view. R turns it, PageUp and PageDown raise and lower it, Esc stops."
        self.note.configure(text=text)

    def part(self):
        name = "Actor_" + self.kind.replace("sfx_", "")
        pf = prefab(self.kind, name, self.rot(), self.script())
        pf["particles"] = True
        return pf

    def stamp(self):
        self.app.stamp_start(self.part())
        self.notes()


class ParticleMixin(object):

    _particle_win = None

    def particle_dialog(self, kind=None):
        w = self._particle_win
        if w is None or not w.winfo_exists():
            w = self._particle_win = ParticleWindow(self)
        w.lift()
        if kind:
            w.list.selection_set(kind)
            w.update_idletasks()
            w.picked()
        return w
