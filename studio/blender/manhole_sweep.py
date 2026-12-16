"""Tries many ways of dropping the round lid and prints where each one comes to rest (probe only, nothing rendered)."""
import os
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "manhole.py"), encoding="utf-8").read()
exec(src.split("# ---- Shots:")[0])
bpy.ops.rigidbody.world_add()
w = scn.rigidbody_world
w.substeps_per_frame, w.solver_iterations = 60, 60
END_ = 100
w.point_cache.frame_start, w.point_cache.frame_end = 1, END_
runs = []
for lean in (3, 8, 14, 20, 28):
    for off in (-0.10, -0.05, 0.0, 0.05):
        for fr in (0.45, 0.2):
            x = 4.0 * len(runs)
            for p in wedges(outline("round"), GAP, 2.0, -0.16, 0.0, ROAD, x) + wedges(outline("round"), OPEN, GAP, -0.16, -TH - 0.001, IRON, x):
                body(p).friction = fr
            o = prism("lid", [(outline("round"), 0, 1, -TH / 2, TH / 2)], IRON, x)
            m, _ = hang("round", x, 45, lean)
            m = Matrix.Translation(m.to_3x3() @ Vector((0, 0, 1)) * off) @ m
            b = body(o, "ACTIVE", 60)
            b.friction = fr
            for f in (1, 4):
                keyed(o, f, m)
            b.kinematic = True
            b.keyframe_insert("kinematic", frame=1)
            b.keyframe_insert("kinematic", frame=4)
            b.kinematic = False
            b.keyframe_insert("kinematic", frame=5)
            runs.append((o, x, lean, off, fr, []))
for f in range(1, END_ + 1):
    scn.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    for o, x, *_r, log in runs:
        log.append(o.evaluated_get(dg).matrix_world.copy())
for o, x, lean, off, fr, log in runs:
    p = log[-1].to_translation() - Vector((x, 0, 0))
    q = [m.to_translation() for m in log]
    rest = next((i for i in range(5, END_) if all((q[j] - q[-1]).length < 0.004 for j in range(i, END_))), END_)
    print("PROBE", "SEATED" if abs(p.z + TH / 2) < 0.004 else "------", "lean", lean, "off", off, "friction", fr, "end", [round(v, 3) for v in p], "rest after", rest - 4)
