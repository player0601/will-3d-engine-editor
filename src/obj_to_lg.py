
import struct, sys, os, math, argparse

_U32 = struct.Struct("<I").pack

def _u32(v): return struct.pack("<I", v & 0xFFFFFFFF)
def _u16(v): return struct.pack("<H", v & 0xFFFF)
def _i32(v): return struct.pack("<i", v)
def _f(v):   return struct.pack("<f", v)


class Chunk:
    __slots__ = ("tag", "payload", "kids")

    def __init__(self, tag, payload=b"", kids=None):
        assert len(tag) == 2
        self.tag = tag
        self.payload = payload
        self.kids = list(kids) if kids else []

    def add(self, *cs):
        self.kids.extend(cs)
        return self

    def write_into(self, out, base):
        at = len(out)
        out += self.tag
        out += b"\0\0\0\0"
        out += self.payload
        for k in self.kids:
            k.write_into(out, base)
        out[at + 2:at + 6] = _U32((base + len(out)) & 0xFFFFFFFF)

    def to_bytes(self, start=0):
        out = bytearray()
        self.write_into(out, start)
        return bytes(out)


def serialize_sequence(chunks, start=0):
    out = bytearray()
    for c in chunks:
        c.write_into(out, start)
    return bytes(out)


T_55 = b"\x55\x01"; T_56 = b"\x56\x01"
T_57 = b"\x57\x01"; T_58 = b"\x58\x01"
T_01 = b"\x01\x00"
T_F0 = b"\xF0\x00"; T_F4 = b"\xF4\x00"; T_F1 = b"\xF1\x00"
T_F5 = b"\xF5\x00"; T_F6 = b"\xF6\x00"; T_F7 = b"\xF7\x00"; T_F8 = b"\xF8\x00"
T_F9 = b"\xF9\x00"; T_FA = b"\xFA\x00"; T_FB = b"\xFB\x00"; T_FC = b"\xFC\x00"
T_0601 = b"\x06\x01"; T_FF = b"\xFF\x00"; T_0001 = b"\x00\x01"
T_0701 = b"\x07\x01"; T_F3 = b"\xF3\x00"; T_0301 = b"\x03\x01"
T_0901 = b"\x09\x01"; T_0801 = b"\x08\x01"
T_0401 = b"\x04\x01"; T_0501 = b"\x05\x01"
T_0B01 = b"\x0B\x01"; T_0A01 = b"\x0A\x01"; T_0C01 = b"\x0C\x01"
T_B8 = b"\xB8\x01"; T_B9 = b"\xB9\x01"
T_80 = b"\x80\x02"; T_81 = b"\x81\x02"; T_82 = b"\x82\x02"
T_83 = b"\x83\x02"; T_84 = b"\x84\x02"; T_85 = b"\x85\x02"
T_86 = b"\x86\x02"; T_87 = b"\x87\x02"
T_1D = b"\x1D\x02"
T_1F02 = b"\x1F\x02"; T_2002 = b"\x20\x02"; T_2102 = b"\x21\x02"
T_BA01 = b"\xBA\x01"; T_1E02 = b"\x1E\x02"

FFFF = b"\xFF\xFF\xFF\xFF"


def matrix16(tx=0.0, ty=0.0, tz=0.0, scale=1.0):
    s = scale
    return b"".join([
        _f(s), _f(0), _f(0), _f(0),
        _f(0), _f(s), _f(0), _f(0),
        _f(0), _f(0), _f(s), _f(0),
        _f(tx), _f(ty), _f(tz), _f(1),
    ])


def bounding_sphere(verts):
    if not verts:
        return (0.0, 0.0, 0.0, 0.0)
    xs = [v[0] for v in verts]; ys = [v[1] for v in verts]; zs = [v[2] for v in verts]
    cx = (min(xs) + max(xs)) * 0.5
    cy = (min(ys) + max(ys)) * 0.5
    cz = (min(zs) + max(zs)) * 0.5
    r = 0.0
    for x, y, z in verts:
        d = math.sqrt((x - cx) ** 2 + (y - cy) ** 2 + (z - cz) ** 2)
        if d > r:
            r = d
    return (cx, cy, cz, r)


