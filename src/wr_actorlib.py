
import json
import re
import os
import struct

import obj_to_lg as W

MAGIC = b"WRA2"
MAGIC_V1 = b"WRA1"

CHUNK_META = 0x0001
CHUNK_SNIA = 0x0002
CHUNK_LPTA = 0x0003
CHUNK_TEX  = 0x0004
CHUNK_PART = 0x0005

TAG_B9 = b"\xB9\x01"


_COUNT_PREFIX_TAGS = frozenset({
    b"\x06\x01",
    b"\xF3\x00",
    b"\x09\x01",
    b"\x04\x01",
    b"\x0B\x01",
    b"\xEA\x01",
    b"\xE6\x02",
    b"\xE8\x02",
    b"\xE9\x02",
    b"\xF9\x02",
    b"\xEE\x02",
    b"\x1D\x02",
    b"\x80\x02",
    b"\xB8\x01",
    b"\x55\x01",
})


def name_list(buf, body, cend):
    z = buf.find(b"\x00", body + 4, cend) + 1
    if z <= 0 or z + 10 > cend or buf[z:z + 2] != b"\x49\x03":
        return None
    n = struct.unpack_from("<I", buf, z + 6)[0]
    out, p = [], z + 10
    for _ in range(n):
        if buf[p:p + 2] != b"\x4A\x03":
            return None
        q = buf.find(b"\x00", p + 10, cend) + 1
        if q <= 0:
            return None
        out.append((p, q))
        p = q
    return (z, out) if p == cend else None


def _parse_chunk(buf, off, end):
    if off + 6 > end:
        return None, end
    tag = buf[off:off + 2]
    cend = struct.unpack_from("<I", buf, off + 2)[0]
    if not (off + 6 <= cend <= end):
        return None, end
    body = off + 6
    if tag == b"\x48\x03":
        got = name_list(buf, body, cend)
        if got:
            z, names = got
            kids = [{"tag": b"\x4A\x03", "payload": buf[p + 6:q], "kids": []} for p, q in names]
            return {"tag": tag, "payload": buf[body:z], "kids": [
                {"tag": b"\x49\x03", "payload": buf[z + 6:z + 10], "kids": kids}]}, cend
    prefix = b""
    start = body
    if tag in _COUNT_PREFIX_TAGS and body + 4 <= cend:
        prefix = buf[body:body + 4]
        start = body + 4
    kids, p = [], start
    while p + 6 <= cend:
        kend = struct.unpack_from("<I", buf, p + 2)[0]
        if not (p + 6 <= kend <= cend):
            break
        k, np = _parse_chunk(buf, p, cend)
        if k is None or np <= p:
            break
        kids.append(k)
        p = np
    if kids and p == cend:
        return {"tag": tag, "payload": prefix, "kids": kids}, cend
    return {"tag": tag, "payload": buf[body:cend], "kids": []}, cend


def _to_chunk(node):
    c = W.Chunk(node["tag"], node["payload"])
    for k in node["kids"]:
        c.add(_to_chunk(k))
    return c


def _normalize(buf, start, end):
    tree, _ = _parse_chunk(buf, start, end)
    if tree is None:
        raise ValueError("could not parse chunk tree")
    return W.serialize_sequence([_to_chunk(tree)], 0)


def rebase(block, base):
    tree, _ = _parse_chunk(block, 0, len(block))
    if tree is None:
        raise ValueError("could not parse block")
    return W.serialize_sequence([_to_chunk(tree)], base)


def to_chunk_tree(block):
    tree, _ = _parse_chunk(block, 0, len(block))
    return _to_chunk(tree) if tree else None


def _write_wra(path, chunks):
    with open(path, "wb") as fh:
        fh.write(MAGIC)
        fh.write(struct.pack("<I", len(chunks)))
        for cid, payload in chunks:
            fh.write(struct.pack("<HI", cid, len(payload)))
            fh.write(payload)


