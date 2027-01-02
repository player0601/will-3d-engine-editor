
DOMAIN_KINDS = (
    ("&dom_action", "dom_act",    "Action / script trigger"),
    ("&dom_act",    "dom_act",    "Action / script trigger"),
    ("&dom_ai",     "dom_ai",     "Enemy spawn / AI area"),
    ("&dom_arena",  "dom_arena",  "Arena encounter (STAGE_n)"),
    ("&dom_clean",  "dom_clean",  "Cleanup volume"),
    ("&dom_kill",   "dom_kill",   "Instant-death volume"),
    ("&dom_msg",    "dom_msg",    "On-screen message"),
    ("&dom_mus",    "dom_mus",    "Music tempo change"),
    ("&dom_secret", "dom_secret", "Secret found"),
    ("&dom_snd",    "dom_snd",    "Ambient sound"),
    ("&dom_tpt",    "dom_tpt",    "Teleport"),
    ("&dom_vis",    "dom_vis",    "Visibility portal"),
)

GENERIC = "domain"
GENERIC_LABEL = "Domain (no type suffix)"

UNCLAIMED = "dom_unclaimed"
UNCLAIMED_LABEL = "Trigger-shaped volume NO system claims"

DEFAULT_COLOURS = {
    "domain":     "#33bbdd",
    "dom_unclaimed": "#7a7f88",
    "dom_act":    "#ffa23a",
    "dom_ai":     "#ff6b4a",
    "dom_arena":  "#ff3d6e",
    "dom_clean":  "#9aa5b1",
    "dom_kill":   "#e02020",
    "dom_msg":    "#ffd166",
    "dom_mus":    "#b06bff",
    "dom_secret": "#f7b733",
    "dom_snd":    "#35d0a0",
    "dom_tpt":    "#4ade80",
    "dom_vis":    "#8a7dff",
}

_ORDERED = tuple(sorted(DOMAIN_KINDS, key=lambda k: -len(k[0])))

KEYS = ((GENERIC,) + tuple(dict.fromkeys(k for _p, k, _l in DOMAIN_KINDS))
        + (UNCLAIMED,))

LABELS = dict([(GENERIC, GENERIC_LABEL), (UNCLAIMED, UNCLAIMED_LABEL)]
              + [(k, l) for _p, k, l in DOMAIN_KINDS])


def kind_of(name):
    n = (name or "").lower()
    for prefix, key, _label in _ORDERED:
        if prefix in n:
            return key
    if "&dom" in n:
        return GENERIC
    return UNCLAIMED


def colour_of(name, theme=None):
    key = kind_of(name)
    if theme is not None:
        c = theme.get(key)
        if c:
            return c
        c = theme.get(GENERIC)
        if c and key == GENERIC:
            return c
    return DEFAULT_COLOURS.get(key, DEFAULT_COLOURS[GENERIC])


def legend(theme=None):
    out = []
    for k in KEYS:
        c = (theme or {}).get(k) or DEFAULT_COLOURS.get(k)
        out.append((k, LABELS.get(k, k), c))
    return out


def counts(doc):
    out = {}
    for o in getattr(doc, "objects", []) or []:
        if not getattr(o, "is_domain", False):
            continue
        k = kind_of(getattr(o, "name", ""))
        out[k] = out.get(k, 0) + 1
    return out


