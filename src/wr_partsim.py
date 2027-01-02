import math

import numpy as np

import wr_sfxpreview as SP

MASK = np.uint64(0xFFFFFFFF)
PI2 = 2.0 * math.pi


def _hash(k, salt):
    x = (k.astype(np.int64) * 0x9E3779B1 + int(salt) * 0x85EBCA77).astype(np.uint64) & MASK
    x ^= x >> np.uint64(15)
    x = (x * np.uint64(0x2C1B3C6D)) & MASK
    x ^= x >> np.uint64(12)
    x = (x * np.uint64(0x297A2D39)) & MASK
    x ^= x >> np.uint64(15)
    return (x & np.uint64(0xFFFFFF)).astype(np.float64) / float(0x1000000)


def _sym(k, salt):
    return 2.0 * _hash(k, salt) - 1.0


def _norm(v):
    l = np.sqrt((v * v).sum(axis=1))
    ok = l >= 1e-12
    return np.where(ok[:, None], v / np.where(ok, l, 1.0)[:, None], (0.0, 1.0, 0.0))


def _basis(d):
    a = np.where((np.abs(d[:, 0]) < 0.9)[:, None], (1.0, 0.0, 0.0), (0.0, 0.0, 1.0))
    u = _norm(np.cross(d, a))
    return u, np.cross(d, u)


def _unit(k, salt):
    z = _sym(k, salt)
    r = np.sqrt(np.maximum(0.0, 1.0 - z * z))
    ph = PI2 * _hash(k, salt + 1)
    return np.stack([r * np.cos(ph), r * np.sin(ph), z], axis=1)


def _cone(d, deg, k, salt, basis):
    if deg >= 180.0 - 1e-6:
        return _unit(k, salt)
    if deg <= 1e-6:
        return d
    c = 1.0 - _hash(k, salt) * (1.0 - math.cos(math.radians(deg)))
    s = np.sqrt(np.maximum(0.0, 1.0 - c * c))
    ph = PI2 * _hash(k, salt + 1)
    u, w = basis
    return d * c[:, None] + (u * np.cos(ph)[:, None] + w * np.sin(ph)[:, None]) * s[:, None]


def _rates(sp, et):
    et = np.asarray(et, dtype=np.float64)
    off = None
    if sp.anim:
        on, gap, rep = sp.anim
        per = on + gap
        if rep and per > 1e-6:
            et = et % per
        off = et >= on
    r = np.maximum(0.0, SP._curve_many(sp.rate_curve, et)) if sp.rate_curve else np.full(len(et), float(sp.rate))
    if off is not None:
        r = np.where(off, 0.0, r)
    return r


def _tri_arrays(src):
    t = np.array(src.tris, dtype=np.float64).reshape(-1, 3, 3)
    return t, np.array(src.areas, dtype=np.float64), np.array(src.normals, dtype=np.float64).reshape(-1, 3)


def _spawn(e, ks, born):
    sp = e.spec
    n = len(ks)
    p = np.zeros((n, 3))
    d = np.tile(np.array(e.dir, dtype=np.float64), (n, 1))
    ok = np.ones(n, dtype=bool)
    if e.frames:
        m = len(e.frames)
        x = np.fmod(born + e.phase, e.dur)
        x = np.where(x < 0, x + e.dur, x) / e.dur
        which = np.minimum(m - 1, (x * (m - 1) + 0.5).astype(np.int64))
        groups = [(e.frames[i], np.flatnonzero(which == i)) for i in np.unique(which)]
    else:
        groups = [(e, np.arange(n))]
    for src, at in groups:
        if src.tris and src.total > 0:
            T, areas, N = _tri_arrays(src)
            k = ks[at]
            i = np.minimum(np.searchsorted(areas, _hash(k, e.seed + 11) * src.total, side="left"), len(areas) - 1)
            a = T[i]
            if sp.vertex_pick:
                p[at] = a[np.arange(len(at)), (_hash(k, e.seed + 23) * 3).astype(np.int64) % 3]
            else:
                u, v = _hash(k, e.seed + 23), _hash(k, e.seed + 37)
                over = u + v > 1.0
                u, v = np.where(over, 1.0 - u, u)[:, None], np.where(over, 1.0 - v, v)[:, None]
                p[at] = a[:, 0] + (a[:, 1] - a[:, 0]) * u + (a[:, 2] - a[:, 0]) * v
            if sp.normal:
                d[at] = N[i]
        elif e.pos is None:
            ok[at] = False
        else:
            p[at] = e.pos
    return p, d, ok


