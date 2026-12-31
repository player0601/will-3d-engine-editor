import copy
import math
import struct
import tkinter as tk
from tkinter import ttk, messagebox

import wr_lgedit_core as core
import wr_lightprobe as LP
import wr_nodes as ND

COLOR = b"\xF8\x00"
RINGS = (0.0, 0.5, 1.0, 1.6)


def meshes_of(doc, s):
    tpl = s.tpl or s.name
    return [m for m in doc.actor_meshes or () if not m.external and m.actor == tpl]


def feet(doc, s):
    own = [m for m in meshes_of(doc, s) if m.inst_name == s.name and m.verts]
    pts = [v for m in own for v in m.verts]
    if not pts:
        return tuple(s.pos)
    lo = [min(p[k] for p in pts) for k in range(3)]
    hi = [max(p[k] for p in pts) for k in range(3)]
    return ((lo[0] + hi[0]) * 0.5, lo[1], (lo[2] + hi[2]) * 0.5)


def floor_colour(probe, at):
    for r in RINGS:
        got = []
        for k in range(8 if r else 1):
            a = k * math.pi / 4
            c = probe.at(at[0] + math.cos(a) * r, at[1] + 0.25, at[2] + math.sin(a) * r)
            if c is not None:
                got.append(c)
        if got:
            c = max(got, key=sum)
            return LP.char_light(c, floor=0.0)
    return None


def set_colour(tree, tpl, rgb, skip=()):
    n = 0
    for nd in ND.walk(tree, tpl):
        if not nd.verts or nd.name in skip:
            continue
        ks = nd.chunk.kids
        old = ND.kid(nd.chunk, COLOR)
        alpha = old.payload[3] if old is not None and len(old.payload) >= 4 else 255
        raw = bytes([int(round(rgb[2] * 255)), int(round(rgb[1] * 255)), int(round(rgb[0] * 255)), alpha])
        if old is not None:
            old.payload = raw
        else:
            at = next(i for i, k in enumerate(ks) if k.tag == ND.VERTS) + 1
            ks.insert(at, core.W.Chunk(COLOR, raw))
        n += 1
    return n


def own_model(doc, s):
    tpl = s.tpl or s.name
    if (s.cls or "").lower().startswith("item"):
        return tpl
    if sum((x.tpl or x.name) == tpl for x in doc.snias) < 2:
        return tpl
    tree = ND.template_tree(doc, tpl)
    if tree is None:
        return tpl
    used = {doc.tpl_shown(n) for n in doc.tpl_scripts or {}} | {m.actor for m in doc.actor_meshes or ()}
    used |= {core.chunk_template_name(c) for c in doc.pending_tpl_chunks or ()} | set(doc.all_names()) | {tpl}
    new = core.unique_name(tpl, used)
    tree = copy.deepcopy(tree)
    for k in tree.kids:
        if k.tag == b"\xE5\x02" and bytes(k.payload[:4]) == b"LPTA":
            parts = bytes(k.payload[4:]).split(b"\x00")
            parts[0] = new.encode("latin-1", "ignore")
            k.payload = b"LPTA" + b"\x00".join(parts)
            break
    else:
        return tpl
    doc.pending_tpl_chunks = list(doc.pending_tpl_chunks or ()) + [tree]
    doc.tpl_scripts[new] = doc.tpl_script_edits.get(tpl, doc.tpl_scripts.get(tpl, ""))
    s.tpl = new
    s.edited = True
    core.refresh_actor_meshes(doc)
    return new


def light(doc, s, rgb, own=True):
    tpl = own_model(doc, s) if own else (s.tpl or s.name)
    skip = {m.node for m in doc.actor_meshes or () if m.actor == tpl and m.lm_tex_id is not None and m.lm_uv_points}
    tree = ND.template_tree(doc, tpl)
    if tree is None:
        return 0
    n = set_colour(tree, tpl, rgb, skip)
    if n:
        ND.store_tree(doc, tpl, tree)
    return n


class FloorLightMixin(object):

    def floor_light_actors(self):
        out = []
        for e in self.selected_entities():
            if isinstance(e, core.EdActorMesh):
                got = self.actor_snias(e)
                e = got[0] if got else None
            if isinstance(e, core.EdSnia) and not any(e is x for x in out):
                out.append(e)
        return out

    def floor_light_selected(self, on=True):
        doc = self.doc
        acts = self.floor_light_actors()
        if not acts:
            messagebox.showinfo("Floor light", "Select an LPTA actor first.")
            return 0
        jobs, away, dark = [], [], []
        probe = None
        if on:
            self.vp.clear_light_probe()
            probe = self.vp._light_probe()
            if probe is None:
                messagebox.showinfo("Floor light", "This level has no baked lightmap to read the floor's light from. "
                                                   "Bake it first.")
                return 0
        for s in acts:
            if not meshes_of(doc, s):
                away.append(s.name)
                continue
            rgb = floor_colour(probe, feet(doc, s)) if on else (1.0, 1.0, 1.0)
            if rgb is None:
                dark.append(s.name)
            else:
                jobs.append((s, rgb))
        done = []
        if jobs:
            self.push_undo("floor light" if on else "full brightness")
            for s, rgb in jobs:
                if light(doc, s, rgb):
                    done.append("%s (%d %d %d)" % ((s.name,) + tuple(int(round(c * 255)) for c in rgb)))
                else:
                    away.append(s.name)
            self.vp.invalidate_display_lists()
            self.refresh_tree()
            self.vp.request_redraw()
        if done:
            self.log(("Lit by the floor: " if on else "Full brightness: ") + ", ".join(done))
        told = []
        if dark:
            told.append("No baked floor was found under: " + ", ".join(dark))
        if away:
            told.append("These have no model of their own in the level, or already have their own lightmap: "
                        + ", ".join(away))
        if told:
            messagebox.showinfo("Floor light", "\n\n".join(told))
        return len(done)

    def _floor_light_pane(self, f, s, r):
        if s is None or not meshes_of(self.doc, s):
            return r
        bar = ttk.Frame(f)
        bar.grid(row=r, column=0, columnspan=2, sticky="we", pady=(6, 2))
        ttk.Button(bar, text="Light from the floor", command=self.floor_light_selected).pack(
            side="left", fill="x", expand=True)
        ttk.Button(bar, text="Full brightness", command=lambda: self.floor_light_selected(False)).pack(
            side="left", fill="x", expand=True, padx=(4, 0))
        return r + 1
