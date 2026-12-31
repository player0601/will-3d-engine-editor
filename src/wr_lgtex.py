
import struct
from itertools import repeat as _repeat

try:
    import numpy as _np
except Exception:
    _np = None

TAG_OBJ_START     = b"\xF0\x00"
TAG_VERTS         = b"\xF1\x00"
TAG_FACE_F2       = b"\xF2\x00"
TAG_UV_F3         = b"\xF3\x00"
TAG_NAME_ANCHOR   = b"\xF4\x00"
TAG_NAME_PAD      = b"\xF6\x00"
TAG_FACE_TRI      = b"\xFF\x00"
TAG_FACE_0601     = b"\x06\x01"
TAG_FACE_FE       = b"\xFE\x00"
TAG_UV_POINTS     = b"\x03\x01"
TAG_FACE_MTLS     = b"\x00\x01"
TAG_OBJ_SPLIT     = b"\x07\x01"
TAG_SPLIT_ALLOC   = b"\x04\x01"
TAG_MTL_COUNT     = b"\x0B\x01"
TAG_TEX_ASSIGN    = b"\x0A\x01"
TAG_CHUNK_END     = b"\x01\x00"

OBJECT_NAME_RADIUS = 1024
FE_UV_SCAN_RADIUS  = 2048
FACE_TYPE_WINDOW   = 200
F2_REC_STRIDE      = 44
MAX_VERTS          = 1_000_000
MAX_FACES          = 10_000_000
MAX_UVS            = 10_000

FACE_DEBUG_ENABLED       = False
FACE_DEBUG_ONLY_MISMATCH = True

_S_U32 = struct.Struct("<I")
_S_I32 = struct.Struct("<i")
_S_U16 = struct.Struct("<H")
_S_F32 = struct.Struct("<f")


def u32(data, off):
    if off + 4 > len(data): return None
    return _S_U32.unpack_from(data, off)[0]

def i32(data, off):
    if off + 4 > len(data): return None
    return _S_I32.unpack_from(data, off)[0]

def u16(data, off):
    if off + 2 > len(data): return None
    return _S_U16.unpack_from(data, off)[0]


def is_in_face_block(pos):
    return False


def find_objects(data):
    results = []
    n = len(data)
    i = 0
    while True:
        i = data.find(TAG_OBJ_START, i)
        if i == -1 or i + 8 > n: break
        if data[i+6:i+8] != TAG_NAME_ANCHOR: i += 1; continue
        name_start = i + 12
        scan_end   = min(n, name_start + 512)
        f1_pos = data.find(TAG_VERTS,    name_start, scan_end)
        f6_pos = data.find(TAG_NAME_PAD, name_start, scan_end)
        if f6_pos != -1 and (f1_pos == -1 or f6_pos < f1_pos): i += 1; continue
        name_limit = min(n, name_start + OBJECT_NAME_RADIUS)
        end = None
        k = name_start
        while k + 2 < name_limit:
            two = data[k:k+2]
            if two == TAG_NAME_PAD: k += 2; continue
            if two == TAG_VERTS:   end = k; break
            k += 1
        if end is None: i += 1; continue
        name = data[name_start:end].split(b"\x00", 1)[0].decode("ascii", errors="ignore").strip()
        results.append((i, name, end))
        i = end + 2
    return results


def extract_vertices(data, f1_off):
    n = len(data)
    count_pos = f1_off + 6
    if count_pos + 4 > n: return []
    vcount = u32(data, count_pos)
    if not vcount or vcount <= 0 or vcount >= MAX_VERTS: return []
    start = count_pos + 4
    need  = vcount * 12
    if start + need > n: return []
    return list(struct.iter_unpack("<fff", data[start:start + need]))


