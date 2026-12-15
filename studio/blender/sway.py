"""'Fix-it chain': how a skyscraper stops swaying, one fix at a time, as a cutaway tower (the front face, y = 0, is open).
Units: 1 = 1 m. Wind blows from -x to +x and the tower rocks about its base in the x-z plane. Seven shots, each timed to
one line of narration; the studio adds voice, captions, sound and labels. Built from primitives here and in clay.py.
Run: blender -b -P studio/blender/sway.py -- --out renders --start 1 --end 2200 [--samples 16] [--res 1080]
"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
from mathutils import Euler, Vector  # noqa: E402

import clay  # noqa: E402
from clay import F, LAST, T0, Camera, Sky, add, box, bsdf, empty, finish, hide, key, light, mat, mesh, person, pop, pose, show, span  # noqa: E402

# ---- Timeline: seconds per shot = its narration line + 0.6 s, plus holds where the picture needs time. ----
DUR = [("hook", 6.5), ("frame", 7.4), ("notch", 7.8), ("ball", 9.6), ("absorb", 7.3), ("taipei", 11.5), ("cta", 5.0)]
LENGTH = clay.setup(DUR, seed=5)
scn = clay.scn
FPS = clay.FPS

# ---------------------------------------------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------------------------------------------
CONC = mat("concrete", (0.72, 0.7, 0.66), bump=0.2)
SLAB = mat("slab", (0.82, 0.8, 0.76), bump=0.15)
GLASS = mat("glass", (0.42, 0.62, 0.78), rough=0.25, bump=0.02)
MULL = mat("mullion", (0.2, 0.24, 0.3), rough=0.4, metal=0.4, bump=0.02)
STEEL = mat("steel", (0.36, 0.38, 0.42), rough=0.35, metal=0.7, bump=0.03)
GROUND = mat("ground", (0.36, 0.38, 0.36), bump=0.2)
ROAD = mat("road", (0.16, 0.16, 0.17), bump=0.1)
PARK = mat("park", (0.24, 0.42, 0.18), bump=0.3)
CITY = [mat(f"city{i}", c, bump=0.15) for i, c in enumerate(((0.62, 0.6, 0.58), (0.5, 0.55, 0.62), (0.7, 0.62, 0.52),
                                                              (0.46, 0.48, 0.5)))]
CABLE = mat("cable", (0.12, 0.12, 0.13), rough=0.4, metal=0.6, bump=0)
WIND = mat("wind", (0.95, 0.97, 1.0), emit=3, bump=0)
YELLOW = (1.0, 0.78, 0.02)


def glowing(name, color, **kw):
    """A material whose colour and glow can be keyed: yellow while its part is named, then its own colour."""
    m = mat(name, color, emit=0.0001, **kw)
    bsdf(m).inputs["Emission Color"].default_value = (*YELLOW, 1)
    return m


def glow(m, f0, f1, color, strength=2.5):
    b = bsdf(m)
    for f, c, e in ((f0 - 1, color, 0.0), (f0 + 4, YELLOW, strength), (f1 - 6, YELLOW, strength), (f1, color, 0.0)):
        key(b.inputs["Base Color"], "default_value", f, (*c, 1), "BEZIER")
        key(b.inputs["Emission Strength"], "default_value", f, e, "BEZIER")


BRACE = glowing("brace", (0.75, 0.22, 0.08), rough=0.45, metal=0.2, bump=0.03)
NOTCH = glowing("notch", (0.42, 0.62, 0.78), rough=0.25, bump=0.02)
BALL = glowing("ball", (0.62, 0.64, 0.68), rough=0.3, metal=0.45, bump=0.02)
PISTON = glowing("piston", (0.3, 0.32, 0.36), rough=0.35, metal=0.7, bump=0.02)

# ---------------------------------------------------------------------------------------------------------------
# Sky
# ---------------------------------------------------------------------------------------------------------------
sky = Sky({  # horizon, zenith, strength, stars, sun energy, sun colour, elevation, azimuth
    "day": ((0.92, 0.9, 0.84), (0.42, 0.6, 0.88), 1.0, 0.0, 3.0, (1, 0.95, 0.86), 42, 210),
    "windy": ((0.82, 0.84, 0.86), (0.48, 0.58, 0.72), 0.9, 0.0, 2.2, (1, 0.95, 0.9), 40, 210),
    "storm": ((0.52, 0.55, 0.6), (0.26, 0.29, 0.35), 1.0, 0.0, 1.2, (0.8, 0.85, 1.0), 40, 210),
})

# ---------------------------------------------------------------------------------------------------------------
# The tower: 30 floors of 3.2 m, 24 m square, its front face open (the cut). Everything rocks with `tower`.
# ---------------------------------------------------------------------------------------------------------------
W, DEPTH, FL, N = 24.0, 24.0, 3.2, 30
H = FL * N  # 96 m
X0, X1, Y0, Y1 = -W / 2, W / 2, 0.0, DEPTH
ATRIUM = 24  # floors above this have an open middle, where the damper hangs
tower = empty("tower")

for i in range(N + 1):  # floor slabs; the top floors are rings around the atrium
    z = i * FL
    if i <= ATRIUM + 1 or i == N:
        span(SLAB, X0, X1, Y0, Y1, z - 0.25, z, parent=tower, bevel=0.04)
    else:
        for a in ((X0, -6, Y0, Y1), (6, X1, Y0, Y1), (-6, 6, 18, Y1)):
            span(SLAB, a[0], a[1], a[2], a[3], z - 0.25, z, parent=tower, bevel=0.04)
span(CONC, -4, 4, 8, 16, 0, ATRIUM * FL, parent=tower, bevel=0.05)  # the core (lifts, stairs), stops below the atrium
for x in (-12, -6, 0, 6, 12):  # columns at the back and front edge (none mid-front: it would cut through the ball)
    for y in ((0.4, Y1 - 0.4) if x else (Y1 - 0.4,)):
        span(STEEL, x - 0.35, x + 0.35, y - 0.35, y + 0.35, 0, H, parent=tower, bevel=0.03)
for y in (6, 12, 18):  # and along the sides
    for x in (X0 + 0.4, X1 - 0.4):
        span(STEEL, x - 0.35, x + 0.35, y - 0.35, y + 0.35, 0, H, parent=tower, bevel=0.03)

# Walls: glass back and sides with mullions at every floor; the corners are separate blocks that get cut away (notches)
C = 3.0  # notch size
span(GLASS, X0 + C, X1 - C, Y1 - 0.15, Y1, 0, H, parent=tower, bevel=0)
for x in (X0, X1 - 0.15):
    span(GLASS, x, x + 0.15, Y0 + C, Y1 - C, 0, H, parent=tower, bevel=0)
for i in range(N + 1):
    z = i * FL
    span(MULL, X0 - 0.1, X1 + 0.1, Y1 - 0.25, Y1 + 0.1, z - 0.3, z + 0.05, parent=tower, bevel=0)
    for x in (X0 - 0.1, X1 - 0.25):
        span(MULL, x, x + 0.35, Y0, Y1, z - 0.3, z + 0.05, parent=tower, bevel=0)
corners = []
for cx, cy, sx, sy in ((X0, Y1, 1, -1), (X1, Y1, -1, -1), (X0, Y0, 1, 1), (X1, Y0, -1, 1)):
    # a corner block whose origin sits on the outer corner, so shrinking it carves the notch inward
    root = empty("corner", (cx, cy, 0), parent=tower)
    b = box(NOTCH, (sx * C / 2, sy * C / 2, H / 2), (C, C, H), parent=root, bevel=0)
    corners.append(root)
roof = span(CONC, X0 + 1, X1 - 1, Y0 + 1, Y1 - 1, H, H + 1.2, parent=tower, bevel=0.1)
add("cylinder", STEEL, (0, 12, H + 9), (0.4, 0.4, 8), parent=tower, vertices=12)  # spire

# X-braces on the back and side walls (the stiffer frame), in tiers of 4 floors that pop in from the bottom up
braces = []
for t in range(N // 4):
    z0, z1 = t * 4 * FL, (t + 1) * 4 * FL
    tier = empty("tier", parent=tower)
    for x0, x1 in ((-12, 0), (0, 12)):
        for a, b in (((x0, z0), (x1, z1)), ((x0, z1), (x1, z0))):
            d = Vector((b[0] - a[0], 0, b[1] - a[1]))
            box(BRACE, ((a[0] + b[0]) / 2, Y1 - 0.6, (a[1] + b[1]) / 2), (d.length, 0.4, 0.5), parent=tier,
                rot=(0, -math.atan2(d.z, d.x), 0), bevel=0.02)
    for y0, y1 in ((0, 12), (12, 24)):
        for x in (X0 + 0.6, X1 - 0.6):
            for a, b in (((y0, z0), (y1, z1)), ((y0, z1), (y1, z0))):
                d = Vector((0, b[0] - a[0], b[1] - a[1]))
                box(BRACE, (x, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2), (0.4, d.length, 0.5), parent=tier,
                    rot=(math.atan2(d.z, d.y), 0, 0), bevel=0.02)
    braces.append(tier)

# The tuned mass damper: a ball on cables in the atrium, swinging in x about a pivot under the roof
PIV = Vector((0, 12, H - 0.4))
BALL_R, CABLE_L = 3.0, 9.0
pivot = empty("pivot", PIV, parent=tower)
ball = add("uv_sphere", BALL, (0, 0, -CABLE_L), (BALL_R,) * 3, parent=pivot, segments=48, ring_count=24)
for k in range(8):
    a = 2 * math.pi * k / 8
    top = Vector((2.2 * math.cos(a), 2.2 * math.sin(a), 0))
    bot = Vector((1.8 * math.cos(a), 1.8 * math.sin(a), -CABLE_L + 1.6))
    d = bot - top
    c = add("cylinder", CABLE, (top + bot) / 2, (0.09, 0.09, d.length / 2), parent=pivot, vertices=8)
    c.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
ball_parts = [ball]
for o in pivot.children:
    ball_parts.append(o)
# Shock absorbers: 8 pistons from the ball's lower half out to a ring on the floor below it
FLOOR_Z = (ATRIUM + 1) * FL  # the floor under the ball, in the tower's frame
dampers = empty("dampers", parent=tower)
pistons = []
for k in range(8):
    a = 2 * math.pi * k / 8 + math.pi / 8
    p = empty("piston", parent=dampers)
    outer = add("cylinder", PISTON, (0, 0, 0), (0.35, 0.35, 1.6), parent=p, vertices=16, bevel=0.02)
    rod = add("cylinder", STEEL, (0, 0, 0), (0.16, 0.16, 1.6), parent=p, vertices=12)
    pistons.append((a, p, outer, rod))
frame_on = {"dampers": False}


def place_pistons(frame):
    """Each piston runs from a fixed point on the floor to the ball's surface (follows the swinging ball)."""
    ang = pivot.rotation_euler.y
    centre = PIV + Vector((-CABLE_L * math.sin(ang), 0, -CABLE_L * math.cos(ang)))
    for a, p, outer, rod in pistons:
        foot = Vector((0 + 7.5 * math.cos(a), 12 + 7.5 * math.sin(a), FLOOR_Z + 0.1))
        tip = centre + Vector((BALL_R * 0.8 * math.cos(a), BALL_R * 0.8 * math.sin(a), -BALL_R * 0.55))
        d = tip - foot
        p.location = foot
        p.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
        L = d.length
        outer.location, outer.scale = (0, 0, L * 0.3), (0.35, 0.35, L * 0.3)
        rod.location, rod.scale = (0, 0, L * 0.72), (0.16, 0.16, L * 0.28)


