"""How a skyscraper stops swaying, told fast: the ball first, then one fix at a time, then the real tower.
Three sets share one city: a cutaway tower at the origin (front face y = 0 open), a plain/notched pair at x = TWIN and a
Taipei 101 style tower at x = TP. Units: 1 = 1 m. The towers bend (a chain of 16 m segments) in the x-z plane; every camera
looks from -y and the wind streaks stay behind the towers. Sway is exaggerated so it reads on a phone.
Run: blender -b -P studio/blender/sway2.py -- --out renders --start 1 --end 1200 [--samples 16] [--res 1080]
"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
from mathutils import Euler, Vector  # noqa: E402

import clay  # noqa: E402
from clay import F, LAST, T0, Sky, add, bsdf, empty, finish, hide, key, light, mat, mesh, person, pop, pose, revolve, show, yaw_to  # noqa: E402

# ---- Timeline: seconds per line (voice + a breath), and where each line cuts to its next shot ----
DUR = [("hook", 4.37), ("storm", 3.80), ("frame", 2.80), ("notch", 4.83), ("ball", 4.33), ("absorb", 4.53), ("taipei", 4.87), ("cta", 3.23)]
CUTS = {"hook": [2.3], "storm": [2.35], "frame": [1.6], "notch": [1.3, 3.0, 3.95], "ball": [1.25, 2.6], "absorb": [1.95, 3.7],
        "taipei": [1.9, 3.35], "cta": [1.7]}
LENGTH = clay.setup(DUR, seed=8)
scn, FPS = clay.scn, clay.FPS
scn.cycles.sample_clamp_indirect = 4.0
TWIN, TP = -4000.0, 4000.0


def shots(name):
    """[(first frame, last frame)] of each shot in a line."""
    t = [0, *CUTS[name], None]
    return [(F(name, a), LAST(name) if b is None else F(name, b) - 1) for a, b in zip(t, t[1:])]


# ---------------------------------------------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------------------------------------------
YELLOW = (1.0, 0.72, 0.05)
hazed = []


def haze(m, dist=2600.0):
    """Blend far surfaces into the horizon colour (cheap aerial perspective: gives the city its scale)."""
    nt = m.node_tree
    out, surf = nt.nodes["Material Output"], nt.nodes["Principled BSDF"]
    cam_, div, ep, ex, em, mx = (nt.nodes.new("ShaderNode" + n) for n in ("CameraData", "Math", "Math", "Math", "Emission", "MixShader"))
    div.operation, ep.operation, ex.operation = "MULTIPLY", "EXPONENT", "SUBTRACT"
    div.inputs[1].default_value, ex.inputs[0].default_value = -1 / dist, 1.0
    nt.links.new(cam_.outputs["View Distance"], div.inputs[0])
    nt.links.new(div.outputs[0], ep.inputs[0])
    nt.links.new(ep.outputs[0], ex.inputs[1])
    nt.links.new(ex.outputs[0], mx.inputs[0])
    nt.links.new(surf.outputs[0], mx.inputs[1])
    nt.links.new(em.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs["Surface"])
    hazed.append(em.inputs["Color"])
    return m


def grid(name, pane, pane2, frame, w, h, line, rough=0.08, metal=0.75, flat=False, bias=-0.4, far=True, dist=2600.0):
    """Windows: reflective panes of two tints in a matt frame `line` wide per side, in metres of the object's own space."""
    m = mat(name, frame, bump=0, sss=0)
    nt, b = m.node_tree, bsdf(m)
    tc, br = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeTexBrick")
    br.offset = 0.0
    k = 0.1 / line  # the node's mortar size stops at 0.125, so scale everything to make it 0.1
    for n, v in (("Color1", (*pane, 1)), ("Color2", (*pane2, 1)), ("Mortar", (*frame, 1)), ("Scale", k), ("Mortar Size", 0.1),
                 ("Mortar Smooth", 0.0), ("Bias", bias), ("Brick Width", w * k), ("Row Height", h * k)):
        br.inputs[n].default_value = v
    if flat:
        nt.links.new(tc.outputs["Object"], br.inputs["Vector"])
    else:
        sep, plus, com = (nt.nodes.new("ShaderNode" + n) for n in ("SeparateXYZ", "Math", "CombineXYZ"))
        nt.links.new(tc.outputs["Object"], sep.inputs[0])
        nt.links.new(sep.outputs["X"], plus.inputs[0])
        nt.links.new(sep.outputs["Y"], plus.inputs[1])
        nt.links.new(plus.outputs[0], com.inputs["X"])
        nt.links.new(sep.outputs["Z"], com.inputs["Y"])
        nt.links.new(com.outputs[0], br.inputs["Vector"])
    nt.links.new(br.outputs["Color"], b.inputs["Base Color"])
    for sock, pane_v, frame_v in (("Roughness", rough, 0.7), ("Metallic", metal, 0.0)):
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = pane_v, frame_v
        nt.links.new(br.outputs["Fac"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], b.inputs[sock])
    return haze(m, dist) if far else m


def rim_glow(m, power=2.5, ball=False):
    """Emission on the silhouette edge only; returns the socket whose value sets its strength."""
    nt, b = m.node_tree, bsdf(m)
    lw, pw, mul = nt.nodes.new("ShaderNodeLayerWeight"), nt.nodes.new("ShaderNodeMath"), nt.nodes.new("ShaderNodeMath")
    pw.operation, mul.operation = "POWER", "MULTIPLY"
    pw.inputs[1].default_value, mul.inputs[1].default_value = power, 0.0
    if ball:  # the plates' own normals would stripe the rim: use the sphere's
        tc, vt = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeVectorTransform")
        vt.vector_type, vt.convert_from, vt.convert_to = "NORMAL", "OBJECT", "WORLD"
        nt.links.new(tc.outputs["Object"], vt.inputs[0])
        nt.links.new(vt.outputs[0], lw.inputs["Normal"])
    nt.links.new(lw.outputs["Facing"], pw.inputs[0])
    nt.links.new(pw.outputs[0], mul.inputs[0])
    nt.links.new(mul.outputs[0], b.inputs["Emission Strength"])
    b.inputs["Emission Color"].default_value = (*YELLOW, 1)
    return mul.inputs[1]


def glow(sock, f0, f1, strength):
    for f, v in ((f0, 0.0), (f0 + 5, strength), (f1 - 6, strength), (f1, 0.0)):
        key(sock, "default_value", f, v, "BEZIER")


