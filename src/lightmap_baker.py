
import heapq
import math
import struct

import wr_bakefast as BF

ATLAS_SIZE = 512

DEFAULT_TEXELS_PER_UNIT = 1.0

MIN_CELL = 2

SHADOW_CASTER_NEAR = 1000.0

SHADOW_KEEP = 0.0

SHADOW_GAP = 1.5

SHADOW_SPREAD = 0.75

OWN_GAP = 6.0

AROUND = ((-1, -1), (1, -1), (1, 1), (-1, 1), (0, -1), (1, 0), (0, 1), (-1, 0))

AUTO_PAGES = 64

LIGHT_SCALE = 1.0

SMOOTH_MERGE_COS = 0.55

SMOOTH_MERGE_MAX_FACES = 8192

HARD_EDGE_COS = 0.5

OTHER_OBJECT_COS = 0.966

SMOOTH_WEIGHT = "area"


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _length(v):
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def _normalize(v):
    l = _length(v)
    if l < 1e-12:
        return (0.0, 0.0, 0.0)
    return (v[0] / l, v[1] / l, v[2] / l)


CASTER_POLICIES = ("original", "marked", "flagged", "all", "none")

DEFAULT_CASTER_POLICY = "original"

MAIN_SUN_RATIO = 0.5


def _light_fields(lt):
    if isinstance(lt, dict):
        kind = str(lt.get("type", "omni")).lower()
        near = float(lt.get("near", 0.0) or 0.0)
        far = float(lt.get("far", lt.get("radius", 0.0)) or 0.0)
        rgb = lt.get("color") or lt.get("rgb") or (1.0, 1.0, 1.0)
    else:
        kind = str(getattr(lt, "ltype", "omni")).lower()
        near = float(getattr(lt, "near", 0.0) or 0.0)
        far = float(getattr(lt, "far", 0.0) or 0.0)
        rgb = tuple(getattr(lt, "rgb", (255, 255, 255)))
    rgb = tuple(float(c) for c in rgb[:3])
    if max(abs(c) for c in rgb) > 1.0:
        rgb = tuple(c / 255.0 for c in rgb)
    return kind, near, far, rgb


def main_sun_level(lights):
    top = 0.0
    for lt in lights or []:
        kind, near, far, rgb = _light_fields(lt)
        if kind in ("amb", "ambient"):
            continue
        if kind in ("dir", "direct", "directional", "sun") or is_lightmap_source(near, far):
            top = max(top, max(rgb))
    return top * MAIN_SUN_RATIO

LIGHTMAP_SOURCE_NEAR = 10000.0


def is_lightmap_source(near, far):
    near = float(near or 0.0)
    far = float(far or 0.0)
    if near >= SHADOW_CASTER_NEAR and abs(near - far) <= 1e-6:
        return True
    return near >= SHADOW_CASTER_NEAR


def light_is_lightmap_source(lt):
    if isinstance(lt, dict):
        near = lt.get("near", 0.0)
        far = lt.get("far", lt.get("radius", 0.0))
        kind = str(lt.get("type", "omni")).lower()
    else:
        near = getattr(lt, "near", 0.0)
        far = getattr(lt, "far", 0.0)
        kind = str(getattr(lt, "ltype", "omni")).lower()
    if kind in ("amb", "ambient"):
        return False
    return is_lightmap_source(near, far)


def normalize_light(lt, policy=DEFAULT_CASTER_POLICY, sun_level=None):
    if isinstance(lt, dict):
        kind = str(lt.get("type", "omni")).lower()
        pos = lt.get("pos") or lt.get("position") or (0.0, 0.0, 0.0)
        direction = lt.get("dir") or lt.get("direction") or (0.0, -1.0, 0.0)
        rgb = lt.get("color") or lt.get("rgb") or (1.0, 1.0, 1.0)
        near = float(lt.get("near", 0.0) or 0.0)
        far = float(lt.get("far", lt.get("radius", 0.0)) or 0.0)
        cast = bool(lt.get("cast_shadows", True))
        unlimited = bool(lt.get("unlimited", False))
    else:
        kind = str(getattr(lt, "ltype", "omni")).lower()
        pos = tuple(getattr(lt, "pos", (0.0, 0.0, 0.0)))
        direction = tuple(getattr(lt, "dir", (0.0, -1.0, 0.0)))
        rgb = tuple(getattr(lt, "rgb", (255, 255, 255)))
        near = float(getattr(lt, "near", 0.0) or 0.0)
        far = float(getattr(lt, "far", 0.0) or 0.0)
        cast = bool(getattr(lt, "cast_shadows", True))
        unlimited = bool(getattr(lt, "unlimited", False))

    if kind in ("amb", "ambient"):
        kind = "ambient"
    elif kind in ("dir", "direct", "directional", "sun"):
        kind = "directional"
    else:
        kind = "omni"

    rgb = tuple(float(c) for c in rgb[:3])
    if max(abs(c) for c in rgb) > 1.0:
        rgb = tuple(c / 255.0 for c in rgb)

    if far <= 0.0:
        far = max(near * 3.0, 1.0)
    if near < 0.0:
        near = 0.0
    if policy == "none":
        cast = False
    elif policy == "all":
        cast = True
    elif policy == "flagged":
        pass
    elif policy == "original":
        if cast and (getattr(lt, "known", False) or getattr(lt, "flags", 0)):
            cast = 2
        elif cast and (kind in ("dir", "direct", "directional", "sun")
                     or is_lightmap_source(near, far)):
            cast = max(rgb) >= (sun_level or 0.0) - 1e-6
    elif cast and not is_lightmap_source(near, far):
        cast = False

    if kind == "omni" and (unlimited or is_lightmap_source(near, far)):
        near = far = float("inf")
    a = tuple(float(x) for x in pos[:3])
    if kind == "directional":
        a = _normalize(tuple(float(x) for x in direction[:3]))
    return (kind, a, rgb, near, far, cast)


def _split_lights(lights, ambient, policy=DEFAULT_CASTER_POLICY):
    amb = [float(c) for c in (ambient or (0.0, 0.0, 0.0))]
    if max(amb) > 1.0:
        amb = [c / 255.0 for c in amb]
    emitters = []
    sun_level = main_sun_level(lights) if policy == "original" else None
    for lt in lights or []:
        kind, a, rgb, near, far, cast = normalize_light(lt, policy, sun_level)
        skip = getattr(lt, "skip", None)
        if kind == "ambient" and not skip:
            amb = [amb[i] + rgb[i] for i in range(3)]
        else:
            emitters.append((kind, a, rgb, near, far, cast and kind != "ambient" and cast, skip))
    return emitters, tuple(amb)


