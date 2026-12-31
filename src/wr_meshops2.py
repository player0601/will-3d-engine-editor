import math
import random

import wr_lgedit_core as core
import wr_meshedit as ME
import wr_vertmode as VM
import wr_meshops as MO
from wr_meshops import add, sub, mul, dot, cross, size, unit, lerp, mean, turn

AXES = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}
EPS = 1e-4


def side_axes(n):
    u = unit(cross(n, (0.0, 1.0, 0.0) if abs(n[1]) < 0.9 else (1.0, 0.0, 0.0)))
    return u, cross(n, u)


def crossing(a, b, c, d):
    def s(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return s(a, b, c) * s(a, b, d) < -1e-12 and s(c, d, a) * s(c, d, b) < -1e-12


def inside(p, ring):
    odd = False
    for i in range(len(ring)):
        a, b = ring[i - 1], ring[i]
        if (a[1] > p[1]) != (b[1] > p[1]):
            if p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]:
                odd = not odd
    return odd


def fill_flat(pos, loops, n):
    u, v = side_axes(n)
    flat = {i: (dot(pos[i], u), dot(pos[i], v)) for l in loops for i in l}
    outer, holes = [], []
    for l in loops:
        a = dot(MO.area2([pos[i] for i in l]), n)
        (outer if a > 0 else holes).append((abs(a), list(l)))
    if not outer:
        return None
    outer.sort(key=lambda x: x[0])
    rings = [[l] for _a, l in outer]
    for _a, h in holes:
        mid = lerp(flat[h[0]], flat[h[1]], 0.5)
        home = next((r for r in rings if inside(mid, [flat[i] for i in r[0]])), None)
        if home is None:
            return None
        home.append(h)
    out = []
    for r in rings:
        ring, rest = list(r[0]), list(r[1:])
        while rest:
            walls = [(l[i - 1], l[i]) for l in [ring] + rest for i in range(len(l))]
            pairs = sorted((math.dist(flat[a], flat[b]), i, k, j) for i, a in enumerate(ring)
                           for k, h in enumerate(rest) for j, b in enumerate(h))
            for _d, i, k, j in pairs:
                a, b = ring[i], rest[k][j]
                if any(crossing(flat[a], flat[b], flat[x], flat[y]) for x, y in walls
                       if a not in (x, y) and b not in (x, y)):
                    continue
                h = rest.pop(k)
                ring = ring[:i + 1] + h[j:] + h[:j + 1] + ring[i:]
                break
            else:
                return None
        got = MO.ears([pos[i] for i in ring])
        if got is None:
            return None
        out += [tuple(ring[i] for i in t) for t in got]
    want = sum(a for a, _l in outer) - sum(a for a, _l in holes)
    have = sum(size(MO.area2([pos[i] for i in t])) for t in out)
    if abs(want - have) > 1e-4 * max(want, 1e-6) or any(len(set(t)) < 3 for t in out):
        return None
    return out


def cut_all(o, lists, n, p, faces=None):
    c = VM.canon(o)
    d = [dot(sub(v, p), n) for v in o.verts]
    d = [0.0 if abs(d[c[i]]) < EPS else d[c[i]] for i in range(len(d))]
    faces = set(range(len(o.faces))) if faces is None else set(faces)
    side, mids = {}, {}
    for fi in sorted(faces):
        f = o.faces[fi][:3]
        s = [d[v] for v in f]
        if not (min(s) < 0 < max(s)):
            side[fi] = 1 if max(s) > 0 else -1 if min(s) < 0 else 0
            continue
        uv, lm = MO.corner_uvs(o, fi, lists)
        q = [(f[k], uv[k], lm[k] if lm else None) for k in range(3)]
        up, down = [], []
        for k in range(3):
            a, b = q[k], q[(k + 1) % 3]
            sa, sb = s[k], s[(k + 1) % 3]
            if sa >= 0:
                up.append(a)
            if sa <= 0:
                down.append(a)
            if sa * sb < 0:
                e = (min(c[a[0]], c[b[0]]), max(c[a[0]], c[b[0]]))
                if e not in mids:
                    t = d[e[0]] / (d[e[0]] - d[e[1]])
                    mids[e] = MO.new_vert(o, lerp(o.verts[e[0]], o.verts[e[1]], t))
                t = sa / (sa - sb)
                m = (mids[e], lerp(a[1], b[1], t), lerp(a[2], b[2], t) if lm else None)
                up.append(m)
                down.append(m)
        at = fi
        for ring, mark in ((up, 1), (down, -1)):
            if len(ring) == 4 and math.dist(o.verts[ring[0][0]], o.verts[ring[2][0]]) > math.dist(
                    o.verts[ring[1][0]], o.verts[ring[3][0]]):
                ring = ring[1:] + ring[:1]
            for i in range(1, len(ring) - 1):
                t = (ring[0], ring[i], ring[i + 1])
                k = MO.put_face(o, lists, [x[0] for x in t], fi, [x[1] for x in t],
                                [x[2] for x in t] if lm else None, at)
                side[k] = mark
                at = None
    ring = set(mids.values()) | set(i for i, x in enumerate(d) if x == 0.0)
    return side, ring, len(mids)


def spot(p):
    return tuple(int(round(x * 1000)) for x in p)


