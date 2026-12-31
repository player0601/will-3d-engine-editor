
import math


class VertSel:

    __slots__ = ("obj", "ids")

    def __init__(self, obj, ids=None):
        self.obj = obj
        self.ids = set(ids or ())

    def __bool__(self):
        return bool(self.ids)

    def __len__(self):
        return len(self.ids)

    def valid(self):
        n = len(self.obj.verts or ())
        self.ids = set(i for i in self.ids if 0 <= i < n)
        return self.ids


def select_all(o):
    return set(range(len(o.verts or ())))


def invert(o, ids):
    return set(range(len(o.verts or ()))) - set(ids)


def grow(o, ids):
    want = set(ids)
    out = set(want)
    for f in (o.faces or ()):
        tri = f[:3]
        if want.intersection(tri):
            out.update(tri)
    return out


def shrink(o, ids):
    want = set(ids)
    edge = set()
    for f in (o.faces or ()):
        tri = f[:3]
        if not want.issuperset(tri):
            edge.update(v for v in tri if v in want)
    return want - edge


def connected(o, seed):
    adj = {}
    for f in (o.faces or ()):
        a, b, c = f[0], f[1], f[2]
        for x, y in ((a, b), (b, c), (c, a)):
            adj.setdefault(x, set()).add(y)
            adj.setdefault(y, set()).add(x)
    seen = set()
    stack = [seed]
    while stack:
        v = stack.pop()
        if v in seen:
            continue
        seen.add(v)
        stack.extend(adj.get(v, ()) - seen)
    return seen


def select_in_box(o, lo, hi):
    out = set()
    for i, v in enumerate(o.verts or ()):
        if (lo[0] <= v[0] <= hi[0] and lo[1] <= v[1] <= hi[1]
                and lo[2] <= v[2] <= hi[2]):
            out.add(i)
    return out


def select_same_height(o, ids, tol=0.001):
    ys = [o.verts[i][1] for i in ids if 0 <= i < len(o.verts)]
    if not ys:
        return set(ids)
    out = set()
    for i, v in enumerate(o.verts):
        if any(abs(v[1] - y) <= tol for y in ys):
            out.add(i)
    return out


def bounds(o, ids):
    pts = [o.verts[i] for i in ids if 0 <= i < len(o.verts)]
    if not pts:
        return None
    lo = [min(p[k] for p in pts) for k in range(3)]
    hi = [max(p[k] for p in pts) for k in range(3)]
    mid = [(lo[k] + hi[k]) * 0.5 for k in range(3)]
    return tuple(lo), tuple(hi), tuple(mid)


def move(o, ids, dx=0.0, dy=0.0, dz=0.0):
    n = 0
    verts = o.verts
    for i in ids:
        if 0 <= i < len(verts):
            x, y, z = verts[i]
            verts[i] = (x + dx, y + dy, z + dz)
            n += 1
    if n:
        o.edited = True
    return n


def set_axis(o, ids, axis, value):
    n = 0
    verts = o.verts
    for i in ids:
        if 0 <= i < len(verts):
            v = list(verts[i])
            v[axis] = float(value)
            verts[i] = tuple(v)
            n += 1
    if n:
        o.edited = True
    return n


def scale(o, ids, sx=1.0, sy=1.0, sz=1.0, about=None):
    n = 0
    b = bounds(o, ids)
    if b is None:
        return 0
    px, py, pz = about if about is not None else b[2]
    verts = o.verts
    for i in ids:
        if 0 <= i < len(verts):
            x, y, z = verts[i]
            verts[i] = (px + (x - px) * sx,
                        py + (y - py) * sy,
                        pz + (z - pz) * sz)
            n += 1
    if n:
        o.edited = True
    return n


def snap(o, ids, step=1.0, axes=(0, 1, 2)):
    if step <= 0:
        return 0
    n = 0
    verts = o.verts
    for i in ids:
        if not (0 <= i < len(verts)):
            continue
        v = list(verts[i])
        for a in axes:
            v[a] = round(v[a] / step) * step
        verts[i] = tuple(v)
        n += 1
    if n:
        o.edited = True
    return n


