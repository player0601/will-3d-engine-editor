import math
import tkinter as tk
from tkinter import ttk

import numpy as np

import wr_domdraw as DD
import wr_lgedit_core as core
import wr_maker as MK
import wr_meshedit as ME
import wr_meshops as MO
import wr_meshops2 as M2
import wr_pools as PO
import wr_vertmode as VM

HOLE, KEEP, LINES = "cut a hole", "keep only what is inside", "only cut the lines"
WAYS = (HOLE, KEEP, LINES)


def clip(ring, a, b, want_in):
    dx, dz = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dz)
    out = []
    side = [((p[1] - a[1]) * dx - (p[0] - a[0]) * dz) / n * (1.0 if want_in else -1.0) for p in ring]
    side = [0.0 if abs(s) < 1e-5 else s for s in side]
    for i, p in enumerate(ring):
        j = (i + 1) % len(ring)
        s, t = side[i], side[j]
        if s >= 0:
            out.append(p)
        if s * t < 0:
            k = s / (s - t)
            out.append(tuple(x + (y - x) * k for x, y in zip(p, ring[j])))
    return out


def solid(ring):
    if len(ring) < 3:
        return False
    a = 0.0
    for i in range(1, len(ring) - 1):
        p, q, r = ring[0], ring[i], ring[i + 1]
        a += (q[2] - p[2]) * (r[3] - p[3]) - (q[3] - p[3]) * (r[2] - p[2])
    return abs(a) > 1e-8


def split(tri, ears):
    rest, got = [tri], []
    for e in ears:
        left = []
        for r in rest:
            p, outs = r, []
            for k in range(3):
                a, b = e[k], e[(k + 1) % 3]
                q = clip(p, a, b, False)
                if solid(q):
                    outs.append(q)
                p = clip(p, a, b, True)
                if not solid(p):
                    p = None
                    break
            if p is None:
                left.append(r)
            else:
                got.append(p)
                left += outs
        rest = left
    return got, rest


def fan(ring, pts):
    def big(t):
        return MO.size(MO.cross(MO.sub(pts[t[1]], pts[t[0]]), MO.sub(pts[t[2]], pts[t[0]])))
    best = None
    for s in range(len(ring)):
        turn = ring[s:] + ring[:s]
        f = [(turn[0], turn[k], turn[k + 1]) for k in range(1, len(turn) - 1)]
        low = min(big(t) for t in f)
        if best is None or low > best[0]:
            best = (low, f)
    return best


def stitch(o, lists, ids):
    ids = sorted(set(ids))
    if not ids:
        return {}
    V = np.array([v[:3] for v in o.verts], dtype=float)
    F = np.array([f[:3] for f in o.faces])
    on = {}
    for k in range(3):
        A, B = V[F[:, k]], V[F[:, (k + 1) % 3]]
        D = B - A
        L = np.maximum((D * D).sum(axis=1), 1e-12)
        R = np.sqrt(L)
        for i in ids:
            q = V[i] - A
            t = (q * D).sum(axis=1) / L
            off = np.linalg.norm(q - D * t[:, None], axis=1)
            for fi in np.flatnonzero((off < 2e-3) & (t * R > 1.5e-3) & ((1 - t) * R > 1.5e-3)):
                on.setdefault(int(fi), {}).setdefault(k, []).append((float(t[fi]), i))
    kids = {}
    for fi, by in on.items():
        f = o.faces[fi][:3]
        uv, lm = MO.corner_uvs(o, fi, lists)
        ring = []
        for k in range(3):
            ring.append(f[k])
            last = V[f[k]]
            for _t, i in sorted(by.get(k, ())):
                if math.dist(V[i], last) > 1.5e-3:
                    ring.append(i)
                    last = V[i]
        low, tris = fan(ring, o.verts)
        if low < 1e-6:
            m = MO.new_vert(o, tuple(sum(o.verts[i][k] for i in ring) / len(ring) for k in range(3)))
            tris = [(m, a, b) for a, b in zip(ring, ring[1:] + ring[:1])]
        c = [o.verts[i] for i in f]
        at = fi
        for t in tris:
            w = [MO.weights(c[0], c[1], c[2], o.verts[i]) for i in t]
            k = MO.put_face(o, lists, t, fi, [MO.mix(uv, x) for x in w], [MO.mix(lm, x) for x in w] if lm else None, at)
            kids.setdefault(fi, set()).add(k)
            at = None
    return kids


