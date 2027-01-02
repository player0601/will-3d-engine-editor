import math

import numpy as np

from wr_domtype import held as _held

import wr_lgedit_core as core
import wr_partsim as PS
from wr_litview import LitView, gizmo_hits
from wr_domdraw import rim as _rim

G = {}
GL = None

SKIP, OPAQUE, BLEND = 0, 1, 2
NAMES = ("_emit_diffuse", "_emit_lightmap", "_emit_actor", "_alpha_masks", "_lm_masked_pass",
         "_objects_pass", "_domains_pass", "_snia_batch", "_light_batch", "_fog_batch",
         "_liquid_gl", "_emit_detail", "_camera_path_gl", "_particles_draw", "_near_emitters", "_ext_visible", "_gizmo_hits", "_lit_on", "_lit_begin", "_lit_pass", "_pick_near", "_pick_draw_object", "_depth_key")

_CROSS = np.array(((-1, 0, 0), (1, 0, 0), (0, -1, 0), (0, 1, 0), (0, 0, -1), (0, 0, 1)), dtype=np.float64)


def _ints(rows, width):
    try:
        a = np.array(rows, dtype=np.int64)
        if a.ndim == 2 and a.shape[1] >= width:
            return a[:, :width]
    except (TypeError, ValueError, OverflowError):
        pass
    out = np.full((len(rows), width), -1, dtype=np.int64)
    for i, r in enumerate(rows):
        if r is None or len(r) < width:
            continue
        for k in range(width):
            if r[k] is not None:
                out[i, k] = r[k]
    return out


def _tids(o, n, fallback, limit=None):
    out = np.full(n, fallback, dtype=np.int64)
    ft = o.face_tex_ids
    if ft:
        try:
            a = np.array(ft[:n], dtype=np.int64)
        except (TypeError, ValueError, OverflowError):
            a = np.array([-1 if t is None else int(t) for t in ft[:n]], dtype=np.int64)
        ok = a >= 0
        if limit is not None:
            ok &= a < limit
        out[:len(a)][ok] = a[ok]
    return out


def _groups(t):
    u, first = np.unique(t, return_index=True)
    if len(u) == 1:
        yield int(u[0]), None
        return
    for k in np.argsort(first):
        yield int(u[k]), np.flatnonzero(t == u[k])


class Geo(object):

    def __init__(self, o):
        self.o = o
        self.v = o.verts
        n = len(o.faces)
        self.nv = len(o.verts)
        self.V = np.array(o.verts, dtype=np.float32).reshape(-1, 3) if self.nv else np.zeros((1, 3), np.float32)
        self.F = np.array([f[:3] for f in o.faces], dtype=np.int64).reshape(-1, 3) if n else np.zeros((0, 3), np.int64)
        self.ok = (self.F < self.nv).all(axis=1)
        self.F = np.where(self.ok[:, None], self.F, 0)
        self._uv = None

    def pos(self, idx):
        return self.V[self.F[idx]].reshape(-1, 3)

    def normals(self, idx):
        p = self.V[self.F[idx]].astype(np.float64)
        n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
        l = np.sqrt((n * n).sum(axis=1))
        bad = l < 1e-9
        n = n / np.where(bad, 1.0, l)[:, None]
        n[bad] = (0.0, 0.0, 1.0)
        return np.repeat(n, 3, axis=0).astype(np.float32)

    def uvs(self, pts=None, rows=None):
        o = self.o
        if pts is None:
            if self._uv is None:
                p = o.uv_points or [(0, 0), (1, 0), (1, 1), (0, 1)]
                if o.face_uvs and len(o.face_uvs) == len(o.faces):
                    r = o.face_uvs
                elif o.faces and len(o.faces[0]) >= 6:
                    r = [f[3:6] if len(f) >= 6 else None for f in o.faces]
                else:
                    r = None
                self._uv = self._look(p, r)
            return self._uv
        return self._look(pts, rows)

    def _look(self, pts, rows):
        n = len(self.F)
        P = np.array([p[:2] for p in pts], dtype=np.float32).reshape(-1, 2) if pts else np.zeros((1, 2), np.float32)
        if rows is None:
            return P, None, np.zeros(n, dtype=bool)
        U = _ints(rows, 3)
        if len(U) < n:
            U = np.vstack([U, np.full((n - len(U), 3), -1, dtype=np.int64)])
        U = U[:n]
        ok = ((U >= 0) & (U < len(pts))).all(axis=1)
        return P, np.where(ok[:, None], U, 0), ok


def _tex_pts(look, idx):
    P, U, ok = look
    if U is None:
        return None
    t = P[U[idx]].reshape(-1, 2)
    k = ok[idx]
    if not k.all():
        t = t.copy()
        last = (0.0, 0.0)
        for i in range(len(k)):
            if k[i]:
                last = t[i * 3 + 2]
            else:
                t[i * 3:i * 3 + 3] = last
    return t


def _tris(p, t=None, n=None):
    if not len(p):
        return
    GL.glEnableClientState(GL.GL_VERTEX_ARRAY)
    p = np.ascontiguousarray(p, dtype=np.float32)
    GL.glVertexPointer(3, GL.GL_FLOAT, 0, p)
    if t is not None:
        t = np.ascontiguousarray(t, dtype=np.float32)
        GL.glEnableClientState(GL.GL_TEXTURE_COORD_ARRAY)
        GL.glTexCoordPointer(2, GL.GL_FLOAT, 0, t)
    if n is not None:
        n = np.ascontiguousarray(n, dtype=np.float32)
        GL.glEnableClientState(GL.GL_NORMAL_ARRAY)
        GL.glNormalPointer(GL.GL_FLOAT, 0, n)
    try:
        GL.glDrawArrays(GL.GL_TRIANGLES, 0, len(p))
    finally:
        GL.glDisableClientState(GL.GL_VERTEX_ARRAY)
        if t is not None:
            GL.glDisableClientState(GL.GL_TEXTURE_COORD_ARRAY)
        if n is not None:
            GL.glDisableClientState(GL.GL_NORMAL_ARRAY)


def _coloured(mode, v, c):
    if not len(v):
        return
    v = np.ascontiguousarray(v, dtype=np.float32)
    c = np.ascontiguousarray(c, dtype=np.float32)
    GL.glEnableClientState(GL.GL_VERTEX_ARRAY)
    GL.glEnableClientState(GL.GL_COLOR_ARRAY)
    GL.glVertexPointer(3, GL.GL_FLOAT, 0, v)
    GL.glColorPointer(c.shape[1], GL.GL_FLOAT, 0, c)
    GL.glDrawArrays(mode, 0, len(v))
    GL.glDisableClientState(GL.GL_COLOR_ARRAY)
    GL.glDisableClientState(GL.GL_VERTEX_ARRAY)


def seen(lo, hi, frustum):
    planes, eye = frustum
    out = np.ones(len(lo), dtype=bool)
    e = np.array(eye)
    for n, lim in planes:
        n = np.array(n)
        near = np.where(n > 0, lo, hi)
        out &= (near @ n - e @ n) <= lim
    return out


