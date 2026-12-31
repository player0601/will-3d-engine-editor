import heapq
import math

import wr_lgedit_core as core
import wr_meshedit as ME

LIMIT = 1.25
BEND = math.cos(math.radians(40.0))


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _flat(o, fi):
    a, b, c = (o.verts[i] for i in o.faces[fi][:3])
    e, g = _sub(b, a), _sub(c, a)
    l = math.sqrt(_dot(e, e))
    if l < 1e-9:
        return None
    x = _dot(g, e) / l
    y2 = _dot(g, g) - x * x
    if y2 < 1e-10 * max(1.0, l * l):
        return None
    return (0.0, 0.0), (l, 0.0), (x, math.sqrt(y2))


def _map(p, q):
    det = p[1][0] * p[2][1]
    ux, uy = q[1][0] - q[0][0], q[1][1] - q[0][1]
    wx, wy = q[2][0] - q[0][0], q[2][1] - q[0][1]
    a, c = ux / p[1][0], uy / p[1][0]
    b = (wx * p[1][0] - ux * p[2][0]) / det
    d = (wy * p[1][0] - uy * p[2][0]) / det
    s = math.hypot(a + d, c - b) * 0.5
    t = math.hypot(a - d, c + b) * 0.5
    return s + t, abs(s - t), a * d - b * c


def _uv3(o, fi):
    return [ME.uv_of(o, k) for k in ME.face_uv_indices(o, fi)]


def _tex(o, fi):
    t = o.face_tex_ids[fi] if o.face_tex_ids and fi < len(o.face_tex_ids) else None
    return t if t is not None else o.global_tex_id if o.global_tex_id is not None else o.tex_id


def uneven(m):
    return m[0] < 1e-9 or m[1] * LIMIT < m[0]


def measure(o, ids=None):
    flat, maps, groups = {}, {}, {}
    for fi in range(len(o.faces)) if ids is None else sorted(ids):
        p = _flat(o, fi)
        if p is None:
            continue
        flat[fi] = p
        m = maps[fi] = _map(p, _uv3(o, fi))
        groups.setdefault(_tex(o, fi), []).append((m[0], p[1][0] * p[2][1], m[2] < 0, uneven(m)))
    ref = {}
    for t, rows in groups.items():
        rows = [r for r in rows if r[0] > 1e-9]
        rows = sorted([r for r in rows if not r[3]] or rows)
        total = sum(r[1] for r in rows)
        size = 0.125
        if total > 1e-12:
            run = 0.0
            for s, w, _n, _u in rows:
                run += w
                if run >= total * 0.5:
                    size = s
                    break
        neg = sum(r[1] for r in rows if r[2])
        ref[t] = (size, -1.0 if neg * 2 >= total else 1.0)
    return flat, maps, ref


def stretched(o, info=None):
    maps = (info or measure(o))[1]
    return set(fi for fi, m in maps.items() if uneven(m))


def _third(qa, qb, pa, pb, pc, sign):
    ex, ey = pb[0] - pa[0], pb[1] - pa[1]
    l2 = ex * ex + ey * ey
    gx, gy = pc[0] - pa[0], pc[1] - pa[1]
    u, v = (gx * ex + gy * ey) / l2, (gy * ex - gx * ey) / l2 * sign
    dx, dy = qb[0] - qa[0], qb[1] - qa[1]
    return qa[0] + u * dx - v * dy, qa[1] + u * dy + v * dx


def _fit(src, dst, w, turn=True):
    total = sum(w)
    if total <= 0:
        return None
    sx = sum(p[0] * k for p, k in zip(src, w)) / total
    sy = sum(p[1] * k for p, k in zip(src, w)) / total
    dx = sum(p[0] * k for p, k in zip(dst, w)) / total
    dy = sum(p[1] * k for p, k in zip(dst, w)) / total
    c = s = 0.0
    if turn:
        for p, q, k in zip(src, dst, w):
            ax, ay, bx, by = p[0] - sx, p[1] - sy, q[0] - dx, q[1] - dy
            c += k * (ax * bx + ay * by)
            s += k * (ax * by - ay * bx)
    l = math.hypot(c, s)
    c, s = (c / l, s / l) if l > 1e-12 else (1.0, 0.0)
    return lambda p: (dx + (p[0] - sx) * c - (p[1] - sy) * s, dy + (p[0] - sx) * s + (p[1] - sy) * c)


