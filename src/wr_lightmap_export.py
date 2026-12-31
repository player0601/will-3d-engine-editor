
import json
import os
import shutil
import wr_extrafiles as XF
import math

import lightmap_baker as LB
import pct_writer as PW
import wr_lgedit_core as core


DEFAULT_SIZE = 512
DEFAULT_DENSITY = None
DEFAULT_AMBIENT = (0.0, 0.0, 0.0)
DEFAULT_SMOOTH_ANGLE = LB.DEFAULT_SMOOTH_ANGLE


def _is_domain_mesh(am):
    role = getattr(am, "role", None)
    if role in ("fog", "caust"):
        return True
    n = (getattr(am, "node", "") or "").lower()
    if "&dom" in n:
        return True
    return getattr(am, "fc", None) == 0x39


def atlas_names(level_name, page=0):
    base = os.path.splitext(os.path.basename(level_name or "level"))[0]
    return "%s_0_%d" % (base, page), "%s_0_%d_0" % (base, page)


def unlit_name(name):
    return "&ln" in (name or "").lower()


def no_shadow_name(name):
    return "&ns" in (name or "").lower()


def see_through_name(name):
    n = (name or "").lower()
    return "&tra" in n


def casts_shadow(o):
    if getattr(o, "is_domain", False) or (hasattr(o, "node") and _is_domain_mesh(o)):
        return False
    n = getattr(o, "name", None) or getattr(o, "node", "") or ""
    if unlit_name(n) or no_shadow_name(n) or see_through_name(n):
        return False
    return True


def shadow_casters(doc, policy=None):
    policy = policy or LB.DEFAULT_CASTER_POLICY
    out = []
    level = LB.main_sun_level(doc.lights) if policy == "original" else None
    for l in (doc.lights or []):
        kind = str(getattr(l, "ltype", "omni")).lower()
        if kind in ("amb", "ambient"):
            continue
        if not LB.normalize_light(l, policy, level)[5]:
            continue
        out.append(l)
    return out


def caster_reach(doc, samples=400, seed=5, policy="marked"):
    import random
    import lightmap_baker as LB

    casters = shadow_casters(doc, policy)
    if not casters:
        return []
    tris, pts = [], []
    for o in (doc.objects or []):
        if o.is_domain or not o.verts or not o.faces or not casts_shadow(o):
            continue
        vs = o.verts
        nv = len(vs)
        for f in o.faces:
            idx = [(f[0], f[1], f[2])]
            if len(f) == 4:
                idx.append((f[0], f[2], f[3]))
            for (a, b, c) in idx:
                if max(a, b, c) >= nv:
                    continue
                tris.append((vs[a], vs[b], vs[c]))
                n = LB._tri_normal(vs, a, b, c)
                if n is None:
                    continue
                pts.append((tuple((vs[a][i] + vs[b][i] + vs[c][i]) / 3.0
                                  for i in range(3)), n))
    if not tris or not pts:
        return []
    grid = LB.BF.make_grid(tris) or LB._TriGrid(tris)
    rnd = random.Random(seed)
    sample = pts if len(pts) <= samples else rnd.sample(pts, samples)
    out = []
    for l in casters:
        a = tuple(l.pos)
        facing = hit = 0
        for (wp, n) in sample:
            to = (a[0] - wp[0], a[1] - wp[1], a[2] - wp[2])
            d = math.sqrt(sum(c * c for c in to))
            if d < 1e-6:
                continue
            ld = tuple(c / d for c in to)
            if sum(n[i] * ld[i] for i in range(3)) <= 0.0:
                continue
            facing += 1
            orig = (wp[0] + n[0] * 0.2, wp[1] + n[1] * 0.2,
                    wp[2] + n[2] * 0.2)
            if not grid.ray_blocked(orig, ld, d * 0.999, None):
                hit += 1
        out.append((l, (100.0 * hit / facing) if facing else 0.0))
    return out


def _plain_name(n):
    return _re.sub(r"(_\$\d*)+$", "", (n or "").split("_#")[0].lower())


