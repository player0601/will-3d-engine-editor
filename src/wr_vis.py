import ctypes
import re

import numpy as np

import wr_bakefast as BF

MAX_LINKS = 0x13
MAX_ROOMS = 100
MAX_NAME = 0x3F
SECTION = re.compile(r"^\s*\[\s*([^\]]+?)\s*\]")


def lines_of(script, section):
    cur, out = None, []
    for i, line in enumerate((script or "").splitlines()):
        m = SECTION.match(line)
        if m:
            cur = m.group(1).upper()
        elif cur == section and "=" in line.split("//")[0]:
            k, v = line.split("//")[0].split("=", 1)
            out.append((i, k.strip().lower(), v.strip().strip('"').strip()))
    return out


def value(script, section, key):
    for _i, k, v in lines_of(script, section):
        if k == key:
            return v
    return None


def number(text, default=0.0):
    m = re.match(r"\s*[-+]?(\d+\.?\d*|\.\d+)", text or "")
    return float(m.group(0)) if m else default


def height_of(script):
    return number(value(script, "DOMAIN", "height"))


def series(script, stem):
    got = {k: v for _i, k, v in lines_of(script, "DOM_VIS")}
    out = []
    while True:
        k = stem if not out else "%s_%d" % (stem, len(out))
        if not got.get(k):
            return out
        out.append(got[k])


def links(script):
    return series(script, "vis")


def set_links(script, names):
    keep, cur = [], None
    for line in (script or "").splitlines():
        m = SECTION.match(line)
        if m:
            cur = m.group(1).upper()
        if cur == "DOM_VIS" and re.match(r"^\s*vis(_\d+)?\s*=", line, re.I):
            continue
        keep.append(line)
    new = ['vis%s = "%s"' % ("" if i == 0 else "_%d" % i, n) for i, n in enumerate(names)]
    at = next((i for i, l in enumerate(keep) if SECTION.match(l) and SECTION.match(l).group(1).upper() == "DOM_VIS"),
              None)
    if at is None:
        while keep and not keep[-1].strip():
            keep.pop()
        if new:
            keep += ([""] if keep else []) + ["[DOM_VIS]"] + new
    else:
        keep[at + 1:at + 1] = new
    return "\n".join(keep).strip() + "\n"


def is_room(o):
    return "&dom_vis" in (o.name or "") and bool(o.faces) and bool(o.verts)


class Room(object):

    def __init__(self, o):
        self.o, self.name = o, o.name
        v = np.asarray(o.verts, dtype=np.float64)
        f = np.asarray([t[:3] for t in o.faces], dtype=np.int64)
        self.tri = v[f][:, :, [0, 2]]
        y, h = float(v[0][1]), height_of(o.script)
        self.y0, self.y1 = (y, y + h) if h > 0 else (y + h, y) if h < 0 else (y - 1e-6, 1e9)
        used = v[np.unique(f)]
        self.lo = np.array([used[:, 0].min(), used[:, 2].min()])
        self.hi = np.array([used[:, 0].max(), used[:, 2].max()])
        self.exact = (value(o.script, "DOMAIN", "isexactincl") or "").lower() in ("1", "yes", "true", "on")
        self.vis, self.nvis = links(o.script), series(o.script, "nvis")
        a, b, c = self.tri[:, 0], self.tri[:, 1], self.tri[:, 2]
        self.area = np.abs((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])) / 2.0

    def holds(self, p):
        p = np.asarray(p, dtype=np.float64).reshape(-1, 3)
        out = np.zeros(len(p), dtype=bool)
        q = np.flatnonzero((p[:, 1] >= self.y0) & (p[:, 1] <= self.y1) & (p[:, 0] >= self.lo[0]) & (p[:, 0] <= self.hi[0])
                           & (p[:, 2] >= self.lo[1]) & (p[:, 2] <= self.hi[1]))
        for t in self.tri:
            if not len(q):
                break
            x, z = p[q, 0], p[q, 2]
            s = [(t[(k + 1) % 3][0] - t[k][0]) * (z - t[k][1]) - (t[(k + 1) % 3][1] - t[k][1]) * (x - t[k][0])
                 for k in range(3)]
            hit = ((s[0] >= -1e-6) & (s[1] >= -1e-6) & (s[2] >= -1e-6)) | (
                (s[0] <= 1e-6) & (s[1] <= 1e-6) & (s[2] <= 1e-6))
            out[q[hit]] = True
            q = q[~hit]
        return out

    def spots(self, rng, n, top):
        w = self.area / max(1e-12, self.area.sum())
        t = self.tri[rng.choice(len(self.tri), n, p=w)]
        a, b = np.sqrt(rng.random(n)), rng.random(n)
        xz = t[:, 0] * (1 - a)[:, None] + t[:, 1] * (a * (1 - b))[:, None] + t[:, 2] * (a * b)[:, None]
        hi = min(self.y1, top)
        low = np.minimum(self.y0 + 3.5, hi)
        y = np.where(rng.random(n) < 0.5, self.y0 + rng.random(n) * (low - self.y0),
                     self.y0 + rng.random(n) * max(0.0, hi - self.y0))
        return np.column_stack((xz[:, 0], y, xz[:, 1]))


