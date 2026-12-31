import copy
import math
import os
import re
import struct

import numpy as np

import obj_to_lg as W
import wr_actorlib as AL
import wr_keyframe as KF
import wr_tplanim as TA
import wranim
import wrtpl

GAP = 5
FPS = 30.0
VIS = b"\xED\x02"


def qmul(a, b):
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (aw * bw - ax * bx - ay * by - az * bz, aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx, aw * bz + ax * by - ay * bx + az * bw)


def qnorm(q):
    n = math.sqrt(sum(c * c for c in q)) or 1.0
    return tuple(c / n for c in q)


def qslerp(a, b, t):
    d = sum(x * y for x, y in zip(a, b))
    if d < 0:
        b, d = tuple(-c for c in b), -d
    if d > 0.9995:
        return qnorm(tuple(x + (y - x) * t for x, y in zip(a, b)))
    th = math.acos(min(1.0, d))
    s = math.sin(th)
    return tuple((math.sin((1 - t) * th) * x + math.sin(t * th) * y) / s for x, y in zip(a, b))


def rot_of(q):
    return np.asarray(wranim.trs_to_matrix((0, 0, 0), wranim._quat_from_file(q), (1, 1, 1)), dtype=float).reshape(4, 4)[:3, :3]


def quat_of(m):
    m = np.asarray(m, dtype=float)
    r = [[m[j][i] for j in range(3)] for i in range(3)]
    t = r[0][0] + r[1][1] + r[2][2]
    if t > 0:
        s = math.sqrt(t + 1.0) * 2
        q = (0.25 * s, (r[2][1] - r[1][2]) / s, (r[0][2] - r[2][0]) / s, (r[1][0] - r[0][1]) / s)
    else:
        i = max(range(3), key=lambda k: r[k][k])
        j, k = (i + 1) % 3, (i + 2) % 3
        s = math.sqrt(max(1e-12, 1.0 + r[i][i] - r[j][j] - r[k][k])) * 2
        v = [0.0, 0.0, 0.0]
        v[i] = 0.25 * s
        v[j] = (r[j][i] + r[i][j]) / s
        v[k] = (r[k][i] + r[i][k]) / s
        q = ((r[k][j] - r[j][k]) / s, v[0], v[1], v[2])
    q = qnorm(q)
    return (q[0], -q[1], -q[2], -q[3])


def axis_rot(axis, deg):
    a = np.asarray(axis, dtype=float)
    a = a / (np.linalg.norm(a) or 1.0)
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    x, y, z = a
    k = 1 - c
    return np.array([[c + x * x * k, x * y * k + z * s, x * z * k - y * s],
                     [x * y * k - z * s, c + y * y * k, y * z * k + x * s],
                     [x * z * k + y * s, y * z * k - x * s, c + z * z * k]])


def between(a, b):
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na < 1e-9 or nb < 1e-9:
        return np.eye(3)
    a, b = a / na, b / nb
    ax = np.cross(a, b)
    n = np.linalg.norm(ax)
    if n < 1e-9:
        return np.eye(3)
    return axis_rot(ax, math.degrees(math.atan2(n, float(a @ b))))


def split(m):
    m = np.asarray(m, dtype=float).reshape(4, 4)
    s = np.linalg.norm(m[:3, :3], axis=1)
    s = np.where(s < 1e-9, 1.0, s)
    return tuple(m[3, :3]), quat_of(m[:3, :3] / s[:, None]), tuple(s)


def join(p, q, s):
    w, x, y, z = q
    n = math.sqrt(w * w + x * x + y * y + z * z) or 1.0
    w, x, y, z = w / n, -x / n, -y / n, -z / n
    a, b, c = s
    return np.array(((a * (1 - 2 * (y * y + z * z)), a * 2 * (x * y + w * z), a * 2 * (x * z - w * y), 0.0),
                     (b * 2 * (x * y - w * z), b * (1 - 2 * (x * x + z * z)), b * 2 * (y * z + w * x), 0.0),
                     (c * 2 * (x * z + w * y), c * 2 * (y * z - w * x), c * (1 - 2 * (x * x + y * y)), 0.0),
                     (p[0], p[1], p[2], 1.0)))


