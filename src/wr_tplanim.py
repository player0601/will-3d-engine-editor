
import math
import struct

import obj_to_lg as W

T_TPL       = b"\xE4\x02"
T_TPL_HDR   = b"\xE5\x02"
T_SKINLIST  = b"\xEE\x02"
T_ANIMLIST  = b"\xE8\x02"
T_ANIMKEY   = b"\xE9\x02"
T_SEQLIST   = b"\xE6\x02"
T_SEQ       = b"\xE7\x02"
T_BVOLLIST  = b"\xF9\x02"
T_BVOL      = b"\xF8\x02"
T_NAMEDSEL  = b"\x1D\x02"
T_BASE_POS  = b"\xFA\x02"
T_BASE_ROT  = b"\xFB\x02"
T_BASE_SCL  = b"\xFC\x02"
T_TRK_POS   = b"\xEA\x02"
T_TRK_ROT   = b"\xEB\x02"
T_TRK_SCL   = b"\xEC\x02"

CH_VEC3 = 2
CH_QUAT = 7

LPTA_MAGIC = b"LPTA"


def _f(v):
    return struct.pack("<f", float(v))


def _u32(v):
    return struct.pack("<I", int(v) & 0xFFFFFFFF)


def _name40(s):
    b = (s or "").encode("ascii", "ignore")[:0x3F]
    return b + b"\x00" * (0x40 - len(b))


def _cstr(s):
    return (s or "").encode("ascii", "ignore") + b"\x00"


def _lerp(a, b, t):
    return a + (b - a) * t


def sample_vec3(keys, frame_count):
    if not keys:
        return [(0.0, 0.0, 0.0)] * frame_count
    ks = sorted(keys, key=lambda k: k[0])
    out = []
    for f in range(frame_count):
        if f <= ks[0][0]:
            out.append(tuple(ks[0][1]))
            continue
        if f >= ks[-1][0]:
            out.append(tuple(ks[-1][1]))
            continue
        for i in range(len(ks) - 1):
            f0, v0 = ks[i]
            f1, v1 = ks[i + 1]
            if f0 <= f <= f1:
                t = 0.0 if f1 == f0 else (f - f0) / float(f1 - f0)
                out.append(tuple(_lerp(v0[k], v1[k], t) for k in range(3)))
                break
    return out


def quat_identity():
    return (1.0, 0.0, 0.0, 0.0)


def quat_axis_angle(axis, degrees):
    x, y, z = axis
    l = math.sqrt(x * x + y * y + z * z) or 1.0
    x, y, z = x / l, y / l, z / l
    h = math.radians(degrees) * 0.5
    s = math.sin(h)
    return (math.cos(h), x * s, y * s, z * s)


def _qnorm(q):
    l = math.sqrt(sum(c * c for c in q)) or 1.0
    return tuple(c / l for c in q)


def sample_quat(keys, frame_count):
    if not keys:
        return [quat_identity()] * frame_count
    ks = sorted(keys, key=lambda k: k[0])
    out = []
    for f in range(frame_count):
        if f <= ks[0][0]:
            out.append(_qnorm(ks[0][1])); continue
        if f >= ks[-1][0]:
            out.append(_qnorm(ks[-1][1])); continue
        for i in range(len(ks) - 1):
            f0, q0 = ks[i]
            f1, q1 = ks[i + 1]
            if f0 <= f <= f1:
                t = 0.0 if f1 == f0 else (f - f0) / float(f1 - f0)
                if sum(a * b for a, b in zip(q0, q1)) < 0.0:
                    q1 = tuple(-c for c in q1)
                out.append(_qnorm(tuple(_lerp(q0[k], q1[k], t)
                                        for k in range(4))))
                break
    return out