def voxelize_surface(verts, faces, nx, ny, nz):
    xs = [v[0] for v in verts]; ys = [v[1] for v in verts]; zs = [v[2] for v in verts]
    mn = (min(xs), min(ys), min(zs))
    mx = (max(xs), max(ys), max(zs))
    N = (nx, ny, nz)
    d = [(mx[i] - mn[i]) / N[i] if N[i] else 0.0 for i in range(3)]

    solid = [False] * (nx * ny * nz)

    def span(lo, hi, ax):
        if d[ax] <= 0:
            return range(1)
        a = int((lo - mn[ax]) / d[ax]); b = int((hi - mn[ax]) / d[ax])
        a = max(0, min(N[ax] - 1, a)); b = max(0, min(N[ax] - 1, b))
        return range(a, b + 1)

    for f in faces:
        tv = [verts[f[0]], verts[f[1]], verts[f[2]]]
        for i in span(min(p[0] for p in tv), max(p[0] for p in tv), 0):
            for j in span(min(p[1] for p in tv), max(p[1] for p in tv), 1):
                for k in span(min(p[2] for p in tv), max(p[2] for p in tv), 2):
                    solid[(i * ny + j) * nz + k] = True

    offsets = [0]
    data = []
    for idx in range(nx * ny * nz):
        if solid[idx]:
            data.append(1)
        offsets.append(len(data))
    return offsets, data, (mn[0], mn[1], mn[2], mx[0], mx[1], mx[2]), tuple(d)


def collision_chunk(verts, faces, nx=4, ny=4, nz=4):
    offsets, data, bbox, cell = voxelize_surface(verts, faces, nx, ny, nz)

    hdr = Chunk(T_2002,
                _u32(nx) + _u32(ny) + _u32(nz)
                + b"".join(_f(x) for x in bbox)
                + b"".join(_f(x) for x in cell))

    grid_payload = (_u32(2) + _u32(len(data))
                    + b"".join(_u32(o) for o in offsets)
                    + b"".join(_u16(v) for v in data))
    grid = Chunk(T_2102, grid_payload)

    coll = Chunk(T_1F02)
    coll.add(hdr, grid)
    return coll


def make_cube(size=256.0, base_on_ground=True):
    h = size * 0.5
    y0 = 0.0 if base_on_ground else -h
    y1 = size if base_on_ground else h
    verts = [
        (-h, y0, -h),
        ( h, y0, -h),
        ( h, y0,  h),
        (-h, y0,  h),
        (-h, y1, -h),
        ( h, y1, -h),
        ( h, y1,  h),
        (-h, y1,  h),
    ]
    uv_points = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]

    quads = [
        (0, 1, 2, 3),
        (7, 6, 5, 4),
        (0, 4, 5, 1),
        (2, 6, 7, 3),
        (3, 7, 4, 0),
        (1, 5, 6, 2),
    ]
    faces = []
    for a, b, c, d in quads:
        faces.append((a, b, c, 0, 1, 2))
        faces.append((a, c, d, 0, 2, 3))
    return verts, faces, uv_points


