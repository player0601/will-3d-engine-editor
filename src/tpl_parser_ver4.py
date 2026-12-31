import struct, os, json, time, math, re
import tkinter as tk
import threading
import traceback
import warnings


import wrlod
import wrlightmap
import wrbump
import wrtexload
import wrplace
import wrtpl
import wranim
try:
    import wrglanim
except Exception:
    wrglanim = None
    
import wrclass
import wrpreset
import wrlodpreset
import wrui

os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = "1"

warnings.filterwarnings("ignore", category=UserWarning, module="pkg_resources")
warnings.filterwarnings("ignore", category=DeprecationWarning, module="pkg_resources")
from tkinter import filedialog, messagebox, colorchooser

TAG_OBJ_START     = b"\xF0\x00"
TAG_VERTS         = b"\xF1\x00"
TAG_FACE_F2       = b"\xF2\x00"
TAG_UV_F3         = b"\xF3\x00"
TAG_NAME_ANCHOR   = b"\xF4\x00"
TAG_UV_HDR_PRE    = b"\xF5\x00"
TAG_NAME_PAD      = b"\xF6\x00"
TAG_FACE_TRI      = b"\xFF\x00"
TAG_FACE_0601     = b"\x06\x01"
TAG_FACE_FE       = b"\xFE\x00"
TAG_UV_POINTS     = b"\x03\x01"
TAG_TEX_HDR       = b"\x55\x01"
TAG_TEX_ENTRY_A   = b"\x56\x01"
TAG_TEX_ENTRY_PAD = b"\x57\x01"
TAG_TEX_ENTRY_B   = b"\x58\x01"
TAG_SNIA_HEADER   = b"\xB8\x01"
TAG_SNIA_ENTRY    = b"\xB9\x01"
TAG_SNIA_SCRIPT   = b"\xBA\x01"
TAG_BOUNDS_A      = b"\x1F\x02"
TAG_BOUNDS_B      = b"\x20\x02"
TAG_GLOBAL_SCN_HEADER  = b"\x1E\x02"
TAG_SEQ_LIST      = b"\xE6\x02"
TAG_SEQ_ENTRY     = b"\xE7\x02"
TAG_SEQ_F3        = b"\xF3\x02"
TAG_SEQ_F4        = b"\xF4\x02"
TAG_SEQ_F7        = b"\xF7\x02"
TAG_FACE_MTLS     = b"\x00\x01"
TAG_OBJ_SPLIT     = b"\x07\x01"
TAG_SPLIT_ALLOC   = b"\x04\x01"
TAG_MTL_COUNT     = b"\x0B\x01"
TAG_TEX_ASSIGN    = b"\x0A\x01"
TAG_CHUNK_END     = b"\x01\x00"


FACE_DEBUG_ENABLED        = True
FACE_DEBUG_ONLY_MISMATCH  = True
FACE_FORCE_COUNT          = False
ENABLE_LIGHTMAPS          = True
ENABLE_BUMP               = True
BUMP_STRENGTH             = 0.75
ENABLE_SNIA_CLASSES       = False
ENABLE_ITEM_GROUND_SNAP   = True
ITEM_AIR_ARC_DIST         = 4.5
ITEM_AIR_MIN_DROP         = 4.0

TPL_SCALE_PREFIXES = ("item_",)

_LAST_FOG_PARAMS = None

def _tpl_gets_anim_scale(tpl_path_or_name):
    name = os.path.splitext(os.path.basename(tpl_path_or_name or ""))[0].lower()
    return bool(name) and name.startswith(TPL_SCALE_PREFIXES)

TPL_BINDPOSE_CONFIG = "viewer_tpl_bindpose.txt"
_TPL_BINDPOSE_DEFAULT = [
    "pwp_acd", "pwp_amg", "pwp_bmb", "pwp_bsk", "pwp_clt", "pwp_crb",
    "pwp_mcg", "pwp_mdg", "pwp_mng", "pwp_nuke", "pwp_stg", "pwp_svl",
]
_tpl_bindpose_cache = None

def _load_tpl_bindpose():
    global _tpl_bindpose_cache
    if _tpl_bindpose_cache is not None:
        return _tpl_bindpose_cache
    if not os.path.exists(TPL_BINDPOSE_CONFIG):
        try:
            with open(TPL_BINDPOSE_CONFIG, "w", encoding="utf-8") as f:
                f.write("# First-person weapon TPLs rendered in bind pose:\n")
                f.write("# their node hierarchy is NOT composed (doing so scatters\n")
                f.write("# the model). One base filename per line; trailing '*' =\n")
                f.write("# prefix match.\n")
                for n in _TPL_BINDPOSE_DEFAULT:
                    f.write(n + "\n")
        except OSError:
            pass
    names = set(n.lower() for n in _TPL_BINDPOSE_DEFAULT)
    prefixes = set()
    try:
        if os.path.exists(TPL_BINDPOSE_CONFIG):
            with open(TPL_BINDPOSE_CONFIG, "r", encoding="utf-8") as f:
                for line in f:
                    s = line.strip().lower()
                    if not s or s.startswith("#"):
                        continue
                    if s.endswith("*"):
                        prefixes.add(s[:-1])
                    else:
                        names.add(s)
    except OSError:
        pass
    _tpl_bindpose_cache = (names, prefixes)
    return _tpl_bindpose_cache

def _tpl_is_fps_weapon(tpl_path_or_name):
    name = os.path.splitext(os.path.basename(tpl_path_or_name or ""))[0].lower()
    if not name:
        return False
    names, prefixes = _load_tpl_bindpose()
    if name in names:
        return True
    return any(p and name.startswith(p) for p in prefixes)


SHOW_ITEM_OBJECTS = True

LIGHTMAP_MODE = "multiply"
LIGHTMAP_BRIGHTNESS = 1.0

SNIA_POS_PAD             = 50
SNIA_BACKSCAN_NEAR       = 25
SNIA_BACKSCAN_FAR        = 64
MUSIC_EOF_SCAN           = 8192
UV_CHUNK_EXPECTED_OFFSET = 167
UV_SCAN_RADIUS           = 256
LIGHT_EXPECTED_OFFSET    = 14
OBJECT_NAME_RADIUS       = 1024
FE_UV_SCAN_RADIUS        = 2048
FACE_TYPE_WINDOW         = 200
F2_REC_STRIDE            = 44
MAX_VERTS  = 1_000_000
MAX_FACES  = 10_000_000
MAX_UVS    = 10_000
MAX_TEX    = 100_000
FACE_SKIP_RANGES = []
IGNORE_NAMES = {"root", "secondobj", "thirdobj", "second_obj", "third_obj"}
CONFIG_PATH  = "viewer_config.json"
SNIA_BOX_HALF = 0.0005
BONE_BOX_HALF = 0.03


OGL_CONFIG: dict = {
    "SHOW_DOM_OBJECTS":   True,
    "CAM_STARTPOS_OGL":   True,
    "CAM_STARTPOS_INDEX": 0,
    
    "FULLSCREEN": False,

    "ORBIT_SPEED": 0.03,
    "PAN_SPEED":   0.0005,
    "ZOOM_STEP":   1.50,

    "NEAR":  0.01,
    "FAR":  50_000.0,

    "POLYGON_OFFSET_ENABLE": True,
    "POLYGON_OFFSET_FACTOR": 0,
    "POLYGON_OFFSET_UNITS":  0.01,

    "MULTISAMPLE_BUFFERS": 1,
    "MULTISAMPLE_SAMPLES": 4,
    
    "SKIP_TEXTURELESS_OBJECTS": True,
}

PIL_CONFIG: dict = {
    "CAM_STARTPOS_PIL":   True,
    "CAM_STARTPOS_INDEX": 0,

    "ORBIT_SPEED": 0.25,
    "PAN_SPEED":   0.005,
    "ZOOM_FACTOR": 1.20,
    
    "SKIP_TEXTURELESS_OBJECTS": False,
}

DEFAULT_THEME = {
    "bg_main":       "#1e1e1e",
    "bg_toolbar":    "#161620",
    "bg_toolbar2":   "#111118",
    "bg_canvas":     "#0d0d12",
    "bg_text":       "#111111",
    "bg_button":     "#2d2d2d",
    "bg_button_alt": "#252535",
    "fg_text":       "#e6e6e6",
    "fg_label":      "#cfcfcf",
    "fg_dim":        "#666666",
    "fg_wire":       "#4466aa",
    "fg_vert":       "#ffcc44",
    "fg_warn":       "#ff8800",
    "font_family":   "Consolas",
    "font_size":     10,
    "font_size_ui":  9,
}

try:
    import pygame as _pygame
    import OpenGL as _opengl_pkg
    _OGL_AVAILABLE = True
except ImportError:
    _OGL_AVAILABLE = False

try:
    import numpy as _np
    _NP = True
except ImportError:
    _NP = False

try:
    from PIL import Image, ImageDraw, ImageTk
    _PIL_AVAILABLE = True
    try:
        _PIL_BILINEAR = Image.Resampling.BILINEAR
        _PIL_NEAREST  = Image.Resampling.NEAREST
    except AttributeError:
        _PIL_BILINEAR = Image.BILINEAR
        _PIL_NEAREST  = Image.NEAREST
except ImportError:
    _PIL_AVAILABLE = False
    _PIL_BILINEAR  = 2
    _PIL_NEAREST   = 0
    
_S_U32 = struct.Struct("<I")
_S_I32 = struct.Struct("<i")
_S_U16 = struct.Struct("<H")
_S_F32 = struct.Struct("<f")
_S_F3  = struct.Struct("<fff")    


def u32(data, off):
    if off + 4 > len(data): return None
    return _S_U32.unpack_from(data, off)[0]

def i32(data, off):
    if off + 4 > len(data): return None
    return _S_I32.unpack_from(data, off)[0]

def u16(data, off):
    if off + 2 > len(data): return None
    return _S_U16.unpack_from(data, off)[0]

def f32(data, off):
    if off + 4 > len(data): return None
    return _S_F32.unpack_from(data, off)[0]

def read_cstring(data, off, limit=None):
    if off < 0 or off >= len(data): return "", off
    upper = len(data) if limit is None else min(len(data), limit)
    end = data.find(b"\x00", off, upper)
    if end == -1: end = upper
    return data[off:end].decode("ascii", errors="ignore").strip(), end


def load_config():
    if not os.path.exists(CONFIG_PATH):
        return {"tpl_dir": "", "lg_dir": "", "use_custom_dirs": True, "theme": {}}
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"tpl_dir": "", "lg_dir": "", "use_custom_dirs": True, "theme": {}}

def save_config(cfg):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


def clean_snia_name(name):
    if name and name.lower().startswith("snia"):
        return name[4:]
    return name

def is_snia_end_marker(data, off):
    return data[off:off+2] == TAG_SNIA_ENTRY
    
def is_item_object(obj):
    name = obj.get("name", "")
    return name.startswith("item_")       

def is_in_face_block(pos):
    for a, b in FACE_SKIP_RANGES:
        if a <= pos <= b: return True
    return False

def has_meaningful_uvs(uvs):
    return any(
        uv is not None and uv != (-1, -1, -1) and uv != (0, 0, 0)
        for uv in uvs
    )

def has_valid_tex_ids(faces):
    for f in faces:
        if len(f) > 3:
            t = f[3]
            if t is not None and t >= 0: return True
    return False

def _lightmap_brightness_lut(b):
    if b is None or b >= 0.999:
        return None
    b = max(0.0, float(b))
    return [min(255, max(0, int(round(v * b + 255.0 * (1.0 - b)))))
            for v in range(256)]
            
def object_disables_lightmap(obj):
    return "&ln" in obj.get("name", "")            

def normalize_name(s):
    return s.strip().lower().replace(" ", "").replace("_", "")

def is_ignored_name(name):
    n = normalize_name(name)
    return any(n == bad or n.startswith(bad) for bad in IGNORE_NAMES)

def is_domain_object(name):
    return wrplace.is_domain_object(name)

_face_debug_count = 0

def debug_face(msg, limit=200):
    global _face_debug_count
    if not getattr(debug_face, "enabled", True):
        return
    if _face_debug_count >= limit:
        return
    _face_debug_count += 1
    print(msg)
    

PCT_DEFAULTS = {
    "default_method":       "DXT3",
    "export_mipmaps":       True,
    "export_mip_count":     0,
    "export_max_mipmaps":   0,
    "show_mip":             0,
    "fix_channel_order":    "rgba",
    "export_channel_order": "argb",
    "stretch_mode":         "off",
    "stretch_pot_round":    "nearest",
    "stretch_custom_w":     256,
    "stretch_custom_h":     256,
}

RAW_FORMATS = {
    0: ("a8r8g8b8", 4, False),
    1: ("a4r4g4b4", 2, True),
    2: ("r8g8b8",   3, False),
    5: ("b5g6r5",   2, True),
    7: ("a1r5g5b5", 2, True),
}
DXT_FORMATS = (12, 13, 15, 17)

def pct_is_dxt(fmt):
    return fmt in (11, 12, 13, 15, 17)

def pct_dxt_type_name(fmt):
    if fmt in (11, 12, 13): return "DXT1"
    if fmt == 15:           return "DXT3"
    if fmt == 17:           return "DXT5"
    return "DXT1"

def _pct_align16(n):
    return (int(n) + 15) & ~15

def pct_dxt_block_bytes(fmt):
    return 16 if fmt in (15, 17) else 8

def pct_dxt_data_size(w, h, block_bytes):
    bw = max(1, (w + 3) // 4); bh = max(1, (h + 3) // 4)
    return bw * bh * block_bytes

def _pct_read_u32(f):
    b = f.read(4)
    if len(b) < 4: return None
    return struct.unpack("<I", b)[0]

def pct_apply_channel_swizzle(rgba_bytes, channel_order):
    order = (channel_order or "rgba").lower()
    if not rgba_bytes or order == "rgba" or len(rgba_bytes) % 4 != 0:
        return bytes(rgba_bytes)
    cmap = {"r": 0, "g": 1, "b": 2, "a": 3}
    src = bytes(rgba_bytes); out = bytearray(len(src)); n = len(src) // 4
    for j, ch in enumerate(order[:4]):
        if ch in cmap: out[j::4] = src[cmap[ch]::4]
        else:          out[j::4] = bytes(n)
    return bytes(out)

def pct_apply_export_swizzle(rgba_bytes, order):
    o = (order or "rgba").lower()
    if o == "rgba" or len(rgba_bytes) % 4 != 0:
        return bytes(rgba_bytes)
    mapping = {"r": 0, "g": 1, "b": 2, "a": 3}
    src = bytes(rgba_bytes); out = bytearray(len(src))
    for j, ch in enumerate(o[:4]):
        out[j::4] = src[mapping[ch]::4]
    return bytes(out)

def pct_pack_rgb565(r, g, b):
    return (((r >> 3) & 0x1F) << 11) | (((g >> 2) & 0x3F) << 5) | ((b >> 3) & 0x1F)

def pct_unpack_rgb565(v):
    return (((v >> 11) & 0x1F) << 3, ((v >> 5) & 0x3F) << 2, (v & 0x1F) << 3)

def pct_rgb565_to_rgb888(val):
    return (((val >> 11) & 0x1F) << 3, ((val >> 5) & 0x3F) << 2, (val & 0x1F) << 3)

def pct_color_distance_sq(c1, c2):
    dr = c1[0]-c2[0]; dg = c1[1]-c2[1]; db = c1[2]-c2[2]
    return dr*dr + dg*dg + db*db

def pct_place_block_into_image(out_bytes, width, height, block_x, block_y, rgba_block16):
    bx = block_x*4; by = block_y*4
    for py in range(4):
        for px in range(4):
            ix = bx+px; iy = by+py
            if ix >= width or iy >= height: continue
            src = (py*4+px)*4; dst = (iy*width+ix)*4
            out_bytes[dst:dst+4] = rgba_block16[src:src+4]

def pct_fill_block_with_color(out_bytes, width, height, block_x, block_y, rgba):
    bx = block_x*4; by = block_y*4
    for py in range(4):
        for px in range(4):
            ix = bx+px; iy = by+py
            if ix >= width or iy >= height: continue
            dst = (iy*width+ix)*4
            out_bytes[dst:dst+4] = bytes(rgba)

def pct_decode_dxt1_block(block):
    c0 = block[0] | (block[1] << 8); c1 = block[2] | (block[3] << 8)
    bits = block[4] | (block[5] << 8) | (block[6] << 16) | (block[7] << 24)
    col = [None]*4
    col[0] = pct_rgb565_to_rgb888(c0); col[1] = pct_rgb565_to_rgb888(c1)
    if c0 > c1:
        col[2] = tuple((2*col[0][i]+col[1][i])//3 for i in range(3))
        col[3] = tuple((col[0][i]+2*col[1][i])//3 for i in range(3))
        alpha_vals = [255, 255, 255, 255]
    else:
        col[2] = tuple((col[0][i]+col[1][i])//2 for i in range(3))
        col[3] = (0, 0, 0); alpha_vals = [255, 255, 255, 0]
    out = bytearray()
    for i in range(16):
        idx = (bits >> (i*2)) & 0x3
        r, g, b = col[idx]; out.extend((r, g, b, alpha_vals[idx]))
    return bytes(out)

def pct_decode_dxt3_block(block):
    alpha_bytes = block[0:8]; color_bytes = block[8:16]
    alpha_vals = []
    for i in range(8):
        b = alpha_bytes[i]
        alpha_vals.append((b & 0xF)*17); alpha_vals.append(((b >> 4) & 0xF)*17)
    c0 = color_bytes[0] | (color_bytes[1] << 8)
    c1 = color_bytes[2] | (color_bytes[3] << 8)
    bits = color_bytes[4] | (color_bytes[5] << 8) | (color_bytes[6] << 16) | (color_bytes[7] << 24)
    col = [None]*4
    col[0] = pct_rgb565_to_rgb888(c0); col[1] = pct_rgb565_to_rgb888(c1)
    if c0 > c1:
        col[2] = tuple((2*col[0][i]+col[1][i])//3 for i in range(3))
        col[3] = tuple((col[0][i]+2*col[1][i])//3 for i in range(3))
    else:
        col[2] = tuple((col[0][i]+col[1][i])//2 for i in range(3))
        col[3] = (0, 0, 0)
    out = bytearray()
    for i in range(16):
        idx = (bits >> (i*2)) & 0x3
        r, g, b = col[idx]; out.extend((r, g, b, alpha_vals[i]))
    return bytes(out)

def pct_decode_dxt5_block(block):
    a0 = block[0]; a1 = block[1]
    alpha_bits = 0
    for i in range(6):
        alpha_bits |= (block[2+i] << (8*i))
    alpha_indices = [(alpha_bits >> (3*i)) & 0x7 for i in range(16)]
    ap = [a0, a1, 0, 0, 0, 0, 0, 0]
    if a0 > a1:
        ap[2] = (6*a0+1*a1)//7; ap[3] = (5*a0+2*a1)//7
        ap[4] = (4*a0+3*a1)//7; ap[5] = (3*a0+4*a1)//7
        ap[6] = (2*a0+5*a1)//7; ap[7] = (1*a0+6*a1)//7
    else:
        ap[2] = (4*a0+1*a1)//5; ap[3] = (3*a0+2*a1)//5
        ap[4] = (2*a0+3*a1)//5; ap[5] = (1*a0+4*a1)//5
        ap[6] = 0; ap[7] = 255
    color_bytes = block[8:16]
    c0 = color_bytes[0] | (color_bytes[1] << 8)
    c1 = color_bytes[2] | (color_bytes[3] << 8)
    bits = color_bytes[4] | (color_bytes[5] << 8) | (color_bytes[6] << 16) | (color_bytes[7] << 24)
    col = [None]*4
    col[0] = pct_rgb565_to_rgb888(c0); col[1] = pct_rgb565_to_rgb888(c1)
    if c0 > c1:
        col[2] = tuple((2*col[0][i]+col[1][i])//3 for i in range(3))
        col[3] = tuple((col[0][i]+2*col[1][i])//3 for i in range(3))
    else:
        col[2] = tuple((col[0][i]+col[1][i])//2 for i in range(3))
        col[3] = (0, 0, 0)
    out = bytearray()
    for i in range(16):
        idx = (bits >> (i*2)) & 0x3
        r, g, b = col[idx]; out.extend((r, g, b, ap[alpha_indices[i]]))
    return bytes(out)

def pct_decode_dxt_blocks(data, width, height, dtype):
    block_size = 8 if dtype == "DXT1" else 16
    blocks_x = (width+3)//4; blocks_y = (height+3)//4
    out = bytearray(width*height*4); ptr = 0
    for by in range(blocks_y):
        for bx in range(blocks_x):
            if ptr + block_size > len(data):
                pct_fill_block_with_color(out, width, height, bx, by, (0,0,0,0))
                ptr += block_size; continue
            block = data[ptr:ptr+block_size]
            if dtype == "DXT1":   rgba_block = pct_decode_dxt1_block(block)
            elif dtype == "DXT3": rgba_block = pct_decode_dxt3_block(block)
            else:                 rgba_block = pct_decode_dxt5_block(block)
            pct_place_block_into_image(out, width, height, bx, by, rgba_block)
            ptr += block_size
    return bytes(out)

def pct_reorder_bytes_raw_rgba(raw_bytes):
    out = bytearray()
    for i in range(0, len(raw_bytes)-3, 4):
        a, r, g, b = raw_bytes[i], raw_bytes[i+1], raw_bytes[i+2], raw_bytes[i+3]
        out.extend((r, g, b, a))
    return bytes(out)

def pct_decode_raw_format(raw, w, h, fmt, fix_order="rgba"):
    try:
        import wrtexload as _WTX
        rgba = _WTX._decode_raw(raw, fmt, "rgba")
        if rgba is not None:
            if (fix_order or "rgba").lower() != "rgba":
                rgba = pct_apply_channel_swizzle(rgba, fix_order)
            return rgba
    except Exception:
        pass

    if fmt == 0:
        rgba = pct_reorder_bytes_raw_rgba(raw)
    elif fmt == 2:
        out = bytearray()
        for i in range(0, len(raw)-2, 3):
            r, g, b = raw[i], raw[i+1], raw[i+2]; out.extend((r, g, b, 255))
        rgba = bytes(out)
    elif fmt == 5:
        out = bytearray()
        for i in range(0, len(raw)-1, 2):
            val = raw[i] | (raw[i+1] << 8)
            r = ((val >> 11) & 0x1F) << 3; g = ((val >> 5) & 0x3F) << 2
            b = (val & 0x1F) << 3; out.extend((r, g, b, 255))
        rgba = bytes(out)
    elif fmt == 1:
        out = bytearray()
        for i in range(0, len(raw)-1, 2):
            val = raw[i] | (raw[i+1] << 8)
            a = ((val >> 12) & 0xF)*17; r = ((val >> 8) & 0xF)*17
            g = ((val >> 4) & 0xF)*17;  b = (val & 0xF)*17
            out.extend((r, g, b, a))
        rgba = bytes(out)
    elif fmt == 7:
        out = bytearray()
        for i in range(0, len(raw)-1, 2):
            val = raw[i] | (raw[i+1] << 8)
            a = 255 if (val >> 15) & 1 else 0
            r = ((val >> 10) & 0x1F) << 3; g = ((val >> 5) & 0x1F) << 3
            b = (val & 0x1F) << 3; out.extend((r, g, b, a))
        rgba = bytes(out)
    else:
        return None
    if (fix_order or "rgba").lower() != "rgba":
        rgba = pct_apply_channel_swizzle(rgba, fix_order)
    return rgba

def _pct_gather_block(rgba, width, height, bx, by):
    block = []; ox = bx*4; oy = by*4
    for py in range(4):
        y = oy+py; row = (y*width)*4
        for px in range(4):
            x = ox+px
            if x >= width or y >= height: block.append((0,0,0,0))
            else:
                i = row+x*4; block.append((rgba[i], rgba[i+1], rgba[i+2], rgba[i+3]))
    return block

def _pct_compress_color_block(pixels):
    cols = [(p[0], p[1], p[2]) for p in pixels]
    lums = [0.2126*c[0] + 0.7152*c[1] + 0.0722*c[2] for c in cols]
    min_i = lums.index(min(lums)); max_i = lums.index(max(lums))
    c_min = cols[min_i]; c_max = cols[max_i]
    c0_565 = pct_pack_rgb565(int(c_max[0]), int(c_max[1]), int(c_max[2]))
    c1_565 = pct_pack_rgb565(int(c_min[0]), int(c_min[1]), int(c_min[2]))
    if c0_565 < c1_565: c0_565, c1_565 = c1_565, c0_565
    c0 = pct_unpack_rgb565(c0_565); c1 = pct_unpack_rgb565(c1_565)
    palette = [c0, c1]
    if c0_565 > c1_565:
        palette.append(tuple((2*c0[i]+c1[i])//3 for i in range(3)))
        palette.append(tuple((c0[i]+2*c1[i])//3 for i in range(3)))
    else:
        palette.append(tuple((c0[i]+c1[i])//2 for i in range(3)))
        palette.append((0, 0, 0))
    bits = 0
    for i, px in enumerate(pixels):
        r, g, b, a = px
        if a < 128 and c0_565 <= c1_565:
            idx = 3
        else:
            best = 0; bestd = 1e18
            for pi, pcol in enumerate(palette):
                d = pct_color_distance_sq((r, g, b), pcol)
                if d < bestd: bestd = d; best = pi
            idx = best
        bits |= (idx & 0x3) << (i*2)
    return struct.pack("<H", c0_565) + struct.pack("<H", c1_565) + struct.pack("<I", bits)

def pct_compress_dxt1_block(pixels):
    return _pct_compress_color_block(pixels)

def pct_compress_dxt3_block(pixels):
    alpha_bytes = bytearray(8)
    for i in range(8):
        a0 = pixels[i*2][3] >> 4; a1 = pixels[i*2+1][3] >> 4
        alpha_bytes[i] = (a1 << 4) | (a0 & 0xF)
    rgb_pixels = [(p[0], p[1], p[2], 255) for p in pixels]
    return bytes(alpha_bytes) + _pct_compress_color_block(rgb_pixels)

def pct_compress_to_dxt1(rgba_bytes, width, height):
    out = bytearray()
    for by in range((height+3)//4):
        for bx in range((width+3)//4):
            out.extend(pct_compress_dxt1_block(_pct_gather_block(rgba_bytes, width, height, bx, by)))
    return bytes(out)

def pct_compress_to_dxt3(rgba_bytes, width, height):
    out = bytearray()
    for by in range((height+3)//4):
        for bx in range((width+3)//4):
            out.extend(pct_compress_dxt3_block(_pct_gather_block(rgba_bytes, width, height, bx, by)))
    return bytes(out)

def _pct_nearest_pow2(n, direction):
    n = max(1, int(n)); lo = 1 << (n.bit_length()-1)
    if lo == n: return n
    hi = lo << 1; d = (direction or "nearest").lower()
    if d == "up":   return hi
    if d == "down": return lo
    return lo if (n-lo) <= (hi-n) else hi

def pct_compute_export_size(width, height, s):
    mode = (s.get("stretch_mode") or "off").lower()
    if mode == "custom":
        return max(1, int(s.get("stretch_custom_w", 256))), max(1, int(s.get("stretch_custom_h", 256)))
    if mode == "pot":
        rnd = s.get("stretch_pot_round", "nearest")
        return _pct_nearest_pow2(width, rnd), _pct_nearest_pow2(height, rnd)
    return width, height

def pct_full_mip_count(width, height):
    m = max(1, int(width), int(height)); count = 1
    while m > 1:
        m >>= 1; count += 1
    return count

def pct_compute_mip_count(width, height, s):
    if not s.get("export_mipmaps", True): return 1
    full = pct_full_mip_count(width, height); count = full
    if s.get("export_mip_count", 0) and s["export_mip_count"] > 0:
        count = min(int(s["export_mip_count"]), full)
    if s.get("export_max_mipmaps", 0) and s["export_max_mipmaps"] > 0:
        count = min(count, int(s["export_max_mipmaps"]))
    return max(1, count)

def pct_resample_rgba(rgba, w, h, nw, nh):
    need = nw*nh*4
    if w == nw and h == nh:
        out = bytes(rgba)
    elif _PIL_AVAILABLE:
        img = Image.frombytes("RGBA", (w, h), bytes(rgba))
        img = img.resize((nw, nh), _PIL_BILINEAR)
        out = img.tobytes()
    else:
        out = (bytes(rgba) + b"\x00"*need)[:need]
    if len(out) != need:
        out = (bytes(out) + b"\x00"*need)[:need]
    return bytes(out)

def pct_build_mip_chain(rgba, w, h, count):
    chain = [(w, h, bytes(rgba))]
    for i in range(1, count):
        mw = max(1, w >> i); mh = max(1, h >> i)
        chain.append((mw, mh, pct_resample_rgba(rgba, w, h, mw, mh)))
    return chain

def pct_build_dxt_payload(mip_compressed):
    count = len(mip_compressed); hdrlen = _pct_align16(4*count)
    header = bytearray(hdrlen); cur = hdrlen
    for i, d in enumerate(mip_compressed):
        struct.pack_into("<I", header, i*4, cur); cur += len(d)
    return bytes(header) + b"".join(mip_compressed)

def pct_build_bytes(rgba, width, height, s):
    rgba = bytes(rgba)
    tw, th = pct_compute_export_size(width, height, s)
    if (tw, th) != (width, height):
        rgba = pct_resample_rgba(rgba, width, height, tw, th); width, height = tw, th
    need = width*height*4
    if len(rgba) != need: rgba = (rgba + b"\x00"*need)[:need]
    method = (s.get("default_method") or "RAW").upper()
    mip_count = pct_compute_mip_count(width, height, s)
    chain = pct_build_mip_chain(rgba, width, height, mip_count)
    if method == "DXT1":
        comp = [pct_compress_to_dxt1(d, mw, mh) for (mw, mh, d) in chain]
        payload = pct_build_dxt_payload(comp); pct_format = 0x0C
    elif method == "DXT3":
        comp = [pct_compress_to_dxt3(d, mw, mh) for (mw, mh, d) in chain]
        payload = pct_build_dxt_payload(comp); pct_format = 0x0F
    else:
        payload = b"".join(pct_apply_export_swizzle(d, s.get("export_channel_order"))
                           for (mw, mh, d) in chain)
        pct_format = 0
    chunks = [
        (0xF0, b"TCIP"),
        (0xF1, struct.pack("<II", width, height)),
        (0xF2, struct.pack("<I", pct_format)),
        (0xF9, struct.pack("<I", mip_count)),
        (0xFA, struct.pack("<I", 0)),
        (0xFB, struct.pack("<I", 0)),
        (0xF4, payload),
    ]
    out = bytearray(); offset = 0
    for cid, body in chunks:
        offset += 6 + len(body)
        out += struct.pack("<H", cid); out += struct.pack("<I", offset); out += body
    return bytes(out), width, height, pct_format, mip_count

class WLRPicture:
    def __init__(self, file_path):
        self.file_path = file_path
        self.width = 0; self.height = 0; self.format = 0
        self.mipsNum = 0; self.data_offset = None; self.data_size = None

    def parse_header(self):
        with open(self.file_path, "rb") as f:
            f.seek(0)
            while True:
                header = f.read(2)
                if not header or len(header) < 2: break
                chunkType = struct.unpack("<H", header)[0]
                ob = f.read(4)
                if len(ob) < 4: break
                chunkOffset = struct.unpack("<I", ob)[0]
                if chunkType == 0xF0:   f.seek(4, 1)
                elif chunkType == 0xF1:
                    self.width = struct.unpack("<I", f.read(4))[0]
                    self.height = struct.unpack("<I", f.read(4))[0]
                elif chunkType == 0xF2: self.format = struct.unpack("<I", f.read(4))[0]
                elif chunkType == 0xF9: self.mipsNum = struct.unpack("<I", f.read(4))[0]
                elif chunkType in (0xFA, 0xFB): f.seek(4, 1)
                elif chunkType == 0xF4:
                    self.data_offset = f.tell(); self.data_size = chunkOffset; break
                else: f.seek(chunkOffset, 1)

    def get_image_rgba_bytes(self, mip_index=0, fix_channel_order="rgba"):
        if self.data_offset is None or self.width == 0 or self.height == 0:
            return None
        baseW, baseH = self.width, self.height
        count = max(1, self.mipsNum)
        mi = max(0, min(int(mip_index), count-1))
        with open(self.file_path, "rb") as f:
            if pct_is_dxt(self.format):
                f.seek(self.data_offset); hdrlen = _pct_read_u32(f)
                if hdrlen is None: return None
                offsets = [hdrlen]
                for _ in range(count-1):
                    v = _pct_read_u32(f); offsets.append(v if v is not None else hdrlen)
                f.seek(self.data_offset + offsets[mi])
                mw = max(1, baseW >> mi); mh = max(1, baseH >> mi)
                data = f.read(pct_dxt_data_size(mw, mh, pct_dxt_block_bytes(self.format)))
                rgba = pct_decode_dxt_blocks(data, mw, mh, pct_dxt_type_name(self.format))
                return rgba, mw, mh
            if self.format in RAW_FORMATS:
                _, bpp, _sw = RAW_FORMATS[self.format]; off = 0
                for j in range(mi):
                    off += max(1, baseW >> j) * max(1, baseH >> j) * bpp
                f.seek(self.data_offset + off)
                mw = max(1, baseW >> mi); mh = max(1, baseH >> mi)
                raw = f.read(mw*mh*bpp)
                rgba = pct_decode_raw_format(raw, mw, mh, self.format, fix_channel_order)
                if rgba is None: return None
                return rgba, mw, mh
            off = 0
            for j in range(mi):
                off += max(1, baseW >> j) * max(1, baseH >> j) * 4
            f.seek(self.data_offset + off)
            mw = max(1, baseW >> mi); mh = max(1, baseH >> mi)
            raw = f.read(mw*mh*4)
            return bytes(raw), mw, mh    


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

def extract_domain_scripts(data, start, block_end):
    ba = data.find(TAG_SNIA_SCRIPT, start, block_end)
    if ba == -1:
        return []

    payload = ba + 6
    if payload >= block_end:
        return []

    null_cut = data.find(b"\x00", payload, block_end)
    end = null_cut if null_cut != -1 else block_end

    text = data[payload:end].decode("ascii", errors="ignore").strip()
    return [text] if text else []
    
def extract_tpl_script(data):
    start = 0
    while True:
        ba = data.find(b"\xBA\x01", start)
        if ba == -1:
            return ""
        payload = ba + 6
        if payload < len(data) and data[payload:payload+1] == b"[":
            end = data.find(b"\x00", payload)
            if end == -1:
                end = len(data)
            return data[payload:end].decode("ascii", errors="ignore")
        start = ba + 2

def _valid_face_header(data, pos):
    n = len(data)
    if pos + 12 > n:              
        return False
    chunk_size = u32(data, pos + 2)
    face_count = u32(data, pos + 6)
    if chunk_size is None or face_count is None:
        return False
    if face_count == 0 or face_count > MAX_FACES:
        return False
    if chunk_size == 0:
        return False
    if pos + 6 + chunk_size > n:
        return False
    if data[pos + 10:pos + 12] != TAG_FACE_TRI:
        return False
    return True
    
def _snia_box_corners(cx, cy, cz, half):
    return [
        (cx-half, cy-half, cz-half),
        (cx+half, cy-half, cz-half),
        (cx+half, cy+half, cz-half),
        (cx-half, cy+half, cz-half),
        (cx-half, cy-half, cz+half),
        (cx+half, cy-half, cz+half),
        (cx+half, cy+half, cz+half),
        (cx-half, cy+half, cz+half),
    ]

_BOX_EDGES = [
    (0,1),(1,2),(2,3),(3,0),
    (4,5),(5,6),(6,7),(7,4),
    (0,4),(1,5),(2,6),(3,7),
]

_BOX_QUADS = [
    (0,1,2,3),
    (4,5,6,7),
    (0,1,5,4),
    (3,2,6,7),
    (0,3,7,4),
    (1,2,6,5),
]    

def build_texture_cache(root):
    cache = {}
    for dirpath, dirnames, filenames in os.walk(root):
        for fn in filenames:
            name, ext = os.path.splitext(fn)
            if ext.lower() in (".png",".jpg",".jpeg",".bmp",".tga",".dds",".tif",".tiff"):
                cache[name.lower()] = os.path.join(dirpath, fn)
    return cache
    
def build_texture_cache_pct(root):
    cache = {}
    if not os.path.exists(root):
        return cache
    for dirpath, _, filenames in os.walk(root):
        for fn in filenames:
            if fn.lower().endswith('.pct'):
                name, ext = os.path.splitext(fn)
                cache[name.lower()] = os.path.join(dirpath, fn)
    return cache    


def _decompose_snia_matrix(m16):
    r0 = (m16[0], m16[1], m16[2])
    r1 = (m16[4], m16[5], m16[6])
    r2 = (m16[8], m16[9], m16[10])

    def _len(v): return math.sqrt(v[0]*v[0] + v[1]*v[1] + v[2]*v[2])
    sx, sy, sz = _len(r0), _len(r1), _len(r2)

    def _norm(v, s): return (v[0]/s, v[1]/s, v[2]/s) if s > 1e-9 else (0.0, 0.0, 0.0)
    n0 = _norm(r0, sx); n1 = _norm(r1, sy); n2 = _norm(r2, sz)
    rot = (n0, n1, n2)

    cy = math.sqrt(n0[0]*n0[0] + n1[0]*n1[0])
    if cy > 1e-6:
        pitch = math.atan2( n2[1], n2[2])
        yaw   = math.atan2(-n2[0], cy)
        roll  = math.atan2( n1[0], n0[0])
    else:
        pitch = math.atan2(-n1[2], n1[1])
        yaw   = math.atan2(-n2[0], cy)
        roll  = 0.0

    euler = (math.degrees(pitch), math.degrees(yaw), math.degrees(roll))
    return rot, (sx, sy, sz), euler


def _snia_rotate_offset(rot, dx, dy, dz):
    r0, r1, r2 = rot
    return (
        dx*r0[0] + dy*r1[0] + dz*r2[0],
        dx*r0[1] + dy*r1[1] + dz*r2[1],
        dx*r0[2] + dy*r1[2] + dz*r2[2],
    )


def _snia_box_corners_oriented(cx, cy, cz, half, rot=None):
    if rot is None:
        return _snia_box_corners(cx, cy, cz, half)
    offsets = (
        (-half,-half,-half), ( half,-half,-half), ( half, half,-half), (-half, half,-half),
        (-half,-half, half), ( half,-half, half), ( half, half, half), (-half, half, half),
    )
    out = []
    for (dx, dy, dz) in offsets:
        wx, wy, wz = _snia_rotate_offset(rot, dx, dy, dz)
        out.append((cx+wx, cy+wy, cz+wz))
    return out


def _snia_axis_gizmo(cx, cy, cz, length, rot):
    if rot is None:
        axes = ((length,0,0), (0,length,0), (0,0,length))
    else:
        axes = (
            _snia_rotate_offset(rot, length, 0, 0),
            _snia_rotate_offset(rot, 0, length, 0),
            _snia_rotate_offset(rot, 0, 0, length),
        )
    cols = ((1.0, 0.25, 0.25), (0.25, 1.0, 0.25), (0.35, 0.55, 1.0))
    origin = (cx, cy, cz)
    return [(origin, (cx+a[0], cy+a[1], cz+a[2]), c) for a, c in zip(axes, cols)]

def detect_face_type(data):
    n = len(data)
    start = 0
    while True:
        pos_06 = data.find(TAG_FACE_0601, start)
        if pos_06 == -1:
            break
        if _valid_face_header(data, pos_06):
            return 1, pos_06, pos_06 + 6
        start = pos_06 + 1
    start = 0
    while True:
        cand = data.find(TAG_FACE_FE, start)
        if cand == -1: break
        if b"\xFF\xFF\xFF\xFF" in data[cand:min(n, cand + FACE_TYPE_WINDOW)]:
            return 2, cand, cand + 6
        start = cand + 1
    for oi, oname, oend in find_objects(data):
        f1 = data.find(TAG_VERTS, oi + 6, oend)
        if f1 != -1 and _valid_f2_block(data, f1, oend):
            f2 = data.find(TAG_FACE_F2,
                           f1 + 10 + (u32(data, f1 + 6) or 0) * 12, oend)
            return 3, f2, f2 + 6
    return 1, -1, -1

def format_script_block(lines, base_indent="      "):
    out = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            out.append("")
            out.append(base_indent + line)
        else:
            out.append(base_indent + "  " + line)
    return out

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
    n = len(data)
    while start < block_end:
        cand = data.find(TAG_FACE_FE, start, block_end)
        if cand == -1: break
        if b"\xFF\xFF\xFF\xFF" in data[cand:min(block_end, cand + FACE_TYPE_WINDOW)]:
            return 2
        start = cand + 1
    return 1

def read_snia_strings(data, start, max_strings=3):
    n = len(data)
    p = start
    out = []
    for _ in range(max_strings):
        if p >= n:
            break
        s, end = read_cstring(data, p)
        if not s:
            break
        if len(s) > 128:
            break
        if not all(32 <= ord(c) < 127 for c in s):
            break
        out.append((s, p))
        p = end + 1
    return out

def _tpl_is_skinned_rig(nodes):
    if not nodes:
        return False

    def _depth(i):
        d = 0
        p = nodes[i]["parent"]
        seen = set()
        while p is not None and p not in seen and d < 200:
            seen.add(p)
            d += 1
            p = nodes[p]["parent"]
        return d

    max_depth = max(_depth(i) for i in range(len(nodes)))
    mesh_nodes = sum(1 for nd in nodes if nd.get("vert_count", 0) > 0)
    bone_nodes = sum(
        1 for nd in nodes
        if nd.get("vert_count", 0) == 0
        and (abs(nd["matrix"][12]) + abs(nd["matrix"][13])
             + abs(nd["matrix"][14])) > 1e-3)

    return max_depth >= 8 and bone_nodes >= 2 * max(1, mesh_nodes)


def find_objects(data):
    results = []
    n = len(data)
    i = 0
    while True:
        i = data.find(TAG_OBJ_START, i)
        if i == -1 or i + 8 > n: break
        if data[i+6:i+8] != TAG_NAME_ANCHOR: i += 1; continue
        if i + 12 <= n:
            _e0 = u32(data, i + 2)
            _e4 = u32(data, i + 8)
            if not (0 < _e0 - _e4 < n):
                i += 1; continue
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

def extract_split_tex_ids(data, obj_start, block_end):
    n = len(data)
    tex_ids = set()
    split_pos = data.find(TAG_OBJ_SPLIT, obj_start, block_end)
    if split_pos == -1: return tex_ids
    split_chunk_size = u32(data, split_pos + 2)
    if split_chunk_size is None: return tex_ids
    split_end = min(block_end, split_pos + 6 + split_chunk_size)
    p = split_pos + 6
    while p + 6 <= split_end:
        tag        = data[p:p+2]
        chunk_size = u32(data, p + 2)
        if chunk_size is None: break
        chunk_end = min(split_end, p + 6 + chunk_size)
        if tag == TAG_CHUNK_END: break
        if tag == TAG_SPLIT_ALLOC:
            if p + 10 > n: break
            split_count = u32(data, p + 6)
            if split_count is None or split_count > 100_000: break
            q = p + 10
            for _ in range(split_count):
                while q + 6 <= chunk_end:
                    sub_tag  = data[q:q+2]
                    sub_size = u32(data, q + 2)
                    if sub_size is None: break
                    sub_end = min(chunk_end, q + 6 + sub_size)
                    if sub_tag == TAG_CHUNK_END: q += 6; break
                    if sub_tag == TAG_MTL_COUNT:
                        if q + 10 > n: break
                        mtl_count = u32(data, q + 6)
                        if mtl_count is None or mtl_count > 100_000: q = sub_end; continue
                        r = q + 10
                        for _ in range(mtl_count):
                            while r + 6 <= sub_end:
                                mtl_tag  = data[r:r+2]
                                mtl_size = u32(data, r + 2)
                                if mtl_size is None: break
                                mtl_end = min(sub_end, r + 6 + mtl_size)
                                if mtl_tag == TAG_CHUNK_END: r += 6; break
                                if mtl_tag == TAG_TEX_ASSIGN:
                                    if r + 10 <= n:
                                        tex_idx = i32(data, r + 6)
                                        if tex_idx is not None and tex_idx >= 0:
                                            tex_ids.add(tex_idx)
                                r = mtl_end
                        q = sub_end
                    else: q = sub_end
        p = chunk_end
    return tex_ids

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
        if split_count is None or not (1 <= split_count <= 64):
            continue
 
        runs = []
        q = cand + 10
        ok = True
        for _ in range(split_count):
            e = data.find(b"\x05\x01", q, block_end)
            if e == -1:
                ok = False
                break
            base = u32(data, e + 6)
            run  = u32(data, e + 10)
            if base is None or run is None or run <= 0 or run > face_count:
                ok = False
                break
            nxt = data.find(b"\x05\x01", e + 2, block_end)
            hi  = nxt if nxt != -1 else block_end
            ta1 = data.find(TAG_TEX_ASSIGN, e, hi)
            tid = i32(data, ta1 + 6) if ta1 != -1 else None
            if tid is not None and (tid < 0 or tid == 0xFFFF or tid >= tex_count):
                tid = None
            lm_tid = None
            if ta1 != -1:
                ta2 = data.find(TAG_TEX_ASSIGN, ta1 + 2, hi)
                if ta2 != -1:
                    lm_tid = i32(data, ta2 + 6)
                    if lm_tid is not None and (lm_tid < 0 or lm_tid == 0xFFFF
                                               or lm_tid >= tex_count):
                        lm_tid = None
            runs.append((base, run, tid, lm_tid))
            q = e + 10
 
        if not ok or not runs:
            continue
        total = sum(r for _, r, _, _ in runs)
        if total == face_count:
            best = sorted(runs)
            break
        if best is None and total <= face_count:
            best = sorted(runs)
    return best or []    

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
    count_pos      = cpos + 6
    raw_face_count = u32(data, count_pos)
    raw_chunk_size = u32(data, cpos + 2)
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

    if FACE_DEBUG_ENABLED and (not FACE_DEBUG_ONLY_MISMATCH or (declared and parsed < declared)):
        print(f"[FACE] header=0x{cpos:08X} declared={declared or '?'} parsed={parsed} "
              f"stride={rec_len} resyncs={resyncs} verts={vert_count} "
              f"chunk={raw_chunk_size} mode={tpl_mode}")

    return faces, uvs, cpos, count_pos, max_uv, face_chunk_size, len(faces), tex_ids, last_uv_p, lm_uvs

def find_uv_header(data, start, block_end):
    i = start
    while i < block_end - 2:
        if data[i:i+2] in (b"\x02\x01", b"\xF3\x00"):
            expected = i + 10
            if expected + 2 <= block_end and data[expected:expected+2] == b"\x03\x01":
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

def _try_read_snia_string(data, p, n):
    if p >= n:
        return None, p
    b = data[p]
    if b == 0 or b < 32 or b > 126:
        return None, p
    candidate, end = read_cstring(data, p, limit=p + 64)
    if not candidate:
        return None, p
    if not all(32 <= ord(c) <= 126 for c in candidate):
        return None, p
    return candidate, end + 1

def parse_lg_snia(data):
    n = len(data)
    snia_pos = data.find(b"SNIA")
    if snia_pos == -1:
        start = data.find(TAG_SNIA_HEADER)
        if start == -1: return None, [], 0
    else:
        start = -1
        for radius in (SNIA_BACKSCAN_NEAR, SNIA_BACKSCAN_FAR):
            back_start = max(0, snia_pos - radius)
            for off in range(snia_pos, back_start - 1, -1):
                if off + 2 <= n and data[off:off+2] == TAG_SNIA_HEADER:
                    start = off; break
            if start != -1: break
        if start == -1: return None, [], 0
    count_pos = start + 6
    count     = u32(data, count_pos)
    if count is None or count <= 0 or count > 10_000_000: return None, [], 0
    pos = count_pos + 4
    entries = []
    last_end = 0
    for idx in range(count):
        b9 = data.find(TAG_SNIA_ENTRY, pos)
        if b9 == -1: break
        pos        = b9
        chunk_size = u32(data, pos + 2)
        if chunk_size is None: break
        block_end  = min(n, pos + chunk_size)
        p = pos + 6
        if data[p:p+4] == b"SNIA": p += 4
        snia_name, p_end1 = read_cstring(data, p)
        p = p_end1 + 1
        if data[p:p+4] == b"SNIA": p += 4
        snia_instance, p_end2 = read_cstring(data, p)
        p = p_end2 + 1
        snia_third = None
        if p < n and 32 <= data[p] <= 126:
            candidate, p_after = _try_read_snia_string(data, p, n)
            if candidate:
                snia_third = candidate
                p = p_after
                p += SNIA_POS_PAD - 1
            else:
                p += SNIA_POS_PAD
        else:
            p += SNIA_POS_PAD
        if p + 12 > n: break
        px, py, pz = _S_F3.unpack_from(data, p)

        snia_matrix = snia_rot = snia_scale = snia_euler = None
        mat_start = p - 48
        if mat_start >= 0 and mat_start + 64 <= n:
            try:
                snia_matrix = struct.unpack_from("<16f", data, mat_start)
                if all(math.isfinite(v) for v in snia_matrix):
                    snia_rot, snia_scale, snia_euler = _decompose_snia_matrix(snia_matrix)
                else:
                    snia_matrix = None
            except Exception:
                snia_matrix = snia_rot = snia_scale = snia_euler = None

        p += 12
        trailing = None
        if not is_snia_end_marker(data, p) and p + 4 <= n:
            trailing = f32(data, p); p += 4
        scripts = []
        scan = p
        while scan < block_end:
            next_ba = data.find(TAG_SNIA_SCRIPT, scan, block_end)
            next_b9 = data.find(TAG_SNIA_ENTRY,  scan, block_end)
            if next_b9 != -1 and (next_ba == -1 or next_b9 <= next_ba):
                break
            if next_ba == -1:
                break
            back = max(scan, next_ba - 16)
            if TAG_GLOBAL_SCN_HEADER in data[back:next_ba]:
                scan = next_ba + 6
                continue
            payload = next_ba + 6
            bound = block_end
            nxt_b9 = data.find(TAG_SNIA_ENTRY,  payload, bound)
            nxt_ba = data.find(TAG_SNIA_SCRIPT, payload, bound)
            if nxt_b9 != -1: bound = min(bound, nxt_b9)
            if nxt_ba != -1: bound = min(bound, nxt_ba)
            null_pos   = data.find(b"\x00", payload, bound)
            script_end = null_pos if null_pos != -1 else bound
            raw  = data[payload:script_end]
            text = raw.decode("ascii", errors="ignore")
            lines = [l.strip() for l in text.replace("\r", "").split("\n")
                     if l.strip() and sum(32 <= ord(c) <= 126 for c in l.strip())
                     >= max(4, len(l.strip()) // 2)]
            if lines:
                scripts.append(lines)
            scan = (null_pos + 1) if null_pos != -1 else bound
 
        entries.append({
            "index": idx, "chunk_off": pos, "chunk_size": chunk_size,
            "name": snia_name, "instance": snia_instance, "third": snia_third,
            "pos": (px, py, pz), "trailing": trailing, "scripts": scripts,
            "third_name": None, "third_off": None,
            "matrix": snia_matrix, "rotation": snia_rot,
            "scale": snia_scale, "euler": snia_euler,            
        })
        pos = p; last_end = block_end
    return (count if entries else None), entries, last_end

def _read_music_payload(data, payload, n):
    null_pos   = data.find(b"\x00", payload)
    script_end = null_pos if null_pos != -1 else n
    raw  = data[payload:script_end]
    text = raw.decode("ascii", errors="ignore")
    section   = None
    props     = {}
    extra     = []
    for line in text.replace("\r", "").split("\n"):
        line = line.strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line
            continue
        m = re.match(r'^(\w+)\s*=\s*"([^"]*)"', line)
        if m:
            props[m.group(1)] = m.group(2)
        else:
            extra.append(line)
    return {"section": section or "[MUSIC]", "props": props, "extra": extra}

def parse_lg_global_scn(data):
    n = len(data)
    music_marker = b"[MUSIC]"
    idx = data.rfind(music_marker)
    if idx != -1:
        return _read_music_payload(data, idx, n)

    pos = data.rfind(TAG_GLOBAL_SCN_HEADER)
    while pos != -1 and pos + 6 <= n:
        payload_start = pos + 6
        if (payload_start + 2 <= n and 
            data[payload_start:payload_start+2] == TAG_SNIA_SCRIPT):
            script_start = payload_start + 6
            if script_start < n and data[script_start] == ord("["):
                return _read_music_payload(data, script_start, n)
        pos = data.rfind(TAG_GLOBAL_SCN_HEADER, 0, pos)
    return None

def extract_lights(data):
    n = len(data)
    lights = []
    i = 0
    while True:
        i = data.find(b"\x81\x02", i)
        if i == -1: break
        if i + 8 > n: break
        name_off = i + LIGHT_EXPECTED_OFFSET
        if name_off + 2 > n or data[name_off:name_off+2] != b"\x82\x02":
            i += 2; continue
        name_start = name_off + 6
        name, _ = read_cstring(data, name_start)
        lights.append({"offset": i, "name": name})
        i = name_off + 2
    return lights

def extract_tpl_entries(data):
    actors = wrtpl.extract_tpl_actors(data)
    wrtpl.link_actor_placements(data, actors)

    entries = []
    for a in actors:
        entries.append({
            "offset":      a["e4_offset"],
            "lpta_offset": a["lpta_offset"],
            "root_end":    a["end_offset"],
            "name":        a["name"],
            "class":       a["class"],
            "end_offset":  a["end_offset"],
            "scripts":     a["scripts"],
            "placement":   a["placement"],
            "_actor":      a,
        })
    return entries

def extract_selections(data):
    n = len(data)
    selections = []
    pos = 0
    while True:
        pos = data.find(b"\x49\x03", pos)
        if pos == -1 or pos + 10 > n:
            break
        base = pos
        p    = base + 10
        entries = []
        while p + 2 < n:
            if data[p:p+2] != b"\x4A\x03":
                break
            p += 2
            if p + 4 > n: break
            sel_id = u32(data, p);  p += 4
            if p + 4 > n: break
            p += 4
            name, new_p = read_cstring(data, p)
            if not name: break
            entries.append({"id": sel_id, "name": name})
            p = new_p + 1
        if entries:
            selections.append({"offset": base, "count": len(entries), "entries": entries})
        pos = base + 2
    return selections

def extract_anim_sequences(data):
    n = len(data)
    results = []
    pos = 0
    while True:
        pos = data.find(TAG_SEQ_LIST, pos)
        if pos == -1: break
        if pos + 10 > n: break
        list_size = u32(data, pos + 2)
        count     = u32(data, pos + 6)
        if list_size is None or count is None or count <= 0 or count > 100000:
            pos += 2; continue
        list_end = min(n, pos + 6 + list_size)
        p = pos + 10
        entries = []
        if data[p:p+2] != TAG_SEQ_ENTRY: pos += 2; continue
        for idx in range(count):
            e7 = data.find(TAG_SEQ_ENTRY, p, list_end)
            if e7 == -1: break
            entry_size = u32(data, e7 + 2)
            if entry_size is None: break
            entry_end = min(list_end, e7 + 6 + entry_size)
            payload   = e7 + 6
            end = payload
            limit = min(entry_end, payload + 64)
            while end < limit and data[end] != 0: end += 1
            name = data[payload:end].decode("ascii", errors="ignore").strip()
            if not name: name = "<unnamed>"
            float_start = min(entry_end, end + 1)
            def rd_f32(off, _fe=entry_end, _fs=float_start):
                fpos = _fs + off
                return f32(data, fpos) if fpos + 4 <= _fe else None
            speed_min  = rd_f32(0x00)
            speed_max  = rd_f32(0x04)
            speed_base = rd_f32(0x08)
            frame_ptr = end_frame = None
            action_frames = []
            q = float_start + 0x40
            while q + 6 <= entry_end:
                tag = data[q:q+2]
                sz  = u32(data, q + 2)
                if sz is None: break
                sub_end = min(entry_end, q + 6 + sz)
                if tag == TAG_CHUNK_END: break
                elif tag == TAG_SEQ_F3 and sz >= 4: frame_ptr = i32(data, q + 6)
                elif tag == TAG_SEQ_F4 and sz >= 4: end_frame = i32(data, q + 6)
                elif tag == TAG_SEQ_F7 and sz >= 0x28:
                    action_frames = [
                        u32(data, q + 6 + j)
                        for j in range(0, 0x28, 4)
                        if u32(data, q + 6 + j) is not None
                    ]
                q = sub_end
            entries.append({
                "index": idx, "offset": e7, "size": entry_size, "name": name,
                "speed_min": speed_min, "speed_max": speed_max, "speed_base": speed_base,
                "frame_ptr": frame_ptr, "end_frame": end_frame,
                "action_frames": action_frames,
            })
            p = e7 + 2
        results.append({"offset": pos, "size": list_size, "count": count, "entries": entries})
        pos = list_end
    return results

def scan_textures(data):
    n = len(data)
    tex_header = data.find(TAG_TEX_HDR, 0, min(50, n))
    if tex_header == -1:
        return None, []
    count_pos = tex_header + 6
    count = u32(data, count_pos)
    if not count or count <= 0 or count >= MAX_TEX:
        return [], []

    textures  = []
    lightmaps = []
    off  = count_pos + 4
    read = 0

    while read < count and off + 6 <= n:
        if data[off:off+2] != TAG_TEX_ENTRY_A:
            break

        off += 2
        off += 4
        name_end = data.find(b"\x00", off)
        if name_end == -1:
            break
        textures.append(data[off:name_end].decode("ascii", errors="ignore").strip())
        off = name_end + 1
        read += 1

        while off + 6 <= n and data[off:off+2] in (TAG_TEX_ENTRY_PAD, TAG_TEX_ENTRY_B):
            if data[off:off+2] == TAG_TEX_ENTRY_PAD:
                off += 10
            else:
                off += 2
                off += 4
                lm_end = data.find(b"\x00", off)
                if lm_end == -1:
                    off = n
                    break
                lightmaps.append(
                    data[off:lm_end].decode("ascii", errors="ignore").strip())
                off = lm_end + 1

    return textures, lightmaps

def find_bounds(data):
    n = len(data)
    i = 0
    while True:
        i = data.find(TAG_BOUNDS_A, i)
        if i == -1 or i + 8 > n: return None
        after = i + 6
        if data[after:after+2] != TAG_BOUNDS_B: i += 1; continue
        payload = after + 2 + 16
        if payload + 24 > n: return None
        Ax, Ay, Az = _S_F3.unpack_from(data, payload)
        Bx, By, Bz = _S_F3.unpack_from(data, payload + 12)
        return (i, (Ax, Ay, Az), (Bx, By, Bz))


_SEP_MAJOR = "═" * 60
_SEP_MINOR = "-" * 60
_SEP_THIN  = "·" * 40

def _fmt_section(title):
    pad   = max(0, 58 - len(title))
    left  = pad // 2; right = pad - left
    return "╔" + "═" * left + " " + title + " " + "═" * right + "╗"

def _fmt_vec3(x, y, z): return "(%.4f, %.4f, %.4f)" % (x, y, z)
def _fmt_vert(idx, x, y, z): return "  V%-4d  %s" % (idx, _fmt_vec3(x, y, z))

def _fmt_face(idx, i0, i1, i2, uv=None):
    base = "  F%-4d  [%d, %d, %d]" % (idx, i0, i1, i2)
    if uv and uv not in [None, (-1, -1, -1), (0, 0, 0)] and not any(v == 0xFFFF for v in uv):
        base += "  →uv[%d, %d, %d]" % uv
    return base

def _fmt_uv(idx, u, v): return "  UV%-4d  (%.6f, %.6f)" % (idx, u, v)

def _fmt_tex(idx, name, src_tag=""):
    tag = "  %-10s" % src_tag if src_tag else ""
    return "  TEX[%d]%s  %s" % (idx, tag, name)

def _fmt_obj_header(label, name, nv, nf, nu):
    tag = wrlod.lod_tag_for_name(name)
    tagstr = ("   <%s>" % tag) if tag else ""
    return (
        "\n%s\n  %-5s  %s%s\n  verts: %-6d   faces: %-6d   uvs: %d\n%s"
    ) % (_SEP_MAJOR, label, name, tagstr, nv, nf, nu, _SEP_MINOR)


class UICustomizeDialog:

    LABELS = {
        "bg_main":       "Main background",
        "bg_toolbar":    "Toolbar background",
        "bg_toolbar2":   "Texture bar background",
        "bg_canvas":     "3D canvas background",
        "bg_text":       "Text area background",
        "bg_button":     "Button background",
        "bg_button_alt": "Alt button background",
        "fg_text":       "Text foreground",
        "fg_label":      "Label foreground",
        "fg_dim":        "Dim foreground",
        "fg_wire":       "Wireframe colour",
        "fg_vert":       "Vertex dot colour",
        "fg_warn":       "Warning colour",
    }

    PRESETS = {
        "Dark (default)": dict(DEFAULT_THEME),
        "Midnight Blue": {
            **DEFAULT_THEME,
            "bg_main": "#0a0f1e", "bg_toolbar": "#0d1428", "bg_toolbar2": "#0a1020",
            "bg_canvas": "#060c18", "bg_text": "#080e1a",
            "bg_button": "#1a2a4a", "bg_button_alt": "#162040",
            "fg_text": "#c8d8f0", "fg_label": "#a8c0e0", "fg_dim": "#4a6080",
            "fg_wire": "#3388cc", "fg_vert": "#ffdd66",
        },
        "Slate": {
            **DEFAULT_THEME,
            "bg_main": "#1a1c20", "bg_toolbar": "#14161a", "bg_toolbar2": "#111316",
            "bg_canvas": "#0e1014", "bg_text": "#0c0e12",
            "bg_button": "#282c34", "bg_button_alt": "#20242c",
            "fg_text": "#dde3ef", "fg_label": "#bdc6d8", "fg_dim": "#505866",
            "fg_wire": "#5588bb", "fg_vert": "#ffcc44",
        },
        "Forest": {
            **DEFAULT_THEME,
            "bg_main": "#0f1a0f", "bg_toolbar": "#0a140a", "bg_toolbar2": "#081208",
            "bg_canvas": "#060e06", "bg_text": "#080c08",
            "bg_button": "#1a2e1a", "bg_button_alt": "#162614",
            "fg_text": "#c8e8c0", "fg_label": "#a8d0a0", "fg_dim": "#3a5a36",
            "fg_wire": "#44aa55", "fg_vert": "#ffee44",
        },
        "High Contrast": {
            **DEFAULT_THEME,
            "bg_main": "#000000", "bg_toolbar": "#0a0a0a", "bg_toolbar2": "#050505",
            "bg_canvas": "#000000", "bg_text": "#000000",
            "bg_button": "#222222", "bg_button_alt": "#1a1a1a",
            "fg_text": "#ffffff", "fg_label": "#ffffff", "fg_dim": "#888888",
            "fg_wire": "#55aaff", "fg_vert": "#ffff00", "fg_warn": "#ff4400",
        },
        "Light": {
            **DEFAULT_THEME,
            "bg_main": "#f0f0f0", "bg_toolbar": "#e0e0e8", "bg_toolbar2": "#d8d8e4",
            "bg_canvas": "#e8e8f0", "bg_text": "#f8f8ff",
            "bg_button": "#ccccdd", "bg_button_alt": "#c0c0d0",
            "fg_text": "#111111", "fg_label": "#222222", "fg_dim": "#666666",
            "fg_wire": "#2244aa", "fg_vert": "#cc8800", "fg_warn": "#cc4400",
        },
    }

    def __init__(self, parent, current_theme, on_apply):
        self.on_apply = on_apply
        self.theme    = dict(current_theme)
        self._swatches = {}

        self.win = tk.Toplevel(parent)
        self.win.title("UI Customization")
        self.win.geometry("560x620")
        self.win.resizable(False, False)
        self.win.configure(bg="#1e1e1e")
        self.win.grab_set()

        self._build()

    def _build(self):
        top = tk.Frame(self.win, bg="#252535")
        top.pack(fill=tk.X, padx=0, pady=0)
        tk.Label(top, text="Preset:", bg="#252535", fg="#aaa",
                 font=("Consolas", 9)).pack(side=tk.LEFT, padx=(8,4), pady=6)
        for name in self.PRESETS:
            tk.Button(top, text=name, command=lambda n=name: self._apply_preset(n),
                      bg="#333345", fg="white", relief=tk.FLAT,
                      font=("Consolas", 8), padx=6).pack(side=tk.LEFT, padx=2, pady=4)

        mid = tk.Frame(self.win, bg="#1e1e1e")
        mid.pack(fill=tk.BOTH, expand=True, padx=12, pady=8)

        tk.Label(mid, text="Colours", bg="#1e1e1e", fg="#8888aa",
                 font=("Consolas", 9, "bold")).grid(row=0, column=0, columnspan=3,
                                                     sticky="w", pady=(0,4))
        row = 1
        col_keys = list(self.LABELS.keys())
        for i, key in enumerate(col_keys):
            r = row + i // 2
            c = (i % 2) * 3
            tk.Label(mid, text=self.LABELS[key], bg="#1e1e1e", fg="#ccc",
                     font=("Consolas", 8), width=22, anchor="w"
                     ).grid(row=r, column=c, sticky="w", pady=1, padx=(0, 4))
            swatch = tk.Label(mid, width=4, relief=tk.FLAT, cursor="hand2",
                              bg=self.theme.get(key, "#888888"))
            swatch.grid(row=r, column=c+1, sticky="w", padx=(0, 16), pady=1)
            swatch.bind("<Button-1>", lambda e, k=key, sw=swatch: self._pick_colour(k, sw))
            self._swatches[key] = swatch

        font_row = row + (len(col_keys) + 1) // 2 + 1
        tk.Label(mid, text="Font", bg="#1e1e1e", fg="#8888aa",
                 font=("Consolas", 9, "bold")).grid(row=font_row, column=0,
                                                     columnspan=3, sticky="w",
                                                     pady=(10, 4))
        tk.Label(mid, text="Family:", bg="#1e1e1e", fg="#ccc",
                 font=("Consolas", 8)).grid(row=font_row+1, column=0, sticky="w")
        self.font_var = tk.StringVar(value=self.theme.get("font_family", "Consolas"))
        fam_entry = tk.Entry(mid, textvariable=self.font_var, width=18,
                             bg="#2a2a3a", fg="white", insertbackground="white",
                             font=("Consolas", 9), relief=tk.FLAT)
        fam_entry.grid(row=font_row+1, column=1, columnspan=2, sticky="w",
                       padx=(4, 0), pady=2)

        tk.Label(mid, text="Text size:", bg="#1e1e1e", fg="#ccc",
                 font=("Consolas", 8)).grid(row=font_row+2, column=0, sticky="w")
        self.font_size_var = tk.IntVar(value=self.theme.get("font_size", 10))
        tk.Spinbox(mid, from_=7, to=20, textvariable=self.font_size_var, width=5,
                   bg="#2a2a3a", fg="white", buttonbackground="#333",
                   font=("Consolas", 9), relief=tk.FLAT
                   ).grid(row=font_row+2, column=1, sticky="w", padx=(4,0), pady=2)

        tk.Label(mid, text="UI size:", bg="#1e1e1e", fg="#ccc",
                 font=("Consolas", 8)).grid(row=font_row+3, column=0, sticky="w")
        self.font_ui_var = tk.IntVar(value=self.theme.get("font_size_ui", 9))
        tk.Spinbox(mid, from_=7, to=16, textvariable=self.font_ui_var, width=5,
                   bg="#2a2a3a", fg="white", buttonbackground="#333",
                   font=("Consolas", 9), relief=tk.FLAT
                   ).grid(row=font_row+3, column=1, sticky="w", padx=(4,0), pady=2)

        btn_row = tk.Frame(self.win, bg="#1a1a2a")
        btn_row.pack(fill=tk.X, side=tk.BOTTOM)
        tk.Button(btn_row, text="Apply", command=self._do_apply,
                  bg="#1f4a2a", fg="white", relief=tk.FLAT, width=12,
                  font=("Consolas", 9)).pack(side=tk.RIGHT, padx=8, pady=8)
        tk.Button(btn_row, text="Reset to Default", command=self._reset_default,
                  bg="#3a2a1a", fg="white", relief=tk.FLAT, width=16,
                  font=("Consolas", 9)).pack(side=tk.RIGHT, padx=4, pady=8)
        tk.Button(btn_row, text="Cancel", command=self.win.destroy,
                  bg="#2a1a1a", fg="white", relief=tk.FLAT, width=10,
                  font=("Consolas", 9)).pack(side=tk.LEFT, padx=8, pady=8)

    def _pick_colour(self, key, swatch):
        current = self.theme.get(key, "#888888")
        result  = colorchooser.askcolor(color=current, title="Pick colour for: " + key,
                                        parent=self.win)
        if result and result[1]:
            self.theme[key] = result[1]
            swatch.config(bg=result[1])

    def _apply_preset(self, name):
        preset = dict(self.PRESETS[name])
        self.theme.update(preset)
        for key, swatch in self._swatches.items():
            swatch.config(bg=self.theme.get(key, "#888888"))
        self.font_var.set(self.theme.get("font_family", "Consolas"))
        self.font_size_var.set(self.theme.get("font_size", 10))
        self.font_ui_var.set(self.theme.get("font_size_ui", 9))

    def _reset_default(self):
        self._apply_preset("Dark (default)")

    def _do_apply(self):
        self.theme["font_family"]  = self.font_var.get().strip() or "Consolas"
        self.theme["font_size"]    = int(self.font_size_var.get())
        self.theme["font_size_ui"] = int(self.font_ui_var.get())
        self.on_apply(self.theme)
        self.win.destroy()


class _OGLViewerThread(threading.Thread):

    WIN_W          = 960
    WIN_H          = 720
    FOV            = 45.0
    NEAR           = 0.001
    FAR            = 500_000.0
    FPS_CAP        = 60
    _DRAG_THRESHOLD = 5

    def __init__(self, obj_data_list, tex_names=None, texture_cache=None,
                 theme=None, title="OpenGL Viewer", start_positions=None,
                 snia_entries=None, use_lightmaps=True, texture_cache_pct=None,
                 f6_blocks=None, show_bones=False):
        super().__init__(daemon=True)
        self._title           = title
        self._fullscreen      = False
        self._obj_list        = list(obj_data_list)
        self._theme           = dict(theme or {})
        self._texture_names   = tex_names or []
        self._texture_cache   = texture_cache or {}
        self._texture_cache_pct = texture_cache_pct or {}
        self._start_positions = list(start_positions) if start_positions else []
        self._cam_pos_flash = None

        self._snia_entries    = list(snia_entries) if snia_entries else []
        self._show_snia_boxes = True
        self._snia_wire_dl    = None
        self._snia_fill_dl    = None
        self._snia_axis_dl    = None
        self._target_arrow_dl = None
        self._fog_dl          = None
        self._show_fog        = True
        
        self._use_lightmaps      = bool(use_lightmaps)
        self._relightmap_request = False

        self._use_bump   = bool(ENABLE_BUMP)
        self._bump_pairs = wrbump.build_bump_pairs(self._texture_names)

        self._yaw    =  30.0
        self._pitch  = -20.0
        self._dist   =   4.0
        self._pan_x  =   0.0
        self._pan_y  =   0.0
        self._center = (0.0, 0.0, 0.0)
        self._scale  =  1.0

        self._mode     = "solid"
        self._culling  = False
        self._lighting = True

        self._fbo             = None
        self._color_tex       = None
        self._depth_rb        = None
        self._pick_data       = {}
        self._selected_object = None
        self._pick_callback   = None

        self._stop_evt    = threading.Event()
        self._update_lock = threading.Lock()
        self._new_data    = None

        self._refit_requested = False

        self.fps_live   = 0.0
        self.tri_count  = 0
        self.vert_count = 0
        
        self._tpl_anim       = None
        self._anim_playing   = False
        self._anim_frame     = 0.0
        self._anim_fps       = 30.0
        self._anim_base_objs = None
        self._anim_dirty     = False
        self._anim_gl        = None
        self._anim_use_fast  = True
        self._anim_range     = None
        self._anim_reverse   = False
        
        self._f6_blocks    = []
        self._show_bones   = False
        self._bone_lines_dl = None
        
        self._class_frame = 0
        self._class_anim_dirty = False
        
        self._item_time = 0.0


    def stop(self):
        self._stop_evt.set()

    def is_running(self):
        return self.is_alive() and not self._stop_evt.is_set()

    def update_objects(self, obj_data_list, tex_names=None, texture_cache=None,
                       start_positions=None, snia_entries=None):
        with self._update_lock:
            self._new_data = (list(obj_data_list), tex_names, texture_cache,
                              start_positions, snia_entries)

    def update_snia_boxes(self, show: bool):
        self._show_snia_boxes = show

    def update_lightmaps(self, flag: bool):
        self._use_lightmaps = bool(flag)
        self._relightmap_request = True

    def update_bump(self, flag: bool):
        self._use_bump = bool(flag)
        self._relightmap_request = True

    def request_refit(self):
        self._refit_requested = True
        
    def set_animation(self, tpl_anim, base_objs):
        with self._update_lock:
            self._tpl_anim = tpl_anim
            self._anim_base_objs = list(base_objs) if base_objs else None
            self._anim_frame = 0.0
            self._anim_dirty = True
            self._anim_gl = None
            self._anim_use_fast = bool(self._anim_base_objs) and not any(
                o.get("item_bob") or o.get("frame_anim")
                for o in self._anim_base_objs)

    def set_anim_playing(self, flag):
        self._anim_playing = bool(flag)

    def set_anim_frame(self, frame):
        self._anim_frame = float(frame)
        self._anim_dirty = True

    def set_anim_fps(self, fps):
        self._anim_fps = max(0.1, float(fps))
        
    def set_anim_range(self, lo, hi):
        if lo is None or hi is None:
            self._anim_range = None
        else:
            self._anim_range = (float(lo), float(max(hi, lo)))
            self._anim_frame = float(hi) if self._anim_reverse else float(lo)
        self._anim_dirty = True    

    def set_anim_reverse(self, flag):
        self._anim_reverse = bool(flag)
        rng = self._anim_range
        if rng is not None:
            lo, hi = rng
            self._anim_frame = hi if self._anim_reverse else lo
        self._anim_dirty = True    

    def _toggle_play_all(self):
        anim = self._tpl_anim
        if anim is not None and getattr(anim, "has_animation", False):
            if self._anim_playing:
                self._anim_playing = False
                self._anim_reverse = False
                self._anim_range = None
                self.set_anim_frame(0.0)
            else:
                self._anim_reverse = False
                self._anim_range = None
                self._anim_frame = 0.0
                self._anim_playing = True
                self._anim_dirty = True
            return True
        return False

    def _anim_tick(self, clock):
        anim = self._tpl_anim
        if anim is None or not anim.has_animation or self._anim_base_objs is None:
            return
        if self._anim_playing:
            dt = clock.get_time() / 1000.0
            rng = self._anim_range
            lo, hi = rng if rng is not None else (0.0, float(anim.frame_count - 1))
            span = max(hi - lo, 1e-6)
            step = dt * self._anim_fps
            if self._anim_reverse:
                step = -step
            self._anim_frame = lo + ((self._anim_frame - lo + step) % span)
            self._anim_dirty = True
        if not self._anim_dirty:
            return
        self._anim_dirty = False

        if self._anim_use_fast and wrglanim is not None:
            if self._anim_gl is None:
                try:
                    self._anim_gl = wrglanim.GLAnimRenderer(
                        anim, self._anim_base_objs)
                except Exception as exc:
                    print("[anim] fast path unavailable (%s); "
                          "falling back to display lists" % exc)
                    self._anim_gl = None
                    self._anim_use_fast = False
            if self._anim_gl is not None:
                try:
                    self._anim_gl.set_frame(self._anim_frame)
                    self.tri_count  = self._anim_gl.tri_count
                    self.vert_count = self._anim_gl.vert_count
                    return
                except Exception as exc:
                    print("[anim] fast path failed (%s); falling back" % exc)
                    self._anim_gl = None
                    self._anim_use_fast = False

        self._class_anim_dirty_keep = True
        self._obj_list = wranim.apply_to_objects(
            anim, self._anim_base_objs, self._anim_frame)
        self._build_all_display_lists()
        self._build_snia_display_lists()
        if any(o.get("item_bob") for o in self._obj_list):
            self._item_time += clock.get_time() / 1000.0
            self._class_anim_dirty = True   

    def set_pick_callback(self, callback):
        self._pick_callback = callback
        
    def set_f6_blocks(self, f6_blocks):
        self._f6_blocks = list(f6_blocks) if f6_blocks else []
        self._build_bone_lines_dl()

    def set_show_bones(self, flag):
        self._show_bones = bool(flag)
        self._build_bone_lines_dl()    
        
    def _build_bone_lines_dl(self):
        from OpenGL.GL import (
            glGenLists, glNewList, glEndList, GL_COMPILE,
            glBegin, glEnd, glVertex3fv, glColor3f,
            GL_LINES, glDeleteLists,
        )

        if self._bone_lines_dl:
            glDeleteLists(self._bone_lines_dl, 1)
            self._bone_lines_dl = None

        if not self._f6_blocks or not self._show_bones:
            return

        id_to_block = {b['id']: b for b in self._f6_blocks if b['id'] is not None}

        world = {}
        def get_world(block):
            if block['id'] in world:
                return world[block['id']]
            if block['parent'] == -1 or block['parent'] is None:
                pos = block['pos']
            else:
                parent_block = id_to_block.get(block['parent'])
                if parent_block is None:
                    pos = block['pos']
                else:
                    pw = get_world(parent_block)
                    pos = (pw[0] + block['pos'][0],
                           pw[1] + block['pos'][1],
                           pw[2] + block['pos'][2])
            world[block['id']] = pos
            return pos

        for b in self._f6_blocks:
            if b['id'] is not None:
                get_world(b)

        pairs = []
        for b in self._f6_blocks:
            if b['parent'] is not None and b['parent'] != -1:
                if b['id'] in world and b['parent'] in world:
                    pairs.append((world[b['parent']], world[b['id']]))

        if not pairs:
            return

        dl = glGenLists(1)
        glNewList(dl, GL_COMPILE)
        glColor3f(1.0, 0.85, 0.0)  
        glBegin(GL_LINES)
        for pa, pb in pairs:
            glVertex3fv(pa)
            glVertex3fv(pb)
        glEnd()
        glEndList()
        self._bone_lines_dl = dl

    @staticmethod
    def _hex_f(col):
        h = col.lstrip("#")
        if len(h) == 3:
            h = h[0]*2 + h[1]*2 + h[2]*2
        return (int(h[0:2], 16)/255.0, int(h[2:4], 16)/255.0, int(h[4:6], 16)/255.0)

    @staticmethod
    def _face_norm(v0, v1, v2):
        ax = v1[0]-v0[0]; ay = v1[1]-v0[1]; az = v1[2]-v0[2]
        bx = v2[0]-v0[0]; by = v2[1]-v0[1]; bz = v2[2]-v0[2]
        nx = ay*bz - az*by; ny = az*bx - ax*bz; nz = ax*by - ay*bx
        m  = math.sqrt(nx*nx + ny*ny + nz*nz)
        return (nx/m, ny/m, nz/m) if m > 1e-9 else (0.0, 0.0, 1.0)

    def _resolve_start_pos(self, idx: int):
        if not self._start_positions:
            return None
        for sp_idx, sp_pos in self._start_positions:
            if sp_idx == idx:
                return sp_pos
        return self._start_positions[0][1]

    def _fit_scene(self):
        all_v = []
        for o in self._obj_list:
            all_v.extend(o.get("verts", []))
        if not all_v:
            self._center, self._scale = (0.0, 0.0, 0.0), 1.0
            return

        xs = [v[0] for v in all_v]
        ys = [v[1] for v in all_v]
        zs = [v[2] for v in all_v]
        span = max(max(xs)-min(xs), max(ys)-min(ys), max(zs)-min(zs), 1e-6)
        self._scale = 2.0 / span

        if OGL_CONFIG.get("CAM_STARTPOS_OGL") and self._start_positions:
            pos = self._resolve_start_pos(OGL_CONFIG.get("CAM_STARTPOS_INDEX", 0))
            if pos is not None:
                self._center = pos
                return

        self._center = (
            (max(xs) + min(xs)) * 0.5,
            (max(ys) + min(ys)) * 0.5,
            (max(zs) + min(zs)) * 0.5,
        )
        
    def _get_cam_world_pos(self):
        yr = math.radians(self._yaw)
        pr = math.radians(self._pitch)
        sy, cy = math.sin(yr), math.cos(yr)
        sp, cp = math.sin(pr), math.cos(pr)

        fx =  sy * cp
        fy = -sp
        fz = -cy * cp

        rx =  cy
        ry =  0.0
        rz =  sy

        ux = -sy * sp
        uy =  cp
        uz =  cy * sp

        sc = max(self._scale, 1e-9)
        cx, cy_c, cz = self._center

        pan_world_x = (self._pan_x * rx + self._pan_y * ux) / sc
        pan_world_y = (self._pan_x * ry + self._pan_y * uy) / sc
        pan_world_z = (self._pan_x * rz + self._pan_y * uz) / sc

        wx = cx - pan_world_x
        wy = cy_c - pan_world_y
        wz = cz - pan_world_z

        return (wx, wy, wz)

    def _zoom_at(self, zoom_factor):
        old_dist = self._dist
        if zoom_factor > 1.0:   
            self._dist = min(self._dist * zoom_factor, 5000.0)
        else:                  
            self._dist = max(0.05, self._dist * zoom_factor)
        delta = (old_dist - self._dist) / max(self._scale, 1e-9)
        if abs(delta) < 1e-12:
            return
            
        yr = math.radians(self._yaw); pr = math.radians(self._pitch)
        fx =  math.sin(yr) * math.cos(pr)
        fy = -math.sin(pr)
        fz = -math.cos(yr) * math.cos(pr)
        cx, cy, cz = self._center
        self._center = (cx + fx * delta, cy + fy * delta, cz + fz * delta)
        
    def _rebase_pivot(self):
        self._center = self._get_cam_world_pos()
        self._pan_x = 0.0
        self._pan_y = 0.0    

    def _build_snia_display_lists(self):
        from OpenGL.GL import (
            glGenLists, glNewList, glEndList, GL_COMPILE,
            glBegin, glEnd, glVertex3fv, glColor4f, glColor3f,
            GL_LINES, GL_QUADS, glDeleteLists,
        )

        for dl in (self._snia_wire_dl, self._snia_fill_dl,
                   getattr(self, "_snia_axis_dl", None),
                   getattr(self, "_target_arrow_dl", None)):
            if dl:
                try: glDeleteLists(dl, 1)
                except Exception: pass
        self._snia_wire_dl = self._snia_fill_dl = self._snia_axis_dl = None
        self._target_arrow_dl = None

        if not self._snia_entries:
            return

        half     = SNIA_BOX_HALF / max(self._scale, 1e-9)
        axis_len = half * 2.4

        dl_fill = glGenLists(1)
        glNewList(dl_fill, GL_COMPILE)
        glBegin(GL_QUADS)
        for entry in self._snia_entries:
            cx, cy, cz = entry["pos"]
            corners = _snia_box_corners_oriented(cx, cy, cz, half, entry.get("rotation"))
            glColor4f(1.0, 0.0, 0.0, 0.18)
            for q in _BOX_QUADS:
                for vi in q:
                    glVertex3fv(corners[vi])
        glEnd(); glEndList()
        self._snia_fill_dl = dl_fill

        dl_wire = glGenLists(1)
        glNewList(dl_wire, GL_COMPILE)
        glBegin(GL_LINES)
        glColor3f(1.0, 0.0, 0.0)
        for entry in self._snia_entries:
            cx, cy, cz = entry["pos"]
            corners = _snia_box_corners_oriented(cx, cy, cz, half, entry.get("rotation"))
            for a, b in _BOX_EDGES:
                glVertex3fv(corners[a]); glVertex3fv(corners[b])
        glEnd(); glEndList()
        self._snia_wire_dl = dl_wire

        dl_axis = glGenLists(1)
        glNewList(dl_axis, GL_COMPILE)
        glBegin(GL_LINES)
        for entry in self._snia_entries:
            rot = entry.get("rotation")
            if rot is None:
                continue
            cx, cy, cz = entry["pos"]
            for (s, e, col) in _snia_axis_gizmo(cx, cy, cz, axis_len, rot):
                glColor3f(*col)
                glVertex3fv(s); glVertex3fv(e)
        glEnd(); glEndList()
        self._snia_axis_dl = dl_axis

        dl_arrow = glGenLists(1)
        glNewList(dl_arrow, GL_COMPILE)
        _pos_idx = {}
        for entry in self._snia_entries:
            for _k in (entry.get("name"), entry.get("instance")):
                if _k:
                    _pos_idx.setdefault(clean_snia_name(_k).strip().lower(), entry["pos"])
        glBegin(GL_LINES)
        for entry in self._snia_entries:
            _tgt, _h = wrclass.parse_trampoline_target(entry.get("scripts"))
            if not _tgt:
                continue
            _gpos = _pos_idx.get(clean_snia_name(_tgt).strip().lower())
            if _gpos is None:
                continue
            _line_pairs, _head_pairs = wrclass.trampoline_arc(
                entry["pos"], _gpos, height=_h)
            glColor3f(1.0, 0.20, 0.80)
            for _a, _b in _line_pairs:
                glVertex3fv(_a); glVertex3fv(_b)
            glColor3f(1.0, 0.55, 0.95)
            for _a, _b in _head_pairs:
                glVertex3fv(_a); glVertex3fv(_b)
        glEnd(); glEndList()
        self._target_arrow_dl = dl_arrow

    def _build_dom_display_lists(self):
        from OpenGL.GL import (
            glGenLists, glNewList, glEndList, GL_COMPILE,
            glBegin, glEnd, glVertex3fv, glColor4f, glColor3f,
            GL_LINES, GL_QUADS, glDeleteLists,
        )

        for dl in (getattr(self, '_dom_wire_dl', None),
                   getattr(self, '_dom_fill_dl', None)):
            if dl:
                try: glDeleteLists(dl, 1)
                except Exception: pass
        self._dom_wire_dl = self._dom_fill_dl = None

        dom_boxes = []
        for o in self._obj_list:
            name = o.get("name", "")
            if not wrplace.is_domain_object(name):
                continue
            verts = o.get("verts", [])
            if not verts:
                continue
            xs = [v[0] for v in verts]
            ys = [v[1] for v in verts]
            zs = [v[2] for v in verts]
            mn = (min(xs), min(ys), min(zs))
            mx = (max(xs), max(ys), max(zs))
            dom_boxes.append((mn, mx, name))

        if not dom_boxes:
            return

        dl_fill = glGenLists(1)
        glNewList(dl_fill, GL_COMPILE)
        glBegin(GL_QUADS)
        for (mn, mx, _) in dom_boxes:
            corners = [
                (mn[0], mn[1], mn[2]), (mx[0], mn[1], mn[2]),
                (mx[0], mx[1], mn[2]), (mn[0], mx[1], mn[2]),
                (mn[0], mn[1], mx[2]), (mx[0], mn[1], mx[2]),
                (mx[0], mx[1], mx[2]), (mn[0], mx[1], mx[2]),
            ]
            glColor4f(0.0, 0.85, 0.85, 0.12)
            for q in _BOX_QUADS:
                for vi in q:
                    glVertex3fv(corners[vi])
        glEnd()
        glEndList()
        self._dom_fill_dl = dl_fill

        dl_wire = glGenLists(1)
        glNewList(dl_wire, GL_COMPILE)
        glBegin(GL_LINES)
        glColor3f(0.0, 0.8, 0.85)
        for (mn, mx, _) in dom_boxes:
            corners = [
                (mn[0], mn[1], mn[2]), (mx[0], mn[1], mn[2]),
                (mx[0], mx[1], mn[2]), (mn[0], mx[1], mn[2]),
                (mn[0], mn[1], mx[2]), (mx[0], mn[1], mx[2]),
                (mx[0], mx[1], mx[2]), (mn[0], mx[1], mx[2]),
            ]
            for a, b in _BOX_EDGES:
                glVertex3fv(corners[a])
                glVertex3fv(corners[b])
        glEnd()
        glEndList()
        self._dom_wire_dl = dl_wire    

    def _build_fog_display_list(self):
        from OpenGL.GL import (
            glGenLists, glNewList, glEndList, GL_COMPILE,
            glBegin, glEnd, glVertex3f, glColor4f, GL_QUADS, glDeleteLists,
        )
        if getattr(self, "_fog_dl", None):
            try: glDeleteLists(self._fog_dl, 1)
            except Exception: pass
        self._fog_dl = None

        fog = _LAST_FOG_PARAMS
        box = None
        for o in self._obj_list:
            nm = (o.get("name") or "").lower()
            fp = o.get("fog_params")
            is_fog_dom = fp is not None or ("fog" in nm and "&dom" in nm)
            if not is_fog_dom:
                continue
            verts = o.get("verts") or []
            if not verts:
                continue
            if fp is not None:
                fog = fp
            xs = [v[0] for v in verts]; ys = [v[1] for v in verts]
            zs = [v[2] for v in verts]
            box = ((min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs)))
            break
        if not fog or not box:
            return

        (mnx, mny, mnz), (mxx, mxy, mxz) = box
        r, g, b = fog.get("color", (1.0, 1.0, 1.0))
        depth = float(fog.get("depth", 5.0)) or 5.0
        far = float(fog.get("farIntensity", 0.75))
        near = float(fog.get("nearIntensity", 0.0))
        base_a = max(far, near, 0.05)

        plane = mxy
        y_lo = min(mny, plane - depth)
        y_hi = plane + depth

        def alpha_at(y):
            if y <= plane:
                return base_a
            return base_a * max(0.0, 1.0 - (y - plane) / depth) ** 1.4

        dl = glGenLists(1)
        glNewList(dl, GL_COMPILE)

        a_lo, a_pl, a_hi = alpha_at(y_lo), base_a, alpha_at(y_hi)
        edges = [((mnx, mnz), (mxx, mnz)), ((mxx, mnz), (mxx, mxz)),
                 ((mxx, mxz), (mnx, mxz)), ((mnx, mxz), (mnx, mnz))]
        glBegin(GL_QUADS)
        for (x0, z0), (x1, z1) in edges:
            for (yb, yt, ab, at_) in ((y_lo, plane, a_lo, a_pl),
                                      (plane, y_hi, a_pl, a_hi)):
                glColor4f(r, g, b, ab); glVertex3f(x0, yb, z0); glVertex3f(x1, yb, z1)
                glColor4f(r, g, b, at_); glVertex3f(x1, yt, z1); glVertex3f(x0, yt, z0)
        glEnd()

        N = 14
        glBegin(GL_QUADS)
        for i in range(N):
            y = y_lo + (y_hi - y_lo) * (i / (N - 1))
            a = alpha_at(y)
            if a <= 0.01:
                continue
            glColor4f(r, g, b, a)
            glVertex3f(mnx, y, mnz); glVertex3f(mxx, y, mnz)
            glVertex3f(mxx, y, mxz); glVertex3f(mnx, y, mxz)
        glEnd()
        glEndList()
        self._fog_dl = dl

    def _draw_snia_labels_ogl(self, surf):
        if not self._snia_entries or not self._show_snia_boxes:
            return
        try:
            from OpenGL.GLU import gluProject
            import pygame
        except ImportError:
            return
        try:
            from OpenGL.GL import glGetDoublev, glGetIntegerv
            GL_MODELVIEW_MATRIX  = 0x0BA6
            GL_PROJECTION_MATRIX = 0x0BA7
            GL_VIEWPORT          = 0x0BA2
            mv  = glGetDoublev(GL_MODELVIEW_MATRIX)
            prj = glGetDoublev(GL_PROJECTION_MATRIX)
            vp  = glGetIntegerv(GL_VIEWPORT)
        except Exception:
            return

        font_size = max(13, self.WIN_H // 45)
        try:
            font = pygame.font.SysFont("consolas", font_size, bold=True)
        except Exception:
            font = pygame.font.Font(None, font_size + 4)

        half = SNIA_BOX_HALF / max(self._scale, 1e-9)

        for entry in self._snia_entries:
            cx, cy, cz = entry["pos"]
            label_world_y = cy + half * 2.5
            try:
                wx, wy, wz = gluProject(cx, label_world_y, cz, mv, prj, vp)
            except Exception:
                continue
            if wz < 0.0 or wz > 1.0:
                continue
            sx = int(wx)
            sy = int(self.WIN_H - wy)

            label = clean_snia_name(entry.get("name", ""))
            if not label:
                label = entry.get("instance", "?")
            if not label:
                continue

            shadow = font.render(label, True, (20, 0, 0))
            text   = font.render(label, True, (255, 100, 100))
            tw, th = text.get_size()
            tx = sx - tw // 2
            ty = sy - th // 2
            surf.blit(shadow, (tx + 1, ty + 1))
            surf.blit(text,   (tx,     ty))

    def _draw_dom_labels_ogl(self, surf):
        try:
            from OpenGL.GLU import gluProject
            import pygame
        except ImportError:
            return
        try:
            from OpenGL.GL import glGetDoublev, glGetIntegerv
            GL_MODELVIEW_MATRIX  = 0x0BA6
            GL_PROJECTION_MATRIX = 0x0BA7
            GL_VIEWPORT          = 0x0BA2
            mv  = glGetDoublev(GL_MODELVIEW_MATRIX)
            prj = glGetDoublev(GL_PROJECTION_MATRIX)
            vp  = glGetIntegerv(GL_VIEWPORT)
        except Exception:
            return

        font_size = max(13, self.WIN_H // 45)
        try:
            font = pygame.font.SysFont("consolas", font_size, bold=True)
        except Exception:
            font = pygame.font.Font(None, font_size + 4)

        for o in self._obj_list:
            name = o.get("name", "")
            if not wrplace.is_domain_object(name):
                continue                        
            if not SHOW_ITEM_OBJECTS and is_item_object(o):
                continue                
            verts = o.get("verts", [])
            _ib = o.get("item_bob")
            if not verts:
                continue
            if _ib is not None:
                dy = wrclass.item_bob_offset(self._item_time, _ib["heightDisp"])
                ang = math.radians(wrclass.item_spin_deg(self._item_time))
                ca, sa = math.cos(ang), math.sin(ang)
                xs = [v[0] for v in verts]; zs = [v[2] for v in verts]
                cx = (min(xs)+max(xs))*0.5; cz = (min(zs)+max(zs))*0.5
                verts = [((v[0]-cx)*ca - (v[2]-cz)*sa + cx,
                          v[1] + dy,
                          (v[0]-cx)*sa + (v[2]-cz)*ca + cz) for v in verts]

            if o.get("billboard_ylock") and ENABLE_SNIA_CLASSES:
                xs = [v[0] for v in verts]; zs = [v[2] for v in verts]
                pcx = (min(xs) + max(xs)) * 0.5
                pcz = (min(zs) + max(zs)) * 0.5
                ang = math.radians(self._yaw)
                ca, sa = math.cos(ang), math.sin(ang)
                verts = [((v[0]-pcx)*ca - (v[2]-pcz)*sa + pcx,
                          v[1],
                          (v[0]-pcx)*sa + (v[2]-pcz)*ca + pcz) for v in verts]                          

            xs = [v[0] for v in verts]
            ys = [v[1] for v in verts]
            zs = [v[2] for v in verts]
            cx = (min(xs) + max(xs)) * 0.5
            cy = max(ys)
            cz = (min(zs) + max(zs)) * 0.5

            try:
                wx, wy, wz = gluProject(cx, cy, cz, mv, prj, vp)
            except Exception:
                continue
            if wz < 0.0 or wz > 1.0:
                continue

            sx = int(wx)
            sy = int(self.WIN_H - wy) - 8

            label = name.replace("&dom_", "").replace("&dom", "")
            if not label:
                continue

            shadow = font.render(label, True, (0, 30, 30))
            text   = font.render(label, True, (0, 230, 230))
            tw, th = text.get_size()
            tx = sx - tw // 2
            ty = sy - th // 2
            surf.blit(shadow, (tx + 1, ty + 1))
            surf.blit(text,   (tx,     ty))


    def _build_all_display_lists(self):
        from OpenGL.GL import (
            glGenLists, glNewList, glEndList, GL_COMPILE,
            glBegin, glEnd, glVertex3fv, glNormal3fv, glTexCoord2fv,
            GL_TRIANGLES, GL_LINES,
            glGenTextures, glBindTexture, glTexImage2D, glTexParameteri,
            glGenerateMipmap,
            GL_TEXTURE_2D, GL_RGBA, GL_UNSIGNED_BYTE,
            GL_TEXTURE_MIN_FILTER, GL_TEXTURE_MAG_FILTER, GL_LINEAR,
            GL_LINEAR_MIPMAP_LINEAR,
            glEnable, glDisable, glColor3f, glColor3ub,
            glDeleteLists, glDeleteTextures,
        )
        from PIL import Image as PILImage
        from collections import defaultdict

        _keep_textures = getattr(self, "_class_anim_dirty_keep", False)
        if not _keep_textures:
            if hasattr(self, '_loaded_textures'):
                for gl_tex in self._loaded_textures.values():
                    if gl_tex:
                        try: glDeleteTextures([gl_tex])
                        except Exception: pass
            if hasattr(self, '_lm_textures'):
                for gl_tex in self._lm_textures.values():
                    if gl_tex:
                        try: glDeleteTextures([gl_tex])
                        except Exception: pass
        if hasattr(self, '_solid_lists'):
            for _, dl in self._solid_lists:
                if dl:
                    try: glDeleteLists(dl, 1)
                    except Exception: pass
            for _, dl in getattr(self, '_lm_solid_lists', []):
                if dl:
                    try: glDeleteLists(dl, 1)
                    except Exception: pass
            for _, _, dl in getattr(self, '_bump_solid_lists', []):
                if dl:
                    try: glDeleteLists(dl, 1)
                    except Exception: pass
        if hasattr(self, '_wire_list') and self._wire_list:
            try: glDeleteLists(self._wire_list, 1)
            except Exception: pass
        if hasattr(self, '_pick_data'):
            for _, dl in self._pick_data.items():
                if dl:
                    try: glDeleteLists(dl, 1)
                    except Exception: pass

        if not _keep_textures:
            self._loaded_textures = {}
            self._lm_textures = {}                  
        self._solid_lists     = []
        self._wire_list       = None
        self._lm_solid_lists = []
        self._bump_solid_lists = []
        self._pick_data       = {}

        all_v, all_f, all_face_uvs, all_uv_points, all_face_tex_ids = [], [], [], [], []
        off_v = off_uv = 0

        lm_face_uvs, lm_uv_points, lm_face_tex_ids = [], [], []
        lm_off_uv = 0
        want_lm_multiply = (self._use_lightmaps and LIGHTMAP_MODE == "multiply")
        show_dom = OGL_CONFIG.get("SHOW_DOM_OBJECTS", True)
        
        for o in self._obj_list:
            if wrplace.is_domain_object(o.get("name", "")):
                continue

            verts      = o.get("verts", [])
            faces      = o.get("faces", [])
            face_uvs   = o.get("face_uvs")  or []
            uv_points  = o.get("uv_points") or []
            global_tid = o.get("global_tex_id")
            
            skip_textureless = OGL_CONFIG.get("SKIP_TEXTURELESS_OBJECTS", False)
            if skip_textureless:
                has_texture = False
                if global_tid is not None and global_tid >= 0:
                    has_texture = True
                if not has_texture:
                    for f in faces:
                        if len(f) > 3 and f[3] is not None and f[3] >= 0:
                            has_texture = True
                            break
                if not has_texture and "split_tex_ids" in o:
                    for tid in o.get("split_tex_ids", set()):
                        if tid is not None and tid >= 0:
                            has_texture = True
                            break
                if not has_texture:
                    continue

            _ib = o.get("item_bob")
            if _ib is not None and ENABLE_SNIA_CLASSES:
                dy  = wrclass.item_bob_offset(self._item_time, _ib["heightDisp"])
                ang = math.radians(wrclass.item_spin_deg(self._item_time))
                ca, sa = math.cos(ang), math.sin(ang)
                xs = [v[0] for v in verts]; zs = [v[2] for v in verts]
                pcx = (min(xs) + max(xs)) * 0.5
                pcz = (min(zs) + max(zs)) * 0.5
                verts = [((v[0]-pcx)*ca - (v[2]-pcz)*sa + pcx,
                          v[1] + dy,
                          (v[0]-pcx)*sa + (v[2]-pcz)*ca + pcz) for v in verts]

            lm_id   = o.get("lightmap_render_id")
            lm_fuv  = o.get("lightmap_face_uvs") or []
            lm_pool = o.get("lightmap_uv_points") or []
            lm_ok   = (self._use_lightmaps and lm_id is not None
                       and bool(lm_fuv) and bool(lm_pool)
                       and not object_disables_lightmap(o))
            replace_lm = lm_ok and LIGHTMAP_MODE == "replace"
            src_uvs = lm_fuv if replace_lm else face_uvs
            src_uvp = lm_pool if replace_lm else uv_points
            
            fa = o.get("frame_anim")
            if fa is not None and ENABLE_SNIA_CLASSES:
                src_uvp = wrclass.apply_frame_uvs(src_uvp, fa, self._class_frame)            

            for fi, f in enumerate(faces):
                all_f.append((f[0]+off_v, f[1]+off_v, f[2]+off_v))
                if replace_lm:
                    tid = lm_id
                else:
                    tid = (f[3] if len(f) > 3 and f[3] is not None and f[3] >= 0
                           else global_tid)
                all_face_tex_ids.append(tid)
                if fi < len(src_uvs) and src_uvs[fi]:
                    fu = src_uvs[fi]
                    if len(fu) == 3 and fu[0] is not None and fu[0] >= 0:
                        all_face_uvs.append((fu[0]+off_uv, fu[1]+off_uv, fu[2]+off_uv))
                    else:
                        all_face_uvs.append(None)
                else:
                    all_face_uvs.append(None)
            all_v.extend(verts)
            all_uv_points.extend(src_uvp)        
            off_v  += len(verts)
            off_uv += len(src_uvp)                   

            if want_lm_multiply and lm_ok:
                base_uv = lm_off_uv
                for fi, f in enumerate(faces):
                    if fi < len(lm_fuv) and lm_fuv[fi]:
                        lu = lm_fuv[fi]
                        if len(lu) == 3 and lu[0] is not None and lu[0] >= 0:
                            lm_face_uvs.append((lu[0]+base_uv, lu[1]+base_uv, lu[2]+base_uv))
                        else:
                            lm_face_uvs.append(None)
                    else:
                        lm_face_uvs.append(None)
                    lm_face_tex_ids.append(lm_id)
                lm_uv_points.extend(lm_pool)
                lm_off_uv += len(lm_pool)
            elif want_lm_multiply:
                for _ in faces:
                    lm_face_uvs.append(None)
                    lm_face_tex_ids.append(None)

        nv  = len(all_v)
        nuv = len(all_uv_points)
        nf  = len(all_f)
        if nv == 0 or nf == 0:
            self.tri_count = self.vert_count = 0
            self._build_snia_display_lists()
            return [], None, 0, 0

        _keep_textures = getattr(self, "_class_anim_dirty_keep", False)
        _bump_pairs = getattr(self, "_bump_pairs", {}) or {}
        _bump_tex_ids = set()
        if self._use_bump and _bump_pairs:
            for _dtid in set(all_face_tex_ids):
                _b = _bump_pairs.get(_dtid)
                if _b is not None:
                    _bump_tex_ids.add(_b)
        for tid in set(all_face_tex_ids) | set(lm_face_tex_ids) | _bump_tex_ids:
            if tid is None or tid in self._loaded_textures:
                continue
            gl_tex = 0
            if 0 <= tid < len(self._texture_names):
                tname = self._texture_names[tid]
                if tname:
                    img = wrtexload.load_texture_image(
                        tname,
                        getattr(self, "_texture_cache", {}),
                        getattr(self, "_texture_cache_pct", {})
                    )
                    if img:
                        try:
                            w, h = img.size
                            gl_tex = glGenTextures(1)
                            glBindTexture(GL_TEXTURE_2D, gl_tex)
                            glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, w, h, 0,
                                         GL_RGBA, GL_UNSIGNED_BYTE, img.tobytes())
                            glGenerateMipmap(GL_TEXTURE_2D)
                            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, 
                                           GL_LINEAR_MIPMAP_LINEAR)
                            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
                            try:
                                from OpenGL.GL import glTexParameterf
                                glTexParameterf(GL_TEXTURE_2D, 0x84FE, 16.0)  # GL_TEXTURE_MAX_ANISOTROPY_EXT
                            except:
                                pass  
                                
                        except Exception:
                            pass
            self._loaded_textures[tid] = gl_tex

        if not _keep_textures:
            self._lm_textures = {}
        if want_lm_multiply and lm_face_tex_ids:
            lut = _lightmap_brightness_lut(LIGHTMAP_BRIGHTNESS)
            for lt in set(lm_face_tex_ids):
                if lt is None:
                    continue
                if lut is None:
                    self._lm_textures[lt] = self._loaded_textures.get(lt, 0)
                    continue
                gl_tex = 0
                if 0 <= lt < len(self._texture_names):
                    tname = self._texture_names[lt]
                    if tname:
                        img = wrtexload.load_texture_image(
                            tname,
                            getattr(self, "_texture_cache", {}),
                            getattr(self, "_texture_cache_pct", {}))
                        if img:
                            try:
                                img = img.convert("RGBA")
                                r, g, b_, a = img.split()
                                r = r.point(lut); g = g.point(lut); b_ = b_.point(lut)
                                from PIL import Image as _PILImg
                                img = _PILImg.merge("RGBA", (r, g, b_, a))
                                w, h = img.size
                                gl_tex = glGenTextures(1)
                                glBindTexture(GL_TEXTURE_2D, gl_tex)
                                glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, w, h, 0,
                                             GL_RGBA, GL_UNSIGNED_BYTE, img.tobytes())
                                glGenerateMipmap(GL_TEXTURE_2D)
                                glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER,
                                                GL_LINEAR_MIPMAP_LINEAR)
                                glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER,
                                                GL_LINEAR)
                            except Exception:
                                gl_tex = self._loaded_textures.get(lt, 0)
                if not gl_tex:
                    gl_tex = self._loaded_textures.get(lt, 0)
                self._lm_textures[lt] = gl_tex

        faces_by_tex = defaultdict(list)
        for fi in range(nf):
            faces_by_tex[all_face_tex_ids[fi] if all_face_tex_ids[fi] is not None else -1].append(fi)

        ntris = 0
        for tex_key, face_indices in faces_by_tex.items():
            tid    = tex_key if tex_key != -1 else None
            gl_tex = self._loaded_textures.get(tid, 0) if tid is not None else 0

            dl = glGenLists(1)
            glNewList(dl, GL_COMPILE)

            if gl_tex:
                glEnable(GL_TEXTURE_2D)
                glBindTexture(GL_TEXTURE_2D, gl_tex)
                glColor3f(1.0, 1.0, 1.0)
            else:
                glDisable(GL_TEXTURE_2D)
                glColor3f(0.72, 0.72, 0.84)

            glBegin(GL_TRIANGLES)
            for fi in face_indices:
                i0, i1, i2 = all_f[fi]
                if i0 >= nv or i1 >= nv or i2 >= nv:
                    continue
                v0, v1, v2 = all_v[i0], all_v[i1], all_v[i2]
                glNormal3fv(self._face_norm(v0, v1, v2))
                if gl_tex and all_face_uvs[fi] is not None:
                    ui = all_face_uvs[fi]
                    if ui[0] < nuv and ui[1] < nuv and ui[2] < nuv:
                        glTexCoord2fv(all_uv_points[ui[0]]); glVertex3fv(v0)
                        glTexCoord2fv(all_uv_points[ui[1]]); glVertex3fv(v1)
                        glTexCoord2fv(all_uv_points[ui[2]]); glVertex3fv(v2)
                        ntris += 1
                        continue
                glVertex3fv(v0); glVertex3fv(v1); glVertex3fv(v2)
                ntris += 1
            glEnd()
            glDisable(GL_TEXTURE_2D)
            glEndList()
            self._solid_lists.append((tid, dl))

        self._lm_solid_lists = []
        if want_lm_multiply and lm_face_tex_ids:
            lm_faces_by_tex = defaultdict(list)
            for fi in range(min(len(all_f), len(lm_face_tex_ids))):
                lt = lm_face_tex_ids[fi]
                if lt is not None:
                    lm_faces_by_tex[lt].append(fi)
            n_lm_uv = len(lm_uv_points)
            for lt, face_indices in lm_faces_by_tex.items():
                gl_tex = self._loaded_textures.get(lt, 0)
                if not gl_tex:
                    continue
                dl = glGenLists(1)
                glNewList(dl, GL_COMPILE)
                glColor3f(1.0, 1.0, 1.0)
                glBegin(GL_TRIANGLES)
                for fi in face_indices:
                    if fi >= len(all_f):
                        continue
                    i0, i1, i2 = all_f[fi]
                    if i0 >= nv or i1 >= nv or i2 >= nv:
                        continue
                    lu = lm_face_uvs[fi] if fi < len(lm_face_uvs) else None
                    if lu is None or not (lu[0] < n_lm_uv and lu[1] < n_lm_uv and lu[2] < n_lm_uv):
                        continue
                    glTexCoord2fv(lm_uv_points[lu[0]]); glVertex3fv(all_v[i0])
                    glTexCoord2fv(lm_uv_points[lu[1]]); glVertex3fv(all_v[i1])
                    glTexCoord2fv(lm_uv_points[lu[2]]); glVertex3fv(all_v[i2])
                glEnd()
                glEndList()
                self._lm_solid_lists.append((lt, dl))
        else:
            self._lm_solid_lists = []

        self._bump_solid_lists = []
        if self._use_bump and _bump_pairs:
            bump_faces_by_pair = defaultdict(list)
            for fi in range(nf):
                dtid = all_face_tex_ids[fi]
                b = _bump_pairs.get(dtid)
                if b is not None and self._loaded_textures.get(b):
                    bump_faces_by_pair[(dtid, b)].append(fi)
            for (dtid, btid), face_indices in bump_faces_by_pair.items():
                dl = glGenLists(1)
                glNewList(dl, GL_COMPILE)
                glColor3f(1.0, 1.0, 1.0)
                glBegin(GL_TRIANGLES)
                for fi in face_indices:
                    i0, i1, i2 = all_f[fi]
                    if i0 >= nv or i1 >= nv or i2 >= nv:
                        continue
                    ui = all_face_uvs[fi]
                    if ui is None or not (ui[0] < nuv and ui[1] < nuv and ui[2] < nuv):
                        continue
                    v0, v1, v2 = all_v[i0], all_v[i1], all_v[i2]
                    glNormal3fv(self._face_norm(v0, v1, v2))
                    glTexCoord2fv(all_uv_points[ui[0]]); glVertex3fv(v0)
                    glTexCoord2fv(all_uv_points[ui[1]]); glVertex3fv(v1)
                    glTexCoord2fv(all_uv_points[ui[2]]); glVertex3fv(v2)
                glEnd()
                glEndList()
                self._bump_solid_lists.append((dtid, btid, dl))

        wl = glGenLists(1)
        glNewList(wl, GL_COMPILE)
        glDisable(GL_TEXTURE_2D)
        glBegin(GL_LINES)
        seen = set()
        for f in all_f:
            i0, i1, i2 = f
            if i0 >= nv or i1 >= nv or i2 >= nv:
                continue
            for a, b in ((i0,i1),(i1,i2),(i2,i0)):
                e = (min(a,b), max(a,b))
                if e not in seen:
                    seen.add(e)
                    glVertex3fv(all_v[a]); glVertex3fv(all_v[b])
        glEnd()
        glEndList()
        self._wire_list = wl

        seen_names = []
        for o in self._obj_list:
            name  = o.get("name", "unnamed")
            verts = o.get("verts", [])
            faces = o.get("faces", [])
            if name in seen_names or not verts or not faces:
                continue
            seen_names.append(name)
            idx = len(seen_names) - 1
            r = idx & 0xFF; g = (idx >> 8) & 0xFF; b = (idx >> 16) & 0xFF
            dl = glGenLists(1)
            glNewList(dl, GL_COMPILE)
            glDisable(GL_TEXTURE_2D)
            glBegin(GL_TRIANGLES)
            glColor3ub(r, g, b)
            for f in faces:
                i0, i1, i2 = f[0], f[1], f[2]
                if i0 < len(verts) and i1 < len(verts) and i2 < len(verts):
                    glVertex3fv(verts[i0]); glVertex3fv(verts[i1]); glVertex3fv(verts[i2])
            glEnd()
            glEndList()
            self._pick_data[name] = dl

        self.tri_count  = ntris
        self.vert_count = nv

        self._build_snia_display_lists()
        if OGL_CONFIG.get("SHOW_DOM_OBJECTS", True):
            self._build_dom_display_lists()
        else:
            self._dom_wire_dl = None
            self._dom_fill_dl = None
        self._build_fog_display_list()

        return self._solid_lists, self._wire_list, ntris, nv

    def _setup_gl(self, bg_hex):
        from OpenGL.GL import (
            glClearColor, glClearDepth, glEnable, glShadeModel, glDepthFunc,
            glColorMaterial, glLightfv,
            GL_DEPTH_TEST, GL_LESS, GL_LIGHTING, GL_LIGHT0,
            GL_NORMALIZE, GL_COLOR_MATERIAL, GL_FRONT_AND_BACK,
            GL_AMBIENT_AND_DIFFUSE, GL_SMOOTH,
            GL_POSITION, GL_DIFFUSE, GL_AMBIENT, GL_SPECULAR,
        )
        r, g, b = self._hex_f(bg_hex)
        glClearColor(r, g, b, 1.0)
        glClearDepth(1.0)
        glEnable(GL_DEPTH_TEST)
        glDepthFunc(GL_LESS)
        glShadeModel(GL_SMOOTH)
        glEnable(GL_LIGHTING)
        glEnable(GL_LIGHT0)
        glLightfv(GL_LIGHT0, GL_POSITION, [0.6,  1.0,  0.8,  0.0])
        glLightfv(GL_LIGHT0, GL_DIFFUSE,  [0.75, 0.75, 0.85, 1.0])
        glLightfv(GL_LIGHT0, GL_AMBIENT,  [0.22, 0.22, 0.26, 1.0])
        glLightfv(GL_LIGHT0, GL_SPECULAR, [0.05, 0.05, 0.08, 1.0])
        glEnable(GL_COLOR_MATERIAL)
        glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE)
        glEnable(GL_NORMALIZE)
        if OGL_CONFIG.get("MULTISAMPLE_SAMPLES", 0) > 0:
            GL_MULTISAMPLE = 0x809D
            try:
                glEnable(GL_MULTISAMPLE)
            except Exception:
                pass

    def _perform_pick(self, pos):
        from OpenGL.GL import (
            glBindFramebuffer, glReadPixels, GL_FRAMEBUFFER, GL_RGBA, GL_UNSIGNED_BYTE,
            glClear, GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT,
            glEnable, glDisable, glIsEnabled,
            GL_LIGHTING, GL_TEXTURE_2D, GL_CULL_FACE,
            glPolygonMode, glGetIntegerv,
            GL_FRONT_AND_BACK, GL_FILL, GL_POLYGON_MODE,
            glCallList,
        )
        if not getattr(self, "_fbo", None) or not self._pick_data:
            return
        was_lighting = glIsEnabled(GL_LIGHTING)
        was_texture  = glIsEnabled(GL_TEXTURE_2D)
        was_cull     = glIsEnabled(GL_CULL_FACE)
        poly_mode    = glGetIntegerv(GL_POLYGON_MODE)

        glBindFramebuffer(GL_FRAMEBUFFER, self._fbo)
        glDisable(GL_LIGHTING); glDisable(GL_TEXTURE_2D); glDisable(GL_CULL_FACE)
        glPolygonMode(GL_FRONT_AND_BACK, GL_FILL)
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        self._apply_camera()
        for _, dl in self._pick_data.items():
            glCallList(dl)

        x, y   = pos
        gl_y   = self.WIN_H - y
        pixel  = glReadPixels(x, gl_y, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE)
        glBindFramebuffer(GL_FRAMEBUFFER, 0)

        if was_lighting: glEnable(GL_LIGHTING)
        if was_texture:  glEnable(GL_TEXTURE_2D)
        if was_cull:     glEnable(GL_CULL_FACE)
        glPolygonMode(GL_FRONT_AND_BACK, int(poly_mode[0]))

        r, g, b, _ = struct.unpack("BBBB", pixel)
        idx = r | (g << 8) | (b << 16)
        if idx < len(self._pick_data):
            name = list(self._pick_data.keys())[idx]
            self._selected_object = name
            if self._pick_callback and callable(self._pick_callback):
                try:
                    self._pick_callback(name)
                except Exception:
                    pass
        else:
            self._selected_object = None

    def _init_fbo(self):
        from OpenGL.GL import (
            glGenFramebuffers, glBindFramebuffer,
            glGenTextures, glBindTexture, glTexImage2D, glTexParameteri,
            GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_DEPTH_ATTACHMENT,
            GL_TEXTURE_2D, GL_RGBA, GL_UNSIGNED_BYTE,
            GL_TEXTURE_MIN_FILTER, GL_TEXTURE_MAG_FILTER, GL_NEAREST,
            glGenRenderbuffers, glBindRenderbuffer, glRenderbufferStorage,
            GL_RENDERBUFFER, GL_DEPTH_COMPONENT24,
            glFramebufferTexture2D, glFramebufferRenderbuffer,
        )
        
        surf = _pygame.display.get_surface()
        if surf:
            w, h = surf.get_width(), surf.get_height()
        else:
            w, h = self.WIN_W, self.WIN_H
        self._color_tex = glGenTextures(1)
        glBindTexture(GL_TEXTURE_2D, self._color_tex)
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, None)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST)
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST)
        self._depth_rb = glGenRenderbuffers(1)
        glBindRenderbuffer(GL_RENDERBUFFER, self._depth_rb)
        glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH_COMPONENT24, w, h)
        self._fbo = glGenFramebuffers(1)
        glBindFramebuffer(GL_FRAMEBUFFER, self._fbo)
        glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, self._color_tex, 0)
        glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_RENDERBUFFER, self._depth_rb)
        glBindFramebuffer(GL_FRAMEBUFFER, 0)

    def _apply_camera(self):
        from OpenGL.GL import (
            glMatrixMode, glLoadIdentity, glTranslatef, glRotatef, glScalef,
            GL_PROJECTION, GL_MODELVIEW,
        )
        from OpenGL.GLU import gluPerspective
        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()
        gluPerspective(
            self.FOV,
            self.WIN_W / max(self.WIN_H, 1),
            OGL_CONFIG.get("NEAR", self.NEAR),
            OGL_CONFIG.get("FAR",  self.FAR),
        )
        glMatrixMode(GL_MODELVIEW)
        glLoadIdentity()
        glTranslatef(self._pan_x, self._pan_y, -self._dist)
        glRotatef(self._pitch, 1.0, 0.0, 0.0)
        glRotatef(self._yaw,   0.0, 1.0, 0.0)
        sc = self._scale
        glScalef(sc, sc, sc)
        cx, cy, cz = self._center
        glTranslatef(-cx, -cy, -cz)

    def run(self):
        try:
            self._run_inner()
        except Exception as exc:
            import traceback, sys
            print(f"[_OGLViewerThread] error: {exc}", file=sys.stderr)
            traceback.print_exc()
        finally:
            self._stop_evt.set()

    def _run_inner(self):
        import pygame
        from pygame.locals import (
            DOUBLEBUF, OPENGL, QUIT, KEYDOWN, FULLSCREEN,
            MOUSEBUTTONDOWN, MOUSEBUTTONUP, MOUSEMOTION,
        )
        from OpenGL.GL import (
            glClear, glEnable, glDisable, glColor3f,
            glCallList, glDeleteLists, glPolygonMode,
            glCullFace, glLineWidth, glBindTexture,
            glPolygonOffset, glAlphaFunc,
            GL_ALPHA_TEST, GL_GREATER, GL_GEQUAL,
            GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT,
            GL_CULL_FACE, GL_BACK, GL_LIGHTING,
            GL_FRONT_AND_BACK, GL_FILL, GL_LINE,
            GL_TEXTURE_2D,
            GL_POLYGON_OFFSET_FILL,
            GL_BLEND, GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA,
            GL_DST_COLOR, GL_ZERO,
            glBlendFunc, glDepthMask, glDepthFunc,
            GL_LEQUAL, GL_LESS,
            GL_TRUE, GL_FALSE,
            glTexEnvi, glTexEnvfv,
            GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_TEXTURE_ENV_COLOR,
            GL_COMBINE, GL_COMBINE_RGB, GL_DOT3_RGB, GL_MODULATE,
            GL_SOURCE0_RGB, GL_SOURCE1_RGB, GL_OPERAND0_RGB, GL_OPERAND1_RGB,
            GL_SRC_COLOR, GL_TEXTURE, GL_CONSTANT,
        )

        import ctypes
        try:
            _gl_lib = ctypes.windll.opengl32
        except AttributeError:
            try:
                _gl_lib = ctypes.CDLL("libGL.so.1")
            except OSError:
                _gl_lib = ctypes.CDLL("libGL.dylib")
        _raw_glGetError = _gl_lib.glGetError
        _raw_glGetError.restype = ctypes.c_uint

        def _drain_gl_errors():
            while _raw_glGetError():
                pass

        pygame.init()
        pygame.font.init()
        
        ms_sam = OGL_CONFIG.get("MULTISAMPLE_SAMPLES", 0)
        ms_buf = OGL_CONFIG.get("MULTISAMPLE_BUFFERS", 1)
        if ms_sam > 0:
            try:
                pygame.display.gl_set_attribute(pygame.GL_MULTISAMPLEBUFFERS, ms_buf)
                pygame.display.gl_set_attribute(pygame.GL_MULTISAMPLESAMPLES, ms_sam)
            except Exception:
                pass

        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 2)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 1)
        pygame.display.gl_set_attribute(
            pygame.GL_CONTEXT_PROFILE_MASK,
            pygame.GL_CONTEXT_PROFILE_COMPATIBILITY,
        )

        info = pygame.display.Info()
        display_w = info.current_w if info.current_w > 100 else self.WIN_W
        display_h = info.current_h if info.current_h > 100 else self.WIN_H

        if getattr(self, '_fullscreen', False):
            surf = pygame.display.set_mode((display_w, display_h), DOUBLEBUF | OPENGL | FULLSCREEN)
        else:
            surf = pygame.display.set_mode((self.WIN_W, self.WIN_H), DOUBLEBUF | OPENGL)

        self.WIN_W = pygame.display.get_surface().get_width()
        self.WIN_H = pygame.display.get_surface().get_height()
        pygame.display.set_caption(self._title)
        pygame.event.pump()
        _drain_gl_errors()

        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        pygame.display.flip()
        pygame.event.pump()
        _drain_gl_errors()

        self._setup_gl(self._theme.get("bg_canvas", "#0d0d12"))
        self._init_fbo()
        self._fit_scene()
        self._build_all_display_lists()

        clock = _pygame.time.Clock()

        lmb_dn        = False
        rmb_dn        = False
        last_pos      = (0, 0)
        last_click_ms = 0
        lmb_drag      = False
        lmb_down_pos  = (0, 0)
        lmb_was_dbl   = False
        _mwheel = getattr(pygame, "MOUSEWHEEL", -1)

        while not self._stop_evt.is_set():
            clock.tick(self.FPS_CAP)
            self.fps_live = clock.get_fps()
            self._anim_tick(clock)

            if self._refit_requested:
                self._refit_requested = False
                self._fit_scene()

            if self._relightmap_request:                
                self._relightmap_request = False
                self._build_all_display_lists()
                
            if getattr(self, "_class_anim_dirty", False):
                self._class_anim_dirty = False
                self._build_all_display_lists()                

            with self._update_lock:
                nd = self._new_data
                if nd is not None:
                    self._new_data = None
            if nd is not None:
                self._obj_list      = nd[0]
                if nd[1] is not None:
                    self._texture_names = nd[1]
                    self._bump_pairs = wrbump.build_bump_pairs(self._texture_names)
                self._texture_cache = nd[2] if nd[2] is not None else self._texture_cache
                if len(nd) > 3 and nd[3] is not None:
                    self._start_positions = nd[3]
                if len(nd) > 4 and nd[4] is not None:
                    self._snia_entries = nd[4]
                self._class_anim_dirty_keep = False
                self._build_all_display_lists()
                self._fit_scene()
                self._anim_gl = None
                self._anim_dirty = True

            _use_sp = OGL_CONFIG.get("CAM_STARTPOS_OGL") and bool(self._start_positions)
            _orbit  = OGL_CONFIG["ORBIT_SPEED"] if _use_sp else 0.5
            _pan    = OGL_CONFIG["PAN_SPEED"]   if _use_sp else 0.003
            _zoom   = OGL_CONFIG["ZOOM_STEP"]   if _use_sp else 1.12

            sp_note   = (f"  SP:{OGL_CONFIG.get('CAM_STARTPOS_INDEX',0)}" if _use_sp else "")
            snia_note = f"  SNIA:{'ON' if self._show_snia_boxes else 'off'}"
            pygame.display.set_caption(
                f"{self._title}  |  FPS {self.fps_live:5.1f}  |  "
                f"Verts {self.vert_count:,}  Tris {self.tri_count:,}  |  "
                f"{self._mode.upper()}{sp_note}{snia_note}  "
                f"Cull:{'ON' if self._culling else 'off'}  "
                f"Light:{'ON' if self._lighting else 'off'}  "
                f"Bump:{'ON' if (self._use_bump and self._bump_pairs) else 'off'}  |  "
                f"W/C/L/B/M/N/1/2/3/R/ESC"
            )

            for ev in pygame.event.get():
                if ev.type == QUIT:
                    self._stop_evt.set(); break

                elif ev.type == KEYDOWN:
                    k = ev.key
                    if   k == pygame.K_ESCAPE: self._stop_evt.set()
                    elif k == pygame.K_w:
                        self._mode = {"solid":"wire","wire":"both","both":"solid"}[self._mode]
                    elif k == pygame.K_c: self._culling  = not self._culling
                    elif k == pygame.K_l: self._lighting = not self._lighting
                    elif k == pygame.K_b: self._show_snia_boxes = not self._show_snia_boxes
                    elif k == pygame.K_m:                          
                        self._use_lightmaps = not self._use_lightmaps
                        self._build_all_display_lists()
                    elif k == pygame.K_n:
                        self._use_bump = not self._use_bump
                        self._build_all_display_lists()
                    elif k == pygame.K_d: 
                        OGL_CONFIG["SHOW_DOM_OBJECTS"] = not OGL_CONFIG.get("SHOW_DOM_OBJECTS", True)
                        if OGL_CONFIG["SHOW_DOM_OBJECTS"]:
                            self._build_dom_display_lists()
                        else:
                            self._dom_fill_dl = None
                            self._dom_wire_dl = None
                    elif k == pygame.K_g:
                        self._show_fog = not getattr(self, "_show_fog", True)
                    elif k == pygame.K_1: self._mode = "solid"
                    elif k == pygame.K_2: self._mode = "wire"
                    elif k == pygame.K_3: self._mode = "both"
                    elif k == pygame.K_r:
                        self._yaw, self._pitch = 30.0, -20.0
                        self._dist = 4.0; self._pan_x = self._pan_y = 0.0
                        self._fit_scene()
                    elif k == pygame.K_f:
                        from pygame.locals import FULLSCREEN
                        from OpenGL.GL import glViewport
                        self._fullscreen = not getattr(self, '_fullscreen', False)
                        flags = DOUBLEBUF | OPENGL

                        if self._fullscreen and getattr(self, "_windowed_size", None) is None:
                            self._windowed_size = (self.WIN_W, self.WIN_H)

                        if self._fullscreen:
                            info = pygame.display.Info()
                            flags |= FULLSCREEN
                            req_w, req_h = info.current_w, info.current_h
                            pygame.display.set_mode((req_w, req_h), flags)
                        else:
                            win_w, win_h = getattr(self, "_windowed_size", (960, 720))
                            pygame.display.set_mode((win_w, win_h), flags)
                            self._windowed_size = None

                        surf = _pygame.display.get_surface()
                        self.WIN_W = surf.get_width()
                        self.WIN_H = surf.get_height()
                        
                        """ 
                        print(f"[FS] surface={self.WIN_W}x{self.WIN_H} "
                              f"desktop={pygame.display.Info().current_w}x{pygame.display.Info().current_h}")
                        """      
                        
                        glViewport(0, 0, self.WIN_W, self.WIN_H)
                        self._setup_gl(self._theme.get("bg_canvas", "#0d0d12"))
                        self._init_fbo()               
                        self._apply_camera()          
                    elif k == pygame.K_p:
                        wp = self._get_cam_world_pos()
                        print(f"[CAM] world pos = ({wp[0]:.2f}, {wp[1]:.2f}, {wp[2]:.2f})  "
                              f"yaw={self._yaw:.1f}  pitch={self._pitch:.1f}  dist={self._dist:.3f}")
                        self._cam_pos_flash = (wp, 180)

                elif ev.type == MOUSEBUTTONDOWN:
                    if ev.button == 1:
                        lmb_dn = True; lmb_drag = False; lmb_was_dbl = False
                        lmb_down_pos = ev.pos
                        t = pygame.time.get_ticks()
                        if t - last_click_ms < 350:
                            self._yaw, self._pitch = 30.0, -20.0
                            self._dist = 4.0; self._pan_x = self._pan_y = 0.0
                            self._fit_scene(); self._selected_object = None
                            lmb_was_dbl = True
                        last_click_ms = t
                    elif ev.button == 2:
                        self._toggle_play_all()
                    elif ev.button == 3: rmb_dn = True
                    elif ev.button == 4: 
                        self._dist = max(0.05, self._dist / _zoom)
                        self._rebase_pivot()
                    elif ev.button == 5:
                        self._dist = min(self._dist * _zoom, 5000.0)
                        self._rebase_pivot()
                    last_pos = ev.pos

                elif ev.type == MOUSEBUTTONUP:
                    if ev.button == 1:
                        if not lmb_drag and not lmb_was_dbl:
                            self._perform_pick(lmb_down_pos)
                        lmb_dn = False; lmb_drag = False
                    if ev.button == 3: rmb_dn = False

                elif ev.type == MOUSEMOTION:
                    dx = ev.pos[0] - last_pos[0]
                    dy = ev.pos[1] - last_pos[1]
                    if lmb_dn:
                        tdx = ev.pos[0] - lmb_down_pos[0]
                        tdy = ev.pos[1] - lmb_down_pos[1]
                        if abs(tdx) > self._DRAG_THRESHOLD or abs(tdy) > self._DRAG_THRESHOLD:
                            lmb_drag = True
                        self._yaw   = (self._yaw + dx * _orbit) % 360
                        self._pitch = max(-89.0, min(89.0, self._pitch + dy * _orbit))
                    elif rmb_dn:
                        self._pan_x += dx * self._dist * _pan
                        self._pan_y -= dy * self._dist * _pan
                    last_pos = ev.pos

                elif _mwheel != -1 and ev.type == _mwheel:
                    if ev.y > 0: self._dist = self._dist / _zoom
                    else:        self._dist = self._dist * _zoom
                    self._rebase_pivot()

            if self._stop_evt.is_set():
                break

            glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
            self._apply_camera()

            if self._culling:
                glEnable(GL_CULL_FACE); glCullFace(GL_BACK)
            else:
                glDisable(GL_CULL_FACE)

            _ag = self._anim_gl
            _fast_anim = bool(_ag is not None and getattr(_ag, "ready", False))
            if _fast_anim:
                if self._mode in ("solid", "both"):
                    _ag.draw_solid(self._loaded_textures, self._lighting,
                                   OGL_CONFIG)
                if self._mode in ("wire", "both"):
                    _wr, _wg, _wb = self._hex_f(
                        self._theme.get("fg_wire", "#4466aa"))
                    _ag.draw_wire((_wr, _wg, _wb))

            if (not _fast_anim) and self._mode in ("solid", "both") and self._solid_lists:
                if self._lighting: glEnable(GL_LIGHTING)
                else:              glDisable(GL_LIGHTING)
                glPolygonMode(GL_FRONT_AND_BACK, GL_FILL)

                if OGL_CONFIG.get("POLYGON_OFFSET_ENABLE"):
                    glEnable(GL_POLYGON_OFFSET_FILL)
                    glPolygonOffset(
                        OGL_CONFIG.get("POLYGON_OFFSET_FACTOR", 1.5),
                        OGL_CONFIG.get("POLYGON_OFFSET_UNITS",  2.0),
                    )

                glEnable(GL_ALPHA_TEST)
                glAlphaFunc(GL_GREATER, 0.96)
                glDisable(GL_BLEND)
                glDepthMask(GL_TRUE)

                for tid, dl in self._solid_lists:
                    if tid is not None and tid in self._loaded_textures and self._loaded_textures[tid]:
                        glEnable(GL_TEXTURE_2D)
                        glBindTexture(GL_TEXTURE_2D, self._loaded_textures[tid])
                    else:
                        glDisable(GL_TEXTURE_2D)
                    glCallList(dl)

                glAlphaFunc(GL_LEQUAL, 0.96)
                glDisable(GL_LIGHTING)
                glColor3f(1.0, 1.0, 1.0)
                glEnable(GL_BLEND)
                glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
                glDepthMask(GL_FALSE)

                for tid, dl in self._solid_lists:
                    if tid is not None and tid in self._loaded_textures and self._loaded_textures[tid]:
                        glEnable(GL_TEXTURE_2D)
                        glBindTexture(GL_TEXTURE_2D, self._loaded_textures[tid])
                    else:
                        glDisable(GL_TEXTURE_2D)
                    glCallList(dl)

                glDepthMask(GL_TRUE)
                glDisable(GL_TEXTURE_2D)
                if self._lighting:
                    glEnable(GL_LIGHTING)

                lm_lists = getattr(self, "_lm_solid_lists", [])
                if lm_lists:
                    glDisable(GL_ALPHA_TEST)        
                    glDisable(GL_LIGHTING)          
                    glEnable(GL_BLEND)
                    glBlendFunc(GL_DST_COLOR, GL_ZERO)  
                    glDepthFunc(GL_LEQUAL)             
                    glColor3f(1.0, 1.0, 1.0)
                    for lt, dl in lm_lists:
                        gl_tex = getattr(self, "_lm_textures", {}).get(lt)\
                                 or self._loaded_textures.get(lt, 0)
                        if gl_tex:
                            glEnable(GL_TEXTURE_2D)
                            glBindTexture(GL_TEXTURE_2D, gl_tex)
                            glCallList(dl)
                    glDisable(GL_BLEND)
                    glDepthFunc(GL_LESS)
                    if self._lighting:
                        glEnable(GL_LIGHTING)

                bump_lists = getattr(self, "_bump_solid_lists", [])
                if self._use_bump and bump_lists:
                    ldir = wrbump.light_direction_object_space(
                        [0.6, 1.0, 0.8])
                    lr, lg, lb, la = wrbump.light_to_dot3_constant(ldir)

                    glDisable(GL_ALPHA_TEST)
                    glDisable(GL_LIGHTING)
                    glEnable(GL_BLEND)
                    glBlendFunc(GL_DST_COLOR, GL_ZERO)
                    glDepthFunc(GL_LEQUAL)
                    glColor3f(1.0, 1.0, 1.0)
                    glEnable(GL_TEXTURE_2D)

                    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_COMBINE)
                    glTexEnvi(GL_TEXTURE_ENV, GL_COMBINE_RGB, GL_DOT3_RGB)
                    glTexEnvi(GL_TEXTURE_ENV, GL_SOURCE0_RGB, GL_TEXTURE)
                    glTexEnvi(GL_TEXTURE_ENV, GL_OPERAND0_RGB, GL_SRC_COLOR)
                    glTexEnvi(GL_TEXTURE_ENV, GL_SOURCE1_RGB, GL_CONSTANT)
                    glTexEnvi(GL_TEXTURE_ENV, GL_OPERAND1_RGB, GL_SRC_COLOR)
                    _s = max(0.0, min(1.0, BUMP_STRENGTH))
                    er = 0.5 + (lr - 0.5) * _s
                    eg = 0.5 + (lg - 0.5) * _s
                    eb = 0.5 + (lb - 0.5) * _s
                    glTexEnvfv(GL_TEXTURE_ENV, GL_TEXTURE_ENV_COLOR, [er, eg, eb, 1.0])

                    for _dtid, btid, dl in bump_lists:
                        gl_tex = self._loaded_textures.get(btid, 0)
                        if gl_tex:
                            glBindTexture(GL_TEXTURE_2D, gl_tex)
                            glCallList(dl)

                    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_MODULATE)
                    glDisable(GL_BLEND)
                    glDisable(GL_TEXTURE_2D)
                    glDepthFunc(GL_LESS)
                    if self._lighting:
                        glEnable(GL_LIGHTING)

                if OGL_CONFIG.get("POLYGON_OFFSET_ENABLE"):
                    glDisable(GL_POLYGON_OFFSET_FILL)

                glDisable(GL_BLEND)
                glDisable(GL_ALPHA_TEST)  

            if (not _fast_anim) and self._mode in ("wire", "both") and self._wire_list:
                glDisable(GL_LIGHTING)
                glDisable(GL_TEXTURE_2D)
                wr, wg, wb = self._hex_f(self._theme.get("fg_wire", "#4466aa"))
                glColor3f(wr, wg, wb)
                glPolygonMode(GL_FRONT_AND_BACK, GL_LINE)
                glLineWidth(1.0)
                glCallList(self._wire_list)

            glPolygonMode(GL_FRONT_AND_BACK, GL_FILL)

            if self._show_snia_boxes and self._snia_entries:
                glDisable(GL_LIGHTING)
                glDisable(GL_TEXTURE_2D)
                glDisable(GL_CULL_FACE)

                if self._snia_fill_dl:
                    glEnable(GL_BLEND)
                    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
                    glDepthMask(GL_FALSE)
                    glCallList(self._snia_fill_dl)
                    glDepthMask(GL_TRUE)
                    glDisable(GL_BLEND)

                if self._snia_wire_dl:
                    glLineWidth(2.0)
                    glCallList(self._snia_wire_dl)
                    glLineWidth(1.0)

                if getattr(self, "_snia_axis_dl", None):     
                    glLineWidth(2.0)
                    glCallList(self._snia_axis_dl)
                    glLineWidth(1.0)

                if getattr(self, "_target_arrow_dl", None):
                    from OpenGL.GL import glDisable as _glDis, glEnable as _glEn, GL_DEPTH_TEST as _GLDT
                    glLineWidth(2.5)
                    _glDis(_GLDT)
                    glCallList(self._target_arrow_dl)
                    _glEn(_GLDT)
                    glLineWidth(1.0)

            if OGL_CONFIG.get("SHOW_DOM_OBJECTS", True):
                if getattr(self, '_dom_fill_dl', None) or getattr(self, '_dom_wire_dl', None):
                    glDisable(GL_LIGHTING)
                    glDisable(GL_TEXTURE_2D)
                    glDisable(GL_CULL_FACE)

                    if self._dom_fill_dl:
                        glEnable(GL_BLEND)
                        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
                        glDepthMask(GL_FALSE)
                        glCallList(self._dom_fill_dl)
                        glDepthMask(GL_TRUE)
                        glDisable(GL_BLEND)

                    if self._dom_wire_dl:
                        glLineWidth(2.0)
                        glCallList(self._dom_wire_dl)
                        glLineWidth(1.0)
            else:
                self._dom_fill_dl = None
                self._dom_wire_dl = None

            if getattr(self, "_show_fog", True) and getattr(self, "_fog_dl", None):
                glDisable(GL_LIGHTING)
                glDisable(GL_TEXTURE_2D)
                glDisable(GL_CULL_FACE)
                glEnable(GL_BLEND)
                glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
                glDepthMask(GL_FALSE)
                glCallList(self._fog_dl)
                glDepthMask(GL_TRUE)
                glDisable(GL_BLEND)

            if getattr(self, '_cam_pos_flash', None):
                wp, frames = self._cam_pos_flash
                if frames > 0:
                    _fnt = pygame.font.SysFont("consolas", 13, bold=True)
                    lines = [
                        f"X  {wp[0]:>10.2f}",
                        f"Y  {wp[1]:>10.2f}",
                        f"Z  {wp[2]:>10.2f}",
                        f"yaw {self._yaw:>7.1f}",
                        f"pit {self._pitch:>7.1f}",
                    ]
                    ds = pygame.display.get_surface()
                    pad = 6
                    line_h = _fnt.get_height() + 2
                    box_w = 160
                    box_h = len(lines) * line_h + pad * 2
                    bx, by = 10, 10
                    panel = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
                    panel.fill((0, 0, 0, 160))
                    ds.blit(panel, (bx, by))
                    for i, line in enumerate(lines):
                        shadow = _fnt.render(line, True, (0, 0, 0))
                        bright = _fnt.render(line, True, (255, 220, 80))
                        y = by + pad + i * line_h
                        ds.blit(shadow, (bx + pad + 1, y + 1))
                        ds.blit(bright, (bx + pad,     y))
                    self._cam_pos_flash = (wp, frames - 1)
                else:
                    self._cam_pos_flash = None       

            label_surf = pygame.Surface((self.WIN_W, self.WIN_H), pygame.SRCALPHA)
            label_surf.fill((0, 0, 0, 0))
            need_labels = False
            if self._show_snia_boxes and self._snia_entries:
                self._draw_snia_labels_ogl(label_surf)
                need_labels = True
            if OGL_CONFIG.get("SHOW_DOM_OBJECTS", True) and getattr(self, '_dom_wire_dl', None):
                self._draw_dom_labels_ogl(label_surf)
                need_labels = True
            if need_labels:
                pygame.display.get_surface().blit(label_surf, (0, 0))

            if self._show_bones and self._bone_lines_dl:
                glDisable(GL_LIGHTING)
                glDisable(GL_TEXTURE_2D)
                glLineWidth(2.0)
                glCallList(self._bone_lines_dl)
                glLineWidth(1.0)    

            pygame.display.flip()   

        for gl_tex in getattr(self, "_loaded_textures", {}).values():
            if gl_tex:
                try:
                    from OpenGL.GL import glDeleteTextures
                    glDeleteTextures([gl_tex])
                except Exception: pass
                
        for gl_tex in getattr(self, "_lm_textures", {}).values():
            if gl_tex:
                try:
                    from OpenGL.GL import glDeleteTextures
                    glDeleteTextures([gl_tex])
                except Exception: pass        
        for _, dl in getattr(self, "_solid_lists", []):
            if dl:
                try:
                    from OpenGL.GL import glDeleteLists
                    glDeleteLists(dl, 1)
                except Exception: pass
        if getattr(self, "_wire_list", None):
            try:
                from OpenGL.GL import glDeleteLists
                glDeleteLists(self._wire_list, 1)
            except Exception: pass
        for _, dl in getattr(self, "_pick_data", {}).items():
            if dl:
                try:
                    from OpenGL.GL import glDeleteLists
                    glDeleteLists(dl, 1)
                except Exception: pass
        for dl in (self._snia_wire_dl, self._snia_fill_dl,
                   getattr(self, "_snia_axis_dl", None),
                   getattr(self, "_target_arrow_dl", None),
                   getattr(self, "_fog_dl", None)):
            if dl:
                try:
                    from OpenGL.GL import glDeleteLists
                    glDeleteLists(dl, 1)
                except Exception: pass
        for dl in (getattr(self, '_dom_wire_dl', None),
                   getattr(self, '_dom_fill_dl', None)):
            if dl:
                try:
                    from OpenGL.GL import glDeleteLists
                    glDeleteLists(dl, 1)
                except Exception: pass       
                
        try:
            from OpenGL.GL import (
                glDeleteFramebuffers, glDeleteTextures, glDeleteRenderbuffers,
            )
            if getattr(self, "_fbo", None):
                glDeleteFramebuffers(1, [self._fbo])
            if getattr(self, "_color_tex", None):
                glDeleteTextures([self._color_tex])
            if getattr(self, "_depth_rb", None):
                glDeleteRenderbuffers(1, [self._depth_rb])
        except Exception: pass
        try:
            pygame.quit()
        except Exception: pass


class ModelViewer3D:
    MAX_TRIS   = 200_000
    MAX_WIRE_E = 60_000
    MAX_SOLID  = 6_000
    MAX_WIRE   = 4_000
    REDRAW_MS  = 16

    BG       = "#0d0d12"
    BG_RGB   = (13, 13, 18)
    WIRE_CLR = "#4466aa"
    WIRE_RGB = (68, 102, 170)
    VERT_CLR = "#ffcc44"
    VERT_RGB = (255, 204, 68)
    WARN_CLR = "#ff8800"

    def __init__(self, master, theme=None):
        self._theme = theme or dict(DEFAULT_THEME)
        self.win = tk.Toplevel(master)
        self.win.title("3-D Model Viewer")
        self.win.geometry("1500x760")
        self._apply_theme_colors()
        self.win.configure(bg=self.BG)

        self.win.protocol("WM_DELETE_WINDOW", self._on_win_close)

        self._yaw    =  30.0
        self._pitch  = -20.0
        self._dist   =   4.0
        self._pan_x  =   0.0
        self._pan_y  =   0.0
        self._center = (0.0, 0.0, 0.0)
        self._scale  =  1.0

        self._drag     = None
        self._drag_btn = None
        self._redraw_id = None

        self._objects   = {}
        self._obj_names = []

        self._tex_img = None
        self._photo   = None

        self.texture_cache = build_texture_cache(
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "textures")
        )
        self.texture_cache_pct = wrtexload.build_pct_cache(
            r"C:\Program Files (x86)\Ubi Soft\Saber Interactive\Will Rock\textures")
        
        self._texture_names = []
        self._texture_cache = self.texture_cache

        self.render_mode  = tk.StringVar(value="solid")
        self.show_verts   = tk.BooleanVar(value=False)
        self.use_light    = tk.BooleanVar(value=True)
        self.use_texture  = tk.BooleanVar(value=True)
        self.tex_hd       = tk.BooleanVar(value=False)
        self.face_cull    = tk.BooleanVar(value=False)
        self.skip_textureless = tk.BooleanVar(value=False)
        self.use_lightmaps = tk.BooleanVar(value=True)
        self.lod_mode     = tk.StringVar(value="all")   
        self.lod_level    = tk.IntVar(value=0)          
        self._lod_chains = {}                        

        self.show_snia_boxes = tk.BooleanVar(value=True)
        self.snia_entries    = []

        self.preset_cfg     = wrpreset.load_preset_config()
        self.preset_active  = tk.StringVar(value=wrpreset.ALL_KEY)
        self._preset_applies = False

        self.lodp_cfg      = wrlodpreset.load_lod_config()
        self._lodp_applies = False
        self.hi_lod        = tk.BooleanVar(value=True)

        self.show_bones = tk.BooleanVar(value=False)
        self.f6_blocks  = []    

        self._loading_presets = False        
        
        self.start_positions = []

        self.renderer_backend = tk.StringVar(value="pil")
        self._ogl_thread = None
        
        self._tpl_anim        = None   
        self._anim_pil_objects = None   
        self._anim_reverse_pil = False
        self.anim_playing     = tk.BooleanVar(value=False)
        self.anim_frame       = tk.DoubleVar(value=0.0)
        self.anim_fps         = tk.DoubleVar(value=30.0)      
        
        self._class_frame = 0
        self._class_anim_running = True
        self.win.after(120, self._tick_class_anim)      

        self._build_ui()

    def _apply_theme_colors(self):
        t = self._theme
        self.BG       = t.get("bg_canvas",  "#0d0d12")
        self.BG_RGB   = self._hex_to_rgb(self.BG)
        self.WIRE_CLR = t.get("fg_wire",    "#4466aa")
        self.WIRE_RGB = self._hex_to_rgb(self.WIRE_CLR)
        self.VERT_CLR = t.get("fg_vert",    "#ffcc44")
        self.VERT_RGB = self._hex_to_rgb(self.VERT_CLR)
        self.WARN_CLR = t.get("fg_warn",    "#ff8800")
        
    def load_tex_image(self, tex_name):
        return wrtexload.load_texture_image(
            tex_name, self.texture_cache,
            getattr(self, "texture_cache_pct", {})
        )    

    @staticmethod
    def _hex_to_rgb(hex_color):
        h = hex_color.lstrip("#")
        if len(h) == 3:
            h = h[0]*2 + h[1]*2 + h[2]*2
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))

    def find_texture(self, tex_name):
        return self.texture_cache.get(tex_name.lower())

    def resolve_tex_name(self, tex_id):
        if not hasattr(self, "_texture_names") or not self._texture_names:
            return None
        if 0 <= tex_id < len(self._texture_names):
            return self._texture_names[tex_id]
        return None

    def apply_theme(self, theme):
        self._theme = theme
        self._apply_theme_colors()
        self.win.configure(bg=self.BG)
        if hasattr(self, "canvas"):
            self.canvas.configure(bg=self.BG)
        self._request_redraw()
        
    def _apply_anim_frame(self, frame):
        if self._ogl_thread and self._ogl_thread.is_alive():
            self._ogl_thread.set_anim_frame(frame)
        else:
            self._anim_pil_objects = wranim.apply_to_objects(
                self._tpl_anim, list(self._objects.values()), frame)
            self._request_redraw()

    def _tick_class_anim(self):
        try:
            if not self.win.winfo_exists():
                return
        except Exception:
            return

        has_fa = ENABLE_SNIA_CLASSES and any(
            o.get("frame_anim") for o in self._objects.values())

        if has_fa:
            self._class_frame = (self._class_frame + 1) % 256
            th = self._ogl_thread
            if th and th.is_alive():
                th._class_frame = self._class_frame
                th._class_anim_dirty = True
            else:
                self._request_redraw()
            self.win.after(120, self._tick_class_anim)
        else:
            self.win.after(1000, self._tick_class_anim)            

    def _prepare_ogl_objects(self):
        result = []
        skip = self.skip_textureless.get()
        visible = self._visible_object_names()
        
        for name in self._obj_names:
            if name not in visible:
                continue
                
            obj = self._objects.get(name)
            if not obj:
                continue
                
            if skip:
                has_texture = False
                if obj.get("global_tex_id") is not None:
                    has_texture = True
                if not has_texture:
                    for f in obj.get("faces", []):
                        if len(f) > 3 and f[3] is not None and f[3] >= 0:
                            has_texture = True
                            break
                if not has_texture and "split_tex_ids" in obj:
                    for tid in obj.get("split_tex_ids", set()):
                        if tid is not None and tid >= 0:
                            has_texture = True
                            break
                if not has_texture:
                    continue  
                    
            result.append({
                "name": name,
                "verts": obj.get("verts", []),
                "faces": obj.get("faces", []),
                "uv_points": obj.get("uv_points") or [],
                "face_uvs": obj.get("face_uvs") or [],
                "global_tex_id": obj.get("global_tex_id"),
                "tex_ids": obj.get("tex_ids", set()),
                "lightmap_render_id": obj.get("lightmap_render_id"),
                "lightmap_face_uvs": obj.get("lightmap_face_uvs") or [],
                "lightmap_uv_points": obj.get("lightmap_uv_points") or [],
                "split_tex_ids": obj.get("split_tex_ids", set()),
                "frame_anim": obj.get("frame_anim"),
                "snia_class": obj.get("snia_class"),
                "actor_name": obj.get("actor_name", ""),
                "actor_class": obj.get("actor_class", ""),
                "item_bob": obj.get("item_bob"),
                "billboard_ylock": obj.get("billboard_ylock"),
            })
        return result

    def _build_ui(self):
        t   = self._theme
        ff  = t.get("font_family",  "Consolas")
        fui = t.get("font_size_ui", 9)
        bg1 = t.get("bg_toolbar",   "#161620")
        bg2 = t.get("bg_toolbar2",  "#111118")
        fg  = t.get("fg_label",     "#cccccc")
        btn = t.get("bg_button_alt","#252535")

        bar = tk.Frame(self.win, bg=bg1)
        bar.pack(fill=tk.X)

        tk.Label(bar, text="Object:", bg=bg1, fg=fg,
                 font=(ff, fui)).pack(side=tk.LEFT, padx=(8,2), pady=5)

        self.obj_var = tk.StringVar()
        self.obj_menu = tk.OptionMenu(bar, self.obj_var, "")
        self.obj_menu.config(bg=btn, fg="white", relief=tk.FLAT,
                             font=(ff, fui), highlightthickness=0)
        self.obj_menu["menu"].config(bg=btn, fg="white")
        self.obj_menu.pack(side=tk.LEFT, padx=(0, 8))
        self.obj_var.trace_add("write", lambda *_: self._on_obj_change())

        tk.Label(bar, text="|", bg=bg1, fg="#333").pack(side=tk.LEFT, padx=2)

        for lbl, val in [("Solid", "solid"), ("Wire", "wire"), ("Both", "both")]:
            tk.Radiobutton(bar, text=lbl, variable=self.render_mode, value=val,
                           command=self._request_redraw,
                           bg=bg1, fg="white", selectcolor="#333",
                           activebackground=bg1, activeforeground="white",
                           font=(ff, fui)).pack(side=tk.LEFT, padx=2)

        tk.Label(bar, text="|", bg=bg1, fg="#333").pack(side=tk.LEFT, padx=2)

        for lbl, var in [("Verts", self.show_verts), ("Lighting", self.use_light)]:
            tk.Checkbutton(bar, text=lbl, variable=var, command=self._request_redraw,
                           bg=bg1, fg="white", selectcolor="#333",
                           activebackground=bg1, activeforeground="white",
                           font=(ff, fui)).pack(side=tk.LEFT, padx=2)

        tk.Label(bar, text="|", bg=bg1, fg="#333").pack(side=tk.LEFT, padx=2)
        tk.Checkbutton(bar, text="Face Cull", variable=self.face_cull,
                       command=self._request_redraw,
                       bg=bg1, fg="#aaddaa", selectcolor="#333",
                       activebackground=bg1, activeforeground="white",
                       font=(ff, fui)).pack(side=tk.LEFT, padx=2)

        tk.Label(bar, text="|", bg=bg1, fg="#333").pack(side=tk.LEFT, padx=2)
        tk.Checkbutton(bar, text="SNIA Boxes", variable=self.show_snia_boxes,
                       command=self._on_snia_toggle,
                       bg=bg1, fg="#ff8888", selectcolor="#333",
                       activebackground=bg1, activeforeground="white",
                       font=(ff, fui)).pack(side=tk.LEFT, padx=2)
        
        tk.Checkbutton(bar, text="Lightmaps", variable=self.use_lightmaps,
                       command=self._on_lightmap_toggle,
                       bg=bg1, fg="#ffdd88", selectcolor="#333",
                       activebackground=bg1, activeforeground="white",
                       font=(ff, fui)).pack(side=tk.LEFT, padx=2)
                       
        tk.Checkbutton(bar, text="No-Tex", variable=self.skip_textureless,
                       command=self._request_redraw,
                       bg=bg1, fg="#ffaa66", selectcolor="#333",
                       activebackground=bg1, activeforeground="white",
                       font=(ff, fui)).pack(side=tk.LEFT, padx=2)               
                       
        tk.Label(bar, text="LOD:", bg=bg1, fg=fg, font=(ff, fui)).pack(side=tk.LEFT, padx=(8,2))
        for lbl, val in [("All","all"), ("Level","manual"), ("Auto","auto")]:
            tk.Radiobutton(bar, text=lbl, variable=self.lod_mode, value=val,
                           command=self._request_redraw,
                           bg=bg1, fg="white", selectcolor="#333",
                           activebackground=bg1, activeforeground="white",
                           font=(ff, fui)).pack(side=tk.LEFT, padx=1)
        tk.Spinbox(bar, from_=0, to=9, width=3, textvariable=self.lod_level,
                   command=self._request_redraw,
                   bg="#2a2a3a", fg="white", font=(ff, fui)
                   ).pack(side=tk.LEFT, padx=2)    

        self.hi_lod_btn = tk.Checkbutton(
            bar, text="Hi-LOD", variable=self.hi_lod,
            command=self._on_hi_lod_toggle,
            bg=bg1, fg="#66ccff", selectcolor="#333",
            activebackground=bg1, activeforeground="white",
            font=(ff, fui), state=tk.DISABLED)
        self.hi_lod_btn.pack(side=tk.LEFT, padx=(4, 2))

        tk.Label(bar, text="Model:", bg=bg1, fg=fg,
                 font=(ff, fui)).pack(side=tk.LEFT, padx=(8, 2))
        self.preset_menu = tk.OptionMenu(bar, self.preset_active, wrpreset.ALL_LABEL)
        self.preset_menu.config(bg=btn, fg="white", relief=tk.FLAT,
                                font=(ff, fui), highlightthickness=0)
        self.preset_menu["menu"].config(bg=btn, fg="white")
        self.preset_menu.pack(side=tk.LEFT, padx=(0, 4))
        self.preset_active.trace_add("write", lambda *_: self._on_preset_change())

        tk.Label(bar, text="|", bg=bg1, fg="#333").pack(side=tk.LEFT, padx=2)
        tk.Label(bar, text="Renderer:", bg=bg1, fg=fg,
                 font=(ff, fui)).pack(side=tk.LEFT, padx=(4, 2))

        for lbl, val, fgc in [("PIL",    "pil", "#aaaaaa"),
                               ("OpenGL", "ogl",
                                "#66ee66" if _OGL_AVAILABLE else "#444444")]:
            rb = tk.Radiobutton(
                bar, text=lbl,
                variable=self.renderer_backend, value=val,
                command=self._on_renderer_change,
                bg=bg1, fg=fgc, selectcolor="#333",
                activebackground=bg1, activeforeground="white",
                font=(ff, fui),
                state=tk.NORMAL if (_OGL_AVAILABLE or val == "pil") else tk.DISABLED,
            )
            rb.pack(side=tk.LEFT, padx=2)

        if not _OGL_AVAILABLE:
            tk.Label(bar, text="(pip install pygame PyOpenGL)",
                     bg=bg1, fg="#555566", font=(ff, fui-1)).pack(side=tk.LEFT, padx=4)

        tk.Label(bar, text="|", bg=bg1, fg="#333").pack(side=tk.LEFT, padx=2)

        for lbl, (y, p) in [("Front", (0, 0)), ("Back", (180, 0)),
                              ("Side",  (90, 0)), ("Top",   (0, -89))]:
            tk.Button(bar, text=lbl,
                      command=lambda yy=y, pp=p: self._set_preset(yy, pp),
                      bg=btn, fg="#aaa", relief=tk.FLAT,
                      font=(ff, fui-1)).pack(side=tk.LEFT, padx=1, pady=4)
                      
        tk.Button(bar, text="Cam Pos", command=self._print_cam_pos,
                  bg=btn, fg="#ffdd88", relief=tk.FLAT,
                  font=(ff, fui)).pack(side=tk.LEFT, padx=(4, 2), pady=4)              

        tk.Button(bar, text="Reset", command=self._reset_view,
                  bg=btn, fg="white", relief=tk.FLAT,
                  font=(ff, fui)).pack(side=tk.LEFT, padx=(4, 2), pady=4)

        tk.Label(bar, text="  StartPos:", bg=bg1, fg=fg, font=(ff, fui)).pack(side=tk.LEFT, padx=(10, 2))

        self.startpos_index = tk.IntVar(value=0)

        tk.Button(bar, text="<", command=self._prev_startpos, bg=btn, fg="white",
                  font=(ff, fui-1)).pack(side=tk.LEFT, padx=1)
        self.lbl_startpos = tk.Label(bar, text="0", bg=bg1, fg="#aaddaa", font=(ff, fui))
        self.lbl_startpos.pack(side=tk.LEFT, padx=4)
        tk.Button(bar, text=">", command=self._next_startpos, bg=btn, fg="white",
                  font=(ff, fui-1)).pack(side=tk.LEFT, padx=1)

        self.lbl_info = tk.Label(bar, text="", bg=bg1, fg="#666",
                                  font=(ff, fui-1))
        self.lbl_info.pack(side=tk.RIGHT, padx=10)

        tbar = tk.Frame(self.win, bg=bg2)
        tbar.pack(fill=tk.X)

        self._anim_bar_anchor = bar
        self._build_anim_bar(self.win)

        if _PIL_AVAILABLE:
            tk.Button(tbar, text="Texture", command=self._load_texture,
                      bg="#1a2a3a", fg="white", relief=tk.FLAT,
                      font=(ff, fui)).pack(side=tk.LEFT, padx=(8, 2), pady=3)
            tk.Button(tbar, text="X", command=self._clear_texture,
                      bg="#3a1a1a", fg="white", relief=tk.FLAT,
                      font=(ff, fui)).pack(side=tk.LEFT, padx=(0, 4), pady=3)
            self.lbl_tex = tk.Label(tbar, text="No texture loaded",
                                    bg=bg2, fg="#555", font=(ff, fui))
            self.lbl_tex.pack(side=tk.LEFT, padx=4)
            tk.Label(tbar, text="|", bg=bg2, fg="#333").pack(side=tk.LEFT, padx=4)
            for lbl, var in [("Texture", self.use_texture), ("HD", self.tex_hd)]:
                tk.Checkbutton(tbar, text=lbl, variable=var,
                               command=self._request_redraw,
                               bg=bg2, fg="white", selectcolor="#333",
                               font=(ff, fui)).pack(side=tk.LEFT, padx=2)
            tk.Label(tbar, text="|", bg=bg2, fg="#333").pack(side=tk.LEFT, padx=4)
            self.lbl_campos = tk.Label(tbar, text="X - Y - Z -",
                                       bg=bg2, fg="#888866", font=(ff, fui))
            self.lbl_campos.pack(side=tk.LEFT, padx=4)
            
            tk.Label(tbar, text="PIL renderer active  OK",
                     bg=bg2, fg="#336633", font=(ff, fui-1)).pack(side=tk.RIGHT, padx=10)
        else:
            tk.Label(tbar,
                     text="Install Pillow for texture support   ->   pip install Pillow",
                     bg=bg2, fg="#664444", font=(ff, fui-1)
                     ).pack(side=tk.LEFT, padx=8, pady=3)

        self.canvas = tk.Canvas(self.win, bg=self.BG, highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)

        hint_bg = t.get("bg_main", "#0a0a10")
        tk.Label(self.win,
                 text="LMB: Orbit   RMB: Pan   Scroll: Zoom   "
                      "Dbl-click: Reset   B key (OGL): Toggle SNIA boxes",
                 bg=hint_bg, fg="#2a2a40", font=(ff, fui-1)
                 ).pack(fill=tk.X, pady=1)

        c = self.canvas
        c.bind("<ButtonPress-1>",   lambda e: self._drag_start(e, 1))
        c.bind("<ButtonPress-3>",   lambda e: self._drag_start(e, 3))
        c.bind("<B1-Motion>",       lambda e: self._drag_move(e, 1))
        c.bind("<B3-Motion>",       lambda e: self._drag_move(e, 3))
        c.bind("<ButtonRelease-1>", self._drag_end)
        c.bind("<ButtonRelease-3>", self._drag_end)
        c.bind("<MouseWheel>",      self._on_scroll)
        c.bind("<Button-4>",        self._on_scroll)
        c.bind("<Button-5>",        self._on_scroll)
        c.bind("<Configure>",       lambda _e: self._request_redraw())
        c.bind("<Double-Button-1>", lambda _e: self._reset_view())
        self.win.bind("<F3>", lambda _e: (self.renderer_backend.set(
            "ogl" if self.renderer_backend.get()=="pil" else "pil"),
            self._on_renderer_change()))
        
    def _refresh_preset_menu(self):
        self._loading_presets = True
        menu = self.preset_menu["menu"]
        menu.delete(0, tk.END)
        if not self._preset_applies:
            menu.add_command(label=wrpreset.ALL_LABEL,
                             command=lambda: self.preset_active.set(wrpreset.ALL_KEY))
            self.preset_active.set(wrpreset.ALL_KEY)
            self.preset_menu.config(state=tk.DISABLED)
            self._loading_presets = False
            return
        self.preset_menu.config(state=tk.NORMAL)
        for key in self.preset_cfg.preset_names():
            lbl = self.preset_cfg.label_for(key)
            menu.add_command(label=lbl, command=lambda k=key: self.preset_active.set(k))
        self.preset_active.set(self.preset_cfg.default_key())
        self._loading_presets = False

    def _on_preset_change(self):
        if getattr(self, "_loading_presets", False):
            return
        if self.obj_var.get() != "__ALL__":
            self.obj_var.set("__ALL__")
            return
        filtered = self._prepare_ogl_objects()
        if self._ogl_thread and self._ogl_thread.is_alive():
            self._ogl_thread.update_objects(
                filtered, self._texture_names,
                self.texture_cache,
                start_positions=getattr(self, "start_positions", []),
                snia_entries=self.snia_entries)
            if getattr(self, "_tpl_anim", None) is not None\
                    and self._tpl_anim.has_animation:
                self._ogl_thread.set_animation(self._tpl_anim, filtered)
        self._request_redraw()

    def _on_hi_lod_toggle(self):
        if self.obj_var.get() != "__ALL__":
            self.obj_var.set("__ALL__")
            return
        filtered = self._prepare_ogl_objects()
        if self._ogl_thread and self._ogl_thread.is_alive():
            self._ogl_thread.update_objects(
                filtered, self._texture_names, self.texture_cache,
                start_positions=getattr(self, "start_positions", []),
                snia_entries=self.snia_entries)
            if getattr(self, "_tpl_anim", None) is not None\
                    and self._tpl_anim.has_animation:
                self._ogl_thread.set_animation(self._tpl_anim, filtered)
        self._request_redraw()

    def _on_snia_toggle(self):
        show = self.show_snia_boxes.get()
        if self._ogl_thread and self._ogl_thread.is_alive():
            self._ogl_thread.update_snia_boxes(show)
        self._request_redraw()

    def _on_lightmap_toggle(self):
        if self._ogl_thread and self._ogl_thread.is_alive():
            self._ogl_thread.update_lightmaps(self.use_lightmaps.get())
        self._request_redraw()

    def _build_anim_bar(self, parent):
        t   = self._theme
        ff  = t.get("font_family",  "Consolas")
        fui = t.get("font_size_ui", 9)
        bg  = t.get("bg_toolbar2",  "#111118")
        fg  = t.get("fg_label",     "#cccccc")
        btn = t.get("bg_button_alt","#252535")

        self.anim_bar = tk.Frame(parent, bg=bg)

        self.btn_play = tk.Button(self.anim_bar, text="\u25B6 Play",
                                  command=self._toggle_anim_play,
                                  bg="#1f4a2a", fg="white", relief=tk.FLAT,
                                  width=8, font=(ff, fui))
        self.btn_play.pack(side=tk.LEFT, padx=(8, 4), pady=3)

        tk.Button(self.anim_bar, text="\u23EE", command=lambda: self._anim_step(-1),
                  bg=btn, fg="white", relief=tk.FLAT, width=3,
                  font=(ff, fui)).pack(side=tk.LEFT, padx=1)
        tk.Button(self.anim_bar, text="\u23ED", command=lambda: self._anim_step(1),
                  bg=btn, fg="white", relief=tk.FLAT, width=3,
                  font=(ff, fui)).pack(side=tk.LEFT, padx=1)
                  
        tk.Label(self.anim_bar, text="Seq", bg=bg, fg=fg,
                 font=(ff, fui)).pack(side=tk.LEFT, padx=(8, 2))
        self.anim_seq = tk.StringVar(value="[ FULL ]")
        self.seq_menu = tk.OptionMenu(self.anim_bar, self.anim_seq, "[ FULL ]")
        self.seq_menu.config(bg=btn, fg="#88cc88", relief=tk.FLAT,
                             font=(ff, fui), highlightthickness=0, width=13)
        self.seq_menu["menu"].config(bg=btn, fg="white")
        self.seq_menu.pack(side=tk.LEFT, padx=(0, 4))
        self.anim_seq.trace_add("write", lambda *_: self._on_seq_change())
        self._seq_ranges = {}          

        self.anim_scale = tk.Scale(self.anim_bar, from_=0, to=1,
                                   orient=tk.HORIZONTAL, variable=self.anim_frame,
                                   showvalue=True, command=self._on_anim_scrub,
                                   length=320, bg=bg, fg=fg, troughcolor="#222",
                                   highlightthickness=0, font=(ff, fui-1))
        self.anim_scale.pack(side=tk.LEFT, padx=8, fill=tk.X, expand=True)

        tk.Label(self.anim_bar, text="FPS", bg=bg, fg=fg,
                 font=(ff, fui)).pack(side=tk.LEFT, padx=(6, 2))
        tk.Spinbox(self.anim_bar, from_=1, to=120, width=4,
                   textvariable=self.anim_fps, command=self._on_anim_fps,
                   bg="#2a2a3a", fg="white", font=(ff, fui)).pack(side=tk.LEFT, padx=2)

        self.lbl_anim = tk.Label(self.anim_bar, text="", bg=bg, fg="#88cc88",
                                 font=(ff, fui))
        self.lbl_anim.pack(side=tk.RIGHT, padx=10)

    def set_animation(self, tpl_anim):
        self._tpl_anim = tpl_anim
        self._anim_pil_objects = None
        self.anim_playing.set(False)
        if hasattr(self, "btn_play"):
            self.btn_play.config(text="\u25B6 Play", bg="#1f4a2a")

        if tpl_anim is not None and tpl_anim.has_animation:
            n = tpl_anim.frame_count
            self.anim_scale.config(to=max(0, n - 1))
            self.anim_frame.set(0.0)
            self.lbl_anim.config(text=f"{n} frames")
            self._seq_ranges = {}
            menu = self.seq_menu["menu"]
            menu.delete(0, tk.END)
            menu.add_command(label="[ FULL ]",
                             command=lambda: self.anim_seq.set("[ FULL ]"))
            for s in (tpl_anim.sequences or []):
                f0, f1 = s["start"], s["end"]
                if f0 == f1:
                    continue
                lo, hi = (f0, f1) if f0 < f1 else (f1, f0)
                reverse = f0 > f1
                dur = s.get("duration_ms") or 0.0
                fps = (hi - lo) / (dur / 1000.0) if dur > 1e-3 else 30.0
                lbl = "%s  (%.0f-%.0f)" % (s["name"], f0, f1)
                self._seq_ranges[lbl] = (lo, hi, fps, reverse)
                menu.add_command(label=lbl,
                                 command=lambda v=lbl: self.anim_seq.set(v))
            self.anim_seq.set("[ FULL ]")
            self.anim_bar.pack(fill=tk.X, after=self._anim_bar_anchor)
            if self._ogl_thread and self._ogl_thread.is_alive():
                self._ogl_thread.set_animation(
                    tpl_anim, self._prepare_ogl_objects())
        else:
            self.anim_bar.pack_forget()
            if self._ogl_thread and self._ogl_thread.is_alive():
                self._ogl_thread.set_animation(None, None)

    def _refresh_anim_bar(self):
        if not hasattr(self, "anim_bar"):
            return
        has = self._tpl_anim is not None and self._tpl_anim.has_animation
        if has:
            n = self._tpl_anim.frame_count
            self.anim_scale.config(to=max(1, n - 1))
            self.lbl_anim.config(text="%d frames  |  %d nodes" % (
                n, len(self._tpl_anim.keys)))
            self.anim_bar.pack(fill=tk.X, after=self._anim_bar_anchor)
        else:
            self.anim_bar.pack_forget()

    def _toggle_anim_play(self):
        if self._tpl_anim is None or not self._tpl_anim.has_animation:
            return
        playing = not self.anim_playing.get()
        self.anim_playing.set(playing)
        self.btn_play.config(text="\u23F8 Pause" if playing else "\u25B6 Play")
        if self._ogl_thread and self._ogl_thread.is_alive():
            self._ogl_thread.set_anim_playing(playing)
            self._anim_pump_ogl()
        elif playing:
            self._anim_pump_pil()

    def _anim_step(self, delta):
        if self._tpl_anim is None or not self._tpl_anim.has_animation:
            return
        self.anim_playing.set(False)
        self.btn_play.config(text="\u25B6 Play")
        if self._ogl_thread and self._ogl_thread.is_alive():
            self._ogl_thread.set_anim_playing(False)
        n = self._tpl_anim.frame_count
        rng = getattr(self, "_anim_range_pil", None)
        lo, hi = rng if rng else (0, self._tpl_anim.frame_count - 1)
        if getattr(self, "_anim_reverse_pil", False):
            delta = -delta
        f = int(round(self.anim_frame.get())) + delta
        if f > hi: f = int(lo)
        if f < lo: f = int(hi)
        self.anim_frame.set(f)
        self._apply_anim_frame(float(f))
        
    def _on_seq_change(self):
        if self._tpl_anim is None or not self._tpl_anim.has_animation:
            return
        sel = self.anim_seq.get()
        rng = self._seq_ranges.get(sel)
        th = self._ogl_thread
        if rng is None:
            n = self._tpl_anim.frame_count
            self._anim_range_pil = None
            self._anim_reverse_pil = False
            self.anim_scale.config(from_=0, to=max(0, n - 1))
            self.anim_frame.set(0.0)
            if th and th.is_alive():
                th.set_anim_range(None, None)
            self._apply_anim_frame(0.0)
            return
        f0, f1, fps, reverse = rng
        self._anim_range_pil = (f0, f1)
        self._anim_reverse_pil = reverse
        self.anim_scale.config(from_=f0, to=f1)
        self.anim_frame.set(f1 if reverse else f0)
        self.anim_fps.set(round(fps, 1))
        if th and th.is_alive():
            th.set_anim_fps(fps)
            th.set_anim_reverse(reverse)
            th.set_anim_range(f0, f1)
        self._apply_anim_frame(f1 if reverse else f0)    

    def _on_anim_scrub(self, _val):
        if self._tpl_anim is None or not self._tpl_anim.has_animation:
            return
        if self.anim_playing.get():
            return  
        self._apply_anim_frame(float(self.anim_frame.get()))

    def _on_anim_fps(self):
        try:
            fps = float(self.anim_fps.get())
        except Exception:
            return
        if self._ogl_thread and self._ogl_thread.is_alive():
            self._ogl_thread.set_anim_fps(fps)

    def _apply_anim_frame(self, frame):
        if self._ogl_thread and self._ogl_thread.is_alive():
            self._ogl_thread.set_anim_frame(frame)
        else:
            self._anim_pil_objects = wranim.apply_to_objects(
                self._tpl_anim, list(self._objects.values()), frame)
            self._request_redraw()
            
    def _anim_objects_for_pil(self):
        if self._anim_pil_objects:
            out = {}
            names = list(self._objects.keys())
            for i, o in enumerate(self._anim_pil_objects):
                key = names[i] if i < len(names) else o.get("name", "obj%d" % i)
                out[key] = o
            return out
        return self._objects        

    def _anim_pump_ogl(self):
        if not self.anim_playing.get():
            return
        th = self._ogl_thread
        if th and th.is_alive():
            try:
                self.anim_scale.set(th._anim_frame)
            except Exception:
                pass
        self.win.after(50, self._anim_pump_ogl)

    def _anim_pump_pil(self):
        if not self.anim_playing.get() or self._tpl_anim is None:
            return
        rng = getattr(self, "_anim_range_pil", None)
        lo, hi = rng if rng else (0.0, float(self._tpl_anim.frame_count - 1))
        span = max(hi - lo, 1e-6)
        step = self.anim_fps.get() / 15.0
        if getattr(self, "_anim_reverse_pil", False):
            step = -step
        f = lo + ((self.anim_frame.get() - lo + step) % span)
        self.anim_frame.set(f)
        self._apply_anim_frame(f)
        self.win.after(66, self._anim_pump_pil)

    def _set_preset(self, yaw, pitch):
        self._yaw, self._pitch = float(yaw), float(pitch)
        self._request_redraw()

    def _reset_view(self):
        self._yaw, self._pitch = 30.0, -20.0
        self._dist = 4.0
        self._pan_x = self._pan_y = 0.0
        self._request_redraw()

    def _drag_start(self, e, btn):
        self._drag, self._drag_btn = (e.x, e.y), btn

    def _drag_move(self, e, btn):
        if self._drag is None:
            return
        dx = e.x - self._drag[0]
        dy = e.y - self._drag[1]
        if btn == 1:
            self._yaw   = (self._yaw   + dx * 0.5) % 360
            self._pitch =  max(-89.0, min(89.0, self._pitch + dy * 0.5))
        elif btn == 3:
            self._pan_x += dx * self._dist * 0.003
            self._pan_y -= dy * self._dist * 0.003
        self._drag = (e.x, e.y)
        self._request_redraw()

    def _drag_end(self, _e):
        self._drag = None

    def _on_scroll(self, e):
        factor = 0.9 if (e.num == 5 or getattr(e, "delta", 0) < 0) else 1.25
        self._dist = max(0.05, min(self._dist / factor, 5000.0))
        self._request_redraw()

    def _request_redraw(self):
        if self._redraw_id is not None:
            try:
                self.win.after_cancel(self._redraw_id)
            except Exception:
                pass
        if self.renderer_backend.get() == "ogl":
            self._redraw_id = self.win.after(
                self.REDRAW_MS, self._show_ogl_placeholder)
        else:
            self._redraw_id = self.win.after(self.REDRAW_MS, self._do_redraw)

    def _do_redraw(self):
        self._redraw_id = None
        self._redraw()

    def _on_win_close(self):
        self._close_ogl_viewer()
        self.win.destroy()

    def _on_renderer_change(self):
        mode = self.renderer_backend.get()
        if mode == "ogl":
            if not _OGL_AVAILABLE:
                messagebox.showwarning(
                    "OpenGL unavailable",
                    "pygame and PyOpenGL are not installed.\n\n"
                    "Install with:\n"
                    "  pip install pygame PyOpenGL PyOpenGL_accelerate",
                    parent=self.win,
                )
                self.renderer_backend.set("pil")
                return
            if not self._objects:
                messagebox.showinfo("OpenGL Viewer",
                                    "Load a file first.",
                                    parent=self.win)
                self.renderer_backend.set("pil")
                return
            if self._ogl_thread is None or not self._ogl_thread.is_alive():
                self._launch_ogl_viewer()
            else:
                self._show_ogl_placeholder()
        else:
            self._close_ogl_viewer()
            self._request_redraw()

    def _launch_ogl_viewer(self):
        if self._ogl_thread is not None:
            old = self._ogl_thread
            self._ogl_thread = None
            old.stop()
            old.join(timeout=2.0)

        ogl_obj_list    = self._prepare_ogl_objects()
        tex_names       = getattr(self, "_texture_names", [])
        start_positions = getattr(self, "start_positions", [])
        snia_entries    = self.snia_entries

        if not ogl_obj_list:
            return
        self._ogl_thread = _OGLViewerThread(
            ogl_obj_list,
            tex_names=tex_names,
            texture_cache=self.texture_cache,
            theme=self._theme,
            title="OpenGL Viewer  (3D Model)",
            start_positions=start_positions,
            snia_entries=snia_entries,           
            use_lightmaps=self.use_lightmaps.get(),   
            texture_cache_pct=getattr(self, "texture_cache_pct", {}),
            f6_blocks=getattr(self, "_f6_blocks", []),          
            show_bones=self.show_bones.get(),                         
                    
        )
        self._ogl_thread._show_snia_boxes = self.show_snia_boxes.get()
        if self._tpl_anim is not None and self._tpl_anim.has_animation:
            self._ogl_thread.set_animation(self._tpl_anim, ogl_obj_list)
            self._ogl_thread.set_anim_fps(self.anim_fps.get())
            self._ogl_thread.set_anim_playing(self.anim_playing.get())
        self._ogl_thread.start()
        self._ogl_alive_check()
        if self.anim_playing.get():
            self._anim_pump_ogl()

    def _close_ogl_viewer(self):
        if self._ogl_thread is not None:
            self._ogl_thread.stop()
            self._ogl_thread = None

    def _ogl_alive_check(self):
        try:
            if not self.win.winfo_exists():
                return
        except Exception:
            return

        if self.renderer_backend.get() != "ogl":
            return

        th = self._ogl_thread
        if th is None or not th.is_alive():
            self._ogl_thread = None
            self.renderer_backend.set("pil")
            self._request_redraw()
            return

        self.lbl_info.config(
            text=(f"OpenGL  |  FPS: {th.fps_live:.0f}  |  "
                  f"Verts: {th.vert_count:,}  Tris: {th.tri_count:,}")
        )

        if hasattr(self, 'lbl_campos'):
            try:
                wp = th._get_cam_world_pos()
                self.lbl_campos.config(
                    text=f"X {wp[0]:.1f}  Y {wp[1]:.1f}  Z {wp[2]:.1f}",
                    fg="#ddcc88")
            except Exception:
                pass

        self.win.after(500, self._ogl_alive_check)

    def _show_ogl_placeholder(self):
        self._redraw_id = None
        self.canvas.delete("all")
        W = self.canvas.winfo_width()  or 800
        H = self.canvas.winfo_height() or 600
        ff = self._theme.get("font_family", "Consolas")

        th = self._ogl_thread
        if th and th.is_alive() and th.fps_live > 0:
            stats = (f"FPS {th.fps_live:.0f}  |  "
                     f"Verts {th.vert_count:,}  |  Tris {th.tri_count:,}")
        else:
            stats = "Starting OpenGL window..."

        rows = [
            ("OpenGL Renderer Active",                    "#55ee55", 14),
            (stats,                                        "#88cc88",  9),
            ("",                                           "",         0),
            ("A separate PyGame/OpenGL window is open.",  "#999999", 10),
            ("",                                           "",         0),
            ("Controls (in the pygame window):",           "#777788",  9),
            ("  LMB: Orbit   RMB: Pan   Scroll: Zoom",    "#556688",  9),
            ("  Dbl-click: Reset   W: cycle mode",         "#556688",  9),
            ("  1 Solid  2 Wire  3 Both  C Cull  L Light  B SNIA boxes  R Reset  ESC Close",
                                                           "#556688",  9),
            ("",                                           "",         0),
            ("Select PIL above to return to the canvas renderer.",
                                                           "#444455",  9),
        ]

        total_h = sum(22 if sz > 0 else 8 for _, _, sz in rows)
        y = (H - total_h) // 2
        for text, color, size in rows:
            if size > 0 and text:
                self.canvas.create_text(W // 2, y, text=text, fill=color,
                                        font=(ff, size), anchor="center")
            y += 22 if size > 0 else 8

    def _prev_startpos(self):
        idx = self.startpos_index.get()
        if idx > 0:
            self.startpos_index.set(idx - 1)
            self._update_startpos()

    def _next_startpos(self):
        idx = self.startpos_index.get()
        if idx < len(self.start_positions) - 1:
            self.startpos_index.set(idx + 1)
            self._update_startpos()

    def _update_startpos(self):
        idx = self.startpos_index.get()
        OGL_CONFIG["CAM_STARTPOS_INDEX"] = idx
        PIL_CONFIG["CAM_STARTPOS_INDEX"] = idx
        self.lbl_startpos.config(text=str(idx))

        if self._ogl_thread and self._ogl_thread.is_alive():
            self._ogl_thread.request_refit()

        if self.start_positions and PIL_CONFIG.get("CAM_STARTPOS_PIL"):
            for sp_idx, sp_pos in self.start_positions:
                if sp_idx == idx:
                    self._center = sp_pos
                    self._yaw = 30.0
                    self._pitch = -20.0
                    self._dist = 4.0
                    self._pan_x = 0.0
                    self._pan_y = 0.0
                    break
        self._request_redraw()

    def load_objects(self, obj_data_list, texture_names=None, snia_entries=None):
        self._objects, self._obj_names = {}, []
        self._texture_names = texture_names or []
        fname = getattr(self, "_current_filename", "")
        self._preset_applies = self.preset_cfg.applies_to(fname)
        if hasattr(self, "_refresh_preset_menu"):
            self._refresh_preset_menu()
        self._lodp_applies = self.lodp_cfg.applies_to(fname)
        if hasattr(self, "hi_lod_btn"):
            self.hi_lod_btn.config(
                state=tk.NORMAL if self._lodp_applies else tk.DISABLED)
            if self._lodp_applies:
                self.hi_lod.set(self.lodp_cfg.default_level != "low")
        if snia_entries is not None:
            self.snia_entries = list(snia_entries)
        valid = []
        for d in obj_data_list:
            if d.get("verts") and d.get("faces"):
                base = d.get("name", "unnamed") or "unnamed"
                key  = base
                dup  = 2
                while key in self._objects:
                    key = "%s #%d" % (base, dup)
                    dup += 1
                self._objects[key] = d
                self._obj_names.append(key)
                valid.append(key)

        menu = self.obj_menu["menu"]
        menu.delete(0, tk.END)
        menu.add_command(
            label="[ All Objects ]",
            command=lambda: self.obj_var.set("__ALL__"),
        )
        for n in valid:
            menu.add_command(label=n, command=lambda v=n: self.obj_var.set(v))

        if valid:
            self.obj_var.set("__ALL__" if self._preset_applies else valid[0])
        else:
            self.obj_var.set("")
            self._show_msg("No objects with geometry found.")

        if self._ogl_thread is not None and self._ogl_thread.is_alive():
            obj_list = self._prepare_ogl_objects()
            self._ogl_thread.update_objects(
                obj_list,
                self._texture_names,
                self.texture_cache,
                start_positions=getattr(self, "start_positions", []),
                snia_entries=self.snia_entries,
            )

    def _on_obj_change(self):
        name = self.obj_var.get()

        if name == "__ALL__":
            self._fit_all_objects()
            if hasattr(self, "lbl_tex"):
                self._clear_texture()
            self._request_redraw()
            if self._ogl_thread and self._ogl_thread.is_alive():
                pass 
            return

        if name and name in self._objects:
            verts = self._objects[name].get("verts", [])
            if verts:
                xs = [v[0] for v in verts]
                ys = [v[1] for v in verts]
                zs = [v[2] for v in verts]
                cx = (max(xs) + min(xs)) * 0.5
                cy = (max(ys) + min(ys)) * 0.5
                cz = (max(zs) + min(zs)) * 0.5
                span = max(max(xs)-min(xs), max(ys)-min(ys), max(zs)-min(zs), 1e-6)
                self._center = (cx, cy, cz)
                self._scale  = 2.0 / span
                self._dist   = 3.5
            self._pan_x = self._pan_y = 0.0

        self._request_redraw()

    def _fit_all_objects(self):
        if (PIL_CONFIG.get("CAM_STARTPOS_PIL") and 
            self.start_positions):
            idx = PIL_CONFIG.get("CAM_STARTPOS_INDEX", 0)
            for sp_idx, sp_pos in self.start_positions:
                if sp_idx == idx:
                    self._center = sp_pos
                    self._dist = 4.0 
                    self._pan_x = self._pan_y = 0.0
                    return
        
        verts = []
        for obj in self._objects.values():
            verts.extend(obj.get("verts", []))
        if not verts:
            return
        xs = [v[0] for v in verts]
        ys = [v[1] for v in verts]
        zs = [v[2] for v in verts]
        cx = (max(xs) + min(xs)) * 0.5
        cy = (max(ys) + min(ys)) * 0.5
        cz = (max(zs) + min(zs)) * 0.5
        span = max(max(xs)-min(xs), max(ys)-min(ys), max(zs)-min(zs), 1e-6)
        self._center = (cx, cy, cz)
        self._scale  = 2.0 / span
        self._dist   = 4.0
        self._pan_x  = self._pan_y = 0.0
        
    def _visible_object_names(self):
        names = set(self._obj_names)

        if self._preset_applies:
            active = self.preset_active.get()
            if active not in self.preset_cfg.preset_names():
                active = next((k for k in self.preset_cfg.preset_names()
                               if self.preset_cfg.label_for(k) == active), wrpreset.ALL_KEY)
            if active and active != wrpreset.ALL_KEY:
                tex = getattr(self, "_texture_names", []) or []
                names = {n for n in names
                         if self.preset_cfg.visible(self._objects[n], tex, active)}

        if self._lodp_applies and self.hi_lod.get():
            chains = self.lodp_cfg.build_chains(names)
            if chains:
                names = self.lodp_cfg.visible_names(
                    names, "high", chains=chains)

        mode = self.lod_mode.get()
        if mode == "all" or not self._lod_chains:
            return names

        world_dist = self._dist / max(self._scale, 1e-9)

        for ch in self._lod_chains.values():
            order = ch["by_verts"]
            if not order:
                continue
            n = len(order)
            if mode == "auto":
                verts = order[0]["obj"].get("verts", [])
                if verts:
                    xs=[v[0] for v in verts]; ys=[v[1] for v in verts]; zs=[v[2] for v in verts]
                    diag = max(max(xs)-min(xs), max(ys)-min(ys), max(zs)-min(zs), 1e-3)
                else:
                    diag = 1.0
                idx = wrlod.lod_pick_by_distance(
                    n, world_dist, max_dist=diag * 12.0, gamma=1.5,
                    max_lod_bias=0)
            else:
                idx = min(self.lod_level.get(), n - 1)
            keep = order[idx]["obj"].get("name")
            for m in order:
                nm = m["obj"].get("name")
                if nm != keep:
                    names.discard(nm)
        return names

    def _load_texture(self):
        path = filedialog.askopenfilename(
            title="Load texture image",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp *.tga *.tiff"),
                       ("All files", "*.*")])
        if not path:
            return
        try:
            self._tex_img = Image.open(path).convert("RGB")
            self.lbl_tex.config(text=os.path.basename(path), fg="#aaddaa")
            self._request_redraw()
        except Exception as e:
            messagebox.showerror("Load texture failed", str(e))

    def _clear_texture(self):
        self._tex_img = None
        self._photo   = None
        if hasattr(self, "lbl_tex"):
            self.lbl_tex.config(text="No texture loaded", fg="#555")
        self._request_redraw()

    def _show_msg(self, msg):
        self.canvas.delete("all")
        w = self.canvas.winfo_width()  or 400
        h = self.canvas.winfo_height() or 400
        self.canvas.create_text(w//2, h//2, text=msg,
                                fill="#444", font=("Consolas", 11))

    def _rotation_matrix(self):
        yr = math.radians(self._yaw)
        pr = math.radians(self._pitch)
        sy, cy = math.sin(yr), math.cos(yr)
        sp, cp = math.sin(pr), math.cos(pr)
        return (
            ( cy,     0,   sy     ),
            ( sy*sp,  cp, -cy*sp  ),
            (-sy*cp,  sp,  cy*cp  ),
        )
    
    def _print_cam_pos(self):
        if self._ogl_thread and self._ogl_thread.is_alive():
            wp = self._ogl_thread._get_cam_world_pos()
            print(f"[CAM OGL] world pos = ({wp[0]:.2f}, {wp[1]:.2f}, {wp[2]:.2f})")
            self._ogl_thread._cam_pos_flash = (wp, 180)
        else:
            cx, cy, cz = self._center
            sc = max(self._scale, 1e-9)
            yr = math.radians(self._yaw);  pr = math.radians(self._pitch)
            sy, cy_s = math.sin(yr), math.cos(yr)
            sp, cp   = math.sin(pr), math.cos(pr)
            rx =  cy_s; ry = 0.0;    rz =  sy
            ux = -sy*sp; uy = cp;    uz =  cy_s*sp
            px = (self._pan_x * rx + self._pan_y * ux) / sc
            py = (self._pan_x * ry + self._pan_y * uy) / sc
            pz = (self._pan_x * rz + self._pan_y * uz) / sc
            wp = (cx - px, cy - py, cz - pz)
            print(f"[CAM PIL] world pos = ({wp[0]:.2f}, {wp[1]:.2f}, {wp[2]:.2f})")

        if hasattr(self, 'lbl_campos'):
            self.lbl_campos.config(
                text=f"X {wp[0]:.1f}  Y {wp[1]:.1f}  Z {wp[2]:.1f}",
                fg="#ddcc88")

    @staticmethod
    def _rotate(M, x, y, z):
        return (
            M[0][0]*x + M[0][1]*y + M[0][2]*z,
            M[1][0]*x + M[1][1]*y + M[1][2]*z,
            M[2][0]*x + M[2][1]*y + M[2][2]*z,
        )

    def _transform_all(self, verts, W, H):
        cx, cy, cz = self._center
        sc  = self._scale
        px  = self._pan_x
        py  = self._pan_y
        d   = self._dist
        M   = self._rotation_matrix()

        fov_f  = 1.0 / math.tan(math.radians(30.0))
        aspect = W / H if H else 1.0
        hw, hh = W * 0.5, H * 0.5

        if _NP and len(verts) > 300:
            pts = _np.array(verts, dtype=_np.float32)
            pts[:, 0] = (pts[:, 0] - cx) * sc + px
            pts[:, 1] = (pts[:, 1] - cy) * sc + py
            pts[:, 2] = (pts[:, 2] - cz) * sc
            Mnp  = _np.array(M, dtype=_np.float32)
            cam  = (Mnp @ pts.T).T
            cam[:, 2] += d
            valid    = cam[:, 2] > 0.01
            out_2d   = [None] * len(verts)
            out_cam  = cam.tolist()
            vi = _np.where(valid)[0]
            zc = cam[vi, 2]
            xs = (fov_f * cam[vi, 0] / (aspect * zc)) * hw + hw
            ys = -(fov_f * cam[vi, 1] / zc) * hh + hh
            for k, i in enumerate(vi):
                out_2d[i] = (float(xs[k]), float(ys[k]))
            return out_2d, out_cam
        else:
            out_2d  = []
            out_cam = []
            for (vx, vy, vz) in verts:
                lx = (vx - cx) * sc + px
                ly = (vy - cy) * sc + py
                lz = (vz - cz) * sc
                rx, ry, rz = self._rotate(M, lx, ly, lz)
                rz += d
                out_cam.append((rx, ry, rz))
                if rz > 0.01:
                    out_2d.append(
                        ((fov_f * rx / (aspect * rz)) * hw + hw,
                         -(fov_f * ry / rz) * hh + hh)
                    )
                else:
                    out_2d.append(None)
            return out_2d, out_cam

    def _project_point(self, wx, wy, wz, W, H):
        cx, cy, cz = self._center
        sc  = self._scale
        d   = self._dist
        M   = self._rotation_matrix()
        fov_f  = 1.0 / math.tan(math.radians(30.0))
        aspect = W / H if H else 1.0
        lx = (wx - cx) * sc + self._pan_x
        ly = (wy - cy) * sc + self._pan_y
        lz = (wz - cz) * sc
        rx, ry, rz = self._rotate(M, lx, ly, lz)
        rz += d
        if rz <= 0.01:
            return None
        sx = (fov_f * rx / (aspect * rz)) * (W * 0.5) + W * 0.5
        sy = -(fov_f * ry / rz) * (H * 0.5) + H * 0.5
        return (sx, sy)

    @staticmethod
    def _shade_factor(v0c, v1c, v2c, use_light):
        if not use_light:
            return 0.533
        ax = v1c[0]-v0c[0]; ay = v1c[1]-v0c[1]; az = v1c[2]-v0c[2]
        bx = v2c[0]-v0c[0]; by = v2c[1]-v0c[1]; bz = v2c[2]-v0c[2]
        nx = ay*bz - az*by; ny = az*bx - ax*bz; nz = ax*by - ay*bx
        m  = math.sqrt(nx*nx + ny*ny + nz*nz)
        if m < 1e-9:
            return 0.4
        nx /= m; ny /= m; nz /= m
        key  = max(0.0,  nx*0.5 + ny*0.8 + nz*0.3)
        fill = max(0.0, -nx*0.2 - ny*0.4 - nz*0.1)
        return min(1.0, 0.20 + 0.65*key + 0.15*fill)

    @staticmethod
    def _factor_to_rgb(b):
        return (int(b * 185), int(b * 185), int(min(255.0, b * 215)))

    @staticmethod
    def _shade(v0c, v1c, v2c, use_light):
        if not use_light:
            return "#8888aa"
        ax = v1c[0]-v0c[0]; ay = v1c[1]-v0c[1]; az = v1c[2]-v0c[2]
        bx = v2c[0]-v0c[0]; by = v2c[1]-v0c[1]; bz = v2c[2]-v0c[2]
        nx = ay*bz - az*by; ny = az*bx - ax*bz; nz = ax*by - ay*bx
        m  = math.sqrt(nx*nx + ny*ny + nz*nz)
        if m < 1e-9:
            return "#6666aa"
        nx /= m; ny /= m; nz /= m
        key  = max(0.0,  nx*0.5 + ny*0.8 + nz*0.3)
        fill = max(0.0, -nx*0.2 - ny*0.4 - nz*0.1)
        b    = min(1.0, 0.20 + 0.65*key + 0.15*fill)
        r = int(b * 185); g = int(b * 185); bl = int(min(255, b * 215))
        return "#%02x%02x%02x" % (r, g, bl)

    def _pil_affine_tri(self, img, p0, p1, p2, uv0, uv1, uv2, shade):
        tw, th = self._tex_img.size
        xs = (p0[0], p1[0], p2[0]); ys = (p0[1], p1[1], p2[1])
        bx0 = max(0,          int(min(xs)))
        by0 = max(0,          int(min(ys)))
        bx1 = min(img.width,  int(max(xs)) + 1)
        by1 = min(img.height, int(max(ys)) + 1)
        bw = bx1 - bx0; bh = by1 - by0
        if bw <= 0 or bh <= 0:
            return
        x0, y0 = p0; x1, y1 = p1; x2, y2 = p2
        det = x0*(y1-y2) - y0*(x1-x2) + (x1*y2 - x2*y1)
        if abs(det) < 0.1:
            return
        inv = 1.0 / det
        
        u_min = min(uv0[0], uv1[0], uv2[0]); u_max = max(uv0[0], uv1[0], uv2[0])
        v_min = min(uv0[1], uv1[1], uv2[1]); v_max = max(uv0[1], uv1[1], uv2[1])

        tu0 = int(math.floor(u_min)); tu1 = int(math.ceil(u_max))
        tv0 = int(math.floor(v_min)); tv1 = int(math.ceil(v_max))
        rep_u = max(1, tu1 - tu0)
        rep_v = max(1, tv1 - tv0)

        origin_u = tu0 * tw   
        origin_v = tv0 * th

        if rep_u > 1 or rep_v > 1:
            MAX_TILES = 64                      
            rep_u = min(rep_u, MAX_TILES)
            rep_v = min(rep_v, MAX_TILES)
            tiled = Image.new(self._tex_img.mode, (tw * rep_u, th * rep_v))
            for ty in range(rep_v):
                for tx in range(rep_u):
                    tiled.paste(self._tex_img, (tx * tw, ty * th))
            sample_img = tiled
        else:
            sample_img = self._tex_img

        def _cramer(r0, r1, r2):
            A = (r0*(y1-y2) - y0*(r1-r2) + (r1*y2 - r2*y1)) * inv
            B = (x0*(r1-r2) - r0*(x1-x2) + (x1*r2 - x2*r1)) * inv
            C = (x0*(y1*r2 - y2*r1) - y0*(x1*r2 - x2*r1)
                 + r0*(x1*y2 - x2*y1)) * inv
            return A, B, C
        A, B, C = _cramer(uv0[0]*tw - origin_u, uv1[0]*tw - origin_u, uv2[0]*tw - origin_u)
        D, E, F = _cramer(uv0[1]*th - origin_v, uv1[1]*th - origin_v, uv2[1]*th - origin_v)
        coeffs = (A, B, A*bx0 + B*by0 + C, D, E, D*bx0 + E*by0 + F)
        resample = _PIL_BILINEAR if self.tex_hd.get() else _PIL_NEAREST
        try:
            patch = sample_img.transform(
                (bw, bh), Image.AFFINE, coeffs, resample=resample)
        except Exception:
            return
        if shade < 0.999:
            lut = [int(i * shade) for i in range(256)] * 3
            patch = patch.point(lut)
        mask = Image.new("L", (bw, bh), 0)
        ImageDraw.Draw(mask).polygon(
            [(p0[0]-bx0, p0[1]-by0),
             (p1[0]-bx0, p1[1]-by0),
             (p2[0]-bx0, p2[1]-by0)],
            fill=255)
        img.paste(patch, (bx0, by0), mask)

    def _draw_snia_boxes_pil(self, img, draw, W, H):
        if not self.show_snia_boxes.get() or not self.snia_entries:
            return

        half = SNIA_BOX_HALF / max(self._scale, 1e-9)
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ov_draw = ImageDraw.Draw(overlay)

        try:
            from PIL import ImageFont
            font = ImageFont.truetype("cour.ttf", 13)
        except Exception:
            font = None

        for entry in self.snia_entries:
            cx, cy, cz = entry["pos"]
            rot        = entry.get("rotation")
            corners_3d = _snia_box_corners_oriented(cx, cy, cz, half, rot)

            sc2d = []
            for (wx, wy, wz) in corners_3d:
                pt = self._project_point(wx, wy, wz, W, H)
                sc2d.append(pt)

            if not any(pt is not None for pt in sc2d):
                continue

            for q in _BOX_QUADS:
                pts_q = [sc2d[i] for i in q]
                if any(p is None for p in pts_q):
                    continue
                poly = [(int(p[0]), int(p[1])) for p in pts_q]
                ov_draw.polygon(poly, fill=(220, 0, 0, 45))

            for (a, b) in _BOX_EDGES:
                pa, pb = sc2d[a], sc2d[b]
                if pa is None or pb is None:
                    continue
                draw.line([pa[0], pa[1], pb[0], pb[1]], fill=(220, 0, 0), width=2)
            
            if rot is not None:
                for (s, e, col) in _snia_axis_gizmo(cx, cy, cz, half * 2.4, rot):
                    ps = self._project_point(s[0], s[1], s[2], W, H)
                    pe = self._project_point(e[0], e[1], e[2], W, H)
                    if ps is None or pe is None:
                        continue
                    rgb = (int(col[0]*255), int(col[1]*255), int(col[2]*255))
                    draw.line([ps[0], ps[1], pe[0], pe[1]], fill=rgb, width=2)
            
            label = clean_snia_name(entry.get("name", ""))
            if not label:
                label = entry.get("instance", "?")
            if label:
                top_pt = self._project_point(cx, cy + half * 1.6, cz, W, H)
                if top_pt is not None:
                    tx, ty = int(top_pt[0]), int(top_pt[1]) - 8
                    if font:
                        draw.text((tx + 1, ty + 1), label, fill=(40, 0, 0),    font=font)
                        draw.text((tx,     ty    ), label, fill=(255, 80, 80),  font=font)
                    else:
                        draw.text((tx + 1, ty + 1), label, fill=(40, 0, 0))
                        draw.text((tx,     ty    ), label, fill=(255, 80, 80))

        img_rgba = img.convert("RGBA")
        img_rgba = Image.alpha_composite(img_rgba, overlay)
        img.paste(img_rgba.convert("RGB"))

    def load_f6_blocks(self, f6_blocks):
        self.f6_blocks = [b for b in (f6_blocks or []) if b.get('pos') is not None]
        if self._ogl_thread and self._ogl_thread.is_alive():
            self._ogl_thread.set_f6_blocks(self.f6_blocks)
        self._request_redraw()
        
    def _on_bones_toggle(self):
        if self._ogl_thread and self._ogl_thread.is_alive():
            self._ogl_thread.set_show_bones(self.show_bones.get())
        self._request_redraw()
        
    def _draw_bones_pil(self, img, draw, W, H):
        if not self.show_bones.get() or not self.f6_blocks:
            return

        half = BONE_BOX_HALF / max(self._scale, 1e-9)
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ov_draw = ImageDraw.Draw(overlay)

        try:
            from PIL import ImageFont
            font = ImageFont.truetype("cour.ttf", 11)
        except Exception:
            font = None

        for blk in self.f6_blocks:
            cx, cy, cz = blk["pos"]
            corners_3d = _snia_box_corners(cx, cy, cz, half)

            sc2d = [self._project_point(wx, wy, wz, W, H)
                    for (wx, wy, wz) in corners_3d]
            if not any(p is not None for p in sc2d):
                continue

            for q in _BOX_QUADS:
                pts_q = [sc2d[i] for i in q]
                if any(p is None for p in pts_q):
                    continue
                ov_draw.polygon([(int(p[0]), int(p[1])) for p in pts_q],
                                fill=(40, 160, 255, 40))

            for (a, b) in _BOX_EDGES:
                pa, pb = sc2d[a], sc2d[b]
                if pa is None or pb is None:
                    continue
                draw.line([pa[0], pa[1], pb[0], pb[1]], fill=(60, 180, 255), width=1)

            label = blk.get("name", "")
            fid   = blk.get("id")
            if fid is not None:
                label = "%s [%d]" % (label, fid)
            if label:
                top = self._project_point(cx, cy + half * 1.8, cz, W, H)
                if top is not None:
                    tx, ty = int(top[0]), int(top[1]) - 6
                    if font:
                        draw.text((tx + 1, ty + 1), label, fill=(0, 20, 40),   font=font)
                        draw.text((tx,     ty    ), label, fill=(120, 210, 255), font=font)
                    else:
                        draw.text((tx + 1, ty + 1), label, fill=(0, 20, 40))
                        draw.text((tx,     ty    ), label, fill=(120, 210, 255))

        img_rgba = Image.alpha_composite(img.convert("RGBA"), overlay)
        img.paste(img_rgba.convert("RGB"))

    def _draw_dom_boxes_pil(self, img, draw, W, H):
        if not self._objects:
            return

        try:
            from PIL import ImageFont
            font = ImageFont.truetype("cour.ttf", 13)
        except Exception:
            font = None

        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ov_draw = ImageDraw.Draw(overlay)

        for name, obj in self._objects.items():
            if not wrplace.is_domain_object(name):
                continue
            verts = obj.get("verts", [])
            if not verts:
                continue

            xs = [v[0] for v in verts]
            ys = [v[1] for v in verts]
            zs = [v[2] for v in verts]
            mn = (min(xs), min(ys), min(zs))
            mx = (max(xs), max(ys), max(zs))

            corners_3d = [
                (mn[0], mn[1], mn[2]),
                (mx[0], mn[1], mn[2]),
                (mx[0], mx[1], mn[2]),
                (mn[0], mx[1], mn[2]),
                (mn[0], mn[1], mx[2]),
                (mx[0], mn[1], mx[2]),
                (mx[0], mx[1], mx[2]),
                (mn[0], mx[1], mx[2]),
            ]

            sc2d = []
            for (wx, wy, wz) in corners_3d:
                pt = self._project_point(wx, wy, wz, W, H)
                sc2d.append(pt)

            if not any(pt is not None for pt in sc2d):
                continue

            for q in _BOX_QUADS:
                pts_q = [sc2d[i] for i in q]
                if any(p is None for p in pts_q):
                    continue
                poly = [(int(p[0]), int(p[1])) for p in pts_q]
                ov_draw.polygon(poly, fill=(0, 220, 220, 35))

            for (a, b) in _BOX_EDGES:
                pa, pb = sc2d[a], sc2d[b]
                if pa is None or pb is None:
                    continue
                draw.line([pa[0], pa[1], pb[0], pb[1]], fill=(0, 200, 220), width=2)

            cx = (mn[0] + mx[0]) * 0.5
            cy = mx[1]
            cz = (mn[2] + mx[2]) * 0.5
            top_pt = self._project_point(cx, cy, cz, W, H)
            label = name.replace("&dom_", "").replace("&dom", "")
            if top_pt is not None and label:
                tx, ty = int(top_pt[0]), int(top_pt[1]) - 8
                if font:
                    draw.text((tx + 1, ty + 1), label, fill=(0, 40, 40),   font=font)
                    draw.text((tx,     ty    ), label, fill=(0, 230, 230),  font=font)
                else:
                    draw.text((tx + 1, ty + 1), label, fill=(0, 40, 40))
                    draw.text((tx,     ty    ), label, fill=(0, 230, 230))

        img_rgba = img.convert("RGBA")
        img_rgba = Image.alpha_composite(img_rgba, overlay)
        img.paste(img_rgba.convert("RGB"))

    def _redraw(self):
        if _PIL_AVAILABLE:
            self._redraw_pil()
        else:
            self._redraw_canvas()

    def _redraw_pil(self):
        name = self.obj_var.get()

        if name == "__ALL__":
            if not self._objects:
                self._show_msg("No objects loaded."); return
            
            visible = self._visible_object_names()
            
            verts = []; faces = []; uv_points = []; face_uvs = []
            offset_v = 0; offset_uv = 0
            
            _src_objs = self._anim_objects_for_pil()
            for obj_name, obj in _src_objs.items():
                if obj_name not in visible:
                    continue
                    
                if wrplace.is_domain_object(obj_name):
                    continue    

                skip_textureless = self.skip_textureless.get()
                if skip_textureless:
                    has_texture = False
                    
                    if obj.get("global_tex_id") is not None:
                        has_texture = True
                    
                    if not has_texture:
                        for f in obj.get("faces", []):
                            if len(f) > 3 and f[3] is not None and f[3] >= 0:
                                has_texture = True
                                break
                    
                    if not has_texture and "split_tex_ids" in obj:
                        for tid in obj.get("split_tex_ids", set()):
                            if tid is not None and tid >= 0:
                                has_texture = True
                                break
                    
                    if not has_texture:
                        continue 

                ov  = obj.get("verts",     [])
                of  = obj.get("faces",     [])
                ouv = obj.get("uv_points") or []
                ofu = obj.get("face_uvs")  or []
                gid = obj.get("global_tex_id")

                lm_id   = obj.get("lightmap_render_id")
                lm_fuv  = obj.get("lightmap_face_uvs") or []
                lm_pool = obj.get("lightmap_uv_points") or []
                use_lm  = (self.use_lightmaps.get()
                           and lm_id is not None and bool(lm_fuv) and bool(lm_pool))

                src_fu  = lm_fuv if use_lm else ofu
                src_uvp = lm_pool if use_lm else ouv

                fa = obj.get("frame_anim")
                if fa is not None and ENABLE_SNIA_CLASSES:
                    src_uvp = wrclass.apply_frame_uvs(src_uvp, fa, self._class_frame)

                for f in of:
                    if use_lm:
                        tid = lm_id
                    else:
                        tid = f[3] if len(f) > 3 and f[3] is not None and f[3] >= 0 else gid
                    faces.append((f[0]+offset_v, f[1]+offset_v, f[2]+offset_v, tid))

                for fu in src_fu:
                    if fu is None or fu[0] is None or fu[0] < 0:
                        face_uvs.append((-1, -1, -1))
                    else:
                        face_uvs.append((fu[0]+offset_uv,
                                         fu[1]+offset_uv,
                                         fu[2]+offset_uv))
                while len(face_uvs) < len(faces):   
                    face_uvs.append((-1, -1, -1))

                verts.extend(ov)
                uv_points.extend(src_uvp)           
                offset_v  += len(ov)
                offset_uv += len(src_uvp)         
        else:
            if not name or name not in self._objects:
                self._show_msg("Select an object above."); return
            d         = self._objects[name]
            verts     = d.get("verts",     [])
            faces     = d.get("faces",     [])
            uv_points = d.get("uv_points") or []
            fa = d.get("frame_anim")
            if fa is not None and ENABLE_SNIA_CLASSES:
                uv_points = wrclass.apply_frame_uvs(uv_points, fa, self._class_frame)
            face_uvs  = d.get("face_uvs")  or []

            lm_id   = d.get("lightmap_render_id")
            lm_fuv  = d.get("lightmap_face_uvs") or []
            lm_pool = d.get("lightmap_uv_points") or []
            if self.use_lightmaps.get() and lm_id is not None and lm_fuv and lm_pool:
                faces     = [(f[0], f[1], f[2], lm_id) for f in faces]
                face_uvs  = list(lm_fuv)
                uv_points = list(lm_pool)

        if not verts:
            self._show_msg("No vertices."); return

        W = self.canvas.winfo_width()
        H = self.canvas.winfo_height()
        if W < 10:
            self.win.after(50, self._request_redraw); return

        if self._tex_img is None and self.use_texture.get():
            if name != "__ALL__" and name in self._objects:
                obj = self._objects[name]
                gid = obj.get("global_tex_id")
                if gid is not None and gid >= 0:
                    tex_name = self.resolve_tex_name(gid)
                    if tex_name:
                        img = self.load_tex_image(tex_name)
                        if img:
                            self._tex_img = img.convert("RGB")
                            self.lbl_tex.config(text=tex_name, fg="#aaddaa")
            if self._tex_img is None:
                for f in faces:
                    if len(f) > 3 and f[3] is not None and f[3] >= 0:
                        tex_name = self.resolve_tex_name(f[3])
                        if tex_name:
                            img = self.load_tex_image(tex_name)
                            if img:
                                self._tex_img = img.convert("RGB")
                                self.lbl_tex.config(text=tex_name, fg="#aaddaa")
                                break

        has_tex = (self._tex_img is not None
                   and bool(uv_points)
                   and bool(face_uvs)
                   and self.use_texture.get())

        img  = Image.new("RGB", (W, H), self.BG_RGB)
        draw = ImageDraw.Draw(img)

        pts_2d, cam_pts = self._transform_all(verts, W, H)

        mode      = self.render_mode.get()
        do_solid  = mode in ("solid", "both")
        do_wire   = mode in ("wire",  "both")
        light     = self.use_light.get()
        cull      = self.face_cull.get()
        nv        = len(verts)
        nf        = len(faces)

        tex_images = {}
        
        def get_tex_img(tid):
            if tid is None or tid < 0:
                return None
            if tid not in tex_images:
                tname = self.resolve_tex_name(tid)
                img = self.load_tex_image(tname) if tname else None
                tex_images[tid] = img.convert("RGB") if img else None
            return tex_images[tid]

        visible = []
        if do_solid and faces:
            for fi, f in enumerate(faces):
                if fi >= self.MAX_TRIS: break
                i0, i1, i2 = f[0], f[1], f[2]
                if i0 >= nv or i1 >= nv or i2 >= nv: continue
                p0, p1, p2 = pts_2d[i0], pts_2d[i1], pts_2d[i2]
                if p0 is None or p1 is None or p2 is None: continue
                min_x = min(p0[0], p1[0], p2[0]); max_x = max(p0[0], p1[0], p2[0])
                min_y = min(p0[1], p1[1], p2[1]); max_y = max(p0[1], p1[1], p2[1])
                if max_x < 0 or min_x > W or max_y < 0 or min_y > H: continue
                if cull:
                    ax = p1[0]-p0[0]; ay = p1[1]-p0[1]
                    bx = p2[0]-p0[0]; by = p2[1]-p0[1]
                    if ax*by - ay*bx > -0.5: continue
                z_sum = cam_pts[i0][2] + cam_pts[i1][2] + cam_pts[i2][2]
                visible.append((z_sum, fi, i0, i1, i2, p0, p1, p2))

            visible.sort(key=lambda r: -r[0])

            shade_arr = None
            if _NP and light and len(visible) > 50:
                c0 = _np.array([cam_pts[r[2]] for r in visible], dtype=_np.float32)
                c1 = _np.array([cam_pts[r[3]] for r in visible], dtype=_np.float32)
                c2 = _np.array([cam_pts[r[4]] for r in visible], dtype=_np.float32)
                a  = c1 - c0; b = c2 - c0
                nx = a[:,1]*b[:,2] - a[:,2]*b[:,1]
                ny = a[:,2]*b[:,0] - a[:,0]*b[:,2]
                nz = a[:,0]*b[:,1] - a[:,1]*b[:,0]
                m  = _np.sqrt(nx*nx + ny*ny + nz*nz)
                m  = _np.where(m < 1e-9, 1.0, m)
                nx /= m; ny /= m; nz /= m
                key_  = _np.maximum(0.0,  nx*0.5 + ny*0.8 + nz*0.3)
                fill_ = _np.maximum(0.0, -nx*0.2 - ny*0.4 - nz*0.1)
                shade_arr = _np.minimum(1.0, 0.20 + 0.65*key_ + 0.15*fill_).tolist()

            n_uv  = len(uv_points)
            n_fuv = len(face_uvs)
            for k, (_, fi, i0, i1, i2, p0, p1, p2) in enumerate(visible):
                shade = (shade_arr[k] if shade_arr is not None
                         else self._shade_factor(cam_pts[i0], cam_pts[i1],
                                                 cam_pts[i2], light))
                if has_tex and fi < n_fuv:
                    fu = face_uvs[fi]
                    if (fu is not None
                            and fu[0] is not None and fu[0] != -1
                            and fu[0] != 0xFFFF
                            and fu[0] < n_uv and fu[1] < n_uv and fu[2] < n_uv):
                        tex_id = None
                        if fi < len(faces) and len(faces[fi]) > 3:
                            tex_id = faces[fi][3]
                        if tex_id is None and name != "__ALL__":
                            tex_id = self._objects[name].get("global_tex_id")
                        tex_img = get_tex_img(tex_id)
                        if tex_img:
                            saved = self._tex_img
                            self._tex_img = tex_img
                            self._pil_affine_tri(img, p0, p1, p2,
                                                 uv_points[fu[0]],
                                                 uv_points[fu[1]],
                                                 uv_points[fu[2]],
                                                 shade)
                            self._tex_img = saved
                            continue
                draw.polygon(
                    [p0[0], p0[1], p1[0], p1[1], p2[0], p2[1]],
                    fill=self._factor_to_rgb(shade))

        if do_wire:
            seen = set(); wc = self.WIRE_RGB; cnt = 0
            for f in faces:
                if cnt >= self.MAX_WIRE_E: break
                i0, i1, i2 = f[0], f[1], f[2]
                if i0 >= nv or i1 >= nv or i2 >= nv: continue
                for a_i, b_i in ((i0,i1),(i1,i2),(i2,i0)):
                    ek = (min(a_i,b_i), max(a_i,b_i))
                    if ek in seen: continue
                    seen.add(ek)
                    pa, pb = pts_2d[a_i], pts_2d[b_i]
                    if pa and pb:
                        draw.line([pa[0], pa[1], pb[0], pb[1]], fill=wc, width=1)
                        cnt += 1

        if self.show_verts.get():
            r  = max(1, int(2 * min(W, H) / 700))
            vc = self.VERT_RGB
            for pt in pts_2d:
                if pt:
                    x, y = int(pt[0]), int(pt[1])
                    draw.ellipse([x-r, y-r, x+r, y+r], fill=vc)
                    
        if hasattr(self, 'lbl_campos'):
            cx, cy, cz = self._center
            sc = max(self._scale, 1e-9)
            import math
            yr = math.radians(self._yaw);  pr = math.radians(self._pitch)
            sy, cy_s = math.sin(yr), math.cos(yr)
            sp, cp   = math.sin(pr), math.cos(pr)
            rx =  cy_s; ry = 0.0;    rz =  sy
            ux = -sy*sp; uy = cp;    uz =  cy_s*sp
            px = (self._pan_x * rx + self._pan_y * ux) / sc
            py = (self._pan_x * ry + self._pan_y * uy) / sc
            pz = (self._pan_x * rz + self._pan_y * uz) / sc
            wx, wy, wz = cx - px, cy - py, cz - pz
            self.lbl_campos.config(
                text=f"X {wx:.1f}  Y {wy:.1f}  Z {wz:.1f}",
                fg="#ddcc88")

        if self.use_lightmaps.get() and LIGHTMAP_MODE == "multiply" and self._tex_img is not None:
            _src_objs = self._anim_objects_for_pil() if name == "__ALL__" else {name: self._objects[name]}
            lm_objs = []
            for obj_name, obj in _src_objs.items():
                if obj_name not in visible:
                    continue
                if obj.get("lightmap_render_id") is None:
                    continue
                lm_id = obj.get("lightmap_render_id")
                lm_fuv = obj.get("lightmap_face_uvs") or []
                lm_pool = obj.get("lightmap_uv_points") or []
                if not lm_fuv or not lm_pool:
                    continue
                lm_objs.append((obj.get("verts", []), obj.get("faces", []), lm_fuv, lm_pool, lm_id))
            if lm_objs:
                from PIL import ImageChops
                lm_overlay = Image.new("RGBA", (W, H), (0,0,0,0))
                for verts, faces, fuvs, uvp, lm_id in lm_objs:
                    nv = len(verts)
                    pts_2d_obj, cam_pts_obj = self._transform_all(verts, W, H)
                    tex_name = self.resolve_tex_name(lm_id)
                    if not tex_name:
                        continue
                    lm_img = self.load_tex_image(tex_name)
                    if lm_img is None:
                        continue
                    old_tex = self._tex_img
                    self._tex_img = lm_img.convert("RGB")
                    lut = _lightmap_brightness_lut(LIGHTMAP_BRIGHTNESS)
                    for fi, f in enumerate(faces):
                        if fi >= len(fuvs):
                            continue
                        fu = fuvs[fi]
                        if fu is None or fu[0] is None:
                            continue
                        i0, i1, i2 = f[0], f[1], f[2]
                        if i0 >= nv or i1 >= nv or i2 >= nv:
                            continue
                        p0, p1, p2 = pts_2d_obj[i0], pts_2d_obj[i1], pts_2d_obj[i2]
                        if p0 is None or p1 is None or p2 is None:
                            continue
                        u0, v0 = uvp[fu[0]]
                        u1, v1 = uvp[fu[1]]
                        u2, v2 = uvp[fu[2]]
                        xs = (p0[0], p1[0], p2[0]); ys = (p0[1], p1[1], p2[1])
                        bx0 = max(0, int(min(xs))); by0 = max(0, int(min(ys)))
                        bx1 = min(W,  int(max(xs)) + 1); by1 = min(H, int(max(ys)) + 1)
                        bw = bx1 - bx0; bh = by1 - by0
                        if bw <= 0 or bh <= 0: continue
                        x0, y0 = p0; x1, y1 = p1; x2, y2 = p2
                        det = x0*(y1-y2) - y0*(x1-x2) + (x1*y2 - x2*y1)
                        if abs(det) < 0.1: continue
                        inv = 1.0 / det
                        def cramer(r0,r1,r2):
                            A = (r0*(y1-y2) - y0*(r1-r2) + (r1*y2 - r2*y1)) * inv
                            B = (x0*(r1-r2) - r0*(x1-x2) + (x1*r2 - x2*r1)) * inv
                            C = (x0*(y1*r2 - y2*r1) - y0*(x1*r2 - x2*r1) + r0*(x1*y2 - x2*y1)) * inv
                            return A, B, C
                        tw, th = self._tex_img.size
                        A, B, C = cramer(u0*tw, u1*tw, u2*tw)
                        D, E, F = cramer(v0*th, v1*th, v2*th)
                        coeffs = (A, B, A*bx0 + B*by0 + C, D, E, D*bx0 + E*by0 + F)
                        resample = _PIL_BILINEAR if self.tex_hd.get() else _PIL_NEAREST
                        try:
                            lm_patch = self._tex_img.transform(
                                (bw, bh), Image.AFFINE, coeffs, resample=resample)
                        except Exception:
                            continue
                        if lut is not None:
                            lm_patch = lm_patch.point(lut * len(lm_patch.getbands()))
                        lm_overlay.paste(lm_patch, (bx0, by0))
                    self._tex_img = old_tex
                if lm_overlay.getbbox() is not None:
                    lm_rgb = lm_overlay.convert("RGB")
                    img_rgb = img.convert("RGB")
                    result = ImageChops.multiply(img_rgb, lm_rgb)
                    img.paste(result, (0,0))                

        self._draw_snia_boxes_pil(img, draw, W, H)
        self._draw_dom_boxes_pil(img, draw, W, H)
        self._draw_bones_pil(img, draw, W, H)

        self._photo = ImageTk.PhotoImage(img)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self._photo)

        clipped = max(0, nf - self.MAX_TRIS)
        if clipped:
            self.canvas.create_text(
                8, H - 16, anchor="sw",
                text="WARNING: %d face(s) beyond MAX_TRIS=%d" % (clipped, self.MAX_TRIS),
                fill=self.WARN_CLR, font=("Consolas", 8))

        vis       = sum(1 for p in pts_2d if p is not None)
        tex_note  = " +tex"  if has_tex else ""
        cull_note = " cull"  if cull    else " no-cull"
        snia_note = " +snia" if (self.show_snia_boxes.get() and self.snia_entries) else ""
        self.lbl_info.config(
            text="PIL  |  verts:%d  faces:%d  vis:%d%s  "
                 "yaw:%.0f  pitch:%.0f%s%s" % (
                     len(verts), nf, vis, tex_note,
                     self._yaw, self._pitch, cull_note, snia_note))


    def _redraw_canvas(self):
        name = self.obj_var.get()

        if name == "__ALL__":
            if not self._objects:
                self._show_msg("No objects loaded."); return
            verts = []; faces = []; offset = 0
            for obj in self._objects.values():
                ov = obj.get("verts", []); of = obj.get("faces", [])
                for f in of:
                    faces.append((f[0]+offset, f[1]+offset, f[2]+offset))
                verts.extend(ov); offset += len(ov)
        else:
            if not name or name not in self._objects:
                self._show_msg("Select an object above."); return
            d     = self._objects[name]
            verts = d.get("verts", [])
            faces = d.get("faces", [])

        if not verts:
            self._show_msg("No vertices."); return

        W = self.canvas.winfo_width()
        H = self.canvas.winfo_height()
        if W < 10:
            self.win.after(50, self._request_redraw); return

        self.canvas.delete("all")
        pts_2d, cam_pts = self._transform_all(verts, W, H)

        mode      = self.render_mode.get()
        do_solid  = mode in ("solid", "both")
        do_wire   = mode in ("wire",  "both")
        light     = self.use_light.get()
        cull      = self.face_cull.get()
        nv        = len(verts)
        clipped   = 0

        if faces and do_solid:
            draw_list = []
            for f in faces:
                i0, i1, i2 = f[0], f[1], f[2]
                if i0 >= nv or i1 >= nv or i2 >= nv: continue
                p0, p1, p2 = pts_2d[i0], pts_2d[i1], pts_2d[i2]
                if p0 is None or p1 is None or p2 is None: continue
                if cull:
                    ax = p1[0]-p0[0]; ay = p1[1]-p0[1]
                    bx = p2[0]-p0[0]; by = p2[1]-p0[1]
                    if ax*by - ay*bx > 0: continue
                z_avg = (cam_pts[i0][2] + cam_pts[i1][2] + cam_pts[i2][2]) * 0.3334
                clr   = self._shade(cam_pts[i0], cam_pts[i1], cam_pts[i2], light)
                draw_list.append((z_avg, p0, p1, p2, clr))

            draw_list.sort(key=lambda x: -x[0])
            limit    = self.MAX_SOLID
            clipped  = max(0, len(draw_list) - limit)
            edge_col = "#3a3a55" if do_wire else ""
            for _, p0, p1, p2, clr in draw_list[:limit]:
                self.canvas.create_polygon(
                    p0[0], p0[1], p1[0], p1[1], p2[0], p2[1],
                    fill=clr, outline=edge_col, width=1)

        elif faces and do_wire:
            drawn = set()
            for f in faces[:self.MAX_WIRE]:
                i0, i1, i2 = f[0], f[1], f[2]
                if i0 >= nv or i1 >= nv or i2 >= nv: continue
                for a, b in ((i0,i1),(i1,i2),(i2,i0)):
                    key = (min(a,b), max(a,b))
                    if key in drawn: continue
                    drawn.add(key)
                    pa, pb = pts_2d[a], pts_2d[b]
                    if pa and pb:
                        self.canvas.create_line(
                            pa[0], pa[1], pb[0], pb[1],
                            fill=self.WIRE_CLR, width=1)

        if self.show_verts.get():
            r = max(1, int(2 * min(W, H) / 700))
            for pt in pts_2d:
                if pt:
                    self.canvas.create_oval(
                        pt[0]-r, pt[1]-r, pt[0]+r, pt[1]+r,
                        fill=self.VERT_CLR, outline="")

        if clipped:
            self.canvas.create_text(
                8, H - 16, anchor="sw",
                text="WARNING: %d poly(s) clipped - limit=%d" % (clipped, self.MAX_SOLID),
                fill=self.WARN_CLR, font=("Consolas", 8))

        vis       = sum(1 for p in pts_2d if p is not None)
        cull_note = " cull" if cull else " no-cull"
        self.lbl_info.config(
            text="PIL(canvas)  |  verts:%d  faces:%d  vis:%d  "
                 "yaw:%.0f  pitch:%.0f%s" % (
                     len(verts), len(faces), vis,
                     self._yaw, self._pitch, cull_note))


class UVTextureTab:
    PAD  = 40
    GRID = 8

    def __init__(self, master, theme=None):
        self._theme = theme or dict(DEFAULT_THEME)
        self.win = tk.Toplevel(master)
        self.win.title("UV / Texture Layout")
        self.win.geometry("800x740")
        bg = self._theme.get("bg_main", "#111")
        self.win.configure(bg=bg)
        self._tex_raw   = None
        self._tex_photo = None
        self._tex_path  = ""

        self._build_ui()

    def _build_ui(self):
        t   = self._theme
        ff  = t.get("font_family",  "Consolas")
        fui = t.get("font_size_ui", 9)
        bg1 = t.get("bg_toolbar",   "#1a1a1a")
        bg2 = t.get("bg_toolbar2",  "#141414")
        fg  = t.get("fg_label",     "#cccccc")
        btn = t.get("bg_button",    "#2a2a2a")

        row1 = tk.Frame(self.win, bg=bg1)
        row1.pack(fill=tk.X, side=tk.TOP)
        tk.Label(row1, text="Object:", bg=bg1, fg=fg,
                 font=(ff, fui)).pack(side=tk.LEFT, padx=(8,2), pady=4)
        self.obj_var = tk.StringVar()
        self.obj_menu = tk.OptionMenu(row1, self.obj_var, "")
        self.obj_menu.config(bg=btn, fg="white", relief=tk.FLAT,
                             activebackground="#333", font=(ff, fui),
                             highlightthickness=0)
        self.obj_menu["menu"].config(bg=btn, fg="white")
        self.obj_menu.pack(side=tk.LEFT, padx=(0, 8))
        self.obj_var.trace_add("write", lambda *_: self._on_obj_change())
        self.lbl_stats = tk.Label(row1, text="", bg=bg1, fg="#888",
                                  font=(ff, fui))
        self.lbl_stats.pack(side=tk.LEFT, padx=8)
        tk.Button(row1, text="Reset View", command=self._reset_view,
                  bg=btn, fg="white", relief=tk.FLAT,
                  font=(ff, fui)).pack(side=tk.RIGHT, padx=8, pady=4)

        row2 = tk.Frame(self.win, bg=bg2)
        row2.pack(fill=tk.X, side=tk.TOP)
        tk.Label(row2, text="Show:", bg=bg2, fg="#888",
                 font=(ff, fui)).pack(side=tk.LEFT, padx=(8,2), pady=3)
        self.show_wire = tk.BooleanVar(value=True)
        self.show_pts  = tk.BooleanVar(value=False)
        self.show_uvf  = tk.BooleanVar(value=False)
        for lbl, var in [("Edges", self.show_wire), ("Points", self.show_pts),
                         ("Faces", self.show_uvf)]:
            tk.Checkbutton(row2, text=lbl, variable=var, command=self._redraw,
                           bg=bg2, fg="white", selectcolor="#333",
                           font=(ff, fui)).pack(side=tk.LEFT, padx=3)
        tk.Label(row2, text="|", bg=bg2, fg="#444").pack(side=tk.LEFT, padx=4)
        self.lbl_tex = tk.Label(row2, text="No texture", bg=bg2, fg="#666",
                                font=(ff, fui))
        self.lbl_tex.pack(side=tk.RIGHT, padx=(0, 8))
        tk.Button(row2, text="Clear", command=self._clear_texture,
                  bg="#3a1a1a", fg="white", relief=tk.FLAT,
                  font=(ff, fui)).pack(side=tk.RIGHT, padx=2, pady=3)
        tk.Button(row2, text="Load Texture", command=self._load_texture,
                  bg="#1a2a3a", fg="white", relief=tk.FLAT,
                  font=(ff, fui)).pack(side=tk.RIGHT, padx=2, pady=3)

        bg_canvas = t.get("bg_canvas", "#0d0d0d")
        self.canvas = tk.Canvas(self.win, bg=bg_canvas, highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)

        self._zoom  = 1.0
        self._pan_x = 0.0
        self._pan_y = 0.0
        self._drag  = None
        self.canvas.bind("<ButtonPress-1>",   self._drag_start)
        self.canvas.bind("<B1-Motion>",       self._drag_move)
        self.canvas.bind("<ButtonRelease-1>", self._drag_end)
        self.canvas.bind("<MouseWheel>",      self._on_scroll)
        self.canvas.bind("<Button-4>",        self._on_scroll)
        self.canvas.bind("<Button-5>",        self._on_scroll)
        self.canvas.bind("<Configure>",       lambda e: self._redraw())
        self._objects   = {}
        self._obj_names = []

    def apply_theme(self, theme):
        self._theme = theme
        bg_canvas = theme.get("bg_canvas", "#0d0d0d")
        if hasattr(self, "canvas"):
            self.canvas.configure(bg=bg_canvas)
        self._redraw()

    def _load_texture(self):
        if not _PIL_AVAILABLE:
            messagebox.showinfo("Texture", "Pillow is not installed.\n\nRun:  pip install Pillow")
            return
        path = filedialog.askopenfilename(
            title="Load texture image",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp *.tga *.tiff"), ("All files", "*.*")])
        if not path: return
        try:
            self._tex_raw  = Image.open(path).convert("RGBA")
            self._tex_path = path
            self.lbl_tex.config(text=os.path.basename(path), fg="#aaddaa")
            self._redraw()
        except Exception as e:
            messagebox.showerror("Load texture failed", str(e))

    def _clear_texture(self):
        self._tex_raw = self._tex_photo = None
        self._tex_path = ""
        self.lbl_tex.config(text="No texture", fg="#666")
        self._redraw()

    def load_objects(self, obj_data_list):
        self._objects, self._obj_names = {}, []
        valid = []
        for d in obj_data_list:
            if d["uv_points"]:
                base = d.get("name", "unnamed") or "unnamed"
                key  = base
                dup  = 2
                while key in self._objects:
                    key = "%s #%d" % (base, dup)
                    dup += 1
                self._objects[key] = d
                self._obj_names.append(key)
                valid.append(key)
        menu = self.obj_menu["menu"]
        menu.delete(0, tk.END)
        for n in valid:
            menu.add_command(label=n, command=lambda v=n: self.obj_var.set(v))
        if valid:
            self.obj_var.set(valid[0])
        else:
            self.obj_var.set("")
            self._clear_canvas("No UV data found.")

    def _on_obj_change(self):
        self._reset_view(redraw=False)
        self._redraw()

    def _reset_view(self, redraw=True):
        self._zoom = 1.0; self._pan_x = self._pan_y = 0.0
        if redraw: self._redraw()

    def _clear_canvas(self, msg=""):
        self.canvas.delete("all")
        if msg:
            w = self.canvas.winfo_width() or 400
            h = self.canvas.winfo_height() or 400
            self.canvas.create_text(w//2, h//2, text=msg, fill="#555",
                                    font=("Consolas", 11))

    def _drag_start(self, e): self._drag = (e.x, e.y)

    def _drag_move(self, e):
        if self._drag is None: return
        self._pan_x += e.x - self._drag[0]
        self._pan_y += e.y - self._drag[1]
        self._drag = (e.x, e.y)
        self._redraw()

    def _drag_end(self, _e): self._drag = None

    def _on_scroll(self, e):
        factor = 1.1 if not (e.num == 5 or getattr(e, "delta", 0) < 0) else 1/1.1
        self._zoom = max(0.05, min(self._zoom * factor, 50.0))
        self._redraw()

    def _to_canvas(self, u, v, ox, oy, size):
        return ox + u * size, oy + v * size

    def _redraw(self):
        name = self.obj_var.get()
        if not name or name not in self._objects:
            self._clear_canvas("Select an object above."); return
        d        = self._objects[name]
        uv_pts   = d["uv_points"]
        face_uvs = d["face_uvs"]
        if not uv_pts:
            self._clear_canvas("No UV points for this object."); return
        W = self.canvas.winfo_width()
        H = self.canvas.winfo_height()
        if W < 10: self.win.after(50, self._redraw); return
        self.canvas.delete("all")
        uv_pts = list(uv_pts)

        base = min(W, H) - 2 * self.PAD
        size = base * self._zoom
        ox   = self.PAD + (W - 2*self.PAD - size) / 2 + self._pan_x
        oy   = self.PAD + (H - 2*self.PAD - size) / 2 + self._pan_y

        us = [u for u, v in uv_pts]; vs = [v for u, v in uv_pts]
        u_lo = min(us); u_hi = max(us)
        v_lo = min(vs); v_hi = max(vs)
        uv_span = max(u_hi - u_lo, v_hi - v_lo) or 1.0
        uv_span *= 1.10
        u_mid = (u_lo + u_hi) / 2; v_mid = (v_lo + v_hi) / 2
        u_lo  = u_mid - uv_span / 2
        v_lo  = v_mid - uv_span / 2
        out_of_unit = any(u > 1.0 or u < 0.0 or v > 1.0 or v < 0.0 for u, v in uv_pts)

        def to_cx(u, v):
            return (ox + (u - u_lo) / uv_span * size,
                    oy + (v - v_lo) / uv_span * size)

        self._draw_grid(ox, oy, size, u_lo, uv_span)

        if self._tex_raw is not None and _PIL_AVAILABLE:
            tx0, ty0 = to_cx(0.0, 0.0); tx1, ty1 = to_cx(1.0, 1.0)
            iw = max(1, int(tx1 - tx0)); ih = max(1, int(ty1 - ty0))
            try:
                scaled = self._tex_raw.resize((iw, ih), _PIL_BILINEAR)
                self._tex_photo = ImageTk.PhotoImage(scaled)
                self.canvas.create_image(tx0, ty0, anchor="nw", image=self._tex_photo)
            except Exception: pass

        ux0, uy0 = to_cx(0.0, 0.0); ux1, uy1 = to_cx(1.0, 1.0)
        self.canvas.create_rectangle(ux0, uy0, ux1, uy1, outline="#3a3a5c", width=2)
        self.canvas.create_rectangle(ox, oy, ox+size, oy+size, outline="#282838", width=1)

        n = len(uv_pts)
        pts_c = [to_cx(u, v) for u, v in uv_pts]

        if face_uvs:
            if self.show_uvf.get():
                for tri in face_uvs:
                    i0, i1, i2 = tri
                    if i0 is None or not (0 <= i0 < n and 0 <= i1 < n and 0 <= i2 < n): continue
                    x0,y0=pts_c[i0]; x1,y1=pts_c[i1]; x2,y2=pts_c[i2]
                    self.canvas.create_polygon(x0,y0,x1,y1,x2,y2, fill="#2a2a2a", outline="")
            if self.show_wire.get():
                for tri in face_uvs:
                    i0, i1, i2 = tri
                    if i0 is None or not (0 <= i0 < n and 0 <= i1 < n and 0 <= i2 < n): continue
                    x0,y0=pts_c[i0]; x1,y1=pts_c[i1]; x2,y2=pts_c[i2]
                    self.canvas.create_line(x0,y0,x1,y1, fill="#ffffff", width=1)
                    self.canvas.create_line(x1,y1,x2,y2, fill="#ffffff", width=1)
                    self.canvas.create_line(x2,y2,x0,y0, fill="#ffffff", width=1)
        if self.show_pts.get():
            r = max(2, int(3 * self._zoom))
            for i, (cx, cy) in enumerate(pts_c):
                self.canvas.create_oval(cx-r,cy-r,cx+r,cy+r, fill="#ffffff", outline="#333333")

        self.canvas.create_text(ox+size/2, oy+size+16, text="U ->",
                                fill="#666", font=("Consolas", 9))
        self.canvas.create_text(ox-16, oy+size/2, text="V",
                                fill="#666", font=("Consolas", 9))
        lo_i = math.floor(u_lo); hi_i = math.ceil(u_lo + uv_span)
        for i in range(lo_i, hi_i + 1):
            frac = (i - u_lo) / uv_span
            if not (-0.01 <= frac <= 1.01): continue
            px = ox + frac * size; py = oy + frac * size
            lbl = str(i)
            self.canvas.create_text(px, oy+size+4,  text=lbl, fill="#555", font=("Consolas", 7))
            self.canvas.create_text(ox-24, py,       text=lbl, fill="#555", font=("Consolas", 7))

        valid = sum(
            1 for f in face_uvs
            if f[0] is not None and 0 <= f[0] < n and 0 <= f[1] < n and 0 <= f[2] < n
        ) if face_uvs else 0
        range_note = ""
        if out_of_unit:
            range_note = "  U[%.2f..%.2f] V[%.2f..%.2f]" % (
                min(us), max(us), min(vs), max(vs))
        self.lbl_stats.config(
            text="UVs: %d  |  Tris: %d  |  Zoom: %.0f%%%s" % (
                n, valid, self._zoom * 100, range_note))

    def _draw_grid(self, ox, oy, size, u_lo=0.0, uv_span=1.0):
        lo_i = math.floor(u_lo); hi_i = math.ceil(u_lo + uv_span)
        total_sub = (hi_i - lo_i) * self.GRID
        for k in range(total_sub + 1):
            u_val = lo_i + k / self.GRID
            frac  = (u_val - u_lo) / uv_span
            if not (-0.001 <= frac <= 1.001): continue
            x = ox + frac * size; y = oy + frac * size
            is_int = (k % self.GRID == 0)
            col = "#1e1e2e" if is_int else "#161620"
            self.canvas.create_line(x, oy, x, oy+size, fill=col, width=1)
            self.canvas.create_line(ox, y, ox+size, y, fill=col, width=1)
            

class PCTViewer:
    def __init__(self, master, theme=None, texture_cache=None):
        self._theme = theme or dict(DEFAULT_THEME)
        self.win = tk.Toplevel(master)
        self.win.title("PCT Texture Viewer")
        self.win.geometry("840x720")
        bg = self._theme.get("bg_main", "#111")
        self.win.configure(bg=bg)
        
        self.texture_cache_pct = texture_cache or build_texture_cache_pct(
            r"C:\Program Files (x86)\Ubi Soft\Saber Interactive\Will Rock\textures"
        )
        self._texture_cache_pct = self.texture_cache_pct
        
        self._pic        = None
        self._rgba       = None
        self._img_w      = 0
        self._img_h      = 0
        self._pil_img    = None
        self._photo      = None
        self._cur_path   = ""

        self._zoom  = 1.0
        self._pan_x = 0.0
        self._pan_y = 0.0
        self._drag  = None

        self.export_mips   = tk.BooleanVar(value=PCT_DEFAULTS["export_mipmaps"])
        self.mip_count     = tk.IntVar(value=PCT_DEFAULTS["export_mip_count"])
        self.max_mips      = tk.IntVar(value=PCT_DEFAULTS["export_max_mipmaps"])
        self.show_mip      = tk.IntVar(value=PCT_DEFAULTS["show_mip"])
        self.fix_order     = tk.StringVar(value=PCT_DEFAULTS["fix_channel_order"])
        self.export_order  = tk.StringVar(value=PCT_DEFAULTS["export_channel_order"])
        self.stretch_mode  = tk.StringVar(value=PCT_DEFAULTS["stretch_mode"])
        self.pot_round     = tk.StringVar(value=PCT_DEFAULTS["stretch_pot_round"])
        self.custom_w      = tk.IntVar(value=PCT_DEFAULTS["stretch_custom_w"])
        self.custom_h      = tk.IntVar(value=PCT_DEFAULTS["stretch_custom_h"])
        self.method        = tk.StringVar(value=PCT_DEFAULTS["default_method"])

        self.show_mip_opts     = tk.BooleanVar(value=True)
        self.show_resize_opts  = tk.BooleanVar(value=True)
        self.show_channel_opts = tk.BooleanVar(value=True)

        self._build_ui()


    def _build_ui(self):
        t   = self._theme
        ff  = t.get("font_family",  "Consolas")
        fui = t.get("font_size_ui", 9)
        bg1 = t.get("bg_toolbar",   "#161620")
        bg2 = t.get("bg_toolbar2",  "#111118")
        fg  = t.get("fg_label",     "#cccccc")
        btn = t.get("bg_button",    "#2a2a2a")

        row1 = tk.Frame(self.win, bg=bg1)
        row1.pack(fill=tk.X)
        tk.Button(row1, text="Open PCT", command=self._open_pct,
                  bg=btn, fg="white", relief=tk.FLAT,
                  font=(ff, fui)).pack(side=tk.LEFT, padx=(8, 4), pady=4)

        tk.Label(row1, text="From TPL tex:", bg=bg1, fg=fg,
                 font=(ff, fui)).pack(side=tk.LEFT, padx=(8, 2))
        self.tex_var  = tk.StringVar()
        self.tex_menu = tk.OptionMenu(row1, self.tex_var, "")
        self.tex_menu.config(bg=btn, fg="white", relief=tk.FLAT,
                             font=(ff, fui), highlightthickness=0)
        self.tex_menu["menu"].config(bg=btn, fg="white")
        self.tex_menu.pack(side=tk.LEFT, padx=(0, 8))
        self.tex_var.trace_add("write", lambda *_: self._on_pick_tex())

        tk.Button(row1, text="Reset View", command=self._reset_view,
                  bg=btn, fg="white", relief=tk.FLAT,
                  font=(ff, fui)).pack(side=tk.RIGHT, padx=8, pady=4)

        row2 = tk.Frame(self.win, bg=bg2)
        row2.pack(fill=tk.X)
        tk.Label(row2, text="Export:", bg=bg2, fg=fg,
                 font=(ff, fui)).pack(side=tk.LEFT, padx=(8, 2), pady=3)
        tk.Button(row2, text="PNG", command=lambda: self._export_image("png"),
                  bg="#1a2a3a", fg="white", relief=tk.FLAT,
                  font=(ff, fui)).pack(side=tk.LEFT, padx=2, pady=3)
        tk.Button(row2, text="JPG", command=lambda: self._export_image("jpg"),
                  bg="#1a2a3a", fg="white", relief=tk.FLAT,
                  font=(ff, fui)).pack(side=tk.LEFT, padx=2, pady=3)
        tk.Button(row2, text="BMP", command=lambda: self._export_image("bmp"),
                  bg="#1a2a3a", fg="white", relief=tk.FLAT,
                  font=(ff, fui)).pack(side=tk.LEFT, padx=2, pady=3)

        tk.Label(row2, text="|", bg=bg2, fg="#333").pack(side=tk.LEFT, padx=6)
        tk.Label(row2, text="Method:", bg=bg2, fg=fg,
                 font=(ff, fui)).pack(side=tk.LEFT, padx=(2, 2))
        m = tk.OptionMenu(row2, self.method, "RAW", "DXT1", "DXT3")
        m.config(bg=btn, fg="white", relief=tk.FLAT, font=(ff, fui),
                 highlightthickness=0)
        m["menu"].config(bg=btn, fg="white")
        m.pack(side=tk.LEFT, padx=2)
        tk.Button(row2, text="Image -> PCT", command=self._export_pct,
                  bg="#1f4a2a", fg="white", relief=tk.FLAT,
                  font=(ff, fui)).pack(side=tk.LEFT, padx=(6, 2), pady=3)

        self.lbl_info = tk.Label(row2, text="No image loaded",
                                 bg=bg2, fg="#888", font=(ff, fui))
        self.lbl_info.pack(side=tk.RIGHT, padx=10)

        opt_head = tk.Frame(self.win, bg=t.get("bg_main", "#1a1a1a"))
        opt_head.pack(fill=tk.X)
        tk.Label(opt_head, text="Options:", bg=opt_head["bg"], fg="#8888aa",
                 font=(ff, fui, "bold")).pack(side=tk.LEFT, padx=(8, 6), pady=3)
        for lbl, var in [("Mipmaps", self.show_mip_opts),
                         ("Resize",  self.show_resize_opts),
                         ("Channels", self.show_channel_opts)]:
            tk.Checkbutton(opt_head, text=lbl, variable=var,
                           command=self._refresh_option_visibility,
                           bg=opt_head["bg"], fg=fg, selectcolor="#333",
                           activebackground=opt_head["bg"],
                           font=(ff, fui)).pack(side=tk.LEFT, padx=3)

        self.mip_frame = tk.Frame(self.win, bg=t.get("bg_main", "#1a1a1a"))
        self.mip_frame.pack(fill=tk.X, side=tk.BOTTOM)
        tk.Checkbutton(self.mip_frame, text="Export mipmaps", variable=self.export_mips,
                       bg=self.mip_frame["bg"], fg=fg, selectcolor="#333",
                       font=(ff, fui)).pack(side=tk.LEFT, padx=(8, 4), pady=2)
        self._spin(self.mip_frame, "Count(0=full)", self.mip_count, 0, 16, ff, fui, fg)
        self._spin(self.mip_frame, "Max(0=none)",   self.max_mips,  0, 16, ff, fui, fg)
        self._spin(self.mip_frame, "Preview mip",   self.show_mip,  0, 16, ff, fui, fg,
                   command=self._on_preview_mip)

        self.resize_frame = tk.Frame(self.win, bg=t.get("bg_main", "#1a1a1a"))
        self.resize_frame.pack(fill=tk.X, side=tk.BOTTOM)
        tk.Label(self.resize_frame, text="Resize:", bg=self.resize_frame["bg"], fg=fg,
                 font=(ff, fui)).pack(side=tk.LEFT, padx=(8, 2), pady=2)
        sm = tk.OptionMenu(self.resize_frame, self.stretch_mode, "off", "pot", "custom")
        sm.config(bg=btn, fg="white", relief=tk.FLAT, font=(ff, fui), highlightthickness=0)
        sm["menu"].config(bg=btn, fg="white")
        sm.pack(side=tk.LEFT, padx=2)
        tk.Label(self.resize_frame, text="POT round", bg=self.resize_frame["bg"], fg=fg,
                 font=(ff, fui)).pack(side=tk.LEFT, padx=(6, 2))
        pr = tk.OptionMenu(self.resize_frame, self.pot_round, "nearest", "up", "down")
        pr.config(bg=btn, fg="white", relief=tk.FLAT, font=(ff, fui), highlightthickness=0)
        pr["menu"].config(bg=btn, fg="white")
        pr.pack(side=tk.LEFT, padx=2)
        self._spin(self.resize_frame, "W", self.custom_w, 1, 8192, ff, fui, fg)
        self._spin(self.resize_frame, "H", self.custom_h, 1, 8192, ff, fui, fg)

        self.channel_frame = tk.Frame(self.win, bg=t.get("bg_main", "#1a1a1a"))
        self.channel_frame.pack(fill=tk.X, side=tk.BOTTOM)
        tk.Label(self.channel_frame, text="Channels:", bg=self.channel_frame["bg"], fg=fg,
                 font=(ff, fui)).pack(side=tk.LEFT, padx=(8, 2), pady=2)
        tk.Label(self.channel_frame, text="Fix(view)", bg=self.channel_frame["bg"], fg=fg,
                 font=(ff, fui)).pack(side=tk.LEFT, padx=(6, 2))
        fo = tk.OptionMenu(self.channel_frame, self.fix_order, "rgba", "bgra")
        fo.config(bg=btn, fg="white", relief=tk.FLAT, font=(ff, fui), highlightthickness=0)
        fo["menu"].config(bg=btn, fg="white")
        fo.pack(side=tk.LEFT, padx=2)
        self.fix_order.trace_add("write", lambda *_: self._on_fix_order())
        tk.Label(self.channel_frame, text="Export order", bg=self.channel_frame["bg"], fg=fg,
                 font=(ff, fui)).pack(side=tk.LEFT, padx=(6, 2))
        eo = tk.OptionMenu(self.channel_frame, self.export_order, "argb", "rgba", "bgra", "abgr")
        eo.config(bg=btn, fg="white", relief=tk.FLAT, font=(ff, fui), highlightthickness=0)
        eo["menu"].config(bg=btn, fg="white")
        eo.pack(side=tk.LEFT, padx=2)

        bg_canvas = t.get("bg_canvas", "#0d0d0d")
        self.canvas = tk.Canvas(self.win, bg=bg_canvas, highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<ButtonPress-1>",   self._drag_start)
        self.canvas.bind("<B1-Motion>",       self._drag_move)
        self.canvas.bind("<ButtonRelease-1>", self._drag_end)
        self.canvas.bind("<MouseWheel>",      self._on_scroll)
        self.canvas.bind("<Button-4>",        self._on_scroll)
        self.canvas.bind("<Button-5>",        self._on_scroll)
        self.canvas.bind("<Configure>",       lambda _e: self._redraw())

        if not _PIL_AVAILABLE:
            self.lbl_info.config(text="Pillow required:  pip install Pillow", fg="#cc6666")

    def _spin(self, parent, label, var, lo, hi, ff, fui, fg, command=None):
        tk.Label(parent, text=label, bg=parent["bg"], fg=fg,
                 font=(ff, fui)).pack(side=tk.LEFT, padx=(6, 1))
        sb = tk.Spinbox(parent, from_=lo, to=hi, textvariable=var, width=5,
                        bg="#2a2a3a", fg="white", buttonbackground="#333",
                        font=(ff, fui), relief=tk.FLAT)
        if command is not None:
            sb.config(command=command)
            var.trace_add("write", lambda *_: command())
        sb.pack(side=tk.LEFT, padx=(0, 2))

    def _refresh_option_visibility(self):
        frames = [
            (self.mip_frame, self.show_mip_opts),
            (self.resize_frame, self.show_resize_opts),
            (self.channel_frame, self.show_channel_opts)
        ]
        
        for frame, _ in frames:
            frame.pack_forget()
        
        for frame, var in frames:
            if var.get():
                frame.pack(fill=tk.X, side=tk.BOTTOM)
        
        self.canvas.pack(fill=tk.BOTH, expand=True)

    def _find_pack_anchor(self, frame):
        return frame


    def apply_theme(self, theme):
        self._theme = theme
        bg_canvas = theme.get("bg_canvas", "#0d0d0d")
        if hasattr(self, "canvas"):
            self.canvas.configure(bg=bg_canvas)
        self._redraw()


    def load_texture_list(self, names):
        menu = self.tex_menu["menu"]
        menu.delete(0, tk.END)
        valid = [n for n in (names or []) if n and n.lower() in self.texture_cache_pct]
        for n in valid:
            menu.add_command(label=n, command=lambda v=n: self.tex_var.set(v))
        if not valid:
            menu.add_command(label="(no matching .pct files on disk)",
                             command=lambda: None)

    def _on_pick_tex(self):
        name = self.tex_var.get()
        if not name:
            return
        path = self.texture_cache_pct.get(name.lower())
        if path and path.lower().endswith(".pct"):
            self._load_path(path)
        elif path:
            self.lbl_info.config(
                text="'%s' is not a .pct (%s)" % (name, os.path.basename(path)),
                fg="#cc8866")

    def _open_pct(self):
        path = filedialog.askopenfilename(
            title="Open PCT texture",
            filetypes=[("PCT textures", "*.pct"), ("All files", "*.*")])
        if path:
            self._load_path(path)

    def _load_path(self, path):
        if not _PIL_AVAILABLE:
            messagebox.showinfo("PCT", "Pillow is required.\n\npip install Pillow",
                                parent=self.win)
            return
        try:
            pic = WLRPicture(path)
            pic.parse_header()
            mip = self.show_mip.get()
            result = pic.get_image_rgba_bytes(mip, self.fix_order.get())
            if result is None:
                messagebox.showwarning("PCT",
                    "Unsupported or failed format: %s" % pic.format, parent=self.win)
                return
            rgba, mw, mh = result
            self._pic   = pic
            self._rgba  = rgba
            self._img_w = mw
            self._img_h = mh
            self._cur_path = path
            self._pil_img = Image.frombytes("RGBA", (mw, mh), bytes(rgba))
            self._reset_view(redraw=False)
            self._redraw()
            mips = max(1, pic.mipsNum)
            self.lbl_info.config(
                text="%s  %dx%d  fmt=%d  mips=%d  (mip %d: %dx%d)" % (
                    os.path.basename(path), pic.width, pic.height, pic.format,
                    mips, min(mip, mips-1), mw, mh),
                fg="#aaddaa")
        except Exception as e:
            messagebox.showerror("PCT load error", str(e), parent=self.win)

    def _on_preview_mip(self):
        if self._cur_path:
            self._load_path(self._cur_path)

    def _on_fix_order(self):
        if self._cur_path:
            self._load_path(self._cur_path)


    def _collect_settings(self):
        return {
            "default_method":       self.method.get(),
            "export_mipmaps":       self.export_mips.get(),
            "export_mip_count":     self.mip_count.get(),
            "export_max_mipmaps":   self.max_mips.get(),
            "show_mip":             self.show_mip.get(),
            "fix_channel_order":    self.fix_order.get(),
            "export_channel_order": self.export_order.get(),
            "stretch_mode":         self.stretch_mode.get(),
            "stretch_pot_round":    self.pot_round.get(),
            "stretch_custom_w":     self.custom_w.get(),
            "stretch_custom_h":     self.custom_h.get(),
        }


    def _export_image(self, fmt):
        if self._pil_img is None:
            messagebox.showwarning("Export", "Load a PCT first.", parent=self.win)
            return
        ext = {"png": ".png", "jpg": ".jpg", "bmp": ".bmp"}[fmt]
        path = filedialog.asksaveasfilename(
            defaultextension=ext,
            initialfile="untitled" + ext,
            filetypes=[(fmt.upper(), "*" + ext), ("All files", "*.*")])
        if not path:
            return
        try:
            img = self._pil_img
            if fmt == "jpg":
                img = img.convert("RGB")
            img.save(path)
            messagebox.showinfo("Saved", "Saved image to:\n%s" % path, parent=self.win)
        except Exception as e:
            messagebox.showerror("Export error", str(e), parent=self.win)

    def _export_pct(self):
        in_path = filedialog.askopenfilename(
            title="Select image to pack into PCT",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp *.tga *.tiff"),
                       ("All files", "*.*")])
        if not in_path:
            return
        if not _PIL_AVAILABLE:
            messagebox.showinfo("PCT", "Pillow is required.", parent=self.win)
            return
        try:
            img = Image.open(in_path).convert("RGBA")
            w, h = img.size
            rgba = img.tobytes()
        except Exception as e:
            messagebox.showerror("PCT", "Failed to load image:\n%s" % e, parent=self.win)
            return
        out_path = filedialog.asksaveasfilename(
            defaultextension=".pct", initialfile="exported.pct",
            filetypes=[("PCT files", "*.pct"), ("All files", "*.*")])
        if not out_path:
            return
        try:
            data, fw, fh, pf, mc = pct_build_bytes(rgba, w, h, self._collect_settings())
            with open(out_path, "wb") as f:
                f.write(data)
            messagebox.showinfo(
                "Exported",
                "Saved PCT (%s) to:\n%s\n\n%dx%d  format=0x%02X  mips=%d" % (
                    self.method.get(), out_path, fw, fh, pf, mc),
                parent=self.win)
        except Exception as e:
            messagebox.showerror("Write error", str(e), parent=self.win)


    def _reset_view(self, redraw=True):
        self._zoom = 1.0; self._pan_x = self._pan_y = 0.0
        if redraw: self._redraw()

    def _drag_start(self, e): self._drag = (e.x, e.y)
    def _drag_move(self, e):
        if self._drag is None: return
        self._pan_x += e.x - self._drag[0]
        self._pan_y += e.y - self._drag[1]
        self._drag = (e.x, e.y)
        self._redraw()
    def _drag_end(self, _e): self._drag = None

    def _on_scroll(self, e):
        factor = 1.1 if not (e.num == 5 or getattr(e, "delta", 0) < 0) else 1/1.1
        self._zoom = max(0.05, min(self._zoom * factor, 50.0))
        self._redraw()


    def _redraw(self):
        self.canvas.delete("all")
        if self._pil_img is None:
            w = self.canvas.winfo_width()  or 400
            h = self.canvas.winfo_height() or 400
            self.canvas.create_text(w//2, h//2,
                text="Open a .pct file or pick a TPL texture above.",
                fill="#555", font=(self._theme.get("font_family", "Consolas"), 11))
            return
        W = self.canvas.winfo_width()
        H = self.canvas.winfo_height()
        if W < 10:
            self.win.after(50, self._redraw); return

        base = min(W, H) - 40
        if base < 16: base = 16
        scale = (base / max(self._img_w, self._img_h)) * self._zoom
        dw = max(1, int(self._img_w * scale))
        dh = max(1, int(self._img_h * scale))
        try:
            disp = self._pil_img.resize((dw, dh), _PIL_NEAREST)
        except Exception:
            return
        self._photo = ImageTk.PhotoImage(disp)
        cx = W/2 + self._pan_x
        cy = H/2 + self._pan_y
        self.canvas.create_rectangle(cx-dw/2, cy-dh/2, cx+dw/2, cy+dh/2,
                                     outline="")
        self.canvas.create_image(cx, cy, image=self._photo)            


class ViewerApp:
    def __init__(self, root):
        self.root = root
        self.is_fullscreen  = False
        self.old_geometry   = self.root.geometry()
        self.root.bind("<q>",      self.toggle_fullscreen)
        self.root.bind("<Escape>", self.exit_fullscreen)
        self.root.title("Will Rock Format Parser")
        self.root.geometry("1366x768")
        self.root.minsize(800, 500)

        self.config          = load_config()
        self.tpl_dir         = self.config.get("tpl_dir", "")
        self.lg_dir          = self.config.get("lg_dir",  "")
        self.use_custom_dirs = self.config.get("use_custom_dirs", True)

        self.theme = dict(DEFAULT_THEME)
        self.theme.update(self.config.get("theme", {}))

        self.current_path       = ""
        self.output_lines       = []
        self._log_buffer        = []
        self.cached_data        = None
        self._parsed_uv_objects = []
        self.start_positions    = []
        self._snia_entries      = []
        self._f6_blocks         = []
        self._tpl_actors        = []
        self._tpl_anim          = None

        self.show_offsets  = tk.BooleanVar(value=False)
        self.file_mode     = tk.StringVar(value="TPL")
        self.show_vertices = tk.BooleanVar(value=True)
        self.show_faces    = tk.BooleanVar(value=True)
        self.show_uvs      = tk.BooleanVar(value=True)
        self.show_textures = tk.BooleanVar(value=True)
        self.show_snia     = tk.BooleanVar(value=True)
        self.show_sniapsh  = tk.BooleanVar(value=True)
        self.show_domain   = tk.BooleanVar(value=True)
        self.show_objects  = tk.BooleanVar(value=True)
        self.show_bounds   = tk.BooleanVar(value=True)
        self.show_lights   = tk.BooleanVar(value=True)
        self.show_music    = tk.BooleanVar(value=True)
        self.show_sellist  = tk.BooleanVar(value=True)
        self.show_tpllist  = tk.BooleanVar(value=True)
        self.show_seq      = tk.BooleanVar(value=True)
        self.infer_class   = tk.BooleanVar(value=True)
        self.show_f6       = tk.BooleanVar(value=True)
        self.show_lod      = tk.BooleanVar(value=True)

        self.max_vertices_printed = 100
        self.max_faces_printed    = 100
        self.max_uvs_printed      = 100

        self._apply_theme_to_root()
        self._build_ui()

        self._uv_tab = None
        self._3d_tab = None
        self._pct_tab = None

        self._flush_log()


    def _apply_theme_to_root(self):
        t = self.theme
        self.root.configure(bg=t.get("bg_main", "#1e1e1e"))

    def _apply_theme_everywhere(self):
        t  = self.theme
        ff = t.get("font_family",  "Consolas")
        fs = t.get("font_size",    10)
        fui= t.get("font_size_ui", 9)

        self.root.configure(bg=t.get("bg_main", "#1e1e1e"))

        self._top_frame.configure(bg=t.get("bg_main", "#1e1e1e"))
        for w in self._top_frame.winfo_children():
            try:
                w.configure(bg=t.get("bg_button", "#2d2d2d"), fg="white",
                            font=(ff, fui))
            except Exception: pass

        self._cfg_frame.configure(bg=t.get("bg_main", "#1e1e1e"))
        for w in self._cfg_frame.winfo_children():
            try:
                w.configure(bg=t.get("bg_main", "#1e1e1e"), fg=t.get("fg_text","#e6e6e6"),
                            font=(ff, fui), selectcolor="#333")
            except Exception: pass

        self.path_label.configure(
            bg=t.get("bg_main", "#1e1e1e"),
            fg=t.get("fg_label", "#cfcfcf"),
            font=(ff, fui))

        self.text.configure(
            bg=t.get("bg_text",  "#111111"),
            fg=t.get("fg_text",  "#e6e6e6"),
            font=(ff, fs))

        if self._uv_tab and self._uv_tab.win.winfo_exists():
            self._uv_tab.apply_theme(self.theme)
        if self._pct_tab and self._pct_tab.win.winfo_exists():
            self._pct_tab.apply_theme(self.theme)            
        if self._3d_tab and self._3d_tab.win.winfo_exists():
            texture_names = getattr(self, "_render_texture_names", None) or (scan_textures(self.cached_data)[0] or [])
            self._3d_tab.load_objects(self._parsed_uv_objects, texture_names,
                                      snia_entries=self._snia_entries)
            self._3d_tab.load_f6_blocks(self._f6_blocks)                         

    def _open_customize(self):
        UICustomizeDialog(self.root, self.theme, self._on_theme_applied)

    def _on_theme_applied(self, new_theme):
        self.theme = new_theme
        self.config["theme"] = new_theme
        save_config(self.config)
        self._apply_theme_everywhere()


    def _build_ui(self):
        t   = self.theme
        ff  = t.get("font_family",  "Consolas")
        fui = t.get("font_size_ui", 9)
        fs  = t.get("font_size",    10)
        bg  = t.get("bg_main",      "#1e1e1e")
        fg  = t.get("fg_text",      "#e6e6e6")
        fgl = t.get("fg_label",     "#cfcfcf")
        btn = t.get("bg_button",    "#2d2d2d")

        self._top_frame = tk.Frame(self.root, bg=bg)
        self._top_frame.pack(side=tk.TOP, fill=tk.X, padx=8, pady=8)
        top = self._top_frame

        for lbl, cmd, w, bg_b in [
            ("Open TPL",    lambda: self.open_file("TPL"),  14, btn),
            ("Open LG",     lambda: self.open_file("LG"),   14, btn),
            ("Save TXT",    self.save_txt,                  14, btn),
            ("Clear",       self.clear_output,              10, btn),
            ("Export OBJ",  self.export_to_obj,             12, "#1a3a2a"),
            ("Exit",        self.root.quit,                 10, "#4a1f1f"),
        ]:
            tk.Button(top, text=lbl, command=cmd, width=w,
                      bg=bg_b, fg="white", relief=tk.FLAT,
                      font=(ff, fui)).pack(side=tk.LEFT, padx=(0,6))

        for lbl, cmd, w, bg_b in [
            ("Retry Parse", self.retry_parse,      14, "#1f4a2a"),
            ("UV Viewer",   self.open_uv_tab,      14, "#2a3a4a"),
            ("3D Viewer",   self.open_3d_tab,      14, "#2a3a4a"),
            ("PCT Viewer",  self.open_pct_tab,     14, "#2a4a3a"),
            ("Customize",   self._open_customize,  14, "#3a2a4a"),
            ("Help",        self.show_help,         10, "#2a2a4a"),
        ]:
            btn = tk.Button(top, text=lbl, command=cmd, width=w,
                            bg=bg_b, fg="white", relief=tk.FLAT,
                            font=(ff, fui))
            if lbl == "Retry Parse":
                btn.bind("<Button-3>", self.reset_script)
            btn.pack(side=tk.RIGHT, padx=(6,0))               

        self._cfg_frame = tk.Frame(self.root, bg=bg)
        self._cfg_frame.pack(side=tk.TOP, fill=tk.X, padx=8)
        cfg = self._cfg_frame

        cfg_row1 = tk.Frame(cfg, bg=bg)
        cfg_row1.pack(fill=tk.X)
        
        self.checkbox_vars = [
            ("Vertices",          self.show_vertices),
            ("Faces",             self.show_faces),
            ("UVs",               self.show_uvs),
            ("Textures",          self.show_textures),
            ("SNIA",              self.show_snia),
            ("SNIA Psheet",       self.show_sniapsh),
            ("Offsets",           self.show_offsets),
            ("&Dom OBJs",         self.show_domain),
            ("Objects",           self.show_objects),
            ("Collision",         self.show_bounds),
            ("Lights",            self.show_lights),
            ("Music",             self.show_music),
            ("Tpl List",          self.show_tpllist),
            ("Selection List",    self.show_sellist),
            ("Anim SEQ",          self.show_seq),
            ("InC",               self.infer_class),
            ("F6 Blocks",         self.show_f6),
            ("LOD Test",          self.show_lod),
        ]
        
        for label, var in self.checkbox_vars:
            cb = tk.Checkbutton(cfg_row1, text=label, variable=var,
                                bg=bg, fg=fg, selectcolor="#333",
                                font=(ff, fui))
            cb.pack(side=tk.LEFT)
            cb.bind("<Button-3>", lambda e, cv=var: self.enable_only_checkbox(cv))

        self.path_label = tk.Label(self.root, text="No file loaded.",
                                   anchor="w", bg=bg, fg=fgl,
                                   font=(ff, fui))
        self.path_label.pack(fill=tk.X, padx=10, pady=(0,6))

        frame = tk.Frame(self.root, bg=bg)
        frame.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0,8))

        self.text = tk.Text(frame,
                            bg=t.get("bg_text", "#111111"),
                            fg=fg,
                            insertbackground="white",
                            font=(ff, fs))
        self.text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        scroll = tk.Scrollbar(frame, command=self.text.yview)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.text.config(yscrollcommand=scroll.set)

        self.root.bind("<o>",         lambda e: self.open_file())
        self.root.bind("<Control-s>", lambda e: self.save_txt())
        self.root.bind("<Control-l>", lambda e: self.clear_output())
        self.root.bind("<r>",         lambda e: self.retry_parse())


    def enable_only_checkbox(self, target_var):
        for _, var in self.checkbox_vars:
            var.set(False)
        target_var.set(True)

    def log(self, msg=""):
        self.output_lines.append(msg)
        self._log_buffer.append(msg)

    def _flush_log(self):
        if not self._log_buffer: 
            return
        self.text.insert("1.0", "\n".join(self._log_buffer) + "\n")
        self._log_buffer.clear()
        self.text.see("1.0")

    def clear_output(self):
        self.output_lines = []
        self._log_buffer  = []
        self.text.delete("1.0", tk.END)

    def resolve_tex_name(self, tex_id):
        textures, _ = scan_textures(self.cached_data)
        if not textures: return f"TEX[{tex_id}]"
        if 0 <= tex_id < len(textures): return textures[tex_id]
        return f"TEX[{tex_id}]"

    def is_lg(self):  return self.file_mode.get() == "LG"
    def is_tpl(self): return self.file_mode.get() == "TPL"

    def enable_snia(self):    return self.is_lg() and self.show_snia.get()
    def enable_sniapsh(self): return self.is_lg() and self.show_sniapsh.get()
    def enable_bounds(self):  return self.is_lg() and self.show_bounds.get()
    def enable_domain(self):  return self.is_lg() and self.show_domain.get()
    def enable_lights(self):  return self.is_lg() and self.show_lights.get()
    def enable_music(self):   return self.is_lg() and self.show_music.get()
    def enable_tpllist(self): return self.is_lg() and self.show_tpllist.get()
    def enable_sellist(self): return self.is_lg() and self.show_sellist.get()
    def enable_f6(self):      return self.show_f6.get()

    def toggle_fullscreen(self, event=None):
        self.is_fullscreen = not self.is_fullscreen
        if self.is_fullscreen:
            self.old_geometry = self.root.geometry()
            self.root.attributes("-fullscreen", True)
        else:
            self.root.attributes("-fullscreen", False)
            self.root.geometry(self.old_geometry)

    def exit_fullscreen(self, event=None):
        self.is_fullscreen = False
        self.root.attributes("-fullscreen", False)
        self.root.geometry(self.old_geometry)

    def open_uv_tab(self):
        if not self.cached_data:
            messagebox.showinfo("UV Layout", "Open a file first."); return
        if self._uv_tab is None or not self._uv_tab.win.winfo_exists():
            self._uv_tab = UVTextureTab(self.root, theme=self.theme)
        else:
            self._uv_tab.win.lift()
        if self._parsed_uv_objects:
            self._uv_tab.load_objects(self._parsed_uv_objects)
        else:
            messagebox.showinfo("UV Layout",
                "No UV data parsed yet.\n"
                "Enable UVs checkbox and parse the file first.")

    def open_3d_tab(self):
        if not self.cached_data:
            messagebox.showinfo("3D Viewer", "Open a file first."); return
        if self._3d_tab is None or not self._3d_tab.win.winfo_exists():
            self._3d_tab = ModelViewer3D(self.root, theme=self.theme)
            self._3d_tab._current_filename = os.path.basename(self.current_path)
        else:
            self._3d_tab.win.lift()
        if self._parsed_uv_objects:
            texture_names = getattr(self, "_render_texture_names", None) or (scan_textures(self.cached_data)[0] or [])
            self._3d_tab.start_positions = list(self.start_positions)
            self._3d_tab.load_objects(self._parsed_uv_objects, texture_names,
                                      snia_entries=self._snia_entries)
            self._3d_tab.load_f6_blocks(self._f6_blocks)
            self._3d_tab.set_animation(self._tpl_anim)
        else:
            messagebox.showinfo("3D Viewer",
                "No geometry parsed yet.\nParse the file first.")
                
    def open_pct_tab(self):
        if self._pct_tab is None or not self._pct_tab.win.winfo_exists():
            tex_cache = build_texture_cache_pct(
                r"C:\Program Files (x86)\Ubi Soft\Saber Interactive\Will Rock\textures"
            )
            self._pct_tab = PCTViewer(self.root, theme=self.theme,
                                      texture_cache=tex_cache)
        else:
            self._pct_tab.win.lift()
        if self.cached_data:
            names = scan_textures(self.cached_data)[0] or []
            self._pct_tab.load_texture_list(names)
            
    def export_to_obj(self):
        if not self.cached_data:
            messagebox.showinfo("Export OBJ", "Open a file first.")
            return
        
        if not self._parsed_uv_objects:
            messagebox.showinfo("Export OBJ", "No geometry parsed yet. Parse the file first.")
            return
        
        path = filedialog.asksaveasfilename(
            defaultextension=".obj",
            initialfile="exported_model.obj",
            filetypes=[("OBJ files", "*.obj"), ("All files", "*.*")]
        )
        if not path:
            return
        
        try:
            obj_lines = []
            obj_lines.append("# Exported from Will Rock Modding Tool")
            obj_lines.append("#")
            
            if self.show_domain.get() and self.show_objects.get():
                objects_to_export = self._parsed_uv_objects
            elif self.show_domain.get():
                objects_to_export = [o for o in self._parsed_uv_objects if o.get("name", "").startswith("&dom_")]
            else:
                objects_to_export = [o for o in self._parsed_uv_objects if not o.get("name", "").startswith("&dom_")]
            
            if not objects_to_export:
                messagebox.showinfo("Export OBJ", "No objects to export (check your visibility settings).")
                return
            
            vert_offset = 1
            uv_offset = 1
            
            all_verts = []
            all_uvs = []
            object_face_data = []
            
            for obj in objects_to_export:
                verts = obj.get("verts", [])
                uv_points = obj.get("uv_points", [])
                faces = obj.get("faces", [])
                name = obj.get("name", "unnamed")
                
                obj_lines.append(f"o {name}")
                
                for v in verts:
                    all_verts.append(v)
                    obj_lines.append(f"v {v[0]:.6f} {v[1]:.6f} {v[2]:.6f}")
                
                for uv in uv_points:
                    all_uvs.append(uv)
                    obj_lines.append(f"vt {uv[0]:.6f} {uv[1]:.6f}")
                
                face_entries = []
                face_uvs = obj.get("face_uvs", [])
                for i, f in enumerate(faces):
                    v0, v1, v2 = f[0] + vert_offset, f[1] + vert_offset, f[2] + vert_offset
                    
                    if i < len(face_uvs) and face_uvs[i] is not None:
                        uv0, uv1, uv2 = face_uvs[i]
                        if uv0 is not None and uv0 >= 0:
                            uv0 += uv_offset
                            uv1 += uv_offset
                            uv2 += uv_offset
                            face_entries.append((v0, v1, v2, uv0, uv1, uv2))
                        else:
                            face_entries.append((v0, v1, v2, None, None, None))
                    else:
                        face_entries.append((v0, v1, v2, None, None, None))
                
                object_face_data.append((name, face_entries))
                
                vert_offset += len(verts)
                uv_offset += len(uv_points)
            
            for name, face_entries in object_face_data:
                obj_lines.append(f"g {name}")
                for v0, v1, v2, uv0, uv1, uv2 in face_entries:
                    if uv0 is not None:
                        obj_lines.append(f"f {v0}/{uv0} {v1}/{uv1} {v2}/{uv2}")
                    else:
                        obj_lines.append(f"f {v0} {v1} {v2}")
            
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(obj_lines))
            
            texture_names = scan_textures(self.cached_data)[0] or []
            if texture_names:
                mtl_path = os.path.splitext(path)[0] + ".mtl"
                with open(mtl_path, "w", encoding="utf-8") as f:
                    f.write("# Material file for exported model\n")
                    f.write("\n")
                    for i, tex_name in enumerate(texture_names):
                        f.write(f"newmtl material_{i}\n")
                        f.write(f"map_Kd {tex_name}\n")
                        f.write("\n")
            
            messagebox.showinfo("Export OBJ", f"Successfully exported to:\n{path}")
            
        except Exception as e:
            messagebox.showerror("Export OBJ Error", str(e))   

    def print_tpl_header(self, data):
        n = len(data)
        
        root_pos = data.find(b"\xE4\x02")
        if root_pos == -1:
            self.log("  (no E4 02 ROOT chunk found)")
            return None, None
        
        root_end = u32(data, root_pos + 2)
        if root_end is None:
            self.log("  (failed to read ROOT end_offset)")
            return None, None
        
        if root_end == 0:
            if self.show_offsets.get():
                self.log("  ROOT   @0x%04X  end=None  (file size: None)" % root_pos)
            else:
                self.log("  File size: None")
        else:
            if self.show_offsets.get():
                self.log("  ROOT   @0x%04X  end=0x%04X  (file size: %d bytes)" % (
                    root_pos, root_end, root_end))
            else:
                self.log("  File size: %d bytes" % root_end)
        
        search_start = root_pos + 6
        search_end = min(n, search_start + 10)
        lpta_pos = data.find(b"\xE5\x02", search_start, search_end)
        
        if lpta_pos == -1:
            self.log("  (no E5 02 LPTA header found near ROOT)")
            return None, None
        
        lpta_end = u32(data, lpta_pos + 2)
        if lpta_end is None:
            self.log("  (failed to read LPTA end_offset)")
            return None, None
        
        display_end = lpta_end
        if lpta_end == 0:
            lpta_end = n
        
        lpta_payload_start = lpta_pos + 6
        
        pos = lpta_payload_start + 4
        
        name = ""
        while pos < lpta_end and pos < n:
            if data[pos] == 0:
                pos += 1
                break
            if 32 <= data[pos] <= 126:
                name += chr(data[pos])
            pos += 1
        
        class_name = ""
        while pos < lpta_end and pos < n:
            if data[pos] == 0:
                pos += 1
                break
            if 32 <= data[pos] <= 126:
                class_name += chr(data[pos])
            pos += 1
        
        if self.show_offsets.get():
            if display_end == 0:
                self.log("  LPTA   @0x%04X  end=None" % lpta_pos)
            else:
                self.log("  LPTA   @0x%04X  end=0x%04X" % (lpta_pos, display_end))
        self.log("    Name:  %s" % name)
        self.log("    Class: %s" % class_name)
        
        if self.show_offsets.get():
            raw = data[lpta_payload_start:min(n, lpta_payload_start + 64)]
            ascii_view = "".join(chr(b) if 32 <= b <= 126 else "." for b in raw)
            self.log("    LPTA raw: " + " ".join(f"{b:02X}" for b in raw))
            self.log("    LPTA ascii: %s" % ascii_view)
        
        return name, class_name

    def _parse_tpl_animation(self, data):
        self._tpl_anim = None
        if not self.is_tpl():
            return
        try:
            if wranim.has_animation(data):
                self._tpl_anim = wranim.TplAnimation(data)
        except Exception as exc:
            self.log("  (animation parse failed: %s)" % exc)
            self._tpl_anim = None
        try:
            s = wranim.summary(data)
        except Exception:
            s = None
        self.log(_fmt_section("ANIMATION"))
        if not s:
            self.log("  (no animation track)")
        else:
            self.log("  Nodes      : %d" % s["node_count"])
            self.log("  Frames     : %d  (%.0f..%.0f)" % (
                s["frame_count"], s["frame_min"], s["frame_max"]))
            self.log("  Pos tracks : %d   Rot tracks : %d   Scale tracks : %d" % (
                s["pos_tracks"], s["rot_tracks"], s["scale_tracks"]))
            if s["skin_verts"]:
                self.log("  Skin       : %d verts, %d weight pairs" % (
                    s["skin_verts"], s["skin_pairs"]))
            mapped = sum(1 for v in self._tpl_anim.key_to_node.values()
                         if v is not None) if self._tpl_anim else 0
            self.log("  Mapped     : %d / %d keys -> nodes" % (
                mapped, len(self._tpl_anim.keys) if self._tpl_anim else 0))
        self.log("")    
                
    def extract_f6_blocks(self, data):
        n = len(data)
        out = []
        i = 0
        while True:
            i = data.find(TAG_NAME_ANCHOR, i)
            if i == -1:
                break

            name_start = i + 6
            nul = data.find(b"\x00", name_start, min(n, name_start + 256))
            if nul == -1:
                i += 2
                continue

            name  = data[name_start:nul].decode("ascii", errors="ignore").strip()
            after = nul + 1

            if data[after:after + 2] != TAG_NAME_PAD:
                i = nul + 1
                continue

            f6_id  = u16(data, after + 6)

            next_f4 = data.find(TAG_NAME_ANCHOR, after + 8)
            end_01  = data.find(TAG_CHUNK_END,   after + 8)
            bound = n
            for cand in (next_f4, end_01):
                if cand != -1:
                    bound = min(bound, cand)

            parent = None
            fc = data.find(b"\xFC\x00", after + 8, bound)
            if fc != -1:
                parent = u32(data, fc + 6)
                if parent == 0xFFFFFFFF:
                    parent = -1

            pos = None
            f9 = data.find(b"\xF9\x00", after + 8, bound)
            if f9 != -1:
                tx_off = f9 + 6 + 48
                if tx_off + 12 <= n:
                    px, py, pz = _S_F3.unpack_from(data, tx_off)
                    pos = (px, py, pz)

            out.append({"offset": after, "name": name, "id": f6_id,
                        "parent": parent, "pos": pos})
            i = nul + 1

        return out          

    def open_file(self, forced_mode=None):
        mode = forced_mode or self.file_mode.get()
        self.file_mode.set(mode)

        use_saved    = self.config.get("use_custom_dirs", True)
        initial_dir  = (self.lg_dir  if mode == "LG"  else self.tpl_dir) if use_saved else ""
        types        = [("LG files",  "*.lg")] if mode == "LG" else [("TPL files", "*.tpl")]

        path = filedialog.askopenfilename(initialdir=initial_dir, filetypes=types)
        if not path: return

        folder = os.path.dirname(path)
        if mode == "LG":
            self.lg_dir  = folder; self.config["lg_dir"]  = folder
        else:
            self.tpl_dir = folder; self.config["tpl_dir"] = folder

        try:
            with open(path, "rb") as f:
                self.cached_data = f.read()
        except OSError as e:
            messagebox.showerror("Open failed", str(e)); return

        self.current_path = path
        self.path_label.config(text=path)
        save_config(self.config)
        self.run_parse()

    def run_parse(self):
        data = self.cached_data
        if not data: return

        t0 = time.perf_counter()
        tpl_mode = detect_face_type(data)[0]

        self.text.delete("1.0", tk.END)
        self.output_lines       = []
        self._log_buffer        = []
        self._parsed_uv_objects = []
        self._snia_entries      = []
        self._f6_blocks         = []
        self._tpl_actors        = []
        self._tpl_anim          = None

        if self.is_tpl():
            self.log(_fmt_section("TPL FILE"))
            _fn = os.path.basename(self.current_path).lower()
            if _fn == "pod_enzyme_tt.tpl":
                tpl_mode = 3

            _mode_lbl = {1: "06 01", 2: "FE 00", 3: "F2 00 (dev/uncompiled)"}.get(tpl_mode, "06 01")
            self.log("  Mode   : %s" % _mode_lbl)
            self.log("")
            self.log(_fmt_section("HEADER"))
            self.print_tpl_header(data)
            self.log("")

            if wrui.is_ui_tpl(data):
                try:
                    _ui = wrui.parse_ui(data)
                    self.log(_fmt_section("UI TEMPLATE"))
                    for _line in wrui.ui_report_lines(
                            _ui,
                            max_tree=getattr(self, "max_faces_printed", 400) or 400,
                            show_props=True,
                            show_textures=self.show_textures.get()):
                        self.log(_line)
                    self._flush_log()
                except Exception as _e:
                    self.log("  (UI parse error: %s)" % _e)
                    self.log("")

        else:
            self.log(_fmt_section("LG LEVEL"))
            self.log("  File   : %s" % os.path.basename(self.current_path))
            self.log("")

        if self.show_textures.get():
            self.log(_fmt_section("TEXTURES"))
            textures, lightmaps = scan_textures(data)
            if textures is None:
                self.log("  (no texture block found)")
            else:
                self.log("  Count  : %d" % len(textures))
                self.log(_SEP_MINOR)
                if len(textures) == 1:
                    self.log("  TEX    : %s" % textures[0])
                else:
                    for i, tn in enumerate(textures):
                        self.log(_fmt_tex(i, tn))
                if lightmaps:
                    self.log("")
                    self.log("  -- lightmap textures --")
                    for i, lm in enumerate(lightmaps):
                        self.log("  LM[%d]  %s" % (i, lm))
            self.log("")

        if self.enable_bounds():
            self.log(_fmt_section("LG COLLISION"))
            bounds = find_bounds(data)
            if bounds is None:
                self.log("  (no LG collision block found)")
            else:
                _, (Ax, Ay, Az), (Bx, By, Bz) = bounds
                self.log("  A  =  %s" % _fmt_vec3(Ax, Ay, Az))
                self.log("  B  =  %s" % _fmt_vec3(Bx, By, Bz))
            self.log("")

        objects = find_objects(data)

        self._tpl_actors  = wrtpl.extract_tpl_actors(data) if self.is_lg() else []
        wrtpl.link_actor_placements(data, self._tpl_actors)
        _actor_ranges = wrtpl.actor_span_ranges(self._tpl_actors)
        if _actor_ranges:
            objects = [o for o in objects
                       if not wrtpl.offset_in_actor(o[0], _actor_ranges)]

        offsets      = [o[0] for o in objects]
        next_offsets = offsets[1:] + [len(data)]
        objects_b    = [(o[0], o[1], o[2], b) for o, b in zip(objects, next_offsets)]

        domain_objs, level_objs = [], []
        for obj in objects_b:
            if self.enable_domain() and is_domain_object(obj[1]):
                domain_objs.append(obj)
            else:
                level_objs.append(obj)

        self.log(_fmt_section("OBJECTS"))
        self.log("  Total found: %d" % len(objects))
        self.log("")

        obj_list = []
        if self.show_domain.get():
            obj_list += domain_objs
        if self.show_objects.get():
            obj_list += level_objs

        _reg_textures = scan_textures(data)[0] or []
        if ENABLE_LIGHTMAPS and self.is_lg():
            _lm_index_map, _lm_names = wrlightmap.scan_lightmaps(data)
        else:
            _lm_index_map, _lm_names = {}, []
        self._lightmap_names       = _lm_names
        self._render_texture_names = list(_reg_textures) + list(_lm_names)

        for obj_off, name, f1, block_end in obj_list:
            if is_ignored_name(name):
                continue
            if is_domain_object(name) and not self.show_domain.get():
                continue

            verts = extract_vertices(data, f1)
            nv    = len(verts)

            obj_tpl_mode = detect_obj_face_type(data, f1, block_end)

            if nv:
                faces, uvs, face_off, count_off, max_uv, face_chunk_size, _, tex_ids, last_face_p, lm_uvs =\
                    extract_faces(data, f1, block_end, nv, obj_tpl_mode)
            else:
                faces = []
                uvs = []
                face_off = count_off = None
                max_uv = 0
                face_chunk_size = None
                tex_ids = []
                last_face_p = -1
                lm_uvs = []

            split_tex_ids = set()
            lightmap_id_from_split = None
            if obj_tpl_mode == 1 and nv and faces:
                tex_names_all = scan_textures(data)[0] or []
                ranges = extract_split_face_ranges(
                    data, f1, block_end, len(faces), len(tex_names_all))
                for base, run, tid, lm_tid in ranges:
                    if tid is not None:
                        split_tex_ids.add(tid)
                        for fi in range(base, min(base + run, len(faces))):
                            a, b, c = faces[fi][0], faces[fi][1], faces[fi][2]
                            faces[fi] = (a, b, c, tid)
                    if lm_tid is not None and lightmap_id_from_split is None:
                        lightmap_id_from_split = lm_tid

            uv_points, uv_offset, uv_count_offset = extract_uv_points(
                data, f1, block_end, obj_tpl_mode, max_uv, last_face_p)

            global_tex_id = None
            if obj_tpl_mode == 1 and uv_offset is not None:
                tex_id, _ = extract_texture_assignment(data, uv_offset, block_end, radius=2048)
                if tex_id is not None and tex_id >= 0:
                    global_tex_id = tex_id

            domain_scripts = []
            if self.show_domain.get() and is_domain_object(name):
                domain_scripts = extract_domain_scripts(data, f1, block_end)

            lightmap_name = None
            lightmap_render_id = None
            lightmap_face_uvs = None
            lightmap_uv_points = None
            if ENABLE_LIGHTMAPS and _lm_index_map:
                _lm_tex_idx, _lm_name = wrlightmap.object_lightmap(
                    data, obj_off, block_end, _lm_index_map, len(_reg_textures))
                if _lm_name is not None and _lm_name in _lm_names:
                    lightmap_name      = _lm_name
                    lightmap_render_id = len(_reg_textures) + _lm_names.index(_lm_name)
                    lightmap_face_uvs  = lm_uvs
                    lightmap_uv_points = wrlightmap.lightmap_uv_pool(
                        data, obj_off, block_end)

            self._parsed_uv_objects.append({
                "name":               name,
                "verts":              verts,
                "faces":              faces,
                "uv_points":          uv_points,
                "face_uvs":           uvs,
                "uv_offset":          uv_offset,
                "uv_count_offset":    uv_count_offset,
                "tex_ids":            tex_ids,
                "split_tex_ids":      split_tex_ids,
                "global_tex_id":      global_tex_id,
                "obj_start_offset":   obj_off,
                "lightmap_name":      lightmap_name,        
                "lightmap_render_id": lightmap_render_id,   
                "lightmap_face_uvs":  lightmap_face_uvs,    
                "lightmap_uv_points": lightmap_uv_points,   
            })

            show_v = self.show_vertices.get() or self.show_faces.get() or self.show_uvs.get()
            show_f = self.show_faces.get() or self.show_uvs.get()
            show_u = self.show_uvs.get()

            self.print_object(
                name,
                verts     if show_v else [],
                faces     if show_f else [],
                uvs       if show_u else [],
                uv_points if show_u else [],
                domain_scripts,
                obj_off, f1, face_off, count_off,
                uv_offset, uv_count_offset,
                data, face_chunk_size, split_tex_ids,
                global_tex_id,
            )
            
        for actor in getattr(self, "_tpl_actors", []):
            a_start = actor["e4_offset"]
            a_end   = actor["end_offset"]
            placement = actor.get("placement")
            
            _actor_tex = scan_textures(data[a_start:a_end])[0] or []
            _actor_tex_base = len(self._render_texture_names)
            if _actor_tex:
                self._render_texture_names.extend(_actor_tex)

            a_nodes = wrtpl.parse_actor_nodes(data, a_start, a_end)

            a_objs = [o for o in find_objects(data) if a_start <= o[0] < a_end]
            a_offsets = [o[0] for o in a_objs]
            a_next    = a_offsets[1:] + [a_end]
            a_objs_b  = [(o[0], o[1], o[2], b) for o, b in zip(a_objs, a_next)]

            actor_parsed = []
            for obj_off, oname, f1, block_end in a_objs_b:
                if is_ignored_name(oname):
                    continue
                verts = extract_vertices(data, f1)
                nv    = len(verts)
                otpl  = detect_obj_face_type(data, f1, block_end)
                if nv:
                    faces, uvs, face_off, count_off, max_uv, fcs, _, tex_ids, last_p, lm_uvs =\
                        extract_faces(data, f1, block_end, nv, otpl)
                else:
                    faces = uvs = []; face_off = count_off = None
                    max_uv = 0; tex_ids = []; last_p = -1; lm_uvs = []
                uv_points, uv_off, uv_cnt_off = extract_uv_points(
                    data, f1, block_end, otpl, max_uv, last_p)

                global_tex_id = None
                if otpl == 1 and uv_off is not None:
                    tid, _ = extract_texture_assignment(data, uv_off, block_end, radius=2048)
                    if tid is not None and tid >= 0:
                        global_tex_id = tid + _actor_tex_base
                faces = [(f[0], f[1], f[2],
                          (f[3] + _actor_tex_base) if (len(f) > 3 and f[3] is not None and f[3] >= 0)
                          else (f[3] if len(f) > 3 else None))
                         for f in faces]

                split_tex_ids = set()
                if otpl == 1 and nv and faces:
                    _tex_names_all = scan_textures(data)[0] or []
                    ranges = extract_split_face_ranges(
                        data, f1, block_end, len(faces), len(_tex_names_all))
                    for base, run, tid, lm_tid in ranges:
                        if tid is not None:
                            split_tex_ids.add(tid)
                            for fi in range(base, min(base + run, len(faces))):
                                a, b, c = faces[fi][0], faces[fi][1], faces[fi][2]
                                faces[fi] = (a, b, c, tid)

                a_lightmap_name      = None
                a_lightmap_render_id = None
                a_lightmap_face_uvs  = None
                a_lightmap_uv_points = None
                if ENABLE_LIGHTMAPS and _lm_index_map:
                    _a_lm_idx, _a_lm_name = wrlightmap.object_lightmap(
                        data, obj_off, block_end, _lm_index_map, len(_reg_textures))
                    if _a_lm_name is not None and _a_lm_name in _lm_names:
                        a_lightmap_name      = _a_lm_name
                        a_lightmap_render_id = len(_reg_textures) + _lm_names.index(_a_lm_name)
                        a_lightmap_face_uvs  = lm_uvs
                        a_lightmap_uv_points = wrlightmap.lightmap_uv_pool(
                            data, obj_off, block_end)

                actor_parsed.append({
                    "name":               "%s::%s" % (actor["name"], oname),
                    "verts":              verts,
                    "faces":              faces,
                    "uv_points":          uv_points,
                    "face_uvs":           uvs,
                    "uv_offset":          uv_off,
                    "uv_count_offset":    uv_cnt_off,
                    "tex_ids":            tex_ids,
                    "split_tex_ids":      split_tex_ids,
                    "global_tex_id":      global_tex_id,
                    "obj_start_offset":   obj_off,
                    "actor_name":         actor["name"],
                    "actor_class":        actor["class"],
                    "lightmap_name":      a_lightmap_name,
                    "lightmap_render_id": a_lightmap_render_id,
                    "lightmap_face_uvs":  a_lightmap_face_uvs,
                    "lightmap_uv_points": a_lightmap_uv_points,
                })

            wrtpl.place_actor_objects(actor_parsed, placement, nodes=a_nodes)

            self._parsed_uv_objects.extend(actor_parsed)

        _sc, _sa, _ = parse_lg_snia(data)
        if _sa:
            wrplace.apply_snia_placement(self._parsed_uv_objects, _sa)

        if ENABLE_SNIA_CLASSES and self.is_lg() and _sa:
            self._ground_tris = wrclass.build_ground_tris(self._parsed_uv_objects)
            self._snia_pos_index = {}
            for _e in _sa:
                for _k in ((_e.get("name") or ""), (_e.get("instance") or "")):
                    _k = clean_snia_name(_k).strip().lower()
                    if _k and _k not in self._snia_pos_index:
                        self._snia_pos_index[_k] = _e["pos"]

            self._trampoline_arcs = []
            for _e in _sa:
                _ttgt, _th = wrclass.parse_trampoline_target(_e.get("scripts"))
                if not _ttgt:
                    continue
                _tgp = self._snia_pos_index.get(clean_snia_name(_ttgt).strip().lower())
                if _tgp is None:
                    continue
                self._trampoline_arcs.append(
                    wrclass.parabola_points(_e["pos"], _tgp, arc=_th, segments=40))

            global _LAST_FOG_PARAMS
            _fogp = wrclass.parse_fog(data)
            _LAST_FOG_PARAMS = _fogp
            if _fogp:
                for _o in self._parsed_uv_objects:
                    _onm = (_o.get("name") or "").lower()
                    if "fog" in _onm and wrplace.is_domain_object(_onm):
                        _o["fog_params"] = _fogp
                        break

            _snia_by_inst = {}
            for _e in _sa:
                for _k in ((_e.get("instance") or ""),
                           (_e.get("third") or ""),
                           (_e.get("name") or "")):
                    _k = _k.strip().lower()
                    if _k and _k not in _snia_by_inst:
                        _snia_by_inst[_k] = _e

            _actors_by_inst = {}
            for _actor in getattr(self, "_tpl_actors", []):
                inst = (_actor.get("name") or "").strip().lower()
                if inst:
                    _actors_by_inst[inst] = _actor

            for _actor in getattr(self, "_tpl_actors", []):
                _inst = (_actor.get("name") or "").strip().lower()
                if not _inst:
                    continue
                _snia_e = _snia_by_inst.get(_inst)
                if _snia_e is None:
                    continue

                _cls = wrclass.classify_snia(_snia_e)

                _actor_objs = [
                    o for o in self._parsed_uv_objects
                    if o.get("actor_name", "").lower() == _inst
                ]

                if not _actor_objs:
                    continue

                if _cls["scale"] is not None:
                    _grp_pivot = wrclass.group_center([_o["verts"] for _o in _actor_objs])
                    _scaled = wrclass.scale_group_about_pivot(
                        [_o["verts"] for _o in _actor_objs], _cls["scale"], _grp_pivot)
                    for _o, _sv in zip(_actor_objs, _scaled):
                        _o["verts"] = _sv

                for _o in _actor_objs:
                    _o["snia_class"] = _cls
                    _o["frame_anim"] = _cls["frame_anim"]

                if _cls["show_tpl"]:
                    _tpl_name = _cls["tpl_name"]
                    if not _tpl_name:
                        continue

                    _path = None
                    if self.tpl_dir and os.path.isdir(self.tpl_dir):
                        for _fn in os.listdir(self.tpl_dir):
                            if _fn.lower() == (_tpl_name.lower() + ".tpl"):
                                _path = os.path.join(self.tpl_dir, _fn)
                                break

                    if not _path or not os.path.exists(_path):
                        self.log("  (class show-tpl: %s.tpl not found in tpl_dir)" % _tpl_name)
                        continue

                    try:
                        with open(_path, "rb") as _f:
                            _tdata = _f.read()
                    except OSError:
                        continue

                    _tpl_name_inst = (_snia_e.get("instance") or "").strip()
                    _item_script = ""
                    if _tpl_name_inst and self.tpl_dir:
                        _tpl_path = os.path.join(self.tpl_dir, _tpl_name_inst + ".tpl")
                        if not os.path.isfile(_tpl_path):
                            _lc = (_tpl_name_inst + ".tpl").lower()
                            try:
                                for _fn in os.listdir(self.tpl_dir):
                                    if _fn.lower() == _lc:
                                        _tpl_path = os.path.join(self.tpl_dir, _fn)
                                        break
                            except OSError:
                                pass
                        if os.path.isfile(_tpl_path):
                            try:
                                with open(_tpl_path, "rb") as _f:
                                    _tdata = _f.read()
                                _item_script = extract_tpl_script(_tdata)
                            except OSError:
                                _item_script = ""

                    _item_scale = wrclass.parse_anim_prop_scale([_item_script]) if _item_script else None
                    _item_props = wrclass.parse_item_props([_item_script]) if _item_script else None
                    if _item_props is None and _tpl_name_inst.lower().startswith("item_"):
                        _item_props = wrclass.default_item_props()
                    _eff_scale = _item_scale if _item_scale is not None else _cls.get("scale")

                    self.log("  [show-tpl] %s scale=%s bob=%s"
                             % (_tpl_name_inst, _eff_scale, bool(_item_props)))

                    if _eff_scale and abs(_eff_scale - 1.0) > 1e-6:
                        _grp_pivot = wrclass.group_center([_o["verts"] for _o in _actor_objs])
                        _scaled = wrclass.scale_group_about_pivot(
                            [_o["verts"] for _o in _actor_objs], _eff_scale, _grp_pivot)
                        for _o, _sv in zip(_actor_objs, _scaled):
                            _o["verts"] = _sv
                    for _o in _actor_objs:
                        if _item_props is not None:
                            _o["item_bob"] = _item_props

                    _item_tex, _item_lm = scan_textures(_tdata)
                    _item_tex = _item_tex or []
                    _tex_base = len(self._render_texture_names)
                    if _item_tex:
                        self._render_texture_names.extend(_item_tex)

                    _tobjs = find_objects(_tdata)
                    _toff = [o[0] for o in _tobjs]
                    _tnext = _toff[1:] + [len(_tdata)]
                    _tobjs_b = [(o[0], o[1], o[2], b) for o, b in zip(_tobjs, _tnext)]

                    _placed = []
                    for _oo, _onm, _f1, _bend in _tobjs_b:
                        if is_ignored_name(_onm):
                            continue
                        _vv = extract_vertices(_tdata, _f1)
                        if not _vv:
                            continue
                        _otpl = detect_obj_face_type(_tdata, _f1, _bend)
                        _ff, _uu, _fo, _co, _mx, _fcs, _n, _tids, _lp, _lmu =\
                            extract_faces(_tdata, _f1, _bend, len(_vv), _otpl)

                        _split_tex = set()
                        if _otpl == 1 and _vv and _ff:
                            _tex_all = _item_tex if _item_tex else (scan_textures(_tdata)[0] or [])
                            _ranges = extract_split_face_ranges(
                                _tdata, _f1, _bend, len(_ff), len(_tex_all))
                            for _rb, _rr, _rtid, _rlm in _ranges:
                                if _rtid is not None:
                                    _split_tex.add(_rtid)
                                    for _fi in range(_rb, min(_rb + _rr, len(_ff))):
                                        _fa, _fb, _fc = _ff[_fi][0], _ff[_fi][1], _ff[_fi][2]
                                        _ff[_fi] = (_fa, _fb, _fc, _rtid)

                        _uvp, _uvo, _uvc = extract_uv_points(
                            _tdata, _f1, _bend, _otpl, _mx, _lp)
                        _gid = None
                        if _otpl == 1 and _uvo is not None:
                            _tid, _ = extract_texture_assignment(_tdata, _uvo, _bend, radius=2048)
                            if _tid is not None and _tid >= 0:
                                _gid = _tid

                        if _gid is not None:
                            _gid = _gid + _tex_base
                        _ff = [(f[0], f[1], f[2],
                                (f[3] + _tex_base) if (len(f) > 3 and f[3] is not None and f[3] >= 0)
                                else (f[3] if len(f) > 3 else None))
                               for f in _ff]
                        _split_tex = {t + _tex_base for t in _split_tex}

                        _placed.append({
                            "name": "%s::%s" % (_cls["tpl_name"], _onm),
                            "verts": _vv,
                            "faces": _ff,
                            "uv_points": _uvp,
                            "face_uvs": _uu,
                            "global_tex_id": _gid,
                            "split_tex_ids": _split_tex,
                            "tex_ids": _tids,
                            "obj_start_offset": _oo,
                            "lightmap_name": None,
                            "lightmap_render_id": None,
                            "lightmap_face_uvs": None,
                            "lightmap_uv_points": None,
                            "snia_class": _cls,
                            "frame_anim": _cls["frame_anim"],
                            "actor_name": _cls["tpl_name"],
                            "actor_class": _snia_e.get("third") or "",
                        })

                    _pos = _snia_e["pos"]
                    _rot = _snia_e.get("rotation")
                    _matrix = _snia_e.get("matrix")
                    if _matrix:
                        _new_vlists = wrclass.place_item_objects_matrix(
                            [_o["verts"] for _o in _placed],
                            _matrix, pre_scale=_eff_scale)
                    else:
                        _place_scale = wrclass.resolve_item_scale(
                            _eff_scale, None, _snia_e.get("scale"))
                        _new_vlists = wrclass.place_item_objects(
                            [_o["verts"] for _o in _placed],
                            scale=_place_scale, rot=_rot, pos=_pos)
                    for _o, _nv in zip(_placed, _new_vlists):
                        _o["verts"] = _nv

                    _ipg = wrclass.item_place_ground_flag(_snia_e.get("scripts"), _item_props)
                    _on_ground = (_ipg is not False)
                    if (ENABLE_ITEM_GROUND_SNAP and _on_ground
                            and (_cls["tpl_name"] or "").lower().startswith("item_")):
                        _snapped = wrclass.snap_item_vlists(
                            [_o["verts"] for _o in _placed], _pos, _item_props, _ipg,
                            getattr(self, "_ground_tris", None),
                            getattr(self, "_trampoline_arcs", None),
                            min_drop=ITEM_AIR_MIN_DROP, arc_dist=ITEM_AIR_ARC_DIST)
                        for _o, _sv in zip(_placed, _snapped):
                            _o["verts"] = _sv

                    self._parsed_uv_objects.extend(_placed)
                    self.log("  (loaded show-tpl: %s -> %s at pos %s  via=%s ground=%s)" % (
                        _cls["tpl_name"], _snia_e.get("third") or "", _snia_e["pos"],
                        "matrix" if _matrix else "pos/rot", _on_ground
                    ))

        tpl_entries = extract_tpl_entries(data)
        
        if ENABLE_SNIA_CLASSES and self.is_lg() and _sa:
            _ext_cache = {}

            for _e in _sa:
                _name_tpl = (_e.get("instance") or "").strip()
                if not _name_tpl:
                    continue
                _cls = wrclass.classify_snia(_e)
                if not _cls["show_tpl"] or not _cls["tpl_name"]:
                    continue
                _inst_key = (_e.get("name") or "").strip().lower()
                if any((_a.get("name") or "").strip().lower() == _inst_key
                       for _a in getattr(self, "_tpl_actors", [])):
                    continue

                _path = None
                if self.tpl_dir and os.path.isdir(self.tpl_dir):
                    _want = (_name_tpl.lower() + ".tpl")
                    for _fn in os.listdir(self.tpl_dir):
                        if _fn.lower() == _want:
                            _path = os.path.join(self.tpl_dir, _fn)
                            break
                if not _path or not os.path.exists(_path):
                    self.log("  (sfx show-tpl: %s.tpl not found in tpl_dir)" % _name_tpl)
                    continue

                if _name_tpl not in _ext_cache:
                    try:
                        with open(_path, "rb") as _f:
                            _tdata = _f.read()
                    except OSError:
                        continue
                    _tex, _ = scan_textures(_tdata)
                    _tex = _tex or []
                    _tex_base = len(self._render_texture_names)
                    if _tex:
                        self._render_texture_names.extend(_tex)
                    _tobjs = find_objects(_tdata)
                    _toff  = [o[0] for o in _tobjs]
                    _tnext = _toff[1:] + [len(_tdata)]
                    _tobjs_b = [(o[0], o[1], o[2], b)
                                for o, b in zip(_tobjs, _tnext)]
                    _templates = []
                    for _oo, _onm, _f1, _bend in _tobjs_b:
                        if is_ignored_name(_onm):
                            continue
                        _vv = extract_vertices(_tdata, _f1)
                        if not _vv:
                            continue
                        _otpl = detect_obj_face_type(_tdata, _f1, _bend)
                        _ff, _uu, _fo, _co, _mx, _fcs, _n, _tids, _lp, _lmu =\
                            extract_faces(_tdata, _f1, _bend, len(_vv), _otpl)

                        _split_tex = set()
                        if _otpl == 1 and _vv and _ff:
                            _tex_all = _tex if _tex else (scan_textures(_tdata)[0] or [])
                            _ranges = extract_split_face_ranges(
                                _tdata, _f1, _bend, len(_ff), len(_tex_all))
                            for _rb, _rr, _rtid, _rlm in _ranges:
                                if _rtid is not None:
                                    _split_tex.add(_rtid)
                                    for _fi in range(_rb, min(_rb + _rr, len(_ff))):
                                        _fa, _fb, _fc = _ff[_fi][0], _ff[_fi][1], _ff[_fi][2]
                                        _ff[_fi] = (_fa, _fb, _fc, _rtid)

                        _uvp, _uvo, _uvc = extract_uv_points(
                            _tdata, _f1, _bend, _otpl, _mx, _lp)
                        _gid = None
                        if _otpl == 1 and _uvo is not None:
                            _tid, _ = extract_texture_assignment(
                                _tdata, _uvo, _bend, radius=2048)
                            if _tid is not None and _tid >= 0:
                                _gid = _tid + _tex_base
                        _ff = [(f[0], f[1], f[2],
                                (f[3] + _tex_base)
                                if (len(f) > 3 and f[3] is not None and f[3] >= 0)
                                else (f[3] if len(f) > 3 else None))
                               for f in _ff]
                        _split_tex = {t + _tex_base for t in _split_tex}
                        _templates.append({
                            "name": _onm, "verts": _vv, "faces": _ff,
                            "uv_points": _uvp, "face_uvs": _uu,
                            "global_tex_id": _gid,
                            "split_tex_ids": _split_tex,
                        })
                    _tpl_script = extract_tpl_script(_tdata) or ""
                    _anim_scale = (wrclass.parse_anim_prop_scale([_tpl_script])
                                   if _tpl_script else None)
                    _item_props = (wrclass.parse_item_props([_tpl_script])
                                   if _tpl_script else None)
                    if _item_props is None and _name_tpl.lower().startswith("item_"):
                        _item_props = wrclass.default_item_props()
                    _ext_cache[_name_tpl] = {
                        "templates":  _templates,
                        "anim_scale": _anim_scale,
                        "item_props": _item_props,
                    }

                _cache       = _ext_cache[_name_tpl]
                _templates   = _cache["templates"]
                _anim_scale  = _cache["anim_scale"]
                _item_props  = _cache["item_props"]
                if not _templates:
                    continue

                _fsz = _cls.get("flame_size")
                _sprite_scale = 1.0

                _pos = _e["pos"]
                _inst_label = clean_snia_name(_e.get("name", "")) or _name_tpl

                _is_billboard = bool(_cls.get("billboard_ylock"))
                _rot = None if _is_billboard else _e.get("rotation")

                _base_scale = _anim_scale
                if _base_scale is None and _is_billboard and abs(_sprite_scale - 1.0) > 1e-6:
                    _base_scale = _sprite_scale
                _place_scale = wrclass.resolve_item_scale(
                    _base_scale, None, _e.get("scale"))

                _matrix = _e.get("matrix")
                if _matrix and not _is_billboard:
                    _new_vlists = wrclass.place_item_objects_matrix(
                        [_t["verts"] for _t in _templates],
                        _matrix, pre_scale=_anim_scale)
                else:
                    _new_vlists = wrclass.place_item_objects(
                        [_t["verts"] for _t in _templates],
                        scale=_place_scale, rot=_rot, pos=_pos)

                _ipg = wrclass.item_place_ground_flag(_e.get("scripts"), _item_props)
                _on_ground = (_ipg is not False)
                if (ENABLE_ITEM_GROUND_SNAP and _on_ground
                        and _name_tpl.lower().startswith("item_")):
                    _new_vlists = wrclass.snap_item_vlists(
                        _new_vlists, _pos, _item_props, _ipg,
                        getattr(self, "_ground_tris", None),
                        getattr(self, "_trampoline_arcs", None),
                        min_drop=ITEM_AIR_MIN_DROP, arc_dist=ITEM_AIR_ARC_DIST)

                for _t, _verts in zip(_templates, _new_vlists):
                    self._parsed_uv_objects.append({
                        "name": "%s::%s::%s" % (_name_tpl, _inst_label, _t["name"]),
                        "verts": _verts,
                        "faces": _t["faces"],
                        "uv_points": _t["uv_points"],
                        "face_uvs": _t["face_uvs"],
                        "global_tex_id": _t["global_tex_id"],
                        "split_tex_ids": _t.get("split_tex_ids", set()),
                        "tex_ids": set(),
                        "obj_start_offset": 0,
                        "lightmap_name": None,
                        "lightmap_render_id": None,
                        "lightmap_face_uvs": None,
                        "lightmap_uv_points": None,
                        "snia_class": _cls,
                        "frame_anim": _cls["frame_anim"],
                        "billboard_ylock": _cls.get("billboard_ylock"),
                        "item_bob": _item_props,
                        "actor_name": _name_tpl,
                        "actor_class": _e.get("third") or "",
                    })
                self.log("  (loaded snia-tpl: %s -> %s at %s  scale=%s via=%s euler=%s bob=%s)" % (
                    _name_tpl, _inst_label, _e["pos"],
                    (_anim_scale if (_matrix and not _is_billboard) else _place_scale),
                    ("matrix" if (_matrix and not _is_billboard) else "pos/rot"),
                    tuple(round(a, 1) for a in _e["euler"]) if _e.get("euler") else None,
                    bool(_item_props)))

        if self.enable_tpllist():
            for line in wrtpl.actor_report_lines(
                    getattr(self, "_tpl_actors", []),
                    show_offsets=self.show_offsets.get(),
                    fmt_section=_fmt_section, sep_minor=_SEP_MINOR):
                self.log(line)

        if self.enable_snia():
            self.log(_fmt_section("SNIA ENTRIES"))
            snia_count, snia_entries, _ = parse_lg_snia(data)

            if snia_count is None:
                self.log("  (no valid SNIA block found)")
            else:
                self._snia_entries = list(snia_entries)

                self.log("  Count  : %d" % snia_count)
                self.log(_SEP_MINOR)

                for entry in snia_entries:
                    name = clean_snia_name(entry["name"])

                    prefix = ("SNIA[%d] @0x%X" % (entry["index"], entry["chunk_off"])
                              if self.show_offsets.get()
                              else "SNIA[%d]" % entry["index"])

                    class_val = entry["third"] if entry["third"] is not None else ""
                    tpl_val = entry["instance"] if entry["instance"] else ""

                    if not class_val and self.infer_class.get():
                        if tpl_val.startswith("item_"):
                            class_val = "item"
                        elif re.match(r"^pwp_[a-z]{3}_ammo$", tpl_val):
                            class_val = "item"
                        elif tpl_val.startswith("pwp_"):
                            base = tpl_val[:]
                            if base.endswith("_item"):
                                base = base[:-5]
                            class_val = base

                    pos_str = _fmt_vec3(*entry["pos"])

                    line = (
                        "  %-20s  nameClass=%-16s  nameTpl=%-28s  nameInst=%-28s  pos=%s"
                        % (prefix, class_val, tpl_val, name, pos_str)
                    )

                    self.log(line)

                    base_indent = len("  ")

                    pos_col = line.find("pos=") - base_indent
                    if pos_col < 0:
                        pos_col = 0

                    indent = " " * (base_indent + pos_col)

                    euler = entry.get("euler")
                    scale = entry.get("scale")

                    if euler is not None:
                        rx, ry, rz = euler
                        if abs(rx) > 0.05 or abs(ry) > 0.05 or abs(rz) > 0.05:
                            self.log(
                                indent + "rot(pitch=%.1f  yaw=%.1f  roll=%.1f)"
                                % (rx, ry, rz)
                            )

                    if scale is not None:
                        sx, sy_, sz = scale
                        if abs(sx-1) > 1e-3 or abs(sy_-1) > 1e-3 or abs(sz-1) > 1e-3:
                            if abs(sx-sy_) < 1e-3 and abs(sy_-sz) < 1e-3:
                                self.log(indent + "scale=%.3f" % sx)
                            else:
                                self.log(
                                    indent + "scale=(%.3f, %.3f, %.3f)"
                                    % (sx, sy_, sz)
                                )

                    if self.enable_sniapsh():
                        if entry["scripts"]:
                            for script_idx, script in enumerate(entry["scripts"]):
                                self.log("      SCRIPT[%d]" % script_idx)
                                formatted = format_script_block(script, base_indent="          ")
                                for line in formatted:
                                    self.log(line)
                            self.log("")
                            
                    self.log("")        

                _sc2, _sa2, _ = parse_lg_snia(data)
                self.start_positions = []
                for entry in (_sa2 or []):
                    inst = entry.get("instance", "").lower().strip()
                    if inst == "start_pos":
                        self.start_positions.append((0, entry["pos"]))
                    elif inst.startswith("start_pos_") and inst[10:].isdigit():
                        self.start_positions.append((int(inst[10:]), entry["pos"]))
                self.start_positions.sort(key=lambda t: t[0])
        else:
            snia_entries = []

        if self.enable_lights():
            self.log(_fmt_section("LIGHTS"))
            lights = extract_lights(data)
            if lights:
                for i, l in enumerate(lights):
                    self.log("  L[%-3d]  @0x%X  name=%s" % (i, l["offset"], l["name"]))
            else:
                self.log("  (no light block found)")
            self.log("")

        sels = extract_selections(data)
        if self.enable_sellist():
            self.log(_fmt_section("SELECTION BLOCKS"))
            if not sels:
                self.log("  (none found)")
            else:
                for i, s in enumerate(sels):
                    self.log("  SEL[%-3d]  @0x%X  count=%d" %
                             (i, s["offset"], s["count"]))
                    for e in s["entries"]:
                        self.log("    [%08X]  %s" % (e["id"], e["name"]))
            self.log("")

        if self.enable_music():
            self.log(_fmt_section("LG GLOBAL SCRIPT"))
            music = parse_lg_global_scn(data)
            if music is None:
                self.log("  (no global scene script found)")
            else:
                self.log("  Section : %s" % music["section"])
                if music["props"]:
                    self.log(_SEP_MINOR)
                    for k, v in music["props"].items():
                        self.log("  %-20s = \"%s\"" % (k, v))
                if music["extra"]:
                    self.log(_SEP_MINOR)
                    for line in music["extra"]:
                        self.log("  %s" % line)
            self.log("")

        if self.show_seq.get():
            seq_lists = extract_anim_sequences(data)
            self.log(_fmt_section("ANIMATION SEQUENCES"))
            if not seq_lists:
                self.log("  (none found)")
            else:
                for li, sl in enumerate(seq_lists):
                    self.log("  SEQLIST[%-3d]  @0x%X  count=%-4d  size=0x%X" % (
                        li, sl["offset"], sl["count"], sl["size"]))
                    self.log(_SEP_MINOR)
                    for e in sl["entries"]:
                        self.log("  SEQ[%-3d]  @0x%X  name=%s" % (
                            e["index"], e["offset"], e["name"]))
                        parts = []
                        if e["speed_min"]  is not None: parts.append("frame_start=%.3f" % e["speed_min"])
                        if e["speed_max"]  is not None: parts.append("frame_end=%.3f"   % e["speed_max"])
                        if e["speed_base"] is not None: parts.append("duration=%.3f"    % e["speed_base"])
                        if parts: self.log("    " + "  |  ".join(parts))
                        fparts = []
                        if e["end_frame"] is not None:  fparts.append("end=%d"       % e["end_frame"])
                        if e["frame_ptr"] is not None:  fparts.append("frame_ptr=%d" % e["frame_ptr"])
                        if fparts: self.log("    " + "  |  ".join(fparts))
                        if e["action_frames"]:
                            self.log("    action_frames=[%s]" % ", ".join(str(x) for x in e["action_frames"]))
                        self.log("")
            self.log("")

        if self.enable_f6():
            self._f6_blocks = self.extract_f6_blocks(data)
            self.log(_fmt_section("F6 ATTRIBUTE BLOCKS"))
            if not self._f6_blocks:
                self.log("  (no F6 blocks found)")
            else:
                self.log("  Total F6 blocks: %d" % len(self._f6_blocks))
                self.log("  id from F6, parent from FC, local pos from F9 row 3 "
                         "(relative to parent bone).")
                self.log("")
                for block in self._f6_blocks:
                    fid     = block.get("id")
                    id_str  = "0x%04X (%d)" % (fid, fid) if fid is not None else "?"
                    par     = block.get("parent")
                    par_str = ("root" if par == -1 else str(par)) if par is not None else "?"
                    pos     = block.get("pos")
                    pos_str = _fmt_vec3(*pos) if pos is not None else "(no F9)"
                    prefix  = ("  F6[0x%X]" % block["offset"]
                               if self.show_offsets.get() else "  F6")
                    self.log("%s  name=%-22s id=%-12s parent=%-5s pos=%s" % (
                        prefix, "'%s'" % block.get("name", "?"),
                        id_str, par_str, pos_str))
                self.log("")

        if self.show_lod.get():
            chains = wrlod.build_lod_chains(self._parsed_uv_objects)
            for line in wrlod.chain_summary_lines(
                    chains, self.show_offsets.get(),
                    fmt_section=_fmt_section, sep_minor=_SEP_MINOR):
                self.log(line)
            self.log("")
            
        if self.is_tpl() and self._parsed_uv_objects:
            try:
                _already_placed = any(o.get("actor_placed")
                                      for o in self._parsed_uv_objects)
                if not _already_placed:
                    _nodes = wrtpl.parse_actor_nodes(data, 0, len(data))
                    _tpl_base = (os.path.splitext(os.path.basename(
                        self.current_path))[0] if self.current_path else "")
                    _skin = _nodes and _tpl_is_skinned_rig(_nodes)
                    _fps = _tpl_is_fps_weapon(_tpl_base)
                    _animated = False
                    try:
                        _animated = bool(wranim.has_animation(data))
                    except Exception:
                        _animated = False
                    if _nodes and (_skin or _fps or _animated):
                        _why = ("skinned rig" if _skin else
                                "fps weapon" if _fps else "animated model")
                        self.log("  [tpl-place] %s -> leaving mesh verts as-is "
                                 "(bind-pose rig)" % _why)
                        _nodes = None
                    if _nodes:
                        wrtpl.place_actor_objects(
                            self._parsed_uv_objects, None, nodes=_nodes)
                        _n_placed = sum(1 for o in self._parsed_uv_objects
                                        if o.get("actor_placed"))
                        self.log("  [tpl-place] %d part(s) positioned via "
                                 "node hierarchy" % _n_placed)
            except Exception as _e:
                self.log("  [tpl-place] skipped (%s)" % _e)

        if self.is_tpl():
            _tpl_name = ""
            if self.current_path:
                _tpl_name = os.path.splitext(os.path.basename(self.current_path))[0]
            _sc = None
            _ib = None
            _tpl_script = extract_tpl_script(data)
            if _tpl_script:
                self.log(_fmt_section("TPL SCRIPT"))
                for line in _tpl_script.strip().splitlines():
                    if line.strip():
                        self.log("  %s" % line.strip())
                self.log("")
                _sc = wrclass.parse_anim_prop_scale([_tpl_script])
                _scale_ok = _tpl_gets_anim_scale(_tpl_name)
                if _sc is not None and abs(_sc - 1.0) > 1e-6 and _scale_ok:
                    for _o in self._parsed_uv_objects:
                        _o["verts"] = wrclass.scale_verts_about_origin(
                            _o["verts"], _sc)
                elif _sc is not None and abs(_sc - 1.0) > 1e-6:
                    self.log("  [show-tpl] %s: [ANIM_PROP] scale=%s NOT applied "
                             "(only item_ pickups are scaled)" % (_tpl_name, _sc))
                _ib = wrclass.parse_item_props([_tpl_script])
                if _ib is not None:
                    for _o in self._parsed_uv_objects:
                        _o["item_bob"] = _ib

            self.log("  [show-tpl] %s scale=%s bob=%s" %
                     (_tpl_name, _sc, bool(_ib)))

        self._parse_tpl_animation(data)


        if self._3d_tab and self._3d_tab.win.winfo_exists():
            texture_names = self._render_texture_names
            self._3d_tab.start_positions = list(self.start_positions)
            self._3d_tab.load_objects(self._parsed_uv_objects, texture_names,
                                      snia_entries=self._snia_entries)
            self._3d_tab.load_f6_blocks(self._f6_blocks)
            self._3d_tab.set_animation(self._tpl_anim)

        self.log("  Done in %.1f ms." % ((time.perf_counter() - t0) * 1000.0))
        self.log(_SEP_MAJOR)
        self._flush_log()

    def retry_parse(self):
        if not self.cached_data:
            self.log("No file loaded."); self._flush_log(); return
        self.run_parse()
        
    def reset_script(self, event=None):
        import sys
        import subprocess
        
        script_path = os.path.abspath(sys.argv[0])
        
        if self._uv_tab and self._uv_tab.win.winfo_exists():
            self._uv_tab.win.destroy()
        if self._3d_tab and self._3d_tab.win.winfo_exists():
            self._3d_tab.win.destroy()
        if self._pct_tab and self._pct_tab.win.winfo_exists():
            self._pct_tab.win.destroy()
        
        self.root.destroy()
        
        subprocess.Popen([sys.executable, script_path])
        sys.exit(0)    

    def print_object(self, name, verts, faces, uvs, uv_points, domain_scripts,
                     obj_off, f1_off, face_off, count_off,
                     uv_offset, uv_count_offset,
                     data, face_chunk_size, split_tex_ids=None, global_tex_id=None):

        show_any_geom = self.show_vertices.get() or self.show_faces.get() or self.show_uvs.get()
        label = "DOM" if is_domain_object(name) else "OBJ"

        if show_any_geom and not verts and not faces:
            return
            
        self.log(_fmt_obj_header(label, name, len(verts), len(faces), len(uv_points)))

        if self.show_offsets.get():
            if obj_off  is not None: self.log("  @F0      0x%X" % obj_off)
            if f1_off   is not None: self.log("  @F1      0x%X" % f1_off)
            if face_off is not None:
                mode      = data[face_off:face_off+2]
                tag_label = "FE 00" if mode == TAG_FACE_FE else "06 01"
                self.log("  @%-7s  0x%X" % (tag_label, face_off))
                if count_off is not None:
                    self.log("  @FCount  0x%X  (declared: %s)" % (count_off, str(face_chunk_size)))
                if face_chunk_size is not None:
                    self.log("  FChunk   0x%X  (%d bytes)" % (face_chunk_size, face_chunk_size))
            else:
                self.log("  (face header not found)")
            if uv_offset       is not None: self.log("  @UV      0x%X" % uv_offset)
            if uv_count_offset is not None: self.log("  @UVCnt   0x%X" % uv_count_offset)
            self.log("")

        if self.show_vertices.get():
            for i, v in enumerate(verts[:self.max_vertices_printed]):
                self.log(_fmt_vert(i, v[0], v[1], v[2]))
            if len(verts) > self.max_vertices_printed:
                self.log("  ... (%d more verts)" % (len(verts) - self.max_vertices_printed))
            self.log("")

        uv_ok = has_meaningful_uvs(uvs)

        if self.show_faces.get():
            for i, f in enumerate(faces[:self.max_faces_printed]):
                i0, i1, i2 = f[0], f[1], f[2]
                uv = None
                if self.show_uvs.get() and uv_ok and i < len(uvs):
                    candidate = uvs[i]
                    if (candidate not in [None, (-1,-1,-1), (0,0,0)]
                            and not any(v == 0xFFFF for v in candidate)
                            and i < self.max_uvs_printed):
                        uv = candidate
                self.log(_fmt_face(i, i0, i1, i2, uv))
            if len(faces) > self.max_faces_printed:
                self.log("  ... (%d more faces)" % (len(faces) - self.max_faces_printed))
            self.log("")

        if self.show_uvs.get() and uv_points:
            self.log("  %s" % _SEP_THIN)
            self.log("  UV Points:")
            limit = min(len(uv_points), self.max_uvs_printed)
            for i in range(limit):
                self.log(_fmt_uv(i, uv_points[i][0], uv_points[i][1]))
            if len(uv_points) > limit:
                self.log("  ... (%d more UV points)" % (len(uv_points) - limit))
            self.log("")

        if self.show_textures.get():
            fe_tex = sorted(set(
                f[3] for f in faces if len(f) > 3 and f[3] is not None and f[3] >= 0
            )) if faces else []
            sp_tex = sorted(split_tex_ids) if split_tex_ids else []
            if global_tex_id is not None and global_tex_id >= 0:
                sp_tex = sorted(set(sp_tex + [global_tex_id]))
            all_tex = sorted(set(fe_tex + sp_tex))
            if all_tex:
                self.log("  %s" % _SEP_THIN)
                self.log("  Textures used:")
                for t in all_tex:
                    src = "[split]" if (t in sp_tex and t not in fe_tex) else "[global]" if t == global_tex_id else ""
                    self.log(_fmt_tex(t, self.resolve_tex_name(t), src))
                self.log("")

        if domain_scripts:
            self.log("  %s" % _SEP_THIN)
            self.log("  Scripts:")
            for block in domain_scripts:
                for line in str(block).splitlines():
                    line = line.strip()
                    if line.startswith("[") and line.endswith("]"):
                        self.log(""); self.log("  " + line)
                    else:
                        self.log("    " + line)
            self.log("")

    def save_txt(self):
        if not self.output_lines: return
        path = filedialog.asksaveasfilename(defaultextension=".txt")
        if not path: return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(self.output_lines))
        except OSError as e:
            messagebox.showerror("Save failed", str(e))

    def show_help(self):
        messagebox.showinfo("Viewer Help", """\
=== WILL ROCK TPL/LG VIEWER HELP  (v2.9) ===

SNIA BOXES (NEW in v2.9)
  Both the PIL and OpenGL 3D viewers now draw a semi-transparent
  red box at every SNIA entry position, with solid red outlines
  and the nameInst label floating above each box.

  "SNIA Boxes" checkbox on the 3D viewer toolbar: toggles the overlay.
  B key in the OpenGL window: same toggle.

3D VIEW WINDOW
  Perspective viewer with flat-shaded rendering.
  LMB drag : orbit       RMB drag : pan
  Scroll   : zoom        Dbl-click: reset view
  Modes    : Solid / Wireframe / Both
  Face Cull checkbox: ON = hide back-faces.
  SNIA Boxes checkbox: toggle the entity-position overlay.

BOX SIZE
  The constant SNIA_BOX_HALF (default 0.04 normalised units) controls
  the half-extent of each box.  Edit it at the top of the script to
  scale the boxes up or down to match your level geometry.

UI CUSTOMIZATION
  Customize button opens theme / font dialog.
  Saved to viewer_config.json.
""")


def main():
    try:
        root = tk.Tk()
        ViewerApp(root)
        root.mainloop()

    except Exception:
        error = traceback.format_exc()

        print(error)

        with open("crash.log", "w") as f:
            f.write(error)

        messagebox.showerror(
            "Fatal Error",
            "The program crashed.\n\nSee crash.log for details."
        )

if __name__ == "__main__":
    main()