import math

import wr_xform as X
import wr_editmode as EM
import wr_rotate as RO
import wr_hinge as HI
import wr_gridfit as GF

try:
    from OpenGL import GL
except Exception:
    GL = None

AXIS_COL = ((0.95, 0.25, 0.25), (0.35, 0.9, 0.35), (0.35, 0.55, 1.0), (0.2, 0.9, 1.0))
DOT_PX = 9.0
LINE_PX = 5.0
HOVER_COL = (1.0, 0.85, 0.2)
PICK_PX = 9.0
SIZE_PX = 95.0


def mode(app):
    if not getattr(app, "show_handles", True):
        return None
    t = getattr(app, "tool", "select")
    return t if t in ("move", "rotate", "scale") else None


def _targets(app):
    try:
        return X.collect(app)
    except Exception:
        return None


def _frame(vp):
    app = vp.app
    m = mode(app)
    if m is None:
        return None
    tg = _targets(app)
    if not tg:
        return None
    X.prepared(tg)
    piv = tg.pivot(m)
    L = vp._gizmo_len(piv[0], piv[1], piv[2], pixels=SIZE_PX)
    if not L:
        return None
    return m, tg, piv, L


def _rings(piv, L, axis, n=48):
    r = L * 0.85
    out = []
    for i in range(n + 1):
        a = 2.0 * math.pi * i / n
        c, s = math.cos(a) * r, math.sin(a) * r
        if axis == 0:
            out.append((piv[0], piv[1] + c, piv[2] + s))
        elif axis == 1:
            out.append((piv[0] + c, piv[1], piv[2] + s))
        else:
            out.append((piv[0] + c, piv[1] + s, piv[2]))
    return out


def _tilted(app):
    d = HI.edge_axis(app)
    return d if d and HI.world_axis(d) is None else None


def _ring(piv, L, d, n=48):
    side = X._unit(RO._cross(d, (0, 1, 0) if abs(d[1]) < 0.9 else (1, 0, 0)))
    up = RO._cross(d, side)
    r = L * 0.85
    return [tuple(piv[i] + (side[i] * math.cos(a) + up[i] * math.sin(a)) * r for i in range(3))
            for a in (2.0 * math.pi * j / n for j in range(n + 1))]


def _edge_marks(vp):
    out = []
    chosen = HI.picked_edge(vp.app)
    for i, (a, b) in enumerate(HI.edges(vp.app)):
        pa, pb, pm = vp._project(*a), vp._project(*b), vp._project(*HI.edge_mid((a, b)))
        if pa and pb and pm and (i == chosen or math.hypot(pb[0] - pa[0], pb[1] - pa[1]) > 16.0):
            out.append((i, a, b, pa, pb, pm))
    return out


def _middle(vp):
    ms = HI.turn_meshes(vp.app)
    if not ms or HI.spot_point(vp.app, ms) is None:
        return None
    lo, hi = HI._bounds(ms)
    return tuple((lo[k] + hi[k]) * 0.5 for k in range(3))


def _edge_hit(vp, sx, sy, dots):
    mid = _middle(vp) if dots else None
    ps = vp._project(*mid) if mid else None
    best = (math.hypot(sx - ps[0], sy - ps[1]), ("middle", None)) if ps else None
    for i, _a, _b, pa, pb, pm in _edge_marks(vp):
        d = math.hypot(sx - pm[0], sy - pm[1]) if dots else _seg_dist((sx, sy), pa, pb)
        if best is None or d < best[0]:
            best = (d, ("edge", i))
    return best[1] if best and best[0] <= (DOT_PX if dots else LINE_PX) else None


def _own(m, tg):
    if m == "move" and tg.grid is not None and GF.get(tg.grid):
        return GF.dirs(tg.grid), []
    ax = tg.frame() if m == "scale" else None
    return (ax, tg.flat(ax)) if ax else None


def _shapes(m, piv, L, tilted=None, own=None):
    shapes = []
    if m == "rotate" and tilted:
        shapes.append((("axis", 3), _ring(piv, L, tilted)))
    for k in range(3):
        tip = list(piv)
        tip[k] += L
        if own:
            if k in own[1]:
                continue
            tip = [piv[i] + own[0][k][i] * L for i in range(3)]
        if m == "rotate":
            shapes.append((("axis", k), _rings(piv, L, k)))
        else:
            shapes.append((("axis", k), [piv, tuple(tip)]))
    if m == "scale":
        c = L * 0.12
        sq = [(piv[0] - c, piv[1] - c, piv[2]), (piv[0] + c, piv[1] - c, piv[2]),
              (piv[0] + c, piv[1] + c, piv[2]), (piv[0] - c, piv[1] + c, piv[2]),
              (piv[0] - c, piv[1] - c, piv[2])]
        shapes.append((("uniform", None), sq))
    if m == "move":
        c = L * 0.18
        gx, gz = (own[0][0], own[0][2]) if own else ((1.0, 0.0, 0.0), (0.0, 0.0, 1.0))
        sq = [tuple(piv[i] + (gx[i] * a + gz[i] * b) * c for i in range(3))
              for a, b in ((0, 0), (1, 0), (1, 1), (0, 1), (0, 0))]
        shapes.append((("plane", None), sq))
    return shapes