def parse_obj(text):
    verts, uvs, faces = [], [], []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        p = line.split()
        kw = p[0]
        if kw == "v" and len(p) >= 4:
            verts.append((float(p[1]), float(p[2]), float(p[3])))
        elif kw == "vt" and len(p) >= 3:
            uvs.append((float(p[1]), float(p[2])))
        elif kw == "f" and len(p) >= 4:
            corners = []
            for tok in p[1:]:
                bits = tok.split("/")
                vi = int(bits[0]); vi = vi - 1 if vi > 0 else len(verts) + vi
                ti = None
                if len(bits) >= 2 and bits[1] != "":
                    ti = int(bits[1]); ti = ti - 1 if ti > 0 else len(uvs) + ti
                corners.append((vi, ti))
            for k in range(1, len(corners) - 1):
                (a, ta), (b, tb), (c, tc) = corners[0], corners[k], corners[k + 1]
                faces.append((a, b, c, ta, tb, tc))
    if not uvs:
        uvs = [(0.0, 0.0)]
        faces = [(a, b, c, 0, 0, 0) for (a, b, c, _ta, _tb, _tc) in faces]
    else:
        faces = [(a, b, c,
                  0 if ta is None else ta,
                  0 if tb is None else tb,
                  0 if tc is None else tc)
                 for (a, b, c, ta, tb, tc) in faces]
    return verts, faces, uvs


def tex_list(names, layers=None):
    layers = layers or {}
    blk = Chunk(T_55, _u32(len(names)))
    for i, nm in enumerate(names):
        ent = Chunk(T_56, nm.encode("ascii", "ignore") + b"\x00")
        lay = layers.get(i)
        if lay:
            lc = Chunk(T_57, _u32(len(lay)))
            for ln in lay:
                lc.add(Chunk(T_58, ln.encode("ascii", "ignore") + b"\x00"))
            ent.add(lc)
        blk.add(ent)
    return blk


def face_records(faces):
    out = []
    for v0, v1, v2, u0, u1, u2 in faces:
        out.append(Chunk(T_FF, _u16(v0) + _u16(v1) + _u16(v2)))
        out.append(Chunk(T_0001, _u32(1) + _u16(u0) + _u16(u1) + _u16(u2)))
        out.append(Chunk(T_01))
    return out


def split_block(uv_points, face_count, tex_id):
    uv0 = Chunk(T_0301, _u32(len(uv_points)) +
                b"".join(_f(u) + _f(v) for (u, v) in uv_points))
    f3 = Chunk(T_F3, _u32(3))
    f3.add(uv0, Chunk(T_01))
    f3.add(Chunk(T_0301, _u32(0)), Chunk(T_01))
    f3.add(Chunk(T_0301, _u32(0)), Chunk(T_01))

    n09 = Chunk(T_0901, _u32(1))
    n09.add(Chunk(T_0801, _u32(0)), Chunk(T_01))

    mtl = Chunk(T_0B01, _u32(1))
    mtl.add(Chunk(T_0A01, _i32(tex_id) + _f(1.0) + _f(1.0) + b"\x00"))
    mtl.add(Chunk(T_0C01, _f(1.0)))
    mtl.add(Chunk(T_01))

    alloc = Chunk(T_0401, _u32(1))
    alloc.add(Chunk(T_0501, _u32(0) + _u32(face_count)))
    alloc.add(mtl)
    alloc.add(Chunk(T_01))

    blk = Chunk(T_0701)
    blk.add(f3, n09, alloc, Chunk(T_01))
    return blk


def mesh_node(name, verts, faces, uv_points, node_id, tex_id):
    cx, cy, cz, r = bounding_sphere(verts)
    m = Chunk(T_F0)
    m.add(Chunk(T_F4, name.encode("ascii", "ignore") + b"\x00"))
    m.add(Chunk(T_F1, _u32(len(verts)) +
                b"".join(_f(x) + _f(y) + _f(z) for (x, y, z) in verts)))
    m.add(Chunk(T_0601, _u32(len(faces)), face_records(faces)))
    m.add(Chunk(T_F5, _f(cx) + _f(cy) + _f(cz) + _f(r)))
    m.add(Chunk(T_F8, FFFF))
    m.add(Chunk(T_F6, _u16(node_id)))
    m.add(Chunk(T_F7, _u32(0)))
    m.add(Chunk(T_FC, _u32(0)))
    m.add(Chunk(T_F9, matrix16()))
    m.add(Chunk(T_FA, FFFF))
    m.add(Chunk(T_FB, FFFF))
    m.add(split_block(uv_points, len(faces), tex_id))
    return m


