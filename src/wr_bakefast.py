import ctypes as C
import os
import threading
from array import array
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED

VERSION = 8
D3, D6 = C.c_double * 3, C.c_double * 6
_lib = None
_tried = False
OFF = False


class Cancelled(Exception):
    pass


class _Chart(C.Structure):
    _fields_ = [(n, C.c_int32) for n in ("x", "y", "w", "h", "pad", "page", "smooth", "map",
                                         "piece", "corner0", "corner1", "own0", "own1", "obj")] + [
        ("n", D3), ("o", D3), ("e1", D3), ("e2", D3),
        ("s0", C.c_double), ("s1", C.c_double), ("t0", C.c_double), ("t1", C.c_double)]


class _Map(C.Structure):
    _fields_ = [(n, C.c_int32) for n in ("tri0", "ntri", "cells", "bucket0", "has_n", "has_tn")]


class _Light(C.Structure):
    _fields_ = [("a", D3), ("col", D3), ("near", C.c_double), ("far", C.c_double),
                ("dir", C.c_int32), ("cast", C.c_int32), ("skip", C.c_void_p)]


class _Scene(C.Structure):
    _fields_ = [(n, C.c_void_p) for n in ("grid", "charts", "maps", "mtris", "bstart", "bitem", "pieces",
                                          "corners", "own", "lights")] + [
        ("nlights", C.c_int32), ("size", C.c_int32), ("soften", C.c_int32), ("shadows", C.c_int32),
        ("amb", D3), ("keep", C.c_double), ("scale", C.c_double), ("gap", C.c_double), ("spread", C.c_double), ("own_gap", C.c_double), ("pages", C.c_void_p)]


def lib():
    global _lib, _tried
    if OFF:
        return None
    if _tried:
        return _lib
    _tried = True
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wr_bakefast.dll")
    if os.name != "nt" or C.sizeof(C.c_void_p) != 8 or not os.path.isfile(path):
        return None
    try:
        d = C.CDLL(path)
        if d.wb_version() != VERSION:
            return None
        V, I = C.c_void_p, C.c_int32
        for name, res, args in (("wb_grid_new", V, [V, I, I]), ("wb_grid_free", None, [V]),
                                ("wb_scratch_new", V, [I]), ("wb_scratch_free", None, [V]),
                                ("wb_light", C.c_int64, [V, V, I, I, I]), ("wb_soften", I, [V, I]),
                                ("wb_rays", None, [V, V, V, I, V]),
                                ("wb_pack", I, [V, V, I, I, I, V, V])):
            f = getattr(d, name)
            f.restype, f.argtypes = res, args
        _lib = d
    except (OSError, AttributeError):
        _lib = None
    return _lib


def _ptr(a):
    return a.buffer_info()[0] if len(a) else None


class Grid(object):

    def __init__(self, d, tris, target=None):
        self.d, self.n = d, len(tris)
        flat = array("d", [c for t in tris for p in t for c in p])
        if target is None:
            target = max(32, min(160, int(round(1.6 * self.n ** 0.5))))
        self.p = d.wb_grid_new(_ptr(flat), self.n, target)
        if not self.p:
            raise MemoryError("not enough memory for the shadow grid")
        self._z = None

    def scratch(self):
        z = self.d.wb_scratch_new(self.n)
        if not z:
            raise MemoryError("not enough memory for the shadow test")
        return z

    def blocked(self, rays):
        if not rays:
            return []
        if self._z is None:
            self._z = self.scratch()
        flat = array("d", [c for o, v, m in rays for c in (o[0], o[1], o[2], v[0], v[1], v[2], m)])
        out = (C.c_uint8 * len(rays))()
        self.d.wb_rays(self.p, self._z, _ptr(flat), len(rays), out)
        return list(out)

    def ray_blocked(self, orig, direction, maxt, skip=None):
        return bool(self.blocked([(orig, direction, maxt)])[0])

    def __del__(self):
        d = self.d
        if self._z:
            d.wb_scratch_free(self._z)
        if self.p:
            d.wb_grid_free(self.p)
        self.p = self._z = None


def make_grid(tris):
    d = lib()
    if d is None or not tris:
        return None
    try:
        return Grid(d, tris)
    except MemoryError:
        return None


def pack(groups, size, max_pages):
    d = lib()
    if d is None:
        return None
    wh, start, flat = array("i"), array("i", [0]), []
    for g in groups:
        for c in sorted(g, key=lambda c: (-c.h, -c.w)):
            wh.append(c.w)
            wh.append(c.h)
            flat.append(c)
        start.append(len(flat))
    xy, page = array("i", bytes(8 * len(flat))), array("i", bytes(4 * len(flat)))
    n = d.wb_pack(_ptr(wh), _ptr(start), len(groups), size, max_pages, _ptr(xy), _ptr(page))
    if n:
        for i, c in enumerate(flat):
            c.x, c.y, c.page = xy[i * 2], xy[i * 2 + 1], page[i]
    return n


