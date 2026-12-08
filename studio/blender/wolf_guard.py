"""'You built a guard dog': sheep graze, wolves come out of the trees, a dog grows two more heads (on real necks), becomes
horse-sized, gets spiked collars, then fights the wolves off and they run. Ten shots with real camera angles.

Animals (all CC0 1.0, by Quaternius): Husky and Wolf from "Ultimate Animated Animals" (studio/blender/animals, copied into
packs/uaa by .github/actions/blender) and the Sheep from "Farm Animals" (packs/).
Renders a clean video; voice, captions, badges and sound are added by the studio (projects/wolfguard).

Run: blender -b -P studio/blender/wolf_guard.py -- --out renders --start 1 --end 720 [--samples 20] [--res 720]
Fixed seed: every machine builds the identical scene, so frame ranges can render in parallel.
"""
import math
import random
import re
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
opt = {args[i].lstrip("-"): args[i + 1] for i in range(0, len(args) - 1, 2)}
OUT, START, END = opt.get("out", "renders"), int(opt.get("start", 1)), int(opt.get("end", 720))
SAMPLES, RES = int(opt.get("samples", 20)), int(opt.get("res", 720))
FARM = "packs/Farm Animals by @Quaternius/Blends/"
UAA = "packs/uaa/"

# ---- Timeline (frames at 24 fps). Each shot starts at its frame; the studio's badges use the same moments. ----
SHOT_STARTS = {"open": 1, "emerge": 85, "blind": 151, "heads": 223, "grow": 301, "collar": 367,
               "charge": 421, "clash": 493, "flee": 565, "hero": 637}
LENGTH = 720  # the whole video; START/END only pick which frames this machine renders, the scene never depends on them
HEADS, BIG, COLLAR, ATTACK = 235, 310, 378, 505  # extra heads pop / growth starts / collars pop / wolves strike
DOG_LEN, WOLF_LEN, SHEEP_UNIT = 1.0, 2.4, 0.2  # metres nose to tail; the farm sheep pack's units -> metres
BIG_K = 3.0  # horse-sized
BLEND = 4  # frames to cross-fade between animation clips
# Ground speed per metre of body length for each moving clip (measuring the feet gave nonsense: ~0.7 m/s at a gallop).
SPEED = {"Walk": 0.85, "Gallop": 4.0}

random.seed(7)
bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene
scn.render.engine = "CYCLES"
scn.cycles.device = "CPU"
scn.cycles.samples = SAMPLES
scn.cycles.use_denoising = True
scn.cycles.max_bounces, scn.cycles.diffuse_bounces, scn.cycles.glossy_bounces = 4, 2, 1
scn.render.use_persistent_data = True
scn.render.use_motion_blur = True
scn.render.motion_blur_shutter = 0.5
scn.render.resolution_x, scn.render.resolution_y = RES, RES * 16 // 9
scn.render.fps = 24
scn.frame_start, scn.frame_end = START, END
scn.render.image_settings.file_format = "PNG"
scn.render.filepath = OUT.rstrip("/") + "/f_"
scn.view_settings.view_transform = "Standard"


def upd():
    bpy.context.view_layer.update()


