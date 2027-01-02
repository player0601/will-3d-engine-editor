import base64
import gzip
import json
import math
import os
import re
import struct
import tempfile
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

from wr_domdraw import Outline
import wr_lgedit_core as core
import wr_gridfit as GF

EXT = ".wrprefab"
FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prefabs")
SPECIAL = {"", "msg", "music", "player", "plr"}
T_SHEET, T_LPTA, T_NODE = b"\xBA\x01", b"\xE5\x02", b"\xF4\x00"

KINDS = {
    "sob_niche": "Breaks", "dyn_destroy": "Breaks", "door": "Door", "dynamic": "Moves",
    "button": "Button", "sob_blade": "Blade", "water": "Water", "lava": "Lava",
    "sob_tra_altar": "Altar", "sob_tra_button": "Altar", "sob_katapult": "Throws",
    "trampoline": "Throws", "sob_geyser": "Throws", "sob_spike": "Blade",
}
ALL_MOVING, SCENERY = "Moving and breaking", "Scenery"


def kind_of(cls):
    return KINDS.get((cls or "").lower(), (cls or "actor"))


def spin(v, yaw):
    a = math.radians(yaw)
    c, s = round(math.cos(a), 12), round(math.sin(a), 12)
    return (v[0] * c + v[2] * s, v[1], -v[0] * s + v[2] * c)


def _link_key(key):
    import wr_ranges as RG
    b = RG.base_key(key.lower())
    return b in RG.LINK_KEYS or b.endswith("_objname")


_LINE = re.compile(r'^([ \t]*)([^\s=;/\[]+)([ \t]*=[ \t]*)("?)([^"\r\n]*)("?)(.*)$')


def rewrite(text, names, prefixes, known, lost=None):
    if not text:
        return text
    blocks, cur = [], []
    for ln in text.replace("\r\n", "\n").split("\n"):
        if ln.lstrip().startswith("[") and cur:
            blocks.append(cur)
            cur = []
        cur.append(ln)
    blocks.append(cur)
    out = []
    for blk in blocks:
        partial = any(re.match(r'(?i)^\s*\w*ispartialname\w*\s*=\s*"?(yes|1|true|on)', ln) for ln in blk)
        for ln in blk:
            m = _LINE.match(ln)
            if m:
                key, val = m.group(2), m.group(5).strip()
                new = names.get(val)
                if _link_key(key) and val.lower() not in SPECIAL:
                    if partial and val in prefixes:
                        new = prefixes[val]
                    elif new is None and not known(val, partial):
                        new = " " * max(1, len(val))
                        if lost is not None:
                            lost.append(val)
                if new is not None and new != val:
                    ln = "%s%s%s\"%s\"%s" % (m.group(1), key, m.group(3), new, m.group(7))
            out.append(ln)
    return "\n".join(out)


def partial_refs(text):
    out, sec = set(), []
    for blk in re.split(r"(?m)^(?=[ \t]*\[)", (text or "").replace("\r\n", "\n")):
        if not re.search(r'(?im)^\s*\w*ispartialname\w*\s*=\s*"?(yes|1|true|on)', blk):
            continue
        for ln in blk.split("\n"):
            m = _LINE.match(ln)
            if m and _link_key(m.group(2)) and m.group(5).strip().lower() not in SPECIAL:
                out.add(m.group(5).strip())
    return out


def _walk(node):
    yield node
    for k in node["kids"]:
        for x in _walk(k):
            yield x


def _text_of(node):
    return bytes(node["payload"]).split(b"\x00")[0].decode("latin-1", "ignore")


def block_sheets(block):
    import wr_actorlib as AL
    tree, _ = AL._parse_chunk(block, 0, len(block))
    return [_text_of(n) for n in _walk(tree) if n["tag"] == T_SHEET] if tree else []


def block_nodes(block):
    import wr_actorlib as AL
    tree, _ = AL._parse_chunk(block, 0, len(block))
    return {_text_of(n) for n in _walk(tree) if n["tag"] == T_NODE} if tree else set()


def embedded(doc):
    return set(doc.tpl_scripts or {}) | {m.actor for m in doc.actor_meshes or [] if not m.external}


def model_of(doc, s, inside=None):
    inside = embedded(doc) if inside is None else inside
    t = s.tpl or s.name
    return t if t in inside else None


def connected(doc, seeds, limit=120):
    import wr_ranges as RG
    links = RG.all_links(doc)
    inside = embedded(doc)

    def skip(e):
        n = e.name.lower()
        return n.startswith("&dom_vis") or n.startswith("start_pos")

    def passes(e):
        return isinstance(e, core.EdObject) or model_of(doc, e, inside) is not None

    near = {}
    for a, b, _n, _w in links:
        if b is None or a is b or skip(a) or skip(b):
            continue
        near.setdefault(id(a), []).append(b)
        near.setdefault(id(b), []).append(a)
    got, seen, todo = [], {id(e) for e in seeds}, list(seeds)
    while todo and len(got) < limit:
        e = todo.pop(0)
        if not passes(e):
            continue
        for x in near.get(id(e), ()):
            if id(x) not in seen:
                seen.add(id(x))
                got.append(x)
                todo.append(x)
    return got