def light_pages(charts, objects, emitters, amb, keep, scale, size, soften, shadows, grid, pages, progress=None, gap=1e-4, pieces=(), spread=0.0, own_gap=0.0):
    d = lib()
    cs = (_Chart * len(charts))()
    maps, mtris = [], array("d")
    bstart, bitem, corners = array("i"), array("i"), array("d")
    pieces = array("i", pieces)
    own = array("d")
    ntri = 0
    for c, ch in zip(cs, charts):
        c.obj = ch.lit_index
        c.own0 = len(own) // 9
        for t in ch.own_tris(objects[ch.obj_index]):
            for p in t:
                own.extend(p)
        c.own1 = len(own) // 9
        c.x, c.y, c.w, c.h, c.pad, c.page, c.smooth = ch.x, ch.y, ch.w, ch.h, ch.pad, ch.page, int(bool(ch.smooth))
        c.n, c.o = tuple(ch.normal), tuple(ch.origin)
        c.e1, c.e2 = tuple(ch.e1), tuple(ch.e2)
        c.s0, c.s1, c.t0, c.t1 = ch.s0, ch.s1, ch.t0, ch.t1
        c.piece = ch.piece if len(pieces) else -1
        c.corner0 = len(corners) // 5
        if ch.smooth and ch.corner_n:
            for n, st in zip(ch.corner_n, ch.corner_st):
                corners.extend((n[0], n[1], n[2], st[0], st[1]))
        c.corner1 = len(corners) // 5
        c.map = -1
        tm = ch.tri_map
        if tm is None:
            continue
        tris, buckets, cells, vs, vn = tm[:5]
        tn = tm[5] if len(tm) > 5 else None
        c.map = len(maps)
        m = _Map(ntri, len(tris), cells, len(bstart), int(bool(tn is not None or vn)), int(tn is not None))
        maps.append(m)
        ntri += len(tris)
        for ti, (sa, sb, sc, a, b, e, fn) in enumerate(tris):
            mtris.extend((sa[0], sa[1], sb[0], sb[1], sc[0], sc[1]))
            for v in (a, b, e):
                mtris.extend(vs[v][:3])
            mtris.extend(fn)
            if tn is not None:
                for n in tn[ti]:
                    mtris.extend(n)
            elif vn:
                for v in (a, b, e):
                    mtris.extend(vn[v])
            else:
                mtris.extend((0.0,) * 9)
        for b in buckets:
            bstart.append(len(bitem))
            bitem.extend(b)
        bstart.append(len(bitem))
    ms = (_Map * max(1, len(maps)))(*maps)
    ls = (_Light * max(1, len(emitters)))()
    masks = []
    n_ids = max([len(objects)] + [ch.lit_index + 1 for ch in charts])
    for l, (kind, a, col, near, far, cast, miss) in zip(ls, emitters):
        if miss:
            masks.append((C.c_uint8 * n_ids)(*[i in miss for i in range(n_ids)]))
            l.skip = C.addressof(masks[-1])
        l.a, l.col, l.near, l.far = tuple(a), tuple(col), near, far
        l.dir, l.cast = {"directional": 1, "ambient": 2}.get(kind, 0), int(bool(cast))
    views = [(C.c_uint8 * len(p)).from_buffer(p) for p in pages]
    pp = (C.c_void_p * len(pages))(*[C.addressof(v) for v in views])
    sc = _Scene(grid.p if grid is not None else None, C.addressof(cs), C.addressof(ms), _ptr(mtris), _ptr(bstart),
                _ptr(bitem), _ptr(pieces), _ptr(corners), _ptr(own), C.addressof(ls), len(emitters), size, soften,
                int(bool(shadows)), D3(*amb), keep, scale, gap, spread, own_gap, C.addressof(pp))
    ref = C.byref(sc)

    jobs, cur, weight = [], [], 0
    left = [0] * len(charts)
    todo = sorted(range(len(charts)), key=lambda i: -charts[i].w * charts[i].h)
    total = float(sum(c.w * c.h for c in charts)) or 1.0
    chunk = max(1024, min(8192, int(total / 400)))
    for i in todo:
        ch = charts[i]
        rows = max(1, chunk // max(1, ch.w))
        for r in range(0, ch.h, rows):
            e = min(ch.h, r + rows)
            cur.append((i, r, e))
            left[i] += 1
            weight += (e - r) * ch.w
            if weight >= chunk:
                jobs.append((cur, weight))
                cur, weight = [], 0
    if cur:
        jobs.append((cur, weight))
    lock = threading.Lock()
    local = threading.local()
    marks = []
    stop = threading.Event()
    n_tris = grid.n if grid is not None else 0

    def work(job):
        z = getattr(local, "z", None)
        if z is None:
            z = local.z = d.wb_scratch_new(n_tris)
            if not z:
                raise MemoryError("not enough memory for the bake")
            with lock:
                marks.append(z)
        rays = 0
        for i, r, e in job[0]:
            if stop.is_set():
                break
            got = d.wb_light(ref, z, i, r, e)
            if got < 0:
                raise MemoryError("not enough memory for the bake")
            rays += got
            with lock:
                left[i] -= 1
                last = not left[i]
            if last and not d.wb_soften(ref, i):
                raise MemoryError("not enough memory for the bake")
        return rays, job[1]

    rays = 0
    done = 0.0
    pool = ThreadPoolExecutor(max(1, min(16, os.cpu_count() or 1)))
    try:
        going = {pool.submit(work, j) for j in jobs}
        while going:
            ready, going = wait(going, 0.05, FIRST_COMPLETED)
            for f in ready:
                n, w = f.result()
                rays += n
                done += w
            if progress:
                progress(min(len(charts), int(len(charts) * done / total)), len(charts))
    finally:
        stop.set()
        pool.shutdown(wait=True, cancel_futures=True)
        for z in marks:
            d.wb_scratch_free(z)
    return rays
