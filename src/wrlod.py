
import re

LOD_LEVEL_RE   = re.compile(r"_lod(\d+)(?:_(\d+))?", re.IGNORECASE)
LOD_HEAD_RE    = re.compile(r"&lod", re.IGNORECASE)
LOD_GENERIC_RE = re.compile(r"_lod(?![0-9A-Za-z])", re.IGNORECASE)
LOD_FLAG_RE    = re.compile(r"&([A-Za-z]+)")


def detect_lod(name):
    if not name:
        return None

    flags = [m.group(1).lower() for m in LOD_FLAG_RE.finditer(name)]
    mlvl  = LOD_LEVEL_RE.search(name)
    mhead = LOD_HEAD_RE.search(name)
    mgen  = LOD_GENERIC_RE.search(name) if not mlvl else None

    if not (mlvl or mhead or mgen):
        return None

    if mlvl:
        cut, kind = mlvl.start(), "level"
        level = int(mlvl.group(1))
        sub   = int(mlvl.group(2)) if mlvl.group(2) else None
    else:
        cut, kind = (mhead or mgen).start(), "head"
        level = sub = None

    return {
        "base":  name[:cut].rstrip("_& "),
        "kind":  kind,
        "level": level,
        "sub":   sub,
        "flags": flags,
        "raw":   name,
    }


def _vcount(obj):
    v = obj.get("verts")
    if v is not None:
        return len(v)
    return int(obj.get("vert_count", 0) or 0)


def build_lod_chains(objects):
    chains = {}
    for obj in objects:
        info = detect_lod(obj.get("name", ""))
        if not info:
            continue
        key = info["base"].lower()
        ch = chains.setdefault(key, {
            "display": info["base"], "members": [], "heads": [],
            "levels": [], "flags": set(),
        })
        member = {
            "obj":   obj,
            "info":  info,
            "verts": _vcount(obj),
            "faces": len(obj.get("faces", []) or []),
        }
        ch["members"].append(member)
        if info["kind"] == "head":
            ch["heads"].append(member)
            ch["display"] = info["base"]
        else:
            ch["levels"].append(member)
        for f in info["flags"]:
            if f != "lod":
                ch["flags"].add(f)

    for ch in chains.values():
        ch["by_name"]  = sorted(
            ch["levels"],
            key=lambda m: (m["info"]["level"] if m["info"]["level"] is not None else 9999,
                           m["info"]["sub"] if m["info"]["sub"] is not None else -1))
        ch["by_verts"] = sorted(ch["levels"], key=lambda m: -m["verts"])
    return chains


def lod_pick_by_distance(n_levels, distance, max_dist, gamma=1.5, max_lod_bias=0):
    if n_levels <= 1:
        return 0
    if max_dist <= 0:
        return 0
    g = gamma if gamma and gamma > 0 else 1.0
    chosen = n_levels - 1
    for i in range(n_levels):
        thr = (((i + 1) / float(n_levels)) ** g) * max_dist
        if distance <= thr:
            chosen = i
            break
    chosen += int(max_lod_bias or 0)
    return max(0, min(n_levels - 1, chosen))


def chain_summary_lines(chains, show_offsets=False, fmt_section=None, sep_minor=None):
    sec = fmt_section("LOD CHAINS") if fmt_section else "==== LOD CHAINS ===="
    sm  = sep_minor if sep_minor else "-" * 60
    out = [sec]

    if not chains:
        out.append("  (no '_lod' / '&lod' objects found)")
        return out

    total_members = sum(len(c["members"]) for c in chains.values())
    out.append("  Chains: %d   tagged objects: %d" % (len(chains), total_members))
    out.append("  rule: name contains '_lodN' (engine strstr) or '&lod' head flag")
    out.append(sm)

    for key in sorted(chains):
        ch = chains[key]
        head = "  &lod" if ch["heads"] else ""
        flags = ("  flags=%s" % ",".join(sorted(ch["flags"]))) if ch["flags"] else ""
        out.append("")
        out.append("  %s%s%s" % (ch["display"], head, flags))

        if ch["heads"]:
            for m in ch["heads"]:
                hv = m["verts"]
                out.append("      head   %-24s verts=%-6d faces=%d"
                           % (m["info"]["raw"], hv, m["faces"]))

        if ch["by_name"]:
            out.append("      by name#  (artist order):")
            for m in ch["by_name"]:
                lv = "lod%d" % m["info"]["level"]
                if m["info"]["sub"] is not None:
                    lv += "_%d" % m["info"]["sub"]
                out.append("        %-9s %-24s verts=%-6d faces=%d"
                           % (lv, m["info"]["raw"], m["verts"], m["faces"]))

        if ch["by_verts"]:
            out.append("      by verts  (engine order, LOD0 = most detail):")
            for rank, m in enumerate(ch["by_verts"]):
                lv = "lod%d" % m["info"]["level"]
                if m["info"]["sub"] is not None:
                    lv += "_%d" % m["info"]["sub"]
                out.append("        LOD%-2d %-9s %-24s verts=%-6d"
                           % (rank, lv, m["info"]["raw"], m["verts"]))

    return out


def lod_tag_for_name(name):
    info = detect_lod(name)
    if not info:
        return ""
    if info["kind"] == "head":
        s = "&lod head"
    else:
        s = "lod%d" % info["level"]
        if info["sub"] is not None:
            s += "_%d" % info["sub"]
    extra = [f for f in info["flags"] if f != "lod"]
    if extra:
        s += " [%s]" % ",".join(extra)
    return s