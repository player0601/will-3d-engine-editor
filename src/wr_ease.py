import math
import tkinter as tk
from tkinter import ttk

MODES = ("flowing", "ease at keys", "linear", "snap", "slow start", "slow stop", "overshoot", "bounce", "spring")
OLD = {"smooth": "flowing", "step": "snap"}
SAME = "same as the rest"
SWAP = {"slow start": "slow stop", "slow stop": "slow start"}


def clean(mode, default="flowing"):
    mode = OLD.get(mode, mode)
    return mode if mode in MODES else default


def blend(mode, t):
    if mode == "ease at keys":
        return t * t * (3.0 - 2.0 * t)
    if mode == "slow start":
        return t * t
    if mode == "slow stop":
        return 1.0 - (1.0 - t) ** 2
    if mode == "overshoot":
        u = t - 1.0
        return 1.0 + 2.70158 * u ** 3 + 1.70158 * u * u
    if mode == "bounce":
        for edge, mid, base in ((1.0 / 2.75, 0.0, 0.0), (2.0 / 2.75, 1.5 / 2.75, 0.75),
                                (2.5 / 2.75, 2.25 / 2.75, 0.9375), (2.0, 2.625 / 2.75, 0.984375)):
            if t < edge:
                return 7.5625 * (t - mid) ** 2 + base
    if mode == "spring":
        if t <= 0.0 or t >= 1.0:
            return t
        return 2.0 ** (-10.0 * t) * math.sin((t * 10.0 - 0.75) * 2.0 * math.pi / 3.0) + 1.0
    return t


def vec(v, n):
    if isinstance(v, (tuple, list)):
        return tuple(float(c) for c in v[:n])
    return (float(v),) * n


def run(keys, frame, n, mode_at):
    if frame <= keys[0][0]:
        return vec(keys[0][1], n)
    if frame >= keys[-1][0]:
        return vec(keys[-1][1], n)
    i = 0
    while i + 1 < len(keys) and keys[i + 1][0] <= frame:
        i += 1
    f0, f1 = keys[i][0], keys[i + 1][0]
    p0, p1 = vec(keys[i][1], n), vec(keys[i + 1][1], n)
    h = f1 - f0
    if h <= 1e-9:
        return p1
    mode = mode_at(f0)
    if mode == "snap":
        return p0
    t = (frame - f0) / h
    if mode != "flowing":
        k = blend(mode, t)
        return tuple(p0[c] + (p1[c] - p0[c]) * k for c in range(n))

    def slope(j):
        a = j - 1 if j > 0 and mode_at(keys[j - 1][0]) == "flowing" else j
        b = j + 1 if j + 1 < len(keys) and mode_at(keys[j][0]) == "flowing" else j
        fa, fb = keys[a][0], keys[b][0]
        if fb - fa <= 1e-9:
            return (0.0,) * n
        pa, pb = vec(keys[a][1], n), vec(keys[b][1], n)
        k = 0.5 if (a == j or b == j) else 1.0
        return tuple((pb[c] - pa[c]) / (fb - fa) * k for c in range(n))

    m0 = tuple(c * h for c in slope(i))
    m1 = tuple(c * h for c in slope(i + 1))
    t2, t3 = t * t, t * t * t
    h00, h10, h01, h11 = 2 * t3 - 3 * t2 + 1, t3 - 2 * t2 + t, -2 * t3 + 3 * t2, t3 - t2
    return tuple(h00 * p0[c] + h10 * m0[c] + h01 * p1[c] + h11 * m1[c] for c in range(n))


def curve(track, sample, f0, f1, n=160):
    if len(track.keys) < 2:
        return None
    a, b = max(f0, track.keys[0][0]), min(f1, track.keys[-1][0])
    if b <= a:
        return None
    fs = {a + (b - a) * i / float(n) for i in range(n + 1)}
    for f, _v in track.keys:
        fs.update(x for x in (f - 1e-3, f) if a <= x <= b)
    out = [(f, sample(f)) for f in sorted(fs)]
    return [p for p in out if p[1] is not None]


