import re
import tkinter as tk
from tkinter import ttk, messagebox

import wr_lgedit_core as core
import wr_nameflags as NF
from wr_newtex import rename_refs

NAME_MAX = 127

LOOK = (
    ("&ln", "Always bright (ignores the level's light and shadows)"),
    ("&ds", "Visible from both sides"),
    ("&nf", "No fog on it"),
    ("&ns", "No projected shadows on it"),
)

STOPS = (
    ("everyone", "Everyone (normal)", ()),
    ("nobody", "Nobody - walk and shoot through it", ("&nc",)),
    ("player", "Invisible wall, stops only the player", ("&plrc",)),
    ("enemies", "Invisible wall, stops only enemies", ("&aic",)),
    ("wall", "Invisible wall, stops everyone", ("&h",)),
    ("gone", "Invisible and stops nobody", ("&h", "&nc")),
)
STOP_TAGS = ("&plrc", "&aic", "&nch", "&nc", "&h")

FACES = (
    ("no", "Stays as placed", None),
    ("upright", "Turns to the player, stays upright", "&bbv"),
    ("full", "Always faces the player", "&bb"),
)

BLENDS = (("glass", "Normal (glass)", "&trb"), ("glow", "Glow (adds light)", "&tra"))

_NUM = r"[-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?"


def _tag_re(tok):
    tail = r"(?![a-z])"
    if tok in NF.VALUED:
        n = len(NF.VALUED[tok][1])
        one = r"_+[0-9A-Fa-f]+" if tok == "&cc" else r"_+" + _NUM
        return re.compile(re.escape(tok) + tail + r"(?:%s){0,%d}" % (one, n))
    return re.compile(re.escape(tok) + tail)


def has_tag(name, tok):
    return bool(_tag_re(tok).search(name or ""))


def without(name, tok):
    n = _tag_re(tok).sub("", name or "")
    return re.sub(r"_{2,}", "_", n)


def with_tag(name, tok, values=()):
    n = without(name, tok).rstrip("_") if has_tag(name, tok) else (name or "")
    if tok == "&cc":
        return n + tok + "".join("_%X" % int(v) for v in values)
    return n + tok + "".join("_%g" % float(v) for v in values)


def read_look(name):
    p = NF.parse(name)["values"]
    tags = {t for t in ([t for t, _l in LOOK] + list(STOP_TAGS) + ["&bb", "&bbv"]) if has_tag(name, t)}
    inv = "&h" in tags
    noc = "&nc" in tags or "&nch" in tags
    if inv:
        stop = "gone" if noc else "wall"
    elif noc:
        stop = "nobody"
    elif "&plrc" in tags and "&aic" in tags:
        stop = "wall"
    elif "&plrc" in tags:
        stop = "player"
    elif "&aic" in tags:
        stop = "enemies"
    else:
        stop = "everyone"
    blend, see = "glass", 0
    for key, _l, tok in BLENDS:
        if tok in p:
            blend = key
            see = int(round(100 - p[tok].get("alpha", 255.0) * 100 / 255.0))
    if "&tra" in p:
        glow = True
    else:
        glow = False
    fa = p.get("&atf") or {}
    return dict(
        look={t: t in tags for t, _l in LOOK},
        stop=stop,
        faces="upright" if "&bbv" in tags else "full" if "&bb" in tags else "no",
        see=max(0, min(95, see)), blend=blend, glow=glow,
        slide_u=float((p.get("&atu") or {}).get("period", 0.0)),
        slide_v=float((p.get("&atv") or {}).get("period", 0.0)),
        sheet=bool(len(fa) >= 3),
        rows=int(fa.get("rows", 4)), cols=int(fa.get("cols", 4)),
        secs=float(fa.get("period", 1.0)))


