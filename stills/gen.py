"""Generate stills per (shot, seed) with SDXL base 1.0 (CreativeML Open RAIL++-M) on a CPU runner.
Optional "lightning": an SDXL-Lightning LoRA (ByteDance, openrail++) for few-step generation.
A shot listed in spec["init"] ({"image": path, "strength": 0..1}) is redrawn from that image (img2img), so it keeps
the framing of an earlier still.
Usage: gen.py SPEC SHOT OUTDIR"""
import json, sys, time
from pathlib import Path
import torch
from diffusers import EulerDiscreteScheduler, StableDiffusionXLImg2ImgPipeline, StableDiffusionXLPipeline
from PIL import Image

spec, shot, out = json.load(open(sys.argv[1])), sys.argv[2], Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
torch.set_num_threads(4)
pipe = StableDiffusionXLPipeline.from_pretrained("stabilityai/stable-diffusion-xl-base-1.0", torch_dtype=torch.float32)
guidance = 6.5
if spec.get("lightning"):
    from huggingface_hub import hf_hub_download
    pipe.load_lora_weights(hf_hub_download("ByteDance/SDXL-Lightning", spec["lightning"]))
    pipe.fuse_lora()
    pipe.scheduler = EulerDiscreteScheduler.from_config(pipe.scheduler.config, timestep_spacing="trailing")
    guidance = 0.0
w, h = spec["size"]
init = spec.get("init", {}).get(shot)
if init:
    pipe = StableDiffusionXLImg2ImgPipeline.from_pipe(pipe)
    extra = {"image": Image.open(Path(sys.argv[1]).parent / init["image"]).convert("RGB").resize((w, h)), "strength": init["strength"]}
    # img2img runs only strength * steps of the schedule, so ask for enough steps to keep the 8 the LoRA was made for
    steps = round(spec["steps"] / init["strength"])
else:
    extra, steps = {"width": w, "height": h}, spec["steps"]
for seed in spec["seeds"]:
    t = time.time()
    img = pipe(prompt=spec["shots"][shot] + ", " + spec["style"], negative_prompt=spec["negative"] if guidance else None,
               num_inference_steps=steps, guidance_scale=guidance, generator=torch.Generator().manual_seed(seed), **extra).images[0]
    img.save(out / f"{shot}-{seed}.png")
    print(f"{shot}-{seed}: {time.time() - t:.0f} s", flush=True)
