import json
import math
import os
import wr_extrafiles as XF
import struct

import wr_ease as EZ
import wr_keyframe as KF

MODES = EZ.MODES
PIVOTS = ("part centre", "node origin", "bottom", "top", "-X side", "+X side",
          "-Z side", "+Z side", "custom")
DEFAULTS = {"move": (0.0, 0.0, 0.0), "turn": (0.0, 0.0, 0.0), "scale": (1.0, 1.0, 1.0)}
ROWS = (("move", "move"), ("turn", "turn (deg)"), ("scale", "scale"))

IDENT = [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]


def mat_mul(a, b):
    r = [0.0] * 16
    for i in range(4):
        ai = i * 4
        a0, a1, a2, a3 = a[ai], a[ai + 1], a[ai + 2], a[ai + 3]
        for j in range(4):
            r[ai + j] = a0 * b[j] + a1 * b[4 + j] + a2 * b[8 + j] + a3 * b[12 + j]
    return r


def mat_inv(m):
    a, b, c = m[0], m[1], m[2]
    d, e, f = m[4], m[5], m[6]
    g, h, i = m[8], m[9], m[10]
    A = e * i - f * h
    B = -(d * i - f * g)
    C = d * h - e * g
    det = a * A + b * B + c * C
    if abs(det) < 1e-12:
        return None
    k = 1.0 / det
    inv3 = [A * k, -(b * i - c * h) * k, (b * f - c * e) * k,
            B * k, (a * i - c * g) * k, -(a * f - c * d) * k,
            C * k, -(a * h - b * g) * k, (a * e - b * d) * k]
    tx, ty, tz = m[12], m[13], m[14]
    out = [inv3[0], inv3[1], inv3[2], 0.0,
           inv3[3], inv3[4], inv3[5], 0.0,
           inv3[6], inv3[7], inv3[8], 0.0, 0.0, 0.0, 0.0, 1.0]
    out[12] = -(tx * out[0] + ty * out[4] + tz * out[8])
    out[13] = -(tx * out[1] + ty * out[5] + tz * out[9])
    out[14] = -(tx * out[2] + ty * out[6] + tz * out[10])
    return out


def apply(m, v):
    x, y, z = v[0], v[1], v[2]
    return (x * m[0] + y * m[4] + z * m[8] + m[12],
            x * m[1] + y * m[5] + z * m[9] + m[13],
            x * m[2] + y * m[6] + z * m[10] + m[14])


def apply_all(m, verts):
    m0, m1, m2, m4, m5, m6 = m[0], m[1], m[2], m[4], m[5], m[6]
    m8, m9, m10, m12, m13, m14 = m[8], m[9], m[10], m[12], m[13], m[14]
    return [(x * m0 + y * m4 + z * m8 + m12, x * m1 + y * m5 + z * m9 + m13,
             x * m2 + y * m6 + z * m10 + m14) for (x, y, z) in verts]


def translate(t):
    m = list(IDENT)
    m[12], m[13], m[14] = float(t[0]), float(t[1]), float(t[2])
    return m


def euler_rc(turn):
    yaw, pitch, roll = (math.radians(a) for a in turn)
    cy, sy = math.cos(yaw), math.sin(yaw)
    cx, sx = math.cos(pitch), math.sin(pitch)
    cz, sz = math.cos(roll), math.sin(roll)
    return ((cy * cz + sy * sx * sz, -cy * sz + sy * sx * cz, sy * cx),
            (cx * sz, cx * cz, -sx),
            (-sy * cz + cy * sx * sz, sy * sz + cy * sx * cz, cy * cx))


def rc_euler(rc):
    sp = max(-1.0, min(1.0, -rc[1][2]))
    pitch = math.asin(sp)
    if math.cos(pitch) > 1e-6:
        yaw = math.atan2(rc[0][2], rc[2][2])
        roll = math.atan2(rc[1][0], rc[1][1])
    else:
        roll = 0.0
        yaw = math.atan2(-rc[2][0], rc[0][0])
    return (math.degrees(yaw), math.degrees(pitch), math.degrees(roll))