def _static(seed, sp, k, et, p0, d, evel):
    life = sp.life + _sym(k, seed + 5) * sp.life_spread
    rad = sp.radius + _sym(k, seed + 41) * sp.radius_spread
    if sp.radius or sp.radius_spread:
        p0 = p0 + np.where(np.abs(rad) > 1e-9, rad, 0.0)[:, None] * _unit(k, seed + 43)
    basis = _basis(d)
    cd = _cone(d, sp.cone, k, seed + 51, basis)
    spd = sp.speed + _sym(k, seed + 53) * sp.speed_spread
    ph = PI2 * _hash(k, seed + 57)
    td = basis[0] * np.cos(ph)[:, None] + basis[1] * np.sin(ph)[:, None]
    tsp = (SP._curve_many(sp.tspeed_curve, et) if sp.tspeed_curve else sp.tspeed) + _sym(k, seed + 59) * sp.tspeed_spread
    inh = sp.inherit + _sym(k, seed + 61) * sp.inherit_spread
    out = np.zeros((len(k), 14))
    out[:, 0:3] = p0
    out[:, 3:6] = cd * spd[:, None] + td * tsp[:, None] + evel * inh[:, None]
    out[:, 6] = life
    if not sp.size_curve:
        out[:, 7] = sp.size + _sym(k, seed + 67) * sp.size_spread
    if sp.rotate:
        out[:, 8] = sp.angle + _sym(k, seed + 71) * sp.angle_spread
        out[:, 9] = sp.spin + _sym(k, seed + 73) * sp.spin_spread
    su = sp.texscale[0] + _sym(k, seed + 79) * sp.texscale[1]
    sv = sp.texscale[2] + _sym(k, seed + 83) * sp.texscale[3]
    out[:, 10] = np.where(np.abs(su) > 1e-6, su, 1.0)
    out[:, 11] = np.where(np.abs(sv) > 1e-6, sv, 1.0)
    out[:, 12] = _hash(k, seed + 89)
    return out, life > 0.02


def _move(sp, p0, v0, a):
    a = a[:, None]
    g = np.array(sp.gravity, dtype=np.float64)
    if sp.drag <= 1e-9:
        return p0 + v0 * a + 0.5 * g * a * a, v0 + g * a
    x = np.exp(-sp.drag * a)
    gk = g / sp.drag
    return p0 + (v0 - gk) * ((1.0 - x) / sp.drag) + gk * a, (v0 - gk) * x + gk


def _keep(sp, peak):
    most = peak * max(1e-3, sp.life)
    return sp.pool / most if sp.pool and most > sp.pool else 1.0


def _block(e, peak, base, lo, hi):
    sp, child = e.spec, e.spec.child
    ks = np.arange(lo, hi, dtype=np.int64)
    born = ks / peak
    r = _rates(sp, born) * _keep(sp, peak)
    ok = (r > 0) & (_hash(ks, e.seed + 3) < r / peak)
    ks, born = ks[ok], born[ok]
    kids = None
    if not len(ks):
        return ks, born, np.zeros((0, 14)), kids
    p, d, ok = _spawn(e, ks, base + born)
    rows, alive = _static(e.seed, sp, ks, born, p, d, np.array(e.vel or (0.0, 0.0, 0.0), dtype=np.float64))
    ok &= alive
    ks, born, rows = ks[ok], born[ok], rows[ok]
    if child is not None and child.rate > 0 and len(ks):
        nch = (rows[:, 6] * child.rate).astype(np.int64)
        own = np.repeat(np.arange(len(ks)), nch)
        j = np.arange(len(own)) - np.repeat(np.cumsum(nch) - nch, nch)
        ca = (j + 0.5) / child.rate
        pos, vel = _move(sp, rows[own, 0:3], rows[own, 3:6], ca)
        ok = ca < rows[own, 6]
        if e.kill_y is not None:
            ok &= pos[:, 1] >= e.kill_y
        own, j, ca, pos, vel = own[ok], j[ok], ca[ok], pos[ok], vel[ok]
        kk = ks[own] * 131 + j
        got, alive = _static(e.seed, child, kk, born[own] + ca, pos, _norm(vel), vel)
        kids = (ks[own][alive], kk[alive], born[own][alive], got[alive], ca[alive])
    return ks, born, rows, kids