class Chart:

    __slots__ = ("obj_index", "tri_indices", "corners", "normal",
                 "origin", "e1", "e2", "s0", "s1", "t0", "t1",
                 "x", "y", "w", "h", "pad", "area", "piece",
                 "corner_n", "corner_st", "smooth", "page", "tri_map", "fine", "lit_index")

    def __init__(self, obj_index, tri_indices, corners, normal):
        self.obj_index = self.lit_index = obj_index
        self.tri_indices = tri_indices
        self.corners = corners
        self.normal = normal
        self.x = self.y = self.w = self.h = 0
        self.page = 0
        self.fine = 1.0
        self.pad = 1
        self.piece = -1
        self.corner_n = None
        self.corner_st = None
        self.smooth = False
        self.tri_map = None

    def build_tri_map(self, verts, faces, vnormals=None, cells=None):
        tris = []
        for fi in self.tri_indices:
            f = faces[fi]
            idx = [(f[0], f[1], f[2])]
            if _is_quad_face(f):
                idx.append((f[0], f[2], f[3]))
            for (a, b, c) in idx:
                if not (0 <= a < len(verts) and 0 <= b < len(verts)
                        and 0 <= c < len(verts)):
                    continue
                sa = self.plane_uv(verts, a)
                sb = self.plane_uv(verts, b)
                sc = self.plane_uv(verts, c)
                fn = _tri_normal(verts, a, b, c) or self.normal
                tris.append((sa, sb, sc, a, b, c, fn))
        if not tris:
            return
        n = cells or max(1, min(64, int(math.sqrt(len(tris))) + 1))
        buckets = [[] for _ in range(n * n)]
        for ti, (sa, sb, sc, _a, _b, _c, _fn) in enumerate(tris):
            x0 = max(0, min(n - 1, int(min(sa[0], sb[0], sc[0]) * n)))
            x1 = max(0, min(n - 1, int(max(sa[0], sb[0], sc[0]) * n)))
            y0 = max(0, min(n - 1, int(min(sa[1], sb[1], sc[1]) * n)))
            y1 = max(0, min(n - 1, int(max(sa[1], sb[1], sc[1]) * n)))
            for y in range(y0, y1 + 1):
                row = y * n
                for x in range(x0, x1 + 1):
                    buckets[row + x].append(ti)
        self.tri_map = (tris, buckets, n, verts, vnormals)

    def _locate(self, fs, ft):
        tm = self.tri_map
        if tm is None:
            return None
        tris, buckets, n = tm[0], tm[1], tm[2]
        x = int(fs * n)
        y = int(ft * n)
        if x < 0 or y < 0 or x >= n or y >= n:
            return None
        p = (fs, ft)
        best = None
        for ti in buckets[y * n + x]:
            sa, sb, sc, a, b, c, fn = tris[ti]
            w = _bary_weights(p, sa, sb, sc)
            if w is None:
                continue
            if w[0] >= -1e-6 and w[1] >= -1e-6 and w[2] >= -1e-6:
                return (w, a, b, c, fn, ti)
            err = -min(w)
            if best is None or err < best[0]:
                best = (err, w, a, b, c, fn, ti)
        if best is not None and best[0] < 0.25:
            return best[1:]
        return None

    def nearest(self, fs, ft):
        sx, sy = self.s1 - self.s0, self.t1 - self.t0
        x, y = fs * sx, ft * sy
        best, out = float("inf"), None
        for ti, tri in enumerate(self.tri_map[0]):
            for k in range(3):
                j = (k + 1) % 3
                ax, ay = tri[k][0] * sx, tri[k][1] * sy
                bx, by = tri[j][0] * sx - ax, tri[j][1] * sy - ay
                l = bx * bx + by * by
                u = min(1.0, max(0.0, ((x - ax) * bx + (y - ay) * by) / l)) if l > 1e-18 else 0.0
                d = (ax + bx * u - x) ** 2 + (ay + by * u - y) ** 2
                if d < best:
                    w = [0.0, 0.0, 0.0]
                    w[k], w[j] = 1.0 - u, u
                    best, out = d, (w, tri[3], tri[4], tri[5], tri[6], ti)
        return out

    def spot(self, fs, ft):
        if self.tri_map is None:
            return None
        hit = self._locate(fs, ft)
        return hit if hit is not None and min(hit[0]) >= -1e-6 else self.nearest(fs, ft)

    def own_tris(self, obj):
        verts, faces, out = obj["verts"], obj["faces"], []
        nv = len(verts)
        for fi in self.tri_indices:
            f = faces[fi]
            for t in ((f[0], f[1], f[2]), (f[0], f[2], f[3])) if _is_quad_face(f) else ((f[0], f[1], f[2]),):
                if all(0 <= i < nv for i in t):
                    a = tuple(verts[t[0]][:3])
                    out.append((a, _sub(verts[t[1]], a), _sub(verts[t[2]], a)))
        return out

    def build_smooth_normals(self, verts, faces, soft):
        ns, sts = [], []
        differs = False
        at = {}
        for fi in self.tri_indices:
            for vi in faces[fi][:4 if _is_quad_face(faces[fi]) else 3]:
                got = soft.get((self.obj_index, fi, _pos_key(verts[vi]))) if 0 <= vi < len(verts) else None
                if got:
                    at[vi] = got
        for vi in self.corners:
            n = at.get(vi, self.normal)
            ns.append(n)
            sts.append(self.plane_uv(verts, vi))
            if _dot(n, self.normal) < 0.9995:
                differs = True
        self.corner_n = ns
        self.corner_st = sts
        self.smooth = differs and len(ns) >= 3

    def build_smooth_map(self, verts, faces, soft):
        if self.tri_map is None:
            self.build_tri_map(verts, faces, None)
        tm = self.tri_map
        if tm is None:
            return
        tris = tm[0]
        tn = []
        differs = False
        nv = len(verts)
        ids = [fi for fi in self.tri_indices
               for t in (((0, 1, 2), (0, 2, 3)) if _is_quad_face(faces[fi]) else ((0, 1, 2),)) if all(0 <= faces[fi][k] < nv for k in t)]
        for fi, (_sa, _sb, _sc, a, b, c, fn) in zip(ids, tris):
            cn = tuple(soft.get((self.obj_index, fi, _pos_key(verts[v])), fn) for v in (a, b, c))
            if not differs and any(_dot(x, fn) < 0.9995 for x in cn):
                differs = True
            tn.append(cn)
        self.tri_map = (tm[0], tm[1], tm[2], tm[3], tm[4], tn)
        self.smooth = True
        return differs

    def shadow_lift(self, hit, wp, n):
        tm = self.tri_map
        if tm is None or len(tm) <= 5 or tm[5] is None:
            return 0.0
        if hit is None:
            return 0.0
        w, a, b, c, _fn, ti = hit
        vs = tm[3]
        cn = tm[5][ti]
        qx = qy = qz = 0.0
        for k, vi in enumerate((a, b, c)):
            pv, nv = vs[vi], cn[k]
            d = ((wp[0] - pv[0]) * nv[0] + (wp[1] - pv[1]) * nv[1]
                 + (wp[2] - pv[2]) * nv[2])
            qx += w[k] * (wp[0] - d * nv[0])
            qy += w[k] * (wp[1] - d * nv[1])
            qz += w[k] * (wp[2] - d * nv[2])
        lift = (qx - wp[0]) * n[0] + (qy - wp[1]) * n[1] + (qz - wp[2]) * n[2]
        return lift if lift > 0.0 else 0.0

    def normal_at(self, fs, ft, hit=None):
        if self.tri_map is not None:
            hit = hit or self._locate(fs, ft)
            if hit is not None:
                w, a, b, c, fn, ti = hit
                tn = self.tri_map[5] if len(self.tri_map) > 5 else None
                vn = self.tri_map[4]
                if tn is not None:
                    na, nb, nc = tn[ti]
                elif not vn:
                    return fn
                else:
                    na, nb, nc = vn[a], vn[b], vn[c]
                out = _normalize((w[0] * na[0] + w[1] * nb[0] + w[2] * nc[0],
                                  w[0] * na[1] + w[1] * nb[1] + w[2] * nc[1],
                                  w[0] * na[2] + w[1] * nb[2] + w[2] * nc[2]))
                if _length(out) > 1e-9:
                    return out
                return fn
        if not self.smooth or not self.corner_n:
            return self.normal
        ns, sts = self.corner_n, self.corner_st
        w = None
        if len(ns) == 4:
            slot = {}
            for i, (s, t) in enumerate(sts):
                slot[(1 if s > 0.5 else 0, 1 if t > 0.5 else 0)] = i
            if len(slot) == 4:
                i00, i10, i11, i01 = (slot[(0, 0)], slot[(1, 0)],
                                      slot[(1, 1)], slot[(0, 1)])
                w = [0.0] * 4
                w[i00] = (1 - fs) * (1 - ft)
                w[i10] = fs * (1 - ft)
                w[i11] = fs * ft
                w[i01] = (1 - fs) * ft
        if w is None and len(ns) >= 3:
            b = _bary_weights((fs, ft), sts[0], sts[1], sts[2])
            if b is not None:
                w = list(b) + [0.0] * (len(ns) - 3)
        if w is None:
            return self.normal
        x = sum(w[i] * ns[i][0] for i in range(len(ns)))
        y = sum(w[i] * ns[i][1] for i in range(len(ns)))
        z = sum(w[i] * ns[i][2] for i in range(len(ns)))
        out = _normalize((x, y, z))
        return out if _length(out) > 1e-9 else self.normal

    def build_basis(self, verts):
        pts = [verts[i] for i in self.corners]
        self.origin = pts[0]
        n_pts = len(pts)
        best, best_len = None, 0.0
        for i in range(n_pts):
            d = _sub(pts[(i + 1) % n_pts], pts[i])
            l = _length(d)
            if l > best_len:
                best, best_len = d, l
        if best is None or best_len < 1e-9:
            best = (1.0, 0.0, 0.0)
        e1 = _normalize(best)
        n = self.normal
        e1 = _normalize(_sub(e1, tuple(c * _dot(e1, n) for c in n)))
        if _length(e1) < 1e-9:
            e1 = _normalize(_cross(n, (0.0, 1.0, 0.0)))
            if _length(e1) < 1e-9:
                e1 = _normalize(_cross(n, (1.0, 0.0, 0.0)))
        e2 = _normalize(_cross(n, e1))
        self.e1, self.e2 = e1, e2
        ss = [_dot(_sub(p, self.origin), e1) for p in pts]
        ts = [_dot(_sub(p, self.origin), e2) for p in pts]
        self.s0, self.s1 = min(ss), max(ss)
        self.t0, self.t1 = min(ts), max(ts)
        if self.s1 - self.s0 < 1e-6:
            self.s1 = self.s0 + 1e-6
        if self.t1 - self.t0 < 1e-6:
            self.t1 = self.t0 + 1e-6
        self.area = (self.s1 - self.s0) * (self.t1 - self.t0)

    def plane_uv(self, verts, vi):
        d = _sub(verts[vi], self.origin)
        s = (_dot(d, self.e1) - self.s0) / (self.s1 - self.s0)
        t = (_dot(d, self.e2) - self.t0) / (self.t1 - self.t0)
        return s, t

    def world_at(self, fs, ft, hit=None):
        hit = hit or self._locate(fs, ft)
        if hit is not None:
            w, a, b, c = hit[0], hit[1], hit[2], hit[3]
            vs = self.tri_map[3]
            pa, pb, pc = vs[a], vs[b], vs[c]
            return (w[0] * pa[0] + w[1] * pb[0] + w[2] * pc[0],
                    w[0] * pa[1] + w[1] * pb[1] + w[2] * pc[1],
                    w[0] * pa[2] + w[1] * pb[2] + w[2] * pc[2])
        s = self.s0 + fs * (self.s1 - self.s0)
        t = self.t0 + ft * (self.t1 - self.t0)
        o, e1, e2 = self.origin, self.e1, self.e2
        return (o[0] + e1[0] * s + e2[0] * t,
                o[1] + e1[1] * s + e2[1] * t,
                o[2] + e1[2] * s + e2[2] * t)

    @property
    def inner_w(self):
        return self.w - 2 * self.pad

    @property
    def inner_h(self):
        return self.h - 2 * self.pad


