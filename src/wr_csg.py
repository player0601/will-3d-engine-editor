import sys

EPS = 1e-5
COPLANAR, FRONT, BACK, SPANNING = 0, 1, 2, 3

if sys.getrecursionlimit() < 20000:
    sys.setrecursionlimit(20000)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _lerp_v(a, b, t):
    pa, ua = a
    pb, ub = b
    return (tuple(pa[k] + (pb[k] - pa[k]) * t for k in range(3)),
            tuple(ua[k] + (ub[k] - ua[k]) * t for k in range(2)))


class Plane(object):
    __slots__ = ("n", "w")

    def __init__(self, n, w):
        self.n, self.w = n, w

    @staticmethod
    def from_points(a, b, c):
        n = _cross(_sub(b, a), _sub(c, a))
        l = _dot(n, n) ** 0.5
        if l < 1e-12:
            return None
        n = (n[0] / l, n[1] / l, n[2] / l)
        return Plane(n, _dot(n, a))

    def flipped(self):
        return Plane((-self.n[0], -self.n[1], -self.n[2]), -self.w)

    def split(self, poly, cfront, cback, front, back):
        ptype = 0
        types = []
        for p, _uv in poly.verts:
            t = _dot(self.n, p) - self.w
            k = BACK if t < -EPS else (FRONT if t > EPS else COPLANAR)
            ptype |= k
            types.append(k)
        if ptype == COPLANAR:
            (cfront if _dot(self.n, poly.plane.n) > 0 else cback).append(poly)
        elif ptype == FRONT:
            front.append(poly)
        elif ptype == BACK:
            back.append(poly)
        else:
            f, b = [], []
            n = len(poly.verts)
            for i in range(n):
                j = (i + 1) % n
                ti, tj = types[i], types[j]
                vi, vj = poly.verts[i], poly.verts[j]
                if ti != BACK:
                    f.append(vi)
                if ti != FRONT:
                    b.append(vi)
                if (ti | tj) == SPANNING:
                    d = _dot(self.n, _sub(vj[0], vi[0]))
                    t = (self.w - _dot(self.n, vi[0])) / d if abs(d) > 1e-12 else 0.0
                    v = _lerp_v(vi, vj, t)
                    f.append(v)
                    b.append(v)
            if len(f) >= 3:
                front.append(Polygon(f, poly.shared, poly.plane))
            if len(b) >= 3:
                back.append(Polygon(b, poly.shared, poly.plane))


class Polygon(object):
    __slots__ = ("verts", "shared", "plane")

    def __init__(self, verts, shared=None, plane=None):
        self.verts = verts
        self.shared = shared
        self.plane = plane or Plane.from_points(verts[0][0], verts[1][0], verts[2][0])

    def flipped(self):
        return Polygon(list(reversed(self.verts)), self.shared, self.plane.flipped())


class Node(object):
    __slots__ = ("plane", "front", "back", "polys")

    def __init__(self, polys=None):
        self.plane = None
        self.front = None
        self.back = None
        self.polys = []
        if polys:
            self.build(polys)

    def invert(self):
        stack = [self]
        while stack:
            nd = stack.pop()
            nd.polys = [p.flipped() for p in nd.polys]
            if nd.plane is not None:
                nd.plane = nd.plane.flipped()
            nd.front, nd.back = nd.back, nd.front
            for c in (nd.front, nd.back):
                if c is not None:
                    stack.append(c)

    def clip_polygons(self, polys):
        result = []
        stack = [(self, list(polys))]
        while stack:
            nd, ps = stack.pop()
            if nd.plane is None:
                result.extend(ps)
                continue
            f, b = [], []
            for p in ps:
                nd.plane.split(p, f, b, f, b)
            if nd.front is not None:
                stack.append((nd.front, f))
            else:
                result.extend(f)
            if nd.back is not None:
                stack.append((nd.back, b))
        return result

    def clip_to(self, bsp):
        stack = [self]
        while stack:
            nd = stack.pop()
            nd.polys = bsp.clip_polygons(nd.polys)
            for c in (nd.front, nd.back):
                if c is not None:
                    stack.append(c)

    def all_polygons(self):
        out = []
        stack = [self]
        while stack:
            nd = stack.pop()
            out.extend(nd.polys)
            for c in (nd.front, nd.back):
                if c is not None:
                    stack.append(c)
        return out

    def build(self, polys):
        work = [(self, list(polys))]
        while work:
            nd, ps = work.pop()
            if not ps:
                continue
            if nd.plane is None:
                nd.plane = ps[0].plane
            f, b = [], []
            for p in ps:
                nd.plane.split(p, nd.polys, nd.polys, f, b)
            if f:
                if nd.front is None:
                    nd.front = Node()
                work.append((nd.front, f))
            if b:
                if nd.back is None:
                    nd.back = Node()
                work.append((nd.back, b))


def union(a, b):
    a, b = Node(a), Node(b)
    a.clip_to(b)
    b.clip_to(a)
    b.invert()
    b.clip_to(a)
    b.invert()
    a.build(b.all_polygons())
    return a.all_polygons()


def subtract(a, b):
    a, b = Node(a), Node(b)
    a.invert()
    a.clip_to(b)
    b.clip_to(a)
    b.invert()
    b.clip_to(a)
    b.invert()
    a.build(b.all_polygons())
    a.invert()
    return a.all_polygons()


def intersect(a, b):
    a, b = Node(a), Node(b)
    a.invert()
    b.clip_to(a)
    b.invert()
    a.clip_to(b)
    b.clip_to(a)
    a.build(b.all_polygons())
    a.invert()
    return a.all_polygons()


def from_object(o, tag=None):
    pool = o.uv_points or [(0.0, 0.0)]
    ft = o.face_tex_ids or []
    base = o.global_tex_id if o.global_tex_id is not None else o.tex_id
    out = []
    for fi, f in enumerate(o.faces):
        if max(f[:3]) >= len(o.verts):
            continue
        uv = tuple(f[3:6]) if len(f) >= 6 else (0, 0, 0)
        vs = []
        for k in range(3):
            u = pool[uv[k]] if 0 <= uv[k] < len(pool) else (0.0, 0.0)
            vs.append((tuple(o.verts[f[k]]), (float(u[0]), float(u[1]))))
        pl = Plane.from_points(vs[0][0], vs[1][0], vs[2][0])
        if pl is None:
            continue
        tex = ft[fi] if fi < len(ft) and ft[fi] is not None else base
        out.append(Polygon(vs, (tag, tex), pl))
    return out


def to_mesh(polys):
    verts, faces, uvs, tex, src = [], [], [], [], []
    for p in polys:
        idx = []
        for pos, uv in p.verts:
            idx.append(len(verts))
            verts.append(pos)
            uvs.append(uv)
        for k in range(1, len(idx) - 1):
            a, b, c = idx[0], idx[k], idx[k + 1]
            faces.append((a, b, c, a, b, c))
            tex.append(p.shared[1] if p.shared else None)
            src.append(p.shared[0] if p.shared else None)
    return verts, faces, uvs, tex, src