def _track_chunk(tag, channel_type, samples):
    comps = 3 if channel_type == CH_VEC3 else 4
    body = bytearray()
    body += _u32(channel_type)
    body += _u32(len(samples))
    for fr, v in samples:
        body += _f(fr)
        for k in range(comps):
            body += _f(v[k])
    return W.Chunk(tag, bytes(body))


def anim_key_chunk(pos_samples=None, rot_samples=None, scale_samples=None,
                   base_pos=(0.0, 0.0, 0.0), base_rot=None,
                   base_scale=(1.0, 1.0, 1.0)):
    if base_rot is None:
        base_rot = quat_identity()
    k = W.Chunk(T_ANIMKEY, _u32(0))
    k.add(W.Chunk(T_BASE_POS, _f(base_pos[0]) + _f(base_pos[1]) + _f(base_pos[2])))
    if pos_samples:
        k.add(_track_chunk(T_TRK_POS, CH_VEC3, pos_samples))
    k.add(W.Chunk(T_BASE_ROT, b"".join(_f(c) for c in base_rot)))
    if rot_samples:
        k.add(_track_chunk(T_TRK_ROT, CH_QUAT, rot_samples))
    k.add(W.Chunk(T_BASE_SCL,
                  _f(base_scale[0]) + _f(base_scale[1]) + _f(base_scale[2])))
    if scale_samples:
        k.add(_track_chunk(T_TRK_SCL, CH_VEC3, scale_samples))
    return k


def sequence_chunk(name, start, end, duration_ms, action_frame=0):
    body = _cstr(name) + _f(start) + _f(end) + _f(duration_ms)\
        + _u32(0) + _u32(action_frame)
    return W.Chunk(T_SEQ, body)


NODE_FC_GROUP = 8
NODE_FC_MESH = 0


def _node(name, node_id, matrix=None, anim_no=None, skin_no=None,
          extra=None, children=(), fc=NODE_FC_GROUP):
    n = W.Chunk(W.T_F0)
    n.add(W.Chunk(W.T_F4, _cstr(name)))
    n.add(W.Chunk(W.T_F6, struct.pack("<H", node_id)))
    n.add(W.Chunk(b"\xF7\x00", _u32(0)))
    n.add(W.Chunk(b"\xFC\x00", _u32(fc)))
    n.add(W.Chunk(W.T_F9, matrix if matrix is not None else W.matrix16()))
    n.add(W.Chunk(b"\xFA\x00", _u32(0xFFFFFFFF if anim_no is None else anim_no)))
    n.add(W.Chunk(b"\xFB\x00", _u32(0xFFFFFFFF if skin_no is None else skin_no)))
    for c in (extra or ()):
        n.add(c)
    for c in children:
        n.add(c)
        n.add(W.Chunk(W.T_01))
    if extra and not children:
        n.add(W.Chunk(W.T_01))
    return n


def balance_node_ends(tpl):
    fixed = 0

    def visit(c):
        n = 0
        kids = []
        for i, k in enumerate(c.kids):
            kids.append(k)
            if k.tag == W.T_F0:
                n += visit(k)
                if i + 1 >= len(c.kids) or c.kids[i + 1].tag != W.T_01:
                    kids.append(W.Chunk(W.T_01))
                    n += 1
        c.kids = kids
        return n

    for k in tpl.kids:
        if k.tag == W.T_F0:
            fixed += visit(k)
    return fixed


