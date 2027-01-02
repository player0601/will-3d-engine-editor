
from wr_sheets import tpl_sheets
import math


BB_FACE_CAMERA = "free"
BB_Y_ONLY = "y"

LEAVES_PREFIX = "leaves_root"


def name_billboard(name):
    n = name or ""
    if "&bbv" in n:
        return BB_Y_ONLY
    if "&bb" in n:
        return BB_FACE_CAMERA
    return None


def is_leaves_root(name):
    return (name or "").startswith(LEAVES_PREFIX)


def tree_leaf_billboards(nodes, actor_class=""):
    if actor_class and actor_class.lower() != "sob_tree":
        return {}
    out = {}
    for i, nd in enumerate(nodes):
        p = nd.get("parent")
        if p is None or not (0 <= p < len(nodes)):
            continue
        pname = nodes[p].get("name") or ""
        if not is_leaves_root(pname):
            continue
        if is_leaves_root(nd.get("name") or ""):
            continue
        if not nd.get("vert_count"):
            continue
        out[i] = BB_Y_ONLY if "_v" in pname else BB_FACE_CAMERA
    return out


def billboard_matrix(centre, eye, mode=BB_FACE_CAMERA, up=(0.0, 1.0, 0.0)):
    dx = eye[0] - centre[0]
    dy = eye[1] - centre[1]
    dz = eye[2] - centre[2]
    if mode == BB_Y_ONLY:
        dy = 0.0
    n = math.sqrt(dx * dx + dy * dy + dz * dz)
    if n < 1e-6:
        return None
    fz = (dx / n, dy / n, dz / n)
    ux, uy, uz = up
    rx = uy * fz[2] - uz * fz[1]
    ry = uz * fz[0] - ux * fz[2]
    rz = ux * fz[1] - uy * fz[0]
    rn = math.sqrt(rx * rx + ry * ry + rz * rz)
    if rn < 1e-6:
        return None
    rx, ry, rz = rx / rn, ry / rn, rz / rn
    ax = fz[1] * rz - fz[2] * ry
    ay = fz[2] * rx - fz[0] * rz
    az = fz[0] * ry - fz[1] * rx
    return [rx, ry, rz, 0.0,
            ax, ay, az, 0.0,
            fz[0], fz[1], fz[2], 0.0,
            0.0, 0.0, 0.0, 1.0]


def apply_billboard(verts, eye, mode=BB_FACE_CAMERA, pivot=None):
    if not verts:
        return verts
    if pivot is not None:
        cx, cy, cz = pivot[0], pivot[1], pivot[2]
    else:
        n = float(len(verts))
        cx = sum(v[0] for v in verts) / n
        cy = sum(v[1] for v in verts) / n
        cz = sum(v[2] for v in verts) / n
    m = billboard_matrix((cx, cy, cz), eye, mode)
    if m is None:
        return verts

    nrm = _plane_normal(verts)
    if nrm is None:
        return verts
    src = _basis_from_normal(nrm)
    if src is None:
        return verts

    out = []
    for (x, y, z) in verts:
        lx, ly, lz = x - cx, y - cy, z - cz
        a = lx * src[0] + ly * src[1] + lz * src[2]
        b = lx * src[3] + ly * src[4] + lz * src[5]
        c = lx * src[6] + ly * src[7] + lz * src[8]
        out.append((cx + a * m[0] + b * m[4] + c * m[8],
                    cy + a * m[1] + b * m[5] + c * m[9],
                    cz + a * m[2] + b * m[6] + c * m[10]))
    return out


def billboard_static(verts, pivot=None):
    if not verts:
        return None
    if pivot is not None:
        c = (pivot[0], pivot[1], pivot[2])
    else:
        n = float(len(verts))
        c = (sum(v[0] for v in verts) / n, sum(v[1] for v in verts) / n,
             sum(v[2] for v in verts) / n)
    nrm = _plane_normal(verts)
    if nrm is None:
        return None
    src = _basis_from_normal(nrm)
    if src is None:
        return None
    return c, src


def billboard_gl_matrix(static, eye, mode=BB_FACE_CAMERA):
    if static is None:
        return None
    c, s = static
    m = billboard_matrix(c, eye, mode)
    if m is None:
        return None
    L = [[0.0] * 3 for _ in range(3)]
    for i in range(3):
        for j in range(3):
            L[i][j] = m[i] * s[j] + m[4 + i] * s[3 + j] + m[8 + i] * s[6 + j]
    t = [c[i] - (L[i][0] * c[0] + L[i][1] * c[1] + L[i][2] * c[2]) for i in range(3)]
    return [L[0][0], L[1][0], L[2][0], 0.0,
            L[0][1], L[1][1], L[2][1], 0.0,
            L[0][2], L[1][2], L[2][2], 0.0,
            t[0], t[1], t[2], 1.0]


