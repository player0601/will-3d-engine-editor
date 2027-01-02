import hashlib
import json
import os
import re
import shutil
import tkinter as tk
import zipfile
import zlib
from tkinter import ttk, messagebox, filedialog

import wr_extrafiles as XF

_HERE = os.path.dirname(os.path.abspath(__file__))
FILE = "project.json"
FOLDERS = ("textures", "sounds", "database", "texts", "movies")
MAKE = (os.path.join("textures", "lm"), os.path.join("sounds", "music"))
NOT_GAME = (".bak", ".tmp", ".json", ".png", ".psd", ".xcf", ".blend", ".kra", ".db", ".zip")
KEEP = "_installed"

_stock = {}


def clean(name):
    return re.sub(r"[^A-Za-z0-9_\-]+", "_", str(name or "").strip()).strip("_")[:60]


def project_of(lg_path):
    if not lg_path:
        return None
    d = os.path.dirname(os.path.abspath(str(lg_path)))
    return d if os.path.isfile(os.path.join(d, FILE)) else None


def read_info(folder):
    try:
        with open(os.path.join(folder, FILE), encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def write_info(folder, info):
    with open(os.path.join(folder, FILE), "w", encoding="utf-8") as fh:
        json.dump(info, fh, indent=1)


def level_of(folder):
    lv = read_info(folder).get("level")
    if lv and os.path.isfile(os.path.join(folder, os.path.basename(lv))):
        return os.path.join(folder, os.path.basename(lv))
    got = sorted(f for f in os.listdir(folder) if f.lower().endswith(".lg"))
    return os.path.join(folder, got[0]) if got else None


def make_folder(mods, name, level=None):
    d = os.path.join(mods, name)
    for sub in MAKE:
        os.makedirs(os.path.join(d, sub), exist_ok=True)
    info = read_info(d)
    info.update(name=name, level=level or name + ".lg", version=1)
    write_info(d, info)
    return d


def projects(mods):
    if not mods or not os.path.isdir(mods):
        return []
    return [os.path.join(mods, n) for n in sorted(os.listdir(mods), key=str.lower)
            if not n.startswith("_") and os.path.isfile(os.path.join(mods, n, FILE))]


def game_files(folder):
    out = []
    for top in FOLDERS:
        for dp, _d, files in os.walk(os.path.join(folder, top)):
            for fn in files:
                if os.path.splitext(fn)[1].lower() not in NOT_GAME:
                    p = os.path.join(dp, fn)
                    out.append((os.path.relpath(p, folder).replace("\\", "/"), p))
    return sorted(out, key=lambda t: t[0].lower())


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def crc(path):
    c = 0
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            c = zlib.crc32(b, c)
    return c & 0xFFFFFFFF


def stock():
    if not _stock:
        try:
            with open(os.path.join(_HERE, "wr_stockfiles.json"), encoding="utf-8") as fh:
                _stock.update(json.load(fh))
        except (OSError, ValueError):
            _stock["files"] = {}
    return _stock["files"]


def stock_key(rel):
    top, _, rest = rel.replace("\\", "/").lower().partition("/")
    return top + "/" + rest.rsplit("/", 1)[-1]


def is_stock(rel, path):
    got = stock().get(stock_key(rel))
    if got is None:
        return None
    size = os.path.getsize(path)
    return any(size == g[0] for g in got) and [size, crc(path)] in got


def game_path(game, rel):
    import wr_gamedir as G
    cur = game
    parts = rel.replace("\\", "/").split("/")
    for p in parts[:-1]:
        cur = G.subdir(cur, p) or os.path.join(cur, p)
    return os.path.join(cur, parts[-1])


class Installed(object):

    def __init__(self, game):
        self.game = game
        self.root = os.path.join(game, "mods", KEEP)
        self.path = os.path.join(self.root, "files.json")
        self.files = {}
        try:
            with open(self.path, encoding="utf-8") as fh:
                self.files = dict(json.load(fh).get("files") or {})
        except (OSError, ValueError):
            if os.path.isfile(self.path):
                raise ValueError("%s cannot be read, so the editor does not know which files it put in the game.\n"
                                 "Nothing was changed." % self.path)

    def save(self):
        os.makedirs(self.root, exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"version": 1, "files": self.files}, fh, indent=1)
        os.replace(tmp, self.path)

    def of(self, project):
        return [r for r, e in self.files.items() if project in e["projects"]]

    def keep_original(self, rel, dst):
        base = os.path.join(self.root, "original", rel.replace("/", os.sep))
        p, n = base, 1
        while os.path.exists(p):
            n += 1
            p = "%s.%d" % (base, n)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        shutil.copy2(dst, p)
        return os.path.relpath(p, self.root).replace("\\", "/")

    def plan(self, files):
        out = []
        for rel, src in files:
            dst, e = game_path(self.game, rel), self.files.get(rel.lower())
            if os.path.isfile(dst):
                have = md5(dst)
                if have != md5(src) and not (e and e["md5"] == have):
                    out.append(rel)
        return out

    def put(self, project, files):
        done, kept = [], []
        try:
            for rel, src in files:
                key = rel.lower()
                dst, e, want = game_path(self.game, rel), self.files.get(key), md5(src)
                if os.path.isfile(dst):
                    have = md5(dst)
                    if have == want:
                        if e and project not in e["projects"]:
                            e["projects"].append(project)
                        continue
                    if not (e and e["md5"] == have):
                        b = self.keep_original(rel, dst)
                        kept.append(rel)
                        e = dict(e or {}, backup=(e or {}).get("backup") or b)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                tmp = dst + ".tmp"
                shutil.copyfile(src, tmp)
                self.files[key] = {"path": rel, "projects": [project], "md5": want, "backup": (e or {}).get("backup")}
                self.save()
                os.replace(tmp, dst)
                done.append(rel)
            want = {r.lower() for r, _s in files}
            gone = [k for k in self.of(project) if k not in want and not k.startswith("scenes/")]
            self._take(project, gone)
        finally:
            self.save()
        return done, kept

    def _take(self, project, keys):
        out, back, left = [], [], []
        for k in keys:
            e = self.files[k]
            e["projects"] = [p for p in e["projects"] if p != project]
            if e["projects"]:
                continue
            dst = game_path(self.game, e["path"])
            b = os.path.join(self.root, e["backup"].replace("/", os.sep)) if e.get("backup") else None
            if os.path.isfile(dst) and md5(dst) != e["md5"]:
                left.append(e["path"])
            elif b and os.path.isfile(b):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(b, dst + ".tmp")
                os.replace(dst + ".tmp", dst)
                os.remove(b)
                back.append(e["path"])
            elif os.path.isfile(dst):
                os.remove(dst)
                out.append(e["path"])
            del self.files[k]
        return out, back, left

    def take(self, project):
        try:
            return self._take(project, self.of(project))
        finally:
            self.save()