def build_template(name, mesh_chunks, sequences, anim_keys,
                   cls="", script="", animated_node_name=None,
                   bounds=None, mesh_objects=None):
    kids = list(mesh_chunks)
    if anim_keys:
        null_name = animated_node_name or (name + "_null")
        inner = [_node(null_name, 4, anim_no=0, children=kids)]
    else:
        inner = kids
    actor = _node(name, 3, children=inner)
    third = _node("ThirdObj", 2, children=[actor])
    second = _node("SecondObj", 1, children=[third])
    root = _node("root", 0, children=[second])

    tpl = W.Chunk(T_TPL)
    tpl.add(W.Chunk(T_TPL_HDR, LPTA_MAGIC + _cstr(name) + _cstr(cls)))
    tpl.add(root)
    tpl.add(W.Chunk(W.T_01))
    tpl.add(W.Chunk(T_SKINLIST, _u32(0)))

    al = W.Chunk(T_ANIMLIST, _u32(len(anim_keys)))
    for k in anim_keys:
        al.add(k)
    if anim_keys:
        al.add(W.Chunk(W.T_01))
    tpl.add(al)

    sl = W.Chunk(T_SEQLIST, _u32(len(sequences)))
    for (sn, s0, s1, dur) in sequences:
        sl.add(sequence_chunk(sn, s0, s1, dur))
    sl.add(W.Chunk(W.T_01))
    tpl.add(sl)

    if bounds is None and mesh_objects:
        got = [bounds_of(m) for m in mesh_objects]
        got = [g for g in got if g]
        if got:
            bounds = (tuple(min(g[0][i] for g in got) for i in range(3)),
                      tuple(max(g[1][i] for g in got) for i in range(3)))
            bounds = swept_bounds(bounds, anim_offsets(anim_keys))
    bl = W.Chunk(T_BVOLLIST, _u32(len(sequences)))
    for _sq in sequences:
        bl.add(W.Chunk(T_BVOL, bvol_payload(bounds)))
    tpl.add(bl)

    tpl.add(W.property_sheet(script or ""))
    tpl.add(W.Chunk(T_NAMEDSEL, _u32(0)))
    tpl.add(W.Chunk(W.T_01))
    fix_node_ids(tpl)
    return tpl


def tpl_node_ids(tpl):
    ids = []

    def visit(c):
        for k in c.kids:
            if k.tag == W.T_F6 and len(k.payload) >= 2:
                ids.append(struct.unpack_from("<H", k.payload, 0)[0])
                break
        else:
            ids.append(None)
        for k in c.kids:
            if k.tag == W.T_F0:
                visit(k)

    for k in tpl.kids:
        if k.tag == W.T_F0:
            visit(k)
    return ids


def _kid(c, tag):
    for k in c.kids:
        if k.tag == tag:
            return k
    return None


def _node_nm(c):
    k = _kid(c, W.T_F4)
    if k is None:
        return ""
    z = k.payload.find(b"\x00")
    return (k.payload[:z] if z >= 0 else k.payload).decode("latin1", "ignore").strip()


def fix_double_binding(tpl):
    hdr = _kid(tpl, T_TPL_HDR)
    if hdr is None or len(hdr.payload) < 5:
        return 0
    z = hdr.payload.find(b"\x00", 4)
    tname = hdr.payload[4:z if z >= 0 else None].decode("latin1", "ignore").strip()
    fixed = [0]

    def fa_of(c):
        k = _kid(c, b"\xFA\x00")
        return struct.unpack_from("<I", k.payload, 0)[0] if k is not None and len(k.payload) >= 4 else 0xFFFFFFFF

    def walk(c):
        for k in c.kids:
            if k.tag != W.T_F0:
                continue
            if (_node_nm(k) == tname and _kid(k, W.T_F1) is None
                    and fa_of(k) != 0xFFFFFFFF):
                v = fa_of(k)
                same = [g for g in k.kids if g.tag == W.T_F0 and _node_nm(g) == tname
                        and _kid(g, W.T_F1) is not None and fa_of(g) == v]
                if same:
                    _kid(k, b"\xFA\x00").payload = struct.pack("<I", 0xFFFFFFFF)
                    fixed[0] += 1
            walk(k)

    walk(tpl)
    return fixed[0]


def fix_node_ids(tpl):
    nb = (fix_double_binding(tpl) + balance_node_ends(tpl)
          + close_seq_list(tpl))
    return nb + _fix_node_ids(tpl)