def actor_blocks(doc, models, fresh=False):
    import wr_actorlib as AL
    import wrtpl
    if not models:
        return {}
    if fresh:
        data = doc._source_bytes
    else:
        fd, tmp = tempfile.mkstemp(suffix=".lg")
        os.close(fd)
        try:
            core.save_lg_copy(doc, tmp)
            with open(tmp, "rb") as fh:
                data = fh.read()
        finally:
            if os.path.isfile(tmp):
                os.remove(tmp)
    texs = core._scan_textures_bytes(data) or []
    spans = {a.get("name", ""): (a["e4_offset"], a["end_offset"]) for a in wrtpl.extract_tpl_actors(data) or []}
    out = {}
    for name in models:
        sp = spans.get(doc.tpl_shown(name)) or spans.get(name)
        if sp is None:
            continue
        blk = AL._normalize(data, sp[0], sp[1])
        tex, lm = {}, []
        for tid in AL.block_texture_ids(blk):
            nm = texs[tid] if 0 <= tid < len(texs) else ""
            if nm and AL._is_lightmap_name(nm):
                lm.append(tid)
            tex[str(tid)] = nm
        tex[AL.LIGHTMAP_KEY] = sorted(lm)
        out[name] = {"lpta": base64.b64encode(blk).decode("ascii"), "tex": tex}
    return out


def _tex(doc, tid):
    got = doc.tex_name(tid) if tid is not None and tid >= 0 else ""
    return "" if got == "?" else got


def _pack_object(doc, o):
    return {
        "name": o.name, "verts": [list(v) for v in o.verts], "faces": [list(f) for f in o.faces],
        "uv": [list(u) for u in o.uv_points], "fuv": [list(u) for u in o.face_uvs or []],
        "ftex": [_tex(doc, t) for t in o.face_tex_ids or []], "tex": _tex(doc, o.tex_id),
        "gtex": _tex(doc, o.global_tex_id) if o.global_tex_id is not None else None,
        "xtex": [_tex(doc, t) for t in o.extra_tex_ids or []],
        "ftex2": [[[p[0], _tex(doc, p[1])] + list(p[2:]) for p in (e or ())] for e in (o.face_tex2 or ())],
        "fc": o.fc, "script": o.script or "", "collide": bool(o.collide), "smooth": o.smooth_angle,
        "origin": list(o.origin) if o.origin else None,
    }


def capture(doc, ents, name="", fresh=False, colour=None):
    inside = embedded(doc)
    objs = [e for e in ents if isinstance(e, core.EdObject)]
    snias = [e for e in ents if isinstance(e, core.EdSnia)]
    lights = [e for e in ents if isinstance(e, core.EdLight)]
    models = {m for m in (model_of(doc, s, inside) for s in snias) if m}
    texts = [e.script or "" for e in objs + snias] + [doc.tpl_scripts.get(m, "") for m in models]
    for t in texts:
        for m in re.finditer(r'(?im)^[ \t]*\w*tpl\w*[ \t]*=[ \t]*"?([^"\r\n]+?)"?[ \t\r]*$', t or ""):
            if m.group(1) in inside:
                models.add(m.group(1))
    blocks = actor_blocks(doc, models, fresh)
    mine = {s.name for s in snias}
    shown = []
    for am in doc.actor_meshes or []:
        if am.external or am.actor not in models or am.inst_name not in mine or "&dom" in (am.node or "").lower():
            continue
        if not am.verts or not am.faces:
            continue
        t = next((x for x in (am.face_tex_ids or []) if x is not None and x >= 0), getattr(am, "tex_id", None))
        shown.append({"verts": [[round(c, 3) for c in v] for v in am.verts],
                      "faces": [list(f[:3]) for f in am.faces], "tex": _tex(doc, t)})
    pts = [v for o in objs if not o.is_domain for v in o.verts] + [v for m in shown for v in m["verts"]]
    pts = pts or [v for o in objs for v in o.verts] or [e.pos for e in snias + lights]
    if not pts:
        raise ValueError("Nothing in the selection can go into a prefab.")
    lo = [min(p[k] for p in pts) for k in range(3)]
    hi = [max(p[k] for p in pts) for k in range(3)]
    floor = [min(v[1] for v in o.verts) for o in objs if o.name.lower().startswith("&dom_action") and o.verts]
    base = [(lo[0] + hi[0]) * 0.5, floor[0] if floor and models else lo[1], (lo[2] + hi[2]) * 0.5]
    pf = {
        "version": 1, "name": name, "base": base, "lo": lo, "hi": hi,
        "objects": [_pack_object(doc, o) for o in objs],
        "snias": [{"name": s.name, "tpl": s.tpl or "", "cls": s.cls or "", "pos": list(s.pos), "scale": s.scale,
                   "script": s.script or "", "rot": list(s.rot)} for s in snias],
        "lights": [{"type": x.ltype, "name": x.name, "pos": list(x.pos), "rgb": list(x.rgb), "near": x.near,
                    "far": x.far, "cast": x.cast_shadows, "unlimited": x.unlimited} for x in lights],
        "models": blocks, "shown": shown,
    }
    if colour:
        pf["tint"] = {t: list(colour(t)) for t in {o["tex"] for o in pf["objects"]} | {m["tex"] for m in shown}
                      | {t for o in pf["objects"] for t in o["ftex"]} if t}
    return pf


