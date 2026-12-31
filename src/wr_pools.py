import math
import re
import tkinter as tk
from tkinter import ttk

import numpy as np

import wr_domdraw as DD
import wr_lgedit_core as core
import wr_maker as MK
import wr_sound as SND
import wr_vis as V

WATER, LAVA = "Water", "Lava"
FLOOR, EDGE = "the bottom of the pool", "the edge of the pool"
MOST = 30
CLASSES = ("water", "lava")
QUIET = "(none)"
SOUNDS = {WATER: (QUIET, "ambient_still_water_loop", "ambient_river_loop", "ambient_river_echo_loop"),
          LAVA: (QUIET, "ambient_lava_loop")}
WAVES = {WATER: ("0 (still)", "0.1 (calm)", "0.4 (waves)", "1 (rough)"),
         LAVA: ("0 (still)", "0.3 (calm)", "0.8 (waves)", "2 (rough)")}
COLOURS = {WATER: ("14, 30, 44 (dark blue)", "20, 70, 90 (light blue)", "24, 48, 26 (green)", "52, 42, 24 (muddy)"),
           LAVA: ("213, 69, 10 (orange)", "180, 20, 5 (red)", "0, 253, 46 (acid green)")}
BALLS = ("0 (never)", "1 (now and then)", "3 (many)")
REFLECT = '[REFLECTION]\ntex="emap_water"\nblendCoeff=.16\nblendType="add"\nsphRadius = 150\ngamma = 0.5\n'


def number(text, default=0.0):
    m = re.match(r"\s*([-+]?\d*[.,]?\d+)", text or "")
    return float(m.group(1).replace(",", ".")) if m else default


def rgb(text, default):
    got = [min(255, int(x)) for x in re.findall(r"\d+", (text or "").split("(")[0])]
    return tuple(got[-3:]) if len(got) >= 3 else default


def side_clip(ring, k, at, keep_low):
    out = []
    for i, p in enumerate(ring):
        q = ring[(i + 1) % len(ring)]
        a, b = p[k] - at, q[k] - at
        if keep_low:
            a, b = -a, -b
        if a >= -1e-9:
            out.append(p)
        if (a > 1e-9 and b < -1e-9) or (a < -1e-9 and b > 1e-9):
            t = a / (a - b)
            c = [p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t]
            c[k] = at
            out.append(tuple(c))
    return out


def area(ring):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1])) * 0.5


def cell_size(total):
    return max(1.0, math.sqrt(total / 200.0))