def read_wra(path):
    raw = open(path, "rb").read()
    if raw[:4] == MAGIC_V1:
        hlen = struct.unpack_from("<I", raw, 4)[0]
        meta = json.loads(raw[8:8 + hlen].decode("utf-8"))
        return {"meta": meta, "snia": None, "lpta": raw[8 + hlen:], "tex": {},
                "parts": []}
    if raw[:4] != MAGIC:
        raise ValueError("not a .wra actor file: %s" % path)
    n = struct.unpack_from("<I", raw, 4)[0]
    out = {"meta": {}, "snia": None, "lpta": b"", "tex": {}, "parts": []}
    p = 8
    for _ in range(n):
        cid, ln = struct.unpack_from("<HI", raw, p)
        p += 6
        payload = raw[p:p + ln]
        p += ln
        if cid == CHUNK_META:
            out["meta"] = json.loads(payload.decode("utf-8"))
        elif cid == CHUNK_SNIA:
            out["snia"] = payload
        elif cid == CHUNK_LPTA:
            fixed, delta, n = repair_block_offsets(payload)
            if delta:
                out.setdefault("repaired", []).append(
                    {"delta": delta, "chunks": n})
            out["lpta"] = fixed
        elif cid == CHUNK_TEX:
            out["tex"] = json.loads(payload.decode("utf-8"))
        elif cid == CHUNK_PART:
            out["parts"].append(_unpack_part(payload))
    return out


def _find_snia_entry(data, actor_name):
    import wr_lgedit_core as core
    s, e = core._find_toplevel(data, b"\xB8\x01")
    if s is None:
        return None, None
    p = s + 10
    while True:
        b9 = data.find(TAG_B9, p, e)
        if b9 == -1:
            return None, None
        if data[b9 + 6:b9 + 10] != b"SNIA":
            p = b9 + 2
            continue
        q = b9 + 10
        z = data.find(b"\x00", q)
        nm = data[q:z].decode("latin1", "ignore")
        eo = struct.unpack_from("<I", data, b9 + 2)[0]
        if nm.lower() == actor_name.lower():
            nb9 = data.find(TAG_B9, b9 + 10, e)
            end = nb9 if nb9 != -1 else e
            if b9 < eo <= end:
                end = eo
            return b9, end
        p = eo if (b9 < eo <= e) else (b9 + 2)


def snia_fields(entry):
    q = 6
    if entry[q:q + 4] == b"SNIA":
        q += 4
    f = []
    for _ in range(4):
        z = entry.find(b"\x00", q)
        if z == -1:
            break
        f.append(entry[q:z].decode("latin1", "ignore"))
        q = z + 1
    while len(f) < 4:
        f.append("")
    m = list(struct.unpack_from("<16f", entry, q)) if q + 64 <= len(entry) else None
    script = ""
    ba = entry.find(b"\xBA\x01")
    if ba != -1:
        pl = ba + 6
        cut = entry.find(b"\x00", pl)
        script = entry[pl:(cut if cut != -1 else len(entry))].decode(
            "latin1", "ignore").strip()
    return f[0], f[1], f[2], m, script


def build_snia_chunk(name, tpl, cls, m16, script=""):
    body = b"SNIA"
    body += (name or "").encode("ascii", "ignore") + b"\x00"
    body += (tpl or "").encode("ascii", "ignore") + b"\x00"
    body += (cls or "").encode("ascii", "ignore") + b"\x00"
    body += b"\x00"
    if not m16:
        m16 = list(struct.unpack("<16f", W.matrix16()))
    body += struct.pack("<16f", *m16)
    c = W.Chunk(TAG_B9, body)
    if script:
        c.add(W.property_sheet(script))
    return c


TAG_TEX_ASSIGN = b"\x0A\x01"


TEX_ASSIGN_LEN = 19


def block_texture_refs(block):
    n = len(block)
    base = _block_base(block)
    want = TEX_ASSIGN_LEN + base
    refs = []
    p = 0
    while True:
        p = block.find(TAG_TEX_ASSIGN, p)
        if p == -1 or p + TEX_ASSIGN_LEN > n:
            break
        try:
            if struct.unpack_from("<I", block, p + 2)[0] - p == want:
                refs.append((p, struct.unpack_from("<i", block, p + 6)[0]))
        except Exception:
            pass
        p += 1
    return refs


