from wr_sheets import tpl_sheets
import math

import wr_lgedit_core as core
import wr_sound as SND

DOOR_DEFAULT = 18.0
DOOR_LOCK_MSG = 3.0
PLAYER_RADIUS = 0.8
PLAYER_EYE = 1.6
PLAYER_STEP = 0.9
PLAYER_JUMP = 1.58

COL = {
    "door": (1.0, 0.64, 0.23), "sound": (0.21, 0.82, 0.63), "sound2": (0.12, 0.45, 0.36),
    "kill": (1.0, 0.22, 0.22), "light": (1.0, 0.9, 0.45), "light2": (0.55, 0.48, 0.2),
    "other": (0.55, 0.65, 1.0), "link": (0.55, 0.85, 1.0), "link_in": (1.0, 0.6, 0.95),
    "bad": (1.0, 0.35, 0.35), "size": (0.95, 0.95, 0.95), "player": (0.45, 1.0, 0.55),
}

SPHERES = {
    ("SOB_BLADE", "killrangemax"): ("kill", "kills within"),
    ("SOB_SPIKE", "killrange"): ("kill", "kills within"),
    ("NICHE", "soundbreakradmin"): ("sound", "break sound, full volume"),
    ("NICHE", "soundbreakradmax"): ("sound2", "break sound heard to"),
    ("FLAME", "lightdistoff"): ("light2", "light switches off past"),
    ("REFLECTION", "sphradius"): ("other", "reflection radius"),
    ("WATER", "maxdistupdate"): ("other", "waves move within"),
    ("CAUSTICS", "maxdist"): ("other", "caustics seen within"),
    ("PROJ_SHD", "maxdist"): ("other", "shadow reaches"),
    ("LOD", "maxdist"): ("other", "drawn within"),
    ("RENDER", "detaildistoff"): ("other", "detail texture within"),
}

LINK_KEYS = {"objname", "anchor", "target", "vis", "trackobj", "followobj", "actorwaypoint"}


def base_key(k):
    i = k.rfind("_")
    return k[:i] if i > 0 and k[i + 1:].isdigit() else k


def script_of(doc, ent):
    s = getattr(ent, "script", "") or ""
    if isinstance(ent, core.EdSnia):
        t = tpl_sheets(doc)
        base = t.get(ent.tpl) or t.get(ent.cls) or t.get(ent.name) or ""
        if base and base != s:
            return base, s
    return "", s


def merged(doc, ent):
    base, own = script_of(doc, ent)
    out, order = {}, []
    for text in (base, own):
        for name, kv in SND.sections(text):
            if name not in out:
                out[name] = {}
                order.append(name)
            out[name].update(kv)
    return [(n, out[n]) for n in order]


def place(ent):
    if isinstance(ent, core.EdSnia):
        return tuple(ent.pos)
    if isinstance(ent, (core.EdLight, core.EdNode)):
        return tuple(ent.pos)
    lo, hi = bounds(ent)
    return tuple((lo[i] + hi[i]) * 0.5 for i in range(3))


def bounds(ent):
    vs = getattr(ent, "verts", None)
    if not vs:
        p = tuple(getattr(ent, "pos", (0.0, 0.0, 0.0)))
        return p, p
    return (tuple(min(v[i] for v in vs) for i in range(3)), tuple(max(v[i] for v in vs) for i in range(3)))


def visual_place(doc, ent, meshes=None):
    if isinstance(ent, core.EdSnia):
        ms = (meshes or {}).get(ent.name) if meshes is not None else doc.actor_meshes_for(ent)
        if ms:
            bs = [bounds(m) for m in ms]
            return tuple((min(b[0][i] for b in bs) + max(b[1][i] for b in bs)) * 0.5 for i in range(3))
    return place(ent)


def owner(doc, ent):
    if isinstance(ent, core.EdActorMesh):
        for s in doc.snias:
            if s.name in (ent.inst_name, ent.actor):
                return s
        return None
    return ent


def _val(kv, key):
    v = SND._num(kv, key, 0.0)
    return v if v > 0 else 0.0


