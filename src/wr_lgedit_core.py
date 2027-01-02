
from wr_sheets import tpl_sheets
import copy
import os
import wr_extrafiles as XF
import re
import sys
import json
import struct
import math
import fnmatch

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import obj_to_lg as W

try:
    import wr_lgtex as _LGTEX
except Exception:
    _LGTEX = None


class EdObject:
    __slots__ = ("name", "verts", "faces", "uv_points", "tex_id", "fc",
                 "script", "collide", "node_id", "extra_tex_ids",
                 "face_uvs", "face_tex_ids", "global_tex_id",
                 "lm_tex_id", "lm_render_id", "lm_face_uvs", "lm_uv_points",
                 "lm_tex_name", "raw_bytes", "raw_off", "edited", "origin",
                 "smooth_angle", "helper", "face_tex2", "load_state", "parent_name", "own_axes", "hidden")

    def __init__(self, name, verts, faces, uv_points=None, tex_id=0,
                 fc=0, script="", collide=True, node_id=0, extra_tex_ids=None,
                 face_uvs=None, face_tex_ids=None, global_tex_id=None,
                 lm_tex_id=None, lm_face_uvs=None, lm_uv_points=None,
                 lm_tex_name="", lm_render_id=None, raw_bytes=None, raw_off=0,
                 origin=None, face_tex2=None):
        self.name = name
        self.verts = verts
        self.faces = faces
        self.uv_points = uv_points or [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
        self.tex_id = tex_id
        self.extra_tex_ids = extra_tex_ids or []
        self.face_uvs = face_uvs or []
        self.face_tex_ids = face_tex_ids or []
        self.face_tex2 = face_tex2 or []
        self.global_tex_id = global_tex_id
        self.lm_tex_id = lm_tex_id
        self.lm_render_id = lm_render_id
        self.lm_face_uvs = lm_face_uvs or []
        self.lm_uv_points = lm_uv_points or []
        self.lm_tex_name = lm_tex_name or ""
        self.fc = fc
        self.script = script
        self.collide = collide
        self.node_id = node_id
        self.raw_bytes = raw_bytes
        self.raw_off = raw_off
        self.edited = False
        self.helper = False
        self.origin = tuple(origin) if origin else None
        self.smooth_angle = None
        self.load_state = None
        self.parent_name = None
        self.own_axes = None

    def pivot(self):
        return self.origin if self.origin is not None else self.center()

    def set_origin(self, mode="bbox", point=None):
        if mode == "clear":
            self.origin = None
        elif mode == "world":
            self.origin = (0.0, 0.0, 0.0)
        elif mode == "geometry":
            if self.verts:
                n = float(len(self.verts))
                self.origin = (sum(v[0] for v in self.verts) / n,
                               sum(v[1] for v in self.verts) / n,
                               sum(v[2] for v in self.verts) / n)
        elif mode == "point" and point is not None:
            self.origin = (float(point[0]), float(point[1]), float(point[2]))
        else:
            self.origin = self.center()
        return self.origin

    @property
    def has_diffuse(self):
        if self.global_tex_id is not None and self.global_tex_id >= 0:
            return True
        for t in (self.face_tex_ids or []):
            if t is not None and t >= 0:
                return True
        return False

    @property
    def is_domain(self):
        n = (self.name or "").lower()
        return ("&dom" in n) or self.fc == 0x39

    @property
    def no_collision(self):
        n = (self.name or "").lower()
        return "&nc" in n or "navarea" in n or "banarea" in n

    def bbox(self):
        if not self.verts:
            return (0, 0, 0), (0, 0, 0)
        xs = [v[0] for v in self.verts]
        ys = [v[1] for v in self.verts]
        zs = [v[2] for v in self.verts]
        return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))

    def center(self):
        lo, hi = self.bbox()
        return ((lo[0] + hi[0]) * 0.5, (lo[1] + hi[1]) * 0.5, (lo[2] + hi[2]) * 0.5)

    def translate(self, dx, dy, dz):
        self.verts = [(x + dx, y + dy, z + dz) for (x, y, z) in self.verts]
        if self.origin is not None:
            self.origin = (self.origin[0] + dx, self.origin[1] + dy,
                           self.origin[2] + dz)

    def rotate(self, axis, degrees, pivot=None):
        a = math.radians(float(degrees))
        if abs(a) < 1e-12:
            return
        ca, sa = math.cos(a), math.sin(a)
        px, py, pz = pivot if pivot is not None else self.pivot()
        ax = (axis or "y").lower()
        import wr_ownaxes as OA
        import wr_xform as X
        about = OA.WORLD["xyz".find(ax) if ax in ("x", "z") else 1]
        self.own_axes = OA.turned(OA.raw(self), lambda d: X._rotv(d, about, ca, sa))
        out = []
        for (x, y, z) in self.verts:
            rx, ry, rz = x - px, y - py, z - pz
            if ax == "x":
                out.append((px + rx, py + ry * ca - rz * sa, pz + ry * sa + rz * ca))
            elif ax == "z":
                out.append((px + rx * ca - ry * sa, py + rx * sa + ry * ca, pz + rz))
            else:
                out.append((px + rx * ca + rz * sa, py + ry, pz - rx * sa + rz * ca))
        self.verts = out

    def scale(self, sx, sy=None, sz=None, pivot=None):
        sy = sx if sy is None else sy
        sz = sx if sz is None else sz
        px, py, pz = pivot if pivot is not None else self.pivot()
        self.verts = [(px + (x - px) * sx,
                       py + (y - py) * sy,
                       pz + (z - pz) * sz) for (x, y, z) in self.verts]

    def flip_normals(self):
        nf = []
        for f in self.faces:
            if len(f) >= 6:
                nf.append((f[0], f[2], f[1], f[3], f[5], f[4]))
            else:
                nf.append((f[0], f[2], f[1]))
        self.faces = nf
        if self.face_uvs:
            self.face_uvs = [(u[0], u[2], u[1]) for u in self.face_uvs]

    def winding(self):
        if not self.verts or not self.faces:
            return ("flat", 0, 0)
        n = len(self.verts)
        cx = sum(v[0] for v in self.verts) / n
        cy = sum(v[1] for v in self.verts) / n
        cz = sum(v[2] for v in self.verts) / n
        out = inn = 0
        for f in self.faces:
            if f[0] >= n or f[1] >= n or f[2] >= n:
                continue
            a, b, c = self.verts[f[0]], self.verts[f[1]], self.verts[f[2]]
            ux, uy, uz = b[0]-a[0], b[1]-a[1], b[2]-a[2]
            vx, vy, vz = c[0]-a[0], c[1]-a[1], c[2]-a[2]
            nx, ny, nz = uy*vz-uz*vy, uz*vx-ux*vz, ux*vy-uy*vx
            fx = (a[0]+b[0]+c[0])/3 - cx
            fy = (a[1]+b[1]+c[1])/3 - cy
            fz = (a[2]+b[2]+c[2])/3 - cz
            d = nx*fx + ny*fy + nz*fz
            if abs(d) < 1e-9:
                continue
            if d > 0:
                out += 1
            else:
                inn += 1
        if out == 0 and inn == 0:
            return ("flat", 0, 0)
        return (("solid" if out >= inn else "hollow"), out, inn)


class EdSnia:
    __slots__ = ("name", "tpl", "cls", "pos", "scale", "script", "rot",
                 "edited", "hidden")

    IDENTITY = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)

    def __init__(self, name, tpl="", cls="", pos=(0.0, 0.0, 0.0),
                 scale=1.0, script="", rot=None):
        self.name = name
        self.tpl = tpl
        self.cls = cls
        self.pos = pos
        self.scale = scale
        self.script = script
        self.edited = False
        self.rot = tuple(rot) if rot else EdSnia.IDENTITY

    @property
    def yaw(self):
        return snia_heading(self)

    def set_yaw(self, deg):
        set_snia_heading(self, deg)

    @property
    def forward(self):
        return snia_forward(self)

    def matrix16(self):
        r = self.rot
        s = self.scale if self.scale else 1.0
        return [r[0]*s, r[1]*s, r[2]*s, 0.0,
                r[3]*s, r[4]*s, r[5]*s, 0.0,
                r[6]*s, r[7]*s, r[8]*s, 0.0,
                float(self.pos[0]), float(self.pos[1]), float(self.pos[2]), 1.0]


class EdLight:
    __slots__ = ("ltype", "name", "pos", "rgb", "near", "far", "cast_shadows",
                 "unlimited", "script", "layer", "targets", "flags", "cone", "axes", "hidden")

    def __init__(self, ltype, name, pos, rgb, near=200.0, far=600.0,
                 cast_shadows=True, unlimited=False):
        self.ltype = ltype
        self.name = name
        self.pos = pos
        self.rgb = rgb
        self.near = near
        self.far = far
        self.cast_shadows = cast_shadows
        self.unlimited = unlimited
        self.script = ""
        self.layer = 0
        self.targets = []
        self.flags = 0
        self.cone = (-1.0, -1.0)
        self.axes = None

    def file_flags(self):
        if str(self.ltype).lower() in ("ambient", "amb"):
            return self.flags
        fade = 2 if (self.flags & 2 or not self.flags or not self.unlimited) else 0
        return (self.flags & ~3) | fade | int(bool(self.cast_shadows))

    @property
    def period(self):
        for head, word in (("isDay", "day"), ("isNight", "night")):
            if _re_period(head).search(self.script or ""):
                return word
        return ""


def _re_period(key):
    import re
    return re.compile(r"\[DAY_NIGHT\][^\[]*\b%s\s*=\s*(?:1|yes|true)\b" % key, re.I)


class EdLpta:
    __slots__ = ("name", "raw", "payload", "payload_base")

    def __init__(self, name, raw):
        self.name = name
        self.raw = raw
        self.payload = b""
        self.payload_base = 0


from wr_scenenodes import EdNode, areas as node_areas
import wr_scenenodes as _SN


class EditorDoc:

    def __init__(self):
        self.textures = ["white"]
        self.objects = []
        self.snias = []
        self.lights = []
        self.lptas = []
        self.nodes = []
        self.node_offs = ()
        self.pending_actors = []
        self.camera_chunk = None
        self.pending_tpl_chunks = []
        self.tpl_overrides = {}
        self.tpl_renames = {}
        self.tpl_drops = {}
        self.tpl_scripts = {}
        self.tpl_script_edits = {}
        self.node_script_edits = {}
        self.music = ""
        self.global_sheet = ""
        self.grid = (24, 8, 24)
        self.global_detail_tex = None
        self.global_detail_scale = 1.0
        self.lightmap_names = []
        self.smooth_angle = None
        self.geometry_dirty = False
        self.lights_dirty = False
        self.lightmap_dirty = False
        self.tex_layers = {}
        self.actor_meshes = []
        self.source_path = None
        self.dirty = False

    def tex_id(self, name):
        key = (name or "").strip()
        for i, t in enumerate(self.textures):
            if t.lower() == key.lower():
                return i
        self.textures.append(key)
        return len(self.textures) - 1

    def tex_name(self, idx):
        if not isinstance(idx, int):
            return "?"
        if 0 <= idx < len(self.textures):
            return self.textures[idx]
        return "?"

    def object_names(self):
        return [o.name for o in self.objects]

    def snia_names(self):
        return [s.name for s in self.snias]

    def light_names(self):
        return [lg.name for lg in self.lights]

    def all_names(self):
        return (set(self.object_names()) | set(self.snia_names())
                | set(self.light_names()) | {n.name for n in self.nodes}
                | {a.name for a in self.lptas} | set(self.tpl_drops)
                | {p.get("name", "") for p in self.pending_actors})

    def unique_object_name(self, name, stem=False):
        f = unique_name_from_stem if stem else unique_name
        return f(name, set(self.object_names()) | {n.name for n in self.nodes})

    def unique_snia_name(self, name, stem=False):
        f = unique_name_from_stem if stem else unique_name
        return f(name, set(self.snia_names()) | {a.name for a in self.lptas} | set(self.tpl_drops))

    def unique_light_name(self, name, stem=False):
        f = unique_name_from_stem if stem else unique_name
        return f(name, self.light_names())

    def mark_geometry_dirty(self):
        self.geometry_dirty = True
        self.dirty = True

    def add_box(self, name, x0, x1, y0, y1, z0, z1, tex="white", fc=0,
                script="", collide=True):
        v, f, uv = box_geom(x0, x1, y0, y1, z0, z1)
        o = EdObject(self.unique_object_name(name), v, f, uv,
                     tex_id=self.tex_id(tex), fc=fc,
                     script=script, collide=collide)
        self.objects.append(o)
        self.mark_geometry_dirty()
        return o

    def add_domain_quad(self, name, x0, x1, z0, z1, y=0.05, height=16,
                        script=None):
        v, f, uv = quad_footprint(x0, x1, z0, z1, y)
        if script is None:
            script = "[DOMAIN]\nheight = %g" % height
        o = EdObject(self.unique_object_name(name), v, f, uv,
                     tex_id=self.tex_id("white"), fc=0x39,
                     script=script, collide=False)
        self.objects.append(o)
        self.mark_geometry_dirty()
        return o

    def add_domain_shape(self, name, shape, cx, cz, hs, y=0.05, script=None):
        v, f, uv = domain_shape_geom(shape, cx, cz, hs, y)
        if script is None:
            script = "[DOMAIN]\nheight = 16"
        o = EdObject(self.unique_object_name(name), v, f, uv,
                     tex_id=self.tex_id("white"), fc=0x39,
                     script=script, collide=False)
        self.objects.append(o)
        self.mark_geometry_dirty()
        return o

    def add_primitive(self, kind, name, cx, cy, cz, size, tex="white"):
        s = size
        if kind == "box":
            v, f, uv = box_geom(cx - s, cx + s, cy - s, cy + s, cz - s, cz + s)
        elif kind == "plane":
            v, f, uv = plane_geom(cx - s, cx + s, cz - s, cz + s, y=cy)
        elif kind == "cylinder":
            v, f, uv = cylinder_geom(cx, cz, s, cy - s, cy + s)
        elif kind == "disc":
            v, f, uv = disc_geom(cx, cz, s, y=cy)
        elif kind == "sphere":
            v, f, uv = sphere_geom(cx, cy, cz, s)
        elif kind == "cone":
            v, f, uv = cone_geom(cx, cz, s, cy - s, cy + s)
        else:
            v, f, uv = box_geom(cx - s, cx + s, cy - s, cy + s, cz - s, cz + s)
        o = EdObject(self.unique_object_name(name), v, f, uv,
                     tex_id=self.tex_id(tex))
        self.objects.append(o)
        self.mark_geometry_dirty()
        return o

    def add_obj_import(self, path, name=None, tex="white"):
        v, f, uv = load_obj_mesh(path)
        if not v:
            return None
        nm = name or os.path.splitext(os.path.basename(path))[0]
        o = EdObject(self.unique_object_name(nm), v, f, uv,
                     tex_id=self.tex_id(tex))
        self.objects.append(o)
        self.mark_geometry_dirty()
        return o

    def add_mesh_import(self, mesh, name=None, tex="white", fallback_tex=None):
        if not mesh or not mesh.verts or not mesh.faces:
            return None
        nm = name or mesh.name
        base = self.tex_id(fallback_tex or tex)
        lower = {t.lower(): i for i, t in enumerate(self.textures)}
        resolved = {}
        for m in set(mesh.face_mats):
            if not m:
                continue
            want = mesh.materials.get(m, m)
            resolved[m] = (lower[want.lower()] if want.lower() in lower
                           else self.tex_id(want))
        ftex = [resolved.get(m, base) for m in mesh.face_mats]
        if len(ftex) < len(mesh.faces):
            ftex += [base] * (len(mesh.faces) - len(ftex))
        faces = list(mesh.faces)
        if len(set(ftex)) > 1:
            order = sorted(range(len(faces)), key=lambda i: (ftex[i], i))
            faces = [faces[i] for i in order]
            ftex = [ftex[i] for i in order]
        distinct = set(ftex)
        o = EdObject(self.unique_object_name(nm), list(mesh.verts),
                     faces, list(mesh.uv_points),
                     tex_id=(ftex[0] if len(distinct) == 1 else base),
                     face_tex_ids=(list(ftex) if len(distinct) > 1 else []),
                     global_tex_id=(ftex[0] if len(distinct) == 1 else None))
        o.face_uvs = [(f[3], f[4], f[5]) for f in faces]
        self.objects.append(o)
        self.mark_geometry_dirty()
        return o

    def snia_uses_external_tpl(self, s):
        t = (getattr(s, "tpl", "") or "").strip().lower()
        if not t:
            return False
        try:
            import wrclass
            if wrclass.should_show_tpl(t):
                return True
        except Exception:
            pass
        if t.startswith("item_") or t.endswith("item"):
            return True
        if "ammo" in t or "trampolin" in t or t.startswith("pwp_"):
            return True
        if not (getattr(s, "cls", "") or "") and not t.startswith("actor_"):
            return True
        return False

    def snia_is_actor(self, s):
        return bool(getattr(s, "cls", "")) or bool(getattr(s, "tpl", ""))

    def tpl_shown(self, name):
        return self.tpl_renames.get(name or "", name or "")

    def tpl_source(self, name):
        for src, new in self.tpl_renames.items():
            if new == name:
                return src
        return name

    def actor_meshes_for(self, s):
        nm = getattr(s, "name", "")
        return [am for am in self.actor_meshes if am.actor == nm]

    def snia_describe(self, s):
        c = (getattr(s, "cls", "") or "").lower()
        table = {"button": "Lever (button)", "sob_tra_altar": "Altar",
                 "sob_tra_button": "Altar rune", "door": "Door",
                 "item": "Item pickup", "trampoline": "Trampoline"}
        if c in table:
            return table[c]
        if c.startswith("sob_"):
            return c.replace("sob_", "").replace("_", " ").title()
        if c:
            return c
        t = (getattr(s, "tpl", "") or "").lower()
        if not t:
            return "Anchor"
        if "trampolin" in t:
            return "Trampoline"
        if "ammo" in t:
            return "Ammo pickup"
        if "key" in t:
            return "Key pickup"
        if t.startswith("pwp_") or t.endswith("item") or t.startswith("item_"):
            return "Item pickup"
        return "Actor (%s)" % t

    def actor_catalog(self):
        cat = {}
        for s in self.snias:
            if not self.snia_is_actor(s):
                continue
            key = (s.cls or s.tpl or "").lower()
            if key:
                cat.setdefault(key, []).append(s)
        return cat

    def clone_actor(self, src, name=None, pos=None):
        nm = self.unique_snia_name(name or src.name)
        p = pos if pos is not None else (src.pos[0] + 4.0, src.pos[1],
                                         src.pos[2] + 4.0)
        s = EdSnia(nm, src.tpl, src.cls, p, src.scale, src.script,
                   rot=getattr(src, "rot", None))
        self.snias.append(s)
        self.dirty = True
        return s

    def add_snia(self, name, x, y, z, tpl="", cls="", scale=1.0, script=""):
        s = EdSnia(self.unique_snia_name(name), tpl, cls, (x, y, z), scale,
                   script)
        self.snias.append(s)
        self.dirty = True
        return s

    def add_light(self, name, x, y, z, rgb=(255, 255, 255), ltype="omni",
                  near=100.0, far=800.0):
        lg = EdLight(ltype, self.unique_light_name(name), (x, y, z), rgb,
                     near, far)
        self.lights.append(lg)
        self.dirty = True
        return lg


def box_geom(x0, x1, y0, y1, z0, z1):
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
         (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    uv = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    quads = [(0, 1, 2, 3), (5, 4, 7, 6), (4, 0, 3, 7),
             (1, 5, 6, 2), (3, 2, 6, 7), (4, 5, 1, 0)]
    f = []
    for a, b, c, d in quads:
        f.append((a, c, b, 0, 2, 1))
        f.append((a, d, c, 0, 3, 2))
    return v, f, uv


def quad_footprint(x0, x1, z0, z1, y):
    v = [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)]
    uv = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    f = [(0, 1, 2, 0, 1, 2), (0, 2, 3, 0, 2, 3)]
    return v, f, uv


def plane_geom(x0, x1, z0, z1, y=0.0):
    v = [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)]
    uv = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    f = [(0, 2, 1, 0, 2, 1), (0, 3, 2, 0, 3, 2)]
    return v, f, uv


def cylinder_geom(cx, cz, radius, y0, y1, segments=16):
    verts = []
    ring_b, ring_t = [], []
    for i in range(segments):
        a = 2.0 * math.pi * i / segments
        x = cx + radius * math.cos(a)
        z = cz + radius * math.sin(a)
        ring_b.append(len(verts)); verts.append((x, y0, z))
        ring_t.append(len(verts)); verts.append((x, y1, z))
    cb = len(verts); verts.append((cx, y0, cz))
    ct = len(verts); verts.append((cx, y1, cz))
    uv = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    faces = []
    for i in range(segments):
        j = (i + 1) % segments
        b0, b1 = ring_b[i], ring_b[j]
        t0, t1 = ring_t[i], ring_t[j]
        faces.append((b0, t1, b1, 0, 2, 1))
        faces.append((b0, t0, t1, 0, 3, 2))
        faces.append((cb, b0, b1, 0, 1, 2))
        faces.append((ct, t1, t0, 0, 1, 2))
    return verts, faces, uv


def disc_geom(cx, cz, radius, y=0.0, segments=24):
    verts = [(cx, y, cz)]
    for i in range(segments):
        a = 2.0 * math.pi * i / segments
        verts.append((cx + radius * math.cos(a), y, cz + radius * math.sin(a)))
    uv = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    faces = []
    for i in range(segments):
        j = (i + 1) % segments
        faces.append((0, 1 + j, 1 + i, 0, 1, 2))
    return verts, faces, uv


def sphere_geom(cx, cy, cz, radius, stacks=10, slices=14):
    verts = []
    for st in range(stacks + 1):
        phi = math.pi * st / stacks
        for sl in range(slices):
            th = 2.0 * math.pi * sl / slices
            x = cx + radius * math.sin(phi) * math.cos(th)
            y = cy + radius * math.cos(phi)
            z = cz + radius * math.sin(phi) * math.sin(th)
            verts.append((x, y, z))
    uv = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    faces = []
    for st in range(stacks):
        for sl in range(slices):
            a = st * slices + sl
            b = st * slices + (sl + 1) % slices
            c = (st + 1) * slices + sl
            d = (st + 1) * slices + (sl + 1) % slices
            faces.append((a, b, d, 0, 1, 2))
            faces.append((a, d, c, 0, 2, 3))
    return verts, faces, uv


def cone_geom(cx, cz, radius, y0, y1, segments=16):
    verts = []
    ring = []
    for i in range(segments):
        a = 2.0 * math.pi * i / segments
        ring.append(len(verts))
        verts.append((cx + radius * math.cos(a), y0, cz + radius * math.sin(a)))
    apex = len(verts); verts.append((cx, y1, cz))
    base = len(verts); verts.append((cx, y0, cz))
    uv = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    faces = []
    for i in range(segments):
        j = (i + 1) % segments
        faces.append((ring[i], apex, ring[j], 0, 1, 2))
        faces.append((base, ring[i], ring[j], 0, 1, 2))
    return verts, faces, uv


def load_obj_mesh(path):
    verts, uvs, faces = [], [], []
    with open(path, "r", errors="ignore") as fh:
        for line in fh:
            if line.startswith("v "):
                p = line.split()
                verts.append((float(p[1]), float(p[2]), float(p[3])))
            elif line.startswith("f "):
                idx = []
                for tok in line.split()[1:]:
                    vi = tok.split("/")[0]
                    if vi:
                        idx.append(int(vi) - 1)
                for k in range(1, len(idx) - 1):
                    faces.append((idx[0], idx[k], idx[k + 1], 0, 1, 2))
    uv = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    return verts, faces, uv


_NUM_SUFFIX_RE = re.compile(r"^(?P<base>.+)_(?P<n>\d+)$")


def unique_name(name, existing):
    existing = set(existing or ())
    if name not in existing:
        return name
    base = name
    m = _NUM_SUFFIX_RE.match(name or "")
    if m and m.group("base") in existing:
        base = m.group("base")
    i = 2
    while "%s_%d" % (base, i) in existing:
        i += 1
    return "%s_%d" % (base, i)


def unique_name_from_stem(stem, existing):
    existing = set(existing or ())
    if stem not in existing:
        return stem
    i = 2
    while "%s%d" % (stem, i) in existing:
        i += 1
    return "%s%d" % (stem, i)


def _unique_snia_name(name, existing):
    return unique_name(name, existing)


def snap(v, step):
    if step <= 0:
        return v
    return round(v / step) * step


TAG_OBJ_START   = b"\xF0\x00"
TAG_VERTS       = b"\xF1\x00"
TAG_NAME_ANCHOR = b"\xF4\x00"
TAG_NAME_PAD    = b"\xF6\x00"
TAG_FACE_0601   = b"\x06\x01"
TAG_FACE_FE     = b"\xFE\x00"
TAG_UV_POINTS   = b"\x03\x01"
TAG_UV_F3       = b"\xF3\x00"
TAG_TEX_HDR     = b"\x55\x01"
TAG_TEX_ENTRY_A = b"\x56\x01"
TAG_TEX_ENTRY_PAD = b"\x57\x01"
TAG_TEX_ENTRY_B = b"\x58\x01"
TAG_SNIA_HEADER = b"\xB8\x01"
TAG_SNIA_ENTRY  = b"\xB9\x01"
TAG_SNIA_SCRIPT = b"\xBA\x01"
TAG_SPLIT_ALLOC = b"\x04\x01"
TAG_TEX_ASSIGN  = b"\x0A\x01"
TAG_FC          = b"\xFC\x00"
OBJECT_NAME_RADIUS = 1024
MAX_VERTS = 1_000_000


def _clean_script(text):
    if not text:
        return ""
    t = text.replace("\r\n", "\n").replace("\r", "\n")
    t = "".join(c for c in t if c >= " " or c in "\n\t")
    lines = [ln.rstrip() for ln in t.split("\n")]
    out = []
    for ln in lines:
        if ln == "" and out and out[-1] == "":
            continue
        out.append(ln)
    return "\n".join(out).strip()


def _cstr(data, off):
    end = data.find(b"\x00", off)
    if end == -1:
        end = len(data)
    return data[off:end].decode("ascii", "ignore"), end


def _lightlist_is_sane(data):
    try:
        s, e = _find_toplevel(data, b"\x80\x02")
        if s is None:
            return True
        want = struct.unpack_from("<I", data, s + 6)[0]
        seen = 0
        p = s + 10
        while p + 6 <= e:
            end = struct.unpack_from("<I", data, p + 2)[0]
            if not (p + 6 <= end <= e):
                return False
            if data[p:p + 2] == b"\x81\x02":
                seen += 1
            p = end
        return p == e and seen == want
    except Exception:
        return False


def _no_progress(part, text):
    pass


def _load_lg_impl(path, progress=None):
    tell = progress or _no_progress
    tell(0.0, "Reading the file")
    data = open(path, "rb").read()
    doc = EditorDoc()
    doc._tell = tell
    tell(0.03, "Checking the file")
    doc.source_path = path
    doc._offset_fixes = 0
    doc._offset_fix_failed = False
    try:
        import wr_lgfix as _FX
        _fixed, _nfix, _fail = _FX.fix_stale_offsets(data)
        if _nfix and not _fail:
            doc._disk_bytes = data
            doc._offset_fixes = _nfix
            data = _fixed
        elif _fail:
            doc._offset_fix_failed = True
    except Exception:
        pass
    doc._source_bytes = data

    try:
        names, layers = _scan_textures_bytes(data, with_layers=True)
        if names:
            doc.textures = names
        doc.tex_layers = layers or {}
    except Exception:
        pass
    if "white" not in [t.lower() for t in doc.textures]:
        doc.textures.append("white")

    try:
        _read_objects_bytes(data, doc)
    except Exception as e:
        doc._load_warn = "object read: %r" % e

    try:
        _read_snia_bytes(data, doc)
    except Exception:
        pass

    try:
        _read_lights_bytes(data, doc)
    except Exception:
        pass

    try:
        _read_lpta(data, doc)
    except Exception:
        pass

    tell(0.33, "Reading actors")
    try:
        _read_actor_meshes(data, doc)
    except Exception as e:
        doc._actor_warn = repr(e)

    try:
        _read_lightmaps(data, doc)
    except Exception:
        pass

    try:
        doc.music = _read_music(data)
        doc.global_sheet = _read_global_sheet(data)
    except Exception:
        pass

    try:
        doc.tpl_scripts = read_template_scripts(data)
        doc.tpl_script_edits = {}
    except Exception:
        doc.tpl_scripts = {}
        doc.tpl_script_edits = {}

    tell(0.38, "Checking the objects")
    try:
        _repair_damaged_objects(doc)
    except Exception:
        pass

    try:
        _SN.read_nodes(data, doc)
        doc.node_offs = tuple(n.raw_off for n in doc.nodes)
    except Exception as e:
        doc._node_warn = repr(e)

    try:
        classify_helpers(doc)
    except Exception:
        pass

    try:
        import wr_liquid
        wr_liquid.classify_actor_meshes(doc)
    except Exception:
        pass

    try:
        import wr_animpreview as _AP
        if _AP.ANIM_START_FRAME_DEBUG is not None:
            doc.anim_posed = _AP.pose_actor_meshes(doc)
    except Exception:
        pass

    doc.dirty = False
    doc._source_object_count = sum(
        1 for o in doc.objects if getattr(o, "raw_bytes", None) is not None)
    for o in doc.objects:
        if getattr(o, "raw_bytes", None) is not None:
            o.load_state = _object_state(o)
    load_lightmap_opts(doc, path)
    if not _lightlist_is_sane(data):
        doc.lights_dirty = True
    del doc._tell
    return doc


HELPER_NAME_HINTS = ("navarea", "banarea", "nav_area", "ban_area",
                     "navcross", "spline", "path_", "waypoint")


def classify_helpers(doc):
    objs = getattr(doc, "objects", None) or []
    for o in objs:
        o.helper = False
    if len(objs) < 12:
        return 0
    named = _helper_names_referenced(doc)
    tex_names = [str(t).lower() for t in (doc.textures or [])]
    n = 0
    for o in objs:
        if o.is_domain:
            continue
        low = (o.name or "").lower()
        if low in named:
            o.helper = True
            n += 1
            continue
        if not any(h in low for h in HELPER_NAME_HINTS):
            continue
        ids = set()
        for t in ([o.tex_id, o.global_tex_id] + list(o.face_tex_ids or [])
                  + list(o.extra_tex_ids or [])):
            if isinstance(t, int) and 0 <= t < len(tex_names):
                ids.add(t)
        if ids and not all(tex_names[t] == "white" for t in ids):
                                                                             
                                                                             
                                                                               
                                                                            
                                                                            
                                         
            continue
        o.helper = True
        n += 1
    return n


_HELPER_KEY_RE = re.compile(
    r'(?:navArea|navBanCross|navCross|banArea)\s*(?:_\d+)?\s*=\s*"?([^"\r\n]+)"?',
    re.I)


def _helper_names_referenced(doc):
    out = set()
    sources = [getattr(s, "script", "") or ""
               for s in (getattr(doc, "snias", None) or [])]
    sources += [o.script or "" for o in (getattr(doc, "objects", None) or [])]
    sources += list((tpl_sheets(doc)).values())
    for text in sources:
        if not text:
            continue
        for m in _HELPER_KEY_RE.finditer(text):
            nm = m.group(1).strip().lower()
            if nm:
                out.add(nm)
    return out


def _f0_blob_is_sound(raw, obj_off):
    n = len(raw)

    def rec(s, e, depth):
        if depth > 24:
            return False
        p = s
        while p + 6 <= e:
            tag = raw[p:p + 2]
            ce = struct.unpack_from("<I", raw, p + 2)[0] - obj_off
            if ce < p + 6 or ce > e:
                return False
            body = p + 6
            cs = body + 4 if tag in _COUNT_HDR_TAGS else body
            if tag in _CONTAINER_TAGS and cs < ce:
                if (tag == TAG_FACE_0601 and _LGTEX is not None
                        and _LGTEX.face_table(raw, p, obj_off) is not None):
                    p = ce
                    continue
                if not rec(cs, ce, depth + 1):
                    return False
            p = ce
        return p == e

    if n < 6:
        return False
    ce = struct.unpack_from("<I", raw, 2)[0] - obj_off
    if ce != n:
        return False
    body = 6
    cs = body + 4 if raw[0:2] in _COUNT_HDR_TAGS else body
    return rec(cs, n, 0)


def _repair_damaged_objects(doc):
    fixed = []
    for o in doc.objects:
        raw = getattr(o, "raw_bytes", None)
        if not raw:
            continue
        if _f0_blob_is_sound(raw, getattr(o, "raw_off", 0)):
            continue
        o.raw_bytes = None
        o.edited = True
        fixed.append(o.name)
    if fixed:
        doc.geometry_dirty = True
        doc._repaired_objects = fixed
    return fixed


def _scan_textures_bytes(data, with_layers=False):
    n = len(data)
    th = data.find(TAG_TEX_HDR, 0, min(50, n))
    if th == -1:
        return ([], {}) if with_layers else []
    count = struct.unpack_from("<I", data, th + 6)[0] if th + 10 <= n else 0
    if not count or count <= 0 or count > 100000:
        return ([], {}) if with_layers else []
    names = []
    layers = {}
    off = th + 10
    read = 0
    while read < count and off + 6 <= n:
        if data[off:off + 2] != TAG_TEX_ENTRY_A:
            break
        e56 = struct.unpack_from("<I", data, off + 2)[0]
        nm, _z = _cstr(data, off + 6)
        idx = read
        names.append(nm)
        read += 1
        nm_end = off + 6 + len(nm) + 1
        entry_end = e56 if (off < e56 <= n) else nm_end
        p = nm_end
        if p + 6 <= entry_end and data[p:p + 2] == TAG_TEX_ENTRY_PAD:
            nlay = struct.unpack_from("<I", data, p + 6)[0] if p + 10 <= n else 0
            q = p + 10
            got = []
            for _ in range(min(nlay, 64)):
                if q + 6 > entry_end or data[q:q + 2] != TAG_TEX_ENTRY_B:
                    break
                e58 = struct.unpack_from("<I", data, q + 2)[0]
                ln, _z2 = _cstr(data, q + 6)
                if ln:
                    got.append(ln)
                q = e58 if (q < e58 <= n) else (q + 6 + len(ln) + 1)
            if got:
                layers[idx] = got
        off = entry_end
    if with_layers:
        return names, layers
    return names


def _find_objects_bytes(data):
    results = []
    n = len(data)
    i = 0
    while True:
        i = data.find(TAG_OBJ_START, i)
        if i == -1 or i + 8 > n:
            break
        if data[i + 6:i + 8] != TAG_NAME_ANCHOR:
            i += 1
            continue
        if i + 12 <= n:
            _e0 = struct.unpack_from("<I", data, i + 2)[0]
            _e4 = struct.unpack_from("<I", data, i + 8)[0]
            if not (0 < _e0 - _e4 < n):
                i += 1
                continue
        name_start = i + 12
        scan_end = min(n, name_start + 512)
        f1_pos = data.find(TAG_VERTS, name_start, scan_end)
        f6_pos = data.find(TAG_NAME_PAD, name_start, scan_end)
        if f6_pos != -1 and (f1_pos == -1 or f6_pos < f1_pos):
            i += 1
            continue
        name_limit = min(n, name_start + OBJECT_NAME_RADIUS)
        end = None
        k = name_start
        while k + 2 < name_limit:
            two = data[k:k + 2]
            if two == TAG_NAME_PAD:
                k += 2
                continue
            if two == TAG_VERTS:
                end = k
                break
            k += 1
        if end is None:
            i += 1
            continue
        name = data[name_start:end].split(b"\x00", 1)[0].decode("ascii", "ignore").strip()
        results.append((i, name, end))
        i = end + 2
    return results


def _extract_verts_bytes(data, f1):
    n = len(data)
    cp = f1 + 6
    if cp + 4 > n:
        return []
    vc = struct.unpack_from("<I", data, cp)[0]
    if not vc or vc <= 0 or vc >= MAX_VERTS:
        return []
    start = cp + 4
    need = vc * 12
    if start + need > n:
        return []
    return list(struct.iter_unpack("<fff", data[start:start + need]))


def _find_face_block(data, f1, block_end):
    n = len(data)
    p = f1
    guard = 0
    while p + 6 <= block_end and p + 6 <= n and guard < 100000:
        guard += 1
        end = struct.unpack_from("<I", data, p + 2)[0]
        if end <= p + 6 or end > block_end:
            break
        if data[p:p + 2] == TAG_FACE_0601:
            return p
        p = end
    return data.find(TAG_FACE_0601, f1, block_end)


def _walk_face_passes(data, f1, block_end):
    rec = face_pass_triples_by_chain(data, f1, block_end)
    if rec is not None:
        return [(v[0], v[1], v[2], passes) for v, passes in rec]

    out = []
    cpos = _find_face_block(data, f1, block_end)
    if cpos == -1 or cpos + 10 > len(data):
        return out
    fcount = struct.unpack_from("<I", data, cpos + 6)[0]
    if not fcount or fcount > 500000:
        return out
    n = len(data)
    p = cpos + 10
    TAG_FF = b"\xFF\x00"
    TAG_0001 = b"\x00\x01"
    for _ in range(fcount):
        ff = data.find(TAG_FF, p, block_end)
        if ff == -1:
            break
        tp = ff + 6
        if tp + 6 > n:
            break
        i0, i1, i2 = struct.unpack_from("<HHH", data, tp)
        q = tp + 6
        passes = []
        if data[q:q + 2] == TAG_0001:
            sub = struct.unpack_from("<I", data, q + 6)[0] if q + 10 <= n else 0
            base = q + 10
            if sub and 1 <= sub <= 64:
                for k in range(sub):
                    o = base + k * 6
                    if o + 6 > n:
                        break
                    passes.append(struct.unpack_from("<HHH", data, o))
                q = base + sub * 6
            else:
                q = base
        out.append((i0, i1, i2, passes))
        p = q
    return out


def _extract_faces_bytes(data, f1, block_end, vcount):
    out = []
    for i0, i1, i2, passes in _walk_face_passes(data, f1, block_end):
        uv = passes[0] if passes else (0, 1, 2)
        out.append((i0, i1, i2, uv[0], uv[1], uv[2]))
    return out


def _extract_uvpts_bytes(data, f1, block_end):
    n = len(data)
    p = f1
    while True:
        p = data.find(TAG_UV_POINTS, p, block_end)
        if p == -1:
            break
        cnt = struct.unpack_from("<I", data, p + 6)[0] if p + 10 <= n else 0
        if cnt and 0 < cnt <= 100000 and (p + 10 + cnt * 8) <= block_end:
            base = p + 10
            return list(struct.iter_unpack("<ff", data[base:base + cnt * 8]))
        p += 2
    return []


def _detect_face_mode_bytes(data, f1, block_end):
    cpos = data.find(TAG_FACE_0601, f1, block_end)
    if cpos == -1:
        return 1
    ff = data.find(b"\xFF\x00", cpos + 10, block_end)
    if ff == -1:
        return 1
    m = ff + 12
    if m + 10 <= block_end and data[m:m + 2] == b"\x00\x01":
        return 1
    return 1


def _face_chunk_by_chain(data, f1, block_end):
    end = min(block_end, len(data))
    p = f1
    guard = 0
    while p + 6 <= end and guard < 200000:
        guard += 1
        ce = struct.unpack_from("<I", data, p + 2)[0]
        if ce <= p or ce > end:
            return -1
        if data[p:p + 2] == TAG_FACE_0601:
            return p
        p = ce
    return -1


_FACE_MEMO = [None, {}]


def face_pass_triples_by_chain(data, f1, block_end):
    if type(data) is not bytes:
        return _face_pass_triples(data, f1, block_end)
    if _FACE_MEMO[0] is not data:
        _FACE_MEMO[:] = [data, {}]
    memo = _FACE_MEMO[1]
    key = (f1, block_end)
    if key not in memo:
        if len(memo) > 8:
            memo.clear()
        memo[key] = _face_pass_triples(data, f1, block_end)
    got = memo[key]
    return None if got is None else [[v, list(p)] for v, p in got]


def _face_rows(data, a, end):
    parts, p = [], a
    while p + 6 <= end and len(parts) < 12:
        tag = data[p:p + 2]
        if parts and tag == b"\xFF\x00":
            break
        ce = struct.unpack_from("<I", data, p + 2)[0]
        if ce <= p or ce > end:
            return None
        parts.append((p - a, tag, ce - a))
        p = ce
    size = p - a
    if not parts or parts[0][1] != b"\xFF\x00" or parts[0][2] < 12 or (end - a) % size:
        return None
    n = (end - a) // size
    if n < 8:
        return None
    import numpy as np
    rows = np.frombuffer(data, dtype=np.uint8, count=n * size, offset=a).reshape(n, size)
    base = a + size * np.arange(n, dtype=np.int64)
    seen = []

    def u32(at):
        return rows[:, at:at + 4].copy().view("<u4")[:, 0].astype(np.int64)

    def tri(at):
        return list(map(tuple, rows[:, at:at + 6].copy().view("<u2").tolist()))
    for at, tag, ce in parts:
        if (rows[:, at] != tag[0]).any() or (rows[:, at + 1] != tag[1]).any() or (u32(at + 2) != base + ce).any():
            return None
        if tag == b"\x00\x01":
            if ce - at < 10:
                return None
            cnt = u32(at + 6)
            k = int(cnt[0])
            if (cnt != k).any() or not 0 <= k <= 64:
                return None
            for i in range(k):
                o = at + 10 + i * 6
                if o + 6 > ce:
                    break
                seen.append(tri(o))
    vs = tri(6)
    if not seen:
        return [[v, []] for v in vs]
    return [[v, list(ps)] for v, ps in zip(vs, zip(*seen))]


def _face_pass_triples(data, f1, block_end):
    n = len(data)
    end = min(block_end, n)
    c601 = None
    p = f1
    guard = 0
    while p + 6 <= end and guard < 200000:
        guard += 1
        ce = struct.unpack_from("<I", data, p + 2)[0]
        if ce <= p or ce > end:
            return None
        if data[p:p + 2] == TAG_FACE_0601:
            c601 = (p, ce)
            break
        p = ce
    if c601 is None:
        return None
    if type(data) is bytes:
        out = _face_rows(data, c601[0] + 10, c601[1])
        if out is not None:
            return out

    out = []
    q = c601[0] + 10
    cur = None
    guard = 0
    while q + 6 <= c601[1] and guard < 1000000:
        guard += 1
        tag = data[q:q + 2]
        ce = struct.unpack_from("<I", data, q + 2)[0]
        if ce <= q or ce > c601[1]:
            return None
        if tag == b"\xFF\x00":
            if q + 12 <= n:
                cur = [struct.unpack_from("<HHH", data, q + 6), []]
                out.append(cur)
        elif tag == b"\x00\x01" and cur is not None:
            if q + 10 <= n:
                cnt = struct.unpack_from("<I", data, q + 6)[0]
                if 0 <= cnt <= 64:
                    base = q + 10
                    for i in range(cnt):
                        o = base + i * 6
                        if o + 6 > min(ce, n):
                            break
                        cur[1].append(struct.unpack_from("<HHH", data, o))
        q = ce
    return out


def _extract_lm_face_uvs_bytes(data, f1, block_end, vcount, face_count, mode):
    if _LGTEX is not None:
        got = _LGTEX.face_table(data, _face_chunk_by_chain(data, f1, block_end))
        if got is not None:
            return _LGTEX._rows(got[2][:face_count] if face_count else got[2])
    rec = face_pass_triples_by_chain(data, f1, block_end)
    if rec is not None:
        out = []
        for _verts, passes in rec[:face_count] if face_count else rec:
            out.append(passes[-1] if passes else (-1, -1, -1))
        return out

    out = []
    cpos = data.find(TAG_FACE_0601, f1, block_end)
    if cpos == -1:
        return out
    n = len(data)
    sub_stride = 10 if mode == 2 else 6
    skip = 14 if mode == 2 else 10
    TAG_FF = b"\xFF\x00"
    p = cpos + 10
    for _ in range(face_count):
        ff = data.find(TAG_FF, p, block_end)
        if ff == -1:
            break
        mtl = ff + 12
        lm = (-1, -1, -1)
        if mtl + 10 <= block_end and data[mtl:mtl + 2] == b"\x00\x01":
            sub = struct.unpack_from("<I", data, mtl + 6)[0] if mtl + 10 <= n else 0
            if sub and 1 <= sub <= 64:
                uv_base = ff + 12 + skip
                last_uv = uv_base + (sub - 1) * sub_stride
                if last_uv + 6 <= block_end:
                    a, b, c = struct.unpack_from("<HHH", data, last_uv)
                    lm = (a, b, c)
                p = uv_base + sub * sub_stride
                out.append(lm)
                continue
        out.append(lm)
        p = ff + 12
    return out


def _read_objects_bytes(data, doc):
    if _read_objects_via_parser(data, doc):
        return
    _read_objects_fallback(data, doc)


_PARSER = None
_PARSER_TRIED = False
PARSER_ERROR = None


def _get_parser():
    global _PARSER, _PARSER_TRIED, PARSER_ERROR
    if _PARSER_TRIED:
        return _PARSER
    _PARSER_TRIED = True
    _PARSER = None
    try:
        import sys as _sys
        if "wrui" not in _sys.modules:
            import types as _types
            stub = _types.ModuleType("wrui")
            stub.__getattr__ = lambda n: (lambda *a, **k: None)
            _sys.modules["wrui"] = stub
        import tpl_parser_ver4 as _P
        _PARSER = _P
        try:
            _P.FACE_DEBUG_ENABLED = False
        except Exception:
            pass
    except Exception as e:
        _PARSER = None
        PARSER_ERROR = "%s: %s" % (type(e).__name__, e)
    return _PARSER


def _read_objects_via_parser(data, doc):
    P = _get_parser()
    if P is None:
        return False
    try:
        obj_list = P.find_objects(data)
    except Exception:
        return False
    try:
        tex_names = P.scan_textures(data)[0] or []
    except Exception:
        tex_names = doc.textures
    lpta_spans = _lpta_spans(data)

    for (obj_off, name, name_end) in obj_list:
        if name.lower() == "root":
            continue
        if any(s <= obj_off < e for (s, e) in lpta_spans):
            continue
        block_end = len(data)
        for (s2, _n2, _e2) in obj_list:
            if s2 > obj_off and s2 < block_end:
                block_end = s2
        raw_obj_bytes = None
        try:
            if data[obj_off:obj_off + 2] == b"\xF0\x00" and obj_off + 6 <= len(data):
                f0_end = struct.unpack_from("<I", data, obj_off + 2)[0]
                if obj_off < f0_end <= len(data):
                    raw_obj_bytes = data[obj_off:f0_end]
        except Exception:
            raw_obj_bytes = None
        f1 = data.find(b"\xF1\x00", name_end, block_end)
        if f1 == -1:
            continue
        try:
            verts = P.extract_vertices(data, f1)
        except Exception:
            verts = []
        if not verts:
            continue
        nv = len(verts)
        try:
            mode = P.detect_obj_face_type(data, f1, block_end)
        except Exception:
            mode = 1
        try:
            faces, uvs, face_off, count_off, max_uv, _fcs, _n, tex_ids, last_face_p, lm_uvs =\
                P.extract_faces(data, f1, block_end, nv, mode)
        except Exception:
            faces, uvs, max_uv, last_face_p, tex_ids, lm_uvs = [], [], 0, -1, [], []
        if mode == 1 and faces:
            try:
                ranges = P.extract_split_face_ranges(data, f1, block_end,
                                                     len(faces), len(tex_names))
                for base, run, tid, _lm in ranges:
                    if tid is not None:
                        for fi in range(base, min(base + run, len(faces))):
                            a, b, c = faces[fi][0], faces[fi][1], faces[fi][2]
                            faces[fi] = (a, b, c, tid)
            except Exception:
                pass
        try:
            uv_points, uv_off, _uvc = P.extract_uv_points(data, f1, block_end,
                                                          mode, max_uv, last_face_p)
        except Exception:
            uv_points, uv_off = [], None
        global_tex_id = None
        if mode == 1 and uv_off is not None:
            try:
                gtid, _ = P.extract_texture_assignment(data, uv_off, block_end, radius=2048)
                if gtid is not None and 0 <= gtid < len(tex_names):
                    global_tex_id = gtid
            except Exception:
                pass
        script = ""
        try:
            scr = P.extract_domain_scripts(data, f1, block_end)
            if scr:
                script = scr[0]
        except Exception:
            pass
        if not script:
            script = _read_obj_script_bytes(data, obj_off, block_end)
        fc = _read_fc_bytes(data, obj_off, block_end)
        prim = global_tex_id
        if prim is None:
            for f in faces:
                if len(f) > 3 and f[3] is not None and 0 <= f[3] < len(tex_names):
                    prim = f[3]; break
        if prim is None:
            prim = 0
        render_faces = []
        for fi, f in enumerate(faces):
            uv = uvs[fi] if fi < len(uvs) else (0, 1, 2)
            uv = tuple((x if (x is not None and x >= 0) else 0) for x in uv)
            render_faces.append((f[0], f[1], f[2], uv[0], uv[1], uv[2]))
        collide = "&nc" not in name.lower()
        lm_tid = None
        lm_render_id = None
        lm_name = ""
        lm_fuvs = []
        lm_pool = []
        try:
            import wrlightmap as _LM
            lm_map = getattr(doc, "_lm_index_map", None)
            lm_names_all = getattr(doc, "lightmap_names", None)
            if lm_map is None:
                lm_map, lm_names_all = _LM.scan_lightmaps(data)
                doc._lm_index_map = lm_map
                doc.lightmap_names = list(lm_names_all or [])
            lm_names_all = doc.lightmap_names or []
            if lm_map:
                lm_tid, lm_name = _LM.object_lightmap(data, obj_off, block_end,
                                                      lm_map, len(tex_names))
                if lm_tid is not None and lm_name:
                    lm_fuvs = list(lm_uvs)
                    lm_pool = _LM.lightmap_uv_pool(data, f1, block_end)
                    if lm_name in lm_names_all:
                        lm_render_id = len(tex_names) + lm_names_all.index(lm_name)
        except Exception:
            lm_tid, lm_render_id, lm_name, lm_fuvs, lm_pool = None, None, "", [], []

        eo = EdObject(name, verts, render_faces,
                      uv_points or [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
                      tex_id=max(0, prim), fc=fc, script=script, collide=collide,
                      face_uvs=[tuple((x if (x is not None and x >= 0) else 0) for x in u) for u in uvs],
                      face_tex_ids=[(f[3] if (len(f) > 3 and f[3] is not None
                                              and 0 <= f[3] < len(tex_names)) else None)
                                    for f in faces],
                      global_tex_id=global_tex_id,
                      lm_tex_id=lm_tid, lm_face_uvs=lm_fuvs, lm_uv_points=lm_pool,
                      lm_tex_name=lm_name or "", lm_render_id=lm_render_id,
                      face_tex2=read_face_tex2(data, f1, block_end, len(faces),
                                               len(tex_names), lm_tid,
                                               lightmap_tex_ids(doc)),
                      raw_bytes=raw_obj_bytes, raw_off=obj_off)
        doc.objects.append(eo)
    return True


def _lpta_spans(data):
    spans = []
    i = 0
    n = len(data)
    while True:
        i = data.find(b"\xEA\x01", i)
        if i == -1:
            break
        e = struct.unpack_from("<I", data, i + 2)[0] if i + 6 <= n else 0
        if i < e <= n and (data[i + 6:i + 8] == b"\xE4\x02"
                           or data[i + 10:i + 12] == b"\xE4\x02"):
            spans.append((i, e)); i = e
        else:
            i += 2
    return spans


def _read_objects_fallback(data, doc):
    objs = _find_objects_bytes(data)
    n = len(data)
    starts = [s for (s, _, _) in objs] + [n]
    lpta_spans = _lpta_spans(data)
    lm_ids = None
    lm_ids_key = None

    def _in_lpta(off):
        return any(s <= off < e for (s, e) in lpta_spans)

    tell = getattr(doc, "_tell", _no_progress)
    for idx, (start, name, name_end) in enumerate(objs):
        if not idx % 50:
            tell(0.07 + 0.26 * idx / len(objs), "Reading objects  %d / %d" % (idx, len(objs)))
        if name.lower() == "root":
            continue
        if _in_lpta(start):
            continue
        block_end = starts[idx + 1]
        raw_obj_bytes = None
        try:
            if data[start:start + 2] == b"\xF0\x00" and start + 6 <= n:
                f0_end = struct.unpack_from("<I", data, start + 2)[0]
                if start < f0_end <= n:
                    raw_obj_bytes = data[start:f0_end]
        except Exception:
            raw_obj_bytes = None
        f1 = data.find(TAG_VERTS, name_end, block_end)
        if f1 == -1:
            continue
        verts = _extract_verts_bytes(data, f1)
        if not verts:
            continue

        global_tex_id = None
        face_tex_list = []
        faces = None
        uvpts = None
        _tex_names = doc.textures or []
        if _LGTEX is not None:
            try:
                global_tex_id, face_tex_list, p_faces, p_uvs, p_uvpts =\
                    _LGTEX.object_texture_ids(data, f1, block_end, len(_tex_names))
                if global_tex_id is not None and not (0 <= global_tex_id < len(_tex_names)):
                    global_tex_id = None
                if len(p_uvs) < len(p_faces):
                    p_uvs = list(p_uvs) + [(0, 1, 2)] * (len(p_faces) - len(p_uvs))
                if (-1, -1, -1) in p_uvs or any(None in uv for uv in p_uvs):
                    p_uvs = [tuple((x if (x is not None and x >= 0) else 0) for x in uv)
                             for uv in p_uvs]
                faces = [(f[0], f[1], f[2], uv[0], uv[1], uv[2])
                         for f, uv in zip(p_faces, p_uvs)]
                uvpts = p_uvpts
            except Exception:
                global_tex_id, face_tex_list, faces, uvpts = None, [], None, None

        if faces is None:
            faces = _extract_faces_bytes(data, f1, block_end, len(verts))
        if uvpts is None:
            uvpts = _extract_uvpts_bytes(data, f1, block_end)

        face_tex_ids = [(t if (t is not None and 0 <= t < len(_tex_names)) else None)
                        for t in face_tex_list]
        if len(face_tex_ids) < len(faces):
            face_tex_ids += [None] * (len(faces) - len(face_tex_ids))

        prim = global_tex_id
        if prim is None:
            for t in face_tex_ids:
                if t is not None:
                    prim = t
                    break
        if prim is None:
            prim = _read_object_tex_bytes(data, start, block_end, len(_tex_names))
        tex_id = prim if prim is not None else 0

        fc = _read_fc_bytes(data, start, block_end)
        script = _read_obj_script_bytes(data, start, block_end)
        collide = "&nc" not in name.lower()
        lm_tid = None
        lm_pool = []
        lm_fuvs = []
        lm_name = ""
        lm_render_id = None
        try:
            import wrlightmap as _LM
            lm_map = getattr(doc, "_lm_index_map", None)
            if lm_map is None:
                lm_map, lm_names = _LM.scan_lightmaps(data)
                doc._lm_index_map = lm_map
                doc.lightmap_names = list(lm_names or [])
            if lm_map:
                lm_tid, lm_name = _LM.object_lightmap(data, start, block_end,
                                                      lm_map, len(doc.textures))
                if lm_tid is not None and lm_name:
                    lm_pool = _LM.lightmap_uv_pool(data, f1, block_end)
                    mode = _detect_face_mode_bytes(data, f1, block_end)
                    lm_fuvs = _extract_lm_face_uvs_bytes(
                        data, f1, block_end, len(verts), len(faces), mode)
                    _all = doc.lightmap_names or []
                    if lm_name in _all:
                        lm_render_id = len(doc.textures) + _all.index(lm_name)
        except Exception:
            lm_tid, lm_pool, lm_fuvs, lm_name = None, [], [], ""
            lm_render_id = None

        ids_key = (len(doc.textures or ()), tuple(getattr(doc, "lightmap_names", None) or ()))
        if lm_ids_key != ids_key:
            lm_ids_key, lm_ids = ids_key, lightmap_tex_ids(doc)

        doc.objects.append(EdObject(
            name, verts, faces,
            uvpts or [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
            tex_id=max(0, tex_id), fc=fc, script=script, collide=collide,
            face_uvs=[(f[3], f[4], f[5]) if len(f) >= 6 else (0, 0, 0)
                      for f in faces],
            global_tex_id=global_tex_id,
            face_tex_ids=face_tex_ids,
            lm_tex_id=lm_tid, lm_uv_points=lm_pool, lm_face_uvs=lm_fuvs,
            lm_tex_name=lm_name or "", lm_render_id=lm_render_id,
            face_tex2=read_face_tex2(data, f1, block_end, len(faces),
                                     len(doc.textures), lm_tid, lm_ids),
            raw_bytes=raw_obj_bytes, raw_off=start))


def _read_object_tex_bytes(data, start, block_end, tex_count):
    p = data.find(TAG_TEX_ASSIGN, start, block_end)
    if p == -1 or p + 10 > len(data):
        return 0
    tid = struct.unpack_from("<i", data, p + 6)[0]
    return tid if 0 <= tid < tex_count else 0


def _child_chunk(data, f0, tag, block_end):
    n = len(data)
    if f0 + 6 > n or data[f0:f0 + 2] != b"\xF0\x00":
        return None
    f0_end = struct.unpack_from("<I", data, f0 + 2)[0]
    if not (f0 < f0_end <= n):
        return None
    p = f0 + 6
    guard = 0
    while p + 6 <= f0_end and guard < 100000:
        guard += 1
        ce = struct.unpack_from("<I", data, p + 2)[0]
        if ce <= p or ce > f0_end:
            return None
        if data[p:p + 2] == tag:
            return p
        p = ce
    return None


def _read_fc_bytes(data, start, block_end):
    p = _child_chunk(data, start, TAG_FC, block_end)
    if p is None:
        p = data.find(TAG_FC, start, block_end)
    if p == -1 or p is None or p + 10 > len(data):
        return 0
    try:
        return struct.unpack_from("<i", data, p + 6)[0]
    except Exception:
        return 0


def _is_psheet_at(data, p, limit):
    if p < 0 or p + 7 > limit:
        return None
    try:
        end = struct.unpack_from("<I", data, p + 2)[0]
    except Exception:
        return None
    if not (p + 6 < end <= limit) or data[end - 1:end] != b"\x00":
        return None
    txt = data[p + 6:end - 1]
    odd = sum(1 for c in txt if not (32 <= c < 127 or c in (9, 10, 13)))
    if odd and (odd * 20 > len(txt) or b"[" not in txt or b"]" not in txt or b"\x00" in txt):
        return None
    return txt


def _find_psheet(data, start, block_end):
    p = start
    while True:
        p = data.find(TAG_SNIA_SCRIPT, p, block_end)
        if p == -1:
            return -1
        if _is_psheet_at(data, p, block_end) is not None:
            return p
        p += 1


def _read_obj_script_bytes(data, start, block_end):
    fd = _child_chunk(data, start, b"\xFD\x00", block_end)
    if fd is not None:
        try:
            fd_end = struct.unpack_from("<I", data, fd + 2)[0]
            ba = data.find(b"\xBA\x01", fd + 6, min(fd_end, len(data)))
            if ba != -1:
                end = struct.unpack_from("<I", data, ba + 2)[0]
                if ba + 6 <= end <= fd_end:
                    return _clean_script(data[ba + 6:end].split(b"\x00", 1)[0].decode("latin1"))
        except Exception:
            pass
        return ""
    if _child_chunk(data, start, b"\xF4\x00", block_end) is not None:
        return ""
    ba = _find_psheet(data, start, block_end)
    if ba == -1:
        return ""
    txt = _is_psheet_at(data, ba, block_end) or b""
    return _clean_script(txt.decode("ascii", "ignore"))


def _snia_matches_source(sn, src_sn):
    if src_sn is None:
        return False
    if (sn.name, sn.tpl, sn.cls) != (src_sn.name, src_sn.tpl, src_sn.cls):
        return False
    if (sn.script or "") != (src_sn.script or ""):
        return False
    if abs(float(sn.scale) - float(src_sn.scale)) > 1e-6:
        return False
    for a, b in zip(sn.pos, src_sn.pos):
        if abs(float(a) - float(b)) > 1e-4:
            return False
    for a, b in zip(sn.rot or (), src_sn.rot or ()):
        if abs(float(a) - float(b)) > 1e-6:
            return False
    return True


def _light_matches_source(lg, src_lg):
    if src_lg is None:
        return False
    if (lg.name, lg.ltype) != (src_lg.name, src_lg.ltype):
        return False
    for a, b in zip(lg.pos, src_lg.pos):
        if abs(float(a) - float(b)) > 1e-4:
            return False
    for a, b in zip(lg.rgb, src_lg.rgb):
        if abs(float(a) - float(b)) > 0.5:
            return False
    if abs(float(lg.near) - float(src_lg.near)) > 1e-3:
        return False
    if abs(float(lg.far) - float(src_lg.far)) > 1e-3:
        return False
    if src_lg.flags and lg.file_flags() != src_lg.flags:
        return False
    return (lg.script, lg.layer, list(lg.targets)) == (
        src_lg.script, src_lg.layer, list(src_lg.targets))


def _light_extras(data, start, end, lg):
    p = start
    while p + 6 <= end:
        t, ce = struct.unpack_from("<HI", data, p)
        if t == 1 or not (p + 6 <= ce <= end):
            return
        if t == 0x281 and ce - p >= 14:
            lg.flags = struct.unpack_from("<I", data, p + 10)[0]
            if lg.flags and lg.ltype != "ambient":
                lg.cast_shadows = bool(lg.flags & 1)
                lg.unlimited = not lg.flags & 2
        elif t == 0x283 and ce - p >= 70:
            lg.axes = struct.unpack_from("<12f", data, p + 6)
        elif t == 0x286 and ce - p >= 14:
            lg.cone = struct.unpack_from("<2f", data, p + 6)
        elif t == 0x287 and ce - p >= 10:
            lg.layer = struct.unpack_from("<I", data, p + 6)[0]
        elif t == 0x288 and ce - p > 12:
            lg.script = data[p + 12:ce].split(b"\x00")[0].decode("latin-1")
        elif t == 0x348:
            import wr_actorlib as _ALn
            got = _ALn.name_list(data, p + 6, ce)
            lg.targets.extend(data[a + 10:b - 1].decode("latin-1")
                              for a, b in (got[1] if got else ()))
        p = ce


def source_snias(src_bytes):
    probe = EditorDoc()
    try:
        _read_snia_bytes(src_bytes, probe)
    except Exception:
        return []
    return probe.snias


def source_lights(src_bytes):
    probe = EditorDoc()
    try:
        _read_lights_bytes(src_bytes, probe)
    except Exception:
        return []
    return probe.lights


def _read_snia_bytes(data, doc):
    n = len(data)
    start, chunk_end = _find_toplevel(data, TAG_SNIA_HEADER)
    if start is None:
        return
    count = struct.unpack_from("<I", data, start + 6)[0] if start + 10 <= n else 0
    if not count or count <= 0 or count > 10000000:
        count = 0

    starts = []
    p = start + 10
    while True:
        b9 = data.find(TAG_SNIA_ENTRY, p, chunk_end)
        if b9 == -1:
            break
        if data[b9 + 6:b9 + 10] == b"SNIA":
            starts.append(b9)
            p = b9 + 10
        else:
            p = b9 + 2
    if not starts:
        return

    for idx, b9 in enumerate(starts):
        block_end = starts[idx + 1] if idx + 1 < len(starts) else chunk_end
        eo = struct.unpack_from("<I", data, b9 + 2)[0] if b9 + 6 <= n else 0
        if b9 < eo <= block_end:
            block_end = eo
        _read_one_snia(data, doc, b9, block_end, n)


def _read_one_snia(data, doc, b9, block_end, n):
    p = b9 + 6
    if data[p:p + 4] == b"SNIA":
        p += 4
    name, e1 = _cstr(data, p); p = e1 + 1
    tpl,  e2 = _cstr(data, p); p = e2 + 1
    cls,  e3 = _cstr(data, p); p = e3 + 1
    _unused, e4 = _cstr(data, p); p = e4 + 1
    pos3 = (0.0, 0.0, 0.0)
    scale = 1.0
    if p + 64 <= n:
        m = struct.unpack_from("<16f", data, p)
        pos3 = (m[12], m[13], m[14])
        scale = math.sqrt(m[0] * m[0] + m[1] * m[1] + m[2] * m[2]) or 1.0
    script = ""
    ba = _find_psheet(data, b9, block_end)
    if ba != -1:
        script = _clean_script(
            (_is_psheet_at(data, ba, block_end) or b"").decode("ascii", "ignore"))
    if name:
        rot = None
        if p + 64 <= n:
            m = struct.unpack_from("<16f", data, p)
            sc = scale if scale else 1.0
            rot = (m[0]/sc, m[1]/sc, m[2]/sc,
                   m[4]/sc, m[5]/sc, m[6]/sc,
                   m[8]/sc, m[9]/sc, m[10]/sc)
        doc.snias.append(EdSnia(name, tpl, cls, pos3, scale, script, rot=rot))


def _scan_textures(P, data):
    fn = getattr(P, "scan_textures", None)
    if fn is None:
        return ([], )
    res = fn(data)
    if isinstance(res, tuple):
        names = res[0]
    else:
        names = res
    out = []
    for t in names or []:
        if isinstance(t, str):
            out.append(t)
        elif isinstance(t, (tuple, list)) and t:
            out.append(str(t[0]))
    return (out, )


def _read_objects(P, data, doc):
    objs = P.find_objects(data)
    n = len(data)
    for (start, name, name_end) in objs:
        if name.lower() == "root":
            continue
        block_end = n
        for (s2, _n2, _e2) in objs:
            if s2 > start and s2 < block_end:
                block_end = s2
        f1 = data.find(P.TAG_VERTS, name_end, block_end)
        if f1 == -1:
            continue
        verts = P.extract_vertices(data, f1)
        if not verts:
            continue
        faces, uvpts = _read_faces_uvs(P, data, f1, block_end, len(verts))
        tex_id = _read_object_tex(P, data, start, block_end, len(doc.textures))
        fc = _read_fc(P, data, start, block_end)
        script = ""
        scr = P.extract_domain_scripts(data, start, block_end)
        if scr:
            script = scr[0]
        collide = "&nc" not in name.lower()
        doc.objects.append(EdObject(
            name, verts, faces, uvpts or [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
            tex_id=max(0, tex_id), fc=fc, script=script, collide=collide))


def _read_faces_uvs(P, data, f1, block_end, vcount):
    faces = []
    uvpts = []
    try:
        fdata = P.extract_faces_f2(data, f1, block_end, vcount)
        for fr in fdata or []:
            if len(fr) >= 6:
                faces.append(tuple(fr[:6]))
            elif len(fr) >= 3:
                faces.append((fr[0], fr[1], fr[2], 0, 1, 2))
    except Exception:
        pass
    try:
        uvpts = P.extract_uv_points_f3(data, f1, block_end) or []
    except Exception:
        uvpts = []
    return faces, uvpts


def _read_object_tex(P, data, start, block_end, tex_count):
    p = data.find(P.TAG_TEX_ASSIGN, start, block_end)
    if p == -1:
        return 0
    tid = struct.unpack_from("<i", data, p + 6)[0] if p + 10 <= len(data) else 0
    if 0 <= tid < tex_count:
        return tid
    return 0


def _read_fc(P, data, start, block_end):
    fc_tag = b"\xFC\x00"
    p = _child_chunk(data, start, fc_tag, block_end)
    if p is None:
        p = data.find(fc_tag, start, block_end)
    if p == -1 or p is None or p + 10 > len(data):
        return 0
    try:
        return struct.unpack_from("<i", data, p + 6)[0]
    except Exception:
        return 0


def _read_snia(P, data, doc):
    count, entries, _ = P.parse_lg_snia(data)
    for e in entries or []:
        name = (e.get("name") or "").strip()
        if not name:
            continue
        m = e.get("matrix")
        if m and len(m) >= 15:
            pos = (m[12], m[13], m[14])
            scale = math.sqrt(m[0] * m[0] + m[1] * m[1] + m[2] * m[2]) or 1.0
        else:
            pos = e.get("pos") or (0.0, 0.0, 0.0)
            scale = 1.0
        script = ""
        ps = e.get("psheet") or e.get("script")
        if isinstance(ps, str):
            script = ps
        elif isinstance(ps, (list, tuple)) and ps:
            script = ps[0]
        doc.snias.append(EdSnia(
            name, e.get("tpl") or e.get("name_tpl") or "",
            e.get("cls") or e.get("name_class") or "",
            pos, scale, script))


_TOPLEVEL_TAGS = (b"\x55\x01", b"\x1F\x02", b"\xF0\x00", b"\xEA\x01",
                  b"\xB8\x01", b"\x80\x02", b"\x1D\x02", b"\x1E\x02",
                  b"\xAC\x03", b"\x01\x00")


def _toplevel_chunks(data):
    out = []
    n = len(data)
    off = 0
    while off + 6 <= n:
        tag = data[off:off + 2]
        end = struct.unpack_from("<I", data, off + 2)[0]
        if tag in _TOPLEVEL_TAGS and off < end <= n:
            out.append((tag, off, end))
            off = end
            continue
        nxt = None
        for t in _TOPLEVEL_TAGS:
            if t == b"\x01\x00":
                continue
            p = off
            while True:
                p = data.find(t, p + 1)
                if p == -1 or p + 6 > n:
                    break
                e = struct.unpack_from("<I", data, p + 2)[0]
                if p < e <= n and (e - p) >= 6:
                    if nxt is None or p < nxt:
                        nxt = p
                    break
                p += 1
        if nxt is None or nxt <= off:
            break
        off = nxt
    return out


def _find_toplevel(data, tag):
    for t, s, e in _toplevel_chunks(data):
        if t == tag:
            return s, e
    return None, None


def _read_lights_bytes(data, doc):
    n = len(data)
    start, chunk_end = _find_toplevel(data, b"\x80\x02")
    if start is None:
        return
    count = struct.unpack_from("<I", data, start + 6)[0] if start + 10 <= n else 0
    if not count or count <= 0 or count > 100000:
        return
    TMAP = {0: "omni", 1: "spot", 2: "ambient"}
    p = start + 10
    for _ in range(count):
        t81 = data.find(b"\x81\x02", p, chunk_end)
        while t81 != -1 and data[t81 + 14:t81 + 16] != b"\x82\x02":
            t81 = data.find(b"\x81\x02", t81 + 1, chunk_end)
        if t81 == -1:
            break
        ltype = struct.unpack_from("<I", data, t81 + 6)[0] if t81 + 10 <= n else 0
        name = ""
        t82 = data.find(b"\x82\x02", t81, chunk_end)
        if t82 != -1:
            name, _e = _cstr(data, t82 + 6)
        pos = (0.0, 0.0, 0.0)
        t83 = data.find(b"\x83\x02", t81 + 20, chunk_end)
        if t83 != -1 and t83 + 6 + 64 <= n:
            m = struct.unpack_from("<16f", data, t83 + 6)
            pos = (m[12], m[13], m[14])
        rgb = (255, 255, 255)
        t84 = data.find(b"\x84\x02", max(t81, t83 + 70 if t83 != -1 else 0), chunk_end)
        if t84 != -1 and t84 + 6 + 12 <= n:
            r, g, b = struct.unpack_from("<fff", data, t84 + 6)
            wild = not all(-16.0 <= c <= 16.0 for c in (r, g, b))
            rgb = tuple(int(round((max(0.0, min(1.0, c)) if wild else c) * 255)) if c == c else 0
                        for c in (r, g, b))
        near, far = 200.0, 600.0
        t85 = data.find(b"\x85\x02", max(t81, t84 + 18 if t84 != -1 else 0), chunk_end)
        if t85 != -1 and t85 + 6 + 8 <= n:
            near, far = struct.unpack_from("<ff", data, t85 + 6)
        doc.lights.append(EdLight(TMAP.get(ltype, "omni"), name or "light",
                                  pos, rgb, near, far))
        _light_extras(data, t81, chunk_end, doc.lights[-1])
        anchor = t85 if t85 != -1 else t81
        term = data.find(b"\x01\x00", anchor, chunk_end)
        p = (term + 2) if term != -1 else (t81 + 2)


def _read_lpta(data, doc):
    tag_ea = b"\xEA\x01"
    try:
        for t, s, e in _toplevel_chunks(data):
            if t in (tag_ea, 0x01EA) and s + 6 <= e <= len(data):
                raw = data[s:e]
                if raw.find(b"LPTA") == -1:
                    continue
                a = EdLpta("lpta_%06x" % s, raw)
                m = raw.find(b"LPTA")
                nm_end = raw.find(b"\x00", m + 4)
                if nm_end != -1:
                    cand = raw[m + 4:nm_end].decode("ascii", "ignore").strip()
                    if cand:
                        a.name = cand
                a.payload = data[s + 6:e]
                a.payload_base = s + 6
                doc.lptas.append(a)
                return
    except Exception:
        pass
    i = 0
    while True:
        i = data.find(tag_ea, i)
        if i == -1:
            break
        end = struct.unpack_from("<I", data, i + 2)[0] if i + 6 <= len(data) else 0
        if end <= i or end > len(data):
            end = min(len(data), i + 64)
        raw = data[i:end]
        m = raw.find(b"LPTA")
        if m == -1:
            i = i + 2
            continue
        name = "lpta_%06x" % i
        nm_end = raw.find(b"\x00", m + 4)
        if nm_end != -1:
            cand = raw[m + 4:nm_end].decode("ascii", "ignore").strip()
            if cand:
                name = cand
        a = EdLpta(name, raw)
        a.payload = data[i + 6:end]
        a.payload_base = i + 6
        doc.lptas.append(a)
        i = end


def read_template_scripts(data):
    out = {}
    try:
        import wr_tplcheck as _TC
    except Exception:
        return out
    for name, r in _TC.check_level(data):
        if not r.psheet:
            out[name] = ""
            continue
        s, e = r.psheet
        out[name] = data[s + 6:e].split(b"\x00")[0].decode("latin-1", "ignore")
    return out


def template_script_chunk(data, s, e, text, W_mod=None, AL_mod=None):
    W_ = W_mod or W
    if AL_mod is None:
        import wr_actorlib as AL_mod
    node, _ = AL_mod._parse_chunk(data, s, e)
    if node is None or not node["kids"]:
        return None
    text = (text or "").strip()
    sheet = W_.property_sheet(text) if text else None

    kids = []
    replaced = False
    for k in node["kids"]:
        if k["tag"] == b"\xBA\x01" and not replaced:
            replaced = True
            if sheet is not None:
                kids.append(sheet)
            continue
        kids.append(AL_mod._to_chunk(k))
    if not replaced and sheet is not None:
        at = len(kids)
        for i, k in enumerate(node["kids"]):
            if k["tag"] == b"\x1D\x02":
                at = i
                break
        else:
            for i in range(len(kids) - 1, -1, -1):
                if node["kids"][i]["tag"] == b"\x01\x00":
                    at = i
                    break
        kids.insert(at, sheet)

    out = W_.Chunk(node["tag"], node["payload"])
    for k in kids:
        out.add(k)
    return out


def _node_name_of(n):
    for k in n.get("kids") or ():
        if k["tag"] == b"\xF4\x00":
            return bytes(k["payload"]).split(b"\x00")[0].decode("latin1", "ignore")
    return None


def _replace_sheet(n, sheet, W_, AL_mod, done):
    out = W_.Chunk(n["tag"], n["payload"])
    for k in n.get("kids") or []:
        if k["tag"] == b"\xBA\x01" and not done[0]:
            done[0] = True
            if sheet is not None:
                out.add(sheet)
            continue
        out.add(AL_mod._to_chunk(k))
    return out


def _rebuild_with_node_script(n, node_name, sheet, W_, AL_mod, hit):
    kids = n.get("kids") or []
    if not kids:
        return AL_mod._to_chunk(n)
    is_target = n["tag"] == b"\xF0\x00" and _node_name_of(n) == node_name and not hit[0]
    out = W_.Chunk(n["tag"], n["payload"])
    for k in kids:
        if is_target and not hit[0]:
            if k["tag"] == b"\xBA\x01":
                hit[0] = True
                if sheet is not None:
                    out.add(sheet)
                continue
            if k["tag"] == b"\xFD\x00" and any(x["tag"] == b"\xBA\x01" for x in (k.get("kids") or [])):
                done = [False]
                out.add(_replace_sheet(k, sheet, W_, AL_mod, done))
                hit[0] = done[0]
                continue
        out.add(_rebuild_with_node_script(k, node_name, sheet, W_, AL_mod, hit))
    return out


def node_script_chunk(data, s, e, node_name, text, W_mod=None, AL_mod=None):
    W_ = W_mod or W
    if AL_mod is None:
        import wr_actorlib as AL_mod
    node, _ = AL_mod._parse_chunk(data, s, e)
    if node is None:
        return None
    text = (text or "").strip()
    sheet = W_.property_sheet(text) if text else None
    hit = [False]
    out = _rebuild_with_node_script(node, node_name, sheet, W_, AL_mod, hit)
    return out if hit[0] else None


def instances_shadowing_template(doc):
    scripted = {n for n, t in (tpl_sheets(doc)).items()
                if (t or "").strip()}
    scripted |= {n for n, t in (getattr(doc, "tpl_script_edits", None) or {}).items()
                 if (t or "").strip()}
    out = []
    for s in (doc.snias or []):
        tn = (s.tpl or s.cls or "").strip()
        if tn in scripted and (s.script or "").strip():
            out.append((s.name, tn))
    return out


def parse_sheet_color(value):
    parts = []
    for tok in (value or "").split(","):
        tok = tok.strip()
        if not tok:
            break
        try:
            parts.append(float(tok))
        except ValueError:
            break
    if len(parts) >= 4:
        return (parts[1], parts[2], parts[3], parts[0])
    if len(parts) == 3:
        return (parts[0], parts[1], parts[2], 255.0)
    return None


def sheet_sections(text):
    out = {}
    cur = None
    for line in (text or "").splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            cur = out.setdefault(line[1:-1].strip().upper(), {})
        elif cur is not None and "=" in line:
            k, v = line.split("=", 1)
            cur[k.strip().lower()] = v.strip()
    return out


def fog_color(text):
    sec = sheet_sections(text).get("FOG")
    if not sec:
        return None
    c = parse_sheet_color(sec.get("color", ""))
    if c is None:
        return (0.6, 0.6, 0.7)
    return (min(1.0, c[0] / 255.0), min(1.0, c[1] / 255.0),
            min(1.0, c[2] / 255.0))


VOLUME_CLASSES = {"water", "lava"}


def template_volume(doc, tpl_name):
    scripts = dict(tpl_sheets(doc))
    scripts.update(getattr(doc, "tpl_script_edits", None) or {})
    txt = scripts.get(tpl_name)
    if txt is None:
        return None
    secs = sheet_sections(txt)
    col = fog_color(txt)
    if col is not None:
        return ("fog", col)
    cls = ""
    for s in (doc.snias or []):
        if (s.tpl or "") == tpl_name:
            cls = (s.cls or "").lower()
            break
    if cls in VOLUME_CLASSES or "WATER" in secs or "LAVA" in secs:
        return (cls or "water", (0.35, 0.6, 0.95))
    return None


def volume_templates(doc):
    out = {}
    for tn in (tpl_sheets(doc)):
        v = template_volume(doc, tn)
        if v:
            out[tn] = v
    return out


def read_named_selections(data):
    s, e = _find_toplevel(data, b"\x1D\x02")
    if s is None:
        return []
    out = []
    p = s + 10
    while p + 6 <= e:
        try:
            tag = struct.unpack_from("<H", data, p)[0]
            ce = struct.unpack_from("<I", data, p + 2)[0]
        except Exception:
            break
        if tag != 0x348 or not (p + 6 < ce <= e):
            break
        z = data.find(b"\x00", p + 10, ce)
        if z < 0:
            break
        name = data[p + 10:z].decode("latin-1", "ignore")
        members = []
        q = z + 1
        if q + 10 <= ce and struct.unpack_from("<H", data, q)[0] == 0x349:
            r = q + 10
            while r + 6 <= ce and struct.unpack_from("<H", data, r)[0] == 0x34A:
                me = struct.unpack_from("<I", data, r + 2)[0]
                if not (r + 6 < me <= ce):
                    break
                mz = data.find(b"\x00", r + 10, me)
                if mz < 0:
                    break
                members.append(data[r + 10:mz].decode("latin-1", "ignore"))
                r = me
        out.append((name, members))
        p = ce
    return out


def _read_global_sheet(data):
    s, e = _find_toplevel(data, b"\x1E\x02")
    if s is None:
        return ""
    ba = data.find(b"\xBA\x01", s + 6, e)
    if ba < 0:
        return ""
    end = struct.unpack_from("<I", data, ba + 2)[0]
    if not ba + 6 <= end <= e:
        end = e
    return data[ba + 6:end].split(b"\x00", 1)[0].decode("ascii", "ignore")


def split_sections(text):
    out = []
    cur_name = None
    cur = []
    for line in (text or "").splitlines():
        st = line.strip()
        if st.startswith("[") and st.endswith("]"):
            if cur or cur_name is not None:
                out.append((cur_name, "\n".join(cur)))
            cur_name = st[1:-1]
            cur = [line]
        else:
            cur.append(line)
    if cur or cur_name is not None:
        out.append((cur_name, "\n".join(cur)))
    return out


def merge_global_sheet(original, music):
    music = (music or "").strip()
    secs = split_sections(original or "")
    if not secs:
        return music
    for name, block in secs:
        if (name or "").upper() == "MUSIC" and _clean_script(block) == music:
            return original
    out = []
    replaced = False
    for name, block in secs:
        if (name or "").upper() == "MUSIC":
            if music and not replaced:
                out.append(music)
                replaced = True
            continue
        out.append(block)
    if music and not replaced:
        out.append(music)
    return "\n\n".join(x.strip("\n") for x in out if x.strip())


def _read_music(data):
    whole = _read_global_sheet(data)
    for name, block in split_sections(whole):
        if (name or "").upper() == "MUSIC":
            return _clean_script(block)
    return ""


class EdActorMesh:
    __slots__ = ("actor", "node", "verts", "faces",
                 "uv_points", "face_uvs", "face_tex_ids", "global_tex_id",
                 "lm_tex_id", "lm_uv_points", "lm_face_uvs", "_lm_name",
                 "f1_offset", "local_verts", "world_mat", "edited", "lm_dirty",
                 "node_mat", "inst_name", "role", "fog", "node_script",
                 "billboard", "frame_anim", "anim_phase",
                 "tex_names", "external", "blend_mode", "item_sheet",
                 "light_tint",
                 "probe_anchor", "no_probe", "portal_tex", "uv_warp_local",
                 "sfx_emitters", "spawned_by", "seq_verts", "seq_dur", "_seq_ref",
                 "fx_hidden", "new_node", "own_axes", "hidden")

    def __init__(self, actor, node, verts, faces, uv_points=None,
                 face_uvs=None, face_tex_ids=None, global_tex_id=None,
                 f1_offset=None, local_verts=None, world_mat=None,
                 lm_tex_id=None, lm_uv_points=None, lm_face_uvs=None,
                 lm_name=""):
        self.actor = actor
        self.node = node
        self.new_node = None
        self.own_axes = None
        self.verts = verts
        self.faces = faces
        self.uv_points = uv_points or []
        self.face_uvs = face_uvs or []
        self.face_tex_ids = face_tex_ids or []
        self.global_tex_id = global_tex_id
        self.lm_tex_id = lm_tex_id
        self.lm_uv_points = lm_uv_points or []
        self.lm_face_uvs = lm_face_uvs or []
        self._lm_name = lm_name or ""
        self.billboard = None
        self.frame_anim = None
        self.anim_phase = 0.0
        self.f1_offset = f1_offset
        self.local_verts = local_verts or []
        self.world_mat = world_mat
        self.edited = False
        self.lm_dirty = False
        self.node_mat = None
        self.inst_name = ""
        self.role = None
        self.fog = None
        self.node_script = ""
        self.tex_names = None
        self.external = False
        self.blend_mode = None
        self.item_sheet = None
        self.light_tint = None
        self.probe_anchor = None
        self.no_probe = False
        self.portal_tex = None
        self.uv_warp_local = None
        self.sfx_emitters = None
        self.spawned_by = None
        self.seq_verts = None
        self.seq_dur = 0.0
        self.fx_hidden = False

    @property
    def name(self):
        return "%s/%s" % (self.actor, self.shown_node)

    @property
    def shown_node(self):
        return self.new_node or self.node or ""

    @property
    def lm_tex_name(self):
        return self._lm_name or ""

    def bbox(self):
        if not self.verts:
            return (0, 0, 0), (0, 0, 0)
        xs = [v[0] for v in self.verts]
        ys = [v[1] for v in self.verts]
        zs = [v[2] for v in self.verts]
        return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))

    def center(self):
        lo, hi = self.bbox()
        return ((lo[0] + hi[0]) * 0.5, (lo[1] + hi[1]) * 0.5, (lo[2] + hi[2]) * 0.5)

    def translate(self, dx, dy, dz):
        self.verts = [(x + dx, y + dy, z + dz) for (x, y, z) in self.verts]


def _actor_split_runs(data, f1, nd_end, face_count, tex_count=None,
                      lm_indices=None, split=None):
    n = len(data)
    lm_set = set(lm_indices or ())

    def _ok(t):
        if t is None or t < 0 or t == 0xFFFF:
            return False
        return tex_count is None or t < tex_count

    if split is not None:
        s07, e07 = split
    else:
        p, s07, e07 = f1, -1, nd_end
        while True:
            p = data.find(b"\x07\x01", p, nd_end)
            if p == -1:
                break
            if p + 6 <= n:
                e = struct.unpack_from("<I", data, p + 2)[0]
                if p < e <= nd_end:
                    s07, e07 = p, e
                    break
            p += 2
        if s07 == -1:
            return []

    def _mtl_ids(q):
        if q + 10 > n:
            return []
        bend = struct.unpack_from("<I", data, q + 2)[0]
        if not (q < bend <= e07):
            return []
        ids, r = [], q + 10
        while r < bend and r + 10 <= n:
            tag = data[r:r + 2]
            nxt = struct.unpack_from("<I", data, r + 2)[0]
            if tag == b"\x0A\x01":
                ids.append(struct.unpack_from("<i", data, r + 6)[0])
            if not (r < nxt <= bend):
                break
            r = nxt
        return ids

    best = None
    a = s07
    while True:
        a = data.find(TAG_SPLIT_ALLOC, a, e07)
        if a == -1:
            break
        cand = a
        a += 2
        cnt = struct.unpack_from("<I", data, cand + 6)[0] if cand + 10 <= n else 0
        if not (1 <= cnt <= 4096):
            continue
        runs, q, ok = [], cand + 10, True
        for _ in range(cnt):
            e5 = data.find(b"\x05\x01", q, e07)
            if e5 == -1 or e5 + 14 > n:
                ok = False
                break
            base = struct.unpack_from("<I", data, e5 + 6)[0]
            run = struct.unpack_from("<I", data, e5 + 10)[0]
            if run <= 0 or base > face_count or base + run > face_count:
                ok = False
                break
            nxt5 = data.find(b"\x05\x01", e5 + 2, e07)
            hi = nxt5 if nxt5 != -1 else e07
            b01 = data.find(b"\x0B\x01", e5, hi)
            ids = _mtl_ids(b01) if b01 != -1 else []
            tid = next((t for t in ids if _ok(t) and t not in lm_set), None)
            lmid = None
            if len(ids) > 1:
                lmid = next((t for t in reversed(ids)
                             if _ok(t) and (not lm_set or t in lm_set)), None)
            runs.append((base, run, tid, lmid))
            q = e5 + 14
        if not ok or not runs:
            continue
        total = sum(r for _, r, _, _ in runs)
        if total == face_count:
            return sorted(runs)
        if best is None and total <= face_count:
            best = sorted(runs)
    return best or []


def _node_child_span(data, node_off, node_end, tag):
    p = node_off + 6
    end = min(node_end, len(data))
    guard = 0
    while p + 6 <= end and guard < 8192:
        guard += 1
        t = bytes(data[p:p + 2])
        try:
            ce = struct.unpack_from("<I", data, p + 2)[0]
        except struct.error:
            return None
        if not ce or ce <= p or ce > node_end:
            return None
        if t == TAG_OBJ_START:
            return None
        if t == tag:
            return (p, ce)
        p = ce
    return None


def _actor_material_passes(data, f1, nd_end, split=None):
    diff, lm = [], []
    n = len(data)
    if split is not None:
        s07, e07 = split
    else:
        p = f1
        s07 = -1
        while True:
            p = data.find(b"\x07\x01", p, nd_end)
            if p == -1:
                break
            if p + 6 <= n:
                e = struct.unpack_from("<I", data, p + 2)[0]
                if p < e <= nd_end:
                    s07, e07 = p, e
                    break
            p += 2
        if s07 == -1:
            return diff, lm
    q = s07
    while True:
        q = data.find(b"\x0B\x01", q, e07)
        if q == -1:
            break
        if q + 10 > n:
            break
        bend = struct.unpack_from("<I", data, q + 2)[0]
        if not (q < bend <= e07):
            q += 2
            continue
        ids = []
        r = q + 10
        while r < bend and r + 10 <= n:
            tag = data[r:r + 2]
            nxt = struct.unpack_from("<I", data, r + 2)[0]
            if tag == b"\x0A\x01":
                ids.append(struct.unpack_from("<i", data, r + 6)[0])
            if not (r < nxt <= bend):
                break
            r = nxt
        if ids:
            diff.append(ids[0])
            if len(ids) > 1:
                lm.append(ids[-1])
        q = bend
    return diff, lm


def _actor_uv_fallback(data, f1, nd_end, faces, tex_count=None,
                       lm_indices=None):
    uv_points = _extract_uvpts_bytes(data, f1, nd_end)
    face_uvs = []
    for f in faces:
        if len(f) >= 6:
            face_uvs.append((f[3], f[4], f[5]))
        else:
            face_uvs.append((0, 0, 0))

    def _ok(t):
        if t is None or t < 0:
            return False
        return tex_count is None or t < tex_count

    lm_set = set(lm_indices or ())
    face_tex = []
    runs = _actor_split_runs(data, f1, nd_end, len(faces), tex_count, lm_set)
    if runs:
        face_tex = [None] * len(faces)
        for base, run, tid, _lm in runs:
            if tid is None:
                continue
            for fi in range(base, min(base + run, len(faces))):
                face_tex[fi] = tid
        if not any(t is not None for t in face_tex):
            face_tex = []
    diff = [t for _b, _r, t, _l in runs if t is not None]
    lms = [l for _b, _r, _t, l in runs if l is not None]
    if not diff or not lms:
        d2, l2 = _actor_material_passes(data, f1, nd_end)
        diff = diff or d2
        lms = lms or l2
    gtid = next((t for t in diff if _ok(t) and t not in lm_set), None)
    lm_tex = next((t for t in lms if _ok(t) and (not lm_set or t in lm_set)),
                  None)
    if gtid is None:
        p = f1
        while True:
            p = data.find(TAG_TEX_ASSIGN, p, nd_end)
            if p == -1 or p + 10 > len(data):
                break
            t = struct.unpack_from("<i", data, p + 6)[0]
            if _ok(t) and t not in lm_set:
                gtid = t
                break
            p += 2
    return uv_points, face_uvs, face_tex, gtid, lm_tex


def _node_own_end(nodes, nd):
    end = nd["end"]
    lo, hi = nd["off"], end
    for other in nodes:
        o = other["off"]
        if lo < o < hi:
            hi = o
    return hi


def _actor_lightmap_data(data, f1, nd_end, faces):
    try:
        import wrlightmap
    except Exception:
        return [], []
    try:
        pool = wrlightmap.lightmap_uv_pool(data, f1, nd_end)
        if not pool:
            return [], []
        walked = _walk_face_passes(data, f1, nd_end)
        if len(walked) != len(faces):
            return [], []
        n = len(pool)
        per_face = []
        bad = 0
        for _i0, _i1, _i2, passes in walked:
            t = passes[-1] if len(passes) >= 2 else None
            if t is None or any(i is None or not (0 <= i < n) for i in t):
                per_face.append((-1, -1, -1))
                bad += 1
            else:
                per_face.append(t)
        if bad and (bad == len(walked) or bad * 20 > len(walked)):
            return [], []
        return pool, per_face
    except Exception:
        return [], []


def _node_verts_at(data, start, end):
    p = data.find(TAG_VERTS, start + 6, end)
    while p != -1:
        if p + 10 <= end:
            stop, n = struct.unpack_from("<II", data, p + 2)
            if p + 10 + n * 12 <= stop <= end:
                return p
        p = data.find(TAG_VERTS, p + 1, end)
    return -1


def _read_actor_meshes(data, doc):
    try:
        import wrtpl
    except Exception:
        return
    actors = wrtpl.extract_tpl_actors(data)
    if not actors:
        return
    wrtpl.link_actor_placements(data, actors)
    lm_idx, lm_names_by_idx = set(), {}
    try:
        import wrlightmap
        lm_names_by_idx = wrlightmap.scan_lightmaps(data)[0] or {}
        lm_idx = set(lm_names_by_idx.keys())
    except Exception:
        pass
    for a in actors:
        a_start, a_end = a["e4_offset"], a["end_offset"]
        nodes = wrtpl.parse_actor_nodes(data, a_start, a_end)
        placement = a.get("placement")
        pmat = None
        if placement and isinstance(placement, dict):
            pmat = placement.get("matrix")
        try:
            _stale = wrtpl.stale_placement_nodes(data, a, placement)
        except Exception:
            _stale = set()
        _bbmodes = _billboard_modes(nodes, _actor_class_of(doc, a["name"],
                                                           placement))
        for ni, nd in enumerate(nodes):
            if not nd.get("vert_count"):
                continue
            f1 = _node_verts_at(data, nd["off"], nd["end"])
            if f1 == -1:
                continue
            verts = _extract_verts_bytes(data, f1)
            if not verts:
                continue
            nd_end = nd["end"]
            faces = _extract_faces_bytes(data, f1, nd_end, len(verts))
            uv_points, face_uvs, face_tex, gtid = [], [], [], None
            lm_tex, lm_pool, lm_fuv = None, [], []
            P = _get_parser()
            if P is not None:
                try:
                    mode = P.detect_obj_face_type(data, f1, nd_end)
                    pf, puv, _fo, _co, maxuv, _fc, _n, _tids, lastp, _lm =\
                        P.extract_faces(data, f1, nd_end, len(verts), mode)
                    if pf:
                        faces = [(f[0], f[1], f[2]) + tuple(f[3:]) for f in pf]
                        face_uvs = [tuple((x if (x is not None and x >= 0) else 0)
                                          for x in u) for u in puv]
                        face_tex = [(f[3] if len(f) > 3 else None) for f in pf]
                    uv_points, uvoff, _c = P.extract_uv_points(
                        data, f1, nd_end, mode, maxuv, lastp)
                    if uvoff is not None:
                        g, _ = P.extract_texture_assignment(data, uvoff, nd_end,
                                                            radius=2048)
                        if g is not None and g >= 0:
                            gtid = g
                except Exception:
                    pass
            if not uv_points:
                uv_points, face_uvs, ftex, g2, lm2 = _actor_uv_fallback(
                    data, f1, nd_end, faces, len(doc.textures), lm_idx)
                if ftex:
                    face_tex = ftex
                if gtid is None:
                    gtid = g2
                if lm_tex is None:
                    lm_tex = lm2
            _split = _node_child_span(data, nd["off"], nd["end"], b"\x07\x01")
            if not any(t is not None and t >= 0 for t in (face_tex or [])):
                _runs = _actor_split_runs(data, f1, nd_end, len(faces),
                                          len(doc.textures), lm_idx,
                                          split=_split)
                if _runs:
                    _ft = [None] * len(faces)
                    for _b, _r, _t, _l in _runs:
                        if _t is None:
                            continue
                        for _i in range(_b, min(_b + _r, len(faces))):
                            _ft[_i] = _t
                    if any(t is not None for t in _ft):
                        face_tex = _ft
            if gtid is not None and not (0 <= gtid < len(doc.textures)):
                gtid = None
            if lm_tex is None:
                _d, _l = _actor_material_passes(data, f1, nd_end, split=_split)
                lm_tex = next((t for t in _l
                               if 0 <= t < len(doc.textures)
                               and (not lm_idx or t in lm_idx)), None)
            lm_pool, lm_fuv = _actor_lightmap_data(
                data, f1, _node_own_end(nodes, nd), faces)
            if lm_tex not in lm_idx:
                lm_tex, lm_pool, lm_fuv = None, [], []
            wm = wrtpl.actor_node_world_matrix_skipping(nodes, ni, _stale)
            wv = [_apply_mat(wm, x, y, z) for (x, y, z) in verts]
            if pmat:
                wv = [_apply_mat(pmat, x, y, z) for (x, y, z) in wv]
            full = wm
            if pmat:
                full = _mat_mul(wm, pmat)
            _am = EdActorMesh(
                a["name"], nd["name"], wv, faces,
                uv_points=uv_points, face_uvs=face_uvs,
                face_tex_ids=face_tex, global_tex_id=gtid,
                f1_offset=f1, local_verts=list(verts), world_mat=full,
                lm_tex_id=lm_tex, lm_uv_points=lm_pool, lm_face_uvs=lm_fuv,
                lm_name=lm_names_by_idx.get(lm_tex, ""))
            _am.node_mat = list(wm)
            _am.light_tint = _const_colour(data, nd)
            _am.billboard = _bbmodes.get(ni)
            _am.frame_anim, _am.anim_phase = _frame_anim_for(
                doc, a["name"], placement, nd["name"])
            _am.node_script = nd.get("script", "") or ""
            _am.inst_name = (placement or {}).get("name", "") or a["name"]
            doc.actor_meshes.append(_am)


def _const_colour(data, nd):
    try:
        at = _node_child_span(data, nd["off"], nd["end"], b"\xF8\x00")
    except (KeyError, TypeError):
        return None
    if at is None or at[0] + 10 > len(data):
        return None
    b, g, r = data[at[0] + 6:at[0] + 9]
    return None if min(r, g, b) == 255 else (r / 255.0, g / 255.0, b / 255.0)


def _billboard_modes(nodes, actor_class=""):
    try:
        import wr_runtime as _RT
    except Exception:
        return {}
    out = {}
    for i, nd in enumerate(nodes):
        m = _RT.name_billboard(nd.get("name") or "")
        if m:
            out[i] = m
    try:
        out.update(_RT.tree_leaf_billboards(nodes, actor_class))
    except Exception:
        pass
    return out


def _actor_class_of(doc, actor_name, placement):
    cls = (placement or {}).get("class") or ""
    if cls:
        return cls
    for s in (getattr(doc, "snias", None) or []) if doc is not None else ():
        if (s.tpl or "") == actor_name and s.cls:
            return s.cls
    return actor_name or ""


def _frame_anim_for(doc, actor_name, placement, node_name):
    try:
        import wr_runtime as _RT
    except Exception:
        return None, 0.0
    cls = _actor_class_of(doc, actor_name, placement)
    fa = _RT.class_frame_anim(cls, node_name or "")
    if fa is None:
        return None, 0.0
    inst = (placement or {}).get("name") or actor_name or ""
    return fa, _RT.instance_phase(inst)


def _class_blend_for(doc, actor_name, placement, node_name):
    try:
        import wr_runtime as _RT
    except Exception:
        return None
    return _RT.class_blend(_actor_class_of(doc, actor_name, placement),
                           node_name or "")


_SKIN_IDENTITY = (1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0,
                  0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0)


def build_actor_meshes(data, actor, doc=None, base_matrix=None,
                       tex_count=None, frame=None, hide_names=None):
    import wrtpl
    out = []
    a_start, a_end = actor["e4_offset"], actor["end_offset"]
    nodes = wrtpl.parse_actor_nodes(data, a_start, a_end)
    placement = actor.get("placement")
    pmat = placement.get("matrix") if isinstance(placement, dict) else None
    if base_matrix is not None:
        pmat = base_matrix
    try:
        _stale = (set() if base_matrix is not None
                  else wrtpl.stale_placement_nodes(data, actor, placement))
    except Exception:
        _stale = set()
    _posed = {}
    if frame is not None:
        try:
            _posed = wrtpl.pose_nodes(data, nodes, frame)
        except Exception:
            _posed = {}
    _hidden = set()
    if frame is not None:
        try:
            _hidden = wrtpl.node_hidden(data, nodes, frame)
        except Exception:
            _hidden = set()
    if hide_names:
        try:
            _hidden |= wrtpl.subtree_of(
                nodes, {i for i, n in enumerate(nodes)
                        if (n.get("name") or "") in hide_names})
        except Exception:
            pass

    def _world(ni):
        if _posed:
            return wrtpl.actor_node_world_matrix_posed(nodes, ni, _posed,
                                                       _stale)
        return wrtpl.actor_node_world_matrix_skipping(nodes, ni, _stale)

    _skins = []
    if frame is not None:
        try:
            _skins = wrtpl.read_skins(data)
        except Exception:
            _skins = []

    def _skinned(ni, nd, n_verts):
        si = nd.get("skin_no")
        if si is None or not (0 <= si < len(_skins)):
            return None
        sk = _skins[si]
        if sk.get("n_verts") != n_verts:
            return None
        try:
            return wrtpl.skin_positions(nodes, sk, _world)
        except Exception:
            return None
    _bbmodes = _billboard_modes(nodes, _actor_class_of(doc, actor["name"],
                                                       placement))
    if tex_count is not None:
        ntex = tex_count
    else:
        ntex = len(doc.textures) if doc is not None else 0
    lm_idx, lm_names_by_idx = set(), {}
    try:
        import wrlightmap
        lm_names_by_idx = wrlightmap.scan_lightmaps(data)[0] or {}
        lm_idx = set(lm_names_by_idx.keys())
    except Exception:
        pass
    P = _get_parser()
    for ni, nd in enumerate(nodes):
        if not nd.get("vert_count"):
            continue
        if ni in _hidden:
            continue
        f1 = _node_verts_at(data, nd["off"], nd["end"])
        if f1 == -1:
            continue
        verts = _extract_verts_bytes(data, f1)
        if not verts:
            continue
        _skin_v = _skinned(ni, nd, len(verts))
        if _skin_v:
            verts = _skin_v
        _node_mat = _SKIN_IDENTITY if _skin_v else None
        nd_end = _node_own_end(nodes, nd)
        faces = _extract_faces_bytes(data, f1, nd_end, len(verts))
        uv_points, face_uvs, face_tex, gtid = [], [], [], None
        lm_tex, lm_pool, lm_fuv = None, [], []
        _dev = dev_face_data(data, f1, nd_end)
        if _dev is not None:
            faces, face_uvs, face_tex, uv_points = _dev
            gtid = next((t for t in face_tex if t is not None), None)
            _wm = _node_mat or _world(ni)
            _wv = [_apply_mat(_wm, x, y, z) for (x, y, z) in verts]
            if pmat:
                _wv = [_apply_mat(pmat, x, y, z) for (x, y, z) in _wv]
            am = EdActorMesh(actor["name"], nd["name"], _wv, faces,
                             uv_points=uv_points, face_uvs=face_uvs,
                             face_tex_ids=face_tex, global_tex_id=gtid,
                             f1_offset=f1, local_verts=list(verts),
                             world_mat=(_mat_mul(_wm, pmat) if pmat else _wm))
            am.node_script = nd.get("script", "") or ""
            am.billboard = _bbmodes.get(ni)
            am.frame_anim, am.anim_phase = _frame_anim_for(
                doc, actor["name"], placement, nd["name"])
            am.blend_mode = _class_blend_for(doc, actor["name"], placement,
                                             nd["name"])
            out.append(am)
            continue
        if P is not None:
            try:
                mode = P.detect_obj_face_type(data, f1, nd_end)
                pf, puv, _fo, _co, maxuv, _fc, _n, _t, lastp, _lm =\
                    P.extract_faces(data, f1, nd_end, len(verts), mode)
                if pf:
                    faces = [(f[0], f[1], f[2]) + tuple(f[3:]) for f in pf]
                    face_uvs = [tuple((x if (x is not None and x >= 0) else 0)
                                      for x in u) for u in puv]
                    face_tex = [(f[3] if len(f) > 3 else None) for f in pf]
                uv_points, uvoff, _c = P.extract_uv_points(
                    data, f1, nd_end, mode, maxuv, lastp)
                if uvoff is not None:
                    g, _ = P.extract_texture_assignment(data, uvoff, nd_end,
                                                        radius=2048)
                    if g is not None and g >= 0:
                        gtid = g
            except Exception:
                pass
        if not uv_points:
            uv_points, face_uvs, ftex, g2, lm2 = _actor_uv_fallback(
                data, f1, nd_end, faces, ntex, lm_idx)
            if ftex:
                face_tex = ftex
            if gtid is None:
                gtid = g2
            if lm_tex is None:
                lm_tex = lm2
        _split = _node_child_span(data, nd["off"], nd["end"], b"\x07\x01")
        if not any(t is not None and t >= 0 for t in (face_tex or [])):
            _runs = _actor_split_runs(data, f1, nd_end, len(faces), ntex,
                                      lm_idx, split=_split)
            if _runs:
                _ft = [None] * len(faces)
                for _b, _r, _t, _l in _runs:
                    if _t is None:
                        continue
                    for _i in range(_b, min(_b + _r, len(faces))):
                        _ft[_i] = _t
                if any(t is not None for t in _ft):
                    face_tex = _ft
        if gtid is not None and ntex and not (0 <= gtid < ntex):
            gtid = None
        if lm_tex is None:
            _d, _l = _actor_material_passes(data, f1, nd_end, split=_split)
            lm_tex = next((t for t in _l if t >= 0 and (not ntex or t < ntex)
                           and (not lm_idx or t in lm_idx)), None)
        lm_pool, lm_fuv = _actor_lightmap_data(
            data, f1, _node_own_end(nodes, nd), faces)
        wm = _node_mat or _world(ni)
        wv = [_apply_mat(wm, x, y, z) for (x, y, z) in verts]
        if pmat:
            wv = [_apply_mat(pmat, x, y, z) for (x, y, z) in wv]
        full = _mat_mul(wm, pmat) if pmat else wm
        out.append(EdActorMesh(actor["name"], nd["name"], wv, faces,
                               uv_points=uv_points, face_uvs=face_uvs,
                               face_tex_ids=face_tex, global_tex_id=gtid,
                               f1_offset=f1, local_verts=list(verts),
                               world_mat=full, lm_tex_id=lm_tex,
                               lm_uv_points=lm_pool, lm_face_uvs=lm_fuv,
                               lm_name=lm_names_by_idx.get(lm_tex, "")))
        out[-1].node_script = nd.get("script", "") or ""
        out[-1].billboard = _bbmodes.get(ni)
        out[-1].frame_anim, out[-1].anim_phase = _frame_anim_for(
            doc, actor["name"], placement, nd["name"])
        out[-1].blend_mode = _class_blend_for(doc, actor["name"], placement,
                                              nd["name"])
    return out


def _mat_mul(a, b):
    out = [0.0] * 16
    for r in range(4):
        for c in range(4):
            out[r * 4 + c] = sum(a[r * 4 + k] * b[k * 4 + c] for k in range(4))
    return out


def _mat_inverse(m):
    a = [[m[0], m[1], m[2]], [m[4], m[5], m[6]], [m[8], m[9], m[10]]]
    t = [m[12], m[13], m[14]]
    det = (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1])
           - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
           + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
    if abs(det) < 1e-12:
        return None
    inv = [[0.0] * 3 for _ in range(3)]
    inv[0][0] = (a[1][1] * a[2][2] - a[1][2] * a[2][1]) / det
    inv[0][1] = (a[0][2] * a[2][1] - a[0][1] * a[2][2]) / det
    inv[0][2] = (a[0][1] * a[1][2] - a[0][2] * a[1][1]) / det
    inv[1][0] = (a[1][2] * a[2][0] - a[1][0] * a[2][2]) / det
    inv[1][1] = (a[0][0] * a[2][2] - a[0][2] * a[2][0]) / det
    inv[1][2] = (a[0][2] * a[1][0] - a[0][0] * a[1][2]) / det
    inv[2][0] = (a[1][0] * a[2][1] - a[1][1] * a[2][0]) / det
    inv[2][1] = (a[0][1] * a[2][0] - a[0][0] * a[2][1]) / det
    inv[2][2] = (a[0][0] * a[1][1] - a[0][1] * a[1][0]) / det
    ti = [-(t[0] * inv[0][0] + t[1] * inv[1][0] + t[2] * inv[2][0]),
          -(t[0] * inv[0][1] + t[1] * inv[1][1] + t[2] * inv[2][1]),
          -(t[0] * inv[0][2] + t[1] * inv[1][2] + t[2] * inv[2][2])]
    return [inv[0][0], inv[0][1], inv[0][2], 0.0,
            inv[1][0], inv[1][1], inv[1][2], 0.0,
            inv[2][0], inv[2][1], inv[2][2], 0.0,
            ti[0], ti[1], ti[2], 1.0]


def _apply_mat(m, x, y, z):
    return (x * m[0] + y * m[4] + z * m[8] + m[12],
            x * m[1] + y * m[5] + z * m[9] + m[13],
            x * m[2] + y * m[6] + z * m[10] + m[14])


def _read_lightmaps(data, doc):
    try:
        import wrlightmap
    except Exception:
        return
    lm_map, lm_names = wrlightmap.scan_lightmaps(data)
    doc.lightmap_names = list(lm_names or [])


def _face_records_lm(faces, lm_face_uvs):
    T = W
    out = []
    for fi, (v0, v1, v2, u0, u1, u2) in enumerate(
            (f[0], f[1], f[2], f[3], f[4], f[5]) for f in faces):
        out.append(T.Chunk(T.T_FF, T._u16(v0) + T._u16(v1) + T._u16(v2)))
        lm = lm_face_uvs[fi] if fi < len(lm_face_uvs) else None
        if lm and all(x is not None and x >= 0 for x in lm):
            payload = (T._u32(2)
                       + T._u16(u0) + T._u16(u1) + T._u16(u2)
                       + T._u16(lm[0]) + T._u16(lm[1]) + T._u16(lm[2]))
        else:
            payload = T._u32(1) + T._u16(u0) + T._u16(u1) + T._u16(u2)
        out.append(T.Chunk(T.T_0001, payload))
        out.append(T.Chunk(T.T_01))
    return out


_MTL_COUNTED = (b"\xF3\x00", b"\x09\x01", b"\x04\x01", b"\x0B\x01", b"\x06\x01")


def _mtl_kids(data, pos, end, counted=False):
    if counted:
        pos += 4
    n = len(data)
    while pos + 6 <= end and pos + 6 <= n:
        tag = data[pos:pos + 2]
        e = struct.unpack_from("<I", data, pos + 2)[0]
        if e <= pos or e > end:
            return
        yield tag, pos + 6, e
        pos = e


def extract_run_materials(data, f1, block_end, face_count, tex_count):
    best = None
    p = f1
    while True:
        p = data.find(b"\x04\x01", p, block_end)
        if p == -1:
            break
        cand = p
        p += 2
        if cand + 10 > len(data):
            break
        e_alloc = struct.unpack_from("<I", data, cand + 2)[0]
        if not (cand + 10 <= e_alloc <= block_end):
            continue
        nsplit = struct.unpack_from("<I", data, cand + 6)[0]
        if not (1 <= nsplit <= 4096):
            continue
        runs = []
        pending = None
        for tag, ps, pe in _mtl_kids(data, cand + 6, e_alloc, counted=True):
            if tag == b"\x05\x01" and pe - ps >= 8:
                base, run = struct.unpack_from("<II", data, ps)
                if run <= 0 or base + run > face_count:
                    pending = None
                    continue
                pending = (base, run)
            elif tag == b"\x0B\x01" and pending is not None:
                passes = []
                last = None
                for t2, s2, e2 in _mtl_kids(data, ps, pe, counted=True):
                    if t2 == b"\x0A\x01" and e2 - s2 >= 13:
                        tid = struct.unpack_from("<i", data, s2)[0]
                        su, sv = struct.unpack_from("<ff", data, s2 + 4)
                        chan = data[e2 - 1]
                        if not (0 <= tid < tex_count):
                            tid = None
                        last = [chan, tid, su, sv, 1.0]
                        passes.append(last)
                    elif t2 == b"\x0C\x01" and last is not None and e2 - s2 >= 4:
                        last[4] = struct.unpack_from("<f", data, s2)[0]
                runs.append((pending[0], pending[1],
                             [tuple(x) for x in passes]))
                pending = None
        if not runs:
            continue
        total = sum(r for _b, r, _m in runs)
        if total == face_count:
            return sorted(runs)
        if best is None and total <= face_count:
            best = sorted(runs)
    return best or []


def lightmap_tex_ids(doc):
    want = set()
    for n in (getattr(doc, "lightmap_names", None) or []):
        low = (n or "").strip().lower()
        want.add(low)
        if low.endswith("_0"):
            want.add(low[:-2])
    out = set()
    for i, t in enumerate(doc.textures or []):
        if (t or "").strip().lower() in want:
            out.add(i)
    return out


def read_face_tex2(data, f1, block_end, face_count, tex_count, lm_tex_id=None,
                   lm_ids=None):
    try:
        runs = extract_run_materials(data, f1, block_end, face_count, tex_count)
    except Exception:
        return []
    if not runs:
        return []
    skip = set(lm_ids or ())
    if lm_tex_id is not None:
        skip.add(lm_tex_id)
    out = [None] * face_count
    seen = {}
    any_extra = False
    for base, run, passes in runs:
        extra = tuple((p[0], p[1], round(p[2], 6), round(p[3], 6),
                       round(p[4], 6))
                      for p in passes
                      if p[0] != 0 and p[1] is not None and p[1] not in skip)
        if not extra:
            continue
        extra = seen.setdefault(extra, extra)
        any_extra = True
        for fi in range(base, min(base + run, face_count)):
            out[fi] = extra
    return out if any_extra else []


def _face_runs(face_tex_ids, face_count, default_tid, face_tex2=None):
    runs = []
    i = 0
    n = face_count
    ft = face_tex_ids or []
    f2 = face_tex2 or []

    def key_at(k):
        tid = ft[k] if (k < len(ft) and ft[k] is not None and ft[k] >= 0) \
            else default_tid
        return (tid, f2[k] if k < len(f2) else None)

    while i < n:
        cur = key_at(i)
        j = i + 1
        while j < n and key_at(j) == cur:
            j += 1
        runs.append((i, j - i, cur[0]))
        i = j
    return runs or [(0, n, default_tid)]


def _face_runs_mtl(o):
    base_tid = o.tex_id
    f2 = o.face_tex2 or []
    out = []
    for (b, r, tid) in _face_runs(o.face_tex_ids, len(o.faces), base_tid, f2):
        out.append((b, r, tid, f2[b] if b < len(f2) else None))
    return out


_N09_WORDS = (b"\x00\x00\x00\x00", b"\x00\x00\x00\x02", b"\x00\x00\x00\x03")
_N09_LM_WORD = b"\x01\x01\x00\x01"


def _kid(ch, tag):
    return next((k for k in ch.kids if k.tag == tag), None)


def _cut_entry(ch, i):
    j = i + 1
    while j < len(ch.kids) and ch.kids[j].tag != W.T_01:
        j += 1
    del ch.kids[i:j + 1]
    n = struct.unpack_from("<I", ch.payload)[0]
    ch.payload = W._u32(max(0, n - 1)) + ch.payload[4:]


def _lightmap_channel(node):
    split = _kid(node, W.T_0701)
    chans = _kid(split, W.T_0901) if split is not None else None
    if chans is None:
        return None
    at = [i for i, k in enumerate(chans.kids) if k.tag == W.T_0801]
    if len(at) < 2 or chans.kids[at[-1]].payload != _N09_LM_WORD:
        return None
    return split, chans, at


def strip_node_lightmap(node):
    got = _lightmap_channel(node)
    if got is None:
        return False
    split, chans, at = got
    ch = len(at) - 1
    _cut_entry(chans, at[-1])
    runs = _kid(split, W.T_0401)
    for mt in (runs.kids if runs is not None else ()):
        if mt.tag != W.T_0B01:
            continue
        for i in range(len(mt.kids) - 1, -1, -1):
            k = mt.kids[i]
            if k.tag == W.T_0A01 and len(k.payload) >= 13 and k.payload[12] == ch:
                _cut_entry(mt, i)
    pools = _kid(split, W.T_F3)
    uv = [k for k in (pools.kids if pools is not None else ()) if k.tag == W.T_0301]
    if len(uv) > 1:
        uv[1].payload = W._u32(0)
    faces = _kid(node, W.T_0601)
    one = W._u32(1)
    for k in (faces.kids if faces is not None else ()):
        if k.tag == W.T_0001 and len(k.payload) == 16:
            k.payload = one + k.payload[4:10]
    return True


def graft_node_lightmap(node, uv_points, tris, tex_id):
    split = _kid(node, W.T_0701)
    chans = _kid(split, W.T_0901) if split is not None else None
    runs = _kid(split, W.T_0401) if split is not None else None
    pools = _kid(split, W.T_F3) if split is not None else None
    faces = _kid(node, W.T_0601)
    if None in (chans, runs, pools, faces):
        return False
    rec = [k for k in faces.kids if k.tag == W.T_0001]
    uv = [k for k in pools.kids if k.tag == W.T_0301]
    ch = sum(1 for k in chans.kids if k.tag == W.T_0801)
    mts = [k for k in runs.kids if k.tag == W.T_0B01]
    if (len(rec) != len(tris) or len(uv) < 2 or not 1 <= ch < MAX_MATERIAL_PASSES or not mts
            or any(len(k.payload) != 10 for k in rec) or len(uv[1].payload) > 4):
        return False
    for k, t in zip(rec, tris):
        k.payload = W._u32(2) + k.payload[4:] + struct.pack("<3H", *t[:3])
    uv[1].payload = W._u32(len(uv_points)) + b"".join(W._f(u) + W._f(v) for (u, v) in uv_points)
    chans.add(W.Chunk(W.T_0801, _N09_LM_WORD), W.Chunk(W.T_01))
    chans.payload = W._u32(ch + 1) + chans.payload[4:]
    for mt in mts:
        n = struct.unpack_from("<I", mt.payload)[0]
        mt.add(W.Chunk(W.T_0A01, W._i32(tex_id) + W._f(1.0) + W._f(1.0) + bytes([ch])),
               W.Chunk(W.T_0C01, W._f(1.0)), W.Chunk(W.T_01))
        mt.payload = W._u32(n + 1) + mt.payload[4:]
    return True


def strip_tree_lightmaps(ch):
    n = 0
    if ch.tag == W.T_F0 and strip_node_lightmap(ch):
        n += 1
    for k in ch.kids:
        if k.kids and k.tag not in (W.T_0601, W.T_0701):
            n += strip_tree_lightmaps(k)
    return n


def tree_has_lightmap(ch):
    if ch.tag == W.T_F0 and _lightmap_channel(ch) is not None:
        return True
    return any(tree_has_lightmap(k) for k in ch.kids
               if k.kids and k.tag not in (W.T_0601, W.T_0701))


def node_detail_passes(node, face_count):
    split = _kid(node, W.T_0701)
    runs = _kid(split, W.T_0401) if split is not None else None
    if runs is None:
        return []
    got = _lightmap_channel(node)
    lm = len(got[2]) - 1 if got else None
    out, span = [None] * face_count, None
    for k in runs.kids:
        if k.tag == W.T_0501:
            span = struct.unpack_from("<2I", k.payload)
        elif k.tag == W.T_0B01 and span:
            extra, cur = [], None
            for p in k.kids:
                if p.tag == W.T_0A01 and len(p.payload) >= 13:
                    cur = struct.unpack_from("<iff", p.payload) + (p.payload[12],)
                elif p.tag == W.T_0C01 and cur:
                    if cur[3] not in (0, lm):
                        extra.append((cur[3], cur[0], cur[1], cur[2], struct.unpack_from("<f", p.payload)[0]))
                    cur = None
            if extra:
                for i in range(span[0], min(sum(span), face_count)):
                    out[i] = tuple(extra)
            span = None
    return out if any(out) else []


def no_lightmap_pages(doc):
    return not getattr(doc, "tex_layers", None) and not getattr(doc, "lightmap_names", None)


def _split_block_runs(uv_points, lm_uv_points, face_count, runs, lm_tex_id):
    T = W
    has_lm = lm_tex_id is not None and lm_uv_points

    room = MAX_MATERIAL_PASSES - 1 - (1 if (lm_tex_id is not None
                                            and lm_uv_points) else 0)
    norm = []
    for r in runs:
        extra = tuple(r[3] or ()) if len(r) >= 4 else ()
        norm.append((r[0], r[1], r[2], extra[:max(0, room)]))
    max_extra = max([len(e) for (_b, _r, _t, e) in norm] or [0])

    uv0 = T.Chunk(T.T_0301, T._u32(len(uv_points)) +
                  b"".join(T._f(u) + T._f(v) for (u, v) in uv_points))
    f3 = T.Chunk(T.T_F3, T._u32(3))
    f3.add(uv0, T.Chunk(T.T_01))
    if has_lm:
        uv1 = T.Chunk(T.T_0301, T._u32(len(lm_uv_points)) +
                      b"".join(T._f(u) + T._f(v) for (u, v) in lm_uv_points))
        f3.add(uv1, T.Chunk(T.T_01))
    else:
        f3.add(T.Chunk(T.T_0301, T._u32(0)), T.Chunk(T.T_01))
    f3.add(T.Chunk(T.T_0301, T._u32(0)), T.Chunk(T.T_01))

    nchan = 1 + max_extra + (1 if has_lm else 0)
    n09 = T.Chunk(T.T_0901, T._u32(nchan))
    for k in range(1 + max_extra):
        n09.add(T.Chunk(T.T_0801, _N09_WORDS[min(k, 2)]), T.Chunk(T.T_01))
    if has_lm:
        n09.add(T.Chunk(T.T_0801, _N09_LM_WORD), T.Chunk(T.T_01))

    alloc = T.Chunk(T.T_0401, T._u32(len(norm)))
    for (base, run, tid, extra) in norm:
        alloc.add(T.Chunk(T.T_0501, T._u32(base) + T._u32(run)))
        npass = 1 + len(extra) + (1 if has_lm else 0)
        mtl = T.Chunk(T.T_0B01, T._u32(npass))
        mtl.add(T.Chunk(T.T_0A01, T._i32(tid if tid is not None else -1)
                        + T._f(1.0) + T._f(1.0) + b"\x00"))
        mtl.add(T.Chunk(T.T_0C01, T._f(1.0)))
        mtl.add(T.Chunk(T.T_01))
        chan = 1
        for p in extra:
            etid, su, sv, blend = p[1], p[2], p[3], p[4]
            mtl.add(T.Chunk(T.T_0A01, T._i32(etid if etid is not None else -1)
                            + T._f(su) + T._f(sv) + bytes([chan & 0xFF])))
            mtl.add(T.Chunk(T.T_0C01, T._f(blend)))
            mtl.add(T.Chunk(T.T_01))
            chan += 1
        if has_lm:
            mtl.add(T.Chunk(T.T_0A01, T._i32(lm_tex_id)
                            + T._f(1.0) + T._f(1.0) + bytes([(1 + max_extra) & 0xFF])))
            mtl.add(T.Chunk(T.T_0C01, T._f(1.0)))
            mtl.add(T.Chunk(T.T_01))
        alloc.add(mtl)
        alloc.add(T.Chunk(T.T_01))

    blk = T.Chunk(T.T_0701)
    blk.add(f3, n09, alloc, T.Chunk(T.T_01))
    return blk


def _split_block_lm(uv_points, lm_uv_points, face_count, tex_id, lm_tex_id):
    T = W
    uv0 = T.Chunk(T.T_0301, T._u32(len(uv_points)) +
                  b"".join(T._f(u) + T._f(v) for (u, v) in uv_points))
    uv1 = T.Chunk(T.T_0301, T._u32(len(lm_uv_points)) +
                  b"".join(T._f(u) + T._f(v) for (u, v) in lm_uv_points))
    f3 = T.Chunk(T.T_F3, T._u32(3))
    f3.add(uv0, T.Chunk(T.T_01))
    f3.add(uv1, T.Chunk(T.T_01))
    f3.add(T.Chunk(T.T_0301, T._u32(0)), T.Chunk(T.T_01))

    n09 = T.Chunk(T.T_0901, T._u32(2))
    n09.add(T.Chunk(T.T_0801, T._u32(0)), T.Chunk(T.T_01))
    n09.add(T.Chunk(T.T_0801, b"\x01\x01\x00\x01"), T.Chunk(T.T_01))

    mtl = T.Chunk(T.T_0B01, T._u32(2))
    mtl.add(T.Chunk(T.T_0A01, T._i32(tex_id) + T._f(1.0) + T._f(1.0) + b"\x00"))
    mtl.add(T.Chunk(T.T_0C01, T._f(1.0)))
    mtl.add(T.Chunk(T.T_01))
    mtl.add(T.Chunk(T.T_0A01, T._i32(lm_tex_id) + T._f(1.0) + T._f(1.0) + b"\x01"))
    mtl.add(T.Chunk(T.T_0C01, T._f(1.0)))
    mtl.add(T.Chunk(T.T_01))

    alloc = T.Chunk(T.T_0401, T._u32(1))
    alloc.add(T.Chunk(T.T_0501, T._u32(0) + T._u32(face_count)))
    alloc.add(mtl)
    alloc.add(T.Chunk(T.T_01))

    blk = T.Chunk(T.T_0701)
    blk.add(f3, n09, alloc, T.Chunk(T.T_01))
    return blk


def _split_block_multi(uv_points, face_count, tex_id, extra_tex_ids=None,
                       detail_tex_id=None, detail_scale=1.0):
    T = W
    passes = [tex_id] + list(extra_tex_ids or [])
    if detail_tex_id is not None:
        passes.append(detail_tex_id)
    npass = len(passes)

    uv0 = T.Chunk(T.T_0301, T._u32(len(uv_points)) +
                  b"".join(T._f(u) + T._f(v) for (u, v) in uv_points))
    f3 = T.Chunk(T.T_F3, T._u32(3))
    f3.add(uv0, T.Chunk(T.T_01))
    if detail_tex_id is not None:
        uv1 = T.Chunk(T.T_0301, T._u32(len(uv_points)) +
                      b"".join(T._f(u * detail_scale) + T._f(v * detail_scale)
                               for (u, v) in uv_points))
        f3.add(uv1, T.Chunk(T.T_01))
    elif len(passes) > 1:
        uv1 = T.Chunk(T.T_0301, T._u32(len(uv_points)) +
                      b"".join(T._f(u) + T._f(v) for (u, v) in uv_points))
        f3.add(uv1, T.Chunk(T.T_01))
    else:
        f3.add(T.Chunk(T.T_0301, T._u32(0)), T.Chunk(T.T_01))
    f3.add(T.Chunk(T.T_0301, T._u32(0)), T.Chunk(T.T_01))

    n09 = T.Chunk(T.T_0901, T._u32(1))
    n09.add(T.Chunk(T.T_0801, T._u32(0)), T.Chunk(T.T_01))

    mtl = T.Chunk(T.T_0B01, T._u32(npass))
    for k, tid in enumerate(passes):
        chan = 0 if k == 0 else 1
        mtl.add(T.Chunk(T.T_0A01, T._i32(tid) + T._f(1.0) + T._f(1.0) + bytes([chan])))
        mtl.add(T.Chunk(T.T_0C01, T._f(1.0)))
        mtl.add(T.Chunk(T.T_01))

    alloc = T.Chunk(T.T_0401, T._u32(1))
    alloc.add(T.Chunk(T.T_0501, T._u32(0) + T._u32(face_count)))
    alloc.add(mtl)
    alloc.add(T.Chunk(T.T_01))

    blk = T.Chunk(T.T_0701)
    blk.add(f3, n09, alloc, T.Chunk(T.T_01))
    return blk


def _split_block_dual(uv_points, face_count, tex_id, detail_tex_id=None,
                      detail_scale=1.0):
    return _split_block_multi(uv_points, face_count, tex_id, extra_tex_ids=None,
                              detail_tex_id=detail_tex_id, detail_scale=detail_scale)


def _faces_with_uvs(o):
    out = []
    fuv = o.face_uvs if (o.face_uvs and len(o.face_uvs) == len(o.faces)) else None
    for i, f in enumerate(o.faces):
        if len(f) >= 6:
            out.append((f[0], f[1], f[2], f[3], f[4], f[5]))
            continue
        uv = fuv[i] if fuv else None
        if uv and len(uv) >= 3 and all(x is not None for x in uv[:3]):
            out.append((f[0], f[1], f[2], uv[0], uv[1], uv[2]))
        else:
            out.append((f[0], f[1], f[2], 0, 0, 0))
    return out


def _mesh_chunk(o, node_id, detail_tex_id=None, detail_scale=1.0):
    raw = getattr(o, "raw_bytes", None)
    if raw and not getattr(o, "edited", False):
        rebuilt = _rebuild_f0_chunk(raw, getattr(o, "raw_off", 0))
        if rebuilt is not None:
            return _patch_verbatim_f0(rebuilt, o)
    cx, cy, cz, r = W.bounding_sphere(o.verts)
    faces6 = _faces_with_uvs(o)
    has_lm = (not o.is_domain
              and o.lm_tex_id is not None
              and o.lm_uv_points
              and o.lm_face_uvs
              and len(o.lm_face_uvs) == len(o.faces))
    m = W.Chunk(W.T_F0)
    m.add(W.Chunk(W.T_F4, o.name.encode("ascii", "ignore") + b"\x00"))
    m.add(W.Chunk(W.T_F1, W._u32(len(o.verts)) +
          b"".join(W._f(x) + W._f(y) + W._f(z) for (x, y, z) in o.verts)))
    if has_lm:
        m.add(W.Chunk(W.T_0601, W._u32(len(faces6)),
                      _face_records_lm(faces6, o.lm_face_uvs)))
    else:
        m.add(W.Chunk(W.T_0601, W._u32(len(faces6)), W.face_records(faces6)))
    m.add(W.Chunk(W.T_F5, W._f(cx) + W._f(cy) + W._f(cz) + W._f(r)))
    m.add(W.Chunk(W.T_F8, W.FFFF))
    m.add(W.Chunk(W.T_F6, W._u16(node_id)))
    m.add(W.Chunk(W.T_F7, W._u32(0)))
    m.add(W.Chunk(W.T_FC, W._u32(o.fc)))
    m.add(W.Chunk(W.T_F9, W.matrix16()))
    m.add(W.Chunk(W.T_FA, W.FFFF))
    m.add(W.Chunk(W.T_FB, W.FFFF))
    if o.script:
        m.add(W.Chunk(b"\xFD\x00", kids=[W.property_sheet(o.script)]))
    if o.is_domain:
        m.add(_split_block_multi(o.uv_points, len(o.faces), o.tex_id))
    else:
        runs = _face_runs_mtl(o)
        if not o.face_tex2 and detail_tex_id is not None:
            runs = [(b, r, t, ((1, detail_tex_id, detail_scale,
                               detail_scale, 1.0),))
                    for (b, r, t, _e) in runs]
        lm_id = o.lm_tex_id if has_lm else None
        m.add(_split_block_runs(o.uv_points, o.lm_uv_points, len(o.faces),
                                runs, lm_id))
    return m


def _root_group(children):
    n = W.Chunk(W.T_F0)
    n.add(W.Chunk(W.T_F4, b"root\x00"))
    n.add(W.Chunk(W.T_F6, W._u16(0)))
    n.add(W.Chunk(W.T_F7, W._u32(0)))
    n.add(W.Chunk(W.T_FC, W._u32(9)))
    n.add(W.Chunk(W.T_F9, W.matrix16()))
    n.add(W.Chunk(W.T_FA, W.FFFF))
    n.add(W.Chunk(W.T_FB, W.FFFF))
    for child in children:
        n.add(child)
        n.add(W.Chunk(W.T_01))
    return n


def _raw_chunk(tag, payload):
    return W.Chunk(tag, payload)


_CONTAINER_TAGS = frozenset({
    b"\xF0\x00",
    b"\x06\x01",
    b"\x07\x01",
    b"\xF3\x00",
    b"\x09\x01", b"\x04\x01",
    b"\x0B\x01",
    b"\xFD\x00",
})
_KNOWN_TAGS = _CONTAINER_TAGS | frozenset({
    b"\xF4\x00", b"\xF1\x00", b"\x06\x01", b"\xF5\x00", b"\xF8\x00",
    b"\xF6\x00", b"\xF7\x00", b"\xFC\x00", b"\xF9\x00", b"\xFA\x00",
    b"\xFB\x00", b"\x03\x01", b"\x08\x01", b"\x05\x01", b"\x0A\x01",
    b"\x0C\x01", b"\x00\x01", b"\x01\x00",
})


_COUNT_HDR_TAGS = frozenset({
    b"\xF3\x00",
    b"\x09\x01",
    b"\x04\x01",
    b"\x0B\x01",
    b"\x06\x01",
    b"\xEA\x01",
    b"\xE6\x02",
    b"\xE8\x02",
    b"\xF9\x02",
    b"\xEE\x02",
    b"\x1D\x02",
    b"\x80\x02",
    b"\xB8\x01",
    b"\x55\x01",
})


def _parse_f0_node(raw, start, obj_off):
    n = len(raw)
    if start + 6 > n:
        return None, start
    tag = raw[start:start + 2]
    end = struct.unpack_from("<I", raw, start + 2)[0] - obj_off
    if end < start + 6 or end > n:
        return None, start
    body = start + 6
    if tag == b"\x01\x00":
        return W.Chunk(b"\x01\x00"), body
    if tag not in _CONTAINER_TAGS:
        return W.Chunk(tag, raw[body:end]), end
    payload = b""
    p = body
    if tag in _COUNT_HDR_TAGS:
        if body + 4 > end:
            return None, start
        payload = raw[body:body + 4]
        p = body + 4
    kids = []
    while p < end:
        child, np = _parse_f0_node(raw, p, obj_off)
        if child is None or np <= p:
            return None, start
        kids.append(child)
        p = np
    if p != end:
        return None, start
    return W.Chunk(tag, payload, kids=kids), end


def _raw_nongeom_fields(o):
    raw = getattr(o, "raw_bytes", None)
    off = getattr(o, "raw_off", 0)
    if not raw or len(raw) < 6 or raw[0:2] != b"\xF0\x00":
        return None
    try:
        f0_end = struct.unpack_from("<I", raw, 2)[0] - off
        if not (6 <= f0_end <= len(raw)):
            return None
        name, fc, script = "", 0, ""
        p = 6
        guard = 0
        while p + 6 <= f0_end and guard < 100000:
            guard += 1
            ce = struct.unpack_from("<I", raw, p + 2)[0] - off
            if ce <= p or ce > f0_end:
                return None
            tag = raw[p:p + 2]
            if tag == b"\xF4\x00":
                name = raw[p + 6:ce].split(b"\x00", 1)[0].decode(
                    "ascii", "ignore").strip()
            elif tag == b"\xFC\x00" and ce - p >= 10:
                fc = struct.unpack_from("<i", raw, p + 6)[0]
            elif tag == b"\xFD\x00":
                q = raw.find(b"\xBA\x01", p + 6, ce)
                if q != -1:
                    body = raw[q + 6:ce].split(b"\x00", 1)[0]
                    script = body.decode("latin1", "ignore")
            p = ce
        return name, fc, _clean_script(script)
    except Exception:
        return None


_ONLY_TUPLES = {tuple}


def _object_state(o):
    def _t(x):
        x = x or ()
        if set(map(type, x)) == _ONLY_TUPLES:
            return tuple(x)
        return tuple(tuple(e) if isinstance(e, (list, tuple)) else e
                     for e in x)
    shape = hash((_t(o.verts), _t(o.faces), _t(o.uv_points), _t(o.face_uvs),
                  tuple(o.extra_tex_ids or ()), _t(o.face_tex2),
                  _t(o.lm_uv_points), _t(o.lm_face_uvs)))
    n = len(o.faces)
    ft = list(o.face_tex_ids or [])
    if len(ft) == n and None not in ft and (not ft or min(ft) >= 0):
        return (shape, tuple(ft), o.tex_id)
    tex = tuple((ft[i] if i < len(ft) and ft[i] is not None
                 and ft[i] >= 0 else o.tex_id) for i in range(n))
    return (shape, tex, o.tex_id)


def sync_unflagged_edits(doc):
    touched = []
    for o in getattr(doc, "objects", None) or []:
        st0 = getattr(o, "load_state", None)
        if (st0 is None or getattr(o, "raw_bytes", None) is None
                or getattr(o, "edited", False)):
            continue
        if _object_state(o) == st0:
            continue
        o.edited = True
        o.raw_bytes = None
        touched.append(o.name)
    return touched


def objects_with_unsaved_edits(doc):
    out = []
    for o in getattr(doc, "objects", []) or []:
        if getattr(o, "edited", False):
            continue
        got = _raw_nongeom_fields(o)
        if got is None:
            continue
        name, fc, script = got
        if (name != (o.name or "").strip()
                or fc != int(o.fc)
                or script != _clean_script(o.script or "")):
            out.append(o.name)
    return out


def _chunk_sheet_text(fd_chunk):
    for k in fd_chunk.kids or []:
        if k.tag == b"\xBA\x01":
            body = k.payload or b""
            z = body.find(b"\x00")
            if z >= 0:
                body = body[:z]
            return body.decode("latin1", "ignore")
    return ""


def _patch_verbatim_f0(node, o):
    try:
        kids = list(node.kids)
        changed = False

        name_i = fc_i = fd_i = None
        for i, k in enumerate(kids):
            if k.tag == W.T_F4 and name_i is None:
                name_i = i
            elif k.tag == W.T_FC and fc_i is None:
                fc_i = i
            elif k.tag == b"\xFD\x00" and fd_i is None:
                fd_i = i

        if name_i is not None:
            cur = (kids[name_i].payload or b"").split(b"\x00", 1)[0]
            want = (o.name or "").encode("ascii", "ignore")
            if cur != want:
                kids[name_i] = W.Chunk(W.T_F4, want + b"\x00")
                changed = True

        if fc_i is not None:
            cur = struct.unpack_from("<i", kids[fc_i].payload)[0] \
                if len(kids[fc_i].payload or b"") >= 4 else 0
            if cur != int(o.fc):
                kids[fc_i] = W.Chunk(W.T_FC, W._u32(o.fc))
                changed = True

        want_script = _clean_script(o.script or "")
        have_script = _clean_script(_chunk_sheet_text(kids[fd_i])) \
            if fd_i is not None else ""
        if want_script != have_script:
            changed = True
            if want_script:
                sheet = W.Chunk(b"\xFD\x00",
                                kids=[W.property_sheet(want_script)])
                if fd_i is not None:
                    kids[fd_i] = sheet
                else:
                    at = len(kids)
                    for i, k in enumerate(kids):
                        if k.tag in (b"\x07\x01", b"\x01\x00", b"\xF0\x00"):
                            at = i
                            break
                    kids.insert(at, sheet)
            elif fd_i is not None:
                kids.pop(fd_i)

        if not changed:
            return node
        return W.Chunk(node.tag, node.payload, kids=kids)
    except Exception:
        return node


def _rebuild_f0_chunk(raw, obj_off):
    try:
        node, end = _parse_f0_node(raw, 0, obj_off)
        if node is not None and node.tag == W.T_F0 and end == len(raw):
            if node.to_bytes(obj_off) == raw:
                return node
    except Exception:
        pass
    return None


def _source_collision_grid(src):
    try:
        cs, ce = _find_toplevel(src, b"\x1F\x02")
        if cs is None:
            return None
        q = cs + 6
        while q + 6 <= ce:
            t = struct.unpack_from("<H", src, q)[0]
            e = struct.unpack_from("<I", src, q + 2)[0]
            if e <= q or e > ce:
                break
            if t == 0x0220 and e - q - 6 >= 48:
                nx, ny, nz = struct.unpack_from("<3I", src, q + 6)
                lo = struct.unpack_from("<3f", src, q + 18)
                hi = struct.unpack_from("<3f", src, q + 30)
                if 0 < nx < 4096 and 0 < ny < 4096 and 0 < nz < 4096:
                    return (nx, ny, nz), (lo, hi)
            q = e
    except Exception:
        pass
    return None


def _parse_f0_tree(buf, off, end):
    if off + 6 > end:
        return None, end
    tag = buf[off:off + 2]
    cend = struct.unpack_from("<I", buf, off + 2)[0]
    if not (off + 6 <= cend <= end):
        return None, end
    body = off + 6
    prefix = b""
    start = body
    if tag in _COUNT_HDR_TAGS and body + 4 <= cend:
        prefix = buf[body:body + 4]
        start = body + 4
    kids, p = [], start
    while p + 6 <= cend:
        kend = struct.unpack_from("<I", buf, p + 2)[0]
        if not (p + 6 <= kend <= cend):
            break
        k, np = _parse_f0_tree(buf, p, cend)
        if k is None or np <= p:
            break
        kids.append(k)
        p = np
    if kids and p == cend:
        return {"tag": tag, "payload": prefix, "kids": kids, "off": off}, cend
    return {"tag": tag, "payload": buf[body:cend], "kids": [], "off": off}, cend


def _node_kid(node, tag):
    for k in node["kids"]:
        if k["tag"] == tag:
            return k
    return None


def _f0_node_name(node):
    for k in node["kids"]:
        if not k["kids"]:
            m = re.match(rb"([\x20-\x7e]{3,})\x00", k["payload"])
            if m:
                return m.group(1).decode("latin-1")
    return None


def _node_is_mesh(node):
    return _node_kid(node, b"\xF1\x00") is not None


def _node_id_of(node, default=0):
    k = _node_kid(node, b"\xF6\x00")
    if k is not None and len(k["payload"]) >= 2:
        return struct.unpack_from("<H", k["payload"], 0)[0]
    return default


def _tree_to_chunk(node):
    c = W.Chunk(node["tag"], node["payload"])
    for k in node["kids"]:
        c.add(_tree_to_chunk(k))
    return c


def _renumber_node_ids(root, obj_by_chunk=None):
    counter = [0]
    remap = {}
    changed = [0]

    def visit(c):
        nid = counter[0]
        counter[0] += 1
        f6 = None
        for k in c.kids:
            if k.tag == W.T_F6:
                f6 = k
                break
        old = None
        if f6 is not None:
            if len(f6.payload) >= 2:
                old = struct.unpack_from("<H", f6.payload, 0)[0]
            if old != nid:
                changed[0] += 1
            f6.payload = W._u16(nid)
        else:
            changed[0] += 1
            ins = 0
            for i, k in enumerate(c.kids):
                if k.tag in (W.T_F4, W.T_F5):
                    ins = i + 1
            c.kids.insert(ins, W.Chunk(W.T_F6, W._u16(nid)))
        if obj_by_chunk is not None:
            o = obj_by_chunk.get(id(c))
            if o is not None:
                remap[id(o)] = nid
        for k in c.kids:
            if k.tag == W.T_F0:
                visit(k)
        return old

    visit(root)
    return remap, counter[0], changed[0]


def _rebuild_root_preserving(src, os_, oe, doc, detail_tid, detail_scale):
    tree, _ = _parse_f0_tree(src, os_, oe)
    if tree is None or tree["tag"] != b"\xF0\x00":
        return None

    by_off = {}
    for o in doc.objects:
        if getattr(o, "raw_bytes", None) is not None:
            by_off[o.raw_off] = o
    node_by_off = {n.raw_off: n for n in doc.nodes if n.raw_off}
    gone_nodes = set(doc.node_offs) - set(node_by_off)
    parent_off, chunk_by_off = {}, {}

    def _parents(node):
        for k in node["kids"]:
            if k["tag"] == b"\xF0\x00":
                parent_off[k["off"]] = node["off"]
                _parents(k)
    _parents(tree)

    nid_map = {}
    used_ids = set()
    obj_by_chunk = {}
    chunk_by_name = {}
    stats = {"kept": 0, "regenerated": 0, "deleted": 0, "added": 0, "groups": 0}

    def _tree_to_chunk_reg(node):
        c = W.Chunk(node["tag"], node["payload"])
        if node["tag"] == b"\xF0\x00":
            o = by_off.get(node["off"])
            if o is not None:
                obj_by_chunk[id(c)] = o
        for k in node["kids"]:
            c.add(_tree_to_chunk_reg(k))
        return c

    def collect_ids(node):
        used_ids.add(_node_id_of(node))
        for k in node["kids"]:
            if k["tag"] == b"\xF0\x00":
                collect_ids(k)
    collect_ids(tree)

    def _register(node):
        if node["tag"] == b"\xF0\x00" and _node_is_mesh(node):
            o = by_off.get(node["off"])
            if o is not None:
                nid_map[id(o)] = _node_id_of(node)
        for k in node["kids"]:
            if k["tag"] == b"\xF0\x00":
                _register(k)

    def subtree_dirty(node):
        if node["off"] in node_by_off or node["off"] in gone_nodes:
            return True
        if node["tag"] == b"\xF0\x00" and _node_is_mesh(node):
            o = by_off.get(node["off"])
            if o is None or getattr(o, "edited", False):
                return True
        for k in node["kids"]:
            if k["tag"] == b"\xF0\x00" and subtree_dirty(k):
                return True
        return False

    def rebuild(node):
        c = _rebuild(node)
        if c is not None:
            chunk_by_off[node["off"]] = c
        return c

    def _any_left(node):
        return any(k["off"] in by_off or k["off"] in node_by_off or _any_left(k)
                   for k in node["kids"] if k["tag"] == b"\xF0\x00")

    def _rebuild(node):
        if node["tag"] == b"\xF0\x00" and _node_is_mesh(node):
            o = by_off.get(node["off"])
            if o is None:
                stats["deleted"] += 1
                return None
            nid = _node_id_of(node)
            nid_map[id(o)] = nid
            child_meshes = [k for k in node["kids"] if k["tag"] == b"\xF0\x00"]
            if not getattr(o, "edited", False) and not subtree_dirty(node):
                stats["kept"] += 1
                _register(node)
                res = _patch_verbatim_f0(_tree_to_chunk_reg(node), o)
                chunk_by_name.setdefault(o.name, res)
                return res
            if not getattr(o, "edited", False):
                stats["kept"] += 1
                c = W.Chunk(node["tag"], node["payload"])
                obj_by_chunk[id(c)] = o
                _emit_kids(c, node["kids"])
                res = _patch_verbatim_f0(c, o)
                chunk_by_name.setdefault(o.name, res)
                return res
            stats["regenerated"] += 1
            m = _mesh_chunk(o, nid, detail_tex_id=detail_tid,
                            detail_scale=detail_scale)
            obj_by_chunk[id(m)] = o
            chunk_by_name.setdefault(o.name, m)
            for k in child_meshes:
                sub = rebuild(k)
                if sub is not None:
                    _add_node(m, sub)
            return m
        if node["tag"] == b"\xF0\x00":
            stats["groups"] += 1
        c = W.Chunk(node["tag"], node["payload"])
        if node["tag"] == b"\xF0\x00":
            _gn = _f0_node_name(node)
            if _gn:
                chunk_by_name.setdefault(_gn, c)
        if node["off"] in gone_nodes and not _any_left(node):
            return None
        _emit_kids(c, node["kids"])
        n = node_by_off.get(node["off"])
        if n is None and node["off"] in gone_nodes:
            n = EdNode("group", "", 9)
        if n is not None:
            c = _patch_verbatim_f0(c, n)
            chunk_by_name[n.name] = c
        return c

    def _emit_kids(chunk, kids):
        for k in kids:
            if k["tag"] == b"\xF0\x00":
                sub = rebuild(k)
                if sub is not None:
                    _add_node(chunk, sub)
            elif k["tag"] == b"\x01\x00":
                continue
            else:
                chunk.add(_tree_to_chunk(k))
        return chunk

    def _add_node(parent, child):
        parent.add(child)
        parent.add(W.Chunk(W.T_01))

    root = rebuild(tree)
    if root is None:
        return None

    next_id = (max(used_ids) + 1) if used_ids else 1
    for n in sorted((n for n in doc.nodes if not n.raw_off), key=lambda n: bool(n.parent_name)):
        while next_id in used_ids:
            next_id += 1
        used_ids.add(next_id)
        g = _SN.group_chunk(n, next_id)
        _dst = chunk_by_name.get(n.parent_name) or root
        _dst.add(g)
        _dst.add(W.Chunk(W.T_01))
        chunk_by_name[n.name] = g
        stats["added"] += 1
    taken = set(by_off)
    for o in doc.objects:
        if id(o) in nid_map:
            continue
        while next_id in used_ids:
            next_id += 1
        used_ids.add(next_id)
        nid_map[id(o)] = next_id
        _new = _mesh_chunk(o, next_id, detail_tex_id=detail_tid,
                           detail_scale=detail_scale)
        obj_by_chunk[id(_new)] = o
        _dst = chunk_by_name.get(getattr(o, "parent_name", None))
        if o.raw_off and o.raw_off in parent_off and o.raw_off not in taken:
            taken.add(o.raw_off)
            _SN.bare(_new)
            chunk_by_off[o.raw_off] = _new
            if _dst is None:
                _up = parent_off[o.raw_off]
                while _up is not None and _up not in chunk_by_off:
                    _up = parent_off.get(_up)
                _dst = chunk_by_off.get(_up)
        _dst = _dst or root
        _dst.add(_new)
        _dst.add(W.Chunk(W.T_01))
        chunk_by_name.setdefault(o.name, _new)
        stats["added"] += 1
        next_id += 1

    remap, n_nodes, n_changed = _renumber_node_ids(root, obj_by_chunk)
    stats["nodes"] = n_nodes
    stats["renumbered"] = n_changed
    for k in nid_map:
        if k in remap:
            nid_map[k] = remap[k]
    return root, nid_map, stats


def save_lightmap_opts(doc, lg_path):
    opts = {lg.name: False for lg in (doc.lights or [])
            if not getattr(lg, "cast_shadows", True) and not lg.flags}
    unl = sorted(lg.name for lg in (doc.lights or [])
                 if getattr(lg, "unlimited", False) and (lg.flags & 2 or not lg.flags))
    smooth = {o.name: o.smooth_angle for o in (doc.objects or [])
              if getattr(o, "smooth_angle", None) is not None}
    try:
        look = {k: v for k, v in (getattr(doc, "bake_look", None) or {}).items()
                if v != {"expose": 1.0, "gap": 1.5}.get(k, 0.0)}
        if (not opts and not smooth and not unl and not look
                and getattr(doc, "smooth_angle", None) is None):
            XF.clear(lg_path, "lmopts")
            return None
        path = XF.write_path(lg_path, "lmopts")
        if not path:
            return None
        blob = {}
        if opts:
            blob["cast_shadows"] = opts
        if unl:
            blob["unlimited_reach"] = unl
        if smooth:
            blob["smooth_angle"] = smooth
        if getattr(doc, "smooth_angle", None) is not None:
            blob["level_smooth_angle"] = doc.smooth_angle
        if look:
            blob["bake_look"] = look
        with open(path, "w") as fh:
            json.dump(blob, fh, indent=1)
        return path
    except Exception:
        return None


def load_lightmap_opts(doc, lg_path):
    path = XF.read_path(lg_path, "lmopts")
    if not path:
        return 0
    try:
        with open(path) as fh:
            data = json.load(fh) or {}
    except Exception:
        return 0
    flags = data.get("cast_shadows") or {}
    n = 0
    for lg in (doc.lights or []):
        if lg.name in flags:
            lg.cast_shadows = bool(flags[lg.name])
            n += 1
    unl = set(data.get("unlimited_reach") or ())
    for lg in (doc.lights or []):
        if lg.name in unl:
            lg.unlimited = True
            n += 1
    sm = data.get("smooth_angle") or {}
    for o in (doc.objects or []):
        if o.name in sm:
            try:
                o.smooth_angle = float(sm[o.name])
                n += 1
            except (TypeError, ValueError):
                pass
    if isinstance(data.get("bake_look"), dict):
        doc.bake_look = {k: float(v) for k, v in data["bake_look"].items()
                         if k in ("keep", "expose", "ambient", "gap") and isinstance(v, (int, float))}
    if data.get("level_smooth_angle") is not None:
        try:
            doc.smooth_angle = float(data["level_smooth_angle"])
        except (TypeError, ValueError):
            pass
    return n


def write_file(path, data):
    path = os.path.realpath(path)
    tmp = path + ".saving"
    try:
        links = os.stat(path).st_nlink
    except OSError:
        links = 1
    try:
        with open(tmp, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        if links < 2:
            os.replace(tmp, path)
            return
    except PermissionError:
        pass
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    try:
        with open(path, "wb") as fh:
            fh.write(data)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def _save_lg_impl(doc, path, progress=None):
    progress = progress or _no_progress
    progress(0.02, "Writing the objects")
    detail_tid = None
    if doc.global_detail_tex:
        detail_tid = doc.tex_id(doc.global_detail_tex)

    root = None
    _src_for_root = getattr(doc, "_source_bytes", None)
    doc._last_root_stats = {}
    _src_ids_ok = not (_src_for_root and check_node_ids(_src_for_root))
    _src_scene_ok = (not (_src_for_root and check_scene_tree(_src_for_root))
                     and _src_ids_ok)
    _unflagged = sync_unflagged_edits(doc)
    doc._unflagged_edits = _unflagged
    _nongeom = objects_with_unsaved_edits(doc) + list(_unflagged) + _SN.changed(doc) + [
        o.name for o in doc.objects if o.edited and o.raw_bytes is not None
        and (_raw_nongeom_fields(o) or (o.name,))[0] != o.name]
    doc._nongeom_patched = _nongeom
    _new = [o for o in (getattr(doc, "objects", None) or [])
            if getattr(o, "raw_bytes", None) is None
            and not getattr(o, "edited", False)]
    _n_src = getattr(doc, "_source_object_count", None)
    if _src_for_root and (_new or (_n_src is not None and _n_src != sum(
            1 for o in doc.objects if getattr(o, "raw_bytes", None)
            is not None or getattr(o, "edited", False)))):
        doc.geometry_dirty = True
    if (_src_for_root and _src_scene_ok
            and not _nongeom
            and not getattr(doc, "geometry_dirty", False)
            and not getattr(doc, "lightmap_dirty", False)):
        try:
            _os, _oe = _find_toplevel(_src_for_root, b"\xF0\x00")
            if _os is not None:
                _rebuilt_root = _rebuild_f0_chunk(_src_for_root[_os:_oe], _os)
                if _rebuilt_root is not None:
                    root = _rebuilt_root
        except Exception:
            root = None

    if root is None:
        nid_map = None
        if _src_for_root:
            try:
                _os, _oe = _find_toplevel(_src_for_root, b"\xF0\x00")
                if _os is not None:
                    got = _rebuild_root_preserving(
                        _src_for_root, _os, _oe, doc, detail_tid,
                        doc.global_detail_scale)
                    if got is not None:
                        root, nid_map, _rstats = got
                        doc._last_root_stats = _rstats
            except Exception:
                root = None
                nid_map = None
        if root is None:
            nid = 1
            children = []
            nid_map = {}
            made = {}
            hang = []
            for n in doc.nodes:
                made[n.name] = _SN.group_chunk(n, nid)
                hang.append((n, made[n.name]))
                nid += 1
            for o in doc.objects:
                nid_map[id(o)] = nid
                c = _mesh_chunk(o, nid, detail_tex_id=detail_tid, detail_scale=doc.global_detail_scale)
                made.setdefault(o.name, c)
                hang.append((o, c))
                nid += 1
            for e, c in hang:
                up = made.get(e.parent_name) if e.parent_name else None
                if up is None or up is c:
                    children.append(c)
                else:
                    up.add(c)
                    up.add(W.Chunk(W.T_01))
            root = _root_group(children)
            if len(children) != len(hang):
                _back = {id(c): e for e, c in hang}
                nid_map.update({k: v for k, v in _renumber_node_ids(root, _back)[0].items() if k in nid_map})
        doc._node_ids = nid_map

    if no_lightmap_pages(doc):
        strip_tree_lightmaps(root)

    progress(0.3, "Writing the instances")
    insts = []
    for s in doc.snias:
        insts.append(W.snia_instance(
            s.name, name_tpl=s.tpl, name_class=s.cls,
            matrix=struct.pack("<16f", *s.matrix16()),
            psheet=(s.script or None)))
    if not insts:
        insts = [W.snia_instance("start_pos", matrix=W.matrix16(0, 0, 0))]

    inst_chunk = None
    _sb_i = getattr(doc, "_source_bytes", None)
    if _sb_i:
        try:
            import wr_actorlib as _ALi
            src_bytes = _sb_i
            bs, be = _find_toplevel(src_bytes, b"\xB8\x01")
            if bs is not None:
                src_kids = []
                q = bs + 10
                while q + 6 <= be:
                    qe = struct.unpack_from("<I", src_bytes, q + 2)[0]
                    if not (q + 6 <= qe <= be):
                        src_kids = []
                        break
                    if src_bytes[q:q + 2] == b"\xB9\x01":
                        src_kids.append((q, qe))
                    q = qe
                n_src = struct.unpack_from("<I", src_bytes, bs + 6)[0]
                if src_kids and len(src_kids) == n_src and len(doc.snias) >= n_src:
                    keep_ok = True
                    parts = []
                    _src_sn = source_snias(src_bytes)
                    for i in range(n_src):
                        sn = doc.snias[i]
                        _match = _src_sn[i] if i < len(_src_sn) else None
                        if (getattr(sn, "edited", False)
                                or not _snia_matches_source(sn, _match)):
                            parts.append([insts[i]])
                        else:
                            node, _ = _ALi._parse_chunk(src_bytes, *src_kids[i])
                            if node is None:
                                keep_ok = False
                                break
                            parts.append([_ALi._to_chunk(node)])
                    if keep_ok:
                        for i in range(n_src, len(doc.snias)):
                            parts.append([insts[i]])
                        c = W.Chunk(b"\xB8\x01", W._u32(len(parts)))
                        for grp in parts:
                            c.add(*(grp if isinstance(grp, list) else [grp]))
                        inst_chunk = c
        except Exception:
            inst_chunk = None
    if inst_chunk is None:
        inst_chunk = W.inst_list(insts)

    lts = []
    for lg in doc.lights:
        tmap = {"omni": 0, "spot": 1, "ambient": 2, "amb": 2}
        lt = tmap.get(str(lg.ltype).lower(), 0)
        rgb = tuple(c / 255.0 if abs(c) > 1 else c for c in lg.rgb)
        lts.append(W.light(lt, lg.name,
                           (struct.pack("<16f", *lg.axes, lg.pos[0], lg.pos[1], lg.pos[2], 1.0)
                            if lg.axes else W.matrix16(lg.pos[0], lg.pos[1], lg.pos[2])),
                           rgb, flags=lg.file_flags(), cone=lg.cone, near=lg.near, far=lg.far, layer=lg.layer,
                           script=lg.script, targets=lg.targets))

    _nids = getattr(doc, "_node_ids", None) or {}
    coll_objs, coll_nids = [], []
    for _i, o in enumerate(doc.objects):
        if not o.collide or o.is_domain or o.no_collision:
            continue
        coll_objs.append({"verts": o.verts, "faces": o.faces})
        coll_nids.append(_nids.get(id(o), _i + 1))
    coll_nnodes = (max(coll_nids) + 1) if coll_nids else 1
    coll_nnodes = max(coll_nnodes, len(doc.objects) + 1)
    gx, gy, gz = doc.grid
    coll_bbox = None
    if coll_objs and getattr(doc, "auto_grid", True):
        try:
            import wr_collision as _WCg
            gx, gy, gz = _WCg.auto_grid_for(coll_objs)
        except Exception:
            pass
    else:
        _sb = getattr(doc, "_source_bytes", None)
        _sg = _source_collision_grid(_sb) if _sb else None
        if _sg:
            (gx, gy, gz), coll_bbox = _sg

    tex_chunk = None
    _src_tex = getattr(doc, "_source_bytes", None)
    if _src_tex:
        try:
            _src_names, _src_lay = _scan_textures_bytes(_src_tex,
                                                        with_layers=True)
            _cur = list(doc.textures)
            _same_lay = _src_lay == (getattr(doc, "tex_layers", None) or {})
            if _same_lay and (_cur == _src_names or
                    (_cur[:-1] == _src_names and _cur and _cur[-1].lower() == "white"
                     and "white" not in [t.lower() for t in _src_names])):
                _ts, _te = _find_toplevel(_src_tex, b"\x55\x01")
                if _ts is not None:
                    import wr_actorlib as _ALt
                    node, _ = _ALt._parse_chunk(_src_tex, _ts, _te)
                    if node is not None:
                        tex_chunk = _ALt._to_chunk(node)
        except Exception:
            tex_chunk = None
    if tex_chunk is None:
        tex_chunk = W.tex_list(doc.textures, layers=getattr(doc, "tex_layers", None))

    top = [tex_chunk, W.Chunk(W.T_01)]
    src_bytes = getattr(doc, "_source_bytes", None)
    reused_coll = False
    _renum = (getattr(doc, "_last_root_stats", None) or {}).get("renumbered", 0)
    if (src_bytes and not getattr(doc, "geometry_dirty", False)
            and not _renum and _src_ids_ok):
        try:
            import wr_actorlib as _ALc
            cs, ce = _find_toplevel(src_bytes, b"\x1F\x02")
            if cs is not None:
                node, _ = _ALc._parse_chunk(src_bytes, cs, ce)
                if node is not None:
                    top += [_ALc._to_chunk(node), W.Chunk(W.T_01)]
                    reused_coll = True
        except Exception:
            reused_coll = False
    if not reused_coll and coll_objs:
        progress(0.35, "Building the collision")
        try:
            import wr_collision as _WC
            _parts = _WC.build_collision_parts(
                coll_objs, node_ids=coll_nids, n_nodes=coll_nnodes,
                grid=(gx, gy, gz), bbox=coll_bbox,
                fine=getattr(doc, "collision_fine", True),
                progress=lambda k: progress(0.35 + 0.35 * k, "Building the collision %d%%" % int(k * 100)))
            _cc = W.Chunk(_WC.T_1F02)
            for _tag, _body in _parts:
                _cc.add(W.Chunk(_tag, _body))
            top += [_cc, W.Chunk(W.T_01)]
        except Exception:
            _cv, _cf = [], []
            for _o in doc.objects:
                if not _o.collide or _o.is_domain or _o.no_collision:
                    continue
                _b = len(_cv)
                _cv.extend(_o.verts)
                for _f in _o.faces:
                    _cf.append((_f[0] + _b, _f[1] + _b, _f[2] + _b))
            if _cv and _cf:
                top += [W.collision_chunk(_cv, _cf, gx, gy, gz), W.Chunk(W.T_01)]
    top += [root, W.Chunk(W.T_01)]
    progress(0.7, "Writing the actors")
    pending = list(getattr(doc, "pending_actors", []) or [])
    src_data = getattr(doc, "_source_bytes", None)

    edited = []
    if edited and src_data:
        buf = bytearray(src_data)
        for m in edited:
            inv = _mat_inverse(m.world_mat) if m.world_mat else None
            n = min(len(m.verts), len(m.local_verts))
            for i in range(n):
                wx, wy, wz = m.verts[i]
                if inv:
                    lx, ly, lz = _apply_mat(inv, wx, wy, wz)
                else:
                    lx, ly, lz = wx, wy, wz
                off = m.f1_offset + 10 + i * 12
                if off + 12 <= len(buf):
                    struct.pack_into("<fff", buf, off, lx, ly, lz)
        src_data = bytes(buf)

    try:
        import wr_actorlib as _AL


        kids = []
        overrides = dict(getattr(doc, "tpl_overrides", None) or {})
        _loose = []
        for ch in (getattr(doc, "pending_tpl_chunks", None) or []):
            _pn = chunk_template_name(ch)
            if _pn and _pn not in overrides:
                overrides[_pn] = ch
            else:
                _loose.append(ch)
        if src_data or overrides:
            try:
                _need = actor_meshes_need_write(doc)
                for _tn, _ms in _need.items():
                    _had = overrides.get(_tn)
                    if _had is None and not src_data:
                        continue
                    _ch = rebuild_template_meshes(src_data, _tn, _ms, doc, W, _AL,
                                                  tree=copy.deepcopy(_had))
                    if _ch is not None:
                        overrides[_tn] = _ch
                if _need:
                    doc._actor_rebuilds = sorted(_need)
            except Exception as _e:
                doc._tex_warnings = getattr(doc, "_tex_warnings", [])
                doc._tex_warnings.append(
                    "actor mesh edits could not be written back (%s); the "
                    "templates were preserved unchanged" % _e)
        _sed = {k: v for k, v in (getattr(doc, "tpl_script_edits", None)
                                  or {}).items()}
        if _sed:
            import wr_keyframe as _KFs
            _blocks = {n: (s, e) for n, _c, s, e
                       in (_KFs.template_blocks(src_data) if src_data else [])}
            _done = []
            for _tn, _txt in _sed.items():
                try:
                    if _tn in overrides:
                        _raw = overrides[_tn].to_bytes(0)
                        _ch = template_script_chunk(_raw, 0, len(_raw), _txt,
                                                    W, _AL)
                    elif _tn in _blocks:
                        _s0, _e0 = _blocks[_tn]
                        _ch = template_script_chunk(src_data, _s0, _e0, _txt,
                                                    W, _AL)
                    else:
                        continue
                    if _ch is not None:
                        overrides[_tn] = _ch
                        _done.append(_tn)
                except Exception:
                    pass
            if _done:
                doc._tpl_script_writes = sorted(_done)
        _ned = dict(getattr(doc, "node_script_edits", None) or {})
        if _ned:
            import wr_keyframe as _KFn
            _blocks_n = {n: (s, e) for n, _c, s, e
                         in (_KFn.template_blocks(src_data) if src_data else [])}
            _ndone = []
            for (_tn, _nn), _txt in sorted(_ned.items()):
                try:
                    if _tn in overrides:
                        _raw = overrides[_tn].to_bytes(0)
                        _ch = node_script_chunk(_raw, 0, len(_raw), _nn, _txt, W, _AL)
                    elif _tn in _blocks_n:
                        _s0, _e0 = _blocks_n[_tn]
                        _ch = node_script_chunk(src_data, _s0, _e0, _nn, _txt, W, _AL)
                    else:
                        continue
                    if _ch is not None:
                        overrides[_tn] = _ch
                        _ndone.append("%s/%s" % (_tn, _nn))
                except Exception:
                    pass
            if _ndone:
                doc._node_script_writes = _ndone
        if src_data:
            try:
                import wr_keyframe as _KFi, wr_tplanim as _TAi
                _idfix = []
                for _tn, _c, _s0, _e0 in _KFi.template_blocks(src_data):
                    if _tn in overrides:
                        _TAi.fix_node_ids(overrides[_tn])
                        continue
                    _nd, _ = _AL._parse_chunk(src_data, _s0, _e0)
                    if _nd is None:
                        continue
                    _tr = _AL._to_chunk(_nd)
                    if _TAi.fix_node_ids(_tr):
                        overrides[_tn] = _tr
                        _idfix.append(_tn)
                if _idfix:
                    doc._tpl_id_fixes = _idfix
            except Exception:
                pass

        if src_data:
            import wrtpl as _WT
            _ntex = len(doc.textures)
            _fixed = []
            for a in (_WT.extract_tpl_actors(src_data) or []):
                nm = a.get("name")
                if nm in overrides:
                    kids.append(overrides.pop(nm))
                    continue
                _sd, _s0, _e0 = src_data, a["e4_offset"], a["end_offset"]
                if no_lightmap_pages(doc):
                    node, _ = _AL._parse_chunk(_sd, _s0, _e0)
                    if node is not None:
                        _tr = _AL._to_chunk(node)
                        if strip_tree_lightmaps(_tr):
                            _sd = _tr.to_bytes(0)
                            _s0, _e0 = 0, len(_sd)
                _blk = _sd[_s0:_e0]
                _bad = {t for _o, t in _AL.block_texture_refs(_blk)
                        if t is not None and (t >= _ntex or t < -1)}
                if _bad:
                    try:
                        _white = _AL._white_id(doc)
                        _ntex = len(doc.textures)
                        _norm = _AL._normalize(_sd, _s0, _e0)
                        _new = _AL.remap_block_textures(
                            _norm, {t: _white for t in _bad})
                        _node, _ = _AL._parse_chunk(_new, 0, len(_new))
                        if _node is not None:
                            kids.append(_AL._to_chunk(_node))
                            _fixed.append("%s (%d pass(es), index %s -> white)"
                                          % (nm, len(_bad), sorted(_bad)[:4]))
                            continue
                    except Exception:
                        pass
                node, _ = _AL._parse_chunk(_sd, _s0, _e0)
                if node is not None:
                    kids.append(_AL._to_chunk(node))
            if _fixed:
                doc._tex_warnings = getattr(doc, "_tex_warnings", [])
                doc._tex_warnings.append(
                    "re-pointed material passes that fell outside the "
                    "%d-entry texture list at white; they would have crashed "
                    "the engine on load: %s" % (_ntex, "; ".join(_fixed[:6])))
                doc._actor_tex_repairs = _fixed
        for ch in overrides.values():
            kids.append(ch)
        for pa in pending:
            node, _ = _AL._parse_chunk(pa["block"], 0, len(pa["block"]))
            if node is not None:
                kids.append(_AL._to_chunk(node))
        for ch in _loose:
            kids.append(ch)
        kids = without_dropped(doc, kids)
        kids = renamed_template_nodes(doc, kids)
        if no_lightmap_pages(doc):
            for _i, k in enumerate(kids):
                if tree_has_lightmap(k):
                    kids[_i] = k = copy.deepcopy(k)
                    strip_tree_lightmaps(k)
        if kids:
            cont = W.Chunk(b"\xEA\x01", W._u32(len(kids)))
            for k in kids:
                cont.add(k)
            top += [cont, W.Chunk(W.T_01)]
    except Exception as _tpl_err:
        _kept = False
        if src_bytes:
            try:
                ts, te = _find_toplevel(src_bytes, b"\xEA\x01")
                if ts is not None:
                    import wr_actorlib as _ALt
                    node, _ = _ALt._parse_chunk(src_bytes, ts, te)
                    if node is not None:
                        top += [_ALt._to_chunk(node), W.Chunk(W.T_01)]
                        _kept = True
            except Exception:
                _kept = False
        doc._tex_warnings = getattr(doc, "_tex_warnings", [])
        doc._tex_warnings.append(
            "the template list (doors, water, buttons...) could not be rebuilt "
            "(%s: %s); %s" % (type(_tpl_err).__name__, _tpl_err,
                              "the original list was kept, template edits were not saved"
                              if _kept else "the level was saved WITHOUT templates"))

    progress(0.8, "Writing the lights")
    light_chunk = None
    if src_bytes and not getattr(doc, "lights_dirty", False):
        try:
            ls, le = _find_toplevel(src_bytes, b"\x80\x02")
            if ls is not None:
                import wr_actorlib as _ALl
                node, _ = _ALl._parse_chunk(src_bytes, ls, le)
                if node is not None:
                    light_chunk = _ALl._to_chunk(node)
                    n_src = struct.unpack_from("<I", src_bytes, ls + 6)[0]

                    _src_lg = source_lights(src_bytes)
                    _kids = list(light_chunk.kids)
                    _runs = []
                    _cur = None
                    for k, ch in enumerate(_kids):
                        if ch.tag == b"\x81\x02":
                            _cur = k
                        elif ch.tag == b"\x01\x00" and _cur is not None:
                            _runs.append((_cur, k))
                            _cur = None
                    n_rep = 0
                    if len(_runs) == n_src:
                        out = []
                        prev = 0
                        for i, (a, b) in enumerate(_runs):
                            out.extend(_kids[prev:a])
                            replace = (i < len(lts) and i < len(_src_lg)
                                       and i < len(doc.lights)
                                       and not _light_matches_source(
                                           doc.lights[i], _src_lg[i]))
                            if replace:
                                fresh = lts[i]
                                out.extend(fresh)
                                n_rep += 1
                            else:
                                out.extend(_kids[a:b + 1])
                            prev = b + 1
                        out.extend(_kids[prev:])
                        if n_rep:
                            light_chunk.kids = out
                            doc._light_edits = n_rep

                    extra = lts[n_src:] if len(lts) > n_src else []
                    if extra:
                        for chunks in extra:
                            light_chunk.add(*chunks)
                        light_chunk.payload = W._u32(n_src + len(extra))
        except Exception:
            light_chunk = None
    if light_chunk is None:
        light_chunk = W.light_list(lts)

    try:
        _sels = read_named_selections(src_bytes) if src_bytes else []
    except Exception:
        _sels = []
    namedsel_chunk = W.namedsel_list(_sels) if _sels else W.namedsel_list_empty()

    top += [
        inst_chunk, W.Chunk(W.T_01),
        light_chunk, W.Chunk(W.T_01),
        namedsel_chunk,
    ]
    if doc.music:
        top.append(W.global_psheet(
            merge_global_sheet(getattr(doc, "global_sheet", ""), doc.music)))

    if src_bytes:
        try:
            import wr_actorlib as _ALx
            if getattr(doc, "camera_chunk", None) is not None:
                _emitted_extra = (b"\xAC\x03",)
            else:
                _emitted_extra = ()
            _emitted = {b"\x55\x01", b"\x1F\x02", b"\xF0\x00", b"\xEA\x01",
                        b"\xB8\x01", b"\x80\x02", b"\x1D\x02", b"\x01\x00"}
            _emitted.update(_emitted_extra)
            if doc.music:
                _emitted.add(b"\x1E\x02")
            for tag, s, e in _toplevel_chunks(src_bytes):
                if tag in _emitted:
                    continue
                try:
                    node, _ = _ALx._parse_chunk(src_bytes, s, e)
                    if node is not None:
                        top.append(_ALx._to_chunk(node))
                except Exception:
                    doc._tex_warnings = list(getattr(doc, "_tex_warnings", None) or []) + [
                        "a part of this level (%s) could not be read and is not in the saved file; keep the old file"
                        % bytes(tag)[::-1].hex().upper()]
        except Exception:
            pass

    if getattr(doc, "camera_chunk", None) is not None:
        top.append(doc.camera_chunk)

    progress(0.84, "Putting the file together")
    blob = W.serialize_sequence(top, 0)

    doc._structure_problems = verify_structure(blob)

    progress(0.9, "Writing the file")
    write_file(path, blob)
    save_lightmap_opts(doc, path)
    doc.source_path = path
    doc.dirty = False
    return blob


_VERIFY_COUNT_PREFIX = frozenset({
    0x0106,
    0x00F3,
    0x0109, 0x0104, 0x010B,
    0x0155, 0x01B8, 0x0280, 0x021D, 0x01EA,
    0x02E6, 0x02E8, 0x02E9, 0x02F9, 0x02EE,
})
_VERIFY_PLAIN = frozenset({
    0x00F0,
    0x02E4,
    0x0107,
    0x00FD,
    0x021F,
    0x03AC,
    0x021E,
})


def verify_structure(blob, max_report=25):
    problems = []
    n = len(blob)

    def bad(msg, off, path):
        if len(problems) < max_report:
            problems.append("@%d %s%s"
                            % (off, msg,
                               ("  in " + "/".join(path)) if path else ""))

    def rec(start, end, path, depth):
        if depth > 40:
            bad("nesting deeper than 40 levels", start, path)
            return
        p = start
        guard = 0
        while p + 6 <= end:
            guard += 1
            if guard > 4000000:
                bad("runaway chunk chain", p, path)
                return
            tag = struct.unpack_from("<H", blob, p)[0]
            ce = struct.unpack_from("<I", blob, p + 2)[0]
            if ce < p + 6:
                bad("chunk %04X ends (%d) before it starts" % (tag, ce), p, path)
                return
            if ce > end:
                bad("chunk %04X ends at %d, past its parent's end %d"
                    % (tag, ce, end), p, path)
                return
            body = p + 6
            cs = body + 4 if tag in _VERIFY_COUNT_PREFIX else body
            if (tag in _VERIFY_COUNT_PREFIX or tag in _VERIFY_PLAIN) and cs < ce:
                rec(cs, ce, path + ["%04X" % tag], depth + 1)
            p = ce
        if p != end:
            bad("children stop at %d but the chunk ends at %d (%d bytes "
                "unaccounted for)" % (p, end, end - p), start, path)

    p = 0
    while p + 6 <= n:
        tag = struct.unpack_from("<H", blob, p)[0]
        ce = struct.unpack_from("<I", blob, p + 2)[0]
        if ce < p + 6 or ce > n:
            bad("top-level chunk %04X has an impossible end offset %d "
                "(file is %d bytes)" % (tag, ce, n), p, [])
            break
        body = p + 6
        cs = body + 4 if tag in _VERIFY_COUNT_PREFIX else body
        if (tag in _VERIFY_COUNT_PREFIX or tag in _VERIFY_PLAIN) and cs < ce:
            rec(cs, ce, ["%04X" % tag], 1)
        p = ce
    if p != n and not problems:
        bad("top-level chain stops at %d but the file is %d bytes" % (p, n),
            p, [])
    problems.extend(check_scene_tree(blob)[:max(0, max_report - len(problems))])
    problems.extend(check_node_ids(blob)[:max(0, max_report - len(problems))])
    return problems


SCENE_NAME_BUF = 0x80


def check_node_ids(blob):
    out = []
    try:
        s, e = _find_toplevel(blob, b"\xF0\x00")
        if s is None:
            return out
        tree, _ = _parse_f0_tree(blob, s, e)
        if tree is None:
            return out
    except Exception:
        return out
    ids = []

    def walk(n):
        ids.append(_node_id_of(n))
        for k in n["kids"]:
            if k["tag"] == b"\xF0\x00":
                walk(k)
    walk(tree)
    n = len(ids)
    over = sorted({i for i in ids if i >= n or i < 0})
    if over:
        out.append(
            "scene node ids %s are out of range for a %d-node tree -- "
            "objMakePtrListID stops there and every node after it gets a NULL "
            "slot, which crashes cdtCOLL_SCN_INST::RefineIndList"
            % (", ".join(str(i) for i in over[:8])
               + (" ..." if len(over) > 8 else ""), n))
    seen, dup = set(), set()
    for i in ids:
        if i in seen:
            dup.add(i)
        seen.add(i)
    if dup:
        out.append(
            "scene node ids %s are used more than once -- the later node takes "
            "the id table slot and the earlier one can never be resolved"
            % ", ".join(str(i) for i in sorted(dup)[:8]))
    return out


def check_scene_tree(blob):
    problems = []
    try:
        s, e = _find_toplevel(blob, b"\xF0\x00")
    except Exception:
        return problems
    if s is None:
        return problems
    n = len(blob)

    def node(p, limit, depth):
        if depth > 60 or p + 6 > limit:
            return None
        end = struct.unpack_from("<I", blob, p + 2)[0]
        if not (p + 6 <= end <= limit):
            problems.append("scene node at %d claims to end at %d" % (p, end))
            return None
        q = p + 6
        while q + 6 <= end:
            t = struct.unpack_from("<H", blob, q)[0]
            ce = struct.unpack_from("<I", blob, q + 2)[0]
            if t == 1:
                problems.append(
                    "scene node at %d holds a stray 01 00 at %d - _sioReadObj "
                    "ends the node there and reads its remaining children as "
                    "siblings" % (p, q))
                return None
            if not (q + 6 <= ce <= end):
                problems.append("scene node at %d: child %04X at %d claims end "
                                "%d" % (p, t, q, ce))
                return None
            if t == 0xF0:
                nq = node(q, end, depth + 1)
                if nq is None:
                    return None
                q = nq
                continue
            if t == 0xF4 and ce - q - 6 > SCENE_NAME_BUF:
                problems.append(
                    "scene node at %d has a %d-byte name chunk; _sioReadObj "
                    "reads it into a %d-byte stack buffer"
                    % (p, ce - q - 6, SCENE_NAME_BUF))
            q = ce
        if q != end:
            problems.append("scene node at %d: children end at %d, header says "
                            "%d" % (p, q, end))
            return None
        if end + 6 > limit or struct.unpack_from("<H", blob, end)[0] != 1:
            problems.append(
                "scene node at %d is not followed by a 01 00 - _sioReadObj "
                "keeps reading past it and consumes the chunks that follow "
                "the scene (the template and instance lists), so the level "
                "loads with no actors and no SNIA instances at all" % p)
            return None
        return end + 6

    q = node(s, n, 0)
    if q is not None and q != e + 6:
        problems.append("the scene tree ends at %d but its 00 F0 chunk plus "
                        "terminator ends at %d" % (q, e + 6))
    return problems


def verify_blob(blob):
    try:
        return W.verify(blob)
    except Exception as e:
        return {"error": repr(e)}


try:
    import wr_authoring as _AUTH
    _KNOWN_SECTIONS = set(_AUTH.KNOWN_SECTIONS)
    _section_base = _AUTH.section_base
    _INT_ONLY_KEYS = set(getattr(_AUTH, "INT_ONLY_KEYS", ()))
except Exception:
    _AUTH = None
    _KNOWN_SECTIONS = {
        "TELEPORT", "DOMAIN", "IACTIVE", "AI_SPAWN", "ON_ACTION", "ON_START",
        "ON_COMPLETE", "ON_ACTIVATE", "ON_DEACTIVATE", "BUTTON", "TRAMPOLINE",
        "MUSIC", "PORTAL", "DOOR", "ITEM", "SOUND", "LIGHTING", "FLAME",
    }

    _INT_ONLY_KEYS = {("FLAME", "islight"), ("FLAME", "isdaynight")}

    def _section_base(name):
        n = (name or "").strip()
        return re.sub(r"_\d+$", "", n)
_KNOWN_CMDS = {"ACTIVATE", "DEACTIVATE", "LOCK", "UNLOCK", "USE_KEY", "PICK",
               "CLEAN", "SHOW", "STOP", "SET", "TOGGLE", "OPEN", "CLOSE",
               "START", "PUSH", "POP", "READY", "SPAWN", "FIND", "ENABLE_IACTION", "DISABLE_IACTION",
               "ACTIVATE_PLR_VISIBILITY"}

_MUSIC_TRACKS = {
    "city_soft", "city_hard", "city_fight",
    "greek_soft", "greek_hard", "greek_fight",
    "indoor_soft", "indoor_hard", "indoor_fight",
    "dungeon_soft", "dungeon_fight",
    "hall_soft", "hall_fight",
    "waterfall_soft", "waterfall_hard",
    "stonemine",
}
_MUSIC_TRACK_KEYS = {"soft", "hard", "fight", "cur",
                     "softmusic", "hardmusic", "fightmusic", "curmusic"}
_MUSIC_TEMPO_WORDS = {"soft", "hard", "fight"}


_QUOTED = '"'
_QUOTE_EXEMPT = set(getattr(_AUTH, "QUOTE_EXEMPT", ()) or ())


def _key_type(section, key):
    if _AUTH is None:
        return None
    base = _section_base(section or "").upper()
    ent = None
    for nm, val in _AUTH.SECTIONS.items():
        if nm.split("_%d")[0].split('_"')[0].upper() == base:
            ent = val
            break
    if ent is None:
        return None
    keys = ent[1] or {}
    k = (key or "").strip()
    got = keys.get(k)
    if got is None:
        kl = k.lower()
        kl_n = re.sub(r"_?\d+$", "", kl)
        for nm, v in keys.items():
            n2 = nm.lower()
            if n2 == kl or re.sub(r"_?%d$", "", n2) == kl_n:
                got = v
                break
    if not got:
        try:
            return _AUTH.iaction_slot_type(section, key)
        except Exception:
            return None
    t = str(got).strip().split("-")[0].strip().lower()
    return t if t in ("s", "b", "i", "f", "col") else None


_SECTION_KEYS_CACHE = {}


def _section_keys(section):
    if _AUTH is None:
        return None
    base = _section_base(section or "").upper()
    if base in _SECTION_KEYS_CACHE:
        return _SECTION_KEYS_CACHE[base]
    got = _section_keys_uncached(base)
    _SECTION_KEYS_CACHE[base] = got
    return got


def _section_keys_uncached(base):
    for nm, val in _AUTH.SECTIONS.items():
        if nm.split("_%d")[0].split('_"')[0].upper() == base:
            out = {}
            for k in (val[1] or {}):
                for part in str(k).split("/"):
                    part = part.strip()
                    if part:
                        out.setdefault(part.lower(), part)
            return out
    return None


def _unknown_key_warning(section, key):
    k = (key or "").strip()
    if not k or k.startswith("_"):
        return None
    base = _section_base(section or "").upper()
    if _AUTH and (base, k.lower()) in _AUTH.DEAD_KEYS:
        use = _AUTH.DEAD_KEYS[(base, k.lower())]
        return "[%s] the game never reads %s%s" % (base, k, ", it reads %s" % use if use else ", it does nothing")
    if base == "FRAME":
        m = re.match(r"^(create|destroy|animate|command|constraint|sound|music|camera_cut|fade)_(?:\d+_)?(.*)$", k, re.I)
        if m and m.group(1).lower() == "sound":
            return None
        if m and m.group(1).lower() == "command":
            section, k = "ON_ACTION", m.group(2)
        elif m:
            k = "%s_%s" % m.groups()
    known = _section_keys(section)
    if not known:
        return None
    kl = k.lower()
    if kl in known:
        return None
    kn = re.sub(r"_?\d+$", "", kl)
    for nm in known:
        if nm == kl or re.sub(r"_?%d$", "", nm) == kn:
            return None
    try:
        if _AUTH.iaction_slot_type(section, k):
            return None
    except Exception:
        pass
    import difflib
    hint = ""
    near = difflib.get_close_matches(kl, sorted(known), 1, 0.7)
    if near:
        hint = " Did you mean %s?" % known[near[0]]
    else:
        base = _section_base(section or "").upper()
        best = None
        for nm, val in (_AUTH.SECTIONS.items() if _AUTH else ()):
            other = nm.split("_%d")[0].split('_"')[0].upper()
            if other == base:
                continue
            for cand in (val[1] or {}):
                for part in str(cand).split("/"):
                    part = part.strip()
                    if not part:
                        continue
                    pl = part.lower()
                    if pl == kl or (len(kl) >= 4 and pl.startswith(kl)) \
                            or difflib.get_close_matches(kl, [pl], 1, 0.8):
                        best = best or (other, part)
        if best:
            hint = " [%s] has %s -- is the line under the wrong heading?" \
                   % (best[0], best[1])
    return ("[%s] has no key %r. The engine looks a key up by name and "
            "treats a miss as 'not set', so a misspelt one does nothing at "
            "all.%s" % (_section_base(section or "").upper(), k, hint))


def _quote_warning(section, key, val):
    v = (val or "").strip()
    if not v or (_AUTH and (_section_base(section or "").upper(), (key or "").strip().lower()) in _AUTH.DEAD_KEYS):
        return None
    t = _key_type(section, key)
    if t is None:
        return None
    if (_section_base(section or "").upper(),
            (key or "").strip().lower()) in _QUOTE_EXEMPT:
        return None
    quoted = len(v) >= 2 and v[0] == _QUOTED and v[-1] == _QUOTED
    if t == "s" and not quoted:
        return ('[%s] %s is a NAME and the shipped levels always quote one: '
                'write %s = "%s"' % (section, key, key, v))
    if t in ("b", "i", "f") and quoted:
        return ("[%s] %s is a %s and the shipped levels never quote one: "
                "write %s = %s"
                % (section, key,
                   {"b": "yes/no", "i": "whole number",
                    "f": "number"}[t], key, v.strip(_QUOTED)))
    return None


def _numbering_warnings(text):
    out, events, frames, names, here = [], {}, {}, {}, None
    for i, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        m = re.match(r"^\[\s*(.*?)\s*\]$", line)
        if m:
            here = m.group(1)
            e = re.match(r"^ON_(?:ACTIVATE|DEACTIVATE|START|STOP|ACTION|COMPLETE|LOCK_CMD|UNLOCK_CMD|LOCK|UNLOCK)"
                         r"(?:_(\d+))?$", here, re.I)
            if e:
                events.setdefault(int(e.group(1) or 0), (i, here))
            continue
        k = re.match(r"^objName(?:_(\d+))?\s*=", line, re.I)
        if k and here and here.upper().startswith("ON_"):
            names.setdefault(here, {})[int(k.group(1) or 0)] = i
    n = 0
    while n in events:
        n += 1
    late = [events[k] for k in sorted(events) if k > n]
    if late:
        want = "no block without a number" if n == 0 else "no block with the number %d" % n
        out.append("line %d: the game never reads [%s]%s: there is %s, and it stops counting there"
                   % (late[0][0], late[0][1], " and %d more" % (len(late) - 1) if len(late) > 1 else "", want))
    for sec, got in names.items():
        n = 0
        while n in got:
            n += 1
        late = [k for k in sorted(got) if k > n]
        if late:
            out.append("line %d: [%s] objName_%d is never read, because %s is missing"
                       % (got[late[0]], sec, late[0], "objName_%d" % n if n else "objName"))
    size = len("\r\n".join(text.strip().splitlines()))
    if size > 4095:
        out.append("the script has %d characters and the game reads only the first 4095" % size)
    return out


def validate_script(text):
    warnings = []
    if not text or not text.strip():
        return warnings
    open_section = None
    warnings += _numbering_warnings(text)
    for i, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if not line.strip("".join(chr(c) for c in range(32)) + "\x7f"):
            continue
        if line.startswith("[") and line.endswith("]"):
            sec = line[1:-1]
            if sec.startswith("_"):
                open_section = None
                continue
            base = _section_base(sec).upper()
            if base not in _KNOWN_SECTIONS:
                warnings.append("line %d: unknown section [%s]" % (i, sec))
            open_section = sec
            continue
        if "=" not in line:
            warnings.append("line %d: not a key=value or [section] line: %r" % (i, line))
            continue
        key, val = line.split("=", 1)
        key = key.strip(); val = val.strip()
        if key.startswith("_"):
            continue
        if open_section:
            _uk = _unknown_key_warning(open_section, key)
            if _uk:
                warnings.append("line %d: %s" % (i, _uk))
            _sb = _section_base(open_section).upper()
            if (_sb, key.lower()) in _INT_ONLY_KEYS:
                _v = val.strip().strip('"')
                try:
                    int(_v, 10)
                except (TypeError, ValueError):
                    warnings.append(
                        "line %d: [%s] %s = %r is read with GetInt, which only "
                        "parses a number - use %s = 1. A word here reads as "
                        "'key absent' and the feature is silently skipped."
                        % (i, open_section, key, _v, key))
        if key.lower() == "cmd":
            cmd = val.strip().strip('"')
            if cmd and cmd.upper() not in _KNOWN_CMDS:
                warnings.append('line %d: unusual cmd "%s" '
                                "(known: %s)" % (i, cmd, ", ".join(sorted(_KNOWN_CMDS))))
        if (open_section or "").upper().startswith("MUSIC")\
                and key.lower() not in _MUSIC_TRACK_KEYS:
            warnings.append(
                'line %d: [MUSIC] has no key %r (expected soft/hard/fight/cur, '
                "or the softMusic/hardMusic/fightMusic/curMusic spelling)"
                % (i, key))
        if (open_section or "").upper().startswith("MUSIC")\
                and key.lower() in _MUSIC_TRACK_KEYS:
            t = val.strip().strip('"')
            tl = t.lower()
            if key.lower() in ("cur", "curmusic"):
                if tl and tl not in _MUSIC_TEMPO_WORDS:
                    warnings.append(
                        'line %d: cur should name a TEMPO (soft/hard/fight), '
                        'not a track ("%s")' % (i, t))
            elif tl and tl not in _MUSIC_TRACKS:
                near = [m for m in sorted(_MUSIC_TRACKS)
                        if m.split("_")[0] == tl.split("_")[0]]
                warnings.append(
                    'line %d: music track "%s" does not exist in '
                    "sounds/music%s" % (i, t,
                                        (" - that family has: %s"
                                         % ", ".join(near)) if near else ""))
        if val.count('"') % 2 != 0:
            warnings.append("line %d: unbalanced quote in value" % i)
        _qw = _quote_warning(open_section, key, val)
        if _qw:
            warnings.append("line %d: %s" % (i, _qw))
    return warnings


def _touch(doc, objs):
    for o in objs or ():
        o.edited = True
        o.raw_bytes = None
    if doc is not None:
        doc.mark_geometry_dirty()


def _copy_object(o, name):
    import copy as _copy
    c = _copy.deepcopy(o)
    c.name = name
    c.edited = True
    c.raw_bytes = None
    c.raw_off = 0
    return c


def array_objects(doc, objs, axis="x", count=4, spacing=None,
                  axis2=None, count2=1, spacing2=0.0, relative=True):
    objs = [o for o in (objs or []) if isinstance(o, EdObject)]
    if not objs or count < 1:
        return []
    count = int(count)
    count2 = max(1, int(count2 or 1))
    if count <= 1 and count2 <= 1:
        return []

    lo, hi = objects_bbox(objs)
    ai = {"x": 0, "y": 1, "z": 2}.get((axis or "x").lower(), 0)
    if spacing is None:
        spacing = (hi[ai] - lo[ai]) or 1.0
    step = [0.0, 0.0, 0.0]
    step[ai] = float(spacing)

    step2 = [0.0, 0.0, 0.0]
    if axis2 and count2 > 1:
        bi = {"x": 0, "y": 1, "z": 2}.get(str(axis2).lower(), 2)
        if spacing2 in (None, 0.0):
            spacing2 = (hi[bi] - lo[bi]) or 1.0
        step2[bi] = float(spacing2)

    taken = set(doc.object_names())
    made = []
    for j in range(count2):
        for i in range(count):
            if i == 0 and j == 0:
                continue
            dx = step[0] * i + step2[0] * j
            dy = step[1] * i + step2[1] * j
            dz = step[2] * i + step2[2] * j
            for o in objs:
                nm = unique_name(o.name, taken)
                taken.add(nm)
                c = _copy_object(o, nm)
                c.translate(dx, dy, dz)
                doc.objects.append(c)
                made.append(c)
    _touch(doc, made)
    return made


def mirror_object(o, axis="x", pivot=None, flip=True):
    ai = {"x": 0, "y": 1, "z": 2}.get((axis or "x").lower(), 0)
    p = pivot if pivot is not None else o.pivot()
    pv = p[ai]
    out = []
    for v in o.verts:
        v = list(v)
        v[ai] = 2.0 * pv - v[ai]
        out.append(tuple(v))
    o.verts = out
    if o.own_axes:
        o.own_axes = tuple(tuple(-c if k == ai else c for k, c in enumerate(d)) for d in o.own_axes)
    if o.origin is not None:
        og = list(o.origin)
        og[ai] = 2.0 * pv - og[ai]
        o.origin = tuple(og)
    if flip:
        o.flip_normals()
    return o


def mirror_objects(doc, objs, axis="x", pivot=None, copy=True,
                   pivot_mode="selection"):
    objs = [o for o in (objs or []) if isinstance(o, EdObject)]
    if not objs:
        return []
    ai = {"x": 0, "y": 1, "z": 2}.get((axis or "x").lower(), 0)
    shared = None
    if pivot is not None:
        shared = pivot
    elif pivot_mode == "selection":
        lo, hi = objects_bbox(objs)
        shared = [(lo[k] + hi[k]) * 0.5 for k in range(3)]

    taken = set(doc.object_names())
    targets = []
    for o in objs:
        if copy:
            nm = unique_name(o.name, taken)
            taken.add(nm)
            c = _copy_object(o, nm)
            doc.objects.append(c)
            targets.append(c)
        else:
            targets.append(o)
    for t in targets:
        mirror_object(t, axis=axis,
                      pivot=shared if shared is not None else t.pivot())
    _touch(doc, targets)
    return targets


def objects_bbox(objs):
    lo = [float("inf")] * 3
    hi = [float("-inf")] * 3
    for e in objs or ():
        if isinstance(e, EdObject) and e.verts:
            a, b = e.bbox()
        else:
            p = getattr(e, "pos", None)
            if p is None:
                continue
            a = b = p
        for k in range(3):
            lo[k] = min(lo[k], a[k])
            hi[k] = max(hi[k], b[k])
    if lo[0] > hi[0]:
        return (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
    return tuple(lo), tuple(hi)


def _entity_span(e, ai):
    if isinstance(e, EdObject) and e.verts:
        lo, hi = e.bbox()
        return lo[ai], (lo[ai] + hi[ai]) * 0.5, hi[ai]
    p = getattr(e, "pos", (0.0, 0.0, 0.0))
    return p[ai], p[ai], p[ai]


def _move_entity(e, dx, dy, dz):
    if isinstance(e, EdObject):
        e.translate(dx, dy, dz)
    else:
        p = getattr(e, "pos", None)
        if p is not None:
            e.pos = (p[0] + dx, p[1] + dy, p[2] + dz)


def align_objects(doc, ents, axis="x", mode="center", ref=None):
    ents = [e for e in (ents or [])
            if isinstance(e, (EdObject, EdSnia, EdLight))]
    if len(ents) < 1:
        return 0
    ai = {"x": 0, "y": 1, "z": 2}.get((axis or "x").lower(), 0)

    if ref is not None and ref in ents:
        tmin, tcen, tmax = _entity_span(ref, ai)
    else:
        lo, hi = objects_bbox(ents)
        tmin, tcen, tmax = lo[ai], (lo[ai] + hi[ai]) * 0.5, hi[ai]
    target = {"min": tmin, "max": tmax}.get(mode, tcen)

    moved = 0
    for e in ents:
        if e is ref:
            continue
        emin, ecen, emax = _entity_span(e, ai)
        cur = {"min": emin, "max": emax}.get(mode, ecen)
        d = target - cur
        if abs(d) < 1e-9:
            continue
        delta = [0.0, 0.0, 0.0]
        delta[ai] = d
        _move_entity(e, *delta)
        moved += 1
    _touch(doc, [e for e in ents if isinstance(e, EdObject)])
    return moved


SNAP_MODES = ("center", "base", "top", "min_x", "max_x", "min_z", "max_z")


def snap_to_active(doc, ents, active, mode="center", gap=0.0):
    if active is None:
        return 0
    amin_y, acen_y, amax_y = _entity_span(active, 1)
    acen = [_entity_span(active, k)[1] for k in range(3)]
    moved = 0
    for e in ents or ():
        if e is active or not isinstance(e, (EdObject, EdSnia, EdLight)):
            continue
        d = [0.0, 0.0, 0.0]
        if mode == "center":
            for k in range(3):
                d[k] = acen[k] - _entity_span(e, k)[1]
        elif mode in ("base", "top"):
            for k in (0, 2):
                d[k] = acen[k] - _entity_span(e, k)[1]
            emin, _c, emax = _entity_span(e, 1)
            d[1] = (amax_y + gap - emin) if mode == "base" else (amin_y - gap - emax)
        elif mode in ("min_x", "max_x", "min_z", "max_z"):
            ai = 0 if mode.endswith("x") else 2
            for k in range(3):
                if k != ai:
                    d[k] = acen[k] - _entity_span(e, k)[1]
            amn, _ac, amx = _entity_span(active, ai)
            emn, _ec, emx = _entity_span(e, ai)
            d[ai] = (amn - gap - emx) if mode.startswith("min") else (amx + gap - emn)
        _move_entity(e, *d)
        moved += 1
    _touch(doc, [e for e in (ents or []) if isinstance(e, EdObject)])
    return moved


def connected_shells(o):
    faces = o.faces or []
    if not faces:
        return []
    parent = {}

    def find(a):
        while parent.get(a, a) != a:
            parent[a] = parent.get(parent[a], parent[a])
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for f in faces:
        for vi in f[:3]:
            parent.setdefault(vi, vi)
        union(f[0], f[1])
        union(f[0], f[2])

    groups = {}
    order = []
    for fi, f in enumerate(faces):
        r = find(f[0])
        if r not in groups:
            groups[r] = []
            order.append(r)
        groups[r].append(fi)
    return [groups[r] for r in order]


def recalc_normals_outward(o):
    if not o.verts or not o.faces:
        return 0
    flipped = 0
    for shell in connected_shells(o):
        vis = set()
        for fi in shell:
            vis.update(o.faces[fi][:3])
        vis = [i for i in vis if i < len(o.verts)]
        if not vis:
            continue
        n = float(len(vis))
        cx = sum(o.verts[i][0] for i in vis) / n
        cy = sum(o.verts[i][1] for i in vis) / n
        cz = sum(o.verts[i][2] for i in vis) / n
        for fi in shell:
            f = o.faces[fi]
            if f[0] >= len(o.verts) or f[1] >= len(o.verts) or f[2] >= len(o.verts):
                continue
            a, b, c = o.verts[f[0]], o.verts[f[1]], o.verts[f[2]]
            ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
            vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
            nx = uy * vz - uz * vy
            ny = uz * vx - ux * vz
            nz = ux * vy - uy * vx
            fx = (a[0] + b[0] + c[0]) / 3.0 - cx
            fy = (a[1] + b[1] + c[1]) / 3.0 - cy
            fz = (a[2] + b[2] + c[2]) / 3.0 - cz
            if nx * fx + ny * fy + nz * fz >= 0.0:
                continue
            o.faces = list(o.faces)
            if len(f) >= 6:
                o.faces[fi] = (f[0], f[2], f[1], f[3], f[5], f[4])
            else:
                o.faces[fi] = (f[0], f[2], f[1])
            if o.face_uvs and fi < len(o.face_uvs):
                u = o.face_uvs[fi]
                o.face_uvs = list(o.face_uvs)
                o.face_uvs[fi] = (u[0], u[2], u[1])
            if o.lm_face_uvs and fi < len(o.lm_face_uvs):
                u = o.lm_face_uvs[fi]
                o.lm_face_uvs = list(o.lm_face_uvs)
                o.lm_face_uvs[fi] = (u[0], u[2], u[1])
            flipped += 1
    return flipped


def recalc_normals(doc, objs):
    total = 0
    hit = []
    for o in objs or ():
        if not isinstance(o, EdObject):
            continue
        n = recalc_normals_outward(o)
        if n:
            hit.append(o)
        total += n
    _touch(doc, hit)
    return total


def join_kind(o):
    import re as _re
    if o.is_domain:
        return ("domain", o.name)
    tags = tuple(sorted(set(t.lower() for t in _re.findall(r"&([A-Za-z]+)", o.name or ""))))
    return (tags, o.fc, bool(o.collide), bool(getattr(o, "helper", False)))


def join_kind_text(o):
    if o.is_domain:
        return "domain %s" % o.name
    k = join_kind(o)
    bits = [("&" + t) for t in k[0]] or ["no tags"]
    bits.append("FC %X" % k[1])
    if not k[2] or o.no_collision:
        bits.append("no collision")
    if k[3]:
        bits.append("helper")
    return ", ".join(bits)


def join_groups(objs):
    groups = {}
    order = []
    for o in objs:
        if not isinstance(o, EdObject) or not o.verts:
            continue
        k = join_kind(o)
        if k not in groups:
            groups[k] = []
            order.append(k)
        groups[k].append(o)
    return [groups[k] for k in order]


def join_objects(doc, objs, name=None):
    objs = [o for o in (objs or []) if isinstance(o, EdObject) and o.verts
            and o in doc.objects]
    if len(objs) < 2:
        return None, 0
    base = objs[0]
    had_lm = any(o.lm_uv_points or o.lm_face_uvs for o in objs)

    lm_pages = set()
    lm_ok = True
    for o in objs:
        if (o.lm_tex_id is None or not o.lm_uv_points
                or len(o.lm_face_uvs) != len(o.faces)):
            lm_ok = False
            break
        lm_pages.add((o.lm_tex_id, o.lm_tex_name, o.lm_render_id))
    if len(lm_pages) != 1:
        lm_ok = False

    verts, faces, uvp = [], [], []
    face_uvs, face_tex, face_t2 = [], [], []
    lm_pool, lm_fuvs = [], []
    for o in objs:
        vbase = len(verts)
        ubase = len(uvp)
        lbase = len(lm_pool)
        if lm_ok:
            lm_pool.extend(o.lm_uv_points)
            nlp = len(o.lm_uv_points)
            for t in o.lm_face_uvs:
                lm_fuvs.append(tuple((lbase + k) if (k is not None
                                                     and 0 <= k < nlp) else lbase
                                     for k in t))
        verts.extend(o.verts)
        pool = o.uv_points or [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
        uvp.extend(pool)
        npool = len(pool)
        gt = o.global_tex_id if o.global_tex_id is not None else o.tex_id
        for fi, f in enumerate(o.faces):
            if len(f) >= 6:
                u = [f[3], f[4], f[5]]
                u = [(ubase + t) if (t is not None and 0 <= t < npool) else ubase
                     for t in u]
                faces.append((f[0] + vbase, f[1] + vbase, f[2] + vbase,
                              u[0], u[1], u[2]))
            else:
                u = o.face_uvs[fi] if o.face_uvs and fi < len(o.face_uvs) else (0, 0, 0)
                faces.append((f[0] + vbase, f[1] + vbase, f[2] + vbase)
                             + tuple(ubase + (k if k is not None and 0 <= k < npool else 0) for k in u))
            if o.face_uvs and fi < len(o.face_uvs):
                t = o.face_uvs[fi]
                face_uvs.append(tuple((ubase + k) if (k is not None and 0 <= k < npool)
                                      else ubase for k in t))
            else:
                face_uvs.append((faces[-1][3], faces[-1][4], faces[-1][5]))
            ft = None
            if o.face_tex_ids and fi < len(o.face_tex_ids):
                ft = o.face_tex_ids[fi]
            face_tex.append(ft if ft is not None else gt)
            face_t2.append(o.face_tex2[fi]
                           if (o.face_tex2 and fi < len(o.face_tex2)) else None)

    t2_rank = {}
    for t2 in face_t2:
        if t2 not in t2_rank:
            t2_rank[t2] = len(t2_rank)
    order = sorted(range(len(faces)),
                   key=lambda i: (face_tex[i] if face_tex[i] is not None else -1,
                                  t2_rank[face_t2[i]]))
    if order != list(range(len(faces))):
        faces = [faces[i] for i in order]
        face_uvs = [face_uvs[i] for i in order]
        face_tex = [face_tex[i] for i in order]
        face_t2 = [face_t2[i] for i in order]
        if lm_fuvs:
            lm_fuvs = [lm_fuvs[i] for i in order]
    if not any(face_t2):
        face_t2 = []

    counts = {}
    for t in face_tex:
        counts[t] = counts.get(t, 0) + 1
    prim = max(counts, key=lambda k: (counts[k], -(k if k is not None else -1))) \
        if counts else base.tex_id
    if prim is None:
        prim = base.tex_id

    extra = []
    for o in objs:
        for t in (o.extra_tex_ids or []):
            if t not in extra:
                extra.append(t)

    surviving = [o.name for o in doc.objects if o not in objs]
    merged = EdObject(
        unique_name(name or base.name, surviving),
        verts, faces, uvp,
        tex_id=prim, fc=base.fc, script=base.script,
        collide=base.collide, node_id=base.node_id,
        extra_tex_ids=extra,
        face_uvs=face_uvs, face_tex_ids=face_tex, face_tex2=face_t2,
        global_tex_id=prim)
    if lm_ok and lm_fuvs:
        tid, tname, rid = next(iter(lm_pages))
        merged.lm_tex_id = tid
        merged.lm_tex_name = tname
        merged.lm_render_id = rid
        merged.lm_uv_points = lm_pool
        merged.lm_face_uvs = lm_fuvs
    merged.origin = base.origin
    merged.edited = True

    for o in objs:
        if o in doc.objects:
            doc.objects.remove(o)
    doc.objects.append(merged)
    _touch(doc, [merged])
    join_objects.lightmap_merged = bool(lm_ok and lm_fuvs)
    return merged, (0 if lm_ok else (len(objs) if had_lm else 0))


def separate_object(doc, o, mode="shell"):
    if not isinstance(o, EdObject) or not o.faces:
        return []
    shells = connected_shells(o)
    if len(shells) < 2:
        return []

    taken = set(doc.object_names())
    made = []
    for si, shell in enumerate(shells):
        vmap = {}
        verts = []
        umap = {}
        uvp = []
        pool = o.uv_points or [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]

        def _v(i):
            if i not in vmap:
                vmap[i] = len(verts)
                verts.append(o.verts[i])
            return vmap[i]

        def _u(i):
            if i is None or not (0 <= i < len(pool)):
                i = 0
            if i not in umap:
                umap[i] = len(uvp)
                uvp.append(pool[i] if i < len(pool) else (0.0, 0.0))
            return umap[i]

        faces, fuvs, ftex, lmuvs, ft2 = [], [], [], [], []
        for fi in shell:
            f = o.faces[fi]
            if max(f[:3]) >= len(o.verts):
                continue
            a, b, c = _v(f[0]), _v(f[1]), _v(f[2])
            if len(f) >= 6:
                faces.append((a, b, c, _u(f[3]), _u(f[4]), _u(f[5])))
            else:
                faces.append((a, b, c, _u(0), _u(0), _u(0)))
            if o.face_uvs and fi < len(o.face_uvs):
                t = o.face_uvs[fi]
                fuvs.append((_u(t[0]), _u(t[1]), _u(t[2])))
            else:
                fuvs.append((faces[-1][3], faces[-1][4], faces[-1][5]))
            ftex.append(o.face_tex_ids[fi]
                        if (o.face_tex_ids and fi < len(o.face_tex_ids)) else None)
            ft2.append(o.face_tex2[fi]
                       if (o.face_tex2 and fi < len(o.face_tex2)) else None)
            if o.lm_face_uvs and fi < len(o.lm_face_uvs):
                lmuvs.append(o.lm_face_uvs[fi])
        if not faces:
            continue

        nm = unique_name("%s_part%d" % (o.name, si + 1), taken)
        taken.add(nm)
        n = EdObject(nm, verts, faces, uvp,
                     tex_id=o.tex_id, fc=o.fc, script=o.script,
                     collide=o.collide, node_id=o.node_id,
                     extra_tex_ids=list(o.extra_tex_ids or []),
                     face_uvs=fuvs, face_tex_ids=ftex,
                     face_tex2=(ft2 if any(ft2) else []),
                     global_tex_id=o.global_tex_id,
                     lm_tex_id=o.lm_tex_id,
                     lm_face_uvs=lmuvs if len(lmuvs) == len(faces) else [],
                     lm_uv_points=list(o.lm_uv_points or []),
                     lm_tex_name=o.lm_tex_name,
                     lm_render_id=o.lm_render_id)
        n.edited = True
        doc.objects.append(n)
        made.append(n)

    if made and o in doc.objects:
        doc.objects.remove(o)
    _touch(doc, made)
    return made


def face_shell_of(o, fi):
    faces = o.faces or []
    if not (0 <= fi < len(faces)):
        return set()
    by_vert = {}
    for i, f in enumerate(faces):
        for vi in f[:3]:
            by_vert.setdefault(vi, []).append(i)
    seen = {fi}
    stack = [fi]
    while stack:
        cur = stack.pop()
        for vi in faces[cur][:3]:
            for nb in by_vert.get(vi, ()):
                if nb not in seen:
                    seen.add(nb)
                    stack.append(nb)
    return seen


def split_faces(doc, o, face_ids, name=None):
    if not isinstance(o, EdObject):
        return None
    faces = o.faces or []
    want = set(i for i in face_ids if 0 <= i < len(faces))
    if not want or len(want) == len(faces):
        return None
    pool = o.uv_points or [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]

    def build(ids):
        vmap, verts, umap, uvp = {}, [], {}, []

        def _v(i):
            if i not in vmap:
                vmap[i] = len(verts)
                verts.append(o.verts[i])
            return vmap[i]

        def _u(i):
            if i is None or not (0 <= i < len(pool)):
                i = 0
            if i not in umap:
                umap[i] = len(uvp)
                uvp.append(pool[i] if i < len(pool) else (0.0, 0.0))
            return umap[i]

        nf, fuv, ftex, lmuv, ft2 = [], [], [], [], []
        for fi in ids:
            f = faces[fi]
            if max(f[:3]) >= len(o.verts):
                continue
            a, b, c = _v(f[0]), _v(f[1]), _v(f[2])
            if len(f) >= 6:
                nf.append((a, b, c, _u(f[3]), _u(f[4]), _u(f[5])))
            else:
                nf.append((a, b, c, _u(0), _u(0), _u(0)))
            if o.face_uvs and fi < len(o.face_uvs):
                t = o.face_uvs[fi]
                fuv.append((_u(t[0]), _u(t[1]), _u(t[2])))
            else:
                fuv.append((nf[-1][3], nf[-1][4], nf[-1][5]))
            ftex.append(o.face_tex_ids[fi]
                        if (o.face_tex_ids and fi < len(o.face_tex_ids))
                        else None)
            ft2.append(o.face_tex2[fi]
                       if (o.face_tex2 and fi < len(o.face_tex2)) else None)
            if o.lm_face_uvs and fi < len(o.lm_face_uvs):
                lmuv.append(o.lm_face_uvs[fi])
        return verts, nf, uvp, fuv, ftex, lmuv, ft2

    keep_ids = [i for i in range(len(faces)) if i not in want]
    take_ids = [i for i in range(len(faces)) if i in want]
    kv, kf, kuv, kfuv, kftex, klm, kft2 = build(keep_ids)
    tv, tf, tuv, tfuv, tftex, tlm, tft2 = build(take_ids)
    if not kf or not tf:
        return None

    taken = set(doc.object_names())
    nm = unique_name(name or ("%s_face" % o.name), taken)
    n = EdObject(nm, tv, tf, tuv,
                 tex_id=o.tex_id, fc=o.fc, script=o.script,
                 collide=o.collide, node_id=0,
                 extra_tex_ids=list(o.extra_tex_ids or []),
                 face_uvs=tfuv, face_tex_ids=tftex,
                 face_tex2=(tft2 if any(tft2) else []),
                 global_tex_id=o.global_tex_id,
                 lm_tex_id=o.lm_tex_id,
                 lm_face_uvs=tlm if len(tlm) == len(tf) else [],
                 lm_uv_points=list(o.lm_uv_points or []),
                 lm_tex_name=o.lm_tex_name,
                 lm_render_id=o.lm_render_id)
    n.edited = True
    n.helper = getattr(o, "helper", False)

    o.verts, o.faces, o.uv_points = kv, kf, kuv
    o.face_uvs, o.face_tex_ids = kfuv, kftex
    o.face_tex2 = kft2 if any(kft2) else []
    o.lm_face_uvs = klm if len(klm) == len(kf) else []
    o.edited = True

    idx = doc.objects.index(o) + 1 if o in doc.objects else len(doc.objects)
    doc.objects.insert(idx, n)
    _touch(doc, [o, n])
    return n


MAX_MATERIAL_PASSES = 4
MAX_TEXTURE_RUNS = 7
MAX_RUN_FACES = 0xFFFF


def _name_tags(name):
    import re as _re
    return "".join(_re.findall(r"&[A-Za-z_0-9]+", name or ""))


def _piece_key(o):
    lm_ok = bool(o.lm_tex_id is not None and o.lm_uv_points
                 and len(o.lm_face_uvs) == len(o.faces))
    return (_name_tags(o.name).lower(), o.fc, o.script or "", bool(o.collide),
            bool(getattr(o, "helper", False)),
            (o.lm_tex_id, o.lm_tex_name, o.lm_render_id) if lm_ok else None)


def _face_mtl(o, fi):
    gt = o.global_tex_id if o.global_tex_id is not None else o.tex_id
    t = (o.face_tex_ids[fi] if (o.face_tex_ids and fi < len(o.face_tex_ids)
                                and o.face_tex_ids[fi] is not None) else gt)
    t2 = o.face_tex2[fi] if (o.face_tex2 and fi < len(o.face_tex2)) else None
    return (t, t2)


def piece_islands(doc, objs=None, weld=0.02):
    pool = [o for o in (objs if objs is not None else doc.objects)
            if isinstance(o, EdObject) and not o.is_domain and o.faces and o.verts]
    parent = {}

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    q = float(weld) if weld and weld > 0 else 0.02
    first = {}
    for o in pool:
        k0 = _piece_key(o)
        nv = len(o.verts)
        for fi, f in enumerate(o.faces):
            n = (id(o), fi)
            parent[n] = n
            for vi in f[:3]:
                if vi >= nv:
                    continue
                v = o.verts[vi]
                k = (k0, int(round(v[0] / q)), int(round(v[1] / q)), int(round(v[2] / q)))
                m = first.get(k)
                if m is None:
                    first[k] = n
                else:
                    ra, rb = find(m), find(n)
                    if ra != rb:
                        parent[rb] = ra
    by_id = {id(o): o for o in pool}
    isl = {}
    for n in parent:
        isl.setdefault(find(n), []).append(n)
    out = []
    for fs in isl.values():
        g = {}
        for oid, fi in fs:
            g.setdefault(oid, []).append(fi)
        out.append([(by_id[oid], sorted(fis)) for oid, fis in g.items()])
    return out


def _compact_object_pools(o):
    used = sorted({k for f in o.faces if len(f) >= 6 for k in f[3:6]}
                  | {k for t in (o.face_uvs or []) for k in t if k is not None})
    if o.uv_points and used and len(used) < len(o.uv_points):
        m = {k: i for i, k in enumerate(used) if 0 <= k < len(o.uv_points)}
        o.uv_points = [o.uv_points[k] for k in used if k in m]
        o.faces = [tuple(f[:3]) + tuple(m.get(k, 0) for k in f[3:6]) if len(f) >= 6 else f
                   for f in o.faces]
        o.face_uvs = [tuple(m.get(k, 0) for k in t) for t in (o.face_uvs or [])]
    if o.lm_uv_points and o.lm_face_uvs:
        used = sorted({k for t in o.lm_face_uvs for k in t if k is not None})
        if used and len(used) < len(o.lm_uv_points):
            m = {k: i for i, k in enumerate(used) if 0 <= k < len(o.lm_uv_points)}
            o.lm_uv_points = [o.lm_uv_points[k] for k in used if k in m]
            o.lm_face_uvs = [tuple(m.get(k, 0) for k in t) for t in o.lm_face_uvs]


def regroup_pieces(doc, seeds, weld=0.02, name="Building"):
    seeds = [o for o in (seeds or []) if isinstance(o, EdObject) and not o.is_domain]
    if not seeds:
        return [], "Select one or more mesh objects first."
    seed_ids = {id(o) for o in seeds}
    chosen = [isl for isl in piece_islands(doc, weld=weld)
              if any(id(o) in seed_ids for o, _f in isl)]
    if not chosen:
        return [], "Nothing to regroup."
    if all(len(isl) == 1 and len(isl[0][1]) == len(isl[0][0].faces) for isl in chosen):
        return [], ("Each selected object is already exactly one connected piece; "
                    "nothing to regroup.")

    groups = []
    for isl in chosen:
        mats = []
        for o, fis in isl:
            for fi in fis:
                m = _face_mtl(o, fi)
                if m not in mats:
                    mats.append(m)
        if len(mats) <= MAX_TEXTURE_RUNS:
            groups.append(isl)
            continue
        chunks = [set(mats[i:i + MAX_TEXTURE_RUNS])
                  for i in range(0, len(mats), MAX_TEXTURE_RUNS)]
        for ch in chunks:
            sub = []
            for o, fis in isl:
                ids = [fi for fi in fis if _face_mtl(o, fi) in ch]
                if ids:
                    sub.append((o, ids))
            if sub:
                groups.append(sub)

    remaining = {}
    plan = {}
    for gi, g in enumerate(groups):
        for o, fis in g:
            remaining.setdefault(id(o), (o, list(range(len(o.faces)))))
            plan.setdefault(id(o), []).append((gi, set(fis)))

    parts = [[] for _ in groups]
    for oid, items in plan.items():
        o, rem = remaining[oid]
        for gi, want in items:
            if len(want) == len(rem) and set(rem) == want:
                parts[gi].append(o)
                rem = []
                break
            idx = [i for i, orig in enumerate(rem) if orig in want]
            piece = split_faces(doc, o, idx)
            if piece is None:
                continue
            parts[gi].append(piece)
            rem = [orig for orig in rem if orig not in want]
        remaining[oid] = (o, rem)

    taken = set(doc.object_names())
    made = []
    for gi, ps in enumerate(parts):
        ps = [p for p in ps if p is not None and p.faces]
        if not ps:
            continue
        tags = _name_tags(ps[0].name)
        nm = unique_name("%s_%d%s" % (name, len(made) + 1, tags), taken)
        taken.add(nm)
        if len(ps) == 1:
            m = ps[0]
            m.name = nm
            m.edited = True
        else:
            m, _lm = join_objects(doc, ps, name=nm)
            if m is None:
                continue
        _compact_object_pools(m)
        m.origin = None
        made.append(m)
    _touch(doc, made)
    return made, ""

SHIPPED_MAX_RUNS = 5
SHIPPED_MAX_VERTS = 714
SHIPPED_MAX_FACES = 500


def engine_limits(o, lightmapped_level=False):
    out = []
    if o.is_domain or not o.faces:
        return out
    runs = _face_runs_mtl(o)
    has_lm = o.lm_tex_id is not None and o.lm_face_uvs

    for (b, n, _t, extra) in runs:
        npass = 1 + len(extra or ()) + (1 if has_lm else 0)
        if npass > MAX_MATERIAL_PASSES:
            out.append(("error",
                        "%d material passes on one run - the engine's split "
                        "record holds 4, and a fifth overwrites the pass "
                        "count and the next run's face range" % npass))
            break
    if len(runs) > MAX_TEXTURE_RUNS:
        out.append(("error",
                    "%d texture runs - RenderDynObj draws runs 0..6 and "
                    "returns on the rest, so %d of them never appear"
                    % (len(runs), len(runs) - MAX_TEXTURE_RUNS)))
    for (b, n, _t, _e) in runs:
        if b > MAX_RUN_FACES or n > MAX_RUN_FACES:
            out.append(("error",
                        "a run starts at face %d and covers %d - both are "
                        "read as 16-bit, so anything past 65535 wraps"
                        % (b, n)))
            break
    if lightmapped_level and not has_lm and "&ln" not in (o.name or "").lower():
        out.append(("error",
                    "no lightmap pass in a level that has lightmap pages - "
                    "all 22,369 shipped meshes with faces have one, and the "
                    "only nine without are zero-face spline helpers. Re-bake, "
                    "or name it with &ln to opt out on purpose"))
    if len(runs) > SHIPPED_MAX_RUNS:
        out.append(("note", "%d texture runs; no shipped mesh has more than %d"
                    % (len(runs), SHIPPED_MAX_RUNS)))
    if len(o.verts) > SHIPPED_MAX_VERTS:
        out.append(("note", "%d vertices; the biggest shipped mesh has %d"
                    % (len(o.verts), SHIPPED_MAX_VERTS)))
    if len(o.faces) > SHIPPED_MAX_FACES:
        out.append(("note", "%d triangles; the biggest shipped mesh has %d"
                    % (len(o.faces), SHIPPED_MAX_FACES)))
    return out


def engine_limits_report(doc):
    lit = bool(getattr(doc, "lightmap_names", None))
    out = []
    for o in (doc.objects or []):
        for sev, msg in engine_limits(o, lit):
            out.append((o, sev, msg))
    return out


def reorder_faces(o, order):
    o.faces = [o.faces[i] for i in order]
    for attr in ("face_uvs", "face_tex_ids", "face_tex2", "lm_face_uvs"):
        cur = getattr(o, attr, None)
        if cur and len(cur) >= len(order):
            setattr(o, attr, [cur[i] for i in order])
    o.edited = True


def tidy_face_runs(o):
    n = len(o.faces or ())
    if n < 2:
        return 1, 1
    before = len(_face_runs_mtl(o))
    ft = o.face_tex_ids or []
    f2 = o.face_tex2 or []
    base = o.global_tex_id if o.global_tex_id is not None else o.tex_id
    rank = {}

    def key(i):
        t = ft[i] if (i < len(ft) and ft[i] is not None and ft[i] >= 0) else base
        e = f2[i] if i < len(f2) else None
        if e not in rank:
            rank[e] = len(rank)
        return (t if t is not None else -1, rank[e])

    order = sorted(range(n), key=key)
    if order != list(range(n)):
        reorder_faces(o, order)
    tidy_face_runs.last_order = order
    return before, len(_face_runs_mtl(o))


def set_face_texture(doc, o, face_ids, tex_id, tidy=True):
    faces = o.faces or []
    ft = list(o.face_tex_ids or [])
    if len(ft) < len(faces):
        base = o.global_tex_id if o.global_tex_id is not None else o.tex_id
        ft += [base] * (len(faces) - len(ft))
    for fi in face_ids:
        if 0 <= fi < len(ft):
            ft[fi] = tex_id
    o.face_tex_ids = ft
    o.global_tex_id = None
    o.edited = True
    moved = set(face_ids)
    if tidy:
        tidy_face_runs(o)
        order = getattr(tidy_face_runs, "last_order", None)
        if order:
            where = {old: new for new, old in enumerate(order)}
            moved = set(where.get(i, i) for i in face_ids)
    set_face_texture.moved_to = moved
    _touch(doc, [o])
    return len(face_ids)


def delete_faces(doc, o, face_ids):
    faces = o.faces or []
    drop = set(i for i in face_ids if 0 <= i < len(faces))
    if not drop or len(drop) >= len(faces):
        return 0
    keep = [i for i in range(len(faces)) if i not in drop]
    o.faces = [faces[i] for i in keep]
    if o.face_uvs and len(o.face_uvs) >= len(faces):
        o.face_uvs = [o.face_uvs[i] for i in keep]
    if o.face_tex_ids and len(o.face_tex_ids) >= len(faces):
        o.face_tex_ids = [o.face_tex_ids[i] for i in keep]
    if o.face_tex2 and len(o.face_tex2) >= len(faces):
        o.face_tex2 = [o.face_tex2[i] for i in keep]
    if o.lm_face_uvs and len(o.lm_face_uvs) >= len(faces):
        o.lm_face_uvs = [o.lm_face_uvs[i] for i in keep]
    o.edited = True
    _touch(doc, [o])
    return len(drop)


def select_by_pattern(doc, pattern, kinds=("object", "snia", "light"),
                      case_sensitive=False):
    pat = (pattern or "").strip()
    if not pat:
        return []
    globby = any(ch in pat for ch in "*?[")
    if not case_sensitive:
        pat = pat.lower()

    def _hit(nm):
        nm = nm or ""
        if not case_sensitive:
            nm = nm.lower()
        return fnmatch.fnmatchcase(nm, pat) if globby else (pat in nm)

    out = []
    if "object" in kinds:
        out += [o for o in doc.objects if _hit(o.name)]
        out += [n for n in doc.nodes if _hit(n.name)]
    if "snia" in kinds:
        out += [s for s in doc.snias if _hit(s.name)]
    if "light" in kinds:
        out += [l for l in doc.lights if _hit(l.name)]
    return out


def object_texture_names(doc, o):
    ids = set()
    if o.global_tex_id is not None and o.global_tex_id >= 0:
        ids.add(o.global_tex_id)
    if o.tex_id is not None and o.tex_id >= 0:
        ids.add(o.tex_id)
    for t in (o.extra_tex_ids or []):
        if t is not None and t >= 0:
            ids.add(t)
    for t in (o.face_tex_ids or []):
        if t is not None and t >= 0:
            ids.add(t)
    return {doc.tex_name(i) for i in ids}


def select_by_texture(doc, tex_name):
    want = (tex_name or "").strip().lower()
    if not want:
        return []
    return [o for o in doc.objects
            if any(n.lower() == want for n in object_texture_names(doc, o))]


def replace_texture(doc, old_name, new_name, objs=None):
    old = (old_name or "").strip().lower()
    if not old or not (new_name or "").strip():
        return 0, 0
    old_ids = {i for i, t in enumerate(doc.textures)
               if (t or "").strip().lower() == old}
    if not old_ids:
        return 0, 0
    new_id = doc.tex_id(new_name.strip())
    scope = [o for o in (objs if objs is not None else doc.objects)
             if isinstance(o, EdObject)]

    n_obj = n_face = 0
    for o in scope:
        changed = False
        if o.tex_id in old_ids:
            o.tex_id = new_id
            changed = True
        if o.global_tex_id in old_ids:
            o.global_tex_id = new_id
            changed = True
        if o.extra_tex_ids:
            ex = [new_id if t in old_ids else t for t in o.extra_tex_ids]
            if ex != o.extra_tex_ids:
                o.extra_tex_ids = ex
                changed = True
        if o.face_tex_ids:
            hits = [i for i, t in enumerate(o.face_tex_ids) if t in old_ids]
            if hits:
                o.face_tex_ids = list(o.face_tex_ids)
                for i in hits:
                    o.face_tex_ids[i] = new_id
                n_face += len(hits)
                changed = True
        if changed:
            o.edited = True
            o.raw_bytes = None
            n_obj += 1
    if n_obj:
        doc.dirty = True
    return n_obj, n_face


_REF_KEYS = ("objname", "anchor", "target", "objname_")


def script_references(text):
    out = []
    for i, raw in enumerate((text or "").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("[") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        k = key.strip().lower()
        if not (k in _REF_KEYS or k.startswith("objname")):
            continue
        v = val.strip().strip('"').strip()
        if v:
            out.append((key.strip(), v, i))
    return out


def find_orphan_references(doc):
    have = {n.lower() for n in doc.all_names() if n}
    for am in getattr(doc, "actor_meshes", []) or []:
        for n in (getattr(am, "actor", ""), getattr(am, "node", "")):
            if n:
                have.add(n.lower())
    have |= {"msg", "music", "player", "camera"}

    out = []
    for coll, label in ((doc.objects, "object"), (doc.nodes, "group"), (doc.snias, "SNIA")):
        for e in coll:
            for key, val, ln in script_references(getattr(e, "script", "")):
                if val.lower() not in have:
                    out.append((e.name, key, val, ln))
    return out


def completion_gates(doc):
    out = []
    for e in list(getattr(doc, "objects", None) or []) + list(doc.nodes) +\
            list(getattr(doc, "snias", None) or []):
        txt = getattr(e, "script", "") or ""
        if "ON_COMPLETE" not in txt.upper():
            continue
        secs = _script_sections(txt)
        name = getattr(e, "name", "") or "?"
        picks = _sec_int(secs, "item", "nmbpicks")
        if picks and picks > 1:
            out.append((name,
                        "[ITEM] nmbPicks = %d - it must be picked up %d times "
                        "before its ON_COMPLETE fires (the item relocates "
                        "after each pickup)" % (picks, picks)))
        locks = _sec_int(secs, "iactive", "nmblocks")
        if locks and locks > 0:
            out.append((name,
                        "[IACTIVE] nmbLocks = %d - it needs %d UNLOCK(s) "
                        "before its ON_COMPLETE fires" % (locks, locks)))
    return out


def _sec_int(secs, section, key):
    keys = secs.get(section)
    if not keys:
        return None
    got = keys.get(key)
    raw = got[1] if got else None
    if raw is None:
        return None
    txt = str(raw).strip().strip('"')
    buf = ""
    for ch in txt:
        if ch.isdigit() or ch in "+-":
            buf += ch
        else:
            break
    try:
        return int(buf)
    except ValueError:
        return None


NO_GROUND = ("This level has no solid object, so the game crashes while loading it.\n\n"
             "It needs at least one normal object that stops the player, such as a floor. "
             "Domains, actors and objects with &nc do not count.")


def has_ground(doc):
    return any(o.collide and o.verts and o.faces and not o.is_domain and not o.no_collision for o in doc.objects)


def blob_has_ground(blob):
    return _find_toplevel(blob, b"\x1F\x02")[0] is not None


def validate_level(doc, source_bytes=None):
    lines = []
    n_warn = 0

    if not has_ground(doc):
        lines.append("-- WILL NOT LOAD --")
        lines.append("  !! " + NO_GROUND.replace("\n\n", " "))
        n_warn += 1

    lines.append("-- scripts --")
    checked = 0
    for coll, label in ((doc.objects, "object"), (doc.nodes, "group"), (doc.snias, "SNIA")):
        for e in coll:
            txt = getattr(e, "script", "") or ""
            if not txt.strip():
                continue
            checked += 1
            for w in validate_script(txt):
                lines.append("  %s '%s': %s" % (label, e.name, w))
                n_warn += 1
    if doc.music:
        for w in validate_script(doc.music):
            lines.append("  [scene music sheet]: %s" % w)
            n_warn += 1
    lines.append("  %d script(s) checked." % checked)

    lines.append("-- what has to happen first --")
    gates = completion_gates(doc)
    for who, why in gates:
        lines.append("  '%s': %s" % (who, why))
    if not gates:
        lines.append("  no ON_COMPLETE in this level waits on a count.")

    lines.append("-- references --")
    orphans = find_orphan_references(doc)
    for owner, key, val, ln in orphans:
        lines.append("  '%s' line %d: %s=\"%s\" - no such object/SNIA in this level"
                     % (owner, ln, key, val))
    n_warn += len(orphans)
    if not orphans:
        lines.append("  all objName/anchor targets resolve.")

    lines.append("-- names --")
    seen = {}
    for coll, label in ((doc.objects, "object"), (doc.nodes, "group"), (doc.snias, "SNIA"),
                        (doc.lights, "light")):
        for e in coll:
            seen.setdefault((e.name or "").lower(), []).append((label, e.name))
    for key, who in sorted(seen.items()):
        if len(who) > 1:
            lines.append("  duplicate name %r used by %s"
                         % (who[0][1], ", ".join(w[0] for w in who)))
            n_warn += 1
    if not any(len(w) > 1 for w in seen.values()):
        lines.append("  no duplicate names.")

    lines.append("-- geometry --")
    empty = [o.name for o in doc.objects if not o.verts or not o.faces]
    if empty:
        lines.append("  %d object(s) with no geometry: %s"
                     % (len(empty), ", ".join(empty[:6])))
        n_warn += len(empty)
    bad = []
    for o in doc.objects:
        nv = len(o.verts)
        if any(max(f[:3]) >= nv for f in o.faces):
            bad.append(o.name)
    if bad:
        lines.append("  %d object(s) with out-of-range face indices: %s"
                     % (len(bad), ", ".join(bad[:6])))
        n_warn += len(bad)
    for o in doc.objects:
        if o.is_domain and len(o.verts) != 4:
            lines.append("  domain '%s' has %d verts (expected a flat 4-vertex "
                         "footprint)" % (o.name, len(o.verts)))
            n_warn += 1
    if not empty and not bad:
        lines.append("  %d object(s), %d triangle(s) - indices in range."
                     % (len(doc.objects), sum(len(o.faces) for o in doc.objects)))

    lines.append("-- engine limits --")
    _lim = check_engine_limits(doc)
    for _sev, _msg in _lim:
        lines.append("  %s %s" % ("!!" if _sev == "over" else "! ", _msg))
        if _sev == "over":
            n_warn += 1
    if not _lim:
        lines.append("  instances %d/%d, textures %d/%d - all within the engine's limits."
                     % (len(doc.snias), ENGINE_LIMITS["instances"],
                        len([t for t in doc.textures if t]), ENGINE_LIMITS["textures"]))

    lines.append("-- textures --")
    used = set()
    for o in doc.objects:
        used |= object_texture_names(doc, o)
    unused = [t for t in doc.textures if t and t not in used]
    if unused:
        lines.append("  %d texture slot(s) referenced by nothing: %s"
                     % (len(unused), ", ".join(unused[:8])))
    lines.append("  %d slot(s), %d in use." % (len(doc.textures), len(used)))

    lines.append("-- actors --")
    lines += _validate_actor_lines(doc, source_bytes)
    _cl = validate_classes(doc, source_bytes)
    if _cl:
        lines += _cl
        n_warn += len(_cl)

    lines.append("-- scene node ids --")
    _nid = check_node_ids(source_bytes) if source_bytes else []
    if _nid:
        for _p in _nid:
            lines.append("  ! " + _p)
        lines.append("  Saving the level renumbers them densely and repairs "
                     "this.")
        n_warn += len(_nid)
    else:
        lines.append("  dense and unique - the engine's id table fills "
                     "completely")

    lines.append("-- triggers --")
    try:
        import wr_trigger as _TG
        _cmds = _TG.check_commands(doc)
        if _cmds:
            lines.append("  %d command(s) the target will never see. The "
                         "engine compares the command NAME against a short "
                         "list per class and drops anything else without a "
                         "word:" % len(_cmds))
            for _own, _sec, _t, _c, _why in _cmds[:10]:
                lines.append("      %s [%s] cmd=%s" % (_own, _sec, _c))
                for _l in _TG._wrap(_why, 66):
                    lines.append("          " + _l)
            n_warn += len(_cmds)
        else:
            lines.append("  every command lands on something that handles it")

        _un = _TG.unclaimed_volumes(doc)
        if _un:
            _live = [(o, w) for o, w in _un if "starts working" in w]
            lines.append("  %d trigger-shaped volume(s) no system claims. A "
                         "domain is not a type: each system claims volumes "
                         "whose NAME contains its own substring, and all "
                         "eleven of those substrings start with &dom_."
                         % len(_un))
            for _o, _w in (_live + [x for x in _un if x not in _live])[:8]:
                lines.append("      %-28s %s" % (_o.name, _w))
            if _live:
                n_warn += len(_live)
    except Exception as _e:
        lines.append("  (trigger check unavailable: %s)" % _e)

    lines.append("-- what the engine's structures can hold --")
    _lim = engine_limits_report(doc)
    if not _lim:
        lines.append("    every mesh fits, and stays inside what the shipped "
                     "levels do.")
    else:
        _err = [x for x in _lim if x[1] == "error"]
        _note = [x for x in _lim if x[1] == "note"]
        for _o, _s, _m in _err[:12]:
            lines.append("    %s: %s" % (_o.name, _m))
        if len(_err) > 12:
            lines.append("    … and %d more" % (len(_err) - 12))
        for _o, _s, _m in _note[:8]:
            lines.append("    (note) %s: %s" % (_o.name, _m))
        if len(_note) > 8:
            lines.append("    … and %d more note(s)" % (len(_note) - 8))

    lines.append("-- object flag words (fc) --")
    _fc_bad = [(o.name, o.fc) for o in (doc.objects or [])
               if int(o.fc) < 0 or int(o.fc) > 0xFF]
    if _fc_bad:
        lines.append(
            "  %d object(s) carry an fc that cannot be a flag word. fc is a "
            "small bitfield (0 is a plain mesh, 0x39 a domain; the shipped "
            "levels only ever use 0, 1, 4, 5, 8, 9, 13, 56 and 57). A large "
            "value means the field was READ from the wrong place by an older "
            "build and then written back. Setting it to 0 in the inspector "
            "and saving repairs it." % len(_fc_bad))
        for _n, _v in _fc_bad[:8]:
            _txt = ""
            try:
                _b = struct.pack("<I", int(_v) & 0xFFFFFFFF)
                if all(32 <= c < 127 for c in _b):
                    _txt = "  - which is the ASCII %r" % _b.decode("ascii")
            except Exception:
                pass
            lines.append("      %-28s 0x%08X%s"
                         % (_n, int(_v) & 0xFFFFFFFF, _txt))
        n_warn += len(_fc_bad)
    else:
        lines.append("  all plausible")

    lines.append("-- spawn points --")
    _sp = [s for s in (doc.snias or [])
           if (s.name or "").lower().startswith("start_pos")]
    _scr = [s.name for s in _sp if (s.script or "").strip()]
    if not _sp:
        lines.append("  NO start_pos - the level has nowhere to put the "
                     "player. gsPLAYER reads its position and direction off "
                     "that instance (animINST::GetPos / GetDir), so without "
                     "one the level cannot be entered.")
        n_warn += 1
    elif len(_sp) == 1:
        lines.append("  1 spawn point (%s) - single-player." % _sp[0].name)
    else:
        lines.append("  %d spawn points - deathmatch / treasure hunt. Only the "
                     "'start_pos' PREFIX matters; the shipped levels number "
                     "them every way there is (start_pos01, start_pos1, "
                     "start_pos_1)." % len(_sp))
    if _scr:
        lines.append("  %d spawn point(s) carry a script: %s. No spawn in any "
                     "shipped level has one - they are pure position and "
                     "facing." % (len(_scr), ", ".join(_scr[:5])))
        n_warn += len(_scr)

    lines.append("-- LPTA template scripts --")
    _ts = dict(tpl_sheets(doc))
    _ts.update(getattr(doc, "tpl_script_edits", None) or {})
    _scripted = sorted(n for n, t in _ts.items() if (t or "").strip())
    if _ts:
        lines.append("  %d of %d template(s) carry a behaviour script."
                     % (len(_scripted), len(_ts)))
    for _tn in _scripted:
        for _w in validate_script(_ts[_tn]):
            lines.append("  %s: %s" % (_tn, _w))
            n_warn += 1
    _shadow = instances_shadowing_template(doc)
    if _shadow:
        lines.append(
            "  %d instance(s) carry their own script AND name a template that "
            "has one. The engine substitutes WHOLE SHEETS - animINST::GetBool "
            "reads the template's only when the instance has none at all - so "
            "the template script is entirely ignored for these:"
            % len(_shadow))
        for _i, _t in _shadow[:6]:
            lines.append("      %s (template %s)" % (_i, _t))
        n_warn += len(_shadow)
        lines.append("      No shipped instance of a scripted template does "
                     "this. Move the keys into one sheet or the other.")

    lines.append("-- LPTA templates (the engine's own reader) --")
    _tc = _validate_templates(doc, source_bytes)
    lines += _tc or ["  every template passes sioReadTemplate."]
    n_warn += len([l for l in _tc if "REJECTS" in l or "untouchable" in l])

    lines.append("-- object-name render flags --")
    _nf = validate_nameflags(doc)
    lines += _nf or ["  none"]
    n_warn += sum(1 for l in _nf if "not a render flag" in l)

    lines.append("-- file structure --")
    rep = getattr(doc, "_repaired_objects", []) or []
    if rep:
        lines.append("  %d object(s) were loaded with BROKEN chunk offsets and "
                     "will be regenerated on save: %s"
                     % (len(rep), ", ".join(rep[:6])))
        n_warn += len(rep)
    src = source_bytes
    if src is None and getattr(doc, "source_path", None):
        try:
            with open(doc.source_path, "rb") as fh:
                src = fh.read()
        except Exception:
            src = None
    if src:
        sp = verify_structure(src)
        if sp:
            lines.append("  the file on disk has %d bad chunk offset(s) - the "
                         "engine follows these and will crash:" % len(sp))
            for p in sp[:6]:
                lines.append("      " + p)
            n_warn += len(sp)
        else:
            lines.append("  the file on disk: all chunk offsets tile correctly.")
    else:
        lines.append("  not saved yet - nothing on disk to check.")

    lines.append("-- collision --")
    lines += _validate_collision_lines(doc, source_bytes)

    lines.append("")
    lines.append("%d warning(s)." % n_warn if n_warn else "No warnings.")
    return lines


def _validate_actor_lines(doc, source_bytes=None):
    out = []
    ntex = len(doc.textures)
    try:
        import wr_actorlib as _AL
    except Exception:
        out.append("  (wr_actorlib unavailable - actors not checked)")
        return out

    n_pending = 0
    for pa in getattr(doc, "pending_actors", []) or []:
        n_pending += 1
        for p in _AL.verify_block_textures(pa.get("block", b""), ntex,
                                           label=pa.get("name", "?")):
            out.append("  " + p)

    src = source_bytes
    if src is None and getattr(doc, "source_path", None):
        try:
            with open(doc.source_path, "rb") as fh:
                src = fh.read()
        except Exception:
            src = None
    n_src = 0
    if src:
        try:
            import wrtpl as _WT
            for a in (_WT.extract_tpl_actors(src) or []):
                n_src += 1
                blk = src[a["e4_offset"]:a["end_offset"]]
                for p in _AL.verify_block_textures(blk, ntex,
                                                   label=a.get("name", "?")):
                    out.append("  " + p)
        except Exception as ex:
            out.append("  (actor scan failed: %r)" % (ex,))

    for rep in getattr(doc, "_actor_tex_reports", []) or []:
        if rep.get("merged"):
            out.append("  imported actor merged %d texture(s): %s"
                       % (len(rep["merged"]), ", ".join(rep["merged"][:6])))
        if rep.get("lightmap_passes_removed"):
            out.append("  ...and removed %d baked-lightmap pass(es) that "
                       "belonged to its source level"
                       % rep["lightmap_passes_removed"])

    for w in getattr(doc, "_actor_warnings", []) or []:
        out.append("  " + w)

    if not out:
        out.append("  %d embedded actor(s), %d imported this session - every "
                   "material pass resolves inside the %d-entry texture list."
                   % (n_src, n_pending, ntex))
    return out


def _validate_collision_lines(doc, source_bytes=None):
    out = []
    if getattr(doc, "geometry_dirty", False):
        out.append("  geometry edited - collision will be REBUILT on save "
                   "(grid %s)." % (str(getattr(doc, "grid", "auto")),))
    src = source_bytes
    if src is None and getattr(doc, "source_path", None):
        try:
            with open(doc.source_path, "rb") as fh:
                src = fh.read()
        except Exception:
            src = None
    if not src:
        out.append("  no source file to check (new or unsaved level).")
        return out
    try:
        s, e = _find_toplevel(src, b"\x1F\x02")
        if s is None:
            out.append("  source has no 1F 02 collision chunk.")
            return out
        import validate_coll
        got = []
        ok = validate_coll.validate(src, s, e, label="  source",
                                    emit=got.append)
        out += ["  " + ln for ln in got]
        out.append("  source collision chunk: %s" % ("VALID" if ok else "INVALID"))
        out += collision_coverage_lines(doc, src)
    except Exception as ex:
        out.append("  collision check could not run: %r" % (ex,))
    return out


def collision_faces_present(data):
    s, e = _find_toplevel(data, b"\x1F\x02")
    if s is None:
        return None
    kids = {}
    p = s + 6
    while p + 6 <= e:
        tag = data[p:p + 2]
        ce = struct.unpack_from("<I", data, p + 2)[0]
        if ce <= p + 6 or ce > e:
            break
        kids[tag] = (p + 6, ce)
        p = ce
    if b"\x20\x02" not in kids or b"\x21\x02" not in kids:
        return None
    if b"\x22\x02" not in kids:
        return None
    gs = kids[b"\x20\x02"][0]
    nx, ny, nz = struct.unpack_from("<III", data, gs)
    cs = kids[b"\x21\x02"][0]
    n_obj, n_refs = struct.unpack_from("<II", data, cs)
    nvox = nx * ny * nz
    ids_at = cs + 8 + (nvox + 1) * 4
    ids = struct.unpack_from("<%dH" % n_refs, data, ids_at)
    fs = kids[b"\x22\x02"][0]
    _n_faces, n_face_refs = struct.unpack_from("<II", data, fs)
    off1 = struct.unpack_from("<%dI" % (n_refs + 1), data, fs + 8)
    fidx = struct.unpack_from("<%dH" % n_face_refs, data,
                              fs + 8 + (n_refs + 1) * 4)
    out = {}
    for ri in range(n_refs):
        bucket = out.setdefault(ids[ri], set())
        for k in range(off1[ri], off1[ri + 1]):
            bucket.add(fidx[k])
    return out


def _node_ids_from_source(data, doc):
    try:
        s, e = _find_toplevel(data, b"\xF0\x00")
        if s is None:
            return None
        tree, _ = _parse_f0_tree(data, s, e)
        if tree is None:
            return None
    except Exception:
        return None
    named = []

    def walk(n):
        named.append((_node_name_of(n), _node_id_of(n), _node_has_geometry(n)))
        for k in n["kids"]:
            if k["tag"] == b"\xF0\x00":
                walk(k)
    try:
        walk(tree)
    except Exception:
        return None
    by_name = {}
    for nm, nid, has_geo in named:
        if not has_geo:
            continue
        by_name.setdefault(nm, []).append(nid)
    out = {}
    used = {}
    for o in (doc.objects or []):
        slots = by_name.get(o.name)
        if not slots:
            return None
        k = used.get(o.name, 0)
        if k >= len(slots):
            return None
        out[id(o)] = slots[k]
        used[o.name] = k + 1
    return out


def _node_has_geometry(n):
    for k in n["kids"]:
        if k["tag"] == b"\xF1\x00":
            return True
    return False


def _node_name_of(n):
    for k in n["kids"]:
        if k["tag"] == b"\xF4\x00":
            raw = k.get("payload") or b""
            z = raw.find(b"\x00")
            return (raw[:z] if z >= 0 else raw).decode("latin1", "ignore")
    return ""


def collision_coverage_lines(doc, data):
    out = []
    try:
        present = collision_faces_present(data)
    except Exception:
        return ["  (collision coverage could not be read)"]
    if not present:
        return out
    nids = _node_ids_from_source(data, doc)
    if nids is None:
        return ["  (object -> node id mapping unavailable; coverage not "
                "checked)"]
    bad = []
    for i, o in enumerate(doc.objects):
        if not o.collide or o.is_domain or getattr(o, "no_collision", False):
            continue
        nid = nids.get(id(o), i + 1)
        have = present.get(nid)
        if have is None:
            bad.append((o.name, len(o.faces), 0, None))
            continue
        if not o.faces:
            continue
        missing = set(range(len(o.faces))) - have
        if not missing:
            continue
        facing = _missing_facing(o, missing)
        if facing is None and len(missing) * 8 < len(o.faces):
                                                                         
                                                                              
            continue
        bad.append((o.name, len(o.faces), len(missing), facing))
    if not bad:
        out.append("  every collidable face is listed in the fine list.")
        return out
    whole = [b for b in bad if b[3]]
    for name, nf, nmiss, facing in bad[:12]:
        if facing:
            out.append("  '%s': %d of %d faces missing, including EVERY "
                       "%s-facing one - you will fall through it from that "
                       "side. Use Tools ▸ Rebuild collision."
                       % (name, nmiss, nf, facing))
        else:
            out.append("  '%s': %d of %d faces are not in the collision list."
                       % (name, nmiss, nf))
    if len(bad) > 12:
        out.append("  ... and %d more." % (len(bad) - 12))
    if whole:
        out.append("  %d object(s) are missing a whole facing - that is a "
                   "broken chunk, not rounding." % len(whole))
    return out


def _missing_facing(o, missing):
    up, down = set(), set()
    for i, f in enumerate(o.faces):
        try:
            a, b, c = o.verts[f[0]], o.verts[f[1]], o.verts[f[2]]
        except (IndexError, TypeError):
            continue
        uy = (b[2] - a[2]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[2] - a[2])
        if uy > 1e-9:
            up.add(i)
        elif uy < -1e-9:
            down.add(i)
    for label, group in (("up", up), ("down", down)):
        if group and group <= missing:
            return label
    return None


STANDARD_TEXTURES = ("white", "whitelm", "black", "detailneutral")


def _actor_tex_refs(src_data):
    out = []
    if not src_data:
        return out
    try:
        import wrtpl as _WT
        import wr_actorlib as _AL
    except Exception:
        return out
    for a in (_WT.extract_tpl_actors(src_data) or []):
        s0, s1 = a["e4_offset"], a["end_offset"]
        for off, tid in _AL.block_texture_refs(src_data[s0:s1]):
            out.append((s0 + off, tid))
    return out


def _raw_tex_refs(o):
    raw = getattr(o, "raw_bytes", None)
    if not raw:
        return []
    try:
        import wr_actorlib as _AL
        return _AL.block_texture_refs(raw)
    except Exception:
        return []


def texture_usage(doc, src_data=None):
    if src_data is None:
        src_data = getattr(doc, "_source_bytes", None)
    n = len(doc.textures)
    use = {}

    def mark(i, why):
        if isinstance(i, int) and 0 <= i < n:
            use.setdefault(i, set()).add(why)

    for o in doc.objects:
        mark(o.tex_id, "objects")
        mark(o.global_tex_id, "objects")
        mark(getattr(o, "lm_tex_id", None), "lightmap")
        for t in (o.extra_tex_ids or []):
            mark(t, "objects")
        for t in (o.face_tex_ids or []):
            mark(t, "objects")
        for _off, tid in _raw_tex_refs(o):
            mark(tid, "preserved geometry")
    for _off, tid in _actor_tex_refs(src_data):
        mark(tid, "actors")
    for i in (getattr(doc, "tex_layers", None) or {}):
        mark(i, "lightmap pages")
    for i, t in enumerate(doc.textures):
        if (t or "").strip().lower() in STANDARD_TEXTURES:
            mark(i, "engine standard")
    return use


def plan_texture_optimize(doc, src_data=None, dedupe=True, prune=True,
                          aggressive=False):
    if src_data is None:
        src_data = getattr(doc, "_source_bytes", None)
    old = list(doc.textures)
    use = texture_usage(doc, src_data)
    report = []

    canon = {}
    fold = {}
    if dedupe:
        for i, t in enumerate(old):
            k = (t or "").strip().lower()
            if not k:
                continue
            if k in canon and canon[k] != i:
                fold[i] = canon[k]
            else:
                canon.setdefault(k, i)
        if fold:
            report.append("%d duplicate name(s) folded onto their first slot"
                          % len(fold))

    keep = []
    dropped = []
    for i, t in enumerate(old):
        if i in fold:
            dropped.append((i, t, "duplicate of slot %d" % fold[i]))
            continue
        if not prune:
            keep.append(i)
            continue
        why = use.get(i)
        if why:
            keep.append(i)
            continue
        if not aggressive and (t or "").strip().lower() in STANDARD_TEXTURES:
            keep.append(i)
            continue
        if not aggressive:
            keep.append(i)
            dropped.append((i, t, "unreferenced (kept - use the thorough pass "
                                  "to remove it)"))
            continue
        dropped.append((i, t, "unreferenced"))

    keep_set = set(keep)
    new_index = {}
    for pos, i in enumerate(keep):
        new_index[i] = pos
    remap = {}
    for i in range(len(old)):
        j = fold.get(i, i)
        while j in fold:
            j = fold[j]
        remap[i] = new_index.get(j, new_index.get(i, 0))

    new_names = [old[i] for i in keep]
    removed = [(i, t, w) for i, t, w in dropped if i not in keep_set]
    report.insert(0, "%d slot(s) → %d slot(s)" % (len(old), len(new_names)))
    for i, t, w in removed[:40]:
        report.append("  removed [%d] %s - %s" % (i, t, w))
    if len(removed) > 40:
        report.append("  … and %d more" % (len(removed) - 40))
    if prune and not aggressive:
        n_unref = sum(1 for i, _t, w in dropped
                      if i in keep_set and w.startswith("unreferenced"))
        if n_unref:
            report.append("%d unreferenced slot(s) kept by the cautious pass"
                          % n_unref)
    return new_names, remap, report


def apply_texture_optimize(doc, new_names, remap, src_data=None):
    if src_data is None:
        src_data = getattr(doc, "_source_bytes", None)
    n_old = len(doc.textures)
    changed = 0

    def rm(i):
        nonlocal changed
        if not isinstance(i, int) or i < 0 or i >= n_old:
            return i
        j = remap.get(i, i)
        if j != i:
            changed += 1
        return j

    for o in doc.objects:
        o.tex_id = rm(o.tex_id)
        if o.global_tex_id is not None:
            o.global_tex_id = rm(o.global_tex_id)
        if getattr(o, "lm_tex_id", None) is not None:
            o.lm_tex_id = rm(o.lm_tex_id)
        if o.extra_tex_ids:
            o.extra_tex_ids = [rm(t) for t in o.extra_tex_ids]
        if o.face_tex_ids:
            o.face_tex_ids = [rm(t) for t in o.face_tex_ids]
        refs = _raw_tex_refs(o)
        if refs:
            buf = bytearray(o.raw_bytes)
            for off, tid in refs:
                j = rm(tid)
                if j != tid:
                    struct.pack_into("<i", buf, off + 6, j)
            o.raw_bytes = bytes(buf)

    if src_data:
        refs = _actor_tex_refs(src_data)
        if refs:
            buf = bytearray(src_data)
            for off, tid in refs:
                j = rm(tid)
                if j != tid:
                    struct.pack_into("<i", buf, off + 6, j)
            doc._source_bytes = bytes(buf)

    lay = getattr(doc, "tex_layers", None) or {}
    if lay:
        doc.tex_layers = {remap.get(i, i): v for i, v in lay.items()}

    doc.textures = list(new_names)

    lm_all = getattr(doc, "lightmap_names", None) or []
    for o in doc.objects:
        nm = getattr(o, "lm_tex_name", "")
        if nm and nm in lm_all:
            o.lm_render_id = len(doc.textures) + lm_all.index(nm)

    doc.dirty = True
    return changed


def optimize_textures(doc, src_data=None, dedupe=True, prune=True,
                      aggressive=False):
    new_names, remap, report = plan_texture_optimize(
        doc, src_data, dedupe=dedupe, prune=prune, aggressive=aggressive)
    n = apply_texture_optimize(doc, new_names, remap, src_data)
    report.append("%d texture reference(s) renumbered" % n)
    return report, n


STATIC_SEQUENCE = [("IDLE", 0.0, 1.0, 30.0)]

LPTA_CLASSES = (
    ("", "static prop. Gets one IDLE sequence so it carries a bounding "
         "volume - without one it draws but nothing can touch it"),
    ("dynamic", "animated by sequences; needs a [DYNAMIC] sheet and a trigger"),
    ("door", "a door; the template needs OPEN and CLOSE sequences"),
    ("button", "a lever; the template needs PUSH and POP sequences"),
    ("sob_niche", "breakable scenery (the shipped broken steps and bridges)"),
    ("sob_blade", "a spinning / swinging blade that kills inside its deadly frames"),
    ("dyn_destroy", "a breakable prop: breaks after enough damage, plays its first "
                    "sequence as the debris animation"),
    ("cinema", "a cinematic camera shot; the sequence range slices the "
               "level's 03AC camera path. Has no geometry and needs no "
               "collision volume"),
    ("water", "a water surface - walked through, so no volume is wanted"),
    ("lava", "a lava surface - same"),
)

NON_SOLID_CLASSES = frozenset({
    "water", "lava", "sfx_waterfall", "sob_tree", "sob_grass", "cinema",
    "wr_ui_cherep", "ui_snd_woofer", "flare", "ripple", "runway_light",
})


STOCK_PICKUP_PREFIXES = ("item_", "pwp_")


def is_pickup(tpl="", cls=""):
    t = (tpl or "").strip().lower()
    return bool(t) and t.startswith(STOCK_PICKUP_PREFIXES)


def is_custom_item(tpl="", cls=""):
    return ((cls or "").strip().lower() == "item"
            and not is_pickup(tpl, cls) and bool((tpl or "").strip()))


ANCHOR_PREFIX_DEFAULT = "W3DE_Actor"


LAVA_FOG_SCRIPT = ('[PTE_SHADER]\r\ntype = "fog"\r\nisGround = Yes\r\ncolor = 213, 69, 10\r\n'
                   'depth = 35.f\r\nnearIntensity = 0.35\r\nfarIntensity = 0.90\r\nfarDist = 17\r\n'
                   'isApplyNoise = Yes\r\nfreqXZ = 0.75\r\nfreqTime = 1\r\nnoisePercent = 0.45\r\n'
                   'windSpeed = 1\r\nfarNoiseScale = 0.3\r\n')
WATER_FOG_SCRIPT = ('[PTE_SHADER]\r\ntype = "fog"\r\nisGround = Yes\r\ncolor = 40, 70, 80\r\n'
                    'depth = 30.f\r\nnearIntensity = 0.3\r\nfarIntensity = 0.85\r\nfarDist = 20\r\n')


def fog_node_object(doc, surface, actor_name, script=None, cls="lava"):
    fog = EdObject("&dom_&fog_" + actor_name.lower(), list(surface.verts),
                   [tuple(f) for f in surface.faces],
                   uv_points=list(surface.uv_points or [(0.0, 0.0)]),
                   tex_id=doc.tex_id("noIcon"), fc=surface.fc)
    fog.faces = [tuple(f) if len(f) >= 6 else (f[0], f[1], f[2], 0, 1, 2) for f in fog.faces]
    fog.face_uvs = list(surface.face_uvs or [])
    fog.face_tex_ids = [fog.tex_id] * len(fog.faces)
    fog.global_tex_id = fog.tex_id
    fog.raw_bytes = None
    fog.edited = True
    fog.script = script or (LAVA_FOG_SCRIPT if cls == "lava" else WATER_FOG_SCRIPT)
    return fog


def lightmap_page(o):
    if o.lm_tex_id is None or not o.lm_uv_points or len(o.lm_face_uvs or ()) != len(o.faces):
        return None
    return (o.lm_tex_id, o.lm_tex_name)


def copy_lightmap(src, dst):
    dst.lm_tex_id = src.lm_tex_id
    dst.lm_tex_name = src.lm_tex_name
    dst.lm_render_id = getattr(src, "lm_render_id", None)
    dst.lm_uv_points = list(src.lm_uv_points or [])
    dst.lm_face_uvs = list(src.lm_face_uvs or [])


def lpta_part(obj, name, origin):
    px, py, pz = origin
    o = EdObject(name, [(v[0] - px, v[1] - py, v[2] - pz) for v in obj.verts],
                 [tuple(f) if len(f) >= 6 else (f[0], f[1], f[2], 0, 1, 2) for f in obj.faces],
                 uv_points=list(obj.uv_points or []), tex_id=obj.tex_id, fc=obj.fc, script=obj.script,
                 face_tex2=list(obj.face_tex2 or []))
    o.face_uvs = list(obj.face_uvs or [])
    o.face_tex_ids = list(obj.face_tex_ids or [])
    o.global_tex_id = obj.global_tex_id
    o.extra_tex_ids = list(obj.extra_tex_ids or [])
    copy_lightmap(obj, o)
    o.raw_bytes = None
    o.edited = True
    return o


def object_to_lpta(doc, obj, name=None, cls="dynamic", keep_object=False,
                   script=None, sequences=None, at_origin=True, fog=False, fog_script=None, parts=()):
    import wr_tplanim as TA

    if obj is None or not obj.verts:
        raise ValueError("nothing to convert: the object has no geometry")

    if is_pickup(name or "", cls):
        raise ValueError(
            "'%s' is a STOCK pickup. The engine draws those from the tpl name, "
            "so no shipped level carries a template for one - a template here "
            "would be loaded and then ignored, and your geometry would sit in "
            "the level doing nothing. Place it with Add \u25b8 item pickup "
            "instead. (A CUSTOM pickup is fine: keep class 'item' and give it "
            "a name of its own, the way lev_1_4_corridors' Actor_STG_Ammo01 "
            "does.)" % (name or obj.name,))

    name = (name or obj.name or "Actor").strip()
    name = doc.unique_snia_name(name)

    px, py, pz = obj.pivot() if at_origin else (0.0, 0.0, 0.0)

    at = obj.name.find("&")
    node = name if at < 0 else obj.name if at == 0 else name + obj.name[at:]
    tmp = lpta_part(obj, node, (px, py, pz))
    more = [lpta_part(p, p.name, (px, py, pz)) for p in parts]

    if sequences is None:
        if cls == "dynamic":
            sequences = [("OPEN", 0, 30, 2000.0), ("CLOSE", 30, 0, 2000.0)]
        elif cls in ("door",):
            sequences = [("OPEN", 0, 30, 2000.0), ("CLOSE", 30, 0, 2000.0)]
        elif cls in ("button",):
            sequences = [("PUSH", 0, 15, 600.0), ("POP", 15, 0, 600.0)]
        elif cls == "sob_blade":
            sequences = [("ROTATE", 0, 48, 1000.0)]
        elif cls == "dyn_destroy":
            sequences = [("BREAK", 0, 30, 1000.0)]
        elif cls in NON_SOLID_CLASSES:
            sequences = []
        else:
            sequences = list(STATIC_SEQUENCE)
    sequences = list(sequences or [])

    if script is None and cls in ("dynamic", "door", "button"):
        script = TA.DYNAMIC_TRIGGERED

    mobjs = [tmp] + more
    meshes = [TA.mesh_node(o, 5) for o in mobjs]
    if fog:
        fo = fog_node_object(doc, tmp, name, fog_script, cls)
        meshes.append(TA.mesh_node(fo, 6))
        mobjs.append(fo)
    tpl = TA.build_template(name, meshes, sequences, [], cls=cls,
                            script=script or "", mesh_objects=mobjs)

    doc.pending_tpl_chunks = list(
        getattr(doc, "pending_tpl_chunks", None) or []) + [tpl]

    snia = doc.add_snia(name, px, py, pz, tpl=name, cls=cls)

    if not keep_object:
        gone = [obj] + list(parts)
        doc.objects[:] = [o for o in doc.objects if not any(o is g for g in gone)]
        doc.mark_geometry_dirty()

    doc.dirty = True
    return name, snia


def chunk_template_name(ch):
    if ch.tag == b"\xE5\x02" and ch.payload[:4] == b"LPTA":
        return ch.payload[4:].split(b"\x00")[0].decode("latin-1", "ignore")
    for k in ch.kids or ():
        got = chunk_template_name(k)
        if got is not None:
            return got
    return None


def template_in_use(doc, name):
    names = {name, (doc.tpl_renames or {}).get(name, name)}
    for s in doc.snias:
        if (s.tpl or s.name) in names:
            return True
    pat = re.compile(r'(?im)^[ \t]*\w*tpl\w*[ \t]*=[ \t]*"?(?:%s)"?[ \t\r]*$' % "|".join(re.escape(n) for n in names))
    texts = [s.script for s in doc.snias] + [o.script for o in doc.objects] + [n.script for n in doc.nodes]
    texts += [t for n, t in (doc.tpl_scripts or {}).items() if n not in names]
    return any(pat.search(t) for t in texts if t)


def dropped_templates(doc):
    return {n for n in (getattr(doc, "tpl_drops", None) or {}) if not template_in_use(doc, n)}


def without_dropped(doc, kids):
    gone = dropped_templates(doc)
    return [k for k in kids if chunk_template_name(k) not in gone] if gone else kids


def remove_actors(doc, snias=(), meshes=()):
    gone, models = [], set()
    for s in snias:
        if any(x is s for x in doc.snias) and not any(x is s for x in gone):
            gone.append(s)
    for am in meshes:
        models.add(am.actor)
        mine = [s for s in doc.snias if (s.tpl or s.name) == am.actor or s.name == am.inst_name]
        s = next((x for x in mine if x.name == am.inst_name), mine[0] if mine else None)
        if s is not None and not any(x is s for x in gone):
            gone.append(s)
    models |= {s.tpl or s.name for s in gone}
    doc.snias[:] = [s for s in doc.snias if not any(s is g for g in gone)]
    have = {am.actor for am in doc.actor_meshes or ()} | set(doc.tpl_scripts or {})
    have |= {chunk_template_name(c) for c in doc.pending_tpl_chunks or ()}
    src = getattr(doc, "_source_bytes", None)
    if src and models - have:
        import wr_keyframe as _KF
        have |= {b[0] for b in _KF.template_blocks(src)}
    for n in models:
        if n in have:
            doc.tpl_drops[n] = True
    dead = dropped_templates(doc) & models
    names = {s.name for s in gone}
    doc.actor_meshes = [a for a in doc.actor_meshes or [] if a.actor not in dead]
    stale = any(a.inst_name in names for a in doc.actor_meshes)
    doc.dirty = True
    return gone, dead, stale


def lpta_to_object(doc, snia, keep_snia=False):
    if snia is None:
        return []
    made = []
    for am in doc.actor_meshes_for(snia):
        if am.verts and am.faces:
            made.append(actor_part_object(doc, am))
    if made and not keep_snia:
        remove_actors(doc, [snia])
    if made:
        doc.mark_geometry_dirty()
        doc.dirty = True
    return made


def _own_textures(doc, am, o):
    ids = {}

    def to(t):
        if t not in ids:
            ids[t] = doc.tex_id(am.tex_names[t] if t is not None and 0 <= t < len(am.tex_names) and am.tex_names[t] else "white")
        return ids[t]
    o.face_tex_ids = [None if t is None else to(t) for t in o.face_tex_ids]
    if o.global_tex_id is not None or not o.face_tex_ids:
        o.global_tex_id = to(o.global_tex_id)
    if o.global_tex_id is None:
        o.global_tex_id = next((t for t in o.face_tex_ids if t is not None), None)
    o.tex_id = o.global_tex_id if o.global_tex_id is not None else to(None)


def actor_part_object(doc, am):
    o = EdObject(doc.unique_object_name(am.shown_node or am.actor or "mesh"),
                 [tuple(v) for v in am.verts],
                 [tuple(f) for f in am.faces],
                 uv_points=list(am.uv_points or []),
                 tex_id=(am.global_tex_id
                         if isinstance(am.global_tex_id, int)
                         and am.global_tex_id >= 0 else 0))
    o.face_uvs = list(am.face_uvs or [])
    o.face_tex_ids = list(am.face_tex_ids or [])
    if len(o.face_uvs) == len(o.faces):
        o.faces = [tuple(f[:3]) + tuple(k or 0 for k in u) for f, u in zip(o.faces, o.face_uvs)]
    o.global_tex_id = am.global_tex_id
    if am.tex_names is not None:
        _own_textures(doc, am, o)
    copy_lightmap(am, o)
    if o.lm_tex_name in (doc.lightmap_names or []):
        o.lm_render_id = len(doc.textures) + list(doc.lightmap_names).index(o.lm_tex_name)
    o.edited = True
    doc.objects.append(o)
    return o


_FALSE_WORDS = {"no", "false", "off", "none", ""}

DEAD_SECTIONS = {
    ("sfx_water_stream", "stream"):
        "wrsfxWATER reads [WATER] height and [WATER] size, and the string "
        "\"STREAM\" does not occur anywhere in the engine. Move height "
        "under [WATER] or it goes on doing nothing",
}

_GENERIC_SECTIONS = {
    "dynamic", "anim_prop", "ai_prop", "sound", "snd", "light", "domain",
    "teleport", "item", "proj_shd", "shd", "fog", "music",
    "sound_chn", "snd_chn", "sfx", "effect", "flare", "lod", "billboard",
    "trampoline", "portal_dest", "mp", "actor", "common",
}


CLASS_REQUIRED_NODE = {
    "sfx_flame": [
        ("FLAME",
         "wrsfxFLAME::ProcessMsg does objFindNameN(root, \"FLAME\", 5) as its "
         "FIRST action and returns immediately if it misses - no fire, no "
         "light, no sound"),
    ],
    "wr_ui_cherep": [
        ("cherep",
         "wrUI_SKULL::ProcessMsg does objFindNameN(root, \"cherep\", 6) and "
         "returns if it misses - the skull renders as a static frame instead "
         "of animating"),
    ],
    "sob_geyser": [
        ("&effect_root",
         "wrsobGEYSER::ProcessMsg looks this up first and does nothing at all "
         "without it - the mesh is in the level and the geyser never erupts"),
        ("&idle_smoke_emitter",
         "the resting smoke plume; the init chain stops here if it is missing"),
        ("&expl_smoke_emitter",
         "the eruption smoke; the chain stops here if it is missing"),
        ("&expl_glow_emitter",
         "the eruption glow, and the last link in the chain"),
    ],
}


EXTERNAL_TPL_ROOT = [None]


def set_tpl_search_root(path):
    EXTERNAL_TPL_ROOT[0] = path or None


def _external_tpl_names(tpl_name):
    root = EXTERNAL_TPL_ROOT[0]
    if not root:
        return None
    try:
        import wr_gamedir as _GD
        import wrtpl as _WT
    except Exception:
        return None
    path = _GD.find_tpl(root, tpl_name)
    if not path:
        return None
    try:
        data = open(path, "rb").read()
    except OSError:
        return None
    names = []
    try:
        for a in _WT.extract_tpl_actors(data):
            for nd in _WT.parse_actor_nodes(data, a["lpta_offset"],
                                            a["end_offset"]):
                if nd.get("name"):
                    names.append(nd["name"])
    except Exception:
        return None
    return names or None


def _template_node_names(src_data, tpl_name):
    if not tpl_name:
        return None
    if src_data:
        try:
            import wr_keyframe as _KF
            import wrtpl as _WT
            for nm, _cls, s, e in _KF.template_blocks(src_data):
                if nm != tpl_name:
                    continue
                return [nd["name"]
                        for nd in _WT.parse_actor_nodes(src_data, s, e)]
        except Exception:
            pass
    return _external_tpl_names(tpl_name)


def _script_sections(script):
    out = {}
    cur = None
    for line in (script or "").splitlines():
        t = line.strip()
        if not t or t.startswith(";") or t.startswith("#"):
            continue
        if t.startswith("[") and "]" in t:
            cur = t[1:t.index("]")].strip().lower()
            out.setdefault(cur, {})
            continue
        if "=" in t and cur is not None:
            k, v = t.split("=", 1)
            out[cur][k.strip().lower()] = (k.strip(), v.strip().strip('"'))
    return out


def _sec_value(secs, section, key, default=""):
    got = secs.get(section, {}).get(key)
    return got[1] if got else default


def _value_is_int(v):
    try:
        int(str(v).strip())
        return True
    except (TypeError, ValueError):
        return False


def _value_is_float(v):
    try:
        float(str(v).strip())
        return True
    except (TypeError, ValueError):
        return False


def validate_classes(doc, source_bytes=None):
    out = []
    src = source_bytes if source_bytes is not None else getattr(
        doc, "_source_bytes", None)
    try:
        import wr_sfxclasses as SC
    except Exception:
        SC = None

    for s in doc.snias:
        cls = (getattr(s, "cls", "") or "").strip().lower()
        tpl = (getattr(s, "tpl", "") or "").strip()
        if not cls and SC is not None and SC.get(tpl) is not None:
            cls = tpl.strip().lower()
        entry = SC.get(cls) if SC else None

        if entry is not None:
            names = _template_node_names(src, tpl)
            if names is not None:
                for lit, match, why in SC.required_nodes(cls):
                    if any(SC.node_matches(lit, match, n) for n in names):
                        continue
                    out.append(
                        "  %s [%s]: template %r has no %s node %r - %s"
                        % (s.name, cls, tpl, match, lit, why))
                if cls == "sfx_altar":
                    sec = _script_sections(getattr(s, "script", ""))
                    no_top = _sec_value(sec, "altar", "isnotop"
                                        ).strip().lower() in ("yes", "1",
                                                              "true")
                    want = "top_dummy" if no_top else "emitter_top"
                    if not any(SC.node_matches(want, "exact", n)
                               for n in names):
                        out.append(
                            "  %s [sfx_altar]: isNoTop is %s, so the engine "
                            "needs a node called %r and the template has "
                            "none"
                            % (s.name, "yes" if no_top else "no/absent", want))
        elif cls and cls not in ("", "item"):
            pass

        script = getattr(s, "script", "") or ""
        if not script.strip() or entry is None or SC is None:
            continue
        secs = _script_sections(script)
        known = set(x.lower() for x in SC.sections_for(cls))
        for sname, kv in secs.items():
            if sname in _GENERIC_SECTIONS:
                continue
            dead = DEAD_SECTIONS.get((cls, sname))
            if dead:
                out.append("  %s [%s]: nothing reads [%s] - %s"
                           % (s.name, cls, sname.upper(), dead))
                continue
            if known and sname not in known:
                continue
            for k, (korig, v) in kv.items():
                t = SC.key_type(cls, sname, k)
                if t == "int" and not _value_is_int(v):
                    low = str(v).strip().lower()
                    if low in _FALSE_WORDS:
                        continue
                    out.append(
                        "  %s [%s] %s = %s: read with GetInt, which is "
                        "sscanf(\"%%d\") only - a word reads as ABSENT, so "
                        "this is OFF. Use a number."
                        % (s.name, sname.upper(), korig, v))
                elif t == "float" and not _value_is_float(v):
                    out.append(
                        "  %s [%s] %s = %s: read with GetFloat and this is "
                        "not a number" % (s.name, sname.upper(), korig, v))

        if cls == "sfx_flame":
            fl = secs.get("flame", {})
            gated = [fl[k][0] for k in ("size", "isstartsfx") if k in fl]
            if "isdaynight" not in fl and gated:
                out.append(
                    "  %s [FLAME] sets %s with no isDayNight. GetInt returns "
                    "0 for a missing key and the whole rest of init is "
                    "inside that else branch - size, isStartSFX, the sparks "
                    "and the smoke are all never reached, and the flame is "
                    "put on sequence slot 0. Add isDayNight = 1 (a NUMBER)."
                    % (s.name, " and ".join(gated)))
        if cls == "sfx_altar_fireball":
            al = secs.get("altar", {})
            if "sourcename" not in al:
                out.append(
                    "  %s [ALTAR]: no sourceName, so the fireball launches "
                    "from the WORLD ORIGIN at y=5 instead of from the altar "
                    "- the fallback in StartFireBall" % s.name)
        if cls == "sob_tra_button":
            nm = _sec_value(secs, "tra_button", "nameeffect")
            if nm and nm.strip().lower() not in (
                    "quad_damage", "unholy_armor", "slow_motion"):
                out.append(
                    "  %s [TRA_BUTTON] nameEffect = %s: the engine compares "
                    "against exactly quad_damage, unholy_armor and "
                    "slow_motion - anything else leaves the button inert"
                    % (s.name, nm))
        if cls == "sob_katapult" and "target" not in secs.get("katapult", {}):
            out.append(
                "  %s [KATAPULT]: no target, so the throw goes wherever the "
                "uninitialised target position happens to point" % s.name)

    try:
        import wr_runtime as _RT
    except Exception:
        _RT = None
    if _RT is not None:
        orph = _RT.trampoline_orphans(doc)
        if orph:
            out.append(
                "  %d SNIA(s) carry a [TRAMPOLINE] sheet that nothing reads: "
                "%s%s. The launch comes from the trmpTRAMPOLINE class, and a "
                "SNIA's class is its class field or, when that is blank, its "
                "tpl name - so unless one of those says trampoline the sheet "
                "is dead text. lev_4_3_hephaestus ships 24 of these on ammo "
                "pickups."
                % (len(orph), ", ".join(s.name for s in orph[:6]),
                   "" if len(orph) <= 6 else ", ..."))

    if SC is not None:
        used = set()
        for s in doc.snias:
            c = (getattr(s, "cls", "") or "").strip()
            if c:
                used.add(c)
        for c in sorted(used):
            if c != c.strip() or (c.lower() != c and SC.get(c) is None):
                out.append(
                    "  class %r: entRegisterClass registers every effect "
                    "class with an EXACT compare, so stray spaces or a "
                    "different case make it a class that does not exist" % c)
    return out


def validate_nameflags(doc):
    out = []
    try:
        import wr_nameflags as NF
    except Exception:
        return out
    import re as _re
    known = set(NF.FLAGS) | set(NF.VALUED)
    seen = {}
    unknown = {}
    named = [(o.name, "object") for o in doc.objects]
    named += [(am.shown_node, "actor %s" % am.actor)
              for am in (getattr(doc, "actor_meshes", None) or [])]
    for nm, _where in named:
        for tok in _re.findall(r"&[A-Za-z]+", nm or ""):
            hit = max((k for k in known if tok.startswith(k)),
                      key=len, default=None)
            if hit:
                seen[hit] = seen.get(hit, 0) + 1
            elif not (nm or "").lower().startswith("&dom"):
                unknown.setdefault(tok, []).append(nm)
    if seen:
        out.append("  render flags in use: %s"
                   % ", ".join("%s x%d" % (k, v)
                               for k, v in sorted(seen.items())))
    for tok, who in sorted(unknown.items()):
        out.append("  %s is not a render flag the engine reads (on %s%s)"
                   % (tok, ", ".join(who[:3]),
                      ", …" if len(who) > 3 else ""))
    return out


def _actor_local_verts(am):
    if not getattr(am, "edited", False):
        return list(am.local_verts or am.verts or [])
    wm = getattr(am, "world_mat", None)
    if not wm:
        return list(am.verts or [])
    try:
        inv = _mat_inverse(wm)
    except Exception:
        inv = None
    if not inv:
        return list(am.verts or [])
    return [_apply_mat(inv, x, y, z) for (x, y, z) in am.verts]


def _actor_mesh_as_object(am, doc):
    o = EdObject(am.node or am.actor or "mesh",
                 _actor_local_verts(am),
                 [tuple(f) if len(f) >= 6 else (f[0], f[1], f[2], 0, 1, 2)
                  for f in (am.faces or [])],
                 uv_points=list(am.uv_points or []),
                 tex_id=(am.global_tex_id
                         if isinstance(am.global_tex_id, int)
                         and am.global_tex_id >= 0 else 0))
    o.face_uvs = list(am.face_uvs or [])
    o.face_tex_ids = list(am.face_tex_ids or [])
    o.global_tex_id = am.global_tex_id
    o.lm_uv_points = list(getattr(am, "lm_uv_points", None) or [])
    o.lm_face_uvs = list(getattr(am, "lm_face_uvs", None) or [])
    o.lm_tex_id = getattr(am, "lm_tex_id", None)
    o.lm_tex_name = getattr(am, "_lm_name", "") or ""
    o.edited = True
    o.raw_bytes = None
    return o


_NODE_IDENTITY_TAGS = (b"\xF4\x00", b"\xF6\x00", b"\xF7\x00",
                       b"\xFC\x00", b"\xF9\x00", b"\xFA\x00", b"\xFB\x00")


def renamed_template_nodes(doc, kids):
    want = {}
    for am in (getattr(doc, "actor_meshes", None) or []):
        if am.new_node and am.new_node != am.node and not am.external:
            want.setdefault(am.actor, {})[am.node] = am.new_node
    heads = dict(getattr(doc, "tpl_renames", None) or {})
    if not want and not heads:
        return kids

    def text(p):
        z = p.find(b"\x00")
        return (p[:z] if z >= 0 else p).decode("latin1", "ignore")

    def walk(ch, names):
        for k in ch.kids:
            if k.tag == b"\xF4\x00":
                new = names.get(text(k.payload))
                if new:
                    k.payload = new.encode("latin1", "ignore") + b"\x00"
            elif k.tag == b"\xF0\x00":
                walk(k, names)

    out = []
    for t in kids:
        hdr = next((k for k in t.kids if k.tag == b"\xE5\x02"), None)
        old = text(hdr.payload[4:]) if hdr is not None else None
        names = want.get(old)
        if names or old in heads:
            t = copy.deepcopy(t)
        if names:
            walk(t, names)
        if old in heads:
            h = next(k for k in t.kids if k.tag == b"\xE5\x02")
            rest = h.payload[4:].split(b"\x00", 1)
            h.payload = (h.payload[:4] + heads[old].encode("latin1", "ignore") + b"\x00"
                         + (rest[1] if len(rest) > 1 else b"\x00"))
        out.append(t)
    return out


def actor_meshes_need_write(doc):
    out = {}
    for am in (getattr(doc, "actor_meshes", None) or []):
        if getattr(am, "edited", False) or getattr(am, "lm_dirty", False):
            out.setdefault(am.actor, []).append(am)
    return out


def rebuild_template_meshes(src_data, tpl_name, meshes, doc, W, AL, tree=None):
    import wr_keyframe as _KF
    by_node = {}
    for am in meshes:
        by_node.setdefault(am.node, am)

    given = tree
    for nm, _cls, s, e in ([(tpl_name, "", 0, 0)] if given is not None else _KF.template_blocks(src_data)):
        if nm != tpl_name:
            continue
        if given is None:
            node, _ = AL._parse_chunk(src_data, s, e)
            if node is None:
                return None
            tree = AL._to_chunk(node)
        n_done = [0]

        def walk(ch):
            for i, kid in enumerate(ch.kids):
                if kid.tag == b"\xF0\x00":
                    name = ""
                    for g in kid.kids:
                        if g.tag == b"\xF4\x00":
                            z = g.payload.find(b"\x00")
                            name = (g.payload[:z] if z >= 0
                                    else g.payload).decode("latin1", "ignore")
                            break
                    am = by_node.get(name)
                    has_geo = any(g.tag == b"\xF1\x00" for g in kid.kids)
                    walk(kid)
                    if am is not None and has_geo and not am.edited:
                        strip_node_lightmap(kid)
                        if (am.lm_tex_id is None or not am.lm_uv_points
                                or graft_node_lightmap(kid, am.lm_uv_points, am.lm_face_uvs, am.lm_tex_id)):
                            n_done[0] += 1
                            continue
                    if am is not None and has_geo:
                        as_obj = _actor_mesh_as_object(am, doc)
                        as_obj.face_tex2 = node_detail_passes(kid, len(as_obj.faces))
                        fresh = _mesh_chunk(as_obj, 5)
                        keep = {g.tag: g for g in kid.kids
                                if g.tag in _NODE_IDENTITY_TAGS}
                        fresh.kids = [keep.get(g.tag, g) for g in fresh.kids]
                        have = {g.tag for g in fresh.kids}
                        for t in _NODE_IDENTITY_TAGS:
                            if t in keep and t not in have:
                                fresh.kids.append(keep[t])
                        if b"\xFD\x00" not in have:
                            sheets = [g for g in kid.kids if g.tag == b"\xFD\x00"]
                            at = next((j for j, g in enumerate(fresh.kids)
                                       if g.tag == b"\x07\x01"), len(fresh.kids))
                            fresh.kids[at:at] = sheets
                        for j, g in enumerate(kid.kids):
                            if g.tag == b"\xF0\x00":
                                fresh.kids.append(g)
                                fresh.kids.append(W.Chunk(W.T_01))
                        ch.kids[i] = fresh
                        n_done[0] += 1
                else:
                    walk(kid)

        walk(tree)
        if n_done[0]:
            try:
                import wr_tplanim as _TA
                _TA.fix_node_ids(tree)
            except Exception:
                pass
        return tree if n_done[0] else None
    return None


def _validate_templates(doc, source_bytes=None):
    src = source_bytes if source_bytes is not None else getattr(
        doc, "_source_bytes", None)
    if not src:
        return []
    try:
        import wr_tplcheck as _TC
    except Exception:
        return ["  (wr_tplcheck unavailable - templates not checked)"]
    out = list(_TC.report(src))

    bounds = {}
    for am in (getattr(doc, "actor_meshes", None) or []):
        vs = am.local_verts or am.verts
        if not vs:
            continue
        lo, hi = bounds.get(am.actor, (None, None))
        mlo = tuple(min(v[i] for v in vs) for i in range(3))
        mhi = tuple(max(v[i] for v in vs) for i in range(3))
        bounds[am.actor] = (mlo if lo is None
                            else tuple(min(lo[i], mlo[i]) for i in range(3)),
                            mhi if hi is None
                            else tuple(max(hi[i], mhi[i]) for i in range(3)))
    try:
        out += _TC.check_bvols(src, bounds)
    except Exception:
        pass

    try:
        import wrtpl as _WTv
        import wr_keyframe as _KFv
        solid = []
        for a in (_WTv.extract_tpl_actors(src) or []):
            cls = (a.get("class") or "").strip().lower()
            if cls in NON_SOLID_CLASSES:
                continue
            nodes = _WTv.parse_actor_nodes(src, a["e4_offset"], a["end_offset"])
            if not sum(n["vert_count"] for n in nodes):
                continue
            an = _KFv.read_animation(src, a["e4_offset"], a["end_offset"],
                                     a["name"])
            if not an.sequences:
                solid.append(a["name"])
        if solid:
            out.append("  %d template(s) with geometry carry no sequences, so "
                       "no bounding volume: the engine draws them and nothing "
                       "can touch them. Intended for scenery; a mistake for a "
                       "prop. One sequence is all it takes - the shipped "
                       "broken steps use a single UNHIDE over frames 0..1."
                       % len(solid))
            out.append("      %s%s" % (", ".join(solid[:10]),
                                       " …" if len(solid) > 10 else ""))
    except Exception:
        pass

    _i, _ip = _TC.check_instances(src)
    out += ["  " + x for x in _ip]
    if not out:
        n = len(_TC.check_level(src))
        if n:
            out.append("  %d template(s) accepted, %d instance(s) read."
                       % (n, _i.get("read", 0)))
    return out


def clone_actor_template(doc, src_tpl, new_name):
    src = getattr(doc, "_source_bytes", None) or b""
    if not src or not src_tpl or not new_name or src_tpl == new_name:
        return None
    try:
        import wrtpl as _WT
        import wr_actorlib as _AL
    except Exception:
        return None
    span = None
    try:
        for a in (_WT.extract_tpl_actors(src) or []):
            if a.get("name") == src_tpl:
                span = (a["e4_offset"], a["end_offset"])
                break
    except Exception:
        return None
    if span is None:
        for ch in (getattr(doc, "pending_tpl_chunks", None) or []):
            pass
        return None
    node, _ = _AL._parse_chunk(src, span[0], span[1])
    if node is None or not node["kids"]:
        return None

    def _rename(nd):
        if nd["tag"] == b"\xE5\x02" and not nd["kids"]:
            pay = nd["payload"]
            if pay[:4] == b"LPTA":
                parts = pay[4:].split(b"\x00")
                parts[0] = new_name.encode("latin-1", "ignore")
                nd["payload"] = b"LPTA" + b"\x00".join(parts)
                return True
            return False
        for k in nd["kids"]:
            if _rename(k):
                return True
        return False

    if not _rename(node):
        return None
    doc.pending_tpl_chunks = list(
        getattr(doc, "pending_tpl_chunks", None) or []) + [_AL._to_chunk(node)]
    doc.mark_geometry_dirty()
    doc.dirty = True
    return new_name


def embed_tpl_file(doc, path, new_name, cls=None):
    try:
        import wrtpl as _WT
        import wr_actorlib as _AL
    except Exception:
        return None
    data = _WT.load_tpl_file(path) or b""
    if len(data) < 12:
        return None
    node, _ = _AL._parse_chunk(data, 0, len(data))
    if node is None or not node["kids"]:
        return None
    done = [False]

    def _rename(nd):
        if nd["tag"] == b"\xE5\x02" and not nd["kids"] and nd["payload"][:4] == b"LPTA":
            parts = nd["payload"][4:].split(b"\x00")
            while len(parts) < 2:
                parts.append(b"")
            parts[0] = new_name.encode("latin-1", "ignore")
            if cls is not None:
                parts[1] = cls.encode("latin-1", "ignore")
            nd["payload"] = b"LPTA" + b"\x00".join(parts)
            done[0] = True
            return True
        return any(_rename(k) for k in nd["kids"])

    _rename(node)
    if not done[0]:
        return None
    tex = {}
    kids = []
    skip_end = False
    for k in node["kids"]:
        if k["tag"] == b"\x55\x01":
            for i, c in enumerate(k["kids"]):
                z = c["payload"].find(b"\x00")
                tex[str(i)] = (c["payload"][:z] if z >= 0 else c["payload"]).decode("latin-1", "ignore")
            skip_end = True
            continue
        if skip_end and k["tag"] == b"\x01\x00" and not k["kids"]:
            skip_end = False
            continue
        skip_end = False
        kids.append(k)
    node["kids"] = kids
    blob = W.serialize_sequence([_AL._to_chunk(node)], 0)
    if tex:
        blob = _AL._merge_textures(doc, tex, blob)
    node2, _ = _AL._parse_chunk(blob, 0, len(blob))
    if node2 is None:
        return None
    doc.pending_tpl_chunks = list(
        getattr(doc, "pending_tpl_chunks", None) or []) + [_AL._to_chunk(node2)]
    pv = dict(getattr(doc, "tpl_preview_src", None) or {})
    pv[new_name] = os.path.abspath(path)
    doc.tpl_preview_src = pv
    _EXT_MESH_CACHE.clear()
    doc.mark_geometry_dirty()
    doc.dirty = True
    return new_name


def _refresh_actor_meshes_impl(doc):
    import io
    import obj_to_lg as W
    try:
        import wrtpl as _WT
    except Exception:
        return len(doc.actor_meshes or [])

    src = getattr(doc, "_source_bytes", None) or b""
    kids = []
    overrides = dict(getattr(doc, "tpl_overrides", None) or {})
    try:
        import wr_actorlib as _AL
        for a in (_WT.extract_tpl_actors(src) or []):
            nm = a.get("name")
            if nm in overrides:
                kids.append(overrides.pop(nm))
                continue
            node, _ = _AL._parse_chunk(src, a["e4_offset"], a["end_offset"])
            if node is not None:
                kids.append(_AL._to_chunk(node))
        for ch in overrides.values():
            kids.append(ch)
        for ch in (getattr(doc, "pending_tpl_chunks", None) or []):
            kids.append(ch)
        kids = without_dropped(doc, kids)
    except Exception:
        return len(doc.actor_meshes or [])

    if not kids:
        doc.actor_meshes = []
        return 0

    try:
        top = [W.tex_list(doc.textures,
                          layers=getattr(doc, "tex_layers", None)),
               W.Chunk(W.T_01)]
        cont = W.Chunk(b"\xEA\x01", W._u32(len(kids)))
        for k in kids:
            cont.add(k)
        top += [cont, W.Chunk(W.T_01)]
        insts = []
        for sn in doc.snias:
            insts.append(W.snia_instance(
                sn.name, sn.tpl, sn.cls,
                struct.pack("<16f", *sn.matrix16()),
                psheet=(sn.script or "")))
        top += [W.inst_list(insts), W.Chunk(W.T_01)]
        blob = W.serialize_sequence(top, 0)
    except Exception:
        return len(doc.actor_meshes or [])

    probe = EditorDoc()
    probe.textures = list(doc.textures)
    probe.lightmap_names = list(getattr(doc, "lightmap_names", None) or [])
    try:
        _read_snia_bytes(blob, probe)
        _read_actor_meshes(blob, probe)
    except Exception:
        return len(doc.actor_meshes or [])

    old = {}
    for am in (doc.actor_meshes or []):
        old[(am.actor, am.node)] = am
    for am in probe.actor_meshes:
        prev = old.get((am.actor, am.node))
        if prev is not None:
            am.new_node = prev.new_node
            am.edited = getattr(prev, "edited", False)
            am.lm_dirty = getattr(prev, "lm_dirty", False)
            if am.edited:
                for k in ("verts", "faces", "uv_points", "face_uvs", "face_tex_ids"):
                    setattr(am, k, list(getattr(prev, k) or []))
                am.global_tex_id = prev.global_tex_id
            if getattr(prev, "lm_uv_points", None):
                am.lm_uv_points = prev.lm_uv_points
                am.lm_face_uvs = prev.lm_face_uvs
                am.lm_tex_id = prev.lm_tex_id
                am._lm_name = prev._lm_name

    doc.actor_meshes = probe.actor_meshes
    try:
        import wr_animpreview as _AP
        if _AP.ANIM_START_FRAME_DEBUG is not None:
            held = doc._source_bytes
            try:
                if getattr(doc, "pending_tpl_chunks", None):
                    doc._source_bytes = blob
                _AP.pose_actor_meshes(doc)
            finally:
                doc._source_bytes = held
    except Exception:
        pass
    return len(doc.actor_meshes)


def reposition_actor_meshes(doc, snia, moved=None):
    if snia is None:
        return 0
    try:
        inst = snia.matrix16()
    except Exception:
        return 0
    imat = [inst[0], inst[1], inst[2],
            inst[4], inst[5], inst[6],
            inst[8], inst[9], inst[10],
            inst[12], inst[13], inst[14]]
    n = 0
    for am in (getattr(doc, "actor_meshes", None) or []):
        if am.inst_name != snia.name and am.actor != snia.name:
            continue
        if not am.node_mat or not am.local_verts:
            continue
        wm = am.node_mat
        full = _mat_mul(wm, _mat12_to_16(imat))
        am.verts = [_apply_mat(full, x, y, z) for (x, y, z) in am.local_verts]
        am.world_mat = full
        n += 1
        if moved is not None:
            moved.append(am)
    return n


def sync_actor_placements(doc, meshes=None):
    cache = getattr(doc, "_placement_cache", None)
    if cache is None:
        cache = doc._placement_cache = {}
    owners = set()
    for am in (getattr(doc, "actor_meshes", None) or []):
        if am.node_mat and am.local_verts:
            owners.add(am.inst_name or am.actor)
    if not owners:
        return 0
    moved = 0
    seen = {}
    for sn in doc.snias:
        if sn.name not in owners:
            continue
        n = seen.get(sn.name, 0)
        seen[sn.name] = n + 1
        slot = (sn.name, n)
        key = (tuple(round(float(v), 5) for v in sn.pos),
               tuple(round(float(v), 6) for v in (sn.rot or ())),
               round(float(sn.scale), 6))
        if cache.get(slot) == key:
            continue
        if slot in cache:
            moved += reposition_actor_meshes(doc, sn, meshes)
        cache[slot] = key
    return moved


def _mat12_to_16(m):
    return [m[0], m[1], m[2], 0.0,
            m[3], m[4], m[5], 0.0,
            m[6], m[7], m[8], 0.0,
            m[9], m[10], m[11], 1.0]


def snia_forward(snia):
    r = getattr(snia, "rot", None) or EdSnia.IDENTITY
    v = (r[6], r[7], r[8])
    l = math.sqrt(sum(c * c for c in v))
    return tuple(c / l for c in v) if l > 1e-9 else (0.0, 0.0, 1.0)


def snia_heading(snia):
    fx, _fy, fz = snia_forward(snia)
    return math.degrees(math.atan2(fx, fz)) % 360.0


def set_snia_heading(snia, degrees):
    a = math.radians(float(degrees))
    ca, sa = math.cos(a), math.sin(a)
    snia.rot = (ca, 0.0, -sa,
                0.0, 1.0, 0.0,
                sa, 0.0, ca)
    return snia


_EXT_MESH_CACHE = {}


def _item_places_on_ground(sheet):
    v = (sheet or {}).get("isplaceground", (sheet or {}).get("isPlaceGround"))
    if v is None:
        return True
    return str(v).strip().lower() not in ("no", "0", "false", "off")


def _ext_snia_matrix(s, tpl_scale=1.0, lift=0.0):
    r = getattr(s, "rot", None) or EdSnia.IDENTITY
    sc = float(getattr(s, "scale", 1.0) or 1.0) * float(tpl_scale or 1.0)
    px, py, pz = s.pos
    return [r[0] * sc, r[1] * sc, r[2] * sc, 0.0,
            r[3] * sc, r[4] * sc, r[5] * sc, 0.0,
            r[6] * sc, r[7] * sc, r[8] * sc, 0.0,
            px, py + float(lift or 0.0), pz, 1.0]


_HIDDEN_GROUPS = ("geom_debris", "geom_debris_left")


def _ext_visible_nodes(nodes, skins=None):
    import re as _re
    hidden = set()
    for i, nd in enumerate(nodes):
        nm = (nd.get("name") or "")
        if "&h" in nm:
            hidden.add(i)
            continue
        if nm.strip().lower() in _HIDDEN_GROUPS:
            hidden.add(i)
    changed = True
    while changed:
        changed = False
        for i, nd in enumerate(nodes):
            p = nd.get("parent")
            if i not in hidden and p is not None and p in hidden:
                hidden.add(i)
                changed = True

    kids = {}
    for j, c in enumerate(nodes):
        kids.setdefault(c.get("parent"), []).append(j)

    def _subtree(h, cap=40):
        out, stack = [], [h]
        while stack and len(out) < cap:
            k = stack.pop()
            out.append(k)
            stack.extend(reversed(kids.get(k, ())))
        return out

    for i, nd in enumerate(nodes):
        nm = (nd.get("name") or "").lower()
        if "&lod" not in nm or "&mmlod" in nm:
            continue
        members = [j for j in _subtree(i) if nodes[j].get("vert_count")]
        if len(members) < 2:
            continue
        keep = max(members, key=lambda j: nodes[j].get("vert_count") or 0)
        for j in members:
            if j != keep:
                hidden.add(j)

    if skins:
        deforming = False
        selfbound = []
        for i, nd in enumerate(nodes):
            si = nd.get("skin_no")
            if not nd.get("vert_count") or si is None or si >= len(skins):
                continue
            sk = skins[si]
            if any(c > 1 for c in sk.get("per_vertex") or ()):
                if i not in hidden:
                    deforming = True
                continue
            bones = {w[0] for w in (sk.get("weights") or ())}
            nid = nd.get("node_id")
            if len(bones) == 1 and nid is not None and nid in bones:
                selfbound.append(i)
        if deforming:
            hidden.update(selfbound)
    return [i for i in range(len(nodes)) if i not in hidden]


_EXT_TPL_CACHE = {}


EXTERNAL_TPL_FRAME = [None]
HOLD_POSE = [None]


def set_external_tpl_frame(frame):
    if frame is None or (isinstance(frame, str)
                         and frame.strip().lower() in ("auto", "idle", "")):
        EXTERNAL_TPL_FRAME[0] = None
    elif isinstance(frame, str) and frame.strip().lower() == "rest":
        EXTERNAL_TPL_FRAME[0] = "rest"
    else:
        try:
            EXTERNAL_TPL_FRAME[0] = max(0.0, float(frame))
        except (TypeError, ValueError):
            EXTERNAL_TPL_FRAME[0] = None
    _EXT_TPL_CACHE.clear()
    _EXT_MESH_CACHE.clear()


def _class_start_frame(data, cls, sheet=None):
    if not cls:
        return None
    try:
        import wr_runtime as _RT
        import wrtpl as _WT
    except Exception:
        return None
    _c = cls.strip().lower()
    if _c in ("door", "button"):
        _want = "CLOSE" if _c == "door" else "POP"
        for nm, a, b, _d in _WT.sequences(data):
            if nm.strip().upper() == _want:
                return b
    want = _RT.class_start_sequence(cls, sheet)
    if not want:
        return None
    for nm, a, _b, _d in _WT.sequences(data):
        if nm.strip().upper() == want:
            return a
    return None


_EXT_TPL_DATA = {}


def _tpl_own_class(path):
    try:
        st = os.stat(path)
    except OSError:
        return None
    dkey = (path, st.st_mtime, st.st_size)
    data = _EXT_TPL_DATA.get(dkey)
    try:
        import wrtpl as _WT
        if data is None:
            data = _WT.load_tpl_file(path)
            if not data:
                return None
            _EXT_TPL_DATA[dkey] = data
        a = _WT.extract_tpl_actors(data)[0]
        nc = ((_WT.tpl_sheet(a.get("scripts")).get("anim_prop") or {})
              .get("nameclass") or "").strip().strip('"')
        return nc or (a.get("class") or "").strip() or "dynamic"
    except Exception:
        return None


def _ext_template(path, cls="", sheet=None, frame=None):
    try:
        st = os.stat(path)
        try:
            import wr_runtime as _RT1
            _var = _RT1.class_variant(cls, sheet)
        except Exception:
            _var = {"seq": None, "hide": frozenset()}
        _seq = _var.get("seq")
        _hide = frozenset(_var.get("hide") or ())
        try:
            _hide = _hide | frozenset(_RT1.class_hide(cls))
            _hide = _hide | frozenset(_RT1.class_sheet_hide(cls, sheet))
            _emit = frozenset(_RT1.class_emit_nodes(cls))
        except Exception:
            _emit = frozenset()
        key = (path, st.st_mtime, st.st_size, EXTERNAL_TPL_FRAME[0], _seq,
               tuple(sorted(_hide)), tuple(sorted(_emit)), frame)
    except OSError:
        return None
    got = _EXT_TPL_CACHE.get(key)
    if got is not None:
        return got
    try:
        import wrtpl as _WT
    except Exception:
        return None
    dkey = (path, st.st_mtime, st.st_size)
    data = _EXT_TPL_DATA.get(dkey)
    if data is None:
        data = _WT.load_tpl_file(path)
        if not data:
            return None
        if len(_EXT_TPL_DATA) > 24:
            _EXT_TPL_DATA.clear()
        _EXT_TPL_DATA[dkey] = data
    actors = _WT.extract_tpl_actors(data)
    if not actors:
        return None
    a = actors[0]
    names = _WT.tpl_texture_names(data, a["e4_offset"], a["end_offset"])
    sheet = _WT.tpl_sheet(a.get("scripts"))
    scale = _WT.tpl_scale(a.get("scripts"))
    item = sheet.get("item")
    try:
        nodes = _WT.parse_actor_nodes(data, a["lpta_offset"], a["end_offset"])
        show = {(nodes[i].get("name") or "") for i in
                _ext_visible_nodes(nodes, _WT.read_skins(data))}
    except Exception:
        show = None
    want = EXTERNAL_TPL_FRAME[0]
    if frame is not None and (want is None or HOLD_POSE[0] is not None):
        want = frame
    if want is None:
        try:
            want = _class_start_frame(data, cls, sheet)
        except Exception:
            want = None
        if want is None:
            try:
                want = _WT.rest_frame(data)
            except Exception:
                want = 0.0
    elif want == "rest":
        want = None
    try:
        built = build_actor_meshes(data, a, doc=None, base_matrix=None,
                                   tex_count=len(names), frame=want,
                                   hide_names=(_hide - _emit))
    except Exception:
        return None
    origins = {}
    try:
        _posed = _WT.pose_nodes(data, nodes, want) if want is not None else {}
        for _i, _nd in enumerate(nodes):
            if _posed:
                _m = _WT.actor_node_world_matrix_posed(nodes, _i, _posed)
            else:
                _m = _WT.actor_node_world_matrix_skipping(nodes, _i, set())
            origins.setdefault(_nd.get("name") or "", (_m[12], _m[13], _m[14]))
    except Exception:
        pass
    emit_tris = {}
    protos = []
    proto_keys = []
    _occ = {}
    for am in built:
        _nm = am.node or ""
        _occ[_nm] = _occ.get(_nm, -1) + 1
        _okey = (_nm, _occ[_nm])
        if not am.verts or not am.faces:
            continue
        if (am.node or "") in _emit:
            nv = len(am.verts)
            emit_tris[am.node] = [
                (am.verts[f[0]], am.verts[f[1]], am.verts[f[2]])
                for f in am.faces
                if f[0] < nv and f[1] < nv and f[2] < nv]
            continue
        if show is not None and (am.node or "") not in show:
            continue
        tids = {t for t in (am.face_tex_ids or []) if t is not None}
        if am.global_tex_id is not None:
            tids.add(am.global_tex_id)
        if not tids:
            continue
        am.tex_names = names
        am.external = True
        am.item_sheet = item
        protos.append(am)
        proto_keys.append(_okey)
    seq = None
    try:
        seq = _ext_loop_frames(data, a, cls, names, _hide - _emit,
                               set(proto_keys), set(emit_tris))
    except Exception:
        seq = None
    if len(_EXT_TPL_CACHE) > 64:
        _EXT_TPL_CACHE.clear()
    _EXT_TPL_CACHE[key] = (protos, names, scale, item,
                           {"origins": origins, "emit": emit_tris,
                            "seq": seq, "proto_keys": proto_keys})
    return _EXT_TPL_CACHE[key]


LOOP_SEQ_MAX_VERTS = 2000
LOOP_SEQ_MAX_SAMPLES = 60

LOOP_SEQ_STILL = 0.4


def _ext_loop_frames(data, a, cls, names, hide, mesh_nodes, emit_nodes):
    try:
        import wr_runtime as _RT
        import wrtpl as _WT
    except Exception:
        return None
    want = _RT.class_loop_seq(cls)
    if not want:
        return None
    hit = None
    for nm, s0, s1, ms in _WT.sequences(data):
        if nm.strip().upper() == want.upper():
            hit = (s0, s1, ms)
            break
    if hit is None:
        return None
    s0, s1, ms = hit
    f0, f1 = int(math.floor(s0)), int(math.ceil(s1))
    if f1 <= f0 or ms <= 0:
        return None
    verts = {n: [] for n in mesh_nodes}
    emit = {n: [] for n in emit_nodes}
    total = 0
    stride = max(1, int(math.ceil((f1 - f0) / float(LOOP_SEQ_MAX_SAMPLES))))
    fs = list(range(f0, f1 + 1, stride))
    if fs[-1] != f1:
        fs.append(f1)
    for f in fs:
        built = build_actor_meshes(data, a, doc=None, base_matrix=None,
                                   tex_count=len(names), frame=float(f),
                                   hide_names=hide)
        by = {}
        occ = {}
        for m in built:
            nm = m.node or ""
            occ[nm] = occ.get(nm, -1) + 1
            by[(nm, occ[nm])] = m
            by.setdefault(nm, m)
        for n in mesh_nodes:
            m = by.get(n)
            vs = list(m.verts) if m is not None else []
            total += len(vs)
            verts[n].append(vs)
        for n in emit_nodes:
            m = by.get(n)
            if m is None:
                emit[n].append([])
                continue
            nv = len(m.verts)
            emit[n].append([(m.verts[q[0]], m.verts[q[1]], m.verts[q[2]])
                            for q in m.faces
                            if q[0] < nv and q[1] < nv and q[2] < nv])
        if total > LOOP_SEQ_MAX_VERTS * len(fs):
            return None
    return {"dur": ms / 1000.0, "frames": len(fs), "verts": verts,
            "emit": emit}


def tpl_field_problem(s, root=None):
    tpl = (getattr(s, "tpl", "") or "").strip()
    if not tpl:
        return None
    root = root or EXTERNAL_TPL_ROOT[0]
    try:
        import wr_runtime as _RT
        import wr_gamedir as _GD
    except Exception:
        return None
    if root and _GD.find_tpl(root, tpl):
        return None
    base = _RT.class_template(tpl)
    if not base or base == tpl:
        return None
    cls = (getattr(s, "cls", "") or "").strip()
    return ("TPL %r is a CLASS, not a template: there is no %s.tpl. The "
            "variant belongs in Class (%s) with TPL left empty or set to "
            "%r -- the engine opens <TPL>.tpl by its exact name and only "
            "falls back to the class when TPL is blank."
            % (tpl, tpl, ("it says %r now" % cls) if cls else "empty now",
               base))


EXT_PLAY_CACHE = {}


def _play_frames(path, seq):
    try:
        import wr_startanim as SA
        st = os.stat(path)
        key = (path, st.st_mtime, st.st_size, (seq or "").upper())
        if key not in EXT_PLAY_CACHE:
            if len(EXT_PLAY_CACHE) > 12:
                EXT_PLAY_CACHE.clear()
            EXT_PLAY_CACHE[key] = SA.frames(path, seq)
        return EXT_PLAY_CACHE[key]
    except Exception:
        return None


EXT_STARTS = {}


def _play_start(doc, s, path):
    try:
        import wr_startanim as SA
        want = (SA.get(doc).get(s.name) or ("",))[0].upper()
        st = os.stat(path)
        key = (path, st.st_mtime_ns, st.st_size)
        if key not in EXT_STARTS:
            import wr_tplfile as T
            EXT_STARTS[key] = [(q.name.upper(), q.start) for q in T.brief(path).sequences()]
        qs = EXT_STARTS[key]
        return next((q for q in qs if q[0] == want), qs[0])[1] if qs else None
    except Exception:
        return None


def _ext_play(doc, s, path, keep, protos, keys, mat):
    try:
        import wr_startanim as SA
        import numpy as np
        got = _play_frames(path, (SA.get(doc).get(s.name) or (None,))[0])
        if not got:
            return
        m = np.asarray(mat, dtype=float).reshape(4, 4)
        for i, am in enumerate(keep):
            fr = got["verts"].get(tuple(keys[i]) + (len(am.verts),)) if i < len(keys) else None
            if not fr:
                continue
            am.seq_verts = [[tuple(p) for p in (np.asarray(v) @ m[:3, :3] + m[3, :3]).tolist()] for v in fr]
            am.seq_dur = got["dur"]
            am.anim_phase = 0.0
            am.verts = list(am.seq_verts[0])
    except Exception:
        return


def _held(path, keep, keys, mat, frame):
    import numpy as np
    import wr_tplfile as T
    m = T.load(path)
    pts = np.asarray(mat, dtype=float).reshape(4, 4)
    shown, nth, at = m.visible(frame), {}, {}
    for o, v in zip(m.objects, m.posed(m.world(m.pose(frame)))):
        nm = m.names[o["node"]]
        nth[nm] = nth.get(nm, -1) + 1
        at[(nm, nth[nm], len(v))] = (shown[o["node"]], v)
    out = []
    for i, am in enumerate(keep):
        got = at.get(tuple(keys[i]) + (len(am.verts),)) if i < len(keys) else None
        if got is not None:
            if not got[0]:
                continue
            am.verts = [tuple(p) for p in (got[1] @ pts[:3, :3] + pts[3, :3]).tolist()]
        out.append(am)
    return out


def external_tpl_meshes(doc, s):
    root = EXTERNAL_TPL_ROOT[0]
    tpl = (getattr(s, "tpl", "") or "").strip()
    cls_raw = (getattr(s, "cls", "") or "").strip()
    try:
        import wr_runtime as _RT0
    except Exception:
        _RT0 = None
    if not tpl and _RT0 is not None:
        tpl = _RT0.class_template(cls_raw) or ""
    _pv = (getattr(doc, "tpl_preview_src", None) or {}).get(tpl)
    if _pv and os.path.isfile(_pv):
        _own = _tpl_own_class(_pv)
        if cls_raw.lower() != "dynamic":
            cls_raw = _own or cls_raw
        root = root or os.path.dirname(_pv)
    if not root or not tpl:
        return []
    try:
        import wr_gamedir as _GD
    except Exception:
        return []
    path = _pv if (_pv and os.path.isfile(_pv)) else _GD.find_tpl(root, tpl)
    variant_cls = cls_raw or tpl
    if not path and _RT0 is not None:
        base = _RT0.class_template(tpl)
        if base and base != tpl:
            path = _GD.find_tpl(root, base)
            if not cls_raw:
                variant_cls = tpl
    if not path:
        return []
    try:
        _sheet = sheet_sections(getattr(s, "script", "") or "")
    except Exception:
        _sheet = {}
    if not cls_raw and variant_cls == tpl:
        own = _tpl_own_class(path)
        if own:
            variant_cls = own
    got = _ext_template(path, variant_cls, _sheet, HOLD_POSE[0] if HOLD_POSE[0] is not None else
                        _play_start(doc, s, path) if (variant_cls or "").lower() == "dynamic" else None)
    if not got:
        return []
    protos, names, scale, item = got[:4]
    extra = got[4] if len(got) > 4 else {}
    if item is None:
        try:
            import wr_runtime as _RTI
            if _RTI.class_template(variant_cls) == "item":
                item = {}
        except Exception:
            pass
    if item is not None:
        try:
            _own = sheet_sections(getattr(s, "script", "") or "").get("ITEM")
        except Exception:
            _own = None
        if _own:
            item = dict(item)
            item.update(_own)
    lift = 0.0
    if item is not None and _item_places_on_ground(item):
        try:
            lift = float(item.get("height", 0.95))
        except (TypeError, ValueError):
            lift = 0.95
    try:
        import wr_runtime as _RT2
        _own_sheet = sheet_sections(getattr(s, "script", "") or "")
        scale = (scale * _RT2.class_scale(variant_cls)
                 * _RT2.sheet_scale(_own_sheet))
        _swap = _RT2.class_tex_replace(variant_cls, _own_sheet)
    except Exception:
        _swap = {}
    if _swap and names:
        names = [_swap.get((n or "").lower(), n) for n in names]
    mat = _ext_snia_matrix(s, scale, lift)
    if (variant_cls or "").strip().lower().startswith("sfx_water_stream"):
        _src, _d, _fy, _land = water_stream_placement(s, _own_sheet)
        mat = [scale, 0.0, 0.0, 0.0, 0.0, scale, 0.0, 0.0,
               0.0, 0.0, scale, 0.0,
               _land[0], _land[1] + 0.15, _land[2], 1.0]
    cls = variant_cls
    try:
        import wr_runtime as _RT
        phase = _RT.instance_phase(s.name or tpl)
    except Exception:
        _RT, phase = None, 0.0
    keep = []
    for pr in protos:
        am = EdActorMesh(
            pr.actor, pr.node,
            [_apply_mat(mat, x, y, z) for (x, y, z) in pr.verts],
            pr.faces, uv_points=pr.uv_points, face_uvs=pr.face_uvs,
            face_tex_ids=pr.face_tex_ids, global_tex_id=pr.global_tex_id,
            f1_offset=pr.f1_offset, local_verts=pr.local_verts,
            world_mat=(_mat_mul(pr.world_mat, mat) if pr.world_mat else mat))
        am.tex_names = names
        am.item_sheet = item
        am.external = True
        am.inst_name = s.name or tpl
        am.node_script = pr.node_script
        am.billboard = pr.billboard
        if _RT is not None:
            fa = _RT.class_frame_anim(cls, am.node or "")
            if fa is not None:
                am.frame_anim, am.anim_phase = fa, phase
            am.blend_mode = _RT.class_blend(cls, am.node or "")
        keep.append(am)
    _ext_class_effects(doc, s, cls, keep, protos, names, extra, mat,
                       scale, item, _sheet)
    if HOLD_POSE[0] is not None:
        keep = _held(path, keep, (extra or {}).get("proto_keys") or [], mat, HOLD_POSE[0])
    elif (cls or "").strip().lower() == "dynamic":
        _ext_play(doc, s, path, keep, protos, (extra or {}).get("proto_keys") or [], mat)
    if ENEMY_FLOOR["on"] and keep and enemy_stands(cls, _own_sheet):
        _drop_to_floor(doc, s, keep)
    return keep


ENEMY_FLOOR = {"on": False}

ENEMY_NOT_STANDING = ("ai_bird", "ai_amur", "ai_atlas_air", "ai_zevs")


def set_enemy_floor(on):
    ENEMY_FLOOR["on"] = bool(on)
    _EXT_MESH_CACHE.clear()


def enemy_stands(cls, sheet=None):
    c = (cls or "").strip().lower()
    if not c.startswith("ai_"):
        return False
    if c.startswith(ENEMY_NOT_STANDING):
        return False
    ap = (sheet or {}).get("AI_PROP") or {}
    if _sheet_flag(ap.get("isstatue"), False):
        return False
    return True


def _drop_to_floor(doc, s, keep, reach=40.0):
    vs = [v for m in keep for v in (m.verts or ())]
    if not vs:
        return 0.0
    feet = min(v[1] for v in vs)
    fl = floor_below(doc, s.pos)
    if fl is None:
        return 0.0
    dy = fl - feet
    if abs(dy) > reach:
        return 0.0
    for m in keep:
        m.verts = [(v[0], v[1] + dy, v[2]) for v in m.verts]
        if m.world_mat and len(m.world_mat) >= 16:
            wm = list(m.world_mat)
            wm[13] += dy
            m.world_mat = wm
        if getattr(m, "seq_verts", None):
            m.seq_verts = [[(v[0], v[1] + dy, v[2]) for v in fr]
                           for fr in m.seq_verts]
        if getattr(m, "probe_anchor", None):
            a = m.probe_anchor
            m.probe_anchor = (a[0], a[1] + dy, a[2])
    return dy


def _sheet_flag(v, default):
    if v is None:
        return default
    t = str(v).strip().strip('"').lower()
    if t in ("1", "yes", "true", "on"):
        return True
    if t in ("0", "no", "false", "off"):
        return False
    return default


def _sheet_float(sec, key, default):
    try:
        return float(str((sec or {}).get(key, default)).strip()
                     .strip('"').rstrip("fF"))
    except (TypeError, ValueError):
        return default


def _class_fx_scale(cls, sheet):
    c = (cls or "").strip().lower()
    if c.startswith("sfx_water_stream"):
        return _sheet_float(sheet.get("WATER"), "size", 1.0)
    return 1.0


def _fx_carrier(s, mat):
    p = (mat[12], mat[13], mat[14]) if mat else tuple(s.pos)
    am = EdActorMesh(getattr(s, "tpl", "") or "", "(effect)", [p], [])
    am.external = True
    am.inst_name = s.name
    am.no_probe = True
    am.role = "fx_carrier"
    return am


def water_stream_placement(s, sheet=None):
    if sheet is None:
        sheet = sheet_sections(getattr(s, "script", "") or "")
    w = sheet.get("WATER") or {}
    height = _sheet_float(w, "height", 1.0)
    size = _sheet_float(w, "size", 1.0)
    d = snia_forward(s)
    src = tuple(s.pos)
    floor_y = src[1] - height
    try:
        import wr_sfxpreview as _SP
        land = _SP.landing(src, d, 3.0 * size, -10.0, floor_y)
    except Exception:
        land = (src[0], floor_y, src[2])
    return src, d, floor_y, land


def _water_stream_emitter(s, sheet, seed):
    import wr_sfxpreview as _SP
    src, d, floor_y, _land = water_stream_placement(s, sheet)
    size = _sheet_float(sheet.get("WATER"), "size", 1.0)
    return _SP.Emitter(_SP.water_stream(size), pos=src, dir=d,
                       kill_y=floor_y, seed=seed + 7)


def _item_fx(doc, s, keep, item, mat, seed):
    import wr_sfxpreview as _SP
    name = str(item.get("sfxname", "sfx_item") or "sfx_item").strip()
    name = name.strip('"').strip().lower()
    if name != "sfx_item":
        return []
    vs = [v for m in keep for v in (m.verts or ())]
    if not vs:
        return []
    h = max(v[1] for v in vs) - min(v[1] for v in vs)
    p = h * 0.8333333
    pos = (mat[12], mat[13], mat[14])
    e = _SP.Emitter(_SP.item_sparks(p), pos=pos, seed=seed + 3)
    e.name = "item_sparks"
    return [e]


def _ext_class_effects(doc, s, cls, keep, protos, names, extra, mat, scale,
                       item, own_sheet):
    try:
        import wr_runtime as _RT
    except Exception:
        return
    no_tint = (_RT.is_sfx_class(cls)
               or _RT.is_sfx_class(getattr(s, "tpl", "") or "")
               or (item is not None and not _item_places_on_ground(item)))
    for am in keep:
        am.probe_anchor = tuple(s.pos)
        if no_tint:
            am.no_probe = True
    c = (cls or "").strip().lower()
    if c.startswith("sfx_portal"):
        tex = ((own_sheet.get("PORTAL") or {}).get("tex") or "").strip()
        tex = tex.strip('"').strip()
        for am, pr in zip(keep, protos):
            if (am.node or "") != "&ds_view" or not tex:
                continue
            am.portal_tex = tex
            am.uv_warp_local = list(pr.local_verts or ())
    seq = (extra or {}).get("seq")
    phase = 0.0
    if seq and HOLD_POSE[0] is None:
        try:
            phase = _RT.instance_phase(s.name or cls)
        except Exception:
            phase = 0.0
        sv = seq.get("verts") or {}
        pk = (extra or {}).get("proto_keys") or []
        for i, am in enumerate(keep):
            fr = sv.get(pk[i]) if i < len(pk) else None
            if not fr or any(len(v) != len(am.verts) for v in fr):
                continue
            am.seq_verts = [[_apply_mat(mat, *v) for v in vs] for vs in fr]
            am.seq_dur = float(seq["dur"])
            am.anim_phase = phase
            am.verts = list(am.seq_verts[
                int(LOOP_SEQ_STILL * (len(am.seq_verts) - 1))])
    emit = dict((extra or {}).get("emit") or {})
    ems = []
    try:
        import wr_sfxpreview as _SP
    except Exception:
        _SP = None
    seed = sum(ord(ch) for ch in (s.name or "")) * 131
    if c.startswith("sfx_altar") and not c.startswith("sfx_altar_"):
        alt = own_sheet.get("ALTAR") or {}
        if _sheet_flag(alt.get("isnotop"), False):
            emit.pop("emitter_top", None)
        if not _sheet_flag(alt.get("isstartsfx"), True):
            emit = {}
    if emit and _SP is not None:
        try:
            wt = {k: [tuple(_apply_mat(mat, *v) for v in tri) for tri in tris]
                  for k, tris in emit.items()}
            frames = None
            if seq and seq.get("emit") and _RT.class_rebinds_area(cls):
                n = int(seq.get("frames") or 0)
                frames = []
                for i in range(n):
                    tris_i = []
                    for k, per in seq["emit"].items():
                        if i < len(per):
                            tris_i.extend(tuple(_apply_mat(mat, *v)
                                                for v in tri)
                                          for tri in per[i])
                    frames.append(tris_i)
            ems.extend(_SP.emitters_for(
                cls, wt, seed=seed, frames=frames,
                dur=(float(seq["dur"]) if (seq and frames) else 0.0),
                phase=phase, scale=_class_fx_scale(cls, own_sheet)))
            if c.startswith("sfx_fountain"):
                for node, spec in _SP.fountain(1.0).items():
                    if wt.get(node):
                        ems.append(_SP.Emitter(spec, tris=wt[node],
                                               seed=seed + len(ems) * 97))
        except Exception:
            pass
    if c.startswith("sfx_water_stream") and _SP is not None:
        try:
            ems.append(_water_stream_emitter(s, own_sheet, seed))
        except Exception:
            pass
    if item is not None and _SP is not None:
        try:
            ems.extend(_item_fx(doc, s, keep, item, mat, seed))
        except Exception:
            pass
    if ems:
        if not keep:
            keep.append(_fx_carrier(s, mat))
        keep[0].sfx_emitters = (keep[0].sfx_emitters or []) + ems
    spawns = _RT.class_spawns(cls, own_sheet)
    if not spawns:
        return
    origins = (extra or {}).get("origins") or {}
    base_scale = float(getattr(s, "scale", 1.0) or 1.0) * float(scale or 1.0)
    for child, node in spawns:
        if node and node in origins:
            pos = tuple(_apply_mat(mat, *origins[node]))
        else:
            pos = tuple(s.pos)
        proxy = EdSnia((s.name or cls) + "_sfx", tpl=child, cls=child,
                       pos=pos, scale=base_scale, script="",
                       rot=getattr(s, "rot", None))
        try:
            got = external_tpl_meshes(doc, proxy)
        except Exception:
            got = []
        for am in got:
            am.inst_name = s.name
            am.spawned_by = cls
        keep.extend(got)


_LEVEL_FX_CACHE = {}


def _actor_node_origins(doc, actor, meshes):
    data = getattr(doc, "_source_bytes", None)
    if not data or not meshes:
        return {}
    try:
        import wrtpl as _WT
        acts = getattr(doc, "_fx_actor_index", None)
        if acts is None:
            acts = {a["name"]: a for a in _WT.extract_tpl_actors(data)}
            doc._fx_actor_index = acts
        a = acts.get(actor)
        if not a:
            return {}
        nodes = _WT.parse_actor_nodes(data, a["e4_offset"], a["end_offset"])
    except Exception:
        return {}
    ref = None
    for m in meshes:
        if not m.world_mat or len(m.world_mat) < 16:
            continue
        for i, nd in enumerate(nodes):
            if nd.get("name") == m.node:
                ref = (i, m.world_mat)
                break
        if ref:
            break
    if not ref:
        return {}
    try:
        tj = _WT.actor_node_world_matrix(nodes, ref[0])
        M = _mat_mul(_mat_inverse(tj), ref[1])
    except Exception:
        return {}
    out = {}
    for i, nd in enumerate(nodes):
        try:
            w = _mat_mul(_WT.actor_node_world_matrix(nodes, i), M)
        except Exception:
            continue
        out.setdefault(nd.get("name") or "", (w[12], w[13], w[14], w))
    return out


def _world_tris(m):
    vs = m.verts or []
    n = len(vs)
    return [(vs[f[0]], vs[f[1]], vs[f[2]]) for f in (m.faces or ())
            if len(f) >= 3 and f[0] < n and f[1] < n and f[2] < n]


def _axes_of(wm):
    out = []
    for r in range(3):
        v = (wm[r * 4], wm[r * 4 + 1], wm[r * 4 + 2])
        L = math.sqrt(sum(c * c for c in v)) or 1.0
        out.append((v[0] / L, v[1] / L, v[2] / L))
    return out


def _mat_scale_of(wm):
    return math.sqrt(wm[8] * wm[8] + wm[9] * wm[9] + wm[10] * wm[10]) or 1.0


def level_effect_emitters(doc):
    snias = list(getattr(doc, "snias", None) or [])
    meshes = list(getattr(doc, "actor_meshes", None) or [])
    stamp = (id(doc), len(meshes),
             tuple((x.name, x.cls, x.tpl, x.pos) for x in snias
                   if (x.cls or "").lower().startswith(
                       ("sob_tra_altar", "sfx_waterfall", "sob_geyser",
                        "sfx_mirrors"))))
    hit = _LEVEL_FX_CACHE.get(id(doc))
    if hit and hit[0] == stamp:
        return hit[1]
    try:
        import wr_sfxpreview as _SP
        import wr_runtime as _RT
    except Exception:
        return []
    by_actor = {}
    for m in meshes:
        by_actor.setdefault(m.actor, []).append(m)
    out = []
    for sn in snias:
        c = (sn.cls or "").strip().lower()
        ms = by_actor.get(sn.tpl or sn.name) or by_actor.get(sn.name) or []
        if not ms:
            continue
        seed = sum(ord(ch) for ch in (sn.name or "")) * 131
        try:
            phase = _RT.instance_phase(sn.name or c)
        except Exception:
            phase = 0.0
        if c.startswith("sob_tra_altar"):
            for m in ms:
                if (m.node or "").startswith("emitter"):
                    m.fx_hidden = True
                    tris = _world_tris(m)
                    if tris:
                        out.append(_SP.Emitter(
                            _SP.trading_altar(), tris=tris, seed=seed,
                            phase=phase,
                            cs=_axes_of(m.world_mat) if m.world_mat else None))
                    break
        elif c.startswith("sfx_waterfall"):
            n = 0
            for m in ms:
                if (m.node or "").startswith("&h_&nc_area") and n < 9:
                    m.fx_hidden = True
                    tris = _world_tris(m)
                    if tris:
                        out.append(_SP.Emitter(_SP.waterfall_foam(1.0),
                                               tris=tris, seed=seed + n * 17,
                                               phase=phase))
                        n += 1
        elif c.startswith("sfx_mirrors"):
            for k, v in _actor_node_origins(doc, sn.tpl or sn.name, ms).items():
                for pre, size in (("&mask_emitter", 0.21), ("&mirror_emitter", 0.14)):
                    if k.startswith(pre):
                        out.append(_SP.Emitter(_SP.mirror_glow(size), pos=v[:3],
                                               seed=seed + len(pre), phase=phase))
        elif c.startswith("sob_geyser"):
            org = _actor_node_origins(doc, sn.tpl or sn.name, ms)

            def _pref(p):
                for k, v in org.items():
                    if k.startswith(p):
                        return v
                return None
            root = _pref("&effect_root")
            sc = _mat_scale_of(root[3]) if root else 1.0
            er = _SP.GEYSER_ERUPT_SECONDS
            cyc = er + _SP.GEYSER_IDLE_SECONDS
            idle = _pref("&idle_smoke_emitter")
            if idle:
                out.append(_SP.Emitter(_SP.geyser_idle(sc), pos=idle[:3],
                                       dir=(0.0, 1.0, 0.0), seed=seed,
                                       phase=phase, cycle=cyc,
                                       window=(er, cyc)))
            ex = _pref("&expl_smoke_emitter")
            if ex:
                out.append(_SP.Emitter(_SP.geyser_burst(sc), pos=ex[:3],
                                       vel=(0.0, 6.0, 0.0), seed=seed + 5,
                                       phase=phase, cycle=cyc,
                                       window=(0.0, er)))
            for m in ms:
                if (m.node or "").startswith("&expl_glow_emitter"):
                    m.fx_hidden = True
                    tris = _world_tris(m)
                    if tris:
                        out.append(_SP.Emitter(
                            _SP.geyser_glow(sc), tris=tris, seed=seed + 9,
                            phase=phase, cycle=cyc, window=(0.0, er),
                            cs=_axes_of(m.world_mat) if m.world_mat else None))
    _LEVEL_FX_CACHE.clear()
    _LEVEL_FX_CACHE[id(doc)] = (stamp, out)
    return out


EXTERNAL_TPL_SCOPE = ["sfx"]


def set_external_tpl_scope(scope):
    EXTERNAL_TPL_SCOPE[0] = "all" if scope == "all" else "sfx"


def external_tpl_in_scope(s):
    cls = (getattr(s, "cls", "") or "").strip().lower()
    tpl = (getattr(s, "tpl", "") or "").strip().lower()
    key = cls or tpl
    if EXTERNAL_TPL_SCOPE[0] == "all":
        return True
    return key.startswith("sfx_")


PLAYER_PREVIEW = {"on": False, "skin": 0}


def set_player_preview(on=None, skin=None):
    if on is not None:
        PLAYER_PREVIEW["on"] = bool(on)
    if skin is not None:
        try:
            import wr_runtime as _RT
            PLAYER_PREVIEW["skin"] = int(skin) % len(_RT.PLAYER_SKINS)
        except Exception:
            PLAYER_PREVIEW["skin"] = 0
    _EXT_MESH_CACHE.clear()


_FLOOR_CACHE = {}


def floor_below(doc, pos, above=1.0, reach=200.0):
    x, y, z = float(pos[0]), float(pos[1]), float(pos[2])
    key = (id(doc), round(x, 3), round(y, 3), round(z, 3),
           len(getattr(doc, "objects", ()) or ()))
    if key in _FLOOR_CACHE:
        return _FLOOR_CACHE[key]
    top = y + above
    best = None
    for o in (getattr(doc, "objects", None) or ()):
        if getattr(o, "is_domain", False):
            continue
        nm = (getattr(o, "name", "") or "").lower()
        if "&nc" in nm or "&h" in nm:
            continue
        vs = getattr(o, "verts", None)
        fs = getattr(o, "faces", None)
        if not vs or not fs:
            continue
        bb = getattr(o, "_floor_bb", None)
        if bb is None or bb[0] != len(vs):
            xs = [v[0] for v in vs]
            zs = [v[2] for v in vs]
            ys = [v[1] for v in vs]
            bb = (len(vs), min(xs), max(xs), min(zs), max(zs), min(ys),
                  max(ys))
            try:
                o._floor_bb = bb
            except Exception:
                pass
        if not (bb[1] <= x <= bb[2] and bb[3] <= z <= bb[4]):
            continue
        if bb[5] > top or bb[6] < top - reach:
            continue
        for f in fs:
            try:
                a, b, c = vs[f[0]], vs[f[1]], vs[f[2]]
            except (IndexError, TypeError):
                continue
            d = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
            if abs(d) < 1e-12:
                continue
            l1 = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / d
            l2 = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / d
            l3 = 1.0 - l1 - l2
            if l1 < -1e-6 or l2 < -1e-6 or l3 < -1e-6:
                continue
            h = l1 * a[1] + l2 * b[1] + l3 * c[1]
            if h <= top and h >= top - reach and (best is None or h > best):
                best = h
    if len(_FLOOR_CACHE) > 512:
        _FLOOR_CACHE.clear()
    _FLOOR_CACHE[key] = best
    return best


def start_positions(doc):
    return [s for s in (getattr(doc, "snias", None) or ())
            if (s.name or "").lower().startswith("start_pos")]


def player_preview_meshes(doc, skin=None):
    try:
        import wr_runtime as _RT
    except Exception:
        return []
    if skin is None:
        skin = PLAYER_PREVIEW["skin"]
    out = []
    for sp in start_positions(doc):
        proxy = EdSnia((sp.name or "start_pos") + "#player",
                       tpl=_RT.PLAYER_TEMPLATE,
                       cls=_RT.player_skin_class(skin),
                       pos=tuple(sp.pos), scale=1.0, script="",
                       rot=getattr(sp, "rot", None))
        try:
            ms = external_tpl_meshes(doc, proxy)
        except Exception:
            ms = []
        if not ms:
            continue
        low = min(v[1] for m in ms for v in m.verts)
        floor = floor_below(doc, sp.pos)
        target = floor if floor is not None else float(sp.pos[1])
        dy = target - low
        for m in ms:
            m.verts = [(v[0], v[1] + dy, v[2]) for v in m.verts]
            if m.world_mat:
                wm = list(m.world_mat)
                wm[13] += dy
                m.world_mat = wm
            m.inst_name = sp.name
            m.role = "player_preview"
        out.extend(ms)
    return out


def external_meshes(doc, force=False):
    snias = list(getattr(doc, "snias", None) or [])
    try:
        import wr_startanim as SA
        _starts = SA.get(doc)
    except Exception:
        _starts = {}
    stamp = (EXTERNAL_TPL_ROOT[0], EXTERNAL_TPL_SCOPE[0], EXTERNAL_TPL_FRAME[0],
             PLAYER_PREVIEW["on"], PLAYER_PREVIEW["skin"], ENEMY_FLOOR["on"],
             len(getattr(doc, "objects", ()) or ()),
             tuple((s.name, s.tpl, s.cls, s.pos, s.scale, s.rot,
                    getattr(s, "script", ""), _starts.get(s.name)) for s in snias),
             tuple(sorted((getattr(doc, "tpl_preview_src", None) or {}).items())))
    got = _EXT_MESH_CACHE.get(id(doc))
    if got is not None and got[0] == stamp and not force:
        return got[1]
    out = []
    _pv = getattr(doc, "tpl_preview_src", None) or {}
    glob = stamp[:6] + (stamp[6] if ENEMY_FLOOR["on"] else 0,)
    try:
        import wr_runtime as _RTS
        _tpl_of = _RTS.class_template
    except Exception:
        _tpl_of = lambda c: None

    def source(s):
        t = getattr(s, "tpl", "") or ""
        c = getattr(s, "cls", "") or ""
        return tuple(_pv.get(n) for n in (t, t.strip(), _tpl_of(c.strip()) or "", _tpl_of(t.strip()) or ""))
    rows = [(row, source(s)) for s, row in zip(snias, stamp[7])]
    had = getattr(doc, "_ext_parts", None)
    if had is None or had[0] != glob or force:
        had = (glob, {})
    parts = (glob, {})
    nth = {}

    def build(s, row):
        k = nth[row] = nth.get(row, 0) + 1
        ms = had[1].get((row, k))
        if ms is None:
            ms = list(external_tpl_meshes(doc, s))
        parts[1][(row, k)] = ms
        out.extend(ms)

    for s, row in zip(snias, rows):
        if (getattr(s, "tpl", "") or "") in _pv:
            try:
                build(s, row)
            except Exception:
                pass
    if EXTERNAL_TPL_ROOT[0]:
        for s, row in zip(snias, rows):
            if (getattr(s, "tpl", "") or "") in _pv:
                continue
            if not external_tpl_in_scope(s):
                continue
            try:
                build(s, row)
            except Exception:
                continue
        if PLAYER_PREVIEW["on"]:
            try:
                out.extend(player_preview_meshes(doc))
            except Exception:
                pass
    doc._ext_parts = parts
    _EXT_MESH_CACHE.clear()
    _EXT_MESH_CACHE[id(doc)] = (stamp, out)
    return out


TAG_FACE_DEV    = b"\xFE\x00"
TAG_UVBLK_DEV   = b"\x01\x01"


def _chunk_after(data, f1, block_end, tag):
    n = len(data)
    p = f1
    guard = 0
    while p + 6 <= block_end and p + 6 <= n and guard < 100000:
        guard += 1
        end = struct.unpack_from("<I", data, p + 2)[0]
        if end <= p + 6 or end > block_end:
            return None
        if data[p:p + 2] == tag:
            return (p, end)
        p = end
    return None


def dev_face_data(data, f1, block_end):
    blk = _chunk_after(data, f1, block_end, TAG_FACE_DEV)
    if blk is None:
        return None
    fpos, fend = blk
    n = len(data)
    faces, fuvs, ftex = [], [], []
    q = fpos + 10
    cur = None
    guard = 0
    while q + 6 <= fend and guard < 1000000:
        guard += 1
        tag = data[q:q + 2]
        ce = struct.unpack_from("<I", data, q + 2)[0]
        if ce <= q or ce > fend:
            return None
        if tag == b"\xFF\x00":
            if q + 12 <= n:
                cur = struct.unpack_from("<HHH", data, q + 6)
                faces.append(cur)
                fuvs.append((0, 0, 0))
                ftex.append(None)
        elif tag == b"\x00\x01" and cur is not None and q + 10 <= n:
            cnt = struct.unpack_from("<I", data, q + 6)[0]
            if 0 <= cnt <= 64:
                for k in range(cnt):
                    o = q + 10 + k * 10
                    if o + 10 > min(ce, n):
                        break
                    tid = struct.unpack_from("<i", data, o)[0]
                    uv = struct.unpack_from("<HHH", data, o + 4)
                    if ftex[-1] is None and tid >= 0:
                        ftex[-1] = tid
                        fuvs[-1] = uv
                    elif k == 0:
                        fuvs[-1] = uv
        q = ce
    if not faces:
        return None

    pts = []
    blk = _chunk_after(data, f1, block_end, TAG_UVBLK_DEV)
    if blk is not None:
        upos, uend = blk
        p = upos + 6
        guard = 0
        while p + 6 <= uend and guard < 4096:
            guard += 1
            ce = struct.unpack_from("<I", data, p + 2)[0]
            if ce <= p or ce > uend:
                break
            if data[p:p + 2] == TAG_UV_POINTS and not pts:
                cnt = struct.unpack_from("<I", data, p + 6)[0]
                if 0 <= cnt <= 1000000:
                    for i in range(cnt):
                        o = p + 10 + i * 8
                        if o + 8 > min(ce, len(data)):
                            break
                        pts.append(struct.unpack_from("<ff", data, o))
            p = ce
    return faces, fuvs, ftex, pts


ENGINE_LIMITS = {
    "templates": 300,
    "instances": 1000,
    "textures": 1000,
    "domains_per_kind": 100,
    "domain_pieces_per_kind": 99,
    "pieces_per_domain": 19,
    "name_len": 63,
    "object_name_len": 127,
    "object_draw_verts": 5000,
}

ENGINE_LIMIT_NEAR = 0.85


def _domain_kind(name):
    n = (name or "").lower()
    i = n.find("&dom_")
    if i < 0:
        return "other"
    k = ""
    for ch in n[i + 5:]:
        if ch.isalnum():
            k += ch
        else:
            break
    return k or "other"


def _object_draw_verts(o):
    seen = set()
    fu = o.face_uvs or []
    lu = o.lm_face_uvs or []
    for fi, f in enumerate(o.faces or []):
        u = fu[fi] if fi < len(fu) else None
        l = lu[fi] if fi < len(lu) else None
        for k in range(3):
            seen.add((f[k],
                      u[k] if u is not None and k < len(u) else None,
                      l[k] if l is not None and k < len(l) else None))
    return len(seen)


SPLIT_MAX_FACES = 2500
SPLIT_MAX_DRAW = 3200


def needs_engine_split(o):
    return len(o.faces or []) > SPLIT_MAX_FACES or _object_draw_verts(o) > SPLIT_MAX_DRAW


def split_for_engine(doc, o, max_faces=SPLIT_MAX_FACES, max_draw=SPLIT_MAX_DRAW):
    if not needs_engine_split(o):
        return [o]
    V = o.verts
    lo, hi = o.bbox()
    ax = max(range(3), key=lambda k: hi[k] - lo[k])
    order = sorted(range(len(o.faces)),
                   key=lambda i: sum(V[o.faces[i][k]][ax] for k in range(3)))
    ftex = list(o.face_tex_ids or [])
    groups, cur, keys = [], [], set()
    for fi in order:
        f = o.faces[fi]
        new = {(f[k], f[3 + k] if len(f) > 5 else None) for k in range(3)} - keys
        if cur and (len(cur) >= max_faces or len(keys) + len(new) > max_draw):
            groups.append(cur)
            cur, keys = [], set()
            new = {(f[k], f[3 + k] if len(f) > 5 else None) for k in range(3)}
        cur.append(fi)
        keys |= new
    if cur:
        groups.append(cur)
    base = o.name
    pieces = []
    for gi, g in enumerate(groups):
        g.sort()
        vmap, umap, nv, nu, nf, nt = {}, {}, [], [], [], []
        for fi in g:
            f = o.faces[fi]
            vi = []
            for k in range(3):
                if f[k] not in vmap:
                    vmap[f[k]] = len(nv)
                    nv.append(V[f[k]])
                vi.append(vmap[f[k]])
            ui = []
            for k in range(3):
                u = f[3 + k] if len(f) > 5 else 0
                if u not in umap:
                    umap[u] = len(nu)
                    nu.append(o.uv_points[u] if 0 <= u < len(o.uv_points or []) else (0.0, 0.0))
                ui.append(umap[u])
            nf.append(tuple(vi + ui))
            if ftex:
                nt.append(ftex[fi])
        p = EdObject(doc.unique_object_name("%s_%02d" % (base, gi + 1)), nv, nf, nu,
                     tex_id=o.tex_id, fc=o.fc)
        p.face_uvs = [(f[3], f[4], f[5]) for f in nf]
        if nt and len(set(nt)) > 1:
            p.face_tex_ids = nt
        else:
            p.global_tex_id = nt[0] if nt else o.global_tex_id
            if nt:
                p.tex_id = nt[0]
        p.edited = True
        pieces.append(p)
    i = doc.objects.index(o) if o in doc.objects else len(doc.objects)
    if o in doc.objects:
        doc.objects.remove(o)
    doc.objects[i:i] = pieces
    doc.mark_geometry_dirty()
    return pieces


def check_engine_limits(doc):
    L = ENGINE_LIMITS
    out = []

    def count(label, n, lim, why):
        if n > lim:
            out.append(("over", "%s: %d, the engine limit is %d. %s" % (label, n, lim, why)))
        elif n >= int(lim * ENGINE_LIMIT_NEAR):
            out.append(("near", "%s: %d of %d. %s" % (label, n, lim, why)))

    tpls = set()
    for s in doc.snias:
        if s.tpl:
            tpls.add(s.tpl.lower())
    for t in doc.lptas:
        if t.name:
            tpls.add(t.name.lower())
    for a in doc.pending_actors:
        nm = getattr(a, "name", None) or getattr(a, "tpl", None)
        if nm:
            tpls.add(str(nm).lower())
    count("Templates (LPTA)", len(tpls), L["templates"],
          "The game also loads templates for weapons, effects and pickups at run time, so keep well under it. "
          "Past the limit new templates fail to load.")
    count("Instances (SNIA)", len(doc.snias), L["instances"],
          "Projectiles, effects and dropped items take instances from the same pool while playing. "
          "When it is full nothing new can spawn.")
    used_tex = [t for t in doc.textures if t]
    count("Textures", len(used_tex), L["textures"],
          "Weapons, the HUD and effects use the same texture table. Past the limit textures are not loaded.")

    kinds = {}
    for o in doc.objects:
        if o.is_domain:
            kinds.setdefault(_domain_kind(o.name), []).append(o)
    kinds.pop("other", None)
    for k, objs in sorted(kinds.items()):
        label = "Domains &dom_%s" % k
        extra = " This is the visibility cell list (portals between rooms)." if k == "vis" else ""
        count(label, len(objs), L["domains_per_kind"],
              "The engine keeps the first %d of each kind and ignores the rest.%s" % (L["domains_per_kind"], extra))
        pieces = 0
        for o in objs:
            txt = getattr(o, "script", "") or ""
            n = sum(1 for ln in txt.splitlines() if ln.strip().lower().startswith("subdom"))
            pieces += n
            if n > L["pieces_per_domain"]:
                out.append(("over", "Domain '%s': %d extra pieces (subDom), the limit is %d per domain. "
                                    "The rest are ignored." % (o.name, n, L["pieces_per_domain"])))
        if pieces:
            count("Domain pieces &dom_%s" % k, pieces, L["domain_pieces_per_kind"],
                  "Extra pieces past this are ignored.")

    for coll, label, lim in ((doc.snias, "SNIA", L["name_len"]),
                             (doc.objects, "object", L["object_name_len"])):
        for e in coll:
            if len(e.name or "") > lim:
                out.append(("over", "%s name '%s' is %d characters, the engine reads at most %d."
                            % (label, e.name, len(e.name), lim)))
    for s in doc.snias:
        for what, v in (("template", s.tpl), ("class", s.cls)):
            if len(v or "") > L["name_len"]:
                out.append(("over", "SNIA '%s' %s name is %d characters, the engine reads at most %d."
                            % (s.name, what, len(v), L["name_len"])))

    for o in doc.objects:
        if o.is_domain or not o.faces:
            continue
        if len(o.faces) * 3 <= int(L["object_draw_verts"] * ENGINE_LIMIT_NEAR):
            continue
        n = _object_draw_verts(o)
        if n > L["object_draw_verts"]:
            out.append(("over", "Object '%s': %d drawn vertices, the renderer takes at most %d per object. "
                                "The rest of its faces draw wrong. Split it." % (o.name, n, L["object_draw_verts"])))
        elif n >= int(L["object_draw_verts"] * ENGINE_LIMIT_NEAR):
            out.append(("near", "Object '%s': %d of %d drawn vertices." % (o.name, n, L["object_draw_verts"])))
    return out

def count_changed_bytes(old, new):
    try:
        import numpy as np
        n = min(len(old), len(new))
        return int(np.count_nonzero(np.frombuffer(old, np.uint8, n)
                                    != np.frombuffer(new, np.uint8, n)))
    except Exception:
        return sum(1 for a, b in zip(old, new) if a != b)


def _drop_preview_actor_meshes(doc):
    pv = getattr(doc, "tpl_preview_src", None) or {}
    if pv and getattr(doc, "actor_meshes", None):
        doc.actor_meshes = [a for a in doc.actor_meshes if a.actor not in pv]


def load_lg(path, progress=None):
    import gc
    was_on = gc.isenabled()
    gc.disable()
    try:
        doc = _load_lg_impl(path, progress)
    finally:
        if _LGTEX is not None:
            _LGTEX.forget_face_table()
        if was_on:
            gc.enable()
    doc.tpl_preview_src = {}
    try:
        import json
        sc = XF.read_path(path, "tplsrc")
        if sc:
            with open(sc, encoding="utf-8") as fh:
                doc.tpl_preview_src = dict(json.load(fh).get("templates") or {})
    except Exception:
        doc.tpl_preview_src = {}
    _drop_preview_actor_meshes(doc)
    return doc


def save_lg_copy(doc, path, progress=None):
    sp, dirty = doc.source_path, doc.dirty
    try:
        with XF.Hold():
            return save_lg(doc, path, progress)
    finally:
        doc.source_path = sp
        doc.dirty = dirty


def save_lg(doc, path, progress=None):
    try:
        import wr_startanim as SA
        SA.sync(doc)
    except Exception:
        pass
    held = [(s, s.tpl) for s in (getattr(doc, "snias", None) or []) if s.tpl in doc.tpl_renames]
    for s, _t in held:
        s.tpl = doc.tpl_renames[s.tpl]
    import gc
    was_on = gc.isenabled()
    gc.disable()
    try:
        out = _save_lg_impl(doc, path, progress)
    finally:
        if was_on:
            gc.enable()
        for s, t in held:
            s.tpl = t
    pv = getattr(doc, "tpl_preview_src", None) or {}
    try:
        import json
        sc = XF.write_path(path, "tplsrc") if pv else None
        if sc:
            names = {s.tpl for s in (getattr(doc, "snias", None) or [])}
            keep = {k: v for k, v in pv.items() if k in names}
            with open(sc, "w", encoding="utf-8") as fh:
                json.dump({"version": 1, "templates": keep}, fh, indent=1)
        elif not pv:
            XF.clear(path, "tplsrc")
    except Exception:
        pass
    return out


def refresh_actor_meshes(doc):
    import wr_liquid
    n = _refresh_actor_meshes_impl(doc)
    _drop_preview_actor_meshes(doc)
    wr_liquid._ANIM_CACHE.clear()
    wr_liquid.classify_actor_meshes(doc)
    return n


DOMAIN_SHAPES = ("box", "circle", "L shape", "T shape", "ring", "triangle")


def _poly_tris(pts, y, up):
    v = [(x, y, z) for x, z in pts]
    f = []
    for i in range(1, len(pts) - 1):
        f.append((0, i, i + 1) if up else (0, i + 1, i))
    return v, f


def _orient_up():
    v, f, _uv = quad_footprint(0.0, 1.0, 0.0, 1.0, 0.0)
    a, b, c = v[f[0][0]], v[f[0][1]], v[f[0][2]]
    ny = (b[2] - a[2]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[2] - a[2])
    return ny > 0


def _ccw(pts):
    a = 0.0
    for i in range(len(pts)):
        x0, z0 = pts[i]
        x1, z1 = pts[(i + 1) % len(pts)]
        a += x0 * z1 - x1 * z0
    return pts if a > 0 else pts[::-1]


def domain_shape_geom(shape, cx, cz, hs, y):
    import math
    shape = (shape or "box").lower()
    up = _orient_up()
    if shape == "box":
        return quad_footprint(cx - hs, cx + hs, cz - hs, cz + hs, y)
    pieces = []
    if shape == "circle":
        n = 16
        pieces.append([(cx, cz)] + [(cx + hs * math.cos(2 * math.pi * i / n),
                                      cz + hs * math.sin(2 * math.pi * i / n)) for i in range(n + 1)])
        fan = True
    elif shape == "triangle":
        pieces.append([(cx - hs, cz - hs), (cx + hs, cz - hs), (cx, cz + hs)])
        fan = False
    elif shape == "ring":
        n = 16
        r0 = hs * 0.5
        for i in range(n):
            a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
            pieces.append([(cx + r0 * math.cos(a0), cz + r0 * math.sin(a0)),
                           (cx + hs * math.cos(a0), cz + hs * math.sin(a0)),
                           (cx + hs * math.cos(a1), cz + hs * math.sin(a1)),
                           (cx + r0 * math.cos(a1), cz + r0 * math.sin(a1))])
        fan = False
    elif shape == "t shape":
        t = hs / 3.0
        pieces.append([(cx - hs, cz + t), (cx + hs, cz + t), (cx + hs, cz + hs), (cx - hs, cz + hs)])
        pieces.append([(cx - t, cz - hs), (cx + t, cz - hs), (cx + t, cz + t), (cx - t, cz + t)])
        fan = False
    else:
        t = hs / 3.0 * 2.0
        pieces.append([(cx - hs, cz - hs), (cx + hs, cz - hs), (cx + hs, cz - hs + t), (cx - hs, cz - hs + t)])
        pieces.append([(cx - hs, cz - hs + t), (cx - hs + t, cz - hs + t), (cx - hs + t, cz + hs), (cx - hs, cz + hs)])
        fan = False
    v, f = [], []
    for pc in pieces:
        if not fan:
            pc = _ccw(pc)
        pv, pf = _poly_tris(pc, y, up)
        base = len(v)
        v.extend(pv)
        f.extend((a + base, b + base, c + base) for a, b, c in pf)
    lo_x = min(p[0] for p in v); lo_z = min(p[2] for p in v)
    span = max(1e-6, 2 * hs)
    uv = [((p[0] - lo_x) / span, (p[2] - lo_z) / span) for p in v]
    return v, f, uv
