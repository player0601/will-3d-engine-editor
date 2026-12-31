
import math

SKY_FLAGS = "&ln_&lt_&nc_&ds"
SKY_FC = 9


SKY_HEIGHT_RATIO = 0.90
SKY_RADIUS_RATIO = 2.3


def build_sky_dome(name="NEBO", radius=1000.0, height=None, centre=(0, 0, 0),
                   segments=16, rings=6, horizon_drop=0.12):
    segments = max(3, int(segments))
    rings = max(2, int(rings))
    radius = float(radius)
    height = float(radius * SKY_HEIGHT_RATIO if height is None else height)
    cx, cy, cz = centre
    cols = segments + 1

    verts = []
    uvs = []
    for r in range(rings):
        f = r / float(rings)
        y = math.sin(f * math.pi * 0.5)
        rad = math.cos(f * math.pi * 0.5)
        for sg in range(cols):
            a = 2.0 * math.pi * (sg % segments) / float(segments)
            verts.append((cx + math.cos(a) * radius * rad,
                          cy + y * height - horizon_drop * height,
                          cz + math.sin(a) * radius * rad))
            uvs.append((sg / float(segments), 1.0 - f))
    verts.append((cx, cy + height - horizon_drop * height, cz))
    uvs.append((0.5, 0.0))
    top = len(verts) - 1

    faces = []
    face_uvs = []

    def _tri(a, b, c):
        faces.append((a, b, c, a, b, c))
        face_uvs.append((a, b, c))

    for r in range(rings - 1):
        for sg in range(segments):
            a = r * cols + sg
            b = r * cols + sg + 1
            c = (r + 1) * cols + sg + 1
            d = (r + 1) * cols + sg
            _tri(a, b, c)
            _tri(a, c, d)
    for sg in range(segments):
        a = (rings - 1) * cols + sg
        b = (rings - 1) * cols + sg + 1
        _tri(a, b, top)
    return verts, faces, uvs, face_uvs


def sky_name(stem="NEBO"):
    return "%s_%s" % (stem, SKY_FLAGS)


def level_extent(doc):
    lo = [1e18] * 3
    hi = [-1e18] * 3
    seen = False
    for o in (getattr(doc, "objects", None) or []):
        n = (getattr(o, "name", "") or "").lower()
        if getattr(o, "is_domain", False) or not getattr(o, "verts", None):
            continue
        if "&ln" in n or "nebo" in n or "sky" in n:
            continue
        for v in o.verts:
            seen = True
            for i in range(3):
                lo[i] = min(lo[i], v[i])
                hi[i] = max(hi[i], v[i])
    if not seen:
        return (0.0, 0.0, 0.0), 300.0
    centre = tuple((lo[i] + hi[i]) * 0.5 for i in range(3))
    span = max(hi[0] - lo[0], hi[2] - lo[2], 1.0)
    return (centre[0], lo[1], centre[2]), span * 0.5 * SKY_RADIUS_RATIO


def add_sky(doc, tex="sky", stem="NEBO", radius=None, height=None,
            segments=16, rings=6):
    import wr_lgedit_core as core
    centre, rad = level_extent(doc)
    radius = float(rad if radius is None else radius)
    verts, faces, uvs, fuvs = build_sky_dome(
        name=stem, radius=radius, height=height, centre=centre,
        segments=segments, rings=rings)
    o = core.EdObject(doc.unique_object_name(sky_name(stem)),
                      verts, faces, tex_id=doc.tex_id(tex), fc=SKY_FC,
                      collide=False)
    o.uv_points = uvs
    o.face_uvs = fuvs
    o.faces = faces
    doc.objects.append(o)
    doc.mark_geometry_dirty()
    return o


SKY_KEYS = ("nebo", "sky", "heaven", "gory", "oblak")


def is_sky_texture(name):
    n = (name or "").lower()
    return any(k in n for k in SKY_KEYS)


def sky_textures(doc):
    return [n for n in (getattr(doc, "textures", None) or [])
            if is_sky_texture(n)]


CATALOGUE = [
    {
        "key": "sky_dome",
        "label": "NEBO - sky dome",
        "summary": "A panoramic sky around the whole level.",
        "detail": (
            "A dome around the level, sized to it, drawn from the inside.\n\n"
            "Named NEBO_&ln_&lt_&nc_&ds: unlit, no collision, double-sided - "
            "without those it bakes into the lightmap, shadows the level, or "
            "blocks the player.\n\n"
            "Needs a 2:1 .pct - u wraps once around the horizon, v runs "
            "horizon to zenith. Search 'sky' in the Textures tab for the "
            "game's own."),
        "add": add_sky,
        "tex_hint": "a 2:1 .pct from the game - search 'sky' in Textures",
        "needs_tex": True,
    },
]


def find(key):
    for e in CATALOGUE:
        if e["key"] == key:
            return e
    return None
