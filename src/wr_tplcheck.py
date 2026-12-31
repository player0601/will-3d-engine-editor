
import struct

TPL = 0x02E4
HDR = 0x02E5
END = 0x0001

_TAG_NAMES = {
    0x02E4: "template", 0x02E5: "LPTA header", 0x00F0: "node",
    0x02EE: "skin list", 0x02E8: "anim list", 0x02E9: "anim key",
    0x02E6: "sequence list", 0x02E7: "sequence", 0x02F9: "bvol list",
    0x02F8: "bvol", 0x01BA: "property sheet", 0x021D: "named-selection list",
    0x0001: "terminator",
}


class _Stream(object):

    def __init__(self, buf, pos, end):
        self.buf = buf
        self.pos = pos
        self.end = end
        self._last = None

    def read_chunk(self):
        if self.pos + 6 > self.end:
            return (None, None)
        tag = struct.unpack_from("<H", self.buf, self.pos)[0]
        ce = struct.unpack_from("<I", self.buf, self.pos + 2)[0]
        self._last = self.pos
        self.pos += 6
        return (tag, ce)

    def revert(self):
        if self._last is not None:
            self.pos = self._last
            self._last = None

    def skip_to(self, off):
        self.pos = off


class Result(object):
    __slots__ = ("ok", "where", "why", "detail", "name", "cls",
                 "n_seq", "n_bvol", "n_keys", "n_nodes", "psheet")

    def __init__(self):
        self.ok = True
        self.where = ""
        self.why = ""
        self.detail = ""
        self.name = ""
        self.cls = ""
        self.n_seq = 0
        self.n_bvol = 0
        self.n_keys = 0
        self.n_nodes = 0
        self.psheet = None

    def __repr__(self):
        return ("<Result %s %r%s>"
                % ("OK" if self.ok else "REJECTED", self.name,
                   "" if self.ok else " at %s: %s" % (self.where, self.why)))


def _fail(r, where, why, detail=""):
    r.ok = False
    r.where = where
    r.why = why
    r.detail = detail
    return r


def _cstr(buf, pos, limit=0x40):
    z = buf.find(b"\x00", pos, min(len(buf), pos + limit))
    if z < 0:
        z = min(len(buf), pos + limit)
    return buf[pos:z].decode("latin1", "ignore"), z + 1


