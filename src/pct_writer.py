
import struct

PCT_FORMAT_RGB888 = 2

_FA_DEFAULT = 0x1C
_FB_DEFAULT = 0


def _u32(v):
    return struct.pack("<I", v & 0xFFFFFFFF)


def _u16(v):
    return struct.pack("<H", v & 0xFFFF)


def pack_rgb888(rgba_bytes):
    src = bytes(rgba_bytes)
    n = len(src) // 4
    out = bytearray(n * 3)
    out[0::3] = src[0::4]
    out[1::3] = src[1::4]
    out[2::3] = src[2::4]
    return bytes(out)


def pack_rgb888_bgr_on_disk(rgba_bytes):
    return pack_rgb888(rgba_bytes)


def build_pct_rgb888(rgba_bytes, width, height, fa=_FA_DEFAULT, fb=_FB_DEFAULT):
    need = width * height * 4
    rgba_bytes = bytes(rgba_bytes)
    if len(rgba_bytes) != need:
        rgba_bytes = (rgba_bytes + b"\x00" * need)[:need]

    payload = pack_rgb888(rgba_bytes)

    chunks = [
        (0xF0, b"TCIP"),
        (0xF1, struct.pack("<II", width, height)),
        (0xF2, _u32(PCT_FORMAT_RGB888)),
        (0xF9, _u32(1)),
        (0xFA, _u32(fa)),
        (0xFB, _u32(fb)),
        (0xF4, payload),
    ]

    out = bytearray()
    offset = 0
    for chunk_id, body in chunks:
        offset += 6 + len(body)
        out += _u16(chunk_id)
        out += _u32(offset)
        out += body

    end_pos = len(out) + 6
    out += _u16(0x0001)
    out += _u32(end_pos)
    return bytes(out)


def write_pct_rgb888(rgba_bytes, width, height, out_path,
                     fa=_FA_DEFAULT, fb=_FB_DEFAULT):
    blob = build_pct_rgb888(rgba_bytes, width, height, fa=fa, fb=fb)
    with open(out_path, "wb") as fh:
        fh.write(blob)
    return len(blob)


def parse_pct_header(data):
    pos = 0
    width = height = fmt = mips = None
    payload_off = payload_len = None
    n = len(data)
    while pos + 6 <= n:
        tag = struct.unpack_from("<H", data, pos)[0]
        end = struct.unpack_from("<I", data, pos + 2)[0]
        if end <= pos or end > n:
            break
        if tag == 0xF1:
            width, height = struct.unpack_from("<II", data, pos + 6)
        elif tag == 0xF2:
            fmt = struct.unpack_from("<I", data, pos + 6)[0]
        elif tag == 0xF9:
            mips = struct.unpack_from("<I", data, pos + 6)[0]
        elif tag == 0xF4:
            payload_off = pos + 6
            payload_len = end - payload_off
            break
        pos = end
    return dict(width=width, height=height, format=fmt, mips=mips,
                payload_off=payload_off, payload_len=payload_len,
                file_size=n)


def read_pct_rgb888_header(path):
    with open(path, "rb") as fh:
        data = fh.read()
    return parse_pct_header(data)


def read_pct_rgb888(path):
    with open(path, "rb") as fh:
        data = fh.read()
    hdr = parse_pct_header(data)
    if hdr["format"] != PCT_FORMAT_RGB888:
        raise ValueError("not an r8g8b8 .pct (format code %r)" % hdr["format"])
    w, h = hdr["width"], hdr["height"]
    off = hdr["payload_off"]
    raw = data[off:off + w * h * 3]
    out = bytearray(w * h * 4)
    out[0::4] = raw[0::3]
    out[1::4] = raw[1::3]
    out[2::4] = raw[2::3]
    out[3::4] = b"\xFF" * (w * h)
    return w, h, bytes(out)


def _np():
    import numpy
    return numpy


def _to565(np, c, mode):
    q = c * np.array([31.0, 63.0, 31.0], np.float32) / 255.0
    q = np.floor(q + 1e-4) if mode == "lo" else (np.ceil(q - 1e-4) if mode == "hi" else np.floor(q + 0.5))
    q = np.clip(q, 0, (31, 63, 31)).astype(np.int32)
    return (q[:, 0] << 11) | (q[:, 1] << 5) | q[:, 2]


def _from565(np, v):
    return np.stack([((v >> 11) & 31) * 255.0 / 31.0, ((v >> 5) & 63) * 255.0 / 63.0,
                     (v & 31) * 255.0 / 31.0], 1).astype(np.float32)


def _flat_ends(np, col):
    best = None
    k = np.array([31.0, 63.0, 31.0])
    a, b = [], []
    for ch in range(3):
        lo = int(min(k[ch], max(0, np.floor(col[ch] * k[ch] / 255.0))))
        hi = int(min(k[ch], lo + 1))
        best = min(((abs((2 * x + y) / 3.0 * 255.0 / k[ch] - col[ch]), x, y)
                    for x in (lo, hi) for y in (lo, hi)), key=lambda t: t[0])
        a.append(best[1])
        b.append(best[2])
    c0 = (a[0] << 11) | (a[1] << 5) | a[2]
    c1 = (b[0] << 11) | (b[1] << 5) | b[2]
    if c0 == c1:
        return c0, c1, 0
    return (c0, c1, 2) if c0 > c1 else (c1, c0, 3)


