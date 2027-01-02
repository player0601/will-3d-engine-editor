import math

import wr_lgedit_core as core
import wr_meshedit as ME
import wr_xform as X
import wr_editmode as EM

VERT_KEYS_HELP = (
    "VERTEX MODE (Shift+V on a selected mesh, Tab or Shift+V to leave)\n"
    "  click vertex          select it        Shift/Ctrl+click  add / remove\n"
    "  Alt+click             connected piece  Ctrl+drag         box select\n"
    "  click another mesh    edit that one    click empty space select none\n"
    "  A / Alt+A             all / none       Ctrl+I            invert\n"
    "  L                     linked           Ctrl+= / Ctrl+-   grow / shrink\n"
    "  G / R / S             grab / rotate / scale   then X Y Z to lock an axis,\n"
    "                        Shift = fine, Ctrl = snap, click or Enter = OK,\n"
    "                        right click or Esc = cancel\n"
    "  E                     extrude the open edges between the picked vertices\n"
    "  F                     make a face from 3 or more picked vertices\n"
    "  K                     cut the edges between them in half (adds vertices)\n"
    "  M                     merge into one   X / Delete        delete\n"
    "  Shift+D               duplicate        P                 separate to new object\n"
    "  O                     soft move on / off (neighbours follow, for terrain)\n"
    "  Ctrl+B / Ctrl+R       bevel / loop cut  Alt+L             whole edge loop\n"
    "  Ctrl+E                all mesh tools (plane cut, bend, mirror, pipes, ...)\n"
    "  Shift+F               face mode, keeping the selection\n"
    "  W A S D fly with the right mouse button held while in vertex mode")


def canon(o, tol=0.001):
    seen, out = {}, []
    for i, v in enumerate(o.verts):
        out.append(seen.setdefault(tuple(int(round(c / tol)) for c in v[:3]), i))
    return out


def stacked(o, ids, tol=0.001):
    want = [o.verts[i] for i in ids if 0 <= i < len(o.verts)]
    if not want:
        return set()
    if len(want) == 1:
        a = want[0]
        return set(i for i, v in enumerate(o.verts)
                   if abs(v[0] - a[0]) <= tol and abs(v[1] - a[1]) <= tol and abs(v[2] - a[2]) <= tol)
    c = canon(o, tol)
    keys = set(c[i] for i in ids if 0 <= i < len(c))
    return set(i for i, k in enumerate(c) if k in keys)


def faces_inside(o, ids):
    ids = set(ids)
    return set(fi for fi, f in enumerate(o.faces) if f[0] in ids and f[1] in ids and f[2] in ids)


def faces_touching(o, ids):
    ids = set(ids)
    return set(fi for fi, f in enumerate(o.faces) if f[0] in ids or f[1] in ids or f[2] in ids)


def mesh_edges(o):
    out = set()
    for f in o.faces:
        for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
            out.add((a, b) if a < b else (b, a))
    return out


def open_edges(o, ids=None):
    c = canon(o)
    count = {}
    for f in o.faces:
        for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
            k = tuple(sorted((c[a], c[b])))
            count[k] = count.get(k, 0) + 1
    out = []
    for fi, f in enumerate(o.faces):
        for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
            if ids is not None and not (a in ids and b in ids):
                continue
            if count[tuple(sorted((c[a], c[b])))] == 1:
                out.append((a, b, fi))
    return out


def extrude_edges(o, ids):
    edges = open_edges(o, set(ids))
    if not edges:
        return None
    ME._detach(o)
    lists = ME._face_count_lists(o)
    c = canon(o)
    new = {}
    walls = set()

    def nv(i):
        k = c[i]
        if k not in new:
            new[k] = len(o.verts)
            o.verts.append(tuple(o.verts[i]))
        return new[k]
    for a, b, fi in edges:
        na, nb = nv(a), nv(b)
        walls.add(ME._append_face(o, (b, a, na), fi, lists))
        walls.add(ME._append_face(o, (b, na, nb), fi, lists))
    o.edited = True
    return dict(moving=set(new.values()), walls=walls, src=set(e[2] for e in edges))


def ring_order(pts):
    import numpy as np
    p = np.array(pts, dtype=float)
    q = p - p.mean(0)
    _u, _s, vt = np.linalg.svd(q)
    return list(np.argsort(np.arctan2(q @ vt[1], q @ vt[0])))


def _cross3(a, b, d):
    u = [b[i] - a[i] for i in range(3)]
    v = [d[i] - a[i] for i in range(3)]
    return (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])


def _triangles(o, order):
    pts = [o.verts[i] for i in order]
    n = len(order)
    cen = tuple(sum(p[k] for p in pts) / n for k in range(3))
    axis = [0.0, 0.0, 0.0]
    for k in range(n):
        c = _cross3(cen, pts[k], pts[(k + 1) % n])
        axis = [axis[i] + c[i] for i in range(3)]
    size = math.sqrt(sum(c * c for c in axis))
    if size < 1e-9:
        return []
    axis = [c / size for c in axis]

    def area(a, b, d):
        return sum(x * y for x, y in zip(_cross3(a, b, d), axis))
    best = None
    for s in range(n):
        seq = [(s + k) % n for k in range(n)]
        low = min(area(pts[seq[0]], pts[seq[k]], pts[seq[k + 1]]) for k in range(1, n - 1))
        if best is None or low > best[0] + 1e-9:
            best = (low, seq)
    if best[0] > size * 1e-5:
        q = best[1]
        return [(order[q[0]], order[q[k]], order[q[k + 1]]) for k in range(1, n - 1)]
    mid = len(o.verts)
    o.verts.append(cen)
    return [(mid, order[k], order[(k + 1) % n]) for k in range(n)]


