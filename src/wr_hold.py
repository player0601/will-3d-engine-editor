import copy
import glob
import os
import struct

import numpy as np

import wr_tplfile as T

KF, AL, W = T.KF, T.AL, T.W
FE, FF, UV, TEX, TEXN, MTL, END = b"\xFE\x00", b"\xFF\x00", b"\x00\x01", b"\x55\x01", b"\x56\x01", b"\x0A\x01", b"\x01\x00"
MATRIX, IDENT, SKIN = b"\xF9\x00", b"\xF6\x00", b"\xFB\x00"
HELD = "held_"
HEIGHT = 29.3

FIT = {
    "svl": ("Shovel", 5.0, (0.0, 0.0, 0.0), "svl"),
    "clt": ("Pistol", 1.4, (0.0, 1.0, -0.2), "clt"),
    "stg": ("Shotgun", 1.25, (0.0, -1.0, -1.0), "bsk"),
    "mcg": ("Machine gun", 7.5, (0.05, -0.5, -7.3), "mcg"),
    "crb": ("Crossbow", 1.0, (-0.5, -1.9, 0.0), "bsk"),
    "acd": ("Acid gun", 3.3, (-0.1, -1.9, -0.8), "bsk"),
    "bsk": ("Rocket launcher", 0.14, (0.05, -2.5, -0.5), "bsk"),
    "mdg": ("Medusa gun", 0.33, (0.3, -2.5, -0.7), "bsk"),
    "mng": ("Minigun", 1.0, (-0.1, -1.5, -4.0), "bsk"),
    "bmb": ("Bomb", 1.55, (0.0, 0.0, 0.0), "bmb"),
    "amg": ("Atomic gun", 1.4, (-0.5, -1.0, 0.3), "bsk"),
}


def short(path):
    s = os.path.splitext(os.path.basename(path))[0].lower()
    s = s[4:] if s.startswith("pwp_") else s
    return s[:-5] if s.endswith("_item") else s


def weapons(folders):
    found = {}
    for d in folders:
        for p in sorted(glob.glob(os.path.join(d, "*_item.tpl"))) if d else ():
            if not os.path.basename(p).lower().startswith("sfx_"):
                found.setdefault(short(p), p)
    first = [k for k in FIT if k in found]
    return [(FIT[k][0] if k in FIT else k, found[k]) for k in first + sorted(set(found) - set(first))]


def wrappers(model):
    return [i for i, n in enumerate(model.names) if n.lower().startswith(HELD)]


def held(model):
    out = set()
    top = set(wrappers(model))
    for i in model.order:
        p = model.parents[i]
        if i in top or (p is not None and p != i and p in out):
            out.add(i)
    return out


def best_joint(model, key, picked=None):
    want = "wpn_holder_" + (FIT[key][3] if key in FIT else "bsk")
    for n in (want, "RHAND"):
        if n in model.names:
            return n
    return model.names[picked] if picked is not None else model.names[0]


def joints(model):
    off = held(model)
    names = [n for i, n in enumerate(model.names) if i not in off and i in model.key_of and not model.nodes[i].get("nverts")]
    names = list(dict.fromkeys(names))
    front = [n for n in names if n.lower().startswith("wpn_holder")] + [n for n in ("RHAND", "LHAND") if n in names]
    return front + sorted(n for n in names if n not in front)


def fit(model, key, joint, size=1.0, player=None):
    _t, sc, mv, hold = FIT.get(key, ("", 1.0, (0.0, 0.0, 0.0), "bsk"))
    m = np.diag([sc * size, sc * size, sc * size, 1.0])
    m[3, :3] = mv
    if joint.lower().startswith("wpn_holder"):
        return m
    q = next(iter(model.sequences()), None)
    pose = model.pose(q.start) if q else [model.rest(i) for i in range(len(model.nodes))]
    pts = [v for v in model.posed(model.world(pose)) if len(v)]
    tall = max(1e-3, float(np.ptp(np.concatenate(pts)[:, 1]))) if pts else HEIGHT
    if joint == "RHAND" and player and os.path.isfile(player):
        pm = T.load(player)
        nm = "wpn_holder_" + hold
        if nm in pm.names:
            i = pm.names.index(nm)
            m = m @ T.join(*settled(pm, i))
    r = tall / HEIGHT
    m = m @ np.diag([r, r, r, 1.0])
    return m


