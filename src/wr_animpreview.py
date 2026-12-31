
import math


class PreviewUnavailable(Exception):
    pass


def _mat_mul12(a, b):
    out = [0.0] * 12
    for r in range(3):
        for c in range(3):
            out[r * 3 + c] = (a[r * 3] * b[c]
                              + a[r * 3 + 1] * b[3 + c]
                              + a[r * 3 + 2] * b[6 + c])
    for c in range(3):
        out[9 + c] = (a[9] * b[c] + a[10] * b[3 + c]
                      + a[11] * b[6 + c] + b[9 + c])
    return out


def _mat12_to_gl(m):
    return [m[0], m[1], m[2], 0.0,
            m[3], m[4], m[5], 0.0,
            m[6], m[7], m[8], 0.0,
            m[9], m[10], m[11], 1.0]


def placement_of(doc, actor_name):
    ident = [1.0, 0, 0, 0, 1.0, 0, 0, 0, 1.0, 0, 0, 0]
    for am in (getattr(doc, "actor_meshes", None) or []):
        if am.actor != actor_name:
            continue
        want = am.inst_name or am.actor
        for sn in (getattr(doc, "snias", None) or []):
            if sn.name != want:
                continue
            try:
                m = sn.matrix16()
            except Exception:
                return ident
            return [m[0], m[1], m[2], m[4], m[5], m[6],
                    m[8], m[9], m[10], m[12], m[13], m[14]]
        break
    return ident


def template_span(doc, actor_name):
    src = getattr(doc, "_source_bytes", None)
    if not src:
        return None, None
    try:
        import wr_keyframe as KF
    except Exception:
        return None, None
    for nm, _cls, s, e in KF.template_blocks(src):
        if nm == actor_name:
            return s, e
    return None, None


def build_objects(doc, actor_name):
    objs, metas = [], []
    for am in (getattr(doc, "actor_meshes", None) or []):
        if am.actor != actor_name:
            continue
        verts = list(am.local_verts or [])
        if not verts or not am.faces:
            continue
        ft = am.face_tex_ids or []
        faces = []
        for i, f in enumerate(am.faces):
            t = ft[i] if i < len(ft) else None
            if t is None:
                t = am.global_tex_id
            faces.append((f[0], f[1], f[2],
                          t if isinstance(t, int) and t >= 0 else -1))
        fuv = list(am.face_uvs or [])
        if len(fuv) != len(faces):
            fuv = []
            for f in am.faces:
                fuv.append((f[3], f[4], f[5]) if len(f) >= 6 else (0, 0, 0))
        unlit = "&ln" in am.shown_node.lower()
        lm_name = getattr(am, "lm_tex_name", "") or ""
        lm_fuv = list(am.lm_face_uvs or [])
        lm_pool = list(am.lm_uv_points or [])
        if unlit or not lm_name or len(lm_fuv) != len(faces) or not lm_pool:
            lm_name, lm_fuv, lm_pool = "", [], []
        objs.append({
            "name": am.node or "",
            "verts": verts,
            "rest_mat": list(am.node_mat) if am.node_mat else None,
            "faces": faces,
            "face_uvs": fuv,
            "uv_points": list(am.uv_points or []),
            "global_tex_id": (am.global_tex_id
                              if isinstance(am.global_tex_id, int) else None),
            "lm_tex": lm_name,
            "lm_uv_points": lm_pool,
            "lm_face_uvs": lm_fuv,
        })
        metas.append(am)
    return objs, metas