def unstretch(o, face_ids=None, only_bad=True, upright=False, units=0.0, like=None):
    if getattr(o, "is_domain", False) or not o.faces:
        return 0, 0
    info = measure(o)
    flat, _maps, ref = info
    if like:
        ref = dict(ref)
        ref.update(like)
    want = set(flat) if face_ids is None else set(face_ids) & set(flat)
    if only_bad and not units:
        want &= stretched(o, info)
    if not want:
        return 0, 0
    seen = {}
    spot = [seen.setdefault(tuple(int(round(c * 1000.0)) for c in v[:3]), i) for i, v in enumerate(o.verts)]
    by = {}
    for fi in flat:
        f = [spot[i] for i in o.faces[fi][:3]]
        for k in range(3):
            a, b = f[k], f[(k + 1) % 3]
            by.setdefault((min(a, b), max(a, b)), []).append(fi)
    norm = {fi: ME.face_normal(o, fi) for fi in flat}
    size = {t: (1.0 / units if units else r[0]) for t, r in ref.items()}

    def corners(fi):
        return [spot[i] for i in o.faces[fi][:3]]

    def edges(fi):
        f = corners(fi)
        return [(f[k], f[(k + 1) % 3]) for k in range(3)]

    def scaled(fi):
        k = size[_tex(o, fi)]
        return [(x * k, y * k) for x, y in flat[fi]]

    area = {fi: flat[fi][1][0] * flat[fi][2][1] for fi in flat}
    left = set(want)
    charts = []
    for seed in sorted(want, key=lambda fi: (-area[fi], fi)):
        if seed not in left:
            continue
        tex = _tex(o, seed)
        sign = ref[tex][1]
        at = {v: (p[0], p[1] * sign) for v, p in zip(corners(seed), scaled(seed))}
        mine = [seed]
        left.discard(seed)
        heap = []

        def look(fi):
            for a, b in edges(fi):
                for g in by[(min(a, b), max(a, b))]:
                    if g in left and _tex(o, g) == tex and len(by[(min(a, b), max(a, b))]) == 2:
                        d = _dot(norm[fi], norm[g])
                        if d >= BEND:
                            heapq.heappush(heap, (-d, g, a, b))
        look(seed)
        while heap:
            _d, g, a, b = heapq.heappop(heap)
            if g not in left:
                continue
            f = corners(g)
            p = dict(zip(f, scaled(g)))
            c = next((v for v in f if v != a and v != b), None)
            if c is None or a not in p or b not in p:
                continue
            put = at.get(c)
            if put is None:
                put = _third(at[a], at[b], p[a], p[b], p[c], sign)
            trial = {a: at[a], b: at[b], c: put}
            hi, lo, det = _map(scaled(g), [trial[v] for v in f])
            if hi > 1.18 or lo < 0.85 or det * sign <= 0:
                continue
            at[c] = put
            left.discard(g)
            mine.append(g)
            look(g)
        charts.append((mine, at, sign))

    known = {}
    for fi in flat:
        if fi not in want:
            known[fi] = dict(zip(corners(fi), _uv3(o, fi)))

    def stand(mine, at, sign):
        c = s = 0.0
        for fi in mine:
            n = norm[fi]
            up = (-n[1] * n[0], 1.0 - n[1] * n[1], -n[1] * n[2])
            f = corners(fi)
            p = flat[fi]
            a, b, g = (o.verts[i] for i in o.faces[fi][:3])
            e1 = _sub(b, a)
            x = _dot(up, e1) / p[1][0]
            e2 = _sub(g, a)
            y = (_dot(up, e2) - x * p[2][0]) / p[2][1]
            q = [at[v] for v in f]
            fx, fy = q[1][0] - q[0][0], q[1][1] - q[0][1]
            l = math.hypot(fx, fy) or 1.0
            fx, fy = fx / l, fy / l
            gx, gy = -fy * sign, fx * sign
            c += area[fi] * (x * fx + y * gx)
            s += area[fi] * (x * fy + y * gy)
        l = math.hypot(c, s)
        if l < 0.35 * sum(area[fi] for fi in mine):
            return False
        c, s = c / l, s / l
        for v, (x, y) in list(at.items()):
            at[v] = (-x * s + y * c, -(x * c + y * s))
        return True

    def touching(mine):
        rows = {}
        for fi in mine:
            for a, b in edges(fi):
                for g in by[(min(a, b), max(a, b))]:
                    if g in known and _tex(o, g) == _tex(o, fi):
                        w = math.dist(o.verts[a][:3], o.verts[b][:3]) * max(0.05, _dot(norm[fi], norm[g]))
                        rows.setdefault(owner.get(g, -1), []).append((a, b, g, w))
        return max(rows.values(), key=lambda r: sum(x[3] for x in r)) if rows else None

    owner = {}
    todo = list(range(len(charts)))
    while todo:
        best, where = None, None
        for i in todo:
            t = touching(charts[i][0])
            if t:
                w = sum(x[3] for x in t)
                if best is None or w > best:
                    best, where, row = w, i, t
        if where is None:
            where, row = max(todo, key=lambda i: sum(area[fi] for fi in charts[i][0])), None
        todo.remove(where)
        mine, at, sign = charts[where]
        fixed = False
        if upright:
            was = dict(at)
            fixed = stand(mine, at, sign)
            if fixed:
                f = corners(mine[0])
                r0, r1 = [was[v] for v in f], [at[v] for v in f]
                d0 = (r0[1][0] - r0[0][0]) * (r0[2][1] - r0[0][1]) - (r0[1][1] - r0[0][1]) * (r0[2][0] - r0[0][0])
                d1 = (r1[1][0] - r1[0][0]) * (r1[2][1] - r1[0][1]) - (r1[1][1] - r1[0][1]) * (r1[2][0] - r1[0][0])
                if d0 * d1 < 0:
                    for v, (x, y) in list(at.items()):
                        at[v] = (-x, y)
        if row:
            src = [at[v] for a, b, _g, _w in row for v in (a, b)]
            dst = [known[g][v] for a, b, g, _w in row for v in (a, b)]
            w = [x[3] for x in row for _ in (0, 1)]
        else:
            src = [at[v] for fi in mine for v in corners(fi)]
            dst = [q for fi in mine for q in _uv3(o, fi)]
            w = [area[fi] for fi in mine for _ in range(3)]
        move = _fit(src, dst, w, turn=not fixed)
        if move:
            for v in list(at):
                at[v] = move(at[v])
        for fi in mine:
            known[fi] = {v: at[v] for v in corners(fi)}
            owner[fi] = where

    ME._detach(o)
    pool = list(o.uv_points or [])
    rows = [ME.face_uv_indices(o, i) for i in range(len(o.faces))]
    for mine, at, _s in charts:
        slot = {}
        for v, q in at.items():
            slot[v] = len(pool)
            pool.append(q)
        for fi in mine:
            rows[fi] = tuple(slot[v] for v in corners(fi))
    o.uv_points = pool
    o.face_uvs = rows
    o.faces = [tuple(f[:3]) + rows[i] for i, f in enumerate(o.faces)]
    o.edited = True
    ME.compact_uvs(o)
    return len(want), len(charts)


