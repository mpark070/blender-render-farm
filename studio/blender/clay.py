"""Shared pieces for the clay-diorama shorts: render setup, clay materials, primitives, keyframes, people, sky.

A scene script does:  sys.path.insert(0, os.path.dirname(__file__)); from clay import *; setup(DUR)
Everything is built from primitives: no downloaded models.
"""
import math
import random
import sys

import bpy
from mathutils import Euler, Vector

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
opt = {args[i].lstrip("-"): args[i + 1] for i in range(0, len(args) - 1, 2)}
OUT, START, END = opt.get("out", "renders"), int(opt.get("start", 1)), int(opt.get("end", 1))
SAMPLES, RES = int(opt.get("samples", 16)), int(opt.get("res", 1080))
FPS = 30
T0, LEN = {}, {}
scn = None


def setup(dur, seed=11):
    """dur: [(shot, seconds)]. Sets the timeline (T0/LEN) and a Cycles CPU render for a 9:16 frame."""
    global scn
    f = 1
    for k, s in dur:
        T0[k], LEN[k] = f, round(s * FPS)
        f += LEN[k]
    random.seed(seed)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scn = bpy.context.scene
    scn.render.engine = "CYCLES"
    scn.cycles.device = "CPU"
    scn.cycles.samples = SAMPLES
    scn.cycles.use_denoising = True
    scn.cycles.max_bounces, scn.cycles.diffuse_bounces, scn.cycles.glossy_bounces = 6, 3, 2
    scn.cycles.transparent_max_bounces = 8
    scn.render.use_persistent_data = True
    scn.render.use_motion_blur = SAMPLES > 4  # a cheap draft (<= 4 samples) skips blur and extra bounces: minutes, not hours
    if SAMPLES <= 4:
        scn.cycles.max_bounces, scn.cycles.diffuse_bounces, scn.cycles.glossy_bounces = 2, 1, 1
    scn.render.motion_blur_shutter = 0.5
    try:
        scn.render.motion_blur_position = "START"  # a cut never smears into the next shot's first frame
    except AttributeError:
        scn.cycles.motion_blur_position = "START"
    scn.render.fps = FPS
    scn.render.resolution_x, scn.render.resolution_y = RES, RES * 16 // 9
    scn.frame_start, scn.frame_end = START, END
    scn.render.image_settings.file_format = "PNG"
    scn.render.filepath = OUT.rstrip("/") + "/f_"
    scn.view_settings.view_transform = "AgX"
    scn.view_settings.look = "AgX - Punchy"
    return f - 1


def F(shot, s=0.0):
    """Frame at s seconds into a shot (negative s counts back from its end)."""
    return T0[shot] + round((s if s >= 0 else LEN[shot] / FPS + s) * FPS)


def LAST(shot):
    return T0[shot] + LEN[shot] - 1


# ---- Materials and primitives -----------------------------------------------------------------------------------
_mats = {}


def mat(name, color, rough=0.62, metal=0.0, emit=0.0, sss=0.1, bump=0.15, alpha=1.0):
    if name in _mats:
        return _mats[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Specular IOR Level"].default_value = 0.3
    b.inputs["Subsurface Weight"].default_value = sss
    b.inputs["Subsurface Scale"].default_value = 0.02
    if emit:
        b.inputs["Emission Color"].default_value = (*color, 1)
        b.inputs["Emission Strength"].default_value = emit
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
    if bump:  # a fine, fingerprint-like unevenness: the clay look
        tc, nz, bp = nt.nodes.new("ShaderNodeTexCoord"), nt.nodes.new("ShaderNodeTexNoise"), nt.nodes.new("ShaderNodeBump")
        nz.inputs["Scale"].default_value, nz.inputs["Detail"].default_value = 14, 6
        bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = bump, 0.01
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    _mats[name] = m
    return m


def bsdf(m):
    return m.node_tree.nodes["Principled BSDF"]


def empty(name, loc=(0, 0, 0), parent=None, rot=(0, 0, 0)):
    o = bpy.data.objects.new(name, None)
    scn.collection.objects.link(o)
    o.parent, o.location, o.rotation_euler = parent, loc, rot
    return o


def add(kind, m, loc=(0, 0, 0), scale=(1, 1, 1), rot=(0, 0, 0), parent=None, smooth=True, bevel=0.0, name=None, **kw):
    getattr(bpy.ops.mesh, f"primitive_{kind}_add")(location=(0, 0, 0), **kw)
    o = bpy.context.active_object
    if name:
        o.name = name
    o.parent = parent
    o.scale, o.rotation_euler, o.location = scale, rot, loc
    if m:
        o.data.materials.append(m)
    for p in o.data.polygons:
        p.use_smooth = smooth
    if bevel:
        md = o.modifiers.new("bevel", "BEVEL")
        md.width, md.segments, md.limit_method = bevel, 2, "ANGLE"
    return o


def box(m, center, size, parent=None, rot=(0, 0, 0), bevel=0.02, name=None):
    return add("cube", m, center, (size[0] / 2, size[1] / 2, size[2] / 2), rot, parent, smooth=False, bevel=bevel, name=name)


def span(m, x0, x1, y0, y1, z0, z1, **kw):
    return box(m, ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), (x1 - x0, y1 - y0, z1 - z0), **kw)