class KeyModes(object):

    def mode_at(self, frame):
        return self.key_modes.get(round(frame, 3)) or self.mode

    def rows(self):
        return [r[1] for r in self.tracks()]

    def set_mode_at(self, frames, mode):
        for f in frames:
            if mode in MODES:
                self.key_modes[round(f, 3)] = mode
            else:
                self.key_modes.pop(round(f, 3), None)

    def modes_list(self):
        have = {round(f, 3) for t in self.rows() for f, _v in t.keys}
        return [[f, m] for f, m in sorted(self.key_modes.items()) if f in have]

    def load_modes(self, rows):
        self.key_modes = {round(float(f), 3): clean(m) for f, m in rows or []}

    def retime(self, before, moves):
        have = {round(f, 3) for t in self.rows() for f, _v in t.keys}
        new = {}
        for f, m in before.items():
            for nf in (b for a, b in moves if round(a, 3) == f):
                new[round(nf, 3)] = m
        for f, m in before.items():
            if f in have:
                new.setdefault(f, m)
        self.key_modes = new

    def _map_frames(self, fn):
        before = dict(self.key_modes)
        moves = [(f, fn(f)) for f in {f for t in self.rows() for f, _v in t.keys}]
        for t in self.rows():
            t.keys = sorted([(fn(f), v) for f, v in t.keys], key=lambda k: k[0])
        self.key_modes = {}
        for a, b in moves:
            if round(a, 3) in before:
                self.key_modes[round(b, 3)] = before[round(a, 3)]
        if getattr(self, "cuts", None):
            self.cuts = sorted(fn(c) for c in self.cuts)

    def stretch(self, start, times):
        self._map_frames(lambda f: float(round(start + (f - start) * times)))

    def shift(self, at, by):
        self._map_frames(lambda f: f + by if f >= at - 1e-6 else f)

    def reverse(self, lo, hi):
        ks = sorted({round(f, 3) for t in self.rows() for f, _v in t.keys})
        modes = {f: self.key_modes.get(f) for f in ks}
        cuts = list(getattr(self, "cuts", None) or [])
        self._map_frames(lambda f: lo + hi - f)
        self.key_modes = {}
        for a, b in zip(ks, ks[1:]):
            if modes[a]:
                self.key_modes[round(lo + hi - b, 3)] = SWAP.get(modes[a], modes[a])
        if cuts:
            before = [max([f for f in ks if f < c] or [c]) for c in cuts]
            self.cuts = sorted(lo + hi - f for f in before)

    def hold(self, at, frames):
        at = float(round(at))
        held = [(t, t.sample(at)) for t in self.rows() if t.keys]
        was = self.mode_at(max([round(f, 3) for t in self.rows() for f, _v in t.keys if f <= at + 1e-6] or [at]))
        own = self.key_modes.get(round(at, 3))
        self._map_frames(lambda f: f + frames if f > at + 1e-6 else f)
        for t, v in held:
            t.set_key(at, v)
            t.set_key(at + frames, v)
        self.key_modes[round(at, 3)] = "snap"
        if own or was != self.mode:
            self.key_modes[round(at + frames, 3)] = own or was


def stepped(v, step):
    if step <= 0:
        return v
    n = math.floor(abs(v) / step + 0.5 + 1e-4) * step
    return -n if v < 0 else n


class OptionsRow(ttk.Frame):

    def __init__(self, master, theme, owner, curve_of, refresh, turn=True):
        ttk.Frame.__init__(self, master)
        self.owner, self.curve_of, self.refresh = owner, curve_of, refresh
        ttk.Label(self, text="From this key on").pack(side="left")
        self.mode_v = tk.StringVar(value=SAME)
        cb = ttk.Combobox(self, textvariable=self.mode_v, values=(SAME,) + MODES, state="readonly", width=14)
        cb.pack(side="left", padx=(4, 10))
        cb.bind("<<ComboboxSelected>>", lambda _e: self.set_mode())
        ttk.Label(self, text="Snap: frames").pack(side="left")
        self.frames_v = self._box(("off", "1", "2", "5", "10", "15", "30"), "1")
        ttk.Label(self, text="move").pack(side="left")
        self.move_v = self._box(("off", "0.1", "0.25", "0.5", "1", "2", "5"), "off")
        self.turn_v = None
        if turn:
            ttk.Label(self, text="turn").pack(side="left")
            self.turn_v = self._box(("off", "1", "5", "15", "30", "45", "90"), "off")

    def _box(self, values, start):
        v = tk.StringVar(value=start)
        cb = ttk.Combobox(self, textvariable=v, values=values, width=4)
        cb.pack(side="left", padx=(4, 10))
        v.trace_add("write", lambda *_a: self.apply())
        return v

    @staticmethod
    def _num(v):
        try:
            return max(0.0, float(v.get().replace(",", ".")))
        except (AttributeError, ValueError, tk.TclError):
            return 0.0

    def apply(self):
        c = self.curve_of()
        if c is not None:
            c.snap = self._num(self.frames_v)

    def move(self):
        return self._num(self.move_v)

    def turn(self):
        return self._num(self.turn_v)

    def value(self, kind, v):
        step = {"move": self.move(), "turn": self.turn()}.get(kind, 0.0)
        return stepped(v, step)

    def frames(self):
        o, c = self.owner(), self.curve_of()
        if o is None:
            return []
        rows = o.tracks()
        got = {rows[t[0]][1].keys[t[1]][0] for t in (c._sel if c is not None else ())
               if t[0] < len(rows) and t[1] < len(rows[t[0]][1].keys)}
        if got:
            return sorted(got)
        at = [f for f in o.key_frames() if f <= c.P.frame() + 1e-3] if c is not None else []
        return at[-1:]

    def set_mode(self):
        o = self.owner()
        if o is not None:
            o.set_mode_at(self.frames(), self.mode_v.get())
            self.refresh()

    def sync(self):
        o, fs = self.owner(), self.frames()
        got = {o.key_modes.get(round(f, 3)) or SAME for f in fs} if o is not None else set()
        want = got.pop() if len(got) == 1 else SAME
        if self.mode_v.get() != want:
            self.mode_v.set(want)