def find_face_count_from_0601(data, start, block_end):
    cpos_06 = data.find(TAG_FACE_0601, start, block_end)
    cpos_fe = data.find(TAG_FACE_FE,   start, block_end)
    if cpos_06 == -1 and cpos_fe == -1: return None, None, None
    if cpos_06 == -1:       cpos = cpos_fe
    elif cpos_fe == -1:     cpos = cpos_06
    else: cpos = cpos_06 if cpos_06 < cpos_fe else cpos_fe
    chunk_size = u32(data, cpos + 2)
    face_count = u32(data, cpos + 6)
    if face_count is None: return None, None, None
    if face_count > MAX_FACES: face_count = MAX_FACES
    return face_count, cpos, chunk_size


def _valid_f2_block(data, f1_off, block_end):
    n = len(data)
    vcount = u32(data, f1_off + 6)
    if not vcount:
        return False
    vend = f1_off + 10 + vcount * 12
    f2 = data.find(TAG_FACE_F2, vend, block_end)
    if f2 == -1:
        return False
    cnt = u32(data, f2 + 6)
    if cnt is None or cnt <= 0 or cnt > MAX_FACES:
        return False
    b = f2 + 10
    if b + F2_REC_STRIDE > n:
        return False
    if data[b + 40:b + 44] != b"\xFF\xFF\xFF\xFF":
        return False
    v0, v1, v2 = u16(data, b), u16(data, b + 2), u16(data, b + 4)
    if None in (v0, v1, v2):
        return False
    return v0 < vcount and v1 < vcount and v2 < vcount


def _valid_face_header(data, pos):
    n = len(data)
    if pos + 12 > n:
        return False
    end = u32(data, pos + 2)
    face_count = u32(data, pos + 6)
    if end is None or face_count is None:
        return False
    if face_count == 0 or face_count > MAX_FACES:
        return False
    if not (pos < end <= n):
        return False
    if data[pos + 10:pos + 12] != TAG_FACE_TRI:
        return False
    return True


def detect_obj_face_type(data, f1, block_end):
    if _valid_f2_block(data, f1, block_end):
        return 3
    start = f1
    while start < block_end:
        pos_06 = data.find(TAG_FACE_0601, start, block_end)
        if pos_06 == -1:
            break
        if _valid_face_header(data, pos_06):
            return 1
        start = pos_06 + 1
    start = f1
    while start < block_end:
        cand = data.find(TAG_FACE_FE, start, block_end)
        if cand == -1: break
        if b"\xFF\xFF\xFF\xFF" in data[cand:min(block_end, cand + FACE_TYPE_WINDOW)]:
            return 2
        start = cand + 1
    return 1


def _parse_fe_face_mtls(data, pos_after_ff_tri, block_end):
    n = len(data)
    p = pos_after_ff_tri
    if p + 6 > n or data[p:p+2] != TAG_FACE_MTLS:
        return None, 0

    chunk_size = u32(data, p + 2)
    if chunk_size is None:
        return None, 0

    payload = p + 6
    if payload + 4 > n:
        return None, max(0, payload - pos_after_ff_tri)

    sub_count = u32(data, payload)
    if sub_count is None or sub_count > 1000:
        return None, max(0, payload - pos_after_ff_tri)

    SUB_STRIDE = 10
    declared_end = p + 6 + chunk_size
    derived_end  = payload + 4 + sub_count * SUB_STRIDE

    if chunk_size == 0 or declared_end < derived_end:
        chunk_end = min(block_end, derived_end)
    else:
        chunk_end = min(block_end, declared_end)

    q = payload + 4
    found_tex = None
    for _ in range(sub_count):
        if q + 4 > chunk_end or q + 4 > n:
            break
        tex_byte = data[q]
        tex_idx  = tex_byte if tex_byte < 128 else tex_byte - 256
        q += 4
        if q + 6 > chunk_end or q + 6 > n:
            break
        q += 6
        if tex_idx >= 0 and found_tex is None:
            found_tex = tex_idx

    return found_tex, chunk_end - pos_after_ff_tri