fill = light("AREA", (0, -45, 80), 14000, (1, 0.97, 0.92), 40)
fill.rotation_euler = (math.pi / 2, 0, 0)  # faces +y, into the open front
light("POINT", (0, 12, 82.5), 2500, (1, 0.85, 0.6), 2.0, tower)
light("POINT", (0, 12, 50), 3000, (1, 0.9, 0.75), 4.0, tower)

# People: two office workers on the top floor (seasick), visitors at the observatory railing later
workers = [person("w1", (0.24, 0.3, 0.46), (-9, 10, (N - 1) * FL), yaw=0.3),
           person("w2", (0.5, 0.22, 0.2), (-7.5, 14, (N - 1) * FL), yaw=-0.4)]
for p in workers:
    p["root"].parent = tower
visitors = []
for i, (x, y, coat) in enumerate(((-8.5, 3, (0.8, 0.5, 0.2)), (-7.3, 3.4, (0.2, 0.45, 0.6)), (7.8, 3.2, (0.6, 0.2, 0.3)),
                                  (9, 3.6, (0.3, 0.5, 0.3)), (-6.2, 3.1, (0.85, 0.85, 0.82)))):
    v = person(f"v{i}", coat, (x, y, FLOOR_Z), yaw=math.pi + random.uniform(-0.3, 0.3) - math.atan2(x, 9) * 0.6)
    v["root"].parent = tower
    hide(v["root"], 1)
    visitors.append(v)