def _window(e, t, budget):
    sp, child = e.spec, e.spec.child
    peak = SP._peak(sp)
    if peak <= 0:
        return None
    lt, wlen = SP._emitter_time(e, t)
    t0, t1 = lt - sp.max_life() - (child.max_life() if child else 0.0), lt
    if wlen is not None:
        t0, t1 = max(0.0, t0), min(t1, wlen)
    if t1 < t0:
        return None
    k0, k1 = int(math.floor(t0 * peak)), int(math.floor(t1 * peak))
    many = max(0, k1 - k0 + 1) * (max(1, int(child.rate * sp.max_life()) + 1) if child else 1)
    step = int(math.ceil(many / float(budget))) if budget and many > budget else 1
    span = sp.max_life() + (child.max_life() if child else 0.0)
    size = max(16, min(1024, int(peak * max(2.0, span * 2.0)) + 1))
    if child:
        size = max(4, min(size, 20000 // max(1, int(child.rate * sp.max_life()) + 1)))
    base = t - lt
    key = (round(base, 6) if e.frames else 0.0, size, sp, e.pos, e.dir, e.vel, e.seed, e.kill_y)
    store = e.blocks
    if store is None or store[0] != key or store[1] is not e.tris:
        store = e.blocks = (key, e.tris, {})
    b0, b1, have = k0 // size, k1 // size, store[2]
    got = []
    for b in range(b0, b1 + 1):
        x = have.get(b)
        if x is None:
            x = have[b] = _block(e, peak, base, b * size, (b + 1) * size)
        got.append(x)
    if len(have) > b1 - b0 + 4:
        for b in [b for b in have if b < b0 or b > b1]:
            del have[b]
    return lt, k0, k1, step, got


def _pick(parts, keep, lt, born_at, rows_at):
    out = []
    for x in parts:
        if x is None or not len(x[rows_at]):
            continue
        ok = keep(x)
        age = lt - x[born_at]
        if len(x) > 4:
            age = age - x[4]
        ok &= (age >= 0.0) & (age < x[rows_at][:, 6])
        if ok.any():
            a = x[rows_at][ok]
            a[:, 13] = age[ok]
            out.append((a, x, ok))
    return out


def table(e, t, budget=None):
    sp, child = e.spec, e.spec.child
    if sp.invisible and child is None:
        return None
    w = _window(e, t, budget)
    if w is None:
        return None
    lt, k0, k1, step, blocks = w

    def own(x):
        ok = (x[0] >= k0) & (x[0] <= k1)
        if step > 1 and child is None:
            ok &= x[0] % step == 0
        return ok

    def kid(x):
        ok = (x[0] >= k0) & (x[0] <= k1)
        if step > 1:
            ok &= x[1] % step == 0
        return ok
    if child is None:
        got = _pick(blocks, own, lt, 1, 2)
        return SP._table(e, sp, np.concatenate([g[0] for g in got])) if got else None
    kids = _pick([b[3] for b in blocks], kid, lt, 2, 3)
    a = SP._table(e, child, np.concatenate([g[0] for g in kids]), True) if kids else None
    if sp.invisible:
        return a[:2] if a else None
    mine = _pick(blocks, own, lt, 1, 2)
    b = SP._table(e, sp, np.concatenate([g[0] for g in mine]), True) if mine else None
    if a is None or b is None:
        return (a or b)[:2] if (a or b) else None
    ka = np.concatenate([g[1][0][g[2]] for g in kids])[a[2]]
    kb = np.concatenate([g[1][0][g[2]] for g in mine])[b[2]]
    order = np.argsort(np.concatenate([ka * 2, kb * 2 + 1]), kind="stable")
    return np.concatenate([a[0], b[0]])[order], np.concatenate([a[1], b[1]])[order]


def _far(sp, evel, size_only=False):
    life = sp.max_life()
    g = math.sqrt(sum(c * c for c in sp.gravity))
    ts = max([abs(y) for _x, y in sp.tspeed_curve]) if sp.tspeed_curve else abs(sp.tspeed)
    v = (abs(sp.speed) + abs(sp.speed_spread) + ts + abs(sp.tspeed_spread)
         + evel * (abs(sp.inherit) + abs(sp.inherit_spread)))
    size = max([abs(y) for _x, y in sp.size_curve]) if sp.size_curve else abs(sp.size) + abs(sp.size_spread)
    size *= math.sqrt(1.0 + sp.aspect * sp.aspect)
    if sp.squash is not None:
        size *= max([1.0] + [abs(float(c)) for c in sp.squash])
    return (abs(sp.radius) + abs(sp.radius_spread) + v * life + 0.5 * g * life * life, v + g * life, size)


def bounds(e):
    pts = [p for src in (e.frames or [e]) for tr in (src.tris or ()) for p in tr]
    if e.pos is not None:
        pts.append(e.pos)
    if not pts:
        return (-1e9,) * 3, (1e9,) * 3
    sp = e.spec
    evel = math.sqrt(sum(c * c for c in (e.vel or (0.0, 0.0, 0.0))))
    r, v, size = _far(sp, evel)
    if sp.child is not None:
        r2, _v, s2 = _far(sp.child, v)
        r, size = r + r2, max(size, s2)
    r += size + 0.05
    a = np.array(pts, dtype=np.float64)
    return tuple(a.min(axis=0) - r), tuple(a.max(axis=0) + r)