def ranges(doc, ent):
    if isinstance(ent, core.EdLight):
        if ent.unlimited:
            return []
        p = tuple(ent.pos)
        out = []
        if ent.near and ent.near > 0:
            out.append(("sphere", p, float(ent.near), "light", "full light to %g" % ent.near))
        if ent.far and ent.far > 0:
            out.append(("sphere", p, float(ent.far), "light2", "fades out at %g" % ent.far))
        return out
    secs = merged(doc, ent)
    cls = (getattr(ent, "cls", "") or "").lower()
    if not secs and cls != "door":
        return []
    out = []
    p = place(ent)
    names = [n for n, _k in secs]
    if cls == "door" or (isinstance(ent, core.EdSnia) and "DOOR" in names):
        kv = next((k for n, k in secs if n == "DOOR"), {})
        r = SND._num(kv, "radopen", DOOR_DEFAULT) if "radopen" in kv else DOOR_DEFAULT
        if r > 0:
            own = "" if "radopen" in kv else " (the default)"
            out.append(("cyl", p, r, r * 0.5, "door", "opens within %g%s" % (r, own)))
        if any(_val(k, "nmblocks") > 0 for _n, k in secs):
            out.append(("cyl", p, DOOR_LOCK_MSG, DOOR_LOCK_MSG * 0.5, "bad", "\"locked\" message"))
    for name, kv in secs:
        sec = base_key(name)
        for k in kv:
            hit = SPHERES.get((sec, k))
            r = _val(kv, k) if hit else 0.0
            if hit and 0 < r < 1e6:
                at = p
                if sec == "SOB_BLADE" and kv.get("trackobj"):
                    m = next((m for m in doc.actor_meshes_for(ent) if m.node == kv["trackobj"]), None) \
                        if isinstance(ent, core.EdSnia) else None
                    at = place(m) if m is not None else p
                out.append(("sphere", at, r, hit[0], "%s %g" % (hit[1], r)))
    text = "\n".join(script_of(doc, ent))
    if "[sound" in text.lower() and not getattr(ent, "is_domain", False):
        spec = SND.parse_sounds(text)
        seen = set()
        for s in spec["sounds"]:
            c = SND.channel_of(spec, s)
            key = (c["min"], c["max"])
            if c["flat"] or key in seen:
                continue
            seen.add(key)
            if 0 < c["min"] < 1e6:
                out.append(("sphere", p, c["min"], "sound", "%s: full volume to %g" % (s["name"], c["min"])))
            if 0 < c["max"] < 1e6:
                out.append(("sphere", p, c["max"], "sound2", "%s: heard to %g" % (s["name"], c["max"])))
    return out


def link_names(doc, ent):
    out = []
    for sec, kv in merged(doc, ent):
        for k, v in kv.items():
            b = base_key(k)
            if (b in LINK_KEYS or b.endswith("_objname")) and v and v.lower() not in ("msg", "music", "player", "plr"):
                cmd = kv.get("cmd", "")
                what = cmd if b == "objname" and cmd else b
                part = b.endswith("objname") and SND._yes(kv, b[:-7] + "ispartialname")
                out.append((v, "%s %s" % (sec, what), part))
    return out


def in_file(doc, name):
    data = getattr(doc, "_source_bytes", None)
    return bool(data and name and (b"\0" + name.encode("latin-1", "replace") + b"\0") in data)


def all_links(doc):
    key = ([(s, s.name, s.script, s.tpl, s.cls) for s in doc.snias],
           [(o, o.name, o.script) for o in list(doc.objects) + list(doc.nodes)], dict(tpl_sheets(doc)))
    hit = getattr(doc, "_links_memo", None)
    if hit is None or hit[0] != key:
        hit = doc._links_memo = (key, _all_links(doc))
    return hit[1]


def _all_links(doc):
    by = {}
    for e in list(doc.snias) + list(doc.objects) + list(doc.nodes):
        by.setdefault(e.name.lower(), []).append(e)
    out = []
    for e in list(doc.snias) + [o for o in list(doc.objects) + list(doc.nodes) if (o.script or "").strip()]:
        for name, what, part in link_names(doc, e):
            low = name.lower()
            hits = by.get(low) or []
            if part:
                hits = [x for k, v in by.items() if k.startswith(low) for x in v]
            for x in hits or [None]:
                out.append((e, x, name, what))
    return out


