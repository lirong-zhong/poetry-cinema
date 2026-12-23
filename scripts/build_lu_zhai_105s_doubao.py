#!/usr/bin/env python3
"""
Build the full 105.0s 《鹿柴》 v3 dual-voice audio master (DEC-009),
minimal clean preview mix, words.json, cues.resolved.json, and timing-delta-report.json
using Volcengine Doubao Seed-TTS 2.0 via doubao_tts.py.
"""

import json
import math
import os
import random
import re
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, "/workspace/poetry-cinema-demo/scripts")
import doubao_tts  # noqa: E402

SAMPLE_RATE = 48000
TOTAL_DURATION_SEC = 105.0
TOTAL_FRAMES_24FPS = 2520
TOTAL_SAMPLES = int(SAMPLE_RATE * TOTAL_DURATION_SEC)

EPISODE_DIR = Path("/workspace/poetry-cinema-demo/episodes/wang-wei-lu-zhai")
STORYBOARD_PATH = EPISODE_DIR / "screenplay" / "storyboard-5col.json"
AUDIO_DIR = EPISODE_DIR / "audio"
USAGE_PATH = Path("/workspace/poetry-cinema-demo/flow/doubao-tts-usage.json")
RESOLVE_SCRIPT = Path("/workspace/poetry-cinema-demo/scripts/resolve_word_cues.py")

NARRATOR_SPEAKER = "zh_male_yuanboxiaoshu_uranus_bigtts"
POEM_SPEAKER = "zh_male_tiancaitongsheng_uranus_bigtts"

NARRATOR_CONTEXT = ["请用温厚博学、亲切沉稳的文化故事讲述语气，娓娓道来："]
POEM_CONTEXT = ["请用清澈纯净、字正腔圆且从容安静的童声古诗朗诵语气，慢读下面这句诗："]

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


