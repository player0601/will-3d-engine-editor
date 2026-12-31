
import struct

_U16 = struct.Struct("<H")
_U32 = struct.Struct("<I")
_I32 = struct.Struct("<i")

TAG_TEX_HDR       = b"\x55\x01"
TAG_TEX_ENTRY_A   = b"\x56\x01"
TAG_TEX_ENTRY_PAD = b"\x57\x01"
TAG_TEX_ENTRY_B   = b"\x58\x01"
TAG_TEX_ASSIGN    = b"\x0A\x01"
TAG_FACE_MTLS     = b"\x00\x01"
TAG_FACE_TRI      = b"\xFF\x00"
TAG_UV_POINTS     = b"\x03\x01"

_F32 = struct.Struct("<f")
_F2  = struct.Struct("<ff")

MAX_TEX = 100_000
MAX_UVS = 10_000


def _u16(d, o):
    return _U16.unpack_from(d, o)[0] if 0 <= o and o + 2 <= len(d) else None

def _u32(d, o):
    return _U32.unpack_from(d, o)[0] if 0 <= o and o + 4 <= len(d) else None

def _i32(d, o):
    return _I32.unpack_from(d, o)[0] if 0 <= o and o + 4 <= len(d) else None


def scan_lightmaps(data):
    n = len(data)
    th = data.find(TAG_TEX_HDR, 0, min(50, n))
    if th == -1:
        return {}, []
    count = _u32(data, th + 6)
    if not count or count <= 0 or count >= MAX_TEX:
        return {}, []

    lm_index_map = {}
    lm_names = []
    off = th + 6 + 4
    read = 0
    while read < count and off + 6 <= n:
        if data[off:off + 2] != TAG_TEX_ENTRY_A:
            break
        off += 2
        off += 4
        name_end = data.find(b"\x00", off)
        if name_end == -1:
            break
        cur_idx = read
        off = name_end + 1
        read += 1
        while off + 6 <= n and data[off:off + 2] in (TAG_TEX_ENTRY_PAD, TAG_TEX_ENTRY_B):
            if data[off:off + 2] == TAG_TEX_ENTRY_PAD:
                off += 10
            else:
                off += 2
                off += 4
                lm_end = data.find(b"\x00", off)
                if lm_end == -1:
                    off = n
                    break
                lm_name = data[off:lm_end].decode("ascii", errors="ignore").strip()
                if lm_name:
                    lm_index_map.setdefault(cur_idx, lm_name)
                    if lm_name not in lm_names:
                        lm_names.append(lm_name)
                off = lm_end + 1
    return lm_index_map, lm_names


def object_lightmap(data, obj_start, block_end, lm_index_map, tex_count):
    if not lm_index_map:
        return None, None
    p = obj_start
    while True:
        p = data.find(TAG_TEX_ASSIGN, p, block_end)
        if p == -1:
            break
        tid = _i32(data, p + 6)
        if tid is not None and 0 <= tid < tex_count and tid in lm_index_map:
            return tid, lm_index_map[tid]
        p += 2
    return None, None


def lightmap_face_uvs_from_passes(face_pass_uvs):
    out = []
    for passes in face_pass_uvs:
        if passes:
            out.append(passes[-1])
        else:
            out.append((-1, -1, -1))
    return out


TAG_OBJ_SPLIT   = b"\x07\x01"
TAG_UV_SETS     = (b"\xF3\x00", b"\x02\x01")
TAG_OBJ_NODE    = b"\xF0\x00"


def uv_pools_by_chain(data, obj_start, block_end):
    n = len(data)
    end = min(block_end, n)

    def kids(s, e):
        p = s
        guard = 0
        while p + 6 <= e and guard < 100000:
            guard += 1
            ce = _u32(data, p + 2)
            if not ce or ce <= p or ce > e:
                return
            yield data[p:p + 2], p, ce
            p = ce

    ce0 = _u32(data, obj_start + 2) if obj_start + 6 <= n else None
    if not ce0 or ce0 <= obj_start:
        return None
    if data[obj_start:obj_start + 2] == TAG_OBJ_NODE and ce0 <= n:
        obj_start, end = obj_start + 6, ce0
    elif ce0 > end:
        return None

    for tag, s0, e0 in kids(obj_start, end):
        if tag != TAG_OBJ_SPLIT:
            continue
        for tag2, s1, e1 in kids(s0 + 6, e0):
            if tag2 not in TAG_UV_SETS:
                continue
            pools = []
            for tag3, s2, e2 in kids(s1 + 10, e1):
                if tag3 != TAG_UV_POINTS:
                    continue
                cnt = _u32(data, s2 + 6)
                if cnt is None or cnt > MAX_UVS:
                    return None
                base = s2 + 10
                stop = min(base + cnt * 8, e2, n)
                avail = ((stop - base) // 8) * 8
                pools.append(list(_F2.iter_unpack(data[base:base + avail]))
                             if avail > 0 else [])
            return pools
        return None
    return None


def lightmap_uv_pool(data, obj_start, block_end, require_pair=False):
    pools = uv_pools_by_chain(data, obj_start, block_end)
    if pools is not None:
        live = [p for p in pools if p]
        if not live:
            return []
        if require_pair and len(live) < 2:
            return []
        return live[-1]

    n = len(data)
    last_off = last_cnt = None
    valid = 0
    p = obj_start
    while True:
        p = data.find(TAG_UV_POINTS, p, block_end)
        if p == -1:
            break
        cnt = _u32(data, p + 6)
        if cnt and 0 < cnt <= MAX_UVS and (p + 10 + cnt * 8) <= block_end:
            last_off, last_cnt = p, cnt
            valid += 1
        p += 2
    if last_off is None:
        return []
    if require_pair and valid < 2:
        return []
    base = last_off + 10
    end = base + last_cnt * 8
    if end > n:
        avail = ((n - base) // 8) * 8
        if avail <= 0:
            return []
        return list(_F2.iter_unpack(data[base:base + avail]))
    return list(_F2.iter_unpack(data[base:end]))


def read_face_pass_uvs(data, ff, tpl_mode, block_end):
    m = ff + 12
    if m + 10 > block_end or data[m:m + 2] != TAG_FACE_MTLS:
        return []
    sub_count = _u32(data, m + 6)
    if sub_count is None or not (1 <= sub_count <= 64):
        return []
    uv0 = m + 10
    stride = 6
    if tpl_mode == 2:
        uv0 = m + 10 + 4
        stride = 10
    passes = []
    q = uv0
    for _ in range(sub_count):
        if q + 6 > block_end:
            break
        passes.append((_u16(data, q), _u16(data, q + 2), _u16(data, q + 4)))
        q += stride
    return passes