def _closest(p, t):
    a, ab, ac = t
    ap = _sub(p, a)
    bp, cp = _sub(ap, ab), _sub(ap, ac)
    d1, d2, d3, d4, d5, d6 = _dot(ab, ap), _dot(ac, ap), _dot(ab, bp), _dot(ac, bp), _dot(ab, cp), _dot(ac, cp)
    vc, vb, va = d1 * d4 - d3 * d2, d5 * d2 - d1 * d6, d3 * d6 - d5 * d4
    if d1 <= 0.0 and d2 <= 0.0:
        v, w = 0.0, 0.0
    elif d3 >= 0.0 and d4 <= d3:
        v, w = 1.0, 0.0
    elif d6 >= 0.0 and d5 <= d6:
        v, w = 0.0, 1.0
    elif vc <= 0.0 and d1 >= 0.0 and d3 <= 0.0:
        v, w = d1 / (d1 - d3), 0.0
    elif vb <= 0.0 and d2 >= 0.0 and d6 <= 0.0:
        v, w = 0.0, d2 / (d2 - d6)
    elif va <= 0.0 and d4 - d3 >= 0.0 and d5 - d6 >= 0.0:
        w = (d4 - d3) / ((d4 - d3) + (d5 - d6))
        v = 1.0 - w
    else:
        s = va + vb + vc
        v, w = vb / s, vc / s
    return tuple(a[k] + ab[k] * v + ac[k] * w for k in range(3))


def _onto_chart(p, tris):
    best, out, hit = float("inf"), p, None
    for t in tris:
        q = _closest(p, t)
        d = _sub(q, p)
        l = _dot(d, d)
        if l < best:
            best, out, hit = l, q, t
            if l < 1e-6:
                break
    if hit is None or best < 1e-6:
        return p
    a, ab, ac = hit
    d = tuple(a[k] + (ab[k] + ac[k]) / 3.0 - out[k] for k in range(3))
    l = _length(d)
    if l > 1e-9:
        f = min(0.5, 0.1 / l)
        out = tuple(out[k] + d[k] * f for k in range(3))
    return out


def _tri_normal(verts, a, b, c):
    return _normalize(_cross(_sub(verts[b], verts[a]), _sub(verts[c], verts[a])))


DEFAULT_SMOOTH_ANGLE = 60.0


def _face_normals(obj):
    verts = obj["verts"]
    nv = len(verts)
    out = []
    for f in obj["faces"]:
        a, b, c = f[0], f[1], f[2]
        if 0 <= a < nv and 0 <= b < nv and 0 <= c < nv:
            out.append(_tri_normal(verts, a, b, c))
        else:
            out.append(None)
    return out


def _pos_key(p):
    return (round(p[0] * 1e3), round(p[1] * 1e3), round(p[2] * 1e3))


def _bary_weights(p, a, b, c):
    v0 = (c[0] - a[0], c[1] - a[1])
    v1 = (b[0] - a[0], b[1] - a[1])
    v2 = (p[0] - a[0], p[1] - a[1])
    d00 = v0[0] * v0[0] + v0[1] * v0[1]
    d01 = v0[0] * v1[0] + v0[1] * v1[1]
    d11 = v1[0] * v1[0] + v1[1] * v1[1]
    d20 = v2[0] * v0[0] + v2[1] * v0[1]
    d21 = v2[0] * v1[0] + v2[1] * v1[1]
    den = d00 * d11 - d01 * d01
    if abs(den) < 1e-12:
        return None
    u = (d11 * d20 - d01 * d21) / den
    v = (d00 * d21 - d01 * d20) / den
    return (1.0 - u - v, v, u)


def _is_quad_face(f):
    return len(f) == 4


def _grow_smooth_regions(verts, faces, normals, cos_tol, max_faces, fold=HARD_EDGE_COS):
    n_faces = len(faces)
    key = [_pos_key(p) for p in verts]
    owner = {}
    for fi, f in enumerate(faces):
        if normals[fi] is None:
            continue
        idx = list(f[:3]) + ([f[3]] if _is_quad_face(f) else [])
        for k in range(len(idx)):
            a, b = key[idx[k]], key[idx[(k + 1) % len(idx)]]
            if a != b:
                owner.setdefault((min(a, b), max(a, b)), []).append(fi)
    near = [[] for _ in range(n_faces)]
    for fis in owner.values():
        for i in fis:
            for j in fis:
                if i != j and _dot(normals[i], normals[j]) >= fold:
                    near[i].append(j)

    area = [_tri_area(verts, f) for f in faces]
    order = sorted((fi for fi in range(n_faces) if normals[fi] is not None), key=lambda fi: -area[fi])
    used = [False] * n_faces
    regions = []
    for seed in order:
        if used[seed]:
            continue
        sn = normals[seed]
        acc = [c * area[seed] for c in sn]
        used[seed] = True
        region = [seed]
        heap = [(-_dot(normals[j], sn), j) for j in near[seed] if not used[j]]
        heapq.heapify(heap)
        while heap and len(region) < max_faces:
            _w, fi = heapq.heappop(heap)
            nj = normals[fi]
            if used[fi] or _dot(nj, sn) < cos_tol or _dot(nj, _normalize(acc)) < cos_tol:
                continue
            used[fi] = True
            region.append(fi)
            for k in range(3):
                acc[k] += nj[k] * area[fi]
            for fj in near[fi]:
                if not used[fj]:
                    heapq.heappush(heap, (-_dot(normals[fj], sn), fj))
        avg = _normalize(acc)
        flat = all(_dot(normals[fi], sn) >= 0.9999 for fi in region)
        regions.append((region, avg if _length(avg) > 1e-9 else sn, flat))
    return regions


