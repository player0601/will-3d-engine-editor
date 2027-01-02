import math
import os

import numpy as np

import wr_lgedit_core as core
import wr_ownaxes as OA

ZERO = (0.0, 0.0, 0.0)


def get(app):
    return getattr(app, "grid_frame", None)


def _cs(app):
    fr = get(app)
    if fr is None:
        return 1.0, 0.0, ZERO
    a = math.radians(fr[0])
    return math.cos(a), math.sin(a), fr[1]


def dirs(app):
    c, s, _o = _cs(app)
    return (c, 0.0, s), (0.0, 1.0, 0.0), (-s, 0.0, c)


def into(app, v):
    c, s, _o = _cs(app)
    return v[0] * c + v[2] * s, v[1], -v[0] * s + v[2] * c


def out(app, v):
    c, s, _o = _cs(app)
    return v[0] * c - v[2] * s, v[1], v[0] * s + v[2] * c


def to_grid(app, p):
    o = _cs(app)[2]
    return into(app, tuple(p[k] - o[k] for k in range(3)))


def to_world(app, p):
    o = _cs(app)[2]
    q = out(app, p)
    return tuple(q[k] + o[k] for k in range(3))


def low(app, pts):
    if get(app) is None:
        return tuple(min(p[k] for p in pts) for k in range(3))
    a = np.asarray([p[:3] for p in pts], dtype=np.float64)
    c, s, o = _cs(app)
    a = a - np.array(o)
    return (float((a[:, 0] * c + a[:, 2] * s).min()), float(a[:, 1].min()), float((a[:, 2] * c - a[:, 0] * s).min()))


def snap_point(app, p, step, axes=(0, 1, 2)):
    if step <= 0:
        return tuple(p)
    g = list(to_grid(app, p))
    for k in axes:
        g[k] = round(g[k] / step) * step
    return to_world(app, g)


def whole(v, step, off=0.0):
    return round((off + v) / step) * step - off if step > 0 else v


def whole_steps(app, amount, step, axes=(0, 1, 2), off=ZERO):
    g = list(into(app, amount))
    for k in axes:
        g[k] = whole(g[k], step, off[k])
    return out(app, g)


def scale_steps(size, factor, step, reach):
    if step <= 0 or size <= 1e-9:
        return factor
    target = size + 2.0 * whole(reach, step)
    while target < size * 0.05:
        target += 2.0 * step
    return target / size


def onto_grid(app, anchor, amount, step, axes=(0, 1, 2)):
    g = list(into(app, amount))
    for k in axes:
        g[k] = round((anchor[k] + g[k]) / step) * step - anchor[k]
    return out(app, g)


def fits(app, o):
    ax = OA.raw(o)
    if not ax:
        return True
    want = dirs(app)
    return all(max(abs(OA._dot(a, d)) for d in want) > OA.STRAIGHT for a in ax)


def snap_verts(app, o, ids, step, axes):
    n = 0
    for i in ids:
        if step > 0 and 0 <= i < len(o.verts):
            o.verts[i] = snap_point(app, o.verts[i], step, axes)
            n += 1
    if n:
        o.edited = True
    return n


def turn(o, angle):
    if not angle or not o.verts:
        return
    a = math.radians(angle)
    c, s = math.cos(a), math.sin(a)
    x0 = (min(v[0] for v in o.verts) + max(v[0] for v in o.verts)) * 0.5
    z0 = (min(v[2] for v in o.verts) + max(v[2] for v in o.verts)) * 0.5
    o.verts = [(x0 + (v[0] - x0) * c - (v[2] - z0) * s, v[1], z0 + (v[0] - x0) * s + (v[2] - z0) * c) for v in o.verts]
    o.own_axes = OA.turned(OA.WORLD, lambda d: (d[0] * c - d[2] * s, d[1], d[0] * s + d[2] * c))


def angle_of(app):
    fr = get(app)
    return fr[0] if fr else 0.0


def _arr(verts, faces):
    try:
        v = np.array([p[:3] for p in verts], dtype=np.float64)
        f = np.array([t[:3] for t in faces], dtype=np.int64)
    except (TypeError, ValueError):
        return None
    if not len(v) or not len(f) or f.max() >= len(v) or f.min() < 0:
        return None
    return v[f]


def _walls(p):
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    size = np.sqrt((n * n).sum(axis=1))
    ok = (size > 1e-6) & (np.abs(n[:, 1]) < size * 0.02)
    return np.degrees(np.arctan2(n[ok, 2], n[ok, 0])), size[ok]


