
import os
import re
import struct
import zlib


class ImportedMesh(object):

    __slots__ = ("name", "verts", "faces", "uv_points", "face_mats",
                 "materials", "source")

    def __init__(self, name="mesh"):
        self.name = name
        self.verts = []
        self.faces = []
        self.uv_points = []
        self.face_mats = []
        self.materials = {}
        self.source = ""

    @property
    def texture_names(self):
        out = []
        for m in self.face_mats:
            t = self.materials.get(m, m)
            if t and t not in out:
                out.append(t)
        return out

    def __repr__(self):
        return ("<ImportedMesh %s v=%d f=%d uv=%d mats=%d>"
                % (self.name, len(self.verts), len(self.faces),
                   len(self.uv_points), len(set(self.face_mats))))


def _tex_stem(path_or_name):
    if not path_or_name:
        return None
    s = str(path_or_name).replace("\\", "/").split("/")[-1]
    return os.path.splitext(s)[0] or None


def _parse_mtl(path):
    out = {}
    try:
        fh = open(path, "r", errors="ignore")
    except OSError:
        return out
    cur = None
    with fh:
        for line in fh:
            p = line.split()
            if not p:
                continue
            k = p[0].lower()
            if k == "newmtl" and len(p) > 1:
                cur = " ".join(p[1:])
                out.setdefault(cur, None)
            elif k in ("map_kd", "map_ka", "map_d") and cur and len(p) > 1:
                if out.get(cur) is None:
                    out[cur] = _tex_stem(p[-1])
    return {k: (v or k) for k, v in out.items()}


def load_obj(path, flip_v=True):
    mesh = ImportedMesh(os.path.splitext(os.path.basename(path))[0])
    mesh.source = path
    uvs = []
    cur_mat = None
    mtl_files = []
    with open(path, "r", errors="ignore") as fh:
        for line in fh:
            if not line or line[0] == "#":
                continue
            p = line.split()
            if not p:
                continue
            k = p[0]
            if k == "v" and len(p) >= 4:
                mesh.verts.append((float(p[1]), float(p[2]), float(p[3])))
            elif k == "vt" and len(p) >= 3:
                u, v = float(p[1]), float(p[2])
                uvs.append((u, 1.0 - v if flip_v else v))
            elif k == "usemtl":
                cur_mat = " ".join(p[1:]) if len(p) > 1 else None
            elif k == "mtllib":
                mtl_files.extend(p[1:])
            elif k == "f" and len(p) >= 4:
                vi, ti = [], []
                for tok in p[1:]:
                    bits = tok.split("/")
                    a = int(bits[0]) if bits[0] else 0
                    vi.append(a - 1 if a > 0 else len(mesh.verts) + a)
                    t = bits[1] if len(bits) > 1 and bits[1] else ""
                    if t:
                        b = int(t)
                        ti.append(b - 1 if b > 0 else len(uvs) + b)
                    else:
                        ti.append(None)
                for j in range(1, len(vi) - 1):
                    mesh.faces.append((vi[0], vi[j], vi[j + 1],
                                       ti[0], ti[j], ti[j + 1]))
                    mesh.face_mats.append(cur_mat)

    for mf in mtl_files:
        cand = mf if os.path.isabs(mf) else os.path.join(
            os.path.dirname(os.path.abspath(path)), mf)
        if os.path.isfile(cand):
            mesh.materials.update(_parse_mtl(cand))

    _finish_uvs(mesh, uvs)
    return mesh


def _finish_uvs(mesh, uvs):
    if not uvs:
        mesh.uv_points = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
        mesh.faces = [(f[0], f[1], f[2], 0, 1, 2) for f in mesh.faces]
        return
    pool = list(uvs)
    fallback = len(pool)
    pool.extend([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0)])
    fixed = []
    for f in mesh.faces:
        a, b, c = f[3], f[4], f[5]
        ia = fallback + 0 if a is None or not (0 <= a < fallback) else a
        ib = fallback + 1 if b is None or not (0 <= b < fallback) else b
        ic = fallback + 2 if c is None or not (0 <= c < fallback) else c
        fixed.append((f[0], f[1], f[2], ia, ib, ic))
    mesh.faces = fixed
    mesh.uv_points = pool