def _tokens(blob):
    return set(re.findall(rb"[a-z0-9_&#\-]{3,}", blob))


def _names_it(blob, stem):
    at = blob.find(stem)
    while at >= 0:
        nxt = blob[at + len(stem):at + len(stem) + 1]
        if not nxt or not re.match(rb"[a-z0-9_]", nxt):
            return True
        at = blob.find(stem, at + 1)
    return False


def collect(doc, data, game):
    import wr_gamedir as G
    st = stock()
    blob = data.lower()
    toks = _tokens(blob)
    named = {str(t).strip().lower() for t in list(doc.textures or []) + list(doc.lightmap_names or [])}
    embedded = {str(getattr(a, "name", a)).lower() for a in (doc.lptas or [])}
    out = []

    def walk(top, exts):
        d = G.subdir(game, top)
        for dp, _dirs, files in os.walk(d) if d else ():
            for fn in files:
                stem, ext = os.path.splitext(fn)
                if ext.lower() in exts:
                    p = os.path.join(dp, fn)
                    yield top + "/" + os.path.relpath(p, d).replace("\\", "/"), p, stem.lower()

    def look(top, exts):
        for rel, p, stem in walk(top, exts):
            raw = stem.encode("latin1", "replace")
            known = stock_key(rel) in st
            base = stem[:-6] if stem.endswith("_night") else None
            if known:
                hit = stem in named or raw in toks
                if hit and not is_stock(rel, p):
                    out.append((rel, p, "/lm/" in rel.lower(), "a game file you changed"))
            elif len(stem) >= 3 and (stem in named or base in named or _names_it(blob, raw)):
                out.append((rel, p, True, "yours"))

    if st:
        for rel, p, stem in walk("database", (".tpl",)):
            if stock_key(rel) not in st and stem not in embedded and _names_it(blob, stem.encode("latin1", "replace")):
                out.append((rel, p, True, "yours"))
                with open(p, "rb") as fh:
                    blob += fh.read().lower()
        toks = _tokens(blob)
        look("textures", (".pct",))
        look("sounds", (".wav", ".mp3"))
    return sorted(out, key=lambda t: (not t[2], t[0].lower()))


