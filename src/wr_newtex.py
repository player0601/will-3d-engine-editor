import os
import re
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, colorchooser

import pct_writer as PW
import wr_lgedit_core as core
import wr_gridfit as GF
import wr_meshedit as ME
import wr_nameflags as NF

KINDS = ("plain colour", "gradient down", "gradient across", "checker", "stripes across",
         "stripes down", "grid lines", "dots", "bricks", "clouds", "stone", "image file",
         "recolour a texture")
SIZES = ("16", "32", "64", "128", "256", "512", "1024")
SHAPES = ("box", "plane", "cylinder", "sphere", "cone")
IMAGE_TYPES = [("Pictures", "*.png *.jpg *.jpeg *.bmp *.tga *.dds *.gif *.webp *.tif *.tiff *.pct"),
               ("All files", "*.*")]


def clean_name(name):
    n = re.sub(r"[^A-Za-z0-9_]+", "_", os.path.splitext(str(name or "").strip())[0]).strip("_")
    return n[:40]


def hex_rgb(text):
    t = str(text or "").strip().lstrip("#")
    if len(t) == 3:
        t = "".join(c * 2 for c in t)
    if not re.match(r"^[0-9A-Fa-f]{6}$", t):
        raise ValueError("%r is not a colour. Use six hex digits, like FF8000." % text)
    return tuple(int(t[i:i + 2], 16) for i in (0, 2, 4))


def rgb_hex(c):
    return "#%02X%02X%02X" % tuple(int(v) for v in c[:3])


def pow2(n, top=1024):
    n = max(1, int(n))
    p = 16
    while p * 1.5 <= n and p < top:
        p *= 2
    return p


def _noise(np, w, h, cells, seed):
    rnd = np.random.RandomState(int(seed) & 0x7FFFFFFF)
    total = np.zeros((h, w), np.float32)
    amp = 1.0
    c = max(1, int(cells))
    while c <= max(w, h) // 2 and amp > 0.05:
        g = rnd.rand(c, c).astype(np.float32)
        ys = np.arange(h) * c / float(h)
        xs = np.arange(w) * c / float(w)
        y0, x0 = ys.astype(int), xs.astype(int)
        fy = (ys - y0)[:, None]
        fx = (xs - x0)[None, :]
        fy, fx = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
        y1, x1 = (y0 + 1) % c, (x0 + 1) % c
        top = g[y0][:, x0] * (1 - fx) + g[y0][:, x1] * fx
        bot = g[y1][:, x0] * (1 - fx) + g[y1][:, x1] * fx
        total += (top * (1 - fy) + bot * fy) * amp
        amp *= 0.5
        c *= 2
    lo, hi = float(total.min()), float(total.max())
    return (total - lo) / max(hi - lo, 1e-6)


def _mix(np, a, b, t):
    a = np.array(a, np.float32)
    b = np.array(b, np.float32)
    return a[None, None, :] * (1 - t[:, :, None]) + b[None, None, :] * t[:, :, None]


