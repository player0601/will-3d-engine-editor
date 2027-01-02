
import math
import bisect
import operator
import struct

T_ANIMLIST = b"\xE8\x02"
T_ANIMKEY  = b"\xE9\x02"
T_SEQLIST  = b"\xE6\x02"
T_SEQ      = b"\xE7\x02"
T_BVOLLIST = b"\xF9\x02"
T_SEQ_F3   = b"\xF3\x02"
T_SEQ_SPAN = b"\xF4\x02"
T_SEQ_EVT  = b"\xF7\x02"
T_BVOL     = b"\xF8\x02"
T_END      = b"\x01\x00"

T_TRK_POS  = b"\xEA\x02"
T_TRK_ROT  = b"\xEB\x02"
T_TRK_SCL  = b"\xEC\x02"
T_TRK_4TH  = b"\xED\x02"
T_BASE_POS = b"\xFA\x02"
T_BASE_ROT = b"\xFB\x02"
T_BASE_SCL = b"\xFC\x02"

SPLINE_TYPES = {
    0: (8,  1, "LINEAR1D"),
    1: (12, 2, "LINEAR2D"),
    2: (16, 3, "LINEAR3D"),
    3: (16, 1, "HERMIT"),
    4: (28, 2, "BEZIER2D"),
    5: (40, 3, "BEZIER3D"),
    6: (8,  1, "LAGRANGE"),
    7: (20, 4, "QUAT"),
    8: (20, 4, "COLOR"),
}
CH_SCALAR = 0
CH_VEC3 = 2
CH_QUAT = 7

_F = struct.Struct("<f")
_frame_of = operator.itemgetter(0)


def _f32(v):
    return _F.pack(float(v))


def _u32(v):
    return struct.pack("<I", int(v) & 0xFFFFFFFF)


def _cstr(s):
    return (s or "").encode("ascii", "ignore") + b"\x00"


def spline_size(channel_type, count):
    es = SPLINE_TYPES.get(channel_type, (16, 3, "?"))[0]
    return 8 + int(count) * es