def lin_from(rc, scale):
    out = list(IDENT)
    for i in range(3):
        for j in range(3):
            out[i * 4 + j] = rc[j][i] * scale[i]
    return out


def split_linear(m):
    rows = [[m[i * 4 + j] for j in range(3)] for i in range(3)]
    s = [math.sqrt(sum(c * c for c in r)) for r in rows]
    if min(s) < 1e-9:
        return None, None
    r0 = [c / s[0] for c in rows[0]]
    r1 = [c / s[1] for c in rows[1]]
    det = (rows[0][0] * (rows[1][1] * rows[2][2] - rows[1][2] * rows[2][1])
           - rows[0][1] * (rows[1][0] * rows[2][2] - rows[1][2] * rows[2][0])
           + rows[0][2] * (rows[1][0] * rows[2][1] - rows[1][1] * rows[2][0]))
    if det < 0:
        s[0] = -s[0]
        r0 = [-c for c in r0]
    d = sum(a * b for a, b in zip(r0, r1))
    r1 = [b - d * a for a, b in zip(r0, r1)]
    l1 = math.sqrt(sum(c * c for c in r1)) or 1.0
    r1 = [c / l1 for c in r1]
    r2 = [r0[1] * r1[2] - r0[2] * r1[1], r0[2] * r1[0] - r0[0] * r1[2], r0[0] * r1[1] - r0[1] * r1[0]]
    rrow = (r0, r1, r2)
    rc = tuple(tuple(rrow[j][i] for j in range(3)) for i in range(3))
    return rc, tuple(s)


def rc_quat(rc):
    m00, m01, m02 = rc[0]
    m10, m11, m12 = rc[1]
    m20, m21, m22 = rc[2]
    tr = m00 + m11 + m22
    if tr > 0:
        s = math.sqrt(tr + 1.0) * 2
        w, x, y, z = 0.25 * s, (m21 - m12) / s, (m02 - m20) / s, (m10 - m01) / s
    elif m00 > m11 and m00 > m22:
        s = math.sqrt(1.0 + m00 - m11 - m22) * 2
        w, x, y, z = (m21 - m12) / s, 0.25 * s, (m01 + m10) / s, (m02 + m20) / s
    elif m11 > m22:
        s = math.sqrt(1.0 + m11 - m00 - m22) * 2
        w, x, y, z = (m02 - m20) / s, (m01 + m10) / s, 0.25 * s, (m12 + m21) / s
    else:
        s = math.sqrt(1.0 + m22 - m00 - m11) * 2
        w, x, y, z = (m10 - m01) / s, (m02 + m20) / s, (m12 + m21) / s, 0.25 * s
    l = math.sqrt(w * w + x * x + y * y + z * z) or 1.0
    return (x / l, y / l, z / l, w / l)


def quat_rc(q):
    x, y, z, w = q
    l = math.sqrt(x * x + y * y + z * z + w * w) or 1.0
    x, y, z, w = x / l, y / l, z / l, w / l
    return ((1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)),
            (2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)),
            (2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)))


def file_to_math(q):
    w, x, y, z = q
    return (-x, -y, -z, w)


def math_to_file(q):
    x, y, z, w = q
    return (w, -x, -y, -z)


def trs(pos, qmath, scale):
    m = lin_from(quat_rc(qmath), scale)
    m[12], m[13], m[14] = float(pos[0]), float(pos[1]), float(pos[2])
    return m


def decompose(m):
    rc, s = split_linear(m)
    if rc is None:
        return (m[12], m[13], m[14]), (0.0, 0.0, 0.0, 1.0), (1.0, 1.0, 1.0)
    return (m[12], m[13], m[14]), rc_quat(rc), s


