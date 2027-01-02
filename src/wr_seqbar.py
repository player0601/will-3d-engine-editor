import tkinter as tk
from tkinter import ttk

LANE = 15
MOST = 4
PAIRS = ({"OPEN", "CLOSE"}, {"PUSH", "POP"})


def lanes(seqs):
    ends, out = [], []
    for s in seqs:
        a, b = min(s.start, s.end), max(s.start, s.end)
        k = next((i for i, e in enumerate(ends) if a >= e - 1e-6), None)
        if k is None:
            k = len(ends)
            ends.append(b)
        ends[k] = b
        out.append(k)
    return out


def set_range(seqs, s, start, end, follow=True):
    twin = [t for t in seqs if follow and {t.name.upper(), s.name.upper()} in PAIRS and t.start == s.end and t.end == s.start and s.start != s.end]
    for t, a, b in [(s, start, end)] + [(t, end, start) for t in twin]:
        rate = abs(t.end - t.start) / t.duration_ms if t.duration_ms > 0 else 0.0
        t.start, t.end = float(a), float(b)
        t.span = abs(t.end - t.start)
        if t.span > 0:
            t.duration_ms = t.span / rate if rate > 0 else t.span / 30.0 * 1000.0
    return twin


def free_name(seqs, base="ANIM"):
    have, n, got = {s.name.upper() for s in seqs}, 1, base
    while got.upper() in have:
        n += 1
        got = "%s_%d" % (base, n)
    return got


def label(s):
    return "%-10s %g \u2192 %g   %.2f s" % (s.name, s.start, s.end, s.duration_ms / 1000.0)