class World(object):

    def __init__(self):
        self.gen = None
        self.ents = []
        self.st = []
        self.alloc(0)

    def alloc(self, n):
        self.lo = np.zeros((n, 3))
        self.hi = np.zeros((n, 3))
        self.cen = np.zeros((n, 3))
        self.kind = np.zeros(n, dtype=np.uint8)
        self.code = np.zeros(n, dtype=np.uint32)
        self.lid = np.zeros(n, dtype=np.uint32)
        self.lml = np.zeros(n, dtype=np.uint32)
        self.page = np.full(n, -1, dtype=np.int64)
        self.alpha = np.ones(n)
        self.dom = np.zeros(n, dtype=bool)
        self.helper = np.zeros(n, dtype=bool)
        self.scroll = np.zeros(n, dtype=bool)
        self.empty = np.zeros(n, dtype=bool)
        self.high = np.zeros(n)

    COLS = ("lo", "hi", "cen", "kind", "code", "lid", "lml", "page", "alpha", "dom", "helper", "scroll", "empty", "high")

    def take(self, src):
        src = np.array(src, dtype=np.int64)
        good = src >= 0
        old = {k: getattr(self, k) for k in self.COLS}
        self.alloc(len(src))
        if good.any():
            for k in self.COLS:
                getattr(self, k)[good] = old[k][src[good]]


def _stamp(o):
    v, f, t = o.verts, o.faces, o.face_tex_ids
    return (o.name, o.tex_id, o.global_tex_id, o.fc, o.script, o.helper, o.lm_tex_name, len(v), len(f), v, f, t,
            v[0] if v else None, v[-1] if v else None, t[0] if t else None, t[-1] if t else None, len(t))


