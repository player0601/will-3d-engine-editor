import math

import numpy as np
from OpenGL import GL

import lightmap_baker as LB

MOST = 96
AMBIENT = 0.05
VERT = """
#version 110
varying vec3 p;
varying vec3 n;
void main() {
    p = gl_Vertex.xyz;
    n = gl_Normal;
    gl_Position = ftransform();
}
"""
FRAG = """
#version 110
varying vec3 p;
varying vec3 n;
uniform vec4 P[%d];
uniform vec4 C[%d];
uniform vec3 amb;
uniform int num;
void main() {
    vec3 s = amb;
    vec3 m = normalize(n);
    for (int i = 0; i < %d; i++) {
        if (i >= num) break;
        vec3 d = P[i].xyz - p;
        float r = length(d);
        float k = dot(m, d) / max(r, 0.0001);
        if (k > 0.0) {
            float a = P[i].w < 0.0 ? 1.0 : clamp((P[i].w - r) / C[i].w, 0.0, 1.0);
            s += C[i].rgb * (k * a);
        }
    }
    gl_FragColor = vec4(min(s, vec3(1.0)), 1.0);
}
""" % (MOST, MOST, MOST)


def level_lights(doc):
    amb, out = [AMBIENT] * 3, []
    for l in doc.lights or ():
        kind, a, rgb, near, far, _cast = LB.normalize_light(l)
        if kind == "ambient":
            amb = [amb[i] + rgb[i] for i in range(3)]
        elif kind == "omni":
            k = LB.LIGHT_SCALE
            if math.isinf(far):
                out.append(a + (-1.0, rgb[0] * k, rgb[1] * k, rgb[2] * k, 1.0))
            else:
                out.append(a + (far, rgb[0] * k, rgb[1] * k, rgb[2] * k, max(far - near, 1e-6)))
    return amb, np.array(out, dtype=np.float64).reshape(-1, 8)


