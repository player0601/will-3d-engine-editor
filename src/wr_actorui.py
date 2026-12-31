import re
import tkinter as tk
from tkinter import ttk, messagebox

import wr_lgedit_core as core
from wr_flagsui import NAME_MAX
from wr_newtex import rename_refs

ACTOR_MAX = 63


def rename_everywhere(doc, old, new):
    n = rename_refs(doc, old, new)
    if not old or old == new:
        return n
    pat = re.compile(r'(?m)^([ \t]*\w+[ \t]*=[ \t]*"?)' + re.escape(old) + r'("?[ \t\r]*)$')

    def swap(text):
        return pat.subn(lambda m: m.group(1) + new + m.group(2), text or "")

    live = dict(doc.tpl_scripts or {})
    live.update(doc.tpl_script_edits or {})
    for tn, text in live.items():
        t, k = swap(text)
        if k:
            doc.tpl_script_edits[tn] = t
            n += k
    for am in doc.actor_meshes or []:
        if am.external:
            continue
        key = (am.actor, am.node)
        t, k = swap(doc.node_script_edits.get(key, am.node_script))
        if k:
            doc.node_script_edits[key] = t
            am.node_script = t
            n += k
    return n


class ActorEditMixin(object):

    def actor_snias(self, am):
        mine = [s for s in self.doc.snias if s.name == am.inst_name and (s.tpl or s.name) == am.actor]
        rest = [s for s in self.doc.snias if (s.tpl or s.name) == am.actor and s not in mine]
        return mine + rest

    def actor_rename(self, s, new):
        old = s.name
        if new == old:
            return 0
        if len(new) > ACTOR_MAX:
            raise ValueError("The game reads only %d letters of an actor's name." % ACTOR_MAX)
        others = [x for x in self.doc.snias if x is not s and x.name == old]
        s.name = new
        for m in self.doc.actor_meshes or []:
            if m.inst_name == old and m.actor == (s.tpl or old) and not others:
                m.inst_name = new
        return 0 if others else rename_everywhere(self.doc, old, new)

    def model_names(self):
        names = {self.doc.tpl_shown(m.actor) for m in self.doc.actor_meshes or [] if not m.external}
        names |= {self.doc.tpl_shown(n) for n in (self.doc.tpl_scripts or {})}
        return names

    def model_rename(self, src, new):
        if new == self.doc.tpl_shown(src):
            return False
        if not new:
            raise ValueError("The model name cannot be empty.")
        if len(new) > ACTOR_MAX:
            raise ValueError("The game reads only %d letters of a model's name." % ACTOR_MAX)
        if new in self.model_names():
            raise ValueError("There is already a model called '%s' in this level." % new)
        self.doc.tpl_renames[src] = new
        if new == src:
            self.doc.tpl_renames.pop(src, None)
        return True

    def actor_apply(self, am, s, vals):
        doc = self.doc
        name = vals["name"].strip()
        model = vals["model"].strip()
        part = vals["part"].strip()
        if s is not None and not name:
            raise ValueError("The name cannot be empty.")
        if not part:
            raise ValueError("The part name cannot be empty.")
        if len(part) > NAME_MAX:
            raise ValueError("The game reads only %d letters of a part's name." % NAME_MAX)
        if s is not None and name != s.name and any(x is not s and x.name == name for x in doc.snias):
            raise ValueError("Something else is already called '%s'." % name)
        nums = None
        if s is not None:
            try:
                nums = [float(str(vals[k]).replace(",", ".")) for k in ("x", "y", "z", "yaw", "scale")]
            except ValueError:
                raise ValueError("Position, facing and scale must be numbers.")
            if nums[4] <= 0:
                raise ValueError("Scale must be more than 0.")
        shown = doc.tpl_shown(am.actor)
        if s is not None and name != s.name and model == shown == s.name \
                and len(self.actor_snias(am)) == 1 and name not in self.model_names():
            model = name
        self.push_undo("edit actor")
        said = []
        if model != shown:
            self.model_rename(am.actor, model)
            said.append("model is now '%s'" % model)
        if s is not None:
            if name != s.name:
                n = self.actor_rename(s, name)
                said.append("renamed to '%s'%s" % (name, ", %d script line(s) that named it follow" % n if n else ""))
            if vals["cls"].strip() != (s.cls or ""):
                s.cls = vals["cls"].strip()
                said.append("class %s" % (s.cls or "from the model"))
            if any(abs(a - b) > 1e-6 for a, b in zip(nums[:3], vals["pos0"])):
                s.pos = tuple(n if abs(n - p) > 1e-6 else q for n, p, q in zip(nums, vals["pos0"], s.pos))
                said.append("moved")
            if abs(nums[3] - vals["yaw0"]) > 1e-3:
                s.set_yaw(nums[3] % 360.0)
                said.append("turned")
            if abs(nums[4] - vals["scale0"]) > 1e-6:
                s.scale = nums[4]
                said.append("scaled")
            core.reposition_actor_meshes(doc, s)
        if part != am.shown_node and self.flags_rename(am, part):
            said.append("part is now '%s'" % part)
        doc.dirty = True
        self.refresh_tree()
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        self.build_inspector()
        self.log("Actor %s: %s." % (name if s is not None else model, ", ".join(said) or "nothing changed"))
        return said

    def actor_place(self, am):
        self.push_undo("place actor")
        c = self.vp.cam.focus
        s = self.doc.add_snia(self.doc.unique_snia_name(self.doc.tpl_shown(am.actor)), c[0], c[1], c[2], tpl=am.actor)
        self.refresh_tree()
        self.vp.request_redraw()
        self.build_inspector()
        return s

    def actor_pane(self, f, am, r):
        import wr_lgedit as L
        THEME = L.THEME
        dim = dict(font=THEME["font_small"], foreground=THEME["fg_dim"], wraplength=270, justify="left")
        if am.external:
            ttk.Label(f, text="Part of a .tpl file: %s" % am.shown_node, font=THEME["font_head"]).grid(
                row=r, column=0, columnspan=2, sticky="w")
            ttk.Label(f, text="Its name, class and place are on the actor itself.", **dim).grid(
                row=r + 1, column=0, columnspan=2, sticky="w")
            r += 2
            s = next((x for x in self.doc.snias if x.name == am.inst_name), None)
            if s is not None:
                ttk.Button(f, text="Edit the actor '%s'" % s.name,
                           command=lambda: self.set_selection([s])).grid(
                               row=r, column=0, columnspan=2, sticky="we", pady=4)
                r += 1
            return r
        snias = self.actor_snias(am)
        pick = getattr(self, "_actor_pick", None)
        s = pick if any(pick is x for x in snias) else snias[0] if snias else None
        v = {}
        ttk.Label(f, text="ACTOR", font=THEME["font_head"]).grid(row=r, column=0, columnspan=2, sticky="w")
        r += 1
        if len(snias) > 1:
            ttk.Label(f, text="Placed %d times" % len(snias)).grid(row=r, column=0, sticky="w")
            cb = ttk.Combobox(f, state="readonly", values=["%d  %s" % (i + 1, x.name) for i, x in enumerate(snias)])
            cb.current(next(i for i, x in enumerate(snias) if x is s))
            cb.grid(row=r, column=1, sticky="we")

            def choose(_e=None):
                self._actor_pick = snias[cb.current()]
                self.build_inspector()
            cb.bind("<<ComboboxSelected>>", choose)
            r += 1
        if s is not None:
            v["name"] = self._row(f, "Name", s.name, r)
            r += 1
            self._ac_hint = ttk.Label(f, text="", **dim)
            names, notes = L._snia_cls_vocab()
            v["cls"] = self._row(f, "Class", s.cls, r, choices=names, describe=notes)
            r += 1
            self._ac_hint.grid(row=r, column=0, columnspan=2, sticky="w")
            r += 1
        v["model"] = self._row(f, "Model name", self.doc.tpl_shown(am.actor), r)
        r += 1
        if s is not None:
            for key, label, val in (("x", "Position X", s.pos[0]), ("y", "Position Y", s.pos[1]),
                                    ("z", "Position Z", s.pos[2]), ("yaw", "Facing (degrees)", s.yaw),
                                    ("scale", "Scale", s.scale)):
                v[key] = self._row(f, label, round(val, 3), r)
                r += 1
        else:
            ttk.Label(f, text="This model is in the level but nothing places it, so it does not show up in the game.",
                      **dim).grid(row=r, column=0, columnspan=2, sticky="w")
            ttk.Button(f, text="Place it here", command=lambda: self.actor_place(am)).grid(
                row=r + 1, column=0, columnspan=2, sticky="we", pady=2)
            r += 2
        ttk.Label(f, text="PART", font=THEME["font_head"]).grid(row=r, column=0, columnspan=2, sticky="w", pady=(6, 0))
        r += 1
        v["part"] = self._row(f, "Part name", am.shown_node, r)
        r += 1
        base = {} if s is None else dict(
            pos0=tuple(round(x, 3) for x in s.pos), yaw0=round(s.yaw, 3), scale0=round(s.scale, 3))

        def apply():
            vals = {k: x.get() for k, x in v.items()}
            vals.update(base)
            vals.setdefault("name", "")
            try:
                self.actor_apply(am, s, vals)
            except ValueError as ex:
                messagebox.showerror("Actor", str(ex))
        self._register_apply(apply)
        self._actor_vars = v
        ttk.Button(f, text="Apply changes", command=lambda: self._current_apply()).grid(
            row=r, column=0, columnspan=2, sticky="we", pady=(4, 2))
        r += 1
        ttk.Button(f, text="Part flags…  (glass, glow, no collision, player wall)",
                   command=self.flags_dialog).grid(row=r, column=0, columnspan=2, sticky="we")
        r += 1
        bar = ttk.Frame(f)
        bar.grid(row=r, column=0, columnspan=2, sticky="we", pady=(2, 0))
        r += 1
        ttk.Button(bar, text="Delete this part", command=lambda: self.parts_remove(am.actor, [(am.node, 0)])).pack(
            side="left", expand=True, fill="x")
        ttk.Button(bar, text="All parts\u2026", command=lambda: self.actor_parts_dialog(am.actor)).pack(
            side="left", expand=True, fill="x", padx=(4, 0))
        if s is not None:
            bar = ttk.Frame(f)
            bar.grid(row=r, column=0, columnspan=2, sticky="we", pady=(2, 4))
            r += 1
            ttk.Button(bar, text="Its script and more…", command=lambda: self.set_selection([s])).pack(
                side="left", expand=True, fill="x")

            def drop():
                self.set_selection([s])
                self.delete_selected()
                self.refresh_actor_preview(frame=False)
            ttk.Button(bar, text="Delete actor", command=drop).pack(side="left", padx=(4, 0))
        return self._collision_tag_pane(f, am.shown_node, r)