def throws(doc):
    import wr_runtime as RT
    out = {}
    for s, _p, h, tgt in RT.trampolines(doc):
        if tgt is None:
            continue
        a = RT.throw_start(doc, s)
        sol = RT.launch_solution(a, h, target_pos=tgt.pos)
        text = "throws to %s  (%.3g up, %.1f s)" % (tgt.name, h, sol["time"]) if sol["solved"] else \
            "cannot reach %s: height %.3g is too low" % (tgt.name, h)
        out[id(s)] = (tgt, RT.apex_point(a, sol), text)
    return out


def ring(c, r, axis, n=48):
    out = []
    for k in range(n):
        a = 2 * math.pi * k / n
        u, v = math.cos(a) * r, math.sin(a) * r
        out.append((c[0] + u, c[1], c[2] + v) if axis == 1 else
                   (c[0] + u, c[1] + v, c[2]) if axis == 2 else (c[0], c[1] + u, c[2] + v))
    return out


def _loop(pts):
    return [(pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts))]


def shape_lines(sh):
    if sh[0] == "sphere":
        out = []
        for ax in (0, 1, 2):
            out += _loop(ring(sh[1], sh[2], ax))
        return out
    c, r, h = sh[1], sh[2], sh[3]
    top, bot = (c[0], c[1] + h, c[2]), (c[0], c[1] - h, c[2])
    a, b = ring(top, r, 1), ring(bot, r, 1)
    return _loop(a) + _loop(b) + _loop(ring(c, r, 1)) + [(a[i], b[i]) for i in range(0, len(a), 6)]


def label_spots(sh):
    c, r = sh[1], sh[2]
    out = ring(c, r, 1, 32)
    if sh[0] == "sphere":
        out += ring(c, r, 0, 16) + ring(c, r, 2, 16)
    return out


def arrow_lines(a, b, size):
    out = [(a, b)]
    d = [b[i] - a[i] for i in range(3)]
    L = math.sqrt(sum(c * c for c in d))
    if L < 1e-6:
        return out
    d = [c / L for c in d]
    s = (-d[2], 0.0, d[0]) if abs(d[0]) + abs(d[2]) > 1e-3 else (1.0, 0.0, 0.0)
    q = math.sqrt(s[0] ** 2 + s[2] ** 2) or 1.0
    s = (s[0] / q, 0.0, s[2] / q)
    h = min(size, L * 0.4)
    for at in (b, tuple(a[i] + d[i] * L * 0.5 for i in range(3))):
        for sg in (1, -1):
            out.append((at, tuple(at[i] - d[i] * h + s[i] * h * 0.45 * sg for i in range(3))))
    return out


