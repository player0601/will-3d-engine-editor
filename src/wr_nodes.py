import re
import struct
import copy
import tkinter as tk
from tkinter import ttk, messagebox

import wr_lgedit_core as core
import wr_actorlib as AL
import wr_tplanim as TA
from wr_flagsui import NAME_MAX, unique_tagged
from wr_newtex import rename_refs

W = core.W
NODE, NAME, VERTS, FACES, ENDM = b"\xF0\x00", b"\xF4\x00", b"\xF1\x00", W.T_0601, W.T_01
MATRIX = b"\xF9\x00"
MESH_TAGS = (VERTS, FACES, b"\xF5\x00", b"\xF8\x00", b"\x07\x01")
WRAPPERS = ("root", "SecondObj", "ThirdObj")


def kid(n, tag):
    return next((k for k in n.kids if k.tag == tag), None)


def node_name(n):
    k = kid(n, NAME)
    return bytes(k.payload).split(b"\x00")[0].decode("latin1", "ignore") if k is not None else ""


def set_name(n, name):
    raw = name.encode("latin1", "ignore") + b"\x00"
    k = kid(n, NAME)
    if k is None:
        n.kids.insert(0, W.Chunk(NAME, raw))
    else:
        k.payload = raw


def count_in(n, tag):
    k = kid(n, tag)
    return struct.unpack_from("<I", k.payload)[0] if k is not None and len(k.payload) >= 4 else 0


def matrix_of(n):
    k = kid(n, MATRIX)
    if k is None or len(k.payload) < 64:
        return [1.0 if i % 5 == 0 else 0.0 for i in range(16)]
    return list(struct.unpack_from("<16f", k.payload))


class Node(object):
    __slots__ = ("chunk", "parent", "depth", "name", "nth", "verts", "faces", "locked", "kids")


def walk(tree, tpl):
    out, seen = [], {}

    def visit(chunk, parent, depth, chain):
        n = Node()
        n.chunk, n.parent, n.depth, n.name = chunk, parent, depth, node_name(chunk)
        n.nth = seen.get(n.name, 0)
        seen[n.name] = n.nth + 1
        n.verts, n.faces = count_in(chunk, VERTS), count_in(chunk, FACES)
        n.locked = depth == 0 or (chain and depth <= 3 and not n.verts and n.name in WRAPPERS + (tpl,))
        n.kids = []
        out.append(n)
        for k in chunk.kids:
            if k.tag == NODE:
                n.kids.append(visit(k, n, depth + 1, n.locked))
        return n

    for k in tree.kids:
        if k.tag == NODE:
            visit(k, None, 0, True)
    return out


def template_tree(doc, tpl):
    ch = (doc.tpl_overrides or {}).get(tpl)
    if ch is None:
        ch = next((c for c in doc.pending_tpl_chunks or () if core.chunk_template_name(c) == tpl), None)
    if ch is not None:
        tree = copy.deepcopy(ch)
    else:
        import wr_keyframe as KF
        src = getattr(doc, "_source_bytes", None) or b""
        at = next(((s, e) for n, _c, s, e in KF.template_blocks(src) if n == tpl), None)
        if at is None:
            return None
        tree = AL._to_chunk(AL._parse_chunk(src, at[0], at[1])[0])
    todo = core.actor_meshes_need_write(doc).get(tpl)
    if todo:
        tree = core.rebuild_template_meshes(None, tpl, todo, doc, W, AL, tree=tree) or tree
    return tree


def store_tree(doc, tpl, tree):
    TA.fix_node_ids(tree)
    for i, c in enumerate(doc.pending_tpl_chunks or ()):
        if core.chunk_template_name(c) == tpl:
            doc.pending_tpl_chunks = doc.pending_tpl_chunks[:i] + [tree] + doc.pending_tpl_chunks[i + 1:]
            break
    else:
        doc.tpl_overrides = dict(doc.tpl_overrides or {})
        doc.tpl_overrides[tpl] = tree
    for am in doc.actor_meshes or ():
        if am.actor == tpl:
            am.edited = am.lm_dirty = False
    doc.dirty = True
    core.refresh_actor_meshes(doc)


