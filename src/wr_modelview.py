import math
import tkinter as tk

import numpy as np

import wr_tplfile as T

try:
    from OpenGL import GL
    from pyopengltk import OpenGLFrame
except Exception:
    GL = None
    OpenGLFrame = tk.Frame

RING = ((1.0, 0.35, 0.35), (0.4, 0.95, 0.4), (0.4, 0.6, 1.0), (0.95, 0.85, 0.3))
AXES = np.eye(3)


class ModelView(OpenGLFrame):

    def __init__(self, master, app, back=(0.16, 0.17, 0.2), **kw):
        super().__init__(master, **kw)
        self.animate = 0
        self.app = app
        self.back = back
        self.model = None
        self.verts = []
        self.vis = None
        self.world = None
        self.tex = {}
        self.focus_at = np.zeros(3)
        self.dist = 10.0
        self.yaw = math.radians(25)
        self.pitch = math.radians(8)
        self.roll = 0.0
        self.show_bones = False
        self.show_model = True
        self.bones = []
        self.links = []
        self.picked = None
        self.tool = None
        self.hot = None
        self.locked = ()
        self.path = None
        self.gone = ()
        self.swap = {}
        self.local_axes = True
        self.mvp = np.eye(4)
        self.mv = np.eye(4)
        self.alive = True
        self._last = (0, 0)
        self.bind("<Button-1>", self._grab)
        self.bind("<B1-Motion>", self._orbit)
        self.bind("<Button-3>", self._grab)
        self.bind("<B3-Motion>", self._orbit)
        self.bind("<Button-2>", self._grab)
        self.bind("<B2-Motion>", self._pan)
        self.bind("<MouseWheel>", self._wheel)
        self.bind("<Prior>", lambda _e: self.slide(0.0, 1.0))
        self.bind("<Next>", lambda _e: self.slide(0.0, -1.0))
        self.bind("<Home>", lambda _e: (self.frame_all(), "break")[1])

    def set_model(self, model):
        self.model = model
        self.drop_textures()
        self.picked = None
        self.path = None
        self.gone, self.swap = (), {}
        import wr_hold as H
        top = set(H.wrappers(model))
        inner = H.held(model) - top
        shown = [i for i in model.order if i in top or (i in model.tree and i not in inner and (i in model.key_of or i in model.bones))]
        s = set(shown)
        self.bones = shown
        self.links = []
        for i in shown:
            p = model.parents[i]
            while p is not None and p not in s:
                q = model.parents[p]
                p = q if q != p else None
            if p is not None and p != i:
                self.links.append((p, i))

    def drop_textures(self):
        ids = [t for t in self.tex.values() if t]
        self.tex = {}
        if ids and GL is not None and self.winfo_exists() and self.winfo_ismapped():
            try:
                self.tkMakeCurrent()
                GL.glDeleteTextures(ids)
            except Exception:
                pass
            self._give_back()

    def _give_back(self):
        try:
            self.app.vp.tkMakeCurrent()
        except Exception:
            pass

    def show(self, pose, frame=None):
        self.world = self.model.world(pose)
        self.verts = self.model.posed(self.world)
        self.vis = self.model.visible(frame)
        self.draw()

    def frame_all(self):
        seen = [v for o, v in zip(self.model.objects, self.verts)
                if (self.vis is None or self.vis[o["node"]]) and o["node"] not in self.gone] or self.verts
        if seen:
            v = np.concatenate(seen)
            lo, hi = np.percentile(v, 1, axis=0), np.percentile(v, 99, axis=0)
        elif self.world:
            v = np.stack([w[3, :3] for w in self.world])
            lo, hi = v.min(0), v.max(0)
        else:
            return
        self.focus_at = (lo + hi) * 0.5
        self.dist = max(0.05, float(np.linalg.norm(hi - lo)) * 1.25)
        self.draw()

    def draw(self):
        if self.alive and GL is not None and self.winfo_exists() and self.winfo_ismapped():
            self._display()

    def _display(self):
        super()._display()
        self._give_back()

    def initgl(self):
        self.tex = {}

    def eye_basis(self):
        cp, sp = math.cos(self.pitch), math.sin(self.pitch)
        back = np.array([cp * math.sin(self.yaw), sp, cp * math.cos(self.yaw)])
        right = np.array([math.cos(self.yaw), 0.0, -math.sin(self.yaw)])
        up = np.cross(back, right)
        c, s = math.cos(self.roll), math.sin(self.roll)
        return right * c + up * s, up * c - right * s, back

    def _matrices(self):
        w, h = max(1, self.winfo_width()), max(1, self.winfo_height())
        r, u, b = self.eye_basis()
        eye = self.focus_at + b * self.dist
        v = np.eye(4)
        v[:3, 0], v[:3, 1], v[:3, 2] = r, u, b
        v[3, :3] = -eye @ v[:3, :3]
        n, f = self.dist * 0.01, self.dist * 60.0
        t = 1.0 / math.tan(math.radians(22.5))
        p = np.zeros((4, 4))
        p[0, 0], p[1, 1], p[2, 2], p[2, 3], p[3, 2] = t * h / w, t, -(f + n) / (f - n), -1.0, -2 * f * n / (f - n)
        self.mv, self.mvp, self.proj = v, v @ p, p
        return w, h

    def project(self, pts):
        w, h = max(1, self.winfo_width()), max(1, self.winfo_height())
        pts = np.atleast_2d(np.asarray(pts, dtype=float))
        q = np.column_stack((pts, np.ones(len(pts)))) @ self.mvp
        k = np.where(np.abs(q[:, 3]) < 1e-9, 1e-9, q[:, 3])
        return np.column_stack(((q[:, 0] / k + 1) * w / 2, (1 - q[:, 1] / k) * h / 2, q[:, 3]))

    def screen_move(self, at, dx, dy):
        r, u, b = self.eye_basis()
        d = float((self.focus_at + b * self.dist - np.asarray(at)) @ b)
        k = 2 * max(d, 1e-6) * math.tan(math.radians(22.5)) / max(1, self.winfo_height())
        return r * dx * k - u * dy * k

    def _texture(self, i):
        name = self.model.tex_names[i] if 0 <= i < len(self.model.tex_names) else ""
        name = self.swap.get((name or "").lower(), name)
        key = (name or "").lower()
        if key in self.tex:
            return self.tex[key]
        self.tex[key] = 0
        try:
            import wrtexload
            vp = self.app.vp
            vp._ensure_tex_caches()
            img = wrtexload.load_texture_image(name, vp._png_cache, vp._pct_cache)
            if img is not None:
                img = img.convert("RGBA")
                if max(img.size) > 512:
                    k = 512.0 / max(img.size)
                    img = img.resize((max(1, int(img.size[0] * k)), max(1, int(img.size[1] * k))))
                t = int(GL.glGenTextures(1))
                GL.glBindTexture(GL.GL_TEXTURE_2D, t)
                GL.glPixelStorei(GL.GL_UNPACK_ALIGNMENT, 1)
                GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER, GL.GL_LINEAR)
                GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER, GL.GL_LINEAR)
                GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA, img.size[0], img.size[1], 0, GL.GL_RGBA,
                                GL.GL_UNSIGNED_BYTE, img.tobytes())
                self.tex[key] = t
        except Exception:
            pass
        return self.tex[key]

    def redraw(self):
        w, h = self._matrices()
        g = GL
        g.glViewport(0, 0, w, h)
        g.glClearColor(self.back[0], self.back[1], self.back[2], 1.0)
        g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT)
        g.glMatrixMode(g.GL_PROJECTION)
        g.glLoadMatrixf(self.proj.astype(np.float32))
        g.glMatrixMode(g.GL_MODELVIEW)
        g.glLoadMatrixf(self.mv.astype(np.float32))
        g.glDisable(g.GL_CULL_FACE)
        g.glDisable(g.GL_LIGHTING)
        g.glDisable(g.GL_BLEND)
        g.glEnable(g.GL_DEPTH_TEST)
        g.glDepthMask(g.GL_TRUE)
        if self.model is None or self.world is None:
            return
        self._grid()
        if self.show_model:
            self._model()
        if self.path is not None and len(self.path) > 1:
            self._lines(self.path[:-1], self.path[1:], (0.95, 0.8, 0.25), 1.5)
        if self.show_bones:
            g.glDisable(g.GL_DEPTH_TEST)
            self._bones()
            g.glEnable(g.GL_DEPTH_TEST)

    def _lines(self, a, b, col, width):
        a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
        if not len(a):
            return
        v = np.ascontiguousarray(np.stack((a, b), axis=1).reshape(-1, 3), dtype=np.float32)
        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glColor3f(*col)
        GL.glLineWidth(width)
        GL.glEnableClientState(GL.GL_VERTEX_ARRAY)
        GL.glVertexPointer(3, GL.GL_FLOAT, 0, v)
        GL.glDrawArrays(GL.GL_LINES, 0, len(v))
        GL.glDisableClientState(GL.GL_VERTEX_ARRAY)

    def _dots(self, pts, col, size):
        if not len(pts):
            return
        v = np.ascontiguousarray(pts, dtype=np.float32)
        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glColor3f(*col)
        GL.glPointSize(size)
        GL.glEnableClientState(GL.GL_VERTEX_ARRAY)
        GL.glVertexPointer(3, GL.GL_FLOAT, 0, v)
        GL.glDrawArrays(GL.GL_POINTS, 0, len(v))
        GL.glDisableClientState(GL.GL_VERTEX_ARRAY)

    def _grid(self):
        s = 10 ** math.floor(math.log10(max(self.dist, 1e-3)) - 0.6)
        n = 12
        k = np.arange(-n, n + 1) * s
        z = np.zeros_like(k)
        e = np.full_like(k, n * s)
        self._lines(np.concatenate((np.stack((k, z, -e), 1), np.stack((-e, z, k), 1))),
                    np.concatenate((np.stack((k, z, e), 1), np.stack((e, z, k), 1))), (0.28, 0.3, 0.34), 1.0)

    def _model(self):
        g = GL
        light = self.eye_basis()
        ld = light[2] * 0.7 + light[1] * 0.6 + light[0] * 0.25
        ld = ld / np.linalg.norm(ld)
        g.glEnableClientState(g.GL_VERTEX_ARRAY)
        g.glEnableClientState(g.GL_COLOR_ARRAY)
        g.glEnableClientState(g.GL_TEXTURE_COORD_ARRAY)
        g.glEnable(g.GL_ALPHA_TEST)
        g.glAlphaFunc(g.GL_GREATER, 0.35)
        for o, v in zip(self.model.objects, self.verts):
            if (self.vis is not None and not self.vis[o["node"]]) or o["node"] in self.gone:
                continue
            for tid, ix, uv in o["groups"]:
                p = v[ix].reshape(-1, 3, 3)
                n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
                n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
                c = 0.45 + 0.55 * np.abs(n @ ld)
                col = np.ascontiguousarray(np.repeat(np.stack((c, c, c), 1), 3, axis=0), dtype=np.float32)
                pos = np.ascontiguousarray(p.reshape(-1, 3), dtype=np.float32)
                t = self._texture(tid)
                if t:
                    g.glEnable(g.GL_TEXTURE_2D)
                    g.glBindTexture(g.GL_TEXTURE_2D, t)
                    g.glTexEnvi(g.GL_TEXTURE_ENV, g.GL_TEXTURE_ENV_MODE, g.GL_MODULATE)
                else:
                    g.glDisable(g.GL_TEXTURE_2D)
                g.glVertexPointer(3, g.GL_FLOAT, 0, pos)
                g.glColorPointer(3, g.GL_FLOAT, 0, col)
                g.glTexCoordPointer(2, g.GL_FLOAT, 0, uv)
                g.glDrawArrays(g.GL_TRIANGLES, 0, len(pos))
        g.glDisable(g.GL_ALPHA_TEST)
        g.glDisable(g.GL_TEXTURE_2D)
        g.glDisableClientState(g.GL_TEXTURE_COORD_ARRAY)
        g.glDisableClientState(g.GL_COLOR_ARRAY)
        g.glDisableClientState(g.GL_VERTEX_ARRAY)

    def _bones(self):
        at = np.stack([w[3, :3] for w in self.world])
        if self.links:
            i = np.asarray(self.links)
            self._lines(at[i[:, 0]], at[i[:, 1]], (0.35, 0.8, 0.9), 1.5)
        self._dots(at[self.bones], (0.8, 0.95, 1.0), 5.0)
        if self.locked:
            self._dots(at[list(self.locked)], (1.0, 0.35, 0.3), 10.0)
        if self.picked is not None:
            self._dots(at[[self.picked]], (1.0, 0.65, 0.1), 11.0)
            if self.tool == "turn":
                for k in range(4):
                    r = self.ring(k)
                    self._lines(r[:-1], r[1:], (1.0, 1.0, 1.0) if self.hot == k else RING[k], 3.0 if self.hot == k else 1.8)

    def axis(self, k):
        if k == 3:
            return self.eye_basis()[2]
        if not self.local_axes:
            return AXES[k]
        a = self.world[self.picked][k, :3]
        return a / (np.linalg.norm(a) or 1.0)

    def ring(self, k):
        a = self.axis(k)
        c = self.world[self.picked][3, :3]
        b = self.eye_basis()[2]
        d = max(float((self.focus_at + b * self.dist - c) @ b), 1e-6)
        r = d * (0.105 if k < 3 else 0.125)
        s = np.cross(a, [0.0, 1.0, 0.0] if abs(a[1]) < 0.9 else [1.0, 0.0, 0.0])
        s = s / np.linalg.norm(s)
        t = np.cross(a, s)
        g = np.linspace(0, 2 * math.pi, 49)
        return c + r * (np.cos(g)[:, None] * s + np.sin(g)[:, None] * t)

    def hit_ring(self, x, y):
        if self.picked is None or self.tool != "turn" or self.world is None:
            return None
        best = (8.0, None)
        for k in range(4):
            p = self.project(self.ring(k))[:, :2]
            a, b = p[:-1], p[1:]
            d = b - a
            t = np.clip(((np.array([x, y]) - a) * d).sum(1) / np.maximum((d * d).sum(1), 1e-9), 0, 1)
            m = float(np.min(np.linalg.norm(a + d * t[:, None] - (x, y), axis=1)))
            if m < best[0]:
                best = (m, k)
        return best[1]

    def hit_bone(self, x, y, reach=14.0):
        if self.world is None or not self.bones:
            return None
        p = self.project(np.stack([self.world[i][3, :3] for i in self.bones]))
        d = np.linalg.norm(p[:, :2] - (x, y), axis=1)
        d = np.where(p[:, 2] <= 0, 1e9, d)
        near = np.flatnonzero(d <= d.min() + 3)
        k = max(near, key=lambda i: len(self.model.kids[self.bones[i]]))
        return self.bones[k] if d[k] <= reach else None

    def _grab(self, e):
        self._last = (e.x, e.y)
        self.focus_set()

    def slide(self, x, y):
        r, u, _b = self.eye_basis()
        self.focus_at = self.focus_at + (r * x + u * y) * self.dist * 0.06
        self.draw()
        return "break"

    def _orbit(self, e):
        if e.state & 0x1:
            return self._pan(e)
        dx, dy = e.x - self._last[0], e.y - self._last[1]
        self._last = (e.x, e.y)
        if e.state & 0x20000:
            self.roll += dx * 0.01
        else:
            c, s = math.cos(self.roll), math.sin(self.roll)
            dx, dy = dx * c - dy * s, dx * s + dy * c
            self.yaw -= dx * 0.01 * (-1.0 if math.cos(self.pitch) < 0 else 1.0)
            self.pitch += dy * 0.01
        self.draw()

    def _pan(self, e):
        d = self.screen_move(self.focus_at, e.x - self._last[0], e.y - self._last[1])
        self._last = (e.x, e.y)
        self.focus_at = self.focus_at - d
        self.draw()

    def _wheel(self, e):
        self.dist = max(0.02, self.dist * (0.88 if e.delta > 0 else 1.14))
        self.draw()

    def tilt(self, deg):
        self.roll = 0.0 if deg is None else (self.roll + math.radians(deg)) % (2 * math.pi)
        if deg is None and math.cos(self.pitch) < 0:
            self.pitch = math.radians(8)
        self.draw()

    def close(self):
        self.alive = False
        self.drop_textures()
