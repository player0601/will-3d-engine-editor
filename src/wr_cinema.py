
from wr_sheets import tpl_sheets
import struct

TAG_CAMERA = b"\xAC\x03"
TAG_CAM_MATRIX = b"\xAD\x03"
TAG_CAM_FOV = b"\xAE\x03"
TAG_CAM_EYE = b"\xB1\x03"
TAG_CAM_TARGET = b"\xB2\x03"

CHANNEL_COMPS = {2: 3, 3: 3, 7: 4}

DEFAULT_FOV = 60.0

ACTION_PREFIXES = {
    "fade": ("cinACN_FADE", "fade the screen; fade_FrameLen frames, "
                            "fade_IsOut yes/no"),
    "camera_cut": ("cinACN_CAMERA_CUT", "hard cut to a new camera position"),
    "music": ("cinACN_MUSIC", "music track (the game ignores this one; use a sound)"),
    "command": ("entity command", "send cmd to objName, with b1_/s1_ args"),
    "sound": ("cinACN_SOUND", "play a sound"),
    "create": ("cinACN_CREATE_ENT", "make an actor: Actor, ClassName, TplName"),
    "destroy": ("cinACN_DESTROY_ENT", "take an actor away: Actor"),
    "animate": ("cinACN_ANIMATE", "play an animation: Actor, SeqName"),
    "constraint": ("cinACN_CONSTRAINT", "fasten one actor to another: Actor, ActorTo, ObjTo"),
    "sActor": ("cinACN_CREATE_ENT", "spawn sActor of sClassName from sTplName"),
}


def _u32(d, o):
    return struct.unpack_from("<I", d, o)[0]


def _chunk_children(data, start, end):
    out = []
    p = start
    n = len(data)
    while p + 6 <= end and p + 6 <= n:
        tag = data[p:p + 2]
        ce = _u32(data, p + 2)
        if ce <= p + 6 or ce > end:
            break
        out.append((tag, p + 6, ce))
        p = ce
    return out


def _read_track(data, start, end):
    if start + 8 > end:
        return []
    chan = _u32(data, start)
    count = _u32(data, start + 4)
    comps = CHANNEL_COMPS.get(chan)
    if not comps or not count or count > 200000:
        return []
    stride = 4 + 4 * comps
    if start + 8 + count * stride > end + 4:
        return []
    out = []
    p = start + 8
    fmt = "<%df" % comps
    for _ in range(count):
        if p + stride > len(data):
            break
        frame = struct.unpack_from("<f", data, p)[0]
        out.append((frame, struct.unpack_from(fmt, data, p + 4)))
        p += stride
    return out


def find_camera_chunk(data):
    p = 0
    n = len(data)
    while True:
        q = data.find(TAG_CAMERA, p)
        if q == -1:
            return None
        p = q + 2
        if q + 6 > n:
            continue
        end = _u32(data, q + 2)
        if not (q + 6 < end <= n) or end - q - 6 < 70:
            continue
        kids = _chunk_children(data, q + 6, end)
        if kids and kids[0][0] == TAG_CAM_MATRIX and kids[0][2] - kids[0][1] == 64:
            return q, end


class CameraPath(object):

    __slots__ = ("matrix", "fov", "eye", "target", "offset", "end")

    def __init__(self):
        self.matrix = [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]
        self.fov = DEFAULT_FOV
        self.eye = []
        self.target = []
        self.offset = None
        self.end = None

    def frame_range(self):
        fs = [k[0] for k in self.eye] + [k[0] for k in self.target]
        return (min(fs), max(fs)) if fs else (0.0, 0.0)

    def __bool__(self):
        return bool(self.eye)

    __nonzero__ = __bool__

    def sample(self, frame):
        e = _sample_vec(self.eye, frame)
        t = _sample_vec(self.target, frame)
        if e is None:
            return None
        if t is None:
            t = (e[0], e[1], e[2] - 1.0)
        return e, t


def _sample_vec(keys, frame):
    if not keys:
        return None
    if frame <= keys[0][0]:
        return keys[0][1]
    if frame >= keys[-1][0]:
        return keys[-1][1]
    lo = 0
    hi = len(keys) - 1
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if keys[mid][0] <= frame:
            lo = mid
        else:
            hi = mid
    f0, v0 = keys[lo]
    f1, v1 = keys[lo + 1]
    span = f1 - f0
    if span <= 1e-9:
        return v0
    t = (frame - f0) / span
    return tuple(v0[i] + (v1[i] - v0[i]) * t for i in range(len(v0)))


