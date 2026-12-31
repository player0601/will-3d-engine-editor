import math

import wr_lgedit_core as core
import wr_meshedit as ME
import wr_ownaxes as OA
import wr_gridfit as GF


def _rotv(v, ax, ca, sa):
    ux, uy, uz = ax
    x, y, z = v
    d = ux * x + uy * y + uz * z
    cx, cy, cz = uy * z - uz * y, uz * x - ux * z, ux * y - uy * x
    return (x * ca + cx * sa + ux * d * (1 - ca),
            y * ca + cy * sa + uy * d * (1 - ca),
            z * ca + cz * sa + uz * d * (1 - ca))


def _unit(v):
    l = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / l for c in v)


class Targets(object):

    def __init__(self, items, app=None):
        self.items = items
        self.app = self.grid = app

    def __bool__(self):
        return bool(self.items)

    def pivot(self, kind=""):
        if self.app is not None and kind:
            import wr_hinge
            at = wr_hinge.turn_point(self.app, self.items, kind)
            if at is not None:
                return at
        pts = []
        for it in self.items:
            if it["kind"] == "verts":
                o, ids = it["obj"], it["ids"]
                vs = [it["base"][i] for i in ids] if ids is not None else it["base"]
                if vs:
                    lo = [min(v[k] for v in vs) for k in range(3)]
                    hi = [max(v[k] for v in vs) for k in range(3)]
                    pts.append(tuple((lo[k] + hi[k]) * 0.5 for k in range(3)))
            else:
                pts.append(it["pos"])
        if not pts:
            return (0.0, 0.0, 0.0)
        return tuple(sum(p[k] for p in pts) / len(pts) for k in range(3))

    def _whole(self):
        return [it["obj"] for it in self.items if it["kind"] == "verts" and it["ids"] is None]

    def frame(self):
        if self.app is not None and not getattr(self.app, "own_axes_on", True):
            return None
        objs = self._whole()
        if not objs or len(objs) != len(self.items):
            return None
        got = OA.shared(objs)
        if got is None and self.app is not None and GF.get(self.app) and all(
                OA.raw(o) is None or OA.tilted(o) for o in objs):
            return GF.dirs(self.app)
        return got

    def flat(self, ax):
        pts = [p for it in self.items for p in it["base"]]
        size = OA.sizes(pts, ax) if pts else (0.0, 0.0, 0.0)
        return [k for k in range(3) if size[k] <= max(size) * 1e-5]

    def grid_anchor(self):
        if self.grid is not None and GF.get(self.grid):
            if not all(GF.fits(self.grid, o) for o in self._whole()):
                return (0.0, 0.0, 0.0)
            pts = [p for it in self.items if it["kind"] == "verts"
                   for p in (it["base"] if it["ids"] is None else [it["base"][i] for i in it["ids"]])]
            if pts:
                return GF.low(self.grid, pts)
            return GF.to_grid(self.grid, self.items[0]["pos"]) if self.items else (0.0, 0.0, 0.0)
        if any(OA.tilted(o) for o in self._whole()):
            return (0.0, 0.0, 0.0)
        lo = None
        for it in self.items:
            if it["kind"] != "verts":
                continue
            base, ids = it["base"], it["ids"]
            vs = [base[i] for i in ids] if ids is not None else base
            if vs:
                m = [min(v[k] for v in vs) for k in range(3)]
                lo = m if lo is None else [min(lo[k], m[k]) for k in range(3)]
        if lo is not None:
            return tuple(lo)
        return tuple(self.items[0]["pos"]) if self.items else (0.0, 0.0, 0.0)

    def restore(self):
        for it in self.items:
            if it["kind"] == "verts":
                it["obj"].verts = list(it["base"])
                if it["ids"] is None and "origin" in it:
                    it["obj"].own_axes = it["own"]
                    if it["origin"] is not None:
                        it["obj"].origin = it["origin"]
                for k, rows in (it.pop("old", None) or {}).items():
                    setattr(it["obj"], k, rows)
            else:
                e = it["obj"]
                e.pos = it["pos"]
                if it["kind"] == "snia":
                    e.rot = it["rot"]
                    e.scale = it["scale"]

    def _follow(self, it, kind, pivot, amount, axis, axis_vec, frame):
        e, at = it["obj"], it.get("origin")
        if kind == "rotate":
            ax = _unit(axis_vec)
            ca, sa = math.cos(amount), math.sin(amount)
            e.own_axes = OA.turned(it["raw"], lambda d: _rotv(d, ax, ca, sa))
        if at is None:
            return
        if kind == "rotate":
            r = _rotv(tuple(at[k] - pivot[k] for k in range(3)), ax, ca, sa)
            e.origin = tuple(pivot[k] + r[k] for k in range(3))
        elif kind == "scale":
            e.origin = OA.point(at, pivot, [amount if axis is None or axis == k else 1.0 for k in range(3)], frame)
        else:
            e.origin = tuple(at[k] + amount[k] for k in range(3))

    def apply(self, kind, pivot, amount, axis=None, axis_vec=None, frame=None):
        for it in self.items:
            e = it["obj"]
            if it["kind"] == "verts":
                if it["ids"] is None and "raw" in it:
                    self._follow(it, kind, pivot, amount, axis, axis_vec, frame)
                if kind == "scale" and frame and axis is not None:
                    f = [amount if axis == k else 1.0 for k in range(3)]
                    e.verts = [OA.point(p, pivot, f, frame) for p in it["base"]]
                    e.edited = True
                    continue
                ids = it["ids"] if it["ids"] is not None else range(len(it["base"]))
                soft = it.get("weights")
                if soft:
                    ids = list(ids) + list(soft)
                if kind == "rotate":
                    ME.transform_verts(e, it["base"], ids, "rotate", pivot, amount, axis=axis_vec)
                elif kind == "scale":
                    ME.transform_verts(e, it["base"], ids, "scale", pivot, amount, axis=axis)
                else:
                    ME.transform_verts(e, it["base"], ids, "move", pivot, amount)
                if soft:
                    for i, w in soft.items():
                        a, b = it["base"][i], e.verts[i]
                        e.verts[i] = tuple(a[k] + (b[k] - a[k]) * w for k in range(3))
                continue
            p = it["pos"]
            if kind == "move":
                e.pos = (p[0] + amount[0], p[1] + amount[1], p[2] + amount[2])
            elif kind == "rotate":
                ax = _unit(axis_vec)
                ca, sa = math.cos(amount), math.sin(amount)
                r = _rotv((p[0] - pivot[0], p[1] - pivot[1], p[2] - pivot[2]), ax, ca, sa)
                e.pos = (pivot[0] + r[0], pivot[1] + r[1], pivot[2] + r[2])
                if it["kind"] == "snia" and it["rot"]:
                    rr = list(it["rot"])
                    out = []
                    for i in (0, 3, 6):
                        out += list(_rotv((rr[i], rr[i + 1], rr[i + 2]), ax, ca, sa))
                    e.rot = tuple(out)
            elif kind == "scale":
                q = []
                for k in range(3):
                    f = amount if axis is None or axis == k else 1.0
                    q.append(pivot[k] + (p[k] - pivot[k]) * f)
                e.pos = tuple(q)
                if it["kind"] == "snia" and axis is None:
                    try:
                        e.scale = float(it["scale"] or 1.0) * amount
                    except Exception:
                        pass
            if hasattr(e, "edited"):
                try:
                    e.edited = True
                except Exception:
                    pass


