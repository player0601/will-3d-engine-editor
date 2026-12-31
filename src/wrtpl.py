
import math
import os
import struct

TAG_E4_ROOT       = b"\xE4\x02"
TAG_E5_LPTA       = b"\xE5\x02"
TAG_SNIA_SCRIPT   = b"\xBA\x01"
TAG_GLOBAL_SCN    = b"\x1E\x02"
TAG_OBJ_START     = b"\xF0\x00"
TAG_NAME_ANCHOR   = b"\xF4\x00"
TAG_NAME_PAD      = b"\xF6\x00"
TAG_VERTS         = b"\xF1\x00"
TAG_LOCAL_MATRIX  = b"\xF9\x00"
TAG_NODE_SHEET    = b"\xFD\x00"

_S_F3  = struct.Struct("<fff")
_S_M16 = struct.Struct("<16f")

PLACEMENT_CONVENTION = "rows"

ACTOR_ROT_CONFIG = {
    "ENABLE":        True,
    "PRE_ROT_X":     0.0,
    "PRE_ROT_Y":     0.0,
    "PRE_ROT_Z":     0.0,
    "AXIS_MAP":      ("x", "y", "z"),
    "ONLY_CLASSES":  set(),
}

COMPOSE_NODE_HIERARCHY = True


def _u32(data, off):
    if off < 0 or off + 4 > len(data):
        return None
    return struct.unpack_from("<I", data, off)[0]


def _f32(data, off):
    if off < 0 or off + 4 > len(data):
        return None
    return struct.unpack_from("<f", data, off)[0]


def _read_cstr(data, off, limit=None):
    if off < 0 or off >= len(data):
        return "", off
    upper = len(data) if limit is None else min(len(data), limit)
    end = data.find(b"\x00", off, upper)
    if end == -1:
        end = upper
    return data[off:end].decode("ascii", errors="ignore").strip(), end


def _mat_identity():
    return [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]


def _mat_mul(a, b):
    r = [0.0] * 16
    for i in range(4):
        ai = i * 4
        a0, a1, a2, a3 = a[ai], a[ai + 1], a[ai + 2], a[ai + 3]
        for j in range(4):
            r[ai + j] = (a0 * b[j] + a1 * b[4 + j] +
                         a2 * b[8 + j] + a3 * b[12 + j])
    return r


def _mat_xform(m, x, y, z):
    return (
        x * m[0] + y * m[4] + z * m[8]  + m[12],
        x * m[1] + y * m[5] + z * m[9]  + m[13],
        x * m[2] + y * m[6] + z * m[10] + m[14],
    )


def _decompose_matrix(m16):
    r0 = (m16[0], m16[1], m16[2])
    r1 = (m16[4], m16[5], m16[6])
    r2 = (m16[8], m16[9], m16[10])

    def _len(v):
        return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])

    sx, sy, sz = _len(r0), _len(r1), _len(r2)

    def _norm(v, s):
        return (v[0] / s, v[1] / s, v[2] / s) if s > 1e-9 else (0.0, 0.0, 0.0)

    n0 = _norm(r0, sx)
    n1 = _norm(r1, sy)
    n2 = _norm(r2, sz)
    rot = (n0, n1, n2)

    cy = math.sqrt(n0[0] * n0[0] + n1[0] * n1[0])
    if cy > 1e-6:
        pitch = math.atan2(n2[1], n2[2])
        yaw   = math.atan2(-n2[0], cy)
        roll  = math.atan2(n1[0], n0[0])
    else:
        pitch = math.atan2(-n1[2], n1[1])
        yaw   = math.atan2(-n2[0], cy)
        roll  = 0.0

    euler = (math.degrees(pitch), math.degrees(yaw), math.degrees(roll))
    return rot, (sx, sy, sz), euler


