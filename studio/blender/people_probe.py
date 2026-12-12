"""Probe: what the pack's materials and vertex groups cover on Man.glb (height on the body, dominant bone)."""
import collections
import os

import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.join(os.path.dirname(os.path.abspath(__file__)), "people", "Man.glb"))
body = next(o for o in bpy.data.objects if o.type == "MESH" and o.parent is not None)
names = {g.index: g.name for g in body.vertex_groups}
zs = [(body.matrix_world @ v.co).z for v in body.data.vertices]
z0, z1 = min(zs), max(zs)
rows = collections.defaultdict(list)
for p in body.data.polygons:
    h = (sum(zs[i] for i in p.vertices) / len(p.vertices) - z0) / (z1 - z0)
    gs = []
    for i in p.vertices:
        g = max(body.data.vertices[i].groups, key=lambda x: x.weight, default=None)
        gs.append(names.get(g.group, "?") if g else "-")
    rows[body.data.materials[p.material_index].name].append((round(h, 2), max(set(gs), key=gs.count)))
for m, r in rows.items():
    hs = sorted(x[0] for x in r)
    print("PROBE mat", m, "faces", len(r), "h", hs[0], hs[len(hs) // 2], hs[-1], collections.Counter(x[1] for x in r).most_common(6))
for m, r in rows.items():
    for band in (0, 0.1, 0.2, 0.3, 0.4, 0.5):
        c = collections.Counter(x[1] for x in r if band <= x[0] < band + 0.1)
        if c:
            print("PROBE band", m, band, c.most_common(4))