def plane_cut(o, n, p, keep="both", fill=True, faces=None):
    n = unit(n)
    lists = MO.open_up(o)
    was = set(frozenset((spot(o.verts[a]), spot(o.verts[b]))) for a, b, _f in VM.open_edges(o))
    side, ring, cuts = cut_all(o, lists, n, p, faces)
    marks = set(side.values())
    if not cuts and not ({1, -1} <= marks and keep != "both"):
        return "Cut: the plane does not go through it."
    made = set()
    if keep != "both":
        want = 1 if keep == "above" else -1
        drop = set()
        for fi, s in side.items():
            if s == -want or (s == 0 and dot(ME.face_normal(o, fi), n) * want > 0):
                drop.add(fi)
        ME.delete_faces_generic(o, drop)
        if fill:
            c = VM.canon(o)
            keys = set(c[i] for i in ring if i < len(c))
            edges = [(b, a, fi) for a, b, fi in VM.open_edges(o) if c[a] in keys and c[b] in keys
                     and frozenset((spot(o.verts[a]), spot(o.verts[b]))) not in was]
            loops = MO.chain(o, c, edges)
            if loops:
                src = {i: s for l in loops for i, s in zip(l.ids, l.src)}
                out = mul(n, -want)
                scale = ME.uv_scale_estimate(o, set(src.values()))
                tris = fill_flat(o.verts, [l.ids for l in loops], out)
                if tris is None:
                    tris = []
                    for l in loops:
                        m = MO.new_vert(o, l.centre)
                        src[m] = l.src[0]
                        tris += [(m, l.ids[i - 1], l.ids[i]) for i in range(len(l.ids))]
                made = set(MO.put_face(o, lists, t, src[t[0]]) for t in tris)
                ME.reproject_faces(o, made, scale)
    o.edited = True
    keys = set(spot(o.verts[i]) for i in ring)
    VM.drop_unused(o)
    ME.compact_uvs(o)
    return dict(ring=set(i for i, v in enumerate(o.verts) if spot(v) in keys), faces=made)


def mirror_half(o, axis, where, keep):
    n = AXES[axis]
    k = "xyz".index(axis)
    want = 1 if keep == "+" else -1
    lists = MO.open_up(o)
    side, _ring, _cuts = cut_all(o, lists, n, mul(n, where))
    drop = set(fi for fi, s in side.items() if s != want)
    if len(drop) == len(o.faces):
        return "Mirror: there is nothing on the side to keep."
    ME.delete_faces_generic(o, drop)
    VM.drop_unused(o)
    other = {}
    for i in range(len(o.verts)):
        v = list(o.verts[i])
        if abs(v[k] - where) < EPS:
            v[k] = where
            o.verts[i] = tuple(v)
            other[i] = i
        else:
            v[k] = 2.0 * where - v[k]
            other[i] = MO.new_vert(o, v)
    made = set()
    for fi in range(len(o.faces)):
        f = o.faces[fi][:3]
        uv, lm = MO.corner_uvs(o, fi, lists)
        made.add(MO.put_face(o, lists, (other[f[0]], other[f[2]], other[f[1]]), fi, (uv[0], uv[2], uv[1]),
                             (lm[0], lm[2], lm[1]) if lm else None))
    ME.compact_uvs(o)
    o.edited = True
    return made


def spin(o, faces, towards, radius, angle, steps):
    angle = math.radians(abs(float(angle)))
    steps = int(max(1, min(96, steps)))
    full = angle >= math.radians(359.9)
    if angle < 1e-4:
        return "Curved extrude: type an angle."
    c = VM.canon(o)
    users = MO.edge_users(o, c)
    jobs = []
    for g in MO.face_pieces(o, set(faces), c):
        end = MO.region_end(o, g, c, users)
        if end is None:
            return "Curved extrude: those faces have no border, pick only one side."
        n = end.normal
        up = AXES["z"] if abs(n[1]) > 0.9 else AXES["y"]
        right = unit(cross(n, up))
        up = cross(right, n)
        way = {"right": right, "left": mul(right, -1.0), "up": up, "down": mul(up, -1.0)}[towards]
        reach = max(dot(sub(o.verts[v], end.centre), way) for v in ME.face_vert_ids(o, g))
        if radius <= reach + 1e-3:
            return "Curved extrude: the radius must be more than %.2f here, or the inside folds over." % reach
        free = not any(h not in g for fi in g for k in range(3)
                       for h in users.get((c[o.faces[fi][(k + 1) % 3]], c[o.faces[fi][k]]), ()))
        if full and not free:
            return "Curved extrude: a full ring needs a flat sheet that is not part of a solid. Use less than 360."
        jobs.append((g, end, add(end.centre, mul(way, radius)), unit(cross(n, way)), free))
    lists = MO.open_up(o)
    caps, drop = set(), set()
    for g, end, pivot, axis, free in jobs:
        scale = ME.uv_scale_estimate(o, g)

        def moved(v, k):
            return add(pivot, turn(sub(o.verts[v], pivot), axis, angle * k / steps))
        rim = set(c[v] for l in end.loops for v in l.ids)
        rings = [None]
        for k in range(1, steps + (0 if full else 1)):
            keys = rim if k < steps else set(c[v] for v in ME.face_vert_ids(o, g))
            rings.append({v: MO.new_vert(o, moved(v, k)) for v in sorted(keys)})
        if full:
            rings.append(None)
        for l in end.loops:
            m = len(l.ids)
            ts = [0.0]
            for i in range(m):
                ts.append(ts[-1] + math.dist(l.pts[i], l.pts[(i + 1) % m]) * scale)
            for k in range(steps):
                v0, v1 = (radius * angle * x / steps * scale for x in (k, k + 1))
                for i in range(m):
                    a, b = l.ids[i], l.ids[(i + 1) % m]
                    a0, b0 = (rings[k][c[a]], rings[k][c[b]]) if rings[k] else (a, b)
                    a1, b1 = (rings[k + 1][c[a]], rings[k + 1][c[b]]) if rings[k + 1] else (a, b)
                    p, q, r, s = (ts[i], v0), (ts[i + 1], v0), (ts[i + 1], v1), (ts[i], v1)
                    MO.put_face(o, lists, (a0, b0, b1), l.src[i], (p, q, r))
                    MO.put_face(o, lists, (a0, b1, a1), l.src[i], (p, r, s))
        if full:
            drop |= g
            continue
        for fi in sorted(g):
            f = o.faces[fi]
            if free:
                uv, lm = MO.corner_uvs(o, fi, lists)
                MO.put_face(o, lists, (f[0], f[2], f[1]), fi, (uv[0], uv[2], uv[1]),
                            (lm[0], lm[2], lm[1]) if lm else None)
            o.faces[fi] = tuple(rings[-1][c[v]] for v in f[:3]) + tuple(f[3:])
        caps |= g
    if drop:
        ME.delete_faces_generic(o, drop)
    VM.drop_unused(o)
    ME.compact_uvs(o)
    o.edited = True
    return caps or set(range(len(o.faces)))


