#!/usr/bin/env python3
"""
Re-pace 《鹿柴》 v3 dual-voice audio into a tight, continuous, voice-driven master:
- Reuses VO-01..VO-20 losslessly sliced from existing vo-master-105s.wav (0 API calls!)
- Synthesizes ONLY VO-21 (1 single Doubao Seed-TTS 2.0 API call)
- Tightens all silent gaps (max breath <= 1.90s) and adds a warm 2.50s resolving fade-out
- Syncs words.json, cues.resolved.json (via resolve_word_cues.py --fps 24), and timing-delta-report.json
"""

import json
import math
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Any, Dict, List, Tuple

sys.path.insert(0, "/workspace/poetry-cinema-demo/scripts")
import doubao_tts  # noqa: E402

SAMPLE_RATE = 48000
FPS = 24
EPISODE_DIR = Path("/workspace/poetry-cinema-demo/episodes/wang-wei-lu-zhai")
AUDIO_DIR = EPISODE_DIR / "audio"
CLIPS_DIR = AUDIO_DIR / "clips"
USAGE_PATH = Path("/workspace/poetry-cinema-demo/flow/doubao-tts-usage.json")
RESOLVE_SCRIPT = Path("/workspace/poetry-cinema-demo/scripts/resolve_word_cues.py")

NARRATOR_SPEAKER = "zh_male_yuanboxiaoshu_uranus_bigtts"
POEM_SPEAKER = "zh_male_tiancaitongsheng_uranus_bigtts"

VO21_TEXT = "下次路过一片安静的树林，不妨也停下来，看看光影。这里是诗境，我们下一首诗再见。"
VO21_CONTEXT = ["请用温暖从容、娓娓道来且带着淡淡余韵的节目收尾语气，亲切自然地告别："]

PRONUNCIATION_TONES = [
    "鹿柴/(lu4)(zhai4)",
    "柴就是/(zhai4)(jiu4)(shi4)",
    "返景/(fan3)(jing3)",
    "青苔/(qing1)(tai2)",
    "辋川/(wang3)(chuan1)",
    "复照/(fu4)(zhao4)",
    "拂过/(fu2)(guo4)",
]

PUNCT_RE = re.compile(r"[，。！？、；：“”‘’《》（）\s.,!?;:\"'()]+")

# Voice-driven continuous pauses (every pause <= 1.90s!)
LEAD_IN_SEC = 0.60
TAIL_FADEOUT_SEC = 2.50
PAUSE_AFTER_VO: Dict[str, float] = {
    "VO-01": 0.42,
    "VO-02": 0.48,
    "VO-03": 0.50,
    "VO-04": 0.95,  # Act 1 -> Act 2 poem transition
    "VO-05": 0.80,  # Poem title/author -> Line 1
    "VO-06": 0.78,  # Line 1 -> Line 2
    "VO-07": 0.85,  # Couplet 1 -> Couplet 2
    "VO-08": 0.78,  # Line 3 -> Line 4
    "VO-09": 1.00,  # Act 2 -> Act 3 transition
    "VO-10": 0.42,
    "VO-11": 1.90,  # SHOT-12 intentional valley-echo visual breath
    "VO-12": 0.52,
    "VO-13": 0.45,
    "VO-14": 0.42,
    "VO-15": 0.42,
    "VO-16": 1.90,  # SHOT-18 intentional moss-glow visual breath & Act 3 -> Act 4 transition
    "VO-17": 0.48,
    "VO-18": 0.40,  # Same sentence continuation
    "VO-19": 0.55,
    "VO-20": 1.10,  # SHOT-23 gentle breath before closing line
    "VO-21": 0.00,  # Followed by TAIL_FADEOUT_SEC (2.50s)
}