def _plane_normal(verts):
    if len(verts) < 3:
        return None
    ax, ay, az = verts[0]
    best = None
    for i in range(1, len(verts) - 1):
        bx, by, bz = verts[i]
        cx, cy, cz = verts[i + 1]
        ux, uy, uz = bx - ax, by - ay, bz - az
        vx, vy, vz = cx - ax, cy - ay, cz - az
        nx = uy * vz - uz * vy
        ny = uz * vx - ux * vz
        nz = ux * vy - uy * vx
        L = math.sqrt(nx * nx + ny * ny + nz * nz)
        if L > 1e-9 and (best is None or L > best[3]):
            best = (nx / L, ny / L, nz / L, L)
    if best is None:
        return None
    return best[0], best[1], best[2]


def _basis_from_normal(nrm):
    nx, ny, nz = nrm
    ux, uy, uz = 0.0 - ny * nx, 1.0 - ny * ny, 0.0 - ny * nz
    if (ux * ux + uy * uy + uz * uz) < 1e-6:
        ux, uy, uz = (1.0, 0.0, 0.0)
    else:
        L = math.sqrt(ux * ux + uy * uy + uz * uz)
        ux, uy, uz = ux / L, uy / L, uz / L
    rx = uy * nz - uz * ny
    ry = uz * nx - ux * nz
    rz = ux * ny - uy * nx
    L = math.sqrt(rx * rx + ry * ry + rz * rz)
    if L < 1e-9:
        return None
    rx, ry, rz = rx / L, ry / L, rz / L
    ax = ny * rz - nz * ry
    ay = nz * rx - nx * rz
    az = nx * ry - ny * rx
    return [rx, ry, rz, ax, ay, az, nx, ny, nz]


class FrameAnim(object):

    __slots__ = ("cols", "rows", "period", "frames", "frame_w", "frame_h",
                 "loop", "node_prefix", "source")

    def __init__(self, cols, rows, period, frames, frame_w, frame_h,
                 loop=1, node_prefix="", source=""):
        self.cols = cols
        self.rows = rows
        self.period = period
        self.frames = frames
        self.frame_w = frame_w
        self.frame_h = frame_h
        self.loop = loop
        self.node_prefix = node_prefix
        self.source = source

    def as_dict(self, phase=0.0):
        return {"cols": self.cols, "rows": self.rows, "period": self.period,
                "phase": phase, "frames": self.frames,
                "frame_w": self.frame_w, "frame_h": self.frame_h,
                "loop": self.loop}


CLASS_FRAME_ANIM = {
    "sfx_flame": FrameAnim(8, 4, 1.5, 30, 60.0, 120.0, 1, "FLAME",
                           "wrsfxFLAME::ProcessMsg @004EB2E0"),
    "wr_ui_cherep": FrameAnim(4, 4, 2.0, 16, 128.0, 128.0, 1, "cherep",
                              "wrUI_SKULL::ProcessMsg @00482260"),
    "sfx_perseus": [
        FrameAnim(1, 4, 0.15, 4, -1.0, -1.0, 1, "lightning_1_&ds",
                  "wrsfxPERSEUS::ProcessMsg @00474070"),
        FrameAnim(1, 4, 0.15, 4, -1.0, -1.0, 1, "lightning_2_&ds",
                  "wrsfxPERSEUS::ProcessMsg @00474070"),
    ],
}


CLASS_RENDER = {
    "sfx_flame": {"node_prefix": "FLAME", "blend": "add",
                  "transparency": (0x40, 255), "const_color": 0xFFAFAFAF,
                  "src": "wrsfxFLAME::ProcessMsg @004EB2E0"},
}


ITEM_SPIN_DEG_PER_SEC = 70.0
ITEM_BOB_PERIOD = 2.0
ITEM_BOB_SCALE = 0.4
ITEM_HEIGHT_DEFAULT = 0.95
ITEM_HEIGHT_DISP_DEFAULT = 0.6


def item_bob(t, height_disp=ITEM_HEIGHT_DISP_DEFAULT, phase=0.0):
    p = ITEM_BOB_PERIOD
    x = (t + phase) % p
    if x < 0.5:
        w = x + x
    elif x <= 1.5:
        w = 1.0 - ((x - 0.5) + (x - 0.5))
    else:
        w = ((x - 1.5) + (x - 1.5)) - 1.0
    return w * (float(height_disp) * ITEM_BOB_SCALE)


def item_spin(t, phase=0.0):
    return ((t + phase) * ITEM_SPIN_DEG_PER_SEC) % 360.0