def mesh(name, verts, faces, m, parent=None, smooth=False):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.validate()
    o = bpy.data.objects.new(name, me)
    scn.collection.objects.link(o)
    o.parent = parent
    me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = smooth
    return o


def revolve(name, profile, m, a0=0.0, a1=2 * math.pi, segs=48, parent=None, loc=(0, 0, 0)):
    """A solid of revolution about Z from a closed (r, z) outline, swept from angle a0 to a1.
    A partial sweep is capped at both ends, so a half sweep shows a clean cross-section."""
    full = abs(a1 - a0 - 2 * math.pi) < 1e-6
    n, rings = len(profile), segs if full else segs + 1
    verts = [(r * math.cos(a0 + (a1 - a0) * i / segs), r * math.sin(a0 + (a1 - a0) * i / segs), z)
             for i in range(rings) for r, z in profile]
    faces = []
    for i in range(segs):
        j = (i + 1) % rings
        for k in range(n):
            faces.append((i * n + k, i * n + (k + 1) % n, j * n + (k + 1) % n, j * n + k))
    if not full:
        faces.append(tuple(range(n))[::-1])
        faces.append(tuple(segs * n + k for k in range(n)))
    o = mesh(name, verts, faces, m, parent)
    o.location = loc
    return o


def key(owner, attr, frame, value, interp="BEZIER"):
    setattr(owner, attr, value)
    owner.keyframe_insert(attr, frame=frame)
    # The preference for new keys is ignored in background mode, so set each key's interpolation directly.
    idd = owner.id_data
    path = attr if isinstance(owner, bpy.types.ID) else owner.path_from_id(attr)
    for fc in idd.animation_data.action.fcurves:
        if fc.data_path == path:
            for kp in fc.keyframe_points:
                if abs(kp.co.x - frame) < 0.5:
                    kp.interpolation = interp


def S(o, k):
    """Scale k (a number or an (x, y, z)) relative to the size the object was built at."""
    if "s0" not in o:
        o["s0"] = tuple(o.scale)
    k = (k,) * 3 if isinstance(k, (int, float)) else k
    return Vector([a * b for a, b in zip(o["s0"], k)])


def show(o, frame, k=1.0, interp="CONSTANT"):
    key(o, "scale", frame, S(o, k), interp)


def hide(o, frame, interp="CONSTANT"):
    key(o, "scale", frame, S(o, 0.001), interp)


def pop(o, frame, frames=6):
    """Appear with a small overshoot."""
    hide(o, frame, "BEZIER")
    show(o, frame + frames, 1.12, "BEZIER")
    show(o, frame + frames + 4, 1.0, "CONSTANT")


def text(body, m, loc, size, rot=(math.pi / 2, 0, 0), parent=None):
    cu = bpy.data.curves.new("text", "FONT")
    cu.body, cu.size, cu.align_x, cu.align_y, cu.extrude = body, size, "CENTER", "CENTER", 0.004
    o = bpy.data.objects.new("text", cu)
    scn.collection.objects.link(o)
    o.data.materials.append(m)
    o.parent, o.location, o.rotation_euler = parent, loc, rot
    return o


