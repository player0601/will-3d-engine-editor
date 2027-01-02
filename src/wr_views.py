import math
import os
import tkinter as tk
from tkinter import ttk, simpledialog, messagebox

import numpy as np

import wr_lgedit_core as core

START_UP = 1.0
LEVELS = 100
QUICK = 4


def shown(e):
    return not getattr(e, "hidden", False)


def _kind(e):
    return type(e).__name__, getattr(e, "actor", ""), getattr(e, "name", None) or getattr(e, "node", "")


def _spot(e):
    vs = getattr(e, "verts", None)
    p = vs[0] if vs else getattr(e, "pos", (0, 0, 0))
    return tuple(round(c, 2) for c in p) + (len(vs or ()),)


def floor_under(doc, p):
    x, y, z = p
    best = None
    for o in list(doc.objects) + list(doc.actor_meshes or ()):
        if getattr(o, "is_domain", False) or getattr(o, "helper", False) or not o.faces or not o.verts:
            continue
        if getattr(o, "role", None) in ("fog", "caust") or getattr(o, "fx_hidden", False):
            continue
        v = np.asarray(o.verts, dtype=float).reshape(-1, 3)
        if x < v[:, 0].min() or x > v[:, 0].max() or z < v[:, 2].min() or z > v[:, 2].max() or v[:, 1].min() > y:
            continue
        f = np.asarray([q[:3] for q in o.faces], dtype=int)
        f = f[(f < len(v)).all(axis=1)]
        a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
        den = (b[:, 2] - c[:, 2]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 2] - c[:, 2])
        k = np.abs(den) > 1e-9
        a, b, c, den = a[k], b[k], c[k], den[k]
        u = ((b[:, 2] - c[:, 2]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (z - c[:, 2])) / den
        w = ((c[:, 2] - a[:, 2]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (z - c[:, 2])) / den
        t = 1.0 - u - w
        k = (u >= -1e-5) & (w >= -1e-5) & (t >= -1e-5)
        h = (u * a[:, 1] + w * b[:, 1] + t * c[:, 1])[k]
        h = h[h <= y + 1e-3]
        if len(h) and (best is None or h.max() > best):
            best = float(h.max())
    return best


class HideMixin(object):

    def hide_all(self):
        return list(self.doc.objects) + list(self.doc.snias) + list(self.doc.lights) + list(self.doc.actor_meshes or ())

    def hide_any(self):
        return [e for e in self.hide_all() if not shown(e)]

    def hide_with(self, ents):
        out, ids = [], set()
        for e in ents:
            if isinstance(e, core.EdNode):
                continue
            more = [e]
            if isinstance(e, core.EdSnia):
                more += [am for am in self.doc.actor_meshes or () if (am.inst_name or am.actor) == e.name]
            for x in more:
                if id(x) not in ids:
                    ids.add(id(x))
                    out.append(x)
        return out

    def _hide_done(self, text):
        self.hidden_count = len(self.hide_any())
        self._hide_owners = {s.name for s in self.doc.snias if not shown(s)}
        self.vp._world_hidden = None
        self.refresh_tree()
        self.vp.request_redraw()
        self.log(text)

    def hide_selected(self):
        if not self.confirm_discard_script():
            return
        ents = self.hide_with(self.selected_entities())
        if not ents:
            self.log("Hide: select something first.")
            return
        for e in ents:
            e.hidden = True
        self.clear_selection()
        self._hide_done("Hidden: %d item(s). Alt+H shows everything again. They are still in the level and get saved."
                        % len(ents))

    def hide_others(self):
        sel = self.selected_entities()
        if not sel:
            self.log("Show only the selection: select something first.")
            return
        keep = {id(e) for e in self.hide_with(sel)}
        names = {e.actor for e in sel if isinstance(e, core.EdActorMesh)}
        names |= {e.inst_name for e in sel if isinstance(e, core.EdActorMesh)}
        n = 0
        for e in self.hide_all():
            if id(e) in keep or (isinstance(e, core.EdSnia) and e.name in names):
                e.hidden = False
            else:
                e.hidden = True
                n += 1
        self._hide_done("Showing only the selection, %d item(s) hidden. Alt+H shows everything again." % n)

    def hide_none(self):
        ents = self.hide_any()
        if not ents:
            self.log("Nothing is hidden.")
            return
        for e in ents:
            e.hidden = False
        self._hide_done("Showing everything again (%d item(s))." % len(ents))

    def hide_mark(self):
        by = {}
        for e in self.hide_all():
            by.setdefault(_kind(e), []).append((not shown(e), _spot(e)))
        return {k: v for k, v in by.items() if any(h for h, _s in v)}

    def hide_back(self, mark):
        n, by = 0, {}
        for e in self.hide_all():
            by.setdefault(_kind(e), []).append(e)
        for k, ents in by.items():
            was = mark.get(k) or []
            if len(was) == len(ents):
                hid = [h for h, _s in was]
            elif was and all(h for h, _s in was):
                hid = [True] * len(ents)
            else:
                spots = {s for h, s in was if h}
                hid = [_spot(e) in spots for e in ents]
            for e, h in zip(ents, hid):
                if h or not shown(e):
                    e.hidden = h
                n += h
        self.hidden_count = n
        self._hide_owners = {s.name for s in self.doc.snias if not shown(s)}
        self.vp._world_hidden = None

    def hide_reset(self):
        self.hidden_count = 0
        self._hide_owners = set()

    def hide_ext(self, am):
        return bool(self._hide_owners) and getattr(am, "inst_name", "") in self._hide_owners


class ViewsMixin(object):

    def _view_key(self, path=None):
        p = path or self.doc.source_path
        return os.path.normcase(os.path.abspath(p)) if p else ""

    def views(self):
        k = self._view_key()
        own = getattr(self, "_views_new", None)
        if not k:
            return own[1] if own is not None and own[0] is self.doc else []
        all_ = self._load_cfg_value("camera_views", {}, want=dict, own_only=True)
        got = all_.get(k)
        return list(got) if isinstance(got, list) else []

    def views_put(self, rows, path=None):
        k = self._view_key(path)
        if not k:
            self._views_new = (self.doc, list(rows))
        else:
            all_ = dict(self._load_cfg_value("camera_views", {}, want=dict, own_only=True))
            all_.pop(k, None)
            if rows:
                all_[k] = list(rows)
            while len(all_) > LEVELS:
                all_.pop(next(iter(all_)))
            self._save_cfg_value("camera_views", all_)
        self.views_changed()

    def views_changed(self):
        w = getattr(self, "_views_win", None)
        if w is not None and w.winfo_exists():
            w.fill()

    def views_saved(self, was, path):
        if self._view_key(was) == self._view_key(path):
            return
        rows = self._load_cfg_value("camera_views", {}, want=dict, own_only=True).get(self._view_key(was)) if was else None
        if not was:
            own = getattr(self, "_views_new", None)
            rows = own[1] if own is not None and own[0] is self.doc else None
        if rows and not self.views():
            self.views_put(rows, path)

    def view_now(self, name):
        c = self.vp.cam
        return {"name": name, "focus": [round(float(x), 4) for x in c.focus], "dist": round(float(c.dist), 4),
                "yaw": round(float(c.yaw), 5), "pitch": round(float(c.pitch), 5)}

    def view_go(self, i):
        rows = self.views()
        if not 0 <= i < len(rows):
            self.log("There is no camera view %d yet. Ctrl+Shift+%d keeps this one." % (i + 1, i + 1))
            return
        v, c = rows[i], self.vp.cam
        try:
            c.focus = [float(x) for x in v["focus"]][:3]
            c.dist, c.yaw, c.pitch = float(v["dist"]), float(v["yaw"]), float(v["pitch"])
        except (KeyError, TypeError, ValueError):
            self.log("Camera view %d cannot be read." % (i + 1))
            return
        self.vp.request_redraw()
        self.log("Camera view %d: %s" % (i + 1, v.get("name") or ""))

    def view_keep(self, i=None):
        rows = self.views()
        if i is None or i >= len(rows):
            i = len(rows)
            rows.append(self.view_now("View %d" % (i + 1)))
        else:
            rows[i] = self.view_now(rows[i].get("name") or "View %d" % (i + 1))
        self.views_put(rows)
        self.log("Kept this camera view as %d, %s.%s" % (
            i + 1, rows[i]["name"], " Ctrl+%d goes there." % (i + 1) if i < QUICK else ""))
        return i

    def views_dialog(self):
        from wr_lgedit import THEME
        old = getattr(self, "_views_win", None)
        if old is not None and old.winfo_exists():
            old.lift()
            return old
        w = self._views_win = tk.Toplevel(self.root)
        w.title("Camera views")
        w.configure(bg=THEME["bg_panel"])
        w.transient(self.root)
        w.geometry("330x330")
        f = ttk.Frame(w)
        f.pack(fill="both", expand=True, padx=10, pady=10)
        ttk.Label(f, text="Double click goes there. Ctrl+1 to Ctrl+4 go to the\nfirst four, Ctrl+Shift+1 to 4 keep them.",
                  font=THEME["font_small"], foreground=THEME["fg_dim"], justify="left").pack(anchor="w", pady=(0, 6))
        lb = tk.Listbox(f, bg=THEME["bg_field"], fg=THEME["fg_text"], selectbackground=THEME["accent"],
                        highlightthickness=0, activestyle="none", exportselection=False)
        bar = ttk.Frame(f)
        bar.pack(side="bottom", fill="x", pady=(8, 0))
        lb.pack(fill="both", expand=True)

        def at():
            s = lb.curselection()
            return s[0] if s else None

        def fill(pick=None):
            lb.delete(0, "end")
            for i, v in enumerate(self.views()):
                lb.insert("end", "%d  %s" % (i + 1, v.get("name") or ""))
            if pick is not None and pick < lb.size():
                lb.selection_set(pick)
                lb.see(pick)

        def add():
            fill(self.view_keep())

        def go(_e=None):
            if at() is not None:
                self.view_go(at())

        def rename():
            i, rows = at(), self.views()
            if i is None or i >= len(rows):
                return
            n = simpledialog.askstring("Camera view", "Name:", initialvalue=rows[i].get("name"), parent=w)
            if n and n.strip():
                rows[i]["name"] = n.strip()
                self.views_put(rows)
                fill(i)

        def drop():
            i, rows = at(), self.views()
            if i is not None and i < len(rows):
                rows.pop(i)
                self.views_put(rows)
                fill(min(i, len(rows) - 1) if rows else None)

        for t, c in (("Keep this view", add), ("Go", go), ("Rename\u2026", rename), ("Remove", drop)):
            ttk.Button(bar, text=t, command=c).pack(side="left", padx=(0, 4))
        lb.bind("<Double-Button-1>", go)
        lb.bind("<Return>", go)
        w.fill, w.lb, w.add, w.go, w.drop = fill, lb, add, go, drop
        w.bind("<Escape>", lambda _e: w.destroy())
        fill()
        return w


class PlayHereMixin(object):

    def marks_show(self, rows):
        from wr_lgedit import THEME
        old = getattr(self, "_marks_win", None)
        if old is not None and old.winfo_exists():
            old.destroy()
        w = self._marks_win = tk.Toplevel(self.root)
        w.title("Marked in the game")
        w.configure(bg=THEME["bg_panel"])
        w.transient(self.root)
        w.geometry("720x300")
        f = ttk.Frame(w)
        f.pack(fill="both", expand=True, padx=10, pady=10)
        ttk.Label(f, text="What you marked with F4. Click one: it gets selected and the camera goes where you stood.",
                  font=THEME["font_small"], foreground=THEME["fg_dim"]).pack(anchor="w", pady=(0, 6))
        tv = ttk.Treeview(f, columns=("what", "tex", "wall"), show="tree headings")
        for c, t, n in (("#0", "", 44), ("what", "What", 270), ("tex", "Texture", 170), ("wall", "Invisible in front", 170)):
            tv.heading(c, text=t)
            tv.column(c, width=n, stretch=c != "#0")
        for i, m in enumerate(rows):
            tv.insert("", "end", iid=str(i), text=str(i + 1), values=(
                "%s %s" % (m["kind"], m["name"]) if m["name"] else "nothing, a spot", m["tex"], m["wall"]))
        tv.pack(fill="both", expand=True)
        tv.bind("<<TreeviewSelect>>", lambda _e: tv.selection() and self.mark_go(rows[int(tv.selection()[0])]))
        w.bind("<Escape>", lambda _e: w.destroy())
        w.tv = tv
        return w

    def mark_find(self, m):
        at = m["at"]

        def far(o):
            if getattr(o, "verts", None):
                lo, hi = o.bbox()
                d = [max(lo[k] - at[k], 0.0, at[k] - hi[k]) for k in range(3)]
            else:
                d = [o.pos[k] - at[k] for k in range(3)]
            return sum(x * x for x in d)
        if m["kind"] == "actor":
            own = [s for s in self.doc.snias if s.name == m["name"]]
        else:
            own = [o for o in self.doc.objects if o.name == m["name"]]
            own = [o for o in own if len(o.faces) > m["face"]] or own
        return min(own, key=far) if own else None

    def mark_go(self, m):
        c = self.vp.cam
        eye, d = m["eye"], m["dir"]
        c.dist = 0.01
        c.focus = list(eye)
        b = self.vp.cam
        flat = math.hypot(d[0], d[2])
        want = (math.atan2(d[0], d[2]), math.atan2(d[1], flat))
        for _ in range(3):
            f = b.basis()[0]
            have = (math.atan2(f[0], f[2]), math.atan2(f[1], math.hypot(f[0], f[2])))
            y0, p0 = b.yaw, b.pitch
            b.yaw = y0 + 0.01
            g = b.basis()[0]
            sy = 1.0 if math.sin(math.atan2(g[0], g[2]) - have[0]) > 0 else -1.0
            b.yaw = y0 + sy * (want[0] - have[0])
            b.pitch = p0 + 0.01
            g = b.basis()[0]
            sp = 1.0 if math.atan2(g[1], math.hypot(g[0], g[2])) > have[1] else -1.0
            b.pitch = p0 + sp * (want[1] - have[1])
        e = self.mark_find(m)
        if e is None:
            self.log("Marked spot: %s is not in the open level." % (m["name"] or "nothing"))
        else:
            self.set_selection([e])
            self.log("Marked: %s, face %d, texture %s." % (m["name"], m["face"], m["tex"] or "none"))
        self.vp.request_redraw()

    def play_report(self, root, engine_game):
        import wr_playtest as PT
        rows = PT.read_marks()
        if engine_game:
            for t in PT.log_errors(root)[:15]:
                self.log("  game error: " + t)
        if rows:
            self.log("Playtest: %d place(s) marked with F4." % len(rows))
            self.marks_show(rows)

    def play_from_here(self):
        s = next((s for s in self.doc.snias if s.name.lower() == "start_pos"), None) \
            or next((s for s in self.doc.snias if s.name.lower().startswith("start_pos")), None)
        if s is None:
            messagebox.showinfo("Play from here", "This level has no start_pos yet. Add one first (Add > SNIA anchor, "
                                                  "named start_pos).")
            return
        eye = self.vp.cam.eye()
        fwd = self.vp.cam.basis()[0]
        y = floor_under(self.doc, eye)
        if y is None:
            messagebox.showinfo("Play from here", "There is no floor under the camera. Fly to a place above a floor.")
            return
        yaw = math.degrees(math.atan2(fwd[0], fwd[2]))

        def put():
            old = s.pos, s.rot, s.edited
            s.pos = (eye[0], y + START_UP, eye[2])
            s.set_yaw(yaw)
            s.edited = True

            def back():
                s.pos, s.rot, s.edited = old
            return back
        self.log("Play from here: starts at %.1f %.1f %.1f instead of start_pos. What the level starts at its own "
                 "beginning has not happened yet." % (eye[0], y, eye[2]))
        return self.on_playtest(here=put)
