import colorsys
import math
import os
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, colorchooser

import wr_meshedit as ME
import wr_newtex as NT

FONT_TYPES = [("Fonts", "*.ttf *.otf *.ttc"), ("All files", "*.*")]
QUICK = ("#FFFFFF", "#000000", "#E02020", "#FF8000", "#FFD700", "#30C030", "#30A0FF", "#A040E0")
DEFAULTS = dict(text="WILL ROCK", colors=[], color="#FFD700", font="Arial Bold", size=0, spacing=0, line=100,
                align="center", outline=0, outline_color="#000000", shadow=0, shadow_color="#000000",
                solid=False, bg="#303030", margin=4, w=512, h=128)
MAX_TEXT = 600


def system_fonts():
    out = {}
    try:
        import winreg
    except ImportError:
        return out
    windir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            k = winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts")
        except OSError:
            continue
        i = 0
        while True:
            try:
                name, path, _t = winreg.EnumValue(k, i)
            except OSError:
                break
            i += 1
            path = str(path)
            if not path.lower().endswith((".ttf", ".otf", ".ttc")):
                continue
            if not os.path.isabs(path):
                path = os.path.join(windir, path)
            for n, part in enumerate(name.split(" (")[0].split(" & ")):
                out.setdefault(part.strip(), (path, n))
        winreg.CloseKey(k)
    return out


def load_font(where, size):
    from PIL import ImageFont
    path, index = where
    return ImageFont.truetype(path, max(1, int(size)), index=index, layout_engine=ImageFont.Layout.BASIC)


def layout(font, text, spacing=0.0, line=100, align="center"):
    asc, desc = font.getmetrics()
    step = (asc + desc) * line / 100.0
    rows, n = [], 0
    for li, row in enumerate(text.split("\n")):
        items, width = [], 0.0
        for i, ch in enumerate(row):
            x = font.getlength(row[:i + 1]) - font.getlength(ch) + i * spacing
            items.append((n + i, ch, x))
            width = x + font.getlength(ch)
        rows.append((items, width, li * step))
        n += len(row) + 1
    wide = max([r[1] for r in rows] or [0.0])
    out, box = [], None
    for items, width, y in rows:
        dx = {"left": 0.0, "right": wide - width}.get(align, (wide - width) / 2.0)
        for i, ch, x in items:
            if ch.isspace():
                continue
            out.append((i, ch, x + dx, y))
            b = font.getbbox(ch)
            c = (x + dx + b[0], y + b[1], x + dx + b[2], y + b[3])
            box = c if box is None else (min(box[0], c[0]), min(box[1], c[1]), max(box[2], c[2]), max(box[3], c[3]))
    return out, box or (0.0, 0.0, 1.0, 1.0)