CONC = mat("concrete", (0.5, 0.49, 0.46), rough=0.8, bump=0.2, sss=0)
SLAB = mat("slab", (0.74, 0.72, 0.68), rough=0.7, bump=0.1, sss=0)
ROOM = mat("room", (0.05, 0.055, 0.065), rough=0.28, bump=0, sss=0)
SCREEN = mat("screen", (0.25, 0.6, 1.0), emit=2.5, bump=0)
STEEL = mat("steel", (0.56, 0.58, 0.62), rough=0.26, metal=1.0, bump=0.05, sss=0)
CABLE = mat("cable", (0.4, 0.41, 0.44), rough=0.3, metal=1.0, bump=0, sss=0)
DESK = mat("desk", (0.42, 0.26, 0.14), rough=0.5, bump=0, sss=0)
LAMP = mat("lamp", (1.0, 0.78, 0.5), emit=5, bump=0)
CURTAIN = grid("curtain", (0.26, 0.46, 0.6), (0.45, 0.66, 0.76), (0.07, 0.08, 0.09), 3.0, 3.2, 0.14, rough=0.12, metal=0.6, far=False)
JADE = grid("jade", (0.03, 0.24, 0.24), (0.12, 0.46, 0.42), (0.03, 0.12, 0.12), 5.0, 4.2, 0.4, rough=0.1, metal=0.75, dist=9000)
def lit_windows(m, w, h, share=0.93, strength=0.8):
    """Light a random few of the panes from inside."""
    nt, b = m.node_tree, bsdf(m)
    tc, sep, plus, com, snap, noise, gt, mul = (nt.nodes.new("ShaderNode" + n) for n in (
        "TexCoord", "SeparateXYZ", "Math", "CombineXYZ", "VectorMath", "TexWhiteNoise", "Math", "Math"))
    snap.operation, snap.inputs[1].default_value = "SNAP", (w, h, 1)
    gt.operation, gt.inputs[1].default_value = "GREATER_THAN", share
    mul.operation, mul.inputs[1].default_value = "MULTIPLY", strength
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    nt.links.new(sep.outputs["X"], plus.inputs[0])
    nt.links.new(sep.outputs["Y"], plus.inputs[1])
    nt.links.new(plus.outputs[0], com.inputs["X"])
    nt.links.new(sep.outputs["Z"], com.inputs["Y"])
    nt.links.new(com.outputs[0], snap.inputs[0])
    nt.links.new(snap.outputs[0], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Value"], gt.inputs[0])
    nt.links.new(gt.outputs[0], mul.inputs[0])
    nt.links.new(mul.outputs[0], b.inputs["Emission Strength"])
    b.inputs["Emission Color"].default_value = (1, 0.5, 0.14, 1)


lit_windows(JADE, 5.0, 4.2)
JADE2 = haze(mat("jade_trim", (0.5, 0.62, 0.56), rough=0.3, metal=0.8, bump=0, sss=0), 9000)
CITY = [grid("city0", (0.06, 0.09, 0.12), (0.14, 0.17, 0.2), (0.55, 0.5, 0.44), 3.4, 3.4, 0.75),
        grid("city1", (0.05, 0.07, 0.1), (0.75, 0.5, 0.24), (0.36, 0.33, 0.32), 4.0, 3.6, 0.9, bias=-0.85),
        grid("city2", (0.12, 0.2, 0.27), (0.18, 0.28, 0.35), (0.2, 0.22, 0.24), 2.8, 3.6, 0.28),
        grid("city3", (0.07, 0.08, 0.1), (0.12, 0.13, 0.15), (0.62, 0.42, 0.3), 3.0, 3.3, 0.8),
        grid("city4", (0.08, 0.1, 0.13), (0.16, 0.18, 0.2), (0.68, 0.66, 0.62), 6.0, 3.5, 0.7)]
GROUND = grid("ground", (0.3, 0.31, 0.29), (0.2, 0.28, 0.16), (0.09, 0.09, 0.1), 80, 80, 7.0, rough=0.9, metal=0, flat=True, bias=-0.5)
WIND = mat("wind", (0.9, 0.95, 1.0), emit=1.1, bump=0, alpha=0.5)
GHOST = mat("ghost", (0.1, 0.8, 1.0), emit=2.2, bump=0)
RED = mat("red_arrow", (1.0, 0.02, 0.01), emit=1.3, bump=0)
GOLD_UI = mat("gold_arrow", (1.0, 0.55, 0.0), emit=1.5, bump=0)
BRACE = mat("brace", (0.85, 0.16, 0.04), rough=0.3, metal=0.5, bump=0, sss=0)
NOTCH = mat("notch", (0.2, 0.3, 0.36), rough=0.1, metal=0.7, bump=0, sss=0)
EDGE = mat("edge", (1.0, 0.6, 0.05), emit=1.6, bump=0)
PISTON = mat("piston", (0.75, 0.1, 0.06), rough=0.25, metal=0.6, bump=0, sss=0)
GOLD = mat("gold", (1.0, 0.62, 0.12), rough=0.3, metal=1.0, bump=0, sss=0)
BALL_GLOW, PISTON_GLOW, BRACE_GLOW, NOTCH_GLOW = rim_glow(GOLD, ball=True), rim_glow(PISTON, 1.0), rim_glow(BRACE, 0.4), rim_glow(NOTCH, 0.3)

# ---------------------------------------------------------------------------------------------------------------
# Sky: a low sun from the front left, so every building throws a long shadow; streaky clouds to reflect in the glass
# ---------------------------------------------------------------------------------------------------------------
AZ = -52
sky = Sky({  # horizon, zenith, strength, stars, sun energy, sun colour, elevation, azimuth, haze
    "dusk": ((1.0, 0.6, 0.34), (0.2, 0.34, 0.6), 1.0, 0.0, 9.0, (1, 0.72, 0.44), 15, AZ, (0.85, 0.6, 0.45, 1)),
    "storm": ((0.62, 0.5, 0.44), (0.2, 0.25, 0.34), 1.0, 0.0, 8.0, (1, 0.74, 0.5), 15, AZ, (0.42, 0.38, 0.38, 1)),
    "black": ((0.5, 0.44, 0.44), (0.13, 0.17, 0.25), 1.0, 0.0, 6.5, (1, 0.76, 0.58), 15, AZ, (0.24, 0.24, 0.27, 1)),
})
sky.sun.data.angle = math.radians(1.2)
sky.extra = [(s, "default_value", 8) for s in hazed]
_wn = scn.world.node_tree
_c = {n: _wn.nodes.new("ShaderNode" + n) for n in ("TexCoord", "Mapping", "TexNoise", "ValToRGB", "MixRGB")}
_c["Mapping"].inputs["Scale"].default_value = (1.6, 1.6, 7.0)
_c["TexNoise"].inputs["Scale"].default_value, _c["TexNoise"].inputs["Detail"].default_value = 2.2, 8
_c["ValToRGB"].color_ramp.elements[0].position, _c["ValToRGB"].color_ramp.elements[1].position = 0.45, 0.75
_c["MixRGB"].blend_type = "SOFT_LIGHT"
_c["MixRGB"].inputs["Fac"].default_value = 0.65
_wn.links.new(_c["TexCoord"].outputs["Generated"], _c["Mapping"].inputs[0])
_wn.links.new(_c["Mapping"].outputs[0], _c["TexNoise"].inputs["Vector"])
_wn.links.new(_c["TexNoise"].outputs["Fac"], _c["ValToRGB"].inputs[0])
_wn.links.new(sky.add.outputs[0], _c["MixRGB"].inputs["Color1"])
_wn.links.new(_c["ValToRGB"].outputs[0], _c["MixRGB"].inputs["Color2"])
_wn.links.new(_c["MixRGB"].outputs[0], sky.bg.inputs["Color"])


# ---------------------------------------------------------------------------------------------------------------
# Geometry in real metres (so the window grids keep their size)
# ---------------------------------------------------------------------------------------------------------------
BOX_FACES = ((3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))


def boxes(name, items, m, parent=None, loc=(0, 0, 0)):
    """One mesh of many boxes [(x0, x1, y0, y1, z0, z1)]."""
    v, f = [], []
    for x0, x1, y0, y1, z0, z1 in items:
        n = len(v)
        v += [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        f += [tuple(n + i for i in q) for q in BOX_FACES]
    o = mesh(name, v, f, m, parent)
    o.location = loc
    return o


def beam(name, pairs, r, m, parent=None):
    """One mesh of square bars between point pairs."""
    v, f = [], []
    for a, b in pairs:
        a, b = Vector(a), Vector(b)
        d = (b - a).normalized()
        u = d.cross(Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))).normalized()
        w = d.cross(u)
        n = len(v)
        for p in (a, b):
            v += [tuple(p + u * r * i + w * r * j) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        f += [tuple(n + i for i in q) for q in BOX_FACES]
    return mesh(name, v, f, m, parent)


def plan(half, notch):
    """A square outline with its corners notched back by `notch`."""
    a, b = half, half - notch
    if not notch:
        return [(-a, -a), (a, -a), (a, a), (-a, a)]
    return [(-b, -a), (b, -a), (b, -b), (a, -b), (a, b), (b, b), (b, a), (-b, a), (-b, b), (-a, b), (-a, -b), (-b, -b)]


def loft(name, sections, m, parent=None, loc=(0, 0, 0)):
    """A closed tower piece from [(z, outline)] sections with equal point counts."""
    n = len(sections[0][1])
    v = [(x, y, z) for z, o in sections for x, y in o]
    f = [(s * n + i, s * n + (i + 1) % n, (s + 1) * n + (i + 1) % n, (s + 1) * n + i) for s in range(len(sections) - 1) for i in range(n)]
    f += [tuple(range(n))[::-1], tuple((len(sections) - 1) * n + i for i in range(n))]
    o = mesh(name, v, f, m, parent)
    o.location = loc
    return o


# ---------------------------------------------------------------------------------------------------------------
# The cutaway tower: 30 floors of 3.2 m, six segments that bend like a chain
# ---------------------------------------------------------------------------------------------------------------
W, FL, SEG, NS = 12.0, 3.2, 16.0, 6
H, D = SEG * NS, 24.0
FLOOR_Z = SEG * 5  # the viewing floor under the ball


def chain(name, x=0.0, y=0.0):
    segs = []
    for k in range(NS):
        segs.append(empty(f"{name}{k}", (x, y, 0) if k == 0 else (0, 0, SEG), parent=segs[-1] if segs else None))
    return segs


tower = chain("seg")
braces = []
for k, sg in enumerate(tower):
    slabs, lamps, desks = [], [], []
    for j in range(5):
        z = j * FL
        if k == 5 and j:  # the top floors are open in the middle, where the ball hangs
            slabs += [(-W, -8.5, 0, D, z - 0.3, z), (8.5, W, 0, D, z - 0.3, z), (-8.5, 8.5, 20.5, D, z - 0.3, z)]
            lamps += [(-11, -9, 2, 2.3, z - 0.42, z - 0.3), (9, 11, 2, 2.3, z - 0.42, z - 0.3), (-7, 7, 21.5, 21.8, z - 0.42, z - 0.3)]
        else:
            slabs += [(-W, W, 0, D, z - 0.3, z)]
        if k < 5:
            lamps += [(x, x + 3.4, y, y + 0.35, z + FL - 0.42, z + FL - 0.3) for x in (-10.5, -5, 1.6, 7) for y in (2.5, 6.5)]
        if k < 4:
            desks += [(x, x + 1.8, y, y + 0.8, z + 0.68, z + 0.76) for x in (-10, -5, 1.5, 6.5) for y in (2.0, 4.6)]
            desks += [(x + 0.1, x + 1.7, y + 0.3, y + 0.36, z, z + 0.68) for x in (-10, -5, 1.5, 6.5) for y in (2.0, 4.6)]
    boxes("slabs", slabs, ROOM if k == 5 else SLAB, sg)
    boxes("lamps", lamps, LAMP, sg)
    if k == 4:  # the floor we visit: desks with lit screens behind the workers
        boxes("desks", [(x, x + 2.2, 6.2, 7.2, 2 * FL + 0.68, 2 * FL + 0.76) for x in (-4.6, -1.4, 1.8)]
              + [(x + dx, x + dx + 0.07, 6.3, 7.1, 2 * FL, 2 * FL + 0.7) for x in (-4.6, -1.4, 1.8) for dx in (0.05, 2.08)], DESK, sg)
        boxes("screens", [(x + 0.55, x + 1.65, 6.6, 6.64, 2 * FL + 0.9, 2 * FL + 1.55) for x in (-4.6, -1.4, 1.8)], SCREEN, sg)
    if k == 4:
        boxes("wall", [(-4.05, 4.05, 8.9, 9.0, 2 * FL, 3 * FL - 0.3)], mat("wall_paint", (0.07, 0.2, 0.26), rough=0.6, bump=0, sss=0), sg)
        boxes("poster", [(-2.9, -0.9, 8.85, 8.9, 2 * FL + 1.3, 2 * FL + 2.5), (0.7, 2.9, 8.85, 8.9, 2 * FL + 1.3, 2 * FL + 2.5)], mat("poster", (0.9, 0.55, 0.2), bump=0, sss=0), sg)
    if desks:
        boxes("desks", desks, DESK, sg)
    if k < 5:
        boxes("core", [(-4, 4, 9, 16, -0.6, SEG - 0.4)], CONC, sg)
    spots = [(-11.6, 0.4), (11.6, 0.4)] + [(x, D - 0.5) for x in (-11.6, -6, 0, 6, 11.6)] + [(x, y) for x in (-11.6, 11.6) for y in (6, 12, 18)]
    boxes("cols", [(x - 0.35, x + 0.35, y - 0.35, y + 0.35, -0.6, SEG) for x, y in spots], STEEL, sg)
    boxes("glass", [(-W, W, D - 0.2, D, -0.6, SEG), (-W, -W + 0.2, 0, D, -0.6, SEG), (W - 0.2, W, 0, D, -0.6, SEG)], CURTAIN, sg)
    pairs = []
    for x0, x1 in ((-11.5, 0), (0, 11.5)):  # steel X-braces across the open front and the sides
        pairs += [((x0, -0.2, 0.2), (x1, -0.2, SEG - 0.2)), ((x0, -0.26, SEG - 0.2), (x1, -0.26, 0.2))]
    for x in (-W - 0.2, W + 0.2):
        pairs += [((x, 0.5, 0.2), (x, D - 0.5, SEG - 0.2)), ((x * 1.005, 0.5, SEG - 0.2), (x * 1.005, D - 0.5, 0.2))]
    b = beam("brace", pairs, 0.42, BRACE, sg)
    hide(b, 1)
    braces.append(b)
top = tower[5]
boxes("ceiling", [(-W, W, 0, D, SEG - 0.3, SEG)], mat("ceiling", (0.05, 0.055, 0.065), rough=0.75, bump=0, sss=0), top)  # matt: a glossy one mirrors the cables as kinks
boxes("roof", [(-W + 2, W - 2, 3, D - 3, SEG, SEG + 2.2)], CONC, top)
add("cylinder", STEEL, (-9, 20, SEG + 8), (0.35, 0.35, 8), parent=top, vertices=16)

# The damper: an 18 ft (5.5 m) ball on cables, swinging about a pivot under the roof
BALL_R, CABLE_L = 2.74, 8.2
PIV = Vector((0, 12, SEG - 0.4))
rig = empty("rig", parent=top)  # carries the ball when it is lowered in
pivot = empty("pivot", PIV, parent=rig)
LAYERS = 23  # the real ball is a stack of thick steel plates
prof = [(0.0, -BALL_R)]
for i in range(LAYERS):
    z0, z1 = (BALL_R * (2 * j / LAYERS - 1) for j in (i, i + 1))
    rr = math.sqrt(BALL_R ** 2 - ((z0 + z1) / 2) ** 2)
    prof += [(rr - 0.05, z0), (rr, z0 + 0.05), (rr, z1 - 0.05), (rr - 0.05, z1)]
ball_obj = revolve("ball", prof + [(0.0, BALL_R)], GOLD, segs=128, parent=pivot, loc=(0, 0, -CABLE_L))
for poly in ball_obj.data.polygons:
    poly.use_smooth = True
ball_obj.modifiers.new("split", "EDGE_SPLIT").split_angle = math.radians(30)
add("torus", STEEL, (0, 0, -CABLE_L - 1.5), (1, 1, 1), parent=pivot, major_radius=2.42, minor_radius=0.2, major_segments=64, minor_segments=14)
add("torus", STEEL, (0, 0, -CABLE_L + 1.7), (1, 1, 1), parent=pivot, major_radius=2.25, minor_radius=0.14, major_segments=64, minor_segments=14)
lifts = []
for k in range(8):
    a = 2 * math.pi * k / 8 + 0.2
    t, b = Vector((2.5 * math.cos(a), 2.5 * math.sin(a), 0)), Vector((2.25 * math.cos(a), 2.25 * math.sin(a), -CABLE_L + 1.7))
    up = t + (t - b).normalized() * 1.8  # runs on into the roof, so no cable ends in mid-air when the ball swings
    lift = Vector((t.x, t.y, 45))  # and up out of frame while the ball is lowered in
    for end, name in ((up, "cable"), (lift, "lift")):
        c = add("cylinder", CABLE, (end + b) / 2, (0.1, 0.1, (b - end).length / 2), parent=pivot, vertices=12)
        c.rotation_euler = (b - end).to_track_quat("Z", "Y").to_euler()
        if name == "lift":
            lifts.append(c)
dampers = empty("dampers", parent=top)
pistons = []
for k in range(8):
    a = 2 * math.pi * k / 8 + math.pi / 8
    p = empty("piston", parent=dampers)
    outer = add("cylinder", PISTON, (0, 0, 0), (0.42, 0.42, 1), parent=p, vertices=24)
    rod = add("cylinder", STEEL, (0, 0, 0), (0.2, 0.2, 1), parent=p, vertices=16)
    add("cylinder", STEEL, (7.0 * math.cos(a), 12 + 7.0 * math.sin(a), 0.12), (0.8, 0.8, 0.12), parent=dampers, vertices=24)
    pistons.append((a, p, outer, rod))
for x, y, e in ((-6.5, 1.5, 11000), (6.5, 3, 6000)):  # two warm spots on the ball; the room stays dark
    sp = light("SPOT", (x, y, 14.5), e, (1, 0.84, 0.6), 0.5, top)
    sp.data.spot_size, sp.data.spot_blend = math.radians(62), 0.6
    sp.rotation_euler = (Vector((0, 12, 7.0)) - Vector((x, y, 14.5))).to_track_quat("-Z", "Y").to_euler()
rimlight = light("AREA", (0, 20, 14), 2500, (0.55, 0.75, 1.0), 8, top)  # a cool edge on the ball's far side
rimlight.rotation_euler = (math.radians(-100), 0, 0)
fill = light("AREA", (-10, -30, 92), 2500, (1, 0.86, 0.7), 20)
fill.rotation_euler = (math.radians(90), 0, math.radians(-15))

# People: office workers who turn green, and visitors at the railing under the ball
WORK_SKIN = [(0.86, 0.62, 0.51), (0.86, 0.62, 0.52), (0.86, 0.62, 0.53)]
workers = [person("w1", (0.16, 0.26, 0.5), (-0.65, 3.9, 2 * FL), yaw=math.pi - 0.3, skin=WORK_SKIN[0]),
           person("w2", (0.55, 0.16, 0.14), (0.4, 3.0, 2 * FL), yaw=math.pi + 0.2, skin=WORK_SKIN[1]),
           person("w3", (0.75, 0.7, 0.6), (1.35, 4.0, 2 * FL), yaw=math.pi + 0.4, skin=WORK_SKIN[2])]
for p in workers:
    p["root"].parent = tower[4]
    lip = [(-0.04, 0.112, -0.02), (-0.018, 0.122, 0), (0.018, 0.122, 0), (0.04, 0.112, -0.02)]
    beam("frown", zip(lip, lip[1:]), 0.007, mat("mouth", (0.12, 0.02, 0.02), bump=0), p["torso"]).location = (0, 0, 1.55 - clay.HIP)
guests = empty("guests", parent=top)
visitors = []
for i, (x, coat) in enumerate(((-3.3, (0.75, 0.4, 0.12)), (-2.3, (0.12, 0.35, 0.55)), (1.6, (0.6, 0.12, 0.2)), (2.7, (0.2, 0.42, 0.24)),
                               (3.6, (0.8, 0.78, 0.7)))):
    v = person(f"v{i}", coat, (x, 3.0 + 0.3 * (i % 2), 0), yaw=yaw_to((x, 3), (0, 12)), hair=((0.05, 0.04, 0.03), (0.2, 0.12, 0.07))[i % 2])
    v["root"].parent = guests
    visitors.append(v)
boxes("rail", [(-8.4, 8.4, 4.4, 4.5, 1.02, 1.1), (-8.4, 8.4, 4.4, 4.5, 0.5, 0.55)] + [(x, x + 0.08, 4.4, 4.5, 0, 1.05) for x in range(-8, 9, 2)],
      STEEL, guests)
apron = boxes("apron", [(-30, 30, -60, 0, -0.3, 0)], ROOM, top)  # more floor, for the long-lens shots from outside
BAR = BALL_R * 0.75  # the bar is nearer the lens than the ball, so this is where its ends meet the edges on screen
width_bar = boxes("width", [(-BAR, BAR, -0.12, 0.12, -0.1, 0.1), (-BAR - 0.1, -BAR + 0.1, -0.12, 0.12, -0.7, 0.7),
                            (BAR - 0.1, BAR + 0.1, -0.12, 0.12, -0.7, 0.7)], GHOST, top, (0, 8.6, SEG - 0.4 - CABLE_L))

# ---------------------------------------------------------------------------------------------------------------
# The pair: the same tower with plain corners and with notched corners
# ---------------------------------------------------------------------------------------------------------------
GAP = 23.0
NT = 5.5
plain, notched = chain("plain", TWIN - GAP, 12), chain("notched", TWIN + GAP, 12)
chips = []
for k in range(NS):
    w = W - 0.05 * k  # no two segments share a surface where they overlap in a bend: that renders as black cracks
    loft("plain", [(-1.5, plan(w, 0)), (SEG, plan(w, 0))], CURTAIN, plain[k])
    loft("notched", [(-1.5, plan(w, NT)), (SEG, plan(w, NT))], CURTAIN, notched[k])
    beam("edges", [((sx * a, sy * b, -0.4), (sx * a, sy * b, SEG)) for sx in (-1, 1) for sy in (-1, 1)
                   for a, b in ((W, W - NT), (W - NT, W))], 0.3, EDGE, notched[k])  # the notch stays outlined so it reads far away
    for sx in (-1, 1):
        for sy in (-1, 1):  # the corner that gets cut away; its origin is the outer edge, so shrinking it carves the notch
            r = empty("chip", (sx * W, sy * W, 0), parent=notched[k])
            x, y = sorted((0, -sx * NT)), sorted((0, -sy * NT))
            boxes("chip", [(*x, *y, 0, SEG)], NOTCH, r)
            chips.append((k, r))
for s in (plain, notched):
    boxes("cap", [(-W + 4, W - 4, -W + 4, W - 4, SEG, SEG + 3)], CONC, s[5])

# ---------------------------------------------------------------------------------------------------------------
# Taipei 101: a tapering base, eight stacked flared segments, a stepped crown and a spire (508 m)
# ---------------------------------------------------------------------------------------------------------------
tp = empty("taipei", (TP, 0, 0))
loft("base", [(0, plan(34, 5)), (112, plan(23.5, 4))], JADE, tp)
boxes("base_trim", [(-25.5, 25.5, -25.5, 25.5, 110, 113.5), (-40, 64, -46, 46, 0, 24)], JADE2, tp)
M0, MH = 113.5, 33.6
for k in range(8):
    z = M0 + k * MH
    loft("module", [(0, plan(20.5, 3.2)), (MH - 3.2, plan(27, 4.2))], JADE, tp, (0, 0, z))
    loft("lip", [(0, plan(28.6, 4.4)), (1.4, plan(28.6, 4.4))], JADE2, tp, (0, 0, z + MH - 3.2))
    loft("neck", [(0, plan(21.5, 3.4)), (1.8, plan(21.5, 3.4))], JADE2, tp, (0, 0, z + MH - 1.8))
    for sx, sy in ((0, -1), (-1, 0), (1, 0)):  # the scroll ornament at the middle of each face
        o = add("cylinder", JADE2, (sx * 26.6, sy * 26.6, z + MH - 6.5), (3.0, 3.0, 0.9), parent=tp, vertices=32)
        o.rotation_euler = (math.pi / 2, 0, 0 if sy else math.pi / 2)
for sx, sy in ((0, -1), (-1, 0), (1, 0)):  # the big coins where the base meets the first segment
    o = add("torus", JADE2, (sx * 26.2, sy * 26.2, 104), (1, 1, 1), parent=tp, major_radius=6, minor_radius=1.1, major_segments=48, minor_segments=12)
    o.rotation_euler = (math.pi / 2, 0, 0 if sy else math.pi / 2)
zc = M0 + 8 * MH
loft("crown1", [(0, plan(17, 2.6)), (18, plan(19, 2.8))], JADE, tp, (0, 0, zc))
boxes("crown_trim", [(-20, 20, -20, 20, zc + 18, zc + 19.5), (-13, 13, -13, 13, zc + 37, zc + 38.5)], JADE2, tp)
loft("crown2", [(0, plan(11, 1.8)), (17.5, plan(12, 2))], JADE, tp, (0, 0, zc + 19.5))
add("cylinder", JADE2, (0, 0, zc + 46), (5.5, 5.5, 8), parent=tp, vertices=32)
for r, dz, hh in ((3.4, 54, 14), (2.2, 68, 16), (1.0, 84, 41.5)):
    add("cylinder", JADE2, (0, 0, zc + dz + hh / 2), (r, r, hh / 2), parent=tp, vertices=24)
BALL_AT = M0 + 7.35 * MH  # the ball hangs between the 87th and 92nd floors
marker = empty("marker", (TP, -29.5, BALL_AT))
add("uv_sphere", mat("core_glow", YELLOW, emit=9, bump=0), (0, 0, 0), (4.6, 1.2, 4.6), parent=marker, segments=40, ring_count=20)
ringo = add("torus", mat("ring_glow", YELLOW, emit=6, bump=0), (0, -0.5, 0), (1, 1, 1), parent=marker, major_radius=11, minor_radius=0.9,
            major_segments=64, minor_segments=12)
ringo.rotation_euler = (math.pi / 2, 0, 0)

# ---------------------------------------------------------------------------------------------------------------
# The city: 80 m blocks with 14 m streets; the same buildings instanced around each set
# ---------------------------------------------------------------------------------------------------------------
boxes("ground", [(-9000, 9000, -3000, 5000, -1, 0)], GROUND)
protos = []
for i in range(30):
    w, d, h = random.uniform(22, 30), random.uniform(22, 30), random.choice((14, 18, 24, 30, 38, 46, 58))
    items = [(-w / 2, w / 2, -d / 2, d / 2, 0, h), (-w / 4, w / 6, -d / 5, d / 4, h, h + 3.5)]
    if i % 3 == 0:
        items.append((-w / 2 + 4, w / 2 - 4, -d / 2 + 4, d / 2 - 4, h, h + 9))
    o = boxes("proto", items, CITY[i % len(CITY)], None, (0, 0, -500))
    protos.append((o.data, h))


def city(cx, keep, half=13, depth=(-4, 22), tall=1.0):
    """keep(x, y, h) -> False where a building would block the view."""
    for i in range(-half, half):
        for j in range(*depth):
            for dx in (23, 57):
                for dy in (23, 57):
                    x, y = i * 80 + dx, j * 80 + dy
                    data, h = random.choice(protos)
                    s = tall * (1.0 + 0.5 * random.random() * (j > 6))
                    if random.random() < 0.06 or not keep(x, y, h * s):
                        continue
                    o = bpy.data.objects.new("bld", data)
                    scn.collection.objects.link(o)
                    o.location, o.scale = (cx + x, y, 0), (1, 1, s)


def near_clear(x, y, h):
    return not (abs(x) < 75 and y < 70) and not (abs(x) < 220 and y < 60 and h > 26)


city(0, near_clear)
city(TWIN, near_clear)
city(TP, lambda x, y, h: not (-90 < x < 110 and -110 < y < 90) and not (y < -60 and abs(x) < 130 and h > 40) and not (-480 < y < -60 and -330 < x < 130 and h > 24), depth=(-9, 24), tall=1.1)

# ---------------------------------------------------------------------------------------------------------------
# Wind: thin streaks, always behind the towers as the camera sees them (every camera looks towards +y)
# ---------------------------------------------------------------------------------------------------------------
UNDER = Vector((0, 0, -300))
streaks = []
for _ in range(60):
    L, w = random.uniform(28, 60), random.uniform(0.09, 0.2)
    o = mesh("streak", [(-L / 2, 0, 0), (0, 0, -w), (L / 2, 0, 0), (0, 0, w)], [(0, 1, 2, 3)], WIND)
    key(o, "location", 1, UNDER, "CONSTANT")
    streaks.append(o)
_si = [0]


def gusts(f0, f1, cx, every=3, travel=16, zr=(15, 120), ys=(34, 90), reach=150, size=1.0):
    for f in range(f0 - travel, f1, every):
        o = streaks[_si[0] % len(streaks)]
        _si[0] += 1
        a, b = max(f, f0), min(f + travel, f1)
        if b - a < 3:
            continue
        y, z = random.uniform(*ys), random.uniform(*zr)
        for ff, hold in ((a, "LINEAR"), (b, "CONSTANT")):
            key(o, "location", ff, Vector((cx + reach * (2 * (ff - f) / travel - 1), y, z)), hold)
        key(o, "location", b + 1, UNDER, "CONSTANT")
        key(o, "scale", a, Vector((size, 1, size)), "CONSTANT")


# ---------------------------------------------------------------------------------------------------------------
# Motion, baked on every frame. A shot's last key is held, so motion blur never smears into the next shot.
# ---------------------------------------------------------------------------------------------------------------
PERIOD = 2.5
tilt = {f: 0.0 for f in range(1, LENGTH + 1)}  # degrees, + leans to +x
tw_p, tw_n = dict(tilt), dict(tilt)
ball = {f: (0.0, 0.0) for f in tilt}  # degrees from vertical, + to +x; + towards the camera
ends = {LAST(k) for k in T0} | {F(k, c) - 1 for k in T0 for c in CUTS[k]}


def smooth(s):
    s = min(max(s, 0.0), 1.0)
    return s * s * (3 - 2 * s)


def sway(shot, a0, a1, left=0.0, into=tilt, t=PERIOD):
    """Tilt through a shot, amplitude a0 -> a1, leaning furthest left `left` seconds in."""
    f0, f1 = shot
    for f in range(f0, f1 + 1):
        a = a0 + (a1 - a0) * smooth((f - f0) / max(f1 - f0, 1))
        into[f] = -a * math.cos(2 * math.pi * ((f - f0) / FPS - left) / t)


def wild(shot, start=0.0, big=22.0, deep=13.0):
    """The hook's hard swing, across the lens and towards it. start: where in the swing the shot begins (s)."""
    for f in range(shot[0], shot[1] + 1):
        w = 2 * math.pi * ((f - shot[0]) / FPS + start) / PERIOD
        ball[f] = (big * math.sin(w), deep * math.cos(w))


def against(shot, k):
    """The ball swings opposite the tower."""
    for f in range(shot[0], shot[1] + 1):
        ball[f] = (-k * tilt[f], 0.0)


def bulk(o, attr, vals):
    """Key many frames at once (keyframe_insert per frame is quadratic)."""
    fr = sorted(vals)
    key(o, attr, fr[0], vals[fr[0]], "LINEAR")
    for i in range(len(vals[fr[0]])):
        fc = next(c for c in o.animation_data.action.fcurves if c.data_path == attr and c.array_index == i)
        assert len(fc.keyframe_points) == 1, (o.name, attr)
        fc.keyframe_points.add(len(fr) - 1)
        for kp, f in zip(fc.keyframe_points, fr):
            kp.co = (f, vals[f][i])
            kp.interpolation = "CONSTANT" if f in ends else "LINEAR"
        fc.update()


def at_height(f, z, table=tilt):
    """World x, z of the tower's centre line at height z, as it bends on frame f."""
    x, zz, a = 0.0, 0.0, math.radians(table[f])
    for k in range(NS):
        step = max(z - k * SEG, 0) if k == NS - 1 else min(max(z - k * SEG, 0), SEG)
        x, zz = x + step * math.sin(a * k / 5), zz + step * math.cos(a * k / 5)
    return x, zz


camd = bpy.data.cameras.new("cam")
cam = bpy.data.objects.new("cam", camd)
scn.collection.objects.link(cam)
scn.camera = cam
camd.sensor_width, camd.clip_start, camd.clip_end = 36, 0.1, 8000
camd.dof.use_dof = True
cpos, crot, clens, cdist, cstop = {}, {}, {}, {}, {}


def shoot(shot, a, b, track=0.0, stop=11.0, shake=0.0):
    """Camera from a to b (position, look-at, lens); `track` follows that share of the tower's sway at the look-at height."""
    f0, f1 = shot
    prev = Euler()
    for f in range(f0, f1 + 1):
        s = (f - f0) / max(f1 - f0, 1)
        e = smooth(s) * 0.6 + 0.4 * s
        p, t = Vector(a[0]).lerp(Vector(b[0]), e), Vector(a[1]).lerp(Vector(b[1]), e)
        if track:
            x, _z = at_height(f, t.z)
            p.x, t.x = p.x + x * track, t.x + x * track
        if shake:
            p += Vector((math.sin(f * 1.7), 0, math.sin(f * 2.3 + 1))) * shake
        prev = (t - p).to_track_quat("-Z", "Y").to_euler("XYZ", prev)
        cpos[f], crot[f], clens[f], cdist[f], cstop[f] = p, prev, a[2] + (b[2] - a[2]) * e, (t - p).length, stop


def ghost(cx):
    """A dashed outline of where the upright tower stands."""
    it = [(x - 0.28, x + 0.28, -0.9, -0.6, i * 4.0, i * 4.0 + 2.5) for i in range(24) for x in (-W, W)]
    it += [(x, x + 2.5, -0.9, -0.6, H - 0.28, H + 0.28) for x in range(-12, 12, 4)]
    return boxes("ghost", it, GHOST, None, (cx, 0, 0))


ghosts = {0: ghost(0), -1: ghost(TWIN - GAP), 1: ghost(TWIN + GAP)}


def on(o, *spans):
    """Visible only during these shots."""
    hide(o, 1)
    for f0, f1 in spans:
        show(o, f0)
        hide(o, f1 + 1)


def arrow(m):
    v = [(0, -0.11), (0.6, -0.11), (0.6, -0.3), (1, 0), (0.6, 0.3), (0.6, 0.11), (0, 0.11)]
    n = len(v)
    return mesh("arrow", [(x, y, z) for y in (-0.06, 0.06) for x, z in v],
                [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] + [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)], m)


