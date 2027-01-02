import math
import re
import tkinter as tk
from tkinter import ttk

import numpy as np

import wr_domtype as DT
import wr_lgedit_core as core
import wr_gridfit as GF
import wr_meshops as MO
import wr_vis as V

NOWHERE, CLICK = "(nowhere, they hunt the player)", "(I will click the place)"
AREA = "Spawn area of a domain"
ROOM = "Visibility room"
ENEMY = "Enemies spawn here"
ENEMIES = ("ai_skel_sword", "ai_skel_spear", "ai_skel_kamik", "ai_skel_flexible", "ai_rat", "ai_satyr", "ai_mino",
           "ai_mino_gen2", "ai_cent", "ai_sketavr", "ai_tiger", "ai_lion", "ai_croc", "ai_amur", "ai_bird", "ai_cerber",
           "ai_glad_knife", "ai_glad_mace", "ai_cyclop_mini", "ai_gefest_mini", "ai_atlas", "ai_diskobolus")
RISE = 0.9


def kinds():
    out = [(ENEMY, "&dom_ai", ""), (AREA, "poly", ""), (ROOM, "&dom_vis", "[DOMAIN]\nheight = 16\n")]
    return out + [(label, stem, text) for stem, label, text in DT.ADD_KINDS if stem not in ("&dom_ai", "&dom_vis")]


def crosses(a, b, c, d):
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return side(a, b, c) * side(a, b, d) < -1e-12 and side(c, d, a) * side(c, d, b) < -1e-12


def on_line(p, a, b):
    dx, dz = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dz * dz
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / n)) if n > 1e-12 else 0.0
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dz) < 1e-3


def bad_side(pts, p, closing=False):
    if not pts:
        return False
    a = pts[-1]
    walls = list(zip(pts, pts[1:]))
    if closing:
        walls = walls[1:]
    if any(crosses(a, p, q, r) for q, r in walls):
        return True
    if any(on_line(q, a, p) for q in (pts[1:-1] if closing else pts[:-1])):
        return True
    return not closing and any(on_line(p, q, r) for q, r in walls)


def polygon(pts, y):
    pts = [tuple(p) for p in pts]
    keep = []
    for i, p in enumerate(pts):
        a, b = pts[i - 1], pts[(i + 1) % len(pts)]
        if math.dist(p, b) > 1e-6 and abs((p[0] - a[0]) * (b[1] - p[1]) - (p[1] - a[1]) * (b[0] - p[0])) > 1e-9:
            keep.append(p)
    if len(keep) < 3:
        return None
    want_up = core._orient_up()
    v = [(float(x), float(y), float(z)) for x, z in keep]
    f = MO.ears(v)
    if f is None:
        return None
    up = MO.area2(v)[1] > 0
    if up != want_up:
        f = [(a, c, b) for a, b, c in f]
    lx, lz = min(p[0] for p in keep), min(p[1] for p in keep)
    s = max(1e-6, max(p[0] for p in keep) - lx, max(p[1] for p in keep) - lz)
    return v, [t + t for t in f], [((x - lx) / s, (z - lz) / s) for x, z in keep]


def add(doc, name, pts, y, script, parent=None):
    got = polygon(pts, y)
    if got is None:
        return None
    v, f, uv = got
    o = core.EdObject(doc.unique_object_name(name), v, f, uv, tex_id=doc.tex_id("white"), fc=0x39, script=script,
                      collide=False)
    if parent:
        o.parent_name = parent
    doc.objects.append(o)
    doc.mark_geometry_dirty()
    return o


def rim(o):
    seen = {}
    for f in o.faces or ():
        for k in range(3):
            a, b = f[k], f[(k + 1) % 3]
            key = (a, b) if a < b else (b, a)
            seen[key] = seen.get(key, 0) + 1
    out = [e for e, n in seen.items() if n == 1]
    if out:
        return out
    n = min(4, len(o.verts or ()))
    return [(i, (i + 1) % n) for i in range(n)] if n > 2 else []


def enemy_script(height, who, count, once, way):
    t = ("[DOMAIN]\nheight = %g\n\n[IACTIVE]\nnmbLocks = 0\n\n[AI_SPAWN]\noppClass = \"%s\"\nnSpawn = %d\n"
         "nMaxSimultSame = %d\ntimeOppSpawn = .3\nnKillComplete = %d\n" % (height, who, count, once, count))
    return t + ('\n[AI_PROP]\nactorWayPoint = "%s"\n' % way if way else "")