def _valid_script_lines(txt):
    lines = []
    for l in txt.replace("\r", "").split("\n"):
        l = l.strip()
        if not l:
            continue
        printable = sum(1 for c in l if 32 <= ord(c) <= 126)
        if printable < max(3, len(l) // 2):
            continue
        lines.append(l)
    has_struct = any(
        (l.startswith("[") and l.endswith("]")) or ("=" in l)
        for l in lines
    )
    return lines if has_struct else []


def _extract_actor_scripts(data, start, end):
    scripts = []
    scan = start
    while scan < end:
        ba = data.find(TAG_SNIA_SCRIPT, scan, end)
        if ba == -1:
            break
        back = max(scan, ba - 16)
        if TAG_GLOBAL_SCN in data[back:ba]:
            scan = ba + 6
            continue
        payload = ba + 6
        nul = data.find(b"\x00", payload, end)
        send = nul if nul != -1 else end
        txt = data[payload:send].decode("ascii", errors="ignore")
        lines = _valid_script_lines(txt)
        if lines:
            scripts.append(lines)
        scan = (nul + 1) if nul != -1 else end
    return scripts


def extract_tpl_actors(data):
    n = len(data)
    actors = []
    i = 0
    while True:
        e4 = data.find(TAG_E4_ROOT, i)
        if e4 == -1:
            break
        i = e4 + 2
        if data[e4 + 6:e4 + 8] != TAG_E5_LPTA:
            continue
        lpta = e4 + 12
        if data[lpta:lpta + 4] != b"LPTA":
            continue

        end_off = _u32(data, e4 + 2)
        if end_off is None or end_off <= e4 or end_off > n:
            nxt = data.find(TAG_E4_ROOT, e4 + 2)
            end_off = nxt if nxt != -1 else n

        name, p1 = _read_cstr(data, lpta + 4)
        cls,  p2 = _read_cstr(data, p1 + 1)

        scripts = _extract_actor_scripts(data, p2 + 1, end_off)

        actors.append({
            "index":       len(actors),
            "e4_offset":   e4,
            "lpta_offset": lpta,
            "end_offset":  end_off,
            "name":        name,
            "class":       cls,
            "scripts":     scripts,
            "placement":   None,
        })
        i = max(i, end_off)

    return actors


def actor_span_ranges(actors):
    return [(a["e4_offset"], a["end_offset"]) for a in actors]


def offset_in_actor(pos, ranges):
    for s, e in ranges:
        if s <= pos < e:
            return True
    return False


def _node_sheet_text(data, start, end):
    p = data.find(TAG_SNIA_SCRIPT, start, end)
    if p == -1:
        body = data[start:end]
    else:
        eo = _u32(data, p + 2)
        if not eo or eo <= p + 6 or eo > end:
            eo = end
        body = data[p + 6:eo]
    z = body.find(b"\x00")
    if z >= 0:
        body = body[:z]
    return body.decode("latin1", "ignore")


def parse_actor_nodes(data, a_start, a_end):
    nodes = []

    def walk(start, end, parent):
        p = start
        guard = 0
        while p + 6 <= end and guard < 200000:
            guard += 1
            tag = data[p:p + 2]
            ceo = _u32(data, p + 2)
            if not ceo or ceo <= p or ceo > end:
                break
            if tag == TAG_OBJ_START:
                nodes.append(_read_node(data, p, ceo, parent))
                walk(p + 6, ceo, len(nodes) - 1)
            p = ceo

    walk(a_start + 6, a_end, None)
    if not nodes:
        walk(a_start, a_end, None)
    if not nodes:
        nodes = _scan_actor_nodes(data, a_start, a_end)
    return nodes


def _scan_actor_nodes(data, a_start, a_end):
    nodes = []
    pos = a_start
    while True:
        f0 = data.find(TAG_OBJ_START, pos, a_end)
        if f0 == -1:
            break
        pos = f0 + 2
        if data[f0 + 6:f0 + 8] != TAG_NAME_ANCHOR:
            continue
        nend = _u32(data, f0 + 2) or a_end
        nend = min(nend or a_end, a_end)
        if nend <= f0:
            nend = a_end
        nodes.append(_read_node(data, f0, nend, None))
    for i, nd in enumerate(nodes):
        parent = None
        for j, other in enumerate(nodes):
            if i == j:
                continue
            if other["off"] < nd["off"] < other["end"]:
                if parent is None or other["off"] > nodes[parent]["off"]:
                    parent = j
        nd["parent"] = parent
    return nodes


def _read_node(data, f0, nend, parent):
    name = ""
    mat = None
    vcount = 0
    script = ""
    if data[f0 + 6:f0 + 8] == TAG_NAME_ANCHOR:
        z = data.find(b"\x00", f0 + 12, nend)
        if z != -1:
            name = data[f0 + 12:z].decode("ascii", errors="ignore").strip()
    p = f0 + 6
    guard = 0
    node_id = None
    skin_no = None
    anim_no = None
    while p + 6 <= nend and guard < 100000:
        guard += 1
        tag = data[p:p + 2]
        ceo = _u32(data, p + 2)
        if not ceo or ceo <= p or ceo > nend:
            break
        if tag == TAG_OBJ_START:
            break
        if tag == b"\xF6\x00" and p + 8 <= nend:
            node_id = struct.unpack_from("<H", data, p + 6)[0]
        elif tag == b"\xFB\x00" and p + 10 <= nend:
            v = _u32(data, p + 6)
            skin_no = None if v == 0xFFFFFFFF else v
        elif tag == b"\xFA\x00" and p + 10 <= nend:
            v = _u32(data, p + 6)
            anim_no = None if v == 0xFFFFFFFF else v
        if tag == TAG_LOCAL_MATRIX:
            try:
                mat = list(_S_M16.unpack_from(data, p + 6))
            except struct.error:
                mat = None
        elif tag == TAG_VERTS:
            vc = _u32(data, p + 6)
            if vc:
                vcount = vc
        elif tag == TAG_NODE_SHEET:
            script = _node_sheet_text(data, p + 6, min(ceo, nend))
        p = ceo

    return {
        "off":        f0,
        "end":        nend,
        "name":       name,
        "matrix":     mat if mat is not None else _mat_identity(),
        "parent":     parent,
        "vert_count": vcount,
        "script":     script,
        "node_id":    node_id,
        "skin_no":    skin_no,
        "anim_no":    anim_no,
    }


def actor_node_world_matrix(nodes, i):
    m = list(nodes[i]["matrix"])
    p = nodes[i]["parent"]
    guard = 0
    seen = {i}
    while p is not None and guard < 64 and p not in seen:
        seen.add(p)
        m = _mat_mul(m, nodes[p]["matrix"])
        p = nodes[p]["parent"]
        guard += 1
    return m


def _node_index_for_object(nodes, obj_off):
    for i, nd in enumerate(nodes):
        if nd["off"] == obj_off:
            return i
    return None


_SNIA_INDEX = {}


def _snia_index(data):
    key = (id(data), len(data))
    hit = _SNIA_INDEX.get(key)
    if hit is not None and hit[0] is data:
        return hit[1]
    out = {"tpl": {}, "name": {}}
    i = data.find(b"SNIA")
    n = len(data)
    while i != -1:
        p = i + 4
        z = data.find(b"\x00", p, min(n, p + 256))
        if z > p:
            nm = bytes(data[p:z])
            q = z + 1
            if data[q:q + 4] == b"SNIA":
                q += 4
            z2 = data.find(b"\x00", q, min(n, q + 256))
            if z2 > q:
                tp = bytes(data[q:z2])
                if all(32 <= c < 127 for c in nm + tp):
                    out["name"].setdefault(nm, []).append(i)
                    out["tpl"].setdefault(tp, []).append(i)
        i = data.find(b"SNIA", i + 4)
    if len(_SNIA_INDEX) > 8:
        _SNIA_INDEX.clear()
    _SNIA_INDEX[key] = (data, out)
    return out


def find_actor_placement(data, actor_name):
    if not actor_name:
        return None

    an = actor_name.encode("ascii", errors="ignore")
    idx = _snia_index(data)
    hs = idx["tpl"].get(an) or idx["name"].get(an)
    if not hs:
        pat = b"SNIA" + an + b"\x00"
        h = data.find(pat)
        if h == -1:
            return None
    else:
        h = hs[0]

    p = h + 4
    nm,   e1 = _read_cstr(data, p);          p = e1 + 1
    if data[p:p + 4] == b"SNIA":
        p += 4
    inst, e2 = _read_cstr(data, p);          p = e2 + 1
    cls,  e3 = _read_cstr(data, p);          p = e3 + 1

    mat_start = p + 1
    if mat_start + 64 > len(data):
        return None

    try:
        m = _S_M16.unpack_from(data, mat_start)
    except struct.error:
        return None

    if not all(math.isfinite(v) for v in m):
        return None
    if abs(m[15] - 1.0) > 0.05:
        return None

    rot, scale, euler = _decompose_matrix(m)
    return {
        "snia_off":  h,
        "name":      nm,
        "instance":  inst,
        "class":     cls,
        "matrix":    list(m),
        "pos":       (m[12], m[13], m[14]),
        "rotation":  rot,
        "scale":     scale,
        "euler":     euler,
    }


def link_actor_placements(data, actors):
    for a in actors:
        a["placement"] = find_actor_placement(data, a["name"])
    return actors


def _apply_matrix(m, vx, vy, vz):
    if PLACEMENT_CONVENTION == "cols":
        return (
            vx * m[0] + vy * m[1] + vz * m[2]  + m[12],
            vx * m[4] + vy * m[5] + vz * m[6]  + m[13],
            vx * m[8] + vy * m[9] + vz * m[10] + m[14],
        )
    return (
        vx * m[0] + vy * m[4] + vz * m[8]  + m[12],
        vx * m[1] + vy * m[5] + vz * m[9]  + m[13],
        vx * m[2] + vy * m[6] + vz * m[10] + m[14],
    )


def _axis_pick(token, x, y, z):
    neg = token.startswith("-")
    ax = token[-1]
    val = {"x": x, "y": y, "z": z}[ax]
    return -val if neg else val


def _apply_actor_correction(vx, vy, vz, cls):
    cfg = ACTOR_ROT_CONFIG
    if not cfg.get("ENABLE"):
        return vx, vy, vz
    only = cfg.get("ONLY_CLASSES") or set()
    if only and (cls or "").lower() not in only:
        return vx, vy, vz

    amap = cfg.get("AXIS_MAP", ("x", "y", "z"))
    if amap != ("x", "y", "z"):
        vx, vy, vz = (_axis_pick(amap[0], vx, vy, vz),
                      _axis_pick(amap[1], vx, vy, vz),
                      _axis_pick(amap[2], vx, vy, vz))

    rx = math.radians(cfg.get("PRE_ROT_X", 0.0))
    ry = math.radians(cfg.get("PRE_ROT_Y", 0.0))
    rz = math.radians(cfg.get("PRE_ROT_Z", 0.0))
    if rx:
        c, s = math.cos(rx), math.sin(rx)
        vy, vz = vy * c - vz * s, vy * s + vz * c
    if ry:
        c, s = math.cos(ry), math.sin(ry)
        vx, vz = vx * c + vz * s, -vx * s + vz * c
    if rz:
        c, s = math.cos(rz), math.sin(rz)
        vx, vy = vx * c - vy * s, vx * s + vy * c
    return vx, vy, vz


def place_actor_objects(objects, placement, nodes=None):
    placement_m = placement.get("matrix") if placement else None
    cls = placement.get("class") if placement else None

    for o in objects:
        verts = o.get("verts")

        node_world = None
        if nodes is not None and COMPOSE_NODE_HIERARCHY:
            ni = _node_index_for_object(nodes, o.get("obj_start_offset"))
            if ni is not None:
                node_world = actor_node_world_matrix(nodes, ni)

        if node_world is not None and placement_m is not None:
            full = _mat_mul(node_world, placement_m)
        elif node_world is not None:
            full = node_world
        elif placement_m is not None:
            full = list(placement_m)
        else:
            full = None

        if verts:
            o["actor_local_verts"] = list(verts)
            new_verts = []
            for v in verts:
                cx, cy, cz = _apply_actor_correction(v[0], v[1], v[2], cls)
                if full is not None:
                    new_verts.append(_apply_matrix(full, cx, cy, cz))
                else:
                    new_verts.append((cx, cy, cz))
            o["verts"] = new_verts

        o["actor_world_matrix"] = full
        o["actor_placed"] = True
        o["_snia_placed"]  = True
        o.setdefault("actor_name", placement.get("name") if placement else None)


def rebake_actor_object(o):
    raw = o.get("actor_local_verts")
    full = o.get("actor_world_matrix")
    if raw is None:
        return
    cls = None
    new_verts = []
    for v in raw:
        cx, cy, cz = _apply_actor_correction(v[0], v[1], v[2], cls)
        if full is not None:
            new_verts.append(_apply_matrix(full, cx, cy, cz))
        else:
            new_verts.append((cx, cy, cz))
    o["verts"] = new_verts


def actor_report_lines(actors, show_offsets=False,
                       fmt_section=None, sep_minor=None):
    out = []
    if fmt_section:
        out.append(fmt_section("ACTOR TPLs (E4 02 / LPTA)"))
    else:
        out.append("=== ACTOR TPLs (E4 02 / LPTA) ===")

    if not actors:
        out.append("  (none found)")
        out.append("")
        return out

    out.append("  Count  : %d" % len(actors))
    if sep_minor:
        out.append(sep_minor)

    for a in actors:
        pl = a.get("placement")
        if show_offsets:
            head = ("  ACTOR[%d] @0x%X..0x%X  LPTA@0x%X"
                    % (a["index"], a["e4_offset"], a["end_offset"],
                       a["lpta_offset"]))
        else:
            head = "  ACTOR[%d]" % a["index"]
        out.append("%s  name='%s'  class='%s'"
                   % (head, a["name"], a["class"] or ""))

        if pl:
            px, py, pz = pl["pos"]
            out.append("      pos=(%.4f, %.4f, %.4f)" % (px, py, pz))
            ex, ey, ez = pl["euler"]
            if abs(ex) > 0.05 or abs(ey) > 0.05 or abs(ez) > 0.05:
                out.append("      rot(pitch=%.1f  yaw=%.1f  roll=%.1f)"
                           % (ex, ey, ez))
            sx, sy, sz = pl["scale"]
            if (abs(sx - 1) > 1e-3 or abs(sy - 1) > 1e-3 or abs(sz - 1) > 1e-3):
                if abs(sx - sy) < 1e-3 and abs(sy - sz) < 1e-3:
                    out.append("      scale=%.3f" % sx)
                else:
                    out.append("      scale=(%.3f, %.3f, %.3f)" % (sx, sy, sz))
        else:
            out.append("      (no SNIA placement found)")

        for si, sc in enumerate(a.get("scripts", [])):
            out.append("      SCRIPT[%d]" % si)
            for line in sc:
                if line.startswith("[") and line.endswith("]"):
                    out.append("")
                    out.append("          " + line)
                else:
                    out.append("            " + line)
        out.append("")

    return out

def stale_placement_nodes(data, actor, placement):
    if not placement:
        return set()
    q = placement.get("pos")
    if not q or max(abs(v) for v in q) <= 0.5:
        return set()
    try:
        import wr_keyframe as KF
    except Exception:
        return set()
    name = actor.get("name") or ""
    an = None
    try:
        for nm, _cls, s, e in KF.template_blocks(data):
            if nm == name:
                an = KF.read_animation(data, s, e)
                break
    except Exception:
        return set()
    if an is None or not an.keys:
        return set()
    if not any(max(abs(k.base_pos[i] - q[i]) for i in range(3)) < 0.05
               for k in an.keys):
        return set()
    nodes = parse_actor_nodes(data, actor["e4_offset"], actor["end_offset"])
    try:
        if any(KF.node_anim_index(data, nd) is not None for nd in nodes):
            return set()
    except Exception:
        return set()
    pm = placement.get("matrix")
    if not pm or len(pm) < 16:
        return set()
    ident = (1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0)
    out = set()
    for nd in nodes:
        prod = _mat4_mul(nd["matrix"], pm)
        if max(abs(prod[i] - ident[i]) for i in range(16)) < 0.01:
            out.add(nd["name"])
    return out


def actor_node_world_matrix_skipping(nodes, i, skip):
    ident = [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]
    m = ident[:] if nodes[i]["name"] in skip else list(nodes[i]["matrix"])
    p = nodes[i]["parent"]
    guard = 0
    seen = {i}
    while p is not None and guard < 64 and p not in seen:
        seen.add(p)
        guard += 1
        pm = ident if nodes[p]["name"] in skip else nodes[p]["matrix"]
        m = _mat4_mul(m, pm)
        p = nodes[p]["parent"]
    return m


def _mat4_mul(a, b):
    out = [0.0] * 16
    for r in range(4):
        for c in range(4):
            out[r * 4 + c] = (a[r * 4] * b[c] + a[r * 4 + 1] * b[4 + c]
                              + a[r * 4 + 2] * b[8 + c]
                              + a[r * 4 + 3] * b[12 + c])
    return out


_FIXED_LEN = {
    b"\xF4\x00": None,
    b"\xF5\x00": 16, b"\xF6\x00": 2, b"\xF7\x00": 4, b"\xF8\x00": 4,
    b"\xF9\x00": 64, b"\xFA\x00": 4, b"\xFB\x00": 4, b"\xFC\x00": 4,
    b"\x01\x00": 0,
    b"\xFF\x00": 6, b"\x08\x01": 4, b"\x05\x01": 8, b"\x0A\x01": 13,
    b"\x0C\x01": 4, b"\x02\x01": 4,
}
_COUNTED_LEN = {
    b"\xF1\x00": 12,
    b"\x03\x01": 8,
    b"\x00\x01": 10,
    b"\xF2\x00": 44,
}
_CHILDREN = {
    b"\xE4\x02": {b"\x01\x00", b"\x1D\x02", b"\x55\x01", b"\xBA\x01",
                  b"\xE5\x02", b"\xE6\x02", b"\xE8\x02", b"\xEE\x02",
                  b"\xF0\x00", b"\xF9\x02"},
    b"\xF0\x00": {b"\x01\x00", b"\x01\x01", b"\x04\x01", b"\x06\x01",
                  b"\x07\x01", b"\xF0\x00", b"\xF1\x00", b"\xF2\x00",
                  b"\xF3\x00", b"\xF4\x00", b"\xF5\x00", b"\xF6\x00",
                  b"\xF7\x00", b"\xF8\x00", b"\xF9\x00", b"\xFA\x00",
                  b"\xFB\x00", b"\xFC\x00", b"\xFD\x00", b"\xFE\x00"},
    b"\x01\x01": {b"\x02\x01", b"\x03\x01"},
    b"\x04\x01": {b"\x01\x00", b"\x05\x01", b"\x0B\x01"},
    b"\x06\x01": {b"\x00\x01", b"\x01\x00", b"\xFF\x00"},
    b"\x07\x01": {b"\x01\x00", b"\x04\x01", b"\x09\x01", b"\xF3\x00"},
    b"\x09\x01": {b"\x01\x00", b"\x08\x01"},
    b"\x0B\x01": {b"\x01\x00", b"\x0A\x01", b"\x0C\x01"},
    b"\x55\x01": {b"\x56\x01"},
    b"\xF3\x00": {b"\x01\x00", b"\x03\x01"},
    b"\xFD\x00": {b"\xBA\x01"},
    b"\xFE\x00": {b"\x00\x01", b"\x01\x00", b"\xFF\x00"},
}
_COUNTED_BOX = {b"\x04\x01", b"\x06\x01", b"\x09\x01", b"\x0B\x01",
                b"\x1D\x02", b"\x55\x01", b"\xE6\x02", b"\xE8\x02",
                b"\xEE\x02", b"\xF3\x00", b"\xF9\x02", b"\xFE\x00"}
_CSTR_TAGS = (b"\xF4\x00", b"\x56\x01")


def _uvset_is_box(data, p, limit):
    return p + 6 <= limit and data[p + 4:p + 6] == b"\x03\x01"


def _chunk_span(data, pos, limit):
    tag = bytes(data[pos:pos + 2])
    p = pos + 6
    if tag in _CSTR_TAGS:
        z = data.find(b"\x00", p, limit)
        return (z + 1) if z != -1 else limit
    if tag in _FIXED_LEN and _FIXED_LEN[tag] is not None:
        return min(limit, p + _FIXED_LEN[tag])
    if tag == b"\xE5\x02":
        q = p + 4
        for _ in range(2):
            if bytes(data[q:q + 2]) in _CHILDREN[b"\xE4\x02"]:
                break
            z = data.find(b"\x00", q, limit)
            if z == -1:
                return limit
            q = z + 1
        return q
    if tag == b"\xF3\x00" and not _uvset_is_box(data, p, limit):
        n = _u32(data, p) or 0
        return min(limit, p + 4 + n * 8)
    if tag in _COUNTED_LEN:
        n = _u32(data, p) or 0
        return min(limit, p + 4 + n * _COUNTED_LEN[tag])
    if tag in _CHILDREN:
        ok = _CHILDREN[tag]
        q = p + (4 if tag in _COUNTED_BOX else 0)
        prev = None
        while q + 6 <= limit:
            t2 = bytes(data[q:q + 2])
            if t2 not in ok:
                break
            if tag == b"\xF0\x00" and t2 == b"\x01\x00" and prev != b"\xF0\x00":
                break
            e2 = _chunk_span(data, q, limit)
            if e2 <= q or e2 > limit:
                break
            prev = t2
            q = e2
        return q
    return limit


def repair_tpl_offsets(data):
    if len(data) < 6 or _u32(data, 2):
        return bytes(data)
    buf = bytearray(data)

    def fix(pos, limit):
        end = _chunk_span(buf, pos, limit)
        end = max(pos + 6, min(end, limit))
        struct.pack_into("<I", buf, pos + 2, end)
        tag = bytes(buf[pos:pos + 2])
        if tag in _CHILDREN and not (
                tag == b"\xF3\x00" and not _uvset_is_box(buf, pos + 6, end)):
            ok = _CHILDREN[tag]
            q = pos + 6 + (4 if tag in _COUNTED_BOX else 0)
            prev = None
            while q + 6 <= end:
                t2 = bytes(buf[q:q + 2])
                if t2 not in ok:
                    break
                if (tag == b"\xF0\x00" and t2 == b"\x01\x00"
                        and prev != b"\xF0\x00"):
                    break
                nq = fix(q, end)
                if nq <= q:
                    break
                prev = t2
                q = nq
        return end

    fix(0, len(buf))
    return bytes(buf)


def tpl_texture_names(data, a_start, a_end):
    out = []
    p = data.find(b"\x55\x01", a_start, a_end)
    if p == -1:
        return out
    end = _u32(data, p + 2) or a_end
    end = min(end if end > p else a_end, a_end)
    q = p + 10
    while q + 6 <= end:
        if data[q:q + 2] != b"\x56\x01":
            break
        ce = _u32(data, q + 2) or 0
        z = data.find(b"\x00", q + 6, end)
        if z == -1:
            break
        out.append(data[q + 6:z].decode("latin-1", "ignore"))
        q = ce if (ce > q and ce <= end) else z + 1
    return out


_TPL_FILE_CACHE = {}


def load_tpl_file(path):
    try:
        st = os.stat(path)
        key = (path, st.st_mtime, st.st_size)
    except OSError:
        return None
    got = _TPL_FILE_CACHE.get(key)
    if got is not None:
        return got
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError:
        return None
    data = repair_tpl_offsets(raw)
    if len(_TPL_FILE_CACHE) > 128:
        _TPL_FILE_CACHE.clear()
    _TPL_FILE_CACHE[key] = data
    return data


def tpl_sheet(scripts):
    out = {}
    cur = None
    for blk in (scripts or []):
        for line in (blk if isinstance(blk, (list, tuple)) else [blk]):
            if not isinstance(line, str):
                continue
            t = line.strip()
            if not t or any(ord(c) < 32 or ord(c) > 126 for c in t):
                continue
            if t.startswith("[") and t.endswith("]"):
                cur = t[1:-1].strip().lower()
                out.setdefault(cur, {})
                continue
            if cur is None or "=" not in t:
                continue
            k, _s, v = t.partition("=")
            out[cur][k.strip().lower()] = v.strip().strip('"').strip()
    return out


def tpl_scale(scripts):
    v = tpl_sheet(scripts).get("anim_prop", {}).get("scale")
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 1.0
    return f if f > 0.0 else 1.0


_TRK = {b"\xEA\x02": ("pos", 3), b"\xEB\x02": ("rot", 4),
        b"\xEC\x02": ("scl", 3), b"\xED\x02": ("val", 1)}


def _chunks(data, s, e, counted=False):
    p = s + (4 if counted else 0)
    while p + 6 <= e:
        tag = bytes(data[p:p + 2])
        ce = _u32(data, p + 2)
        if not ce or ce <= p or ce > e:
            return
        yield tag, p + 6, ce
        p = ce


_ANIM_KEYS_CACHE = {}


def read_anim_keys(data, a_start=None, a_end=None):
    ck = (id(data), len(data), a_start, a_end)
    hit = _ANIM_KEYS_CACHE.get(ck)
    if hit is not None and hit[0] is data:
        return hit[1]
    got = _read_anim_keys(data, a_start, a_end)
    if len(_ANIM_KEYS_CACHE) > 16:
        _ANIM_KEYS_CACHE.clear()
    _ANIM_KEYS_CACHE[ck] = (data, got)
    return got


def _read_anim_keys(data, a_start=None, a_end=None):
    if a_start is None:
        a_start, a_end = 6, (_u32(data, 2) or len(data))
    out = []
    for tag, s, e in _chunks(data, a_start, a_end):
        if tag != b"\xE8\x02":
            continue
        for t2, s2, e2 in _chunks(data, s, e, counted=True):
            if t2 != b"\xE9\x02":
                continue
            k = {"base_pos": (0.0, 0.0, 0.0),
                 "base_rot": (1.0, 0.0, 0.0, 0.0),
                 "base_scl": (1.0, 1.0, 1.0),
                 "pos": [], "rot": [], "scl": [], "vis": [], "plain": True}
            for t3, s3, e3 in _chunks(data, s2, e2, counted=True):
                if t3 in (b"\xFA\x02", b"\xFB\x02", b"\xFC\x02"):
                    k["plain"] = False
                if t3 == b"\xFA\x02" and e3 - s3 >= 12:
                    k["base_pos"] = struct.unpack_from("<3f", data, s3)
                elif t3 == b"\xFB\x02" and e3 - s3 >= 16:
                    k["base_rot"] = struct.unpack_from("<4f", data, s3)
                elif t3 == b"\xFC\x02" and e3 - s3 >= 12:
                    k["base_scl"] = struct.unpack_from("<3f", data, s3)
                elif t3 in _TRK and e3 - s3 >= 8:
                    name, n_f = _TRK[t3]
                    if name == "val":
                        name = "vis"
                    kind, cnt = struct.unpack_from("<2I", data, s3)
                    used = 4 + n_f * 4
                    stride = max(used, {1: 12, 3: 16, 4: 28, 5: 40}.get(kind, used))
                    cnt = max(0, min(cnt, (e3 - s3 - 8) // stride))
                    blob = bytes(data[s3 + 8:s3 + 8 + cnt * stride])
                    k[name] = [(r[0], r[1:]) for r in
                               struct.iter_unpack("<%df%dx" % (1 + n_f, stride - used), blob)]
            out.append(k)
        break
    return out


def node_anim_index(data, node, key_count=None):
    e = node["end"]
    p = node["off"] + 6
    guard = 0
    while p + 6 <= e and guard < 4096:
        guard += 1
        tag = bytes(data[p:p + 2])
        ceo = _u32(data, p + 2)
        if not ceo or ceo <= p or ceo > e:
            break
        if tag == b"\xFA\x00":
            if p + 10 > len(data):
                return None
            v = _u32(data, p + 6)
            if v == 0xFFFFFFFF:
                return None
            if key_count is not None and v >= key_count:
                return None
            return v
        p = ceo
    return None


def _sample(rows, frame, default):
    if not rows:
        return default
    if frame <= rows[0][0]:
        return rows[0][1]
    if frame >= rows[-1][0]:
        return rows[-1][1]
    lo, hi = 0, len(rows) - 1
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if rows[mid][0] <= frame:
            lo = mid
        else:
            hi = mid
    return rows[lo][1]


VIS_HIDDEN_BELOW = 1.0 / 255.0


def node_hidden(data, nodes, frame, keys=None):
    if frame is None:
        return set()
    if keys is None:
        keys = read_anim_keys(data)
    if not keys:
        return set()
    own = set()
    for i, nd in enumerate(nodes):
        ai = node_anim_index(data, nd, len(keys))
        if ai is None or not (0 <= ai < len(keys)):
            continue
        rows = keys[ai].get("vis") or []
        if not rows:
            continue
        v = _sample(rows, frame, (1.0,))[0]
        if v < VIS_HIDDEN_BELOW:
            own.add(i)
    return subtree_of(nodes, own)


def subtree_of(nodes, roots):
    if not roots:
        return set()
    out = set(roots)
    for i, nd in enumerate(nodes):
        p = nd.get("parent")
        guard = 0
        chain = []
        while p is not None and guard < 256:
            guard += 1
            if p in out:
                out.add(i)
                out.update(chain)
                break
            chain.append(p)
            p = nodes[p].get("parent")
    return out


def _quat_rows(q):
    w, x, y, z = q
    x, y, z = -x, -y, -z
    n = math.sqrt(w * w + x * x + y * y + z * z)
    if n < 1e-9:
        return (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)
    w, x, y, z = w / n, x / n, y / n, z / n
    return (1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w),
            2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w),
            2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y))


