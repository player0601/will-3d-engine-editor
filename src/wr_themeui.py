import ctypes
import re
import sys
import tkinter as tk
from tkinter import ttk, colorchooser, messagebox, simpledialog

BUILT_IN = ("Terminal green", "Slate", "Amber CRT", "Paper", "Graphite", "Olympus", "Marble", "High contrast")

MORE_THEMES = {
    "Graphite": {
        "bg_main": "#262626", "bg_panel": "#2c2c2c", "bg_panel2": "#242424", "bg_canvas": "#000000",
        "bg_field": "#1f1f1f", "bg_button": "#444444", "bg_button2": "#525252", "fg_text": "#e8e8e8",
        "fg_label": "#c4c4c4", "fg_dim": "#949494", "accent": "#ff9b3d", "wire": "#9a9a9a",
        "grid": "#4a4a4a", "domain": "#4cc9d6", "snia": "#ffe27a", "warn": "#ffb454",
    },
    "Olympus": {
        "bg_main": "#10182b", "bg_panel": "#141e35", "bg_panel2": "#0f172a", "bg_canvas": "#000000",
        "bg_field": "#1a2643", "bg_button": "#263659", "bg_button2": "#32466f", "fg_text": "#e9e4d2",
        "fg_label": "#c5c3b8", "fg_dim": "#8490ab", "accent": "#f2c14e", "wire": "#6f83ad",
        "grid": "#22304f", "domain": "#48c6e8", "snia": "#ffe9a6", "warn": "#ff9a56",
    },
    "Marble": {
        "bg_main": "#efece5", "bg_panel": "#f5f3ee", "bg_panel2": "#e8e4da", "bg_canvas": "#000000",
        "bg_field": "#ffffff", "bg_button": "#e0dacb", "bg_button2": "#d3cbb7", "fg_text": "#2a2620",
        "fg_label": "#4d473c", "fg_dim": "#736b5c", "accent": "#2a6bc2", "warn": "#b04a00",
        "wire": "#8a8f96", "grid": "#333333",
    },
    "High contrast": {
        "bg_main": "#000000", "bg_panel": "#000000", "bg_panel2": "#0a0a0a", "bg_canvas": "#000000",
        "bg_field": "#101010", "bg_button": "#2b2b2b", "bg_button2": "#3d3d3d", "fg_text": "#ffffff",
        "fg_label": "#f0f0f0", "fg_dim": "#b4b4b4", "accent": "#ffe100", "wire": "#b0b0b0",
        "grid": "#333333", "domain": "#00d8ff", "snia": "#fff27a", "warn": "#ff9d00",
    },
}

GROUPS = (
    ("Window", (("bg_main", "Window"), ("bg_panel", "Panels"), ("bg_panel2", "Panels, second shade"),
                ("bg_field", "Text boxes and lists"), ("bg_button", "Buttons"),
                ("bg_button2", "Buttons under the mouse"), ("fg_text", "Text"), ("fg_label", "Labels"),
                ("fg_dim", "Hints and dimmed text"), ("accent", "Selected and active"), ("warn", "Warnings"))),
    ("3D view", (("bg_canvas", "Empty space"), ("grid", "Grid"), ("wire", "Wireframe"), ("snia", "SNIA anchors"),
                 ("camera", "Cameras"), ("helper", "Helper meshes"), ("domain_lpta", "Fog, water and lava"))),
    ("Domains", (("domain", "No type"), ("dom_act", "Action, script trigger"), ("dom_ai", "Enemies, AI area"),
                 ("dom_arena", "Arena fight"), ("dom_clean", "Cleanup"), ("dom_kill", "Instant death"),
                 ("dom_msg", "Message on screen"), ("dom_mus", "Music change"), ("dom_secret", "Secret found"),
                 ("dom_snd", "Ambient sound"), ("dom_tpt", "Teleport"), ("dom_vis", "Visibility portal"),
                 ("dom_unclaimed", "Not used by the game"))),
)

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def rgb(c):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def mix(a, b, t):
    return "#%02x%02x%02x" % tuple(int(round(x + (y - x) * t)) for x, y in zip(rgb(a), rgb(b)))