README = """%(name)s - a level for Will Rock

To install it, unzip everything into your Will Rock folder (the one with
bin, scenes and textures in it).

The level is scenes\\%(level)s
%(own)s"""


def share(folder, out):
    level = level_of(folder)
    if not level:
        raise ValueError("There is no level in this project yet.")
    files, skipped, replaced = [], [], []
    for rel, p in game_files(folder):
        s = is_stock(rel, p)
        if s:
            skipped.append(rel)
        else:
            files.append((rel, p))
            if s is False:
                replaced.append(rel)
    name = os.path.basename(level)
    if ("scenes/" + name.lower()) in stock():
        replaced.insert(0, "scenes/" + name)
    files.insert(0, ("scenes/" + name, level))
    for kind, p in XF.present(level):
        if XF.SET["share"].get(kind):
            sub = XF.FOLDER + "/" if XF.SET["place"] == "folder" else ""
            files.append(("scenes/" + sub + os.path.basename(p), p))
    tmp = out + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for rel, p in files:
            z.write(p, rel)
        if XF.SET["readme"]:
            own = ("\nIt replaces these files of the game, so keep a copy of them first:\n"
                   + "\n".join("  " + r.replace("/", "\\") for r in replaced) + "\n") if replaced else ""
            nm = read_info(folder).get("name") or os.path.basename(folder)
            z.writestr(clean(nm) + "_readme.txt", (README % {"name": nm, "level": name, "own": own}).replace("\n", "\r\n"))
    os.replace(tmp, out)
    return files, skipped, replaced


def export_paths(game):
    out, inside = {}, False
    try:
        with open(os.path.join(game, "bin", "willrock.ini"), encoding="latin-1") as fh:
            for ln in fh:
                s = ln.strip()
                if s.startswith("["):
                    inside = s.lower() == "[export]"
                elif inside and "=" in s and s[0] not in ";#":
                    k, v = s.split("=", 1)
                    v = v.split(";")[0].strip().strip('"').strip()
                    top = {"scnpath": "scenes", "texpath": "textures", "dbpath": "database"}.get(k.strip().lower())
                    if top and v:
                        out[top] = os.path.normpath(v if os.path.isabs(v) else os.path.join(game, "bin", v))
    except (OSError, TypeError):
        return {}
    if "scenes" not in out:
        return {}
    for top in FOLDERS:
        out.setdefault(top, os.path.join(os.path.dirname(out["scenes"]), top))
    return out


def usable(paths):
    d = paths.get("scenes") or ""
    drive = os.path.splitdrive(d)[0]
    return bool(d) and (not drive or os.path.isdir(drive + os.sep))