def turn_upright(o, ids):
    groups = {}
    for fi in ids:
        if 0 <= fi < len(o.faces) and ME.face_uv_indices(o, fi):
            groups.setdefault(tuple(round(c, 2) + 0.0 for c in ME.face_normal(o, fi)), []).append(fi)
    if not groups:
        return 0
    ME._detach(o)
    turned = 0
    for faces in groups.values():
        best, area = None, 1e-9
        for fi in faces:
            a, b, c = (o.verts[v] for v in o.faces[fi][:3])
            e1, e2 = [b[k] - a[k] for k in range(3)], [c[k] - a[k] for k in range(3)]
            n = ME.face_normal(o, fi)
            up = (0.0, 1.0, 0.0) if abs(n[1]) < 0.9 else (0.0, 0.0, -1.0)
            d = sum(up[k] * n[k] for k in range(3))
            up = [up[k] - d * n[k] for k in range(3)]
            ln = math.sqrt(sum(x * x for x in up))
            up = [x / ln for x in up]
            right = [up[1] * n[2] - up[2] * n[1], up[2] * n[0] - up[0] * n[2], up[0] * n[1] - up[1] * n[0]]
            r1, t1 = sum(e1[k] * right[k] for k in range(3)), sum(e1[k] * up[k] for k in range(3))
            r2, t2 = sum(e2[k] * right[k] for k in range(3)), sum(e2[k] * up[k] for k in range(3))
            det = r1 * t2 - r2 * t1
            ua, ub, uc = (ME.uv_of(o, i) for i in ME.face_uv_indices(o, fi))
            if abs(det) <= area:
                continue
            m = []
            for k in (0, 1):
                d1, d2 = ub[k] - ua[k], uc[k] - ua[k]
                m.append(((d1 * t2 - d2 * t1) / det, (d2 * r1 - d1 * r2) / det))
            best, area = (m, abs(n[1]) >= 0.9), abs(det)
        if best is None:
            continue
        (gu, gv), flat = best
        lu, lv = math.hypot(*gu) or 1.0, math.hypot(*gv) or 1.0
        gu, gv = (gu[0] / lu, gu[1] / lu), (gv[0] / lv, gv[1] / lv)
        if flat and gu[0] * gv[1] - gu[1] * gv[0] < 0:
            continue
        swaps = ((1, 0, 0, 1), (-1, 0, 0, 1), (1, 0, 0, -1), (-1, 0, 0, -1),
                 (0, 1, 1, 0), (0, -1, 1, 0), (0, 1, -1, 0), (0, -1, -1, 0))
        a, b, c, d = max(swaps, key=lambda s: (s[0] * gu[0] + s[1] * gv[0]) - (s[2] * gu[1] + s[3] * gv[1]))
        if (a, b, c, d) == (1, 0, 0, 1):
            continue
        ME.unweld_uvs(o, faces)
        uv = sorted({i for fi in faces for i in ME.face_uv_indices(o, fi)})
        pts = [ME.uv_of(o, i) for i in uv]
        cu = (min(p[0] for p in pts) + max(p[0] for p in pts)) * 0.5
        cv = (min(p[1] for p in pts) + max(p[1] for p in pts)) * 0.5
        for i, p in zip(uv, pts):
            x, y = p[0] - cu, p[1] - cv
            o.uv_points[i] = (cu + a * x + b * y, cv + c * x + d * y)
        turned += len(faces)
    if turned:
        o.edited = True
    return turned


def box_blur(np, a, r):
    for axis in (0, 1):
        n = a.shape[axis]
        c = np.concatenate([np.zeros_like(a.take([0], axis), np.float64), np.cumsum(a, axis, np.float64)], axis)
        i = np.arange(n)
        a = (c.take(np.minimum(i + r + 1, n), axis) - c.take(np.maximum(i - r, 0), axis)) / (2.0 * r + 1.0)
    return a.astype(np.float32)