def find(tree, tpl, name, nth=0):
    return next((n for n in walk(tree, tpl) if n.name == name and n.nth == nth), None)


def drop(n):
    ks = n.parent.chunk.kids
    i = next((i for i, k in enumerate(ks) if k is n.chunk), None)
    if i is None:
        return
    end = i + 2 if i + 1 < len(ks) and ks[i + 1].tag == ENDM else i + 1
    del ks[i:end]


def under(n):
    out = [n]
    for k in n.kids:
        out += under(k)
    return out


def hang(parent, chunk):
    parent.kids += [chunk, W.Chunk(ENDM)]


def remove_nodes(doc, tpl, which, keep_children=False):
    tree = template_tree(doc, tpl)
    if tree is None:
        return []
    gone = []
    for name, nth in sorted(set(which), key=lambda x: -x[1]):
        n = find(tree, tpl, name, nth)
        if n is None or n.locked:
            continue
        if keep_children and n.kids:
            n.chunk.kids = [k for k in n.chunk.kids if k.tag not in MESH_TAGS]
            fc = kid(n.chunk, b"\xFC\x00")
            if fc is not None:
                fc.payload = struct.pack("<I", TA.NODE_FC_GROUP)
            gone.append(name)
        else:
            gone += [x.name for x in under(n)]
            drop(n)
    if gone:
        left = {n.name for n in walk(tree, tpl)}
        for g in set(gone) - left:
            doc.node_script_edits.pop((tpl, g), None)
        store_tree(doc, tpl, tree)
    return gone


def named_by(doc, names):
    pat = re.compile(r'(?m)^[ \t]*\w+[ \t]*=[ \t]*"?(?:%s)"?[ \t\r]*$' % "|".join(re.escape(n) for n in names))
    out = [e.name for e in list(doc.objects) + list(doc.nodes) + list(doc.snias) if pat.search(e.script or "")]
    texts = dict(doc.tpl_scripts or {})
    texts.update(doc.tpl_script_edits or {})
    return out + ["the model %s" % n for n, t in texts.items() if pat.search(t or "")]


def parent_frame(doc, tpl, tree):
    import numpy as np
    nodes = walk(tree, tpl)
    home = [n for n in nodes if n.locked][-1]
    for n in home.kids:
        am = next((a for a in doc.actor_meshes or () if a.actor == tpl and a.node == n.name and a.world_mat
                   and not a.external), None) if n.verts and not n.nth else None
        if am is not None:
            return home, np.linalg.inv(np.array(matrix_of(n.chunk)).reshape(4, 4)) @ np.array(
                am.world_mat, float).reshape(4, 4)
    m, n = np.eye(4), home
    while n is not None:
        m = m @ np.array(matrix_of(n.chunk)).reshape(4, 4)
        n = n.parent
    s = next((s for s in doc.snias if (s.tpl or s.name) == tpl), None)
    if s is not None:
        m = m @ np.array(s.matrix16(), float).reshape(4, 4)
    return home, m


def to_local(frame, pts):
    import numpy as np
    p = np.array(pts, float).reshape(-1, 3)
    return (np.hstack([p, np.ones((len(p), 1))]) @ np.linalg.inv(frame))[:, :3]


def add_object(doc, tpl, obj, name=None):
    tree = template_tree(doc, tpl)
    home, frame = parent_frame(doc, tpl, tree)
    name = unique_tagged(name or obj.name, {n.name for n in walk(tree, tpl)})
    part = core.lpta_part(obj, name, (0.0, 0.0, 0.0))
    part.verts = [tuple(float(c) for c in v) for v in to_local(frame, part.verts)]
    hang(home.chunk, TA.mesh_node(part, 0))
    store_tree(doc, tpl, tree)
    return name