def drop_faces(o, drop, keep):
    left = [i for i in range(len(o.faces)) if i not in drop]
    where = {f: k for k, f in enumerate(left)}
    ME.delete_faces_generic(o, drop)
    return set(where[f] for f in keep if f in where)


def cut_shape(o, pts, way=HOLE, whole=False, floors=False, heights=None, dig=0.0, merge=True):
    got = DD.polygon(pts, 0.0)
    if got is None:
        return "This outline cannot be filled."
    v, f, _u = got
    ring2 = [(p[0], p[2]) for p in v]
    ears = []
    for t in f:
        e = [ring2[i] for i in t[:3]]
        ears.append(e if PO.area(e) > 0 else [e[0], e[2], e[1]])
    lo = [min(p[k] for p in ring2) for k in (0, 1)]
    hi = [max(p[k] for p in ring2) for k in (0, 1)]
    lists = MO.open_up(o)
    was = set(frozenset((M2.spot(o.verts[a]), M2.spot(o.verts[b]))) for a, b, _f in VM.open_edges(o)) if dig else set()
    count = len(o.faces)
    drop, frag, new, where = set(), set(), set(), {}
    hit = False
    for fi in range(count):
        ids = o.faces[fi][:3]
        c = [o.verts[i] for i in ids]
        if floors and ME.face_normal(o, fi)[1] < 0.3:
            continue
        if heights and (min(p[1] for p in c) > heights[1] or max(p[1] for p in c) < heights[0]):
            continue
        away = any(max(p[k] for p in c) < lo[j] - 1e-6 or min(p[k] for p in c) > hi[j] + 1e-6 for j, k in ((0, 0), (1, 2)))
        if whole:
            m = (sum(p[0] for p in c) / 3.0, sum(p[2] for p in c) / 3.0)
            inn = not away and M2.inside(m, ring2)
            hit = hit or inn
            if (way == HOLE and inn) or (way == KEEP and not inn):
                drop.add(fi)
            continue
        tri = [(c[0][0], c[0][2], 0.0, 0.0), (c[1][0], c[1][2], 1.0, 0.0), (c[2][0], c[2][2], 0.0, 1.0)]
        inn, out = ([], [tri]) if away else split(tri, ears)
        if not inn:
            if way == KEEP:
                drop.add(fi)
            continue
        hit = True
        if not out:
            if way == HOLE:
                drop.add(fi)
            continue
        parts = out if way == HOLE else inn if way == KEEP else inn + out
        uv, lm = MO.corner_uvs(o, fi, lists)
        for k in range(3):
            where.setdefault(M2.spot(c[k]), ids[k])
        at = fi
        for r in parts:
            ring, w = [], {}
            for q in r:
                x = (1.0 - q[2] - q[3], q[2], q[3])
                p = tuple(c[0][k] * x[0] + c[1][k] * x[1] + c[2][k] * x[2] for k in range(3))
                s = M2.spot(p)
                if s not in where:
                    where[s] = MO.new_vert(o, p)
                    new.add(where[s])
                i = where[s]
                if i not in w:
                    ring.append(i)
                    w[i] = x
            if len(ring) < 3:
                continue
            for t in fan(ring, o.verts)[1]:
                k = MO.put_face(o, lists, t, fi, [MO.mix(uv, w[i]) for i in t], [MO.mix(lm, w[i]) for i in t] if lm else None,
                                at)
                frag.add(k)
                at = None
        if at is not None:
            drop.add(fi)
    if not hit:
        return "The outline does not lie over it."
    if len(drop) >= len(o.faces):
        return "Nothing would be left."
    for fi, more in stitch(o, lists, new).items():
        if fi in frag:
            frag |= more
        if fi in drop:
            drop |= more
    frag = drop_faces(o, drop, frag - drop)
    if merge and way != LINES and frag:
        M2.merge_flat(o, frag)
        lists = MO.open_up(o)
    if dig and way == HOLE:
        dig_down(o, lists, ring2, was, dig)
    VM.drop_unused(o)
    ME.compact_uvs(o)
    o.edited = True
    return len(o.faces)


def near_line(p, ring):
    return any(DD.on_line(p, ring[i - 1], ring[i]) for i in range(len(ring)))


