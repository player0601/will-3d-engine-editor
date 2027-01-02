import json
import os
import re
import shutil
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

_HERE = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.join(_HERE, "autosave")
STAMP = re.compile(r"^\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d$")
KEEP = 5
LEVELS = 20
MINUTES = 3


def _lock(path):
    fh = open(path, "a+b")
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return fh
    except OSError:
        fh.close()
        return None


def _unlock(fh):
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
    except OSError:
        pass
    fh.close()


def copies(base):
    d = os.path.join(FOLDER, base)
    if not os.path.isdir(d):
        return []
    return [os.path.join(d, n) for n in sorted(os.listdir(d)) if STAMP.match(n)]


def _drop(folder):
    a = os.path.normcase(os.path.realpath(folder))
    if a.startswith(os.path.normcase(os.path.realpath(FOLDER)) + os.sep) and STAMP.match(os.path.basename(folder)):
        shutil.rmtree(folder, ignore_errors=True)


def prune(base, spare=()):
    spare = {os.path.normcase(os.path.abspath(p)) for p in spare}
    for d in copies(base)[:-KEEP]:
        if os.path.normcase(os.path.abspath(d)) not in spare:
            _drop(d)
    names = [n for n in os.listdir(FOLDER) if n != base and copies(n)]
    names.sort(key=lambda n: os.path.basename(copies(n)[-1]))
    for n in names[:-(LEVELS - 1)] if len(names) >= LEVELS else []:
        left = copies(n)
        if any(os.path.normcase(os.path.abspath(d)) in spare for d in left):
            continue
        for d in left:
            _drop(d)
        try:
            os.rmdir(os.path.join(FOLDER, n))
        except OSError:
            pass


class Session(object):

    def __init__(self):
        os.makedirs(FOLDER, exist_ok=True)
        self.id = "%d_%d" % (os.getpid(), int(time.time() * 1000) % 1000000000)
        self.lock_path = os.path.join(FOLDER, "session_%s.lock" % self.id)
        self.info_path = os.path.join(FOLDER, "session_%s.json" % self.id)
        self.lock = _lock(self.lock_path)

    def note(self, level, copy):
        import wr_lgedit_core as core
        core.write_file(self.info_path, json.dumps({"level": level, "copy": copy, "time": time.time()}).encode("utf-8"))

    def clear(self):
        try:
            os.remove(self.info_path)
        except OSError:
            pass

    def close(self):
        self.clear()
        if self.lock is not None:
            _unlock(self.lock)
            self.lock = None
        try:
            os.remove(self.lock_path)
        except OSError:
            pass


def crashed():
    out = []
    if not os.path.isdir(FOLDER):
        return out
    for n in sorted(os.listdir(FOLDER)):
        if not (n.startswith("session_") and n.endswith(".lock")):
            continue
        p = os.path.join(FOLDER, n)
        fh = _lock(p)
        if fh is None:
            continue
        _unlock(fh)
        info = p[:-5] + ".json"
        got = None
        try:
            with open(info, encoding="utf-8") as f:
                got = json.load(f)
        except (OSError, ValueError):
            pass
        if got and os.path.isfile(got.get("copy") or ""):
            out.append(dict(got, files=[p, info]))
        else:
            forget({"files": [p, info]})
    return out


def waiting():
    out = []
    for n in os.listdir(FOLDER) if os.path.isdir(FOLDER) else ():
        if n.startswith("session_") and n.endswith(".json"):
            try:
                with open(os.path.join(FOLDER, n), encoding="utf-8") as f:
                    out.append(os.path.dirname(json.load(f).get("copy") or ""))
            except (OSError, ValueError):
                pass
    return out


def forget(item):
    for p in item["files"]:
        try:
            os.remove(p)
        except OSError:
            pass


