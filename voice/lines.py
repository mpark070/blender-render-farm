"""Voice each line of a script with Chatterbox Turbo, cloning a fixed synthetic reference (refs/am_onyx.wav).

Usage: lines.py LINES.json OUTDIR [TEMPO]
Each line gets up to TAKES takes; Whisper transcribes each one and the take whose words best match the script
is kept (this is what catches slips like "away. Do a pit"). Kept takes are trimmed, sped up by TEMPO
(pitch kept) and written as OUTDIR/<id>.wav, with OUTDIR/index.json (text -> file) and report.txt.
"""
import difflib, json, re, subprocess, sys

import numpy as np
import soundfile as sf
import torch
from chatterbox.tts_turbo import ChatterboxTurboTTS
from faster_whisper import WhisperModel

TAKES = 4
src, outdir = sys.argv[1], sys.argv[2]
tempo = float(sys.argv[3]) if len(sys.argv) > 3 else 1.1
lines = json.load(open(src))
tts = ChatterboxTurboTTS.from_pretrained(device="cpu")
asr = WhisperModel("base.en", device="cpu", compute_type="int8")
words = lambda s: re.sub(r"[^a-z' ]", " ", s.lower().replace("-", " ")).split()


def score(wav, text):
    heard = " ".join(s.text for s in asr.transcribe(wav.astype("float32")[:: tts.sr // 16000] if tts.sr % 16000 == 0
                                                    else np.interp(np.arange(0, len(wav), tts.sr / 16000), np.arange(len(wav)), wav).astype("float32"))[0])
    heard = heard.replace("1665", "sixteen sixty five")
    return difflib.SequenceMatcher(None, words(text), words(heard)).ratio(), heard


index, report = {}, []
for lid, text, *must in lines:  # optional 3rd item: words that must be heard clearly, e.g. ["sway"]
    need = must[0] if must else []
    best = None
    for take in range(TAKES + 2 * bool(need)):
        torch.manual_seed(100 + take)
        wav = tts.generate(text, audio_prompt_path="voice/refs/am_onyx.wav", temperature=0.7).squeeze(0).numpy()
        s, heard = score(wav, text)
        s -= 0.15 * sum(w not in words(heard) for w in need)
        report.append(f"{lid} take {take}: {s:.3f} | {heard.strip()}")
        if best is None or s > best[0]:
            best = (s, wav, take)
        if s >= 0.97:
            break
    sf.write("tmp.wav", best[1], tts.sr)
    # trim edge silence, speed up without changing pitch, compress so the mix can reach -14 LUFS
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "tmp.wav", "-af",
                    f"silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse,atempo={tempo},acompressor=threshold=-24dB:ratio=4:attack=5:release=200:makeup=6,alimiter=limit=0.9",
                    f"{outdir}/{lid}.wav"], check=True)
    index[text] = f"{lid}.wav"
    report.append(f"{lid} KEPT take {best[2]} score {best[0]:.3f} {sf.info(f'{outdir}/{lid}.wav').duration:.2f}s")
    print(report[-1], flush=True)
json.dump(index, open(f"{outdir}/index.json", "w"), indent=1)
open(f"{outdir}/report.txt", "w").write("\n".join(report) + "\n")
