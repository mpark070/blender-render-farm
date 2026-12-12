# Narration mastering: trim rumble and hiss, gentle compression, a touch of small-room air, -16 LUFS for phones.
ffmpeg -loglevel error -y -i "$1" -af "highpass=f=70,lowpass=f=13000,acompressor=threshold=-22dB:ratio=3:attack=8:release=250,aecho=0.85:0.6:35|60:0.10|0.06,loudnorm=I=-16:TP=-1.5" -ar 44100 -b:a 160k "$2"