def read_camera_path(data):
    found = find_camera_chunk(data)
    if not found:
        return None
    start, end = found
    path = CameraPath()
    path.offset, path.end = start, end
    for tag, ps, ce in _chunk_children(data, start + 6, end):
        if tag == TAG_CAM_MATRIX and ce - ps >= 64:
            path.matrix = list(struct.unpack_from("<16f", data, ps))
        elif tag == TAG_CAM_FOV and ce - ps >= 4:
            path.fov = struct.unpack_from("<f", data, ps)[0]
        elif tag == TAG_CAM_EYE:
            path.eye = _read_track(data, ps, ce)
        elif tag == TAG_CAM_TARGET:
            path.target = _read_track(data, ps, ce)
    return path if path.eye else None


def frame_actions(script):
    out = []
    cur = None
    for raw in (script or "").splitlines():
        line = raw.strip()
        if not line or line.startswith(";"):
            continue
        if line.startswith("[") and line.endswith("]"):
            name = line[1:-1].strip()
            cur = None
            if name.upper().startswith("FRAME_"):
                try:
                    cur = float(name[6:])
                except ValueError:
                    cur = None
                if cur is not None:
                    out.append((cur, []))
            continue
        if cur is None or "=" not in line or not out:
            continue
        k, v = line.split("=", 1)
        out[-1][1].append((k.strip(), v.strip()))
    out.sort(key=lambda t: t[0])
    return out


def describe_action(key):
    k = (key or "").strip()
    base = k.split("_")[0]
    for prefix, (cls, why) in ACTION_PREFIXES.items():
        if k.startswith(prefix) or base == prefix:
            return "%s -- %s" % (cls, why)
    return ""


class Cinematic(object):

    __slots__ = ("name", "tpl", "start", "end", "duration_ms", "actions",
                 "script")

    def __init__(self, name, tpl, start, end, duration_ms, actions, script):
        self.name = name
        self.tpl = tpl
        self.start = start
        self.end = end
        self.duration_ms = duration_ms
        self.actions = actions
        self.script = script

    @property
    def frames(self):
        return max(0.0, self.end - self.start)

    def fps(self):
        if self.duration_ms <= 0 or self.frames <= 0:
            return 30.0
        return self.frames / (self.duration_ms / 1000.0)


def cinematics(doc, data=None):
    out = []
    scripts = tpl_sheets(doc)
    seqs = {}
    if data:
        try:
            import wr_keyframe as KF
            for nm, cls, s, e in KF.template_blocks(data):
                if (cls or "").strip().lower() != "cinema":
                    continue
                an = KF.read_animation(data, s, e)
                if an and an.sequences:
                    q = an.sequences[0]
                    seqs[nm] = (q.start, q.end, q.duration_ms)
        except Exception:
            seqs = {}
    seen = set()
    for sn in (getattr(doc, "snias", None) or []):
        if (getattr(sn, "cls", "") or "").strip().lower() != "cinema":
            continue
        tpl = (getattr(sn, "tpl", "") or getattr(sn, "name", "") or "")
        if tpl in seen:
            continue
        seen.add(tpl)
        script = scripts.get(tpl, "")
        acts = frame_actions(script)
        if tpl in seqs:
            s, e, dur = seqs[tpl]
        elif acts:
            s, e, dur = acts[0][0], acts[-1][0], 0.0
        else:
            continue
        out.append(Cinematic(getattr(sn, "name", tpl), tpl,
                             float(s), float(e), float(dur), acts, script))
    out.sort(key=lambda c: c.start)
    return out


def reference_lines():
    L = []
    L.append("cinema  (cinDATA_ENTITY, cinSYSTEM -- gs_shared/cinema.cpp)")
    L.append("")
    L.append("  A cutscene has no geometry and no node animation of its own.")
    L.append("  Its three parts live apart:")
    L.append("")
    L.append("    the PATH     one 03AC chunk on the LEVEL, shared by every")
    L.append("                 cutscene in it -- 03AD base matrix, 03AE fov,")
    L.append("                 03B1 eye spline, 03B2 look-at spline.")
    L.append("    the SPAN     the template's animation sequence: start and")
    L.append("                 end FRAME plus a duration in ms, so the frame")
    L.append("                 rate is per-cutscene (90 frames / 5000 ms = 18).")
    L.append("    the SCRIPT   [FRAME_<n>] sections on the template, one per")
    L.append("                 frame at which something fires.")
    L.append("")
    L.append("  [CINEMA]")
    L.append("    nmbLocks     int    locks before the cutscene may play")
    L.append("")
    L.append("  [FRAME_<n>] action keys, each repeatable with a _<i> suffix:")
    for prefix, (cls, why) in sorted(ACTION_PREFIXES.items()):
        L.append("    %-12s %-22s %s" % (prefix + "_", cls, why))
    return L