def group_node(name, node_id, child, fc_const=9):
    n = Chunk(T_F0)
    n.add(Chunk(T_F4, name.encode("ascii", "ignore") + b"\x00"))
    n.add(Chunk(T_F6, _u16(node_id)))
    n.add(Chunk(T_F7, _u32(0)))
    n.add(Chunk(T_FC, _u32(fc_const)))
    n.add(Chunk(T_F9, matrix16()))
    n.add(Chunk(T_FA, FFFF))
    n.add(Chunk(T_FB, FFFF))
    n.add(child)
    n.add(Chunk(T_01))
    return n


def snia_instance(name, name_tpl="", name_class="", matrix=None, psheet=None):
    if matrix is None:
        matrix = matrix16()
    payload = (b"SNIA"
               + name.encode("ascii", "ignore") + b"\x00"
               + name_tpl.encode("ascii", "ignore") + b"\x00"
               + name_class.encode("ascii", "ignore") + b"\x00"
               + b"\x00"
               + matrix)
    ent = Chunk(T_B9, payload)
    if psheet:
        ent.add(property_sheet(psheet))
    return ent


def property_sheet(text):
    body = text.replace("\r\n", "\n").replace("\r", "\n")
    body = body.replace("\n", "\r\n").encode("ascii", "ignore")
    if not body.endswith(b"\r\n"):
        body += b"\r\n"
    return Chunk(T_BA01, body + b"\x00")


def global_psheet(text):
    return Chunk(T_1E02, kids=[property_sheet(text)])


def inst_list(entries):
    blk = Chunk(T_B8, _u32(len(entries)))
    blk.add(*entries)
    return blk


def light(light_type, name, xform, rgb, near=200.0, far=600.0, layer=0,
          script="", targets=None, flags=3, cone=(-1.0, -1.0)):
    r, g, b = rgb
    extra = []
    if script:
        extra.append(Chunk(T_0288, b"").add(property_sheet(script)))
    if targets:
        sel = Chunk(T_0348, _u32(0) + _z(""))
        grp = Chunk(T_0349, _u32(len(targets)))
        for m in targets:
            grp.add(Chunk(T_034A, _u32(0) + _z(m)))
        sel.add(grp)
        extra.append(sel)
    return [
        Chunk(T_81, _u32(light_type) + _u32(flags)),
        Chunk(T_82, name.encode("ascii", "ignore") + b"\x00"),
        Chunk(T_83, xform),
        Chunk(T_84, _f(r) + _f(g) + _f(b)),
        Chunk(T_85, _f(near) + _f(far)),
        Chunk(T_86, _f(cone[0]) + _f(cone[1])),
        Chunk(T_87, _u32(layer)),
    ] + extra + [Chunk(T_01)]


def light_list(lights):
    blk = Chunk(T_80, _u32(len(lights)))
    for chunks in lights:
        blk.add(*chunks)
    return blk


def namedsel_list_empty():
    return Chunk(T_1D, _u32(0))


T_0288 = b"\x88\x02"
T_0348 = b"\x48\x03"
T_0349 = b"\x49\x03"
T_034A = b"\x4A\x03"


def namedsel_list(sels):
    out = Chunk(T_1D, _u32(len(sels)))
    for name, members in sels:
        sel = Chunk(T_0348, _u32(0) + _z(name))
        grp = Chunk(T_0349, _u32(len(members)))
        for m in members:
            grp.add(Chunk(T_034A, _u32(0) + _z(m)))
        sel.add(grp)
        out.add(sel)
    return out


def _z(s):
    b = s.encode("latin-1", "replace") if isinstance(s, str) else bytes(s)
    return b[:0x3F] + b"\x00"


