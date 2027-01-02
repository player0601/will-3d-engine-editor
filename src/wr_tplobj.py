import os
import re
from tkinter import messagebox

import wr_lgedit_core as core

AS_IS = "as it stands now"
PARTS = ("one object per part", "one object")
ROOM = 0.8


def meshes_at(doc, s, frame=None):
    old, core.HOLD_POSE[0] = core.HOLD_POSE[0], frame
    try:
        got = core.external_tpl_meshes(doc, s)
    finally:
        core.HOLD_POSE[0] = old
    return [m for m in got if m.verts and m.faces and m.role != "fx_carrier" and "&dom" not in (m.node or "").lower()]


def tags_of(node):
    return [t for t in re.findall(r"&[A-Za-z]+(?:_\d+_?)?", node or "") if not re.match(r"&(mm)?lod|&bbv?$|&bbv?_|&h$", t, re.I)]


def title(base, node, tags, alone):
    part = re.sub(r"&\w*", "", node or "").strip(" _")
    stem = base if alone or not part else "%s_%s" % (base, part)
    tail = "".join(tags)
    return stem[:max(8, 60 - len(tail))] + tail


def heavy(o):
    return (len(o.faces) * 3 > core.ENGINE_LIMITS["object_draw_verts"] * ROOM
            and core._object_draw_verts(o) > core.ENGINE_LIMITS["object_draw_verts"] * ROOM
            or len(core._face_runs_mtl(o)) > core.MAX_TEXTURE_RUNS)


def halves(o):
    runs = {}
    for i in range(len(o.faces)):
        runs.setdefault(core._face_mtl(o, i), []).append(i)
    if len(runs) > core.MAX_TEXTURE_RUNS:
        keys = list(runs)
        return [i for k in keys[:len(keys) // 2] for i in runs[k]]
    lo, hi = o.bbox()
    ax = max(range(3), key=lambda k: hi[k] - lo[k])
    order = sorted(range(len(o.faces)), key=lambda i: sum(o.verts[v][ax] for v in o.faces[i][:3]))
    return sorted(order[:len(order) // 2])


def lighten(doc, o):
    todo, out = [o], []
    while todo:
        a = todo.pop()
        if len(a.faces) < 2 or not heavy(a):
            out.append(a)
            continue
        b = core.split_faces(doc, a, halves(a))
        if b is None:
            out.append(a)
            continue
        todo += [a, b]
    for a in out:
        core._compact_object_pools(a)
    return out


def convert(doc, s, frame=None, single=False, solid=True, keep=False):
    found = meshes_at(doc, s, frame)
    if not found:
        return [], []
    before, had = len(doc.objects), {t.lower() for t in doc.textures}
    made, sets = [], {}
    for m in found:
        tags = tags_of(m.node)
        if not solid and "&nc" not in "".join(tags).lower():
            tags.append("&nc")
        o = core.actor_part_object(doc, m)
        o.name = doc.unique_object_name("~part")
        o.faces = [tuple(f) for f in o.faces]
        good = [i for i, f in enumerate(o.faces) if len(set(f[:3])) == 3 and max(f[:3]) < len(o.verts)]
        if len(good) != len(o.faces):
            core.reorder_faces(o, good)
        if not o.faces:
            doc.objects.remove(o)
            continue
        core.tidy_face_runs(o)
        sets.setdefault(tuple(tags) if single else (len(sets),) + tuple(tags), []).append((o, m.node, tags))
    alone = len(sets) == 1
    for group in sets.values():
        o, node, tags = group[0]
        if len(group) > 1:
            joined, _lm = core.join_objects(doc, [g[0] for g in group], name=o.name)
            o = joined or o
        bits = lighten(doc, o)
        for b in bits:
            b.name = "~done"
            b.name = doc.unique_object_name(title(s.name or s.tpl, "" if single else node, tags, alone or single))
            b.edited = True
            b.origin = None
            made.append(b)
    if not keep:
        core.remove_actors(doc, [s])
    doc.mark_geometry_dirty()
    return made, [t for t in doc.textures if t.lower() not in had]


class ModelToObjectsMixin(object):

    def models_selected(self):
        out = []
        for e in self.selected_entities():
            if isinstance(e, core.EdActorMesh):
                e = next((s for s in self.doc.snias if s.name == e.inst_name), None)
            if isinstance(e, core.EdSnia) and not any(e is x for x in out):
                out.append(e)
        return out

    def outside_model(self, s):
        own = [m for m in self.doc.actor_meshes or [] if not m.external and m.actor in (s.name, s.tpl)]
        return not own and bool(self.tpl_path_of(s))

    def model_to_objects(self, vals=None, snias=None):
        import wr_tplfile as T
        snias = snias or [s for s in self.models_selected() if self.outside_model(s)]
        if not snias:
            return None
        seqs = T.brief(self.tpl_path_of(snias[0])).sequences() if len({s.tpl for s in snias}) == 1 else []
        if vals is None:
            vals = self._form("Turn a model into objects", [
                (None, "The model becomes normal objects you can edit, texture and bake.\n"
                       "They no longer move or act, and the .tpl file is not changed.", "note", None, None),
                ("pose", "Pose", "choice", AS_IS, [AS_IS] + [q.name for q in seqs]),
                ("far", "How far into it (0-100)", "float", 0.0, None),
                ("how", "Make", "choice", PARTS[0], PARTS),
                ("solid", "The player bumps into it", "bool", True, None),
                ("keep", "Keep the model too", "bool", False, None)])
        if not vals:
            return None
        q = next((q for q in seqs if q.name == vals["pose"]), None)
        frame = None if q is None else q.start + (q.end - q.start) * min(100.0, max(0.0, float(vals["far"]))) / 100.0
        self.push_undo("model to objects")
        named = {n.lower() for e in list(self.doc.snias) + list(self.doc.objects) + list(self.doc.nodes)
                 for _k, n, _l in core.script_references(getattr(e, "script", "") or "")}
        made, tex = [], []
        for s in snias:
            a, b = convert(self.doc, s, frame, vals["how"] == PARTS[1], bool(vals["solid"]), bool(vals["keep"]))
            made += a
            tex += b
            if not a:
                self.log("%s has no shape to turn into objects." % s.name)
                continue
            self.log("%s is now %d object(s): %s%s" % (s.name, len(a), ", ".join(o.name for o in a[:6]),
                                                      "\u2026" if len(a) > 6 else ""))
            if not vals["keep"] and (s.name or "").lower() in named:
                self.log("  ! scripts still name %s. Those lines point at nothing now." % s.name)
        if not made:
            return []
        self.refresh_actor_preview(frame=False, quiet=True)
        self.set_selection(made)
        if tex:
            self.log("  added to the level's textures: %s" % ", ".join(tex))
        used = {self.doc.tex_name(t) for o in made for t in list(o.face_tex_ids or []) + [o.global_tex_id] if t is not None}
        lost = sorted(t for t in used if t and t != "?" and not self.has_texture(t))
        if lost:
            messagebox.showinfo("Turn a model into objects", "These textures were not found, so those parts may be white:\n\n%s"
                                % "\n".join(lost[:15]))
        if not core.no_lightmap_pages(self.doc):
            self.log("  this level has a lightmap: bake it again, so the new objects get light too")
        return made