import json
import os
import re
import tkinter as tk
from tkinter import ttk, messagebox

import wr_extrafiles as XF
import wr_lgedit_core as core
import wr_meshedit as ME
from wr_unstretch import fit_sides
import wr_primitives as PR
import wr_csg as CSG


def prim_load(doc, path):
    doc.prim_params = {}
    sc = XF.read_path(path, "prims")
    if sc:
        try:
            doc.prim_params = json.load(open(sc, encoding="utf-8")) or {}
        except Exception:
            doc.prim_params = {}


def prim_save(doc, path):
    pp = getattr(doc, "prim_params", None) or {}
    live = set(o.name for o in doc.objects)
    pp = {k: v for k, v in pp.items() if k in live}
    if not pp:
        XF.clear(path, "prims")
        return
    sc = XF.write_path(path, "prims")
    if not sc:
        return
    with open(sc, "w", encoding="utf-8") as fh:
        json.dump(pp, fh, indent=1)


def _bottom_centre(verts):
    lo = [min(v[k] for v in verts) for k in range(3)]
    hi = [max(v[k] for v in verts) for k in range(3)]
    return ((lo[0] + hi[0]) * 0.5, lo[1], (lo[2] + hi[2]) * 0.5)


class Tools2Mixin(object):

    def _sel_meshes(self):
        out = []
        for e in list(self.selected or []) or ([self.selection] if self.selection else []):
            if isinstance(e, core.EdObject) and not e.is_domain and e not in out:
                out.append(e)
        return out

    def prim_remember(self, o, kind, vals):
        pp = getattr(self.doc, "prim_params", None)
        if pp is None:
            pp = self.doc.prim_params = {}
        pp[o.name] = {"kind": kind, "vals": {k: v for k, v in vals.items() if k != "name"}}

    def _prim_uvs(self, o, vals):
        size = vals.get("texsize")
        size = 4.0 if size is None else float(size)
        ME.project_box(o, None, scale_=1.0 / max(0.01, size if size > 0 else 4.0))
        if size <= 0:
            fit_sides(o)

    def edit_primitive(self):
        objs = self._sel_meshes()
        o = objs[-1] if objs else None
        pp = getattr(self.doc, "prim_params", None) or {}
        if o is None or o.name not in pp:
            self.log("Edit primitive: select a mesh made with + Mesh (its settings are kept per name).")
            return
        rec = pp[o.name]
        kind = rec["kind"]
        _fn, params = PR.KINDS[kind]
        old = rec["vals"]
        rows = [(None, "Rebuilds %s in place with new settings. Its texture stays;\n"
                       "its UVs are re-made. Texture size 0 puts the whole\n"
                       "picture on every side." % o.name, "note", None, None)]
        for key, label, dflt in params:
            rows.append((key, label, "int" if isinstance(dflt, int) else "float", old.get(key, dflt), None))
        rows.append(("texsize", "Texture size (units)", "float", float(old.get("texsize", 4.0)), None))
        vals = self._form("Edit %s" % kind, rows)
        if not vals:
            return
        v, f = PR.build(kind, **vals)
        if not v or not f:
            return
        self.push_undo("edit primitive")
        bc_old = _bottom_centre(o.verts) if o.verts else (0.0, 0.0, 0.0)
        bc_new = _bottom_centre(v)
        d = tuple(bc_old[k] - bc_new[k] for k in range(3))
        o.verts = [(x + d[0], y + d[1], z + d[2]) for x, y, z in v]
        o.faces = list(f)
        o.uv_points = [(0.0, 0.0)]
        o.face_uvs = []
        o.face_tex_ids = []
        o.face_tex2 = []
        o.lm_face_uvs = []
        o.lm_uv_points = []
        o.global_tex_id = None
        self._prim_uvs(o, vals)
        o.edited = True
        self.prim_remember(o, kind, vals)
        o.own_axes = None
        self.grid_new_object(o, rec.get("turn", 0.0))
        self.doc.mark_geometry_dirty()
        self._after_geometry_change("Rebuilt %s (%d faces)." % (o.name, len(o.faces)), select=[o])

    def stretch_dialog(self):
        import wr_xform as X
        tg = X.collect(self)
        if not tg:
            self.log("Stretch: select objects (or faces in edit mode) first.")
            return
        X.prepared(tg)
        pts = []
        for it in tg.items:
            if it["kind"] == "verts":
                vs = it["base"] if it["ids"] is None else [it["base"][i] for i in it["ids"]]
                pts.extend(vs)
            else:
                pts.append(it["pos"])
        import wr_ownaxes as OA
        own = tg.frame()
        lo, hi = OA.extent(pts, own)
        size = [hi[k] - lo[k] for k in range(3)]
        vals = self._form("Stretch / resize", [
            (None, "Current size  X %.3f   Y %.3f   Z %.3f" % tuple(size), "note", None, None),
            ("mode", "Give", "choice", "new size", ("new size", "factor")),
            ("x", "X", "float", round(size[0], 4), None),
            ("y", "Y", "float", round(size[1], 4), None),
            ("z", "Z", "float", round(size[2], 4), None),
            ("pivot", "Keep in place", "choice", "bottom centre", ("centre", "bottom centre", "min corner")),
        ])
        if not vals:
            return
        f = []
        for k, key in enumerate("xyz"):
            v = float(vals[key])
            if vals["mode"] == "factor":
                f.append(v)
            else:
                f.append(v / size[k] if size[k] > 1e-9 else 1.0)
        if vals["pivot"] == "centre":
            piv = tuple((lo[k] + hi[k]) * 0.5 for k in range(3))
        elif vals["pivot"] == "min corner":
            piv = tuple(lo)
        else:
            piv = ((lo[0] + hi[0]) * 0.5, lo[1], (lo[2] + hi[2]) * 0.5)
        if own:
            piv = tuple(sum(piv[k] * own[k][i] for k in range(3)) for i in range(3))
        X.begin(self, tg, "stretch")
        for it in tg.items:
            e = it["obj"]
            if it["kind"] == "verts":
                ids = range(len(it["base"])) if it["ids"] is None else it["ids"]
                out = list(e.verts)
                for i in ids:
                    p = it["base"][i]
                    out[i] = OA.point(p, piv, f, own)
                e.verts = out
                e.edited = True
            else:
                p = it["pos"]
                e.pos = tuple(piv[k] + (p[k] - piv[k]) * f[k] for k in range(3))
        self.doc.mark_geometry_dirty()
        self._after_geometry_change("Stretched by %.3f %.3f %.3f." % tuple(f))

    def csg_dialog(self, op=None):
        objs = self._sel_meshes()
        if len(objs) < 2:
            messagebox.showinfo("CSG", "Select the object(s) to change first, then the cutter / tool LAST "
                                       "(Shift+click), so it is the active one.")
            return
        tool = objs[-1]
        targets = objs[:-1]
        vals = self._form("Boolean (CSG)", [
            (None, "Active (last selected) = the TOOL: %s\nChanged: %s\n\n"
                   "Subtract cuts the tool's shape out (doorways, windows),\n"
                   "Union merges, Intersect keeps only the overlap.\n"
                   "Works on closed meshes (boxes, primitives). Open walls made\n"
                   "of single planes give holes. Lightmap UVs of the result\n"
                   "are dropped: rebake afterwards." % (tool.name, ", ".join(t.name for t in targets)),
             "note", None, None),
            ("op", "Operation", "choice", op or "subtract", ("subtract", "union", "intersect")),
            ("keep", "Keep the tool object", "bool", False, None),
            ("retex", "Cut faces take the target's texture", "bool", True, None),
        ])
        if not vals:
            return
        fn = {"subtract": CSG.subtract, "union": CSG.union, "intersect": CSG.intersect}[vals["op"]]
        self.push_undo("csg " + vals["op"])
        tpolys = CSG.from_object(tool, "tool")
        done = []
        for t in targets:
            base = t.global_tex_id if t.global_tex_id is not None else t.tex_id
            res = fn(CSG.from_object(t, "target"), tpolys)
            if not res:
                self.log("CSG: %s became empty - left as it was." % t.name)
                continue
            scale = ME.uv_scale_estimate(t, range(len(t.faces)))
            verts, faces, uvs, tex, src = CSG.to_mesh(res)
            t.verts = verts
            t.faces = faces
            t.uv_points = [tuple(u) for u in uvs]
            t.face_uvs = [tuple(f_[3:6]) for f_ in faces]
            t.face_tex_ids = [tx if tx is not None else base for tx in tex]
            t.face_tex2 = []
            t.lm_face_uvs = []
            t.lm_uv_points = []
            t.global_tex_id = None
            if vals["retex"]:
                cut = [i for i, s in enumerate(src) if s == "tool"]
                if cut:
                    t.face_tex_ids = [base if s == "tool" else tx for s, tx in zip(src, t.face_tex_ids)]
                    ME.project_box(t, cut, scale_=scale)
            try:
                ME.weld(t, None, 1e-4)
            except Exception:
                pass
            try:
                core.tidy_face_runs(t)
            except Exception:
                pass
            t.edited = True
            done.append(t)
        if done and not vals["keep"]:
            try:
                self.doc.objects.remove(tool)
            except ValueError:
                pass
        self.doc.mark_geometry_dirty()
        self._after_geometry_change("CSG %s: %s." % (vals["op"], ", ".join("%s %d faces" % (t.name, len(t.faces))
                                                                          for t in done)), select=done)

    def vert_align_dialog(self):
        vs = self.vert_selection()
        if vs is None or not vs.ids:
            self.log("Select some vertices first (vertex mode, Shift+V).")
            return
        vals = self._form("Align vertices", [
            ("axis", "Axis", "choice", "y", ("x", "y", "z")),
            ("to", "Line them up on", "choice", "average", ("average", "lowest", "highest", "value")),
            ("value", "Value (for 'value')", "float", 0.0, None),
        ])
        if not vals:
            return
        a = "xyz".index(vals["axis"])
        cur = [vs.obj.verts[i][a] for i in vs.ids]
        target = {"average": sum(cur) / len(cur), "lowest": min(cur), "highest": max(cur),
                  "value": float(vals["value"])}[vals["to"]]
        n = self._vert_op("align vertices", lambda o, i: ME.set_axis(o, i, a, target))
        self.log("Aligned %d vertices: %s = %.3f." % (n or 0, vals["axis"].upper(), target))

    def vert_snap_nearest_dialog(self):
        vs = self.vert_selection()
        if vs is None or not vs.ids:
            self.log("Select some vertices first (vertex mode, Shift+V).")
            return
        vals = self._form("Snap to nearest vertex", [
            (None, "Moves each selected vertex onto the closest vertex of\n"
                   "ANOTHER object (or this one's unselected ones) within\n"
                   "the radius - closes gaps between meshes.", "note", None, None),
            ("radius", "Search radius", "float", 1.0, None),
            ("self_too", "Also this object's other vertices", "bool", True, None),
        ])
        if not vals:
            return
        r = float(vals["radius"])
        cell = max(r, 1e-3)
        grid = {}

        def key(p):
            return (int(p[0] // cell), int(p[1] // cell), int(p[2] // cell))
        o0 = vs.obj
        for o in self.doc.objects:
            if o.is_domain or not o.verts:
                continue
            for i, p in enumerate(o.verts):
                if o is o0 and (not vals["self_too"] or i in vs.ids):
                    continue
                grid.setdefault(key(p), []).append(p)

        def snap(o, ids):
            out = list(o.verts)
            n = 0
            for i in ids:
                p = o.verts[i]
                k = key(p)
                best, bd = None, r * r
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        for dz in (-1, 0, 1):
                            for q in grid.get((k[0] + dx, k[1] + dy, k[2] + dz), ()):
                                d = sum((p[c] - q[c]) ** 2 for c in range(3))
                                if d <= bd:
                                    best, bd = q, d
                if best is not None:
                    out[i] = tuple(best)
                    n += 1
            o.verts = out
            o.edited = True
            return n
        n = self._vert_op("snap to vertex", snap)
        self.log("Snapped %d of %d vertices onto a neighbour within %g." % (n or 0, len(vs.ids), r))

    def link_tree(self):
        import wr_scriptassist as SA
        from wr_lgedit import THEME
        doc = self.doc
        ents = list(doc.snias or []) + [o for o in list(doc.objects) + list(doc.nodes) if (o.script or "").strip()]
        by_name = {}
        for e in list(doc.objects) + list(doc.nodes) + list(doc.snias or []):
            by_name.setdefault(e.name, e)
        links = []
        for e in ents:
            sec = None
            for i, kind, s, k, v in SA.parse(getattr(e, "script", "") or ""):
                if kind != "key" or not k:
                    continue
                kl = k.lower()
                if kl in SA.NAME_KEYS or kl.endswith("_objname"):
                    val = (v or "").strip().strip('"')
                    if val:
                        links.append((e, s or "", k, val))
        win = tk.Toplevel(self.root)
        win.title("Links - who targets whom")
        win.configure(bg=THEME["bg_panel"])
        win.geometry("640x520")
        top = ttk.Frame(win)
        top.pack(fill="x", padx=8, pady=6)
        ttk.Label(top, text="%d links in %d scripts. Double-click to select (and frame) it. "
                            "Red = the name does not exist." % (len(links), len(ents)),
                  font=THEME["font_small"]).pack(side="left")
        tv = ttk.Treeview(win, columns=("sec", "key"), show="tree headings")
        tv.heading("#0", text="entity  ->  target")
        tv.heading("sec", text="section")
        tv.heading("key", text="key")
        tv.column("#0", width=330)
        tv.column("sec", width=150)
        tv.column("key", width=110)
        tv.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        tv.tag_configure("bad", foreground="#ff7070")
        node = {}
        iid_ent = {}
        for e, s, k, val in links:
            if e.name not in node:
                node[e.name] = tv.insert("", "end", text=e.name, open=True)
                iid_ent[node[e.name]] = e
            ok = val in by_name or val.lower() in SA.SPECIAL_NAMES
            it = tv.insert(node[e.name], "end", text="->  " + val, values=(s, k), tags=() if ok else ("bad",))
            if val in by_name:
                iid_ent[it] = by_name[val]
        incoming = {}
        for e, s, k, val in links:
            incoming.setdefault(val, []).append(e.name)

        def pick(_e=None):
            sel = tv.selection()
            if not sel:
                return
            ent = iid_ent.get(sel[0])
            if ent is None:
                return
            try:
                self.select_entity(ent, additive=False)
            except Exception:
                self.selection = ent
                self.selected = [ent]
            try:
                self.vp.frame_selection()
            except Exception:
                pass
            ins = incoming.get(ent.name, [])
            self.log("%s is targeted by: %s" % (ent.name, ", ".join(sorted(set(ins))) or "nobody"))
        tv.bind("<Double-1>", pick)
        win.transient(self.root)


class NodeScriptMixin(object):

    def _actor_anchor(self, am):
        doc = self.doc
        inst = getattr(am, "inst_name", None)
        for s in doc.snias or ():
            if inst and s.name == inst:
                return s
        for s in doc.snias or ():
            if (s.tpl or s.name) == am.actor:
                return s
        return None

    def _node_script_pane(self, f, am, r):
        from wr_lgedit import THEME
        doc = self.doc
        ttk.Separator(f, orient="horizontal").grid(row=r, column=0, columnspan=2, sticky="we", pady=(8, 4))
        r += 1
        ttk.Label(f, text="This is ONE part (%s) of the actor %s.\n"
                          "G / R / Alt+S or the handles move just this part; Tab edits its faces.\n"
                          "Changes are written into the actor's template on save." % (am.node, am.actor),
                  font=THEME["font_small"], foreground=THEME["fg_dim"], justify="left").grid(
            row=r, column=0, columnspan=2, sticky="w")
        r += 1
        anchor = self._actor_anchor(am)

        def whole():
            if anchor is None:
                self.log("No anchor (SNIA) places %s in this level." % am.actor)
                return
            self.selection = anchor
            self.selected = [anchor]
            self.build_inspector()
            self.vp.request_redraw()
            self.log("Selected %s, the anchor that places the whole actor %s - move it to move everything."
                     % (anchor.name, am.actor))
        parts = [x for x in (doc.actor_meshes or ()) if x.actor == am.actor]
        bar0 = ttk.Frame(f)
        bar0.grid(row=r, column=0, columnspan=2, sticky="we")
        r += 1
        ttk.Button(bar0, text="Select the whole actor (its anchor)", command=whole).pack(side="left")

        def all_parts():
            self.selected = list(parts)
            self.selection = parts[-1] if parts else am
            self.build_inspector()
            self.vp.request_redraw()
            self.log("Selected all %d parts of %s." % (len(parts), am.actor))
        ttk.Button(bar0, text="Select all %d parts" % len(parts), command=all_parts).pack(side="left", padx=(4, 0))
        key = (am.actor, am.node)
        edits = getattr(doc, "node_script_edits", None)
        if edits is None:
            edits = doc.node_script_edits = {}
        cur = edits.get(key, getattr(am, "node_script", "") or "")
        ttk.Separator(f, orient="horizontal").grid(row=r, column=0, columnspan=2, sticky="we", pady=(10, 4))
        r += 1
        ttk.Label(f, text="Node script  (%s)" % am.node, font=THEME["font_head"]).grid(
            row=r, column=0, columnspan=2, sticky="w")
        r += 1
        others = [x for x in (doc.actor_meshes or []) if x.actor == am.actor and x is not am
                  and (edits.get((x.actor, x.node), getattr(x, "node_script", "") or "")).strip()]
        note = ("Only this node of '%s'. A lava / water actor keeps its fog,\n"
                "caustics or emitter settings here, apart from the template script."
                % am.actor)
        if others:
            note += "\nOther nodes with their own script: %s" % ", ".join(x.node for x in others[:6])
        ttk.Label(f, text=note, font=THEME["font_small"], foreground=THEME["fg_dim"], justify="left").grid(
            row=r, column=0, columnspan=2, sticky="w")
        r += 1
        txt = tk.Text(f, height=10, bg=THEME["bg_field"], fg=THEME["fg_text"],
                      insertbackground=THEME["fg_text"], font=THEME["font_small"], wrap="none")
        txt.grid(row=r, column=0, columnspan=2, sticky="we")
        r += 1
        txt.insert("1.0", cur)
        try:
            import wr_scriptassist as SA
            SA.attach(self, txt, am)
        except Exception:
            pass
        bar = ttk.Frame(f)
        bar.grid(row=r, column=0, columnspan=2, sticky="we")
        r += 1
        lbl = ttk.Label(bar, text="", foreground=THEME["warn"], font=THEME["font_small"])

        def apply():
            new = txt.get("1.0", "end").strip()
            for w in core.validate_script(new):
                self.log("  node script: " + w)
            self.push_undo("edit node script")
            doc.node_script_edits[key] = new
            am.node_script = new
            doc.dirty = True
            lbl.config(text="")
            self.log("Node script of %s / %s updated (%d chars) - written on save." % (am.actor, am.node, len(new)))

        def pick(x):
            self.selection = x
            self.selected = [x]
            self.build_inspector()
            self.vp.request_redraw()
        ttk.Button(bar, text="Apply node script", command=apply).pack(side="left")
        for x in others[:4]:
            ttk.Button(bar, text="-> %s" % x.node[:18], command=lambda x=x: pick(x)).pack(side="left", padx=(4, 0))
        lbl.pack(side="left", padx=6)
        txt.bind("<KeyRelease>", lambda _e: lbl.config(
            text="unapplied" if txt.get("1.0", "end").strip() != (cur or "").strip() else ""), add="+")
        return r


class PlaytestOptsMixin(object):

    def playtest_opts(self):
        o = self._load_cfg_value("playtest_opts", {}, want=dict) or {}
        o.setdefault("windowed", True)
        o.setdefault("weapons", "level start")
        o.setdefault("engine", "game")
        o.setdefault("dbg_look", True)
        return o

    def playtest_options_dialog(self):
        import wr_playtest as PT
        o = self.playtest_opts()
        rows = [
            (None, "Used by Playtest (F5). Nothing here changes the level.", "note", None, None),
            ("engine", "Play it in", "choice", PT.ENGINES[0 if o["engine"] == "game" else 1], PT.ENGINES),
            ("windowed", "In a window (not full screen)", "bool", bool(o.get("windowed", True)), None),
            ("god", "God mode (no damage)", "bool", bool(o.get("god")), None),
            ("at_camera", "Start where the editor camera is (F6 does it once)", "bool", bool(o.get("at_camera")), None),
            ("noai", "No enemies (in the rebuilt game they stand still)", "bool", bool(o.get("noai")), None),
            ("weapons", "Weapons", "choice", o.get("weapons", "level start"), ("level start", "all", "shovel only", "no weapons")),
            (None, "Shown in the game. F3 hides and shows it, F4 marks what you look at: the\n"
                   "editor lists the marks when the game is closed.\n"
                   "Keys of the game itself: ` flies through walls, Alt+1 stops the enemies or lets\n"
                   "them go on, Alt+3 god mode, Alt+4 heals, Alt+6 kills all enemies", "note", None, None),
        ]
        for k, lab in PT.DBG_PARTS[-1:] + PT.DBG_PARTS[:-1]:
            rows.append(("dbg_" + k, lab, "bool", bool(o.get("dbg_" + k)), None))
        rows += [
            (None, "Only in the test build:", "note", None, None),
            ("nofog", "No fog", "bool", bool(o.get("nofog")), None),
            ("nospots", "No spot lights / decals", "bool", bool(o.get("nospots")), None),
            ("noflash", "No screen flashes", "bool", bool(o.get("noflash")), None),
            ("nocomics", "Skip comic pages", "bool", bool(o.get("nocomics", True)), None),
        ]
        vals = self._form("Playtest options", rows)
        if not vals:
            return None
        vals["engine"] = "test" if vals["engine"] == PT.ENGINES[1] else "game"
        try:
            self._save_cfg_value("playtest_opts", vals)
        except Exception:
            pass
        on = [k for k, v in vals.items() if v is True]
        self.log("Playtest options saved: %s, weapons %s." % (", ".join(on) or "defaults", vals.get("weapons")))
        return vals

    def playtest_env_now(self):
        import wr_playtest as PT
        o = self.playtest_opts()
        cam = None
        try:
            ex = self.vp.cam.eye()
            fwd = self.vp.cam.basis()[0]
            cam = ((ex[0], ex[1] - 1.6, ex[2]), (fwd[0], fwd[2]))
        except Exception:
            cam = None
        return PT.playtest_env(o, cam), bool(o.get("windowed", True))
