from wr_sheets import tpl_sheets



DOMAIN_CLAIMS = (
    ("&dom_snd",    "gsDOMAIN_LIST_SND",    "ambient sound"),
    ("&dom_mus",    "gsDOMAIN_LIST_MUS",    "music tempo"),
    ("&dom_vis",    "gsVIS_SYSTEM",         "visibility portal"),
    ("&dom_arena",  "aiaDOMAIN_LIST_ARENA", "arena encounter"),
    ("&dom_ai",     "aiDOMAIN_LIST_SPAWN",  "enemy spawner"),
    ("&dom_act",    "domACT_DOMAIN_LIST",   "action / script trigger"),
    ("&dom_clean",  "domCLN_DOMAIN_LIST",   "cleanup"),
    ("&dom_tpt",    "domTPT_DOMAIN_LIST",   "teleport"),
    ("&dom_kill",   "domKILL_DOMAIN_LIST",  "instant death"),
    ("&dom_msg",    "wrMSG_SYSTEM",         "on-screen message"),
    ("&dom_secret", "wrSECRET_SYSTEM",      "secret found"),
)

_CLAIMS_ORDERED = tuple(sorted(DOMAIN_CLAIMS, key=lambda c: -len(c[0])))


def claimed_by(name):
    n = name or ""
    for prefix, system, what in _CLAIMS_ORDERED:
        if prefix in n:
            return prefix, system, what
    return None


CLASS_COMMANDS = {
    "door":            ("OPEN", "CLOSE"),
    "dynamic":         ("START", "STOP", "TOGGLE"),
    "button":          ("PUSH", "POP"),
    "item":            ("PICK", "UNLOCK"),
    "cinema":          (),
    "sob_blade":       ("TOGGLE",),
    "sob_niche":       ("ACTIVATE", "UNLOCK"),
    "ai_atlas":        ("READY", "ACTIVATE", "ACTIVATE_PLR_VISIBILITY"),
    "ai_perseus":      ("ACTIVATE", "DEACTIVATE", "ACTIVATE_PLR_VISIBILITY"),
    "sfx_flame":       ("START", "STOP"),
    "sfx_portal":      ("START", "STOP"),
    "sfx_altar":       ("START", "STOP"),
    "sfx_mirrors":     ("UNLOCK",),
}

DOMAIN_COMMANDS = {
    "&dom_ai":     ("SPAWN", "LOCK", "UNLOCK"),
    "&dom_act":    ("ACTIVATE", "DEACTIVATE"),
    "&dom_clean":  ("CLEAN",),
    "&dom_vis":    ("ACTIVATE", "DEACTIVATE"),
    "&dom_mus":    ("SET",),
    "&dom_tpt":    ("ACTIVATE",),
}

SYSTEM_COMMANDS = {
    "music":  ("SET",),
    "msg":    ("SHOW",),
    "secret": ("FIND",),
    "player": ("USE_KEY",),
}

UNIVERSAL_COMMANDS = ("LOCK", "UNLOCK",
                      "ENABLE_IACTION", "DISABLE_IACTION")

COMMON_MISTAKES = {
    ("door", "START"):  'cmd="OPEN" or cmd="CLOSE" - a door has no START; '
                        'START with s1_name is the DYNAMIC class\'s form',
    ("door", "STOP"):   'cmd="CLOSE"',
    ("door", "TOGGLE"): 'cmd="OPEN" or cmd="CLOSE" - a door has no TOGGLE',
    ("button", "ACTIVATE"): 'cmd="PUSH"',
    ("item", "GIVE"):   'cmd="PICK"',
    ("dynamic", "OPEN"): 'cmd="START" with s1_name="<sequence>"',
    ("dynamic", "CLOSE"): 'cmd="START" with s1_name="<sequence>"',
}


def accepted_commands(doc, target):
    t = (target or "").strip()
    if not t:
        return None, "empty name"
    low = t.lower()
    if low in SYSTEM_COMMANDS:
        return (tuple(SYSTEM_COMMANDS[low]) + UNIVERSAL_COMMANDS,
                "the %s system" % low)

    if "&eio_aiw" in t:
        return UNIVERSAL_COMMANDS, "a wave"
    claim = claimed_by(t)
    if claim:
        prefix, _system, what = claim
        cmds = DOMAIN_COMMANDS.get(prefix)
        if cmds is None:
            return None, "a %s volume, which takes no commands" % what
        return tuple(cmds) + UNIVERSAL_COMMANDS, "a %s volume" % what

    cls = ""
    for s in (getattr(doc, "snias", None) or []):
        if (s.name or "").strip() == t:
            cls = (s.cls or "").strip().lower() or (s.tpl or "").strip().lower()
            if cls.startswith(("item_", "pwp_")):
                cls = "item"
            break
    if not cls:
        return None, "not an instance, a domain or a system"
    cmds = CLASS_COMMANDS.get(cls)
    if cmds is None and cls.startswith("ai_"):
        cmds = next((v for k, v in CLASS_COMMANDS.items() if k.startswith("ai_") and cls.startswith(k)),
                    ("ACTIVATE", "UNLOCK", "ACTIVATE_PLR_VISIBILITY"))
    if cmds is None:
        return None, "class %r, whose command list is not catalogued" % cls
    return tuple(cmds) + UNIVERSAL_COMMANDS, "class %r" % cls