def export_list(folder):
    level = level_of(folder)
    if not level:
        raise ValueError("There is no level in this project yet.")
    files = [("scenes/" + os.path.basename(level), level)] + game_files(folder)
    for kind, p in XF.present(level):
        if XF.SET["share"].get(kind):
            files.append(("scenes/" + (XF.FOLDER + "/" if XF.SET["place"] == "folder" else "") + os.path.basename(p), p))
    return files


def export(files, paths):
    done = 0
    for rel, p in files:
        top, _, rest = rel.partition("/")
        dst = os.path.join(paths[top], rest.replace("/", os.sep))
        if os.path.isfile(dst) and md5(dst) == md5(p):
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(p, dst + ".tmp")
        os.replace(dst + ".tmp", dst)
        done += 1
    return done


class ProjectMixin(object):

    def pj_setup(self):
        import wr_gamedir as G
        import wr_music
        self.extra_files_load()
        wr_music.PROJECT_DIR = lambda: self.pj_sub("sounds", "music")
        G.PROJECT_DB = lambda: self.pj_sub("database")

    def pj_mods(self, make=True):
        own = self._load_cfg_value("mods_folder", None)
        game = getattr(self, "game_root", None)
        tries = [own] if own else ([os.path.join(game, "mods")] if game else []) + [os.path.join(_HERE, "mods")]
        for d in tries:
            d = os.path.normpath(d)
            if os.path.isdir(d) and os.access(d, os.W_OK):
                return d
            if make:
                try:
                    os.makedirs(d, exist_ok=True)
                    return d
                except OSError:
                    continue
        return None

    def pj_dir(self):
        p = getattr(getattr(self, "doc", None), "source_path", None)
        memo = getattr(self, "_pj_memo", None)
        if memo is None or memo[0] != p:
            memo = self._pj_memo = (p, project_of(p))
        return memo[1]

    def pj_sub(self, *parts):
        d = self.pj_dir()
        return os.path.join(d, *parts) if d else None

    def pj_folder(self, *parts):
        d = self.pj_sub(*parts)
        if d:
            os.makedirs(d, exist_ok=True)
        return d

    def pj_changed(self):
        self._pj_memo = None
        now = self.pj_dir()
        if now != getattr(self, "_pj_last", None):
            self._pj_last = now
            self.vp.invalidate_textures()
            if getattr(self, "game_dirs", None):
                self.rescan_textures()
        if now:
            self.log("Project: %s" % (read_info(now).get("name") or os.path.basename(now)))

    def pj_put(self, folder, level=False, ask=True):
        game = getattr(self, "game_root", None)
        if not game:
            messagebox.showinfo("Level projects", "Set the game folder first (Game > Set game folder).")
            return None
        try:
            import wr_ownmsg
            wr_ownmsg.refresh(folder, wr_ownmsg.game_file(self))
        except (OSError, ValueError) as ex:
            self.log("  ! own messages: %s" % ex)
        files = game_files(folder)
        if level:
            lv = level_of(folder)
            if lv:
                files.append(("scenes/" + os.path.basename(lv), lv))
        name = os.path.basename(folder)
        try:
            inst = Installed(game)
            over = inst.plan(files)
            if over and ask and not messagebox.askyesno(
                    "Put in the game", "The game already has %d of these files, with something else in them:\n\n%s%s\n\n"
                    "They are kept aside, and come back with Take out of the game. Go on?" % (
                        len(over), "\n".join(over[:12]), "\n..." if len(over) > 12 else "")):
                return None
            done, kept = inst.put(name, files)
        except (OSError, ValueError) as ex:
            messagebox.showerror("Put in the game", "The files could not be copied into the game folder:\n\n%s" % ex)
            return None
        self.log("Project %s: %d file(s) put in the game, %d were there already." % (
            name, len(done), len(files) - len(done)))
        for r in kept:
            self.log("  kept the game's own %s" % r)
        return done

    def pj_take(self, folder):
        game = getattr(self, "game_root", None)
        if not game:
            return None
        try:
            out, back, left = Installed(game).take(os.path.basename(folder))
        except (OSError, ValueError) as ex:
            messagebox.showerror("Take out of the game", str(ex))
            return None
        self.log("Project %s: took %d file(s) out of the game, put %d original(s) back." % (
            os.path.basename(folder), len(out), len(back)))
        for r in left:
            self.log("  left alone, it was changed since: %s" % r)
        return out, back, left

    def pj_ask_name(self, title, start, note):
        vals = self._form(title, [(None, note, "note", None, None), ("name", "Name", "str", start, None)])
        if not vals:
            return None
        name = clean(vals["name"])
        mods = self.pj_mods()
        if not name or not mods:
            messagebox.showerror(title, "Give it a name." if mods else "The mods folder could not be made.")
            return None
        if os.path.exists(os.path.join(mods, name)):
            messagebox.showerror(title, "There is already a folder called %s in the mods folder." % name)
            return None
        return name

    def pj_new(self):
        if not self._confirm_discard():
            return None
        name = self.pj_ask_name("New project", "my_level", "Starts an empty level with its own folder.")
        if not name:
            return None
        d = make_folder(self.pj_mods(), name)
        self._new_level(seed=True)
        self._do_save(os.path.join(d, name + ".lg"))
        return d

    def pj_from_level(self):
        import wr_lgedit_core as core
        title = "Make this level a project"
        if not self.doc.objects:
            messagebox.showinfo(title, "Open or make a level first.")
            return None
        if self.pj_dir():
            messagebox.showinfo(title, "This level already is a project.")
            return None
        old = self.doc.source_path
        stem = clean(os.path.splitext(os.path.basename(old or "my_level"))[0])
        name = self.pj_ask_name(title, stem, "The level is copied into its own folder. The one you have open now\n"
                                             "stays where it is.")
        if not name:
            return None
        found = []
        if getattr(self, "game_root", None):
            import tempfile
            self.root.config(cursor="watch")
            self.root.update_idletasks()
            tmp = tempfile.mkdtemp(prefix="wrproj_")
            try:
                data = core.save_lg_copy(self.doc, os.path.join(tmp, "level.lg"))
                found = collect(self.doc, bytes(data), self.game_root)
            finally:
                self.root.config(cursor="")
                shutil.rmtree(tmp, ignore_errors=True)
        picked = self.pj_pick(found) if found else []
        if picked is None:
            return None
        d = make_folder(self.pj_mods(), name)
        for rel, p in picked:
            dst = os.path.join(d, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(p, dst)
        self._do_save(os.path.join(d, name + ".lg"))
        self.log("Project %s made with %d file(s) of its own." % (name, len(picked)))
        return d

    def pj_pick(self, found):
        from wr_lgedit import THEME
        w = tk.Toplevel(self.root)
        w.title("Files for the project")
        w.configure(bg=THEME["bg_panel"])
        w.transient(self.root)
        f = ttk.Frame(w)
        f.pack(fill="both", expand=True, padx=12, pady=10)
        ttk.Label(f, text="The level uses these files that are not from the original game.\n"
                          "Marked ones are copied into the project. Click a line to change it.",
                  justify="left").pack(anchor="w", pady=(0, 6))
        box = ttk.Frame(f)
        box.pack(fill="both", expand=True)
        lb = tk.Listbox(box, width=84, height=min(22, max(6, len(found))), bg=THEME["bg_field"], fg=THEME["fg_text"],
                        activestyle="none", exportselection=False, selectmode="browse")
        sb = ttk.Scrollbar(box, command=lb.yview)
        lb.configure(yscrollcommand=sb.set)
        lb.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        ticks = [t[2] for t in found]

        def line(i):
            return "%s %-52s %s" % ("[x]" if ticks[i] else "[  ]", found[i][0], found[i][3])

        for i in range(len(found)):
            lb.insert("end", line(i))

        def flip(_e=None):
            for i in lb.curselection():
                ticks[i] = not ticks[i]
                lb.delete(i)
                lb.insert(i, line(i))
            lb.selection_clear(0, "end")

        lb.bind("<<ListboxSelect>>", flip)
        res = {"ok": False}

        def ok():
            res["ok"] = True
            w.destroy()

        b = ttk.Frame(f)
        b.pack(anchor="e", pady=(10, 0))
        ttk.Button(b, text="Make the project", command=ok).pack(side="left", padx=(0, 6))
        ttk.Button(b, text="Cancel", command=w.destroy).pack(side="left")
        w.bind("<Escape>", lambda _e: w.destroy())
        w.pj = dict(ok=ok, ticks=ticks, found=found)
        self._pj_pick_win = w
        w.grab_set()
        self.root.wait_window(w)
        return [(r, p) for (r, p, _t, _w), t in zip(found, ticks) if t] if res["ok"] else None

    def pj_share(self, folder):
        name = os.path.basename(folder)
        if self.pj_dir() == folder and self.doc.dirty:
            if not messagebox.askyesno("Share", "The level has changes that are not saved. Save it first?"):
                return None
            self._do_save(self.doc.source_path)
        out = filedialog.asksaveasfilename(title="Share as zip", defaultextension=".zip", initialfile=name + ".zip",
                                           initialdir=os.path.dirname(folder), filetypes=[("Zip", "*.zip")])
        if not out:
            return None
        try:
            files, skipped, replaced = share(folder, out)
        except (OSError, ValueError) as ex:
            messagebox.showerror("Share", str(ex))
            return None
        self.log("Shared %s: %d file(s), %.1f MB." % (out, len(files), os.path.getsize(out) / 1048576.0))
        if skipped:
            self.log("  left out %d unchanged game file(s), everybody has those" % len(skipped))
        if replaced:
            self.log("  replaces %d file(s) of the game: %s" % (len(replaced), ", ".join(replaced[:6])))
        return out

    def pj_export(self, folder):
        paths = export_paths(getattr(self, "game_root", None))
        use = usable(paths) and messagebox.askyesnocancel(
            "Export to folder", "Export to %s?\n\nThat is the [Export] folder in the game's willrock.ini.\n"
            "No lets you pick another folder." % os.path.dirname(paths["scenes"]))
        if use is None:
            return None
        if not use:
            d = filedialog.askdirectory(title="Export to folder", initialdir=self._load_cfg_value("export_folder", None))
            if not d:
                return None
            d = os.path.normpath(d)
            self._save_cfg_value("export_folder", d)
            paths = {t: os.path.join(d, t) for t in ("scenes",) + FOLDERS}
        try:
            files = export_list(folder)
            over = []
            for rel, p in files:
                top, _, rest = rel.partition("/")
                q = os.path.join(paths[top], rest.replace("/", os.sep))
                if os.path.isfile(q) and md5(q) != md5(p):
                    over.append(rel)
            if over and not messagebox.askyesno(
                    "Export to folder", "These files are there already and get replaced:\n\n%s%s\n\nGo on?" % (
                        "\n".join(over[:12]), "\n..." if len(over) > 12 else "")):
                return None
            n = export(files, paths)
        except (OSError, ValueError) as ex:
            messagebox.showerror("Export to folder", str(ex))
            return None
        self.log("Exported %s to %s: %d file(s), %d were the same already." % (
            os.path.basename(folder), os.path.dirname(paths["scenes"]), n, len(files) - n))
        return n

    def pj_open(self, folder):
        lv = level_of(folder)
        if not lv:
            messagebox.showinfo("Level projects", "There is no level in this project yet.")
            return
        if self._confirm_discard():
            try:
                self._load_level(lv)
            except Exception as ex:
                messagebox.showerror("Open failed", str(ex))

    def projects_dialog(self):
        from wr_lgedit import THEME
        old = getattr(self, "_pj_win", None)
        if old is not None and old.winfo_exists():
            old.lift()
            old.pj["fill"]()
            return old
        w = self._pj_win = tk.Toplevel(self.root)
        w.title("Level projects")
        w.configure(bg=THEME["bg_panel"])
        w.transient(self.root)
        f = ttk.Frame(w)
        f.pack(fill="both", expand=True, padx=12, pady=10)
        ttk.Label(f, text="Each level has its own folder in the mods folder, with its textures, lightmaps and sounds.\n"
                          "Playtest copies them into the game for you.", justify="left").pack(anchor="w")
        top = ttk.Frame(f)
        top.pack(fill="x", pady=(8, 6))
        where = ttk.Label(top, font=THEME["font_small"], foreground=THEME["fg_dim"])
        where.pack(side="left")
        mid = ttk.Frame(f)
        mid.pack(fill="both", expand=True)
        lb = tk.Listbox(mid, width=52, height=14, bg=THEME["bg_field"], fg=THEME["fg_text"], activestyle="none",
                        exportselection=False)
        lb.pack(side="left", fill="both", expand=True)
        side = ttk.Frame(mid)
        side.pack(side="left", fill="y", padx=(10, 0))
        rows = []

        def fill(pick=None):
            keep = pick or cur()
            mods = self.pj_mods()
            where.config(text=mods or "(no mods folder)")
            rows[:] = projects(mods)
            lb.delete(0, "end")
            inst = {}
            try:
                if getattr(self, "game_root", None):
                    inst = Installed(self.game_root)
            except ValueError as ex:
                self.log(str(ex))
            for i, d in enumerate(rows):
                n = os.path.basename(d)
                inside = bool(inst and inst.of(n))
                lb.insert("end", "%s   %d file(s)%s%s" % (n, len(game_files(d)), ", in the game" if inside else "",
                                                         "   (open)" if d == self.pj_dir() else ""))
                if d == (keep or self.pj_dir()):
                    lb.selection_set(i)

        def cur():
            i = lb.curselection()
            return rows[i[0]] if i and i[0] < len(rows) else None

        def on_it(fn):
            def go():
                d = cur()
                if d is None:
                    messagebox.showinfo("Level projects", "Pick a project in the list first.", parent=w)
                    return
                fn(d)
                if w.winfo_exists():
                    fill()
            return go

        def plain(fn):
            def go():
                got = fn()
                if w.winfo_exists():
                    fill(got)
            return go

        def change():
            d = filedialog.askdirectory(title="Mods folder", initialdir=self.pj_mods() or None, parent=w)
            if d:
                self._save_cfg_value("mods_folder", os.path.normpath(d))
                fill()

        ttk.Button(top, text="Change\u2026", command=change).pack(side="right")
        for row in ((("New project\u2026", plain(self.pj_new)),
                     ("Make this level a project\u2026", plain(self.pj_from_level))),
                    (("Open level", on_it(self.pj_open)), ("Open folder", on_it(lambda d: os.startfile(d)))),
                    (("Put in the game", on_it(lambda d: self.pj_put(d, level=True))),
                     ("Take out of the game", on_it(self.pj_take))),
                    (("Share as zip\u2026", on_it(self.pj_share)), ("Export to folder\u2026", on_it(self.pj_export)),
                     ("Extra files\u2026", self.extra_files_dialog))):
            for text, fn in row:
                ttk.Button(side, text=text, command=fn).pack(fill="x", pady=1)
            ttk.Frame(side, height=8).pack()
        lb.bind("<Double-Button-1>", lambda _e: on_it(self.pj_open)())
        w.bind("<Escape>", lambda _e: w.destroy())
        w.pj = dict(fill=fill, list=lb, rows=rows)
        fill()
        return w
