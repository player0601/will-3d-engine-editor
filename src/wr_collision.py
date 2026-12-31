
import math
import struct

_u32 = lambda v: struct.pack("<I", v & 0xFFFFFFFF)
_u16 = lambda v: struct.pack("<H", v & 0xFFFF)
_f32 = lambda v: struct.pack("<f", v)

T_1F02 = b"\x1F\x02"
T_2002 = b"\x20\x02"
T_2102 = b"\x21\x02"
T_2202 = b"\x22\x02"


TARGET_CELL = 7.0
MAX_GRID = 60


def auto_grid(lo, hi, cell=TARGET_CELL, max_n=MAX_GRID):
    n = []
    for i in range(3):
        ext = float(hi[i]) - float(lo[i])
        if ext <= 0 or cell <= 0:
            n.append(1)
            continue
        n.append(max(1, min(int(max_n), int(math.ceil(ext / cell)))))
    return tuple(n)


VOXELS_PER_OBJECT = 1024
MIN_VOXEL_BUDGET = 512


def budget_grid(lo, hi, n_objects, cell=TARGET_CELL, max_n=MAX_GRID):
    n = auto_grid(lo, hi, cell=cell, max_n=max_n)
    budget = max(MIN_VOXEL_BUDGET, int(n_objects) * VOXELS_PER_OBJECT)
    guard = 0
    while n[0] * n[1] * n[2] > budget and guard < 64:
        guard += 1
        over = (n[0] * n[1] * n[2]) / float(budget)
        cell *= max(1.05, over ** (1.0 / 3.0))
        n = auto_grid(lo, hi, cell=cell, max_n=max_n)
        if n == (1, 1, 1):
            break
    return n


def auto_grid_for(objects, cell=TARGET_CELL, max_n=MAX_GRID):
    lo, hi = scene_bbox(objects)
    return budget_grid(lo, hi, len(objects), cell=cell, max_n=max_n)


def scene_bbox(objects):
    lo = [float("inf")] * 3
    hi = [float("-inf")] * 3
    for o in objects:
        for v in o["verts"]:
            for k in range(3):
                if v[k] < lo[k]:
                    lo[k] = v[k]
                if v[k] > hi[k]:
                    hi[k] = v[k]
    if lo[0] > hi[0]:
        return (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)
    return tuple(lo), tuple(hi)


def _tri_box_overlap(bc, bh, v0, v1, v2):
    ax, ay, az = v0[0] - bc[0], v0[1] - bc[1], v0[2] - bc[2]
    bx, by, bz = v1[0] - bc[0], v1[1] - bc[1], v1[2] - bc[2]
    cx, cy, cz = v2[0] - bc[0], v2[1] - bc[1], v2[2] - bc[2]

    if min(ax, bx, cx) > bh[0] or max(ax, bx, cx) < -bh[0]:
        return False
    if min(ay, by, cy) > bh[1] or max(ay, by, cy) < -bh[1]:
        return False
    if min(az, bz, cz) > bh[2] or max(az, bz, cz) < -bh[2]:
        return False

    e0 = (bx - ax, by - ay, bz - az)
    e1 = (cx - bx, cy - by, cz - bz)
    nx = e0[1] * e1[2] - e0[2] * e1[1]
    ny = e0[2] * e1[0] - e0[0] * e1[2]
    nz = e0[0] * e1[1] - e0[1] * e1[0]
    d = nx * ax + ny * ay + nz * az
    r = bh[0] * abs(nx) + bh[1] * abs(ny) + bh[2] * abs(nz)
    if d > r or d < -r:
        return False

    e2 = (ax - cx, ay - cy, az - cz)
    for ex, ey, ez in (e0, e1, e2):
        p0 = -ez * ay + ey * az
        p1 = -ez * by + ey * bz
        p2 = -ez * cy + ey * cz
        r = bh[1] * abs(ez) + bh[2] * abs(ey)
        if min(p0, p1, p2) > r or max(p0, p1, p2) < -r:
            return False
        p0 = ez * ax - ex * az
        p1 = ez * bx - ex * bz
        p2 = ez * cx - ex * cz
        r = bh[0] * abs(ez) + bh[2] * abs(ex)
        if min(p0, p1, p2) > r or max(p0, p1, p2) < -r:
            return False
        p0 = -ey * ax + ex * ay
        p1 = -ey * bx + ex * by
        p2 = -ey * cx + ex * cy
        r = bh[0] * abs(ey) + bh[1] * abs(ex)
        if min(p0, p1, p2) > r or max(p0, p1, p2) < -r:
            return False
    return True