def _block_base(block):
    if len(block) < 6:
        return 0
    try:
        base = struct.unpack_from("<I", block, 2)[0] - len(block)
    except Exception:
        return 0
    return base if 0 <= base <= 0x7FFFFFFF else 0


def block_texture_pass(block, off):
    tid = struct.unpack_from("<i", block, off + 6)[0]
    u, v = struct.unpack_from("<ff", block, off + 10)
    return tid, u, v, block[off + 18]


def block_texture_ids(block):
    return sorted({t for _o, t in block_texture_refs(block)
                   if t is not None and t >= 0})


def verify_block_textures(block, tex_count, label=""):
    problems = []
    seen = {}
    for off, tid in block_texture_refs(block):
        if tid is None:
            continue
        if tid < -1:
            seen.setdefault("neg", []).append(tid)
        elif tid >= tex_count:
            seen.setdefault("oob", []).append(tid)
    if seen.get("oob"):
        problems.append(
            "%s%d material pass(es) reference texture index %s, but the level "
            "has only %d texture(s) - the engine indexes that array without a "
            "bounds check and will crash on load"
            % (label + ": " if label else "", len(seen["oob"]),
               sorted(set(seen["oob"]))[:6], tex_count))
    if seen.get("neg"):
        problems.append(
            "%s%d material pass(es) have a negative texture index other than "
            "-1: %s" % (label + ": " if label else "", len(seen["neg"]),
                        sorted(set(seen["neg"]))[:6]))
    return problems


def remap_block_textures(block, mapping):
    if not mapping:
        return block
    buf = bytearray(block)
    for off, tid in block_texture_refs(bytes(buf)):
        if tid in mapping:
            struct.pack_into("<i", buf, off + 6, mapping[tid])
    return bytes(buf)


_NONE_TEX = 0xFFFFFFFF


def lightmap_indices_from_tex(tex_map):
    out = set()
    for k, v in (tex_map or {}).items():
        try:
            ki = int(k)
        except Exception:
            continue
        if v == "" or (v and _is_lightmap_name(v)):
            out.add(ki)
    return out


def neutralize_lightmap_passes(block, lm_ids):
    if not lm_ids:
        return block, 0
    buf = bytearray(block)
    n = 0
    for off, tid in block_texture_refs(bytes(buf)):
        if tid in lm_ids:
            struct.pack_into("<I", buf, off + 6, _NONE_TEX)
            n += 1
    return bytes(buf), n


def blank_lightmap_in_tex(tex_map, lm_ids):
    out = dict(tex_map or {})
    for k in list(out.keys()):
        try:
            ki = int(k)
        except Exception:
            continue
        if ki in lm_ids:
            out[k] = ""
    return out


def strip_wra_lightmaps(in_path, out_path):
    data = open(in_path, "rb").read()
    if data[:4] != MAGIC:
        raise ValueError("not a WRA2 file: %r" % in_path)
    p = 4
    cc = struct.unpack_from("<I", data, p)[0]
    p += 4
    chunks = []
    for _ in range(cc):
        cid = struct.unpack_from("<H", data, p)[0]
        ln = struct.unpack_from("<I", data, p + 2)[0]
        chunks.append([cid, data[p + 6:p + 6 + ln]])
        p += 6 + ln

    main_tex = {}
    for cid, pl in chunks:
        if cid == CHUNK_TEX:
            main_tex = json.loads(pl.decode("latin1") or "{}")
    main_lm = lightmap_indices_from_tex(main_tex)

    total = 0
    for c in chunks:
        cid, pl = c
        if cid == CHUNK_LPTA:
            c[1], k = neutralize_lightmap_passes(pl, main_lm)
            total += k
        elif cid == CHUNK_TEX:
            c[1] = json.dumps(blank_lightmap_in_tex(main_tex, main_lm)).encode("utf-8")
        elif cid == CHUNK_PART:
            part = _unpack_part(pl)
            plm = lightmap_indices_from_tex(part["tex"])
            part["lpta"], k = neutralize_lightmap_passes(part["lpta"], plm)
            part["tex"] = blank_lightmap_in_tex(part["tex"], plm)
            c[1] = _pack_part(part["name"], part["snia"], part["lpta"], part["tex"])
            total += k

    _write_wra(out_path, [(cid, pl) for cid, pl in chunks])
    return total