class LitView(object):

    def _lit_program(self):
        got = getattr(self, "_lit_prog", None)
        if got is not None:
            return got
        self._lit_prog = 0
        try:
            prog = GL.glCreateProgram()
            for kind, text in ((GL.GL_VERTEX_SHADER, VERT), (GL.GL_FRAGMENT_SHADER, FRAG)):
                sh = GL.glCreateShader(kind)
                GL.glShaderSource(sh, text.strip())
                GL.glCompileShader(sh)
                if not GL.glGetShaderiv(sh, GL.GL_COMPILE_STATUS):
                    raise RuntimeError(GL.glGetShaderInfoLog(sh))
                GL.glAttachShader(prog, sh)
            GL.glLinkProgram(prog)
            if not GL.glGetProgramiv(prog, GL.GL_LINK_STATUS):
                raise RuntimeError(GL.glGetProgramInfoLog(prog))
            self._lit_at = {k: GL.glGetUniformLocation(prog, k) for k in ("P", "C", "amb", "num")}
            self._lit_prog = prog
        except Exception as ex:
            try:
                self.app.log("The light preview shows 8 lights at a time: this graphics card cannot do more (%s)."
                             % str(ex)[:120])
            except Exception:
                pass
        return self._lit_prog

    def _lit_on(self):
        return bool(getattr(self.app, "light_preview", False) and self.use_gl and self.app.doc.lights
                    and self._lit_program())

    def _lit_mesh(self, doc):
        cache = getattr(self, "_lit_cache", None)
        if cache is None:
            cache = self._lit_cache = {}
        w = self._world
        most = [o for o, d, h, k in zip(doc.objects, w.dom, w.helper, w.kind) if not d and not h and k == 1]
        if getattr(self.app, "show_actors", True):
            most += [a for a in doc.actor_meshes or () if getattr(a, "role", None) not in ("fog", "caust")]
        most = [o for o in most if o.verts and o.faces and not getattr(o, "hidden", False)]
        got, new, same = [], {}, True
        for o in most:
            v = o.verts
            c = cache.get(id(o))
            if c is None or c[0] is not o or c[1] is not v or c[2] is not o.faces or c[3] != (len(v), len(o.faces), v[0], v[-1]):
                g = self._geo_class(o)
                idx = np.flatnonzero(g.ok)
                c = (o, v, o.faces, (len(v), len(o.faces), v[0], v[-1]),
                     np.concatenate([g.pos(idx), g.normals(idx)], axis=1).astype(np.float32))
                same = False
            new[id(o)] = c
            got.append(c[4])
        if len(new) != len(cache):
            same = False
        self._lit_cache = new
        buf = getattr(self, "_lit_buf", None)
        if same and buf is not None:
            return buf
        if buf is None:
            buf = (GL.glGenBuffers(1), 0)
        data = np.ascontiguousarray(np.concatenate(got) if got else np.zeros((0, 6), np.float32))
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, buf[0])
        GL.glBufferData(GL.GL_ARRAY_BUFFER, data.nbytes, data, GL.GL_DYNAMIC_DRAW)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, 0)
        self._lit_buf = (buf[0], len(data))
        return self._lit_buf

    def _lit_choose(self, L):
        if not len(L):
            return L
        eye = np.array(self.cam.eye())
        d = np.sqrt(((L[:, :3] - eye) ** 2).sum(axis=1)) - L[:, 3]
        d[L[:, 3] < 0] = -1e18
        if self._frustum is not None:
            r = L[:, 3:4]
            on = self._seen_boxes(L[:, :3] - r, L[:, :3] + r, self._frustum) | (L[:, 3] < 0)
            L, d = L[on], d[on]
        return L[np.argsort(d, kind="stable")[:MOST]]

    def _lit_pass(self, doc):
        buf, n = self._lit_mesh(doc)
        if not n:
            return
        amb, L = level_lights(doc)
        L = self._lit_choose(L)
        prog, at = self._lit_prog, self._lit_at
        self._gstate(lighting=False, cull=False, blend=True, alpha_test=False)
        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glDisable(GL.GL_CULL_FACE)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_DST_COLOR, GL.GL_ZERO)
        GL.glDepthMask(GL.GL_FALSE)
        GL.glDepthFunc(GL.GL_EQUAL)
        GL.glUseProgram(prog)
        try:
            GL.glUniform3f(at["amb"], *amb)
            GL.glUniform1i(at["num"], len(L))
            if len(L):
                GL.glUniform4fv(at["P"], len(L), np.ascontiguousarray(L[:, :4], dtype=np.float32))
                GL.glUniform4fv(at["C"], len(L), np.ascontiguousarray(L[:, 4:], dtype=np.float32))
            GL.glBindBuffer(GL.GL_ARRAY_BUFFER, buf)
            GL.glEnableClientState(GL.GL_VERTEX_ARRAY)
            GL.glEnableClientState(GL.GL_NORMAL_ARRAY)
            GL.glVertexPointer(3, GL.GL_FLOAT, 24, None)
            GL.glNormalPointer(GL.GL_FLOAT, 24, GL.GLvoidp(12))
            GL.glDrawArrays(GL.GL_TRIANGLES, 0, n)
        finally:
            GL.glDisableClientState(GL.GL_NORMAL_ARRAY)
            GL.glDisableClientState(GL.GL_VERTEX_ARRAY)
            GL.glBindBuffer(GL.GL_ARRAY_BUFFER, 0)
            GL.glUseProgram(0)
            GL.glDepthFunc(GL.GL_LESS)
            GL.glDepthMask(GL.GL_TRUE)
            GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
            GL.glDisable(GL.GL_BLEND)
            self._gstate_reset()

    def _lit_tint(self, am):
        amb, L = self._lit_lights
        key = (id(am), getattr(am, "probe_anchor", None))
        got = self._lit_tints.get(key)
        if got is None:
            p = getattr(am, "probe_anchor", None)
            p = np.array(p if p is not None else am.verts[0], dtype=np.float64) + (0.0, 1.0, 0.0)
            s = np.array(amb, dtype=np.float64)
            if len(L):
                r = np.sqrt(((L[:, :3] - p) ** 2).sum(axis=1))
                a = np.where(L[:, 3] < 0, 1.0, np.clip((L[:, 3] - r) / L[:, 7], 0.0, 1.0))
                s = s + (L[:, 4:7] * a[:, None]).sum(axis=0) * 0.6
            got = self._lit_tints[key] = tuple(round(float(c), 2) for c in np.minimum(s, 1.0))
        return got

    def _lit_begin(self, doc):
        amb, L = level_lights(doc)
        was = getattr(self, "_lit_lights", None)
        if was is None or was[0] != amb or was[1].shape != L.shape or (was[1] != L).any():
            self._lit_lights, self._lit_tints = (amb, L), {}


def gizmo_hits(view, items, sx, sy, reach):
    if not items:
        return []
    w, h = max(1, view.winfo_width()), max(1, view.winfo_height())
    eye = np.array(view.cam.eye(), dtype=np.float64)
    f = np.array(view.cam.focus, dtype=np.float64) - eye
    f /= max(1e-9, math.sqrt(float(f @ f)))
    r = np.cross(f, (0.0, 1.0, 0.0))
    r /= max(1e-9, math.sqrt(float(r @ r)))
    u = np.cross(r, f)
    d = np.array([e.pos for e in items], dtype=np.float64).reshape(-1, 3) - eye
    z = d @ f
    t = math.tan(math.radians(view.cam.fov) * 0.5)
    k = np.where(z > 1e-4, z, 1.0) * t
    px = (d @ r) / (k * w / h) * w * 0.5 + w * 0.5
    py = h * 0.5 - (d @ u) / k * h * 0.5
    far = np.hypot(px - sx, py - sy)
    rows = np.flatnonzero((z > 1e-4) & (far <= reach))
    return [items[i] for i in sorted(rows, key=lambda i: (round(far[i] / 3.0), z[i], i))]
