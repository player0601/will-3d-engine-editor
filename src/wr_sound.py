from wr_sheets import tpl_sheets
import math
import os
import random
import re
import shutil
import subprocess
import tempfile
import time
import wave
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import wr_lgedit_core as core
import wr_music
import wr_project as PJ

AUDIO_TYPES = [("Sounds and music", "*.wav *.mp3 *.ogg *.flac *.m4a *.aac *.wma *.aiff *.aif *.mp4"),
               ("All files", "*.*")]
FADE_FROM_DB = -30.0
NO_WINDOW = 0x08000000


CONVERT_PS = r"""param([string]$src,[string]$dst,[string]$kind)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
[void][Windows.Media.Transcoding.MediaTranscoder,Windows.Media,ContentType=WindowsRuntime]
[void][Windows.Media.MediaProperties.MediaEncodingProfile,Windows.Media,ContentType=WindowsRuntime]
$m=[System.WindowsRuntimeSystemExtensions].GetMethods()
$op=$m|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'}|select -First 1
$ap=$m|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncActionWithProgress`1'}|select -First 1
function Wait-Op($o,$t){$k=$op.MakeGenericMethod($t).Invoke($null,@($o));[void]$k.Wait(-1);$k.Result}
$f=Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($src)) ([Windows.Storage.StorageFile])
$dir=Wait-Op ([Windows.Storage.StorageFolder]::GetFolderFromPathAsync([IO.Path]::GetDirectoryName($dst))) ([Windows.Storage.StorageFolder])
$o=Wait-Op ($dir.CreateFileAsync([IO.Path]::GetFileName($dst),[Windows.Storage.CreationCollisionOption]::ReplaceExisting)) ([Windows.Storage.StorageFile])
$q=[Windows.Media.MediaProperties.AudioEncodingQuality]
if($kind -eq 'mp3'){$p=[Windows.Media.MediaProperties.MediaEncodingProfile]::CreateMp3($q::Medium);$p.Audio.Bitrate=128000;$p.Audio.SampleRate=44100;$p.Audio.ChannelCount=2}
else{$p=[Windows.Media.MediaProperties.MediaEncodingProfile]::CreateWav($q::High);$p.Audio=[Windows.Media.MediaProperties.AudioEncodingProperties]::CreatePcm(44100,1,16)}
$t=New-Object Windows.Media.Transcoding.MediaTranscoder
$r=Wait-Op ($t.PrepareFileTranscodeAsync($f,$o,$p)) ([Windows.Media.Transcoding.PrepareTranscodeResult])
if(-not $r.CanTranscode){throw "Windows cannot read this file ($($r.FailureReason))"}
$k=$ap.MakeGenericMethod([double]).Invoke($null,@($r.TranscodeAsync()));[void]$k.Wait(-1)
'CONVERTED'
"""


def sections(text):
    out = []
    cur = None
    for raw in (text or "").splitlines():
        line = raw.strip()
        if line.startswith("[") and "]" in line:
            cur = (line[1:line.index("]")].strip().upper(), {})
            out.append(cur)
        elif cur is not None and "=" in line:
            k, v = line.split("=", 1)
            cur[1][k.strip().lower()] = v.strip().strip('"').strip()
    return out


def _num(kv, key, default=0.0):
    m = re.match(r"\s*([-+]?[0-9]*\.?[0-9]+)", kv.get(key, "") or "")
    return float(m.group(1)) if m else default


def _yes(kv, key, default=False):
    v = (kv.get(key) or "").strip().lower()
    if not v:
        return default
    return v in ("yes", "true", "on") or _num(kv, key) != 0


def _index(name, base):
    m = re.match(r"^" + base + r"_?(\d+)?$", name)
    return None if not m else int(m.group(1) or 0)


def parse_sounds(script):
    chans, sounds = {}, []
    for name, kv in sections(script):
        i = _index(name, "SOUND_CHN")
        if i is not None:
            chans[i] = dict(min=_num(kv, "mindist", 1.0), max=_num(kv, "maxdist", 1e9),
                            next=_yes(kv, "israndnext"), randpos=_yes(kv, "israndpos"),
                            flat=_yes(kv, "isdisable3d"))
            continue
        i = _index(name, "SOUND")
        if i is not None and kv.get("name"):
            sounds.append(dict(name=kv["name"], vol=_num(kv, "volume"), delay=_num(kv, "delay"),
                               loop=_yes(kv, "isinfloop"), chan=int(_num(kv, "channelnmb")),
                               start=_yes(kv, "isstartplay"), rnddelay=_yes(kv, "isranddelay"),
                               flat=_yes(kv, "isdisable3d"), min=_num(kv, "mindist", 0.0),
                               max=_num(kv, "maxdist", 0.0)))
    fade = 2.0
    for name, kv in sections(script):
        if name == "DOM_SND":
            fade = _num(kv, "fadetime", 2.0)
    return dict(chans=chans, sounds=sounds, fade=max(0.0, fade))


def channel_of(spec, snd):
    c = dict(min=1.0, max=1e9, next=False, randpos=False, flat=False)
    c.update(spec["chans"].get(snd["chan"]) or {})
    if snd["min"] > 0:
        c["min"] = snd["min"]
    if snd["max"] > 0:
        c["max"] = snd["max"]
    c["flat"] = c["flat"] or snd["flat"]
    return c