_LOADED = {}


def load(path):
    st = os.stat(path)
    key = (os.path.abspath(path).lower(), st.st_mtime_ns, st.st_size)
    m = _LOADED.pop(key, None)
    if m is None:
        m = TplModel(path)
    return _remember(key, m)


def _remember(key, m):
    while _LOADED and (len(_LOADED) >= 5 or sum(k[2] for k in _LOADED) + key[2] > 13000000):
        _LOADED.pop(next(iter(_LOADED)))
    _LOADED[key] = m
    return m


class Brief(object):

    def __init__(self, path):
        data = wrtpl.load_tpl_file(path) or b""
        self.path = os.path.abspath(path)
        blocks = KF.template_blocks(data)
        if not blocks:
            raise ValueError("%s holds no model." % os.path.basename(path))
        self.name, self.cls, start, end = blocks[0]
        an = KF.ActorAnimation(self.name)
        p = start + 6
        while p + 6 <= end:
            ce = struct.unpack_from("<I", data, p + 2)[0]
            if ce <= p or ce > end:
                break
            if data[p:p + 2] == KF.T_SEQLIST:
                KF._read_seq_list(data, p, ce, 0, an)
            p = ce
        self.found = an.sequences

    def sequences(self):
        return [q for q in self.found if abs(q.end - q.start) > 1e-6]


_BRIEFS = {}


def brief(path):
    st = os.stat(path)
    key = (os.path.abspath(path).lower(), st.st_mtime_ns, st.st_size)
    if key not in _BRIEFS:
        _BRIEFS[key] = Brief(path)
    return _BRIEFS[key]


def moved_to(old, new):
    st = os.stat(old)
    m = _LOADED.pop((os.path.abspath(old).lower(), st.st_mtime_ns, st.st_size), None)
    os.replace(old, new)
    if m is not None:
        m.path = new
        st = os.stat(new)
        _remember((os.path.abspath(new).lower(), st.st_mtime_ns, st.st_size), m)


