"""Geometry checks on a built scene, without rendering: run in probe mode before any render is spent.

For each shot, at its first, middle and last frame, it reports:
  float   a person hangs above what is under it, or a prop in view touches nothing at all
  clip    a person's body passes through a solid object (not the floor under its feet, not what it carries)
  frame   a person whose head is cut by the top of the frame, who is half out at the side, or too small to read
  new     meshes that come into the camera's view in this shot (a review list: this is how a stray prop is spotted)
People are found by structure: an empty with a child named <name>_body (clay.person and plague.person both do this).
Prints lines that start with "PROBE check" and writes the same data to scenecheck.json.
"""
import json

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from mathutils.bvhtree import BVHTree

FLOAT_GAP = 0.06    # m between an object's lowest point and what is under it
TINY = 0.06         # a person shorter than this share of the frame height can't be read
AIR_OK = ("sky", "sun", "cloud", "star", "bird", "arrow", "flame", "smoke", "moon", "lamp", "light", "cam", "rope",
          "sign", "text", "beam", "roof", "window", "shutter", "cross", "label", "plank")  # name parts allowed to hang


def _meshes():
    return [o for o in bpy.context.scene.objects if o.type == "MESH"]


def _visible(o):
    if o.hide_render:
        return False
    s = o.matrix_world.to_scale()
    return max(abs(s.x), abs(s.y), abs(s.z)) > 0.01  # clay.hide() scales every axis to ~0; a flat plane has z=0


def _corners(o):
    m = o.matrix_world
    return [m @ Vector(c) for c in o.bound_box]


def _box(o):
    c = _corners(o)
    return Vector([min(v[i] for v in c) for i in range(3)]), Vector([max(v[i] for v in c) for i in range(3)])


def _overlap(a, b, pad=0.0):
    return all(a[0][i] - pad < b[1][i] and b[0][i] - pad < a[1][i] for i in range(3))


_cache = {}


def _bvh(o, dg):
    """World-space BVH of the evaluated mesh (modifiers such as booleans applied), cached for the current frame."""
    if o not in _cache:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        m = o.matrix_world
        _cache[o] = BVHTree.FromPolygons([m @ v.co for v in me.vertices], [p.vertices[:] for p in me.polygons])
        ev.to_mesh_clear()
    return _cache[o]


def _root_of(o, roots):
    while o is not None:
        if o in roots:
            return o
        o = o.parent
    return None


def _people():
    names = {o.name for o in bpy.context.scene.objects}
    return [o for o in bpy.context.scene.objects if o.type == "EMPTY" and o.name + "_body" in names]