def close_seq_list(tpl):
    n = 0
    kids = []
    for i, k in enumerate(tpl.kids):
        kids.append(k)
        if k.tag != T_SEQLIST:
            continue
        inner = bool(k.kids) and k.kids[-1].tag == W.T_01
        after = i + 1 < len(tpl.kids) and tpl.kids[i + 1].tag == W.T_01
        if not inner and not after:
            kids.append(W.Chunk(W.T_01))
            n += 1
    if n:
        tpl.kids[:] = kids
    return n


def _fix_node_ids(tpl):
    ids = tpl_node_ids(tpl)
    if not ids or sorted(i for i in ids if i is not None) == list(range(len(ids))):
        return 0
    import wr_lgedit_core as core
    n = 0
    for k in tpl.kids:
        if k.tag == W.T_F0:
            n += core._renumber_node_ids(k)[2]
    return n


T_TPLLIST = b"\xEA\x01"


def anim_offsets(anim_keys):
    import struct as _st
    out = []
    for k in (anim_keys or []):
        for ch in getattr(k, "kids", []):
            if getattr(ch, "tag", None) != b"\xEA\x02":
                continue
            pay = ch.payload
            if len(pay) < 8:
                continue
            ctype, n = _st.unpack_from("<II", pay, 0)
            es = {0: 8, 1: 12, 2: 16, 3: 16, 4: 28,
                  5: 40, 6: 8, 7: 20, 8: 20}.get(ctype, 16)
            comps = 3 if ctype in (2, 5) else 1
            if comps != 3:
                continue
            for i in range(n):
                o = 8 + i * es
                if o + 16 > len(pay):
                    break
                out.append(_st.unpack_from("<3f", pay, o + 4))
    return out


def build_tpl_list(templates):
    c = W.Chunk(T_TPLLIST, _u32(len(templates)))
    for t in templates:
        c.add(t)
    return c


def mesh_node(ed_object, node_id, detail_tex_id=None, detail_scale=1.0):
    import wr_lgedit_core as core
    return core._mesh_chunk(ed_object, node_id,
                            detail_tex_id=detail_tex_id,
                            detail_scale=detail_scale)


def linear_move_template(name, ed_object, offset, frames=60,
                         duration_ms=2000.0, cls="",
                         forward="MOVE", backward="BACK"):
    n = int(frames) + 1
    pos = [(f, (offset[0] * f / float(frames),
                offset[1] * f / float(frames),
                offset[2] * f / float(frames))) for f in range(n)]
    rot = [(f, quat_identity()) for f in range(n)]
    key = anim_key_chunk(pos_samples=pos, rot_samples=rot)
    seqs = [(forward, 0, frames, float(duration_ms)),
            (backward, frames, 0, float(duration_ms))]
    meshes = [mesh_node(ed_object, 5)] if ed_object is not None else []
    return build_template(name, meshes, seqs, [key], cls=cls,
                          bounds=swept_bounds(bounds_of(ed_object),
                                              [(0.0, 0.0, 0.0), tuple(offset)]))


DYNAMIC_TRIGGERED = "[DYNAMIC]\nisStartAnim = 0\nisCycleAnim = 0\n"
DYNAMIC_LOOPING = "[DYNAMIC]\nisStartAnim = 1\nisCycleAnim = 1\n"
DYNAMIC_ONCE = "[DYNAMIC]\nisStartAnim = 1\nisCycleAnim = 0\n"


MOTION_CLASSES = ("door", "dynamic", "button", "static")

CLASS_SEQ_NAMES = {
    "door": ("OPEN", "CLOSE"),
    "button": ("PUSH", "POP"),
    "dynamic": ("MOVE", "BACK"),
    "static": ("MOVE", "BACK"),
}

