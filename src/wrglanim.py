
import numpy as np

try:
    from OpenGL import GL
except Exception:
    GL = None


class GLAnimRenderer:

    GREY = (0.72, 0.72, 0.84)

    def __init__(self, anim, objects):
        if GL is None:
            raise RuntimeError("PyOpenGL is required for the fast anim path")
        if anim is None or not getattr(anim, "has_animation", False):
            raise RuntimeError("no animation attached")
        if not hasattr(anim, "pose_objects_np"):
            raise RuntimeError("wranim too old - pose_objects_np missing "
                               "(need wranim v3.0+)")

        self.anim = anim
        self.ready = False
        self._P = None
        self._N = None

        objs = []
        for o in objects or []:
            if not o.get("verts") or not o.get("faces"):
                continue
            if o.get("item_bob") or o.get("frame_anim"):
                raise RuntimeError("object %r uses SNIA-class per-frame "
                                   "effects" % o.get("name", "?"))
            objs.append(o)
        if not objs:
            raise RuntimeError("no drawable objects")
        self._objects = objs

        spans = []
        total = 0
        for o in objs:
            n = len(o["verts"])
            spans.append((total, n))
            total += n
        self._spans = spans
        self._V = np.empty((total, 3), dtype=np.float32)
        self._last_arr = [None] * len(objs)
        self.vert_count = total

        batches = {}
        for oi, o in enumerate(objs):
            base = spans[oi][0]
            verts = o["verts"]
            nv = len(verts)
            faces = o["faces"]
            fuv = o.get("face_uvs") or []
            uvp = o.get("uv_points") or []
            nuv = len(uvp)
            gid = o.get("global_tex_id")
            nfu = len(fuv)
            for fi, f in enumerate(faces):
                i0, i1, i2 = f[0], f[1], f[2]
                if i0 >= nv or i1 >= nv or i2 >= nv:
                    continue
                tid = (f[3] if len(f) > 3 and f[3] is not None and f[3] >= 0
                       else gid)
                uv = fuv[fi] if fi < nfu else None
                has_uv = (uv is not None and len(uv) == 3
                          and uv[0] is not None and uv[0] >= 0
                          and uv[0] < nuv and uv[1] < nuv and uv[2] < nuv)
                if tid is not None and has_uv:
                    key = tid
                    u0, u1, u2 = uvp[uv[0]], uvp[uv[1]], uvp[uv[2]]
                else:
                    key = None
                    u0 = u1 = u2 = (0.0, 0.0)
                b = batches.get(key)
                if b is None:
                    b = ([], [])
                    batches[key] = b
                b[0].extend((base + i0, base + i1, base + i2))
                b[1].extend((u0, u1, u2))

        lm_batches = {}
        for oi, o in enumerate(objs):
            base = spans[oi][0]
            nv = len(o["verts"])
            lmt = o.get("lm_tex")
            lmp = o.get("lm_uv_points") or []
            lmf = o.get("lm_face_uvs") or []
            if not lmt or not lmp or len(lmf) != len(o["faces"]):
                continue
            nlm = len(lmp)
            for fi, f in enumerate(o["faces"]):
                i0, i1, i2 = f[0], f[1], f[2]
                if i0 >= nv or i1 >= nv or i2 >= nv:
                    continue
                t = lmf[fi]
                if (t is None or len(t) != 3
                        or any(x is None or not (0 <= x < nlm) for x in t)):
                    continue
                b = lm_batches.get(lmt)
                if b is None:
                    b = ([], [])
                    lm_batches[lmt] = b
                b[0].extend((base + i0, base + i1, base + i2))
                b[1].extend((lmp[t[0]], lmp[t[1]], lmp[t[2]]))

        self._lm_idx = None
        self._lm_uv = None
        self._lm_ranges = []
        self._lm_cache = None
        if lm_batches:
            parts, uvs, rng, cur = [], [], [], 0
            for k in sorted(lm_batches):
                corners, uu = lm_batches[k]
                parts.append(np.asarray(corners, dtype=np.intp))
                uvs.append(np.asarray(uu, dtype=np.float32))
                rng.append((k, cur, len(corners)))
                cur += len(corners)
            self._lm_idx = np.concatenate(parts)
            self._lm_uv = np.ascontiguousarray(np.concatenate(uvs))
            self._lm_ranges = rng

        if not batches:
            raise RuntimeError("no valid triangles")

        keys = sorted((k for k in batches if k is not None)) +\
               ([None] if None in batches else [])
        idx_parts, uv_parts, ranges = [], [], []
        cursor = 0
        for k in keys:
            corners, uvs = batches[k]
            cnt = len(corners)
            idx_parts.append(np.asarray(corners, dtype=np.intp))
            uv_parts.append(np.asarray(uvs, dtype=np.float32))
            ranges.append((k, cursor, cnt))
            cursor += cnt
        self._corner_idx = np.concatenate(idx_parts)
        self._UV = np.ascontiguousarray(np.concatenate(uv_parts))
        self._ranges = ranges
        self.tri_count = cursor // 3

        self.set_frame(getattr(anim, "frame_min", 0.0))


    def set_frame(self, frame):
        arrs = self.anim.pose_objects_np(self._objects, frame)
        V = self._V
        last = self._last_arr
        for i, (off, cnt) in enumerate(self._spans):
            a = arrs[i]
            if a is None or a is last[i]:
                continue
            if len(a) != cnt:
                continue
            V[off:off + cnt] = a
            last[i] = a

        P = V[self._corner_idx]
        tri = P.reshape(-1, 3, 3)
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        l = np.sqrt(np.einsum("ij,ij->i", n, n))
        np.maximum(l, 1e-12, out=l)
        n /= l[:, None]
        self._N = np.ascontiguousarray(np.repeat(n, 3, axis=0),
                                       dtype=np.float32)
        self._P = P
        self._lm_cache = None
        self.ready = True


    def _emit(self, loaded_textures):
        gl = GL
        for tid, start, count in self._ranges:
            tex = loaded_textures.get(tid, 0) if tid is not None else 0
            if tex:
                gl.glEnable(gl.GL_TEXTURE_2D)
                gl.glBindTexture(gl.GL_TEXTURE_2D, tex)
                gl.glColor3f(1.0, 1.0, 1.0)
            else:
                gl.glDisable(gl.GL_TEXTURE_2D)
                gl.glColor3f(*self.GREY)
            gl.glDrawArrays(gl.GL_TRIANGLES, start, count)

    def draw_solid(self, loaded_textures, lighting, cfg=None):
        if not self.ready:
            return
        gl = GL
        cfg = cfg or {}

        gl.glEnableClientState(gl.GL_VERTEX_ARRAY)
        gl.glEnableClientState(gl.GL_NORMAL_ARRAY)
        gl.glEnableClientState(gl.GL_TEXTURE_COORD_ARRAY)
        gl.glVertexPointer(3, gl.GL_FLOAT, 0, self._P)
        gl.glNormalPointer(gl.GL_FLOAT, 0, self._N)
        gl.glTexCoordPointer(2, gl.GL_FLOAT, 0, self._UV)
        gl.glPolygonMode(gl.GL_FRONT_AND_BACK, gl.GL_FILL)

        if cfg.get("POLYGON_OFFSET_ENABLE"):
            gl.glEnable(gl.GL_POLYGON_OFFSET_FILL)
            gl.glPolygonOffset(cfg.get("POLYGON_OFFSET_FACTOR", 1.5),
                               cfg.get("POLYGON_OFFSET_UNITS", 2.0))

        if lighting:
            gl.glEnable(gl.GL_LIGHTING)
        else:
            gl.glDisable(gl.GL_LIGHTING)
        gl.glEnable(gl.GL_ALPHA_TEST)
        gl.glAlphaFunc(gl.GL_GREATER, 0.96)
        gl.glDisable(gl.GL_BLEND)
        gl.glDepthMask(gl.GL_TRUE)
        self._emit(loaded_textures)

        gl.glAlphaFunc(gl.GL_LEQUAL, 0.96)
        gl.glDisable(gl.GL_LIGHTING)
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
        gl.glDepthMask(gl.GL_FALSE)
        self._emit(loaded_textures)

        gl.glDepthMask(gl.GL_TRUE)
        gl.glDisable(gl.GL_BLEND)
        gl.glDisable(gl.GL_ALPHA_TEST)
        if cfg.get("POLYGON_OFFSET_ENABLE"):
            gl.glDisable(gl.GL_POLYGON_OFFSET_FILL)
        gl.glDisable(gl.GL_TEXTURE_2D)
        if lighting:
            gl.glEnable(gl.GL_LIGHTING)
        gl.glDisableClientState(gl.GL_TEXTURE_COORD_ARRAY)
        gl.glDisableClientState(gl.GL_NORMAL_ARRAY)
        gl.glDisableClientState(gl.GL_VERTEX_ARRAY)

    @property
    def has_lightmap(self):
        return self._lm_idx is not None

    def _lm_positions(self):
        if self._lm_cache is None and self._lm_idx is not None:
            self._lm_cache = self._V[self._lm_idx]
        return self._lm_cache

    def draw_lightmap(self, loaded_textures, multiply=True):
        if not self.ready or self._lm_idx is None:
            return False
        P = self._lm_positions()
        if P is None or not len(P):
            return False
        gl = GL
        drew = False
        gl.glDisable(gl.GL_LIGHTING)
        gl.glEnableClientState(gl.GL_VERTEX_ARRAY)
        gl.glEnableClientState(gl.GL_TEXTURE_COORD_ARRAY)
        gl.glVertexPointer(3, gl.GL_FLOAT, 0, P)
        gl.glTexCoordPointer(2, gl.GL_FLOAT, 0, self._lm_uv)
        gl.glColor3f(1.0, 1.0, 1.0)
        if multiply:
            gl.glDepthMask(gl.GL_FALSE)
            gl.glDepthFunc(gl.GL_LEQUAL)
            gl.glEnable(gl.GL_BLEND)
            gl.glBlendFunc(gl.GL_DST_COLOR, gl.GL_ZERO)
        else:
            gl.glDisable(gl.GL_BLEND)
            gl.glDepthMask(gl.GL_TRUE)
        for tid, start, count in self._lm_ranges:
            tex = loaded_textures.get(tid, 0)
            if not tex:
                continue
            gl.glEnable(gl.GL_TEXTURE_2D)
            gl.glBindTexture(gl.GL_TEXTURE_2D, tex)
            gl.glDrawArrays(gl.GL_TRIANGLES, start, count)
            drew = True
        gl.glDisable(gl.GL_TEXTURE_2D)
        gl.glDepthMask(gl.GL_TRUE)
        gl.glDepthFunc(gl.GL_LESS)
        gl.glDisable(gl.GL_BLEND)
        gl.glDisableClientState(gl.GL_TEXTURE_COORD_ARRAY)
        gl.glDisableClientState(gl.GL_VERTEX_ARRAY)
        return drew

    def draw_wire(self, rgb):
        if not self.ready:
            return
        gl = GL
        gl.glDisable(gl.GL_LIGHTING)
        gl.glDisable(gl.GL_TEXTURE_2D)
        gl.glColor3f(rgb[0], rgb[1], rgb[2])
        gl.glPolygonMode(gl.GL_FRONT_AND_BACK, gl.GL_LINE)
        gl.glLineWidth(1.0)
        gl.glEnableClientState(gl.GL_VERTEX_ARRAY)
        gl.glVertexPointer(3, gl.GL_FLOAT, 0, self._P)
        gl.glDrawArrays(gl.GL_TRIANGLES, 0, len(self._P))
        gl.glDisableClientState(gl.GL_VERTEX_ARRAY)
        gl.glPolygonMode(gl.GL_FRONT_AND_BACK, gl.GL_FILL)