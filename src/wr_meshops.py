import math

import wr_lgedit_core as core
import wr_meshedit as ME
import wr_vertmode as VM

LISTS = ("verts", "faces", "face_uvs", "face_tex_ids", "face_tex2", "lm_face_uvs", "uv_points", "lm_uv_points")


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def mul(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def size(a):
    return math.sqrt(dot(a, a))


def unit(a, other=(0.0, 1.0, 0.0)):
    n = size(a)
    return mul(a, 1.0 / n) if n > 1e-12 else other


def lerp(a, b, t):
    return tuple(a[k] + (b[k] - a[k]) * t for k in range(len(a)))


def mean(pts):
    n = float(len(pts))
    return tuple(sum(p[k] for p in pts) / n for k in range(3))


def turn(p, axis, ang):
    c, s = math.cos(ang), math.sin(ang)
    d = dot(axis, p) * (1.0 - c)
    x = cross(axis, p)
    return tuple(p[k] * c + x[k] * s + axis[k] * d for k in range(3))


def keep(o):
    return {a: (list(getattr(o, a)) if getattr(o, a, None) else getattr(o, a, None)) for a in LISTS}, o.edited


def put_back(o, saved):
    for a, v in saved[0].items():
        if hasattr(o, a):
            setattr(o, a, v)
    o.edited = saved[1]


def open_up(o):
    ME._detach(o)
    if getattr(o, "lm_uv_points", None):
        o.lm_uv_points = list(o.lm_uv_points)
    if not isinstance(o.uv_points, list):
        o.uv_points = list(o.uv_points or [])
    return ME._face_count_lists(o)


def new_vert(o, p):
    o.verts.append((float(p[0]), float(p[1]), float(p[2])))
    return len(o.verts) - 1


def corner_uvs(o, fi, lists):
    uv = [ME.uv_of(o, k) for k in ME.face_uv_indices(o, fi)]
    lm = None
    pool = getattr(o, "lm_uv_points", None) or []
    if "lm_face_uvs" in lists and o.lm_face_uvs[fi] is not None:
        ks = list(o.lm_face_uvs[fi])[:3]
        if len(ks) == 3 and all(k is not None and 0 <= k < len(pool) for k in ks):
            lm = [tuple(pool[k]) for k in ks]
    return uv, lm


def put_face(o, lists, tri, src, uv=None, lm=None, at=None):
    ks = None
    if uv is not None:
        ks = tuple(range(len(o.uv_points), len(o.uv_points) + 3))
        o.uv_points.extend((float(u[0]), float(u[1])) for u in uv)
    if at is None:
        at = ME._append_face(o, tri, src, lists, ks)
    else:
        if ks is None:
            ks = ME.face_uv_indices(o, at)
        o.faces[at] = tuple(tri) + tuple(ks)
        if "face_uvs" in lists:
            o.face_uvs[at] = tuple(ks)
    if lm is not None and "lm_face_uvs" in lists:
        n = len(o.lm_uv_points)
        o.lm_uv_points.extend((float(u[0]), float(u[1])) for u in lm)
        o.lm_face_uvs[at] = (n, n + 1, n + 2)
    return at


def weights(a, b, c, p):
    u, v, w = sub(b, a), sub(c, a), sub(p, a)
    uu, uv, vv, wu, wv = dot(u, u), dot(u, v), dot(v, v), dot(w, u), dot(w, v)
    d = uu * vv - uv * uv
    if abs(d) < 1e-14:
        return 1.0, 0.0, 0.0
    s, t = (vv * wu - uv * wv) / d, (uu * wv - uv * wu) / d
    return 1.0 - s - t, s, t


def mix(vals, w):
    return tuple(vals[0][k] * w[0] + vals[1][k] * w[1] + vals[2][k] * w[2] for k in (0, 1))


def edge_users(o, c):
    out = {}
    for fi, f in enumerate(o.faces):
        for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
            out.setdefault((c[a], c[b]), []).append(fi)
    return out


def tri_normals(o):
    return [ME.face_normal(o, i) for i in range(len(o.faces))]


def area2(pts):
    s = (0.0, 0.0, 0.0)
    p0 = pts[0]
    for i in range(1, len(pts) - 1):
        s = add(s, cross(sub(pts[i], p0), sub(pts[i + 1], p0)))
    return s


class Loop(object):

    def __init__(self, o, ids, src):
        self.ids = ids
        self.src = src
        self.pts = [o.verts[i] for i in ids]
        self.centre = mean(self.pts)
        self.length = sum(math.dist(self.pts[i], self.pts[i - 1]) for i in range(len(ids)))


class End(object):

    def __init__(self, loops, normal, faces=()):
        self.loops = sorted(loops, key=lambda l: -l.length)
        self.normal = normal
        self.faces = set(faces)
        self.centre = self.loops[0].centre

    def edges(self):
        return sum(len(l.ids) for l in self.loops)


def chain(o, c, edges):
    nxt = {}
    for a, b, s in edges:
        nxt.setdefault(c[a], []).append((a, c[b], s))
    loops = []
    while nxt:
        first = next(iter(nxt))
        ids, src, cur, closed = [], [], first, False
        while cur in nxt:
            a, b, s = nxt[cur].pop()
            if not nxt[cur]:
                del nxt[cur]
            ids.append(a)
            src.append(s)
            cur = b
            if cur == first:
                closed = True
                break
        if closed and len(ids) >= 3:
            loops.append(Loop(o, ids, src))
    return loops


def face_pieces(o, ids, c):
    by = {}
    for fi in ids:
        for v in o.faces[fi][:3]:
            by.setdefault(c[v], []).append(fi)
    left, out = set(ids), []
    while left:
        s = left.pop()
        g, st = {s}, [s]
        while st:
            for v in o.faces[st.pop()][:3]:
                for n in by[c[v]]:
                    if n in left:
                        left.discard(n)
                        g.add(n)
                        st.append(n)
        out.append(g)
    return out


def region_end(o, ids, c=None, users=None):
    c = c or VM.canon(o)
    users = users or edge_users(o, c)
    ids = set(ids)
    edges = []
    for fi in sorted(ids):
        f = o.faces[fi]
        for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
            back = users.get((c[b], c[a]), ())
            if any(g in ids for g in back):
                continue
            edges.append((a, b, next((g for g in back if g not in ids), fi)))
    loops = chain(o, c, edges)
    if not loops:
        return None
    return End(loops, ME.region_normal(o, ids), ids)


def open_loops(o, ids=None, c=None):
    c = c or VM.canon(o)
    keys = None if ids is None else set(c[i] for i in ids)
    edges = [(b, a, fi) for a, b, fi in VM.open_edges(o)
             if keys is None or (c[a] in keys and c[b] in keys)]
    return chain(o, c, edges)


def loop_out(o, loop):
    away, face = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
    n = len(loop.ids)
    for i in range(n):
        a, b = loop.pts[i], loop.pts[(i + 1) % n]
        f = o.faces[loop.src[i]]
        third = max((o.verts[v] for v in f[:3]), key=lambda p: size(cross(sub(p, a), unit(sub(b, a)))))
        away = add(away, sub(mul(add(a, b), 0.5), third))
        face = add(face, ME.face_normal(o, loop.src[i]))
    away = unit(away)
    axis = unit(area2(loop.pts), away)
    d = dot(away, axis)
    if abs(d) > 0.3:
        return axis if d > 0 else mul(axis, -1.0)
    return unit(face, axis)


def loop_ends(o, loops):
    left, out = sorted(loops, key=lambda l: -l.length), []
    while left:
        a = left.pop(0)
        near = [l for l in left if math.dist(l.centre, a.centre) < 0.05 * a.length]
        left = [l for l in left if not any(l is x for x in near)]
        out.append(End([a] + near, loop_out(o, a)))
    return out


def flat_regions(o, c, users):
    ns = tri_normals(o)
    left, out = set(range(len(o.faces))), []
    while left:
        s = left.pop()
        g, st = {s}, [s]
        while st:
            f = o.faces[st.pop()]
            for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
                for n in users.get((c[b], c[a]), ()):
                    if n in left and dot(ns[n], ns[s]) > 0.9999:
                        left.discard(n)
                        g.add(n)
                        st.append(n)
        out.append(g)
    return out


def likely_ends(o):
    c = VM.canon(o)
    users = edge_users(o, c)
    ends = loop_ends(o, open_loops(o, None, c))
    for g in flat_regions(o, c, users):
        if len(g) < len(o.faces):
            e = region_end(o, g, c, users)
            if e is not None:
                ends.append(e)
    if not ends:
        return []
    most = max(e.edges() for e in ends)
    return [e for e in ends if e.edges() >= most * 0.5]


def facing_pair(a_ends, b_ends):
    best = None
    for a in a_ends:
        for b in b_ends:
            d = sub(b.centre, a.centre)
            far = size(d)
            look = 0.0
            if far > 1e-9:
                look = min(dot(a.normal, d) / far, 0.0) + min(-dot(b.normal, d) / far, 0.0)
            score = far * (1.0 - 2.0 * look) + (0.0 if len(a.loops) == len(b.loops) else 1e9)
            if best is None or score < best[0]:
                best = (score, a, b)
    return (best[1], best[2]) if best else None


def params(pts):
    n, out, s = len(pts), [0.0], 0.0
    for i in range(n):
        s += math.dist(pts[i], pts[(i + 1) % n])
        out.append(s)
    return [x / s for x in out] if s > 1e-12 else [i / float(n) for i in range(n + 1)]


def sample(pts, ts, t):
    t %= 1.0
    lo, hi = 0, len(pts)
    while hi - lo > 1:
        m = (lo + hi) // 2
        if ts[m] <= t:
            lo = m
        else:
            hi = m
    w = ts[lo + 1] - ts[lo]
    return lerp(pts[lo], pts[(lo + 1) % len(pts)], (t - ts[lo]) / w if w > 1e-12 else 0.0)


class Path(object):

    def __init__(self, a, na, b, nb, curve):
        self.a, self.b = a, b
        end = mul(nb, -1.0)
        d = math.dist(a, b)
        ang = math.acos(max(-1.0, min(1.0, dot(na, end))))
        k = 4.0 * math.tan(ang / 4.0) / (2.0 * math.sin(ang / 2.0)) if ang > 1e-3 else 1.0
        self.ta, self.tb = mul(na, d * k * curve), mul(end, d * k * curve)
        self.curve = curve
        self.steps = 96
        cur, self.turns = na, [[]]
        for i in range(1, self.steps + 1):
            t = i / float(self.steps)
            to = end if i == self.steps else self.dir(t) if curve > 0 else unit(lerp(na, end, t), cur)
            if to is None:
                to = cur
            x = cross(cur, to)
            s, co = size(x), dot(cur, to)
            row = list(self.turns[-1])
            if s > 1e-9:
                row = self.join(row, mul(x, 1.0 / s), math.atan2(s, co))
            elif co < 0:
                side = cross(cur, sub(b, a))
                if size(side) < 1e-6:
                    side = cross(cur, (0.0, 1.0, 0.0) if abs(cur[1]) < 0.9 else (1.0, 0.0, 0.0))
                row = self.join(row, unit(side), math.pi)
            self.turns.append(row)
            cur = to

    @staticmethod
    def join(m, axis, ang):
        cols = m or [(1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)]
        return [turn(v, axis, ang) for v in cols]

    def dir(self, t):
        d = tuple((6 * t * t - 6 * t) * (self.a[k] - self.b[k]) + (3 * t * t - 4 * t + 1) * self.ta[k]
                  + (3 * t * t - 2 * t) * self.tb[k] for k in range(3))
        return unit(d) if size(d) > 1e-6 * (math.dist(self.a, self.b) + 1e-9) else None

    def at(self, t):
        if self.curve <= 0:
            return lerp(self.a, self.b, t)
        t2, t3 = t * t, t * t * t
        return tuple((2 * t3 - 3 * t2 + 1) * self.a[k] + (t3 - 2 * t2 + t) * self.ta[k]
                     + (3 * t2 - 2 * t3) * self.b[k] + (t3 - t2) * self.tb[k] for k in range(3))

    def spin(self, p, t, back=False):
        m = self.turns[int(round(t * self.steps))]
        if not m:
            return p
        if back:
            return (dot(m[0], p), dot(m[1], p), dot(m[2], p))
        return tuple(m[0][k] * p[0] + m[1][k] * p[1] + m[2][k] * p[2] for k in range(3))


def line_up(pa, pb, twist):
    ra = sum(size(p) for p in pa) / len(pa) or 1.0
    rb = sum(size(p) for p in pb) / len(pb) or 1.0
    qa, qb = [mul(p, 1.0 / ra) for p in pa], [mul(p, 1.0 / rb) for p in pb]
    na, nb = len(qa), len(qb)
    best = None
    ta = params(qa)
    for s in range(nb):
        r = qb[s:] + qb[:s]
        if na == nb:
            cost = sum(math.dist(qa[i], r[i]) ** 2 for i in range(na))
        else:
            tb = params(r)
            cost = sum(math.dist(qa[i], sample(r, tb, ta[i])) ** 2 for i in range(na))
        if best is None or cost < best[0] - 1e-9:
            best = (cost, s)
    return (best[1] + int(twist)) % nb


def bridge_loops(o, lists, la, lb, na, nb, steps, curve, twist, scale):
    ids_a = list(la.ids)
    ids_b = list(reversed(lb.ids))
    pa = [o.verts[i] for i in ids_a]
    pb = [o.verts[i] for i in ids_b]
    ca, cb = mean(pa), mean(pb)
    if math.dist(ca, cb) < 1e-6:
        return []
    path = Path(ca, na, cb, nb, curve)
    off_a = [sub(p, ca) for p in pa]
    off_b = [path.spin(sub(p, cb), 1.0, True) for p in pb]
    s = line_up(off_a, off_b, twist)
    ids_b, off_b = ids_b[s:] + ids_b[:s], off_b[s:] + off_b[:s]
    a_n, b_n = len(ids_a), len(ids_b)
    ta, tb = params(off_a), params(off_b)
    n = max(a_n, b_n)
    if a_n == b_n:
        ts, va, vb = ta, off_a, off_b
        tb = ta
    elif a_n > b_n:
        ts, va, vb = ta, off_a, [sample(off_b, tb, t) for t in ta[:-1]]
    else:
        ts, va, vb = tb, [sample(off_a, ta, t) for t in tb[:-1]], off_b
    rings = [(ids_a, ta)]
    for k in range(1, steps + 1):
        t = k / float(steps + 1)
        at = path.at(t)
        ring = []
        for i in range(n):
            if curve > 0:
                p = path.spin(lerp(va[i], vb[i], t), t)
            else:
                p = lerp(va[i], path.spin(vb[i], 1.0), t)
            ring.append(new_vert(o, add(at, p)))
        rings.append((ring, ts))
    rings.append((ids_b, tb))
    around = max(1.0, round((la.length + lb.length) * 0.5 * scale))
    v = [0.0]
    cen = [mean([o.verts[i] for i in r[0]]) for r in rings]
    for k in range(1, len(rings)):
        v.append(v[-1] + math.dist(cen[k], cen[k - 1]) * scale)
    made = []
    src = la.src
    for k in range(len(rings) - 1):
        (r0, t0), (r1, t1) = rings[k], rings[k + 1]
        n0, n1 = len(r0), len(r1)
        i = j = 0
        while i < n0 or j < n1:
            face = src[min(len(src) - 1, int(t0[min(i, n0)] * len(src)))]
            uv0, uv1 = (t0[i] * around, v[k]), (t1[j] * around, v[k + 1])
            p0, p1 = r0[i % n0], r1[j % n1]
            step_i = None
            if n0 == n1:
                i2, j2 = r0[(i + 1) % n0], r1[(j + 1) % n1]
                u2, w2 = (t0[i + 1] * around, v[k]), (t1[j + 1] * around, v[k + 1])
                if math.dist(o.verts[p0], o.verts[j2]) <= math.dist(o.verts[i2], o.verts[p1]) + 1e-6:
                    made.append(put_face(o, lists, (p0, i2, j2), face, (uv0, u2, w2)))
                    made.append(put_face(o, lists, (p0, j2, p1), face, (uv0, w2, uv1)))
                else:
                    made.append(put_face(o, lists, (p0, i2, p1), face, (uv0, u2, uv1)))
                    made.append(put_face(o, lists, (i2, j2, p1), face, (u2, w2, uv1)))
                i += 1
                j += 1
                continue
            if i >= n0:
                step_i = False
            elif j >= n1:
                step_i = True
            else:
                step_i = t0[i] + t0[i + 1] <= t1[j] + t1[j + 1]
            if step_i:
                made.append(put_face(o, lists, (p0, r0[(i + 1) % n0], p1), face,
                                     (uv0, (t0[i + 1] * around, v[k]), uv1)))
                i += 1
            else:
                made.append(put_face(o, lists, (p0, r1[(j + 1) % n1], p1), face,
                                     (uv0, (t1[j + 1] * around, v[k + 1]), uv1)))
                j += 1
    return made


def bridge(o, a, b, steps=0, curve=0.0, twist=0):
    if len(a.loops) != len(b.loops):
        return ("One end has %d outline(s) and the other %d. A hollow end only fits a hollow end: open the solid "
                "one first, or fill the hollow one." % (len(a.loops), len(b.loops)))
    if a.faces & b.faces:
        return "The two ends share faces: pick two separate ends."
    lists = open_up(o)
    near = set(s for l in a.loops + b.loops for s in l.src)
    scale = ME.uv_scale_estimate(o, near)
    made = []
    for la, lb in zip(a.loops, b.loops):
        made += bridge_loops(o, lists, la, lb, a.normal, b.normal, int(max(0, min(64, steps))),
                             max(0.0, float(curve)), twist, scale)
    if not made:
        return "Those two ends are in the same place."
    n = len(o.faces)
    drop = a.faces | b.faces
    if drop:
        kept = [i for i in range(n) if i not in drop]
        where = {f: k for k, f in enumerate(kept)}
        ME.delete_faces_generic(o, drop)
        made = [where[f] for f in made]
    o.edited = True
    return set(made)


def picked_ends(o, faces=None, verts=None):
    c = VM.canon(o)
    users = edge_users(o, c)
    if verts is not None:
        keys = set(c[i] for i in verts)
        loops = open_loops(o, verts, c)
        if loops:
            ends = loop_ends(o, loops)
            if len(ends) == 2:
                return ends
        faces = set(fi for fi, f in enumerate(o.faces) if all(c[v] in keys for v in f[:3]))
    out = []
    for g in face_pieces(o, faces or (), c):
        if len(g) == 1:
            g = ME.flat_side(o, g)
        e = region_end(o, g, c, users)
        if e is not None and not any(e.faces & x.faces for x in out):
            out.append(e)
    return out


def quad_at(o, c, users, ns, fi, a, b):
    f = o.faces[fi][:3]
    k = next((j for j in range(3) if c[f[j]] == a and c[f[(j + 1) % 3]] == b), None)
    if k is None:
        return None
    x, y, z = f[k], f[(k + 1) % 3], f[(k + 2) % 3]
    P = o.verts
    best = None
    for side in (0, 1):
        p, q = (y, z) if side == 0 else (z, x)
        other = [g for g in users.get((c[q], c[p]), ()) if g != fi]
        if len(other) != 1 or len(users.get((c[p], c[q]), ())) != 1:
            continue
        g = other[0]
        w = next((v for v in o.faces[g][:3] if c[v] not in (c[p], c[q])), None)
        if w is None:
            continue
        quad = (x, y, w, z) if side == 0 else (x, y, z, w)
        pts = [P[i] for i in quad]
        score = 4.0 * max(0.0, 1.0 - dot(ns[fi], ns[g]))
        ok = True
        for i in range(4):
            u, v = sub(pts[i - 1], pts[i]), sub(pts[(i + 1) % 4], pts[i])
            lu, lv = size(u), size(v)
            if lu < 1e-9 or lv < 1e-9 or dot(cross(v, u), add(ns[fi], ns[g])) <= 1e-9 * lu * lv:
                ok = False
                break
            score += abs(dot(u, v)) / (lu * lv)
        if ok and score < 1.6 and (best is None or score < best[0]):
            best = (score, g, quad)
    return best


def loop_cut(o, ids, cuts=1):
    cuts = int(max(1, min(32, cuts)))
    c = VM.canon(o)
    keys = set(c[i] for i in ids)
    users = edge_users(o, c)
    ns = tri_normals(o)
    start = sorted((a, b) for a, b in users if a in keys and b in keys and ((b, a) not in users or a < b))
    solid = []
    for a, b in start:
        two = list(users.get((a, b), ())) + list(users.get((b, a), ()))
        if len(two) == 2 and dot(ns[two[0]], ns[two[1]]) > 0.9999:
            q = [quad_at(o, c, users, ns, two[0], *((a, b) if k == 0 else (b, a))) for k in (0, 1)]
            if not any(q):
                continue
        solid.append((a, b))
    if not solid:
        return "Loop cut: pick the two ends of an edge that runs across the strip (not a diagonal)."
    pick = solid[0] if len(solid) == 1 else max(
        solid, key=lambda e: math.dist(o.verts[e[0]], o.verts[e[1]]))
    used, jobs = set(), []
    work = [(f, pick) for f in users.get(pick, ())] + [(f, (pick[1], pick[0]))
                                                       for f in users.get((pick[1], pick[0]), ())]
    while work:
        fi, (a, b) = work.pop()
        if fi in used:
            continue
        q = quad_at(o, c, users, ns, fi, a, b)
        if q is None or q[1] in used:
            used.add(fi)
            f = o.faces[fi][:3]
            k = next(j for j in range(3) if c[f[j]] == a and c[f[(j + 1) % 3]] == b)
            jobs.append((fi, None, (f[k], f[(k + 1) % 3], f[(k + 2) % 3])))
            continue
        _s, g, quad = q
        used.update((fi, g))
        jobs.append((fi, g, quad))
        far = (c[quad[2]], c[quad[3]])
        work += [(h, (far[1], far[0])) for h in users.get((far[1], far[0]), ()) if h not in used]
        work += [(h, far) for h in users.get(far, ()) if h not in used]
    lists = open_up(o)
    pts = {}

    def row(x, y):
        k = (min(c[x], c[y]), max(c[x], c[y]))
        if k not in pts:
            p, q = o.verts[k[0]], o.verts[k[1]]
            pts[k] = [new_vert(o, lerp(p, q, (i + 1) / float(cuts + 1))) for i in range(cuts)]
        r = pts[k] if c[x] == k[0] else pts[k][::-1]
        return [x] + r + [y]

    def spread(p, q):
        return [lerp(p, q, i / float(cuts + 1)) for i in range(cuts + 2)]
    for fi, g, q in jobs:
        vals = {}
        for f in (fi,) if g is None else (g, fi):
            uv, lm = corner_uvs(o, f, lists)
            for k, v in enumerate(o.faces[f][:3]):
                vals[c[v]] = (uv[k], lm[k] if lm else None)
        has = all(vals[c[v]][1] is not None for v in q)

        def rows(x, y):
            x, y = vals[c[x]], vals[c[y]]
            return spread(x[0], y[0]), (spread(x[1], y[1]) if has else None)
        X, (ux, lx) = row(q[0], q[1]), rows(q[0], q[1])
        slots = [fi] + ([g] if g is not None else [])
        src = fi
        if g is None:
            uz, lz = vals[c[q[2]]]
            tris = [((X[i], X[i + 1], q[2]), (ux[i], ux[i + 1], uz), (lx[i], lx[i + 1], lz) if has else None)
                    for i in range(cuts + 1)]
        else:
            D, (ud, ld) = row(q[3], q[2]), rows(q[3], q[2])
            tris = []
            for i in range(cuts + 1):
                tris.append(((X[i], X[i + 1], D[i + 1]), (ux[i], ux[i + 1], ud[i + 1]),
                             (lx[i], lx[i + 1], ld[i + 1]) if has else None))
                tris.append(((X[i], D[i + 1], D[i]), (ux[i], ud[i + 1], ud[i]),
                             (lx[i], ld[i + 1], ld[i]) if has else None))
        for t, uv, lm in tris:
            put_face(o, lists, t, src, uv, lm, slots.pop(0) if slots else None)
    ME.compact_uvs(o)
    o.edited = True
    return set(i for r in pts.values() for i in r)


def seen_edges(o, c, users, ns, limit=0.9995):
    out, flat, best = set(), {}, {}
    for (a, b), fs in users.items():
        k = (a, b) if a < b else (b, a)
        if k in out or k in flat:
            continue
        back = users.get((b, a), ())
        out.add(k)
        if len(fs) != 1 or len(back) != 1 or dot(ns[fs[0]], ns[back[0]]) <= limit:
            continue
        x, y = (next((c[v] for v in o.faces[f][:3] if c[v] not in (a, b)), None) for f in (fs[0], back[0]))
        if x is None or y is None:
            continue
        P = [o.verts[v] for v in (a, y, b, x)]
        score = 0.0
        for i in range(4):
            u, v = sub(P[i - 1], P[i]), sub(P[(i + 1) % 4], P[i])
            score += abs(dot(u, v)) / max(1e-12, size(u) * size(v))
        if score < 1.6:
            flat[k] = (score, fs[0], back[0])
            for f in (fs[0], back[0]):
                best[f] = min(best.get(f, 9.0), score)
    for k, (score, f, g) in flat.items():
        if score <= best[f] + 1e-6 and score <= best[g] + 1e-6:
            out.discard(k)
    return out


def edge_loop(o, ids):
    c = VM.canon(o)
    users = edge_users(o, c)
    seen = seen_edges(o, c, users, tri_normals(o))
    keys = set(c[i] for i in ids)
    near = {}
    for a, b in seen:
        near.setdefault(a, []).append(b)
        near.setdefault(b, []).append(a)
    got = [e for e in seen if e[0] in keys and e[1] in keys]
    if not got:
        return None
    fan = {}
    for f in o.faces:
        for k in range(3):
            fan.setdefault(c[f[k]], {})[c[f[(k + 1) % 3]]] = c[f[(k + 2) % 3]]

    def across(a, b):
        ring, cur = [], a
        while cur in fan.get(b, ()) and len(ring) <= len(fan[b]):
            if (min(b, cur), max(b, cur)) in seen:
                ring.append(cur)
            cur = fan[b][cur]
            if cur == a:
                return ring[2] if len(ring) == 4 else None
        return None
    done, stack = set(got), []
    for a, b in got:
        stack += [(a, b), (b, a)]
    while stack:
        a, b = stack.pop()
        d = unit(sub(o.verts[b], o.verts[a]))
        n = across(a, b)
        best = None if n is None else (1.0, n)
        for n in near.get(b, ()) if best is None else ():
            if n == a:
                continue
            k = dot(d, unit(sub(o.verts[n], o.verts[b])))
            if k > 0.6 and (best is None or k > best[0]):
                best = (k, n)
        if best:
            e = (min(b, best[1]), max(b, best[1]))
            if e not in done:
                done.add(e)
                stack.append((b, best[1]))
    return VM.stacked(o, set(v for e in done for v in e))


def bevel(o, edges, width, segments=1):
    width = float(width)
    segments = int(max(1, min(12, segments)))
    if width <= 0:
        return "Bevel: the width must be more than 0."
    c = VM.canon(o)
    users = edge_users(o, c)
    ns = tri_normals(o)
    E = set()
    for a, b in edges:
        f, g = users.get((a, b), ()), users.get((b, a), ())
        if len(f) == 1 and len(g) == 1 and dot(ns[f[0]], ns[g[0]]) < 0.985:
            E.add((min(a, b), max(a, b)))
    if not E:
        return "Bevel: no sharp edge with a face on both sides is picked."
    P = [tuple(v) for v in o.verts]
    at = {}
    for fi, f in enumerate(o.faces):
        for k in range(3):
            at.setdefault(c[f[k]], []).append((fi, k))
    ends, corner, extra, caps = {}, {}, [], []

    def is_bev(a, b):
        return (min(a, b), max(a, b)) in E
    for v in sorted(set(x for e in E for x in e)):
        span = {}
        for fi, _k in at[v]:
            t = [c[x] for x in o.faces[fi][:3]]
            j = t.index(v)
            if t[(j + 1) % 3] in span:
                return "Bevel: faces overlap at one of those corners, so it cannot be bevelled."
            span[t[(j + 1) % 3]] = (fi, t[(j + 2) % 3])
        stops = set(b for _f, b in span.values())
        begin = [a for a in span if a not in stops]
        closed = not begin
        if len(begin) > 1:
            return "Bevel: two separate surfaces meet at one of those corners, so it cannot be bevelled."
        first = begin[0] if begin else next(a for a in span if is_bev(v, a))
        fan, cur = [], first
        while cur in span and len(fan) < len(span):
            fi, b = span[cur]
            fan.append((cur, fi, b))
            cur = b
            if cur == first:
                break
        if len(fan) != len(span):
            return "Bevel: two separate surfaces meet at one of those corners, so it cannot be bevelled."
        groups = []
        for a, fi, b in fan:
            if groups and not is_bev(v, a) and dot(ns[groups[-1][1][-1]], ns[fi]) > 0.9995:
                groups[-1][1].append(fi)
                groups[-1][2] = b
            else:
                groups.append([a, [fi], b])
        p = P[v]
        slide = {}
        info = []
        for a, fs, b in groups:
            n = unit(tuple(sum(ns[f][k] for f in fs) for k in range(3)))
            dl, dr = unit(sub(P[a], p)), unit(sub(P[b], p))
            ang = 0.0
            for f in fs:
                t = [c[x] for x in o.faces[f][:3]]
                j = t.index(v)
                u, w = unit(sub(P[t[(j + 1) % 3]], p)), unit(sub(P[t[(j + 2) % 3]], p))
                ang += math.acos(max(-1.0, min(1.0, dot(u, w))))
            bl, br = is_bev(v, a), is_bev(v, b)
            info.append((a, fs, b, n, dl, dr, ang, bl, br))
            if bl != br:
                if not 0.15 < ang < math.pi - 0.05:
                    if ang >= math.pi - 0.05:
                        return ("Bevel: at one corner the edge ends in the middle of a side. Pick the edge up to the "
                                "next corner (Edge loop does that).")
                    return "Bevel: one corner is too sharp for that."
                ray = b if bl else a
                slide[ray] = max(slide.get(ray, 0.0), width / math.sin(ang))
        spot = {}

        def vert(q):
            k = tuple(round(x, 5) for x in q)
            if k not in spot:
                spot[k] = q
            return ("n", v, k)

        def slid(ray):
            if ray not in slide:
                return None
            if slide[ray] >= math.dist(P[ray], p) * (0.4999 if ray in ends_near(E, ray, v) else 0.9999):
                return "wide"
            return vert(add(p, mul(unit(sub(P[ray], p)), slide[ray])))

        def ends_near(es, ray, me):
            return (ray,) if any(ray in e and me not in e for e in es) else ()
        poly = []
        mids = {}
        for i, (a, fs, b, n, dl, dr, ang, bl, br) in enumerate(info):
            if bl and br:
                q = add(p, add(mul(cross(n, dl), width), mul(dl, width / math.tan(ang * 0.5))))
                here = [vert(q)]
                for f in fs:
                    corner[(f, v)] = here[0]
            elif bl or br:
                s = slid(b if bl else a)
                if s == "wide":
                    return "Bevel: too wide for an edge next to it, try a smaller width."
                here = [s]
                for f in fs:
                    corner[(f, v)] = s
            else:
                pl, pr = slid(a), slid(b)
                if "wide" in (pl, pr):
                    return "Bevel: too wide for an edge next to it, try a smaller width."
                old = ("o", v)
                if pl is None and pr is None:
                    here = [old]
                elif pl is not None:
                    for f in fs:
                        corner[(f, v)] = pl
                    here = [pl, pr or old]
                    if here[1] != here[0]:
                        extra.append((fs[-1], (pl, ("o", b), pr or old)))
                else:
                    for f in fs:
                        corner[(f, v)] = pr
                    here = [old, pr]
                    extra.append((fs[0], (pr, old, ("o", a))))
            if bl:
                ends[(v, a, "start")] = here[0]
            if br:
                ends[(v, b, "end")] = here[-1]
            poly.append((a if bl else None, here, b if br else None))

        def place(t):
            return P[t[1]] if t[0] == "o" else spot[t[2]]
        for ray in set([x[0] for x in poly if x[0] is not None] + [x[2] for x in poly if x[2] is not None]):
            s, e = ends.get((v, ray, "end")), ends.get((v, ray, "start"))
            if s is None or e is None:
                return "Bevel: that edge has no face on one side."
            A, B = place(s), place(e)
            row = [s]
            if segments > 1 and math.dist(A, B) > 1e-6:
                d = unit(sub(P[ray], p))
                K = add(p, mul(d, (dot(sub(A, p), d) + dot(sub(B, p), d)) * 0.5))
                ha = math.dist(A, K)
                w = min(1.0, math.dist(A, B) / (2.0 * ha)) if ha > 1e-9 else 1.0
                for i in range(1, segments):
                    t = i / float(segments)
                    x, y, z = (1 - t) ** 2, 2 * t * (1 - t) * w, t * t
                    q = tuple((A[k] * x + K[k] * y + B[k] * z) / (x + y + z) for k in range(3))
                    row.append(vert(q))
            row.append(e)
            mids[ray] = row
            ends[(v, ray, "row")] = row
        ring, cores = [], []
        for start, here, stop in poly:
            for x in here:
                if x not in cores:
                    cores.append(x)
                ring.append(x)
            if stop is not None:
                ring += mids[stop][1:-1]
        ring = [x for i, x in enumerate(ring) if x != ring[i - 1]]
        if len(set(ring)) >= 3:
            caps.append((v, ring, len(cores) >= 3 and segments > 1, info[0][1][0], p))
        ends[(v, "spot")] = spot
    saved = keep(o)
    lists = open_up(o)
    scale = ME.uv_scale_estimate(o, set(f for e in E for f in users[e] + users[(e[1], e[0])]))
    index = {}

    def real(t):
        if t[0] == "o":
            return t[1]
        if t not in index:
            index[t] = new_vert(o, ends[(t[1], "spot")][t[2]])
        return index[t]
    old_uv = {fi: corner_uvs(o, fi, lists) for fi in set(k[0] for k in corner) | set(x[0] for x in extra)}
    was = {fi: tuple(o.faces[fi][:3]) for fi in old_uv}

    def uv_at(fi, q):
        w = weights(*[P[i] for i in was[fi]], q)
        uv, lm = old_uv[fi]
        return mix(uv, w), (mix(lm, w) if lm else None)
    for fi in sorted(set(k[0] for k in corner)):
        tri = [real(corner[(fi, c[v])]) if (fi, c[v]) in corner else v for v in was[fi]]
        got = [uv_at(fi, o.verts[v]) for v in tri]
        put_face(o, lists, tri, fi, [g[0] for g in got], [g[1] for g in got] if got[0][1] else None, fi)
        m = cross(sub(o.verts[tri[1]], o.verts[tri[0]]), sub(o.verts[tri[2]], o.verts[tri[0]]))
        turned = any(dot(sub(o.verts[tri[k - 2]], o.verts[tri[k]]), sub(P[was[fi][k - 2]], P[was[fi][k]])) <= 0
                     for k in range(3))
        if turned or dot(m, ns[fi]) <= 1e-9:
            put_back(o, saved)
            return "Bevel: too wide for the faces next to it, try a smaller width."
    for fi, tri in extra:
        t = [real(x) for x in tri]
        got = [uv_at(fi, o.verts[v]) for v in t]
        put_face(o, lists, t, fi, [g[0] for g in got], [g[1] for g in got] if got[0][1] else None)
    fresh = []

    def tri3(a, b, d, src):
        m = cross(sub(o.verts[b], o.verts[a]), sub(o.verts[d], o.verts[a]))
        if len({a, b, d}) == 3 and size(m) > 1e-10:
            fresh.append(put_face(o, lists, (a, b, d), src))
    for a, b in E:
        src = users[(a, b)][0]
        ra = [real(x) for x in ends[(a, b, "row")]]
        rb = [real(x) for x in ends[(b, a, "row")]][::-1]
        for i in range(segments):
            tri3(ra[i], rb[i], rb[i + 1], src)
            tri3(ra[i], rb[i + 1], ra[i + 1], src)
    for v, ring, ball, src, p in caps:
        r = [real(x) for x in ring]
        if ball:
            m = mean([o.verts[i] for i in r])
            mid = new_vert(o, lerp(m, p, 0.28))
            for i in range(len(r)):
                tri3(mid, r[i], r[(i + 1) % len(r)], src)
        else:
            for i in range(1, len(r) - 1):
                tri3(r[0], r[i], r[i + 1], src)
    verts = set(v for fi in fresh for v in o.faces[fi][:3])
    if fresh:
        ME.reproject_faces(o, fresh, scale)
    o.edited = True
    return dict(faces=set(fresh), verts=verts)


def sharp_edges(o, ids, c=None):
    c = c or VM.canon(o)
    keys = set(c[i] for i in ids)
    users = edge_users(o, c)
    return [(a, b) for a, b in users if a < b and a in keys and b in keys]


def border_edges(o, faces):
    c = VM.canon(o)
    users = edge_users(o, c)
    faces = set(faces)
    return [k for k, fs in users.items() if any(f in faces for f in fs)
            and not any(f in faces for f in users.get((k[1], k[0]), ()))]


def subdivide(o, ids, times=1):
    ids = set(ids)
    if len(ids) * 4 ** int(times) > 20000:
        return "Subdivide: that would make more than 20000 faces."
    lists = open_up(o)
    for _n in range(int(times)):
        c = VM.canon(o)
        want = set()
        for fi in ids:
            f = [c[v] for v in o.faces[fi][:3]]
            for k in range(3):
                want.add((min(f[k], f[(k + 1) % 3]), max(f[k], f[(k + 1) % 3])))
        mid = {}
        out = set()
        for fi in range(len(o.faces)):
            f = o.faces[fi][:3]
            hit = []
            for k in range(3):
                e = (min(c[f[k]], c[f[(k + 1) % 3]]), max(c[f[k]], c[f[(k + 1) % 3]]))
                hit.append(e if e in want else None)
            if not any(hit):
                continue
            uv, lm = corner_uvs(o, fi, lists)
            q = [(f[k], uv[k], lm[k] if lm else None) for k in range(3)]
            m = []
            for k in range(3):
                e = hit[k]
                if e is None:
                    m.append(None)
                    continue
                if e not in mid:
                    mid[e] = new_vert(o, lerp(o.verts[e[0]], o.verts[e[1]], 0.5))
                j = (k + 1) % 3
                m.append((mid[e], lerp(uv[k], uv[j], 0.5), lerp(lm[k], lm[j], 0.5) if lm else None))
            n = sum(1 for x in m if x)
            if n == 3:
                tris = [(m[0], m[1], m[2]), (q[0], m[0], m[2]), (m[0], q[1], m[1]), (m[2], m[1], q[2])]
            elif n == 2:
                k = next(i for i in range(3) if m[i] is None)
                a, b, d = q[k], q[(k + 1) % 3], q[(k + 2) % 3]
                x, y = m[(k + 1) % 3], m[(k + 2) % 3]
                tris = [(a, b, x), (a, x, y), (x, d, y)]
            else:
                k = next(i for i in range(3) if m[i] is not None)
                a, b, d = q[k], q[(k + 1) % 3], q[(k + 2) % 3]
                tris = [(a, m[k], d), (m[k], b, d)]
            for i, t in enumerate(tris):
                got = put_face(o, lists, [x[0] for x in t], fi, [x[1] for x in t],
                               [x[2] for x in t] if lm else None, fi if i == 0 else None)
                if fi in ids:
                    out.add(got)
        ids = out
    ME.compact_uvs(o)
    o.edited = True
    return ids


def ears(pts):
    n = unit(area2(pts), None)
    if n is None:
        return None
    left, out = list(range(len(pts))), []
    while len(left) > 3:
        best = None
        for i in range(len(left)):
            a, b, d = left[i - 1], left[i], left[(i + 1) % len(left)]
            u, w = sub(pts[b], pts[a]), sub(pts[d], pts[b])
            if dot(cross(u, w), n) <= 1e-9 * size(u) * size(w):
                continue
            bad = False
            for k in left:
                if k in (a, b, d) or min(math.dist(pts[k], pts[x]) for x in (a, b, d)) < 1e-6:
                    continue
                if all(dot(cross(sub(pts[y], pts[x]), sub(pts[k], pts[x])), n) >= -1e-9
                       for x, y in ((a, b), (b, d), (d, a))):
                    bad = True
                    break
            if not bad:
                s = math.dist(pts[a], pts[d])
                if best is None or s < best[0]:
                    best = (s, i, (a, b, d))
        if best is None:
            return None
        out.append(best[2])
        left.pop(best[1])
    out.append(tuple(left))
    if size(area2([pts[i] for i in left])) < 1e-9:
        return None
    return out


def fill_holes(o, ids=None, biggest=400):
    loops = open_loops(o, ids)
    if not loops:
        return "Fill holes: no closed hole %s." % ("between the picked vertices" if ids else "in this object")
    lists = open_up(o)
    made, holes = [], 0
    for l in loops:
        if len(l.ids) > biggest:
            continue
        holes += 1
        tris = ears(l.pts)
        if tris is None:
            m = new_vert(o, l.centre)
            n = len(l.ids)
            for i in range(n):
                made.append(put_face(o, lists, (m, l.ids[i], l.ids[(i + 1) % n]), l.src[i]))
        else:
            for t in tris:
                made.append(put_face(o, lists, [l.ids[i] for i in t], l.src[t[0]]))
    if not made:
        return "Fill holes: those holes have too many corners."
    ME.reproject_faces(o, made, ME.uv_scale_estimate(o, set(s for l in loops for s in l.src)))
    o.edited = True
    return set(made), holes


def vert_normals(o, faces, c):
    out, sides = {}, {}
    for fi in faces:
        n = ME.face_normal(o, fi)
        f = o.faces[fi][:3]
        for k in range(3):
            a = o.verts[f[k]]
            u, w = unit(sub(o.verts[f[(k + 1) % 3]], a)), unit(sub(o.verts[f[(k + 2) % 3]], a))
            ang = math.acos(max(-1.0, min(1.0, dot(u, w))))
            v = c[f[k]]
            out[v] = add(out.get(v, (0.0, 0.0, 0.0)), mul(n, ang))
            sides.setdefault(v, []).append(n)
    res = {}
    for v, n in out.items():
        n = unit(n, sides[v][0])
        res[v] = mul(n, 1.0 / max(0.35, min(dot(n, s) for s in sides[v])))
    return res


def push_pull(o, faces, amount):
    open_up(o)
    c = VM.canon(o)
    off = vert_normals(o, faces, c)
    n = 0
    for i in range(len(o.verts)):
        if c[i] in off:
            o.verts[i] = add(o.verts[i], mul(off[c[i]], amount))
            n += 1
    o.edited = True
    return n


def thicken(o, faces, amount):
    if abs(amount) < 1e-6:
        return "Thickness: type a number other than 0."
    lists = open_up(o)
    c = VM.canon(o)
    faces = set(faces)
    off = vert_normals(o, faces, c)
    users = edge_users(o, c)
    rim = []
    for fi in sorted(faces):
        f = o.faces[fi]
        for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
            if not users.get((c[b], c[a])):
                rim.append((a, b, fi))
    new = {}

    def back(v):
        k = c[v]
        if k not in new:
            new[k] = new_vert(o, add(o.verts[v], mul(off[k], -amount)))
        return new[k]
    inner, walls = [], []
    for fi in sorted(faces):
        f = o.faces[fi][:3]
        uv, lm = corner_uvs(o, fi, lists)
        inner.append(put_face(o, lists, (back(f[0]), back(f[2]), back(f[1])), fi, (uv[0], uv[2], uv[1]),
                              (lm[0], lm[2], lm[1]) if lm else None))
    scale = ME.uv_scale_estimate(o, faces)
    for a, b, fi in rim:
        walls.append(put_face(o, lists, (b, a, back(a)), fi))
        walls.append(put_face(o, lists, (b, back(a), back(b)), fi))
    if amount < 0:
        ME.flip_faces(o, faces | set(inner) | set(walls))
    if walls:
        ME.reproject_faces(o, walls, scale)
    o.edited = True
    return set(inner) | set(walls)


def inset(o, ids, width, height=0.0, each=False):
    if width <= 0 and abs(height) < 1e-9:
        return "Inset: type a width or a height."
    c = VM.canon(o)
    if each:
        users = edge_users(o, c)
        parts = [g & set(ids) for g in flat_regions(o, c, users)]
        parts = [g for g in parts if g]
    else:
        parts = face_pieces(o, set(ids), c)
    saved = keep(o)
    caps, walls = set(), set()
    if getattr(o, "lm_uv_points", None):
        o.lm_uv_points = list(o.lm_uv_points)
    for g in parts:
        before = {fi: ME.face_normal(o, fi) for fi in g}
        scale = ME.uv_scale_estimate(o, g)
        frame = ME.texture_frame(o, g)
        r = ME.extrude_faces(o, g)
        cc = VM.canon(o)
        edges = [(a, b, f) for a, b, f in ME.boundary_edges(o, r["caps"])]
        n = r["normal"]
        move = {}
        for l in chain(o, cc, edges):
            m = len(l.ids)
            for i in range(m):
                p = l.pts[i]
                i1 = unit(cross(n, sub(p, l.pts[i - 1])))
                i2 = unit(cross(n, sub(l.pts[(i + 1) % m], p)))
                move[l.ids[i]] = mul(add(i1, i2), width / max(0.1, 1.0 + dot(i1, i2)))
        old = {v: o.verts[v] for v in r["moving"]}
        for v in r["moving"]:
            o.verts[v] = add(add(o.verts[v], move.get(v, (0.0, 0.0, 0.0))), mul(n, height))
        turned = any(dot(sub(o.verts[b], o.verts[a]), sub(old[b], old[a])) <= 0 for a, b, _f in edges)
        for fi in g:
            if turned or dot(ME._tri_normal(o, fi), before[fi]) <= 1e-9:
                put_back(o, saved)
                return "Inset: too wide for those faces, try a smaller width."
        flat = abs(height) < 1e-9
        if frame:
            ME.keep_texture(o, frame, r["src"] if flat else {f: s for f, s in r["src"].items() if f in r["caps"]})
        if not (frame and flat):
            ME.reproject_faces(o, r["walls"], scale)
        caps |= set(r["caps"])
        walls |= set(r["walls"])
    o.edited = True
    return caps


class MeshOpsMixin(object):

    def _mo_target(self, need=False):
        vm = bool(getattr(self, "vert_mode", False))
        o = self.vm_object() if vm else self.em_object()
        if o is None or not getattr(o, "faces", None):
            self.log("Select a mesh object first.")
            return None, None, None
        if getattr(o, "is_domain", False):
            self.log("The mesh tools do not work on domains.")
            return None, None, None
        if vm:
            ids = self.vm_ids()
        else:
            ids = self.em_ids() if getattr(self, "face_mode", False) else set()
            if ids:
                self.one_only("This tool")
        if need and not ids:
            self.log("Pick some %s first." % ("vertices" if vm else "faces"))
            return None, None, None
        return o, vm, ids

    def _mo_faces(self, o, vm, ids):
        if not ids:
            return set(range(len(o.faces)))
        if not vm:
            return set(ids)
        keys = VM.stacked(o, ids)
        return VM.faces_inside(o, keys)

    def _mo_opts(self, key, title, fields):
        mem = self._load_cfg_value("meshop_" + key, {}, want=dict) or {}
        rows = []
        for k, lab, kind, d, opt in fields:
            x = mem.get(k, d) if k else d
            rows.append((k, lab, kind, d if kind == "choice" and x not in opt else x, opt))
        vals = self._form(title, rows)
        if not vals:
            return None
        try:
            self._save_cfg_value("meshop_" + key, vals)
        except Exception:
            pass
        return vals

    def _mo_run(self, o, label, fn, msg, verts=None, faces=None):
        self.push_undo(label)
        saved = keep(o)
        try:
            r = fn()
        except Exception:
            put_back(o, saved)
            self._undo.pop()
            raise
        if isinstance(r, str):
            put_back(o, saved)
            self._undo.pop()
            self.log(r)
            return None
        self._mo_show(o, r, msg, verts, faces)
        return r

    def _mo_show(self, o, r, msg, verts=None, faces=None):
        text = msg(r) if callable(msg) else msg
        if getattr(self, "vert_mode", False):
            ids = verts(r) if verts else ME.face_vert_ids(o, faces(r)) if faces else set()
            if self.vm_stacked():
                ids = VM.stacked(o, ids)
            self._vm_done(o, ids, text)
        elif getattr(self, "face_mode", False):
            ids = faces(r) if faces else set()
            if verts and not faces:
                ids = VM.faces_inside(o, VM.stacked(o, verts(r)))
            self._em_changed(o, text)
            self.em_set(o, ids)
            self.build_inspector()
            self.refresh_tree()
        else:
            self._after_geometry_change(text, select=[o])
        if len(o.faces) > 2500:
            self.log("Note: %s has %d faces now. The game draws at most 5000 corners of one object, so split very big "
                     "ones (Geometry > Separate)." % (o.name, len(o.faces)))

    def _mo_bridge_opts(self):
        return self._mo_opts("bridge", "Connect two ends", [
            (None, "Joins the outlines of two ends with new faces. The faces that close the\n"
                   "ends are removed, so a tube stays open inside.\n\n"
                   "Rings between = 0 makes one straight piece. Curved bends like a pipe elbow\n"
                   "and needs rings, 6 to 12 look round.", "note", None, None),
            ("steps", "Rings between", "int", 8, None),
            ("curved", "Curved", "bool", True, None),
            ("curve", "How far it swings out (1 = round)", "float", 1.0, None),
            ("twist", "Twist (corners to turn by)", "int", 0, None),
        ])

    def mesh_bridge(self):
        editing = getattr(self, "vert_mode", False) or getattr(self, "face_mode", False)
        objs = [e for e in (self.selected or []) if isinstance(e, core.EdObject) and not e.is_domain and e.faces]
        if not editing and len(objs) == 2:
            return self._mo_connect_objects(objs)
        if not editing:
            self.log("Connect: select the two objects to connect. For two ends of ONE object, press Tab and click a "
                     "face on each end first.")
            return
        o, vm, ids = self._mo_target(True)
        if o is None:
            return
        ends = picked_ends(o, verts=ids) if vm else picked_ends(o, faces=ids)
        if len(ends) != 2:
            self.log("Connect: that is %d separate end(s), it needs exactly 2. Click a face on each end (faces that "
                     "touch count as one end)%s." % (len(ends), ", or pick all corners of two open ends" if vm else ""))
            return
        v = self._mo_bridge_opts()
        if not v:
            return
        self._mo_run(o, "connect two ends",
                     lambda: bridge(o, ends[0], ends[1], v["steps"], v["curve"] if v["curved"] else 0.0, v["twist"]),
                     lambda r: "Connected the two ends with %d faces." % len(r), faces=lambda r: r)

    def _mo_connect_objects(self, objs):
        if len(core.join_groups(objs)) != 1:
            self.log("Connect: those two objects have different flags or collision, so they cannot become one object. "
                     "Make them the same first (Flags).")
            return
        pair = facing_pair(likely_ends(objs[0]), likely_ends(objs[1]))
        if pair is None:
            self.log("Connect: no end found on those objects.")
            return
        if len(pair[0].loops) != len(pair[1].loops):
            self.log("Connect: a hollow end only fits a hollow end, and one of these is solid.")
            return
        v = self._mo_bridge_opts()
        if not v:
            return
        spots = [(set(tuple(round(x, 3) for x in p) for l in e.loops for p in l.pts), e.normal, bool(e.faces), e)
                 for e in pair]
        self.push_undo("connect two objects")
        one, _n = core.join_objects(self.doc, objs)
        if one is None:
            self._undo.pop()
            self.log("Connect: those objects could not be joined.")
            return
        try:
            c = VM.canon(one)
            users = edge_users(one, c)
            keys = [tuple(round(x, 3) for x in p) for p in one.verts]
            ends = []
            for want, normal, solid, e in spots:
                if solid:
                    seeds = set(fi for fi, f in enumerate(one.faces) if all(keys[i] in want for i in f[:3])
                                and dot(ME.face_normal(one, fi), normal) > 0.999)
                    ends.append(region_end(one, ME.flat_side(one, seeds), c, users) if seeds else None)
                else:
                    ls = open_loops(one, [i for i, k in enumerate(keys) if k in want], c)
                    ends.append(End(ls, normal) if ls else None)
            if None in ends:
                r = "Connect: the two ends touch already, or could not be found again."
            else:
                r = bridge(one, ends[0], ends[1], v["steps"], v["curve"] if v["curved"] else 0.0, v["twist"])
        except Exception:
            self.undo()
            raise
        if isinstance(r, str):
            self.undo()
            self.log(r)
            return
        self._mo_show(one, r, "Connected: both objects are one object now, with %d new faces." % len(r))

    def mesh_loop_cut(self):
        o, vm, ids = self._mo_target()
        if o is None:
            return
        if not vm or len(ids) < 2:
            self.log("Loop cut: in vertex mode (Shift+V) pick the two ends of one edge. The cut goes across that edge "
                     "and all the way around.")
            return
        v = self._mo_opts("loopcut", "Loop cut", [
            (None, "Cuts across the picked edge and on around the object,\nwhile the faces are four-sided.",
             "note", None, None),
            ("cuts", "How many cuts", "int", 1, None)])
        if v:
            self._mo_run(o, "loop cut", lambda: loop_cut(o, ids, v["cuts"]),
                         lambda r: "Loop cut: %d new vertices, selected. G moves them, S scales the ring." % len(r),
                         verts=lambda r: r)

    def mesh_bevel(self):
        o, vm, ids = self._mo_target(True)
        if o is None:
            return
        edges = sharp_edges(o, ids) if vm else border_edges(o, ids)
        v = self._mo_opts("bevel", "Bevel edges", [
            (None, "Cuts the sharp edges %s.\n1 step is a flat cut, 4 or more look round."
             % ("between the picked vertices" if vm else "around the picked faces"), "note", None, None),
            ("width", "Width", "float", 0.5, None),
            ("steps", "Steps", "int", 1, None)])
        if v:
            self._mo_run(o, "bevel", lambda: bevel(o, edges, v["width"], v["steps"]),
                         lambda r: "Bevelled: %d new faces." % len(r["faces"]),
                         verts=(lambda r: r["verts"]) if vm else None, faces=None if vm else (lambda r: r["faces"]))

    def mesh_edge_loop(self):
        o, vm, ids = self._mo_target(True)
        if o is None:
            return
        if not vm:
            self.log("Edge loop: use it in vertex mode (Shift+V), with both ends of an edge picked.")
            return
        r = edge_loop(o, ids)
        if r is None:
            self.log("Edge loop: pick both ends of an edge first.")
            return
        self.vert_set(o, r, msg="edge loop")

    def mesh_inset_exact(self):
        o, vm, ids = self._mo_target(True)
        if o is None:
            return
        faces = self._mo_faces(o, vm, ids)
        if not faces:
            self.log("Inset: pick whole faces.")
            return
        v = self._mo_opts("inset", "Inset / raise by an exact amount", [
            (None, "Width is the same on every side, unlike I which scales.\n"
                   "Height above 0 raises the middle, below 0 sinks it.", "note", None, None),
            ("width", "Width", "float", 0.5, None),
            ("height", "Height", "float", 0.0, None),
            ("each", "Each flat side by itself", "bool", False, None)])
        if v:
            self._mo_run(o, "inset", lambda: inset(o, faces, v["width"], v["height"], v["each"]),
                         lambda r: "Inset %d face(s)." % len(r), faces=lambda r: r)

    def mesh_subdivide(self):
        o, vm, ids = self._mo_target()
        if o is None:
            return
        faces = self._mo_faces(o, vm, ids)
        if not faces:
            self.log("Subdivide: pick all corners of at least one face.")
            return
        v = self._mo_opts("subdivide", "Subdivide", [
            (None, "Splits %d face(s) into 4 smaller ones each time." % len(faces), "note", None, None),
            ("times", "Times", "int", 1, None)])
        if v:
            self._mo_run(o, "subdivide", lambda: subdivide(o, faces, max(1, min(5, v["times"]))),
                         lambda r: "Subdivided into %d faces." % len(r), faces=lambda r: r)

    def mesh_fill_holes(self):
        o, vm, ids = self._mo_target()
        if o is None:
            return
        self._mo_run(o, "fill holes", lambda: fill_holes(o, ids if vm and ids else None),
                     lambda r: "Filled %d hole(s) with %d faces." % (r[1], len(r[0])), faces=lambda r: r[0])

    def _mo_amount(self, key, title, text, label):
        v = self._mo_opts(key, title, [(None, text, "note", None, None), ("amount", label, "float", 0.5, None)])
        return v["amount"] if v else None

    def mesh_thicken(self):
        o, vm, ids = self._mo_target()
        if o is None:
            return
        faces = self._mo_faces(o, vm, ids)
        if ids:
            faces = set().union(*[p for p in ME.loose_parts(o) if p & faces]) if faces else faces
        if not faces:
            self.log("Thickness: pick all corners of at least one face.")
            return
        d = self._mo_amount("thicken", "Give it thickness",
                            "Turns a thin sheet or an open shell into a solid wall.\n"
                            "Above 0 grows behind the faces, below 0 in front.", "Thickness")
        if d is not None:
            self._mo_run(o, "thickness", lambda: thicken(o, faces, d),
                         lambda r: "Thickness added: %d new faces." % len(r), faces=lambda r: r)

    def mesh_push_pull(self):
        o, vm, ids = self._mo_target()
        if o is None:
            return
        faces = self._mo_faces(o, vm, ids)
        if not faces:
            self.log("Push / pull: pick all corners of at least one face.")
            return
        d = self._mo_amount("pushpull", "Push or pull along the surface",
                            "Moves every picked face outward along its own direction,\nso a pipe gets fatter. "
                            "Below 0 makes it thinner.", "Distance")
        if d is not None:
            self._mo_run(o, "push / pull", lambda: push_pull(o, faces, d),
                         lambda r: "Moved %d vertices along the surface." % r, faces=lambda r: faces)

    def _mo_fill_menu(self, menu):
        import tkinter as tk
        for title, items in self.mesh_ops():
            m = tk.Menu(menu, tearoff=0)
            for lab, fn in items:
                m.add_command(label=lab, command=fn)
            menu.add_cascade(label=title, menu=m)

    def mesh_ops_menu(self):
        import tkinter as tk
        m = tk.Menu(self.root, tearoff=0)
        self._mo_fill_menu(m)
        x, y = getattr(self.vp, "_mouse", None) or (40, 40)
        try:
            m.tk_popup(self.vp.winfo_rootx() + int(x), self.vp.winfo_rooty() + int(y))
        finally:
            m.grab_release()

    def mesh_ops_key(self, tok):
        fn = {"ctrl+e": self.mesh_ops_menu, "ctrl+b": self.mesh_bevel, "ctrl+r": self.mesh_loop_cut,
              "alt+l": self.mesh_edge_loop, "k": self.mesh_plane_cut}.get(tok)
        if fn is None:
            return False
        fn()
        return True

    def fill_mesh_ops_menu(self, menu):
        import tkinter as tk
        sub_ = tk.Menu(menu, tearoff=0)
        self._mo_fill_menu(sub_)
        menu.add_cascade(label="Mesh tools (Ctrl+E while editing)", menu=sub_)

    def build_mesh_ops(self, parent, row, columns=3, width=13):
        from tkinter import ttk
        f = ttk.Frame(parent)
        f.grid(row=row, column=0, columnspan=5, sticky="we")
        for i, (txt, fn) in enumerate((
                ("Bevel\u2026", self.mesh_bevel),
                ("Loop cut\u2026", self.mesh_loop_cut), ("Edge loop", self.mesh_edge_loop),
                ("Subdivide\u2026", self.mesh_subdivide), ("Plane cut\u2026", self.mesh_plane_cut), ("More tools \u25be", self.mesh_ops_menu))):
            ttk.Button(f, text=txt, command=fn, width=width).grid(row=i // columns, column=i % columns,
                                                                  sticky="we", padx=1, pady=1)
