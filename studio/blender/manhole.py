"""Why manhole covers are round. One thing moves at a time: a lid on a cable over its own hole.
Every shot has its own copy of the set (30 m apart). Until a lid is let go it is keyed; after that it is a real
rigid-body simulation (Bullet), run once and baked to keys, so any frame range renders the same.
Units: 1 = 1 m. Shapes: square (orange), circle (teal), Reuleaux triangle (yellow: constant width, so it can't fall either).
Run: blender -b -P studio/blender/manhole.py -- --out renders --start 1 --end 560 [--samples 16] [--res 1080] [--probe 1]
"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

import clay  # noqa: E402
from clay import FPS, T0, LAST, add, box, bsdf, empty, light, mat, mesh, opt  # noqa: E402

# ---- Timeline: seconds per line, and where a line cuts to its next shot (the studio project reads these) ----
DUR = [("hook", 2.5), ("weight", 3.9), ("why", 3.55), ("round", 2.43), ("stuck", 2.84), ("cta", 4.17)]
CUTS = {"hook": [1.1], "weight": [1.4], "why": [1.65], "round": [1.25], "stuck": [1.4], "cta": [2.4]}
LENGTH = clay.setup(DUR, seed=5)
scn = clay.scn
scn.render.use_motion_blur = True  # a fast fall without blur strobes
scn.cycles.sample_clamp_indirect = 4.0
scn.view_settings.exposure = 0.45

W, TH = 0.65, 0.04  # lid width (side / diameter), thickness
GAP, OPEN = 1.02, 0.88  # recess and opening under the lip, relative to the lid
ROOF, DEEP = -1.35, -3.2  # ceiling and floor of the chamber below
AIR = 0.12  # gap between road and a hanging lid


# ---- Shapes: convex outlines, centred, with a point or edge middle up (+y) where the cable holds ----
def outline(kind):
    if kind == "square":
        return [(W / 2 * a, W / 2 * b) for a, b in ((1, 1), (-1, 1), (-1, -1), (1, -1))]
    if kind == "round":
        return [(W / 2 * math.cos(2 * math.pi * i / 64), W / 2 * math.sin(2 * math.pi * i / 64)) for i in range(64)]
    corner = [(W / math.sqrt(3) * math.cos(math.radians(90 + 120 * i)), W / math.sqrt(3) * math.sin(math.radians(90 + 120 * i))) for i in range(3)]
    pts = []
    for i in range(3):  # each side is an arc of radius W around the opposite corner
        c = corner[(i + 2) % 3]
        a0, a1 = (math.atan2(p[1] - c[1], p[0] - c[0]) for p in (corner[i], corner[(i + 1) % 3]))
        a1 += 2 * math.pi if a1 < a0 else 0
        pts += [(c[0] + W * math.cos(a0 + (a1 - a0) * j / 20), c[1] + W * math.sin(a0 + (a1 - a0) * j / 20)) for j in range(20)]
    return pts


TOP = {k: max(y for _, y in outline(k)) for k in ("square", "round", "rounded")}
LOW = {k: min(y for _, y in outline(k)) for k in TOP}


def solid(parts):
    """Join prisms [(outline, scale inside or 0, scale outside, z0, z1)] into (verts, faces)."""
    vs, fs = [], []
    for poly, si, so, z0, z1 in parts:
        n, b = len(poly), len(vs)
        if not si:
            vs += [(x * so, y * so, z) for z in (z0, z1) for x, y in poly]
            fs += [tuple(b + i for i in range(n))[::-1], tuple(b + n + i for i in range(n))]
            fs += [(b + i, b + (i + 1) % n, b + n + (i + 1) % n, b + n + i) for i in range(n)]
        else:
            vs += [(x * s, y * s, z) for s, z in ((si, z0), (so, z0), (so, z1), (si, z1)) for x, y in poly]
            for k in range(4):
                k2 = (k + 1) % 4
                fs += [(b + k * n + i, b + k * n + (i + 1) % n, b + k2 * n + (i + 1) % n, b + k2 * n + i) for i in range(n)][::1]
    return vs, fs


def fix(o):
    """Consistent outward normals."""
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    o.select_set(False)
    return o


def prism(name, parts, m, x=0.0, parent=None, bevel=0.0):
    o = fix(mesh(name, *solid(parts), m, parent))
    o.location.x = x
    if bevel:
        md = o.modifiers.new("bevel", "BEVEL")
        md.width, md.segments, md.limit_method, md.angle_limit = bevel, 2, "ANGLE", math.radians(40)
    return o


# ---- Materials ----
def speckle(name, a, b, scale, rough, bump, metal=0.0, dist=0.004, detail=8, lo=0.42, hi=0.6, world=False):
    """Two colours mixed by fine noise, with matching bumps: asphalt, concrete, worn paint."""
    m = mat(name, a, rough=rough, metal=metal, bump=0, sss=0)
    nt, p = m.node_tree, bsdf(m)
    tc, nz, rp, bp = (nt.nodes.new("ShaderNode" + n) for n in ("TexCoord", "TexNoise", "ValToRGB", "Bump"))
    nz.inputs["Scale"].default_value, nz.inputs["Detail"].default_value = scale, detail
    rp.color_ramp.elements[0].position, rp.color_ramp.elements[1].position = lo, hi
    rp.color_ramp.elements[0].color, rp.color_ramp.elements[1].color = (*a, 1), (*b, 1)
    bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = bump, dist
    geo = nt.nodes.new("ShaderNodeNewGeometry")  # world: for boxes, whose own coordinates are stretched
    nt.links.new(geo.outputs["Position"] if world else tc.outputs["Object"], nz.inputs["Vector"])
    nt.links.new(nz.outputs["Fac"], rp.inputs["Fac"])
    nt.links.new(rp.outputs["Color"], p.inputs["Base Color"])
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], p.inputs["Normal"])
    return m




def nodes(m, *names):
    return [m.node_tree.nodes.new("ShaderNode" + n) for n in names]


def ramp(node, *stops):
    els = node.color_ramp.elements
    while len(els) < len(stops):
        els.new(0.5)
    for el, (pos, c) in zip(els, stops):
        el.position, el.color = pos, (*c, 1) if isinstance(c, tuple) else (c, c, c, 1)


def mult(m, a, b):
    """Colour a times colour b."""
    x, = nodes(m, "MixRGB")
    x.blend_type, x.inputs[0].default_value = "MULTIPLY", 1
    m.node_tree.links.new(a, x.inputs[1])
    m.node_tree.links.new(b, x.inputs[2])
    return x.outputs[0]


def asphalt():
    """Small dark stones, only a few of them pale, with soft lighter and darker patches from wear."""
    m = mat("road", (0.1, 0.1, 0.1), rough=0.8, bump=0, sss=0)
    ln, p = m.node_tree.links.new, bsdf(m)
    tc, vo, sep, rp, bp, nz, pr = nodes(m, "TexCoord", "TexVoronoi", "SeparateColor", "ValToRGB", "Bump", "TexNoise", "ValToRGB")
    vo.inputs["Scale"].default_value = 135
    ramp(rp, (0.0, (0.022, 0.023, 0.026)), (0.8, (0.046, 0.046, 0.049)), (1.0, (0.095, 0.093, 0.09)))
    nz.inputs["Scale"].default_value, nz.inputs["Detail"].default_value = 1.7, 6
    ramp(pr, (0.35, 0.72), (0.65, 1.15))
    bp.invert = True
    bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = 0.6, 0.003
    for t in (vo, nz):
        ln(tc.outputs["Object"], t.inputs["Vector"])
    ln(vo.outputs["Color"], sep.inputs[0])
    ln(sep.outputs[0], rp.inputs["Fac"])
    ln(nz.outputs["Fac"], pr.inputs["Fac"])
    ln(mult(m, rp.outputs["Color"], pr.outputs["Color"]), p.inputs["Base Color"])
    ln(vo.outputs["Distance"], bp.inputs["Height"])
    ln(bp.outputs["Normal"], p.inputs["Normal"])
    return m


def painted(name, color):
    """Painted cast iron: pitted, dirty, and rubbed to bare metal along edges and studs."""
    m = mat(name, color, rough=0.45, bump=0, sss=0)
    ln, p = m.node_tree.links.new, bsdf(m)
    tc, nz, fine, bv, geo, dot, edge, chip, total, wear, dirt, mix, bp, rr = nodes(
        m, "TexCoord", "TexNoise", "TexNoise", "Bevel", "NewGeometry", "VectorMath", "Math", "Math", "Math", "ValToRGB", "ValToRGB", "MixRGB", "Bump", "MapRange")
    for t, sc, d in ((nz, 22, 10), (fine, 170, 4)):
        t.inputs["Scale"].default_value, t.inputs["Detail"].default_value = sc, d
        ln(tc.outputs["Object"], t.inputs["Vector"])
    bv.samples = 8
    bv.inputs["Radius"].default_value = 0.011
    dot.operation = "DOT_PRODUCT"
    ln(bv.outputs["Normal"], dot.inputs[0])
    ln(geo.outputs["Normal"], dot.inputs[1])
    edge.operation, edge.inputs[0].default_value = "SUBTRACT", 1.0  # 0 on flat faces, higher at edges
    ln(dot.outputs["Value"], edge.inputs[1])
    chip.operation, chip.inputs[1].default_value, chip.inputs[2].default_value = "MULTIPLY_ADD", 9.0, 0.0
    ln(edge.outputs[0], chip.inputs[0])
    total.operation = "ADD"
    ln(chip.outputs[0], total.inputs[0])
    ln(nz.outputs["Fac"], total.inputs[1])
    ramp(wear, (0.70, 0.0), (0.76, 1.0))
    ln(total.outputs[0], wear.inputs["Fac"])
    ramp(dirt, (0.28, tuple(c * 0.55 for c in color)), (0.62, color))
    ln(nz.outputs["Fac"], dirt.inputs["Fac"])
    mix.inputs[2].default_value = (0.36, 0.34, 0.32, 1)
    ln(wear.outputs["Color"], mix.inputs[0])
    ln(dirt.outputs["Color"], mix.inputs[1])
    ln(mix.outputs[0], p.inputs["Base Color"])
    ln(wear.outputs["Color"], p.inputs["Metallic"])
    rr.inputs["To Min"].default_value, rr.inputs["To Max"].default_value = 0.6, 0.32
    ln(nz.outputs["Fac"], rr.inputs["Value"])
    ln(rr.outputs["Result"], p.inputs["Roughness"])
    bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = 0.45, 0.0015
    ln(fine.outputs["Fac"], bp.inputs["Height"])
    ln(bp.outputs["Normal"], p.inputs["Normal"])
    return m


def concrete(name, joints=None):
    """Stained concrete; joints: "wall" lays it in blocks, "slab" casts a floor or ceiling in wide panels."""
    m = mat(name, (0.3, 0.29, 0.27), rough=0.9, bump=0, sss=0)
    ln, p = m.node_tree.links.new, bsdf(m)
    geo, nz, rp, bp = nodes(m, "NewGeometry", "TexNoise", "ValToRGB", "Bump")
    nz.inputs["Scale"].default_value, nz.inputs["Detail"].default_value, nz.inputs["Roughness"].default_value = 16, 12, 0.7
    ramp(rp, (0.3, (0.25, 0.24, 0.22)), (0.7, (0.42, 0.41, 0.385)))
    ln(geo.outputs["Position"], nz.inputs["Vector"])
    ln(nz.outputs["Fac"], rp.inputs["Fac"])
    color, height = rp.outputs["Color"], nz.outputs["Fac"]
    if joints:
        sep, along, com, br = nodes(m, "SeparateXYZ", "Math", "CombineXYZ", "TexBrick")
        ln(geo.outputs["Position"], sep.inputs[0])
        if joints == "wall":  # walls run along x or along y: the sum follows either
            ln(sep.outputs["X"], along.inputs[0])
            ln(sep.outputs["Y"], along.inputs[1])
            ln(along.outputs[0], com.inputs["X"])
            ln(sep.outputs["Z"], com.inputs["Y"])
        else:
            ln(sep.outputs["X"], com.inputs["X"])
            ln(sep.outputs["Y"], com.inputs["Y"])
        ln(com.outputs[0], br.inputs["Vector"])
        br.inputs["Scale"].default_value, br.inputs["Mortar Size"].default_value = (1.3, 0.014) if joints == "wall" else (0.6, 0.005)
        br.inputs["Color1"].default_value, br.inputs["Color2"].default_value = (1, 1, 1, 1), (0.72, 0.72, 0.72, 1)
        br.inputs["Mortar"].default_value = (0.35, 0.35, 0.35, 1)
        color = mult(m, color, br.outputs["Color"])
        height = mult(m, height, br.outputs["Color"])
    bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = 0.6, 0.012
    ln(color, p.inputs["Base Color"])
    ln(height, bp.inputs["Height"])
    ln(bp.outputs["Normal"], p.inputs["Normal"])
    return m


ROAD = asphalt()
STRIPE = speckle("stripe", (0.16, 0.16, 0.16), (0.72, 0.71, 0.67), 110, 0.7, 0.4, lo=0.27, hi=0.37, world=True)
IRON = speckle("iron", (0.30, 0.295, 0.29), (0.40, 0.395, 0.385), 130, 0.5, 0.2, metal=0.5, dist=0.001)
WALL, BLOCKS, SLAB = concrete("wall"), concrete("blocks", "wall"), concrete("slab", "slab")
PAINT = {"square": painted("orange", (0.62, 0.105, 0.008)), "round": painted("teal", (0.005, 0.22, 0.215)), "rounded": painted("yellow", (0.82, 0.47, 0.008))}
STEEL = mat("steel", (0.25, 0.25, 0.27), rough=0.35, metal=0.9, bump=0, sss=0)
HAT = mat("hat", (0.95, 0.62, 0.02), rough=0.35, bump=0, sss=0)
LINE = mat("line", (1, 1, 1), bump=0, sss=0, emit=3.0)


# ---- One set: road with a hole, shaft, chamber; and its lid ----
def plate(poly, inner, outer, z0, z1, m, x):
    """A plate with a hole as convex wedges, so each is its own exact collision shape."""
    out, n = [], len(poly)
    for i in range(n):
        (ax, ay), (bx, by) = poly[i], poly[(i + 1) % n]
        ring = [(ax * inner, ay * inner), (ax * outer, ay * outer), (bx * outer, by * outer), (bx * inner, by * inner)]
        o = mesh("wedge", [(*p, z) for z in (z0, z1) for p in ring],
                 [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], m)
        o.location.x = x
        out.append(o)
    return out


def ground(kind, x, deep):
    poly = outline(kind)
    tube = outline("round")

    def wedges(shape, *a):
        """Round plates collide as 32 flat sides (tested drops), but are drawn with 64."""
        if len(shape) < 60:
            return plate(shape, *a)
        plate(shape, *a)
        coarse = plate(shape[::2], *a)
        for o in coarse:
            o.hide_render = True
        return coarse

    parts = wedges(poly, GAP + 0.09, 26, -0.16, 0.0, ROAD, x)
    parts += wedges(poly, GAP, GAP + 0.09, -0.16, 0.003, IRON, x) + wedges(poly, OPEN, GAP, -0.16, -TH - 0.001, IRON, x)
    parts += wedges(tube, 1.5, 2.0, ROOF, -0.16, WALL, x)  # the shaft is wider than any opening
    box(STRIPE, (x + 0.3, 1.28, 0.002), (9, 0.34, 0.004), rot=(0, 0, math.radians(-9)), bevel=0)
    for i in range(4):  # ladder rungs on the shaft wall
        add("cylinder", IRON, (x + 0.0, 0.44, -0.35 - 0.28 * i), rot=(0, math.pi / 2, 0), radius=0.012, depth=0.26)
        for sx in (-0.124, 0.124):  # bent back into the wall
            add("cylinder", IRON, (x + sx, 0.48, -0.35 - 0.28 * i), rot=(math.pi / 2, 0, 0), radius=0.012, depth=0.1)
    if deep:
        parts += wedges(tube, 2.0, 12.0, ROOF, ROOF + 0.3, WALL, x)
        parts += [box(SLAB, (x, 0, DEEP - 0.1), (5.0, 5.0, 0.2), bevel=0)]
        for cx, cy, sx, sy in ((2.3, 0, 0.2, 5), (-2.3, 0, 0.2, 5), (0, 2.3, 5, 0.2), (0, -2.3, 5, 0.2)):
            parts.append(box(BLOCKS, (x + cx, cy, (ROOF + DEEP) / 2), (sx, sy, ROOF - DEEP), bevel=0))
    else:
        parts += wedges(tube, 1.5, 2.0, DEEP, ROOF, WALL, x) + [box(WALL, (x, 0, DEEP - 0.1), (2, 2, 0.2), bevel=0)]
    return parts


def lid(kind, x):
    poly, m = outline(kind), PAINT[kind]
    o = prism("lid", [(poly, 0, 1, -TH / 2, TH / 2)], m, x, bevel=0.004)
    h = TH / 2
    parts = [(poly, 0.87, 0.95, h - 0.001, h + 0.006), (poly, 0.36, 0.42, h - 0.001, h + 0.006), (poly, 0.80, 0.93, -h - 0.012, -h + 0.001)]
    stud = [(0.017 * math.cos(math.pi * i / 4), 0.017 * math.sin(math.pi * i / 4)) for i in range(8)]
    def inside(px, py, s):
        return all((bx - ax) * s * (py - ay * s) - (by - ay) * s * (px - ax * s) > 0 for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]))
    for i in range(-5, 6):
        for j in range(-5, 6):
            px, py = i * 0.066, j * 0.066
            if inside(px, py, 0.80) and (not inside(px, py, 0.49) or inside(px, py, 0.30)):
                parts.append(([(px + a, py + b) for a, b in stud], 0, 1, h - 0.001, h + 0.006))
    prism("relief", parts, m, 0, parent=o, bevel=0.0015)
    for a in (0, math.pi / 2):  # ribs underneath
        box(m, (0, 0, -h - 0.005), (W * 0.8, 0.03, 0.012), parent=o, rot=(0, 0, a), bevel=0)
    return o


def ease(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * t * (t * (6 * t - 15) + 10)


def hang(kind, x, yaw, swing):
    """Matrix of a lid hanging on edge over the middle of its hole, and the cable end. Swing is about the cable end."""
    top = Vector((x, 0, AIR + TOP[kind] - LOW[kind]))
    rot = Matrix.Rotation(math.radians(yaw), 3, "Z") @ Matrix.Rotation(math.radians(90 + swing), 3, "X")
    return Matrix.Translation(top - rot @ Vector((0, TOP[kind], 0))) @ rot.to_4x4(), top


def body(o, kind="PASSIVE", mass=1.0):
    bpy.context.view_layer.objects.active = o
    bpy.ops.rigidbody.object_add(type=kind)
    b = o.rigid_body
    b.collision_shape, b.mesh_source, b.friction, b.restitution = "CONVEX_HULL", "BASE", 0.45, 0.2
    b.use_margin, b.collision_margin = True, 0.0005
    if kind == "ACTIVE":
        b.mass, b.use_deactivation, b.linear_damping, b.angular_damping = mass, False, 0.01, 0.05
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


# ---- Shots: (name, first frame, last frame, lid, release in seconds from the shot's line or None, yaw(t), swing(t)[, metres off centre]) ----
# The first round drop is dead centre, like the square one: it jams in the rim. The second is nearer one edge, so it topples
# into its seat (offset found with manhole_sweep.py). It is simulated at 45 degrees, where that was tested, then turned.
at = lambda line, s=0.0: T0[line] + round(s * FPS)
sway = lambda a, t: a * math.sin(2 * math.pi * t / 1.9)  # a 0.9 m pendulum swings once in 1.9 s
C = CUTS
SHOTS = [
    ("hook", at("hook"), LAST("hook"), "square", at("hook", 1.27), lambda t: 12 + 33 * ease((t + 0.15) / 1.1), lambda t: sway(2.5, t + 0.75)),
    ("up", at("weight"), at("weight", C["weight"][0]) - 1, "square", at("weight", 0.6), lambda t: 45, lambda t: sway(1.5, t)),
    ("floor", at("weight", C["weight"][0]), LAST("weight"), "square", at("weight", 0.87), lambda t: 45, lambda t: sway(1.2, t + 0.63)),
    ("why", at("why"), LAST("why"), "square", at("why", 2.72), lambda t: 45 * ease((t - 1.65) / 0.8), lambda t: 0),
    ("round", at("round"), LAST("round"), "round", None, lambda t: 180 * ease((t + 0.1) / 2.4), lambda t: 0),
    ("stuck1", at("stuck"), at("stuck", C["stuck"][0]) - 1, "round", at("stuck", 0.53), lambda t: -15 + 60 * ease(t / 0.5), lambda t: 0.6),
    ("stuck2", at("stuck", C["stuck"][0]), LAST("stuck"), "round", at("stuck", 1.5), lambda t: -35, lambda t: 3, -0.18),
    ("cta", at("cta"), LAST("cta"), "rounded", None, lambda t: -28 + 40 * ease(t / 3.8), lambda t: sway(2.5, t - 4.17 + 0.75)),
]
bpy.ops.rigidbody.world_add()
w = scn.rigidbody_world
w.substeps_per_frame, w.solver_iterations = 60, 60
w.point_cache.frame_start, w.point_cache.frame_end = 1, LENGTH
scn.frame_start, scn.frame_end = 1, LENGTH
moving, X = {}, {}
for i, (name, f0, f1, kind, rel, yaw, swing, *off) in enumerate(SHOTS):
    x = X[name] = 30.0 * {"stuck1": 6, "stuck2": 5}.get(name, i)
    parts = ground(kind, x, name in ("up", "floor"))
    o = lid(kind, x)
    line = next(k for k in T0 if T0[k] <= f0 <= LAST(k))
    diagram = name in ("why", "round")
    if diagram:  # its shadow swept the road: bigger than the lid itself
        for q in (o, *o.children):
            q.visible_shadow = False
    cable = None
    if not diagram:
        cable = empty("cable")
        add("cylinder", STEEL, (0, 0, 3.05), parent=cable, vertices=12, radius=0.009, depth=6)
        add("torus", STEEL, (0, 0, 0.03), rot=(math.pi / 2, 0, 0), parent=cable, major_radius=0.032, minor_radius=0.009)
    first = min(f0, rel or f0) - 2
    last = rel if rel else f1
    for f in range(max(first, 1), last + 1):
        t = (f - T0[line]) / FPS
        m, top = hang(kind, x, yaw(t), swing(t))
        if off:
            side = m.to_3x3() @ Vector((0, 0, 1)) * off[0]
            m, top = Matrix.Translation(side) @ m, top + side
        keyed(o, f, Matrix.Translation((x, 0, 0)) @ Matrix.Rotation(math.radians(45 - yaw(t)), 4, "Z") @ Matrix.Translation((-x, 0, 0)) @ m if name == "stuck2" else m)
        if cable:
            cable.location = top
            cable.keyframe_insert("location", frame=f)
    if rel:
        for p in parts:
            body(p)
        b = body(o, "ACTIVE", 60)
        if off:  # the seating drop needs a slippery rim
            for q in (*parts, o):
                q.rigid_body.friction = 0.12
        b.kinematic = True
        b.keyframe_insert("kinematic", frame=1)
        b.keyframe_insert("kinematic", frame=rel)
        b.kinematic = False
        b.keyframe_insert("kinematic", frame=rel + 1)
        moving[name] = (o, f0, f1, rel)
        if cable:
            for j in range(1, 25):  # the freed cable whips up out of frame
                cable.location = top + Vector((0, 0, 4.0 * (j / 24) ** 1.6))
                cable.keyframe_insert("location", frame=rel + j)
    linear(o)
    if cable:
        linear(cable)

# A hard hat on the chamber floor: someone works here
hx = X["floor"]
dome = [(0.125 * math.cos(a), 0.125 * math.sin(a) * 0.95) for a in (math.pi / 2 * i / 8 for i in range(9))]
hat = clay.revolve("hat", [(0.165, 0.0), (0.165, 0.008), (0.127, 0.014)] + [(r, z + 0.014) for r, z in dome[1:-1]] + [(0.002, 0.134), (0.002, 0.0)], HAT, segs=32)
fix(hat)
hat.location = (hx - 0.145, 0.59, DEEP + 0.002)
prism("ridge", [([(0.134 * math.cos(math.pi * i / 16), 0.137 * math.sin(math.pi * i / 16)) for i in range(17)], 0, 1, -0.014, 0.014)], HAT, 0, parent=hat)
hat.children[0].rotation_euler.x = math.pi / 2
hat.children[0].location = (0, 0, 0.014)
hat.rotation_euler.z = math.radians(35)

# ---- Simulate once, then replace the simulation with plain keys ----
path = {k: {} for k in moving}
for f in range(1, LENGTH + 1):
    scn.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    for k, (o, *_r) in moving.items():
        path[k][f] = o.evaluated_get(dg).matrix_world.copy()
bpy.ops.rigidbody.world_remove()
# A round hole is the same from every side, so turning a finished drop about the hole's middle is still correct physics.
turn = Matrix.Translation((X["stuck2"], 0, 0)) @ Matrix.Rotation(math.radians(-35 - 45), 4, "Z") @ Matrix.Translation((-X["stuck2"], 0, 0))
path["stuck2"] = {f: turn @ m for f, m in path["stuck2"].items()}
hits = {}
for k, (o, f0, f1, rel) in moving.items():
    o.animation_data_clear()
    for f in range(max(f0 - 2, 1), f1 + 2):
        keyed(o, f, path[k][min(f, LENGTH)])
    linear(o)
    z = {f: path[k][f].to_translation() for f in path[k]}
    for f in range(rel + 3, f1):
        dv = ((z[f + 1] - z[f]) - (z[f] - z[f - 1])) * FPS
        if dv.length > 0.9:
            hits.setdefault(k, []).append((f, round(dv.length, 1)))
    n = path[k][f1].to_3x3() @ Vector((0, 0, 1))
    end = z[f1] - Vector((X[k], 0, 0))
    print("PROBE", k, "release", rel, "hits", hits.get(k), "end", [round(v, 2) for v in end], "tilt", round(math.degrees(math.acos(max(-1, min(1, n.z))))))
for k in ("hook", "up", "floor", "why"):
    assert path[k][moving[k][2]].to_translation().z < -0.5, f"{k}: the square lid did not fall through"
for k in ("stuck1", "stuck2"):
    p = path[k][moving[k][2]].to_translation() - Vector((X[k], 0, 0))
    if k == "stuck1":
        for f in range(moving[k][3], moving[k][2] + 1, 3):
            q = path[k][f]
            print("PROBE jam", f, round(q.to_translation().z, 3), "tilt", round(math.degrees(math.acos(max(-1, min(1, (q.to_3x3() @ Vector((0, 0, 1))).z)))), 1))
        assert p.z > 0, f"{k}: the round lid fell in: {p}"
    else:
        assert p.xy.length < 0.02 and p.z > -0.03, f"{k}: the round lid did not seat: {p}"

# ---- The 300 pounds land: chips jump off the floor and the hat hops, once ----
land = next(f for f, _ in hits["floor"])
hop = hat.location.copy()
for j in range(0, 10):
    t = j / FPS
    hat.location = hop + Vector((0, 0, max(0.0, 0.75 * t - 4.9 * t * t)))
    hat.keyframe_insert("location", frame=land + j)
rnd = random.Random(3)
for i in range(22):
    ang, out, up, size = rnd.uniform(0, 2 * math.pi), rnd.uniform(0.5, 1.5), rnd.uniform(0.8, 2.0), rnd.uniform(0.006, 0.015)
    side = rnd.uniform(-0.3, 0.3)  # they start along the edge that hits
    start = path["floor"][land].to_translation()
    edge = path["floor"][land].to_3x3() @ Vector((1, 0, 0))
    chip = box(WALL, (0, 0, 0), (size, size * 0.7, size * 0.6), bevel=0)
    for j in range(0, 22):
        t = j / FPS
        tt = min(t, 2 * up / 9.8)  # then they lie where they fell
        chip.location = (start.x + edge.x * side + math.cos(ang) * out * tt, start.y + edge.y * side + math.sin(ang) * out * tt, DEEP + size * 0.3 + up * tt - 4.9 * tt * tt)
        chip.rotation_euler = (ang + 14 * tt, 9 * tt, ang)
        chip.keyframe_insert("location", frame=land + j)
        chip.keyframe_insert("rotation_euler", frame=land + j)
    for f, hidden in ((1, True), (land, False)):
        chip.hide_render = hidden
        chip.keyframe_insert("hide_render", frame=f)
    linear(chip)
linear(hat)

# ---- Diagram arrows: the white line is the widest way across the hole, then the width of the round lid ----
def arrow(x, length, z, wide=0.012):
    root = empty("arrow", (x, 0, z))
    h = 0.05
    box(LINE, (0, 0, 0), (length - h, wide, 0.004), parent=root, bevel=0)
    for s in (1, -1):
        mesh("head", [(s * length / 2, 0, 0), (s * (length / 2 - h), 0.028, 0), (s * (length / 2 - h), -0.028, 0)], [(0, 1, 2)], LINE, root)
    for c in root.children:
        c.visible_shadow = False
    return root


a = arrow(X["why"], W * OPEN * math.sqrt(2), 0.95)
a.rotation_euler.z = math.radians(45)
for f, s in ((at("why"), 0.001), (at("why", 0.25), 0.001), (at("why", 0.95), 1.0), (LAST("why"), 1.0)):
    clay.key(a, "scale", f, Vector((s, max(s, 0.001), 1)))
for c in a.children:  # gone in one frame as the lid drops: shrinking it smeared the tips
    for f, hidden in ((1, False), (at("why", 2.72), True)):
        c.hide_render = hidden
        c.keyframe_insert("hide_render", frame=f)
b_ = arrow(X["round"], W, 0.95, 0.006)  # thin: the lid it measures is thin too
for f in range(T0["round"], LAST("round") + 1):
    b_.rotation_euler.z = math.radians(SHOTS[4][5]((f - T0["round"]) / FPS))
    b_.keyframe_insert("rotation_euler", frame=f)
linear(b_)

# ---- Cameras: still, except for a short shake on a heavy hit ----
street = ((-0.95, -2.3, 2.75), (0, 0, -0.13), 55)  # aimed low: the hole sits above the captions
close = ((-0.95, -2.3, 2.75), (0, 0, -0.07), 62)
CAMS = {"hook": street, "cta": close, "stuck1": close, "stuck2": ((0.95, -1.9, 1.75), (0, 0, -0.03), 50),
        "up": ((0.30, -0.20, DEEP + 0.25), (0, 0.02, 0), 30), "floor": ((-1.6, -1.8, DEEP + 1.15), (0.0, 0, DEEP - 0.12), 31),
        "why": ((0, -0.21, 14), (0, -0.20, 0), 265), "round": ((0, -0.21, 14), (0, -0.20, 0), 265)}
# The second framing of a line: same place and angle, tighter or wider, from the line's cut on
PUNCH = {"hook": close, "why": ((0, -0.20, 14), (0, -0.19, 0), 300), "round": ((0, -0.20, 14), (0, -0.19, 0), 300), "cta": street}
for name, f0, view in [(s[0], s[1], CAMS[s[0]]) for s in SHOTS] + [(k, at(k, C[k][0]), v) for k, v in PUNCH.items()]:
    (px, py, pz), (ax, ay, az), lens = view
    cd = bpy.data.cameras.new(name)
    cd.lens, cd.clip_start = lens, 0.02
    c = bpy.data.objects.new(name, cd)
    scn.collection.objects.link(c)
    c.location = (X[name] + px, py, pz)
    c.rotation_euler = (Vector((X[name] + ax, ay, az)) - c.location).to_track_quat("-Z", "Y").to_euler()
    scn.timeline_markers.new(name, frame=f0).camera = c
    if scn.camera is None:
        scn.camera = c
    if name == "floor":  # the one slow push-in, after the lid has landed
        for f in range(at("weight", 2.2), f0 + LAST("weight") - f0 + 1):
            cd.lens = lens * (1 + 0.14 * ease((f - at("weight", 2.2)) / (LAST("weight") - at("weight", 2.2))))
            cd.keyframe_insert("lens", frame=f)
    base, strong = c.location.copy(), [h for h in hits.get(name, []) if h[1] > 2.0][:1]
    if strong and name != "why":
        size = 0.02 if name == "floor" else 0.007
        for j in range(0, 12):
            c.location = base + Vector((0, 0, size * math.exp(-j / 3) * math.cos(j * 2.2) if j else 0))
            c.keyframe_insert("location", frame=strong[0][0] + j)

# ---- Light: low warm sun and blue sky on the street, a work lamp below ----
for name in X:
    if name in ("up", "floor"):
        light("AREA", (X[name] - 1.3, 1.3, ROOF - 0.15), 95, (1, 0.84, 0.64), 0.4).rotation_euler = (math.radians(-35), math.radians(-35), 0)
        if name == "up":  # seen from below, daylight through the hole drew a bright triangle on the shaft
            continue
        s = light("SPOT", (X[name], 0, 2.2), 900, (0.85, 0.93, 1.0), 0.1)
        s.data.spot_size, s.data.spot_blend = math.radians(50), 0.3
    else:
        light("POINT", (X[name], -0.1, -1.3), 7, (1, 0.8, 0.55), 0.15)
fill = light("POINT", (X["up"] + 0.25, -0.35, DEEP + 0.9), 22, (1, 0.86, 0.68), 0.2)  # the worker's lamp: lights the lid and shaft from below
fill.visible_camera = False
sun = light("SUN", (0, 0, 5), 7.0, (1, 0.84, 0.64), 0.02)
sun.rotation_euler = (math.radians(40), math.radians(-34), 0)
# Looking up the shaft, a sliver of sun on its wall looked like a glitch: shade that one set from the sun
shade = box(WALL, Vector((X["up"], 0, 0)) + sun.rotation_euler.to_matrix() @ Vector((0, 0, 9)), (3, 3, 0.05), rot=sun.rotation_euler, bevel=0)
shade.visible_camera = False
scn.world = bpy.data.worlds.new("sky")
scn.world.use_nodes = True
bg = scn.world.node_tree.nodes["Background"]
bg.inputs[0].default_value, bg.inputs[1].default_value = (0.60, 0.69, 0.86, 1), 0.7
wn = scn.world.node_tree  # seen directly, the sky is a clear blue; its light stays neutral
ray, seen, pick = (wn.nodes.new("ShaderNode" + n) for n in ("LightPath", "Background", "MixShader"))
seen.inputs[0].default_value, seen.inputs[1].default_value = (0.16, 0.40, 0.85, 1), 0.9
wn.links.new(ray.outputs["Is Camera Ray"], pick.inputs[0])
wn.links.new(bg.outputs[0], pick.inputs[1])
wn.links.new(seen.outputs[0], pick.inputs[2])
wn.links.new(pick.outputs[0], wn.nodes["World Output"].inputs["Surface"])

scn.frame_start, scn.frame_end = clay.START, clay.END
if not opt.get("probe"):
    bpy.ops.render.render(animation=True)
