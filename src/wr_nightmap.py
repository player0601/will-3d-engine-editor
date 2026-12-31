import math
import os

import numpy as np

import wr_lgedit_core as core

DEFAULTS = dict(bright=40.0, blue=60.0, keep=True, reach=100.0)


def _lit(doc):
    for o in doc.objects:
        if not o.is_domain and o.lm_uv_points and o.lm_face_uvs and o.lm_tex_id is not None:
            yield o, o.lm_tex_id
    for a in doc.actor_meshes or ():
        if getattr(a, "lm_uv_points", None) and getattr(a, "lm_face_uvs", None) and a.lm_tex_id is not None:
            yield a, a.lm_tex_id


def pages_of(doc):
    used = {i for _m, i in _lit(doc)}
    plain, moving = [], []
    for i, lay in sorted((doc.tex_layers or {}).items()):
        if i not in used or not lay:
            continue
        night = len(lay) == 2 and lay[1].lower().endswith("_night")
        (plain if len(lay) == 1 or night else moving).append((i, lay[0]))
    return plain, moving


def sheet_shape(n):
    cols = rows = 1
    while cols * rows < n:
        if cols <= rows:
            cols *= 2
        else:
            rows *= 2
    return cols, rows


def night_colour(bright, blue):
    b = max(0.0, min(100.0, bright)) / 100.0
    k = max(0.0, min(100.0, blue)) / 100.0
    return np.array((b * (1.0 - 0.55 * k), b * (1.0 - 0.3 * k), b * (1.0 + 0.35 * k)), np.float32)


def local_lights(doc, reach):
    out = []
    for l in doc.lights:
        if str(l.ltype).lower() in ("ambient", "amb") or l.period == "day":
            continue
        r, g, b = l.rgb[:3]
        if 0.0 < l.far <= reach and max(l.rgb[:3]) >= 40 and r > b:
            out.append(l)
    return out