NOTES = {
    "dom_act": (
        "domACT_DOMAIN_LIST. A scriptable trigger: its [DOM_ACTION] sheet "
        "names the object to poke and the command to send when the player "
        "walks in. isActOnce fires it once, nmbLocks makes it wait for that "
        "many unlocks first.\n\n"
        "To put a line of text on screen from one, send SHOW to the message "
        "HUD. Every script can address it by the name \"msg\" -- it is an "
        "engine-side object, not something you place, and no shipped level "
        "contains anything called that:\n\n"
        "    [ON_ACTIVATE]\n"
        "    objName = \"msg\"\n"
        "    cmd     = \"SHOW\"\n"
        "    s1_id   = \"LIN_P_find_key\"\n"
        "    delay   = 1\n\n"
        "lev_1_2_vase_temple's &dom_action_01 is exactly that. s1_id is a "
        "string-table id, not the text; f1_time holds the line up for that "
        "many seconds instead of the usual 1.5. The other route is a "
        "&dom_msg domain, which prints when the player walks in rather than "
        "on a command."),
    "dom_ai": (
        "aiDOMAIN_LIST_SPAWN. An enemy spawner. The [AI_SPAWN] sheet says "
        "what comes out and how many."),
    "dom_arena": (
        "aiaDOMAIN_LIST_ARENA. A staged fight: STAGE_n sections, each a wave "
        "that has to be cleared before the next one starts."),
    "dom_clean": (
        "domCLN_DOMAIN_LIST. Does nothing: the game knows the name and the CLEAN command, but the code behind them "
        "is empty."),
    "dom_kill": (
        "domKILL_DOMAIN_LIST. Kills whatever enters -- pits, lava, crushers. "
        "[DOM_KILL] isNoPlr spares the player and leaves it lethal to NPCs."),
    "dom_msg": (
        "wrMSG_SYSTEM. Puts a line of text on screen the first time the "
        "player walks in, and it is the ONLY domain that can. [DOM_MSG] msg "
        "is a string-table ID, not the text itself: wrDOMAIN_MSG::Enter "
        "@0049E600 looks it up with gsSTRINGS::GetStringId and shows nothing "
        "when the lookup fails, so a literal sentence there is silently "
        "dropped. The same id is then passed to the sound system, so an id "
        "that also names a sound gets its voice-over for free. The line is "
        "up for 1.5 seconds, and nothing appears at all if the player has "
        "subtitles switched off.\n\n"
        "To show a message from a TRIGGER rather than from walking in, do "
        "not use this domain at all -- send SHOW to the message HUD, which "
        "any script can address as \"msg\" without placing anything:\n\n"
        "    [ON_ACTIVATE]\n"
        "    objName = \"msg\"\n"
        "    cmd     = \"SHOW\"\n"
        "    s1_id   = \"LIN_P_find_key\"\n\n"
        "That is how all 43 scripted messages in the shipped levels are "
        "written, on &dom_act domains, on pickups' [ON_COMPLETE] and on "
        "spawners alike."),
    "dom_mus": (
        "gsDOMAIN_LIST_MUS. Changes the music tempo while the player is "
        "inside."),
    "dom_secret": (
        "wrSECRET_SYSTEM, and it is the one domain with nothing to "
        "configure. It does exactly two things and both are automatic.\n\n"
        "wrDOMAIN_SECRET::Init adds 1 to the level's secret TOTAL "
        "(wrSysStat+0x98) the moment the level loads -- so the \"x of y\" on "
        "the end-of-level stats counts these volumes, whether or not anyone "
        "ever finds them.\n\n"
        "Walking in broadcasts message 0x40c, and that shows the string "
        "GAME_MSG_SECRET_FOUND on the HUD (skipped when GameOpt/Subtitles is "
        "off), plays the sound of the same name, sets the fire-once flag so "
        "it can never count twice, and adds 1 to that player's secrets-found "
        "stat. There is no msg key, no text to write and no sheet to fill "
        "in: 23 of the 36 shipped secret volumes carry a plain [DOMAIN] "
        "section and nothing else, and the other 13 carry no script at all. "
        "Put the volume where the secret is and you are done."),
    "dom_snd": (
        "gsDOMAIN_LIST_SND. An ambient sound region. [DOM_SND] fadeTime is "
        "the crossfade at the boundary, in seconds. Locks do nothing here: it "
        "plays whenever the player is inside. For a sound that waits for "
        "something, give it to an actor with [SOUND] action = \"START\"."),
    "dom_tpt": (
        "domTPT_DOMAIN_LIST. A teleport. [TELEPORT] names where it sends "
        "you."),
    "dom_vis": (
        "gsVIS_SYSTEM. A visibility portal: what the renderer may skip while "
        "the camera is on one side of it."),
    GENERIC: (
        "No type suffix, so no system claims it. It loads, it sits in the "
        "scene, and its sheet is parsed and then ignored."),
    UNCLAIMED: (
        "Shaped and flagged exactly like a trigger volume, but the name has "
        "no &dom_ prefix any of the eleven systems test for, so none of them "
        "claims it. Usually an author's marker that was never renamed."),
}