def item_motion(sheet, t, phase=0.0):
    if not sheet:
        return (0.0, 0.0)
    try:
        hd = float(sheet.get("heightdisp", ITEM_HEIGHT_DISP_DEFAULT))
    except (TypeError, ValueError):
        hd = ITEM_HEIGHT_DISP_DEFAULT
    rotated = str(sheet.get("isrotated", "yes")).strip().lower() not in (
        "no", "0", "false", "off")
    return (item_bob(t, hd, phase),
            item_spin(t, phase) if rotated else 0.0)


def class_blend(cls, node_name):
    e = CLASS_RENDER.get((cls or "").lower())
    if e is None:
        return None
    if not (node_name or "").startswith(e["node_prefix"]):
        return None
    return e.get("blend")


CLASS_TEMPLATE = {
    "ai_amur": "ai_amur",
    "ai_atlas": "ai_atlas",
    "ai_bird": "ai_bird",
    "ai_cent": "ai_cent",
    "ai_cerber": "ai_cerber",
    "ai_croc": "ai_croc",
    "ai_cyclop": "ai_cyclop",
    "ai_diskobolus": "ai_diskobolus",
    "ai_gefest": "ai_gefest",
    "ai_glad_knife": "ai_glad",
    "ai_glad_mace": "ai_glad",
    "ai_lion": "ai_lion",
    "ai_medusa": "ai_medusa",
    "ai_mino": "ai_mino",
    "ai_mino_atrium": "ai_mino",
    "ai_rat": "ai_rat",
    "ai_satyr": "ai_satyr",
    "ai_skel": "ai_skel",
    "ai_skel_kamik": "ai_skel",
    "ai_sketavr": "ai_sketavr",
    "ai_tiger": "ai_tiger",
    "ai_zevs": "ai_zevs",
    "item": "item",
}

_CLASS_ORDER = sorted(CLASS_TEMPLATE, key=len, reverse=True)


def class_template(cls):
    c = (cls or "").strip()
    if not c:
        return None
    for reg in _CLASS_ORDER:
        if c.startswith(reg):
            return CLASS_TEMPLATE[reg]
    return None


CLASS_START_SEQ = {
    "ai_cyclop": ("APPEAR", "aiCYCLOP::EvalAnimGoalSeq @0043BB10"),
}
CLASS_START_SEQ_SUFFIX = {
    ("ai_cyclop", "_mini"): "IDLE",
}


def class_start_sequence(cls, sheet=None):
    return class_variant(cls, sheet)["seq"]


CLASS_SUFFIXES = {
    "ai_*": [
        ("_sniper", "aiNPC_WR::ParseNameClass @0044A720: never leaves its "
                    "spot and fires from range (flag 0x40000, view 800)"),
        ("_niche", "aiNPC_WR::ParseNameClass: waits in a niche; needs a "
                   "waypoint, or the log says 'AI _niche actor has no "
                   "waypoint'"),
    ],
    "ai_skel": [
        ("_sword", "aiSKEL_SPEAR::ParseNameClass @00450D70: carries the "
                   "sword (and the big shield)"),
        ("_spear", "carries javelins. Tested BEFORE _sword, so a name with "
                   "both is a spearman"),
        ("_flexible", "picks sword or spear at random, 50/50, at INIT"),
        ("_lay", "aiSKEL_GENERIC::ParseNameClass @00450120: lies on the "
                 "floor and gets up (STAND_SPEAR / STAND_REG_SWORD)"),
        ("_grave", "rises out of a grave; also lying, and 1.8x slower to "
                   "get up"),
        ("(none)", "with neither weapon named, SetupWeaponByDistance picks "
                   "the spear when the player is more than 32 units away "
                   "at INIT -- which in practice is always"),
    ],
    "ai_skel_kamik": [
        ("", "a different class altogether, aiSKEL_SWORD: sword, SMALL "
             "shield, and it runs at you from the first frame (SW_RUN)"),
    ],
    "ai_glad_knife": [
        ("_fat", "aiGLAD_GENERIC::ParseNameClass @00440E00: the heavy "
                 "body, its own _FAT_ sequences, and a different helmet"),
    ],
    "ai_glad_mace": [
        ("_fat", "aiGLAD_GENERIC::ParseNameClass @00440E00: the heavy "
                 "body and its own _FAT_ sequences -- IDLE_FAT_MACE, which "
                 "leaves the helmet off"),
    ],
    "ai_cyclop": [
        ("_mini", "aiCYCLOP::ParseNameClass @0043B5C0: half size, and "
                  "starts standing in IDLE instead of face down in APPEAR"),
    ],
    "ai_mino": [
        ("_gen2", "aiMINO::ParseNameClass @004487A0: the red, smaller, berserk one"),
        ("_statue", "starts as a statue"),
        ("_atrium", "lev_1_5_atrium's minotaur"),
    ],
    "ai_tiger": [
        ("_lion", "aiTIGER::ParseNameClass @004546A0: the lion (same class)"),
        ("_arena", "the arena version"),
    ],
    "ai_gefest": [("_mini", "the small Hephaestus")],
    "ai_medusa": [("_mini", "the small Medusa")],
    "ai_zevs": [("_mini", "the small Zeus")],
    "ai_atlas": [("_stairs", "aisATLAS::ParseNameClass @0042A870: the stairway "
                             "atlas")],
    "ai_diskobolus": [("_walk", "aisSTATUE::ParseNameClass @0042E9B0: a statue that "
                                "walks")],
}


