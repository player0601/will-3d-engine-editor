
import os
import threading

SUBDIRS = ("bin", "database", "levels", "movies", "register", "saves",
           "scenes", "screenshots", "sounds", "texts", "textures")

LEVEL_EXTS = (".lg",)
TPL_EXTS = (".tpl",)
TEX_EXTS = (".pct",)
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".tga", ".dds")


def looks_like_game_root(path):
    if not path or not os.path.isdir(path):
        return False
    have = {d.lower() for d in os.listdir(path)
            if os.path.isdir(os.path.join(path, d))}
    core = {"textures", "scenes"}
    return bool(core & have) and len(have & set(SUBDIRS)) >= 2


def subdir(root, name):
    if not root or not os.path.isdir(root):
        return None
    want = name.lower()
    try:
        for d in os.listdir(root):
            if d.lower() == want and os.path.isdir(os.path.join(root, d)):
                return os.path.join(root, d)
    except OSError:
        pass
    return None


def layout(root):
    return {n: subdir(root, n) for n in SUBDIRS}


def find_tpl(root, name):
    if not root or not name:
        return None
    want = os.path.splitext(str(name).strip())[0].lower()
    if not want:
        return None
    own = PROJECT_DB() if PROJECT_DB else None
    if own and os.path.isfile(os.path.join(own, want + ".tpl")):
        return os.path.join(own, want + ".tpl")
    cache = _TPL_INDEX.get(root)
    if cache is None:
        cache = {}
        for base in (subdir(root, "database"), subdir(root, "scenes"), root):
            if not base or not os.path.isdir(base):
                continue
            for dirpath, _dirs, files in os.walk(base):
                if base == root:
                    _dirs[:] = [d for d in _dirs if d.lower() != "mods"]
                for f in files:
                    if f.lower().endswith(TPL_EXTS):
                        cache.setdefault(os.path.splitext(f)[0].lower(),
                                         os.path.join(dirpath, f))
        _TPL_INDEX[root] = cache
    return cache.get(want)


_TPL_INDEX = {}
PROJECT_DB = None


def find_default_root():
    cands = []
    for base in (r"C:\Program Files (x86)", r"C:\Program Files",
                 r"D:\Program Files (x86)", r"D:\Games", r"C:\Games"):
        cands.append(os.path.join(base, "Ubi Soft", "Saber Interactive",
                                  "Will Rock"))
        cands.append(os.path.join(base, "Will Rock"))
    for c in cands:
        if looks_like_game_root(c):
            return c
    return None


class TextureIndex:

    def __init__(self):
        self.entries = []
        self.by_name = {}
        self.folders = []
        self.root = None
        self.scanning = False
        self._lock = threading.Lock()

    def clear(self):
        with self._lock:
            self.entries = []
            self.by_name = {}
            self.folders = []

    def scan(self, tex_root, extra_roots=(), on_done=None, background=True, first=None):
        self.root = tex_root

        def work():
            found = []
            seen = set()
            roots = [r for r in (first, tex_root) + tuple(extra_roots or ())
                     if r and os.path.isdir(r)]
            exts = TEX_EXTS + IMAGE_EXTS
            for r in roots:
                for dirpath, _dirs, files in os.walk(r):
                    rel = os.path.relpath(dirpath, r)
                    rel = "" if rel == "." else rel.replace("\\", "/")
                    for fn in files:
                        stem, ext = os.path.splitext(fn)
                        if ext.lower() not in exts:
                            continue
                        key = stem.lower()
                        if key in seen:
                            continue
                        seen.add(key)
                        found.append((stem, os.path.join(dirpath, fn), rel))
            found.sort(key=lambda e: (e[2].lower(), e[0].lower()))
            with self._lock:
                self.entries = found
                self.by_name = {e[0].lower(): e[1] for e in found}
                self.folders = sorted({e[2] for e in found})
            self.scanning = False
            if on_done:
                try:
                    on_done(len(found))
                except Exception:
                    pass

        self.scanning = True
        if background:
            t = threading.Thread(target=work, daemon=True)
            t.start()
            return t
        work()
        return None

    def filtered(self, query="", folder=None):
        q = (query or "").strip().lower()
        with self._lock:
            src = list(self.entries)
        out = []
        for name, path, rel in src:
            if folder not in (None, "", "(all)") and rel != folder:
                continue
            if q and q not in name.lower():
                continue
            out.append((name, path, rel))
        return out

    def path_for(self, name):
        with self._lock:
            return self.by_name.get((name or "").strip().lower())

    def __len__(self):
        return len(self.entries)


def load_thumbnail(path, size=96):
    ext = os.path.splitext(path)[1].lower()
    img = None
    if ext == ".pct":
        try:
            import pct_writer as PW
            hdr = PW.read_pct_rgb888_header(path)
            if hdr.get("format") == PW.PCT_FORMAT_RGB888:
                w, h, rgba = PW.read_pct_rgb888(path)
                from PIL import Image
                img = Image.frombytes("RGBA", (w, h), bytes(rgba))
        except Exception:
            img = None
        if img is None:
            try:
                import wrtexload
                base = os.path.splitext(os.path.basename(path))[0]
                img = wrtexload.load_texture_image(base, {}, {base.lower(): path})
            except Exception:
                img = None
    else:
        try:
            from PIL import Image
            img = Image.open(path)
            img.load()
        except Exception:
            img = None
    if img is None:
        return None
    try:
        from PIL import Image
        img = img.convert("RGB")
        img.thumbnail((size, size), Image.LANCZOS)
    except Exception:
        return None
    return img
