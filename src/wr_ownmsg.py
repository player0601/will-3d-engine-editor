import os
import re
import shutil
import tkinter as tk
from tkinter import ttk

PREFIX = "MY_"
MOST = 200
HEAD = "; my own messages (level editor)"
BACKUP = "strings_before_editor.str"
LINE = re.compile(r'^[ \t]*([^\s;"]+)[ \t]+"((?:[^"\\]|\\.)*)"', re.M)
ID = re.compile(r"^[A-Za-z]+_[A-Za-z0-9_]+$")


def read(path):
    with open(path, "rb") as fh:
        raw = fh.read()
    if raw[:2] != b"\xff\xfe":
        raise ValueError("%s is not a text file the game can read." % path)
    return raw[2:].decode("utf-16-le")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(b"\xff\xfe" + text.encode("utf-16-le"))
    os.replace(tmp, path)


def plain(s):
    return s.replace("\\n", "\n").replace('\\"', '"')


def coded(s):
    s = re.sub(r"[ \t]+", " ", s.strip().replace("\r", "").replace("\\", "/"))
    return s.replace('"', '\\"').replace("\n", "\\n")


def entries(text):
    return [(m.group(1), plain(m.group(2))) for m in LINE.finditer(text)]


def is_own(ident):
    return ident.startswith(PREFIX)


def game_file(app):
    root = getattr(app, "game_root", None)
    if root:
        import wr_gamedir as G
        p = os.path.join(G.subdir(root, "texts") or os.path.join(root, "texts"), "strings.str")
        if os.path.isfile(p):
            return p
    return None


def project_file(app):
    d = app.pj_dir()
    return os.path.join(d, "texts", "strings.str") if d else None


def source(app):
    p = project_file(app)
    return p if p and os.path.isfile(p) else game_file(app)


def own(app):
    p = source(app)
    return [x for x in entries(read(p)) if is_own(x[0])] if p else []


def new_id(text, taken):
    words = re.findall(r"[a-z0-9]+", text.lower())
    base = (PREFIX + "_".join(words))[:36].rstrip("_") if words else PREFIX + "message"
    got, n, low = base, 1, {t.lower() for t in taken}
    while got.lower() in low:
        n += 1
        got = "%s_%d" % (base, n)
    return got


def put(text, ident, message):
    line = '%s\t"%s"' % (ident, coded(message))
    for m in LINE.finditer(text):
        if m.group(1) == ident:
            return text[:m.start()] + line + text[m.end():]
    if HEAD not in text:
        text = text.rstrip("\r\n") + "\r\n\r\n" + HEAD + "\r\n"
    return text.rstrip("\r\n") + "\r\n" + line + "\r\n"


def save(app, message, ident=None):
    message = message.strip()
    if not message:
        raise ValueError("Type the message first.")
    if len(message) > MOST:
        raise ValueError("That is %d letters. The game shows at most %d." % (len(message), MOST))
    src = source(app)
    if not src:
        raise ValueError("Set the game folder first (Game > Set game folder), so the editor finds texts\\strings.str.")
    dst = project_file(app) or src
    text = read(src)
    have = entries(text)
    if ident is None:
        want = plain(coded(message))
        ident = next((i for i, t in have if is_own(i) and t == want), None) or new_id(message, [i for i, _t in have])
    new = put(text, ident, message)
    if new != text or not os.path.isfile(dst):
        keep = os.path.join(os.path.dirname(dst), BACKUP)
        if os.path.isfile(dst) and dst != project_file(app) and not os.path.exists(keep):
            shutil.copy2(dst, keep)
        write(dst, new)
    return ident


def refresh(project, game):
    mine = os.path.join(project, "texts", "strings.str")
    if not os.path.isfile(mine) or not game:
        return
    old, text = read(mine), read(game)
    for ident, message in entries(old):
        if is_own(ident):
            text = put(text, ident, message)
    if text != old and entries(text) != entries(old):
        write(mine, text)


def looks_typed(s, known):
    return bool(s.strip()) and s.strip() not in known and not ID.match(s.strip())


def set_domain_text(script, ident):
    s = script or ""
    sec = re.search(r"(?im)^[ \t]*\[DOM_MSG\][^\n]*$", s)
    if not sec:
        return s.rstrip() + '\n\n[DOM_MSG]\nmsg = "%s"\nisShowOnce = Yes\n' % ident
    end = re.search(r"(?m)^[ \t]*\[", s[sec.end():])
    stop = sec.end() + end.start() if end else len(s)
    part = s[sec.end():stop]
    line = 'msg = "%s"' % ident
    new, n = re.subn(r"(?im)^[ \t]*msg[ \t]*=[^\r\n]*", lambda _m: line, part, count=1)
    return s[:sec.end()] + (new if n else "\n" + line + part) + s[stop:]


