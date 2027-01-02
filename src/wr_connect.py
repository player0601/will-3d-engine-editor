import os
import re
import tkinter as tk
from tkinter import ttk

import wr_domtype as DT
import wr_lgedit_core as core
import wr_maker as M
import wr_ownmsg as OM
import wr_sound as SND

SKY = -1e9
FRAME = "at one frame of its animation"
SCENE = "at one frame of the cutscene"
SCENE_END = "the cutscene ends"
TEXT_LINE = re.compile(r'^\s*([A-Za-z_][\w]*)\s+"(.*)"')
EVENT = re.compile(r"^ON_(ACTIVATE|DEACTIVATE|START|STOP|ACTION|COMPLETE|LOCK_CMD|UNLOCK_CMD|LOCK|UNLOCK)(?:_(\d+))?$", re.I)


def texts(app):
    seen, out = set(), []
    places = [getattr(app.doc, "source_path", None)] + list((getattr(app, "game_dirs", None) or {}).values())
    for p in places:
        for _ in range(4):
            p = os.path.dirname(p) if p else ""
            f = os.path.join(p, "texts", "strings.str") if p else ""
            if f and f not in seen:
                seen.add(f)
                if os.path.isfile(f):
                    with open(f, "rb") as h:
                        raw = h.read()
                    try:
                        t = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-16-le")
                    except UnicodeDecodeError:
                        t = raw.decode("latin-1")
                    for ln in t.splitlines():
                        m = TEXT_LINE.match(ln)
                        if m:
                            out.append((m.group(1), m.group(2)))
                    if out:
                        return sorted(out, key=lambda x: (not x[0].startswith("MY_"), not x[0].startswith("LIN_"), x[0].lower()))
    return out


def blocks(script):
    out = []
    for name, kv in SND.sections(script or ""):
        if name.startswith("ON_") and kv.get("cmd"):
            names = []
            while kv.get("objname_%d" % len(names) if names else "objname"):
                names.append(kv["objname_%d" % len(names) if names else "objname"])
            out.append((name, kv, names))
        elif name.startswith("FRAME_"):
            k = 0
            while kv.get(_pre(k).lower() + "cmd"):
                p = _pre(k).lower()
                sub = {a[len(p):]: v for a, v in kv.items() if a.startswith(p)}
                out.append(("%s %d" % (name, k), sub, [v for a, v in sub.items() if a.startswith("objname")]))
                k += 1
    return out


def _pre(k):
    return "command_%d_" % k if k else "command_"


def remove_block(script, name):
    lines, keep, out = (script or "").replace("\r\n", "\n").split("\n"), True, []
    scene = re.match(r"^(FRAME_\w+) (\d+)$", name)
    if scene:
        sec, n, here = scene.group(1), int(scene.group(2)), ""
        for ln in lines:
            m = re.match(r"^\s*\[\s*([^\]]+?)\s*\]", ln)
            here = m.group(1).upper() if m else here
            k = re.match(r"^\s*command_(?:(\d+)_)?(.*)$", ln, re.I)
            if here == sec and k:
                at = int(k.group(1) or 0)
                if at == n:
                    continue
                if at > n:
                    ln = _pre(at - 1) + k.group(2)
            out.append(ln)
        return "\n".join(out)
    gone = False
    for ln in lines:
        m = re.match(r"^\s*\[\s*([^\]]+?)\s*\]", ln)
        if m:
            keep = gone or m.group(1).upper() != name
            gone = gone or not keep
            e, d = EVENT.match(m.group(1)), EVENT.match(name)
            if keep and e and d and e.group(1).upper() == d.group(1).upper() and int(e.group(2) or 0) > int(d.group(2) or 0):
                k = int(e.group(2)) - 1
                ln = "[ON_%s%s]" % (e.group(1).upper(), "_%d" % k if k else "")
        if keep:
            out.append(ln)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip() + "\n"


def say(name, kv, names, labels):
    ev = re.sub(r"_\d+$", "", name) if EVENT.match(name) else name
    when = labels.get(ev, ev.replace("FRAME_", "frame ") if ev.startswith("FRAME_") else ev)
    fr = re.match(r'^ON_ACTION_FRAME(?:_"([^"]*)")?(?:_0*(\d+))?$', name)
    if fr:
        when = "at %s of %s" % ("frame " + fr.group(2) if fr.group(2) else "every marked frame", fr.group(1) or "any animation")
    who = ", ".join(names[:4]) + (" and %d more" % (len(names) - 4) if len(names) > 4 else "")
    if (kv.get("ispartialname") or "").lower() in ("yes", "1", "true"):
        who = "everything starting with " + who
    arg = next((v for k, v in kv.items() if k.startswith("s1_")), "")
    late = ", after %s s" % kv["delay"] if kv.get("delay") and SND._num(kv, "delay") > 0 else ""
    return "%s:  %s%s  \u2192  %s%s" % (when, kv["cmd"], " " + arg if arg else "", who or "(nothing)", late)


