import struct
import tkinter as tk
from tkinter import ttk, messagebox

F0, F4, FC, FD, BA, F1, E01 = (b"\xF0\x00", b"\xF4\x00", b"\xFC\x00", b"\xFD\x00", b"\xBA\x01", b"\xF1\x00", b"\x01\x00")


class EdNode(object):
    __slots__ = ("name", "script", "fc", "raw_off", "src", "kids", "pos", "parent_name")

    def __init__(self, name, script="", fc=0x39, raw_off=0, kids=(), parent_name=None):
        self.name, self.script, self.fc, self.raw_off = name, script, fc, raw_off
        self.kids = tuple(kids)
        self.src = (name, script)
        self.pos = (0.0, 0.0, 0.0)
        self.parent_name = parent_name

    @property
    def is_domain(self):
        return "&dom" in (self.name or "").lower()

    @property
    def is_wave(self):
        return "&eio_aiw" in (self.name or "")


def sheet_text(node):
    fd = next((k for k in node["kids"] if k["tag"] == FD), None)
    ba = next((k for k in fd["kids"] if k["tag"] == BA), None) if fd else None
    if ba is None:
        return ""
    return ba["payload"].split(b"\0", 1)[0].decode("latin1", "ignore")


def read_nodes(data, doc):
    import wr_lgedit_core as core
    doc.nodes = []
    s, e = core._find_toplevel(data, F0)
    if s is None:
        return
    tree, _ = core._parse_f0_tree(data, s, e)
    if tree is None:
        return

    def under(n):
        out = []
        for k in n["kids"]:
            if k["tag"] == F0:
                out.append(k["off"])
                out += under(k)
        return out

    def visit(n, parent):
        name = core._f0_node_name(n) or ""
        if parent is not None and not core._node_is_mesh(n):
            text = core._clean_script(sheet_text(n))
            if text or "&" in name:
                fc = core._node_kid(n, FC)
                fc = struct.unpack_from("<I", fc["payload"])[0] if fc and len(fc["payload"]) >= 4 else 0
                doc.nodes.append(EdNode(name, text, fc, n["off"], under(n)))
        for k in n["kids"]:
            if k["tag"] == F0:
                visit(k, n)

    visit(tree, None)
    place_nodes(doc)


def areas(doc, node):
    kids = set(node.kids)
    return [o for o in doc.objects if (o.raw_off and o.raw_off in kids)
            or (o.parent_name and o.parent_name == node.name)]


def bounds(doc, node):
    vs = [v for o in areas(doc, node) for v in o.verts or ()]
    for n in doc.nodes if node.is_wave else ():
        if n.parent_name == node.name:
            vs += [v for o in areas(doc, n) for v in o.verts or ()]
    if not vs:
        return None
    return tuple(min(v[i] for v in vs) for i in range(3)), tuple(max(v[i] for v in vs) for i in range(3))


def place_nodes(doc):
    for n in getattr(doc, "nodes", None) or ():
        b = bounds(doc, n)
        if b:
            n.pos = tuple((b[0][i] + b[1][i]) * 0.5 for i in range(3))


def owner_of(doc, o):
    got = [n for n in doc.nodes if o.parent_name and n.name == o.parent_name
           or o.raw_off and o.raw_off in n.kids]
    return min(got, key=lambda n: len(n.kids)) if got else None


def changed(doc):
    have = {n.raw_off for n in doc.nodes if n.raw_off}
    out = [n.name for n in doc.nodes if not n.raw_off or n.src != (n.name, n.script)]
    return out + ["(deleted group)" for off in getattr(doc, "node_offs", ()) if off not in have]


def unique(doc, name):
    import wr_lgedit_core as core
    return core.unique_name(name, set(doc.object_names()) | {n.name for n in doc.nodes})


def group_chunk(n, nid):
    import wr_lgedit_core as core
    W = core.W
    c = W.Chunk(W.T_F0)
    c.add(W.Chunk(W.T_F4, n.name.encode("ascii", "ignore") + b"\0"))
    c.add(W.Chunk(W.T_F6, W._u16(nid)))
    c.add(W.Chunk(W.T_F7, W._u32(0)))
    c.add(W.Chunk(W.T_FC, W._u32(n.fc)))
    c.add(W.Chunk(W.T_F9, W.matrix16()))
    c.add(W.Chunk(W.T_FA, W.FFFF))
    c.add(W.Chunk(W.T_FB, W.FFFF))
    if core._clean_script(n.script):
        c.add(W.Chunk(FD, kids=[W.property_sheet(core._clean_script(n.script))]))
    return c


def bare(chunk):
    keep, skip = [], False
    for k in chunk.kids:
        if k.tag == F0:
            skip = True
            continue
        if skip and k.tag == E01:
            skip = False
            continue
        skip = False
        keep.append(k)
    chunk.kids = keep
    return chunk


