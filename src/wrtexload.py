
import os, struct

try:
    from PIL import Image
    _PIL = True
except ImportError:
    _PIL = False

try:
    import numpy as _np
except Exception:
    _np = None

RAW_FORMATS = {0: ("a8r8g8b8", 4, False), 1: ("a4r4g4b4", 2, True),
               2: ("r8g8b8", 3, False), 5: ("r5g6b5", 2, True),
               7: ("a1r5g5b5", 2, True)}

DXT_FOURCC = {12: "DXT1", 13: "DXT1", 14: "DXT2", 15: "DXT3",
              16: "DXT4", 17: "DXT5"}
PREMULTIPLIED = frozenset({14, 16})

def _pct_is_dxt(fmt):          return fmt in DXT_FOURCC or fmt == 11
def _pct_dxt_name(fmt):        return DXT_FOURCC.get(fmt, "DXT1")
def _pct_block_bytes(fmt):     return 16 if fmt in (14, 15, 16, 17) else 8
def _pct_dxt_size(w, h, bb):
    return max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * bb
def _pct_read_u32(f):
    b = f.read(4)
    return struct.unpack("<I", b)[0] if len(b) == 4 else None
def _rgb565(v):
    r, g, b = (v >> 11) & 0x1F, (v >> 5) & 0x3F, v & 0x1F
    return ((r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2))

def _apply_swizzle(rgba, order):
    order = (order or "rgba").lower()
    if not rgba or order == "rgba" or len(rgba) % 4 != 0:
        return bytes(rgba)
    cmap = {"r": 0, "g": 1, "b": 2, "a": 3}
    src = bytes(rgba); out = bytearray(len(src)); n = len(src) // 4
    for j, ch in enumerate(order[:4]):
        out[j::4] = src[cmap[ch]::4] if ch in cmap else bytes(n)
    return bytes(out)

def _place_block(out, w, h, bx, by, blk16):
    ox, oy = bx * 4, by * 4
    for py in range(4):
        for px in range(4):
            ix, iy = ox + px, oy + py
            if ix >= w or iy >= h: continue
            s = (py * 4 + px) * 4; d = (iy * w + ix) * 4
            out[d:d + 4] = blk16[s:s + 4]

def _fill_block(out, w, h, bx, by, rgba):
    ox, oy = bx * 4, by * 4
    for py in range(4):
        for px in range(4):
            ix, iy = ox + px, oy + py
            if ix >= w or iy >= h: continue
            d = (iy * w + ix) * 4; out[d:d + 4] = bytes(rgba)