class NodesMixin(object):

    def _ask_part_delete(self, parts, actor):
        return messagebox.askyesnocancel(
            "Delete part or actor",
            "Delete only %s?\n\nYes: only %s, the rest of '%s' stays.\nNo: the whole actor '%s'." % (
                "this part (%s)" % parts[0] if len(parts) == 1 else "these %d parts" % len(parts),
                "this part" if len(parts) == 1 else "these parts", actor, actor))

    def part_delete_offer(self, ents):
        if not ents or not all(isinstance(e, core.EdActorMesh) and not e.external for e in ents):
            return False
        models = {e.actor for e in ents}
        if len(models) != 1:
            return False
        tpl = next(iter(models))
        mine = {e.node for e in ents}
        if not {a.node for a in self.doc.actor_meshes if a.actor == tpl} - mine:
            return False
        got = self._ask_part_delete([e.shown_node for e in ents], self.doc.tpl_shown(tpl))
        if got is None:
            return True
        if got:
            self.parts_remove(tpl, [(n, 0) for n in mine])
        return got

    def parts_remove(self, tpl, which, keep_children=False):
        self.push_undo("delete actor part")
        gone = remove_nodes(self.doc, tpl, which, keep_children)
        if not gone:
            self._undo.pop()
            self.log("Nothing deleted: that part holds the whole actor together.")
            return gone
        self.parts_changed()
        self.log("Deleted from %s: %s." % (self.doc.tpl_shown(tpl), ", ".join(gone)))
        who = named_by(self.doc, set(gone))
        if who:
            self.log("  still named by: %s. Those script lines point at nothing now." % ", ".join(who[:6]))
        return gone

    def parts_changed(self, pick=None):
        self.selection, self.selected = None, []
        self.vp.invalidate_display_lists()
        self.refresh_tree()
        self.set_selection([pick] if pick is not None else [])
        w = getattr(self, "_nodes_win", None)
        if w is not None and w.winfo_exists():
            w.fill()

    def part_mesh(self, tpl, name):
        return next((a for a in self.doc.actor_meshes or () if a.actor == tpl and name in (a.node, a.new_node)
                     and not a.external), None)

    def actor_parts_dialog(self, tpl=None):
        if tpl is None:
            e = self.selection
            if isinstance(e, core.EdActorMesh) and not e.external:
                tpl = e.actor
            elif isinstance(e, core.EdSnia):
                tpl = e.tpl or e.name
        w = getattr(self, "_nodes_win", None)
        if w is not None and w.winfo_exists():
            w.lift()
            w.choose(tpl)
            return w
        self._nodes_win = NodesWindow(self, tpl)
        return self._nodes_win