def tessellate(tris, cell):
    tris = [list(t) if area(list(t)) > 0 else [t[0], t[2], t[1]] for t in tris if abs(area(list(t))) > 1e-9]
    if not tris:
        return [], []
    a = np.array(tris)
    lo, hi = a.min(axis=(0, 1)), a.max(axis=(0, 1))
    tl, th = a.min(axis=1), a.max(axis=1)
    n = [max(1, int(math.ceil((hi[k] - lo[k]) / cell - 1e-6))) for k in (0, 1)]
    lines = [[float(lo[k]) + float(hi[k] - lo[k]) * i / n[k] for i in range(n[k] + 1)] for k in (0, 1)]
    pts, where, rings = [], {}, []

    def index(p):
        x, z = int(round(p[0] * 1000)), int(round(p[1] * 1000))
        for dx in (0, -1, 1):
            for dz in (0, -1, 1):
                i = where.get((x + dx, z + dz))
                if i is not None and math.dist(pts[i], p) < 1e-3:
                    return i
        where[x, z] = len(pts)
        pts.append((float(p[0]), float(p[1])))
        return len(pts) - 1

    def ring_of(poly):
        out = []
        for p in poly:
            i = index(p)
            if not out or out[-1] != i:
                out.append(i)
        while len(out) > 1 and out[0] == out[-1]:
            out.pop()
        return out

    for i in range(n[0]):
        x0, x1 = lines[0][i], lines[0][i + 1]
        for j in range(n[1]):
            z0, z1 = lines[1][j], lines[1][j + 1]
            near = np.nonzero((tl[:, 0] < x1) & (th[:, 0] > x0) & (tl[:, 1] < z1) & (th[:, 1] > z0))[0]
            parts, got = [], 0.0
            for t in near:
                r = tris[t]
                for k, at, low in ((0, x0, False), (0, x1, True), (1, z0, False), (1, z1, True)):
                    r = side_clip(r, k, at, low) if len(r) > 2 else []
                if len(r) > 2 and area(r) > 1e-8:
                    parts.append(r)
                    got += area(r)
            if got > (x1 - x0) * (z1 - z0) * (1.0 - 1e-5):
                parts = [[(x0, z0), (x1, z0), (x1, z1), (x0, z1)]]
            rings += [q for q in map(ring_of, parts) if len(q) > 2]
    p = np.array(pts)
    faces = []
    for r in rings:
        full = []
        for a, b in zip(r, r[1:] + r[:1]):
            full.append(a)
            d = p[b] - p[a]
            s = float(d @ d)
            q = p - p[a]
            t = (q @ d) / s
            off = np.abs(q[:, 0] * d[1] - q[:, 1] * d[0]) / math.sqrt(s)
            on = np.nonzero((off < 1e-3) & (t > 1e-6) & (t < 1 - 1e-6))[0]
            full += [int(i) for i in on[np.argsort(t[on])] if i not in (a, b)]
        best = None
        for s in range(len(full)):
            turn = full[s:] + full[:s]
            fan = [(turn[0], turn[k], turn[k + 1]) for k in range(1, len(turn) - 1)]
            if min(area([pts[i] for i in f]) for f in fan) > 1e-5:
                best = fan
                break
        if best is None:
            mid = len(pts)
            pts.append((sum(pts[i][0] for i in full) / len(full), sum(pts[i][1] for i in full) / len(full)))
            best = [(mid, a, b) for a, b in zip(full, full[1:] + full[:1])]
        faces += [f for f in best if area([pts[i] for i in f]) > 1e-8]
    return pts, faces


def tile_size(kind, size):
    return min(10.0, max(3.5, size / 9.0)) if kind == WATER else min(50.0, max(10.0, size))


def sheet_mesh(doc, name, tris, y, tex, tile, cell):
    pts, faces = tessellate(tris, cell)
    faces = [(a, c, b) for a, b, c in faces]
    o = core.EdObject(name, [(x, y, z) for x, z in pts], [f + f for f in faces],
                      [(x / tile, z / tile) for x, z in pts], tex_id=doc.tex_id(tex))
    return o


def domain_facing(v, faces):
    want = core._orient_up()
    out = []
    for a, b, c in faces:
        p, q, r = v[a], v[b], v[c]
        ny = (q[2] - p[2]) * (r[0] - p[0]) - (q[0] - p[0]) * (r[2] - p[2])
        out.append((a, b, c) if (ny > 0) == want else (a, c, b))
    return out


def outline_mesh(name, tris, y, tex):
    v, at, f = [], {}, []
    for t in tris:
        ids = []
        for p in t:
            k = (round(p[0], 3), round(p[1], 3))
            if k not in at:
                at[k] = len(v)
                v.append((float(p[0]), y, float(p[1])))
            ids.append(at[k])
        if len(set(ids)) == 3:
            f.append(tuple(ids))
    return core.EdObject(name, v, [t + t for t in domain_facing(v, f)], [(0.0, 0.0)] * len(v), tex_id=tex, collide=False)