class AutosaveMixin(object):

    def autosave_start(self):
        self._as = None
        self._as_token = None
        self._as_due = time.time() + 60.0 * max(1, self.autosave_minutes())
        self._as_error = None
        try:
            self._as_found = crashed()
            self._as = Session()
        except OSError as ex:
            self._as_found = []
            self.log("Autosave is off: cannot write to %s (%s)" % (FOLDER, ex))
            return
        self.root.bind("<Destroy>", self._autosave_end, add="+")
        if self._as_found:
            self.root.after(700, self.autosave_offer)
        self.root.after(5000, self._autosave_tick)

    def autosave_minutes(self):
        v = self._load_cfg_value("autosave_minutes", MINUTES, want=(int, float), own_only=True)
        return max(0, min(120, v))

    def _autosave_end(self, e=None):
        if e is not None and e.widget is not self.root:
            return
        if self._as is not None:
            self._as.close()
            self._as = None

    def _autosave_mark(self):
        u = self._undo[-1] if self._undo else None
        return id(self.doc), id(u), len(self._undo), len(self._redo)

    def _autosave_busy(self):
        vp = self.vp
        try:
            if self.root.grab_current() is not None:
                return True
        except Exception:
            return True
        if getattr(vp, "_modal", None) or getattr(vp, "_hold", False) or getattr(vp, "_rlast", None):
            return True
        if os.name == "nt":
            import ctypes
            u = ctypes.windll.user32
            if any(u.GetAsyncKeyState(k) & 0x8000 for k in (1, 2, 4)):
                return True

            class Last(ctypes.Structure):
                _fields_ = [("size", ctypes.c_uint), ("time", ctypes.c_uint)]
            la = Last(ctypes.sizeof(Last), 0)
            if u.GetLastInputInfo(ctypes.byref(la)):
                idle = (ctypes.windll.kernel32.GetTickCount() - la.time) & 0xFFFFFFFF
                if idle < 1500 and time.time() < self._as_due + 90:
                    return True
        return False

    def _autosave_tick(self):
        if self._as is None:
            return
        try:
            every = self.autosave_minutes()
            if not self.doc.dirty:
                self._as.clear()
                self._as_token = None
                self._as_due = time.time() + 60.0 * max(1, every)
            elif every and time.time() >= self._as_due and not self._autosave_busy():
                if self._as_token == self._autosave_mark():
                    self._as_due = time.time() + 60.0 * every
                else:
                    self.autosave_now()
        finally:
            self.root.after(1000, self._autosave_tick)

    def autosave_now(self):
        import wr_lgedit_core as core
        import wr_tools2 as T2
        every = self.autosave_minutes()
        t0 = time.time()
        src = self.doc.source_path
        name = os.path.basename(src or "level.lg")
        base = os.path.splitext(name)[0]
        d = os.path.join(FOLDER, base, time.strftime("%Y-%m-%d_%H-%M-%S"))
        mark = self._autosave_mark()
        try:
            os.makedirs(d, exist_ok=True)
            to = os.path.join(d, name)
            warned = list(getattr(self.doc, "_tex_warnings", None) or [])
            try:
                core.save_lg(self.doc, to)
                T2.prim_save(self.doc, to)
            finally:
                self.doc.source_path = src
                self.doc.dirty = True
                self.doc._tex_warnings = warned
            self._as.note(src, to)
            self._as_token = mark
            self._as_error = None
            prune(base, [d] + waiting())
        except Exception as ex:
            _drop(d)
            if str(ex) != self._as_error:
                self._as_error = str(ex)
                self.log("Autosave did not work: %s" % ex)
            to = None
        took = time.time() - t0
        self._as_due = time.time() + max(60.0 * every, took * 60.0)
        if to:
            self.log("Autosaved a copy of %s (%.1f s). Your level file is not touched." % (name, took))
        return to

    def autosave_open(self, copy, level=None):
        import wr_tools2 as T2
        self._load_level(copy)
        self.doc.source_path = level if level and os.path.isdir(os.path.dirname(level)) else None
        if self.doc.source_path:
            T2.prim_load(self.doc, copy)
        self.doc.dirty = True
        self.pj_changed()
        self.views_changed()

    def autosave_offer(self):
        for it in self._as_found:
            lv = it.get("level")
            nm = os.path.basename(lv or it["copy"])
            when = time.strftime("%H:%M on %d.%m.", time.localtime(it.get("time") or 0))
            got = messagebox.askyesnocancel(
                "Unsaved work found",
                "The editor did not close properly last time, and %s had changes that were not saved.\n\n"
                "There is an autosaved copy from %s. Open it?\n\n"
                "Yes  = Open the copy. Your level file changes only when you save\n"
                "No   = Leave it. It stays in File > Open an autosaved copy\n"
                "Cancel = Ask again next time" % (nm, when))
            if got is None:
                continue
            if got and not self._confirm_discard():
                continue
            if got:
                try:
                    self.autosave_open(it["copy"], lv)
                    self.log("Opened the autosaved copy of %s from %s. Save to keep it." % (nm, when))
                except Exception as ex:
                    messagebox.showerror("Open failed", str(ex))
                    continue
            forget(it)
            if got:
                break
        self._as_found = []

    def autosave_pick(self):
        if not self._confirm_discard():
            return
        base = os.path.splitext(os.path.basename(self.doc.source_path or ""))[0]
        have = copies(base) if base else []
        p = filedialog.askopenfilename(title="Autosaved copies (newest %d of each level)" % KEEP,
                                       initialdir=os.path.dirname(have[-1]) if have else FOLDER,
                                       filetypes=[("Will Rock level", "*.lg")])
        if not p:
            return
        try:
            self.autosave_open(p)
            self.log("Opened the copy %s. Save it under a name of your own." % os.path.basename(p))
        except Exception as ex:
            messagebox.showerror("Open failed", str(ex))

    def autosave_row(self, frm, row):
        from wr_lgedit import THEME
        v = tk.StringVar(value="%g" % self.autosave_minutes())
        ttk.Label(frm, text="Autosave a copy every (minutes)").grid(row=row, column=0, sticky="w")
        tk.Spinbox(frm, textvariable=v, from_=0, to=120, width=6, bg=THEME["bg_field"], fg=THEME["fg_text"],
                   insertbackground=THEME["fg_text"]).grid(row=row, column=1, sticky="w", padx=(6, 0))
        ttk.Label(frm, text="0 turns it off. Your level file is never touched; copies go to the autosave folder.",
                  font=THEME["font_small"], foreground=THEME["fg_dim"]).grid(
            row=row + 1, column=0, columnspan=2, sticky="w", pady=(2, 8))

        def keep():
            try:
                n = max(0.0, min(120.0, float(v.get())))
            except ValueError:
                return
            self._save_cfg_value("autosave_minutes", n)
            self._as_due = min(self._as_due, time.time() + 60.0 * n) if n else self._as_due
        return keep
