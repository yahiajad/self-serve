#!/usr/bin/env python3
"""Lay the sound cues over the silent render.

Usage: python3 mix.py silent.mp4 sfx.json fearless.mp3 out.mp4

sfx.json is the list render.mjs writes from window.SFX in video.html:
[[time_s, name, gain_db, optional_max_len_s], ...]. Each name is a wav in
the folder SFX_DIR points at (default: ./sfx). The sounds are library
files and are not part of this repo.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

video, cues_path, music, out = sys.argv[1:]
sfx_dir = Path(os.environ.get("SFX_DIR", Path(__file__).resolve().parent / "sfx"))
cues = json.loads(Path(cues_path).read_text())

inputs, chains, labels = ["-i", video], [], []
for i, (t, name, gain, *rest) in enumerate(cues):
    wav = sfx_dir / f"{name}.wav"
    if not wav.is_file():
        sys.exit(f"missing sound: {wav}")
    inputs += ["-i", str(wav)]
    trim = ""
    if rest:
        n = float(rest[0])
        trim = f"atrim=0:{n},afade=t=out:st={max(0.0, n - 0.08):.3f}:d=0.08,"
    ms = int(round(float(t) * 1000))
    tactile = name.startswith(("aff_key", "aff_typing", "kn_interface_click"))
    level = gain + (5 if tactile else -2)
    chains.append(
        f"[{i + 1}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
        f"{trim}afade=t=in:d=0.0015,treble=g=-4:f=4700,volume={level}dB,adelay={ms}|{ms}[s{i}]"
    )
    labels.append(f"[s{i}]")

# Trim the music to picture and fade the last phrase under the end card.
length = subprocess.run(
    ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
    capture_output=True, text=True, check=True,
).stdout.strip()
# The sung title at 48 seconds lands on the 16-second reveal.
inputs += ["-ss", "32", "-i", music]
bed = len(cues) + 1
chains.append(f"[{bed}:a]atrim=duration={length},volume=-9dB,afade=t=in:d=0.16,"
              f"afade=t=out:st={max(0, float(length)-1.2):.3f}:d=1.2[music]")
chains.append(f"{''.join(labels)}amix=inputs={len(cues)}:normalize=0,apad,asplit=2[fx][key]")
chains.append("[music][key]sidechaincompress=threshold=0.045:ratio=2:attack=4:release=100[ducked]")
mixed = ";".join(chains) + (
    ";[ducked][fx]amix=inputs=2:duration=first:normalize=0,"
    "alimiter=limit=0.89:level=0"
)

# Pass 1 measures the mix. Pass 2 applies one fixed gain, so the cues keep
# their relative levels (a one-pass loudnorm would pull them all level).
TARGET_I, MAX_TP = -18.0, -1.5
probe = subprocess.run(
    ["ffmpeg", "-hide_banner", "-nostats", *inputs, "-filter_complex",
     mixed + ",loudnorm=print_format=json[a]", "-map", "[a]", "-t", length, "-f", "null", "-"],
    capture_output=True, text=True, check=True,
).stderr
stats = json.loads(probe[probe.rindex("{"):probe.rindex("}") + 1])
gain = min(TARGET_I - float(stats["input_i"]), MAX_TP - float(stats["input_tp"]))

subprocess.run(
    ["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex",
     mixed + f",volume={gain:.2f}dB[a]",
     "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k",
     "-metadata", "comment=Music: Fearless Pt. II by Lost Sky feat. Chris Linton, provided by NoCopyrightSounds (https://ncs.io/Fearless2). Excerpt mixed and faded.",
     "-ar", "48000", "-t", length, "-movflags", "+faststart", out],
    check=True,
)
print(f"wrote {out} ({len(cues)} cues, measured {stats['input_i']} LUFS, gain {gain:+.1f} dB)")