class ConnectWindow(tk.Toplevel):

    def __init__(self, app, src):
        from wr_lgedit import THEME
        super().__init__(app.root)
        self.app, self.src, self.T = app, src, THEME
        self.title("Connect %s" % src.name)
        self.configure(bg=THEME["bg_panel"])
        self.transient(app.root)
        self.resizable(False, True)
        f = self.f = ttk.Frame(self)
        f.pack(padx=12, pady=10, fill="both", expand=True)
        f.columnconfigure(1, weight=1)
        self.events = M.events(app.doc, src)
        self.labels = {}
        for text, on, _off in self.events:
            self.labels.setdefault(on, text)
        self.v = {k: tk.StringVar(value=d) for k, d in (
            ("event", self.events[0][0]), ("seq", ""), ("frame", "1"), ("find", ""), ("does", ""), ("text", ""), ("secs", ""),
            ("count", "3"), ("locks", "1"), ("wait", "0"), ("prefix", ""), ("cond", ""), ("times", ""))}
        self.only, self.many = tk.BooleanVar(value=False), tk.BooleanVar(value=False)
        self.rows, r = {}, 0
        r = self.line(r, "event", "When", ttk.Combobox(f, textvariable=self.v["event"], state="readonly", width=52,
                                                       values=[e[0] for e in self.events]))
        self.seqs = [] if isinstance(src, (core.EdObject, core.EdNode)) else M.sequences_of(app.doc, src)
        self.v["seq"].set(self.seqs[0] if self.seqs else "")
        r = self.line(r, "seq", "Animation", ttk.Combobox(f, textvariable=self.v["seq"], state="readonly", values=self.seqs))
        r = self.line(r, "frame", "Frame", ttk.Entry(f, textvariable=self.v["frame"], width=10), False)
        r = self.line(r, "find", "Find", ttk.Entry(f, textvariable=self.v["find"]))
        box = ttk.Frame(f)
        self.list = tk.Listbox(box, height=10, selectmode="extended", exportselection=False, bg=THEME["bg_field"],
                               fg=THEME["fg_text"], font=THEME["font_small"], activestyle="none")
        bar = ttk.Scrollbar(box, command=self.list.yview)
        self.list.configure(yscrollcommand=bar.set)
        self.list.pack(side="left", fill="both", expand=True)
        bar.pack(side="left", fill="y")
        r = self.line(r, "list", "Works on\n(Ctrl or Shift\nfor several)", box)
        f.rowconfigure(r - 1, weight=1)
        self.does = ttk.Combobox(f, textvariable=self.v["does"], state="readonly")
        r = self.line(r, "does", "What it does", self.does)
        self.texts = texts(app)
        self.text = ttk.Combobox(f, textvariable=self.v["text"], postcommand=self.fill_texts)
        r = self.line(r, "text", "Text", self.text)
        r = self.line(r, "secs", "Seconds on screen", ttk.Entry(f, textvariable=self.v["secs"], width=10), False)
        r = self.line(r, "count", "How many", ttk.Entry(f, textvariable=self.v["count"], width=10), False)
        r = self.line(r, "locks", "Unlocks it needs", ttk.Entry(f, textvariable=self.v["locks"], width=10), False)
        r = self.line(r, "wait", "After (seconds)", ttk.Entry(f, textvariable=self.v["wait"], width=10), False)
        r = self.line(r, "times", "Runs at most (times)", ttk.Entry(f, textvariable=self.v["times"], width=10), False)
        r = self.line(r, "cond", "Only with locks left", ttk.Entry(f, textvariable=self.v["cond"], width=10), False)
        pre = ttk.Frame(f)
        ttk.Checkbutton(pre, text="Everything whose name starts with", variable=self.many, command=self.common).pack(side="left")
        ttk.Entry(pre, textvariable=self.v["prefix"], width=18).pack(side="left", padx=(6, 0))
        r = self.line(r, "prefix", "", pre)
        r = self.line(r, "only", "", ttk.Checkbutton(f, text="Only this: remove what it did before", variable=self.only))
        b = ttk.Frame(f)
        b.grid(row=r, column=0, columnspan=2, sticky="e", pady=(8, 4))
        ttk.Button(b, text="Connect", command=self.go).pack(side="left", padx=(0, 6))
        ttk.Button(b, text="Close", command=self.destroy).pack(side="left")
        r += 1
        self.note = ttk.Label(f, text="", foreground=THEME["fg_dim"], wraplength=470, justify="left")
        self.note.grid(row=r, column=0, columnspan=2, sticky="w")
        r += 1
        ttk.Label(f, text="What it starts now").grid(row=r, column=0, columnspan=2, sticky="w", pady=(6, 0))
        r += 1
        self.now = tk.Listbox(f, height=5, exportselection=False, bg=THEME["bg_field"], fg=THEME["fg_text"],
                              font=THEME["font_small"], activestyle="none")
        self.now.grid(row=r, column=0, columnspan=2, sticky="nsew")
        r += 1
        ttk.Button(f, text="Remove the marked one", command=self.drop).grid(row=r, column=0, columnspan=2, sticky="w",
                                                                         pady=(4, 0))
        self.list.bind("<<ListboxSelect>>", lambda _e: self.picked())
        self.v["find"].trace_add("write", lambda *_a: self.fill())
        self.v["event"].trace_add("write", lambda *_a: self.show())
        self.v["does"].trace_add("write", lambda *_a: self.show())
        self.bind("<Escape>", lambda _e: self.destroy())
        self.names, self.marked = [], []
        self.fill()
        self.fill_now()
        self.link_vars = dict(self.v, only=self.only, many=self.many, go=self.go, choose=self.choose)

    def line(self, r, key, label, w, wide=True):
        a = ttk.Label(self.f, text=label)
        a.grid(row=r, column=0, sticky="nw", pady=2, padx=(0, 10))
        w.grid(row=r, column=1, sticky="nsew" if wide else "w", pady=2)
        self.rows[key] = (a, w)
        return r + 1

    def fill(self):
        want = self.v["find"].get().strip().lower()
        self.names = [t for t in M.targets(self.app.doc, self.src, True)
                      if not want or want in t[0].lower() or want in t[1].lower()]
        self.list.delete(0, "end")
        for n, what in self.names:
            self.list.insert("end", "%s   (%s)" % (n, what))
        for i, (n, _w) in enumerate(self.names):
            if n in self.marked:
                self.list.selection_set(i)
        if want and self.names and not self.list.curselection():
            self.list.selection_set(0)
        self.picked()

    def choose(self, names):
        self.v["find"].set("")
        self.marked = list(names)
        self.fill()

    def picked(self):
        self.marked = [self.names[i][0] for i in self.list.curselection()]
        sets = [[x[0] for x in M.effects(self.app.doc, M.find(self.app.doc, n), True)] for n in self.marked]
        got = [x for x in sets[0] if all(x in s for s in sets)] if sets else []
        self.does.configure(values=got)
        if self.v["does"].get() not in got:
            self.v["does"].set(got[0] if got else "")
        have = [M.locks_of(self.app.doc, M.find(self.app.doc, n)) for n in self.marked]
        self.v["locks"].set("%d" % max([1] + have))
        if self.many.get():
            self.common()
        self.show()

    def common(self):
        if self.many.get():
            self.v["prefix"].set(os.path.commonprefix(self.marked).rstrip("0123456789") if self.marked else "")

    def pick(self):
        if not self.marked:
            return None
        e = M.find(self.app.doc, self.marked[0])
        return next((x for x in M.effects(self.app.doc, e, True) if x[0] == self.v["does"].get()), None)

    def show(self):
        ev, p = self.v["event"].get(), self.pick()
        cmds = [c[0] for c in p[1]] if p else []
        want = {"seq": ev == FRAME, "frame": ev in (FRAME, SCENE), "text": "SHOW" in cmds, "secs": "SHOW" in cmds,
                "count": "SPAWN" in cmds, "locks": bool(p) and p[3] == "lock", "only": not ev.startswith("the cutscene")
                and ev != SCENE}
        for key, on in want.items():
            for w in self.rows[key]:
                w.grid() if on else w.grid_remove()
        note = ""
        if want["locks"]:
            note = "It stays shut off until that many things have unlocked it."
        elif "SHOW" in cmds and not self.texts:
            note = "The game's texts were not found. Open a level inside a game folder, or type the text's id."
        elif "SHOW" in cmds:
            note = "Pick a line of the game, or type your own text. The game speaks a line if a sound has its name. Not shown in co-op."
        self.note.configure(text=note)

    def fill_texts(self):
        want = self.v["text"].get().split("   ")[0].strip().lower()
        got = [t for t in self.texts if want in t[0].lower() or want in t[1].lower()] or self.texts
        self.text.configure(values=["%s   %s" % (a, b[:70]) for a, b in got[:400]])

    def fill_now(self):
        self.have = blocks(M.sheet_of(self.app.doc, self.src))
        self.now.delete(0, "end")
        for name, kv, names in self.have:
            self.now.insert("end", say(name, kv, names, self.labels))

    def changed(self):
        app = self.app
        app.build_inspector()
        app.vp.request_redraw()
        self.fill_now()

    def drop(self):
        got = self.now.curselection()
        if not got:
            return
        app = self.app
        app.push_undo("disconnect")
        s = remove_block(M.sheet_of(app.doc, self.src), self.have[got[0]][0])
        M.set_sheet(app.doc, self.src, s)
        self.changed()

    def number(self, key, default=None):
        try:
            return float(self.v[key].get().strip().replace(",", "."))
        except ValueError:
            return default

    def go(self):
        app, p = self.app, self.pick()
        if p is None:
            self.note.configure(text="Choose what it works on first.")
            return None
        cmds = [c[0] for c in p[1]]
        text = self.v["text"].get().split("   ")[0].strip()
        if "SHOW" in cmds and not text:
            self.note.configure(text="Choose the text first.")
            return None
        if "SHOW" in cmds and OM.looks_typed(text, dict(self.texts)):
            try:
                text = OM.save(app, self.v["text"].get())
            except (OSError, ValueError) as ex:
                self.note.configure(text=str(ex))
                return None
            self.texts = texts(app)
            self.v["text"].set(text)
        prefix = self.v["prefix"].get().strip() if self.many.get() else None
        ev = self.v["event"].get()
        _t, on, off = next(e for e in self.events if e[0] == ev)
        n = max(1, int(self.number("frame", 1)))
        if ev == FRAME:
            on = 'ON_ACTION_FRAME_"%s"_%d' % (self.v["seq"].get(), n)
        elif ev == SCENE:
            on = "FRAME_%d" % max(0, int(self.number("frame", 0)))
        extra = []
        if "SHOW" in cmds:
            extra.append('s1_id = "%s"' % text)
            if self.number("secs"):
                extra.append("f1_time = %g" % self.number("secs"))
        if "SPAWN" in cmds:
            extra.append("i1_n = %d" % max(1, int(self.number("count", 1))))
        cond, times = self.number("cond"), self.number("times")
        app.push_undo("connect")
        did = M.link(app.doc, self.src, list(self.marked), p[0], max(0.0, self.number("wait", 0.0)), self.only.get(),
                     event=(on, off), prefix=prefix or None, locks=max(1, int(self.number("locks", 1))), extra=extra,
                     cond=None if cond is None else int(cond), times=int(times) if times else None)
        self.only.set(False)
        self.changed()
        app.log("%s: when %s it %s: %s." % (self.src.name, ev, did, "everything starting with " + prefix if prefix
                                           else ", ".join(self.marked)))
        lost = "SHOW" in cmds and self.texts and text not in dict(self.texts)
        self.note.configure(text="Connected, but the game has no text called %s in its strings.str." % text if lost
                            else "Connected. Choose something else to add more.")
        return did