class MessageWindow(tk.Toplevel):

    def __init__(self, app):
        from wr_lgedit import THEME
        super().__init__(app.root)
        self.app, self.ident = app, None
        self.title("My own messages")
        self.configure(bg=THEME["bg_panel"])
        self.transient(app.root)
        f = ttk.Frame(self)
        f.pack(padx=12, pady=10, fill="both", expand=True)
        ttk.Label(f, text="Text on screen").pack(anchor="w")
        self.box = tk.Text(f, width=60, height=3, wrap="word", bg=THEME["bg_field"], fg=THEME["fg_text"],
                           insertbackground=THEME["fg_text"], font=THEME["font_small"])
        self.box.pack(fill="x", pady=(2, 6))
        b = ttk.Frame(f)
        b.pack(fill="x")
        ttk.Button(b, text="Save as new", command=lambda: self.keep(None)).pack(side="left")
        ttk.Button(b, text="Change the marked one", command=lambda: self.keep(self.ident)).pack(side="left", padx=6)
        ttk.Button(b, text="Use in the selected domain", command=self.use).pack(side="left")
        ttk.Button(b, text="All texts…", command=app.texts_dialog).pack(side="left", padx=6)
        ttk.Label(f, text="Your messages").pack(anchor="w", pady=(10, 2))
        self.list = tk.Listbox(f, height=9, exportselection=False, bg=THEME["bg_field"], fg=THEME["fg_text"],
                               font=THEME["font_small"], activestyle="none")
        self.list.pack(fill="both", expand=True)
        self.note = ttk.Label(f, text="Use in the selected domain shows it when the player walks in. Connect shows it "
                                      "when something happens: type the text there. Do not put the domain on the "
                                      "player's start: the game's own Game saved takes its place at once.", foreground=THEME["fg_dim"],
                              wraplength=470, justify="left")
        self.note.pack(anchor="w", pady=(6, 0))
        self.list.bind("<<ListboxSelect>>", lambda _e: self.picked())
        self.bind("<Escape>", lambda _e: self.destroy())
        self.fill()

    def fill(self):
        try:
            self.have = own(self.app)
        except (OSError, ValueError) as ex:
            self.have = []
            self.note.configure(text=str(ex))
        self.list.delete(0, "end")
        for i, (ident, text) in enumerate(self.have):
            self.list.insert("end", "%s   (%s)" % (text.replace("\n", " / "), ident))
            if ident == self.ident:
                self.list.selection_set(i)

    def picked(self):
        at = self.list.curselection()
        if at:
            self.ident, text = self.have[at[0]]
            self.box.delete("1.0", "end")
            self.box.insert("1.0", text)

    def keep(self, ident):
        try:
            self.ident = save(self.app, self.box.get("1.0", "end-1c"), ident)
        except (OSError, ValueError) as ex:
            self.note.configure(text=str(ex))
            return None
        self.fill()
        self.note.configure(text="Saved as %s." % self.ident)
        return self.ident

    def use(self):
        got = [e for e in self.app.selected_entities() if getattr(e, "is_domain", False)]
        if not got:
            self.note.configure(text="Select a domain in the level first.")
            return None
        ident = self.keep(None)
        if ident is None:
            return None
        show_in(self.app, got, ident)
        self.note.configure(text="Done. It shows when the player walks into %s." % ", ".join(e.name for e in got))
        return ident


def core_name(doc):
    have, n = {o.name for o in doc.objects}, 1
    while "&dom_msg_%02d" % n in have:
        n += 1
    return "&dom_msg_%02d" % n


def show_in(app, domains, ident):
    app.push_undo("show a message")
    for e in domains:
        e.script = set_domain_text(e.script, ident)
        e.edited = True
        if "&dom_msg" not in e.name:
            e.name = core_name(app.doc)
    app.doc.dirty = True
    app.refresh_tree()
    app.build_inspector()
    app.vp.request_redraw()


KINDS = ("Voice lines", "My own", "Everything")


def rows(have, voices, kind, find=""):
    known = {i.lower() for i, _t in have}
    out = [(i, t, i.lower() in voices) for i, t in have]
    out += [(n, "", True) for k, n in voices.items() if k.startswith("lin_") and k not in known]
    if kind == KINDS[0]:
        out = [r for r in out if r[2] or r[0].upper().startswith("LIN_")]
    elif kind == KINDS[1]:
        out = [r for r in out if is_own(r[0])]
    words = find.lower().split()
    out = [r for r in out if all(w in (r[0] + " " + r[1]).lower() for w in words)]
    return sorted(out, key=lambda r: r[0].lower()) if kind != KINDS[2] else out


