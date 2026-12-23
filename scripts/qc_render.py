#!/usr/bin/env python3
"""Pixel-level & DEC-010/DEC-012 render QC inspector for Poetry Cinema (诗境).

Directly inspects a rendered .mp4 via ffprobe + ffmpeg + numpy:
  - Video resolution, fps, duration, codec, frame count, faststart (moov before mdat)
  - Audio stream presence, sample rate, channels, EBU R128 integrated LUFS & true peak
  - Black frames (mean luma < threshold)
  - 1-2 frame flash frames (transient luma spike/dip returning within 2 frames)
  - Frozen static stretches (consecutive near-zero MAD >= freeze_sec)
  - DEC-010: Karaoke subtitle file audit (.ass/.srt) + rendered lower-third scrim contrast
             & edge-margin clipping/truncation check
  - DEC-012: 35mm filmic micro-grain/texture floor, anti-CG oversaturation & specular blowout
             check, plus 4-7s anti-visual-fatigue scene/shot cadence check (video + storyboard)
"""

from __future__ import annotations

import argparse
import json
import re
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np


def run_ffprobe(video_path: Path) -> dict[str, Any]:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_format", "-show_streams",
        "-print_format", "json",
        str(video_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


def check_mp4_faststart(video_path: Path) -> bool | None:
    """Return True if moov atom precedes mdat atom in MP4 container."""
    try:
        atoms: list[str] = []
        size_total = video_path.stat().st_size
        with open(video_path, "rb") as f:
            pos = 0
            while pos < size_total and len(atoms) < 16:
                f.seek(pos)
                hdr = f.read(8)
                if len(hdr) < 8:
                    break
                sz, name = struct.unpack(">I4s", hdr)
                name_s = name.decode("latin1", errors="replace")
                if sz == 1:
                    ext = f.read(8)
                    if len(ext) < 8:
                        break
                    sz = struct.unpack(">Q", ext)[0]
                elif sz == 0:
                    sz = size_total - pos
                atoms.append(name_s)
                if sz < 8:
                    break
                pos += sz
        if "moov" in atoms and "mdat" in atoms:
            return atoms.index("moov") < atoms.index("mdat")
        return None
    except OSError:
        return None


def parse_fps(rate_str: str) -> float:
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        return float(num) / float(den) if float(den) != 0 else 0.0
    return float(rate_str)


def measure_audio_ebur128(video_path: Path) -> dict[str, Any]:
    cmd = [
        "ffmpeg", "-nostats", "-i", str(video_path),
        "-filter_complex", "ebur128=peak=true",
        "-f", "null", "-",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    stderr = res.stderr
    summary_part = stderr.split("Summary:")[-1] if "Summary:" in stderr else stderr

    i_match = re.search(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", summary_part)
    lra_match = re.search(r"LRA:\s*(-?\d+(?:\.\d+)?)\s*LU", summary_part)
    tp_match = re.search(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", summary_part)
    return {
        "integratedLufs": float(i_match.group(1)) if i_match else None,
        "loudnessRangeLu": float(lra_match.group(1)) if lra_match else None,
        "truePeakDbfs": float(tp_match.group(1)) if tp_match else None,
    }


def analyze_video_frames(
    video_path: Path,
    fps: float,
    scale_w: int = 160,
    scale_h: int = 90,
    black_thresh: float = 8.0,
    flash_delta: float = 28.0,
    freeze_mad: float = 0.15,
    freeze_min_sec: float = 1.5,
) -> tuple[dict[str, Any], np.ndarray]:
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(video_path),
        "-vf", f"scale={scale_w}:{scale_h},format=gray",
        "-f", "rawvideo", "-pix_fmt", "gray", "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, check=True)
    raw = proc.stdout
    frame_size = scale_w * scale_h
    n_frames = len(raw) // frame_size
    if n_frames == 0:
        empty = np.zeros((0, scale_h, scale_w), dtype=np.uint8)
        return {"framesAnalyzed": 0, "blackFrames": [], "flashFrames": [], "frozenStretches": []}, empty

    arr = np.frombuffer(raw[: n_frames * frame_size], dtype=np.uint8).reshape((n_frames, scale_h, scale_w))
    means = arr.mean(axis=(1, 2))
    diffs = np.abs(arr[1:].astype(np.float32) - arr[:-1].astype(np.float32)).mean(axis=(1, 2)) if n_frames > 1 else np.array([])

    # Black frames
    black_indices = [int(i) for i in np.where(means < black_thresh)[0]]

    # 1-2 frame flash frames: sudden luma jump at i, then snaps back near pre-jump luma within 1-2 frames
    flash_frames: list[dict[str, Any]] = []
    for i in range(1, n_frames - 2):
        jump = float(means[i] - means[i - 1])
        if abs(jump) >= flash_delta:
            if abs(float(means[i + 1] - means[i - 1])) < abs(jump) * 0.35:
                flash_frames.append({"frame": i, "sec": round(i / max(fps, 1.0), 3), "durationFrames": 1, "lumaJump": round(jump, 2)})
            elif abs(float(means[i + 2] - means[i - 1])) < abs(jump) * 0.35 and abs(float(means[i + 1] - means[i])) < abs(jump) * 0.35:
                flash_frames.append({"frame": i, "sec": round(i / max(fps, 1.0), 3), "durationFrames": 2, "lumaJump": round(jump, 2)})

    # Frozen static stretches
    min_freeze_frames = max(2, int(round(freeze_min_sec * max(fps, 1.0))))
    frozen_stretches: list[dict[str, Any]] = []
    run_start: int | None = None
    for idx, mad in enumerate(diffs):
        if mad < freeze_mad:
            if run_start is None:
                run_start = idx
        else:
            if run_start is not None:
                run_len = idx - run_start + 1
                if run_len >= min_freeze_frames:
                    frozen_stretches.append({
                        "startFrame": run_start,
                        "endFrame": idx,
                        "startSec": round(run_start / max(fps, 1.0), 3),
                        "endSec": round(idx / max(fps, 1.0), 3),
                        "durationSec": round(run_len / max(fps, 1.0), 3),
                    })
                run_start = None
    if run_start is not None:
        run_len = len(diffs) - run_start + 1
        if run_len >= min_freeze_frames:
            frozen_stretches.append({
                "startFrame": run_start,
                "endFrame": len(diffs),
                "startSec": round(run_start / max(fps, 1.0), 3),
                "endSec": round(len(diffs) / max(fps, 1.0), 3),
                "durationSec": round(run_len / max(fps, 1.0), 3),
            })

    metrics = {
        "framesAnalyzed": n_frames,
        "meanLumaMin": round(float(means.min()), 2),
        "meanLumaMax": round(float(means.max()), 2),
        "meanLumaAvg": round(float(means.mean()), 2),
        "frameDiffMadAvg": round(float(diffs.mean()), 3) if len(diffs) else 0.0,
        "frameDiffMadMax": round(float(diffs.max()), 3) if len(diffs) else 0.0,
        "blackFrameCount": len(black_indices),
        "blackFramesSample": black_indices[:10],
        "flashFrameCount": len(flash_frames),
        "flashFrames": flash_frames[:10],
        "frozenStretchCount": len(frozen_stretches),
        "frozenStretches": frozen_stretches,
    }
    return metrics, arr


def _parse_ass_time(ts: str) -> float:
    h, m, s = ts.strip().split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def _parse_srt_time(ts: str) -> float:
    h, m, s = ts.strip().replace(",", ".").split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def inspect_subtitle_file_dec010(sub_path: Path, video_duration: float) -> dict[str, Any]:
    """DEC-010 static & timing audit for .ass or .srt subtitle files."""
    text = sub_path.read_text(encoding="utf-8-sig")
    ext = sub_path.suffix.lower()
    issues: list[str] = []

    if ext == ".ass":
        play_res_y = 720.0
        m_res = re.search(r"^PlayResY:\s*(\d+)", text, re.MULTILINE)
        if m_res:
            play_res_y = float(m_res.group(1))
        scale = play_res_y / 720.0

        styles: dict[str, dict[str, Any]] = {}
        dialogues: list[dict[str, Any]] = []
        for line in text.splitlines():
            if line.startswith("Style:"):
                parts = [p.strip() for p in line[6:].split(",")]
                if len(parts) >= 22:
                    styles[parts[0]] = {
                        "font": parts[1],
                        "fontsize": float(parts[2]),
                        "outline": float(parts[16]),
                        "shadow": float(parts[17]),
                        "marginL": int(parts[19]),
                        "marginR": int(parts[20]),
                        "marginV": int(parts[21]),
                    }
            elif line.startswith("Dialogue:"):
                parts = line[9:].split(",", 9)
                if len(parts) >= 10:
                    start = _parse_ass_time(parts[1])
                    end = _parse_ass_time(parts[2])
                    style_name = parts[3].strip()
                    raw = parts[9]
                    plain = re.sub(r"\{[^}]*\}", "", raw).replace("\\N", "\n").strip()
                    kf_tags = re.findall(r"\\k[fo]?(\d+)", raw)
                    dialogues.append({
                        "start": round(start, 3),
                        "end": round(end, 3),
                        "style": style_name,
                        "chars": max((len(seg) for seg in plain.split("\n")), default=0),
                        "plain": plain,
                        "hasKaraoke": len(kf_tags) > 0,
                    })

        # Font size & contrast checks (DEC-010: Narration >= 42px target 46px, Poem >= 50px target 56px @ 720p)
        for sname, st in styles.items():
            norm_size = st["fontsize"] / scale
            min_size = 50.0 if "poem" in sname.lower() else 42.0
            if norm_size < min_size:
                issues.append(f"DEC-010 font size too small for style '{sname}': {st['fontsize']}px (norm {norm_size:.1f}px < {min_size}px)")
            if st["outline"] < 2.0:
                issues.append(f"DEC-010 outline too thin for style '{sname}': {st['outline']} < 2.0")
            if st["shadow"] < 1.0:
                issues.append(f"DEC-010 shadow too weak for style '{sname}': {st['shadow']} < 1.0")
            if st["marginL"] < 64 or st["marginR"] < 64:
                issues.append(f"DEC-010 horizontal margin tight for style '{sname}': L={st['marginL']}, R={st['marginR']} (<64)")

        max_chars = max((d["chars"] for d in dialogues), default=0)
        long_lines = [d["plain"] for d in dialogues if d["chars"] > 20]
        if long_lines:
            issues.append(f"DEC-010 {len(long_lines)} line(s) exceed 20-char single-line limit (max={max_chars})")

        non_mono = sum(1 for i in range(1, len(dialogues)) if dialogues[i]["start"] < dialogues[i - 1]["start"])
        overlaps = sum(1 for i in range(1, len(dialogues)) if dialogues[i]["start"] < dialogues[i - 1]["end"] - 0.02)
        missing_kf = sum(1 for d in dialogues if not d["hasKaraoke"])
        last_end = max((d["end"] for d in dialogues), default=0.0)
        first_start = min((d["start"] for d in dialogues), default=0.0)

        if non_mono > 0:
            issues.append(f"DEC-010 non-monotonic subtitle timestamps: {non_mono}")
        if overlaps > 0:
            issues.append(f"DEC-010 overlapping subtitle lines (>20ms): {overlaps}")
        if missing_kf > 0:
            issues.append(f"DEC-010 {missing_kf} dialogue line(s) missing karaoke \\kf/\\k word-highlight tags")
        if video_duration > 0 and last_end > video_duration + 0.15:
            issues.append(f"DEC-010 subtitle end ({last_end:.2f}s) overruns video duration ({video_duration:.2f}s)")

        return {
            "format": "ass",
            "path": str(sub_path),
            "playResY": int(play_res_y),
            "styles": styles,
            "dialogueCount": len(dialogues),
            "firstStartSec": first_start,
            "lastEndSec": last_end,
            "maxLineChars": max_chars,
            "nonMonotonicStarts": non_mono,
            "overlapsGt20ms": overlaps,
            "karaokeCoverageRatio": round((len(dialogues) - missing_kf) / max(len(dialogues), 1), 3),
            "status": "PASS" if not issues else "WARN",
            "issues": issues,
        }

    # Basic .srt fallback
    blocks = re.split(r"\r?\n\r?\n", text.strip())
    entries = []
    for blk in blocks:
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if len(lines) >= 2:
            ts_line = next((ln for ln in lines if "-->" in ln), None)
            if ts_line:
                s_str, e_str = ts_line.split("-->")
                idx = lines.index(ts_line)
                body = "\n".join(lines[idx + 1:])
                entries.append({
                    "start": round(_parse_srt_time(s_str), 3),
                    "end": round(_parse_srt_time(e_str), 3),
                    "chars": max((len(seg) for seg in body.split("\n")), default=0),
                })
    max_chars = max((e["chars"] for e in entries), default=0)
    if max_chars > 20:
        issues.append(f"DEC-010 SRT line exceeds 20 chars (max={max_chars})")
    issues.append("DEC-010 SRT format lacks ASS karaoke \\kf word-highlight tags")
    return {
        "format": "srt",
        "path": str(sub_path),
        "dialogueCount": len(entries),
        "firstStartSec": min((e["start"] for e in entries), default=0.0),
        "lastEndSec": max((e["end"] for e in entries), default=0.0),
        "maxLineChars": max_chars,
        "status": "WARN",
        "issues": issues,
    }


def analyze_dec010_and_dec012_pixels(
    video_path: Path,
    width: int,
    height: int,
    sample_fps: float = 1.0,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Sample full-res RGB frames at sample_fps for DEC-010 (subtitle band contrast/clipping)
    and DEC-012 (35mm filmic micro-grain/texture & anti-CG-plastic saturation/specular checks).
    """
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(video_path),
        "-vf", f"fps={sample_fps}",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, check=True)
    raw = proc.stdout
    frame_bytes = width * height * 3
    n_frames = len(raw) // frame_bytes
    if n_frames == 0:
        empty_sub = {"sampledFrames": 0, "status": "WARN", "issues": ["No frames sampled for DEC-010"]}
        empty_film = {"sampledFrames": 0, "status": "WARN", "issues": ["No frames sampled for DEC-012"]}
        return empty_sub, empty_film

    frames = np.frombuffer(raw[: n_frames * frame_bytes], dtype=np.uint8).reshape((n_frames, height, width, 3))

    # Region boundaries
    sub_y0, sub_y1 = int(height * 0.78), int(height * 0.96)
    edge_x = max(8, int(width * 0.04))
    mid_y0, mid_y1 = int(height * 0.08), int(height * 0.74)

    sub_bg_medians: list[float] = []
    sub_contrasts: list[float] = []
    edge_clip_frames: list[int] = []
    frames_with_sub_glyphs = 0

    hf_stds: list[float] = []
    mean_sats: list[float] = []
    hyper_sat_ratios: list[float] = []
    specular_ratios: list[float] = []
    non_black_count = 0

    for i in range(n_frames):
        rgb = frames[i].astype(np.float32)
        luma = 0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]
        frame_mean = float(luma.mean())
        if frame_mean < 12.0:
            # Skip intentional black / deep fade frames
            continue
        non_black_count += 1

        # --- DEC-010 Rendered Subtitle Band ---
        band_luma = luma[sub_y0:sub_y1, :]
        band_rgb = rgb[sub_y0:sub_y1, :]
        bg_med = float(np.median(band_luma))
        sub_bg_medians.append(bg_med)

        # Detect bright subtitle glyph pixels (ivory #EAE6DC or warm Tang gold #FFD166)
        bright_mask = (band_luma > 175.0) & (band_rgb[:, :, 0] > 180.0) & (band_rgb[:, :, 1] > 155.0)
        bright_count = int(bright_mask.sum())
        if bright_count >= 120:
            frames_with_sub_glyphs += 1
            fg_p95 = float(np.percentile(band_luma[bright_mask], 95))
            # WCAG-like relative luminance contrast ratio using sRGB approximation
            l1 = (fg_p95 / 255.0) ** 2.2
            l2 = (bg_med / 255.0) ** 2.2
            cr = (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)
            sub_contrasts.append(cr)

            # Check horizontal edge-margin clipping (left 4% or right 4% of subtitle band)
            left_bright = int(bright_mask[:, :edge_x].sum())
            right_bright = int(bright_mask[:, -edge_x:].sum())
            if left_bright > 15 or right_bright > 15:
                edge_clip_frames.append(i)

        # --- DEC-012 35mm Filmic Texture & Anti-CG-Plastic (mid-frame excluding subtitle band) ---
        mid_luma = luma[mid_y0:mid_y1, :]
        # Discrete 2D Laplacian high-frequency micro-texture energy (35mm grain + organic detail)
        lap = (
            -4.0 * mid_luma[1:-1, 1:-1]
            + mid_luma[:-2, 1:-1]
            + mid_luma[2:, 1:-1]
            + mid_luma[1:-1, :-2]
            + mid_luma[1:-1, 2:]
        )
        hf_stds.append(float(np.std(lap)))

        mid_rgb = rgb[mid_y0:mid_y1, :]
        cmax = mid_rgb.max(axis=2)
        cmin = mid_rgb.min(axis=2)
        sat = np.where(cmax > 1.0, (cmax - cmin) / np.maximum(cmax, 1.0), 0.0)
        val = cmax / 255.0
        mean_sats.append(float(sat.mean()))
        hyper_sat_ratios.append(float(((sat > 0.75) & (val > 0.35)).mean()))
        specular_ratios.append(float(((mid_rgb[:, :, 0] > 248) & (mid_rgb[:, :, 1] > 248) & (mid_rgb[:, :, 2] > 248)).mean()))

    # Summarize DEC-010 rendered band
    dec010_issues: list[str] = []
    avg_bg_med = round(float(np.mean(sub_bg_medians)), 2) if sub_bg_medians else 0.0
    min_cr = round(float(np.min(sub_contrasts)), 2) if sub_contrasts else None
    avg_cr = round(float(np.mean(sub_contrasts)), 2) if sub_contrasts else None

    if avg_bg_med > 95.0:
        dec010_issues.append(f"DEC-010 lower-third scrim too bright (median luma {avg_bg_med} > 95)")
    if min_cr is not None and min_cr < 4.5:
        dec010_issues.append(f"DEC-010 subtitle contrast ratio below 4.5:1 (min={min_cr}:1)")
    if edge_clip_frames:
        dec010_issues.append(f"DEC-010 potential horizontal subtitle edge clipping on {len(edge_clip_frames)} sampled frame(s)")

    dec010_rendered = {
        "sampledFrames": n_frames,
        "nonBlackFrames": non_black_count,
        "framesWithSubtitleGlyphs": frames_with_sub_glyphs,
        "lowerThirdMedianLumaAvg": avg_bg_med,
        "subtitleContrastRatioAvg": avg_cr,
        "subtitleContrastRatioMin": min_cr,
        "edgeClipFrameCount": len(edge_clip_frames),
        "edgeClipSampledSec": edge_clip_frames[:10],
        "status": "PASS" if not dec010_issues else "WARN",
        "issues": dec010_issues,
    }

    # Summarize DEC-012 filmic texture & anti-CG-plastic
    dec012_issues: list[str] = []
    hf_avg = round(float(np.mean(hf_stds)), 2) if hf_stds else 0.0
    hf_min = round(float(np.min(hf_stds)), 2) if hf_stds else 0.0
    sat_avg = round(float(np.mean(mean_sats)), 3) if mean_sats else 0.0
    hyper_sat_avg = round(float(np.mean(hyper_sat_ratios)), 4) if hyper_sat_ratios else 0.0
    spec_avg = round(float(np.mean(specular_ratios)), 4) if specular_ratios else 0.0

    if hf_avg < 4.0:
        dec012_issues.append(f"DEC-012 overly smooth/plastic texture (avg high-freq Laplacian std={hf_avg} < 4.0)")
    if sat_avg > 0.45:
        dec012_issues.append(f"DEC-012 oversaturated palette for 35mm filmic look (mean saturation={sat_avg} > 0.45)")
    if hyper_sat_avg > 0.05:
        dec012_issues.append(f"DEC-012 hyper-saturated CGI-like pixels too high ({hyper_sat_avg*100:.2f}% > 5.0%)")
    if spec_avg > 0.03:
        dec012_issues.append(f"DEC-012 excessive specular highlight blowout ({spec_avg*100:.2f}% > 3.0%)")

    dec012_filmic = {
        "sampledFrames": non_black_count,
        "microTextureLaplacianStdAvg": hf_avg,
        "microTextureLaplacianStdMin": hf_min,
        "meanSaturation": sat_avg,
        "hyperSaturationPixelRatio": hyper_sat_avg,
        "specularBlowoutPixelRatio": spec_avg,
        "status": "PASS" if not dec012_issues else "WARN",
        "issues": dec012_issues,
    }
    return dec010_rendered, dec012_filmic


def analyze_dec012_cadence(
    gray_arr: np.ndarray,
    fps: float,
    duration_sec: float,
    min_cadence_sec: float = 4.0,
    max_cadence_sec: float = 7.0,
    tail_grace_sec: float = 2.5,
    storyboard_path: Path | None = None,
) -> dict[str, Any]:
    """DEC-012 anti-visual-fatigue shot/scene cadence check (target: 4-7s scene changes).

    Uses 1.0s-spaced spatial grid dissimilarity on the 160x90 grayscale frames to detect both
    hard cuts and 0.40s xfade cross-dissolves, plus optional storyboard JSON duration check.
    """
    issues: list[str] = []
    n_frames = gray_arr.shape[0]
    step = max(1, int(round(fps * 0.5)))  # 0.5s temporal stride catches 0.4s xfades cleanly
    gap = max(1, int(round(fps * 1.0)))   # compare t vs t+1.0s to bridge 0.4s dissolves

    # Downsample 160x90 into 16x9 spatial blocks (ignoring bottom 20% subtitle strip)
    crop_h = int(gray_arr.shape[1] * 0.78)
    valid_h = (crop_h // 9) * 9
    valid_w = (gray_arr.shape[2] // 16) * 16
    sub = gray_arr[:, :valid_h, :valid_w].reshape(n_frames, 9, valid_h // 9, 16, valid_w // 16).mean(axis=(2, 4))
    # Normalize each frame descriptor to remove pure exposure drift
    sub_centered = sub - sub.mean(axis=(1, 2), keepdims=True)
    norms = np.linalg.norm(sub_centered.reshape(n_frames, -1), axis=1, keepdims=True)
    norms = np.maximum(norms, 1e-5)
    desc = sub_centered.reshape(n_frames, -1) / norms

    # Compute cosine distance between frame i and frame i+gap
    dists: list[tuple[float, float]] = []
    for i in range(0, max(0, n_frames - gap), step):
        # Ignore tail fade-to-black
        t_sec = (i + gap / 2.0) / max(fps, 1.0)
        if t_sec > max(0.0, duration_sec - tail_grace_sec):
            break
        cos_sim = float(np.dot(desc[i], desc[i + gap]))
        dists.append((t_sec, 1.0 - cos_sim))

    # Peak-pick transitions where cosine distance >= 0.22 and is local maximum within +/- 1.5s
    transitions: list[float] = []
    for idx, (t_sec, d) in enumerate(dists):
        if d < 0.22:
            continue
        win = dists[max(0, idx - 3) : min(len(dists), idx + 4)]
        if d >= max(w[1] for w in win) - 1e-6:
            if not transitions or (t_sec - transitions[-1]) >= 2.0:
                transitions.append(round(t_sec, 2))

    effective_end = max(0.0, duration_sec - tail_grace_sec)
    boundaries = [0.0] + transitions + [round(effective_end, 2)]
    intervals = [round(boundaries[i + 1] - boundaries[i], 2) for i in range(len(boundaries) - 1) if boundaries[i + 1] > boundaries[i] + 0.5]

    mean_iv = round(float(np.mean(intervals)), 2) if intervals else round(effective_end, 2)
    max_iv = round(float(np.max(intervals)), 2) if intervals else round(effective_end, 2)
    over_max = [iv for iv in intervals if iv > max_cadence_sec + 1.5]
    soft_over = [iv for iv in intervals if max_cadence_sec < iv <= max_cadence_sec + 1.5]

    if over_max:
        issues.append(
            f"DEC-012 detected {len(over_max)} visual stretch(es) > {max_cadence_sec + 1.5:.1f}s without scene change (max={max_iv}s; target 4-7s)"
        )
    elif mean_iv > max_cadence_sec:
        issues.append(f"DEC-012 mean scene-change interval ({mean_iv}s) exceeds {max_cadence_sec:.1f}s target")

    storyboard_result: dict[str, Any] | None = None
    if storyboard_path and storyboard_path.exists():
        sb = json.loads(storyboard_path.read_text(encoding="utf-8"))
        shots = sb.get("shots", sb if isinstance(sb, list) else [])
        durations: list[tuple[str, float]] = []
        for idx, sh in enumerate(shots):
            if not isinstance(sh, dict):
                continue
            sid = str(sh.get("id") or sh.get("shotId") or f"S{idx+1:02d}")
            dur = sh.get("durationSec") or sh.get("duration")
            if dur is None and "startSec" in sh and "endSec" in sh:
                dur = float(sh["endSec"]) - float(sh["startSec"])
            if dur is not None:
                durations.append((sid, round(float(dur), 3)))
        sb_over = [(sid, d) for sid, d in durations if d > max_cadence_sec]
        sb_under = [(sid, d) for sid, d in durations if d < min_cadence_sec]
        storyboard_result = {
            "path": str(storyboard_path),
            "shotCount": len(durations),
            "meanDurationSec": round(float(np.mean([d for _, d in durations])), 2) if durations else None,
            "overMaxShots": [{"id": s, "durationSec": d} for s, d in sb_over],
            "underMinShots": [{"id": s, "durationSec": d} for s, d in sb_under],
        }
        if sb_over:
            issues.append(f"DEC-012 storyboard has {len(sb_over)} shot(s) > {max_cadence_sec:.1f}s")

    return {
        "targetRangeSec": [min_cadence_sec, max_cadence_sec],
        "tailGraceSec": tail_grace_sec,
        "detectedTransitionCount": len(transitions),
        "detectedTransitionsSec": transitions,
        "detectedIntervalsSec": intervals,
        "meanIntervalSec": mean_iv,
        "maxIntervalSec": max_iv,
        "softExceed7to8_5sCount": len(soft_over),
        "hardExceedGt8_5sCount": len(over_max),
        "storyboard": storyboard_result,
        "status": "PASS" if not issues else "WARN",
        "issues": issues,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Pixel-level + DEC-010/DEC-012 render QC inspector for Poetry Cinema MP4s."
    )
    parser.add_argument("video", type=Path, help="Path to rendered MP4 file")
    parser.add_argument("--out", type=Path, help="Optional JSON report output path")
    parser.add_argument("--subtitles", type=Path, help="Optional .ass/.srt subtitle file for DEC-010 inspection")
    parser.add_argument("--storyboard", type=Path, help="Optional storyboard JSON for DEC-012 shot-cadence inspection")
    parser.add_argument("--sample-fps", type=float, default=1.0, help="Sampling FPS for DEC-010/DEC-012 full-res visual QC (default: 1.0)")
    parser.add_argument("--min-cadence-sec", type=float, default=4.0, help="DEC-012 minimum target shot interval in seconds (default: 4.0)")
    parser.add_argument("--max-cadence-sec", type=float, default=7.0, help="DEC-012 maximum target shot interval in seconds (default: 7.0)")
    parser.add_argument("--strict-gates", action="store_true", help="Exit with code 2 if any QC or DEC-010/DEC-012 gate issues are found")
    args = parser.parse_args()

    if not args.video.exists():
        print(f"ERROR: video file not found: {args.video}", file=sys.stderr)
        return 1

    probe = run_ffprobe(args.video)
    streams = probe.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fmt = probe.get("format", {})

    if not v_stream:
        print("ERROR: no video stream found", file=sys.stderr)
        return 1

    width = int(v_stream.get("width", 0))
    height = int(v_stream.get("height", 0))
    fps = parse_fps(v_stream.get("avg_frame_rate") or v_stream.get("r_frame_rate") or "24/1")
    duration = float(fmt.get("duration") or v_stream.get("duration") or 0.0)
    size_bytes = args.video.stat().st_size
    size_mb = round(size_bytes / (1024 * 1024), 4)
    faststart = check_mp4_faststart(args.video)

    audio_metrics = measure_audio_ebur128(args.video) if a_stream else None
    pixel_metrics, gray_arr = analyze_video_frames(args.video, fps=fps)

    # DEC-010 & DEC-012 checks
    dec010_rendered, dec012_filmic = analyze_dec010_and_dec012_pixels(
        args.video, width=width, height=height, sample_fps=args.sample_fps
    )
    dec010_file = inspect_subtitle_file_dec010(args.subtitles, video_duration=duration) if args.subtitles and args.subtitles.exists() else None
    dec012_cadence = analyze_dec012_cadence(
        gray_arr,
        fps=fps,
        duration_sec=duration,
        min_cadence_sec=args.min_cadence_sec,
        max_cadence_sec=args.max_cadence_sec,
        storyboard_path=args.storyboard,
    )

    issues: list[str] = []
    if pixel_metrics["flashFrameCount"] > 0:
        issues.append(f"Detected {pixel_metrics['flashFrameCount']} flash frame(s)")
    if pixel_metrics["frozenStretchCount"] > 0:
        issues.append(f"Detected {pixel_metrics['frozenStretchCount']} frozen stretch(es) >= 1.5s")
    if a_stream and audio_metrics and audio_metrics["truePeakDbfs"] is not None and audio_metrics["truePeakDbfs"] > -0.5:
        issues.append(f"Audio true peak hot: {audio_metrics['truePeakDbfs']} dBFS")
    if faststart is False:
        issues.append("MP4 container missing +faststart (moov atom after mdat)")

    issues.extend(dec010_rendered.get("issues", []))
    if dec010_file:
        issues.extend(dec010_file.get("issues", []))
    issues.extend(dec012_filmic.get("issues", []))
    issues.extend(dec012_cadence.get("issues", []))

    report = {
        "videoPath": str(args.video),
        "status": "PASS" if not issues else "WARN",
        "file": {
            "sizeBytes": size_bytes,
            "sizeMb": size_mb,
            "faststart": faststart,
        },
        "video": {
            "codec": v_stream.get("codec_name"),
            "profile": v_stream.get("profile"),
            "pixFmt": v_stream.get("pix_fmt"),
            "width": width,
            "height": height,
            "fps": round(fps, 3),
            "durationSec": round(duration, 3),
            "bitRateKbps": round(int(fmt.get("bit_rate", 0)) / 1000.0, 1) if fmt.get("bit_rate") else None,
        },
        "audio": {
            "present": bool(a_stream),
            "codec": a_stream.get("codec_name") if a_stream else None,
            "sampleRate": int(a_stream.get("sample_rate", 0)) if a_stream else None,
            "channels": int(a_stream.get("channels", 0)) if a_stream else None,
            **(audio_metrics or {}),
        },
        "pixels": pixel_metrics,
        "dec010": {
            "renderedBand": dec010_rendered,
            "subtitleFile": dec010_file,
        },
        "dec012": {
            "filmicTexture": dec012_filmic,
            "cadence": dec012_cadence,
        },
        "issues": issues,
    }

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"=== QC Render Report [{report['status']}] : {args.video.name} ===")
    v = report["video"]
    print(
        f"Video  : {v['width']}x{v['height']} @ {v['fps']} fps | {v['durationSec']}s | "
        f"{v['codec']} ({v['profile']}/{v['pixFmt']}) | {v['bitRateKbps']} kbps | "
        f"{size_mb:.2f} MB | faststart={faststart}"
    )
    a = report["audio"]
    if a["present"]:
        print(
            f"Audio  : {a['codec']} {a['sampleRate']}Hz {a['channels']}ch | "
            f"I={a['integratedLufs']} LUFS | LRA={a['loudnessRangeLu']} LU | TruePeak={a['truePeakDbfs']} dBFS"
        )
    else:
        print("Audio  : NONE")
    p = report["pixels"]
    print(
        f"Pixels : {p['framesAnalyzed']} frames | luma avg={p['meanLumaAvg']} (min={p['meanLumaMin']}, max={p['meanLumaMax']}) | "
        f"MAD avg={p['frameDiffMadAvg']} max={p['frameDiffMadMax']}"
    )
    print(
        f"Checks : blackFrames={p['blackFrameCount']} | flashFrames={p['flashFrameCount']} | "
        f"frozenStretches={p['frozenStretchCount']}"
    )
    d10r = dec010_rendered
    print(
        f"DEC-010: [{d10r['status']}] subFrames={d10r['framesWithSubtitleGlyphs']}/{d10r['nonBlackFrames']} | "
        f"scrimMedLuma={d10r['lowerThirdMedianLumaAvg']} | contrastAvg={d10r['subtitleContrastRatioAvg']}:1 "
        f"(min={d10r['subtitleContrastRatioMin']}:1) | edgeClips={d10r['edgeClipFrameCount']}"
    )
    if dec010_file:
        print(
            f"DEC-010 Subtitle: [{dec010_file['status']}] {dec010_file['format'].upper()} "
            f"lines={dec010_file['dialogueCount']} | maxChars={dec010_file['maxLineChars']} | "
            f"span={dec010_file['firstStartSec']}s..{dec010_file['lastEndSec']}s | "
            f"kfCoverage={dec010_file.get('karaokeCoverageRatio')}"
        )
    d12f = dec012_filmic
    d12c = dec012_cadence
    print(
        f"DEC-012 Filmic : [{d12f['status']}] microTextureStd={d12f['microTextureLaplacianStdAvg']} "
        f"(min={d12f['microTextureLaplacianStdMin']}) | meanSat={d12f['meanSaturation']} | "
        f"hyperSat={d12f['hyperSaturationPixelRatio']*100:.2f}% | specularBlowout={d12f['specularBlowoutPixelRatio']*100:.2f}%"
    )
    print(
        f"DEC-012 Cadence: [{d12c['status']}] transitions={d12c['detectedTransitionCount']} | "
        f"meanInterval={d12c['meanIntervalSec']}s | maxInterval={d12c['maxIntervalSec']}s | "
        f"target={d12c['targetRangeSec'][0]}-{d12c['targetRangeSec'][1]}s"
    )
    if issues:
        for iss in issues:
            print(f"  [WARN] {iss}")
    return 2 if (args.strict_gates and issues) else 0


if __name__ == "__main__":
    sys.exit(main())
