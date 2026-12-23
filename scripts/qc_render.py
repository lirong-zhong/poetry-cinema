#!/usr/bin/env python3
"""Pixel-level render QC inspector for Poetry Cinema (诗境).

Directly inspects a rendered .mp4 via ffprobe + ffmpeg + numpy:
  - Video resolution, fps, duration, codec, frame count
  - Audio stream presence, sample rate, channels, EBU R128 integrated LUFS & true peak
  - Black frames (mean luma < threshold)
  - 1-2 frame flash frames (transient luma spike/dip returning within 2 frames)
  - Frozen static stretches (consecutive near-zero MAD >= freeze_sec)
"""

from __future__ import annotations

import argparse
import json
import re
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
) -> dict[str, Any]:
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
        return {"framesAnalyzed": 0, "blackFrames": [], "flashFrames": [], "frozenStretches": []}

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
            # Check 1-frame flash
            if abs(float(means[i + 1] - means[i - 1])) < abs(jump) * 0.35:
                flash_frames.append({"frame": i, "sec": round(i / max(fps, 1.0), 3), "durationFrames": 1, "lumaJump": round(jump, 2)})
            # Check 2-frame flash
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

    return {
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


def main() -> int:
    parser = argparse.ArgumentParser(description="Pixel-level render QC inspector for Poetry Cinema MP4s.")
    parser.add_argument("video", type=Path, help="Path to rendered MP4 file")
    parser.add_argument("--out", type=Path, help="Optional JSON report output path")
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

    fps = parse_fps(v_stream.get("avg_frame_rate") or v_stream.get("r_frame_rate") or "24/1")
    duration = float(fmt.get("duration") or v_stream.get("duration") or 0.0)
    audio_metrics = measure_audio_ebur128(args.video) if a_stream else None
    pixel_metrics = analyze_video_frames(args.video, fps=fps)

    issues: list[str] = []
    if pixel_metrics["flashFrameCount"] > 0:
        issues.append(f"Detected {pixel_metrics['flashFrameCount']} flash frame(s)")
    if pixel_metrics["frozenStretchCount"] > 0:
        issues.append(f"Detected {pixel_metrics['frozenStretchCount']} frozen stretch(es) >= 1.5s")
    if a_stream and audio_metrics and audio_metrics["truePeakDbfs"] is not None and audio_metrics["truePeakDbfs"] > -0.5:
        issues.append(f"Audio true peak hot: {audio_metrics['truePeakDbfs']} dBFS")

    report = {
        "videoPath": str(args.video),
        "status": "PASS" if not issues else "WARN",
        "video": {
            "codec": v_stream.get("codec_name"),
            "width": int(v_stream.get("width", 0)),
            "height": int(v_stream.get("height", 0)),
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
        "issues": issues,
    }

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"=== QC Render Report [{report['status']}] : {args.video.name} ===")
    v = report["video"]
    print(f"Video  : {v['width']}x{v['height']} @ {v['fps']} fps | {v['durationSec']}s | {v['codec']} | {v['bitRateKbps']} kbps")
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
    if issues:
        for iss in issues:
            print(f"  [WARN] {iss}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