class TextsWindow(tk.Toplevel):

    def __init__(self, app):
        from wr_lgedit import THEME
        super().__init__(app.root)
        self.app = app
        self.title("All the game's texts and voice lines")
        self.configure(bg=THEME["bg_panel"])
        self.transient(app.root)
        self.geometry("820x560")
        f = ttk.Frame(self)
        f.pack(padx=12, pady=10, fill="both", expand=True)
        top = ttk.Frame(f)
        top.pack(fill="x", pady=(0, 6))
        self.kind, self.find = tk.StringVar(value=KINDS[0]), tk.StringVar()
        ttk.Label(top, text="Show").pack(side="left")
        ttk.Combobox(top, textvariable=self.kind, values=KINDS, state="readonly", width=14).pack(side="left", padx=(6, 14))
        ttk.Label(top, text="Find").pack(side="left")
        box = ttk.Entry(top, textvariable=self.find)
        box.pack(side="left", fill="x", expand=True, padx=(6, 0))
        low = ttk.Frame(f)
        low.pack(side="bottom", fill="x")
        mid = ttk.Frame(f)
        mid.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(mid, columns=("voice", "text"), selectmode="browse")
        for c, t, w, s in (("#0", "Id", 250, False), ("voice", "Voice", 50, False), ("text", "Text on screen", 460, True)):
            self.tree.heading(c, text=t, anchor="w")
            self.tree.column(c, width=w, stretch=s, anchor="w")
        bar = ttk.Scrollbar(mid, command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        bar.pack(side="left", fill="y")
        self.full = tk.Text(low, height=3, wrap="word", bg=THEME["bg_field"], fg=THEME["fg_text"],
                            font=THEME["font_small"], state="disabled")
        self.full.pack(fill="x", pady=(6, 6))
        b = ttk.Frame(low)
        b.pack(fill="x")
        for t, c in (("Play the voice", self.play), ("Stop", self.stop), ("Copy the id", self.copy),
                     ("Use in the selected domain", self.use), ("Read the file again", self.load)):
            ttk.Button(b, text=t, command=c).pack(side="left", padx=(0, 6))
        self.note = ttk.Label(low, text="", foreground=THEME["fg_dim"], wraplength=780, justify="left")
        self.note.pack(anchor="w", pady=(6, 0))
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self.picked())
        self.tree.bind("<Double-1>", lambda e: self.play() if self.tree.identify_row(e.y) else None)
        self.tree.bind("<Return>", lambda _e: self.play())
        self.kind.trace_add("write", lambda *_a: self.fill())
        self.find.trace_add("write", lambda *_a: self.fill())
        self.bind("<Escape>", lambda _e: self.destroy())
        self.have, self.voices, self.shown = [], {}, {}
        self.load()
        box.focus_set()

    def load(self):
        import wr_sound
        p = source(self.app)
        self.have, why = [], "" if p else "Set the game folder first (Game > Set game folder)."
        try:
            self.have = entries(read(p)) if p else []
        except (OSError, ValueError) as ex:
            why = str(ex)
        dirs = getattr(self.app, "game_dirs", None) or {}
        own_dir = self.app.pj_sub("sounds")
        self.bank = wr_sound.SoundBank(dirs.get("sounds"), own_dir if own_dir and os.path.isdir(own_dir) else None)
        self.voices = {n.lower(): n for n in self.bank.names}
        self.file, self.why = p, why
        self.fill()

    def fill(self):
        keep = self.chosen()
        self.tree.delete(*self.tree.get_children())
        self.shown = {}
        for i, t, v in rows(self.have, self.voices, self.kind.get(), self.find.get()):
            k = self.tree.insert("", "end", text=i, values=("yes" if v else "", t.replace("\n", " / ") or "(no text)"))
            self.shown[k] = (i, t, v)
            if keep and keep[0] == i:
                self.tree.selection_set(k)
                self.tree.see(k)
        self.note.configure(text=self.why or "%d of %d texts, from %s. Double-click plays the voice." % (
            len(self.shown), len(self.have), self.file))

    def chosen(self):
        at = self.tree.selection()
        return self.shown.get(at[0]) if at else None

    def picked(self):
        r = self.chosen()
        self.full.configure(state="normal")
        self.full.delete("1.0", "end")
        if r:
            self.full.insert("1.0", r[1] or "The game only speaks this line, it has no text.")
        self.full.configure(state="disabled")

    def play(self):
        r = self.chosen()
        if not r:
            self.note.configure(text="Click a line first.")
            return None
        self.bank.stop()
        if not r[2]:
            self.note.configure(text="%s has no voice, the game only shows the text." % r[0])
            return None
        ok = self.bank.play(r[0])
        self.note.configure(text="Playing %s." % r[0] if ok else "%s could not be played. %s" % (r[0], self.bank.why))
        return ok

    def stop(self):
        self.bank.stop()

    def copy(self):
        r = self.chosen()
        if r:
            self.clipboard_clear()
            self.clipboard_append(r[0])
            self.note.configure(text="Copied %s." % r[0])

    def use(self):
        r = self.chosen()
        got = [e for e in self.app.selected_entities() if getattr(e, "is_domain", False)]
        if not r or not got:
            self.note.configure(text="Click a line first." if not r else "Select a domain in the level first.")
            return None
        show_in(self.app, got, r[0])
        self.note.configure(text="Done. It shows when the player walks into %s." % ", ".join(e.name for e in got))
        return r[0]

    def destroy(self):
        try:
            self.bank.stop()
        except AttributeError:
            pass
        super().destroy()