def save_prefab(pf, path):
    import wr_lgedit_core as core
    core.write_file(path, gzip.compress(json.dumps(pf).encode("utf-8")))


def load_prefab(path):
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        pf = json.load(fh)
    if pf.get("version") != 1 or "objects" not in pf:
        raise ValueError("This is not a prefab this editor can read.")
    return pf


def _new_names(doc, pf, blocks):
    texts = [e["script"] for e in pf["objects"] + pf["snias"]] + [t for b in blocks.values() for t in b["sheets"]]
    prefixes = set()
    for t in texts:
        prefixes |= partial_refs(t)
    olds = {e["name"] for e in pf["snias"]} | {o["name"] for o in pf["objects"]}
    prefixes = sorted((p for p in prefixes if any(n.startswith(p) for n in olds)), key=len, reverse=True)
    quoted = set()
    for t in texts:
        for ln in (t or "").replace("\r\n", "\n").split("\n"):
            m = _LINE.match(ln)
            if m:
                quoted.add(m.group(5).strip())
    linked = {n for n in olds if n in quoted or any(n.startswith(p) for p in prefixes)}
    linked |= {s["name"] for s in pf["snias"]}
    taken = doc.all_names()

    def tagged(n, k):
        if k < 2:
            return n
        p = next((p for p in prefixes if n.startswith(p)), None)
        if p is not None and n != p:
            return "%s_c%d%s" % (p, k, n[len(p):])
        return "%s_%d" % (n, k)

    k = 1
    while any(tagged(n, k) in taken for n in linked) or (
            k > 1 and any(x.startswith("%s_c%d" % (p, k)) for p in prefixes for x in taken)):
        k += 1
    names = {n: tagged(n, k) for n in linked}
    pre = {}
    for p in prefixes:
        pre[p] = names.get(p) if p in names and k > 1 and not any(n != p and n.startswith(p) for n in linked) \
            else (p if k < 2 else "%s_c%d" % (p, k))
    if k > 1:
        for p in prefixes:
            if p in names and pre[p] != names[p]:
                names[p] = pre[p]
    return names, pre


def place(doc, pf, pos, yaw=0.0):
    import obj_to_lg as W
    import wr_actorlib as AL
    base = pf["base"]

    def put(p):
        q = spin((p[0] - base[0], p[1] - base[1], p[2] - base[2]), yaw)
        return (q[0] + pos[0], q[1] + pos[1], q[2] + pos[2])

    blocks = {}
    for name, b in pf["models"].items():
        raw = base64.b64decode(b["lpta"])
        blocks[name] = {"raw": raw, "tex": b["tex"], "sheets": block_sheets(raw), "nodes": block_nodes(raw)}
    names, prefixes = _new_names(doc, pf, blocks)
    here = doc.all_names() | {m.node for m in doc.actor_meshes or []}
    nodes = set()
    for b in blocks.values():
        nodes |= b["nodes"]
    lost = []

    def known(v, partial):
        low = v.lower()
        pool = here | nodes
        return any(n.lower().startswith(low) for n in pool) if partial else any(n.lower() == low for n in pool)

    live = {core.chunk_template_name(c) for c in doc.pending_tpl_chunks or []}
    models, added = {}, 0
    used = embedded(doc) | live | doc.all_names()
    for name, b in blocks.items():
        raw = AL._merge_textures(doc, b["tex"], b["raw"])
        tree, _ = AL._parse_chunk(raw, 0, len(raw))
        first, head = [], None
        for n in _walk(tree):
            if n["tag"] == T_SHEET:
                txt = rewrite(_text_of(n), names, prefixes, known, lost)
                n["payload"] = W.property_sheet(txt).payload
                first.append(txt)
            elif n["tag"] == T_LPTA and head is None and bytes(n["payload"][:4]) == b"LPTA":
                head = n
        if head is None:
            continue
        parts = bytes(head["payload"][4:]).split(b"\x00")
        want = names.get(name, name)
        new = want if want not in embedded(doc) | live | set(models.values()) else core.unique_name(name, used)
        used.add(new)
        parts[0] = new.encode("latin-1", "ignore")
        head["payload"] = b"LPTA" + b"\x00".join(parts)
        doc.pending_tpl_chunks = list(doc.pending_tpl_chunks or []) + [AL._to_chunk(tree)]
        doc.tpl_scripts[new] = _own_sheet(tree)
        live.add(new)
        models[name] = new
        added += 1
    doc._actor_tex_reports = []

    for n, m in models.items():
        names.setdefault(n, m)
    made = []
    for d in pf["objects"]:
        nm = names.get(d["name"])
        if nm is None or any(isinstance(x, core.EdObject) and x.name == nm for x in made):
            nm = doc.unique_object_name(d["name"])
        o = core.EdObject(nm, [put(v) for v in d["verts"]], [tuple(f) for f in d["faces"]],
                          [tuple(u) for u in d["uv"]], tex_id=doc.tex_id(d["tex"] or "white"), fc=d["fc"],
                          script=rewrite(d["script"], names, prefixes, known, lost), collide=d["collide"],
                          extra_tex_ids=[doc.tex_id(t) for t in d["xtex"] if t],
                          face_uvs=[tuple(u) for u in d["fuv"]],
                          face_tex_ids=[doc.tex_id(t) if t else None for t in d["ftex"]],
                          origin=put(d["origin"]) if d["origin"] else None)
        if d["gtex"]:
            o.global_tex_id = doc.tex_id(d["gtex"])
        o.face_tex2 = tuple(tuple((int(p[0]), doc.tex_id(p[1])) + tuple(p[2:]) for p in e if p[1]) for e in d["ftex2"])
        o.smooth_angle = d["smooth"]
        o.edited = True
        doc.objects.append(o)
        made.append(o)
    for d in pf["snias"]:
        r = d["rot"]
        rows = [spin(r[i:i + 3], yaw) for i in (0, 3, 6)]
        s = core.EdSnia(names[d["name"]], models.get(d["tpl"] or d["name"], d["tpl"]), d["cls"], put(d["pos"]),
                        d["scale"], rewrite(d["script"], names, prefixes, known, lost),
                        rot=rows[0] + rows[1] + rows[2])
        s.edited = True
        doc.snias.append(s)
        made.append(s)
    for d in pf["lights"]:
        x = core.EdLight(d["type"], doc.unique_light_name(d["name"]), put(d["pos"]), tuple(d["rgb"]), d["near"],
                         d["far"], d["cast"], d["unlimited"])
        doc.lights.append(x)
        made.append(x)
    doc.mark_geometry_dirty()
    if any(isinstance(x, core.EdSnia) and (blocks or x.tpl) for x in made):
        core.refresh_actor_meshes(doc)
    return made, sorted(set(lost)), added