def ground_under(doc, spots, y, skip=()):
    low = None
    sx, sz = np.array([s[0] for s in spots]), np.array([s[1] for s in spots])
    best = np.full(len(spots), -np.inf)
    for o in doc.objects:
        if o.is_domain or not o.verts or not o.faces or any(o is s for s in skip) or getattr(o, "helper", False):
            continue
        v = np.array([p[:3] for p in o.verts], dtype=float)
        a, b = v.min(axis=0), v.max(axis=0)
        if a[1] >= y or not ((sx >= a[0]) & (sx <= b[0]) & (sz >= a[2]) & (sz <= b[2])).any():
            continue
        t = v[np.array([f[:3] for f in o.faces])]
        p, q, r = t[:, 0], t[:, 1], t[:, 2]
        det = (q[:, 2] - r[:, 2]) * (p[:, 0] - r[:, 0]) + (r[:, 0] - q[:, 0]) * (p[:, 2] - r[:, 2])
        ok = np.abs(det) > 1e-9
        p, q, r, det = p[ok], q[ok], r[ok], det[ok]
        for i in range(len(spots)):
            u = ((q[:, 2] - r[:, 2]) * (sx[i] - r[:, 0]) + (r[:, 0] - q[:, 0]) * (sz[i] - r[:, 2])) / det
            w = ((r[:, 2] - p[:, 2]) * (sx[i] - r[:, 0]) + (p[:, 0] - r[:, 0]) * (sz[i] - r[:, 2])) / det
            k = (u >= -1e-6) & (w >= -1e-6) & (u + w <= 1 + 1e-6)
            if k.any():
                h = u[k] * p[k, 1] + w[k] * q[k, 1] + (1 - u[k] - w[k]) * r[k, 1]
                h = h[h < y - 0.02]
                if len(h):
                    best[i] = max(best[i], h.max())
    got = best[np.isfinite(best)]
    if len(got):
        low = float(got.min())
    return low


def flood(doc, spot, y):
    s = V.Sight(V.walls(doc))
    if s.grid is None:
        return None
    try:
        for cell in (1.0, 2.0, 4.0, 8.0, 16.0):
            seen, edge, ring = {(0, 0)}, [(0, 0)], set()
            while edge and len(seen) <= 450:
                pairs = [(c, (c[0] + a, c[1] + b)) for c in edge for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))]
                pairs = [p for p in pairs if p[1] not in seen]
                if not pairs:
                    break
                at = [np.array([[spot[0] + p[k][0] * cell, y, spot[1] + p[k][1] * cell] for p in pairs]) for k in (0, 1)]
                more = (at[1] - at[0]) * (0.1 / cell)
                free = s.open(at[0] - more, at[1] + more) & s.open(at[1] + more, at[0] - more)
                edge = []
                for (_c, n), ok in zip(pairs, free):
                    if ok and n not in seen:
                        seen.add(n)
                        edge.append(n)
            if len(seen) <= 450:
                break
        else:
            return None
    finally:
        s.close()
    for i, j in seen:
        ring |= {(i + a, j + b) for a in (-1, 0, 1) for b in (-1, 0, 1)}
    cells = seen | ring

    def quad(i0, i1, j0, j1):
        x0, x1 = spot[0] + (i0 - 0.5) * cell, spot[0] + (i1 + 0.5) * cell
        z0, z1 = spot[1] + (j0 - 0.5) * cell, spot[1] + (j1 + 0.5) * cell
        return [((x0, z0), (x1, z0), (x1, z1)), ((x0, z0), (x1, z1), (x0, z1))]
    fine = [t for i, j in sorted(cells) for t in quad(i, i, j, j)]
    runs, rough = {}, []
    for j in sorted({c[1] for c in cells}):
        row = sorted(c[0] for c in cells if c[1] == j)
        now, a = {}, row[0]
        for k, i in enumerate(row):
            if k + 1 == len(row) or row[k + 1] != i + 1:
                now[a, i] = runs.get((a, i), j)
                a = row[k + 1] if k + 1 < len(row) else a
        for key, j0 in runs.items():
            if key not in now:
                rough += quad(key[0], key[1], j0, j - 1)
        runs, last = now, j
    for key, j0 in runs.items():
        rough += quad(key[0], key[1], j0, last)
    pts, faces = tessellate(rough, 1e9)
    return fine, [tuple(pts[i] for i in f) for f in faces], cell, [
        (spot[0] + i * cell, spot[1] + j * cell) for i, j in sorted(seen)]