def class_variant(cls, sheet=None):
    out = {"seq": None, "hide": frozenset(), "weapon": None}
    c = (cls or "").strip().lower()
    if not c:
        return out
    if c.startswith(PLAYER_TEMPLATE + "#"):
        return player_variant(c)
    reg = next((r for r in _CLASS_ORDER if c.startswith(r)), None)
    if reg is None:
        return out
    sheet = sheet or {}

    def _flag(sec, key):
        sec_d = sheet.get(sec) or sheet.get(sec.lower()) or {}
        v = str(sec_d.get(key.lower(), "")).strip().strip('"').lower()
        return v in ("1", "yes", "true", "on")

    if reg == "ai_skel_kamik":
        out["seq"] = "SW_RUN"
        out["weapon"] = "sword"
        return out

    if reg == "ai_skel":
        sniper = "_sniper" in c
        niche = ("_niche" in c) or _flag("AI_PROP", "isNiche")
        if sniper:
            weapon = "spear"
        elif niche:
            weapon = "sword"
        elif "_spear" in c:
            weapon = "spear"
        elif "_sword" in c:
            weapon = "sword"
        else:
            weapon = "spear"
        lying = ("_lay" in c) or ("_grave" in c)
        if weapon == "spear":
            out["seq"] = "STAND_SPEAR" if lying else "IDLE_SPEAR"
            hide = {"SWORD_&lod"}
        else:
            out["seq"] = "STAND_REG_SWORD" if lying else "IDLE_SWORD"
            hide = {"SPEAR_&lod"}
        out["hide"] = frozenset(hide)
        out["weapon"] = weapon
        return out

    if reg in ("ai_glad_knife", "ai_glad_mace"):
        fat = "_fat" in c
        kind = "KNIFE" if reg == "ai_glad_knife" else "MACE"
        out["seq"] = "IDLE_%s%s" % ("FAT_" if fat else "", kind)
        out["weapon"] = kind.lower()
        return out

    if reg == "ai_bird":
        out["seq"] = "FLY"
        return out

    for (r, suf), seq in CLASS_START_SEQ_SUFFIX.items():
        if r == reg and suf in c:
            out["seq"] = seq
            return out
    got = CLASS_START_SEQ.get(reg)
    out["seq"] = got[0] if got else None
    return out


CLASS_SCALE_SUFFIX = {
    ("ai_cyclop", "_mini"): 0.5,
}


def class_scale(cls):
    c = (cls or "").strip().lower()
    if not c:
        return 1.0
    for reg in _CLASS_ORDER:
        if not c.startswith(reg):
            continue
        out = 1.0
        for (r, suf), f in CLASS_SCALE_SUFFIX.items():
            if r == reg and suf in c:
                out *= f
        return out
    return 1.0


def sheet_scale(sheet_sections):
    sec = (sheet_sections or {}).get("AI_PROP") or {}
    try:
        v = float(str(sec.get("size", "")).strip())
    except (TypeError, ValueError):
        return 1.0
    return v if v > 0.0 else 1.0


CLASS_TEX_REPLACE = {
    "ai_glad_knife": {
        "knife": {"gladiator_01a": "gladiator_01b"},
        "src": "aiGLAD_KNIFE::ProcessINIT_LEVEL @004417A0",
    },
    "ai_skel": {
        "blue": {"armour1": "armour1a", "armour2": "armour2a"},
        "src": "aiSKEL_GENERIC::GetBlueClothes @00450280",
    },
}


def class_tex_replace(cls, sheet=None):
    c = (cls or "").strip().lower()
    if not c:
        return {}
    if c.startswith(PLAYER_TEMPLATE + "#"):
        return player_tex_replace(c)
    e = None
    for reg in _CLASS_ORDER:
        if c.startswith(reg) and reg in CLASS_TEX_REPLACE:
            e = CLASS_TEX_REPLACE[reg]
            break
    if e is None:
        return {}
    if c.startswith("ai_glad_knife"):
        return dict(e["knife"])
    if not c.startswith("ai_skel"):
        return {}
    if "kamik" in c:
        return dict(e["blue"])
    v = class_variant(c, sheet)
    if "_sniper" in c:
        return {}
    if v.get("weapon") == "sword" or "_flexible" in c:
        return dict(e["blue"])
    return {}