def fill_face(o, ids, eye=None):
    c = canon(o)
    uniq = sorted(set(c[i] for i in ids if 0 <= i < len(c)))
    if len(uniq) < 3:
        return "Pick at least 3 vertices for a face."
    if not o.faces:
        return "This object has no faces to take the texture from."
    if len(uniq) > 64:
        return "That is a lot of vertices for one face: pick 64 or fewer."
    pts = [o.verts[i] for i in uniq]
    order = [uniq[k] for k in ring_order(pts)] if len(uniq) > 3 else uniq
    have = set()
    for f in o.faces:
        for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
            have.add((c[a], c[b]))
    loop = list(zip(order, order[1:] + order[:1]))
    vote = sum(1 for a, b in loop if (b, a) in have) - sum(1 for a, b in loop if (a, b) in have)
    want = set(uniq)
    src = max(range(len(o.faces)), key=lambda fi: sum(1 for v in o.faces[fi][:3] if c[v] in want))
    ME._detach(o)
    lists = ME._face_count_lists(o)
    made = []
    for tri in _triangles(o, order):
        made.append(ME._append_face(o, tri, src, lists))
    if not made:
        return "Those vertices are all on one line."
    flip = vote < 0
    if vote == 0 and eye is not None:
        n = ME.region_normal(o, made)
        cen = [sum(p[i] for p in pts) / len(pts) for i in range(3)]
        flip = sum(n[i] * (eye[i] - cen[i]) for i in range(3)) < 0
    if flip:
        ME.flip_faces(o, made)
    ME.reproject_faces(o, made, ME.uv_scale_estimate(o, {src}))
    o.edited = True
    return set(made)


def cut_edges(o, edges):
    ME._detach(o)
    lists = ME._face_count_lists(o)
    if o.lm_uv_points:
        o.lm_uv_points = list(o.lm_uv_points)
    new = set()

    def mid(pool, a, b):
        pa = pool[a] if 0 <= a < len(pool) else (0.0, 0.0)
        pb = pool[b] if 0 <= b < len(pool) else (0.0, 0.0)
        pool.append(((pa[0] + pb[0]) * 0.5, (pa[1] + pb[1]) * 0.5))
        return len(pool) - 1
    by = {}
    for fi, f in enumerate(o.faces):
        for v in f[:3]:
            by.setdefault(v, set()).add(fi)
    if not isinstance(o.uv_points, list):
        o.uv_points = list(o.uv_points or [])
    for a, b in edges:
        m = len(o.verts)
        va, vb = o.verts[a], o.verts[b]
        o.verts.append(tuple((va[i] + vb[i]) * 0.5 for i in range(3)))
        new.add(m)
        by[m] = set()
        for fi in sorted(by.get(a, set()) & by.get(b, set())):
            f = o.faces[fi]
            tri = list(f[:3])
            k = next(j for j in range(3) if {tri[j], tri[(j + 1) % 3]} == {a, b})
            q = (k + 1) % 3
            uv = list(ME.face_uv_indices(o, fi))
            um = mid(o.uv_points, uv[k], uv[q])
            t1, t2, u1, u2 = list(tri), list(tri), list(uv), list(uv)
            t1[q] = t2[k] = m
            u1[q] = u2[k] = um
            lm = None
            if "lm_face_uvs" in lists and o.lm_face_uvs[fi] is not None:
                l0 = list(o.lm_face_uvs[fi])
                lu = mid(o.lm_uv_points, l0[k], l0[q])
                l1, l2 = list(l0), list(l0)
                l1[q] = l2[k] = lu
                lm = (tuple(l1), tuple(l2))
            o.faces[fi] = tuple(t1) + tuple(u1)
            if "face_uvs" in lists:
                o.face_uvs[fi] = tuple(u1)
            nf = ME._append_face(o, t2, fi, lists, tuple(u2))
            if lm:
                o.lm_face_uvs[fi], o.lm_face_uvs[nf] = lm
            by[tri[q]].discard(fi)
            for v in t2:
                by[v].add(nf)
            by[m].add(fi)
    o.edited = True
    return new


def _edge_faces(o):
    out = {}
    for fi, f in enumerate(o.faces):
        for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
            out.setdefault((a, b) if a < b else (b, a), []).append(fi)
    return out


def _corner_data(o, fi, name, lists):
    f = o.faces[fi]
    if name == "uv":
        ks, pool = ME.face_uv_indices(o, fi), o.uv_points
    elif "lm_face_uvs" in lists and o.lm_face_uvs[fi] is not None:
        ks, pool = o.lm_face_uvs[fi], o.lm_uv_points
    else:
        return None
    return {f[k]: (ks[k], tuple(pool[ks[k]]) if ks[k] is not None and 0 <= ks[k] < len(pool) else None)
            for k in range(3)}


