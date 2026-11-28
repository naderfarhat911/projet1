#!/usr/bin/env python3
"""Helper run inside the XTTS-v2 virtualenv (coqui-tts + faster-whisper).

For every line, synthesise several takes with the cloned voice, transcribe each take with Whisper and keep the
one closest to the script (XTTS sometimes babbles or swallows words).

usage: python xtts_worker.py lines.json reference.wav outdir [takes]
"""
import difflib
import json
import os
import shutil
import subprocess
import sys

import numpy as np

os.environ.setdefault("COQUI_TOS_AGREED", "1")   # Coqui Public Model License: non-commercial use only
from TTS.api import TTS

lines, ref, outdir = json.load(open(sys.argv[1], encoding="utf-8")), sys.argv[2], sys.argv[3]
takes = int(sys.argv[4]) if len(sys.argv) > 4 else 3

tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2")
try:
    from faster_whisper import WhisperModel
    asr = WhisperModel(os.environ.get("WHISPER_MODEL", "small"), device="cpu", compute_type="int8")
except Exception as e:  # no ASR: keep the first take
    print("whisper unavailable:", e, flush=True)
    asr, takes = None, 1


def letters(t):
    return "".join(c for c in t if c.isalpha())


def score(path, text):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32)
    segs, _ = asr.transcribe(x, language="ar", beam_size=3)
    hyp = " ".join(s.text for s in segs)
    sim = difflib.SequenceMatcher(None, letters(text), letters(hyp), autojunk=False).ratio()
    cps = len(text) / max(0.5, len(x) / 16000)
    return sim - 0.02 * max(0, 5.5 - cps), hyp      # small penalty for very slow / padded takes


for ln in lines:
    best = (-1, None, "")
    for k in range(takes):
        p = os.path.join(outdir, f"{ln['id']}_take{k}.wav")
        tts.tts_to_file(text=ln["text"], speaker_wav=ref, language="ar", file_path=p,
                        speed=ln.get("speed", 1.0), temperature=0.7, repetition_penalty=5.0, top_p=0.85)
        if asr is None:
            best = (0, p, "")
            break
        s, hyp = score(p, ln.get("check", ln["text"]))
        print(f"  {ln['id']} take {k}: {s:.2f} | {hyp.strip()[:70]}", flush=True)
        if s > best[0]:
            best = (s, p, hyp)
    shutil.copy(best[1], os.path.join(outdir, ln["id"] + ".wav"))
    print("done", ln["id"], f"best={best[0]:.2f}", flush=True)