def smooth(o, ids, amount=0.5, axes=(0, 1, 2)):
    adj = {}
    for f in (o.faces or ()):
        a, b, c = f[0], f[1], f[2]
        for x, y in ((a, b), (b, c), (c, a)):
            adj.setdefault(x, set()).add(y)
            adj.setdefault(y, set()).add(x)
    verts = o.verts
    amount = max(0.0, min(1.0, float(amount)))
    moved = {}
    for i in ids:
        nb = adj.get(i)
        if not nb or not (0 <= i < len(verts)):
            continue
        ax = sum(verts[j][0] for j in nb) / len(nb)
        ay = sum(verts[j][1] for j in nb) / len(nb)
        az = sum(verts[j][2] for j in nb) / len(nb)
        p = list(verts[i])
        for a, t in ((0, ax), (1, ay), (2, az)):
            if a in axes:
                p[a] += (t - p[a]) * amount
        moved[i] = tuple(p)
    for i, p in moved.items():
        verts[i] = p
    if moved:
        o.edited = True
    return len(moved)


def weld(o, ids=None, tol=0.001):
    verts = o.verts or []
    if not verts:
        return 0, 0
    pool = set(range(len(verts))) if ids is None else set(ids)
    cell = max(tol, 1e-6)
    grid = {}
    remap = list(range(len(verts)))
    merged = 0
    for i in sorted(pool):
        x, y, z = verts[i]
        key = (int(math.floor(x / cell)), int(math.floor(y / cell)),
               int(math.floor(z / cell)))
        hit = None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for j in grid.get((key[0] + dx, key[1] + dy, key[2] + dz), ()):
                        p = verts[j]
                        if (abs(p[0] - x) <= tol and abs(p[1] - y) <= tol
                                and abs(p[2] - z) <= tol):
                            hit = j
                            break
                    if hit is not None:
                        break
                if hit is not None:
                    break
            if hit is not None:
                break
        if hit is None:
            grid.setdefault(key, []).append(i)
        else:
            remap[i] = hit
            merged += 1
    if not merged:
        return 0, 0

    keep_faces, keep_idx = [], []
    for fi, f in enumerate(o.faces or ()):
        a, b, c = remap[f[0]], remap[f[1]], remap[f[2]]
        if a == b or b == c or c == a:
            continue
        keep_faces.append((a, b, c) + tuple(f[3:]))
        keep_idx.append(fi)
    dropped = len(o.faces or ()) - len(keep_faces)

    used = sorted({v for f in keep_faces for v in f[:3]})
    new_of = {v: k for k, v in enumerate(used)}
    o.verts = [verts[v] for v in used]
    o.faces = [(new_of[f[0]], new_of[f[1]], new_of[f[2]]) + tuple(f[3:])
               for f in keep_faces]
    for attr in ("face_uvs", "face_tex_ids", "face_tex2", "lm_face_uvs"):
        cur = getattr(o, attr, None)
        if cur and len(cur) >= len(keep_idx):
            setattr(o, attr, [cur[i] for i in keep_idx])
    o.edited = True
    return merged, dropped


def face_uv_indices(o, fi):
    if o.face_uvs and fi < len(o.face_uvs):
        return tuple(o.face_uvs[fi])
    f = o.faces[fi]
    return tuple(f[3:6]) if len(f) >= 6 else (0, 0, 0)


def uv_of(o, k):
    pool = o.uv_points or []
    return pool[k] if 0 <= k < len(pool) else (0.0, 0.0)


def uvs_for_faces(o, face_ids):
    out = set()
    for fi in face_ids:
        if 0 <= fi < len(o.faces):
            out.update(face_uv_indices(o, fi))
    return out


def unweld_uvs(o, face_ids):
    want = set(fi for fi in face_ids if 0 <= fi < len(o.faces))
    if not want:
        return set()
    outside = set()
    for fi in range(len(o.faces)):
        if fi not in want:
            outside.update(face_uv_indices(o, fi))
    pool = list(o.uv_points or [])
    fuv = [tuple(x) for x in (o.face_uvs or [])]
    if len(fuv) < len(o.faces):
        fuv = [face_uv_indices(o, i) for i in range(len(o.faces))]
    copies = {}
    touched = set()
    for fi in want:
        tri = list(fuv[fi])
        for k in range(3):
            u = tri[k]
            if u in outside:
                nk = copies.get(u)
                if nk is None:
                    nk = len(pool)
                    pool.append(uv_of(o, u))
                    copies[u] = nk
                tri[k] = nk
            touched.add(tri[k])
        fuv[fi] = tuple(tri)
    o.uv_points = pool
    o.face_uvs = fuv
    o.faces = [(f[0], f[1], f[2]) + fuv[i] for i, f in enumerate(o.faces)]
    if copies:
        o.edited = True
    return touched


def move_uvs(o, uv_ids, du=0.0, dv=0.0):
    pool = o.uv_points
    n = 0
    for k in uv_ids:
        if 0 <= k < len(pool):
            u, v = pool[k]
            pool[k] = (u + du, v + dv)
            n += 1
    if n:
        o.edited = True
    return n