def read_wav_mono_float(wav_path: Path) -> List[float]:
    with wave.open(str(wav_path), "rb") as wf:
        assert wf.getnchannels() == 1, f"Expected mono WAV: {wav_path}"
        assert wf.getsampwidth() == 2, f"Expected 16-bit WAV: {wav_path}"
        assert wf.getframerate() == SAMPLE_RATE, f"Expected {SAMPLE_RATE}Hz: {wav_path}"
        raw = wf.readframes(wf.getnframes())
    count = len(raw) // 2
    ints = struct.unpack(f"<{count}h", raw)
    return [x / 32768.0 for x in ints]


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
    """
    Trim leading/trailing silence below -40 dBFS directly in sample domain.
    Returns (trimmed_mono_floats, leading_trimmed_seconds).
    """
    count = len(pcm_bytes) // 2
    ints = struct.unpack(f"<{count}h", pcm_bytes)
    thresh = 10.0 ** (threshold_db / 20.0)
    win = int(SAMPLE_RATE * 0.01)  # 10ms window
    start_idx = 0
    for i in range(0, count, win):
        chunk = ints[i : i + win]
        if not chunk:
            break
        peak = max(abs(x) for x in chunk) / 32768.0
        if peak >= thresh:
            start_idx = max(0, i - int(SAMPLE_RATE * pad_edge_s))
            break
    end_idx = count
    for i in range(count - win, -1, -win):
        chunk = ints[max(0, i) : i + win]
        if not chunk:
            continue
        peak = max(abs(x) for x in chunk) / 32768.0
        if peak >= thresh:
            end_idx = min(count, i + win + int(SAMPLE_RATE * pad_edge_s))
            break
    if end_idx <= start_idx:
        start_idx, end_idx = 0, count
    trimmed = [x / 32768.0 for x in ints[start_idx:end_idx]]
    # Apply 12ms micro fade-in / fade-out to prevent any click
    fade = min(int(SAMPLE_RATE * 0.012), len(trimmed) // 4)
    for i in range(fade):
        g = i / float(fade)
        trimmed[i] *= g
        trimmed[-(i + 1)] *= g
    return trimmed, start_idx / float(SAMPLE_RATE)


def build_char_entries(
    text: str,
    api_words: List[Dict[str, Any]],
    lead_trim_s: float,
    seg_dur_s: float,
    placed_start_s: float,
    vo_id: str,
    shot_id: str,
    force_single_char: bool,
) -> List[Dict[str, Any]]:
    """
    Build clean Chinese word/char entries from Doubao subtitle timestamps (or proportional fallback).
    Guarantees pure original Chinese text and zero Latin pinyin.
    """
    entries: List[Dict[str, Any]] = []
    if api_words:
        for w in api_words:
            raw_tok = str(w.get("word", "")).strip()
            clean_tok = PUNCT_RE.sub("", raw_tok)
            if not clean_tok:
                continue
            st = max(0.0, float(w.get("startTime", 0.0)) - lead_trim_s)
            en = max(st + 0.02, float(w.get("endTime", st + 0.05)) - lead_trim_s)
            if en > seg_dur_s:
                en = seg_dur_s
                st = min(st, max(0.0, en - 0.02))
            if force_single_char and len(clean_tok) > 1:
                step = (en - st) / len(clean_tok)
                for idx, ch in enumerate(clean_tok):
                    entries.append(
                        {
                            "word": ch,
                            "start": round(placed_start_s + st + idx * step, 4),
                            "end": round(placed_start_s + st + (idx + 1) * step, 4),
                            "voSegmentId": vo_id,
                            "shotId": shot_id,
                            "granularity": "char",
                        }
                    )
            else:
                entries.append(
                    {
                        "word": clean_tok,
                        "start": round(placed_start_s + st, 4),
                        "end": round(placed_start_s + en, 4),
                        "voSegmentId": vo_id,
                        "shotId": shot_id,
                        "granularity": "char" if len(clean_tok) == 1 else "word",
                    }
                )
    if not entries:
        clean_all = PUNCT_RE.sub("", text)
        n = max(1, len(clean_all))
        step = seg_dur_s / n
        for idx, ch in enumerate(clean_all):
            entries.append(
                {
                    "word": ch,
                    "start": round(placed_start_s + idx * step, 4),
                    "end": round(placed_start_s + (idx + 1) * step, 4),
                    "voSegmentId": vo_id,
                    "shotId": shot_id,
                    "granularity": "char",
                }
            )
    return entries


def synthesize_vo_segment(vo_id: str, text: str) -> Tuple[List[float], List[Tuple[str, List[Dict[str, Any]], float, float, float]], str]:
    """
    Returns:
      - mono float samples for the full VO segment
      - list of (sub_text, api_words, lead_trim_s, sub_dur_s, offset_in_seg_s)
      - speaker id used
    """
    is_poem = vo_id in ("VO-05", "VO-06", "VO-07", "VO-08", "VO-09")
    speaker = POEM_SPEAKER if is_poem else NARRATOR_SPEAKER
    speech_rate = -10 if is_poem else -4
    context = POEM_CONTEXT if is_poem else NARRATOR_CONTEXT

    if vo_id == "VO-05":
        # Strict living-poem split synthesis: Title / Dynasty / Author with ~0.55s pause between dynasty & author
        sub_specs = [
            ("鹿柴。", 0.42),
            ("唐，", 0.55),
            ("王维。", 0.0),
        ]
        combined: List[float] = []
        sub_records = []
        offset_s = 0.0
        for sub_text, pause_s in sub_specs:
            pcm, meta = doubao_tts.synthesize_line(
                text=sub_text,
                speaker=speaker,
                audio_format="pcm",
                sample_rate=SAMPLE_RATE,
                speech_rate=speech_rate,
                context_texts=context,
                pronunciation_tones=PRONUNCIATION_TONES,
                enable_subtitle=True,
                usage_path=USAGE_PATH,
            )
            samples, lead_trim_s = trim_pcm_40db(pcm)
            sub_dur_s = len(samples) / float(SAMPLE_RATE)
            sub_records.append((sub_text, meta.get("words", []), lead_trim_s, sub_dur_s, offset_s))
            combined.extend(samples)
            offset_s += sub_dur_s
            if pause_s > 0:
                combined.extend([0.0] * int(SAMPLE_RATE * pause_s))
                offset_s += pause_s
        return combined, sub_records, speaker

    pcm, meta = doubao_tts.synthesize_line(
        text=text,
        speaker=speaker,
        audio_format="pcm",
        sample_rate=SAMPLE_RATE,
        speech_rate=speech_rate,
        context_texts=context,
        pronunciation_tones=PRONUNCIATION_TONES,
        enable_subtitle=True,
        usage_path=USAGE_PATH,
    )
    samples, lead_trim_s = trim_pcm_40db(pcm)
    sub_dur_s = len(samples) / float(SAMPLE_RATE)
    return samples, [(text, meta.get("words", []), lead_trim_s, sub_dur_s, 0.0)], speaker


def build_minimal_ambient_bed(voice_intervals: List[Tuple[float, float]]) -> Tuple[List[float], List[float]]:
    """
    Generate a whisper-soft mountain breeze + sparse single D-pentatonic guqin harmonic bed,
    smoothly ducked to <= -36 dB whenever any voice speaks (so voice stays crystal-clear hero).
    """
    rng = random.Random(20261223)
    bed_l = [0.0] * TOTAL_SAMPLES
    bed_r = [0.0] * TOTAL_SAMPLES

    # 1. Whisper-soft band-limited mountain breeze (2-pole gentle low-pass + slow breathing LFO)
    lp_l = 0.0
    lp_r = 0.0
    hp_l = 0.0
    hp_r = 0.0
    alpha_lp = 0.065  # ~500Hz warm breeze roll-off
    alpha_hp = 0.992  # ~60Hz sub-rumble removal
    prev_l = 0.0
    prev_r = 0.0
    two_pi = 2.0 * math.pi
    breeze_gain = 0.016  # ~ -36 dBFS nominal in open pauses

    for i in range(TOTAL_SAMPLES):
        t = i / float(SAMPLE_RATE)
        wl = rng.uniform(-1.0, 1.0)
        wr = 0.65 * wl + 0.35 * rng.uniform(-1.0, 1.0)
        lp_l += alpha_lp * (wl - lp_l)
        lp_r += alpha_lp * (wr - lp_r)
        hp_l = alpha_hp * (hp_l + lp_l - prev_l)
        hp_r = alpha_hp * (hp_r + lp_r - prev_r)
        prev_l, prev_r = lp_l, lp_r
        lfo = 0.72 + 0.28 * math.sin(two_pi * 0.09 * t)
        bed_l[i] = hp_l * breeze_gain * lfo
        bed_r[i] = hp_r * breeze_gain * (0.72 + 0.28 * math.cos(two_pi * 0.08 * t))

    # 2. Sparse single D-pentatonic guqin harmonic notes ONLY in openings & the 4 breathing pauses
    # Notes: (start_sec, freq_hz, dur_sec, amp, pan_l, pan_r)
    guqin_notes = [
        (0.20, 293.66, 3.2, 0.042, 0.88, 1.00),   # D4 soft opening harmonic
        (18.05, 440.00, 2.8, 0.036, 1.00, 0.88),  # A4 gentle cue before poem
        (45.55, 369.99, 3.4, 0.048, 0.90, 1.00),  # F#4 in SHOT-12 valley echo pause
        (47.20, 440.00, 2.6, 0.034, 1.00, 0.90),  # A4 airy echo harmonic
        (71.85, 369.99, 3.2, 0.052, 0.92, 1.00),  # F#4 in SHOT-18 moss glow pause
        (73.65, 587.33, 2.8, 0.044, 1.00, 0.92),  # D5 luminous harmonic
        (97.90, 440.00, 3.6, 0.054, 0.90, 1.00),  # A4 in SHOT-23 closing sunset
        (100.10, 293.66, 4.2, 0.058, 1.00, 0.92), # D4 warm resolving harmonic
    ]
    for st_s, freq, dur_s, amp, pl, pr in guqin_notes:
        i0 = int(st_s * SAMPLE_RATE)
        n_samp = int(dur_s * SAMPLE_RATE)
        for k in range(n_samp):
            idx = i0 + k
            if idx >= TOTAL_SAMPLES:
                break
            lt = k / float(SAMPLE_RATE)
            attack = min(1.0, lt / 0.035)
            decay = math.exp(-lt / (dur_s * 0.34))
            # Warm guqin harmonic timbre (fundamental + gentle 2nd & 3rd partials)
            sig = (
                0.76 * math.sin(two_pi * freq * lt)
                + 0.18 * math.sin(two_pi * (2.0 * freq) * lt) * math.exp(-lt * 1.4)
                + 0.06 * math.sin(two_pi * (3.0 * freq) * lt) * math.exp(-lt * 2.5)
            )
            v = sig * amp * attack * decay
            bed_l[idx] += v * pl
            bed_r[idx] += v * pr

    # 3. Smooth cosine ducking envelope: duck to -36 dB (0.0158x) whenever voice is active
    duck_gain = 10.0 ** (-36.0 / 20.0)
    fade_in_s = 0.35   # ramp down before voice starts
    fade_out_s = 0.55  # ramp back up after voice ends

    # Compute envelope at 10ms control rate for speed, then apply
    step_samp = 480  # 10ms
    n_ctrl = (TOTAL_SAMPLES + step_samp - 1) // step_samp
    ctrl_env = [1.0] * n_ctrl
    for ci in range(n_ctrl):
        t = (ci * step_samp) / float(SAMPLE_RATE)
        g = 1.0
        for vs, ve in voice_intervals:
            if vs <= t <= ve:
                g = duck_gain
                break
            elif (vs - fade_in_s) <= t < vs:
                u = (t - (vs - fade_in_s)) / fade_in_s
                c = 0.5 * (1.0 + math.cos(math.pi * u))  # 1 -> 0
                g = min(g, duck_gain + (1.0 - duck_gain) * c)
            elif ve < t <= (ve + fade_out_s):
                u = (t - ve) / fade_out_s
                c = 0.5 * (1.0 - math.cos(math.pi * u))  # 0 -> 1
                g = min(g, duck_gain + (1.0 - duck_gain) * c)
        # Global head/tail fade (0.0-0.6s fade-in, 102.8-105.0s fade-out to silence)
        if t < 0.6:
            g *= 0.5 * (1.0 - math.cos(math.pi * (t / 0.6)))
        elif t > 102.8:
            u = min(1.0, (t - 102.8) / 2.2)
            g *= 0.5 * (1.0 + math.cos(math.pi * u))
        ctrl_env[ci] = g

    for i in range(TOTAL_SAMPLES):
        g = ctrl_env[i // step_samp]
        bed_l[i] *= g
        bed_r[i] *= g

    return bed_l, bed_r


def build_42_cues_input(shots_by_id: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Construct the exact 42 word-anchored cues matching the previous cues.resolved.json
    with wide shot-anchored within bounds so resolve_word_cues.py resolves 42/42 cleanly.
    """
    def win(shot_id: str) -> List[float]:
        sh = shots_by_id[shot_id]
        return [round(max(0.0, float(sh["startSec"]) - 0.8), 2), round(min(105.0, float(sh["endSec"]) + 2.2), 2)]

    vo_entries = [
        ("VO-01", "SHOT-01", "ACT-01", "一千多"),
        ("VO-02", "SHOT-02", "ACT-01", "诗人"),
        ("VO-03", "SHOT-03", "ACT-01", "它"),
        ("VO-04", "SHOT-04", "ACT-01", "今天"),
        ("VO-05", "SHOT-05", "ACT-02", "鹿"),
        ("VO-06", "SHOT-06", "ACT-02", "空"),
        ("VO-07", "SHOT-07", "ACT-02", "但"),
        ("VO-08", "SHOT-08", "ACT-02", "返"),
        ("VO-09", "SHOT-09", "ACT-02", "复"),
        ("VO-10", "SHOT-10", "ACT-03", "空荡荡"),
        ("VO-11", "SHOT-11", "ACT-03", "远处"),
        ("VO-12", "SHOT-13", "ACT-03", "人声"),
        ("VO-13", "SHOT-14", "ACT-03", "后"),
        ("VO-14", "SHOT-15", "ACT-03", "太阳"),
        ("VO-15", "SHOT-16", "ACT-03", "悄悄"),
        ("VO-16", "SHOT-17", "ACT-03", "刚好"),
        ("VO-17", "SHOT-19", "ACT-04", "王维"),
        ("VO-18", "SHOT-20", "ACT-04", "傍晚"),
        ("VO-19", "SHOT-21", "ACT-04", "只"),
        ("VO-20", "SHOT-22", "ACT-04", "于是"),
    ]
    cues: List[Dict[str, Any]] = []
    for vo_id, sh_id, act_id, say in vo_entries:
        cues.append(
            {
                "id": f"vo-entry-{vo_id}",
                "say": say,
                "within": win(sh_id),
                "occ": 1,
                "edge": "start",
                "offsetSec": 0.0,
                "action": f"VO entry for {vo_id} ({sh_id}, {act_id})",
            }
        )

    keyword_cues = [
        ("kw-wangchuan", "辋川", "SHOT-01", "Title/geography anchor: 辋川 Wǎngchuān (SHOT-01)"),
        ("kw-wangwei-intro", "王维", "SHOT-02", "Poet introduction: 王维 (SHOT-02)"),
        ("kw-luzhai-intro", "鹿柴", "SHOT-03", "PhoneticGuard anchor: 鹿柴 Lù Zhài (SHOT-03)"),
        ("kw-beam-intro", "一束光", "SHOT-04", "Visual motif intro: 一束光 (SHOT-04)"),
        ("poem-title-luzhai", "鹿柴", "SHOT-05", "Poem title: 鹿柴 Lù Zhài (SHOT-05)"),
        ("poem-poet-wangwei", "王维", "SHOT-05", "Poem author: 王维 (SHOT-05)"),
        ("poem-L1-kongshan", "空山", "SHOT-06", "Poem Line 1 start: 空山 (SHOT-06)"),
        ("poem-L1-bujianren", "不见人", "SHOT-06", "Poem Line 1 end: 不见人 (SHOT-06)"),
        ("poem-L2-danwen", "但闻", "SHOT-07", "Poem Line 2 start: 但闻 (SHOT-07)"),
        ("poem-L2-renyuxiang", "人语响", "SHOT-07", "Poem Line 2 echo trigger: 人语响 (SHOT-07)"),
        ("poem-L3-fanjing", "返景", "SHOT-08", "Poem Line 3 DEC-006 anchor: 返景 fǎn jǐng (SHOT-08)"),
        ("poem-L3-rushenlin", "入深林", "SHOT-08", "Poem Line 3 god-ray beam: 入深林 (SHOT-08)"),
        ("poem-L4-fuzhao", "复照", "SHOT-09", "Poem Line 4 anchor: 复照 fù zhào (SHOT-09)"),
        ("poem-L4-qingtai", "青苔上", "SHOT-09", "Poem Line 4 moss glow: 青苔上 (SHOT-09)"),
        ("kw-yishengchenjing", "以声衬静", "SHOT-13", "Poetic concept callout: 以声衬静 (SHOT-13)"),
        ("kw-fanjing-riguang", "日光", "SHOT-14", "DEC-006 explanation: 返景的景就是日光 (SHOT-14)"),
        ("kw-yuguang-shenlin", "深林", "SHOT-15", "Sunbeam entering forest: 深林 (SHOT-15)"),
        ("kw-lutiyin", "鹿蹄印", "SHOT-16", "Deer hoofprint macro cue: 鹿蹄印 (SHOT-16)"),
        ("kw-qingtai-dianliang", "青苔", "SHOT-17", "Moss illumination cue: 青苔 (SHOT-17)"),
        ("kw-dahuajia", "大画家", "SHOT-19", "Poet-painter story cue: 大画家 (SHOT-19)"),
        ("kw-guangying", "光影", "SHOT-21", "Shifting light-shadow cue: 光影 (SHOT-21)"),
        ("kw-shizhongyouhua", "诗中有画", "SHOT-22", "Closing theme cue: 诗中有画 (SHOT-22)"),
    ]
    for cid, say, sh_id, action in keyword_cues:
        cues.append(
            {
                "id": cid,
                "say": say,
                "within": win(sh_id),
                "occ": 1,
                "edge": "start",
                "offsetSec": 0.0,
                "action": action,
            }
        )
    return cues


def main() -> None:
    sb = json.loads(STORYBOARD_PATH.read_text(encoding="utf-8"))
    shots = sb["shots"]
    shots_by_id = {sh["shotId"]: sh for sh in shots}

    voice_l = [0.0] * TOTAL_SAMPLES
    voice_r = [0.0] * TOTAL_SAMPLES

    all_words: List[Dict[str, Any]] = []
    voice_intervals: List[Tuple[float, float]] = []
    shot_reports: List[Dict[str, Any]] = []

    prev_vo_end = 0.0
    total_est_speech = 0.0
    total_actual_speech = 0.0
    within_count = 0
    exceeds_window_count = 0
    exceeds_est_count = 0
    max_delta_entry = {"voSegmentId": None, "shotId": None, "deltaVsShotWindowSec": -999.0}

    print(f"Synthesizing 20 VO segments across 24 shots (105.0s) via Doubao Seed-TTS 2.0...", flush=True)

    for sh in shots:
        shot_id = sh["shotId"]
        act_id = sh["actId"]
        sh_start = float(sh["startSec"])
        sh_end = float(sh["endSec"])
        sh_dur = float(sh["durationSec"])
        ad = sh["audioDesign"]
        vo_id = ad.get("voId")
        vo_text = (ad.get("voText") or "").strip()

        if not vo_id or not vo_text:
            shot_reports.append(
                {
                    "shotId": shot_id,
                    "actId": act_id,
                    "shotStartSec": sh_start,
                    "shotEndSec": sh_end,
                    "shotDurationSec": sh_dur,
                    "type": "silent_breath",
                    "voSegmentId": None,
                    "actualSpeechDurationSec": 0.0,
                    "placedStartSec": None,
                    "placedEndSec": None,
                    "exceedsShotWindow": False,
                    "deltaVsShotWindowSec": 0.0,
                }
            )
            continue

        est_in = float(ad["voInSec"])
        est_out = float(ad["voOutSec"])
        est_dur = round(est_out - est_in, 3)
        total_est_speech += est_dur

        samples, sub_records, speaker = synthesize_vo_segment(vo_id, vo_text)
        actual_dur = len(samples) / float(SAMPLE_RATE)
        total_actual_speech += actual_dur

        # Compute clean placement inside shot window without ever overlapping previous VO
        min_start = max(sh_start + 0.12, prev_vo_end + 0.28)
        preferred_start = max(est_in, min_start)
        if preferred_start + actual_dur > sh_end - 0.10:
            placed_start = min_start
        else:
            placed_start = preferred_start

        # Ensure never exceeds 104.5s
        if placed_start + actual_dur > TOTAL_DURATION_SEC - 0.5:
            placed_start = max(prev_vo_end + 0.2, TOTAL_DURATION_SEC - 0.5 - actual_dur)

        placed_end = placed_start + actual_dur
        prev_vo_end = placed_end
        voice_intervals.append((placed_start, placed_end))

        # Place samples onto stereo timeline
        i0 = int(round(placed_start * SAMPLE_RATE))
        for k, val in enumerate(samples):
            idx = i0 + k
            if 0 <= idx < TOTAL_SAMPLES:
                voice_l[idx] += val
                voice_r[idx] += val

        # Build word/char timestamps
        is_poem = vo_id in ("VO-05", "VO-06", "VO-07", "VO-08", "VO-09")
        for sub_text, api_words, lead_trim_s, sub_dur_s, offset_s in sub_records:
            entries = build_char_entries(
                text=sub_text,
                api_words=api_words,
                lead_trim_s=lead_trim_s,
                seg_dur_s=sub_dur_s,
                placed_start_s=placed_start + offset_s,
                vo_id=vo_id,
                shot_id=shot_id,
                force_single_char=is_poem,
            )
            all_words.extend(entries)

        delta_vs_win = round(placed_end - sh_end, 3)
        exceeds_win = delta_vs_win > 0.001
        if exceeds_win:
            exceeds_window_count += 1
        else:
            within_count += 1
        if actual_dur > est_dur + 0.001:
            exceeds_est_count += 1
        if delta_vs_win > max_delta_entry["deltaVsShotWindowSec"]:
            max_delta_entry = {
                "voSegmentId": vo_id,
                "shotId": shot_id,
                "deltaVsShotWindowSec": delta_vs_win,
            }

        shot_reports.append(
            {
                "shotId": shot_id,
                "actId": act_id,
                "shotStartSec": sh_start,
                "shotEndSec": sh_end,
                "shotDurationSec": sh_dur,
                "type": "poem_recitation" if is_poem else "narrative_vo",
                "speaker": speaker,
                "voSegmentId": vo_id,
                "estimatedSpeechDurationSec": est_dur,
                "actualSpeechDurationSec": round(actual_dur, 3),
                "placedStartSec": round(placed_start, 3),
                "placedEndSec": round(placed_end, 3),
                "exceedsShotWindow": exceeds_win,
                "deltaVsShotWindowSec": delta_vs_win,
            }
        )
        print(
            f"  {vo_id} ({shot_id}) [{speaker.split('_')[2]}]: {actual_dur:.3f}s "
            f"@ {placed_start:.3f}-{placed_end:.3f}s (win {sh_start}-{sh_end}s, delta {delta_vs_win:+.3f}s)",
            flush=True,
        )

    # Master Pure Voice (vo-master-105s.wav & .mp3)
    with tempfile.TemporaryDirectory(prefix="luzhai_105s_") as td:
        tmp = Path(td)
        raw_vo_wav = tmp / "vo_raw_105s.wav"
        write_wav_stereo_float(voice_l, voice_r, raw_vo_wav)

        vo_wav = AUDIO_DIR / "vo-master-105s.wav"
        vo_mp3 = AUDIO_DIR / "vo-master-105s.mp3"
        vo_master = doubao_tts.master_broadcast(
            in_wav=raw_vo_wav,
            out_mp3=vo_mp3,
            out_wav=vo_wav,
            target_lufs=-14.0,
            target_tp=-1.5,
            target_lra=7.0,
            sample_rate=SAMPLE_RATE,
        )

        # Build Minimal Clean Preview Mix (preview-mix-105s.wav & .mp3)
        bed_l, bed_r = build_minimal_ambient_bed(voice_intervals)
        mix_l = [voice_l[i] + bed_l[i] for i in range(TOTAL_SAMPLES)]
        mix_r = [voice_r[i] + bed_r[i] for i in range(TOTAL_SAMPLES)]
        raw_mix_wav = tmp / "mix_raw_105s.wav"
        write_wav_stereo_float(mix_l, mix_r, raw_mix_wav)

        mix_wav = AUDIO_DIR / "preview-mix-105s.wav"
        mix_mp3 = AUDIO_DIR / "preview-mix-105s.mp3"
        mix_master = doubao_tts.master_broadcast(
            in_wav=raw_mix_wav,
            out_mp3=mix_mp3,
            out_wav=mix_wav,
            target_lufs=-14.0,
            target_tp=-1.5,
            target_lra=8.0,
            sample_rate=SAMPLE_RATE,
        )

        # Write words.json
        words_obj = {
            "schemaVersion": 1,
            "episodeId": "wang-wei-lu-zhai",
            "versionLabel": "v3 105s 学生启蒙精细版（DEC-009 豆包2.0双声线）",
            "phoneticStandard": "DEC-006 (鹿柴 Lù Zhài / 返景 fǎn jǐng / 辋川 Wǎngchuān / 青苔 qīng tái)",
            "fps": 24,
            "totalDurationSec": TOTAL_DURATION_SEC,
            "voice": f"dual:{NARRATOR_SPEAKER}+{POEM_SPEAKER}",
            "segmentCount": 20,
            "wordCount": len(all_words),
            "words": all_words,
        }
        words_path = AUDIO_DIR / "words.json"
        words_path.write_text(json.dumps(words_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        # Write cues input and run resolve_word_cues.py --fps 24
        cues_in = tmp / "cues.input.json"
        cues_in.write_text(
            json.dumps({"cues": build_42_cues_input(shots_by_id)}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        cues_out = AUDIO_DIR / "cues.resolved.json"
        res_proc = subprocess.run(
            [
                sys.executable,
                str(RESOLVE_SCRIPT),
                "--words",
                str(words_path),
                "--cues",
                str(cues_in),
                "--out",
                str(cues_out),
                "--fps",
                "24",
            ],
            capture_output=True,
            text=True,
        )
        print("resolve_word_cues stdout:", res_proc.stdout.strip())
        if res_proc.stderr.strip():
            print("resolve_word_cues stderr:", res_proc.stderr.strip())
        if res_proc.returncode != 0:
            raise RuntimeError(f"resolve_word_cues.py failed with exit {res_proc.returncode}")

    # Write timing-delta-report.json
    delta_obj = {
        "schemaVersion": 1,
        "episodeId": "wang-wei-lu-zhai",
        "versionLabel": "v3 105s 学生启蒙精细版（24 镜｜20 VO｜4 留白呼吸镜｜DEC-009 豆包2.0双声线）",
        "phoneticStandard": "DEC-006 (鹿柴 Lù Zhài / 返景 fǎn jǐng)",
        "fps": 24,
        "storyboardTotalDurationSec": TOTAL_DURATION_SEC,
        "storyboardTotalFrames": TOTAL_FRAMES_24FPS,
        "actualAudioTotalDurationSec": TOTAL_DURATION_SEC,
        "voice": f"dual:{NARRATOR_SPEAKER}+{POEM_SPEAKER}",
        "summary": {
            "totalShots": len(shots),
            "silentBreathShots": 4,
            "totalVoSegments": 20,
            "withinShotWindowCount": within_count,
            "exceedsShotWindowCount": exceeds_window_count,
            "exceedsEstimatedSpeechCount": exceeds_est_count,
            "maxDeltaVsShotWindow": max_delta_entry,
            "totalEstimatedSpeechSec": round(total_est_speech, 3),
            "totalActualSpeechSec": round(total_actual_speech, 3),
        },
        "shots": shot_reports,
    }
    delta_path = AUDIO_DIR / "timing-delta-report.json"
    delta_path.write_text(json.dumps(delta_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    usage_now = doubao_tts.load_usage(USAGE_PATH)
    summary = {
        "voMaster": vo_master,
        "previewMix": mix_master,
        "wordCount": len(all_words),
        "timingSummary": delta_obj["summary"],
        "usage": {
            "usedChars": usage_now["usedChars"],
            "quotaChars": usage_now["quotaChars"],
            "remainingChars": usage_now["remainingChars"],
            "percentUsed": usage_now["percentUsed"],
            "alertTriggered": usage_now["alertTriggered"],
        },
    }
    print("=== BUILD SUMMARY ===")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
