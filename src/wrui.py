
import struct

try:
    import wrui_behavior as _behavior
except Exception:
    class _behavior:
        @staticmethod
        def describe_type(t):
            return ("?", "unknown", "")
        @staticmethod
        def resolve_runtime_icon(name, ui_type):
            return None

_TAG_OBJ        = b"\xF0\x00"
_TAG_NAME       = b"\xF4\x00"
_TAG_VERTS      = b"\xF1\x00"
_TAG_ID         = b"\xF6\x00"
_TAG_FLAGS      = b"\xF7\x00"
_TAG_PARENT     = b"\xFC\x00"
_TAG_MATRIX     = b"\xF9\x00"
_TAG_MARK_A     = b"\xFA\x00"
_TAG_MARK_B     = b"\xFB\x00"
_TAG_UVHDR      = b"\xF5\x00"
_TAG_COLOR      = b"\xF8\x00"
_TAG_FACE_0601  = b"\x06\x01"
_TAG_SPLIT      = b"\x07\x01"
_TAG_UVPTS      = b"\x03\x01"
_TAG_MTLCOUNT   = b"\x0B\x01"
_TAG_TEXASSIGN  = b"\x0A\x01"
_TAG_CHUNK_END  = b"\x01\x00"

_TAG_TEX_HDR    = b"\x55\x01"
_TAG_TEX_ENTRY  = b"\x56\x01"

_TAG_UIPROP_WRAP = b"\xFD\x00"
_TAG_UIPROP      = b"\xBA\x01"
_UIPROP_MAGIC    = b"[UI_PROP]"

_U32 = struct.Struct("<I")
_U16 = struct.Struct("<H")
_F32 = struct.Struct("<f")
_F3  = struct.Struct("<fff")

_SCAFFOLD_NAMES = {"root", "secondobj", "thirdobj", "scene root"}

MAX_UI_ELEMENTS = 100_000
MAX_UI_VERTS    = 100_000


def _u32(d, o):
    return _U32.unpack_from(d, o)[0] if 0 <= o and o + 4 <= len(d) else None


def _u16(d, o):
    return _U16.unpack_from(d, o)[0] if 0 <= o and o + 2 <= len(d) else None


def _f32(d, o):
    return _F32.unpack_from(d, o)[0] if 0 <= o and o + 4 <= len(d) else None


def _cstr(d, o, limit=1024):
    if o < 0 or o >= len(d):
        return ""
    end = d.find(b"\x00", o, min(len(d), o + limit))
    if end == -1:
        end = min(len(d), o + limit)
    return d[o:end].decode("ascii", errors="ignore")


class UIElement:

    __slots__ = ("offset", "name", "ui_type", "element_id", "parent_id",
                 "flags", "matrix", "scale", "pos", "verts", "color",
                 "props", "prop_raw", "children", "depth",
                 "cls", "category", "behavior",
                 "authored_tex_id", "authored_tex", "runtime_icon", "quad")

    def __init__(self, offset):
        self.offset = offset
        self.name = ""
        self.ui_type = None
        self.element_id = None
        self.parent_id = None
        self.flags = None
        self.matrix = None
        self.scale = None
        self.pos = None
        self.verts = []
        self.color = None
        self.props = {}
        self.prop_raw = ""
        self.children = []
        self.depth = 0
        self.cls = None
        self.category = None
        self.behavior = None
        self.authored_tex_id = None
        self.authored_tex = None
        self.runtime_icon = None
        self.quad = None

    @property
    def text(self):
        return self.props.get("textnew") or self.props.get("textid")

    @property
    def code(self):
        return self.props.get("code")

    @property
    def hidden(self):
        v = self.props.get("objhidden", "")
        return str(v).strip().lower() in ("yes", "true", "1")

    @property
    def is_scaffold(self):
        return self.name.strip().lower() in _SCAFFOLD_NAMES

    def screen_xy(self):
        return None if self.pos is None else (self.pos[0], self.pos[1])

    def __repr__(self):
        t = self.ui_type or "-"
        return "<UIElement %r type=%s pos=%s kids=%d>" % (
            self.name, t, self.pos, len(self.children))


def parse_uiprop_text(text):
    out = {}
    if not text:
        return out
    body = text
    if body.startswith(_UIPROP_MAGIC.decode()):
        body = body[len(_UIPROP_MAGIC):]
    for raw in body.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.strip().strip("\x00").strip()
        if not line or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip().lower()
        val = val.strip()
        if len(val) >= 2 and val[0] == '"' and val[-1] == '"':
            val = val[1:-1]
        out[key] = val
    return out


def is_ui_tpl(data):
    if not data or len(data) < 32:
        return False
    if _UIPROP_MAGIC not in data:
        return False
    return b"LPTA" in data[:32]


