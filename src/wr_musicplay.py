
import os
import shutil
import subprocess
import sys

import wr_music


class Backend:
    name = "silent"
    can_fade = False

    def available(self):
        return True

    def play(self, path, volume=1.0):
        return True

    def set_volume(self, v):
        pass

    def stop(self):
        pass


class PygameBackend(Backend):
    name = "pygame"
    can_fade = True

    def __init__(self):
        self._mixer = None

    def available(self):
        try:
            import pygame
        except Exception:
            return False
        try:
            pygame.mixer.init()
        except Exception:
            return False
        self._mixer = pygame.mixer
        return True

    def play(self, path, volume=1.0):
        if self._mixer is None:
            return False
        try:
            self._mixer.music.load(path)
            self._mixer.music.set_volume(max(0.0, min(1.0, volume)))
            self._mixer.music.play(loops=-1)
            return True
        except Exception:
            return False

    def set_volume(self, v):
        if self._mixer is not None:
            try:
                self._mixer.music.set_volume(max(0.0, min(1.0, v)))
            except Exception:
                pass

    def stop(self):
        if self._mixer is not None:
            try:
                self._mixer.music.stop()
            except Exception:
                pass


_COMMANDS = (
    ("ffplay", lambda p: ["ffplay", "-nodisp", "-autoexit", "-loglevel",
                          "quiet", "-loop", "0", p]),
    ("mpg123", lambda p: ["mpg123", "-q", "--loop", "-1", p]),
    ("mplayer", lambda p: ["mplayer", "-really-quiet", "-loop", "0", p]),
    ("afplay", lambda p: ["afplay", p]),
)


class CommandBackend(Backend):

    can_fade = False

    def __init__(self):
        self._exe = None
        self._argv = None
        self._proc = None
        self.name = "none"

    def available(self):
        for exe, argv in _COMMANDS:
            if shutil.which(exe):
                self._exe, self._argv = exe, argv
                self.name = exe
                return True
        return False

    def play(self, path, volume=1.0):
        self.stop()
        try:
            self._proc = subprocess.Popen(
                self._argv(path),
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL)
            return True
        except Exception:
            self._proc = None
            return False

    def stop(self):
        p, self._proc = self._proc, None
        if p is None:
            return
        try:
            p.terminate()
            try:
                p.wait(timeout=1.0)
            except Exception:
                p.kill()
        except Exception:
            pass


def pick_backend(prefer=None):
    order = [PygameBackend, CommandBackend]
    if prefer == "silent":
        return Backend()
    if prefer == "pygame":
        order = [PygameBackend]
    elif prefer == "command":
        order = [CommandBackend]
    for cls in order:
        b = cls()
        try:
            if b.available():
                return b
        except Exception:
            continue
    return Backend()