def _own_sheet(tree):
    for k in tree["kids"]:
        if k["tag"] == T_SHEET:
            return _text_of(k)
    return ""


def triangles(pf):
    b, tint = pf["base"], pf.get("tint") or {}
    grey = (150, 150, 150)
    out = []
    for o in pf["objects"]:
        if "&dom" in o["name"].lower():
            continue
        v = [(p[0] - b[0], p[1] - b[1], p[2] - b[2]) for p in o["verts"]]
        for i, f in enumerate(o["faces"]):
            t = o["ftex"][i] if i < len(o["ftex"]) and o["ftex"][i] else o["tex"]
            out.append((v[f[0]], v[f[1]], v[f[2]], tint.get(t, grey)))
    for m in pf["shown"]:
        v = [(p[0] - b[0], p[1] - b[1], p[2] - b[2]) for p in m["verts"]]
        c = tint.get(m["tex"], grey)
        out += [(v[f[0]], v[f[1]], v[f[2]], c) for f in m["faces"] if max(f) < len(v)]
    return out


def picture(pf, w, h, back):
    import numpy as np
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (w * 2, h * 2), back)
    tris = triangles(pf)
    if not tris:
        return im.resize((w, h))
    P = np.array([t[:3] for t in tris], dtype=float)
    C = np.array([t[3] for t in tris], dtype=float)
    ya, pi = math.radians(35), math.radians(24)
    R = np.array([[math.cos(ya), 0, math.sin(ya)], [0, 1, 0], [-math.sin(ya), 0, math.cos(ya)]])
    X = np.array([[1, 0, 0], [0, math.cos(pi), -math.sin(pi)], [0, math.sin(pi), math.cos(pi)]])
    Q = P @ R.T @ X.T
    n = np.cross(Q[:, 1] - Q[:, 0], Q[:, 2] - Q[:, 0])
    ln = np.linalg.norm(n, axis=1)
    ln[ln == 0] = 1
    lit = 0.45 + 0.55 * np.abs((n / ln[:, None]) @ np.array([0.35, 0.65, 0.67]))
    lo, hi = Q.reshape(-1, 3).min(0), Q.reshape(-1, 3).max(0)
    k = min(w * 1.84 / max(hi[0] - lo[0], 1e-6), h * 1.84 / max(hi[1] - lo[1], 1e-6))
    mid = (lo + hi) / 2
    sx, sy = w + (Q[:, :, 0] - mid[0]) * k, h - (Q[:, :, 1] - mid[1]) * k
    col = np.clip(C * lit[:, None] * 1.25, 0, 255).astype(int)
    dr = ImageDraw.Draw(im)
    for i in np.argsort(Q[:, :, 2].mean(1)):
        dr.polygon([(sx[i, j], sy[i, j]) for j in range(3)], fill=tuple(int(c) for c in col[i]))
    return im.resize((w, h), Image.LANCZOS)


def stem_of(name):
    s = re.split(r"[#&$]", name or "")[0]
    return re.sub(r"[\d_]+$", "", s) or name