_FBX_MAGIC = b"Kaydara FBX Binary"


class _Node(object):
    __slots__ = ("name", "props", "kids")

    def __init__(self, name):
        self.name = name
        self.props = []
        self.kids = []

    def find(self, name):
        for k in self.kids:
            if k.name == name:
                return k
        return None

    def find_all(self, name):
        return [k for k in self.kids if k.name == name]

    def __repr__(self):
        return "<%s props=%d kids=%d>" % (self.name, len(self.props),
                                          len(self.kids))


def _fbx_array(data, off):
    length, enc, comp = struct.unpack_from("<III", data, off)
    off += 12
    raw = data[off:off + comp]
    off += comp
    if enc == 1:
        raw = zlib.decompress(raw)
    return raw, length, off


def _fbx_read_props(data, off, count):
    props = []
    for _ in range(count):
        t = data[off:off + 1].decode("ascii", "replace")
        off += 1
        if t == "Y":
            props.append(struct.unpack_from("<h", data, off)[0]); off += 2
        elif t == "C":
            props.append(bool(data[off])); off += 1
        elif t == "I":
            props.append(struct.unpack_from("<i", data, off)[0]); off += 4
        elif t == "F":
            props.append(struct.unpack_from("<f", data, off)[0]); off += 4
        elif t == "D":
            props.append(struct.unpack_from("<d", data, off)[0]); off += 8
        elif t == "L":
            props.append(struct.unpack_from("<q", data, off)[0]); off += 8
        elif t in ("f", "d", "l", "i", "b"):
            raw, n, off = _fbx_array(data, off)
            fmt = {"f": "<%df", "d": "<%dd", "l": "<%dq",
                   "i": "<%di", "b": "<%db"}[t] % n
            need = struct.calcsize(fmt)
            props.append(list(struct.unpack_from(fmt, raw, 0))
                         if len(raw) >= need else [])
        elif t in ("S", "R"):
            n = struct.unpack_from("<I", data, off)[0]
            off += 4
            blob = data[off:off + n]
            off += n
            props.append(blob.decode("utf-8", "replace") if t == "S" else blob)
        else:
            raise ValueError("unknown FBX property type %r" % t)
    return props, off


def _fbx_read_node(data, off, wide):
    if wide:
        end, nprops, _plen = struct.unpack_from("<QQQ", data, off)
        hdr = off + 25
        nlen = data[off + 24]
    else:
        end, nprops, _plen = struct.unpack_from("<III", data, off)
        hdr = off + 13
        nlen = data[off + 12]
    if end == 0:
        return None, hdr
    name = data[hdr:hdr + nlen].decode("utf-8", "replace")
    p = hdr + nlen
    node = _Node(name)
    node.props, p = _fbx_read_props(data, p, nprops)
    while p < end - (25 if wide else 13) + 1 and p < end:
        kid, p = _fbx_read_node(data, p, wide)
        if kid is None:
            break
        node.kids.append(kid)
    return node, end


def _fbx_parse_binary(data):
    version = struct.unpack_from("<I", data, 23)[0]
    wide = version >= 7500
    root = _Node("")
    off = 27
    n = len(data)
    while off < n - (25 if wide else 13):
        node, off = _fbx_read_node(data, off, wide)
        if node is None:
            break
        root.kids.append(node)
    return root


_ASCII_TOK = re.compile(r'"[^"]*"|[^\s,{}:]+|[{}:]')