class ActorPreview:

    def __init__(self, doc, actor_name):
        self.doc = doc
        self.actor = actor_name
        self.anim = None
        self.renderer = None
        self.objects = []
        self.meshes = []
        self.placement = placement_of(doc, actor_name)
        self._gl_placement = _mat12_to_gl(self.placement)

        src = getattr(doc, "_source_bytes", None)
        if not src:
            raise PreviewUnavailable(
                "this level was not loaded from a file, so there is no "
                "template data to animate")
        s, e = template_span(doc, actor_name)
        if s is None:
            raise PreviewUnavailable(
                "no template block called %r in this level" % actor_name)
        try:
            import wranim
        except Exception as ex:
            raise PreviewUnavailable("wranim is unavailable (%s)" % ex)
        try:
            self.anim = wranim.TplAnimation(src, (s, e))
        except Exception as ex:
            raise PreviewUnavailable("could not read the animation (%s)" % ex)
        if not self.anim.has_animation:
            raise PreviewUnavailable(
                "%s carries no animation track - its E8 02 list is empty, so "
                "there is nothing to play" % actor_name)

        self.objects, self.meshes = build_objects(doc, actor_name)
        if not self.objects:
            raise PreviewUnavailable(
                "%s has no drawable geometry in this level" % actor_name)
        self._rest = [list(o["verts"]) for o in self.objects]
        self._stored = [list(am.verts) for am in self.meshes]


    @property
    def frame_min(self):
        return float(self.anim.frame_min)

    @property
    def frame_max(self):
        return float(self.anim.frame_max)

    def sequences(self):
        out = []
        for s in (self.anim.sequences or []):
            a, b = float(s.get("start", 0.0)), float(s.get("end", 0.0))
            if a == b:
                continue
            out.append((s["name"], min(a, b), max(a, b)))
        return out

    def sequence_info(self, name=None):
        out = []
        for s in (self.anim.sequences or []):
            a, b = float(s.get("start", 0.0)), float(s.get("end", 0.0))
            if a == b:
                continue
            q = dict(s)
            q["lo"], q["hi"] = min(a, b), max(a, b)
            q.setdefault("reverse", b < a)
            if not q.get("fps"):
                import wranim as _WA
                q["fps"] = _WA.sequence_fps(s)
            out.append(q)
        if name is None:
            return out
        for q in out:
            if q["name"] == name:
                return q
        return None

    def track_fps(self):
        qs = [q for q in self.sequence_info() if q.get("fps")]
        if not qs:
            return None
        rates = set(round(q["fps"], 2) for q in qs)
        if len(rates) == 1:
            return qs[0]["fps"]
        return max(qs, key=lambda q: q.get("span", 0.0))["fps"]

    def summary(self):
        n_skin = len(getattr(self.anim, "node_to_skin", {}) or {})
        return ("%d nodes, %d animated, %d skinned, frames %.0f..%.0f"
                % (len(self.anim.nodes), len(self.anim.keys), n_skin,
                   self.frame_min, self.frame_max))


    def attach_gl(self):
        if self.renderer is not None:
            return True
        try:
            import wrglanim
            self.renderer = wrglanim.GLAnimRenderer(self.anim, self.objects)
            return True
        except Exception:
            self.renderer = None
            return False

    def set_frame(self, frame):
        f = max(self.frame_min, min(self.frame_max, float(frame)))
        self.frame = f
        if self.renderer is not None:
            self.renderer.set_frame(f)
        return f

    @property
    def has_lightmap(self):
        r = self.renderer
        return bool(r is not None and getattr(r, "has_lightmap", False))

    def lightmap_names(self):
        return sorted({o["lm_tex"] for o in self.objects if o.get("lm_tex")})

    def draw(self, loaded_textures, lighting=False, wire_rgb=None,
             lm_textures=None, lm_multiply=True):
        if self.renderer is None:
            return False
        from OpenGL import GL
        GL.glMatrixMode(GL.GL_MODELVIEW)
        GL.glPushMatrix()
        GL.glMultMatrixf(self._gl_placement)
        try:
            if lm_textures and not lm_multiply:
                self.renderer.draw_lightmap(lm_textures, multiply=False)
            else:
                self.renderer.draw_solid(loaded_textures, lighting)
                if lm_textures:
                    self.renderer.draw_lightmap(lm_textures, multiply=True)
            if wire_rgb is not None:
                self.renderer.draw_wire(wire_rgb)
        finally:
            GL.glPopMatrix()
        return True


    def posed_world(self, frame):
        f = max(self.frame_min, min(self.frame_max, float(frame)))
        p = self.placement
        out = []
        for i, o in enumerate(self.objects):
            try:
                posed = self.anim.animate_object(o["name"], self._rest[i], f,
                                                 rest_mat=o.get("rest_mat"))
            except Exception:
                posed = self._rest[i]
            wv = [(x * p[0] + y * p[3] + z * p[6] + p[9],
                   x * p[1] + y * p[4] + z * p[7] + p[10],
                   x * p[2] + y * p[5] + z * p[8] + p[11])
                  for (x, y, z) in posed]
            out.append((self.meshes[i], wv))
        return out

    def restore(self):
        for i, am in enumerate(self.meshes):
            if i < len(self._stored):
                am.verts = list(self._stored[i])