class TplModel(object):

    def __init__(self, path, like=None):
        self.path = os.path.abspath(path)
        self.data = wrtpl.load_tpl_file(path) or b""
        blocks = KF.template_blocks(self.data)
        if not blocks:
            raise ValueError("%s holds no model." % os.path.basename(path))
        self.name, self.cls, self.start, self.end = blocks[0]
        self.kf = KF.read_animation(self.data, self.start, self.end, self.name)
        if pull_in(self.kf):
            node, _ = AL._parse_chunk(self.data, self.start, self.end)
            body = W.serialize_sequence([KF.replace_animation(AL._to_chunk(node), self.kf, W)], self.start)
            self.data = self.data[:self.start] + body + self.data[self.end:]
            self.name, self.cls, self.start, self.end = KF.template_blocks(self.data)[0]
            self.kf = KF.read_animation(self.data, self.start, self.end, self.name)
        self.anim = wranim.TplAnimation(self.data, (self.start, self.end), False)
        self.nodes = self.anim.nodes
        KF.settle(self.kf, self.nodes)
        self.parents = [nd.get("parent_index") for nd in self.nodes]
        self.order = list(self.anim._topo)
        self._rest = [None] * len(self.nodes)
        self._mats = [None if nd.get("matrix") is None else np.asarray(nd["matrix"], dtype=float).reshape(4, 4)
                      for nd in self.nodes]
        self.key_of = {}
        for ni, nd in enumerate(self.nodes):
            an = nd.get("anim_nmb")
            if an is not None and 0 <= an < len(self.kf.keys):
                self.key_of[ni] = an
        self.names = [nd.get("name") or "#%d" % i for i, nd in enumerate(self.nodes)]
        self.kids = [[] for _ in self.nodes]
        for i, p in enumerate(self.parents):
            if p is not None and p != i:
                self.kids[p].append(i)
        self.tris = []
        if like is not None and like.names == self.names and like.parents == self.parents and [
                n.get("nverts") for n in like.nodes] == [n.get("nverts") for n in self.nodes]:
            a = wrtpl.extract_tpl_actors(self.data)[0]
            self.tex_names = wrtpl.tpl_texture_names(self.data, a["e4_offset"], a["end_offset"])
            self.objects, self.bones, self.tree = like.objects, like.bones, like.tree
        else:
            self._meshes()
            self._skins()

    def sequences(self):
        return [q for q in self.kf.sequences if abs(q.end - q.start) > 1e-6]

    def _meshes(self):
        import wr_lgedit_core as core
        a = wrtpl.extract_tpl_actors(self.data)[0]
        self.tex_names = wrtpl.tpl_texture_names(self.data, a["e4_offset"], a["end_offset"])
        self.objects = []
        by_name = {}
        for ni, nd in enumerate(self.nodes):
            if nd.get("nverts"):
                by_name.setdefault(nd.get("name") or "", []).append(ni)
        try:
            nodes = wrtpl.parse_actor_nodes(self.data, a["lpta_offset"], a["end_offset"])
            show = {nodes[i].get("name") or "" for i in core._ext_visible_nodes(nodes, wrtpl.read_skins(self.data))}
        except Exception:
            show = None
        for am in core.build_actor_meshes(self.data, a, doc=None, base_matrix=None, tex_count=len(self.tex_names)):
            verts = list(am.local_verts or am.verts or [])
            left = by_name.get(am.node or "") or []
            ni = next((i for i in left if self.nodes[i].get("nverts") == len(verts)), None)
            if ni is None or not am.faces:
                continue
            left.remove(ni)
            if show is not None and (am.node or "") not in show:
                continue
            ft = am.face_tex_ids or []
            fuv = am.face_uvs if len(am.face_uvs or []) == len(am.faces) else None
            uvp = am.uv_points or []
            groups = {}
            for i, f in enumerate(am.faces):
                t = ft[i] if i < len(ft) and ft[i] is not None else am.global_tex_id
                if t is None or max(f[:3]) >= len(verts):
                    continue
                uv = fuv[i] if fuv else (f[3:6] if len(f) >= 6 else (0, 0, 0))
                g = groups.setdefault(t, ([], []))
                g[0].extend(f[:3])
                g[1].extend(uvp[k] if k is not None and 0 <= k < len(uvp) else (0.0, 0.0) for k in uv)
            if groups:
                self.objects.append({"node": ni, "verts": np.asarray(verts, dtype=float),
                                     "groups": [(t, np.asarray(ix, dtype=np.intp), np.asarray(uv, dtype=np.float32))
                                                for t, (ix, uv) in groups.items()]})

    def _skins(self):
        self.bones = set()
        for o in self.objects:
            e = self.anim.node_to_skin.get(o["node"])
            o["skin"] = None
            if e is None:
                self.bones.add(o["node"])
                continue
            node = np.asarray([self.anim.id_to_node.get(b, -1) for b, _w in e["pairs"]], dtype=np.intp)
            if len(node) and node.min() >= 0:
                w = np.asarray([p[1] for p in e["pairs"]], dtype=float)
                local = np.asarray(e["bind_local"], dtype=float)
                off = np.asarray(e["offsets"][:-1], dtype=np.intp)
                tot = np.add.reduceat(w, off)
                o["skin"] = (node, w, local, off, np.where(np.abs(tot) < 1e-9, 1.0, tot))
                self.bones.update(int(n) for n in set(node.tolist()))
            else:
                self.bones.add(o["node"])
        keep = set()
        for b in self.bones:
            while b is not None and b not in keep:
                keep.add(b)
                p = self.parents[b]
                b = p if p != b else None
        self.tree = keep

    def rest(self, ni):
        if self._rest[ni] is None:
            m = self.nodes[ni].get("matrix")
            self._rest[ni] = split(m) if m is not None else ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0, 0.0), (1.0, 1.0, 1.0))
        return self._rest[ni]

    def stored(self, ni, frame):
        k = self.key_of.get(ni)
        if k is None or frame is None:
            return self.rest(ni)
        return self.kf.keys[k].sample(frame)

    def pose(self, frame):
        return [self.stored(i, frame) for i in range(len(self.nodes))]

    def world(self, pose):
        out = [None] * len(self.nodes)
        for i in self.order:
            if i not in self.key_of and self._mats[i] is not None and pose[i] == self.rest(i):
                m = self._mats[i]
            else:
                m = join(*pose[i])
            p = self.parents[i]
            out[i] = m if p is None or p == i or out[p] is None else m @ out[p]
        return out

    def visible(self, frame):
        out = [True] * len(self.nodes)
        for i in self.order:
            p = self.parents[i]
            v = out[p] if p is not None and p != i else True
            k = self.key_of.get(i)
            if v and frame is not None and k is not None and self.kf.keys[k].extra:
                v = vis_at(self.kf.keys[k].extra, frame) > 0.004
            out[i] = v
        return out

    def posed(self, world, only=None):
        out = []
        for o in self.objects if only is None else only:
            if o["skin"] is None:
                m = world[o["node"]]
                out.append(o["verts"] @ m[:3, :3] + m[3, :3])
                continue
            node, w, local, off, tot = o["skin"]
            ms = np.stack(world)[node]
            pts = (np.einsum("ij,ijk->ik", local, ms[:, :3, :3]) + ms[:, 3, :3]) * w[:, None]
            out.append(np.add.reduceat(pts, off, axis=0) / tot[:, None])
        return out

    def last_frame(self):
        hi = 0.0
        for k in self.kf.keys:
            for t in (k.pos, k.rot, k.scale):
                if t.keys:
                    hi = max(hi, t.keys[-1][0])
            v = vis_rows(k.extra)
            if v:
                hi = max(hi, v[-1][0])
        for q in self.kf.sequences:
            hi = max(hi, q.start, q.end)
        return hi