def _solve(A, B):
    n = len(A)
    M = [list(A[i]) + list(B[i]) for i in range(n)]
    w = len(M[0])
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[p][c]) < 1e-12:
            return None
        M[c], M[p] = M[p], M[c]
        piv = M[c][c]
        M[c] = [v / piv for v in M[c]]
        for r in range(n):
            if r != c and M[r][c] != 0.0:
                k = M[r][c]
                M[r] = [a - k * b for a, b in zip(M[r], M[c])]
    return [row[n:w] for row in M]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _len(a):
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def fit_affine(local, world, faces=None):
    n = min(len(local), len(world))
    if n < 3:
        return None
    L = [tuple(local[i]) for i in range(n)]
    Wd = [tuple(world[i]) for i in range(n)]
    cl = tuple(sum(v[k] for v in L) / n for k in range(3))
    cw = tuple(sum(v[k] for v in Wd) / n for k in range(3))
    ext = max(max(abs(v[k] - cl[k]) for v in L) for k in range(3)) or 1.0
    cov = [[0.0] * 3 for _ in range(3)]
    for v in L:
        d = _sub(v, cl)
        for a in range(3):
            for b in range(3):
                cov[a][b] += d[a] * d[b]
    det = (cov[0][0] * (cov[1][1] * cov[2][2] - cov[1][2] * cov[2][1])
           - cov[0][1] * (cov[1][0] * cov[2][2] - cov[1][2] * cov[2][0])
           + cov[0][2] * (cov[1][0] * cov[2][1] - cov[1][1] * cov[2][0]))
    tr = cov[0][0] + cov[1][1] + cov[2][2]
    if tr <= 0:
        return None
    if det < 1e-9 * tr ** 3:
        nl = nw = None
        al = aw = 0.0
        tris = [(f[0], f[1], f[2]) for f in (faces or [])] or [(0, 1, 2)]
        for a, b, c in tris:
            if max(a, b, c) >= n:
                continue
            x = _cross(_sub(L[b], L[a]), _sub(L[c], L[a]))
            if _len(x) > al:
                al = _len(x)
                nl = x
                aw_v = _cross(_sub(Wd[b], Wd[a]), _sub(Wd[c], Wd[a]))
                aw = _len(aw_v)
                nw = aw_v
        if nl is None or al < 1e-12 or aw < 1e-12:
            return None
        k = math.sqrt(aw / al)
        ul = tuple(c / al * ext for c in nl)
        uw = tuple(c / aw * ext * k for c in nw)
        L = L + [tuple(cl[i] + ul[i] for i in range(3)), tuple(cl[i] - ul[i] for i in range(3))]
        Wd = Wd + [tuple(cw[i] + uw[i] for i in range(3)), tuple(cw[i] - uw[i] for i in range(3))]
    XtX = [[0.0] * 4 for _ in range(4)]
    XtY = [[0.0] * 3 for _ in range(4)]
    for v, w in zip(L, Wd):
        x = (v[0] - cl[0], v[1] - cl[1], v[2] - cl[2], 1.0)
        for a in range(4):
            xa = x[a]
            row = XtX[a]
            for b in range(4):
                row[b] += xa * x[b]
            ry = XtY[a]
            ry[0] += xa * w[0]
            ry[1] += xa * w[1]
            ry[2] += xa * w[2]
    sol = _solve(XtX, XtY)
    if sol is None:
        return None
    m = [sol[0][0], sol[0][1], sol[0][2], 0.0,
         sol[1][0], sol[1][1], sol[1][2], 0.0,
         sol[2][0], sol[2][1], sol[2][2], 0.0,
         sol[3][0], sol[3][1], sol[3][2], 1.0]
    return mat_mul(translate((-cl[0], -cl[1], -cl[2])), m)


def _tuple(v, n=3):
    if isinstance(v, (tuple, list)):
        return tuple(float(c) for c in v[:n])
    return (float(v),) * n