# ---------------------------------------------------------------------------------------------------------------
# The film
# ---------------------------------------------------------------------------------------------------------------
hk, st, fr, no, ba, ab, ta, ct = (shots(k) for k in ("hook", "storm", "frame", "notch", "ball", "absorb", "taipei", "cta"))
for k, n in (("hook", "storm"), ("storm", "storm"), ("frame", "storm"), ("notch", "dusk"), ("ball", "black"), ("absorb", "black"),
             ("taipei", "dusk"), ("cta", "storm")):
    sky(T0[k], n)
sky(no[3][0], "black")
sky(ta[1][0], "storm")

Z = FLOOR_Z
HOOK_CAM = ((1.6, 0.2, Z + 5.0), (0.0, 12, Z + 7.9), 28)
# 1 hook: the ball, swinging hard from frame 1; then the tower it hangs in, with the ball's place marked
wild(hk[0])
shoot(hk[0], HOOK_CAM, ((0.6, 1.4, Z + 4.8), (0.0, 12, Z + 7.9), 28), stop=8)
shoot(hk[1], ((TP - 120, -560, 250), (TP, 0, 300), 34), ((TP - 70, -330, 345), (TP, 0, 352), 42))
gusts(*hk[1], TP, 2, 14, zr=(180, 480), ys=(80, 260), reach=330, size=2.2)
# 2 storm: the tower leans far off its upright outline; then the people inside it
sway(st[0], 11, 13, left=0.5)
shoot(st[0], ((-34, -150, 10), (0, 12, 70), 36), ((-26, -138, 14), (0, 12, 73), 37))
gusts(*st[0], 0, 2)
sway(st[1], 13, 13, left=0.2, t=1.7)
shoot(st[1], ((0.4, 0.1, 71.8), (0.35, 4, 71.5), 27), ((0.4, 0.5, 71.8), (0.35, 4, 71.5), 27), track=1.0, stop=8)
for i, p in enumerate(workers):
    skin = bsdf(bpy.data.materials[f"skin{WORK_SKIN[i]}"]).inputs["Base Color"]
    key(skin, "default_value", st[1][0], (0.86, 0.62, 0.5, 1), "BEZIER")
    key(skin, "default_value", st[1][0] + 26, (0.42, 0.66, 0.22, 1), "CONSTANT")
    for n, f in enumerate(range(st[1][0], st[1][1] + 1, 8)):
        s = 1 if (n + i) % 2 else -1
        pose(p, f, arms=(60 + 30 * s, 60 - 30 * s) if i != 1 else (70, 70), legs=(16 * s, -16 * s), lean=(18 + 14 * s) if i != 1 else 34)
        key(p["body"], "rotation_euler", f, Euler((0, math.radians(13 * s), 0)))
