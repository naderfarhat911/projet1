#!/usr/bin/env python3
"""
Oumayma Schumacher - comic video in Tunisian dialect.

Pipeline:
  1. probe     : inspect the source video with ffprobe (size, fps, duration, rotation)
  2. analyse   : detect the face / mouth region with OpenCV (sampled frames)
  3. voice     : Tunisian voice, one take per line (ElevenLabs v3 > Edge TTS ar-TN > your own recording)
  4. fit       : fit the video length to the voice (trim, slight slow-down, or forward/backward loop)
  5. lipsync   : MuseTalk > LatentSync > Wav2Lip (optional, needs a GPU and the model weights)
  6. edit      : comic zoom on the coffee line, discreet sound effects ducked under the voice,
                 Arabic subtitles (right to left) burned in + .srt file
  7. verify    : check audio/video durations and offsets of the final MP4

Usage examples:
  python generate_video.py --input 1000020128.mp4
  python generate_video.py --input 1000020128.mp4 --tts edge --lipsync none
  python generate_video.py --input 1000020128.mp4 --voice-file ma_voix.wav
  python generate_video.py --input 1000020128.mp4 --short
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

SR = 44100
ROOT = Path(__file__).resolve().parent

# --------------------------------------------------------------------------------------
# Dialogue. "tags" are ElevenLabs v3 audio tags; "edge" are rate/pitch for Edge TTS;
# "pause" is the silence inserted AFTER the line (seconds).
# --------------------------------------------------------------------------------------
DIALOGUE = [
    dict(id="intro", text="عسلامة، معاكم أميمة شوماخر!", say="عسلامة، معاكم أميمة شوماكر!",
         tags="[excited] [confident]", edge=("+8%", "+6Hz"), speed=1.05, pause=0.45, mood="intro"),
    dict(id="permis", text="مازاللي جمعة باش نعدّي البيرمي.",
         tags="[cheerful]", edge=("+5%", "+4Hz"), pause=0.40, mood="happy"),
    dict(id="stress1", text="حاصيلو، ما نحكيلكمش كيفاش مسترسية!",
         tags="[nervous laugh]", edge=("+6%", "+2Hz"), pause=0.45, mood="stress"),
    dict(id="stress2", text="زعمة نجم نعدّي مريقلة؟ زعمة اليوم نسلكها؟",
         tags="[anxious] [hesitant]", edge=("+0%", "+0Hz"), pause=0.50, mood="stress"),
    dict(id="moniteur", text="يلزمني ما نغلطش، خاطر كان نغلط، توّا سيي مصطفى يقولّي:",
         tags="[stressed] [fast]", edge=("+10%", "-2Hz"), speed=1.12, pause=0.60, mood="stress"),
    dict(id="imitation", text="صباح و الرباح يا أميمة! شنوة؟ مازلنا راقدين اليوم؟ تعبانين؟ تحبّوني نهبط نجيبلِكم قهوة؟",
         tags="[sarcastic] [mocking a deep male voice] [slowly]", edge=("-6%", "-28Hz"), speed=0.92, pitch=-4, pause=0.70,
         mood="coffee", coffee_from="تحبّوني"),
    dict(id="final", text="ياخي أنا باش نعدّي البيرمي وإلا باش نحلّ قهوة؟!",
         tags="[exasperated] [sighs]", edge=("+4%", "+3Hz"), pause=0.40, mood="final"),
]

SHORT_IDS = ["intro", "permis", "moniteur", "imitation", "final"]
SHORT_OVERRIDES = {
    "imitation": "صباح و الرباح يا أميمة! مازلنا راقدين؟ تحبّوني نجيبلِكم قهوة؟",
}


# --------------------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------------------
def log(msg):
    print(f"[oumayma] {msg}", flush=True)


def run(cmd, **kw):
    log("$ " + " ".join(str(c) for c in cmd)[:300])
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def ffprobe_json(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                         check=True, capture_output=True, text=True).stdout
    return json.loads(out)


def media_duration(path):
    return float(ffprobe_json(path)["format"]["duration"])


def write_wav(path, x, sr=SR):
    x = np.clip(x, -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((x * 32767).astype(np.int16).tobytes())


def read_wav_mono(path):
    """Decode any audio file to mono float32 at SR through ffmpeg."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def char_frac(text, word):
    """Position (0..1) of `word` inside `text`, by characters (used to place effects inside a line)."""
    i = text.find(word)
    return 0.0 if i < 0 else i / max(1, len(text))


# --------------------------------------------------------------------------------------
# 1. probe
# --------------------------------------------------------------------------------------
def probe(video):
    info = ffprobe_json(video)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    num, den = (v.get("avg_frame_rate") or v.get("r_frame_rate") or "30/1").split("/")
    fps = float(num) / float(den or 1) if float(num) else 30.0
    rot = 0
    for sd in v.get("side_data_list", []) or []:
        if "rotation" in sd:
            rot = int(sd["rotation"])
    rot = rot or int(v.get("tags", {}).get("rotate", 0) or 0)
    w, h = int(v["width"]), int(v["height"])
    if abs(rot) in (90, 270):
        w, h = h, w
    res = dict(width=w, height=h, fps=round(fps, 3), duration=float(info["format"]["duration"]),
               rotation=rot, codec=v.get("codec_name"),
               has_audio=any(s["codec_type"] == "audio" for s in info["streams"]))
    log(f"video: {res}")
    return res