class SceneNodesMixin(object):

    def _inspect_node(self, n):
        from wr_lgedit import THEME, SCRIPT_TEMPLATES, _template_choices
        import wr_lgedit_core as core
        doc = self.doc
        f = ttk.Frame(self.inspector)
        f.pack(fill="both", expand=True)
        f.columnconfigure(1, weight=1)
        r = 0
        nm = self._row(f, "Name", n.name, r); r += 1
        mine = areas(doc, n)
        inner = [x for x in doc.nodes if x.parent_name == n.name or x is not n and x.raw_off and x.raw_off in n.kids]
        text = ("A wave: the enemy spawners inside it take turns at random. A spawner with a higher ratio comes "
                "more often." if n.is_wave else
                "A group: it has the script but no shape of its own. The shapes inside it are its area, and an "
                "enemy spawner puts its enemies there.")
        ttk.Label(f, text=text, font=THEME["font_small"], foreground=THEME["fg_dim"], wraplength=250,
                  justify="left").grid(row=r, column=0, columnspan=2, sticky="w"); r += 1
        kids = [x.name for x in inner] + [o.name for o in mine]
        ttk.Label(f, text="Inside it: %s" % (", ".join(kids[:12]) + (" and %d more" % (len(kids) - 12) if len(kids) > 12 else "")
                                             if kids else "nothing"),
                  font=THEME["font_small"], wraplength=250, justify="left").grid(
            row=r, column=0, columnspan=2, sticky="w", pady=(2, 4)); r += 1
        b = ttk.Frame(f)
        b.grid(row=r, column=0, columnspan=2, sticky="we"); r += 1
        ttk.Button(b, text="Select its shapes (to move them)", command=lambda: self.node_select_areas(n)).pack(
            side="left", expand=True, fill="x")
        if mine and not n.is_wave:
            ttk.Button(b, text="Add a shape", command=lambda: self.add_sub_area(n.name, mine[0])).pack(side="left")
        ttk.Button(f, text="Connect (what it starts)\u2026", command=self.connect_dialog).grid(
            row=r, column=0, columnspan=2, sticky="we", pady=(2, 0)); r += 1
        ttk.Label(f, text="Script").grid(row=r, column=0, columnspan=2, sticky="w", pady=(6, 0)); r += 1
        tmpl = ttk.Combobox(f, values=_template_choices(), width=28)
        tmpl.grid(row=r, column=0, columnspan=2, sticky="we"); r += 1
        box = tk.Text(f, height=14, bg=THEME["bg_field"], fg=THEME["fg_text"], insertbackground=THEME["fg_text"],
                      font=THEME["font_small"], wrap="none")
        box.grid(row=r, column=0, columnspan=2, sticky="we"); r += 1
        box.insert("1.0", n.script)
        self.register_script_widget(box, n, lambda: n.script)

        def insert():
            t = SCRIPT_TEMPLATES.get(tmpl.get())
            if t is None:
                return
            if box.get("1.0", "end").strip() and not messagebox.askyesno(
                    "Replace script?", "Replace the current script with the '%s' template?" % tmpl.get()):
                return
            box.delete("1.0", "end")
            box.insert("1.0", t)

        def apply():
            new = nm.get().strip() or n.name
            self.push_undo("edit group")
            if new != n.name:
                from wr_newtex import rename_refs
                old, n.name = n.name, new
                k = rename_refs(doc, old, new)
                for x in list(doc.objects) + list(doc.nodes):
                    if x.parent_name == old:
                        x.parent_name = new
                if k:
                    self.log("  %d script line(s) that named it follow" % k)
            n.script = box.get("1.0", "end").strip()
            for w in core.validate_script(n.script):
                self.log("  script: " + w)
            doc.dirty = True
            self.refresh_tree()
            self.vp.request_redraw()
            self.log("Updated group '%s'." % n.name)

        row = ttk.Frame(f)
        row.grid(row=r, column=0, columnspan=2, sticky="we"); r += 1
        ttk.Button(row, text="Insert template", command=insert).pack(side="left", expand=True, fill="x")
        ttk.Button(row, text="Reference", command=lambda: self.scripting_reference()).pack(side="left")
        ttk.Button(row, text="Copy +1", command=lambda: (self._script_copy_next or (lambda: None))()).pack(side="left")
        self._register_apply(apply)
        ttk.Button(f, text="Apply changes", command=lambda: self._current_apply()).grid(
            row=r, column=0, columnspan=2, sticky="we", pady=4); r += 1
        ttk.Button(f, text="Delete it and its shapes", command=self.delete_selected).grid(
            row=r, column=0, columnspan=2, sticky="we"); r += 1

    def node_select_areas(self, n):
        got = list(areas(self.doc, n))
        for x in self.doc.nodes:
            if x.parent_name == n.name or x is not n and x.raw_off and x.raw_off in n.kids:
                got += [o for o in areas(self.doc, x) if not any(o is g for g in got)]
        if got:
            self.set_selection(got)
        else:
            self.log("%s has no shapes." % n.name)

    def _node_owner_pane(self, f, o, r):
        n = owner_of(self.doc, o)
        if n is not None:
            ttk.Button(f, text="Script and settings are on %s: open it" % n.name,
                       command=lambda: self.select_entity(n)).grid(row=r, column=0, columnspan=2, sticky="we", pady=(0, 4))
            r += 1
        return r

    def with_node_parts(self, ents):
        out = list(ents)
        todo = [e for e in ents if isinstance(e, EdNode)]
        while todo:
            n = todo.pop()
            for x in areas(self.doc, n) + [m for m in self.doc.nodes if m.parent_name == n.name
                                           or m is not n and m.raw_off and m.raw_off in n.kids]:
                if not any(x is y for y in out):
                    out.append(x)
                    if isinstance(x, EdNode):
                        todo.append(x)
        return out