def class_frame_anim(cls, node_name):
    fa = CLASS_FRAME_ANIM.get((cls or "").lower())
    if fa is None:
        return None
    for one in (fa if isinstance(fa, (list, tuple)) else (fa,)):
        if (node_name or "").startswith(one.node_prefix):
            return one
    return None


def frame_index(anim, t, phase=0.0):
    period = anim["period"] if isinstance(anim, dict) else anim.period
    frames = anim["frames"] if isinstance(anim, dict) else anim.frames
    if period <= 0:
        return 0
    n = max(1, int(frames))
    tt = (t + phase) % period
    return max(0, min(n - 1, int(round((tt / period) * n))))


def frame_cell(anim, idx, tex_w=0, tex_h=0):
    d = anim if isinstance(anim, dict) else anim.as_dict()
    cols = max(1, int(d["cols"]))
    rows = max(1, int(d["rows"]))
    fw, fh = d.get("frame_w", -1.0), d.get("frame_h", -1.0)
    du, dv = 1.0 / cols, 1.0 / rows
    if fw > 0 and fh > 0 and tex_w > 0 and tex_h > 0:
        du = fw / float(tex_w)
        dv = fh / float(tex_h)
    col = idx % cols
    row = idx // cols
    return (col * du, row * dv, du, dv)


def instance_phase(name):
    h = 0
    for ch in (name or ""):
        h = (h * 131 + ord(ch)) & 0xFFFFFFFF
    return (h % 1000) / 1000.0


TRAMPOLINE_DEFAULT_HEIGHT = 20.0


def _sheet_kv(text, section):
    out = {}
    inside = False
    for raw in (text or "").splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            inside = line[1:-1].strip().lower() == section.lower()
            continue
        if not inside or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip().lower()] = v.strip().strip('"').strip()
    return out


def trampoline_params(script):
    if "[TRAMPOLINE]" not in (script or "").upper().replace(" ", ""):
        if "TRAMPOLINE" not in (script or "").upper():
            return None
    kv = _sheet_kv(script, "TRAMPOLINE")
    if not kv:
        return None

    def f(key, default):
        try:
            return float(kv[key])
        except (KeyError, ValueError):
            return default

    explicit = "height" in kv
    return {"height": f("height", TRAMPOLINE_DEFAULT_HEIGHT),
            "height_explicit": explicit,
            "speedxz": f("speedxz", 0.0),
            "randshift": f("randshift", 0.0),
            "target": kv.get("target", "")}


def derived_height(distance):
    if distance < 20.0:
        return 15.0
    if distance > 60.0:
        return 30.0
    return (distance - 20.0) * 0.375 + 15.0


def is_trampoline(s):
    cls = (getattr(s, "cls", "") or "").strip().lower()
    tpl = (getattr(s, "tpl", "") or "").strip().lower()
    return "trampoline" in (cls or tpl)


def trampoline_orphans(doc):
    return [s for s in (getattr(doc, "snias", None) or [])
            if trampoline_params(getattr(s, "script", "") or "") is not None
            and not is_trampoline(s)]


def is_katapult(s):
    return (getattr(s, "cls", "") or "").strip().lower() == "sob_katapult"


def katapult_params(script):
    kv = _sheet_kv(script, "KATAPULT")
    try:
        h = float(kv["height"])
    except (KeyError, ValueError):
        h = TRAMPOLINE_DEFAULT_HEIGHT
    return {"height": h, "height_explicit": True, "speedxz": 0.0,
            "randshift": 0.0, "target": kv.get("target", ""), "kind": "katapult"}


def _full_sheet(doc, s):
    t = tpl_sheets(doc)
    ed = getattr(doc, "tpl_script_edits", None) or {}
    for n in (s.tpl, s.cls, s.name):
        if n and (n in ed or n in t):
            return (ed.get(n, t.get(n)) or "") + "\n" + (s.script or "")
    return s.script or ""


def throw_params(doc, s):
    if is_katapult(s):
        return katapult_params(_full_sheet(doc, s))
    p = trampoline_params(_full_sheet(doc, s))
    if p is not None:
        p["kind"] = "trampoline"
    return p


def throw_start(doc, s):
    if is_katapult(s):
        for am in doc.actor_meshes_for(s):
            if (am.node or "").lower().startswith("chasha") and am.verts:
                lo = [min(v[i] for v in am.verts) for i in range(3)]
                hi = [max(v[i] for v in am.verts) for i in range(3)]
                return tuple((lo[i] + hi[i]) * 0.5 for i in range(3))
    return tuple(s.pos)


def trampolines(doc, strict=True):
    snias = getattr(doc, "snias", None) or []
    throwers = [s for s in snias if is_trampoline(s) or is_katapult(s)] if strict else snias
    if not throwers:
        return []
    by_name = {}
    for s in snias:
        if s.name:
            by_name.setdefault(s.name, s)
    out = []
    for s in throwers:
        p = throw_params(doc, s)
        if p is None:
            continue
        tgt = by_name.get(p["target"]) if p["target"] else None
        h = p["height"]
        if tgt is not None and not p["height_explicit"]:
            dx = tgt.pos[0] - s.pos[0]
            dz = tgt.pos[2] - s.pos[2]
            h = derived_height(math.hypot(dx, dz))
        out.append((s, p, h, tgt))
    return out


