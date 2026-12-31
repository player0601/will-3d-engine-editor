import os
import threading
import time
import tkinter as tk

import wr_bakefast as BF

SMALL = 1 << 20
WIDE = 360


class LoadWindow(object):

    def __init__(self, root, title, name, theme):
        self.win = None
        self.last = None
        self.at = 0.0
        try:
            self._build(root, title, name, theme)
        except Exception:
            self.close()

    def _build(self, root, title, name, theme):
        win = self.win = tk.Toplevel(root)
        win.withdraw()
        win.title(title)
        win.configure(bg=theme["bg_panel"])
        win.resizable(False, False)
        win.protocol("WM_DELETE_WINDOW", lambda: None)
        tk.Label(win, text=name, bg=theme["bg_panel"], fg=theme["accent"], font=theme["font_head"],
                 anchor="w").pack(fill="x", padx=16, pady=(14, 2))
        self.text = tk.Label(win, text="Starting", bg=theme["bg_panel"], fg=theme["fg_text"],
                             font=theme["font_small"], anchor="w")
        self.text.pack(fill="x", padx=16)
        self.bar = tk.Canvas(win, width=WIDE, height=14, bg=theme["bg_field"], highlightthickness=1,
                             highlightbackground=theme["fg_dim"])
        self.bar.pack(padx=16, pady=(8, 16))
        self.fill = self.bar.create_rectangle(0, 0, 0, 16, fill=theme["accent"], width=0)
        win.update_idletasks()
        w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        x = root.winfo_rootx() + (root.winfo_width() - w) // 2
        y = root.winfo_rooty() + (root.winfo_height() - h) // 2
        win.geometry("+%d+%d" % (max(0, x), max(0, y)))
        win.transient(root)
        win.deiconify()
        win.lift()
        try:
            win.grab_set()
        except Exception:
            pass
        win.update()

    def step(self, part, text):
        if self.win is None:
            return
        try:
            self.at = max(self.at, min(1.0, float(part)))
            now = (int(self.at * WIDE), text)
            if now == self.last:
                return
            self.last = now
            self.text.configure(text=text)
            self.bar.coords(self.fill, 0, 0, now[0] + 1, 16)
            self.win.update_idletasks()
        except Exception:
            self.close()

    def close(self):
        win, self.win = self.win, None
        if win is None:
            return
        try:
            win.grab_release()
        except Exception:
            pass
        try:
            win.destroy()
        except Exception:
            pass


class NoWindow(object):

    def step(self, part, text):
        pass

    def close(self):
        pass


class BakeWindow(LoadWindow):

    STAGES = {"Laying out the surfaces": (0.0, 0.14), "Fitting them on the pages": (0.14, 0.18),
              "Smoothing": (0.18, 0.3), "Getting the shadows ready": (0.3, 0.35), "Lighting": (0.35, 0.95),
              "Finishing": (0.95, 1.0)}

    def __init__(self, root, name, theme):
        self.root = root
        self.stop = False
        self.off = False
        self.part, self.parts = 0, 1
        self.now = (0.0, "Starting")
        self.range = (0.0, 0.0)
        self.label = "Starting"
        LoadWindow.__init__(self, root, "Baking the lightmap", name, theme)
        if self.win is not None:
            b = self.button = tk.Button(self.win, text="Cancel", command=self.cancel, bg=theme["bg_field"],
                                        fg=theme["fg_text"], relief="flat", padx=14)
            b.pack(pady=(0, 14))
            self.win.protocol("WM_DELETE_WINDOW", self.cancel)
            self.win.bind("<Escape>", lambda _e: self.cancel())
            self.win.focus_force()

    def cancel(self):
        self.stop = True
        self.button.configure(state="disabled", text="Stopping")

    def part_of(self, k, n):
        self.part, self.parts = k, n

    def _put(self, at, text):
        if self.stop:
            raise BF.Cancelled()
        self.now = ((self.part + at) / self.parts, text)

    def stage(self, text):
        self.label = text
        self.range = self.STAGES.get(text, (self.range[1], self.range[1]))
        self._put(self.range[0], text)

    def __call__(self, i, n):
        k = i / float(max(1, n))
        a, b = self.range
        self._put(a + (b - a) * k, "%s %d%%" % (self.label, int(k * 100)))

    def run(self, fn):
        if self.win is None:
            return fn()
        got = {}

        def work():
            try:
                got["out"] = fn()
            except BaseException as ex:
                got["error"] = ex
        t = threading.Thread(target=work, daemon=True)
        try:
            self.root.attributes("-disabled", True)
            self.off = True
        except tk.TclError:
            pass
        t.start()
        try:
            while t.is_alive():
                at, text = self.now
                self.step(at, text)
                self.root.update()
                t.join(0.03)
        finally:
            self.stop = self.stop or t.is_alive()
            t.join()
            self.enable()
        if "error" in got:
            raise got["error"]
        return got["out"]

    def enable(self):
        if self.off:
            self.off = False
            self.root.attributes("-disabled", False)

    def close(self):
        self.enable()
        LoadWindow.close(self)


def for_doc(root, title, path, theme, doc):
    if len(getattr(doc, "_source_bytes", None) or b"") < SMALL and sum(len(o.faces or ()) for o in doc.objects) < 8000:
        return NoWindow()
    return LoadWindow(root, title, os.path.basename(path), theme)


def for_file(root, title, path, theme):
    try:
        if os.path.getsize(path) < SMALL:
            return NoWindow()
    except OSError:
        return NoWindow()
    return LoadWindow(root, title, os.path.basename(path), theme)