def lit_by(light, names):
    flags = getattr(light, "flags", 0)
    if not flags & 0xC00:
        return None
    if not light.targets:
        return set(range(len(names))) if flags & 0x400 and not flags & 0x800 else None
    listed = set(t.lower() for t in light.targets)
    inside = [n in listed or _plain_name(n) in listed for n in names]
    skip = set(i for i, q in enumerate(inside) if q == bool(flags & 0x800))
    return skip or None


def payload_names(doc, payload, actor_ix):
    names = [(o.name or "").lower() for o in doc.objects]
    names += [""] * (len(payload) - len(names))
    for k, am in actor_ix:
        names[k] = (getattr(am, "node", "") or "").lower()
    return names


def pieces(o):
    root = {}

    def find(k):
        while root[k] != k:
            root[k] = root[root[k]]
            k = root[k]
        return k

    at = [tuple(int(round(c * 50.0)) for c in v[:3]) for v in o.verts]
    for f in o.faces:
        for i in f[:3]:
            root.setdefault(at[i], at[i])
        for i in f[1:3]:
            root[find(at[i])] = find(at[f[0]])
    out = {}
    for k, f in enumerate(o.faces):
        out.setdefault(find(at[f[0]]), []).append(k)
    return list(out.values())


def piece_key(o, faces):
    vs = [o.verts[i] for k in faces for i in o.faces[k][:3]]
    return [_plain_name(o.name), len(faces)] + [
        round((min(v[k] for v in vs) + max(v[k] for v in vs)) * 0.5, 1) for k in range(3)]


_PARTS = []


def shipped_parts():
    if not _PARTS:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "wr_lightparts.json")) as fh:
                _PARTS.append(json.load(fh))
        except (OSError, ValueError):
            _PARTS.append({})
    return _PARTS[0]


def light_parts(doc, lights, names, first_id):
    have = {l.name: l for l in lights or [] if not isinstance(l, dict) and getattr(l, "flags", 0) & 0xC00}
    best = None
    for lv in shipped_parts().values():
        if not any(n in have for n in lv["lights"]):
            continue
        rows = {}
        for r in lv["parts"]:
            rows.setdefault(r[0], []).append(r)
        hits = []
        for i, o in enumerate(doc.objects):
            if o.is_domain or not o.faces or _plain_name(o.name) not in rows:
                continue
            for faces in pieces(o):
                k = piece_key(o, faces)
                for r in rows[k[0]]:
                    if r[1] == k[1] and all(abs(r[c] - k[c]) < 0.25 for c in (2, 3, 4)):
                        hits.append((i, faces, r))
                        break
        if hits and (best is None or len(hits) > len(best[1])):
            best = (lv, hits)
    if best is None:
        return {}, []
    lv, hits = best
    known = [(k, n, lit_by(have[n], names) or ()) for k, n in enumerate(lv["lights"]) if n in have]
    ids, extra = {}, []
    for i, faces, r in hits:
        if any((i in skip) == bool(r[5] >> k & 1) for k, n, skip in known):
            continue
        lit = ids.setdefault(i, [i] * len(doc.objects[i].faces))
        for f in faces:
            lit[f] = first_id + len(extra)
        extra.append((i, {n: bool(r[6] >> k & 1) for k, n, skip in known}))
    return ids, extra


def _near_tri(p, a, b, c):
    ab, ac = [b[k] - a[k] for k in range(3)], [c[k] - a[k] for k in range(3)]
    best = 1e30
    for i in range(5):
        for j in range(5 - i):
            u, v = i * 0.25, j * 0.25
            best = min(best, sum((a[k] + ab[k] * u + ac[k] * v - p[k]) ** 2 for k in range(3)))
    return best