ANIM_START_FRAME_DEBUG = 0.0

POSE_EPSILON = 0.05


def frame_span(fmin, fmax):
    return int(round(abs(float(fmax) - float(fmin))))


def rest_frame(cls, seqs, default=0.0):
    c = (cls or "").strip().lower()
    by = {(q.get("name") or "").strip().upper(): q for q in (seqs or [])}
    if c == "door":
        q = by.get("CLOSE")
        if q:
            return float(q["end"])
        q = by.get("OPEN")
        if q:
            return float(q["start"])
    elif c == "button":
        q = by.get("POP")
        if q:
            return float(q["end"])
        q = by.get("PUSH")
        if q:
            return float(q["start"])
    if seqs:
        return float(seqs[0]["start"])
    return default


def actor_classes(doc):
    out = {}
    for sn in getattr(doc, "snias", None) or ():
        c = getattr(sn, "cls", "") or ""
        for k in (getattr(sn, "tpl", None), getattr(sn, "name", None)):
            if k and k not in out:
                out[k] = c
    return out


def pose_actor_meshes(doc, frame=None):
    per_class = frame is None and ANIM_START_FRAME_DEBUG is not None
    if frame is None:
        frame = ANIM_START_FRAME_DEBUG
    src = getattr(doc, "_source_bytes", None)
    if not src or not getattr(doc, "actor_meshes", None):
        return 0
    by_actor = {}
    for am in doc.actor_meshes:
        by_actor.setdefault(am.actor, []).append(am)
    moved = 0
    classes = actor_classes(doc) if per_class else {}
    seq_info = actor_sequences(doc) if per_class else {}
    for nm, _n, _seqs in animated_actors(doc):
        ams = by_actor.get(nm)
        if not ams:
            continue
        f = frame
        if per_class:
            f = rest_frame(classes.get(nm, ""), seq_info.get(nm), frame)
        try:
            pv = ActorPreview(doc, nm)
            posed = pv.posed_world(f)
        except Exception:
            continue
        if not posed:
            continue
        for mesh, wv in posed:
            am = mesh if mesh in ams else None
            if am is None:
                node = getattr(mesh, "node", None)
                am = next((x for x in ams if x.node == node), None)
            if am is None or not wv or len(wv) != len(am.verts):
                continue
            if getattr(am, "edited", False):
                continue
            if any(abs(a[i] - b[i]) > POSE_EPSILON
                   for a, b in zip(am.verts, wv) for i in range(3)):
                am.verts = [tuple(v) for v in wv]
                moved += 1
    return moved


def actor_sequences(doc):
    src = getattr(doc, "_source_bytes", None)
    if not src:
        return {}
    try:
        import wr_keyframe as KF
        import wranim
    except Exception:
        return {}
    out = {}
    for nm, _cls, s, e in KF.template_blocks(src):
        try:
            out[nm] = wranim.parse_sequences(src, (s, e))
        except Exception:
            pass
    return out


def animated_actors(doc):
    src = getattr(doc, "_source_bytes", None)
    if not src:
        return []
    try:
        import wr_keyframe as KF
        import wranim
    except Exception:
        return []
    out = []
    for nm, _cls, s, e in KF.template_blocks(src):
        try:
            hit = wranim._find_top_chunk(src, wranim.TAG_ANIM_TRACK, (s, e))
            if not hit or wranim._u32(src, hit[0] + 6) == 0:
                continue
            seqs = [q["name"] for q in wranim.parse_sequences(src, (s, e))]
            keys = wranim.parse_anim_track(src, (s, e))
            fmax = max((k["frame_max"] for k in keys), default=0.0)
            fmin = min((k["frame_min"] for k in keys), default=0.0)
            if fmax <= fmin:
                continue
            out.append((nm, int(round(fmax - fmin)), seqs))
        except Exception:
            continue
    return out