def parse_ui_textures(data):
    n = len(data)
    hdr = data.find(_TAG_TEX_HDR, 0, min(n, 4096))
    if hdr == -1 or hdr + 10 > n:
        return []
    count = _u32(data, hdr + 6) or 0
    if count <= 0 or count > 65536:
        return []
    names = []
    o = hdr + 10
    for _ in range(count):
        if o + 6 > n or data[o:o + 2] != _TAG_TEX_ENTRY:
            break
        nxt = _u32(data, o + 2)
        if nxt is None or nxt <= o or nxt > n:
            break
        raw = data[o + 6:nxt]
        names.append(raw.split(b"\x00", 1)[0].decode("ascii", errors="ignore"))
        o = nxt
    return names


def _fmt_pos(pos):
    try:
        return "(%s)" % ", ".join("%.2f" % float(v) for v in pos)
    except (TypeError, ValueError):
        return str(pos)


def _read_matrix(data, mtx_off):
    base = mtx_off + 6
    if base + 64 > len(data):
        return None, None, None
    m = []
    for r in range(4):
        row = [_f32(data, base + (r * 4 + c) * 4) for c in range(4)]
        m.append(row)
    scale = _f32(data, base + 64)
    pos = tuple(m[3][:3])
    return m, scale, pos


def _read_verts(data, f1_off):
    cnt = _u32(data, f1_off + 6)
    if not cnt or cnt <= 0 or cnt > MAX_UI_VERTS:
        return []
    start = f1_off + 10
    need = cnt * 12
    if start + need > len(data):
        return []
    return list(struct.iter_unpack("<fff", data[start:start + need]))


def _first_texassign(data, split_off, split_end):
    n = len(data)
    stack = [(split_off + 6, split_end)]
    while stack:
        o, end = stack.pop()
        while o < end and o + 6 <= n:
            tag = data[o:o + 2]
            nxt = _u32(data, o + 2)
            if nxt is None or nxt <= o or nxt > n:
                break
            if tag == _TAG_TEXASSIGN:
                return _u32(data, o + 6)
            if tag in (_TAG_SPLIT, b"\xF3\x00", _TAG_OBJ):
                stack.append((o + 6, nxt))
            o = nxt
    return None


def _parse_node(data, hdr_off, node_end, depth, out_flat):
    n = len(data)
    el = UIElement(hdr_off)
    el.depth = depth

    o = hdr_off + 6
    while o < node_end and o + 6 <= n:
        tag = data[o:o + 2]
        nxt = _u32(data, o + 2)
        if nxt is None or nxt <= o or nxt > n:
            break

        if tag == _TAG_OBJ:
            child = _parse_node(data, o, nxt, depth + 1, out_flat)
            if child is not None:
                el.children.append(child)
            o = nxt
            continue

        if tag == _TAG_NAME:
            el.name = _cstr(data, o + 6, nxt - (o + 6) + 1)
        elif tag == _TAG_ID:
            el.element_id = _u16(data, o + 6)
        elif tag == _TAG_FLAGS:
            el.flags = _u32(data, o + 6)
        elif tag == _TAG_PARENT:
            p = _u32(data, o + 6)
            el.parent_id = -1 if p == 0xFFFFFFFF else p
        elif tag == _TAG_MATRIX:
            el.matrix, el.scale, el.pos = _read_matrix(data, o)
        elif tag == _TAG_COLOR:
            el.color = _u32(data, o + 6)
        elif tag == _TAG_VERTS:
            el.verts = _read_verts(data, o)
            if el.verts:
                xs = [v[0] for v in el.verts]
                ys = [v[1] for v in el.verts]
                el.quad = (min(xs), min(ys), max(xs), max(ys))
        elif tag == _TAG_SPLIT:
            tid = _first_texassign(data, o, nxt)
            if tid is not None:
                el.authored_tex_id = tid
        elif tag == _TAG_UIPROP_WRAP or tag == _TAG_UIPROP:
            seg = data[o + 6:nxt]
            mpos = seg.find(_UIPROP_MAGIC)
            if mpos != -1:
                raw = seg[mpos:].split(b"\x00", 1)[0]
                el.prop_raw = raw.decode("ascii", errors="ignore")
                el.props = parse_uiprop_text(el.prop_raw)
                el.ui_type = el.props.get("type")

        o = nxt

    out_flat.append(el)
    return el


def parse_ui_tree(data):
    n = len(data)
    roots = []
    flat = []

    consumed_until = 0
    i = data.find(_TAG_OBJ, 0)
    while i != -1 and i + 6 <= n:
        if i < consumed_until:
            i = data.find(_TAG_OBJ, consumed_until)
            continue
        nxt = _u32(data, i + 2)
        if nxt is None or nxt <= i or nxt > n:
            i = data.find(_TAG_OBJ, i + 2)
            continue
        if data[i + 6:i + 8] != _TAG_NAME:
            i = data.find(_TAG_OBJ, i + 2)
            continue
        root = _parse_node(data, i, nxt, 0, flat)
        if root is not None:
            roots.append(root)
        consumed_until = nxt
        i = data.find(_TAG_OBJ, nxt)
        if len(flat) > MAX_UI_ELEMENTS:
            break

    return roots


