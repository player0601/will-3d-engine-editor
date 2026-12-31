import struct

try:
    import numpy as _np
    import wr_lgtex as _TX
except Exception:
    _np = _TX = None

CONTAINER_OFF = {
    b"\xF0\x00": 6, b"\x07\x01": 6, b"\x1E\x02": 6, b"\x1F\x02": 6, b"\xAC\x03": 6,
    b"\xE4\x02": 6, b"\xFD\x00": 6, b"\x88\x02": 6,
    b"\x04\x01": 10, b"\x09\x01": 10, b"\x0B\x01": 10, b"\x55\x01": 10,
    b"\x80\x02": 10, b"\xB8\x01": 10, b"\xE9\x02": 10, b"\xEA\x01": 10,
    b"\xF3\x00": 10, b"\xF9\x02": 10,
}
MAYBE_OFF = {b"\x06\x01": 10, b"\x1D\x02": 10, b"\xE6\x02": 10, b"\xE8\x02": 10}
KNOWN = set(CONTAINER_OFF) | set(MAYBE_OFF) | set(bytes.fromhex(x) for x in (
    "0100 0200 0301 0501 0801 0a01 0c01 1e00 2002 2102 2202 4803 5601 8102 8202 "
    "8302 8402 8502 8602 8702 ad03 ae03 af03 b003 b103 b203 b901 ba01 e502 e702 "
    "ea02 eb02 ec02 ed02 ee02 f100 f302 f400 f402 f500 f600 f700 f702 f800 f802 "
    "f900 fa00 fa02 fb00 fb02 fc00 fc02 fe00 ff00 0001").split())
FIXED_LEN = {b"\x01\x00": 6, b"\xF6\x00": 8, b"\xF7\x00": 10, b"\xF8\x00": 10,
             b"\xFA\x00": 10, b"\xFB\x00": 10, b"\xFC\x00": 10, b"\xF9\x00": 70,
             b"\xF5\x00": 22}


_S_HDR = struct.Struct("<2sI")


def _u32(b, p):
    return struct.unpack_from("<I", b, p)[0]


def _samples_np(data, lim):
    n = len(data)
    if n < 8:
        return []
    a = _np.frombuffer(data, _np.uint8)
    lens = _np.zeros(256, _np.int64)
    for t, ln in FIXED_LEN.items():
        if t[1]:
            raise ValueError(t)
        lens[t[0]] = ln
    m = a[1:n - 4] == 0
    m &= (lens > 0)[a[:n - 5]]
    p = _np.flatnonzero(m)
    v = a[p + 2].astype(_np.int64)
    for k in (1, 2, 3):
        v |= a[p + 2 + k].astype(_np.int64) << (8 * k)
    dd = v - (p + lens[a[p]])
    k = (dd > -lim) & (dd < lim)
    return list(zip(p[k].tolist(), dd[k].tolist()))


def _samples(data, lim):
    if _np is not None:
        try:
            return _samples_np(data, lim)
        except Exception:
            pass
    n = len(data)
    samples = []
    for t, ln in FIXED_LEN.items():
        p = -1
        while True:
            p = data.find(t, p + 1)
            if p == -1 or p + 6 > n:
                break
            dd = _u32(data, p + 2) - (p + ln)
            if -lim < dd < lim:
                samples.append((p, dd))
    samples.sort()
    return samples


def drift_runs(data, lim=1 << 22, min_run=3):
    samples = _samples(data, lim)
    runs = []
    for p, dd in samples:
        if runs and runs[-1][2] == dd:
            runs[-1][1] = p
            runs[-1][3] += 1
        else:
            runs.append([p, p, dd, 1])
    strong = [r for r in runs if r[3] >= min_run]
    merged = []
    for r in strong:
        if merged and merged[-1][2] == r[2]:
            merged[-1][1] = r[1]
            merged[-1][3] += r[3]
        else:
            merged.append(list(r))
    return [m for m in merged if m[3] >= 8 or m[2] == 0]


