import math
import tkinter as tk
from tkinter import ttk, messagebox

import wr_lgedit_core as core
import wr_soundsync as SS
from wr_xform import _rotv as spin_vec

try:
    from OpenGL import GL
except Exception:
    GL = None

FRAMES = 60
SIDES = ("left edge", "right edge", "middle", "edge I picked")
WAYS = ("away from me", "towards me")
SOUNDS = ("object_door_open_2", "object_door_close_2")


def _key(e):
    return (type(e).__name__, getattr(e, "actor", ""), getattr(e, "inst_name", ""),
            getattr(e, "node", "") or getattr(e, "name", ""))


def _bounds(meshes):
    vs = [v for m in meshes for v in m.verts]
    return [min(v[k] for v in vs) for k in range(3)], [max(v[k] for v in vs) for k in range(3)]


def _sample(verts):
    n = len(verts)
    return list(range(n)) if n <= 200 else [int(i * (n - 1) / 63.0) for i in range(64)]


def set_spot(app, meshes, point=None, axis=None):
    spots = app.__dict__.setdefault("_turn_spots", {})
    key = tuple(sorted(_key(m) for m in meshes))
    if point is None:
        spots.pop(key, None)
        return None
    first = min(meshes, key=_key)
    ids = _sample(first.verts)
    spots[key] = dict(point=tuple(point), axis=tuple(axis) if axis else None, ids=ids,
                      base=[tuple(first.verts[i]) for i in ids], count=len(first.verts))
    return tuple(point)


def get_spot(app, meshes):
    return (getattr(app, "_turn_spots", None) or {}).get(tuple(sorted(_key(m) for m in meshes))) if meshes else None


def spot_now(app, meshes):
    import wr_kfpose as KP
    st = get_spot(app, meshes)
    if st is None:
        return None
    first = min(meshes, key=_key)
    if len(first.verts) != st["count"]:
        return None
    now = [tuple(first.verts[i]) for i in st["ids"]]
    if now == st["base"]:
        return st["point"], st["axis"]
    if st.get("seen") != now:
        faces = first.faces if len(st["ids"]) == st["count"] else None
        m = KP.fit_affine(st["base"], now, faces)
        st["seen"], st["now"] = now, (st["point"], st["axis"])
        if m is not None:
            p, ax = KP.apply(m, st["point"]), st["axis"]
            if ax:
                q = KP.apply(m, tuple(st["point"][i] + ax[i] for i in range(3)))
                ax = _unit(tuple(q[i] - p[i] for i in range(3)))
            st["now"] = (p, ax)
    return st["now"]


def spot_point(app, meshes):
    got = spot_now(app, meshes)
    return got[0] if got else None


def _unit(v):
    n = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / n for c in v)


def turn_meshes(app):
    if getattr(app, "face_mode", False) or getattr(app, "vert_mode", False):
        return []
    out = []
    for e in app.selected_entities():
        if isinstance(e, (core.EdObject, core.EdActorMesh)):
            if e.verts and not getattr(e, "fx_hidden", False):
                out.append(e)
        elif isinstance(e, core.EdSnia):
            out.extend(a for a in (app.doc.actor_meshes or []) if a.inst_name == e.name and a.verts)
        else:
            return []
    seen = set()
    return [m for m in out if not (id(m) in seen or seen.add(id(m)))]


def posing(app, meshes):
    w = getattr(app, "_pose_window", None)
    if w is None or w.rig is None or len(meshes) != 1 or getattr(meshes[0], "actor", None) != w.rig.name:
        return None
    part = w.cur_part()
    return w if part is not None and part is w.rig.part(w.rig.node_index(meshes[0].node)) else None


def turn_point(app, items, kind):
    if kind not in ("rotate", "scale") or not items:
        return None
    if any(it["kind"] == "verts" and it["ids"] is not None for it in items):
        return None
    meshes = turn_meshes(app)
    if not meshes:
        return None
    if posing(app, meshes) and getattr(app, "motion_pivot", None):
        return tuple(app.motion_pivot)
    return spot_point(app, meshes) if kind == "rotate" else None


def edge_axis(app):
    got = spot_now(app, turn_meshes(app))
    return got[1] if got else None


def world_axis(d):
    return next((k for k in range(3) if abs(d[k]) > 0.99999), None) if d else None


