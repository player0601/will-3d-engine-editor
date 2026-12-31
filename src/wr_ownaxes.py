import itertools
import math

import numpy as np

WORLD = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
MAX_FACES = 2000
STRAIGHT = 0.999999
_CACHE = {}


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _unit(v):
    n = math.sqrt(_dot(v, v)) or 1.0
    return (v[0] / n, v[1] / n, v[2] / n)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _is_world(ax):
    return all(max(abs(c) for c in d) > STRAIGHT for d in ax)


def _named(ax):
    best = max(itertools.permutations(ax), key=lambda p: sum(abs(p[k][k]) for k in range(3)))
    return tuple(tuple(float(c) if d[k] >= 0 else -float(c) for c in d) for k, d in enumerate(best))


def _directions(vecs, size):
    out = []
    left = size > 0
    while left.any() and len(out) < 4:
        i = int(np.argmax(np.where(left, size, -1.0)))
        same = left & (np.abs(vecs @ vecs[i]) > 0.99999)
        out.append((float(size[same].sum()), tuple(float(c) for c in vecs[i])))
        left &= ~same
    return sorted(out, reverse=True)


def _square_pair(dirs, total, n=None):
    if len(dirs) >= 2 and abs(_dot(dirs[0][1], dirs[1][1])) < 0.001 and dirs[0][0] + dirs[1][0] > total * 0.95:
        a = dirs[0][1]
        n = n or _unit(_cross(a, dirs[1][1]))
        return a, _unit(_cross(n, a)), n
    return None


def _from_shape(o):
    if not o.faces or len(o.faces) > MAX_FACES or len(o.verts) < 3:
        return None
    try:
        V = np.array([v[:3] for v in o.verts], dtype=np.float64)
        F = np.array([f[:3] for f in o.faces], dtype=np.int64)
    except (TypeError, ValueError):
        return None
    if F.max() >= len(V) or F.min() < 0:
        return None
    P = V[F]
    N = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    area = np.sqrt((N * N).sum(axis=1))
    total = float(area.sum())
    if total < 1e-9:
        return None
    N = N / np.where(area < 1e-12, 1.0, area)[:, None]
    dirs = _directions(N, area)
    if dirs[0][0] < total * 0.999:
        big = [d for d in dirs if d[0] > total * 1e-4]
        if len(big) == 3 and sum(d[0] for d in big) > total * 0.98 and all(
                abs(_dot(a[1], b[1])) < 0.001 for a, b in itertools.combinations(big, 2)):
            return tuple(d[1] for d in big)
        if len(big) == 2:
            return _square_pair(big, total)
        return None
    n = dirs[0][1]
    seen = {}
    for f in F:
        for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
            ka, kb = (tuple(np.round(V[i], 4)) for i in (a, b))
            k = (min(ka, kb), max(ka, kb))
            seen[k] = seen.get(k, 0) + 1
    rim = [k for k, c in seen.items() if c == 1 and k[0] != k[1]]
    if rim:
        D = np.array([[b[i] - a[i] for i in range(3)] for a, b in rim])
        size = np.sqrt((D * D).sum(axis=1))
        got = _square_pair(_directions(D / size[:, None], size), float(size.sum()), n)
        if got:
            return got
    if max(abs(c) for c in n) > STRAIGHT:
        return None
    side = _unit(_cross(n, WORLD[1]))
    return side, _unit(_cross(n, side)), n


def raw(o):
    got = getattr(o, "own_axes", None)
    if got:
        return got
    v = o.verts
    if not v:
        return None
    key = (id(v), len(v), v[0], v[-1], v[len(v) // 2], len(o.faces))
    hit = _CACHE.get(id(o))
    if hit is None or hit[0] != key:
        if len(_CACHE) > 256:
            _CACHE.clear()
        hit = _CACHE[id(o)] = (key, _from_shape(o))
    return hit[1]


def axes(o):
    got = raw(o)
    return None if not got or _is_world(got) else _named(got)


def turned(base, spin):
    return tuple(_unit(spin(d)) for d in (base or WORLD))


def point(p, pivot, factors, ax=None):
    ax = ax or WORLD
    d = (p[0] - pivot[0], p[1] - pivot[1], p[2] - pivot[2])
    out = list(p)
    for k in range(3):
        if factors[k] != 1.0:
            t = _dot(d, ax[k]) * (factors[k] - 1.0)
            for i in range(3):
                out[i] += ax[k][i] * t
    return tuple(out)


def extent(pts, ax=None):
    ax = ax or WORLD
    lo, hi = [], []
    for d in ax:
        t = [_dot(p, d) for p in pts]
        lo.append(min(t))
        hi.append(max(t))
    return lo, hi


def sizes(pts, ax=None):
    lo, hi = extent(pts, ax)
    return tuple(hi[k] - lo[k] for k in range(3))


def shared(objs):
    first = None
    for i, o in enumerate(objs):
        ax = axes(o)
        if ax is None:
            return None
        if i == 0:
            first = ax
        elif any(abs(_dot(first[k], ax[k])) < 0.99999 for k in range(3)):
            return None
    return first


def tilted(o):
    ax = axes(o)
    return ax is not None