def scale_uvs(o, uv_ids, su=1.0, sv=1.0, about=None):
    pool = o.uv_points
    pts = [pool[k] for k in uv_ids if 0 <= k < len(pool)]
    if not pts:
        return 0
    if about is None:
        cu = (min(p[0] for p in pts) + max(p[0] for p in pts)) * 0.5
        cv = (min(p[1] for p in pts) + max(p[1] for p in pts)) * 0.5
    else:
        cu, cv = about
    n = 0
    for k in uv_ids:
        if 0 <= k < len(pool):
            u, v = pool[k]
            pool[k] = (cu + (u - cu) * su, cv + (v - cv) * sv)
            n += 1
    if n:
        o.edited = True
    return n


def rotate_uvs(o, uv_ids, degrees, about=None):
    pool = o.uv_points
    pts = [pool[k] for k in uv_ids if 0 <= k < len(pool)]
    if not pts:
        return 0
    if about is None:
        cu = (min(p[0] for p in pts) + max(p[0] for p in pts)) * 0.5
        cv = (min(p[1] for p in pts) + max(p[1] for p in pts)) * 0.5
    else:
        cu, cv = about
    a = math.radians(float(degrees))
    ca, sa = math.cos(a), math.sin(a)
    n = 0
    for k in uv_ids:
        if 0 <= k < len(pool):
            u, v = pool[k]
            du, dv = u - cu, v - cv
            pool[k] = (cu + du * ca - dv * sa, cv + du * sa + dv * ca)
            n += 1
    if n:
        o.edited = True
    return n


def flip_uvs(o, uv_ids, axis="u"):
    pool = o.uv_points
    pts = [pool[k] for k in uv_ids if 0 <= k < len(pool)]
    if not pts:
        return 0
    i = 0 if axis == "u" else 1
    c = (min(p[i] for p in pts) + max(p[i] for p in pts)) * 0.5
    n = 0
    for k in uv_ids:
        if 0 <= k < len(pool):
            p = list(pool[k])
            p[i] = 2.0 * c - p[i]
            pool[k] = tuple(p)
            n += 1
    if n:
        o.edited = True
    return n


def snap_uvs(o, uv_ids, step=0.25):
    step = float(step)
    if step <= 0:
        return 0
    pool = o.uv_points
    n = 0
    for k in uv_ids:
        if 0 <= k < len(pool):
            u, v = pool[k]
            pool[k] = (round(u / step) * step, round(v / step) * step)
            n += 1
    if n:
        o.edited = True
    return n


def uv_bounds(o, uv_ids=None):
    pool = o.uv_points or []
    ks = range(len(pool)) if uv_ids is None else uv_ids
    pts = [pool[k] for k in ks if 0 <= k < len(pool)]
    if not pts:
        return None
    return ((min(p[0] for p in pts), min(p[1] for p in pts)),
            (max(p[0] for p in pts), max(p[1] for p in pts)))


AXES = {"x": 0, "y": 1, "z": 2}


def _tri_normal(o, fi):
    f = o.faces[fi]
    a, b, c = (o.verts[f[0]], o.verts[f[1]], o.verts[f[2]])
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    return (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)


def _plane_axes(axis):
    if axis == 1:
        return (0, 1.0), (2, -1.0)
    if axis == 0:
        return (2, 1.0), (1, -1.0)
    return (0, 1.0), (1, -1.0)


def project_planar(o, face_ids=None, axis="y", scale_=1.0, offset=(0.0, 0.0),
                   origin=None):
    ax = AXES.get(axis, 1) if isinstance(axis, str) else int(axis)
    ids = [fi for fi in (range(len(o.faces)) if face_ids is None
                         else face_ids) if 0 <= fi < len(o.faces)]
    if not ids:
        return 0
    (ua, us), (va, vs) = _plane_axes(ax)
    if origin is None:
        pts = [o.verts[v] for fi in ids for v in o.faces[fi][:3]]
        origin = (min(p[0] for p in pts), min(p[1] for p in pts),
                  min(p[2] for p in pts))

    pool = list(o.uv_points or [])
    fuv = [tuple(x) for x in (o.face_uvs or [])]
    if len(fuv) < len(o.faces):
        fuv = [face_uv_indices(o, i) for i in range(len(o.faces))]

    made = {}
    for fi in ids:
        f = o.faces[fi]
        tri = []
        for k in range(3):
            vi = f[k]
            j = made.get(vi)
            if j is None:
                p = o.verts[vi]
                j = len(pool)
                pool.append(((p[ua] - origin[ua]) * us * scale_ + offset[0],
                             (p[va] - origin[va]) * vs * scale_ + offset[1]))
                made[vi] = j
            tri.append(j)
        fuv[fi] = tuple(tri)

    o.uv_points = pool
    o.face_uvs = fuv
    o.faces = [(f[0], f[1], f[2]) + fuv[i] for i, f in enumerate(o.faces)]
    o.edited = True
    return len(made)