def _box_edges(meshes):
    lo, hi = _bounds(meshes)
    out = set()
    for k in range(3):
        i, j = [n for n in range(3) if n != k]
        for u in (lo[i], hi[i]):
            for v in (lo[j], hi[j]):
                a, b = [0.0] * 3, [0.0] * 3
                a[i] = b[i] = u
                a[j] = b[j] = v
                a[k], b[k] = lo[k], hi[k]
                if hi[k] - lo[k] > 1e-6:
                    out.add((tuple(a), tuple(b)))
    return sorted(out)


def _sharp_edges(m):
    vs, sides = m.verts, {}
    for f in m.faces:
        p = [tuple(round(c, 4) for c in vs[i]) for i in f[:3]]
        u, w = [p[1][i] - p[0][i] for i in range(3)], [p[2][i] - p[0][i] for i in range(3)]
        n = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
        if sum(c * c for c in n) < 1e-16:
            continue
        n = _unit(n)
        for a, b in ((p[0], p[1]), (p[1], p[2]), (p[2], p[0])):
            sides.setdefault((min(a, b), max(a, b)), []).append(n)
    return sorted(e for e, ns in sides.items() if len(ns) < 2 or any(abs(_dot(ns[0], n)) < 0.97 for n in ns[1:]))


def edges(app):
    meshes = turn_meshes(app) if app.edge_axis_on else []
    if not meshes:
        return []
    key = [(id(m), len(m.verts), [tuple(m.verts[i]) for i in _sample(m.verts)]) for m in meshes]
    hit = getattr(app, "_edge_cache", None)
    if hit is None or hit[0] != key:
        got = _sharp_edges(meshes[0]) if len(meshes) == 1 and len(meshes[0].faces) <= 64 else []
        if not got or len(got) > 24:
            got = _box_edges(meshes)
        hit = app._edge_cache = (key, got)
    return hit[1]


def edge_mid(e):
    return tuple((e[0][k] + e[1][k]) * 0.5 for k in range(3))


def picked_edge(app):
    got = spot_now(app, turn_meshes(app))
    if not got or not got[1]:
        return None
    size = max([math.dist(*e) for e in edges(app)] or [1.0])
    for i, e in enumerate(edges(app)):
        if math.dist(edge_mid(e), got[0]) < size * 1e-3 + 1e-4:
            return i
    return None


def pick_edge(app, i):
    meshes = turn_meshes(app)
    es = edges(app)
    if not meshes or not es:
        app.log("Rotate: select an object first.")
        return False
    if i is None:
        set_spot(app, meshes)
        if app.rot_axis not in ("x", "y", "z"):
            app.set_rot_axis("y")
        app.log("Turns around the middle.")
        app.vp.request_redraw()
        return True
    a, b = es[i % len(es)]
    mid = edge_mid((a, b))
    d = _unit(tuple(b[k] - a[k] for k in range(3)))
    set_spot(app, meshes, mid, d)
    k = world_axis(d)
    app.set_rot_axis("xyz"[k] if k is not None else "edge")
    w = posing(app, meshes)
    if w is not None:
        w.pivot_at(meshes[0], mid)
    app.log("Turns around this edge (%.2f, %.2f, %.2f)." % mid)
    app.vp.request_redraw()
    return True


def width_dir(meshes):
    vs = [v for m in meshes for v in m.verts]
    cx = sum(v[0] for v in vs) / len(vs)
    cz = sum(v[2] for v in vs) / len(vs)
    xx = sum((v[0] - cx) ** 2 for v in vs)
    zz = sum((v[2] - cz) ** 2 for v in vs)
    xz = sum((v[0] - cx) * (v[2] - cz) for v in vs)
    a = 0.5 * math.atan2(2.0 * xz, xx - zz)
    q = math.pi * 0.5
    if abs(a - round(a / q) * q) < math.radians(3.0):
        a = round(a / q) * q
    return (math.cos(a), 0.0, math.sin(a))


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def span(meshes, d):
    vals = [_dot(v, d) for m in meshes for v in m.verts]
    return min(vals), max(vals)