def extract_faces_f2(data, f1_off, block_end, vert_count):
    n = len(data)
    block_end = min(block_end, n)
    vcount = u32(data, f1_off + 6) or 0
    vend = f1_off + 10 + vcount * 12
    f2 = data.find(TAG_FACE_F2, vend, block_end)
    if f2 == -1:
        return [], [], None, None, 0, None, 0, [], -1, []

    count = u32(data, f2 + 6)
    if count is None or count <= 0 or count > MAX_FACES:
        return [], [], f2, f2 + 6, 0, None, 0, [], -1, []

    q = f2 + 10
    faces, uvs, tex_ids = [], [], []
    max_uv = 0
    parsed = 0
    for i in range(count):
        b = q + i * F2_REC_STRIDE
        if b + F2_REC_STRIDE > block_end or b + F2_REC_STRIDE > n:
            break
        if data[b + 40:b + 44] != b"\xFF\xFF\xFF\xFF":
            break
        v0, v1, v2 = u16(data, b), u16(data, b + 2), u16(data, b + 4)
        if v0 is None or v0 >= vert_count or v1 >= vert_count or v2 >= vert_count:
            break
        uv0, uv1, uv2 = u16(data, b + 6), u16(data, b + 8), u16(data, b + 10)
        tex = u16(data, b + 12)
        if tex is not None and tex >= 0x8000:
            tex = None
        faces.append((v0, v1, v2, tex))
        uvs.append((uv0, uv1, uv2))
        tex_ids.append(tex)
        if uv0 is not None:
            max_uv = max(max_uv, uv0, uv1, uv2)
        parsed += 1

    last_face_p = q + parsed * F2_REC_STRIDE
    return faces, uvs, f2, f2 + 6, max_uv, None, parsed, tex_ids, last_face_p, []


_TABLE_MEMO = [None, -1, 0, None]
_FACE_REC = {}


def forget_face_table():
    _TABLE_MEMO[:] = [None, -1, 0, None]


def face_table(data, cpos, shift=0):
    if _np is None or type(data) is not bytes:
        return None
    if _TABLE_MEMO[0] is data and _TABLE_MEMO[1] == cpos and _TABLE_MEMO[2] == shift:
        return _TABLE_MEMO[3]
    try:
        got = _face_table(data, cpos, shift)
    except Exception:
        got = None
    _TABLE_MEMO[:] = [data, cpos, shift, got]
    return got


def face_runs(data, cpos, shift):
    n = len(data)
    if cpos < 0 or cpos + 10 > n or data[cpos:cpos + 2] != TAG_FACE_0601:
        return None
    end = _S_U32.unpack_from(data, cpos + 2)[0] - shift
    if end <= cpos + 10 or end > n:
        return None
    p = cpos + 10
    out = []
    while p < end:
        if p + 28 > end or data[p:p + 2] != TAG_FACE_TRI or data[p + 12:p + 14] != TAG_FACE_MTLS:
            return None
        subs = _S_U32.unpack_from(data, p + 18)[0]
        if not 1 <= subs <= 64:
            return None
        body = 22 + 6 * subs
        closed = data[p + body:p + body + 2] == TAG_CHUNK_END
        size = body + 6 if closed else body
        most = (end - p) // size
        if most < 1:
            return None
        rec = _FACE_REC.get((subs, closed))
        if rec is None:
            rec = _FACE_REC[(subs, closed)] = _np.dtype({
                "names": ["a", "ae", "v", "b", "be", "c", "u", "w", "z", "ze"],
                "formats": ["<u2", "<u4", ("<u2", 3), "<u2", "<u4", "<u4",
                            ("<u2", 3), ("<u2", 3), "<u2", "<u4"],
                "offsets": [0, 2, 6, 12, 14, 18, 22, 16 + 6 * subs,
                            body if closed else 0, body + 2 if closed else 2],
                "itemsize": size})
        t = _np.frombuffer(data, rec, most, p)
        at = _np.arange(most, dtype=_np.int64) * size + (p + shift)
        ok = ((t["a"] == 0x00FF) & (t["b"] == 0x0100) & (t["c"] == subs)
              & (t["ae"] == at + 12) & (t["be"] == at + body))
        if closed:
            ok &= (t["z"] == 0x0001) & (t["ze"] == at + size)
        good = most if ok.all() else int(ok.argmin())
        if good < 1:
            return None
        if len(out) >= 64 and good < 8:
            return None
        out.append((p, good, rec, body, size, closed, t))
        p += good * size
    return end, out


