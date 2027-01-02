import math
import time
import tkinter as tk
from tkinter import colorchooser, ttk

import numpy as np
from OpenGL import GL

import wr_domdraw as DD
import wr_gridfit as GF
import wr_lgedit_core as core
import wr_sound as SND
import wr_tplanim as TA

CLS = "runway_light"
MOST = 10
ONCE, BACK = "from the first to the last, again and again", "there and back"
STRAIGHT, ROUND = "straight", "rounded"
SIDE = 0.01
LOOKS = (("round, like a sun", "sun"), ("star", "flare_shine"), ("wide with red sides", "sfx_skeleton_glow_c"))
BASE = ("[RUNWAY_LIGHT]\ntimeOn = 0.3\nnLight = 2\nbetween = 0\nback = 0\nround = 0\n\n[PTE_SHADER]\nradius = 5\n"
        "color = 255, 150, 60\n\n[SHINE]\nisOn = 1\nsize = 0.15\ncolor = 255, 150, 60\ntexture = sun\n\n[FLARE]\nisOn = No\n")
LAST = {"script": BASE, "lift": "0.3"}


def is_runway(e):
    return isinstance(e, core.EdSnia) and (e.cls or "").strip().lower() == CLS


def spread(pts, between, curved):
    out = []
    n = len(pts)
    for i in range(n - 1):
        a, b = pts[i], pts[i + 1]
        p, q = pts[max(0, i - 1)], pts[min(n - 1, i + 2)]
        for k in range(between + 1):
            t = k / float(between + 1)
            if not curved or k == 0:
                out.append(tuple(a[j] + (b[j] - a[j]) * t for j in range(3)))
                continue
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * (2 * a[j] + (b[j] - p[j]) * t + (2 * p[j] - 5 * a[j] + 4 * b[j] - q[j]) * t2
                                    + (3 * a[j] - p[j] - 3 * b[j] + q[j]) * t3) for j in range(3)))
    return out + [tuple(pts[-1])]


def lamps(pts, between=0, back=False, curved=False):
    got = spread(pts, between, curved)
    return got + got[-2:0:-1] if back else got