ADD_KINDS = (
    ("&dom_action", "Action / script trigger",
     '[DOMAIN]\nheight = 16\n\n[DOM_ACTION]\nisActive = Yes\nisActOnce = Yes\n\n'
     '[ON_ACTIVATE]\nobjName = "Actor_name"\ncmd = "START"\ns1_name = "OPEN"\n'),
    ("&dom_ai", "Enemy spawn / AI area",
     '[DOMAIN]\nheight = 16\n\n[IACTIVE]\nnmbLocks = 0\n\n[AI_SPAWN]\noppClass = "ai_rat"\n'
     'nSpawn = 3\nnMaxSimultSame = 3\ntimeOppSpawn = .3\ndistrib = "even"\nnKillComplete = 3\n'),
    ("&dom_kill", "Instant-death volume",
     '[DOMAIN]\nheight = 16\n\n[DOM_KILL]\nisNoPlr = 0\n'),
    ("&dom_msg", "On-screen message",
     '[DOMAIN]\nheight = 16\n\n[DOM_MSG]\nmsg = "LIN_P_find_key"\nisShowOnce = Yes\n'),
    ("&dom_snd", "Ambient sound",
     '[DOMAIN]\nheight = 16\n\n[DOM_SND]\nfadeTime = 1\n\n[SOUND_CHN]\nminDist = 15\nmaxDist = 55\n'
     'isRandNext = No\nisRandPos = No\nisDisable3D = Yes\n\n[SOUND]\nname = "ambient_lava_loop"\nisInfLoop = Yes\n'),
    ("&dom_mus", "Music tempo change",
     '[DOMAIN]\nheight = 16\n\n[MUSIC]\ncur = "soft"\nsoft = "indoor_Soft"\nhard = "indoor_Hard"\n'
     'fight = "indoor_Fight"\n'),
    ("&dom_tpt", "Teleport",
     '[DOMAIN]\nheight = 16\n\n[IACTIVE]\nnmbLocks = 0\n\n[TELEPORT]\nanchor = "Actor_anchor"\n'
     'isDelayed = 1\n'),
    ("&dom_secret", "Secret found", '[DOMAIN]\nheight = 6\n'),
    ("&dom_vis", "Visibility portal", '[DOMAIN]\nheight = 16\n\n[DOM_VIS]\nvis = "&dom_vis_01"\n'),
    ("&dom", "Domain (no type)", '[DOMAIN]\nheight = 16\n'),
)


def note(key_or_name):
    if key_or_name in NOTES:
        return NOTES[key_or_name]
    return NOTES.get(kind_of(key_or_name or ""), "")


SUB_MAX = 0x13


def _sheet_value(script, section, key):
    sec = None
    for line in (script or "").splitlines():
        s = line.split("//")[0].strip()
        if s.startswith("["):
            sec = s[1:].split("]")[0].strip().upper()
            continue
        if sec == section.upper() and "=" in s:
            k, v = s.split("=", 1)
            if k.strip().lower() == key.lower():
                return v.strip().strip('"').strip()
    return None


def _sub_dom_names(script):
    out = []
    i = 1
    while True:
        v = _sheet_value(script, "DOMAIN", "subDom%d" % i)
        if v is None:
            break
        out.append(v)
        i += 1
    return out


_SUB_CACHE = {}
_HELD = {"depth": 0, "doc": None, "out": None}


def held(fn):
    import functools

    @functools.wraps(fn)
    def run(*a, **k):
        _HELD["depth"] += 1
        try:
            return fn(*a, **k)
        finally:
            _HELD["depth"] -= 1
            if not _HELD["depth"]:
                _HELD["doc"] = _HELD["out"] = None
    return run


def sub_areas(doc):
    if not _HELD["depth"]:
        return _sub_areas(doc)
    if _HELD["out"] is None or _HELD["doc"] is not doc:
        _HELD["out"] = _sub_areas(doc)
        _HELD["doc"] = doc
    return _HELD["out"]