_OBJNAME_RE = re.compile(rb'objName\w*\s*=\s*"([^"]*)"')


def block_script_refs(block):
    out = []
    for m in _OBJNAME_RE.finditer(block):
        nm = m.group(1).decode("latin1", "ignore").strip()
        if nm and nm not in out:
            out.append(nm)
    return out


def neutralize_refs(block, missing):
    if not missing:
        return block
    buf = bytearray(block)
    for nm in missing:
        pat = b'"' + nm.encode("latin1", "ignore") + b'"'
        start = 0
        while True:
            i = buf.find(pat, start)
            if i == -1:
                break
            for k in range(i + 1, i + 1 + len(nm)):
                buf[k] = 0x20
            start = i + len(pat)
    return bytes(buf)


def _pack_part(name, snia, lpta, tex):
    def f(b):
        return struct.pack("<I", len(b)) + b
    return (f(name.encode("ascii", "ignore")) + f(snia) + f(lpta)
            + f(json.dumps(tex).encode("utf-8")))


def _unpack_part(buf):
    p = 0

    def g():
        nonlocal p
        n = struct.unpack_from("<I", buf, p)[0]
        p += 4
        b = buf[p:p + n]
        p += n
        return b
    name = g().decode("ascii", "ignore")
    snia = g()
    lpta = g()
    tex = json.loads(g().decode("utf-8") or "{}")
    return {"name": name, "snia": snia, "lpta": lpta, "tex": tex}


GROUP_PARTNERS = {"sob_tra_altar": ("sob_tra_button",)}


def related_actors(lg_path, actor_name, radius=8.0):
    import wrtpl
    data = open(lg_path, "rb").read()
    s0, s1 = _find_snia_entry(data, actor_name)
    if s0 is None:
        return []
    _n, _t, cls, m, _s = snia_fields(data[s0:s1])
    partners = GROUP_PARTNERS.get((cls or "").lower())
    if not partners or not m:
        return []
    base = (m[12], m[13], m[14])
    names = {a.get("name", "") for a in (wrtpl.extract_tpl_actors(data) or [])}
    import wr_lgedit_core as core
    doc = core.load_lg(lg_path)
    out = []
    for s in doc.snias:
        if s.name == actor_name or (s.cls or "").lower() not in partners:
            continue
        if s.name not in names:
            continue
        d = sum((s.pos[i] - base[i]) ** 2 for i in range(3)) ** 0.5
        if d <= radius:
            out.append(s.name)
    return out


def list_actors(lg_path):
    import wrtpl
    data = open(lg_path, "rb").read()
    return [(a.get("name", "?"), a.get("class", "") or "",
             a["end_offset"] - a["e4_offset"])
            for a in (wrtpl.extract_tpl_actors(data) or [])]


def _extract_one(data, name, tex_names, drop_lightmaps=True):
    import wrtpl
    match = None
    for a in wrtpl.extract_tpl_actors(data) or []:
        if a.get("name", "").lower() == name.lower():
            match = a
            break
    if match is None:
        raise KeyError("actor %r not found" % name)
    lpta = _normalize(data, match["e4_offset"], match["end_offset"])
    s0, s1 = _find_snia_entry(data, match["name"])
    snia = data[s0:s1] if s0 is not None else b""
    tex = {}
    lm = []
    for tid in block_texture_ids(lpta):
        nm = tex_names[tid] if 0 <= tid < len(tex_names) else ""
        if nm and _is_lightmap_name(nm):
            lm.append(tid)
            if drop_lightmaps:
                tex[str(tid)] = nm
                continue
        tex[str(tid)] = nm
    tex[LIGHTMAP_KEY] = sorted(lm) if drop_lightmaps else []
    return snia, lpta, tex, match