def seamless(np, rgba):
    h, w = rgba.shape[:2]
    rolled = np.roll(np.roll(rgba, h // 2, 0), w // 2, 1)
    wy = np.clip(np.minimum(np.arange(h), np.arange(h)[::-1]) / (h * 0.22), 0, 1)
    wx = np.clip(np.minimum(np.arange(w), np.arange(w)[::-1]) / (w * 0.22), 0, 1)
    m = np.minimum(wy[:, None], wx[None, :]).astype(np.float32)
    m = (m * m * (3 - 2 * m))[:, :, None]
    return rgba * m + rolled * (1 - m)


def _picture(np, image, w, h):
    from PIL import Image
    im = image.convert("RGBA")
    if im.size != (w, h):
        a = im.getchannel("A").resize((w, h), Image.LANCZOS)
        im = im.convert("RGB").resize((w, h), Image.LANCZOS).convert("RGBA")
        im.putalpha(a)
    return np.asarray(im).astype(np.float32)


def make_texture(kind, w, h, c1=(255, 255, 255), c2=(0, 0, 0), count=4, seed=1, grain=0.0,
                 image=None, tile=False, keep_alpha=False, strength=1.0):
    import numpy as np
    from PIL import Image
    w, h = int(w), int(h)
    n = max(1, min(int(count), min(w, h) // 2 or 1))
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = (x + 0.5) / w, (y + 0.5) / h
    alpha = None
    if kind in ("image file", "recolour a texture"):
        if image is None:
            raise ValueError("Pick a picture first." if kind == "image file" else "Pick a texture first.")
        arr = _picture(np, image, w, h)
        if tile:
            arr = seamless(np, arr)
        rgb = arr[:, :, :3]
        if keep_alpha and float(arr[:, :, 3].min()) < 254.5:
            alpha = arr[:, :, 3]
        if kind == "recolour a texture":
            lum = rgb @ np.array([0.299, 0.587, 0.114], np.float32)
            mid = max(float(lum.mean()), 8.0)
            tint = np.array(c1, np.float32)[None, None, :] * (lum / mid)[:, :, None]
            k = max(0.0, min(1.0, float(strength)))
            rgb = rgb * (1 - k) + tint * k
    elif kind == "gradient down":
        rgb = _mix(np, c1, c2, v)
    elif kind == "gradient across":
        rgb = _mix(np, c1, c2, u)
    elif kind == "checker":
        rgb = _mix(np, c1, c2, (np.floor(u * n * 2) + np.floor(v * n * 2)) % 2)
    elif kind == "stripes across":
        rgb = _mix(np, c1, c2, np.floor(v * n * 2) % 2)
    elif kind == "stripes down":
        rgb = _mix(np, c1, c2, np.floor(u * n * 2) % 2)
    elif kind == "grid lines":
        e = max(1.0, min(w, h) / float(n) * 0.06)
        rgb = _mix(np, c1, c2, (((x % (w / float(n))) < e) | ((y % (h / float(n))) < e)).astype(np.float32))
    elif kind == "dots":
        r = np.hypot((u * n) % 1 - 0.5, (v * n) % 1 - 0.5)
        rgb = _mix(np, c1, c2, np.clip((0.3 - r) * min(w, h) / n + 0.5, 0, 1))
    elif kind == "bricks":
        rows = n * 2
        row = np.floor(v * rows).astype(int)
        bu = u * n + (row % 2) * 0.5
        mortar = (((v * rows) % 1) < 0.14) | ((bu % 1) < 0.07)
        shade = np.random.RandomState(int(seed) & 0x7FFFFFFF).rand(rows, n).astype(np.float32)
        s = shade[row % rows, np.floor(bu).astype(int) % n]
        base = np.array(c1, np.float32)[None, None, :] * (0.82 + 0.3 * s)[:, :, None]
        rgb = np.where(mortar[:, :, None], np.array(c2, np.float32)[None, None, :], base)
    elif kind == "clouds":
        rgb = _mix(np, c1, c2, _noise(np, w, h, n, seed))
    elif kind == "stone":
        t = _noise(np, w, h, n, seed)
        crack = np.abs(_noise(np, w, h, n, int(seed) + 77) - 0.5) < 0.018
        rgb = _mix(np, c1, c2, np.clip(t * 0.7 + crack * 0.6, 0, 1))
    else:
        rgb = np.broadcast_to(np.array(c1, np.float32), (h, w, 3)).copy()
    if grain and kind != "image file":
        g = np.random.RandomState((int(seed) + 5) & 0x7FFFFFFF).rand(h, w, 1).astype(np.float32) - 0.5
        rgb = rgb + g * float(grain) * 2.55
    out = np.empty((h, w, 4), np.uint8)
    out[:, :, :3] = np.clip(rgb + 0.5, 0, 255)
    out[:, :, 3] = 255 if alpha is None else np.clip(alpha + 0.5, 0, 255)
    return Image.frombytes("RGBA", (w, h), out.tobytes())


def image_has_alpha(img):
    return img.mode == "RGBA" and img.getchannel("A").getextrema()[0] < 255


def rename_refs(doc, old, new):
    if not old or old == new:
        return 0
    pat = re.compile(r'(?m)^([ \t]*\w+[ \t]*=[ \t]*"?)' + re.escape(old) + r'("?[ \t\r]*)$')
    n = 0
    for e in list(doc.objects) + list(doc.nodes) + list(doc.snias or []):
        s = getattr(e, "script", "") or ""
        if old not in s:
            continue
        t, k = pat.subn(lambda m: m.group(1) + new + m.group(2), s)
        if k:
            e.script = t
            if isinstance(e, core.EdObject):
                e.edited = e.edited or e.raw_bytes is None
            n += k
    return n


class NewTexMixin(object):

    def nt_folder(self):
        own = self.pj_folder("textures")
        if own:
            return own
        d = (self.game_dirs or {}).get("textures") if getattr(self, "game_dirs", None) else None
        d = d or getattr(self, "tex_root_pct", None)
        if d and os.path.isdir(d):
            return d
        messagebox.showinfo("Textures folder", "Set the game folder first (Game > Set game folder). "
                                               "New textures are saved in its textures folder.")
        return None

    def nt_existing(self, name):
        p = self.tex_index.path_for(name) if getattr(self, "tex_index", None) else None
        if p:
            return p
        try:
            self.vp._ensure_tex_caches()
            return (self.vp._pct_cache or {}).get(name.lower())
        except Exception:
            return None

    def nt_image(self, name):
        import wrtexload
        self.vp._ensure_tex_caches()
        return wrtexload.load_texture_image(name, self.vp._png_cache, self.vp._pct_cache)

    def nt_save(self, name, img, folder=None):
        folder = folder or self.nt_folder()
        if not folder:
            return None
        path = os.path.join(folder, name + ".pct")
        PW.write_pct_dxt(img.tobytes(), img.size[0], img.size[1], path, alpha=image_has_alpha(img))
        return self._nt_saved(name, path)

    def _nt_saved(self, name, path):
        own = self._load_cfg_value("own_textures", [], want=list) or []
        if name.lower() not in own:
            self._save_cfg_value("own_textures", (own + [name.lower()])[-500:])
        self.vp.register_texture_file(name, path)
        self.vp._tex_alpha.pop(name.lower(), None)
        ix = getattr(self, "tex_index", None)
        if ix is not None:
            with ix._lock:
                ix.entries = sorted([e for e in ix.entries if e[0].lower() != name.lower()]
                                    + [(name, path, "")], key=lambda e: (e[2].lower(), e[0].lower()))
                ix.by_name[name.lower()] = path
        tp = getattr(self, "texpanel", None)
        if tp is not None:
            tp._thumbs.pop(path, None)
            tp._failed.discard(path)
            try:
                tp.relayout()
            except Exception:
                pass
        return path

    def nt_repeat(self, name, parts):
        import wrtexload as TL
        path = self.nt_existing(name)
        if not path or not str(path).lower().endswith(".pct") or name.lower().startswith(("nebo", "sky")):
            return name
        clamp = TL.pct_clamp(path)
        if not any(clamp):
            return name

        def outside(o, ids):
            for i in ids:
                fuv = o.face_uvs[i] if o.face_uvs and i < len(o.face_uvs) else o.faces[i][3:6]
                for k in fuv:
                    if k is not None and 0 <= k < len(o.uv_points):
                        if any(c and not -0.02 <= t <= 1.02 for c, t in zip(clamp, o.uv_points[k])):
                            return True
            return False
        if not any(outside(o, ids) for o, ids in parts if isinstance(o, core.EdObject) and not o.is_domain):
            return name
        new = clean_name(name) + "_rep"
        if not messagebox.askyesno(
                "This texture does not repeat",
                "%s is marked in its own file as a picture that is shown once and does not repeat, and here it "
                "would have to repeat. Its edge pixels get smeared over the rest, in the game too.\n\n"
                "Use a copy that repeats (%s)? The original stays as it is." % (name, new)):
            self.log("%s does not repeat: it smears past its edge, in the game too. Geometry > Fit texture to sides "
                     "shows it once per side instead." % name)
            return name
        have = self.nt_existing(new)
        if have and os.path.isfile(have) and not any(TL.pct_clamp(have)):
            return new
        folder = self.nt_folder()
        if not folder:
            return name
        with open(path, "rb") as fh:
            data = TL.pct_repeating(fh.read())
        out = os.path.join(folder, new + ".pct")
        if data is None or os.path.exists(out):
            self.log("Could not make a repeating copy of %s." % name)
            return name
        with open(out, "wb") as fh:
            fh.write(data)
        self._nt_saved(new, out)
        self.log("Made %s, a copy of %s that repeats. It is a new file: give it out with your level." % (new, name))
        return new

    def nt_repeat_picked(self, name):
        if getattr(self, "face_mode", False) and self.face_parts():
            return self.nt_repeat(name, self.face_parts())
        return self.nt_repeat(name, [(o, range(len(o.faces))) for o in self.selected_entities()
                                     if isinstance(o, core.EdObject)])

    def nt_assign(self, name, drop_detail=False, undo=True):
        fs = getattr(self, "face_sel", None)
        if getattr(self, "face_mode", False) and fs and fs[1]:
            if undo:
                self.push_undo("face texture")
            return self.ft_texture_parts(self.face_parts(), name), "face(s)"
        sel = self.selected_entities()
        objs = [o for o in sel if isinstance(o, core.EdObject) and not o.is_domain]
        acts = [a for a in sel if isinstance(a, core.EdActorMesh) and not getattr(a, "external", False)]
        if not objs and not acts:
            return 0, "object(s)"
        if undo:
            self.push_undo("set texture")
        tid = self.doc.tex_id(name)
        for o in objs:
            o.tex_id = tid
            if o.global_tex_id is not None:
                o.global_tex_id = tid
            if o.face_tex_ids:
                o.face_tex_ids = [tid] * len(o.face_tex_ids)
            if drop_detail and o.face_tex2:
                o.face_tex2 = []
            o.edited = True
        for a in acts:
            a.face_tex_ids = [tid] * max(1, len(a.faces or [0]))
            a.global_tex_id = tid
            a.edited = True
        self.doc.mark_geometry_dirty()
        self.doc.dirty = True
        self.refresh_tree()
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        self.build_inspector()
        return len(objs) + len(acts), "object(s)"

    def nt_color_texture(self, rgb):
        name = "col_%02X%02X%02X" % tuple(rgb)
        path = self.nt_existing(name)
        if not path or not os.path.isfile(path):
            if not self.nt_save(name, make_texture("plain colour", 32, 32, rgb)):
                return None
        return name

    def nt_set_look(self, objs, see=None, bright=None, both=None):
        n = 0
        for o in objs:
            p = NF.parse(o.name)
            flags, values = set(p["flags"]), dict(p["values"])
            if see is not None:
                values.pop("&tra", None)
                values.pop("&trb", None)
                if see > 0:
                    values["&trb"] = {"alpha": float(max(1, min(254, round(255 * (100 - see) / 100.0))))}
            for tok, want in (("&ln", bright), ("&ds", both)):
                if want is not None:
                    flags.discard(tok)
                    if want:
                        flags.add(tok)
            if flags == p["flags"] and values == p["values"]:
                continue
            old = o.name
            o.name = ""
            new = self.doc.unique_object_name(NF.apply_flags(old, flags, values))
            o.name = new
            o.edited = o.edited or o.raw_bytes is None
            rename_refs(self.doc, old, new)
            n += 1
        return n

    def nt_apply_plain(self, rgb, see=0, bright=False, both=False, shape=None, size=4.0):
        tex = self.nt_color_texture(rgb)
        if not tex:
            return None
        self.push_undo("plain colour")
        fs = getattr(self, "face_sel", None)
        on_faces = bool(not shape and getattr(self, "face_mode", False) and fs and fs[1])
        if shape:
            hit = self._surface_under_view()
            step = float(getattr(self, "snap", 1.0) or 1.0)
            half = max(0.05, float(size) / 2.0)
            p = hit if hit is not None else self.vp.cam.focus
            lift = 0.0 if hit is None else (0.02 if shape == "plane" else half)
            at = GF.snap_point(self, p, step, (0, 2))
            made = self.doc.add_primitive(shape, "Color" + shape.capitalize(), at[0], p[1] + lift, at[2], half, tex=tex)
            self.grid_new_object(made)
            self._select_new(made)
            n, what = 1, "new object"
        else:
            n, what = self.nt_assign(tex, drop_detail=True, undo=False)
        if not on_faces:
            self.nt_set_look([o for o in self.selected_entities()
                              if isinstance(o, core.EdObject) and not o.is_domain], see, bright, both)
        self.refresh_tree()
        self.vp.invalidate_display_lists()
        self.vp.request_redraw()
        self.build_inspector()
        self.log("Plain colour %s on %d %s%s." % (
            rgb_hex(rgb), n, what, "" if on_faces or not see else ", %d%% see-through" % see))
        return n

    def plain_color_dialog(self, new_object=False):
        from wr_lgedit import THEME
        fs = getattr(self, "face_sel", None)
        on_faces = bool(getattr(self, "face_mode", False) and fs and fs[1]) and not new_object
        sel = [o for o in self.selected_entities()
               if isinstance(o, (core.EdObject, core.EdActorMesh)) and not getattr(o, "is_domain", False)]
        if not on_faces and not sel:
            new_object = True
        mem = self._load_cfg_value("plain_color", {}, want=dict) or {}
        win, frm = self._nt_window("Plain coloured object" if new_object else "Plain colour", THEME)
        what = ("A new object in one flat colour." if new_object else
                "%s get one flat colour." % self.face_count() if on_faces else
                "%d selected object(s) get one flat colour." % len(sel))
        ttk.Label(frm, text=what + "\nIt is a small texture of its own, so it looks the same for everyone,\n"
                                   "with mirrors on or off.", justify="left", font=THEME["font_small"],
                  foreground=THEME["fg_dim"]).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 6))
        cv = self._nt_color_row(win, frm, 1, "Colour", mem.get("color", "#D03030"), THEME)
        shv = tk.StringVar(value=mem.get("shape", "box"))
        szv = tk.StringVar(value=str(mem.get("size", 4)))
        r = 2
        if new_object:
            ttk.Label(frm, text="Shape").grid(row=r, column=0, sticky="w")
            ttk.Combobox(frm, textvariable=shv, values=SHAPES, state="readonly", width=12).grid(
                row=r, column=1, sticky="w", pady=2)
            r += 1
            ttk.Label(frm, text="Size (units)").grid(row=r, column=0, sticky="w")
            self._nt_entry(frm, szv, THEME).grid(row=r, column=1, sticky="w", pady=2)
            r += 1
        see = tk.IntVar(value=int(mem.get("see", 0)))
        bright = tk.BooleanVar(value=bool(mem.get("bright", False)))
        both = tk.BooleanVar(value=bool(mem.get("both", False)))
        obj = None if new_object or on_faces else next((o for o in sel if isinstance(o, core.EdObject)), None)
        if obj is not None:
            tr = NF.transparency(obj.name)
            see.set(int(round(100 - tr[1] * 100 / 255.0)) if tr else 0)
            bright.set(NF.unlit(obj.name))
            both.set(NF.double_sided(obj.name))
        if not on_faces:
            ttk.Label(frm, text="See-through %").grid(row=r, column=0, sticky="w")
            tk.Scale(frm, from_=0, to=95, orient="horizontal", variable=see, length=200,
                     bg=THEME["bg_panel"], fg=THEME["fg_text"], troughcolor=THEME["bg_field"],
                     highlightthickness=0).grid(row=r, column=1, columnspan=2, sticky="we")
            ttk.Checkbutton(frm, text="Always bright (ignores the level's light and shadows)",
                            variable=bright).grid(row=r + 1, column=0, columnspan=3, sticky="w")
            ttk.Checkbutton(frm, text="Visible from both sides", variable=both).grid(
                row=r + 2, column=0, columnspan=3, sticky="w")
            ttk.Label(frm, text="These three are written into the object's name (&trb, &ln, &ds).\n"
                                "Actor parts only take the colour.", font=THEME["font_small"],
                      foreground=THEME["fg_dim"], justify="left").grid(
                row=r + 3, column=0, columnspan=3, sticky="w")
            r += 4

        def ok(_e=None):
            try:
                rgb = hex_rgb(cv.get())
                size = float(szv.get())
            except ValueError as ex:
                messagebox.showerror("Plain colour", str(ex), parent=win)
                return
            self._save_cfg_value("plain_color", dict(color=rgb_hex(rgb), shape=shv.get(), size=size,
                                                     see=int(see.get()), bright=bool(bright.get()),
                                                     both=bool(both.get())))
            win.destroy()
            try:
                self.nt_apply_plain(rgb, 0 if on_faces else int(see.get()), bool(bright.get()),
                                    bool(both.get()), shape=shv.get() if new_object else None, size=size)
            except OSError as ex:
                messagebox.showerror("Plain colour", "Could not write the texture:\n%s" % ex)
        self._nt_buttons(frm, r, (("Cancel", win.destroy), ("Add" if new_object else "Apply", ok)))
        win.bind("<Return>", ok)
        win.nt = dict(color=cv, see=see, bright=bright, both=both, shape=shv, size=szv, ok=ok)
        return win

    def _nt_window(self, title, THEME):
        win = tk.Toplevel(self.root)
        win.title(title)
        win.configure(bg=THEME["bg_panel"])
        win.transient(self.root)
        frm = ttk.Frame(win)
        frm.pack(fill="both", expand=True, padx=12, pady=10)
        frm.columnconfigure(1, weight=1)
        win.bind("<Escape>", lambda _e: win.destroy())
        win.geometry("+%d+%d" % (max(0, self.root.winfo_rootx() + 160),
                                 max(0, self.root.winfo_rooty() + 110)))
        return win, frm

    def _nt_entry(self, frm, var, THEME, width=12):
        return tk.Entry(frm, textvariable=var, width=width, bg=THEME["bg_field"], fg=THEME["fg_text"],
                        insertbackground=THEME["fg_text"])

    def _nt_color_row(self, win, frm, r, label, start, THEME, changed=None):
        v = tk.StringVar(value=start)
        lab = ttk.Label(frm, text=label)
        lab.grid(row=r, column=0, sticky="w", pady=2, padx=(0, 8))
        ent = self._nt_entry(frm, v, THEME, 10)
        ent.grid(row=r, column=1, sticky="w")
        sw = tk.Button(frm, width=6, relief="flat", bg=start, activebackground=start)
        sw.grid(row=r, column=2, sticky="w", padx=6)

        def pick():
            got = colorchooser.askcolor(color=v.get() or "#FFFFFF", title=label, parent=win)[1]
            if got:
                v.set(got.upper())

        def sync(*_a):
            try:
                c = rgb_hex(hex_rgb(v.get()))
            except ValueError:
                return
            sw.configure(bg=c, activebackground=c)
            if changed:
                changed()
        sw.configure(command=pick)
        v.trace_add("write", sync)
        v.row_widgets = (lab, ent, sw)
        return v

    def _nt_buttons(self, frm, r, items):
        bar = ttk.Frame(frm)
        bar.grid(row=r, column=0, columnspan=4, sticky="e", pady=(10, 0))
        for txt, fn in items:
            ttk.Button(bar, text=txt, command=fn).pack(side="left", padx=3)
        return bar

    def new_texture_dialog(self, kind=None, source=None):
        from wr_lgedit import THEME
        folder = self.nt_folder()
        if not folder:
            return None
        mem = self._load_cfg_value("new_texture", {}, want=dict) or {}
        win, frm = self._nt_window("New texture", THEME)
        st = {"img": None, "file": None, "job": None, "photo": None, "auto": ""}
        kv = tk.StringVar(value=kind or mem.get("kind", "plain colour"))
        nv = tk.StringVar()
        wv = tk.StringVar(value=str(mem.get("w", 256)))
        hv = tk.StringVar(value=str(mem.get("h", 256)))
        cnt = tk.StringVar(value=str(mem.get("count", 4)))
        seed = tk.IntVar(value=int(mem.get("seed", 1)))
        grain = tk.IntVar(value=int(mem.get("grain", 0)))
        power = tk.IntVar(value=int(mem.get("strength", 100)))
        tile = tk.BooleanVar(value=False)
        alpha = tk.BooleanVar(value=True)
        srcv = tk.StringVar(value=source or "")

        left = ttk.Frame(frm)
        left.grid(row=0, column=0, sticky="nw")
        left.columnconfigure(1, weight=1)
        right = ttk.Frame(frm)
        right.grid(row=0, column=1, sticky="ne", padx=(14, 0))
        cvs = tk.Canvas(right, width=320, height=320, bg=THEME["bg_canvas"], highlightthickness=0)
        cvs.pack()
        info = ttk.Label(right, text="", font=THEME["font_small"], foreground=THEME["fg_dim"])
        info.pack(anchor="w", pady=(4, 0))
        rows = {}

        def line(key, r, label, widget):
            lab = ttk.Label(left, text=label)
            lab.grid(row=r, column=0, sticky="w", pady=2, padx=(0, 8))
            widget.grid(row=r, column=1, columnspan=2, sticky="we", pady=2)
            rows[key] = (lab, widget)

        def later(*_a):
            if st["job"]:
                win.after_cancel(st["job"])
            st["job"] = win.after(60, preview)

        kb = ttk.Combobox(left, textvariable=kv, values=KINDS, state="readonly", width=22)
        line("kind", 0, "Make", kb)
        ne = self._nt_entry(left, nv, THEME, 24)
        line("name", 1, "Name", ne)
        szf = ttk.Frame(left)
        ttk.Combobox(szf, textvariable=wv, values=SIZES, state="readonly", width=6).pack(side="left")
        ttk.Label(szf, text=" x ").pack(side="left")
        ttk.Combobox(szf, textvariable=hv, values=SIZES, state="readonly", width=6).pack(side="left")
        line("size", 2, "Size (pixels)", szf)
        c1 = self._nt_color_row(win, left, 3, "Colour", mem.get("c1", "#B08050"), THEME, later)
        c2 = self._nt_color_row(win, left, 4, "Second colour", mem.get("c2", "#503020"), THEME, later)
        rows["c1"], rows["c2"] = c1.row_widgets, c2.row_widgets
        line("count", 5, "How many", self._nt_entry(left, cnt, THEME, 6))

        def scale(var, a, b):
            return tk.Scale(left, from_=a, to=b, orient="horizontal", variable=var, command=later,
                            bg=THEME["bg_panel"], fg=THEME["fg_text"], troughcolor=THEME["bg_field"],
                            highlightthickness=0, length=180)
        line("seed", 6, "Variation", scale(seed, 1, 99))
        line("grain", 7, "Grain", scale(grain, 0, 40))
        line("power", 8, "Strength %", scale(power, 0, 100))
        ff = ttk.Frame(left)
        fl = ttk.Label(ff, text="(none)", width=26)
        fl.pack(side="left")

        def use_file(p):
            from PIL import Image
            try:
                if p.lower().endswith(".pct"):
                    import wrtexload
                    im = wrtexload._load_pct(p, "rgba")
                    if im is None:
                        raise ValueError("cannot read this .pct")
                else:
                    im = Image.open(p)
                    im.load()
                im = im.convert("RGBA")
            except Exception as ex:
                messagebox.showerror("Picture", "Could not open the picture:\n%s" % ex, parent=win)
                return
            st["file"] = im
            fl.config(text="%s (%d x %d)" % (os.path.basename(p)[:18], im.size[0], im.size[1]))
            wv.set(str(pow2(im.size[0])))
            hv.set(str(pow2(im.size[1])))
            suggest(clean_name(os.path.basename(p)))
            later()

        def browse():
            p = filedialog.askopenfilename(title="Picture for the texture", filetypes=IMAGE_TYPES, parent=win)
            if p:
                use_file(p)
        ttk.Button(ff, text="Browse...", command=browse).pack(side="left", padx=4)
        line("file", 9, "Picture", ff)
        names = set(self.doc.textures)
        if getattr(self, "tex_index", None):
            names |= set(e[0] for e in self.tex_index.entries)
        sb = ttk.Combobox(left, textvariable=srcv, values=sorted(names, key=str.lower), width=24)
        line("src", 10, "Texture", sb)
        line("tile", 11, "", ttk.Checkbutton(left, text="Blend the edges so it repeats without seams",
                                             variable=tile, command=later))
        line("alpha", 12, "", ttk.Checkbutton(left, text="Keep the picture's transparent parts",
                                              variable=alpha, command=later))

        need = {"plain colour": ("c1", "grain"), "gradient down": ("c1", "c2", "grain"),
                "gradient across": ("c1", "c2", "grain"), "bricks": ("c1", "c2", "count", "seed", "grain"),
                "clouds": ("c1", "c2", "count", "seed", "grain"),
                "stone": ("c1", "c2", "count", "seed", "grain"), "image file": ("file", "tile", "alpha"),
                "recolour a texture": ("src", "c1", "power", "grain")}
        optional = ("c1", "c2", "count", "seed", "grain", "power", "file", "src", "tile", "alpha")

        def suggest(base):
            if nv.get().strip() and nv.get() != st["auto"]:
                return
            base = base or "my_texture"
            n, i = base, 1
            while self.nt_existing(n):
                i += 1
                n = "%s_%02d" % (base, i)
            st["auto"] = n
            nv.set(n)

        def on_kind(_e=None):
            k = kv.get()
            show = need.get(k, ("c1", "c2", "count", "grain"))
            for key in optional:
                for wd in rows[key]:
                    if key in show:
                        wd.grid()
                    else:
                        wd.grid_remove()
            if k == "recolour a texture" and srcv.get():
                on_src()
            elif k != "image file" or st["file"] is None:
                suggest(clean_name("my_" + k.split()[0]))
            later()

        def on_src(_e=None):
            im = self.nt_image(srcv.get().strip())
            if im is not None:
                wv.set(str(pow2(im.size[0])))
                hv.set(str(pow2(im.size[1])))
                suggest(clean_name(srcv.get().strip() + "_recolour"))
            later()
        sb.bind("<<ComboboxSelected>>", on_src)
        sb.bind("<Return>", on_src)
        kb.bind("<<ComboboxSelected>>", on_kind)

        def build():
            k = kv.get()
            image = st["file"] if k == "image file" else (
                self.nt_image(srcv.get().strip()) if k == "recolour a texture" else None)
            try:
                n = int(float(cnt.get()))
            except ValueError:
                n = 1
            return make_texture(k, int(wv.get()), int(hv.get()), hex_rgb(c1.get()), hex_rgb(c2.get()),
                                count=n, seed=seed.get(), grain=grain.get(), image=image,
                                tile=tile.get() and k == "image file",
                                keep_alpha=alpha.get() or k != "image file", strength=power.get() / 100.0)

        def preview():
            from PIL import Image, ImageTk
            st["job"] = None
            cvs.delete("all")
            try:
                im = build()
            except Exception as ex:
                st["img"] = None
                cvs.create_text(160, 160, text=str(ex), fill=THEME["fg_dim"], width=280)
                info.config(text="")
                return
            st["img"] = im
            w, h = im.size
            k = 160.0 / max(w, h)
            small = im.resize((max(1, int(w * k)), max(1, int(h * k))), Image.NEAREST if k > 1 else Image.LANCZOS)
            sheet = Image.new("RGBA", (320, 320), (70, 70, 76, 255))
            for yy in range(0, 320, small.size[1]):
                for xx in range(0, 320, small.size[0]):
                    sheet.paste(small, (xx, yy), small)
            st["photo"] = ImageTk.PhotoImage(sheet, master=win)
            cvs.create_image(0, 0, image=st["photo"], anchor="nw")
            info.config(text="%d x %d, shown repeating%s" % (
                w, h, ", with transparency" if image_has_alpha(im) else ""))

        for v in (wv, hv, cnt):
            v.trace_add("write", later)

        def create(use):
            name = clean_name(nv.get())
            if not name:
                messagebox.showerror("New texture", "Give it a name.", parent=win)
                return
            try:
                im = build()
            except Exception as ex:
                messagebox.showerror("New texture", str(ex), parent=win)
                return
            old = self.nt_existing(name)
            if old and os.path.isfile(old):
                own = self._load_cfg_value("own_textures", [], want=list) or []
                if name.lower() not in own:
                    messagebox.showerror("New texture", "The game already has a texture called %s.\n"
                                                        "Pick another name." % name, parent=win)
                    return
                if not messagebox.askyesno("New texture", "You already made %s. Replace it?" % name, parent=win):
                    return
            try:
                path = self.nt_save(name, im, folder)
            except OSError as ex:
                messagebox.showerror("New texture", "Could not write the file:\n%s" % ex, parent=win)
                return
            self._save_cfg_value("new_texture", dict(kind=kv.get(), w=int(wv.get()), h=int(hv.get()),
                                                     c1=c1.get(), c2=c2.get(), count=cnt.get(), seed=seed.get(),
                                                     grain=grain.get(), strength=power.get()))
            self.doc.tex_id(name)
            self.doc.dirty = True
            self.refresh_tree()
            self.log("New texture '%s' (%d x %d) saved as %s" % (name, im.size[0], im.size[1], path))
            if use:
                n, what = self.nt_assign(name)
                self.log("   on %d %s" % (n, what) if n else
                         "   nothing is selected; it is in the level's texture list")
            if st["job"]:
                win.after_cancel(st["job"])
            win.destroy()

        self._nt_buttons(frm, 1, (("Cancel", win.destroy), ("Create", lambda: create(False)),
                                  ("Create and use on the selection", lambda: create(True))))
        on_kind()
        ne.focus_set()
        win.nt = dict(kind=kv, name=nv, w=wv, h=hv, c1=c1, c2=c2, count=cnt, src=srcv, create=create,
                      on_kind=on_kind, on_src=on_src, use_file=use_file, preview=preview, state=st)
        return win