def compact_uvs(o):
    pool = o.uv_points or []
    if not pool:
        return 0
    fuv = [tuple(x) for x in (o.face_uvs or [])]
    if len(fuv) < len(o.faces):
        fuv = [face_uv_indices(o, i) for i in range(len(o.faces))]
    used = sorted({k for t in fuv for k in t if 0 <= k < len(pool)})
    if len(used) == len(pool):
        return 0
    new_of = {k: i for i, k in enumerate(used)}
    o.uv_points = [pool[k] for k in used]
    o.face_uvs = [tuple(new_of.get(k, 0) for k in t) for t in fuv]
    o.faces = [(f[0], f[1], f[2]) + o.face_uvs[i]
               for i, f in enumerate(o.faces)]
    o.edited = True
    return len(pool) - len(used)


def project_box(o, face_ids=None, scale_=1.0, offset=(0.0, 0.0), origin=None):
    ids = list(range(len(o.faces))) if face_ids is None else list(face_ids)
    if not ids:
        return 0
    if origin is None:
        pts = [o.verts[v] for fi in ids for v in o.faces[fi][:3]]
        origin = (min(p[0] for p in pts), min(p[1] for p in pts),
                  min(p[2] for p in pts))
    groups = {0: [], 1: [], 2: []}
    for fi in ids:
        nx, ny, nz = _tri_normal(o, fi)
        a = max(((abs(nx), 0), (abs(ny), 1), (abs(nz), 2)))[1]
        groups[a].append(fi)
    total = 0
    for a, fis in groups.items():
        if fis:
            total += project_planar(o, fis, axis=a, scale_=scale_,
                                    offset=offset, origin=origin)
    compact_uvs(o)
    return total


def fit_uvs(o, face_ids=None, margin=0.0):
    ids = list(range(len(o.faces))) if face_ids is None else list(face_ids)
    uvs = uvs_for_faces(o, ids)
    b = uv_bounds(o, uvs)
    if b is None:
        return 0
    (u0, v0), (u1, v1) = b
    du, dv = max(u1 - u0, 1e-9), max(v1 - v0, 1e-9)
    span = max(du, dv)
    k = (1.0 - 2.0 * margin) / span
    ou = margin + (span - du) * 0.5 * k
    ov = margin + (span - dv) * 0.5 * k
    pool = o.uv_points
    n = 0
    for j in uvs:
        if 0 <= j < len(pool):
            u, v = pool[j]
            pool[j] = ((u - u0) * k + ou, (v - v0) * k + ov)
            n += 1
    if n:
        o.edited = True
    return n


def uv_stats(o, face_ids=None):
    ids = list(range(len(o.faces))) if face_ids is None else list(face_ids)
    uvs = uvs_for_faces(o, ids)
    b = uv_bounds(o, uvs)
    if b is None:
        return (0, (0.0, 0.0), (0.0, 0.0), 0.0)
    (u0, v0), (u1, v1) = b
    return (len(uvs), (u0, u1), (v0, v1), max(u1 - u0, v1 - v0))


def _face_count_lists(o):
    n = len(o.faces or ())
    return [a for a in ("face_uvs", "face_tex_ids", "face_tex2", "lm_face_uvs")
            if getattr(o, a, None) and len(getattr(o, a)) == n]


def _detach(o):
    o.verts = list(o.verts or [])
    o.faces = list(o.faces or [])
    for a in ("face_uvs", "face_tex_ids", "face_tex2", "lm_face_uvs", "uv_points"):
        cur = getattr(o, a, None)
        if cur:
            setattr(o, a, list(cur))


def _append_face(o, tri, src, lists, uv3=None):
    sf = o.faces[src]
    if uv3 is None:
        uv3 = tuple(sf[3:6]) if len(sf) >= 6 else None
    o.faces.append(tuple(tri) + (tuple(uv3) if uv3 is not None else ()))
    for a in lists:
        cur = getattr(o, a)
        if a == "face_uvs" and uv3 is not None:
            cur.append(tuple(uv3))
        else:
            v = cur[src]
            cur.append(list(v) if isinstance(v, list) else v)
    return len(o.faces) - 1