def mat(name, color, rough=0.6, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    return m


def prim(kind, material, loc=(0, 0, 0), scale=(1, 1, 1), rot=(0, 0, 0), smooth=False, **kw):
    getattr(bpy.ops.mesh, f"primitive_{kind}_add")(location=loc, rotation=rot, **kw)
    o = bpy.context.active_object
    o.scale = scale
    o.data.materials.append(material)
    if smooth:
        bpy.ops.object.shade_smooth()
    return o


def empty(name, parent=None, loc=(0, 0, 0)):
    e = bpy.data.objects.new(name, None)
    scn.collection.objects.link(e)
    e.parent, e.location = parent, loc
    return e


def smooth(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def linear_keys(obj):
    if obj.animation_data and obj.animation_data.action:
        for fc in obj.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"


def world_points(mesh_obj):
    """The mesh's vertices as the armature currently deforms them, in world space."""
    upd()
    ev = mesh_obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m = ev.to_mesh()
    pts = [ev.matrix_world @ v.co for v in m.vertices]
    ev.to_mesh_clear()
    return pts


def pop(obj, frame, grow=1.15):
    """Scales [obj] from nothing at [frame], with a little overshoot."""
    base = obj.scale.copy()
    for f, k in ((1, 0.001), (frame - 1, 0.001), (frame + 4, grow), (frame + 9, 1.0)):
        obj.scale = base * k
        obj.keyframe_insert("scale", frame=f)


# ---------------------------------------------------------------------------------------------------------------
# Animals
# ---------------------------------------------------------------------------------------------------------------
def clip_name(action_name):
    n = action_name.split("|")[-1].replace("_AnimalArmature", "")
    return re.sub(r"\.\d+$", "", n)


class Animal:
    """One imported glTF animal, wrapped in a 'rig' empty: the animal faces the rig's +Y, feet on its origin."""

    def __init__(self, glb, length):
        before_o, before_a = set(bpy.data.objects), set(bpy.data.actions)
        bpy.ops.import_scene.gltf(filepath=glb)
        new = [o for o in bpy.data.objects if o not in before_o]
        for o in [o for o in new if o.type == "MESH" and not o.vertex_groups]:  # a stray helper sphere in the pack
            new.remove(o)
            bpy.data.objects.remove(o)
        self.arm = next(o for o in new if o.type == "ARMATURE")
        self.mesh = next(o for o in new if o.type == "MESH")
        root = next(o for o in new if o.parent is None)
        self.clips = {}
        for a in sorted((a for a in bpy.data.actions if a not in before_a), key=lambda a: "|" in a.name):
            self.clips.setdefault(clip_name(a.name), a)
        ad = self.arm.animation_data or self.arm.animation_data_create()
        ad.action = None
        for t in list(ad.nla_tracks):
            ad.nla_tracks.remove(t)
        self.arm.data.pose_position = "REST"
        upd()
        b = self.arm.data.bones
        f = self.arm.matrix_world @ b["Head"].head_local - self.arm.matrix_world @ b["Body"].head_local
        root.matrix_world = Matrix.Rotation(math.pi / 2 - math.atan2(f.y, f.x), 4, "Z") @ root.matrix_world
        pts = world_points(self.mesh)
        k = length / (max(p.y for p in pts) - min(p.y for p in pts))
        root.matrix_world = Matrix.Scale(k, 4) @ root.matrix_world
        pts = world_points(self.mesh)
        mid = Vector(((max(p.x for p in pts) + min(p.x for p in pts)) / 2, (max(p.y for p in pts) + min(p.y for p in pts)) / 2,
                      min(p.z for p in pts)))
        root.matrix_world = Matrix.Translation(-mid) @ root.matrix_world
        self.rig = empty(glb.split("/")[-1][:-4] + "_rig")
        root.parent = self.rig
        self.arm.data.pose_position = "POSE"

    def bone_world(self, name, tail=False):
        b = self.arm.data.bones[name]
        return self.arm.matrix_world @ (b.tail_local if tail else b.head_local)

    def animate(self, segs, end=LENGTH + 20):
        """Plays clips back to back: segs = [(start frame, clip name, speed multiplier)], cross-fading BLEND frames."""
        # One track per clip, each above the last: a clip fades in over the one below, which runs on BLEND frames.
        ad = self.arm.animation_data
        segs = [sg for i, sg in enumerate(segs) if i + 1 == len(segs) or segs[i + 1][0] - sg[0] >= 1]
        for i, (s, clip, spd) in enumerate(segs):
            e = segs[i + 1][0] + BLEND if i + 1 < len(segs) else end
            act = self.clips[clip]
            length = max(act.frame_range[1] - act.frame_range[0], 1)
            st = ad.nla_tracks.new().strips.new(f"{clip}{i}", int(round(s)), act)
            st.scale = 1 / spd
            st.repeat = max((e - round(s)) / (length * st.scale), 0.05)
            if i:
                st.extrapolation = "NOTHING"
                st.blend_in = min(BLEND, (st.frame_end - st.frame_start) / 2)


def yaw_of(d):
    """Rig yaw that makes an animal (facing rig +Y) face world direction d."""
    return math.atan2(-d[0], d[1])


class Path:
    """Moves an animal's rig through the scene and picks the matching clip for each stretch, so feet don't slide."""

    def __init__(self, animal, speeds, xy, yaw, idle="Idle", frame=1):
        self.a, self.v, self.idle = animal, speeds, idle
        self.f, self.xy, self.yaw = frame, Vector(xy), yaw
        self.keys = [(frame, *self.xy, yaw)]
        self.segs = []

    def _clip(self, clip, spd=1.0):
        if not self.segs or self.segs[-1][1:] != (clip, spd):
            self.segs.append((self.f, clip, spd))

    def _key(self):
        self.keys.append((self.f, *self.xy, self.yaw))

    def _near(self, yaw):
        while yaw - self.yaw > math.pi:
            yaw -= 2 * math.pi
        while yaw - self.yaw < -math.pi:
            yaw += 2 * math.pi
        return yaw

    def hold(self, until, clip=None, spd=1.0):
        assert until >= self.f, f"{self.a.rig.name}: hold until {until} but already at {self.f}"
        self._clip(clip or self.idle, spd)
        self.f = until
        self._key()
        return self

    def move(self, clip, to, arrive=None, spd=1.0):
        """Straight to [to] at the clip's own speed (x spd); with [arrive], waits first so it gets there on that frame."""
        d = Vector(to) - self.xy
        dur = d.length / (self.v[clip] * spd) * 24
        if arrive and arrive - dur > self.f:
            self.hold(arrive - dur)
        self._clip(clip, spd)
        turn = min(8, dur / 2)
        self.f += turn
        self.yaw = self._near(yaw_of(d))
        self.xy = self.xy + d * (turn / dur)
        self._key()
        self.f += dur - turn
        self.xy = Vector(to)
        self._key()
        return self

    def turn(self, clip, yaw, frames):
        self._clip(clip)
        self.f += frames
        self.yaw = self._near(yaw)
        self._key()
        return self

    def lunge(self, clip, dist, frames):
        """Plays [clip] once, sliding [dist] metres along the facing (negative = pushed back)."""
        self._clip(clip)
        self.f += frames
        self.xy = self.xy + Vector((-math.sin(self.yaw), math.cos(self.yaw))) * dist
        self._key()
        return self

    def teleport(self, frame, xy, yaw):
        """Jumps between shots, with sub-frame keys so motion blur doesn't smear the cut."""
        self.f = frame - 0.7
        self._key()
        self.f, self.xy, self.yaw = frame - 0.3, Vector(xy), yaw
        self._key()
        self.f = frame
        return self

    def at(self, fr):
        k = self.keys
        if fr <= k[0][0]:
            return Vector((k[0][1], k[0][2], 0))
        for a, b in zip(k, k[1:]):
            if a[0] <= fr <= b[0]:
                t = (fr - a[0]) / max(b[0] - a[0], 1e-6)
                return Vector((a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t, 0))
        return Vector((k[-1][1], k[-1][2], 0))

    def bake(self):
        rig = self.a.rig
        for f, x, y, yaw in self.keys:
            rig.location = (x, y, 0)
            rig.rotation_euler = (0, 0, yaw)
            rig.keyframe_insert("location", frame=f)
            rig.keyframe_insert("rotation_euler", index=2, frame=f)
        linear_keys(rig)
        self.a.animate(self.segs)


def load_sheep():
    with bpy.data.libraries.load(FARM + "Sheep.blend", link=False) as (src, dst):
        dst.objects = list(src.objects)
        dst.actions = list(src.actions)
    acts = {}
    for act in dst.actions:
        acts.setdefault(act.name.split(".")[0], act)
    arm = None
    for o in dst.objects:
        scn.collection.objects.link(o)
        if o.type == "ARMATURE":
            arm = o
    if arm.animation_data:
        arm.animation_data.action = None
    return arm, acts


def recolor_dog(mesh_obj):
    """Grey husky -> tan-and-black shepherd-type dog, so it reads as 'a dog', not another wolf."""
    dark, tan, cream = Vector((0.05, 0.035, 0.025)), Vector((0.55, 0.3, 0.1)), Vector((0.85, 0.7, 0.48))
    for m in mesh_obj.data.materials:
        if not (m and m.use_nodes):
            continue
        b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if not b or b.inputs["Base Color"].is_linked:
            continue
        c = b.inputs["Base Color"].default_value
        lum = 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2]
        if lum < 0.03:
            continue  # eyes and nose stay black
        t = min(lum / 0.6, 1.0)
        col = dark.lerp(tan, t / 0.6) if t < 0.6 else tan.lerp(cream, (t - 0.6) / 0.4)
        b.inputs["Base Color"].default_value = (*col, 1)


def keep_groups(mesh_obj, names, min_w=0.5):
    """Deletes every vertex not weighted at least [min_w] to the bones named in [names]."""
    idx = {g.index for g in mesh_obj.vertex_groups if any(g.name.startswith(n) for n in names)}
    keep = {v.index for v in mesh_obj.data.vertices if sum(g.weight for g in v.groups if g.group in idx) >= min_w}
    bm = bmesh.new()
    bm.from_mesh(mesh_obj.data)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.index not in keep], context="VERTS")
    bm.to_mesh(mesh_obj.data)
    bm.free()