def write_look(name, old, new):
    n = name or ""
    for tok, want in new["look"].items():
        if want != old["look"][tok]:
            n = with_tag(n, tok) if want else without(n, tok)
    if new["stop"] != old["stop"]:
        for tok in STOP_TAGS:
            n = without(n, tok)
        for tok in next(t for k, _l, t in STOPS if k == new["stop"]):
            n = with_tag(n, tok)
    if new["faces"] != old["faces"]:
        for tok in ("&bbv", "&bb"):
            n = without(n, tok)
        tok = next(t for k, _l, t in FACES if k == new["faces"])
        if tok:
            n = with_tag(n, tok)
    if (new["see"], new["blend"]) != (old["see"], old["blend"]):
        for _k, _l, tok in BLENDS:
            n = without(n, tok)
        tok = next(t for k, _l, t in BLENDS if k == new["blend"])
        if new["see"] > 0 or new["blend"] == "glow":
            n = with_tag(n, tok, (max(1, min(255, int(round(255 * (100 - new["see"]) / 100.0)))),))
    for key, tok in (("slide_u", "&atu"), ("slide_v", "&atv")):
        if abs(new[key] - old[key]) > 1e-9:
            n = without(n, tok)
            if abs(new[key]) > 1e-6:
                n = with_tag(n, tok, (new[key],))
    a = (new["sheet"], new["rows"], new["cols"], new["secs"])
    if a != (old["sheet"], old["rows"], old["cols"], old["secs"]) and (new["sheet"] or old["sheet"]):
        n = without(n, "&atf")
        if new["sheet"]:
            n = with_tag(n, "&atf", (new["rows"], new["cols"], new["secs"]))
    return n


def fit_first_frame(o, rows, cols):
    pts = list(o.uv_points or [])
    if not pts:
        return False
    lo = [min(p[i] for p in pts) for i in (0, 1)]
    hi = [max(p[i] for p in pts) for i in (0, 1)]
    span = [hi[i] - lo[i] if hi[i] - lo[i] > 1e-6 else 1.0 for i in (0, 1)]
    if lo[0] >= -1e-3 and lo[1] >= -1e-3 and hi[0] <= 1.0 / cols + 1e-3 and hi[1] <= 1.0 / rows + 1e-3:
        return False
    o.uv_points = [((p[0] - lo[0]) / span[0] / cols, (p[1] - lo[1]) / span[1] / rows) for p in pts]
    o.edited = True
    o.raw_bytes = None
    return True


def face_turn(verts, faces):
    if not verts:
        return None
    size = [max(v[k] for v in verts) - min(v[k] for v in verts) for k in range(3)]
    flat = min(range(3), key=lambda k: size[k])
    if size[flat] > 0.2 * max(size):
        return None
    total = 0.0
    for f in faces:
        a, b, c = (verts[i] for i in f[:3])
        j, k = (flat + 1) % 3, (flat + 2) % 3
        total += (b[j] - a[j]) * (c[k] - a[k]) - (b[k] - a[k]) * (c[j] - a[j])
    s = -1.0 if total < -1e-6 else 1.0
    if flat == 2:
        return None if s > 0 else lambda x, y, z: (-x, y, -z)
    if flat == 0:
        return lambda x, y, z: (-s * z, y, s * x)
    return lambda x, y, z: (x, -s * z, s * y)


def front_to_z(e):
    actor = isinstance(e, core.EdActorMesh)
    base = list(e.local_verts or e.verts) if actor else list(e.verts)
    turn = face_turn(base, e.faces)
    if turn is None:
        return False
    if actor:
        off = [e.verts[0][k] - base[0][k] for k in range(3)]
        if any(abs(w[k] - v[k] - off[k]) > 1e-3 for v, w in zip(base, e.verts) for k in range(3)):
            return None
    mid = [(max(v[k] for v in e.verts) + min(v[k] for v in e.verts)) * 0.5 for k in range(3)]
    new = [turn(*[v[k] - mid[k] for k in range(3)]) for v in e.verts]
    e.verts = [tuple(v[k] + mid[k] for k in range(3)) for v in new]
    if hasattr(e, "raw_bytes"):
        e.raw_bytes = None
    e.edited = True
    return True


def unique_tagged(name, taken):
    if name not in taken:
        return name
    i = name.find("&")
    stem, tags = (name[:i], name[i:]) if i >= 0 else (name, "")
    stem = re.sub(r"_[0-9]+_?$", "", stem).rstrip("_") or "obj"
    k = 2
    while "%s_%d%s" % (stem, k, tags) in taken:
        k += 1
    return "%s_%d%s" % (stem, k, tags)