def deform(o, faces, kind, axis, amount, towards="x", cuts=0):
    n = AXES[axis]
    faces = set(faces)
    pts = [o.verts[v] for v in ME.face_vert_ids(o, faces)]
    lo, hi = min(dot(p, n) for p in pts), max(dot(p, n) for p in pts)
    long = hi - lo
    if long < 1e-6:
        return "That is flat in the %s direction, pick another one." % axis
    sign = -1.0 if towards.startswith("-") else 1.0
    way = mul(AXES[towards[-1]], sign)
    if kind == "bend":
        if towards[-1] == axis:
            return "Bend: it cannot bend towards its own length, pick another direction."
        if abs(amount) < 1e-4:
            return "Bend: type an angle."
        if amount < 0:
            amount, way = -amount, mul(way, -1.0)
        mid = (min(dot(p, way) for p in pts) + max(dot(p, way) for p in pts)) * 0.5
        R = long / math.radians(amount)
        if max(dot(p, way) for p in pts) - mid >= R:
            return "Bend: too much for something this thick. The angle can be at most %d here." % int(
                math.degrees(long / (max(dot(p, way) for p in pts) - mid)))
    if kind == "taper" and amount < 0:
        return "Taper: the size at the end must be 0 or more."
    cen = tuple((min(p[k] for p in pts) + max(p[k] for p in pts)) * 0.5 for k in range(3))
    keys = set(spot(p) for p in pts)
    lists = MO.open_up(o)
    cuts = int(max(0, min(64, cuts)))
    for i in range(1, cuts + 1):
        side, _r, _n = cut_all(o, lists, n, mul(n, lo + long * i / (cuts + 1)), faces)
        faces = set(side)
    ids = ME.face_vert_ids(o, faces) | set(i for i, v in enumerate(o.verts) if spot(v) in keys)
    done = {}
    for i in ids:
        p = o.verts[i]
        k = spot(p)
        if k not in done:
            t = (dot(p, n) - lo) / long
            if kind == "twist":
                q = add(cen, turn(sub(p, cen), n, math.radians(amount) * t))
            elif kind == "taper":
                d = sub(p, cen)
                along = mul(n, dot(d, n))
                q = add(cen, add(along, mul(sub(d, along), 1.0 + (amount - 1.0) * t)))
            else:
                h, a = dot(p, way) - mid, math.radians(amount) * t
                flat = sub(sub(p, mul(n, dot(p, n))), mul(way, dot(p, way)))
                q = add(flat, add(mul(n, lo + (R - h) * math.sin(a)), mul(way, mid + R - (R - h) * math.cos(a))))
            done[k] = q
        o.verts[i] = done[k]
    if kind == "taper":
        c = VM.canon(o)
        for i in ids:
            o.verts[i] = o.verts[c[i]]
        bad = set(fi for fi in faces if len(set(c[v] for v in o.faces[fi][:3])) < 3)
        if bad:
            faces = keep_track(o, bad, faces)
    ME.compact_uvs(o)
    o.edited = True
    return faces