def pull_in(kf):
    far = 9.0e5
    near, any_far = 0.0, False
    seen = [f for k in kf.keys for t in (k.pos, k.rot, k.scale) for f, _v in t.keys]
    seen += [r[0] for k in kf.keys for r in vis_rows(k.extra)] + [f for q in kf.sequences for f in (q.start, q.end)]
    for f in seen:
        if f < far:
            near = max(near, f)
        else:
            any_far = True
    if not any_far:
        return False
    d = 1.0e6 - math.ceil(near) - 2.0
    for k in kf.keys:
        for t in (k.pos, k.rot, k.scale):
            t.keys = [(f - d if f >= far else f, v) for f, v in t.keys]
        if any(r[0] >= far for r in vis_rows(k.extra)):
            raw = bytearray(k.extra)
            ty, n = struct.unpack_from("<2I", raw, 0)
            size = KF.SPLINE_TYPES[ty][0]
            for i in range(n):
                f = struct.unpack_from("<f", raw, 8 + i * size)[0]
                if f >= far:
                    struct.pack_into("<f", raw, 8 + i * size, f - d)
            k.extra = bytes(raw)
    for q in kf.sequences:
        q.start, q.end = (f - d if f >= far else f for f in (q.start, q.end))
        q.events = [int(e - d) if e >= far else e for e in q.events]
    return True


def vis_rows(raw):
    if not raw or len(raw) < 8:
        return []
    ty, n = struct.unpack_from("<2I", raw, 0)
    size = KF.SPLINE_TYPES.get(ty, (16, 1, ""))[0]
    if 8 + n * size > len(raw):
        return []
    return [struct.unpack_from("<2f", raw, 8 + i * size) for i in range(n)]