def pose_matrix(key, frame):
    p = _sample(key["pos"], frame, key["base_pos"])
    r = _sample(key["rot"], frame, key["base_rot"])
    s = _sample(key["scl"], frame, key["base_scl"])
    m = _quat_rows(r)
    return [m[0] * s[0], m[1] * s[0], m[2] * s[0], 0.0,
            m[3] * s[1], m[4] * s[1], m[5] * s[1], 0.0,
            m[6] * s[2], m[7] * s[2], m[8] * s[2], 0.0,
            p[0], p[1], p[2], 1.0]


def pose_nodes(data, nodes, frame=0.0):
    keys = read_anim_keys(data)
    if not keys:
        return {}
    out = {}
    for i, nd in enumerate(nodes):
        ai = node_anim_index(data, nd, len(keys))
        if ai is None or not (0 <= ai < len(keys)):
            continue
        k = keys[ai]
        if k["plain"]:
            if not (k["pos"] or k["rot"] or k["scl"]) or nd.get("matrix") is None:
                continue
            from wr_tplfile import split
            p, q, z = split(nd["matrix"])
            k = dict(k, base_pos=p, base_rot=q, base_scl=z)
        out[i] = pose_matrix(k, frame)
    return out


def actor_node_world_matrix_posed(nodes, i, posed, skip=()):
    m = list(posed.get(i) or nodes[i]["matrix"])
    p = nodes[i]["parent"]
    guard = 0
    while p is not None and guard < 256:
        guard += 1
        if p not in skip:
            m = _mat4_mul(m, posed.get(p) or nodes[p]["matrix"])
        p = nodes[p]["parent"]
    return m


