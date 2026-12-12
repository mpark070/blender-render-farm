"""Comparison test: the ice house scene with worker2 (the clay peg figure carrying the ice block in `cut`) swapped for a
figure built only from Blender's built-ins: a Rigify human metarig as the skeleton, a smooth body grown from its bones
(skin modifier), auto-weighted to the rig, hands and feet placed by IK on the block and the ground. No downloaded files.
Run like icehouse.py (same arguments); it renders the requested frames of the swapped scene.
"""
import math
import os
import runpy
import sys

import bpy
from mathutils import Euler, Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import clay  # noqa: E402

BODY = [  # (bone, radius at head, radius at tail)
    ("spine", 0.16, 0.15), ("spine.001", 0.15, 0.15), ("spine.002", 0.15, 0.16), ("spine.003", 0.16, 0.12),
    ("spine.004", 0.06, 0.055), ("spine.005", 0.055, 0.05),
    ("thigh.L", 0.085, 0.06), ("shin.L", 0.06, 0.042), ("foot.L", 0.045, 0.035),
    ("thigh.R", 0.085, 0.06), ("shin.R", 0.06, 0.042), ("foot.R", 0.045, 0.035),
    ("shoulder.L", 0.06, 0.055), ("upper_arm.L", 0.05, 0.04), ("forearm.L", 0.04, 0.032), ("hand.L", 0.035, 0.03),
    ("shoulder.R", 0.06, 0.055), ("upper_arm.R", 0.05, 0.04), ("forearm.R", 0.04, 0.032), ("hand.R", 0.035, 0.03),
]


def rig_figure(root_mw, block, robe, skin, turban):
    bpy.ops.preferences.addon_enable(module="rigify")
    bpy.ops.object.armature_human_metarig_add()
    rig = bpy.context.active_object
    bones = rig.data.bones
    top = max(b.tail_local.z for b in bones)
    s = 1.75 / top
    # place: clay figures face local +Y, the metarig faces -Y
    loc, rot, _ = root_mw.decompose()
    rig.matrix_world = Matrix.Translation(loc) @ rot.to_matrix().to_4x4() @ Matrix.Rotation(math.pi, 4, "Z") @ Matrix.Scale(s, 4)
    # body mesh: one vertex per bone end, edges along the bones, radius per vertex
    verts, edges, rad, index = [], [], [], {}

    def vid(p, r):
        k = tuple(round(c, 4) for c in p)
        if k not in index:
            index[k] = len(verts)
            verts.append(Vector(p))
            rad.append(r)
        else:
            rad[index[k]] = max(rad[index[k]], r)
        return index[k]

    for name, r0, r1 in BODY:
        b = bones[name]
        edges.append((vid(b.head_local, r0 / s), vid(b.tail_local, r1 / s)))
    hips = vid(bones["spine"].head_local, 0.16 / s)
    for side in "LR":  # join the legs to the hips and the shoulders to the chest
        edges.append((hips, vid(bones["thigh." + side].head_local, 0.09 / s)))
        edges.append((vid(bones["spine.003"].head_local, 0.16 / s), vid(bones["shoulder." + side].head_local, 0.06 / s)))
    me = bpy.data.meshes.new("rigbody")
    me.from_pydata([tuple(v) for v in verts], edges, [])
    body = bpy.data.objects.new("rigbody", me)
    bpy.context.scene.collection.objects.link(body)
    body.matrix_world = rig.matrix_world.copy()
    sk = body.modifiers.new("skin", "SKIN")
    for i, r in enumerate(rad):
        me.skin_vertices[0].data[i].radius = (r, r)
    me.skin_vertices[0].data[hips].use_root = True
    body.modifiers.new("smooth", "SUBSURF").levels = 2
    sk.use_smooth_shade = True
    bpy.context.view_layer.objects.active = body
    for md in list(body.modifiers):
        bpy.ops.object.modifier_apply(modifier=md.name)
    for p in body.data.polygons:
        p.use_smooth = True
    # robe on the body below the chest, skin on hands and neck: by height of the face centre
    body.data.materials.append(robe)
    body.data.materials.append(skin)
    neck_z = bones["spine.004"].head_local.z
    wrist = [bones["hand." + sd].head_local for sd in "LR"]
    for p in body.data.polygons:
        c = p.center
        p.material_index = 1 if c.z > neck_z or min((c - w).length for w in wrist) < 0.09 / s else 0
    # head, eyes and turban ride on the head bone (built in world space, then parented keeping their place)
    fwd = rot @ Vector((0, 1, 0))
    right = rot @ Vector((1, 0, 0))
    head = bones["spine.006"]
    hc = rig.matrix_world @ ((head.head_local + head.tail_local) / 2)
    eye = clay.mat("eye", (0.02, 0.02, 0.02), rough=0.25, bump=0)
    parts = [clay.add("uv_sphere", skin, tuple(hc), (0.12, 0.13, 0.14), segments=28, ring_count=16),
             clay.add("torus", turban, tuple(hc + Vector((0, 0, 0.06))), (1, 1, 1.2), major_radius=0.12, minor_radius=0.05,
                      major_segments=28, minor_segments=12),
             clay.add("uv_sphere", turban, tuple(hc + Vector((0, 0, 0.1))), (0.12, 0.12, 0.08), segments=20, ring_count=10)]
    for sx in (-1, 1):
        parts.append(clay.add("uv_sphere", eye, tuple(hc + right * sx * 0.045 + fwd * 0.115 + Vector((0, 0, 0.02))),
                              (0.018, 0.012, 0.022), segments=12, ring_count=8))
    bpy.context.view_layer.update()
    for o in parts:
        mw = o.matrix_world.copy()
        o.parent, o.parent_type, o.parent_bone = rig, "BONE", "spine.006"
        bpy.context.view_layer.update()
        o.matrix_world = mw
    # skin the body to the rig: only the bones the body is grown from deform it (face/finger bones make heat weighting fail)
    used = {n for n, _, _ in BODY} | {"spine.006"}
    for bn in rig.data.bones:
        bn.use_deform = bn.name in used
    bpy.ops.object.select_all(action="DESELECT")
    body.select_set(True)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    # IK: hands on the block's sides, feet in a mid stride on the ground
    bc = block.matrix_world.translation
    targets = {"hand.L": bc - right * 0.38 + Vector((0, 0, 0.04)), "hand.R": bc + right * 0.38 + Vector((0, 0, 0.04)),
               "foot.L": loc + fwd * 0.2 - right * 0.1 + Vector((0, 0, 0.08)),
               "foot.R": loc - fwd * 0.18 + right * 0.1 + Vector((0, 0, 0.08))}
    chain = {"hand": "forearm", "foot": "shin"}
    for bone, p in targets.items():
        t = bpy.data.objects.new("ik_" + bone, None)
        bpy.context.scene.collection.objects.link(t)
        t.location = p
        c = rig.pose.bones[chain[bone.split(".")[0]] + bone[-2:]].constraints.new("IK")
        c.target, c.chain_count = t, 2
    rig.pose.bones["spine"].location = (0, -0.03 / s, 0)  # hips settle a little into the stride
    rig.pose.bones["spine.002"].rotation_mode = "XYZ"
    rig.pose.bones["spine.002"].rotation_euler = Euler((math.radians(6), 0, 0))  # lean into the load
    rig.hide_render = True
    bpy.context.view_layer.update()
    for bone, p in targets.items():
        pb = rig.pose.bones[chain[bone.split(".")[0]] + bone[-2:]]
        print("RIGTEST", bone, "target", tuple(round(c, 2) for c in p), "reached",
              tuple(round(c, 2) for c in rig.matrix_world @ pb.tail))
    return rig, body