def turn_edge(o, f1, f2, flat=True):
    t1, t2 = o.faces[f1][:3], o.faces[f2][:3]
    shared = set(t1) & set(t2)
    if len(shared) != 2 or len(set(t1)) != 3 or len(set(t2)) != 3:
        return False
    c = next(i for i in t1 if i not in shared)
    d = next(i for i in t2 if i not in shared)
    k = t1.index(c)
    a, b = t1[(k + 1) % 3], t1[(k + 2) % 3]
    if t2[(t2.index(d) + 1) % 3] != b:
        return False
    P = o.verts

    def normal(i, j, m):
        u = [P[j][q] - P[i][q] for q in range(3)]
        w = [P[m][q] - P[i][q] for q in range(3)]
        return (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])

    def dot(p, q):
        return p[0] * q[0] + p[1] * q[1] + p[2] * q[2]
    n1, n2 = normal(c, a, b), normal(d, b, a)
    l1, l2 = math.sqrt(dot(n1, n1)), math.sqrt(dot(n2, n2))
    if l1 < 1e-12 or l2 < 1e-12 or (flat and dot(n1, n2) < 0.9999 * l1 * l2):
        return False
    s = tuple(n1[q] + n2[q] for q in range(3))
    least = 1e-4 * dot(s, s)
    if least <= 0 or dot(normal(c, a, d), s) <= least or dot(normal(c, d, b), s) <= least:
        return False
    lists = ME._face_count_lists(o)
    for name in ("face_tex_ids", "face_tex2"):
        if name in lists and getattr(o, name)[f1] != getattr(o, name)[f2]:
            return False
    new = {}
    for name in ("uv", "lm"):
        m1, m2 = _corner_data(o, f1, name, lists), _corner_data(o, f2, name, lists)
        if (m1 is None) != (m2 is None):
            return False
        if m1 is None:
            continue
        for i in (a, b):
            p, q = m1[i][1], m2[i][1]
            if p != q and (p is None or q is None or abs(p[0] - q[0]) > 1e-4 or abs(p[1] - q[1]) > 1e-4):
                return False
        new[name] = (tuple(m[0] for m in (m1[c], m1[a], m2[d])), tuple(m[0] for m in (m1[c], m2[d], m1[b])))
    for fi, tri, n in ((f1, (c, a, d), 0), (f2, (c, d, b), 1)):
        o.faces[fi] = tri + new["uv"][n]
        if "face_uvs" in lists:
            o.face_uvs[fi] = new["uv"][n]
        if "lm" in new:
            o.lm_face_uvs[fi] = new["lm"][n]
    o.edited = True
    return True


def turn_corners(o, ids, flat=True):
    ids = set(ids)
    if len(ids) < 4 or len(ids) >= len(o.verts) or getattr(o, "is_domain", False):
        return 0
    inside = faces_inside(o, ids)
    if not inside:
        return 0
    ME._detach(o)
    by = _edge_faces(o)
    n = 0
    for fi in sorted(inside):
        f = o.faces[fi]
        edges = [((a, b) if a < b else (b, a)) for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0]))]
        near = [g for e in edges for g in by[e] if g != fi]
        if any(g in inside for g in near):
            continue
        a, b = max(edges, key=lambda e: math.dist(o.verts[e[0]][:3], o.verts[e[1]][:3]))
        other = [g for g in by[(a, b)] if g != fi]
        if len(other) == 1 and turn_edge(o, fi, other[0], flat):
            n += 1
            by = _edge_faces(o)
    return n


def turn_between(o, ids):
    n = turn_corners(o, ids, flat=False)
    if n:
        return n
    ids = set(ids)
    ME._detach(o)
    done = set()
    by = _edge_faces(o)
    pairs = [(e, fs) for e, fs in by.items() if len(fs) == 2 and e[0] in ids and e[1] in ids]
    pairs.sort(key=lambda p: -math.dist(o.verts[p[0][0]][:3], o.verts[p[0][1]][:3]))
    for _e, (g, h) in pairs:
        if g in done or h in done:
            continue
        if turn_edge(o, g, h, False):
            n += 1
            done.update((g, h))
    return n


def merge_verts(o, ids, point):
    ids = set(ids)
    if not any(sum(1 for v in f[:3] if v in ids) < 2 for f in o.faces):
        return None
    ME._detach(o)
    for i in ids:
        o.verts[i] = tuple(point)
    _m, dropped = ME.weld(o, ids, 1e-5)
    return dropped, set(i for i, v in enumerate(o.verts)
                        if all(abs(v[k] - point[k]) < 1e-5 for k in range(3)))


def drop_unused(o):
    used = sorted(set(v for f in o.faces for v in f[:3]))
    if len(used) == len(o.verts):
        return 0
    where = {v: k for k, v in enumerate(used)}
    n = len(o.verts) - len(used)
    o.verts = [o.verts[v] for v in used]
    o.faces = [tuple(where[v] for v in f[:3]) + tuple(f[3:]) for f in o.faces]
    return n


def soft_weights(o, ids, radius):
    import numpy as np
    ids = [i for i in ids if 0 <= i < len(o.verts)]
    if not ids or radius <= 0:
        return {}
    v = np.array([p[:3] for p in o.verts], dtype=float)
    s = v[ids]
    lo, hi = s.min(0) - radius, s.max(0) + radius
    near = np.nonzero(((v >= lo) & (v <= hi)).all(1))[0]
    own = set(ids)
    out = {}
    for i in near.tolist():
        if i in own:
            continue
        d = math.sqrt(float(((s - v[i]) ** 2).sum(1).min()))
        if d < radius:
            t = 1.0 - d / radius
            out[i] = t * t * (3.0 - 2.0 * t)
    return out