def box_lines(lo, hi):
    c = [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    return [(c[i], c[j]) for i in range(8) for j in range(i + 1, 8)
            if sum(1 for k in range(3) if c[i][k] != c[j][k]) == 1]


def gather(doc, sel, show, marker=None):
    lines, labels = [], []

    def add(pairs, col):
        lines.append((COL[col], pairs))

    picked = []
    for e in sel:
        o = owner(doc, e)
        if o is not None and o not in picked:
            picked.append(o)
    ids = set(id(e) for e in picked)
    if show.get("ranges") or show.get("ranges_all"):
        ents = list(picked)
        if show.get("ranges_all"):
            ents = list(doc.snias) + list(doc.objects) + list(doc.lights)
        n = 0
        for e in ents:
            for sh in ranges(doc, e):
                if sh[2] > 5000:
                    continue
                add(shape_lines(sh), sh[-2])
                if id(e) in ids:
                    labels.append((label_spots(sh), sh[-1], sh[-2], n))
                    n += 1
    if show.get("links") or show.get("links_all"):
        meshes = {}
        for m in doc.actor_meshes:
            meshes.setdefault(m.actor, []).append(m)
        arcs = throws(doc) if show.get("arcs", True) else {}
        for src, dst, name, what in show.get("link_cache") or all_links(doc):
            mine, theirs = id(src) in ids, dst is not None and id(dst) in ids
            if not (show.get("links_all") or mine or theirs):
                continue
            arc = arcs.get(id(src)) if dst is not None and what in ("TRAMPOLINE target", "KATAPULT target") else None
            if arc is not None and arc[0] is dst:
                if mine or theirs:
                    labels.append((arc[1], arc[2] if mine else "from %s: %s" % (src.name, arc[2]),
                                   "link" if mine else "link_in", 0))
                continue
            a = visual_place(doc, src, meshes)
            if dst is None:
                if mine:
                    there = in_file(doc, name)
                    labels.append((a, "%s -> %s (%s)" % (what, name, "a group with no shape" if there else
                                                          "not in this level"), "link" if there else "bad", 0))
                continue
            if dst is src:
                continue
            b = visual_place(doc, dst, meshes)
            col = "link" if mine or not theirs else "link_in"
            L = math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))
            add(arrow_lines(a, b, max(0.4, L * 0.05)), col)
            if mine or theirs:
                other = dst.name if mine else src.name
                t = 0.5 if mine else 0.35
                labels.append((tuple(a[i] + (b[i] - a[i]) * t for i in range(3)),
                               ("%s -> %s" if mine else "%s from %s") % (what, other), col, 0))
    for e in sel:
        if isinstance(e, core.EdNode):
            for o in core.node_areas(doc, e):
                if o.verts:
                    add(box_lines(*bounds(o)), "link")
                    labels.append((place(o), o.name, "link", 0))
    sel = [e for e in sel if not isinstance(e, core.EdNode)]
    if show.get("sizes") and sel:
        if len(sel) <= 6:
            for e in sel:
                lo, hi = bounds(e)
                if getattr(e, "is_domain", False):
                    from wr_lgedit import _script_height
                    hi = (hi[0], lo[1] + _script_height(e.script), hi[2])
                d = [hi[i] - lo[i] for i in range(3)]
                if max(d) > 1e-6:
                    add(box_lines(lo, hi), "size")
                    labels.append(((hi[0], hi[1], hi[2]), "%.2f x %.2f x %.2f  (X Y Z)" % tuple(d), "size", 0))
        if len(sel) == 2:
            a, b = place(sel[0]), place(sel[1])
            add([(a, b)], "size")
            d = [b[i] - a[i] for i in range(3)]
            labels.append((tuple((a[i] + b[i]) * 0.5 for i in range(3)),
                           "%.2f apart  (X %.2f, Y %.2f, Z %.2f)" % (
                               math.sqrt(sum(c * c for c in d)), d[0], d[1], d[2]), "size", 0))
    if marker is not None:
        x, y, z = marker
        add(_loop(ring((x, y, z), PLAYER_RADIUS, 1, 24)) + _loop(ring((x, y + PLAYER_EYE, z), PLAYER_RADIUS, 1, 24))
            + [((x + dx * PLAYER_RADIUS, y, z + dz * PLAYER_RADIUS),
                (x + dx * PLAYER_RADIUS, y + PLAYER_EYE, z + dz * PLAYER_RADIUS))
               for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))], "player")
        for h, txt in ((PLAYER_STEP, "walks up %.1f" % PLAYER_STEP), (PLAYER_EYE, "eyes at %.1f" % PLAYER_EYE),
                       (PLAYER_JUMP + PLAYER_STEP, "jumps onto %.1f" % (PLAYER_JUMP + PLAYER_STEP))):
            q = 1.6
            add([((x - q, y + h, z), (x + q, y + h, z)), ((x, y + h, z - q), (x, y + h, z + q))], "player")
            labels.append(((x + q, y + h, z), txt, "player", 0))
    return lines, labels


SHOW_KEYS = (("ranges", True), ("ranges_all", False), ("links", True), ("links_all", False), ("sizes", False))