def _sections(text):
    out = []
    name, kv = None, {}
    for raw in (text or "").splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            if name is not None:
                out.append((name, kv))
            name, kv = line[1:-1].strip(), {}
            continue
        if name is None or "=" not in line:
            continue
        k, v = line.split("=", 1)
        kv[k.strip().lower()] = v.strip().strip('"').strip()
    if name is not None:
        out.append((name, kv))
    return out


def _action_blocks(text):
    out = []
    for name, kv in _sections(text):
        if not name.upper().startswith("ON_"):
            continue
        targets = []
        if kv.get("objname"):
            targets.append(kv["objname"])
        i = 1
        while kv.get("objname_%d" % i):
            targets.append(kv["objname_%d" % i])
            i += 1
        out.append((name, targets, kv.get("cmd", "")))
    return out


def starts_with_blocks(text):
    return {name for name, kv in _sections(text)
            if kv.get("ispartialname", "").lower() in ("yes", "1", "true", "on")}


def _owners(doc):
    for o in (getattr(doc, "objects", None) or []):
        yield "object", o
    for n in (getattr(doc, "nodes", None) or []):
        yield "group", n
    for s in (getattr(doc, "snias", None) or []):
        yield "instance", s
    for tn, txt in (tpl_sheets(doc)).items():
        yield "template", type("T", (), {"name": tn, "script": txt})()


def _known_names(doc):
    out = set()
    for o in (getattr(doc, "objects", None) or []):
        if o.name:
            out.add(o.name)
    for s in list(getattr(doc, "snias", None) or []) + list(getattr(doc, "nodes", None) or []):
        if s.name:
            out.add(s.name)
    out |= set(SYSTEM_COMMANDS)
    return out


def nearest_name(target, names):
    t = (target or "").strip()
    if not t or t in names:
        return None
    best = None
    for n in names:
        if n == t:
            return None
        if t.startswith(n) or n.startswith(t):
            if best is None or abs(len(n) - len(t)) < abs(len(best) - len(t)):
                best = n
    if best is None:
        low = t.lower()
        for n in names:
            if n.lower() == low:
                return n
    return best


def check_commands(doc):
    out = []
    names = _known_names(doc)
    for _kind, owner in _owners(doc):
        script = getattr(owner, "script", "") or ""
        if "ON_" not in script:
            continue
        loose = starts_with_blocks(script)
        for section, targets, cmd in _action_blocks(script):
            if not cmd:
                continue
            if section in loose:
                targets = [next((n for n in sorted(names) if n.startswith(t)), t) for t in targets]
            for t in targets:
                cmds, how = accepted_commands(doc, t)
                if cmds is None:
                    near = nearest_name(t, names)
                    if near:
                        ncmds, nhow = accepted_commands(doc, near)
                        extra = ""
                        if ncmds is not None and cmd.upper() not in ncmds:
                            extra = (" - and %s is %s, which does not take %s "
                                     "either; it accepts %s"
                                     % (near, nhow, cmd.upper(),
                                        ", ".join(ncmds[:4])))
                        out.append((owner.name, section, t, cmd,
                                    "nothing in this level is called %s. The "
                                    "closest name is %s%s" % (t, near, extra)))
                    continue
                if cmd.upper() in cmds:
                    continue
                cls = how.replace("class ", "").strip("'")
                hint = COMMON_MISTAKES.get((cls, cmd.upper()))
                if hint is None:
                    hint = "it accepts %s" % ", ".join(cmds[:6])
                out.append((owner.name, section, t, cmd,
                            "%s is %s and never sees %s - %s"
                            % (t, how, cmd.upper(), hint)))
    return out


HELPER_FC = (0x39, 0x38)

CLAIMED_ONLY_SECTIONS = {
    "AI_SPAWN": "&dom_ai", "STAGE_1": "&dom_arena", "STAGE_2": "&dom_arena",
    "TELEPORT": "&dom_tpt", "DOM_VIS": "&dom_vis", "DOM_ACTION": "&dom_act",
    "SOUND": "&dom_snd", "MUSIC": "&dom_mus",
}


def _has_texture(o):
    if getattr(o, "global_tex_id", None) is not None:
        return True
    return any(t is not None for t in (getattr(o, "face_tex_ids", None) or []))


