import os
import shutil
import tkinter as tk
from tkinter import ttk

FOLDER = "editor_files"

KINDS = (
    ("lmopts", ".lmopts.json", "Bake settings", "lights without shadows or range, smoothing, exposure"),
    ("prims", ".prims.json", "Shapes", "settings of boxes, stairs and arches, for Edit primitive"),
    ("cine", ".cine.json", "Cutscene camera keys", "the keys of the camera editor (F7)"),
    ("lpta", ".lpta.json", "Animation keys", "the keys of doors, lifts and parts (F9)"),
    ("tplsrc", ".tplsrc.json", "Borrowed models", "where actors shown from the game folder come from"),
)
SUFFIX = {k: s for k, s, _l, _w in KINDS}

DEFAULTS = {"place": "beside", "write": {k[0]: True for k in KINDS}, "share": {k[0]: False for k in KINDS},
            "lightmap_backup": True, "readme": True}

SET = {}
_hold = [0]


def use(cfg=None):
    cfg = cfg if isinstance(cfg, dict) else {}
    SET.clear()
    SET["place"] = "folder" if cfg.get("place") == "folder" else "beside"
    for part in ("write", "share"):
        got = cfg.get(part) if isinstance(cfg.get(part), dict) else {}
        SET[part] = {k: bool(got.get(k, v)) for k, v in DEFAULTS[part].items()}
    for k in ("lightmap_backup", "readme"):
        SET[k] = bool(cfg.get(k, DEFAULTS[k]))


use()


class Hold(object):

    def __enter__(self):
        _hold[0] += 1

    def __exit__(self, *_a):
        _hold[0] -= 1


def on(kind):
    return not _hold[0] and SET["write"].get(kind, True)


def file_name(lg_path, kind):
    base = os.path.basename(str(lg_path))
    if kind == "lmopts":
        base = os.path.splitext(base)[0]
    return base + SUFFIX[kind]


def _places(lg_path, kind):
    here = os.path.dirname(os.path.abspath(str(lg_path)))
    n = file_name(lg_path, kind)
    a, b = os.path.join(here, n), os.path.join(here, FOLDER, n)
    return (b, a) if SET["place"] == "folder" else (a, b)


def read_path(lg_path, kind):
    if not lg_path or not on(kind):
        return None
    return next((p for p in _places(lg_path, kind) if os.path.isfile(p)), None)


def write_path(lg_path, kind):
    if not lg_path or not on(kind):
        return None
    want, other = _places(lg_path, kind)
    os.makedirs(os.path.dirname(want), exist_ok=True)
    if os.path.isfile(other) and not os.path.isfile(want):
        os.replace(other, want)
        _tidy(other)
    return want


def _tidy(p):
    d = os.path.dirname(p)
    if os.path.basename(d) == FOLDER:
        try:
            os.rmdir(d)
        except OSError:
            pass


def clear(lg_path, kind):
    if not lg_path or not on(kind):
        return
    for p in _places(lg_path, kind):
        if os.path.isfile(p):
            try:
                os.remove(p)
                _tidy(p)
            except OSError:
                pass


def present(lg_path):
    out = []
    for k in KINDS:
        p = next((p for p in _places(lg_path, k[0]) if os.path.isfile(p)), None)
        if p:
            out.append((k[0], p))
    return out


def carry(old, new):
    if not old or not new or os.path.normcase(os.path.abspath(old)) == os.path.normcase(os.path.abspath(new)):
        return []
    done = []
    for kind in ("cine", "lpta"):
        src = read_path(old, kind)
        if src and not read_path(new, kind):
            dst = write_path(new, kind)
            shutil.copyfile(src, dst)
            done.append(os.path.basename(dst))
    return done


