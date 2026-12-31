
import math
import random


def face_tris(f):
    if len(f) >= 6:
        return (f[0], f[1], f[2], f[3], f[4], f[5])
    return (f[0], f[1], f[2], 0, 1, 2)


def subdivide(verts, faces, uv_points=None, face_tex_ids=None, face_tex2=None):
    verts = list(verts)
    uv_points = list(uv_points or [])
    out_faces = []
    out_tex = []
    vmid = {}
    umid = {}

    def _vm(a, b):
        k = (a, b) if a < b else (b, a)
        got = vmid.get(k)
        if got is None:
            pa, pb = verts[a], verts[b]
            got = len(verts)
            verts.append(((pa[0] + pb[0]) * 0.5,
                          (pa[1] + pb[1]) * 0.5,
                          (pa[2] + pb[2]) * 0.5))
            vmid[k] = got
        return got

    def _um(a, b):
        if not uv_points:
            return 0
        a = a if 0 <= a < len(uv_points) else 0
        b = b if 0 <= b < len(uv_points) else 0
        k = (a, b) if a < b else (b, a)
        got = umid.get(k)
        if got is None:
            pa, pb = uv_points[a], uv_points[b]
            got = len(uv_points)
            uv_points.append(((pa[0] + pb[0]) * 0.5,
                              (pa[1] + pb[1]) * 0.5))
            umid[k] = got
        return got

    ft = list(face_tex_ids or [])
    f2 = list(face_tex2 or [])
    out_t2 = []
    for fi, f in enumerate(faces):
        a, b, c, ua, ub, uc = face_tris(f)
        nv = len(verts)
        if not (0 <= a < nv and 0 <= b < nv and 0 <= c < nv):
            out_faces.append(f)
            if ft:
                out_tex.append(ft[fi] if fi < len(ft) else None)
            if f2:
                out_t2.append(f2[fi] if fi < len(f2) else None)
            continue
        ab, bc, ca = _vm(a, b), _vm(b, c), _vm(c, a)
        uab, ubc, uca = _um(ua, ub), _um(ub, uc), _um(uc, ua)
        quads = ((a, ab, ca, ua, uab, uca),
                 (ab, b, bc, uab, ub, ubc),
                 (ca, bc, c, uca, ubc, uc),
                 (ab, bc, ca, uab, ubc, uca))
        for q in quads:
            out_faces.append(q)
            if ft:
                out_tex.append(ft[fi] if fi < len(ft) else None)
            if f2:
                out_t2.append(f2[fi] if fi < len(f2) else None)
    return (verts, out_faces, uv_points, (out_tex if ft else []),
            (out_t2 if f2 else []))


