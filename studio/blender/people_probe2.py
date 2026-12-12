"""Probe the swapped ice house at a frame: leg bones, goals and shin materials of each figure. No render."""
import collections
import os
import runpy
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import clay  # noqa: E402
import people  # noqa: E402

people.capture()


def finish(length):
    people.swap_all()
    for f in (1383, 2048):
        bpy.context.scene.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        for p, kw, parts in people.PEOPLE:
            n = p["root"].name
            rig = bpy.data.objects[n + "_rig"]
            if bpy.data.objects[n + "_man"].evaluated_get(dg).hide_render:
                continue
            W = rig.matrix_world
            r = lambda v: tuple(round(c, 2) for c in v)
            for s in "LR":
                pb = rig.pose.bones
                print("PROBE", f, n, s, "hip", r(W @ pb["UpperLeg." + s].head), "knee", r(W @ pb["LowerLeg." + s].head),
                      "ankle", r(W @ pb["LowerLeg." + s].tail), "foot", r(W @ pb["Foot." + s].head),
                      "goal", r(bpy.data.objects[f"{n}_ankle{s}"].matrix_world.translation),
                      "ftgt", r(bpy.data.objects[f"{n}_foot{s}"].matrix_world.translation))
            body = bpy.data.objects[n + "_man"]
            me = body.evaluated_get(dg).to_mesh()
            mats = [m.name for m in body.data.materials]
            c = collections.Counter()
            for q in me.polygons:
                z = (body.matrix_world @ q.center).z
                c[(round(z, 1), mats[q.material_index])] += 1
            print("PROBE", f, n, "faces by height", sorted(k for k in c if k[0] < 0.7))
            print("PROBE", f, n, "mats", [(m.name, tuple(round(x, 2) for x in m.diffuse_color[:3])) for m in body.data.materials])


clay.finish = finish
runpy.run_path(os.path.join(HERE, "icehouse.py"), run_name="__main__")