def check_template(buf, start, end):
    r = Result()
    s = _Stream(buf, start, end)

    tag, ce = s.read_chunk()
    if tag != TPL:
        return _fail(r, "sioReadTemplate", "does not start with 02E4",
                     "got %04X" % (tag or 0))
    tpl_end = min(ce, end)

    tag, ce = s.read_chunk()
    if tag != HDR:
        return _fail(r, "sioReadTemplate", "no 02E5 LPTA header after 02E4",
                     "got %04X" % (tag or 0))
    if buf[s.pos:s.pos + 4] != b"LPTA":
        return _fail(r, "sioReadTemplate", "the 02E5 magic is not 'LPTA'",
                     repr(buf[s.pos:s.pos + 4]))
    r.name, p = _cstr(buf, s.pos + 4)
    r.cls, p = _cstr(buf, p)
    s.skip_to(ce)

    tag, ce = s.read_chunk()
    if tag != 0x00F0:
        return _fail(r, "sioReadObj", "no 00F0 root node", "got %04X" % (tag or 0))
    if not (s.pos <= ce <= tpl_end):
        return _fail(r, "sioReadObj",
                     "the root node's end offset is outside the template")
    r.n_nodes = _count_nodes(buf, s.pos, ce)
    w = _Stream(buf, s.pos, tpl_end)
    ok, why, _n = _walk_node(w, buf, ce, tpl_end)
    if not ok or w.pos != ce + 6:
        return _fail(r, "sioReadObj",
                     "the node tree's 0001 terminators do not match its nodes",
                     why or "the game closes nodes by counting terminators, so it reads on past "
                     "the tree and loses the template's script (a lava or water actor then crashes)")
    s.skip_to(ce)
    tag, _ce = s.read_chunk()
    if tag != END:
        return _fail(r, "sioReadObj",
                     "the node tree is not followed by a 0001 terminator",
                     "got %04X (%s)" % (tag or 0, _TAG_NAMES.get(tag, "?")))

    tag, ce = s.read_chunk()
    if tag == 0x02EE:
        s.skip_to(ce)
    else:
        s.revert()

    tag, ce = s.read_chunk()
    if tag == 0x02E8:
        if s.pos + 4 > ce:
            return _fail(r, "sioReadObjAnimList", "02E8 has no count")
        count = struct.unpack_from("<I", buf, s.pos)[0]
        r.n_keys = count
        s.pos += 4
        for i in range(count):
            t2, ce2 = s.read_chunk()
            if t2 != 0x02E9:
                return _fail(r, "sioReadObjAnimList",
                             "expected animation key %d of %d (02E9)"
                             % (i + 1, count), "got %04X" % (t2 or 0))
            if not (s.pos <= ce2 <= ce):
                return _fail(r, "sioReadObjAnimList",
                             "animation key %d has an end offset outside the "
                             "list" % (i + 1))
            s.skip_to(ce2)
            t3, _ = s.read_chunk()
            if t3 != END:
                return _fail(
                    r, "sioReadObjAnimList",
                    "animation key %d is not followed by a 0001 terminator"
                    % (i + 1),
                    "the key's own read loop runs until it sees tag 1; got "
                    "%04X (%s)" % (t3 or 0, _TAG_NAMES.get(t3, "?")))
        s.skip_to(ce)
    else:
        s.revert()

    saw_seq = False
    tag, ce = s.read_chunk()
    if tag == 0x02E6:
        saw_seq = True
        count = struct.unpack_from("<I", buf, s.pos)[0]
        r.n_seq = count
        s.pos += 4
        for i in range(count):
            t2, ce2 = s.read_chunk()
            if t2 != 0x02E7:
                return _fail(r, "sioReadAnimSeq",
                             "expected sequence %d of %d (02E7)" % (i + 1, count),
                             "got %04X" % (t2 or 0))
            s.skip_to(ce2)
            t3, ce3 = s.read_chunk()
            if t3 == 0x02F3:
                s.skip_to(ce3)
                t4, ce4 = s.read_chunk()
                if t4 != 0x02F4:
                    return _fail(r, "sioReadAnimSeq",
                                 "sequence %d has 02F3 but no 02F4 after it"
                                 % (i + 1), "got %04X" % (t4 or 0))
                s.skip_to(ce4)
                t5, ce5 = s.read_chunk()
                if t5 == 0x02F7:
                    s.skip_to(ce5)
                else:
                    s.revert()
            else:
                s.revert()
        t6, _ce6 = s.read_chunk()
        if t6 != END:
            return _fail(
                r, "sioReadAnimSeq",
                "the sequence list is not followed by a 0001 terminator",
                "sioReadAnimSeq ends with sioReadLastChunk(), so a template "
                "that HAS a 02E6 must be followed by tag 0001 - got %04X (%s). "
                "Every shipped template does this, including Lava_Floor, whose "
                "sequence list is empty."
                % (t6 or 0, _TAG_NAMES.get(t6, "?")))
    else:
        s.revert()

    tag, ce = s.read_chunk()
    if tag == 0x02F9:
        count = struct.unpack_from("<I", buf, s.pos)[0]
        r.n_bvol = count
        s.pos += 4
        if count != r.n_seq:
            return _fail(
                r, "sioReadBVolList",
                "%d bounding volume(s) for %d sequence(s)" % (count, r.n_seq),
                "sioReadBVolList compares its count against numSequences and "
                "returns 0 when they differ, which aborts the template")
        s.skip_to(ce)
    else:
        s.revert()

    tag, ce = s.read_chunk()
    if tag == 0x01BA:
        r.psheet = (s.pos - 6, ce)
        s.skip_to(ce)
    else:
        s.revert()

    tag, ce = s.read_chunk()
    if tag == 0x021D:
        s.skip_to(ce)
    else:
        s.revert()

    tag, _ce = s.read_chunk()
    if tag != END:
        return _fail(r, "sioReadTemplate",
                     "the template does not end with a 0001 terminator",
                     "got %04X (%s)" % (tag or 0, _TAG_NAMES.get(tag, "?")))
    return r


