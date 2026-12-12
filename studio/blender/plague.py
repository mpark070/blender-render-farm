"""'Plague burial, London 1665': a clay-diorama street, a cutaway house and a churchyard with the plague pit shown in
cross-section. Twelve shots, each timed to one line of narration (the studio adds voice, captions and sound).

Everything is built from primitives in this file: no downloaded models.
Run: blender -b -P studio/blender/plague.py -- --out renders --start 1 --end 1900 [--samples 16] [--res 1080]
Fixed seed: every machine builds the identical scene, so frame ranges can render in parallel.
"""
import math
import random
import sys

import bpy
from mathutils import Euler, Vector

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
opt = {args[i].lstrip("-"): args[i + 1] for i in range(0, len(args) - 1, 2)}
OUT, START, END = opt.get("out", "renders"), int(opt.get("start", 1)), int(opt.get("end", 1))
SAMPLES, RES = int(opt.get("samples", 16)), int(opt.get("res", 1080))
FPS = 30

# ---- Timeline: seconds per shot = its narration line + 0.6 s (the studio's lead and tail). ----
DUR = [("hook", 9.05), ("search", 6.85), ("door", 8.56), ("watch", 5.79), ("wrap", 3.92), ("dusk", 6.53), ("cart", 4.99), ("window", 4.64), ("pit", 6.17), ("air", 6.95), ("open", 5.38), ("end", 4.91)]
T0, LEN = {}, {}
_f = 1
for _k, _s in DUR:
    T0[_k], LEN[_k] = _f, round(_s * FPS)
    _f += LEN[_k]
LENGTH = _f - 1


def F(shot, s=0.0):
    """Frame at s seconds into a shot (negative s counts back from its end)."""
    return T0[shot] + round((s if s >= 0 else LEN[shot] / FPS + s) * FPS)


def LAST(shot):
    return T0[shot] + LEN[shot] - 1


random.seed(11)
bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene
scn.render.engine = "CYCLES"
scn.cycles.device = "CPU"
scn.cycles.samples = SAMPLES
scn.cycles.use_denoising = True
scn.cycles.max_bounces, scn.cycles.diffuse_bounces, scn.cycles.glossy_bounces = 6, 3, 2
scn.cycles.transparent_max_bounces = 8
scn.render.use_persistent_data = True
scn.render.use_motion_blur = True
scn.render.motion_blur_shutter = 0.5
try:
    scn.render.motion_blur_position = "START"  # a cut never smears into the next shot's first frame
except AttributeError:
    scn.cycles.motion_blur_position = "START"
scn.render.fps = FPS
scn.render.resolution_x, scn.render.resolution_y = RES, RES * 16 // 9
scn.frame_start, scn.frame_end = START, END
scn.render.image_settings.file_format = "PNG"
scn.render.filepath = OUT.rstrip("/") + "/f_"
scn.view_settings.view_transform = "AgX"
scn.view_settings.look = "AgX - Punchy"
PREF = bpy.context.preferences.edit


# ---------------------------------------------------------------------------------------------------------------
# Helpers: clay materials, primitives, keyframes
# ---------------------------------------------------------------------------------------------------------------
_mats = {}


def mat(name, color, rough=0.62, metal=0.0, emit=0.0, sss=0.1, bump=0.15, alpha=1.0):
    if name in _mats:
        return _mats[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Specular IOR Level"].default_value = 0.3
    b.inputs["Subsurface Weight"].default_value = sss
    b.inputs["Subsurface Scale"].default_value = 0.02
    if emit:
        b.inputs["Emission Color"].default_value = (*color, 1)
        b.inputs["Emission Strength"].default_value = emit
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
    if bump:  # a fine, fingerprint-like unevenness: the clay look
        tc, nz, bp = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeTexNoise"), nt.nodes.new("ShaderNodeBump")
        nz.inputs["Scale"].default_value, nz.inputs["Detail"].default_value = 14, 6
        bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = bump, 0.01
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    _mats[name] = m
    return m


def bsdf(m):
    return m.node_tree.nodes["Principled BSDF"]


def empty(name, loc=(0, 0, 0), parent=None, rot=(0, 0, 0)):
    o = bpy.data.objects.new(name, None)
    scn.collection.objects.link(o)
    o.parent, o.location, o.rotation_euler = parent, loc, rot
    return o


def add(kind, m, loc=(0, 0, 0), scale=(1, 1, 1), rot=(0, 0, 0), parent=None, smooth=True, bevel=0.0, name=None, **kw):
    getattr(bpy.ops.mesh, f"primitive_{kind}_add")(location=(0, 0, 0), **kw)
    o = bpy.context.active_object
    if name:
        o.name = name
    o.parent = parent
    o.scale, o.rotation_euler, o.location = scale, rot, loc
    if m:
        o.data.materials.append(m)
    for p in o.data.polygons:
        p.use_smooth = smooth
    if bevel:
        md = o.modifiers.new("bevel", "BEVEL")
        md.width, md.segments, md.limit_method = bevel, 2, "ANGLE"
    return o


def box(m, center, size, parent=None, rot=(0, 0, 0), bevel=0.02, name=None):
    return add("cube", m, center, (size[0] / 2, size[1] / 2, size[2] / 2), rot, parent, smooth=False, bevel=bevel, name=name)


def span(m, x0, x1, y0, y1, z0, z1, **kw):
    return box(m, ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), (x1 - x0, y1 - y0, z1 - z0), **kw)


def key(owner, attr, frame, value, interp="BEZIER"):
    setattr(owner, attr, value)
    owner.keyframe_insert(attr, frame=frame)
    # The preference for new keys is ignored in background mode, so set each key's interpolation directly.
    idd = owner.id_data
    path = attr if isinstance(owner, bpy.types.ID) else owner.path_from_id(attr)
    for fc in idd.animation_data.action.fcurves:
        if fc.data_path == path:
            for kp in fc.keyframe_points:
                if abs(kp.co.x - frame) < 0.5:
                    kp.interpolation = interp


def text(body, m, loc, size, rot=(math.pi / 2, 0, 0), parent=None):
    cu = bpy.data.curves.new("text", "FONT")
    cu.body, cu.size, cu.align_x, cu.align_y, cu.extrude = body, size, "CENTER", "CENTER", 0.004
    o = bpy.data.objects.new("text", cu)
    scn.collection.objects.link(o)
    o.data.materials.append(m)
    o.parent, o.location, o.rotation_euler = parent, loc, rot
    return o


def light(kind, loc, energy, color=(1, 0.75, 0.45), size=0.1, parent=None):
    lt = bpy.data.lights.new("l", kind)
    lt.energy, lt.color, lt.shadow_soft_size = energy, color, size
    o = bpy.data.objects.new("l", lt)
    scn.collection.objects.link(o)
    o.parent, o.location = parent, loc
    return o


def flicker(lt, base, frames, flames=()):
    """Firelight: energy and flame size wander a little every few frames."""
    for f in range(frames[0], frames[1] + 1, 3):
        k = random.uniform(0.75, 1.15)
        key(lt.data, "energy", f, base * k)
        for fl in flames:
            key(fl, "scale", f, Vector(fl["s0"]) * random.uniform(0.85, 1.12))


# ---------------------------------------------------------------------------------------------------------------
# Palette
# ---------------------------------------------------------------------------------------------------------------
TIMBER = mat("timber", (0.17, 0.1, 0.06))
WOOD = mat("wood", (0.42, 0.26, 0.14))
OAK = mat("oak", (0.55, 0.36, 0.2))
ROOFS = [mat("roof_red", (0.47, 0.2, 0.13)), mat("roof_brown", (0.36, 0.22, 0.15)), mat("roof_slate", (0.27, 0.28, 0.31))]
PLASTER = [mat(f"plaster{i}", c) for i, c in enumerate([(0.9, 0.84, 0.7), (0.86, 0.72, 0.48), (0.87, 0.7, 0.63),
                                                         (0.92, 0.9, 0.84), (0.74, 0.77, 0.66)])]