def flatten(roots):
    out = []
    stack = list(reversed(roots))
    while stack:
        el = stack.pop()
        out.append(el)
        for c in reversed(el.children):
            stack.append(c)
    return out


def parse_ui(data):
    if not is_ui_tpl(data):
        return {"is_ui": False, "textures": [], "roots": [], "all": [],
                "by_type": {}, "by_name": {}, "counts": {}}

    textures = parse_ui_textures(data)
    roots = parse_ui_tree(data)
    allel = flatten(roots)

    for el in allel:
        cls, cat, beh = _behavior.describe_type(el.ui_type)
        el.cls, el.category, el.behavior = cls, cat, beh
        if el.authored_tex_id is not None and\
                0 <= el.authored_tex_id < len(textures):
            el.authored_tex = textures[el.authored_tex_id]
        el.runtime_icon = _behavior.resolve_runtime_icon(el.name, el.ui_type)

    by_type = {}
    by_name = {}
    for el in allel:
        if el.ui_type:
            by_type.setdefault(el.ui_type, []).append(el)
        if el.name:
            by_name[el.name] = el

    def _is_hud(t):
        return bool(t) and (t.startswith("wr_hud") or t.startswith("wrh_"))

    counts = {
        "elements": len(allel),
        "typed":    sum(1 for e in allel if e.ui_type),
        "with_pos": sum(1 for e in allel if e.pos is not None),
        "windows":  sum(1 for t in by_type if t.endswith("_wnd")
                        for _ in by_type[t]),
        "buttons":  len(by_type.get("wr_btn", [])) + len(by_type.get("button", [])),
        "hud":      sum(len(v) for t, v in by_type.items() if _is_hud(t)),
    }

    return {
        "is_ui":    True,
        "textures": textures,
        "roots":    roots,
        "all":      allel,
        "by_type":  by_type,
        "by_name":  by_name,
        "counts":   counts,
    }


def find_by_type(parsed, ui_type):
    return parsed.get("by_type", {}).get(ui_type, [])


def find_hud_placements(parsed):
    out = []
    for el in parsed.get("all", []):
        t = el.ui_type or ""
        if el.pos is None:
            continue
        if t.startswith("wr_hud") or t.startswith("wrh_") or\
           any(k in el.name.lower() for k in
               ("_bar", "hud", "powerup", "crosshair", "cross", "underwater")):
            out.append((el.name, el.ui_type, el.pos))
    return out


def _el_to_dict(el):
    d = {
        "name": el.name,
        "type": el.ui_type,
        "cls": el.cls,
        "category": el.category,
        "behavior": el.behavior,
        "id": el.element_id,
        "parent_id": el.parent_id,
        "flags": el.flags,
        "depth": el.depth,
        "pos": list(el.pos) if el.pos else None,
        "scale": el.scale,
        "quad": list(el.quad) if el.quad else None,
        "authored_tex": el.authored_tex,
        "authored_tex_id": el.authored_tex_id,
        "runtime_icon": el.runtime_icon,
        "props": el.props,
    }
    return d


def export_bars(parsed):
    out = []
    for el in parsed.get("all", []):
        cat = el.category
        if cat not in ("bar", "hud") and el.runtime_icon is None:
            continue
        if el.pos is None and el.quad is None:
            continue
        states = _behavior.runtime_icon_states(el.name) if _has_states() else []
        out.append({
            "name": el.name,
            "type": el.ui_type,
            "cls": el.cls,
            "category": cat,
            "pos": list(el.pos) if el.pos else None,
            "quad": list(el.quad) if el.quad else None,
            "authored_tex": el.authored_tex,
            "runtime_icon": el.runtime_icon,
            "icon_states": states,
            "text": el.text,
            "hidden": el.hidden,
            "align": el.props.get("align"),
            "color": el.props.get("colortext") or el.props.get("color"),
        })
    return out


def _has_states():
    return hasattr(_behavior, "runtime_icon_states")


def export_json(parsed, pretty=True):
    import json
    payload = {
        "is_ui": parsed.get("is_ui", False),
        "textures": parsed.get("textures", []),
        "counts": parsed.get("counts", {}),
        "elements": [_el_to_dict(e) for e in parsed.get("all", [])],
        "bars": export_bars(parsed),
    }
    return json.dumps(payload, indent=2 if pretty else None, ensure_ascii=False)


    if p is None:
        return ""
    return "(% 9.2f, % 9.2f, % 9.2f)" % (p[0], p[1], p[2])


