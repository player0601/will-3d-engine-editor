
import math
import re

FLAGS = {
    "&ln":    ("unlit",
               "sets objOBJ flag 8 -- the object is excluded from lighting and "
               "from the baked lightmap pass",
               "confirmed"),
    "&lt":    ("(inert here)",
               "strstr is called and the result is THROWN AWAY in this build, "
               "so the token does nothing. It is still all over the shipped "
               "data, always paired with &ln, so it clearly meant something in "
               "the tools -- it just has no effect at load.",
               "confirmed inert"),
    "&ds":    ("double-sided",
               "sets objOBJ flag 4 -- back faces are not culled",
               "confirmed"),
    "&nc":    ("no collision",
               "sets objOBJ flag 0x40000",
               "confirmed"),
    "&nch":   ("no collision (hierarchy)",
               "SetStateProcYes(0x40000) -- the same bit, but applied through "
               "the state machine so it propagates to children",
               "confirmed"),
    "&nf":    ("no fog",
               "sets objOBJ flag 0x10",
               "inferred from the bit"),
    "&ns":    ("no shadow",
               "sets objOBJ flag 0x20",
               "inferred from the bit"),
    "&vis":   ("visibility-tested",
               "SetStateProcYes(0x20000) -- opts the object into the domain "
               "visibility system",
               "inferred"),
    "&mmlod": ("mipmap/LOD",
               "sets objOBJ flag 0x800",
               "inferred from the bit"),
    "&fl":    ("flare/flag",
               "sets objOBJ+0xC flag 1",
               "inferred"),
    "&ds ":   (None, None, None),
    "&trda":  ("depth-sorted alpha",
               "SetStateRendYes(0x1000)",
               "inferred"),
    "&trf":   ("transparency variant F",
               "SetStateRendYes(0x2000000)",
               "inferred"),
    "&trs":   ("transparency variant S",
               "SetStateRendYes(0x4000000)",
               "inferred"),
    "&trl":   ("transparency variant L",
               "SetStateRendYes(0x8000000)",
               "inferred"),
    "&bb":    ("billboard",
               "attaches objMOD_BILLBOARD -- the object always faces the camera",
               "confirmed"),
    "&bbv":   ("billboard, vertical axis only",
               "attaches objMOD_BILLBOARD with flag 0x2000, so it spins about "
               "Y only. Implies &bb, which strstr also matches.",
               "confirmed"),
    "&plrc":  ("collides with the PLAYER only",
               "gsLVL_SYSTEM::SetExtraObjFlags @0051FF80 sets flags 0x1008, "
               "which keeps the object out of the render list and out of the "
               "generic collision test. plrCDT_REFINE::IsInclObj @00422570 "
               "then returns 1 for any name containing &plrc, BEFORE it looks "
               "at the flags -- so the player is stopped by it. "
               "aiCDT_REFINE::IsInclObj has no such clause for &plrc, falls "
               "through to the generic test and rejects it, so enemies walk "
               "straight through. Invisible either way.",
               "confirmed"),
    "&aic":   ("collides with ENEMIES only",
               "the exact mirror of &plrc: the same 0x1008, and "
               "aiCDT_REFINE::IsInclObj @00533B40 returns 1 for the tag while "
               "the player's filter does not. Put both tags in one name to "
               "stop everyone.",
               "confirmed"),
    "&h":     ("invisible collision hull",
               "SetExtraObjFlags sets 0x11008 -- the 0x10000 is the override "
               "bit BOTH refine filters accept, so unlike &plrc/&aic this one "
               "stops everybody while staying invisible. Adding &nc to the "
               "same name drops it to a bare 0x8: invisible and colliding "
               "with nothing at all.",
               "confirmed"),
    "&dom":   ("trigger volume",
               "SetStateProcYes(0x40008) plus SetStateYes(0x38): invisible, "
               "no collision, unlit. The tag alone does NOT make it a domain "
               "-- each domain system claims volumes by its own longer "
               "substring (&dom_ai, &dom_tpt, ...) and a name with a bare "
               "&dom is claimed by none of them.",
               "confirmed"),
    "kukla":  ("dummy",
               "sets objOBJ flag 0x20, the same bit as &ns. Russian for "
               "'doll' -- a stand-in mesh.",
               "confirmed"),
}
FLAGS.pop("&ds ", None)