GLASS = mat("glass_dark", (0.05, 0.07, 0.09), rough=0.25, bump=0)
GLOW = mat("window_glow", (1.0, 0.62, 0.28), bump=0)
bsdf(GLOW).inputs["Emission Color"].default_value = (1.0, 0.62, 0.28, 1)  # strength follows the time of day
STONE = mat("stone", (0.6, 0.58, 0.53))
GRAVE = mat("gravestone", (0.55, 0.55, 0.52))
PAINT = mat("red_paint", (0.62, 0.04, 0.03), rough=0.4, bump=0.05)
PAPER = mat("paper", (0.93, 0.89, 0.78), bump=0.05)
INK = mat("ink", (0.05, 0.04, 0.03), bump=0)
LINEN = mat("linen", (0.9, 0.87, 0.8), sss=0.2)
WOOL = mat("wool_blanket", (0.5, 0.2, 0.14))
ROPE = mat("rope", (0.55, 0.44, 0.28))
SKIN = mat("skin", (0.86, 0.62, 0.5), sss=0.3)
EYE = mat("eye", (0.02, 0.02, 0.02), rough=0.25, bump=0)
HAIR = mat("hair", (0.24, 0.15, 0.09))
WHITE = mat("white_cloth", (0.9, 0.9, 0.86))
IRON = mat("iron", (0.2, 0.2, 0.21), rough=0.4, metal=0.6, bump=0.05)
BRASS = mat("brass", (0.75, 0.55, 0.22), rough=0.3, metal=0.9, bump=0)
FLAME = mat("flame", (1.0, 0.55, 0.15), emit=25, bump=0)
SMOKE = mat("smoke", (0.85, 0.85, 0.82), alpha=0.28, bump=0, sss=0)
STRAW = mat("straw", (0.78, 0.66, 0.36))


