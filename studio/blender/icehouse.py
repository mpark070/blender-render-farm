"""'Ice in the desert': a Persian yakhchal as a clay diorama. A shade wall, a shallow ice pool fed by a qanat, a deep pit
under a mud-brick dome, shown in cross-section to explain how it keeps ice through the summer.
Eleven shots, each timed to one line of narration (the studio adds voice, captions and sound).

Everything is built from primitives here and in clay.py: no downloaded models.
Run: blender -b -P studio/blender/icehouse.py -- --out renders --start 1 --end 2000 [--samples 16] [--res 1080]
"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
from mathutils import Euler, Vector  # noqa: E402

import clay  # noqa: E402
from clay import (F, LAST, T0, Camera, Sky, add, box, empty, finish, hide, key, light, mat, mesh, person,  # noqa: E402
                  place, pop, pose, revolve, show, span, walk, yaw_to, bsdf)

# ---- Timeline: seconds per shot = its narration line + 0.6 s (the studio's lead and tail). ----
DUR = [("hook", 6.53), ("wall", 6.83), ("pool", 3.71), ("water", 6.36), ("freeze", 7.23), ("cut", 4.9), ("dome", 7.2), ("mortar", 6.63), ("physics", 8.16), ("repeat", 5.91), ("payoff", 9.57)]
LENGTH = clay.setup(DUR, seed=5)
scn = clay.scn


def hide_r(o, frame, hidden=True):
    """Take an object (and its children) out of the render from a frame on, or bring it back."""
    for x in [o, *o.children_recursive]:
        if "hr" not in x and frame > 1:  # visible until the first key, not hidden from the start
            key(x, "hide_render", 1, False, "CONSTANT")
        x["hr"] = 1
        key(x, "hide_render", frame, hidden, "CONSTANT")


# ---------------------------------------------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------------------------------------------
SAND = mat("sand", (0.9, 0.74, 0.52), bump=0.25)
DUNE = mat("dune", (0.92, 0.7, 0.46), bump=0.2)
ROCK = mat("rock", (0.55, 0.38, 0.32))
PALM_TRUNK = mat("palm_trunk", (0.42, 0.3, 0.2))
PALM_LEAF = mat("palm_leaf", (0.36, 0.5, 0.22))
WOOD = mat("wood", (0.42, 0.26, 0.14))
DARK = mat("dark", (0.05, 0.04, 0.035), bump=0)
STRAW = mat("straw", (0.86, 0.72, 0.38))
WHITE = mat("white", (0.93, 0.92, 0.88))
TILE = mat("blue_glaze", (0.1, 0.32, 0.62), rough=0.25, bump=0.02)
SYRUP = mat("rose_syrup", (0.85, 0.25, 0.32), rough=0.15, bump=0, sss=0.3)
WARM = mat("warm_air", (1.0, 0.38, 0.12), emit=1.5, bump=0)
COLD = mat("cold_air", (0.3, 0.62, 1.0), emit=1.5, bump=0)
DROP = mat("drop", (0.35, 0.6, 0.9), rough=0.1, bump=0)
IRON = mat("iron", (0.25, 0.25, 0.26), rough=0.4, metal=0.6, bump=0.05)
FLAME = mat("flame", (1.0, 0.55, 0.15), emit=25, bump=0)
GLOW = mat("lantern_glow", (1.0, 0.65, 0.3), emit=6, bump=0)


def earth():
    """The ground: sand on top, then tan, ochre and red-brown layers going down (by height), for the cut faces."""
    m = bpy.data.materials.new("earth")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.85
    geo, sep, mr, ramp = (nt.nodes.new("ShaderNodeNewGeometry"), nt.nodes.new("ShaderNodeSeparateXYZ"),
                          nt.nodes.new("ShaderNodeMapRange"), nt.nodes.new("ShaderNodeValToRGB"))
    nt.links.new(geo.outputs["Position"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = -8.0, 0.0
    el = ramp.color_ramp.elements
    el[0].position, el[0].color = 0.0, (0.36, 0.19, 0.12, 1)
    el[1].position, el[1].color = 1.0, (0.9, 0.74, 0.52, 1)
    for pos, c in ((0.45, (0.55, 0.32, 0.18, 1)), (0.8, (0.72, 0.5, 0.3, 1)), (0.965, (0.86, 0.69, 0.47, 1))):
        e = el.new(pos)
        e.color = c
    nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    nz, bp = nt.nodes.new("ShaderNodeTexNoise"), nt.nodes.new("ShaderNodeBump")
    nz.inputs["Scale"].default_value = 3
    bp.inputs["Strength"].default_value = 0.35
    nt.links.new(geo.outputs["Position"], nz.inputs["Vector"])
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


def mudbrick(name="mudbrick", color=(0.74, 0.53, 0.36), course=0.32):
    """Sun-dried brick: horizontal courses with darker mortar lines, slightly wavy."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.8
    geo, wave, ramp, bp = (nt.nodes.new("ShaderNodeNewGeometry"), nt.nodes.new("ShaderNodeTexWave"),
                           nt.nodes.new("ShaderNodeValToRGB"), nt.nodes.new("ShaderNodeBump"))
    wave.wave_type, wave.bands_direction = "BANDS", "Z"
    wave.inputs["Scale"].default_value = 0.6283 / course
    wave.inputs["Distortion"].default_value = 0.6
    wave.inputs["Detail"].default_value = 1.0
    nt.links.new(geo.outputs["Position"], wave.inputs["Vector"])
    el = ramp.color_ramp.elements
    el[0].position, el[0].color = 0.0, (*color, 1)
    el[1].position, el[1].color = 0.9, (*[c * 0.7 for c in color], 1)
    mid = el.new(0.8)
    mid.color = (*color, 1)
    nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = 0.4, 0.02
    nt.links.new(ramp.outputs["Color"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


EARTH, BRICK, DOMEBRICK = earth(), mudbrick(), mudbrick("dome_brick", (0.78, 0.6, 0.42), 0.4)
WATER = mat("water_ice", (0.06, 0.18, 0.25), rough=0.03, sss=0.0, bump=0.0)
bsdf(WATER).inputs["Specular IOR Level"].default_value = 0.6


def freeze(frame, k, interp="BEZIER"):
    """k = 0: open water. k = 1: white-blue ice."""
    b = bsdf(WATER)
    c0, c1 = Vector((0.06, 0.18, 0.25)), Vector((0.78, 0.9, 0.96))
    key(b.inputs["Base Color"], "default_value", frame, (*(c0.lerp(c1, k)), 1), interp)
    key(b.inputs["Roughness"], "default_value", frame, 0.03 + 0.3 * k, interp)
    key(b.inputs["Subsurface Weight"], "default_value", frame, 0.35 * k, interp)


freeze(1, 0, "CONSTANT")

# ---------------------------------------------------------------------------------------------------------------
# Sky: sun from the south (azimuth 0 sends light toward +y), so the wall at y = 0 shades the ground north of it.
# ---------------------------------------------------------------------------------------------------------------
sky = Sky({  # horizon, zenith, strength, stars, sun energy, sun colour, elevation, azimuth
    "summer": ((1.0, 0.93, 0.8), (0.32, 0.58, 0.95), 1.15, 0.0, 5.0, (1, 0.96, 0.86), 72, -15),
    "winter": ((0.95, 0.86, 0.72), (0.38, 0.58, 0.9), 1.0, 0.0, 3.4, (1, 0.92, 0.8), 33, -15),
    "dusk": ((1.0, 0.5, 0.25), (0.25, 0.22, 0.45), 0.8, 0.0, 1.5, (1, 0.55, 0.3), 6, -60),
    "night": ((0.14, 0.18, 0.34), (0.03, 0.05, 0.13), 0.9, 0.45, 1.1, (0.6, 0.72, 1.0), 50, -15),
    "dawn": ((1.0, 0.72, 0.5), (0.4, 0.55, 0.85), 0.95, 0.0, 2.2, (1, 0.76, 0.55), 10, 60),
    # the cutaway shots: sun from the north-west so it falls on the cut face the camera looks at
    "cutday": ((0.95, 0.86, 0.72), (0.38, 0.58, 0.9), 1.0, 0.0, 3.4, (1, 0.92, 0.8), 40, 160),
    "moon": ((0.16, 0.2, 0.36), (0.04, 0.06, 0.15), 0.9, 0.4, 1.6, (0.6, 0.72, 1.0), 40, 160),
})

# ---------------------------------------------------------------------------------------------------------------
# Ground: a block of earth with the pool and the pit cut out of it. North of y = 16 is a separate block, so the
# cutaway shots can take it away and show the pit and dome in cross-section.
# ---------------------------------------------------------------------------------------------------------------
PC = Vector((0, 16, 0))  # centre of the pit and dome
PIT_R, PIT_D = 5.0, 6.0
POOL = (-16.0, 16.0, 1.0, 4.0, 0.5)  # x0, x1, y0, y1, depth


def cutter(kind, **kw):
    o = add(kind, None, **kw)
    o.hide_render, o.display_type = True, "WIRE"
    return o


pit_cut = cutter("cylinder", loc=(PC.x, PC.y, -PIT_D / 2 + 0.3), scale=(PIT_R, PIT_R, PIT_D / 2 + 0.3), vertices=96)
pool_cut = cutter("cube", loc=((POOL[0] + POOL[1]) / 2, (POOL[2] + POOL[3]) / 2, -POOL[4] / 2 + 0.2),
                  scale=((POOL[1] - POOL[0]) / 2, (POOL[3] - POOL[2]) / 2, POOL[4] / 2 + 0.2))


def boolean(o, *cutters):
    for c in cutters:
        md = o.modifiers.new("cut", "BOOLEAN")
        md.operation, md.object, md.solver = "DIFFERENCE", c, "EXACT"


south = span(EARTH, -60, 60, -60, PC.y, -8, 0, bevel=0)
boolean(south, pit_cut, pool_cut)
north = span(EARTH, -60, 60, PC.y, 120, -8, 0, bevel=0)
boolean(north, pit_cut)
for x0, x1, y0, y1 in ((-400, -60, -400, 400), (60, 400, -400, 400), (-60, 60, -400, -60), (-60, 60, 120, 400)):
    span(SAND, x0, x1, y0, y1, -0.3, 0.0, bevel=0)
span(mat("table", (0.24, 0.16, 0.11)), -60, 60, -60, 120, -8.6, -8.0, bevel=0)  # the diorama's table, seen in cutaways
pit_lid = add("cylinder", EARTH, (PC.x, PC.y, -0.028), (PIT_R + 0.4, PIT_R + 0.4, 0.03), vertices=96)  # overlaps the rim: no seam; EARTH so its ripples match the ground round it

# Dunes, mountains, palms and a distant village for scale
for i in range(26):
    a, d = random.uniform(0, 2 * math.pi), random.uniform(75, 260)
    x, y = d * math.cos(a), d * math.sin(a) + 30
    if abs(x) < 62 and -62 < y < 122:
        continue
    add("uv_sphere", DUNE, (x, y, -2), (random.uniform(14, 30), random.uniform(8, 18), random.uniform(3, 7)),
        (0, 0, random.uniform(0, math.pi)), segments=32, ring_count=16)
for i in range(9):  # the mountains the qanat water comes from, to the west
    add("cone", ROCK, (-230 + random.uniform(-20, 20), -60 + i * 28, -2), (1, 1, 1), (0, 0, random.uniform(0, 1)),
        vertices=7, radius1=random.uniform(30, 48), radius2=random.uniform(0, 6), depth=random.uniform(35, 60))
    add("cone", WHITE, (-230 + random.uniform(-10, 10), -60 + i * 28, 30), (1, 1, 1), vertices=7, radius1=6, radius2=0,
        depth=8) if i % 3 == 1 else None


def palm(x, y, h=7.0):
    t = empty("palm", (x, y, 0))
    lean = random.uniform(-0.12, 0.12)
    for k in range(9):
        z = h * k / 9
        add("cylinder", PALM_TRUNK, (lean * z, 0, z + h / 18), (0.26 - 0.01 * k, 0.26 - 0.01 * k, h / 18), parent=t,
            vertices=12, bevel=0.03)
    for k in range(9):
        a = 2 * math.pi * k / 9
        add("uv_sphere", PALM_LEAF, (lean * h + 1.5 * math.cos(a), 1.5 * math.sin(a), h - 0.3), (1.7, 0.35, 0.06),
            (0, 0.45, a), t, segments=16, ring_count=8)
    return t


for x, y in ((24, -8), (27, 3), (-27, -10), (-30, 22), (30, 30)):
    palm(x, y, random.uniform(6, 8.5))
for i, (x, y) in enumerate(((42, -14), (48, -4), (44, 8), (52, 16), (46, 26))):  # a village of domed mud houses
    w = random.uniform(4, 6)
    span(BRICK, x - w / 2, x + w / 2, y - w / 2, y + w / 2, 0, 3.2, bevel=0.15)
    add("uv_sphere", BRICK, (x, y, 3.2), (w * 0.42, w * 0.42, w * 0.32), segments=24, ring_count=12)
    span(DARK, x - 0.5, x + 0.5, y - w / 2 - 0.02, y - w / 2, 0, 1.9, bevel=0)

# ---------------------------------------------------------------------------------------------------------------
# The shade wall (east-west, along x) and the pool behind it, in its shadow
# ---------------------------------------------------------------------------------------------------------------
WALL_H = 9.0
wall = empty("wall", (0, 0, 0))
span(BRICK, -18, 18, -1.3, 0, 0, WALL_H, parent=wall, bevel=0.1)
for bx in range(-18, 19, 6):  # buttresses on the sunny side
    span(BRICK, bx - 0.6, bx + 0.6, -2.4, -1.3, 0, WALL_H * 0.9, parent=wall, bevel=0.15)
for bx in [x + 0.5 for x in range(-18, 18)]:  # a ragged top of hand-laid bricks
    span(BRICK, bx - 0.45, bx + 0.45, -1.25, -0.05, WALL_H, WALL_H + random.uniform(0.1, 0.3), parent=wall, bevel=0.05)
pool_lid = empty("pool_lid", (POOL[0], 0, 0))  # sand filling the pool until it is dug, shrinking west from the east end
span(SAND, 0, POOL[1] - POOL[0], POOL[2], POOL[3], -POOL[4], 0.0, parent=pool_lid, bevel=0)
water = span(WATER, POOL[0], POOL[1], POOL[2], POOL[3], -0.62, -0.12, bevel=0)  # rises out of the floor
channel = empty("channel", (-26, 0, 0))  # the qanat's outlet: a little channel into the west end of the pool
span(WATER, 0, 10.2, 2.25, 2.75, -0.06, -0.01, parent=channel, bevel=0)
span(SAND, -26, -16, 1.95, 2.25, 0, 0.12, bevel=0.04)
span(SAND, -26, -16, 2.75, 3.05, 0, 0.12, bevel=0.04)
for i, x in enumerate(range(-30, -200, -10)):  # qanat access shafts: rings of spoil earth in a line to the mountains
    add("torus", SAND, (x, 2.5, 0.1), (1, 1, 0.5), major_radius=1.3, minor_radius=0.55, major_segments=24, minor_segments=10)
    add("cylinder", DARK, (x, 2.5, 0.02), (0.55, 0.55, 0.03), vertices=20)

# Ice blocks: the frozen pool broken into slabs, and the ones carried to the pit
blocks = []
for bx in range(16):
    for by in range(2):
        b = box(WATER, (POOL[0] + 1 + bx * 2.0, POOL[2] + 0.75 + by * 1.5, -0.3), (1.9, 1.4, 0.3), bevel=0.06)
        blocks.append(b)
carried = [box(WATER, (0, 0, -20), (0.7, 0.5, 0.22), bevel=0.04) for _ in range(3)]

# ---------------------------------------------------------------------------------------------------------------
# The pit and the dome over it: built as horizontal bands, south half and north half separately
# ---------------------------------------------------------------------------------------------------------------
DOME_H, DOME_R = 12.5, 7.6


def r_out(z):
    return 0.75 + (DOME_R - 0.75) * (1 - z / DOME_H) ** 0.8


def r_in(z):
    return r_out(z) - (2.0 - 1.6 * z / DOME_H)  # at least two metres thick at the base


NB = 18
bands = {"S": [], "N": []}
for i in range(NB):
    z0, z1 = DOME_H * i / NB, DOME_H * (i + 1) / NB
    prof = [(r_in(z0), z0), (r_out(z0), z0), (r_out(z1), z1), (r_in(z1), z1)]
    bands["S"].append(revolve(f"domeS{i}", prof, DOMEBRICK, math.pi, 2 * math.pi, 40, loc=PC))
    bands["N"].append(revolve(f"domeN{i}", prof, DOMEBRICK, 0, math.pi, 40, loc=PC))
# the entrance on the east side: a porch with a wooden door facing east
porch = empty("porch", (0, 0, 0))
span(BRICK, 6.2, 9.4, 14.7, 17.3, 0, 2.7, parent=porch, bevel=0.12)
add("uv_sphere", BRICK, (7.8, 16, 2.7), (1.6, 1.3, 0.7), parent=porch, segments=24, ring_count=12)
span(DARK, 9.38, 9.42, 15.45, 16.55, 0, 2.1, parent=porch, bevel=0)
door = empty("door_hinge", (9.44, 15.45, 0))
span(WOOD, 0.0, 0.05, 0.0, 1.1, 0.0, 2.1, parent=door, bevel=0.01)
for zz in (0.4, 1.7):
    span(IRON, 0.05, 0.07, 0.05, 1.0, zz, zz + 0.06, parent=door, bevel=0.01)
vents_n, vents = [], []
for i, a in enumerate((0.6, 2.2, 3.9, 5.4)):  # cold-air entries at the base of the dome
    x, y = PC.x + (DOME_R + 0.05) * math.cos(a), PC.y + (DOME_R + 0.05) * math.sin(a)
    if abs(x - 7.6) < 1.8 and abs(y - 16) < 2:
        continue
    v = box(DARK, (x, y, 0.4), (0.8, 0.8, 0.7), rot=(0, 0, a), bevel=0)
    vents.append(v)
    if y > PC.y:
        vents_n.append(v)

# Ice layers in the pit, straw between them (half-disks so the cutaway shows them in section)
LAYER, STRAWT = 0.42, 0.06
layers = []
for i in range(11):
    z0 = -PIT_D + i * (LAYER + STRAWT)
    pair = []
    for half, (a0, a1) in (("S", (math.pi, 2 * math.pi)), ("N", (0, math.pi))):
        ice = revolve(f"ice{half}{i}", [(0.001, z0), (PIT_R - 0.05, z0), (PIT_R - 0.05, z0 + LAYER), (0.001, z0 + LAYER)],
                      WATER, a0, a1, 48, loc=PC)
        st = revolve(f"straw{half}{i}", [(0.001, z0 + LAYER), (PIT_R - 0.05, z0 + LAYER),
                                         (PIT_R - 0.05, z0 + LAYER + STRAWT), (0.001, z0 + LAYER + STRAWT)],
                     STRAW, a0, a1, 48, loc=PC)
        pair += [ice, st]
    layers.append(pair)
drain = span(DARK, -0.25, 0.25, PC.y - 0.02, PC.y + 0.02, -8.0, -PIT_D, bevel=0)  # the drain, seen on the cut face
drops = [add("uv_sphere", DROP, (0, PC.y - 0.1, -20), (0.08, 0.08, 0.12), segments=12, ring_count=8) for _ in range(5)]

NORTH = [north, porch, door, *vents_n, *bands["N"], *[o for pair in layers for o in pair[2:]]]  # cut away in section

# ---------------------------------------------------------------------------------------------------------------
# Air arrows for the physics shot, and heat leaving the pool for the freeze shot
# ---------------------------------------------------------------------------------------------------------------


def arrow(m, length=1.6, down=False):
    r = empty("arrow")
    add("cylinder", m, (0, 0, length * 0.35), (0.09, 0.09, length * 0.35), parent=r, vertices=12)
    add("cone", m, (0, 0, length * 0.82), (1, 1, 1), parent=r, vertices=16, radius1=0.24, radius2=0, depth=length * 0.36)
    if down:
        r.rotation_euler = (math.pi, 0, 0)
    r.location = (0, 0, -40)
    return r


def fly(o, f0, f1, a, b, size=1.0):
    """o travels from a to b between f0 and f1, growing in and shrinking out."""
    key(o, "location", f0, Vector(a), "LINEAR")
    key(o, "location", f1, Vector(b), "CONSTANT")
    key(o, "scale", f0, Vector((0.01,) * 3), "BEZIER")
    key(o, "scale", f0 + 8, Vector((size,) * 3), "BEZIER")
    key(o, "scale", f1 - 8, Vector((size,) * 3), "BEZIER")
    key(o, "scale", f1, Vector((0.01,) * 3), "CONSTANT")


warm = [arrow(WARM) for _ in range(6)]
cold = [arrow(COLD, down=True) for _ in range(6)]
heat = [arrow(WARM, 1.2) for _ in range(8)]
for o in warm + cold + heat:
    key(o, "scale", 1, Vector((0.01,) * 3), "CONSTANT")

# ---------------------------------------------------------------------------------------------------------------
# Sarooj ingredients on a reed mat by the dome
# ---------------------------------------------------------------------------------------------------------------
MAT_C = Vector((10.6, 11.4, 0))
reed_mat = span(mat("reed_mat", (0.8, 0.68, 0.42)), MAT_C.x - 1.4, MAT_C.x + 1.4, MAT_C.y - 1.0, MAT_C.y + 1.0, 0, 0.03, bevel=0.01)
ingredients = []
for name, col, (dx, dy) in (("sand", (0.9, 0.76, 0.5), (-0.9, 0.45)), ("clay", (0.6, 0.32, 0.2), (0.0, 0.5)),
                            ("lime", (0.96, 0.96, 0.93), (0.9, 0.45)), ("ash", (0.42, 0.42, 0.42), (-0.9, -0.45))):
    o = add("cone", mat(name, col, bump=0.4), (MAT_C.x + dx, MAT_C.y + dy, 0.2), (1, 1, 1), vertices=24, radius1=0.42,
            radius2=0.06, depth=0.36)
    ingredients.append(o)
eggs = empty("eggs", (MAT_C.x + 0.0, MAT_C.y - 0.45, 0.03))
add("cylinder", mat("basket", (0.55, 0.4, 0.22)), (0, 0, 0.08), (0.36, 0.36, 0.08), parent=eggs, vertices=24)
for k in range(4):
    a = k * math.pi / 2 + 0.4
    add("uv_sphere", WHITE, (0.16 * math.cos(a), 0.16 * math.sin(a), 0.2), (0.075, 0.075, 0.1), parent=eggs, segments=16,
        ring_count=8)
ingredients.append(eggs)
hair = empty("goat_hair", (MAT_C.x + 0.9, MAT_C.y - 0.45, 0.04))
for k in range(26):
    add("cylinder", mat("goat_hair", (0.16, 0.12, 0.09)), (random.uniform(-0.2, 0.2), random.uniform(-0.12, 0.12), 0.04),
        (0.012, 0.012, 0.25), (math.pi / 2 + random.uniform(-0.3, 0.3), 0, random.uniform(-0.6, 0.6)), hair, vertices=6)
ingredients.append(hair)
for o in ingredients:
    hide(o, 1)

# ---------------------------------------------------------------------------------------------------------------
# Cast: you and three workers
# ---------------------------------------------------------------------------------------------------------------
you = person("you", (0.62, 0.26, 0.16), (0, -20), skirt=(0.55, 0.22, 0.14), hat="turban", skin=(0.72, 0.5, 0.36))
workers = [person(f"worker{i}", c, (-40 - i, -40), skirt=s, hat=h, hat_color=hc, skin=sk) for i, (c, s, h, hc, sk) in enumerate((
    ((0.2, 0.26, 0.48), (0.18, 0.22, 0.4), "turban", (0.92, 0.9, 0.84), (0.68, 0.46, 0.32)),
    ((0.75, 0.6, 0.32), (0.62, 0.48, 0.26), "cap", (0.35, 0.25, 0.18), (0.78, 0.55, 0.4)),
    ((0.9, 0.88, 0.82), (0.82, 0.8, 0.74), "turban", (0.2, 0.26, 0.5), (0.62, 0.42, 0.3))))]
tools = []
for w in workers:  # a spade in the right hand
    t = empty("spade", (0, 0.05, -0.57), parent=w["arm"][1])
    add("cylinder", WOOD, (0, 0, 0.1), (0.02, 0.02, 0.6), parent=t, vertices=8)
    box(IRON, (0, 0, -0.56), (0.22, 0.02, 0.26), parent=t, bevel=0.01)
    tools.append(t)
cube = box(WATER, (0, 0.07, -0.62), (0.09, 0.09, 0.09), parent=you["arm"][1], bevel=0.015)  # the ice cube in the hook
puddle = add("cylinder", WATER, (-0.25, -20.55, 0.004), (0.16, 0.13, 0.004), vertices=32)
lantern = empty("lantern", (0, 0.05, -0.62), parent=you["arm"][0])
span(IRON, -0.08, 0.08, -0.08, 0.08, -0.24, -0.22, parent=lantern, bevel=0)
span(IRON, -0.08, 0.08, -0.08, 0.08, -0.02, 0.0, parent=lantern, bevel=0)
span(GLOW, -0.065, 0.065, -0.065, 0.065, -0.22, -0.02, parent=lantern, bevel=0)
lantern_light = light("POINT", (0, 0, -0.12), 0, (1, 0.68, 0.38), 0.05, lantern)
bowl = empty("bowl", (0, 0.52, 0.3))  # faloodeh: thin white noodles in rose syrup, in a blue glazed bowl
add("cylinder", TILE, (0, 0, 0.0), (0.16, 0.16, 0.045), parent=bowl, vertices=32, bevel=0.02)
add("cylinder", SYRUP, (0, 0, 0.047), (0.14, 0.14, 0.004), parent=bowl, vertices=32)
for k in range(14):
    add("torus", WHITE, (random.uniform(-0.07, 0.07), random.uniform(-0.07, 0.07), 0.055), (1, 1, 0.4),
        (random.uniform(-0.3, 0.3), random.uniform(-0.3, 0.3), random.uniform(0, 3)), bowl,
        major_radius=random.uniform(0.03, 0.06), minor_radius=0.006, major_segments=20, minor_segments=6)
add("uv_sphere", SYRUP, (0.04, -0.03, 0.07), (0.025, 0.025, 0.02), parent=bowl, segments=12, ring_count=6)
bowl.parent = you["torso"]
key(bowl, "scale", 1, Vector((0.001,) * 3), "CONSTANT")
show(cube, 1)
key(lantern, "scale", 1, Vector((1, 1, 1)), "CONSTANT")
for p in (you, *workers):
    pose(p, 1, interp="CONSTANT")
    place(p, 1, (-70, -70))

cam = Camera()
cam.track = True


def dig(p, f0, f1, period=16):
    """Spade work: lean in and lift, over and over."""
    for f in range(f0, f1, period):
        pose(p, f, (40, 75), (10, -5), lean=35)
        pose(p, f + period // 2, (20, 30), (0, 0), lean=12)


def carry_block(p, blk, f0, f1, a, b):
    """p walks from a to b holding an ice block in front, both arms forward."""
    walk(p, f0, f1, a, b, arms=(60, 60))
    p["carry"] = (blk, f0, f1)  # people.py holds the block by its sides
    y = yaw_to(a, b)
    off = Vector((0, 0.42, 0.95))
    off.rotate(Euler((0, 0, y)))
    for f, xy, interp in ((f0, a, "LINEAR"), (f1, b, "CONSTANT")):
        key(blk, "location", f, Vector((*xy, 0)) + off, interp)
        key(blk, "rotation_euler", f, Euler((0, 0, y)), "CONSTANT")


# ---------------------------------------------------------------------------------------------------------------
# The film
# ---------------------------------------------------------------------------------------------------------------
key(wall, "scale", 1, Vector((1, 1, 0.001)), "CONSTANT")
key(pool_lid, "scale", 1, Vector((1, 1, 1)), "CONSTANT")
W0 = Vector(water.location)  # the slab starts sunk in the pool floor and rises 0.47 m as the pool fills
key(water, "location", 1, W0, "CONSTANT")
key(channel, "scale", 1, Vector((0.001, 1, 1)), "CONSTANT")
for b in blocks:
    hide_r(b, 1)
for pair in layers:
    for o in pair:
        hide_r(o, 1)
for side in "SN":
    for o in bands[side]:
        hide_r(o, 1)
hide_r(porch, 1)
hide_r(reed_mat, 1)
for v in vents:
    hide_r(v, 1)
hide_r(door, 1)
key(door, "rotation_euler", 1, Euler((0, 0, 0)), "CONSTANT")
key(lantern_light.data, "energy", 1, 0, "CONSTANT")

# 1 hook: midday heat; an ice cube melts in your hand, then the empty desert
sky(T0["hook"], "summer")
place(you, T0["hook"], (0, -20), math.pi)
pose(you, T0["hook"], arms=(5, 72), interp="CONSTANT")
show(cube, F("hook", 0.4), 1, "BEZIER")
hide(cube, F("hook", 3.4))
show(puddle, 1, (0.006, 0.006, 1))
show(puddle, F("hook", 0.8), (0.006, 0.006, 1), "BEZIER")
show(puddle, F("hook", 3.6), 1)
pose(you, F("hook", 3.6), arms=(5, 60), lean=8)
cam.shot("hook", ((0.6, -22.4, 1.5), (-0.15, -20.5, 1.2), 50), ((7, -36, 6), (0, -20, 1.6), 24), 4.0)

# 2 wall: a tall mud wall goes up course by course, east to west; its shadow falls on the ground behind it
sky(T0["wall"], "winter")
hide_r(you["root"], T0["wall"])
for i, f in enumerate(range(F("wall", 0.4), F("wall", 3.6), 4)):
    key(wall, "scale", f, Vector((1, 1, min(1.0, 0.03 + 0.97 * (i + 1) * 4 / (F("wall", 3.6) - F("wall", 0.4))))), "CONSTANT")
key(wall, "scale", F("wall", 3.6), Vector((1, 1, 1)), "CONSTANT")
for i, w in enumerate(workers):
    place(w, T0["wall"], (-8 + i * 8, 1.6), 0.0)
    pose(w, T0["wall"], arms=(35, 35), interp="CONSTANT")
    hide_r(tools[i], T0["wall"])
cam.shot("wall", ((28, 24, 12), (0, 1, 3), 24), ((22, 28, 10), (0, 2, 3.5), 24), 16)

# 3 pool: in that shadow, a long shallow pool is dug
sky(T0["pool"], "winter")
key(pool_lid, "scale", F("pool", 0.2), Vector((1, 1, 1)), "BEZIER")
key(pool_lid, "scale", F("pool", -0.4), Vector((0.001, 1, 1)), "CONSTANT")
for i, w in enumerate(workers):
    hide_r(tools[i], T0["pool"], False)
    x0, x1 = 14 - i * 3.2, -6 - i * 3.2
    place(w, T0["pool"], (x0, 4.7), math.pi, "LINEAR")  # shuffling west along the edge as the digging goes
    place(w, F("pool", -0.4), (x1, 4.7))
    dig(w, T0["pool"] + 2 * i, F("pool", -0.4))
cam.shot("pool", ((12, 11, 4.5), (-2, 2.5, 0), 24), ((10, 10, 4), (-4, 2.5, 0), 24), 12)

# 4 water: a cold night; water runs in from the qanat and fills the pool
sky(T0["water"], "night")
for w in workers:
    place(w, T0["water"], (-70, -70))
place(you, T0["water"], (-17.4, 4.0), yaw_to((-17.4, 4.0), (-12, 2.5)))
hide_r(you["root"], T0["water"], False)
hide(cube, T0["water"])
pose(you, T0["water"], arms=(30, 0), interp="CONSTANT")
key(lantern_light.data, "energy", T0["water"], 25, "CONSTANT")
key(channel, "scale", F("water", 0.3), Vector((0.001, 1, 1)), "BEZIER")
key(channel, "scale", F("water", 2.2), Vector((1, 1, 1)), "CONSTANT")
key(water, "location", F("water", 1.8), W0, "BEZIER")
key(water, "location", F("water", -0.5), W0 + Vector((0, 0, 0.47)), "CONSTANT")
cam.move(T0["water"], F("water", 3.0), ((-19, 7, 5), (-120, 2.5, 2), 26), ((-27, 10, 6.5), (-8, 2.5, -0.2), 24), 12)  # north of the wall; on the pool before it fills

# 5 freeze: the clear sky draws the heat out of the water; by morning it is ice
for i, o in enumerate(heat):
    f0 = F("freeze", 1.7) + i * 7
    x = -13 + i * 3.6
    fly(o, f0, f0 + 50, (x, 2.5, 0.2), (x, 2.5, 6.5), 0.9)
key(lantern_light.data, "energy", F("freeze", 3.9), 25, "BEZIER")
key(lantern_light.data, "energy", F("freeze", 6.0), 0, "CONSTANT")
sky(F("freeze", 3.9), "night", "BEZIER")
sky(F("freeze", -0.5), "dawn", "CONSTANT")
freeze(F("freeze", 3.8), 0)
freeze(F("freeze", 5.9), 1, "CONSTANT")
place(you, T0["freeze"], (-17.4, 4.0))
cam.shot("freeze", ((6, 16, 12), (-4, 2.5, 0), 24), ((3, 13, 9), (-5, 2.5, 0), 24), 12)

# 6 cut: before the sun is high, the ice is broken up and hauled into the deep pit
sky(T0["cut"], "dawn")
hide_r(water, T0["cut"])
for b in blocks:
    hide_r(b, T0["cut"], False)
hide_r(pit_lid, T0["cut"])
for pair in layers[:1]:
    for o in pair:
        hide_r(o, F("cut", 2.0), False)
hide_r(you["root"], T0["cut"])
pick = [(-4, 4.7), (6, 4.7)]
for i, w in enumerate(workers[:2]):
    place(w, T0["cut"], pick[i], math.pi)
    dig(w, T0["cut"] + 3 * i, LAST("cut"), 12)
w = workers[2]
hide_r(tools[2], T0["cut"])
place(w, T0["cut"], (1.5, 5.2), yaw_to((1.5, 5.2), (1.5, 10.6)))  # already facing the pit: no spin with the block through the back
carry_block(w, carried[0], T0["cut"], LAST("cut"), (1.5, 5.2), (1.5, 10.6))
for k, blk in enumerate(blocks[:6]):  # the first slabs lifted out
    hide_r(blk, F("cut", 0.6 + 0.5 * k))
cam.shot("cut", ((11, 0.5, 6.5), (0, 9, -0.5), 22), ((9.5, 1.5, 6), (0, 10, -1), 22), 12)

# 7 dome: a giant cone of mud brick goes up over the pit, band by band
sky(T0["dome"], "winter")
for b in blocks:
    hide_r(b, T0["dome"])
for w in workers:
    place(w, T0["dome"], (-70, -70))
hide_r(carried[0], T0["dome"])
hide_r(porch, T0["dome"], False)
hide_r(door, T0["dome"], False)
for i in range(NB):
    f = F("dome", 0.3) + round(i * (F("dome", -1.4) - F("dome", 0.3)) / NB)
    for side in "SN":
        hide_r(bands[side][i], f, False)
for v in vents:
    hide_r(v, F("dome", -1.4), False)
cam.shot("dome", ((23, 5, 6), (0, 16, 4), 24), ((17, 33, 9), (0, 16, 5.5), 24), 14)

# 8 mortar: sarooj: sand, clay, lime, ash, egg whites and goat hair
sky(T0["mortar"], "winter")
hide_r(reed_mat, T0["mortar"], False)  # out of sight until its own shot
for o, s in zip(ingredients, (2.05, 2.65, 3.1, 3.6, 4.1, 5.15)):  # as each is named
    pop(o, F("mortar", s))
w = workers[0]
place(w, T0["mortar"], (MAT_C.x + 0.3, MAT_C.y + 1.55), math.pi)
pose(w, T0["mortar"], arms=(55, 55), legs=(85, 85), lean=20, z=-0.4, interp="CONSTANT")
hide_r(tools[0], T0["mortar"])
cam.shot("mortar", ((13.2, 8.3, 1.9), (10.4, 11.6, 0.25), 32), ((12.6, 8.9, 1.5), (10.5, 11.5, 0.25), 36), 5.6)

# 9 physics: the dome in cross-section; warm air rises out of the top, cold air sinks onto the ice, meltwater drains
sky(T0["physics"], "cutday")
for o in NORTH:
    hide_r(o, T0["physics"])
for o in ingredients:
    hide(o, T0["physics"])
place(w, T0["physics"], (-70, -70))
for pair in layers[1:4]:
    for o in pair[:2]:  # south halves only: the north halves are cut away
        hide_r(o, T0["physics"], False)
for i, o in enumerate(warm):
    f0 = F("physics", 0.1) + i * 12
    x = (-2.4, 1.8, -0.6, 2.6, -1.8, 0.4)[i]
    fly(o, f0, f0 + 75, (x * 0.8, PC.y - 0.4, 0.5), (x * 0.15, PC.y - 0.4, DOME_H + 2.5), 1.4)
for i, o in enumerate(cold):
    f0 = F("physics", 2.45) + i * 12
    side = 1 if i % 2 else -1
    fly(o, f0, f0 + 60, (side * 9.5, PC.y - 0.4, 1.0), (side * 3.2, PC.y - 0.4, -2.5), 1.4)
    key(o, "rotation_euler", f0, Euler((math.pi, side * 0.9, 0)), "CONSTANT")
for i, d in enumerate(drops):
    for c in range(3):
        f0 = F("physics", 4.75) + i * 7 + c * 30
        key(d, "location", f0, Vector((0, PC.y - 0.1, -PIT_D + 0.05)), "LINEAR")
        key(d, "location", f0 + 30, Vector((0, PC.y - 0.1, -8.0)), "CONSTANT")
cam.shot("physics", ((0, 46, 3.5), (0, 16, 1.0), 30), ((0, 42, 3.0), (0, 16, 0.6), 30), 30)

# 10 repeat: night after night, layer on layer, straw between, until the pit is full
for d in drops:
    key(d, "location", T0["repeat"], Vector((0, 0, -20)), "CONSTANT")
n = len(layers) - 4
for k, pair in enumerate(layers[4:]):
    f = F("repeat", 0.3) + round(k * (F("repeat", -0.8) - F("repeat", 0.3)) / n)
    for o in pair[:2]:
        hide_r(o, f, False)
    sky(f, "moon" if k % 2 == 0 else "cutday")
cam.shot("repeat", ((0, 34, 0.5), (0, 16, -3.0), 30), ((0, 28.5, 0.5), (0, 16, -2.0), 30), 22)

# 11 payoff: midsummer, 45 degrees; you open the door and come out with a frozen dessert
sky(T0["payoff"], "summer")
for o in NORTH:
    hide_r(o, T0["payoff"], False)
hide_r(you["root"], T0["payoff"], False)
hide(lantern, T0["payoff"])
key(bowl, "scale", T0["payoff"], Vector((1, 1, 1)), "CONSTANT")
place(you, T0["payoff"], (8.6, 16.0), -math.pi / 2)
pose(you, T0["payoff"], arms=(55, 55), interp="CONSTANT")
key(door, "rotation_euler", F("payoff", 2.6), Euler((0, 0, 0)), "BEZIER")
key(door, "rotation_euler", F("payoff", 3.4), Euler((0, 0, math.radians(-105))), "CONSTANT")
walk(you, F("payoff", 3.2), F("payoff", 5.0), (8.6, 16.0), (10.3, 16.0), arms=(55, 55))
pose(you, F("payoff", 6.0), arms=(62, 62), lean=6)
a = ((34, 2, 16), (2, 14, 3), 24)
m = ((17, 12.5, 3.2), (9.6, 16, 1.3), 28)
b = ((11.9, 15.0, 1.55), (10.75, 16.0, 1.15), 45)
cam.move(T0["payoff"], F("payoff", 3.4), a, m, 6)
cam.move(F("payoff", 3.4), LAST("payoff"), m, b, 6)

finish(LENGTH)