def poke(o, faces, height):
    faces = set(faces)
    c = VM.canon(o)
    users = MO.edge_users(o, c)
    jobs = []
    for g in MO.flat_regions(o, c, users):
        g = g & faces
        for part in MO.face_pieces(o, g, c) if g else ():
            end = MO.region_end(o, part, c, users)
            if end is None or len(end.loops) != 1:
                continue
            l = end.loops[0]
            m = len(l.ids)
            if all(dot(MO.area2((end.centre, l.pts[i], l.pts[(i + 1) % m])), end.normal) > 1e-9 for i in range(m)):
                jobs.append((part, end))
    if not jobs:
        return "Poke: pick flat sides without holes or inward corners."
    lists = MO.open_up(o)
    drop, made = set(), set()
    for part, end in jobs:
        l = end.loops[0]
        big = max(part, key=lambda fi: size(ME._tri_normal(o, fi)))
        tri = [o.verts[v] for v in o.faces[big][:3]]
        uv, _lm = MO.corner_uvs(o, big, lists)
        mid = MO.new_vert(o, add(end.centre, mul(end.normal, height)))

        def at(p):
            return MO.mix(uv, MO.weights(tri[0], tri[1], tri[2], p))
        m = len(l.ids)
        for i in range(m):
            j = (i + 1) % m
            made.add(MO.put_face(o, lists, (mid, l.ids[i], l.ids[j]), big, (at(end.centre), at(l.pts[i]), at(l.pts[j]))))
        drop |= part
    made = keep_track(o, drop, made)
    VM.drop_unused(o)
    ME.compact_uvs(o)
    o.edited = True
    return made


def keep_track(o, drop, faces):
    left = [i for i in range(len(o.faces)) if i not in drop]
    where = {f: k for k, f in enumerate(left)}
    ME.delete_faces_generic(o, drop)
    return set(where[f] for f in faces if f in where)


def merge_flat(o, faces, keep_light=True):
    faces = set(faces)
    lists = MO.open_up(o)
    c = VM.canon(o)
    users = MO.edge_users(o, c)
    ns = MO.tri_normals(o)
    V = o.verts
    area = [size(ME._tri_normal(o, i)) for i in range(len(o.faces))]
    look = [(o.face_tex_ids[i] if "face_tex_ids" in lists else None,
             str(o.face_tex2[i]) if "face_tex2" in lists else None) for i in range(len(o.faces))]
    left = set(i for i in faces if area[i] > 1e-9)
    regions = []
    for s in sorted(left, key=lambda i: -area[i]):
        if s not in left:
            continue
        left.discard(s)
        tri = [V[v] for v in o.faces[s][:3]]
        uv, lm = MO.corner_uvs(o, s, lists)
        g, st = {s}, [s]
        while st:
            f = o.faces[st.pop()]
            for k in range(3):
                a, b = c[f[k]], c[f[(k + 1) % 3]]
                back = users.get((b, a), ())
                if len(back) != 1 or len(users[(a, b)]) != 1 or back[0] not in left:
                    continue
                h = back[0]
                if look[h] != look[s] or dot(ns[h], ns[s]) < 0.99999:
                    continue
                uv2, lm2 = MO.corner_uvs(o, h, lists)
                good = True
                for j in range(3):
                    p = V[o.faces[h][j]]
                    w = MO.weights(tri[0], tri[1], tri[2], p)
                    if (abs(dot(sub(p, tri[0]), ns[s])) > 0.002 or math.dist(MO.mix(uv, w), uv2[j]) > 0.004
                            or (keep_light and lm and lm2 and math.dist(MO.mix(lm, w), lm2[j]) > 0.0008)):
                        good = False
                        break
                if good:
                    left.discard(h)
                    g.add(h)
                    st.append(h)
        regions.append((g, tri, uv, lm))
    need = set(c[v] for fi in range(len(o.faces)) if fi not in faces or area[fi] <= 1e-9 for v in o.faces[fi][:3])
    jobs = []
    for r in regions:
        end = MO.region_end(o, r[0], c, users) if len(r[0]) > 1 else None
        total = sum(area[f] for f in r[0])
        if end is None or abs(
                sum(dot(MO.area2(l.pts), ns[min(r[0])]) for l in end.loops) - total) > 1e-3 * total:
            need.update(c[v] for f in r[0] for v in o.faces[f][:3])
            continue
        for l in end.loops:
            m = len(l.ids)
            for i in range(m):
                a, b = unit(sub(l.pts[i], l.pts[i - 1])), unit(sub(l.pts[(i + 1) % m], l.pts[i]))
                if dot(a, b) < 0.9999995:
                    need.add(c[l.ids[i]])
        jobs.append((r, end))
    plans = {}
    again = True
    while again:
        again = False
        for k, (r, end) in enumerate(jobs):
            if plans.get(k) == "leave":
                continue
            loops = [[i for i in l.ids if c[i] in need] for l in end.loops]
            mark = sum(len(l) for l in loops)
            if k in plans and plans[k][0] == mark:
                continue
            tris = fill_flat(V, loops, ns[min(r[0])]) if min(len(l) for l in loops) >= 3 and mark <= 260 else None
            if tris is None or len(tris) >= len(r[0]):
                if mark < end.edges() or tris is None:
                    n0 = len(need)
                    need.update(c[i] for l in end.loops for i in l.ids)
                    again = again or len(need) > n0
                plans[k] = "leave"
            else:
                plans[k] = (mark, tris)
    drop, made = set(), set()
    for k, (r, end) in enumerate(jobs):
        if plans[k] == "leave":
            continue
        g, tri, uv, lm = r
        for t in plans[k][1]:
            w = [MO.weights(tri[0], tri[1], tri[2], V[i]) for i in t]
            made.add(MO.put_face(o, lists, t, min(g), [MO.mix(uv, x) for x in w],
                                 [MO.mix(lm, x) for x in w] if lm else None))
        drop |= g
    if not drop:
        return "Nothing to merge: no flat sides are cut into more faces than they need."
    keep_track(o, drop, ())
    VM.drop_unused(o)
    ME.compact_uvs(o)
    o.edited = True
    return len(drop) - len(made)