def settled(model, i):
    k = model.key_of.get(i)
    if k is None:
        return model.rest(i)
    raw = model.kf.keys[k].extra
    qs = [q for q in model.sequences() if not raw or T.vis_at(raw, (q.start + q.end) / 2.0) > 0.004]
    q = next((q for q in qs if "IDLE" in q.name.upper()), qs[0] if qs else None)
    return model.stored(i, (q.start + q.end) / 2.0 if q else 0.0)


def always_seen(model, joint, m):
    i = model.names.index(joint)
    while model.parents[i] is not None and model.parents[i] != i:
        k = model.key_of.get(i)
        raw = model.kf.keys[k].extra if k is not None else None
        if not raw or all(T.vis_at(raw, q.start) > 0.004 for q in model.sequences()):
            break
        m = m @ T.join(*settled(model, i))
        i = model.parents[i]
    return model.names[i], m


def in_hand(model, joint):
    r = model.names.index(joint)
    if joint.lower().startswith("wpn_holder"):
        r = model.parents[r]
    off = held(model)
    q = next(iter(model.sequences()), None)
    pts = model.posed(model.world(model.pose(q.start if q else None)))
    tall = float(np.ptp(np.concatenate(pts)[:, 1])) if pts else HEIGHT
    out = []
    for o, p in zip(model.objects, pts):
        a = o["node"]
        while a is not None and a != r:
            a = model.parents[a] if model.parents[a] != a else None
        if a == r and o["skin"] is None and o["node"] not in off and float(np.ptp(p, axis=0).max()) > 0.2 * tall:
            out.append(model.names[o["node"]])
    return out


def _tree(model):
    node, _ = AL._parse_chunk(model.data, model.start, model.end)
    t = AL._to_chunk(node)
    _open(t)
    return t


def _open(c):
    if c.tag == FE and not c.kids:
        raw = bytes(c.payload)
        if len(raw) > 16:
            shift = struct.unpack_from("<I", raw, 6)[0] - 12 - 4
            c.payload = raw[:4]
            p = 4
            while p + 6 <= len(raw):
                e = struct.unpack_from("<I", raw, p + 2)[0] - shift
                if e < p + 6 or e > len(raw):
                    raise ValueError("The faces of this model could not be read.")
                c.kids.append(W.Chunk(raw[p:p + 2], raw[p + 6:e]))
                p = e
        return
    for k in c.kids:
        _open(k)


def _nodes(c):
    for k in c.kids:
        if k.tag == KF.T_NODE:
            yield k
            yield from _nodes(k)


def _name(n):
    return next((bytes(g.payload).split(b"\0")[0].decode("latin1").strip() for g in n.kids if g.tag == KF.T_NODE_NAME), "")


def _kid(n, tag):
    return next((g for g in n.kids if g.tag == tag), None)


def _retex(c, to):
    def new(v):
        return to.get(v, v) if v >= 0 else v
    if c.tag == MTL:
        c.payload = struct.pack("<i", new(struct.unpack_from("<i", c.payload)[0])) + bytes(c.payload[4:])
    if c.tag == FE:
        for k in c.kids:
            if k.tag == UV:
                b = bytearray(k.payload)
                n = struct.unpack_from("<i", b)[0]
                for i in range(n):
                    if 4 + i * 10 + 4 <= len(b):
                        struct.pack_into("<i", b, 4 + i * 10, new(struct.unpack_from("<i", b, 4 + i * 10)[0]))
                k.payload = bytes(b)
        return
    for k in c.kids:
        _retex(k, to)


def _drop(c, joint=None, inside=False):
    out, skip = [], False
    here = joint is None or inside
    for k in c.kids:
        if skip and k.tag == END:
            skip = False
            continue
        skip = False
        if k.tag == KF.T_NODE and here and _name(k).lower().startswith(HELD):
            skip = True
            continue
        out.append(k)
    c.kids = out
    for k in c.kids:
        if k.tag == KF.T_NODE:
            _drop(k, joint, joint is not None and _name(k) == joint)