def unlisted(doc, payload, names):
    lights = [l for l in doc.lights or [] if str(l.ltype).lower() not in ("ambient", "amb")]
    if not lights or any(not getattr(l, "flags", 0) & 0xC00 for l in lights):
        return []
    skips = [lit_by(l, names) or () for l in lights]
    listed = set(t.lower() for l in lights for t in l.targets)
    return [i for i, o in enumerate(payload) if o.get("verts") and not o.get("skip") and not o.get("occluder_only")
            and names[i] not in listed and _plain_name(names[i]) not in listed and all(i in k for k in skips)]


def nearest_face(payload, i, never):
    vs = payload[i]["verts"]
    p = [(min(v[k] for v in vs) + max(v[k] for v in vs)) * 0.5 for k in range(3)]
    order = []
    for q, o in enumerate(payload):
        if q in never or not o.get("verts") or not o.get("faces"):
            continue
        d = 0.0
        for k in range(3):
            lo, hi = min(v[k] for v in o["verts"]), max(v[k] for v in o["verts"])
            d += max(lo - p[k], 0.0, p[k] - hi) ** 2
        order.append((d, q))
    best = None
    for d, q in sorted(order):
        if best is not None and d >= best[0]:
            break
        vs = payload[q]["verts"]
        for f, t in enumerate(payload[q]["faces"]):
            got = _near_tri(p, vs[t[0]], vs[t[1]], vs[t[2]])
            if best is None or got < best[0]:
                best = (got, q, f)
    return best


def part_lists(doc, payload, actor_ix):
    names = payload_names(doc, payload, actor_ix)
    ids, extra = light_parts(doc, doc.lights, names, len(payload))
    for i, got in ids.items():
        payload[i]["lit_ids"] = got
    fresh = unlisted(doc, payload, names)
    never = set(fresh) | set(i for i, n in enumerate(names) if not n or unlit_name(n) or "&dom" in n)
    for i in fresh:
        got = nearest_face(payload, i, never)
        if got is None:
            continue
        _d, q, f = got
        at = payload[q].get("lit_ids")
        k = at[f] if at else q
        payload[i]["lit_ids"] = [len(payload) + len(extra)] * len(payload[i]["faces"])
        extra.append(extra[k - len(payload)] if k >= len(payload) else (q, {}))
    return names, extra


def lights_for_bake(lights, names, extra=()):
    import types
    out = []
    for l in lights or []:
        if isinstance(l, dict):
            out.append(l)
            continue
        d = types.SimpleNamespace(**{k: getattr(l, k) for k in ("ltype", "name", "pos", "rgb", "near", "far")})
        d.cast_shadows = getattr(l, "cast_shadows", True)
        d.unlimited = getattr(l, "unlimited", False)
        d.known = bool(getattr(l, "flags", 0))
        d.skip = lit_by(l, names)
        n = len(names)
        off = set(n + k for k, (i, on) in enumerate(extra) if not on.get(d.name, i not in (d.skip or ())))
        d.skip = (d.skip or set()) | off or None
        out.append(d)
    return out


def with_unlimited_reach(lights):
    import types
    out = []
    for l in lights or []:
        if isinstance(l, dict):
            d = dict(l)
            d["unlimited"] = True
        else:
            d = types.SimpleNamespace(
                ltype=getattr(l, "ltype", "omni"), name=getattr(l, "name", ""),
                pos=tuple(getattr(l, "pos", (0.0, 0.0, 0.0))),
                rgb=tuple(getattr(l, "rgb", (255, 255, 255))),
                near=getattr(l, "near", 0.0), far=getattr(l, "far", 0.0),
                cast_shadows=getattr(l, "cast_shadows", True),
                unlimited=True)
            d.flags, d.targets = getattr(l, "flags", 0), list(getattr(l, "targets", ()))
        out.append(d)
    return out


def bakeable_objects(doc):
    out = []
    for i, o in enumerate(doc.objects):
        if o.is_domain:
            continue
        if unlit_name(o.name):
            continue
        if not o.verts or not o.faces:
            continue
        out.append(i)
    return out