LIGHTMAP_KEY = "__lightmaps__"


def tex_lightmap_ids(tex):
    tex = tex or {}
    if LIGHTMAP_KEY in tex:
        out = set()
        for v in (tex.get(LIGHTMAP_KEY) or []):
            try:
                out.add(int(v))
            except (TypeError, ValueError):
                pass
        return out
    return {int(k) for k, v in tex.items()
            if str(k).lstrip("-").isdigit() and not v}


def _merged_names(tex):
    lm = tex_lightmap_ids(tex)
    return [v for k, v in (tex or {}).items()
            if k != LIGHTMAP_KEY and v
            and not (str(k).lstrip("-").isdigit() and int(k) in lm)]


def _is_lightmap_name(nm):
    parts = (nm or "").rsplit("_", 2)
    return len(parts) == 3 and parts[1].isdigit() and parts[2].isdigit()


def export_actor(lg_path, actor_name, out_path, with_parts=True,
                 drop_lightmaps=True):
    import wrtpl
    data = open(lg_path, "rb").read()

    match = None
    for a in wrtpl.extract_tpl_actors(data) or []:
        if a.get("name", "").lower() == actor_name.lower():
            match = a
            break
    if match is None:
        raise KeyError("actor %r not found in %s" % (actor_name, lg_path))

    import wr_lgedit_core as core
    tex_names = core._scan_textures_bytes(data) or []
    snia, lpta, tex_used, match = _extract_one(data, match["name"], tex_names,
                                               drop_lightmaps)

    parts = []
    if with_parts:
        for pn in related_actors(lg_path, match["name"]):
            try:
                psnia, plpta, ptex, _pm = _extract_one(data, pn, tex_names,
                                                       drop_lightmaps)
                parts.append(_pack_part(pn, psnia, plpta, ptex))
            except Exception:
                pass

    tpl = cls = ""
    has_rot = False
    if snia:
        _n, tpl, cls, m, _s = snia_fields(snia)
        if m:
            ident = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0]
            has_rot = any(abs(m[i] - ident[i]) > 1e-4 for i in range(12))

    meta = {
        "name": match.get("name", actor_name),
        "class": cls or (match.get("class", "") or ""),
        "tpl": tpl,
        "source": os.path.splitext(os.path.basename(lg_path))[0],
        "scripts": match.get("scripts", []) or [],
        "lpta_size": len(lpta),
        "snia_size": len(snia),
        "n_vertex_chunks": lpta.count(b"\xF1\x00"),
        "has_anim": lpta.count(b"\xE8\x02") > 0,
        "has_rotation": has_rot,
        "n_textures": len(_merged_names(tex_used)),
        "textures": _merged_names(tex_used),
        "lightmaps": sorted(tex_lightmap_ids(tex_used)),
        "script_refs": block_script_refs(lpta),
        "n_parts": len(parts),
        "parts": [p for p in related_actors(lg_path, match["name"])] if with_parts else [],
    }
    chunks = [(CHUNK_META, json.dumps(meta).encode("utf-8"))]
    if snia:
        chunks.append((CHUNK_SNIA, snia))
    chunks.append((CHUNK_LPTA, lpta))
    chunks.append((CHUNK_TEX, json.dumps(tex_used).encode("utf-8")))
    for p in parts:
        chunks.append((CHUNK_PART, p))
    _write_wra(out_path, chunks)
    return meta


def _white_id(doc):
    for i, t in enumerate(doc.textures or []):
        if (t or "").strip().lower() == "white":
            return i
    return doc.tex_id("white")