def roughen(o, ids, amount, axis, seed):
    MO.open_up(o)
    c = VM.canon(o)
    rnd = random.Random(int(seed))
    keys = sorted(set(c[i] for i in ids))
    move = {}
    for k in keys:
        d = [rnd.uniform(-amount, amount) for _ in range(3)]
        move[k] = tuple(d[i] if axis == "all" or "xyz"[i] == axis else 0.0 for i in range(3))
    n = 0
    for i in range(len(o.verts)):
        if c[i] in move:
            o.verts[i] = add(o.verts[i], move[c[i]])
            n += 1
    o.edited = True
    return n


def round_off(o, ids, amount):
    MO.open_up(o)
    c = VM.canon(o)
    keys = set(c[i] for i in ids)
    pts = [o.verts[k] for k in keys]
    cen = tuple((min(p[k] for p in pts) + max(p[k] for p in pts)) * 0.5 for k in range(3))
    r = sum(math.dist(p, cen) for p in pts) / len(pts)
    if r < 1e-6:
        return "Round: pick more than one place."
    n = 0
    for i in range(len(o.verts)):
        if c[i] in keys and math.dist(o.verts[i], cen) > 1e-6:
            o.verts[i] = lerp(o.verts[i], add(cen, mul(unit(sub(o.verts[i], cen)), r)), amount)
            n += 1
    o.edited = True
    return n


def edge_chains(o, edges):
    near = {}
    for a, b in edges:
        near.setdefault(a, set()).add(b)
        near.setdefault(b, set()).add(a)
    if any(len(v) > 2 for v in near.values()):
        return None
    out, left = [], set(near)
    while left:
        start = next((v for v in sorted(left) if len(near[v]) == 1), min(left))
        ids, cur, prev = [start], start, None
        left.discard(start)
        closed = False
        while True:
            nx = [v for v in near[cur] if v != prev]
            step = next((v for v in sorted(nx) if v in left), None)
            if step is None:
                closed = len(ids) > 2 and start in nx
                break
            prev, cur = cur, step
            left.discard(cur)
            ids.append(cur)
        out.append((ids, closed))
    return out


class Rod(object):

    def __init__(self, thick, sides, scale):
        self.v, self.f, self.uv = [], [], []
        self.sides = int(max(3, min(32, sides)))
        self.r = thick * 0.5 * (math.sqrt(2.0) if self.sides == 4 else 1.0)
        self.off = math.pi / self.sides if self.sides == 4 else 0.0
        self.scale = scale
        self.round = max(1.0, round(2.0 * math.pi * self.r * scale))

    def face(self, tri, uv):
        n = len(self.uv)
        self.uv += uv
        self.f.append(tuple(tri) + (n, n + 1, n + 2))

    def run(self, pts, closed, up):
        m = len(pts)
        segs = [unit(sub(pts[(i + 1) % m], pts[i])) for i in range(m if closed else m - 1)]
        d = segs[0]
        side = sub(up, mul(d, dot(up, d)))
        if size(side) < 1e-3:
            side = side_axes(d)[0]
        side = unit(side)
        w = cross(d, side)
        ring = []
        for i in range(self.sides):
            a = 2.0 * math.pi * i / self.sides + self.off
            ring.append(add(pts[0], add(mul(side, self.r * math.cos(a)), mul(w, self.r * math.sin(a)))))

        def onto(ring, d, p, n):
            k = dot(d, n)
            return [add(q, mul(d, dot(sub(p, q), n) / k)) for q in ring]
        if closed:
            b = add(segs[-1], segs[0])
            if size(b) < 0.35:
                return False
            ring = onto(ring, segs[0], pts[0], unit(b))
        rings, along = [ring], [0.0]
        for i in range(1, m):
            if i == m - 1 and not closed:
                n = segs[-1]
            else:
                n = add(segs[i - 1], segs[i])
                if size(n) < 0.35:
                    return False
                n = unit(n)
            rings.append(onto(rings[-1], segs[i - 1], pts[i], n))
            along.append(along[-1] + math.dist(pts[i], pts[i - 1]) * self.scale)
        base = len(self.v)
        for r in rings:
            self.v += r
        s = self.sides
        shift = 0
        if closed:
            last = onto(rings[-1], segs[-1], pts[0], unit(add(segs[-1], segs[0])))
            shift = min(range(s), key=lambda k: sum(math.dist(last[i], ring[(i + k) % s]) ** 2 for i in range(s)))
            along.append(along[-1] + math.dist(pts[0], pts[-1]) * self.scale)
        for k in range(m if closed else m - 1):
            wrap = k == m - 1
            for i in range(s):
                j = (i + 1) % s
                a, b = base + k * s + i, base + k * s + j
                if wrap:
                    q, r = base + (i + shift) % s, base + (j + shift) % s
                else:
                    q, r = a + s, b + s
                u0, u1 = self.round * i / s, self.round * (i + 1) / s
                v0, v1 = along[k], along[k + 1]
                self.face((a, b, r), [(u0, v0), (u1, v0), (u1, v1)])
                self.face((a, r, q), [(u0, v0), (u1, v1), (u0, v1)])
        if not closed:
            e = base + (m - 1) * s
            flat = [(self.r * math.cos(2 * math.pi * i / s) * self.scale, self.r * math.sin(2 * math.pi * i / s) * self.scale)
                    for i in range(s)]
            for i in range(1, s - 1):
                self.face((base, base + i + 1, base + i), [flat[0], flat[i + 1], flat[i]])
                self.face((e, e + i, e + i + 1), [flat[0], flat[i], flat[i + 1]])
        return True


