import os
import re
import shutil
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import wr_skins as SK
import wr_startanim as SA

NONE = "(none)"
ACTS = "acts as %s"
PLAYS = "only plays its animations"


def _files(folder):
    try:
        return {f[:-4].lower(): os.path.join(folder, f) for f in os.listdir(folder)
                if f.lower().endswith(".tpl") and f.lower() != "ui.tpl"}
    except OSError:
        return {}


class AddModelWindow(object):

    def __init__(self, app, pick=None):
        import wr_modelview as MV
        import wr_tplfile as T
        from wr_lgedit import THEME
        self.app, self.T, TH = app, T, THEME
        self.model = None
        self.auto = ""
        self.job = None
        w = self.win = tk.Toplevel(app.root)
        w.title("Add a model (.tpl)")
        w.configure(bg=TH["bg_panel"])
        w.geometry("1040x640")
        w.minsize(860, 560)
        w.protocol("WM_DELETE_WINDOW", self.close)
        left = ttk.Frame(w)
        left.pack(side="left", fill="y", padx=8, pady=8)
        ttk.Label(left, text="Find").pack(anchor="w")
        self.find_v = tk.StringVar()
        e = tk.Entry(left, textvariable=self.find_v, bg=TH["bg_field"], fg=TH["fg_text"], insertbackground=TH["fg_text"])
        e.pack(fill="x")
        self.find_v.trace_add("write", lambda *_a: self.fill())
        box = ttk.Frame(left)
        box.pack(fill="both", expand=True, pady=4)
        self.lb = tk.Listbox(box, width=30, exportselection=False, bg=TH["bg_field"], fg=TH["fg_text"],
                             selectbackground=TH["accent"], font=TH["font_small"])
        sb = ttk.Scrollbar(box, command=self.lb.yview)
        self.lb.config(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.lb.pack(side="left", fill="both", expand=True)
        self.lb.bind("<<ListboxSelect>>", lambda _e: self.picked())
        ttk.Button(left, text="Bring a .tpl in\u2026", command=self.bring).pack(fill="x")

        right = ttk.Frame(w)
        right.pack(side="right", fill="y", padx=8, pady=8)
        right.columnconfigure(1, weight=1)

        def row(r, label, wd):
            ttk.Label(right, text=label).grid(row=r, column=0, sticky="w", padx=(0, 8), pady=3)
            wd.grid(row=r, column=1, sticky="we", pady=3)
            return wd
        self.name_v, self.act_v = tk.StringVar(), tk.StringVar()
        self.start_v, self.trig_v, self.then_v = tk.StringVar(), tk.StringVar(value=NONE), tk.StringVar(value=NONE)
        self.loop_v, self.copy_v = tk.BooleanVar(value=True), tk.BooleanVar(value=False)
        row(0, "Name", tk.Entry(right, textvariable=self.name_v, bg=TH["bg_field"], fg=TH["fg_text"],
                                insertbackground=TH["fg_text"]))
        self.act_c = row(1, "In the game it", ttk.Combobox(right, textvariable=self.act_v, state="readonly", width=30))
        self.act_c.bind("<<ComboboxSelected>>", lambda _e: self.acted())
        ttk.Label(right, text="Animations", font=TH["font_head"]).grid(row=3, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self.look_v = tk.StringVar()
        self.look = {}
        self.own_tex = {}
        lk = ttk.Frame(right)
        ttk.Label(right, text="Looks like").grid(row=2, column=0, sticky="w", padx=(0, 8), pady=3)
        lk.grid(row=2, column=1, sticky="we", pady=3)
        self.look_c = ttk.Combobox(lk, textvariable=self.look_v, state="readonly", width=20)
        self.look_c.pack(side="left", fill="x", expand=True)
        self.look_c.bind("<<ComboboxSelected>>", lambda _e: self.dress())
        self.tex_b = ttk.Button(lk, text="Textures\u2026", command=self.textures)
        self.tex_b.pack(side="left", padx=(4, 0))
        self.start_c = row(4, "From the start", ttk.Combobox(right, textvariable=self.start_v, state="readonly"))
        self.start_c.bind("<<ComboboxSelected>>", lambda _e: self.watch(self.start_v.get()))
        self.loop_c = ttk.Checkbutton(right, text="Repeat it", variable=self.loop_v)
        self.loop_c.grid(row=5, column=1, sticky="w")
        self.trig_c = row(6, "When you walk in", ttk.Combobox(right, textvariable=self.trig_v, state="readonly"))
        self.trig_c.bind("<<ComboboxSelected>>", lambda _e: self.watch(self.trig_v.get()))
        self.then_c = row(7, "Then repeat", ttk.Combobox(right, textvariable=self.then_v, state="readonly"))
        self.then_c.bind("<<ComboboxSelected>>", lambda _e: self.watch(self.then_v.get()))
        self.copy_c = ttk.Checkbutton(right, text="Copy the model into the level file", variable=self.copy_v)
        self.copy_c.grid(row=8, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self.info = ttk.Label(right, text="", font=TH["font_small"], foreground=TH["fg_dim"], justify="left", wraplength=330)
        self.info.grid(row=10, column=0, columnspan=2, sticky="w", pady=6)
        ab = ttk.Frame(right)
        ab.grid(row=9, column=0, columnspan=2, sticky="nswe", pady=(6, 0))
        right.rowconfigure(9, weight=1, minsize=70)
        self.anims = tk.Listbox(ab, height=5, exportselection=False, bg=TH["bg_field"], fg=TH["fg_text"],
                                selectbackground=TH["accent"], font=TH["font_small"])
        asb = ttk.Scrollbar(ab, command=self.anims.yview)
        self.anims.config(yscrollcommand=asb.set)
        asb.pack(side="right", fill="y")
        self.anims.pack(side="left", fill="both", expand=True)
        self.anims.bind("<<ListboxSelect>>", lambda _e: self.anims.curselection() and self.watch(self.qs[self.anims.curselection()[0]].name))
        ttk.Button(right, text="Animate this model\u2026", command=self.animate).grid(row=11, column=0, columnspan=2, sticky="we", pady=2)
        bar = ttk.Frame(right)
        bar.grid(row=12, column=0, columnspan=2, sticky="e", pady=10)
        ttk.Button(bar, text="Add to the level", command=self.add).pack(side="left", padx=4)
        ttk.Button(bar, text="Close", command=self.close).pack(side="left")

        mid = ttk.Frame(w)
        mid.pack(side="left", fill="both", expand=True, pady=8)
        self.view = MV.ModelView(mid, app, width=420, height=420)
        self.view.pack(fill="both", expand=True)
        r = ttk.Frame(mid)
        r.pack(fill="x")
        ttk.Label(r, text="Watch").pack(side="left")
        self.watch_v = tk.StringVar()
        self.watch_c = ttk.Combobox(r, textvariable=self.watch_v, state="readonly")
        self.watch_c.pack(side="left", padx=4)
        self.watch_c.bind("<<ComboboxSelected>>", lambda _e: self.watch(self.watch_v.get()))
        self.watch_l = ttk.Label(r, text="drag: turn   Shift+drag: up, down, sideways   wheel: zoom")
        self.watch_l.pack(side="left")
        self.scan(pick)

    def scan(self, pick=None):
        app = self.app
        self.all = _files(app._database_dir() or "")
        self.own = _files(app.pj_sub("database") or "")
        self.all.update(self.own)
        self.fill(pick)

    def fill(self, pick=None):
        q = self.find_v.get().strip().lower()
        self.names = sorted((n for n in self.all if q in n), key=lambda n: (n not in self.own, n))
        self.lb.delete(0, "end")
        for n in self.names:
            self.lb.insert("end", n + ("   (project)" if n in self.own else ""))
        want = (pick or "").lower()
        if want in self.names:
            i = self.names.index(want)
            self.lb.selection_set(i)
            self.lb.see(i)
            self.win.after(80, self.picked)

    def picked(self):
        s = self.lb.curselection()
        if not s:
            return
        n = self.names[s[0]]
        try:
            m = self.T.load(self.all[n])
        except Exception as ex:
            self.model = None
            self.info.config(text="%s.tpl could not be read: %s" % (n, ex))
            return
        self.tpl, self.model = n, m
        self.view.set_model(m)
        self.qs = m.sequences()
        names = [q.name for q in self.qs]
        kinds = SK.classes(n, m.cls)
        self.act_c.config(values=[PLAYS] + [ACTS % c for c in kinds], height=min(20, 1 + len(kinds)))
        kind = (m.cls or "").lower()
        self.act_v.set(ACTS % m.cls if kind and kind != "dynamic" and (not names or kind.startswith(("sfx_", "item", "trampoline")))
                       else PLAYS)
        self.watch_c.config(values=names)
        self.anims.delete(0, "end")
        for q in self.qs:
            self.anims.insert("end", "%s   %.1f s" % (q.name, q.duration_ms / 1000.0))
        self.start_c.config(values=names or [NONE])
        for c in (self.trig_c, self.then_c):
            c.config(values=[NONE] + names)
        self.start_v.set(next((x for x in names if "IDLE" in x.upper()), names[0] if names else NONE))
        self.trig_v.set(NONE)
        self.then_v.set(NONE)
        if self.name_v.get().strip() in ("", self.auto):
            self.auto = self.app.doc.unique_snia_name("Actor_" + n)
            self.name_v.set(self.auto)
        self.skinned = any(o["skin"] is not None for o in m.objects)
        if self.skinned:
            self.copy_v.set(False)
        self.copy_c.config(state="disabled" if self.skinned else "normal")
        self.looks = [("As it is", {})] if not SK.looks(n) else SK.looks(n, self.app.has_texture)
        self.own_tex = {}
        self.look_c.config(values=[a for a, _b in self.looks], height=min(20, len(self.looks)))
        self.look_v.set(self.looks[0][0])
        self.dress(draw=False)
        self.states()
        self.watch(self.start_v.get(), fit=True)

    def acts_as(self):
        v = self.act_v.get()
        return None if v == PLAYS else v[len(ACTS % ""):]

    def acted(self):
        self.states()
        self.dress()
        c = self.acts_as()
        seq = SK.class_look(c)["seq"] if c else None
        if seq and any(q.name == seq for q in self.qs):
            self.watch(seq)

    def dress(self, draw=True):
        c = self.acts_as()
        self.look_c.config(state="disabled" if c or len(self.looks) < 2 else "readonly")
        self.tex_b.config(state="disabled" if c else "normal")
        self.look = SK.class_look(c) if c else dict(self.looks[max(0, self.look_c.current())][1])
        if not c and self.own_tex:
            self.look["tex"] = dict(self.look.get("tex") or {}, **self.own_tex)
        self.view.gone = SK.hidden(self.model, self.look)
        self.view.swap = {a.lower(): b for a, b in (self.look.get("tex") or {}).items()}
        if draw and self.q is None:
            self.watch("")

    def textures(self):
        if self.model is None or self.acts_as():
            return
        gone, seen = SK.hidden(self.model, self.look), []
        for o in self.model.objects:
            if o["node"] not in gone:
                for t, _ix, _uv in o["groups"]:
                    n = (self.model.tex_names[t] if 0 <= t < len(self.model.tex_names) else "").lower()
                    if n and n not in seen:
                        seen.append(n)
        now = {a.lower(): b for a, b in (self.look.get("tex") or {}).items()}
        got = self.app._form("Textures of %s" % self.tpl, [
            (None, "Type another texture's name to swap it. New ones are made with Add > New texture.", "note", None, None)]
            + [(n, n, "str", now.get(n, n), None) for n in seen])
        if not got:
            return
        lost = [v for v in got.values() if v.strip() and not self.app.has_texture(v.strip())]
        if lost:
            messagebox.showinfo("Textures", "These textures were not found, so nothing was changed:\n\n%s" % "\n".join(lost), parent=self.win)
            return
        self.own_tex = {n: v.strip() for n, v in got.items() if v.strip() and v.strip().lower() != now.get(n, n).lower()} or self.own_tex
        self.dress()

    def dressed(self):
        if self.acts_as() or not (self.look.get("hide") or self.look.get("tex")):
            return self.model, self.tpl
        name = self.look_v.get() if self.looks[0][0] != "As it is" else "look"
        if self.own_tex:
            name += " own"
        return self.app.dressed_tpl(self.model, name, self.look)

    def states(self):
        plays = self.act_v.get() == PLAYS
        for c in (self.start_c, self.trig_c, self.then_c):
            c.config(state="readonly" if plays and self.qs else "disabled")
        self.loop_c.config(state="normal" if plays and self.qs else "disabled")
        n = len(self.qs)
        s = "%d animation%s. Click one to watch it." % (n, "" if n == 1 else "s") if n else "It has no animations."
        if not plays:
            s += "\n\nThe game decides which animation plays, because it behaves like the real thing."
        if self.skinned:
            s += "\n\nIt has a bending skin, so the game must load it from the database folder. A copy inside the level breaks the picture."
        if self.tpl in self.own:
            s += "\n\nIt belongs to this project and travels with it."
        self.info.config(text=s)

    def watch(self, name, fit=False):
        if self.job:
            self.win.after_cancel(self.job)
            self.job = None
        self.q = next((q for q in self.qs if q.name == name), None)
        self.watch_v.set(name if self.q else "")
        self.anims.selection_clear(0, "end")
        if self.q:
            i = self.qs.index(self.q)
            self.anims.selection_set(i)
            self.anims.see(i)
        self.t0 = time.perf_counter()
        if self.model is None:
            return
        self.view.show(self.model.pose(self.q.start if self.q else None), self.q.start if self.q else None)
        if fit:
            self.view.frame_all()
        if self.q:
            self.tick()

    def tick(self):
        if not self.win.winfo_exists() or self.q is None:
            return
        q = self.q
        d = max(0.05, q.duration_ms / 1000.0)
        f = q.start + (q.end - q.start) * (((time.perf_counter() - self.t0) % d) / d)
        self.view.show(self.model.pose(f), f)
        self.job = self.win.after(30, self.tick)

    def bring(self):
        p = filedialog.askopenfilename(parent=self.win, title="Bring a model in", filetypes=[("Will Rock model", "*.tpl")])
        if p:
            n = self.app.bring_tpl(p, self.win)
            if n:
                self.find_v.set("")
                self.scan(n)

    def animate(self):
        if self.model is not None:
            m, _tpl = self.dressed()
            if m is not None:
                self.app.animate_tpl(m.path, sequence=self.watch_v.get() or None)

    def add(self):
        if self.model is None:
            messagebox.showinfo("Add a model", "Pick a model in the list first.", parent=self.win)
            return
        plays = self.act_v.get() == PLAYS

        def val(v):
            return v.get() if plays and v.get() not in ("", NONE) else None
        model, tpl = self.dressed()
        if model is None:
            return
        s = self.app.place_tpl(model, tpl, self.name_v.get().strip() or self.auto, "dynamic" if plays else self.acts_as(),
                               val(self.start_v), self.loop_v.get(), val(self.trig_v), val(self.then_v), self.copy_v.get())
        if s is not None:
            self.auto = self.app.doc.unique_snia_name("Actor_" + self.tpl)
            self.name_v.set(self.auto)
            self.info.config(text="'%s' is in the level, in the middle of the view. Move it like any other object." % s.name)

    def close(self):
        if self.job:
            self.win.after_cancel(self.job)
        self.q = None
        self.view.close()
        self.app._addmodel = None
        self.win.destroy()


class TplModelMixin(object):

    def add_tpl_actor_dialog(self, pick=None):
        w = getattr(self, "_addmodel", None)
        if w is not None and w.win.winfo_exists():
            w.win.lift()
            return w
        if not self._database_dir() and not self.pj_sub("database"):
            messagebox.showinfo("Add a model", "Set the game folder first (Game > Set game folder), "
                                               "so the editor can find the models.")
            return None
        self._addmodel = AddModelWindow(self, pick)
        return self._addmodel

    def has_texture(self, name):
        import wr_lgedit_core as core
        n = (name or "").strip().lower()
        if n in core.STANDARD_TEXTURES:
            return True
        self.vp._ensure_tex_caches()
        return n in (self.vp._png_cache or {}) or n in (self.vp._pct_cache or {})

    def dressed_tpl(self, model, name, look):
        folder = self.pj_folder("database") or self._database_dir()
        try:
            out = SK.save(model.path, folder, name, look)
        except (ValueError, OSError) as ex:
            messagebox.showerror("Add a model", "This look could not be made:\n\n%s" % ex)
            return None, None
        import wr_gamedir as GD
        GD._TPL_INDEX.clear()
        self.log("The chosen look is in %s" % out)
        import wr_tplfile as T
        return T.load(out), os.path.splitext(os.path.basename(out))[0]

    def tpl_path_of(self, s):
        import wr_gamedir as GD
        t = (getattr(s, "tpl", "") or "").strip()
        p = (getattr(self.doc, "tpl_preview_src", None) or {}).get(t)
        if p and os.path.isfile(p):
            return p
        return GD.find_tpl(getattr(self, "game_root", None) or self._database_dir(), t) if t else None

    def animate_tpl_dialog(self):
        s = self.selection
        if s in (self.doc.snias or []):
            p = self.tpl_path_of(s)
            if p:
                return self.animate_tpl(p, s)
        w = self.add_tpl_actor_dialog()
        if w is not None:
            w.info.config(text="Pick a model in the list, then press 'Animate this model'.")
        return w

    def animate_tpl(self, path, snia=None, sequence=None):
        import wr_animator as AN
        try:
            return AN.AnimatorWindow(self, path, snia, sequence)
        except Exception as ex:
            messagebox.showerror("Animate a model", "%s could not be opened:\n\n%s" % (os.path.basename(path), ex))
            return None

    def _tpl_caches(self):
        import wr_gamedir as GD
        import wr_lgedit_core as core
        GD._TPL_INDEX.clear()
        core._EXT_MESH_CACHE.clear()
        core.EXT_PLAY_CACHE.clear()
        self.doc._ext_parts = None

    def _tpl_redraw(self):
        self.refresh_actor_preview(frame=False, quiet=True)
        self.refresh_tree()
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()

    def tpl_saved(self, path, seq, snia, first, loop):
        self._tpl_caches()
        stem = os.path.splitext(os.path.basename(path))[0]
        if snia is not None and snia in self.doc.snias:
            self.push_undo("use model")
            snia.tpl, snia.cls = stem, "dynamic"
            self._tpl_show(stem, path)
            if SA.choose(self.doc, snia.name, seq, loop) is None:
                self.log("There is no start_pos in this level, so nothing can start '%s' yet." % seq)
            self.select_entity(snia)
        self._tpl_redraw()
        w = getattr(self, "_addmodel", None)
        if w is not None and w.win.winfo_exists():
            w.scan(stem)
        self.log("Saved the animation %s in %s" % (seq, path))

    def _tpl_show(self, ref, path):
        pv = dict(getattr(self.doc, "tpl_preview_src", None) or {})
        pv[ref] = os.path.abspath(path)
        self.doc.tpl_preview_src = pv

    def bring_tpl(self, path, parent=None):
        import wr_lgedit_core as core
        import wr_tplfile as T
        from wr_animator import stock_name
        try:
            m = T.TplModel(path)
        except Exception as ex:
            messagebox.showerror("Bring a model in", "%s is not a model the game can read:\n\n%s"
                                 % (os.path.basename(path), ex), parent=parent)
            return None
        db = self.pj_folder("database") or self._database_dir()
        if not db:
            return None
        stem = re.sub(r"[^a-z0-9_\-]+", "_", os.path.splitext(os.path.basename(path))[0].lower()).strip("_")[:40] or "model"
        with open(path, "rb") as fh:
            blob = fh.read()
        name, n = stem, 1
        while True:
            dst = os.path.join(db, name + ".tpl")
            if os.path.isfile(dst):
                with open(dst, "rb") as fh:
                    if fh.read() == blob:
                        break
            elif not stock_name(name) or not self.pj_dir():
                shutil.copyfile(path, dst)
                break
            n += 1
            name = "%s_%d" % (stem, n)
        tex = self.pj_folder("textures") or (getattr(self, "game_dirs", None) or {}).get("textures")
        near = os.path.dirname(os.path.abspath(path))
        got, lost = 0, []
        game = (getattr(self, "game_dirs", None) or {}).get("textures")
        for t in sorted({x.lower() for x in T.missing_textures(m, [tex, game])} - set(core.STANDARD_TEXTURES)):
            t = os.path.splitext(os.path.basename(t))[0]
            src = next((p for d in (near, os.path.join(near, "textures"), os.path.join(os.path.dirname(near), "textures"))
                        for p in (os.path.join(d, t + ".pct"),) if os.path.isfile(p)), None)
            if src and tex:
                shutil.copyfile(src, os.path.join(tex, t + ".pct"))
                got += 1
            else:
                lost.append(t)
        self._tpl_caches()
        if got:
            self.rescan_textures()
        self.log("Brought in %s.tpl with %d texture(s)." % (name, got))
        if lost:
            messagebox.showinfo("Bring a model in", "The model is in, but these textures were not found beside it, so those "
                                "parts may be white:\n\n%s" % "\n".join(lost[:15]), parent=parent)
        return name

    def place_tpl(self, model, tpl, name, cls, start=None, loop=True, trig=None, then=None, copy_in=False):
        import wr_lgedit_core as core
        doc = self.doc
        name = doc.unique_snia_name(name)
        hit = self._surface_under_view()
        c = hit if hit is not None else self.vp.cam.focus
        step = float(getattr(self, "snap", 1.0) or 1.0)
        import wr_gridfit as GF
        x, y, z = GF.snap_point(self, c, step, (0, 2))
        self.push_undo("add model")
        ref = tpl
        if copy_in:
            ref = core.embed_tpl_file(doc, model.path, name, cls or None) or tpl
        if ref == tpl:
            self._tpl_show(tpl, model.path)
        if cls == "dynamic":
            w = model.world(model.pose(next((q.start for q in model.sequences() if q.name == start), None)))
            low = [v[:, 1].min() for v in model.posed(w) if len(v)]
            if low and abs(min(low)) <= 3.0:
                y -= float(min(low))
        s = doc.add_snia(name, x, y, z, tpl=ref, cls=cls or "", script="")
        if start and SA.choose(doc, s.name, start, loop) is None:
            messagebox.showinfo("Add a model", "The model is in, but this level has no start_pos, so the game cannot start "
                                               "its animation. Add the player start, then pick the animation again.")
        if trig:
            self.trigger_for(s, model, trig, then)
        self._tpl_redraw()
        self.select_entity(s)
        self.log("Added %s from %s.tpl." % (s.name, tpl))
        return s

    def trigger_for(self, s, model, trig, then=None):
        secs = next((q.duration_ms for q in model.sequences() if q.name == trig), 1000.0) / 1000.0
        body = ('[DOMAIN]\nheight = 16\n\n[DOM_ACTION]\nisActive = Yes\nisActOnce = Yes\n\n'
                '[ON_ACTIVATE]\nobjName = "%s"\ncmd = "START"\ns1_name = "%s"\nb1_isLoop = No\n' % (s.name, trig))
        if then:
            body += ('\n[ON_ACTIVATE_1]\nobjName = "%s"\ncmd = "START"\ns1_name = "%s"\nb1_isLoop = Yes\ndelay = %g\n'
                     % (s.name, then, round(max(0.1, secs), 2)))
        x, y, z = s.pos
        start = next((q for q in self.doc.snias if q.name.lower().startswith("start_pos")), None)
        side = -10 if start is not None and start.pos[2] < z else 10
        name = re.sub(r"[^a-z0-9_]+", "_", trig.lower())
        d = self.doc.add_domain_quad(self.doc.unique_object_name("&dom_action_%s_01" % name), x - 4, x + 4, z + side - 4, z + side + 4,
                                     y=y + 0.05, height=16, script=body)
        self.log("Walk into '%s' to play %s. Move it where you want it." % (d.name, trig))
        return d

    def _tpl_look_row(self, f, s, r, p, m, dyn):
        import wr_gamedir as GD
        import wr_tplfile as T
        stem = os.path.splitext(os.path.basename(p))[0].lower()
        base = next((b for b in SK.MODELS if stem == b or stem.startswith(b + "_")), None)
        if not dyn or base is None:
            return r
        src = p if stem == base else GD.find_tpl(getattr(self, "game_root", None) or self._database_dir(), base)
        rows = SK.looks(base, self.has_texture)
        now = next((n for n, _l in rows if stem == ("%s_%s" % (base, SK.slug(n)))[:44]), None)
        if not src or len(rows) < 2 or (stem != base and now is None):
            return r
        if stem != base and [q.name for q in T.brief(src).sequences()] != [q.name for q in m.sequences()]:
            return r
        v = tk.StringVar(value=now or ("(all at once)" if base == "player_mp" else rows[0][0]))
        ttk.Label(f, text="Looks like").grid(row=r, column=0, sticky="w")
        c = ttk.Combobox(f, textvariable=v, values=[n for n, _l in rows], state="readonly", height=20)
        c.grid(row=r, column=1, sticky="we")

        def change(_e=None):
            look = dict(rows)[v.get()]
            if look["hide"] or look["tex"]:
                got, stem_ = self.dressed_tpl(T.load(src), v.get(), look)
                if got is None:
                    return
                path = got.path
            else:
                path, stem_ = src, base
            self.push_undo("change look")
            s.tpl = stem_
            self._tpl_show(stem_, path)
            self._tpl_redraw()
            self.select_entity(s)
        c.bind("<<ComboboxSelected>>", change)
        return r + 1

    def _tpl_anim_pane(self, f, s, r):
        from wr_lgedit import THEME
        import wr_tplfile as T
        p = self.tpl_path_of(s)
        if not p:
            return r
        try:
            m = T.brief(p)
        except Exception:
            return r
        names = [q.name for q in m.sequences()]
        dyn = (s.cls or "").strip().lower() == "dynamic" or (not (s.cls or "").strip() and m.cls == "dynamic")
        r = self._tpl_look_row(f, s, r, p, m, dyn)
        ttk.Separator(f, orient="horizontal").grid(row=r, column=0, columnspan=2, sticky="we", pady=(8, 4))
        ttk.Label(f, text="Animations", font=THEME["font_head"]).grid(row=r + 1, column=0, columnspan=2, sticky="w")
        r += 2
        if dyn and names:
            now = SA.get(self.doc).get(s.name)
            v = tk.StringVar(value=now[0] if now else names[0])
            lv = tk.BooleanVar(value=now[1] if now else True)
            ttk.Label(f, text="From the start").grid(row=r, column=0, sticky="w")
            c = ttk.Combobox(f, textvariable=v, values=names, state="readonly")
            c.grid(row=r, column=1, sticky="we")

            def change(_e=None):
                self.push_undo("start animation")
                if SA.choose(self.doc, s.name, v.get(), lv.get()) is None:
                    self.log("This level has no start_pos, so the game cannot start the animation.")
                self._tpl_redraw()
                self.log("%s plays %s%s from the start." % (s.name, v.get(), ", repeating," if lv.get() else " once"))
            c.bind("<<ComboboxSelected>>", change)
            ttk.Checkbutton(f, text="Repeat it", variable=lv, command=change).grid(row=r + 1, column=1, sticky="w")
            r += 2

            def trigger():
                got = self._form("Play it when you walk in", [("a", "Play", "choice", v.get(), names),
                                                              ("b", "Then repeat", "choice", NONE, [NONE] + names)])
                if got:
                    self.push_undo("add trigger")
                    self.trigger_for(s, m, got["a"], None if got["b"] == NONE else got["b"])
                    self._tpl_redraw()
            ttk.Button(f, text="Play one when you walk in\u2026", command=trigger).grid(row=r, column=0, columnspan=2, sticky="we")
            r += 1
        elif names:
            ttk.Label(f, text="%d in this model. The game picks them, because it acts as %s." % (len(names), s.cls or m.cls or "its own class"),
                      font=THEME["font_small"], foreground=THEME["fg_dim"], wraplength=250, justify="left").grid(
                row=r, column=0, columnspan=2, sticky="w")
            r += 1
        ttk.Button(f, text="Animate this model\u2026", command=lambda: self.animate_tpl(p, s)).grid(
            row=r, column=0, columnspan=2, sticky="we")
        ttk.Button(f, text="Turn into objects\u2026", command=lambda: self.model_to_objects(snias=[s])).grid(
            row=r + 1, column=0, columnspan=2, sticky="we")
        return r + 2