def _sub_areas(doc):
    objs = list(getattr(doc, "objects", None) or [])
    import os
    src = getattr(doc, "source_path", None)
    try:
        mt = os.stat(src).st_mtime if src else None
    except OSError:
        mt = None
    sig = (id(doc), src, mt, len(objs), hash(tuple((id(o), getattr(o, "name", None),
                                                     getattr(o, "parent_name", None), getattr(o, "raw_off", None),
                                                     len(getattr(o, "script", "") or "")) for o in objs)),
           tuple((id(n), n.name, n.script, n.parent_name) for n in getattr(doc, "nodes", None) or ()))
    hit = _SUB_CACHE.get(id(doc))
    if hit and hit[0] == sig:
        return hit[1]
    T = _tree(doc, objs)
    out = {}
    for me in T.order:
        key = kind_of(T.name.get(me))
        if key in (GENERIC, UNCLAIMED):
            continue
        o = T.obj.get(me) or _Ghost(T.name.get(me), T.script.get(me, ""))
        got = []
        n = 0
        stack = list(reversed(T.kids.get(me, [])))
        while stack and n < SUB_MAX:
            k = stack.pop()
            n += 1
            c = T.obj.get(k)
            if c is not None:
                got.append((c, "child"))
            stack.extend(reversed(T.kids.get(k, [])))
        for nm in _sub_dom_names(getattr(o, "script", "")):
            if n >= SUB_MAX:
                break
            c = T.obj.get(T.find(nm))
            n += 1
            if c is not None and c is not o:
                got.append((c, "subDom"))
        script = getattr(o, "script", "") or ""
        if key == "dom_arena":
            for i in range(1, 6):
                if not any(l.strip().lower().startswith("[stage_%d]" % i) for l in script.splitlines()):
                    break
                mk = _sheet_value(script, "STAGE_%d" % i, "objMarkup")
                m = T.find(mk)
                if m is None:
                    continue
                for k in (T.kids.get(m, []) or [m])[:10]:
                    c = T.obj.get(k)
                    if c is not None:
                        got.append((c, "stage%d:%s" % (i, T.name.get(m, mk))))
        for k2, how in (("navArea", "nav"), ("navBanCross", "navban")):
            c = T.obj.get(T.find(_sheet_value(script, "AI_PROP", k2)))
            if c is not None:
                got.append((c, how))
        for c, how in got:
            out.setdefault(id(c), []).append((o, key, how))
    _SUB_CACHE[id(doc)] = (sig, out)
    return out


_FILE_CACHE = {}


def _file_nodes(path):
    import os
    import struct
    try:
        st = os.stat(path)
    except OSError:
        return None
    sig = (path, st.st_mtime, st.st_size)
    hit = _FILE_CACHE.get(path)
    if hit and hit[0] == sig:
        return hit[1]
    try:
        with open(path, "rb") as fh:
            d = fh.read()
    except OSError:
        return None
    nodes = []

    def chunks(a, e):
        p = a
        while p + 6 <= e:
            t, s = struct.unpack_from("<HI", d, p)
            if s < p + 6 or s > e:
                return
            yield t, p, s
            p = s

    def walk(hdr, e, parent):
        name = ""
        script = ""
        for t, p, s in chunks(hdr + 6, e):
            if t == 0xF4:
                z = d.find(b"\0", p + 6, s)
                name = d[p + 6:z if z >= 0 else s].decode("latin-1")
            elif t == 0xFD:
                script = next((d[q + 6:z].split(b"\0", 1)[0].decode("latin-1") for k, q, z in chunks(p + 6, s)
                               if k == 0x1BA), "")
        me = len(nodes)
        nodes.append((hdr, name, parent, script))
        for t, p, s in chunks(hdr + 6, e):
            if t == 0xF0:
                walk(p, s, me)

    import sys
    old = sys.getrecursionlimit()
    sys.setrecursionlimit(max(old, 5000))
    try:
        for t, p, s in chunks(0, len(d)):
            if t == 0xF0:
                walk(p, s, None)
    finally:
        sys.setrecursionlimit(old)
    _FILE_CACHE.clear()
    _FILE_CACHE[path] = (sig, nodes)
    return nodes


class _Ghost:
    def __init__(self, name, script):
        self.name = name
        self.script = script


class _Tree:
    def __init__(self):
        self.kids = {}
        self.obj = {}
        self.name = {}
        self.order = []
        self.script = {}
        self._of = {}

    def key_of(self, o):
        return self._of.get(id(o), ("o", id(o)))

    def find(self, nm):
        if not nm:
            return None
        n = nm.lower()
        for k in self.order:
            if (self.name.get(k) or "").lower() == n:
                return k
        return None