# --------------------------------------------------------------------------------------
# 2. face / mouth analysis
# --------------------------------------------------------------------------------------
def analyse_face(video, samples=40):
    import cv2
    cap = cv2.VideoCapture(str(video))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    casc = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    prof = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_profileface.xml")
    boxes, mouth_crops = [], []
    for k in range(samples):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(k * n / samples))
        ok, fr = cap.read()
        if not ok:
            continue
        H, W = fr.shape[:2]
        g = cv2.equalizeHist(cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY))
        mins = (max(40, W // 12), max(40, W // 12))
        f = casc.detectMultiScale(g, 1.1, 5, minSize=mins)
        if len(f) == 0:
            f = prof.detectMultiScale(g, 1.1, 5, minSize=mins)
        if len(f) == 0:
            continue
        x, y, w, h = max(f, key=lambda b: b[2] * b[3])
        boxes.append((x / W, y / H, w / W, h / H))
        m = g[y + int(0.65 * h): y + h, x + int(0.25 * w): x + int(0.75 * w)]
        if m.size:
            mouth_crops.append(cv2.resize(m, (48, 24)).astype(np.float32))
    cap.release()
    res = dict(face_ratio=len(boxes) / samples, mouth_motion=None, center=(0.5, 0.4))
    if boxes:
        b = np.median(np.array(boxes), axis=0)
        res["center"] = (float(b[0] + b[2] / 2), float(b[1] + b[3] / 2))
        res["face_box"] = [round(float(v), 3) for v in b]
    if len(mouth_crops) > 2:
        diffs = [np.mean(np.abs(a - b)) for a, b in zip(mouth_crops, mouth_crops[1:])]
        res["mouth_motion"] = round(float(np.mean(diffs)), 2)
    log(f"face analysis: {res}")
    if res["face_ratio"] < 0.3:
        log("WARNING: face rarely detected - lip-sync quality will be poor or fail.")
    return res


# --------------------------------------------------------------------------------------
# 3. voice
# --------------------------------------------------------------------------------------
EL_API = "https://api.elevenlabs.io"
_EL_VOICE = None


def _el_headers():
    # With a cloud "network secret" the proxy injects the real key: any placeholder value works then.
    return {"xi-api-key": os.environ.get("ELEVENLABS_API_KEY") or "injected-by-proxy",
            "Content-Type": "application/json"}


def elevenlabs_voice():
    """ELEVENLABS_VOICE_ID if set, otherwise pick a young female Tunisian voice from the shared Voice Library."""
    global _EL_VOICE
    import requests
    if _EL_VOICE:
        return _EL_VOICE
    if os.environ.get("ELEVENLABS_VOICE_ID"):
        _EL_VOICE = os.environ["ELEVENLABS_VOICE_ID"]
        return _EL_VOICE
    found = []
    for params in ({"language": "ar", "accent": "tunisian", "gender": "female"},
                   {"search": "tunisian", "gender": "female"},
                   {"search": "tunisienne", "gender": "female"},
                   {"language": "ar", "search": "maghreb", "gender": "female"}):
        r = requests.get(f"{EL_API}/v1/shared-voices", headers=_el_headers(),
                         params=dict(params, page_size=30), timeout=60)
        if r.status_code != 200:
            raise RuntimeError(f"ElevenLabs voice search HTTP {r.status_code}: {r.text[:200]}")
        found = r.json().get("voices", [])
        if found:
            break
    if not found:
        raise RuntimeError("no Tunisian female voice found in the Voice Library - set ELEVENLABS_VOICE_ID")
    young = [v for v in found if (v.get("age") or "") in ("young", "middle_aged", "")] or found
    v = max(young, key=lambda v: (v.get("cloned_by_count") or 0) + (v.get("usage_character_count_1y") or 0) / 1e5)
    log(f"ElevenLabs voice: {v.get('name')} (accent={v.get('accent')}, age={v.get('age')}) id={v['voice_id']}")
    r = requests.post(f"{EL_API}/v1/voices/add/{v['public_owner_id']}/{v['voice_id']}", headers=_el_headers(),
                      json={"new_name": f"Oumayma - {v.get('name')}"[:40]}, timeout=60)
    if r.status_code == 200:
        _EL_VOICE = r.json().get("voice_id", v["voice_id"])
    else:
        log(f"could not add voice to library (HTTP {r.status_code}), trying it directly")
        _EL_VOICE = v["voice_id"]
    return _EL_VOICE


def tts_elevenlabs(line, out_mp3):
    import requests
    voice = elevenlabs_voice()
    model = os.environ.get("ELEVENLABS_MODEL", "eleven_v3")
    v3 = model == "eleven_v3"
    text = f"{line['tags']} {line['text']}" if v3 else line["text"]
    if v3:   # v3 only accepts 0.0 (creative), 0.5 (natural), 1.0 (robust)
        settings = {"stability": 0.0 if line["mood"] in ("coffee", "final", "intro") else 0.5}
    else:
        settings = {"stability": 0.3, "similarity_boost": 0.8, "style": 0.6}
    r = requests.post(f"{EL_API}/v1/text-to-speech/{voice}?output_format=mp3_44100_128",
                      headers=_el_headers(), json={"text": text, "model_id": model, "voice_settings": settings},
                      timeout=180)
    if r.status_code != 200:
        raise RuntimeError(f"ElevenLabs HTTP {r.status_code}: {r.text[:300]}")
    Path(out_mp3).write_bytes(r.content)


def tts_edge(line, out_mp3):
    import asyncio
    import edge_tts
    voice = os.environ.get("EDGE_VOICE", "ar-TN-ReemNeural")
    rate, pitch = line["edge"]
    kw = {}
    proxy = os.environ.get("EDGE_PROXY") or os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    if proxy:
        kw["proxy"] = proxy

    async def go():
        await edge_tts.Communicate(line["text"], voice, rate=rate, pitch=pitch, **kw).save(str(out_mp3))
    asyncio.run(go())
    if not Path(out_mp3).exists() or Path(out_mp3).stat().st_size == 0:
        raise RuntimeError("Edge TTS produced no audio")


_XTTS_DIR = None


def xtts_prepare(lines, workdir, ref):
    """Run the XTTS-v2 worker (its own virtualenv: XTTS_PYTHON) once for all lines."""
    global _XTTS_DIR
    py = os.environ.get("XTTS_PYTHON")
    if not py or not Path(py).exists():
        raise RuntimeError("XTTS_PYTHON (python of the coqui-tts virtualenv) not set")
    _XTTS_DIR = Path(workdir) / "xtts"
    _XTTS_DIR.mkdir(exist_ok=True)
    js = Path(workdir) / "xtts_lines.json"
    js.write_text(json.dumps([{"id": l["id"], "text": l.get("say", l["text"]), "speed": l.get("speed", 1.0)} for l in lines],
                             ensure_ascii=False), encoding="utf-8")
    run([py, ROOT / "xtts_worker.py", js, ref, _XTTS_DIR])


def tts_xtts(line, out_wav):
    src = _XTTS_DIR / f"{line['id']}.wav"
    semis = line.get("pitch", 0)
    af = "anull" if not semis else f"rubberband=pitch={2 ** (semis / 12):.5f}:formant=preserved"
    run(["ffmpeg", "-y", "-v", "error", "-i", src, "-af", af, out_wav])


def voice_reference(video, workdir):
    """Clean voice sample taken from the source video's own audio track (used to clone the voice)."""
    ref = Path(workdir) / "voice_ref.wav"
    run(["ffmpeg", "-y", "-v", "error", "-i", video, "-vn", "-ac", "1", "-ar", "24000",
         "-af", "highpass=f=90,lowpass=f=8000,afftdn=nf=-25,loudnorm=I=-18", "-t", "12", ref])
    return ref


def compress_pauses(x, max_pause=0.28, rel=0.12):
    """Shorten silences inside a line (XTTS tends to leave long gaps)."""
    win = int(0.02 * SR)
    n = len(x) // win
    e = np.sqrt((x[:n * win].reshape(n, win) ** 2).mean(1))
    thr = rel * np.percentile(e, 95)
    keep, run_len = [], 0
    for i in range(n):
        run_len = run_len + 1 if e[i] < thr else 0
        if run_len * 0.02 <= max_pause:
            keep.append(x[i * win:(i + 1) * win])
    return np.concatenate(keep) if keep else x


def natural_pace(x, text, workdir, name, target_cps=10.5, max_tempo=1.45):
    """Speed up a slow line to a natural speaking rate (pitch preserved)."""
    cps = len(text) / (len(x) / SR)
    if cps >= target_cps * 0.92:
        return x
    tempo = min(max_tempo, target_cps / cps)
    a, b = Path(workdir) / f"pace_{name}_in.wav", Path(workdir) / f"pace_{name}_out.wav"
    write_wav(a, x)
    run(["ffmpeg", "-y", "-v", "error", "-i", a, "-af", f"rubberband=tempo={tempo:.3f}", b])
    return read_wav_mono(b)


def trim_silence(x, thr=0.01, pad=0.05):
    idx = np.where(np.abs(x) > thr)[0]
    if len(idx) == 0:
        return x
    a = max(0, idx[0] - int(pad * SR))
    b = min(len(x), idx[-1] + int(pad * SR))
    return x[a:b]


def build_voice(lines, mode, workdir, voice_file=None, ref=None):
    """Returns (voice signal, list of (start, end) per line)."""
    if voice_file:
        return voice_from_recording(lines, voice_file)
    engines = {"elevenlabs": [tts_elevenlabs], "edge": [tts_edge], "xtts": [tts_xtts],
               "auto": [tts_elevenlabs, tts_xtts, tts_edge]}[mode]
    if tts_xtts in engines:
        try:
            xtts_prepare(lines, workdir, ref)
        except Exception as e:
            log(f"XTTS unavailable: {e}")
            engines = [e2 for e2 in engines if e2 is not tts_xtts]
    last_err = None
    for eng in engines:
        try:
            parts, spans, t = [], [], 0.25
            parts.append(np.zeros(int(0.25 * SR), np.float32))
            for ln in lines:
                mp3 = Path(workdir) / f"tts_{ln['id']}.{'wav' if eng is tts_xtts else 'mp3'}"
                eng(ln, mp3)
                seg = trim_silence(read_wav_mono(mp3))
                if eng is tts_xtts:
                    seg = natural_pace(compress_pauses(seg), ln["text"], workdir, ln["id"])
                parts.append(seg)
                spans.append((t, t + len(seg) / SR))
                t += len(seg) / SR + ln["pause"]
                parts.append(np.zeros(int(ln["pause"] * SR), np.float32))
            log(f"voice generated with {eng.__name__}")
            return np.concatenate(parts), spans
        except Exception as e:  # try next engine
            last_err = e
            log(f"{eng.__name__} failed: {e}")
    raise RuntimeError(f"No TTS engine worked. Last error: {last_err}. "
                       "Provide ELEVENLABS_API_KEY or record the voice and pass --voice-file.")


def voice_from_recording(lines, path):
    """Own recording: split on silences when the count matches, else proportional to characters."""
    x = read_wav_mono(path)
    total = len(x) / SR
    win = int(0.02 * SR)
    env = np.convolve(np.abs(x), np.ones(win) / win, mode="same")
    speech = env > max(0.008, 0.08 * np.percentile(env, 95))
    # speech regions
    regions, inside, s0 = [], False, 0
    for i in range(0, len(speech), win):
        if speech[i] and not inside:
            inside, s0 = True, i
        elif not speech[i] and inside:
            inside = False
            regions.append([s0 / SR, i / SR])
    if inside:
        regions.append([s0 / SR, total])
    merged = []
    for r in regions:  # merge regions separated by < 0.3 s
        if merged and r[0] - merged[-1][1] < 0.3:
            merged[-1][1] = r[1]
        else:
            merged.append(r)
    if len(merged) == len(lines):
        spans = [tuple(r) for r in merged]
        log("recording split on silences (one block per line)")
    else:
        a = merged[0][0] if merged else 0
        b = merged[-1][1] if merged else total
        w = np.array([len(l["text"]) for l in lines], float)
        cut = a + np.concatenate([[0], np.cumsum(w)]) / w.sum() * (b - a)
        spans = list(zip(cut[:-1], cut[1:]))
        log(f"recording: {len(merged)} blocks for {len(lines)} lines -> proportional timing")
    return x, spans


# --------------------------------------------------------------------------------------
# 4. fit video length to the voice
# --------------------------------------------------------------------------------------
def fit_video(src, info, target, out):
    V = info["duration"]
    base = ["ffmpeg", "-y", "-v", "error", "-i", src, "-an"]
    enc = ["-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p"]
    if V >= target:
        log(f"video {V:.2f}s >= voice {target:.2f}s: trim")
        run(base + ["-t", f"{target:.3f}"] + enc + [out])
    elif target / V <= 1.15:
        f = target / V
        log(f"slight slow-down x{f:.3f}")
        run(base + ["-vf", f"setpts={f:.5f}*PTS", "-t", f"{target:.3f}"] + enc + [out])
    else:
        # forward + backward loop (less visible than a hard jump cut)
        reps = math.ceil(target / (2 * V)) + 1
        log(f"video too short ({V:.2f}s for {target:.2f}s): forward/backward loop x{reps}")
        fc = "[0:v]split[a][b];[b]reverse[r];[a][r]concat=n=2:v=1:a=0[p];[p]loop=loop=%d:size=32767:start=0[v]" % (reps - 1)
        run(base + ["-filter_complex", fc, "-map", "[v]", "-t", f"{target:.3f}"] + enc + [out])
        log("WARNING: looped video - consider --short or a longer clip for a more natural result.")


def detect_overlay(video, samples=40):
    """Mask of a static burned-in overlay (speech bubble, sticker) in the top third of the frame."""
    import cv2
    cap = cv2.VideoCapture(str(video))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    fr = []
    for k in range(samples):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(k * n * 0.8 / samples))   # skip a possible fade-out
        ok, f = cap.read()
        if ok:
            fr.append(f.astype(np.float32))
    cap.release()
    fr = np.array(fr)
    std = fr.std(0).mean(2)
    gray = cv2.cvtColor(np.median(fr, 0).astype(np.uint8), cv2.COLOR_BGR2GRAY)
    H, W = gray.shape
    m = ((std < 12) & ((gray > 215) | (gray < 70))).astype(np.uint8) * 255
    m[int(0.35 * H):] = 0
    cnt, lab, st, _ = cv2.connectedComponentsWithStats(m)
    if cnt < 2:
        return None
    main = max(range(1, cnt), key=lambda i: st[i, 4])
    if st[main, 4] < 0.01 * H * W:
        return None
    x, y, w, h = st[main, :4]
    pad = int(0.08 * W)
    mask = np.zeros_like(m)
    for i in range(1, cnt):
        a, b, c, d, area = st[i]
        if area > 15 and a >= x - pad and a + c <= x + w + pad and b >= y - pad and b + d <= y + h + pad:
            pts = np.column_stack(np.where(lab == i))[:, ::-1]
            cv2.fillPoly(mask, [cv2.convexHull(pts)], 255)
    mask = cv2.dilate(mask, np.ones((15, 15), np.uint8))
    log(f"overlay detected at x={x} y={y} w={w} h={h} - it will be removed")
    return mask


def remove_overlay(src, info, mask, out):
    """Inpaint the overlay on every frame (OpenCV Telea, soft edges)."""
    import cv2
    W, H = info["width"], info["height"]
    cap = cv2.VideoCapture(str(src))
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                           "-r", str(info["fps"]), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "16",
                           "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
    small = cv2.resize(mask, (W // 2, H // 2))
    soft = (cv2.GaussianBlur(mask, (21, 21), 0) / 255.0)[..., None]
    while True:
        ok, f = cap.read()
        if not ok:
            break
        r = cv2.inpaint(cv2.resize(f, (W // 2, H // 2)), small, 9, cv2.INPAINT_TELEA)
        r = cv2.resize(r, (W, H), interpolation=cv2.INTER_CUBIC)
        ff.stdin.write((f * (1 - soft) + r * soft).astype(np.uint8).tobytes())
    cap.release()
    ff.stdin.close()
    ff.wait()


BROLL_SHOTS = [  # (focus x, focus y, zoom start, zoom end) on the cut-away photo
    (0.12, 0.55, 1.6, 2.1),   # passenger gripping the seat
    (0.90, 0.33, 2.0, 2.7),   # rear-view mirror
    (0.70, 0.37, 1.5, 2.0),   # road signs
    (0.60, 0.48, 1.3, 1.6),   # hands on the wheel
]


def fit_video_broll(src, info, target, image, out, work):
    """Short clip + photo: clip slightly slowed, cut into chunks, with Ken-Burns shots of the photo in between."""
    W, H, fps = info["width"], info["height"], info["fps"]
    speed = 0.9
    vlen = info["duration"] / speed
    rest = target - vlen
    k = min(len(BROLL_SHOTS), max(1, math.ceil(rest / 4.5)))
    shot = rest / k
    chunk = info["duration"] / (k + 1)
    log(f"clip {info['duration']:.1f}s for {target:.1f}s: {k + 1} clip parts + {k} photo shots of {shot:.1f}s")
    parts = []
    enc = ["-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", "-r", str(fps)]
    for i in range(k + 1):
        p = Path(work) / f"part_v{i}.mp4"
        run(["ffmpeg", "-y", "-v", "error", "-ss", f"{i * chunk:.3f}", "-t", f"{chunk:.3f}", "-i", src, "-an",
             "-vf", f"setpts={1 / speed:.4f}*PTS,scale={W}:{H},setsar=1"] + enc + [p])
        parts.append(p)
        if i < k:
            fx, fy, z0, z1 = BROLL_SHOTS[i]
            nf = int(round(shot * fps))
            z = f"{z0}+({z1}-{z0})*on/{nf}"
            vf = (f"scale={2 * W}:{2 * H}:force_original_aspect_ratio=increase,crop={2 * W}:{2 * H},"
                  f"zoompan=z='{z}':x='max(0,min(iw-iw/zoom,{fx}*iw-iw/zoom/2))':"
                  f"y='max(0,min(ih-ih/zoom,{fy}*ih-ih/zoom/2))':d={nf}:s={W}x{H}:fps={fps},setsar=1")
            p = Path(work) / f"part_p{i}.mp4"
            run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", image, "-vf", vf, "-frames:v", str(nf)] + enc + [p])
            parts.append(p)
    lst = Path(work) / "parts.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in parts))
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-t", f"{target:.3f}"] + enc + [out])


# --------------------------------------------------------------------------------------
# 5. lip-sync backends
# --------------------------------------------------------------------------------------
def has_cuda():
    try:
        import torch
        return torch.cuda.is_available()
    except Exception:
        return False


def lipsync_musetalk(video, audio, out, work):
    d = os.environ.get("MUSETALK_DIR")
    if not d or not Path(d).exists():
        raise RuntimeError("MUSETALK_DIR not set / not found")
    cfg = Path(work) / "musetalk.yaml"
    cfg.write_text(f"task_0:\n  video_path: \"{Path(video).resolve()}\"\n  audio_path: \"{Path(audio).resolve()}\"\n  bbox_shift: 0\n")
    res = Path(work) / "musetalk_out"
    run([sys.executable, "-m", "scripts.inference", "--inference_config", cfg, "--result_dir", res,
         "--unet_model_path", "models/musetalkV15/unet.pth", "--unet_config", "models/musetalkV15/musetalk.json",
         "--version", "v15"], cwd=d)
    mp4s = sorted(res.rglob("*.mp4"), key=lambda p: p.stat().st_mtime)
    if not mp4s:
        raise RuntimeError("MuseTalk produced no file")
    shutil.copy(mp4s[-1], out)


def lipsync_latentsync(video, audio, out, work):
    d = os.environ.get("LATENTSYNC_DIR")
    if not d or not Path(d).exists():
        raise RuntimeError("LATENTSYNC_DIR not set / not found")
    run([sys.executable, "-m", "scripts.inference",
         "--unet_config_path", os.environ.get("LATENTSYNC_CONFIG", "configs/unet/stage2_512.yaml"),
         "--inference_ckpt_path", "checkpoints/latentsync_unet.pt",
         "--inference_steps", "20", "--guidance_scale", "1.5",
         "--video_path", Path(video).resolve(), "--audio_path", Path(audio).resolve(),
         "--video_out_path", Path(out).resolve()], cwd=d)


def lipsync_wav2lip(video, audio, out, work):
    if os.environ.get("ALLOW_WAV2LIP") != "1":
        raise RuntimeError("Wav2Lip disabled (non-commercial licence): set ALLOW_WAV2LIP=1 if your use allows it")
    d = os.environ.get("WAV2LIP_DIR")
    ck = os.environ.get("WAV2LIP_CHECKPOINT", "checkpoints/wav2lip_gan.pth")
    if not d or not Path(d).exists():
        raise RuntimeError("WAV2LIP_DIR not set / not found")
    run([sys.executable, "inference.py", "--checkpoint_path", ck, "--face", Path(video).resolve(),
         "--audio", Path(audio).resolve(), "--outfile", Path(out).resolve(), "--pads", "0", "15", "0", "0"], cwd=d)


def lipsync(video, audio, out, work, choice):
    order = {"auto": [lipsync_musetalk, lipsync_latentsync, lipsync_wav2lip],
             "musetalk": [lipsync_musetalk], "latentsync": [lipsync_latentsync],
             "wav2lip": [lipsync_wav2lip], "none": []}[choice]
    if order and not has_cuda():
        log("WARNING: no CUDA GPU - MuseTalk/LatentSync on CPU are very slow (hours) or unsupported.")
    for fn in order:
        try:
            fn(video, audio, out, work)
            if Path(out).exists():
                log(f"lip-sync OK with {fn.__name__}")
                return fn.__name__.replace("lipsync_", "")
        except Exception as e:
            log(f"{fn.__name__} failed: {e}")
    shutil.copy(video, out)
    log("NO LIP-SYNC applied: the original mouth movements are kept.")
    return None


# --------------------------------------------------------------------------------------
# 6. sound effects (synthesised, no external assets)
# --------------------------------------------------------------------------------------
def sfx_race(d=1.6):
    t = np.arange(int(d * SR)) / SR
    f = 70 + 230 * (t / d) ** 0.7 - 60 * np.clip((t - 1.1) / 0.5, 0, 1)      # rev up then shift
    ph = 2 * np.pi * np.cumsum(f) / SR
    saw = 2 * (ph / (2 * np.pi) % 1) - 1
    x = 0.6 * saw + 0.3 * np.sin(2 * ph) + 0.08 * np.random.default_rng(1).standard_normal(len(t))
    x = np.convolve(x, np.ones(12) / 12, mode="same")
    env = np.minimum(1, t / 0.15) * np.minimum(1, (d - t) / 0.4)
    pan = 0.5 + 0.5 * (t / d)                                                    # pass-by swell
    return 0.5 * x * env * pan


def sfx_suspense(d):
    t = np.arange(int(d * SR)) / SR
    drone = 0.5 * np.sin(2 * np.pi * 55 * t) + 0.25 * np.sin(2 * np.pi * 82.4 * t + 0.5 * np.sin(2 * np.pi * 0.3 * t))
    beat = np.zeros_like(t)
    for s in np.arange(0.2, d, 0.85):                                            # heartbeat lub-dub
        for off, a in ((0, 1.0), (0.22, 0.7)):
            k = t - s - off
            m = (k >= 0) & (k < 0.18)
            beat[m] += a * np.sin(2 * np.pi * 48 * k[m]) * np.exp(-18 * k[m])
    env = np.minimum(1, t / 1.0) * np.minimum(1, (d - t) / 0.8)
    return 0.35 * (drone * 0.5 + beat) * env


def sfx_coffee():
    d1 = 0.55
    t = np.arange(int(d1 * SR)) / SR
    whistle = np.sin(2 * np.pi * np.cumsum(500 + 900 * (t / d1) ** 2) / SR) * np.minimum(1, (d1 - t) / 0.05)
    d2 = 0.6
    u = np.arange(int(d2 * SR)) / SR
    boing = np.sin(2 * np.pi * (220 * u - 60 * u * u) + 5 * np.sin(2 * np.pi * 14 * u)) * np.exp(-5 * u)
    return 0.4 * np.concatenate([whistle * 0.6, boing])


def sfx_sigh_sting(d=0.5):
    t = np.arange(int(d * SR)) / SR
    return 0.3 * np.sin(2 * np.pi * (330 - 160 * t / d) * t) * np.exp(-3 * t)


def build_sfx(lines, spans, total):
    x = np.zeros(int(total * SR) + SR, np.float32)

    def add(sig, at):
        i = max(0, int(at * SR))
        n = min(len(sig), len(x) - i)
        if n > 0:
            x[i:i + n] += sig[:n]

    byid = {l["id"]: (l, s) for l, s in zip(lines, spans)}
    if "intro" in byid:
        l, (a, b) = byid["intro"]
        add(sfx_race(), a + char_frac(l["text"], "أميمة") * (b - a) - 0.2)
    stress = [s for l, s in zip(lines, spans) if l["mood"] == "stress"]
    if stress:
        a, b = stress[0][0], stress[-1][1] + 0.3
        add(sfx_suspense(b - a), a)
    if "imitation" in byid:
        l, (a, b) = byid["imitation"]
        add(sfx_coffee(), b - 0.15)
    if "final" in byid:
        l, (a, b) = byid["final"]
        add(sfx_sigh_sting(), b + 0.05)
    return x[:int(total * SR)]


# --------------------------------------------------------------------------------------
# 6b. subtitles
# --------------------------------------------------------------------------------------
def srt_time(s):
    ms = int(round(s * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def split_cues(text, a, b, max_chars=38):
    """Split long lines on punctuation; timings proportional to characters."""
    pieces, cur = [], ""
    for tok in text.replace("؟", "؟|").replace("!", "!|").replace("،", "،|").split("|"):
        tok = tok.strip()
        if not tok:
            continue
        if not any(ch.isalpha() for ch in tok):      # lone punctuation ("!") sticks to the previous piece
            if cur:
                cur += tok
            elif pieces:
                pieces[-1] += tok
            continue
        if cur and len(cur) + len(tok) + 1 > max_chars:
            pieces.append(cur)
            cur = tok
        else:
            cur = (cur + " " + tok).strip()
    if cur:
        pieces.append(cur)
    w = np.array([len(p) for p in pieces], float)
    cut = a + np.concatenate([[0], np.cumsum(w)]) / w.sum() * (b - a)
    return [(p, cut[i], cut[i + 1]) for i, p in enumerate(pieces)]


def write_srt(lines, spans, path):
    RLE, PDF = "‫", "‬"   # right-to-left embedding for players without bidi
    cues = []
    for i, (l, (a, b)) in enumerate(zip(lines, spans)):
        nxt = spans[i + 1][0] - 0.04 if i + 1 < len(spans) else b + 0.6
        cues += split_cues(l["text"], a, min(b + 0.25, nxt))
    with open(path, "w", encoding="utf-8") as f:
        for i, (txt, a, b) in enumerate(cues, 1):
            f.write(f"{i}\n{srt_time(a)} --> {srt_time(b)}\n{RLE}{txt}{PDF}\n\n")
    return cues


def write_ass(cues, path, W, H):
    fs = int(H * 0.040) if H >= W else int(H * 0.060)
    mv = int(H * 0.12)
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{os.environ.get('SUB_FONT', 'Noto Kufi Arabic')},{fs},&H00FFFFFF,&H00FFFFFF,&HB4000000,&HB4000000,1,0,0,0,100,100,0,0,3,{max(8, fs // 3)},0,2,{W // 16},{W // 16},{mv},178

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    def at(s):
        cs = int(round(s * 100))
        return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"
    with open(path, "w", encoding="utf-8") as f:
        f.write(head)
        for txt, a, b in cues:
            f.write(f"Dialogue: 0,{at(a)},{at(b)},Sub,,0,0,0,,{{\\fad(120,80)}}{txt}\n")


# --------------------------------------------------------------------------------------
# 6c. final edit
# --------------------------------------------------------------------------------------
def final_edit(video, voice_wav, sfx_wav, ass, out, info, face, zoom_span, total):
    W, H = info["width"], info["height"]
    W -= W % 2
    H -= H % 2
    cx, cy = face["center"]
    za, zb = zoom_span
    ramp = 0.35
    # zoom factor Z(t): 1 -> 1.18 (ease in), hold, back to 1
    Z = (f"(1+0.18*(clip((t-{za:.3f})/{ramp},0,1)-clip((t-{zb - ramp:.3f})/{ramp},0,1)))")
    vf = (f"[0:v]scale=w='2*trunc(iw*{Z}/2)':h='2*trunc(ih*{Z}/2)':eval=frame:flags=lanczos,"
          f"crop={W}:{H}:x='clip({cx:.4f}*iw-{W}/2,0,iw-{W})':y='clip({cy:.4f}*ih-{H}/2,0,ih-{H})',"
          f"setsar=1,ass='{str(ass).replace(':', chr(92) + ':')}'[v]")
    af = ("[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,aresample=44100,asplit=2[vo][key];"
          "[2:a]aresample=44100,volume=0.55[fx];"
          "[fx][key]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=300[fxd];"
          "[vo][fxd]amix=inputs=2:normalize=0,alimiter=limit=0.95[a]")
    run(["ffmpeg", "-y", "-v", "error", "-i", video, "-i", voice_wav, "-i", sfx_wav,
         "-filter_complex", vf + ";" + af, "-map", "[v]", "-map", "[a]",
         "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p",
         "-r", str(info["fps"]), "-c:a", "aac", "-b:a", "192k", "-ar", str(SR),
         "-t", f"{total:.3f}", "-movflags", "+faststart", out])


# --------------------------------------------------------------------------------------
# 7. verification
# --------------------------------------------------------------------------------------
def verify(out, voice_dur, info):
    p = ffprobe_json(out)
    v = next(s for s in p["streams"] if s["codec_type"] == "video")
    a = next(s for s in p["streams"] if s["codec_type"] == "audio")
    vd, ad = float(v.get("duration", 0)), float(a.get("duration", 0))
    vs, as_ = float(v.get("start_time", 0)), float(a.get("start_time", 0))
    rep = dict(video_codec=v["codec_name"], audio_codec=a["codec_name"], size=f"{v['width']}x{v['height']}",
               video_duration=round(vd, 3), audio_duration=round(ad, 3), voice_duration=round(voice_dur, 3),
               start_offset=round(abs(vs - as_), 3),
               aspect_kept=abs(v["width"] / v["height"] - info["width"] / info["height"]) < 0.01)
    rep["sync_ok"] = rep["start_offset"] < 0.05 and abs(vd - ad) < 0.15 and rep["aspect_kept"] \
        and v["codec_name"] == "h264" and a["codec_name"] == "aac"
    log(f"verification: {rep}")
    return rep


# --------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", default="1000020128.mp4")
    ap.add_argument("--outdir", default="output")
    ap.add_argument("--tts", choices=["auto", "elevenlabs", "xtts", "edge"], default="auto")
    ap.add_argument("--voice-ref", help="sample used to clone the voice with XTTS (default: the video's own audio)")
    ap.add_argument("--voice-file", help="your own recording of the dialogue (skips TTS)")
    ap.add_argument("--lipsync", choices=["auto", "musetalk", "latentsync", "wav2lip", "none"], default="auto")
    ap.add_argument("--short", action="store_true", help="shorter dialogue (if the clip is short)")
    ap.add_argument("--broll", help="photo of the same scene, used as cut-aways when the clip is too short")
    ap.add_argument("--keep-overlay", action="store_true", help="do not remove a burned-in speech bubble")
    ap.add_argument("--keep-work", action="store_true")
    args = ap.parse_args()

    src = Path(args.input)
    if not src.exists():
        sys.exit(f"Input video not found: {src}")
    out = Path(args.outdir)
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="oumayma_"))

    lines = DIALOGUE
    if args.short:
        lines = [dict(l, text=SHORT_OVERRIDES.get(l["id"], l["text"])) for l in DIALOGUE if l["id"] in SHORT_IDS]

    info = probe(src)
    face = analyse_face(src)

    ref = args.voice_ref or voice_reference(src, work)
    voice, spans = build_voice(lines, args.tts, work, args.voice_file, ref)
    total = len(voice) / SR + 0.6
    voice = np.concatenate([voice, np.zeros(int(total * SR) - len(voice), np.float32)])
    voice_wav = out / "voice_tunisian.wav"
    write_wav(voice_wav, voice / max(1e-6, np.max(np.abs(voice))) * 0.9)
    log(f"voice: {voice_wav} ({total:.2f}s)")

    if info["duration"] < total * 0.6 and not args.short:
        log("TIP: the clip is much shorter than the dialogue - --short will look more natural.")

    clean = src
    if not args.keep_overlay:
        mask = detect_overlay(src)
        if mask is not None:
            clean = work / "clean.mp4"
            remove_overlay(src, info, mask, clean)
    fitted = work / "fitted.mp4"
    if args.broll and info["duration"] / 0.9 < total:
        fit_video_broll(clean, info, total, args.broll, fitted, work)
    else:
        fit_video(clean, info, total, fitted)
    synced = work / "synced.mp4"
    used = lipsync(fitted, voice_wav, synced, work, args.lipsync)

    sfx_wav = work / "sfx.wav"
    write_wav(sfx_wav, build_sfx(lines, spans, total))

    srt = out / "subtitles.srt"
    cues = write_srt(lines, spans, srt)
    ass = work / "subs.ass"
    write_ass(cues, ass, info["width"], info["height"])

    zoom = (total * 0.5, total * 0.5 + 1)
    for l, (a, b) in zip(lines, spans):
        if l.get("coffee_from"):
            zoom = (a + char_frac(l["text"], l["coffee_from"]) * (b - a) - 0.1, b + 0.6)

    final = out / "oumayma_schumacher_final.mp4"
    if face["face_ratio"] < 0.3:
        face["center"] = (0.55, 0.45)
    final_edit(synced, voice_wav, sfx_wav, ass, final, info, face, zoom, total)
    rep = verify(final, total, info)
    rep.update(lipsync=used or "none", output=str(final.resolve()))
    (out / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2))
    if not args.keep_work:
        shutil.rmtree(work, ignore_errors=True)
    log(f"DONE -> {final.resolve()}")
    if not used:
        log("NOTE: no lip-sync was applied (see messages above).")


if __name__ == "__main__":
    main()