rail = empty("rail", parent=tower)
for x0, x1 in ((-11, -6.6), (6.6, 11)):
    span(STEEL, x0, x1, 5.4, 5.6, FLOOR_Z, FLOOR_Z + 1.1, parent=rail, bevel=0.02)
hide(rail, 1)

# ---------------------------------------------------------------------------------------------------------------
# The city around it: ground, roads, a park, and shorter clay buildings for scale
# ---------------------------------------------------------------------------------------------------------------
span(GROUND, -600, 600, -600, 600, -0.4, 0, bevel=0)
span(ROAD, -600, 600, -14, -6, -0.38, 0.02, bevel=0)
span(ROAD, 20, 28, -600, 600, -0.38, 0.02, bevel=0)
span(PARK, -60, -24, -60, -20, -0.38, 0.05, bevel=0)
for i in range(110):
    x, y = random.uniform(-300, 300), random.uniform(-200, 360)
    if (y < 60 and abs(x) < 110) or -16 < y < -4 or 18 < x < 30:
        continue
    w, d, h = random.uniform(10, 22), random.uniform(10, 22), random.uniform(12, 48) * (1.3 if y > 100 else 1.0)
    span(random.choice(CITY), x, x + w, y, y + d, 0, h, bevel=0.01)
for i in range(16):  # park trees
    x, y = random.uniform(-58, -26), random.uniform(-58, -22)
    add("cylinder", mat("trunk", (0.3, 0.2, 0.12)), (x, y, 1.0), (0.3, 0.3, 1.0), vertices=8)
    add("uv_sphere", PARK, (x, y, 4.0), (2.4, 2.4, 2.8), segments=14, ring_count=8)