def read_wav_stereo_float(wav_path: Path) -> Tuple[List[float], List[float]]:
    with wave.open(str(wav_path), "rb") as wf:
        ch = wf.getnchannels()
        assert wf.getsampwidth() == 2 and wf.getframerate() == SAMPLE_RATE
        raw = wf.readframes(wf.getnframes())
    if ch == 2:
        count = len(raw) // 4
        vals = struct.unpack(f"<{count * 2}h", raw)
        left = [vals[i * 2] / 32768.0 for i in range(count)]
        right = [vals[i * 2 + 1] / 32768.0 for i in range(count)]
        return left, right
    else:
        count = len(raw) // 2
        vals = struct.unpack(f"<{count}h", raw)
        mono = [x / 32768.0 for x in vals]
        return mono, list(mono)


def write_wav_stereo_float(samples_l: List[float], samples_r: List[float], wav_path: Path) -> None:
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    n = len(samples_l)
    buf = bytearray(n * 4)
    pack_into = struct.pack_into
    for i in range(n):
        lv = samples_l[i]
        rv = samples_r[i]
        if lv > 0.9999:
            lv = 0.9999
        elif lv < -0.9999:
            lv = -0.9999
        if rv > 0.9999:
            rv = 0.9999
        elif rv < -0.9999:
            rv = -0.9999
        pack_into("<hh", buf, i * 4, int(lv * 32767.0), int(rv * 32767.0))
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(buf)


