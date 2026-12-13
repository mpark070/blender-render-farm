"""Shot clips for the Yamaguchi short: stills moved in 2.5D (depth parallax) + an old-film finish, and the blast
"shadows" effect. Writes out/clips/<scene>.mp4 at exactly the scene length; the studio adds sound and captions.

Film finish: black and white, contrast curve, per-frame grain, brightness flicker, gate weave, vignette, dust, scratches.
Depth: Depth Anything V2 Small (Apache-2.0, ONNX int8) on the CPU.
Usage: python film.py [scene ...]   (default: all)  |  python film.py --still scene:t ...
"""
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).parent
W, H, FPS = 1080, 1920, 30
import os
MODEL = Path(os.environ.get("DEPTH_MODEL", HERE.parents[1] / "models" / "depth" / "depth_anything_v2_small_int8.onnx"))
YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)
VIG = np.clip(1.15 - 0.55 * (((XX - W / 2) / (W * 0.62)) ** 2 + ((YY - H / 2) / (H * 0.62)) ** 2), 0.45, 1.0)
_sess = None

# scene -> list of parts (a scene can hold hard cuts). Each part: still, seconds, move.
# move: zoom gain over the part, horizontal drift px (near pixels), parallax strength, focus (x, y) 0..1
SHOTS = json.loads((HERE / "shots.json").read_text())


def cover(im, focus=(0.5, 0.5)):
    s = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    x, y = int((im.width - W) * focus[0]), int((im.height - H) * focus[1])
    return im.crop((x, y, x + W, y + H))