def face_vert_ids(o, face_ids):
    out = set()
    for fi in face_ids:
        if 0 <= fi < len(o.faces):
            out.update(o.faces[fi][:3])
    return out


def face_normal(o, fi):
    n = _tri_normal(o, fi)
    l = math.sqrt(n[0] * n[0] + n[1] * n[1] + n[2] * n[2])
    return (n[0] / l, n[1] / l, n[2] / l) if l > 1e-12 else (0.0, 1.0, 0.0)


def region_normal(o, face_ids):
    s = [0.0, 0.0, 0.0]
    for fi in face_ids:
        if 0 <= fi < len(o.faces):
            n = _tri_normal(o, fi)
            for k in range(3):
                s[k] += n[k]
    l = math.sqrt(sum(c * c for c in s))
    return tuple(c / l for c in s) if l > 1e-12 else (0.0, 1.0, 0.0)


def boundary_edges(o, face_ids):
    ids = [fi for fi in face_ids if 0 <= fi < len(o.faces)]
    count = {}
    for fi in ids:
        a, b, c = o.faces[fi][:3]
        for x, y in ((a, b), (b, c), (c, a)):
            k = (min(x, y), max(x, y))
            count[k] = count.get(k, 0) + 1
    out = []
    for fi in ids:
        a, b, c = o.faces[fi][:3]
        for x, y in ((a, b), (b, c), (c, a)):
            if count[(min(x, y), max(x, y))] == 1:
                out.append((x, y, fi))
    return out


def select_all_faces(o):
    return set(range(len(o.faces or ())))


def invert_faces(o, ids):
    return set(range(len(o.faces or ()))) - set(ids)


def linked_faces(o, ids):
    seed = set(ids)
    if not seed:
        return set()
    adj = {}
    for fi, f in enumerate(o.faces):
        for v in f[:3]:
            adj.setdefault(v, []).append(fi)
    seen = set(seed)
    stack = list(seed)
    while stack:
        fi = stack.pop()
        for v in o.faces[fi][:3]:
            for nb in adj.get(v, ()):
                if nb not in seen:
                    seen.add(nb)
                    stack.append(nb)
    return seen


def grow_faces(o, ids):
    vs = face_vert_ids(o, ids)
    return set(ids) | set(fi for fi, f in enumerate(o.faces) if vs.intersection(f[:3]))


def shrink_faces(o, ids):
    ids = set(ids)
    edge = set()
    for x, y, _fi in boundary_edges(o, ids):
        edge.add(x)
        edge.add(y)
    outside = face_vert_ids(o, set(range(len(o.faces))) - ids)
    edge |= outside
    return set(fi for fi in ids if not edge.intersection(o.faces[fi][:3]))


def flip_faces(o, ids):
    _detach(o)
    for fi in ids:
        if not (0 <= fi < len(o.faces)):
            continue
        f = o.faces[fi]
        nf = (f[0], f[2], f[1]) + ((f[3], f[5], f[4]) if len(f) >= 6 else tuple(f[3:]))
        o.faces[fi] = nf
        if o.face_uvs and fi < len(o.face_uvs) and len(o.face_uvs[fi]) >= 3:
            u = o.face_uvs[fi]
            o.face_uvs[fi] = (u[0], u[2], u[1])
        if o.lm_face_uvs and fi < len(o.lm_face_uvs) and len(o.lm_face_uvs[fi]) >= 3:
            u = o.lm_face_uvs[fi]
            o.lm_face_uvs[fi] = (u[0], u[2], u[1])
    o.edited = True
    return len(ids)


def duplicate_faces(o, ids):
    ids = [fi for fi in sorted(ids) if 0 <= fi < len(o.faces)]
    if not ids:
        return set(), set()
    _detach(o)
    lists = _face_count_lists(o)
    remap = {}
    for v in sorted(face_vert_ids(o, ids)):
        remap[v] = len(o.verts)
        o.verts.append(tuple(o.verts[v]))
    new = set()
    for fi in ids:
        f = o.faces[fi]
        new.add(_append_face(o, [remap[v] for v in f[:3]], fi, lists))
    o.edited = True
    return new, set(remap.values())


def _orient(o, tri, outward):
    a, b, c = (o.verts[i] for i in tri)
    u = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    v = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    if n[0] * outward[0] + n[1] * outward[1] + n[2] * outward[2] < 0:
        return (tri[0], tri[2], tri[1])
    return tuple(tri)