# 3 frame: steel X-braces slam in from the ground up; it still leaves its outline
sway(fr[0], 12, 9, left=0.3)
for i, b in enumerate(braces):
    pop(b, fr[0][0] + 4 + 5 * i, 5)
glow(BRACE_GLOW, fr[0][0] + 2, fr[0][1], 1.6)
shoot(fr[0], ((40, -112, 22), (0, 12, 62), 31), ((24, -98, 50), (0, 12, 70), 30))
gusts(*fr[0], 0, 3)
sway(fr[1], 8.5, 8.5, left=0.35)
shoot(fr[1], ((-22, -74, 70), (0, 12, 78), 30), ((-16, -66, 72), (0, 12, 79), 30))
gusts(*fr[1], 0, 2)
# 4 notch: the corners are carved off; plain and notched sway side by side; a big storm still wins
for k, r in chips:
    f = no[0][0] + 5 + 4 * (NS - 1 - k)
    key(r, "scale", f, Vector((1, 1, 1)), "BEZIER")
    key(r, "scale", f + 8, Vector((0.001, 0.001, 1)), "CONSTANT")
glow(NOTCH_GLOW, no[0][0], no[0][1], 2.4)
shoot(no[0], ((TWIN + GAP - 62, -62, 122), (TWIN + GAP, 8, 76), 32), ((TWIN + GAP - 48, -66, 112), (TWIN + GAP, 8, 76), 32))
pair = (no[1][0], no[2][1])
for f in range(pair[0], pair[1] + 1):  # one full swing, then both strain at full lean while "up to 40%" is said
    t = (f - pair[0]) / FPS - 0.5
    lean = -math.cos(2 * math.pi * t / PERIOD) if t < PERIOD / 2 else 1 + 0.03 * math.sin(9 * (t - PERIOD / 2))
    tw_p[f], tw_n[f] = 20 * lean, 12 * lean  # 40% less, the wind-tunnel figure
