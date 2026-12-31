
import os
import struct

MUSIC_SUBDIR = os.path.join("sounds", "music")
TEMPOS = ("soft", "hard", "fight")
FADE_OUT_SECONDS = 0.5
FADE_GAP_SECONDS = 1.5
FADE_SECONDS = FADE_OUT_SECONDS + FADE_GAP_SECONDS
FADE_TARGET_DB = -100.0

FADE_IN_SECONDS = 0.0
REQUIRED_KBPS = 128

MP3_EXTS = (".mp3",)


PROJECT_DIR = None


def music_dirs(root=None, extra=()):
    out = []
    own = PROJECT_DIR() if PROJECT_DIR else None
    if own and os.path.isdir(own):
        out.append(own)
    if root:
        p = os.path.join(root, MUSIC_SUBDIR)
        if os.path.isdir(p):
            out.append(p)
        else:
            try:
                import wr_gamedir
                snd = wr_gamedir.subdir(root, "sounds")
                if snd:
                    for d in os.listdir(snd):
                        if d.lower() == "music":
                            q = os.path.join(snd, d)
                            if os.path.isdir(q):
                                out.append(q)
                            break
            except Exception:
                pass
    for e in extra or ():
        if e and os.path.isdir(e) and e not in out:
            out.append(e)
    return out


def scan_tracks(root=None, extra=(), recursive=True):
    seen = {}
    order = []
    for d in music_dirs(root, extra):
        for dirpath, _dirs, files in os.walk(d):
            for fn in sorted(files):
                if not fn.lower().endswith(MP3_EXTS):
                    continue
                name = os.path.splitext(fn)[0]
                if name.lower() in seen:
                    continue
                seen[name.lower()] = True
                order.append((name, os.path.join(dirpath, fn)))
            if not recursive:
                break
    return order


def find_track(name, root=None, extra=()):
    if not name:
        return None
    want = os.path.splitext(str(name).strip().strip('"'))[0].lower()
    for nm, path in scan_tracks(root, extra):
        if nm.lower() == want:
            return path
    return None


_BITRATES_V1L3 = (None, 32, 40, 48, 56, 64, 80, 96, 112, 128,
                  160, 192, 224, 256, 320, None)
_BITRATES_V2L3 = (None, 8, 16, 24, 32, 40, 48, 56, 64, 80,
                  96, 112, 128, 144, 160, None)
_RATES = {
    3: (44100, 48000, 32000),
    2: (22050, 24000, 16000),
    0: (11025, 12000, 8000),
}


def _skip_id3(data):
    if data[:3] == b"ID3" and len(data) >= 10:
        size = 0
        for b in data[6:10]:
            size = (size << 7) | (b & 0x7F)
        return 10 + size
    return 0