class VertModeMixin(object):

    def vm_object(self):
        vs = self.vert_selection()
        if vs is not None:
            return vs.obj
        s = self.selection
        if isinstance(s, (core.EdObject, core.EdActorMesh)) and s.verts and s.faces:
            return s
        return None

    def vert_selection(self):
        vs = getattr(self, "vert_sel", None)
        if vs is None:
            return None
        pool = self.doc.actor_meshes if isinstance(vs.obj, core.EdActorMesh) else self.doc.objects
        if not any(vs.obj is e for e in (pool or [])):
            self.vert_sel = None
            return None
        vs.valid()
        return vs

    def vm_ids(self):
        vs = self.vert_selection()
        return set(vs.ids) if vs is not None else set()

    def vert_set(self, o, ids, add=False, msg=None, panel=True):
        if o is None:
            return
        cur = self.vert_selection()
        base = set(cur.ids) if (add and cur is not None and cur.obj is o) else set()
        self.vert_sel = ME.VertSel(o, base | set(ids))
        self.edit_keep(o)
        self.vp._vsc = None
        if panel:
            self.build_inspector()
        self.vp.request_redraw()
        self.log("%s: %s%d of %d vertices selected" % (o.name, (msg + ", ") if msg else "",
                                                       len(self.vert_sel.ids), len(o.verts)))

    def vert_click(self, o, i, add=False, island=False):
        if o is None or i is None:
            return
        want = ME.connected(o, i) if island else {i}
        if self.vm_stacked():
            want = stacked(o, want)
        self._vm_last = (o, i)
        cur = self.vert_selection()
        ids = set(want)
        if add and cur is not None and cur.obj is o:
            ids = set(cur.ids) - want if want <= cur.ids else set(cur.ids) | want
        self.vert_set(o, ids)

    def vm_surface_click(self, o, fi, add=False, island=False):
        cur = self.vm_object()
        if o is not cur or island:
            ids = ()
            if island and 0 <= fi < len(o.faces):
                ids = ME.connected(o, o.faces[fi][0])
                if self.vm_stacked():
                    ids = stacked(o, ids)
            self.vert_set(o, ids, add=add and o is cur)
        elif not add:
            self.vert_set(o, (), msg="none")

    def vm_stacked(self):
        v = getattr(self, "_vm_stack", None)
        if v is None:
            v = self._vm_stack = bool(self._load_cfg_value("vert_stacked", True))
        return v

    def vm_soft(self):
        s = getattr(self, "_vm_soft", None)
        if s is None:
            s = self._vm_soft = dict(on=False, radius=float(self._load_cfg_value("vert_soft_radius", 4.0) or 4.0))
        return s

    def vm_soft_toggle(self):
        s = self.vm_soft()
        s["on"] = not s["on"]
        self.log("Soft move %s" % ("on: vertices within %g units follow, less the further away they are."
                                   % s["radius"] if s["on"] else "off."))
        self.build_inspector()
        self.vp.request_redraw()

    def vm_targets(self):
        vs = self.vert_selection()
        if vs is None or not vs.ids:
            return X.Targets([])
        it = dict(kind="verts", obj=vs.obj, ids=set(vs.ids))
        s = self.vm_soft()
        if s["on"]:
            it["soft"] = s["radius"]
        return X.Targets([it])

    def _toggle_vert_mode(self):
        on = not self.vert_mode
        fs = getattr(self, "face_sel", None)
        carry = None
        if on and self.face_mode:
            if fs:
                carry = (fs[0], ME.face_vert_ids(fs[0], fs[1]))
            self.face_mode = False
            self.face_sel = None
            self.paint_tex = None
            self._sync_view_var("facemode", False)
        self.vert_mode = on
        if not on:
            self.vert_sel = None
        self._sync_view_var("vertmode", on)
        self.vp.invalidate_display_lists()
        if carry:
            self.vert_set(carry[0], carry[1], panel=False)
        self.vp.request_redraw()
        self.build_inspector()
        self.log(VERT_KEYS_HELP if on else "Vertex mode: off")

    def vm_to_faces(self):
        o, ids = self.vm_object(), self.vm_ids()
        fids = faces_inside(o, ids) if o is not None else set()
        self._toggle_vert_mode()
        self._toggle_face_mode()
        if o is not None:
            self.em_set(o, fids, "from the vertices")
            self.build_inspector()

    def vm_keep(self):
        for kind, s in (("v", getattr(self, "vert_sel", None) if self.vert_mode else None),
                        ("f", getattr(self, "face_sel", None) if self.face_mode else None)):
            if not s:
                continue
            o, ids = (s.obj, s.ids) if kind == "v" else s
            for pool in ("objects", "actor_meshes"):
                seq = getattr(self.doc, pool, None) or []
                at = next((i for i, e in enumerate(seq) if e is o), None)
                if at is not None:
                    return kind, pool, at, o.name, len(o.verts), len(o.faces), set(ids)
        return None

    def vm_back(self, keep):
        if not keep:
            return
        kind, pool, at, name, nv, nf, ids = keep
        seq = getattr(self.doc, pool, None) or []
        if not (0 <= at < len(seq)) or seq[at].name != name:
            return
        o = seq[at]
        if len(o.verts) != nv or len(o.faces) != nf:
            ids = set()
        self.selection = o
        self.selected = [o]
        if kind == "v":
            self.vert_sel = ME.VertSel(o, ids)
        else:
            self.face_sel = (o, ids) if ids else None
        self.build_inspector()

    def vm_key(self, tok):
        if self._typing():
            return False
        if tok == "Tab":
            self._toggle_vert_mode()
            return True
        o = self.vm_object()
        if o is None:
            return False
        ids = self.vm_ids()
        acts = {
            "a": lambda: self.vert_set(o, ME.select_all(o), msg="all"),
            "alt+a": lambda: self.vert_set(o, (), msg="none"),
            "ctrl+i": lambda: self.vert_set(o, ME.invert(o, ids), msg="inverted"),
            "l": self.vm_linked,
            "ctrl+equal": lambda: self.vert_set(o, ME.grow(o, ids), msg="grown"),
            "ctrl+plus": lambda: self.vert_set(o, ME.grow(o, ids), msg="grown"),
            "ctrl+minus": lambda: self.vert_set(o, ME.shrink(o, ids), msg="shrunk"),
            "g": lambda: self.vm_transform("move"),
            "r": lambda: self.vm_transform("rotate"),
            "s": lambda: self.vm_transform("scale"),
            "e": self.vm_extrude,
            "f": self.vm_fill,
            "k": self.vm_cut,
            "j": self.vm_turn,
            "u": self.unstretch_cmd,
            "m": self.vm_merge_menu,
            "x": self.vm_delete_menu,
            "Delete": self.vm_delete,
            "shift+d": self.vm_duplicate,
            "p": self.vm_separate,
            "o": self.vm_soft_toggle,
            "shift+f": self.vm_to_faces,
        }
        fn = acts.get(tok)
        if fn is None:
            return self.mesh_ops_key(tok)
        fn()
        return True

    def _vm_need(self, n=1, what="some vertices"):
        o, ids = self.vm_object(), self.vm_ids()
        if o is None or len(ids) < n:
            self.log("Vertex mode: select %s first." % what)
            return None, None
        return o, ids

    def _vm_done(self, o, ids, msg):
        self.vert_sel = ME.VertSel(o, ids)
        self.edit_keep(o)
        self.vp._vsc = None
        self._em_changed(o, msg)
        self.build_inspector()
        self.refresh_tree()

    def _vm_mark(self, o, ids):
        self._em_mark(o, ids)

    def vm_linked(self):
        o, ids = self._vm_need(1, "a vertex")
        if o is None:
            return
        out = set()
        for i in ids:
            if i not in out:
                out |= ME.connected(o, i)
        self.vert_set(o, out, msg="linked")

    def vm_transform(self, kind, label=None, after=None, created=False):
        o, ids = self._vm_need()
        if o is None:
            return
        tg = self.vm_targets()
        if created:
            tg.items[0].pop("soft", None)
            X.prepared(tg)
        else:
            X.begin(self, tg, (label or kind) + " vertices")
        EM.vp_modal_start(self.vp, kind, tg, created=created, label=label or kind,
                          after=self._em_flat_after(o, after))

    def vm_extrude(self):
        o, ids = self._vm_need(2, "both ends of an open edge")
        if o is None:
            return
        if getattr(o, "is_domain", False):
            self.log("To extend a domain use face mode (Tab) and E.")
            return
        if not open_edges(o, ids):
            self.log("Extrude: there is no open edge between those vertices (an edge with a face on one side "
                     "only). To pull out a whole surface use face mode (Shift+F) and E.")
            return
        self.push_undo("extrude edges")
        self._vm_mark(o, ids)
        r = extrude_edges(o, ids)
        self.vert_sel = ME.VertSel(o, r["moving"])
        self._em_changed(o, None)

        def done(ok):
            if ok:
                ME.reproject_faces(o, r["walls"], ME.uv_scale_estimate(o, r["src"]))
                self._em_changed(o, "Extruded: %d new faces." % len(r["walls"]))
        self.vm_transform("move", "extrude edges", after=done, created=True)

    def vm_fill(self):
        o, ids = self._vm_need(3, "3 or more vertices")
        if o is None:
            return
        self.push_undo("make face")
        got = fill_face(o, ids, self.vp.cam.eye())
        if isinstance(got, str):
            self._undo.pop()
            self.log(got)
            return
        self._vm_done(o, ids, "Made %d triangle(s)." % len(got))

    def vm_cut(self):
        o, ids = self._vm_need(2, "both ends of an edge")
        if o is None:
            return
        edges = [e for e in mesh_edges(o) if e[0] in ids and e[1] in ids]
        if not edges:
            self.log("Cut: those vertices have no edge between them.")
            return
        self.push_undo("cut edges")
        new = cut_edges(o, sorted(edges))
        if self.vm_stacked():
            new = stacked(o, new)
        self._vm_done(o, new, "Cut %d edge(s) in half; the new vertices are selected." % len(edges))

    def vm_turn(self):
        o, ids = self._vm_need(2, "both ends of a diagonal, or a whole outline")
        if o is None:
            return
        self.push_undo("turn diagonal")
        n = turn_between(o, ids)
        if not n:
            self._undo.pop()
            self.log("Turn diagonal: no line there can be turned.")
            return
        self._vm_done(o, ids, "Turned %d diagonal(s)." % n)

    def vm_merge(self, how="centre"):
        o, ids = self._vm_need(2, "2 or more vertices")
        if o is None:
            return
        last = getattr(self, "_vm_last", None)
        if how == "last" and last and last[0] is o and last[1] in ids:
            p = tuple(o.verts[last[1]])
        else:
            p = ME.bounds(o, ids)[2]
        self.push_undo("merge vertices")
        r = merge_verts(o, ids, p)
        if r is None:
            self._undo.pop()
            self.log("Merge: that would leave the object with no faces.")
            return
        self._vm_done(o, r[1], "Merged %d vertices into one; %d flat face(s) removed." % (len(ids), r[0]))

    def vm_delete(self, touching=True):
        o, ids = self._vm_need()
        if o is None:
            return
        drop = faces_touching(o, ids) if touching else faces_inside(o, ids)
        if not drop:
            self.log("Delete: no face lies completely between those vertices.")
            return
        if len(drop) >= len(o.faces):
            self.log("That is every face - delete the object instead (leave vertex mode, Delete).")
            return
        self.push_undo("delete vertices" if touching else "delete faces")
        ME._detach(o)
        if isinstance(o, core.EdActorMesh):
            n = ME.delete_faces_generic(o, drop)
        else:
            n = core.delete_faces(self.doc, o, drop)
            drop_unused(o)
        self._vm_done(o, (), "Deleted %d face(s)." % n)

    def vm_duplicate(self):
        o, ids = self._vm_need(3, "all corners of at least one face")
        if o is None:
            return
        fids = faces_inside(o, ids)
        if not fids:
            self.log("Duplicate: select all corners of at least one face.")
            return
        self.push_undo("duplicate")
        self._vm_mark(o, ids)
        _new, nv = ME.duplicate_faces(o, fids)
        self.vert_sel = ME.VertSel(o, nv)
        self._em_changed(o, None)
        self.vm_transform("move", "duplicate", created=True,
                          after=lambda ok: ok and self.log("Duplicated %d face(s)." % len(fids)))

    def vm_separate(self):
        o, ids = self._vm_need(3, "all corners of at least one face")
        if o is None:
            return
        if not isinstance(o, core.EdObject):
            self.log("Separate works on level objects, not on the parts of an actor.")
            return
        fids = faces_inside(o, ids)
        if not fids or len(fids) >= len(o.faces):
            self.log("Separate: select all corners of some faces, not of the whole object.")
            return
        self.push_undo("separate")
        ME._detach(o)
        n = core.split_faces(self.doc, o, fids)
        if n is None:
            self.log("Could not split those faces.")
            return
        self.vert_sel = None
        self._after_geometry_change("Split %d face(s) into %s" % (len(fids), n.name), select=[n])

    def _vm_popup(self, items):
        import tkinter as tk
        m = tk.Menu(self.root, tearoff=0)
        for lab, fn in items:
            m.add_command(label=lab, command=fn)
        x, y = getattr(self.vp, "_mouse", None) or (40, 40)
        try:
            m.tk_popup(self.vp.winfo_rootx() + int(x), self.vp.winfo_rooty() + int(y))
        finally:
            m.grab_release()

    def vm_merge_menu(self):
        o, _ids = self._vm_need(2, "2 or more vertices")
        if o is None:
            return
        self._vm_popup((("Merge at the centre", self.vm_merge),
                        ("Merge at the last clicked vertex", lambda: self.vm_merge("last")),
                        ("Weld the ones that are close…", self.vert_weld_dialog)))

    def vm_delete_menu(self):
        o, _ids = self._vm_need()
        if o is None:
            return
        self._vm_popup((("Delete vertices and every face that uses them", self.vm_delete),
                        ("Delete only the faces between them", lambda: self.vm_delete(False))))

    def vm_open_edges(self):
        o = self.vm_object()
        if o is None:
            return
        got = set()
        for a, b, _f in open_edges(o):
            got.update((a, b))
        self.vert_set(o, got, msg="open edges")

    def vm_start_drag(self, vp, x, y):
        tg = self.vm_targets()
        if not tg:
            return False
        o = tg.items[0]["obj"]
        up = getattr(self, "axis_mode", "xz") == "y"
        EM.vp_modal_start(vp, "move", tg, axis=1 if up else None, label="move", start=(x, y), quiet=True,
                          begin=lambda: X.begin(self, tg, "move vertices"),
                          after=self._em_flat_after(o, None))
        vp._modal["plane"] = not up
        return True

    def _fill_vert_menu(self, vm):
        import tkinter as tk
        vv = self._view_vars
        for k, d in (("vertmode", self.vert_mode), ("showverts", getattr(self, "show_verts", False))):
            if k not in vv:
                vv[k] = tk.BooleanVar(value=bool(d))
        vm.add_checkbutton(label="Vertex mode", variable=vv["vertmode"], command=self._toggle_vert_mode)
        vm.add_command(label="Switch to face mode, keep the selection (Shift+F)", command=self.vm_to_faces)
        vm.add_checkbutton(label="Show vertices on whatever is selected", variable=vv["showverts"],
                           command=self._toggle_show_verts)
        vm.add_separator()

        def on(fn):
            def run():
                if not self.vert_mode:
                    self._toggle_vert_mode()
                if self.vm_object() is None:
                    self.log("Select a mesh object first.")
                    return
                fn()
            return run
        for lab, fn in (
                ("Select all (A)", lambda: self.vm_key("a")), ("Select none (Alt+A)", lambda: self.vm_key("alt+a")),
                ("Invert (Ctrl+I)", lambda: self.vm_key("ctrl+i")), ("Linked (L)", self.vm_linked),
                ("Grow (Ctrl+=)", lambda: self.vm_key("ctrl+equal")),
                ("Shrink (Ctrl+-)", lambda: self.vm_key("ctrl+minus")),
                ("Everything at the same height", self._vsel_height),
                ("Open edges (holes and borders)", self.vm_open_edges), ("", None),
                ("Extrude open edges (E)", self.vm_extrude), ("Make face (F)", self.vm_fill),
                ("Cut edges in half (K)", self.vm_cut), ("Turn the diagonal (J)", self.vm_turn),
                ("Fix stretched texture (U)", self.unstretch_cmd),
                ("Merge at the centre (M)", self.vm_merge),
                ("Merge at the last clicked vertex", lambda: self.vm_merge("last")),
                ("Duplicate (Shift+D)", self.vm_duplicate), ("Separate to a new object (P)", self.vm_separate),
                ("Delete with their faces (X)", self.vm_delete),
                ("Delete only the faces between them", lambda: self.vm_delete(False)), ("", None),
                ("Soft move on / off (O)", self.vm_soft_toggle),
                ("Align on an axis…", self.vert_align_dialog),
                ("Snap to the nearest vertex…", self.vert_snap_nearest_dialog),
                ("Flatten to the average height", self.vert_flatten), ("Relax (smooth)", self.vert_smooth),
                ("Snap to a grid…", self.vert_snap_dialog), ("Weld…", self.vert_weld_dialog)):
            if fn is None:
                vm.add_separator()
            else:
                vm.add_command(label=lab, command=on(fn))
        self.fill_mesh_ops_menu(vm)

    def build_vert_tools(self, box, o, row):
        from wr_lgedit import THEME
        import tkinter as tk
        from tkinter import ttk
        f = ttk.Frame(box)
        f.grid(row=row, column=0, columnspan=5, sticky="we", pady=(6, 2))
        ttk.Label(f, text="EDIT", font=THEME["font_small"], foreground=THEME["accent"]).grid(
            row=0, column=0, columnspan=4, sticky="w")
        for i, (txt, fn) in enumerate((
                ("Extrude (E)", self.vm_extrude), ("Make face (F)", self.vm_fill), ("Cut edges (K)", self.vm_cut),
                ("Merge (M)", self.vm_merge), ("Duplicate", self.vm_duplicate), ("Separate (P)", self.vm_separate),
                ("Delete (X)", self.vm_delete), ("Linked (L)", self.vm_linked), ("Open edges", self.vm_open_edges),
                ("Align…", self.vert_align_dialog), ("Face mode", self.vm_to_faces),
                ("Turn diagonal", self.vm_turn), ("Unstretch (U)", self.unstretch_cmd))):
            ttk.Button(f, text=txt, command=fn, width=13).grid(row=1 + i // 3, column=i % 3, sticky="we",
                                                               padx=1, pady=1)
        s = self.vm_soft()
        sv = tk.BooleanVar(value=s["on"])
        rv = tk.StringVar(value="%g" % s["radius"])

        def soft(_e=None):
            s["on"] = bool(sv.get())
            try:
                s["radius"] = max(0.01, float(rv.get()))
                self._save_cfg_value("vert_soft_radius", s["radius"])
            except ValueError:
                pass
            self.vp.request_redraw()
        g = ttk.Frame(f)
        g.grid(row=6, column=0, columnspan=3, sticky="w", pady=(4, 0))
        ttk.Checkbutton(g, text="Soft move (O), radius", variable=sv, command=soft).pack(side="left")
        e = tk.Entry(g, textvariable=rv, width=6, bg=THEME["bg_field"], fg=THEME["fg_text"],
                     insertbackground=THEME["fg_text"])
        e.pack(side="left", padx=4)
        e.bind("<Return>", soft)
        e.bind("<FocusOut>", soft)
        stv = tk.BooleanVar(value=self.vm_stacked())

        def stack():
            self._vm_stack = bool(stv.get())
            self._save_cfg_value("vert_stacked", self._vm_stack)
        ttk.Checkbutton(f, text="A click takes every vertex at that spot (no cracks)", variable=stv,
                        command=stack).grid(row=7, column=0, columnspan=3, sticky="w")
        av = tk.BooleanVar(value=self.us_auto())

        def auto():
            self._us_auto = bool(av.get())
            self._save_cfg_value("unstretch_auto", self._us_auto)
        ttk.Checkbutton(f, text="Keep textures from stretching when I move vertices", variable=av,
                        command=auto).grid(row=8, column=0, columnspan=3, sticky="w")
        self.build_mesh_ops(f, 9)