def _fbx_parse_ascii(text):
    toks = _ASCII_TOK.findall(re.sub(r";[^\n]*", "", text))
    root = _Node("")
    stack = [root]
    i = 0
    n = len(toks)
    while i < n:
        t = toks[i]
        if t == "}":
            if len(stack) > 1:
                stack.pop()
            i += 1
            continue
        if t == "{":
            i += 1
            continue
        if i + 1 < n and toks[i + 1] == ":":
            node = _Node(t)
            stack[-1].kids.append(node)
            i += 2
            vals = []
            while i < n and toks[i] not in ("{", "}") and not (
                    i + 1 < n and toks[i + 1] == ":"):
                v = toks[i]
                if v.startswith('"'):
                    vals.append(v[1:-1])
                else:
                    try:
                        vals.append(int(v))
                    except ValueError:
                        try:
                            vals.append(float(v))
                        except ValueError:
                            vals.append(v)
                i += 1
            node.props = [vals] if len(vals) > 4 and all(
                isinstance(v, (int, float)) for v in vals) else vals
            if i < n and toks[i] == "{":
                stack.append(node)
                i += 1
            continue
        i += 1
    return root


def _fbx_flat(node, name, out=None):
    out = [] if out is None else out
    for k in node.kids:
        if k.name == name:
            out.append(k)
        _fbx_flat(k, name, out)
    return out


def _fbx_prop_array(node, name):
    k = node.find(name)
    if k is None:
        return []
    a = k.find("a")
    if a is not None and a.props:
        v = a.props[0]
        return v if isinstance(v, list) else [x for x in a.props
                                              if isinstance(x, (int, float))]
    if not k.props:
        return []
    v = k.props[0]
    if isinstance(v, list):
        return v
    return [x for x in k.props if isinstance(x, (int, float))]


def _fbx_obj_name(node):
    if len(node.props) < 2:
        return ""
    s = str(node.props[1])
    if "\x00" in s:
        return s.split("\x00")[0]
    if "::" in s:
        return s.split("::", 1)[1]
    return s


def _fbx_prop_str(node, name, default=""):
    k = node.find(name)
    if k is None or not k.props:
        return default
    return str(k.props[0])


def load_fbx(path, flip_v=True):
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:len(_FBX_MAGIC)] == _FBX_MAGIC:
        root = _fbx_parse_binary(data)
    else:
        root = _fbx_parse_ascii(data.decode("utf-8", "replace"))

    mesh = ImportedMesh(os.path.splitext(os.path.basename(path))[0])
    mesh.source = path

    mat_name, tex_file = {}, {}
    for obj in _fbx_flat(root, "Objects"):
        for k in obj.kids:
            if k.name == "Material" and len(k.props) >= 2:
                mat_name[k.props[0]] = _fbx_obj_name(k)
            elif k.name == "Texture" and len(k.props) >= 2:
                fn = (_fbx_prop_str(k, "RelativeFilename")
                      or _fbx_prop_str(k, "FileName")
                      or _fbx_obj_name(k))
                tex_file[k.props[0]] = _tex_stem(fn)

    conns = []
    for c in _fbx_flat(root, "Connections"):
        for k in c.kids:
            if k.name == "C" and len(k.props) >= 3:
                conns.append(k.props)
    mat_tex = {}
    for p in conns:
        child, parent = p[1], p[2]
        if child in tex_file and parent in mat_name:
            mat_tex.setdefault(parent, tex_file[child])
    model_mats = {}
    for p in conns:
        child, parent = p[1], p[2]
        if child in mat_name:
            model_mats.setdefault(parent, []).append(child)
    geo_model = {}
    for p in conns:
        geo_model[p[1]] = p[2]

    uv_pool = []
    for obj in _fbx_flat(root, "Objects"):
        for geo in obj.find_all("Geometry"):
            _fbx_add_geometry(mesh, geo, uv_pool, flip_v, geo_model,
                              model_mats, mat_name)

    for mid, nm in mat_name.items():
        mesh.materials[nm] = mat_tex.get(mid) or nm
    _finish_uvs(mesh, uv_pool)
    return mesh