def _count_nodes(buf, start, end):
    n = 0
    p = start
    while p + 6 <= end:
        tag = struct.unpack_from("<H", buf, p)[0]
        ce = struct.unpack_from("<I", buf, p + 2)[0]
        if tag == 0x0001:
            p += 6
            continue
        if not (p + 6 <= ce <= end):
            break
        if tag == 0x00F0:
            n += 1
            p += 6
            continue
        p = ce
    return n


def _consume_until_end(s, buf, chunk_end, hard_end):
    guard = 0
    while guard < 100000:
        guard += 1
        tag, ce = s.read_chunk()
        if tag is None:
            return False
        if tag == END:
            return True
        if ce is None or ce <= s.pos - 6 or ce > hard_end:
            return False
        s.skip_to(ce)
    return False


def _walk_node(s, buf, node_end, hard_end, depth=0):
    n = 1
    guard = 0
    while guard < 200000:
        guard += 1
        tag, ce = s.read_chunk()
        if tag is None:
            return (False, "ran off the end of the buffer inside a node", n)
        if tag == END:
            return (True, "", n)
        if ce is None or ce <= s.pos - 6 or ce > hard_end:
            return (False, "child chunk %04X has an out-of-range end offset"
                           % tag, n)
        if tag == 0x00F0:
            ok, why, sub = _walk_node(s, buf, ce, hard_end, depth + 1)
            n += sub
            if not ok:
                return (False, why, n)
        else:
            s.skip_to(ce)
    return (False, "node child loop did not terminate", n)


def check_level(buf):
    out = []
    i, n = 0, len(buf)
    while True:
        e4 = buf.find(b"\xE4\x02", i)
        if e4 == -1:
            break
        i = e4 + 2
        if buf[e4 + 6:e4 + 8] != b"\xE5\x02" or buf[e4 + 12:e4 + 16] != b"LPTA":
            continue
        end = struct.unpack_from("<I", buf, e4 + 2)[0]
        if end <= e4 or end > n:
            continue
        r = check_template(buf, e4, end)
        out.append((r.name or "?", r))
        i = max(i, end)
    return out


def report(buf, label=""):
    lines = []
    bad = 0
    for name, r in check_level(buf):
        if r.ok:
            continue
        bad += 1
        lines.append("  %s: the engine REJECTS this template at %s - %s"
                     % (name, r.where, r.why))
        if r.detail:
            lines.append("      %s" % r.detail)
    if bad:
        lines.insert(0, "  %d template(s) the engine will not load%s. "
                        "_sioReadTplList aborts on the first one, so the "
                        "level's actors are all gone, not just these."
                        % (bad, (" in " + label) if label else ""))
    return lines


INST_LIST = 0x01B8
INST = 0x01B9