def depth(im):
    global _sess
    _sess = _sess or ort.InferenceSession(str(MODEL))
    x = np.asarray(im.convert("RGB").resize((518, 518), Image.BICUBIC), np.float32) / 255
    x = ((x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]).transpose(2, 0, 1)[None].astype(np.float32)
    d = _sess.run(None, {"pixel_values": x})[0][0]
    d = (d - d.min()) / (np.ptp(d) + 1e-6)  # 1 = near
    dm = Image.fromarray((d * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(8))
    return np.asarray(dm, np.float32) / 255


def sample(img, sx, sy):
    sx, sy = np.clip(sx, 0, W - 1.001), np.clip(sy, 0, H - 1.001)
    x0, y0 = sx.astype(np.int32), sy.astype(np.int32)
    fx, fy = sx - x0, sy - y0
    a, b, c, d = img[y0, x0], img[y0, x0 + 1], img[y0 + 1, x0], img[y0 + 1, x0 + 1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def gray(path, focus):
    im = cover(Image.open(HERE / path).convert("L"), focus)
    return np.asarray(im, np.float32), depth(im.convert("RGB"))


def move(img, dep, e, mv):
    zg, drift, par, (fx, fy) = mv["zoom"], mv.get("drift", 0), mv.get("parallax", 0.04), mv.get("focus", (0.5, 0.5))
    cx, cy = fx * W, fy * H
    z = 1.05 + zg * e + par * e * dep
    return sample(img, cx + (XX - cx) / z - drift * e * dep, cy + (YY - cy) / z)


STAND = [(-0.03, -0.80), (-0.13, -0.765), (-0.16, -0.72), (-0.175, -0.55), (-0.17, -0.44), (-0.145, -0.44), (-0.14, -0.6),
         (-0.13, -0.45), (-0.135, -0.28), (-0.09, -0.27), (-0.085, -0.02), (-0.11, 0), (-0.035, 0), (-0.04, -0.25), (0, -0.28),
         (0.04, -0.25), (0.035, 0), (0.11, 0), (0.085, -0.02), (0.09, -0.27), (0.135, -0.28), (0.13, -0.45), (0.14, -0.6),
         (0.145, -0.44), (0.17, -0.44), (0.175, -0.55), (0.16, -0.72), (0.13, -0.765), (0.03, -0.80)]
HAT = [(-0.11, -0.905), (-0.065, -0.905), (-0.058, -0.95), (0.058, -0.95), (0.065, -0.905), (0.11, -0.905), (0.0, -0.89)]
SIT = [(-0.03, -0.79), (-0.09, -0.70), (-0.12, -0.55), (-0.12, -0.40), (-0.10, -0.33), (0.18, -0.31), (0.25, -0.27), (0.26, -0.03),
       (0.25, 0), (0.38, 0), (0.38, -0.03), (0.33, -0.06), (0.34, -0.40), (0.30, -0.46), (0.12, -0.42), (0.08, -0.50),
       (0.07, -0.66), (0.03, -0.79)]


def plane_overlay(fr, spec, e):
    """A small bomber silhouette crossing the sky: spec {from: [x, y], to: [x, y], size: px}, e = 0..1 progress."""
    (x0, y0), (x1, y1), sz = spec["from"], spec["to"], spec["size"]
    x, y = x0 + (x1 - x0) * e, y0 + (y1 - y0) * e
    k = 4
    m = Image.new("L", (W * k, H * k), 0)
    d = ImageDraw.Draw(m)
    pt = lambda u, v: ((x + u * sz) * k, (y + v * sz) * k)
    d.polygon([pt(-0.5, -0.04), pt(0.5, -0.03), pt(0.55, 0), pt(0.5, 0.03), pt(-0.5, 0.04)], fill=255)     # fuselage
    d.polygon([pt(0.05, -0.03), pt(-0.12, -0.75), pt(-0.2, -0.75), pt(-0.08, 0.0), pt(-0.2, 0.75), pt(-0.12, 0.75),
               pt(0.05, 0.03)], fill=255)                                                                 # wings
    d.polygon([pt(-0.42, 0), pt(-0.52, -0.22), pt(-0.56, -0.22), pt(-0.5, 0), pt(-0.56, 0.22), pt(-0.52, 0.22)], fill=255)
    a = np.asarray(m.resize((W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(0.8)), np.float32) / 255 * 0.8
    return fr * (1 - a) + 70 * a


def people_mask(spec):
    """Soft silhouettes of people: [x, y_feet, height, pose] with pose 'stand' | 'sit'. Drawn 4x and scaled down."""
    k = 4
    m = Image.new("L", (W * k, H * k), 0)
    d = ImageDraw.Draw(m)
    for x, yf, h, pose in spec:
        pt = lambda u, v: ((x + u * h) * k, (yf + v * h) * k)
        if pose == "sit":
            d.polygon([pt(u, v) for u, v in SIT], fill=255)
            d.ellipse([*pt(-0.07, -0.95), *pt(0.07, -0.80)], fill=255)
            d.line([pt(0.02, -0.72), pt(0.16, -0.55), pt(0.31, -0.44)], fill=255, width=int(0.06 * h * k), joint="curve")
        else:
            d.polygon([pt(u, v) for u, v in STAND], fill=255)
            d.ellipse([*pt(-0.05, -0.925), *pt(0.05, -0.80)], fill=255)
            d.polygon([pt(u, v) for u, v in HAT], fill=255)
    m = m.resize((W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(1.2))
    return np.asarray(m, np.float32) / 255


class Film:
    """Per-clip film finish; random but repeatable."""

    def __init__(self, seed):
        self.r = np.random.default_rng(seed)
        self.wx = self.wy = 0.0

    def __call__(self, img, k):
        r = self.r
        self.wx = 0.8 * self.wx + r.normal(0, 0.9)        # gate weave: a slow random wobble
        self.wy = 0.8 * self.wy + r.normal(0, 0.9)
        img = sample(img, XX + self.wx, YY + self.wy)
        x = np.clip(img / 255, 0, 1)
        x = x * x * (3 - 2 * x) * 0.7 + x * 0.3           # S-curve: deeper blacks, brighter highs
        x = x * VIG * (1 + r.normal(0, 0.025))              # vignette + flicker
        g = r.normal(0, 1, (H // 2, W // 2)).astype(np.float32)
        g = np.asarray(Image.fromarray(np.clip(g * 40 + 128, 0, 255).astype(np.uint8)).resize((W, H), Image.BILINEAR),
                       np.float32) / 255 - 0.5
        x = x + g * 0.13 * (0.6 + 0.4 * (1 - x))           # grain, stronger in shadows
        if r.random() < 0.35:                               # dust
            for _ in range(r.integers(1, 5)):
                cx, cy, rr = r.uniform(0, W), r.uniform(0, H), r.uniform(1.5, 5)
                x = np.where((XX - cx) ** 2 + ((YY - cy) * 0.7) ** 2 < rr * rr, r.choice([0.05, 0.95]), x)
        if r.random() < 0.12:                               # a vertical scratch for a frame or two
            sx = r.uniform(80, W - 80)
            x = np.where(np.abs(XX - sx - 6 * np.sin(YY / 300)) < 1.2, np.clip(x + 0.35, 0, 1), x)
        return np.clip(x * 255, 0, 255).astype(np.uint8)


def frames_for(scene):
    """Yield (t, gray float image) for every frame of the scene."""
    parts = SHOTS[scene]["parts"]
    cache = {}
    t0 = 0.0
    for p in parts:
        if p["still"] not in cache:
            cache[p["still"]] = gray(p["still"], p.get("crop", (0.5, 0.5)))
        img, dep = cache[p["still"]]
        n = round(p["seconds"] * FPS)
        fx = p.get("fx")
        if fx == "blast":  # people on the steps -> white flash -> only their shadows remain on bleached stone
            if "clean" in p:   # generated people (prep_people.py made the empty steps and where the bodies were)
                people = img
                img = gray(p["clean"], p.get("crop", (0.5, 0.5)))[0]
                mask = gray(p["mask"], p.get("crop", (0.5, 0.5)))[0] / 255
            else:              # drawn silhouettes
                mask = people_mask(p["people"])
                people = img * (1 - mask) + 22 * mask
            stain = np.asarray(Image.fromarray((mask * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(7)), np.float32) / 255
            rough = np.asarray(Image.fromarray((np.random.default_rng(5).random((H // 8, W // 8)) * 255).astype(np.uint8))
                               .resize((W, H), Image.BICUBIC), np.float32) / 255
            stain = stain * (0.75 + 0.5 * rough)                       # an uneven stain, not a cut-out
            bleached = 255 - (255 - img) * 0.45                       # the blast whitens the stone...
            shadow = bleached * (1 - 0.55 * np.clip(stain, 0, 1))      # ...except where a body stood in the way
        for i in range(n):
            lt = i / FPS
            e = ease((i + 0.5) / n) if p.get("ease", True) else (i + 0.5) / n
            base = img
            if fx == "blast":
                a, b = p["flash_at"], p["flash_at"] + p.get("white", 0.35)
                base = people if lt < a else shadow
                fr = move(base, dep, e, p["move"])
                if a - 0.05 <= lt < b + 0.4:                             # overexposed flash, then it fades back
                    k = 1.0 if lt < b else 1 - (lt - b) / 0.4
                    fr = fr + (255 - fr) * k
                yield t0 + lt, fr
                continue
            fr = move(base, dep, e, p["move"])
            if p.get("plane"):
                fr = plane_overlay(fr, p["plane"], (i + 0.5) / n)
            if fx == "flash":                                            # white-out at the end of this part
                k = ease((lt - p["flash_at"]) / 0.25)
                fr = fr + (255 - fr) * k
            if fx == "fade_out":
                fr = fr * (1 - ease((lt - (p["seconds"] - 1.2)) / 1.2))
            yield t0 + lt, fr
        t0 += p["seconds"]


def render(scene):
    out = HERE / "out" / "clips" / f"{scene}.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    film = Film(abs(hash(scene)) % 1000)
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}", "-r", str(FPS),
                          "-i", "-", "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p", str(out)],
                         stdin=subprocess.PIPE)
    for i, (_, fr) in enumerate(frames_for(scene)):
        p.stdin.write(film(fr, i).tobytes())
    p.stdin.close()
    p.wait()
    print("wrote", out, flush=True)


if __name__ == "__main__":
    if "--still" in sys.argv:
        for arg in sys.argv[sys.argv.index("--still") + 1:]:
            scene, t = arg.split(":")
            film = Film(1)
            for ft, fr in frames_for(scene):
                if ft >= float(t):
                    Image.fromarray(film(fr, 0)).save(HERE / "out" / f"still-{scene}-{t}.png")
                    break
        sys.exit()
    for s in (sys.argv[1:] or list(SHOTS)):
        render(s)