class WaveWindow(tk.Toplevel):

    MOST = 10

    def __init__(self, app, wave=None):
        from wr_domdraw import ENEMIES
        from wr_lgedit import THEME
        super().__init__(app.root)
        self.app, self.wave, self.enemies = app, wave, ENEMIES
        self.title("Mixed enemy wave")
        self.configure(bg=THEME["bg_panel"])
        self.transient(app.root)
        self.resizable(False, False)
        f = self.f = ttk.Frame(self)
        f.pack(padx=12, pady=10)
        ttk.Label(f, text="Several kinds of enemies that come mixed, chosen by chance. Select the domain or the floor "
                          "where they should appear first.", wraplength=460, justify="left",
                  foreground=THEME["fg_dim"]).grid(row=0, column=0, columnspan=5, sticky="w", pady=(0, 6))
        for c, t in enumerate(("Enemy", "How many", "Kills to finish", "How often")):
            ttk.Label(f, text=t).grid(row=1, column=c, sticky="w", padx=(0, 8))
        self.lines = []
        for who, n, often in (("ai_skel_sword", 6, 10), ("ai_satyr_sniper", 3, 5)):
            self.add(who, n, often)
        self.pause, self.once, self.locked = tk.StringVar(value="1"), tk.StringVar(value="4"), tk.BooleanVar(value=False)
        g = ttk.Frame(f)
        g.grid(row=20, column=0, columnspan=5, sticky="w", pady=(8, 0))
        ttk.Label(g, text="Seconds between two of a kind").pack(side="left")
        ttk.Entry(g, textvariable=self.pause, width=6).pack(side="left", padx=(6, 14))
        ttk.Label(g, text="Of a kind at once").pack(side="left")
        ttk.Entry(g, textvariable=self.once, width=6).pack(side="left", padx=6)
        ttk.Checkbutton(f, text="Waits until something unlocks it", variable=self.locked).grid(
            row=21, column=0, columnspan=5, sticky="w", pady=(6, 0))
        self.note = ttk.Label(f, text="", foreground=THEME["fg_dim"], wraplength=460, justify="left")
        self.note.grid(row=22, column=0, columnspan=5, sticky="w", pady=(6, 0))
        b = ttk.Frame(f)
        b.grid(row=23, column=0, columnspan=5, sticky="w", pady=(8, 0))
        ttk.Button(b, text="One more kind", command=self.more).pack(side="left")
        ttk.Button(b, text="Make the wave", command=self.make).pack(side="left", padx=6)
        ttk.Button(b, text="Close", command=self.destroy).pack(side="left")
        self.bind("<Escape>", lambda _e: self.destroy())

    def add(self, who, n, often):
        r = 2 + len(self.lines)
        v = [tk.StringVar(value=str(x)) for x in (who, n, n, often)]
        w = [ttk.Combobox(self.f, textvariable=v[0], values=sorted(set(self.enemies) | {"ai_satyr_sniper"}), width=22)]
        w += [ttk.Entry(self.f, textvariable=x, width=10) for x in v[1:]]
        for c, x in enumerate(w):
            x.grid(row=r, column=c, sticky="w", padx=(0, 8), pady=1)
        self.lines.append(v)

    def more(self):
        if len(self.lines) < self.MOST:
            self.add("ai_rat", 4, 10)
        else:
            self.note.configure(text="The game allows ten kinds in one wave.")

    def place(self):
        for e in self.app.selected_entities():
            if isinstance(e, core.EdObject) and e.verts:
                return e
        return None

    def make(self):
        spot = self.place()
        if spot is None:
            self.note.configure(text="Select the domain or the floor where they should appear.")
            return None
        rows = []
        for who, n, kills, often in ([x.get().strip() for x in v] for v in self.lines):
            try:
                n, often = int(float(n)), float(often.replace(",", "."))
                kills = min(n, int(float(kills)))
            except ValueError:
                continue
            if who and n > 0:
                rows.append((who, n, max(1, kills), max(0.1, often)))
        if not rows:
            self.note.configure(text="Give at least one enemy and a number.")
            return None
        try:
            pause, once = float(self.pause.get().replace(",", ".")), max(1, int(float(self.once.get())))
        except ValueError:
            pause, once = 1.0, 4
        app = self.app
        app.push_undo("make a wave")
        node = make_wave(app.doc, spot, rows, pause, once, self.locked.get())
        app.vp.invalidate_display_lists()
        app.refresh_tree()
        app.select_entity(node)
        app.vp.request_redraw()
        app.log("Made the wave %s with %d kinds. Use Connect on it for what happens when all are dead.%s" % (
            node.name, len(rows), " Something has to unlock it." if self.locked.get() else ""))
        self.note.configure(text="Made %s. The enemies come when the player walks into its area." % node.name)
        return node