def _sides(o, ids):
    flat = {fi for fi in ids if _flat(o, fi) is not None}
    seen = {}
    spot = [seen.setdefault(tuple(int(round(c * 1000.0)) for c in v[:3]), i) for i, v in enumerate(o.verts)]
    norm = {fi: ME.face_normal(o, fi) for fi in flat}
    by = {}
    for fi in flat:
        f = [spot[i] for i in o.faces[fi][:3]]
        for k in range(3):
            by.setdefault((min(f[k], f[(k + 1) % 3]), max(f[k], f[(k + 1) % 3])), []).append(fi)
    left = set(flat)
    out = []
    for seed in sorted(flat):
        if seed not in left:
            continue
        left.discard(seed)
        side, todo = [seed], [seed]
        while todo:
            fi = todo.pop()
            f = [spot[i] for i in o.faces[fi][:3]]
            for k in range(3):
                for g in by[(min(f[k], f[(k + 1) % 3]), max(f[k], f[(k + 1) % 3]))]:
                    if g in left and _tex(o, g) == _tex(o, seed) and _dot(norm[seed], norm[g]) > 0.999:
                        left.discard(g)
                        side.append(g)
                        todo.append(g)
        out.append((side, norm[seed]))
    return out


def _side_frame(o, side, n):
    if abs(n[1]) > 0.7:
        up = (0.0, 0.0, 1.0)
    else:
        up = (0.0, 1.0, 0.0)
    k = _dot(up, n)
    up = tuple(up[i] - n[i] * k for i in range(3))
    l = math.sqrt(_dot(up, up))
    up = tuple(c / l for c in up)
    right = (up[1] * n[2] - up[2] * n[1], up[2] * n[0] - up[0] * n[2], up[0] * n[1] - up[1] * n[0])
    pts = {v: (_dot(o.verts[v], right), -_dot(o.verts[v], up)) for fi in side for v in o.faces[fi][:3]}
    du = [0.0, 0.0]
    dv = [0.0, 0.0]
    for fi in side:
        f = o.faces[fi][:3]
        q = _uv3(o, fi)
        p = [pts[v] for v in f]
        ax, ay, bx, by = p[1][0] - p[0][0], p[1][1] - p[0][1], p[2][0] - p[0][0], p[2][1] - p[0][1]
        for j, d in ((0, du), (1, dv)):
            a, b = q[1][j] - q[0][j], q[2][j] - q[0][j]
            s = 1.0 if ax * by - ay * bx > 0 else -1.0
            d[0] += (a * by - b * ay) * s
            d[1] += (b * ax - a * bx) * s
    turned = abs(du[0]) + abs(dv[1]) < 0.5 * (abs(du[1]) + abs(dv[0]))
    if turned:
        pts = {v: (b, a) for v, (a, b) in pts.items()}
        du, dv = (du[1], du[0]), (dv[1], dv[0])
    fu, fv = du[0] < -1e-9, dv[1] < -1e-9
    return {v: (-a if fu else a, -b if fv else b) for v, (a, b) in pts.items()}