def closeup(scn, w):
    """A camera 2.6 m off the figure's front-right, framing it head to toe."""
    loc, rot, _ = w.matrix_world.decompose()
    fwd, right = rot @ Vector((0, 1, 0)), rot @ Vector((1, 0, 0))
    cd = bpy.data.cameras.new("close")
    cam = bpy.data.objects.new("close", cd)
    scn.collection.objects.link(cam)
    cd.lens, cd.dof.use_dof = 30, False
    cam.location = loc + fwd * 2.0 + right * 2.2 + Vector((0, 0, 1.3))
    cam.rotation_euler = (loc + Vector((0, 0, 0.85)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    return cam


def still(scn, cam, name):
    keep = scn.camera, scn.render.filepath
    scn.camera, scn.render.filepath = cam, os.path.join(clay.OUT, name)
    bpy.ops.render.render(write_still=True)
    scn.camera, scn.render.filepath = keep


def finish(length):
    scn = bpy.context.scene
    f = clay.START
    scn.frame_set(f)
    w = bpy.data.objects["worker2"]
    cam = closeup(scn, w)
    still(scn, cam, "clay_close.png")
    for o in bpy.data.objects:  # hide the clay figure: everything under worker2
        p = o
        while p is not None and p is not w:
            p = p.parent
        if p is w:
            o.hide_render = True
    block = next(o for o in scn.objects if o.type == "MESH" and 0.69 < o.dimensions.x < 0.71
                 and abs(o.dimensions.z - 0.22) < 0.01 and o.matrix_world.translation.z > 0.5)
    robe = clay.mat("rig_robe", (0.82, 0.8, 0.74))
    sk = clay.mat("rig_skin", (0.62, 0.42, 0.3), sss=0.3)
    turban = clay.mat("rig_turban", (0.2, 0.26, 0.5))
    rig_figure(w.matrix_world.copy(), block, robe, sk, turban)
    still(scn, cam, "rig_close.png")
    bpy.ops.render.render(animation=True)  # the shot's own camera, as f_<frame>.png


if __name__ == "__main__":  # glb_test.py imports closeup/still from here
    clay.finish = finish  # icehouse.py imports finish from clay: it gets this one
    runpy.run_path(os.path.join(HERE, "icehouse.py"), run_name="__main__")