class FlagsMixin(object):

    def flags_targets(self):
        out, seen = [], set()
        for e in self.selected_entities():
            if isinstance(e, core.EdObject) and not e.is_domain:
                out.append(e)
            elif isinstance(e, core.EdActorMesh) and not e.external:
                k = (e.actor, e.node)
                if k not in seen:
                    seen.add(k)
                    out.append(e)
        return out

    def flags_name(self, e):
        return e.name if isinstance(e, core.EdObject) else e.shown_node

    def flags_rename(self, e, new):
        old = self.flags_name(e)
        if new == old:
            return False
        if isinstance(e, core.EdObject):
            taken = {o.name for o in self.doc.objects if o is not e}
            new = unique_tagged(new, taken)
            e.name = new
            e.edited = e.edited or e.raw_bytes is None
            rename_refs(self.doc, old, new)
        else:
            for m in self.doc.actor_meshes or []:
                if m.actor == e.actor and m.node == e.node:
                    m.new_node = new if new != m.node else None
                    if "&tra" in old and "&tra" not in new and m.blend_mode == "add":
                        m.blend_mode = None
        return True

    def flags_apply(self, targets, old, new, fit=True, actor=True, typed=None):
        names = {}
        for e in targets:
            if typed is not None and e is targets[0]:
                names[id(e)] = typed.strip()
            else:
                mine = read_look(self.flags_name(e))
                want = {k: (dict(mine["look"], **{t: v for t, v in new["look"].items() if v != old["look"][t]})
                            if k == "look" else new[k] if new[k] != old[k] else mine[k]) for k in new}
                if new["sheet"] and (new["rows"], new["cols"], new["secs"], new["sheet"]) != (
                        old["rows"], old["cols"], old["secs"], old["sheet"]):
                    want.update(sheet=True, rows=new["rows"], cols=new["cols"], secs=new["secs"])
                names[id(e)] = write_look(self.flags_name(e), mine, want)
        long = [n for n in names.values() if len(n) > NAME_MAX]
        if long:
            raise ValueError("The game reads only %d letters of a name, and this one has %d:\n%s"
                             % (NAME_MAX, len(long[0]), long[0]))
        self.push_undo("object flags")
        n = sum(bool(self.flags_rename(e, names[id(e)])) for e in targets)
        still = [e for e in targets if isinstance(e, core.EdObject)]
        if new["sheet"] and fit:
            for o in still:
                if fit_first_frame(o, new["rows"], new["cols"]):
                    self.doc.mark_geometry_dirty()
        if new["faces"] != "no" and new["faces"] != old["faces"]:
            for e in targets:
                got = front_to_z(e)
                if got:
                    self.doc.mark_geometry_dirty()
                    self.log("Turned the flat side of '%s' the way the game needs it." % self.flags_name(e))
                elif got is None:
                    self.log("'%s' is turned, and the game turns an actor's Z side to the player. "
                             "If it looks thin in the game, rotate its flat side." % self.flags_name(e))
        moves = new["sheet"] or abs(new["slide_u"]) > 1e-6 or abs(new["slide_v"]) > 1e-6
        made = None
        if moves and actor and still:
            self.selected = list(still)
            self.selection = still[-1]
            made = self.add_moving_object(dict(
                name=self._new_actor_name("Actor_" + (re.sub(r"[^A-Za-z0-9]+", "_", NF.strip(still[0].name)).strip("_")
                                                      or "flags")),
                size=1, cls="dynamic", start=True, loop=True, trigger=False, mx=0, my=0, mz=0,
                axis="y", deg=0, secs=1.0, back=0, rev=True))
            got = next((m for m in self.doc.actor_meshes or [] if m.actor == made), None)
            self.selection = got
            self.selected = [got] if got is not None else []
        elif new["faces"] != "no" and actor and still:
            names = []
            for o in still:
                stem = re.sub(r"[^A-Za-z0-9]+", "_", NF.strip(o.name)).strip("_") or "facing"
                names.append(core.object_to_lpta(self.doc, o, name=self._new_actor_name("Actor_" + stem), cls="")[0])
            self.doc.mark_geometry_dirty()
            self.refresh_actor_preview(quiet=True)
            self.selected = [m for m in self.doc.actor_meshes or [] if m.actor in names]
            self.selection = self.selected[0] if self.selected else None
            made = ", ".join(names)
        self.doc.dirty = True
        self.refresh_tree()
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        self.build_inspector()
        self.log("Flags changed on %d object(s)%s." % (n, ", now actor: %s" % made if made else ""))
        return n

    def flags_dialog(self):
        from wr_lgedit import THEME
        targets = self.flags_targets()
        if not targets:
            ext = any(isinstance(e, core.EdActorMesh) for e in self.selected_entities())
            messagebox.showinfo("Object flags", "This actor comes from a .tpl file, so its parts cannot be renamed here."
                                if ext else "Select an object or an actor part first. Domains do not use these flags.")
            return None
        first = targets[0]
        start_name = self.flags_name(first)
        old = read_look(start_name)
        has_static = any(isinstance(e, core.EdObject) for e in targets)
        win, frm = self._nt_window("Object flags", THEME)
        dim = dict(font=THEME["font_small"], foreground=THEME["fg_dim"], justify="left")
        r = 0

        def head(text):
            nonlocal r
            ttk.Label(frm, text=text, font=THEME["font_head"]).grid(
                row=r, column=0, columnspan=4, sticky="w", pady=(8 if r else 0, 2))
            r += 1

        head(start_name if len(targets) == 1 else "%d selected parts" % len(targets))
        if len(targets) > 1:
            ttk.Label(frm, text="Only what you change here is changed on all of them.", **dim).grid(
                row=r, column=0, columnspan=4, sticky="w")
            r += 1
        v = dict(look={}, stop=tk.StringVar(value=old["stop"]))
        head("LOOK")
        for tok, label in LOOK:
            v["look"][tok] = tk.BooleanVar(value=old["look"][tok])
            ttk.Checkbutton(frm, text=label, variable=v["look"][tok]).grid(row=r, column=0, columnspan=4, sticky="w")
            r += 1
        v["see"] = tk.IntVar(value=old["see"])
        ttk.Label(frm, text="See-through %").grid(row=r, column=0, sticky="w")
        tk.Scale(frm, from_=0, to=95, orient="horizontal", variable=v["see"], length=170, bg=THEME["bg_panel"],
                 fg=THEME["fg_text"], troughcolor=THEME["bg_field"], highlightthickness=0).grid(
                     row=r, column=1, columnspan=2, sticky="we")
        names_b = {l: k for k, l, _t in BLENDS}
        v["blend"] = tk.StringVar(value=next(l for k, l, _t in BLENDS if k == old["blend"]))
        ttk.Combobox(frm, textvariable=v["blend"], values=list(names_b), state="readonly", width=18).grid(
            row=r, column=3, sticky="w", padx=(6, 0))
        r += 1
        names_f = {l: k for k, l, _t in FACES}
        v["faces"] = tk.StringVar(value=next(l for k, l, _t in FACES if k == old["faces"]))
        ttk.Label(frm, text="Facing").grid(row=r, column=0, sticky="w")
        ttk.Combobox(frm, textvariable=v["faces"], values=list(names_f), state="readonly", width=34).grid(
            row=r, column=1, columnspan=3, sticky="w", pady=2)
        r += 1
        head("WHO IT STOPS")
        for key, label, _t in STOPS:
            ttk.Radiobutton(frm, text=label, value=key, variable=v["stop"]).grid(
                row=r, column=0, columnspan=4, sticky="w")
            r += 1
        head("MOVING TEXTURE")
        for key, label in (("slide_u", "Slide sideways"), ("slide_v", "Slide up / down")):
            v[key] = tk.StringVar(value="%g" % old[key])
            ttk.Label(frm, text=label).grid(row=r, column=0, sticky="w")
            self._nt_entry(frm, v[key], THEME, 8).grid(row=r, column=1, sticky="w", pady=1)
            ttk.Label(frm, text="textures per second, 0 = still, minus = other way", **dim).grid(
                row=r, column=2, columnspan=2, sticky="w", padx=(6, 0))
            r += 1
        v["sheet"] = tk.BooleanVar(value=old["sheet"])
        ttk.Checkbutton(frm, text="Play a picture sheet (like the menu skull)", variable=v["sheet"]).grid(
            row=r, column=0, columnspan=4, sticky="w")
        r += 1
        bar = ttk.Frame(frm)
        bar.grid(row=r, column=0, columnspan=4, sticky="w", padx=(20, 0))
        for key, label in (("rows", "Rows"), ("cols", "Columns"), ("secs", "Seconds for one round")):
            v[key] = tk.StringVar(value="%g" % old[key])
            ttk.Label(bar, text=label).pack(side="left", padx=(0, 4))
            self._nt_entry(bar, v[key], THEME, 5).pack(side="left", padx=(0, 10))
        r += 1
        fit = tk.BooleanVar(value=True)
        actor = tk.BooleanVar(value=True)
        if has_static:
            ttk.Checkbutton(frm, text="Show one picture of the sheet on the object", variable=fit).grid(
                row=r, column=0, columnspan=4, sticky="w", padx=(20, 0))
            ttk.Checkbutton(frm, text="Turn it into an actor when it needs to be one", variable=actor).grid(
                row=r + 1, column=0, columnspan=4, sticky="w")
            ttk.Label(frm, text="Facing and moving textures work only on actors, not on normal objects.\n"
                                "See-through and the invisible walls are used only on actors in the\n"
                                "game's own levels, so test those on a normal object first.", **dim).grid(
                                    row=r + 2, column=0, columnspan=4, sticky="w", padx=(20, 0))
            r += 3
        head("NAME IN THE GAME")
        nv = tk.StringVar(value=start_name)
        ent = self._nt_entry(frm, nv, THEME, 56)
        ent.grid(row=r, column=0, columnspan=4, sticky="we")
        r += 1
        note = ttk.Label(frm, text="", **dim)
        note.grid(row=r, column=0, columnspan=4, sticky="w")
        r += 1
        state = dict(auto=start_name)

        def read():
            def num(key, label, lo=None):
                try:
                    x = float(v[key].get().strip().replace(",", ".") or 0)
                except ValueError:
                    raise ValueError("%s must be a number." % label)
                if lo is not None and x < lo:
                    raise ValueError("%s must be at least %g." % (label, lo))
                return x
            sheet = bool(v["sheet"].get())
            return dict(look={t: bool(b.get()) for t, b in v["look"].items()}, stop=v["stop"].get(),
                        faces=names_f[v["faces"].get()], see=int(v["see"].get()), blend=names_b[v["blend"].get()],
                        glow=old["glow"], slide_u=num("slide_u", "Slide sideways"),
                        slide_v=num("slide_v", "Slide up / down"), sheet=sheet,
                        rows=int(num("rows", "Rows", 1 if sheet else None)),
                        cols=int(num("cols", "Columns", 1 if sheet else None)),
                        secs=num("secs", "Seconds", 0.01 if sheet else None))

        def sync(*_a):
            try:
                new = read()
            except (ValueError, tk.TclError) as ex:
                note.configure(text=str(ex), foreground=THEME["warn"])
                return
            state["auto"] = write_look(start_name, old, new)
            nv.set(state["auto"])
            note.configure(text="%d of %d letters. You can also type here by hand." % (len(nv.get()), NAME_MAX),
                           foreground=THEME["warn"] if len(nv.get()) > NAME_MAX else THEME["fg_dim"])

        for x in list(v["look"].values()) + [v[k] for k in v if k != "look"]:
            x.trace_add("write", sync)
        sync()

        def ok(_e=None):
            try:
                new = read()
                typed = nv.get().strip()
                if not typed:
                    raise ValueError("The name cannot be empty.")
                hand = typed if typed != state["auto"] else None
                if hand is not None:
                    new_h = read_look(hand)
                    for k in ("slide_u", "slide_v", "sheet", "rows", "cols", "secs"):
                        new[k] = new_h[k]
                live = [e for e in targets if any(e is x for x in (
                    self.doc.objects if isinstance(e, core.EdObject) else self.doc.actor_meshes))]
                if not live:
                    raise ValueError("The object is gone. Close this window and select again.")
                self.flags_apply(live, old, new, bool(fit.get()), bool(actor.get()), hand)
            except ValueError as ex:
                messagebox.showerror("Object flags", str(ex), parent=win)
                return
            win.destroy()
        self._nt_buttons(frm, r, (("Cancel", win.destroy), ("Apply", ok)))
        win.bind("<Return>", ok)
        win.fl = dict(v=v, name=nv, fit=fit, actor=actor, ok=ok)
        return win