def _seg_dist(p, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    t = 0.0 if l2 < 1e-9 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / l2))
    qx, qy = ax + dx * t, ay + dy * t
    return math.hypot(p[0] - qx, p[1] - qy)


def hit(vp, sx, sy):
    fr = _frame(vp)
    if fr is None:
        return None
    m, tg, piv, L = fr
    best = None
    if m == "rotate":
        dot = _edge_hit(vp, sx, sy, True)
        if dot:
            return dot
    for key, pts in _shapes(m, piv, L, _tilted(vp.app) if m == "rotate" else None, _own(m, tg)):
        sp = [vp._project(*p) for p in pts]
        for a, b in zip(sp, sp[1:]):
            if a is None or b is None:
                continue
            d = _seg_dist((sx, sy), a, b)
            if key[0] == "axis" and m != "rotate" and b is sp[-1]:
                d = min(d, math.hypot(sx - b[0], sy - b[1]) - 4.0)
            if d <= PICK_PX and (best is None or d < best[0]):
                best = (d, key)
        if key[0] in ("uniform", "plane"):
            xs = [p[0] for p in sp if p]
            ys = [p[1] for p in sp if p]
            if xs and min(xs) <= sx <= max(xs) and min(ys) <= sy <= max(ys):
                best = (0.0, key)
    if best is None and m == "rotate":
        return _edge_hit(vp, sx, sy, False)
    return best[1] if best else None


def hover(vp, sx, sy):
    if getattr(vp, "_modal", None):
        return
    h = hit(vp, sx, sy)
    if h != getattr(vp, "_handle_hover", None):
        vp._handle_hover = h
        vp.request_redraw()


def start_drag(vp, sx, sy, shift=False, ctrl=False):
    h = hit(vp, sx, sy)
    if h is None:
        return False
    app = vp.app
    m = mode(app)
    tg = _targets(app)
    if not tg:
        return False
    kind, k = h
    axis_vec = None
    if kind == "middle":
        HI.pick_edge(app, None)
        return True
    if kind == "edge":
        HI.pick_edge(app, k)
        axis_vec = HI.edge_axis(app)
    axis = k if kind == "axis" else None
    if m == "rotate" and axis == 3:
        axis_vec = _tilted(app)
        app.set_rot_axis("edge")
    elif m == "rotate" and axis is not None:
        v = [0.0, 0.0, 0.0]
        v[axis] = 1.0
        axis_vec = tuple(v)
        app.set_rot_axis("xyz"[axis])
    flat = None
    if getattr(app, "face_mode", False) or getattr(app, "vert_mode", False):
        flat = app._em_flat_after(tg.items[0]["obj"], None)
    EM.vp_modal_start(vp, m, tg, axis=axis if m != "rotate" else None, axis_vec=axis_vec, after=flat,
                      label=m, start=(sx, sy), quiet=True,
                      begin=lambda: X.begin(app, tg, m))
    md = vp._modal
    md["handle"] = h
    if kind == "plane":
        md["plane"] = True
    md["fine"], md["snap"] = bool(shift), bool(ctrl)
    return True


def drag(vp, sx, sy, shift=False, ctrl=False):
    md = getattr(vp, "_modal", None)
    if not md:
        return
    md["fine"], md["snap"] = bool(shift), bool(ctrl)
    if md.get("plane"):
        _plane_drag(vp, md, sx, sy)
        return
    EM.vp_modal_motion(vp, sx, sy)


def _plane_drag(vp, md, sx, sy):
    if not EM.modal_moved(md, sx, sy):
        return
    piv = md["pivot"]
    ex = vp.cam.eye()

    def ground(x, y):
        fwd, right, up = vp.cam.basis()
        w, h = max(1, vp.winfo_width()), max(1, vp.winfo_height())
        t = math.tan(math.radians(vp.cam.fov) * 0.5)
        nx = (2.0 * x / w - 1.0) * t * (w / float(h))
        ny = (1.0 - 2.0 * y / h) * t
        d = tuple(fwd[i] + right[i] * nx + up[i] * ny for i in range(3))
        if abs(d[1]) < 1e-6:
            return None
        s = (piv[1] - ex[1]) / d[1]
        if s <= 0:
            return None
        return (ex[0] + d[0] * s, piv[1], ex[2] + d[2] * s)
    a = ground(*md["start"])
    b = ground(sx, sy)
    if a is None or b is None:
        return
    amt = [b[0] - a[0], 0.0, b[2] - a[2]]
    if md["fine"]:
        amt = [c * 0.1 for c in amt]
    if EM._grid_on(vp, md):
        step = EM._snap_step(vp)
        amt = list(GF.snap_move(vp.app, md["anchor"], amt, step, (0, 2)))
    md["amount"] = "%.2f 0 %.2f" % (amt[0], amt[2])
    md["targets"].apply("move", piv, tuple(amt))
    vp.drop_object_lists([it["obj"] for it in md["targets"].items])
    vp.request_redraw()