def plan(app, meshes, side, way, degrees, double, picked=None):
    eye = app.vp.cam.eye()
    w = width_dir(meshes)
    lo, hi = _bounds(meshes)
    mid = [(lo[k] + hi[k]) * 0.5 for k in range(3)]
    look = (mid[0] - eye[0], 0.0, mid[2] - eye[2])
    n = (-w[2], 0.0, w[0])
    if _dot(n, look) < 0:
        n = tuple(-c for c in n)
    right = (-n[2], 0.0, n[0])
    if way == WAYS[1]:
        n = tuple(-c for c in n)
    a, b = span(meshes, right)
    if double:
        half = (a + b) * 0.5
        groups = [([m for m in meshes if sum(span([m], right)) * 0.5 <= half], SIDES[0]),
                  ([m for m in meshes if sum(span([m], right)) * 0.5 > half], SIDES[1])]
        groups = [g for g in groups if g[0]]
    else:
        groups = [(list(meshes), side)]
    out = []
    for group, edge in groups:
        a, b = span(group, right)
        face = span(group, n)[1]
        if edge == SIDES[3] and picked is not None:
            hinge = (picked[0], lo[1], picked[2])
        else:
            along = {SIDES[0]: a, SIDES[1]: b}.get(edge, (a + b) * 0.5)
            if edge == SIDES[2]:
                face = sum(span(group, n)) * 0.5
            hinge = tuple(right[k] * along + n[k] * face for k in range(3))
            hinge = (hinge[0], lo[1], hinge[2])
        glo, ghi = _bounds(group)
        arm = ((glo[0] + ghi[0]) * 0.5 - hinge[0], 0.0, (glo[2] + ghi[2]) * 0.5 - hinge[2])
        if edge == SIDES[2]:
            arm = tuple(c * (b - a) * 0.5 for c in right)
        sign = 1.0 if arm[2] * n[0] - arm[0] * n[2] >= 0 else -1.0
        out.append(dict(meshes=group, hinge=hinge, degrees=abs(degrees) * sign, arm=arm, top=ghi[1]))
    return out


