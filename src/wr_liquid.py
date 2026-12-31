
TAG_FOG = "&fog"
TAG_CAUST = "&caust"

from wr_sheets import tpl_sheets
import math

ROLE_SURFACE = "surface"
ROLE_FOG = "fog"
ROLE_CAUST = "caust"

LIQUID_CLASSES = ("water", "lava")

FOG_DEFAULTS = {
    "color": (255.0, 255.0, 255.0, 255.0),
    "depth": 5.0,
    "nearintensity": 0.0,
    "farintensity": 0.8,
    "fardist": 8.0,
    "gamma": 1.0,
    "isground": False,
    "isapplynoise": False,
    "freqxz": 0.25,
    "freqtime": 1.5,
    "noisepercent": 0.3,
    "windspeed": 0.5,
    "farnoisescale": 0.0,
}

FOG_KEYS = {
    "color": ("color", "haze colour, R,G,B[,A] 0-255"),
    "depth": ("float", "how far below the volume the fog reaches"),
    "nearIntensity": ("float", "fog strength at zero distance"),
    "farIntensity": ("float", "fog strength at farDist and beyond"),
    "farDist": ("float", "distance over which near->far is reached"),
    "gamma": ("float", "exponent on the normalised distance"),
    "isGround": ("bool", "measure distance travelled inside the slab"),
    "isApplyNoise": ("bool", "modulate the result with m3dNoise"),
    "freqXZ": ("float", "noise frequency in XZ"),
    "freqTime": ("float", "noise frequency in time"),
    "noisePercent": ("float", "how much of the result the noise drives"),
    "windSpeed": ("float", "noise scroll speed"),
    "farNoiseScale": ("float", "noise scale at distance"),
}

WATER_KEYS = {
    "maxAmp": ("float", "wave amplitude"),
    "freqXZ": ("float", "wave frequency in XZ"),
    "freqTime": ("float", "wave frequency in time"),
    "maxDistUpdate": ("float", "stop animating beyond this distance"),
    "maxAmpUV": ("float", "UV distortion amplitude"),
    "freqXZUV": ("float", "UV distortion frequency in XZ"),
    "freqTimeUV": ("float", "UV distortion frequency in time"),
}

LAVA_KEYS = {
    "nameEmitter": ("str", "name of the domain the blobs erupt from"),
    "speedY": ("float", "blob launch speed"),
    "speedYDisp": ("float", "launch speed spread"),
    "speedXZ": ("float", "sideways speed"),
    "count": ("int", "blobs per burst"),
    "countDisp": ("int", "blobs-per-burst spread"),
    "time": ("float", "seconds between bursts"),
}


def node_role(name):
    n = name or ""
    if TAG_FOG in n:
        return ROLE_FOG
    if TAG_CAUST in n:
        return ROLE_CAUST
    return ROLE_SURFACE


def is_liquid_class(cls):
    return (cls or "").strip().lower() in LIQUID_CLASSES


def _sections(script):
    out, cur = {}, None
    for raw in (script or "").splitlines():
        line = raw.strip()
        if not line or line.startswith(";"):
            continue
        if line.startswith("[") and line.endswith("]"):
            cur = line[1:-1].strip().lower()
            out.setdefault(cur, {})
            continue
        if cur is None or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[cur][k.strip().lower()] = v.strip()
    return out


def _as_float(text, default):
    s = (text or "").strip().strip('"')
    buf = ""
    for ch in s:
        if ch.isdigit() or ch in "+-.eE":
            buf += ch
        else:
            break
    try:
        return float(buf)
    except ValueError:
        return default


def _as_bool(text, default):
    s = (text or "").strip().strip('"')
    if not s:
        return default
    head = ""
    for ch in s:
        if ch.isdigit() or ch in "+-":
            head += ch
        else:
            break
    if head not in ("", "+", "-"):
        try:
            return int(head) != 0
        except ValueError:
            pass
    return s[:3].lower() == "yes"


def _as_color(text, default):
    parts = [p.strip() for p in (text or "").replace('"', "").split(",")]
    vals = []
    for p in parts[:4]:
        vals.append(_as_float(p, 0.0))
    if not vals:
        return default
    while len(vals) < 3:
        vals.append(vals[-1])
    if len(vals) < 4:
        vals.append(255.0)
    return tuple(vals)


def _fog_section(script):
    secs = _sections(script)
    if "fog" in secs:
        return secs["fog"]
    for name, sec in secs.items():
        if not name.startswith("pte_shader"):
            continue
        if (sec.get("type", "").strip().strip('"').lower()) == "fog":
            return sec
    return None