class PoseTrack(KF.Track):

    __slots__ = ("part", "kind")

    def __init__(self, part, kind):
        KF.Track.__init__(self, KF.CH_VEC3)
        self.part = part
        self.kind = kind

    def sample(self, frame):
        return self.part.interp(self, frame)

    def sample_curve(self, f0, f1, n=160):
        return EZ.curve(self, lambda f: self.part.interp(self, f), f0, f1, n)


class Part(EZ.KeyModes):

    def __init__(self, rig, ni):
        self.rig = rig
        self.ni = ni
        nd = rig.nodes[ni]
        self.name = nd.get("name") or ("node %d" % ni)
        self.mode = "flowing"
        self.key_modes = {}
        self.pivot_mode = "part centre"
        self.pivot_custom = (0.0, 0.0, 0.0)
        self.move = PoseTrack(self, "move")
        self.turn = PoseTrack(self, "turn")
        self.scale = PoseTrack(self, "scale")
        self.touched = False
        self.r0 = list(rig.rest_local(ni))
        self.local_verts = []

    def tracks(self):
        return [(lab, getattr(self, k), 3) for k, lab in ROWS]

    def has_keys(self):
        return bool(self.move.keys or self.turn.keys or self.scale.keys)

    def key_frames(self):
        fs = set()
        for t in (self.move, self.turn, self.scale):
            fs.update(round(f, 3) for f in t.frames())
        return sorted(fs)

    def frame_range(self):
        fs = self.key_frames()
        return (fs[0], fs[-1]) if fs else (0.0, 0.0)

    def interp(self, track, frame):
        return EZ.run(track.keys, frame, 3, self.mode_at) if track.keys else DEFAULTS[track.kind]

    def values(self, frame):
        return (self.interp(self.move, frame), self.interp(self.turn, frame),
                self.interp(self.scale, frame))

    def pivot_local(self):
        vs = self.local_verts
        if self.pivot_mode == "custom":
            return tuple(self.pivot_custom)
        if self.pivot_mode == "node origin" or not vs:
            return (0.0, 0.0, 0.0)
        lo = [min(v[k] for v in vs) for k in range(3)]
        hi = [max(v[k] for v in vs) for k in range(3)]
        c = [(lo[k] + hi[k]) * 0.5 for k in range(3)]
        side = {"bottom": (1, lo), "top": (1, hi), "-X side": (0, lo), "+X side": (0, hi),
                "-Z side": (2, lo), "+Z side": (2, hi)}.get(self.pivot_mode)
        if side:
            c[side[0]] = side[1][side[0]]
        return tuple(c)

    def pivot_parent(self):
        return apply(self.r0, self.pivot_local())

    def delta(self, move, turn, scale):
        p = self.pivot_parent()
        lin = lin_from(euler_rc(turn), scale)
        d = mat_mul(translate((-p[0], -p[1], -p[2])), lin)
        return mat_mul(d, translate((p[0] + move[0], p[1] + move[1], p[2] + move[2])))

    def local_at(self, frame):
        mv, tn, sc = self.values(frame)
        return mat_mul(self.r0, self.delta(mv, tn, sc))

    def values_from_local(self, local, frame):
        inv0 = mat_inv(self.r0)
        if inv0 is None:
            return None
        d = mat_mul(inv0, local)
        rc, s = split_linear(d)
        if rc is None:
            return None
        p = self.pivot_parent()
        lp = apply([d[0], d[1], d[2], 0.0, d[4], d[5], d[6], 0.0, d[8], d[9], d[10], 0.0, 0, 0, 0, 1.0], p)
        move = (d[12] - p[0] + lp[0], d[13] - p[1] + lp[1], d[14] - p[2] + lp[2])
        near = self.interp(self.turn, frame)
        turn = nearest_euler(rc_euler(rc), near)
        return move, turn, s

    def set_key(self, frame, move=None, turn=None, scale=None):
        frame = float(frame)
        if move is not None:
            self.move.set_key(frame, tuple(float(c) for c in move))
        if turn is not None:
            self.turn.set_key(frame, tuple(float(c) for c in turn))
        if scale is not None:
            self.scale.set_key(frame, tuple(float(c) for c in scale))
        self.touched = True

    def remove_keys_at(self, frame, tol=0.5):
        n = 0
        for t in (self.move, self.turn, self.scale):
            n += t.remove_key(frame, tol)
        if n:
            self.touched = True
        return n

    def to_dict(self):
        def tr(t):
            return [[f, list(v)] for f, v in t.keys]
        return dict(mode=self.mode, key_modes=self.modes_list(), pivot=self.pivot_mode, pivot_custom=list(self.pivot_custom),
                    move=tr(self.move), turn=tr(self.turn), scale=tr(self.scale))

    def from_dict(self, d):
        self.mode = EZ.clean(d.get("mode"))
        self.load_modes(d.get("key_modes"))
        self.pivot_mode = d.get("pivot", "part centre")
        if self.pivot_mode not in PIVOTS:
            self.pivot_mode = "part centre"
        self.pivot_custom = tuple(float(c) for c in (d.get("pivot_custom") or (0, 0, 0))[:3])
        for k in ("move", "turn", "scale"):
            t = getattr(self, k)
            t.keys = []
            for f, v in d.get(k, []):
                t.set_key(float(f), tuple(float(c) for c in v[:3]))