def scenery(doc):
    groups = {}
    for o in doc.objects:
        if o.is_domain or not o.faces or not o.verts:
            continue
        lo, hi = o.bbox()
        n = float(len(o.verts))
        cx, cz = sum(v[0] for v in o.verts) / n, sum(v[2] for v in o.verts) / n
        wide = sum(math.hypot(v[0] - cx, v[2] - cz) for v in o.verts) / n
        groups.setdefault((stem_of(o.name), len(o.faces), round(wide, 1), round(hi[1] - lo[1], 1)), []).append(o)
    return sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0][0].lower()))


def summary(pf):
    n = [("object", sum(1 for o in pf["objects"] if "&dom" not in o["name"].lower())),
         ("trigger", sum(1 for o in pf["objects"] if "&dom" in o["name"].lower())),
         ("actor", len(pf["snias"])), ("light", len(pf["lights"]))]
    size = [pf["hi"][k] - pf["lo"][k] for k in range(3)]
    return "%s\n%d triangles, %.4g x %.4g x %.4g (W x H x D)" % (
        ", ".join("%d %s%s" % (c, w, "" if c == 1 else "s") for w, c in n if c), len(triangles(pf)),
        size[0], size[1], size[2])


def place_choice(parent, app):
    f = ttk.Frame(parent)
    v = tk.IntVar(master=f, value=int(app.place_many()))
    f.choice = v

    def put():
        app.set_place_many(v.get())
    ttk.Radiobutton(f, text="Place one", variable=v, value=0, command=put).pack(side="left")
    ttk.Radiobutton(f, text="Place several, Esc stops", variable=v, value=1, command=put).pack(side="left", padx=(10, 0))
    return f