def dig_down(o, lists, ring2, was, deep):
    edges = []
    for a, b, fi in VM.open_edges(o):
        p, q = o.verts[a], o.verts[b]
        if frozenset((M2.spot(p), M2.spot(q))) in was:
            continue
        m = ((p[0] + q[0]) / 2, (p[2] + q[2]) / 2)
        if all(near_line(x, ring2) for x in ((p[0], p[2]), (q[0], q[2]), m)):
            edges.append((a, b, fi))
    if not edges:
        return
    src = edges[0][2]
    y = min(o.verts[i][1] for a, b, _f in edges for i in (a, b)) - deep
    scale = ME.uv_scale_estimate(o, set(f for _a, _b, f in edges))
    low, made = {}, set()
    for a, b, fi in edges:
        for i in (a, b):
            s = M2.spot(o.verts[i])
            k = (s[0], s[2])
            if k not in low:
                low[k] = MO.new_vert(o, (o.verts[i][0], y, o.verts[i][2]))
        la, lb = (low[M2.spot(o.verts[i])[0], M2.spot(o.verts[i])[2]] for i in (a, b))
        made.add(MO.put_face(o, lists, (b, a, la), fi))
        made.add(MO.put_face(o, lists, (b, la, lb), fi))
    got = DD.polygon(ring2, y)
    ids = [MO.new_vert(o, p) for p in got[0]]
    for t in got[1]:
        t = [ids[i] for i in t[:3]]
        p, q, r = (o.verts[i] for i in t)
        if MO.cross(MO.sub(q, p), MO.sub(r, p))[1] < 0:
            t = [t[0], t[2], t[1]]
        made.add(MO.put_face(o, lists, tuple(t), src))
    for fi, more in stitch(o, lists, low.values()).items():
        if fi in made:
            made |= more
    if "lm_face_uvs" in lists:
        for fi in made:
            o.lm_face_uvs[fi] = (0, 0, 0)
    ME.reproject_faces(o, made, scale)


def cut_liquid(app, snia, pts, way, whole):
    doc = app.doc
    model, sheet, name, at = snia.tpl or snia.name, MK.sheet_of(doc, snia), snia.name, tuple(snia.pos)
    ams = [a for a in doc.actor_meshes_for(snia) if a.verts and a.faces and a.role in ("surface", "fog")]
    objs = []
    for a in sorted(ams, key=lambda a: a.role != "surface"):
        o = core.EdObject(a.node, [tuple(v) for v in a.verts], [tuple(f) for f in a.faces],
                          uv_points=list(a.uv_points or [(0.0, 0.0)] * len(a.verts)), tex_id=a.global_tex_id or 0,
                          script=a.node_script or "")
        o.face_uvs, o.face_tex_ids = list(a.face_uvs or []), list(a.face_tex_ids or [])
        o.global_tex_id = a.global_tex_id
        core.copy_lightmap(a, o)
        r = cut_shape(o, pts, way, whole and a.role == "surface", merge=a.role == "fog")
        if isinstance(r, str):
            if a.role == "surface":
                return r
            if way == KEEP or r.startswith("Nothing"):
                continue
        objs.append(o)
    if not objs:
        return "It has no surface."
    core.remove_actors(doc, [snia])
    new, made = MK.build(app, [{"meshes": objs}], model, snia.cls, sheet, [], at)
    if not any(s is not made and s.name == name for s in doc.snias):
        made.name = name
    app.refresh_actor_preview(frame=False, quiet=True)
    return made


class CutMixin(object):

    _cut_win = None

    def cut_dialog(self):
        w = self._cut_win
        if w is None or not w.winfo_exists():
            w = self._cut_win = CutWindow(self)
        w.lift()
        return w