def _face_table(data, cpos, shift):
    got = face_runs(data, cpos, shift)
    if got is None:
        return None
    end, runs = got
    p, good, _rec, _body, size, _closed, t = runs[-1]
    tail = p + (good - 1) * size
    if len(runs) == 1:
        return t["v"][:good], t["u"][:good], t["w"][:good], end, tail
    return (_np.concatenate([r[6]["v"][:r[1]] for r in runs]),
            _np.concatenate([r[6]["u"][:r[1]] for r in runs]),
            _np.concatenate([r[6]["w"][:r[1]] for r in runs]), end, tail)


def _rows(a, *more):
    return list(zip(a[:, 0].tolist(), a[:, 1].tolist(), a[:, 2].tolist(), *more))


def _faces_at_once(data, cpos, block_end, vert_count):
    got = face_table(data, cpos)
    if got is None:
        return None
    v, u, w, end, tail = got
    if (end > block_end or len(v) != _S_U32.unpack_from(data, cpos + 6)[0]
            or int(v.max()) >= vert_count):
        return None
    return (_rows(v, _repeat(None)), _rows(u), cpos, cpos + 6,
            max(int(u.max()), int(w.max())), None, len(v), [], tail + 28, _rows(w))


def extract_faces(data, start, block_end, vert_count, tpl_mode):
    if tpl_mode == 3:
        return extract_faces_f2(data, start, block_end, vert_count)
    from collections import Counter
    faces, uvs, tex_ids = [], [], []
    lm_uvs = []
    max_uv = 0
    face_chunk_size = None
    last_uv_p = -1

    _, cpos, _chunk = find_face_count_from_0601(data, start, block_end)
    if cpos is None:
        return [], [], None, None, 0, None, 0, [], -1, []
    if tpl_mode != 2:
        whole = _faces_at_once(data, cpos, block_end, vert_count)
        if whole is not None:
            return whole
    count_pos      = cpos + 6
    raw_face_count = u32(data, count_pos)
    declared       = raw_face_count if raw_face_count else 0

    skip       = 14 if tpl_mode == 2 else 10
    rec_assume = 12 + skip + 6
    sub_stride = 10 if tpl_mode == 2 else 6

    def read_face_at(off):
        if off < 0 or off + 12 > block_end or data[off:off + 2] != TAG_FACE_TRI:
            return None
        a = u16(data, off + 6); b = u16(data, off + 8); c = u16(data, off + 10)
        if a is None or a >= vert_count or b >= vert_count or c >= vert_count:
            return None
        return (a, b, c)

    def next_valid_tag(frm, upto):
        q = data.find(TAG_FACE_TRI, frm, upto)
        while q != -1:
            if read_face_at(q) is not None:
                return q
            q = data.find(TAG_FACE_TRI, q + 2, upto)
        return -1

    ff = next_valid_tag(cpos + 10, block_end)
    if ff == -1:
        return [], [], cpos, count_pos, 0, None, 0, [], -1, []

    deltas, probe, prev = Counter(), ff, None
    for _ in range(64):
        nb = next_valid_tag(probe + 2, min(block_end, probe + 2 + 512))
        if nb == -1:
            break
        if prev is not None:
            deltas[nb - probe] += 1
        prev, probe = probe, nb
    rec_len = deltas.most_common(1)[0][0] if deltas else rec_assume
    if rec_len < 12:
        rec_len = rec_assume

    RESYNC = 512
    parsed = resyncs = 0
    while ff != -1 and (declared == 0 or parsed < declared):
        i0, i1, i2 = read_face_at(ff)
        tex_id = _parse_fe_face_mtls(data, ff + 12, block_end)[0] if tpl_mode == 2 else None
        if tex_id is not None:
            tex_ids.append(tex_id)
        faces.append((i0, i1, i2, tex_id))
        parsed += 1

        uv_base = ff + 12 + skip
        if uv_base + 6 <= block_end:
            uv0, uv1, uv2 = u16(data, uv_base), u16(data, uv_base + 2), u16(data, uv_base + 4)
            if uv0 is not None:
                max_uv = max(max_uv, uv0, uv1, uv2)
            uvs.append((uv0, uv1, uv2))
        else:
            uvs.append((-1, -1, -1))
        last_uv_p = uv_base + 6

        lm_uv = (-1, -1, -1)
        mtl_pos = ff + 12
        if mtl_pos + 10 <= block_end and data[mtl_pos:mtl_pos + 2] == TAG_FACE_MTLS:
            sub_count = u32(data, mtl_pos + 6)
            if sub_count is not None and 1 <= sub_count <= 64:
                last_uv = uv_base + (sub_count - 1) * sub_stride
                if last_uv + 6 <= block_end:
                    a = u16(data, last_uv); b = u16(data, last_uv + 2); c = u16(data, last_uv + 4)
                    if a is not None:
                        lm_uv = (a, b, c)
                        max_uv = max(max_uv, a, b, c)
        lm_uvs.append(lm_uv)

        expect = ff + rec_len
        if read_face_at(expect) is not None:
            ff = expect
        else:
            nb = next_valid_tag(ff + 12, min(block_end, ff + 12 + RESYNC))
            if nb == -1:
                nb = next_valid_tag(ff + 12, block_end)
            if nb != -1:
                resyncs += 1
            ff = nb

    return faces, uvs, cpos, count_pos, max_uv, face_chunk_size, len(faces), tex_ids, last_uv_p, lm_uvs


