
import struct
import math

try:
    import numpy as _np
except ImportError:
    _np = None

_U16 = struct.Struct("<H")
_U32 = struct.Struct("<I")
_F32 = struct.Struct("<f")
_F3  = struct.Struct("<fff")
_F4  = struct.Struct("<ffff")

def _u16(d, o): return _U16.unpack_from(d, o)[0]
def _u32(d, o): return _U32.unpack_from(d, o)[0]
def _f32(d, o): return _F32.unpack_from(d, o)[0]

TAG_OBJ      = 0x00F0
TAG_NAME     = 0x00F4
TAG_ID       = 0x00F6
TAG_FLAGS    = 0x00F7
TAG_PARENT   = 0x00FC
TAG_MATRIX   = 0x00F9
TAG_ANIM_NMB = 0x00FA
TAG_SKIN_NMB = 0x00FB
TAG_VERTS    = 0x00F1

TAG_ANIM_TRACK = 0x02E8
TAG_ANIM_KEY   = 0x02E9
TAG_KEY_POS    = 0x02FA
TAG_KEY_ROT    = 0x02FB
TAG_KEY_SCALE  = 0x02FC
TAG_TRK_POS    = 0x02EA
TAG_TRK_ROT    = 0x02EB
TAG_TRK_SCALE  = 0x02EC
TAG_TRK_EXTRA  = 0x02ED

TAG_SKIN_BLOCK = 0x02EE
TAG_SKIN_INFL  = 0x02EF
TAG_SKIN_PAIRS = 0x02F0
TAG_SKIN_BIND  = 0x02F1

TAG_SEQ_LIST   = 0x02E6
TAG_SEQ_ENTRY  = 0x02E7

_CHAN_COMPS = {2: 3, 3: 3, 7: 4}


def _quat_from_file(q):
    w, x, y, z = q
    return (-x, -y, -z, w)


def _iter_children(d, start, end):
    p = start
    n = len(d)
    while p + 6 <= end and p + 6 <= n:
        tag = _u16(d, p)
        eo = _u32(d, p + 2)
        if eo < p + 6 or eo > end:
            return
        yield p, tag, eo
        p = eo


def _find_top_chunk(d, tag, span=None):
    if len(d) < 6:
        return None
    if span is not None:
        lo, hi = span
        lo = lo + 6
    else:
        lo, hi = 6, min(_u32(d, 2), len(d))
    for pos, t, eo in _iter_children(d, lo, min(hi, len(d))):
        if t == tag:
            return pos, eo
    return None


def quat_normalize(q):
    x, y, z, w = q
    m = math.sqrt(x * x + y * y + z * z + w * w)
    if m < 1e-12:
        return (0.0, 0.0, 0.0, 1.0)
    return (x / m, y / m, z / m, w / m)


def quat_slerp(a, b, t):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    dot = ax * bx + ay * by + az * bz + aw * bw
    if dot < 0.0:
        bx, by, bz, bw = -bx, -by, -bz, -bw
        dot = -dot
    if dot > 0.9995:
        rx = ax + (bx - ax) * t
        ry = ay + (by - ay) * t
        rz = az + (bz - az) * t
        rw = aw + (bw - aw) * t
        return quat_normalize((rx, ry, rz, rw))
    theta0 = math.acos(max(-1.0, min(1.0, dot)))
    theta = theta0 * t
    sin0 = math.sin(theta0)
    s0 = math.sin(theta0 - theta) / sin0
    s1 = math.sin(theta) / sin0
    return (ax * s0 + bx * s1, ay * s0 + by * s1,
            az * s0 + bz * s1, aw * s0 + bw * s1)


def trs_to_matrix(pos, quat, scale):
    x, y, z, w = quat_normalize(quat)
    sx, sy, sz = scale
    xx, yy, zz = x * x, y * y, z * z
    xy, xz, yz = x * y, x * z, y * z
    wx, wy, wz = w * x, w * y, w * z
    return [
        (1 - 2 * (yy + zz)) * sx, 2 * (xy + wz) * sx, 2 * (xz - wy) * sx, 0.0,
        2 * (xy - wz) * sy, (1 - 2 * (xx + zz)) * sy, 2 * (yz + wx) * sy, 0.0,
        2 * (xz + wy) * sz, 2 * (yz - wx) * sz, (1 - 2 * (xx + yy)) * sz, 0.0,
        pos[0], pos[1], pos[2], 1.0,
    ]


def mat_mul(a, b):
    r = [0.0] * 16
    for i in range(4):
        ai = i * 4
        a0, a1, a2, a3 = a[ai], a[ai + 1], a[ai + 2], a[ai + 3]
        for j in range(4):
            r[ai + j] = (a0 * b[j] + a1 * b[4 + j] +
                         a2 * b[8 + j] + a3 * b[12 + j])
    return r


def mat_identity():
    return [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]