class PartsMixin(object):

    _place_many = None

    def place_many(self):
        if self._place_many is None:
            self._place_many = bool(self._load_cfg_value("place_many", False))
        return self._place_many

    def set_place_many(self, many):
        self._place_many = bool(many)
        self._save_cfg_value("place_many", self._place_many)
        for w in (getattr(self, "_maker_win", None), getattr(self, "_parts_win", None),
                  getattr(self, "_particle_win", None)):
            if w is not None and w.winfo_exists() and getattr(w, "many", None) is not None and w.many.winfo_exists():
                w.many.choice.set(int(self._place_many))

    stamp = None

    def part_colour(self, name):
        cache = self.__dict__.setdefault("_part_cols", {})
        if name not in cache:
            col = (150, 150, 150)
            try:
                im = self.nt_image(name)
                im = im[0] if isinstance(im, tuple) else im
                if im is not None:
                    col = im.convert("RGB").resize((1, 1), 4).getpixel((0, 0))
            except Exception:
                pass
            cache[name] = tuple(col)
        return cache[name]

    def part_selection(self):
        out = []
        for e in self.selected_entities():
            if isinstance(e, core.EdActorMesh):
                got = self.actor_snias(e)
                e = got[0] if got else None
            if isinstance(e, (core.EdObject, core.EdSnia, core.EdLight)) and not any(e is x for x in out):
                out.append(e)
        return out

    def prefab_save_dialog(self):
        picked = self.face_copies()
        if picked:
            self.log("Prefab from the picked faces only: %s." % self.face_count())
            return self.prefab_store(capture(self.doc, picked, colour=self.part_colour),
                                     stem_of(picked[0].name).strip("_ ") or "prefab")
        ents = self.part_selection()
        if not ents:
            messagebox.showinfo("Save as prefab", "Select the objects, actors, triggers or lights first.")
            return
        more = [e for e in connected(self.doc, ents) if not any(e is x for x in ents)] \
            if any(isinstance(e, core.EdSnia) or e.script for e in ents if not isinstance(e, core.EdLight)) else []
        if more:
            names = ", ".join(e.name for e in more[:10]) + (" ..." if len(more) > 10 else "")
            got = messagebox.askyesnocancel(
                "Save as prefab", "The selection works together with %d more item(s):\n%s\n\nTake them too? "
                                  "Without them, those script lines are switched off in the copy."
                % (len(more), names))
            if got is None:
                return
            if got:
                ents += more
        self.prefab_store(capture(self.doc, ents, colour=self.part_colour), stem_of(ents[0].name).strip("_ ") or "prefab")

    def prefab_store(self, pf, hint):
        name = simpledialog.askstring("Save as prefab", "Name:", initialvalue=hint, parent=self.root)
        name = re.sub(r'[<>:"/\\|?*]+', "_", name or "").strip(" .")
        if not name:
            return None
        os.makedirs(FOLDER, exist_ok=True)
        path = os.path.join(FOLDER, name + EXT)
        if os.path.exists(path) and not messagebox.askyesno("Save as prefab", "Replace the prefab '%s'?" % name):
            return None
        pf["name"] = name
        save_prefab(pf, path)
        self.log("Prefab '%s' saved: %s" % (name, summary(pf).replace("\n", ", ")))
        win = getattr(self, "_parts_win", None)
        if win is not None and win.winfo_exists():
            win.fill()
        return path

    def parts_dialog(self):
        win = getattr(self, "_parts_win", None)
        if win is not None and win.winfo_exists():
            win.lift()
            return win
        self._parts_win = PartsWindow(self)
        return self._parts_win

    def stamp_start(self, pf):
        fit = GF.prefab_yaw(self, pf)
        self.stamp = {"pf": pf, "fit": fit, "yaw": fit, "edges": None, "at": None, "mouse": None, "n": 0, "up": 0.0}
        self.vp.focus_set()
        self.log("Click in the 3D view to place '%s'. R turns it 90 degrees, Shift+R 15. "
                 "PageUp / PageDown raise or lower it. %s"
                 % (pf["name"] or "part", "Esc stops." if self.place_many() else "Esc cancels."))
        if fit:
            self.log("  turned %.1f degrees so its sides line up with the grid. T = as it was saved." % -fit)
        self.vp.request_redraw()

    def stamp_stop(self):
        st, self.stamp = self.stamp, None
        if isinstance(st, Outline):
            self.log("Drawing cancelled.")
            self.outline_note()
            self.vp.request_redraw()
            return
        if st:
            self.log("Placing stopped, %d placed." % st["n"])
        self.vp.request_redraw()

    def stamp_key(self, tok):
        if self.stamp is None:
            return False
        if isinstance(self.stamp, Outline):
            if hasattr(self.stamp, "finish"):
                return self.stamp.key(tok)
            return self.outline_key(tok)
        if tok in ("r", "shift+r"):
            self.stamp["yaw"] = (self.stamp["yaw"] + (90.0 if tok == "r" else 15.0)) % 360.0
            self.stamp["mouse"] = None
            self.vp.request_redraw()
            return True
        if tok == "t" and self.stamp.get("fit"):
            self.stamp["yaw"] = 0.0 if self.stamp["yaw"] else self.stamp["fit"]
            self.stamp["mouse"] = None
            self.vp.request_redraw()
            return True
        if tok in ("Prior", "Next"):
            step = float(getattr(self, "snap", 0.0) or 0.0) or 0.25
            self.stamp["up"] += step if tok == "Prior" else -step
            self.stamp["mouse"] = None
            self.vp.request_redraw()
            return True
        if tok.lower() == "escape":
            self.stamp_stop()
            return True
        return False

    def stamp_point(self, x, y):
        st = self.stamp
        hit = self._surface_under_view(x, y)
        if hit is None:
            (ox, oy, oz), (dx, dy, dz) = self.vp._screen_ray(x, y)
            level = self.vp.cam.focus[1]
            t = (level - oy) / dy if abs(dy) > 1e-6 else -1.0
            if not 0.0 < t < 5000.0:
                return None
            hit = (ox + dx * t, level, oz + dz * t)
        pf, step = st["pf"], float(getattr(self, "snap", 0.0) or 0.0)
        p = list(hit)
        if step > 0 and (GF.get(self) or st["yaw"] % 90.0):
            b = pf["base"]
            vs = [v for o in pf["objects"] for v in o["verts"]] + [v for m in pf.get("shown") or [] for v in m["verts"]]
            cs = [GF.into(self, spin((v[0] - b[0], 0.0, v[2] - b[2]), st["yaw"])) for v in vs or [b]]
            edge = [min(c[k] for c in cs) for k in range(3)]
            g = GF.to_grid(self, hit)
            p = list(GF.to_world(self, [round((g[k] + edge[k]) / step) * step - edge[k] if k != 1 else g[1] for k in range(3)]))
        elif step > 0:
            b = pf["base"]
            cs = [spin((a - b[0], 0.0, c - b[2]), st["yaw"]) for a in (pf["lo"][0], pf["hi"][0])
                  for c in (pf["lo"][2], pf["hi"][2])]
            for k in (0, 2):
                edge = min(c[k] for c in cs)
                p[k] = round((p[k] + edge) / step) * step - edge
        p[1] += st["up"]
        return tuple(p)

    def stamp_click(self, x, y):
        if isinstance(self.stamp, Outline):
            if hasattr(self.stamp, "finish"):
                return self.stamp.click(x, y)
            return self.outline_click(x, y)
        at = self.stamp_point(x, y)
        if at is None:
            self.log("Point at the ground or an object to place it.")
            return []
        made = self.part_place(self.stamp["pf"], at, self.stamp["yaw"])
        if not self.place_many():
            self.stamp_stop()
        return made

    def part_place(self, pf, at, yaw=0.0):
        self.push_undo("place " + (pf["name"] or "part"))
        try:
            made, lost, _n = place(self.doc, pf, at, yaw)
        except Exception as ex:
            self.undo()
            self.log("Could not place it: %s" % ex)
            raise
        if pf.get("after"):
            pf["after"](made)
        if self.stamp:
            self.stamp["n"] += 1
        self.doc.dirty = True
        self.selected = list(made)
        self.selection = made[0] if made else None
        self.refresh_tree()
        self.build_inspector()
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        self.log("Placed '%s' (%d item(s))." % (pf["name"] or "part", len(made)))
        if lost:
            self.log("  switched off, not in this level: %s" % ", ".join(lost[:8]))
        return made

    def stamp_draw(self):
        from OpenGL import GL
        st = self.stamp
        if isinstance(st, Outline):
            if hasattr(st, "finish"):
                return st.draw()
            return self.outline_draw()
        mouse = getattr(self.vp, "_mouse", None)
        if st is None or mouse is None:
            return
        cam = (tuple(self.vp.cam.focus), self.vp.cam.yaw, self.vp.cam.pitch, self.vp.cam.dist)
        if st["mouse"] != (mouse, cam):
            st["mouse"] = (mouse, cam)
            st["at"] = self.stamp_point(*mouse)
        if st["at"] is None:
            return
        if st["edges"] is None:
            seen = set()
            for a, b, c, _col in triangles(st["pf"])[:6000]:
                for p, q in ((a, b), (b, c), (c, a)):
                    seen.add((p, q) if p < q else (q, p))
            st["edges"] = list(seen)
        GL.glDisable(GL.GL_LIGHTING)
        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        GL.glDisable(GL.GL_DEPTH_TEST)
        GL.glPushMatrix()
        GL.glTranslatef(*st["at"])
        GL.glRotatef(st["yaw"], 0.0, 1.0, 0.0)
        GL.glColor4f(0.35, 1.0, 0.6, 0.55)
        if st.get("list") is None:
            st["list"] = GL.glGenLists(1)
            GL.glNewList(st["list"], GL.GL_COMPILE)
            GL.glBegin(GL.GL_LINES)
            for p, q in st["edges"]:
                GL.glVertex3f(*p)
                GL.glVertex3f(*q)
            GL.glEnd()
            GL.glEndList()
        GL.glCallList(st["list"])
        GL.glPopMatrix()
        GL.glDisable(GL.GL_BLEND)
        GL.glEnable(GL.GL_DEPTH_TEST)
        self.vp._gstate_reset()


