import time
import tkinter as tk
from tkinter import ttk, messagebox

import wr_ease as EZ
import wr_kfpose as KP
import wr_seqbar as SB

HELP = (
    "1  Pick the actor, then click one of its parts in the viewport (or in the list).\n"
    "2  At frame 0 press K: that is the start pose.\n"
    "3  Click a later frame on the ruler, move / turn / scale the part in the viewport\n"
    "   (handles, or G, R, Alt+S), press K again. Repeat for more poses.\n"
    "   Shift+K keys and jumps forward by the 'Shift+K jumps' amount.\n"
    "4  Play to watch it. Apply to level, then save the level.\n\n"
    "'Turns about' is the hinge point (a door: pick the side its hinges are on).\n"
    "'Between keys' is how it moves between your poses (flowing = smooth, snap = it waits\n"
    "and then jumps). 'From this key on' changes it for one key only.\n"
    "Snap: keys land on whole frames, and the pose you key is rounded to the move and turn\n"
    "steps you pick. Ctrl while dragging a key turns snapping off.\n"
    "Sequences (left): click one to see and play only its frames. Type its name, frames and seconds,\n"
    "or drag its bar on the timeline: the ends stretch it, the middle moves it. Click the same bar\n"
    "first to select it. New starts one after your last key. All keys shows everything again.\n"
    "Sequences > More > Make from my keys makes the names the game wants (OPEN/CLOSE for a door).\n"
    "Your keys are kept next to the level in <level>.lpta.json.")


class _Provider(object):

    def __init__(self, win):
        self.w = win

    def tracks(self):
        p = self.w.cur_part()
        return p.tracks() if p is not None else []

    def owner(self):
        return self.w.cur_part()

    def snap_value(self, row, v):
        return self.w.opts.value(("move", "turn", "scale")[row], v)

    def active(self):
        return self.w.row

    def set_active(self, i):
        if i != self.w.row:
            self.w.row = i
            self.w.frame_values()
        self.w.row = i

    def changed(self):
        p = self.w.cur_part()
        if p is not None:
            p.touched = True
            p.rig.dirty = True
        self.w.changed()

    def scrubbed(self, f):
        self.w.goto(f, redraw_curve=False)

    def frame(self):
        return self.w.frame

    def select(self, track, i):
        pass

    def sequences(self):
        return (self.w.rig.anim.sequences if self.w.rig else []), self.w.cur_seq()

    def pick_sequence(self, s):
        self.w.pick_seq(s)

    def move_sequence(self, s, a, b):
        self.w.seq_changed(self.w.seqp.ranged(s, a, b))