class Track(object):

    __slots__ = ("channel_type", "keys")

    def __init__(self, channel_type=CH_VEC3, keys=None):
        self.channel_type = channel_type
        self.keys = list(keys or [])

    def set_key(self, frame, value):
        frame = float(frame)
        for i, (f, _v) in enumerate(self.keys):
            if abs(f - frame) < 1e-6:
                self.keys[i] = (frame, value)
                return
            if f > frame:
                self.keys.insert(i, (frame, value))
                return
        self.keys.append((frame, value))

    def remove_key(self, frame, tol=1e-6):
        n = len(self.keys)
        self.keys = [(f, v) for (f, v) in self.keys if abs(f - frame) > tol]
        return n - len(self.keys)

    def frames(self):
        return [f for f, _v in self.keys]

    @property
    def comps(self):
        return SPLINE_TYPES.get(self.channel_type, (16, 3, "?"))[1]

    def sample(self, frame):
        if not self.keys:
            return None
        if frame <= self.keys[0][0]:
            return self.keys[0][1]
        if frame >= self.keys[-1][0]:
            return self.keys[-1][1]
        i = bisect.bisect_left(self.keys, frame, key=_frame_of) - 1
        if 0 <= i < len(self.keys) - 1:
            f0, v0 = self.keys[i]
            f1, v1 = self.keys[i + 1]
            if f0 <= frame <= f1:
                t = 0.0 if f1 == f0 else (frame - f0) / (f1 - f0)
                if self.channel_type == CH_QUAT:
                    return _qnlerp(v0, v1, t)
                if self.comps == 1:
                    a = v0 if not isinstance(v0, (tuple, list)) else v0[0]
                    b = v1 if not isinstance(v1, (tuple, list)) else v1[0]
                    return a + (b - a) * t
                return tuple(v0[k] + (v1[k] - v0[k]) * t
                             for k in range(self.comps))
        return self.keys[-1][1]

    def to_payload(self):
        comps = self.comps
        row = struct.Struct("<%df%dx" % (1 + comps, max(0, SPLINE_TYPES[self.channel_type][0] - 4 - comps * 4))).pack
        head = _u32(self.channel_type) + _u32(len(self.keys))
        if comps == 1:
            return head + b"".join([row(f, v[0] if isinstance(v, (tuple, list)) else v) for f, v in self.keys])
        return head + b"".join([row(f, *v[:comps]) for f, v in self.keys])

    @staticmethod
    def from_payload(buf):
        if len(buf) < 8:
            return None
        ctype = struct.unpack_from("<I", buf, 0)[0]
        n = struct.unpack_from("<I", buf, 4)[0]
        es, comps, _nm = SPLINE_TYPES.get(ctype, (16, 3, "?"))
        if n < 0 or 8 + n * es > len(buf) + 3:
            return None
        used = 4 + comps * 4
        n = min(n, max(0, (len(buf) - 8 - used) // es + 1)) if len(buf) >= 8 + used else 0
        blob = bytes(buf[8:8 + n * es]).ljust(n * es, b"\0")
        rows = struct.iter_unpack("<%df%dx" % (1 + comps, es - used), blob)
        keys = [(r[0], r[1]) for r in rows] if comps == 1 else [(r[0], r[1:]) for r in rows]
        return Track(ctype, keys)


def _qnorm(q):
    l = math.sqrt(sum(c * c for c in q)) or 1.0
    return tuple(c / l for c in q)


def _qnlerp(a, b, t):
    if sum(x * y for x, y in zip(a, b)) < 0.0:
        b = tuple(-c for c in b)
    return _qnorm(tuple(a[k] + (b[k] - a[k]) * t for k in range(4)))


def quat_identity():
    return (1.0, 0.0, 0.0, 0.0)


def quat_axis_angle(axis, degrees):
    x, y, z = axis
    l = math.sqrt(x * x + y * y + z * z) or 1.0
    h = math.radians(degrees) * 0.5
    s = math.sin(h)
    return (math.cos(h), x / l * s, y / l * s, z / l * s)


def quat_to_euler(q):
    w, x, y, z = q
    sinr = 2.0 * (w * x + y * z)
    cosr = 1.0 - 2.0 * (x * x + y * y)
    roll = math.atan2(sinr, cosr)
    sinp = max(-1.0, min(1.0, 2.0 * (w * y - z * x)))
    pitch = math.asin(sinp)
    siny = 2.0 * (w * z + x * y)
    cosy = 1.0 - 2.0 * (y * y + z * z)
    yaw = math.atan2(siny, cosy)
    return (math.degrees(roll), math.degrees(pitch), math.degrees(yaw))


def euler_to_quat(rx, ry, rz):
    cr, sr = math.cos(math.radians(rx) / 2), math.sin(math.radians(rx) / 2)
    cp, sp = math.cos(math.radians(ry) / 2), math.sin(math.radians(ry) / 2)
    cy, sy = math.cos(math.radians(rz) / 2), math.sin(math.radians(rz) / 2)
    return _qnorm((cr * cp * cy + sr * sp * sy,
                   sr * cp * cy - cr * sp * sy,
                   cr * sp * cy + sr * cp * sy,
                   cr * cp * sy - sr * sp * cy))


class AnimKey(object):

    __slots__ = ("base_pos", "base_rot", "base_scale",
                 "pos", "rot", "scale", "extra", "plain")

    def __init__(self):
        self.base_pos = (0.0, 0.0, 0.0)
        self.base_rot = quat_identity()
        self.base_scale = (1.0, 1.0, 1.0)
        self.pos = Track(CH_VEC3)
        self.rot = Track(CH_QUAT)
        self.scale = Track(CH_VEC3)
        self.extra = None
        self.plain = False

    def frames(self):
        f = set(self.pos.frames()) | set(self.rot.frames()) | set(self.scale.frames())
        return sorted(f)

    def frame_range(self):
        fs = self.frames()
        return (min(fs), max(fs)) if fs else (0.0, 0.0)

    def is_empty(self):
        return not (self.pos.keys or self.rot.keys or self.scale.keys)

    def sample(self, frame):
        p = self.pos.sample(frame) if self.pos.keys else self.base_pos
        r = self.rot.sample(frame) if self.rot.keys else self.base_rot
        s = self.scale.sample(frame) if self.scale.keys else self.base_scale
        return p, r, s

    def set_key(self, frame, pos=None, rot=None, scale=None):
        if pos is not None:
            self.pos.set_key(frame, tuple(float(c) for c in pos))
        if rot is not None:
            self.rot.set_key(frame, _qnorm(tuple(float(c) for c in rot)))
        if scale is not None:
            self.scale.set_key(frame, tuple(float(c) for c in scale))

    def remove_key(self, frame):
        return (self.pos.remove_key(frame) + self.rot.remove_key(frame)
                + self.scale.remove_key(frame))


class Sequence(object):

    __slots__ = ("name", "start", "end", "duration_ms", "flags",
                 "events", "f3", "span", "has_trailer")

    def __init__(self, name="ANIM", start=0.0, end=30.0, duration_ms=2000.0,
                 events=None, flags=0, f3=0, span=None, has_trailer=True):
        self.name = name
        self.start = float(start)
        self.end = float(end)
        self.duration_ms = float(duration_ms)
        self.flags = int(flags)
        self.events = list(events or [0] * 10)[:10]
        self.events += [0] * (10 - len(self.events))
        self.f3 = int(f3)
        self.span = (abs(self.end - self.start) if span is None
                     else float(span))
        self.has_trailer = bool(has_trailer)

    @property
    def action_frame(self):
        return self.events[0]

    @action_frame.setter
    def action_frame(self, v):
        self.events[0] = int(v)

    @property
    def reversed(self):
        return self.end < self.start

    def payload(self):
        return (_cstr(self.name) + _f32(self.start) + _f32(self.end)
                + _f32(self.duration_ms) + _u32(self.flags)
                + _u32(self.events[0]))

    def trailer_payloads(self):
        if not self.has_trailer:
            return None
        return (_u32(self.f3),
                _f32(self.span),
                b"".join(_u32(v) for v in self.events))

    def __repr__(self):
        return "<Sequence %r %g..%g %gms>" % (self.name, self.start, self.end,
                                              self.duration_ms)


class ActorAnimation(object):

    __slots__ = ("keys", "sequences", "name", "bvols", "had_bvol_list")

    def __init__(self, name=""):
        self.name = name
        self.keys = []
        self.sequences = []
        self.bvols = []
        self.had_bvol_list = False

    def key(self, index=0):
        while len(self.keys) <= index:
            self.keys.append(AnimKey())
        return self.keys[index]

    def frame_range(self):
        lo = hi = None
        for k in self.keys:
            fs = k.frames()
            if not fs:
                continue
            lo = fs[0] if lo is None else min(lo, fs[0])
            hi = fs[-1] if hi is None else max(hi, fs[-1])
        for s in self.sequences:
            a, b = min(s.start, s.end), max(s.start, s.end)
            lo = a if lo is None else min(lo, a)
            hi = b if hi is None else max(hi, b)
        return (lo or 0.0, hi or 0.0)

    def sequence(self, name):
        for s in self.sequences:
            if s.name.upper() == (name or "").upper():
                return s
        return None

    def add_sequence(self, name, start, end, duration_ms=2000.0,
                     action_frame=0):
        s = self.sequence(name)
        if s is not None:
            s.start, s.end = float(start), float(end)
            s.span = abs(s.end - s.start)
            s.duration_ms = float(duration_ms)
            s.action_frame = int(action_frame)
            return s
        s = Sequence(name, start, end, duration_ms)
        s.action_frame = action_frame
        self.sequences.append(s)
        self._sync_bvols()
        return s

    def remove_sequence(self, name):
        n = len(self.sequences)
        keep = [i for i, s in enumerate(self.sequences)
                if s.name.upper() != (name or "").upper()]
        self.sequences = [self.sequences[i] for i in keep]
        if self.bvols:
            self.bvols = [self.bvols[i] for i in keep if i < len(self.bvols)]
        self._sync_bvols()
        return n - len(self.sequences)

    def _sync_bvols(self):
        if not self.had_bvol_list:
            return
        while len(self.bvols) > len(self.sequences):
            self.bvols.pop()
        while len(self.bvols) < len(self.sequences):
            self.bvols.append(self.bvols[-1] if self.bvols else b"")

    def validate(self):
        out = []
        lo, hi = self.frame_range()
        for s in self.sequences:
            a, b = min(s.start, s.end), max(s.start, s.end)
            if self.keys and (a < lo - 1e-3 or b > hi + 1e-3):
                out.append("sequence %r covers frames %g..%g but the keys only "
                           "span %g..%g" % (s.name, a, b, lo, hi))
            if s.duration_ms <= 0:
                out.append("sequence %r has a duration of %g ms"
                           % (s.name, s.duration_ms))
        if self.had_bvol_list and len(self.bvols) != len(self.sequences):
            out.append("%d bounding volume(s) for %d sequence(s) - "
                       "sioReadBVolList rejects the template and the level "
                       "will not load"
                       % (len(self.bvols), len(self.sequences)))
        names = [s.name.upper() for s in self.sequences]
        for n in set(names):
            if names.count(n) > 1:
                out.append("two sequences are both named %r - FindSeqName "
                           "takes the first" % n)
        for i, k in enumerate(self.keys):
            for tname, tr in (("position", k.pos), ("rotation", k.rot),
                              ("scale", k.scale)):
                if len(tr.keys) == 1:
                    out.append("key %d's %s track has a single keyframe, so it "
                               "holds one value and never moves" % (i, tname))
        return out


def _u16at(d, o):
    return struct.unpack_from("<H", d, o)[0]


def _u32at(d, o):
    return struct.unpack_from("<I", d, o)[0]


def read_animation(block, start=0, end=None, name=""):
    if end is None:
        end = len(block)
    anim = ActorAnimation(name)
    base = _u32at(block, start + 2) - (end - start) if False else None

    p = start + 6
    shift = _u32at(block, start + 2) - end
    while p + 6 <= end:
        tag = block[p:p + 2]
        ce = _u32at(block, p + 2) - shift
        if ce <= p or ce > end:
            break
        if tag == T_ANIMLIST:
            _read_anim_list(block, p, ce, shift, anim)
        elif tag == T_SEQLIST:
            _read_seq_list(block, p, ce, shift, anim)
        elif tag == T_BVOLLIST:
            _read_bvol_list(block, p, ce, shift, anim)
        p = ce
    return anim


def _read_anim_list(d, s, e, shift, anim):
    count = _u32at(d, s + 6)
    p = s + 10
    n = 0
    while p + 6 <= e and n < count + 8:
        tag = d[p:p + 2]
        ce = _u32at(d, p + 2) - shift
        if ce <= p or ce > e:
            break
        if tag == T_ANIMKEY:
            anim.keys.append(_read_key(d, p, ce, shift))
            n += 1
        p = ce


def _read_key(d, s, e, shift):
    k = AnimKey()
    k.plain = True
    p = s + 10
    while p + 6 <= e:
        tag = d[p:p + 2]
        ce = _u32at(d, p + 2) - shift
        if ce <= p or ce > e:
            break
        body = d[p + 6:ce]
        if tag in (T_BASE_POS, T_BASE_ROT, T_BASE_SCL):
            k.plain = False
        if tag == T_BASE_POS and len(body) >= 12:
            k.base_pos = struct.unpack_from("<3f", body, 0)
        elif tag == T_BASE_ROT and len(body) >= 16:
            k.base_rot = struct.unpack_from("<4f", body, 0)
        elif tag == T_BASE_SCL and len(body) >= 12:
            k.base_scale = struct.unpack_from("<3f", body, 0)
        elif tag == T_TRK_POS:
            t = Track.from_payload(body)
            if t is not None:
                k.pos = t
        elif tag == T_TRK_ROT:
            t = Track.from_payload(body)
            if t is not None:
                k.rot = t
        elif tag == T_TRK_SCL:
            t = Track.from_payload(body)
            if t is not None:
                k.scale = t
        elif tag == T_TRK_4TH:
            k.extra = bytes(body)
        p = ce
    return k


def settle(anim, nodes):
    if not any(k.plain for k in anim.keys):
        return anim
    from wr_tplfile import split
    for nd in nodes:
        i = nd.get("anim_nmb")
        if i is None or not 0 <= i < len(anim.keys) or not anim.keys[i].plain or nd.get("matrix") is None:
            continue
        k = anim.keys[i]
        k.base_pos, k.base_rot, k.base_scale = [tuple(float(x) for x in v) for v in split(nd["matrix"])]
        k.plain = False
    return anim


def _read_seq_list(d, s, e, shift, anim):
    count = _u32at(d, s + 6)
    p = s + 10
    n = 0
    while p + 6 <= e and n < count + 8:
        tag = d[p:p + 2]
        ce = _u32at(d, p + 2) - shift
        if ce <= p or ce > e:
            break
        if tag == T_SEQ:
            body = d[p + 6:ce]
            z = body.find(b"\x00")
            if z != -1 and len(body) >= z + 1 + 20:
                nm = body[:z].decode("latin1", "ignore")
                st, en, dur = struct.unpack_from("<3f", body, z + 1)
                flg, act = struct.unpack_from("<2I", body, z + 13)
                sq = Sequence(nm, st, en, dur, flags=flg, has_trailer=False)
                sq.events[0] = act
                anim.sequences.append(sq)
                n += 1
        elif tag == T_SEQ_F3 and anim.sequences:
            anim.sequences[-1].f3 = _u32at(d, p + 6)
            anim.sequences[-1].has_trailer = True
        elif tag == T_SEQ_SPAN and anim.sequences:
            anim.sequences[-1].span = struct.unpack_from("<f", d, p + 6)[0]
        elif tag == T_SEQ_EVT and anim.sequences and ce - p - 6 >= 40:
            anim.sequences[-1].events = list(struct.unpack_from("<10I", d, p + 6))
        p = ce
    return anim


def _read_bvol_list(d, s, e, shift, anim):
    anim.had_bvol_list = True
    p = s + 10
    while p + 6 <= e:
        tag = d[p:p + 2]
        ce = _u32at(d, p + 2) - shift
        if ce <= p or ce > e:
            break
        if tag == T_BVOL:
            anim.bvols.append(bytes(d[p + 6:ce]))
        p = ce
    return anim


def build_anim_list(anim, W):
    al = W.Chunk(T_ANIMLIST, _u32(len(anim.keys)))
    for k in anim.keys:
        al.add(build_key(k, W), W.Chunk(T_END))
    return al


def build_key(k, W):
    c = W.Chunk(T_ANIMKEY, _u32(0))
    if not k.plain:
        c.add(W.Chunk(T_BASE_POS, b"".join(_f32(v) for v in k.base_pos)))
    if k.pos.keys:
        c.add(W.Chunk(T_TRK_POS, k.pos.to_payload()))
    if not k.plain:
        c.add(W.Chunk(T_BASE_ROT, b"".join(_f32(v) for v in k.base_rot)))
    if k.rot.keys:
        c.add(W.Chunk(T_TRK_ROT, k.rot.to_payload()))
    if not k.plain:
        c.add(W.Chunk(T_BASE_SCL, b"".join(_f32(v) for v in k.base_scale)))
    if k.scale.keys:
        c.add(W.Chunk(T_TRK_SCL, k.scale.to_payload()))
    if k.extra:
        c.add(W.Chunk(T_TRK_4TH, k.extra))
    return c


def build_seq_list(anim, W):
    sl = W.Chunk(T_SEQLIST, _u32(len(anim.sequences)))
    for sq in anim.sequences:
        sl.add(W.Chunk(T_SEQ, sq.payload()))
        tr = sq.trailer_payloads()
        if tr is not None:
            sl.add(W.Chunk(T_SEQ_F3, tr[0]),
                   W.Chunk(T_SEQ_SPAN, tr[1]),
                   W.Chunk(T_SEQ_EVT, tr[2]))
    return sl


def swept_bounds_for(anim, lo, hi, pad=1.06):
    if lo is None or hi is None:
        return None
    L = list(lo)
    H = list(hi)
    for k in anim.keys:
        pts = [v for _f, v in k.pos.keys] or [k.base_pos]
        for p in pts:
            for i in range(3):
                L[i] = min(L[i], lo[i] + p[i])
                H[i] = max(H[i], hi[i] + p[i])
    c = [(L[i] + H[i]) * 0.5 for i in range(3)]
    e = [max(1e-3, (H[i] - L[i]) * 0.5 * pad) for i in range(3)]
    return (tuple(c[i] - e[i] for i in range(3)),
            tuple(c[i] + e[i] for i in range(3)))


def set_bvols_from_bounds(anim, bounds, W=None):
    if not bounds:
        return 0
    try:
        import wr_tplanim as TA
    except Exception:
        return 0
    pay = TA.bvol_payload(bounds)
    anim.had_bvol_list = True
    anim.bvols = [pay for _ in anim.sequences]
    return len(anim.bvols)


def build_bvol_list(anim, W):
    if not anim.had_bvol_list:
        return None
    anim._sync_bvols()
    bl = W.Chunk(T_BVOLLIST, _u32(len(anim.bvols)))
    for b in anim.bvols:
        bl.add(W.Chunk(T_BVOL, b))
    return bl


def quat_to_matrix3(q):
    w, x, y, z = q
    return (
        (1 - 2 * (y * y + z * z), 2 * (x * y + w * z),     2 * (x * z - w * y)),
        (2 * (x * y - w * z),     1 - 2 * (x * x + z * z), 2 * (y * z + w * x)),
        (2 * (x * z + w * y),     2 * (y * z - w * x),     1 - 2 * (x * x + y * y)),
    )


def sample_matrix(key, frame):
    p, q, s = key.sample(frame)
    r = quat_to_matrix3(q)
    sx, sy, sz = (s if isinstance(s, (tuple, list)) else (s, s, s))
    return [r[0][0] * sx, r[0][1] * sx, r[0][2] * sx, 0.0,
            r[1][0] * sy, r[1][1] * sy, r[1][2] * sy, 0.0,
            r[2][0] * sz, r[2][1] * sz, r[2][2] * sz, 0.0,
            p[0], p[1], p[2], 1.0]


def linear_move(offset, frames=60, start=0):
    t = Track(CH_VEC3)
    n = max(1, int(frames))
    for i in range(n + 1):
        f = i / float(n)
        t.set_key(start + i, (offset[0] * f, offset[1] * f, offset[2] * f))
    return t


def linear_rotate(axis, degrees, frames=60, start=0):
    t = Track(CH_QUAT)
    n = max(1, int(frames))
    for i in range(n + 1):
        t.set_key(start + i, quat_axis_angle(axis, degrees * i / float(n)))
    return t


def hold(value, frames=1, start=0, channel=CH_VEC3):
    t = Track(channel)
    for i in range(int(frames) + 1):
        t.set_key(start + i, value)
    return t


def resample(track, step=1.0):
    if len(track.keys) < 2:
        return Track(track.channel_type, list(track.keys))
    f0 = track.keys[0][0]
    f1 = track.keys[-1][0]
    out = Track(track.channel_type)
    f = f0
    while f <= f1 + 1e-6:
        out.set_key(f, track.sample(f))
        f += step
    return out


T_TPL = b"\xE4\x02"


_BLOCKS_MEMO = [None, ()]


def template_blocks(src_data):
    if type(src_data) is not bytes:
        return _template_blocks(src_data)
    if _BLOCKS_MEMO[0] is not src_data:
        _BLOCKS_MEMO[:] = [src_data, tuple(_template_blocks(src_data))]
    return list(_BLOCKS_MEMO[1])


def _template_blocks(src_data):
    out = []
    i, n = 0, len(src_data)
    while True:
        e4 = src_data.find(T_TPL, i)
        if e4 == -1:
            break
        i = e4 + 2
        if src_data[e4 + 6:e4 + 8] != b"\xE5\x02":
            continue
        if src_data[e4 + 12:e4 + 16] != b"LPTA":
            continue
        end = _u32at(src_data, e4 + 2)
        if end <= e4 or end > n:
            continue
        z = src_data.find(b"\x00", e4 + 16)
        name = src_data[e4 + 16:z].decode("latin1", "ignore") if z != -1 else ""
        z2 = src_data.find(b"\x00", z + 1) if z != -1 else -1
        cls = src_data[z + 1:z2].decode("latin1", "ignore") if z2 != -1 else ""
        out.append((name, cls, e4, end))
        i = max(i, end)
    return out


def animations_in(src_data):
    out = {}
    for name, _cls, s, e in template_blocks(src_data):
        out[name] = read_animation(src_data, s, e, name)
    return out


T_NODE = b"\xF0\x00"
T_NODE_NAME = b"\xF4\x00"
T_NODE_ANIM = b"\xFA\x00"
T_NODE_VERTS = b"\xF1\x00"

NO_ANIM = 0xFFFFFFFF


def node_bindings(src_data, name):
    out = []
    for nm, _cls, s, e in template_blocks(src_data):
        if nm != name:
            continue
        try:
            import wrtpl
            nodes = wrtpl.parse_actor_nodes(src_data, s, e)
        except Exception:
            return out
        for nd in nodes:
            out.append((nd["name"], node_anim_index(src_data, nd),
                        nd.get("vert_count", 0)))
        break
    return out


def node_anim_index(src_data, nd):
    n = len(src_data)
    p = nd["off"] + 6
    end = nd["end"]
    guard = 0
    while p + 6 <= end and p + 6 <= n and guard < 4096:
        guard += 1
        tag = src_data[p:p + 2]
        ce = _u32at(src_data, p + 2)
        if not ce or ce < p + 6 or ce > end:
            break
        if tag == T_NODE_ANIM and ce - p - 6 >= 4:
            v = struct.unpack_from("<I", src_data, p + 6)[0]
            return None if v == NO_ANIM else v
        if tag == T_NODE:
            break
        p = ce
    return None


def set_node_binding(tree, node_name, key_index):
    want = NO_ANIM if key_index is None else int(key_index)

    def node_name_of(ch):
        for g in ch.kids:
            if g.tag == T_NODE_NAME:
                z = g.payload.find(b"\x00")
                raw = g.payload[:z] if z >= 0 else g.payload
                return raw.decode("latin1", "ignore").strip()
        return ""

    found = []

    def walk(ch, depth):
        for kid in ch.kids:
            if kid.tag == T_NODE:
                if node_name_of(kid) == node_name:
                    found.append((kid, depth))
                walk(kid, depth + 1)
            else:
                walk(kid, depth)

    walk(tree, 0)
    if not found:
        return False

    def has_geo(n):
        return any(g.tag == b"\xF1\x00" for g in n.kids)

    def set_fa(n, v):
        for g in n.kids:
            if g.tag == T_NODE_ANIM:
                g.payload = struct.pack("<I", v)
                return
        n.kids.append(_new_fa(n, v))

    targets = [n for n, _d in found]
    if len(found) > 1 and want != NO_ANIM:
        geo = [n for n, _d in found if has_geo(n)]
        if geo and len(geo) < len(found):
            targets = geo
    for n, _d in found:
        if n in targets:
            set_fa(n, want)
        elif want != NO_ANIM:
            set_fa(n, NO_ANIM)
    return True


def _new_fa(node_chunk, value):
    cls = type(node_chunk)
    ch = cls(T_NODE_ANIM)
    ch.payload = struct.pack("<I", value)
    return ch


def replace_animation(tree, anim, W):
    new_al = build_anim_list(anim, W)
    new_sl = build_seq_list(anim, W)
    new_bl = build_bvol_list(anim, W)

    kids, seen = [], set()
    src = list(tree.kids)
    for i, k in enumerate(src):
        if k.tag == T_ANIMLIST:
            kids.append(new_al); seen.add(T_ANIMLIST)
        elif k.tag == T_SEQLIST:
            kids.append(new_sl); seen.add(T_SEQLIST)
            if i + 1 >= len(src) or src[i + 1].tag != T_END:
                kids.append(W.Chunk(T_END))
        elif k.tag == T_BVOLLIST:
            if new_bl is not None:
                kids.append(new_bl)
            seen.add(T_BVOLLIST)
        else:
            kids.append(k)

    def _insert_after(seq, tags, chunk):
        for i in range(len(seq) - 1, -1, -1):
            if seq[i].tag in tags:
                seq.insert(i + 1, chunk)
                return
        seq.insert(0, chunk)

    if T_ANIMLIST not in seen and anim.keys:
        _insert_after(kids, (b"\xEE\x02", b"\x01\x00", b"\xF0\x00", b"\xE5\x02"),
                      new_al)
    if T_SEQLIST not in seen and anim.sequences:
        _insert_after(kids, (T_ANIMLIST, b"\xEE\x02", b"\x01\x00",
                             b"\xF0\x00", b"\xE5\x02"), new_sl)
        i = kids.index(new_sl)
        if i + 1 >= len(kids) or kids[i + 1].tag != T_END:
            kids.insert(i + 1, W.Chunk(T_END))
    if T_BVOLLIST not in seen and new_bl is not None:
        i = next((j for j in range(len(kids) - 1, -1, -1) if kids[j].tag == T_SEQLIST), None)
        if i is not None:
            kids.insert(i + 2 if i + 1 < len(kids) and kids[i + 1].tag == T_END else i + 1, new_bl)
        else:
            _insert_after(kids, (T_ANIMLIST,), new_bl)

    out = W.Chunk(tree.tag, tree.payload)
    out.kids = kids
    try:
        import wr_tplanim as _TA
        _TA.fix_node_ids(out)
    except Exception:
        pass
    return out


def patch_template(src_data, name, anim, W, AL, bindings=None):
    for nm, _cls, s, e in template_blocks(src_data):
        if nm != name:
            continue
        node, _ = AL._parse_chunk(src_data, s, e)
        if node is None:
            return None
        tree = replace_animation(AL._to_chunk(node), anim, W)
        for nd_name, idx in (bindings or {}).items():
            set_node_binding(tree, nd_name, idx)
        return tree
    return None