def _blocks(np, img):
    h, w, n = img.shape
    hp, wp = max(4, (h + 3) // 4 * 4), max(4, (w + 3) // 4 * 4)
    if (hp, wp) != (h, w):
        img = np.pad(img, ((0, hp - h), (0, wp - w), (0, 0)), mode="edge")
    return img.reshape(hp // 4, 4, wp // 4, 4, n).transpose(0, 2, 1, 3, 4).reshape(-1, 16, n)


def _color_blocks(np, blk):
    blk = blk.astype(np.float32)
    lo, hi = blk.min(1), blk.max(1)
    flat = (hi - lo).max(1) < 0.5
    inset = (hi - lo) / 16.0
    c0, c1 = _to565(np, hi - inset, "near"), _to565(np, lo + inset, "near")
    swap = c0 < c1
    c0, c1 = np.where(swap, c1, c0), np.where(swap, c0, c1)
    p0, p1 = _from565(np, c0), _from565(np, c1)
    pal = np.stack([p0, p1, (2 * p0 + p1) / 3.0, (p0 + 2 * p1) / 3.0], 1)
    idx = np.empty((len(blk), 16), np.uint32)
    for s in range(0, len(blk), 4096):
        d = ((blk[s:s + 4096, :, None, :] - pal[s:s + 4096, None, :, :]) ** 2).sum(-1)
        idx[s:s + 4096] = d.argmin(-1)
    idx[c0 == c1] = 0
    if flat.any():
        memo = {}
        for i in np.nonzero(flat)[0]:
            key = tuple(blk[i, 0])
            if key not in memo:
                memo[key] = _flat_ends(np, key)
            c0[i], c1[i], idx[i] = memo[key]
    bits = (idx << (2 * np.arange(16, dtype=np.uint32))[None, :]).sum(1, dtype=np.uint64).astype(np.uint32)
    out = np.zeros(len(blk), dtype=[("c0", "<u2"), ("c1", "<u2"), ("i", "<u4")])
    out["c0"], out["c1"], out["i"] = c0, c1, bits
    return out


def _alpha_blocks(np, a):
    a = a.astype(np.float32)
    a0, a1 = a.max(1), a.min(1)
    pal = np.stack([a0, a1] + [((7 - k) * a0 + k * a1) / 7.0 for k in range(1, 7)], 1)
    idx = np.abs(a[:, :, None] - pal[:, None, :]).argmin(-1).astype(np.uint64)
    idx[a0 == a1] = 0
    bits = (idx << (3 * np.arange(16, dtype=np.uint64))[None, :]).sum(1, dtype=np.uint64)
    out = np.zeros((len(a), 8), np.uint8)
    out[:, 0], out[:, 1] = a0.astype(np.uint8), a1.astype(np.uint8)
    for k in range(6):
        out[:, 2 + k] = ((bits >> np.uint64(8 * k)) & np.uint64(255)).astype(np.uint8)
    return out


def _dxt_level(np, img, alpha):
    blk = _blocks(np, img)
    col = _color_blocks(np, blk[:, :, :3])
    if not alpha:
        return col.tobytes()
    cb = np.frombuffer(col.tobytes(), np.uint8).reshape(-1, 8)
    return np.concatenate([_alpha_blocks(np, blk[:, :, 3]), cb], 1).tobytes()


def build_pct_dxt(rgba_bytes, width, height, alpha=False):
    np = _np()
    cur = np.frombuffer(bytes(rgba_bytes), np.uint8).reshape(height, width, 4).astype(np.float32)
    n_mip = max(1, min(width, height).bit_length())
    levels = []
    for i in range(n_mip):
        levels.append(_dxt_level(np, np.clip(cur + 0.5, 0, 255).astype(np.uint8), alpha))
        if i + 1 < n_mip:
            hh, ww = cur.shape[0] // 2, cur.shape[1] // 2
            cur = cur[:hh * 2, :ww * 2].reshape(hh, 2, ww, 2, 4).mean((1, 3))
    table = (n_mip * 4 + 15) & ~15
    offs, o = [], table
    for lv in levels:
        offs.append(o)
        o += len(lv)
    payload = struct.pack("<%dI" % n_mip, *offs).ljust(table, b"\0") + b"".join(levels)
    out = bytearray()
    for cid, body in ((0xF0, b"TCIP"), (0xF1, struct.pack("<II", width, height)),
                      (0xF2, _u32(17 if alpha else 12)), (0xF9, _u32(n_mip)),
                      (0xFA, _u32(0)), (0xFB, _u32(0)), (0xF4, payload)):
        out += _u16(cid) + _u32(len(out) + 6 + len(body)) + body
    out += _u16(1) + _u32(len(out) + 6)
    return bytes(out)


def write_pct_dxt(rgba_bytes, width, height, out_path, alpha=False):
    blob = build_pct_dxt(rgba_bytes, width, height, alpha)
    with open(out_path, "wb") as fh:
        fh.write(blob)
    return len(blob)