class PoseWindow(object):

    def __init__(self, app):
        from wr_lgedit import THEME
        import wr_kfcurve as KC
        self.T = THEME
        self.app = app
        self.rigs = {}
        self.rig = None
        self.seq = None
        self.part_ni = None
        self.row = 0
        self.frame = 0.0
        self.playing = False
        self.saved = {}
        self.sidecar = KP.read_sidecar(app.doc)
        self.sources = KP.template_sources(app.doc)

        w = self.win = tk.Toplevel(app.root)
        w.title("Animate parts - pose & key")
        w.configure(bg=THEME["bg_panel"])
        w.geometry("%dx%d" % (min(1240, w.winfo_screenwidth() - 40), min(680, w.winfo_screenheight() - 90)))
        w.minsize(980, 560)
        w.transient(app.root)
        w.protocol("WM_DELETE_WINDOW", self.close)
        for seq in ("<KeyPress-k>", "<KeyPress-K>"):
            w.bind(seq, lambda e: self._key_event(e))
        w.bind("<space>", lambda e: None if isinstance(e.widget, tk.Entry) else self.toggle_play())

        def menu_button(parent, text, items):
            mb = ttk.Menubutton(parent, text=text)
            m = tk.Menu(mb, tearoff=0, bg=THEME["bg_field"], fg=THEME["fg_text"],
                        activebackground=THEME["accent"])
            for it in items:
                if it is None:
                    m.add_separator()
                else:
                    m.add_command(label=it[0], command=it[1])
            mb["menu"] = m
            return mb

        top = ttk.Frame(w)
        top.pack(fill="x", padx=8, pady=(6, 0))
        ttk.Label(top, text="Actor").pack(side="left")
        self.actor_v = tk.StringVar()
        self.actor_cb = ttk.Combobox(top, textvariable=self.actor_v, state="readonly", width=26)
        self.actor_cb.pack(side="left", padx=(4, 12))
        self.actor_cb.bind("<<ComboboxSelected>>", lambda _e: self.pick_actor(self.actor_v.get()))
        ttk.Label(top, text="Turns about").pack(side="left")
        self.pivot_v = tk.StringVar(value="part centre")
        cb2 = ttk.Combobox(top, textvariable=self.pivot_v, values=KP.PIVOTS, state="readonly", width=12)
        cb2.pack(side="left", padx=(4, 12))
        cb2.bind("<<ComboboxSelected>>", lambda _e: self.set_pivot())
        ttk.Label(top, text="Between keys").pack(side="left")
        self.mode_v = tk.StringVar(value="flowing")
        cb = ttk.Combobox(top, textvariable=self.mode_v, values=KP.MODES, state="readonly", width=11)
        cb.pack(side="left", padx=(4, 12))
        cb.bind("<<ComboboxSelected>>", lambda _e: self.set_mode())
        self.all_v = tk.BooleanVar(value=False)
        self.show_all_v = tk.BooleanVar(value=False)
        self.imp_v = tk.StringVar(value="10")
        ttk.Button(top, text="?", width=3, command=self.show_help).pack(side="right")

        self.hint = tk.Label(w, text="", anchor="w", bg=THEME["bg_panel"], fg=THEME["accent"],
                             font=THEME["font_head"])
        self.hint.pack(fill="x", padx=8, pady=(6, 2))

        mid = ttk.Frame(w)
        mid.pack(fill="both", expand=True, padx=8)
        left = ttk.Frame(mid)
        left.pack(side="left", fill="y", padx=(0, 8))
        ttk.Label(left, text="Parts  (or click one in the viewport)", font=THEME["font_small"]).pack(anchor="w")
        self.parts_lb = tk.Listbox(left, width=28, height=12, bg=THEME["bg_field"], fg=THEME["fg_text"],
                                   selectbackground=THEME["accent"], exportselection=False,
                                   font=THEME["font_small"])
        self.parts_lb.pack(fill="both", expand=True)
        self.parts_lb.bind("<<ListboxSelect>>", lambda _e: self.pick_part_from_list())
        self.autokey_v = tk.BooleanVar(value=False)
        ttk.Checkbutton(left, text="Auto-key after each move", variable=self.autokey_v,
                        command=self.autokey_toggle).pack(anchor="w", pady=(6, 0))
        self.seqp = SB.SequencePanel(left, self, THEME, lambda m: menu_button(m, "More ▾", [
            ("Make from my keys", self.make_sequences),
            ("Show all of it on the timeline", lambda: self.pick_seq(self.cur_seq())),
            ("Action frame…", self.edit_seq),
            None,
            ("Match to sound…", lambda: self.app.sound_sync_dialog(self.rig.name) if self.rig else None),
        ]))
        self.seqp.pack(fill="x", side="bottom")

        right = ttk.Frame(mid)
        right.pack(side="left", fill="both", expand=True)
        self.head = ttk.Label(right, text="", font=THEME["font_small"], foreground=THEME["fg_dim"])
        self.head.pack(anchor="w")
        self.curve = KC.CurveEditor(right, _Provider(self), THEME, height=240)
        self.curve.pack(fill="both", expand=True, pady=(2, 4))

        self.opts = EZ.OptionsRow(right, THEME, self.cur_part, lambda: getattr(self, "curve", None), self.mode_changed)
        self.opts.apply()
        self.opts.pack(fill="x", pady=(2, 2))

        b1 = ttk.Frame(right)
        b1.pack(fill="x", pady=2)
        for txt, cmd in (("|◀", lambda: self.goto(self.play_range()[0])), ("◀ key", lambda: self.jump_key(-1)),
                         ("▶ Play", self.toggle_play), ("key ▶", lambda: self.jump_key(1))):
            ttk.Button(b1, text=txt, width=7, command=cmd).pack(side="left", padx=(0, 3))
        ttk.Label(b1, text="Frame").pack(side="left", padx=(8, 0))
        self.frame_v = tk.StringVar(value="0")
        e = tk.Entry(b1, textvariable=self.frame_v, width=6, bg=THEME["bg_field"], fg=THEME["fg_text"],
                     insertbackground=THEME["fg_text"])
        e.pack(side="left", padx=(4, 8))
        e.bind("<Return>", lambda _e: self.goto(self._num(self.frame_v, self.frame)))
        ttk.Label(b1, text="Shift+K jumps").pack(side="left")
        self.step_v = tk.StringVar(value="10")
        tk.Entry(b1, textvariable=self.step_v, width=4, bg=THEME["bg_field"], fg=THEME["fg_text"],
                 insertbackground=THEME["fg_text"]).pack(side="left", padx=(4, 8))
        self.sound_v = tk.BooleanVar(value=True)
        ttk.Checkbutton(b1, text="Sound", variable=self.sound_v).pack(side="left", padx=(6, 0))

        b2 = ttk.Frame(right)
        b2.pack(fill="x", pady=(4, 2))
        tk.Button(b2, text="  KEY  (K)  ", command=lambda: self.key_here(), bg=THEME["accent"],
                  fg=THEME["bg_panel"], font=THEME["font_head"], relief="flat",
                  activebackground=THEME["fg_text"]).pack(side="left", padx=(0, 6))
        ttk.Button(b2, text="Delete key", command=self.delete_here).pack(side="left", padx=(0, 4))
        ttk.Button(b2, text="Back to rest", command=self.rest_here).pack(side="left", padx=(0, 4))
        menu_button(b2, "More ▾", [
            ("Key only the move", lambda: self.key_here(what="move")),
            ("Key only the turn", lambda: self.key_here(what="turn")),
            ("Key only the scale", lambda: self.key_here(what="scale")),
            ("Type exact values…", self.type_values),
            None,
            ("Key every part at this frame", self.key_all_here),
            ("Make it loop (last key = first)", self.close_loop),
            ("Move keys in time…", self.shift_keys),
            ("Hold still here…", lambda: self.time_tool("hold")),
            ("Faster / slower…", lambda: self.time_tool("speed")),
            ("Play it backwards", lambda: self.time_tool("reverse")),
            None,
            ("Copy this pose", self.copy_pose),
            ("Paste the pose here", self.paste_pose),
            None,
            ("Clear all keys of this part", self.clear_part),
            None,
            ("Use pivot / motion on every part", self.apply_settings_all),
            ("Show parts without a mesh", self.toggle_show_all),
            ("Reload the existing motion…", self.reimport_ask),
            ("What does this class need?…", self.class_guide),
            ("Raw tracks (old editor)…", self.raw_editor),
        ]).pack(side="left", padx=(0, 4))

        bar = ttk.Frame(w)
        bar.pack(fill="x", padx=8, pady=6)
        self.status = ttk.Label(bar, text="", foreground=THEME["fg_dim"], font=THEME["font_small"])
        self.status.pack(side="left")
        ttk.Button(bar, text="Close", command=self.close).pack(side="right")
        ttk.Button(bar, text="Apply to level", command=self.apply).pack(side="right", padx=(0, 6))
        bar.pack_configure(side="bottom", before=mid)
        b2.pack_configure(side="bottom", before=self.curve)
        b1.pack_configure(side="bottom", before=b2)
        self.opts.pack_configure(side="bottom", before=self.curve)
        self.parts_lb.config(height=3)

        app.pose_key_hook = self.key_from_main
        self.fill_actors()
        self._poll()

    def _num(self, var, default):
        try:
            return float(var.get())
        except (ValueError, tk.TclError):
            return default

    def log(self, s):
        self.status.config(text=s)

    def actor_meshes(self, name=None):
        nm = name or (self.rig.name if self.rig else None)
        return [am for am in (getattr(self.app.doc, "actor_meshes", None) or []) if am.actor == nm]

    def fill_actors(self):
        have = sorted({am.actor for am in (getattr(self.app.doc, "actor_meshes", None) or [])
                       if am.actor in self.sources})
        self.actor_cb.config(values=have)
        if not have:
            self.log("No LPTA actor with geometry here. Make one with Actors > Convert selection to LPTA actor.")
            return
        sel = getattr(self.app, "selection", None)
        pick = None
        if sel is not None and getattr(sel, "actor", None) in have:
            pick = sel.actor
        elif sel is not None and getattr(sel, "tpl", None) in have:
            pick = sel.tpl
        self.pick_actor(pick or have[0])

    def get_rig(self, name):
        r = self.rigs.get(name)
        if r is not None:
            return r
        cls, buf, span, origin = self.sources[name]
        for sn in (getattr(self.app.doc, "snias", None) or []):
            if (sn.tpl or "") == name and getattr(sn, "cls", ""):
                cls = sn.cls
                break
        r = KP.Rig(name, cls, buf, span, origin)
        sc = self.sidecar.get(name)
        if sc:
            r.load_dict(sc)
        step = int(self._num(self.imp_v, 10))
        for ni, nd in enumerate(r.nodes):
            if (nd.get("name") or "") in r.parts:
                continue
            if r.binding(ni) is not None and not r.is_skinned(ni):
                r.import_part(ni, step)
        for am in self.actor_meshes(name):
            ni = r.node_index(am.node)
            if ni is None:
                continue
            p = r.part(ni)
            if not p.local_verts:
                p.local_verts = list(am.local_verts or [])
            if id(am) not in self.saved:
                self.saved[id(am)] = (am, list(am.verts), bool(getattr(am, "edited", False)))
        self.rigs[name] = r
        r.mended = [s for s in r.anim.sequences if abs(s.span - abs(s.end - s.start)) > 0.5]
        for s in r.mended:
            s.span = abs(s.end - s.start)
            r.dirty = True
        return r

    def pick_actor(self, name):
        if not name or name not in self.sources:
            return
        self.actor_v.set(name)
        self.rig = self.get_rig(name)
        warn = [am.node for am in self.actor_meshes() if self.saved.get(id(am), (0, 0, False))[2]]
        lo, hi = self.rig.frame_range()
        self.frame = lo
        self.fill_parts()
        self.fill_seqs()
        self.frame_all()
        self.goto(lo)
        if self.rig.mended:
            self.log("Mended %s: it ran past its last frame and started over. Apply to level, then save."
                     % ", ".join(s.name for s in self.rig.mended))
        if warn:
            self.log("Note: %s has unsaved shape edits - save the level first so keys measure the new shape."
                     % ", ".join(warn[:3]))

    def mesh_nodes(self):
        out = []
        if not self.rig:
            return out
        names = {am.node for am in self.actor_meshes()}
        for ni, nd in enumerate(self.rig.nodes):
            nm = nd.get("name") or ""
            if self.rig.is_skinned(ni) or ni in self.rig._dup_skip:
                continue
            if nm in names or self.show_all_v.get():
                out.append(ni)
        return out

    def fill_parts(self):
        self.parts_lb.delete(0, "end")
        self._part_rows = self.mesh_nodes()
        for ni in self._part_rows:
            nd = self.rig.nodes[ni]
            p = self.rig.parts.get(nd.get("name") or "")
            n = len(p.key_frames()) if p else 0
            depth, cur = 0, nd.get("parent_index")
            while cur is not None and depth < 12:
                depth += 1
                cur = self.rig.nodes[cur].get("parent_index")
            mark = "*" if (p and p.touched) else " "
            self.parts_lb.insert("end", "%s%s%s   %s" % (mark, "  " * depth, nd.get("name") or "?",
                                                         ("%d keys" % n) if n else ""))
        if self._part_rows:
            ni = self.part_ni if self.part_ni in self._part_rows else self._part_rows[0]
            self.select_part(ni, from_list=False)

    def pick_part_from_list(self):
        i = (self.parts_lb.curselection() or [None])[0]
        if i is None or i >= len(self._part_rows):
            return
        self.select_part(self._part_rows[i], from_list=True)

    def select_part(self, ni, from_list=False):
        self.part_ni = ni
        if ni in self._part_rows:
            i = self._part_rows.index(ni)
            self.parts_lb.selection_clear(0, "end")
            self.parts_lb.selection_set(i)
            self.parts_lb.see(i)
        p = self.cur_part()
        if p is not None:
            self.mode_v.set(p.mode)
            self.pivot_v.set(p.pivot_mode)
        if from_list:
            am = self.part_mesh(ni)
            if am is not None:
                try:
                    self.app.set_selection([am])
                except Exception:
                    self.app.selection = am
                    self.app.selected = [am]
        self._last_sel = getattr(self.app, "selection", None)
        self.changed(dirty=False)
        self.frame_all()

    def frame_values(self):
        p = self.cur_part()
        if p is None:
            return
        rows = p.tracks()
        if not (0 <= self.row < len(rows)):
            return
        tr = rows[self.row][1]
        vals = [c for _f, v in (tr.sample_curve(self.curve.f0, self.curve.f1) or tr.keys) for c in v]
        if not vals:
            vals = list(KP.DEFAULTS[tr.kind])
        lo, hi = min(vals), max(vals)
        if hi - lo < 1e-6:
            lo, hi = lo - 1.0, hi + 1.0
        pad = (hi - lo) * 0.15
        self.curve.v0, self.curve.v1 = lo - pad, hi + pad
        self.curve.redraw()

    def frame_all(self):
        self.curve.frame_all()
        self.frame_values()

    def cur_part(self):
        if self.rig is None or self.part_ni is None:
            return None
        return self.rig.part(self.part_ni)

    def part_mesh(self, ni):
        nm = self.rig.nodes[ni].get("name") or ""
        sel = getattr(self.app, "selection", None)
        if sel is not None and getattr(sel, "actor", None) == self.rig.name and sel.node == nm:
            return sel
        for am in self.actor_meshes():
            if am.node == nm:
                return am
        return None

    def _poll(self):
        try:
            if not self.win.winfo_exists():
                return
        except Exception:
            return
        vp = getattr(self.app, "vp", None)
        if vp is not None and not getattr(vp, "_modal", None) and not getattr(vp, "_drag_mode", None):
            for _k, (am, _v, ed) in self.saved.items():
                if getattr(am, "edited", False) != ed:
                    am.edited = ed
        sel = getattr(self.app, "selection", None)
        if sel is not getattr(self, "_last_sel", None):
            self._last_sel = sel
            act = getattr(sel, "actor", None)
            if act and act in self.sources:
                if self.rig is None or act != self.rig.name:
                    self.pick_actor(act)
                ni = self.rig.node_index(sel.node)
                if ni is not None and ni != self.part_ni:
                    if ni not in getattr(self, "_part_rows", []):
                        self.show_all_v.set(True)
                        self.fill_parts()
                    self.select_part(ni)
        self.update_hint()
        self.win.after(150, self._poll)

    def set_mode(self):
        targets = list(self.rig.parts.values()) if self.all_v.get() else [self.cur_part()]
        for p in targets:
            if p is None:
                continue
            p.mode = self.mode_v.get()
            if p.has_keys():
                p.touched = True
        self.rig.dirty = True
        self.changed()

    def set_pivot(self):
        mode = self.pivot_v.get()
        p0 = self.cur_part()
        if p0 is None:
            return
        if mode == "custom":
            c = p0.pivot_local()
            r = self.app._form("Custom pivot of %s" % p0.name, [
                (None, "In the part's own coordinates (its mesh's local space).\n"
                       "The part turns and scales about this point between keys.", "note", None, None),
                ("x", "X", "float", round(c[0], 3), None), ("y", "Y", "float", round(c[1], 3), None),
                ("z", "Z", "float", round(c[2], 3), None)])
            if not r:
                self.pivot_v.set(p0.pivot_mode)
                return
            custom = (float(r["x"]), float(r["y"]), float(r["z"]))
        targets = list(self.rig.parts.values()) if self.all_v.get() and mode != "custom" else [p0]
        for p in targets:
            v = self.refit_values(p)
            p.pivot_mode = mode
            if mode == "custom":
                p.pivot_custom = custom
            if v:
                self.rekey_same(p, v)
        self.rig.dirty = True
        self.changed()

    def pivot_at(self, am, point):
        p = self.cur_part()
        back = KP.mat_inv(KP.mat_mul(self.rig.world(self.frame)[self.part_ni], KP.placement16(self.app.doc, am)))
        if back is None:
            return
        v = self.refit_values(p)
        p.pivot_mode, p.pivot_custom = "custom", tuple(KP.apply(back, point))
        self.pivot_v.set("custom")
        if v:
            self.rekey_same(p, v)
            self.rig.dirty = True
        self.show_path()
        self.changed()

    def refit_values(self, p):
        if not p.has_keys():
            return None
        def has(t, f):
            return any(abs(k - f) < 1e-3 for k, _v in t.keys)
        out = []
        for f in sorted({k for t in (p.move, p.turn, p.scale) for k, _v in t.keys}):
            out.append((f, p.local_at(f), has(p.move, f), has(p.turn, f), has(p.scale, f)))
        return out

    def rekey_same(self, p, saved):
        p.move.keys, p.turn.keys, p.scale.keys = [], [], []
        for f, local, hm, ht, hs in saved:
            v = p.values_from_local(local, f)
            if v is None:
                continue
            p.set_key(f, v[0] if hm else None, v[1] if ht else None, v[2] if hs else None)

    def changed(self, dirty=True):
        p = self.cur_part()
        if self.rig is None:
            return
        lo, hi = self.rig.frame_range()
        nk = len(p.key_frames()) if p else 0
        self.head.config(text="%s [%s]   %s: %d keys   frames %g - %g%s" % (
            self.rig.name, self.rig.cls or "-", p.name if p else "-", nk, lo, hi,
            "   (not applied)" if any(r.dirty for r in self.rigs.values()) else ""))
        if dirty:
            self.refresh_part_row()
        self.goto(self.frame, redraw_curve=True)
        self.update_hint()

    def refresh_part_row(self):
        if self.part_ni not in getattr(self, "_part_rows", []):
            return
        i = self._part_rows.index(self.part_ni)
        nd = self.rig.nodes[self.part_ni]
        p = self.rig.parts.get(nd.get("name") or "")
        n = len(p.key_frames()) if p else 0
        depth, cur = 0, nd.get("parent_index")
        while cur is not None and depth < 12:
            depth += 1
            cur = self.rig.nodes[cur].get("parent_index")
        txt = "%s%s%s   %s" % ("*" if (p and p.touched) else " ", "  " * depth, nd.get("name") or "?",
                               ("%d keys" % n) if n else "")
        self.parts_lb.delete(i)
        self.parts_lb.insert(i, txt)
        self.parts_lb.selection_set(i)

    def pose_viewport(self):
        if self.rig is None:
            return
        world = self.rig.world(self.frame)
        doc = self.app.doc
        for am in self.actor_meshes():
            ni = self.rig.node_index(am.node)
            if ni is None or world[ni] is None or self.rig.is_skinned(ni):
                continue
            lv = am.local_verts or []
            if not lv:
                continue
            m = KP.mat_mul(world[ni], KP.placement16(doc, am))
            am.verts = KP.apply_all(m, lv)
            st = self.saved.get(id(am))
            if st is not None:
                am.edited = st[2]
        self.show_path(world)
        self.drop_lists(self.actor_meshes())

    def snap_base(self, objs):
        rows = []
        for am in objs:
            if self.rig is None or getattr(am, "actor", None) != self.rig.name or not am.local_verts:
                return None
            ni = self.rig.node_index(am.node)
            if ni is None or self.rig.is_skinned(ni):
                return None
            p = self.rig.part(ni)
            m = KP.mat_mul(KP.mat_mul(p.r0, self.rig.parent_world(ni, self.frame)), KP.placement16(self.app.doc, am))
            rows.append((am, p, m))
        if not rows:
            return None
        am, p, m = rows[0]
        now = KP.fit_affine(am.local_verts, am.verts, am.faces)
        if now is None:
            return None
        a, b = KP.apply(now, p.pivot_local()), KP.apply(m, p.pivot_local())
        pts = [v for am, _p, m in rows for v in KP.apply_all(m, am.local_verts)]
        size = tuple(max(v[k] for v in pts) - min(v[k] for v in pts) for k in range(3))
        return tuple(a[k] - b[k] for k in range(3)), size

    def drop_lists(self, meshes):
        vp = getattr(self.app, "vp", None)
        if vp is None:
            return
        try:
            from OpenGL import GL
        except Exception:
            GL = None
        for am in meshes:
            for name in ("_adlist", "_dlist"):
                cache = getattr(vp, name, None)
                got = cache.pop(id(am), None) if cache is not None else None
                if got and GL is not None:
                    try:
                        GL.glDeleteLists(got[0], 1)
                    except Exception:
                        pass
            bb = getattr(vp, "_bbox_cache", None)
            if bb is not None:
                bb.pop(id(am), None)
        vp._vsc = None
        try:
            vp.request_redraw()
        except Exception:
            pass

    def show_path(self, world=None):
        app = self.app
        p = self.cur_part()
        am = self.part_mesh(self.part_ni) if p is not None else None
        if p is None or am is None:
            app.motion_path = None
            app.motion_path_keys = None
            app.motion_pivot = None
            return
        pl = KP.placement16(app.doc, am)
        pivot = p.pivot_local()
        w = world or self.rig.world(self.frame)
        app.motion_pivot = KP.apply(KP.mat_mul(w[self.part_ni], pl), pivot) if w[self.part_ni] else None
        if not p.has_keys():
            app.motion_path = None
            app.motion_path_keys = None
            return
        lo, hi = p.frame_range()
        if hi <= lo:
            app.motion_path = None
            app.motion_path_keys = [app.motion_pivot] if app.motion_pivot else None
            return
        sig = (self.rig.name, self.part_ni, id(am), tuple(pl), p.mode, p.pivot_mode, tuple(p.pivot_custom),
               p.touched, tuple(p.move.keys), tuple(p.turn.keys), tuple(p.scale.keys),
               tuple((q.name, q.touched, len(q.move.keys) + len(q.turn.keys)) for q in self.rig.parts.values()))
        if getattr(self, "_path_sig", None) == sig and app.motion_path:
            app.motion_path_frame = self.frame
            return
        self._path_sig = sig
        n = max(2, min(160, int(hi - lo) + 1))
        path, keys = [], []
        override = {}
        for i in range(n):
            f = lo + (hi - lo) * i / float(n - 1)
            override[self.part_ni] = p.local_at(f)
            ww = self.rig.world(f, override)
            path.append((f, KP.apply(KP.mat_mul(ww[self.part_ni], pl), pivot)))
        for f in p.key_frames():
            override[self.part_ni] = p.local_at(f)
            ww = self.rig.world(f, override)
            keys.append(KP.apply(KP.mat_mul(ww[self.part_ni], pl), pivot))
        app.motion_path = path
        app.motion_path_keys = keys
        app.motion_path_frame = self.frame

    def goto(self, f, redraw_curve=True):
        self.frame = float(f)
        self.frame_v.set("%g" % round(self.frame, 2))
        self.app.motion_path_frame = self.frame
        self.pose_viewport()
        self.curve.redraw()
        self.opts.sync()

    def _key_event(self, e):
        if isinstance(e.widget, tk.Entry):
            return
        self.key_here(step=bool(e.state & 1))
        return "break"

    def key_from_main(self, shift=False):
        self.key_here(step=shift)

    def key_here(self, what="all", step=False, quiet=False):
        if self.rig is None:
            return
        sel = getattr(self.app, "selection", None)
        targets = []
        for e in (getattr(self.app, "selected", None) or ([sel] if sel is not None else [])):
            if getattr(e, "actor", None) == self.rig.name:
                ni = self.rig.node_index(e.node)
                if ni is not None and not self.rig.is_skinned(ni):
                    targets.append((ni, e))
        if not targets:
            am = self.part_mesh(self.part_ni) if self.part_ni is not None else None
            if am is None:
                if not quiet:
                    self.log("Select a part of %s first." % self.rig.name)
                return
            targets = [(self.part_ni, am)]
        f = float(round(self.frame))
        done = []
        for ni, am in sorted(targets, key=lambda t: self.rig._topo.index(t[0])):
            v = self.rig.key_from_world(ni, f, am.local_verts or [], am.verts,
                                        KP.placement16(self.app.doc, am), am.faces, what)
            if v is None:
                self.log("Could not measure %s (too few points)." % am.node)
                continue
            mv, tn = self.opts.move(), self.opts.turn()
            if mv or tn:
                self.rig.part(ni).set_key(
                    f, tuple(EZ.stepped(c, mv) for c in v[0]) if what in ("all", "move") else None,
                    tuple(EZ.stepped(c, tn) for c in v[1]) if what in ("all", "turn") else None)
            st = self.saved.get(id(am))
            if st is not None:
                am.edited = st[2]
            done.append(self.rig.nodes[ni].get("name") or "?")
        if not done:
            return
        self.log("Keyed %s at frame %d%s." % (", ".join(done[:4]), f, "" if what == "all" else " (%s)" % what))
        if step:
            self.frame = f + max(1.0, self._num(self.step_v, 10))
        self.rig.dirty = True
        self.changed()

    def key_all_here(self):
        if self.rig is None:
            return
        f = float(round(self.frame))
        n = 0
        for ni in self.mesh_nodes():
            p = self.rig.part(ni)
            v = p.values_from_local(self.rig.local(ni, f), f)
            if v is None:
                continue
            p.set_key(f, *v)
            n += 1
        self.rig.dirty = True
        self.fill_parts()
        self.log("Keyed %d part(s) at frame %d as they stand." % (n, f))
        self.changed()

    def type_values(self):
        p = self.cur_part()
        if p is None:
            return
        f = float(round(self.frame))
        mv, tn, sc = p.values(f)
        r = self.app._form("Pose of %s at frame %g" % (p.name, f), [
            (None, "Move is in the parent's space, from the rest pose. Turn is in degrees\n"
                   "(yaw about Y, pitch about X, roll about Z) and can go past 360 for spins.",
             "note", None, None),
            ("f", "Frame", "float", f, None),
            ("mx", "Move X", "float", round(mv[0], 3), None), ("my", "Move Y", "float", round(mv[1], 3), None),
            ("mz", "Move Z", "float", round(mv[2], 3), None),
            ("ty", "Turn yaw (Y)", "float", round(tn[0], 3), None),
            ("tp", "Turn pitch (X)", "float", round(tn[1], 3), None),
            ("tr", "Turn roll (Z)", "float", round(tn[2], 3), None),
            ("sx", "Scale X", "float", round(sc[0], 4), None), ("sy", "Scale Y", "float", round(sc[1], 4), None),
            ("sz", "Scale Z", "float", round(sc[2], 4), None)])
        if not r:
            return
        p.set_key(r["f"], (r["mx"], r["my"], r["mz"]), (r["ty"], r["tp"], r["tr"]), (r["sx"], r["sy"], r["sz"]))
        self.rig.dirty = True
        self.changed()

    def rest_here(self):
        p = self.cur_part()
        if p is None:
            return
        p.set_key(round(self.frame), KP.DEFAULTS["move"], KP.DEFAULTS["turn"], KP.DEFAULTS["scale"])
        self.rig.dirty = True
        self.changed()

    def delete_here(self):
        p = self.cur_part()
        if p is None:
            return
        n = p.remove_keys_at(self.frame)
        self.rig.dirty = True
        self.log("Removed %d key(s)." % n)
        self.changed()

    def close_loop(self):
        p = self.cur_part()
        if p is None or not p.has_keys():
            return
        lo, hi = p.frame_range()
        end = hi if hi > lo else lo + max(1.0, self._num(self.step_v, 10))
        r = self.app._form("Loop %s" % p.name, [
            ("end", "Last frame (gets the first key's pose)", "float", end, None),
            ("spin", "Plus whole turns about yaw (a spinning blade: 1)", "int", 0, None)])
        if not r:
            return
        mv, tn, sc = p.values(lo)
        p.set_key(float(r["end"]), mv, (tn[0] + 360.0 * int(r["spin"]), tn[1], tn[2]), sc)
        self.rig.dirty = True
        self.changed()

    def mode_changed(self):
        p = self.cur_part()
        if p is not None and p.has_keys():
            p.touched = True
            self.rig.dirty = True
        self.changed()

    def copy_pose(self):
        p = self.cur_part()
        if p is not None:
            self.pose_clip = p.values(self.frame)
            self.log("Copied the pose of %s at frame %g." % (p.name, self.frame))

    def paste_pose(self):
        p, v = self.cur_part(), getattr(self, "pose_clip", None)
        if p is None or v is None:
            self.log("Copy a pose first.")
            return
        p.set_key(round(self.frame), *v)
        self.rig.dirty = True
        self.changed()

    def time_tool(self, kind):
        p = self.cur_part()
        if p is None or not p.has_keys():
            self.log("This part has no keys yet.")
            return
        rows = [("all", "Every part of this actor", "bool", True, None),
                ("seqs", "Change its sequences too", "bool", True, None)]
        if kind == "hold":
            rows.insert(0, ("n", "Stay still at frame %g for (frames)" % round(self.frame), "int", 15, None))
        elif kind == "speed":
            rows.insert(0, ("n", "Speed (2 = twice as fast, 0.5 = half)", "float", 2.0, None))
        r = self.app._form({"hold": "Hold still", "speed": "Faster / slower", "reverse": "Play it backwards"}[kind], rows)
        if not r or (kind != "reverse" and r["n"] <= 0):
            return
        self.apply_time(kind, float(r.get("n", 0)), r["all"], r["seqs"])

    def apply_time(self, kind, n, every=True, seqs=True):
        parts = [q for q in self.rig.parts.values() if q.has_keys()] if every else [self.cur_part()]
        at = float(round(self.frame))
        fs = [f for q in parts for f in q.key_frames()]
        lo, hi = min(fs), max(fs)
        for q in parts:
            if kind == "hold":
                q.hold(at, n)
            elif kind == "speed":
                q.stretch(lo, 1.0 / n)
            else:
                q.reverse(lo, hi)
            q.touched = True
        if seqs and kind != "reverse":
            def fn(f):
                return (f + n if f > at + 1e-6 else f) if kind == "hold" else float(round(lo + (f - lo) / n))
            for s in self.rig.anim.sequences:
                rate = abs(s.end - s.start) / s.duration_ms if s.duration_ms > 0 else 0.0
                s.start, s.end = fn(s.start), fn(s.end)
                s.span = abs(s.end - s.start)
                if rate > 0 and s.span > 0:
                    s.duration_ms = s.span / rate
        self.rig.dirty = True
        self.fill_seqs()
        self.changed()
        self.frame_all()

    def shift_keys(self):
        p = self.cur_part()
        if p is None:
            return
        r = self.app._form("Move keys in time", [
            ("from", "Keys at or after frame", "float", round(self.frame), None),
            ("by", "Move them by (frames)", "float", 10.0, None),
            ("all", "Every part of this actor", "bool", True, None)])
        if not r:
            return
        parts = [q for q in self.rig.parts.values() if q.has_keys()] if r["all"] else [p]
        for q in parts:
            q.shift(r["from"], r["by"])
            q.touched = True
        self.rig.dirty = True
        self.changed()

    def clear_part(self):
        p = self.cur_part()
        if p is None or not p.has_keys():
            return
        if not messagebox.askyesno("Animate parts", "Remove every key of %s?" % p.name, parent=self.win):
            return
        p.move.keys, p.turn.keys, p.scale.keys = [], [], []
        p.key_modes = {}
        p.touched = True
        self.rig.dirty = True
        self.changed()

    def reimport_ask(self):
        if self.rig is None or self.part_ni is None:
            return
        r = self.app._form("Reload the existing motion", [
            (None, "Reads the motion stored in the level for this part and turns it into keys.\n"
                   "Your keys on this part are replaced.", "note", None, None),
            ("step", "One key every (frames)", "int", int(self._num(self.imp_v, 10)), None)])
        if not r:
            return
        self.imp_v.set(str(max(1, int(r["step"]))))
        n = self.rig.import_part(self.part_ni, int(self._num(self.imp_v, 10)))
        p = self.cur_part()
        if p is not None:
            p.touched = False
        self.log("Loaded %d key(s)." % n if n else "This part has no stored motion.")
        self.changed()

    def apply_settings_all(self):
        if self.rig is None:
            return
        self.all_v.set(True)
        self.set_pivot()
        self.set_mode()
        self.all_v.set(False)
        self.log("Every part now uses: turns about %s, %s between keys." % (self.pivot_v.get(), self.mode_v.get()))

    def toggle_show_all(self):
        self.show_all_v.set(not self.show_all_v.get())
        self.fill_parts()

    def class_guide(self):
        import wr_classguide as CG
        CG.show_guide(self.app, self.rig.cls if self.rig else "", parent=self.win)

    def show_help(self):
        messagebox.showinfo("Animate parts", HELP, parent=self.win)

    def update_hint(self):
        p = self.cur_part()
        if self.rig is None:
            t = "Make an actor first: select a mesh, then Actors > Convert selection to LPTA actor."
        elif p is None:
            t = "Click the part you want to animate (in the viewport or the list)."
        else:
            n = len(p.key_frames())
            if n == 0:
                t = "Frame %g: put %s where it starts, then press K." % (self.frame, p.name)
            elif n == 1:
                t = "Go to a later frame (click the ruler), move / turn %s with G or R, then press K." % p.name
            elif any(r.dirty for r in self.rigs.values()):
                t = "%d keys. Press Play to watch it. When it looks right: Apply to level, then save." % n
            else:
                t = "%d keys. Add more keys, or pick another part." % n
        if self.hint.cget("text") != t:
            self.hint.config(text=t)

    def reimport(self):
        if self.rig is None or self.part_ni is None:
            return
        if not messagebox.askyesno("Animate parts", "Replace this part's keys with the motion stored in the "
                                                    "level (one key every %s frames)?" % self.imp_v.get(),
                                   parent=self.win):
            return
        n = self.rig.import_part(self.part_ni, int(self._num(self.imp_v, 10)))
        p = self.cur_part()
        if p is not None:
            p.touched = False
        self.log("Imported %d key(s)." % n if n else "This part has no stored motion.")
        self.changed()

    def jump_key(self, d):
        p = self.cur_part()
        ks = p.key_frames() if p else []
        if not ks:
            return
        if d < 0:
            prev = [k for k in ks if k < self.frame - 1e-3]
            self.goto(prev[-1] if prev else ks[0])
        else:
            nxt = [k for k in ks if k > self.frame + 1e-3]
            self.goto(nxt[0] if nxt else ks[-1])

    def fill_seqs(self):
        if self.cur_seq() is None:
            self.seq = None
        self.seqp.fill()

    def cur_seq(self):
        return next((s for s in (self.rig.anim.sequences if self.rig else []) if s is self.seq), None)

    def pick_seq(self, s):
        self.seqp.commit()
        self.seq = s
        self.seqp.fill()
        self.frame_all()
        if s is not None:
            lo, hi = min(s.start, s.end), max(s.start, s.end)
            pad = max(2.0, (hi - lo) * 0.12)
            self.curve.f0, self.curve.f1 = lo - pad, hi + pad
            self.frame_values()
        self.goto(self.play_range()[0])

    def seq_changed(self, said=""):
        self.rig.dirty = True
        self.seqp.fill()
        self.changed()
        if said:
            self.log(said)
    def play_range(self):
        s = self.cur_seq()
        if s is not None:
            return s.start, s.end
        r = self.rig.key_range() if self.rig else None
        if r:
            return r
        return self.rig.frame_range() if self.rig else (0.0, 30.0)

    def make_sequences(self):
        if self.rig is None:
            return
        r = self.rig.key_range() or self.rig.frame_range()
        lo, hi = r
        pre = KP.sequence_presets(self.rig.cls, lo, hi)
        names = ", ".join("%s %g→%g" % (n, a, b) for n, a, b, _m in pre)
        f = self.app._form("Sequences from keys", [
            (None, "Class %s gets: %s\n"
                   "Sequences with the same names are replaced; others stay." % (self.rig.cls or "-", names),
             "note", None, None),
            ("fps", "Frames per second", "float", 30.0, None)])
        if not f:
            return
        for nm, a, b, _ms in KP.sequence_presets(self.rig.cls, lo, hi, float(f["fps"])):
            ms = abs(b - a) / max(0.1, float(f["fps"])) * 1000.0
            self.rig.anim.add_sequence(nm, a, b, ms, 0)
        self.rig.dirty = True
        self.fill_seqs()
        self.changed()

    def add_seq(self):
        if self.rig is None:
            return
        rows, r = self.rig.anim.sequences, self.rig.key_range()
        lo, hi = r or (0.0, 30.0)
        if rows:
            lo = float(round(max([max(s.start, s.end) for s in rows] + ([r[1]] if r else [])) + 5))
            hi = lo + 30.0
        s = self.rig.anim.add_sequence(SB.free_name(rows), lo, hi, max(1.0, hi - lo) / 30.0 * 1000.0, 0)
        self.pick_seq(s)
        self.seq_changed("New sequence on frames %g to %g. Type its name, then key your poses between those frames."
                         % (lo, hi))
        self.seqp.e["name"].focus_set()
        self.seqp.e["name"].selection_range(0, "end")

    def edit_seq(self):
        s = self.cur_seq()
        if s is None:
            self.log("Click a sequence in the list first.")
            return
        r = self.app._form("Action frame of %s" % s.name, [
            ("act", "Action frame", "int", s.action_frame, None)])
        if r:
            s.action_frame = int(r["act"])
            self.seq_changed()

    def del_seq(self):
        s = self.cur_seq()
        if s is None:
            self.log("Click a sequence in the list first.")
            return
        if not messagebox.askyesno("Animate parts", "Delete sequence %s? Its keys stay." % s.name, parent=self.win):
            return
        self.rig.anim.remove_sequence(s.name)
        self.seq = None
        self.seq_changed("Deleted %s." % s.name)
    def toggle_play(self):
        self.playing = not self.playing
        self.hush()
        if self.playing:
            s = self.cur_seq()
            if s is not None and self.sound_v.get():
                self.goto(s.start)
                self.play_sound()
            self._t = time.time()
            self._tick()

    def hush(self):
        ch, self._ch = getattr(self, "_ch", None), None
        if hasattr(ch, "stop"):
            ch.stop()

    def play_sound(self):
        import wr_soundsync as SS
        self.hush()
        s = self.cur_seq()
        if s is None or not self.sound_v.get():
            return
        rows = SS.sounds_for(self.app.sync_sheet(self.rig.name)[1], s.name)
        if rows and "actionframe" not in rows[0][2]:
            kv = rows[0][2]
            self._ch = self.app.snd_bank().play(kv["name"], SS.SND._yes(kv, "isinfloop"),
                                                SS.SND.db_gain(SS.SND._num(kv, "volume")))

    def _fps(self):
        s = self.cur_seq()
        if s is not None and s.duration_ms > 0:
            return abs(s.end - s.start) / (s.duration_ms / 1000.0)
        return 30.0

    def _tick(self):
        if not self.playing:
            return
        try:
            if not self.win.winfo_exists():
                return
        except Exception:
            return
        now = time.time()
        dt, self._t = now - self._t, now
        a, b = self.play_range()
        lo, hi = min(a, b), max(a, b)
        back = b < a
        f = self.frame + (-dt if back else dt) * self._fps()
        again = f > hi or f < lo
        if f > hi:
            f = lo
        elif f < lo:
            f = hi
        if again:
            self.play_sound()
        self.goto(f)
        self.win.after(33, self._tick)

    def autokey_toggle(self):
        on = bool(self.autokey_v.get())
        self.app.autokey = self._autokey_fire if on else None
        self.log("Auto-key on: finishing a move keys the part at the current frame." if on else "Auto-key off.")

    def _autokey_fire(self):
        if self.autokey_v.get():
            self.key_here(quiet=True)

    def raw_editor(self):
        try:
            self.app.keyframe_editor()
        except Exception as ex:
            self.log("Could not open the old editor: %s" % ex)

    def apply(self):
        self.seqp.commit()
        app = self.app
        doc = app.doc
        todo = [r for r in self.rigs.values() if r.dirty]
        if not todo:
            self.log("Nothing changed.")
            return
        for rig in todo:
            if rig.edited_parts() and not rig.anim.sequences:
                if messagebox.askyesno("Animate parts", "%s has no sequence, so the game would never play it.\n"
                                                        "Make the usual ones for class %s from the keys?"
                                       % (rig.name, rig.cls or "-"), parent=self.win):
                    lo, hi = rig.key_range()
                    for nm, a, b, ms in KP.sequence_presets(rig.cls, lo, hi):
                        rig.anim.add_sequence(nm, a, b, ms, 0)
        app.push_undo("animate parts")
        done = []
        for rig in todo:
            vb = {}
            for am in self.actor_meshes(rig.name):
                ni = rig.node_index(am.node)
                if ni is not None and am.local_verts and ni not in vb:
                    vb[ni] = list(am.local_verts)
            made = commit_rig(app, rig, vb, self.win)
            if made is None:
                continue
            self.sources[rig.name] = (rig.cls, rig.buf, rig.span, rig.origin)
            done.append((rig.name, made))
        doc.dirty = True
        try:
            sc = KP.write_sidecar(doc, self.rigs)
        except Exception as ex:
            sc = None
            app.log("Animate parts: could not save the keys file: %s" % ex)
        for nm, made in done:
            app.log("Animate parts: %s - %s" % (nm, ", ".join("%s key %d (%d frames)" % m for m in made)
                                                 or "sequences only"))
        if sc:
            app.log("  your keys are kept in %s; save the level to keep the animation" % sc)
        self.refresh_meshes()
        self.fill_parts()
        self.fill_seqs()
        self.log("Applied %d actor(s). Save the level to keep it." % len(done))
        self.changed(dirty=False)

    def refresh_meshes(self):
        app = self.app
        keep = {}
        for k, (am, verts, ed) in self.saved.items():
            keep[(am.actor, am.node)] = ed
            am.edited = ed
        try:
            app.refresh_actor_preview(frame=False, quiet=True)
        except Exception:
            pass
        self.saved = {}
        for am in (getattr(app.doc, "actor_meshes", None) or []):
            if am.actor in self.rigs:
                ed = keep.get((am.actor, am.node), bool(getattr(am, "edited", False)))
                self.saved[id(am)] = (am, list(am.verts), ed)
                rig = self.rigs[am.actor]
                ni = rig.node_index(am.node)
                if ni is not None:
                    p = rig.part(ni)
                    p.local_verts = list(am.local_verts or [])
        self.pose_viewport()

    def close(self):
        if any(r.dirty for r in self.rigs.values()):
            if not messagebox.askyesno("Animate parts", "Close without applying your keys?", parent=self.win):
                return
        self.playing = False
        self.hush()
        app = self.app
        if getattr(app, "pose_key_hook", None) == self.key_from_main:
            app.pose_key_hook = None
        if self.autokey_v.get():
            app.autokey = None
        for _k, (am, verts, ed) in self.saved.items():
            am.verts = verts
            am.edited = ed
        if any(r.origin != "source" for r in self.rigs.values()):
            try:
                self._repose_rest()
            except Exception:
                pass
        app.motion_path = None
        app.motion_path_keys = None
        app.motion_path_frame = None
        app.motion_pivot = None
        app._pose_window = None
        try:
            app.vp.invalidate_display_lists()
            app.vp.request_redraw()
        except Exception:
            pass
        self.win.destroy()

    def _repose_rest(self):
        import wr_animpreview as AP
        for rig in self.rigs.values():
            if rig.origin == "source":
                continue
            seqs = [dict(name=s.name, start=s.start, end=s.end) for s in rig.anim.sequences]
            f = AP.rest_frame(rig.cls, seqs, 0.0)
            world = rig.world(f)
            for am in self.actor_meshes(rig.name):
                if getattr(am, "edited", False):
                    continue
                ni = rig.node_index(am.node)
                if ni is None or world[ni] is None or not am.local_verts:
                    continue
                am.verts = KP.apply_all(KP.mat_mul(world[ni], KP.placement16(self.app.doc, am)), am.local_verts)