def to_bone(obj, arm, bone):
    """Re-parents [obj] to [bone] of [arm] without moving it."""
    upd()
    mw = obj.matrix_world.copy()
    obj.parent, obj.parent_type, obj.parent_bone = arm, "BONE", bone
    upd()
    obj.matrix_world = mw


def spiked_collar(animal, steel, red):
    """A red band with steel spikes around the animal's mid-neck, riding the neck bone (call in rest pose)."""
    gi = {g.index for g in animal.mesh.vertex_groups if g.name in ("Neck1", "Neck2")}
    vs = [v.index for v in animal.mesh.data.vertices if sum(g.weight for g in v.groups if g.group in gi) > 0.5]
    pts = world_points(animal.mesh)
    ring = [pts[i] for i in vs]
    a, b = animal.bone_world("Neck2"), animal.bone_world("Neck2", tail=True)
    axis = (b - a).normalized()
    c = sum(ring, Vector()) / len(ring)
    radius = sum(((p - c) - axis * (p - c).dot(axis)).length for p in ring) / len(ring)
    holder = empty("collar")
    holder.matrix_world = Matrix.Translation(c) @ axis.to_track_quat("Z", "Y").to_matrix().to_4x4()
    parts = [prim("torus", red, major_radius=radius * 1.02, minor_radius=radius * 0.2, smooth=True)]
    for i in range(10):
        ang = 2 * math.pi * i / 10
        d = Vector((math.cos(ang), math.sin(ang), 0))
        s = prim("cone", steel, loc=d * radius * 1.25, radius1=radius * 0.17, depth=radius * 0.7, vertices=12, smooth=True)
        s.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
        parts.append(s)
    for o in parts:
        o.matrix_world = holder.matrix_world @ o.matrix_world
        o.parent = holder
        o.matrix_parent_inverse = holder.matrix_world.inverted()
    to_bone(holder, animal.arm, "Neck2")
    return holder


# ---------------------------------------------------------------------------------------------------------------
# Sky, sun, ground, grass, trees
# ---------------------------------------------------------------------------------------------------------------
world = bpy.data.worlds.new("sky")
scn.world = world
world.use_nodes = True
sky = world.node_tree.nodes.new("ShaderNodeTexSky")
sky.sky_type = "NISHITA"
sky.sun_disc = False
sky.sun_elevation, sky.sun_rotation = math.radians(40), math.radians(205)
sky.air_density, sky.dust_density = 1.0, 1.5
world.node_tree.links.new(sky.outputs["Color"], world.node_tree.nodes["Background"].inputs["Color"])
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.15

sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy, sun.data.angle = 3.8, math.radians(3)
sun.data.color = (1.0, 0.93, 0.82)
sun.rotation_euler = (math.radians(58), 0, math.radians(205 - 90))
scn.collection.objects.link(sun)

ground_m = bpy.data.materials.new("ground")
ground_m.use_nodes = True
g = ground_m.node_tree
noise, gramp = g.nodes.new("ShaderNodeTexNoise"), g.nodes.new("ShaderNodeValToRGB")
noise.inputs["Scale"].default_value = 0.35
gramp.color_ramp.elements[0].color = (0.06, 0.2, 0.025, 1)
gramp.color_ramp.elements[1].color = (0.2, 0.36, 0.06, 1)
g.links.new(noise.outputs["Fac"], gramp.inputs["Fac"])
g.links.new(gramp.outputs["Color"], g.nodes["Principled BSDF"].inputs["Base Color"])
g.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
prim("plane", ground_m, size=400)