def end_drag(vp):
    md = getattr(vp, "_modal", None)
    if not md:
        return
    if not md["moved"]:
        vp._modal = None
        vp.request_redraw()
        return
    EM.vp_modal_end(vp, True)


def draw_gl(vp):
    if GL is None:
        return
    fr = _frame(vp)
    if fr is None:
        return
    m, tg, piv, L = fr
    md = getattr(vp, "_modal", None)
    active = md.get("handle") if md else getattr(vp, "_handle_hover", None)
    try:
        GL.glDisable(GL.GL_LIGHTING)
        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glDisable(GL.GL_DEPTH_TEST)
        GL.glDisable(GL.GL_CULL_FACE)
        GL.glLineWidth(3.0)
        tilted = _tilted(vp.app) if m == "rotate" else None
        shapes = _shapes(m, piv, L, tilted, _own(m, tg))
        picked = "xyz".find(getattr(vp.app, "rot_axis", "y"))
        if picked < 0:
            picked = 3 if tilted else 1
        if m == "rotate":
            _edges_gl(vp, active, L)
        for key, pts in shapes:
            if m == "rotate":
                GL.glLineWidth(4.5 if key[1] == picked else 2.0)
            col = HOVER_COL if key == active else (AXIS_COL[key[1]] if key[0] == "axis" else (0.9, 0.9, 0.9))
            GL.glColor3f(*col)
            GL.glBegin(GL.GL_LINE_STRIP)
            for p in pts:
                GL.glVertex3f(*p)
            GL.glEnd()
            if key[0] == "axis" and m != "rotate":
                tip = pts[-1]
                k = key[1]
                if m == "move":
                    GL.glPushMatrix()
                    GL.glTranslatef(*tip)
                    GL.glRotatef(-GF.angle_of(vp.app), 0.0, 1.0, 0.0)
                    _cone((0.0, 0.0, 0.0), k, L * 0.16, L * 0.06)
                    GL.glPopMatrix()
                else:
                    _cube(tip, L * 0.06)
        if m == "rotate":
            RO.marks_gl(vp, piv, L, shapes, active, AXIS_COL)
        GL.glLineWidth(1.0)
    finally:
        GL.glEnable(GL.GL_DEPTH_TEST)


def _edges_gl(vp, active, L):
    chosen = HI.picked_edge(vp.app)
    marks = [] if getattr(vp, "_modal", None) else _edge_marks(vp)
    GL.glBegin(GL.GL_LINES)
    for i, a, b, _pa, _pb, _pm in marks:
        if ("edge", i) == active and i != chosen:
            GL.glColor3f(*HOVER_COL)
            GL.glVertex3f(*a)
            GL.glVertex3f(*b)
    got = HI.spot_now(vp.app, HI.turn_meshes(vp.app))
    if got and got[1]:
        p, d = got
        size = max([math.dist(*e) for e in HI.edges(vp.app)] or [L])
        GL.glColor3f(*AXIS_COL[3])
        GL.glVertex3f(*(p[k] - d[k] * size for k in range(3)))
        GL.glVertex3f(*(p[k] + d[k] * size for k in range(3)))
    GL.glEnd()
    mid = None if getattr(vp, "_modal", None) else _middle(vp)
    for size, shade in ((10.0, None), (7.0, 1.0)):
        GL.glPointSize(size)
        GL.glBegin(GL.GL_POINTS)
        for key, p in [(("edge", i), HI.edge_mid((a, b))) for i, a, b, _x, _y, _z in marks] + (
                [(("middle", None), mid)] if mid else []):
            col = HOVER_COL if key == active else AXIS_COL[3] if key == ("edge", chosen) else (0.95, 0.95, 0.95)
            GL.glColor3f(*(col if shade else (0.0, 0.0, 0.0)))
            GL.glVertex3f(*p)
        GL.glEnd()
    GL.glPointSize(1.0)


def _cone(tip, k, length, radius, n=12):
    base = list(tip)
    end = list(tip)
    end[k] += length
    GL.glBegin(GL.GL_TRIANGLES)
    for i in range(n):
        pts = []
        for a in (2.0 * math.pi * i / n, 2.0 * math.pi * (i + 1) / n):
            p = list(base)
            o1, o2 = [j for j in range(3) if j != k]
            p[o1] += math.cos(a) * radius
            p[o2] += math.sin(a) * radius
            pts.append(p)
        GL.glVertex3f(*end)
        GL.glVertex3f(*pts[0])
        GL.glVertex3f(*pts[1])
        GL.glVertex3f(*base)
        GL.glVertex3f(*pts[1])
        GL.glVertex3f(*pts[0])
    GL.glEnd()


def _cube(c, h):
    x0, x1, y0, y1, z0, z1 = c[0] - h, c[0] + h, c[1] - h, c[1] + h, c[2] - h, c[2] + h
    q = [((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)),
         ((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)),
         ((x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1)),
         ((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)),
         ((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)),
         ((x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1))]
    GL.glBegin(GL.GL_QUADS)
    for f in q:
        for p in f:
            GL.glVertex3f(*p)
    GL.glEnd()