def _wrap_near(a, ref):
    return a + 360.0 * round((ref - a) / 360.0)


def nearest_euler(e, ref):
    alt = (e[0] + 180.0, 180.0 - e[1], e[2] + 180.0)
    best, bd = None, None
    for cand in (e, alt):
        c = tuple(_wrap_near(cand[k], ref[k]) for k in range(3))
        d = sum(abs(c[k] - ref[k]) for k in range(3))
        if bd is None or d < bd - 1e-6:
            best, bd = c, d
    return best


def parse_nodes(buf, span):
    import wranim
    nodes = wranim.parse_nodes(buf, span)
    if not nodes:
        return nodes
    lo, hi = span
    root_end = nodes[0]["end"]
    p = root_end
    guard = 0
    while p + 8 <= hi and buf[p:p + 2] == b"\xF0\x00" and buf[p + 6:p + 8] == b"\xF4\x00" and guard < 256:
        guard += 1
        more = wranim.parse_nodes(buf, (p, hi))
        if not more:
            break
        base = len(nodes)
        for nd in more:
            nd["index"] += base
            if nd["parent_index"] is not None:
                nd["parent_index"] += base
            nodes.append(nd)
        p = more[0]["end"]
    return nodes


class Rig(object):

    def __init__(self, name, cls, buf, span, origin):
        self.name = name
        self.cls = cls or ""
        self.origin = origin
        self.set_source(buf, span)
        self.parts = {}
        self.binds = {}
        self.dirty = False

    def set_source(self, buf, span):
        self.buf = buf
        self.span = span
        self.nodes = parse_nodes(buf, span)
        self.anim = KF.settle(KF.read_animation(buf, span[0], span[1], self.name), self.nodes)
        self._by_name = {}
        for i, nd in enumerate(self.nodes):
            if nd.get("name"):
                self._by_name.setdefault(nd["name"], i)
        self._dup_skip = set()
        for nm, i in list(self._by_name.items()):
            same = [j for j, nd in enumerate(self.nodes) if nd.get("name") == nm]
            if len(same) < 2:
                continue
            mesh = [j for j in same if self.nodes[j].get("is_mesh")]
            if mesh and len(mesh) < len(same):
                self._by_name[nm] = mesh[0]
                self._dup_skip.update(j for j in same if j not in mesh)
        self._topo = []
        seen = [False] * len(self.nodes)
        for i in range(len(self.nodes)):
            chain = []
            cur = i
            while cur is not None and 0 <= cur < len(self.nodes) and not seen[cur]:
                chain.append(cur)
                seen[cur] = True
                cur = self.nodes[cur].get("parent_index")
            self._topo.extend(reversed(chain))

    def node_index(self, name):
        if name in self._by_name:
            return self._by_name[name]
        base = (name or "").split(" #", 1)[0].split("::")[-1].strip()
        if base in self._by_name:
            return self._by_name[base]
        for nn, i in self._by_name.items():
            if base and (nn.startswith(base) or base.startswith(nn)):
                return i
        return None

    def binding(self, ni):
        nd = self.nodes[ni]
        nm = nd.get("name") or ""
        if ni in getattr(self, "_dup_skip", ()):
            return None
        if nm in self.binds:
            return self.binds[nm]
        return nd.get("anim_nmb")

    def file_local(self, ni, frame):
        nd = self.nodes[ni]
        k = self.binding(ni)
        if k is not None and 0 <= k < len(self.anim.keys):
            ak = self.anim.keys[k]
            p, r, s = ak.sample(frame)
            return trs(p, file_to_math(r), _tuple(s))
        if nd.get("matrix") is not None:
            return list(nd["matrix"])
        return list(IDENT)

    def rest_local(self, ni):
        nd = self.nodes[ni]
        if nd.get("matrix") is not None:
            return list(nd["matrix"])
        k = self.binding(ni)
        if k is not None and 0 <= k < len(self.anim.keys):
            ak = self.anim.keys[k]
            return trs(ak.base_pos, file_to_math(ak.base_rot), _tuple(ak.base_scale))
        return list(IDENT)

    def is_skinned(self, ni):
        return self.nodes[ni].get("skin_nmb") is not None

    def part(self, ni, create=True):
        nm = self.nodes[ni].get("name") or ("node %d" % ni)
        if ni in getattr(self, "_dup_skip", ()):
            ni = self._by_name.get(nm, ni)
        p = self.parts.get(nm)
        if p is None and create:
            p = Part(self, ni)
            self.parts[nm] = p
        return p

    def local(self, ni, frame):
        if ni in getattr(self, "_dup_skip", ()):
            return self.file_local(ni, frame)
        nm = self.nodes[ni].get("name") or ("node %d" % ni)
        p = self.parts.get(nm)
        if p is not None and p.touched and p.has_keys():
            return p.local_at(frame)
        return self.file_local(ni, frame)

    def world(self, frame, override=None):
        out = [None] * len(self.nodes)
        for ni in self._topo:
            loc = override[ni] if override and ni in override else self.local(ni, frame)
            par = self.nodes[ni].get("parent_index")
            if par is None or par == ni or out[par] is None:
                out[ni] = loc
            else:
                out[ni] = mat_mul(loc, out[par])
        return out

    def parent_world(self, ni, frame, world=None):
        par = self.nodes[ni].get("parent_index")
        if par is None or par == ni:
            return list(IDENT)
        w = world or self.world(frame)
        return w[par] or list(IDENT)

    def file_range(self):
        lo = hi = None
        for k in self.anim.keys:
            fs = k.frames()
            if fs:
                lo = fs[0] if lo is None else min(lo, fs[0])
                hi = fs[-1] if hi is None else max(hi, fs[-1])
        return lo, hi

    def frame_range(self):
        fs = []
        for p in self.parts.values():
            fs += p.key_frames()
        lo, hi = self.file_range()
        if lo is not None:
            fs += [lo, hi]
        for s in self.anim.sequences:
            fs += [s.start, s.end]
        return (min(fs), max(fs)) if fs else (0.0, 30.0)

    def import_part(self, ni, step=10):
        p = self.part(ni)
        k = self.binding(ni)
        if k is None or not (0 <= k < len(self.anim.keys)):
            return 0
        ak = self.anim.keys[k]
        fs = ak.frames()
        if not fs:
            return 0
        step = max(1, int(step))
        lo, hi = fs[0], fs[-1]
        if len(fs) <= 12:
            frames = list(fs)
        else:
            frames = []
            f = lo
            while f < hi - 1e-6:
                frames.append(f)
                f += step
            frames.append(hi)
        p.move.keys, p.turn.keys, p.scale.keys = [], [], []
        p.key_modes = {}
        was = p.touched
        for f in frames:
            v = p.values_from_local(self.file_local(ni, f), f)
            if v is None:
                continue
            mv, tn, sc = v
            p.move.set_key(f, mv)
            p.turn.set_key(f, tn)
            p.scale.set_key(f, sc)
        p.touched = was
        return len(frames)

    def key_from_world(self, ni, frame, local_verts, world_verts, placement, faces=None, what="all"):
        a = fit_affine(local_verts, world_verts, faces)
        if a is None:
            return None
        pinv = mat_inv(placement) if placement else list(IDENT)
        pw = self.parent_world(ni, frame)
        pwinv = mat_inv(pw)
        if pinv is None or pwinv is None:
            return None
        local = mat_mul(mat_mul(a, pinv), pwinv)
        p = self.part(ni)
        v = p.values_from_local(local, frame)
        if v is None:
            return None
        mv, tn, sc = v
        if what == "move":
            p.set_key(frame, move=mv)
        elif what == "turn":
            p.set_key(frame, turn=tn)
        elif what == "scale":
            p.set_key(frame, scale=sc)
        else:
            p.set_key(frame, mv, tn, sc)
        self.dirty = True
        return v

    def edited_parts(self):
        return [p for p in self.parts.values() if p.touched and p.has_keys()]

    def key_range(self):
        fs = []
        for p in self.edited_parts():
            fs += p.key_frames()
        return (min(fs), max(fs)) if fs else None

    def bake_into_anim(self, lo=None, hi=None):
        made = []
        parts = self.edited_parts()
        if not parts:
            return made
        r = self.key_range()
        if lo is None or hi is None:
            lo, hi = r
        lo, hi = int(math.floor(lo)), int(math.ceil(hi))
        if hi <= lo:
            hi = lo + 1
        for p in parts:
            k = self.binding(p.ni)
            if k is None or not (0 <= k < len(self.anim.keys)):
                k = len(self.anim.keys)
                self.anim.key(k)
                self.binds[p.name] = k
            ak = KF.AnimKey()
            prev = None
            pos_t, rot_t, scl_t = KF.Track(KF.CH_VEC3), KF.Track(KF.CH_QUAT), KF.Track(KF.CH_VEC3)
            varies = False
            for f in range(lo, hi + 1):
                pos, q, s = decompose(p.local_at(float(f)))
                fq = math_to_file(q)
                if prev is not None and sum(a * b for a, b in zip(prev, fq)) < 0:
                    fq = tuple(-c for c in fq)
                prev = fq
                pos_t.keys.append((float(f), tuple(float(c) for c in pos)))
                rot_t.keys.append((float(f), tuple(float(c) for c in fq)))
                scl_t.keys.append((float(f), tuple(float(c) for c in s)))
                if any(abs(c - 1.0) > 1e-4 for c in s):
                    varies = True
            ak.pos, ak.rot = pos_t, rot_t
            if varies:
                ak.scale = scl_t
            ak.base_pos = pos_t.keys[0][1]
            ak.base_rot = rot_t.keys[0][1]
            ak.base_scale = scl_t.keys[0][1]
            old = self.anim.keys[k]
            ak.extra = old.extra
            self.anim.keys[k] = ak
            made.append((p.name, k, len(pos_t.keys)))
        return made

    def swept_bounds(self, verts_by_node, lo, hi, pad=1.06):
        if not verts_by_node:
            return None
        L = [1e30] * 3
        H = [-1e30] * 3
        lo, hi = float(lo), float(hi)
        n = max(1, min(120, int(hi - lo)))
        frames = sorted(set([lo + (hi - lo) * i / float(n) for i in range(n + 1)]
                            + [f for p in self.edited_parts() for f in p.key_frames()]))
        for f in frames:
            w = self.world(f)
            for ni, vs in verts_by_node.items():
                if w[ni] is None:
                    continue
                for v in apply_all(w[ni], vs):
                    for k in range(3):
                        if v[k] < L[k]:
                            L[k] = v[k]
                        if v[k] > H[k]:
                            H[k] = v[k]
        if L[0] > H[0]:
            return None
        c = [(L[i] + H[i]) * 0.5 for i in range(3)]
        e = [max(1e-3, (H[i] - L[i]) * 0.5 * pad) for i in range(3)]
        return (tuple(c[i] - e[i] for i in range(3)), tuple(c[i] + e[i] for i in range(3)))

    def to_dict(self):
        return dict(parts={nm: p.to_dict() for nm, p in self.parts.items() if p.has_keys()})

    def load_dict(self, d):
        n = 0
        for nm, pd in (d.get("parts") or {}).items():
            ni = self.node_index(nm)
            if ni is None:
                continue
            p = self.part(ni)
            p.from_dict(pd)
            p.touched = False
            n += 1
        return n