def _parse_header(data, i):
    if i + 4 > len(data):
        return None
    h = struct.unpack_from(">I", data, i)[0]
    if (h & 0xFFE00000) != 0xFFE00000:
        return None
    ver = (h >> 19) & 0x3
    layer = (h >> 17) & 0x3
    if ver == 1 or layer != 1:
        return None
    bidx = (h >> 12) & 0xF
    ridx = (h >> 10) & 0x3
    if ridx == 3:
        return None
    table = _BITRATES_V1L3 if ver == 3 else _BITRATES_V2L3
    br = table[bidx]
    sr = _RATES[ver][ridx]
    if not br:
        return None
    pad = (h >> 9) & 1
    spf = 1152 if ver == 3 else 576
    flen = int(spf // 8 * br * 1000 // sr) + pad
    if flen < 4:
        return None
    return br, sr, flen


def probe_mp3(path, max_frames=400):
    info = {"ok": False, "kbps": None, "rates": [], "cbr": False,
            "sample_rate": None, "frames": 0, "engine_ok": False,
            "note": "not an mp3"}
    try:
        with open(path, "rb") as fh:
            data = fh.read(1 << 20)
    except Exception as e:
        info["note"] = "cannot read: %s" % e
        return info

    i = _skip_id3(data)
    rates = []
    sr = None
    n = 0
    while i < len(data) - 4 and n < max_frames:
        hdr = _parse_header(data, i)
        if hdr is None:
            if n:
                break
            i += 1
            continue
        br, sr, flen = hdr
        rates.append(br)
        n += 1
        i += flen

    if not n:
        return info

    distinct = sorted(set(rates))
    info.update(ok=True, kbps=rates[0], rates=distinct,
                cbr=(len(distinct) == 1), sample_rate=sr, frames=n)
    info["engine_ok"] = (info["cbr"] and info["kbps"] == REQUIRED_KBPS)
    if info["engine_ok"]:
        info["note"] = "128 kbps CBR, %d Hz -- the game will play this" % sr
    elif not info["cbr"]:
        info["note"] = ("variable bitrate (%s kbps) -- the game needs "
                        "constant 128" % "/".join(str(r) for r in distinct))
    else:
        info["note"] = ("%d kbps -- the game needs 128, this will play at the "
                        "wrong speed or not at all" % info["kbps"])
    return info


def _sheet_section(text, section):
    out = []
    inside = False
    for raw in (text or "").splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            inside = line[1:-1].strip().lower() == section.lower()
            continue
        if inside and line:
            out.append(line)
    return out


def _kv(lines):
    d = {}
    for line in lines:
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        d[k.strip().lower()] = v.strip().strip('"').strip()
    return d


def level_music(sheet_text):
    kv = _kv(_sheet_section(sheet_text, "MUSIC"))
    out = {}
    for t in TEMPOS + ("cur",):
        v = kv.get(t + "music") or ""
        v2 = kv.get(t) or ""
        out[t] = v2 or v
    return out


def domain_tempo(script_text):
    kv = _kv(_sheet_section(script_text, "MUSIC"))
    v = (kv.get("cur") or kv.get("curmusic") or "").strip()
    if v.lower() in TEMPOS:
        return v.lower()
    return None


def is_music_domain(name):
    return "&dom_mus" in (name or "").lower()


def music_domains(doc):
    out = []
    for o in getattr(doc, "objects", []) or []:
        if not is_music_domain(getattr(o, "name", "")):
            continue
        out.append((o, domain_tempo(getattr(o, "script", "") or "")))
    return out


def fade_gain(t, duration=FADE_OUT_SECONDS):
    if duration <= 0:
        return 0.0
    if t <= 0:
        return 1.0
    if t >= duration:
        return 0.0
    return 1.0 - (t / float(duration))


def fade_db(t, base_db=0.0, duration=FADE_SECONDS):
    if t <= 0:
        return base_db
    if t >= duration:
        return FADE_TARGET_DB
    return base_db + (FADE_TARGET_DB - base_db) * t * (1.0 / duration)


class TempoFade:

    def __init__(self, tracks=None, fade_out=FADE_OUT_SECONDS,
                 fade_in=FADE_IN_SECONDS, gap=FADE_GAP_SECONDS):
        self.tracks = dict(tracks or {})
        self.fade_out = max(0.0, float(fade_out or 0.0))
        self.gap = max(0.0, float(gap or 0.0))
        self.fade_in = max(0.0, float(fade_in or 0.0))
        self.current = None
        self.pending = None
        self.t = 0.0
        self.t_in = 0.0
        self.gain = 1.0

    def set_tempo(self, tempo):
        tempo = (tempo or "").lower()
        if tempo not in self.tracks:
            return False
        if tempo == self.current and self.pending is None:
            return False
        if tempo == self.pending:
            return False
        if self.current is None:
            self.current = tempo
            self.t_in = 0.0 if self.fade_in > 0.0 else None
            self.gain = 0.0 if self.fade_in > 0.0 else 1.0
            return True
        self.pending = tempo
        self.t = 0.0
        return True

    def tick(self, dt):
        if self.pending is None:
            if self.t_in is not None and self.fade_in > 0.0:
                self.t_in += dt
                if self.t_in >= self.fade_in:
                    self.t_in = None
                    self.gain = 1.0
                else:
                    self.gain = self.t_in / self.fade_in
            else:
                self.gain = 1.0
            return None
        self.t += dt
        if self.t >= self.duration:
            self.current = self.pending
            self.pending = None
            self.t = 0.0
            self.t_in = 0.0 if self.fade_in > 0.0 else None
            self.gain = 0.0 if self.fade_in > 0.0 else 1.0
            return self.current
        self.gain = fade_gain(self.t, self.fade_out)
        return None

    @property
    def duration(self):
        return self.fade_out + self.gap

    @duration.setter
    def duration(self, v):
        v = max(0.0, float(v or 0.0))
        cur = self.fade_out + self.gap
        if cur <= 0:
            self.fade_out, self.gap = v, 0.0
        else:
            k = v / cur
            self.fade_out *= k
            self.gap *= k

    @property
    def track(self):
        return self.tracks.get(self.current)