class _Fixer(object):

    def __init__(self, data, runs):
        self.d = data
        self.buf = bytearray(data)
        self.n = len(data)
        self.runs = runs
        self.deltas = sorted(set(r[2] for r in runs)) or [0]
        self.fixed = 0
        self.failed = 0

    def _plausible(self, r, limit):
        if r == limit:
            return True
        if r + 6 > limit:
            return False
        return bytes(self.d[r:r + 2]) in KNOWN

    def _delta_near(self, pos):
        best = None
        bpos = -1
        for a, b, dd, _c in self.runs:
            if a <= pos:
                best, bpos = dd, a
            else:
                break
        for a, dd in getattr(self, "learned", ()):
            if bpos <= a <= pos:
                best, bpos = dd, a
        return best

    def _learn(self, pos, dd):
        if not hasattr(self, "learned"):
            self.learned = []
        self.learned.append((pos, dd))
        self.learned.sort()
        if dd not in self.deltas:
            self.deltas.append(dd)

    def _sibling_end(self, q, tag, declared, limit):
        wild = declared < q + 6 or declared > self.n
        top = limit if wild else min(limit, declared)
        r = q + 6
        sig = self.d[q + 6:q + 10] if tag == b"\xB9\x01" else None
        while True:
            r = self.d.find(tag, r + 1, top)
            if r == -1:
                break
            if sig is not None and self.d[r + 6:r + 10] != sig:
                continue
            if r + 6 > self.n:
                break
            dd = declared - r
            if wild and sig is not None:
                return r, self._delta_near(r) or 0
            e2 = _u32(self.d, r + 2) - dd
            if r + 6 <= e2 <= limit and self._plausible(e2, limit):
                return r, dd
        if q + 6 <= limit and (wild or limit <= declared):
            return limit, (self._delta_near(limit) or 0) if wild else declared - limit
        return None, None

    def _text_end(self, p, limit):
        if bytes(self.d[p:p + 2]) != b"\xBA\x01":
            return None
        z = self.d.find(b"\x00", p + 6, limit)
        if z == -1:
            return None
        return z + 1

    def exact_end(self, q, tag, limit):
        if tag == b"\xBA\x01":
            r = self._text_end(q, limit)
        elif tag in (b"\x1E\x02", b"\xFD\x00"):
            r = self._text_end(q + 6, limit)
        elif tag == b"\xB9\x01":
            p = self._children(q, tag, limit, loose=True)
            if p is None:
                return None
            r = self._text_end(p, limit) if bytes(self.d[p:p + 2]) == b"\xBA\x01" else p
        else:
            return None
        if r is not None and q + 6 <= r <= limit and self._plausible(r, limit):
            return r
        return None

    def real_end(self, q, declared, limit):
        if not getattr(self, "strict", False):
            tag = bytes(self.d[q:q + 2])
            r = self.exact_end(q, tag, limit)
            if r is not None:
                if declared - r != (self._delta_near(r) or 0):
                    self._learn(q, declared - r)
                return r
        cands = []
        d0 = self._delta_near(q)
        cands.append(d0 if d0 is not None else 0)
        for dd in self.deltas:
            if dd not in cands:
                cands.append(dd)
        for dd in cands:
            r = declared - dd
            if q + 6 <= r <= limit and self._plausible(r, limit):
                dn = self._delta_near(r)
                if dn is None or dn == dd or r == limit:
                    return r
        for dd in cands:
            r = declared - dd
            if q + 6 <= r <= limit and self._plausible(r, limit):
                return r
        if getattr(self, "strict", False):
            return None
        tag = bytes(self.d[q:q + 2])
        r, dd = self._sibling_end(q, tag, declared, limit)
        if r is not None:
            self._learn(q, dd)
            return r
        return None

    def _face_block(self, q, r, write):
        if _np is None or type(self.d) is not bytes or getattr(self, "strict", False):
            return False
        a, b = q + 10, r
        if any(a < x[0] <= b for x in self.runs) or any(
                a < x[0] <= b for x in getattr(self, "learned", ())):
            return False
        dd = self._delta_near(a) or 0
        try:
            if _u32(self.d, q + 2) - dd != r:
                return False
            got = _TX.face_runs(self.d, q, dd)
        except Exception:
            return False
        if got is None or got[0] != r:
            return False
        if write and dd:
            for p, good, rec, body, size, closed, _t in got[1]:
                t = _np.frombuffer(self.buf, rec, good, p)
                at = _np.arange(good, dtype=_np.int64) * size + p
                t["ae"] = at + 12
                t["be"] = at + body
                if closed:
                    t["ze"] = at + size
                self.fixed += good * (3 if closed else 2)
        return True

    def walk(self, s, e, write, depth=0):
        q = s
        while q + 6 <= e:
            tag = bytes(self.d[q:q + 2])
            declared = _u32(self.d, q + 2)
            if tag == b"\x01\x00" and (declared == q + 6 or self._delta_near(q) is not None
                                       and declared - self._delta_near(q) == q + 6):
                r = q + 6
            else:
                r = self.real_end(q, declared, e)
            if r is None:
                return False
            if depth < 60:
                sub = self._children(q, tag, r)
                if sub is not None:
                    if tag in CONTAINER_OFF or tag == b"\xB9\x01":
                        if not self.walk(sub, r, write, depth + 1):
                            return False
                    elif tag == b"\x06\x01" and self._face_block(q, r, write):
                        pass
                    elif self.walk(sub, r, False, depth + 1):
                        self.walk(sub, r, write, depth + 1)
            if write and r != declared:
                struct.pack_into("<I", self.buf, q + 2, r)
                self.fixed += 1
            q = r
        return q == e

    def _children(self, q, tag, r, loose=False):
        off = CONTAINER_OFF.get(tag) or MAYBE_OFF.get(tag)
        if off is not None:
            return q + off if q + off < r else None
        if tag == b"\xB9\x01":
            p = q + 6
            if self.d[p:p + 4] == b"SNIA":
                p += 4
            for _i in range(4):
                z = self.d.find(b"\x00", p, r)
                if z == -1:
                    return None
                p = z + 1
            p += 64
            if loose:
                return p if p <= r else None
            return p if p + 6 <= r and bytes(self.d[p:p + 2]) in KNOWN else None
        return None


