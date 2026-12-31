import math
import os
import re
import threading
import time
import tkinter as tk
import wave
from tkinter import ttk, messagebox, filedialog

import wr_music
import wr_sound as SND
from wr_sheets import tpl_sheets

SNAPS = ("off", "bar", "beat", "1/2 beat", "1/4 beat")
LOW, HIGH = 70.0, 180.0


def find_bpm(a, rate):
    import numpy as np
    want = 11025
    a = SND.resample(a, rate, want)
    hop, size = 64, 512
    n = (len(a) - size) // hop
    if n < 600:
        raise ValueError("The song is too short to measure.")
    win = np.hanning(size).astype(np.float32)
    env = np.zeros(n, np.float32)
    last = None
    for s in range(0, n, 2048):
        e = min(n, s + 2048)
        idx = np.arange(size)[None, :] + (np.arange(s, e) * hop)[:, None]
        mag = np.log1p(30.0 * np.abs(np.fft.rfft(a[idx] * win, axis=1))).astype(np.float32)
        prev = np.vstack([mag[:1] if last is None else last, mag[:-1]])
        env[s:e] = np.maximum(mag - prev, 0.0).sum(1)
        last = mag[-1:]
    wide = np.ones(173, np.float32) / 173.0
    env = np.maximum(env - np.convolve(env, wide, "same"), 0.0)
    fps = want / float(hop)
    pad = 1 << max(19, int(math.ceil(math.log(n, 2))) + 3)
    spec = np.fft.rfft(env, pad)
    res = fps / pad
    bpms = np.arange(LOW, HIGH, 0.01)

    def at(freq):
        return spec[np.clip(np.round(freq / res).astype(np.int64), 0, len(spec) - 1)]
    f = bpms / 60.0
    score = np.abs(at(f)) + 0.8 * np.abs(at(2 * f)) + 0.6 * np.abs(at(4 * f)) + 0.3 * np.abs(at(3 * f))
    score = score * np.exp(-0.5 * (np.log2(bpms / 120.0) / 0.9) ** 2)
    i = int(np.argmax(score))
    bpm = float(bpms[i])
    near = int(round((round(bpm) - LOW) / 0.01))
    if abs(round(bpm) - bpm) <= 0.12 and 0 <= near < len(score) and score[near] > 0.9 * score[i]:
        bpm = float(round(bpm))
    far = np.abs(bpms - bpm) > 4.0
    sure = float(score[i] / max(float(score[far].max()), 1e-6))
    phase = np.arange(0.0, 1.0, 1.0 / 400.0)
    total = np.zeros(len(phase), np.float64)
    for k in range(1, 9):
        c = spec[min(len(spec) - 1, int(round(k * bpm / 60.0 / res)))]
        total += np.real(c * np.exp(2j * np.pi * k * phase))
    first = float(phase[int(np.argmax(total))]) * 60.0 / bpm + size * 0.5 / want + 0.008
    return bpm, first % (60.0 / bpm), sure