def autoplay_of(script):
    start, cycle = 1, 1
    sec = None
    for raw in (script or "").splitlines():
        line = raw.strip()
        if not line or line.startswith(";"):
            continue
        if line.startswith("["):
            sec = line.strip("[]").strip().upper()
            continue
        if sec != "DYNAMIC" or "=" not in line:
            continue
        k, _, v = line.partition("=")
        k = k.strip().lower()
        v = v.strip().strip('"').strip()
        try:
            n = int(float(v))
        except ValueError:
            continue
        if k == "isstartanim":
            start = n
        elif k == "iscycleanim":
            cycle = n
    if not start:
        return "wait"
    return "loop" if cycle else "once"


def self_playing_actors(doc):
    try:
        import wr_runtime as RT
    except Exception:
        RT = None
    by_actor = {}
    for s in (getattr(doc, "snias", None) or []):
        nm = (s.tpl or s.name or "").strip()
        if nm:
            by_actor.setdefault(nm, s)
    out = []
    for nm, _n, _seqs in animated_actors(doc):
        sn = by_actor.get(nm)
        cls = (getattr(sn, "cls", "") or "").lower()
        script = getattr(sn, "script", "") or ""
        if not script and sn is None:
            continue
        freeze = getattr(RT, "FREEZE_CLASSES", ()) if RT else ()
        if cls and cls not in freeze and cls != "dynamic":
            continue
        if autoplay_of(script) == "loop":
            out.append(nm)
    return out


class LevelPreview:

    def __init__(self, doc, names=None, only_self_playing=False):
        self.doc = doc
        self.previews = []
        self.failed = []
        want = names
        if want is None:
            want = (self_playing_actors(doc) if only_self_playing
                    else [nm for nm, _n, _s in animated_actors(doc)])
        for nm in want:
            try:
                self.previews.append(ActorPreview(doc, nm))
            except Exception as ex:
                self.failed.append((nm, str(ex)))
        self.frame = 0.0
        self.elapsed = 0.0
        self._fps = {}
        for p in self.previews:
            try:
                self._fps[id(p)] = p.track_fps() or 30.0
            except Exception:
                self._fps[id(p)] = 30.0

    def __len__(self):
        return len(self.previews)

    @property
    def names(self):
        return [p.actor for p in self.previews]

    @property
    def meshes(self):
        return [m for p in self.previews for m in p.meshes]

    @property
    def actor(self):
        return "%d actors" % len(self.previews)

    @property
    def frame_min(self):
        return 0.0

    @property
    def frame_max(self):
        return max((p.frame_max - p.frame_min for p in self.previews),
                   default=1.0)

    def sequences(self):
        return []

    def attach_gl(self):
        ok = True
        for p in self.previews:
            try:
                ok = bool(p.attach_gl()) and ok
            except Exception:
                ok = False
        return ok

    def step(self, dt, fps=None):
        self.elapsed += dt
        for p in self.previews:
            r = fps if fps else (self._fps.get(id(p)) or 30.0)
            lo, hi = p.frame_min, p.frame_max
            span = max(1e-6, hi - lo)
            p.set_frame(lo + ((self.elapsed * r) % span))
        self.frame = self.elapsed * (fps or 30.0)
        return self.frame

    def set_frame(self, frame):
        self.frame = float(frame)
        self.elapsed = self.frame / 30.0
        for p in self.previews:
            lo, hi = p.frame_min, p.frame_max
            span = max(1e-6, hi - lo)
            p.set_frame(lo + (self.frame % span))
        return self.frame

    def restore(self):
        for p in self.previews:
            try:
                p.restore()
            except Exception:
                pass

    def summary(self):
        n = len(self.previews)
        s = "%d actor%s" % (n, "" if n == 1 else "s")
        if self.failed:
            s += ", %d could not be loaded" % len(self.failed)
        return s
