"""Comparison test: the ice house `cut` shot with worker2 (clay peg figure carrying the ice block) swapped for the
CC0 rigged "Man" (people/Man.glb, Quaternius), recoloured to the clay palette, mid-Walk, hands put on the block by IK.
Renders clay_close.png, glb_close.png and the shot's own frames. Run like icehouse.py (same arguments).
"""
import os
import runpy
import sys

import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import clay  # noqa: E402
from rigify_test import closeup, still  # noqa: E402  (importing it does not run the scene)

COLOURS = {"Shirt": ((0.82, 0.8, 0.74), 0), "Pants": ((0.78, 0.76, 0.7), 0), "Skin": ((0.62, 0.42, 0.3), 0.3),
           "Hair": ((0.2, 0.26, 0.5), 0), "Socks": ((0.35, 0.25, 0.18), 0), "Eyes": ((0.02, 0.02, 0.02), 0)}


def glb_figure(root_mw, block):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(HERE, "people", "Man.glb"))
    new = [o for o in bpy.data.objects if o not in before]
    rig = next(o for o in new if o.type == "ARMATURE")
    body = next(o for o in new if o.type == "MESH")
    top = rig
    while top.parent:  # the importer also adds a loose bone-shape object: move the rig's own root
        top = top.parent
    for m in body.data.materials:  # clay-palette materials in place of the pack's flat colours
        col, sss = COLOURS.get(m.name.split(".")[0], ((0.6, 0.6, 0.6), 0))
        body.data.materials[body.data.materials.find(m.name)] = clay.mat("glb_" + m.name, col, sss=sss)
    bpy.context.view_layer.update()
    # size and facing from the mesh itself: height to 1.75 m, front = side the eyes are on
    vs = [body.matrix_world @ v.co for v in body.data.vertices]
    h = max(v.z for v in vs) - min(v.z for v in vs)
    eyes = [body.matrix_world @ p.center for p in body.data.polygons
            if body.data.materials[p.material_index].name.startswith("glb_Eyes")]
    centre = sum(vs, Vector()) / len(vs)
    face = (sum(eyes, Vector()) / len(eyes) - centre) if eyes else Vector((0, -1, 0))
    face.z = 0
    turn = face.normalized().rotation_difference(Vector((0, 1, 0))).to_matrix().to_4x4()  # face local +Y like clay
    loc, rot, _ = root_mw.decompose()
    top.matrix_world = Matrix.Translation(loc) @ rot.to_matrix().to_4x4() @ turn @ Matrix.Scale(1.75 / h, 4) @ top.matrix_world
    # walk cycle, mid-stride, then IK the forearms onto the block's sides
    act = next(a for a in bpy.data.actions if "Walk" in a.name and "Run" not in a.name)
    rig.animation_data_create()
    rig.animation_data.action = act
    fwd, right = rot @ Vector((0, 1, 0)), rot @ Vector((1, 0, 0))
    bc = block.matrix_world.translation
    bpy.context.view_layer.update()  # hands at their placed, walking position before choosing sides
    for side in "LR":  # each hand takes the block side nearer it (the pack may mirror L/R)
        t = bpy.data.objects.new("ik_" + side, None)
        bpy.context.scene.collection.objects.link(t)
        hand = rig.matrix_world @ rig.pose.bones["Palm." + side].head
        t.location = bc + right * (0.38 if (hand - loc).dot(right) > 0 else -0.38) + Vector((0, 0, 0.04))
        c = rig.pose.bones["LowerArm." + side].constraints.new("IK")
        c.target, c.chain_count = t, 2
    bpy.context.view_layer.update()
    for side in "LR":
        print("RIGTEST glb hand", side, "reached", tuple(round(c, 2) for c in rig.matrix_world @ rig.pose.bones["LowerArm." + side].tail),
              "target", tuple(round(c, 2) for c in bpy.data.objects["ik_" + side].location))
    print("RIGTEST glb height", round(h, 3), "scale", round(1.75 / h, 3), "face", tuple(round(c, 2) for c in face))
    return rig


def finish(length):
    scn = bpy.context.scene
    scn.frame_set(clay.START)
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
    glb_figure(w.matrix_world.copy(), block)
    still(scn, cam, "glb_close.png")
    bpy.ops.render.render(animation=True)


clay.finish = finish
runpy.run_path(os.path.join(HERE, "icehouse.py"), run_name="__main__")