def set_key(script, section, key, value):
    lines = (script or "").splitlines()
    head = re.compile(r"^\s*\[\s*" + re.escape(section) + r"\s*\]", re.I)
    start = next((i for i, s in enumerate(lines) if head.match(s)), None)
    text = "%s = %s" % (key, value)
    if start is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines += ["[%s]" % section, text]
        return "\n".join(lines) + "\n"
    end = next((i for i in range(start + 1, len(lines)) if lines[i].lstrip().startswith("[")), len(lines))
    for i in range(start + 1, end):
        if lines[i].split("=")[0].strip().lower() == key.lower() and "=" in lines[i]:
            lines[i] = text
            return "\n".join(lines) + "\n"
    lines.insert(start + 1, text)
    return "\n".join(lines) + "\n"


def with_sound(script, name, loop=None, domain=False):
    s = script or ""
    if not any(_index(n, "SOUND_CHN") is not None for n, _k in sections(s)):
        s = set_key(s, "SOUND_CHN", "maxDist", "55" if domain else "30")
        s = set_key(s, "SOUND_CHN", "minDist", "15" if domain else "8")
        if domain:
            s = set_key(s, "SOUND_CHN", "isDisable3D", "Yes")
    sec = next((n for n, k in sections(s) if _index(n, "SOUND") is not None), "SOUND")
    s = set_key(s, sec, "name", '"%s"' % name)
    if loop is not None:
        s = set_key(s, sec, "isInfLoop", "Yes" if loop else "No")
    if not domain:
        s = set_key(s, sec, "isStartPlay", "Yes")
    return s


def db_gain(db):
    return 0.0 if db <= -100 else min(1.0, 10.0 ** (db / 20.0))


def distance_gain(d, dmin, dmax):
    if d > dmax:
        return 0.0
    dmin = max(dmin, 0.01)
    return 1.0 if d <= dmin else dmin / d


def clean_name(name):
    n = re.sub(r"[^A-Za-z0-9_]+", "_", os.path.splitext(os.path.basename(str(name or "")))[0]).strip("_")
    return n[:48]


def run_convert(src, dst, kind):
    src, dst = os.path.abspath(src), os.path.abspath(dst)
    ff = shutil.which("ffmpeg")
    if ff:
        args = (["-b:a", "128k", "-ar", "44100", "-ac", "2", "-write_xing", "0", "-id3v2_version", "0"]
                if kind == "mp3" else ["-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le"])
        r = subprocess.run([ff, "-y", "-loglevel", "error", "-i", src, "-vn", "-map_metadata", "-1"] + args
                           + [dst], capture_output=True, text=True, creationflags=NO_WINDOW)
        if r.returncode == 0 and os.path.isfile(dst) and os.path.getsize(dst) > 200:
            return
    fd, ps = tempfile.mkstemp(suffix=".ps1")
    try:
        with os.fdopen(fd, "w") as fh:
            fh.write(CONVERT_PS)
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps, src, dst, kind],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
    finally:
        try:
            os.remove(ps)
        except OSError:
            pass
    if "CONVERTED" not in (r.stdout or "") or not os.path.isfile(dst) or os.path.getsize(dst) < 200:
        raise ValueError("Could not convert this file.\n%s"
                         % ((r.stderr or r.stdout or "").strip().splitlines() or ["unknown format"])[0][:300])