def cobbles():
    m = bpy.data.materials.new("cobbles")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.7
    geo = nt.nodes.new("ShaderNodeNewGeometry")  # world position: stones stay the same size on any box
    v1, v2 = nt.nodes.new("ShaderNodeTexVoronoi"), nt.nodes.new("ShaderNodeTexVoronoi")
    for v in (v1, v2):
        v.inputs["Scale"].default_value = 3.2
        nt.links.new(geo.outputs["Position"], v.inputs["Vector"])
    v2.feature = "DISTANCE_TO_EDGE"
    sep, mix, edge, gap, bp = (nt.nodes.new("ShaderNodeSeparateColor"), nt.nodes.new("ShaderNodeMixRGB"),
                               nt.nodes.new("ShaderNodeMapRange"), nt.nodes.new("ShaderNodeMixRGB"), nt.nodes.new("ShaderNodeBump"))
    mix.inputs["Color1"].default_value, mix.inputs["Color2"].default_value = (0.42, 0.39, 0.35, 1), (0.6, 0.56, 0.5, 1)
    nt.links.new(v1.outputs["Color"], sep.inputs[0])
    nt.links.new(sep.outputs[0], mix.inputs["Fac"])
    edge.inputs["From Min"].default_value, edge.inputs["From Max"].default_value = 0.0, 0.07
    nt.links.new(v2.outputs["Distance"], edge.inputs["Value"])
    gap.blend_type = "MULTIPLY"
    gap.inputs["Color2"].default_value = (0.25, 0.22, 0.2, 1)
    nt.links.new(mix.outputs["Color"], gap.inputs["Color1"])
    nt.links.new(gap.outputs["Color"], b.inputs["Base Color"])
    bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = 0.6, 0.03
    nt.links.new(edge.outputs["Result"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    inv = nt.nodes.new("ShaderNodeMath")  # darken only in the gaps: factor = 1 - distance to the stone's edge
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    nt.links.new(edge.outputs["Result"], inv.inputs[1])
    nt.links.new(inv.outputs[0], gap.inputs["Fac"])
    return m


def soil():
    """Layered earth for the cut face of the churchyard: dark topsoil, brown, clay, grey clay (by height)."""
    m = bpy.data.materials.new("soil")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.85
    geo, sep, mr, ramp = (nt.nodes.new("ShaderNodeNewGeometry"), nt.nodes.new("ShaderNodeSeparateXYZ"),
                          nt.nodes.new("ShaderNodeMapRange"), nt.nodes.new("ShaderNodeValToRGB"))
    nt.links.new(geo.outputs["Position"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = -3.0, 0.0
    el = ramp.color_ramp.elements
    el[0].position, el[0].color = 0.0, (0.38, 0.34, 0.29, 1)
    el[1].position, el[1].color = 1.0, (0.16, 0.1, 0.06, 1)
    for pos, c in ((0.45, (0.5, 0.31, 0.17, 1)), (0.8, (0.31, 0.19, 0.1, 1))):
        e = el.new(pos)
        e.color = c
    nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    nz, bp = nt.nodes.new("ShaderNodeTexNoise"), nt.nodes.new("ShaderNodeBump")
    nz.inputs["Scale"].default_value = 6
    bp.inputs["Strength"].default_value = 0.5
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


COBBLE, SOIL = cobbles(), soil()
GRASS = mat("grass", (0.27, 0.42, 0.18))


# ---------------------------------------------------------------------------------------------------------------
# Sky, sun and time of day
# ---------------------------------------------------------------------------------------------------------------
world = bpy.data.worlds.new("sky")
scn.world = world
world.use_nodes = True
wn = world.node_tree
bg = wn.nodes["Background"]
wtc, wsep, wmr = wn.nodes.new("ShaderNodeTexCoord"), wn.nodes.new("ShaderNodeSeparateXYZ"), wn.nodes.new("ShaderNodeMapRange")
wmix, stars, sramp, sadd = (wn.nodes.new("ShaderNodeMixRGB"), wn.nodes.new("ShaderNodeTexNoise"),
                            wn.nodes.new("ShaderNodeValToRGB"), wn.nodes.new("ShaderNodeMixRGB"))
wn.links.new(wtc.outputs["Generated"], wsep.inputs[0])
wn.links.new(wsep.outputs["Z"], wmr.inputs["Value"])
wmr.inputs["From Min"].default_value, wmr.inputs["From Max"].default_value = 0.0, 0.45
wn.links.new(wmr.outputs["Result"], wmix.inputs["Fac"])
stars.inputs["Scale"].default_value, stars.inputs["Detail"].default_value = 420, 1
wn.links.new(wtc.outputs["Generated"], stars.inputs["Vector"])
sramp.color_ramp.interpolation = "CONSTANT"
sramp.color_ramp.elements[1].position = 0.74
wn.links.new(stars.outputs["Fac"], sramp.inputs["Fac"])
sadd.blend_type = "ADD"
wn.links.new(wmix.outputs["Color"], sadd.inputs["Color1"])
wn.links.new(sramp.outputs["Color"], sadd.inputs["Color2"])
wn.links.new(sadd.outputs["Color"], bg.inputs["Color"])

sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
scn.collection.objects.link(sun)
sun.data.angle = math.radians(6)
fill = light("AREA", (0, 7, 2.95), 0, (0.85, 0.9, 1.0))  # soft fill under the ceiling of the family's room
fill.data.size = 4

TOD = {  # horizon, zenith, sky strength, stars, sun energy, sun colour, sun elevation, window glow, room fill
    "day": ((0.95, 0.83, 0.68), (0.36, 0.56, 0.86), 1.0, 0.0, 3.2, (1, 0.93, 0.82), 42, 0.0, 25),
    "afternoon": ((1.0, 0.76, 0.55), (0.4, 0.55, 0.82), 0.95, 0.0, 2.8, (1, 0.82, 0.62), 22, 0.0, 22),
    "dusk": ((1.0, 0.45, 0.22), (0.22, 0.2, 0.42), 0.75, 0.0, 1.4, (1, 0.5, 0.26), 4, 2.0, 12),
    "night": ((0.06, 0.08, 0.16), (0.012, 0.016, 0.045), 0.7, 0.35, 0.35, (0.62, 0.72, 1.0), 55, 7.0, 3),
    "dawn": ((1.0, 0.72, 0.5), (0.42, 0.58, 0.84), 0.95, 0.0, 2.4, (1, 0.8, 0.6), 16, 0.0, 20),
}


def tod(frame, name, interp="CONSTANT"):
    hz, zn, st, sk, se, sc, el, glow, fl = TOD[name]
    key(wmix.inputs["Color1"], "default_value", frame, (*hz, 1), interp)
    key(wmix.inputs["Color2"], "default_value", frame, (*zn, 1), interp)
    key(bg.inputs["Strength"], "default_value", frame, st, interp)
    key(sadd.inputs["Fac"], "default_value", frame, sk, interp)
    key(sun.data, "energy", frame, se, interp)
    key(sun.data, "color", frame, sc, interp)
    key(sun, "rotation_euler", frame, Euler((math.radians(90 - el), 0, math.radians(-28))), interp)
    key(bsdf(GLOW).inputs["Emission Strength"], "default_value", frame, glow, interp)
    key(fill.data, "energy", frame, fl, interp)


# ---------------------------------------------------------------------------------------------------------------
# The street: two rows of jettied timber houses facing each other, cobbles between
# ---------------------------------------------------------------------------------------------------------------
span(COBBLE, -40, 26, -40, 40, -0.2, 0.0, bevel=0)


def window(parent, x, z, w, h, lit, y=-0.03):
    span(GLOW if lit else GLASS, x - w / 2, x + w / 2, y - 0.02, y + 0.02, z - h / 2, z + h / 2, parent=parent, bevel=0)
    span(TIMBER, x - w / 2 - 0.06, x + w / 2 + 0.06, y - 0.06, y, z - h / 2 - 0.07, z - h / 2, parent=parent)
    span(TIMBER, x - 0.025, x + 0.025, y - 0.05, y, z - h / 2, z + h / 2, parent=parent, bevel=0)
    span(TIMBER, x - w / 2, x + w / 2, y - 0.05, y, z - 0.02, z + 0.02, parent=parent, bevel=0)


def cross_and_sign(parent, x, z, y):
    """The order: a red cross a foot long in the middle of the door, 'Lord have mercy upon us' set close over it."""
    v = span(PAINT, x - 0.035, x + 0.035, y - 0.015, y, z - 0.152, z + 0.152, parent=parent, bevel=0.005)
    h = span(PAINT, x - 0.152, x + 0.152, y - 0.015, y, z - 0.035, z + 0.035, parent=parent, bevel=0.005)
    sign = span(PAPER, x - 0.24, x + 0.24, y - 0.012, y, z + 0.2, z + 0.36, parent=parent, bevel=0.004)
    words = text("LORD HAVE MERCY\nUPON US", INK, (x, y - 0.014, z + 0.28), 0.052, parent=parent)
    return v, h, sign, words


def roof(parent, w, d, top, m):
    x0, x1, yf, yb, ridge = -w / 2 - 0.15, w / 2 + 0.15, -0.95, d + 0.45, top + 2.3
    ym = (yf + yb) / 2
    verts = [(x0, yf, top), (x1, yf, top), (x1, yb, top), (x0, yb, top), (x0, ym, ridge), (x1, ym, ridge)]
    faces = [(0, 1, 5, 4), (2, 3, 4, 5), (0, 4, 3), (1, 2, 5)]
    me = bpy.data.meshes.new("roof")
    me.from_pydata(verts, [], faces)
    o = bpy.data.objects.new("roof", me)
    scn.collection.objects.link(o)
    o.parent = parent
    o.data.materials.append(m)
    sol = o.modifiers.new("thick", "SOLIDIFY")
    sol.thickness = 0.12
    md = o.modifiers.new("bevel", "BEVEL")
    md.width, md.segments = 0.03, 2
    span(STONE, w / 2 - 1.0, w / 2 - 0.4, d / 2 - 0.3, d / 2 + 0.3, top + 1.0, ridge + 0.9, parent=parent)  # chimney


def house(x, side, w, d=6.0, h1=3.0, h2=2.6, marked=False):
    root = empty("house", (x, 4.0 * side, 0), rot=(0, 0, 0 if side > 0 else math.pi))
    pl = random.choice(PLASTER)
    span(pl, -w / 2, w / 2, 0, d, 0, h1, parent=root)
    span(pl, -w / 2, w / 2, -0.4, d, h1, h1 + h2, parent=root)
    span(TIMBER, -w / 2, w / 2, -0.5, -0.38, h1 - 0.08, h1 + 0.1, parent=root)  # jetty beam
    for bx in (-w / 2 + 0.07, w / 2 - 0.07, 0):
        span(TIMBER, bx - 0.07, bx + 0.07, -0.46, -0.4, h1, h1 + h2, parent=root, bevel=0.01)
    for sx in (-1, 1):  # braces in the upper floor
        a = math.atan2(h2 - 0.2, w / 2 - 0.3)
        box(TIMBER, (sx * w / 4, -0.43, h1 + h2 / 2), (math.hypot(w / 2 - 0.3, h2 - 0.2), 0.06, 0.12), parent=root,
            rot=(0, sx * a, 0), bevel=0.01)
    span(TIMBER, -w / 2, w / 2, -0.46, -0.4, h1 + h2 - 0.12, h1 + h2, parent=root, bevel=0.01)
    for wx in (-w / 4, w / 4):
        window(root, wx, h1 + h2 * 0.55, 0.7, 0.8, random.random() < 0.6, y=-0.44)
    door_x = random.uniform(-w / 2 + 0.8, -0.2)
    span(WOOD, door_x - 0.48, door_x + 0.48, -0.06, 0.0, 0, 2.1, parent=root)
    span(TIMBER, door_x - 0.56, door_x + 0.56, -0.1, -0.02, 2.1, 2.24, parent=root)
    span(IRON, door_x + 0.3, door_x + 0.36, -0.1, -0.06, 1.0, 1.06, parent=root, bevel=0.01)
    window(root, door_x + 1.5 if door_x + 1.9 < w / 2 else door_x - 1.4, 1.5, 0.8, 0.7, random.random() < 0.5)
    if marked:
        cross_and_sign(root, door_x, 1.3, -0.06)
    roof(root, w, d, h1 + h2, random.choice(ROOFS))
    return root


for side, runs in ((1, ((-27.0, -3.0), (3.0, 24.0))), (-1, ((-27.0, 24.0),))):  # the family's plot stays free
    for a, b in runs:
        x = a
        while b - x > 0.5:
            w = random.uniform(4.3, 6.0)
            if b - x - w < 3.0:  # last house of the run takes what's left
                w = b - x
            house(x + w / 2, side, w, marked=random.random() < 0.28)
            x += w
for _ in range(14):  # street clutter: barrels and crates against the walls
    side = random.choice((1, -1))
    bx = random.uniform(-24, 22)
    if abs(bx) < 4.5:
        continue
    by = side * random.uniform(3.4, 3.7)
    if random.random() < 0.5:
        add("cylinder", OAK, (bx, by, 0.45), (0.32, 0.32, 0.45), vertices=20, bevel=0.03)
    else:
        box(WOOD, (bx, by, 0.3), (0.6, 0.6, 0.6), rot=(0, 0, random.uniform(-0.3, 0.3)))


# ---------------------------------------------------------------------------------------------------------------
# The family's house (x -3..3 on the north side): ground floor is a real room behind a front wall with a door and a
# window, so shots can look out of it and into it.
# ---------------------------------------------------------------------------------------------------------------
HW, HD, H1 = 3.0, 10.0, 3.0  # half width, back wall y, ceiling height
FAM = PLASTER[0]
DOOR_X0, DOOR_X1, WIN_X0, WIN_X1, WIN_Z0, WIN_Z1 = -1.5, -0.5, 0.5, 1.7, 1.0, 2.0
for x0, x1, z0, z1 in ((-HW, DOOR_X0, 0, H1), (DOOR_X1, WIN_X0, 0, H1), (WIN_X1, HW, 0, H1),
                       (DOOR_X0, DOOR_X1, 2.1, H1), (WIN_X0, WIN_X1, 0, WIN_Z0), (WIN_X0, WIN_X1, WIN_Z1, H1)):
    span(FAM, x0, x1, 4.0, 4.25, z0, z1)
span(FAM, -HW, HW, HD, HD + 0.25, 0, H1)
span(FAM, -HW - 0.25, -HW, 4.0, HD + 0.25, 0, H1)
span(FAM, HW, HW + 0.25, 4.0, HD + 0.25, 0, H1)
span(OAK, -HW, HW, 4.25, HD, 0.0, 0.05, bevel=0)  # floorboards
for px in [-2.4 + i * 0.6 for i in range(9)]:
    span(TIMBER, px - 0.01, px + 0.01, 4.25, HD, 0.05, 0.055, bevel=0)
span(FAM, -HW, HW, 3.6, HD + 0.25, H1, H1 + 2.6)
span(TIMBER, -HW, HW, 3.5, 3.62, H1 - 0.08, H1 + 0.1)
for bx in (-HW + 0.07, HW - 0.07, 0):
    span(TIMBER, bx - 0.07, bx + 0.07, 3.54, 3.6, H1, H1 + 2.6, bevel=0.01)
span(TIMBER, -HW, HW, 3.54, 3.6, H1 + 2.48, H1 + 2.6, bevel=0.01)
for wx in (-1.5, 1.5):
    window(None, wx, H1 + 1.4, 0.7, 0.8, True, y=3.56)
span(TIMBER, -HW, HW, 3.94, 4.0, 0.0, 0.12)
span(TIMBER, DOOR_X0 - 0.08, DOOR_X1 + 0.08, 3.92, 4.0, 2.1, 2.22)
span(TIMBER, WIN_X0 - 0.08, WIN_X1 + 0.08, 3.92, 4.0, WIN_Z0 - 0.08, WIN_Z0)
span(TIMBER, WIN_X0 - 0.08, WIN_X1 + 0.08, 3.92, 4.0, WIN_Z1, WIN_Z1 + 0.08)
span(TIMBER, (WIN_X0 + WIN_X1) / 2 - 0.025, (WIN_X0 + WIN_X1) / 2 + 0.025, 4.08, 4.12, WIN_Z0, WIN_Z1, bevel=0)
span(TIMBER, WIN_X0, WIN_X1, 4.08, 4.12, 1.48, 1.52, bevel=0)
fam_roof = empty("famroof", (0, 4.0, 0))
roof(fam_roof, 2 * HW, HD - 4.0 + 0.25, H1 + 2.6, ROOFS[0])

door = empty("door_hinge", (DOOR_X0, 4.12, 0))
span(WOOD, 0.0, 1.0, -0.04, 0.04, 0.0, 2.1, parent=door)
for zz in (0.35, 1.75):
    span(IRON, 0.02, 0.9, -0.06, -0.04, zz, zz + 0.06, parent=door, bevel=0.01)
add("torus", IRON, (0.82, -0.07, 1.05), (1, 1, 1), (math.pi / 2, 0, 0), door, major_radius=0.05, minor_radius=0.012)
CROSS_V, CROSS_H, SIGN, WORDS = cross_and_sign(door, 0.5, 1.3, -0.04)

# ---- Inside: bed, table and candle, stool, fireplace, washing line ----
BED = Vector((1.5, 8.7, 0))
span(TIMBER, BED.x - 1.05, BED.x + 1.05, BED.y - 0.65, BED.y + 0.65, 0.15, 0.45)
for cx in (-1.0, 1.0):
    for cy in (-0.6, 0.6):
        span(TIMBER, BED.x + cx - 0.06, BED.x + cx + 0.06, BED.y + cy - 0.06, BED.y + cy + 0.06, 0, 0.9 if cx > 0 else 0.6)
span(STRAW, BED.x - 1.0, BED.x + 1.0, BED.y - 0.6, BED.y + 0.6, 0.45, 0.62, bevel=0.06)
add("uv_sphere", LINEN, (BED.x + 0.75, BED.y, 0.7), (0.22, 0.4, 0.09), segments=24, ring_count=12)  # pillow
covered = empty("covered", (BED.x, BED.y, 0.62))  # the father under the blanket, then gone when he is wrapped
add("uv_sphere", WOOL, (0.0, 0, 0.12), (0.95, 0.55, 0.16), parent=covered, segments=32, ring_count=16)
add("uv_sphere", WOOL, (0.62, 0, 0.17), (0.2, 0.17, 0.12), parent=covered, segments=24, ring_count=12)
add("uv_sphere", WOOL, (-0.15, 0, 0.18), (0.5, 0.26, 0.12), parent=covered, segments=24, ring_count=12)
span(OAK, -0.15, 0.55, 9.05, 9.6, 0.7, 0.76)  # table
for tx in (-0.1, 0.5):
    for ty in (9.1, 9.55):
        span(OAK, tx - 0.03, tx + 0.03, ty - 0.03, ty + 0.03, 0, 0.7)
add("cylinder", BRASS, (0.2, 9.3, 0.79), (0.07, 0.07, 0.03), vertices=20)
add("cylinder", mat("wax", (0.93, 0.9, 0.78), sss=0.4), (0.2, 9.3, 0.9), (0.025, 0.025, 0.1), vertices=16)
candle_flame = add("uv_sphere", FLAME, (0.2, 9.3, 1.03), (0.018, 0.018, 0.04), segments=12, ring_count=8)
candle_flame["s0"] = tuple(candle_flame.scale)
candle = light("POINT", (0.2, 9.3, 1.08), 14, (1, 0.7, 0.4), 0.05)
stool = Vector((0.35, 7.7, 0))
add("cylinder", OAK, (stool.x, stool.y, 0.45), (0.22, 0.22, 0.04), vertices=20)
for a in range(3):
    t = a * 2 * math.pi / 3
    add("cylinder", OAK, (stool.x + 0.13 * math.cos(t), stool.y + 0.13 * math.sin(t), 0.22), (0.025, 0.025, 0.22), vertices=10)
FIRE = Vector((-2.75, 7.6, 0))  # fireplace in the left wall
span(STONE, -HW, -2.5, 6.6, 8.6, 0, 1.6)
span(mat("soot", (0.06, 0.05, 0.05)), -2.62, -2.49, 7.0, 8.2, 0.1, 1.2, bevel=0)
span(STONE, -HW, -2.35, 6.5, 8.7, 1.6, 1.78)
for ly in (7.35, 7.85):
    add("cylinder", WOOD, (-2.6, ly, 0.2), (0.07, 0.07, 0.35), (0, math.pi / 2, 0.2), vertices=12)
fire_flames = []
for i, fy in enumerate((7.35, 7.6, 7.85)):
    fl = add("cone", FLAME, (-2.58, fy, 0.42), (1, 1, 1), vertices=16, radius1=0.12, radius2=0.0, depth=0.42 + 0.1 * (i == 1))
    fl["s0"] = tuple(fl.scale)
    fire_flames.append(fl)
fire_light = light("POINT", (-2.2, 7.6, 0.7), 0, (1, 0.55, 0.25), 0.3)
line_y0, line_y1 = 5.6, 9.6  # washing line along the left wall, for airing the bedding
add("cylinder", ROPE, (-1.9, (line_y0 + line_y1) / 2, 1.9), (0.008, 0.008, (line_y1 - line_y0) / 2), (math.pi / 2, 0, 0), vertices=8)
airing = []  # bedding and clothes that appear on the line in the airing shot
for y0, ln, m in ((5.9, 1.1, WOOL), (7.2, 0.7, LINEN), (8.3, 0.9, mat("shirt", (0.8, 0.78, 0.7)))):
    piece = box(m, (-1.9, y0 + ln / 2, 1.9 - 0.45), (0.03, ln, 0.9), bevel=0.01)
    airing.append(piece)
bowl = Vector((-1.6, 6.9, 0))
add("cylinder", OAK, (bowl.x, bowl.y, 0.25), (0.18, 0.18, 0.25), vertices=16)
add("uv_sphere", IRON, (bowl.x, bowl.y, 0.55), (0.16, 0.16, 0.08), segments=20, ring_count=10)
herb_glow = add("uv_sphere", FLAME, (bowl.x, bowl.y, 0.6), (0.08, 0.08, 0.02), segments=12, ring_count=6)
puffs = [add("uv_sphere", SMOKE, (bowl.x, bowl.y, 0.7), (0.001,) * 3, segments=16, ring_count=8) for _ in range(5)]


# ---------------------------------------------------------------------------------------------------------------
# Churchyard, church and the plague pit, cut open at y = -6 so the pit's depth shows in profile
# ---------------------------------------------------------------------------------------------------------------
PX0, PX1, PY0, PY1, DEPTH = 33.0, 36.0, -6.0, -3.0, 1.85  # the pit: six feet deep, open to the cut face
span(SOIL, 26, 46, -6, 12, -3.0, -DEPTH, bevel=0)
span(SOIL, 26, PX0, -6, 12, -DEPTH, 0, bevel=0)
span(SOIL, PX1, 46, -6, 12, -DEPTH, 0, bevel=0)
span(SOIL, PX0, PX1, PY1, 12, -DEPTH, 0, bevel=0)
for x0, x1, y0 in ((26, PX0, -6), (PX1, 46, -6), (PX0, PX1, PY1)):
    span(GRASS, x0, x1, y0, 12, 0.0, 0.06, bevel=0.01)
span(mat("table", (0.5, 0.38, 0.27)), -60, 80, -60, 70, -3.2, -3.0, bevel=0)  # the diorama's table below the cut
for _ in range(70):  # the churchyard is full
    gx, gy = random.uniform(26.6, 45.4), random.uniform(-5.2, 11)
    if PX0 - 0.9 < gx < PX1 + 0.9 and gy < PY1 + 1.0 or (36.5 < gx < 44.5 and 2.5 < gy < 11.5):
        continue
    if random.random() < 0.8:
        box(GRAVE, (gx, gy, 0.35), (random.uniform(0.45, 0.65), 0.12, 0.7),
            rot=(random.uniform(-0.12, 0.12), random.uniform(-0.1, 0.1), random.uniform(-0.15, 0.15)), bevel=0.05)
    else:
        box(GRAVE, (gx, gy, 0.45), (0.1, 0.1, 0.9), bevel=0.02)
        box(GRAVE, (gx, gy, 0.65), (0.45, 0.1, 0.1), bevel=0.02)
span(STONE, 37, 44, 3, 11, 0, 5.5)  # church nave
roof(empty("churchroof", (40.5, 3.0, 0)), 7, 8, 5.5, ROOFS[2])
span(STONE, 37.5, 40.5, -0.2, 3.0, 0, 11)  # tower
add("cone", ROOFS[2], (39.0, 1.4, 14.5), (1, 1, 1), vertices=4, radius1=2.0, radius2=0.0, depth=7.0, rot=(0, 0, math.pi / 4))
for wz in (6.5, 8.8):
    window(None, 39.0, wz, 0.6, 1.2, True, y=-0.22)
for wx in (38.5, 40.5, 42.5):
    span(GLOW, wx - 0.3, wx + 0.3, 2.96, 3.0, 2.2, 3.8, bevel=0)
span(STONE, 26, 26.4, -6, 12, 0, 1.2)  # churchyard wall along the street end
staff = empty("staff", (PX0 + 0.45, PY0 + 0.35, -DEPTH))  # a measuring staff with a sign: six feet
add("cylinder", WOOD, (0, 0, DEPTH / 2), (0.03, 0.03, DEPTH / 2), parent=staff, vertices=10)
for i in range(7):
    span(PAPER, -0.05, 0.05, -0.035, -0.025, i * 0.3048 - 0.008, i * 0.3048 + 0.008, parent=staff, bevel=0)
span(PAPER, -0.3, 0.3, -0.06, -0.04, DEPTH * 0.55, DEPTH * 0.55 + 0.26, parent=staff, bevel=0.01)
text("6 FEET", INK, (0, -0.065, DEPTH * 0.55 + 0.13), 0.13, parent=staff)


# ---------------------------------------------------------------------------------------------------------------
# People: clay figures with swinging arms and legs. Local +Y is the front of the figure.
# ---------------------------------------------------------------------------------------------------------------
HIP = 0.86


def person(name, coat, loc, yaw=0.0, skirt=None, hat=None, legs=(0.22, 0.17, 0.12), hair=HAIR):
    r = empty(name, (*loc, 0) if len(loc) == 2 else loc, rot=(0, 0, yaw))
    body = empty(name + "_body", parent=r)
    cm = mat(name + "_coat", coat)
    lm = mat(name + "_legs", legs)
    shoe = mat("shoe", (0.1, 0.08, 0.07))
    leg = []
    for sx in (-1, 1):
        p = empty(name + "_leg", (sx * 0.09, 0, 0.86), parent=body)
        add("cylinder", lm, (0, 0, -0.42), (0.075, 0.075, 0.42), parent=p, vertices=16)
        add("uv_sphere", shoe, (0, 0.05, -0.83), (0.08, 0.14, 0.055), parent=p, segments=16, ring_count=8)
        leg.append(p)
    if skirt:
        add("cone", mat(name + "_skirt", skirt), (0, 0, 0.47), (1, 1, 1), parent=body, vertices=28, radius1=0.32,
            radius2=0.18, depth=0.94)
        for p in leg:
            p.scale = (0.001,) * 3
    add("cone", cm, (0, 0, 1.15), (1, 1, 1), parent=body, vertices=28, radius1=0.23, radius2=0.18, depth=0.62)
    add("cylinder", WHITE, (0, 0, 1.47), (0.12, 0.12, 0.025), parent=body, vertices=20)
    add("uv_sphere", SKIN, (0, 0, 1.62), (0.13, 0.13, 0.15), parent=body, segments=28, ring_count=16)
    add("uv_sphere", SKIN, (0, 0.13, 1.6), (0.025, 0.03, 0.03), parent=body, segments=12, ring_count=8)
    for sx in (-1, 1):
        add("uv_sphere", EYE, (sx * 0.045, 0.115, 1.655), (0.018, 0.012, 0.022), parent=body, segments=12, ring_count=8)
    if hat == "coif":
        add("uv_sphere", WHITE, (0, -0.05, 1.68), (0.148, 0.12, 0.145), parent=body, segments=24, ring_count=12)  # leaves the face open
    elif hat == "brim":
        add("cylinder", mat("felt", (0.12, 0.1, 0.09)), (0, 0, 1.76), (0.22, 0.22, 0.012), parent=body, vertices=28)
        add("cylinder", mat("felt", (0.12, 0.1, 0.09)), (0, 0, 1.84), (0.12, 0.12, 0.08), parent=body, vertices=24)
    elif hat == "cap":
        add("uv_sphere", mat(name + "_cap", (0.3, 0.27, 0.22)), (0, -0.02, 1.7), (0.14, 0.15, 0.09), parent=body,
            segments=20, ring_count=10)
    else:
        add("uv_sphere", hair, (0, -0.04, 1.665), (0.135, 0.135, 0.13), parent=body, segments=24, ring_count=12)
    arm = []
    for sx in (-1, 1):
        p = empty(name + "_arm", (sx * 0.25, 0, 1.4), parent=body)
        add("cylinder", cm, (0, 0, -0.27), (0.06, 0.06, 0.27), parent=p, vertices=16)
        add("uv_sphere", SKIN, (0, 0, -0.57), (0.055, 0.055, 0.055), parent=p, segments=16, ring_count=8)
        arm.append(p)
    # Everything above the hips hangs from a torso pivot at hip height, so leaning bends at the waist, not the feet.
    torso = empty(name + "_torso", (0, 0, HIP), parent=body)
    for c in list(body.children):
        if c != torso and c not in leg and not (skirt and c.name.startswith("Cone") and c.location.z < 0.6):
            c.parent = torso
            c.location.z -= HIP
    return {"root": r, "body": body, "torso": torso, "arm": arm, "leg": leg, "yaw": yaw}


def yaw_to(a, b):
    d = Vector(tuple(b)[:2]) - Vector(tuple(a)[:2])
    return math.atan2(-d.x, d.y)


def place(p, frame, xy, yaw=None, interp="CONSTANT"):
    key(p["root"], "location", frame, Vector((*xy, p["root"].location.z)), interp)
    if yaw is not None:
        key(p["root"], "rotation_euler", frame, Euler((0, 0, yaw)), interp)
        p["yaw"] = yaw


def pose(p, frame, arms=(0, 0), legs=(0, 0), lean=0.0, z=0.0, interp="BEZIER"):
    for a, v in zip(p["arm"], arms):
        key(a, "rotation_euler", frame, Euler((math.radians(v), 0, 0)), interp)
    for l, v in zip(p["leg"], legs):
        key(l, "rotation_euler", frame, Euler((math.radians(v), 0, 0)), interp)
    key(p["torso"], "rotation_euler", frame, Euler((-math.radians(lean), 0, 0)), interp)  # positive lean = forward
    key(p["body"], "location", frame, Vector((0, 0, z)), interp)


def walk(p, f0, f1, a, b, arms=None, stride=12, swing=24):
    """Walk from a to b between frames f0 and f1, legs and arms swinging, a slight bob. arms=(l, r) holds the arms."""
    y = yaw_to(a, b)
    key(p["root"], "rotation_euler", f0, Euler((0, 0, p["yaw"])), "BEZIER")  # turn over the first steps
    key(p["root"], "rotation_euler", f0 + 5, Euler((0, 0, y)), "CONSTANT")
    p["yaw"] = y
    key(p["root"], "location", f0, Vector((*a, 0)), "LINEAR")
    key(p["root"], "location", f1, Vector((*b, 0)), "BEZIER")
    s = 1
    for f in range(f0, f1, stride):
        held = arms or (-swing * s, swing * s)
        pose(p, f, held, (swing * s, -swing * s), z=0.0)
        pose(p, f + stride // 2, held, (0, 0), z=0.035)
        s = -s
    pose(p, f1, arms or (0, 0), (0, 0))


def bundle(name, loc, rot=(0, 0, 0)):
    """A body wrapped in a linen sheet and tied: a long soft bundle, never a face."""
    b = add("uv_sphere", LINEN, loc, (0.2, 0.85, 0.18), rot, segments=32, ring_count=16, name=name)
    for ry in (-0.5, 0.0, 0.5):  # ties, in the bundle's own unit-sphere space (they stretch with it)
        add("torus", ROPE, (0, ry, 0), (1, 1, 1), (math.pi / 2, 0, 0), b, major_radius=math.sqrt(1 - ry * ry) + 0.03,
            minor_radius=0.06, major_segments=32, minor_segments=8)
    return b


for i, by in enumerate((-5.45, -3.55)):  # two others already lie at the bottom of the pit
    bundle(f"pitbody{i}", (34.5 + random.uniform(-0.15, 0.15), by, -DEPTH + 0.18), (0, 0, math.pi / 2))


# ---------------------------------------------------------------------------------------------------------------
# Cast
# ---------------------------------------------------------------------------------------------------------------
you = person("you", (0.2, 0.3, 0.45), (stool.x, stool.y - 0.05), legs=(0.25, 0.2, 0.15))
searcher1 = person("searcher1", (0.4, 0.38, 0.36), (-10, 1.2), skirt=(0.33, 0.31, 0.3), hat="coif")
searcher2 = person("searcher2", (0.36, 0.3, 0.26), (-10.8, 0.4), skirt=(0.3, 0.25, 0.22), hat="coif")
watchman = person("watchman", (0.36, 0.24, 0.14), (0.2, 3.0), hat="brim", legs=(0.2, 0.15, 0.1))
bellman = person("bellman", (0.12, 0.11, 0.11), (-16, 0.4), hat="brim", legs=(0.12, 0.11, 0.1))
bearer = person("bearer", (0.3, 0.26, 0.2), (-17.5, 1.0), hat="cap", legs=(0.25, 0.2, 0.14))
digger = person("digger", (0.85, 0.82, 0.74), (35.3, -4.0), hat="cap", legs=(0.3, 0.24, 0.16))
digger["root"].location.z = -DEPTH
rope_men = [person(f"burier{i}", (0.28, 0.24, 0.2), (x, -4.5), hat="cap") for i, x in enumerate((32.72, 36.28))]

for s in (searcher1, searcher2):  # the red rod, three feet long, that searchers had to carry in the street
    add("cylinder", PAINT, (0, 0.0, -0.57), (0.013, 0.013, 0.457), parent=s["arm"][1], vertices=10)
halberd = empty("halberd", (0, 0.05, -0.57), parent=watchman["arm"][1])
add("cylinder", WOOD, (0, 0, 0.55), (0.02, 0.02, 1.15), parent=halberd, vertices=10)
box(IRON, (0.0, 0.08, 1.6), (0.02, 0.2, 0.3), parent=halberd, bevel=0.01)
add("cone", IRON, (0, 0, 1.82), (1, 1, 1), parent=halberd, vertices=10, radius1=0.03, radius2=0, depth=0.18)
lantern = empty("lantern", (0, 0.05, -0.62), parent=watchman["arm"][0])
span(IRON, -0.08, 0.08, -0.08, 0.08, -0.24, -0.22, parent=lantern, bevel=0)
span(IRON, -0.08, 0.08, -0.08, 0.08, -0.02, 0.0, parent=lantern, bevel=0)
lantern_glass = span(GLOW, -0.065, 0.065, -0.065, 0.065, -0.22, -0.02, parent=lantern, bevel=0)
lantern_light = light("POINT", (0, 0, -0.12), 0, (1, 0.7, 0.4), 0.05, lantern)
bell = empty("bell", (0, 0.03, -0.6), parent=bellman["arm"][1])
add("cone", BRASS, (0, 0, -0.1), (1, 1, 1), parent=bell, vertices=20, radius1=0.08, radius2=0.03, depth=0.15)
add("cylinder", WOOD, (0, 0, 0.03), (0.015, 0.015, 0.06), parent=bell, vertices=8)
torch = empty("torch", (0, 0.05, -0.57), parent=bellman["arm"][0])
add("cylinder", WOOD, (0, 0, 0.25), (0.02, 0.02, 0.4), parent=torch, vertices=8)
torch_flame = add("cone", FLAME, (0, 0, 0.75), (1, 1, 1), parent=torch, vertices=12, radius1=0.06, radius2=0, depth=0.22)
torch_flame["s0"] = tuple(torch_flame.scale)
torch_light = light("POINT", (0, 0, 0.8), 0, (1, 0.6, 0.28), 0.1, torch)
spade = empty("spade", (0, 0.06, -0.57), parent=digger["arm"][1])
add("cylinder", WOOD, (0, 0, 0.1), (0.02, 0.02, 0.55), parent=spade, vertices=8)
box(IRON, (0, 0, -0.52), (0.2, 0.02, 0.26), parent=spade, bevel=0.01)

# The dead cart: a two-wheeled cart pulled by the bearer, two wrapped bodies already on it.
cart = empty("cart", (-18.6, 1.0, 0))
span(WOOD, -1.5, 0.5, -0.6, 0.6, 0.6, 0.72, parent=cart)
for sy in (-0.6, 0.6):
    span(WOOD, -1.5, 0.5, sy - 0.03, sy + 0.03, 0.72, 1.05, parent=cart)
for sy in (-0.35, 0.35):
    span(WOOD, 0.5, 1.9, sy - 0.03, sy + 0.03, 0.6, 0.66, parent=cart)
wheels = []
for sy in (-0.7, 0.7):
    wh = empty("wheel", (-0.5, sy, 0.6), parent=cart)
    add("torus", WOOD, (0, 0, 0), (1, 1, 1), (math.pi / 2, 0, 0), wh, major_radius=0.55, minor_radius=0.045)
    for k in range(6):
        box(WOOD, (0, 0, 0), (1.05, 0.03, 0.04), parent=wh, rot=(0, k * math.pi / 6, 0), bevel=0)
    wheels.append(wh)
CART_SLOT = Vector((-0.5, 0.38, 0.9))  # where the father lies on the cart, beside the two already on it
for i, by in enumerate((-0.38, 0.0)):
    pb = bundle(f"cartbody{i}", (-0.5, by, 0.9), (0, 0, math.pi / 2 + random.uniform(-0.05, 0.05)))
    pb.parent = cart
cart_lamp = empty("cartlamp", (0.4, 0.55, 1.4), parent=cart)
add("cylinder", WOOD, (0, 0, -0.35), (0.02, 0.02, 0.4), parent=cart_lamp, vertices=8)
span(GLOW, -0.06, 0.06, -0.06, 0.06, 0.0, 0.16, parent=cart_lamp, bevel=0)
cart_light = light("POINT", (0, 0, 0.1), 0, (1, 0.66, 0.35), 0.05, cart_lamp)

father = bundle("father", (BED.x, BED.y, 0.75), (0, 0, math.pi / 2))
ropes = [add("cylinder", ROPE, (0, 0, 0), (0.012, 0.012, 1), vertices=8) for _ in range(2)]


def drive(f0, f1, a, b):
    """The cart rolls from a to b; the bearer walks between the shafts, the wheels turn."""
    key(cart, "location", f0, Vector((*a, 0)), "LINEAR")
    key(cart, "location", f1, Vector((*b, 0)), "BEZIER")
    dist = (Vector(b) - Vector(a)).length
    for wh in wheels:
        key(wh, "rotation_euler", f0, Euler((0, wh.rotation_euler.y, 0)), "LINEAR")
        wh.rotation_euler.y += dist / 0.58
        key(wh, "rotation_euler", f1, Euler((0, wh.rotation_euler.y, 0)), "BEZIER")
    walk(bearer, f0, f1, (a[0] + 2.3, a[1]), (b[0] + 2.3, b[1]), arms=(-25, -25))


def carry(p, f0, f1, a, b):
    """p walks from a to b holding the father's bundle across both arms."""
    walk(p, f0, f1, a, b, arms=(65, 65))
    y = yaw_to(a, b)
    off = Vector((0, 0.45, 1.05))
    off.rotate(Euler((0, 0, y)))
    for f, xy in ((f0, a), (f1, b)):
        key(father, "location", f, Vector((*xy, 0)) + off, "LINEAR" if f == f0 else "CONSTANT")
        key(father, "rotation_euler", f, Euler((0, 0, y + math.pi / 2)), "CONSTANT")


# ---------------------------------------------------------------------------------------------------------------
# Camera
# ---------------------------------------------------------------------------------------------------------------
cam_data = bpy.data.cameras.new("cam")
cam = bpy.data.objects.new("cam", cam_data)
scn.collection.objects.link(cam)
scn.camera = cam
cam_data.sensor_width = 36
cam_data.dof.use_dof = True
cam_data.dof.aperture_fstop = 2.8
cam_data.clip_start = 0.05
_prev = [Euler()]


def look(pos, tgt):
    e = (Vector(tgt) - Vector(pos)).to_track_quat("-Z", "Y").to_euler("XYZ", _prev[0])
    _prev[0] = e
    return e


def shot(name, a, b, fstop=2.8):
    """Camera move for a shot: a and b are (position, look-at, lens). Ends on a constant key so the cut is clean."""
    for f, (p, t, lens), interp in ((T0[name], a, "BEZIER"), (LAST(name), b, "CONSTANT")):
        key(cam, "location", f, Vector(p), interp)
        key(cam, "rotation_euler", f, look(p, t), interp)
        key(cam_data, "lens", f, lens, interp)
        key(cam_data.dof, "focus_distance", f, (Vector(t) - Vector(p)).length, interp)
        key(cam_data.dof, "aperture_fstop", f, fstop, interp)


# ---------------------------------------------------------------------------------------------------------------
# The film
# ---------------------------------------------------------------------------------------------------------------
# Hidden until their moment: the cross and the words, the wrapped body, the airing, the ropes
def S(o, k):
    """Scale k (a number or an (x, y, z)) relative to the object's built size."""
    k = (k,) * 3 if isinstance(k, (int, float)) else k
    return Vector([a * b for a, b in zip(o["s0"], k)])


for o in (CROSS_V, CROSS_H, SIGN, WORDS, *airing, *ropes):
    o["s0"] = tuple(o.scale)
    key(o, "scale", 1, S(o, 0.001), "CONSTANT")
FULL = Vector((0.2, 0.85, 0.18))
key(father, "scale", 1, Vector((0.001,) * 3), "CONSTANT")
key(father, "location", 1, Vector((BED.x, BED.y, 0.66)), "CONSTANT")
key(door, "rotation_euler", 1, Euler((0, 0, 0)), "CONSTANT")
for p in (searcher1, searcher2, watchman, bellman, bearer, digger, *rope_men):
    pose(p, 1, interp="CONSTANT")
for p in (watchman, bellman, bearer):  # off stage until their scene
    place(p, 1, (-70, 0))
key(cart, "location", 1, Vector((-70, 1, 0)), "CONSTANT")

# 1 hook: a dim room, a covered shape on the bed, you on the stool beside it
tod(T0["hook"], "day")
place(you, T0["hook"], (stool.x - 0.05, stool.y), yaw_to(stool, BED))
you["root"].location.z = 0
pose(you, T0["hook"], arms=(40, 40), legs=(85, 85), lean=12, z=-0.4, interp="CONSTANT")
pose(you, F("hook", 3.0), arms=(45, 35), legs=(85, 85), lean=18, z=-0.4)
pose(you, LAST("hook"), arms=(45, 35), legs=(85, 85), lean=18, z=-0.4, interp="CONSTANT")  # stay seated
shot("hook", ((-2.3, 5.0, 1.5), (1.2, 8.6, 0.8), 26), ((-1.5, 5.7, 1.35), (1.3, 8.6, 0.75), 30), 2.8)

# 2 search: two women with red rods come down the street to the door; the door opens
tod(T0["search"], "day")
walk(searcher1, T0["search"], F("search", -1.6), (-10.0, 1.2), (-1.6, 2.7))
walk(searcher2, T0["search"] + 6, F("search", -1.2), (-10.8, 0.4), (-0.4, 2.5))
place(you, T0["search"], (-1.0, 5.0), math.pi)
pose(you, T0["search"], interp="CONSTANT")
key(door, "rotation_euler", F("search", -1.4), Euler((0, 0, 0)), "BEZIER")
key(door, "rotation_euler", F("search", -0.3), Euler((0, 0, math.radians(95))), "CONSTANT")
shot("search", ((-12.0, -3.0, 1.2), (-7.0, 1.6, 1.2), 30), ((-5.2, -2.6, 1.4), (-1.0, 3.2, 1.3), 30), 3.5)

# 3 door: shut again; the cross is painted (down, then across) and the printed words go up over it
tod(T0["door"], "afternoon")
key(door, "rotation_euler", T0["door"], Euler((0, 0, 0)), "CONSTANT")
for p in (searcher1, searcher2):
    place(p, T0["door"], (-20, -20))
for o, f0 in ((CROSS_V, F("door", 0.6)), (CROSS_H, F("door", 1.6))):
    key(o, "scale", f0, S(o, (1, 1, 0.001) if o is CROSS_V else (0.001, 1, 1)), "CONSTANT")
    key(o, "scale", f0 + 18, S(o, 1), "CONSTANT")
    for i in range(1, 18, 3):  # paint going on in strokes
        k = i / 18
        key(o, "scale", f0 + i, S(o, (1, 1, k) if o is CROSS_V else (k, 1, 1)), "CONSTANT")
for o in (SIGN, WORDS):
    key(o, "scale", F("door", 2.8), S(o, 0.001), "BEZIER")
    key(o, "scale", F("door", 3.15), S(o, 1.08), "BEZIER")
    key(o, "scale", F("door", 3.35), S(o, 1), "CONSTANT")
shot("door", ((-1.0, 1.1, 1.55), (-1.0, 4.0, 1.5), 38), ((-1.0, 2.0, 1.6), (-1.0, 4.0, 1.55), 42), 4.0)

# 4 watch: a watchman with a halberd stands at the door, day and night
tod(T0["watch"], "afternoon")
place(watchman, T0["watch"], (0.2, 3.0), math.pi)
pose(watchman, T0["watch"], arms=(10, 12), interp="CONSTANT")
walk(watchman, F("watch", 1.2), F("watch", 3.0), (0.2, 3.0), (2.2, 2.9), arms=(10, 12))
walk(watchman, F("watch", 3.2), F("watch", 4.8), (2.2, 2.9), (0.4, 3.0), arms=(10, 12))
shot("watch", ((3.6, -2.4, 1.0), (-0.2, 3.6, 1.5), 26), ((2.6, -2.0, 1.1), (-0.3, 3.6, 1.5), 28), 4.0)

# 5 wrap: evening, candle lit; you lean over the bed, the blanket goes and a tied linen bundle is left
tod(T0["wrap"], "dusk")
place(you, T0["wrap"], (BED.x - 0.6, BED.y - 0.95), yaw_to((BED.x - 0.6, BED.y - 0.95), BED))
pose(you, T0["wrap"], arms=(30, 30), lean=5, interp="CONSTANT")
pose(you, F("wrap", 0.8), arms=(70, 70), lean=30)
pose(you, F("wrap", 2.6), arms=(60, 75), lean=28)
pose(you, F("wrap", 3.6), arms=(15, 15), lean=8)
key(covered, "scale", F("wrap", 0.8), Vector((1, 1, 1)), "BEZIER")
key(covered, "scale", F("wrap", 2.2), Vector((1, 1, 0.001)), "CONSTANT")
key(father, "scale", F("wrap", 0.9), Vector((0.5, 0.95, 0.02)), "BEZIER")  # the sheet, spread flat
key(father, "scale", F("wrap", 2.4), FULL, "CONSTANT")  # ...folded round him and tied
key(father, "location", F("wrap", 2.4), Vector((BED.x, BED.y, 0.8)), "CONSTANT")
shot("wrap", ((2.65, 6.1, 1.85), (1.2, 8.5, 0.75), 26), ((2.5, 6.5, 1.7), (1.3, 8.6, 0.75), 30), 2.8)

# 6 dusk: the street from above as the sun goes down and windows light up
tod(T0["dusk"], "afternoon", "BEZIER")
tod(F("dusk", 2.4), "dusk", "BEZIER")
tod(F("dusk", -0.2), "night", "CONSTANT")
place(watchman, T0["dusk"], (0.2, 3.0), math.pi)
pose(watchman, T0["dusk"], arms=(25, 12), interp="CONSTANT")
key(lantern_light.data, "energy", F("dusk", 3.0), 0, "BEZIER")
key(lantern_light.data, "energy", F("dusk", 3.6), 20, "CONSTANT")
shot("dusk", ((-15.0, -1.5, 7.0), (8.0, 2.5, 2.2), 26), ((-13.5, -1.0, 6.0), (8.0, 2.5, 2.4), 26), 8.0)

# 7 cart: night; a bell, a torch, the cart stops at the door and you carry him out
tod(T0["cart"], "night")
place(watchman, T0["cart"], (0.6, 3.0), math.pi)
walk(bellman, T0["cart"], F("cart", 2.6), (-9.0, 0.2), (3.0, 0.3), arms=(20, 60))
for f in range(T0["cart"], LAST("window"), 5):  # the bell swings the whole time
    key(bellman["arm"][1], "rotation_euler", f, Euler((math.radians(55 + 20 * ((f // 5) % 2)), 0, 0)), "BEZIER")
key(torch_light.data, "energy", T0["cart"], 90, "CONSTANT")
key(cart_light.data, "energy", T0["cart"], 25, "CONSTANT")
CART_STOP = (-0.5, 1.2)
drive(T0["cart"], F("cart", 2.4), (-11.0, 1.1), CART_STOP)
key(door, "rotation_euler", F("cart", 1.6), Euler((0, 0, 0)), "BEZIER")
key(door, "rotation_euler", F("cart", 2.2), Euler((0, 0, math.radians(95))), "CONSTANT")
place(you, T0["cart"], (-1.0, 5.2), math.pi)
pose(you, T0["cart"], arms=(65, 65), interp="CONSTANT")
carry(you, F("cart", 2.0), LAST("cart"), (-1.0, 5.2), (-1.0, 2.35))
shot("cart", ((4.2, -2.8, 1.0), (-2.6, 2.2, 1.2), 24), ((3.2, -2.3, 1.15), (-2.4, 2.3, 1.2), 26), 4.5)

# 8 window: from inside, you watch the cart go; the watchman's lantern at the door
tod(T0["window"], "night")
CART_GONE = (13.0, 0.9)
key(father, "location", T0["window"], Vector((*CART_STOP, 0)) + CART_SLOT, "LINEAR")
key(father, "rotation_euler", T0["window"], Euler((0, 0, math.pi / 2)), "CONSTANT")
drive(T0["window"], LAST("window"), CART_STOP, CART_GONE)
key(father, "location", LAST("window"), Vector((*CART_GONE, 0)) + CART_SLOT, "CONSTANT")
walk(bellman, T0["window"], LAST("window"), (3.0, 0.3), (16.0, 0.2), arms=(20, 60))
key(door, "rotation_euler", T0["window"], Euler((0, 0, 0)), "CONSTANT")
place(watchman, T0["window"], (2.6, 3.1), math.radians(200))
place(you, T0["window"], (0.75, 4.8), math.pi)
pose(you, T0["window"], arms=(8, 30), lean=4, interp="CONSTANT")
shot("window", ((1.3, 5.45, 1.6), (-0.2, 0.9, 1.1), 24), ((1.3, 5.3, 1.6), (4.5, 0.9, 1.1), 25), 2.2)

# 9 pit: the churchyard is full; he is lowered into the pit, six feet deep, seen in cross-section
tod(T0["pit"], "night")
torch2 = empty("torch2", (31.6, -4.0, 0))
add("cylinder", WOOD, (0, 0, 0.6), (0.025, 0.025, 0.6), parent=torch2, vertices=8)
t2f = add("cone", FLAME, (0, 0, 1.3), (1, 1, 1), parent=torch2, vertices=12, radius1=0.07, radius2=0, depth=0.25)
t2f["s0"] = tuple(t2f.scale)
t2l = light("POINT", (0, 0, 1.35), 120, (1, 0.6, 0.28), 0.12, torch2)
pit_lamp = light("POINT", (34.3, -5.2, -1.2), 45, (1, 0.7, 0.4), 0.1)
light("POINT", (34.5, -7.5, -1.0), 60, (1, 0.72, 0.45), 0.5)  # torchlight on the cut face
for i, m in enumerate(rope_men):
    place(m, T0["pit"], m["root"].location.xy[:], math.radians(-90 if i == 0 else 90))
    pose(m, T0["pit"], arms=(55, 55), lean=20, interp="CONSTANT")
pose(digger, T0["pit"], arms=(20, 40), interp="CONSTANT")
place(digger, T0["pit"], (35.65, -3.35), math.radians(150))
for p in (digger, *rope_men):  # nobody at the pit in the morning shots
    place(p, T0["air"], (-70, -30))
key(father, "rotation_euler", T0["pit"], Euler((0, 0, math.pi / 2)), "CONSTANT")
z0, z1 = 0.55, -DEPTH + 0.18
for f, z in ((T0["pit"], z0), (F("pit", 0.6), z0), (F("pit", 4.6), z1)):
    key(father, "location", f, Vector((34.5, -4.5, z)), "BEZIER")
    for r, sx in zip(ropes, (-0.75, 0.75)):
        top = 0.95
        key(r, "location", f, Vector((34.5 + sx, -4.5, (top + z) / 2)), "BEZIER")
        key(r, "scale", f, Vector((r["s0"][0], r["s0"][1], max((top - z) / 2, 0.01))), "BEZIER")
key(father, "location", F("pit", 4.6) + 1, Vector((34.5, -4.5, z1)), "CONSTANT")
shot("pit", ((34.5, -12.6, 0.2), (34.5, -4.5, -0.45), 34), ((34.5, -11.6, 0.0), (34.5, -4.5, -0.6), 36), 6.5)

# 10 air: morning inside; bedding and clothes hung by the fire, herbs smoking in a bowl
tod(T0["air"], "day")
for o in airing:
    key(o, "scale", T0["air"], S(o, 1), "CONSTANT")
for o in ropes:
    key(o, "scale", T0["air"], S(o, 0.001), "CONSTANT")
key(fire_light.data, "energy", T0["air"], 160, "CONSTANT")
flicker(fire_light, 160, (T0["air"], LAST("air")), fire_flames)
for i, pf in enumerate(puffs):
    for c in range(3):
        f0 = T0["air"] + i * 12 + c * 60
        key(pf, "location", f0, Vector((bowl.x, bowl.y, 0.65)), "CONSTANT")
        key(pf, "scale", f0, Vector((0.05,) * 3), "LINEAR")
        key(pf, "location", f0 + 1, Vector((bowl.x, bowl.y, 0.65)), "LINEAR")
        key(pf, "location", f0 + 59, Vector((bowl.x + random.uniform(-0.2, 0.2), bowl.y + 0.3, 1.9)), "CONSTANT")
        key(pf, "scale", f0 + 59, Vector((0.16,) * 3), "CONSTANT")
place(you, T0["air"], (-1.0, 7.9), math.radians(90))
pose(you, T0["air"], arms=(10, 50), lean=5, interp="CONSTANT")
pose(you, F("air", 2.0), arms=(10, 70), lean=8)
pose(you, F("air", 4.0), arms=(10, 45), lean=5)
pose(you, LAST("air"), arms=(10, 45), lean=5, interp="CONSTANT")
shot("air", ((2.5, 5.0, 1.75), (-1.9, 7.5, 1.2), 22), ((2.3, 5.4, 1.65), (-1.9, 7.9, 1.2), 24), 3.5)

# 11 open: four weeks later, a bright morning; the watchman leaves, the cross comes off, the door opens
tod(T0["open"], "dawn")
key(lantern_light.data, "energy", T0["open"], 0, "CONSTANT")
key(fire_light.data, "energy", T0["open"], 0, "CONSTANT")
key(torch_light.data, "energy", T0["open"], 0, "CONSTANT")
key(cart_light.data, "energy", T0["open"], 0, "CONSTANT")
place(watchman, T0["open"], (0.2, 3.0), math.pi)
walk(watchman, F("open", 0.3), F("open", 3.5), (0.2, 3.0), (6.5, 1.5), arms=(10, 12))
for o in (CROSS_V, CROSS_H, SIGN, WORDS):
    key(o, "scale", F("open", 1.0), S(o, 1), "BEZIER")
    key(o, "scale", F("open", 1.6), S(o, 0.001), "CONSTANT")
key(door, "rotation_euler", F("open", 2.0), Euler((0, 0, 0)), "BEZIER")
key(door, "rotation_euler", F("open", 2.8), Euler((0, 0, math.radians(95))), "CONSTANT")
place(you, T0["open"], (-1.0, 5.0), math.pi)
pose(you, T0["open"], interp="CONSTANT")
walk(you, F("open", 2.6), LAST("open"), (-1.0, 5.0), (-1.0, 2.6))
shot("open", ((-4.6, -1.8, 1.25), (-1.0, 4.0, 1.5), 28), ((-3.4, -1.0, 1.4), (-1.0, 3.6, 1.5), 30), 4.0)

# 12 end: rise over the rooftops toward the churchyard
tod(T0["end"], "dawn")
place(you, T0["end"], (-1.0, 2.6), math.pi)
shot("end", ((-3.0, -2.0, 2.0), (4.0, 4.0, 3.0), 24), ((4.0, -14.0, 24.0), (34.0, 0.0, 0.0), 28), 11.0)

# Keep the night-only lights dark in daylight shots before the cart arrives
for lt in (torch_light, cart_light):
    key(lt.data, "energy", 1, 0, "CONSTANT")
    key(lt.data, "energy", T0["cart"], 90 if lt is torch_light else 25, "CONSTANT")
key(lantern_light.data, "energy", 1, 0, "CONSTANT")
key(fire_light.data, "energy", 1, 0, "CONSTANT")
flicker(candle, 14, (1, LAST("wrap")), [candle_flame])
key(candle.data, "energy", T0["air"], 0, "CONSTANT")
flicker(torch_light, 90, (T0["cart"], LAST("window")), [torch_flame])
flicker(t2l, 120, (T0["pit"], LAST("pit")), [t2f])

if opt.get("probe"):
    for name in T0:
        print("PROBE", name, T0[name], LAST(name))
    print("PROBE length", LENGTH, "objects", len(scn.objects))
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import scenecheck
    scenecheck.check([(k, T0[k], LAST(k)) for k in T0])
else:
    bpy.ops.render.render(animation=True)