def doubled_objects(doc):
    import re
    seen, extra = {}, []
    for o in doc.objects:
        if getattr(o, "is_domain", False) or not o.verts or not o.faces:
            continue
        at = [tuple(int(round(c * 100.0)) for c in v) for v in o.verts]
        tex = list(o.face_tex_ids or [])
        faces = []
        for i, f in enumerate(o.faces):
            p = [at[k] for k in f[:3]]
            k = p.index(min(p))
            faces.append((p[k], p[k - 2], p[k - 1], tex[i] if i < len(tex) else -1))
        key = (re.sub(r"_\d+$", "", o.name).partition("&")[2], tuple(sorted(faces)))
        if key in seen:
            extra.append(o)
        else:
            seen[key] = o
    return extra


def day_night_lights(lights):
    kind = [getattr(lt, "period", "") for lt in lights]
    if "day" not in kind or "night" not in kind:
        return None
    return ([lt for lt, k in zip(lights, kind) if k != "night"],
            [lt for lt, k in zip(lights, kind) if k != "day"])


def mark_day_night(doc):
    lit = [o.name for o in doc.objects if getattr(o, "lm_uv_points", None)][:1]
    for lt in doc.lights:
        if lt.period and str(lt.ltype).lower() not in ("ambient", "amb"):
            lt.layer = 1 if lt.period == "night" else 0
            lt.targets = list(lit)
            if "_lm" not in lt.name:
                lt.name = doc.unique_light_name(lt.name + "_lm")


def _call(fn):
    return fn()