def _spin(v, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return (v[0] * c + v[2] * s, v[1], v[2] * c - v[0] * s)


def preview_gl(app):
    wings = getattr(app, "hinge_show", None)
    if not wings:
        return
    GL.glDisable(GL.GL_DEPTH_TEST)
    GL.glDisable(GL.GL_TEXTURE_2D)
    for w in wings:
        h, arm = w["hinge"], tuple(c * 2.0 for c in w["arm"])
        GL.glLineWidth(4.0)
        GL.glColor3f(0.2, 0.9, 1.0)
        GL.glBegin(GL.GL_LINES)
        GL.glVertex3f(*h)
        GL.glVertex3f(h[0], w["top"], h[2])
        GL.glEnd()
        GL.glLineWidth(2.0)
        GL.glBegin(GL.GL_LINE_STRIP)
        GL.glVertex3f(*h)
        for i in range(25):
            v = _spin(arm, w["degrees"] * i / 24.0)
            GL.glVertex3f(h[0] + v[0], h[1] + 0.02, h[2] + v[2])
        GL.glVertex3f(*h)
        GL.glEnd()
    GL.glLineWidth(1.0)
    GL.glColor3f(1.0, 1.0, 1.0)
    GL.glEnable(GL.GL_DEPTH_TEST)


def door_script(radius, sounds=True):
    s = "[DOOR]\nnmbLocks = 0\nradOpen = %g\n" % radius
    for name, seq in zip(door_sounds(sounds), ("OPEN", "CLOSE")):
        if name:
            s = SS.set_sound(s, seq, name)
    return s


def door_sounds(sounds):
    if sounds is True:
        return SOUNDS
    return tuple(n if n and n != SS.NONE else "" for n in sounds or ("", ""))


def sound_seconds(app, sounds):
    got = [SS.length_of(app.snd_bank(), n) for n in door_sounds(sounds) if n]
    return max([t for t in got if t] or [0.0])


def build_door(app, wings, name, seconds, radius, sounds=True):
    import wr_kfpose as KP
    import wr_kfpose_ui as UI
    doc = app.doc
    meshes = [m for w in wings for m in w["meshes"]]
    lo, hi = _bounds(meshes)
    at = ((lo[0] + hi[0]) * 0.5, lo[1], (lo[2] + hi[2]) * 0.5)
    used = set()
    for m in meshes[1:]:
        stem, i = m.name, 1
        while m.name in used or m.name == name:
            i += 1
            m.name = "%s_%d" % (stem, i)
        used.add(m.name)
    first = meshes[0]
    local = {id(m): [tuple(v[k] - at[k] for k in range(3)) for v in m.verts] for m in meshes}
    first.origin = at
    ms = max(0.1, float(seconds)) * 1000.0
    name, snia = core.object_to_lpta(
        doc, first, name=name, cls="door", parts=meshes[1:], script=door_script(radius, sounds),
        sequences=[("OPEN", 0, FRAMES, ms), ("CLOSE", FRAMES, 0, ms)])
    cls, buf, where, origin = KP.template_sources(doc)[name]
    rig = KP.Rig(name, "door", buf, where, origin)
    cut = first.name.find("&")
    nodes = {id(m): m.name for m in meshes[1:]}
    nodes[id(first)] = name if cut < 0 else first.name if cut == 0 else name + first.name[cut:]
    verts = {}
    for w in wings:
        for m in w["meshes"]:
            ni = rig.node_index(nodes[id(m)])
            p = rig.part(ni)
            p.local_verts = verts[ni] = local[id(m)]
            p.pivot_mode = "custom"
            p.pivot_custom = tuple(w["hinge"][k] - at[k] for k in range(3))
            p.mode = "ease at keys"
            p.set_key(0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (1.0, 1.0, 1.0))
            p.set_key(FRAMES, (0.0, 0.0, 0.0), (w["degrees"], 0.0, 0.0), (1.0, 1.0, 1.0))
    UI.commit_rig(app, rig, verts)
    KP.write_sidecar(doc, {name: rig})
    return name, snia


class HingeMixin(object):

    hinge_show = None
    edge_axis_on = False
    _door_win = None

    def hinge_meshes(self):
        out = []
        for e in self.selected_entities():
            if isinstance(e, (core.EdObject, core.EdActorMesh)) and e.verts and not getattr(e, "is_domain", False):
                out.append(e)
        return out

    def toggle_edge_axis(self):
        self.edge_axis_on = bool(self.edge_axis_var.get())
        if self.edge_axis_on:
            self.set_tool("rotate")
            self.log("Pick edge: click a dot on the object, that edge is what it turns around.")
        else:
            self._turn_spots = {}
            if self.rot_axis not in ("x", "y", "z"):
                self.set_rot_axis("y")
            self.log("Pick edge off: things turn around their middle.")
        try:
            self._save_cfg_value("edge_axis_on", self.edge_axis_on)
        except Exception:
            pass
        self.vp.request_redraw()

    def door_dialog(self):
        from wr_lgedit import THEME, _clean_stem
        meshes = [m for m in self.hinge_meshes() if isinstance(m, core.EdObject)]
        if not meshes:
            messagebox.showinfo("Swinging door", "Select the door first: one object, or the two wings of a double "
                                                 "door.\n\nFor a door that is already an actor use F9.")
            return
        if self._door_win is not None:
            try:
                self._door_win.destroy()
            except tk.TclError:
                pass
        picked = spot_point(self, meshes)
        w = self._door_win = tk.Toplevel(self.root)
        w.title("Make a swinging door")
        w.configure(bg=THEME["bg_panel"])
        w.transient(self.root)
        w.resizable(False, False)
        f = ttk.Frame(w)
        f.pack(padx=12, pady=10)
        two = len(meshes) > 1
        if two:
            d = width_dir(meshes)
            spans = sorted(span([m], d) for m in meshes)
            sizes = [b - a for a, b in spans]
            two = len(meshes) == 2 and spans[1][0] >= spans[0][1] - 0.25 * min(sizes) and min(sizes) > 0.5 * max(sizes)
        name = tk.StringVar(value=self._new_actor_name("Actor_door"))
        wings = tk.StringVar(value="two wings" if two else "one wing")
        side = tk.StringVar(value=SIDES[3] if picked else SIDES[0])
        way = tk.StringVar(value=WAYS[0])
        deg = tk.StringVar(value="90")
        secs = tk.StringVar(value="1.9")
        rad = tk.StringVar(value="10")
        files = SS.names_for(self.snd_bank())
        snd = [tk.StringVar(value=n if not files or self.snd_bank().path(n) else SS.NONE) for n in SOUNDS]
        fit = tk.BooleanVar(value=bool(sound_seconds(self, SOUNDS)))
        rows = [("Name", name, None)]
        if len(meshes) > 1:
            rows.append(("Door has", wings, ("one wing", "two wings")))
        rows += [("Hinge on the (as you see it now)", side, SIDES if picked else SIDES[:3]),
                 ("Opens", way, WAYS), ("Opens by (degrees)", deg, None), ("Takes (seconds)", secs, None),
                 ("Opens when you are this close", rad, None),
                 ("Opening sound", snd[0], [SS.NONE] + files), ("Closing sound", snd[1], [SS.NONE] + files)]
        boxes = {}
        for r, (label, var, choice) in enumerate(rows):
            ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", pady=2)
            e = (ttk.Combobox(f, textvariable=var, values=choice, width=25,
                              state="normal" if var in snd else "readonly") if choice
                 else ttk.Entry(f, textvariable=var, width=27))
            e.grid(row=r, column=1, sticky="we", padx=(10, 0), pady=2)
            boxes[label] = e
        ttk.Checkbutton(f, text="Take as long as the sounds", variable=fit).grid(row=len(rows), column=1, sticky="w",
                                                                                padx=(10, 0))
        note = ttk.Label(f, text="The blue line in the view is the hinge, the arc is how it swings.",
                         foreground=THEME["fg_dim"])
        note.grid(row=len(rows) + 1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        start = tuple(self.vp.cam.eye())

        def num(var, default):
            try:
                return float(var.get().replace(",", "."))
            except ValueError:
                return default

        def show(*_a):
            eye = self.vp.cam.eye
            try:
                self.vp.cam.eye = lambda: start
                self.hinge_show = plan(self, meshes, side.get(), way.get(), num(deg, 90.0),
                                       wings.get() == "two wings" and len(meshes) > 1, picked)
            finally:
                del self.vp.cam.eye
            self.vp.request_redraw()

        def time_it(*_a):
            t = sound_seconds(self, [v.get() for v in snd]) if fit.get() else 0.0
            if t:
                secs.set("%.3f" % (math.ceil(t * 1000.0 - 1e-6) / 1000.0))
            boxes["Takes (seconds)"].config(state="disabled" if t else "normal")

        def close():
            self.hinge_show = None
            self._door_win = None
            w.destroy()
            self.vp.request_redraw()

        def make():
            show()
            got = self.hinge_show
            if any(not any(m is o for o in self.doc.objects) for m in meshes):
                self.log("Swinging door: the selected object is gone.")
                close()
                return
            close()
            self.make_door(got, name.get().strip() or "Actor_door", num(secs, 1.9), num(rad, 10.0),
                           [v.get().strip() for v in snd])

        for var in (side, way, deg, wings):
            var.trace_add("write", show)
        for var in snd + [fit]:
            var.trace_add("write", time_it)
        b = ttk.Frame(f)
        b.grid(row=len(rows) + 2, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(b, text="Make door", command=make).pack(side="left", padx=(0, 6))
        ttk.Button(b, text="Cancel", command=close).pack(side="left")
        w.protocol("WM_DELETE_WINDOW", close)
        w.bind("<Escape>", lambda _e: close())
        w.bind("<Return>", lambda _e: make())
        w.door_vars = dict(side=side, way=way, deg=deg, secs=secs, rad=rad, wings=wings, name=name, make=make, snd=snd, fit=fit)
        show()
        time_it()

    def make_door(self, wings, name, seconds=1.9, radius=10.0, sounds=True):
        self.push_undo("make door")
        name, snia = build_door(self, wings, name, seconds, radius, sounds)
        self.doc.mark_geometry_dirty()
        self.doc.dirty = True
        self.refresh_actor_preview(frame=False, quiet=True)
        mesh = next((a for a in self.doc.actor_meshes if a.actor == name), None)
        self.set_selection([mesh] if mesh is not None else [snia])
        self.build_inspector()
        self.log("Door %s: opens by %g degrees in %g s when the player is within %g. F9 shows and changes the swing."
                 % (name, abs(wings[0]["degrees"]), seconds, radius))
        return name