def ui_report_lines(parsed, max_tree=400, show_props=True,
                     show_textures=True, indent="  "):
    lines = []
    if not parsed.get("is_ui"):
        lines.append("  (not a UI-TPL - no [UI_PROP] blocks found)")
        return lines

    c = parsed["counts"]
    lines.append("  UI elements: %d   typed: %d   with placement: %d"
                 % (c.get("elements", 0), c.get("typed", 0),
                    c.get("with_pos", 0)))
    lines.append("  windows: %d   buttons: %d   HUD widgets: %d"
                 % (c.get("windows", 0), c.get("buttons", 0),
                    c.get("hud", 0)))
    lines.append("")

    if show_textures and parsed["textures"]:
        lines.append("  Textures (%d):" % len(parsed["textures"]))
        for i, name in enumerate(parsed["textures"]):
            lines.append("%s[%2d] %s" % (indent, i, name))
        lines.append("")

    lines.append("  Element tree:")
    shown = [0]

    def _walk(el):
        if shown[0] >= max_tree:
            return
        shown[0] += 1
        pad = indent * (el.depth + 1)
        tag = el.ui_type or ("scaffold" if el.is_scaffold else "-")
        head = "%s%s  [%s]" % (pad, el.name or "(unnamed)", tag)
        if el.pos is not None:
            head += "  @ %s" % _fmt_pos(el.pos)
        lines.append(head)
        if show_props and el.props:
            interesting = ("textnew", "textid", "align", "scaletext",
                           "fontid", "colortext", "color", "code",
                           "objhidden", "obj3d", "acceptinput", "frameid")
            kv = [(k, el.props[k]) for k in interesting if k in el.props]
            for k, v in kv:
                lines.append("%s   %s = %s" % (pad, k, v))
        for ch in el.children:
            _walk(ch)

    for root in parsed["roots"]:
        _walk(root)

    if shown[0] >= max_tree:
        lines.append("%s... (tree truncated at %d nodes)" % (indent, max_tree))
    lines.append("")

    hud = find_hud_placements(parsed)
    if hud:
        lines.append("  HUD placements (F9 00 transforms) + runtime icons:")
        pm = parsed.get("by_name", {})
        for name, t, pos in hud:
            el = pm.get(name)
            icon = ""
            if el is not None and el.runtime_icon:
                icon = "  icon=%s" % el.runtime_icon
            cls = ("  [%s]" % el.cls) if (el is not None and el.cls) else ""
            lines.append("%s%-14s %-14s %s%s%s"
                         % (indent, name, t or "-", _fmt_pos(pos), icon, cls))
        lines.append("")

    return lines


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("usage: python wrui.py <ui.tpl> [--tree N] [--type T]")
        raise SystemExit(1)
    blob = open(sys.argv[1], "rb").read()
    parsed = parse_ui(blob)
    if not parsed["is_ui"]:
        print("Not a UI-TPL (no [UI_PROP] blocks / LPTA header).")
        raise SystemExit(0)

    if "--type" in sys.argv:
        t = sys.argv[sys.argv.index("--type") + 1]
        els = find_by_type(parsed, t)
        print("%d element(s) of type %s:" % (len(els), t))
        for e in els:
            print("  %-24s @ %s  text=%r code=%r"
                  % (e.name, _fmt_pos(e.pos), e.text, e.code))
        raise SystemExit(0)

    if "--json" in sys.argv:
        print(export_json(parsed))
        raise SystemExit(0)

    if "--emit-editor" in sys.argv:
        import json, os
        els = []
        for e in parsed["all"]:
            if e.pos is None and e.quad is None:
                continue
            states = []
            if hasattr(_behavior, "runtime_icon_states"):
                states = [s[1] for s in _behavior.runtime_icon_states(e.name)]
            els.append({
                "name": e.name, "type": e.ui_type, "cls": e.cls, "cat": e.category,
                "behavior": e.behavior,
                "pos": [round(x, 2) for x in e.pos] if e.pos else None,
                "quad": [round(x, 2) for x in e.quad] if e.quad else None,
                "scale": round(e.scale, 4) if e.scale else None,
                "tex": e.authored_tex, "icon": e.runtime_icon, "states": states,
                "text": e.text, "align": e.props.get("align"),
                "color": e.props.get("colortext") or e.props.get("color"),
                "hidden": e.hidden, "depth": e.depth,
            })
        out = {"file": os.path.basename(sys.argv[1]),
               "textures": parsed["textures"], "counts": parsed["counts"],
               "elements": els}
        print(json.dumps(out))
        raise SystemExit(0)

    max_tree = 400
    if "--tree" in sys.argv:
        max_tree = int(sys.argv[sys.argv.index("--tree") + 1])
    for line in ui_report_lines(parsed, max_tree=max_tree):
        print(line)