shoot(no[1], ((TWIN, -205, 34), (TWIN, 12, 56), 36), ((TWIN, -198, 40), (TWIN, 12, 57), 36))
shoot(no[2], ((TWIN + 5, -170, 60), (TWIN + 5, 12, 74), 36), ((TWIN + 5, -162, 64), (TWIN + 5, 12, 76), 36))  # punch in on the tops
gusts(*no[1], TWIN, 2)
gusts(*no[2], TWIN, 2)
sway(no[3], 1, 1, left=0.4)  # a tease: the ball on its way down to the roof
key(rig, "location", no[3][0], Vector((0, 0, 33)), "LINEAR")
shoot(no[3], ((-2, -5.5, H + 4), (0, 12, H + 12.5), 29), ((-1.5, -5, H + 4), (0, 12, H + 10.5), 29))
gusts(*no[3], 0, 1, 12, zr=(95, 130))
# 5 ball: it lands in the top of the tower; then tower and ball against each other, with arrows
sway(ba[0], 5, 7, left=0.4)
for f in range(ba[0][0], ba[0][1] + 1):
    ball[f] = (-1.6 * tilt[f] * smooth((f - ba[0][0] - 10) / 20), 0.0)
for f, dz in ((1, 0), (ba[0][0] - 1, 16), (ba[0][0], 10), (ba[0][0] + 4, 0), (ba[0][0] + 7, 0.6), (ba[0][0] + 10, 0)):
    key(rig, "location", f, Vector((0, 0, dz)), "CONSTANT" if f == 1 else "LINEAR")