def voxelize(objects, nx, ny, nz, bbox=None, exact=True, progress=None):
    n_faces = sum(len(o["faces"]) for o in objects) or 1
    n_done = n_told = 0
    if bbox is None:
        lo, hi = scene_bbox(objects)
    else:
        lo, hi = bbox
    N = (nx, ny, nz)
    cell = [(hi[i] - lo[i]) / N[i] if N[i] else 0.0 for i in range(3)]
    half = tuple(c * 0.5 * (1.0 + 1e-4) + 1e-3 for c in cell)

    ncell = nx * ny * nz
    voxels = [dict() for _ in range(ncell)]

    def span(a, b, ax):
        if cell[ax] <= 0:
            return 0, 0
        i0 = int((a - lo[ax]) / cell[ax])
        i1 = int((b - lo[ax]) / cell[ax])
        i0 = max(0, min(N[ax] - 1, i0))
        i1 = max(0, min(N[ax] - 1, i1))
        return i0, i1

    for oi, o in enumerate(objects):
        verts = o["verts"]
        if progress and n_done - n_told > 500:
            n_told = n_done
            progress(n_done / float(n_faces))
        n_done += len(o["faces"])
        for fi, f in enumerate(o["faces"]):
            v0, v1, v2 = verts[f[0]], verts[f[1]], verts[f[2]]
            x0, x1 = span(min(v0[0], v1[0], v2[0]), max(v0[0], v1[0], v2[0]), 0)
            y0, y1 = span(min(v0[1], v1[1], v2[1]), max(v0[1], v1[1], v2[1]), 1)
            z0, z1 = span(min(v0[2], v1[2], v2[2]), max(v0[2], v1[2], v2[2]), 2)
            single = (x0 == x1 and y0 == y1 and z0 == z1)
            for i in range(x0, x1 + 1):
                bcx = lo[0] + (i + 0.5) * cell[0]
                for j in range(y0, y1 + 1):
                    bcy = lo[1] + (j + 0.5) * cell[1]
                    for k in range(z0, z1 + 1):
                        if exact and not single:
                            bcz = lo[2] + (k + 0.5) * cell[2]
                            if not _tri_box_overlap((bcx, bcy, bcz), half,
                                                    v0, v1, v2):
                                continue
                        voxels[(i * ny + j) * nz + k].setdefault(
                            oi, []).append(fi)

    return voxels, lo, hi, tuple(cell)