def bake_doc(doc, level_name=None, size=DEFAULT_SIZE,
             texels_per_unit=DEFAULT_DENSITY, ambient=DEFAULT_AMBIENT,
             shadows=True, extra_lights=None, replace_existing=True,
             progress=None, smooth_angle=None, bake_actors=False,
             max_pages=None, shadow_gap=None, shadow_keep=None, soften=True,
             light_scale=None, caster_policy=None, max_density=None,
             unlimited_all=False, runner=None):
    level_name = level_name or doc.source_path or "level"
    slot_name, layer_name = atlas_names(level_name, 0)

    idxs = bakeable_objects(doc)
    if not idxs:
        raise ValueError("no lightmappable geometry in this level")

    payload = []
    for i, o in enumerate(doc.objects):
        shade = i in idxs
        if not shade and not casts_shadow(o):
            payload.append({"verts": [], "faces": [], "skip": True})
            continue
        payload.append({"verts": o.verts, "faces": o.faces,
                        "skip": not shade, "join": _plain_name(o.name) or True,
                        "cast": casts_shadow(o),
                        "smooth_angle": getattr(o, "smooth_angle", None)})

    actor_ix = []
    for am in (getattr(doc, "actor_meshes", None) or []):
        if not am.verts or not am.faces:
            continue
        had_lm = bool(getattr(am, "lm_face_uvs", None)) and getattr(am, "lm_tex_id", None) is not None
        lightable = (bake_actors or had_lm) and not _is_domain_mesh(am) and (had_lm or not unlit_name(getattr(am, "node", "")))
        if not lightable and not casts_shadow(am):
            continue
        actor_ix.append((len(payload), am))
        payload.append({"verts": am.verts, "faces": am.faces,
                        "occluder_only": not lightable,
                        "cast": casts_shadow(am),
                        "smooth_angle": None})

    lights = list(doc.lights or [])
    if extra_lights:
        lights = lights + list(extra_lights)
    if unlimited_all:
        lights = with_unlimited_reach(lights)

    if smooth_angle is None:
        smooth_angle = getattr(doc, "smooth_angle", None)
    if smooth_angle is None:
        smooth_angle = DEFAULT_SMOOTH_ANGLE
    cycle = day_night_lights(lights)
    if cycle:
        max_pages = 1
        lights = cycle[0]

    def run(with_lights, k=0):
        if hasattr(progress, "part_of"):
            progress.part_of(k, 2 if cycle else 1)
        return (runner or _call)(lambda: LB.bake(
            payload, lights_for_bake(with_lights, *part_lists(doc, payload, actor_ix)), size=size, texels_per_unit=texels_per_unit,
            ambient=ambient, shadows=shadows, progress=progress,
            smooth_angle=smooth_angle, max_pages=max_pages,
            shadow_gap=(LB.SHADOW_GAP if shadow_gap is None else shadow_gap),
            shadow_keep=(LB.SHADOW_KEEP if shadow_keep is None
                         else shadow_keep),
            soften=soften,
            light_scale=(LB.LIGHT_SCALE if light_scale is None
                         else light_scale),
            caster_policy=(LB.DEFAULT_CASTER_POLICY
                           if caster_policy is None else caster_policy),
            max_density=max_density))

    res = run(lights)
    night = run(cycle[1], 1) if cycle else None

    n_pages = len(res.pages)
    page_slot, page_layer, page_id = [], [], []
    for pg in range(n_pages):
        sn, ln = atlas_names(level_name, pg)
        page_slot.append(sn)
        page_layer.append(ln)
    if replace_existing:
        spare = [i for i in sorted(getattr(doc, "tex_layers", None) or {})
                 if i < len(doc.textures) and doc.textures[i] not in page_slot]
        fresh = [sn for sn in page_slot if sn not in doc.textures]
        for k, i in enumerate(spare):
            doc.textures[i] = fresh[k] if k < len(fresh) else "white"
    for sn in page_slot:
        page_id.append(doc.tex_id(sn))
    ntex = len(doc.textures)

    layers = dict(getattr(doc, "tex_layers", None) or {})
    dropped = [nm for sid, lay in layers.items() if sid not in page_id
               for nm in lay]
    if replace_existing:
        layers = {sid: lay for sid, lay in layers.items() if sid in page_id}
    for pg in range(n_pages):
        layers[page_id[pg]] = [page_layer[pg]]
    night_layer = page_slot[0] + "_1"
    if night is not None:
        layers[page_id[0]] = [page_layer[0], night_layer]
    doc.tex_layers = layers
    doc.lightmap_names = list(page_layer)
    if night is not None:
        doc.lightmap_names.append(night_layer)

    n_actor_lit = 0
    for pi, am in actor_ix:
        pool, triples = res.uvs_for(pi)
        if not pool:
            continue
        pg = res.page_for(pi)
        am.lm_uv_points = pool
        am.lm_face_uvs = triples
        am.lm_tex_id = page_id[pg]
        am._lm_name = page_layer[pg]
        am.lm_dirty = True
        n_actor_lit += 1

    lit = 0
    for i, o in enumerate(doc.objects):
        pool, triples = res.uvs_for(i)
        if not pool:
            continue
        pg = res.page_for(i)
        o.lm_uv_points = pool
        o.lm_face_uvs = triples
        o.lm_tex_id = page_id[pg]
        o.lm_tex_name = page_layer[pg]
        o.lm_render_id = ntex + pg
        o.edited = True
        lit += 1

    if cycle:
        mark_day_night(doc)

    doc.lightmap_dirty = True
    doc.dirty = True

    stats = dict(res.stats)
    stats["objects"] = lit
    stats["actor_occluders"] = len(actor_ix)
    stats["actors_lit"] = n_actor_lit
    stats["slot"] = page_slot[0]
    stats["slot_id"] = page_id[0]
    stats["layer"] = page_layer[0]
    stats["pages"] = n_pages
    stats["page_layers"] = list(page_layer)
    stats["atlases"] = list(zip(page_layer, res.pages))
    if night is not None:
        stats["atlases"].append((night_layer, night.pages[0]))
    stats["dropped_layers"] = dropped if replace_existing else []
    return res.atlas_rgba, res.size, page_layer[0], stats


def has_lightmaps(doc):
    return bool(getattr(doc, "lightmap_names", None) or getattr(doc, "tex_layers", None)
                or any(o.lm_tex_id is not None or o.lm_uv_points for o in doc.objects)
                or any(a.lm_tex_id is not None or a.lm_uv_points
                       for a in getattr(doc, "actor_meshes", None) or []))