glow(BALL_GLOW, ba[0][0] + 4, ba[0][1], 5)
shoot(ba[0], ((-5, -12, Z + 5), (0, 12, Z + 8.6), 28), ((-2, -8, Z + 5.6), (0, 12, Z + 7.6), 28), track=0.8, stop=8)
for f in range(ba[1][0], ba[2][1] + 1):  # as it is said: leans left ... ball swings right ... pulls it back
    t = (f - T0["ball"]) / FPS
    tilt[f] = -12 * smooth((t - 1.25) / 0.75) + 12.6 * smooth((t - 3.45) / 0.8)
    ball[f] = (-5 * smooth((t - 1.35) / 0.6) + 31 * smooth((t - 2.55) / 0.7) - 22 * smooth((t - 3.6) / 0.7), 0.0)
shoot(ba[1], ((-3, -25, 85), (0, 12, 88), 41), ((-2, -24, 85), (0, 12, 88), 42), track=0.85)
shoot(ba[2], ((0, -24, 85), (0, 12, 88), 46), ((0, -23, 85), (0, 12, 88), 46), track=0.85)
gusts(*ba[2], 0, 2, zr=(70, 125))
gusts(*ba[1], 0, 2, zr=(70, 125))
# 6 absorb: the ball runs wild; red pistons grab it and the swing dies; the tower settles on its outline
wild(ab[0], start=0.3, big=32, deep=9)
sway(ab[0], 5, 5, left=0.6)
shoot(ab[0], ((-2.2, -2.5, Z + 3.4), (0, 12, Z + 7.6), 26), ((-1.4, -1.2, Z + 3.6), (0, 12, Z + 7.6), 26), shake=0.05)
for f in range(ab[1][0], ab[1][1] + 1):
    s = (f - ab[1][0]) / FPS
    ball[f] = (28 * math.exp(-5 * max(s - 1.1, 0)) * math.sin(2 * math.pi * (s + 0.4) / (PERIOD * 0.8)), 0.0)  # held the moment "grab" is said