def fog_params(script):
    sec = _fog_section(script)
    if sec is None:
        return None
    out = dict(FOG_DEFAULTS)
    for key, (kind, _why) in FOG_KEYS.items():
        lk = key.lower()
        if lk not in sec:
            continue
        raw = sec[lk]
        if kind == "color":
            out[lk] = _as_color(raw, FOG_DEFAULTS[lk])
        elif kind == "bool":
            out[lk] = _as_bool(raw, FOG_DEFAULTS[lk])
        else:
            out[lk] = _as_float(raw, FOG_DEFAULTS[lk])
    return out


def fog_factor(dist, p):
    far = p.get("fardist", 8.0)
    near_i = p.get("nearintensity", 0.0)
    far_i = p.get("farintensity", 0.8)
    g = p.get("gamma", 1.0)
    if far <= 0.0:
        return far_i
    t = dist / far
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    if g != 1.0:
        try:
            t = t ** g
        except (ValueError, OverflowError):
            pass
    return near_i + (far_i - near_i) * t


def fog_rgb(p):
    c = p.get("color", FOG_DEFAULTS["color"])
    return tuple(max(0.0, min(1.0, float(v) / 255.0)) for v in c[:3])


def fog_alpha(p):
    c = p.get("color", FOG_DEFAULTS["color"])
    if len(c) < 4:
        return 1.0
    return max(0.0, min(1.0, float(c[3]) / 255.0))


def classify_actor_meshes(doc):
    meshes = getattr(doc, "actor_meshes", None) or []
    for am in meshes:
        am.role = None
        am.fog = None
    liquid = set()
    for sn in (getattr(doc, "snias", None) or []):
        if is_liquid_class(getattr(sn, "cls", "")):
            tpl = (getattr(sn, "tpl", "") or getattr(sn, "name", "") or "")
            if tpl:
                liquid.add(tpl)
            nm = getattr(sn, "name", "") or ""
            if nm:
                liquid.add(nm)
    if not liquid:
        return 0, 0, 0
    scripts = tpl_sheets(doc)
    n_fog = n_caust = n_surf = 0
    for am in meshes:
        if am.actor not in liquid:
            continue
        role = node_role(am.node)
        am.role = role
        am.fog = (fog_params(getattr(am, "node_script", "") or "")
                  or fog_params(scripts.get(am.actor, "")))
        if role == ROLE_FOG:
            n_fog += 1
        elif role == ROLE_CAUST:
            n_caust += 1
        else:
            n_surf += 1
    return n_fog, n_caust, n_surf


def fog_volumes(doc):
    out = []
    by_actor = {}
    for am in (getattr(doc, "actor_meshes", None) or []):
        if getattr(am, "role", None) is None:
            continue
        by_actor.setdefault(am.actor, []).append(am)
    for actor, meshes in by_actor.items():
        p = None
        for am in meshes:
            if am.fog:
                p = am.fog
                break
        if not p:
            continue
        vols = [am for am in meshes if am.role == ROLE_FOG]
        if not vols:
            vols = [am for am in meshes if am.role == ROLE_SURFACE]
        for am in vols:
            if not am.verts:
                continue
            top = max(v[1] for v in am.verts)
            out.append({
                "actor": actor,
                "mesh": am,
                "params": p,
                "rgb": fog_rgb(p),
                "alpha": fog_alpha(p),
                "top_y": top,
                "floor_y": top - p.get("depth", 5.0),
            })
    return out


def reference_lines():
    L = []
    L.append("water / lava  (waterLIQUID, waterLAVA -- gs_shared/water.cpp)")
    L.append("")
    L.append("  A liquid SNIA's template holds nodes of three kinds, sorted by")
    L.append("  name with strstr (case-sensitive) at init:")
    L.append("")
    L.append("    ...&fog...     a ground-fog VOLUME. Never drawn. Handed to a")
    L.append("                   pteFOG_GROUND shader as its domain.")
    L.append("    ...&caust...   caustics. Dropped entirely at load.")
    L.append("    anything else  a liquid SURFACE, animated from [WATER].")
    L.append("")
    L.append("  A template with a [FOG] section but no &fog node fogs its own")
    L.append("  surface nodes instead.")
    L.append("")
    L.append("  [FOG] -- pteFOG_GROUND::InitLevel")
    for k, (kind, why) in FOG_KEYS.items():
        d = FOG_DEFAULTS[k.lower()]
        L.append("    %-14s %-6s default %-18s %s" % (k, kind, d, why))
    L.append("")
    L.append("  [WATER] -- waterLIQUID::InitObj")
    for k, (kind, why) in WATER_KEYS.items():
        L.append("    %-14s %-6s %s" % (k, kind, why))
    L.append("")
    L.append("  [LAVA] -- wrsfxLAVA")
    for k, (kind, why) in LAVA_KEYS.items():
        L.append("    %-14s %-6s %s" % (k, kind, why))
    return L