def build_camera_path(eye_keys, target_keys, fov=DEFAULT_FOV, matrix=None,
                      W=None):
    if W is None:
        import obj_to_lg as W
    m = list(matrix or [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0])
    ch = W.Chunk(TAG_CAMERA)
    ch.add(W.Chunk(TAG_CAM_MATRIX, struct.pack("<16f", *m[:16])))
    ch.add(W.Chunk(TAG_CAM_FOV, struct.pack("<f", float(fov))))
    ch.add(W.Chunk(TAG_CAM_EYE, _track_payload(eye_keys)))
    ch.add(W.Chunk(TAG_CAM_TARGET, _track_payload(target_keys)))
    ch.add(W.Chunk(b"\x01\x00"))
    return ch


def _track_payload(keys):
    out = [struct.pack("<II", 2, len(keys))]
    for frame, v in keys:
        out.append(struct.pack("<ffff", float(frame),
                               float(v[0]), float(v[1]), float(v[2])))
    return b"".join(out)


def orbit_path(centre, radius, height, frames, turns=1.0, start=0.0):
    import math
    cx, cy, cz = centre
    eye, tgt = [], []
    n = max(1, int(frames))
    for i in range(n + 1):
        t = i / float(n)
        a = 2.0 * math.pi * turns * t
        f = start + i
        eye.append((f, (cx + radius * math.cos(a), cy + height,
                        cz + radius * math.sin(a))))
        tgt.append((f, (cx, cy, cz)))
    return eye, tgt


def build_cinematic_template(name, start, end, duration_ms, actions=None,
                             nmb_locks=1, W=None, AL=None):
    if W is None:
        import obj_to_lg as W
    import wr_keyframe as KF

    anim = KF.ActorAnimation(name)
    anim.add_sequence("ANIM", float(start), float(end), float(duration_ms))
                                                                         
                                                                             
                                                                          
                                                                            
                                                                           
                                      
    KF.set_bvols_from_bounds(anim, ((-1.0, -1.0, -1.0), (1.0, 1.0, 1.0)))

    tpl = W.Chunk(b"\xE4\x02")
    tpl.add(W.Chunk(b"\xE5\x02", _tpl_header(name)))
    tpl.add(_cin_nodes(name, W))
    tpl.add(W.Chunk(b"\x01\x00"))
    tpl.add(W.Chunk(b"\xEE\x02", struct.pack("<I", 0)))
    tpl.add(W.Chunk(b"\xE8\x02", struct.pack("<I", 0)))
    tpl.add(KF.build_seq_list(anim, W))
    tpl.add(W.Chunk(b"\x01\x00"))
    bl = KF.build_bvol_list(anim, W)
    if bl is not None:
        tpl.add(bl)
    tpl.add(W.Chunk(b"\xBA\x01",
                    cinematic_script(nmb_locks, actions).encode("latin1",
                                                                "ignore")
                    + b"\x00"))
    tpl.add(W.Chunk(b"\x1D\x02", struct.pack("<I", 0)))
    tpl.add(W.Chunk(b"\x01\x00"))
    return tpl


def _tpl_header(name):
    return (b"LPTA" + name.encode("latin1", "ignore") + b"\x00"
            + b"cinema\x00")


def _cin_nodes(name, W):
    ident = struct.pack("<16f", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)

    def node(nm, nid, kid=None):
        n = W.Chunk(b"\xF0\x00")
        n.add(W.Chunk(b"\xF4\x00", nm.encode("latin1", "ignore") + b"\x00"))
        n.add(W.Chunk(b"\xF6\x00", struct.pack("<H", nid)))
        n.add(W.Chunk(b"\xF7\x00", struct.pack("<I", 0)))
        n.add(W.Chunk(b"\xFC\x00", struct.pack("<I", 0)))
        n.add(W.Chunk(b"\xF9\x00", ident))
        n.add(W.Chunk(b"\xFA\x00", struct.pack("<I", 0xFFFFFFFF)))
        n.add(W.Chunk(b"\xFB\x00", struct.pack("<I", 0xFFFFFFFF)))
        if kid is not None:
            n.add(kid)
                                                                          
                                                                       
                                                                          
            n.add(W.Chunk(b"\x01\x00"))
        return n

    return node("root", 0, node("SecondObj", 1, node("ThirdObj", 2,
                                                     node(name, 3))))