def vis_at(raw, frame):
    rows = vis_rows(raw)
    if not rows:
        return 1.0
    if frame <= rows[0][0]:
        return rows[0][1]
    for (f0, a), (f1, b) in zip(rows, rows[1:]):
        if f0 <= frame <= f1:
            return a if f1 - f0 < 1e-6 or (frame < f1 and (min(a, b) < 0.005 and max(a, b) > 0.995)) else a + (b - a) * (frame - f0) / (f1 - f0)
    return rows[-1][1]


def vis_add(raw, frames, value):
    ty, n = struct.unpack_from("<2I", raw, 0)
    size = KF.SPLINE_TYPES[ty][0]
    body = raw[8:8 + n * size]
    for f in frames:
        body += struct.pack("<2f", f, value) + b"\x00" * (size - 8)
    return struct.pack("<2I", ty, n + len(frames)) + body


def close(a, b, eps=1e-7):
    return all(abs(x - y) <= eps for x, y in zip(a, b))


def same_turn(a, b, eps=1e-13):
    return 1.0 - abs(sum(x * y for x, y in zip(a, b))) <= eps


def add_sequence(model, name, poses, step, ms, base_frame=None, events=()):
    kf = copy.deepcopy(model.kf)
    old = next((i for i, q in enumerate(kf.sequences) if q.name.lower() == name.lower()), None)
    end_old = math.ceil(model.last_frame())
    first = end_old + GAP
    frames = [first + i * step for i in range(len(poses))]
    bind = {}
    for ni in range(len(model.nodes)):
        k = model.key_of.get(ni)
        rows = [p[ni] for p in poses]
        rest = model.rest(ni)
        if k is None:
            if all(close(r[0], rest[0]) and same_turn(r[1], rest[1]) and close(r[2], rest[2]) for r in rows):
                continue
            key = KF.AnimKey()
            key.base_pos, key.base_rot, key.base_scale = rest
            kf.keys.append(key)
            bind[ni] = len(kf.keys) - 1
        else:
            key = kf.keys[k]
        for c, (track, base) in enumerate(((key.pos, key.base_pos), (key.rot, key.base_rot), (key.scale, key.base_scale))):
            vals = [r[c] for r in rows]
            still = (lambda v: same_turn(v, base)) if c == 1 else (lambda v: close(v, base))
            if not track.keys:
                if all(still(v) for v in vals):
                    continue
                track.keys = [(0.0, tuple(base)), (float(end_old + 1), tuple(base))]
            else:
                track.keys.append((float(max(end_old, track.keys[-1][0]) + 1), track.keys[-1][1]))
            last = track.keys[-1][1]
            out = []
            for f, v in zip(frames, vals):
                if c == 1:
                    v = qnorm(v)
                    if sum(a * b for a, b in zip(v, last)) < 0:
                        v = tuple(-x for x in v)
                    last = v
                out.append((float(f), tuple(float(x) for x in v)))
            eq = same_turn if c == 1 else close
            if len(out) > 2 and all(eq(v, out[0][1]) for _f, v in out):
                out = [out[0], out[-1]]
            track.keys.extend(out)
        if key.extra:
            key.extra = vis_add(key.extra, [float(first - 1), float(frames[-1] + 1)],
                                1.0 if vis_at(key.extra, base_frame if base_frame is not None else end_old) > 0.004 else 0.0)
    ev = [int(first + e) for e in events][:10]
    span = float(frames[-1] - first)
    if old is not None:
        q = kf.sequences[old]
        q.start, q.end, q.duration_ms, q.span = float(first), float(frames[-1]), float(ms), span
        q.events = (ev + [0] * 10)[:10]
    else:
        q = KF.Sequence(name, first, frames[-1], ms, events=ev)
        kf.sequences.append(q)
        old = len(kf.sequences) - 1
    if kf.bvols or kf.had_bvol_list or len(kf.sequences) == 1:
        lo, hi = bounds(model, poses)
        kf.had_bvol_list = True
        kf._sync_bvols()
        kf.bvols[old] = TA.bvol_payload((lo, hi))
    return kf, bind