VALUED = {
    "&tra": ("&tra_%d", ["alpha"], "alpha blend",
             "SetTransparency(mode 0x40, alpha) -- alpha defaults to 255 when "
             "the number is missing or unparseable"),
    "&trb": ("&trb_%d", ["alpha"], "alpha blend (mode B)",
             "SetTransparency(mode 0x80, alpha), same default"),
    "&cc":  ("&cc_%x", ["argb"], "constant colour",
             "SetConstColor(argb). Unlike every other valued token this one "
             "LOGS on a parse failure: 'Cannot read constant color for object'"),
    "&atf": ("&atf_%d_%d_%f_%f_%d_%f_%f",
             ["rows", "cols", "period", "phase", "frames", "frame_w", "frame_h"],
             "sprite-sheet animation",
             "attaches objMOD_TEX_FRAME_ANIM with loop=1. Needs at least 3 "
             "fields; fewer logs 'Cannot read texture animation parameters'"),
    "&atu": ("&atu_%f", ["period"], "U scroll",
             "objMOD_TEX_SCROLL on material pass 0. Negative scrolls the other "
             "way; a period of ~0 means no modifier is attached"),
    "&atv": ("&atv_%f", ["period"], "V scroll",
             "objMOD_TEX_SCROLL on material pass 0"),
    "&atdu": ("&atdu_%f", ["period"], "U scroll, second pass",
              "objMOD_TEX_SCROLL constructed with pass index 2 -- it scrolls "
              "the DETAIL pass, not the diffuse one"),
    "&atdv": ("&atdv_%f", ["period"], "V scroll, second pass",
              "objMOD_TEX_SCROLL on material pass 2"),
    "&ab":  ("&ab_%f_%f_%f_%f", ["a", "b", "c", "d"], "blink transparency",
             "attaches objMOD_BLINK_TRANSP; one field is enough, the rest "
             "default to 0"),
}

_PREFIX_PAIRS = (("&nch", "&nc"), ("&bbv", "&bb"), ("&atdu", "&atu"),
                 ("&atdv", "&atv"))

_NUM = r"[-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?"


def _scan_valued(name, token, fields):
    i = name.find(token)
    if i < 0:
        return None
    rest = name[i + len(token):]
    hexmode = token == "&cc"
    pat = r"[_\s]*(" + (r"[0-9A-Fa-f]+" if hexmode else _NUM) + r")"
    out = {}
    pos = 0
    for f in fields:
        m = re.match(pat, rest[pos:])
        if not m:
            break
        try:
            out[f] = int(m.group(1), 16) if hexmode else float(m.group(1))
        except ValueError:
            break
        pos += m.end()
    return out


def parse(name):
    name = name or ""
    flags = set()
    for tok in FLAGS:
        if tok in name:
            flags.add(tok)
    for long_tok, short_tok in _PREFIX_PAIRS:
        if long_tok in flags and name.count(short_tok) == name.count(long_tok):
            flags.discard(short_tok)

    values = {}
    for tok, (_fmt, fields, _lbl, _doc) in VALUED.items():
        got = _scan_valued(name, tok, fields)
        if got is not None:
            values[tok] = got
    for long_tok, short_tok in _PREFIX_PAIRS:
        if long_tok in values and short_tok in values:
            if name.find(short_tok) == name.find(long_tok) + 2:
                values.pop(short_tok, None)
    return {"flags": flags, "values": values}


def unlit(name):
    return "&ln" in (name or "")


def double_sided(name):
    return "&ds" in (name or "")


def no_collision(name):
    n = name or ""
    return "&nc" in n


def billboard(name):
    n = name or ""
    return ("&bb" in n, "&bbv" in n)


def transparency(name):
    p = parse(name)
    for tok, mode in (("&tra", 0x40), ("&trb", 0x80)):
        if tok in p["values"]:
            a = p["values"][tok].get("alpha", 255.0)
            return (mode, max(0, min(255, int(round(a)))))
    return None


def const_color(name):
    p = parse(name)
    v = p["values"].get("&cc")
    if not v or "argb" not in v:
        return None
    x = int(v["argb"]) & 0xFFFFFFFF
    return ((x >> 16) & 0xFF, (x >> 8) & 0xFF, x & 0xFF, (x >> 24) & 0xFF)


def uv_scroll(name):
    p = parse(name)["values"]
    out = []
    for u_tok, v_tok, stage in (("&atu", "&atv", 0), ("&atdu", "&atdv", 2)):
        u = p.get(u_tok, {}).get("period", 0.0)
        v = p.get(v_tok, {}).get("period", 0.0)
        if abs(u) > 1e-6 or abs(v) > 1e-6:
            out.append((u, v, stage))
    return out


