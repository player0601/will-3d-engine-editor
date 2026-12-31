import tkinter as tk
from tkinter import ttk

import wr_lgedit_core as core

KINDS = ("Everything", "Objects", "Domains", "SNIA", "Lights", "LPTA actors", "Textures")


def words_of(doc, e):
    if isinstance(e, core.EdObject):
        ids = {e.global_tex_id if e.global_tex_id is not None else e.tex_id}
        ids.update(t for t in e.face_tex_ids or () if t is not None)
        kind = "domain" if e.is_domain else "mesh object " + " ".join(doc.tex_name(t) for t in ids)
        return (e.name, kind, e.script or "")
    if isinstance(e, core.EdSnia):
        return (e.name, "snia %s %s" % (e.tpl or "", e.cls or ""),
                "%s\n%s" % (e.script or "", doc.tpl_script_edits.get(e.tpl, doc.tpl_scripts.get(e.tpl, ""))))
    if isinstance(e, core.EdLight):
        return (e.name, "light %s" % e.ltype, "")
    if isinstance(e, core.EdNode):
        return (e.name, "group domain spawner", e.script or "")
    return (e.shown_node, "actor lpta %s %s %s" % (doc.tpl_shown(e.actor), e.inst_name, " ".join(
        doc.tex_name(t) for t in set(e.face_tex_ids or ()) if t is not None)), e.node_script or "")


def kind_of(e):
    if isinstance(e, core.EdObject):
        return "Domains" if e.is_domain else "Objects"
    if isinstance(e, core.EdNode):
        return "Domains"
    return "SNIA" if isinstance(e, core.EdSnia) else "Lights" if isinstance(e, core.EdLight) else "LPTA actors"


class SearchMixin(object):

    def build_search(self, box):
        from wr_lgedit import THEME
        bar = ttk.Frame(box)
        bar.pack(side="top", fill="x", pady=(0, 3))
        bar.columnconfigure(1, weight=1)
        ttk.Label(bar, text="Find", font=THEME["font_small"]).grid(row=0, column=0, padx=(0, 5))
        self.find_var = tk.StringVar()
        self.find_kind = tk.StringVar(value=KINDS[0])
        self.find_entry = ttk.Entry(bar, textvariable=self.find_var, font=THEME["font_small"])
        self.find_entry.grid(row=0, column=1, sticky="we")
        ttk.Button(bar, text="\u2715", width=2, command=self.find_clear).grid(row=0, column=2, padx=(2, 4))
        cb = ttk.Combobox(bar, textvariable=self.find_kind, values=KINDS, state="readonly", width=11,
                          font=THEME["font_small"])
        cb.grid(row=0, column=3)
        self.find_info = ttk.Frame(box)
        self.find_label = ttk.Label(self.find_info, text="", font=THEME["font_small"], foreground=THEME["fg_dim"])
        self.find_label.pack(side="left")
        ttk.Button(self.find_info, text="Select all found", command=self.find_select_all).pack(side="right")
        self._find_after = bar
        self._find_job = None
        self.find_var.trace_add("write", lambda *_a: self.find_soon())
        cb.bind("<<ComboboxSelected>>", lambda _e: self.refresh_tree())
        self.find_entry.bind("<Return>", lambda _e: self.find_step(1))
        self.find_entry.bind("<Shift-Return>", lambda _e: self.find_step(-1))
        self.find_entry.bind("<Down>", lambda _e: self.find_step(1))
        self.find_entry.bind("<Up>", lambda _e: self.find_step(-1))
        self.find_entry.bind("<Escape>", lambda _e: (self.find_clear(), self.vp.focus_set(), "break")[2])

    def find_soon(self):
        if self._find_job is not None:
            self.root.after_cancel(self._find_job)
        self._find_job = self.root.after(180, self.find_now)

    def find_now(self):
        if self._find_job is not None:
            self.root.after_cancel(self._find_job)
            self._find_job = None
        self.refresh_tree()

    def find_focus(self):
        self.side_tabs.select(0)
        self.find_entry.focus_set()
        self.find_entry.selection_range(0, "end")

    def find_clear(self):
        self.find_kind.set(KINDS[0])
        self.find_var.set("")
        self.find_now()
        self.find_show_selected()

    def find_show_selected(self):
        if self.selection is not None:
            self.tree_show()

    def find_filter(self):
        if getattr(self, "find_var", None) is None:
            return
        words = self.find_var.get().lower().split()
        kind = self.find_kind.get()
        self._find_hits = []
        if not words and kind == KINDS[0]:
            self.find_info.pack_forget()
            return
        t, doc, shown = self.tree, self.doc, 0
        memo, hits, weak = {}, [], set()

        def fits(e):
            if id(e) not in memo:
                ok = kind in (KINDS[0], kind_of(e))
                name, more, script = (x.lower() for x in words_of(doc, e)) if ok else ("", "", "")
                plain = name + " " + more
                memo[id(e)] = ok and all(w in plain or w in script for w in words)
                if memo[id(e)] and not all(w in plain for w in words):
                    weak.add(id(e))
            return memo[id(e)]

        def found(iid, e):
            if not any(x is e for x in (hits[-1:] or ())):
                hits.append(e)
            if id(e) in weak:
                t.item(iid, text=t.item(iid, "text") + "   (in its script)")

        for top in t.get_children():
            title = t.item(top, "text")
            total, n = title[title.rfind("(") + 1:].rstrip(")"), 0
            for iid in t.get_children(top):
                e = self._tree_map.get(iid)
                parts = t.get_children(iid)
                if e is None:
                    ok = title.startswith("Textures") and kind in (KINDS[0], "Textures") or \
                        title.startswith("LPTA") and kind in (KINDS[0], "LPTA actors") or \
                        title.startswith("Lightmaps") and kind == KINDS[0]
                    ok = ok and all(w in t.item(iid, "text").lower() for w in words)
                elif parts:
                    keep = [p for p in parts if fits(self._tree_map[p])]
                    ok = bool(keep)
                    for p in parts:
                        if p in keep:
                            if p is keep[0] or len(keep) < len(parts):
                                found(p, self._tree_map[p])
                        else:
                            t.delete(p)
                            self._tree_map.pop(p, None)
                    t.item(iid, open=len(keep) < len(parts))
                else:
                    ok = fits(e)
                    if ok:
                        found(iid, e)
                if ok:
                    n += 1
                else:
                    t.delete(iid)
                    self._tree_map.pop(iid, None)
            if n:
                shown += n
                t.item(top, text="%s(%d of %s)" % (title[:title.rfind("(")], n, total), open=True)
            else:
                t.delete(top)
        self._find_hits = hits
        self.find_label.configure(text="%d found%s" % (shown, "   Enter: next" if hits else ""))
        self.find_info.pack(side="top", fill="x", pady=(0, 3), after=self._find_after)

    def find_step(self, way):
        if self._find_job is not None:
            self.find_now()
        hits = getattr(self, "_find_hits", None) or []
        if not hits:
            return "break"
        at = next((i for i, x in enumerate(hits) if x is self.selection), None)
        e = hits[(0 if way > 0 else -1) if at is None else (at + way) % len(hits)]
        self.select_entity(e)
        self.vp.frame_selection()
        self.find_entry.focus_set()
        return "break"

    def find_select_all(self):
        hits = [e for e in getattr(self, "_find_hits", None) or []]
        if hits:
            self.set_selection(hits)
            self.log("Selected %d item(s) from the search." % len(hits))