def unlamps(row, between=0, back=False):
    if back and len(row) > 2:
        row = row[:len(row) // 2 + 1]
    return [tuple(p) for p in row[::between + 1]]


def whole(sheet, key, default, least, most):
    v = core._sheet_float(sheet.get("RUNWAY_LIGHT") or {}, key, default)
    return max(least, min(most, int(v)))


def setup(script):
    s = core.sheet_sections(script or "")
    run, pte, shine = s.get("RUNWAY_LIGHT") or {}, s.get("PTE_SHADER") or {}, s.get("SHINE") or {}

    def rgb(box, default):
        try:
            c = [float(x) for x in str(box.get("color", "")).strip().strip('"').split(",")]
            c = c[1:4] if len(c) > 3 else c
        except ValueError:
            c = []
        return tuple(max(0.0, min(255.0, x)) for x in c) if len(c) == 3 else default
    return {"time": max(0.001, core._sheet_float(run, "timeon", 0.5)), "n": whole(s, "nlight", 10, 1, 65000),
            "between": whole(s, "between", 0, 0, 50), "back": whole(s, "back", 0, 0, 1) == 1,
            "round": whole(s, "round", 0, 0, 1) == 1, "radius": max(0.0, core._sheet_float(pte, "radius", 15.0)),
            "rgb": rgb(pte, (255.0, 255.0, 255.0)), "size": max(0.0, core._sheet_float(shine, "size", 0.05)),
            "glow": rgb(shine, (40.0, 55.0, 50.0)),
            "tex": str(shine.get("texture", "")).strip().strip('"').lower() or LOOKS[2][1],
            "circles": str((s.get("FLARE") or {}).get("ison", "0")).strip().strip('"').lower() in ("1", "yes", "true")}


def glow(t, step):
    def ramp(x0, y0, x1, y1, x):
        return y0 if x < x0 else y1 if x > x1 else (y1 - y0) * (x - x0) / (x1 - x0) + y0
    if step * 0.15 > t:
        return ramp(0.0, 0.01, step * 0.15, 1.0, t)
    return ramp(step * 0.05, 1.0, step, 0.01, t) if step * 0.05 < t else 1.0


def now(row, cfg, t):
    n = max(1, cfg["n"])
    i = int(t / cfg["time"]) % n
    k = glow(t % cfg["time"], cfg["time"])
    f = (len(row) - 1) * i / float(n)
    a = min(len(row) - 1, int(f))
    b, f = min(len(row) - 1, a + 1), f - a
    return tuple(row[a][j] + (row[b][j] - row[a][j]) * f for j in range(3)), k


def path_model(doc, name, row, script):
    row = list(row) + [row[-1]]
    o0 = row[0]
    verts, faces = [], []
    for p in row:
        q = [p[j] - o0[j] for j in range(3)]
        i = len(verts)
        verts += [(q[0] - SIDE, q[1], q[2]), tuple(q), (q[0] + SIDE, q[1], q[2])]
        faces.append((i, i + 1, i + 2, 0, 0, 0))
    o = core.EdObject(name, verts, faces, uv_points=[(0.0, 0.0)], tex_id=doc.tex_id("white"))
    o.face_uvs = [(0, 0, 0)] * len(faces)
    o.face_tex_ids = [o.tex_id] * len(faces)
    o.global_tex_id = o.tex_id
    o.raw_bytes = None
    o.edited = True
    return TA.build_template(name, [TA.mesh_node(o, 4)], [], [], cls=CLS, script="", mesh_objects=[o])


def in_file(doc, name):
    src = getattr(doc, "_source_bytes", None)
    if not src:
        return False
    import wr_keyframe as KF
    return any(b[0] == name for b in KF.template_blocks(src))


def put_model(doc, name, tpl):
    old = list(doc.pending_tpl_chunks or [])
    keep = [c for c in old if core.chunk_template_name(c) != name]
    if len(keep) == len(old) and in_file(doc, name):
        doc.tpl_overrides[name] = tpl
    else:
        doc.pending_tpl_chunks = keep + [tpl]
    doc.tpl_drops.pop(name, None)


def mesh_of(doc, s):
    names = (s.tpl or s.name, s.name)
    got = [a for a in doc.actor_meshes or () if a.actor in names and len(a.verts) >= 6 and len(a.verts) % 3 == 0]
    return next((a for a in got if getattr(a, "inst_name", None) == s.name), got[0] if got else None)


def row_of(doc, s):
    m = mesh_of(doc, s)
    return [tuple(v) for v in m.verts[1::3]] if m is not None else []


def put(app, pts, script, ent=None):
    doc = app.doc
    cfg = setup(script)
    row = lamps(pts, cfg["between"], cfg["back"], cfg["round"])
    script = SND.set_key(script, "RUNWAY_LIGHT", "nLight", "%d" % len(row))
    script = SND.set_key(script, "ANIM_PROP", "ANIM_ST_IGNORE_CDT_ALWAYS", "1")
    if ent is None:
        name = doc.unique_snia_name("Actor_runway")
        ent = doc.add_snia(name, *row[0], tpl=name, cls=CLS, script=script)
    else:
        name = ent.tpl or ent.name
        if any(s is not ent and (s.tpl or s.name) == name for s in doc.snias):
            name = doc.unique_snia_name(ent.name)
            ent.tpl = name
    ent.pos, ent.rot, ent.scale = tuple(row[0]), core.EdSnia.IDENTITY, 1.0
    ent.cls, ent.script, ent.edited = CLS, script, True
    put_model(doc, name, path_model(doc, name, row, script))
    doc.mark_geometry_dirty()
    doc.dirty = True
    app.refresh_actor_preview(frame=False, quiet=True)
    return ent


def lifted(app, x, y, lift, last=None):
    vp = app.vp
    hit = app._surface_under_view(x, y)
    (ox, oy, oz), ray = vp._screen_ray(x, y)
    if hit is None:
        level = last[1] if last else vp.cam.focus[1]
        hit = vp._ground_hit(x, y, level)
        if hit is None or math.dist(hit, vp.cam.eye()) > 5000.0:
            return None
        n, lift = (0.0, 1.0, 0.0), 0.0 if last else lift
    else:
        n = None
        for o in app.doc.objects:
            if o.is_domain or getattr(o, "helper", False) or not o.faces or not o.verts:
                continue
            lo, hi = o.bbox()
            if any(hit[k] < lo[k] - 0.01 or hit[k] > hi[k] + 0.01 for k in range(3)):
                continue
            v = np.asarray(o.verts, dtype=np.float64)
            f = np.asarray([g[:3] for g in o.faces], dtype=np.int64)
            a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
            m = np.cross(b - a, c - a)
            size = np.sqrt((m * m).sum(axis=1))
            m = m / np.maximum(size, 1e-12)[:, None]
            p = np.asarray(hit) - a
            on = (size > 1e-12) & (np.abs((p * m).sum(axis=1)) < 0.005)
            for s, e in ((a, b), (b, c), (c, a)):
                on &= (np.cross(e - s, np.asarray(hit) - s) * m).sum(axis=1) > -1e-3 * size
            got = np.flatnonzero(on)
            if len(got):
                n = tuple(float(k) for k in m[got[0]])
                break
        if n is None:
            n = (0.0, 1.0, 0.0)
        if sum(n[k] * ray[k] for k in range(3)) > 0:
            n = tuple(-k for k in n)
    step = float(getattr(app, "snap", 0.0) or 0.0)
    if step > 0:
        skip = max(range(3), key=lambda k: abs(n[k]))
        hit = GF.snap_point(app, hit, step, tuple(k for k in range(3) if k != skip))
    return tuple(hit[k] + n[k] * lift for k in range(3))


class PathDraw(DD.Outline):

    def __init__(self, app, win, pts=(), ent=None):
        DD.Outline.__init__(self, {"label": "light path", "height": 0.0, "win": win})
        self.app, self.win, self.ent = app, win, ent
        self.pts, self.held = [tuple(p) for p in pts], None
        self.was = list(self.pts)
        self["on"] = None

    def near(self, x, y):
        best, far = None, 12.0
        for i, p in enumerate(self.pts):
            s = self.app.vp._project(*p)
            if s is not None and i != self.held and math.hypot(s[0] - x, s[1] - y) < far:
                best, far = i, math.hypot(s[0] - x, s[1] - y)
        return best

    def spot(self, x, y):
        return lifted(self.app, x, y, self.win.num("lift", 0.3), self.pts[-1] if self.pts else None)

    def aim(self):
        mouse = getattr(self.app.vp, "_mouse", None)
        cam = self.app.vp.cam
        key = (mouse, tuple(cam.focus), cam.yaw, cam.pitch, cam.dist, len(self.pts), self.held)
        if mouse is not None and self["mouse"] != key:
            self["mouse"] = key
            self["at"] = self.spot(*mouse)
            self["on"] = self.near(*mouse) if self.held is None else None
        return self["at"]

    def shown(self):
        at = self["at"]
        out = list(self.pts)
        if at is not None and self["on"] is None:
            if self.held is None:
                out.append(at)
            else:
                out[self.held] = at
        return out

    def click(self, x, y):
        if self.held is None:
            i = self.near(x, y)
            if i is not None:
                self.held = i
                self.app.log("Now click where this lamp should go. Delete takes it out.")
                return self.again()
        p = self.spot(x, y)
        if p is None:
            self.app.log("Point at the level.")
            return []
        if self.held is None:
            self.pts.append(p)
        else:
            self.pts[self.held], self.held = p, None
        return self.again()

    def again(self):
        self["mouse"] = None
        self["at"] = self["on"] = None
        self.app.outline_note()
        self.app.vp.request_redraw()
        return []

    def key(self, tok):
        k = tok.lower().split("+")[-1]
        if k in ("return", "kp_enter"):
            self.finish()
        elif k in ("backspace", "delete"):
            if self.held is not None:
                self.pts.pop(self.held)
                self.held = None
            elif self.pts:
                self.pts.pop()
            self.again()
        elif k == "escape":
            if self.held is not None:
                self.held = None
                self.again()
            else:
                self.app.stamp_stop()
        elif k != "tab":
            return False
        return True

    def finish(self):
        app = self.app
        if len(self.pts) < 2:
            app.log("It needs at least two points.")
            return []
        ent = self.ent if any(s is self.ent for s in app.doc.snias) else None
        app.stamp = None
        if ent is not None and self.pts == self.was and self.win.script() == (ent.script or ""):
            app.outline_note()
            app.vp.request_redraw()
            return [ent]
        app.push_undo("light path")
        got = put(app, self.pts, self.win.script(), ent)
        app.select_entity(got)
        app.build_inspector()
        app.outline_note()
        app.log("%s: %d lamps. It always runs, a script cannot stop it." % (got.name, setup(got.script)["n"]))
        return [got]

    def draw(self):
        self.aim()


def draft(app):
    st = getattr(app, "stamp", None)
    return st if isinstance(st, PathDraw) else None


def running(app):
    st, out = draft(app), []
    for s in app.doc.snias:
        if not is_runway(s) or getattr(s, "hidden", False) or (st is not None and st.ent is s):
            continue
        row = row_of(app.doc, s)
        if row:
            out.append((s, row, setup(s.script)))
    if st is not None:
        st.aim()
        pts = st.shown()
        if pts:
            cfg = setup(st.win.script())
            row = lamps(pts, cfg["between"], cfg["back"], cfg["round"]) if len(pts) > 1 else pts
            cfg["n"] = len(row)
            out.append((None, row + [row[-1]], cfg))
    return out


FRAG = """
#version 110
varying vec3 p;
varying vec3 n;
uniform vec4 P;
uniform vec3 C;
uniform vec2 G;
void main() {
    vec3 m = normalize(n);
    vec3 d = P.xyz - p;
    float h = abs(dot(m, d));
    float r2 = P.w * P.w;
    float cr = r2 - h * h;
    if (cr <= 0.0) discard;
    float e = max(dot(d, d) - h * h, 0.0) / cr;
    if (e >= 1.0) discard;
    float k = pow(1.0 / 255.0, h * h / r2) * (0.5 + 0.5 * cos(3.14159265 * sqrt(e)));
    gl_FragColor = vec4(C * k * G.x, 1.0);
}
"""
PASSES = ((GL.GL_DST_COLOR, 1.0), (GL.GL_DST_COLOR, 0.5), (GL.GL_ONE, 0.7))


def program(view):
    got = getattr(view, "_runway_prog", None)
    if got is not None:
        return got
    import wr_litview as LV
    view._runway_prog = 0
    try:
        prog = GL.glCreateProgram()
        for kind, text in ((GL.GL_VERTEX_SHADER, LV.VERT), (GL.GL_FRAGMENT_SHADER, FRAG)):
            sh = GL.glCreateShader(kind)
            GL.glShaderSource(sh, text.strip())
            GL.glCompileShader(sh)
            if not GL.glGetShaderiv(sh, GL.GL_COMPILE_STATUS):
                raise RuntimeError(GL.glGetShaderInfoLog(sh))
            GL.glAttachShader(prog, sh)
        GL.glLinkProgram(prog)
        if not GL.glGetProgramiv(prog, GL.GL_LINK_STATUS):
            raise RuntimeError(GL.glGetProgramInfoLog(prog))
        view._runway_at = {k: GL.glGetUniformLocation(prog, k) for k in ("P", "C", "G")}
        view._runway_prog = prog
    except Exception as ex:
        view.app.log("The running lights are shown without their light on the walls: %s" % str(ex)[:120])
    return view._runway_prog


def light_pass(view):
    app = view.app
    view._runways = ()
    if getattr(view, "dn_shot", None):
        return
    if draft(app) is None and not any(is_runway(s) for s in app.doc.snias):
        return
    view._runways = running(app)
    if not getattr(app, "fx_animate", False) or not hasattr(view, "_lit_mesh") or not program(view):
        return
    t = float(getattr(app, "fx_time", 0.0))
    eye, lit = view.cam.eye(), []
    for _s, row, cfg in view._runways:
        p, k = now(row, cfg, t)
        r = cfg["radius"] * k
        if r > 0.05 and math.dist(p, eye) < 4600.0 * 0.1 * max(r, 0.1):
            lit.append((p, r, cfg["rgb"]))
    if not lit:
        return
    buf, n = view._lit_mesh(app.doc)
    if not n:
        return
    view._gstate(lighting=False, cull=False, blend=True, alpha_test=False)
    GL.glDisable(GL.GL_TEXTURE_2D)
    GL.glDisable(GL.GL_CULL_FACE)
    GL.glEnable(GL.GL_BLEND)
    GL.glDepthMask(GL.GL_FALSE)
    GL.glDepthFunc(GL.GL_EQUAL)
    GL.glUseProgram(view._runway_prog)
    at = view._runway_at
    try:
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, buf)
        GL.glEnableClientState(GL.GL_VERTEX_ARRAY)
        GL.glEnableClientState(GL.GL_NORMAL_ARRAY)
        GL.glVertexPointer(3, GL.GL_FLOAT, 24, None)
        GL.glNormalPointer(GL.GL_FLOAT, 24, GL.GLvoidp(12))
        for p, r, rgb in lit:
            GL.glUniform4f(at["P"], p[0], p[1], p[2], r)
            GL.glUniform3f(at["C"], *(c / 255.0 for c in rgb))
            for src, gain in PASSES:
                GL.glBlendFunc(src, GL.GL_ONE)
                GL.glUniform2f(at["G"], gain, 0.0)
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
        view._gstate_reset()