PLAYER_GRAVITY = 30.0
PLAYER_GRAVITY_WATER = 2.0


def pad_facing(snia):
    m = getattr(snia, "m16", None) or getattr(snia, "matrix", None)
    if not m or len(m) < 11:
        return (0.0, 0.0, 1.0)
    z = (float(m[8]), float(m[9]), float(m[10]))
    n = math.sqrt(z[0] * z[0] + z[1] * z[1] + z[2] * z[2])
    if n < 1e-6:
        return (0.0, 0.0, 1.0)
    return (z[0] / n, z[1] / n, z[2] / n)


def launch_solution(pad_pos, apex, target_pos=None, speedxz=0.0,
                    facing=(0.0, 0.0, 1.0), g=PLAYER_GRAVITY):
    g = abs(float(g)) or PLAYER_GRAVITY
    vy = math.sqrt(2.0 * g * max(0.0, float(apex)))
    out = {"mode": "free", "vy": vy, "gravity": g, "apex": float(apex),
           "time": 0.0, "speed_xz": 0.0, "dir": (0.0, 0.0, 0.0),
           "landing": tuple(pad_pos), "solved": True, "reason": ""}
    if target_pos is not None:
        out["mode"] = "target"
        dx = target_pos[0] - pad_pos[0]
        dz = target_pos[2] - pad_pos[2]
        dy = pad_pos[1] - target_pos[1]
        disc = vy * vy + 2.0 * g * dy
        if disc < 0.0:
            out["solved"] = False
            out["reason"] = ("the target is more than %.1f units above the "
                             "pad, so the arc never reaches its height and "
                             "the engine throws straight up instead"
                             % float(apex))
            out["time"] = vy / g if g else 0.0
            return out
        t = (vy + math.sqrt(disc)) / g
        d = math.hypot(dx, dz)
        out["time"] = t
        out["speed_xz"] = (d / t) if t > 1e-6 else 0.0
        out["dir"] = (dx / d, 0.0, dz / d) if d > 1e-6 else (0.0, 0.0, 0.0)
        out["landing"] = tuple(target_pos)
        return out

    out["speed_xz"] = abs(float(speedxz))
    fx, _fy, fz = facing
    fn = math.hypot(fx, fz)
    out["dir"] = (fx / fn, 0.0, fz / fn) if fn > 1e-6 else (0.0, 0.0, 0.0)
    out["time"] = 2.0 * vy / g if g else 0.0
    out["landing"] = (pad_pos[0] + out["dir"][0] * out["speed_xz"] * out["time"],
                      pad_pos[1],
                      pad_pos[2] + out["dir"][2] * out["speed_xz"] * out["time"])
    return out


def launch_path(pad_pos, sol, steps=24):
    g = sol["gravity"]
    vy = sol["vy"]
    t_end = sol["time"]
    dx, _dy, dz = sol["dir"]
    v = sol["speed_xz"]
    if t_end <= 1e-6:
        return [tuple(pad_pos)]
    pts = []
    for i in range(steps + 1):
        t = t_end * i / float(steps)
        pts.append((pad_pos[0] + dx * v * t,
                    pad_pos[1] + vy * t - 0.5 * g * t * t,
                    pad_pos[2] + dz * v * t))
    return pts


def apex_point(pad_pos, sol):
    g, vy = sol["gravity"], sol["vy"]
    if g <= 0:
        return tuple(pad_pos)
    t = min(vy / g, sol["time"] or vy / g)
    dx, _dy, dz = sol["dir"]
    v = sol["speed_xz"]
    return (pad_pos[0] + dx * v * t,
            pad_pos[1] + vy * t - 0.5 * g * t * t,
            pad_pos[2] + dz * v * t)


