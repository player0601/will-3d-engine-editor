import json
import math
import struct

import wr_ease as EZ
import wr_keyframe as KF
import wr_cinema as CN

MODES = EZ.MODES

TAG_FOV_SPL = b"\xAF\x03"
TAG_ROLL_SPL = b"\xB0\x03"


def _as_tuple(v, n):
    if n == 1:
        return (float(v[0]) if isinstance(v, (tuple, list)) else float(v),)
    return tuple(float(c) for c in v[:n])


class CineTrack(KF.Track):

    __slots__ = ("rig",)

    def __init__(self, channel_type, rig):
        KF.Track.__init__(self, channel_type)
        self.rig = rig

    def sample(self, frame):
        v = self.rig.interp(self, frame)
        if v is None:
            return None
        return v[0] if self.comps == 1 else v

    def sample_curve(self, f0, f1, n=160):
        return EZ.curve(self, lambda f: self.rig.interp(self, f), f0, f1, n)


class CineRig(EZ.KeyModes):

    def __init__(self):
        self.eye = CineTrack(KF.CH_VEC3, self)
        self.target = CineTrack(KF.CH_VEC3, self)
        self.fov = CineTrack(KF.CH_SCALAR, self)
        self.roll = CineTrack(KF.CH_SCALAR, self)
        self.mode = "flowing"
        self.key_modes = {}
        self.shakes = []
        self.cuts = []
        self.matrix = None
        self.music = None
        self.base_fov = CN.DEFAULT_FOV

    def tracks(self):
        return [("camera", self.eye, 3), ("look at", self.target, 3),
                ("fov", self.fov, 1), ("roll", self.roll, 1)]

    def frame_range(self):
        fs = []
        for _l, tr, _n in self.tracks():
            fs += tr.frames()
        return (min(fs), max(fs)) if fs else (0.0, 0.0)

    def _run(self, keys, frame):
        cuts = sorted(self.cuts)
        lo, hi = -1e30, 1e30
        for c in cuts:
            if c <= frame:
                lo = c
            elif c > frame:
                hi = c
                break
        return [k for k in keys if lo <= k[0] < hi]

    def interp(self, track, frame):
        n = track.comps
        keys = self._run(track.keys, frame)
        if not keys:
            keys = track.keys
            if not keys:
                return None
            before = [k for k in keys if k[0] <= frame]
            k = before[-1] if before else keys[0]
            return _as_tuple(k[1], n)
        return EZ.run(keys, frame, n, self.mode_at)

    def sample(self, frame):
        e = self.interp(self.eye, frame)
        t = self.interp(self.target, frame)
        f = self.interp(self.fov, frame)
        r = self.interp(self.roll, frame)
        if e is None:
            return None
        if t is None:
            t = (e[0], e[1], e[2] - 1.0)
        e, t = self._shaken(frame, e, t)
        return e, t, (f[0] if f else self.base_fov), (r[0] if r else 0.0)

    def _shaken(self, frame, e, t):
        for a, b, amount, speed in self.shakes:
            if not a <= frame <= b:
                continue
            k = amount * min(1.0, (frame - a) / 4.0 + 0.25, (b - frame) / 4.0)
            w = frame * speed * 0.5
            off = (k * (math.sin(w * 2.3) + 0.5 * math.sin(w * 5.1 + 1.0)) / 1.5,
                   k * (math.sin(w * 2.9 + 2.0) + 0.5 * math.sin(w * 6.3)) / 1.5,
                   k * (math.sin(w * 2.6 + 4.0) + 0.5 * math.sin(w * 4.7 + 3.0)) / 1.5)
            e = tuple(e[i] + off[i] for i in range(3))
            t = tuple(t[i] + off[(i + 1) % 3] * 0.6 for i in range(3))
        return e, t

    def key_camera(self, frame, eye=None, target=None, fov=None, roll=None):
        if eye is not None:
            self.eye.set_key(frame, tuple(float(c) for c in eye))
        if target is not None:
            self.target.set_key(frame, tuple(float(c) for c in target))
        if fov is not None:
            self.fov.set_key(frame, float(fov))
        if roll is not None:
            self.roll.set_key(frame, float(roll))

    def remove_keys_at(self, frame, tol=0.5):
        n = 0
        for _l, tr, _c in self.tracks():
            n += tr.remove_key(frame, tol)
        return n

    def key_frames(self):
        fs = set()
        for _l, tr, _c in self.tracks():
            fs.update(round(f, 3) for f in tr.frames())
        return sorted(fs)

    def bake(self, lo=None, hi=None):
        if lo is None or hi is None:
            lo, hi = self.frame_range()
        lo, hi = int(math.floor(lo)), int(math.ceil(hi))
        eye, tgt, fov, roll = [], [], [], []
        for f in range(lo, hi + 1):
            s = self.sample(float(f))
            if s is None:
                continue
            e, t, fv, r = s
            eye.append((float(f), e))
            tgt.append((float(f), t))
            fov.append((float(f), fv))
            roll.append((float(f), r))
        return eye, tgt, fov, roll

    def to_path(self):
        eye, tgt, _fov, _roll = self.bake()
        p = CN.CameraPath()
        p.eye, p.target = eye, tgt
        p.fov = self.fov.keys[0][1] if self.fov.keys else self.base_fov
        if self.matrix:
            p.matrix = list(self.matrix)
        return p

    def to_chunk(self, W=None):
        if W is None:
            import obj_to_lg as W
        eye, tgt, fov, roll = self.bake()
        m = list(self.matrix or [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0])
        base = fov[0][1] if fov else self.base_fov
        ch = W.Chunk(CN.TAG_CAMERA)
        ch.add(W.Chunk(CN.TAG_CAM_MATRIX, struct.pack("<16f", *m[:16])))
        ch.add(W.Chunk(CN.TAG_CAM_FOV, struct.pack("<f", float(base))))
        if any(abs(v - base) > 1e-4 for _f, v in fov):
            ch.add(W.Chunk(TAG_FOV_SPL, _scalar_payload(fov)))
        if any(abs(v) > 1e-4 for _f, v in roll):
            ch.add(W.Chunk(TAG_ROLL_SPL, _scalar_payload(roll)))
        ch.add(W.Chunk(CN.TAG_CAM_EYE, CN._track_payload(eye)))
        ch.add(W.Chunk(CN.TAG_CAM_TARGET, CN._track_payload(tgt)))
        ch.add(W.Chunk(b"\x01\x00"))
        return ch

    def import_path(self, path, step=10, fov_keys=None):
        self.__init__()
        if path is None:
            return 0
        self.matrix = list(path.matrix) if path.matrix else None
        self.base_fov = float(path.fov or CN.DEFAULT_FOV)
        step = max(1, int(step))
        for tr, keys in ((self.eye, path.eye), (self.target, path.target)):
            if not keys:
                continue
            last = len(keys) - 1
            for i, (f, v) in enumerate(keys):
                jump = 0 < i < last and _jump(keys, i)
                if i % step == 0 or i == last or jump:
                    tr.set_key(f, tuple(v))
        for f in _detect_cuts(path.eye):
            if f not in self.cuts:
                self.cuts.append(f)
                for tr, keys in ((self.eye, path.eye), (self.target, path.target)):
                    for kf, v in keys:
                        if abs(kf - f) < 1e-6 or abs(kf - (f - 1)) < 1e-6:
                            tr.set_key(kf, tuple(v))
        self.cuts.sort()
        lo, hi = path.frame_range()
        self.fov.set_key(lo, self.base_fov)
        for f, v in (fov_keys or [])[::step]:
            self.fov.set_key(f, float(v))
        return len(self.eye.keys)

    def to_json(self):
        def tr(t):
            return [[f, list(v) if isinstance(v, (tuple, list)) else v] for f, v in t.keys]
        return json.dumps(dict(version=1, mode=self.mode, key_modes=self.modes_list(), shakes=self.shakes, cuts=self.cuts, matrix=self.matrix,
                               base_fov=self.base_fov, music=self.music, eye=tr(self.eye), target=tr(self.target),
                               fov=tr(self.fov), roll=tr(self.roll)), indent=1)

    def from_json(self, text):
        d = json.loads(text)
        self.__init__()
        self.mode = EZ.clean(d.get("mode"))
        self.load_modes(d.get("key_modes"))
        self.shakes = [tuple(float(c) for c in s[:4]) for s in d.get("shakes", [])]
        self.cuts = [float(c) for c in d.get("cuts", [])]
        self.matrix = d.get("matrix")
        self.music = d.get("music")
        self.base_fov = float(d.get("base_fov", CN.DEFAULT_FOV))
        for name in ("eye", "target"):
            t = getattr(self, name)
            for f, v in d.get(name, []):
                t.set_key(f, tuple(v))
        for name in ("fov", "roll"):
            t = getattr(self, name)
            for f, v in d.get(name, []):
                t.set_key(f, float(v[0] if isinstance(v, list) else v))
        return self


def _scalar_payload(keys):
    out = [struct.pack("<II", 0, len(keys))]
    for f, v in keys:
        out.append(struct.pack("<ff", float(f), float(v)))
    return b"".join(out)


def _dist(a, b):
    return math.sqrt(sum((a[k] - b[k]) ** 2 for k in range(3)))


def _jump(keys, i):
    d0 = _dist(keys[i - 1][1], keys[i][1])
    d1 = _dist(keys[i][1], keys[i + 1][1])
    return d1 > 8.0 * max(d0, 0.05) and d1 > 2.0


def _detect_cuts(keys):
    out = []
    for i in range(1, len(keys) - 1):
        if _jump(keys, i):
            out.append(float(keys[i + 1][0]))
    return out


def read_fov_spline(data):
    found = CN.find_camera_chunk(data)
    if not found:
        return []
    s, e = found
    for tag, ps, ce in CN._chunk_children(data, s + 6, e):
        if tag == TAG_FOV_SPL:
            typ, n = struct.unpack_from("<II", data, ps)
            if typ != 0:
                return []
            return [struct.unpack_from("<ff", data, ps + 8 + i * 8) for i in range(n)]
    return []