def remove_lightmaps(doc):
    slots = set(getattr(doc, "tex_layers", None) or {})
    names = list(getattr(doc, "lightmap_names", None) or [])
    n_obj = n_act = 0
    for o in doc.objects:
        if o.lm_tex_id is None and not o.lm_uv_points and not o.lm_face_uvs:
            continue
        o.lm_tex_id = o.lm_render_id = None
        o.lm_tex_name = ""
        o.lm_uv_points = []
        o.lm_face_uvs = []
        if o.tex_id in slots:
            o.tex_id = 0
        if o.global_tex_id in slots:
            o.global_tex_id = None
        if not o.edited and o.raw_bytes is not None:
            o.load_state = core._object_state(o)
        n_obj += 1
    for a in getattr(doc, "actor_meshes", None) or []:
        if a.lm_tex_id is None and not a.lm_uv_points and not a.lm_face_uvs:
            continue
        a.lm_tex_id = None
        a._lm_name = ""
        a.lm_uv_points = []
        a.lm_face_uvs = []
        a.lm_dirty = True
        n_act += 1
    doc.tex_layers = {}
    doc.lightmap_names = []
    n_tex = _drop_tail_slots(doc, slots)
    kept = 0
    for i in slots:
        if 0 <= i < len(doc.textures):
            doc.textures[i] = "white"
            kept += 1
    doc.lightmap_dirty = True
    doc.dirty = True
    return n_obj, n_act, names, n_tex, kept


def _drop_tail_slots(doc, slots):
    used = set()
    for o in doc.objects:
        used.update((o.tex_id, o.global_tex_id))
        used.update(o.extra_tex_ids or ())
        used.update(o.face_tex_ids or ())
        for ps in o.face_tex2 or ():
            used.update(p[1] for p in ps or ())
    for a in getattr(doc, "actor_meshes", None) or []:
        used.add(a.global_tex_id)
        used.update(a.face_tex_ids or ())
    src = getattr(doc, "_source_bytes", None)
    if src:
        used.update(t for _o, t in core._actor_tex_refs(src) if t not in slots)
    for o in doc.objects:
        used.update(t for _o, t in core._raw_tex_refs(o) if t not in slots)
    import wr_actorlib as AL
    for ch in (list(getattr(doc, "pending_tpl_chunks", None) or [])
               + list((getattr(doc, "tpl_overrides", None) or {}).values())):
        used.update(t for _o, t in AL.block_texture_refs(ch.to_bytes(0)) if t not in slots)
    for p in getattr(doc, "pending_actors", None) or []:
        used.update(t for _o, t in AL.block_texture_refs(p["block"]) if t not in slots)
    n = 0
    while doc.textures:
        i = len(doc.textures) - 1
        spare = doc.textures[i].lower() == "white" and "white" in [t.lower() for t in doc.textures[:i]]
        if i in used or not (i in slots or spare):
            break
        doc.textures.pop()
        n += 1
    return n


def leftover_slots(doc):
    white = [i for i, t in enumerate(doc.textures) if t.lower() == "white"]
    return max(0, len(white) - 1) if not getattr(doc, "tex_layers", None) and white and white[-1] == len(doc.textures) - 1 else 0


def lightmap_folder(tex_root):
    root = os.path.normpath(tex_root)
    return root if os.path.basename(root).lower() == "lm" else os.path.join(root, "lm")


def move_old_copy(tex_root, layer_name):
    folder = lightmap_folder(tex_root)
    old = os.path.join(os.path.normpath(tex_root), layer_name + ".pct")
    new = os.path.join(folder, layer_name + ".pct")
    if XF.SET["lightmap_backup"] and os.path.isfile(new) and not os.path.exists(new + ".bak"):
        shutil.copy2(new, new + ".bak")
    if os.path.normcase(old) == os.path.normcase(new) or not os.path.isfile(old):
        return None
    os.makedirs(folder, exist_ok=True)
    os.replace(old, new)
    return old


