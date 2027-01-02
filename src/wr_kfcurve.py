
import tkinter as tk

import wr_seqbar as SB

COMP_COLOURS = ("#ff5555", "#5dd55d", "#5588ff", "#dddddd")
COMP_NAMES3 = ("X", "Y", "Z")
COMP_NAMES4 = ("W", "X", "Y", "Z")

RULER_H = 22
DOPE_ROW_H = 18
PAD_L = 54
PAD_R = 14
PAD_B = 22

KEY_R = 4.0
HIT_R = 7.0


def comp_names(n):
    return COMP_NAMES4 if n == 4 else COMP_NAMES3[:n]


class CurveEditor(tk.Canvas):

    def __init__(self, master, provider, theme, **kw):
        self.P = provider
        self.T = theme
        tk.Canvas.__init__(self, master, bg=theme["bg_field"],
                           highlightthickness=0, **kw)
        self.f0, self.f1 = 0.0, 60.0
        self.v0, self.v1 = -1.0, 1.0
        self._drag = None
        self._sel = set()
        self._box = None
        self._auto = True
        self.snap = 0.0
        self.beats = None
        self.bind("<Configure>", lambda _e: self.redraw())
        self.bind("<Button-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Button-3>", self._on_pan_start)
        self.bind("<B3-Motion>", self._on_pan)
        self.bind("<Double-Button-1>", self._on_double)
        self.bind("<MouseWheel>", self._on_wheel)
        self.bind("<Button-4>", lambda e: self._on_wheel(e, 1))
        self.bind("<Button-5>", lambda e: self._on_wheel(e, -1))
        self.bind("<Key-Delete>", lambda _e: self.delete_selected())
        self.bind("<Key-BackSpace>", lambda _e: self.delete_selected())
        self.configure(takefocus=1)

                                                                           

    def _rows(self):
        return self.P.tracks()

    def snap_frame(self, f, e):
        b = self.beats() if self.beats else None
        if b is not None and b.snapping():
            return float(round(f)) if e.state & 0x0004 else b.nearest(f)
        step = self.snap
        if e.state & 0x0004:
            step = 0.0 if step > 0 else 1.0
        return round(f / step) * step if step > 0 else f

    def _key_shape(self, tr, f, x, y):
        owner = getattr(self.P, "owner", lambda: None)()
        mode = owner.mode_at(f) if owner is not None else ""
        k = KEY_R
        if mode == "snap":
            return (x - k, y - k, x + k, y - k, x + k, y + k, x - k, y + k)
        if mode in ("flowing", ""):
            return (x, y - k, x + k, y, x, y + k, x - k, y)
        return (x - k, y - k, x + k + 1, y, x - k, y + k)

    def _dope_h(self):
        return DOPE_ROW_H * max(1, len(self._rows())) + 6

    def _seqs(self):
        get = getattr(self.P, "sequences", None)
        return get() if get else ([], None)

    def _strip_h(self):
        seqs, _cur = self._seqs()
        return min(SB.MOST, max(SB.lanes(seqs)) + 1) * SB.LANE + 4 if seqs else 0

    def _curve_top(self):
        return RULER_H + self._strip_h() + self._dope_h()

    def x_of(self, frame):
        w = max(1, self.winfo_width() - PAD_L - PAD_R)
        span = max(1e-6, self.f1 - self.f0)
        return PAD_L + (frame - self.f0) / span * w

    def frame_of(self, x):
        w = max(1, self.winfo_width() - PAD_L - PAD_R)
        span = max(1e-6, self.f1 - self.f0)
        return self.f0 + (x - PAD_L) / w * span

    def y_of(self, value):
        top = self._curve_top() + 6
        bot = max(top + 10, self.winfo_height() - PAD_B)
        span = max(1e-9, self.v1 - self.v0)
        return bot - (value - self.v0) / span * (bot - top)

    def value_of(self, y):
        top = self._curve_top() + 6
        bot = max(top + 10, self.winfo_height() - PAD_B)
        span = max(1e-9, self.v1 - self.v0)
        return self.v0 + (bot - y) / (bot - top) * span

                                                                           

    def frame_all(self):
        fs, vs = [], []
        for _label, tr, n in self._rows():
            for f, v in tr.keys:
                fs.append(f)
                seq = v if isinstance(v, (tuple, list)) else (v,)
                vs.extend(seq[:n])
        if fs:
            lo, hi = min(fs), max(fs)
            pad = max(1.0, (hi - lo) * 0.05)
            self.f0, self.f1 = lo - pad, hi + pad
        else:
            self.f0, self.f1 = 0.0, 60.0
        if vs:
            lo, hi = min(vs), max(vs)
            if hi - lo < 1e-6:
                lo, hi = lo - 1.0, hi + 1.0
            pad = (hi - lo) * 0.15
            self.v0, self.v1 = lo - pad, hi + pad
        else:
            self.v0, self.v1 = -1.0, 1.0
        self.redraw()

                                                                           

    def redraw(self):
        self.delete("all")
        W = self.winfo_width()
        H = self.winfo_height()
        if W < 40 or H < 40:
            return
        T = self.T
        rows = self._rows()
        self._draw_ruler(W)
        b = self.beats() if self.beats else None
        if b is not None and b.on:
            b.draw(self, T, RULER_H, H, W, PAD_L, PAD_R)
        self._draw_seqs(W, H)
        self._draw_dope(W, rows)
        self._draw_curves(W, H, rows)
        self._draw_playhead(H)

    def _nice_step(self, span, target_px, px):
        raw = span / max(1.0, px / float(target_px))
        for mult in (1, 2, 5, 10, 20, 25, 50, 100, 200, 500, 1000):
            if raw <= mult:
                return float(mult)
        return float(mult)

    def _draw_ruler(self, W):
        T = self.T
        self.create_rectangle(0, 0, W, RULER_H, fill=T["bg_panel"], width=0)
        px = max(1, W - PAD_L - PAD_R)
        step = self._nice_step(self.f1 - self.f0, 60, px)
        f = self.f0 - (self.f0 % step)
        while f <= self.f1:
            x = self.x_of(f)
            if x >= PAD_L - 1:
                self.create_line(x, RULER_H - 6, x, RULER_H,
                                 fill=T["fg_dim"])
                self.create_text(x, 9, text="%g" % f, fill=T["fg_dim"],
                                 font=T["font_small"])
            f += step

    def _draw_seqs(self, W, H):
        seqs, cur = self._seqs()
        if not seqs:
            return
        T, top = self.T, RULER_H + 2
        if cur is not None:
            a, b = sorted((self.x_of(cur.start), self.x_of(cur.end)))
            y = RULER_H + self._strip_h()
            for x0, x1 in ((PAD_L, min(a, W)), (max(b, PAD_L), W)):
                if x1 > x0:
                    self.create_rectangle(x0, y, x1, H, fill=T["bg_panel"], width=0)
        self.create_text(6, top + SB.LANE * 0.5, text="Seq", anchor="w", fill=T["fg_dim"], font=T["font_small"])
        order = sorted(zip(seqs, SB.lanes(seqs)), key=lambda p: p[0] is cur)
        for s, k in order:
            k = min(k, SB.MOST - 1)
            a, b = sorted((self.x_of(s.start), self.x_of(s.end)))
            if b < PAD_L or a > W:
                continue
            a, on, y = max(a, PAD_L), s is cur, top + k * SB.LANE
            tag = "s:%d" % next(i for i, t in enumerate(seqs) if t is s)
            self.create_rectangle(a, y, max(b, a + 3), y + SB.LANE - 2, fill=T["accent"] if on else T["bg_main"],
                                  outline=T["fg_text"] if on else T["wire"], tags=("seq", tag))
            name = ("\u25c0 " if s.reversed else "") + s.name
            if min(b, W) - a > 7 * len(name):
                self.create_text(a + 5, y + SB.LANE * 0.5 - 1, text=name, anchor="w", font=T["font_small"],
                                 fill=T["bg_panel"] if on else T["fg_text"], tags=("seq", tag))

    def _seq_press(self, e):
        seqs, cur = self._seqs()
        got = None
        for item in self.find_overlapping(e.x - 1, e.y - 1, e.x + 1, e.y + 1):
            got = next((int(t[2:]) for t in self.gettags(item) if t.startswith("s:")), got)
        if cur is not None and (got is None or seqs[got] is not cur):
            k = min(SB.lanes(seqs)[next(i for i, t in enumerate(seqs) if t is cur)], SB.MOST - 1)
            y = RULER_H + 2 + k * SB.LANE
            if y <= e.y <= y + SB.LANE and min(abs(e.x - self.x_of(cur.start)), abs(e.x - self.x_of(cur.end))) < 6:
                got = next(i for i, t in enumerate(seqs) if t is cur)
        if got is None:
            self._drag = None
            return
        s = seqs[got]
        if s is not cur:
            self.P.pick_sequence(s)
            self._drag = None
            return
        da, db = abs(e.x - self.x_of(s.start)), abs(e.x - self.x_of(s.end))
        part = "all" if min(da, db) > 7 else ("start" if da <= db else "end")
        self._drag = ("seq", (s, part, self.frame_of(e.x), s.start, s.end))

    def _seq_drag(self, e):
        s, part, at, a, b = self._drag[1]
        f = self.frame_of(e.x)
        if part == "all":
            d = float(round(f - at))
            a, b = a + d, b + d
        elif part == "start":
            a = float(round(f))
        else:
            b = float(round(f))
        if a != b and (a, b) != (s.start, s.end):
            self.P.move_sequence(s, a, b)

    def _draw_dope(self, W, rows):
        T = self.T
        top = RULER_H + self._strip_h()
        act = self.P.active()
        for r, (label, tr, n) in enumerate(rows):
            y = top + 3 + r * DOPE_ROW_H + DOPE_ROW_H * 0.5
            if r == act:
                self.create_rectangle(0, y - DOPE_ROW_H * 0.5 + 1, W,
                                      y + DOPE_ROW_H * 0.5 - 1,
                                      fill=T["bg_main"], width=0)
            self.create_text(6, y, text=label, anchor="w",
                             fill=T["fg_text"] if r == act else T["fg_dim"],
                             font=T["font_small"], tags=("row:%d" % r,))
            for i, (f, _v) in enumerate(tr.keys):
                x = self.x_of(f)
                if x < PAD_L - 6 or x > W:
                    continue
                on = (r, i) in self._sel
                self.create_polygon(*self._key_shape(tr, f, x, y),
                                    fill=T["accent"] if on else T["fg_text"],
                                    outline=T["bg_main"],
                                    tags=("key", "k:%d:%d" % (r, i)))
        self.create_line(0, top + self._dope_h(), W, top + self._dope_h(),
                         fill=T["wire"])

    def _draw_curves(self, W, H, rows):
        T = self.T
        top = self._curve_top() + 6
        bot = max(top + 10, H - PAD_B)
        px = max(1, bot - top)
        step = self._nice_step(self.v1 - self.v0, 44, px)
        v = self.v0 - (self.v0 % step)
        while v <= self.v1:
            y = self.y_of(v)
            if top <= y <= bot:
                self.create_line(PAD_L, y, W - PAD_R, y,
                                 fill=T["grid"] if abs(v) > 1e-9 else T["wire"])
                self.create_text(PAD_L - 5, y, text="%g" % v, anchor="e",
                                 fill=T["fg_dim"], font=T["font_small"])
            v += step
        act = self.P.active()
        for r, (_label, tr, n) in enumerate(rows):
            if r != act:
                continue
            names = comp_names(n)
            dense = None
            if hasattr(tr, "sample_curve"):
                try:
                    dense = tr.sample_curve(self.f0, self.f1)
                except Exception:
                    dense = None
            for c in range(n):
                pts = []
                for f, val in (dense or tr.keys):
                    seq = val if isinstance(val, (tuple, list)) else (val,)
                    if c >= len(seq):
                        continue
                    pts.extend((self.x_of(f), self.y_of(seq[c])))
                if len(pts) >= 4:
                    self.create_line(*pts, fill=COMP_COLOURS[c], width=2,
                                     smooth=False)
                for i, (f, val) in enumerate(tr.keys):
                    seq = val if isinstance(val, (tuple, list)) else (val,)
                    if c >= len(seq):
                        continue
                    x, y = self.x_of(f), self.y_of(seq[c])
                    on = (r, i, c) in self._sel or (r, i) in self._sel
                    rr = KEY_R + (1.5 if on else 0)
                    self.create_rectangle(
                        x - rr, y - rr, x + rr, y + rr,
                        fill=T["accent"] if on else COMP_COLOURS[c],
                        outline=T["bg_main"],
                        tags=("pt", "p:%d:%d:%d" % (r, i, c)))
            lx = W - PAD_R
            for c in range(n):
                self.create_text(lx, top + 8 + c * 13, text=names[c],
                                 anchor="e", fill=COMP_COLOURS[c],
                                 font=T["font_small"])

    def _draw_playhead(self, H):
        f = self.P.frame()
        if f is None:
            return
        x = self.x_of(f)
        self.create_line(x, 0, x, H, fill=self.T["warn"], width=1)
        self.create_polygon(x - 5, 0, x + 5, 0, x, 8,
                            fill=self.T["warn"], outline="")

                                                                           

    def _hit(self, x, y):
        row = None
        for item in self.find_overlapping(x - HIT_R, y - HIT_R,
                                          x + HIT_R, y + HIT_R):
            for t in self.gettags(item):
                if t.startswith("p:"):
                    _p, r, i, c = t.split(":")
                    return ("pt", int(r), int(i), int(c))
                if t.startswith("k:"):
                    _k, r, i = t.split(":")
                    return ("key", int(r), int(i), None)
                if t.startswith("row:"):
                    row = ("row", int(t.split(":")[1]), None, None)
        return row

                                                                           

    def _on_press(self, e):
        self.focus_set()
        if e.y < RULER_H:
            self._drag = ("scrub", None)
            self.P.scrubbed(self.snap_frame(self.frame_of(e.x), e))
            self.redraw()
            return
        if e.y < RULER_H + self._strip_h():
            self._seq_press(e)
            return
        hit = self._hit(e.x, e.y)
        if hit is None:
            if not (e.state & 0x0001):
                self._sel.clear()
            self._drag = ("box", (e.x, e.y))
            self._box = (e.x, e.y, e.x, e.y)
            self.redraw()
            return
        kind, r, i, c = hit
        if kind == "row":
            self.P.set_active(r)
            self._sel.clear()
            self.redraw()
            return
        self.P.set_active(r)
        tag = (r, i, c) if kind == "pt" else (r, i)
        if e.state & 0x0001:
            self._sel.symmetric_difference_update({tag})
        elif tag not in self._sel:
            self._sel = {tag}
        rows = self._rows()
        tr = rows[r][1]
        self.P.select(tr, i)
        self._drag = ("move", (e.x, e.y, kind,
                               [(rr, ii, cc if len(t) > 2 else None)
                                for t in self._sel
                                for (rr, ii, cc) in
                                [(t[0], t[1], t[2] if len(t) > 2 else None)]],
                               self._snapshot()))
        owner = getattr(self.P, "owner", lambda: None)()
        self._modes = dict(owner.key_modes) if owner is not None else None
        self.redraw()

    def _snapshot(self):
        return [[(f, v) for (f, v) in tr.keys] for _l, tr, _n in self._rows()]

    def _on_drag(self, e):
        if not self._drag:
            return
        mode, data = self._drag
        if mode == "scrub":
            self.P.scrubbed(self.snap_frame(self.frame_of(e.x), e))
            self.redraw()
            return
        if mode == "seq":
            self._seq_drag(e)
            return
        if mode == "box":
            x0, y0 = data
            self._box = (x0, y0, e.x, e.y)
            self.redraw()
            self.create_rectangle(*self._box, outline=self.T["accent"],
                                  dash=(2, 2))
            return
        if mode != "move":
            return
        x0, y0, kind, tags, snap = data
        df = self.frame_of(e.x) - self.frame_of(x0)
        dv = self.value_of(e.y) - self.value_of(y0)
        if abs(e.x - x0) < 4:
            df = 0.0
        elif tags and tags[0][0] < len(snap) and tags[0][1] < len(snap[tags[0][0]]):
            f0 = snap[tags[0][0]][tags[0][1]][0]
            df = self.snap_frame(f0 + df, e) - f0
        rows = self._rows()
        moves = []
        for (_l, tr, _n), was in zip(rows, snap):
            tr.keys = list(was)
        for r, i, c in tags:
            if r >= len(rows) or i >= len(snap[r]):
                continue
            tr = rows[r][1]
            f0 = snap[r][i][0]
            v0 = tr.keys[i][1]
            nf = f0 + df
            moves.append((f0, nf))
            if kind == "pt" and c is not None:
                vec = isinstance(v0, (tuple, list))
                seq = list(v0) if vec else [v0]
                if c < len(seq):
                    seq[c] = (v0[c] if vec else v0) + dv
                    if hasattr(self.P, "snap_value"):
                        seq[c] = self.P.snap_value(r, seq[c])
                nv = tuple(seq) if vec else seq[0]
            else:
                nv = v0
            tr.keys[i] = (nf, nv)
        where = {}
        for r, (_l, tr, _n) in enumerate(rows):
            order = sorted(range(len(tr.keys)), key=lambda j: tr.keys[j][0])
            tr.keys = [tr.keys[j] for j in order]
            where.update({(r, j): n for n, j in enumerate(order)})
        self._sel = {(r, where.get((r, i), i)) + ((c,) if c is not None else ()) for r, i, c in tags}
        if self._modes is not None:
            self.P.owner().retime(self._modes, moves)
        self.P.changed()
        self.redraw()

    def _on_release(self, e):
        if self._drag and self._drag[0] == "box" and self._box:
            x0, y0, x1, y1 = self._box
            lo_x, hi_x = min(x0, x1), max(x0, x1)
            lo_y, hi_y = min(y0, y1), max(y0, y1)
            if abs(hi_x - lo_x) > 3 or abs(hi_y - lo_y) > 3:
                for item in self.find_enclosed(lo_x, lo_y, hi_x, hi_y):
                    for t in self.gettags(item):
                        if t.startswith("p:"):
                            _p, r, i, c = t.split(":")
                            self._sel.add((int(r), int(i), int(c)))
                        elif t.startswith("k:"):
                            _k, r, i = t.split(":")
                            self._sel.add((int(r), int(i)))
        self._box = None
        self._drag = None
        self.redraw()

    def _on_double(self, e):
        if e.y < RULER_H + self._strip_h():
            return
        rows = self._rows()
        act = self.P.active()
        if act >= len(rows):
            return
        tr = rows[act][1]
        n = rows[act][2]
        f = self.frame_of(e.x)
        f = self.snap_frame(f, e)
        cur = tr.sample(f) if tr.keys else ((0.0,) * n if n > 1 else 0.0)
        if e.y > self._curve_top():
            v = self.value_of(e.y)
            seq = list(cur) if isinstance(cur, (tuple, list)) else [cur]
            seq = (seq + [0.0] * n)[:n]
                                                                           
            best, bd = 0, None
            for c in range(n):
                d = abs(self.y_of(seq[c]) - e.y)
                if bd is None or d < bd:
                    best, bd = c, d
            seq[best] = v
            cur = tuple(seq) if n > 1 else seq[0]
        tr.set_key(f, cur)
        self.P.changed()
        self.redraw()

    def delete_selected(self):
        rows = self._rows()
        by_row = {}
        for t in self._sel:
            by_row.setdefault(t[0], set()).add(t[1])
        for r, idxs in by_row.items():
            if r >= len(rows):
                continue
            tr = rows[r][1]
            tr.keys = [k for i, k in enumerate(tr.keys) if i not in idxs]
        self._sel.clear()
        self.P.changed()
        self.redraw()

    def _on_pan_start(self, e):
        self._pan = (e.x, e.y, self.f0, self.f1, self.v0, self.v1)

    def _on_pan(self, e):
        p = getattr(self, "_pan", None)
        if not p:
            return
        x0, y0, f0, f1, v0, v1 = p
        w = max(1, self.winfo_width() - PAD_L - PAD_R)
        df = (e.x - x0) / float(w) * (f1 - f0)
        top = self._curve_top() + 6
        bot = max(top + 10, self.winfo_height() - PAD_B)
        dv = (e.y - y0) / float(max(1, bot - top)) * (v1 - v0)
        self.f0, self.f1 = f0 - df, f1 - df
        self.v0, self.v1 = v0 + dv, v1 + dv
        self.redraw()

    def _on_wheel(self, e, direction=None):
        if direction is None:
            direction = 1 if getattr(e, "delta", 0) > 0 else -1
        k = 0.85 if direction > 0 else 1.0 / 0.85
        if e.y < self._curve_top():
            at = self.frame_of(e.x)
            self.f0 = at + (self.f0 - at) * k
            self.f1 = at + (self.f1 - at) * k
        else:
            if e.state & 0x0001:
                at = self.value_of(e.y)
                self.v0 = at + (self.v0 - at) * k
                self.v1 = at + (self.v1 - at) * k
            else:
                at = self.frame_of(e.x)
                self.f0 = at + (self.f0 - at) * k
                self.f1 = at + (self.f1 - at) * k
        self.redraw()