def grass_patch(n, cx, cy, rx, ry, hmin, hmax, wmin, wmax):
    verts, faces = [], []
    for _ in range(n):
        x, y = cx + random.uniform(-rx, rx), cy + random.uniform(-ry, ry)
        h, w, a = random.uniform(hmin, hmax), random.uniform(wmin, wmax), random.uniform(0, math.pi)
        lean, la = random.uniform(0, h * 0.4), random.uniform(0, 2 * math.pi)
        b = len(verts)
        verts += [(x - math.cos(a) * w, y - math.sin(a) * w, 0), (x + math.cos(a) * w, y + math.sin(a) * w, 0),
                  (x + math.cos(la) * lean, y + math.sin(la) * lean, h)]
        faces.append((b, b + 1, b + 2))
    me = bpy.data.meshes.new("grass")
    me.from_pydata(verts, [], faces)
    o = bpy.data.objects.new("grass", me)
    scn.collection.objects.link(o)
    o.data.materials.append(grass_m)


grass_m = bpy.data.materials.new("grass")
grass_m.use_nodes = True
gg = grass_m.node_tree
geo, gr = gg.nodes.new("ShaderNodeNewGeometry"), gg.nodes.new("ShaderNodeValToRGB")
gr.color_ramp.elements[0].color = (0.05, 0.24, 0.02, 1)
gr.color_ramp.elements[1].color = (0.3, 0.55, 0.07, 1)
gg.links.new(geo.outputs["Random Per Island"], gr.inputs["Fac"])
gg.links.new(gr.outputs["Color"], gg.nodes["Principled BSDF"].inputs["Base Color"])
grass_patch(380000, 0, -5, 14, 18, 0.03, 0.09, 0.004, 0.009)  # fine blades where the action and close shots are
grass_patch(140000, 0, -4, 32, 32, 0.04, 0.1, 0.005, 0.011)   # sparser further out

trunk_m = mat("trunk", (0.18, 0.1, 0.05), 0.85)
leaf_ms = [mat(f"leaves{i}", c, 0.75) for i, c in enumerate(((0.05, 0.25, 0.03), (0.09, 0.32, 0.04), (0.04, 0.2, 0.05)))]
pine_m = mat("pine", (0.03, 0.16, 0.06), 0.8)


def tree(x, y, s):
    if random.random() < 0.45:  # pine
        prim("cylinder", trunk_m, loc=(x, y, 0.6 * s), scale=(0.15 * s, 0.15 * s, 0.6 * s), vertices=8)
        for k in range(3):
            prim("cone", pine_m, loc=(x, y, (1.4 + k * 1.0) * s), radius1=(1.5 - k * 0.38) * s, depth=1.8 * s, vertices=9)
    else:
        prim("cylinder", trunk_m, loc=(x, y, 1.1 * s), scale=(0.17 * s, 0.17 * s, 1.1 * s), vertices=9)
        lm = random.choice(leaf_ms)
        for _ in range(random.randint(3, 5)):
            r = random.uniform(0.9, 1.3) * s
            prim("ico_sphere", lm, loc=(x + random.uniform(-0.8, 0.8) * s, y + random.uniform(-0.6, 0.6) * s,
                 (2.4 + random.uniform(0, 1.3)) * s), scale=(r, r, r * 0.85), subdivisions=2, smooth=True)


for _ in range(55):  # treeline the wolves come out of
    x = random.uniform(-32, 32)
    if -5 < x < 2.5:
        continue  # leave a gap for the wolves
    tree(x, random.uniform(-20, -34), random.uniform(0.9, 1.5))
for _ in range(9):  # further back, so the gap the wolves use isn't empty sky
    tree(random.uniform(-7, 4.5), random.uniform(-38, -46), random.uniform(1.1, 1.6))
for _ in range(45):  # around the sides and behind the sheep
    a = random.uniform(-0.6, math.pi + 0.6)
    r = random.uniform(22, 42)
    tree(math.cos(a) * r, 6 + math.sin(a) * r * 0.8, random.uniform(0.9, 1.6))
bush_m = mat("bush", (0.06, 0.24, 0.04), 0.8)
for _ in range(30):
    x, y = random.uniform(-20, 20), random.uniform(-26, 16)
    if abs(x) < 9 and y < 10:
        continue  # keep the wolves' gap and every shot's sightline clear
    s = random.uniform(0.4, 0.9)
    prim("ico_sphere", bush_m, loc=(x, y, s * 0.4), scale=(s, s, s * 0.7), subdivisions=2, smooth=True)
hay_m = mat("hay", (0.62, 0.45, 0.12), 0.9)
for loc, yaw in (((8.6, -3.0), 0.5), ((9.4, -1.8), 1.2), ((7.6, -4.2), 2.0)):  # the third wolf hides behind these
    prim("cylinder", hay_m, loc=(*loc, 0.55), rot=(math.radians(90), 0, yaw), scale=(0.55, 0.55, 0.5), vertices=24, smooth=True)
cloud_m = bpy.data.materials.new("cloud")
cloud_m.use_nodes = True
cb = cloud_m.node_tree.nodes["Principled BSDF"]
cb.inputs["Base Color"].default_value = (1, 1, 1, 1)
cb.inputs["Emission Color"].default_value = (1, 1, 1, 1)
cb.inputs["Emission Strength"].default_value = 0.35
for _ in range(14):  # far-off puffy clouds
    a, r = random.uniform(-math.pi, math.pi), random.uniform(160, 260)
    cx, cy, cz = math.cos(a) * r, math.sin(a) * r, random.uniform(45, 80)
    for _ in range(random.randint(4, 7)):
        s = random.uniform(10, 18)
        c = prim("ico_sphere", cloud_m, loc=(cx + random.uniform(-18, 18), cy + random.uniform(-8, 8), cz + random.uniform(-3, 4)),
                 scale=(s, s, s * 0.55), subdivisions=2, smooth=True)
        c.visible_shadow = False  # their shadows landed as dark blobs in the field

