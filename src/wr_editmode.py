import math
from tkinter import messagebox

import wr_lgedit_core as core
import wr_meshedit as ME
from wr_unstretch import fit_sides
import wr_rotate as RO
import wr_ownaxes as OA
import wr_gridfit as GF
import wr_xform as X

EDIT_KEYS_HELP = (
    "EDIT MODE (Tab on a selected mesh) - for changing faces, not needed for prefabs\n"
    "  click face            select it        Shift/Ctrl+click  add / remove, on other objects too\n"
    "  Alt+click             connected piece  Ctrl+drag         box select\n"
    "  A / Alt+A             all / none       Ctrl+I            invert\n"
    "  L                     linked           Ctrl+= / Ctrl+-   grow / shrink\n"
    "  G / R / S             grab / rotate / scale   then X Y Z to lock an axis,\n"
    "                        Shift = fine, Ctrl = snap, click or Enter = OK,\n"
    "                        right click or Esc = cancel\n"
    "  E                     extrude (moves along the face normal)\n"
    "  I                     inset: cuts a smaller face into the middle\n"
    "  Shift+D               duplicate faces  X / Delete        delete faces\n"
    "  Alt+N                 flip normals     P                 separate to new object\n"
    "  Ctrl+J                merge the picked faces of several objects into one object\n"
    "  U                     re-project UVs on the selected faces\n"
    "  Ctrl+B                bevel around them  Ctrl+E           all mesh tools\n"
    "  K                     cut with a plane (bend, mirror, pipes, ... are in Ctrl+E)\n"
    "  W A S D fly with the right mouse button held while in edit mode\n"
    "DOMAINS: Tab edits the flat floor outline. G / R / S reshape it, E copies the\n"
    "  picked faces and moves them to extend the area, X deletes. Height = script.")


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