def unclaimed_volumes(doc):
    out = []
    try:
        import wr_domtype
        subs = wr_domtype.sub_areas(doc)
    except Exception:
        subs = {}
    for o in (getattr(doc, "objects", None) or []):
        if claimed_by(getattr(o, "name", "")):
            continue
        if id(o) in subs:
            continue
        if int(getattr(o, "fc", 0)) not in HELPER_FC:
            continue
        if _has_texture(o):
            continue
        script = getattr(o, "script", "") or ""
        wants = None
        for sec, _kv in _sections(script):
            key = sec.upper().split("_")[0] if sec.upper().startswith("STAGE") \
                else sec.upper()
            if key in CLAIMED_ONLY_SECTIONS:
                wants = CLAIMED_ONLY_SECTIONS[key]
                break
            if sec.upper() in CLAIMED_ONLY_SECTIONS:
                wants = CLAIMED_ONLY_SECTIONS[sec.upper()]
                break
        if wants:
            why = ("carries a [%s] sheet that only a %s volume is ever asked "
                   "for - rename it to include %s and it starts working"
                   % (_sections(script)[0][0], wants, wants))
        else:
            why = ("invisible and non-colliding, and no system claims the "
                   "name - it is a marker, not a trigger")
        out.append((o, why))
    return out


def suggest_name(name, prefix="&dom_ai"):
    n = (name or "marker").strip()
    if claimed_by(n):
        return n
    return "%s_%s" % (prefix, n.lstrip("&"))


COLLISION_TAGS = (
    ("&plrc", "collides with the PLAYER only",
     "plrCDT_REFINE::IsInclObj @00422570 returns 1 for any name containing "
     "&plrc, before it looks at the flags. Nothing else does, so the AI's "
     "own filter falls through to the generic test - which the object fails, "
     "because SetExtraObjFlags has already set its flags to 0x1008. "
     "Result: the player is stopped by it and enemies walk straight through."),
    ("&aic", "collides with ENEMIES only",
     "aiCDT_REFINE::IsInclObj @00533B40, the exact mirror of &plrc. Use both "
     "tags in one name to stop everyone."),
    ("&h", "invisible, collides with everyone",
     "SetExtraObjFlags sets 0x11008 - the 0x10000 is the override bit both "
     "refine filters accept, so it is a plain invisible collision hull. "
     "Adding &nc to the same name drops it to 0x8, which makes it invisible "
     "and collides with nothing."),
    ("&nc", "no collision",
     "sets 0x40000, which both refine filters reject outright - it wins over "
     "everything else, including &plrc."),
    ("&dom", "invisible, no collision, claimed by a domain system",
     "SetStateProcYes(0x40008) plus SetStateYes(0x38). The 0x8 is what keeps "
     "it out of the render list and the 0x40000 out of collision."),
)


def collision_tags(name):
    n = name or ""
    out = []
    for tag, short, detail in COLLISION_TAGS:
        if tag == "&nc" and "&nch" in n:
            out.append(("&nch", "no collision (propagates to children)",
                        detail))
            continue
        if tag in n:
            out.append((tag, short, detail))
    return out


def collision_audience(name):
    n = name or ""
    if "&nc" in n:
        return "nobody"
    plr = "&plrc" in n
    ai = "&aic" in n
    if plr and ai:
        return "everyone"
    if plr:
        return "player"
    if ai:
        return "enemies"
    if "&dom" in n:
        return "nobody"
    return "everyone"


def reference_lines():
    out = ["WHY A TRIGGER DOES NOTHING", ""]
    out.append("A domain is not a type. Each system claims volumes whose NAME")
    out.append("contains its own substring, and that test is the only thing")
    out.append("that makes a volume a domain. The complete list:")
    out.append("")
    for prefix, system, what in DOMAIN_CLAIMS:
        out.append("    %-12s %-22s %s" % (prefix, system, what))
    out.append("")
    out.append("Anything else is claimed by nothing, however it is shaped and")
    out.append("whatever its script says.")
    out.append("")
    out.append("COMMANDS EACH CLASS ANSWERS TO")
    out.append("")
    for cls in sorted(CLASS_COMMANDS):
        cmds = CLASS_COMMANDS[cls]
        out.append("    %-14s %s" % (cls, ", ".join(cmds) if cmds
                                     else "(no commands)"))
    out.append("")
    out.append("    plus LOCK and UNLOCK on everything, which")
    out.append("    entIACTIVE_OBJ::PreProcessMsg handles before the class")
    out.append("    ever sees the message.")
    out.append("")
    out.append("A command the class does not list is DROPPED. No log line.")
    out.append("")
    out.append("COLLISION, BY NAME")
    out.append("")
    for tag, short, detail in COLLISION_TAGS:
        out.append("    %-7s %s" % (tag, short))
        for line in _wrap(detail, 66):
            out.append("            " + line)
        out.append("")
    return out


def _wrap(text, width):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w) if cur else w
    if cur:
        lines.append(cur)
    return lines