def build_collision_parts(objects, node_ids=None, n_nodes=None,
                          grid=(24, 8, 24), fine=True, bbox=None, exact=True, progress=None):
    nx, ny, nz = grid
    if node_ids is None:
        node_ids = list(range(1, len(objects) + 1))
    if n_nodes is None:
        n_nodes = (max(node_ids) + 1) if node_ids else 1

    voxels, lo, hi, cell = voxelize(objects, nx, ny, nz, bbox=bbox, exact=exact, progress=progress)

    offsets = [0]
    obj_ids = []
    for vox in voxels:
        for oi in sorted(vox.keys()):
            obj_ids.append(node_ids[oi])
        offsets.append(len(obj_ids))

    coarse = (_u32(n_nodes) + _u32(len(obj_ids))
              + b"".join(_u32(v) for v in offsets)
              + b"".join(_u16(v) for v in obj_ids))

    hdr = (_u32(nx) + _u32(ny) + _u32(nz)
           + b"".join(_f32(v) for v in lo)
           + b"".join(_f32(v) for v in hi)
           + b"".join(_f32(v) for v in cell))

    parts = [(T_2002, hdr), (T_2102, coarse)]

    if fine:
        off1 = [0]
        face_idx = []
        for vox in voxels:
            for oi in sorted(vox.keys()):
                face_idx.extend(vox[oi])
                off1.append(len(face_idx))
        per_obj = [0] * n_nodes
        for oi, o in enumerate(objects):
            nid = node_ids[oi]
            if 0 <= nid < n_nodes:
                per_obj[nid] = len(o["faces"])
        base = [0]
        for c in per_obj:
            base.append(base[-1] + c)
        parts.append((T_2202,
                      _u32(base[-1]) + _u32(len(face_idx))
                      + b"".join(_u32(v) for v in off1)
                      + b"".join(_u16(v) for v in face_idx)
                      + b"".join(_u32(v) for v in base)))
    return parts


def build_collision(objects, node_ids=None, n_nodes=None,
                    grid=(24, 8, 24), fine=True, bbox=None, exact=True):
    nx, ny, nz = grid
    if node_ids is None:
        node_ids = list(range(1, len(objects) + 1))
    if n_nodes is None:
        n_nodes = (max(node_ids) + 1) if node_ids else 1

    voxels, lo, hi, cell = voxelize(objects, nx, ny, nz, bbox=bbox, exact=exact)

    offsets = [0]
    obj_ids = []
    entry_obj = []
    for vox in voxels:
        for oi in sorted(vox.keys()):
            obj_ids.append(node_ids[oi])
            entry_obj.append(oi)
        offsets.append(len(obj_ids))

    coarse = (_u32(n_nodes) + _u32(len(obj_ids))
              + b"".join(_u32(v) for v in offsets)
              + b"".join(_u16(v) for v in obj_ids))

    hdr = (_u32(nx) + _u32(ny) + _u32(nz)
           + b"".join(_f32(v) for v in lo)
           + b"".join(_f32(v) for v in hi)
           + b"".join(_f32(v) for v in cell))

    parts = [(T_2002, hdr), (T_2102, coarse)]

    if fine:
        off1 = [0]
        face_idx = []
        ei = 0
        for vox in voxels:
            for oi in sorted(vox.keys()):
                for fi in vox[oi]:
                    face_idx.append(fi)
                off1.append(len(face_idx))
                ei += 1
        per_obj = [0] * n_nodes
        for oi, o in enumerate(objects):
            nid = node_ids[oi]
            if 0 <= nid < n_nodes:
                per_obj[nid] = len(o["faces"])
        base = [0]
        for c in per_obj:
            base.append(base[-1] + c)

        fine_bytes = (_u32(base[-1]) + _u32(len(face_idx))
                      + b"".join(_u32(v) for v in off1)
                      + b"".join(_u16(v) for v in face_idx)
                      + b"".join(_u32(v) for v in base))
        parts.append((T_2202, fine_bytes))

    inner = bytearray()
    for tag, body in parts:
        inner += tag + b"\x00\x00\x00\x00" + body
    total = 6 + sum(6 + len(b) for _t, b in parts)
    out = bytearray()
    out += T_1F02 + _u32(total)
    cur = 6
    for tag, body in parts:
        cur += 6 + len(body)
        out += tag + _u32(cur) + body
    return bytes(out)


def relocate(blob, start):
    out = bytearray(blob)
    n = len(out)

    def walk(p, end):
        while p + 6 <= end:
            e = struct.unpack_from("<I", out, p + 2)[0]
            struct.pack_into("<I", out, p + 2, e + start)
            p = e
    tag_end = struct.unpack_from("<I", out, 2)[0]
    struct.pack_into("<I", out, 2, tag_end + start)
    walk(6, tag_end)
    return bytes(out)
