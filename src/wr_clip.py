import math
import random

import numpy as np

import wr_tplfile as T

MODES = ("smooth", "straight", "blocking")


def _catmull(p0, p1, p2, p3, f0, f1, f2, f3, t):
    d = f2 - f1
    m1 = (p2 - p0) / (f2 - f0) * d if f2 > f0 else 0.0
    m2 = (p3 - p1) / (f3 - f1) * d if f3 > f1 else 0.0
    t2, t3 = t * t, t * t * t
    return (2 * t3 - 3 * t2 + 1) * p1 + (t3 - 2 * t2 + t) * m1 + (-2 * t3 + 3 * t2) * p2 + (t3 - t2) * m2


def mix(a, b, w):
    return (tuple(x + (y - x) * w for x, y in zip(a[0], b[0])), T.qslerp(a[1], b[1], w),
            tuple(x + (y - x) * w for x, y in zip(a[2], b[2])))


def qinv(q):
    return (q[0], -q[1], -q[2], -q[3])


class Clip(object):

    def __init__(self, model, base=None, length=30):
        self.model = model
        self.base = base or model.pose(None)
        self.length = int(length)
        self.mode = "smooth"
        self.keys = {}
        self.source = None

    def copy_keys(self):
        return {n: dict(d) for n, d in self.keys.items()}

    def state(self):
        return (self.copy_keys(), list(self.base), self.length, self.mode, self.source)

    def restore(self, st):
        self.keys = {n: dict(d) for n, d in st[0].items()}
        self.base, self.length, self.mode, self.source = list(st[1]), st[2], st[3], st[4]

    def at(self, ni, f, mode=None):
        d = self.keys.get(ni)
        if not d:
            return self.base[ni]
        fs = sorted(d)
        if f <= fs[0]:
            return d[fs[0]]
        if f >= fs[-1]:
            return d[fs[-1]]
        i = next(k for k in range(len(fs) - 1) if fs[k] <= f < fs[k + 1])
        a, b = fs[i], fs[i + 1]
        mode = mode or self.mode
        if mode == "blocking" or f == a:
            return d[a]
        t = (f - a) / float(b - a)
        if mode == "straight" or len(fs) == 2:
            if mode == "smooth":
                t = t * t * (3 - 2 * t)
            return mix(d[a], d[b], t)
        z = fs[max(0, i - 1)]
        c = fs[min(len(fs) - 1, i + 2)]
        out = []
        for part in range(3):
            v = [np.asarray(d[x][part], dtype=float) for x in (z, a, b, c)]
            if part == 1:
                for k in range(1, 4):
                    if float(v[k] @ v[k - 1]) < 0:
                        v[k] = -v[k]
            r = _catmull(v[0], v[1], v[2], v[3], z, a, b, c, t)
            out.append(T.qnorm(tuple(float(x) for x in r)) if part == 1 else tuple(float(x) for x in r))
        return tuple(out)

    def pose(self, f, mode=None):
        out = list(self.base)
        for ni in self.keys:
            out[ni] = self.at(ni, f, mode)
        return out

    def key_frames(self, ni=None):
        if ni is not None:
            return sorted(self.keys.get(ni) or ())
        return sorted({f for d in self.keys.values() for f in d})

    def set(self, ni, f, val):
        d = self.keys.setdefault(ni, {})
        if not d and f > 0:
            d[0] = self.base[ni]
        d[int(f)] = tuple(tuple(float(x) for x in p) for p in val)

    def remove(self, f, ni=None):
        for n in ([ni] if ni is not None else list(self.keys)):
            d = self.keys.get(n)
            if d and f in d:
                del d[f]
                if not d:
                    del self.keys[n]

    def move(self, a, b, ni=None):
        b = max(0, min(self.length, int(b)))
        if a == b:
            return
        for n in ([ni] if ni is not None else list(self.keys)):
            d = self.keys.get(n)
            if d and a in d:
                d[b] = d.pop(a)

    def dense(self, ni, lo, hi):
        vals = {f: self.at(ni, f) for f in range(max(0, int(lo)), min(self.length, int(hi)) + 1)}
        self.keys.setdefault(ni, {}).update(vals)
        d = self.keys[ni]
        d.setdefault(0, self.base[ni] if len(d) == len(vals) and 0 not in vals else self.at(ni, 0))

    def offset(self, ni, old, new, sel):
        lo, hi, fi, fo = sel
        self.dense(ni, lo - fi, hi + fo)
        d = self.keys[ni]
        dq = T.qmul(new[1], qinv(old[1]))
        one = (1.0, 0.0, 0.0, 0.0)
        for f in list(d):
            w = weight(f, sel)
            if w <= 0:
                continue
            p, q, s = d[f]
            d[f] = (tuple(x + (b - a) * w for x, a, b in zip(p, old[0], new[0])),
                    T.qnorm(T.qmul(T.qslerp(one, dq, w), q)),
                    tuple(x * (1 + ((b / a if abs(a) > 1e-9 else 1.0) - 1) * w) for x, a, b in zip(s, old[2], new[2])))

    def scope(self, ni, how):
        if how == "all":
            return [n for n in self.model.tree if n in self.keys]
        out = [ni]
        if how == "with children":
            for n in out:
                out.extend(self.model.kids[n])
        return [n for n in out if n == ni or n in self.keys]

    def preset(self, kind, nis, sel, amount, head):
        lo, hi, fi, fo = sel
        a, b = max(0, lo - fi), min(self.length, hi + fo)
        hold = {n: self.at(n, head) for n in nis}
        was = {n: [self.at(n, f) for f in range(a, b + 1)] for n in nis}
        top = {n: self.depth(n) for n in nis}
        first = min(top.values()) if top else 0
        rng = random.Random(7)
        for n in nis:
            src = was[n]
            if kind == "Smooth":
                new = list(src)
                for _ in range(max(1, int(amount))):
                    new = [new[0]] + [mix(mix(new[i - 1], new[i + 1], 0.5), new[i], 0.5) for i in range(1, len(new) - 1)] + [new[-1]] if len(new) > 2 else new
            elif kind == "Hold this pose":
                new = [hold[n]] * len(src)
            elif kind == "Start pose":
                new = [self.base[n]] * len(src)
            elif kind == "Shake":
                new = []
                for p, q, s in src:
                    ax = [rng.uniform(-1, 1) for _ in range(3)]
                    h = math.radians(amount) * rng.uniform(0.3, 1.0) * 0.5
                    ln = math.sqrt(sum(x * x for x in ax)) or 1.0
                    new.append((p, T.qnorm(T.qmul((math.cos(h),) + tuple(math.sin(h) * x / ln for x in ax), q)), s))
            elif kind == "Follow later":
                lag = float(amount) * (top[n] - first)
                new = [self.at(n, max(0.0, f - lag)) for f in range(a, b + 1)]
            elif kind == "Backwards":
                new = src[::-1]
            elif kind == "Stronger / weaker":
                mid = self.at(n, a)
                k = float(amount) / 100.0
                new = []
                for p, q, s in src:
                    d = T.qmul(q, qinv(mid[1]))
                    if d[0] < 0:
                        d = tuple(-x for x in d)
                    ang = math.acos(max(-1.0, min(1.0, d[0]))) * k
                    ln = math.sqrt(sum(x * x for x in d[1:])) or 1.0
                    new.append((tuple(m + (x - m) * k for x, m in zip(p, mid[0])),
                                T.qnorm(T.qmul((math.cos(ang),) + tuple(math.sin(ang) * x / ln for x in d[1:]), mid[1])), s))
            else:
                return 0
            got = {a + i: mix(o, v, weight(a + i, sel)) for i, (o, v) in enumerate(zip(src, new))}
            self.dense(n, a, b)
            self.keys[n].update(got)
        return len(nis)

    def depth(self, n):
        k = 0
        while self.model.parents[n] is not None and self.model.parents[n] != n and k < 200:
            p = self.model.parents[n]
            if p in self.keys:
                k += 1
            n = p
        return k

    def close_loop(self):
        for d in self.keys.values():
            d[self.length] = d[min(d)]

    def resize(self, n):
        n = max(1, int(n))
        for ni in list(self.keys):
            d = self.keys[ni]
            if max(d) > n:
                last = self.at(ni, n)
                d = {f: v for f, v in d.items() if f < n}
                d[n] = last
                self.keys[ni] = d
        self.length = n

    def stretch(self, n):
        n = max(1, int(n))
        k = n / float(self.length)
        for ni, d in self.keys.items():
            self.keys[ni] = {int(round(f * k)): v for f, v in sorted(d.items())}
        self.length = n

    def from_sequence(self, q, step=1):
        m = self.model
        n = max(1, int(round(abs(q.end - q.start))))
        frames = list(range(0, n + 1, max(1, int(step))))
        if frames[-1] != n:
            frames.append(n)
        dirn = 1 if q.end >= q.start else -1
        self.base = m.pose(q.start)
        self.length = n
        self.keys = {}
        self.source = q.start
        for ni in m.key_of:
            vals = {f: tuple(tuple(float(x) for x in c) for c in m.stored(ni, q.start + dirn * f)) for f in frames}
            v0 = vals[0]
            if any(not (T.close(v[0], v0[0]) and T.same_turn(v[1], v0[1]) and T.close(v[2], v0[2])) for v in vals.values()):
                self.keys[ni] = vals
        return n

    def baked(self):
        return [self.pose(f, "straight" if self.mode == "blocking" and f == self.length else None) for f in range(self.length + 1)]

    def dump(self):
        import wr_hold as H
        return {"held": sorted(H.held(self.model)), "length": self.length, "mode": self.mode, "source": self.source, "names": self.model.names,
                "base": self.base, "keys": {str(n): {str(f): v for f, v in d.items()} for n, d in self.keys.items()}}

    def load(self, d):
        def val(v):
            return tuple(tuple(float(x) for x in p) for p in v)
        moved = None
        if list(d.get("names") or ()) != list(self.model.names):
            import wr_hold as H
            moved = H.carry(d.get("names") or [], set(d.get("held") or ()), [val(v) for v in d["base"]],
                            {int(n): {int(f): val(v) for f, v in k.items()} for n, k in d["keys"].items()}, self.model)
            if moved is None:
                raise ValueError("These keys were made for another model.")
        self.length, self.mode, self.source = int(d["length"]), d.get("mode") or "smooth", d.get("source")
        self.base = [val(v) for v in d["base"]]
        self.keys = {int(n): {int(f): val(v) for f, v in k.items()} for n, k in d["keys"].items()}
        if moved is not None:
            self.base, self.keys = moved