class EditModeMixin(object):

    _face_on = None
    _face_rest = ()

    @property
    def face_sel(self):
        return self._face_on

    @face_sel.setter
    def face_sel(self, got):
        self._face_on = got
        self._face_rest = [p for p in self._face_rest if p[0] is not got[0]] if got else []

    def face_parts(self):
        got = list(self._face_rest) + ([self._face_on] if self._face_on else [])
        return [(o, set(ids)) for o, ids in got if ids]

    def face_put(self, o, ids):
        rest = [p for p in self.face_parts() if p[0] is not o]
        on = self._face_on is None or self._face_on[0] is o
        if ids and not on:
            self._face_rest = [p for p in rest if p[0] is not self._face_on[0]] + [(o, set(ids))]
        elif ids:
            self._face_on, self._face_rest = (o, set(ids)), rest
        elif rest:
            self._face_on, self._face_rest = rest[-1], rest[:-1]
        else:
            self.face_sel = None

    def face_count(self):
        parts = self.face_parts()
        n = sum(len(ids) for _o, ids in parts)
        return "%d face(s) on %d objects" % (n, len(parts)) if len(parts) > 1 else "%d face(s)" % n

    def faces_mark(self):
        parts = self.face_parts()
        if len(parts) < 2:
            return None
        out = []
        for o, ids in parts:
            for pool in ("objects", "actor_meshes"):
                at = next((i for i, e in enumerate(getattr(self.doc, pool, None) or []) if e is o), None)
                if at is not None:
                    out.append((pool, at, o.name, len(o.verts), len(o.faces), ids))
        return out

    def faces_back(self, marks):
        out = []
        for pool, at, name, nv, nf, ids in marks or ():
            seq = getattr(self.doc, pool, None) or []
            o = seq[at] if at < len(seq) else None
            if o is not None and (o.name, len(o.verts), len(o.faces)) == (name, nv, nf):
                out.append((o, ids))
        if not out:
            return
        self._face_on, self._face_rest = out[-1], out[:-1]
        self.edit_keep(out[-1][0])
        self.build_inspector()
        self.vp.request_redraw()

    def em_all(self, fn, msg):
        parts = self.face_parts()
        on = self.em_object()
        if on is not None and not any(o is on for o, _i in parts):
            parts.append((on, set()))
        got = [(o, {i for i in fn(o, ids) if 0 <= i < len(o.faces)}) for o, ids in parts]
        got = [p for p in got if p[1]]
        self._face_on, self._face_rest = (got[-1], got[:-1]) if got else (None, [])
        self.vp.request_redraw()
        self.build_inspector()
        self.log("%s: %s selected" % (msg, self.face_count()))

    def face_copies(self):
        import copy
        from wr_vertmode import drop_unused
        out = []
        for o, ids in self.face_parts() if getattr(self, "face_mode", False) else ():
            if not isinstance(o, core.EdObject):
                continue
            if len(ids) < len(o.faces):
                o = copy.deepcopy(o)
                o.script = ""
                ME.delete_faces_generic(o, set(range(len(o.faces))) - ids)
                drop_unused(o)
            out.append(o)
        return out

    def em_object(self):
        fs = getattr(self, "face_sel", None)
        if fs and isinstance(fs[0], (core.EdObject, core.EdActorMesh)):
            return fs[0]
        sel = getattr(self, "selection", None)
        if isinstance(sel, core.EdObject):
            return sel
        if isinstance(sel, core.EdActorMesh) and sel.verts and sel.faces:
            return sel
        return None

    def em_ids(self):
        fs = getattr(self, "face_sel", None)
        o = self.em_object()
        if fs and fs[0] is o:
            return set(fs[1])
        return set()

    def edit_keep(self, o):
        if len(self.selected) > 1 and any(e is o for e in self.selected):
            self.selected = [e for e in self.selected if e is not o] + [o]
        else:
            self.selected = [o]
        self.selection = o

    def edit_outside(self, o):
        return len(self.selected) > 1 and not any(e is o for e in self.selected)

    def group_mark(self):
        if len(self.selected) < 2:
            return None
        out, want = [], {id(e) for e in self.selected}
        for pool in ("objects", "snias", "lights", "nodes", "actor_meshes"):
            for i, e in enumerate(getattr(self.doc, pool, None) or []):
                if id(e) in want:
                    out.append((pool, i, getattr(e, "name", "")))
        return out

    def group_back(self, marks):
        out = []
        for pool, i, name in marks or ():
            seq = getattr(self.doc, pool, None) or []
            if i < len(seq) and getattr(seq[i], "name", "") == name:
                out.append(seq[i])
        if len(out) != len(marks or ()) or not out:
            return
        on = self.selection
        self.selected = out
        if on is not None and any(e is on for e in out):
            self.edit_keep(on)
        else:
            self.selection = out[-1]
        self.build_inspector()
        self.vp.request_redraw()

    def em_set(self, o, ids, msg=None):
        ids = set(i for i in ids if 0 <= i < len(o.faces))
        self.face_sel = (o, ids) if ids else None
        self.edit_keep(o)
        self.vp.request_redraw()
        if getattr(self, "_em_panel_job", None) is None:
            def _rb():
                self._em_panel_job = None
                self.build_inspector()
            self._em_panel_job = self.vp.after_idle(_rb)
        if msg:
            self.log("%s: %s  (%d of %d faces selected)" % (o.name, msg, len(ids), len(o.faces)))

    def after_transform(self):
        self.vp.after_idle(self.build_inspector)

    def em_toggle(self):
        if getattr(self, "face_mode", False):
            self.paint_tex = None
            self._toggle_face_mode()
            return
        o = self.em_object()
        if o is None:
            o = next((e for e in reversed(self.selected_entities()) if isinstance(e, core.EdObject) and e.faces), None)
            if o is not None:
                self.edit_keep(o)
        if o is None:
            self.log("Edit mode: select a mesh object first, then press Tab.")
            return
        self._toggle_face_mode()
        self.log(EDIT_KEYS_HELP)
        if len(self.selected) > 1:
            self.log("Edit mode on %d objects. Shift+click or Ctrl+drag picks faces on any of them; every tool then "
                     "changes the picked faces only. Tab goes back." % len(self.selected))

    def em_key(self, tok):
        vp = self.vp
        if getattr(vp, "_modal", None):
            return vp_modal_key(vp, tok)
        if tok == "Tab":
            self.em_toggle()
            return True
        if getattr(self, "vert_mode", False):
            return self.vm_key(tok)
        if not getattr(self, "face_mode", False):
            if self._typing():
                return False
            if self.rot_key(tok):
                return True
            if tok in ("g", "r", "alt+s") and X.collect(self):
                self.obj_transform({"g": "move", "r": "rotate", "alt+s": "scale"}[tok])
                return True
            return False
        if self._typing():
            return False
        o = self.em_object()
        if o is None:
            return False
        acts = {
            "a": lambda: self.em_all(lambda e, _i: ME.select_all_faces(e), "all"),
            "alt+a": lambda: self.em_all(lambda _e, _i: (), "none"),
            "ctrl+i": lambda: self.em_all(ME.invert_faces, "inverted"),
            "l": lambda: self.em_all(ME.linked_faces, "linked"),
            "ctrl+equal": lambda: self.em_all(ME.grow_faces, "grown"),
            "ctrl+plus": lambda: self.em_all(ME.grow_faces, "grown"),
            "ctrl+minus": lambda: self.em_all(ME.shrink_faces, "shrunk"),
            "g": lambda: self.em_transform("move"),
            "r": lambda: self.em_transform("rotate"),
            "s": lambda: self.em_transform("scale"),
            "e": self.em_extrude,
            "i": self.em_inset,
            "shift+d": self.em_duplicate,
            "x": self.em_delete,
            "Delete": self.em_delete,
            "alt+n": self.em_flip,
            "p": self.em_separate,
            "u": self.em_reproject,
        }
        fn = acts.get(tok)
        if fn is None:
            return self.mesh_ops_key(tok)
        fn()
        return True

    def _em_need(self):
        o = self.em_object()
        ids = self.em_ids()
        if o is None or not ids:
            self.log("Edit mode: select some faces first.")
            return None, None
        return o, ids

    def _em_mark(self, o, ids):
        try:
            self._em_prev = (self.doc.objects.index(o), set(ids))
        except ValueError:
            self._em_prev = None
        self._em_prev_all = self.faces_mark()

    def _em_changed(self, o, msg, also=()):
        self.doc.dirty = True
        try:
            self.doc.mark_geometry_dirty()
        except Exception:
            pass
        objs = ([o] if o is not None else []) + list(also)
        if objs:
            self.vp.drop_object_lists(objs)
        else:
            self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        if msg:
            self.log(msg)

    def _em_flat_after(self, o, after):
        if not getattr(o, "is_domain", False) or not o.verts:
            return after
        y0 = min(v[1] for v in o.verts)

        def done(ok):
            o.verts[:] = [(v[0], y0, v[2]) for v in o.verts]
            self._em_changed(o, None)
            if after:
                after(ok)
        return done

    def em_transform(self, kind, label=None, after=None, axis_vec=None, created=False, only=False):
        o, ids = self._em_need()
        if o is None:
            return
        parts = [(o, ids)] if only else self.face_parts()
        for e, _i in parts:
            after = self._em_flat_after(e, after)
        tg = X.Targets([dict(kind="verts", obj=e, ids=ME.face_vert_ids(e, i)) for e, i in parts])
        if created:
            X.prepared(tg)
        else:
            X.begin(self, tg, label or kind)
        vp_modal_start(self.vp, kind, tg, axis_vec=axis_vec, created=created,
                       label=label or kind, after=after)

    def obj_transform(self, kind):
        tg = X.collect(self)
        if not tg:
            self.log("Select something to %s first." % kind)
            return
        X.begin(self, tg, kind)
        vp_modal_start(self.vp, kind, tg, label=kind)

    def _em_tidy(self, o):
        if isinstance(o, core.EdObject):
            from wr_vertmode import drop_unused
            drop_unused(o)

    def em_extrude(self):
        o, ids = self._em_need()
        if o is None:
            return
        if getattr(o, "is_domain", False):
            self.push_undo("extend domain")
            self._em_mark(o, ids)
            new, _nv = ME.duplicate_faces(o, ids)
            self.em_set(o, new)
            self._em_changed(o, None)
            self.em_transform("move", "extend domain", created=True,
                              after=lambda ok: ok and self.log(
                                  "Domain extended by %d face(s). It stays flat; its height "
                                  "comes from the script." % len(new)))
            return
        self.push_undo("extrude")
        self._em_mark(o, ids)
        made = []
        for e, i in self.face_parts():
            if getattr(e, "is_domain", False):
                continue
            scale = ME.uv_scale_estimate(e, i)
            r = ME.extrude_faces(e, i)
            if r:
                self._em_tidy(e)
                self.face_put(e, r["caps"])
                made.append((e, r, scale))
        if not made:
            return
        self._em_changed(None, None, also=[m[0] for m in made])
        self.build_inspector()
        way = made[-1][1]["normal"]
        if any(_dot(way, m[1]["normal"]) < 0.99 for m in made):
            way = None

        def done(ok):
            if ok:
                for e, r, scale in made:
                    ME.reproject_faces(e, r["walls"], scale)
                self._em_changed(None, "Extruded %s." % self.face_count(), also=[m[0] for m in made])
        self.em_transform("move", "extrude", after=done, axis_vec=way, created=True)

    def em_inset(self):
        o, ids = self._em_need()
        if o is None:
            return
        if getattr(o, "is_domain", False):
            self.log("Inset does not apply to a domain floor; use S to scale or E to extend.")
            return
        self.one_only("Inset")
        self.push_undo("inset")
        self._em_mark(o, ids)
        scale = ME.uv_scale_estimate(o, ids)
        frame = ME.texture_frame(o, ids)
        r = ME.extrude_faces(o, ids)
        if not r:
            return
        self._em_tidy(o)
        self.em_set(o, r["caps"])

        def done(ok):
            if ok:
                if frame:
                    ME.keep_texture(o, frame, r["src"])
                else:
                    ME.reproject_faces(o, r["walls"], scale)
                self._em_changed(o, "Inset %d face(s)." % len(r["caps"]))
        self.em_transform("scale", "inset", after=done, created=True, only=True)

    def one_only(self, what):
        if len(self.face_parts()) > 1:
            self.log("%s works on one object at a time: only %s changes." % (what, self.em_object().name))

    def em_flat_side(self):
        o, ids = self._em_need()
        if o is not None:
            self.em_all(ME.flat_side, "whole flat side")

    def em_duplicate(self):
        o, ids = self._em_need()
        if o is None:
            return
        self.push_undo("duplicate faces")
        self._em_mark(o, ids)
        parts = self.face_parts()
        for e, i in parts:
            self.face_put(e, set(ME.duplicate_faces(e, i)[0]))
        self._em_changed(None, None, also=[p[0] for p in parts])
        self.build_inspector()
        self.em_transform("move", "duplicate", created=True,
                          after=lambda ok: ok and self.log("Duplicated %s." % self.face_count()))

    def em_delete(self):
        o, ids = self._em_need()
        if o is None:
            return
        parts = self.face_parts()
        if len(parts) == 1 and len(ids) >= len(o.faces):
            self.log("That is every face - delete the object instead (leave edit mode, Delete).")
            return
        from wr_vertmode import drop_unused
        self.push_undo("delete faces")
        n, gone = 0, []
        for e, i in parts:
            if len(i) >= len(e.faces):
                if isinstance(e, core.EdObject):
                    gone.append(e)
                    n += len(i)
                else:
                    self.log("%s was left alone: that is every face of a model part." % e.name)
                continue
            ME._detach(e)
            if isinstance(e, core.EdActorMesh):
                n += ME.delete_faces_generic(e, i)
            else:
                n += core.delete_faces(self.doc, e, i)
                drop_unused(e)
        self.face_sel = None
        if gone:
            self.doc.objects[:] = [e for e in self.doc.objects if not any(e is g for g in gone)]
            self.selected = [e for e in self.selected if not any(e is g for g in gone)]
            self.selection = self.selected[-1] if self.selected else None
            self.vp.invalidate_display_lists()
            self.refresh_tree()
            self.build_inspector()
        self._em_changed(None, "Deleted %d face(s)%s." % (n, ", %d object(s) had no face left and went too"
                                                       % len(gone) if gone else ""),
                         also=[e for e, _i in parts if not any(e is g for g in gone)])

    def em_flip(self):
        o, ids = self._em_need()
        if o is None:
            return
        self.push_undo("flip normals")
        parts = self.face_parts()
        for e, i in parts:
            ME.flip_faces(e, i)
        self._em_changed(None, "Flipped %s." % self.face_count(), also=[p[0] for p in parts])

    def em_separate(self):
        if self.em_object() is None or not self.em_ids():
            self.log("Edit mode: select some faces first.")
            return
        self.face_separate()

    def em_reproject(self):
        o, ids = self._em_need()
        if o is None:
            return
        self.push_undo("re-project UVs")
        parts = self.face_parts()
        for e, i in parts:
            others = set(range(len(e.faces))) - i
            ME.reproject_faces(e, i, ME.uv_scale_estimate(e, others or i))
        self._em_changed(None, "Re-projected the UVs of %s (box mapping, the object's texel size)." % self.face_count(),
                         also=[p[0] for p in parts])


