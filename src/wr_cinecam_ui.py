from wr_sheets import tpl_sheets
import wr_beat as BT
import math
import os
import wr_extrafiles as XF
import time
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

import wr_cinema as CN
import wr_cinecam as CC
import wr_ease as EZ

HELP = (
    "K            key the viewport camera at the current frame (position, look-at, FOV)\n"
    "Shift+K      key, then step forward by the step\n"
    "Look through the camera: the viewport follows the path while you scrub or play.\n"
    "Turn it off, fly to the next shot with W A S D / right mouse, then K.\n"
    "Cut here    the camera jumps at this frame instead of flying (a new shot)\n"
    "Curve: drag diamonds to retime, squares to change a value, double-click adds,\n"
    "Delete removes. Between keys: flowing = one smooth flight, snap = waits, then jumps.\n"
    "From this key on = the same for one key only. Ctrl while dragging = no snapping.\n"
    "Music sync tools = line the keys up with the beats of a song.\n"
    "Apply writes one key per frame to the level (the game's own format) and\n"
    "saves the editable keys beside the level file (<level>.cine.json).")


class _Provider(object):

    def __init__(self, win):
        self.w = win

    def tracks(self):
        return self.w.rig.tracks()

    def owner(self):
        return self.w.rig

    def snap_value(self, row, v):
        return self.w.opts.value(("move", "move", "", "turn")[row], v)

    def active(self):
        return self.w.row

    def set_active(self, i):
        self.w.row = i

    def changed(self):
        self.w.changed()

    def scrubbed(self, f):
        self.w.goto(f)

    def frame(self):
        return self.w.frame

    def select(self, track, i):
        pass


