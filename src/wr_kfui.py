
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog


def _fmt(v):
    if isinstance(v, (tuple, list)):
        return "  ".join("%.3f" % c for c in v)
    return "%.3f" % v


class KeyframeMixin(object):

    def keyframe_editor(self):
        try:
            import wr_keyframe as KF
            import wr_actorlib as AL
            import obj_to_lg as W
        except Exception as e:
            messagebox.showerror("Keyframes", "Cannot load the animation "
                                              "module:\n%s" % e)
            return
        src = getattr(self.doc, "_source_bytes", None) or b""
        blocks = [(n, c, s, e, src)
                  for n, c, s, e in (KF.template_blocks(src) if src else [])]
        for ch in (getattr(self.doc, "pending_tpl_chunks", None) or []):
            try:
                blob = ch.to_bytes(0)
            except Exception:
                continue
            for n, c, s, e in KF.template_blocks(blob):
                blocks.append((n, c, s, e, blob))
        overrides = getattr(self.doc, "tpl_overrides", None) or {}
        if not blocks and not overrides:
            messagebox.showinfo(
                "Keyframes",
                "This level has no LPTA templates to animate.\n\n"
                "Add one first with Actors ▸ Add moving object, or open a "
                "level that already has doors, lifts or cinematics.")
            return
        _KeyframeWindow(self, KF, AL, W, src, blocks)


def _pick_position(o):
    vs = getattr(o, "verts", None)
    if vs:
        n = float(len(vs))
        return tuple(sum(v[k] for v in vs) / n for k in range(3))
    p = getattr(o, "pos", None)
    if p is not None and len(p) >= 3:
        return (float(p[0]), float(p[1]), float(p[2]))
    return None

class _CurveProvider(object):

    def __init__(self, win):
        self.w = win

    def tracks(self):
        return self.w._curve_rows()

    def active(self):
        return getattr(self.w, "_curve_row", 0)

    def set_active(self, i):
        self.w._curve_row = i
        self.w._show_where()

    def changed(self):
        self.w._curve_changed()

    def scrubbed(self, f):
        self.w._scrub_to(f)

    def frame(self):
        return getattr(self.w, "play_frame", None)

    def select(self, track, i):
        self.w._sel_index = i
        self.w._show_where()


from wr_kfclass import KFClassMixin