def trio_names(name):
    m = re.match(r"(.+?)(_?)start$", name, re.I)
    if not m:
        return name + "_LOOP", name + "_STOP"
    low = name[-5:].islower()
    return tuple((m.group(1) + m.group(2))[:26] + (x.lower() if low else x) for x in ("LOOP", "STOP"))


def add_trio(kf, name, loop_ms=1000.0):
    i = next(i for i, q in enumerate(kf.sequences) if q.name.lower() == name.lower())
    q = kf.sequences[i]
    kf._sync_bvols()
    for nm, a, b, ms in zip(trio_names(name), (q.end - 1.0, q.end), (q.end, q.start), (loop_ms, q.duration_ms)):
        j = next((j for j, x in enumerate(kf.sequences) if x.name.lower() == nm.lower()), None)
        s = KF.Sequence(nm, a, b, ms, flags=q.flags)
        if j is None:
            kf.sequences.append(s)
            kf._sync_bvols()
            j = len(kf.sequences) - 1
        else:
            kf.sequences[j] = s
        if len(kf.bvols) > max(i, j):
            kf.bvols[j] = kf.bvols[i]


def bounds(model, poses):
    lo, hi = None, None
    for p in poses[::max(1, len(poses) // 12)] + [poses[-1]]:
        for v in model.posed(model.world(p)):
            a, b = v.min(0), v.max(0)
            lo = a if lo is None else np.minimum(lo, a)
            hi = b if hi is None else np.maximum(hi, b)
    if lo is None:
        return (-1.0, -1.0, -1.0), (1.0, 1.0, 1.0)
    pad = (hi - lo) * 0.05 + 0.05
    return tuple(float(x) for x in lo - pad), tuple(float(x) for x in hi + pad)


def move_first(kf, name):
    i = next((i for i, q in enumerate(kf.sequences) if q.name.lower() == name.lower()), None)
    if i is None or i == 0:
        return i is not None
    kf.sequences.insert(0, kf.sequences.pop(i))
    if len(kf.bvols) > i:
        kf.bvols.insert(0, kf.bvols.pop(i))
    return True


def static_pose(model):
    rest = [model.rest(i) for i in range(len(model.nodes))]
    w0 = model.world(rest)
    want = {}
    for o in sorted((o for o in model.objects if o["skin"]), key=lambda o: -len(o["verts"])):
        node, _w, local, off, _t = o["skin"]
        at = np.repeat(np.arange(len(off)), np.diff(np.append(off, len(node))))
        got = {}
        for i in set(node.tolist()):
            k = node == i
            if k.sum() < 4:
                continue
            a = np.column_stack((local[k], np.ones(int(k.sum()))))
            if np.linalg.svd(a - np.array([*a[:, :3].mean(0), 0.0]), compute_uv=False)[2] < 0.02:
                continue
            m = np.linalg.lstsq(a, o["verts"][at[k]], rcond=None)[0]
            if np.abs(a @ m - o["verts"][at[k]]).max() < 0.01:
                got[i] = np.column_stack((m, (0.0, 0.0, 0.0, 1.0)))
        both = [i for i in got if i in want]
        place = w0[o["node"]] if not want else np.linalg.inv(got[both[0]]) @ want[both[0]] if both else None
        if place is not None:
            for i, m in got.items():
                want.setdefault(i, m @ place)
    soft = [o for o in model.objects if o["skin"]]
    used = {i for o in soft for i in o["skin"][0].tolist()}
    if not want or len(want) < 0.4 * len(used) or sum(len(o["verts"]) for o in soft) < 0.25 * sum(len(o["verts"]) for o in model.objects):
        return None
    out = list(rest)
    w = [None] * len(rest)
    for i in model.order:
        p = model.parents[i]
        up = w[p] if p is not None and p != i else np.eye(4)
        if i in want:
            out[i] = tuple(tuple(float(c) for c in v) for v in split(want[i] @ np.linalg.inv(up)))
        w[i] = join(*out[i]) @ up
    return out


def dress(model, hide=(), tex=None):
    kf = copy.copy(model.kf)
    kf.keys = [copy.copy(k) for k in model.kf.keys]
    bind = {}
    want = {h.lower() for h in hide}
    gone = set()
    for i in model.order:
        p = model.parents[i]
        if (p in gone and p != i) or model.names[i].lower() in want or any(h.endswith("*") and model.names[i].lower().startswith(h[:-1]) for h in want):
            gone.add(i)
    off = struct.pack("<2I4f", 0, 2, 0.0, 0.0, float(math.ceil(model.last_frame()) + 1), 0.0)
    for i in sorted(gone):
        if not model.nodes[i].get("nverts"):
            continue
        k = model.key_of.get(i)
        if k is None:
            key = KF.AnimKey()
            key.base_pos, key.base_rot, key.base_scale = model.rest(i)
            kf.keys.append(key)
            bind[i] = len(kf.keys) - 1
        else:
            key = kf.keys[k]
        key.extra = off
    return kf, bind


def _bind(tree, model, bind):
    found = []

    def walk(ch):
        for k in ch.kids:
            if k.tag == KF.T_NODE:
                found.append(k)
            walk(k)
    walk(tree)

    def name_of(ch):
        for g in ch.kids:
            if g.tag == KF.T_NODE_NAME:
                return bytes(g.payload).split(b"\0")[0].decode("latin1", "ignore").strip()
        return ""
    if len(found) != len(model.nodes):
        raise ValueError("The parts of this model could not be matched up, so nothing was changed.")
    for ni, idx in bind.items():
        n = found[ni]
        if name_of(n) != (model.nodes[ni].get("name") or "").strip():
            raise ValueError("The part '%s' was not found in the model." % model.names[ni])
        g = next((g for g in n.kids if g.tag == KF.T_NODE_ANIM), None)
        if g is not None:
            g.payload = struct.pack("<I", idx)
        else:
            n.kids.append(KF._new_fa(n, idx))


def _retexture(tree, tex):
    want = {a.lower(): b for a, b in tex.items() if a.lower() != b.lower()}
    for k in tree.kids:
        if k.tag == b"\x55\x01":
            for c in k.kids:
                old, z, rest = bytes(c.payload).partition(b"\0")
                new = want.get(old.decode("latin-1").lower())
                if new:
                    c.payload = new.encode("latin-1", "ignore") + z + rest


def write(model, kf, bind, out, cls=None, tex=None):
    node, _ = AL._parse_chunk(model.data, model.start, model.end)
    tree = KF.replace_animation(AL._to_chunk(node), kf, W)
    if bind:
        _bind(tree, model, bind)
    if tex:
        _retexture(tree, tex)
    if cls:
        for k in tree.kids:
            if k.tag == b"\xE5\x02" and bytes(k.payload[:4]) == b"LPTA":
                parts = bytes(k.payload[4:]).split(b"\x00")
                while len(parts) < 2:
                    parts.append(b"")
                parts[1] = cls.encode("latin-1", "ignore")
                k.payload = b"LPTA" + b"\x00".join(parts)
                break
    body = W.serialize_sequence([tree], model.start)
    data = model.data[:model.start] + body + model.data[model.end:]
    tmp = out + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    try:
        got = TplModel(tmp, model)
        if len(got.nodes) != len(model.nodes) or len(got.kf.sequences) != len(kf.sequences) or len(got.kf.keys) != len(kf.keys):
            raise ValueError("The saved model did not read back the same, so nothing was changed.")
    except Exception:
        os.remove(tmp)
        raise
    os.replace(tmp, out)
    got.path = out
    st = os.stat(out)
    _remember((os.path.abspath(out).lower(), st.st_mtime_ns, st.st_size), got)
    return out


def missing_textures(model, folders):
    have = set()
    for d in folders:
        for _dp, _d, files in os.walk(d) if d and os.path.isdir(d) else ():
            have.update(os.path.splitext(f)[0].lower() for f in files if f.lower().endswith(".pct"))
    return [t for t in model.tex_names if t and t.lower() not in have]
