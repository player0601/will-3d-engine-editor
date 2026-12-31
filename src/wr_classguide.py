import tkinter as tk
from tkinter import ttk

import wr_classrules as CR


def _text(parent, T, height, ro):
    fr = ttk.Frame(parent)
    t = tk.Text(fr, height=height, wrap="word", bg=T["bg_field"], fg=T["fg_text"],
                insertbackground=T["fg_text"], font=T["font_small"], relief="flat")
    sb = ttk.Scrollbar(fr, orient="vertical", command=t.yview)
    t.configure(yscrollcommand=sb.set)
    t.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    if ro:
        t.configure(state="disabled")
    return fr, t


def _set(t, s, ro):
    t.configure(state="normal")
    t.delete("1.0", "end")
    t.insert("1.0", s)
    if ro:
        t.configure(state="disabled")


def convert_dialog(app, n_sel, default_name, classes):
    from wr_lgedit import THEME as T
    win = tk.Toplevel(app.root)
    win.title("Convert to LPTA actor")
    win.configure(bg=T["bg_panel"])
    win.transient(app.root)
    win.geometry("900x600")
    win.minsize(700, 460)

    top = ttk.Frame(win)
    top.pack(fill="x", padx=10, pady=(8, 2))
    ttk.Label(top, text="%d object(s) selected." % n_sel, foreground=T["fg_dim"]).grid(
        row=0, column=0, columnspan=4, sticky="w")
    ttk.Label(top, text="Name").grid(row=1, column=0, sticky="w", pady=4)
    name_v = tk.StringVar(value=default_name)
    tk.Entry(top, textvariable=name_v, width=30, bg=T["bg_field"], fg=T["fg_text"],
             insertbackground=T["fg_text"]).grid(row=1, column=1, sticky="w", padx=(6, 16))
    ttk.Label(top, text="Class").grid(row=1, column=2, sticky="w")
    labels = [c or "(static prop)" for c in classes]
    cls_v = tk.StringVar(value="door" if "door" in classes else labels[0])
    cb = ttk.Combobox(top, textvariable=cls_v, values=labels, state="readonly", width=16)
    cb.grid(row=1, column=3, sticky="w", padx=6)
    keep_v = tk.BooleanVar(value=False)
    origin_v = tk.BooleanVar(value=True)
    comb_v = tk.BooleanVar(value=n_sel > 1)
    opts = ttk.Frame(win)
    opts.pack(fill="x", padx=10)
    ttk.Checkbutton(opts, text="Keep the original object too", variable=keep_v).pack(side="left")
    ttk.Checkbutton(opts, text="Recentre on its pivot (recommended)", variable=origin_v).pack(side="left", padx=12)
    if n_sel > 1:
        ttk.Checkbutton(opts, text="Combine all into ONE actor", variable=comb_v).pack(side="left")

    body = ttk.Frame(win)
    body.pack(fill="both", expand=True, padx=10, pady=6)
    left = ttk.Frame(body)
    left.pack(side="left", fill="both", expand=True, padx=(0, 6))
    ttk.Label(left, text="What this class does and what you need to do", font=T["font_head"]).pack(anchor="w")
    gfr, gt = _text(left, T, 18, True)
    gfr.pack(fill="both", expand=True)
    right = ttk.Frame(body)
    right.pack(side="left", fill="both", expand=True)
    ttk.Label(right, text="Its sheet (from the shipped levels, edit freely)",
              font=T["font_head"]).pack(anchor="w")
    sfr, st = _text(right, T, 18, False)
    sfr.pack(fill="both", expand=True)

    state = {"ok": False, "auto": None}

    def cur_cls():
        v = cls_v.get()
        return "" if v.startswith("(") else v

    def on_cls(_e=None):
        c = cur_cls()
        _set(gt, CR.guide(c), True)
        now = st.get("1.0", "end-1c")
        if state["auto"] is None or now.strip() == (state["auto"] or "").strip():
            s = CR.starter(c)
            _set(st, s, False)
            state["auto"] = s

    cb.bind("<<ComboboxSelected>>", on_cls)
    on_cls()

    out = {}

    def ok(_e=None):
        out.update(name=name_v.get().strip(), cls=cls_v.get(), keep=bool(keep_v.get()),
                   origin=bool(origin_v.get()), combine=bool(comb_v.get()),
                   script=st.get("1.0", "end-1c").strip())
        state["ok"] = True
        win.destroy()

    bar = ttk.Frame(win)
    bar.pack(fill="x", padx=10, pady=(0, 8))
    ttk.Button(bar, text="Convert", command=ok).pack(side="right")
    ttk.Button(bar, text="Cancel", command=win.destroy).pack(side="right", padx=6)
    ttk.Label(bar, text="Next: F9 to animate it (doors, levers, blades, dynamics).",
              foreground=T["fg_dim"]).pack(side="left")
    win.bind("<Escape>", lambda _e: win.destroy())
    win.grab_set()
    win.focus_set()
    app.root.wait_window(win)
    return out if state["ok"] else None


def show_guide(app, cls, parent=None):
    from wr_lgedit import THEME as T
    win = tk.Toplevel(parent or app.root)
    win.title("Class '%s' - what it needs" % (cls or "static prop"))
    win.configure(bg=T["bg_panel"])
    win.geometry("820x520")
    body = ttk.Frame(win)
    body.pack(fill="both", expand=True, padx=10, pady=8)
    gfr, gt = _text(body, T, 20, True)
    gfr.pack(side="left", fill="both", expand=True, padx=(0, 6))
    _set(gt, CR.guide(cls), True)
    sfr, st = _text(body, T, 20, True)
    sfr.pack(side="left", fill="both", expand=True)
    _set(st, "A working sheet for it (from the shipped levels):\n\n" + (CR.starter(cls) or "(none needed)"), True)
    ttk.Button(win, text="Close", command=win.destroy).pack(side="right", padx=10, pady=(0, 8))
    return win