def shown(rooms, inside):
    index = {r.name.lower(): i for i, r in reversed(list(enumerate(rooms)))}
    subs, marked = [], set()
    for r in rooms:
        got = []
        for names, hide in ((r.vis, False), (r.nvis, True)):
            for n in names:
                k = index.get(n.lower())
                if k is None or len(got) >= MAX_LINKS:
                    break
                got.append(k)
                if hide:
                    marked.add(k)
        subs.append(got)
    show, hide = set(), set()
    for i in inside:
        show.add(i)
        for k in subs[i]:
            (hide if k in marked else show).add(k)
    return show, hide


class World(object):

    def __init__(self, doc, app=None):
        self.doc = doc
        self.rooms = [Room(o) for o in doc.objects if is_room(o)]
        self.objects = list(doc.objects)
        self.actors = [a for a in (doc.actor_meshes or ()) if a.verts]
        n = len(self.objects)
        self.always = np.array([o.is_domain or not o.verts or bool(getattr(o, "helper", False)) or "&vis" in o.name
                                for o in self.objects], dtype=bool) if n else np.zeros(0, bool)
        self.inside = self._members([o.verts for o in self.objects], self.always)
        lone = np.array(["&vis" in (a.node or "") for a in self.actors], dtype=bool)
        self.a_always = lone if len(lone) else np.zeros(0, bool)
        self.a_inside = self._members([a.verts for a in self.actors], self.a_always)

    def _members(self, lists, skip):
        out = np.zeros((len(self.rooms), len(lists)), dtype=bool)
        rows = [i for i in range(len(lists)) if not skip[i]]
        if not rows or not self.rooms:
            return out
        size = np.array([len(lists[i]) for i in rows])
        p = np.concatenate([np.asarray(lists[i], dtype=np.float64).reshape(-1, 3) for i in rows])
        home = np.repeat(np.array(rows), size)
        for k, r in enumerate(self.rooms):
            got = r.holds(p)
            if r.exact:
                out[k, rows] = np.bincount(home, weights=got, minlength=len(lists))[rows] == size
            else:
                out[k, home[got]] = True
        return out

    def at(self, eye):
        return [i for i, r in enumerate(self.rooms) if r.holds(eye)[0]]

    def drawn(self, eye):
        show, hide = shown(self.rooms, self.at(eye))
        out = []
        for table, always in ((self.inside, self.always), (self.a_inside, self.a_always)):
            on = table[list(show)].any(axis=0) if show else np.zeros(table.shape[1], bool)
            if hide:
                on &= ~table[list(hide)].any(axis=0)
            out.append(on | always)
        return out

    def lost(self):
        if not self.rooms:
            return []
        return [self.objects[i] for i in np.flatnonzero(~self.inside.any(axis=0) & ~self.always)]


def floors(doc, limit=6000, seed=3):
    p, w = [], []
    for o in doc.objects:
        if o.is_domain or getattr(o, "helper", False) or not o.faces or not o.verts or not getattr(o, "collide", True):
            continue
        v = np.asarray(o.verts, dtype=np.float64)
        f = np.asarray([t[:3] for t in o.faces], dtype=np.int64)
        t = v[f]
        n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        s = np.linalg.norm(n, axis=1)
        up = (n[:, 1] > 0.7 * s) & (s > 1e-9)
        p.append(t[up])
        w.append(s[up])
    if not p or not sum(len(x) for x in p):
        return np.zeros((0, 3))
    t, w = np.concatenate(p), np.concatenate(w)
    rng = np.random.default_rng(seed)
    n = min(limit, max(500, len(t) * 4))
    t = t[rng.choice(len(t), n, p=w / w.sum())]
    a, b = np.sqrt(rng.random(n))[:, None], rng.random(n)[:, None]
    q = t[:, 0] * (1 - a) + t[:, 1] * (a * (1 - b)) + t[:, 2] * (a * b)
    q[:, 1] += 1.6
    return q


class Sight(object):

    def __init__(self, tris):
        self.grid = BF.make_grid(tris)
        self.z = self.grid.scratch() if self.grid else None

    def open(self, a, b):
        d = b - a
        n = np.linalg.norm(d, axis=1)
        ok = n > 1e-6
        rays = np.ascontiguousarray(np.column_stack((a, d / np.maximum(n, 1e-9)[:, None], n - 0.05)))
        out = np.zeros(len(a), dtype=np.uint8)
        self.grid.d.wb_rays(self.grid.p, self.z, rays.ctypes.data_as(ctypes.c_void_p), len(a),
                            out.ctypes.data_as(ctypes.c_void_p))
        return (out == 0) & ok

    def close(self):
        if self.z:
            self.grid.d.wb_scratch_free(self.z)
            self.z = None


def walls(doc, solid=None):
    out = []
    for o in doc.objects:
        n = (o.name or "").lower()
        if o.is_domain or getattr(o, "helper", False) or not o.faces or not o.verts:
            continue
        if "&tr" in n or "&h" in n or (solid and not solid(o)):
            continue
        v = o.verts
        out += [(v[f[0]], v[f[1]], v[f[2]]) for f in o.faces]
    return out