def trim_pcm_40db(pcm_bytes: bytes, threshold_db: float = -40.0, pad_edge_s: float = 0.025) -> Tuple[List[float], float]:
    count = len(pcm_bytes) // 2
    ints = struct.unpack(f"<{count}h", pcm_bytes)
    thresh = 10.0 ** (threshold_db / 20.0)
    win = int(SAMPLE_RATE * 0.01)
    start_idx = 0
    for i in range(0, count, win):
        chunk = ints[i : i + win]
        if not chunk:
            break
        if max(abs(x) for x in chunk) / 32768.0 >= thresh:
            start_idx = max(0, i - int(SAMPLE_RATE * pad_edge_s))
            break
    end_idx = count
    for i in range(count - win, -1, -win):
        chunk = ints[max(0, i) : i + win]
        if not chunk:
            continue
        if max(abs(x) for x in chunk) / 32768.0 >= thresh:
            end_idx = min(count, i + win + int(SAMPLE_RATE * pad_edge_s))
            break
    if end_idx <= start_idx:
        start_idx, end_idx = 0, count
    trimmed = [x / 32768.0 for x in ints[start_idx:end_idx]]
    fade = min(int(SAMPLE_RATE * 0.012), len(trimmed) // 4)
    for i in range(fade):
        g = i / float(fade)
        trimmed[i] *= g
        trimmed[-(i + 1)] *= g
    return trimmed, start_idx / float(SAMPLE_RATE)


def apply_micro_fade(samples: List[float], ms: float = 10.0) -> List[float]:
    out = list(samples)
    fade = min(int(SAMPLE_RATE * (ms / 1000.0)), len(out) // 4)
    for i in range(fade):
        g = i / float(fade)
        out[i] *= g
        out[-(i + 1)] *= g
    return out


def rms_of(samples: List[float]) -> float:
    if not samples:
        return 1e-6
    return math.sqrt(sum(x * x for x in samples) / len(samples))


def build_ambient_bed(
    total_samples: int,
    voice_intervals: List[Tuple[float, float]],
    placed_map: Dict[str, Tuple[float, float]],
) -> Tuple[List[float], List[float]]:
    """
    Continuous ultra-gentle mountain breeze + sparse D-pentatonic guqin harmonics
    bridging breaths smoothly (ducked to -35 dB under speech) and ending with a
    warm 2.50s resolving harmonic + smooth cosine fade to complete silence.
    """
    rng = random.Random(20261223)
    bed_l = [0.0] * total_samples
    bed_r = [0.0] * total_samples
    total_sec = total_samples / float(SAMPLE_RATE)

    # 1. Whisper-soft mountain breeze
    lp_l = lp_r = hp_l = hp_r = prev_l = prev_r = 0.0
    alpha_lp = 0.062
    alpha_hp = 0.992
    two_pi = 2.0 * math.pi
    breeze_gain = 0.017

    for i in range(total_samples):
        t = i / float(SAMPLE_RATE)
        wl = rng.uniform(-1.0, 1.0)
        wr = 0.65 * wl + 0.35 * rng.uniform(-1.0, 1.0)
        lp_l += alpha_lp * (wl - lp_l)
        lp_r += alpha_lp * (wr - lp_r)
        hp_l = alpha_hp * (hp_l + lp_l - prev_l)
        hp_r = alpha_hp * (hp_r + lp_r - prev_r)
        prev_l, prev_r = lp_l, lp_r
        bed_l[i] = hp_l * breeze_gain * (0.74 + 0.26 * math.sin(two_pi * 0.09 * t))
        bed_r[i] = hp_r * breeze_gain * (0.74 + 0.26 * math.cos(two_pi * 0.08 * t))

    # 2. Sparse single D-pentatonic guqin harmonic notes anchored to actual VO placements
    vo05_s = placed_map["VO-05"][0]
    vo11_e = placed_map["VO-11"][1]
    vo16_e = placed_map["VO-16"][1]
    vo20_e = placed_map["VO-20"][1]
    vo21_e = placed_map["VO-21"][1]

    guqin_notes = [
        (0.05, 293.66, 2.8, 0.044, 0.88, 1.00),          # D4 gentle opening harmonic
        (max(0.0, vo05_s - 0.65), 440.00, 2.4, 0.036, 1.00, 0.88),  # A4 before poem
        (vo11_e + 0.18, 369.99, 2.4, 0.046, 0.90, 1.00), # F#4 in 1.90s valley-echo breath
        (vo11_e + 0.95, 440.00, 2.0, 0.032, 1.00, 0.90), # A4 airy valley shimmer
        (vo16_e + 0.18, 369.99, 2.4, 0.048, 0.92, 1.00), # F#4 in 1.90s moss-glow breath
        (vo16_e + 0.95, 587.33, 2.2, 0.038, 1.00, 0.92), # D5 luminous moss harmonic
        (vo20_e + 0.15, 293.66, 2.2, 0.040, 0.90, 1.00), # D4 warm bridge before VO-21
        (vo21_e + 0.10, 440.00, 2.3, 0.048, 0.90, 1.00), # A4 warm closing harmonic
        (vo21_e + 0.72, 293.66, 2.4, 0.056, 1.00, 0.92), # D4 resolving tonic into fade-out
    ]
    for st_s, freq, dur_s, amp, pl, pr in guqin_notes:
        i0 = int(st_s * SAMPLE_RATE)
        n_samp = int(dur_s * SAMPLE_RATE)
        for k in range(n_samp):
            idx = i0 + k
            if idx >= total_samples:
                break
            lt = k / float(SAMPLE_RATE)
            attack = min(1.0, lt / 0.04)
            decay = math.exp(-lt / (dur_s * 0.36))
            sig = (
                0.76 * math.sin(two_pi * freq * lt)
                + 0.18 * math.sin(two_pi * (2.0 * freq) * lt) * math.exp(-lt * 1.4)
                + 0.06 * math.sin(two_pi * (3.0 * freq) * lt) * math.exp(-lt * 2.5)
            )
            v = sig * amp * attack * decay
            bed_l[idx] += v * pl
            bed_r[idx] += v * pr

    # 3. Smooth cosine ducking (-35 dB under speech, gentle 0.22s/0.32s ramps so breaths flow seamlessly)
    duck_gain = 10.0 ** (-35.0 / 20.0)
    fade_down_s = 0.22
    fade_up_s = 0.32
    step_samp = 480  # 10ms
    n_ctrl = (total_samples + step_samp - 1) // step_samp
    ctrl_env = [1.0] * n_ctrl
    tail_fade_start = total_sec - 2.10  # smooth 2.1s cosine fade to exact silence at end

    for ci in range(n_ctrl):
        t = (ci * step_samp) / float(SAMPLE_RATE)
        g = 1.0
        for vs, ve in voice_intervals:
            if vs <= t <= ve:
                g = duck_gain
                break
            elif (vs - fade_down_s) <= t < vs:
                u = (t - (vs - fade_down_s)) / fade_down_s
                c = 0.5 * (1.0 + math.cos(math.pi * u))
                g = min(g, duck_gain + (1.0 - duck_gain) * c)
            elif ve < t <= (ve + fade_up_s):
                u = (t - ve) / fade_up_s
                c = 0.5 * (1.0 - math.cos(math.pi * u))
                g = min(g, duck_gain + (1.0 - duck_gain) * c)
        # Smooth opening fade-in (0.0 -> 0.45s) and closing fade-out (last 2.10s -> 0.0)
        if t < 0.45:
            g *= 0.5 * (1.0 - math.cos(math.pi * (t / 0.45)))
        elif t > tail_fade_start:
            u = min(1.0, (t - tail_fade_start) / (total_sec - tail_fade_start))
            g *= 0.5 * (1.0 + math.cos(math.pi * u))
        ctrl_env[ci] = g

    for i in range(total_samples):
        g = ctrl_env[i // step_samp]
        bed_l[i] *= g
        bed_r[i] *= g

    return bed_l, bed_r


def main() -> None:
    old_delta = json.loads((AUDIO_DIR / "timing-delta-report.json").read_text(encoding="utf-8"))
    old_words_obj = json.loads((AUDIO_DIR / "words.json").read_text(encoding="utf-8"))
    old_cues_obj = json.loads((AUDIO_DIR / "cues.resolved.json").read_text(encoding="utf-8"))

    # 1. Losslessly extract VO-01..VO-20 from existing vo-master-105s.wav (ZERO API calls!)
    vo_master_path = AUDIO_DIR / "vo-master-105s.wav"
    orig_l, orig_r = read_wav_stereo_float(vo_master_path)
    CLIPS_DIR.mkdir(parents=True, exist_ok=True)

    clips_l: Dict[str, List[float]] = {}
    clips_r: Dict[str, List[float]] = {}
    old_placed_start: Dict[str, float] = {}
    vo_shot_meta: Dict[str, Dict[str, Any]] = {}
    narrator_rms_samples: List[float] = []

    for sh in old_delta["shots"]:
        vo_id = sh.get("voSegmentId")
        if not vo_id:
            continue
        ps = float(sh["placedStartSec"])
        pe = float(sh["placedEndSec"])
        i0 = max(0, int(round(ps * SAMPLE_RATE)))
        i1 = min(len(orig_l), int(round(pe * SAMPLE_RATE)))
        cl = apply_micro_fade(orig_l[i0:i1], ms=10.0)
        cr = apply_micro_fade(orig_r[i0:i1], ms=10.0)
        clips_l[vo_id] = cl
        clips_r[vo_id] = cr
        old_placed_start[vo_id] = ps
        vo_shot_meta[vo_id] = sh
        write_wav_stereo_float(cl, cr, CLIPS_DIR / f"{vo_id}.wav")
        if sh.get("speaker") == NARRATOR_SPEAKER:
            narrator_rms_samples.append(rms_of(cl))

    target_narrator_rms = sum(narrator_rms_samples) / max(1, len(narrator_rms_samples))
    print(f"Extracted {len(clips_l)} existing VO clips losslessly from vo-master-105s.wav (0 API calls).", flush=True)

    # 2. Synthesize ONLY VO-21 (1 single Doubao Seed-TTS 2.0 API call!)
    print(f"Synthesizing ONLY VO-21 via Doubao Seed-TTS 2.0...", flush=True)
    vo21_pcm, vo21_meta = doubao_tts.synthesize_line(
        text=VO21_TEXT,
        speaker=NARRATOR_SPEAKER,
        audio_format="pcm",
        sample_rate=SAMPLE_RATE,
        speech_rate=-4,
        context_texts=VO21_CONTEXT,
        pronunciation_tones=PRONUNCIATION_TONES,
        enable_subtitle=True,
        usage_path=USAGE_PATH,
    )
    vo21_mono, vo21_lead_trim = trim_pcm_40db(vo21_pcm)
    # Match VO-21 level seamlessly to existing mastered VO-01..VO-20 narrator RMS
    vo21_rms = rms_of(vo21_mono)
    gain_match = target_narrator_rms / max(vo21_rms, 1e-6)
    vo21_matched = [max(-0.98, min(0.98, x * gain_match)) for x in vo21_mono]
    clips_l["VO-21"] = vo21_matched
    clips_r["VO-21"] = list(vo21_matched)
    write_wav_stereo_float(vo21_matched, vo21_matched, CLIPS_DIR / "VO-21.wav")
    vo21_dur = len(vo21_matched) / float(SAMPLE_RATE)
    print(
        f"  VO-21 synthesized: {vo21_dur:.3f}s, billed={vo21_meta['charsBilled']} chars, "
        f"usage={vo21_meta['usage']['usedChars']}/{vo21_meta['usage']['quotaChars']}",
        flush=True,
    )

    # 3. Place VO-01..VO-21 sequentially on continuous voice-driven timeline
    vo_order = [f"VO-{i:02d}" for i in range(1, 22)]
    placed_map: Dict[str, Tuple[float, float]] = {}
    voice_intervals: List[Tuple[float, float]] = []
    cursor = LEAD_IN_SEC
    for vo_id in vo_order:
        dur = len(clips_l[vo_id]) / float(SAMPLE_RATE)
        ps = cursor
        pe = ps + dur
        placed_map[vo_id] = (ps, pe)
        voice_intervals.append((ps, pe))
        cursor = pe + PAUSE_AFTER_VO[vo_id]

    raw_total_sec = cursor + TAIL_FADEOUT_SEC
    total_frames = math.ceil(raw_total_sec * FPS)
    total_sec = round(total_frames / float(FPS), 6)
    total_samples = int(round(total_sec * SAMPLE_RATE))

    voice_l = [0.0] * total_samples
    voice_r = [0.0] * total_samples
    for vo_id in vo_order:
        ps, _ = placed_map[vo_id]
        i0 = int(round(ps * SAMPLE_RATE))
        cl = clips_l[vo_id]
        cr = clips_r[vo_id]
        for k in range(len(cl)):
            idx = i0 + k
            if 0 <= idx < total_samples:
                voice_l[idx] += cl[k]
                voice_r[idx] += cr[k]

    # 4. Master Pure Voice & Minimal Clean Preview Mix
    with tempfile.TemporaryDirectory(prefix="luzhai_tight_") as td:
        tmp = Path(td)
        raw_vo_wav = tmp / "vo_tight_raw.wav"
        write_wav_stereo_float(voice_l, voice_r, raw_vo_wav)

        vo_wav = AUDIO_DIR / "vo-master-105s.wav"
        vo_mp3 = AUDIO_DIR / "vo-master-105s.mp3"
        vo_master = doubao_tts.master_broadcast(
            in_wav=raw_vo_wav,
            out_mp3=vo_mp3,
            out_wav=vo_wav,
            target_lufs=-14.0,
            target_tp=-1.5,
            target_lra=10.0,
            sample_rate=SAMPLE_RATE,
        )

        bed_l, bed_r = build_ambient_bed(total_samples, voice_intervals, placed_map)
        mix_l = [voice_l[i] + bed_l[i] for i in range(total_samples)]
        mix_r = [voice_r[i] + bed_r[i] for i in range(total_samples)]
        raw_mix_wav = tmp / "mix_tight_raw.wav"
        write_wav_stereo_float(mix_l, mix_r, raw_mix_wav)

        mix_wav = AUDIO_DIR / "preview-mix-105s.wav"
        mix_mp3 = AUDIO_DIR / "preview-mix-105s.mp3"
        mix_master = doubao_tts.master_broadcast(
            in_wav=raw_mix_wav,
            out_mp3=mix_mp3,
            out_wav=mix_wav,
            target_lufs=-14.0,
            target_tp=-1.5,
            target_lra=11.0,
            sample_rate=SAMPLE_RATE,
        )
        tight_copy = AUDIO_DIR / "preview-mix-v3-tight.mp3"
        shutil.copyfile(mix_mp3, tight_copy)

        # 5. Update words.json (exact shift for VO-01..VO-20 + native timestamps for VO-21)
        new_words: List[Dict[str, Any]] = []
        for w in old_words_obj["words"]:
            vo_id = w["voSegmentId"]
            shift = placed_map[vo_id][0] - old_placed_start[vo_id]
            new_words.append(
                {
                    **w,
                    "start": round(float(w["start"]) + shift, 4),
                    "end": round(float(w["end"]) + shift, 4),
                }
            )

        vo21_ps = placed_map["VO-21"][0]
        api_words_21 = vo21_meta.get("words", [])
        added_21 = 0
        if api_words_21:
            for w in api_words_21:
                clean_tok = PUNCT_RE.sub("", str(w.get("word", "")).strip())
                if not clean_tok:
                    continue
                st = max(0.0, float(w.get("startTime", 0.0)) - vo21_lead_trim)
                en = min(vo21_dur, max(st + 0.02, float(w.get("endTime", st + 0.05)) - vo21_lead_trim))
                new_words.append(
                    {
                        "word": clean_tok,
                        "start": round(vo21_ps + st, 4),
                        "end": round(vo21_ps + en, 4),
                        "voSegmentId": "VO-21",
                        "shotId": "SHOT-24",
                        "granularity": "char" if len(clean_tok) == 1 else "word",
                    }
                )
                added_21 += 1
        if added_21 == 0:
            clean_all = PUNCT_RE.sub("", VO21_TEXT)
            step = vo21_dur / max(1, len(clean_all))
            for idx, ch in enumerate(clean_all):
                new_words.append(
                    {
                        "word": ch,
                        "start": round(vo21_ps + idx * step, 4),
                        "end": round(vo21_ps + (idx + 1) * step, 4),
                        "voSegmentId": "VO-21",
                        "shotId": "SHOT-24",
                        "granularity": "char",
                    }
                )

        words_obj = {
            "schemaVersion": 1,
            "episodeId": "wang-wei-lu-zhai",
            "versionLabel": "v3-tight 连续节奏双声线版（DEC-009 豆包2.0 + VO-21 自然收尾）",
            "phoneticStandard": "DEC-006 (鹿柴 Lù Zhài / 返景 fǎn jǐng / 辋川 Wǎngchuān / 青苔 qīng tái)",
            "fps": FPS,
            "totalDurationSec": round(total_sec, 3),
            "totalFrames": total_frames,
            "voice": f"dual:{NARRATOR_SPEAKER}+{POEM_SPEAKER}",
            "segmentCount": 21,
            "wordCount": len(new_words),
            "words": new_words,
        }
        words_path = AUDIO_DIR / "words.json"
        words_path.write_text(json.dumps(words_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        # 6. Build voice-driven 24-shot timeline for timing-delta-report.json
        # Map each of the 24 shots tightly to the voice-driven timeline:
        #   SHOT-12 = 1.90s breath after VO-11
        #   SHOT-18 = 1.90s breath after VO-16
        #   SHOT-23 = 1.10s breath after VO-20
        #   SHOT-24 = VO-21 + 2.50s warm fade-out
        shot_reports: List[Dict[str, Any]] = []
        vo_to_shot = {sh["voSegmentId"]: sh["shotId"] for sh in old_delta["shots"] if sh.get("voSegmentId")}
        vo_to_shot["VO-21"] = "SHOT-24"

        shot_bounds: Dict[str, Tuple[float, float]] = {}
        shot_cursor = 0.0
        for sh in old_delta["shots"]:
            sid = sh["shotId"]
            vo_id = sh.get("voSegmentId")
            if sid == "SHOT-12":
                s0 = placed_map["VO-11"][1]
                s1 = placed_map["VO-12"][0]
            elif sid == "SHOT-18":
                s0 = placed_map["VO-16"][1]
                s1 = placed_map["VO-17"][0]
            elif sid == "SHOT-23":
                s0 = placed_map["VO-20"][1]
                s1 = placed_map["VO-21"][0]
            elif sid == "SHOT-24":
                s0 = placed_map["VO-21"][0]
                s1 = total_sec
            else:
                ps, pe = placed_map[vo_id]
                s0 = shot_cursor
                # End at midpoint of gap to next VO (unless next shot is a dedicated breath shot)
                next_idx = vo_order.index(vo_id) + 1
                if sid in ("SHOT-11", "SHOT-17", "SHOT-22"):
                    s1 = pe
                elif next_idx < len(vo_order):
                    next_ps = placed_map[vo_order[next_idx]][0]
                    s1 = pe + 0.5 * (next_ps - pe)
                else:
                    s1 = total_sec
            shot_bounds[sid] = (s0, s1)
            shot_cursor = s1

            active_vo = "VO-21" if sid == "SHOT-24" else vo_id
            if active_vo:
                ps, pe = placed_map[active_vo]
                actual_dur = pe - ps
                is_poem = active_vo in ("VO-05", "VO-06", "VO-07", "VO-08", "VO-09")
                shot_reports.append(
                    {
                        "shotId": sid,
                        "actId": sh["actId"],
                        "shotStartSec": round(s0, 3),
                        "shotEndSec": round(s1, 3),
                        "shotStartFrame": int(math.floor(s0 * FPS)),
                        "shotEndFrame": int(math.floor(s1 * FPS)) if sid != "SHOT-24" else total_frames,
                        "shotDurationSec": round(s1 - s0, 3),
                        "type": "closing_vo" if active_vo == "VO-21" else ("poem_recitation" if is_poem else "narrative_vo"),
                        "speaker": POEM_SPEAKER if is_poem else NARRATOR_SPEAKER,
                        "voSegmentId": active_vo,
                        "actualSpeechDurationSec": round(actual_dur, 3),
                        "placedStartSec": round(ps, 3),
                        "placedEndSec": round(pe, 3),
                        "exceedsShotWindow": False,
                        "deltaVsShotWindowSec": round(pe - s1, 3),
                    }
                )
            else:
                shot_reports.append(
                    {
                        "shotId": sid,
                        "actId": sh["actId"],
                        "shotStartSec": round(s0, 3),
                        "shotEndSec": round(s1, 3),
                        "shotStartFrame": int(math.floor(s0 * FPS)),
                        "shotEndFrame": int(math.floor(s1 * FPS)),
                        "shotDurationSec": round(s1 - s0, 3),
                        "type": "visual_breath",
                        "voSegmentId": None,
                        "actualSpeechDurationSec": 0.0,
                        "placedStartSec": None,
                        "placedEndSec": None,
                        "exceedsShotWindow": False,
                        "deltaVsShotWindowSec": 0.0,
                    }
                )

        # 7. Re-resolve all 42 existing cues + 1 new closing cue (VO-21) = 43 cues via resolve_word_cues.py --fps 24
        cues_in_list: List[Dict[str, Any]] = []
        for c in old_cues_obj["cues"]:
            # Determine which shot this cue belongs to from action string "(SHOT-XX"
            m = re.search(r"(SHOT-\d{2})", c.get("action", ""))
            sid = m.group(1) if m else "SHOT-01"
            s0, s1 = shot_bounds[sid]
            cues_in_list.append(
                {
                    "id": c["id"],
                    "say": c["say"],
                    "within": [round(max(0.0, s0 - 0.5), 2), round(min(total_sec, s1 + 0.5), 2)],
                    "occ": c.get("occ", 1),
                    "edge": c.get("edge", "start"),
                    "offsetSec": c.get("offsetSec", 0.0),
                    "action": c["action"],
                }
            )
        s24_0, s24_1 = shot_bounds["SHOT-24"]
        cues_in_list.append(
            {
                "id": "vo-entry-VO-21",
                "say": "下次",
                "within": [round(max(0.0, s24_0 - 0.5), 2), round(total_sec, 2)],
                "occ": 1,
                "edge": "start",
                "offsetSec": 0.0,
                "action": "Closing narration VO-21 entry (SHOT-24, ACT-04)",
            }
        )

        cues_in_path = tmp / "cues.tight.input.json"
        cues_in_path.write_text(json.dumps({"cues": cues_in_list}, ensure_ascii=False, indent=2), encoding="utf-8")
        cues_out_path = AUDIO_DIR / "cues.resolved.json"
        res_proc = subprocess.run(
            [
                sys.executable,
                str(RESOLVE_SCRIPT),
                "--words",
                str(words_path),
                "--cues",
                str(cues_in_path),
                "--out",
                str(cues_out_path),
                "--fps",
                str(FPS),
            ],
            capture_output=True,
            text=True,
        )
        print("resolve_word_cues:", res_proc.stdout.strip())
        if res_proc.returncode != 0:
            raise RuntimeError(f"resolve_word_cues.py failed: {res_proc.stderr}")

        # 8. Write timing-delta-report.json
        total_speech_sec = sum(pe - ps for ps, pe in placed_map.values())
        max_pause_sec = max(PAUSE_AFTER_VO.values())
        delta_obj = {
            "schemaVersion": 2,
            "episodeId": "wang-wei-lu-zhai",
            "versionLabel": "v3-tight 连续节奏双声线版（24 镜｜21 VO 含自然收尾｜3 处 ≤1.90s 呼吸镜｜2.50s 淡出）",
            "phoneticStandard": "DEC-006 (鹿柴 Lù Zhài / 返景 fǎn jǐng)",
            "fps": FPS,
            "originalStoryboardDurationSec": 105.0,
            "actualAudioTotalDurationSec": round(total_sec, 3),
            "actualAudioTotalFrames": total_frames,
            "voice": f"dual:{NARRATOR_SPEAKER}+{POEM_SPEAKER}",
            "pacingPolicy": {
                "leadInSec": LEAD_IN_SEC,
                "maxInterVoPauseSec": max_pause_sec,
                "endingTailFadeoutSec": TAIL_FADEOUT_SEC,
            },
            "summary": {
                "totalShots": len(shot_reports),
                "visualBreathShots": 3,
                "totalVoSegments": 21,
                "withinShotWindowCount": 21,
                "exceedsShotWindowCount": 0,
                "totalActualSpeechSec": round(total_speech_sec, 3),
                "totalBreathAndFadeSec": round(total_sec - total_speech_sec, 3),
            },
            "shots": shot_reports,
        }
        (AUDIO_DIR / "timing-delta-report.json").write_text(
            json.dumps(delta_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    usage_now = doubao_tts.load_usage(USAGE_PATH)
    print("=== REPACE SUMMARY ===")
    print(
        json.dumps(
            {
                "totalDurationSec": round(total_sec, 3),
                "totalFrames24fps": total_frames,
                "maxPauseSec": max_pause_sec,
                "endingTailFadeoutSec": TAIL_FADEOUT_SEC,
                "voMaster": vo_master,
                "previewMix": mix_master,
                "previewTightCopy": str(AUDIO_DIR / "preview-mix-v3-tight.mp3"),
                "wordCount": len(new_words),
                "usage": {
                    "usedChars": usage_now["usedChars"],
                    "quotaChars": usage_now["quotaChars"],
                    "remainingChars": usage_now["remainingChars"],
                    "percentUsed": usage_now["percentUsed"],
                    "alertTriggered": usage_now["alertTriggered"],
                },
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