def turn(path):
    im = T.load(path)
    up = im.names.index("ThirdObj") if "ThirdObj" in im.names else im.order[0]
    return np.asarray(im.world([im.rest(i) for i in range(len(im.names))])[up], dtype=float)


def _weapon(path, host, matrix, name, next_id):
    im = T.TplModel(path)
    t = _tree(im)
    lst = _kid(host, TEX)
    if lst is None:
        raise ValueError("This model has no texture list.")
    have = [bytes(k.payload).split(b"\0")[0].decode("latin1").lower() for k in lst.kids if k.tag == TEXN]
    to = {}
    for i, k in enumerate([k for k in _kid(t, TEX).kids if k.tag == TEXN]):
        n = bytes(k.payload).split(b"\0")[0].decode("latin1").lower()
        if n not in have:
            have.append(n)
            at = max((j for j, x in enumerate(lst.kids) if x.tag == TEXN), default=-1) + 1
            lst.kids.insert(at, W.Chunk(TEXN, bytes(k.payload)))
        to[i] = have.index(n)
    lst.payload = struct.pack("<I", len(have)) + bytes(lst.payload[4:])
    third = next((n for n in _nodes(t) if _name(n) == "ThirdObj"), None) or next(_nodes(t))
    matrix = turn(path) @ np.asarray(matrix, dtype=float)
    parts = []
    for k in third.kids:
        if k.tag == KF.T_NODE:
            parts += [k, W.Chunk(END)]
    top = W.Chunk(KF.T_NODE)
    top.add(W.Chunk(KF.T_NODE_NAME, name.encode("latin1") + b"\0"), W.Chunk(IDENT, b"\0\0"), W.Chunk(b"\xF7\x00", b"\0" * 4),
            W.Chunk(b"\xFC\x00", b"\0" * 4), W.Chunk(MATRIX, struct.pack("<16f", *np.asarray(matrix, dtype=float).ravel())),
            W.Chunk(KF.T_NODE_ANIM, b"\xff" * 4), W.Chunk(SKIN, b"\xff" * 4), *parts)
    for n in [top] + list(_nodes(top)):
        _kid(n, IDENT).payload = struct.pack("<H", next_id)
        next_id += 1
        for tag in (KF.T_NODE_ANIM, SKIN):
            g = _kid(n, tag)
            if g is not None:
                g.payload = b"\xff" * 4
    _retex(top, to)
    return top


def write(model, out, joint, item=None, matrix=None, hide=()):
    t = _tree(model)
    kf = None
    if hide:
        kf, bind = T.dress(model, hide)
        t = KF.replace_animation(t, kf, W)
        T._bind(t, model, bind)
    _drop(t, joint)
    if item:
        at = next((n for n in _nodes(t) if _name(n) == joint), None)
        if at is None:
            raise ValueError("The joint '%s' is not in this model." % joint)
        ids = [struct.unpack_from("<H", _kid(n, IDENT).payload)[0] for n in _nodes(t) if _kid(n, IDENT)]
        at.add(_weapon(item, t, matrix, HELD + short(item), max(ids) + 1), W.Chunk(END))
    body = W.serialize_sequence([t], model.start)
    data = model.data[:model.start] + body + model.data[model.end:]
    tmp = out + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    try:
        got = T.TplModel(tmp)
        a, b = held(model), held(got)
        if [n for i, n in enumerate(model.names) if i not in a] != [n for i, n in enumerate(got.names) if i not in b] \
                or len(got.kf.sequences) != len((kf or model.kf).sequences) or (item and not b):
            raise ValueError("The saved model did not read back the same, so nothing was changed.")
    except Exception:
        os.remove(tmp)
        raise
    os.replace(tmp, out)
    return out


def carry(names, off, base, keys, model):
    now = held(model)
    old = [i for i in range(len(names)) if i not in off]
    new = [i for i in range(len(model.names)) if i not in now]
    if [names[i] for i in old] != [model.names[i] for i in new]:
        return None
    to = dict(zip(old, new))
    out = [model.rest(i) for i in range(len(model.names))]
    for a, b in to.items():
        out[b] = base[a]
    return out, {to[n]: v for n, v in keys.items() if n in to}