def with_height(text, h):
    if re.search(r"(?im)^\s*height\s*=", text):
        return re.sub(r"(?im)^(\s*height\s*=).*$", lambda m: "%s %g" % (m.group(1), h), text, count=1)
    return "[DOMAIN]\nheight = %g\n%s" % (h, "\n" + text if text.strip() else "")


class Outline(dict):

    def __init__(self, what):
        dict.__init__(self, n=0, pf={"name": what["label"]}, mouse=None, at=None)
        self.what, self.pts, self.ys, self.shape = what, [], [], None


class DomainDrawMixin(object):

    _draw_win = _vis_win = None
    vis_preview = False

    def outline_start(self, what):
        if self.stamp:
            self.stamp_stop()
        self.stamp = Outline(what)
        self.vp.focus_set()
        self.log("Click inside the pool, on its bottom. Esc cancels." if what.get("click") else
                 "Click the corners on the floor in the 3D view, going round the edge. Enter or a click on the first "
                 "corner finishes, Backspace takes the last one back, Esc cancels.")
        self.vp.request_redraw()

    def outline_note(self):
        st = self.stamp
        w = st.what.get("win") if isinstance(st, Outline) else None
        if w is None:
            for w in (self._draw_win, getattr(self, "_liquid_win", None), getattr(self, "_cut_win", None),
                      getattr(self, "_runway_win", None)):
                if w is not None and w.winfo_exists():
                    w.tell(None if st is None else st if w is self._draw_win else None)
            return
        if w is not None and w.winfo_exists():
            w.tell(st if isinstance(st, Outline) else None)

    def outline_key(self, tok):
        st, k = self.stamp, tok.lower().split("+")[-1]
        if k in ("return", "kp_enter"):
            self.outline_finish()
        elif k == "backspace":
            if st.shape is not None:
                st.shape = None
            elif st.pts:
                st.pts.pop()
                st.ys.pop()
            self.outline_note()
            self.vp.request_redraw()
        elif k == "escape":
            self.stamp = None
            self.log("Drawing cancelled.")
            self.outline_note()
            self.vp.request_redraw()
        elif k in ("tab", "delete"):
            pass
        else:
            return False
        return True

    def outline_spot(self, x, y):
        st, best = self.stamp, None
        for i, p in enumerate(st.pts if st.shape is None else ()):
            s = self.vp._project(p[0], st.ys[i], p[1])
            if s is not None and math.hypot(s[0] - x, s[1] - y) < 11.0:
                best = (p, st.ys[i], i)
                break
        if best:
            return best
        if st.shape is None:
            near = 11.0
            for o in self.doc.objects:
                if not o.is_domain or not o.verts:
                    continue
                for v in o.verts:
                    s = self.vp._project(*v)
                    d = math.hypot(s[0] - x, s[1] - y) if s is not None else near
                    if d < near:
                        near, best = d, ((v[0], v[2]), None, None)
        hit = self._surface_under_view(x, y)
        if hit is None:
            level = st.ys[-1] if st.ys else self.vp.cam.focus[1]
            hit = self.vp._ground_hit(x, y, level)
            if hit is None or math.dist(hit, self.vp.cam.eye()) > 5000.0:
                return None
        if best:
            return best[0], hit[1], None
        step = float(getattr(self, "snap", 0.0) or 0.0)
        p = (hit[0], hit[2])
        if step > 0:
            q = GF.snap_point(self, hit, step, (0, 2))
            p = (q[0], q[2])
        return p, hit[1], None

    def outline_click(self, x, y):
        st = self.stamp
        got = self.outline_spot(x, y)
        if got is None:
            self.log("Point at the floor.")
            return []
        p, level, old = got
        if st.what.get("click"):
            return st.what["click"]((p[0], level, p[1]))
        if st.shape is not None:
            return self.outline_make((p[0], level, p[1]))
        if old == 0 and len(st.pts) > 2:
            return self.outline_finish()
        if old is not None:
            return []
        if bad_side(st.pts, p):
            self.log("That side would cross another one. Go round the edge.")
            return []
        st.pts.append(p)
        st.ys.append(level)
        self.outline_note()
        self.vp.request_redraw()
        return []

    def outline_finish(self):
        st = self.stamp
        if not isinstance(st, Outline):
            return []
        if st.shape is not None:
            self.log("Click the place they should walk to.")
            return []
        if len(st.pts) < 3:
            self.log("It needs at least three corners.")
            return []
        if bad_side(st.pts, st.pts[0], True) or polygon(st.pts, 0.0) is None:
            self.log("The last side would cross another one. Backspace takes the last corner back.")
            return []
        if st.what.get("way") == CLICK:
            st.shape = list(st.pts)
            self.log("Now click the place they should walk to.")
            self.outline_note()
            self.vp.request_redraw()
            return []
        return self.outline_make(None)

    def ceiling_over(self, pts, y):
        best, top = 0.0, y
        cx, cz = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
        spots = [(cx, cz)] + [(cx + (p[0] - cx) * k, cz + (p[1] - cz) * k) for p in pts for k in (0.5, 0.92)]
        for o in self.doc.objects:
            if not o.is_domain and o.verts and not getattr(o, "helper", False) and "&vis" not in o.name:
                top = max(top, max(v[1] for v in o.verts))
        s = V.Sight(V.walls(self.doc))
        if s.grid is None:
            return top - y + 1.0
        try:
            a = np.array([(x, y + 1.0, z) for x, z in spots])
            for x in a:
                lo, hi = x[1], top + 1.0
                if s.open(x[None], np.array([[x[0], hi + 0.05, x[2]]]))[0]:
                    return top - y + 1.0
                while hi - lo > 0.1:
                    mid = (lo + hi) / 2.0
                    if s.open(x[None], np.array([[x[0], mid + 0.05, x[2]]]))[0]:
                        lo = mid
                    else:
                        hi = mid
                best = max(best, hi)
        finally:
            s.close()
        return best - y + 1.0

    def outline_make(self, goal):
        st = self.stamp
        if st.what.get("make"):
            return st.what["make"](st)
        w, pts, low, high = st.what, st.shape or st.pts, min(st.ys), max(st.ys)
        h, y, script = w["height"], low + 0.05, w["script"]
        if w["label"] == ROOM:
            y = low - 0.5
            h = (h or self.ceiling_over(pts, y)) + (0.5 if h else 0.0)
        else:
            h = h or 16.0
        self.push_undo("draw a domain")
        way = w.get("way")
        if way == CLICK and goal:
            way = self.doc.add_snia(self.doc.unique_snia_name("waypoint"), goal[0], goal[1] + 0.5, goal[2]).name
        if w["label"] == ENEMY:
            script = enemy_script(h, w["who"], w["count"], w["once"], way if way not in (NOWHERE, CLICK) else "")
        elif w["label"] != AREA:
            script = with_height(script, h)
        o = add(self.doc, w["name"], pts, y, script, w.get("owner") if w["label"] == AREA else None)
        if o is None:
            self._undo.pop()
            self.log("This outline cannot be filled. Take the last corners back and go round the edge.")
            return []
        self.stamp = None
        self.vp.invalidate_display_lists()
        self._select_new(o)
        self.log("Added '%s', %d corners.%s" % (o.name, len(o.verts), " They walk to '%s' first." % way
                                                 if w["label"] == ENEMY and way not in (NOWHERE, CLICK) else ""))
        if w["label"] in (ENEMY, AREA) and high - low > RISE:
            self.log("  The floor rises %.1f inside it. Enemies on the high part could start under the floor: draw a "
                     "spawn area for each level instead." % (high - low))
        if self._draw_win is not None and self._draw_win.winfo_exists():
            self._draw_win.made(o)
        if self._vis_win is not None and self._vis_win.winfo_exists():
            self._vis_win.fill()
        return [o]

    def outline_draw(self):
        from OpenGL import GL
        st = self.stamp
        mouse = getattr(self.vp, "_mouse", None)
        cam = (tuple(self.vp.cam.focus), self.vp.cam.yaw, self.vp.cam.pitch, self.vp.cam.dist)
        if mouse is not None and st["mouse"] != (mouse, cam, len(st.pts)):
            st["mouse"] = (mouse, cam, len(st.pts))
            st["at"] = self.outline_spot(*mouse)
        at = st["at"]
        pts = [(p[0], y + 0.08, p[1]) for p, y in zip(st.pts, st.ys)]
        lines, ok = list(zip(pts, pts[1:])), True
        if st.shape is not None:
            lines.append((pts[-1], pts[0]))
        elif at is not None and pts:
            ok = at[2] == 0 or not bad_side(st.pts, at[0])
            lines.append((pts[-1], (at[0][0], at[1] + 0.08, at[0][1])))
        h = st.what["height"] or 4.0
        GL.glDisable(GL.GL_LIGHTING)
        GL.glDisable(GL.GL_TEXTURE_2D)
        GL.glDisable(GL.GL_DEPTH_TEST)
        GL.glDisable(GL.GL_CULL_FACE)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        GL.glColor4f(0.35, 1.0, 0.6, 0.14)
        GL.glBegin(GL.GL_QUADS)
        for a, b in lines:
            for p, up in ((a, 0.0), (b, 0.0), (b, h), (a, h)):
                GL.glVertex3f(p[0], p[1] + up, p[2])
        GL.glEnd()
        GL.glLineWidth(2.0)
        GL.glBegin(GL.GL_LINES)
        for i, (a, b) in enumerate(lines):
            GL.glColor4f(*((0.35, 1.0, 0.6, 0.95) if ok or i < len(lines) - 1 else (1.0, 0.35, 0.3, 0.95)))
            GL.glVertex3f(*a)
            GL.glVertex3f(*b)
        if len(pts) > 2 and st.shape is None:
            GL.glColor4f(0.35, 1.0, 0.6, 0.3)
            GL.glVertex3f(*pts[-1])
            GL.glVertex3f(*pts[0])
        GL.glEnd()
        GL.glPointSize(8.0)
        GL.glBegin(GL.GL_POINTS)
        for i, p in enumerate(pts):
            GL.glColor4f(*((1.0, 0.85, 0.3, 1.0) if i == 0 else (0.35, 1.0, 0.6, 1.0)))
            GL.glVertex3f(*p)
        if at is not None:
            GL.glColor4f(1.0, 1.0, 1.0, 0.9)
            GL.glVertex3f(at[0][0], at[1] + 0.08, at[0][1])
        GL.glEnd()
        GL.glPointSize(1.0)
        GL.glLineWidth(1.0)
        GL.glDisable(GL.GL_BLEND)
        GL.glEnable(GL.GL_DEPTH_TEST)
        self.vp._gstate_reset()

    def draw_domain_dialog(self, label=None):
        w = self._draw_win
        if w is None or not w.winfo_exists():
            w = self._draw_win = DrawWindow(self)
        w.lift()
        if label:
            w.kind.set(label)
            w.pick()
        return w

    def vis_dialog(self):
        w = self._vis_win
        if w is None or not w.winfo_exists():
            w = self._vis_win = VisWindow(self)
        w.lift()
        return w

    def vis_world(self, fresh=False):
        doc = self.doc
        key = (id(doc), len(doc.objects), len(doc.actor_meshes or ()),
               tuple((id(o), id(o.verts), o.verts[0], o.verts[-1], o.script, o.name) for o in doc.objects
                     if V.is_room(o)))
        got = getattr(self, "_vis_world", None)
        if fresh or got is None or got[0] != key:
            got = self._vis_world = (key, V.World(doc))
        return got[1]

    def vis_drawn(self, eye):
        world = self.vis_world()
        if not world.rooms:
            return None
        objs, acts = world.drawn(eye)
        return objs, {id(a) for a, on in zip(world.actors, acts) if not on}

    def vis_solid(self):
        vp, was = self.vp, getattr(self, "show_textures", False)

        def solid(o):
            try:
                self.show_textures = True
                return vp._obj_alpha_mode_uncached(o)[0] == "opaque"
            except Exception:
                return True
            finally:
                self.show_textures = was
        return solid