def _glow(doc, size, page, lights):
    w, h = size
    out = np.zeros((h, w, 3), np.float32)
    if not lights:
        return out
    lp = np.array([l.pos for l in lights], np.float32)
    near = np.array([max(0.0, l.near) for l in lights], np.float32)
    far = np.array([max(l.far, l.near + 0.01) for l in lights], np.float32)
    rgb = np.array([l.rgb[:3] for l in lights], np.float32) / 255.0
    for m, i in _lit(doc):
        if i != page:
            continue
        v = np.array(m.verts, np.float32)
        if not len(v):
            continue
        gap = np.maximum(np.maximum(v.min(0) - lp, lp - v.max(0)), 0.0)
        close = np.nonzero(np.sqrt((gap ** 2).sum(1)) < far)[0]
        if not len(close):
            continue
        uv = np.array(m.lm_uv_points, np.float32)[:, :2] * (w, h) - 0.5
        for f, t in zip(m.faces, m.lm_face_uvs):
            if not t or min(t[:3]) < 0 or max(t[:3]) >= len(uv) or max(f[:3]) >= len(v):
                continue
            p = v[list(f[:3])]
            gap = np.maximum(np.maximum(p.min(0) - lp[close], lp[close] - p.max(0)), 0.0)
            use = close[np.sqrt((gap ** 2).sum(1)) < far[close]]
            if not len(use):
                continue
            n = np.cross(p[1] - p[0], p[2] - p[0])
            ln = float(np.sqrt((n ** 2).sum()))
            if ln < 1e-9:
                continue
            n /= ln
            a, b, c = uv[list(t[:3])]
            x0, x1 = max(0, int(min(a[0], b[0], c[0])) - 1), min(w - 1, int(max(a[0], b[0], c[0])) + 2)
            y0, y1 = max(0, int(min(a[1], b[1], c[1])) - 1), min(h - 1, int(max(a[1], b[1], c[1])) + 2)
            area = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
            if x1 < x0 or y1 < y0 or abs(area) < 1e-9:
                continue
            xs, ys = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
            k1 = ((xs - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (ys - a[1])) / area
            k2 = ((b[0] - a[0]) * (ys - a[1]) - (xs - a[0]) * (b[1] - a[1])) / area
            k0 = 1.0 - k1 - k2
            longest = max(math.dist(a, b), math.dist(b, c), math.dist(c, a))
            edge = -1.2 * longest / abs(area)
            inside = (k0 >= edge) & (k1 >= edge) & (k2 >= edge)
            if not inside.any():
                continue
            yy, xx = ys[inside], xs[inside]
            at = k0[inside][:, None] * p[0] + k1[inside][:, None] * p[1] + k2[inside][:, None] * p[2]
            to = lp[use][None] - at[:, None]
            d = np.sqrt((to ** 2).sum(2))
            fall = np.clip((far[use] - d) / np.maximum(far[use] - near[use], 0.01), 0.0, 1.0)
            turn = np.abs((to * n).sum(2)) / np.maximum(d, 1e-4)
            add = (fall * (0.25 + 0.75 * turn)) @ rgb[use]
            out[yy, xx] = np.maximum(out[yy, xx], add)
    return out


def darken(day, colour, glow=None):
    d = day.astype(np.float32)
    night = d * colour
    if glow is not None:
        kept = np.minimum(d, glow * 255.0 * 1.3)
        night = np.maximum(night, kept)
    return np.clip(night + 0.5, 0, 255).astype(np.uint8)


def anchor(doc, page):
    count = {}
    for o in doc.objects:
        count[o.name.lower()] = count.get(o.name.lower(), 0) + 1
    for o in doc.objects:
        if o.is_domain or o.lm_tex_id != page or not o.lm_uv_points or not o.lm_face_uvs:
            continue
        if count[o.name.lower()] == 1 and len(o.name) < 60 and o.lm_face_uvs[0]:
            return o.name
    return None


def build(doc, read, opts, level_name=None):
    plain, moving = pages_of(doc)
    if not plain:
        raise ValueError("This level has no baked lightmap to make a night version of. Bake one first.")
    name = next((n for n in (anchor(doc, i) for i, _n in plain) if n), None)
    if name is None:
        raise ValueError("No object with its own name uses this lightmap, so the game could not find it.")
    days = []
    for _i, page in plain:
        im = read(page)
        if im is None:
            raise ValueError("The lightmap picture %s was not found in the texture folder." % page)
        days.append(im.convert("RGB"))
    said = []
    first = plain[0][0]
    if len(plain) == 1:
        day_name = plain[0][1]
        day = np.asarray(days[0])
        files = []
        stem = day_name[:-2] if day_name.endswith("_0") else day_name
        stem = stem[:-4] if stem.lower().endswith("_day") else stem
    else:
        cw = max(im.size[0] for im in days)
        ch = max(im.size[1] for im in days)
        cols, rows = sheet_shape(len(days))
        if max(cw * cols, ch * rows) > 4096:
            raise ValueError("The %d lightmap pages do not fit on one page." % len(days))
        day = np.zeros((ch * rows, cw * cols, 3), np.uint8)
        place = {}
        for k, (im, (i, _n)) in enumerate(zip(days, plain)):
            x, y = k % cols, k // cols
            day[y * ch:(y + 1) * ch, x * cw:(x + 1) * cw] = np.asarray(im if im.size == (cw, ch) else im.resize((cw, ch)))
            place[i] = (x, y)
        base = os.path.splitext(os.path.basename(level_name or doc.source_path or "level"))[0]
        stem = "%s_all" % base[:40]
        day_name = stem + "_day"
        files = [(day_name, day)]
        for m, i in list(_lit(doc)):
            if i not in place:
                continue
            x, y = place[i]
            m.lm_uv_points = [((x + min(1.0, max(0.0, p[0]))) / cols, (y + min(1.0, max(0.0, p[1]))) / rows) + tuple(p[2:])
                              for p in m.lm_uv_points]
            m.lm_tex_id = first
            if isinstance(m, core.EdObject):
                m.lm_tex_name = day_name
                m.lm_render_id = len(doc.textures)
                m.raw_bytes = None
                m.edited = True
            else:
                m._lm_name = day_name
                m.lm_dirty = True
        gone = {n for _i, n in plain}
        layers = {i: v for i, v in doc.tex_layers.items() if i not in place}
        for i in place:
            doc.textures[i] = stem if i == first else "white"
        layers[first] = [day_name]
        doc.tex_layers = layers
        doc.lightmap_names = [day_name] + [n for n in doc.lightmap_names if n not in gone]
        doc.mark_geometry_dirty()
        doc.lightmap_dirty = True
        said.append("%d lightmap pages joined into one of %d x %d" % (len(days), day.shape[1], day.shape[0]))
    lights = local_lights(doc, opts["reach"]) if opts["keep"] else []
    glow = _glow(doc, (day.shape[1], day.shape[0]), first, lights) if lights else None
    night = darken(day, night_colour(opts["bright"], opts["blue"]), glow)
    night_name = stem + "_night"
    files.append((night_name, night))
    doc.tex_layers[first] = [day_name, night_name]
    doc.lightmap_names = [n for n in doc.lightmap_names if n != night_name]
    doc.lightmap_names.append(night_name)
    if lights:
        said.append("%d small lights stay on at night" % len(lights))

    doc.lights[:] = [l for l in doc.lights if not l.name.lower().startswith(("dn_day_lm", "dn_night_lm"))]
    import wr_daynight as DN
    for l in doc.lights:
        DN.set_when(doc, l, "")
    at = DN.extent(doc)[0]
    for k, when in enumerate(("day", "night")):
        l = doc.add_light("dn_%s_lm" % when, float(at[0]), float(at[1]), float(at[2]), rgb=(0, 0, 0), near=1.0, far=2.0)
        DN.set_when(doc, l, when)
        l.layer, l.targets = k, [name]
    doc.lights_dirty = doc.lightmap_dirty = doc.dirty = True
    if moving:
        said.append("%d page(s) with moving light stay as they are" % len(moving))
    return files, said


def write(files, folder):
    import pct_writer as PW
    os.makedirs(folder, exist_ok=True)
    out = []
    for name, rgb in files:
        h, w = rgb.shape[:2]
        rgba = np.dstack([rgb, np.full((h, w), 255, np.uint8)]).tobytes()
        path = os.path.join(folder, name + ".pct")
        PW.write_pct_rgb888(rgba, w, h, path)
        out.append((name, path))
    return out