def _rims(p):
    e = np.concatenate([p[:, (0, 1)], p[:, (1, 2)], p[:, (2, 0)]])
    seen = {}
    for a, b in np.round(e, 3):
        a, b = tuple(a), tuple(b)
        k = (min(a, b), max(a, b))
        seen[k] = seen.get(k, 0) + 1
    d = np.array([[b[0] - a[0], b[2] - a[2]] for (a, b), n in seen.items() if n == 1])
    if not len(d):
        return np.zeros(0), np.zeros(0)
    return np.degrees(np.arctan2(d[:, 1], d[:, 0])), np.hypot(d[:, 0], d[:, 1])


def _main(deg, size):
    total = float(size.sum()) if len(size) else 0.0
    if total < 1e-6:
        return None
    a = deg % 90.0
    bins = np.bincount((a * 4.0).astype(int) % 360, weights=size, minlength=360)
    wide = bins + np.roll(bins, 1) + np.roll(bins, -1)
    mid = (int(np.argmax(wide)) + 0.5) / 4.0
    off = (a - mid + 45.0) % 90.0 - 45.0
    near = np.abs(off) < 0.5
    best = mid + float((off[near] * size[near]).sum() / size[near].sum())
    best = (best + 45.0) % 90.0 - 45.0
    if abs(best) < 0.02:
        best = 0.0
    return best, float(size[near].sum()) / total


def main_angle(groups):
    tris = [t for t in groups if t is not None and len(t)]
    if not tris:
        return None
    for how in (_walls, _rims):
        got = [how(t) for t in tris]
        res = _main(np.concatenate([g[0] for g in got]), np.concatenate([g[1] for g in got]))
        if res:
            return res
    return None


def level_angle(doc):
    objs = [o for o in doc.objects if not o.is_domain and not getattr(o, "helper", False) and o.faces
            and "nebo" not in o.name.lower() and "&vis" not in o.name.lower()]
    got = []
    for o in objs:
        t = _arr(o.verts, o.faces)
        if t is not None:
            d, s = _walls(t)
            if len(d):
                got.append((o, d, s))
    if not got:
        return None
    res = _main(np.concatenate([g[1] for g in got]), np.concatenate([g[2] for g in got]))
    if res is None:
        return None
    ang, part = res

    def share(g):
        off = np.abs((g[1] - ang + 45.0) % 90.0 - 45.0)
        return float(g[2][off < 0.5].sum())
    return ang, part, max(got, key=share)[0]


def prefab_yaw(app, pf):
    groups = [_arr(o["verts"], o["faces"]) for o in pf["objects"] if o["faces"]]
    res = main_angle(groups + [_arr(m["verts"], m["faces"]) for m in pf.get("shown") or [] if m["faces"]])
    if get(app) is None and (res is None or res[1] < 0.5 or not getattr(app, "snap", 0.0)):
        return 0.0
    yaw = -((angle_of(app) - (res[0] if res else 0.0) + 45.0) % 90.0 - 45.0)
    return yaw if abs(yaw) > 0.02 else 0.0