class SequencePanel(ttk.Frame):

    def __init__(self, master, win, theme, menu):
        super().__init__(master)
        self.w, self.T, self.busy = win, theme, False
        head = ttk.Frame(self)
        head.pack(fill="x", pady=(8, 0))
        ttk.Label(head, text="Sequences  (click one to edit it)", font=theme["font_small"]).pack(side="left")
        menu(head).pack(side="right")
        box = ttk.Frame(self)
        box.pack(fill="x")
        self.list = tk.Listbox(box, width=34, height=5, bg=theme["bg_field"], fg=theme["fg_text"],
                               selectbackground=theme["accent"], exportselection=False, font=theme["font_small"])
        bar = ttk.Scrollbar(box, command=self.list.yview)
        self.list.configure(yscrollcommand=bar.set)
        self.list.pack(side="left", fill="x", expand=True)
        bar.pack(side="left", fill="y")
        self.list.bind("<<ListboxSelect>>", lambda _e: self.picked())
        self.list.bind("<Double-Button-1>", lambda _e: self.w.toggle_play())
        self.list.bind("<Delete>", lambda _e: self.w.del_seq())
        g = ttk.Frame(self)
        g.pack(fill="x", pady=(4, 0))
        g.columnconfigure(1, weight=1)
        self.v, self.e = {}, {}
        for r, (k, t) in enumerate((("name", "Name"), ("start", "From frame"), ("end", "To frame"), ("secs", "Seconds"))):
            ttk.Label(g, text=t).grid(row=r, column=0, sticky="w", padx=(0, 6))
            self.v[k] = tk.StringVar()
            x = self.e[k] = tk.Entry(g, textvariable=self.v[k], width=12, bg=theme["bg_field"], fg=theme["fg_text"],
                                     insertbackground=theme["fg_text"], disabledbackground=theme["bg_panel"])
            x.grid(row=r, column=1, sticky="we", pady=1)
            x.bind("<Return>", lambda _e: (self.commit(), self.w.win.focus_set()))
            x.bind("<FocusOut>", lambda _e: self.commit())
            if k in ("start", "end"):
                ttk.Button(g, text="= here", width=7, command=lambda k=k: self.here(k)).grid(row=r, column=2, padx=(4, 0))
        ttk.Button(g, text="Swap", width=7, command=self.swap).grid(row=3, column=2, padx=(4, 0))
        b = ttk.Frame(self)
        b.pack(fill="x", pady=(4, 0))
        for t, c in (("New", self.w.add_seq), ("Copy", self.copy), ("Delete", self.w.del_seq)):
            ttk.Button(b, text=t, width=8, command=c).pack(side="left", padx=(0, 4))

    def seqs(self):
        return self.w.rig.anim.sequences if self.w.rig else []

    def fill(self):
        rows, cur = self.seqs(), self.w.cur_seq()
        self.list.delete(0, "end")
        self.list.insert("end", "All keys" if rows else "None yet: the game plays nothing")
        for s in rows:
            self.list.insert("end", label(s) + ("   backwards" if s.reversed else ""))
        i = next((n + 1 for n, s in enumerate(rows) if s is cur), 0)
        self.list.selection_set(i)
        self.list.see(i)
        self.fields()

    def fields(self):
        s = self.w.cur_seq()
        vals = {"name": s.name, "start": "%g" % round(s.start, 3), "end": "%g" % round(s.end, 3),
                "secs": "%g" % round(s.duration_ms / 1000.0, 3)} if s else {}
        self.busy = True
        for k, v in self.v.items():
            v.set(vals.get(k, ""))
            self.e[k].configure(state="normal" if s else "disabled")
        self.busy = False

    def picked(self):
        at = self.list.curselection()
        if at:
            rows = self.seqs()
            self.w.pick_seq(rows[at[0] - 1] if 0 < at[0] <= len(rows) else None)

    def commit(self):
        s = self.w.cur_seq()
        if s is None or self.busy:
            return
        name = self.v["name"].get().strip().upper().replace(" ", "_")
        try:
            a, b, secs = (float(self.v[k].get().replace(",", ".")) for k in ("start", "end", "secs"))
        except ValueError:
            self.w.log("Frames and seconds are numbers.")
            return self.fields()
        if (name, a, b, secs) == (s.name, round(s.start, 3), round(s.end, 3), round(s.duration_ms / 1000.0, 3)):
            return
        if not name or any(t is not s and t.name.upper() == name for t in self.seqs()):
            self.w.log("There is a sequence called %s already." % name if name else "A sequence needs a name.")
            return self.fields()
        if a == b or secs <= 0:
            self.w.log("From and To must differ, and it needs some time.")
            return self.fields()
        said = ""
        if name != s.name:
            old, s.name = s.name, name
            n = self.used(old)
            said = "Renamed. %d script(s) still say %s: change them too." % (n, old) if n else ""
        typed = secs != round(s.duration_ms / 1000.0, 3)
        if (a, b) != (round(s.start, 3), round(s.end, 3)):
            said = self.ranged(s, a, b) or said
        if typed:
            s.duration_ms = secs * 1000.0
        self.w.seq_changed(said)

    def used(self, name):
        doc, n = self.w.app.doc, 0
        for e in list(doc.snias) + list(doc.objects) + list(getattr(doc, "nodes", None) or []):
            t = (getattr(e, "script", "") or "")
            n += self.w.rig.name in t and '"%s"' % name in t
        return n

    def ranged(self, s, a, b):
        twin = set_range(self.seqs(), s, a, b)
        return "%s went along, it plays the same frames backwards." % ", ".join(t.name for t in twin) if twin else ""

    def here(self, k):
        s = self.w.cur_seq()
        if s is None:
            self.w.log("Click a sequence first.")
            return
        f = float(round(self.w.frame))
        a, b = (f, s.end) if k == "start" else (s.start, f)
        if a == b:
            self.w.log("From and To must differ. Click another frame on the ruler first.")
            return
        self.w.seq_changed(self.ranged(s, a, b))

    def swap(self):
        s = self.w.cur_seq()
        if s is not None:
            s.start, s.end = s.end, s.start
            self.w.seq_changed("%s plays %s now." % (s.name, "backwards" if s.reversed else "forwards"))

    def copy(self):
        s = self.w.cur_seq()
        if s is None:
            self.w.log("Click a sequence first.")
            return
        t = self.w.rig.anim.add_sequence(free_name(self.seqs(), s.name), s.start, s.end, s.duration_ms, s.action_frame)
        self.w.pick_seq(t)
        self.w.seq_changed("Made %s." % t.name)