def commit_rig(app, rig, verts_by_node, parent=None):
    import wr_keyframe as KF
    import obj_to_lg as W
    import wr_actorlib as AL
    doc = app.doc
    made = rig.bake_into_anim()
    lo, hi = rig.frame_range()
    b = rig.swept_bounds(verts_by_node, lo, hi)
    if b and rig.anim.sequences:
        KF.set_bvols_from_bounds(rig.anim, b)
    probs = [q for q in rig.anim.validate() if "will not load" in q]
    if probs:
        messagebox.showerror("Animate parts", "%s:\n%s" % (rig.name, "\n".join(probs)), parent=parent)
        return None
    ch = KF.patch_template(rig.buf, rig.name, rig.anim, W, AL, bindings=dict(rig.binds))
    if ch is None:
        app.log("Animate parts: %s could not be rebuilt - skipped" % rig.name)
        return None
    if rig.origin == "pending":
        doc.pending_tpl_chunks = [c for c in (getattr(doc, "pending_tpl_chunks", None) or [])
                                  if not _chunk_is(KF, c, rig.name)] + [ch]
    else:
        doc.tpl_overrides = dict(getattr(doc, "tpl_overrides", None) or {})
        doc.tpl_overrides[rig.name] = ch
        rig.origin = "override"
    blob = ch.to_bytes(0)
    span = next(((s, e) for n, _c, s, e in KF.template_blocks(blob) if n == rig.name), None)
    if span:
        parts = rig.parts
        rig.set_source(blob, span)
        rig.parts = parts
        rig.binds = {}
        for p in parts.values():
            p.touched = False
    rig.dirty = False
    return made


def _chunk_is(KF, chunk, name):
    try:
        for n, _c, _s, _e in KF.template_blocks(chunk.to_bytes(0)):
            if n == name:
                return True
    except Exception:
        pass
    return False


class PoseKeyMixin(object):

    def pose_editor(self):
        w = getattr(self, "_pose_window", None)
        if w is not None:
            try:
                w.win.lift()
                return
            except Exception:
                pass
        self._pose_window = PoseWindow(self)
