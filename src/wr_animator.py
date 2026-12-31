import json
import os
import re
import shutil
import time
import tkinter as tk
from tkinter import ttk, messagebox

import numpy as np

import wr_clip as C
import wr_hold as H
import wr_modelview as MV
import wr_tplfile as T

HELP = """MAKE AN ANIMATION
1  Pick what to start from: a still pose, or one of the model's own animations.
2  Click a joint in the picture (or in the list).
3  Turn (R): drag a coloured ring. Move (G): drag anywhere. Pull (P): drag a hand or
   foot and the arm or leg follows.
4  Click another time on the ruler and pose it again. Every change sets a key.
5  Space plays it. Save writes it into a .tpl the game can play.

THE WAY SFM ANIMATORS WORK
Blocking first: set 'Between keys' to blocking and make only the main poses.
Switch to smooth when the timing is right.
Then polish with a time selection: tick 'Change a stretch of time' and drag on the
lower band. The bright part changes fully, the slopes blend in and out (drag their
ends). Turning a joint now shifts the whole stretch and keeps its detail.
Hold: select the stretch, stand on the pose you want, press 'Hold this pose'.
'Follow later' makes the hand lag behind the arm, so all does not move at once.
Lock feet: pick a foot, press L. Now move the pelvis and the foot stays put.

MOUSE
Left: pick, turn, move.  Right (or left beside the model): turn around it.
Alt+right: tilt the view.
Shift+right (or middle): slide up, down, sideways.  Wheel: closer / further.
Page Up, Page Down: higher / lower.  Home: show the whole model.

KEYS
M or K  key this joint        Shift+K  key every joint
R G P   turn, move, pull      L        lock / unlock the joint in place
Left, Right  one frame        Up, Down  previous / next key
Hold a weapon: puts a weapon model in a hand, at the size and place
the game uses. It becomes a joint, so you can move and turn it too.

Click empty space, or Esc: select nothing.

Space   play / stop           Del      remove the key here
        With no keys yet, Space plays the animation in 'Start from'.
Ctrl+Z, Ctrl+Y  undo, redo    Ctrl+C, Ctrl+V  copy, paste the pose
Hold Shift over the ruler to peek at a time without moving the playhead."""

PRESETS = (("Hold this pose", 0), ("Smooth", 3), ("Follow later", 1), ("Shake", 3), ("Stronger / weaker", 130),
           ("Start pose", 0), ("Backwards", 0))


def stock_name(name):
    try:
        import wr_project as PJ
        return ("database/" + name.lower() + ".tpl") in PJ.stock()
    except Exception:
        return False


STATIC = "static pose (T or A pose)"