def extract_uv_points_f3(data, f1_off, block_end):
    n = len(data)
    block_end = min(block_end, n)
    vcount = u32(data, f1_off + 6) or 0
    vend = f1_off + 10 + vcount * 12
    f2 = data.find(TAG_FACE_F2, vend, block_end)
    search_from = f2 if f2 != -1 else vend
    f3 = data.find(TAG_UV_F3, search_from, block_end)
    if f3 == -1:
        return [], None, None
    cnt = u32(data, f3 + 6)
    if cnt is None or cnt <= 0 or cnt > MAX_UVS * 100:
        return [], f3, f3 + 6
    p = f3 + 10
    need = cnt * 8
    if p + need > n:
        avail = ((n - p) // 8) * 8
        if avail <= 0:
            return [], f3, f3 + 6
        return list(struct.iter_unpack("<ff", data[p:p + avail])), f3, f3 + 6
    return list(struct.iter_unpack("<ff", data[p:p + need])), f3, f3 + 6


UV_SET_HEADERS = (b"\x02\x01", TAG_UV_F3)


def _uv_header_by_chain(data, start, block_end):
    n = len(data)
    end = min(block_end, n)

    def children(s, e):
        p = s
        guard = 0
        while p + 6 <= e and guard < 100000:
            guard += 1
            ce = u32(data, p + 2)
            if ce is None or ce <= p or ce > e:
                return
            yield data[p:p + 2], p, ce
            p = ce

    ce0 = u32(data, start + 2) if start + 6 <= n else None
    if ce0 is None or ce0 <= start:
        return -1
    if data[start:start + 2] == TAG_OBJ_START and ce0 <= n:
        start, end = start + 6, ce0
    elif ce0 > end:
        return -1

    for tag, s0, e0 in children(start, end):
        if tag != TAG_OBJ_SPLIT:
            continue
        for tag2, s1, e1 in children(s0 + 6, e0):
            if tag2 not in UV_SET_HEADERS:
                continue
            for tag3, s2, _e2 in children(s1 + 10, e1):
                if tag3 == TAG_UV_POINTS:
                    return s2
        return -1
    return -1


def find_uv_header(data, start, block_end):
    hit = _uv_header_by_chain(data, start, block_end)
    if hit != -1:
        return hit
    i = start
    while i < block_end - 2:
        if data[i:i+2] in UV_SET_HEADERS:
            expected = i + 10
            if expected + 2 <= block_end and data[expected:expected+2] == TAG_UV_POINTS:
                return expected
        i += 1
    return -1


def extract_uv_points(data, search_start, block_end, tpl_mode, max_uv, last_face_p=-1):
    if tpl_mode == 3:
        return extract_uv_points_f3(data, search_start, block_end)
    n = len(data)
    block_end = min(block_end, n)
    uv_chunk = -1
    uv_count_off = None
    if tpl_mode == 1:
        scan_from = search_start
        while True:
            hit = find_uv_header(data, scan_from, block_end)
            if hit == -1:
                break
            if is_in_face_block(hit):
                return [], None, None
            if last_face_p > 0 and hit < last_face_p:
                scan_from = hit + 1
                continue
            uv_chunk = hit
            break
    else:
        if last_face_p > 0:
            scan_start = last_face_p
            scan_end   = min(block_end, scan_start + FE_UV_SCAN_RADIUS)
            chunk      = data.find(TAG_UV_POINTS, scan_start, scan_end)
            next_obj   = data.find(TAG_OBJ_START, scan_start, scan_end)
            if chunk == -1 or (next_obj != -1 and next_obj < chunk):
                return [], None, None
            uv_chunk = chunk
        else:
            ff = data.find(b"\xFF\xFF\xFF\xFF", search_start, block_end)
            if ff == -1: return [], None, None
            start     = ff + 4
            scan_end  = min(block_end, start + FE_UV_SCAN_RADIUS)
            chunk     = data.find(TAG_UV_POINTS, start, scan_end)
            next_obj  = data.find(TAG_OBJ_START, start, scan_end)
            if chunk == -1 or (next_obj != -1 and next_obj < chunk): return [], None, None
            uv_chunk  = chunk
    if uv_chunk == -1: return [], None, None
    uv_count_off = uv_chunk + 6
    count = u32(data, uv_count_off)
    if count is None or count <= 0 or count > MAX_UVS: return [], uv_chunk, uv_count_off
    p    = uv_chunk + 10
    need = count * 8
    if p + need > n:
        avail = ((n - p) // 8) * 8
        if avail <= 0: return [], uv_chunk, uv_count_off
        return list(struct.iter_unpack("<ff", data[p:p + avail])), uv_chunk, uv_count_off
    return list(struct.iter_unpack("<ff", data[p:p + need])), uv_chunk, uv_count_off


def extract_texture_assignment(data, start, block_end, radius=20000):
    scan_start = start
    scan_end = min(block_end, start + radius)
    if scan_start + 6 <= len(data) and data[scan_start:scan_start+2] == TAG_UV_POINTS:
        chunk_size = u32(data, scan_start + 2)
        if chunk_size is not None and chunk_size > 0:
            chunk_end = scan_start + 6 + chunk_size
            scan_end = chunk_end if chunk_end <= block_end else block_end

    pos = data.find(b"\x0A\x01", scan_start, scan_end)
    if pos == -1:
        return None, None

    tex_off = pos + 6
    if tex_off + 2 > len(data):
        return None, pos

    tex_id = u16(data, tex_off)
    if tex_id == 0xFFFF:
        return None, pos
    return tex_id, pos


def _split_children(data, start, end):
    out = []
    p = start
    n = len(data)
    while p + 6 <= end and p + 6 <= n:
        tag = data[p:p + 2]
        ce = u32(data, p + 2)
        if ce is None or ce < p + 6 or ce > end:
            break
        if tag == TAG_CHUNK_END:
                                                                             
                                                                             
                                                                             
                                                        
            p = ce if ce > p else p + 6
            continue
        out.append((tag, p + 6, ce))
        p = ce if ce > p else p + 6
    return out


def _run_texture_ids(data, ps, pe, tex_count):
    ids = []
    for tag, cs, ce in _split_children(data, ps + 4, pe):
        if tag != TAG_TEX_ASSIGN or ce - cs < 4:
            continue
        tid = i32(data, cs)
        if tid is None or tid < 0 or tid == 0xFFFF or tid >= tex_count:
            tid = None
        ids.append(tid)
    while len(ids) < 2:
        ids.append(None)
    return ids[0], ids[1]


def extract_split_face_ranges(data, obj_start, block_end, face_count, tex_count):
    best = None
    p = obj_start
    while True:
        p = data.find(TAG_SPLIT_ALLOC, p, block_end)
        if p == -1:
            break
        cand = p
        p += 2
        split_count = u32(data, cand + 6)
        if split_count is None or not (1 <= split_count <= 4096):
            continue
        alloc_end = u32(data, cand + 2)
        if alloc_end is None or not (cand + 10 < alloc_end <= block_end):
            alloc_end = block_end

        runs = []
        pending = None
        for tag, cs, ce in _split_children(data, cand + 10, alloc_end):
            if tag == b"\x05\x01":
                if pending is not None:
                    runs.append(pending + (None, None))
                base = u32(data, cs)
                run = u32(data, cs + 4)
                if base is None or run is None or run <= 0 or run > face_count:
                    pending = None
                    continue
                pending = (base, run)
            elif tag == TAG_MTL_COUNT and pending is not None:
                tid, lm = _run_texture_ids(data, cs, ce, tex_count)
                runs.append(pending + (tid, lm))
                pending = None
        if pending is not None:
            runs.append(pending + (None, None))

        if not runs:
            continue
        total = sum(r for _b, r, _t, _l in runs)
        if total == face_count:
            best = sorted(runs)
            break
        if best is None and total <= face_count:
            best = sorted(runs)
    return best or []


def object_texture_ids(data, f1, block_end, tex_count):
    verts = extract_vertices(data, f1)
    nv = len(verts)
    if not nv:
        return None, [], [], [], []
    mode = detect_obj_face_type(data, f1, block_end)
    faces, uvs, _fo, _co, max_uv, _fcs, _n, _tids, last_face_p, _lm =\
        extract_faces(data, f1, block_end, nv, mode)

    face_tex = [None] * len(faces)
    runs = []
    if faces:
                                                                            
                                                                          
                                                                       
                                                                           
                                                                    
        runs = extract_split_face_ranges(
            data, f1, block_end, len(faces), tex_count)
        for base, run, tid, _lm in runs:
            if tid is not None:
                for fi in range(base, min(base + run, len(faces))):
                    face_tex[fi] = tid

    uv_points, uv_off, _uvc = extract_uv_points(
        data, f1, block_end, mode, max_uv, last_face_p)

    global_tex_id = None
    if mode == 1 and uv_off is not None:
        gtid, _ = extract_texture_assignment(data, uv_off, block_end, radius=2048)
        if gtid is not None and 0 <= gtid < tex_count:
            global_tex_id = gtid
    if global_tex_id is None and runs:
                                                                            
                                                                             
                                                                             
                      
        best = None
        for base, run, tid, _lm in runs:
            if tid is not None and (best is None or run > best[0]):
                best = (run, tid)
        if best is not None:
            global_tex_id = best[1]

    return global_tex_id, face_tex, faces, uvs, uv_points