# ---------------------------------------------------------------------------------------------------------------
# The dog: a main body, two more neck+head copies growing from its shoulders, spiked collars on every neck
# ---------------------------------------------------------------------------------------------------------------
dog = Animal(UAA + "Husky.glb", DOG_LEN)
recolor_dog(dog.mesh)
dog_v = {c: k * DOG_LEN for c, k in SPEED.items()}
dog.rig.rotation_euler.z = math.pi  # faces -Y, towards the wolves' treeline
upd()
HEAD_OFF = dog.bone_world("Head") - dog.rig.location  # at scale 1; the camera aims scale these
NECK_OFF = dog.bone_world("Neck2") - dog.rig.location
DOG_FRONT = min(p.y for p in world_points(dog.mesh))  # nose tip, metres in front (negative y) at scale 1
print("dog head", tuple(round(v, 2) for v in HEAD_OFF), "neck", tuple(round(v, 2) for v in NECK_OFF), "front", round(DOG_FRONT, 2))

extras = []
neck_base_local = dog.rig.matrix_world.inverted() @ dog.bone_world("Neck1")
for sgn in (-1, 1):
    e = Animal(UAA + "Husky.glb", DOG_LEN)
    recolor_dog(e.mesh)
    keep_groups(e.mesh, ("Neck", "Head", "Ear"), 0.45)
    pivot = empty(f"neck_pivot{sgn}", dog.rig, neck_base_local + Vector((sgn * 0.11, 0.03, -0.02)))
    pivot.rotation_euler = (0, sgn * 0.32, -sgn * 0.75)  # leans out and turns away from the middle head
    e.rig.parent = pivot
    e.rig.location = -neck_base_local
    extras.append((e, pivot))

steel, red = mat("steel", (0.82, 0.82, 0.85), 0.22, 1.0), mat("collar", (0.55, 0.03, 0.03), 0.4)
for a in [dog] + [e for e, _ in extras]:
    a.arm.data.pose_position = "REST"
upd()
collars = [spiked_collar(a, steel, red) for a in [dog] + [e for e, _ in extras]]
for a in [dog] + [e for e, _ in extras]:
    a.arm.data.pose_position = "POSE"
for c in collars:
    pop(c, COLLAR, grow=1.3)
for _, pivot in extras:
    pop(pivot, HEADS, grow=1.2)

# Growth to horse size, with a little overshoot.
GROW = ((1, 1.0), (BIG, 1.0), (BIG + 9, BIG_K * 1.1), (BIG + 15, BIG_K * 0.96), (BIG + 21, BIG_K))
for fr, k in GROW:
    dog.rig.scale = (k, k, k)
    dog.rig.keyframe_insert("scale", frame=fr)


def dog_scale(fr):
    for a, b in zip(GROW, GROW[1:]):
        if a[0] <= fr <= b[0]:
            return a[1] + (b[1] - a[1]) * smooth((fr - a[0]) / (b[0] - a[0]))
    return GROW[-1][1]


# The dog's moves: stands guard, strikes twice when the wolves hit, then chases a few steps.
CHASE = ATTACK + 50
dog_path = Path(dog, {"Walk": dog_v["Walk"] * BIG_K, "Gallop": dog_v["Gallop"] * BIG_K}, (0, 0), math.pi)
dog_path.hold(ATTACK - 8).hold(ATTACK + 48, "Attack").move("Walk", (0, -2.6)).hold(LENGTH + 20, "Idle_2")
dog_path.bake()
for i, (e, _) in enumerate(extras):  # the extra heads do the same, but idle and look around on their own
    segs = [(-30 * (i + 1), "Idle_2", 1.0)] + [s for s in dog_path.segs if s[0] >= ATTACK - 8]
    segs = [(s, "Idle_2" if c == "Idle" else c, v) for s, c, v in segs]
    e.animate(segs)

# ---------------------------------------------------------------------------------------------------------------
# Wolves: two walk out of the trees, one sneaks round the side; all three charge, get hit, and run off
# ---------------------------------------------------------------------------------------------------------------
wolves = [Animal(UAA + "Wolf.glb", WOLF_LEN * k) for k in (1.0, 0.92, 0.96)]
wv = {c: k * WOLF_LEN for c, k in SPEED.items()}
v1, v2, v3 = ({c: s * k for c, s in wv.items()} for k in (1.0, 0.92, 0.96))
CHARGE = SHOT_STARTS["charge"]
RUN = 0.55  # charge gallop plays a bit slower, so they're running the whole shot without starting inside the woods


def run_in(contact, toward, v):
    """Where to start galloping so a wolf from direction [toward] is at full speed all through the charge shot."""
    d = (Vector(toward) - Vector(contact)).normalized()
    start = Vector(contact) + d * min(v["Gallop"] * RUN * (ATTACK - CHARGE) / 24, 18.5)
    return start, yaw_of(Vector(contact) - start)