class NodesWindow(tk.Toplevel):

    def __init__(self, app, tpl=None):
        import wr_lgedit as L
        super().__init__(app.root)
        self.app, self.tpl, self.map = app, None, {}
        self.title("Actor parts")
        self.transient(app.root)
        T = L.THEME
        f = ttk.Frame(self)
        f.pack(fill="both", expand=True, padx=8, pady=8)
        top = ttk.Frame(f)
        top.pack(fill="x")
        ttk.Label(top, text="Actor").pack(side="left")
        self.which = ttk.Combobox(top, state="readonly", width=44)
        self.which.pack(side="left", padx=6, fill="x", expand=True)
        self.which.bind("<<ComboboxSelected>>", lambda _e: self.choose(self.names[self.which.current()]))
        mid = ttk.Frame(f)
        mid.pack(fill="both", expand=True, pady=6)
        self.tree = ttk.Treeview(mid, columns=("what",), height=14, selectmode="extended")
        self.tree.heading("#0", text="Part", anchor="w")
        self.tree.heading("what", text="What it is", anchor="w")
        self.tree.column("#0", width=300)
        self.tree.column("what", width=190)
        bar = ttk.Scrollbar(mid, command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        bar.pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self.picked())
        self.tree.bind("<Delete>", lambda _e: self.delete())
        g = ttk.Frame(f)
        g.pack(fill="x")
        ttk.Label(g, text="Name").grid(row=0, column=0, sticky="w")
        self.name = tk.StringVar()
        e = ttk.Entry(g, textvariable=self.name)
        e.grid(row=0, column=1, columnspan=3, sticky="we", padx=4)
        g.columnconfigure((1, 2, 3), weight=1)
        ttk.Label(g, text="Place in the actor").grid(row=1, column=0, sticky="w")
        self.at = [tk.StringVar() for _ in range(3)]
        for i, v in enumerate(self.at):
            x = ttk.Entry(g, textvariable=v, width=10)
            x.grid(row=1, column=1 + i, sticky="we", padx=4, pady=2)
            x.bind("<Return>", lambda _e: self.apply())
        e.bind("<Return>", lambda _e: self.apply())
        ttk.Button(g, text="Apply", command=self.apply).grid(row=0, column=4, rowspan=2, sticky="ns")
        row = ttk.Frame(f)
        row.pack(fill="x", pady=(6, 0))
        for text, cmd in (("Delete part", self.delete), ("Duplicate", self.duplicate),
                          ("Copy out as object", self.copy_out), ("Add selected object as a part", self.add_selected)):
            ttk.Button(row, text=text, command=cmd).pack(side="left", padx=(0, 4))
        ttk.Button(row, text="Close", command=self.destroy).pack(side="right")
        self.info = ttk.Label(f, text="", font=T["font_small"], foreground=T["fg_dim"], justify="left", wraplength=520)
        self.info.pack(anchor="w", pady=(6, 0))
        self.bind("<Escape>", lambda _e: self.destroy())
        self.choose(tpl)

    def models(self):
        import wr_keyframe as KF
        doc = self.app.doc
        got = [n for n, _c, _s, _e in KF.template_blocks(getattr(doc, "_source_bytes", None) or b"")]
        got += list(doc.tpl_overrides or {}) + [core.chunk_template_name(c) for c in doc.pending_tpl_chunks or ()]
        dead = core.dropped_templates(doc)
        return sorted({n for n in got if n and n not in dead}, key=lambda n: doc.tpl_shown(n).lower())

    def choose(self, tpl):
        self.names = self.models()
        if tpl not in self.names:
            tpl = self.tpl if self.tpl in self.names else self.names[0] if self.names else None
        self.tpl = tpl
        self.fill()

    def fill(self):
        doc = self.app.doc
        self.names = self.models()
        self.which.configure(values=[doc.tpl_shown(n) for n in self.names])
        self.tree.delete(*self.tree.get_children())
        self.map = {}
        if self.tpl not in self.names:
            self.which.set("")
            self.info.configure(text="This level has no actors of its own.")
            return
        self.which.current(self.names.index(self.tpl))
        shown = {a.node: a.shown_node for a in doc.actor_meshes or () if a.actor == self.tpl}
        ids = {}
        for n in walk(template_tree(doc, self.tpl), self.tpl):
            what = ("%d faces" % n.faces if n.faces else "%d points" % n.verts if n.verts
                    else "holds the actor" if n.locked else "empty")
            iid = self.tree.insert(ids.get(id(n.parent), "") if n.parent else "", "end", open=True,
                                   text=shown.get(n.name, n.name), values=(what,))
            ids[id(n)] = iid
            self.map[iid] = (n.name, n.nth, n.locked, matrix_of(n.chunk)[12:15], len(n.kids), n.faces)
        self.info.configure(text="Every placed copy of the actor shares these parts. Click a part to select it in the "
                                 "3D view. To reshape one: Copy out as object, edit it, then add it back as a part.")
        self.name.set("")
        for v in self.at:
            v.set("")

    def chosen(self):
        return [self.map[i] for i in self.tree.selection() if i in self.map]

    def one(self):
        c = [x for x in self.chosen() if not x[2]]
        if len(c) == 1:
            return c[0]
        self.info.configure(text="Pick one part first." if not c else "Pick only one part.")

    def picked(self):
        c = self.chosen()
        if len(c) == 1:
            self.name.set(self.tree.item(self.tree.selection()[0], "text"))
            for v, x in zip(self.at, c[0][3]):
                v.set("%g" % round(x, 4))
        got = [a for a in (self.app.part_mesh(self.tpl, x[0]) for x in c) if a is not None]
        if got:
            self.app.set_selection(got)

    def delete(self):
        c = [x for x in self.chosen() if not x[2]]
        if not c:
            return self.info.configure(text="Pick a part to delete. The ones that hold the actor have to stay.")
        keep = False
        if any(x[4] for x in c):
            got = messagebox.askyesnocancel("Delete part", "Other parts hang under it. Delete those too?\n\n"
                                            "No: only its own shape goes, they stay.", parent=self)
            if got is None:
                return
            keep = not got
        self.app.parts_remove(self.tpl, [(x[0], x[1]) for x in c], keep)

    def apply(self):
        c = self.one()
        if c is None:
            return
        app, doc = self.app, self.app.doc
        new = self.name.get().strip()
        try:
            pos = [float(v.get().replace(",", ".")) for v in self.at]
        except ValueError:
            return messagebox.showerror("Actor parts", "The place must be three numbers.", parent=self)
        if not new or len(new) > NAME_MAX:
            return messagebox.showerror("Actor parts", "A part name needs 1 to %d letters." % NAME_MAX, parent=self)
        am = app.part_mesh(self.tpl, c[0])
        old = am.shown_node if am is not None else c[0]
        moved = any(abs(a - b) > 1e-4 for a, b in zip(pos, c[3]))
        if new == old and not moved:
            return
        if new != old and any(n.name == new for n in walk(template_tree(doc, self.tpl), self.tpl)):
            return messagebox.showerror("Actor parts", "This actor already has a part '%s'." % new, parent=self)
        app.push_undo("edit actor part")
        if new != old and am is not None:
            app.flags_rename(am, new)
        if moved or (new != old and am is None):
            tree = template_tree(doc, self.tpl)
            n = find(tree, self.tpl, c[0], c[1])
            if new != old and am is None:
                set_name(n.chunk, new)
                rename_refs(doc, old, new)
            if moved:
                m = matrix_of(n.chunk)
                m[12:15] = pos
                k = kid(n.chunk, MATRIX)
                if k is not None:
                    k.payload = struct.pack("<16f", *m)
            store_tree(doc, self.tpl, tree)
        doc.dirty = True
        app.parts_changed(app.part_mesh(self.tpl, c[0]))
        app.log("Part %s of %s: %s." % (new, doc.tpl_shown(self.tpl), "moved" if moved else "renamed from %s" % old))

    def duplicate(self):
        c = self.one()
        if c is None:
            return
        app, doc = self.app, self.app.doc
        app.push_undo("duplicate actor part")
        tree = template_tree(doc, self.tpl)
        n = find(tree, self.tpl, c[0], c[1])
        dup = copy.deepcopy(n.chunk)
        taken = {x.name for x in walk(tree, self.tpl)}
        top = None
        todo = [dup]
        while todo:
            k = todo.pop(0)
            new = unique_tagged(node_name(k), taken)
            edit = doc.node_script_edits.get((self.tpl, node_name(k)))
            if edit is not None:
                doc.node_script_edits[(self.tpl, new)] = edit
            taken.add(new)
            set_name(k, new)
            top = top or new
            todo += [g for g in k.kids if g.tag == NODE]
        hang(n.parent.chunk, dup)
        store_tree(doc, self.tpl, tree)
        app.parts_changed(app.part_mesh(self.tpl, top))
        app.log("New part %s in %s." % (top, doc.tpl_shown(self.tpl)))

    def copy_out(self):
        c = self.one()
        am = self.app.part_mesh(self.tpl, c[0]) if c else None
        if am is None or not am.faces:
            return self.info.configure(text="Only a part with faces can become an object.")
        self.app.push_undo("copy part out")
        o = core.actor_part_object(self.app.doc, am)
        self.app.doc.mark_geometry_dirty()
        self.app.vp.invalidate_display_lists()
        self.app.refresh_tree()
        self.app.set_selection([o])
        self.app.log("Copied %s out as the object %s." % (am.shown_node, o.name))

    def add_selected(self):
        app = self.app
        objs = [e for e in app.selected_entities() if isinstance(e, core.EdObject) and not e.is_domain and e.faces]
        if not objs or self.tpl is None:
            return self.info.configure(text="Select one or more mesh objects in the level first, then press this again.")
        app.push_undo("add actor part")
        made = [add_object(app.doc, self.tpl, o) for o in objs]
        app.doc.objects[:] = [o for o in app.doc.objects if not any(o is x for x in objs)]
        app.doc.mark_geometry_dirty()
        app.parts_changed(app.part_mesh(self.tpl, made[0]))
        app.log("Added to %s: %s." % (app.doc.tpl_shown(self.tpl), ", ".join(made)))