CLASS_NOTES = {
    "door": "Proximity. The engine opens it when the player is inside "
            "radOpen and closes it again after - no script needed. "
            "lev_mpdm_2_city's null760 is one cube using this to be an "
            "obstacle that gets out of the way.",
    "button": "Pressed. PUSH on use, POP after.",
    "dynamic": "Script-driven: [DYNAMIC] isStartAnim / isCycleAnim decide "
               "whether it starts on load and whether it loops, and a domain "
               "can send START.",
    "static": "No animation list at all - an LPTA that just sits there, the "
              "way Actor_fence_29 does.",
}


def _lerp_samples(frames, fn):
    return [(f, fn(f / float(frames))) for f in range(int(frames) + 1)]


def motion_template(name, ed_objects, frames=30, duration_ms=1000.0,
                    back_duration_ms=None, cls="",
                    move=(0.0, 0.0, 0.0), rot_axis=None, rot_degrees=0.0,
                    scale_to=None, seq_names=("MOVE", "BACK"),
                    reverse_return=True, animate=True):
    meshes = [mesh_node(o, 5) for o in (ed_objects or []) if o is not None]
    if not animate:
        return build_template(name, meshes, [], [], cls=cls,
                              bounds=_union_bounds(ed_objects))

    n = max(1, int(frames))
    dur = float(duration_ms)
    back = float(back_duration_ms if back_duration_ms is not None else dur)

    mv = tuple(float(x) for x in (move or (0.0, 0.0, 0.0)))
    pos = _lerp_samples(n, lambda t: (mv[0] * t, mv[1] * t, mv[2] * t))

    if rot_axis and abs(float(rot_degrees)) > 1e-9:
        ax = tuple(float(x) for x in rot_axis)
        rot = _lerp_samples(
            n, lambda t: quat_axis_angle(ax, math.radians(float(rot_degrees)) * t))
    else:
        rot = [(f, quat_identity()) for f in range(n + 1)]

    scl = None
    if scale_to is not None:
        s1 = tuple(float(x) for x in scale_to)
        scl = _lerp_samples(n, lambda t: (1.0 + (s1[0] - 1.0) * t,
                                          1.0 + (s1[1] - 1.0) * t,
                                          1.0 + (s1[2] - 1.0) * t))

    key = anim_key_chunk(pos_samples=pos, rot_samples=rot, scale_samples=scl)
    fwd, bwd = seq_names
    if reverse_return:
        seqs = [(fwd, 0, n, dur), (bwd, n, 0, back)]
    else:
        seqs = [(fwd, 0, n, dur), (bwd, n + 1, 2 * n + 1, back)]
        pos = pos + _lerp_samples(n, lambda t: (mv[0] * (1.0 - t),
                                                mv[1] * (1.0 - t),
                                                mv[2] * (1.0 - t)))
        pos = [(i, p) for i, (_f, p) in enumerate(pos)]
        rot2 = rot + [(f, q) for f, q in reversed(rot)]
        rot = [(i, q) for i, (_f, q) in enumerate(rot2)]
        key = anim_key_chunk(pos_samples=pos, rot_samples=rot)

    return build_template(name, meshes, seqs, [key], cls=cls,
                          bounds=swept_bounds(_union_bounds(ed_objects),
                                              [(0.0, 0.0, 0.0), mv]))


def _union_bounds(objs):
    got = None
    for o in (objs or []):
        b = bounds_of(o)
        if b is None:
            continue
        if got is None:
            got = b
        else:
            got = (tuple(min(got[0][i], b[0][i]) for i in range(3)),
                   tuple(max(got[1][i], b[1][i]) for i in range(3)))
    return got


T_CAMERA    = b"\xAC\x03"
T_CAM_MTX   = b"\xAD\x03"
T_CAM_FOV   = b"\xAE\x03"
T_CAM_SPL_A = b"\xAF\x03"
T_CAM_SPL_B = b"\xB0\x03"
T_CAM_POS   = b"\xB1\x03"
T_CAM_TGT   = b"\xB2\x03"


CH_SCALAR = 0


