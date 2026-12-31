import numpy as np

import wr_lgedit_core as core

try:
    from OpenGL import GL
except Exception:
    GL = None

TINT = 0.13
HIDDEN = 0.28
WIDTH = 2.5


def _stamp(o, verts):
    n = len(verts)
    ids = range(n) if n <= 200 else range(0, n, max(1, n // 64))
    return id(o), id(verts), n, len(o.faces), hash(tuple(tuple(verts[i]) for i in ids))


def _parts(o, verts):
    v = np.array(verts, dtype=np.float64).reshape(-1, 3)
    f = np.array([x[:3] for x in o.faces], dtype=np.int64).reshape(-1, 3)
    f = f[((f >= 0) & (f < len(v))).all(axis=1)]
    if not len(f):
        return None
    _u, weld = np.unique(np.round(v, 3), axis=0, return_inverse=True)
    weld = weld.reshape(-1)
    t = v[f]
    nrm = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    size = np.linalg.norm(nrm, axis=1)
    ok = size > 1e-12
    f, t, nrm = f[ok], t[ok], nrm[ok] / size[ok][:, None]
    if not len(f):
        return None
    pairs = np.sort(np.concatenate([weld[f[:, [0, 1]]], weld[f[:, [1, 2]]], weld[f[:, [2, 0]]]]), axis=1)
    ends = np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
    face = np.tile(np.arange(len(f)), 3)
    code = pairs[:, 0] * (int(weld.max()) + 1) + pairs[:, 1]
    order = np.argsort(code, kind="stable")
    code, ends, face = code[order], ends[order], face[order]
    first = np.flatnonzero(np.r_[True, code[1:] != code[:-1]])
    count = np.diff(np.r_[first, len(code)])
    second = np.where(count > 1, first + 1, first)
    a, b = nrm[face[first]], nrm[face[second]]
    always = (count != 2) | ((a * b).sum(axis=1) < 0.85)
    return t.reshape(-1, 3).astype(np.float32), ends[first], a, b, always


def _draw(mode, pts):
    GL.glVertexPointer(3, GL.GL_FLOAT, 0, np.ascontiguousarray(pts, dtype=np.float32))
    GL.glDrawArrays(mode, 0, len(pts))


def outline(view, colour, with_helpers):
    app = view.app
    items = []
    for o in app.selected or []:
        if not isinstance(o, (core.EdObject, core.EdActorMesh)) or not o.verts or not o.faces:
            continue
        if isinstance(o, core.EdActorMesh):
            if getattr(o, "fx_hidden", False) or not getattr(app, "show_actors", True):
                continue
            items.append((o, view._billboard_verts(o) or o.verts))
        elif not o.is_domain and (with_helpers or not getattr(o, "helper", False)):
            items.append((o, o.verts))
    if not items:
        view._sel_shape = None
        return
    key = [_stamp(o, v) for o, v in items]
    got = getattr(view, "_sel_shape", None)
    if got is None or got[0] != key:
        rows = [p for p in (_parts(o, v) for o, v in items) if p is not None]
        got = view._sel_shape = (key, [np.concatenate(c) for c in zip(*rows)] if rows else None)
    if got[1] is None:
        return
    tris, ends, a, b, always = got[1]
    way = np.array(view.cam.eye()) - ends[:, 0]
    rim = ((a * way).sum(axis=1) > 0) != ((b * way).sum(axis=1) > 0)
    lines = ends[always | rim].reshape(-1, 3)
    GL.glDisable(GL.GL_LIGHTING)
    GL.glDisable(GL.GL_TEXTURE_2D)
    GL.glDisable(GL.GL_CULL_FACE)
    GL.glDisable(GL.GL_ALPHA_TEST)
    GL.glEnable(GL.GL_BLEND)
    GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
    GL.glDepthMask(GL.GL_FALSE)
    GL.glEnableClientState(GL.GL_VERTEX_ARRAY)
    try:
        GL.glDepthFunc(GL.GL_LEQUAL)
        GL.glDepthRange(0.0, 0.99995)
        GL.glColor4f(colour[0], colour[1], colour[2], TINT)
        _draw(GL.GL_TRIANGLES, tris)
        if len(lines):
            GL.glLineWidth(WIDTH)
            GL.glColor4f(colour[0], colour[1], colour[2], 1.0)
            _draw(GL.GL_LINES, lines)
            GL.glDepthFunc(GL.GL_GREATER)
            GL.glLineWidth(1.0)
            GL.glColor4f(colour[0], colour[1], colour[2], HIDDEN)
            _draw(GL.GL_LINES, lines)
    finally:
        GL.glDisableClientState(GL.GL_VERTEX_ARRAY)
        GL.glDepthRange(0.0, 1.0)
        GL.glDepthFunc(GL.GL_LESS)
        GL.glDepthMask(GL.GL_TRUE)
        GL.glDisable(GL.GL_BLEND)
        GL.glLineWidth(1.0)
        GL.glColor3f(1.0, 1.0, 1.0)
        view._gstate_reset()