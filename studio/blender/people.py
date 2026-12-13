"""Swap clay peg-doll figures for the rigged CC0 character (people/Man.glb, Quaternius) without touching a scene's choreography.

Use from a runner script before the scene runs:  people.capture()  (wraps clay.person), then in finish: people.swap_all().
Each clay figure keeps its empties and keys; the character rides on them:
  - placed on the figure's body empty (walks, turns and sits with it), sized to 1.75 m;
  - hands and feet IK onto where the clay hands and feet are (so walk, dig, squat, point all carry over);
  - a carried block (p["carry"] = (block, f0, f1)) is held by its sides instead;
  - waist lean copied from the clay torso; shown/hidden with the clay root;
  - dressed from the clay colours: long-sleeved coat, trousers, knee-length tunic if the figure had a robe, turban/cap.
The clay meshes move to a collection that is not rendered.
"""
import math
import os

import bpy
from mathutils import Matrix, Vector

import clay

HERE = os.path.dirname(os.path.abspath(__file__))
GLB = os.path.join(HERE, "people", "Man.glb")
HEIGHT = 1.75
PEOPLE = []  # (dict from clay.person, its kwargs, the clay meshes it made)

HAND = ("Palm", "MiddleHand", "Fingers", "Thumb")
LEG = ("UpperLeg", "LowerLeg")
HEAD = ("Head", "Neck")


def wrap(orig):
    """A person() that records each clay figure for swap_all(). For scenes with their own person() (plague.py)."""
    def person(name, coat, loc, **kw):
        before = set(bpy.data.objects)
        p = orig(name, coat, loc, **kw)
        PEOPLE.append((p, dict(kw, coat=coat), [o for o in bpy.data.objects if o not in before and o.type == "MESH"]))
        return p
    return person


def capture():
    clay.person = wrap(clay.person)


def _empty(name, parent, loc=(0, 0, 0)):
    o = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(o)
    o.parent, o.location = parent, loc
    return o


def _import():
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=GLB)
    new = [o for o in bpy.data.objects if o not in before]
    rig = next(o for o in new if o.type == "ARMATURE")
    body = next(o for o in new if o.type == "MESH" and o.parent is not None)
    top = rig
    while top.parent:
        top = top.parent
    for o in new:  # loose helpers the importer adds (bone shapes): out of the render
        if o.type == "MESH" and o is not body:
            o.hide_render = True
    # the pack's limb bones are stubs (knee and ankle at one point): run each to the next joint so IK aims the right end
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    eb = rig.data.edit_bones
    for s in "LR":
        for bone, nxt in (("UpperLeg", "LowerLeg"), ("LowerLeg", "Foot"), ("UpperArm", "LowerArm"), ("LowerArm", "Palm")):
            eb[f"{bone}.{s}"].tail = eb[f"{nxt}.{s}"].head
    bpy.ops.object.mode_set(mode="OBJECT")
    if rig.animation_data:
        rig.animation_data.action = None  # rest pose: the IK and the clay keys drive him
    for pb in rig.pose.bones:
        pb.rotation_mode = "XYZ"
    return rig, body, top


def _dominant_groups(body):
    names = {g.index: g.name for g in body.vertex_groups}
    dom = []
    for v in body.data.vertices:
        g = max(v.groups, key=lambda x: x.weight, default=None)
        dom.append(names.get(g.group, "") if g else "")
    return dom


def _dress(body, kw, name):
    """Recolour by body part: the pack's T-shirt and shorts become a long-sleeved coat and trousers."""
    hat = kw.get("hat")
    coat = clay.mat(name + "_m_coat", kw["coat"])
    legs = clay.mat(name + "_m_legs", tuple(c * 0.8 for c in kw.get("skirt") or kw["coat"]))  # trousers a shade darker than the robe
    skin = clay.mat(name + "_m_skin", kw.get("skin", (0.86, 0.62, 0.5)), sss=0.3)
    shoe = clay.mat("shoe", (0.1, 0.08, 0.07))
    eye = clay.mat("eye", (0.02, 0.02, 0.02), rough=0.25, bump=0)
    top = clay.mat(name + "_m_hat", kw.get("hat_color", (0.9, 0.9, 0.86)) if hat else kw.get("hair", (0.24, 0.15, 0.09)))
    old = [m.name.split(".")[0] for m in body.data.materials]
    dom = _dominant_groups(body)
    zs = [(body.matrix_world @ v.co).z for v in body.data.vertices]
    z0, z1 = min(zs), max(zs)
    idx = []
    for p in body.data.polygons:
        was = old[p.material_index] if p.material_index < len(old) else ""
        groups = [dom[i] for i in p.vertices]
        g = max(set(groups), key=groups.count)
        h = (sum(zs[i] for i in p.vertices) / len(p.vertices) - z0) / (z1 - z0)  # 0 at the soles, 1 at the crown
        if h < 0.06:  # the pack's black "Eyes" material is on the shoes too: go by height
            idx.append(3)
        elif was == "Eyes" and h > 0.8:
            idx.append(4)
        elif was == "Hair":
            idx.append(5)
        elif g.startswith(HAND) or g.startswith(HEAD):
            idx.append(2)
        elif g.startswith(LEG) or was == "Pants":
            idx.append(1)
        else:
            idx.append(0)
    body.data.materials.clear()  # this resets the faces' indices: set them after
    for m in (coat, legs, skin, shoe, eye, top):
        body.data.materials.append(m)
    body.data.polygons.foreach_set("material_index", idx)
    print("PEOPLE", name, "faces per part", [idx.count(i) for i in range(6)])
    return coat, top