class Beat(object):

    def __init__(self):
        self.hidden = False
        self._on = False
        self.bpm = 120.0
        self.first = 0.0
        self.song_at = 0.0
        self.per_bar = 4
        self.snap = "beat"
        self.song = ""
        self.frame0 = 0.0
        self.fps = 30.0

    @property
    def on(self):
        return self._on and not self.hidden

    @on.setter
    def on(self, v):
        self._on = bool(v)

    def to_dict(self):
        return dict(on=self._on, bpm=self.bpm, first=self.first, song_at=self.song_at, per_bar=self.per_bar,
                    snap=self.snap, song=self.song)

    def load(self, d):
        d = d if isinstance(d, dict) else {}
        self.on = d.get("on", self._on)
        self.bpm = min(400.0, max(20.0, float(d.get("bpm", self.bpm))))
        self.first = float(d.get("first", self.first))
        self.song_at = float(d.get("song_at", self.song_at))
        self.per_bar = max(1, int(d.get("per_bar", self.per_bar)))
        self.snap = d.get("snap") if d.get("snap") in SNAPS else self.snap
        self.song = str(d.get("song", self.song) or "")

    def song_time(self, frame):
        return self.song_at + (frame - self.frame0) / self.fps

    def frame_at(self, seconds):
        return self.frame0 + (seconds - self.song_at) * self.fps

    def beat_at(self, frame):
        return (self.song_time(frame) - self.first) * self.bpm / 60.0

    def frame_of(self, beat):
        return self.frame_at(self.first + beat * 60.0 / self.bpm)

    def step(self):
        return {"bar": float(self.per_bar), "beat": 1.0, "1/2 beat": 0.5, "1/4 beat": 0.25}.get(self.snap, 0.0)

    def snapping(self):
        return self.on and self.step() > 0

    def nearest(self, frame):
        s = self.step() or 1.0
        return float(round(self.frame_of(round(self.beat_at(frame) / s) * s)))

    def next(self, frame, way=1):
        s = self.step() or 1.0
        b = self.beat_at(frame) / s
        k = math.floor(b + 1e-6) + 1 if way > 0 else math.ceil(b - 1e-6) - 1
        got = float(round(self.frame_of(k * s)))
        if (got - frame) * way <= 0.5:
            got = float(round(self.frame_of((k + way) * s)))
        return got

    def name(self, frame):
        b = int(math.floor(self.beat_at(frame) + self.bpm / 60.0 / self.fps + 1e-6))
        if b < 0:
            return "before the first beat"
        return "bar %d, beat %d" % (b // self.per_bar + 1, b % self.per_bar + 1)

    def draw(self, cv, T, top, height, width, pad_l, pad_r):
        px = abs(cv.x_of(self.frame_of(1)) - cv.x_of(self.frame_of(0)))
        every = 1 if px >= 7 else self.per_bar
        while px * every < 7:
            every *= 2
        a = int(math.floor(self.beat_at(cv.f0) / every)) * every
        b = int(math.ceil(self.beat_at(cv.f1)))
        said = -100.0
        for k in range(a, b + 1, every):
            x = cv.x_of(self.frame_of(k))
            if x < pad_l - 1 or x > width - pad_r + 1:
                continue
            bar = k % self.per_bar == 0
            cv.create_line(x, top, x, height, fill=T["accent"] if bar else T["wire"], dash=() if bar else (2, 4))
            if bar and x - said > 34:
                said = x
                cv.create_text(x + 3, height - 9, text="%d" % (k // self.per_bar + 1), anchor="w",
                               fill=T["accent"], font=T["font_small"])


class SongPlayer(object):

    def __init__(self, app):
        self.app = app
        self.path = None
        self.start = 0.0
        self.running = False
        self.clicks = None

    def mixer(self):
        b = self.app.snd_bank()
        return b.mixer if b.ready() else None

    def play(self, path, at):
        self.stop()
        m = self.mixer()
        if m is None or not path or not os.path.isfile(path):
            return False
        pv = getattr(self.app, "_music_preview", None)
        if pv is not None:
            pv.stop()
        try:
            if self.path != path:
                m.music.load(path)
                self.path = path
            m.music.set_volume(0.8)
            m.music.play(start=max(0.0, at))
        except Exception:
            self.path = None
            return False
        self.start = max(0.0, at)
        self.running = True
        return True

    def time(self):
        if not self.running:
            return None
        ms = self.mixer().music.get_pos()
        if ms < 0:
            self.running = False
            return None
        return self.start + ms / 1000.0

    def stop(self):
        if self.running:
            self.running = False
            m = self.mixer()
            if m is not None:
                m.music.stop()

    def forget(self):
        self.stop()
        m = self.mixer() if self.path else None
        self.path = None
        if m is not None and hasattr(m.music, "unload"):
            m.music.unload()

    def click(self, strong):
        m = self.mixer()
        if m is None:
            return
        if self.clicks is None:
            import numpy as np
            rate, _fmt, ch = m.get_init()
            t = np.arange(int(rate * 0.045)) / float(rate)
            self.clicks = []
            for hz in (1000.0, 1600.0):
                w = (np.sin(2 * np.pi * hz * t) * np.exp(-t * 90.0) * 15000).astype("<i2")
                self.clicks.append(m.Sound(buffer=np.repeat(w, ch).tobytes()))
        self.clicks[1 if strong else 0].play()


class BeatRow(ttk.Frame):

    def __init__(self, master, win, theme):
        ttk.Frame.__init__(self, master)
        self.w, self.app, self.T = win, win.app, theme
        self.beat = Beat()
        self.player = SongPlayer(win.app)
        self.taps = []
        self._busy = False
        self._job = None
        self._said = None
        self._tried = False
        self.tracks = {}
        r1, r2 = ttk.Frame(self), ttk.Frame(self)
        r1.pack(fill="x", pady=(0, 2))
        r2.pack(fill="x", pady=(0, 2))

        self.on_v = tk.BooleanVar()
        ttk.Checkbutton(r1, text="Beats", variable=self.on_v, command=self.pull).pack(side="left", padx=(0, 6))
        self.bpm_v = self._entry(r1, "BPM", 7)
        for txt, cmd in (("Tap", self.tap), ("÷2", lambda: self.times(0.5)), ("x2", lambda: self.times(2.0))):
            ttk.Button(r1, text=txt, width=4, command=cmd, takefocus=0).pack(side="left", padx=(0, 2))
        self.find_b = ttk.Button(r1, text="Find it from the song", command=self.find)
        self.find_b.pack(side="left", padx=(2, 10))
        self.first_v = self._entry(r1, "First beat at (s)", 7)
        self.bar_v = self._entry(r1, "Beats in a bar", 3)
        ttk.Label(r1, text="Snap to").pack(side="left")
        self.snap_v = tk.StringVar()
        cb = ttk.Combobox(r1, textvariable=self.snap_v, values=SNAPS, state="readonly", width=8)
        cb.pack(side="left", padx=(4, 0))
        cb.bind("<<ComboboxSelected>>", lambda _e: self.pull())

        ttk.Label(r2, text="Song").pack(side="left")
        self.song_v = tk.StringVar()
        self.song_cb = ttk.Combobox(r2, textvariable=self.song_v, state="readonly", width=20)
        self.song_cb.pack(side="left", padx=(4, 2))
        self.song_cb.bind("<<ComboboxSelected>>", lambda _e: self.pick_song())
        ttk.Button(r2, text="File…", width=5, command=self.browse).pack(side="left", padx=(0, 8))
        self.at_v = self._entry(r2, "from (s)", 6, r2)
        self.play_v = tk.BooleanVar(value=True)
        self.click_v = tk.BooleanVar(value=False)
        ttk.Checkbutton(r2, text="Hear it", variable=self.play_v, command=self.again).pack(side="left")
        ttk.Checkbutton(r2, text="Click", variable=self.click_v).pack(side="left", padx=(4, 6))
        for txt, cmd in (("◀ beat", lambda: self.move(-1)), ("beat ▶", lambda: self.move(1)),
                         ("Bar starts here", self.bar_here), ("Keys to beats", self.keys_to_beats)):
            ttk.Button(r2, text=txt, command=cmd).pack(side="left", padx=(0, 3))
        r3 = ttk.Frame(self)
        r3.pack(fill="x")
        ttk.Button(r3, text="Put the song in the cutscene", command=self.put_song).pack(side="left", padx=(0, 8))
        self.info = ttk.Label(r3, text="", foreground=theme["fg_dim"], font=theme["font_small"])
        self.info.pack(side="left")
        self.fill_tracks()
        self.beat.load(getattr(win.rig, "music", None))
        if not self.beat.song:
            kv = wr_music.level_music(self.app.doc.music or "")
            cur = kv.get("cur") or ""
            self.beat.song = kv.get(cur.lower()) or cur or kv.get("soft") or ""
        self.push()

    def _entry(self, parent, text, width, _r=None):
        ttk.Label(parent, text=text).pack(side="left")
        v = tk.StringVar()
        e = tk.Entry(parent, textvariable=v, width=width, bg=self.T["bg_field"], fg=self.T["fg_text"],
                     insertbackground=self.T["fg_text"])
        e.pack(side="left", padx=(4, 8))
        for seq in ("<Return>", "<KP_Enter>", "<FocusOut>"):
            e.bind(seq, lambda _e: self.pull())
        return v

    def fill_tracks(self):
        self.tracks = {}
        try:
            for nm, p in wr_music.scan_tracks(getattr(self.app, "game_root", None),
                                              list(getattr(self.app, "_music_folders", ()) or ())):
                self.tracks[nm] = p
        except OSError:
            pass
        self.song_cb.config(values=sorted(self.tracks, key=str.lower))

    def path(self):
        s = self.beat.song
        if os.path.isfile(s):
            return s
        low = os.path.splitext(s)[0].lower()
        return next((p for n, p in self.tracks.items() if n.lower() == low), None)

    def push(self):
        b = self.beat
        self._busy = True
        self.on_v.set(b.on)
        self.bpm_v.set("%g" % round(b.bpm, 3))
        self.first_v.set("%g" % round(b.first, 3))
        self.at_v.set("%g" % round(b.song_at, 3))
        self.bar_v.set("%d" % b.per_bar)
        self.snap_v.set(b.snap)
        p = self.path()
        self.song_v.set(os.path.splitext(os.path.basename(p))[0] if p else b.song)
        self._busy = False
        self.show()

    def pull(self):
        if self._busy:
            return
        b = self.beat
        old = b.to_dict()

        def num(v, default, lo=-1e9, hi=1e9):
            try:
                return min(hi, max(lo, float(v.get().replace(",", "."))))
            except ValueError:
                return default
        b.bpm = num(self.bpm_v, b.bpm, 20.0, 400.0)
        b.first = num(self.first_v, b.first)
        b.song_at = num(self.at_v, b.song_at)
        b.per_bar = int(num(self.bar_v, b.per_bar, 1, 32))
        b.snap = self.snap_v.get()
        b.on = bool(self.on_v.get())
        if b.to_dict() != old:
            if (b.bpm, b.first) != (old["bpm"], old["first"]):
                b.on = True
            self.edited()
        else:
            self.push()

    def edited(self):
        self.push()
        self.w.changed()
        if self.w.playing:
            self.again()

    def sync(self):
        shots = self.w.shots_list()
        i = (self.w.shots.curselection() or [0])[0]
        pick = shots[i - 1] if 0 < i <= len(shots) else None
        if pick is None and shots:
            pick = next((s for s in shots if s[1] <= self.w.frame <= s[2]), shots[0])
        a, c, ms = pick[1:4] if pick else (0.0, 0.0, 0.0)
        self.beat.frame0 = float(a)
        self.beat.fps = (c - a) / (ms / 1000.0) if ms > 0 and c > a else 30.0
        self.shot = pick

    def show(self):
        self.sync()
        b = self.beat
        if not b.on:
            self.info.config(text="Beats off. Type a BPM, tap it, or find it from the song: "
                                  "the timeline then shows bars and beats, and keys land on them.")
            return
        text = "%s     1 beat = %.2f frames at %.4g fps" % (b.name(self.w.frame), 60.0 / b.bpm * b.fps, b.fps)
        if self.shot:
            n = (self.shot[2] - self.shot[1]) / b.fps
            text += "     %s lasts %.2f bars (%.1f s)" % (self.shot[0], n * b.bpm / 60.0 / b.per_bar, n)
        self.info.config(text=text)

    def say(self, text):
        self.w.status.config(text=text)

    def times(self, k):
        self.pull()
        self.beat.bpm = min(400.0, max(20.0, self.beat.bpm * k))
        self.beat.on = True
        self.edited()

    def tap(self, now=None):
        now = time.perf_counter() if now is None else now
        song = self.player.time()
        if self.taps and now - self.taps[-1][0] > 2.5:
            self.taps = []
        self.taps = (self.taps + [(now, song)])[-32:]
        n = len(self.taps)
        if n < 4:
            self.say("Keep tapping with the music… %d" % n)
            return
        xs = [t[0] for t in self.taps]
        mi, mx = (n - 1) / 2.0, sum(xs) / n
        period = sum((i - mi) * (x - mx) for i, x in enumerate(xs)) / sum((i - mi) ** 2 for i in range(n))
        if period <= 0.1:
            return
        b = self.beat
        b.bpm = min(400.0, max(20.0, round(60.0 / period, 1)))
        if all(t[1] is not None for t in self.taps):
            zero = mx - mi * period - (xs[-1] - self.taps[-1][1])
            b.first = zero % (60.0 / b.bpm)
        b.on = True
        self.push()
        self.w.changed()
        self.say("%g BPM from %d taps." % (b.bpm, n))

    def pick_song(self):
        self.beat.song = self.song_v.get()
        self.edited()

    def browse(self):
        p = filedialog.askopenfilename(title="Song", filetypes=SND.AUDIO_TYPES, parent=self.w.win)
        if p:
            self.beat.song = p
            self.edited()

    def find(self):
        p = self.path()
        if p is None:
            messagebox.showinfo("Beats", "Pick a song first.", parent=self.w.win)
            return
        if self._job:
            return
        job = self._job = {"path": p}

        def work():
            try:
                a, rate = SND.decode_any(p)
                job["got"] = find_bpm(a, rate)
            except Exception as ex:
                job["error"] = str(ex)
        threading.Thread(target=work, daemon=True).start()
        self.find_b.state(["disabled"])
        self.say("Listening to %s…" % os.path.basename(p))
        self._wait()

    def _wait(self):
        if not self.winfo_exists():
            return
        job = self._job
        if "got" not in job and "error" not in job:
            self.after(120, self._wait)
            return
        self._job = None
        self.find_b.state(["!disabled"])
        if "error" in job:
            self.say("Could not measure the song: %s" % job["error"])
            return
        bpm, first, sure = job["got"]
        b = self.beat
        b.bpm, b.first, b.on = round(bpm, 2), round(first, 3), True
        self.edited()
        self.say("%g BPM%s. Turn on Click and press play to check; ÷2 / x2 if it is half or double."
                 % (b.bpm, "" if sure > 1.25 else " (not sure, the beat is weak)"))

    def move(self, way):
        self.pull()
        self.w.goto(self.beat.next(self.w.frame, way))

    def bar_here(self):
        self.pull()
        b = self.beat
        b.first += round(b.beat_at(self.w.frame)) * 60.0 / b.bpm
        bar = b.per_bar * 60.0 / b.bpm
        b.first -= math.floor((b.first - b.song_at + 0.5 / b.fps) / bar) * bar
        b.on = True
        self.edited()

    def keys_to_beats(self):
        self.pull()
        self.sync()
        b, rig, cv = self.beat, self.w.rig, self.w.curve
        only = set(round(f, 3) for f in self.w.opts.frames()) if cv._sel else None
        keys = [f for f in rig.key_frames() if (only is None or f in only)
                and (self.shot is None or self.shot[1] <= f <= self.shot[2])]
        taken = set(rig.key_frames()) - set(keys)
        to, stuck = {}, 0
        for f in keys:
            g = b.nearest(f)
            if self.shot is not None:
                g = min(max(g, math.ceil(self.shot[1])), math.floor(self.shot[2]))
            if g in taken:
                stuck += 1
                g = f
            taken.add(g)
            to[f] = float(g)
        order = [to.get(f, f) for f in rig.key_frames()]
        if order != sorted(order) or len(set(order)) != len(order):
            self.say("The keys are closer together than the beats. Snap to a smaller step first.")
            return 0
        n = sum(1 for f, g in to.items() if abs(f - g) > 1e-3)
        if n:
            rig._map_frames(lambda f: to.get(round(f, 3), f))
            cv._sel.clear()
            self.w.changed()
        self.say("Moved %d key(s) to the nearest %s%s." % (
            n, b.snap if b.step() else "beat", "; %d had no free beat" % stuck if stuck else ""))
        return n

    def again(self):
        self.player.stop()
        self._said = None
        self._tried = False
        if self.w.playing and self.play_v.get() and self.beat.on:
            self.sync()
            at = self.beat.song_time(self.w.frame)
            p = self.path()
            if p and at >= 0:
                self._tried = True
                self.player.play(p, at)

    def tick(self):
        b = self.beat
        if not b.on:
            return None
        t = self.player.time()
        if t is None and self.play_v.get() and b.song_time(self.w.frame) >= 0 and not self._tried:
            self.again()
            t = self.player.time()
        f = None if t is None else b.frame_at(t)
        if self.click_v.get():
            at = b.beat_at(self.w.frame if f is None else f)
            k = int(math.floor(at)) + 1
            wait = (k - at) * 60.0 / b.bpm
            if wait <= 0.06 and self._said != k:
                self._said = k
                self.after(max(0, int(wait * 1000)), lambda: self.w.playing and self.player.click(k % b.per_bar == 0))
        return f

    def close(self):
        self.player.forget()

    def put_song(self):
        self.pull()
        self.sync()
        p = self.path()
        if p is None:
            messagebox.showinfo("Beats", "Pick a song first.", parent=self.w.win)
            return None
        if self.shot is None or self.shot in getattr(self.w, "_new_shots", []):
            messagebox.showinfo("Beats", "Make the cutscene and press Apply to level first.", parent=self.w.win)
            return None
        folder = self.app.pj_folder("sounds") or (
            (self.app.game_dirs or {}).get("sounds") if getattr(self.app, "game_dirs", None) else None)
        if not folder or not os.path.isdir(folder):
            messagebox.showinfo("Beats", "Set the game folder first (Game > Set game folder).", parent=self.w.win)
            return None
        nm, a, c, _ms = self.shot
        secs = (c - a) / self.beat.fps
        wav = SND.clean_name("cine_%s_%s" % (
            os.path.splitext(os.path.basename(getattr(self.app.doc, "source_path", "") or "level"))[0], nm))[:60]
        if not messagebox.askokcancel(
                "Beats", "This saves %.1f seconds of the song as %s.wav in the game's sounds folder and makes %s "
                         "start it on its first frame, so the game plays it in time.\n\n"
                         "The level's own music keeps playing under it." % (secs, wav, nm), parent=self.w.win):
            return None
        self.w.win.config(cursor="watch")
        self.w.win.update_idletasks()
        try:
            cut_song(p, os.path.join(folder, wav + ".wav"), self.beat.song_at, secs)
        except Exception as ex:
            messagebox.showerror("Beats", "Could not write the song:\n%s" % ex, parent=self.w.win)
            return None
        finally:
            self.w.win.config(cursor="")
        doc = self.app.doc
        text = (getattr(doc, "tpl_script_edits", None) or {}).get(nm)
        if text is None:
            text = tpl_sheets(doc).get(nm, "") or "[CINEMA]\r\nnmbLocks = 1\r\n"
        self.app.push_undo("song in the cutscene")
        doc.tpl_script_edits = dict(getattr(doc, "tpl_script_edits", None) or {})
        doc.tpl_script_edits[nm] = with_song(text, int(a), wav)
        doc.dirty = True
        self.app.snd_bank().rescan(folder)
        self.app._cins_key = None
        self.say("%s starts %s.wav on frame %d. Save the level." % (nm, wav, int(a)))
        self.app.log("Cutscene %s plays %s.wav (%.1f s of %s) from its first frame. Save the level to keep it."
                     % (nm, wav, secs, os.path.basename(p)))
        return wav


def cut_song(src, dst, start, seconds, fade=0.6):
    import numpy as np
    a, rate = SND.decode_any(src)
    n = max(1, int(round(seconds * rate)))
    out = np.zeros(n, np.float32)
    s = int(round(start * rate))
    piece = a[max(0, s):max(0, s + n)]
    put = max(0, -s)
    piece = piece[:max(0, n - put)]
    out[put:put + len(piece)] = piece
    if not len(piece) or float(np.abs(out).max()) < 1e-5:
        raise ValueError("The song is silent there. Check 'from (s)'.")
    k = min(n, int(fade * rate))
    out[n - k:] *= np.linspace(1.0, 0.0, k, dtype=np.float32)
    out = SND.resample(out, rate, 44100)
    with wave.open(dst, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(44100)
        w.writeframes((np.clip(out, -1.0, 1.0) * 32767.0).astype("<i2").tobytes())


def with_song(text, frame, wav):
    want = "[FRAME_%d]" % frame
    lines, skip = [], False
    for line in text.replace("\r\n", "\n").rstrip("\n").split("\n"):
        low = line.strip().lower().replace(" ", "")
        if re.match(r"sound_(\d+_)?name=cine_", low):
            skip = True
            continue
        if skip and re.match(r"sound_(\d+_)?isdisable3d=", low):
            skip = False
            continue
        skip = False
        lines.append(line)
    at = next((i for i, l in enumerate(lines) if l.strip().upper() == want), None)
    if at is None:
        lines += ["", want]
        at = len(lines) - 1
    used = set()
    for l in lines[at + 1:]:
        if l.strip().startswith("["):
            break
        m = re.match(r"\s*sound_(?:(\d+)_)?[A-Za-z]", l)
        if m:
            used.add(int(m.group(1) or 0))
    n = next(k for k in range(100) if k not in used)
    key = "sound_" if n == 0 else "sound_%d_" % n
    lines[at + 1:at + 1] = [key + "name = " + wav, key + "isDisable3D = Yes"]
    return "\r\n".join(lines) + "\r\n"