class DrawWindow(tk.Toplevel):

    def __init__(self, app):
        from wr_lgedit import THEME
        super().__init__(app.root)
        self.app, self.T = app, THEME
        self.title("Draw a domain")
        self.configure(bg=THEME["bg_panel"])
        self.transient(app.root)
        self.resizable(False, False)
        self.kinds = {k[0]: k for k in kinds()}
        f = self.f = ttk.Frame(self)
        f.pack(padx=12, pady=10)
        f.columnconfigure(1, weight=1)
        self.v, self.rows, self.auto = {}, {}, ""
        self.kind = self.row("kind", "What it does", ENEMY, list(self.kinds), "readonly")
        self.rows["kind"][1].bind("<<ComboboxSelected>>", lambda _e: self.pick())
        self.row("name", "Name", "")
        self.row("height", "Height", "")
        self.row("owner", "Domain it belongs to", "", [], "readonly")
        self.row("who", "Enemy", "ai_skel_spear", ENEMIES, "normal")
        self.row("count", "How many", "5")
        self.row("once", "At the same time", "3")
        self.row("way", "They walk to", NOWHERE, [], "readonly")
        self.note = ttk.Label(f, text="", foreground=THEME["fg_dim"], wraplength=380, justify="left")
        self.note.grid(row=20, column=0, columnspan=2, sticky="w", pady=(8, 4))
        b = ttk.Frame(f)
        b.grid(row=21, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.go = ttk.Button(b, text="Draw it", command=self.start)
        self.go.pack(side="left")
        self.end = ttk.Button(b, text="Finish", command=app.outline_finish, state="disabled")
        self.end.pack(side="left", padx=6)
        self.back = ttk.Button(b, text="Last corner back", command=lambda: self.key("BackSpace"), state="disabled")
        self.back.pack(side="left")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _e: self.key("Escape") or self.close())
        self.bind("<Return>", lambda _e: self.key("Return") or self.start())
        self.pick()

    def key(self, tok):
        if isinstance(self.app.stamp, Outline):
            self.app.outline_key(tok)
            return True
        return False

    def close(self):
        self.app._draw_win = None
        if isinstance(self.app.stamp, Outline):
            self.app.outline_key("Escape")
        self.destroy()

    def row(self, key, label, value, choices=None, state="normal"):
        r = len(self.rows)
        var = tk.StringVar(value=value)
        a = ttk.Label(self.f, text=label)
        b = ttk.Entry(self.f, textvariable=var, width=36) if choices is None else ttk.Combobox(
            self.f, textvariable=var, values=choices, width=34, state=state)
        a.grid(row=r, column=0, sticky="w", pady=2)
        b.grid(row=r, column=1, sticky="we", padx=(10, 0), pady=2)
        self.v[key], self.rows[key] = var, (a, b)
        return var

    def owners(self):
        return [o.name for o in self.app.doc.objects
                if o.is_domain and DT.kind_of(o.name or "") not in (DT.GENERIC, DT.UNCLAIMED)]

    def pick(self):
        label = self.kind.get()
        stem = self.kinds[label][1]
        want = {"name", "height", "kind"}
        if label == ENEMY:
            want |= {"who", "count", "once", "way"}
        elif label == AREA:
            want = {"kind", "name", "owner"}
        for key, pair in self.rows.items():
            for w in pair:
                w.grid() if key in want else w.grid_remove()
        app = self.app
        self.rows["way"][1].configure(values=[NOWHERE, CLICK] + sorted(s.name for s in app.doc.snias if not s.tpl))
        got = self.owners()
        self.rows["owner"][1].configure(values=got)
        picked = getattr(app.selection, "name", "")
        if picked in got:
            self.v["owner"].set(picked)
        elif self.v["owner"].get() not in got:
            self.v["owner"].set(got[0] if got else "")
        self.fresh(stem)
        self.v["height"].set("" if label == ROOM else "%g" % V.height_of(self.kinds[label][2]) if self.kinds[label][2]
                             else "16")
        self.tell(app.stamp if isinstance(app.stamp, Outline) else None)

    def fresh(self, stem):
        if not self.v["name"].get().strip() or self.v["name"].get() == self.auto:
            self.auto = self.app.doc.unique_object_name("poly1" if stem == "poly" else stem + "_01")
            self.v["name"].set(self.auto)

    def tell(self, st):
        label = self.kind.get()
        if st is None:
            text = {ENEMY: "They appear anywhere inside the outline when the player walks in. Draw spawn areas "
                           "afterwards if they should appear somewhere else.",
                    AREA: "The enemies of that domain appear inside its spawn areas and no longer all over it.",
                    ROOM: "Leave the height empty and it reaches the ceiling. Corners jump onto the corners of other "
                          "domains."}.get(label, "")
            text += ("\n" if text else "") + "Then click the corners on the floor, going round the edge."
        elif st.shape is not None:
            text = "Now click the place they should walk to."
        else:
            text = "%d corner%s. Click the first one again, or Finish." % (len(st.pts), "" if len(st.pts) == 1 else "s")
        self.note.configure(text=text)
        on = st is not None
        self.end.configure(state="normal" if on and st.shape is None and len(st.pts) > 2 else "disabled")
        self.back.configure(state="normal" if on and st.pts else "disabled")

    def whole(self, key, default):
        return max(1, int(V.number(self.v[key].get(), default)))

    def start(self):
        label, stem, script = self.kinds[self.kind.get()]
        name = self.v["name"].get().strip() or stem + "_01"
        if label != AREA and not name.lower().startswith("&dom"):
            name = "&dom_" + name
        if label == ROOM and "&dom_vis" not in name:
            name = "&dom_vis_" + name.replace("&dom_", "")
        if label == AREA and not self.v["owner"].get():
            self.note.configure(text="There is no domain to give an area to. Draw one first.")
            return
        count = self.whole("count", 5)
        self.app.outline_start({"label": label, "name": name, "script": script, "owner": self.v["owner"].get(),
                                "height": max(0.0, V.number(self.v["height"].get().replace(",", "."))),
                                "who": self.v["who"].get().strip() or "ai_skel_spear", "count": count,
                                "once": min(count, self.whole("once", 3)),
                                "way": self.v["way"].get() if label == ENEMY else ""})
        self.tell(self.app.stamp)

    def made(self, o):
        self.v["name"].set("")
        self.pick()
        self.note.configure(text="Made '%s'. Draw it makes another one." % o.name)


