from wr_sheets import tpl_sheets
import math
import tkinter as tk
from tkinter import ttk, messagebox

import wr_classrules as CR

LEVELS = {"error": ("✗", "#ff7070"), "warn": ("!", "#ffd36b"), "info": ("·", "#9fb4c8"), "ok": ("✓", "#7ddc8a")}


class KFClassMixin(object):

    def _build_class_tab(self, nb):
        f = ttk.Frame(nb)
        nb.add(f, text="Class setup")
        top = ttk.Frame(f)
        top.pack(fill="x", pady=(4, 2))
        self.cls_lbl = ttk.Label(top, text="", font=self.T["font_head"])
        self.cls_lbl.pack(side="left")
        ttk.Button(top, text="Re-check", command=self._refresh_class).pack(side="right")
        body = ttk.Frame(f)
        body.pack(fill="both", expand=True)
        self.cls_text = tk.Text(body, height=14, width=60, wrap="word", bg=self.T["bg_field"],
                                fg=self.T["fg_text"], font=self.T["font_small"], relief="flat", padx=8, pady=6)
        self.cls_text.pack(side="left", fill="both", expand=True)
        self.cls_checks = tk.Text(body, height=14, width=46, wrap="word", bg=self.T["bg_field"],
                                  fg=self.T["fg_text"], font=self.T["font_small"], relief="flat", padx=8, pady=6)
        self.cls_checks.pack(side="left", fill="both", expand=True, padx=(6, 0))
        for k, (_m, col) in LEVELS.items():
            self.cls_checks.tag_configure(k, foreground=col)
        pre = ttk.LabelFrame(f, text="One-click setup (replaces key 0 and the class's sequences)")
        pre.pack(fill="x", pady=(6, 2))
        for i, (txt, kind) in enumerate((("Swinging door", "door_swing"), ("Sliding door (up)", "door_slide"),
                                        ("Lever / switch", "lever"), ("Lift (up / down)", "lift"),
                                        ("Spinning blade", "blade"), ("Fix rest pose", "fix_rest"))):
            ttk.Button(pre, text=txt, command=lambda k=kind: self._preset(k)).grid(row=0, column=i, padx=3, pady=4)
        pl = ttk.Frame(f)
        pl.pack(fill="x", pady=(2, 4))
        ttk.Label(pl, text="Play sequence").pack(side="left")
        self.play_seq_v = tk.StringVar()
        self.play_seq_cb = ttk.Combobox(pl, textvariable=self.play_seq_v, width=16, state="readonly")
        self.play_seq_cb.pack(side="left", padx=4)
        ttk.Button(pl, text="▶ Play in viewport", command=self._play_seq).pack(side="left")
        ttk.Button(pl, text="■ Stop", command=self._stop_seq).pack(side="left", padx=4)

    def _cur_class(self):
        return next((c for n, c, _s, _e, _b in self.blocks if n == self.cur_name), "") or ""

    def _cur_script(self):
        doc = self.app.doc
        ed = getattr(doc, "tpl_script_edits", None) or {}
        if self.cur_name in ed:
            return ed[self.cur_name]
        return (tpl_sheets(doc)).get(self.cur_name, "")

    def _refresh_class(self):
        if not getattr(self, "cls_text", None):
            return
        cls = self._cur_class()
        self.cls_lbl.config(text="%s  -  class: %s" % (self.cur_name or "-", cls or "(none)"))
        self.cls_text.config(state="normal")
        self.cls_text.delete("1.0", "end")
        self.cls_text.insert("1.0", CR.text(cls))
        self.cls_text.config(state="disabled")
        bound = [nm for nm, ix, _vc in self._bindings() if ix is not None and ix >= 0] if self.cur_name else []
        res = CR.check(self.cur, cls, self._cur_script(), bound,
                       [nm for nm, _ix, _vc in self._bindings()] if self.cur_name else None)
        self.cls_checks.config(state="normal")
        self.cls_checks.delete("1.0", "end")
        self.cls_checks.insert("end", "CHECKS\n\n")
        for lvl, msg in res:
            mark, _c = LEVELS.get(lvl, ("·", ""))
            self.cls_checks.insert("end", "%s %s\n\n" % (mark, msg), lvl)
        self.cls_checks.config(state="disabled")
        names = [s.name for s in (self.cur.sequences if self.cur else [])]
        self.play_seq_cb.config(values=names)
        if names and self.play_seq_v.get() not in names:
            self.play_seq_v.set(names[0])

    def _local_bounds(self):
        b = self._mesh_bounds(self.cur_name)
        return b or ((-1.0, 0.0, -0.1), (1.0, 2.0, 0.1))

    def _bind_first_node(self):
        binds = self._bindings()
        if any(ix == 0 for _nm, ix, _vc in binds):
            return None
        pick = next((nm for nm, _ix, vc in binds if vc), None) or (binds[0][0] if binds else None)
        if pick:
            self.binds = getattr(self, "binds", None) or {}
            self.binds.setdefault(self.cur_name, {})[pick] = 0
        return pick

    def _set_sequences(self, pairs):
        for nm, _a, _b, _ms in pairs:
            try:
                self.cur.remove_sequence(nm)
            except Exception:
                pass
        for nm, a, b, ms in pairs:
            self.cur.add_sequence(nm, a, b, ms, 0)

    def _hinge_track(self, axis, degrees, frames, hinge):
        KF = self.KF
        rot = KF.Track(KF.CH_QUAT)
        pos = KF.Track(KF.CH_VEC3)
        for i in range(frames + 1):
            q = KF.quat_axis_angle(axis, degrees * i / float(frames))
            r = KF.quat_to_matrix3(q)
            hr = tuple(hinge[0] * r[0][k] + hinge[1] * r[1][k] + hinge[2] * r[2][k] for k in range(3))
            rot.set_key(i, q)
            pos.set_key(i, tuple(hinge[k] - hr[k] for k in range(3)))
        return pos, rot

    def _merge_sheet(self, section, pairs):
        doc = self.app.doc
        cur = self._cur_script() or ""
        lines = cur.replace("\r\n", "\n").split("\n")
        out, sec, seen = [], None, set()
        found = False
        for l in lines:
            s = l.strip()
            if s.startswith("[") and s.endswith("]"):
                if sec == section.upper():
                    for k, v in pairs:
                        if k.lower() not in seen:
                            out.append("%s = %s" % (k, v))
                sec = s[1:-1].strip().upper()
                found = found or sec == section.upper()
                out.append(l)
                continue
            if sec == section.upper() and "=" in s:
                k = s.split("=", 1)[0].strip()
                hit = next((v for kk, v in pairs if kk.lower() == k.lower()), None)
                if hit is not None:
                    out.append("%s = %s" % (k, hit))
                    seen.add(k.lower())
                    continue
            out.append(l)
        if sec == section.upper():
            for k, v in pairs:
                if k.lower() not in seen:
                    out.append("%s = %s" % (k, v))
        if not found:
            if out and out[-1].strip():
                out.append("")
            out.append("[%s]" % section)
            out += ["%s = %s" % (k, v) for k, v in pairs]
        doc.tpl_script_edits = dict(getattr(doc, "tpl_script_edits", None) or {})
        doc.tpl_script_edits[self.cur_name] = "\r\n".join(out).strip() + "\r\n"
        doc.dirty = True

    def _preset(self, kind):
        if not self.cur:
            messagebox.showinfo("Class setup", "Pick a template first.", parent=self.win)
            return
        cls = self._cur_class().lower()
        if kind == "fix_rest":
            return self._fix_rest(cls)
        (lo, hi) = self._local_bounds()
        size = [hi[k] - lo[k] for k in range(3)]
        rows = [("frames", "Frames", "int", 30, None), ("ms", "Duration (ms)", "float", 1500.0, None)]
        if kind == "door_swing":
            rows += [("deg", "Opens by (degrees)", "float", 90.0, None),
                     ("hinge", "Hinge on", "choice", "left edge", ("left edge", "right edge", "centre")),
                     ("axis", "Along the", "choice", "x", ("x", "z"))]
        elif kind in ("door_slide", "lift"):
            rows += [("dist", "Moves up by", "float", round(size[1] * (0.95 if kind == "door_slide" else 2.0), 3), None)]
        elif kind == "lever":
            rows += [("deg", "Tilts by (degrees)", "float", 45.0, None),
                     ("axis", "About", "choice", "x", ("x", "z"))]
        elif kind == "blade":
            rows = [("frames", "Frames per turn", "int", 48, None), ("ms", "Duration (ms)", "float", 1000.0, None),
                    ("axis", "Spins about", "choice", "x", ("x", "y", "z")),
                    ("d0", "Deadly from frame", "int", 2, None), ("d1", "Deadly to frame", "int", 14, None),
                    (None, "Deadly frames: shipped blades kill for about a quarter of the turn, and\n"
                           "neighbouring blades use shifted windows so they take turns.", "note", None, None)]
        want = {"door_swing": "door", "door_slide": "door", "lever": "button", "lift": "dynamic",
                "blade": "sob_blade"}[kind]
        if cls != want:
            rows.insert(0, (None, "This template's class is '%s'; the preset is meant for '%s'.\n"
                                  "Change the class with Actors > Convert selection to LPTA actor, or\n"
                                  "carry on to only set up the animation." % (cls or "none", want),
                            "note", None, None))
        r = self.app._form("Set up: %s" % kind.replace("_", " "), rows)
        if not r:
            return
        n = max(1, int(r["frames"]))
        ms = float(r["ms"])
        if not self.cur.keys:
            self.cur.key(0)
        self.key_ix = 0
        ak = self.cur.keys[0]
        KF = self.KF
        ak.pos = KF.hold((0.0, 0.0, 0.0), n, 0)
        ak.rot = KF.hold(KF.quat_identity(), n, 0, KF.CH_QUAT)
        if kind == "door_swing":
            along = 0 if r["axis"] == "x" else 2
            h = [(lo[k] + hi[k]) * 0.5 for k in range(3)]
            if r["hinge"] == "left edge":
                h[along] = lo[along]
            elif r["hinge"] == "right edge":
                h[along] = hi[along]
            h[1] = 0.0
            ak.pos, ak.rot = self._hinge_track((0.0, 1.0, 0.0), float(r["deg"]), n, h)
            self._set_sequences([("OPEN", 0.0, float(n), ms), ("CLOSE", float(n), 0.0, ms)])
        elif kind == "door_slide":
            ak.pos = KF.linear_move((0.0, float(r["dist"]), 0.0), frames=n, start=0)
            self._set_sequences([("OPEN", 0.0, float(n), ms), ("CLOSE", float(n), 0.0, ms)])
        elif kind == "lever":
            ax = (1.0, 0.0, 0.0) if r["axis"] == "x" else (0.0, 0.0, 1.0)
            ak.rot = KF.linear_rotate(ax, float(r["deg"]), frames=n, start=0)
            self._set_sequences([("PUSH", 0.0, float(n), ms), ("POP", float(n), 0.0, ms)])
        elif kind == "blade":
            ax = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}[r["axis"]]
            ak.rot = KF.linear_rotate(ax, 360.0, frames=n, start=0)
            self._set_sequences([("ROTATE", 0.0, float(n), ms)])
            sq = self.cur.sequences[-1]
            sq.events[0] = max(0, min(n, int(r["d0"])))
            sq.events[1] = max(0, min(n, int(r["d1"])))
            flag = {"x": [("isForwAxisX", "Yes")], "y": [("isForwAxisY", "Yes")], "z": []}[r["axis"]]
            if flag:
                self._merge_sheet("SOB_BLADE", flag)
            else:
                self._merge_sheet("SOB_BLADE", [("isForwAxisX", "No")])
        elif kind == "lift":
            ak.pos = KF.linear_move((0.0, float(r["dist"]), 0.0), frames=n, start=0)
            self._set_sequences([("UP", 0.0, float(n), ms), ("DOWN", float(n), 0.0, ms)])
            self._merge_sheet("DYNAMIC", [("isStartAnim", "No"), ("isCycleAnim", "No")])
        node = self._bind_first_node()
        self._touch()
        self._refresh_class()
        self.app.log("Class setup: %s on %s%s. Apply to level, then Play to check it."
                     % (kind.replace("_", " "), self.cur_name, (" (node %s bound to key 0)" % node) if node else ""))

    def _fix_rest(self, cls):
        seqs = {s.name.upper(): s for s in self.cur.sequences}
        pairs = {"door": ("OPEN", "CLOSE"), "button": ("PUSH", "POP")}.get(cls)
        if not pairs or pairs[0] not in seqs or pairs[1] not in seqs:
            messagebox.showinfo("Class setup", "Fix rest pose is for doors (OPEN / CLOSE) and levers "
                                               "(PUSH / POP) that already have both sequences.", parent=self.win)
            return
        a, b = seqs[pairs[0]], seqs[pairs[1]]
        b.start, b.end = a.end, a.start
        b.span = abs(b.end - b.start)
        if cls == "button":
            b.duration_ms = a.duration_ms
        self._touch()
        self._refresh_class()
        self.app.log("%s now runs %g -> %g, so the actor rests on frame %g like %s's start."
                     % (pairs[1], b.start, b.end, b.end, pairs[0]))

    def _play_seq(self):
        nm = self.play_seq_v.get()
        if not nm:
            return
        if self.edited:
            self._apply()
        try:
            self.app.preview_actor(self.cur_name, nm)
            self.app.play_preview(True)
            self.status.config(text="playing %s" % nm)
        except Exception as ex:
            self.status.config(text="preview unavailable: %s" % ex)

    def _stop_seq(self):
        try:
            self.app.play_preview(False)
        except Exception:
            pass
