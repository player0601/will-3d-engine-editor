import math

import wr_lgedit_core as core
import wr_xform as X

try:
    from OpenGL import GL
except Exception:
    GL = None

NAMES = "XYZE"
STROKES = {
    "X": ((0, 0, 1, 2), (0, 2, 1, 0)), "Y": ((0, 2, .5, 1), (1, 2, .5, 1), (.5, 1, .5, 0)),
    "Z": ((0, 2, 1, 2), (1, 2, 0, 0), (0, 0, 1, 0)), "-": ((0, 1, 1, 1),), "E": ((0, 0, 0, 2), (0, 2, 1, 2), (0, 1, .8, 1), (0, 0, 1, 0)), ".": ((.4, 0, .6, 0), (.4, .15, .6, .15)),
}
SEGS = ((0, 2, 1, 2), (1, 2, 1, 1), (1, 1, 1, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 2, 0, 1), (0, 1, 1, 1))
for _d, _on in zip("0123456789", ("012345", "12", "01346", "01236", "1256", "02356", "023456", "012", "0123456", "012356")):
    STROKES[_d] = tuple(SEGS[int(i)] for i in _on)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _arm(vp, pivot, axis, mx, my):
    hit = None
    eye, ray = vp._screen_ray(mx, my)
    den = _dot(ray, axis)
    if abs(den) > 1e-6:
        t = _dot(_sub(pivot, eye), axis) / den
        if t > 0:
            hit = tuple(eye[i] + ray[i] * t for i in range(3))
    if hit is None:
        return None
    v = _sub(hit, pivot)
    n = math.sqrt(_dot(v, v))
    return tuple(c / n for c in v) if n > 1e-6 else None


def turn(vp, md, axis, mx, my):
    pivot = md["pivot"]
    key = (tuple(axis), tuple(md["start"]))
    st = md.get("turning")
    if st is None or st["key"] != key:
        look = _sub(pivot, vp.cam.eye())
        n = math.sqrt(_dot(look, look)) or 1.0
        flat = abs(_dot(look, axis)) / n > 0.3
        first = _arm(vp, pivot, axis, *md["start"]) if flat else None
        st = md["turning"] = dict(key=key, first=first, last=0.0, total=0.0, slide=None)
        if first is None:
            side = _cross(axis, look)
            ls = math.sqrt(_dot(side, side)) or 1.0
            reach = vp._gizmo_len(pivot[0], pivot[1], pivot[2], pixels=80.0) or 1.0
            near = _cross(side, axis)
            front = -1.0 if _dot(near, look) > 0 else 1.0
            tip = tuple(pivot[i] + side[i] / ls * reach * front for i in range(3))
            a, b = vp._project(*pivot), vp._project(*tip)
            if a and b and math.hypot(b[0] - a[0], b[1] - a[1]) > 1.0:
                st["slide"] = (b[0] - a[0], b[1] - a[1])
    if st["first"] is not None:
        arm = _arm(vp, pivot, axis, mx, my)
        if arm is not None:
            now = math.atan2(_dot(_cross(st["first"], arm), axis), _dot(st["first"], arm))
            step = (now - st["last"] + math.pi) % (2 * math.pi) - math.pi
            st["total"] += step
            st["last"] = now
        return st["total"]
    dx, dy = st["slide"] or (80.0, 0.0)
    return ((mx - md["start"][0]) * dx + (my - md["start"][1]) * dy) / (dx * dx + dy * dy)


def text_gl(vp, at, text, size):
    _f, right, up = vp.cam.basis()
    GL.glBegin(GL.GL_LINES)
    for k, ch in enumerate(text):
        for x0, y0, x1, y1 in STROKES.get(ch, ()):
            for x, y in ((x0, y0), (x1, y1)):
                x, y = (x + k * 1.6) * size, y * size
                GL.glVertex3f(*(at[i] + right[i] * x + up[i] * y for i in range(3)))
    GL.glEnd()


def marks_gl(vp, pivot, length, rings, active, colours):
    eye = vp.cam.eye()
    size = length * 0.055
    for key, pts in rings:
        best = min(pts, key=lambda p: _dot(_sub(p, eye), _sub(p, eye)))
        k = key[1]
        spot = tuple(pivot[i] + (best[i] - pivot[i]) * 1.14 for i in range(3))
        GL.glColor3f(*((1.0, 0.85, 0.2) if key == active else colours[k]))
        GL.glLineWidth(2.0)
        text_gl(vp, spot, NAMES[k], size)
    md = getattr(vp, "_modal", None)
    got = (md or {}).get("turned")
    if not got:
        return
    angle, axis = got
    st = md.get("turning") or {}
    first = st.get("first")
    if first is None:
        first = next((v for v in (_cross(axis, (0, 1, 0)), _cross(axis, (1, 0, 0))) if _dot(v, v) > 0.1))
        n = math.sqrt(_dot(first, first))
        first = tuple(c / n for c in first)
    GL.glEnable(GL.GL_BLEND)
    GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
    GL.glColor4f(1.0, 0.85, 0.2, 0.3)
    GL.glBegin(GL.GL_TRIANGLE_FAN)
    GL.glVertex3f(*pivot)
    n = max(2, int(abs(math.degrees(angle)) / 5) + 1)
    for i in range(n + 1):
        a = max(-2 * math.pi, min(2 * math.pi, angle)) * i / n
        v = X._rotv(first, axis, math.cos(a), math.sin(a))
        GL.glVertex3f(*(pivot[j] + v[j] * length * 0.85 for j in range(3)))
    GL.glEnd()
    GL.glColor3f(1.0, 0.95, 0.6)
    GL.glLineWidth(2.0)
    up = vp.cam.basis()[2]
    text_gl(vp, tuple(pivot[i] + up[i] * length * 1.05 for i in range(3)), "%.1f" % math.degrees(angle), size * 1.3)


class RotateMixin(object):

    def _turn_done(self, tg):
        self.vp.drop_object_lists([it["obj"] for it in tg.items])
        self._em_changed(None, None, also=[it["obj"] for it in tg.items])
        self.doc.dirty = True
        self.after_transform()
        self.fire_autokey()
        self.vp.request_redraw()

    def straighten_selected(self):
        tg = X.collect(self)
        tg.items = [it for it in tg.items if it["kind"] == "snia"]
        if not tg:
            return
        X.begin(self, tg, "straighten")
        for it in tg.items:
            it["obj"].rot = core.EdSnia.IDENTITY
            it["obj"].edited = True
        self._turn_done(tg)
        self.log("Rotation set back to zero.")

    def rot_key(self, tok):
        if getattr(self, "tool", "") != "rotate" or tok not in ("x", "y", "z"):
            return False
        self.set_rot_axis(tok)
        self.vp.request_redraw()
        return True