def edge_up(o, users, ns, a, b):
    n = (0.0, 0.0, 0.0)
    for f in list(users.get((a, b), ())) + list(users.get((b, a), ())):
        n = add(n, ns[f])
    return unit(n)


def rod_along(o, edges, thick, sides, bars=False):
    if thick <= 0:
        return "The thickness must be more than 0."
    c = VM.canon(o)
    users = MO.edge_users(o, c)
    ns = MO.tri_normals(o)
    edges = sorted(set((min(c[a], c[b]), max(c[a], c[b])) for a, b in edges))
    if not edges:
        return "Pick at least two vertices with an edge between them."
    touch = [f for a, b in edges for f in users.get((a, b), []) + users.get((b, a), [])]
    rod = Rod(thick, sides, ME.uv_scale_estimate(o, touch))
    if bars:
        if len(edges) > 600:
            return "That is %d edges, bars work for up to 600." % len(edges)
        for a, b in edges:
            p, q = o.verts[a], o.verts[b]
            d = mul(unit(sub(q, p)), thick * 0.5)
            rod.run([sub(p, d), add(q, d)], False, edge_up(o, users, ns, a, b))
    else:
        chains = edge_chains(o, edges)
        if chains is None:
            return "Pipe: the picked edges must make a line or a ring, without branches."
        for ids, closed in chains:
            if not rod.run([o.verts[i] for i in ids], closed, edge_up(o, users, ns, ids[0], ids[1])):
                return "Pipe: the line turns back on itself too sharply at one corner."
    rod.src = touch[0]
    return rod


def seen_between(o, ids=None):
    c = VM.canon(o)
    e = MO.seen_edges(o, c, MO.edge_users(o, c), MO.tri_normals(o))
    if ids is None:
        return e
    keys = set(c[i] for i in ids)
    return set(x for x in e if x[0] in keys and x[1] in keys)


def sharp_verts(o, degrees):
    c = VM.canon(o)
    users = MO.edge_users(o, c)
    ns = MO.tri_normals(o)
    lim = math.cos(math.radians(degrees))
    out = set()
    for (a, b), fs in users.items():
        back = users.get((b, a), ())
        if len(fs) == 1 and len(back) == 1 and dot(ns[fs[0]], ns[back[0]]) < lim:
            out.update((a, b))
    return VM.stacked(o, out) if out else out