def find_links(world, tris, step=None, tries=12, batch=300, seed=11):
    rooms, n = world.rooms, len(world.rooms)
    if n < 2:
        return [[] for _ in rooms], []
    if not tris:
        return None, []
    s = Sight(tris)
    if s.grid is None:
        return None, []
    top = max(p[1] for t in tris for p in t) + 2.0
    rng = np.random.default_rng(seed)
    pool = batch * tries
    ground = floors(world.doc, 40000)
    spots, eyes = [], []
    for r in rooms:
        got = ground[r.holds(ground)] if len(ground) else ground
        if len(got) < 3:
            got = r.spots(rng, pool, top)
            got[:, 1] = np.minimum(np.maximum(got[:, 1], r.y0 + 0.7), max(r.y0, min(r.y1, top) - 0.05))
            spots.append(got)
            eyes.append(got)
            continue
        got = got[rng.integers(len(got), size=pool)]
        low = got.copy()
        low[:, 1] -= 1.5
        up = low.copy()
        up[:, 1] += np.where(rng.random(pool) < 0.8, 1.0 + 2.0 * rng.random(pool), 6.0 * rng.random(pool) + 0.3)
        ok = s.open(low, up + (0.0, 0.25, 0.0)) & r.holds(up)
        eyes.append(np.where(ok[:, None], up, got))
        spots.append(np.where((rng.random(pool) < 0.5)[:, None], low + (0.0, 0.3, 0.0), got))
    verts = []
    for i in range(n):
        own = np.flatnonzero(world.inside[i])
        verts.append((own, [np.asarray(world.objects[k].verts, dtype=np.float64) for k in own]))
    hits = np.zeros((n, n))

    def things(i, other):
        own, vs = verts[i]
        got = [v for k, v in zip(own, vs) if not world.inside[other, k]]
        if not got:
            return None
        got = np.concatenate(got)
        got = got[rooms[i].holds(got)]
        return got if len(got) else None

    try:
        done, total = 0, n * (n - 1) // 2
        for i in range(n):
            for j in range(i + 1, n):
                if step:
                    step(done / float(total), "%s and %s" % (rooms[i].name, rooms[j].name))
                done += 1
                far = {k: things(k, i + j - k) for k in (i, j)}
                for t in range(tries):
                    cut = slice(t * batch, (t + 1) * batch)
                    seen = 0
                    for a, b in ((i, j), (j, i)):
                        eye, to = eyes[a][cut], spots[b][(rng.integers(tries) * batch) + np.arange(batch)]
                        if far[b] is not None:
                            half = batch // 2
                            to = to.copy()
                            to[:half] = far[b][rng.integers(len(far[b]), size=half)]
                        seen += int(s.open(eye, to).sum())
                    if seen:
                        hits[i, j] = hits[j, i] = seen / float(t + 1)
                        break
    finally:
        s.close()
    out, cut = [], []
    for i in range(n):
        got = sorted((j for j in range(n) if hits[i, j] > 0), key=lambda j: -hits[i, j])
        room = MAX_LINKS - len(rooms[i].nvis)
        if len(got) > room:
            cut.append((rooms[i].name, len(got) - room))
            got = got[:room]
        out.append(sorted(got))
    return out, cut


def box_of(entities):
    pts = [p for e in entities for p in (getattr(e, "verts", None) or ())]
    if not pts:
        return None
    a = np.asarray(pts, dtype=np.float64)
    return a.min(axis=0), a.max(axis=0)


def problems(world):
    doc, rooms, out = world.doc, world.rooms, []
    if not rooms:
        return out
    known = {r.name.lower() for r in rooms}
    twice = {n for n in known if sum(r.name.lower() == n for r in rooms) > 1}
    if len(rooms) > MAX_ROOMS:
        out.append((None, "%d rooms: the game only uses the first %d." % (len(rooms), MAX_ROOMS)))
    for r in rooms:
        for n in r.vis + r.nvis:
            if n.lower() not in known:
                out.append((r.o, "%s: there is no room called %s. The game stops reading the list there." % (r.name, n)))
                break
        if len(r.vis) + len(r.nvis) > MAX_LINKS:
            out.append((r.o, "%s: more than %d links, the rest are ignored." % (r.name, MAX_LINKS)))
        if r.name.lower() in twice:
            out.append((r.o, "%s: two rooms have this name." % r.name))
        if len(r.name) > MAX_NAME:
            out.append((r.o, "%s: the name is too long." % r.name))
        keys = {k for _i, k, _v in lines_of(r.o.script, "DOMAIN")}
        odd = sorted(k for k in keys if k.startswith("he") and k != "height")
        if odd and "height" not in keys:
            out.append((r.o, "%s: it says %s where height belongs, so the game gives it no ceiling." % (r.name, odd[0])))
        ys = [p[1] for p in r.o.verts]
        if max(ys) - min(ys) > 0.3:
            out.append((r.o, "%s: its floor is not flat." % r.name))
    return out