class AnimatorWindow(object):

    def __init__(self, app, path, snia=None, sequence=None):
        from wr_lgedit import THEME
        self.app, self.TH, self.snia = app, THEME, snia
        self.model = T.load(path)
        self.clip = C.Clip(self.model)
        self.head = 0
        self.picked = None
        self.tool = "turn"
        self.locked = set()
        self.sel = None
        self.undo, self.redo = [], []
        self.click = None
        self.watching = None
        self.playing = False
        self.drag = None
        self.peek = None
        self.saved = True
        self.copied = None
        w = self.win = tk.Toplevel(app.root)
        w.title("Animate - " + os.path.basename(path))
        w.configure(bg=THEME["bg_panel"])
        w.geometry("1200x%d" % min(860, w.winfo_screenheight() - 90))
        w.protocol("WM_DELETE_WINDOW", self.close)
        self._build()
        self.view.set_model(self.model)
        self.view.show_bones = True
        self.fill_bones()
        qs = [q.name for q in self.model.sequences()]
        self.start_box.config(values=[STATIC] + qs)
        self.start_v.set(sequence if sequence in qs else (qs[0] if qs else STATIC))
        self.start_from(copy_all=False, ask=False)
        self.name_v.set(self.free_name())
        w.update_idletasks()
        w.after(60, self.first_draw)

    def first_draw(self):
        if self.win.winfo_exists():
            self.show()
            self.view.frame_all()

    def _build(self):
        w, TH = self.win, self.TH
        top = ttk.Frame(w)
        top.pack(fill="x", padx=6, pady=(6, 2))
        ttk.Label(top, text="Start from").pack(side="left")
        self.start_v = tk.StringVar()
        self.start_box = ttk.Combobox(top, textvariable=self.start_v, state="readonly", width=24)
        self.start_box.pack(side="left", padx=4)
        self.start_box.bind("<<ComboboxSelected>>", lambda _e: self.playing and self.watching and (self.play(), self.play()))
        ttk.Button(top, text="Its first pose", command=lambda: self.start_from(False)).pack(side="left")
        ttk.Button(top, text="Static pose", command=self.from_static).pack(side="left", padx=(4, 0))
        ttk.Button(top, text="Copy the animation", command=lambda: self.start_from(True)).pack(side="left", padx=4)
        ttk.Button(top, text="Open my keys\u2026", command=self.open_keys).pack(side="left")
        ttk.Button(top, text="New animation", command=self.new_one).pack(side="left", padx=4)
        ttk.Button(top, text="Help", command=self.help).pack(side="right")
        ttk.Button(top, text="Save\u2026", command=self.save).pack(side="right", padx=4)
        self.name_v = tk.StringVar()
        tk.Entry(top, textvariable=self.name_v, width=18, bg=TH["bg_field"], fg=TH["fg_text"],
                 insertbackground=TH["fg_text"]).pack(side="right")
        ttk.Label(top, text="Name").pack(side="right", padx=4)

        low = ttk.Frame(w)
        low.pack(side="bottom", fill="x", padx=6, pady=(2, 6))
        mid = ttk.Frame(w)
        mid.pack(fill="both", expand=True, padx=6)
        left = ttk.Frame(mid)
        left.pack(side="left", fill="y")
        ttk.Label(left, text="Joints").pack(anchor="w")
        ttk.Button(left, text="Hold a weapon\u2026", command=self.hold).pack(side="bottom", fill="x", pady=(4, 0))
        box = ttk.Frame(left)
        box.pack(fill="both", expand=True)
        ttk.Style(w).configure("Joints.Treeview", indent=9)
        self.tree = ttk.Treeview(box, show="tree", selectmode="browse", style="Joints.Treeview")
        self.tree.column("#0", width=230)
        sb = ttk.Scrollbar(box, command=self.tree.yview)
        self.tree.config(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._tree_pick)

        right = ttk.Frame(mid)
        right.pack(side="right", fill="y", padx=(6, 0))
        tools = ttk.LabelFrame(right, text="Tool")
        tools.pack(fill="x")
        self.tool_v = tk.StringVar(value="turn")
        for t, lab in (("turn", "Turn (R)"), ("move", "Move (G)"), ("pull", "Pull a hand or foot (P)")):
            ttk.Radiobutton(tools, text=lab, value=t, variable=self.tool_v, command=self.set_tool).pack(anchor="w", padx=4)
        self.local_v = tk.BooleanVar(value=True)
        ttk.Checkbutton(tools, text="Rings follow the joint", variable=self.local_v, command=self.set_tool).pack(anchor="w", padx=4)
        ttk.Button(tools, text="Lock in place (L)", command=self.lock).pack(fill="x", padx=4, pady=2)
        keys = ttk.LabelFrame(right, text="Keys")
        keys.pack(fill="x", pady=4)
        ttk.Button(keys, text="Key this joint (M)", command=self.key_one).pack(fill="x", padx=4, pady=1)
        ttk.Button(keys, text="Key every joint (Shift+K)", command=self.key_all).pack(fill="x", padx=4, pady=1)
        ttk.Button(keys, text="Remove the key here (Del)", command=self.del_key).pack(fill="x", padx=4, pady=1)
        self.auto_v = tk.BooleanVar(value=True)
        ttk.Checkbutton(keys, text="Every change sets a key", variable=self.auto_v).pack(anchor="w", padx=4)
        r = ttk.Frame(keys)
        r.pack(fill="x", padx=4, pady=2)
        ttk.Label(r, text="Between keys").pack(side="left")
        self.mode_v = tk.StringVar(value="smooth")
        b = ttk.Combobox(r, textvariable=self.mode_v, values=C.MODES, state="readonly", width=9)
        b.pack(side="right")
        b.bind("<<ComboboxSelected>>", lambda e: self.set_mode())
        pol = ttk.LabelFrame(right, text="Polish a stretch of time")
        pol.pack(fill="x")
        self.range_v = tk.BooleanVar(value=False)
        ttk.Checkbutton(pol, text="Change a stretch of time", variable=self.range_v, command=self.set_range).pack(anchor="w", padx=4)
        r = ttk.Frame(pol)
        r.pack(fill="x", padx=4)
        ttk.Label(r, text="On").pack(side="left")
        self.scope_v = tk.StringVar(value="with children")
        ttk.Combobox(r, textvariable=self.scope_v, values=("this joint", "with children", "all"), state="readonly",
                     width=13).pack(side="right")
        r = ttk.Frame(pol)
        r.pack(fill="x", padx=4, pady=2)
        self.pre_v = tk.StringVar(value=PRESETS[0][0])
        pb = ttk.Combobox(r, textvariable=self.pre_v, values=[p[0] for p in PRESETS], state="readonly", width=16)
        pb.pack(side="left")
        self.amt_v = tk.StringVar(value="0")
        tk.Entry(r, textvariable=self.amt_v, width=5, bg=TH["bg_field"], fg=TH["fg_text"],
                 insertbackground=TH["fg_text"]).pack(side="right")
        pb.bind("<<ComboboxSelected>>", lambda e: (self.amt_v.set(str(dict(PRESETS)[self.pre_v.get()])), self.tell_preset()))
        ttk.Button(pol, text="Do it", command=self.do_preset).pack(fill="x", padx=4, pady=2)
        vw = ttk.LabelFrame(right, text="View")
        vw.pack(fill="x", pady=4)
        self.bones_v = tk.BooleanVar(value=True)
        ck = ttk.Frame(vw)
        ck.pack(fill="x", padx=4)
        ttk.Checkbutton(ck, text="Joints", variable=self.bones_v, command=self.set_tool).pack(side="left")
        self.path_v = tk.BooleanVar(value=True)
        ttk.Checkbutton(ck, text="The joint's path", variable=self.path_v, command=self.show).pack(side="left", padx=(8, 0))
        r = ttk.Frame(vw)
        r.pack(fill="x", padx=4, pady=2)
        for t, a in (("\u21b6 90", -90), ("Flip", 180), ("90 \u21b7", 90), ("Level", None)):
            ttk.Button(r, text=t, width=6, command=lambda a=a: self.view.tilt(a)).pack(side="left")
        ttk.Button(vw, text="Show the whole model", command=lambda: self.view.frame_all()).pack(fill="x", padx=4, pady=2)

        self.view = MV.ModelView(mid, self.app, width=640, height=420)
        self.view.pack(side="left", fill="both", expand=True, padx=(6, 0))
        v = self.view
        v.bind("<ButtonPress-1>", self.v_press)
        v.bind("<B1-Motion>", self.v_drag)
        v.bind("<ButtonRelease-1>", self.v_release)
        v.bind("<Motion>", self.v_move)

        self.msg = tk.Label(low, text="", anchor="w", bg=TH["bg_panel"], fg=TH["accent"], font=TH["font_head"])
        self.msg.pack(fill="x")
        bar = ttk.Frame(low)
        bar.pack(fill="x")
        self.play_b = ttk.Button(bar, text="\u25b6 Play", width=8, command=self.play)
        self.play_b.pack(side="left")
        self.frame_l = ttk.Label(bar, text="frame 0", width=22)
        self.frame_l.pack(side="left", padx=6)
        ttk.Label(bar, text="Length").pack(side="left")
        self.len_v = tk.StringVar()
        self.fps_v = tk.StringVar(value="30")
        for var, lab, fn in ((self.len_v, "frames", self.set_length), (self.fps_v, "frames a second", self.tell_time)):
            e = tk.Entry(bar, textvariable=var, width=5, bg=TH["bg_field"], fg=TH["fg_text"], insertbackground=TH["fg_text"])
            e.pack(side="left", padx=(4, 2))
            e.bind("<Return>", lambda _e, fn=fn: fn())
            e.bind("<FocusOut>", lambda _e, fn=fn: fn())
            ttk.Label(bar, text=lab).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="Stretch to\u2026", command=self.stretch).pack(side="left")
        self.loop_v = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="Repeat", variable=self.loop_v).pack(side="left", padx=6)
        ttk.Button(bar, text="End like it starts", command=self.close_loop).pack(side="left")
        self.time_l = ttk.Label(bar, text="")
        self.time_l.pack(side="right")
        self.tl = tk.Canvas(low, height=92, bg=TH["bg_canvas"], highlightthickness=0)
        self.tl.pack(fill="x", pady=(3, 0))
        self.tl.bind("<Configure>", lambda e: self.draw_time())
        self.tl.bind("<ButtonPress-1>", self.t_press)
        self.tl.bind("<B1-Motion>", self.t_drag)
        self.tl.bind("<ButtonRelease-1>", self.t_release)
        self.tl.bind("<Shift-Motion>", self.t_peek)
        self.tl.bind("<Motion>", self.t_unpeek)
        self.tl.bind("<Leave>", self.t_unpeek)
        self.tl.bind("<Button-3>", self.t_menu)

        for k, fn in (("m", self.key_one), ("k", self.key_one), ("K", self.key_all), ("r", lambda: self.set_tool("turn")),
                      ("g", lambda: self.set_tool("move")), ("p", lambda: self.set_tool("pull")), ("l", self.lock),
                      ("<space>", self.play), ("<Escape>", self.unpick), ("<Prior>", lambda: self.view.slide(0.0, 1.0)),
                      ("<Next>", lambda: self.view.slide(0.0, -1.0)), ("<Home>", lambda: self.view.frame_all()), ("<Delete>", self.del_key), ("<Left>", lambda: self.goto(self.head - 1)),
                      ("<Right>", lambda: self.goto(self.head + 1)), ("<Up>", lambda: self.jump(-1)),
                      ("<Down>", lambda: self.jump(1)), ("<Control-z>", self.do_undo), ("<Control-y>", self.do_redo),
                      ("<Control-c>", self.copy_pose), ("<Control-v>", self.paste_pose)):
            w.bind(k, lambda e, fn=fn: self._key(e, fn))
            if len(k) == 1 and k.islower() and k != "k":
                w.bind(k.upper(), lambda e, fn=fn: self._key(e, fn))
        self._keys_first(w)

    def _keys_first(self, x):
        for c in x.winfo_children():
            if c.winfo_class() in ("TButton", "TCheckbutton", "TRadiobutton", "TCombobox"):
                c.bindtags((str(c), str(self.win), c.winfo_class(), "all"))
            self._keys_first(c)

    def _key(self, e, fn):
        if isinstance(e.widget, (tk.Entry, ttk.Entry)) and not isinstance(e.widget, ttk.Combobox):
            return None
        if isinstance(e.widget, ttk.Treeview) and e.keysym in ("Up", "Down", "Left", "Right"):
            return None
        fn()
        return "break"

    def say(self, s):
        self.msg.config(text=s)

    def help(self):
        messagebox.showinfo("Animate a model", HELP, parent=self.win)

    def push(self):
        self.undo.append(self.clip.state())
        del self.undo[:-80]
        self.redo = []
        self.saved = False

    def _swap(self, a, b):
        if a:
            b.append(self.clip.state())
            self.clip.restore(a.pop())
            self.head = min(self.head, self.clip.length)
            self.mode_v.set(self.clip.mode)
            self.refresh()

    def do_undo(self):
        self._swap(self.undo, self.redo)

    def do_redo(self):
        self._swap(self.redo, self.undo)

    def free_name(self):
        have = {q.name.upper() for q in self.model.kf.sequences}
        n = 1
        while "MY_ANIM_%d" % n in have:
            n += 1
        return "MY_ANIM_%d" % n

    def new_one(self):
        if self.clip.keys and not self.saved and not messagebox.askyesno(
                "New animation", "The animation you are making is not saved. Start a new one anyway?", parent=self.win):
            return
        source = self.clip.source
        self.clip = C.Clip(self.model, self.clip.pose(self.head), 30)
        self.clip.mode = self.mode_v.get()
        self.clip.source = source
        self.undo, self.redo = [], []
        self.head = 0
        self.sel = None
        self.range_v.set(False)
        self.saved = True
        self.name_v.set(self.free_name())
        self.refresh()
        self.say("New animation %s, starting from the pose you were on. Save adds it beside the others." % self.name_v.get())

    def hold(self):
        m = self.model
        db = self.app._database_dir()
        items = H.weapons([self.app.pj_folder("database"), os.path.dirname(m.path), db])
        if not items:
            messagebox.showinfo("Hold a weapon", "No weapon models (*_item.tpl) were found in the game's database folder.",
                                parent=self.win)
            return
        now = {m.names[m.parents[i]]: i for i in H.wrappers(m)}
        names = [n for n, _p in items]
        none = "nothing (empty hand)"
        start = next((n for n, p in items if H.short(p) == "clt"), names[0])
        auto = "the usual one for this weapon"
        stem = os.path.splitext(os.path.basename(m.path))[0]
        folder = self.app.pj_folder("database") or db or os.path.dirname(m.path)
        rows = [("w", "Weapon", "choice", start, names + [none]),
                ("j", "Joint", "choice", next(iter(now), auto), [auto] + H.joints(m)),
                ("s", "Size (1 = as in the game)", "str", "1", None),
                ("file", "Model name", "str", stem + "_armed" if stock_name(stem) else stem, None)]
        if any(H.in_hand(m, j) for j in ("RHAND", "LHAND") if j in m.names):
            rows.append(("away", "Put away what that hand holds now", "bool", True, None))
        if now:
            rows.append(("keep", "Keep the weapon that is there, but where I have moved it", "bool", False, None))
        rows.append((None, "Saved as a .tpl in\n%s\nYour keys stay." % folder, "note", None, None))
        v = self.app._form("Hold a weapon", rows)
        if not v:
            return
        try:
            size = float(str(v["s"]).replace(",", "."))
        except ValueError:
            size = 1.0
        path = dict(items).get(v["w"])
        joint = v["j"] if v["j"] != auto else (next(iter(now)) if path is None and now else
                                               H.best_joint(m, H.short(path) if path else "", self.picked))
        at = None
        if v.get("keep") and now:
            joint = joint if joint in now else next(iter(now))
            i = now[joint]
            path = next((p for _n, p in items if H.HELD + H.short(p) == m.names[i].lower()), path)
            at = np.linalg.inv(H.turn(path)) @ T.join(*self.clip.pose(self.head)[i])
        self.hold_it(path, joint, size if size > 0 else 1.0, v["file"], folder, at, bool(v.get("away")))

    def hold_it(self, item, joint, size, fname, folder, at=None, away=False):
        m = self.model
        fname = re.sub(r"[^A-Za-z0-9_\-]+", "_", str(fname or "").strip()).strip("_").lower()[:40]
        if not fname or stock_name(fname):
            messagebox.showinfo("Hold a weapon", "'%s' is one of the game's own models. Pick another name." % fname, parent=self.win)
            return None
        out = os.path.join(folder, fname + ".tpl")
        if os.path.isfile(out):
            if os.path.abspath(out).lower() != m.path.lower() and not messagebox.askyesno(
                    "Replace?", "%s.tpl is already there. Replace it?\n\nThe old one is kept as %s.tpl.bak." % (fname, fname),
                    parent=self.win):
                return None
            shutil.copy2(out, out + ".bak")
        try:
            hide = H.in_hand(m, joint) if away and item else ()
            if item and at is None:
                at = H.fit(m, H.short(item), joint, size, os.path.join(self.app._database_dir() or "", "player_mp.tpl"))
                joint, at = H.always_seen(m, joint, at)
            H.write(m, out, joint, item, at, hide)
        except (ValueError, OSError) as ex:
            messagebox.showerror("Hold a weapon", "The model was not saved.\n\n%s" % ex, parent=self.win)
            return None
        old, new = self.keys_path(), self.keys_path(out)
        if os.path.isfile(old) and not os.path.isfile(new):
            shutil.copy2(old, new)
        d, was = self.clip.dump(), self.saved
        if self.playing:
            self.play()
        self.undo, self.redo, self.drag, self.locked, self.picked = [], [], None, set(), None
        self.model = T.TplModel(os.path.abspath(out))
        self.clip = C.Clip(self.model, None, 30)
        self.clip.load(d)
        self.reload(os.path.abspath(out))
        self.fill_bones()
        self.saved = was
        self.win.title("Animate - " + os.path.basename(out))
        self.app._tpl_caches()
        self.app._tpl_redraw()
        w = getattr(self.app, "_addmodel", None)
        if w is not None and w.win.winfo_exists():
            w.scan(fname)
        i = next((i for i in H.wrappers(self.model) if self.model.names[self.model.parents[i]] == joint), None)
        if i is not None:
            self.pick(i)
        self.refresh()
        self.say("Saved %s.tpl: %s" % (fname, "%s now holds %s. Turn or move it like any joint." % (joint, self.model.names[i][5:])
                                       if i is not None else "%s is empty again." % joint))
        return out

    def reload(self, path):
        m = T.TplModel(path)
        self.model = self.clip.model = m
        picked = self.picked
        self.view.set_model(m)
        self.picked = self.view.picked = picked
        self.start_box.config(values=[STATIC] + [q.name for q in m.sequences()])
        self.start_v.set(self.start_v.get() if self.start_v.get() in self.start_box["values"] else self.start_box["values"][0])
        self.show()

    def from_static(self):
        was = self.start_v.get()
        self.start_v.set(STATIC)
        clip = self.clip
        self.start_from(False)
        if self.clip is clip:
            self.start_v.set(was)

    def start_from(self, copy_all, ask=True):
        if ask and self.clip.keys and not self.saved and not messagebox.askyesno(
                "Start again?", "This replaces the keys you have made. Ctrl+Z brings them back.", parent=self.win):
            return
        if ask:
            self.push()
        q = next((s for s in self.model.sequences() if s.name == self.start_v.get()), None)
        length = self.clip.length
        first = next(iter(self.model.sequences()), None)
        self.clip = C.Clip(self.model, self.model.pose(q.start) if q else T.static_pose(self.model), length)
        self.clip.mode = self.mode_v.get()
        self.clip.source = q.start if q else first.start if first else None
        if copy_all and q:
            self.clip.from_sequence(q)
            self.fps_v.set("%g" % round(self.clip.length * 1000.0 / max(1.0, q.duration_ms), 2))
            if self.clip.keys:
                self.say("Every frame of %s is now a key. Tick 'Change a stretch of time' to bend it without losing detail." % q.name)
            else:
                self.say("%s does not move in this model, so there is nothing to copy." % q.name)
        elif q:
            self.say("Starting pose: the first frame of %s. Click a joint and drag a ring." % q.name)
        else:
            self.say("Starting from the static pose. Click a joint and drag a ring.")
        self.head = 0
        self.saved = not self.clip.keys
        self.refresh()

    def fill_bones(self):
        self.tree.delete(*self.tree.get_children())
        shown = set(self.view.bones)
        parent = {b: a for a, b in self.view.links}
        self.items = {}
        for i in self.model.order:
            if i in shown:
                self.items[i] = self.tree.insert(self.items.get(parent.get(i), ""), "end", text=self.model.names[i], open=True)
        self.by_item = {v: k for k, v in self.items.items()}

    def _tree_pick(self, _e=None):
        s = self.tree.selection()
        if s and self.by_item.get(s[0]) != self.picked:
            self.pick(self.by_item[s[0]], tree=False)

    def pick(self, ni, tree=True):
        self.picked = self.view.picked = ni
        if ni is None:
            self.tree.selection_set(())
        if tree and ni in self.items:
            self.tree.selection_set(self.items[ni])
            self.tree.see(self.items[ni])
        if ni is not None:
            self.say("%s   %s" % (self.model.names[ni], {"turn": "drag a ring to turn it", "move": "drag to move it",
                                                         "pull": "drag it and the limb follows"}[self.tool]))
        self.show()
        self.draw_time()

    def set_tool(self, t=None):
        if t:
            self.tool_v.set(t)
        self.tool = self.tool_v.get()
        self.view.local_axes = self.local_v.get()
        self.view.show_bones = self.bones_v.get()
        self.show()

    def set_mode(self):
        self.push()
        self.clip.mode = self.mode_v.get()
        self.refresh()

    def set_range(self):
        if self.range_v.get() and not self.sel:
            n = self.clip.length
            f = max(1, n // 6)
            a, b = max(0, self.head - f), min(n, self.head + f)
            self.sel = [a, b, min(f, a), min(f, n - b)]
        self.say("Bright = changes fully, slopes = blend in and out. Drag them on the band." if self.range_v.get()
                 else "Changes now set one key at the playhead.")
        self.draw_time()

    def lock(self):
        if self.picked is None:
            return
        self.locked ^= {self.picked}
        on = self.picked in self.locked
        self.say("%s %s" % (self.model.names[self.picked], "stays where it is while you move the rest" if on else "is free again"))
        self.show()

    def now(self):
        return self.peek if self.peek is not None else self.head

    def show(self, pose=None):
        if not self.win.winfo_exists():
            return
        f = self.now()
        self.view.picked = self.picked
        self.view.tool = self.tool
        self.view.locked = [i for i in self.locked]
        self.view.path = None
        if self.path_v.get() and self.picked is not None and not self.playing and not self.drag and self.clip.keys:
            n = self.clip.length
            st = max(1, n // 40)
            self.view.path = C.trail(self.clip, self.picked, list(range(0, n, st)) + [n])
        self.view.show(pose or self.clip.pose(f), self.clip.source)
        self.frame_l.config(text="frame %d of %d" % (round(f), self.clip.length))

    def refresh(self):
        self.len_v.set(str(self.clip.length))
        if self.sel:
            n = self.clip.length
            a, b, i, o = self.sel
            a = min(a, n)
            b = max(a, min(b, n))
            self.sel = [a, b, min(i, a), min(o, n - b)]
        self.tell_time()
        self.show()
        self.draw_time()

    def fps(self):
        try:
            return max(1.0, min(240.0, float(self.fps_v.get().replace(",", "."))))
        except ValueError:
            return 30.0

    def tell_time(self):
        self.time_l.config(text="%.2f seconds" % (self.clip.length / self.fps()))

    def set_length(self):
        try:
            n = max(1, min(2000, int(float(self.len_v.get()))))
        except ValueError:
            n = self.clip.length
        if n != self.clip.length:
            self.push()
            self.clip.resize(n)
            self.head = min(self.head, n)
            self.refresh()

    def stretch(self):
        v = self.app._form("Stretch the animation", [("n", "New length in frames", "int", self.clip.length, None)])
        if v:
            self.push()
            self.clip.stretch(v["n"])
            self.head = min(self.head, self.clip.length)
            self.refresh()

    def close_loop(self):
        if self.clip.keys:
            self.push()
            self.clip.close_loop()
            self.refresh()
            self.say("The last frame now matches the first, so it repeats without a jump.")

    def goto(self, f):
        self.head = max(0, min(self.clip.length, int(round(f))))
        self.show()
        self.draw_time()

    def jump(self, d):
        fs = self.clip.key_frames(self.picked if self.picked in self.clip.keys else None)
        got = [f for f in fs if (f > self.head if d > 0 else f < self.head)]
        if got:
            self.goto(min(got) if d > 0 else max(got))

    def key_one(self):
        if self.picked is None:
            self.say("Click a joint first.")
            return
        self.push()
        self.clip.set(self.picked, self.head, self.clip.at(self.picked, self.head))
        self.refresh()

    def key_all(self):
        self.push()
        pose = self.clip.pose(self.head)
        for i in self.view.bones:
            if i in self.model.key_of:
                self.clip.set(i, self.head, pose[i])
        self.refresh()
        self.say("Every joint has a key at frame %d." % self.head)

    def del_key(self):
        who = self.picked if self.picked in self.clip.keys else None
        if self.head in self.clip.key_frames(who):
            self.push()
            self.clip.remove(self.head, who)
            self.refresh()

    def copy_pose(self):
        self.copied = self.clip.pose(self.head)
        self.say("Pose copied. Go to another frame and press Ctrl+V.")

    def paste_pose(self):
        if self.copied:
            self.push()
            now = self.clip.pose(self.head)
            for i, v in enumerate(self.copied):
                if v != now[i]:
                    self.clip.set(i, self.head, v)
            self.refresh()

    def tell_preset(self):
        k = self.pre_v.get()
        self.say({"Hold this pose": "The pose at the playhead is held through the stretch.",
                  "Smooth": "Number = how strongly it is smoothed.",
                  "Follow later": "Number = frames each joint lags behind the one above it.",
                  "Shake": "Number = degrees of shaking.",
                  "Stronger / weaker": "Number = percent. 100 keeps it, 150 is bigger, 50 is calmer.",
                  "Start pose": "Goes back to the starting pose in the stretch.",
                  "Backwards": "Turns the motion in the stretch around."}[k])

    def do_preset(self):
        how = {"this joint": "one", "with children": "with children", "all": "all"}[self.scope_v.get()]
        if self.picked is None and how != "all":
            self.say("Click a joint first, or set 'On' to all.")
            return
        nis = self.clip.scope(self.picked, how)
        if not nis:
            self.say("Nothing has keys yet.")
            return
        try:
            amt = float(self.amt_v.get().replace(",", "."))
        except ValueError:
            amt = dict(PRESETS)[self.pre_v.get()]
        sel = self.sel if self.range_v.get() and self.sel else [0, self.clip.length, 0, 0]
        self.push()
        n = self.clip.preset(self.pre_v.get(), nis, sel, amt, self.head)
        self.refresh()
        self.say("%s: %d joint%s, frames %d to %d." % (self.pre_v.get(), n, "" if n == 1 else "s", sel[0], sel[1]))

    def v_move(self, e):
        k = self.view.hit_ring(e.x, e.y)
        if k != self.view.hot:
            self.view.hot = k
            self.view.draw()

    def v_press(self, e):
        self.view._grab(e)
        self.click = None
        if self.playing:
            self.play()
        ring = self.view.hit_ring(e.x, e.y)
        hit = None if ring is not None else self.view.hit_bone(e.x, e.y)
        if ring is None and hit is None and not e.state & 0x1:
            self.click = (e.x, e.y)
        if ring is None and hit is not None and hit != self.picked:
            self.pick(hit)
            if self.tool != "pull":
                return
        if self.picked is None or (self.tool == "turn" and ring is None):
            return
        if self.tool == "pull" and hit != self.picked:
            return
        pose = self.clip.pose(self.head)
        self.drag = {"pose": pose, "world": self.model.world(pose), "at": (e.x, e.y), "ring": ring, "keys": self.clip.copy_keys(),
                     "state": self.clip.state(), "angle": 0.0, "moved": False, "new": pose, "touched": []}
        if ring is not None:
            c = self.view.project(self.view.world[self.picked][3, :3])[0]
            self.drag["c"] = c[:2]
            self.drag["axis"] = np.array(self.view.axis(ring))
            self.drag["sign"] = 1.0 if float(self.view.axis(ring) @ self.view.eye_basis()[2]) >= 0 else -1.0
            self.drag["last"] = np.arctan2(-(e.y - c[1]), e.x - c[0])

    def v_drag(self, e):
        g = self.drag
        if self.click:
            if abs(e.x - self.click[0]) + abs(e.y - self.click[1]) < 4:
                return
            self.click = None
        if not g:
            self.view._orbit(e)
            return
        g["moved"] = True
        pose, world, ni = g["pose"], g["world"], self.picked
        if self.tool == "turn":
            a = np.arctan2(-(e.y - g["c"][1]), e.x - g["c"][0])
            d = (a - g["last"] + np.pi) % (2 * np.pi) - np.pi
            g["last"] = a
            g["angle"] += float(np.degrees(d)) * g["sign"]
            ang = round(g["angle"] / 5) * 5 if e.state & 4 else g["angle"]
            new, touched = C.turned(self.model, pose, world, ni, T.axis_rot(g["axis"], ang)), [ni]
            self.say("%s turned %.0f degrees" % (self.model.names[ni], ang))
        else:
            mv = self.view.screen_move(world[ni][3, :3], e.x - g["at"][0], e.y - g["at"][1])
            if self.tool == "pull":
                new, touched = C.reach(self.model, pose, ni, world[ni][3, :3] + mv, world[ni])
            else:
                new, touched = C.moved(self.model, pose, world, ni, mv), [ni]
        for k in self.locked:
            if k != ni and self._under(k, touched):
                new, more = C.reach(self.model, new, k, world[k][3, :3], world[k])
                touched = touched + more
        g["new"], g["touched"] = new, touched
        self.show(new)

    def _under(self, k, touched):
        t = set(touched)
        while k is not None:
            if k in t:
                return True
            p = self.model.parents[k]
            k = p if p != k else None
        return False

    def unpick(self):
        self.drag = None
        if self.picked is None:
            return
        self.pick(None)
        self.say("Nothing is selected. Click a joint to pick it.")

    def v_release(self, _e):
        g, self.drag = self.drag, None
        if self.click:
            self.click = None
            self.unpick()
            return
        if not g or not g["moved"] or not g["touched"]:
            return
        if self.range_v.get() and self.sel:
            self.push()
            for ni in dict.fromkeys(g["touched"]):
                self.clip.offset(ni, g["pose"][ni], g["new"][ni], self.sel)
        elif self.auto_v.get():
            self.push()
            for ni in dict.fromkeys(g["touched"]):
                self.clip.set(ni, self.head, g["new"][ni])
        else:
            self.say("Not kept: 'Every change sets a key' is off.")
        self.refresh()

    def tx(self, f):
        w = max(60, self.tl.winfo_width())
        return 14 + (w - 28) * f / float(max(1, self.clip.length))

    def tf(self, x):
        w = max(60, self.tl.winfo_width())
        return max(0, min(self.clip.length, int(round((x - 14) * self.clip.length / float(w - 28)))))

    def draw_time(self):
        c, TH = self.tl, self.TH
        c.delete("all")
        n = self.clip.length
        w = max(60, c.winfo_width())
        px = (w - 28) / float(max(1, n))
        step = next((s for s in (1, 2, 5, 10, 20, 50, 100, 200, 500) if s * px >= 34), 1000)
        for f in range(0, n + 1):
            if px >= 5 or f % step == 0:
                x = self.tx(f)
                c.create_line(x, 0, x, 14 if f % step == 0 else 5, fill=TH["fg_dim"])
                if f % step == 0:
                    c.create_text(x + 3, 9, text=str(f), anchor="w" if x < w - 34 else "e", fill=TH["fg_dim"], font=TH["font_small"])
        for y, lab, fs, col in ((30, "all", self.clip.key_frames(), "#7f8a99"),
                                (50, "this joint", self.clip.key_frames(self.picked) if self.picked is not None else [], "#ffb020")):
            c.create_line(14, y, w - 14, y, fill="#39404a")
            c.create_text(w - 14, y - 8, text=lab, anchor="e", fill=TH["fg_dim"], font=TH["font_small"])
            r = 5 if px >= 9 else max(1, px * 0.4)
            for f in fs:
                x = self.tx(f)
                c.create_polygon(x, y - 5, x + r, y, x, y + 5, x - r, y, fill=col)
        c.create_rectangle(14, 66, w - 14, 88, outline="#39404a")
        if self.range_v.get() and self.sel:
            a, b, i, o = self.sel
            xa, xb, x0, x1 = self.tx(a), self.tx(b), self.tx(a - i), self.tx(b + o)
            c.create_polygon(x0, 88, xa, 66, xb, 66, x1, 88, fill="#2f7d4f", outline="#62d18e")
            for x in (x0, xa, xb, x1):
                c.create_line(x, 66, x, 88, fill="#b7f5cf", width=2)
        else:
            c.create_text(w / 2, 77, text="time selection is off", fill=TH["fg_dim"], font=TH["font_small"])
        x = self.tx(self.now())
        c.create_line(x, 0, x, 92, fill="#ff5a4f", width=2)

    def t_press(self, e):
        self.tl.focus_set()
        self.t_grab = None
        if e.y >= 62 and self.range_v.get():
            if self.sel:
                a, b, i, o = self.sel
                xs = [("in", self.tx(a - i)), ("a", self.tx(a)), ("b", self.tx(b)), ("out", self.tx(b + o))]
                name, x = min(xs, key=lambda t: abs(t[1] - e.x))
                if abs(x - e.x) <= 7:
                    self.t_grab = ("edge", name)
                    return
                if self.tx(a) < e.x < self.tx(b):
                    self.t_grab = ("slide", self.tf(e.x), list(self.sel))
                    return
            f = self.tf(e.x)
            self.sel = [f, f, 0, 0]
            self.t_grab = ("new", f)
            self.draw_time()
            return
        for y, ni in ((50, self.picked), (30, None)):
            if abs(e.y - y) <= 8:
                fs = self.clip.key_frames(ni) if y == 30 or ni is not None else []
                near = min(fs, key=lambda f: abs(self.tx(f) - e.x), default=None)
                if near is not None and abs(self.tx(near) - e.x) <= 6:
                    self.t_grab = ("key", near, ni, self.clip.state(), False)
                    self.goto(near)
                    return
        self.t_grab = ("head",)
        self.goto(self.tf(e.x))

    def t_drag(self, e):
        g = self.t_grab
        if not g:
            return
        f, n = self.tf(e.x), self.clip.length
        if g[0] == "head":
            self.goto(f)
        elif g[0] == "new":
            a, b = min(g[1], f), max(g[1], f)
            r = max(1, (b - a) // 4) if b > a else 0
            self.sel = [a, b, min(r, a), min(r, n - b)]
            self.draw_time()
        elif g[0] == "slide":
            a, b, i, o = g[2]
            d = max(-(a - i), min(n - (b + o), f - g[1]))
            self.sel = [a + d, b + d, i, o]
            self.draw_time()
        elif g[0] == "edge":
            a, b, i, o = self.sel
            lo, hi = a - i, b + o
            if g[1] == "in":
                lo = min(f, a)
            elif g[1] == "a":
                a = max(lo, min(f, b))
            elif g[1] == "b":
                b = min(hi, max(f, a))
            else:
                hi = max(f, b)
            self.sel = [a, b, a - lo, hi - b]
            self.draw_time()
        elif g[0] == "key" and f != self.head:
            keys = {k: dict(v) for k, v in g[3][0].items()}
            self.clip.keys = keys
            self.clip.move(g[1], f, g[2])
            self.t_grab = g[:4] + (True,)
            self.goto(f)

    def t_release(self, _e):
        g, self.t_grab = self.t_grab, None
        if g and g[0] == "key" and g[4]:
            self.undo.append(g[3])
            self.redo = []
            self.saved = False
            self.refresh()

    def t_peek(self, e):
        if not self.playing:
            self.peek = self.tf(e.x)
            self.show()
            self.draw_time()

    def t_unpeek(self, _e=None):
        if self.peek is not None:
            self.peek = None
            self.show()
            self.draw_time()

    def t_menu(self, e):
        self.goto(self.tf(e.x))
        m = tk.Menu(self.win, tearoff=0)
        m.add_command(label="Key this joint", command=self.key_one)
        m.add_command(label="Key every joint", command=self.key_all)
        m.add_command(label="Remove the key here", command=self.del_key)
        m.add_command(label="Copy the pose", command=self.copy_pose)
        m.add_command(label="Paste the pose", command=self.paste_pose)
        m.tk_popup(e.x_root, e.y_root)

    def play(self):
        self.playing = not self.playing
        self.play_b.config(text="\u25a0 Stop" if self.playing else "\u25b6 Play")
        if self.playing:
            self.watching = None if self.clip.keys else next((q for q in self.model.sequences() if q.name == self.start_v.get()), None)
            self.t0 = time.perf_counter() - (self.head / self.fps() if self.head < self.clip.length else 0.0)
            self.tick()
        else:
            self.peek = None
            self.show()
            self.draw_time()

    def tick(self):
        if not self.playing or not self.win.winfo_exists():
            return
        if self.watching is not None:
            return self.watch_tick()
        f = (time.perf_counter() - self.t0) * self.fps()
        n = self.clip.length
        if f >= n:
            if not self.loop_v.get():
                self.peek = n
                self.play()
                return
            f %= n
        self.peek = f
        self.show()
        x = self.tx(f)
        self.tl.delete("run")
        self.tl.create_line(x, 0, x, 92, fill="#ffffff", width=2, tags="run")
        self.win.after(15, self.tick)

    def watch_tick(self):
        q = self.watching
        d = max(0.05, q.duration_ms / 1000.0)
        t = time.perf_counter() - self.t0
        if t >= d and not self.loop_v.get():
            self.play()
            return
        t %= d
        f = q.start + (q.end - q.start) * t / d
        self.view.show(self.model.pose(f), f)
        self.frame_l.config(text="%.1f of %.1f s" % (t, d))
        self.win.after(15, self.tick)

    def keys_path(self, path=None):
        return os.path.splitext(path or self.model.path)[0] + ".anim.json"

    def open_keys(self):
        try:
            with open(self.keys_path(), encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            d = {}
        if not d:
            messagebox.showinfo("Open my keys", "No keys were saved with this model yet.\n\nTo change one of its own animations, "
                                "pick it at the top and press 'Copy the animation'.", parent=self.win)
            return
        v = self.app._form("Open my keys", [("n", "Animation", "choice", sorted(d)[0], sorted(d))])
        if not v or v["n"] not in d:
            return
        self.push()
        try:
            self.clip.load(d[v["n"]]["clip"])
        except (ValueError, KeyError, TypeError) as ex:
            self.undo.pop()
            messagebox.showerror("Open my keys", str(ex), parent=self.win)
            return
        self.name_v.set(v["n"])
        self.fps_v.set("%g" % d[v["n"]].get("fps", 30))
        self.mode_v.set(self.clip.mode)
        self.head = 0
        self.saved = True
        self.refresh()

    def save(self):
        name = re.sub(r"[^A-Za-z0-9_]+", "_", self.name_v.get().strip()).strip("_")[:31]
        if not name:
            messagebox.showinfo("Save", "Type a name for the animation first.", parent=self.win)
            return
        folder = self.app.pj_folder("database") or self.app._database_dir() or os.path.dirname(self.model.path)
        stem = os.path.splitext(os.path.basename(self.model.path))[0]
        fname = stem + "_anim" if stock_name(stem) else stem
        rows = [(None, "Saved as a .tpl in\n%s\n\nThe game's own models are never changed: give yours its own name." % folder,
                 "note", None, None),
                ("file", "Model name", "str", fname, None),
                ("first", "The game plays it as soon as the level starts", "bool", True, None)]
        trio = T.trio_names(name)
        rows.append(("trio", "Also make %s (holds the end) and %s (plays it backwards)" % trio, "bool",
                     name.lower().endswith("start"), None))
        if self.snia is not None:
            rows.append(("use", "Use it on '%s' in this level" % self.snia.name, "bool", True, None))
        v = self.app._form("Save the animation", rows)
        if v:
            self.write(name, folder, v["file"], bool(v["first"]), bool(v.get("use")), bool(v.get("trio")))

    def write(self, name, folder, fname, first, use, trio=False):
        fname = re.sub(r"[^A-Za-z0-9_\-]+", "_", str(fname or "").strip()).strip("_").lower()[:40]
        if not fname or stock_name(fname):
            messagebox.showinfo("Save", "'%s' is one of the game's own models. Pick another name." % fname, parent=self.win)
            return None
        out = os.path.join(folder, fname + ".tpl")
        src = self.model
        same = os.path.abspath(out).lower() == src.path.lower()
        if os.path.isfile(out) and not same:
            if not messagebox.askyesno("Replace?", "%s.tpl is already there. Replace it?\n\nThe old one is kept as %s.tpl.bak."
                                       % (fname, fname), parent=self.win):
                return None
        if os.path.isfile(out):
            shutil.copy2(out, out + ".bak")
        try:
            poses = self.clip.baked()
            still = len(poses) > 2 and all(T.close(a[0], b[0]) and T.same_turn(a[1], b[1]) and T.close(a[2], b[2])
                                           for a, b in zip(poses[-1], poses[-2]))
            if trio and not still:
                poses.append(poses[-1])
            kf, bind = T.add_sequence(src, name, poses, 1, self.clip.length * 1000.0 / self.fps(), self.clip.source)
            if trio:
                T.add_trio(kf, name)
                if not still:
                    a, b, c = (next(q for q in kf.sequences if q.name.lower() == x.lower()) for x in (name, *T.trio_names(name)))
                    a.end, a.span, c.start, c.span = a.end - 1, a.span - 1, c.start - 1, c.span - 1
            if first:
                T.move_first(kf, name)
            T.write(src, kf, bind, out, "dynamic" if first or use else None)
        except (ValueError, OSError) as ex:
            messagebox.showerror("Save", "The model was not saved.\n\n%s" % ex, parent=self.win)
            return None
        try:
            with open(self.keys_path(out), encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            d = {}
        d[name] = {"fps": self.fps(), "clip": self.clip.dump()}
        with open(self.keys_path(out), "w", encoding="utf-8") as fh:
            json.dump(d, fh)
        self.reload(os.path.abspath(out))
        self.saved = True
        self.win.title("Animate - " + os.path.basename(out))
        self.app.tpl_saved(out, name, self.snia if use else None, first, self.loop_v.get())
        self.say("Saved %s in %s.tpl. It now has %d animations." % (", ".join((name, *T.trio_names(name))) if trio else name,
                                                                    fname, len(self.model.sequences())))
        return out

    def close(self):
        if not self.saved and self.clip.keys and not messagebox.askyesno(
                "Close?", "This animation is not saved. Close anyway?", parent=self.win):
            return
        self.playing = False
        self.view.close()
        self.win.destroy()