def light(kind, loc, energy, color=(1, 0.75, 0.45), size=0.1, parent=None):
    lt = bpy.data.lights.new("l", kind)
    lt.energy, lt.color, lt.shadow_soft_size = energy, color, size
    o = bpy.data.objects.new("l", lt)
    scn.collection.objects.link(o)
    o.parent, o.location = parent, loc
    return o


# ---- Sky: a gradient with stars, and a sun, keyed per time of day ------------------------------------------------
class Sky:
    """table: name -> (horizon, zenith, sky strength, stars, sun energy, sun colour, sun elevation, sun azimuth)."""

    def __init__(self, table):
        self.table = table
        world = bpy.data.worlds.new("sky")
        scn.world = world
        world.use_nodes = True
        wn = world.node_tree
        self.bg = wn.nodes["Background"]
        tc, sep, mr = wn.nodes.new("ShaderNodeTexCoord"), wn.nodes.new("ShaderNodeSeparateXYZ"), wn.nodes.new("ShaderNodeMapRange")
        self.mix, stars, ramp, self.add = (wn.nodes.new("ShaderNodeMixRGB"), wn.nodes.new("ShaderNodeTexNoise"),
                                           wn.nodes.new("ShaderNodeValToRGB"), wn.nodes.new("ShaderNodeMixRGB"))
        wn.links.new(tc.outputs["Generated"], sep.inputs[0])
        wn.links.new(sep.outputs["Z"], mr.inputs["Value"])
        mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 0.0, 0.45
        wn.links.new(mr.outputs["Result"], self.mix.inputs["Fac"])
        stars.inputs["Scale"].default_value, stars.inputs["Detail"].default_value = 420, 1
        wn.links.new(tc.outputs["Generated"], stars.inputs["Vector"])
        ramp.color_ramp.interpolation = "CONSTANT"
        ramp.color_ramp.elements[1].position = 0.74
        wn.links.new(stars.outputs["Fac"], ramp.inputs["Fac"])
        self.add.blend_type = "ADD"
        wn.links.new(self.mix.outputs["Color"], self.add.inputs["Color1"])
        wn.links.new(ramp.outputs["Color"], self.add.inputs["Color2"])
        wn.links.new(self.add.outputs["Color"], self.bg.inputs["Color"])
        self.sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
        scn.collection.objects.link(self.sun)
        self.sun.data.angle = math.radians(4)
        self.extra = []  # (owner, attr, index in the table row) keyed along with the sky

    def __call__(self, frame, name, interp="CONSTANT"):
        row = self.table[name]
        hz, zn, st, sk, se, sc, el, az = row[:8]
        key(self.mix.inputs["Color1"], "default_value", frame, (*hz, 1), interp)
        key(self.mix.inputs["Color2"], "default_value", frame, (*zn, 1), interp)
        key(self.bg.inputs["Strength"], "default_value", frame, st, interp)
        key(self.add.inputs["Fac"], "default_value", frame, sk, interp)
        key(self.sun.data, "energy", frame, se, interp)
        key(self.sun.data, "color", frame, sc, interp)
        key(self.sun, "rotation_euler", frame, Euler((math.radians(90 - el), 0, math.radians(az))), interp)
        for owner, attr, i in self.extra:
            key(owner, attr, frame, row[i], interp)


# ---- People: clay figures with swinging arms and legs. Local +Y is the front of the figure. -------------------------
HIP = 0.86
SKIN = None