class VisWindow(tk.Toplevel):

    def __init__(self, app):
        from wr_lgedit import THEME
        super().__init__(app.root)
        self.app, self.T = app, THEME
        self.title("Visibility rooms")
        self.configure(bg=THEME["bg_panel"])
        self.transient(app.root)
        f = ttk.Frame(self)
        f.pack(fill="both", expand=True, padx=12, pady=10)
        ttk.Label(f, wraplength=640, justify="left", foreground=THEME["fg_dim"], text=(
            "The game draws the room the camera is in and the rooms linked to it, nothing else. A level with no rooms "
            "is always drawn whole. With rooms, every place the player can reach has to be inside one, or the whole "
            "level disappears there.")).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        f.rowconfigure(2, weight=1)
        f.columnconfigure(0, weight=3)
        f.columnconfigure(1, weight=2)
        ttk.Label(f, text="Rooms").grid(row=1, column=0, sticky="w")
        ttk.Label(f, text="From this room you also see").grid(row=1, column=1, sticky="w", padx=(12, 0))
        self.list = ttk.Treeview(f, columns=("see", "has"), selectmode="browse", height=14)
        for key, text, w in (("#0", "Name", 220), ("see", "Sees", 60), ("has", "Objects", 70)):
            self.list.heading(key, text=text)
            self.list.column(key, width=w, anchor="w" if key == "#0" else "center")
        self.list.grid(row=2, column=0, sticky="nsew")
        self.list.bind("<<TreeviewSelect>>", lambda _e: self.pick(False))
        for ev in ("<ButtonRelease-1>", "<KeyRelease-Up>", "<KeyRelease-Down>"):
            self.list.bind(ev, lambda _e: self.pick())
        side = ttk.Frame(f)
        side.grid(row=2, column=1, sticky="nsew", padx=(12, 0))
        side.rowconfigure(0, weight=1)
        side.columnconfigure(0, weight=1)
        self.see = tk.Listbox(side, selectmode="multiple", exportselection=False, bg=THEME["bg_field"],
                              fg=THEME["fg_text"], selectbackground=THEME["accent"], relief="flat", height=14)
        self.see.grid(row=0, column=0, sticky="nsew")
        bar = ttk.Scrollbar(side, command=self.see.yview)
        bar.grid(row=0, column=1, sticky="ns")
        self.see.configure(yscrollcommand=bar.set)
        self.see.bind("<<ListboxSelect>>", lambda _e: self.link())
        self.both = tk.BooleanVar(value=True)
        ttk.Checkbutton(side, text="Link both ways", variable=self.both).grid(row=1, column=0, sticky="w")
        b = ttk.Frame(f)
        b.grid(row=3, column=0, columnspan=2, sticky="w", pady=(8, 2))
        for text, run in (("Draw a room\u2026", lambda: app.draw_domain_dialog(ROOM)),
                          ("Room around the selection", self.around), ("Work out the links", self.work_out),
                          ("Check", self.check)):
            ttk.Button(b, text=text, command=run).pack(side="left", padx=(0, 6))
        self.look = tk.BooleanVar(value=bool(app.vis_preview))
        ttk.Checkbutton(f, text="Show only what the game would draw from the camera", variable=self.look,
                        command=self.preview).grid(row=4, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.here = ttk.Label(f, text="", foreground=THEME["accent"])
        self.here.grid(row=5, column=0, columnspan=2, sticky="w")
        self.note = tk.Listbox(f, height=7, bg=THEME["bg_field"], fg=THEME["fg_text"], relief="flat",
                               exportselection=False, selectbackground=THEME["accent"])
        self.note.grid(row=6, column=0, columnspan=2, sticky="nsew", pady=(8, 4))
        self.note.bind("<<ListboxSelect>>", lambda _e: self.jump())
        c = ttk.Frame(f)
        c.grid(row=7, column=0, columnspan=2, sticky="w")
        ttk.Button(c, text="Select objects in no room", command=self.pick_lost).pack(side="left", padx=(0, 6))
        ttk.Button(c, text="Always draw the selected objects", command=self.always).pack(side="left")
        self.ways, self.rooms, self.eye, self.key = [], [], None, None
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.fill()
        self.check()
        self.watch()

    def close(self):
        self.app._vis_win = None
        self.app.vis_preview = False
        self.destroy()
        self.app.vp.request_redraw()

    def watch(self):
        if not self.winfo_exists():
            return
        world = self.app.vis_world()
        eye = tuple(self.app.vp.cam.eye())
        if world is not self.key:
            self.fill()
        elif eye != self.eye:
            self.where(world, eye)
        self.after(300, self.watch)

    def where(self, world, eye):
        self.eye = eye
        at = world.at(eye)
        if not world.rooms:
            text = "No rooms yet, the game draws everything."
        elif not at:
            text = "The camera is in no room. The game would draw nothing from here."
        else:
            objs, _a = world.drawn(eye)
            real = ~np.array([o.is_domain or not o.verts for o in world.objects], dtype=bool)
            text = "The camera is in %s. The game draws %d of %d objects from here." % (
                ", ".join(world.rooms[i].name for i in at[:3]), int((objs & real).sum()), int(real.sum()))
        self.here.configure(text=text)

    def fill(self, keep=None):
        world = self.key = self.app.vis_world()
        if keep is None:
            got = self.list.selection()
            keep = self.rooms[int(got[0])].o if got and int(got[0]) < len(self.rooms) else None
        self.rooms = world.rooms
        self.list.delete(*self.list.get_children())
        for i, r in enumerate(self.rooms):
            self.list.insert("", "end", iid=str(i), text=r.name, values=(len(r.vis), int(world.inside[i].sum())))
        at = next((i for i, r in enumerate(self.rooms) if r.o is keep), 0 if self.rooms else None)
        if at is not None:
            self.list.selection_set(str(at))
            self.list.see(str(at))
        self.pick(False)
        self.where(world, tuple(self.app.vp.cam.eye()))

    def current(self):
        got = self.list.selection()
        return int(got[0]) if got and int(got[0]) < len(self.rooms) else None

    def pick(self, select=True):
        i = self.current()
        self.see.delete(0, "end")
        self.others = [k for k in range(len(self.rooms)) if k != i]
        if i is None:
            return
        have = {n.lower() for n in self.rooms[i].vis}
        for row, k in enumerate(self.others):
            self.see.insert("end", self.rooms[k].name)
            if self.rooms[k].name.lower() in have:
                self.see.selection_set(row)
        if select and self.app.selection is not self.rooms[i].o:
            self.app.select_entity(self.rooms[i].o)

    def link(self):
        i = self.current()
        if i is None:
            return
        want = [self.rooms[self.others[k]].name for k in self.see.curselection()]
        me = self.rooms[i]
        if len(want) + len(me.nvis) > V.MAX_LINKS:
            self.say("A room can link to %d others at most." % V.MAX_LINKS)
            self.pick(False)
            return
        have = {n.lower() for n in me.vis}
        new, gone = {n.lower() for n in want} - have, have - {n.lower() for n in want}
        self.app.push_undo("link rooms")
        me.o.script = V.set_links(me.o.script, want)
        full = []
        if self.both.get():
            for r in self.rooms:
                low = r.name.lower()
                if r is me or low not in new | gone:
                    continue
                names = [n for n in r.vis if n.lower() != me.name.lower()]
                if low in new:
                    if len(names) + len(r.nvis) >= V.MAX_LINKS:
                        full.append(r.name)
                        continue
                    names.append(me.name)
                r.o.script = V.set_links(r.o.script, names)
        self.done(me.o)
        if full:
            self.say("Already full, not linked back: %s" % ", ".join(full))

    def done(self, keep=None):
        app = self.app
        app.doc.dirty = True
        app.vis_world(True)
        self.fill(keep)
        app.build_inspector()
        app.vp.request_redraw()

    def say(self, *rows):
        self.ways = []
        self.note.delete(0, "end")
        for r in rows:
            text, way = r if isinstance(r, tuple) else (r, None)
            self.note.insert("end", text)
            self.ways.append(way)

    def around(self):
        app = self.app
        box = V.box_of([e for e in app.selected_entities() if not getattr(e, "is_domain", False)])
        if box is None:
            self.say("Select the objects that make up the room first.")
            return
        lo, hi = box
        lo, hi = lo - 0.1, hi + 0.1
        y = lo[1] - 0.4
        app.push_undo("room around the selection")
        o = add(app.doc, app.doc.unique_object_name("&dom_vis_01"),
                [(lo[0], lo[2]), (hi[0], lo[2]), (hi[0], hi[2]), (lo[0], hi[2])], y,
                "[DOMAIN]\nheight = %g\n" % round(hi[1] - y + 0.5, 2))
        app.vp.invalidate_display_lists()
        app._select_new(o)
        self.done(o)

    def work_out(self):
        import wr_loadwin as LW
        app, world = self.app, self.app.vis_world(True)
        if len(world.rooms) < 2:
            self.say("Make at least two rooms first.")
            return
        try:
            app.vp.tkMakeCurrent()
        except Exception:
            pass
        w = LW.LoadWindow(app.root, "Working out the links", "Looking from room to room", self.T)
        try:
            got, cut = V.find_links(world, V.walls(app.doc, app.vis_solid()), w.step)
        finally:
            w.close()
        if got is None:
            self.say("This needs wr_bakefast.dll next to the editor and at least one solid object.")
            return
        app.push_undo("work out the links")
        for r, ks in zip(world.rooms, got):
            r.o.script = V.set_links(r.o.script, [world.rooms[k].name for k in ks])
        self.done()
        self.check(["%s sees more rooms than the game allows, %d far ones were left out. Bigger rooms fix that." % c
                    for c in cut] + ["Linked %d rooms, %d links." % (len(got), sum(len(k) for k in got))])

    def check(self, first=()):
        app, world = self.app, self.app.vis_world(True)
        rows = list(first)
        if not world.rooms:
            self.say("No rooms yet. Draw one round each room, corridor and yard, then press Work out the links.")
            return
        rows += [(text, ("select", [o] if o is not None else [])) for o, text in V.problems(world)]
        lost = world.lost()
        if lost:
            rows.append(("%d object%s in no room, the game never draws %s: %s" % (
                len(lost), " is" if len(lost) == 1 else "s are", "it" if len(lost) == 1 else "them",
                ", ".join(o.name for o in lost[:4]) + (" ..." if len(lost) > 4 else "")), ("select", lost)))
        start = next((s for s in app.doc.snias if s.name.lower() == "start_pos"), None)
        if start is not None and not world.at((start.pos[0], start.pos[1] + 1.6, start.pos[2])):
            rows.append(("start_pos is in no room: the player starts with nothing drawn.", ("select", [start])))
        p = V.floors(app.doc)
        if len(p):
            out = np.ones(len(p), dtype=bool)
            for r in world.rooms:
                out &= ~r.holds(p)
            if out.any():
                spot = p[np.flatnonzero(out)[0]]
                rows.append(("%d%% of the floor is in no room. Fine for roofs and places nobody reaches, click to look "
                             "at one." % max(1, round(100.0 * out.mean())), ("look", tuple(float(c) for c in spot))))
        self.say(*(rows or ["Everything is in a room and every link works."]))

    def jump(self):
        got = self.note.curselection()
        way = self.ways[got[0]] if got and got[0] < len(self.ways) else None
        if not way:
            return
        app = self.app
        if way[0] == "look":
            app.vp.cam.focus = list(way[1])
            app.vp.request_redraw()
        elif way[1]:
            app.set_selection(way[1])

    def pick_lost(self):
        lost = self.app.vis_world(True).lost()
        self.app.set_selection(lost)
        self.say("%d selected." % len(lost) if lost else "Every object is in a room.")

    def always(self):
        app = self.app
        got = [o for o in app.selected_entities() if isinstance(o, core.EdObject) and not o.is_domain
               and "&vis" not in o.name]
        if not got:
            self.say("Select the objects first, for example the sky.")
            return
        texts = [e.script or "" for e in list(app.doc.objects) + list(app.doc.nodes) + list(app.doc.snias)]
        held = [o for o in got if any(o.name.lower() in t.lower() for t in texts)]
        got = [o for o in got if o not in held and len(o.name) + 4 <= V.MAX_NAME]
        if got:
            app.push_undo("always draw")
            for o in got:
                o.name += "&vis"
            app.refresh_tree()
            self.done()
        self.say("%d object%s always drawn now. The name got &vis added." % (len(got), " is" if len(got) == 1
                                                                             else "s are"),
                 *(["%d left alone, a script uses the name: %s" % (len(held), ", ".join(o.name for o in held[:4]))]
                   if held else []))

    def preview(self):
        self.app.vis_preview = bool(self.look.get())
        self.app.vp.request_redraw()
