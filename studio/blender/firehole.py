"""'Fix-it chain': the Dakota fire hole, built one fix at a time, in a soil cutaway (the cut face is the plane y = 0).
Units: 1 = 10 cm. Wind blows from -x to +x. Nine shots, each timed to one line of narration; the studio adds voice,
captions, sound and labels. Everything is built from primitives here and in clay.py: no downloaded models.
Run: blender -b -P studio/blender/firehole.py -- --out renders --start 1 --end 2000 [--samples 16] [--res 1080]
"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
from mathutils import Euler, Vector  # noqa: E402

import clay  # noqa: E402
from clay import F, LAST, T0, Camera, Sky, add, box, empty, finish, hide, key, light, mat, mesh, pop, revolve, show, span  # noqa: E402

# ---- Timeline: seconds per shot = its narration line + 0.6 s (the studio's lead and tail). ----
DUR = [("hook", 6.1), ("pit", 10.55), ("tunnel", 6.7), ("draft", 7.9), ("wind", 7.8), ("low", 6.1), ("cook", 7.6), ("name", 3.1), ("cta", 5.6)]
LENGTH = clay.setup(DUR, seed=7)
scn = clay.scn


def hide_r(o, frame, hidden=True):
    for x in [o, *o.children_recursive]:
        if "hr" not in x and frame > 1:
            key(x, "hide_render", 1, False, "CONSTANT")
        x["hr"] = 1
        key(x, "hide_render", frame, hidden, "CONSTANT")


# ---------------------------------------------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------------------------------------------
def earth():
    """Grass on top, then dark topsoil, brown subsoil and a pale stony layer going down (by height), for the cut face."""
    m = bpy.data.materials.new("earth")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.9
    geo, sep, mr, ramp = (nt.nodes.new("ShaderNodeNewGeometry"), nt.nodes.new("ShaderNodeSeparateXYZ"),
                          nt.nodes.new("ShaderNodeMapRange"), nt.nodes.new("ShaderNodeValToRGB"))
    nt.links.new(geo.outputs["Position"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = -9.0, 0.0
    el = ramp.color_ramp.elements
    el[0].position, el[0].color = 0.0, (0.5, 0.42, 0.32, 1)
    el[1].position, el[1].color = 1.0, (0.2, 0.42, 0.12, 1)
    for pos, c in ((0.3, (0.42, 0.26, 0.14, 1)), (0.72, (0.3, 0.18, 0.1, 1)), (0.978, (0.2, 0.12, 0.07, 1)),
                   (0.986, (0.2, 0.42, 0.12, 1))):
        e = el.new(pos)
        e.color = c
    ramp.color_ramp.interpolation = "EASE"
    nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    nz, bp = nt.nodes.new("ShaderNodeTexNoise"), nt.nodes.new("ShaderNodeBump")
    nz.inputs["Scale"].default_value, nz.inputs["Detail"].default_value = 2.5, 8
    bp.inputs["Strength"].default_value = 0.45
    nt.links.new(geo.outputs["Position"], nz.inputs["Vector"])
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


EARTH = earth()
GRASS = mat("grass", (0.2, 0.42, 0.12), bump=0.3)
STONE = mat("stone", (0.5, 0.5, 0.48), bump=0.4)
BARK = mat("bark", (0.3, 0.19, 0.11), bump=0.4)
WOODEND = mat("wood_end", (0.72, 0.55, 0.34))
CHAR = mat("char", (0.05, 0.04, 0.035), bump=0.3)
EMBER = mat("ember", (1.0, 0.3, 0.05), emit=6, bump=0)
FLAME_O = mat("flame_o", (1.0, 0.36, 0.05), emit=7, bump=0)
FLAME_Y = mat("flame_y", (1.0, 0.7, 0.15), emit=10, bump=0)
PINE = mat("pine", (0.12, 0.3, 0.14))
TENT = mat("tent", (0.85, 0.42, 0.12))
GREENSTICK = mat("green_stick", (0.42, 0.5, 0.2), bump=0.2)
POT = mat("pot", (0.16, 0.16, 0.17), rough=0.35, metal=0.7, bump=0.02)
TABLE = mat("table", (0.12, 0.08, 0.06))
HILITE = mat("hilite", (1.0, 0.78, 0.02), emit=1.2, bump=0, alpha=0.6)
WIND = mat("wind", (0.95, 0.97, 1.0), emit=3, bump=0)
AIR = mat("air", (0.3, 0.75, 1.0), emit=4, bump=0)
HEAT = mat("heat", (1.0, 0.45, 0.1), emit=5, bump=0)
SMOKE = mat("smoke", (0.42, 0.42, 0.44), rough=0.9, bump=0)
STEAM = mat("steam", (0.95, 0.95, 0.95), emit=1.5, bump=0)

# ---------------------------------------------------------------------------------------------------------------
# Sky
# ---------------------------------------------------------------------------------------------------------------
sky = Sky({  # horizon, zenith, strength, stars, sun energy, sun colour, elevation, azimuth
    "day": ((0.95, 0.88, 0.75), (0.4, 0.6, 0.9), 1.0, 0.0, 3.2, (1, 0.93, 0.82), 38, 200),
    "dusk": ((1.0, 0.58, 0.32), (0.3, 0.32, 0.55), 0.75, 0.0, 1.6, (1, 0.62, 0.36), 12, 215),
    "night": ((0.12, 0.16, 0.32), (0.03, 0.05, 0.13), 1.0, 0.45, 0.9, (0.6, 0.72, 1.0), 40, 200),
})

# ---------------------------------------------------------------------------------------------------------------
# Ground: a block of earth whose front face (y = 0) is the cut; the holes are centred on it, so they show in section.
# ---------------------------------------------------------------------------------------------------------------
PIT_R, PIT_D = 1.6, 3.0  # about 30 cm across and 30 cm deep
AIR_TOP = Vector((-7.0, 0, 0.6))  # the mouth of the air hole, upwind
AIR_END = Vector((-0.9, 0, -PIT_D + 0.75))  # where the tunnel meets the base of the pit
AIR_R = 0.75
TUN = AIR_END - AIR_TOP
TUN_LEN = TUN.length
TUN_ROT = Euler((0, math.atan2(TUN.x, TUN.z), 0))  # turns local +z along the tunnel


def cutter(kind, **kw):
    o = add(kind, None, **kw)
    o.hide_render, o.display_type = True, "WIRE"
    return o


pit_cut = cutter("cylinder", loc=(0, 0, 5), scale=(PIT_R, PIT_R, 0.5), vertices=64)
tun_root = empty("tunnel", AIR_TOP, rot=TUN_ROT)
tun_cut = cutter("cylinder", loc=(0, 0, TUN_LEN / 2), scale=(AIR_R, AIR_R, TUN_LEN / 2 + 0.4), vertices=40)
tun_cut.parent = tun_root
mouth_cut = cutter("cone", loc=(AIR_TOP.x, 0, 0.35), scale=(1, 1, 1), vertices=40, radius1=0.6, radius2=1.4, depth=0.9)


def pit_depth(frame, d, interp="BEZIER"):
    """Pit cutter from z = +0.5 down to -d (d < 0 keeps it out of the ground)."""
    key(pit_cut, "location", frame, Vector((0, 0, (0.5 - d) / 2)), interp)
    key(pit_cut, "scale", frame, Vector((PIT_R, PIT_R, (0.5 + d) / 2)), interp)


def tunnel(frame, k, interp="BEZIER"):
    """k = 0: no tunnel; 1: dug right through to the pit."""
    key(tun_root, "scale", frame, Vector((1, 1, max(k, 0.001))), interp)
    key(mouth_cut, "scale", frame, Vector((1, 1, 1)) * max(min(k * 4, 1), 0.001), interp)


ground = span(EARTH, -45, 45, 0, 70, -24, 0, bevel=0)
for c in (pit_cut, tun_cut, mouth_cut):
    md = ground.modifiers.new("cut", "BOOLEAN")
    md.operation, md.object, md.solver = "DIFFERENCE", c, "EXACT"
for x0, x1, y0, y1 in ((-300, -45, -300, 400), (45, 300, -300, 400), (-45, 45, 70, 400)):
    span(GRASS, x0, x1, y0, y1, -0.4, 0.0, bevel=0)
span(TABLE, -300, 300, -300, 0, -24.6, -24.0, bevel=0)  # the floor under the diorama, seen below the cut

for i in range(40):  # stones in the cut face, half buried
    x, z = random.uniform(-44, 44), random.uniform(-8.5, -0.6)
    if abs(x) < 3 or (-8.5 < x < 0 and z > -4.2):
        continue
    add("uv_sphere", STONE, (x, random.uniform(-0.1, 0.25), z), (random.uniform(0.2, 0.55),) * 2 + (random.uniform(0.15, 0.35),),
        (random.uniform(0, 3), random.uniform(0, 3), 0), segments=12, ring_count=8)
for i in range(18):  # roots near the top of the cut
    x = random.uniform(-44, 44)
    if abs(x) < 4 or -9 < x < -5:
        continue
    add("cylinder", BARK, (x, -0.02, -0.5 - random.uniform(0, 0.8)), (0.06, 0.06, random.uniform(0.4, 0.9)),
        (0, random.uniform(-0.9, 0.9), 0), vertices=6)

# Scenery: pines, rocks, a tent, hills
for i in range(22):
    a, d = random.uniform(0.15, math.pi - 0.15), random.uniform(28, 120)
    x, y = d * math.cos(a), d * math.sin(a) + 12
    if abs(x) < 16 and y < 95:
        continue
    h = random.uniform(9, 17)
    add("cylinder", BARK, (x, y, h * 0.15), (0.45, 0.45, h * 0.15), vertices=10)
    for k in range(3):
        add("cone", PINE, (x, y, h * (0.3 + 0.22 * k)), (1, 1, 1), vertices=14, radius1=h * (0.3 - 0.07 * k), radius2=0,
            depth=h * 0.42)
for i in range(10):
    add("uv_sphere", STONE, (random.uniform(-40, 40), random.uniform(8, 60), 0), (random.uniform(0.6, 1.6),) * 2 + (0.6,),
        segments=14, ring_count=8)
tent = empty("tent", (22, 26, 0), rot=(0, 0, 0.5))
mesh("tent", [(-3, -3.5, 0), (3, -3.5, 0), (0, -3.5, 4.5), (-3, 3.5, 0), (3, 3.5, 0), (0, 3.5, 4.5)],
     [(0, 1, 2), (3, 5, 4), (0, 3, 4, 1), (1, 4, 5, 2), (2, 5, 3, 0)], TENT, tent)
HILL = mat("hill", (0.22, 0.36, 0.16))
for i in range(7):
    add("uv_sphere", HILL, (-260 + i * 85, 330, -10), (70, 40, 30), segments=24, ring_count=12)

front = [span(GRASS, -3000, 3000, -3000, -0.02, -0.4, 0.0, bevel=0)]  # seen only from behind, in the "low" shot
# a row of hills closes that view, as the back hills do
front += [add("uv_sphere", HILL, (-900 + i * 85, -330, -10), (70, 40, 30), segments=24, ring_count=12) for i in range(22)]
for i in range(10):
    x, y, h = random.uniform(-60, 60), random.uniform(-40, -160), random.uniform(10, 17)
    t = empty("front_pine", (x, y, 0))
    add("cylinder", BARK, (0, 0, h * 0.15), (0.45, 0.45, h * 0.15), parent=t, vertices=10)
    for k in range(3):
        add("cone", PINE, (0, 0, h * (0.3 + 0.22 * k)), (1, 1, 1), parent=t, vertices=14, radius1=h * (0.3 - 0.07 * k),
            radius2=0, depth=h * 0.42)
    front.append(t)
for o in front:
    hide_r(o, 1)

# Spoil: the heap of dug-out earth beside the pit
spoil = add("uv_sphere", EARTH, (5.5, 3.5, -0.2), (2.6, 2.2, 1.3), segments=24, ring_count=12)
spoil2 = add("uv_sphere", EARTH, (-11.0, 3.0, -0.2), (1.8, 1.6, 0.9), segments=20, ring_count=10)

# ---------------------------------------------------------------------------------------------------------------
# The fire: logs, embers and flickering flames in a group that can move (surface -> pit) and lean in the wind
# ---------------------------------------------------------------------------------------------------------------
fire = empty("fire", (0, 1.0, 0))
lean = empty("fire_lean", parent=fire)
for k in range(5):  # a little teepee of sticks
    a = 2 * math.pi * k / 5
    add("cylinder", BARK, (0.45 * math.cos(a), 0.45 * math.sin(a), 0.55), (0.1, 0.1, 0.65), (0.55 * math.sin(a), -0.55 * math.cos(a), 0),
        fire, vertices=8)
for k in range(9):
    add("uv_sphere", EMBER if k % 2 else CHAR, (random.uniform(-0.6, 0.6), random.uniform(-0.5, 0.5), 0.08), (0.18, 0.15, 0.1),
        parent=fire, segments=10, ring_count=6)
flames = []
for k in range(7):
    a, r = 2 * math.pi * k / 7, 0.3 if k else 0.0
    m = FLAME_Y if k == 0 else FLAME_O
    o = add("cone", m, (r * math.cos(a), r * math.sin(a), 0.2), (1, 1, 1), parent=lean, vertices=16,
            radius1=0.32 if k else 0.42, radius2=0.0, depth=1.0)
    o.data.transform(__import__("mathutils").Matrix.Translation((0, 0, 0.5)))  # base at the origin, so it grows upward
    flames.append(o)
glow = light("POINT", (0, 0, 1.0), 300, (1, 0.55, 0.25), 0.4, fire)


def blaze(f0, f1, height, lean_deg=0.0, energy=300, jitter=0.35):
    """Flames flicker between f0 and f1 at about `height` (1 = normal), leaning downwind by lean_deg."""
    key(lean, "rotation_euler", f0, Euler((0, math.radians(lean_deg), 0)), "BEZIER")
    for f in range(f0, f1 + 1, 3):
        for i, o in enumerate(flames):
            h = max(0.02, height * (1.5 if i == 0 else 1.0) * random.uniform(1 - jitter, 1 + jitter))
            w = 1.0 if height > 0.3 else 0.7
            key(o, "scale", f, Vector((w, w, h * 1.6)), "BEZIER")
        key(glow.data, "energy", f, energy * random.uniform(0.8, 1.2), "BEZIER")


# ---------------------------------------------------------------------------------------------------------------
# Flat overlays: arrows for wind and air, wavy lines for heat and smoke (all in the x-z plane, facing the camera)
# ---------------------------------------------------------------------------------------------------------------
def arrow(m, length=2.4, w=0.28):
    """A flat arrow pointing +x, centred on its middle."""
    h = length / 2
    v = [(-h, 0, -w / 2), (h - 0.8, 0, -w / 2), (h - 0.8, 0, w / 2), (-h, 0, w / 2),
         (h - 0.8, 0, -w * 2), (h, 0, 0), (h - 0.8, 0, w * 2)]
    o = mesh("arrow", v, [(0, 1, 2, 3), (4, 5, 6)], m)
    o.location = (0, 0, -60)
    key(o, "scale", 1, Vector((0.01,) * 3), "CONSTANT")
    return o


def wavy(m, length=3.0, w=0.12, amp=0.25, waves=2.0):
    """A flat wavy ribbon rising along +z from its base."""
    n = 24
    v = []
    for i in range(n + 1):
        z = length * i / n
        x = amp * math.sin(2 * math.pi * waves * i / n)
        v += [(x - w / 2, 0, z), (x + w / 2, 0, z)]
    o = mesh("wavy", v, [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(n)], m)
    o.location = (0, 0, -60)
    key(o, "scale", 1, Vector((0.01,) * 3), "CONSTANT")
    return o


def fly(o, f0, f1, a, b, size=1.0, turn=True):
    """o travels from a to b between f0 and f1, growing in and shrinking out (pointing along the path)."""
    a, b = Vector(a), Vector(b)
    if turn:
        d = b - a
        key(o, "rotation_euler", f0, Euler((0, -math.atan2(d.z, d.x), 0)), "CONSTANT")
    key(o, "location", f0, a, "LINEAR")
    key(o, "location", f1, b, "CONSTANT")
    g = min(8, (f1 - f0) // 3)
    key(o, "scale", f0, Vector((0.01,) * 3), "BEZIER")
    key(o, "scale", f0 + g, Vector((size,) * 3), "BEZIER")
    key(o, "scale", f1 - g, Vector((size,) * 3), "BEZIER")
    key(o, "scale", f1, Vector((0.01,) * 3), "CONSTANT")


def stream(pool, f0, f1, a, b, every=10, travel=40, size=1.0, spread=(0, 0, 0), turn=True):
    """Send objects from pool along a -> b, one every `every` frames from f0 until f1 (round robin)."""
    i = 0
    for f in range(f0, f1 - travel // 2, every):
        o = pool[i % len(pool)]
        j = Vector([random.uniform(-s, s) for s in spread])
        fly(o, f, min(f + travel, f1 + travel // 2), Vector(a) + j, Vector(b) + j, size, turn)
        i += 1


winds = [arrow(WIND) for _ in range(10)]
airs = [arrow(AIR, 1.6, 0.22) for _ in range(10)]
heats = [wavy(HEAT) for _ in range(8)]
smokes = [wavy(SMOKE, 4.0, 0.22, 0.35) for _ in range(10)]
steams = [wavy(STEAM, 2.0, 0.08, 0.15) for _ in range(4)]

# Yellow highlights for parts as they are named: a half shell lining the pit, and one lining the tunnel
pit_glow = revolve("pit_glow", [(PIT_R - 0.06, -PIT_D + 0.02), (PIT_R - 0.0, -PIT_D + 0.02), (PIT_R - 0.0, 0.03), (PIT_R - 0.06, 0.03)],
                   HILITE, 0, math.pi, 48)
pit_floor = revolve("pit_floor", [(0.001, -PIT_D + 0.0), (PIT_R, -PIT_D + 0.0), (PIT_R, -PIT_D + 0.06), (0.001, -PIT_D + 0.06)],
                    HILITE, 0, math.pi, 48)
pit_floor.parent = pit_glow
tun_glow_root = empty("tun_glow", AIR_TOP, rot=TUN_ROT)
tun_glow = revolve("tun_glow", [(AIR_R - 0.06, 0.2), (AIR_R, 0.2), (AIR_R, TUN_LEN + 0.2), (AIR_R - 0.06, TUN_LEN + 0.2)],
                   HILITE, 0, math.pi, 32, parent=tun_glow_root)
for o in (pit_glow, tun_glow_root):
    hide(o, 1)


def highlight(o, f0, f1):
    pop(o, f0, 5)
    show(o, f1 - 6, 1.0, "BEZIER")
    hide(o, f1)


# Cooking: green sticks across the pit and a pot on them
sticks = empty("sticks", (0, 0, 0))
for k, y in enumerate((0.35, 1.0, 1.65)):
    add("cylinder", GREENSTICK, (random.uniform(-0.2, 0.2), y, 0.12), (0.1, 0.1, 2.5), (0, math.pi / 2, random.uniform(-0.08, 0.08)),
        sticks, vertices=8)
pot = empty("pot", (0, 1.0, 0.25), parent=sticks)
add("cylinder", POT, (0, 0, 0.55), (0.85, 0.85, 0.55), parent=pot, vertices=32, bevel=0.05)
add("torus", POT, (0, 0, 1.1), (1, 1, 1), parent=pot, major_radius=0.85, minor_radius=0.05)
hide(sticks, 1)

cam = Camera()
cam.track = True
cam.data.clip_end = 5000  # the low shot looks out to the horizon; past 500 rendered as a black void

# ---------------------------------------------------------------------------------------------------------------
# The film: one continuous camera, moving from each shot's end pose into the next (no cuts but one, before "name")
# ---------------------------------------------------------------------------------------------------------------
pit_depth(1, -0.3, "CONSTANT")
tunnel(1, 0, "CONSTANT")
key(spoil, "scale", 1, Vector((0.001,) * 3), "CONSTANT")
key(spoil2, "scale", 1, Vector((0.001,) * 3), "CONSTANT")
key(fire, "location", 1, Vector((0, 1.0, 0)), "CONSTANT")

# 1 hook: an open campfire on the grass; the wind bends the flames flat and blows the heat away
sky(T0["hook"], "dusk")
blaze(T0["hook"], F("hook", 2.2), 1.0, 0)
blaze(F("hook", 2.4), LAST("hook"), 0.75, 55, 260, 0.5)
stream(winds, F("hook", 2.0), LAST("hook"), (-12, -2.0, 2.5), (14, -2.0, 2.5), 6, 34, 1.0, (0, 0.6, 1.6))
stream(heats, F("hook", 2.4), LAST("hook"), (0.6, -1.2, 1.4), (9, -1.2, 2.6), 9, 36, 0.9, (0, 0.2, 0.6), turn=False)
for o in heats:  # blown sideways: lay the heat lines down along the wind
    key(o, "rotation_euler", F("hook", 2.4), Euler((0, math.radians(70), 0)), "CONSTANT")
A = ((2.5, -11, 4.0), (0, 1, 1.4), 32)
B = ((-3.5, -16, 5.0), (0.5, 1, 1.2), 30)
cam.move(T0["hook"], LAST("hook"), A, B, 8)

# 2 pit: you dig a pit and the fire sinks into it (shielded); then it smothers and smokes
sky(T0["pit"], "dusk")
for o in heats:
    key(o, "rotation_euler", T0["pit"], Euler((0, 0, 0)), "CONSTANT")
pit_depth(F("pit", 0.3), -0.3)
pit_depth(F("pit", 2.4), PIT_D)
key(spoil, "scale", F("pit", 0.3), Vector((0.001,) * 3), "BEZIER")
key(spoil, "scale", F("pit", 2.4), Vector((1, 1, 1)), "CONSTANT")
key(fire, "location", F("pit", 0.3), Vector((0, 1.0, 0)), "BEZIER")
key(fire, "location", F("pit", 2.4), Vector((0, 1.0, -PIT_D)), "CONSTANT")
blaze(T0["pit"], F("pit", 2.4), 0.7, 0, 250)
highlight(pit_glow, F("pit", 3.0), F("pit", 5.2))
blaze(F("pit", 2.5), F("pit", 6.3), 0.9, 0, 260)
blaze(F("pit", 6.5), LAST("pit"), 0.25, 0, 70, 0.5)  # starved of air
stream(winds, F("pit", 1.0), F("pit", 6.3), (-14, -2.2, 2.0), (14, -2.2, 2.0), 7, 34, 1.0, (0, 0.5, 1.2))
stream(smokes, F("pit", 6.6), LAST("pit"), (0, -1.0, -1.8), (0.4, -1.0, 4.5), 7, 40, 1.0, (0.6, 0.3, 0))
P = ((0.6, -16, 0.6), (-0.4, 0, -1.4), 30)
cam.move(T0["pit"], F("pit", 2.6), B, P, 8)
cam.move(F("pit", 2.6), LAST("pit"), P, ((0.4, -13.5, 0.2), (-0.2, 0, -1.6), 32), 8)

# 3 tunnel: a second hole upwind, and an angled tunnel down to the base of the pit
sky(T0["tunnel"], "dusk")
blaze(T0["tunnel"], LAST("tunnel"), 0.25, 0, 70, 0.5)
stream(smokes, T0["tunnel"], F("tunnel", 2.0), (0, -1.0, -1.8), (0.4, -1.0, 4.5), 8, 40, 1.0, (0.6, 0.3, 0))
tunnel(F("tunnel", 0.8), 0)
tunnel(F("tunnel", 3.9), 1, "CONSTANT")
key(spoil2, "scale", F("tunnel", 0.8), Vector((0.001,) * 3), "BEZIER")
key(spoil2, "scale", F("tunnel", 3.9), Vector((1, 1, 1)), "CONSTANT")
highlight(tun_glow_root, F("tunnel", 4.3), LAST("tunnel") - 2)
T = ((-3.2, -21, 1.4), (-3.4, 0, -1.3), 28)
cam.move(T0["tunnel"], F("tunnel", 1.6), ((0.4, -13.5, 0.2), (-0.2, 0, -1.6), 32), T, 8)
cam.move(F("tunnel", 1.6), LAST("tunnel"), T, ((-3.8, -19, 0.9), (-3.3, 0, -1.4), 28), 8)

# 4 draft: heat rises out of the pit, cool air is drawn down the tunnel; the fire comes alive
sky(T0["draft"], "dusk")
blaze(T0["draft"], F("draft", 2.2), 0.3, 0, 80, 0.5)
blaze(F("draft", 2.4), F("draft", 4.3), 0.65, 0, 220, 0.4)
blaze(F("draft", 4.5), LAST("draft"), 1.15, 0, 420, 0.3)
stream(heats, F("draft", 0.3), LAST("draft"), (0, -0.6, -1.6), (0, -0.6, 4.2), 8, 40, 1.0, (0.7, 0.2, 0), turn=False)
stream(airs, F("draft", 2.0), LAST("draft"), AIR_TOP + Vector((0, -0.25, 0)) + TUN.normalized() * 0.6,
       AIR_END + Vector((0, -0.25, 0)), 7, 34, 1.0)
D = ((-2.0, -19, -0.3), (-2.4, 0, -1.6), 34)
cam.move(T0["draft"], LAST("draft"), ((-3.8, -19, 0.9), (-3.3, 0, -1.4), 28), D, 8)

# 5 wind: the air hole faces the wind; gusts pour in, the fire burns hard and clean
sky(T0["wind"], "dusk")
blaze(T0["wind"], LAST("wind"), 1.4, 0, 520, 0.25)
stream(winds, T0["wind"], LAST("wind"), (-20, -1.5, 2.6), AIR_TOP + Vector((-0.3, -1.5, 0.4)), 6, 30, 1.0, (0, 0.4, 0.8))
stream(airs, T0["wind"], LAST("wind"), AIR_TOP + Vector((0, -0.25, 0)) + TUN.normalized() * 0.6,
       AIR_END + Vector((0, -0.25, 0)), 5, 26, 1.0)
stream(heats, F("wind", 0.3), LAST("wind"), (0, -0.6, -1.6), (0, -0.6, 4.6), 7, 36, 1.0, (0.7, 0.2, 0), turn=False)
W = ((-11, -25, 6.5), (-3.5, 0, -0.4), 30)
cam.move(T0["wind"], LAST("wind"), D, W, 8)

# 6 low: night; from a distance the fire is hidden below the ground
sky(T0["low"], "dusk")
sky(F("low", 0.4), "dusk", "BEZIER")
sky(F("low", 1.6), "night", "CONSTANT")
blaze(T0["low"], LAST("low"), 1.2, 0, 480, 0.25)
stream(airs, T0["low"], LAST("low"), AIR_TOP + Vector((0, -0.25, 0)) + TUN.normalized() * 0.6,
       AIR_END + Vector((0, -0.25, 0)), 6, 28, 1.0)
st = random.getstate()  # keep every other shot's randomness unchanged
stream(winds, F("low", 0.5), F("low", 3.6), (-14, 0.5, 2.2), (14, 0.5, 2.2), 7, 30, 1.0, (0, 0.3, 1.0))  # over the hole
random.setstate(st)
for o in front:
    hide_r(o, T0["low"], False)
    hide_r(o, T0["cook"])
L = ((1.5, 9, 3.2), (0, 0, -0.5), 30)
cam.move(T0["low"], LAST("low"), L, ((9, 80, 13), (0, 0, 0.5), 40), 8)

# 7 cook: green sticks across the pit, a pot on top; then the holes are filled back in
sky(T0["cook"], "dusk")
pop(sticks, F("cook", 0.6), 8)
blaze(T0["cook"], F("cook", 4.2), 1.0, 0, 400, 0.3)
stream(steams, F("cook", 1.4), F("cook", 4.1), (0, 1.0, 1.6), (0, 1.0, 4.0), 9, 30, 1.0, (0.4, 0, 0), turn=False)
hide(sticks, F("cook", 4.2), "BEZIER")
key(fire, "scale", F("cook", 4.2), Vector((1, 1, 1)), "BEZIER")
key(fire, "scale", F("cook", 4.7), Vector((0.001,) * 3), "CONSTANT")
pit_depth(F("cook", 4.5), PIT_D)
pit_depth(F("cook", 6.3), -0.3, "CONSTANT")
tunnel(F("cook", 4.5), 1)
tunnel(F("cook", 6.3), 0, "CONSTANT")
for s in (spoil, spoil2):
    key(s, "scale", F("cook", 4.5), Vector((1, 1, 1)), "BEZIER")
    key(s, "scale", F("cook", 6.3), Vector((0.001,) * 3), "CONSTANT")
C = ((2.5, -13, 4.5), (0, 0.8, 0.2), 32)
cam.move(T0["cook"], F("cook", 2.0), ((4, -24, 7), (0, 0.8, 0.2), 32), C, 8)
cam.move(F("cook", 2.0), LAST("cook"), C, ((-2.5, -20, 3.0), (-3, 0.5, -0.8), 30), 8)

# 8 name (one hard cut): the finished fire hole, burning, everything highlighted once
sky(T0["name"], "dusk")
pit_depth(T0["name"], PIT_D, "CONSTANT")
tunnel(T0["name"], 1, "CONSTANT")
key(fire, "scale", T0["name"], Vector((1, 1, 1)), "CONSTANT")
blaze(T0["name"], LAST("cta"), 1.2, 0, 450, 0.3)
highlight(pit_glow, F("name", 0.3), LAST("name"))
highlight(tun_glow_root, F("name", 0.3), LAST("name"))
stream(airs, T0["name"], LAST("cta"), AIR_TOP + Vector((0, -0.25, 0)) + TUN.normalized() * 0.6,
       AIR_END + Vector((0, -0.25, 0)), 6, 28, 1.0)
N = ((-1.5, -21, 1.2), (-2.6, 0, -1.2), 32)
cam.move(T0["name"], LAST("name"), N, ((-1.8, -24, 2.0), (-2.6, 0, -1.0), 32), 8)

# 9 cta: a slow pull back to the whole scene
sky(T0["cta"], "dusk")
cam.move(T0["cta"], LAST("cta"), ((-1.8, -24, 2.0), (-2.6, 0, -1.0), 32), ((6, -55, 12), (0, 10, 0), 30), 8)

def _low_shadows(scene, *_):  # at night the sun's hard shadow blacked out a wedge of the far grass in the low shot
    sky.sun.data.use_shadow = not (T0["low"] <= scene.frame_current <= LAST("low"))


bpy.app.handlers.frame_change_pre.append(_low_shadows)
finish(LENGTH)