def _fbx_add_geometry(mesh, geo, uv_pool, flip_v, geo_model, model_mats,
                      mat_name):
    raw = _fbx_prop_array(geo, "Vertices")
    idx = _fbx_prop_array(geo, "PolygonVertexIndex")
    if not raw or not idx:
        return
    base = len(mesh.verts)
    for i in range(0, len(raw) - 2, 3):
        mesh.verts.append((raw[i], raw[i + 1], raw[i + 2]))

    uv_vals, uv_index, uv_ref, uv_map = [], [], "", ""
    le = geo.find("LayerElementUV")
    if le is not None:
        uv_vals = _fbx_prop_array(le, "UV")
        uv_index = _fbx_prop_array(le, "UVIndex")
        uv_ref = _fbx_prop_str(le, "ReferenceInformationType")
        uv_map = _fbx_prop_str(le, "MappingInformationType")
    uv_base = len(uv_pool)
    for i in range(0, len(uv_vals) - 1, 2):
        u, v = uv_vals[i], uv_vals[i + 1]
        uv_pool.append((u, 1.0 - v if flip_v else v))

    mats, mat_map = [], ""
    lm = geo.find("LayerElementMaterial")
    if lm is not None:
        mats = _fbx_prop_array(lm, "Materials")
        mat_map = _fbx_prop_str(lm, "MappingInformationType")
    slot = model_mats.get(geo_model.get(geo.props[0] if geo.props else None),
                          [])
    slot_names = [mat_name.get(m, str(m)) for m in slot]

    def _mat_for(poly_i):
        if not mats:
            return slot_names[0] if slot_names else None
        if mat_map == "AllSame":
            m = mats[0]
        elif poly_i < len(mats):
            m = mats[poly_i]
        else:
            return None
        return slot_names[m] if 0 <= m < len(slot_names) else None

    def _uv_for(corner_i, vert_i):
        if not uv_vals:
            return None
        if uv_map == "ByVertice" or uv_map == "ByVertex":
            j = vert_i
        else:
            j = corner_i
        if uv_ref.startswith("IndexToDirect") or uv_ref == "Index":
            if j >= len(uv_index):
                return None
            j = uv_index[j]
        if j < 0:
            return None
        return uv_base + j

    poly = []
    poly_corners = []
    poly_i = 0
    for ci, v in enumerate(idx):
        end = v < 0
        vi = (~v) if end else v
        poly.append(base + vi)
        poly_corners.append(_uv_for(ci, vi))
        if end:
            mname = _mat_for(poly_i)
            for j in range(1, len(poly) - 1):
                mesh.faces.append((poly[0], poly[j], poly[j + 1],
                                   poly_corners[0], poly_corners[j],
                                   poly_corners[j + 1]))
                mesh.face_mats.append(mname)
            poly = []
            poly_corners = []
            poly_i += 1


EXTENSIONS = (".obj", ".fbx")


def load_mesh(path, flip_v=True):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".fbx":
        return load_fbx(path, flip_v=flip_v)
    return load_obj(path, flip_v=flip_v)


def mesh_stats(mesh):
    mats = [m for m in set(mesh.face_mats) if m]
    return "%d verts, %d faces, %d UV%s, %d material%s" % (
        len(mesh.verts), len(mesh.faces), len(mesh.uv_points),
        "" if len(mesh.uv_points) == 1 else "s",
        len(mats), "" if len(mats) == 1 else "s")


def fit_scale(mesh, target):
    if not mesh.verts:
        return 0.0
    xs = [v[0] for v in mesh.verts]
    zs = [v[2] for v in mesh.verts]
    span = max(max(xs) - min(xs), max(zs) - min(zs))
    return (float(target) / span) if span > 1e-9 else 0.0


def transform(mesh, scale=1.0, swap_yz=False, flip_x=False, offset=(0, 0, 0)):
    s = float(scale)
    ox, oy, oz = offset
    out = []
    for (x, y, z) in mesh.verts:
        if swap_yz:
            x, y, z = x, z, -y
        if flip_x:
            x = -x
        out.append((x * s + ox, y * s + oy, z * s + oz))
    mesh.verts = out
    if swap_yz != flip_x:
        mesh.faces = [(f[0], f[2], f[1], f[3], f[5], f[4])
                      for f in mesh.faces]
    return mesh