def describe_trampoline(params, apex, target, sol=None):
    if params.get("kind") == "katapult":
        out = ["Throws whoever stands in the cup %.1f units up when it plays SHOOT." % apex]
        if target is None:
            out.append("BUT it has no target in this level, so the throw goes nowhere useful. "
                       "Set target in its [KATAPULT] script.")
        elif sol is not None and not sol["solved"]:
            out.append("BUT %s." % sol["reason"])
        else:
            out.append("It lands you on %s%s." % (target.name, "" if sol is None else
                       ", %.1f s in the air" % sol["time"]))
        return out
    out = ["Throws you %.1f units up: vy = sqrt(2 * g * height), so height is "
           "the apex RISE, not a speed." % apex]
    if not params["height_explicit"] and target is not None:
        out.append("height is not set, so the engine derived it from the "
                   "distance to %s." % target.name)
    elif not params["height_explicit"]:
        out.append("height is not set, so it is the default 20.")
    if target is not None:
        if sol is not None and not sol["solved"]:
            out.append("BUT %s." % sol["reason"])
        else:
            out.append("Aimed at %s: the flight time is solved from the "
                       "height and the horizontal speed is whatever covers "
                       "the distance in it, so the arc LANDS on the target "
                       "rather than travelling to it in a straight line."
                       % target.name)
            if sol is not None:
                out.append("%.2f s in the air, %.1f units/s across."
                           % (sol["time"], sol["speed_xz"]))
        out.append("speedXZ is not read at all while a target is set.")
    elif params["speedxz"]:
        out.append("No target, so the arc follows the pad's own facing at "
                   "%.1f units/s and comes back down to the pad's height."
                   % params["speedxz"])
        if sol is not None:
            out.append("%.2f s in the air, landing %.1f units away."
                       % (sol["time"], sol["speed_xz"] * sol["time"]))
    else:
        out.append("No target and no speedXZ, so it is a straight-up bounce.")
    if params["randshift"]:
        out.append("randShift %.1f scatters the landing point." %
                   params["randshift"])
    out.append("Gravity is the player's 30 units/s^2 (2 underwater), which "
               "sets the timing; the apex height is the same whatever it is.")
    return out


FREEZE_CLASSES = {
    "dynamic",
    "sob_blade",
    "sob_geyser",
    "sob_niche",
    "sob_spike",
    "sob_tra_altar",
    "sob_tra_camera",
}

REVERSE_CLASSES = {"door"}


def anim_interrupt(cls, seq_names=()):
    c = (cls or "").lower()
    if c in REVERSE_CLASSES:
        return "reverse"
    if c in FREEZE_CLASSES:
        return "freeze"
    up = set(str(x).upper() for x in (seq_names or ()))
    if {"OPEN", "CLOSE"} <= up:
        return "reverse"
    return "restart"


INTERRUPT_NOTE = {
    "reverse": ("Reverses mid-way: interrupt it half open and CLOSE picks up "
                "from there. doorDOOR mirrors the playback cursor into the "
                "other sequence (duration - animTime); it is the only class "
                "that does."),
    "freeze": ("Freezes mid-way: STOP leaves the playback cursor where it is "
               "and the frame simply stops being advanced, so it holds that "
               "pose and TOGGLE resumes from it. Every $DYN class behaves "
               "this way."),
    "restart": ("Plays from the start: interrupting it and starting again "
                "begins at frame 0."),
}


SHIPPED_ENEMY_CLASSES = (
    "ai_amur", "ai_amur_sniper", "ai_atlas", "ai_atlas_air",
    "ai_atlas_stairs", "ai_atlas_walk", "ai_bird", "ai_cent", "ai_cerber",
    "ai_croc", "ai_cyclop", "ai_cyclop_mini", "ai_cyclop_mini_sniper",
    "ai_cyclops_mini", "ai_cyclops_mini_sniper", "ai_diskobolus",
    "ai_diskobolus_walk", "ai_gefest", "ai_gefest_mini", "ai_glad_knife",
    "ai_glad_knife_fat", "ai_glad_knife_fat_sniper", "ai_glad_knife_sniper",
    "ai_glad_mace", "ai_glad_mace_fat", "ai_glad_mace_fat_sniper",
    "ai_glad_mace_sniper", "ai_lion", "ai_medusa", "ai_mino",
    "ai_mino_atrium", "ai_mino_gen2", "ai_mino_gen2_sniper",
    "ai_mino_sniper", "ai_rat", "ai_satyr", "ai_satyr_sniper", "ai_sketavr",
    "ai_skel_flexible", "ai_skel_grave", "ai_skel_grave_sword",
    "ai_skel_kamik", "ai_skel_spear", "ai_skel_spear_lay", "ai_skel_sword",
    "ai_skel_sword_lay", "ai_skel_sword_niche", "ai_tiger", "ai_zevs",
)

ENEMY_TEMPLATES = tuple(sorted(
    {v for v in CLASS_TEMPLATE.values() if v.startswith("ai_")}
    | {"ai_perseus", "ai_sphinx", "ai_mino_small", "ai_skeletavr"}))


def describe_class(cls):
    c = (cls or "").strip().lower()
    reg = next((r for r in _CLASS_ORDER if c.startswith(r)), None)
    if reg is None:
        return ""
    parts = ["reads %s.tpl" % CLASS_TEMPLATE[reg]]
    rest = c[len(reg):]
    seen = []
    for key in (reg, "ai_*"):
        for suf, what in CLASS_SUFFIXES.get(key, ()):
            if suf and suf.startswith("_") and suf in rest and suf not in seen:
                seen.append(suf)
                parts.append("%s: %s" % (suf, what.split(": ", 1)[-1]))
    if reg == "ai_skel_kamik":
        parts.append(CLASS_SUFFIXES["ai_skel_kamik"][0][1])
    v = class_variant(c)
    if v.get("seq"):
        parts.append("starts in %s" % v["seq"])
    return " - ".join(parts)