class RangesMixin(object):

    def rg_state(self):
        s = getattr(self, "_rg_show", None)
        if s is None:
            s = self._rg_show = {k: bool(self._load_cfg_value("show_" + k, d)) for k, d in SHOW_KEYS}
        return s

    def rg_toggle(self, key):
        s = self.rg_state()
        s[key] = not s[key]
        self._sync_view_var(key, s[key])
        self._save_cfg_value("show_" + key, s[key])
        self.vp.request_redraw()

    def rg_player_marker(self):
        if getattr(self, "_rg_marker", None) is not None:
            self._rg_marker = None
            self.log("Player size marker removed.")
        else:
            hit = self._surface_under_view()
            if hit is None:
                self.log("Player size marker: look at a floor first (it goes to the middle of the view).")
                return
            self._rg_marker = hit
            self.log("Player size marker: %.1f wide, eyes at %.1f, walks up steps of %.1f, jumps %.2f high. "
                     "Use the same menu item to remove it." % (PLAYER_RADIUS * 2, PLAYER_EYE, PLAYER_STEP, PLAYER_JUMP))
        self.vp.request_redraw()

    def rg_signature(self):
        sel = self.selected or ([self.selection] if self.selection else [])
        out = [id(self.doc), tuple((self.doc.tpl_script_edits or {}).items()), len(self.doc.pending_tpl_chunks or ()),
               getattr(self, "_rg_marker", None), tuple(sorted(self.rg_state().items())), getattr(self, "show_trampolines", True),
               len(self.doc.snias), len(self.doc.objects), len(self.doc.lights)]
        for e in sel[:40]:
            vs = getattr(e, "verts", None)
            out.append((id(e), getattr(e, "name", ""), getattr(e, "script", ""), tuple(getattr(e, "pos", ())),
                        getattr(e, "near", 0), getattr(e, "far", 0),
                        (len(vs), vs[0], vs[-1], vs[len(vs) // 2]) if vs else None))
        return out

    def rg_data(self):
        sig = self.rg_signature()
        hit = getattr(self, "_rg_cache", None)
        if hit is not None and hit[0] == sig:
            return hit[1]
        show = dict(self.rg_state(), arcs=getattr(self, "show_trampolines", True))
        sel = list(self.selected or ([self.selection] if self.selection else []))[:40]
        if not show["ranges_all"] and not show["links_all"] and not sel and getattr(self, "_rg_marker", None) is None:
            data = ([], [])
        else:
            data = gather(self.doc, sel, show, getattr(self, "_rg_marker", None))
        self._rg_cache = (sig, data)
        return data


def np_rgba(cols, alpha):
    import numpy as np
    out = np.empty((len(cols), 4), np.float32)
    out[:, :3] = cols
    out[:, 3] = alpha
    return out


class RangesGL(object):

    def _ranges_gl(self):
        from OpenGL import GL
        import wr_lgedit as W
        try:
            lines, labels = self.app.rg_data()
        except Exception as ex:
            if getattr(self, "_rg_err", None) != str(ex):
                self._rg_err = str(ex)
                self.app.log("Ranges overlay: %s" % ex)
            return
        if not lines and not labels:
            return
        made = getattr(self, "_rg_arrays", None)
        if made is None or made[0] is not lines:
            import numpy as np
            pts, cols = [], []
            for col, pairs in lines:
                if pairs:
                    p = np.asarray(pairs, np.float32).reshape(-1, 3)
                    pts.append(p)
                    cols.append(np.tile(np.asarray([col[:3]], np.float32), (len(p), 1)))
            made = self._rg_arrays = (lines, np.concatenate(pts) if pts else None,
                                      [np_rgba(np.concatenate(cols), a) for a in (0.25, 0.95)] if pts else None)
        _own, pts, cols = made
        GL.glDisable(GL.GL_LIGHTING)
        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        GL.glDepthMask(GL.GL_FALSE)
        for passno, (alpha, width) in enumerate(((0.25, 1.0), (0.95, 1.6))):
            if pts is None:
                break
            if passno == 0:
                GL.glDisable(GL.GL_DEPTH_TEST)
            else:
                GL.glEnable(GL.GL_DEPTH_TEST)
                GL.glDepthFunc(GL.GL_LEQUAL)
            GL.glLineWidth(width)
            rgba = cols[passno]
            GL.glPushClientAttrib(GL.GL_CLIENT_VERTEX_ARRAY_BIT)
            GL.glBindBuffer(GL.GL_ARRAY_BUFFER, 0)
            GL.glDisableClientState(GL.GL_NORMAL_ARRAY)
            GL.glDisableClientState(GL.GL_TEXTURE_COORD_ARRAY)
            GL.glEnableClientState(GL.GL_VERTEX_ARRAY)
            GL.glEnableClientState(GL.GL_COLOR_ARRAY)
            GL.glVertexPointer(3, GL.GL_FLOAT, 0, pts)
            GL.glColorPointer(4, GL.GL_FLOAT, 0, rgba)
            GL.glDrawArrays(GL.GL_LINES, 0, len(pts))
            GL.glPopClientAttrib()
        GL.glLineWidth(1.0)
        GL.glDepthMask(GL.GL_TRUE)
        self._labels_gl([(p, t, COL[c]) for p, t, c, _n in labels[:60]])
        GL.glDisable(GL.GL_BLEND)
        GL.glEnable(GL.GL_DEPTH_TEST)
        self._gstate_reset()

    def _label_tex(self, text, col):
        from OpenGL import GL
        cache = getattr(self, "_lab_cache", None)
        if cache is None:
            cache = self._lab_cache = {}
        key = (text, col)
        if key in cache:
            return cache[key]
        from PIL import Image, ImageDraw, ImageFont
        font = getattr(self, "_lab_font", None)
        if font is None:
            try:
                font = ImageFont.truetype("segoeui.ttf", 13)
            except Exception:
                font = ImageFont.load_default()
            self._lab_font = font
        x0, y0, x1, y1 = font.getbbox(text)
        w, h = x1 - x0 + 10, y1 - y0 + 8
        im = Image.new("RGBA", (w, h), (14, 16, 20, 190))
        ImageDraw.Draw(im).text((5 - x0, 4 - y0), text, font=font, fill=tuple(int(c * 255) for c in col) + (255,))
        if len(cache) > 300:
            GL.glDeleteTextures([v[0] for v in cache.values()])
            cache.clear()
        t = int(GL.glGenTextures(1))
        GL.glBindTexture(GL.GL_TEXTURE_2D, t)
        GL.glPixelStorei(GL.GL_UNPACK_ALIGNMENT, 1)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER, GL.GL_NEAREST)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER, GL.GL_NEAREST)
        GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA, w, h, 0, GL.GL_RGBA, GL.GL_UNSIGNED_BYTE, im.tobytes())
        cache[key] = (t, w, h)
        return cache[key]

    def _labels_gl(self, items):
        from OpenGL import GL
        w = max(1, self.winfo_width())
        h = max(1, self.winfo_height())
        spots, used = [], []
        row = 8
        for p, text, col in items:
            tex, tw, th = self._label_tex(text, col)
            if isinstance(p, list):
                s = None
                for q in p:
                    t = self._project(q[0], q[1], q[2])
                    if t is not None and 4 < t[0] < w - tw - 10 and th + 4 < t[1] < h - 8:
                        far = abs(t[0] - w * 0.5) + abs(t[1] - h * 0.4)
                        if s is None or far < s[2]:
                            s = (t[0], t[1], far)
                if s is None:
                    s = (2, row + th)
                    row += th + 1
            else:
                s = self._project(p[0], p[1], p[2])
                if s is None or not (-200 < s[0] < w + 200 and -50 < s[1] < h + 50):
                    continue
            x, y = int(s[0]) + 6, int(s[1]) - th
            for _k in range(40):
                if not any(x < ux + uw and x + tw > ux and y < uy + uh and y + th > uy for ux, uy, uw, uh in used):
                    break
                y += th + 1
            used.append((x, y, tw, th))
            spots.append((tex, x, y, tw, th))
        if not spots:
            return
        GL.glDisable(GL.GL_DEPTH_TEST)
        GL.glDisable(GL.GL_CULL_FACE)
        GL.glMatrixMode(GL.GL_PROJECTION)
        GL.glPushMatrix()
        GL.glLoadIdentity()
        GL.glOrtho(0, w, h, 0, -1, 1)
        GL.glMatrixMode(GL.GL_MODELVIEW)
        GL.glPushMatrix()
        GL.glLoadIdentity()
        GL.glEnable(GL.GL_TEXTURE_2D)
        GL.glTexEnvi(GL.GL_TEXTURE_ENV, GL.GL_TEXTURE_ENV_MODE, GL.GL_MODULATE)
        GL.glColor4f(1.0, 1.0, 1.0, 1.0)
        for tex, x, y, tw, th in spots:
            GL.glBindTexture(GL.GL_TEXTURE_2D, tex)
            GL.glBegin(GL.GL_QUADS)
            for u, v in ((0, 0), (1, 0), (1, 1), (0, 1)):
                GL.glTexCoord2f(u, v)
                GL.glVertex2f(x + u * tw, y + v * th)
            GL.glEnd()
        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glPopMatrix()
        GL.glMatrixMode(GL.GL_PROJECTION)
        GL.glPopMatrix()
        GL.glMatrixMode(GL.GL_MODELVIEW)