def _weights(e, it):
    if not it.get("soft") or it["ids"] is None:
        return None
    from wr_vertmode import soft_weights
    key = (id(e), id(e.verts), it["soft"], frozenset(it["ids"]))
    hit = _WEIGHTS.get("last")
    if hit is None or hit[0] != key:
        hit = _WEIGHTS["last"] = (key, soft_weights(e, it["ids"], it["soft"]))
    return hit[1]


_WEIGHTS = {}


def collect(app):
    items = []
    if getattr(app, "face_mode", False):
        for o, ids in app.face_parts():
            items.append(dict(kind="verts", obj=o, ids=ME.face_vert_ids(o, ids)))
        tg = Targets(items)
        tg.grid = app
        return tg
    if getattr(app, "vert_mode", False):
        tg = app.vm_targets()
        if tg:
            tg.grid = app
        return tg
    seen = set()
    for e in list(getattr(app, "selected", None) or []) or ([app.selection] if getattr(app, "selection", None) else []):
        if id(e) in seen:
            continue
        seen.add(id(e))
        if isinstance(e, (core.EdObject, core.EdActorMesh)):
            if e.verts and not getattr(e, "fx_hidden", False):
                items.append(dict(kind="verts", obj=e, ids=None))
        elif isinstance(e, core.EdSnia):
            items.append(dict(kind="snia", obj=e))
        elif isinstance(e, core.EdLight):
            items.append(dict(kind="pos", obj=e))
    return Targets(items, app)


def _keep(e, it):
    if it["ids"] is None:
        it["own"] = getattr(e, "own_axes", None)
        it["raw"] = OA.raw(e)
        it["origin"] = getattr(e, "origin", None)


def begin(app, targets, label):
    app.push_undo(label)
    for it in targets.items:
        e = it["obj"]
        if it["kind"] == "verts":
            ME._detach(e)
            it["base"] = list(e.verts)
            _keep(e, it)
            if it["ids"] is not None and getattr(app, "vert_mode", False):
                from wr_vertmode import turn_corners
                old = {k: list(getattr(e, k, None) or []) for k in ("faces", "face_uvs", "lm_face_uvs")}
                if turn_corners(e, it["ids"]):
                    it["old"] = old
            it["weights"] = _weights(e, it)
        else:
            it["pos"] = tuple(e.pos)
            if it["kind"] == "snia":
                it["rot"] = tuple(e.rot) if getattr(e, "rot", None) else None
                it["scale"] = getattr(e, "scale", 1.0)
    return targets


def prepared(targets):
    for it in targets.items:
        e = it["obj"]
        if it["kind"] == "verts":
            _keep(e, it)
            it["base"] = list(e.verts)
            it["weights"] = _weights(e, it)
        else:
            it["pos"] = tuple(e.pos)
            if it["kind"] == "snia":
                it["rot"] = tuple(e.rot) if getattr(e, "rot", None) else None
                it["scale"] = getattr(e, "scale", 1.0)
    return targets