def cinematic_script(nmb_locks=1, actions=None):
    out = ["[CINEMA]", "nmbLocks = %d" % int(nmb_locks), ""]
    for frame, keys in sorted(actions or [], key=lambda t: t[0]):
        out.append("[FRAME_%g]" % frame)
        for k, v in keys:
            out.append("%s = %s" % (k, v))
        out.append("")
    return "\r\n".join(out)


def default_actions(start, end, fade_in=5, fade_out=2):
    return [
        (float(start), [("fade_FrameLen", "0"), ("fade_IsOut", "Yes")]),
        (float(start) + 1, [("fade_FrameLen", str(fade_in)),
                            ("fade_IsOut", "No")]),
        (float(end), [("fade_FrameLen", str(fade_out)),
                      ("fade_IsOut", "Yes")]),
    ]


def add_cinematic(doc, name=None, centre=None, radius=None, frames=60,
                  duration_ms=2500.0, nmb_locks=1, actions=None,
                  trigger_name=None, W=None):
    if W is None:
        import obj_to_lg as W
    name = name or _unique_cinema_name(doc)

    if centre is None or radius is None:
        lo, hi = _doc_bounds(doc)
        centre = centre or tuple((lo[i] + hi[i]) / 2.0 for i in range(3))
        span = max(hi[i] - lo[i] for i in range(3)) or 100.0
        radius = radius if radius is not None else span * 0.35

    made_path = False
    src = getattr(doc, "_source_bytes", None)
    have = bool(src and read_camera_path(src)) or\
        getattr(doc, "camera_chunk", None) is not None
    start, end = 0.0, float(frames)
    if not have:
        eye, tgt = orbit_path(centre, radius, radius * 0.4, frames)
        doc.camera_chunk = build_camera_path(eye, tgt, W=W)
        made_path = True
    else:
        path = read_camera_path(src) if src else None
        if path:
            lo_f, hi_f = path.frame_range()
            start, end = lo_f, min(hi_f, lo_f + frames)

    if actions is None:
        actions = default_actions(start, end)
    tpl = build_cinematic_template(name, start, end, duration_ms,
                                   actions, nmb_locks, W=W)
    doc.pending_tpl_chunks = list(
        getattr(doc, "pending_tpl_chunks", None) or []) + [tpl]

    sn = doc.add_snia(name, centre[0], centre[1], centre[2],
                      tpl=name, cls="cinema")
    doc.dirty = True
    return sn, tpl, made_path


def _unique_cinema_name(doc):
    have = {(getattr(s, "name", "") or "") for s in (doc.snias or [])}
    have |= set((tpl_sheets(doc)).keys())
    i = 1
    while ("Actor_cinematic_%d" % i) in have:
        i += 1
    return "Actor_cinematic_%d" % i


def _doc_bounds(doc):
    pts = [v for o in (doc.objects or []) for v in (o.verts or [])]
    if not pts:
        return (0.0, 0.0, 0.0), (100.0, 100.0, 100.0)
    lo = tuple(min(p[i] for p in pts) for i in range(3))
    hi = tuple(max(p[i] for p in pts) for i in range(3))
    return lo, hi


def unlock_script(cinematic_name, existing=""):
    text = (existing or "").rstrip()
    used = set()
    for line in text.splitlines():
        t = line.strip()
        if t.startswith("[ON_COMPLETE") and t.endswith("]"):
            body = t[1:-1]
            used.add(body[len("ON_COMPLETE"):].lstrip("_") or "0")
    sec = "ON_COMPLETE"
    if "0" in used:
        i = 1
        while str(i) in used:
            i += 1
        sec = "ON_COMPLETE_%d" % i
    add = ["[%s]" % sec,
           'objName="%s"' % cinematic_name,
           'cmd="UNLOCK"']
    return (text + ("\r\n\r\n" if text else "") + "\r\n".join(add) + "\r\n")
