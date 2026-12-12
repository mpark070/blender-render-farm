"""Voice test: read voice/passage.txt with one free TTS engine on CPU, write <out>.wav. Usage: speak.py ENGINE OUT"""
import sys

import numpy as np
import soundfile as sf
import torch

engine, out = sys.argv[1], sys.argv[2]
text = open(sys.argv[3] if len(sys.argv) > 3 else "voice/passage.txt").read().strip()
torch.manual_seed(7)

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
else:
    sys.exit("unknown engine " + engine)
print("VOICE", engine, round(sf.info(out).duration, 1), "s")
