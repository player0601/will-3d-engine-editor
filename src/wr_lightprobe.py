
import math

PAGE_GRID = 64

CELL = 8.0

MAX_DROP = 50.0

CHAR_LIGHT_GAMMA = 0.5

UP_MIN = 0.5


def _tri_normal_y(a, b, c):
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx = uy * vz - uz * vy
    ny = uz * vx - ux * vz
    nz = ux * vy - uy * vx
    n = math.sqrt(nx * nx + ny * ny + nz * nz)
    return (ny / n) if n > 1e-12 else 0.0


def _bary_xz(p, a, b, c):
    x0, z0 = c[0] - a[0], c[2] - a[2]
    x1, z1 = b[0] - a[0], b[2] - a[2]
    x2, z2 = p[0] - a[0], p[1] - a[2]
    d00 = x0 * x0 + z0 * z0
    d01 = x0 * x1 + z0 * z1
    d11 = x1 * x1 + z1 * z1
    d20 = x2 * x0 + z2 * z0
    d21 = x2 * x1 + z2 * z1
    den = d00 * d11 - d01 * d01
    if abs(den) < 1e-12:
        return None
    v = (d11 * d20 - d01 * d21) / den
    w = (d00 * d21 - d01 * d20) / den
    if v < -1e-4 or w < -1e-4 or v + w > 1.0001:
        return None
    return (1.0 - v - w, w, v)


class PageGrid(object):

    __slots__ = ("n", "w", "h", "px")

    def __init__(self, image, n=PAGE_GRID):
        self.n = n
        self.px = None
        self.w = self.h = 0
        if image is None:
            return
        try:
            im = image.convert("RGB")
            self.w, self.h = im.size
            self.px = im.tobytes()
        except Exception:
            self.px = None

    def at(self, u, v):
        if not self.px:
            return None
        w, h = self.w, self.h
        u = u - math.floor(u) if (u < 0.0 or u > 1.0) else u
        v = v - math.floor(v) if (v < 0.0 or v > 1.0) else v
        i = int(u * w)
        j = int(v * h)
        i = 0 if i < 0 else (w - 1 if i >= w else i)
        j = 0 if j < 0 else (h - 1 if j >= h else j)
        k = (j * w + i) * 3
        px = self.px
        return (px[k] / 255.0, px[k + 1] / 255.0, px[k + 2] / 255.0)

    def mean_samples(self, step=64):
        if not self.px:
            return []
        out = []
        px = self.px
        for k in range(0, len(px) - 2, 3 * step):
            out.append((px[k] + px[k + 1] + px[k + 2]) / 765.0)
        return out


class LightProbe(object):

    __slots__ = ("cells", "pages", "tris", "built", "gain")

    def __init__(self):
        self.cells = {}
        self.pages = {}
        self.tris = []
        self.built = False
        self.gain = 1.0


    def add_mesh(self, verts, faces, lm_uv_points, lm_face_uvs, page):
        if not verts or not faces or not lm_uv_points or not lm_face_uvs:
            return
        npts = len(lm_uv_points)
        for fi, f in enumerate(faces):
            if fi >= len(lm_face_uvs):
                break
            if len(f) < 3:
                continue
            try:
                a, b, c = verts[f[0]], verts[f[1]], verts[f[2]]
            except (IndexError, TypeError):
                continue
            if abs(_tri_normal_y(a, b, c)) < UP_MIN:
                continue
            uvi = lm_face_uvs[fi]
            if not uvi or len(uvi) < 3:
                continue
            try:
                ua, ub, uc = (lm_uv_points[uvi[0]], lm_uv_points[uvi[1]],
                              lm_uv_points[uvi[2]])
            except (IndexError, TypeError):
                continue
            if not (0 <= uvi[0] < npts and 0 <= uvi[1] < npts
                    and 0 <= uvi[2] < npts):
                continue
            t = len(self.tris)
            self.tris.append((a, b, c, ua, ub, uc, page))
            lo_x = int(min(a[0], b[0], c[0]) // CELL)
            hi_x = int(max(a[0], b[0], c[0]) // CELL)
            lo_z = int(min(a[2], b[2], c[2]) // CELL)
            hi_z = int(max(a[2], b[2], c[2]) // CELL)
            if (hi_x - lo_x) > 64 or (hi_z - lo_z) > 64:
                cx = int(((a[0] + b[0] + c[0]) / 3.0) // CELL)
                cz = int(((a[2] + b[2] + c[2]) / 3.0) // CELL)
                self.cells.setdefault((cx, cz), []).append(t)
                continue
            for cx in range(lo_x, hi_x + 1):
                for cz in range(lo_z, hi_z + 1):
                    self.cells.setdefault((cx, cz), []).append(t)

    def add_page(self, name, image):
        if name and name not in self.pages:
            self.pages[name] = PageGrid(image)

    def finish(self, reference=None):
        self.gain = 1.0
        self.built = True
        return self

    def tint(self, x, y, z, floor=0.06):
        rgb = self.at(x, y, z)
        if rgb is None:
            return None
        return char_light(rgb, floor=floor)

    def __bool__(self):
        return bool(self.tris) and any(p.px for p in self.pages.values())

    __nonzero__ = __bool__


    def at(self, x, y, z):
        if not self.tris:
            return None
        cx, cz = int(x // CELL), int(z // CELL)
        best = None
        best_dy = None
        for dx in (0, -1, 1):
            for dz in (0, -1, 1):
                for t in self.cells.get((cx + dx, cz + dz), ()):
                    a, b, c, ua, ub, uc, page = self.tris[t]
                    bw = _bary_xz((x, z), a, b, c)
                    if bw is None:
                        continue
                    ty = bw[0] * a[1] + bw[1] * b[1] + bw[2] * c[1]
                    dy = y - ty
                    if dy < -0.5 or dy > MAX_DROP:
                        continue
                    if best_dy is None or dy < best_dy:
                        best_dy = dy
                        best = (bw, ua, ub, uc, page)
            if best is not None:
                break
        if best is None:
            return None
        bw, ua, ub, uc, page = best
        u = bw[0] * ua[0] + bw[1] * ub[0] + bw[2] * uc[0]
        v = bw[0] * ua[1] + bw[1] * ub[1] + bw[2] * uc[1]
        g = self.pages.get(page)
        return g.at(u, v) if g is not None else None


def build(doc, image_for, max_pages=12):
    pr = LightProbe()
    names = set()
    for o in getattr(doc, "objects", ()) or ():
        if getattr(o, "is_domain", False):
            continue
        nm = (getattr(o, "lm_tex_name", "") or "").strip()
        if not nm:
            continue
        names.add(nm)
        pr.add_mesh(o.verts, o.faces,
                    getattr(o, "lm_uv_points", None),
                    getattr(o, "lm_face_uvs", None), nm)
    for nm in sorted(names)[:max_pages]:
        try:
            pr.add_page(nm, image_for(nm))
        except Exception:
            pr.add_page(nm, None)
    return pr.finish()


def char_light(rgb, gamma=None, floor=0.06):
    g = CHAR_LIGHT_GAMMA if gamma is None else gamma
    return tuple(min(1.0, max(floor, max(0.0, c) ** g)) for c in rgb)


def shade(rgb, floor=0.18, gain=1.0):
    if rgb is None:
        return None
    return tuple(min(1.0, floor + (1.0 - floor) * max(0.0, c) * gain)
                 for c in rgb)