sway(ab[1], 4, 1.5, left=0.6)
glow(PISTON_GLOW, ab[1][0], ab[1][1], 1.8)
shoot(ab[1], ((4.2, -5, Z + 7.2), (0, 12, Z + 4.8), 25), ((3.2, -3.8, Z + 6.6), (0, 12, Z + 4.9), 25))
sway(ab[2], 5, 0.4, left=0.1)
against(ab[2], 1.5)
shoot(ab[2], ((-28, -112, 40), (0, 12, 62), 33), ((-18, -84, 60), (0, 12, 72), 33))
gusts(*ab[2], 0, 2)
# 7 taipei: the real tower; its ball, measured; its visitors
shoot(ta[0], ((TP - 210, -330, 40), (TP, 0, 285), 27), ((TP - 60, -350, 50), (TP, 0, 305), 28))
for (f0, f1), side, deep in zip(ta[1:], (0, 15), (2, 0)):
    for f in range(f0, f1 + 1):
        s = math.sin(2 * math.pi * (f - ta[1][0]) / FPS / PERIOD)
        ball[f] = (side * s, deep * s)
shoot(ta[1], ((0.8, -3.5, Z + 5.2), (0, 12, Z + 6.6), 27), ((0.2, -1.8, Z + 5.6), (0, 12, Z + 6.6), 27), stop=8)
shoot(ta[2], ((2.0, -60, Z + 1.4), (0, 12, Z + 6.2), 145), ((1.0, -57, Z + 1.4), (0, 12, Z + 6.2), 145))
# 8 cta: standing right next to it as it swings; then the hook's first shot again, ending one frame before it began
wild(ct[0], big=16, deep=13)
shoot(ct[0], ((-1.5, -55, Z + 1.4), (0, 12, Z + 6.3), 145), ((-0.5, -51, Z + 1.4), (0, 12, Z + 6.3), 148))
wild(ct[1], start=-(ct[1][1] - ct[1][0] + 1) / FPS)
shoot(ct[1], ((2.6, -1.6, Z + 5.2), (0.0, 12, Z + 7.9), 28), HOOK_CAM, stop=8)