def build_lg(verts, faces, uv_points, mesh_name="TestCube",
             texture="grass", instances=None, lights=None,
             collision=True, coll_grid=(4, 4, 4), music=None):
    names = [texture] if texture else ["white"]
    tex_id = 0 if names else -1

    mesh = mesh_node(mesh_name, verts, faces, uv_points, node_id=1, tex_id=tex_id)
    root = group_node("root", 0, mesh, fc_const=9)

    if instances is None:
        instances = [snia_instance("start_pos", matrix=matrix16(0.0, 0.0, 0.0))]
    if lights is None:
        lights = []

    top = [tex_list(names), Chunk(T_01)]
    if collision:
        nx, ny, nz = coll_grid
        top += [collision_chunk(verts, faces, nx, ny, nz), Chunk(T_01)]
    top += [
        root,                  Chunk(T_01),
        inst_list(instances),  Chunk(T_01),
        light_list(lights),    Chunk(T_01),
        namedsel_list_empty(),
    ]
    if music:
        top.append(global_psheet(music))
    return serialize_sequence(top, 0)


def build_cube_level(size=256.0, texture="grass", coll_grid=(4, 4, 4)):
    verts, faces, uv_points = make_cube(size, base_on_ground=True)
    top_y = size

    spawn = matrix16(0.0, top_y, 0.0)
    tramp1 = matrix16(size * 0.2, top_y, 0.0)
    tramp2 = matrix16(-size * 0.2, top_y, 0.0)
    instances = [
        snia_instance("start_pos", matrix=spawn),
        snia_instance("trampoline1", name_tpl="trampoline", matrix=tramp1,
                      psheet='[TRAMPOLINE]\nheight=30\ntarget = "trampoline2"'),
        snia_instance("trampoline2", name_tpl="trampoline", matrix=tramp2,
                      psheet='[TRAMPOLINE]\nheight=30\ntarget = "trampoline1"'),
    ]

    amb = light(2, "Ambient", matrix16(), (0.45, 0.45, 0.50))
    omni = light(0, "Omni01", matrix16(0.0, size * 1.6, 0.0),
                 (1.0, 0.95, 0.85), near=size * 1.5, far=size * 6.0)

    music = '[MUSIC]\nsoft="hall_soft"\nhard="hall_fight"\ncur="soft"'

    blob = build_lg(verts, faces, uv_points,
                    mesh_name="TestCube", texture=texture,
                    instances=instances, lights=[amb, omni],
                    collision=True, coll_grid=coll_grid, music=music)
    return blob, verts, faces, uv_points


def _vu32(d, o): return struct.unpack_from("<I", d, o)[0] if o + 4 <= len(d) else None
def _vu16(d, o): return struct.unpack_from("<H", d, o)[0] if o + 2 <= len(d) else None
def _vf(d, o):   return struct.unpack_from("<f", d, o)[0] if o + 4 <= len(d) else None