def join_corners(o, ids, tol=0.001):
    grid, remap = {}, {}
    for v in sorted(face_vert_ids(o, ids)):
        p = o.verts[v]
        c = [int(math.floor(x / tol)) for x in p]
        hit = None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for w in grid.get((c[0] + dx, c[1] + dy, c[2] + dz), ()):
                        if hit is None and all(abs(o.verts[w][k] - p[k]) <= tol for k in range(3)):
                            hit = w
        if hit is None:
            grid.setdefault(tuple(c), []).append(v)
        else:
            remap[v] = hit
    if not remap:
        return 0
    old = {fi: o.faces[fi] for fi in ids}
    had = bool(boundary_edges(o, ids))
    for fi, f in old.items():
        tri = tuple(remap.get(v, v) for v in f[:3])
        if len(set(tri)) == 3:
            o.faces[fi] = tri + tuple(f[3:])
    if had and not boundary_edges(o, ids):
        for fi, f in old.items():
            o.faces[fi] = f
        return 0
    return len(remap)


def extrude_faces(o, ids, push=None):
    ids = [fi for fi in sorted(ids) if 0 <= fi < len(o.faces)]
    if not ids:
        return None
    _detach(o)
    lists = _face_count_lists(o)
    join_corners(o, ids)
    normal = region_normal(o, ids)
    sel = set(ids)
    edges = boundary_edges(o, sel)
    others = face_vert_ids(o, set(range(len(o.faces))) - sel)
    ring = set(x for e in edges for x in e[:2]) | (face_vert_ids(o, sel) & others)
    remap = {}
    for v in sorted(ring):
        remap[v] = len(o.verts)
        o.verts.append(tuple(o.verts[v]))
    for fi in ids:
        f = o.faces[fi]
        tri = [remap.get(v, v) for v in f[:3]]
        o.faces[fi] = tuple(tri) + tuple(f[3:])
    walls = set()
    src = {fi: fi for fi in ids}
    for x, y, fi in edges:
        bx, by = remap[x], remap[y]
        t1, t2 = (x, y, by), (x, by, bx)
        for t in (t1, t2):
            w = _append_face(o, t, fi, lists)
            walls.add(w)
            src[w] = fi
    moving = face_vert_ids(o, sel)
    o.edited = True
    return dict(moving=moving, normal=normal, walls=walls, caps=sel, src=src)


def uv_scale_estimate(o, face_ids):
    pool = o.uv_points or []
    tot_w = tot_u = 0.0
    for fi in face_ids:
        if not (0 <= fi < len(o.faces)):
            continue
        f = o.faces[fi]
        uv = face_uv_indices(o, fi)
        for i, j in ((0, 1), (1, 2), (2, 0)):
            a, b = o.verts[f[i]], o.verts[f[j]]
            if not (0 <= uv[i] < len(pool) and 0 <= uv[j] < len(pool)):
                continue
            pa, pb = pool[uv[i]], pool[uv[j]]
            tot_w += math.sqrt(sum((a[k] - b[k]) ** 2 for k in range(3)))
            tot_u += math.sqrt((pa[0] - pb[0]) ** 2 + (pa[1] - pb[1]) ** 2)
    return tot_u / tot_w if tot_w > 1e-9 and tot_u > 1e-9 else 0.125


def reproject_faces(o, face_ids, scale_):
    ids = [fi for fi in face_ids if 0 <= fi < len(o.faces)]
    if not ids:
        return 0
    _detach(o)
    return project_box(o, ids, scale_=scale_)


def transform_verts(o, base, ids, kind, pivot, amount, axis=None):
    out = list(o.verts)
    if kind == "move":
        for i in ids:
            p = base[i]
            out[i] = (p[0] + amount[0], p[1] + amount[1], p[2] + amount[2])
    elif kind == "scale":
        for i in ids:
            p = base[i]
            q = []
            for k in range(3):
                f = amount if axis is None or axis == k else 1.0
                q.append(pivot[k] + (p[k] - pivot[k]) * f)
            out[i] = tuple(q)
    elif kind == "rotate":
        ax = axis
        l = math.sqrt(sum(c * c for c in ax)) or 1.0
        ux, uy, uz = (c / l for c in ax)
        ca, sa = math.cos(amount), math.sin(amount)
        for i in ids:
            p = base[i]
            x, y, z = p[0] - pivot[0], p[1] - pivot[1], p[2] - pivot[2]
            d = ux * x + uy * y + uz * z
            cx, cy, cz = uy * z - uz * y, uz * x - ux * z, ux * y - uy * x
            out[i] = (pivot[0] + x * ca + cx * sa + ux * d * (1 - ca),
                      pivot[1] + y * ca + cy * sa + uy * d * (1 - ca),
                      pivot[2] + z * ca + cz * sa + uz * d * (1 - ca))
    o.verts = out
    o.edited = True