def _spline_chunk(tag, samples, channel_type=CH_VEC3):
    comps = 3 if channel_type == CH_VEC3 else (4 if channel_type == CH_QUAT else 1)
    body = bytearray()
    body += _u32(channel_type)
    body += _u32(len(samples))
    for fr, v in samples:
        body += _f(fr)
        if comps == 1:
            body += _f(v if not isinstance(v, (tuple, list)) else v[0])
        else:
            for k in range(comps):
                body += _f(v[k])
    return W.Chunk(tag, bytes(body))


def camera_chunk(pos_samples, target_samples, fov_deg=60.0, matrix=None,
                 fov_samples=None, roll_samples=None):
    c = W.Chunk(T_CAMERA)
    if matrix is None:
        p0 = pos_samples[0][1] if pos_samples else (0.0, 0.0, 0.0)
        t0 = target_samples[0][1] if target_samples else (0.0, 0.0, -1.0)
        matrix = look_at_matrix(p0, t0)
    c.add(W.Chunk(T_CAM_MTX, matrix))
    c.add(W.Chunk(T_CAM_FOV, _f(fov_deg)))
    if fov_samples:
        c.add(_spline_chunk(T_CAM_SPL_A, fov_samples, CH_SCALAR))
    if roll_samples:
        c.add(_spline_chunk(T_CAM_SPL_B, roll_samples, CH_SCALAR))
    c.add(_spline_chunk(T_CAM_POS, pos_samples, CH_VEC3))
    c.add(_spline_chunk(T_CAM_TGT, target_samples, CH_VEC3))
    c.add(W.Chunk(W.T_01))
    return c


def look_at_matrix(eye, target, up=(0.0, 1.0, 0.0)):
    f = [target[i] - eye[i] for i in range(3)]
    n = math.sqrt(sum(c * c for c in f)) or 1.0
    f = [c / n for c in f]
    r = [up[1] * f[2] - up[2] * f[1],
         up[2] * f[0] - up[0] * f[2],
         up[0] * f[1] - up[1] * f[0]]
    n = math.sqrt(sum(c * c for c in r)) or 1.0
    r = [c / n for c in r]
    u = [f[1] * r[2] - f[2] * r[1],
         f[2] * r[0] - f[0] * r[2],
         f[0] * r[1] - f[1] * r[0]]
    return b"".join([
        _f(r[0]), _f(r[1]), _f(r[2]), _f(0.0),
        _f(u[0]), _f(u[1]), _f(u[2]), _f(0.0),
        _f(f[0]), _f(f[1]), _f(f[2]), _f(0.0),
        _f(eye[0]), _f(eye[1]), _f(eye[2]), _f(1.0),
    ])


def parse_camera(data, start, end):
    import struct as _s
    mtx = None
    fov = 60.0
    tracks = {}
    p = start + 6
    while p + 6 <= end:
        tag = data[p:p + 2]
        ce = _s.unpack_from("<I", data, p + 2)[0]
        if ce <= p or ce > end:
            break
        if tag == T_CAM_MTX and ce - p - 6 >= 64:
            mtx = data[p + 6:p + 70]
        elif tag == T_CAM_FOV and ce - p - 6 >= 4:
            fov = _s.unpack_from("<f", data, p + 6)[0]
        elif tag in (T_CAM_SPL_A, T_CAM_SPL_B, T_CAM_POS, T_CAM_TGT):
            ctype = _s.unpack_from("<I", data, p + 6)[0]
            cnt = _s.unpack_from("<I", data, p + 10)[0]
            comps = 3 if ctype == 2 else (4 if ctype == 7 else 1)
            stride = 4 + 4 * comps
            if p + 14 + cnt * stride <= ce + 4 and 0 < cnt < 1_000_000:
                out = []
                q = p + 14
                for _i in range(cnt):
                    fr = _s.unpack_from("<f", data, q)[0]
                    vals = _s.unpack_from("<%df" % comps, data, q + 4)
                    out.append((fr, vals[0] if comps == 1 else tuple(vals)))
                    q += stride
                tracks[tag] = out
        p = ce
    return (mtx, fov,
            tracks.get(T_CAM_POS, []), tracks.get(T_CAM_TGT, []),
            tracks.get(T_CAM_SPL_A, []), tracks.get(T_CAM_SPL_B, []))


