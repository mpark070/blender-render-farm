"""Generate stills per (shot, seed) with SDXL base 1.0 (CreativeML Open RAIL++-M) on a CPU runner.
Optional "lightning": an SDXL-Lightning LoRA (ByteDance, openrail++) for few-step generation.
Usage: gen.py SPEC SHOT OUTDIR"""
import json, sys, time
from pathlib import Path
import torch
from diffusers import EulerDiscreteScheduler, StableDiffusionXLPipeline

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
for seed in spec["seeds"]:
    t = time.time()
    img = pipe(prompt=spec["shots"][shot] + ", " + spec["style"], negative_prompt=spec["negative"] if guidance else None,
               width=w, height=h, num_inference_steps=spec["steps"], guidance_scale=guidance,
               generator=torch.Generator().manual_seed(seed)).images[0]
    img.save(out / f"{shot}-{seed}.png")
    print(f"{shot}-{seed}: {time.time() - t:.0f} s", flush=True)