def _merge_textures(doc, tex, lpta):
    lm_ids = tex_lightmap_ids(tex)
    white = _white_id(doc)
    tex_map = {}
    n_white = 0
    for old_str, tname in (tex or {}).items():
        try:
            old = int(old_str)
        except (TypeError, ValueError):
            continue
        if old in lm_ids:
            continue
        if tname:
            new = doc.tex_id(tname)
        else:
            new = white
            n_white += 1
        if new != old:
            tex_map[old] = new

    n_stripped = 0
    if lm_ids:
        lpta, n_stripped = strip_lightmap_passes(lpta, lm_ids)
    out = remap_block_textures(lpta, tex_map) if tex_map else lpta

    ntex = len(doc.textures)
    dangling = {t for _o, t in block_texture_refs(out)
                if t is not None and (t >= ntex or t < -1)}
    if dangling:
        out = remap_block_textures(out, {t: white for t in dangling})
        n_white += len(dangling)

    report = {
        "merged": sorted({n for k, n in (tex or {}).items()
                          if n and k != LIGHTMAP_KEY}),
        "lightmap_passes_removed": n_stripped,
        "sent_to_white": n_white,
        "unresolved_indices": sorted(dangling)[:8],
        "remapped": len(tex_map),
        "problems": verify_block_textures(out, len(doc.textures)),
    }
    doc._actor_tex_reports = getattr(doc, "_actor_tex_reports", [])
    doc._actor_tex_reports.append(report)
    return out


def _place_one(doc, name, snia_bytes, lpta, tex, pos=None, script=None,
               taken=None, orig_name=None):
    import wr_lgedit_core as core

    taken = taken if taken is not None else (
        {a.name for a in doc.lptas} | {s.name for s in doc.snias} |
        {p["name"] for p in getattr(doc, "pending_actors", [])})
    final = core.unique_name(name, taken)
    taken.add(final)

    lpta = _rename_in_block(lpta, orig_name or name, final)
    lpta = _merge_textures(doc, tex, lpta)

    refs = block_script_refs(lpta)
    if refs:
        have = ({o.name for o in doc.objects} | {s.name for s in doc.snias} |
                {a.name for a in doc.lptas} |
                {p["name"] for p in getattr(doc, "pending_actors", [])} |
                {final})
        missing = [r for r in refs if r and r not in have]
        if missing:
            lpta = neutralize_refs(lpta, missing)
            doc._actor_warnings = getattr(doc, "_actor_warnings", [])
            doc._actor_warnings.append(
                "%s: disabled %d script reference(s) to objects not in this "
                "level (%s)" % (final, len(missing), ", ".join(missing[:4])))

    m16 = None
    tpl = final
    cls = ""
    src_script = ""
    if snia_bytes:
        o_n, o_tpl, o_cls, m16, src_script = snia_fields(snia_bytes)
        cls = o_cls or ""
        tpl = final if (o_tpl or "").lower() == (o_n or "").lower() else o_tpl
    if m16 is None:
        m16 = list(struct.unpack("<16f", W.matrix16()))
    if pos is not None:
        m16[12], m16[13], m16[14] = float(pos[0]), float(pos[1]), float(pos[2])

    use_script = script if script is not None else src_script
    doc.pending_actors.append({
        "name": final, "block": lpta, "class": cls, "tpl": tpl,
        "matrix": list(m16), "script": use_script,
    })


    p = (m16[12], m16[13], m16[14])
    scale = (m16[0] ** 2 + m16[1] ** 2 + m16[2] ** 2) ** 0.5 or 1.0
    rot = (m16[0], m16[1], m16[2], m16[4], m16[5], m16[6],
           m16[8], m16[9], m16[10])
    s = core.EdSnia(final, tpl, cls, p, scale, use_script, rot=rot)
    doc.snias.append(s)
    doc.dirty = True
    return s