def sheet_text(kind, s):
    r, g, b = s["colour"]
    if kind == WATER:
        t = ("[WATER]\nmaxAmp = %g\nfreqXZ = 0.5\nfreqTime = 1.5\nmaxDistUpdate = 60\nscrollUSpeedBase = -0.05\n"
             "scrollVSpeedBase = %g\nnTexBase = 30\nnameTexBase = \"water\"\ntexAnimTimeBase = 2\n"
             % (s["wave"], s["flow"]))
        fog = ("\n[FOG]\ncolor = 255, %d, %d, %d\ndepth = %g\nnearIntensity = 0.3\nfarIntensity = 0.95\nfarDist = %g\n"
               "gamma = 1\n" % (r, g, b, s["depth"], s["see"]))
        return t + fog
    t = ("[WATER]\nmaxAmp = %g\nfreqXZ = 1.5\nfreqTime = 0.2\nmaxDistUpdate = 60\nmaxAmpUV = 0.15\nfreqXZUV = 1\n"
         "freqTimeUV = 0.2\n" % s["wave"])
    t += "\n[LAVA]\nspeedY = 10\nspeedYDisp = 2\nspeedXZ = 1\ncount = %d\ncountDisp = %d\ntime = %g\n" % ball_keys(
        s["balls"])
    return t + ("\n[FOG]\nisGround = Yes\ncolor = %d, %d, %d\ndepth = %g\nnearIntensity = 0.35\nfarIntensity = 0.9\n"
                "farDist = %g\nisApplyNoise = Yes\nfreqXZ = 0.75\nfreqTime = 1\nnoisePercent = 0.45\nwindSpeed = 1\n"
                "farNoiseScale = 0.3\n" % (r, g, b, s["depth"] + s["glow"], s["see"]))


def ball_keys(n):
    n = max(0, int(n))
    return n, min(1, n), 4 if n else 3600


def count(doc):
    return sum(1 for s in doc.snias if (s.cls or "").lower() in CLASSES)


def sound_domain(doc, kind, name, sound, lo, hi, y, bottom):
    out = 15.0
    top = 25.0
    text = ("[DOMAIN]\nheight = %g\n\n[DOM_SND]\nfadeTime = 1\n\n[SOUND_CHN]\nminDist = 15\nmaxDist = 55\n"
            "isRandNext = No\nisRandPos = No\nisDisable3D = Yes\n\n[SOUND]\nname = \"%s\"\nisInfLoop = Yes\n"
            % (y - bottom + 1.0 + top, sound))
    return doc.add_domain_quad("&dom_snd_" + re.sub(r"^Actor_", "", name), lo[0] - out, hi[0] + out, lo[1] - out,
                               hi[1] + out, y=bottom - 1.0, script=text)


