import os
import re

import wr_runtime as RT
import wr_tplfile as T

TEAMS = {
    0: (("willrock01", "willrock02"), ("_r", "_r"), ("_b", "_b")),
    1: (("cowboy_01", "cowboy_02"), ("_r", "_r"), ("_b", "_b")),
    2: (("emma_skin1_01", "emma_skin1_02"), ("_r", "_r"), ("_b", "")),
    3: (("willrockskin1_01", "willrockskin1_02", "willrockskin1_03"), ("_r", "_r", "_r"), ("_b", "_b", "_b")),
    4: (("emma_skin2_01", "emma_skin2_02"), ("_r", "_r"), ("_b", "_b")),
    5: (("matador1", "matador2"), ("", ""), ("_b", "_b")),
}
MODELS = ("player_mp", "ai_glad", "ai_skel", "ai_mino")
MINO = ("minotavr1", "minotavr2", "minotavr3", "sekira")


def _player():
    out = []
    groups = {s[2] for s in RT.PLAYER_SKINS}
    for i, (_id, name, node, swap) in enumerate(RT.PLAYER_SKINS):
        hide = sorted(groups - {node}) + (["obj43*"] if i == 4 else [])
        back = {v: k for k, v in swap.items()}
        for team, k in (("", 0), (", red team", 1), (", blue team", 2)):
            tex = dict(swap)
            if k:
                names, red, blue = TEAMS[i]
                for n, end in zip(names, red if k == 1 else blue):
                    tex[back.get(n, n)] = n + end
            if k and all(a == b for a, b in tex.items()):
                continue
            out.append((name + team, {"hide": hide, "tex": tex}))
    return out


def looks(tpl, have=None):
    t = (tpl or "").lower()
    if t == "player_mp":
        rows = _player()
    elif t == "ai_glad":
        rows = [("Mace gladiator", {}), ("Knife gladiator", {"tex": {"gladiator_01a": "gladiator_01b"}})]
    elif t == "ai_skel":
        rows = [("Red armour", {}), ("Blue armour", {"tex": {"armour1": "armour1a", "armour2": "armour2a"}})]
    elif t == "ai_mino":
        rows = [("Normal", {})] + [(n, {"tex": {b: b + e for b in MINO}}) for n, e in
                                   (("Red", "_red"), ("Stone", "ston"), ("Torn apart", "_chunk"))]
    else:
        return []
    out = []
    for name, d in rows:
        tex = {a: b for a, b in (d.get("tex") or {}).items() if a != b and (have is None or have(b))}
        if d.get("tex") and not tex:
            continue
        out.append((name, {"hide": list(d.get("hide") or ()), "tex": tex}))
    return out


def classes(tpl, own=""):
    t = (tpl or "").lower()
    regs = [r for r, v in sorted(RT.CLASS_TEMPLATE.items()) if v == t]
    out = []
    for r in regs:
        out.append(r)
        out.extend(r + s for s, _why in RT.CLASS_SUFFIXES.get(r, ()) if s.startswith("_"))
    if own and own.lower() not in [o.lower() for o in out] and own != "dynamic":
        out.insert(0, own)
    return out


def class_look(cls):
    v = RT.class_variant(cls)
    return {"hide": sorted(v.get("hide") or ()), "tex": dict(RT.class_tex_replace(cls)), "seq": v.get("seq")}


def hidden(model, look):
    want = [h.lower() for h in (look or {}).get("hide") or ()]
    gone = set()
    for i in model.order:
        p, n = model.parents[i], model.names[i].lower()
        if (p in gone and p != i) or any(n.startswith(h[:-1]) if h.endswith("*") else n == h for h in want):
            gone.add(i)
    return gone


def slug(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def save(path, folder, name, look):
    m = T.load(path)
    kf, bind = T.dress(m, look.get("hide") or (), look.get("tex") or {})
    n, stem = 1, "%s_%s" % (os.path.splitext(os.path.basename(path))[0].lower(), slug(name))
    stem = stem[:44]
    while True:
        out = os.path.join(folder, (stem if n == 1 else "%s_%d" % (stem, n)) + ".tpl")
        new = out + ".new"
        T.write(m, kf, bind, new, "dynamic", look.get("tex") or {})
        if not os.path.isfile(out):
            T.moved_to(new, out)
            return out
        with open(out, "rb") as a, open(new, "rb") as b:
            same = a.read() == b.read()
        os.remove(new)
        if same:
            return out
        n += 1