def mat_transform_point(m, p):
    x, y, z = p
    return (
        x * m[0] + y * m[4] + z * m[8]  + m[12],
        x * m[1] + y * m[5] + z * m[9]  + m[13],
        x * m[2] + y * m[6] + z * m[10] + m[14],
    )


def parse_nodes(d, span=None):
    if span is None:
        hit = _find_top_chunk(d, TAG_OBJ)
    else:
        hit = None
        lo, hi = span
        i = d.find(b"\xF0\x00", lo, hi)
        while i != -1:
            eo = _u32(d, i + 2)
            if i + 8 <= hi and d[i + 6:i + 8] == b"\xF4\x00" and i + 6 < eo <= hi:
                hit = (i, eo)
                break
            i = d.find(b"\xF0\x00", i + 2, hi)
    if not hit:
        return []

    nodes = []

    def walk(pos, eo, parent_idx):
        idx = len(nodes)
        nd = {
            "offset": pos, "end": eo, "index": idx, "parent_index": parent_idx,
            "name": None, "id": None, "matrix": None,
            "anim_nmb": None, "skin_nmb": None,
            "is_mesh": False, "nverts": 0, "verts_off": None,
            "parent": None,
        }
        nodes.append(nd)
        p = pos + 6
        while p + 6 <= eo:
            tag = _u16(d, p)
            ceo = _u32(d, p + 2)
            if ceo < p + 6 or ceo > eo:
                break
            if tag == TAG_OBJ:
                walk(p, ceo, idx)
            elif tag == TAG_NAME:
                s = d.find(b"\x00", p + 6, ceo)
                if s == -1:
                    s = ceo
                nd["name"] = d[p + 6:s].decode("ascii", errors="ignore").strip()
            elif tag == TAG_ID and ceo - p - 6 >= 2:
                nd["id"] = _u16(d, p + 6)
            elif tag == TAG_PARENT and ceo - p - 6 >= 4:
                v = _u32(d, p + 6)
                nd["parent"] = -1 if v == 0xFFFFFFFF else v
            elif tag == TAG_MATRIX and ceo - p - 6 >= 64:
                nd["matrix"] = list(struct.unpack_from("<16f", d, p + 6))
            elif tag == TAG_ANIM_NMB and ceo - p - 6 >= 4:
                v = _u32(d, p + 6)
                nd["anim_nmb"] = None if v == 0xFFFFFFFF else v
            elif tag == TAG_SKIN_NMB and ceo - p - 6 >= 4:
                v = _u32(d, p + 6)
                nd["skin_nmb"] = None if v == 0xFFFFFFFF else v
            elif tag == TAG_VERTS:
                nd["is_mesh"] = True
                nd["nverts"] = _u32(d, p + 6)
                nd["verts_off"] = p + 10
            p = ceo

    walk(hit[0], hit[1], None)
    return nodes