def person(name, coat, loc, yaw=0.0, skirt=None, hat=None, legs=(0.22, 0.17, 0.12), hair=(0.24, 0.15, 0.09),
           skin=(0.86, 0.62, 0.5), hat_color=(0.9, 0.9, 0.86)):
    r = empty(name, (*loc, 0) if len(loc) == 2 else loc, rot=(0, 0, yaw))
    body = empty(name + "_body", parent=r)
    cm = mat(name + "_coat", coat)
    lm = mat(name + "_legs", legs)
    sk = mat(f"skin{skin}", skin, sss=0.3)
    shoe = mat("shoe", (0.1, 0.08, 0.07))
    eye = mat("eye", (0.02, 0.02, 0.02), rough=0.25, bump=0)
    hm = mat(f"hat{hat_color}", hat_color)
    leg = []
    for sx in (-1, 1):
        p = empty(name + "_leg", (sx * 0.09, 0, HIP), parent=body)
        add("cylinder", lm, (0, 0, -0.42), (0.075, 0.075, 0.42), parent=p, vertices=16)
        add("uv_sphere", shoe, (0, 0.05, -0.83), (0.08, 0.14, 0.055), parent=p, segments=16, ring_count=8)
        leg.append(p)
    torso = empty(name + "_torso", (0, 0, HIP), parent=body)
    if skirt:  # a long robe: a cone from the hips down, legs hidden inside
        add("cone", mat(name + "_skirt", skirt), (0, 0, 0.47), (1, 1, 1), parent=body, vertices=28, radius1=0.32,
            radius2=0.18, depth=0.94)
        for p in leg:
            p.scale = (0.001,) * 3
    U = -HIP  # torso-space offset
    add("cone", cm, (0, 0, 1.15 + U), (1, 1, 1), parent=torso, vertices=28, radius1=0.23, radius2=0.18, depth=0.62)
    add("cylinder", hm if hat == "turban" else mat("white_cloth", (0.9, 0.9, 0.86)), (0, 0, 1.47 + U), (0.12, 0.12, 0.025),
        parent=torso, vertices=20)
    add("uv_sphere", sk, (0, 0, 1.62 + U), (0.13, 0.13, 0.15), parent=torso, segments=28, ring_count=16)
    add("uv_sphere", sk, (0, 0.13, 1.6 + U), (0.025, 0.03, 0.03), parent=torso, segments=12, ring_count=8)
    for sx in (-1, 1):
        add("uv_sphere", eye, (sx * 0.045, 0.115, 1.655 + U), (0.018, 0.012, 0.022), parent=torso, segments=12, ring_count=8)
    if hat == "turban":  # a wrapped cloth: a fat torus and a domed top
        add("torus", hm, (0, -0.01, 1.71 + U), (1, 1, 1.25), parent=torso, major_radius=0.12, minor_radius=0.055,
            major_segments=28, minor_segments=12)
        add("uv_sphere", hm, (0, -0.01, 1.74 + U), (0.125, 0.125, 0.09), parent=torso, segments=20, ring_count=10)
    elif hat == "cap":
        add("uv_sphere", hm, (0, -0.02, 1.7 + U), (0.14, 0.15, 0.09), parent=torso, segments=20, ring_count=10)
    else:
        add("uv_sphere", mat(f"hair{hair}", hair), (0, -0.04, 1.665 + U), (0.135, 0.135, 0.13), parent=torso,
            segments=24, ring_count=12)
    arm = []
    for sx in (-1, 1):
        p = empty(name + "_arm", (sx * 0.25, 0, 1.4 + U), parent=torso)
        add("cylinder", cm, (0, 0, -0.27), (0.06, 0.06, 0.27), parent=p, vertices=16)
        add("uv_sphere", sk, (0, 0, -0.57), (0.055, 0.055, 0.055), parent=p, segments=16, ring_count=8)
        arm.append(p)
    return {"root": r, "body": body, "torso": torso, "arm": arm, "leg": leg, "yaw": yaw}


def yaw_to(a, b):
    d = Vector(tuple(b)[:2]) - Vector(tuple(a)[:2])
    return math.atan2(-d.x, d.y)


def place(p, frame, xy, yaw=None, interp="CONSTANT"):
    key(p["root"], "location", frame, Vector((*xy[:2], p["root"].location.z)), interp)
    if yaw is not None:
        key(p["root"], "rotation_euler", frame, Euler((0, 0, yaw)), interp)
        p["yaw"] = yaw