def in_sight(view, p):
    s = view._project(*p)
    w, h = view.winfo_width(), view.winfo_height()
    if s is None or not (0 <= s[0] < w and 0 <= s[1] < h):
        return None
    m = np.array(GL.glGetDoublev(GL.GL_MODELVIEW_MATRIX)).reshape(4, 4) @ np.array(
        GL.glGetDoublev(GL.GL_PROJECTION_MATRIX)).reshape(4, 4)
    c = np.array(tuple(p) + (1.0,)) @ m
    if c[3] <= 1e-6:
        return None
    z = (c[2] / c[3]) * 0.5 + 0.5
    got = GL.glReadPixels(int(s[0]), int(h - 1 - s[1]), 1, 1, GL.GL_DEPTH_COMPONENT, GL.GL_FLOAT)
    return s if z <= float(np.asarray(got).reshape(-1)[0]) + 1e-5 else None


def glow_pass(view):
    rows = getattr(view, "_runways", ())
    if not rows:
        return
    app = view.app
    st = draft(app)
    picked = set(id(e) for e in app.selected_entities())
    t = float(getattr(app, "fx_time", 0.0))
    moving = getattr(app, "fx_animate", False)
    sprites = []
    if moving:
        for _s, row, cfg in rows:
            p, k = now(row, cfg, t)
            s = in_sight(view, p)
            far = math.dist(p, view.cam.eye())
            if s is not None and far <= 160.0:
                near = 1.0 if far < 80.0 else 1.0 - 0.95 * (far - 80.0) / 80.0
                sprites.append((p, cfg["size"] * near, [c / 255.0 * k for c in cfg["glow"]], cfg["tex"]))
    GL.glDisable(GL.GL_LIGHTING)
    GL.glDisable(GL.GL_CULL_FACE)
    GL.glDisable(GL.GL_TEXTURE_2D)
    GL.glDisable(GL.GL_DEPTH_TEST)
    GL.glDepthMask(GL.GL_FALSE)
    GL.glEnable(GL.GL_BLEND)
    GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
    lines = getattr(app, "show_snias", True)
    for s, row, cfg in rows:
        on = s is None or id(s) in picked or any(id(a) in picked for a in app.doc.actor_meshes_for(s))
        if not lines and not on:
            continue
        col = (0.35, 1.0, 0.6) if s is None else (1.0, 0.75, 0.3)
        GL.glLineWidth(2.0 if on else 1.0)
        GL.glColor4f(*(col + (0.9 if on else 0.35,)))
        GL.glBegin(GL.GL_LINE_STRIP)
        for p in row:
            GL.glVertex3f(*p)
        GL.glEnd()
        GL.glPointSize(5.0 if on else 3.0)
        GL.glBegin(GL.GL_POINTS)
        for p in row:
            GL.glVertex3f(*p)
        GL.glEnd()
    if st is not None:
        GL.glPointSize(11.0)
        GL.glBegin(GL.GL_POINTS)
        pts = st.shown()
        for i, p in enumerate(pts):
            hot = i == st.held or i == st["on"]
            GL.glColor4f(*((1.0, 1.0, 1.0, 1.0) if hot else (1.0, 0.85, 0.3, 1.0) if i == 0 else (0.35, 1.0, 0.6, 1.0)))
            GL.glVertex3f(*p)
        GL.glEnd()
    GL.glPointSize(1.0)
    GL.glLineWidth(1.0)
    if sprites:
        mv = np.array(GL.glGetFloatv(GL.GL_MODELVIEW_MATRIX)).reshape(-1)
        R, U = mv[[0, 4, 8]], mv[[1, 5, 9]]
        GL.glEnable(GL.GL_TEXTURE_2D)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE)
        eye = np.array(view.cam.eye())
        f = np.array(view.cam.focus) - eye
        f = f / max(1e-9, math.sqrt(float(f @ f)))
        wide = math.tan(math.radians(view.cam.fov) * 0.5) * view.winfo_width() / max(1.0, view.winfo_height())
        for p, size, rgb, name in sprites:
            tex = view._gl_texture_for(name)
            GL.glBindTexture(GL.GL_TEXTURE_2D, tex or view._particle_fallback_tex())
            w = float(GL.glGetTexLevelParameteriv(GL.GL_TEXTURE_2D, 0, GL.GL_TEXTURE_WIDTH))
            h = float(GL.glGetTexLevelParameteriv(GL.GL_TEXTURE_2D, 0, GL.GL_TEXTURE_HEIGHT))
            side = w / h if w and h else 1.0
            GL.glBegin(GL.GL_QUADS)
            half = size * wide * float((np.array(p) - eye) @ f)
            GL.glColor4f(rgb[0], rgb[1], rgb[2], 1.0)
            for u, v in ((0, 0), (1, 0), (1, 1), (0, 1)):
                GL.glTexCoord2f(u, v)
                GL.glVertex3f(*(np.array(p) + R * half * side * (u * 2 - 1) + U * half * (1 - v * 2)))
            GL.glEnd()
        GL.glDisable(GL.GL_TEXTURE_2D)
    GL.glColor4f(1.0, 1.0, 1.0, 1.0)
    GL.glDepthMask(GL.GL_TRUE)
    GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
    GL.glDisable(GL.GL_BLEND)
    GL.glEnable(GL.GL_DEPTH_TEST)
    view._gstate_reset()