def frame_anim(name):
    v = parse(name)["values"].get("&atf")
    if not v or len(v) < 3:
        return None
    cols = int(v.get("cols", 1))
    rows = int(v.get("rows", 1))
    frames = int(v.get("frames", -1))
    if frames < 0:
        frames = cols * rows
    return {"cols": cols, "rows": rows,
            "period": float(v.get("period", 1.0)),
            "phase": float(v.get("phase", 0.0)),
            "frames": frames,
            "frame_w": float(v.get("frame_w", -1.0)),
            "frame_h": float(v.get("frame_h", -1.0)),
            "loop": 1}


def frame_uv_offset(anim, t, tex_w=0, tex_h=0):
    if not anim or anim["period"] <= 0:
        return (0.0, 0.0)
    tt = t + anim["phase"]
    if anim["loop"]:
        tt = tt % anim["period"]
    n = max(1, anim["frames"])
    frame = int(math.floor((tt / anim["period"]) * n))
    frame = max(0, min(n - 1, frame))
    cols, rows = max(1, anim["cols"]), max(1, anim["rows"])
    v = (frame // cols) / float(rows)
    u = (frame % cols) / float(cols)
    fw, fh = anim["frame_w"], anim["frame_h"]
    if fw > 0 and fh > 0 and tex_w > 0 and tex_h > 0:
        v = (cols / float(tex_w)) * fw * v
        u = (rows / float(tex_h)) * fh * u
    return (u, v)


def describe(name):
    p = parse(name)
    out = []
    for tok in sorted(p["flags"]):
        lbl, doc, conf = FLAGS[tok]
        out.append("%-7s %s  (%s)" % (tok, lbl, conf))
    for tok in sorted(p["values"]):
        _fmt, fields, lbl, doc = VALUED[tok]
        v = p["values"][tok]
        if v:
            shown = ", ".join("%s=%g" % (f, v[f]) for f in fields if f in v)
        else:
            shown = "no value - the engine's default applies"
        out.append("%-7s %s  [%s]" % (tok, lbl, shown))
    return out


def strip(name):
    n = name or ""
    for tok in sorted(list(FLAGS) + list(VALUED), key=len, reverse=True):
        if tok in VALUED:
            fields = VALUED[tok][1]
            while True:
                i = n.find(tok)
                if i < 0:
                    break
                rest = n[i + len(tok):]
                pos = 0
                hexmode = tok == "&cc"
                pat = r"[_\s]*(" + (r"[0-9A-Fa-f]+" if hexmode else _NUM) + r")"
                for _f in fields:
                    m = re.match(pat, rest[pos:])
                    if not m:
                        break
                    pos += m.end()
                n = n[:i] + rest[pos:]
        else:
            n = n.replace(tok, "")
    n = re.sub(r"[_\s]{2,}", "_", n)
    return n.strip(" _-") or (name or "")


def apply_flags(base, flags=(), values=None):
    n = strip(base) or base or "obj"
    for tok in sorted(set(flags)):
        if tok in FLAGS:
            n += tok
    for tok, v in sorted((values or {}).items()):
        if tok not in VALUED:
            continue
        n += tok
        for f in VALUED[tok][1]:
            if f in v:
                x = v[f]
                n += "_" + ("%X" % int(x) if tok == "&cc"
                            else ("%d" % int(x) if float(x).is_integer()
                                  else "%g" % x))
    return n


def reference_lines():
    L = ["OBJECT-NAME FLAGS",
         "",
         "The engine reads these out of an object's NAME with strstr, at level",
         "load, in gsLVL_SYSTEM::SetObjFlags and SetTexAnimObjFlags. They are",
         "CASE-SENSITIVE (property sheets are not) and match anywhere in the",
         "name, so they are normally appended: NEBO&ds&ln&lt&nc&vis_",
         "",
         "  flags"]
    for tok in sorted(FLAGS):
        lbl, doc, conf = FLAGS[tok]
        L.append("    %-8s %-28s %s" % (tok, lbl, conf))
    L += ["", "  valued  (the underscore is part of the format)",
          "  &atf, &atu, &atv, &atdu, &atdv only run on ACTORS: the game never",
          "  moves the texture time of plain level objects."]
    for tok in sorted(VALUED):
        fmt, fields, lbl, doc = VALUED[tok]
        L.append("    %-8s %-28s %s" % (tok, lbl, fmt))
        L.append("             %s" % doc)
    return L