class _KeyframeWindow(KFClassMixin):

    def __init__(self, app, KF, AL, W, src, blocks):
        from wr_lgedit import THEME
        self.T = THEME
        self.app = app
        self.KF, self.AL, self.W = KF, AL, W
        self.src = src
        self.blocks = blocks
        self.anims = {}
        self.edited = set()
        self.binds = {}
        self._bind_cache = None
        self.cur = None
        self.cur_name = None
        self.key_ix = 0
        self.channel = "pos"
        self._curve_row = 0
        self._sel_index = None
        self.play_frame = 0.0

        w = self.win = tk.Toplevel(app.root)
        w.title("Keyframe editor - LPTA animation")
        w.configure(bg=THEME["bg_panel"])
        w.geometry("1000x620")
        w.transient(app.root)
        w.protocol("WM_DELETE_WINDOW", self._close)
        w.bind("<KeyPress-k>", lambda _e: self._key_here())
        w.bind("<KeyPress-K>", lambda _e: self._key_here())

        outer = ttk.Frame(w)
        outer.pack(fill="both", expand=True, padx=8, pady=6)

        left = ttk.Frame(outer)
        left.pack(side="left", fill="y", padx=(0, 8))
        ttk.Label(left, text="Templates", font=THEME["font_head"]).pack(anchor="w")
        self.tpl = ttk.Treeview(left, columns=("k", "s"), show="tree headings",
                                height=26, selectmode="browse")
        self.tpl.heading("#0", text="name")
        self.tpl.heading("k", text="keys")
        self.tpl.heading("s", text="seq")
        self.tpl.column("#0", width=190, stretch=False)
        self.tpl.column("k", width=44, anchor="e", stretch=False)
        self.tpl.column("s", width=44, anchor="e", stretch=False)
        self.tpl.pack(fill="y", expand=True)
        self.tpl.bind("<<TreeviewSelect>>", lambda _e: self._pick_template())

        right = ttk.Frame(outer)
        right.pack(side="left", fill="both", expand=True)
        self.head = ttk.Label(right, text="", font=THEME["font_head"])
        self.head.pack(anchor="w")
        nb = ttk.Notebook(right)
        nb.pack(fill="both", expand=True, pady=(4, 6))
        self._build_keys_tab(nb)
        self._build_seq_tab(nb)
        self._build_tools_tab(nb)
        self._build_class_tab(nb)
        self._build_help_tab(nb)

        bar = ttk.Frame(right)
        bar.pack(fill="x")
        self.status = ttk.Label(bar, text="", foreground=THEME["fg_dim"],
                                font=THEME["font_small"])
        self.status.pack(side="left")
        ttk.Button(bar, text="Close", command=self._close).pack(side="right")
        ttk.Button(bar, text="Pose & key in the viewport (F9)…",
                   command=self._open_pose).pack(side="left", padx=(0, 8))
        ttk.Button(bar, text="Apply to level",
                   command=self._apply).pack(side="right", padx=(0, 6))
        ttk.Button(bar, text="Check", command=self._check).pack(side="right",
                                                                padx=(0, 6))

        self._fill_templates()

    def _fill_templates(self):
        self.tpl.delete(*self.tpl.get_children())
        for name, cls, s, e, buf in self.blocks:
            a = self.anims.get(name)
            if a is None:
                a = self.KF.read_animation(buf, s, e, name)
                self.anims[name] = a
            label = name + ("  *" if name in self.edited else "")
            self.tpl.insert("", "end", iid=name, text=label,
                            values=(len(a.keys), len(a.sequences)))
        if self.blocks and self.cur_name is None:
            pick = next((n for n, _c, _s, _e, _b in self.blocks
                         if self.anims[n].keys), self.blocks[0][0])
            self.tpl.selection_set(pick)

    def _pick_template(self):
        sel = self.tpl.selection()
        if not sel:
            return
        self.cur_name = sel[0]
        self.cur = self.anims[self.cur_name]
        self.key_ix = 0
        cls = next((c for n, c, _s, _e, _b in self.blocks
                    if n == self.cur_name), "")
        lo, hi = self.cur.frame_range()
        self.head.config(text="%s   [%s]   frames %g … %g"
                              % (self.cur_name, cls or "-", lo, hi))
        self._refresh_keys()
        self._refresh_seqs()
        self._refresh_class()

    def _build_keys_tab(self, nb):
        import wr_kfcurve as KC
        f = ttk.Frame(nb)
        nb.add(f, text="Keyframes")

        top = ttk.Frame(f)
        top.pack(fill="x", pady=(4, 4))
        ttk.Label(top, text="Animation key:").pack(side="left")
        self.node_v = tk.StringVar(value="0")
        self.node_cb = ttk.Combobox(top, textvariable=self.node_v, width=34,
                                    state="readonly")
        self.node_cb.pack(side="left", padx=(4, 12))
        self.node_cb.bind("<<ComboboxSelected>>", lambda _e: self._set_node())
        self.base_lbl = ttk.Label(top, text="", foreground=self.T["fg_dim"],
                                  font=self.T["font_small"])
        self.base_lbl.pack(side="left", padx=8)

        self.curve = KC.CurveEditor(f, _CurveProvider(self), self.T,
                                    height=330)
        self.curve.pack(fill="both", expand=True, pady=(2, 2))

        self.where_lbl = ttk.Label(
            f, text="", foreground=self.T["fg_dim"], font=self.T["font_small"],
            justify="left")
        self.where_lbl.pack(fill="x", pady=(2, 0))

        hint = ttk.Label(
            f, foreground=self.T["fg_dim"], font=self.T["font_small"],
            justify="left",
            text=("drag a diamond to retime · drag a square to change its "
                  "value · ctrl-drag snaps to whole frames · double-click "
                  "adds a key · Delete removes · right-drag pans · wheel "
                  "zooms (shift+wheel on the curve zooms the value axis) · "
                  "drag the ruler to scrub"))
        hint.pack(fill="x")

        b = ttk.Frame(f)
        b.pack(fill="x", pady=4)
        for txt, cmd in (("Frame all", self._frame_curve),
                         ("Edit key…", self._edit_key),
                         ("Delete key", self._del_key),
                         ("Set base…", self._set_base),
                         ("Clear channel", self._clear_channel)):
            ttk.Button(b, text=txt, command=cmd).pack(side="left", padx=(0, 6))

        b2 = ttk.Frame(f)
        b2.pack(fill="x", pady=(0, 4))
        ttk.Button(b2, text="Bind node to this key…",
                   command=self._bind_node).pack(side="left", padx=(0, 6))
        ttk.Button(b2, text="Preview in viewport",
                   command=self._preview_here).pack(side="left", padx=(0, 6))
        ttk.Button(b2, text="Take value from selection",
                   command=self._grab_selection).pack(side="left", padx=(0, 6))
        self.mp_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(b2, text="Motion path in viewport",
                        variable=self.mp_var,
                        command=self._update_motion_path).pack(side="left")

        b3 = ttk.Frame(f)
        b3.pack(fill="x", pady=(0, 6))
        self.autokey_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(b3, text="Auto-key: keep the object where I put it",
                        variable=self.autokey_var,
                        command=self._autokey_toggle).pack(side="left",
                                                           padx=(0, 10))
        ttk.Label(b3, text="Frame").pack(side="left")
        self.key_frame_var = tk.StringVar(value="0")
        tk.Entry(b3, textvariable=self.key_frame_var, width=6,
                 bg=self.T["bg_field"], fg=self.T["fg_text"],
                 insertbackground=self.T["fg_text"]).pack(side="left",
                                                          padx=(4, 8))
        ttk.Label(b3, text="step").pack(side="left")
        self.key_step_var = tk.StringVar(value="10")
        tk.Entry(b3, textvariable=self.key_step_var, width=5,
                 bg=self.T["bg_field"], fg=self.T["fg_text"],
                 insertbackground=self.T["fg_text"]).pack(side="left",
                                                          padx=(4, 8))
        ttk.Button(b3, text="Key here, then step  (K)",
                   command=self._key_here).pack(side="left")

                                                                          

    CHANNELS = (("position", "pos", 3),
                ("rotation", "rot", 4),
                ("scale", "scale", 3))

    def _curve_rows(self):
        ak = self._animkey()
        if ak is None:
            return []
        out = []
        for label, attr, n in self.CHANNELS:
            out.append((label, getattr(ak, attr), n))
        return out

    def _frame_curve(self):
        if getattr(self, "curve", None) is not None:
            self.curve.frame_all()

    def _curve_changed(self):
        self._touch()
        self._update_motion_path()
        self._show_where()

    def _scrub_to(self, frame):
        self.play_frame = float(frame)
        self._update_motion_path()
        try:
            if getattr(self.app, "anim_preview", None) is not None:
                self.app.scrub_preview(float(frame))
        except Exception:
            pass

    def _update_motion_path(self):
        app = self.app
        if not getattr(self, "mp_var", None) or not self.mp_var.get():
            app.motion_path = None
            app.motion_path_keys = None
            app.motion_path_frame = None
            try:
                app.vp.request_redraw()
            except Exception:
                pass
            return
        ak = self._animkey()
        names = self._nodes_for_key(min(self.key_ix,
                                        max(len(self.cur.keys) - 1, 0))
                                    if self.cur and self.cur.keys else 0)
        rest = None
        for nm in names:
            _am, rc = self._node_rest(nm)
            if rc is not None:
                rest = rc
                break
        if ak is None or rest is None or not ak.pos.keys:
            app.motion_path = None
            app.motion_path_keys = None
        else:
            fs = ak.pos.frames()
            lo, hi = (min(fs), max(fs)) if fs else (0.0, 0.0)
            n = max(2, min(400, int(hi - lo) + 1))
            path = []
            for i in range(n):
                f = lo + (hi - lo) * (i / float(n - 1))
                p = ak.pos.sample(f)
                path.append((f, (rest[0] + p[0], rest[1] + p[1],
                                 rest[2] + p[2])))
            app.motion_path = path
            app.motion_path_keys = [
                (rest[0] + v[0], rest[1] + v[1], rest[2] + v[2])
                for _f, v in ak.pos.keys
                if isinstance(v, (tuple, list)) and len(v) >= 3]
        app.motion_path_frame = getattr(self, "play_frame", None)
        try:
            app.vp.request_redraw()
        except Exception:
            pass

    def _track(self):
        if not self.cur or not self.cur.keys:
            return None
        k = self.cur.keys[min(self.key_ix, len(self.cur.keys) - 1)]
        rows = self._curve_rows()
        r = min(getattr(self, "_curve_row", 0), max(len(rows) - 1, 0))
        return rows[r][1] if rows else None

    def _animkey(self):
        if not self.cur:
            return None
        if not self.cur.keys:
            return None
        return self.cur.keys[min(self.key_ix, len(self.cur.keys) - 1)]

    def _set_node(self):
                                                                            
                                                
        txt = (self.node_v.get() or "0").strip()
        head = txt.split()[0] if txt.split() else "0"
        try:
            self.key_ix = int(head)
        except ValueError:
            self.key_ix = 0
        self._refresh_keys()

    def _set_channel(self):
        self._refresh_keys()

    def _bindings(self):
        if not self.cur_name:
            return []
        cache = getattr(self, "_bind_cache", None)
        if cache is None:
            cache = self._bind_cache = {}
        if self.cur_name not in cache:
            try:
                buf = next((b for n, _c, _s, _e, b in self.blocks if n == self.cur_name), None)
                got = self.KF.node_bindings(self.src, self.cur_name) if self.src else []
                if not got and buf:
                    got = self.KF.node_bindings(buf, self.cur_name)
                cache[self.cur_name] = got
            except Exception:
                cache[self.cur_name] = []
        merged = list(cache[self.cur_name])
        ov = (getattr(self, "binds", None) or {}).get(self.cur_name, {})
        if ov:
            merged = [(nm, ov.get(nm, ix), vc) for nm, ix, vc in merged]
        return merged

    def _nodes_for_key(self, i):
        return [nm for nm, ix, _vc in self._bindings() if ix == i]

    def _key_label(self, i):
        names = self._nodes_for_key(i)
        if not names:
            return "%d  - no node (inert)" % i
        return "%d  → %s" % (i, ", ".join(names))

    def _channel_name(self):
        rows = self._curve_rows()
        r = min(getattr(self, "_curve_row", 0), max(len(rows) - 1, 0))
        return rows[r][0] if rows else "position"

    def _refresh_keys(self):
        if not self.cur:
            return
        n = len(self.cur.keys)
        labels = [self._key_label(i) for i in range(max(n, 1))]
        self.node_cb.config(values=labels)
        ix = min(self.key_ix, max(n - 1, 0))
        self.node_v.set(labels[ix] if ix < len(labels) else str(ix))
        ak = self._animkey()
        if ak is None:
            self.base_lbl.config(text="this template has no animation keys - "
                                      "add one on the Tools tab")
            self.where_lbl.config(text="")
            if getattr(self, "curve", None) is not None:
                self.curve.redraw()
            return
        self.base_lbl.config(text="base  pos %s   rot %s   scale %s"
                                  % (_fmt(ak.base_pos), _fmt(ak.base_rot),
                                     _fmt(ak.base_scale)))
        tr = self._track()
        inert = not self._nodes_for_key(ix)
        self.status.config(
            text=("%d key(s) on %s" % (len(tr.keys) if tr else 0,
                                       self._channel_name()))
                 + ("   -  NOTHING PLAYS THIS KEY: no node's 00FA points at "
                    "it. Use 'Bind node to this key'." if inert else ""))
        if getattr(self, "curve", None) is not None:
            self.curve.frame_all()
        self._update_motion_path()
        self._show_where()

    def _node_rest(self, node_name):
        for am in (getattr(self.app.doc, "actor_meshes", None) or []):
            if am.actor == self.cur_name and am.node == node_name and am.verts:
                n = float(len(am.verts))
                c = tuple(sum(v[i] for v in am.verts) / n for i in range(3))
                return am, c
        return None, None

    def _show_where(self):
        if not hasattr(self, "where_lbl"):
            return
        ak = self._animkey()
        tr = self._track()
        if ak is None or tr is None or not tr.keys:
            self.where_lbl.config(text="")
            return
        i = self._sel_key()
        if i is None or i >= len(tr.keys):
            i = 0
        frame, _val = tr.keys[i]
        names = self._nodes_for_key(min(self.key_ix,
                                        max(len(self.cur.keys) - 1, 0)))
        if not names:
            self.where_lbl.config(
                text="frame %g - this key drives no node, so it changes "
                     "nothing on screen." % frame)
            return
        bits = []
        for nm in names:
            am, centre = self._node_rest(nm)
            if centre is None:
                bits.append("%s (no mesh)" % nm)
                continue
            p, _r, _s = ak.sample(frame)
            bits.append("%s rest %s  →  %s at frame %g"
                        % (nm, _fmt(centre),
                           _fmt(tuple(centre[k] + p[k] for k in range(3))),
                           frame))
        self.where_lbl.config(text="   ".join(bits))

    def _bind_node(self):
        if not self.cur or not self.cur.keys:
            messagebox.showinfo("Keyframes", "Add an animation key first.")
            return
        binds = self._bindings()
        if not binds:
            messagebox.showinfo(
                "Keyframes",
                "The node list for this template could not be read.")
            return
        ix = min(self.key_ix, len(self.cur.keys) - 1)
        rows = ["%s%s   (%d verts)%s"
                % (nm, "" if vc else "  [no mesh]", vc,
                   "" if cur is None else "   currently key %d" % cur)
                for nm, cur, vc in binds]
        r = self.app._form(
            "Bind a node to key %d" % ix,
            [("n", "Node", "choice", rows[0], rows),
             ("note",
              "A key does not name the node it drives. The NODE points at the\n"
              "key, through its own 00FA field. A key nothing points at is\n"
              "written to the file and never played - which is why a box you\n"
              "keyframed can sit still. Binding a node here writes that field.",
              "note", "", None)])
        if not r:
            return
        pick = r["n"]
        nm = pick.split("  ")[0].strip()
        self.binds = getattr(self, "binds", None) or {}
        self.binds.setdefault(self.cur_name, {})[nm] = ix
        self.edited.add(self.cur_name)
        self._refresh_keys()
        self.app.log("keyframes: %s / %s now plays key %d"
                     % (self.cur_name, nm, ix))

    def _preview_here(self):
        tr = self._track()
        if tr is None or not tr.keys:
            return
        i = self._sel_key() or 0
        frame = tr.keys[min(i, len(tr.keys) - 1)][0]
        if self.edited:
            self._apply()
        try:
            self.app.preview_actor(self.cur_name, None)
            self.app.scrub_preview(frame)
            self.status.config(text="previewing frame %g" % frame)
        except Exception as ex:
            self.status.config(text="preview unavailable: %s" % ex)

    def _open_pose(self):
        try:
            self.app.pose_editor()
        except Exception as ex:
            self.status.config(text="could not open: %s" % ex)

    def _close(self):
        try:
            self.app.autokey = None
        except Exception:
            pass
        try:
            self.win.destroy()
        except Exception:
            pass

    def _cur_key_frame(self):
        try:
            return float(self.key_frame_var.get())
        except Exception:
            return 0.0

    def _key_step(self):
        try:
            return float(self.key_step_var.get())
        except Exception:
            return 10.0

    def _autokey_toggle(self):
        on = bool(self.autokey_var.get())
        self.app.autokey = self._autokey_fire if on else None
        self.status.config(
            text=("auto-key ON - move the object and it keys itself at "
                  "frame %g" % self._cur_key_frame()) if on
            else "auto-key off")

    def _autokey_fire(self):
        if not bool(self.autokey_var.get()):
            return
        self._record_key(self._cur_key_frame(), advance=False, quiet=True)

    def _key_here(self):
        self._record_key(self._cur_key_frame(), advance=True)

    def _record_key(self, frame, advance=False, quiet=False):
        tr = self._track()
        if tr is None or self._channel_name() != "position":
            if not quiet:
                messagebox.showinfo("Keyframes",
                                    "Switch to the position channel first - "
                                    "that is the one a viewport move can "
                                    "measure.")
            return
        off = self._selection_offset(quiet=quiet)
        if off is None:
            return
        tr.set_key(float(frame), off)
        self._touch()
        if advance:
            self.key_frame_var.set("%g" % (frame + self._key_step()))
        self.status.config(
            text="key at frame %g: offset (%.2f, %.2f, %.2f)"
                 % (frame, off[0], off[1], off[2]))

    def _selection_offset(self, quiet=False):
        sel = list(getattr(self.app, "selected", None) or [])
        if not sel:
            one = getattr(self.app, "selection", None)
            sel = [one] if one is not None else []
        c = None
        for o in sel:
            c = _pick_position(o)
            if c is not None:
                break
        if c is None:
            if not quiet:
                messagebox.showinfo(
                    "Keyframes",
                    "Select the object (or SNIA anchor) whose position you "
                    "want to key.")
            return None
        names = self._nodes_for_key(min(self.key_ix,
                                        max(len(self.cur.keys) - 1, 0)))
        rest = None
        for nm in names:
            _am, rc = self._node_rest(nm)
            if rc is not None:
                rest = rc
                break
        if rest is None:
            if not quiet:
                messagebox.showinfo(
                    "Keyframes",
                    "This key drives no node with a mesh, so there is no rest "
                    "position to measure from. Bind a node first.")
            return None
        return tuple(c[k] - rest[k] for k in range(3))

    def _grab_selection(self):
        tr = self._track()
        ak = self._animkey()
        if tr is None or ak is None:
            return
        if self._channel_name() != "position":
            messagebox.showinfo("Keyframes",
                                "Only the position channel can be taken from "
                                "a selection.")
            return
                                                                            
                                                                            
                                                                      
        sel = list(getattr(self.app, "selected", None) or [])
        if not sel:
            one = getattr(self.app, "selection", None)
            sel = [one] if one is not None else []
        if not sel:
            messagebox.showinfo("Keyframes",
                                "Select an object or a SNIA anchor in the "
                                "viewport first, then press this to measure "
                                "where it sits.")
            return
        c = None
        for o in sel:
            c = _pick_position(o)
            if c is not None:
                break
        if c is None:
            messagebox.showinfo(
                "Keyframes",
                "Nothing in the selection has a position to measure: a mesh, "
                "a SNIA anchor or a light will do.")
            return
        names = self._nodes_for_key(min(self.key_ix,
                                        max(len(self.cur.keys) - 1, 0)))
        rest = None
        for nm in names:
            _am, rc = self._node_rest(nm)
            if rc is not None:
                rest = rc
                break
        if rest is None:
            messagebox.showinfo(
                "Keyframes",
                "This key drives no node with a mesh, so there is no rest "
                "position to measure the offset from. Bind a node first.")
            return
        i = self._sel_key()
        frame = tr.keys[min(i or 0, len(tr.keys) - 1)][0] if tr.keys else 0.0
        tr.set_key(frame, tuple(c[k] - rest[k] for k in range(3)))
        self._touch()
        self.status.config(text="key at frame %g taken from %s"
                                % (frame, getattr(o, "name", "selection")))

    def _sel_key(self):
        return getattr(self, "_sel_index", None)

    def _ask_value(self, title, frame, value, comps):
        fields = [("f", "Frame", "float", "%g" % frame, None)]
        names = (["X", "Y", "Z"] if comps == 3
                 else ["W", "X", "Y", "Z"] if comps == 4 else ["Value"])
        vals = value if isinstance(value, (tuple, list)) else [value]
        for i, nm in enumerate(names):
            fields.append(("c%d" % i, nm, "float",
                           "%g" % (vals[i] if i < len(vals) else 0.0), None))
        if comps == 4:
            fields.append(("note", "Rotation is a quaternion (W X Y Z). Use "
                                   "Tools ▸ rotate to author one from an axis "
                                   "and an angle.", "note", "", None))
        r = self.app._form(title, fields)
        if r is None:
            return None
        v = tuple(r["c%d" % i] for i in range(len(names)))
        return r["f"], (v[0] if comps == 1 else v)

    def _add_key(self):
        tr = self._track()
        if tr is None:
            messagebox.showinfo("Keyframes", "Add an animation key first "
                                             "(Tools tab).")
            return
        comps = tr.comps
        seed = (tr.keys[-1][1] if tr.keys
                else (0.0, 0.0, 0.0) if comps == 3
                else (1.0, 0.0, 0.0, 0.0) if comps == 4 else 0.0)
        frame = (tr.keys[-1][0] + 1) if tr.keys else 0.0
        got = self._ask_value("Add keyframe", frame, seed, comps)
        if got is None:
            return
        tr.set_key(got[0], got[1])
        self._touch()

    def _edit_key(self):
        i = self._sel_key()
        tr = self._track()
        if i is None or tr is None or i >= len(tr.keys):
            return
        fr, v = tr.keys[i]
        got = self._ask_value("Edit keyframe", fr, v, tr.comps)
        if got is None:
            return
        if abs(got[0] - fr) > 1e-9:
            tr.remove_key(fr)
        tr.set_key(got[0], got[1])
        self._touch()

    def _del_key(self):
        i = self._sel_key()
        tr = self._track()
        if i is None or tr is None or i >= len(tr.keys):
            return
        tr.remove_key(tr.keys[i][0])
        self._touch()

    def _set_base(self):
        ak = self._animkey()
        if ak is None:
            return
        r = self.app._form("Base transform", [
            ("note", "The value the node sits at when no track drives it.\n"
                     "A key with no base at all makes the engine log\n"
                     "\"Template %s invalid Anim\" and fall back to the node's\n"
                     "own matrix.", "note", "", None),
            ("px", "Position X", "float", "%g" % ak.base_pos[0], None),
            ("py", "Position Y", "float", "%g" % ak.base_pos[1], None),
            ("pz", "Position Z", "float", "%g" % ak.base_pos[2], None),
            ("rw", "Rotation W", "float", "%g" % ak.base_rot[0], None),
            ("rx", "Rotation X", "float", "%g" % ak.base_rot[1], None),
            ("ry", "Rotation Y", "float", "%g" % ak.base_rot[2], None),
            ("rz", "Rotation Z", "float", "%g" % ak.base_rot[3], None),
            ("sx", "Scale X", "float", "%g" % ak.base_scale[0], None),
            ("sy", "Scale Y", "float", "%g" % ak.base_scale[1], None),
            ("sz", "Scale Z", "float", "%g" % ak.base_scale[2], None),
        ])
        if r is None:
            return
        ak.base_pos = (r["px"], r["py"], r["pz"])
        ak.base_rot = (r["rw"], r["rx"], r["ry"], r["rz"])
        ak.base_scale = (r["sx"], r["sy"], r["sz"])
        self._touch()

    def _clear_channel(self):
        tr = self._track()
        if tr is None or not tr.keys:
            return
        if not messagebox.askyesno("Keyframes",
                                   "Remove all %d keys on the %s channel?"
                                   % (len(tr.keys), self._channel_name())):
            return
        tr.keys = []
        self._touch()

    def _build_seq_tab(self, nb):
        f = ttk.Frame(nb)
        nb.add(f, text="Sequences")
        ttk.Label(f, justify="left", foreground=self.T["fg_dim"],
                  font=self.T["font_small"],
                  text="A sequence names a frame range. Scripts start one with "
                       "cmd=\"START\" and s1_name=\"<NAME>\".\n"
                       "An end frame BELOW the start plays the range backwards "
                       "- that is how CLOSE is authored.").pack(anchor="w",
                                                                pady=(4, 4))
        self.seqs = ttk.Treeview(
            f, columns=("s", "e", "ms", "a"), show="tree headings",
            selectmode="browse")
        self.seqs.heading("#0", text="name")
        for c, t, wd in (("s", "start", 70), ("e", "end", 70),
                         ("ms", "duration ms", 100), ("a", "action frame", 100)):
            self.seqs.heading(c, text=t)
            self.seqs.column(c, width=wd, anchor="e", stretch=False)
        self.seqs.column("#0", width=180, stretch=False)
        self.seqs.pack(fill="both", expand=True)
        self.seqs.bind("<Double-1>", lambda _e: self._edit_seq())
        b = ttk.Frame(f)
        b.pack(fill="x", pady=4)
        for txt, cmd in (("Add…", self._add_seq), ("Edit…", self._edit_seq),
                         ("Delete", self._del_seq)):
            ttk.Button(b, text=txt, command=cmd).pack(side="left", padx=(0, 6))
        self.bvol_lbl = ttk.Label(b, text="", foreground=self.T["fg_dim"],
                                  font=self.T["font_small"])
        self.bvol_lbl.pack(side="left", padx=12)

    def _refresh_seqs(self):
        self.seqs.delete(*self.seqs.get_children())
        if not self.cur:
            return
        for i, s in enumerate(self.cur.sequences):
            self.seqs.insert("", "end", iid=str(i),
                             text=s.name + ("  ◀" if s.reversed else ""),
                             values=("%g" % s.start, "%g" % s.end,
                                     "%g" % s.duration_ms, s.action_frame))
        if self.cur.had_bvol_list:
            self.bvol_lbl.config(
                text="%d bounding volume(s) - must equal the sequence count"
                     % len(self.cur.bvols))
        else:
            self.bvol_lbl.config(text="no bounding-volume list")

    def _seq_form(self, title, s):
        r = self.app._form(title, [
            ("name", "Name", "str", s.name if s else "OPEN", None),
            ("start", "Start frame", "float", "%g" % (s.start if s else 0), None),
            ("end", "End frame", "float", "%g" % (s.end if s else 30), None),
            ("ms", "Duration (ms)", "float",
             "%g" % (s.duration_ms if s else 2000), None),
            ("act", "Action frame", "int", str(s.action_frame if s else 0), None),
            ("note", "The action frame is where the sequence fires its event\n"
                     "(a door's sound, a lever's state change).", "note", "", None),
        ])
        return r

    def _add_seq(self):
        if not self.cur:
            return
        r = self._seq_form("Add sequence", None)
        if not r or not r["name"].strip():
            return
        self.cur.add_sequence(r["name"].strip().upper(), r["start"], r["end"],
                              r["ms"], r["act"])
        self._touch()

    def _edit_seq(self):
        sel = self.seqs.selection()
        if not sel or not self.cur:
            return
        s = self.cur.sequences[int(sel[0])]
        r = self._seq_form("Edit sequence", s)
        if not r:
            return
        s.name = r["name"].strip().upper() or s.name
        s.start, s.end = r["start"], r["end"]
        s.duration_ms = r["ms"]
        s.action_frame = r["act"]
        s.span = abs(s.end - s.start)
        self._touch()

    def _del_seq(self):
        sel = self.seqs.selection()
        if not sel or not self.cur:
            return
        s = self.cur.sequences[int(sel[0])]
        self.cur.remove_sequence(s.name)
        self._touch()

    HELP_TEXT = """HOW AN LPTA ANIMATION IS PUT TOGETHER

Four things have to line up, and three of them are invisible until you go
looking. This is the order they matter in.


1.  THE KEY  -- a channel of values over time

    An animation KEY (the "Animation key" picker at the top) is one 02E9
    record. It holds three channels -- position, rotation, scale -- and each
    channel is a list of (frame, value) pairs. That is all a key is.

    A value is a LOCAL OFFSET from the node's base, not a place. It gets
    composed with the node's own matrix and then with the SNIA placement
    before anything reaches the screen, which is why typing 128 into Y tells
    you very little on its own. The readout under the graph shows where the
    selected key actually puts the node, in world units, and the motion path
    in the viewport draws the whole trajectory.


2.  THE BINDING  -- which NODE that key drives

    THIS IS THE ONE THAT CATCHES PEOPLE. A key does not name the node it
    animates. The NODE points at the KEY, through its own 00FA field: an
    index into the template's key list, or 0xFFFFFFFF for "not animated".

    So a key that no node points at is written to the file, passes every
    check, and does absolutely nothing. Keyframe a box, save, load, and it
    sits there.

    The picker says which nodes each key drives, and labels an unbound key
    "no node (inert)". "Bind node to this key" writes that 00FA field.
    lev_8_3_lift's Actor_button_01 has three mesh nodes and only one of them
    is wired up, which is exactly how you end up with a key that does nothing.


3.  THE SEQUENCE  -- which frames play, and how fast

    The engine never plays "the track". It plays a named SEQUENCE (the
    Sequences tab): a start frame, an end frame and a duration in
    milliseconds. The frame RATE falls out of those two -- 90 frames over
    5000 ms is 18 fps -- so it is per sequence, not an engine constant.

    A door has PUSH and POP; a cutscene has ANIM. A track with no sequence
    covering it is never reached.


4.  THE BOUNDING VOLUME  -- or the actor vanishes

    Every sequence needs exactly one volume in the 02F9 list, and the volume
    has to cover the mesh AT EVERY FRAME, not just at rest. animTPL::AbvInit
    culls the actor against it, so a volume sized to the rest pose makes a
    moving actor disappear the moment it moves. Actor_lift is the proof in
    the shipped data: a 133-unit mesh with a 264.7-unit volume, because that
    is how far it travels.

    Apply does this for you -- it grows each volume over the swept motion --
    so the usual reason to think about it is when a hand-edited template
    starts vanishing.


WORKING IN THE GRAPH

    ruler        drag it to scrub. The viewport preview follows.
    dope sheet   one row per channel, a diamond per key. Drag a diamond
                 sideways to RETIME a key; its value does not change.
    curve        value against frame, one line per component (X red, Y green,
                 Z blue; rotation is a quaternion, so W X Y Z). Drag a square
                 to change ONE component of ONE key.
    motion path  the same curve in the 3D viewport, in world space, with a
                 marker on every key and a hot marker at the playhead.

    double-click   add a key            Delete          remove the selection
    ctrl-drag      snap to whole frames right-drag      pan
    wheel          zoom time            shift+wheel     zoom value (on curve)
    drag on empty  rubber-band select

    "Take value from selection" goes the other way: move an object or a SNIA
    where you want the key, come back, press it, and the offset is measured
    for you.

    There are no bezier handles, deliberately. The engine walks a channel-2
    track linearly, so handles would be inventing an interpolation the format
    cannot store.


NOTHING REACHES THE LEVEL UNTIL YOU PRESS APPLY

    Apply rebuilds each edited template and stores it as an override; SAVING
    THE LEVEL is what writes it to disk. Check reports anything that would
    stop the level loading before you get that far.
"""

    def _build_help_tab(self, nb):
        f = ttk.Frame(nb)
        nb.add(f, text="How this works")
        wrap = ttk.Frame(f)
        wrap.pack(fill="both", expand=True, padx=4, pady=4)
        txt = tk.Text(wrap, wrap="none", bg=self.T["bg_field"],
                      fg=self.T["fg_text"], font=self.T["font_small"],
                      relief="flat", padx=10, pady=8)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        txt.pack(side="left", fill="both", expand=True)
        txt.insert("1.0", self.HELP_TEXT)
        for i, line in enumerate(self.HELP_TEXT.splitlines(), 1):
            if line and not line.startswith(" ") and line.strip():
                txt.tag_add("head", "%d.0" % i, "%d.end" % i)
        txt.tag_configure("head", foreground=self.T["accent"])
        txt.configure(state="disabled")

    def _build_tools_tab(self, nb):
        f = ttk.Frame(nb)
        nb.add(f, text="Author")
        ttk.Label(f, justify="left", font=self.T["font_small"],
                  foreground=self.T["fg_dim"],
                  text="Generators write a dense track (one key per frame), "
                       "which is how the shipped\nanimations are authored - "
                       "Actor_lift stores 781 keys for a straight line.\n"
                       "They REPLACE the channel they write.").pack(
            anchor="w", pady=(6, 8))
        for txt, cmd in (
                ("Add an animation key (a new animated node)…", self._new_node),
                ("Slide (linear move)…", self._gen_move),
                ("Rotate about an axis…", self._gen_rotate),
                ("Scale over time…", self._gen_scale),
                ("Resample this channel…", self._gen_resample),
                ("Reverse this channel", self._gen_reverse),
                ("Scale the timing of this template…", self._gen_retime)):
            ttk.Button(f, text=txt, command=cmd, width=48).pack(anchor="w",
                                                                pady=2)

    def _new_node(self):
        if not self.cur:
            return
        self.cur.key(len(self.cur.keys))
        self.key_ix = len(self.cur.keys) - 1
        self._touch()
        messagebox.showinfo(
            "Keyframes",
            "Added animation key %d.\n\nThe engine binds a key to a node by "
            "the node's own 00FA index, so a key with no node pointing at it "
            "is written but never played. Use it for a node the template "
            "already has." % self.key_ix)

    def _gen_move(self):
        ak = self._animkey()
        if ak is None:
            return
        r = self.app._form("Slide", [
            ("dx", "Offset X", "float", "0", None),
            ("dy", "Offset Y", "float", "128", None),
            ("dz", "Offset Z", "float", "0", None),
            ("n", "Frames", "int", "30", None),
            ("s", "Start frame", "float", "0", None),
        ])
        if not r:
            return
        ak.pos = self.KF.linear_move((r["dx"], r["dy"], r["dz"]),
                                     frames=r["n"], start=r["s"])
        self._touch()

    def _gen_rotate(self):
        ak = self._animkey()
        if ak is None:
            return
        r = self.app._form("Rotate", [
            ("ax", "Axis X", "float", "0", None),
            ("ay", "Axis Y", "float", "1", None),
            ("az", "Axis Z", "float", "0", None),
            ("deg", "Degrees", "float", "90", None),
            ("n", "Frames", "int", "30", None),
            ("s", "Start frame", "float", "0", None),
        ])
        if not r:
            return
        ak.rot = self.KF.linear_rotate((r["ax"], r["ay"], r["az"]), r["deg"],
                                       frames=r["n"], start=r["s"])
        self._touch()

    def _gen_scale(self):
        ak = self._animkey()
        if ak is None:
            return
        r = self.app._form("Scale over time", [
            ("x0", "From X", "float", "1", None),
            ("y0", "From Y", "float", "1", None),
            ("z0", "From Z", "float", "1", None),
            ("x1", "To X", "float", "1", None),
            ("y1", "To Y", "float", "0.05", None),
            ("z1", "To Z", "float", "1", None),
            ("n", "Frames", "int", "30", None),
            ("s", "Start frame", "float", "0", None),
        ])
        if not r:
            return
        tr = self.KF.Track(self.KF.CH_VEC3)
        n = max(1, int(r["n"]))
        for i in range(n + 1):
            t = i / float(n)
            tr.set_key(r["s"] + i,
                       (r["x0"] + (r["x1"] - r["x0"]) * t,
                        r["y0"] + (r["y1"] - r["y0"]) * t,
                        r["z0"] + (r["z1"] - r["z0"]) * t))
        ak.scale = tr
        self._touch()

    def _gen_resample(self):
        tr = self._track()
        if tr is None or len(tr.keys) < 2:
            return
        r = self.app._form("Resample", [
            ("step", "Frames between keys", "float", "1", None),
            ("note", "Bakes the channel to an even spacing. Larger steps make\n"
                     "a smaller file and a coarser motion.", "note", "", None),
        ])
        if not r or r["step"] <= 0:
            return
        new = self.KF.resample(tr, r["step"])
        tr.keys = new.keys
        self._touch()

    def _gen_reverse(self):
        tr = self._track()
        if tr is None or len(tr.keys) < 2:
            return
        lo, hi = tr.keys[0][0], tr.keys[-1][0]
        tr.keys = [(lo + hi - f, v) for f, v in reversed(tr.keys)]
        self._touch()

    def _gen_retime(self):
        if not self.cur or not self.cur.keys:
            return
        r = self.app._form("Retime", [
            ("k", "Multiply every frame number by", "float", "2", None),
            ("note", "Stretches the keys AND the sequence ranges together, so\n"
                     "the sequences keep pointing at the same motion. Set the\n"
                     "durations separately - they are milliseconds, not frames.",
             "note", "", None),
        ])
        if not r or r["k"] <= 0:
            return
        k = r["k"]
        for ak in self.cur.keys:
            for tr in (ak.pos, ak.rot, ak.scale):
                tr.keys = [(f * k, v) for f, v in tr.keys]
        for s in self.cur.sequences:
            s.start *= k
            s.end *= k
            s.span = abs(s.end - s.start)
        self._touch()

    def _touch(self):
        if self.cur_name:
            self.edited.add(self.cur_name)
        self._refresh_keys()
        self._refresh_seqs()
        try:
            self._refresh_class()
        except Exception:
            pass
        sel = self.cur_name
        self._fill_templates()
        if sel:
            try:
                self.tpl.selection_set(sel)
            except Exception:
                pass

    def _mesh_bounds(self, tpl_name):
        vs = []
        for am in (getattr(self.app.doc, "actor_meshes", None) or []):
            if am.actor == tpl_name:
                vs.extend(am.local_verts or am.verts or [])
        if not vs:
            return None
        return (tuple(min(v[i] for v in vs) for i in range(3)),
                tuple(max(v[i] for v in vs) for i in range(3)))

    def _chunk_is(self, chunk, name):
        try:
            for n, _c, _s, _e in self.KF.template_blocks(chunk.to_bytes(0)):
                if n == name:
                    return True
        except Exception:
            pass
        return False

    def _check(self):
        lines = []
        for name in sorted(self.edited) or [self.cur_name]:
            if not name:
                continue
            probs = self.anims[name].validate()
            lines.append("%s: %s" % (name, "ok" if not probs else ""))
            lines += ["    · " + p for p in probs]
        messagebox.showinfo("Keyframes", "\n".join(lines) or "Nothing edited.")

    def _apply(self):
        if not self.edited:
            messagebox.showinfo("Keyframes", "Nothing has been edited.")
            return
        blocking = []
        for name in sorted(self.edited):
            for p in self.anims[name].validate():
                if "will not load" in p:
                    blocking.append("%s: %s" % (name, p))
        if blocking:
            messagebox.showerror("Keyframes",
                                 "These would stop the level loading:\n\n"
                                 + "\n".join(blocking))
            return
        self.app.push_undo("keyframe edit")
        for name in sorted(self.edited):
            b = self._mesh_bounds(name)
            if b:
                self.KF.set_bvols_from_bounds(
                    self.anims[name],
                    self.KF.swept_bounds_for(self.anims[name], b[0], b[1]))
        ov = dict(getattr(self.app.doc, "tpl_overrides", None) or {})
        done = []
        pend = list(getattr(self.app.doc, "pending_tpl_chunks", None) or [])
        for name in sorted(self.edited):
            buf = next((b for n, _c, _s, _e, b in self.blocks if n == name),
                       self.src)
            ch = self.KF.patch_template(
                buf, name, self.anims[name], self.W, self.AL,
                bindings=(getattr(self, "binds", None) or {}).get(name))
            if ch is None:
                self.app.log("keyframes: %s could not be rebuilt - skipped"
                             % name)
                continue
            if buf is self.src:
                ov[name] = ch
            else:
                pend = [c for c in pend
                        if not self._chunk_is(c, name)] + [ch]
            done.append(name)
        self.app.doc.tpl_overrides = ov
        self.app.doc.pending_tpl_chunks = pend
        self.app.doc.dirty = True
        for name in done:
            a = self.anims[name]
            self.app.log("keyframes: %s - %d key(s), %d sequence(s), "
                         "frames %g…%g"
                         % ((name, len(a.keys), len(a.sequences))
                            + a.frame_range()))
        self.app.log("  the rebuilt template(s) replace the originals on save")
        self.edited.clear()
        self._bind_cache = None
        self._fill_templates()
        try:
            self.app.refresh_actor_preview(frame=False, quiet=True)
        except Exception:
            pass
        self.status.config(text="applied %d template(s)" % len(done))