FRONT_BIG = DOG_FRONT * BIG_K
C1, C2, C3 = (0.1, FRONT_BIG - 0.45 * WOLF_LEN), (-1.4, FRONT_BIG - 0.35 * WOLF_LEN), (1.5, FRONT_BIG * 0.7 - 0.3 * WOLF_LEN)
paths = [
    Path(wolves[0], v1, (0.3, -21.5), 0)
    .hold(92).move("Walk", (0.1, -14.0), spd=0.8).hold(SHOT_STARTS["charge"] - 1, "Idle_2_HeadLow")
    .teleport(CHARGE, *run_in(C1, (0.6, -15), v1)).move("Gallop", C1, arrive=ATTACK, spd=RUN)
    .lunge("Attack", 0.35, 28).lunge("Idle_HitReact_Left", -0.6, 16).turn("Walk", math.pi * 0.95, 10)
    .move("Gallop", (1.5, -32)).hold(LENGTH + 20, "Idle"),
    Path(wolves[1], v2, (-2.6, -22.5), 0.1)
    .hold(104).move("Walk", (-2.4, -15.0), spd=0.8).hold(SHOT_STARTS["charge"] - 1, "Idle_2_HeadLow")
    .teleport(CHARGE + 3, *run_in(C2, (-6, -14), v2)).move("Gallop", C2, arrive=ATTACK + 3, spd=RUN)
    .lunge("Attack", 0.3, 28).lunge("Idle_HitReact_Right", -0.6, 16).turn("Walk", -math.pi * 0.85, 10)
    .move("Gallop", (-9, -33)).hold(LENGTH + 20, "Idle"),
    Path(wolves[2], v3, (0, -80), 0)
    .teleport(SHOT_STARTS["blind"], (8.3, -2.6), yaw_of((-1, 1)))
    .move("Walk", (4.6, 1.6), spd=1.3).hold(SHOT_STARTS["charge"] - 1, "Idle_2_HeadLow")
    .move("Gallop", C3, arrive=ATTACK + 6)
    .lunge("Attack", 0.3, 28).lunge("Idle_HitReact_Left", -0.6, 16).turn("Walk", -math.pi * 0.7, 10)
    .move("Gallop", (14, -30)).hold(LENGTH + 20, "Idle"),
]
for p in paths:
    p.bake()

# ---------------------------------------------------------------------------------------------------------------
# Sheep grazing behind the dog: heads down eating, chewing, now and then looking up; all look up when the wolves hit
# ---------------------------------------------------------------------------------------------------------------
spots = [(-3.6, 3.2), (-1.4, 4.4), (1.2, 3.6), (3.4, 4.6), (-2.6, 6.4), (0.2, 6.9), (2.6, 7.2), (-4.6, 8.4), (4.8, 8.0),
         (-0.9, 9.6), (1.9, 10.4)]
for i, (x, y) in enumerate(spots):
    arm, acts = load_sheep()
    root = empty(f"sheep{i}_rig", loc=(x, y, 0))
    b = arm.data.bones
    f = b["Head"].head_local - b["Hips"].head_local
    arm.rotation_euler.z = random.uniform(0, 2 * math.pi) - math.atan2(f.y, f.x)
    arm.parent = root
    root.scale = (SHEEP_UNIT,) * 3
    ad = arm.animation_data or arm.animation_data_create()
    strip = ad.nla_tracks.new().strips.new("idle", -random.randint(0, 120), acts["Idle"])
    strip.repeat = 8
    neck, head = arm.pose.bones["Neck"], arm.pose.bones["Head"]
    for pb in (neck, head):
        pb.rotation_mode = "XYZ"

    def pose(fr, down, chew=0.0):
        neck.rotation_euler = (-math.radians(45) * down, 0, 0)
        head.rotation_euler = (-math.radians(28) * down + math.radians(chew), 0, 0)
        neck.keyframe_insert("rotation_euler", frame=fr)
        head.keyframe_insert("rotation_euler", frame=fr)

    fr = 1 - random.randint(0, 80)
    alarm = (ATTACK - 14 + random.randint(0, 6), ATTACK + 100 + random.randint(0, 40))
    while fr < LENGTH + 20:
        if alarm[0] <= fr < alarm[1]:
            pose(fr, 0)
            fr = alarm[1]
            continue
        down_for = random.randint(70, 140)
        pose(fr, 0.0)
        pose(fr + 10, 1.0)
        t = fr + 10
        while t < fr + down_for and not (alarm[0] <= t < alarm[1]):
            t += random.randint(7, 11)
            pose(t, 1.0, random.uniform(-6, 6))
        if alarm[0] <= t < alarm[1]:
            pose(alarm[0] - 1, 1.0)
            pose(alarm[0] + 5, 0.0)
            fr = alarm[1]
            continue
        pose(t + 9, 0.0)
        fr = t + 9 + random.randint(20, 45)

# ---------------------------------------------------------------------------------------------------------------
# Camera: ten shots with hard cuts. Each returns (position, look-at point, lens mm) for a frame.
# ---------------------------------------------------------------------------------------------------------------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
scn.collection.objects.link(cam)
cam.data.dof.use_dof, cam.data.dof.aperture_fstop = True, 3.2
cam.data.clip_end = 600
scn.camera = cam
w1, w2, w3 = paths


def head_pos(fr):
    return dog_path.at(fr) + HEAD_OFF * dog_scale(fr)


def lerp3(a, b, t):
    return Vector(a).lerp(Vector(b), smooth(t))