def read_sidecar(doc):
    sc = XF.read_path(getattr(doc, "source_path", None), "lpta")
    if not sc:
        return {}
    try:
        with open(sc, encoding="utf-8") as fh:
            d = json.load(fh)
        return d.get("templates") or {}
    except Exception:
        return {}


def write_sidecar(doc, rigs):
    data = read_sidecar(doc)
    sc = XF.write_path(getattr(doc, "source_path", None), "lpta")
    if not sc:
        return None
    for nm, rig in rigs.items():
        d = rig.to_dict()
        if d["parts"]:
            data[nm] = d
    with open(sc, "w", encoding="utf-8") as fh:
        json.dump(dict(version=1, templates=data), fh, indent=1)
    return sc


def template_sources(doc):
    out = {}
    src = getattr(doc, "_source_bytes", None) or b""
    for n, c, s, e in (KF.template_blocks(src) if src else []):
        out.setdefault(n, (c, src, (s, e), "source"))
    for ch in (getattr(doc, "pending_tpl_chunks", None) or []):
        try:
            blob = ch.to_bytes(0)
        except Exception:
            continue
        for n, c, s, e in KF.template_blocks(blob):
            out[n] = (c, blob, (s, e), "pending")
    for n, ch in (getattr(doc, "tpl_overrides", None) or {}).items():
        try:
            blob = ch.to_bytes(0)
        except Exception:
            continue
        for n2, c, s, e in KF.template_blocks(blob):
            if n2 == n:
                out[n] = (c, blob, (s, e), "override")
    return out


def placement16(doc, am):
    want = getattr(am, "inst_name", "") or am.actor
    for sn in (getattr(doc, "snias", None) or []):
        if sn.name == want:
            try:
                return [float(c) for c in sn.matrix16()]
            except Exception:
                break
    return list(IDENT)


def sequence_presets(cls, lo, hi, fps=30.0):
    ms = max(1.0, (hi - lo) / max(1.0, fps) * 1000.0)
    c = (cls or "").lower()
    if c == "door":
        return [("OPEN", lo, hi, ms), ("CLOSE", hi, lo, ms)]
    if c == "button":
        return [("PUSH", lo, hi, ms), ("POP", hi, lo, ms)]
    if c == "sob_blade":
        return [("ROTATE", lo, hi, ms)]
    if c == "dyn_destroy":
        return [("BREAK", lo, hi, ms)]
    if c == "dynamic":
        return [("OPEN", lo, hi, ms), ("CLOSE", hi, lo, ms)]
    return [("ANIM", lo, hi, ms)]
