import glob
import os
import re
import time

import numpy as np

import wr_parts as PT

LIGHT = np.array([0.35, 0.65, 0.67])
_seen = {"at": 0.0, "key": None, "items": {}}


def stem(name):
    return re.sub(r"[\d_]+$", "", (name or "").lower())


def _read(path):
    pf = PT.load_prefab(path)
    if not pf.get("shown") or pf.get("models") or pf.get("snias"):
        return None
    doms = [o for o in pf["objects"] if "&dom" in o["name"].lower() and len(o["verts"]) >= 4]
    if not doms:
        return None
    box = next((o for o in doms if o.get("script")), doms[0])
    tint, tris, cols = pf.get("tint") or {}, [], []
    for m in pf["shown"]:
        for f in m["faces"]:
            if max(f) < len(m["verts"]):
                tris.append([m["verts"][i] for i in f[:3]])
                cols.append(tint.get(m["tex"], (150, 150, 150)))
    if not tris:
        return None
    P = np.array(tris, dtype=float)
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    ln = np.linalg.norm(n, axis=1)
    ln[ln == 0] = 1
    lit = 0.5 + 0.5 * np.abs((n / ln[:, None]) @ LIGHT)
    C = np.clip(np.array(cols, dtype=float) / 255.0 * lit[:, None], 0, 1)
    return stem(box["name"]), {"box": np.array(box["verts"], dtype=float), "tris": P, "cols": C}


def models(folder=None):
    now = time.time()
    if folder is None and now - _seen["at"] < 2.0:
        return _seen["items"]
    files = sorted(glob.glob(os.path.join(folder or PT.FOLDER, "*" + PT.EXT)))
    key = []
    for p in files:
        try:
            key.append((p, os.path.getmtime(p)))
        except OSError:
            pass
    _seen["at"] = now
    if key != _seen["key"]:
        items = {}
        for p, _t in key:
            try:
                got = _read(p)
            except Exception:
                continue
            if got:
                items.setdefault(*got)
        _seen["key"], _seen["items"] = key, items
    return _seen["items"]


def fit(box, verts):
    v = np.array(verts, dtype=float)
    if v.shape != box.shape:
        return None
    A = np.hstack([box, np.ones((len(box), 1))])
    X = np.linalg.lstsq(A, v, rcond=None)[0]
    size = max(float(np.ptp(v, axis=0).max()), 1e-6)
    if np.abs(A @ X - v).max() > 0.03 * size:
        return None
    M = np.eye(4)
    M[:, :3] = X
    return M


def _list(view, GL, m):
    keep = view.__dict__.setdefault("_standins", {})
    got = keep.get(id(m))
    if got is None:
        n = GL.glGenLists(1)
        GL.glNewList(n, GL.GL_COMPILE)
        GL.glBegin(GL.GL_TRIANGLES)
        for t, c in zip(m["tris"].tolist(), m["cols"].tolist()):
            GL.glColor4f(c[0], c[1], c[2], 1.0)
            for p in t:
                GL.glVertex3f(*p)
        GL.glEnd()
        GL.glEndList()
        got = keep[id(m)] = (n, m)
    return got[0]


def draw(view, doc, GL):
    items = models()
    if not items or doc is None:
        return 0
    todo = []
    for o in doc.objects:
        if not o.is_domain:
            continue
        m = items.get(stem(o.name))
        M = fit(m["box"], o.verts) if m else None
        if M is not None:
            todo.append((m, M))
    if not todo:
        return 0
    GL.glDisable(GL.GL_LIGHTING)
    GL.glDisable(GL.GL_TEXTURE_2D)
    GL.glDisable(GL.GL_BLEND)
    GL.glDisable(GL.GL_CULL_FACE)
    GL.glEnable(GL.GL_DEPTH_TEST)
    GL.glDepthMask(GL.GL_TRUE)
    for m, M in todo:
        n = _list(view, GL, m)
        GL.glPushMatrix()
        GL.glMultMatrixf(M.astype(np.float32).ravel())
        GL.glCallList(n)
        GL.glPopMatrix()
    GL.glColor4f(1.0, 1.0, 1.0, 1.0)
    view._gstate_reset()
    return len(todo)