def append_shot(pos_existing, tgt_existing, pos_new, tgt_new, gap=10):
    last = int(pos_existing[-1][0]) if pos_existing else -1
    base = last + int(gap) + 1 if pos_existing else 0
    shifted_p = [(base + i, v) for i, (_f0, v) in enumerate(pos_new)]
    shifted_t = [(base + i, v) for i, (_f0, v) in enumerate(tgt_new)]
    n = min(len(shifted_p), len(shifted_t))
    shifted_p, shifted_t = shifted_p[:n], shifted_t[:n]
    return (list(pos_existing) + shifted_p,
            list(tgt_existing) + shifted_t,
            base, base + n - 1 if n else base)


def orbit_samples(center, radius, height, frames=300, turns=1.0):
    n = int(frames) + 1
    pos, tgt = [], []
    for f in range(n):
        a = 2.0 * math.pi * turns * (f / float(frames))
        pos.append((f, (center[0] + math.cos(a) * radius,
                        center[1] + height,
                        center[2] + math.sin(a) * radius)))
        tgt.append((f, tuple(center)))
    return pos, tgt


def dolly_samples(eye0, eye1, tgt0, tgt1, frames=120):
    n = int(frames)
    pos, tgt = [], []
    for f in range(n + 1):
        t = f / float(n) if n else 0.0
        pos.append((f, tuple(eye0[i] + (eye1[i] - eye0[i]) * t
                             for i in range(3))))
        tgt.append((f, tuple(tgt0[i] + (tgt1[i] - tgt0[i]) * t
                             for i in range(3))))
    return pos, tgt


def hold_samples(eye, target, frames=60):
    n = max(1, int(frames))
    return ([(f, tuple(eye)) for f in range(n + 1)],
            [(f, tuple(target)) for f in range(n + 1)])


def path_samples(points, targets=None, frames_per_leg=30):
    pts = [tuple(p) for p in (points or [])]
    if len(pts) < 2:
        return [], []
    if targets is None:
        look = [pts[-1]] * len(pts)
    elif isinstance(targets[0], (int, float)):
        look = [tuple(targets)] * len(pts)
    else:
        look = [tuple(t) for t in targets]
        while len(look) < len(pts):
            look.append(look[-1])
    pos, tgt, f = [], [], 0
    for i in range(len(pts) - 1):
        n = max(1, int(frames_per_leg))
        for k in range(n + (1 if i == len(pts) - 2 else 0)):
            t = k / float(n)
            pos.append((f, tuple(pts[i][j] + (pts[i + 1][j] - pts[i][j]) * t
                                 for j in range(3))))
            tgt.append((f, tuple(look[i][j] + (look[i + 1][j] - look[i][j]) * t
                                 for j in range(3))))
            f += 1
    return pos, tgt


def orbit_camera(center, radius, height, frames=300, turns=1.0,
                 fov_deg=60.0):
    pos, tgt = orbit_samples(center, radius, height, frames=frames, turns=turns)
    return camera_chunk(pos, tgt, fov_deg=fov_deg)


CINEMA_SHEET = """[CINEMA]
nmbLocks = 1

[FRAME_%(first)d]
fade_FrameLen = 0
fade_IsOut = Yes
%(command)s
[FRAME_%(fade_in)d]
fade_FrameLen = 5
fade_IsOut = No

[FRAME_%(fade_out)d]
fade_FrameLen = 2
fade_IsOut = Yes
"""

CINEMA_CLASS = "cinema"