def make(app, kind, tris, y, s, source=None, volume=None, cell=None):
    doc = app.doc
    if count(doc) >= MOST:
        app.log("The level already has %d waters and lavas. The game keeps count of %d and no more." % (count(doc), MOST))
        return None
    flat = [p for t in tris for p in t]
    lo = [min(p[k] for p in flat) for k in (0, 1)]
    hi = [max(p[k] for p in flat) for k in (0, 1)]
    spots = [(sum(p[0] for p in t) / 3.0, sum(p[1] for p in t) / 3.0) for t in tris[:40]]
    mid = ((lo[0] + hi[0]) / 2.0, (lo[1] + hi[1]) / 2.0)
    spots += [(m[0] + (p[0] - m[0]) * 0.9, m[1] + (p[1] - m[1]) * 0.9) for t, m in list(zip(tris, spots))[:40] for p in t]
    s = dict(s)
    if not s.get("depth"):
        low = ground_under(doc, spots, y, (source,) if source is not None else ())
        s["depth"] = round(y - low + 0.3, 2) if low is not None else 5.0
    if not s.get("see"):
        s["see"] = max(2.0, s["depth"]) if kind == WATER else 15.0
    size = max(hi[0] - lo[0], hi[1] - lo[1])
    total = sum(abs(area(list(t))) for t in tris)
    app.push_undo("make " + kind.lower())
    first = sheet_mesh(doc, "surface", tris, y, "water_baselayer" if kind == WATER else s.get("skin") or "lava", tile_size(kind, size),
                       cell or cell_size(total))
    if not first.faces:
        app._undo.pop()
        app.log("There is no area inside this outline.")
        return None
    if kind == WATER and s["mirror"]:
        first.script = REFLECT
    fog = outline_mesh("&fog_&ln&lt&nc&h", volume or tris, y + (s["glow"] if kind == LAVA else 0.0), doc.tex_id("white"))
    name, snia = MK.build(app, [{"meshes": [first, fog]}], s["name"], kind.lower(), sheet_text(kind, s), [],
                          (mid[0], y, mid[1]))
    if source is not None:
        doc.objects[:] = [o for o in doc.objects if o is not source]
    if s["sound"] != QUIET:
        sound_domain(doc, kind, name, s["sound"], lo, hi, y, y - s["depth"])
    doc.mark_geometry_dirty()
    doc.dirty = True
    app.refresh_actor_preview(frame=False, quiet=True)
    mesh = next((a for a in doc.actor_meshes if a.actor == name and a.role == "surface"), None)
    app.set_selection([mesh] if mesh is not None else [snia])
    app.build_inspector()
    app.log("%s made: %s, %.1f deep, %d triangles. Bake the lightmap so it gets the light of the level."
            % (kind, name, s["depth"], len(first.faces)))
    if kind == WATER and s["depth"] < 1.9:
        app.log("  It is shallow, so the player wades. Deeper than about 2 and the player swims.")
    if kind == LAVA:
        app.log("  Touching it kills. No death area is needed.")
    return snia


def flat_tris(o):
    ys = [v[1] for v in o.verts or ()]
    if not ys or not o.faces or len(o.faces) > 4000:
        return None
    span = max(max(v[k] for v in o.verts) - min(v[k] for v in o.verts) for k in (0, 2))
    if max(ys) - min(ys) > max(0.05, span * 0.01):
        return None
    out = [tuple((o.verts[i][0], o.verts[i][2]) for i in f[:3]) for f in o.faces]
    out = [t for t in out if abs(area(list(t))) > 1e-6]
    return (out, sum(ys) / len(ys)) if out else None


class LiquidMixin(object):

    _liquid_win = None

    def liquid_dialog(self, kind=None):
        w = self._liquid_win
        if w is None or not w.winfo_exists():
            w = self._liquid_win = LiquidWindow(self)
        w.lift()
        if kind:
            w.v["kind"].set(kind)
            w.pick()
        return w