_SKINS_MEMO = [None, {}]


def read_skins(data, a_start=None, a_end=None):
    if type(data) is not bytes:
        return _read_skins(data, a_start, a_end)
    if _SKINS_MEMO[0] is not data:
        _SKINS_MEMO[:] = [data, {}]
    memo = _SKINS_MEMO[1]
    if (a_start, a_end) not in memo:
        memo[(a_start, a_end)] = _read_skins(data, a_start, a_end)
    return list(memo[(a_start, a_end)])


def _read_skins(data, a_start=None, a_end=None):
    if a_start is None:
        a_start, a_end = 6, (_u32(data, 2) or len(data))
    out = []
    for tag, s, e in _chunks(data, a_start, a_end):
        if tag != b"\xEE\x02":
            continue
        cur = None
        for t2, s2, e2 in _chunks(data, s, e, counted=True):
            if t2 == b"\xEF\x02" and e2 - s2 >= 12:
                nv, nw, _nb = struct.unpack_from("<3I", data, s2)
                pv = []
                if nv and s2 + 12 + nv * 4 <= e2:
                    pv = list(struct.unpack_from("<%dI" % nv, data, s2 + 12))
                cur = {"n_verts": nv, "n_weights": nw, "per_vertex": pv,
                       "weights": [], "offsets": []}
                out.append(cur)
            elif t2 == b"\xF0\x02" and cur is not None:
                p, w = s2, cur["weights"]
                for _ in range(cur["n_weights"]):
                    if p + 8 > e2:
                        break
                    w.append((_u32(data, p),
                              struct.unpack_from("<f", data, p + 4)[0]))
                    p += 8
            elif t2 == b"\xF1\x02" and cur is not None:
                for t3, s3, e3 in _chunks(data, s2, e2):
                    if t3 != b"\xF2\x02":
                        continue
                    z = data.find(b"\x00", s3, e3)
                    if z == -1:
                        continue
                    p, o = z + 1, cur["offsets"]
                    if o:
                        break
                    for _ in range(cur["n_weights"]):
                        if p + 12 > e3:
                            break
                        o.append(struct.unpack_from("<3f", data, p))
                        p += 12
                    break
        break
    return out


