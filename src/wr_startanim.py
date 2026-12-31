import re

NAME = "&dom_action_model_start"
HEAD = "[DOMAIN]\nheight = 10\n\n[DOM_ACTION]\nisActive = Yes\nisActOnce = Yes\n"
_PART = re.compile(r"^\s*\[(ON_ACTIVATE(?:_\d+)?)\]\s*$", re.I)


def find(doc):
    return next((o for o in doc.objects if (o.name or "").lower() == NAME), None)


def _value(line, key):
    m = re.match(r'\s*%s\s*=\s*"?([^"\r\n]*?)"?\s*$' % re.escape(key), line, re.I)
    return m.group(1) if m else None


def get(doc):
    o = find(doc)
    out, cur = {}, None

    def done():
        if cur and cur.get("obj") and cur.get("seq"):
            out[cur["obj"]] = (cur["seq"], cur.get("loop", True))
    for line in ((o.script or "") if o is not None else "").splitlines():
        if line.strip().startswith("["):
            done()
            cur = {} if _PART.match(line) else None
        elif cur is not None:
            for key, name in (("objName", "obj"), ("s1_name", "seq")):
                v = _value(line, key)
                if v is not None:
                    cur[name] = v
            v = _value(line, "b1_isLoop")
            if v is not None:
                cur["loop"] = v.strip().lower() in ("yes", "true", "1")
    done()
    return out


def start_spot(doc):
    return next((s for s in doc.snias if (s.name or "").lower() == "start_pos"), None)


def _script(rows):
    s = HEAD
    for i, (obj, (seq, loop)) in enumerate(rows.items()):
        s += '\n[ON_ACTIVATE%s]\nobjName = "%s"\ncmd = "START"\ns1_name = "%s"\nb1_isLoop = %s\n' % (
            "_%d" % i if i else "", obj, seq, "Yes" if loop else "No")
    return s


def _quad(sp):
    x, y, z = sp.pos
    y -= 2.0
    return [(x - 3, y, z - 3), (x + 3, y, z - 3), (x + 3, y, z + 3), (x - 3, y, z + 3)]


def put(doc, rows):
    o = find(doc)
    if not rows:
        if o is not None:
            doc.objects.remove(o)
            doc.mark_geometry_dirty()
        return None
    sp = start_spot(doc)
    if sp is None:
        return None
    if o is None:
        x, y, z = sp.pos
        o = doc.add_domain_quad(NAME, x - 3, x + 3, z - 3, z + 3, y=y - 2.0, height=10, script=_script(rows))
        return o
    want = _script(rows)
    if o.script != want:
        o.script = want
        doc.dirty = True
    quad = _quad(sp)
    if len(o.verts) != 4 or any(abs(a - b) > 1e-3 for p, q in zip(o.verts, quad) for a, b in zip(p, q)):
        o.verts = quad
        doc.mark_geometry_dirty()
    return o


def choose(doc, name, seq, loop=True):
    rows = get(doc)
    if seq:
        rows[name] = (seq, bool(loop))
    else:
        rows.pop(name, None)
    return put(doc, rows)


def rename(doc, old, new):
    rows = get(doc)
    if old in rows and old != new:
        put(doc, {(new if k == old else k): v for k, v in rows.items()})


def sync(doc):
    if find(doc) is None:
        return
    have = {s.name: s for s in doc.snias}
    put(doc, {k: v for k, v in get(doc).items() if k in have})


def frames(path, seq=None, limit=48, most=3000):
    import wr_tplfile as T
    m = T.load(path)
    qs = m.sequences()
    if not qs:
        return None
    q = next((x for x in qs if x.name.upper() == (seq or "").upper()), qs[0])
    n = max(1, int(round(abs(q.end - q.start))))
    total = sum(len(o["verts"]) for o in m.objects)
    k = max(2, min(limit, n, max(4, int(most * 30 / max(total, 1)))))
    out = {}
    count = {}
    keys = []
    shown = m.visible(q.start)
    objs = [o for o in m.objects if shown[o["node"]]]
    for o in objs:
        nm = m.names[o["node"]]
        count[nm] = count.get(nm, -1) + 1
        keys.append((nm, count[nm], len(o["verts"])))
        out[keys[-1]] = []
    for i in range(k):
        f = q.start + (q.end - q.start) * i / float(k)
        for key, v in zip(keys, m.posed(m.world(m.pose(f)), objs)):
            out[key].append(v)
    return {"verts": out, "dur": max(0.05, q.duration_ms / 1000.0), "name": q.name}