class VertModeGL(object):

    def _vert_object(self):
        return self.app.vm_object()

    def _vm_cache(self, o):
        import numpy as np
        key = (id(o), id(o.faces), len(o.faces), len(o.verts))
        memo = self.__dict__.setdefault("_vmc", {})
        c = memo.get(id(o))
        if c is None or c[0] != key or c[3] is not o.faces:
            f = np.array([t[:3] for t in o.faces], dtype=np.uint32).reshape(-1, 3)
            e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
            if len(memo) > 5000:
                memo.clear()
            c = memo[id(o)] = (key, np.unique(e, axis=0), np.unique(f), o.faces)
        return c[1], c[2]

    def _vert_hit(self, sx, sy, only_selected=False):
        o = self._vert_object()
        if o is None or not o.verts:
            return None
        want = self.app.vm_ids() if only_selected else None
        if only_selected and not want:
            return None
        r2 = self.VERT_PICK_RADIUS ** 2
        near = []
        for i, px, py in self._vert_screen(o):
            if want is not None and i not in want:
                continue
            d = (px - sx) ** 2 + (py - sy) ** 2
            if d <= r2:
                near.append((math.sqrt(d), i))
        if not near:
            return None
        best = min(near)[0]
        eye = self.cam.eye()
        return min((sum((o.verts[i][k] - eye[k]) ** 2 for k in range(3)), d, i)
                   for d, i in near if d <= best + 3.0)[2]

    def _vert_click(self, sx, sy):
        o = self._vert_object()
        i = self._vert_hit(sx, sy)
        if i is None:
            self.pick(sx, sy)
            return
        self.app.vert_click(o, i, add=self._shift_held or self._ctrl_held, island=self._alt_held)

    def _vert_overlay_objects(self):
        app = self.app
        if not (getattr(app, "vert_mode", False) or getattr(app, "show_verts", False)):
            return []
        out, seen = [], set()
        for e in [app.vm_object()] + list(app.selected_entities()):
            if isinstance(e, (core.EdObject, core.EdActorMesh)) and e.verts and e.faces \
                    and id(e) not in seen:
                seen.add(id(e))
                out.append(e)
        return out

    def _vert_overlay_gl(self):
        from OpenGL import GL
        import numpy as np
        from wr_lgedit import THEME, _hex_rgb
        objs = self._vert_overlay_objects()
        if not objs:
            return
        app = self.app
        sel_obj = app.vm_object() if app.vert_mode else None
        sel = app.vm_ids()
        acc = _hex_rgb(THEME["accent"])
        GL.glDisable(GL.GL_LIGHTING)
        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        GL.glDepthMask(GL.GL_FALSE)
        GL.glEnableClientState(GL.GL_VERTEX_ARRAY)
        for o in objs:
            edges, used = self._vm_cache(o)
            v = np.array([p[:3] for p in o.verts], dtype=np.float32)
            GL.glVertexPointer(3, GL.GL_FLOAT, 0, v)
            mine = o is sel_obj
            mask = np.zeros(len(v), dtype=bool)
            if mine and sel:
                mask[[i for i in sel if i < len(v)]] = True
            hot = edges[mask[edges].all(1)] if mine and sel else edges[:0]
            rest = used[~mask[used]]
            picked = np.nonzero(mask)[0].astype(np.uint32)
            soft = {}
            if mine and sel and app.vm_soft()["on"]:
                soft = self._vm_soft_cache(o, sel)
            for depth in (False, True):
                if depth:
                    GL.glEnable(GL.GL_DEPTH_TEST)
                    GL.glDepthFunc(GL.GL_LEQUAL)
                    GL.glDepthRange(0.0, 0.9997)
                else:
                    GL.glDisable(GL.GL_DEPTH_TEST)
                a = 1.0 if depth else 0.22
                if mine:
                    GL.glLineWidth(1.0)
                    GL.glColor4f(0.75, 0.80, 0.88, 0.55 * a)
                    GL.glDrawElements(GL.GL_LINES, edges.size, GL.GL_UNSIGNED_INT, np.ascontiguousarray(edges))
                    if len(hot):
                        GL.glLineWidth(2.5)
                        GL.glColor4f(acc[0], acc[1], acc[2], a)
                        GL.glDrawElements(GL.GL_LINES, hot.size, GL.GL_UNSIGNED_INT, np.ascontiguousarray(hot))
                if len(rest):
                    GL.glPointSize(5.0 if mine else 3.5)
                    GL.glColor4f(0.85, 0.90, 1.0, a)
                    GL.glDrawElements(GL.GL_POINTS, rest.size, GL.GL_UNSIGNED_INT, np.ascontiguousarray(rest))
                if len(picked):
                    GL.glPointSize(9.0)
                    GL.glColor4f(acc[0], acc[1], acc[2], 1.0 if depth else 0.5)
                    GL.glDrawElements(GL.GL_POINTS, picked.size, GL.GL_UNSIGNED_INT, picked)
            if soft:
                GL.glPointSize(7.0)
                GL.glBegin(GL.GL_POINTS)
                for i, w in soft.items():
                    if i < len(v):
                        GL.glColor4f(acc[0], acc[1], acc[2], 0.15 + 0.7 * w)
                        GL.glVertex3f(*o.verts[i][:3])
                GL.glEnd()
        GL.glDisableClientState(GL.GL_VERTEX_ARRAY)
        GL.glDepthRange(0.0, 1.0)
        GL.glPointSize(1.0)
        GL.glLineWidth(1.0)
        GL.glDepthMask(GL.GL_TRUE)
        GL.glDisable(GL.GL_BLEND)
        GL.glEnable(GL.GL_DEPTH_TEST)
        self._gstate_reset()

    def _vm_soft_cache(self, o, sel):
        if getattr(self, "_modal", None):
            return {}
        r = self.app.vm_soft()["radius"]
        key = (id(o), id(o.verts), r, len(sel), hash(frozenset(sel)))
        c = getattr(self, "_vms", None)
        if c is None or c[0] != key:
            c = self._vms = (key, soft_weights(o, sel, r))
        return c[1]