def weight(f, sel):
    lo, hi, fi, fo = sel
    if lo <= f <= hi:
        return 1.0
    if f < lo:
        t = 1.0 - (lo - f) / float(fi) if fi > 0 else 0.0
    else:
        t = 1.0 - (f - hi) / float(fo) if fo > 0 else 0.0
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def turned(model, pose, world, ni, rw):
    p = model.parents[ni]
    par = world[p] if p is not None and p != ni else np.eye(4)
    m = world[ni].copy()
    m[:3, :3] = m[:3, :3] @ rw
    q = T.split(m @ np.linalg.inv(par))[1]
    out = list(pose)
    out[ni] = (pose[ni][0], q, pose[ni][2])
    return out


def moved(model, pose, world, ni, delta):
    p = model.parents[ni]
    par = world[p] if p is not None and p != ni else np.eye(4)
    d = np.asarray(delta, dtype=float) @ np.linalg.inv(par[:3, :3])
    out = list(pose)
    out[ni] = (tuple(float(a + b) for a, b in zip(pose[ni][0], d)), pose[ni][1], pose[ni][2])
    return out


def trail(clip, ni, frames):
    m, up = clip.model, [ni]
    while m.parents[up[-1]] is not None and m.parents[up[-1]] != up[-1]:
        up.append(m.parents[up[-1]])
    out = []
    for f in frames:
        w = np.eye(4)
        for i in reversed(up):
            v = clip.at(i, f)
            mx = m.nodes[i].get("matrix")
            if m.key_of.get(i) is None and mx is not None and v == m.rest(i):
                w = np.asarray(mx, dtype=float).reshape(4, 4) @ w
            else:
                w = T.join(*v) @ w
        out.append(w[3, :3])
    return np.stack(out)