def inject_actor(doc, wra_path, name=None, pos=None, script=None):
    pack = read_wra(wra_path)
    meta = pack["meta"]
    main_name = name or meta.get("name", "Actor")

    taken = ({a.name for a in doc.lptas} | {s.name for s in doc.snias} |
             {p["name"] for p in getattr(doc, "pending_actors", [])})

    m_orig = None
    if pack["snia"]:
        _n, _t, _c, m_orig, _s = snia_fields(pack["snia"])
    origin = (m_orig[12], m_orig[13], m_orig[14]) if m_orig else (0.0, 0.0, 0.0)
    target = tuple(pos) if pos is not None else origin
    shift = (target[0] - origin[0], target[1] - origin[1], target[2] - origin[2])

    main = _place_one(doc, main_name, pack["snia"], pack["lpta"], pack["tex"],
                      pos=target, script=script, taken=taken,
                      orig_name=meta.get("name", ""))

    for part in pack.get("parts", []):
        pm = None
        if part["snia"]:
            _n, _t, _c, pm, _s = snia_fields(part["snia"])
        if pm:
            ppos = (pm[12] + shift[0], pm[13] + shift[1], pm[14] + shift[2])
        else:
            ppos = target
        _place_one(doc, part["name"], part["snia"], part["lpta"], part["tex"],
                   pos=ppos, taken=taken, orig_name=part["name"])
    return main


def _rename_in_block(block, old, new):
    if not old or old == new:
        return block
    ob = old.encode("ascii", "ignore") + b"\x00"
    nb = new.encode("ascii", "ignore") + b"\x00"
    if ob not in block:
        return block
    if len(ob) == len(nb):
        return block.replace(ob, nb)
    tree, _ = _parse_chunk(block, 0, len(block))
    if tree is None:
        return block

    def walk(n):
        if n["payload"] and ob in n["payload"]:
            n["payload"] = n["payload"].replace(ob, nb)
        for k in n["kids"]:
            walk(k)
    walk(tree)
    return W.serialize_sequence([_to_chunk(tree)], 0)


def describe(wra_path):
    pack = read_wra(wra_path)
    m = pack["meta"]
    return ("%s  [%s]\n  from      : %s\n  geometry  : %s mesh chunks, %s\n"
            "  identity  : %s\n  rotation  : %s"
            % (m.get("name"), m.get("class") or "-", m.get("source") or "?",
               m.get("n_vertex_chunks", "?"),
               "animated" if m.get("has_anim") else "static",
               "SNIA preserved" if pack["snia"] else "synthesized",
               "yes" if m.get("has_rotation") else "identity"))


_PLAIN_CONTAINER_TAGS = frozenset({
    b"\xF0\x00",
    b"\xE4\x02",
    b"\xE9\x02",
    b"\x07\x01",
    b"\xFD\x00",
})


def _scan_broken(buf, delta=0):
    bad = 0
    cand = set()

    def walk(s, e):
        nonlocal bad
        p = s
        while p + 6 <= e:
            tag = bytes(buf[p:p + 2])
            raw = struct.unpack_from("<I", buf, p + 2)[0]
            if raw > e and delta and p + 6 <= raw - delta <= e:
                raw -= delta
            if raw <= p or raw > e:
                bad += 1
                q = p
                for _ in range(4096):
                    r = struct.unpack_from("<I", buf, q + 2)[0]
                    if r <= q:
                        break
                    cand.add(r - e)
                    q = r
                    if q + 6 > len(buf):
                        break
                return
            body = p + 6
            cs = body + 4 if tag in _COUNT_PREFIX_TAGS else body
            if tag in _COUNT_PREFIX_TAGS or tag in _PLAIN_CONTAINER_TAGS:
                if cs < raw:
                    walk(cs, raw)
            p = raw
    walk(0, len(buf))
    return bad, cand