def _calibrate(rig, bone, candidates, score):
    """Pick the IK pole angle that scores best (the pack's bone rolls are unknown until we try)."""
    c = rig.pose.bones[bone].constraints["IK"]
    best = None
    for a in candidates:
        c.pole_angle = math.radians(a)
        bpy.context.view_layer.update()
        s = score()
        if best is None or s > best[0]:
            best = (s, a)
    c.pole_angle = math.radians(best[1])
    return best[1]


def _ik(rig, bone, target, pole=None, pole_bone=None):
    c = rig.pose.bones[bone].constraints.new("IK")
    c.name, c.target, c.chain_count = "IK", target, 2
    if pole is not None:
        c.pole_target = pole
        if pole_bone:
            c.pole_subtarget = pole_bone
    return c


def _drive_hidden(o, root):
    d = o.driver_add("hide_render").driver
    d.type = "SCRIPTED"
    v = d.variables.new()
    v.name, v.type = "h", "SINGLE_PROP"
    v.targets[0].id, v.targets[0].data_path = root, "hide_render"
    d.expression = "h"


def swap(p, kw, parts, hidden):
    name = p["root"].name
    scn = bpy.context.scene
    rig, body, top = _import()
    rig.name, body.name = name + "_rig", name + "_man"
    coat, hatm = _dress(body, kw, name)
    bpy.context.view_layer.update()
    # size and facing from the mesh: feet on the floor, front (the eyes' side) along the clay figure's +Y
    vs = [body.matrix_world @ v.co for v in body.data.vertices]
    z0, z1 = min(v.z for v in vs), max(v.z for v in vs)
    s = HEIGHT / (z1 - z0)
    eyes = [body.matrix_world @ q.center for q in body.data.polygons if q.material_index == 4]
    face = sum(eyes, Vector()) / len(eyes) - sum(vs, Vector()) / len(vs)
    face.z = 0
    turn = face.normalized().rotation_difference(Vector((0, 1, 0))).to_matrix().to_4x4()
    m0 = top.matrix_world.copy()
    top.parent = p["body"]
    top.matrix_parent_inverse = Matrix()
    top.matrix_basis = Matrix.Translation((0, 0, -z0 * s)) @ turn @ Matrix.Scale(s, 4) @ m0
    for o in parts:  # the clay figure stops rendering; its empties keep moving
        for c in list(o.users_collection):
            c.objects.unlink(o)
        hidden.objects.link(o)
    scn.frame_set(1)
    bpy.context.view_layer.update()
    W = rig.matrix_world
    inv = p["body"].matrix_world.inverted()

    def local(bone, end="head"):  # a bone's rest point in the clay body's space
        b = rig.data.bones[bone]
        return inv @ (W @ (b.head_local if end == "head" else b.tail_local))

    # hands: an IK goal that follows the clay hand, or the carried block's side while carrying
    for side in "LR":
        arm = p["arm"][0 if local("Palm." + side).x < 0 else 1]  # clay arm[0] is the figure's left (x < 0)
        hand = _empty(f"{name}_hand{side}", arm, (0, 0, -0.57))
        goal = _empty(f"{name}_goal{side}", None)
        cl = goal.constraints.new("COPY_LOCATION")
        cl.target = hand
        if "carry" in p:
            blk, f0, f1 = p["carry"]
            scn.frame_set(f0)
            bpy.context.view_layer.update()
            right = blk.matrix_world.to_quaternion() @ Vector((1, 0, 0))
            sx = 1 if local("Palm." + side).x > 0 else -1
            grip = _empty(f"{name}_grip{side}", blk)
            grip.location = blk.matrix_world.inverted() @ (blk.matrix_world.translation + right * sx * 0.37)
            cb = goal.constraints.new("COPY_LOCATION")
            cb.target = grip
            clay.key(cb, "influence", 1, 0.0, "CONSTANT")
            clay.key(cb, "influence", f0, 1.0, "CONSTANT")
            clay.key(cb, "influence", f1 + 1, 0.0, "CONSTANT")
            scn.frame_set(1)
        pole = _empty(f"{name}_elbow{side}", p["torso"], ((-0.5 if local("Palm." + side).x < 0 else 0.5), -0.7, 0.2))
        _ik(rig, "LowerArm." + side, goal, pole)
    # feet: IK goals where the clay shoes are (the clay legs may be scaled to nothing inside a robe: undo that)
    for side in "LR":
        leg = p["leg"][0 if local("Foot." + side).x < 0 else 1]
        k = 1 / max(abs(leg.scale.x), 1e-6)
        ankle = local("LowerLeg." + side, "tail")
        goal = _empty(f"{name}_ankle{side}", leg, (0, 0, (ankle.z - clay.HIP) * k))
        floor = goal.constraints.new("LIMIT_LOCATION")  # feet on the ground: a step lifts them a little, the clay squat
        floor.use_min_z, floor.min_z, floor.owner_space = True, ankle.z, "WORLD"  # swings them up level with the hips
        floor.use_max_z, floor.max_z = True, ankle.z + 0.15
        _ik(rig, "LowerLeg." + side, goal, rig, "PoleTarget." + side)
        foot = _empty(f"{name}_foot{side}", goal, (local("Foot." + side) - ankle) * k)  # rides on the (floor-clamped) ankle goal
        rig.pose.bones["Foot." + side].constraints.new("COPY_LOCATION").target = foot
    bpy.context.view_layer.update()
    # pole angles: knees forward when the feet come up, elbows back/out when the hands come in
    for side in "LR":
        g = bpy.data.objects[f"{name}_ankle{side}"]
        z = g.location.z
        g.location.z = z * 0.6
        _calibrate(rig, "LowerLeg." + side, (-180, -90, 0, 90), lambda: (inv @ (rig.matrix_world @ rig.pose.bones["LowerLeg." + side].head)).y)
        g.location.z = z
        h = bpy.data.objects[f"{name}_hand{side}"]
        hz = h.location.z
        h.location.z = hz * 0.4
        _calibrate(rig, "LowerArm." + side, (-180, -90, 0, 90), lambda: -(inv @ (rig.matrix_world @ rig.pose.bones["LowerArm." + side].head)).y)
        h.location.z = hz
    # waist lean from the clay torso (sign found by trying it)
    ab = rig.pose.bones["Abdomen"]
    fc = ab.driver_add("rotation_euler", 0)
    d = fc.driver
    d.type = "SCRIPTED"
    v = d.variables.new()
    v.name, v.type = "r", "TRANSFORMS"
    v.targets[0].id, v.targets[0].transform_type, v.targets[0].transform_space = p["torso"], "ROT_X", "LOCAL_SPACE"
    keep = p["torso"].rotation_euler.x
    p["torso"].rotation_euler.x = -0.5  # clay: negative = lean forward
    for sign in ("r", "-r"):
        d.expression = sign
        bpy.context.view_layer.update()
        if (inv @ (rig.matrix_world @ rig.pose.bones["Head"].head)).y > 0.05:
            break
    p["torso"].rotation_euler.x = keep
    # robe: a knee-length tunic over the trousers; turban or cap on the head
    extra = []
    if kw.get("skirt"):
        hip = local("Hips")
        top_z = hip.z + 0.12
        hem = 0.05 if kw.get("hat") == "coif" else 0.45  # women (coif) wear floor-length skirts; men a knee-length robe
        t = clay.add("cone", clay.mat(name + "_m_tunic", kw["skirt"]), (0, 0, (top_z + hem) / 2), (1, 1, 1),
                     parent=p["body"], vertices=28, radius1=0.31 if hem > 0.2 else 0.36, radius2=0.2, depth=top_z - hem)
        extra.append(t)
    if kw.get("hat") in ("turban", "cap", "coif", "brim"):
        hv = [body.matrix_world @ body.data.vertices[i].co for q in body.data.polygons if q.material_index == 5
              for i in q.vertices]
        c = sum(hv, Vector()) / len(hv)
        r = max((Vector((v.x, v.y, 0)) - Vector((c.x, c.y, 0))).length for v in hv)
        top_z = max(v.z for v in hv)
        parts_hat = [clay.add("uv_sphere", hatm, (c.x, c.y, top_z - r * 0.35), (r * 1.08, r * 1.08, r * 0.75), segments=20, ring_count=10)]
        if kw["hat"] == "turban":
            parts_hat.append(clay.add("torus", hatm, (c.x, c.y, top_z - r * 0.6), (1, 1, 1.25), major_radius=r * 1.0,
                                      minor_radius=r * 0.42, major_segments=28, minor_segments=12))
        if kw["hat"] == "brim":  # a felt hat: crown plus a wide flat brim
            parts_hat.append(clay.add("cylinder", hatm, (c.x, c.y, top_z - r * 0.45), (r * 1.75, r * 1.75, r * 0.05), vertices=28))
        bpy.context.view_layer.update()
        for o in parts_hat:
            mw = o.matrix_world.copy()
            o.parent, o.parent_type, o.parent_bone = rig, "BONE", "Head"
            bpy.context.view_layer.update()
            o.matrix_world = mw
        extra += parts_hat
    for o in [body, *extra]:
        _drive_hidden(o, p["root"])
    print("PEOPLE", name, "scale", round(s, 3), "lean", d.expression,
          "poles", [round(math.degrees(rig.pose.bones[b].constraints["IK"].pole_angle)) for b in
                    ("LowerArm.L", "LowerArm.R", "LowerLeg.L", "LowerLeg.R")])
    return rig


def swap_all():
    hidden = bpy.data.collections.new("clay_hidden")
    bpy.context.scene.collection.children.link(hidden)
    hidden.hide_render = True
    for p, kw, parts in PEOPLE:
        swap(p, kw, parts, hidden)
