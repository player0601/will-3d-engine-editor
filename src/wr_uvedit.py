
import math
import tkinter as tk
from tkinter import ttk

import wr_meshedit as ME


PAD = 28
MAX_DRAW_FACES = 4000


class UVEditor(tk.Toplevel):

    @property
    def obj(self):
        o = self._obj
        try:
            live = self.app._resolve_live(o)
        except Exception:
            live = o
        if live is not None and live is not o:
            self._obj = live
            try:
                self.title("UV editor - %s" % live.name)
            except Exception:
                pass
        return self._obj

    @obj.setter
    def obj(self, o):
        self._obj = o

    def __init__(self, app, obj):
        super().__init__(app.root)
        self.app = app
        self.obj = obj
        self.title("UV editor - %s" % obj.name)
        self.geometry("880x660")
        self.minsize(560, 460)
        try:
            import wr_lgedit as _E
            self.configure(bg=_E.THEME["bg_panel"])
        except Exception:
            pass
        self.run_i = 0
        self.sel = set()
        self._img = None
        self._drag = None
        self._build()
        self.refresh()
        try:
            self.transient(app.root)
        except Exception:
            pass
        self.protocol("WM_DELETE_WINDOW", self._close)


    def _build(self):
        top = ttk.Frame(self)
        top.pack(fill="x", padx=8, pady=(8, 4))

        ttk.Label(top, text="Run:").pack(side="left")
        self.run_cb = ttk.Combobox(top, width=34, state="readonly")
        self.run_cb.pack(side="left", padx=(3, 10))
        self.run_cb.bind("<<ComboboxSelected>>", lambda _e: self._pick_run())

        self.show_tex = tk.BooleanVar(value=True)
        ttk.Checkbutton(top, text="Texture", variable=self.show_tex,
                        command=self.refresh).pack(side="left")
        self.show_all = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text="All runs", variable=self.show_all,
                        command=self.refresh).pack(side="left", padx=(6, 0))

        ttk.Button(top, text="Close", command=self._close).pack(side="right")

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, padx=8, pady=4)

        self.canvas = tk.Canvas(body, bg="#111319", highlightthickness=0, bd=0)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _e: self.refresh())
        self.canvas.bind("<Button-1>", self._on_down)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_up)
        self.canvas.bind("<Shift-Button-1>", lambda e: self._on_down(e, add=True))

        side = ttk.Frame(body, width=232)
        side.pack(side="right", fill="y", padx=(8, 0))
        side.pack_propagate(False)
        self._tools(side)

        self.status = ttk.Label(self, text="", font=("TkDefaultFont", 8))
        self.status.pack(fill="x", padx=10, pady=(0, 8))

    def _tools(self, side):
        def hdr(t):
            ttk.Label(side, text=t, font=("TkDefaultFont", 8, "bold")).pack(
                anchor="w", pady=(8, 2))

        hdr("PROJECT")
        pf = ttk.Frame(side)
        pf.pack(fill="x")
        ttk.Label(pf, text="1 tile every").pack(side="left")
        self.tile_v = tk.StringVar(value="64")
        tk.Entry(pf, textvariable=self.tile_v, width=6).pack(side="left", padx=3)
        ttk.Label(pf, text="units").pack(side="left")
        ttk.Button(side, text="Planar down Y (floors)",
                   command=lambda: self._project("y")).pack(fill="x", pady=1)
        ttk.Button(side, text="Planar down X",
                   command=lambda: self._project("x")).pack(fill="x", pady=1)
        ttk.Button(side, text="Planar down Z",
                   command=lambda: self._project("z")).pack(fill="x", pady=1)
        ttk.Button(side, text="Box (per-face axis)",
                   command=lambda: self._project(None)).pack(fill="x", pady=1)
        ttk.Label(side, text="Box picks each face's axis from its own\n"
                             "normal - the one for rock and terrain.",
                  font=("TkDefaultFont", 7), justify="left").pack(anchor="w")

        hdr("ADJUST  (selection, or the run)")
        af = ttk.Frame(side)
        af.pack(fill="x")
        ttk.Button(af, text="Fit 0..1", width=10,
                   command=self._fit).pack(side="left")
        ttk.Button(af, text="Unweld", width=10,
                   command=self._unweld).pack(side="left", padx=2)
        sf = ttk.Frame(side)
        sf.pack(fill="x", pady=2)
        ttk.Label(sf, text="scale").pack(side="left")
        self.scale_v = tk.StringVar(value="2")
        tk.Entry(sf, textvariable=self.scale_v, width=5).pack(side="left", padx=2)
        ttk.Button(sf, text="×", width=3,
                   command=lambda: self._scale(1)).pack(side="left")
        ttk.Button(sf, text="÷", width=3,
                   command=lambda: self._scale(-1)).pack(side="left", padx=1)
        rf = ttk.Frame(side)
        rf.pack(fill="x", pady=2)
        ttk.Button(rf, text="Rot 90°", width=8,
                   command=lambda: self._rotate(90)).pack(side="left")
        ttk.Button(rf, text="Flip U", width=7,
                   command=lambda: self._flip("u")).pack(side="left", padx=2)
        ttk.Button(rf, text="Flip V", width=7,
                   command=lambda: self._flip("v")).pack(side="left")

        hdr("SNAP")
        nf = ttk.Frame(side)
        nf.pack(fill="x")
        ttk.Label(nf, text="step").pack(side="left")
        self.snap_v = tk.StringVar(value="0.25")
        tk.Entry(nf, textvariable=self.snap_v, width=6).pack(side="left", padx=3)
        ttk.Button(nf, text="Snap", width=7,
                   command=self._snap).pack(side="left")
        self.snap_drag = tk.BooleanVar(value=False)
        ttk.Checkbutton(side, text="Snap while dragging",
                        variable=self.snap_drag).pack(anchor="w")
        ttk.Label(side, text="In UV space: 1 is a tile corner, 0.25 a\n"
                             "quarter tile. It is what makes two projected\n"
                             "surfaces meet without a half-texel jog.",
                  font=("TkDefaultFont", 7), justify="left").pack(anchor="w")

        hdr("SELECT")
        qf = ttk.Frame(side)
        qf.pack(fill="x")
        ttk.Button(qf, text="All", width=6,
                   command=lambda: self._select(self._run_uvs())).pack(side="left")
        ttk.Button(qf, text="None", width=7,
                   command=lambda: self._select(set())).pack(side="left", padx=2)
        ttk.Button(qf, text="Invert", width=7,
                   command=lambda: self._select(self._run_uvs() - self.sel)).pack(
                       side="left")
        ttk.Label(side, text="Drag a point to move it. Drag on empty\n"
                             "space to box-select. Shift adds.",
                  font=("TkDefaultFont", 7), justify="left").pack(anchor="w",
                                                                  pady=(6, 0))


    def runs(self):
        try:
            import wr_lgedit_core as core
            return core._face_runs_mtl(self.obj)
        except Exception:
            return [(0, len(self.obj.faces), self.obj.tex_id, None)]

    def _run_faces(self, i=None):
        rs = self.runs()
        i = self.run_i if i is None else i
        if self.show_all.get() or not (0 <= i < len(rs)):
            return list(range(len(self.obj.faces)))
        b, n, _t, _e = rs[i]
        return list(range(b, b + n))

    def _run_uvs(self):
        return ME.uvs_for_faces(self.obj, self._run_faces())

    def _run_tex(self):
        rs = self.runs()
        if 0 <= self.run_i < len(rs):
            return rs[self.run_i][2]
        return self.obj.tex_id


    def refresh(self):
        o = self.obj
        rs = self.runs()
        names = []
        for k, (b, n, t, e) in enumerate(rs):
            lbl = "%d. %s  (%d faces)" % (k + 1, self.app.doc.tex_name(t), n)
            if e:
                lbl += "  +%s" % self.app.doc.tex_name(e[0][1])
            names.append(lbl)
        self.run_cb.config(values=names)
        if names:
            self.run_i = max(0, min(self.run_i, len(names) - 1))
            self.run_cb.set(names[self.run_i])

        c = self.canvas
        c.delete("all")
        w = max(80, c.winfo_width())
        h = max(80, c.winfo_height())
        side = max(40, min(w, h) - 2 * PAD)
        self._ox = (w - side) * 0.5
        self._oy = (h - side) * 0.5
        self._side = side

        if self.show_tex.get():
            self._draw_texture()
        c.create_rectangle(self._ox, self._oy, self._ox + side, self._oy + side,
                           outline="#3b4250")
        for k in range(1, 4):
            g = self._ox + side * k / 4.0
            c.create_line(g, self._oy, g, self._oy + side, fill="#252a33")
            g = self._oy + side * k / 4.0
            c.create_line(self._ox, g, self._ox + side, g, fill="#252a33")

        faces = self._run_faces()
        inrun = set(faces)
        draw = faces if len(faces) <= MAX_DRAW_FACES else faces[:MAX_DRAW_FACES]
        if not self.show_all.get():
            other = [i for i in range(len(o.faces)) if i not in inrun]
            for fi in other[:MAX_DRAW_FACES]:
                self._tri(fi, "#2a2f39")
        for fi in draw:
            self._tri(fi, "#6f7c92")

        pts = self._run_uvs()
        for k in list(pts)[:MAX_DRAW_FACES * 3]:
            u, v = ME.uv_of(o, k)
            x, y = self._to_px(u, v)
            on = k in self.sel
            r = 3.5 if on else 2.0
            c.create_oval(x - r, y - r, x + r, y + r,
                          fill=("#ffb454" if on else "#8b93a3"), outline="")

        n, ur, vr, span = ME.uv_stats(o, faces)
        extra = ""
        if len(faces) > MAX_DRAW_FACES:
            extra = "   (drawing the first %d faces)" % MAX_DRAW_FACES
        self.status.config(
            text="%d UV points over %d faces   u %.3f..%.3f   v %.3f..%.3f   "
                 "%.2f tiles across   -   %d selected%s"
                 % (n, len(faces), ur[0], ur[1], vr[0], vr[1], span,
                    len(self.sel), extra))

    def _draw_texture(self):
        try:
            from PIL import Image, ImageTk
            import wrtexload
        except Exception:
            return
        name = self.app.doc.tex_name(self._run_tex())
        vp = self.app.vp
        try:
            vp._ensure_tex_caches()
            im = wrtexload.load_texture_image(name, vp._png_cache, vp._pct_cache)
        except Exception:
            im = None
        if im is None:
            return
        side = int(self._side)
        try:
            im = im.resize((side, side), Image.BILINEAR).convert("RGB")
            im = Image.blend(im, Image.new("RGB", im.size, (17, 19, 25)), 0.45)
            self._img = ImageTk.PhotoImage(im)
        except Exception:
            return
        self.canvas.create_image(self._ox, self._oy, anchor="nw", image=self._img)

    def _to_px(self, u, v):
        return (self._ox + u * self._side, self._oy + v * self._side)

    def _to_uv(self, x, y):
        return ((x - self._ox) / self._side, (y - self._oy) / self._side)

    def _tri(self, fi, col):
        o = self.obj
        uvi = ME.face_uv_indices(o, fi)
        pts = []
        for k in uvi:
            u, v = ME.uv_of(o, k)
            pts.extend(self._to_px(u, v))
        if len(pts) == 6:
            self.canvas.create_polygon(pts, outline=col, fill="", width=1)


    def _hit(self, x, y, r=6):
        best, bd = None, r * r
        for k in self._run_uvs():
            u, v = ME.uv_of(self.obj, k)
            px, py = self._to_px(u, v)
            d = (px - x) ** 2 + (py - y) ** 2
            if d <= bd:
                best, bd = k, d
        return best

    def _on_down(self, e, add=False):
        k = self._hit(e.x, e.y)
        if k is not None:
            if add:
                self.sel.symmetric_difference_update({k})
            elif k not in self.sel:
                self.sel = {k}
            self._drag = {"mode": "move", "uv": self._to_uv(e.x, e.y),
                          "base": {j: ME.uv_of(self.obj, j) for j in self.sel},
                          "undone": False}
        else:
            self._drag = {"mode": "box", "x": e.x, "y": e.y, "add": add}
        self.refresh()

    def _on_drag(self, e):
        d = self._drag
        if not d:
            return
        if d["mode"] == "box":
            self.canvas.delete("boxsel")
            self.canvas.create_rectangle(d["x"], d["y"], e.x, e.y,
                                         outline="#ffb454", dash=(3, 2),
                                         tags="boxsel")
            return
        if not d["undone"]:
            self.app.push_undo("move UVs")
            d["undone"] = True
        u, v = self._to_uv(e.x, e.y)
        du, dv = u - d["uv"][0], v - d["uv"][1]
        step = self._snap_step() if self.snap_drag.get() else 0.0
        pool = self.obj.uv_points
        for j, (bu, bv) in d["base"].items():
            if 0 <= j < len(pool):
                nu, nv = bu + du, bv + dv
                if step > 0:
                    nu = round(nu / step) * step
                    nv = round(nv / step) * step
                pool[j] = (nu, nv)
        self.obj.edited = True
        self.refresh()

    def _on_up(self, e):
        d = self._drag
        self._drag = None
        self.canvas.delete("boxsel")
        if not d:
            return
        if d["mode"] == "box":
            x0, x1 = sorted((d["x"], e.x))
            y0, y1 = sorted((d["y"], e.y))
            if abs(x1 - x0) < 3 and abs(y1 - y0) < 3:
                if not d["add"]:
                    self.sel = set()
                self.refresh()
                return
            hit = set()
            for k in self._run_uvs():
                u, v = ME.uv_of(self.obj, k)
                px, py = self._to_px(u, v)
                if x0 <= px <= x1 and y0 <= py <= y1:
                    hit.add(k)
            self.sel = (self.sel | hit) if d["add"] else hit
            self.refresh()
            return
        self._commit("Moved %d UV point(s)." % len(d["base"]))


    def _commit(self, msg):
        self.app.doc.dirty = True
        self.app.vp.invalidate_display_lists()
        self.app.vp.request_redraw()
        self.app.log(msg)
        self.refresh()

    def _select(self, ids):
        self.sel = set(ids)
        self.refresh()

    def _target_uvs(self):
        return self.sel if self.sel else self._run_uvs()

    def _tiles(self):
        try:
            u = float(self.tile_v.get())
        except Exception:
            u = 64.0
        return 1.0 / max(1e-6, u)

    def _project(self, axis):
        faces = self._run_faces()
        self.app.push_undo("project UVs")
        s = self._tiles()
        if axis is None:
            n = ME.project_box(self.obj, faces, scale_=s)
            how = "box"
        else:
            n = ME.project_planar(self.obj, faces, axis=axis, scale_=s)
            how = "planar down " + axis.upper()
        self.sel = set()
        self._commit("%s: %s projection over %d faces, %d UV points, "
                     "1 tile every %s units."
                     % (self.obj.name, how, len(faces), n, self.tile_v.get()))

    def _fit(self):
        self.app.push_undo("fit UVs")
        n = ME.fit_uvs(self.obj, self._run_faces())
        self._commit("Fitted %d UV point(s) into 0..1." % n)

    def _unweld(self):
        self.app.push_undo("unweld UVs")
        got = ME.unweld_uvs(self.obj, self._run_faces())
        self.sel = set(got)
        self._commit("Unwelded this run: %d UV point(s) are now its own."
                     % len(got))

    def _scale(self, sign):
        try:
            k = float(self.scale_v.get())
        except Exception:
            return
        if k <= 0:
            return
        k = k if sign > 0 else 1.0 / k
        self.app.push_undo("scale UVs")
        n = ME.scale_uvs(self.obj, self._target_uvs(), k, k)
        self._commit("Scaled %d UV point(s) by %g." % (n, k))

    def _snap_step(self):
        try:
            return max(0.0, float(self.snap_v.get()))
        except Exception:
            return 0.0

    def _snap(self):
        step = self._snap_step()
        if step <= 0:
            self.app.log("UV snap: give a step above 0.")
            return
        self.app.push_undo("snap UVs")
        n = ME.snap_uvs(self.obj, self._target_uvs(), step)
        self._commit("Snapped %d UV point(s) to %g." % (n, step))

    def _rotate(self, deg):
        self.app.push_undo("rotate UVs")
        n = ME.rotate_uvs(self.obj, self._target_uvs(), deg)
        self._commit("Rotated %d UV point(s) by %g°." % (n, deg))

    def _flip(self, axis):
        self.app.push_undo("flip UVs")
        n = ME.flip_uvs(self.obj, self._target_uvs(), axis)
        self._commit("Flipped %d UV point(s) in %s." % (n, axis.upper()))

    def _pick_run(self):
        try:
            self.run_i = max(0, self.run_cb.current())
        except Exception:
            self.run_i = 0
        self.sel = set()
        self.refresh()

    def _close(self):
        try:
            self.app._uv_editor = None
        except Exception:
            pass
        self.destroy()


def open_for(app, obj):
    cur = getattr(app, "_uv_editor", None)
    if cur is not None:
        try:
            if cur.winfo_exists():
                cur.obj = obj
                cur.title("UV editor - %s" % obj.name)
                cur.run_i = 0
                cur.sel = set()
                cur.refresh()
                cur.lift()
                return cur
        except Exception:
            pass
    win = UVEditor(app, obj)
    app._uv_editor = win
    return win