class CineWindow(object):

    def __init__(self, app):
        from wr_lgedit import THEME
        import wr_kfcurve as KC
        self.T = THEME
        self.app = app
        self.rig = CC.CineRig()
        self.row = 0
        self.frame = 0.0
        self.playing = False
        self.dirty = False
        self._load()

        w = self.win = tk.Toplevel(app.root)
        w.title("Cinematic camera")
        w.configure(bg=THEME["bg_panel"])
        w.geometry("%dx%d" % (min(1280, w.winfo_screenwidth() - 40), min(780, w.winfo_screenheight() - 90)))
        w.transient(app.root)
        w.protocol("WM_DELETE_WINDOW", self.close)
        for seq in ("<KeyPress-k>", "<KeyPress-K>"):
            w.bind(seq, lambda e: self.key_here(step=bool(e.state & 1)))
        w.bind("<space>", lambda _e: self.toggle_play())

        top = ttk.Frame(w)
        top.pack(fill="both", expand=True, padx=8, pady=6)
        left = ttk.Frame(top)
        left.pack(side="left", fill="y", padx=(0, 8))
        ttk.Label(left, text="Cutscenes", font=THEME["font_head"]).pack(anchor="w")
        self.shots = tk.Listbox(left, width=34, height=14, bg=THEME["bg_field"], fg=THEME["fg_text"],
                                selectbackground=THEME["accent"], exportselection=False,
                                font=THEME["font_small"])
        self.shots.pack(fill="y", expand=False)
        self.shots.bind("<<ListboxSelect>>", lambda _e: self.pick_shot())
        ttk.Button(left, text="New cutscene…", command=self.new_shot).pack(fill="x", pady=(4, 0))
        ttk.Label(left, text="", font=THEME["font_small"]).pack()
        ttk.Label(left, text="Between keys").pack(anchor="w")
        self.mode_v = tk.StringVar(value=self.rig.mode)
        cb = ttk.Combobox(left, textvariable=self.mode_v, values=CC.MODES, state="readonly", width=16)
        cb.pack(anchor="w")
        cb.bind("<<ComboboxSelected>>", lambda _e: self.set_mode())
        self.look_v = tk.BooleanVar(value=True)
        ttk.Checkbutton(left, text="Look through the camera", variable=self.look_v,
                        command=lambda: self.goto(self.frame)).pack(anchor="w", pady=(8, 0))
        self.music_v = tk.BooleanVar(value=bool(app._load_cfg_value("cine_music_tools", False)))
        ttk.Checkbutton(left, text="Music sync tools", variable=self.music_v,
                        command=self.show_music).pack(anchor="w", pady=(2, 0))
        ttk.Label(left, text="Import the level's path, one key every").pack(anchor="w", pady=(10, 0))
        row = ttk.Frame(left)
        row.pack(anchor="w")
        self.imp_v = tk.StringVar(value="10")
        tk.Entry(row, textvariable=self.imp_v, width=5, bg=THEME["bg_field"], fg=THEME["fg_text"],
                 insertbackground=THEME["fg_text"]).pack(side="left")
        ttk.Label(row, text=" frames ").pack(side="left")
        ttk.Button(row, text="Import", command=self.import_level).pack(side="left")
        tk.Label(left, text=HELP, justify="left", bg=THEME["bg_panel"], fg=THEME["fg_dim"],
                 font=THEME["font_small"], wraplength=250).pack(anchor="w", pady=(10, 0))

        right = ttk.Frame(top)
        right.pack(side="left", fill="both", expand=True)
        self.head = ttk.Label(right, text="", font=THEME["font_head"])
        self.head.pack(anchor="w")
        self.curve = KC.CurveEditor(right, _Provider(self), THEME, height=250)
        self.curve.pack(fill="both", expand=True, pady=(4, 4))

        self.opts = EZ.OptionsRow(right, THEME, lambda: self.rig, lambda: getattr(self, "curve", None), self.changed)
        self.opts.apply()
        self.opts.pack(fill="x", pady=(2, 2))

        self.beats = BT.BeatRow(right, self, THEME)
        self.curve.beats = lambda: self.beats.beat
        self.show_music(save=False)

        b1 = ttk.Frame(right)
        b1.pack(fill="x", pady=2)
        ttk.Label(b1, text="Frame").pack(side="left")
        self.frame_v = tk.StringVar(value="0")
        e = tk.Entry(b1, textvariable=self.frame_v, width=7, bg=THEME["bg_field"], fg=THEME["fg_text"],
                     insertbackground=THEME["fg_text"])
        e.pack(side="left", padx=(4, 8))
        e.bind("<Return>", lambda _e: self.goto(self._num(self.frame_v, self.frame)))
        ttk.Label(b1, text="step").pack(side="left")
        self.step_v = tk.StringVar(value="30")
        tk.Entry(b1, textvariable=self.step_v, width=5, bg=THEME["bg_field"], fg=THEME["fg_text"],
                 insertbackground=THEME["fg_text"]).pack(side="left", padx=(4, 8))
        for txt, cmd in (("|◀", lambda: self.goto(self.rig.frame_range()[0])), ("◀ key", lambda: self.jump_key(-1)),
                         ("▶ Play / ❚❚", self.toggle_play), ("key ▶", lambda: self.jump_key(1)),
                         ("Frame all", self.curve.frame_all)):
            ttk.Button(b1, text=txt, command=cmd).pack(side="left", padx=(0, 4))

        b2 = ttk.Frame(right)
        b2.pack(fill="x", pady=2)
        for txt, cmd in (("Key camera (K)", self.key_here),
                         ("Key position only", lambda: self.key_here(what="eye")),
                         ("Key look-at only", lambda: self.key_here(what="target")),
                         ("Key FOV…", self.key_fov),
                         ("Key roll…", self.key_roll),
                         ("Delete keys here", self.delete_here)):
            ttk.Button(b2, text=txt, command=cmd).pack(side="left", padx=(0, 4))
        b3 = ttk.Frame(right)
        b3.pack(fill="x", pady=2)
        for txt, cmd in (("Span / speed…", self.span_dialog), ("Cut here", self.cut_here), ("Remove cut", self.uncut_here),
                         ("Move whole path…", self.offset_path)):
            ttk.Button(b3, text=txt, command=cmd).pack(side="left", padx=(0, 4))
        mb = ttk.Menubutton(b3, text="More ▾")
        mn = tk.Menu(mb, tearoff=0, bg=THEME["bg_field"], fg=THEME["fg_text"], activebackground=THEME["accent"])
        for it in (("Look at the selected thing (key)", self.look_at_selected),
                   ("Fly around the selected thing…", self.orbit_selected),
                   ("Camera shake…", self.add_shake), ("Remove the shake here", self.remove_shake), None,
                   ("Hold still here…", lambda: self.time_tool("hold")),
                   ("Faster / slower…", lambda: self.time_tool("speed")),
                   ("Play it backwards", lambda: self.time_tool("reverse")), None,
                   ("Copy this camera", self.copy_view), ("Paste the camera here", self.paste_view)):
            if it is None:
                mn.add_separator()
            else:
                mn.add_command(label=it[0], command=it[1])
        mb["menu"] = mn
        mb.pack(side="left")
        bar = ttk.Frame(right)
        bar.pack(fill="x", pady=(6, 0))
        self.status = ttk.Label(bar, text="", foreground=THEME["fg_dim"], font=THEME["font_small"])
        self.status.pack(side="left")
        ttk.Button(bar, text="Close", command=self.close).pack(side="right")
        ttk.Button(bar, text="Apply to level", command=self.apply).pack(side="right", padx=(0, 6))

        self.fill_shots()
        self.save_view = (list(app.vp.cam.focus), app.vp.cam.dist, app.vp.cam.yaw, app.vp.cam.pitch,
                          app.vp.cam.fov)
        app._cine_override = None
        self.changed(dirty=False)
        self.curve.frame_all()

    def show_music(self, save=True):
        on = bool(self.music_v.get())
        self.beats.beat.hidden = not on
        if on:
            self.beats.pack(fill="x", pady=(2, 2), after=self.opts)
        else:
            self.beats.pack_forget()
        if save:
            self.app._save_cfg_value("cine_music_tools", on)
            self.beats.again()
            self.beats.push()
            self.curve.redraw()

    def _num(self, var, default):
        try:
            return float(var.get())
        except (ValueError, tk.TclError):
            return default

    def sidecar(self, write=False):
        p = getattr(self.app.doc, "source_path", None)
        return XF.write_path(p, "cine") if write else XF.read_path(p, "cine")

    def _load(self):
        sc = self.sidecar()
        if sc and os.path.isfile(sc):
            try:
                self.rig.from_json(open(sc, encoding="utf-8").read())
                return
            except Exception:
                pass
        path = self.app._camera_path()
        if path:
            fk = []
            src = getattr(self.app.doc, "_source_bytes", None)
            if src:
                fk = CC.read_fov_spline(src)
            self.rig.import_path(path, 10, fk)

    def import_level(self):
        path = self.app._camera_path()
        if not path:
            messagebox.showinfo("Cinematic camera", "This level has no camera path yet - key one.", parent=self.win)
            return
        if self.rig.eye.keys and not messagebox.askyesno(
                "Cinematic camera", "Replace your keys with the level's path?", parent=self.win):
            return
        src = getattr(self.app.doc, "_source_bytes", None)
        n = self.rig.import_path(path, int(self._num(self.imp_v, 10)), CC.read_fov_spline(src) if src else [])
        self.mode_v.set(self.rig.mode)
        self.changed()
        self.curve.frame_all()
        self.status.config(text="Imported %d keys, %d cut(s)." % (n, len(self.rig.cuts)))

    def shots_list(self):
        out = []
        for c in self.app._cinematics():
            out.append((c.name, c.start, c.end, c.duration_ms))
        for s in getattr(self, "_new_shots", []):
            out.append(s)
        return out

    def fill_shots(self):
        self.shots.delete(0, "end")
        self.shots.insert("end", "(whole path)")
        for nm, a, b, ms in self.shots_list():
            fps = (b - a) / (ms / 1000.0) if ms > 0 else 30.0
            self.shots.insert("end", "%-20s %5.0f-%-5.0f %4.1f fps" % (nm[:20], a, b, fps))

    def pick_shot(self):
        i = (self.shots.curselection() or [0])[0]
        if i == 0:
            lo, hi = self.rig.frame_range()
        else:
            _nm, lo, hi, _ms = self.shots_list()[i - 1]
        pad = max(1.0, (hi - lo) * 0.04)
        self.curve.f0, self.curve.f1 = lo - pad, hi + pad
        self.curve.redraw()
        self.goto(lo)
        self.beats.show()
        self.curve.redraw()

    def new_shot(self):
        lo, hi = self.rig.frame_range()
        shots = self.shots_list()
        if shots:
            start = max(b for _n, _a, b, _m in shots) + 1.0
            length = 150
        else:
            start = lo if self.rig.eye.keys else 0.0
            length = max(30, int(round(hi - lo))) if self.rig.eye.keys else 150
        r = self.app._form("New cutscene", [
            ("name", "Name", "str", CN._unique_cinema_name(self.app.doc), None),
            ("start", "First frame", "float", start, None),
            ("frames", "Length in frames", "int", length, None),
            ("fps", "Frames per second", "float", 30.0, None),
        ] + ([("bars", "Or length in bars at %g BPM (0 = use the frames)" % self.beats.beat.bpm, "float", 0.0, None)]
             if self.music_v.get() else []) + [
            ("locks", "nmbLocks (0 = plays at level start)", "int", 1, None),
            (None, "The new cutscene is a span of the level's single camera path.\n"
                   "Key its camera inside that span, then Apply.", "note", None, None)])
        if not r:
            return
        a = float(r["start"])
        length = max(1, int(r["frames"]))
        if r.get("bars", 0) > 0:
            bt = self.beats.beat
            length = max(1, int(round(r["bars"] * bt.per_bar * 60.0 / bt.bpm * max(1.0, float(r["fps"])))))
        b = a + length
        ms = (b - a) / max(1.0, float(r["fps"])) * 1000.0
        self._new_shots = getattr(self, "_new_shots", []) + [(r["name"], a, b, ms)]
        self._new_locks = dict(getattr(self, "_new_locks", {}), **{r["name"]: int(r["locks"])})
        cam = self.app.vp.cam
        had = bool(self.rig.eye.keys) and self.rig.frame_range()[0] < a
        self.rig.key_camera(a, cam.eye(), list(cam.focus), cam.fov)
        if had and a not in self.rig.cuts:
            self.rig.cuts.append(a)
            self.rig.cuts.sort()
        self.fill_shots()
        self.shots.selection_clear(0, "end")
        self.shots.selection_set("end")
        self.pick_shot()
        self.changed()

    def span_dialog(self):
        i = (self.shots.curselection() or [0])[0]
        if i == 0:
            messagebox.showinfo("Cinematic camera", "Pick a cutscene in the list first.", parent=self.win)
            return
        nm, a, b, ms = self.shots_list()[i - 1]
        fps = (b - a) / (ms / 1000.0) if ms > 0 else 30.0
        lo, hi = self.rig.frame_range()
        r = self.app._form("Span / speed of %s" % nm, [
            (None, "Your camera keys run from frame %g to %g. The cutscene plays the\n"
                   "frames below at this speed (more frames per second = faster)." % (lo, hi), "note", None, None),
            ("start", "First frame", "float", a, None),
            ("end", "Last frame", "float", b, None),
            ("fps", "Frames per second", "float", round(fps, 2), None),
            ("fades", "Fade in at the start and out at the end (fixes a black screen)", "bool", True, None),
            ("fin", "Fade-in length (frames)", "int", 5, None),
            ("fout", "Fade-out length (frames)", "int", 2, None)])
        if not r:
            return
        a2, b2 = float(r["start"]), float(r["end"])
        if b2 <= a2:
            return
        ms2 = (b2 - a2) / max(0.1, float(r["fps"])) * 1000.0
        if r.get("fades"):
            self._refade(nm, a2, b2, int(r.get("fin", 5)), int(r.get("fout", 2)))
        new = getattr(self, "_new_shots", [])
        for k, t in enumerate(new):
            if t[0] == nm:
                new[k] = (nm, a2, b2, ms2)
                self.fill_shots()
                self.status.config(text="%s: %g-%g at %g fps (applied with Apply)." % (nm, a2, b2, r["fps"]))
                return
        import wr_keyframe as KF
        import obj_to_lg as W
        import wr_actorlib as AL
        doc = self.app.doc
        ov = dict(getattr(doc, "tpl_overrides", None) or {})
        if nm in ov:
            buf = ov[nm].to_bytes(0)
        else:
            buf = getattr(doc, "_source_bytes", None) or b""
        blk = next(((s0, e0) for n0, _c, s0, e0 in KF.template_blocks(buf) if n0 == nm), None)
        if blk is None:
            messagebox.showinfo("Cinematic camera", "Could not find %s's template." % nm, parent=self.win)
            return
        an = KF.read_animation(buf, blk[0], blk[1], nm)
        q = an.sequences[0]
        q.start, q.end, q.duration_ms = a2, b2, ms2
        q.span = abs(b2 - a2)
        ch = KF.patch_template(buf, nm, an, W, AL)
        if ch is None:
            messagebox.showinfo("Cinematic camera", "Could not rewrite %s." % nm, parent=self.win)
            return
        self.app.push_undo("cutscene span")
        ov[nm] = ch
        doc.tpl_overrides = ov
        doc.dirty = True
        self.app._cins_key = None
        self.fill_shots()
        self.status.config(text="%s now plays %g-%g at %g fps. Save the level." % (nm, a2, b2, r["fps"]))
        self.app.log("Cutscene %s: frames %g-%g, %.0f ms. Its [FRAME_n] fades may need moving to the new range "
                     "(its anchor's Template script)." % (nm, a2, b2, ms2))

    def _refade(self, nm, a, b, fin, fout):
        import re
        doc = self.app.doc
        cur = (getattr(doc, "tpl_script_edits", None) or {}).get(nm)
        if cur is None:
            cur = (tpl_sheets(doc)).get(nm, "") or "[CINEMA]\r\nnmbLocks = 1\r\n"
        head, frames, sec = [], {}, None
        for line in cur.replace("\r\n", "\n").split("\n"):
            t = line.strip()
            m = re.match(r"\[FRAME_(-?[\d.]+)\]$", t, re.I)
            if m:
                sec = ("F", float(m.group(1)))
                frames.setdefault(sec[1], [])
                continue
            if t.startswith("[") and t.endswith("]"):
                sec = None
                head.append(line)
                continue
            if sec is None:
                head.append(line)
            elif t and not t.lower().startswith("fade_"):
                frames[sec[1]].append(t)
        out = {}
        for f, keys in frames.items():
            if keys:
                out.setdefault(min(max(f, a), b), []).extend(keys)
        out.setdefault(a, []).extend(["fade_FrameLen = 0", "fade_IsOut = Yes"])
        out.setdefault(min(a + 1, b), []).extend(["fade_FrameLen = %d" % fin, "fade_IsOut = No"])
        out.setdefault(max(b - fout, a + 1), []).extend(["fade_FrameLen = %d" % fout, "fade_IsOut = Yes"])
        lines = [l for l in head]
        while lines and not lines[-1].strip():
            lines.pop()
        for f in sorted(out):
            lines += ["", "[FRAME_%g]" % f] + out[f]
        doc.tpl_script_edits = dict(getattr(doc, "tpl_script_edits", None) or {})
        doc.tpl_script_edits[nm] = "\r\n".join(lines).strip() + "\r\n"
        doc.dirty = True

    def set_mode(self):
        self.rig.mode = self.mode_v.get()
        self.changed()

    def changed(self, dirty=True):
        if dirty:
            self.dirty = True
        lo, hi = self.rig.frame_range()
        self.head.config(text="%d keys   frames %g - %g   cuts %s%s" % (
            len(self.rig.key_frames()), lo, hi, ", ".join("%g" % c for c in self.rig.cuts) or "none",
            "   (not applied)" if self.dirty else ""))
        self.app._cine_override = self.rig.to_path() if self.rig.eye.keys else None
        self._show_markers()
        self.curve.redraw()
        self.goto(self.frame, redraw_curve=False)

    def _show_markers(self):
        app = self.app
        if not self.rig.eye.keys:
            app.motion_path = None
            app.motion_path_keys = None
            return
        app.motion_path = [(f, v) for f, v in self.rig.bake()[0]]
        app.motion_path_keys = [v for _f, v in self.rig.eye.keys]
        app.motion_path_frame = self.frame

    def goto(self, f, redraw_curve=True):
        self.frame = float(f)
        self.frame_v.set("%g" % round(self.frame, 2))
        self.app.motion_path_frame = self.frame
        s = self.rig.sample(self.frame)
        if s and self.look_v.get():
            self.app._cine_view(s[0], s[1], s[2])
        else:
            self.app.vp.request_redraw()
        if redraw_curve:
            self.curve.redraw()
        self.opts.sync()
        if hasattr(self, "beats"):
            self.beats.show()

    def selected_point(self):
        pts = []
        for e in self.app.selected_entities():
            vs = getattr(e, "verts", None)
            if vs:
                pts.append(tuple((min(v[k] for v in vs) + max(v[k] for v in vs)) * 0.5 for k in range(3)))
            elif getattr(e, "pos", None):
                pts.append(tuple(e.pos))
        if not pts:
            self.status.config(text="Select something in the level first.")
            return None
        return tuple(sum(p[k] for p in pts) / len(pts) for k in range(3))

    def look_at_selected(self):
        p = self.selected_point()
        if p is None:
            return
        f = round(self.frame)
        if not self.rig.eye.keys:
            self.rig.key_camera(f, eye=self.app.vp.cam.eye(), fov=self.app.vp.cam.fov)
        self.rig.key_camera(f, target=p)
        self.status.config(text="Frame %d looks at the selected thing." % f)
        self.changed()

    def orbit_selected(self):
        p = self.selected_point()
        if p is None:
            return
        s = self.rig.sample(self.frame)
        e = s[0] if s else self.app.vp.cam.eye()
        away = max(0.5, math.hypot(e[0] - p[0], e[2] - p[2]))
        r = self.app._form("Fly around the selected thing", [
            ("deg", "How far around (degrees, minus = other way)", "float", 360.0, None),
            ("frames", "Takes (frames)", "int", 120, None),
            ("radius", "Distance", "float", round(away, 2), None),
            ("height", "Height above it", "float", round(e[1] - p[1], 2), None)])
        if r and r["frames"] > 0 and r["deg"]:
            self.orbit(p, e, r["deg"], int(r["frames"]), r["radius"], r["height"])

    def orbit(self, p, e, degrees, frames, radius, height):
        a0 = math.atan2(e[0] - p[0], e[2] - p[2])
        at, fov = float(round(self.frame)), (self.rig.sample(self.frame) or (0, 0, self.app.vp.cam.fov))[2]
        for t in self.rig.rows():
            t.keys = [k for k in t.keys if not at <= k[0] <= at + frames]
        n = max(2, int(math.ceil(abs(degrees) / 15.0)))
        for i in range(n + 1):
            a = a0 + math.radians(degrees) * i / n
            f = float(round(at + frames * i / float(n)))
            self.rig.key_camera(f, (p[0] + math.sin(a) * radius, p[1] + height, p[2] + math.cos(a) * radius), p, fov)
            self.rig.key_modes[round(f, 3)] = "flowing"
        self.rig.key_modes.pop(round(at + frames, 3), None)
        self.changed()
        self.curve.frame_all()

    def add_shake(self):
        r = self.app._form("Camera shake", [
            ("frames", "Shakes for (frames)", "int", 20, None),
            ("amount", "How strong (units)", "float", 0.3, None),
            ("speed", "How fast", "float", 1.0, None)])
        if r and r["frames"] > 0:
            a = float(round(self.frame))
            self.rig.shakes.append((a, a + r["frames"], float(r["amount"]), float(r["speed"])))
            self.status.config(text="Shake from frame %g to %g." % (a, a + r["frames"]))
            self.changed()

    def remove_shake(self):
        n = len(self.rig.shakes)
        self.rig.shakes = [s for s in self.rig.shakes if not s[0] <= self.frame <= s[1]]
        self.status.config(text="Removed %d shake(s)." % (n - len(self.rig.shakes)))
        self.changed()

    def copy_view(self):
        self.view_clip = self.rig.sample(self.frame)
        self.status.config(text="Copied the camera at frame %g." % self.frame)

    def paste_view(self):
        v = getattr(self, "view_clip", None)
        if v is None:
            self.status.config(text="Copy a camera first.")
            return
        self.rig.key_camera(round(self.frame), *v)
        self.changed()

    def time_tool(self, kind):
        if not self.rig.eye.keys:
            self.status.config(text="Key the camera first (K).")
            return
        i = (self.shots.curselection() or [0])[0]
        if i == 0 and len(self.shots_list()) > 1:
            self.status.config(text="Pick one cutscene in the list first.")
            return
        a, b = self.shots_list()[i - 1][1:3] if i else self.rig.frame_range()
        if kind == "reverse":
            self.apply_time(kind, 0, a, b)
            return
        row = (("n", "Stay still at frame %g for (frames)" % round(self.frame), "int", 30, None) if kind == "hold"
               else ("n", "Speed (2 = twice as fast, 0.5 = half)", "float", 2.0, None))
        r = self.app._form("Hold still" if kind == "hold" else "Faster / slower", [
            row, (None, "Set the cutscene's new length with Span / speed afterwards.", "note", None, None)])
        if r and r["n"] > 0:
            self.apply_time(kind, float(r["n"]), a, b)

    def apply_time(self, kind, n, a, b):
        rig = self.rig
        last = max([k[0] for t in rig.rows() for k in t.keys if a <= k[0] <= b] or [b])
        end = last + n if kind == "hold" else a + (last - a) / n if kind == "speed" else b
        later = [k[0] for t in rig.rows() for k in t.keys if k[0] > b]
        if later and end >= min(later):
            self.status.config(text="No room: the next cutscene starts at frame %g." % min(later))
            return False
        keep = [[k for k in t.keys if not a <= k[0] <= b] for t in rig.rows()]
        modes = {f: m for f, m in rig.key_modes.items() if not a <= f <= b}
        cuts = [c for c in rig.cuts if not a < c <= b]
        rig.cuts = [c for c in rig.cuts if a < c <= b]
        rig.key_modes = {f: m for f, m in rig.key_modes.items() if a <= f <= b}
        for t in rig.rows():
            t.keys = [k for k in t.keys if a <= k[0] <= b]
        if kind == "hold":
            rig.hold(self.frame, n)
        elif kind == "speed":
            rig.stretch(a, 1.0 / n)
        else:
            rig.reverse(a, b)
        for t, old in zip(rig.rows(), keep):
            t.keys = sorted(old + t.keys, key=lambda k: k[0])
        rig.key_modes.update(modes)
        rig.cuts = sorted(set(rig.cuts + cuts))
        self.changed()
        self.curve.frame_all()

    def key_here(self, what="all", step=False):
        cam = self.app.vp.cam
        eye, tgt, fov = cam.eye(), list(cam.focus), cam.fov
        step = self.opts.move()
        eye, tgt = tuple(EZ.stepped(c, step) for c in eye), tuple(EZ.stepped(c, step) for c in tgt)
        bt = self.beats.beat
        f = round(self.frame)
        if self.playing and bt.snapping():
            f = int(bt.nearest(self.frame))
        if what == "eye":
            self.rig.key_camera(f, eye=eye)
        elif what == "target":
            self.rig.key_camera(f, target=tgt)
        else:
            self.rig.key_camera(f, eye, tgt, fov)
        self.status.config(text="Keyed frame %d%s." % (f, " (%s)" % bt.name(f) if bt.on else ""))
        if step:
            self.frame = bt.next(f) if bt.snapping() else f + max(1.0, self._num(self.step_v, 30))
        self.changed()

    def key_fov(self):
        cur = self.rig.sample(self.frame)
        v = simpledialog.askfloat("Key FOV", "Vertical view angle in degrees at frame %g:" % round(self.frame),
                                  initialvalue=round(cur[2], 2) if cur else 60.0, parent=self.win,
                                  minvalue=5.0, maxvalue=160.0)
        if v is not None:
            self.rig.key_camera(round(self.frame), fov=v)
            self.changed()

    def key_roll(self):
        cur = self.rig.sample(self.frame)
        v = simpledialog.askfloat("Key roll", "Roll in degrees at frame %g (the game loads roll but never uses it, so the picture stays level):"
                                  % round(self.frame), initialvalue=round(cur[3], 2) if cur else 0.0,
                                  parent=self.win)
        if v is not None:
            self.rig.key_camera(round(self.frame), roll=v)
            self.changed()

    def delete_here(self):
        n = self.rig.remove_keys_at(self.frame)
        self.status.config(text="Removed %d key(s)." % n)
        self.changed()

    def cut_here(self):
        f = float(round(self.frame))
        if f not in self.rig.cuts:
            self.rig.cuts.append(f)
            self.rig.cuts.sort()
        self.changed()

    def uncut_here(self):
        f = float(round(self.frame))
        self.rig.cuts = [c for c in self.rig.cuts if abs(c - f) > 0.5]
        self.changed()

    def offset_path(self):
        r = self.app._form("Move whole path", [
            ("dx", "X", "float", 0.0, None), ("dy", "Y", "float", 0.0, None), ("dz", "Z", "float", 0.0, None),
            ("df", "Shift in frames", "float", 0.0, None)])
        if not r:
            return
        d = (float(r["dx"]), float(r["dy"]), float(r["dz"]))
        for tr in (self.rig.eye, self.rig.target):
            tr.keys = [(f, tuple(v[k] + d[k] for k in range(3))) for f, v in tr.keys]
        self.rig._map_frames(lambda f: f + r["df"])
        self.rig.shakes = [(s[0] + r["df"], s[1] + r["df"]) + tuple(s[2:]) for s in self.rig.shakes]
        self.changed()

    def jump_key(self, d):
        ks = self.rig.key_frames()
        if not ks:
            return
        if d < 0:
            prev = [k for k in ks if k < self.frame - 1e-3]
            self.goto(prev[-1] if prev else ks[0])
        else:
            nxt = [k for k in ks if k > self.frame + 1e-3]
            self.goto(nxt[0] if nxt else ks[-1])

    def toggle_play(self):
        self.playing = not self.playing
        self.beats.again()
        if self.playing:
            self._t = time.time()
            self._at = self.frame
            self._tick()

    def _fps(self):
        if self.beats.beat.on:
            self.beats.sync()
            return self.beats.beat.fps
        i = (self.shots.curselection() or [0])[0]
        if i > 0:
            _nm, a, b, ms = self.shots_list()[i - 1]
            if ms > 0:
                return (b - a) / (ms / 1000.0)
        return 30.0

    def _tick(self):
        if not self.playing:
            return
        now = time.time()
        dt, self._t = now - self._t, now
        lo, hi = self.rig.frame_range()
        i = (self.shots.curselection() or [0])[0]
        if i > 0:
            _nm, lo, hi, _ms = self.shots_list()[i - 1]
        if abs(self.frame - self._at) > 1e-3:
            self.beats.again()
        f = self.beats.tick()
        if f is None:
            f = self.frame + dt * self._fps()
        if f > hi:
            f = lo
            self.goto(f)
            self.beats.again()
        self._at = f
        self.goto(f)
        self.win.after(33, self._tick)

    def apply(self):
        if not self.rig.eye.keys:
            messagebox.showinfo("Cinematic camera", "Key the camera first (K).", parent=self.win)
            return
        app = self.app
        app.push_undo("cinematic camera")
        app.doc.camera_chunk = self.rig.to_chunk()
        made = []
        for nm, a, b, ms in getattr(self, "_new_shots", []):
            tpl = CN.build_cinematic_template(nm, a, b, ms, CN.default_actions(a, b),
                                              getattr(self, "_new_locks", {}).get(nm, 1))
            app.doc.pending_tpl_chunks = list(getattr(app.doc, "pending_tpl_chunks", None) or []) + [tpl]
            e = self.rig.sample(a)
            p = e[0] if e else (0.0, 0.0, 0.0)
            app.doc.add_snia(nm, p[0], p[1], p[2], tpl=nm, cls="cinema")
            made.append(nm)
        self._new_shots = []
        app.doc.dirty = True
        app._cins_key = None
        app._campath_key = None
        sc = self.sidecar(True)
        self.rig.music = self.beats.beat.to_dict()
        if sc:
            try:
                with open(sc, "w", encoding="utf-8") as fh:
                    fh.write(self.rig.to_json())
            except Exception as ex:
                app.log("Cinematic: could not save %s: %s" % (sc, ex))
        lo, hi = self.rig.frame_range()
        app.log("Cinematic camera applied: frames %g-%g baked one key per frame%s. Save the level to keep it."
                % (lo, hi, ("; new cutscene(s) " + ", ".join(made)) if made else ""))
        self.dirty = False
        try:
            app.refresh_tree()
        except Exception:
            pass
        self.fill_shots()
        self.changed(dirty=False)

    def close(self):
        if self.dirty and not messagebox.askyesno(
                "Cinematic camera", "Close without applying your camera keys?", parent=self.win):
            return
        self.playing = False
        self.beats.close()
        app = self.app
        app._cine_override = None
        app.motion_path = None
        app.motion_path_keys = None
        app.motion_path_frame = None
        cam = app.vp.cam
        cam.focus, cam.dist, cam.yaw, cam.pitch, cam.fov = self.save_view
        app._cine_window = None
        app.vp.request_redraw()
        self.win.destroy()


class CineCamMixin(object):

    def cine_editor(self):
        w = getattr(self, "_cine_window", None)
        if w is not None:
            try:
                w.win.lift()
                return
            except Exception:
                pass
        self._cine_window = CineWindow(self)

    def _cine_view(self, eye, target, fov):
        cam = self.vp.cam
        dx, dy, dz = eye[0] - target[0], eye[1] - target[1], eye[2] - target[2]
        dist = math.sqrt(dx * dx + dy * dy + dz * dz)
        cam.focus = [target[0], target[1], target[2]]
        if dist > 1e-4:
            cam.dist = dist
            cam.pitch = math.asin(max(-1.0, min(1.0, dy / dist)))
            cam.yaw = math.atan2(dx, dz)
        cam.fov = float(fov or 60.0)
        self.vp.request_redraw()