class LiquidWindow(tk.Toplevel):

    def __init__(self, app):
        from wr_lgedit import THEME
        super().__init__(app.root)
        self.app = app
        self.title("Water and lava")
        self.configure(bg=THEME["bg_panel"])
        self.transient(app.root)
        self.resizable(False, False)
        f = self.f = ttk.Frame(self)
        f.pack(padx=12, pady=10)
        f.columnconfigure(1, weight=1)
        self.v, self.rows, self.auto, self.seen = {}, {}, "", None
        self.row("kind", "What", WATER, (WATER, LAVA), "readonly")
        self.row("name", "Name", "")
        self.row("on", "I will click on", FLOOR, (FLOOR, EDGE), "readonly")
        self.row("level", "Surface above the bottom", "3")
        self.row("depth", "Depth (empty: down to the floor)", "")
        self.row("wave", "Wave height", "", ())
        self.row("flow", "Flow speed", "0.25")
        self.row("colour", "Colour inside", "", ())
        self.row("see", "How far you see in it", "")
        self.row("glow", "Haze above the surface", "1")
        self.row("balls", "Fireballs at a time", BALLS[0], BALLS)
        self.row("sound", "Sound", QUIET, (), "readonly")
        self.row("skin", "Looks like", "lava", ("lava", "kislota (acid)"), "readonly")
        self.mirror = tk.BooleanVar(value=True)
        self.shine = ttk.Checkbutton(f, text="Reflections", variable=self.mirror)
        self.shine.grid(row=len(self.rows), column=1, sticky="w", padx=(10, 0))
        self.note = ttk.Label(f, text="", foreground=THEME["fg_dim"], wraplength=400, justify="left")
        self.note.grid(row=20, column=0, columnspan=2, sticky="w", pady=(8, 4))
        b = ttk.Frame(f)
        b.grid(row=21, column=0, columnspan=2, sticky="w")
        self.go = ttk.Button(b, text="Draw it", command=self.start)
        self.go.pack(side="left")
        self.end = ttk.Button(b, text="Finish", command=app.outline_finish, state="disabled")
        self.end.pack(side="left", padx=6)
        self.back = ttk.Button(b, text="Last corner back", command=lambda: self.key("BackSpace"), state="disabled")
        self.back.pack(side="left")
        c = ttk.Frame(f)
        c.grid(row=22, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.use = ttk.Button(c, text="Fill the selected flat object", command=self.from_object)
        self.use.pack(side="left")
        self.fill = ttk.Button(b, text="Fill the pool I click in", command=self.one_click)
        self.fill.pack(side="left", padx=6)
        self.change = ttk.Button(c, text="Change the selected one", command=self.apply)
        self.change.pack(side="left", padx=6)
        self.rows["skin"][1].bind("<<ComboboxSelected>>", lambda _e: self.v["colour"].set(
            COLOURS[LAVA][0 if self.v["skin"].get() == "lava" else 2]))
        self.v["on"].trace_add("write", lambda *_a: self.where())
        self.rows["kind"][1].bind("<<ComboboxSelected>>", lambda _e: self.pick())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _e: self.key("Escape") or self.close())
        self.bind("<Return>", lambda _e: self.key("Return") or self.start())
        self.pick()
        self.watch()

    def row(self, key, label, value, choices=None, state="normal"):
        r = len(self.rows)
        var = tk.StringVar(value=value)
        a = ttk.Label(self.f, text=label)
        b = ttk.Entry(self.f, textvariable=var, width=32) if choices is None else ttk.Combobox(
            self.f, textvariable=var, values=choices, width=30, state=state)
        a.grid(row=r, column=0, sticky="w", pady=2)
        b.grid(row=r, column=1, sticky="we", padx=(10, 0), pady=2)
        self.v[key], self.rows[key] = var, (a, b)

    def mine(self):
        st = self.app.stamp
        return st if isinstance(st, DD.Outline) and st.what.get("win") is self else None

    def key(self, tok):
        if self.mine() is None:
            return False
        self.app.outline_key(tok)
        return True

    def close(self):
        self.key("Escape")
        self.app._liquid_win = None
        self.destroy()

    def where(self):
        floor = self.v["on"].get() == FLOOR
        self.rows["level"][0].configure(text="Surface above the bottom" if floor else "Surface below the edge")
        if self.v["level"].get() in ("3", "0.5"):
            self.v["level"].set("3" if floor else "0.5")

    def pick(self):
        kind = self.v["kind"].get()
        if not self.v["name"].get().strip() or self.v["name"].get() == self.auto:
            self.auto = self.app._new_actor_name("Actor_" + kind.lower())
            self.v["name"].set(self.auto)
        for key, table, i in (("wave", WAVES, 1), ("colour", COLOURS, 0)):
            self.rows[key][1].configure(values=table[kind])
            self.v[key].set(table[kind][i])
        bank = self.app.snd_bank()
        got = [n for n in SOUNDS[kind] if n == QUIET or bank.path(n)]
        self.rows["sound"][1].configure(values=got)
        self.v["sound"].set(got[-1] if kind == LAVA else QUIET)
        self.v["see"].set("")
        hide = ("glow", "balls", "skin") if kind == WATER else ("flow",)
        for key, pair in self.rows.items():
            for w in pair:
                w.grid_remove() if key in hide else w.grid()
        self.shine.grid() if kind == WATER else self.shine.grid_remove()
        self.tell(self.mine())

    def tell(self, st):
        if st is None:
            text = ("Deep water is for swimming. " if self.v["kind"].get() == WATER else "Lava kills whoever touches it. ")
            text += "Press Draw it and click the corners of the pool, going round the edge."
        else:
            text = "%d corner%s. Click the first one again, or Finish." % (len(st.pts), "" if len(st.pts) == 1 else "s")
        self.note.configure(text=text)
        self.end.configure(state="normal" if st is not None and len(st.pts) > 2 else "disabled")
        self.back.configure(state="normal" if st is not None and st.pts else "disabled")

    def picked(self):
        e = self.app.connect_source()
        return e if isinstance(e, core.EdSnia) and (e.cls or "").lower() in CLASSES else None

    def watch(self):
        if not self.winfo_exists():
            return
        e = self.picked()
        key = (id(e), id(self.app.selection))
        if key != self.seen:
            self.seen = key
            self.change.configure(state="normal" if e is not None else "disabled")
            o = self.app.selection
            flat = isinstance(o, core.EdObject) and not o.is_domain and bool(o.faces)
            self.use.configure(state="normal" if flat else "disabled")
            if e is not None and self.mine() is None:
                self.load(e)
        self.after(300, self.watch)

    def load(self, e):
        kind = LAVA if e.cls.lower() == "lava" else WATER
        if self.v["kind"].get() != kind:
            self.v["kind"].set(kind)
            self.pick()
        kv = {}
        for n, k in SND.sections(MK.sheet_of(self.app.doc, e)):
            kv.setdefault(n, k)
        w, fog, lava = kv.get("WATER", {}), kv.get("FOG", {}), kv.get("LAVA", {})

        def put(key, value, choices=()):
            text = "%g" % value
            self.v[key].set(next((c for c in choices if abs(number(c) - value) < 1e-6), text))
        put("wave", SND._num(w, "maxamp"), WAVES[kind])
        put("flow", SND._num(w, "scrollvspeedbase"))
        if kind == LAVA:
            put("balls", SND._num(lava, "count", 2.0), BALLS)
        if fog:
            c = rgb(fog.get("color"), (0, 0, 0))
            self.v["colour"].set(next((t for t in COLOURS[kind] if rgb(t, None) == c), "%d, %d, %d" % c))
            put("see", SND._num(fog, "fardist"))

    def settings(self):
        g = lambda k: self.v[k].get()
        kind = g("kind")
        return kind, {"name": g("name").strip() or "Actor_" + kind.lower(), "depth": max(0.0, number(g("depth"))),
                      "wave": max(0.0, number(g("wave"))), "flow": number(g("flow")),
                      "colour": rgb(g("colour"), rgb(COLOURS[kind][0], None)), "see": max(0.0, number(g("see"))),
                      "glow": max(0.0, number(g("glow"))), "balls": number(g("balls")), "sound": g("sound"),
                      "mirror": self.mirror.get(), "skin": g("skin").split(" ")[0]}

    def start(self):
        floor = self.v["on"].get() == FLOOR
        up = number(self.v["level"].get(), 3.0 if floor else 0.5)
        if floor and up <= 0.05:
            self.app.log("The surface has to be above the bottom.")
            return
        self.app.outline_start({"label": self.v["kind"].get(), "height": up if floor else 0.4, "script": "",
                                "name": "", "win": self, "make": self.drawn, "up": up if floor else -up})
        self.tell(self.mine())

    def one_click(self):
        self.v["on"].set(FLOOR)
        if number(self.v["level"].get()) <= 0.05:
            self.app.log("The surface has to be above the bottom.")
            return
        self.app.outline_start({"label": self.v["kind"].get(), "height": 0.4, "script": "", "name": "", "win": self,
                                "click": self.clicked})
        self.note.configure(text="Click the bottom of the pool. The surface spreads until it meets the walls.")

    def clicked(self, p):
        kind, s = self.settings()
        y = p[1] + number(self.v["level"].get(), 3.0)
        got = flood(self.app.doc, (p[0], p[2]), y)
        if got is None:
            self.app.log("The pool is not closed at this height, it would run out. Lower the surface or draw the outline.")
            return []
        fine, rough, cell, spots = got
        if not s["depth"]:
            low = ground_under(self.app.doc, spots, y)
            s["depth"] = round(y - (p[1] if low is None else low) + 0.3, 2)
        out = self.finish(kind, fine, y, s, volume=rough, cell=cell)
        if out:
            self.app.log("  The edge is stepped and goes a little into the walls, like in the game. If it shows behind a "
                         "thin wall, use Add > Cut out a shape on it.")
        return out

    def drawn(self, st):
        got = DD.polygon(st.pts, 0.0)
        if got is None:
            self.app.log("This outline cannot be filled. Take the last corners back and go round the edge.")
            return []
        v, f, _uv = got
        tris = [tuple((v[i][0], v[i][2]) for i in t[:3]) for t in f]
        kind, s = self.settings()
        up = st.what["up"]
        y = sorted(st.ys)[len(st.ys) // 2] + up
        return self.finish(kind, tris, y, s)

    def finish(self, kind, tris, y, s, source=None, volume=None, cell=None):
        snia = make(self.app, kind, tris, y, s, source, volume, cell)
        if snia is None:
            return []
        self.app.stamp = None
        self.app.vp.invalidate_display_lists()
        self.app.vp.request_redraw()
        self.auto = self.app._new_actor_name("Actor_" + kind.lower())
        self.v["name"].set(self.auto)
        self.tell(None)
        return [snia]

    def from_object(self):
        o = self.app.selection
        if not isinstance(o, core.EdObject) or o.is_domain:
            self.app.log("Select a flat object first, for example a plane.")
            return []
        got = flat_tris(o)
        if got is None:
            self.app.log("'%s' is not flat. Use a plane lying where the surface should be, or draw the outline." % o.name)
            return []
        kind, s = self.settings()
        return self.finish(kind, got[0], got[1], s, o)

    def apply(self):
        e = self.picked()
        if e is None:
            self.app.log("Select a water or lava first.")
            return
        app, doc = self.app, self.app.doc
        kind, s = self.settings()
        if kind.lower() != e.cls.lower():
            app.log("'%s' is %s. Draw a new one to get %s." % (e.name, e.cls, kind.lower()))
            return
        text = MK.sheet_of(doc, e)
        app.push_undo("change " + kind.lower())
        rows = [("WATER", "maxAmp", "%g" % s["wave"])]
        if kind == WATER:
            rows.append(("WATER", "scrollVSpeedBase", "%g" % s["flow"]))
        else:
            n, more, secs = ball_keys(s["balls"])
            old = next((k for n0, k in SND.sections(text) if n0 == "LAVA"), {})
            was = SND._num(old, "time", 1.0)
            rows += [("LAVA", "count", n), ("LAVA", "countDisp", more), ("LAVA", "time", "%g" % (
                was if n and 0 < was < 3600 else secs))]
        has = any(n == "FOG" for n, _k in SND.sections(text))
        if has:
            c = "%d, %d, %d" % s["colour"]
            rows += [("FOG", "color", "255, " + c if kind == WATER else c)]
            rows += [("FOG", "farDist", "%g" % s["see"])] if s["see"] else []
            rows += [("FOG", "depth", "%g" % (s["depth"] + (s["glow"] if kind == LAVA else 0)))] if s["depth"] else []
        for sect, k, val in rows:
            text = SND.set_key(text, sect, k, val)
        MK.set_sheet(doc, e, text)
        app.refresh_actor_preview(frame=False, quiet=True)
        app.build_inspector()
        app.log("%s changed.%s" % (e.name, "" if has else " Its colour sits on its fog part, change it there."))