def make_wave(doc, spot, rows, pause=1.0, once=4, locked=False):
    import wr_scenenodes as SN
    lo, hi = spot.bbox()
    height = 16.0
    if spot.is_domain:
        m = re.search(r"(?im)^\s*height\s*=\s*([-\d.]+)", spot.script or "")
        height = float(m.group(1)) if m else height
    y = lo[1] if spot.is_domain else hi[1] + 0.05
    k = 1
    while any("&eio_aiw_%d" % k == n.name for n in doc.nodes):
        k += 1
    node = core.EdNode("&eio_aiw_%d" % k, "[IACTIVE]\nnmbLocks = %d\n" % (1 if locked else 0))
    doc.nodes.append(node)
    for who, n, kills, often in rows:
        o = doc.add_domain_quad("&dom_ai_w%d_%s" % (k, who.replace("ai_", "", 1)), lo[0], hi[0], lo[2], hi[2], y=y,
                                script="[DOMAIN]\nheight = %g\n\n[AI_SPAWN]\noppClass = \"%s\"\nnSpawn = %d\n"
                                       "nMaxSimultSame = %d\ntimeOppSpawn = %g\nnKillComplete = %d\nratio = %g\n"
                                       "distrib = \"even\"\n" % (height, who, n, once, pause, kills, often))
        o.parent_name = node.name
    SN.place_nodes(doc)
    doc.mark_geometry_dirty()
    doc.dirty = True
    return node