def soft_corners(objects, angle_of, weight=None):
    near, faces = {}, []
    for oi, obj in enumerate(objects):
        ang = angle_of(obj)
        if ang <= 0.0 or not obj.get("faces") or not obj.get("verts"):
            continue
        cos = math.cos(math.radians(min(180.0, ang)))
        verts = obj["verts"]
        key = [_pos_key(p) for p in verts]
        own = None if obj.get("join") else oi
        for fi, (f, n) in enumerate(zip(obj["faces"], _face_normals(obj))):
            if n is None or _length(n) < 1e-9:
                continue
            idx = list(f[:3]) + ([f[3]] if _is_quad_face(f) else [])
            k = [key[i] for i in idx]
            faces.append((oi, fi, n, cos, _tri_area(verts, f) or 1e-9, k, [verts[i] for i in idx], obj.get("join")))
            for at in set(k):
                near.setdefault((own, at), []).append(len(faces) - 1)
    out = {}
    whole = list(range(len(faces)))

    def top(i):
        while whole[i] != i:
            whole[i] = whole[whole[i]]
            i = whole[i]
        return i

    for (own, at), ids in near.items():
        root = {i: i for i in ids}

        def find(i):
            while root[i] != i:
                i = root[i]
            return i

        edge = {}
        for i in ids:
            k = faces[i][5]
            m = k.index(at)
            for o in (k[m - 1], k[(m + 1) % len(k)]):
                if o != at:
                    edge.setdefault(o, []).append(i)
        for got in edge.values():
            for a in range(len(got)):
                for b in range(a + 1, len(got)):
                    fa, fb = faces[got[a]], faces[got[b]]
                    if _dot(fa[2], fb[2]) >= max(fa[3], fb[3], OTHER_OBJECT_COS if fa[7] != fb[7] else -1.0):
                        root[find(got[a])] = find(got[b])
                        whole[top(got[a])] = top(got[b])
        total = {}
        for i in ids:
            _o, _f, n, _c, area, k, ps, _j = faces[i]
            m = k.index(at)
            u, v = _normalize(_sub(ps[m - 1], ps[m])), _normalize(_sub(ps[(m + 1) % len(ps)], ps[m]))
            w = {"area": area, "one": 1.0}.get(weight or SMOOTH_WEIGHT)
            if w is None:
                w = math.acos(max(-1.0, min(1.0, _dot(u, v))))
            t = total.setdefault(find(i), [0.0, 0.0, 0.0])
            for c in range(3):
                t[c] += n[c] * w
        for i in ids:
            v = _normalize(total[find(i)])
            out[(faces[i][0], faces[i][1], at)] = v if _length(v) > 1e-9 else faces[i][2]
    return out, {(f[0], f[1]): top(i) for i, f in enumerate(faces)}


def _vertex_normals(verts, faces, normals):
    acc = [[0.0, 0.0, 0.0] for _ in verts]
    for fi, f in enumerate(faces):
        n = normals[fi]
        if n is None:
            continue
        w = _tri_area(verts, f)
        idx = list(f[:3]) + ([f[3]] if _is_quad_face(f) else [])
        for vi in idx:
            if 0 <= vi < len(acc):
                acc[vi][0] += n[0] * w
                acc[vi][1] += n[1] * w
                acc[vi][2] += n[2] * w
    out = []
    for a in acc:
        v = _normalize(tuple(a))
        out.append(v if _length(v) > 1e-9 else (0.0, 1.0, 0.0))
    return out


def _tri_area(verts, f):
    try:
        a, b, c = verts[f[0]], verts[f[1]], verts[f[2]]
    except (IndexError, TypeError):
        return 0.0
    return 0.5 * _length(_cross(_sub(b, a), _sub(c, a)))


def build_charts(objects, merge_quads=True, coplanar_tol=0.999,
                 merge_smooth=True, smooth_cos=SMOOTH_MERGE_COS,
                 smooth_max_faces=SMOOTH_MERGE_MAX_FACES):
    charts = []
    for oi, obj in enumerate(objects):
        verts = obj["verts"]
        faces = obj["faces"]
        nv = len(verts)
        normals = []
        for f in faces:
            a, b, c = f[0], f[1], f[2]
            if not (0 <= a < nv and 0 <= b < nv and 0 <= c < nv):
                normals.append(None)
            else:
                normals.append(_tri_normal(verts, a, b, c))

        paired = [False] * len(faces)

        if merge_smooth:
            vnormals = _vertex_normals(verts, faces, normals)
            for fis, rn, flat in _grow_smooth_regions(verts, faces, normals, smooth_cos, smooth_max_faces):
                if len(fis) < 2:
                    continue
                vset = []
                seen = set()
                for fi in fis:
                    f = faces[fi]
                    idx = list(f[:3]) + ([f[3]] if _is_quad_face(f) else [])
                    for vi in idx:
                        if vi not in seen and 0 <= vi < nv:
                            seen.add(vi)
                            vset.append(vi)
                ch = Chart(oi, list(fis), vset, rn)
                ch.build_basis(verts)
                if ch.area <= 0.0:
                    continue
                if not flat:
                    ch.build_tri_map(verts, faces, vnormals)
                charts.append(ch)
                for fi in fis:
                    paired[fi] = True

        if merge_quads:
            edge_owner = {}
            for fi, f in enumerate(faces):
                if normals[fi] is None:
                    continue
                a, b, c = f[0], f[1], f[2]
                for e in ((a, b), (b, c), (c, a)):
                    edge_owner.setdefault((min(e), max(e)), []).append(fi)
            for fi, f in enumerate(faces):
                if paired[fi] or normals[fi] is None:
                    continue
                a, b, c = f[0], f[1], f[2]
                for e in ((a, b), (b, c), (c, a)):
                    key = (min(e), max(e))
                    for fj in edge_owner.get(key, ()):
                        if fj == fi or paired[fj] or normals[fj] is None:
                            continue
                        if _dot(normals[fi], normals[fj]) < coplanar_tol:
                            continue
                        quad = _make_quad(faces[fi], faces[fj], e)
                        if quad is None:
                            continue
                        if not _is_convex_planar(verts, quad, normals[fi]):
                            continue
                        ch = Chart(oi, [fi, fj], quad, normals[fi])
                        ch.build_basis(verts)
                        charts.append(ch)
                        paired[fi] = paired[fj] = True
                        break
                    if paired[fi]:
                        break

        for fi, f in enumerate(faces):
            if paired[fi] or normals[fi] is None:
                continue
            ch = Chart(oi, [fi], [f[0], f[1], f[2]], normals[fi])
            ch.build_basis(verts)
            charts.append(ch)
    return charts


def _make_quad(f1, f2, shared_edge):
    t1 = [f1[0], f1[1], f1[2]]
    t2 = [f2[0], f2[1], f2[2]]
    s = set(shared_edge)
    if len(s) != 2:
        return None
    opp1 = [v for v in t1 if v not in s]
    opp2 = [v for v in t2 if v not in s]
    if len(opp1) != 1 or len(opp2) != 1:
        return None
    if opp1[0] == opp2[0]:
        return None
    e0, e1 = shared_edge
    quad = [opp1[0], e0, opp2[0], e1]
    if len(set(quad)) != 4:
        return None
    return quad


def _is_convex_planar(verts, quad, normal):
    pts = [verts[i] for i in quad]
    o = pts[0]
    span = max(_length(_sub(p, o)) for p in pts[1:]) or 1.0
    for p in pts[1:]:
        if abs(_dot(_sub(p, o), normal)) > span * 1e-3:
            return False
    sign = 0
    for i in range(4):
        a, b, c = pts[i], pts[(i + 1) % 4], pts[(i + 2) % 4]
        cr = _dot(_cross(_sub(b, a), _sub(c, b)), normal)
        if abs(cr) < 1e-9:
            continue
        s = 1 if cr > 0 else -1
        if sign == 0:
            sign = s
        elif s != sign:
            return False
    return True


def _size_charts(charts, density, pad, min_cell, max_cell):
    for ch in charts:
        iw = int(round((ch.s1 - ch.s0) * density * ch.fine))
        ih = int(round((ch.t1 - ch.t0) * density * ch.fine))
        iw = max(min_cell, min(max_cell, iw))
        ih = max(min_cell, min(max_cell, ih))
        ch.pad = pad
        ch.w = iw + 2 * pad
        ch.h = ih + 2 * pad


def _shelf_pack(charts, size):
    order = sorted(range(len(charts)), key=lambda i: -charts[i].h)
    x = y = shelf_h = 0
    for i in order:
        ch = charts[i]
        if ch.w > size or ch.h > size:
            return False
        if x + ch.w > size:
            x = 0
            y += shelf_h
            shelf_h = 0
        if y + ch.h > size:
            return False
        ch.x, ch.y = x, y
        x += ch.w
        shelf_h = max(shelf_h, ch.h)
    return True