def verify(data):
    rep = {"toplevel": [], "textures": [], "objects": [], "snia": [],
           "lights": 0, "collision": None, "music": None}

    top_off = {}
    pos, n = 0, len(data)
    while pos + 6 <= n:
        tag = _vu16(data, pos); end = _vu32(data, pos + 2)
        if end is None or end < pos + 6 or end > n:
            rep["toplevel"].append(("BAD", pos)); break
        rep["toplevel"].append(("%04X" % tag, pos))
        top_off.setdefault(tag, pos)
        pos = end

    th = data.find(T_55, 0, min(64, n))
    if th != -1:
        cnt = _vu32(data, th + 6); off = th + 10; read = 0
        while read < cnt and off + 6 <= n and data[off:off + 2] == T_56:
            off += 6
            ne = data.find(b"\x00", off)
            if ne == -1:
                break
            rep["textures"].append(data[off:ne].decode("ascii", "ignore"))
            off = ne + 1; read += 1
            while off + 6 <= n and data[off:off + 2] in (b"\x57\x01", b"\x58\x01"):
                if data[off:off + 2] == b"\x57\x01":
                    off += 10
                else:
                    off += 6
                    le = data.find(b"\x00", off)
                    off = (le + 1) if le != -1 else n

    offs = []
    i = 0
    while True:
        i = data.find(T_F0, i)
        if i == -1 or i + 8 > n:
            break
        if data[i + 6:i + 8] != T_F4:
            i += 1; continue
        offs.append(i); i += 2
    offs2 = offs[1:] + [n]
    for o, blkend in zip(offs, offs2):
        name_start = o + 12
        k = name_start; end = None
        limit = min(n, name_start + 1024)
        while k + 2 < limit:
            two = data[k:k + 2]
            if two == T_F6:
                k += 2; continue
            if two == T_F1:
                end = k; break
            k += 1
        if end is None:
            continue
        name = data[name_start:end].split(b"\x00", 1)[0].decode("ascii", "ignore")
        f1 = end
        vc = _vu32(data, f1 + 6) or 0
        verts = list(struct.iter_unpack("<fff", data[f1 + 10:f1 + 10 + vc * 12])) if vc else []
        cpos = data.find(T_0601, f1, blkend)
        faces, fuvs = [], []
        if cpos != -1:
            fcount = _vu32(data, cpos + 6) or 0
            ff = data.find(T_FF, cpos + 10, blkend)
            stride = None; probe = ff; prev = None
            for _ in range(8):
                nb = data.find(T_FF, probe + 2, blkend)
                if nb == -1:
                    break
                if prev is not None and stride is None:
                    stride = nb - probe
                prev, probe = probe, nb
            stride = stride or 28
            parsed = 0
            while ff != -1 and parsed < fcount:
                a = _vu16(data, ff + 6); b = _vu16(data, ff + 8); c = _vu16(data, ff + 10)
                u0 = _vu16(data, ff + 22); u1 = _vu16(data, ff + 24); u2 = _vu16(data, ff + 26)
                faces.append((a, b, c)); fuvs.append((u0, u1, u2))
                parsed += 1
                ff = data.find(T_FF, ff + 12, blkend) if parsed < fcount else -1
        f5 = data.find(T_F5, f1, blkend)
        bsphere = struct.unpack_from("<4f", data, f5 + 6) if f5 != -1 else None
        uvpts = []
        j = f1
        while j < blkend - 2:
            if data[j:j + 2] in (b"\x02\x01", T_F3) and data[j + 10:j + 12] == T_0301:
                up = j + 10
                uc = _vu32(data, up + 6) or 0
                uvpts = list(struct.iter_unpack("<ff", data[up + 10:up + 10 + uc * 8]))
                break
            j += 1
        rep["objects"].append(dict(
            name=name, nv=len(verts), nf=len(faces), nuv=len(uvpts),
            verts=verts[:3], faces=faces[:3], fuvs=fuvs[:3],
            bsphere=tuple(round(x, 3) for x in bsphere) if bsphere else None,
        ))

    sh = top_off.get(0x01b8, -1)
    if sh != -1:
        cnt = _vu32(data, sh + 6); p = sh + 10
        for _ in range(cnt or 0):
            b9 = data.find(T_B9, p)
            if b9 == -1:
                break
            e = _vu32(data, b9 + 2)
            body = data[b9 + 6:e]
            if body[:4] == b"SNIA":
                q = 4; strs = []
                for _s in range(4):
                    nul = body.find(b"\x00", q)
                    strs.append(body[q:nul].decode("ascii", "ignore"))
                    q = nul + 1
                mat = struct.unpack_from("<16f", body, q); q += 64
                ps = None
                if body[q:q + 2] == T_BA01:
                    pend = _vu32(body, q + 2)
                    ps = body[q + 6:].split(b"\x00", 1)[0].decode("ascii", "ignore")
                rep["snia"].append(dict(name=strs[0], tpl=strs[1], cls=strs[2],
                                        pos=tuple(round(x, 3) for x in mat[12:15]),
                                        psheet=ps))
            p = e

    lh = top_off.get(0x0280, -1)
    if lh != -1:
        rep["lights"] = _vu32(data, lh + 6) or 0

    ch = top_off.get(0x021f, -1)
    if ch != -1:
        cend = _vu32(data, ch + 2)
        gp = data.find(T_2002, ch, cend)
        dp = data.find(T_2102, ch, cend)
        if gp != -1 and dp != -1:
            nx, ny, nz = _vu32(data, gp + 6), _vu32(data, gp + 10), _vu32(data, gp + 14)
            bbox = struct.unpack_from("<6f", data, gp + 18)
            cell = struct.unpack_from("<3f", data, gp + 42)
            ncells = nx * ny * nz
            head0 = _vu32(data, dp + 6); nitems = _vu32(data, dp + 10)
            offs = [_vu32(data, dp + 14 + k * 4) for k in range(ncells + 1)]
            solid = sum(1 for i in range(ncells) if offs[i + 1] > offs[i])
            rep["collision"] = dict(
                grid=(nx, ny, nz), ncells=ncells, solid_cells=solid,
                nitems=nitems, head0=head0,
                bbox=tuple(round(x, 2) for x in bbox),
                cell=tuple(round(x, 3) for x in cell),
                offs_ok=(offs[-1] == nitems))

    mh = top_off.get(0x021e, -1)
    if mh != -1:
        bap = data.find(T_BA01, mh, _vu32(data, mh + 2))
        if bap != -1:
            rep["music"] = data[bap + 6:].split(b"\x00", 1)[0].decode("ascii", "ignore")
    return rep