def passes_for(n_verts, n_faces, target_verts, over=True):
    v, f = int(n_verts), int(n_faces)
    if f <= 0 or v >= target_verts:
        return 0
    best, best_err, n = 0, abs(v - target_verts), 0
    while n < 12:
        e = max(v + f - 2, (3 * f + 1) // 2)
        nv = v + e
        if nv > target_verts and not over:
            break
        n += 1
        err = abs(nv - target_verts)
        if err < best_err:
            best, best_err = n, err
        v, f = nv, f * 4
        if v > target_verts:
            break
    return best


def subdivide_object(o, passes=1, target_verts=None, max_verts=120000):
    if not o.verts or not o.faces:
        return 0, len(o.verts or [])
    if target_verts:
        passes = passes_for(len(o.verts), len(o.faces), int(target_verts))
    done = 0
    for _ in range(max(0, int(passes))):
        est = len(o.verts) + len(o.verts) + len(o.faces)
        if est > max_verts:
            break
        v, f, uv, ft, ft2 = subdivide(o.verts, o.faces, o.uv_points,
                                      o.face_tex_ids, o.face_tex2)
        o.verts, o.faces, o.uv_points = v, f, uv
        if ft:
            o.face_tex_ids = ft
        if ft2:
            o.face_tex2 = ft2
        o.face_uvs = [(x[3], x[4], x[5]) for x in f]
        done += 1
    if done:
        o.edited = True
        o.lm_uv_points = []
        o.lm_face_uvs = []
    return done, len(o.verts)


TERRAIN_FLAGS = ""


def grid_mesh(cx, cz, size, divisions, y=0.0, uv_tiles=1.0):
    divisions = max(1, int(divisions))
    n = divisions + 1
    step = float(size) / divisions
    x0 = cx - size * 0.5
    z0 = cz - size * 0.5
    verts, uvs = [], []
    for iz in range(n):
        for ix in range(n):
            verts.append((x0 + ix * step, float(y), z0 + iz * step))
            uvs.append((ix / float(divisions) * uv_tiles,
                        iz / float(divisions) * uv_tiles))
    faces = []
    for iz in range(divisions):
        for ix in range(divisions):
            a = iz * n + ix
            b = a + 1
            c = a + n + 1
            d = a + n
            faces.append((a, b, c, a, b, c))
            faces.append((a, c, d, a, c, d))
    return verts, faces, uvs


def add_terrain(doc, name="terrain", cx=0.0, cz=0.0, size=256.0,
                divisions=32, y=0.0, tex=None, uv_tiles=8.0):
    import wr_lgedit_core as core
    verts, faces, uvs = grid_mesh(cx, cz, size, divisions, y, uv_tiles)
    tex = tex or (doc.textures[0] if doc.textures else "white")
    o = core.EdObject(doc.unique_object_name(name), verts, faces, uvs,
                      tex_id=doc.tex_id(tex))
    o.face_uvs = [(f[3], f[4], f[5]) for f in faces]
    doc.objects.append(o)
    doc.mark_geometry_dirty()
    return o


def terrain_of(o):
    vs = getattr(o, "verts", None) or []
    n = int(round(math.sqrt(len(vs))))
    if n < 2 or n * n != len(vs):
        return None
    xs = sorted(set(round(v[0], 3) for v in vs))
    zs = sorted(set(round(v[2], 3) for v in vs))
    if len(xs) != n or len(zs) != n:
        return None
    sx = (xs[-1] - xs[0]) / (n - 1)
    sz = (zs[-1] - zs[0]) / (n - 1)
    if sx <= 0 or abs(sx - sz) > max(1e-4, sx * 0.01):
        return None
    for i in range(n):
        if abs(xs[i] - (xs[0] + i * sx)) > sx * 0.01:
            return None
        if abs(zs[i] - (zs[0] + i * sz)) > sz * 0.01:
            return None
    for iz in range(n):
        for ix in range(n):
            v = vs[iz * n + ix]
            if (abs(v[0] - (xs[0] + ix * sx)) > sx * 0.01
                    or abs(v[2] - (zs[0] + iz * sz)) > sz * 0.01):
                return None
    size = sx * (n - 1)
    return ((xs[0] + xs[-1]) * 0.5, (zs[0] + zs[-1]) * 0.5, size, n - 1)


def height_at(o, wx, wz):
    grid = terrain_of(o)
    if grid is None:
        return None
    cx, cz, size, div = grid
    n = div + 1
    step = size / div
    fx = (wx - (cx - size * 0.5)) / step
    fz = (wz - (cz - size * 0.5)) / step
    if fx < 0 or fz < 0 or fx > div or fz > div:
        return None
    ix, iz = int(min(div - 1, fx)), int(min(div - 1, fz))
    tx, tz = fx - ix, fz - iz
    vs = o.verts
    h00 = vs[iz * n + ix][1]
    h10 = vs[iz * n + ix + 1][1]
    h01 = vs[(iz + 1) * n + ix][1]
    h11 = vs[(iz + 1) * n + ix + 1][1]
    return ((h00 * (1 - tx) + h10 * tx) * (1 - tz)
            + (h01 * (1 - tx) + h11 * tx) * tz)


def stats(o):
    if terrain_of(o) is None:
        return None
    ys = [v[1] for v in o.verts]
    return (min(ys), max(ys), sum(ys) / float(len(ys)))