def loose_parts(o, weld=0.01):
    tol = max(1e-6, float(weld))
    key = [(round(v[0] / tol), round(v[1] / tol), round(v[2] / tol)) for v in o.verts]
    by = {}
    for fi, f in enumerate(o.faces):
        if max(f[:3]) >= len(key):
            continue
        for v in f[:3]:
            by.setdefault(key[v], []).append(fi)
    left = set(fi for fi, f in enumerate(o.faces) if max(f[:3]) < len(key))
    out = []
    while left:
        s = left.pop()
        g = {s}
        st = [s]
        while st:
            x = st.pop()
            for v in o.faces[x][:3]:
                for n in by.get(key[v], ()):
                    if n not in g:
                        g.add(n)
                        st.append(n)
        left -= g
        out.append(g)
    return out


def _part_box(o, p, pad):
    vs = [o.verts[v] for fi in p for v in o.faces[fi][:3]]
    return ([min(v[k] for v in vs) - pad for k in range(3)],
            [max(v[k] for v in vs) + pad for k in range(3)])


def nearby_groups(o, gap=0.5, weld=0.01):
    ps = loose_parts(o, weld)
    if len(ps) <= 1:
        return ps
    half = max(0.0, float(gap)) * 0.5
    boxes = [_part_box(o, p, half) for p in ps]
    cell = max(1e-3, max(max(b[1][k] - b[0][k] for k in range(3)) for b in boxes))
    grid = {}
    for i, b in enumerate(boxes):
        for gx in range(int(math.floor(b[0][0] / cell)), int(math.floor(b[1][0] / cell)) + 1):
            for gz in range(int(math.floor(b[0][2] / cell)), int(math.floor(b[1][2] / cell)) + 1):
                grid.setdefault((gx, gz), []).append(i)
    par = list(range(len(ps)))

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    for ids in grid.values():
        for a in range(len(ids)):
            ba = boxes[ids[a]]
            for b in range(a + 1, len(ids)):
                bb = boxes[ids[b]]
                if all(ba[0][k] <= bb[1][k] and bb[0][k] <= ba[1][k] for k in range(3)):
                    ra, rb = find(ids[a]), find(ids[b])
                    if ra != rb:
                        par[ra] = rb
    groups = {}
    for i, p in enumerate(ps):
        groups.setdefault(find(i), set()).update(p)
    return list(groups.values())


def grid_groups(o, size=32.0):
    size = max(0.01, float(size))
    groups = {}
    for fi, f in enumerate(o.faces):
        if max(f[:3]) >= len(o.verts):
            continue
        c = [sum(o.verts[v][k] for v in f[:3]) / 3.0 for k in range(3)]
        groups.setdefault((int(math.floor(c[0] / size)), int(math.floor(c[2] / size))), set()).add(fi)
    return list(groups.values())


def _group_centre(o, g):
    n = 0
    c = [0.0, 0.0, 0.0]
    for fi in g:
        for v in o.faces[fi][:3]:
            for k in range(3):
                c[k] += o.verts[v][k]
            n += 1
    return [x / max(1, n) for x in c]


def merge_small(o, groups, min_faces):
    if min_faces <= 1 or len(groups) <= 1:
        return groups
    big = [set(g) for g in groups if len(g) >= min_faces]
    small = [g for g in groups if len(g) < min_faces]
    if not big:
        return [set().union(*groups)]
    cb = [_group_centre(o, g) for g in big]
    for g in small:
        c = _group_centre(o, g)
        j = min(range(len(big)), key=lambda i: sum((cb[i][k] - c[k]) ** 2 for k in range(3)))
        big[j] |= g
    return big

def set_face_tex_generic(o, ids, tid):
    n = len(o.faces or ())
    base = getattr(o, "global_tex_id", None)
    if base is None:
        base = getattr(o, "tex_id", 0) or 0
    ft = list(o.face_tex_ids or [])
    if len(ft) < n:
        ft += [base] * (n - len(ft))
    for fi in ids:
        if 0 <= fi < n:
            ft[fi] = tid
    o.face_tex_ids = ft
    o.global_tex_id = None
    o.edited = True
    return len(ids)


def delete_faces_generic(o, ids):
    faces = o.faces or []
    drop = set(i for i in ids if 0 <= i < len(faces))
    if not drop or len(drop) >= len(faces):
        return 0
    keep = [i for i in range(len(faces)) if i not in drop]
    o.faces = [faces[i] for i in keep]
    for a in ("face_uvs", "face_tex_ids", "face_tex2", "lm_face_uvs"):
        cur = getattr(o, a, None)
        if cur and len(cur) >= len(faces):
            setattr(o, a, [cur[i] for i in keep])
    o.edited = True
    return len(drop)