# ---------------------------------------------------------------------------------------------------------------
# Wind: flat white streaks that fly past and around the tower
# ---------------------------------------------------------------------------------------------------------------
def streak(length=16.0, w=0.9):
    v = [(-length / 2, 0, -w / 2), (length / 2, 0, -w / 6), (length / 2, 0, w / 6), (-length / 2, 0, w / 2)]
    o = mesh("streak", v, [(0, 1, 2, 3)], WIND)
    o.location = (0, 0, -100)
    key(o, "scale", 1, Vector((0.01,) * 3), "CONSTANT")
    return o


streaks = [streak(random.uniform(12, 22)) for _ in range(40)]
_si = [0]


def gusts(f0, f1, every=4, travel=30, zr=(20, 100), ys=(-14, -6, 30, 38), x=(-70, 70), size=1.0):
    """Streaks across the frame from -x to +x at random heights, in front of and behind the tower."""
    for f in range(f0, f1 - travel // 3, every):
        o = streaks[_si[0] % len(streaks)]
        _si[0] += 1
        y, z = random.choice(ys) + random.uniform(-2, 2), random.uniform(*zr)
        a, b = Vector((x[0], y, z)), Vector((x[1], y, z + random.uniform(-2, 2)))
        g = min(6, travel // 3)
        key(o, "location", f, a, "LINEAR")
        key(o, "location", f + travel, b, "CONSTANT")
        for ff, s in ((f, 0.01), (f + g, size), (f + travel - g, size), (f + travel, 0.01)):
            key(o, "scale", ff, Vector((s,) * 3), "BEZIER" if s > 0.02 else "CONSTANT")


# ---------------------------------------------------------------------------------------------------------------
# Motion: the tower rocks about its base (angle in degrees); the ball swings against it; workers wobble
# ---------------------------------------------------------------------------------------------------------------
PERIOD = 2.6  # seconds per sway (made quick so it reads on a phone)
tilt = {}  # frame -> tower angle (deg), filled by rock(); the ball and pistons follow it


def rock(f0, f1, a0, a1, phase=0.0):
    """Tower sway between frames f0 and f1, amplitude easing from a0 to a1 degrees."""
    for f in range(f0, f1 + 1, 2):
        s = (f - f0) / max(f1 - f0, 1)
        amp = a0 + (a1 - a0) * s * s * (3 - 2 * s)
        tilt[f] = amp * math.sin(2 * math.pi * ((f - 1) / FPS / PERIOD + phase))


swing = {}  # frame -> ball angle relative to vertical (deg, world), keyed against the tower


def ball_swing(f0, f1, k0, k1, extra=0.0, decay=None):
    """The ball swings opposite the tower: angle = -k * tower tilt; `extra` adds its own leftover swing (deg)."""
    for f in range(f0, f1 + 1, 2):
        s = (f - f0) / max(f1 - f0, 1)
        k = k0 + (k1 - k0) * s
        own = extra * (math.exp(-decay * s) if decay else 1.0) * math.sin(2 * math.pi * (f - 1) / FPS / (PERIOD * 0.85))
        swing[f] = -k * tilt.get(f, 0.0) + own


def bake():
    """Key the tower, the ball (relative to the tower) and the pistons every 2 frames."""
    for f in sorted(tilt):
        t = math.radians(tilt[f])
        key(tower, "rotation_euler", f, Euler((0, t, 0)), "LINEAR")
        b = math.radians(swing.get(f, 0.0))
        key(pivot, "rotation_euler", f, Euler((0, b - t, 0)), "LINEAR")
        if frame_on["dampers"] and f >= frame_on["from"]:
            pivot.rotation_euler = Euler((0, b - t, 0))
            place_pistons(f)
            for a, p, outer, rod in pistons:
                for o, attrs in ((p, ("location", "rotation_euler")), (outer, ("location", "scale")), (rod, ("location", "scale"))):
                    for at in attrs:
                        key(o, at, f, getattr(o, at), "LINEAR")


def wobble(f0, f1, amount=12):
    """The top-floor workers stagger and lean as the floor rocks."""
    for f in range(f0, f1, 10):
        sgn = 1 if (f // 10) % 2 else -1
        for i, p in enumerate(workers):
            pose(p, f, arms=(30 * sgn, -20 * sgn), legs=(8 * sgn, -8 * sgn), lean=amount * (0.6 + 0.4 * i))


# ---------------------------------------------------------------------------------------------------------------
# The film. Shots are joined by hard cuts (7 shots); each has its own slow orbit.
# ---------------------------------------------------------------------------------------------------------------
cam = Camera()
cam.track = True
cam.data.clip_end = 3000
for c in corners:
    key(c, "scale", 1, Vector((1, 1, 1)), "CONSTANT")
for t in braces:
    hide(t, 1)
for o in ball_parts:
    hide(o, 1)
hide(dampers, 1)
for p in workers:
    pose(p, 1, lean=0, interp="CONSTANT")

# 1 hook: the tallest tower in the city, calm; then the wind rises and the top starts rocking
sky(T0["hook"], "day")
sky(F("hook", 3.0), "day", "BEZIER")
sky(F("hook", 5.5), "windy", "CONSTANT")
rock(T0["hook"], F("hook", 3.2), 0.0, 0.0)
rock(F("hook", 3.2), LAST("hook"), 0.0, 3.2)
gusts(F("hook", 3.0), LAST("hook"), 5)
cam.move(T0["hook"], LAST("hook"), ((-55, -150, 6), (0, 12, 55), 30), ((-20, -165, 28), (0, 12, 60), 30), 11)

# 2 frame: steel X-braces pop in, tier by tier (glowing); the top still sways, the workers feel sick
sky(T0["frame"], "windy")
rock(T0["frame"], LAST("frame"), 3.2, 2.4)
gusts(T0["frame"], LAST("frame"), 5)
for i, t in enumerate(braces):
    pop(t, F("frame", 0.6 + 0.22 * i), 6)
glow(BRACE, F("frame", 0.6), F("frame", 4.2), (0.75, 0.22, 0.08))
wobble(F("frame", 3.8), LAST("frame"))
cam.move(T0["frame"], F("frame", 4.0), ((-34, -70, 40), (0, 12, 52), 26), ((-22, -62, 70), (0, 12, 74), 30), 11)
cam.move(F("frame", 4.0), LAST("frame"), ((-22, -62, 70), (0, 12, 74), 30), ((-8, -34, 92), (-7, 12, 92), 30), 6)

# 3 notch: the corners are cut back (notches glow); the sway eases; then a storm rolls in and rocks it again
sky(T0["notch"], "windy")
for p in workers:
    pose(p, T0["notch"], lean=0, interp="CONSTANT")
for c in corners:
    key(c, "scale", F("notch", 0.6), Vector((1, 1, 1)), "BEZIER")
    key(c, "scale", F("notch", 2.4), Vector((0.001, 0.001, 1)), "CONSTANT")
glow(NOTCH, F("notch", 0.4), F("notch", 2.4), (0.42, 0.62, 0.78))
rock(T0["notch"], F("notch", 4.6), 2.4, 0.9)
sky(F("notch", 4.8), "windy", "BEZIER")
sky(F("notch", 6.0), "storm", "CONSTANT")
rock(F("notch", 4.6), LAST("notch"), 0.9, 3.0)
gusts(T0["notch"], F("notch", 5.0), 6)
gusts(F("notch", 5.0), LAST("notch"), 3, 24)
cam.move(T0["notch"], LAST("notch"), ((-70, -70, 125), (0, 12, 70), 30), ((-30, -95, 120), (0, 12, 70), 30), 11)

# 4 ball: a giant steel ball pops in near the top (glows as it is named); the tower leans, the ball swings back
sky(T0["ball"], "storm")
for o in ball_parts:
    pop(o, F("ball", 0.5), 8)
glow(BALL, F("ball", 3.1), F("ball", 5.8), (0.62, 0.64, 0.68))
rock(T0["ball"], F("ball", 5.0), 3.0, 2.6)
rock(F("ball", 5.0), LAST("ball"), 2.6, 0.9)
ball_swing(F("ball", 0.5), LAST("ball"), 4.5, 5.0)
gusts(T0["ball"], LAST("ball"), 4, 24, zr=(60, 100))
cam.move(T0["ball"], LAST("ball"), ((-12, -30, 86), (0, 12, 85), 24), ((7, -31, 89), (0, 12, 85), 24), 8)

# 5 absorb: the ball keeps swinging on its own; shock absorbers pop in around it, the swing dies away
sky(T0["absorb"], "storm")
rock(T0["absorb"], LAST("absorb"), 0.9, 0.25)
ball_swing(T0["absorb"], F("absorb", 2.8), 5.0, 5.0, extra=9.0)
ball_swing(F("absorb", 2.8), LAST("absorb"), 5.0, 2.4, extra=9.0, decay=4.0)
pop(dampers, F("absorb", 2.6), 8)
frame_on.update(dampers=True, **{"from": T0["absorb"]})
glow(PISTON, F("absorb", 2.8), F("absorb", 4.8), (0.3, 0.32, 0.36))
glow(PISTON, F("absorb", 5.5), LAST("absorb") + 6, (0.3, 0.32, 0.36))
gusts(T0["absorb"], LAST("absorb"), 4, 24, zr=(60, 100))
cam.move(T0["absorb"], LAST("absorb"), ((10, -24, 82), (0, 12, 83), 24), ((-6, -26, 84), (0, 12, 82), 24), 8)

# 6 taipei: the real one. The ball turns gold; visitors at a railing watch it; pull back to the tower riding out the storm
sky(T0["taipei"], "storm")
gold = bsdf(BALL)
for f, c, m in ((T0["taipei"] - 1, (0.62, 0.64, 0.68), 0.45), (T0["taipei"], (0.95, 0.68, 0.18), 0.6)):
    key(gold.inputs["Base Color"], "default_value", f, (*c, 1), "CONSTANT")
    key(gold.inputs["Metallic"], "default_value", f, m, "CONSTANT")
for v in visitors + [{"root": rail}]:
    show(v["root"], T0["taipei"])
for v in visitors:
    pose(v, T0["taipei"], arms=(random.uniform(-10, 40), random.uniform(-10, 40)), interp="CONSTANT")
rock(T0["taipei"], LAST("cta"), 0.35, 0.3)
ball_swing(T0["taipei"], LAST("cta"), 2.4, 2.4, extra=1.0)
gusts(T0["taipei"], F("taipei", 6.5), 5, 26, ys=(30, 38))  # behind the tower: the camera is at the open face
gusts(F("taipei", 6.5), LAST("cta"), 4, 26)
cam.move(T0["taipei"], F("taipei", 6.5), ((-9, -8, FLOOR_Z + 1.7), (1, 12, FLOOR_Z + 4.5), 20),
         ((4, -14, FLOOR_Z + 3), (0, 12, FLOOR_Z + 6), 22), 4)
cam.move(F("taipei", 6.5), LAST("taipei"), ((4, -14, FLOOR_Z + 3), (0, 12, FLOOR_Z + 6), 22),
         ((14, -60, 90), (0, 12, 75), 26), 8)

# 7 cta: keep pulling back to the whole tower in the storm, steady now
sky(T0["cta"], "storm")
cam.move(T0["cta"], LAST("cta"), ((14, -60, 90), (0, 12, 75), 26), ((40, -190, 70), (0, 12, 52), 30), 11)

bake()
finish(LENGTH)