def light(c):
    r, g, b = [(v / 255.0 / 12.92) if v <= 10 else ((v / 255.0 + 0.055) / 1.055) ** 2.4 for v in rgb(c)]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    x, y = sorted((light(a), light(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def title_bar(win, T):
    if sys.platform != "win32":
        return
    try:
        u, d = ctypes.windll.user32, ctypes.windll.dwmapi
        u.GetAncestor.restype = ctypes.c_void_p
        h = ctypes.c_void_p(u.GetAncestor(ctypes.c_void_p(win.winfo_id()), 2))
        for attr, val in ((20, int(light(T["bg_main"]) < 0.3)), (35, T["bg_main"]), (36, T["fg_label"])):
            if isinstance(val, str):
                r, g, b = rgb(val)
                val = r | g << 8 | b << 16
            v = ctypes.c_int(val)
            d.DwmSetWindowAttribute(h, attr, ctypes.byref(v), 4)
    except Exception:
        pass


def ttk_style(st, T):
    F, FS = T["font"], T["font_small"]
    panel, field, btn, hot = T["bg_panel"], T["bg_field"], T["bg_button"], T["bg_button2"]
    edge = mix(btn, T["fg_dim"], 0.28)
    on = mix(btn, T["accent"], 0.22)
    st.configure(".", background=panel, foreground=T["fg_text"], font=F, bordercolor=edge, lightcolor=panel,
                 darkcolor=panel, troughcolor=T["bg_panel2"], focuscolor=T["accent"],
                 selectbackground=T["accent"], selectforeground=panel, insertcolor=T["fg_text"])
    st.configure("TFrame", background=panel)
    st.configure("TLabel", background=panel, foreground=T["fg_label"], font=F)
    for s in ("TButton", "TMenubutton"):
        st.configure(s, background=btn, foreground=T["fg_text"], font=F, borderwidth=1, relief="flat",
                     bordercolor=edge, lightcolor=btn, darkcolor=btn, arrowcolor=T["fg_label"])
        st.map(s, background=[("disabled", T["bg_panel2"]), ("pressed", on), ("active", hot)],
               foreground=[("disabled", T["fg_dim"]), ("pressed", T["accent"])],
               lightcolor=[("pressed", on), ("active", hot)], darkcolor=[("pressed", on), ("active", hot)],
               bordercolor=[("pressed", T["accent"]), ("focus", mix(edge, T["accent"], 0.6))],
               relief=[("pressed", "flat")])
    for s in ("TCheckbutton", "TRadiobutton"):
        st.configure(s, background=panel, foreground=T["fg_label"], font=F, indicatorbackground=field,
                     indicatorforeground=T["accent"], upperbordercolor=T["fg_dim"], lowerbordercolor=T["fg_dim"])
        st.map(s, background=[("active", panel)], foreground=[("active", T["fg_text"])],
               indicatorbackground=[("pressed", hot), ("active", btn)])
    edges = [("focus", T["accent"])]
    st.configure("TEntry", fieldbackground=field, background=field, foreground=T["fg_text"],
                 insertcolor=T["fg_text"], borderwidth=1, bordercolor=edge, lightcolor=field, darkcolor=field)
    st.map("TEntry", bordercolor=edges, lightcolor=[("focus", field)])
    st.configure("TCombobox", fieldbackground=field, background=btn, foreground=T["fg_text"],
                 arrowcolor=T["fg_label"], borderwidth=1, bordercolor=edge, lightcolor=field, darkcolor=field)
    st.map("TCombobox", fieldbackground=[("disabled", T["bg_panel2"]), ("readonly", field)],
           foreground=[("disabled", T["fg_dim"]), ("readonly", T["fg_text"])],
           background=[("active", hot)], bordercolor=edges, lightcolor=[("focus", field)],
           selectbackground=[("readonly", field)], selectforeground=[("readonly", T["fg_text"])])
    st.configure("TNotebook", background=panel, borderwidth=0, bordercolor=edge, lightcolor=panel, darkcolor=panel)
    st.configure("TNotebook.Tab", background=T["bg_panel2"], foreground=T["fg_label"], font=FS, padding=(10, 4),
                 bordercolor=edge, lightcolor=T["bg_panel2"])
    st.map("TNotebook.Tab", background=[("selected", btn), ("active", hot)],
           foreground=[("selected", T["accent"])], lightcolor=[("selected", btn), ("active", hot)])
    st.configure("TPanedwindow", background=panel)
    st.configure("Sash", background=btn, bordercolor=panel, lightcolor=btn, sashthickness=5, gripcount=0)
    st.configure("TScale", background=btn, troughcolor=field, bordercolor=edge, lightcolor=btn, darkcolor=btn)
    for s in ("TScrollbar", "Vertical.TScrollbar", "Horizontal.TScrollbar"):
        st.configure(s, background=btn, troughcolor=T["bg_panel2"], bordercolor=T["bg_panel2"], lightcolor=btn,
                     darkcolor=btn, arrowcolor=T["fg_dim"], borderwidth=0, gripcount=0, arrowsize=12)
        st.map(s, background=[("disabled", T["bg_panel2"]), ("active", hot)],
               lightcolor=[("disabled", T["bg_panel2"]), ("active", hot)],
               darkcolor=[("disabled", T["bg_panel2"]), ("active", hot)],
               arrowcolor=[("disabled", edge), ("active", T["fg_text"])])
    st.configure("TSeparator", background=edge)
    st.configure("TProgressbar", background=T["accent"], troughcolor=field, bordercolor=edge,
                 lightcolor=T["accent"], darkcolor=T["accent"])
    st.configure("Treeview", background=field, fieldbackground=field, foreground=T["fg_text"], font=FS,
                 borderwidth=0, bordercolor=edge, lightcolor=field, darkcolor=field)
    st.configure("Treeview.Heading", background=T["bg_panel2"], foreground=T["fg_label"], font=FS,
                 bordercolor=edge, lightcolor=T["bg_panel2"], darkcolor=T["bg_panel2"], relief="flat")
    st.map("Treeview.Heading", background=[("active", hot)])
    st.map("Treeview", background=[("selected", on)], foreground=[("selected", T["accent"])])


def tk_defaults(root, T):
    for cls in ("Toplevel", "Frame", "Labelframe", "Checkbutton", "Radiobutton", "Scale", "Canvas", "Message"):
        root.option_add("*%s.background" % cls, T["bg_panel"], 60)
        root.option_add("*%s.foreground" % cls, T["fg_label"], 60)
    for cls in ("Entry", "Text", "Listbox", "Spinbox"):
        root.option_add("*%s.background" % cls, T["bg_field"], 60)
        root.option_add("*%s.foreground" % cls, T["fg_text"], 60)
        root.option_add("*%s.insertBackground" % cls, T["fg_text"], 60)
        root.option_add("*%s.relief" % cls, "flat", 60)
        root.option_add("*%s.highlightThickness" % cls, 1, 60)
        root.option_add("*%s.highlightColor" % cls, T["accent"], 60)
        root.option_add("*%s.highlightBackground" % cls, mix(T["bg_button"], T["fg_dim"], 0.28), 60)
    for cls in ("Checkbutton", "Radiobutton"):
        root.option_add("*%s.selectColor" % cls, T["bg_field"], 60)
        root.option_add("*%s.activeBackground" % cls, T["bg_panel"], 60)
        root.option_add("*%s.activeForeground" % cls, T["fg_text"], 60)
    for pat, val in (
            ("*Button.background", T["bg_button"]), ("*Button.foreground", T["fg_text"]),
            ("*Button.activeBackground", T["bg_button2"]), ("*Button.activeForeground", T["fg_text"]),
            ("*Button.relief", "flat"), ("*Label.background", T["bg_panel"]), ("*Label.foreground", T["fg_label"]),
            ("*Menu.background", T["bg_panel"]), ("*Menu.foreground", T["fg_text"]),
            ("*Menu.activeBackground", T["bg_button2"]), ("*Menu.activeForeground", T["accent"]),
            ("*Menu.disabledForeground", T["fg_dim"]), ("*Menu.selectColor", T["accent"]),
            ("*Entry.relief", "flat"), ("*Entry.highlightThickness", 1), ("*Entry.highlightColor", T["accent"]),
            ("*Entry.highlightBackground", mix(T["bg_button"], T["fg_dim"], 0.28)),
            ("*Entry.selectBackground", T["accent"]), ("*Entry.selectForeground", T["bg_panel"]),
            ("*Text.selectBackground", T["accent"]), ("*Text.selectForeground", T["bg_panel"]),
            ("*Listbox.selectBackground", T["accent"]), ("*Listbox.selectForeground", T["bg_panel"]),
            ("*TCombobox*Listbox.background", T["bg_field"]), ("*TCombobox*Listbox.foreground", T["fg_text"]),
            ("*TCombobox*Listbox.font", T["font_small"])):
        root.option_add(pat, val, 60)


BACKS = ("bg_panel", "bg_field", "bg_main", "bg_panel2", "bg_button", "bg_button2", "bg_canvas")
FORES = ("fg_text", "fg_label", "fg_dim", "accent", "warn")
OPTIONS = (("background", BACKS), ("foreground", FORES), ("insertbackground", FORES),
           ("activebackground", ("bg_button2", "bg_button", "bg_panel")), ("activeforeground", ("accent", "fg_text")),
           ("selectbackground", ("accent", "bg_button", "bg_button2")), ("selectforeground", ("bg_panel", "fg_text")),
           ("highlightcolor", ("accent",)), ("selectcolor", ("accent", "bg_field", "bg_panel")),
           ("disabledforeground", ("fg_dim",)))


def repaint(w, old, T):
    cls = w.winfo_class()
    if not getattr(w, "keep_colours", False):
        for opt, keys in OPTIONS:
            try:
                cur = str(w.cget(opt)).lower()
            except Exception:
                continue
            if not cur:
                continue
            hit = next((k for k in keys if str(old[k]).lower() == cur), None)
            if hit is None and cur.startswith("system"):
                hit = keys[0] if cls in ("Menu", "Frame", "Toplevel", "Label") or opt != "background" else "bg_field"
            if hit is not None:
                try:
                    w.configure(**{opt: T[hit]})
                except Exception:
                    pass
        if cls in ("Entry", "Text", "Listbox", "Spinbox"):
            w.configure(highlightbackground=mix(T["bg_button"], T["fg_dim"], 0.28))
        elif cls == "TCombobox":
            try:
                pop = w.tk.eval("ttk::combobox::PopdownWindow %s" % w)
                w.tk.call(pop + ".f.l", "configure", "-background", T["bg_field"], "-foreground", T["fg_text"],
                          "-selectbackground", T["accent"], "-selectforeground", T["bg_panel"])
            except Exception:
                pass
        elif cls == "Toplevel":
            title_bar(w, T)
    for c in w.winfo_children():
        repaint(c, old, T)


class MenuBar(object):

    def __init__(self, root, menu):
        self.root, self.open, self.next = root, None, None
        self.bar = tk.Frame(root)
        self.bar.keep_colours = True
        self.bar.pack(side="top", fill="x")
        self.items = []
        rows = [k for k in range(menu.index("end") + 1) if menu.type(k) == "cascade"]
        for i, k in enumerate(rows):
            lab = tk.Label(self.bar, text=menu.entrycget(k, "label"), padx=9, pady=3)
            lab.keep_colours = True
            lab.pack(side="left")
            sub = menu.nametowidget(menu.entrycget(k, "menu"))
            lab.bind("<Button-1>", lambda _e, k=i: self.show(k))
            lab.bind("<Enter>", lambda _e, k=i: self.paint(k))
            lab.bind("<Leave>", lambda _e: self.paint())
            self.items.append((lab, sub))
        self.paint()

    def paint(self, hot=None):
        from wr_lgedit import THEME as T
        self.bar.configure(bg=T["bg_main"])
        for i, (lab, _m) in enumerate(self.items):
            on = i == self.open
            lab.configure(bg=T["bg_button2"] if on or i == hot else T["bg_main"],
                          fg=T["accent"] if on else T["fg_text"], font=T["font_small"])

    def under_mouse(self):
        x, y = self.root.winfo_pointerxy()
        for i, (lab, _m) in enumerate(self.items):
            lx, ly = lab.winfo_rootx(), lab.winfo_rooty()
            if lx <= x < lx + lab.winfo_width() and ly <= y < ly + lab.winfo_height():
                return i
        return None

    def watch(self):
        if self.open is None:
            return
        i = self.under_mouse()
        if i is not None and i != self.open:
            self.next = i
            self.close()
        self.job = self.root.after(40, self.watch)

    def close(self):
        if sys.platform == "win32":
            u = ctypes.windll.user32
            if not u.EndMenu():
                u.FindWindowW.restype = ctypes.c_void_p
                h = u.FindWindowW("TkMenuWindow", None) or u.GetAncestor(ctypes.c_void_p(self.root.winfo_id()), 2)
                u.PostMessageW(ctypes.c_void_p(h), 0x1F, 0, 0)
        else:
            self.items[self.open][1].unpost()

    def show(self, i):
        while i is not None:
            self.open, self.next = i, None
            self.paint()
            self.root.update_idletasks()
            lab, m = self.items[i]
            self.job = self.root.after(40, self.watch)
            try:
                m.tk_popup(lab.winfo_rootx(), lab.winfo_rooty() + lab.winfo_height())
            finally:
                m.grab_release()
                self.root.after_cancel(self.job)
                self.open = None
            i = self.next
        self.paint(self.under_mouse())


class ThemeMixin(object):

    def _theme_boot(self):
        import wr_lgedit as L
        for k, v in MORE_THEMES.items():
            L.THEMES.setdefault(k, v)
        mine = self._load_cfg_value("ui_theme_saved", {}, want=dict, own_only=True) or {}
        for k, v in mine.items():
            if k not in BUILT_IN and isinstance(v, dict):
                L.THEMES[k] = {a: b for a, b in v.items() if a in L._THEME_DEFAULTS and HEX.match(str(b))}

    def theme_base(self, name):
        import wr_lgedit as L
        out = dict(L._THEME_DEFAULTS)
        out.update(L.THEMES.get(name) or {})
        return out

    def apply_theme(self, name=None, custom=None, save=True, quiet=False):
        import wr_lgedit as L
        if not isinstance(name, str) or name not in L.THEMES:
            name = getattr(self, "theme_name", "Terminal green")
        base = self.theme_base(name)
        custom = {k: v for k, v in (custom or {}).items()
                  if k in L._THEME_DEFAULTS and HEX.match(str(v)) and v.lower() != str(base[k]).lower()}
        base.update(custom)
        old = dict(L.THEME)
        for k, v in base.items():
            if not k.startswith("font"):
                L.THEME[k] = v
        self.theme_name = name
        self.theme_custom = custom
        if save:
            self._save_cfg_value("ui_theme", name)
            self._save_cfg_value("ui_theme_custom", custom)
        if old != L.THEME:
            self._restyle(old)
            view = ("wire", "bg_canvas", "grid", "snia", "camera", "helper", "domain", "accent")
            if any(old[k] != L.THEME[k] for k in old if k in view or k.startswith("dom")):
                self.vp.invalidate_display_lists()
            self.vp.request_redraw()
            self.build_inspector()
        if not quiet:
            self.log("Theme: %s%s" % (name, " (+%d of your own colours)" % len(custom) if custom else ""))

    def _restyle(self, old=None):
        import wr_lgedit as L
        self._apply_ttk_style()
        self.root.configure(bg=L.THEME["bg_main"])
        title_bar(self.root, L.THEME)
        repaint(self.root, old or L.THEME, L.THEME)
        if getattr(self, "menubar", None) is not None:
            self.menubar.paint()

    def _apply_ttk_style(self, st=None):
        import wr_lgedit as L
        ttk_style(st or ttk.Style(), L.THEME)
        tk_defaults(self.root, L.THEME)
        if not getattr(self, "_theme_bound", False):
            self._theme_bound = True
            self.root.bind_class("Toplevel", "<Map>", self._window_shown, add="+")
            self.root.bind("<Map>", lambda e: title_bar(self.root, L.THEME) if e.widget is self.root else None, add="+")

    def _window_shown(self, e):
        import wr_lgedit as L
        title_bar(e.widget, L.THEME)
        if isinstance(e.widget, simpledialog.Dialog):
            e.widget.minsize(max(300, e.widget.winfo_reqwidth()), e.widget.winfo_reqheight())

    def theme_dialog(self):
        win = getattr(self, "_theme_win", None)
        if win is not None and win.win.winfo_exists():
            win.win.lift()
            return win
        self._theme_win = ThemeWindow(self)
        return self._theme_win


class ThemeWindow(object):

    CARD_W, CARD_H, GAP = 196, 62, 8

    def __init__(self, app):
        import wr_lgedit as L
        self.app, self.L, self.T = app, L, L.THEME
        self.was = (app.theme_name, dict(app.theme_custom))
        self.name, self.custom = app.theme_name, dict(app.theme_custom)
        self.job = None
        T = self.T
        win = self.win = tk.Toplevel(app.root)
        win.title("Themes")
        win.configure(bg=T["bg_panel"])
        win.transient(app.root)
        win.minsize(560, 420)
        win.geometry("700x540+%d+%d" % (max(0, app.root.winfo_rootx() + 60), max(0, app.root.winfo_rooty() + 20)))
        win.columnconfigure(1, weight=1)
        win.rowconfigure(0, weight=1)

        left = ttk.Frame(win)
        left.grid(row=0, column=0, sticky="ns", padx=(10, 6), pady=(10, 6))
        self.cards = tk.Canvas(left, width=self.CARD_W + 4, highlightthickness=0, bg=T["bg_panel"],
                               yscrollincrement=20)
        sb = ttk.Scrollbar(left, orient="vertical", command=self.cards.yview)
        self.cards.configure(yscrollcommand=sb.set)
        self.cards.pack(side="left", fill="y", expand=True)
        sb.pack(side="left", fill="y")
        self.cards.bind("<Button-1>", self.card_click)
        self.cards.bind("<MouseWheel>", lambda e: self.cards.yview_scroll(-2 if e.delta > 0 else 2, "units"))

        right = ttk.Frame(win)
        right.grid(row=0, column=1, sticky="nsew", padx=(0, 10), pady=(10, 6))
        self.head = ttk.Label(right, text="", font=T["font_head"], foreground=T["fg_text"])
        self.head.pack(anchor="w")
        self.hint = ttk.Label(right, text="", font=T["font_small"], foreground=T["fg_dim"], justify="left")
        self.hint.pack(anchor="w", pady=(0, 6))
        self.book = ttk.Notebook(right)
        self.book.pack(fill="both", expand=True)
        self.rows = {}
        for title, keys in GROUPS:
            f = ttk.Frame(self.book, padding=(10, 8))
            f.columnconfigure(1, weight=1)
            self.book.add(f, text=title)
            for i, (key, text) in enumerate(keys):
                self.row(f, i, key, text)

        bar = ttk.Frame(win)
        bar.grid(row=1, column=0, columnspan=2, sticky="we", padx=10, pady=(0, 10))
        ttk.Button(bar, text="Save as my theme…", command=self.save_as).pack(side="left")
        self.del_b = ttk.Button(bar, text="Delete", command=self.delete)
        self.del_b.pack(side="left", padx=(6, 0))
        self.reset_b = ttk.Button(bar, text="Reset colours", command=self.reset)
        self.reset_b.pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="Done", command=self.done).pack(side="right")
        ttk.Button(bar, text="Cancel", command=self.cancel).pack(side="right", padx=(0, 6))
        win.bind("<Escape>", lambda _e: self.cancel())
        win.protocol("WM_DELETE_WINDOW", self.done)
        self.refresh()

    def row(self, f, i, key, text):
        T = self.T
        sw = tk.Frame(f, width=30, height=18, bg=T[key], highlightthickness=1, highlightbackground="#808080",
                      cursor="hand2")
        sw.keep_colours = True
        sw.grid(row=i, column=0, padx=(0, 8), pady=2)
        sw.bind("<Button-1>", lambda _e: self.pick(key, text))
        ttk.Label(f, text=text).grid(row=i, column=1, sticky="w")
        v = tk.StringVar(value=T[key])
        e = ttk.Entry(f, textvariable=v, width=9, font=T["font_small"])
        e.grid(row=i, column=2, padx=6)
        e.bind("<Return>", lambda _e: self.typed(key))
        e.bind("<FocusOut>", lambda _e: self.typed(key))
        b = ttk.Button(f, text="↺", width=2, command=lambda: self.set(key, None))
        b.grid(row=i, column=3)
        self.rows[key] = (sw, v, b)

    def names(self):
        rest = sorted((n for n in self.L.THEMES if n not in BUILT_IN), key=str.lower)
        return [n for n in BUILT_IN if n in self.L.THEMES] + rest

    def draw_cards(self):
        c, T = self.cards, self.T
        c.delete("all")
        c.configure(bg=T["bg_panel"])
        W, H = self.CARD_W, self.CARD_H
        for i, n in enumerate(self.names()):
            t = self.app.theme_base(n)
            y, sel = 2 + i * (H + self.GAP), n == self.name
            if sel:
                t.update(self.custom)
            c.create_rectangle(2, y, W, y + H, fill=t["bg_panel"], width=2 if sel else 1,
                               outline=T["accent"] if sel else mix(T["bg_button"], T["fg_dim"], 0.5))
            c.create_text(12, y + 15, text=n, anchor="w", fill=t["fg_text"], font=T["font_small"])
            c.create_rectangle(12, y + 30, 74, y + H - 10, fill=t["bg_button"], outline="")
            c.create_text(43, y + 41, text="Button", fill=t["accent"], font=T["font_small"])
            c.create_rectangle(80, y + 30, W - 10, y + H - 10, fill=t["bg_canvas"], outline="")
            c.create_line(84, y + 41, W - 14, y + 41, fill=t["grid"])
            for k, key in enumerate(("wire", "snia", "domain", "dom_act", "dom_kill", "dom_vis")):
                c.create_oval(86 + k * 16, y + 36, 96 + k * 16, y + 46, fill=t[key], outline="")
        c.configure(scrollregion=(0, 0, W + 4, 4 + len(self.names()) * (H + self.GAP)))

    def refresh(self):
        base = self.app.theme_base(self.name)
        for key, (sw, v, b) in self.rows.items():
            cur = self.custom.get(key, base[key])
            sw.configure(bg=cur)
            if v.get() != cur:
                v.set(cur)
            b.grid() if key in self.custom else b.grid_remove()
        self.draw_cards()
        n = len(self.custom)
        self.head.configure(text=self.name + (" - %d changed" % n if n else ""))
        cur = dict(base, **self.custom)
        bad = contrast(cur["fg_text"], cur["bg_panel"]) < 3.0 or contrast(cur["fg_text"], cur["bg_button"]) < 3.0
        self.hint.configure(text="The text is hard to read on this background." if bad else
                            "Click a theme to try it, or a colour box to change it.",
                            foreground=self.T["warn" if bad else "fg_dim"])
        self.del_b.state(["disabled"] if self.name in BUILT_IN else ["!disabled"])
        self.reset_b.state(["!disabled"] if n else ["disabled"])

    def show(self):
        self.app.apply_theme(self.name, self.custom, save=False, quiet=True)
        self.custom = dict(self.app.theme_custom)
        self.refresh()

    def card_click(self, e):
        y = self.cards.canvasy(e.y) - 2
        i, inside = divmod(int(y), self.CARD_H + self.GAP)
        names = self.names()
        if y >= 0 and i < len(names) and inside <= self.CARD_H and names[i] != self.name:
            self.name, self.custom = names[i], {}
            self.show()

    def set(self, key, val):
        if val is None:
            self.custom.pop(key, None)
        else:
            self.custom[key] = val.lower()
        self.show()

    def typed(self, key):
        v = self.rows[key][1]
        t = v.get().strip()
        t = t if t.startswith("#") else "#" + t
        now = self.custom.get(key, self.app.theme_base(self.name)[key])
        if not HEX.match(t):
            v.set(now)
        elif t.lower() != now.lower():
            self.set(key, t)

    def pick(self, key, text):
        now = self.custom.get(key, self.app.theme_base(self.name)[key])
        got = colorchooser.askcolor(color=now, title=text, parent=self.win)[1]
        if got:
            self.set(key, got)

    def reset(self):
        self.custom = {}
        self.show()

    def store(self):
        mine = {n: dict(t) for n, t in self.L.THEMES.items() if n not in BUILT_IN}
        self.app._save_cfg_value("ui_theme_saved", mine)

    def save_as(self):
        n = simpledialog.askstring("Save theme", "Name for your theme:", parent=self.win,
                                   initialvalue=self.name if self.name not in BUILT_IN else "My theme")
        n = (n or "").strip()[:24]
        if not n:
            return
        if n in BUILT_IN:
            messagebox.showinfo("Save theme", "'%s' is one of the built-in themes. Pick another name." % n,
                                parent=self.win)
            return
        if n != self.name and n in self.L.THEMES and not messagebox.askyesno(
                "Save theme", "Replace your theme '%s'?" % n, parent=self.win):
            return
        full = dict(self.app.theme_base(self.name), **self.custom)
        self.L.THEMES[n] = {k: v for k, v in full.items() if not k.startswith("font")}
        self.name, self.custom = n, {}
        self.store()
        self.app.apply_theme(n, {}, quiet=True)
        self.was = (n, {})
        self.refresh()

    def delete(self):
        if self.name in BUILT_IN or not messagebox.askyesno(
                "Delete theme", "Delete your theme '%s'?" % self.name, parent=self.win):
            return
        gone = self.name
        self.L.THEMES.pop(gone, None)
        self.store()
        self.name, self.custom = "Terminal green", {}
        self.app.apply_theme(self.name, {}, quiet=True)
        if self.was[0] == gone:
            self.was = (self.name, {})
        self.refresh()

    def done(self):
        self.win.focus_set()
        self.app.apply_theme(self.name, self.custom)
        self.win.destroy()

    def cancel(self):
        self.app.apply_theme(self.was[0], self.was[1], save=False, quiet=True)
        self.win.destroy()