WATER_ANIM_DEFAULTS = {
    "maxamp": 0.0, "freqxz": 1.0, "freqtime": 1.0, "maxdistupdate": 60.0,
    "fixdistance": 1.0, "maxampuv": 0.0, "freqxzuv": 1.0, "freqtimeuv": 1.0,
    "scrollusspeedbase": 0.0, "scrolluspeedbase": 0.0,
    "scrollvspeedbase": 0.0, "scrolluspeeddet": 0.0, "scrollvspeeddet": 0.0,
    "texanimtimebase": 2.0, "texanimtimedet": 2.0,
}

_ANIM_CACHE = {}


def surface_anim(doc, am):
    key = (id(am), id(doc))
    hit = _ANIM_CACHE.get(key)
    if hit is not None:
        return hit or None
    if getattr(am, "role", None) != ROLE_SURFACE:
        _ANIM_CACHE[key] = False
        return None
    scripts = tpl_sheets(doc)
    sec = dict(_sections(scripts.get(am.actor, "")).get("water") or {})
    sec.update(_sections(getattr(am, "node_script", "") or "").get("water")
               or {})
    p = {}
    for k, d in WATER_ANIM_DEFAULTS.items():
        p[k] = _as_float(sec.get(k), d)
    p["isfixboundary"] = _as_bool(sec.get("isfixboundary"), True)
    p["isadditivedet"] = _as_bool(sec.get("isadditivedet"), True)
    for pas in ("base", "det"):
        n = int(_as_float(sec.get("ntex" + pas), 0))
        nm = (sec.get("nametex" + pas) or "").strip().strip('"')
        p["tex_" + pas] = ([("%s_%d" % (nm, i)) for i in range(n)]
                           if (n > 0 and nm) else [])
    moves = (p["maxamp"] > 1e-4 or p["maxampuv"] > 1e-4
             or any(abs(p[k]) > 1e-6 for k in (
                 "scrolluspeedbase", "scrollvspeedbase",
                 "scrolluspeeddet", "scrollvspeeddet"))
             or p["tex_base"] or p["tex_det"])
    if len(_ANIM_CACHE) > 4096:
        _ANIM_CACHE.clear()
    _ANIM_CACHE[key] = p if moves else False
    return p if moves else None


_WEIGHT_CACHE = {}


def rim_weights(am, fix_distance=1.0):
    key = (id(am), len(am.verts), round(float(fix_distance), 4))
    hit = _WEIGHT_CACHE.get(key)
    if hit is not None:
        return hit
    import heapq
    vs = getattr(am, "local_verts", None) or am.verts
    n = len(vs)
    edges = {}
    adj = [[] for _ in range(n)]
    for f in am.faces:
        tri = f[:3]
        for a, b in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])):
            if a >= n or b >= n:
                continue
            k = (a, b) if a < b else (b, a)
            edges[k] = edges.get(k, 0) + 1
    for (a, b) in edges:
        d = math.sqrt(sum((vs[a][i] - vs[b][i]) ** 2 for i in range(3)))
        adj[a].append((b, d))
        adj[b].append((a, d))
    dist = [float("inf")] * n
    heap = []
    for (a, b), c in edges.items():
        if c == 1:
            for v in (a, b):
                if dist[v] != 0.0:
                    dist[v] = 0.0
                    heap.append((0.0, v))
    heapq.heapify(heap)
    while heap:
        d, v = heapq.heappop(heap)
        if d > dist[v]:
            continue
        for w, L in adj[v]:
            nd = d + L
            if nd < dist[w]:
                dist[w] = nd
                heapq.heappush(heap, (nd, w))
    fd = float(fix_distance)
    if abs(fd) < 1e-9:
        out = [1.0] * n
    else:
        out = []
        for d in dist:
            if d == float("inf"):
                out.append(1.0)
                continue
            w = d / abs(fd)
            w = max(0.0, min(1.0, w))
            out.append(1.0 - w if fd < 0 else w)
    if len(_WEIGHT_CACHE) > 1024:
        _WEIGHT_CACHE.clear()
    _WEIGHT_CACHE[key] = out
    return out


def seq_texture(names, period, t):
    if not names:
        return None
    per = period if period > 1e-6 else 2.0
    x = (t % per) / per
    return names[min(len(names) - 1, int(x * len(names)))]