def _print_report(rep, blob_len):
    print("  file size      : %d bytes" % blob_len)
    print("  top-level tags : " + " ".join(t for t, _ in rep["toplevel"]))
    print("  textures       : %s" % rep["textures"])
    for o in rep["objects"]:
        kind = "MESH" if o["nf"] else "group"
        print("  [%-5s] %-12s verts=%d tris=%d uvs=%d bsphere=%s"
              % (kind, o["name"], o["nv"], o["nf"], o["nuv"], o["bsphere"]))
    for s in rep["snia"]:
        extra = ("  psheet=%r" % s["psheet"]) if s.get("psheet") else ""
        print("  SNIA           : name='%s' tpl='%s' class='%s' pos=%s%s"
              % (s["name"], s["tpl"], s["cls"], s["pos"], extra))
    print("  lights         : %d" % rep["lights"])
    c = rep.get("collision")
    if c:
        print("  collision      : grid=%s  %d/%d cells solid  cell=%s  offsets_ok=%s"
              % (c["grid"], c["solid_cells"], c["ncells"], c["cell"], c["offs_ok"]))
    else:
        print("  collision      : (none)")
    if rep.get("music"):
        print("  music psheet   : %r" % rep["music"])


def main():
    ap = argparse.ArgumentParser(description="Will Rock .lg level exporter")
    ap.add_argument("obj", nargs="?", help="input OBJ (omit when using --cube)")
    ap.add_argument("out", nargs="?", help="output .lg path")
    ap.add_argument("--cube", action="store_true",
                    help="generate a big test-cube level instead of reading an OBJ")
    ap.add_argument("--size", type=float, default=256.0,
                    help="cube edge length in world units (default 256)")
    ap.add_argument("--texture", default="grass",
                    help="texture name assigned to the geometry (default 'grass')")
    ap.add_argument("--name", default="TestCube", help="mesh node name")
    ap.add_argument("--collgrid", default="4x4x4",
                    help="collision voxel grid resolution NxNxN (default 4x4x4)")
    ap.add_argument("--no-collision", action="store_true",
                    help="omit the collision chunk (player falls through)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()

    try:
        cg = tuple(int(x) for x in a.collgrid.lower().split("x"))
        assert len(cg) == 3
    except Exception:
        ap.error("--collgrid must look like 4x4x4")

    if a.selftest:
        return run_selftest()

    if a.cube or not a.obj:
        out = a.out or a.obj or "cube.lg"
        blob, v, f, uv = build_cube_level(size=a.size, texture=a.texture,
                                          coll_grid=cg)
        with open(out, "wb") as fh:
            fh.write(blob)
        print("Wrote %s  (%d bytes)  -- cube edge=%g, %d verts / %d tris"
              % (out, len(blob), a.size, len(v), len(f)))
        _print_report(verify(blob), len(blob))
        return 0

    if not a.out:
        ap.error("need an output .lg path (or use --cube)")
    with open(a.obj) as fh:
        verts, faces, uvs = parse_obj(fh.read())
    if len(verts) > 65535 or len(uvs) > 65535:
        raise SystemExit("Too many verts/uvs for 16-bit indices (prototype limit).")
    cx, cy, cz, r = bounding_sphere(verts)
    instances = [snia_instance("start_pos", matrix=matrix16(cx, cy + r, cz))]
    amb = light(2, "Ambient", matrix16(), (0.45, 0.45, 0.50))
    omni = light(0, "Omni01", matrix16(cx, cy + r * 2.0, cz),
                 (1.0, 0.95, 0.85), near=r * 2.0, far=r * 12.0)
    blob = build_lg(verts, faces, uvs, mesh_name=a.name, texture=a.texture,
                    instances=instances, lights=[amb, omni],
                    collision=not a.no_collision, coll_grid=cg)
    with open(a.out, "wb") as fh:
        fh.write(blob)
    print("Wrote %s  (%d bytes)  -- %d verts / %d tris / %d uvs"
          % (a.out, len(blob), len(verts), len(faces), len(uvs)))
    _print_report(verify(blob), len(blob))
    return 0


def run_selftest():
    print("== building 256-unit cube level ==")
    blob, v, f, uv = build_cube_level(size=256.0)
    open("/tmp/_cube.lg", "wb").write(blob)
    rep = verify(blob)
    _print_report(rep, len(blob))

    ok = True
    tags = [t for t, _ in rep["toplevel"]]
    expect_tags = ["0155", "0001", "021F", "0001", "00F0", "0001",
                   "01B8", "0001", "0280", "0001", "021D", "021E"]
    if tags != expect_tags:
        print("  !! top-level tag sequence mismatch:", tags); ok = False
    meshes = [o for o in rep["objects"] if o["nf"]]
    if len(meshes) != 1 or meshes[0]["nv"] != 8 or meshes[0]["nf"] != 12:
        print("  !! expected exactly one 8-vert / 12-tri mesh"); ok = False
    if meshes and (meshes[0]["bsphere"] is None or meshes[0]["bsphere"][3] <= 0):
        print("  !! mesh F5 bounding sphere missing/zero (would be culled)"); ok = False
    names = {s["name"] for s in rep["snia"]}
    if not {"start_pos", "trampoline1", "trampoline2"} <= names:
        print("  !! expected start_pos + two trampolines"); ok = False
    if not any(s["name"] == "trampoline1" and s["psheet"] for s in rep["snia"]):
        print("  !! trampoline psheet missing"); ok = False
    if rep["lights"] != 2:
        print("  !! expected 2 lights"); ok = False
    if rep["textures"] != ["grass"]:
        print("  !! texture table mismatch:", rep["textures"]); ok = False
    c = rep["collision"]
    if not c or not c["offs_ok"] or c["solid_cells"] < 1:
        print("  !! collision missing or malformed"); ok = False
    if not rep["music"] or "[MUSIC]" not in rep["music"]:
        print("  !! music psheet missing"); ok = False

    print("ROUND-TRIP:", "OK" if ok else "MISMATCH")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