def _tree(doc, objs):
    T = _Tree()
    by_off = {}
    for o in objs:
        off = getattr(o, "raw_off", None)
        if off is not None and getattr(o, "raw_bytes", None):
            by_off.setdefault(off, o)
    for o in objs:
        if getattr(o, "raw_off", 0) and getattr(o, "edited", False):
            by_off.setdefault(o.raw_off, o)
    mine = list(getattr(doc, "nodes", None) or ())
    at = {n.raw_off: n for n in mine if n.raw_off}
    gone = set(getattr(doc, "node_offs", ())) - set(at)
    nodes = _file_nodes(getattr(doc, "source_path", None) or "") if getattr(doc, "source_path", None) else None
    placed = set()
    if nodes:
        for i, (hdr, name, parent, script) in enumerate(nodes):
            k = ("n", i)
            if hdr in at or hdr in gone:
                name, script = (at[hdr].name, at[hdr].script) if hdr in at else ("group", "")
            T.script[k] = script
            o = by_off.get(hdr)
            if o is not None and (o.name or "") != name:
                o = None
            T.order.append(k)
            T.name[k] = o.name if o is not None else name
            if o is not None:
                T.obj[k] = o
                T._of[id(o)] = k
                placed.add(id(o))
            T.kids.setdefault(("n", parent) if parent is not None else None, []).append(k)
    for n in mine:
        if not n.raw_off:
            k = ("g", id(n))
            T.order.append(k)
            T.name[k], T.script[k] = n.name, n.script
    for o in objs:
        if id(o) in placed:
            continue
        k = ("o", id(o))
        T.order.append(k)
        T.name[k] = o.name
        T.obj[k] = o
        T._of[id(o)] = k
    for o in objs:
        if id(o) in placed:
            continue
        p = T.find(getattr(o, "parent_name", None))
        T.kids.setdefault(p, []).append(("o", id(o)))
    for n in mine:
        if not n.raw_off and n.parent_name:
            T.kids.setdefault(T.find(n.parent_name), []).append(("g", id(n)))
    return T


def owners_of(doc, o):
    return sub_areas(doc).get(id(o), [])


def sub_role(doc, o):
    own = owners_of(doc, o)
    if not own:
        return None
    lines = []
    for d, key, how in own:
        via = ("a child of it" if how == "child"
               else "named in its [DOMAIN] subDomN")
        if how.startswith("stage"):
            st, mk = how[5:].split(":", 1)
            lines.append("Stage %s floor area of the arena %s (a child of %s, which its [STAGE_%s] "
                         "objMarkup names): the arena uses it to tell which floor the player and "
                         "each enemy are on." % (st, d.name, mk, st))
            continue
        if how in ("nav", "navban"):
            lines.append(("Walking area for the enemies of %s ([AI_PROP] navArea): they keep inside it."
                          if how == "nav" else
                          "No-go area for the enemies of %s ([AI_PROP] navBanCross): they do not cross it.")
                         % d.name)
            continue
        if key == "dom_ai":
            what = (_sheet_value(getattr(d, "script", ""), "AI_SPAWN", "oppClass")
                    or _sheet_value(getattr(d, "script", ""), "AI_SPAWN", "oppName") or "enemies")
            lines.append("Spawn area of %s (%s): %s appear in here while the player is inside %s."
                         % (d.name, via, what, d.name))
        elif key == "dom_arena":
            lines.append("Spawn area of the arena %s (%s): its STAGE waves appear in here."
                         % (d.name, via))
        else:
            lines.append("Sub-area of %s (%s): part of that %s's volume."
                         % (d.name, via, LABELS.get(key, key).lower()))
    return "\n".join(lines)


def kind_in(doc, o):
    own = owners_of(doc, o) if kind_of(getattr(o, "name", "")) in (UNCLAIMED, GENERIC) else []
    return own[0][1] if own else kind_of(getattr(o, "name", ""))


def is_area(doc, o):
    if doc is None or getattr(o, "is_domain", False):
        return False
    try:
        return id(o) in sub_areas(doc)
    except Exception:
        return False


NOTES["dom_sub"] = (
    "Every domain takes its child objects (the whole branch under it, up to 19) and the objects "
    "its [DOMAIN] subDom1, subDom2 ... name as its sub-areas (gsDOMAIN::Init). An enemy spawner "
    "puts its enemies inside those sub-areas, so a plain 'poly24' under &dom_ai_skelhorse is "
    "where the skeletons appear. With no sub-areas a spawner uses its own volume.\n\n"
    "An arena's [STAGE_n] objMarkup names an object whose children (up to 10) are that stage's "
    "floor areas, and a spawner's [AI_PROP] navArea / navBanCross name the area its enemies walk "
    "in and the one they must not cross. All of these work whatever the object is called.")