def shot(fr):
    order = sorted(SHOT_STARTS.items(), key=lambda kv: kv[1])
    name, s0 = max((kv for kv in order if kv[1] <= fr), key=lambda kv: kv[1])
    nxt = [kv[1] for kv in order if kv[1] > s0]
    s1 = nxt[0] if nxt else LENGTH + 1
    t = (fr - s0) / max(s1 - s0, 1)
    # Portrait frame: only ~20 degrees either side of centre, so subjects are lined up front-to-back, not side by side.
    if name == "open":  # high, drifting down: the dog on guard, sheep eating behind it
        return lerp3((-4.3, -5.6, 2.7), (-3.0, -4.0, 1.7), t), Vector((0.4, 1.6, 0.35)), 24
    if name == "emerge":  # low in the grass behind the dog's line, long lens on the treeline: wolves step out
        tgt = (w1.at(fr) + w2.at(fr)) / 2 + Vector((0, 0, 0.55))
        return lerp3((0.3, -4.6, 0.45), (0.2, -5.4, 0.5), t), tgt, 70
    if name == "blind":  # high behind the dog's shoulder: it stares ahead while a wolf creeps up on its blind side
        return lerp3((-2.7, -1.1, 3.7), (-2.2, -0.8, 3.2), t), Vector((3.6, 0.5, 0.3)), 24
    if name == "heads":  # in front, eye level: two more heads burst out of its shoulders
        return lerp3((0.9, -4.3, 0.7), (0.7, -3.5, 0.75), t), head_pos(fr) + Vector((0, 0, -0.1)), 40
    if name == "grow":  # worm's-eye: it grows over the camera
        return lerp3((1.0, -3.0, 0.15), (1.6, -5.6, 0.2), t), head_pos(fr) + Vector((0, 0, -0.15 * dog_scale(fr))), 20
    if name == "collar":  # close and low on the necks as the spiked collars snap on
        n = dog_path.at(fr) + NECK_OFF * dog_scale(fr)
        return n + lerp3((-1.7, -4.4, -0.3), (-1.2, -3.4, -0.2), t), n, 40
    if name == "charge":  # tracking just behind the lead wolf at a full gallop, the giant dog ahead
        p = w1.at(fr)
        return p + Vector((0.9, -2.8, 0.7)), p + Vector((0, 3.0, 0.5)), 28
    if name == "clash":  # low from the side: the hit
        shake = Vector()
        if ATTACK <= fr < ATTACK + 14:
            k = (1 - (fr - ATTACK) / 14) * 0.08
            shake = Vector((random.uniform(-k, k), random.uniform(-k, k), random.uniform(-k, k)))
        return lerp3((5.4, -5.8, 1.0), (4.7, -5.0, 1.1), t) + shake, Vector((0, FRONT_BIG - 0.6, 1.0)) + shake * 0.5, 22
    if name == "flee":  # behind the dog: it fills the frame, the wolves run for the trees
        return lerp3((1.2, 3.2, 1.0), (1.0, 2.6, 1.2), t), dog_path.at(fr) + Vector((0, -10, 0.6)), 32
    # hero: slow low arc round the front of the three-headed dog, sheep back to eating behind it
    yaw = math.radians(-25 + 45 * smooth(t))
    c = dog_path.at(fr)
    return c + Vector((math.sin(yaw) * 6.2, -math.cos(yaw) * 6.2, 0.7)), c + Vector((0, 0, HEAD_OFF.z * BIG_K * 0.8)), 28


def key_cam(fr, at=None):
    pos, tgt, lens = shot(fr)
    aim = tgt - pos
    cam.location = pos
    cam.rotation_euler = aim.to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    cam.data.dof.focus_distance = aim.length
    f = fr if at is None else at
    cam.keyframe_insert("location", frame=f)
    cam.keyframe_insert("rotation_euler", frame=f)
    cam.data.keyframe_insert("lens", frame=f)
    cam.data.dof.keyframe_insert("focus_distance", frame=f)


random.seed(99)
cuts = set(SHOT_STARTS.values())
for fr in range(1, LENGTH + 2):
    if fr in cuts and fr > 1:  # sub-frame keys either side of the cut so motion blur doesn't smear it
        key_cam(fr - 1, at=fr - 0.7)
        key_cam(fr, at=fr - 0.3)
    key_cam(fr)
for o in (cam, cam.data):
    linear_keys(o)

# ---------------------------------------------------------------------------------------------------------------
# Look: "clay diorama". The world is a round clay island on a table: matte clay with a fine bumpy surface, softly
# rounded models, tufts instead of grass blades, soft warm light and a shallow, miniature-like depth of field.
# ---------------------------------------------------------------------------------------------------------------
STYLE = opt.get("style", "clay")
ISLAND = 50.0  # metres; anything further out is dropped


def clay_material(m):
    if not (m and m.use_nodes):
        return
    nt = m.node_tree
    b = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not b:
        return
    c = b.inputs["Base Color"].default_value
    if not b.inputs["Base Color"].is_linked and 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2] > 0.03:
        b.inputs["Base Color"].default_value = (c[0] * 0.92 + 0.04, c[1] * 0.92 + 0.04, c[2] * 0.92 + 0.04, 1)  # a touch pastel
    metal = b.inputs["Metallic"].default_value > 0.5
    b.inputs["Roughness"].default_value = 0.35 if metal else 0.62
    b.inputs["Specular IOR Level"].default_value = 0.3
    b.inputs["Subsurface Weight"].default_value = 0 if metal else 0.12
    b.inputs["Subsurface Scale"].default_value = 0.03
    b.inputs["Emission Strength"].default_value = 0
    if not b.inputs["Normal"].is_linked:  # fine fingerprint-like unevenness
        tc, nz, bump = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeTexNoise"), nt.nodes.new("ShaderNodeBump")
        nz.inputs["Scale"].default_value, nz.inputs["Detail"].default_value = 18, 6
        bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = 0.18, 0.02
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        nt.links.new(nz.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])


