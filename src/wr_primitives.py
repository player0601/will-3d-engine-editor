import math


class _Mesh(object):

    def __init__(self):
        self.v = []
        self.f = []

    def vert(self, p):
        self.v.append((float(p[0]), float(p[1]), float(p[2])))
        return len(self.v) - 1

    def tri(self, a, b, c, out):
        pa, pb, pc = self.v[a], self.v[b], self.v[c]
        u = (pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2])
        w = (pc[0] - pa[0], pc[1] - pa[1], pc[2] - pa[2])
        n = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
        if n[0] * out[0] + n[1] * out[1] + n[2] * out[2] < 0:
            b, c = c, b
        self.f.append((a, b, c))

    def quad(self, a, b, c, d, out):
        self.tri(a, b, c, out)
        self.tri(a, c, d, out)

    def box(self, x0, x1, y0, y1, z0, z1):
        p = [self.vert((x, y, z)) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
        def i(x, y, z):
            return p[z * 4 + y * 2 + x]
        self.quad(i(0, 0, 0), i(1, 0, 0), i(1, 1, 0), i(0, 1, 0), (0, 0, -1))
        self.quad(i(0, 0, 1), i(1, 0, 1), i(1, 1, 1), i(0, 1, 1), (0, 0, 1))
        self.quad(i(0, 0, 0), i(0, 1, 0), i(0, 1, 1), i(0, 0, 1), (-1, 0, 0))
        self.quad(i(1, 0, 0), i(1, 1, 0), i(1, 1, 1), i(1, 0, 1), (1, 0, 0))
        self.quad(i(0, 0, 0), i(1, 0, 0), i(1, 0, 1), i(0, 0, 1), (0, -1, 0))
        self.quad(i(0, 1, 0), i(1, 1, 0), i(1, 1, 1), i(0, 1, 1), (0, 1, 0))


def _ring(m, r, y, sides, a0=0.0, a1=None):
    full = a1 is None
    a1 = 2.0 * math.pi if full else a1
    n = sides if full else sides + 1
    out = []
    for i in range(n):
        a = a0 + (a1 - a0) * i / sides
        out.append(m.vert((r * math.cos(a), y, r * math.sin(a))))
    return out


def _radial(m, i):
    p = m.v[i]
    return (p[0], 0.0, p[2])


def box(w=4.0, h=4.0, d=4.0):
    m = _Mesh()
    m.box(-w / 2, w / 2, 0.0, h, -d / 2, d / 2)
    return m


def cylinder(r=2.0, h=4.0, sides=16, caps=True):
    m = _Mesh()
    b = _ring(m, r, 0.0, sides)
    t = _ring(m, r, h, sides)
    for i in range(sides):
        j = (i + 1) % sides
        mid = m.v[b[i]][0] + m.v[b[j]][0], 0.0, m.v[b[i]][2] + m.v[b[j]][2]
        m.quad(b[i], b[j], t[j], t[i], mid)
    if caps:
        cb, ct = m.vert((0, 0, 0)), m.vert((0, h, 0))
        for i in range(sides):
            j = (i + 1) % sides
            m.tri(cb, b[i], b[j], (0, -1, 0))
            m.tri(ct, t[i], t[j], (0, 1, 0))
    return m


def cone(r=2.0, h=4.0, sides=16):
    m = _Mesh()
    b = _ring(m, r, 0.0, sides)
    top, cb = m.vert((0, h, 0)), m.vert((0, 0, 0))
    for i in range(sides):
        j = (i + 1) % sides
        mid = (m.v[b[i]][0] + m.v[b[j]][0], r * 0.5, m.v[b[i]][2] + m.v[b[j]][2])
        m.tri(b[i], b[j], top, mid)
        m.tri(cb, b[i], b[j], (0, -1, 0))
    return m


def tube(r=4.0, wall=0.5, h=4.0, sides=16, degrees=360.0):
    m = _Mesh()
    ri = max(0.01, r - wall)
    full = degrees >= 359.999
    a1 = None if full else math.radians(degrees)
    ob, ot = _ring(m, r, 0.0, sides, 0.0, a1), _ring(m, r, h, sides, 0.0, a1)
    ib, it = _ring(m, ri, 0.0, sides, 0.0, a1), _ring(m, ri, h, sides, 0.0, a1)
    n = sides if full else sides
    for i in range(n):
        j = (i + 1) % len(ob)
        mid = (m.v[ob[i]][0] + m.v[ob[j]][0], 0.0, m.v[ob[i]][2] + m.v[ob[j]][2])
        m.quad(ob[i], ob[j], ot[j], ot[i], mid)
        m.quad(ib[i], ib[j], it[j], it[i], (-mid[0], 0.0, -mid[2]))
        m.quad(ot[i], ot[j], it[j], it[i], (0, 1, 0))
        m.quad(ob[i], ob[j], ib[j], ib[i], (0, -1, 0))
    if not full:
        for k, sgn in ((0, -1), (len(ob) - 1, 1)):
            a = math.radians(degrees) if k else 0.0
            out = (-math.sin(a) * sgn, 0.0, math.cos(a) * sgn)
            m.quad(ob[k], ot[k], it[k], ib[k], out)
    return m


def battlements(r=4.0, wall=0.6, h=1.0, merlons=8, merlon_h=1.0, gap=0.45):
    m = tube(r, wall, h, max(8, merlons * 4))
    step = 2.0 * math.pi / merlons
    ri = r - wall
    for k in range(merlons):
        a0 = k * step
        a1 = a0 + step * (1.0 - gap)
        seg = 3
        ob = [m.vert((r * math.cos(a0 + (a1 - a0) * i / seg), h, r * math.sin(a0 + (a1 - a0) * i / seg))) for i in range(seg + 1)]
        ot = [m.vert((m.v[x][0], h + merlon_h, m.v[x][2])) for x in ob]
        ib = [m.vert((ri * math.cos(a0 + (a1 - a0) * i / seg), h, ri * math.sin(a0 + (a1 - a0) * i / seg))) for i in range(seg + 1)]
        it = [m.vert((m.v[x][0], h + merlon_h, m.v[x][2])) for x in ib]
        for i in range(seg):
            mid = (m.v[ob[i]][0] + m.v[ob[i + 1]][0], 0.0, m.v[ob[i]][2] + m.v[ob[i + 1]][2])
            m.quad(ob[i], ob[i + 1], ot[i + 1], ot[i], mid)
            m.quad(ib[i], ib[i + 1], it[i + 1], it[i], (-mid[0], 0.0, -mid[2]))
            m.quad(ot[i], ot[i + 1], it[i + 1], it[i], (0, 1, 0))
        for i, a, sgn in ((0, a0, -1), (seg, a1, 1)):
            out = (-math.sin(a) * sgn, 0.0, math.cos(a) * sgn)
            m.quad(ob[i], ot[i], it[i], ib[i], out)
    return m


def stairs(width=4.0, height=4.0, depth=6.0, steps=8):
    m = _Mesh()
    sh, sd = height / steps, depth / steps
    for k in range(steps):
        m.box(-width / 2, width / 2, 0.0, sh * (k + 1), sd * k, sd * (k + 1))
    return m


def spiral_stairs(r=4.0, inner=0.6, height=8.0, steps=16, turns=1.0, thickness=0.3):
    m = _Mesh()
    sh = height / steps
    da = 2.0 * math.pi * turns / steps
    for k in range(steps):
        a0, a1 = k * da, (k + 1) * da
        y1 = sh * (k + 1)
        y0 = max(0.0, y1 - max(thickness, sh))
        pts = []
        for rr in (inner, r):
            for a in (a0, a1):
                pts.append((rr * math.cos(a), rr * math.sin(a)))
        lo = [m.vert((x, y0, z)) for x, z in pts]
        hi = [m.vert((x, y1, z)) for x, z in pts]
        mid0 = (math.cos(a0 - math.pi / 2), 0, math.sin(a0 - math.pi / 2))
        mid1 = (math.cos(a1 + math.pi / 2), 0, math.sin(a1 + math.pi / 2))
        am = (a0 + a1) / 2
        m.quad(hi[0], hi[1], hi[3], hi[2], (0, 1, 0))
        m.quad(lo[0], lo[1], lo[3], lo[2], (0, -1, 0))
        m.quad(lo[2], lo[3], hi[3], hi[2], (math.cos(am), 0, math.sin(am)))
        m.quad(lo[0], lo[1], hi[1], hi[0], (-math.cos(am), 0, -math.sin(am)))
        m.quad(lo[0], lo[2], hi[2], hi[0], mid0)
        m.quad(lo[1], lo[3], hi[3], hi[1], mid1)
    if inner > 0.05:
        c = cylinder(inner, height, 12, True)
        base = len(m.v)
        m.v.extend(c.v)
        m.f.extend(tuple(base + i for i in f) for f in c.f)
    return m


def arch(width=4.0, height=5.0, thickness=0.8, depth=1.0, segments=10):
    m = _Mesh()
    r = width / 2.0
    spring = max(0.0, height - r)
    ro = r + thickness
    z0, z1 = -depth / 2, depth / 2
    m.box(-ro, -r, 0.0, spring, z0, z1)
    m.box(r, ro, 0.0, spring, z0, z1)
    for k in range(segments):
        a0 = math.pi * k / segments
        a1 = math.pi * (k + 1) / segments
        pi = [(r * math.cos(a), spring + r * math.sin(a)) for a in (a0, a1)]
        po = [(ro * math.cos(a), spring + ro * math.sin(a)) for a in (a0, a1)]
        f = [m.vert((x, y, z0)) for x, y in pi + po]
        b = [m.vert((x, y, z1)) for x, y in pi + po]
        am = (a0 + a1) / 2
        rad = (math.cos(am), math.sin(am), 0)
        m.quad(f[2], f[3], b[3], b[2], rad)
        m.quad(f[0], f[1], b[1], b[0], (-rad[0], -rad[1], 0))
        m.quad(f[0], f[1], f[3], f[2], (0, 0, -1))
        m.quad(b[0], b[1], b[3], b[2], (0, 0, 1))
    return m


def sphere(r=2.0, stacks=10, slices=16):
    m = _Mesh()
    rows = []
    for st in range(stacks + 1):
        phi = math.pi * st / stacks
        y = r * math.cos(phi) + r
        rr = r * math.sin(phi)
        rows.append([m.vert((rr * math.cos(2 * math.pi * sl / slices), y, rr * math.sin(2 * math.pi * sl / slices)))
                     for sl in range(slices)])
    for st in range(stacks):
        for sl in range(slices):
            n = (sl + 1) % slices
            a, b, c, d = rows[st][sl], rows[st][n], rows[st + 1][n], rows[st + 1][sl]
            ctr = [sum(m.v[i][k] for i in (a, b, c, d)) / 4 for k in range(3)]
            out = (ctr[0], ctr[1] - r, ctr[2])
            if st == 0:
                m.tri(a, c, d, out)
            elif st == stacks - 1:
                m.tri(a, b, c, out)
            else:
                m.quad(a, b, c, d, out)
    return m


def plane(w=8.0, d=8.0, cuts=1):
    m = _Mesh()
    n = max(1, int(cuts))
    g = [[m.vert((-w / 2 + w * i / n, 0.0, -d / 2 + d * j / n)) for i in range(n + 1)] for j in range(n + 1)]
    for j in range(n):
        for i in range(n):
            m.quad(g[j][i], g[j][i + 1], g[j + 1][i + 1], g[j + 1][i], (0, 1, 0))
    return m


KINDS = {
    "box": (box, [("w", "Width", 4.0), ("h", "Height", 4.0), ("d", "Depth", 4.0)]),
    "plane": (plane, [("w", "Width", 8.0), ("d", "Depth", 8.0), ("cuts", "Cuts per side", 1)]),
    "cylinder": (cylinder, [("r", "Radius", 2.0), ("h", "Height", 4.0), ("sides", "Sides", 16)]),
    "cone": (cone, [("r", "Radius", 2.0), ("h", "Height", 4.0), ("sides", "Sides", 16)]),
    "sphere": (sphere, [("r", "Radius", 2.0), ("stacks", "Rings", 10), ("slices", "Segments", 16)]),
    "tube": (tube, [("r", "Outer radius", 4.0), ("wall", "Wall thickness", 0.5), ("h", "Height", 4.0),
                    ("sides", "Sides", 16), ("degrees", "Sweep (degrees)", 360.0)]),
    "battlements": (battlements, [("r", "Outer radius", 4.0), ("wall", "Wall thickness", 0.6),
                                  ("h", "Wall height", 1.0), ("merlons", "Merlons", 8),
                                  ("merlon_h", "Merlon height", 1.0), ("gap", "Gap (0-1)", 0.45)]),
    "stairs": (stairs, [("width", "Width", 4.0), ("height", "Height", 4.0), ("depth", "Depth", 6.0),
                        ("steps", "Steps", 8)]),
    "spiral stairs": (spiral_stairs, [("r", "Radius", 4.0), ("inner", "Centre post radius", 0.6),
                                      ("height", "Height", 8.0), ("steps", "Steps", 16),
                                      ("turns", "Turns", 1.0), ("thickness", "Step thickness", 0.3)]),
    "arch": (arch, [("width", "Opening width", 4.0), ("height", "Opening height", 5.0),
                    ("thickness", "Frame thickness", 0.8), ("depth", "Depth", 1.0),
                    ("segments", "Curve segments", 10)]),
}


def build(kind, **kw):
    fn, params = KINDS[kind]
    args = {}
    for key, _label, dflt in params:
        v = kw.get(key, dflt)
        args[key] = int(v) if isinstance(dflt, int) else float(v)
    m = fn(**args)
    return m.v, m.f