def write_atlas(atlas_rgba, size, layer_name, out_dir):
    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)
    path = os.path.join(out_dir, layer_name + ".pct")
    n = PW.write_pct_rgb888(atlas_rgba, size, size, path)
    return path, n


def bake_and_export(doc, lg_path, pct_dir=None, save_fn=None, **kw):
    if save_fn is None:
        import wr_lgedit_core
        save_fn = wr_lgedit_core.save_lg

    level_name = kw.pop("level_name", None) or lg_path
    atlas, size, layer, stats = bake_doc(doc, level_name=level_name, **kw)

    pct_dir = pct_dir or os.path.dirname(os.path.abspath(lg_path)) or "."
    pct_path, pct_bytes = write_atlas(atlas, size, layer, pct_dir)
    for name, page in stats["atlases"][1:]:
        write_atlas(page, size, name, pct_dir)

    blob = save_fn(doc, lg_path)
    stats["pct_path"] = pct_path
    stats["pct_bytes"] = pct_bytes
    stats["lg_bytes"] = len(blob)
    return stats


import re as _re


def existing_pages(doc):
    out = []
    for sid, layers in sorted((getattr(doc, "tex_layers", None) or {}).items()):
        if not layers:
            continue
        out.append((sid, doc.tex_name(sid), list(layers)))
    return out


def next_page_names(doc, level_name=None):
    base = os.path.splitext(os.path.basename(
        level_name or doc.source_path or "level"))[0]
    used = set()
    pat = _re.compile(r"^(?P<b>.+)_0_(?P<n>\d+)$")
    for _sid, name, _lay in existing_pages(doc):
        m = pat.match(name or "")
        if m:
            used.add(int(m.group("n")))
    for t in doc.textures:
        m = pat.match(t or "")
        if m and m.group("b") == base:
            used.add(int(m.group("n")))
    n = 0
    while n in used:
        n += 1
    return "%s_0_%d" % (base, n), "%s_0_%d_0" % (base, n), n


def objects_needing_light(doc):
    out = []
    for i, o in enumerate(doc.objects):
        if o.is_domain or not o.verts or not o.faces:
            continue
        has_lm = bool(o.lm_uv_points and o.lm_face_uvs
                      and len(o.lm_face_uvs) == len(o.faces))
        if getattr(o, "edited", False) or not has_lm:
            out.append(i)
    return out