PLAYER_SKINS = (
    ("UI_SKIN_1", "Will Rock",       "Skin_01", {}),
    ("UI_SKIN_2", "Euro Rock",       "Skin_02", {}),
    ("UI_SKIN_3", "Willemina Rock",  "Skin_03", {}),
    ("UI_SKIN_4", "Willy the Kid",   "Skin_04", {}),
    ("UI_SKIN_5", "Dominatrix",      "Skin_03",
     {"emma_skin1_01": "emma_skin2_01", "emma_skin1_02": "emma_skin2_02"}),
    ("UI_SKIN_6", "Willie El Rocko", "Skin_05", {}),
)
PLAYER_TEMPLATE = "player_mp"
PLAYER_START_SEQ = "IDLE1_HAND"


def player_skin_class(index):
    i = int(index) % len(PLAYER_SKINS)
    return "%s#skin%d" % (PLAYER_TEMPLATE, i)


def _player_skin_of(c):
    try:
        return int(c.split("#skin", 1)[1]) % len(PLAYER_SKINS)
    except (IndexError, ValueError):
        return 0


def player_variant(c):
    i = _player_skin_of(c)
    node = PLAYER_SKINS[i][2]
    others = {s[2] for s in PLAYER_SKINS} - {node}
    return {"seq": PLAYER_START_SEQ, "hide": frozenset(others),
            "weapon": None, "skin": i}


def player_tex_replace(c):
    return dict(PLAYER_SKINS[_player_skin_of(c)][3])


CLASS_HIDE = {
    "sfx_portal": {"emitter"},
    "sfx_perseus": {"emitter"},
    "ai_sphinx": {"flame_emitter"},
    "sfx_altar": {"emitter_top", "emitter_bottom"},
    "sfx_water_stream": {"emitter"},
}
CLASS_EMIT_NODES = {
    "sfx_portal": {"emitter"},
    "sfx_perseus": {"emitter"},
    "sfx_altar": {"emitter_top", "emitter_bottom"},
    "sfx_water_stream": {"emitter"},
    "sfx_fountain": {"&h_&nc_AreaTop", "&h_&nc_AreaMed", "&h_&nc_AreaBot",
                     "&h_&nc_AreaDrops"},
}
CLASS_REBIND_AREA = {"sfx_perseus"}
CLASS_SPAWNS = {
    "ai_sphinx": [("sfx_flame", "flame_source", None)],
    "ai_perseus": [("sfx_perseus", None, ("AI_STATUE", "isActive"))],
}


CLASS_LOOP_SEQ = {
    "sfx_perseus": "EFFECT",
    "sfx_altar": "move",
}


def class_loop_seq(cls):
    k = _class_key(cls, CLASS_LOOP_SEQ)
    return CLASS_LOOP_SEQ[k] if k else None


def _class_key(cls, table):
    c = (cls or "").strip().lower()
    for k in sorted(table, key=len, reverse=True):
        if c.startswith(k):
            return k
    return None


def class_hide(cls):
    k = _class_key(cls, CLASS_HIDE)
    return set(CLASS_HIDE[k]) if k else set()


def class_rebinds_area(cls):
    return _class_key(cls, dict.fromkeys(CLASS_REBIND_AREA)) is not None


def class_sheet_hide(cls, sheet=None):
    c = (cls or "").strip().lower()
    sheet = sheet or {}
    if c.startswith("sfx_altar") and not c.startswith("sfx_altar_"):
        v = str((sheet.get("ALTAR") or {}).get("isnotop", "")).strip()
        if v.strip('"').lower() in ("1", "yes", "true", "on"):
            return {"top_dummy"}
    return set()


def class_emit_nodes(cls):
    k = _class_key(cls, CLASS_EMIT_NODES)
    return set(CLASS_EMIT_NODES[k]) if k else set()


def class_spawns(cls, sheet=None):
    k = _class_key(cls, CLASS_SPAWNS)
    if not k:
        return []
    out = []
    sheet = sheet or {}
    for child, node, flag in CLASS_SPAWNS[k]:
        if flag:
            sec = sheet.get(flag[0]) or sheet.get(flag[0].lower()) or {}
            v = str(sec.get(flag[1].lower(), "")).strip().strip('"').lower()
            if v in ("0", "no", "false", "off"):
                continue
        out.append((child, node))
    return out


def is_sfx_class(cls):
    return (cls or "").strip().lower().startswith("sfx_")