class PartsWindow(tk.Toplevel):

    MINE = "My prefabs"

    def __init__(self, app):
        import wr_lgedit as L
        super().__init__(app.root)
        self.app, self.T = app, L.THEME
        self.docs, self.rows, self.ticks, self.pf = {}, [], [], None
        self.title("Prefabs and parts")
        self.transient(app.root)
        f = ttk.Frame(self)
        f.pack(fill="both", expand=True, padx=8, pady=8)
        f.columnconfigure(0, weight=1)
        f.columnconfigure(1, weight=1)
        f.rowconfigure(1, weight=1)
        top = ttk.Frame(f)
        top.grid(row=0, column=0, columnspan=2, sticky="we", pady=(0, 6))
        ttk.Label(top, text="Take from").pack(side="left")
        self.src = ttk.Combobox(top, state="readonly", width=34, values=[self.MINE] + sorted(self.levels()))
        self.src.set(self.MINE)
        self.src.pack(side="left", padx=6)
        self.what = ttk.Combobox(top, state="readonly", width=20, values=[ALL_MOVING, SCENERY])
        self.what.set(ALL_MOVING)
        self.src.bind("<<ComboboxSelected>>", lambda _e: self.fill())
        self.what.bind("<<ComboboxSelected>>", lambda _e: self.fill())
        left = ttk.Frame(f)
        left.grid(row=1, column=0, sticky="nsew")
        self.list = tk.Listbox(left, width=44, height=20, exportselection=False)
        bar = ttk.Scrollbar(left, command=self.list.yview)
        self.list.configure(yscrollcommand=bar.set)
        self.list.pack(side="left", fill="both", expand=True)
        bar.pack(side="left", fill="y")
        self.list.bind("<<ListboxSelect>>", lambda _e: self.show())
        self.list.bind("<Double-Button-1>", lambda _e: self.go())
        right = ttk.Frame(f)
        right.grid(row=1, column=1, sticky="nsew", padx=(8, 0))
        self.pic = tk.Label(right, bd=0)
        self.pic.pack(side="top", fill="x")
        self.info = ttk.Label(right, text="", justify="left", font=self.T["font_small"], wraplength=330)
        self.info.pack(side="top", anchor="w", pady=4)
        self.tree = ttk.Treeview(right, show="tree", height=6, selectmode="none")
        self.tree.bind("<Button-1>", self.tick)
        row = ttk.Frame(f)
        row.grid(row=2, column=0, columnspan=2, sticky="we", pady=(8, 0))
        self.b_go = ttk.Button(row, text="Place it (click in the 3D view)", command=self.go)
        self.b_go.pack(side="left")
        self.b_save = ttk.Button(row, text="Save as prefab\u2026", command=self.keep)
        self.b_del = ttk.Button(row, text="Delete prefab", command=self.drop)
        self.many = place_choice(row, app)
        self.many.pack(side="left", padx=(10, 0))
        ttk.Button(row, text="Close", command=self.destroy).pack(side="right")
        self.bind("<Escape>", lambda _e: self.app.stamp_stop() if self.app.stamp else self.destroy())
        self.fill()

    def scenes(self):
        d = (getattr(self.app, "game_dirs", None) or {}).get("scenes")
        root = getattr(self.app, "game_root", None)
        d = d or (os.path.join(root, "scenes") if root else None)
        return d if d and os.path.isdir(d) else None

    def levels(self):
        d = self.scenes()
        return [n[:-3] for n in os.listdir(d) if n.lower().endswith(".lg") and "_playtest" not in n] if d else []

    def doc_of(self, name):
        if name not in self.docs:
            self.configure(cursor="watch")
            self.update_idletasks()
            try:
                self.docs = {name: core.load_lg(os.path.join(self.scenes(), name + ".lg"))}
            finally:
                self.configure(cursor="")
        return self.docs[name]

    def fill(self):
        src = self.src.get()
        mine = src == self.MINE
        self.rows, self.ticks, self.pf = [], [], None
        for b, on in ((self.b_save, not mine), (self.b_del, mine)):
            b.pack_forget()
            if on:
                b.pack(side="left", padx=6)
        self.what.pack_forget()
        self.tree.pack_forget()
        if mine:
            names = sorted(n for n in os.listdir(FOLDER) if n.endswith(EXT)) if os.path.isdir(FOLDER) else []
            self.rows = [(n[:-len(EXT)], os.path.join(FOLDER, n)) for n in names]
        else:
            self.what.pack(side="left")
            try:
                doc = self.doc_of(src)
            except Exception as ex:
                messagebox.showerror("Prefabs and parts", "Could not open %s:\n%s" % (src, ex), parent=self)
                self.src.set(self.MINE)
                return self.fill()
            if self.what.get() == SCENERY:
                for (stem, tris, _xz, _y), objs in scenery(doc):
                    self.rows.append(("%s%s   %d triangles" % (stem, "  x%d" % len(objs) if len(objs) > 1 else "", tris),
                                      [objs[0]]))
            else:
                self.tree.pack(side="top", fill="both", expand=True)
                inside = embedded(doc)
                got = [(kind_of(s.cls), s) for s in doc.snias if model_of(doc, s, inside)]
                order = list(dict.fromkeys(KINDS.values()))
                got.sort(key=lambda x: (order.index(x[0]) if x[0] in order else 99, x[0], x[1].name.lower()))
                self.rows = [("%-8s %s" % (k, s.name), [s]) for k, s in got]
        self.list.delete(0, "end")
        for label, _x in self.rows:
            self.list.insert("end", label)
        self.pic.configure(image="", text="", width=1, height=1)
        self.info.configure(text=("Nothing saved yet. Select things in the level and use Object > Save selection "
                                  "as prefab, or choose a level above to take pieces from it.") if not self.rows else "")
        if self.rows:
            self.list.selection_set(0)
            self.show()

    def row(self):
        i = self.list.curselection()
        return self.rows[i[0]] if i else None

    def show(self):
        r = self.row()
        if r is None:
            return
        self.ticks = []
        if isinstance(r[1], str):
            try:
                self.pf = load_prefab(r[1])
            except Exception as ex:
                self.pf = None
                self.info.configure(text="Cannot read it: %s" % ex)
                return
        else:
            doc = self.docs[self.src.get()]
            if self.what.get() != SCENERY:
                inside = embedded(doc)
                for e in connected(doc, r[1]):
                    foe = isinstance(e, core.EdSnia) and bool(e.cls or e.tpl) and model_of(doc, e, inside) is None
                    self.ticks.append([not foe, e])
            self.draw_ticks()
            self.grab()
        self.paint()

    def grab(self):
        r = self.row()
        self.pf = capture(self.docs[self.src.get()], r[1] + [e for on, e in self.ticks if on],
                          name=stem_of(r[1][0].name).strip("_ ") or r[1][0].name, fresh=True,
                          colour=self.app.part_colour)

    def draw_ticks(self):
        self.tree.delete(*self.tree.get_children())
        for i, (on, e) in enumerate(self.ticks):
            what = "trigger" if isinstance(e, core.EdObject) else kind_of(e.cls) if e.cls else "point"
            self.tree.insert("", "end", iid=str(i), text="%s  %s   (%s)" % ("\u2611" if on else "\u2610", e.name, what))

    def tick(self, ev):
        i = self.tree.identify_row(ev.y)
        if i:
            self.ticks[int(i)][0] = not self.ticks[int(i)][0]
            self.draw_ticks()
            self.grab()
            self.paint()
        return "break"

    def paint(self):
        from PIL import ImageTk
        self._im = ImageTk.PhotoImage(picture(self.pf, 340, 230, self.T["bg_field"]), master=self)
        self.pic.configure(image=self._im, width=340, height=230)
        extra = "\nIt works together with these. Untick what you do not want." if self.ticks else ""
        self.info.configure(text=summary(self.pf) + extra)

    def go(self):
        if self.pf is not None:
            self.app.stamp_start(self.pf)

    def keep(self):
        if self.pf is not None:
            self.app.prefab_store(dict(self.pf), self.pf["name"])

    def drop(self):
        r = self.row()
        if r and isinstance(r[1], str) and messagebox.askyesno(
                "Delete prefab", "Delete the prefab '%s'? Copies already in levels stay." % r[0], parent=self):
            os.remove(r[1])
            self.fill()