def check_instances(buf):
    problems = []
    info = {"count": 0, "read": 0, "names": []}
    i = buf.find(b"\xB8\x01")
    while i != -1:
        ce = struct.unpack_from("<I", buf, i + 2)[0] if i + 6 <= len(buf) else 0
        if i + 10 <= len(buf) and i < ce <= len(buf)\
                and buf[i + 10:i + 12] == b"\xB9\x01":
            break
        i = buf.find(b"\xB8\x01", i + 2)
    if i == -1:
        return info, problems

    end = struct.unpack_from("<I", buf, i + 2)[0]
    count = struct.unpack_from("<I", buf, i + 6)[0]
    info["count"] = count
    p = i + 10
    for n in range(count):
        if p + 6 > end:
            problems.append("instance %d of %d: the list ends early"
                            % (n + 1, count))
            break
        tag = struct.unpack_from("<H", buf, p)[0]
        ice = struct.unpack_from("<I", buf, p + 2)[0]
        if tag != INST:
            problems.append("instance %d of %d: expected 01B9, got %04X - "
                            "_sioReadInstList returns 0 here and the level "
                            "loses every instance" % (n + 1, count, tag))
            break
        if buf[p + 6:p + 10] != b"SNIA":
            problems.append("instance %d: magic is %r, not 'SNIA'"
                            % (n + 1, buf[p + 6:p + 10]))
            break
        q = p + 10
        strs = []
        for _k in range(4):
            z = buf.find(b"\x00", q, min(ice, q + 0x40))
            if z < 0:
                strs.append(None)
                break
            strs.append(buf[q:z].decode("latin1", "ignore"))
            q = z + 1
        if len(strs) < 4 or any(s is None for s in strs):
            problems.append(
                "%s: only %d of the 4 name strings are present. "
                "_sioReadInstList does four Read(buf, 0x40) calls (name, tpl, "
                "class, and a fourth it discards) before the 64-byte matrix, "
                "so a short record slides the matrix read and the instance "
                "lands at a garbage transform."
                % (strs[0] if strs else "?", len(strs)))
            p = ice
            continue
        if q + 64 > ice:
            problems.append("%s: only %d bytes left for the 64-byte matrix"
                            % (strs[0], ice - q))
        info["names"].append((strs[0], strs[1], strs[2], strs[3]))
        info["read"] += 1
        p = ice
    else:
        if p + 6 <= len(buf):
            tag = struct.unpack_from("<H", buf, p)[0]
            if tag != END:
                problems.append(
                    "the instance list is not followed by a 0001 terminator "
                    "(got %04X) - _sioReadInstList ends with sioReadLastChunk "
                    "and returns 0 without it" % tag)
    return info, problems


def _obb_extents(payload):
    if len(payload) < 52:
        return None
    t = struct.unpack_from("<I", payload, 0)[0]
    if t != 4:
        return None
    o = struct.unpack_from("<3f", payload, 4)
    ax = struct.unpack_from("<9f", payload, 16)
    return o, (ax[0], ax[4], ax[8])


def check_bvols(buf, mesh_bounds):
    out = []
    for name, r in check_level(buf):
        b = mesh_bounds.get(name)
        if not b or not r.ok:
            continue
        e4 = buf.find((name or "").encode("latin1", "ignore"))
        span = None
        i = 0
        while True:
            j = buf.find(b"\xE4\x02", i)
            if j == -1:
                break
            i = j + 2
            if buf[j + 6:j + 8] != b"\xE5\x02" or buf[j + 12:j + 16] != b"LPTA":
                continue
            end = struct.unpack_from("<I", buf, j + 2)[0]
            z = buf.find(b"\x00", j + 16)
            if buf[j + 16:z].decode("latin1", "ignore") == name:
                span = (j, end)
                break
            i = max(i, end)
        if not span:
            continue
        s, e = span
        f = buf.find(b"\xF8\x02", s, e)
        if f == -1:
            continue
        ce = struct.unpack_from("<I", buf, f + 2)[0]
        got = _obb_extents(buf[f + 6:ce])
        if not got:
            continue
        o, ext = got
        lo, hi = b
        size = [hi[k] - lo[k] for k in range(3)]
        import math as _m
        d_vol = _m.sqrt(sum(e * e for e in ext))
        d_mesh = _m.sqrt(sum(x * x for x in size))
        if d_mesh > 1e-6 and d_vol < d_mesh * 0.5:
            out.append(
                "  %s: its bounding volume is %.3g x %.3g x %.3g against a "
                "mesh of %.3g x %.3g x %.3g - only %.0f%% of the size. The "
                "engine culls AND collides against that volume, so the actor "
                "is invisible and untouchable in game however right it looks "
                "here."
                % ((name,) + tuple(ext) + tuple(size)
                   + (100.0 * d_vol / d_mesh,)))
    return out
