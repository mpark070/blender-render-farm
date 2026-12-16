"""Grey motion test: why manhole covers are round. A cable lifts a lid on its edge, turns it 45 degrees and lets go.
Shot 1: the square lid drops through its own hole. Shot 2: the round lid, dropped the same way, can't.
Until the release the lid is keyed by hand; after it, it is a real rigid-body simulation (Bullet), baked to keys.
Units: 1 = 1 m. Still camera. Grey on purpose: this is for judging motion, not looks.
Run: blender -b -P studio/blender/manhole_grey.py -- --out renders --start 1 --end 360 [--samples 4] [--res 540] [--probe 1]
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

import clay  # noqa: E402
from clay import FPS, T0, add, box, empty, light, mat, mesh, opt  # noqa: E402

LENGTH = clay.setup([("square", 6.0), ("round", 6.0)])
scn = clay.scn
scn.render.use_motion_blur = True  # a fast fall without blur strobes and reads as jerky
LID, GAP, SEAT, TH = 0.65, 0.66, 0.60, 0.04  # lid size, recess, opening under it, thickness
DEEP = -2.5
RELEASE = 3.9  # seconds into each shot

ROAD, RIM, WELL = mat("road", (0.30, 0.31, 0.33), bump=0, sss=0), mat("rim", (0.55, 0.56, 0.58), bump=0, sss=0), mat("well", (0.2, 0.2, 0.21), bump=0, sss=0)
HERO, RIB, STEEL = mat("hero", (0.95, 0.33, 0.06), bump=0, sss=0), mat("rib", (0.62, 0.18, 0.03), bump=0, sss=0), mat("steel", (0.08, 0.08, 0.09), bump=0, sss=0)


def ring(sides, inner, outer, z0, z1, m, x):
    """A flat plate with a hole, from convex wedges: each wedge is also its own exact collision shape.
    inner/outer are half-widths; sides=4 makes a square hole, 64 a round one."""
    k = math.sqrt(2) if sides == 4 else 1.0
    off = math.pi / 4 if sides == 4 else 0.0
    out = []
    for i in range(sides):
        a, b = (off + 2 * math.pi * j / sides for j in (i, i + 1))
        pts = [(r * k * math.cos(t), r * k * math.sin(t)) for r, t in ((inner, a), (outer, a), (outer, b), (inner, b))]
        o = mesh("wedge", [(*p, z) for z in (z0, z1) for p in pts],
                 [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], m)
        o.location.x = x
        out.append(o)
    return out


def lid(sides, x):
    k, off = (math.sqrt(2), math.pi / 4) if sides == 4 else (1.0, 0.0)
    r = LID / 2 * k
    pts = [(r * math.cos(off + 2 * math.pi * i / sides), r * math.sin(off + 2 * math.pi * i / sides)) for i in range(sides)]
    n = sides
    o = mesh("lid", [(*p, z) for z in (-TH / 2, TH / 2) for p in pts],
             [tuple(range(n))[::-1], tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], HERO)
    for y in (-0.14, 0.0, 0.14):  # ribs show which way it turns
        box(RIB, (0, y, TH / 2 + 0.002), (0.36, 0.035, 0.008), parent=o, bevel=0)
    return o


def ease(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * t * (t * (6 * t - 15) + 10)


def lifted(t, x, lean):
    """Lid matrix and cable end, t seconds into a shot, before the release."""
    h = LID / 2
    up = ease((t - 0.6) / 1.5)  # hinge up on its near edge
    go = ease((t - 2.0) / 1.2)  # then off the road, over the hole, turning 45 degrees
    yaw = math.radians(45) * go
    s = max(t - 2.1, 0.0)  # (starts where the two branches below meet) hanging free it swings a little, and settles
    swing = math.radians(4.5) * min(s / 0.3, 1) * math.exp(-1.3 * s) * math.sin(2 * math.pi * s / 1.1) + math.radians(lean) * ease((t - 3.0) / 0.8)
    rot = Matrix.Rotation(yaw, 3, "Z") @ Matrix.Rotation(math.radians(90) * up + swing, 3, "X")
    if t < 2.1:
        edge = Vector((x, -h, 0.0))  # top near edge stays on the road
        pos = edge - rot @ Vector((0, -h, TH / 2))
        pos.z += 0.12 * go
        pos.y += (h - TH / 2) * go
        top = pos + rot @ Vector((0, h, 0))
    else:
        top = Vector((x, (-h + TH / 2) * (1 - go), LID + 0.12 * go))
        pos = top - rot @ Vector((0, h, 0))
    return Matrix.Translation(pos) @ rot.to_4x4(), top


def body(o, kind, shape):
    bpy.context.view_layer.objects.active = o
    bpy.ops.rigidbody.object_add(type=kind)
    b = o.rigid_body
    b.collision_shape, b.friction, b.restitution = shape, 0.45, 0.22
    b.use_margin, b.collision_margin = True, 0.0005
    return b


def keyed(o, f, m):
    q = m.to_quaternion()
    if o.rotation_mode == "QUATERNION":
        q.make_compatible(o.rotation_quaternion)
    o.rotation_mode, o.rotation_quaternion, o.location = "QUATERNION", q, m.to_translation()
    o.keyframe_insert("location", frame=f)
    o.keyframe_insert("rotation_quaternion", frame=f)


def linear(o):
    for fc in o.animation_data.action.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"


# ---- Two identical sets, one square and one round ----
bpy.ops.rigidbody.world_add()
w = scn.rigidbody_world
w.substeps_per_frame, w.solver_iterations = 60, 60
w.point_cache.frame_start, w.point_cache.frame_end = 1, LENGTH
scn.frame_start, scn.frame_end = 1, LENGTH
lids = {}
for shot, sides, x, lean in (("square", 4, 0.0, 0.0), ("round", 64, 30.0, -3.0)):
    solid = ring(sides, GAP / 2, 9.0, -TH, 0.0, ROAD, x) + ring(sides, SEAT / 2, 0.8, -0.16, -TH, RIM, x)
    solid += ring(sides, 0.5, 0.7, DEEP, -0.16, WELL, x) + [box(WELL, (x, 0, DEEP - 0.1), (2, 2, 0.2), bevel=0)]
    for o in solid:
        body(o, "PASSIVE", "CONVEX_HULL")
    o = lid(sides, x)
    b = body(o, "ACTIVE", "CONVEX_HULL")
    b.mass, b.use_deactivation, b.linear_damping, b.angular_damping = 60, False, 0.01, 0.05
    rel = T0[shot] + round(RELEASE * FPS)
    cable = empty("cable")
    add("cylinder", STEEL, (0, 0, 3), (1, 1, 1), parent=cable, vertices=12, radius=0.009, depth=6)
    add("uv_sphere", STEEL, (0, 0, 0.012), (1, 1, 1), parent=cable, radius=0.028)
    b.kinematic = True
    b.keyframe_insert("kinematic", frame=1)
    b.keyframe_insert("kinematic", frame=rel)
    b.kinematic = False
    b.keyframe_insert("kinematic", frame=rel + 1)
    for f in range(T0[shot], rel + 1):
        m, top = lifted((f - T0[shot]) / FPS, x, lean)
        keyed(o, f, m)
        cable.location = top
        cable.keyframe_insert("location", frame=f)
    for i in range(1, 25):  # the freed cable whips up out of frame
        cable.location = top + Vector((0, 0, 4.0 * (i / 24) ** 1.6))
        cable.keyframe_insert("location", frame=rel + i)
    linear(cable)
    linear(o)
    lids[shot] = o

# ---- Simulate once from frame 1, then replace the simulation with plain keys (so any frame range renders the same) ----
path = {k: {} for k in lids}
for f in range(1, LENGTH + 1):
    scn.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    for k, o in lids.items():
        path[k][f] = o.evaluated_get(dg).matrix_world.copy()
bpy.ops.rigidbody.world_remove()
for k, o in lids.items():
    o.animation_data_clear()
    for f, m in path[k].items():
        keyed(o, f, m)
    linear(o)

for k in lids:
    for f in range(T0[k] + round(RELEASE * FPS) - 3, clay.LAST(k) + 1, 2):
        m = path[k][f]
        n = m.to_3x3() @ Vector((0, 0, 1))
        print("PROBE", k, f, "pos", [round(v - (30 if k == "round" and i == 0 else 0), 3) for i, v in enumerate(m.to_translation())], "tilt", round(math.degrees(math.acos(max(-1, min(1, n.z)))), 1))
end = {k: path[k][clay.LAST(k)].to_translation().z for k in lids}
assert end["square"] < DEEP + 0.7, f"square lid did not fall through: {end}"
assert end["round"] > -0.2, f"round lid fell through: {end}"

# ---- Camera and light ----
for shot, x in (("square", 0.0), ("round", 30.0)):
    cd = bpy.data.cameras.new(shot)
    cd.lens = 64
    c = bpy.data.objects.new(shot, cd)
    scn.collection.objects.link(c)
    c.location = (x - 0.85, -2.25, 2.75)
    c.rotation_euler = (Vector((x, 0, 0.16)) - c.location).to_track_quat("-Z", "Y").to_euler()
    mk = scn.timeline_markers.new(shot, frame=T0[shot])
    mk.camera = c
    if scn.camera is None:
        scn.camera = c
    light("POINT", (x, -0.1, -0.9), 6, (1, 1, 1), 0.2)  # so the lid can be followed down the shaft
sun = light("SUN", (0, 0, 5), 3.2, (1, 0.97, 0.92), 0.06)
sun.rotation_euler = (math.radians(38), math.radians(-28), 0)
scn.world = bpy.data.worlds.new("sky")
scn.world.use_nodes = True
scn.world.node_tree.nodes["Background"].inputs[0].default_value = (0.62, 0.68, 0.76, 1)
scn.world.node_tree.nodes["Background"].inputs[1].default_value = 0.55

scn.frame_start, scn.frame_end = clay.START, clay.END
if not opt.get("probe"):
    bpy.ops.render.render(animation=True)