class MusicPreview:

    def __init__(self, root=None, extra_dirs=(), prefer=None,
                 fade_out=None, fade_in=None, gap=None):
        self.root = root
        self.extra_dirs = list(extra_dirs or ())
        self.backend = pick_backend(prefer)
        self.fade_out = (wr_music.FADE_OUT_SECONDS if fade_out is None
                         else max(0.0, float(fade_out)))
        self.gap = (wr_music.FADE_GAP_SECONDS if gap is None
                    else max(0.0, float(gap)))
        self.fade_in = (wr_music.FADE_IN_SECONDS if fade_in is None
                        else max(0.0, float(fade_in)))
        self.fade = wr_music.TempoFade({}, self.fade_out, self.fade_in,
                                       self.gap)
        self.paths = {}
        self.missing = []
        self.problems = []
        self.base_volume = 1.0
        self.playing = None
        self.last_error = ""

    def load_level(self, sheet_text):
        keys = wr_music.level_music(sheet_text)
        tracks, self.paths, self.missing, self.problems = {}, {}, [], []
        for tempo in wr_music.TEMPOS:
            nm = keys.get(tempo) or ""
            if not nm:
                continue
            tracks[tempo] = nm
            p = wr_music.find_track(nm, self.root, self.extra_dirs)
            if p:
                self.paths[tempo] = p
                info = wr_music.probe_mp3(p)
                if not info["engine_ok"]:
                    self.problems.append((nm, info["note"]))
            else:
                self.missing.append(nm)
        self.fade = wr_music.TempoFade(tracks, self.fade_out,
                                       self.fade_in, self.gap)
        cur = (keys.get("cur") or "").lower()
        start = None
        for tempo, nm in tracks.items():
            if nm.lower() == cur:
                start = tempo
                break
        if start is None and cur in wr_music.TEMPOS:
            start = cur
        return start or ("soft" if "soft" in tracks else
                         (sorted(tracks)[0] if tracks else None))

    def add_folder(self, path):
        if path and os.path.isdir(path) and path not in self.extra_dirs:
            self.extra_dirs.append(path)
            return True
        return False

    def available_tracks(self):
        out = []
        for nm, p in wr_music.scan_tracks(self.root, self.extra_dirs):
            out.append((nm, p, wr_music.probe_mp3(p)))
        return out

    def start(self, tempo=None):
        tempo = tempo or "soft"
        if not self.fade.set_tempo(tempo):
            if self.fade.current is None:
                return False
        return self._sync()

    def enter_domain(self, name, script):
        if not wr_music.is_music_domain(name):
            return False
        tempo = wr_music.domain_tempo(script or "")
        if not tempo:
            return False
        return self.fade.set_tempo(tempo)

    def set_tempo(self, tempo):
        return self.fade.set_tempo(tempo)

    def set_fades(self, fade_out=None, fade_in=None, gap=None):
        if fade_out is not None:
            self.fade_out = max(0.0, float(fade_out))
            self.fade.fade_out = self.fade_out
        if gap is not None:
            self.gap = max(0.0, float(gap))
            self.fade.gap = self.gap
        if fade_in is not None:
            self.fade_in = max(0.0, float(fade_in))
            self.fade.fade_in = self.fade_in
        return self.fade_out, self.gap, self.fade_in

    def tick(self, dt):
        switched = self.fade.tick(dt)
        if switched:
            self._sync()
            if self.fade.fade_in > 0.0 and self.backend.can_fade:
                self.backend.set_volume(0.0)
        elif self.fade.pending is not None:
            g = self.fade.gain * self.base_volume
            if self.backend.can_fade:
                self.backend.set_volume(g)
            elif g <= 0.01:
                self.backend.stop()
                self.playing = None
        elif self.fade.t_in is not None and self.backend.can_fade:
            self.backend.set_volume(self.fade.gain * self.base_volume)
        return switched

    def _sync(self):
        tempo = self.fade.current
        path = self.paths.get(tempo)
        if path is None:
            self.backend.stop()
            self.playing = None
            self.last_error = ("no file for tempo %r" % tempo) if tempo else ""
            return False
        if path == self.playing:
            self.backend.set_volume(self.base_volume)
            return True
        ok = self.backend.play(path, self.base_volume)
        self.playing = path if ok else None
        if not ok:
            self.last_error = "the %s backend refused %s" % (
                self.backend.name, os.path.basename(path))
        return ok

    def stop(self):
        self.backend.stop()
        self.playing = None

    def set_volume(self, v):
        self.base_volume = max(0.0, min(1.0, float(v)))
        if self.fade.pending is None:
            self.backend.set_volume(self.base_volume)

    def status_lines(self):
        out = []
        b = self.backend
        if b.name == "silent":
            out.append("No audio backend -- install pygame, or put ffplay or")
            out.append("mpg123 on PATH. The preview still runs silently and")
            out.append("still reports missing and wrong-bitrate tracks.")
        else:
            out.append("Backend: %s%s" % (
                b.name, "" if b.can_fade else "  (no volume control: the "
                                             "fade is a hard stop)"))
        out.append("")
        for tempo in wr_music.TEMPOS:
            nm = self.fade.tracks.get(tempo)
            if not nm:
                out.append("  %-6s (not set)" % tempo)
                continue
            mark = "<-" if tempo == self.fade.current else "  "
            where = "ok" if tempo in self.paths else "FILE NOT FOUND"
            out.append("  %-6s %-28s %-14s %s" % (tempo, nm, where, mark))
        if self.fade.pending:
            out.append("")
            out.append("  fading out: %.2fs of %.1f  (gain %.2f)" %
                       (self.fade.t, self.fade.duration, self.fade.gain))
        if self.problems:
            out.append("")
            out.append("Tracks the game will not play correctly:")
            for nm, note in self.problems:
                out.append("  %s: %s" % (nm, note))
        if self.last_error:
            out.append("")
            out.append(self.last_error)
        return out