def skin_positions(nodes, skin, world_of):
    if not skin or not skin["offsets"] or not skin["weights"]:
        return None
    if len(skin["offsets"]) < skin["n_weights"]:
        return None
    one_bone = not any(c > 1 for c in skin["per_vertex"])
    by_id = {}
    for i, nd in enumerate(nodes):
        nid = nd.get("node_id")
        if nid is not None and nid not in by_id:
            by_id[nid] = i
    out = []
    per = skin["per_vertex"]
    wts = skin["weights"]
    offs = skin["offsets"]
    mats = {}
    j = 0
    for vi in range(skin["n_verts"]):
        n = per[vi] if vi < len(per) else 0
        ax = ay = az = 0.0
        for _ in range(n):
            if j >= len(wts):
                break
            nid, w = wts[j]
            ni = by_id.get(nid)
            if ni is not None:
                m = mats.get(ni)
                if m is None:
                    m = mats[ni] = world_of(ni)
                x, y, z = offs[j]
                if one_bone:
                    w = 1.0
                ax += w * (x * m[0] + y * m[4] + z * m[8] + m[12])
                ay += w * (x * m[1] + y * m[5] + z * m[9] + m[13])
                az += w * (x * m[2] + y * m[6] + z * m[10] + m[14])
            j += 1
        out.append((ax, ay, az))
    return out


def sequences(data, a_start=None, a_end=None):
    if a_start is None:
        a_start, a_end = 6, (_u32(data, 2) or len(data))
    out = []
    for tag, s, e in _chunks(data, a_start, a_end):
        if tag != b"\xE6\x02":
            continue
        for t2, s2, e2 in _chunks(data, s, e, counted=True):
            if t2 != b"\xE7\x02":
                continue
            z = data.find(b"\x00", s2, e2)
            if z == -1 or z + 1 + 12 > e2:
                continue
            nm = data[s2:z].decode("latin-1", "ignore")
            a, b, c = struct.unpack_from("<3f", data, z + 1)
            out.append((nm, a, b, c))
        break
    return out


_IDLE_EXACT = ("IDLE", "ANIM")
_IDLE_PREFIX = ("IDLE", "STAND", "STAY", "WAIT")


def rest_frame(data, a_start=None, a_end=None):
    qs = sequences(data, a_start, a_end)
    if not qs:
        return 0.0
    for nm, a, _b, _d in qs:
        if nm.upper() in _IDLE_EXACT:
            return a
    for nm, a, _b, _d in qs:
        u = nm.upper()
        if any(u.startswith(p) for p in _IDLE_PREFIX):
            return a
    return min(q[1] for q in qs)