def bake_doc_incremental(doc, indices=None, level_name=None, size=DEFAULT_SIZE,
                         texels_per_unit=DEFAULT_DENSITY,
                         ambient=DEFAULT_AMBIENT, shadows=True,
                         extra_lights=None, progress=None, smooth_angle=None,
                         occlude_with_whole_level=True, bake_actors=False,
                         max_pages=None, shadow_gap=None, shadow_keep=None, soften=True,
                         light_scale=None, caster_policy=None,
                         max_density=None, unlimited_all=False, runner=None):
    if indices is None:
        indices = objects_needing_light(doc)
    indices = [i for i in indices
               if 0 <= i < len(doc.objects)
               and doc.objects[i].verts and doc.objects[i].faces
               and not doc.objects[i].is_domain]
    if not indices:
        raise ValueError("nothing to light: no edited or unlit geometry. "
                         "Use the full bake to re-light the whole level.")

    want = set(indices)
    payload = []
    for i, o in enumerate(doc.objects):
        skip = i not in want
        if skip and not occlude_with_whole_level:
            payload.append({"verts": [], "faces": [], "skip": True})
            continue
        payload.append({"verts": o.verts, "faces": o.faces, "skip": skip,
                        "join": _plain_name(o.name) or True,
                        "cast": casts_shadow(o),
                        "smooth_angle": getattr(o, "smooth_angle", None)})

    actor_ix = []
    for am in (getattr(doc, "actor_meshes", None) or []):
        if not am.verts or not am.faces:
            continue
        lightable = bake_actors and not _is_domain_mesh(am)
        actor_ix.append((len(payload), am))
        payload.append({"verts": am.verts, "faces": am.faces,
                        "occluder_only": not lightable,
                        "cast": casts_shadow(am),
                        "smooth_angle": None})

    lights = list(doc.lights or [])
    if extra_lights:
        lights = lights + list(extra_lights)
    if unlimited_all:
        lights = with_unlimited_reach(lights)

    if smooth_angle is None:
        smooth_angle = getattr(doc, "smooth_angle", None)
    if smooth_angle is None:
        smooth_angle = DEFAULT_SMOOTH_ANGLE

    res = (runner or _call)(lambda: LB.bake(
                  payload, lights_for_bake(lights, *part_lists(doc, payload, actor_ix)), size=size, texels_per_unit=texels_per_unit,
                  ambient=ambient, shadows=shadows, progress=progress,
                  smooth_angle=smooth_angle, max_pages=max_pages,
                  shadow_gap=(LB.SHADOW_GAP if shadow_gap is None else shadow_gap),
                  shadow_keep=(LB.SHADOW_KEEP if shadow_keep is None
                               else shadow_keep),
                  soften=soften,
                  light_scale=(LB.LIGHT_SCALE if light_scale is None
                               else light_scale),
                  caster_policy=(LB.DEFAULT_CASTER_POLICY
                                 if caster_policy is None else caster_policy),
                  max_density=max_density))

    page_slot, page_layer, page_id = [], [], []
    for _pg in range(len(res.pages)):
        sn, ln, _n = next_page_names(doc, level_name)
        page_slot.append(sn)
        page_layer.append(ln)
        page_id.append(doc.tex_id(sn))
    slot_name, layer_name, slot_id = page_slot[0], page_layer[0], page_id[0]
    ntex = len(doc.textures)

    layers = dict(getattr(doc, "tex_layers", None) or {})
    names = list(getattr(doc, "lightmap_names", None) or [])
    for pg in range(len(res.pages)):
        layers.setdefault(page_id[pg], [])
        if page_layer[pg] not in layers[page_id[pg]]:
            layers[page_id[pg]] = list(layers[page_id[pg]]) + [page_layer[pg]]
        if page_layer[pg] not in names:
            names.append(page_layer[pg])
    doc.tex_layers = layers
    doc.lightmap_names = names
    _base = ntex - len(res.pages)

    lit = 0
    for i in indices:
        o = doc.objects[i]
        pool, triples = res.uvs_for(i)
        if not pool:
            continue
        pg = res.page_for(i)
        o.lm_uv_points = pool
        o.lm_face_uvs = triples
        o.lm_tex_id = page_id[pg]
        o.lm_tex_name = page_layer[pg]
        o.lm_render_id = _base + pg
        o.edited = True
        o.raw_bytes = None
        lit += 1

    n_actor_lit = 0
    for pi, am in actor_ix:
        pool, triples = res.uvs_for(pi)
        if not pool:
            continue
        am.lm_uv_points = pool
        am.lm_face_uvs = triples
        _pg = res.page_for(pi)
        am.lm_tex_id = page_id[_pg]
        am._lm_name = page_layer[_pg]
        am.lm_dirty = True
        n_actor_lit += 1

    doc.lightmap_dirty = True
    doc.dirty = True

    stats = dict(res.stats)
    stats["objects"] = lit
    stats["actor_occluders"] = len(actor_ix)
    stats["actors_lit"] = n_actor_lit
    stats["slot"] = slot_name
    stats["slot_id"] = slot_id
    stats["layer"] = layer_name
    stats["pages"] = len(res.pages)
    stats["page_layers"] = list(page_layer)
    stats["atlases"] = list(zip(page_layer, res.pages))
    stats["incremental"] = True
    stats["untouched_objects"] = len(doc.objects) - lit
    stats["existing_pages"] = [n for _s, n, _l in existing_pages(doc)
                               if n != slot_name]
    return res.atlas_rgba, res.size, layer_name, stats