def read_wav(path):
    import numpy as np
    with wave.open(path, "rb") as w:
        n, width, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
        raw = w.readframes(w.getnframes())
    if width == 1:
        a = (np.frombuffer(raw, np.uint8).astype(np.float32) - 128.0) / 128.0
    elif width == 2:
        a = np.frombuffer(raw, "<i2").astype(np.float32) / 32768.0
    elif width == 3:
        b = np.frombuffer(raw[:len(raw) // 3 * 3], np.uint8).reshape(-1, 3).astype(np.int32)
        v = (b[:, 0] << 8) | (b[:, 1] << 16) | (b[:, 2] << 24)
        a = v.astype(np.float32) / 2147483648.0
    elif width == 4:
        a = np.frombuffer(raw, "<i4").astype(np.float32) / 2147483648.0
    else:
        raise ValueError("unsupported wav")
    return a[:len(a) // n * n].reshape(-1, n).mean(1), rate


def decode_any(path):
    if path.lower().endswith(".wav"):
        try:
            return read_wav(path)
        except (wave.Error, ValueError, EOFError):
            pass
    tmp = tempfile.mkdtemp(prefix="wrsnd_")
    try:
        out = os.path.join(tmp, "a.wav")
        try:
            run_convert(path, out, "wav")
            return read_wav(out)
        except Exception as first:
            try:
                import numpy as np
                import pygame
                if not pygame.mixer.get_init():
                    pygame.mixer.init(44100, -16, 2)
                rate, _fmt, n = pygame.mixer.get_init()
                raw = pygame.mixer.Sound(path).get_raw()
                return np.frombuffer(raw, "<i2").astype(np.float32).reshape(-1, n).mean(1) / 32768.0, rate
            except Exception:
                raise first
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def resample(a, rate, want):
    import numpy as np
    if rate == want or not len(a):
        return a
    if want < rate:
        k = max(1, int(round(rate / float(want))))
        if k > 1:
            a = np.convolve(a, np.ones(k, np.float32) / k, "same")
    n = max(1, int(round(len(a) * want / float(rate))))
    return np.interp(np.arange(n) * rate / float(want), np.arange(len(a)), a).astype(np.float32)


def import_sound(src, dst, loud=False):
    import numpy as np
    a, rate = decode_any(src)
    if not len(a):
        raise ValueError("There is no sound in this file.")
    want = 44100 if rate >= 32000 else 22050
    a = resample(a, rate, want)
    peak = float(np.abs(a).max())
    if peak > 1.0 or (loud and peak > 1e-4):
        a = a * (0.97 / peak)
    with wave.open(dst, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(want)
        w.writeframes((np.clip(a, -1.0, 1.0) * 32767.0).astype("<i2").tobytes())
    return len(a) / float(want)


def import_music(src, dst):
    info = wr_music.probe_mp3(src) if src.lower().endswith(".mp3") else {"engine_ok": False}
    if info["engine_ok"] and info.get("sample_rate") == 44100:
        if os.path.abspath(src).lower() != os.path.abspath(dst).lower():
            shutil.copyfile(src, dst)
        return "copied as it is"
    tmp = tempfile.mkdtemp(prefix="wrmus_")
    try:
        out = os.path.join(tmp, "a.mp3")
        run_convert(src, out, "mp3")
        info = wr_music.probe_mp3(out)
        if not info["engine_ok"]:
            raise ValueError("The converted file is not 128 kbps: %s" % info["note"])
        shutil.copyfile(out, dst)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return "converted to 128 kbps"


class SoundBank(object):

    def __init__(self, folder=None, own=None):
        self.folder = None
        self.own = own
        self.paths = {}
        self.names = []
        self.cache = {}
        self.mixer = None
        self.why = ""
        self.rescan(folder)

    def rescan(self, folder):
        self.folder = folder
        self.paths = {}
        self.names = []
        for top in (self.own, folder):
            for dirpath, dirs, files in os.walk(top) if top else ():
                dirs[:] = [d for d in dirs if d.lower() != "music"]
                for fn in files:
                    stem, ext = os.path.splitext(fn)
                    if ext.lower() == ".wav" and stem.lower() not in self.paths:
                        self.paths[stem.lower()] = os.path.join(dirpath, fn)
                        self.names.append(stem)
        self.names.sort(key=str.lower)

    def path(self, name):
        return self.paths.get(os.path.splitext(str(name or "").strip())[0].lower())

    def forget(self, name):
        self.cache.pop(str(name).lower(), None)

    def ready(self):
        if self.mixer is not None:
            return True
        try:
            import pygame
            if not pygame.mixer.get_init():
                pygame.mixer.init(44100, -16, 2)
            pygame.mixer.set_num_channels(48)
            self.mixer = pygame.mixer
            return True
        except Exception as ex:
            self.why = str(ex)
            return False

    def sound(self, name):
        key = str(name or "").lower()
        if key in self.cache:
            return self.cache[key]
        p = self.path(key)
        snd = None
        if p and self.ready():
            try:
                snd = self.mixer.Sound(p)
            except Exception:
                snd = None
        if len(self.cache) > 60:
            self.cache.clear()
        self.cache[key] = snd
        return snd

    def play(self, name, loop=False, gain=1.0):
        snd = self.sound(name)
        if snd is not None:
            ch = self.mixer.find_channel(True)
            ch.set_volume(gain, gain)
            ch.play(snd, loops=-1 if loop else 0)
            return ch
        p = self.path(name)
        if p:
            try:
                import winsound
                winsound.PlaySound(p, winsound.SND_FILENAME | winsound.SND_ASYNC
                                   | (winsound.SND_LOOP if loop else 0))
                return True
            except Exception:
                pass
        return None

    def stop(self):
        if self.mixer is not None:
            self.mixer.stop()
        try:
            import winsound
            winsound.PlaySound(None, 0)
        except Exception:
            pass


class Emitter(object):

    def __init__(self, world, ent, spec, domain):
        self.world, self.ent, self.spec, self.domain = world, ent, spec, domain
        self.t = 0.0
        self.leaving = None
        self.slots = {}
        order = []
        for s in spec["sounds"]:
            if domain:
                if s["chan"] not in order:
                    order.append(s["chan"])
                    self._start(s)
            elif s["start"]:
                self._start(s)

    def _start(self, s):
        c = channel_of(self.spec, s)
        pos = None
        if c["randpos"] and self.domain:
            lo, hi = self.ent.bbox()
            h = self.world.height_of(self.ent)
            pos = (random.uniform(lo[0], hi[0]), lo[1] + random.uniform(0, h), random.uniform(lo[2], hi[2]))
        wait = s["delay"] * (random.random() if s["rnddelay"] else 1.0)
        self.slots[s["chan"]] = dict(snd=s, cfg=c, pos=pos, wait=wait, ch=None, quiet=0.0)

    def where(self, slot):
        if slot["pos"] is not None:
            return slot["pos"]
        return None if self.domain else tuple(self.ent.pos)

    def leave(self):
        if self.leaving is None:
            self.leaving = 0.0

    def back(self):
        self.leaving = None

    def gain(self):
        if not self.domain:
            return 1.0
        f = self.spec["fade"]
        k = 1.0 if f <= 0 else min(1.0, self.t / f)
        g = db_gain(FADE_FROM_DB * (1.0 - k)) if k < 1.0 else 1.0
        if self.leaving is not None:
            g *= 0.0 if f <= 0 else max(0.0, 1.0 - self.leaving / f)
        return g

    def tick(self, dt, ear, right):
        self.t += dt
        if self.leaving is not None:
            self.leaving += dt
            if self.leaving >= self.spec["fade"]:
                self.stop()
                return False
        g = self.gain()
        for chan, slot in list(self.slots.items()):
            s, c = slot["snd"], slot["cfg"]
            if slot["wait"] > 0:
                slot["wait"] -= dt
                continue
            l = r = g * db_gain(s["vol"])
            p = self.where(slot)
            if p is not None and not c["flat"]:
                d = [p[i] - ear[i] for i in range(3)]
                dist = math.sqrt(d[0] ** 2 + d[1] ** 2 + d[2] ** 2)
                k = distance_gain(dist, c["min"], c["max"])
                side = 0.0 if dist < 0.5 else (d[0] * right[0] + d[1] * right[1] + d[2] * right[2]) / dist
                l, r = l * k * min(1.0, 1.0 - side * 0.7), r * k * min(1.0, 1.0 + side * 0.7)
            if max(l, r) < 0.002 and slot["ch"] is None and p is not None:
                continue
            ch = slot["ch"]
            if ch is None:
                snd = self.world.bank.sound(s["name"])
                if snd is None:
                    self.world.missing.add(s["name"])
                    del self.slots[chan]
                    continue
                ch = self.world.bank.mixer.find_channel()
                if ch is None:
                    continue
                ch.play(snd, loops=-1 if s["loop"] else 0)
                slot["ch"], slot["obj"] = ch, snd
            elif ch.get_sound() is not slot["obj"]:
                slot["ch"] = None
                if s["loop"]:
                    continue
                if self.domain and c["next"] and self.leaving is None:
                    self._start(random.choice([x for x in self.spec["sounds"] if x["chan"] == chan]))
                else:
                    del self.slots[chan]
                continue
            ch.set_volume(max(0.0, l), max(0.0, r))
        return True

    def stop(self):
        for slot in self.slots.values():
            ch = slot["ch"]
            if ch is not None and ch.get_sound() is slot.get("obj"):
                ch.stop()
        self.slots = {}


class SoundWorld(object):

    def __init__(self, bank, height_of, inside, script_of):
        self.bank = bank
        self.height_of, self.inside, self.script_of = height_of, inside, script_of
        self.active = {}
        self.missing = set()
        self._memo = {}
        self.music_at = None

    def spec(self, ent):
        s = self.script_of(ent)
        if "[sound" not in s.lower():
            return None
        got = self._memo.get(s)
        if got is None:
            got = self._memo[s] = parse_sounds(s)
        return got if got["sounds"] else None

    def wanted(self, doc, ear):
        out = {}
        for o in doc.objects:
            if o.is_domain and "&dom_snd" in o.name.lower() and self.inside(o, ear):
                sp = self.spec(o)
                if sp:
                    out[id(o)] = (o, sp, True)
        for s in doc.snias or []:
            sp = self.spec(s)
            if not sp or not any(x["start"] for x in sp["sounds"]):
                continue
            far = max(channel_of(sp, x)["max"] for x in sp["sounds"] if x["start"])
            d2 = sum((s.pos[i] - ear[i]) ** 2 for i in range(3))
            if d2 <= (far * 1.1 + 1) ** 2 or any(channel_of(sp, x)["flat"] for x in sp["sounds"]):
                out[id(s)] = (s, sp, False)
        return out

    def tick(self, doc, dt, ear, right):
        want = self.wanted(doc, ear)
        for key, (ent, sp, dom) in want.items():
            e = self.active.get(key)
            if e is not None and (e.ent is not ent or e.spec is not sp):
                e.stop()
                e = None
            if e is None:
                self.active[key] = Emitter(self, ent, sp, dom)
            else:
                e.back()
        for key, e in list(self.active.items()):
            if key not in want:
                if e.domain:
                    e.leave()
                else:
                    e.stop()
                    del self.active[key]
                    continue
            if not e.tick(dt, ear, right):
                del self.active[key]

    def stop(self):
        for e in self.active.values():
            e.stop()
        self.active = {}

    def names(self):
        out = []
        for e in self.active.values():
            for slot in e.slots.values():
                if slot["ch"] is not None:
                    out.append("%s (%s)" % (slot["snd"]["name"], e.ent.name))
        return out


class SoundMixin(object):

    def snd_bank(self):
        folder = (self.game_dirs or {}).get("sounds") if getattr(self, "game_dirs", None) else None
        own = self.pj_sub("sounds")
        b = getattr(self, "_snd_bank", None)
        if b is None:
            b = self._snd_bank = SoundBank(folder, own)
        elif b.folder != folder or b.own != own:
            b.own = own
            b.cache.clear()
            b.rescan(folder)
        return b

    def snd_script(self, ent):
        s = getattr(ent, "script", "") or ""
        if isinstance(ent, core.EdSnia) and "[sound" not in s.lower():
            t = tpl_sheets(self.doc)
            return t.get(ent.tpl) or t.get(ent.cls) or s
        return s

    def snd_play(self, name, loop=False, vol=0.0):
        b = self.snd_bank()
        if b.folder is None:
            self.log("Sounds: set the game folder first (Game > Set game folder).")
            return False
        if not b.path(name):
            self.log("Sounds: there is no %s.wav in %s" % (name, b.folder))
            return False
        ok = b.play(name, loop, db_gain(vol))
        if not ok:
            self.log("Sounds: could not play %s. %s" % (name, b.why))
        return bool(ok)

    def snd_stop(self):
        self.snd_listen(False)
        if getattr(self, "_snd_world", None):
            self._snd_world.stop()
        self.snd_bank().stop()
        pv = getattr(self, "_music_preview", None)
        if pv is not None:
            pv.stop()

    def snd_listen(self, on=None):
        cur = bool(getattr(self, "sound_listen", False))
        on = (not cur) if on is None else bool(on)
        if on == cur:
            return cur
        self._sync_view_var("listen", on)
        if not on:
            self.sound_listen = False
            if getattr(self, "_snd_world", None):
                self._snd_world.stop()
            pv = getattr(self, "_music_preview", None)
            if pv is not None and getattr(self, "_snd_music", False):
                pv.stop()
            self._snd_music = False
            self.log("Listen while flying: off")
            return False
        b = self.snd_bank()
        if b.folder is None or not b.ready():
            self._sync_view_var("listen", False)
            self.log("Listen while flying needs the game folder and pygame (pip install pygame). %s" % b.why)
            return False
        from wr_lgedit import _script_height
        self._snd_world = SoundWorld(b, lambda o: _script_height(o.script),
                                     lambda o, p: self.vp._domain_contains(o, p, pad=0.0), self.snd_script)
        self.sound_listen = True
        self._snd_last = None
        self._snd_heard = None
        self._snd_mus_in = set()
        self._snd_music = False
        self.log("Listen while flying: on. Fly into a sound domain, or near something that makes a sound.")
        self._snd_tick()
        return True

    def _snd_tick(self):
        if not getattr(self, "sound_listen", False):
            return
        now = time.time()
        dt = 0.05 if self._snd_last is None else min(0.5, max(0.0, now - self._snd_last))
        self._snd_last = now
        w = self._snd_world
        try:
            ear = self.vp.cam.eye()
            right = self.vp.cam.basis()[1]
            w.tick(self.doc, dt, ear, right)
            self._snd_music_tick(ear, dt)
            heard = sorted(w.names())
            if heard != self._snd_heard:
                self._snd_heard = heard
                lab = getattr(self, "_snd_label", None)
                if lab is not None and lab.winfo_exists():
                    lab.config(text="Now playing: " + (", ".join(heard[:4]) or "nothing here"))
                for n in sorted(w.missing - getattr(self, "_snd_told", set())):
                    self.log("Sounds: %s.wav is not in the sounds folder." % n)
                self._snd_told = set(w.missing)
        except Exception as ex:
            self.sound_listen = False
            self._sync_view_var("listen", False)
            w.stop()
            self.log("Listen while flying stopped: %s" % ex)
            return
        self.root.after(50, self._snd_tick)

    def _snd_music_tick(self, ear, dt):
        inside = set()
        for o in self.doc.objects:
            if o.is_domain and wr_music.is_music_domain(o.name) and self.vp._domain_contains(o, ear, pad=0.0):
                inside.add(id(o))
                if id(o) not in self._snd_mus_in:
                    self.snd_music_domain(o, quiet=True)
                    self._snd_music = True
        self._snd_mus_in = inside
        pv = getattr(self, "_music_preview", None)
        if self._snd_music and pv is not None and getattr(self, "_music_last", None) is None:
            pv.tick(dt)

    def snd_music_preview(self):
        import wr_musicplay as MP
        pv = getattr(self, "_music_preview", None)
        if pv is None:
            pv = self._music_preview = MP.MusicPreview(root=getattr(self, "game_root", None),
                                                       extra_dirs=list(getattr(self, "_music_folders", ())))
        pv.root = getattr(self, "game_root", None)
        return pv

    def snd_music_domain(self, o, quiet=False):
        tempo = wr_music.domain_tempo(o.script or "")
        if not tempo:
            self.log("%s has no [MUSIC] cur = soft / hard / fight, so it does nothing." % o.name)
            return
        pv = self.snd_music_preview()
        if not pv.fade.tracks or getattr(self, "_snd_sheet", None) != self.doc.music:
            pv.stop()
            pv.load_level(self.doc.music or "")
            self._snd_sheet = self.doc.music
        if pv.playing is None:
            pv.fade.current = None
            pv.start(tempo)
        else:
            pv.set_tempo(tempo)
            if not quiet:
                self._music_tick()
        track = pv.fade.tracks.get(tempo)
        self.log("%s: %s music%s" % (o.name, tempo, " (%s)" % track if track else
                                     ", but the level sets no track for it (Level > Scene properties)"))

    def snd_as_in_game(self, ent):
        b = self.snd_bank()
        if b.folder is None or not b.ready():
            self.log("Sounds: this needs the game folder and pygame. %s" % b.why)
            return
        spec = parse_sounds(self.snd_script(ent))
        if getattr(self, "_snd_one", None):
            self._snd_one.stop()
        from wr_lgedit import _script_height
        w = SoundWorld(b, lambda o: _script_height(o.script), None, self.snd_script)
        dom = isinstance(ent, core.EdObject)
        for s in spec["sounds"]:
            s["start"] = True
        e = self._snd_one = Emitter(w, ent, spec, dom)
        st = {"t": time.time()}
        near = ent.center() if dom else tuple(ent.pos)

        def step():
            if self._snd_one is not e:
                return
            now = time.time()
            alive = e.tick(min(0.5, now - st["t"]), near, (1.0, 0.0, 0.0)) and e.slots
            st["t"] = now
            for n in w.missing:
                self.log("Sounds: %s.wav is not in the sounds folder." % n)
            w.missing.clear()
            if alive:
                self.root.after(50, step)
        step()

    def snd_one_stop(self):
        e = getattr(self, "_snd_one", None)
        self._snd_one = None
        if e is not None:
            e.stop()
        self.snd_bank().stop()
        pv = getattr(self, "_music_preview", None)
        if pv is not None:
            pv.stop()

    def snd_pane(self, f, ent, r):
        from wr_lgedit import THEME
        dom = isinstance(ent, core.EdObject)
        name = (ent.name or "").lower()
        if dom and "&dom_mus" in name:
            bar = ttk.Frame(f)
            bar.grid(row=r, column=0, columnspan=2, sticky="we", pady=(0, 4))
            ttk.Button(bar, text="▶ Play its music", command=lambda: self.snd_music_domain(ent)).pack(side="left")
            ttk.Button(bar, text="■ Stop", command=self.snd_one_stop).pack(side="left", padx=4)
            return r + 1
        spec = parse_sounds(self.snd_script(ent))
        if not spec["sounds"] and not (dom and "&dom_snd" in name):
            return r
        box = ttk.Frame(f)
        box.grid(row=r, column=0, columnspan=2, sticky="we", pady=(0, 4))
        box.columnconfigure(1, weight=1)
        bank = self.snd_bank()
        for i, s in enumerate(spec["sounds"][:8]):
            c = channel_of(spec, s)
            ttk.Button(box, text="▶", width=3, command=lambda s=s: self.snd_play(
                s["name"], s["loop"], s["vol"])).grid(row=i, column=0, sticky="w")
            note = "loops" if s["loop"] else "once"
            if s["vol"]:
                note += ", %g dB" % s["vol"]
            if c["flat"]:
                note += ", same everywhere"
            elif c["max"] < 1e8:
                note += ", heard to %g" % c["max"]
            bad = bank.folder is not None and not bank.path(s["name"])
            ttk.Label(box, text="%s  (%s)" % (s["name"], "FILE NOT FOUND" if bad else note),
                      font=THEME["font_small"], wraplength=210, justify="left",
                      foreground=THEME["warn"] if bad else THEME["fg_text"]).grid(
                row=i, column=1, sticky="w", padx=4)
        n = min(8, len(spec["sounds"]))
        if len(spec["sounds"]) > 8:
            ttk.Label(box, text="and %d more" % (len(spec["sounds"]) - 8), font=THEME["font_small"]).grid(
                row=n, column=1, sticky="w", padx=4)
            n += 1
        if dom and any(not channel_of(spec, s)["flat"] and not channel_of(spec, s)["randpos"]
                       for s in spec["sounds"]):
            ttk.Label(box, text="A domain sound has no place of its own, so set isDisable3D = Yes (same "
                                "everywhere inside) or isRandPos = Yes (a random spot inside).",
                      font=THEME["font_small"], foreground=THEME["warn"], wraplength=245,
                      justify="left").grid(row=n, column=0, columnspan=2, sticky="w")
            n += 1
        bar = ttk.Frame(box)
        bar.grid(row=n, column=0, columnspan=2, sticky="we", pady=(2, 0))
        if spec["sounds"]:
            ttk.Button(bar, text="As in the game", command=lambda: self.snd_as_in_game(ent)).pack(side="left")
        ttk.Button(bar, text="■ Stop", command=self.snd_one_stop).pack(side="left", padx=4)
        ttk.Button(bar, text="Choose sound...", command=self.sound_browser).pack(side="left")
        return r + 1

    def snd_targets(self):
        out = []
        for e in self.selected_entities():
            if isinstance(e, core.EdSnia) or (isinstance(e, core.EdObject) and "&dom_snd" in e.name.lower()):
                out.append(e)
        return out

    def snd_assign(self, name, loop):
        ents = self.snd_targets()
        if not ents:
            return 0
        self.push_undo("sound")
        for e in ents:
            dom = isinstance(e, core.EdObject)
            e.script = with_sound(self.snd_script(e) if "[sound" in (e.script or "").lower() else e.script,
                                  name, loop, dom)
            e.edited = True
        self.doc.dirty = True
        self.build_inspector()
        self.log("Sound %s on %s." % (name, ", ".join(e.name for e in ents[:4])))
        return len(ents)

    def snd_new_domain(self, name, loop=True, size=8.0):
        import wr_domtype as DT
        script = next(s for p, _l, s in DT.ADD_KINDS if p == "&dom_snd")
        script = with_sound(script, name, loop, True)
        hit = self._surface_under_view()
        p = hit if hit is not None else self.vp.cam.focus
        step = float(getattr(self, "snap", 1.0) or 1.0)
        import wr_gridfit as GF
        at = GF.snap_point(self, p, step, (0, 2))
        self.push_undo("add sound domain")
        o = self.doc.add_domain_shape("&dom_snd_" + clean_name(name)[:24], "box", at[0], at[2], float(size), y=p[1] + 0.05,
                                      script=script)
        self.grid_new_object(o)
        self._select_new(o)
        self.log("Added %s. It plays %s while the player is inside." % (o.name, name))
        return o

    def snd_set_track(self, tempo, name):
        self.push_undo("level music")
        kv = wr_music.level_music(self.doc.music or "")
        s = set_key(self.doc.music or "", "MUSIC", tempo, '"%s"' % name)
        if not kv.get("cur"):
            s = set_key(s, "MUSIC", "cur", '"%s"' % tempo)
        self.doc.music = s
        self.doc.dirty = True
        self.log("Level music: %s = %s" % (tempo, name))

    def _snd_import(self, win, music):
        root = getattr(self, "game_dirs", None) or {}
        game = root.get("sounds")
        folder = self.pj_folder("sounds") or game
        if not folder:
            messagebox.showinfo("Sounds", "Set the game folder first (Game > Set game folder).", parent=win)
            return None
        if music:
            folder = os.path.join(folder, next((d for d in os.listdir(folder) if d.lower() == "music"), "music"))
        src = filedialog.askopenfilename(title="Music to add" if music else "Sound to add",
                                         filetypes=AUDIO_TYPES, parent=win)
        if not src:
            return None
        ext = ".mp3" if music else ".wav"
        base = clean_name(src) or "my_sound"
        vals = self._form("Add music" if music else "Add a sound", [
            (None, "It is %s and saved in\n%s" % (
                "turned into the mp3 the game needs (128 kbps)" if music else
                "turned into the wav the game needs (mono, 16-bit)", folder), "note", None, None),
            ("name", "Name", "str", base, None)] + ([] if music else [
                ("loud", "Make it as loud as possible", "bool", False, None)]))
        if not vals:
            return None
        name = clean_name(vals["name"]) or base
        dst = os.path.join(folder, name + ext)
        if folder != game and PJ.stock().get("sounds/" + (name + ext).lower()):
            messagebox.showerror("Add sound", "The game already has %s%s. Pick another name." % (name, ext), parent=win)
            return None
        if os.path.exists(dst) and os.path.abspath(dst).lower() != os.path.abspath(src).lower():
            own = self._load_cfg_value("own_sounds", [], want=list) or []
            if folder == game and (name + ext).lower() not in own:
                messagebox.showerror("Add sound", "The game already has %s%s. Pick another name." % (name, ext),
                                     parent=win)
                return None
            if not messagebox.askyesno("Add sound", "You already added %s%s. Replace it?" % (name, ext), parent=win):
                return None
        try:
            return self.snd_import_file(src, name, music, vals.get("loud", False), folder)
        except Exception as ex:
            messagebox.showerror("Add sound", str(ex), parent=win)
            return None

    def snd_import_file(self, src, name, music=False, loud=False, folder=None):
        folder = folder or self.pj_folder(*(("sounds", "music") if music else ("sounds",))) or (self.game_dirs or {}).get("sounds")
        os.makedirs(folder, exist_ok=True)
        dst = os.path.join(folder, name + (".mp3" if music else ".wav"))
        self.root.config(cursor="watch")
        self.root.update_idletasks()
        try:
            if music:
                how = import_music(src, dst)
                self.log("Music '%s' added (%s)." % (name, how))
            else:
                b = self.snd_bank()
                b.forget(name)
                secs = import_sound(src, dst, loud)
                b.rescan(b.folder)
                self.log("Sound '%s' added (%.1f seconds)." % (name, secs))
        finally:
            self.root.config(cursor="")
        own = self._load_cfg_value("own_sounds", [], want=list) or []
        key = os.path.basename(dst).lower()
        if key not in own:
            self._save_cfg_value("own_sounds", (own + [key])[-500:])
        return name

    def sound_browser(self, tab=0):
        from wr_lgedit import THEME
        old = getattr(self, "_snd_win", None)
        if old is not None and old.winfo_exists():
            old.snd["tabs"].select(tab)
            old.lift()
            return old
        bank = self.snd_bank()
        win = self._snd_win = tk.Toplevel(self.root)
        win.title("Sounds and music")
        win.configure(bg=THEME["bg_panel"])
        win.transient(self.root)
        win.geometry("520x560")
        top = ttk.Frame(win)
        top.pack(fill="x", padx=10, pady=(8, 2))
        lv = (getattr(self, "_view_vars", None) or {}).get("listen") or tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text="Listen while flying (hear the level from the camera)", variable=lv,
                        command=self.snd_listen).pack(side="left")
        ttk.Button(top, text="■ Stop all", command=self.snd_stop).pack(side="right")
        self._snd_label = ttk.Label(win, text="", font=THEME["font_small"], foreground=THEME["fg_dim"],
                                    wraplength=490, justify="left")
        self._snd_label.pack(fill="x", padx=10)
        tabs = ttk.Notebook(win)
        tabs.pack(fill="both", expand=True, padx=10, pady=(4, 10))

        def listing(page, get):
            q = tk.StringVar()
            e = ttk.Entry(page, textvariable=q)
            e.pack(fill="x", pady=(6, 4))
            mid = ttk.Frame(page)
            mid.pack(fill="both", expand=True)
            lb = tk.Listbox(mid, bg=THEME["bg_field"], fg=THEME["fg_text"], exportselection=False,
                            highlightthickness=0, bd=0, font=THEME["font_small"])
            sb = ttk.Scrollbar(mid, orient="vertical", command=lb.yview)
            lb.configure(yscrollcommand=sb.set)
            sb.pack(side="right", fill="y")
            lb.pack(side="left", fill="both", expand=True)

            def fill(pick=None):
                t = q.get().strip().lower()
                lb.delete(0, "end")
                for n in get():
                    if t in n.lower():
                        lb.insert("end", n)
                if pick:
                    items = lb.get(0, "end")
                    if pick in items:
                        i = items.index(pick)
                        lb.selection_clear(0, "end")
                        lb.selection_set(i)
                        lb.see(i)
            e.bind("<KeyRelease>", lambda _e: fill())

            def cur():
                s = lb.curselection()
                return lb.get(s[0]) if s else None
            fill()
            return lb, fill, cur

        p1 = ttk.Frame(tabs)
        tabs.add(p1, text="Sounds")
        lb, fill, cur = listing(p1, lambda: bank.names)
        loop = tk.BooleanVar(value=True)
        here = next((s["name"] for e in self.snd_targets() for s in parse_sounds(self.snd_script(e))["sounds"]), None)
        if here:
            fill(next((n for n in bank.names if n.lower() == here.lower()), None))

        def play(_e=None):
            n = cur()
            if n:
                bank.stop()
                self.snd_play(n, False)

        def use():
            n = cur()
            if not n:
                return
            if not self.snd_assign(n, loop.get()):
                messagebox.showinfo("Sounds", "Select a sound domain (&dom_snd) or an actor in the level first.\n"
                                              "Or use New domain here.", parent=win)

        def add():
            n = self._snd_import(win, False)
            if n:
                fill(n)
        lb.bind("<Double-1>", play)
        lb.bind("<Return>", play)
        b1 = ttk.Frame(p1)
        b1.pack(fill="x", pady=(6, 0))
        ttk.Button(b1, text="▶ Play", command=play).pack(side="left")
        ttk.Button(b1, text="■ Stop", command=bank.stop).pack(side="left", padx=4)
        ttk.Button(b1, text="Add a sound file...", command=add).pack(side="right")
        b2 = ttk.Frame(p1)
        b2.pack(fill="x", pady=(6, 4))
        ttk.Button(b2, text="Use on the selection", command=use).pack(side="left")
        ttk.Button(b2, text="New domain here", command=lambda: cur() and self.snd_new_domain(
            cur(), loop.get())).pack(side="left", padx=4)
        ttk.Checkbutton(b2, text="Loop", variable=loop).pack(side="left", padx=6)

        p2 = ttk.Frame(tabs)
        tabs.add(p2, text="Music")
        root = getattr(self, "game_root", None)
        mlb, mfill, mcur = listing(p2, lambda: [n for n, _p in wr_music.scan_tracks(root)])
        state = ttk.Label(p2, text="", font=THEME["font_small"], justify="left")

        def show():
            kv = wr_music.level_music(self.doc.music or "")
            state.config(text="This level:  soft = %s,  hard = %s,  fight = %s,  starts with %s" % tuple(
                kv.get(t) or "(none)" for t in ("soft", "hard", "fight", "cur")))

        def mplay(_e=None):
            n = mcur()
            p = wr_music.find_track(n, root) if n else None
            if p:
                pv = self.snd_music_preview()
                pv.stop()
                pv.fade.pending = None
                if not pv.backend.play(p, pv.base_volume):
                    self.log("Music: could not play %s" % n)
                pv.playing = p
                self._snd_sheet = None

        def mset(t):
            n = mcur()
            if n:
                self.snd_set_track(t, n)
                show()

        def madd():
            n = self._snd_import(win, True)
            if n:
                mfill(n)
        mlb.bind("<Double-1>", mplay)
        m1 = ttk.Frame(p2)
        m1.pack(fill="x", pady=(6, 0))
        ttk.Button(m1, text="▶ Play", command=mplay).pack(side="left")
        ttk.Button(m1, text="■ Stop", command=lambda: self.snd_music_preview().stop()).pack(side="left", padx=4)
        ttk.Button(m1, text="Add music...", command=madd).pack(side="right")
        m2 = ttk.Frame(p2)
        m2.pack(fill="x", pady=(6, 0))
        ttk.Label(m2, text="Use in this level as").pack(side="left")
        for t in wr_music.TEMPOS:
            ttk.Button(m2, text=t, width=7, command=lambda t=t: mset(t)).pack(side="left", padx=2)
        state.pack(fill="x", pady=(6, 4))
        state.config(wraplength=470)
        show()
        tabs.select(tab)

        def close():
            bank.stop()
            win.destroy()
        win.protocol("WM_DELETE_WINDOW", close)
        win.bind("<Escape>", lambda _e: close())
        win.snd = dict(tabs=tabs, fill=fill, cur=cur, lb=lb, play=play, use=use, mlb=mlb, mset=mset, loop=loop)
        return win