class MeshOps2Mixin(object):

    def _mo_parts(self, o, vm, ids):
        if not ids:
            return set(range(len(o.faces)))
        if vm:
            keys = VM.stacked(o, ids)
            ids = set(fi for fi, f in enumerate(o.faces) if any(v in keys for v in f[:3]))
        return set().union(*[p for p in ME.loose_parts(o) if p & ids])

    def _mo_where(self, o, vm, ids):
        vs = ids if vm else ME.face_vert_ids(o, ids)
        pts = [o.verts[v] for v in vs] or [o.verts[v] for v in ME.face_vert_ids(o, range(len(o.faces)))]
        return tuple((min(p[k] for p in pts) + max(p[k] for p in pts)) * 0.5 for k in range(3))

    def mesh_plane_cut(self):
        o, vm, ids = self._mo_target()
        if o is None:
            return
        ways = ["x", "y", "z"]
        three = "picked vertices"
        if vm and len(ids) >= 3:
            ways.append(three)
        v = self._mo_opts("planecut", "Cut with a plane", [
            (None, "Cuts straight through, like a saw. y is a level cut, x and z are upright.\n"
                   "To keep one half, above means the + side of that direction.", "note", None, None),
            ("way", "Direction", "choice", "y", tuple(ways)),
            ("where", "Where", "choice", "middle of what is picked", ("middle of what is picked", "exact position")),
            ("pos", "Exact position", "float", 0.0, None),
            ("keep", "Keep", "choice", "both", ("both", "above", "below")),
            ("fill", "Close the cut side", "bool", True, None)])
        if not v:
            return
        cen = self._mo_where(o, vm, ids)
        if v["way"] == three:
            c = VM.canon(o)
            pts = [o.verts[i] for i in sorted(set(c[i] for i in ids))]
            n = (0.0, 0.0, 0.0)
            if len(pts) >= 3:
                n = max((cross(sub(b, pts[0]), sub(q, pts[0])) for b in pts[1:12] for q in pts[1:12]), key=size)
            if size(n) < 1e-9:
                self.log("Cut: pick 3 vertices that are not in one line.")
                return
            if max(n, key=abs) < 0:
                n = mul(n, -1.0)
            p = pts[0]
        else:
            n = AXES[v["way"]]
            p = mul(n, v["pos"]) if v["where"] == "exact position" else cen
        part = self._mo_parts(o, vm, ids)
        self._mo_run(o, "plane cut", lambda: plane_cut(o, n, p, v["keep"], v["fill"], part),
                     lambda r: "Cut through%s." % ("" if v["keep"] == "both" else ", kept the part %s" % v["keep"]),
                     verts=lambda r: r["ring"], faces=(lambda r: r["faces"]) if not vm and v["keep"] != "both" else None)

    def mesh_mirror_half(self):
        o, vm, ids = self._mo_target()
        if o is None:
            return
        v = self._mo_opts("mirrorhalf", "Mirror one half onto the other", [
            (None, "Model one half and get the other for free. Works on the whole object:\n"
                   "the other half is thrown away and replaced.", "note", None, None),
            ("axis", "Direction", "choice", "x", ("x", "y", "z")),
            ("keep", "Keep the side", "choice", "+", ("+", "-")),
            ("where", "Middle", "choice", "middle of what is picked", ("middle of what is picked", "exact position")),
            ("pos", "Exact position", "float", 0.0, None)])
        if not v:
            return
        k = "xyz".index(v["axis"])
        at = v["pos"] if v["where"] == "exact position" else self._mo_where(o, vm, ids)[k]
        self._mo_run(o, "mirror half", lambda: mirror_half(o, v["axis"], at, v["keep"]),
                     "Mirrored the %s side across %s = %.2f." % (v["keep"], v["axis"], at), faces=lambda r: r)

    def mesh_spin(self):
        o, vm, ids = self._mo_target(True)
        if o is None:
            return
        faces = self._mo_faces(o, vm, ids)
        if not faces:
            self.log("Curved extrude: pick all corners of at least one face.")
            return
        v = self._mo_opts("spin", "Curved extrude", [
            (None, "Pulls the picked faces out along a curve: bent corridors, arches, pipe elbows.\n"
                   "A flat sheet with angle 360 makes a full ring.", "note", None, None),
            ("way", "Turns", "choice", "right", ("right", "left", "up", "down")),
            ("angle", "Angle", "float", 90.0, None),
            ("radius", "Radius (middle of the faces to the turning point)", "float", 6.0, None),
            ("steps", "Steps", "int", 8, None)])
        if v:
            self._mo_run(o, "curved extrude", lambda: spin(o, faces, v["way"], v["radius"], v["angle"], v["steps"]),
                         "Extruded along a curve.", faces=lambda r: r)

    def _mo_deform(self, kind, title, note, fields, msg):
        o, vm, ids = self._mo_target()
        if o is None:
            return
        part = self._mo_parts(o, vm, ids)
        v = self._mo_opts(kind, title, [(None, note, "note", None, None),
                                        ("axis", "Along", "choice", "y", ("x", "y", "z"))] + fields
                          + [("cuts", "Extra cuts first (smoother)", "int", 8, None)])
        if v:
            self._mo_run(o, kind, lambda: deform(o, part, kind, v["axis"], v["amount"], v.get("to", "x"), v["cuts"]),
                         msg, faces=lambda r: r)

    def mesh_bend(self):
        self._mo_deform("bend", "Bend", "Bends the whole piece. The low end stays where it is.",
                        [("amount", "Angle", "float", 45.0, None),
                         ("to", "Towards", "choice", "x", ("x", "-x", "y", "-y", "z", "-z"))], "Bent.")

    def mesh_twist(self):
        self._mo_deform("twist", "Twist", "Turns one end while the other stays, like a wrung towel.",
                        [("amount", "Angle", "float", 90.0, None)], "Twisted.")

    def mesh_taper(self):
        self._mo_deform("taper", "Taper", "Makes one end narrower or wider. 0.5 = half as wide, 0 = a point.",
                        [("amount", "Size at the far end", "float", 0.5, None)], "Tapered.")

    def mesh_poke(self):
        o, vm, ids = self._mo_target(True)
        if o is None:
            return
        faces = self._mo_faces(o, vm, ids)
        v = self._mo_opts("poke", "Poke: a point in the middle", [
            (None, "Puts a vertex in the middle of every picked flat side.\nHeight above 0 makes spikes, below 0 pits.",
             "note", None, None), ("height", "Height", "float", 1.0, None)])
        if v:
            self._mo_run(o, "poke", lambda: poke(o, faces, v["height"]),
                         lambda r: "Poked: %d faces." % len(r), faces=lambda r: r)

    def mesh_merge_flat(self):
        o, vm, ids = self._mo_target()
        if o is None:
            return
        faces = self._mo_faces(o, vm, ids)
        v = self._mo_opts("mergeflat", "Merge flat faces", [
            (None, "Removes cuts that do nothing on flat sides, so the object has fewer faces.\n"
                   "The shape and texture stay the same.", "note", None, None),
            ("light", "Keep the baked light (merges less)", "bool", True, None)])
        if v:
            self._mo_run(o, "merge flat faces", lambda: merge_flat(o, faces, v["light"]),
                         lambda r: "Merged flat faces: %d fewer, %d left." % (r, len(o.faces)))

    def _mo_verts(self, o, vm, ids):
        if not ids:
            return set(range(len(o.verts)))
        return VM.stacked(o, ids if vm else ME.face_vert_ids(o, ids))

    def mesh_roughen(self):
        o, vm, ids = self._mo_target()
        if o is None:
            return
        vs = self._mo_verts(o, vm, ids)
        v = self._mo_opts("roughen", "Roughen", [
            (None, "Moves every vertex by a random bit: rocks, rubble, uneven ground.\n"
                   "Subdivide first if there are few vertices.", "note", None, None),
            ("amount", "At most", "float", 0.3, None),
            ("axis", "Direction", "choice", "all", ("all", "x", "y", "z")),
            ("seed", "Variation number", "int", 1, None)])
        if v:
            self._mo_run(o, "roughen", lambda: roughen(o, vs, abs(v["amount"]), v["axis"], v["seed"]),
                         "Roughened.", verts=lambda r: vs, faces=None if vm else (lambda r: ids))

    def mesh_round(self):
        o, vm, ids = self._mo_target()
        if o is None:
            return
        vs = self._mo_verts(o, vm, ids)
        v = self._mo_opts("round", "Make it round", [
            (None, "Moves the vertices onto a ball. 1 = fully round, 0.5 = half way.\nSubdivide a box first.",
             "note", None, None), ("amount", "How much", "float", 1.0, None)])
        if v:
            self._mo_run(o, "make round", lambda: round_off(o, vs, max(0.0, min(1.0, v["amount"]))),
                         "Made it rounder.", verts=lambda r: vs, faces=None if vm else (lambda r: ids))

    def _mo_rod(self, key, title, note, sides, bars):
        o, vm, ids = self._mo_target(not bars)
        if o is None:
            return
        if vm and ids:
            edges = seen_between(o, ids)
        elif ids and not bars:
            edges = MO.border_edges(o, ids)
        elif ids:
            edges = seen_between(o, ME.face_vert_ids(o, ids))
        else:
            edges = seen_between(o)
        v = self._mo_opts(key, title, [(None, note, "note", None, None),
                                       ("thick", "Thickness", "float", 0.4, None),
                                       ("sides", "Sides (4 = square)", "int", sides, None)])
        if not v:
            return
        r = rod_along(o, edges, v["thick"], v["sides"], bars)
        if isinstance(r, str):
            self.log(r)
            return
        self.push_undo(title.lower())
        tex = None
        if o.face_tex_ids and r.src < len(o.face_tex_ids):
            tex = o.face_tex_ids[r.src]
        if tex is None or tex < 0:
            tex = o.global_tex_id if getattr(o, "global_tex_id", None) is not None else getattr(o, "tex_id", 0)
        new = core.EdObject(self.doc.unique_object_name("bars" if bars else "pipe"), r.v, r.f, r.uv, tex_id=tex)
        new.face_uvs = [f[3:6] for f in r.f]
        self.doc.objects.append(new)
        self.doc.mark_geometry_dirty()
        if vm:
            self._toggle_vert_mode()
        elif getattr(self, "face_mode", False):
            self._toggle_face_mode()
        self.face_sel = None
        self.vert_sel = None
        self._select_new(new)
        self.log("Made %s with %d faces, a new object. The old one is still there." % (new.name, len(new.faces)))

    def mesh_pipe(self):
        self._mo_rod("pipe", "Pipe along the picked edges",
                     "Lays a pipe, cable or rail along the edges between the picked vertices,\n"
                     "or around the border of the picked faces. It becomes a new object.", 8, False)

    def mesh_bars(self):
        self._mo_rod("bars", "Bars along every edge",
                     "Turns the edges into bars: grates, cages, window frames, scaffolding.\n"
                     "It becomes a new object. Delete the old one if you only want the bars.", 4, True)

    def mesh_pick_direction(self):
        o, vm, ids = self._mo_target(True)
        if o is None:
            return
        if vm:
            self.log("Same direction: use it in face mode (Shift+F).")
            return
        ns = [ME.face_normal(o, i) for i in ids]
        got = set(i for i in range(len(o.faces)) if any(dot(ME.face_normal(o, i), n) > 0.985 for n in ns))
        self.em_set(o, got, "facing the same way")

    def mesh_pick_sharp(self):
        o, vm, _ids = self._mo_target()
        if o is None:
            return
        if not vm:
            self.log("Sharp edges: use it in vertex mode (Shift+V).")
            return
        self.vert_set(o, sharp_verts(o, 30.0), msg="sharp edges")

    def mesh_ops(self):
        return (
            ("Cut", (("Bevel edges\u2026 (Ctrl+B)", self.mesh_bevel), ("Loop cut\u2026 (Ctrl+R)", self.mesh_loop_cut),
                     ("Cut with a plane\u2026 (K on faces)", self.mesh_plane_cut),
                     ("Cut out a drawn shape\u2026", self.cut_dialog), ("Subdivide\u2026", self.mesh_subdivide),
                     ("Merge flat faces\u2026", self.mesh_merge_flat))),
            ("Build", (("Curved extrude\u2026", self.mesh_spin),
                       ("Inset / raise by an exact amount\u2026", self.mesh_inset_exact),
                       ("Poke, spikes\u2026", self.mesh_poke), ("Fill holes", self.mesh_fill_holes),
                       ("Give it thickness\u2026", self.mesh_thicken),
                       ("Mirror one half onto the other\u2026", self.mesh_mirror_half),
                       ("Pipe along the picked edges\u2026", self.mesh_pipe),
                       ("Bars along every edge\u2026", self.mesh_bars))),
            ("Shape", (("Bend\u2026", self.mesh_bend), ("Twist\u2026", self.mesh_twist), ("Taper\u2026", self.mesh_taper),
                       ("Push or pull along the surface\u2026", self.mesh_push_pull),
                       ("Make it round\u2026", self.mesh_round), ("Roughen\u2026", self.mesh_roughen))),
            ("Select", (("Edge loop (Alt+L)", self.mesh_edge_loop), ("Sharp edges", self.mesh_pick_sharp),
                        ("Faces facing the same way", self.mesh_pick_direction))))