def _screen(vp, p):
    return vp._project(p[0], p[1], p[2])


def pose_snap(app, objs, kind):
    pw = getattr(app, "_pose_window", None)
    if pw is None or getattr(app, "face_mode", False) or getattr(app, "vert_mode", False) or kind not in ("move", "scale"):
        return None
    try:
        return pw.snap_base(objs)
    except Exception:
        return None


def vp_modal_start(vp, kind, targets, axis_vec=None, created=False, label="", after=None,
                   axis=None, start=None, quiet=False, begin=None):
    if not targets:
        return
    X.prepared(targets)
    targets.grid = vp.app
    pivot = targets.pivot(kind)
    if kind == "rotate" and axis is None and axis_vec is None and targets.app is not None:
        import wr_hinge
        axis_vec = wr_hinge.edge_axis(targets.app)
    m = start or getattr(vp, "_mouse", None) or (vp.winfo_width() // 2, vp.winfo_height() // 2)
    vp._modal = dict(kind=kind, targets=targets, pivot=pivot, start=m, axis=axis,
                     axis_vec=axis_vec, created=created, label=label, after=after,
                     fine=False, snap=False, amount=None, moved=False, begin=begin,
                     off=(0.0, 0.0, 0.0), rest=None, frame=targets.frame())
    vp._modal["flat"] = targets.flat(vp._modal["frame"]) if vp._modal["frame"] else []
    rest = None if vp._modal["frame"] and kind == "scale" else pose_snap(vp.app, [it["obj"] for it in targets.items], kind)
    if rest is not None:
        vp._modal["off"], vp._modal["rest"] = GF.into(vp.app, rest[0]), rest[1]
    if not quiet:
        vp.app.log("%s: move the mouse, X / Y / Z to lock an axis, click or Enter = OK, "
                   "right click or Esc = cancel" % label.capitalize())
    vp_modal_motion(vp, m[0], m[1])


def modal_moved(md, mx, my):
    if not md["moved"]:
        if abs(mx - md["start"][0]) + abs(my - md["start"][1]) <= 2:
            return False
        if md["begin"]:
            md["begin"]()
        md["moved"] = True
    return True


def _axis_vector(vp, md):
    if md["axis"] is not None and md["kind"] == "move":
        return GF.dirs(vp.app)[md["axis"]]
    if md["axis"] is not None:
        v = [0.0, 0.0, 0.0]
        v[md["axis"]] = 1.0
        return tuple(v)
    return md["axis_vec"]


def _snap_step(vp):
    return float(getattr(vp.app, "snap", 0.0) or getattr(vp.app, "snap_size", 1.0) or 1.0)


def _grid_on(vp, md):
    return (float(getattr(vp.app, "snap", 0.0) or 0.0) > 0.0) != bool(md["snap"])


def _rot_step(vp, md):
    rs = float(getattr(vp.app, "rot_snap", 0.0) or 0.0)
    if md["snap"]:
        return 0.0 if rs > 0 else 15.0
    return rs


def px_size(vp, at):
    away = _sub(at, vp.cam.eye())
    return 2.0 * math.sqrt(_dot(away, away)) * math.tan(math.radians(vp.cam.fov) * 0.5) / max(1, vp.winfo_height())


def _along_handle(vp, md, ps, mx, my):
    sx, sy = md["start"]
    d = md["frame"][md["axis"]] if md.get("frame") else tuple(1.0 if i == md["axis"] else 0.0 for i in range(3))
    piv = md["pivot"]
    far = math.sqrt(_dot(_sub(piv, vp.cam.eye()), _sub(piv, vp.cam.eye()))) * 0.1 or 1.0
    ts = _screen(vp, tuple(piv[i] + d[i] * far for i in range(3)))
    ux, uy = (ts[0] - ps[0], ts[1] - ps[1]) if ts else (0.0, 0.0)
    l = math.hypot(ux, uy)
    px = px_size(vp, piv)
    if l < 2.0:
        by = (mx - sx) - (my - sy)
        return by * 0.01, by * px
    ux, uy = ux / l, uy / l
    by = (mx - sx) * ux + (my - sy) * uy
    return by / max(40.0, (sx - ps[0]) * ux + (sy - ps[1]) * uy), by * min(far / l, px * 4.0)


def _size_along(md, axis):
    pts = []
    for it in md["targets"].items:
        if it["kind"] == "verts":
            b = it["base"]
            pts.extend(b if it["ids"] is None else [b[i] for i in it["ids"]])
        else:
            pts.append(it["pos"])
    if not pts:
        return 0.0
    ks = [axis] if axis is not None else [0, 1, 2]
    if md.get("frame"):
        size = OA.sizes(pts, md["frame"])
        return max(size[k] for k in ks)
    return max(max(p[k] for p in pts) - min(p[k] for p in pts) for k in ks)


def vp_modal_motion(vp, mx, my):
    md = getattr(vp, "_modal", None)
    if not md or not modal_moved(md, mx, my):
        return
    tg, pivot, kind = md["targets"], md["pivot"], md["kind"]
    sx, sy = md["start"]
    k = 0.1 if md["fine"] else 1.0
    ps = _screen(vp, pivot) or (vp.winfo_width() * 0.5, vp.winfo_height() * 0.5)
    av = _axis_vector(vp, md)
    if kind == "move":
        if av is not None:
            ref = math.sqrt(_dot(_sub(pivot, vp.cam.eye()), _sub(pivot, vp.cam.eye()))) * 0.1 or 1.0
            tip = tuple(pivot[i] + av[i] * ref for i in range(3))
            ts = _screen(vp, tip)
            if ts is None:
                return
            dx, dy = ts[0] - ps[0], ts[1] - ps[1]
            l2 = dx * dx + dy * dy
            t = (((mx - sx) * dx + (my - sy) * dy) / l2 * ref * k) if l2 > 1e-6 else 0.0
            if _grid_on(vp, md):
                step = _snap_step(vp)
                t = GF.whole(t, step, md["off"][md["axis"]] if md["axis"] is not None else 0.0)
            amt = tuple(av[i] * t for i in range(3))
            md["amount"] = "%.3f along %s" % (t, "XYZ"[md["axis"]] if md["axis"] is not None else "the normal")
        else:
            fwd, right, up = vp.cam.basis()
            d = math.sqrt(_dot(_sub(pivot, vp.cam.eye()), _sub(pivot, vp.cam.eye())))
            h = max(1, vp.winfo_height())
            wpp = 2.0 * d * math.tan(math.radians(vp.cam.fov) * 0.5) / h * k
            ddx, ddy = (mx - sx) * wpp, (my - sy) * wpp
            amt = tuple(right[i] * ddx - up[i] * ddy for i in range(3))
            if _grid_on(vp, md):
                step = _snap_step(vp)
                amt = GF.whole_steps(vp.app, amt, step, off=md["off"])
            md["amount"] = "%.2f %.2f %.2f" % amt
        tg.apply("move", pivot, amt)
    elif kind == "scale":
        px = px_size(vp, pivot) * k
        d0 = math.hypot(sx - ps[0], sy - ps[1]) or 1.0
        d1 = math.hypot(mx - ps[0], my - ps[1])
        f = 1.0 + (d1 / d0 - 1.0) * k
        reach = (d1 - d0) * px
        if (md.get("handle") or (None,))[0] == "uniform":
            f = max(0.05, 1.0 + ((mx - sx) - (my - sy)) * 0.01 * k)
            reach = ((mx - sx) - (my - sy)) * px
        elif (md.get("handle") or (None,))[0] == "axis" and md["axis"] is not None:
            by, reach = _along_handle(vp, md, ps, mx, my)
            f, reach = max(0.05, 1.0 + by * k), reach * k
        if _grid_on(vp, md):
            step = _snap_step(vp)
            size = _size_along(md, md["axis"])
            if md["rest"] and size > 1e-9:
                r = md["rest"][md["axis"]] if md["axis"] is not None else max(md["rest"])
                target = r + round((size + 2.0 * reach - r) / step) * step
                while target < r * 0.05:
                    target += step
                f = target / size
            else:
                f = GF.scale_steps(size, f, step, reach)
        md["amount"] = "x%.3f" % f
        tg.apply("scale", pivot, f, axis=md["axis"], frame=md["frame"])
    elif kind == "rotate":
        fwd = vp.cam.basis()[0]
        ax = av if av is not None else tuple(-c for c in fwd)
        ang = RO.turn(vp, md, ax, mx, my) * k
        rstep = _rot_step(vp, md)
        if rstep > 0:
            st = math.radians(rstep)
            ang = round(ang / st) * st
        md["amount"] = "%.1f deg" % math.degrees(ang)
        md["turned"] = (ang, ax)
        tg.apply("rotate", pivot, ang, axis_vec=ax)
    vp.drop_object_lists([it["obj"] for it in tg.items])
    vp.request_redraw()


def vp_modal_end(vp, ok):
    md = getattr(vp, "_modal", None)
    if not md:
        return
    vp._modal = None
    if not ok:
        if md["created"]:
            prev = getattr(vp.app, "_em_prev", None)
            vp.app.undo()
            if prev and 0 <= prev[0] < len(vp.app.doc.objects):
                if getattr(vp.app, "vert_mode", False):
                    vp.app.vert_set(vp.app.doc.objects[prev[0]], prev[1])
                else:
                    vp.app.em_set(vp.app.doc.objects[prev[0]], prev[1])
                    vp.app.faces_back(getattr(vp.app, "_em_prev_all", None))
        else:
            md["targets"].restore()
        vp.app.log("%s cancelled." % md["label"].capitalize())
    else:
        vp.app.log("%s: %s" % (md["label"].capitalize(), md["amount"] or "done"))
        if getattr(vp.app, "vert_mode", False) and not md["created"]:
            for it in md["targets"].items:
                if it["kind"] == "verts":
                    vp.app.us_after_move(it["obj"], it["base"])
    if md["after"]:
        try:
            md["after"](ok)
        except Exception as ex:
            vp.app.log("%s: %s" % (md["label"], ex))
    vp.app._em_changed(None, None, also=[it["obj"] for it in md["targets"].items])
    try:
        vp.app.after_transform()
    except Exception:
        pass
    if ok:
        try:
            vp.app.fire_autokey()
        except Exception:
            pass


def vp_modal_key(vp, tok):
    md = getattr(vp, "_modal", None)
    if not md:
        return False
    base = tok.rsplit("+", 1)[-1]
    if base in ("x", "y", "z"):
        a = "xyz".index(base)
        md["axis"] = None if md["axis"] == a else a
        if md["kind"] == "scale" and md["axis"] in md["flat"]:
            vp.app.log("This object is flat: it has no thickness to stretch along %s." % base.upper())
        m = getattr(vp, "_mouse", None) or md["start"]
        vp_modal_motion(vp, m[0], m[1])
        return True
    if base in ("Return", "KP_Enter", "space"):
        vp_modal_end(vp, True)
        return True
    if base == "Escape":
        vp_modal_end(vp, False)
        return True
    return True


class SeparateMixin(object):

    def _separate_groups(self, o, method, gap, size, min_faces):
        if method == "grid":
            groups = ME.grid_groups(o, size)
        elif method == "nearby pieces":
            groups = ME.nearby_groups(o, gap)
        else:
            groups = ME.loose_parts(o)
        return ME.merge_small(o, groups, int(min_faces))

    def separate_dialog(self):
        objs = [o for o in (self.selected or []) if isinstance(o, core.EdObject) and not o.is_domain]
        if not objs:
            self.log("Separate: select one or more mesh objects first.")
            return
        mem = self._load_cfg_value("separate_opts", {}, want=dict) or {}
        o0 = objs[0]
        counts = []
        for m in ("loose parts", "nearby pieces", "grid"):
            try:
                n = len(self._separate_groups(o0, m, float(mem.get("gap", 1.0)),
                                              float(mem.get("size", 32.0)), int(mem.get("min", 1))))
            except Exception:
                n = 0
            counts.append("%s %d" % (m, n))
        vals = self._form("Separate", [
            (None, "Splits each selected object into several, keeping every\n"
                   "face's texture, UVs and lightmap UVs.\n\n"
                   "loose parts     pieces that share a corner\n"
                   "nearby pieces   pieces within the gap of each other\n"
                   "                (columns, floor patches - shipped levels\n"
                   "                group faces by texture, not by place)\n"
                   "grid            square cells of the given size (terrain)\n\n"
                   "%s (first selected, saved settings):\n   %s"
                   % (o0.name, ",  ".join(counts)), "note", None, None),
            ("method", "Split by", "choice", mem.get("method", "nearby pieces"),
             ("loose parts", "nearby pieces", "grid")),
            ("gap", "Gap for nearby pieces", "float", float(mem.get("gap", 1.0)), None),
            ("size", "Grid cell size", "float", float(mem.get("size", 32.0)), None),
            ("min", "Merge pieces smaller than (faces)", "int", int(mem.get("min", 1)), None),
        ])
        if not vals:
            return
        try:
            self._save_cfg_value("separate_opts", vals)
        except Exception:
            pass
        plan = []
        total = 0
        for o in objs:
            g = self._separate_groups(o, vals["method"], vals["gap"], vals["size"], vals["min"])
            if len(g) > 1:
                plan.append((o, g))
                total += len(g)
        if not plan:
            self.log("Separate: nothing to split with those settings.")
            return
        if total > 400 and not messagebox.askyesno(
                "Separate", "This makes %d objects. Continue?" % total):
            return
        self.push_undo("separate")
        made = []
        for o, groups in plan:
            ME._detach(o)
            groups = sorted((sorted(g) for g in groups), key=len, reverse=True)
            rest = groups[1:]
            for k in range(len(rest)):
                cur = rest[k]
                n = core.split_faces(self.doc, o, cur, name="%s_part%02d" % (o.name, k + 1))
                if n is None:
                    continue
                made.append(n)
                gone = cur
                for j in range(k + 1, len(rest)):
                    rest[j] = [i - _count_below(gone, i) for i in rest[j]]
            made.append(o)
        self._after_geometry_change("Separated into %d object(s)." % len(made), select=made)


def _count_below(sorted_ids, i):
    lo, hi = 0, len(sorted_ids)
    while lo < hi:
        mid = (lo + hi) // 2
        if sorted_ids[mid] < i:
            lo = mid + 1
        else:
            hi = mid
    return lo


class FaceToolsMixin(object):

    def _ft_ids(self, o):
        return next((sorted(ids) for e, ids in self.face_parts() if e is o), [])

    def _ft_parts(self, o):
        parts = self.face_parts()
        return parts if any(e is o for e, _i in parts) else []

    def _ft_current(self, o):
        ids = self._ft_ids(o)
        ft = o.face_tex_ids or []
        t = ft[ids[0]] if ids and ids[0] < len(ft) else None
        if t is None:
            t = o.global_tex_id if o.global_tex_id is not None else getattr(o, "tex_id", 0)
        return self.doc.tex_name(t)

    def _ft_set_texture(self, o, ids, name, quiet=False):
        tid = self.doc.tex_id(name)
        if tid is None:
            self.log("No texture called %r in this level." % name)
            return None
        cur = self._ft_ids(o)
        actor = isinstance(o, core.EdActorMesh)
        if actor:
            ME.set_face_tex_generic(o, ids, tid)
        else:
            core.set_face_texture(self.doc, o, ids, tid)
        order = None if actor else getattr(core.tidy_face_runs, "last_order", None)
        if order:
            where = {old: new for new, old in enumerate(order)}
            cur = [where.get(i, i) for i in cur]
        if cur:
            self.face_put(o, set(cur))
        if not quiet:
            self._em_changed(o, "%d face(s) -> %s" % (len(ids), name))
        return tid

    def ft_apply_texture(self, o, name):
        parts = self._ft_parts(o)
        if not parts or not name:
            self.log("Select faces and pick a texture first.")
            return
        name = self.nt_repeat(name, parts)
        self.push_undo("face texture")
        self.ft_texture_parts(parts, name)
        self.build_inspector()

    def ft_texture_parts(self, parts, name):
        n = 0
        for e, ids in parts:
            ME._detach(e)
            if self._ft_set_texture(e, sorted(ids), name, quiet=True) is not None:
                n += len(ids)
        self._em_changed(None, "%s -> %s" % (self.face_count(), name) if n else None, also=[p[0] for p in parts])
        return n

    def ft_paint_click(self, o, fi, island=False):
        name = getattr(self, "paint_tex", None)
        if not name:
            return False
        ids = sorted(core.face_shell_of(o, fi)) if island else [fi]
        self.push_undo("paint texture")
        ME._detach(o)
        self._ft_set_texture(o, ids, name, quiet=True)
        self._em_changed(o, "Painted %s on %d face(s)." % (name, len(ids)))
        return True

    def ft_uv(self, o, op, a=0.0, b=0.0):
        parts = self._ft_parts(o)
        if not parts:
            self.log("Select faces first.")
            return
        self.push_undo("UV edit")
        for e, ids in parts:
            ME._detach(e)
            self._ft_uv_one(e, ME.unweld_uvs(e, sorted(ids)), op, a, b)
        self._em_changed(None, "UVs: %s on %s." % (op, self.face_count()), also=[p[0] for p in parts])

    def _ft_uv_one(self, o, uv, op, a, b):
        if op == "move":
            ME.move_uvs(o, uv, a, b)
        elif op == "scale":
            ME.scale_uvs(o, uv, a or 1.0, b or 1.0)
        elif op == "rotate":
            ME.rotate_uvs(o, uv, a)
        elif op == "flipu":
            ME.flip_uvs(o, uv, "u")
        elif op == "flipv":
            ME.flip_uvs(o, uv, "v")
        elif op == "fit":
            fit_sides(o, self._ft_ids(o))

    def ft_autotex(self, o, units):
        parts = self._ft_parts(o)
        if not parts:
            self.log("Select faces first.")
            return
        self.push_undo("auto-texturize")
        scale = 1.0
        for e, ids in parts:
            ME._detach(e)
            if units and units > 0:
                scale = 1.0 / units
            else:
                others = set(range(len(e.faces))) - ids
                scale = ME.uv_scale_estimate(e, others or ids)
            ME.reproject_faces(e, sorted(ids), scale)
        self._em_changed(None, "Auto-texturized %s: box mapping, %.3f UV per unit." % (self.face_count(), scale),
                         also=[p[0] for p in parts])

    def build_face_tools(self, box, o, row):
        from wr_lgedit import THEME
        import tkinter as tk
        from tkinter import ttk
        f = ttk.Frame(box)
        f.grid(row=row, column=0, columnspan=5, sticky="we", pady=(6, 2))
        ttk.Label(f, text="TEXTURE", font=THEME["font_small"], foreground=THEME["accent"]).grid(
            row=0, column=0, columnspan=4, sticky="w")
        tv = tk.StringVar(value=getattr(self, "paint_tex", None) or self._ft_current(o))
        cb = ttk.Combobox(f, textvariable=tv, values=list(self.doc.textures), width=22)
        cb.grid(row=1, column=0, columnspan=3, sticky="we")
        ttk.Button(f, text="Set on faces", command=lambda: self.ft_apply_texture(o, tv.get().strip())).grid(
            row=1, column=3, sticky="we", padx=(4, 0))
        nb = ttk.Frame(f)
        nb.grid(row=10, column=0, columnspan=4, sticky="w", pady=(4, 0))
        ttk.Button(nb, text="New texture\u2026", command=lambda: self.new_texture_dialog()).pack(side="left")
        ttk.Button(nb, text="Plain colour\u2026", command=lambda: self.plain_color_dialog()).pack(side="left", padx=4)
        pv = tk.BooleanVar(value=bool(getattr(self, "paint_tex", None)))

        def paint():
            self.paint_tex = tv.get().strip() if pv.get() else None
            self.log("Paint: %s" % (("click faces to paint %s (Alt+click paints the piece)" % self.paint_tex)
                                    if self.paint_tex else "off"))
        ttk.Checkbutton(f, text="Paint: clicking a face gives it this texture", variable=pv,
                        command=paint).grid(row=2, column=0, columnspan=4, sticky="w")
        cb.bind("<<ComboboxSelected>>", lambda _e: paint() if pv.get() else None)

        ttk.Label(f, text="UV", font=THEME["font_small"], foreground=THEME["accent"]).grid(
            row=3, column=0, columnspan=4, sticky="w", pady=(6, 0))
        e = {}
        ent = {}
        kept = self.__dict__.setdefault("_uv_boxes", {})
        for i, (k, lab, d) in enumerate((("du", "Offset U", "0.25"), ("dv", "Offset V", "0.25"),
                                         ("rot", "Rotate deg", "90"), ("su", "Stretch U", "2"),
                                         ("sv", "Stretch V", "2"),("units", "Texture size (units)", "0"))):
            ttk.Label(f, text=lab, font=THEME["font_small"]).grid(row=4 + i // 2, column=(i % 2) * 2, sticky="w")
            e[k] = tk.StringVar(value=kept.get(k, d))
            e[k].trace_add("write", lambda *_a, k=k: kept.__setitem__(k, e[k].get()))
            ent[k] = tk.Entry(f, textvariable=e[k], width=7, bg=THEME["bg_field"], fg=THEME["fg_text"],
                              insertbackground=THEME["fg_text"])
            ent[k].grid(row=4 + i // 2, column=(i % 2) * 2 + 1, sticky="w")

        def num(k, d=0.0):
            try:
                return float(e[k].get())
            except ValueError:
                return d
        bt = ttk.Frame(f)
        bt.grid(row=8, column=0, columnspan=4, sticky="we", pady=(4, 0))
        do_u = lambda: self.ft_uv(o, "move", num("du"), 0.0)
        do_v = lambda: self.ft_uv(o, "move", 0.0, num("dv"))
        do_rot = lambda: self.ft_uv(o, "rotate", num("rot", 90.0))
        do_st = lambda: self.ft_uv(o, "scale", 1.0 / (num("su", 1.0) or 1.0), 1.0 / (num("sv", 1.0) or 1.0))
        do_auto = lambda: self.ft_autotex(o, num("units", 0.0))
        for i, (txt, fn) in enumerate((
                ("U+", do_u),
                ("U-", lambda: self.ft_uv(o, "move", -num("du"), 0.0)),
                ("V+", do_v),
                ("V-", lambda: self.ft_uv(o, "move", 0.0, -num("dv"))),
                ("Rotate", do_rot),
                ("Stretch", do_st),
                ("Flip U", lambda: self.ft_uv(o, "flipu")),
                ("Flip V", lambda: self.ft_uv(o, "flipv")),
                ("Fit sides", lambda: self.ft_uv(o, "fit")),
                ("Auto-texturize", do_auto),
                ("Unstretch", self.unstretch_cmd))):
            ttk.Button(bt, text=txt, command=fn, width=12 if i >= 9 else 9 if i == 8 else 7).grid(
                row=i // 5, column=i % 5, sticky="we", padx=1, pady=1)
        for k, fn in (("du", do_u), ("dv", do_v), ("rot", do_rot), ("su", do_st), ("sv", do_st),
                      ("units", do_auto)):
            ent[k]._own_return = True
            ent[k].bind("<Return>", lambda _e, fn=fn: (fn(), "break")[1])
            ent[k].bind("<KP_Enter>", lambda _e, fn=fn: (fn(), "break")[1])
        ttk.Label(f, text="Typing a number only fills the box: press its button (or\n"
                          "Enter in the box) to apply it. Stretch 2 = texture twice as\n"
                          "big, 0.5 = half; Stretch U 2, V 1 stretches it sideways only.\n"
                          "Texture size 0 = keep the object's own texel size.",
                  font=THEME["font_small"], foreground=THEME["fg_dim"]).grid(
            row=9, column=0, columnspan=4, sticky="w", pady=(2, 0))
        ttk.Label(f, text="SHAPE", font=THEME["font_small"], foreground=THEME["accent"]).grid(
            row=11, column=0, columnspan=4, sticky="w", pady=(6, 0))
        sh = ttk.Frame(f)
        sh.grid(row=12, column=0, columnspan=4, sticky="we")
        for i, (txt, fn) in enumerate((
                ("Whole flat side", self.em_flat_side), ("Inset (I)", self.em_inset),
                ("Extrude (E)", self.em_extrude), ("Delete (X)", self.em_delete),
                ("Merge into one", self.face_merge), ("Separate (P)", self.em_separate))):
            ttk.Button(sh, text=txt, command=fn, width=15).grid(
                row=i // 2, column=i % 2, sticky="we", padx=1, pady=1)
        self.build_mesh_ops(f, 13)