def render_text(spec, w, h, where):
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter
    s = dict(DEFAULTS, **spec)
    w, h = int(w), int(h)
    text = s["text"].replace("\t", "    ")[:MAX_TEXT]
    if not text.strip():
        raise ValueError("Type some text first.")
    k = h / 128.0
    outline = max(0, int(round(float(s["outline"]) * k)))
    shadow = float(s["shadow"]) * k
    spacing = float(s["spacing"]) * k
    room_w = w * (1 - float(s["margin"]) / 50.0) - 2 * outline - shadow
    room_h = h * (1 - float(s["margin"]) / 50.0) - 2 * outline - shadow
    size = int(float(s["size"]))

    def made(px):
        f = load_font(where, px)
        return (f,) + layout(f, text, spacing, float(s["line"]), s["align"])
    if size <= 0:
        lo, hi = 4, max(8, int(h * 2))
        while lo < hi:
            mid = (lo + hi + 1) // 2
            b = made(mid)[2]
            if b[2] - b[0] <= room_w and b[3] - b[1] <= room_h:
                lo = mid
            else:
                hi = mid - 1
        size = lo
    font, glyphs, box = made(size)
    if s["align"] == "left":
        ox = w * float(s["margin"]) / 100.0 + outline - box[0]
    elif s["align"] == "right":
        ox = w - w * float(s["margin"]) / 100.0 - outline - shadow - box[2]
    else:
        ox = (w - shadow - (box[2] - box[0])) / 2.0 - box[0]
    oy = (h - shadow - (box[3] - box[1])) / 2.0 - box[1]

    def cover(items, stroke=0, off=0.0):
        im = Image.new("L", (w, h), 0)
        d = ImageDraw.Draw(im)
        for _i, ch, x, y in items:
            d.text((x + ox + off, y + oy + off), ch, font=font, fill=255, stroke_width=stroke)
        return im

    acc = np.zeros((h, w, 4), np.float32)
    if s["solid"]:
        acc[:, :, :3] = NT.hex_rgb(s["bg"])
        acc[:, :, 3] = 1.0

    def over(mask, color):
        a = np.asarray(mask, np.float32)[:, :, None] / 255.0
        acc[:, :, :3] = np.array(NT.hex_rgb(color), np.float32) * a + acc[:, :, :3] * (1 - a)
        acc[:, :, 3:] = a + acc[:, :, 3:] * (1 - a)
    if shadow > 0:
        over(cover(glyphs, outline, shadow).filter(ImageFilter.GaussianBlur(shadow * 0.35)), s["shadow_color"])
    if outline > 0:
        over(cover(glyphs, outline), s["outline_color"])
    groups = {}
    cols = list(s["colors"] or [])
    for g in glyphs:
        groups.setdefault((cols[g[0]] if g[0] < len(cols) else None) or s["color"], []).append(g)
    for color, items in groups.items():
        over(cover(items), color)

    alpha = acc[:, :, 3]
    out = np.empty((h, w, 4), np.uint8)
    rgb = np.empty((h, w, 3), np.float32)
    rgb[:] = acc[:, :, :3].reshape(-1, 3).sum(0) / max(float(alpha.sum()), 1e-3)
    if not s["solid"]:
        for radius in (24, 6, 2):
            a = box_blur(np, alpha, radius)
            near = a > 1e-3
            for c in range(3):
                p = box_blur(np, acc[:, :, c], radius)
                rgb[:, :, c][near] = p[near] / a[near]
    solid = alpha > 1e-2
    rgb[solid] = acc[:, :, :3][solid] / alpha[solid][:, None]
    out[:, :, :3] = np.clip(rgb + 0.5, 0, 255)
    out[:, :, 3] = np.clip(alpha * 255.0 + 0.5, 0, 255)
    return Image.frombytes("RGBA", (w, h), out.tobytes()), size, box