def pose(p, frame, arms=(0, 0), legs=(0, 0), lean=0.0, z=0.0, interp="BEZIER"):
    """Arms/legs in degrees, positive = forward. lean: degrees forward at the waist. z: drop the whole body (sitting)."""
    for a, v in zip(p["arm"], arms):
        key(a, "rotation_euler", frame, Euler((math.radians(v), 0, 0)), interp)
    for l, v in zip(p["leg"], legs):
        key(l, "rotation_euler", frame, Euler((math.radians(v), 0, 0)), interp)
    key(p["torso"], "rotation_euler", frame, Euler((-math.radians(lean), 0, 0)), interp)
    key(p["body"], "location", frame, Vector((0, 0, z)), interp)


def walk(p, f0, f1, a, b, arms=None, stride=12, swing=24, z=0.0):
    """Walk from a to b between frames f0 and f1, legs and arms swinging, a slight bob. arms=(l, r) holds the arms."""
    y = yaw_to(a, b)
    key(p["root"], "rotation_euler", f0, Euler((0, 0, p["yaw"])), "BEZIER")  # turn over the first steps
    key(p["root"], "rotation_euler", f0 + 5, Euler((0, 0, y)), "CONSTANT")
    p["yaw"] = y
    key(p["root"], "location", f0, Vector((*a[:2], z)), "LINEAR")
    key(p["root"], "location", f1, Vector((*b[:2], z)), "CONSTANT")
    s = 1
    for f in range(f0, f1, stride):
        held = arms or (-swing * s, swing * s)
        pose(p, f, held, (swing * s, -swing * s), z=0.0)
        pose(p, f + stride // 2, held, (0, 0), z=0.035)
        s = -s
    pose(p, f1, arms or (0, 0), (0, 0))


# ---- Camera ------------------------------------------------------------------------------------------------------
class Camera:
    def __init__(self):
        self.data = bpy.data.cameras.new("cam")
        self.obj = bpy.data.objects.new("cam", self.data)
        scn.collection.objects.link(self.obj)
        scn.camera = self.obj
        self.data.sensor_width = 36
        self.data.dof.use_dof = True
        self.data.clip_start = 0.05
        self.data.clip_end = 500
        self._prev = Euler()

    def look(self, pos, tgt):
        e = (Vector(tgt) - Vector(pos)).to_track_quat("-Z", "Y").to_euler("XYZ", self._prev)
        self._prev = e
        return e

    def shot(self, name, a, b, fstop=2.8, ease="BEZIER"):
        """Camera move over a shot: a and b are (position, look-at, lens). Holds at the end so the cut is clean."""
        if getattr(self, "track", False):
            return self.move(T0[name], LAST(name), a, b, fstop)
        for f, (p, t, lens), interp in ((T0[name], a, ease), (LAST(name), b, "CONSTANT")):
            key(self.obj, "location", f, Vector(p), interp)
            key(self.obj, "rotation_euler", f, self.look(p, t), interp)
            key(self.data, "lens", f, lens, interp)
            key(self.data.dof, "focus_distance", f, (Vector(t) - Vector(p)).length, interp)
            key(self.data.dof, "aperture_fstop", f, fstop, interp)

    def move(self, f0, f1, a, b, fstop=2.8):
        """Eased move from a to b that keeps the look-at point on target the whole way (keyed every 4 frames)."""
        for f in [*range(f0, f1, 4), f1]:
            s = (f - f0) / max(f1 - f0, 1)
            e = s * s * (3 - 2 * s)
            p, t = Vector(a[0]).lerp(Vector(b[0]), e), Vector(a[1]).lerp(Vector(b[1]), e)
            interp = "CONSTANT" if f == f1 else "LINEAR"
            key(self.obj, "location", f, p, interp)
            key(self.obj, "rotation_euler", f, self.look(p, t), interp)
            key(self.data, "lens", f, a[2] + (b[2] - a[2]) * e, interp)
            key(self.data.dof, "focus_distance", f, (t - p).length, interp)
            key(self.data.dof, "aperture_fstop", f, fstop, interp)


def finish(length):
    if opt.get("probe"):
        for name in T0:
            print("PROBE", name, T0[name], LAST(name))
        print("PROBE length", length, "objects", len(scn.objects))
        import scenecheck
        scenecheck.check([(k, T0[k], LAST(k)) for k in T0])
    else:
        bpy.ops.render.render(animation=True)