# What is visible when
on(pivot, hk[0], no[3], *ba, *ab, *ta[1:], *ct)
hide(dampers, 1)
pop(dampers, ab[1][0] + 6, 6)
hide(dampers, ct[1][0])  # as in the hook's first shot, so the loop matches
for c in lifts:
    on(c, no[3], ba[0])
on(guests, *ta[2:], ct[0])
on(apron, *ta[2:], ct[0])
on(width_bar, ta[1])
on(marker, hk[1])
for s, df in ((1.0, 0), (1.25, 10), (1.0, 20), (1.25, 30), (1.0, 40)):
    key(ringo, "scale", hk[1][0] + df, Vector((s, s, s)))
on(ghosts[0], st[0], fr[1], ba[1], ba[2], ab[2])
on(ghosts[-1], no[1], no[2])
on(ghosts[1], no[1], no[2])
for p in workers:
    on(p["root"], st[1])
for b in braces:  # the frame stays for the rest of the rounds, but not where it would cross the open ball room
    hide(b, ba[0][0] if b is braces[5] else ta[0][0])
for i, v in enumerate(visitors):
    for f in (ta[2][0], ct[0][0]):
        up = 125 if i in (1, 3) or f == ct[0][0] else 10
        pose(v, f, arms=(up - 100 * (i % 2), up))
        pose(v, f + 20, arms=(up - 85 * (i % 2), up + 12), lean=-6, interp="CONSTANT")

for b in braces[:5]:  # out of the way of the arrows
    hide(b, ba[1][0])
    show(b, ab[2][0])

# Bake: the bending towers, the ball (relative to its leaning floor) and the pistons that follow it
for segs, table in ((tower, tilt), (plain, tw_p), (notched, tw_n)):
    for k in range(1, NS):
        bulk(segs[k], "rotation_euler", {f: Euler((0, math.radians(v) / 5, 0)) for f, v in table.items()})
hang = {f: Euler((math.radians(-c), math.radians(-b - tilt[f]), 0)) for f, (b, c) in ball.items()}
bulk(pivot, "rotation_euler", hang)
tracks = [([{} for _ in range(6)]) for _ in pistons]
aim = [Euler() for _ in pistons]  # last frame's angles, so a piston never flips a full turn
for f, rot in hang.items():
    centre = PIV + rot.to_matrix() @ Vector((0, 0, -CABLE_L))
    for i, ((a, *_), t) in enumerate(zip(pistons, tracks)):
        foot = Vector((7.0 * math.cos(a), 12 + 7.0 * math.sin(a), 0.3))
        d = centre + Vector((2.3 * math.cos(a), 2.3 * math.sin(a), -1.5)) - foot
        L = d.length
        aim[i] = d.to_track_quat("Z", "Y").to_euler("XYZ", aim[i])
        for tab, v in zip(t, (foot, aim[i].copy(), Vector((0, 0, 1.5)), Vector((0.42, 0.42, 1.5)),
                              Vector((0, 0, L / 2 + 0.6)), Vector((0.2, 0.2, L / 2 - 0.6)))):
            tab[f] = v
for (a, p, outer, rod), t in zip(pistons, tracks):
    for o, attr, tab in zip((p, p, outer, outer, rod, rod), ("location", "rotation_euler", "location", "scale", "location", "scale"), t):
        bulk(o, attr, tab)
# Arrows: red above the roof, gold under the ball; each points the way its thing is displaced
la, lb, sa, sb = {}, {}, {}, {}
OFF = Vector((0.001,) * 3)
for f in tilt:
    vis = ba[1][0] <= f <= ba[2][1]
    (x, z), (bx, bz), b = at_height(f, H), at_height(f, H - 0.4), math.radians(ball[f][0])
    k, kb = tilt[f] / 12, max(ball[f][0], 0) / 26
    la[f], sa[f] = Vector((x - 3.6 * k, -3, z - 4.2)), Vector((5 * k, 1, 5 * abs(k))) if vis and k < -0.15 else OFF
    lb[f] = Vector((bx + CABLE_L * math.sin(b) - 2 * kb, -3, bz - CABLE_L * math.cos(b) - 5.4))
    sb[f] = Vector((5 * kb, 1, 5 * kb)) if vis and kb > 0.15 else OFF
for m, l, s in ((RED, la, sa), (GOLD_UI, lb, sb)):
    o = arrow(m)
    bulk(o, "location", l)
    bulk(o, "scale", s)
bulk(cam, "location", cpos)
bulk(cam, "rotation_euler", crot)
assert len(cpos) == LENGTH, "frames without a camera"
for f in range(1, LENGTH + 1):
    if f in ends or f - 1 in ends or f == 1 or f % 6 == 0:
        hold = "CONSTANT" if f in ends else "LINEAR"
        key(camd, "lens", f, clens[f], hold)
        key(camd.dof, "focus_distance", f, cdist[f], hold)
        key(camd.dof, "aperture_fstop", f, cstop[f], hold)
finish(LENGTH)