class TextTexMixin(object):

    def tt_fonts(self):
        f = getattr(self, "_tt_fonts", None)
        if f is None:
            f = system_fonts()
            for p in self._load_cfg_value("text_fonts", [], want=list) or []:
                if os.path.isfile(p):
                    f[self._tt_file_name(p)] = (p, 0)
            self._tt_fonts = f
        return f

    @staticmethod
    def _tt_file_name(path):
        try:
            return " ".join(load_font((path, 0), 12).getname()) + "  (file)"
        except Exception:
            return os.path.basename(path) + "  (file)"

    def tt_specs(self):
        return self._load_cfg_value("text_textures", {}, want=dict) or {}

    def _tt_upright(self):
        fs = getattr(self, "face_sel", None)
        if getattr(self, "face_mode", False) and fs and fs[1]:
            todo = [(o, sorted(ids)) for o, ids in self.face_parts()]
        else:
            todo = [(o, range(len(o.faces))) for o in self.selected_entities()
                    if getattr(o, "faces", None) and not getattr(o, "is_domain", False)
                    and not getattr(o, "external", False)]
        if sum(turn_upright(o, ids) for o, ids in todo):
            self.doc.mark_geometry_dirty()
            self.vp.drop_object_lists([o for o, _ids in todo])
            self.build_inspector()

    def text_texture_dialog(self, name=None):
        from wr_lgedit import THEME
        folder = self.nt_folder()
        if not folder:
            return None
        fonts = self.tt_fonts()
        specs = self.tt_specs()
        start = dict(DEFAULTS)
        if name and name.lower() in specs:
            start.update(specs[name.lower()])
        else:
            mem = self._load_cfg_value("text_texture_last", {}, want=dict) or {}
            start.update({k: v for k, v in mem.items() if k not in ("text", "colors")})
            name = None
        win, frm = self._nt_window("Text texture", THEME)
        st = dict(img=None, job=None, photo=None, auto="", busy=False)
        left = ttk.Frame(frm)
        left.grid(row=0, column=0, sticky="nw")
        left.columnconfigure(1, weight=1)
        right = ttk.Frame(frm)
        right.grid(row=0, column=1, sticky="ne", padx=(14, 0))
        cvs = tk.Canvas(right, width=400, height=400, bg=THEME["bg_canvas"], highlightthickness=0)
        cvs.pack()
        info = ttk.Label(right, text="", font=THEME["font_small"], foreground=THEME["fg_dim"], justify="left")
        info.pack(anchor="w", pady=(4, 0))

        def later(*_a):
            if st["busy"]:
                return
            if st["job"]:
                win.after_cancel(st["job"])
            st["job"] = win.after(80, preview)

        def label(r, text):
            ttk.Label(left, text=text).grid(row=r, column=0, sticky="nw", pady=2, padx=(0, 8))

        label(0, "Text")
        box = tk.Text(left, width=34, height=4, bg=THEME["bg_field"], fg=THEME["fg_text"], undo=False,
                      insertbackground=THEME["fg_text"], selectbackground="#4060A0", font=("Segoe UI", 14, "bold"),
                      exportselection=False)
        box.grid(row=0, column=1, columnspan=3, sticky="we", pady=2)
        tags = set()

        def tag_of(color):
            t = "c" + color
            if t not in tags:
                tags.add(t)
                box.tag_configure(t, foreground=color)
                box.tag_raise("sel")
            return t

        def put(a, b, color):
            for t in tags:
                box.tag_remove(t, a, b)
            if color:
                box.tag_add(tag_of(color), a, b)

        def chosen():
            try:
                return box.index("sel.first"), box.index("sel.last")
            except tk.TclError:
                return "1.0", "end-1c"

        def paint(color):
            a, b = chosen()
            put(a, b, color)
            later()

        def each(fn):
            a, b = chosen()
            n = len(box.get(a, b))
            idx = [i for i in range(n) if not box.get("%s+%dc" % (a, i)).isspace()]
            for k, i in enumerate(idx):
                put("%s+%dc" % (a, i), "%s+%dc" % (a, i + 1), fn(k / float(max(1, len(idx) - 1)), k, len(idx)))
            later()

        def rainbow():
            each(lambda _t, k, n: NT.rgb_hex([255 * c for c in colorsys.hsv_to_rgb(k / float(max(1, n)), 0.9, 1.0)]))

        def two_colors():
            c1 = colorchooser.askcolor(title="First letter", parent=win)[1]
            c2 = colorchooser.askcolor(title="Last letter", parent=win)[1] if c1 else None
            if c2:
                fade_letters(c1, c2)

        def fade_letters(c1, c2):
            a, b = NT.hex_rgb(c1), NT.hex_rgb(c2)
            each(lambda t, _k, _n: NT.rgb_hex([a[c] + (b[c] - a[c]) * t for c in range(3)]))

        label(1, "Colour letters")
        bar = ttk.Frame(left)
        bar.grid(row=1, column=1, columnspan=3, sticky="w")
        for c in QUICK:
            tk.Button(bar, width=2, relief="flat", bg=c, activebackground=c, takefocus=0,
                      command=lambda c=c: paint(c)).pack(side="left", padx=1)

        def pick():
            got = colorchooser.askcolor(title="Letter colour", parent=win)[1]
            if got:
                paint(got.upper())
        ttk.Button(bar, text="Pick…", width=6, command=pick).pack(side="left", padx=(4, 0))
        bar2 = ttk.Frame(left)
        bar2.grid(row=2, column=1, columnspan=3, sticky="w", pady=(2, 0))
        for txt, cmd in (("Rainbow", rainbow), ("Two colours…", two_colors), ("Clear", lambda: paint(None))):
            ttk.Button(bar2, text=txt, command=cmd).pack(side="left", padx=(0, 4))
        ttk.Label(left, text="Select letters in the box first; with nothing selected it colours them all.",
                  font=THEME["font_small"], foreground=THEME["fg_dim"]).grid(row=3, column=1, columnspan=3, sticky="w")
        cv = self._nt_color_row(win, left, 4, "Other letters", start["color"], THEME, later)

        label(5, "Font")
        fv = tk.StringVar(value=start["font"])
        fb = ttk.Combobox(left, textvariable=fv, values=sorted(fonts, key=str.lower), width=28)
        fb.grid(row=5, column=1, columnspan=2, sticky="we", pady=2)

        def font_file(path=None):
            p = path or filedialog.askopenfilename(title="Font file", filetypes=FONT_TYPES, parent=win)
            if not p:
                return
            try:
                load_font((p, 0), 20)
            except Exception as ex:
                messagebox.showerror("Font", "Could not open this font:\n%s" % ex, parent=win)
                return
            nm = self._tt_file_name(p)
            fonts[nm] = (p, 0)
            own = [x for x in self._load_cfg_value("text_fonts", [], want=list) or [] if x != p]
            self._save_cfg_value("text_fonts", (own + [p])[-40:])
            fb.config(values=sorted(fonts, key=str.lower))
            fv.set(nm)
        ttk.Button(left, text="File…", width=6, command=font_file).grid(row=5, column=3, sticky="w", padx=4)

        def find_font():
            want = fv.get().strip().lower()
            for test in (lambda n: n == want, lambda n: n.startswith(want), lambda n: want in n):
                got = [n for n in sorted(fonts, key=len) if want and test(n.lower())]
                if got:
                    return got[0]
            return None

        def spin(parent, var, a, b, width=5, inc=1):
            s = tk.Spinbox(parent, textvariable=var, from_=a, to=b, width=width, increment=inc, bg=THEME["bg_field"],
                           fg=THEME["fg_text"], insertbackground=THEME["fg_text"], buttonbackground=THEME["bg_panel"])
            var.trace_add("write", later)
            return s
        V = {k: tk.StringVar(value=str(start[k])) for k in ("size", "spacing", "line", "outline", "shadow", "margin",
                                                           "w", "h")}
        fit = tk.BooleanVar(value=int(float(start["size"])) <= 0)
        if fit.get():
            V["size"].set("64")
        label(6, "Size")
        row = ttk.Frame(left)
        row.grid(row=6, column=1, columnspan=3, sticky="w")
        ttk.Checkbutton(row, text="Fill the texture", variable=fit, command=later).pack(side="left")
        ttk.Label(row, text="   or pixels").pack(side="left")
        spin(row, V["size"], 4, 1024).pack(side="left", padx=4)
        label(7, "Place")
        row = ttk.Frame(left)
        row.grid(row=7, column=1, columnspan=3, sticky="w")
        av = tk.StringVar(value=start["align"])
        ab = ttk.Combobox(row, textvariable=av, values=("left", "center", "right"), state="readonly", width=7)
        ab.pack(side="left")
        for txt, key, a, b in (("  letter gap", "spacing", -50, 100), ("  line %", "line", 50, 300),
                               ("  edge %", "margin", 0, 40)):
            ttk.Label(row, text=txt).pack(side="left")
            spin(row, V[key], a, b, 4).pack(side="left", padx=2)
        ov = self._nt_color_row(win, left, 8, "Outline", start["outline_color"], THEME, later)
        spin(left, V["outline"], 0, 40, 4).grid(row=8, column=3, sticky="w")
        sv = self._nt_color_row(win, left, 9, "Shadow", start["shadow_color"], THEME, later)
        spin(left, V["shadow"], 0, 40, 4).grid(row=9, column=3, sticky="w")
        solid = tk.BooleanVar(value=bool(start["solid"]))
        label(10, "Background")
        row = ttk.Frame(left)
        row.grid(row=10, column=1, columnspan=3, sticky="w")
        ttk.Radiobutton(row, text="Transparent", variable=solid, value=False, command=later).pack(side="left")
        ttk.Radiobutton(row, text="Solid colour", variable=solid, value=True, command=later).pack(side="left", padx=8)
        bv = self._nt_color_row(win, left, 11, "Background colour", start["bg"], THEME, later)
        label(12, "Texture size")
        row = ttk.Frame(left)
        row.grid(row=12, column=1, columnspan=3, sticky="w")
        for key, gap in (("w", " x "), ("h", "  ")):
            ttk.Combobox(row, textvariable=V[key], values=NT.SIZES, state="readonly", width=6).pack(side="left")
            ttk.Label(row, text=gap).pack(side="left")
            V[key].trace_add("write", later)

        def match():
            got = st.get("box")
            if not got:
                return
            ratio = max(0.02, (got[2] - got[0]) / max(1.0, got[3] - got[1]))
            sizes = [int(x) for x in NT.SIZES]
            h = int(V["h"].get())
            w = min(sizes, key=lambda x: abs(x - ratio * h))
            if ratio * h > 1024:
                w, h = 1024, min(sizes, key=lambda x: abs(x - 1024 / ratio))
            V["w"].set(str(w))
            V["h"].set(str(h))
        ttk.Button(row, text="Match the text's shape", command=match).pack(side="left")
        label(13, "Name")
        nv = tk.StringVar()
        ne = self._nt_entry(left, nv, THEME, 28)
        ne.grid(row=13, column=1, columnspan=2, sticky="we", pady=2)

        def spec():
            text = box.get("1.0", "end-1c")
            cols = []
            for i in range(min(len(text), MAX_TEXT)):
                got = [t for t in box.tag_names("1.0+%dc" % i) if t in tags]
                cols.append(got[-1][1:] if got else None)

            def num(key, default):
                try:
                    return float(V[key].get())
                except ValueError:
                    return default
            return dict(text=text, colors=cols if any(cols) else [], color=cv.get(), font=find_font() or fv.get(),
                        size=0 if fit.get() else max(4, int(num("size", 64))), spacing=num("spacing", 0),
                        line=max(20, num("line", 100)), align=av.get(), outline=max(0, num("outline", 0)),
                        outline_color=ov.get(), shadow=max(0, num("shadow", 0)), shadow_color=sv.get(),
                        solid=bool(solid.get()), bg=bv.get(), margin=max(0, min(45, num("margin", 4))),
                        w=int(V["w"].get()), h=int(V["h"].get()))

        def build():
            s = spec()
            where = fonts.get(s["font"])
            if where is None:
                raise ValueError("There is no font called '%s'." % fv.get())
            im, px, b = render_text(s, s["w"], s["h"], where)
            st["box"] = b
            return s, im, px

        def suggest():
            if nv.get().strip() and nv.get() != st["auto"]:
                return
            base = NT.clean_name("text_" + box.get("1.0", "1.end")[:20]).lower() or "text"
            n, i = base, 1
            while self.nt_existing(n):
                i += 1
                n = "%s_%02d" % (base, i)
            st["auto"] = n
            nv.set(n)

        def preview():
            from PIL import Image, ImageDraw, ImageTk
            st["job"] = None
            cvs.delete("all")
            try:
                s, im, px = build()
            except Exception as ex:
                st["img"] = None
                cvs.create_text(200, 200, text=str(ex), fill=THEME["fg_dim"], width=340)
                info.config(text="")
                return
            st["img"] = im
            suggest()
            k = 392.0 / max(im.size)
            size = (max(1, int(im.size[0] * k)), max(1, int(im.size[1] * k)))
            sheet = Image.new("RGBA", size, (120, 120, 126, 255))
            d = ImageDraw.Draw(sheet)
            for y in range(0, size[1], 12):
                for x in range((y // 12 % 2) * 12, size[0], 24):
                    d.rectangle((x, y, x + 11, y + 11), fill=(86, 86, 92, 255))
            sheet.alpha_composite(im.resize(size, Image.LANCZOS))
            st["photo"] = ImageTk.PhotoImage(sheet, master=win)
            cvs.create_image(200, 200, image=st["photo"])
            info.config(text="%d x %d, letters %d px, %s" % (
                im.size[0], im.size[1], px, "solid background" if s["solid"] else "transparent (the checks are empty)"))

        def edited(_e=None):
            if box.edit_modified():
                box.edit_modified(False)
                later()

        def create(use):
            nm = NT.clean_name(nv.get())
            if not nm:
                messagebox.showerror("Text texture", "Give it a name.", parent=win)
                return
            try:
                s, im, _px = build()
            except Exception as ex:
                messagebox.showerror("Text texture", str(ex), parent=win)
                return
            old = self.nt_existing(nm)
            if old and os.path.isfile(old) and nm.lower() != (name or "").lower():
                if nm.lower() not in (self._load_cfg_value("own_textures", [], want=list) or []):
                    messagebox.showerror("Text texture", "The game already has a texture called %s.\n"
                                                         "Pick another name." % nm, parent=win)
                    return
                if not messagebox.askyesno("Text texture", "You already made %s. Replace it?" % nm, parent=win):
                    return
            try:
                path = self.nt_save(nm, im, folder)
            except OSError as ex:
                messagebox.showerror("Text texture", "Could not write the file:\n%s" % ex, parent=win)
                return
            keep = self.tt_specs()
            keep.pop(nm.lower(), None)
            keep[nm.lower()] = s
            self._save_cfg_value("text_textures", dict(list(keep.items())[-200:]))
            self._save_cfg_value("text_texture_last", {k: v for k, v in s.items() if k not in ("text", "colors")})
            self.doc.tex_id(nm)
            self.doc.dirty = True
            self.refresh_tree()
            self.log("Text texture '%s' (%d x %d%s) saved as %s" % (
                nm, im.size[0], im.size[1], "" if s["solid"] else ", transparent", path))
            if use:
                n, what = self.nt_assign(nm)
                if n and upright.get():
                    self._tt_upright()
                self.log("   on %d %s" % (n, what) if n else
                         "   nothing is selected; it is in the level's texture list")
            self.vp.invalidate_display_lists()
            self.vp.request_redraw()
            if st["job"]:
                win.after_cancel(st["job"])
            win.destroy()

        upright = tk.BooleanVar(value=True)
        ttk.Checkbutton(left, text="Turn it on the selection so it reads the right way up", variable=upright).grid(
            row=14, column=1, columnspan=3, sticky="w")
        self._nt_buttons(frm, 1, (("Cancel", win.destroy), ("Save" if name else "Create", lambda: create(False)),
                                  ("%s and use on the selection" % ("Save" if name else "Create"),
                                   lambda: create(True))))
        box.insert("1.0", start["text"])
        for i, c in enumerate(start["colors"] or []):
            if c:
                put("1.0+%dc" % i, "1.0+%dc" % (i + 1), c)
        if name:
            nv.set(name)
        fv.trace_add("write", later)
        ab.bind("<<ComboboxSelected>>", later)
        box.bind("<<Modified>>", edited)
        box.edit_modified(False)
        box.focus_set()
        later()
        win.tt = dict(box=box, name=nv, font=fv, solid=solid, fit=fit, vars=V, color=cv, create=create, preview=preview,
                      put=put, rainbow=rainbow, fade=fade_letters, match=match, spec=spec, state=st,
                      font_file=font_file, outline=ov, shadow=sv, bg=bv)
        return win
