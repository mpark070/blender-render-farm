"""Generate one still per (shot, seed) with SDXL base 1.0 (CreativeML Open RAIL++-M) on a CPU runner.
Usage: gen.py SPEC SHOT OUTDIR"""
import json, sys, time
from pathlib import Path
import torch
from diffusers import StableDiffusionXLPipeline

spec, shot, out = json.load(open(sys.argv[1])), sys.argv[2], Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
torch.set_num_threads(4)
pipe = StableDiffusionXLPipeline.from_pretrained("stabilityai/stable-diffusion-xl-base-1.0", torch_dtype=torch.float32)
w, h = spec["size"]
for seed in spec["seeds"]:
    t = time.time()
    img = pipe(prompt=spec["shots"][shot] + ", " + spec["style"], negative_prompt=spec["negative"], width=w, height=h,
               num_inference_steps=spec["steps"], guidance_scale=6.5, generator=torch.Generator().manual_seed(seed)).images[0]
    img.save(out / f"{shot}-{seed}.png")
    print(f"{shot}-{seed}: {time.time() - t:.0f} s", flush=True)