class GridFitMixin(object):

    grid_frame = None

    def grid_fit_menu(self, parent, button):
        import tkinter as tk
        from wr_lgedit import THEME
        m = tk.Menu(button, tearoff=0)
        m.add_command(label="Fit the grid to the selection", accelerator="Ctrl+Shift+'", command=self.grid_fit_selection)
        m.add_command(label="Fit the grid to this level's walls", command=self.grid_fit_level)
        m.add_command(label="Normal grid", command=self.grid_fit_reset)
        m.add_separator()
        m.add_command(label="Straighten the selection to the grid", command=self.grid_straighten)
        self._grid_btn = button
        return m

    def _grid_set(self, frame, text, keep=True):
        self.grid_frame = frame
        b = getattr(self, "_grid_btn", None)
        if b is not None:
            b.configure(text="Grid: fitted" if frame else "Grid")
        if keep:
            name = self._grid_name()
            if name:
                rows = dict(self._load_cfg_value("grid_fit", {}, want=dict, own_only=True) or {})
                rows.pop(name, None)
                if frame:
                    rows[name] = [frame[0], list(frame[1])]
                self._save_cfg_value("grid_fit", dict(list(rows.items())[-200:]))
        if text:
            self.log(text)
        self.vp.request_redraw()

    def _grid_name(self, path=None):
        path = path or getattr(self.doc, "source_path", None)
        return os.path.basename(path).lower() if path else None

    def grid_fit_selection(self):
        parts = self.face_parts() if getattr(self, "face_mode", False) else []
        ents = self.selected_entities()
        groups, pts = [], []
        if parts:
            for o, ids in parts:
                fs = [o.faces[i] for i in ids if 0 <= i < len(o.faces)]
                groups.append(_arr(o.verts, fs))
                pts.extend(o.verts[v] for f in fs for v in f[:3])
        else:
            for e in ents:
                if getattr(e, "verts", None):
                    groups.append(_arr(e.verts, e.faces or []))
                    pts.extend(e.verts)
                elif getattr(e, "pos", None) is not None:
                    pts.append(e.pos)
        if not pts:
            return self.grid_fit_level()
        res = main_angle(groups)
        if res is None:
            lev = level_angle(self.doc)
            res = lev[:2] if lev else (angle_of(self), 1.0)
        self._grid_place(res[0], pts, "the selection")

    def grid_fit_level(self):
        lev = level_angle(self.doc)
        if lev is None:
            self.log("Grid: this level has no walls to fit to.")
            return
        self._grid_place(lev[0], lev[2].verts, "the level (corner of %s)" % lev[2].name)

    def _grid_place(self, ang, pts, what):
        self.grid_frame = (ang, ZERO)
        self.grid_frame = (ang, tuple(to_world(self, low(self, pts))))
        self._grid_set(self.grid_frame, "Grid fitted to %s: turned %.2f degrees. Moving, nudging, snapping and new "
                                        "objects follow it. Grid > Normal grid puts it back." % (what, ang))

    def grid_straighten(self):
        import wr_xform as X
        if getattr(self, "face_mode", False) or getattr(self, "vert_mode", False):
            self.log("Straighten: it turns whole objects. Press Tab to leave edit mode first.")
            return False
        ents = [e for e in self.with_node_parts(self.selected_entities()) if not isinstance(e, core.EdNode)]
        if not ents:
            self.log("Straighten: select the object, or all the pieces that belong together, first.")
            return False
        solid = [e for e in ents if getattr(e, "verts", None) and getattr(e, "faces", None)]
        res = main_angle([_arr(e.verts, e.faces) for e in [e for e in solid if not getattr(e, "is_domain", False)] or solid])
        if res is None:
            self.log("Straighten: nothing in the selection has a direction to go by. Set rotation to zero does it for models.")
            return False
        self.set_selection(ents)
        tg = X.collect(self)
        X.begin(self, tg, "straighten to grid")
        by = (angle_of(self) - res[0] + 45.0) % 90.0 - 45.0
        lo = [min(v[k] for e in solid for v in e.verts) for k in (0, 1, 2)]
        hi = [max(v[k] for e in solid for v in e.verts) for k in (0, 1, 2)]
        if abs(by) > 0.001:
            tg.apply("rotate", tuple((lo[k] + hi[k]) * 0.5 for k in range(3)), -math.radians(by), axis_vec=(0.0, 1.0, 0.0))
        step = float(getattr(self, "snap", 0.0) or 0.0)
        if step > 0:
            X.prepared(tg)
            at = low(self, [v for e in solid for v in e.verts])
            tg.apply("move", ZERO, onto_grid(self, at, ZERO, step, (0, 2)))
        self._turn_done(tg)
        self.log("Straightened %d item(s): turned %.2f degrees%s." % (
            len(tg.items), by, ", lowest corner on the %g grid" % step if step > 0 else ""))
        return True

    def grid_fit_reset(self):
        self._grid_set(None, "Grid: back to the normal one.")

    def grid_fit_opened(self, path=None):
        rows = self._load_cfg_value("grid_fit", {}, want=dict, own_only=True) or {}
        row = rows.get(self._grid_name(path) or "") if path else None
        try:
            frame = (float(row[0]), tuple(float(c) for c in row[1])) if row and len(row[1]) == 3 else None
        except (TypeError, ValueError, IndexError):
            frame = None
        self._grid_set(frame, None, keep=False)
        if frame:
            self.log("  the grid is fitted to this level, as you left it (Grid > Normal grid turns that off).")
            return
        lev = level_angle(self.doc) if path else None
        if lev and lev[0] and lev[1] > 0.2:
            self.log("  most walls here are turned %.1f degrees from the grid. Grid > Fit the grid to this "
                     "level's walls lines it up." % lev[0])

    def grid_new_object(self, o, angle=None):
        a = angle_of(self) if angle is None else angle
        turn(o, a)
        pp = (getattr(self.doc, "prim_params", None) or {}).get(o.name)
        if pp is not None and a:
            pp["turn"] = a
        return o