def tufts(n, radius):
    """Little clay grass tufts (three bent cones each) scattered over the island, as one mesh."""
    verts, faces = [], []
    for _ in range(n):
        a, r = random.uniform(0, 2 * math.pi), radius * math.sqrt(random.random())
        cx, cy = math.cos(a) * r, math.sin(a) * r
        for _ in range(3):
            h, w = random.uniform(0.05, 0.11), random.uniform(0.02, 0.035)
            ox, oy = cx + random.uniform(-0.05, 0.05), cy + random.uniform(-0.05, 0.05)
            lean = (random.uniform(-0.05, 0.05), random.uniform(-0.05, 0.05))
            base = len(verts)
            for k in range(6):
                t = 2 * math.pi * k / 6
                verts.append((ox + math.cos(t) * w, oy + math.sin(t) * w, 0))
            verts.append((ox + lean[0], oy + lean[1], h))
            for k in range(6):
                faces.append((base + k, base + (k + 1) % 6, base + 6))
    me = bpy.data.meshes.new("tufts")
    me.from_pydata(verts, [], faces)
    for poly in me.polygons:
        poly.use_smooth = True
    o = bpy.data.objects.new("tufts", me)
    scn.collection.objects.link(o)
    o.data.materials.append(mat("tuft", (0.24, 0.5, 0.16), 0.6))


if STYLE == "clay":
    for o in [o for o in scn.objects if o.name.startswith(("grass", "Plane"))]:
        bpy.data.objects.remove(o)
    for o in [o for o in scn.objects if o.type == "MESH" and o.parent is None and o.name.startswith(("Cylinder", "Cone", "Icosphere"))
              and Vector((o.location.x, o.location.y)).length > ISLAND - 2 and o.location.z < 30]:
        bpy.data.objects.remove(o)  # trees and bushes that would hang off the island
    # the island: a thick clay disc, green on top, soil-brown sides, on a pale table
    top = prim("cylinder", mat("island", (0.3, 0.55, 0.22), 0.7), loc=(0, 0, -1.5), scale=(ISLAND, ISLAND, 1.5), vertices=96)
    side = top.copy()
    side.data = top.data.copy()
    scn.collection.objects.link(side)
    side.data.materials[0] = mat("soil", (0.36, 0.22, 0.12), 0.8)
    side.scale = (ISLAND + 0.05, ISLAND + 0.05, 1.49)
    top.location.z, top.scale.z = -0.05, 0.05
    prim("plane", mat("table", (0.82, 0.74, 0.64), 0.5), loc=(0, 0, -3), size=600)
    tufts(26000, ISLAND - 3)
    for o in scn.objects:  # clouds come in close and hang over the island like props
        if o.type == "MESH" and o.data.materials and o.data.materials[0] and o.data.materials[0].name.startswith("cloud"):
            o.location = (o.location.x * 0.3, o.location.y * 0.3, 14 + (o.location.z - 45) * 0.3)  # keeps each cluster together
            o.scale = o.scale * 0.3
    for m in bpy.data.materials:
        clay_material(m)
    for o in scn.objects:  # soften every animal, tree and prop into rounded clay shapes
        if o.type == "MESH" and o.name not in ("tufts",) and not o.name.startswith("Plane") and len(o.data.vertices) < 20000:
            bm = bmesh.new()  # the models ship with every face cut loose; join them so rounding keeps one skin
            bm.from_mesh(o.data)
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
            bm.to_mesh(o.data)
            bm.free()
            sub = o.modifiers.new("clay", "SUBSURF")
            sub.levels = sub.render_levels = 2
            for poly in o.data.polygons:
                poly.use_smooth = True
    for o in (top, side):
        o.modifiers.clear()
    # soft warm studio light and a pale backdrop instead of a sky
    w = scn.world.node_tree
    for n in list(w.nodes):
        if n.type not in ("BACKGROUND", "OUTPUT_WORLD"):
            w.nodes.remove(n)
    tc, sep, ramp = w.nodes.new("ShaderNodeTexCoord"), w.nodes.new("ShaderNodeSeparateXYZ"), w.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.98, 0.86, 0.74, 1)
    ramp.color_ramp.elements[0].position = 0.02
    ramp.color_ramp.elements[1].position = 0.3
    ramp.color_ramp.elements[1].color = (0.32, 0.58, 0.95, 1)
    w.links.new(tc.outputs["Generated"], sep.inputs[0])
    w.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    w.links.new(ramp.outputs["Color"], w.nodes["Background"].inputs["Color"])
    w.nodes["Background"].inputs["Strength"].default_value = 0.9
    sun.data.energy, sun.data.angle, sun.data.color = 2.6, math.radians(14), (1.0, 0.9, 0.78)
    cam.data.dof.aperture_fstop = 1.1  # shallow focus: reads as a miniature
    scn.view_settings.view_transform = "AgX"
    scn.view_settings.look = "AgX - Punchy"
    scn.view_settings.exposure = 0.3

if opt.get("probe"):  # debugging: where things really are vs. where the paths say, then stop
    print("PROBE speeds dog", dog_v, "wolf", wv)
    print("PROBE dog head", HEAD_OFF, "front", DOG_FRONT)
    print("PROBE path ends", [round(p.f) for p in paths], "dog", round(dog_path.f))
    for fr in (1, 100, 151, 180, 220, 421, 450, 480, 505, 540, 600):
        scn.frame_set(fr)
        for i, (wf, p) in enumerate(zip(wolves, paths)):
            pts = world_points(wf.mesh)
            c = sum(pts, Vector()) / len(pts)
            ln = max(q.y for q in pts) - min(q.y for q in pts), max(q.x for q in pts) - min(q.x for q in pts)
            print(f"PROBE f{fr} wolf{i} path={tuple(round(v, 2) for v in p.at(fr))} rig={tuple(round(v, 2) for v in wf.rig.matrix_world.translation)} "
                  f"arm={tuple(round(v, 2) for v in wf.arm.matrix_world.translation)} armscale={tuple(round(v, 2) for v in wf.arm.matrix_world.to_scale())} "
                  f"mesh_centre={tuple(round(v, 2) for v in c)} extent_y,x={tuple(round(v, 2) for v in ln)}")
    sys.exit(0)
bpy.ops.render.render(animation=True)