def fit_sides(o, face_ids=None, across=1.0, up=1.0, strips=True):
    if getattr(o, "is_domain", False) or not o.faces:
        return 0
    sides = _sides(o, range(len(o.faces)) if face_ids is None else set(face_ids) & set(range(len(o.faces))))
    if not sides:
        return 0
    maps = [(side, _side_frame(o, side, n)) for side, n in sides]
    ME._detach(o)
    pool = list(o.uv_points or [])
    rows = [ME.face_uv_indices(o, i) for i in range(len(o.faces))]
    for side, pts in maps:
        u0, v0 = min(p[0] for p in pts.values()), min(p[1] for p in pts.values())
        w = max(p[0] for p in pts.values()) - u0
        h = max(p[1] for p in pts.values()) - v0
        if w < 1e-6 or h < 1e-6:
            continue
        nu, nv = across, up
        if strips and w * 4.0 < h:
            nu = up * w / h
        elif strips and h * 4.0 < w:
            nv = across * h / w
        slot = {}
        for v, (a, b) in pts.items():
            slot[v] = len(pool)
            pool.append(((a - u0) / w * nu, (b - v0) / h * nv))
        for fi in side:
            rows[fi] = tuple(slot[v] for v in o.faces[fi][:3])
    o.uv_points = pool
    o.face_uvs = rows
    o.faces = [tuple(f[:3]) + tuple(rows[i]) for i, f in enumerate(o.faces)]
    o.edited = True
    ME.compact_uvs(o)
    return len(sides)