def cinema_template(name, start_frame, end_frame, duration_ms=5000.0,
                    seq_name="ANIM", command_obj=None, command_cmd="OPEN",
                    nmb_locks=1):
    s = int(start_frame)
    e = int(end_frame)
    first = s if s > 0 else 1
    fade_in = first + 1
    fade_out = max(fade_in + 1, e - 3)
    cmd = ""
    if command_obj:
        cmd = ('command_objName = "%s"\ncommand_cmd = "%s"\n'
               'command_b1_isSkipAnim = Yes\n' % (command_obj, command_cmd))
    sheet = CINEMA_SHEET % {"first": first, "fade_in": fade_in,
                            "fade_out": fade_out, "command": cmd}
    if nmb_locks != 1:
        sheet = sheet.replace("nmbLocks = 1", "nmbLocks = %d" % int(nmb_locks))
    return build_template(name, [], [(seq_name, start_frame, end_frame,
                                      float(duration_ms))],
                          [], cls=CINEMA_CLASS, script=sheet)


def trigger_script(target, cmd="START", seq_name=None, act_once=True,
                   active=True, loop=False):
    s = ('[DOM_ACTION]\nisActive=%s\nisActOnce=%s\n\n'
         '[ON_ACTIVATE]\nobjName="%s"\ncmd="%s"\n'
         % ("Yes" if active else "No", "Yes" if act_once else "No",
            target, cmd))
    if seq_name:
        s += 's1_name="%s"\n' % seq_name
    if loop:
        s += 'b1_isLoop=Yes\n'
    return s


TRIGGER_CMD_FOR_CLASS = {
    "cinema": "UNLOCK",
    "dynamic": "START",
    "door": "OPEN",
    "button": "ACTIVATE",
}


def cinema_trigger_script(target, act_once=True, active=True):
    return trigger_script(target, cmd="UNLOCK", act_once=act_once,
                          active=active)


def bounds_of(ed_object):
    vs = getattr(ed_object, "verts", None)
    if not vs:
        return None
    return (tuple(min(v[i] for v in vs) for i in range(3)),
            tuple(max(v[i] for v in vs) for i in range(3)))


def swept_bounds(bounds, offsets, pad=1.06):
    if not bounds:
        return None
    lo, hi = bounds
    lo = list(lo)
    hi = list(hi)
    for off in (offsets or ()):
        for i in range(3):
            lo[i] = min(lo[i], bounds[0][i] + off[i])
            hi[i] = max(hi[i], bounds[1][i] + off[i])
    cx = [(lo[i] + hi[i]) * 0.5 for i in range(3)]
    ex = [max(1e-3, (hi[i] - lo[i]) * 0.5 * pad) for i in range(3)]
    return (tuple(cx[i] - ex[i] for i in range(3)),
            tuple(cx[i] + ex[i] for i in range(3)))


def bvol_payload(bounds=None):
    if bounds:
        lo, hi = bounds
        cx = [(lo[i] + hi[i]) * 0.5 for i in range(3)]
        ex = [max(1e-4, (hi[i] - lo[i]) * 0.5) for i in range(3)]
    else:
        cx = [-0.011, -0.011, -0.011]
        ex = [0.022, 0.022, 0.022]
    r = math.sqrt(sum(e * e for e in ex))

    def obb():
        b = _u32(4)
        b += _f(cx[0] - ex[0]) + _f(cx[1] - ex[1]) + _f(cx[2] - ex[2])
        b += _f(ex[0] * 2) + _f(0.0) + _f(0.0)
        b += _f(0.0) + _f(ex[1] * 2) + _f(0.0)
        b += _f(0.0) + _f(0.0) + _f(ex[2] * 2)
        return b

    def sphere():
        return _u32(3) + _f(cx[0]) + _f(cx[1]) + _f(cx[2]) + _f(r)

    return obb() + sphere() + obb()
