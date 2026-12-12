"""Voice test: read voice/passage.txt with one free TTS engine on CPU, write <out>.wav. Usage: speak.py ENGINE OUT"""
import sys

import numpy as np
import soundfile as sf
import torch

engine, out = sys.argv[1], sys.argv[2]
text = open(sys.argv[3] if len(sys.argv) > 3 else "voice/passage.txt").read().strip()
torch.manual_seed(7)
sents = [p.strip() for p in text.split("\n") if p.strip()]  # one breath per line, as written in passage.txt


def join(parts, sr, gap=0.45):  # documentary pacing: a clear breath between sentences
    g = np.zeros(int(sr * gap), dtype="float32")
    return np.concatenate([np.concatenate([np.asarray(p, dtype="float32"), g]) for p in parts])


if engine.startswith("kokoro"):  # the current voice: Kokoro bm_george (as the plague short uses)
    from kokoro import KPipeline
    pipe = KPipeline(lang_code="b")
    wav = np.concatenate([a for _, _, a in pipe(text, voice="bm_george")])
    sf.write(out, wav, 24000)
elif engine.startswith("chatterbox"):  # emotion exaggeration: 0.5 is neutral, higher is more dramatic
    from chatterbox.tts import ChatterboxTTS
    m = ChatterboxTTS.from_pretrained(device="cpu")
    ex = float(engine.split("-")[1]) / 10 if "-" in engine else 0.7
    parts = [m.generate(s, exaggeration=ex, cfg_weight=0.3).squeeze(0).numpy()
             for s in text.replace(". ", ".\n").split("\n") if s.strip()]  # sentence by sentence: steadier
    gap = np.zeros(int(m.sr * 0.25))
    sf.write(out, np.concatenate([np.concatenate([p, gap]) for p in parts]), m.sr)
elif engine.startswith("kref-"):  # a clean 10 s reference narrator for the cloning engines, not the passage itself
    from kokoro import KPipeline
    v = engine[5:]
    line = ("The records of that year survive in the parish registers. Page after page of names, "
            "written in a careful, tired hand, by men who knew they might be next.")
    wav = np.concatenate([a for _, _, a in KPipeline(lang_code=v[0])(line, voice=v, speed=0.9)])
    sf.write(out, wav, 24000)
elif engine == "dia":
    from dia.model import Dia
    m = Dia.from_pretrained("nari-labs/Dia-1.6B-0626", compute_dtype="float32", device=torch.device("cpu"))
    halves = [text[:text.index("A bell")], text[text.index("A bell"):]]  # Dia rushes long text: two takes
    wav = np.concatenate([m.generate("[S1] " + h, use_torch_compile=False, verbose=False) for h in halves])
    sf.write(out, wav, 44100)
elif engine == "zonos":  # speaker from the repo's own example clip, emotion weighted to sadness
    from zonos.conditioning import make_cond_dict
    from zonos.model import Zonos
    m = Zonos.from_pretrained("Zyphra/Zonos-v0.1-transformer", device="cpu")
    a, sr = sf.read("Zonos/assets/exampleaudio.mp3", always_2d=True)  # soundfile: torchaudio.load now wants torchcodec
    w = torch.from_numpy(a.T.astype("float32"))
    spk = m.make_speaker_embedding(w, sr)
    emo = [0.05, 0.6, 0.05, 0.1, 0.05, 0.05, 0.05, 0.05]  # happy, sad, disgust, fear, surprise, anger, other, neutral
    outs = []
    for s in [p for p in text.replace(". ", ".\n").split("\n") if p.strip()]:
        c = m.prepare_conditioning(make_cond_dict(text=s, speaker=spk, language="en-us", emotion=emo))
        outs.append(m.autoencoder.decode(m.generate(c)).cpu()[0, 0].numpy())
    sf.write(out, np.concatenate(outs), m.autoencoder.sampling_rate)
elif engine.startswith("parler-"):  # voice designed in words; a named speaker keeps it steady across sentences
    from parler_tts import ParlerTTSForConditionalGeneration
    from transformers import AutoTokenizer
    name = engine.split("-")[1].capitalize()
    m = ParlerTTSForConditionalGeneration.from_pretrained("parler-tts/parler-tts-large-v1", attn_implementation="eager")  # sdpa gave pure noise twice
    tok = AutoTokenizer.from_pretrained("parler-tts/parler-tts-large-v1")
    desc = tok(f"{name}'s voice is deep and low-pitched. He narrates a dark history documentary slowly, "
               "with quiet sorrow and gravity, letting each line land. The recording is very clear and close-sounding, in a quiet room.",
               return_tensors="pt").input_ids
    parts = []
    for s in sents:
        torch.manual_seed(7)
        parts.append(m.generate(input_ids=desc, prompt_input_ids=tok(s, return_tensors="pt").input_ids).cpu().numpy().squeeze())
    sf.write(out, join(parts, m.config.sampling_rate), m.config.sampling_rate)
elif engine == "cbref":  # Chatterbox cloning ref.wav (a synthetic narrator, no real person's voice)
    from chatterbox.tts import ChatterboxTTS
    m = ChatterboxTTS.from_pretrained(device="cpu")
    parts = [m.generate(s, audio_prompt_path="ref.wav", exaggeration=0.6, cfg_weight=0.35).squeeze(0).numpy() for s in sents]
    sf.write(out, join(parts, m.sr), m.sr)
elif engine == "turbo":  # Chatterbox Turbo (MIT, Dec 2025) cloning ref.wav
    from chatterbox.tts_turbo import ChatterboxTurboTTS
    m = ChatterboxTurboTTS.from_pretrained(device="cpu")
    parts = [m.generate(s, audio_prompt_path="ref.wav", temperature=0.7).squeeze(0).numpy() for s in sents]
    sf.write(out, join(parts, m.sr), m.sr)
elif engine == "oute":  # OuteTTS 1.0 0.6B (Apache-2.0) cloning ref.wav
    import outetts
    i = outetts.Interface(config=outetts.ModelConfig.auto_config(
        model=outetts.Models.VERSION_1_0_SIZE_0_6B, backend=outetts.Backend.HF))
    spk = i.create_speaker("ref.wav")
    parts = []
    for n, s in enumerate(sents):
        i.generate(config=outetts.GenerationConfig(text=s, speaker=spk, sampler_config=outetts.SamplerConfig(temperature=0.4))).save(f"o{n}.wav")
        a, sr = sf.read(f"o{n}.wav", dtype="float32")
        parts.append(a)
    sf.write(out, join(parts, sr), sr)
else:
    sys.exit("unknown engine " + engine)
print("VOICE", engine, round(sf.info(out).duration, 1), "s")