class CutWindow(tk.Toplevel):

    row = PO.LiquidWindow.row
    mine = PO.LiquidWindow.mine
    key = PO.LiquidWindow.key

    def __init__(self, app):
        from wr_lgedit import THEME
        super().__init__(app.root)
        self.app = app
        self.title("Cut out a shape")
        self.configure(bg=THEME["bg_panel"])
        self.transient(app.root)
        self.resizable(False, False)
        f = self.f = ttk.Frame(self)
        f.pack(padx=12, pady=10)
        f.columnconfigure(1, weight=1)
        self.v, self.rows = {}, {}
        self.row("way", "What to do", HOLE, WAYS, "readonly")
        self.row("dig", "Dig a pit this deep (0: only the hole)", "0")
        self.row("near", "Reach up and down (empty: all)", "2")
        self.whole = tk.BooleanVar(value=False)
        self.floors = tk.BooleanVar(value=True)
        ttk.Checkbutton(f, text="Whole faces only, leaves a stepped edge", variable=self.whole).grid(
            row=5, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(f, text="Meshes: only faces that look up", variable=self.floors).grid(
            row=6, column=0, columnspan=2, sticky="w")
        self.note = ttk.Label(f, text="", foreground=THEME["fg_dim"], wraplength=400, justify="left")
        self.note.grid(row=20, column=0, columnspan=2, sticky="w", pady=(8, 4))
        b = ttk.Frame(f)
        b.grid(row=21, column=0, columnspan=2, sticky="w")
        self.go = ttk.Button(b, text="Draw the shape", command=self.start)
        self.go.pack(side="left")
        self.end = ttk.Button(b, text="Finish", command=app.outline_finish, state="disabled")
        self.end.pack(side="left", padx=6)
        self.back = ttk.Button(b, text="Last corner back", command=lambda: self.key("BackSpace"), state="disabled")
        self.back.pack(side="left")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _e: self.key("Escape") or self.close())
        self.bind("<Return>", lambda _e: self.key("Return") or self.start())
        self.picked, self.last = [], None
        self.tell(None)
        self.watch()

    def close(self):
        self.key("Escape")
        self.app._cut_win = None
        self.destroy()

    def targets(self):
        out = []
        for e in self.app.selected_entities():
            if isinstance(e, core.EdActorMesh):
                e = next(iter(self.app.actor_snias(e) or []), None)
            if isinstance(e, core.EdSnia) and (e.cls or "").lower() not in PO.CLASSES:
                continue
            if isinstance(e, (core.EdObject, core.EdSnia)) and not any(e is x for x in out):
                out.append(e)
        return out

    def watch(self):
        if not self.winfo_exists():
            return
        if self.mine() is None:
            now = tuple(id(e) for e in self.targets())
            if now != self.last:
                self.last = now
                self.tell(None)
        self.after(300, self.watch)

    def tell(self, st):
        if st is None:
            got = self.targets()
            text = "Cuts: %s\nThen click the corners, going round the edge." % ", ".join(e.name for e in got[:4]) if got else \
                "Select meshes, domains, water or lava first."
            self.go.configure(state="normal" if got else "disabled")
        else:
            text = "%d corner%s. Click the first one again, or Finish." % (len(st.pts), "" if len(st.pts) == 1 else "s")
        self.note.configure(text=text)
        self.end.configure(state="normal" if st is not None and len(st.pts) > 2 else "disabled")
        self.back.configure(state="normal" if st is not None and st.pts else "disabled")

    def start(self):
        self.picked = self.targets()
        if not self.picked:
            self.app.log("Select what to cut first: meshes, domains, water or lava.")
            return
        self.app.outline_start({"label": "Cut", "height": 0.4, "script": "", "name": "", "win": self, "make": self.drawn})
        self.tell(self.mine())

    def drawn(self, st):
        app, doc = self.app, self.app.doc
        way, whole = self.v["way"].get(), self.whole.get()
        dig = max(0.0, PO.number(self.v["dig"].get()))
        near = self.v["near"].get().strip()
        heights = (min(st.ys) - PO.number(near, 2.0), max(st.ys) + PO.number(near, 2.0)) if near else None
        app.push_undo("cut out a shape")
        done, said = [], []
        for e in self.picked:
            if isinstance(e, core.EdSnia):
                r = cut_liquid(app, e, st.pts, way, whole)
                if not isinstance(r, str):
                    done.append(next((a for a in doc.actor_meshes if a.inst_name == r.name and a.role == "surface"), r))
            elif not any(e is o for o in doc.objects):
                continue
            else:
                saved = MO.keep(e)
                r = cut_shape(e, st.pts, way, whole) if e.is_domain else cut_shape(
                    e, st.pts, way, whole, self.floors.get(), heights, 0.0 if whole else dig)
                if isinstance(r, str):
                    MO.put_back(e, saved)
                else:
                    done.append(e)
            if isinstance(r, str):
                said.append("%s: %s" % (e.name, r))
        app.stamp = None
        for s in said:
            app.log(s)
        if not done:
            app._undo.pop()
            app.vp.request_redraw()
        else:
            doc.mark_geometry_dirty()
            app._after_geometry_change("Cut %s." % ", ".join(e.name if not isinstance(e, core.EdActorMesh) else e.inst_name
                                                            for e in done), select=done)
        self.last = None
        self.tell(None)
        return done