def _read_track(d, pos, eo):
    ctype = _u32(d, pos + 6)
    kfc = _u32(d, pos + 10)
    comps = _CHAN_COMPS.get(ctype)
    times, values = [], []
    if comps:
        stride = 4 + comps * 4
        n = max(0, min(kfc, (eo - pos - 14) // stride))
        for r in struct.iter_unpack("<%df" % (1 + comps), bytes(d[pos + 14:pos + 14 + n * stride])):
            times.append(r[0])
            values.append(r[1:])
    return {"ctype": ctype, "comps": comps or 0,
            "times": times, "values": values}


def parse_anim_track(d, span=None):
    hit = _find_top_chunk(d, TAG_ANIM_TRACK, span)
    if not hit:
        return []
    e8s, e8e = hit
    if _u32(d, e8s + 6) == 0:
        return []

    keys = []
    for pos, tag, eo in _iter_children(d, e8s + 10, e8e):
        if tag != TAG_ANIM_KEY:
            continue
        key = {
            "index": len(keys), "offset": pos,
            "base_pos": (0.0, 0.0, 0.0),
            "base_rot": (0.0, 0.0, 0.0, 1.0),
            "base_scale": (1.0, 1.0, 1.0),
            "pos_track": None, "rot_track": None, "scale_track": None, "plain": True,
        }
        for sp, st, se in _iter_children(d, pos + 10, eo):
            if st in (TAG_KEY_POS, TAG_KEY_ROT, TAG_KEY_SCALE):
                key["plain"] = False
            if st == TAG_KEY_POS and se - sp - 6 >= 12:
                key["base_pos"] = _F3.unpack_from(d, sp + 6)
            elif st == TAG_KEY_ROT and se - sp - 6 >= 16:
                key["base_rot"] = _quat_from_file(_F4.unpack_from(d, sp + 6))
            elif st == TAG_KEY_SCALE and se - sp - 6 >= 12:
                key["base_scale"] = _F3.unpack_from(d, sp + 6)
            elif st == TAG_TRK_POS:
                key["pos_track"] = _read_track(d, sp, se)
            elif st == TAG_TRK_ROT:
                trk = _read_track(d, sp, se)
                if trk["comps"] == 4:
                    trk["values"] = [_quat_from_file(v) for v in trk["values"]]
                key["rot_track"] = trk
            elif st == TAG_TRK_SCALE:
                key["scale_track"] = _read_track(d, sp, se)
        fmin = fmax = 0.0
        seen = False
        for tk in (key["pos_track"], key["rot_track"], key["scale_track"]):
            if tk and tk["times"]:
                t0, t1 = tk["times"][0], tk["times"][-1]
                if not seen:
                    fmin, fmax, seen = t0, t1, True
                else:
                    fmin = min(fmin, t0)
                    fmax = max(fmax, t1)
        key["frame_min"] = fmin
        key["frame_max"] = fmax
        keys.append(key)
    return keys


def parse_skins(d, span=None):
    hit = _find_top_chunk(d, TAG_SKIN_BLOCK, span)
    if not hit:
        return []
    ees, eee = hit
    entries = []
    cur = None
    for pos, tag, eo in _iter_children(d, ees + 10, eee):
        if tag == TAG_SKIN_INFL:
            cur = {"vert_count": _u32(d, pos + 6),
                   "pair_count": _u32(d, pos + 10),
                   "offsets": None, "pairs": [],
                   "bind_local": [], "mesh_name": None}
            vc = cur["vert_count"]
            arr_start = pos + 14
            narr = max(0, (eo - arr_start) // 4)
            counts = [_u32(d, arr_start + 4 * (k + 1))
                      for k in range(min(vc, narr - 1))]
            if len(counts) < vc:
                counts += [0] * (vc - len(counts))
            offs = [0]
            acc = 0
            for c in counts:
                acc += c
                offs.append(acc)
            cur["offsets"] = offs
            entries.append(cur)
        elif tag == TAG_SKIN_PAIRS and cur is not None:
            npr = (eo - pos - 6) // 8
            base = pos + 6
            cur["pairs"] = [(_u32(d, base + 8 * k), _f32(d, base + 8 * k + 4))
                            for k in range(npr)]
        elif tag == TAG_SKIN_BIND and cur is not None:
            for sp, st, se in _iter_children(d, pos + 6, eo):
                if st != 0x02F2:
                    continue
                if cur["bind_local"]:
                    break
                q = sp + 6
                s = d.find(b"\x00", q, se)
                if s == -1:
                    s = se
                cur["mesh_name"] = d[q:s].decode("ascii",
                                                 errors="ignore").strip()
                nvec = (se - (s + 1)) // 12
                cur["bind_local"] = list(
                    struct.iter_unpack("<fff", d[s + 1:s + 1 + nvec * 12]))
            cur = None
    ok = []
    for e in entries:
        if (e["offsets"] and e["offsets"][-1] == len(e["pairs"])
                and len(e["bind_local"]) == len(e["pairs"])):
            ok.append(e)
        else:
            ok.append(e)
    return ok


def parse_skin(d):
    entries = parse_skins(d)
    return entries[0] if entries else None


SEQ_MIN_DURATION_MS = 0.5


def sequence_fps(seq):
    span = abs(float(seq.get("end", 0.0)) - float(seq.get("start", 0.0)))
    dur = max(SEQ_MIN_DURATION_MS, float(seq.get("duration_ms", 0.0) or 0.0))
    if span <= 0.0:
        return 0.0
    return span * 1000.0 / dur


def parse_sequences(d, span=None):
    hit = _find_top_chunk(d, TAG_SEQ_LIST, span)
    if not hit:
        return []
    e6s, e6e = hit
    out = []
    for pos, tag, eo in _iter_children(d, e6s + 10, e6e):
        if tag != TAG_SEQ_ENTRY:
            continue
        q = pos + 6
        s = d.find(b"\x00", q, eo)
        if s == -1:
            continue
        name = d[q:s].decode("ascii", errors="ignore").strip()
        b = s + 1
        if b + 20 > eo:
            out.append({"name": name, "start": 0.0, "end": 0.0,
                        "duration_ms": 0.0, "action_frame": None,
                        "span": 0.0, "fps": 0.0, "reverse": False})
            continue
        f0 = _f32(d, b)
        f1 = _f32(d, b + 4)
        dur = _f32(d, b + 8)
        act = _u32(d, b + 16)
        q = {"name": name, "start": f0, "end": f1,
             "duration_ms": dur,
             "action_frame": act if act else None,
             "span": abs(f1 - f0),
             "reverse": f1 < f0}
        q["fps"] = sequence_fps(q)
        out.append(q)
    return out


def _sample_track(track, frame, default):
    if track is None or not track["times"]:
        return default
    times = track["times"]
    vals = track["values"]
    n = len(times)
    if frame <= times[0]:
        return vals[0]
    if frame >= times[-1]:
        return vals[-1]
    lo = track.get("_cur", 0)
    if lo >= n - 1 or not (times[lo] <= frame):
        lo = 0
    if times[lo] <= frame < times[lo + 1]:
        hi = lo + 1
    elif lo + 2 < n and times[lo + 1] <= frame < times[lo + 2]:
        lo += 1
        hi = lo + 1
    else:
        lo, hi = 0, n - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if times[mid] <= frame:
                lo = mid
            else:
                hi = mid
    track["_cur"] = lo
    t0, t1 = times[lo], times[hi]
    span = (t1 - t0) or 1.0
    a = (frame - t0) / span
    v0, v1 = vals[lo], vals[hi]
    if len(v0) == 4:
        return quat_slerp(v0, v1, a)
    return tuple(c0 + (c1 - c0) * a for c0, c1 in zip(v0, v1))


class TplAnimation:

    def __init__(self, data, node_span=None, tracks=True):
        self.data = data
        self.nodes = parse_nodes(data, node_span)
        self.keys = parse_anim_track(data, node_span) if tracks else []
        self.skins = parse_skins(data, node_span)
        self.sequences = parse_sequences(data, node_span)

        self.skin = self.skins[0] if self.skins else None

        nkeys = len(self.keys)

        self.key_to_node = {k["index"]: None for k in self.keys}
        self.node_to_key = {}
        for ni, nd in enumerate(self.nodes):
            an = nd.get("anim_nmb")
            if an is not None and 0 <= an < nkeys:
                self.key_to_node[an] = ni
                self.node_to_key[ni] = self.keys[an]
                if self.keys[an]["plain"] and nd.get("matrix") is not None:
                    from wr_tplfile import split
                    p, q, z = split(nd["matrix"])
                    self.keys[an].update(base_pos=tuple(map(float, p)), base_rot=_quat_from_file(tuple(map(float, q))),
                                         base_scale=tuple(map(float, z)), plain=False)

        self.node_to_skin = {}
        name_to_entry = {}
        for e in self.skins:
            if e.get("mesh_name"):
                name_to_entry.setdefault(e["mesh_name"], e)
        for ni, nd in enumerate(self.nodes):
            sn = nd.get("skin_nmb")
            entry = None
            if sn is not None and 0 <= sn < len(self.skins):
                entry = self.skins[sn]
            if entry is None and nd.get("name") in name_to_entry:
                entry = name_to_entry[nd["name"]]
            if entry is not None and nd.get("is_mesh"):
                if entry["vert_count"] == nd.get("nverts", 0):
                    self.node_to_skin[ni] = entry

        self.id_to_node = {}
        for ni, nd in enumerate(self.nodes):
            if nd["id"] is not None:
                self.id_to_node.setdefault(nd["id"], ni)
        self._name_to_node = {}
        for ni, nd in enumerate(self.nodes):
            if nd["name"]:
                self._name_to_node.setdefault(nd["name"], ni)
        self._skinname_to_entry = name_to_entry
        vc_map = {}
        for e in self.skins:
            vc_map.setdefault(e["vert_count"], []).append(e)
        self.skin_by_vcount = {vc: es[0] for vc, es in vc_map.items()
                               if len(es) == 1}

        fmins = [k["frame_min"] for k in self.keys] or [0.0]
        fmaxs = [k["frame_max"] for k in self.keys] or [0.0]
        self.frame_min = min(fmins)
        self.frame_max = max(fmaxs)

        self._fp_to_node = {}
        dup = set()
        for ni, nd in enumerate(self.nodes):
            fp = self._node_fingerprint(nd)
            if fp is None:
                continue
            if fp in self._fp_to_node or fp in dup:
                self._fp_to_node.pop(fp, None)
                dup.add(fp)
                continue
            self._fp_to_node[fp] = ni

        order = []
        seen = [False] * len(self.nodes)
        for ni in range(len(self.nodes)):
            chain = []
            cur = ni
            while cur is not None and not seen[cur]:
                chain.append(cur)
                seen[cur] = True
                cur = self.nodes[cur].get("parent_index")
            order.extend(reversed(chain))
        self._topo = order
        self._parents = [nd.get("parent_index") for nd in self.nodes]

        self._bone_ids = sorted({p[0] for e in self.skins for p in e["pairs"]})
        self._bone_slot_node = [self.id_to_node.get(b) for b in self._bone_ids]
        bone_slot = {b: i for i, b in enumerate(self._bone_ids)}

        for e in self.skins:
            slots = []
            wts = []
            lx = []; ly = []; lz = []
            for (bid, w), l in zip(e["pairs"], e["bind_local"]):
                slots.append(bone_slot.get(bid, -1))
                wts.append(w)
                lx.append(l[0]); ly.append(l[1]); lz.append(l[2])
            e["_slots"] = slots
            e["_w"] = wts
            e["_lx"] = lx; e["_ly"] = ly; e["_lz"] = lz
            if _np is not None and slots and min(slots) >= 0:
                offs = e["offsets"]
                counts_ok = all(offs[i + 1] > offs[i]
                                for i in range(len(offs) - 1))
                if counts_ok:
                    e["_npS"] = _np.asarray(slots, dtype=_np.intp)
                    e["_npW"] = _np.asarray(wts, dtype=_np.float64)
                    e["_npL"] = _np.column_stack((
                        _np.asarray(lx), _np.asarray(ly), _np.asarray(lz)))
                    e["_npO"] = _np.asarray(offs[:-1], dtype=_np.intp)
                    ws = _np.add.reduceat(e["_npW"], e["_npO"])
                    e["_npWS"] = None if _np.allclose(ws, 1.0, atol=1e-4)\
                        else ws

        self._cache_frame = None
        self._cache_world = None
        self._cache_bone_world = None
        self._cache_bone_mats = None
        self._skin_result = {}
        self._static_world = None
        self._obj_cache = {}
        self._obj_ident_cache = {}
        self._rigid_vcache = {}

        self._np_world = None
        self._np_local_base = None
        self._np_bone_nodes = None
        self._np_bone_missing = None
        self._skin_np_cache = {}
        self._pose32_cache = {}
        self._base_np32_cache = {}
        self._static_np_cache = {}
        if _np is not None and self.nodes:
            mats = [(nd["matrix"] if nd["matrix"] is not None
                     else mat_identity()) for nd in self.nodes]
            self._np_local_base = _np.asarray(
                mats, dtype=_np.float64).reshape(-1, 4, 4)
            if self._bone_ids:
                idxs = [(n if n is not None else 0)
                        for n in self._bone_slot_node]
                miss = [n is None for n in self._bone_slot_node]
                self._np_bone_nodes = _np.asarray(idxs, dtype=_np.intp)
                self._np_bone_missing = (_np.asarray(miss, dtype=bool)
                                         if any(miss) else None)

    def _node_fingerprint(self, nd):
        off = nd.get("verts_off")
        n = nd.get("nverts", 0)
        if off is None or n <= 0:
            return None
        d = self.data
        try:
            pick = (0, n // 2, n - 1)
            vs = []
            for k in pick:
                vs.append(tuple(round(c, 5)
                                for c in _F3.unpack_from(d, off + 12 * k)))
            return (n, vs[0], vs[1], vs[2])
        except struct.error:
            return None

    @staticmethod
    def _verts_fingerprint(verts):
        n = len(verts)
        if n == 0:
            return None
        pick = (0, n // 2, n - 1)
        return (n, tuple(round(c, 5) for c in verts[pick[0]]),
                   tuple(round(c, 5) for c in verts[pick[1]]),
                   tuple(round(c, 5) for c in verts[pick[2]]))


    @property
    def has_animation(self):
        return bool(self.keys) and self.frame_max > self.frame_min

    @property
    def frame_count(self):
        return int(round(self.frame_max - self.frame_min)) + 1


    def local_node_matrices(self, frame):
        n2k = self.node_to_key
        out = {}
        ident = None
        for ni, nd in enumerate(self.nodes):
            k = n2k.get(ni)
            if k is not None:
                pos = _sample_track(k["pos_track"],   frame, k["base_pos"])
                rot = _sample_track(k["rot_track"],   frame, k["base_rot"])
                scl = _sample_track(k["scale_track"], frame, k["base_scale"])
                out[ni] = trs_to_matrix(pos, rot, scl)
            elif nd["matrix"] is not None:
                out[ni] = nd["matrix"]
            else:
                if ident is None:
                    ident = mat_identity()
                out[ni] = ident
        return out

    def _world_from_local(self, local):
        parents = self._parents
        world = [None] * len(self.nodes)
        if _np is not None:
            n = len(self.nodes)
            L = _np.asarray([local[ni] for ni in range(n)],
                            dtype=_np.float64).reshape(n, 4, 4)
            Wb = _np.empty_like(L)
            done = [False] * n
            dot = _np.dot
            for ni in self._topo:
                p = parents[ni]
                if p is None or p == ni or not done[p]:
                    Wb[ni] = L[ni]
                else:
                    dot(L[ni], Wb[p], out=Wb[ni])
                done[ni] = True
            return list(Wb.reshape(n, 16))
        mm = mat_mul
        for ni in self._topo:
            p = parents[ni]
            if p is None or p == ni or world[p] is None:
                world[ni] = local[ni]
            else:
                world[ni] = mm(local[ni], world[p])
        return world

    def _frame_world_np(self, frame):
        L = self._np_local_base.copy()
        for ni, k in self.node_to_key.items():
            pos = _sample_track(k["pos_track"],   frame, k["base_pos"])
            rot = _sample_track(k["rot_track"],   frame, k["base_rot"])
            scl = _sample_track(k["scale_track"], frame, k["base_scale"])
            L[ni] = _np.asarray(trs_to_matrix(pos, rot, scl),
                                dtype=_np.float64).reshape(4, 4)
        W = _np.empty_like(L)
        parents = self._parents
        done = [False] * len(self.nodes)
        dot = _np.dot
        for ni in self._topo:
            p = parents[ni]
            if p is None or p == ni or not done[p]:
                W[ni] = L[ni]
            else:
                dot(L[ni], W[p], out=W[ni])
            done[ni] = True
        return W

    def world_node_matrices(self, frame):
        if _np is not None and self._np_local_base is not None:
            return list(self._frame_world_np(frame).reshape(-1, 16))
        return self._world_from_local(self.local_node_matrices(frame))

    def static_world_matrices(self):
        if self._static_world is None:
            local = {ni: (nd["matrix"] if nd["matrix"] is not None
                          else mat_identity())
                     for ni, nd in enumerate(self.nodes)}
            self._static_world = self._world_from_local(local)
        return self._static_world

    def rest_world_matrices(self):
        return self.world_node_matrices(self.frame_min)

    def _ensure_frame(self, frame):
        if self._cache_frame == frame and self._cache_world is not None:
            return
        self._cache_frame = frame
        if _np is not None and self._np_local_base is not None:
            W = self._frame_world_np(frame)
            self._np_world = W
            self._cache_world = list(W.reshape(-1, 16))
        else:
            self._np_world = None
            self._cache_world = self._world_from_local(
                self.local_node_matrices(frame))
        bw = {}
        for ni, nd in enumerate(self.nodes):
            bid = nd["id"]
            if bid is not None and bid not in bw:
                bw[bid] = self._cache_world[ni]
        self._cache_bone_world = bw
        if (_np is not None and self._np_world is not None
                and self._np_bone_nodes is not None):
            M = self._np_world[self._np_bone_nodes]
            if self._np_bone_missing is not None:
                M[self._np_bone_missing] = _np.eye(4)
            self._np_R = M[:, :3, :3]
            self._np_T = M[:, 3, :3]
            self._cache_bone_mats = list(M.reshape(-1, 16))
        else:
            ident = mat_identity()
            self._cache_bone_mats = [
                (self._cache_world[n] if n is not None else ident)
                for n in self._bone_slot_node]
            if _np is not None and self._cache_bone_mats:
                M = _np.asarray(self._cache_bone_mats,
                                dtype=_np.float64).reshape(-1, 4, 4)
                self._np_R = M[:, :3, :3]
                self._np_T = M[:, 3, :3]
        self._skin_result.clear()
        self._skin_np_cache.clear()
        self._pose32_cache.clear()


    def skin_entry_for(self, name, vert_count):
        ni = self._node_index_for_name(name)
        if ni is not None and ni in self.node_to_skin:
            return self.node_to_skin[ni]
        base = (name or "").split(" #", 1)[0].split("::")[-1].strip()
        e = self._skinname_to_entry.get(base)
        if e is not None and e["vert_count"] == vert_count:
            return e
        return self.skin_by_vcount.get(vert_count)

    def _skin_np(self, skin):
        key = id(skin)
        vs = self._skin_np_cache.get(key)
        if vs is not None:
            return vs
        L = skin["_npL"]
        W = skin["_npW"]
        O = skin["_npO"]
        S = skin["_npS"]
        Rg = self._np_R[S]
        pts = (L[:, 0, None] * Rg[:, 0, :]
               + L[:, 1, None] * Rg[:, 1, :]
               + L[:, 2, None] * Rg[:, 2, :])
        pts += self._np_T[S]
        pts *= W[:, None]
        vs = _np.add.reduceat(pts, O, axis=0)
        ws = skin["_npWS"]
        if ws is not None:
            vs = vs / ws[:, None]
        self._skin_np_cache[key] = vs
        return vs

    def skin_vertices(self, verts, frame, skin=None, mesh_node=None,
                      name=""):
        if skin is None:
            kind, ref = self._resolve_object(name, verts)
            skin = ref if kind == "skin" else self.skin_entry_for(
                name, len(verts))
        if not skin:
            return verts
        offsets = skin["offsets"]
        if (not offsets or len(verts) + 1 != len(offsets)
                or len(skin["_lx"]) != len(skin["_w"])):
            return verts

        self._ensure_frame(frame)
        cached = self._skin_result.get(id(skin))
        if cached is not None:
            return cached

        npS = skin.get("_npS")
        if npS is not None and _np is not None:
            out = self._skin_np(skin).tolist()
            self._skin_result[id(skin)] = out
            return out

        mats = self._cache_bone_mats
        slots = skin["_slots"]
        wts = skin["_w"]
        lxs = skin["_lx"]; lys = skin["_ly"]; lzs = skin["_lz"]
        out = []
        append = out.append
        start = offsets[0]
        for vi in range(len(verts)):
            end = offsets[vi + 1]
            ax = ay = az = 0.0
            wsum = 0.0
            for pi in range(start, end):
                s = slots[pi]
                if s < 0:
                    continue
                m = mats[s]
                w = wts[pi]
                x = lxs[pi]; y = lys[pi]; z = lzs[pi]
                ax += (x * m[0] + y * m[4] + z * m[8]  + m[12]) * w
                ay += (x * m[1] + y * m[5] + z * m[9]  + m[13]) * w
                az += (x * m[2] + y * m[6] + z * m[10] + m[14]) * w
                wsum += w
            if wsum > 1e-6:
                if 0.999999 < wsum < 1.000001:
                    append((ax, ay, az))
                else:
                    inv = 1.0 / wsum
                    append((ax * inv, ay * inv, az * inv))
            else:
                append(verts[vi])
            start = end
        self._skin_result[id(skin)] = out
        return out


    def _node_index_for_name(self, name):
        if not name:
            return None
        base = name.split(" #", 1)[0].split("::")[-1].strip()
        ni = self._name_to_node.get(base)
        if ni is not None:
            return ni
        for nn, i in self._name_to_node.items():
            if base and (nn.startswith(base) or base.startswith(nn)):
                return i
        return None

    def _resolve_object(self, name, verts):
        fp = None
        v0 = tuple(verts[0]) if verts else None
        ident_key = (id(verts), name, len(verts))
        hit = self._obj_ident_cache.get(ident_key)
        if hit is not None and hit[0] == v0:
            return hit[1]
        fp = self._verts_fingerprint(verts)
        key = (name, len(verts), fp)
        hit = self._obj_cache.get(key)
        if hit is not None:
            self._obj_ident_cache[ident_key] = (v0, hit)
            return hit

        ni = self._fp_to_node.get(fp)
        if ni is None:
            ni = self._node_index_for_name(name)
        if ni is not None:
            entry = self.node_to_skin.get(ni)
            if entry is not None:
                res = ("skin", entry)
            elif self._node_or_ancestor_animated(ni):
                res = ("rigid", ni)
            else:
                res = ("static", None)
        else:
            entry = self.skin_entry_for(name, len(verts))
            res = ("skin", entry) if entry is not None else ("static", None)
        self._obj_cache[key] = res
        self._obj_ident_cache[ident_key] = (v0, res)
        return res

    def _node_or_ancestor_animated(self, ni):
        seen = 0
        cur = ni
        while cur is not None and seen < 512:
            if cur in self.node_to_key:
                return True
            nxt = self.nodes[cur].get("parent_index")
            if nxt == cur:
                break
            cur = nxt
            seen += 1
        return False

    def object_kind(self, name, vert_count, verts=None):
        if verts is not None:
            return self._resolve_object(name, verts)[0]
        if self.skin_entry_for(name, vert_count) is not None:
            return "skin"
        ni = self._node_index_for_name(name)
        if ni is not None and self._node_or_ancestor_animated(ni):
            return "rigid"
        return "static"

    def rigid_object_matrix(self, name, frame):
        ni = self._node_index_for_name(name)
        if ni is None:
            return mat_identity()
        self._ensure_frame(frame)
        m = self._cache_world[ni] if ni < len(self._cache_world) else None
        return m if m is not None else mat_identity()

    def animate_object(self, name, verts, frame, rest_mat=None):
        kind, ref = self._resolve_object(name, verts)
        if kind == "static" and rest_mat is not None:
            m = rest_mat
            m0, m1, m2 = m[0], m[1], m[2]
            m4, m5, m6 = m[4], m[5], m[6]
            m8, m9, m10 = m[8], m[9], m[10]
            m12, m13, m14 = m[12], m[13], m[14]
            return [(x * m0 + y * m4 + z * m8 + m12,
                     x * m1 + y * m5 + z * m9 + m13,
                     x * m2 + y * m6 + z * m10 + m14)
                    for x, y, z in verts]
        if kind == "skin":
            return self.skin_vertices(verts, frame, skin=ref, name=name)
        if kind == "rigid":
            self._ensure_frame(frame)
            m = self._cache_world[ref]
            if _np is not None:
                V = self._rigid_vcache.get(id(verts))
                if (V is None or len(V) != len(verts)
                        or V[0, 0] != verts[0][0]):
                    V = _np.asarray(verts, dtype=_np.float64)
                    self._rigid_vcache[id(verts)] = V
                M = _np.asarray(m, dtype=_np.float64).reshape(4, 4)
                out = V @ M[:3, :3] + M[3, :3]
                return out.tolist()
            m0, m1, m2 = m[0], m[1], m[2]
            m4, m5, m6 = m[4], m[5], m[6]
            m8, m9, m10 = m[8], m[9], m[10]
            m12, m13, m14 = m[12], m[13], m[14]
            return [(x * m0 + y * m4 + z * m8 + m12,
                     x * m1 + y * m5 + z * m9 + m13,
                     x * m2 + y * m6 + z * m10 + m14)
                    for x, y, z in verts]
        return verts


    def _base_np32(self, verts):
        key = id(verts)
        hit = self._base_np32_cache.get(key)
        if hit is not None:
            arr, guard = hit
            if len(arr) == len(verts) and guard == tuple(verts[0]):
                return arr
        arr = _np.asarray(verts, dtype=_np.float32)
        self._base_np32_cache[key] = (arr, tuple(verts[0]))
        return arr

    def pose_objects_np(self, objects, frame):
        if _np is None:
            raise RuntimeError("pose_objects_np requires NumPy")
        self._ensure_frame(frame)
        out = []
        for o in objects:
            verts = o.get("verts") or []
            if not verts:
                out.append(None)
                continue
            name = o.get("name", "")
            kind, ref = self._resolve_object(name, verts)
            if kind == "skin":
                if ref is None:
                    out.append(self._base_np32(verts))
                    continue
                key = id(ref)
                a = self._pose32_cache.get(key)
                if a is None:
                    if (ref.get("_npS") is not None and ref["offsets"]
                            and len(verts) + 1 == len(ref["offsets"])):
                        a = self._skin_np(ref).astype(_np.float32)
                    else:
                        a = _np.asarray(
                            self.skin_vertices(verts, frame, skin=ref,
                                               name=name),
                            dtype=_np.float32)
                    self._pose32_cache[key] = a
                out.append(a)
            elif kind == "rigid":
                if self._np_world is not None:
                    M = self._np_world[ref]
                else:
                    M = _np.asarray(self._cache_world[ref],
                                    dtype=_np.float64).reshape(4, 4)
                base = self._base_np32(verts)
                out.append((base @ M[:3, :3] + M[3, :3])
                           .astype(_np.float32))
            else:
                rm = o.get("rest_mat")
                if rm is None:
                    out.append(self._base_np32(verts))
                    continue
                key = (id(verts), id(rm))
                a = self._static_np_cache.get(key)
                if a is None:
                    M = _np.asarray(rm, dtype=_np.float64).reshape(4, 4)
                    a = (self._base_np32(verts).astype(_np.float64)
                         @ M[:3, :3] + M[3, :3]).astype(_np.float32)
                    self._static_np_cache[key] = a
                out.append(a)
        return out


def has_animation(data):
    hit = _find_top_chunk(data, TAG_ANIM_TRACK)
    if not hit:
        return False
    return _u32(data, hit[0] + 6) > 0


def summary(data):
    keys = parse_anim_track(data)
    if not keys:
        return None
    fmin = min(k["frame_min"] for k in keys)
    fmax = max(k["frame_max"] for k in keys)
    skins = parse_skins(data)
    seqs = parse_sequences(data)
    return {
        "node_count": len(keys),
        "frame_min": fmin, "frame_max": fmax,
        "frame_count": int(round(fmax - fmin)) + 1,
        "pos_tracks": sum(1 for k in keys if k["pos_track"]),
        "rot_tracks": sum(1 for k in keys if k["rot_track"]),
        "scale_tracks": sum(1 for k in keys if k["scale_track"]),
        "skin_verts": sum(s["vert_count"] for s in skins),
        "skin_pairs": sum(s["pair_count"] for s in skins),
        "sequences": [(s["name"], s["start"], s["end"]) for s in seqs],
    }


def apply_to_objects(anim, objects, frame):
    if anim is None or not anim.has_animation:
        return objects
    out = []
    for o in objects:
        nd = dict(o)
        verts = o.get("verts") or []
        if verts:
            nd["verts"] = anim.animate_object(o.get("name", ""), verts, frame)
        out.append(nd)
    return out


if __name__ == "__main__":
    import sys
    for fn in sys.argv[1:]:
        d = open(fn, "rb").read()
        print("=== %s ===" % fn)
        s = summary(d)
        if not s:
            print("  (no animation)")
            continue
        for k, v in s.items():
            if k == "sequences":
                print("  sequences:")
                for nm, f0, f1 in v:
                    print("    %-18s %6.0f .. %6.0f" % (nm, f0, f1))
            else:
                print("  %-12s %s" % (k, v))
        a = TplAnimation(d)
        mapped = sum(1 for v in a.key_to_node.values() if v is not None)
        print("  mapped keys : %d / %d (exact, via FA 00)" % (mapped, len(a.keys)))
        print("  skinned meshes:")
        for ni, e in a.node_to_skin.items():
            print("    node %-20s -> skin %r (%d verts, %d pairs)"
                  % (a.nodes[ni]["name"], e["mesh_name"],
                     e["vert_count"], e["pair_count"]))