class FastDraw(LitView):

    def _geo(self, o):
        g = getattr(self, "_geo_last", None)
        if g is None or g.o is not o or g.v is not o.verts:
            g = self._geo_last = Geo(o)
        return g

    def _emit_diffuse(self, o, tex_on, selected, alpha=1.0):
        g = self._geo(o)
        base = o.global_tex_id if o.global_tex_id is not None and o.global_tex_id >= 0 else o.tex_id
        doc = self.app.doc
        self._emit_tris(g, _tids(o, len(g.F), -1 if base is None else base), tex_on, selected,
                        lambda t: doc.tex_name(t), (1.0, 1.0, 1.0), (0.72, 0.72, 0.84), alpha)

    def _emit_tris(self, g, tids, tex_on, selected, name, tint, plain, alpha, shift=(0.0, 0.0)):
        lit = bool(getattr(self.app, "light_preview", False))
        if not len(tids):
            return
        for t, idx in (_groups(tids) if tex_on else ((-1, None),)):
            gltex = self._gl_texture_for(name(t)) if tex_on and t >= 0 else 0
            if gltex and not selected:
                GL.glEnable(GL.GL_TEXTURE_2D)
                GL.glBindTexture(GL.GL_TEXTURE_2D, gltex)
                GL.glColor4f(tint[0], tint[1], tint[2], alpha)
            else:
                GL.glDisable(GL.GL_TEXTURE_2D)
                c = G["_hex_rgb"](G["THEME"]["accent"]) if selected else plain
                GL.glColor4f(c[0], c[1], c[2], alpha)
            idx = np.flatnonzero(g.ok) if idx is None else idx[g.ok[idx]]
            if len(idx):
                tx = _tex_pts(g.uvs(), idx) if gltex else None
                if tx is not None and (shift[0] or shift[1]):
                    tx = tx + np.array(shift, dtype=np.float32)
                _tris(g.pos(idx), tx, g.normals(idx) if lit else None)
            GL.glDisable(GL.GL_TEXTURE_2D)

    def _emit_actor(self, am, tex_on, selected, alpha=1.0, frame_offset=True, tint=False):
        doc = self.app.doc
        shift = self._frame_offset(am) if frame_offset else (0.0, 0.0)
        own = getattr(am, "tex_names", None)
        ntex = len(own) if own else len(doc.textures)
        want = tex_on and getattr(self.app, "show_lightmap", False)
        lm_ok = (want and not selected and getattr(am, "lm_tex_name", "") and am.lm_uv_points
                 and len(am.lm_face_uvs) == len(am.faces) and "&ln" not in am.shown_node.lower())
        self._geo_last = None
        if lm_ok and not getattr(self.app, "lightmap_multiply", False):
            self._emit_actor_lightmap(am, multiply=False)
            return
        tint = self._probe_tint(am) if tint is False else tint
        g = self._geo(am)
        base = am.global_tex_id
        if base is None or not 0 <= base < ntex:
            base = -1
        has_uv = bool(am.face_uvs) and len(am.face_uvs) == len(am.faces) and bool(am.uv_points)
        plain = (0.62, 0.48, 0.80)
        if tint and not selected:
            plain = tuple(plain[i] * tint[i] for i in range(3))
        tids = _tids(am, len(g.F), base, ntex)
        if has_uv:
            self._emit_tris(g, tids, tex_on, selected, (lambda t: own[t]) if own else doc.tex_name,
                            tint or (1.0, 1.0, 1.0), plain, alpha, shift)
        else:
            self._emit_tris(g, tids, False, selected, None, None, plain, alpha)
        if lm_ok:
            self._emit_actor_lightmap(am, multiply=True)

    def _emit_detail(self, o, alpha=1.0):
        f2 = o.face_tex2
        if not f2:
            return
        runs = {}
        for i in range(min(len(o.faces), len(f2))):
            p = f2[i]
            if p:
                runs.setdefault(p[0], []).append(i)
        if not runs:
            return
        g = self._geo(o)
        look = g.uvs()
        if look[1] is None:
            return
        good = g.ok & look[2]
        GL.glDisable(GL.GL_LIGHTING)
        GL.glDepthMask(GL.GL_FALSE)
        GL.glDepthFunc(GL.GL_LEQUAL)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_DST_COLOR, GL.GL_SRC_COLOR)
        GL.glEnable(GL.GL_TEXTURE_2D)
        for (_chan, tid, su, sv, blend), fis in runs.items():
            gltex = self._gl_texture_for(self.app.doc.tex_name(tid))
            if not gltex:
                continue
            idx = np.array(fis, dtype=np.int64)
            idx = idx[good[idx]]
            if not len(idx):
                continue
            GL.glBindTexture(GL.GL_TEXTURE_2D, gltex)
            c = 0.5 + max(0.0, min(1.0, float(blend) * 0.5)) * 0.5
            GL.glColor4f(c, c, c, alpha)
            _tris(g.pos(idx), look[0][look[1][idx]].reshape(-1, 2) * np.array((su, sv), dtype=np.float32))
        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glDisable(GL.GL_BLEND)
        GL.glDepthFunc(GL.GL_LESS)
        GL.glDepthMask(GL.GL_TRUE)
        GL.glEnable(GL.GL_LIGHTING)

    def _liquid_data(self, am):
        cache = self.__dict__.setdefault("_liquid_cache", {})
        vs, lv = am.verts, am.local_verts or am.verts
        key = (vs, lv, am.faces, am.uv_points, am.face_uvs, am.lm_uv_points, am.lm_face_uvs)
        got = cache.get(id(am))
        if got is not None and got["am"] is am and got["key"] == key:
            return got
        if len(cache) > 512:
            cache.clear()
        g = Geo(am)
        idx = np.flatnonzero(g.ok)
        V = np.array(vs, dtype=np.float64)[:, :3]
        fuv = am.face_uvs if am.face_uvs and len(am.face_uvs) == len(am.faces) else None
        look = g._look(am.uv_points or [], fuv or [f[:3] for f in am.faces])
        lm = None
        if am.lm_uv_points and len(am.lm_face_uvs or ()) == len(am.faces):
            q = g._look(am.lm_uv_points, am.lm_face_uvs)
            lm = idx[q[2][idx]], q
        span = V.max(axis=0) - V.min(axis=0)
        got = cache[id(am)] = dict(
            am=am, key=tuple(list(k) if k else k for k in key), V=V, L=np.array(lv, dtype=np.float64)[:, :3], tri=g.F[idx].reshape(-1),
            uv=np.array([p[:2] for p in am.uv_points], dtype=np.float64) if am.uv_points else None,
            uvi=look[1][idx].reshape(-1), lm=lm, F=g.F,
            radius=0.5 * math.sqrt(span[0] ** 2 + span[2] ** 2))
        return got

    def _liquid_gl(self, am, P, amode, alpha):
        import wr_liquid as LQ
        import wr_sfxpreview as SP
        if not am.verts or not am.faces:
            return
        t = float(getattr(self.app, "fx_time", 0.0))
        g = self._liquid_data(am)
        V, wm = g["V"], am.world_mat
        eye = self.cam.eye()
        far = math.dist(V[0], eye)
        wave_t = 0.0 if far > P["maxdistupdate"] + g["radius"] else t
        amp = P["maxamp"]
        if amp > 1e-4 and len(g["L"]) == len(V) and wm and len(wm) >= 16:
            L = g["L"]
            w = np.array(LQ.rim_weights(am, P["fixdistance"])) if P["isfixboundary"] else 1.0
            y = L[:, 1] + amp * w * (SP.noise3_many(P["freqxz"] * L[:, 0], P["freqtime"] * wave_t,
                                                    P["freqxz"] * L[:, 2]) + 1.0) * 0.5
            M = np.array(wm, dtype=np.float64).reshape(4, 4)
            V = L[:, :1] * M[0, :3] + y[:, None] * M[1, :3] + L[:, 2:3] * M[2, :3] + M[3, :3]
        pos = V[g["tri"]].astype(np.float32)

        def coords(su, sv, wobble):
            if g["uv"] is None:
                return None
            q = g["uv"]
            if wobble and P["maxampuv"] > 1e-4:
                f, ft, ua = P["freqxzuv"], P["freqtimeuv"] * t, P["maxampuv"]
                r = f * (q - np.floor(q))
                q = q + ua * 0.5 * (1.0 + np.stack((SP.noise3_many(r[:, 0], ft, r[:, 1]),
                                                    SP.noise3_many(r[:, 0] + 17.3, ft, r[:, 1] + 5.1)), axis=1))
            return (q + ((su * t) % 1.0, (sv * t) % 1.0))[g["uvi"]].astype(np.float32)

        doc, own = self.app.doc, getattr(am, "tex_names", None)
        gid = am.global_tex_id
        if gid is None and am.face_tex_ids:
            gid = am.face_tex_ids[0]
        own = ((own[gid] if own and gid is not None and 0 <= gid < len(own)
                else (doc.tex_name(gid) if gid is not None else "")) or "")
        base = LQ.seq_texture(P["tex_base"], P["texanimtimebase"], t) or own
        tex = self._gl_texture_for(base) or self._gl_texture_for(own)
        c = self._probe_tint(am) or (1.0, 1.0, 1.0)
        GL.glDisable(GL.GL_LIGHTING)
        GL.glDisable(GL.GL_CULL_FACE)
        if amode != "opaque":
            GL.glEnable(GL.GL_BLEND)
            GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        if tex:
            GL.glEnable(GL.GL_TEXTURE_2D)
            GL.glBindTexture(GL.GL_TEXTURE_2D, tex)
        GL.glColor4f(c[0], c[1], c[2], alpha)
        _tris(pos, coords(P["scrolluspeedbase"], P["scrollvspeedbase"], True))
        if g["lm"] and self._draws_lightmap(am) and getattr(self.app, "lightmap_multiply", False):
            lmt = self._gl_texture_for(getattr(am, "lm_tex_name", ""))
            if lmt:
                idx, q = g["lm"]
                GL.glEnable(GL.GL_BLEND)
                GL.glBlendFunc(GL.GL_DST_COLOR, GL.GL_ZERO)
                GL.glDepthFunc(GL.GL_LEQUAL)
                GL.glBindTexture(GL.GL_TEXTURE_2D, lmt)
                GL.glColor4f(1.0, 1.0, 1.0, 1.0)
                _tris(V[g["F"][idx].reshape(-1)], q[0][q[1][idx]].reshape(-1, 2))
                GL.glDepthFunc(GL.GL_LESS)
        det = LQ.seq_texture(P["tex_det"], P["texanimtimedet"], t)
        dtex = self._gl_texture_for(det) if det else 0
        if dtex:
            GL.glEnable(GL.GL_TEXTURE_2D)
            GL.glBindTexture(GL.GL_TEXTURE_2D, dtex)
            GL.glEnable(GL.GL_BLEND)
            GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE if P["isadditivedet"] else GL.GL_ONE_MINUS_SRC_ALPHA)
            mask = bool(GL.glGetBooleanv(GL.GL_DEPTH_WRITEMASK))
            GL.glDepthMask(GL.GL_FALSE)
            GL.glDepthFunc(GL.GL_LEQUAL)
            GL.glColor4f(1.0, 1.0, 1.0, alpha)
            _tris(pos, coords(P["scrolluspeeddet"], P["scrollvspeeddet"], False))
            GL.glDepthFunc(GL.GL_LESS)
            GL.glDepthMask(GL.GL_TRUE if mask else GL.GL_FALSE)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        GL.glColor4f(1.0, 1.0, 1.0, 1.0)
        self._gstate_reset()

    def _emit_lightmap(self, o, multiply):
        gltex = self._gl_texture_for(o.lm_tex_name)
        if not gltex:
            return
        g = self._geo(o)
        look = g.uvs(o.lm_uv_points, o.lm_face_uvs)
        mix = max(0.0, min(1.0, float(getattr(self.app, "lightmap_mix", 1.0))))
        GL.glDisable(GL.GL_LIGHTING)
        GL.glEnable(GL.GL_TEXTURE_2D)
        GL.glBindTexture(GL.GL_TEXTURE_2D, gltex)
        GL.glColor4f(1.0, 1.0, 1.0, 1.0)
        if multiply:
            GL.glDepthMask(GL.GL_FALSE)
            GL.glDepthFunc(GL.GL_LEQUAL)
            GL.glEnable(GL.GL_BLEND)
            if mix < 0.999:
                GL.glColor4f(mix, mix, mix, mix)
                GL.glBlendFuncSeparate(GL.GL_DST_COLOR, GL.GL_ONE_MINUS_SRC_ALPHA, GL.GL_ZERO, GL.GL_ONE)
            else:
                GL.glBlendFunc(GL.GL_DST_COLOR, GL.GL_ZERO)
        else:
            GL.glDisable(GL.GL_BLEND)
        good = g.ok & look[2]
        masks = self._alpha_masks(o)
        if masks:
            if not multiply:
                GL.glEnable(GL.GL_ALPHA_TEST)
                GL.glAlphaFunc(GL.GL_GREATER, 0.5)
            good = good.copy()
            for dtex, fis in masks:
                self._lm_masked_pass(o, gltex, dtex, fis, inspect=not multiply, look=look)
                good[fis] = False
            if not multiply:
                GL.glDisable(GL.GL_ALPHA_TEST)
        idx = np.flatnonzero(good)
        if len(idx):
            _tris(g.pos(idx), look[0][look[1][idx]].reshape(-1, 2))
        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glDepthMask(GL.GL_TRUE)
        GL.glDepthFunc(GL.GL_LESS)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)

    def _alpha_masks(self, o):
        doc = self.app.doc
        if not o.uv_points or len(o.face_uvs or ()) != len(o.faces) or not o.faces:
            return None
        own = getattr(o, "tex_names", None)
        n = len(own) if own else len(doc.textures)
        base = getattr(o, "global_tex_id", None)
        if base is None:
            base = getattr(o, "tex_id", None)
        out = []
        for t, idx in _groups(_tids(o, len(o.faces), -1 if base is None else base)):
            nm = (own[t] if own else doc.tex_name(t)) if 0 <= t < n else ""
            if not nm:
                continue
            gl = self._gl_texture_for(nm)
            cls = self._tex_alpha.get(nm.strip().lower(), ("opaque", 0.0))
            if gl and cls and cls[0] in ("blend", "cutout"):
                out.append((gl, np.arange(len(o.faces)) if idx is None else idx))
        return out or None

    def _lm_masked_pass(self, o, lmtex, dtex, fis, inspect=False, look=None):
        g = self._geo(o)
        if look is None:
            look = g.uvs(o.lm_uv_points, o.lm_face_uvs)
        duv = g.uvs()
        fis = np.asarray(fis)
        idx = fis[g.ok[fis] & look[2][fis] & duv[2][fis]]
        if not len(idx):
            return
        try:
            GL.glActiveTexture(GL.GL_TEXTURE1)
            GL.glEnable(GL.GL_TEXTURE_2D)
            GL.glBindTexture(GL.GL_TEXTURE_2D, dtex)
            E = GL.GL_TEXTURE_ENV
            GL.glTexEnvi(E, GL.GL_TEXTURE_ENV_MODE, GL.GL_COMBINE)
            GL.glTexEnvfv(E, GL.GL_TEXTURE_ENV_COLOR, (1.0, 1.0, 1.0, 1.0))
            GL.glTexEnvi(E, GL.GL_COMBINE_RGB, GL.GL_REPLACE if inspect else GL.GL_INTERPOLATE)
            GL.glTexEnvi(E, GL.GL_SOURCE0_RGB, GL.GL_PREVIOUS)
            GL.glTexEnvi(E, GL.GL_SOURCE1_RGB, GL.GL_CONSTANT)
            GL.glTexEnvi(E, GL.GL_SOURCE2_RGB, GL.GL_TEXTURE)
            GL.glTexEnvi(E, GL.GL_OPERAND2_RGB, GL.GL_SRC_ALPHA)
            GL.glTexEnvi(E, GL.GL_COMBINE_ALPHA, GL.GL_REPLACE)
            GL.glTexEnvi(E, GL.GL_SOURCE0_ALPHA, GL.GL_TEXTURE)
            GL.glActiveTexture(GL.GL_TEXTURE0)
            GL.glBindTexture(GL.GL_TEXTURE_2D, lmtex)
            t1 = np.ascontiguousarray(duv[0][duv[1][idx]].reshape(-1, 2), dtype=np.float32)
            GL.glClientActiveTexture(GL.GL_TEXTURE1)
            GL.glEnableClientState(GL.GL_TEXTURE_COORD_ARRAY)
            GL.glTexCoordPointer(2, GL.GL_FLOAT, 0, t1)
            GL.glClientActiveTexture(GL.GL_TEXTURE0)
            _tris(g.pos(idx), look[0][look[1][idx]].reshape(-1, 2))
        finally:
            GL.glClientActiveTexture(GL.GL_TEXTURE1)
            GL.glDisableClientState(GL.GL_TEXTURE_COORD_ARRAY)
            GL.glClientActiveTexture(GL.GL_TEXTURE0)
            GL.glActiveTexture(GL.GL_TEXTURE1)
            GL.glTexEnvi(GL.GL_TEXTURE_ENV, GL.GL_TEXTURE_ENV_MODE, GL.GL_MODULATE)
            GL.glDisable(GL.GL_TEXTURE_2D)
            GL.glActiveTexture(GL.GL_TEXTURE0)

    @_held
    def _world_sync(self, doc):
        w = getattr(self, "_world", None)
        if w is None:
            w = self._world = World()
        objs = doc.objects
        st = [_stamp(o) for o in objs]
        gen = (self._fs, self._amode_key())
        if gen != w.gen:
            w.gen = gen
            w.st = [None] * len(w.st)
            w.lid[:] = 0
        if len(st) != len(w.st):
            at = {}
            for i, e in enumerate(w.ents):
                at[id(e)] = i
            src = [at.get(id(o), -1) for o in objs]
            w.take(src)
            w.st = [w.st[i] if i >= 0 else None for i in src]
            w.ents = [None] * len(st)
        if st != w.st:
            for i, s in enumerate(st):
                if s != w.st[i]:
                    self._world_row(w, i, objs[i])
            w.st = st
        stale = getattr(self, "_world_stale", None)
        if len(w.ents) != len(objs) or any(a is not b for a, b in zip(w.ents, objs)) or stale:
            for i, o in enumerate(objs):
                if w.ents[i] is not o:
                    w.lid[i] = 0
                elif stale and id(o) in stale:
                    self._world_row(w, i, o)
            w.ents = list(objs)
            self._world_stale = set()
        return w

    def _world_row(self, w, i, o):
        w.lid[i] = 0
        try:
            import wr_domtype as _DT
            w.dom[i] = o.is_domain or _DT.is_area(getattr(getattr(self, "app", None), "doc", None), o)
        except Exception:
            w.dom[i] = o.is_domain
        w.helper[i] = bool(o.helper)
        w.empty[i] = not o.verts
        if not o.verts:
            w.kind[i] = OPAQUE
            return
        v = np.array(o.verts, dtype=np.float64).reshape(-1, 3)
        w.lo[i], w.hi[i], w.cen[i] = v.min(axis=0), v.max(axis=0), v.mean(axis=0)
        w.high[i] = G["_script_height"](o.script) if w.dom[i] or w.helper[i] else 0.0
        if w.dom[i]:
            w.kind[i] = SKIP
            return
        self._amode.pop(id(o), None)
        mode, alpha = self._obj_alpha_mode(o)
        w.alpha[i] = alpha
        w.kind[i] = BLEND if mode == "blend" else OPAQUE
        unlit, two = self._nf_flags(o.name)
        fs = self._fs
        w.code[i] = (1 if fs[1] and not unlit else 0) | (2 if fs[5] and not two else 0) | (4 if mode == "cutout" else 0)
        w.scroll[i] = "&at" in (o.name or "")

    def _state_list(self, code):
        c = getattr(self, "_state_lists", None)
        if c is None:
            c = self._state_lists = {}
        if code not in c:
            lid = GL.glGenLists(1)
            GL.glNewList(lid, GL.GL_COMPILE)
            (GL.glEnable if code & 1 else GL.glDisable)(GL.GL_LIGHTING)
            if code & 1:
                GL.glEnable(GL.GL_LIGHT0)
            (GL.glEnable if code & 2 else GL.glDisable)(GL.GL_CULL_FACE)
            (GL.glEnable if code & 4 else GL.glDisable)(GL.GL_BLEND)
            (GL.glEnable if code & 4 else GL.glDisable)(GL.GL_ALPHA_TEST)
            if code & 4:
                GL.glAlphaFunc(GL.GL_GREATER, 0.5)
            GL.glEndList()
            c[code] = lid
        return c[code]

    def _run_gl(self, w, objs, rows):
        if not len(rows):
            return
        lid = w.lid[rows]
        for i in rows[lid == 0]:
            o = objs[i]
            mode = "cutout" if w.code[i] & 4 else "opaque"
            w.lid[i] = self._obj_list(o, mode, float(w.alpha[i]))
            if self._split():
                self._lm_list(w, i, o)
            self._geo_last = None
        lid = w.lid[rows]
        code = w.code[rows]
        at = np.flatnonzero(np.concatenate(([True], code[1:] != code[:-1])))
        sl = np.array([self._state_list(int(code[k])) for k in at], dtype=np.uint32)
        ids = np.insert(lid, at, sl).astype(np.uint32)
        GL.glCallLists(len(ids), GL.GL_UNSIGNED_INT, ids)
        c = int(code[-1])
        self._gs = dict(lighting=bool(c & 1), cull=bool(c & 2), blend=bool(c & 4), alpha_test=bool(c & 4))
        self._gstate(lighting=False)

    def _split(self):
        fs = self._fs
        return bool(fs[0] and fs[3] and fs[4])

    def _lm_list(self, w, i, o):
        w.page[i] = -1
        w.lml[i] = 0
        if not self._lm_usable(o):
            return
        tex = self._gl_texture_for(o.lm_tex_name)
        if not tex:
            return
        mix = float(getattr(self.app, "lightmap_mix", 1.0))
        key = (self._fs[7], mix, o.lm_tex_name, self._geo_stamp(o))
        got = self._lmlist.get(id(o))
        if not (got and got[1] == key and got[-1] is o):
            if got:
                GL.glDeleteLists(got[0], 1)
            masks = bool(self._alpha_masks(o))
            lid = GL.glGenLists(1)
            GL.glNewList(lid, GL.GL_COMPILE)
            if masks:
                self._emit_lightmap(o, multiply=True)
            else:
                g = self._geo(o)
                P, U, ok = g.uvs(o.lm_uv_points, o.lm_face_uvs)
                idx = np.flatnonzero(g.ok & ok)
                if len(idx):
                    _tris(g.pos(idx), P[U[idx]].reshape(-1, 2))
            GL.glEndList()
            got = self._lmlist[id(o)] = (lid, key, masks, o)
        w.lml[i] = got[0]
        w.page[i] = 0 if got[2] else tex

    def _lightmaps_gl(self, w, rows):
        rows = rows[w.lml[rows] > 0]
        if not len(rows):
            return
        plain = rows[w.page[rows] > 0]
        self._gstate(lighting=False, alpha_test=False)
        if len(plain):
            plain = plain[np.argsort(w.page[plain], kind="stable")]
            page = w.page[plain]
            mix = max(0.0, min(1.0, float(getattr(self.app, "lightmap_mix", 1.0))))
            GL.glEnable(GL.GL_TEXTURE_2D)
            GL.glDepthMask(GL.GL_FALSE)
            GL.glDepthFunc(GL.GL_LEQUAL)
            GL.glEnable(GL.GL_BLEND)
            if mix < 0.999:
                GL.glColor4f(mix, mix, mix, mix)
                GL.glBlendFuncSeparate(GL.GL_DST_COLOR, GL.GL_ONE_MINUS_SRC_ALPHA, GL.GL_ZERO, GL.GL_ONE)
            else:
                GL.glColor4f(1.0, 1.0, 1.0, 1.0)
                GL.glBlendFunc(GL.GL_DST_COLOR, GL.GL_ZERO)
            cull = (w.code[plain] & 2) > 0
            for p in np.unique(page):
                GL.glBindTexture(GL.GL_TEXTURE_2D, int(p))
                for c in (True, False):
                    ids = w.lml[plain[(page == p) & (cull == c)]]
                    if len(ids):
                        (GL.glEnable if c else GL.glDisable)(GL.GL_CULL_FACE)
                        GL.glCallLists(len(ids), GL.GL_UNSIGNED_INT, ids)
            GL.glDisable(GL.GL_TEXTURE_2D)
            GL.glDepthMask(GL.GL_TRUE)
            GL.glDepthFunc(GL.GL_LESS)
            GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        masked = rows[w.page[rows] == 0]
        for c in (True, False):
            ids = w.lml[masked[((w.code[masked] & 2) > 0) == c]]
            if len(ids):
                (GL.glEnable if c else GL.glDisable)(GL.GL_CULL_FACE)
                GL.glCallLists(len(ids), GL.GL_UNSIGNED_INT, ids)
        GL.glDisable(GL.GL_BLEND)
        self._gstate_reset()

    def _obj_list(self, o, mode, alpha):
        fs = self._fs
        split = self._split()
        key = (fs[:3] + fs[5:] if split or not fs[3] else fs, "part", mode, round(alpha, 3), self._geo_stamp(o))
        got = self._dlist.get(id(o))
        if got and got[1] == key and got[-1] is o:
            return got[0]
        if got:
            GL.glDeleteLists(got[0], 1)
        for t in set(o.face_tex_ids or ()) | {o.tex_id, o.global_tex_id}:
            if self._fs[0] and isinstance(t, int) and t >= 0:
                self._gl_texture_for(self.app.doc.tex_name(t))
        if self._fs[0] and self._fs[6]:
            for p in set(p[0][1] for p in (o.face_tex2 or ()) if p):
                self._gl_texture_for(self.app.doc.tex_name(p))
        if self._fs[0] and self._fs[3] and o.lm_tex_name:
            self._gl_texture_for(o.lm_tex_name)
        lid = GL.glGenLists(1)
        GL.glNewList(lid, GL.GL_COMPILE)
        if split:
            self._emit_diffuse(o, True, False, alpha=alpha)
            if fs[6] and o.face_tex2:
                self._emit_detail(o, alpha=alpha)
        else:
            self._emit_mesh(o, fs[0], False, alpha=alpha)
        GL.glEndList()
        self._dlist[id(o)] = (lid, key, o)
        return lid

    def _objects_pass(self, doc, selset, eye, helpers_as_solid, blended, solo):
        w = self._world_sync(doc)
        if not len(w.ents):
            w.vis = np.zeros(0, dtype=bool)
            return
        m = self.CULL_MARGIN
        if self.frustum_cull and self._frustum is not None:
            hi = w.hi + m
            hi[:, 1] += w.high
            w.vis = seen(w.lo - m, hi, self._frustum) | w.empty
        else:
            w.vis = np.ones(len(w.ents), dtype=bool)
        self._vis_off = frozenset()
        if getattr(self.app, "hidden_count", 0):
            w.vis &= np.fromiter((not getattr(o, "hidden", False) for o in doc.objects), dtype=bool, count=len(w.vis))
        if getattr(self.app, "vis_preview", False):
            got = self.app.vis_drawn(eye)
            if got is not None and len(got[0]) == len(w.vis):
                w.vis &= got[0] | w.dom | w.helper
                self._vis_off = got[1]
        if solo:
            return
        want = ~w.dom
        if not helpers_as_solid:
            want &= ~w.helper
        self._culled += int((want & ~w.vis).sum())
        want &= w.vis
        objs = doc.objects
        e = np.array(eye)
        for i in np.flatnonzero(want & (w.kind == BLEND)):
            d = w.cen[i] - e
            blended.append((float(d @ d), objs[i], float(w.alpha[i])))
        rows = np.flatnonzero(want & (w.kind == OPAQUE))
        own = np.zeros(len(objs), dtype=bool)
        if selset:
            own |= np.fromiter((id(o) in selset for o in objs), dtype=bool, count=len(objs))
        if getattr(self.app, "fx_animate", False):
            own |= w.scroll
        stops = np.flatnonzero(own[rows])
        a = 0
        for s in stops:
            self._run_gl(w, objs, rows[a:s])
            i = rows[s]
            self._mesh_gl(objs[i], selected=(id(objs[i]) in selset), amode="cutout" if w.code[i] & 4 else "opaque",
                          alpha=float(w.alpha[i]))
            w.lid[i] = 0
            a = s + 1
        self._run_gl(w, objs, rows[a:])
        self._geo_last = None
        if self._split():
            self._lightmaps_gl(w, rows[~own[rows]])

    def _depth_key(self, o, eye):
        vs = o.verts
        if not vs:
            return 0.0
        c = getattr(self, "_cen_cache", None)
        if c is None or len(c) > 20000:
            c = self._cen_cache = {}
        got = c.get(id(o))
        if got is None or got[0] is not vs or got[1] != vs[0] or got[2] != vs[-1]:
            m = np.array(vs, dtype=np.float64).mean(axis=0)
            got = c[id(o)] = (vs, vs[0], vs[-1], (float(m[0]), float(m[1]), float(m[2])))
        m = got[3]
        dx, dy, dz = m[0] - eye[0], m[1] - eye[1], m[2] - eye[2]
        return dx * dx + dy * dy + dz * dz

    def _domains_pass(self, doc, selset, eye, with_helpers):
        w = self._world
        pick = w.dom | w.helper if with_helpers else w.dom
        rows = np.flatnonzero(pick & w.vis & ~w.empty)
        if not len(rows):
            return
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        GL.glDisable(GL.GL_CULL_FACE)
        GL.glDepthMask(GL.GL_FALSE)
        d = w.cen[rows] - np.array(eye)
        rows = rows[np.argsort(-(d * d).sum(axis=1), kind="stable")]
        objs = doc.objects
        doms = [objs[i] for i in rows]
        app = self.app
        if (getattr(app, "domain_solo", False) or getattr(app, "domain_kinds_hidden", None)
                or getattr(app, "domain_slice", None)):
            doms = self._domain_filter(doms)
        edges = bool(getattr(app, "domain_edges_only", False))
        theme = G["THEME"]
        look = (edges, theme["domain"], theme["bg_canvas"])
        cache = getattr(self, "_dom_cache", None)
        if cache is None or len(cache) > 8000:
            cache = self._dom_cache = {}
        q, l, slow = [], [], []
        for o in doms:
            if id(o) in selset or (o.helper and not o.is_domain):
                slow.append(o)
                continue
            v = o.verts
            key = (v, v[0], v[-1], o.script, o.name, self._domain_flash(o), look)
            got = cache.get(id(o))
            if got is None or got[0] != key:
                got = cache[id(o)] = (key, self._domain_arrays(o, key[5], edges))
            if got[1] is not None:
                q.append(got[1][0])
                l.append(got[1][1])
        if q:
            if not edges:
                a = np.concatenate(q)
                _coloured(GL.GL_QUADS, a[:, :3], a[:, 3:])
            a = np.concatenate(l)
            _coloured(GL.GL_LINES, a[:, :3], a[:, 3:])
        for o in slow:
            self._domain_gl(o, selected=(id(o) in selset))
        GL.glDepthMask(GL.GL_TRUE)
        GL.glDisable(GL.GL_BLEND)
        self._gstate_reset()

    def _domain_arrays(self, o, flash, edges):
        rim = _rim(o)
        if not rim:
            return None
        at = [(v[0], v[2]) for v in o.verts]
        rim = [(at[a], at[b]) for a, b in rim]
        y0 = min(v[1] for v in o.verts)
        y1 = y0 + G["_script_height"](o.script)
        r, g, b = G["_domain_colour"](o, flash)[:3]
        q, l = [], []
        for (ax, az), (bx, bz) in rim:
            q += [(ax, y0, az), (bx, y0, bz), (bx, y1, bz), (ax, y1, az)]
        for f in o.faces or ():
            q += [(at[i][0], y1, at[i][1]) for i in (f[0], f[1], f[2], f[2])]
        for y in (y0, y1):
            for (ax, az), (bx, bz) in rim:
                l += [(ax, y, az), (bx, y, bz)]
        q = np.array([p + (r, g, b, 0.0 if edges else 0.22) for p in q], dtype=np.float32)
        l = np.array([p + (r, g, b, 0.95) for p in l], dtype=np.float32)
        return q, l

    def _snia_batch(self, snias, selset):
        eye, fwd, k = self._gizmo_scale()
        fs, fc, lw = self._gizmo_style(False)
        facing = bool(getattr(self.app, "show_snia_facing", True))
        key = ([(s.pos, s.rot, s.scale, s.name) for s in snias], fc, facing, G["THEME"]["snia"])
        c = getattr(self, "_snia_np", None)
        if c is None or c[0] != key:
            c = self._snia_np = (key, self._snia_arrays(snias, fc, facing))
        if c[1] is None:
            return
        P, Fw, R, has_r, A, ring, ring_of, col = c[1]
        depth = (P - np.array(eye)) @ np.array(fwd)
        on = depth > 1e-4
        if selset:
            on &= ~np.fromiter((id(s) in selset for s in snias), dtype=bool, count=len(snias))
        L = (np.maximum(1e-4, depth * k) * fs)[on][:, None]
        p = P[on]
        if not len(p):
            return
        vs = [(p[:, None, :] + L[:, :, None] * _CROSS[None]).reshape(-1, 3)]
        cs = [np.broadcast_to(col, (len(p) * 6, 3))]
        if len(ring):
            m = on[ring_of]
            r = ring[m].reshape(-1, 3)
            vs.append(r)
            cs.append(np.broadcast_to(col, (len(r), 3)))
        if facing:
            f, ac = Fw[on], A[on]
            h = p + f * L * 2.1
            vs.append(np.stack((p, h), axis=1).reshape(-1, 3))
            cs.append(np.repeat(ac, 2, axis=0))
            q = has_r[on]
            h, f, r, l = h[q], f[q], R[on][q], L[q]
            b = h - f * l * 0.8
            vs.append(np.stack((h, b + r * l * 0.45, h, b - r * l * 0.45), axis=1).reshape(-1, 3))
            cs.append(np.repeat(ac[q], 4, axis=0))
        GL.glLineWidth(lw)
        _coloured(GL.GL_LINES, np.concatenate(vs), np.concatenate(cs))
        GL.glLineWidth(1.0)
        GL.glPointSize(3.5)
        _coloured(GL.GL_POINTS, p, np.broadcast_to(col, (len(p), 3)))
        GL.glPointSize(1.0)

    def _snia_arrays(self, snias, fc, facing):
        if not snias:
            return None
        base = G["_hex_rgb"](G["THEME"]["snia"])
        col = np.array([b * fc for b in base])
        arrow = (col[0] * 0.85, col[1] * 0.85, col[2] * 0.55)
        P = np.array([s.pos for s in snias], dtype=np.float64)
        Fw = np.array([core.snia_forward(s) for s in snias], dtype=np.float64)
        R = np.stack((-Fw[:, 2], np.zeros(len(P)), Fw[:, 0]), axis=1)
        n = np.sqrt((R * R).sum(axis=1))
        has = n > 1e-6
        R = R / np.where(has, n, 1.0)[:, None]
        A = np.array([(0.45, 1.0, 0.55) if (s.name or "").lower().startswith("start_pos") else arrow for s in snias])
        ring, of = [], []
        a = np.arange(25) * (2.0 * math.pi / 24.0)
        for i, s in enumerate(snias):
            sc = float(getattr(s, "scale", 1.0) or 1.0)
            if abs(sc - 1.0) <= 1e-3:
                continue
            rad = max(0.05, sc)
            pts = np.stack((P[i, 0] + np.cos(a) * rad, np.full(25, P[i, 1]), P[i, 2] + np.sin(a) * rad), axis=1)
            ring.append(np.stack((pts[:-1], pts[1:]), axis=1).reshape(-1, 3))
            of.append(i)
        return (P, Fw, R, has, A, np.array(ring).reshape(-1, 48, 3), np.array(of, dtype=np.int64), col)

    def _light_batch(self, lights, selset):
        if not lights:
            return
        eye, fwd, k = self._gizmo_scale()
        fs, fc, lw = self._gizmo_style(False)
        dirs = [(1, 0, 0), (0, 1, 0), (0, 0, 1)]
        if not getattr(self.app, "gizmo_dim", True):
            dirs += [(0.7, 0.7, 0), (0.7, -0.7, 0), (0, 0.7, 0.7), (0, 0.7, -0.7)]
        D = np.array([(tuple(-c for c in d), d) for d in dirs], dtype=np.float64).reshape(-1, 3)
        P = np.array([l.pos for l in lights], dtype=np.float64)
        C = np.array([l.rgb[:3] for l in lights], dtype=np.float64)
        C = np.where(C > 1, C / 255.0, C)
        C = np.maximum(C, (0.4, 0.4, 0.2)) * fc
        depth = (P - np.array(eye)) @ np.array(fwd)
        on = depth > 1e-4
        if selset:
            on &= ~np.fromiter((id(s) in selset for s in lights), dtype=bool, count=len(lights))
        if not on.any():
            return
        L = (np.maximum(1e-4, depth * k) * fs)[on]
        v = (P[on][:, None, :] + L[:, None, None] * D[None]).reshape(-1, 3)
        GL.glLineWidth(lw)
        _coloured(GL.GL_LINES, v, np.repeat(C[on], len(D), axis=0))
        GL.glLineWidth(1.0)

    def _fog_batch(self, vols):
        key = [(v["mesh"].verts[0] if v["mesh"].verts else None, v["mesh"].verts[-1] if v["mesh"].verts else None,
                len(v["mesh"].faces), v["rgb"], v.get("alpha", 1.0), v["top_y"], v["floor_y"]) for v in vols]
        c = getattr(self, "_fog_np", None)
        if c is None or c[0] != key:
            q, qc, l, lc = [], [], [], []
            for vol in vols:
                am = vol["mesh"]
                if not am.verts or not am.faces:
                    continue
                r, g, b = vol["rgb"]
                a = float(vol.get("alpha", 1.0))
                y1, y0 = vol["top_y"], vol["floor_y"]
                top, bot, edge = (r, g, b, 0.30 * a), (r, g, b, 0.10 * a), (r, g, b, 0.85)
                for f in am.faces:
                    try:
                        p = [am.verts[f[i]] for i in (0, 1, 2, 2)]
                    except (IndexError, TypeError):
                        continue
                    for y, col in ((y1, top), (y0, bot)):
                        q += [(v[0], y, v[2]) for v in p]
                        qc += [col] * 4
                for (px, pz), (nx, nz) in self._boundary_edges(am):
                    q += [(px, y0, pz), (nx, y0, nz), (nx, y1, nz), (px, y1, pz)]
                    qc += [bot, bot, top, top]
                    l += [(px, y1, pz), (nx, y1, nz)]
                    lc += [edge, edge]
            c = self._fog_np = (key, [np.array(x, dtype=np.float32) for x in (q, qc, l, lc)])
        q, qc, l, lc = c[1]
        _coloured(GL.GL_QUADS, q, qc)
        _coloured(GL.GL_LINES, l, lc)

    def _camera_path_gl(self):
        try:
            path = self.app._camera_path()
        except Exception:
            path = None
        if not path or not path.eye:
            return
        col = G["THEME"].get("camera", "#66e0ff")
        c = getattr(self, "_campath_np", None)
        if c is None or c[0] != col or c[1] != path.eye or c[2] != path.target:
            r, g, b = G["_hex_rgb"](col)
            E = np.array([v for _f, v in path.eye], dtype=np.float32).reshape(-1, 3)
            T = np.array([v for _f, v in path.target], dtype=np.float32).reshape(-1, 3)
            n = min(len(E), len(T))
            rows = np.arange(0, n, max(1, n // 16))
            parts = [(np.stack((E[:-1], E[1:]), axis=1).reshape(-1, 3), (r, g, b, 0.95)),
                     (np.stack((T[:-1], T[1:]), axis=1).reshape(-1, 3), (r * 0.5, g * 0.5, b * 0.5, 0.75)),
                     (np.stack((E[rows], T[rows]), axis=1).reshape(-1, 3), (r * 0.8, g * 0.8, b * 0.8, 0.45))]
            v = np.concatenate([p for p, _c in parts])
            vc = np.concatenate([np.broadcast_to(np.array(k, dtype=np.float32), (len(p), 4)) for p, k in parts])
            pc = np.broadcast_to(np.array((r, g, b, 0.95), dtype=np.float32), (len(E), 4))
            c = self._campath_np = (col, list(path.eye), list(path.target), v, vc, E, pc)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        GL.glLineWidth(1.6)
        _coloured(GL.GL_LINES, c[3], c[4])
        GL.glPointSize(4.0)
        _coloured(GL.GL_POINTS, c[5], c[6])
        GL.glDisable(GL.GL_BLEND)
        GL.glPointSize(1.0)
        GL.glLineWidth(1.0)

    def _particles_draw(self, SP, e, t, budget, R, U, tint):
        cache = getattr(self, "_pfx_np", None)
        if cache is None or len(cache) > 2000:
            cache = self._pfx_np = {}
        got = cache.get(id(e))
        if got is None or got[0] is not e or got[1] != t or got[2] != budget:
            dsp = getattr(e, "draw_spec", None) or e.spec
            tab = PS.table(e, t, budget)
            got = cache[id(e)] = (e, t, budget, self._particle_prep(tab, dsp, e.cs) if tab else None)
        d = got[3]
        if d is None:
            return 0
        if R is None:
            return d["n"]
        R, U = np.array(R, dtype=np.float64), np.array(U, dtype=np.float64)
        if d["V"] is None:
            v = (R[None, None] * d["cu"] + U[None, None] * d["cv"])
        else:
            su, sv = d["V"] @ R, d["V"] @ U
            l = np.sqrt(su * su + sv * sv)
            ok = l > 1e-6
            l = np.where(ok, l, 1.0)
            su, sv = np.where(ok, su / l, 0.0)[:, None], np.where(ok, sv / l, 1.0)[:, None]
            v = (sv * R - su * U)[:, None] * d["cu"] + (su * R + sv * U)[:, None] * d["cv"]
        if d["M"] is not None:
            v = v @ d["M"].T
        v = v + d["P"]
        col = d["col"]
        if tint is not None:
            col = col.copy()
            col[:, :3] = tint[:3]
        GL.glEnableClientState(GL.GL_TEXTURE_COORD_ARRAY)
        GL.glTexCoordPointer(2, GL.GL_FLOAT, 0, d["uv"])
        _coloured(GL.GL_QUADS, v.reshape(-1, 3), col)
        GL.glDisableClientState(GL.GL_TEXTURE_COORD_ARRAY)
        return d["n"]

    def _near_emitters(self, ems, eye, reach):
        pos = [e.pos for e in ems]
        tris = [e.tris for e in ems]
        got = getattr(self, "_em_box", None)
        if got is None or got[0] != ems or got[1] != pos or len(got[2]) != len(tris) or any(
                a is not b for a, b in zip(got[2], tris)):
            box = [PS.bounds(e) for e in ems]
            got = self._em_box = (list(ems), pos, tris, np.array([b[0] for b in box]), np.array([b[1] for b in box]),
                                  np.array([e.anchor() for e in ems], dtype=np.float64))
        d = np.zeros(len(ems))
        on = np.ones(len(ems), dtype=bool)
        if eye is not None:
            d = np.sqrt(((got[5] - np.array(eye)) ** 2).sum(axis=1))
            on = d <= reach
        if self.frustum_cull and self._frustum is not None:
            on &= seen(got[3], got[4], self._frustum)
        rows = np.flatnonzero(on)
        rows = rows[np.argsort(d[rows], kind="stable")]
        return [(float(d[i]), ems[i]) for i in rows]

    _geo_class = Geo

    def _seen_boxes(self, lo, hi, frustum):
        return seen(lo, hi, frustum)

    def _gizmo_hits(self, items, sx, sy):
        return gizmo_hits(self, items, sx, sy, self.GIZMO_PICK_PX + 2)

    def _ext_visible(self, got):
        vs = [am.verts for am in got]
        c = getattr(self, "_ext_box", None)
        if c is None or c[0] is not got or len(c[1]) != len(vs) or any(a is not b for a, b in zip(c[1], vs)):
            lo, hi = np.full((len(got), 3), -1e9), np.full((len(got), 3), 1e9)
            for i, am in enumerate(got):
                a, b = self._bbox_cached(am)
                if a is None:
                    continue
                bb = getattr(am, "billboard", None)
                if bb:
                    a, b = np.array(a), np.array(b)
                    m, h = (a + b) * 0.5, (b - a) * 0.5
                    flat = bb == G["RT_BB_Y_ONLY"]
                    r = math.sqrt(h[0] * h[0] + h[2] * h[2] + (0.0 if flat else h[1] * h[1]))
                    h = np.array((r, h[1] if flat else r, r))
                    a, b = m - h, m + h
                lo[i], hi[i] = a, b
            has = np.fromiter((bool(am.faces) for am in got), dtype=bool, count=len(got))
            c = self._ext_box = (got, vs, lo - self.CULL_MARGIN, hi + self.CULL_MARGIN, has)
        on = c[4]
        if self.frustum_cull and self._frustum is not None:
            on = on & seen(c[2], c[3], self._frustum)
        self._culled += int((c[4] & ~on).sum())
        return [got[i] for i in np.flatnonzero(on)]

    def _particle_prep(self, tab, dsp, cs):
        a, vel = tab
        n = len(a)
        cu = np.array((-1, 1, 1, -1), dtype=np.float64)
        cv = np.array((-1, -1, 1, 1), dtype=np.float64)
        ang = np.radians(a[:, 5])[:, None]
        ca, sa = np.cos(ang), np.sin(ang)
        du = np.array((-0.5, 0.5, 0.5, -0.5))[None]
        dv = np.array((0.5, 0.5, -0.5, -0.5))[None]
        uu = (du * ca - dv * sa) / a[:, 6:7] + 0.5
        vv = (du * sa + dv * ca) / a[:, 7:8] + 0.5
        if dsp.flip:
            cols, rows = dsp.flip[0], dsp.flip[1]
            fr = a[:, 12:13]
            uu = (fr % cols) / float(cols) + uu / cols
            vv = (fr // cols) / float(rows) + vv / rows
        M = None
        if dsp.squash is not None:
            C = np.array(cs or np.eye(3), dtype=np.float64)
            M = C.T @ np.diag(np.array(dsp.squash, dtype=np.float64)) @ C
        return dict(n=n, P=a[:, None, :3], cu=(cu[None] * a[:, 3:4])[:, :, None], cv=(cv[None] * a[:, 4:5])[:, :, None],
                    V=vel if dsp.streak else None, M=M,
                    uv=np.ascontiguousarray(np.stack([uu, vv], axis=-1).reshape(-1, 2), dtype=np.float32),
                    col=np.repeat(a[:, 8:12], 4, axis=0).astype(np.float32))

    def _pick_draw_object(self, o):
        if o.is_domain:
            return self._slow["_pick_draw_object"](self, o)
        if o.faces and o.verts:
            g = Geo(o)
            _tris(g.pos(np.flatnonzero(g.ok)))

    def _pick_near(self, items, sx, sy):
        w, h = max(1, self.winfo_width()), max(1, self.winfo_height())
        ex, ey, ez = self.cam.eye()
        fx, fy, fz = self.cam.focus
        fwd = G["_norm"]((fx - ex, fy - ey, fz - ez))
        right = G["_norm"](G["_cross"](fwd, (0.0, 1.0, 0.0)))
        up = G["_cross"](right, fwd)
        t = math.tan(math.radians(self.cam.fov) * 0.5)
        T = t * w / float(h)
        planes = []
        for ax, half, at, size in ((right, T, sx, w), (up, t, h - 1 - sy, h)):
            a = (2.0 * (at - 2) / size - 1.0) * half
            b = (2.0 * (at + 3) / size - 1.0) * half
            planes.append((tuple(fwd[i] * a - ax[i] for i in range(3)), 0.0))
            planes.append((tuple(ax[i] - fwd[i] * b for i in range(3)), 0.0))
        lo, hi, rows = [], [], []
        for i, o in enumerate(items):
            vs = (self._billboard_verts(o) or o.verts) if isinstance(o, core.EdActorMesh) else o.verts
            if not vs:
                continue
            if vs is o.verts:
                a, b = self._bbox_cached(o)
            else:
                a = tuple(min(v[k] for v in vs) for k in range(3))
                b = tuple(max(v[k] for v in vs) for k in range(3))
            if isinstance(o, core.EdObject) and o.is_domain:
                b = (b[0], max(b[1], a[1] + G["_script_height"](o.script)), b[2])
            lo.append(a)
            hi.append(b)
            rows.append(i)
        if not rows:
            return []
        on = seen(np.array(lo) - 0.05, np.array(hi) + 0.05, (planes, (ex, ey, ez)))
        return [items[rows[k]] for k in np.flatnonzero(on)]


def same_geometry(o):
    return (id(o.verts), id(o.faces), id(o.face_uvs), id(o.face_tex_ids), id(o.uv_points), id(o.lm_face_uvs),
            id(o.lm_uv_points), id(getattr(o, "face_tex2", None)), getattr(o, "name", None),
            getattr(o, "shown_node", None), getattr(o, "tex_id", None), o.global_tex_id, o.lm_tex_name)


def install(view, env, gl):
    global GL
    G.clear()
    G.update({k: env[k] for k in ("RT_BB_Y_ONLY", "_hex_rgb", "_norm", "_cross", "_script_height", "_domain_colour", "THEME")})
    GL = gl
    view._slow = {k: view.__dict__.get(k) for k in NAMES}
    for k, v in list(LitView.__dict__.items()) + list(FastDraw.__dict__.items()):
        if not k.startswith("__"):
            setattr(view, k, v)


def uninstall(view):
    for k, v in view._slow.items():
        if v is not None:
            setattr(view, k, v)