def pack_charts(charts, size=ATLAS_SIZE, texels_per_unit=None, pad=1,
                min_cell=MIN_CELL, max_cell=None, fill=0.85):
    if max_cell is None:
        max_cell = max(8, size // 2)
    if texels_per_unit is None:
        area = sum((c.s1 - c.s0) * (c.t1 - c.t0) for c in charts)
        if area <= 0:
            density = 1.0
        else:
            density = math.sqrt((size * size * float(fill)) / area)
    else:
        density = float(texels_per_unit)

    for _ in range(40):
        _size_charts(charts, density, pad, min_cell, max_cell)
        if _shelf_pack(charts, size):
            return density
        density *= 0.85

    for mc, pd in ((3, 1), (2, 1), (2, 0), (1, 0)):
        if mc > min_cell:
            continue
        _size_charts(charts, density, pd, mc, max_cell)
        if _shelf_pack(charts, size):
            return density
    raise ValueError(
        "%d charts will not fit in a %dx%d lightmap atlas even at minimum "
        "resolution." % (len(charts), size, size))


def _skyline_new(size):
    return [[0, 0, size]]


def _skyline_fit(sky, w, h, size):
    best = None
    for i, (sx, _sy, _sw) in enumerate(sky):
        if sx + w > size:
            break
        y = 0
        left = w
        j = i
        while left > 0 and j < len(sky):
            if sky[j][1] > y:
                y = sky[j][1]
            left -= sky[j][2] - (sx - sky[j][0] if j == i else 0)
            j += 1
        if left > 0 or y + h > size:
            continue
        if best is None or (y, sx) < (best[1], best[0]):
            best = (sx, y, i)
    return best


def _skyline_add(sky, x, y, w, h, size):
    top = y + h
    out = []
    for sx, sy, sw in sky:
        if sx + sw <= x or sx >= x + w:
            out.append([sx, sy, sw])
            continue
        if sx < x:
            out.append([sx, sy, x - sx])
        right = sx + sw
        if right > x + w:
            out.append([x + w, sy, right - (x + w)])
    out.append([x, top, w])
    out.sort(key=lambda s: s[0])
    merged = [out[0]]
    for seg in out[1:]:
        if seg[1] == merged[-1][1] and merged[-1][0] + merged[-1][2] == seg[0]:
            merged[-1][2] += seg[2]
        else:
            merged.append(seg)
    del sky[:]
    sky.extend(merged)


def _shelf_pack_group(charts, size, taken):
    if not charts:
        return True
    order = sorted(charts, key=lambda c: (-c.h, -c.w))
    if order[0].w > size or max(c.h for c in order) > size:
        return False
    trial = [list(s) for s in taken]
    placed = []
    for ch in order:
        if ch.w > size or ch.h > size:
            return False
        spot = _skyline_fit(trial, ch.w, ch.h, size)
        if spot is None:
            return False
        _skyline_add(trial, spot[0], spot[1], ch.w, ch.h, size)
        placed.append((ch, spot[0], spot[1]))
    for ch, cx, cy in placed:
        ch.x, ch.y = cx, cy
    del taken[:]
    taken.extend(trial)
    return True


def pack_charts_pages(charts, size=ATLAS_SIZE, texels_per_unit=None, pad=1,
                      min_cell=MIN_CELL, max_cell=None, fill=0.85,
                      max_pages=8, max_density=None):
    auto = not max_pages
    if max_cell is None:
        max_cell = size - 2 * pad if auto else max(8, size // 2)
    max_pages = AUTO_PAGES if auto else max(1, int(max_pages))

    groups = {}
    for ch in charts:
        groups.setdefault(ch.obj_index, []).append(ch)

    def try_pack(density, pd, mc):
        _size_charts(charts, density, pd, mc, max_cell)
        pages = [_skyline_new(size)]
        order = sorted(groups.values(),
                       key=lambda g: -sum(c.w * c.h for c in g))
        quick = BF.pack(order, size, max_pages)
        if quick is not None:
            return quick or None
        for grp in order:
            for pi, taken in enumerate(pages):
                if _shelf_pack_group(grp, size, taken):
                    for c in grp:
                        c.page = pi
                    break
            else:
                if len(pages) >= max_pages:
                    return None
                pages.append(_skyline_new(size))
                if not _shelf_pack_group(grp, size, pages[-1]):
                    return None
                for c in grp:
                    c.page = len(pages) - 1
        return len(pages)

    if texels_per_unit is None:
        area = sum((c.s1 - c.s0) * (c.t1 - c.t0) for c in charts)
        density = DEFAULT_TEXELS_PER_UNIT
        if area > 0:
            density = min(density, math.sqrt(
                (size * size * float(fill) * max_pages) / area))
            if max_density and float(max_density) > density:
                fit1 = math.sqrt((size * size * float(fill) * 0.6) / area)
                density = max(density, min(float(max_density), fit1))
    else:
        density = float(texels_per_unit)

    def alone(grp):
        _size_charts(grp, density, pad, min_cell, max_cell)
        n = BF.pack([grp], size, 1)
        return _shelf_pack_group(grp, size, _skyline_new(size)) if n is None else bool(n)

    if auto:
        for grp in groups.values():
            big = max(max(c.s1 - c.s0, c.t1 - c.t0) for c in grp) * density
            area = sum((c.s1 - c.s0) * (c.t1 - c.t0) for c in grp) * density * density
            if big <= max_cell and area < size * size * 0.3:
                continue
            fine = min(1.0, max_cell / big, math.sqrt(size * size / area))
            for _ in range(60):
                for c in grp:
                    c.fine = fine
                if alone(grp):
                    break
                fine *= 0.95

    for _ in range(40):
        n = try_pack(density, pad, min_cell)
        if n:
            if auto and n > 1 and sum(c.w * c.h for c in charts if c.page == n - 1) < size * size * 0.15:
                for tighter in (0.98, 0.96, 0.94):
                    fewer = try_pack(density * tighter, pad, min_cell)
                    if fewer and fewer < n:
                        return density * tighter, fewer
                n = try_pack(density, pad, min_cell)
            return density, n
        if all(c.w <= min_cell + 2 * pad and c.h <= min_cell + 2 * pad
               for c in charts):
            break
        density *= 0.85

    for mc, pd in ((3, 1), (2, 1), (2, 0), (1, 0)):
        if mc > min_cell:
            continue
        n = try_pack(density, pd, mc)
        if n:
            return density, n
    raise ValueError(
        "%d charts will not fit in %d page(s) of %dx%d even at minimum "
        "resolution. Allow more pages, or bake at a larger atlas size."
        % (len(charts), max_pages, size, size))


class _TriGrid:

    def __init__(self, tris, target_cells=32):
        self.tris = tris
        self.cells = {}
        if not tris:
            self.cell = 1.0
            self.lo = (0.0, 0.0, 0.0)
            return
        lo = [float("inf")] * 3
        hi = [float("-inf")] * 3
        for (a, b, c) in tris:
            for p in (a, b, c):
                for k in range(3):
                    if p[k] < lo[k]:
                        lo[k] = p[k]
                    if p[k] > hi[k]:
                        hi[k] = p[k]
        self.lo = tuple(lo)
        extent = max(hi[k] - lo[k] for k in range(3)) or 1.0
        self.cell = extent / float(target_cells)
        if self.cell <= 0:
            self.cell = 1.0
        for ti, (a, b, c) in enumerate(tris):
            mn = [min(a[k], b[k], c[k]) for k in range(3)]
            mx = [max(a[k], b[k], c[k]) for k in range(3)]
            for ix in range(self._i(mn[0], 0), self._i(mx[0], 0) + 1):
                for iy in range(self._i(mn[1], 1), self._i(mx[1], 1) + 1):
                    for iz in range(self._i(mn[2], 2), self._i(mx[2], 2) + 1):
                        self.cells.setdefault((ix, iy, iz), []).append(ti)

    def _i(self, v, k):
        return int(math.floor((v - self.lo[k]) / self.cell))

    def ray_blocked(self, orig, direction, maxt, own=None, mint=1e-4, own_mint=1e-4):
        if not self.cells:
            return False
        tris = self.tris
        cell = self.cell
        lo = self.lo
        ix = self._i(orig[0], 0)
        iy = self._i(orig[1], 1)
        iz = self._i(orig[2], 2)
        idx = [ix, iy, iz]
        step = [0, 0, 0]
        tmax = [1e30, 1e30, 1e30]
        tdelta = [1e30, 1e30, 1e30]
        for k in range(3):
            d = direction[k]
            if d > 1e-12:
                step[k] = 1
                nxt = lo[k] + (idx[k] + 1) * cell
                tmax[k] = (nxt - orig[k]) / d
                tdelta[k] = cell / d
            elif d < -1e-12:
                step[k] = -1
                nxt = lo[k] + idx[k] * cell
                tmax[k] = (nxt - orig[k]) / d
                tdelta[k] = -cell / d
        seen = set()
        guard = 0
        while guard < 4096:
            guard += 1
            bucket = self.cells.get((idx[0], idx[1], idx[2]))
            if bucket:
                for ti in bucket:
                    if ti in seen:
                        continue
                    seen.add(ti)
                    a, b, c = tris[ti]
                    if _ray_hits_triangle(orig, direction, maxt, a, b, c, own_mint if own is not None and ti in own else mint):
                        return True
            k = 0 if (tmax[0] <= tmax[1] and tmax[0] <= tmax[2]) else (
                1 if tmax[1] <= tmax[2] else 2)
            if tmax[k] > maxt:
                return False
            idx[k] += step[k]
            if step[k] == 0:
                return False
            tmax[k] += tdelta[k]
        return False

    def candidates(self, p0, p1):
        if not self.cells:
            return ()
        out = set()
        rng = []
        for k in range(3):
            a = self._i(min(p0[k], p1[k]), k)
            b = self._i(max(p0[k], p1[k]), k)
            rng.append((a, b))
        span = 1
        for (a, b) in rng:
            span *= (b - a + 1)
        if span > 20000:
            return range(len(self.tris))
        for ix in range(rng[0][0], rng[0][1] + 1):
            for iy in range(rng[1][0], rng[1][1] + 1):
                for iz in range(rng[2][0], rng[2][1] + 1):
                    c = self.cells.get((ix, iy, iz))
                    if c:
                        out.update(c)
        return out


def _ray_hits_triangle(orig, direction, maxt, a, b, c, mint=1e-4):
    e1 = _sub(b, a)
    e2 = _sub(c, a)
    pv = _cross(direction, e2)
    det = _dot(e1, pv)
    if -1e-9 < det < 1e-9:
        return False
    inv = 1.0 / det
    tv = _sub(orig, a)
    u = _dot(tv, pv) * inv
    if u < 0.0 or u > 1.0:
        return False
    qv = _cross(tv, e1)
    v = _dot(direction, qv) * inv
    if v < 0.0 or u + v > 1.0:
        return False
    t = _dot(e2, qv) * inv
    return mint < t < maxt


class BakeResult:

    __slots__ = ("atlas_rgba", "size", "object_uvs", "density", "charts",
                 "stats", "pages", "object_page")

    def __init__(self, atlas_rgba, size, object_uvs, density, charts, stats,
                 pages=None, object_page=None):
        self.atlas_rgba = atlas_rgba
        self.size = size
        self.object_uvs = object_uvs
        self.density = density
        self.charts = charts
        self.stats = stats
        self.pages = pages if pages is not None else [atlas_rgba]
        self.object_page = object_page or {}

    def uvs_for(self, obj_index):
        return self.object_uvs.get(obj_index, ([], []))

    def page_for(self, obj_index):
        return self.object_page.get(obj_index, 0)


def _around(ch, grid, n, o, tw, th, spread):
    q = _dot(ch.e1, n)
    u = _normalize(tuple(ch.e1[k] - n[k] * q for k in range(3)))
    v = _cross(n, u)
    out = []
    for x, y in AROUND:
        d = tuple(u[k] * x * tw * spread + v[k] * y * th * spread for k in range(3))
        l = _length(d)
        ok = l >= 1e-9 and not grid.ray_blocked(o, tuple(c / l for c in d), l * 1.05)
        out.append(tuple(o[k] + d[k] for k in range(3)) if ok else o)
    return out


def _light_pages_py(charts, objects, emitters, amb, keep, lscale, size, soften, shadows, grid, pages, progress, gap=1e-4, pieces=(), spread=0.0, own_gap=0.0):
    n_rays = 0
    of_piece = {}
    for ti, q in enumerate(pieces):
        of_piece.setdefault(q, set()).add(ti)
    for ci, ch in enumerate(charts):
        atlas = pages[ch.page]
        obj = objects[ch.obj_index]
        verts = obj["verts"]
        n = ch.normal
        iw, ih = ch.inner_w, ch.inner_h
        if iw <= 0 or ih <= 0:
            continue
        corners4 = [verts[i][:3] for i in ch.corners]
        clo = tuple(min(p[k] for p in corners4) for k in range(3))
        chi = tuple(max(p[k] for p in corners4) for k in range(3))
        cn = ch.normal
        cd = cn[0] * corners4[0][0] + cn[1] * corners4[0][1] + cn[2] * corners4[0][2]

        chart_lights = []
        base = list(amb)
        for (kind, a, col, near, far, cast, skip) in emitters:
            if skip and ch.lit_index in skip:
                continue
            if kind == "ambient":
                base = [base[k] + col[k] for k in range(3)]
                continue
            if kind != "directional":
                d2 = 0.0
                for k in range(3):
                    if a[k] < clo[k]:
                        d2 += (clo[k] - a[k]) ** 2
                    elif a[k] > chi[k]:
                        d2 += (a[k] - chi[k]) ** 2
                if d2 >= far * far:
                    continue
                if ch.smooth:
                    if not _smooth_chart_faces(ch, a):
                        continue
                else:
                    side = a[0] * cn[0] + a[1] * cn[1] + a[2] * cn[2] - cd
                    if side <= 0.0:
                        continue
            cands = of_piece.get(ch.piece, ()) if grid is not None and cast and shadows else None
            chart_lights.append((kind, a, col, near, far, cands))
        own = ch.own_tris(obj)
        for py in range(ch.h):
            ft = (py - ch.pad + 0.5) / ih
            row_base = ((ch.y + py) * size + ch.x) * 4
            for px in range(ch.w):
                fs = (px - ch.pad + 0.5) / iw
                hit = ch.spot(fs, ft)
                wp = ch.world_at(fs, ft, hit)
                n = ch.normal_at(fs, ft, hit) if ch.smooth else ch.normal
                r, g, b = base[0], base[1], base[2]
                lift = ring = None
                for (kind, a, col, near, far, cands) in chart_lights:
                    if kind == "directional":
                        ldir = (-a[0], -a[1], -a[2])
                        ndotl = _dot(n, ldir)
                        if ndotl <= 0.0:
                            continue
                        atten = 1.0
                        maxt = 1e30
                    else:
                        to_light = _sub(a, wp)
                        dist = _length(to_light)
                        if dist < 1e-6 or dist >= far:
                            continue
                        ldir = (to_light[0] / dist, to_light[1] / dist,
                                to_light[2] / dist)
                        ndotl = _dot(n, ldir)
                        if ndotl <= 0.0:
                            continue
                        if dist <= near:
                            atten = 1.0
                        else:
                            atten = (far - dist) / max(far - near, 1e-6)
                        maxt = dist
                    vis = 1.0
                    if cands is not None:
                        if lift is None:
                            lift = (ch.shadow_lift(hit, wp, n)
                                    if ch.smooth else 0.0) + 0.05
                            sp = wp
                            if hit is None:
                                sp = _onto_chart(wp, own)
                            elif min(hit[0]) < 0.01:
                                vs = ch.tri_map[3]
                                inw = tuple((vs[hit[1]][k] + vs[hit[2]][k] + vs[hit[3]][k]) / 3.0 - wp[k] for k in range(3))
                                q = _length(inw)
                                if q > 1e-9:
                                    f = min(0.5, 0.1 / q)
                                    sp = tuple(wp[k] + inw[k] * f for k in range(3))
                        orig = (sp[0] + n[0] * lift,
                                sp[1] + n[1] * lift,
                                sp[2] + n[2] * lift)
                        lim = maxt * 0.999 if maxt < 1e29 else 1e30
                        n_rays += 1
                        fn = hit[4] if hit is not None else ch.normal
                        away = _dot(fn, ldir) <= 0.0
                        miss = cands if away and ch.piece >= 0 else None
                        blocks, tests = int(grid.ray_blocked(orig, ldir, lim, miss, gap, max(gap, own_gap))), 1
                        if spread > 0.0:
                            if ring is None:
                                ring = _around(ch, grid, n, orig, (ch.s1 - ch.s0) / iw, (ch.t1 - ch.t0) / ih, spread)
                            for k, o2 in enumerate(ring):
                                if k >= 4 and blocks in (0, tests):
                                    break
                                d2, far2 = ldir, lim
                                if kind != "directional":
                                    d2 = _sub(a, o2)
                                    far2 = _length(d2)
                                    d2 = tuple(c / far2 for c in d2)
                                    far2 *= 0.999
                                n_rays += 1
                                tests += 1
                                blocks += int(grid.ray_blocked(o2, d2, far2, miss, gap, max(gap, own_gap)))
                        if blocks:
                            vis = 1.0 - (1.0 - keep) * blocks / tests
                            if vis <= 0.0:
                                continue
                    f = ndotl * atten * vis * lscale
                    r += col[0] * f
                    g += col[1] * f
                    b += col[2] * f
                i = row_base + px * 4
                atlas[i] = 255 if r >= 1.0 else int(r * 255.0 + 0.5) if r > 0.0 else 0
                atlas[i + 1] = 255 if g >= 1.0 else int(g * 255.0 + 0.5) if g > 0.0 else 0
                atlas[i + 2] = 255 if b >= 1.0 else int(b * 255.0 + 0.5) if b > 0.0 else 0
        if soften and ch.w > 2 and ch.h > 2:
            _soften_chart(atlas, size, ch, soften)
        if progress and (ci % 16 == 0 or ci == len(charts) - 1):
            progress(ci + 1, len(charts))
    return n_rays


def bake(objects, lights, size=ATLAS_SIZE, texels_per_unit=None,
         ambient=(0.06, 0.06, 0.08), shadows=True, pad=1,
         max_cell=None, flip_v=False, progress=None,
         smooth_angle=DEFAULT_SMOOTH_ANGLE, max_pages=8,
         shadow_keep=SHADOW_KEEP, soften=True,
         light_scale=LIGHT_SCALE, caster_policy=DEFAULT_CASTER_POLICY,
         max_density=None, shadow_gap=SHADOW_GAP):
    stage = getattr(progress, "stage", None) or (lambda text: None)
    stage("Laying out the surfaces")
    live = [(i, o) for i, o in enumerate(objects)
            if not o.get("skip") and not o.get("occluder_only")]
    occl = [(i, o) for i, o in enumerate(objects)
            if (o.get("occluder_only") or o.get("skip")) and o.get("verts")]
    charts = build_charts([o for _i, o in live])
    remap = {k: live[k][0] for k in range(len(live))}
    for ch in charts:
        ch.obj_index = remap[ch.obj_index]
        ids = objects[ch.obj_index].get("lit_ids")
        ch.lit_index = ids[ch.tri_indices[0]] if ids and ch.tri_indices else ch.obj_index

    stage("Fitting them on the pages")
    density, n_pages = pack_charts_pages(
        charts, size=size, texels_per_unit=texels_per_unit,
        pad=pad, max_cell=max_cell, max_pages=max_pages,
        max_density=max_density)

    def angle_of(obj):
        ang = obj.get("smooth_angle", smooth_angle)
        if ang is None:
            ang = smooth_angle
        try:
            return float(ang)
        except (TypeError, ValueError):
            return smooth_angle

    stage("Smoothing")
    n_smoothed = 0
    soft, whole = soft_corners(objects, angle_of)
    for ch in charts:
        ch.piece = whole.get((ch.obj_index, ch.tri_indices[0]), -1)
    for ch in charts:
        obj = objects[ch.obj_index]
        ang = angle_of(obj)
        if ang <= 0.0:
            if ch.tri_map is not None:
                tm = ch.tri_map
                ch.tri_map = (tm[0], tm[1], tm[2], tm[3], None)
                ch.smooth = True
            continue
        curved = ch.tri_map is not None
        if curved:
            ch.build_smooth_map(obj["verts"], obj["faces"], soft)
            n_smoothed += 1
            continue
        ch.build_smooth_normals(obj["verts"], obj["faces"], soft)
        if ch.smooth:
            ch.build_smooth_map(obj["verts"], obj["faces"], soft)
            n_smoothed += 1
    soft.clear()

    emitters, amb = _split_lights(lights, ambient, caster_policy)
    keep = min(1.0, max(0.0, float(shadow_keep)))
    lscale = max(0.0, float(light_scale))
    gap = max(1e-4, float(shadow_gap))

    grid = None
    pieces = []
    if shadows and any(e[5] for e in emitters):
        stage("Getting the shadows ready")
        tris = []
        for _i, o in (live + occl):
            if o.get("cast") is False:
                continue
            vs = o["verts"]
            nv = len(vs)
            for fi, f in enumerate(o["faces"]):
                a, b, c = f[0], f[1], f[2]
                if 0 <= a < nv and 0 <= b < nv and 0 <= c < nv:
                    pieces.append(whole.get((_i, fi), -1))
                    tris.append((vs[a], vs[b], vs[c]))
        grid = BF.make_grid(tris) or _TriGrid(tris)
        if caster_policy == "original":
            emitters = _drop_enclosed_casters(emitters, live, grid)

    pages = []
    for _ in range(n_pages):
        buf = bytearray(size * size * 4)
        buf[3::4] = b"\xFF" * (size * size)
        pages.append(buf)
    atlas = pages[0]

    ambr = max(0, min(255, int(amb[0] * 255.0 + 0.5)))
    ambg = max(0, min(255, int(amb[1] * 255.0 + 0.5)))
    ambb = max(0, min(255, int(amb[2] * 255.0 + 0.5)))

    stage("Lighting")
    soft = SOFTEN_CENTRE.get(1 if soften is True else int(soften or 1), 12) if soften else 0
    if BF.lib() is not None and not isinstance(grid, _TriGrid):
        n_rays = BF.light_pages(charts, objects, emitters, amb, keep, lscale, size, soft, shadows, grid, pages, progress, gap, pieces, SHADOW_SPREAD, OWN_GAP)
    else:
        n_rays = _light_pages_py(charts, objects, emitters, amb, keep, lscale, size, soften, shadows, grid,
                                 pages, progress, gap, pieces, SHADOW_SPREAD, OWN_GAP)
    stage("Finishing")

    object_uvs = _emit_uvs(objects, charts, size, flip_v)
    object_page = {}
    for ch in charts:
        object_page.setdefault(ch.obj_index, ch.page)
    inner = sorted(min(c.inner_w, c.inner_h) for c in charts) or [0]
    median_inner = inner[len(inner) // 2]
    target = DEFAULT_TEXELS_PER_UNIT if texels_per_unit is None \
        else float(texels_per_unit)
    stats = dict(charts=len(charts), density=density, rays=n_rays,
                 ambient=(ambr, ambg, ambb), lights=len(emitters),
                 median_texels=median_inner, pages=n_pages,
                 smooth_angle=smooth_angle, smoothed_charts=n_smoothed,
                 target_density=target,
                 coarser=len(set(c.obj_index for c in charts if c.fine < 0.98)),
                 degraded=density < target * 0.93)
    return BakeResult(bytes(pages[0]), size, object_uvs, density, charts,
                      stats, pages=[bytes(p) for p in pages],
                      object_page=object_page)


ENCLOSED_OPEN_FRACTION = 0.12


def _receiver_samples(live, limit=1500, seed=7):
    import random
    pts = []
    for _i, o in live:
        vs = o["verts"]
        nv = len(vs)
        for f in o["faces"]:
            a, b, c = f[0], f[1], f[2]
            if not (0 <= a < nv and 0 <= b < nv and 0 <= c < nv):
                continue
            n = _tri_normal(vs, a, b, c)
            if _length(n) < 1e-9:
                continue
            pts.append((tuple((vs[a][k] + vs[b][k] + vs[c][k]) / 3.0 for k in range(3)), n))
    if len(pts) > limit:
        pts = random.Random(seed).sample(pts, limit)
    return pts


def light_open_fraction(pos, far, samples, grid):
    seen = opened = 0
    rays = [] if hasattr(grid, "blocked") else None
    for wp, n in samples:
        d = _sub(pos, wp)
        dist = _length(d)
        if dist < 1e-6 or dist >= far:
            continue
        ld = (d[0] / dist, d[1] / dist, d[2] / dist)
        if _dot(n, ld) <= 0.0:
            continue
        seen += 1
        org = (wp[0] + n[0] * 0.05, wp[1] + n[1] * 0.05, wp[2] + n[2] * 0.05)
        if rays is not None:
            rays.append((org, ld, dist * 0.999))
        elif not grid.ray_blocked(org, ld, dist * 0.999):
            opened += 1
    if rays:
        opened = len(rays) - sum(grid.blocked(rays))
    return (opened / float(seen)) if seen else 1.0


def light_outside(lp, reach, grid, count=96):
    free = 0
    for i in range(count):
        y = 1.0 - (2.0 * i + 1.0) / count
        k, a = math.sqrt(1.0 - y * y), i * 2.399963229728653
        if not grid.ray_blocked(lp, (k * math.cos(a), y, k * math.sin(a)), reach):
            free += 1
    return free * 2 > count


def _drop_enclosed_casters(emitters, live, grid):
    samples = None
    out = []
    for e in emitters:
        kind, a, col, near, far, cast, skip = e
        if cast and cast != 2 and kind == "omni" and far != float("inf"):
            if samples is None:
                samples = _receiver_samples(live)
            if (light_open_fraction(a, far, samples, grid) < ENCLOSED_OPEN_FRACTION
                    and light_outside(a, far, grid)):
                e = (kind, a, col, near, far, False, skip)
        out.append(e)
    return out


SOFTEN_CENTRE = {1: 12, 2: 4}


def _smooth_chart_faces(ch, lp):
    tm = ch.tri_map
    if tm is not None and len(tm) > 5 and tm[5] is not None:
        vs = tm[3]
        for (_sa, _sb, _sc, a, b, c, _fn), cn in zip(tm[0], tm[5]):
            for vi, n in zip((a, b, c), cn):
                p = vs[vi]
                if ((lp[0] - p[0]) * n[0] + (lp[1] - p[1]) * n[1]
                        + (lp[2] - p[2]) * n[2]) > 0.0:
                    return True
        return False
    if tm is not None:
        vs, vn = tm[3], tm[4]
        for (_sa, _sb, _sc, a, b, c, fn) in tm[0]:
            for vi in (a, b, c):
                n = vn[vi] if vn else fn
                p = vs[vi]
                if ((lp[0] - p[0]) * n[0] + (lp[1] - p[1]) * n[1]
                        + (lp[2] - p[2]) * n[2]) > 0.0:
                    return True
        return False
    return True


def _soften_chart(atlas, size, ch, strength=1):
    if strength is True:
        strength = 1
    cw = SOFTEN_CENTRE.get(int(strength or 1), 12)
    tot_w = cw + 8
    w, h = ch.w, ch.h
    x0, y0 = ch.x, ch.y
    src = bytearray(w * h * 3)
    for j in range(h):
        row = ((y0 + j) * size + x0) * 4
        for i in range(w):
            k = row + i * 4
            m = (j * w + i) * 3
            src[m] = atlas[k]
            src[m + 1] = atlas[k + 1]
            src[m + 2] = atlas[k + 2]
    for j in range(h):
        jm = j - 1 if j > 0 else 0
        jp = j + 1 if j < h - 1 else h - 1
        row = ((y0 + j) * size + x0) * 4
        for i in range(w):
            im = i - 1 if i > 0 else 0
            ip = i + 1 if i < w - 1 else w - 1
            base = row + i * 4
            for c in range(3):
                tot = (src[(jm * w + im) * 3 + c] + src[(jm * w + i) * 3 + c]
                       + src[(jm * w + ip) * 3 + c]
                       + src[(j * w + im) * 3 + c]
                       + src[(j * w + i) * 3 + c] * cw
                       + src[(j * w + ip) * 3 + c]
                       + src[(jp * w + im) * 3 + c]
                       + src[(jp * w + i) * 3 + c]
                       + src[(jp * w + ip) * 3 + c])
                atlas[base + c] = (tot + tot_w // 2) // tot_w


def _emit_uvs(objects, charts, size, flip_v):
    pools = {}
    triples = {}
    lookup = {}
    for oi, obj in enumerate(objects):
        pools[oi] = []
        lookup[oi] = {}
        triples[oi] = [(0, 0, 0)] * len(obj.get("faces") or [])

    def push(oi, u, v):
        key = (round(u, 6), round(v, 6))
        idx = lookup[oi].get(key)
        if idx is None:
            idx = len(pools[oi])
            if idx > 0xFFFF:
                return 0xFFFF
            pools[oi].append((u, v))
            lookup[oi][key] = idx
        return idx

    for ch in charts:
        oi = ch.obj_index
        obj = objects[oi]
        verts = obj["verts"]
        faces = obj["faces"]
        vert_uv = {}
        for vi in ch.corners:
            s, t = ch.plane_uv(verts, vi)
            u = (ch.x + ch.pad + s * ch.inner_w) / float(size)
            v = (ch.y + ch.pad + t * ch.inner_h) / float(size)
            if flip_v:
                v = 1.0 - v
            vert_uv[vi] = push(oi, u, v)
        for fi in ch.tri_indices:
            f = faces[fi]
            triples[oi][fi] = (vert_uv.get(f[0], 0),
                               vert_uv.get(f[1], 0),
                               vert_uv.get(f[2], 0))

    out = {}
    for oi in pools:
        if not pools[oi]:
            continue
        out[oi] = (pools[oi], triples[oi])
    return out


def atlas_to_ppm(rgba, size, path):
    with open(path, "wb") as fh:
        fh.write(b"P6\n%d %d\n255\n" % (size, size))
        row = bytearray(size * 3)
        for y in range(size):
            base = y * size * 4
            row[0::3] = rgba[base + 0:base + size * 4:4]
            row[1::3] = rgba[base + 1:base + size * 4:4]
            row[2::3] = rgba[base + 2:base + size * 4:4]
            fh.write(bytes(row))


CELL_W = ATLAS_SIZE // 3
CELL_H = ATLAS_SIZE // 2

_FACE_LAYOUT = [
    ("+X", (0, 0)),
    ("+Y", (1, 0)),
    ("-Z", (2, 0)),
    ("+Z", (0, 1)),
    ("-Y", (1, 1)),
    ("-X", (2, 1)),
]
_FACE_CELL = dict(_FACE_LAYOUT)

LEGACY_PAD = 2


def cube_faces(size):
    h = size * 0.5
    y0, y1 = 0.0, size
    v = {
        0: (-h, y0, -h), 1: (h, y0, -h), 2: (h, y0, h), 3: (-h, y0, h),
        4: (-h, y1, -h), 5: (h, y1, -h), 6: (h, y1, h), 7: (-h, y1, h),
    }
    return {
        "-Y": (v[0], v[1], v[3], (0.0, -1.0, 0.0)),
        "+Y": (v[7], v[6], v[4], (0.0, 1.0, 0.0)),
        "-Z": (v[0], v[4], v[1], (0.0, 0.0, -1.0)),
        "+Z": (v[2], v[6], v[3], (0.0, 0.0, 1.0)),
        "-X": (v[3], v[7], v[0], (-1.0, 0.0, 0.0)),
        "+X": (v[1], v[5], v[2], (1.0, 0.0, 0.0)),
    }


def face_lightmap_uv_rect(face_name, pad=LEGACY_PAD):
    col, row = _FACE_CELL[face_name]
    x0 = col * CELL_W + pad
    x1 = col * CELL_W + CELL_W - pad
    y0 = row * CELL_H + pad
    y1 = row * CELL_H + CELL_H - pad
    u0, u1 = x0 / float(ATLAS_SIZE), x1 / float(ATLAS_SIZE)
    v0, v1 = y0 / float(ATLAS_SIZE), y1 / float(ATLAS_SIZE)
    return (u0, v0), (u1, v0), (u1, v1), (u0, v1)


def bake_lightmap(size, lights, ambient=(0.08, 0.08, 0.10), pad=LEGACY_PAD,
                  caster_policy=DEFAULT_CASTER_POLICY):
    out = bytearray(ATLAS_SIZE * ATLAS_SIZE * 4)
    out[3::4] = b"\xFF" * (ATLAS_SIZE * ATLAS_SIZE)
    faces = cube_faces(size)
    emitters, amb = _split_lights(lights, ambient, caster_policy)

    inner_w = CELL_W - 2 * pad
    inner_h = CELL_H - 2 * pad
    for face_name, (col, row) in _FACE_LAYOUT:
        c00, c10, c01, normal = faces[face_name]
        ox, oy = col * CELL_W, row * CELL_H
        for py in range(CELL_H):
            v = (py - pad + 0.5) / inner_h
            for px in range(CELL_W):
                u = (px - pad + 0.5) / inner_w
                wp = (c00[0] + (c10[0] - c00[0]) * u + (c01[0] - c00[0]) * v,
                      c00[1] + (c10[1] - c00[1]) * u + (c01[1] - c00[1]) * v,
                      c00[2] + (c10[2] - c00[2]) * u + (c01[2] - c00[2]) * v)
                r, g, b = amb
                for (kind, a, colr, near, far, _cast) in emitters:
                    if kind == "directional":
                        ndotl = _dot(normal, (-a[0], -a[1], -a[2]))
                        if ndotl <= 0.0:
                            continue
                        atten = 1.0
                    else:
                        to_light = _sub(a, wp)
                        dist = _length(to_light)
                        if dist < 1e-6 or dist >= far:
                            continue
                        ldir = (to_light[0] / dist, to_light[1] / dist,
                                to_light[2] / dist)
                        ndotl = _dot(normal, ldir)
                        if ndotl <= 0.0:
                            continue
                        if dist <= near:
                            atten = 1.0
                        else:
                            atten = (far - dist) / max(far - near, 1e-6)
                    r += colr[0] * ndotl * atten
                    g += colr[1] * ndotl * atten
                    b += colr[2] * ndotl * atten
                i = ((oy + py) * ATLAS_SIZE + (ox + px)) * 4
                out[i] = 255 if r >= 1.0 else int(r * 255.0 + 0.5) if r > 0.0 else 0
                out[i + 1] = 255 if g >= 1.0 else int(g * 255.0 + 0.5) if g > 0.0 else 0
                out[i + 2] = 255 if b >= 1.0 else int(b * 255.0 + 0.5) if b > 0.0 else 0
    return bytes(out)