class RunwayWindow(tk.Toplevel):

    def __init__(self, app):
        from wr_lgedit import THEME
        super().__init__(app.root)
        self.app, self.T = app, THEME
        self.title("Running lights")
        self.configure(bg=THEME["bg_panel"])
        self.transient(app.root)
        self.resizable(False, False)
        self.ent, self.seen, self.listed, self.busy = None, None, None, False
        self.base, self.last, self.later, self.building = LAST["script"], (None, 0.0), None, True
        self.todo = None
        f = ttk.Frame(self)
        f.pack(padx=10, pady=10)
        left = ttk.Frame(f)
        left.grid(row=0, column=0, sticky="n")
        ttk.Label(left, text="In this level (click to change)").pack(anchor="w")
        self.mine = ttk.Treeview(left, show="tree", selectmode="browse", height=12)
        self.mine.column("#0", width=190)
        self.mine.pack()
        self.mine.bind("<<TreeviewSelect>>", lambda _e: self.picked())
        g = self.side = ttk.Frame(f)
        g.grid(row=0, column=1, sticky="n", padx=(12, 0))
        g.columnconfigure(1, weight=1)
        self.head = ttk.Label(g, text="")
        self.head.grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(g, text="A light that jumps from lamp to lamp and flashes at each one. Click where the lamps go, on "
                  "floors, walls or ceilings.", wraplength=370, justify="left", foreground=THEME["fg_dim"]).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(2, 8))
        self.v, self.wid = {}, {}
        for key, label, pick in (("time", "Seconds at each lamp", None), ("between", "Extra lamps between two points", None),
                                 ("round", "Between the points", (STRAIGHT, ROUND)), ("way", "It runs", (ONCE, BACK)),
                                 ("rgb", "Colour", None), ("radius", "How far it lights (metres)", None),
                                 ("size", "Size of the glow (1 = whole screen)", None),
                                 ("tex", "The glow looks", tuple(a for a, _b in LOOKS)),
                                 ("circles", "Circles of a camera lens", ("no", "yes")),
                                 ("lift", "Distance from the surface (metres)", None)):
            r = len(self.v) + 2
            var = self.v[key] = tk.StringVar()
            ttk.Label(g, text=label).grid(row=r, column=0, sticky="w", pady=2)
            if key == "rgb":
                e = tk.Button(g, width=8, relief="flat", command=self.colour)
                e.grid(row=r, column=1, sticky="w", padx=(10, 0), pady=2)
            elif pick:
                e = ttk.Combobox(g, textvariable=var, values=pick, width=34 if key == "way" else 20, state="readonly")
                e.grid(row=r, column=1, sticky="w", padx=(10, 0), pady=2)
            else:
                e = ttk.Entry(g, textvariable=var, width=10)
                e.grid(row=r, column=1, sticky="w", padx=(10, 0), pady=2)
            self.wid[key] = e
            var.trace_add("write", lambda *_a, k=key: self.changed(k))
        self.note = ttk.Label(g, text="", wraplength=370, justify="left", foreground=THEME["fg_dim"])
        self.note.grid(row=20, column=0, columnspan=2, sticky="w", pady=(8, 0))
        b = ttk.Frame(g)
        b.grid(row=21, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self.go = ttk.Button(b, text="", command=self.start)
        self.go.pack(side="left")
        self.edit = ttk.Button(b, text="Change its points", command=self.change)
        self.edit.pack(side="left", padx=(6, 0))
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _e: self.app.stamp.key("escape") if draft(self.app) else self.close())
        self.bind("<Return>", lambda _e: self.app.stamp.finish() if draft(self.app) else None)
        self.moving = not getattr(app, "fx_animate", False)
        if self.moving:
            app._toggle_fx_anim()
        self.show(None)
        self.watch()

    def close(self):
        self.flush()
        if draft(self.app):
            self.app.stamp_stop()
        self.app._runway_win = None
        if self.moving and getattr(self.app, "fx_animate", False):
            self.app._toggle_fx_anim()
        self.destroy()
        self.app.vp.request_redraw()

    def alive(self):
        return self.ent if any(s is self.ent for s in self.app.doc.snias) else None

    def chosen(self):
        e = self.app.selection
        if isinstance(e, core.EdActorMesh):
            name = getattr(e, "inst_name", None) or e.actor
            e = next((s for s in self.app.doc.snias if s.name == name), None)
        return e if is_runway(e) and any(s is e for s in self.app.doc.snias) else None

    def watch(self):
        if not self.winfo_exists():
            return
        e = self.chosen()
        mark = (id(e), e.script) if e is not None else None
        if mark != self.seen and not draft(self.app):
            self.flush()
            self.seen = mark
            self.show(e)
        rows = tuple(s.name for s in self.app.doc.snias if is_runway(s))
        if rows != self.listed:
            self.listed = rows
            self.busy = True
            self.mine.delete(*self.mine.get_children())
            for i, name in enumerate(rows):
                self.mine.insert("", "end", iid=str(i), text=name)
            self.notes()
        self.busy = True
        got = [str(i) for i, n in enumerate(rows) if self.ent is not None and n == self.ent.name][:1]
        if list(self.mine.selection()) != got:
            self.mine.selection_set(got)
        self.update_idletasks()
        self.after_idle(self.unbusy)
        self.after(300, self.watch)

    def unbusy(self):
        self.busy = False

    def picked(self):
        got = self.mine.selection()
        if self.busy or not got:
            return
        e = next((s for s in self.app.doc.snias if s.name == self.listed[int(got[0])]), None)
        if e is not None and e is not self.ent:
            if draft(self.app):
                self.app.stamp_stop()
            self.app.select_entity(e)
            self.app.vp.frame_selection()

    def show(self, e):
        self.ent = e
        self.base = e.script if e is not None else LAST["script"]
        c = setup(self.base)
        self.building = True
        for k, v in (("time", "%g" % c["time"]), ("between", "%d" % c["between"]), ("round", ROUND if c["round"] else STRAIGHT),
                     ("way", BACK if c["back"] else ONCE), ("rgb", "%d %d %d" % c["rgb"]), ("radius", "%g" % c["radius"]),
                     ("size", "%g" % c["size"]), ("tex", next((a for a, n in LOOKS if n == c["tex"]), c["tex"])), ("circles", "yes" if c["circles"] else "no"),
                     ("lift", self.v["lift"].get() or LAST["lift"])):
            if self.v[k].get() != v:
                self.v[k].set(v)
        self.building = False
        self.swatch()
        self.notes()

    def swatch(self):
        c = "#%02x%02x%02x" % tuple(int(x) for x in self.v["rgb"].get().split())
        self.wid["rgb"].configure(bg=c, activebackground=c)

    def colour(self):
        was = "#%02x%02x%02x" % tuple(int(x) for x in self.v["rgb"].get().split())
        got = colorchooser.askcolor(color=was, parent=self, title="Colour of the light")
        if got and got[0]:
            self.v["rgb"].set("%d %d %d" % tuple(int(x) for x in got[0]))
            self.swatch()

    def num(self, key, default, least=0.0, most=1e6):
        try:
            v = float(self.v[key].get().replace(",", "."))
            return max(least, min(most, v)) if math.isfinite(v) else default
        except ValueError:
            return default

    def script(self):
        was, s = setup(self.base), self.base
        rgb = self.v["rgb"].get()
        rows = [("RUNWAY_LIGHT", "timeOn", "%g" % self.num("time", was["time"], 0.02)),
                ("RUNWAY_LIGHT", "between", "%d" % int(self.num("between", was["between"], 0, 50))),
                ("RUNWAY_LIGHT", "back", "1" if self.v["way"].get() == BACK else "0"),
                ("RUNWAY_LIGHT", "round", "1" if self.v["round"].get() == ROUND else "0"),
                ("PTE_SHADER", "radius", "%g" % self.num("radius", was["radius"], 0.1, 100)),
                ("PTE_SHADER", "color", rgb.replace(" ", ", ")), ("SHINE", "isOn", "1"),
                ("SHINE", "size", "%g" % self.num("size", was["size"], 0.0, 3.0)), ("SHINE", "color", rgb.replace(" ", ", ")),
                ("SHINE", "texture", dict(LOOKS).get(self.v["tex"].get(), self.v["tex"].get())),
                ("FLARE", "isOn", "Yes" if self.v["circles"].get() == "yes" else "No")]
        for sec, key, val in rows:
            s = SND.set_key(s, sec, key, val)
        return s

    def changed(self, key):
        if self.building:
            return
        script, e = self.script(), self.alive()
        if e is None or draft(self.app):
            if e is None:
                LAST["script"], LAST["lift"] = script, self.v["lift"].get()
            self.base = script
            self.notes()
            self.app.vp.request_redraw()
            return
        if key == "lift":
            return
        t = time.time()
        if script != e.script:
            if self.last[0] != (id(e), key) or t - self.last[1] > 1.5:
                self.app.push_undo("running lights")
            self.last = ((id(e), key), t)
            old = setup(e.script)
            if key in ("between", "round", "way") and self.todo is None:
                self.todo = (e, unlamps(row_of(self.app.doc, e)[:-1], old["between"], old["back"]))
            e.script, e.edited = script, True
            self.base = script
            self.app.doc.dirty = True
            self.seen = (id(e), e.script)
            if self.later is not None:
                self.after_cancel(self.later)
            self.later = self.after(500, self.flush)
        self.notes()
        self.app.vp.request_redraw()

    def flush(self):
        if self.later is None:
            return
        self.after_cancel(self.later)
        self.later = None
        todo, self.todo = self.todo, None
        if todo is not None and any(s is todo[0] for s in self.app.doc.snias) and len(todo[1]) > 1:
            picked = self.ent is todo[0] and self.chosen() is todo[0]
            put(self.app, todo[1], todo[0].script, todo[0])
            if picked:
                self.app.select_entity(todo[0])
            self.base = todo[0].script
            self.seen = (id(todo[0]), todo[0].script)
        if self.ent is not None and self.app.selection is self.ent:
            self.app.build_inspector()
        self.notes()

    def start(self):
        if draft(self.app):
            self.app.stamp.finish()
            return
        self.flush()
        LAST["script"] = self.script()
        self.app.clear_selection()
        self.seen = None
        self.show(None)
        self.draw([], None)

    def change(self):
        self.flush()
        e = self.alive()
        row = row_of(self.app.doc, e) if e is not None else []
        if len(row) < 3:
            self.app.log("This one has no path of lamps the editor can read.")
            return
        c = setup(e.script)
        self.draw(unlamps(row[:-1], c["between"], c["back"]), e)

    def draw(self, pts, ent):
        if self.app.stamp:
            self.app.stamp_stop()
        self.app.stamp = PathDraw(self.app, self, pts, ent)
        self.app.vp.focus_set()
        self.app.log("Click where the lamps go. Click a lamp to pick it up, Backspace takes the last one back, Enter "
                     "finishes, Esc cancels.")
        self.tell(self.app.stamp)
        self.app.vp.request_redraw()

    def tell(self, st):
        if st is None:
            self.seen = None
        self.notes()

    def notes(self):
        st = draft(self.app)
        e = self.ent
        self.head.configure(text="Changing: " + e.name if e is not None else "New running light")
        self.go.configure(text="Done" if st else "Draw another one" if e is not None else "Click the lamps in the 3D view")
        self.edit.state(["!disabled"] if e is not None and not st else ["disabled"])
        c = setup(self.base)
        if st:
            n = len(lamps(st.pts, c["between"], c["back"], c["round"])) if len(st.pts) > 1 else len(st.pts)
        else:
            n = c["n"] if e is not None else 0
        text = "One round: %d lamps, %.1f seconds." % (n, n * self.num("time", c["time"], 0.02)) if n else ""
        if st:
            text += ("\n" if text else "") + "Click adds a lamp at the end. Click a lamp, then its new place, to move it " \
                "(Delete takes it out). Backspace: last one back. Enter: done. Esc: cancel."
        many = len(self.listed or ())
        if many > MOST:
            text += "\nThe game shows the glow of only %d at once, this level has %d." % (MOST, many)
        self.note.configure(text=text)


class RunwayMixin(object):

    _runway_win = None

    def runway_dialog(self):
        w = self._runway_win
        if w is None or not w.winfo_exists():
            w = self._runway_win = RunwayWindow(self)
        w.lift()
        return w