def limb(model, world, ni, n=2):
    out, cur, last = [], ni, world[ni][3, :3]
    size = max(np.ptp(np.stack([w[3, :3] for w in world]), axis=0).max(), 1e-6)
    while len(out) < n:
        p = model.parents[cur]
        if p is None or p == cur:
            break
        cur = p
        at = world[cur][3, :3]
        if cur in model.key_of and np.linalg.norm(at - last) > size * 0.01:
            out.append(cur)
            last = at
    return out


def reach(model, pose, ni, target, keep_turn=None, chain=None):
    world = model.world(pose)
    chain = chain or limb(model, world, ni)
    if not chain:
        return pose, []
    target = np.asarray(target, dtype=float)
    size = max(np.linalg.norm(world[chain[-1]][3, :3] - world[ni][3, :3]), 1e-6)
    if len(chain) == 2:
        up, low = world[chain[1]][3, :3], world[chain[0]][3, :3]
        end = world[ni][3, :3]
        a, b = np.linalg.norm(low - up), np.linalg.norm(end - low)
        to = target - up
        d = min(max(np.linalg.norm(to), abs(a - b) + 1e-4 * size, 1e-4 * size), (a + b) * 0.9995)
        n = np.cross(low - up, end - up)
        if np.linalg.norm(n) < 1e-6 * size * size:
            n = np.cross(end - up, world[chain[1]][0, :3])
        if np.linalg.norm(n) > 1e-12:
            now = end - low
            back = up - low
            have = math.atan2(np.linalg.norm(np.cross(back, now)), float(back @ now))
            want = math.acos(max(-1.0, min(1.0, (a * a + b * b - d * d) / (2 * a * b))))
            pose = turned(model, pose, world, chain[0], T.axis_rot(n, math.degrees(have - want)))
            world = model.world(pose)
            pose = turned(model, pose, world, chain[1], T.between(world[ni][3, :3] - up, to))
            world = model.world(pose)
    for _ in range(6):
        if np.linalg.norm(world[ni][3, :3] - target) < size * 1e-4:
            break
        for j in chain:
            c = world[j][3, :3]
            pose = turned(model, pose, world, j, T.between(world[ni][3, :3] - c, target - c))
            world = model.world(pose)
    touched = list(chain)
    if keep_turn is not None and ni in model.key_of:
        m = keep_turn.copy()
        p = model.parents[ni]
        q = T.split(m @ np.linalg.inv(world[p] if p is not None else np.eye(4)))[1]
        pose = list(pose)
        pose[ni] = (pose[ni][0], q, pose[ni][2])
        touched.append(ni)
    return pose, touched
