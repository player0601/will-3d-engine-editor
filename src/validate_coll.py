import struct

def parse_coll(data, s, e):
    subs = {}
    q = s + 6
    while q + 6 <= e:
        t = struct.unpack_from('<H', data, q)[0]
        se = struct.unpack_from('<I', data, q + 2)[0]
        subs[t] = data[q + 6:se]
        if se <= q: break
        q = se
    return subs

def validate(data, s, e, label="", emit=None):
    say = emit if emit is not None else print
    ok = True
    subs = parse_coll(data, s, e)
    nx, ny, nz = struct.unpack_from('<3I', subs[0x220], 0)
    lo = struct.unpack_from('<3f', subs[0x220], 12)
    hi = struct.unpack_from('<3f', subs[0x220], 24)
    cell = struct.unpack_from('<3f', subs[0x220], 36)
    nvox = nx * ny * nz
    say("%s grid %dx%dx%d = %d voxels" % (label, nx, ny, nz, nvox))
    for k in range(3):
        want = (hi[k] - lo[k]) / (nx, ny, nz)[k]
        if abs(want - cell[k]) > 1e-3 * max(1.0, abs(want)):
            say("   ! cell[%d] %.4f != (max-min)/n %.4f" % (k, cell[k], want)); ok = False

    c = subs[0x221]
    nobj, nrefs = struct.unpack_from('<II', c, 0)
    off = struct.unpack_from('<%dI' % (nvox + 1), c, 8)
    ids = struct.unpack_from('<%dH' % nrefs, c, 8 + (nvox + 1) * 4)
    size21 = 8 + (nvox + 1) * 4 + nrefs * 2
    say("   21 02 nObjects=%d nRefs=%d  size %d/%d %s"
          % (nobj, nrefs, size21, len(c), "OK" if size21 == len(c) else "MISMATCH"))
    ok &= size21 == len(c)
    ok &= off[0] == 0 and off[-1] == nrefs
    ok &= all(off[i] <= off[i+1] for i in range(nvox))
    if ids: 
        ok &= max(ids) < nobj
        say("   objectIds %d..%d  (nObjects=%d) %s"
              % (min(ids), max(ids), nobj, "in range" if max(ids) < nobj else "OUT OF RANGE"))

    if 0x222 in subs:
        f = subs[0x222]
        nfaces, nfrefs = struct.unpack_from('<II', f, 0)
        o1 = struct.unpack_from('<%dI' % (nrefs + 1), f, 8)
        fi = struct.unpack_from('<%dH' % nfrefs, f, 8 + (nrefs + 1) * 4)
        bpos = 8 + (nrefs + 1) * 4 + nfrefs * 2
        base = struct.unpack_from('<%dI' % (nobj + 1), f, bpos)
        size22 = bpos + (nobj + 1) * 4
        say("   22 02 nFacesTotal=%d nFaceRefs=%d  size %d/%d %s"
              % (nfaces, nfrefs, size22, len(f), "OK" if size22 == len(f) else "MISMATCH"))
        ok &= size22 == len(f)
        ok &= o1[0] == 0 and o1[-1] == nfrefs
        ok &= all(o1[i] <= o1[i+1] for i in range(nrefs))
        ok &= base[0] == 0 and base[-1] == nfaces
        ok &= all(base[i] <= base[i+1] for i in range(nobj))
        nz_ = sum(1 for i in range(nobj) if base[i+1] > base[i])
        say("   offsets1[%d] ends %d==%d %s | objFaceBase[%d] ends %d==%d %s | %d non-empty objects"
              % (len(o1), o1[-1], nfrefs, "OK" if o1[-1]==nfrefs else "BAD",
                 len(base), base[-1], nfaces, "OK" if base[-1]==nfaces else "BAD", nz_))
        bad = 0
        ei = 0
        for v in range(nvox):
            for r in range(off[v], off[v+1]):
                oid = ids[r]
                cnt = base[oid+1] - base[oid]
                for j in range(o1[r], o1[r+1]):
                    if fi[j] >= cnt: bad += 1
                ei += 1
        say("   face indices out of their object's range: %d %s"
              % (bad, "OK" if bad == 0 else "BAD"))
        ok &= bad == 0
    else:
        say("   (no 22 02 -- object-level collision only)")
    say("   => %s" % ("VALID" if ok else "INVALID"))
    return ok