class UnstretchMixin(object):

    def fit_texture_dialog(self):
        if not self.us_targets():
            self.log("Fit texture to sides: select an object, or some of its faces, first.")
            return
        vals = self._form("Fit texture to sides", [
            (None, "Puts the whole picture on every flat side, so nothing\n"
                   "is cut off. Good for doors, signs and paintings.\n"
                   "In face mode (Tab) only the picked faces change.", "note", None, None),
            ("across", "Times across", "float", 1.0, None),
            ("up", "Times up", "float", 1.0, None),
            ("thin", "Thin sides", "choice", "a strip of the picture", ("a strip of the picture", "the whole picture")),
        ])
        if vals:
            self.fit_texture(max(0.01, float(vals["across"] or 1.0)), max(0.01, float(vals["up"] or 1.0)),
                             vals["thin"] == "a strip of the picture")

    def fit_texture(self, across=1.0, up=1.0, strips=True):
        rows = self.us_targets()
        if not rows:
            self.log("Fit texture to sides: select an object, or some of its faces, first.")
            return 0
        self.push_undo("fit texture to sides")
        n = 0
        for o, ids, _bad in rows:
            n += fit_sides(o, ids, across, up, strips)
            rec = (getattr(self.doc, "prim_params", None) or {}).get(o.name)
            if rec and ids is None and across == up == 1.0:
                self.prim_remember(o, rec["kind"], dict(rec["vals"], texsize=0.0))
        if not n:
            self._undo.pop()
            self.log("Fit texture to sides: no faces there.")
            return 0
        self._em_changed(rows[0][0], "Fitted the texture on %d side(s)." % n, also=[r[0] for r in rows])
        self.build_inspector()
        return n

    def us_opts(self):
        m = self._load_cfg_value("unstretch", {}, want=dict) or {}
        return dict(upright=bool(m.get("upright", True)))

    def us_auto(self):
        if getattr(self, "_us_auto", None) is None:
            self._us_auto = bool(self._load_cfg_value("unstretch_auto", False))
        return self._us_auto

    def us_targets(self):
        pick = [e for e in self.selected_entities() if isinstance(e, (core.EdObject, core.EdActorMesh))
                and e.faces and not getattr(e, "is_domain", False)]
        if getattr(self, "face_mode", False):
            o, ids = self.em_object(), self.em_ids()
            if ids:
                return [(e, i, False) for e, i in self.face_parts()]
            if o is not None:
                return [(o, None, True)]
        if getattr(self, "vert_mode", False):
            o, ids = self.vm_object(), self.vm_ids()
            if o is not None:
                from wr_vertmode import faces_touching
                return [(o, faces_touching(o, ids) if ids else None, True)]
        return [(o, None, True) for o in pick]

    def unstretch_cmd(self, every=None, upright=None, units=0.0):
        rows = self.us_targets()
        if not rows:
            self.log("Fix stretched texture: select an object, or some of its faces, first.")
            return 0
        if upright is None:
            upright = self.us_opts()["upright"]
        self.push_undo("fix stretched texture")
        n = k = 0
        for o, ids, bad in rows:
            a, b = unstretch(o, ids, only_bad=(bad if every is None else not every), upright=upright, units=units)
            n += a
            k += b
        if not n:
            self._undo.pop()
            self.log("Fix stretched texture: nothing there is stretched.")
            return 0
        self._em_changed(rows[0][0], "Fixed the texture on %d face(s), laid out in %d piece(s)." % (n, k),
                         also=[r[0] for r in rows])
        self.build_inspector()
        return n

    def us_after_move(self, o, base):
        if not self.us_auto() or getattr(o, "is_domain", False) or len(base) != len(o.verts):
            return 0
        ids = {i for i, (a, b) in enumerate(zip(base, o.verts)) if a != b}
        if not ids or len(ids) == len(base):
            return 0
        from wr_vertmode import faces_touching
        near = faces_touching(o, ids)
        now, o.verts = o.verts, list(base)
        try:
            _f, old, like = measure(o, near)
        finally:
            o.verts = now
        _f, new, _r = measure(o, near)
        bad = set()
        for fi, (hi, lo, _d) in new.items():
            was = old.get(fi)
            if was is None or any(abs(math.log(max(a, 1e-9) / max(b, 1e-9))) > math.log(LIMIT)
                                  for a, b in ((hi, was[0]), (lo, was[1]))):
                bad.add(fi)
        return unstretch(o, bad, only_bad=False, upright=self.us_opts()["upright"], like=like)[0] if bad else 0

    def unstretch_dialog(self):
        if not self.us_targets():
            self.log("Fix stretched texture: select an object, or some of its faces, first.")
            return
        vals = self._form("Fix stretched texture", [
            (None, "Lays the faces out flat at the normal texture size, so\n"
                   "nothing is pulled long or squeezed. Faces that join\n"
                   "smoothly stay joined; a seam can show at a sharp edge.\n\n"
                   "The original levels scale many textures unevenly on\n"
                   "purpose. There, pick the faces to fix first (Tab).", "note", None, None),
            ("every", "Which faces", "choice", "only the stretched ones", ("only the stretched ones", "all of them")),
            ("turn", "Texture direction", "choice",
             "upright" if self.us_opts()["upright"] else "follow the faces next to it",
             ("upright", "follow the faces next to it")),
            ("units", "Texture size in units (0 = keep)", "float", 0.0, None),
        ])
        if not vals:
            return
        up = vals["turn"] == "upright"
        self._save_cfg_value("unstretch", {"upright": up})
        self.unstretch_cmd(every=vals["every"] == "all of them", upright=up, units=max(0.0, float(vals["units"] or 0.0)))