def repair_block_offsets(block):
    base_bad, cand = _scan_broken(block, 0)
    if base_bad == 0:
        return block, 0, 0
    best = (base_bad, 0)
    seen = set()
    for _ in range(8):
        for d0 in sorted(c for c in cand if c > 0):
            for d in range(d0 - 96, d0 + 97, 2):
                if d <= 0 or d in seen:
                    continue
                seen.add(d)
                n, more = _scan_broken(block, d)
                if d == d0:
                    cand |= {c for c in more if c > 0}
                if n < best[0]:
                    best = (n, d)
                if n == 0:
                    break
            if best[0] == 0:
                break
        if best[0] == 0:
            break
    delta = best[1]
    if not delta:
        return block, 0, 0
    buf = bytearray(block)
    fixed = [0]

    def walk(s, e):
        p = s
        while p + 6 <= e:
            tag = bytes(buf[p:p + 2])
            raw = struct.unpack_from("<I", buf, p + 2)[0]
            if raw > e and p + 6 <= raw - delta <= e:
                raw -= delta
                struct.pack_into("<I", buf, p + 2, raw)
                fixed[0] += 1
            if raw <= p or raw > e:
                return
            body = p + 6
            cs = body + 4 if tag in _COUNT_PREFIX_TAGS else body
            if tag in _COUNT_PREFIX_TAGS or tag in _PLAIN_CONTAINER_TAGS:
                if cs < raw:
                    walk(cs, raw)
            p = raw
    walk(0, len(block))
    return bytes(buf), delta, fixed[0]


def strip_lightmap_passes(block, lm_ids):
    if not lm_ids:
        return block, 0
    tree, _ = _parse_chunk(block, 0, len(block))
    if tree is None:
        return block, 0
    removed = [0]

    def pass_tex_id(group):
        if group["tag"] != b"\x0A\x01":
            return None
        p = group["payload"]
        if len(p) < 4:
            return None
        return struct.unpack_from("<i", p, 0)[0]

    def fix_mtl(node):
        kids = node["kids"]
        out = []
        drop_index = []
        ordinal = -1
        i = 0
        while i < len(kids):
            k = kids[i]
            if k["tag"] == b"\x0A\x01":
                ordinal += 1
                tid = pass_tex_id(k)
                grp = [k]
                j = i + 1
                while j < len(kids) and kids[j]["tag"] in (b"\x0C\x01", b"\x01\x00"):
                    grp.append(kids[j])
                    j += 1
                    if grp[-1]["tag"] == b"\x01\x00":
                        break
                if tid in lm_ids:
                    removed[0] += 1
                    drop_index.append(ordinal)
                else:
                    out.extend(grp)
                i = j
                continue
            out.append(k)
            i += 1
        node["kids"] = out
        n = sum(1 for k in out if k["tag"] == b"\x0A\x01")
        node["payload"] = struct.pack("<I", n)
        return drop_index

    def fix_face_uvs(node, drop_index, tpl_mode_stride=6):
        p = node["payload"]
        if len(p) < 4:
            return
        sub = struct.unpack_from("<I", p, 0)[0]
        if sub <= len(drop_index) or sub > 64:
            return
        stride = (len(p) - 4) // sub
        if stride <= 0 or 4 + stride * sub != len(p):
            return
        keep = [k for k in range(sub) if k not in drop_index]
        body = b"".join(p[4 + k * stride: 4 + (k + 1) * stride] for k in keep)
        node["payload"] = struct.pack("<I", len(keep)) + body

    def walk(node, pending=None):
        drops = pending
        if node["tag"] == b"\x0B\x01":
            drops = fix_mtl(node)
        elif node["tag"] == b"\x00\x01" and pending:
            fix_face_uvs(node, pending)
        for k in node["kids"]:
            walk(k, drops)

    def walk_mesh(node):
        drops = []
        for k in node["kids"]:
            if k["tag"] == b"\x0B\x01":
                drops = fix_mtl(k) or drops
        for k in node["kids"]:
            if k["tag"] == b"\x00\x01" and drops:
                fix_face_uvs(k, drops)
        for k in node["kids"]:
            walk_mesh(k)
        return drops

    all_drops = []

    def collect(node):
        if node["tag"] == b"\x0B\x01":
            d = fix_mtl(node)
            if d:
                all_drops.extend(d)
        for k in node["kids"]:
            collect(k)
    collect(tree)

    if all_drops:
        uniq = sorted(set(all_drops))

        def fix_faces(node):
            if node["tag"] == b"\x00\x01":
                fix_face_uvs(node, uniq)
            for k in node["kids"]:
                fix_faces(k)
        fix_faces(tree)

    return W.serialize_sequence([_to_chunk(tree)], 0), removed[0]
