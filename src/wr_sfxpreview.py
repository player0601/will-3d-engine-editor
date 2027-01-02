
import math


def curve(points, x):
    if not points:
        return 1.0
    if x <= points[0][0]:
        return points[0][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1:
            if x1 - x0 <= 1e-9:
                return y1
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return points[-1][1]


class Spec(object):

    _DEFAULTS = dict(
        name="", source="", texture="", rate=0.0, rate_curve=None,
        life=1.0, life_spread=0.0, pool=0,
        size=5.0, size_spread=0.0, size_curve=None, aspect=1.0,
        color=(1.0, 1.0, 1.0), color_curve=None, alpha=127.0, alpha_curve=None,
        additive=False, rotate=False, angle=0.0, angle_spread=0.0,
        spin=0.0, spin_spread=0.0, texscale=(1.0, 0.0, 1.0, 0.0),
        flip=None, speed=0.0, speed_spread=0.0, cone=0.0,
        tspeed=0.0, tspeed_spread=0.0, tspeed_curve=None,
        inherit=0.0, inherit_spread=0.0,
        radius=0.0, radius_spread=0.0, drag=0.0, gravity=(0.0, 0.0, 0.0),
        normal=False, vertex_pick=False, streak=False, squash=None,
        invisible=False, child=None, anim=None, fallback=(1.0, 1.0, 1.0))

    def __init__(self, **kw):
        for k, v in self._DEFAULTS.items():
            setattr(self, k, kw.pop(k, v))
        if kw:
            raise TypeError("unknown emitter field(s): %s" % sorted(kw))
        if not self.pool:
            self.pool = max(3, int(self.rate * max(self.life, 1e-3)))

    def copy(self, **kw):
        d = dict((k, getattr(self, k)) for k in self._DEFAULTS)
        d.update(kw)
        return Spec(**d)

    def max_life(self):
        return self.life + abs(self.life_spread)


def portal_flame():
    return Spec(
        name="portal_flame", source="wrsfxPORTAL_FLAME @00475750",
        texture="sfx_flame", rate=1000.0, life=0.65, life_spread=0.35,
        pool=1000, size=0.7, size_curve=[(0.0, 0.0), (0.35, 0.7), (1.0, 0.0)],
        color=(0x7f / 255.0,) * 3,
        alpha_curve=[(0.0, 61.2), (0.1, 198.135), (1.0, 0.0)],
        additive=True, rotate=True, angle=0.0, angle_spread=180.0,
        spin=0.0, spin_spread=150.0, gravity=(0.0, 7.0, 0.0),
        speed=0.0, speed_spread=1.0, tspeed=0.0, tspeed_spread=1.0,
        normal=True, fallback=(1.0, 0.55, 0.12))


def portal_sparks():
    return Spec(
        name="portal_sparks", source="wrsfxPORTAL_SPARKS @00475920",
        texture="sfx_mcg_glow", rate=200.0, life=0.6, life_spread=0.2,
        pool=160, size=0.2, color=(1.0, 1.0, 1.0),
        alpha_curve=[(0.0, 127.5), (0.435, 255.0), (1.0, 0.0)],
        rotate=True, angle=0.0, angle_spread=180.0,
        gravity=(0.0, 7.0, 0.0), speed=0.0, speed_spread=1.0, normal=True,
        fallback=(1.0, 0.92, 0.55))


def perseus_lightning():
    return Spec(
        name="perseus_lightning", source="wrsfxPERSEUS_LIGHTNING @00473A90",
        texture="sfx_statue_lightning", rate=30.0,
        rate_curve=[(0.0, 0.0), (0.041666668, 21.497496), (0.625, 30.0),
                    (1.4583334, 0.0)],
        life=0.6, life_spread=0.3, pool=27,
        size=2.5, size_curve=[(0.0, 2.5), (1.0, 0.785)], aspect=0.25,
        color=(1.0, 1.0, 1.0),
        alpha_curve=[(0.935, 255.0), (1.0, 0.0)],
        rotate=True, angle=0.0, angle_spread=360.0, spin=480.0,
        speed=1.0, tspeed=2.0,
        tspeed_curve=[(0.083333336, 2.0), (1.6666666, 0.0)],
        normal=True, additive=False, fallback=(0.55, 0.62, 1.0))


def water_stream(s=1.0):
    return Spec(
        name="water_stream", source="wrsfxWATER_STREAM @0047AEF0",
        texture="sfx_water_2", rate=100.0, life=1.1, life_spread=0.1,
        pool=130, size=s, size_spread=0.1 * s,
        color=(1.0, 1.0, 1.0),
        alpha_curve=[(0.0, 0.0), (0.145, 33.66), (1.0, 191.76)],
        rotate=True, texscale=(0.25, 0.0, 1.0, 0.0),
        radius=0.05, cone=0.0, speed=3.0 * s, speed_spread=0.8 * s,
        gravity=(0.0, -10.0, 0.0), streak=True, fallback=(0.7, 0.8, 0.9))


def water_cloud_1(s=1.0):
    return Spec(
        name="water_cloud_1", source="wrsfxWATER_STREAM_CLOUD_1 @0047AD20",
        texture="sfx_water_2", rate=50.0, life=1.5, life_spread=0.5,
        pool=100, size=1.5 * s,
        size_curve=[(0.0, 0.756 * s), (1.0, 1.5 * s)],
        color=(1.0, 1.0, 1.0),
        alpha_curve=[(0.0, 0.0), (0.095, 97.41), (1.0, 0.0)],
        rotate=True, angle=0.0, angle_spread=180.0, spin=0.0,
        spin_spread=180.0, speed=0.0, tspeed=1.5 * s, tspeed_spread=0.1 * s,
        normal=True, fallback=(0.8, 0.85, 0.9))


def water_cloud_2(s=1.0):
    return Spec(
        name="water_cloud_2", source="wrsfxWATER_STREAM_CLOUD_2 @0047ABC0",
        texture="sfx_water_1", rate=50.0, life=0.8, life_spread=0.2,
        pool=50, size=0.7 * s, size_spread=0.3 * s, color=(1.0, 1.0, 1.0),
        alpha_curve=[(0.0, 187.68), (1.0, 0.0)],
        rotate=True, angle=180.0, speed=0.5 * s, speed_spread=0.25 * s,
        tspeed=0.5 * s, tspeed_spread=0.25 * s, normal=True,
        fallback=(0.8, 0.85, 0.9))


def fountain(s=1.0, env=(1.0, 1.0, 1.0)):
    top_c = Spec(
        name="fountain_top_c", source="wrsfxFOUNTAIN_TOP_EMITTER_C @0046A700",
        texture="sfx_fountain_part", rate=10.0, life=0.8, pool=400,
        size=0.2 * s,
        size_curve=[(0.0, 0.1 * s), (0.5, 0.05 * s), (1.0, 0.0)],
        aspect=10.0, color=env, alpha_curve=[(0.0, 51.0), (1.0, 0.0)],
        inherit=2.0, cone=180.0, speed=0.2 * s,
        gravity=(0.0, -20.0 * s, 0.0), fallback=(0.8, 0.85, 0.9))
    top = Spec(
        name="fountain_top", source="wrsfxFOUNTAIN_TOP_EMITTER (in 0046AE90)",
        rate=100.0, life=0.5, speed=2.0 * s, speed_spread=2.0 * s,
        tspeed=0.18 * s, tspeed_spread=0.18 * s, normal=True,
        invisible=True, child=top_c)
    med_c = Spec(
        name="fountain_med_c", source="wrsfxFOUNTAIN_MED_EMITTER_C @0046A8C0",
        texture="sfx_fountain_part", rate=5.0, life=0.3, pool=400,
        size=0.5 * s, size_curve=[(0.0, 1.0325 * s), (1.0, 2.5 * s)],
        color=env, alpha_curve=[(0.0, 0.0), (0.14, 61.2), (1.0, 0.0)],
        inherit=0.2, rotate=True, angle=180.0, cone=180.0, speed=s,
        gravity=(0.0, -20.0, 0.0), squash=(0.025, 1.0, 0.025),
        fallback=(0.8, 0.85, 0.9))
    med = Spec(
        name="fountain_med", source="wrsfxFOUNTAIN_MED_EMITTER (in 0046AE90)",
        rate=200.0, life=0.3, speed=0.5 * s, gravity=(0.0, -20.0 * s, 0.0),
        normal=True, invisible=True, child=med_c)
    bot_c = med_c.copy(name="fountain_bot_c",
                       source="wrsfxFOUNTAIN_BOT_EMITTER_C @0046AAD0",
                       rate=10.0, pool=1200, size=2.5 * s,
                       squash=(0.04, 1.0, 0.04))
    bot = med.copy(name="fountain_bot",
                   source="wrsfxFOUNTAIN_BOT_EMITTER (in 0046AE90)",
                   rate=400.0, child=bot_c)
    drops = Spec(
        name="fountain_drops", source="wrsfxFOUNTAIN_DROPS_EMITTER @0046ACC0",
        texture="sfx_fountain_drop", rate=30.0, life=1.0,
        size=1.5 * s, size_curve=[(0.0, 0.0), (1.0, 1.5 * s)],
        color=(1.0, 1.0, 1.0),
        alpha_curve=[(0.0, 0.0), (0.12, 92.82), (1.0, 0.0)],
        tspeed=0.2 * s, tspeed_spread=0.1 * s, normal=True,
        squash=(1.0, 0.1, 1.0), fallback=(0.8, 0.85, 0.9))
    return {"&h_&nc_AreaTop": top, "&h_&nc_AreaMed": med,
            "&h_&nc_AreaBot": bot, "&h_&nc_AreaDrops": drops}


def altar_lightning_1():
    return Spec(
        name="altar_lightning_1", source="wrsfxALTAR_LIGHTNING_1 @0045C1D0",
        texture="sfx_altar_part", rate=40.0, life=1.75, life_spread=0.25,
        size=2.0, size_curve=[(0.0, 2.0), (1.0, 0.0)],
        color=(1.0, 1.0, 1.0), alpha_curve=[(0.0, 0.0), (0.07, 255.0)],
        gravity=(0.0, -3.0, 0.0), speed=12.0, speed_spread=4.0,
        tspeed=0.3, tspeed_spread=0.1, normal=True, rotate=True,
        angle=0.0, angle_spread=360.0, spin=0.0, spin_spread=480.0,
        fallback=(0.6, 0.8, 1.0))


def altar_lightning_2():
    return Spec(
        name="altar_lightning_2", source="wrsfxALTAR_LIGHTNING_2 @0045C080",
        texture="sfx_altar_part", rate=100.0, life=0.35, life_spread=0.15,
        size=1.5, size_curve=[(0.0, 0.0), (1.0, 1.5)],
        color=(1.0, 1.0, 1.0), alpha=127.0,
        gravity=(0.0, -3.0, 0.0), speed=-0.8, tspeed=4.0, normal=True,
        rotate=True, angle=0.0, angle_spread=360.0, spin=0.0,
        spin_spread=480.0, fallback=(0.6, 0.8, 1.0))


TRADING_ALTAR_SCALE = 1.0


def trading_altar(s=None):
    s = TRADING_ALTAR_SCALE if s is None else s
    return Spec(
        name="trading_altar", source="wrsfxTRADING_ALTAR_EMITTER @0047F300",
        texture="sfx_trading_altar_part", rate=50.0, life=0.65,
        life_spread=0.35, size=5.0 * s,
        size_curve=[(0.0, 0.0), (1.0, 5.0 * s)], color=(1.0, 1.0, 1.0),
        alpha_curve=[(0.0, 0.0), (1.0, 255.0)], additive=True,
        speed=0.2 * s, speed_spread=0.1 * s, normal=True,
        squash=(0.1, 1.0, 0.1), fallback=(1.0, 0.85, 0.4))


def waterfall_foam(s=1.0):
    return Spec(
        name="waterfall_foam", source="wrsfxWATERFALL_FOAM @0047B520",
        texture="sfx_wfall_part", rate=10.0, life=1.6, size=7.5 * s,
        size_curve=[(0.0, 0.0), (0.5, 11.25 * s)], color=(1.0, 1.0, 1.0),
        alpha_curve=[(0.0, 0.0), (0.215, 31.212), (1.0, 0.0)],
        additive=True, rotate=True, angle=180.5, angle_spread=179.5,
        speed=10.0 * s, speed_spread=0.5 * s, tspeed=3.0 * s,
        tspeed_spread=0.15 * s, gravity=(0.0, -40.0 * s, 0.0), normal=True,
        fallback=(0.85, 0.9, 1.0))


def geyser_idle(s=1.0):
    return Spec(
        name="geyser_idle", source="wrsobGEYSER_SMOKE_IDLE @0047CD80",
        texture="sfx_geyser_smoke", rate=40.0,
        rate_curve=[(0.0, 0.0), (0.1, 40.0)], life=1.0, size=0.5 * s,
        size_curve=[(0.0, 0.5 * s), (1.0, 0.2 * s)], color=(1.0, 1.0, 1.0),
        alpha_curve=[(0.0, 0.0), (0.23, 127.5), (1.0, 0.0)],
        rotate=True, angle=180.5, angle_spread=179.5, spin=0.0,
        spin_spread=60.0, cone=18.0, speed=2.0 * s, speed_spread=0.25 * s,
        fallback=(0.9, 0.9, 0.9))


def geyser_burst(s=1.0):
    return Spec(
        name="geyser_burst", source="wrsobGEYSER_SMOKE_EXPLODE @0047CF80",
        texture="sfx_geyser_smoke", rate=100.0, pool=17,
        rate_curve=[(0.1666667, 0.0), (0.2, 100.0), (0.6, 100.0),
                    (0.6666667, 0.0)],
        life=0.5, life_spread=0.2, size=0.8 * s,
        size_curve=[(0.0, 0.4 * s), (1.0, 0.8 * s)], color=(1.0, 1.0, 1.0),
        alpha_curve=[(0.0, 0.0), (0.5, 127.5), (1.0, 0.0)],
        rotate=True, angle=180.5, angle_spread=179.5, spin_spread=120.0,
        cone=180.0, radius=0.3 * s, speed=s, speed_spread=0.5 * s,
        inherit=0.5, drag=0.5, fallback=(0.9, 0.9, 0.9))


def geyser_glow(s=1.0):
    return Spec(
        name="geyser_glow", source="wrsobGEYSER_GLOW_EXPLODE @0047D1C0",
        texture="sfx_geyser_glow", rate=200.0,
        rate_curve=[(0.0, 0.0), (0.0666667, 200.0), (0.5333334, 200.0),
                    (0.6333333, 0.0)],
        life=0.25, life_spread=0.15, size=4.0 * s,
        size_curve=[(0.0, 0.0), (1.0, 4.0 * s)], color=(1.0, 1.0, 1.0),
        alpha_curve=[(0.0, 255.0), (1.0, 0.0)], normal=True,
        squash=(0.125, 1.0, 0.125), fallback=(0.9, 0.95, 1.0))


GEYSER_IDLE_SECONDS = 5.0
GEYSER_ERUPT_SECONDS = 0.6666667


def item_sparks(p=1.0):
    q = max(p, 0.5)
    return Spec(
        name="item_sparks", source="wrITEM_SPARKS @0049B940",
        texture="sfx_item_spark", rate=50.0, life=0.4, life_spread=0.1,
        size=0.4 * q, size_curve=[(0.0, 0.0), (0.5, 0.4 * q), (1.0, 0.0)],
        color=(1.0, 1.0, 1.0), alpha=255.0, additive=True, rotate=True,
        angle=180.5, angle_spread=179.5, spin_spread=90.0, cone=180.0,
        radius=1.5 * p, radius_spread=p, speed=0.2 * p, speed_spread=0.1 * p,
        fallback=(1.0, 0.92, 0.55))


def mirror_glow(s=0.14):
    return Spec(
        name="mirror_glow", source="wrsfxMIRRORS_EMITTER @0047C300",
        texture="sfx_mirror_part", rate=30.0,
        rate_curve=[(0.0, 0.0), (0.0333333, 30.0)],
        life=0.85, life_spread=0.65, pool=45, size=30.0 * s,
        size_curve=[(0.0, 0.0), (1.0, 45.0 * s)], color=(1.0, 1.0, 1.0),
        alpha_curve=[(0.0, 0.0), (0.5, 255.0), (1.0, 0.0)],
        rotate=True, angle=180.5, angle_spread=179.5, cone=180.0,
        fallback=(1.0, 0.95, 0.7))


CLASS_EMITTERS = {
    "sfx_portal": {"emitter": (portal_flame, portal_sparks)},
    "sfx_perseus": {"emitter": (perseus_lightning,)},
    "sfx_altar": {"emitter_bottom": (altar_lightning_1,),
                  "emitter_top": (altar_lightning_2,)},
    "sfx_water_stream": {"emitter": (water_cloud_1, water_cloud_2)},
}


def _hash(k, salt):
    x = (int(k) * 0x9E3779B1 + int(salt) * 0x85EBCA77) & 0xFFFFFFFF
    x ^= x >> 15
    x = (x * 0x2C1B3C6D) & 0xFFFFFFFF
    x ^= x >> 12
    x = (x * 0x297A2D39) & 0xFFFFFFFF
    x ^= x >> 15
    return (x & 0xFFFFFF) / float(0x1000000)


def _sym(k, salt):
    return 2.0 * _hash(k, salt) - 1.0


def _norm(v):
    L = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if L < 1e-12:
        return (0.0, 1.0, 0.0)
    return (v[0] / L, v[1] / L, v[2] / L)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _basis(d):
    a = (1.0, 0.0, 0.0) if abs(d[0]) < 0.9 else (0.0, 0.0, 1.0)
    u = _norm(_cross(d, a))
    return u, _cross(d, u)


def _unit(k, salt):
    z = _sym(k, salt)
    r = math.sqrt(max(0.0, 1.0 - z * z))
    ph = 2.0 * math.pi * _hash(k, salt + 1)
    return (r * math.cos(ph), r * math.sin(ph), z)


def _cone(d, deg, k, salt):
    if deg >= 180.0 - 1e-6:
        return _unit(k, salt)
    if deg <= 1e-6:
        return d
    cmin = math.cos(math.radians(deg))
    c = 1.0 - _hash(k, salt) * (1.0 - cmin)
    s = math.sqrt(max(0.0, 1.0 - c * c))
    ph = 2.0 * math.pi * _hash(k, salt + 1)
    u, w = _basis(d)
    return tuple(d[i] * c + (u[i] * math.cos(ph) + w[i] * math.sin(ph)) * s
                 for i in range(3))


def _tang(d, k, salt):
    u, w = _basis(d)
    ph = 2.0 * math.pi * _hash(k, salt)
    return tuple(u[i] * math.cos(ph) + w[i] * math.sin(ph) for i in range(3))


class Emitter(object):

    __slots__ = ("spec", "tris", "areas", "total", "normals", "pos", "dir",
                 "vel", "seed", "phase", "frames", "dur", "cycle", "window",
                 "cs", "kill_y", "name", "texture", "additive", "fallback",
                 "draw_spec", "_memo", "_memo_key", "blocks")

    def __init__(self, spec, tris=None, pos=None, dir=(0.0, 1.0, 0.0),
                 vel=(0.0, 0.0, 0.0), seed=0, phase=0.0, cs=None,
                 kill_y=None, cycle=None, window=None):
        self.spec = spec
        self.name = spec.name
        dsp = spec.child if (spec.child is not None and spec.invisible) \
            else spec
        self.draw_spec = dsp
        self.texture = dsp.texture
        self.additive = dsp.additive
        self.fallback = dsp.fallback
        self.pos = pos
        self.dir = _norm(dir)
        self.vel = vel
        self.seed = int(seed) & 0x7fffffff
        self.phase = float(phase)
        self.frames = None
        self.dur = 0.0
        self.cycle = cycle
        self.window = window
        self.cs = cs
        self.kill_y = kill_y
        self.tris, self.areas, self.normals, self.total = [], [], [], 0.0
        self._memo = {}
        self._memo_key = None
        self.blocks = None
        if tris:
            self._set_tris(tris)

    def _memo_for(self, base, k0):
        key = round(base, 6)
        if key != self._memo_key:
            self._memo = {}
            self._memo_key = key
        m = self._memo
        if len(m) > 4096:
            for kk in [x for x in m if (x[1] // 131 if isinstance(x, tuple)
                                          else x) < k0]:
                m.pop(kk, None)
        return m

    def _set_tris(self, tris):
        self.tris = list(tris)
        self.areas, self.normals = [], []
        acc = 0.0
        for a, b, c in self.tris:
            n = _cross((b[0] - a[0], b[1] - a[1], b[2] - a[2]),
                       (c[0] - a[0], c[1] - a[1], c[2] - a[2]))
            L = math.sqrt(n[0] * n[0] + n[1] * n[1] + n[2] * n[2])
            acc += 0.5 * L
            self.areas.append(acc)
            self.normals.append((n[0] / L, n[1] / L, n[2] / L) if L > 1e-12
                                else (0.0, 1.0, 0.0))
        self.total = acc

    def with_tris(self, tris, seed=0):
        return Emitter(self.spec, tris=tris, pos=self.pos, dir=self.dir,
                       vel=self.vel, seed=seed, phase=self.phase, cs=self.cs,
                       kill_y=self.kill_y, cycle=self.cycle,
                       window=self.window)

    def with_frames(self, frames, dur, phase=0.0):
        if not frames or dur <= 0:
            return self
        self.frames = [self.with_tris(tr, seed=self.seed) for tr in frames]
        self.dur = float(dur)
        self.phase = float(phase)
        return self

    def at_birth(self, born):
        if not self.frames:
            return self
        n = len(self.frames)
        x = ((born + self.phase) % self.dur) / self.dur
        return self.frames[min(n - 1, int(x * (n - 1) + 0.5))]

    def anchor(self):
        if self.tris:
            return self.tris[0][0]
        return self.pos or (0.0, 0.0, 0.0)

    def spawn(self, k, born):
        src = self.at_birth(born)
        sp = self.spec
        if src.tris and src.total > 0:
            r = _hash(k, self.seed + 11) * src.total
            lo, hi = 0, len(src.areas) - 1
            while lo < hi:
                mid = (lo + hi) // 2
                if src.areas[mid] < r:
                    lo = mid + 1
                else:
                    hi = mid
            a, b, c = src.tris[lo]
            if sp.vertex_pick:
                p = (a, b, c)[int(_hash(k, self.seed + 23) * 3) % 3]
            else:
                u = _hash(k, self.seed + 23)
                v = _hash(k, self.seed + 37)
                if u + v > 1.0:
                    u, v = 1.0 - u, 1.0 - v
                p = tuple(a[i] + (b[i] - a[i]) * u + (c[i] - a[i]) * v
                          for i in range(3))
            d = src.normals[lo] if sp.normal else self.dir
            return p, d
        if self.pos is None:
            return None, None
        return tuple(self.pos), self.dir


def _rate_at(sp, et):
    if sp.anim:
        on, off, rep = sp.anim
        per = on + off
        if rep and per > 1e-6:
            et = et % per
        if et >= on:
            return 0.0
    if sp.rate_curve:
        return max(0.0, curve(sp.rate_curve, et))
    return sp.rate


def _motion(p0, v0, g, k, a):
    if k <= 1e-9:
        return (tuple(p0[i] + v0[i] * a + 0.5 * g[i] * a * a
                      for i in range(3)),
                tuple(v0[i] + g[i] * a for i in range(3)))
    e = math.exp(-k * a)
    f = (1.0 - e) / k
    pos = tuple(p0[i] + (v0[i] - g[i] / k) * f + g[i] / k * a
                for i in range(3))
    vel = tuple((v0[i] - g[i] / k) * e + g[i] / k for i in range(3))
    return pos, vel


class Particle(object):
    __slots__ = ("x", "y", "z", "hw", "hh", "r", "g", "b", "a", "angle",
                 "frame", "vel", "su", "sv")

    def __iter__(self):
        return iter((self.x, self.y, self.z, self.hw, self.hh, self.r,
                     self.g, self.b, self.a, self.angle))

    def __eq__(self, o):
        return isinstance(o, Particle) and tuple(self) == tuple(o)

    def __hash__(self):
        return hash(tuple(self))


def _peak(sp):
    if sp.rate_curve:
        return max([y for _x, y in sp.rate_curve] + [1e-9])
    return sp.rate


def _emitter_time(e, t):
    if e.cycle:
        lt = (t + e.phase) % e.cycle
        if e.window:
            return lt - e.window[0], e.window[1] - e.window[0]
        return lt, e.cycle
    return t + e.phase, None


def _static(e, sp, k, et_born, p0, d, evel):
    life = sp.life + _sym(k, e.seed + 5) * sp.life_spread
    if life <= 0.02:
        return None
    rad = sp.radius + _sym(k, e.seed + 41) * sp.radius_spread
    if abs(rad) > 1e-9:
        u = _unit(k, e.seed + 43)
        p0 = tuple(p0[i] + u[i] * rad for i in range(3))
    cd = _cone(d, sp.cone, k, e.seed + 51)
    spd = sp.speed + _sym(k, e.seed + 53) * sp.speed_spread
    td = _tang(d, k, e.seed + 57)
    tsp = (curve(sp.tspeed_curve, et_born) if sp.tspeed_curve
           else sp.tspeed) + _sym(k, e.seed + 59) * sp.tspeed_spread
    inh = sp.inherit + _sym(k, e.seed + 61) * sp.inherit_spread
    v0 = tuple(cd[i] * spd + td[i] * tsp + evel[i] * inh for i in range(3))
    size = None
    if not sp.size_curve:
        size = sp.size + _sym(k, e.seed + 67) * sp.size_spread
    if sp.rotate:
        ang = sp.angle + _sym(k, e.seed + 71) * sp.angle_spread
        spin = sp.spin + _sym(k, e.seed + 73) * sp.spin_spread
    else:
        ang = spin = 0.0
    su = sp.texscale[0] + _sym(k, e.seed + 79) * sp.texscale[1]
    sv = sp.texscale[2] + _sym(k, e.seed + 83) * sp.texscale[3]
    fr = _hash(k, e.seed + 89)
    return (life, p0, v0, size, ang, spin,
            su if abs(su) > 1e-6 else 1.0, sv if abs(sv) > 1e-6 else 1.0, fr)


def _dyn(e, sp, st, age):
    life, p0, v0, size, ang, spin, su, sv, fr = st
    if age < 0.0 or age >= life:
        return None
    pos, vel = _motion(p0, v0, sp.gravity, sp.drag, age)
    if e.kill_y is not None and pos[1] < e.kill_y:
        return None
    x = age / life
    if size is None:
        size = curve(sp.size_curve, x)
    al = curve(sp.alpha_curve, x) if sp.alpha_curve else sp.alpha
    q = Particle()
    q.x, q.y, q.z = pos
    q.vel = vel
    q.hw = size
    q.hh = size * sp.aspect
    q.r, q.g, q.b = [curve([(u, c[i]) for u, c in sp.color_curve], x) for i in range(3)] \
        if sp.color_curve else sp.color
    q.a = max(0.0, min(255.0, al)) / 255.0
    q.angle = ang + spin * age
    q.su, q.sv = su, sv
    q.frame = 0
    if sp.flip:
        n = max(1, sp.flip[0] * sp.flip[1])
        q.frame = int(x * n * (sp.flip[2] if len(sp.flip) > 2 else 1.0) + (0.0 if len(sp.flip) > 2 else fr * n)) % n
    return q, pos, vel


def _make(e, sp, k, et_born, age, p0, d, evel):
    st = _static(e, sp, k, et_born, p0, d, evel)
    if st is None:
        return None
    return _dyn(e, sp, st, age)


def particles(e, t, budget=None):
    sp = e.spec
    out = []
    peak = _peak(sp)
    if peak <= 0:
        return out
    lt, wlen = _emitter_time(e, t)
    child = sp.child
    span = sp.max_life() + (child.max_life() if child else 0.0)
    keep = 1.0
    if sp.pool and peak * max(1e-3, sp.life) > sp.pool:
        keep = sp.pool / (peak * max(1e-3, sp.life))
    t0, t1 = lt - span, lt
    if wlen is not None:
        t0 = max(0.0, t0)
        t1 = min(t1, wlen)
    if t1 < t0:
        return out
    k0, k1 = int(math.floor(t0 * peak)), int(math.floor(t1 * peak))
    n_cand = max(0, k1 - k0 + 1)
    per = max(1, int(child.rate * sp.max_life()) + 1) if child else 1
    step = 1
    if budget and n_cand * per > budget:
        step = int(math.ceil(n_cand * per / float(budget)))
    base = t - lt
    evel = e.vel or (0.0, 0.0, 0.0)
    memo = e._memo_for(base, k0)
    for k in range(k0, k1 + 1):
        if not child and step > 1 and (k % step):
            continue
        born = k / peak
        if born > lt:
            continue
        st = memo.get(k)
        if st is None:
            st = False
            r = _rate_at(sp, born) * keep
            if r > 0 and _hash(k, e.seed + 3) < r / peak:
                p0, d = e.spawn(k, base + born)
                if p0 is not None:
                    st = (_static(e, sp, k, born, p0, d, evel), p0, d)
                    if st[0] is None:
                        st = False
            memo[k] = st
        if st is False:
            continue
        pst, p0, d = st
        age = lt - born
        if not child:
            if not sp.invisible:
                got = _dyn(e, sp, pst, age)
                if got is not None:
                    out.append(got[0])
            continue
        life = pst[0]
        cr = child.rate
        nch = int(life * cr) if cr > 0 else 0
        cmax = child.max_life()
        for j in range(nch):
            kk = k * 131 + j
            if step > 1 and (kk % step):
                continue
            ca = (j + 0.5) / cr
            cage = age - ca
            if cage < 0 or cage >= cmax:
                continue
            ck = ("c", kk)
            cst = memo.get(ck)
            if cst is None:
                cst = False
                got = _dyn(e, sp, pst, ca)
                if got is not None:
                    _q, ppos, pvel = got
                    cst = _static(e, child, kk, born + ca, ppos, _norm(pvel),
                                  pvel) or False
                memo[ck] = cst
            if cst is False:
                continue
            cq = _dyn(e, child, cst, cage)
            if cq is not None:
                out.append(cq[0])
        if not sp.invisible:
            got = _dyn(e, sp, pst, age)
            if got is not None:
                out.append(got[0])
    return out


def particle_table(e, t, budget=None):
    import numpy as np
    sp = e.spec
    peak = _peak(sp)
    if peak <= 0 or sp.invisible:
        return None
    lt, wlen = _emitter_time(e, t)
    span = sp.max_life()
    keep = 1.0
    if sp.pool and peak * max(1e-3, sp.life) > sp.pool:
        keep = sp.pool / (peak * max(1e-3, sp.life))
    t0, t1 = lt - span, lt
    if wlen is not None:
        t0, t1 = max(0.0, t0), min(t1, wlen)
    if t1 < t0:
        return None
    k0, k1 = int(math.floor(t0 * peak)), int(math.floor(t1 * peak))
    n = max(0, k1 - k0 + 1)
    step = int(math.ceil(n / float(budget))) if budget and n > budget else 1
    base = t - lt
    evel = e.vel or (0.0, 0.0, 0.0)
    memo = e._memo_for(base, k0)
    rows = []
    for k in range(k0, k1 + 1):
        if step > 1 and k % step:
            continue
        born = k / peak
        if born > lt:
            continue
        st = memo.get(k)
        if st is None:
            st = False
            r = _rate_at(sp, born) * keep
            if r > 0 and _hash(k, e.seed + 3) < r / peak:
                p0, d = e.spawn(k, base + born)
                if p0 is not None:
                    st = (_static(e, sp, k, born, p0, d, evel), p0, d)
                    if st[0] is None:
                        st = False
            memo[k] = st
        if st is False:
            continue
        rows.append(_row(st[0], lt - born))
    return _table(e, sp, rows)


def _row(s, age):
    return (*s[1], *s[2], s[0], 0.0 if s[3] is None else s[3], s[4], s[5], s[6], s[7], s[8], age)


def _curve_many(points, x):
    import numpy as np
    xs = [p[0] for p in points]
    if all(b - a > 1e-9 for a, b in zip(xs, xs[1:])):
        return np.interp(x, xs, [p[1] for p in points])
    return np.array([curve(points, v) for v in x])


def child_table(e, t, budget=None):
    sp, child = e.spec, e.spec.child
    peak, cr = _peak(sp), child.rate
    if peak <= 0 or cr <= 0:
        return None
    lt, wlen = _emitter_time(e, t)
    cmax = child.max_life()
    keep = 1.0
    if sp.pool and peak * max(1e-3, sp.life) > sp.pool:
        keep = sp.pool / (peak * max(1e-3, sp.life))
    t0, t1 = lt - sp.max_life() - cmax, lt
    if wlen is not None:
        t0, t1 = max(0.0, t0), min(t1, wlen)
    if t1 < t0:
        return None
    k0, k1 = int(math.floor(t0 * peak)), int(math.floor(t1 * peak))
    many = max(0, k1 - k0 + 1) * max(1, int(cr * sp.max_life()) + 1)
    step = int(math.ceil(many / float(budget))) if budget and many > budget else 1
    base = t - lt
    evel = e.vel or (0.0, 0.0, 0.0)
    memo = e._memo_for(base, k0)
    rows = []
    for k in range(k0, k1 + 1):
        born = k / peak
        if born > lt:
            continue
        st = memo.get(k)
        if st is None:
            st = False
            r = _rate_at(sp, born) * keep
            if r > 0 and _hash(k, e.seed + 3) < r / peak:
                p0, d = e.spawn(k, base + born)
                if p0 is not None:
                    st = (_static(e, sp, k, born, p0, d, evel), p0, d)
                    if st[0] is None:
                        st = False
            memo[k] = st
        if st is False:
            continue
        pst, age = st[0], lt - born
        lo = max(0, int(math.floor((age - cmax) * cr - 0.5)))
        hi = min(int(pst[0] * cr), int(math.ceil(age * cr - 0.5)) + 1)
        if step > 1:
            lo += -(k * 131 + lo) % step
        for j in range(lo, hi, step):
            ca = (j + 0.5) / cr
            cage = age - ca
            if cage < 0 or cage >= cmax:
                continue
            ck = ("c", k * 131 + j)
            cst = memo.get(ck)
            if cst is None:
                cst = False
                got = _dyn(e, sp, pst, ca)
                if got is not None:
                    cst = _static(e, child, ck[1], born + ca, got[1], _norm(got[2]), got[2]) or False
                memo[ck] = cst
            if cst is not False:
                rows.append(_row(cst, cage))
    return _table(e, child, rows)


def _table(e, sp, rows, which=False):
    import numpy as np
    if not len(rows):
        return None
    a = np.array(rows, dtype=np.float64)
    age, life = a[:, 13], a[:, 6]
    at = np.flatnonzero((age >= 0.0) & (age < life))
    a = a[at]
    if not len(a):
        return None
    age = a[:, 13:14]
    g, v0, p0 = np.array(sp.gravity, dtype=np.float64), a[:, 3:6], a[:, 0:3]
    if sp.drag <= 1e-9:
        pos = p0 + v0 * age + 0.5 * g * age * age
        vel = v0 + g * age
    else:
        x = np.exp(-sp.drag * age)
        gk = g / sp.drag
        pos = p0 + (v0 - gk) * ((1.0 - x) / sp.drag) + gk * age
        vel = (v0 - gk) * x + gk
    if e.kill_y is not None:
        ok = pos[:, 1] >= e.kill_y
        a, pos, vel, age, at = a[ok], pos[ok], vel[ok], age[ok], at[ok]
        if not len(a):
            return None
    x = age[:, 0] / a[:, 6]
    size = _curve_many(sp.size_curve, x) if sp.size_curve else a[:, 7]
    al = _curve_many(sp.alpha_curve, x) if sp.alpha_curve else np.full(len(a), float(sp.alpha))
    frame = np.zeros(len(a))
    if sp.flip:
        m = max(1, sp.flip[0] * sp.flip[1])
        frame = np.floor(x * m * sp.flip[2] if len(sp.flip) > 2 else x * m + a[:, 12] * m) % m
    out = np.empty((len(a), 13))
    out[:, 0:3] = pos
    out[:, 3] = size
    out[:, 4] = size * sp.aspect
    out[:, 5] = a[:, 8] + a[:, 9] * age[:, 0]
    out[:, 6:8] = a[:, 10:12]
    if sp.color_curve:
        for i in range(3):
            out[:, 8 + i] = _curve_many([(u, c[i]) for u, c in sp.color_curve], x)
    else:
        out[:, 8:11] = sp.color
    out[:, 11] = np.clip(al, 0.0, 255.0) / 255.0
    out[:, 12] = frame
    return (out, vel, at) if which else (out, vel)


def landing(pos, dir, speed, g, floor_y):
    vy = dir[1] * speed
    dy = floor_y - pos[1]
    gy = g
    if abs(gy) < 1e-9:
        tt = (dy / vy) if abs(vy) > 1e-9 else 0.0
    else:
        disc = vy * vy + 2.0 * gy * dy
        if disc < 0:
            tt = 0.0
        else:
            tt = (-vy - math.sqrt(disc)) / gy
            if tt < 0:
                tt = (-vy + math.sqrt(disc)) / gy
    tt = max(0.0, tt)
    return (pos[0] + dir[0] * speed * tt, floor_y, pos[2] + dir[2] * speed * tt)


PORTAL_FREQ = 3.0
PORTAL_SPEED = 0.7
PORTAL_AMP = 0.05
PORTAL_SCALE = 1.0 / 7.0
PORTAL_ALPHA_FREQ = 1.5
PORTAL_ALPHA_SPEED = 1.0
PORTAL_N2_OFFSET = 39.0 * 0.37
PORTAL_ALPHA_POW = 0.5


def _fade(t):
    return (3.0 - 2.0 * t) * t * t


_PERM = None
_GRAD = None


def _noise_tables():
    global _PERM, _GRAD
    if _PERM is None:
        perm = list(range(512))
        g = []
        for i in range(511, 0, -1):
            j = int(_hash(i, 7) * (i + 1))
            perm[i], perm[j] = perm[j], perm[i]
        for i in range(512):
            z = _sym(i, 13)
            r = math.sqrt(max(0.0, 1.0 - z * z))
            ph = 2.0 * math.pi * _hash(i, 17)
            g.append((r * math.cos(ph), r * math.sin(ph), z))
        _PERM, _GRAD = perm, g
    return _PERM, _GRAD


def noise3(x, y, z):
    perm, grad = _noise_tables()
    ix, iy, iz = int(math.floor(x)), int(math.floor(y)), int(math.floor(z))
    fx, fy, fz = x - ix, y - iy, z - iz
    sx, sy, sz = _fade(fx), _fade(fy), _fade(fz)

    def g(dx, dy, dz):
        h = perm[(perm[(perm[(iz + dz) & 511] + iy + dy) & 511]
                  + ix + dx) & 511]
        gx, gy, gz = grad[h]
        return gx * (fx - dx) + gy * (fy - dy) + gz * (fz - dz)

    def L(a, b, t):
        return a + (b - a) * t
    n = L(L(L(g(0, 0, 0), g(0, 0, 1), sz), L(g(0, 1, 0), g(0, 1, 1), sz), sy),
          L(L(g(1, 0, 0), g(1, 0, 1), sz), L(g(1, 1, 0), g(1, 1, 1), sz), sy),
          sx)
    return max(-1.0, min(1.0, (n + 0.3) * 3.333333 - 1.0))


_TABLES = None


def noise3_many(x, y, z):
    import numpy as np
    global _TABLES
    if _TABLES is None:
        perm, grad = _noise_tables()
        _TABLES = np.array(perm, dtype=np.int64), np.array(grad, dtype=np.float64)
    perm, grad = _TABLES
    x, y, z = np.broadcast_arrays(*(np.asarray(v, dtype=np.float64) for v in (x, y, z)))
    cx, cy, cz = np.floor(x), np.floor(y), np.floor(z)
    ix, iy, iz = (c.astype(np.int64) for c in (cx, cy, cz))
    fx, fy, fz = x - cx, y - cy, z - cz
    sx, sy, sz = _fade(fx), _fade(fy), _fade(fz)

    def g(dx, dy, dz):
        h = perm[(perm[(perm[(iz + dz) & 511] + iy + dy) & 511] + ix + dx) & 511]
        v = grad[h]
        return v[..., 0] * (fx - dx) + v[..., 1] * (fy - dy) + v[..., 2] * (fz - dz)

    def mix(a, b, t):
        return a + (b - a) * t
    n = mix(mix(mix(g(0, 0, 0), g(0, 0, 1), sz), mix(g(0, 1, 0), g(0, 1, 1), sz), sy),
            mix(mix(g(1, 0, 0), g(1, 0, 1), sz), mix(g(1, 1, 0), g(1, 1, 1), sz), sy), sx)
    return np.clip((n + 0.3) * 3.333333 - 1.0, -1.0, 1.0)


def portal_uvs(local_verts, t):
    import numpy as np
    if not len(local_verts):
        return []
    f, sp, amp, sc = PORTAL_FREQ, PORTAL_SPEED, PORTAL_AMP, PORTAL_SCALE
    x, y, z = np.asarray(local_verts, dtype=np.float64)[:, :3].T
    n1 = noise3_many(x * f, y * f + sp * t, z * f)
    n2 = noise3_many(x * f, y * f + sp * t, z * f + PORTAL_N2_OFFSET)
    return list(zip((x * sc + 0.5 + amp * (n1 + 1.0) * 0.5).tolist(),
                    (0.5 - z * sc + amp * (n2 + 1.0) * 0.5).tolist()))


def portal_alphas(local_verts, t):
    import numpy as np
    if not len(local_verts):
        return []
    f, sp = PORTAL_ALPHA_FREQ, PORTAL_ALPHA_SPEED
    x, y, z = np.asarray(local_verts, dtype=np.float64)[:, :3].T
    n = noise3_many(x * f, y * f + sp * t, z * f)
    return np.clip(((n + 1.0) * 0.5) ** PORTAL_ALPHA_POW, 0.0, 1.0).tolist()


def emitters_for(cls, tris_by_node, seed=0, frames=None, dur=0.0, phase=0.0,
                 scale=1.0):
    c = (cls or "").strip().lower()
    base = next((k for k in sorted(CLASS_EMITTERS, key=len, reverse=True)
                 if c.startswith(k)), None)
    if base is None:
        return []
    out = []
    i = 0
    for node, makers in CLASS_EMITTERS[base].items():
        tris = tris_by_node.get(node) or []
        if not tris:
            continue
        for mk in makers:
            try:
                spec = mk(scale) if mk in (water_cloud_1, water_cloud_2) \
                    else mk()
            except TypeError:
                spec = mk()
            e = Emitter(spec, tris=tris, seed=seed + i * 101, phase=phase)
            if frames and dur > 0:
                e.with_frames(frames, dur, phase)
                e.cycle = dur
            out.append(e)
            i += 1
    return out