class ExtraFilesMixin(object):

    def extra_files_load(self):
        use(self._load_cfg_value("extra_files", {}, want=dict))

    def extra_files_dialog(self):
        from wr_lgedit import THEME
        old = getattr(self, "_xf_win", None)
        if old is not None and old.winfo_exists():
            old.lift()
            return old
        w = self._xf_win = tk.Toplevel(self.root)
        w.title("Extra files")
        w.configure(bg=THEME["bg_panel"])
        w.transient(self.root)
        w.resizable(False, False)
        f = ttk.Frame(w)
        f.pack(padx=14, pady=12)

        def small(text, **kw):
            return ttk.Label(f, text=text, font=THEME["font_small"], foreground=THEME["fg_dim"], justify="left", **kw)

        small("The game only needs the level itself (.lg). These files are for the editor: they keep\n"
              "what a level file has no room for.").grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))
        place = tk.StringVar(value=SET["place"])
        ttk.Label(f, text="Where they go").grid(row=1, column=0, sticky="w")
        box = ttk.Frame(f)
        box.grid(row=1, column=1, columnspan=3, sticky="w")
        ttk.Radiobutton(box, text="Next to the level", value="beside", variable=place).pack(side="left")
        ttk.Radiobutton(box, text="In a folder called %s" % FOLDER, value="folder", variable=place).pack(
            side="left", padx=(12, 0))
        r = 2
        for c, t in ((0, "File"), (1, "What it keeps"), (2, "Save it"), (3, "Share and export it")):
            ttk.Label(f, text=t).grid(row=r, column=c, sticky="w", padx=(0, 14), pady=(10, 2))
        wr, sh = {}, {}
        for k, suf, lab, what in KINDS:
            r += 1
            ttk.Label(f, text="%s  (%s)" % (lab, suf)).grid(row=r, column=0, sticky="w", padx=(0, 14))
            small(what).grid(row=r, column=1, sticky="w", padx=(0, 14))
            wr[k], sh[k] = tk.BooleanVar(value=SET["write"][k]), tk.BooleanVar(value=SET["share"][k])
            ttk.Checkbutton(f, variable=wr[k]).grid(row=r, column=2)
            ttk.Checkbutton(f, variable=sh[k]).grid(row=r, column=3)
        small("A file that is not saved is not read either, so those settings start fresh the next time\n"
              "you open the level. Files already on the disk stay there.").grid(
            row=r + 1, column=0, columnspan=4, sticky="w", pady=(6, 8))
        bak, readme = tk.BooleanVar(value=SET["lightmap_backup"]), tk.BooleanVar(value=SET["readme"])
        ttk.Checkbutton(f, text="Keep the old lightmap as .pct.bak the first time a bake replaces it",
                        variable=bak).grid(row=r + 2, column=0, columnspan=4, sticky="w")
        ttk.Checkbutton(f, text="Add a read-me with install steps to shared zips", variable=readme).grid(
            row=r + 3, column=0, columnspan=4, sticky="w")

        def ok():
            cfg = {"place": place.get(), "write": {k: v.get() for k, v in wr.items()},
                   "share": {k: v.get() for k, v in sh.items()}, "lightmap_backup": bak.get(), "readme": readme.get()}
            use(cfg)
            self._save_cfg_value("extra_files", cfg)
            off = [lab for k, _s, lab, _w in KINDS if not cfg["write"][k]]
            self.log("Extra files: %s%s." % ("next to the level" if cfg["place"] == "beside" else "in " + FOLDER,
                                             "; not saved: " + ", ".join(off) if off else ""))
            w.destroy()

        b = ttk.Frame(f)
        b.grid(row=r + 4, column=0, columnspan=4, sticky="e", pady=(12, 0))
        ttk.Button(b, text="OK", command=ok).pack(side="left", padx=(0, 6))
        ttk.Button(b, text="Cancel", command=w.destroy).pack(side="left")
        w.bind("<Return>", lambda _e: ok())
        w.bind("<Escape>", lambda _e: w.destroy())
        w.xf = dict(place=place, write=wr, share=sh, bak=bak, readme=readme, ok=ok)
        return w