def flat_side(o, ids, tol=0.01):
    ids = [fi for fi in ids if 0 <= fi < len(o.faces)]

    def key(v):
        return tuple(round(c / tol) for c in o.verts[v])
    by = {}
    for fi, f in enumerate(o.faces):
        ks = [key(v) for v in f[:3]]
        for i in range(3):
            by.setdefault(frozenset((ks[i], ks[(i + 1) % 3])), []).append(fi)
    seen = set(ids)
    for seed in ids:
        n = face_normal(o, seed)
        p0 = o.verts[o.faces[seed][0]]
        stack, done = [seed], {seed}
        while stack:
            ks = [key(v) for v in o.faces[stack.pop()][:3]]
            for i in range(3):
                for nb in by[frozenset((ks[i], ks[(i + 1) % 3]))]:
                    if nb in done:
                        continue
                    m = face_normal(o, nb)
                    if sum(m[k] * n[k] for k in range(3)) < 0.9999:
                        continue
                    if any(abs(sum((o.verts[v][k] - p0[k]) * n[k] for k in range(3))) > tol
                           for v in o.faces[nb][:3]):
                        continue
                    done.add(nb)
                    stack.append(nb)
        seen |= done
    return seen


def texture_frame(o, ids):
    ids = [fi for fi in sorted(ids) if 0 <= fi < len(o.faces)]
    if not ids:
        return None
    n = region_normal(o, ids)
    p0 = o.verts[o.faces[ids[0]][0]]
    size = max([1.0] + [abs(o.verts[v][k] - p0[k]) for v in face_vert_ids(o, ids) for k in range(3)])
    for v in face_vert_ids(o, ids):
        if abs(sum((o.verts[v][k] - p0[k]) * n[k] for k in range(3))) > 0.001 * size:
            return None
    ax = max(range(3), key=lambda k: abs(n[k]))
    i, j = [k for k in range(3) if k != ax]
    lm = getattr(o, "lm_face_uvs", None)
    lmp = getattr(o, "lm_uv_points", None)

    def solve(pts, uvs):
        a, b, c = [(p[i], p[j]) for p in pts]
        e, g = (b[0] - a[0], b[1] - a[1]), (c[0] - a[0], c[1] - a[1])
        det = e[0] * g[1] - g[0] * e[1]
        if abs(det) < 1e-9:
            return None

        def at(p):
            x, y = p[i] - a[0], p[j] - a[1]
            s, t = (x * g[1] - g[0] * y) / det, (e[0] * y - x * e[1]) / det
            return tuple(uvs[0][k] + s * (uvs[1][k] - uvs[0][k]) + t * (uvs[2][k] - uvs[0][k])
                         for k in (0, 1))
        return at
    maps = {}
    for fi in ids:
        pts = [o.verts[v] for v in o.faces[fi][:3]]
        at = solve(pts, [uv_of(o, k) for k in face_uv_indices(o, fi)])
        if at is None:
            return None
        lat = None
        if lm and lmp and fi < len(lm) and lm[fi] is not None and all(
                k is not None and 0 <= k < len(lmp) for k in lm[fi][:3]):
            lat = solve(pts, [lmp[k] for k in lm[fi][:3]])
        maps[fi] = (at, lat)
    return maps


def keep_texture(o, maps, src):
    _detach(o)
    pool = o.uv_points = list(o.uv_points or [])
    fuv = [tuple(face_uv_indices(o, i)) for i in range(len(o.faces))]
    lm = getattr(o, "lm_face_uvs", None)
    if lm:
        o.lm_uv_points = list(o.lm_uv_points or [])
    made = {}

    def put(where, fi, v, at, kind):
        uv = at(o.verts[v])
        k = (kind, v, round(uv[0], 6), round(uv[1], 6))
        if k not in made:
            made[k] = len(where)
            where.append(uv)
        return made[k]
    for fi, s in src.items():
        at, lat = maps[s]
        f = o.faces[fi]
        fuv[fi] = tuple(put(pool, fi, v, at, 0) for v in f[:3])
        if lat is not None and lm and fi < len(lm):
            lm[fi] = tuple(put(o.lm_uv_points, fi, v, lat, 1) for v in f[:3])
    o.face_uvs = fuv
    o.faces = [tuple(f[:3]) + fuv[i] for i, f in enumerate(o.faces)]
    compact_uvs(o)
    o.edited = True