def _dxt1(block):
    c0 = block[0] | (block[1] << 8); c1 = block[2] | (block[3] << 8)
    bits = block[4] | (block[5] << 8) | (block[6] << 16) | (block[7] << 24)
    col = [_rgb565(c0), _rgb565(c1), None, None]
    if c0 > c1:
        col[2] = tuple((2*col[0][i]+col[1][i])//3 for i in range(3))
        col[3] = tuple((col[0][i]+2*col[1][i])//3 for i in range(3)); av=[255]*4
    else:
        col[2] = tuple((col[0][i]+col[1][i])//2 for i in range(3))
        col[3] = (0,0,0); av=[255,255,255,0]
    out = bytearray()
    for i in range(16):
        idx=(bits>>(i*2))&3; r,g,b=col[idx]; out.extend((r,g,b,av[idx]))
    return bytes(out)

def _dxt3(block):
    ab=block[0:8]; cb=block[8:16]; av=[]
    for i in range(8):
        av.append((ab[i]&0xF)*17); av.append(((ab[i]>>4)&0xF)*17)
    c0=cb[0]|(cb[1]<<8); c1=cb[2]|(cb[3]<<8)
    bits=cb[4]|(cb[5]<<8)|(cb[6]<<16)|(cb[7]<<24)
    col=[_rgb565(c0),_rgb565(c1),None,None]
    if c0>c1:
        col[2]=tuple((2*col[0][i]+col[1][i])//3 for i in range(3))
        col[3]=tuple((col[0][i]+2*col[1][i])//3 for i in range(3))
    else:
        col[2]=tuple((col[0][i]+col[1][i])//2 for i in range(3)); col[3]=(0,0,0)
    out=bytearray()
    for i in range(16):
        idx=(bits>>(i*2))&3; r,g,b=col[idx]; out.extend((r,g,b,av[i]))
    return bytes(out)

def _dxt5(block):
    a0,a1=block[0],block[1]; abits=0
    for i in range(6): abits|=block[2+i]<<(8*i)
    ai=[(abits>>(3*i))&7 for i in range(16)]
    ap=[a0,a1,0,0,0,0,0,0]
    if a0>a1:
        for k,(m,nn) in enumerate([(6,1),(5,2),(4,3),(3,4),(2,5),(1,6)]):
            ap[2+k]=(m*a0+nn*a1)//7
    else:
        for k,(m,nn) in enumerate([(4,1),(3,2),(2,3),(1,4)]):
            ap[2+k]=(m*a0+nn*a1)//5
        ap[6]=0; ap[7]=255
    cb=block[8:16]; c0=cb[0]|(cb[1]<<8); c1=cb[2]|(cb[3]<<8)
    bits=cb[4]|(cb[5]<<8)|(cb[6]<<16)|(cb[7]<<24)
    col=[_rgb565(c0),_rgb565(c1),None,None]
    if c0>c1:
        col[2]=tuple((2*col[0][i]+col[1][i])//3 for i in range(3))
        col[3]=tuple((col[0][i]+2*col[1][i])//3 for i in range(3))
    else:
        col[2]=tuple((col[0][i]+col[1][i])//2 for i in range(3)); col[3]=(0,0,0)
    out=bytearray()
    for i in range(16):
        idx=(bits>>(i*2))&3; r,g,b=col[idx]; out.extend((r,g,b,ap[ai[i]]))
    return bytes(out)

def _dxt_colors_np(cb):
    c0 = cb[:, 0].astype(_np.uint32) | (cb[:, 1].astype(_np.uint32) << 8)
    c1 = cb[:, 2].astype(_np.uint32) | (cb[:, 3].astype(_np.uint32) << 8)
    def unpack(v):
        o = _np.empty((len(v), 3), _np.uint16)
        r, g, b = (v >> 11) & 0x1F, (v >> 5) & 0x3F, v & 0x1F
        o[:, 0] = (r << 3) | (r >> 2)
        o[:, 1] = (g << 2) | (g >> 4)
        o[:, 2] = (b << 3) | (b >> 2)
        return o
    p0, p1 = unpack(c0), unpack(c1)
    wide = c0 > c1
    col = _np.empty((len(cb), 4, 3), _np.uint16)
    col[:, 0] = p0
    col[:, 1] = p1
    col[:, 2] = _np.where(wide[:, None], (2 * p0 + p1) // 3, (p0 + p1) // 2)
    col[:, 3] = _np.where(wide[:, None], (p0 + 2 * p1) // 3, 0)
    return col.astype(_np.uint8), wide


def _dxt_indices_np(cb):
    bits = (cb[:, 4].astype(_np.uint32) | (cb[:, 5].astype(_np.uint32) << 8)
            | (cb[:, 6].astype(_np.uint32) << 16)
            | (cb[:, 7].astype(_np.uint32) << 24))
    sh = (_np.arange(16, dtype=_np.uint32) * 2)
    return ((bits[:, None] >> sh[None, :]) & 3).astype(_np.uint8)


def _dxt5_alpha_np(ab):
    a0 = ab[:, 0].astype(_np.int32)
    a1 = ab[:, 1].astype(_np.int32)
    bits = _np.zeros(len(ab), _np.uint64)
    for i in range(6):
        bits |= ab[:, 2 + i].astype(_np.uint64) << _np.uint64(8 * i)
    sh = (_np.arange(16, dtype=_np.uint64) * 3)
    ai = ((bits[:, None] >> sh[None, :]) & 7).astype(_np.int32)
    pal = _np.zeros((len(ab), 8), _np.int32)
    pal[:, 0] = a0; pal[:, 1] = a1
    wide = a0 > a1
    for k, (m, n) in enumerate([(6, 1), (5, 2), (4, 3), (3, 4), (2, 5), (1, 6)]):
        pal[:, 2 + k] = _np.where(wide, (m * a0 + n * a1) // 7, pal[:, 2 + k])
    for k, (m, n) in enumerate([(4, 1), (3, 2), (2, 3), (1, 4)]):
        pal[:, 2 + k] = _np.where(wide, pal[:, 2 + k], (m * a0 + n * a1) // 5)
    pal[:, 6] = _np.where(wide, pal[:, 6], 0)
    pal[:, 7] = _np.where(wide, pal[:, 7], 255)
    return _np.take_along_axis(pal, ai, axis=1).astype(_np.uint8)


def _decode_dxt_np(data, w, h, dt):
    bs = 8 if dt == "DXT1" else 16
    bx, by = (w + 3) // 4, (h + 3) // 4
    need = bx * by * bs
    buf = data[:need]
    n_real = len(buf) // bs
    if len(buf) < need:
        buf = buf + b"\x00" * (need - len(buf))
    blk = _np.frombuffer(buf, dtype=_np.uint8).reshape(bx * by, bs)
    cb = blk[:, bs - 8:]
    col, wide = _dxt_colors_np(cb)
    idx = _dxt_indices_np(cb)
    n = bx * by
    rgb = _np.take_along_axis(col, idx[:, :, None].astype(_np.intp),
                              axis=1) if False else col[_np.arange(n)[:, None],
                                                        idx]
    px = _np.empty((n, 16, 4), _np.uint8)
    px[:, :, :3] = rgb
    if dt == "DXT1":
        px[:, :, 3] = _np.where(wide[:, None] | (idx != 3), 255, 0)
    elif dt in ("DXT2", "DXT3"):
        ab = blk[:, :8]
        lo = (ab & 0x0F).astype(_np.uint16) * 17
        hi = ((ab >> 4) & 0x0F).astype(_np.uint16) * 17
        a = _np.empty((n, 16), _np.uint8)
        a[:, 0::2] = lo
        a[:, 1::2] = hi
        px[:, :, 3] = a
    else:
        px[:, :, 3] = _dxt5_alpha_np(blk[:, :8])

    if n_real < n:
        px[n_real:] = 0

    img = px.reshape(by, bx, 4, 4, 4).transpose(0, 2, 1, 3, 4)
    img = img.reshape(by * 4, bx * 4, 4)
    return img[:h, :w].tobytes()


_BCN = {"DXT1": 1, "DXT2": 2, "DXT3": 2, "DXT4": 3, "DXT5": 3}


def _decode_dxt(data, w, h, dt):
    if _PIL and dt in _BCN and len(data) >= _pct_dxt_size(w, h, 8 if dt == "DXT1" else 16):
        try:
            return Image.frombytes("RGBA", (w, h), data, "bcn", _BCN[dt]).tobytes()
        except Exception:
            pass
    if _np is not None:
        try:
            return _decode_dxt_np(data, w, h, dt)
        except Exception:
            pass
    bs=8 if dt=="DXT1" else 16; bx=(w+3)//4; by=(h+3)//4
    out=bytearray(w*h*4); ptr=0
    for j in range(by):
        for i in range(bx):
            if ptr+bs>len(data):
                _fill_block(out,w,h,i,j,(0,0,0,0)); ptr+=bs; continue
            blk=data[ptr:ptr+bs]
            rb=(_dxt1(blk) if dt=="DXT1"
                else _dxt3(blk) if dt in ("DXT2","DXT3") else _dxt5(blk))
            _place_block(out,w,h,i,j,rb); ptr+=bs
    return bytes(out)

def _unpremultiply(rgba):
    if _np is None:
        out = bytearray(rgba)
        for i in range(0, len(out) - 3, 4):
            a = out[i + 3]
            if a and a != 255:
                for k in range(3):
                    out[i + k] = min(255, (out[i + k] * 255 + a // 2) // a)
        return bytes(out)
    a = _np.frombuffer(rgba, dtype=_np.uint8).reshape(-1, 4).astype(_np.uint16)
    al = _np.maximum(a[:, 3:4], 1)
    rgb = _np.minimum(255, (a[:, :3] * 255 + al // 2) // al)
    out = _np.empty(a.shape, _np.uint8)
    out[:, :3] = _np.where(a[:, 3:4] == 0, 0, rgb)
    out[:, 3] = a[:, 3]
    return out.tobytes()


def _decode_raw_np(raw, fmt):
    a = _np.frombuffer(raw, dtype=_np.uint8)
    if fmt == 0:
        n = len(a) // 4
        px = a[:n * 4].reshape(n, 4)
        out = _np.empty((n, 4), _np.uint8)
        out[:, 0] = px[:, 1]; out[:, 1] = px[:, 2]
        out[:, 2] = px[:, 3]; out[:, 3] = px[:, 0]
        if n and not out[:, 3].any():
            out[:, 3] = 255
        return out.tobytes()
    if fmt == 2:
        n = len(a) // 3
        px = a[:n * 3].reshape(n, 3)
        out = _np.empty((n, 4), _np.uint8)
        out[:, :3] = px
        out[:, 3] = 255
        return out.tobytes()
    if fmt in (1, 5, 7):
        n = len(a) // 2
        v = _np.frombuffer(raw[:n * 2], dtype=">u2").astype(_np.uint32)
        out = _np.empty((n, 4), _np.uint8)
        if fmt == 5:
            out[:, 0] = ((v >> 11) & 0x1F) << 3
            out[:, 1] = ((v >> 5) & 0x3F) << 2
            out[:, 2] = (v & 0x1F) << 3
            out[:, 3] = 255
        elif fmt == 1:
            out[:, 0] = ((v >> 8) & 0xF) * 17
            out[:, 1] = ((v >> 4) & 0xF) * 17
            out[:, 2] = (v & 0xF) * 17
            out[:, 3] = ((v >> 12) & 0xF) * 17
        else:
            out[:, 0] = ((v >> 10) & 0x1F) << 3
            out[:, 1] = ((v >> 5) & 0x1F) << 3
            out[:, 2] = (v & 0x1F) << 3
            out[:, 3] = _np.where((v >> 15) & 1, 255, 0)
        return out.tobytes()
    return None


def _decode_raw(raw, fmt, fix="rgba"):
    if _np is not None:
        try:
            fast = _decode_raw_np(raw, fmt)
        except Exception:
            fast = None
        if fast is not None:
            return (_apply_swizzle(fast, fix)
                    if (fix or "rgba").lower() != "rgba" else fast)
    out=bytearray()
    if fmt==0:
        for i in range(0,len(raw)-3,4):
            a,r,g,b=raw[i],raw[i+1],raw[i+2],raw[i+3]; out.extend((r,g,b,a))
    elif fmt==2:
        for i in range(0,len(raw)-2,3):
            r,g,b=raw[i],raw[i+1],raw[i+2]; out.extend((r,g,b,255))
    elif fmt==5:
        for i in range(0,len(raw)-1,2):
            v=(raw[i]<<8)|raw[i+1]
            out.extend((((v>>11)&0x1F)<<3,((v>>5)&0x3F)<<2,(v&0x1F)<<3,255))
    elif fmt==1:
        for i in range(0,len(raw)-1,2):
            v=(raw[i]<<8)|raw[i+1]
            out.extend((((v>>8)&0xF)*17,((v>>4)&0xF)*17,(v&0xF)*17,((v>>12)&0xF)*17))
    elif fmt==7:
        for i in range(0,len(raw)-1,2):
            v=(raw[i]<<8)|raw[i+1]
            out.extend((((v>>10)&0x1F)<<3,((v>>5)&0x1F)<<3,(v&0x1F)<<3,255 if (v>>15)&1 else 0))
    else:
        return None
    rgba=bytes(out)
    return _apply_swizzle(rgba, fix) if (fix or "rgba").lower()!="rgba" else rgba


class _PCT:
    def __init__(self, path): self.path=path; self.w=self.h=self.fmt=self.mips=0; self.doff=None
    def parse(self):
        with open(self.path,"rb") as f:
            while True:
                hdr=f.read(2)
                if len(hdr)<2: break
                ct=struct.unpack("<H",hdr)[0]; ob=f.read(4)
                if len(ob)<4: break
                co=struct.unpack("<I",ob)[0]
                if ct==0xF0: f.seek(4,1)
                elif ct==0xF1:
                    self.w=struct.unpack("<I",f.read(4))[0]; self.h=struct.unpack("<I",f.read(4))[0]
                elif ct==0xF2: self.fmt=struct.unpack("<I",f.read(4))[0]
                elif ct==0xF9: self.mips=struct.unpack("<I",f.read(4))[0]
                elif ct in (0xFA,0xFB): f.seek(4,1)
                elif co==0 and ct in (0xF3,0xF5,0xF6,0xF7,0xF8): f.seek(4,1)
                elif ct==0xF4: self.doff=f.tell(); break
                else: f.seek(co,1)
    def image(self):
        if self.doff is None or not _pct_is_dxt(self.fmt) or self.fmt in PREMULTIPLIED:
            return None
        need = _pct_dxt_size(self.w, self.h, _pct_block_bytes(self.fmt))
        with open(self.path, "rb") as f:
            f.seek(self.doff)
            hl = _pct_read_u32(f)
            if hl is None:
                return None
            f.seek(self.doff + hl)
            data = f.read(need)
        if len(data) < need or not self.w or not self.h:
            return None
        return Image.frombytes("RGBA", (self.w, self.h), data, "bcn",
                               _BCN[_pct_dxt_name(self.fmt)])
    def rgba(self, fix="rgba"):
        if self.doff is None or self.w==0 or self.h==0: return None
        with open(self.path,"rb") as f:
            if _pct_is_dxt(self.fmt):
                f.seek(self.doff); hl=_pct_read_u32(f)
                if hl is None: return None
                f.seek(self.doff+hl)
                data=f.read(_pct_dxt_size(self.w,self.h,_pct_block_bytes(self.fmt)))
                rgba=_decode_dxt(data,self.w,self.h,_pct_dxt_name(self.fmt))
                if self.fmt in PREMULTIPLIED:
                    rgba=_unpremultiply(rgba)
                return rgba, self.w, self.h
            if self.fmt in RAW_FORMATS:
                _,bpp,_=RAW_FORMATS[self.fmt]; f.seek(self.doff)
                raw=f.read(self.w*self.h*bpp); rgba=_decode_raw(raw,self.fmt,fix)
                return (rgba,self.w,self.h) if rgba else None
            f.seek(self.doff); raw=f.read(self.w*self.h*4)
            return bytes(raw), self.w, self.h


def build_pct_cache(root):
    cache={}
    if not root or not os.path.exists(root): return cache
    for dp,_,fns in os.walk(root):
        for fn in fns:
            if fn.lower().endswith(".pct"):
                cache[os.path.splitext(fn)[0].lower()]=os.path.join(dp,fn)
    return cache


import collections

_MEMO = collections.OrderedDict()
_MEMO_PIXELS = 0
_MEMO_BUDGET = 48 * 1024 * 1024


def set_cache_budget(pixels):
    global _MEMO_BUDGET
    _MEMO_BUDGET = max(0, int(pixels))
    _trim_memo()


def _img_pixels(img):
    try:
        return img.size[0] * img.size[1]
    except Exception:
        return 0


def _trim_memo():
    global _MEMO_PIXELS
    while _MEMO and _MEMO_PIXELS > _MEMO_BUDGET:
        _k, v = _MEMO.popitem(last=False)
        if v is not None:
            _MEMO_PIXELS -= _img_pixels(v)


def forget(name):
    global _MEMO_PIXELS
    v = _MEMO.pop((name or "").lower(), None)
    if v is not None:
        _MEMO_PIXELS -= _img_pixels(v)


_DIMS = {}

_PREFER = "larger"

def set_source_preference(mode):
    global _PREFER
    if mode in ("png", "pct", "larger"):
        _PREFER = mode
        _MEMO.clear()

def _pct_pixels(path):
    if path in _DIMS:
        return _DIMS[path]
    n = _pct_pixels_uncached(path)
    _DIMS[path] = n
    return n


def _png_pixels(path):
    if path in _DIMS:
        return _DIMS[path]
    n = _png_pixels_uncached(path)
    _DIMS[path] = n
    return n


def _pct_pixels_uncached(path):
    try:
        pic = _PCT(path); pic.parse()
        if pic.w and pic.h:
            return pic.w * pic.h
    except Exception:
        pass
    return 0

def _png_pixels_uncached(path):
    try:
        with Image.open(path) as im:
            return im.size[0] * im.size[1]
    except Exception:
        return 0

def _load_png(path):
    try:
        return Image.open(path).convert("RGBA")
    except Exception:
        return None

def _load_pct(path, fix_order):
    try:
        pic = _PCT(path); pic.parse()
        try:
            whole = pic.image()
        except Exception:
            whole = None
        if whole is not None:
            return whole
        res = pic.rgba(fix_order)
        if res:
            rgba, w, h = res
            return Image.frombytes("RGBA", (w, h), bytes(rgba))
    except Exception:
        pass
    return None

BUILTIN = collections.OrderedDict((
    ("white", ("white", (255, 255, 255, 255))),
    ("whitelm", ("whiteLM", (255, 255, 255, 255))),
    ("black", ("black", (0, 0, 0, 255))),
    ("detailneutral", ("detailNeutral", None)),
))


def builtin_image(name, size=4):
    rgba = BUILTIN.get((name or "").strip().lower(), (None, None))[1]
    if rgba is None or not _PIL:
        return None
    return Image.new("RGBA", (size, size), rgba)


def load_texture_image(name, png_cache, pct_cache, fix_order="rgba"):
    if not name or not _PIL:
        return None
    key = name.lower()
    if key in _MEMO:
        _MEMO.move_to_end(key)
        return _MEMO[key]
    ppng = (png_cache or {}).get(key)
    ppct = (pct_cache or {}).get(key)

    img = None
    if _PREFER == "png":
        img = _load_png(ppng) if ppng else None
        if img is None and ppct:
            img = _load_pct(ppct, fix_order)
    elif _PREFER == "pct":
        img = _load_pct(ppct, fix_order) if ppct else None
        if img is None and ppng:
            img = _load_png(ppng)
    else:
        if ppng and ppct:
            if _pct_pixels(ppct) > _png_pixels(ppng):
                img = _load_pct(ppct, fix_order) or _load_png(ppng)
            else:
                img = _load_png(ppng) or _load_pct(ppct, fix_order)
        elif ppng:
            img = _load_png(ppng)
        elif ppct:
            img = _load_pct(ppct, fix_order)
    if img is None:
        img = builtin_image(key)

    global _MEMO_PIXELS
    _MEMO[key] = img
    if img is not None:
        _MEMO_PIXELS += _img_pixels(img)
        _trim_memo()
    return img


ALPHA_OPAQUE = "opaque"
ALPHA_CUTOUT = "cutout"
ALPHA_BLEND  = "blend"

_ALPHA_CLASS = {}


def alpha_class(name, img):
    key = (name or "").lower()
    if key in _ALPHA_CLASS:
        return _ALPHA_CLASS[key]
    res = (ALPHA_OPAQUE, 1.0)
    try:
        if img is not None and img.mode == "RGBA":
            a = img.getchannel("A")
            lo, hi = a.getextrema()
            if lo >= 255:
                res = (ALPHA_OPAQUE, 1.0)
            else:
                h = a.histogram()
                n = float(sum(h)) or 1.0
                ends = (h[0] + h[255]) / n
                res = ((ALPHA_CUTOUT if ends >= 0.96 else ALPHA_BLEND),
                       h[255] / n)
    except Exception:
        res = (ALPHA_OPAQUE, 1.0)
    _ALPHA_CLASS[key] = res
    return res


def cache_stats():
    return len(_MEMO), _MEMO_PIXELS, _MEMO_BUDGET


def clear_cache():
    global _MEMO_PIXELS
    _ALPHA_CLASS.clear()
    _MEMO.clear()
    _MEMO_PIXELS = 0
    _DIMS.clear()

def pct_clamp(path):
    try:
        with open(path, "rb") as f:
            d = f.read(0x60)
    except Exception:
        return False, False
    p = 10
    while p + 6 <= len(d):
        ct, end = struct.unpack_from("<HI", d, p)
        if ct == 0xFA and p + 10 <= len(d):
            fl = struct.unpack_from("<I", d, p + 6)[0]
            return bool(fl & 8), bool(fl & 0x10)
        if ct == 0xF4 or end <= p:
            break
        p = end
    return False, False


def pct_repeating(data):
    d = bytearray(data)
    p = 10
    while p + 6 <= min(len(d), 0x200):
        ct, end = struct.unpack_from("<HI", d, p)
        if ct == 0xFA and p + 10 <= len(d):
            struct.pack_into("<I", d, p + 6, struct.unpack_from("<I", d, p + 6)[0] & ~0x18)
            return bytes(d)
        if ct == 0xF4 or end <= p:
            break
        p = end
    return None