def check(shots, out="scenecheck.json"):
    """shots: [(name, first_frame, last_frame)]. Returns the report and prints it."""
    scn = bpy.context.scene
    people = _people()
    roots = set(people)
    owner = {o: _root_of(o, roots) for o in _meshes()}
    report, seen = [], set()
    for name, f0, f1 in shots:
        found = {"shot": name, "float": [], "clip": [], "frame": [], "new": []}
        for f in sorted({f0, (f0 + f1) // 2, f1}):
            scn.frame_set(f)
            dg = bpy.context.evaluated_depsgraph_get()
            _cache.clear()
            vis = [o for o in _meshes() if _visible(o)]
            box = {o: _box(o) for o in vis}
            # --- people: support, clipping, framing
            for p in people:
                parts = [o for o in vis if owner[o] is p]
                if not parts:
                    continue
                lo = Vector([min(box[o][0][i] for o in parts) for i in range(3)])
                hi = Vector([max(box[o][1][i] for o in parts) for i in range(3)])
                mid = (lo + hi) / 2
                hit, under = _down(vis, box, dg, Vector((mid.x, mid.y, lo.z + 0.3)), owner)
                if hit is not None and lo.z - hit > FLOAT_GAP:
                    found["float"].append(f"f{f} {p.name} {lo.z - hit:.2f} m above {under}")
                body = [_bvh(o, dg) for o in parts]
                for o in vis:
                    if owner[o] is not None or not _overlap(box[o], (lo, hi)) or box[o][1].z < lo.z + 0.5 * (hi.z - lo.z):
                        continue  # other people (their own check), no contact, or floor/seat/bed below the hips
                    if box[o][0].z > hi.z - 0.02 and box[o][1].z - box[o][0].z < 0.1:
                        continue
                    t = _bvh(o, dg)
                    if any(b.overlap(t) for b in body):
                        found["clip"].append(f"f{f} {p.name} through {o.name}")
                cam = scn.camera
                if cam:
                    pts = [world_to_camera_view(scn, cam, v) for o in parts for v in _corners(o)]
                    if all(v.z > 0 for v in pts):
                        ins = [0 <= v.x <= 1 and 0 <= v.y <= 1 for v in pts]
                        if any(ins):
                            h = max(v.y for v in pts) - min(v.y for v in pts)
                            cx = (max(v.x for v in pts) + min(v.x for v in pts)) / 2
                            if max(v.y for v in pts) > 1 and h < 1.4:
                                found["frame"].append(f"f{f} {p.name} head cut by the top of the frame")
                            elif not all(ins) and 0.05 < cx < 0.95 and (min(v.x for v in pts) < 0 or max(v.x for v in pts) > 1):
                                found["frame"].append(f"f{f} {p.name} half out of the side of the frame")
                            if all(ins) and h < TINY:
                                found["frame"].append(f"f{f} {p.name} only {h:.0%} of frame height")
            # --- props hanging in the air (only what the camera sees, so the list stays short)
            for o in vis:
                if owner[o] is not None or o.parent is not None or any(k in o.name.lower() for k in AIR_OK):
                    continue
                lo, hi = box[o]
                if lo.z < 0.05 or not _in_view(scn, o):
                    continue
                if not any(q is not o and _overlap(box[q], box[o], pad=0.02) for q in vis):
                    found["float"].append(f"f{f} {o.name} touches nothing, {lo.z:.2f} m up")  # wall-hung things touch the wall
            # --- review list: meshes first seen by the camera in this shot
            for o in vis:
                if o.name not in seen and _in_view(scn, o):
                    seen.add(o.name)
                    found["new"].append(o.name)
        for k in ("float", "clip", "frame"):
            found[k] = _dedupe(found[k])
        report.append(found)
        for k in ("float", "clip", "frame"):
            for line in found[k]:
                print("PROBE check", name, k, line)
        print("PROBE check", name, "new", ", ".join(found["new"][:40]) + (" ..." if len(found["new"]) > 40 else ""))
    n = sum(len(r[k]) for r in report for k in ("float", "clip", "frame"))
    print("PROBE check total", n, "issues over", len(report), "shots")
    with open(out, "w") as fh:
        json.dump(report, fh, indent=1)
    return report


def _down(vis, box, dg, origin, owner):
    """Highest surface below origin among visible non-person meshes: (height, name), or (None, None)."""
    best, name = None, None
    for o in vis:
        lo, hi = box[o]
        if owner[o] is not None or lo.z > origin.z or not (lo.x <= origin.x <= hi.x and lo.y <= origin.y <= hi.y):
            continue
        loc = _bvh(o, dg).ray_cast(origin, Vector((0, 0, -1)))[0]
        if loc is not None and (best is None or loc.z > best):
            best, name = loc.z, o.name
    return best, name


def _in_view(scn, o):
    pts = [world_to_camera_view(scn, scn.camera, v) for v in _corners(o)]
    xs, ys = [v.x for v in pts], [v.y for v in pts]
    return any(v.z > 0 for v in pts) and max(xs) > 0 and min(xs) < 1 and max(ys) > 0 and min(ys) < 1


def _dedupe(lines):
    """Same issue on several sampled frames -> one line listing the frames."""
    by = {}
    for ln in lines:
        f, rest = ln.split(" ", 1)
        key = rest.split(" m ")[0].rsplit(" ", 1)[0] if " m " in rest else rest
        by.setdefault(key, [rest, []])[1].append(f)
    return [f"{'/'.join(fs)} {rest}" for rest, fs in by.values()]