def fix_stale_offsets(data):
    if chain_is_clean(data):
        return data, 0, 0
    for k in range(2):
        rr = tail_runs(data) if k else drift_runs(data) or [[0, len(data), 0, 1]]
        if not rr:
            continue
        fx = _Fixer(data, rr)
        good = fx.walk(0, fx.n, True)
        if (not good or getattr(fx, "learned", None)) and not _Fixer(
                data, rr).walk(0, fx.n, False):
            continue
        got = bytes(fx.buf)
        if k and not chain_is_clean(got):
            continue
        return got, fx.fixed, 0
    return data, 0, 1


def tail_runs(data, lim=1 << 22):
    n = len(data)
    seen = _samples(data, lim)
    if not seen:
        return None
    dd = seen[-1][1]
    if dd == 0:
        return None
    i = len(seen)
    while i > 0 and seen[i - 1][1] != 0:
        i -= 1
    first = next((p for p, d in seen[i:] if d == dd), None)
    if first is None:
        return None
    return [[0, first - 1, 0, 8], [first, n, dd, 8]]


def _clean_walk(d, s, e, depth, kids):
    n = len(d)
    unpack = _S_HDR.unpack_from
    q = s
    while q + 6 <= e:
        tag, r = unpack(d, q)
        if r < q + 6 or r > e:
            return False
        if r != e and not (tag == b"\x01\x00" and r == q + 6):
            if r + 6 > e or d[r:r + 2] not in KNOWN:
                return False
        if depth < 60 and (tag in CONTAINER_OFF or tag == b"\xB9\x01"):
            sub = kids(q, tag, r)
            if sub is not None and not _clean_walk(d, sub, r, depth + 1, kids):
                return False
        q = r
    return q == e


def chain_is_clean(data):
    if type(data) is bytes:
        fx = _Fixer.__new__(_Fixer)
        fx.d = data
        return _clean_walk(data, 0, len(data), 0, fx._children)
    fx = _Fixer(data, [[0, len(data), 0, 1]])
    fx.deltas = [0]
    fx.strict = True
    return fx.walk(0, len(data), False)
