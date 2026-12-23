#!/usr/bin/env python3
"""Frame-to-frame pixel motion & static-shot stability checker for Poetry Cinema (诗境).

Measures frame-to-frame Mean Absolute Difference (MAD, 0-255 scale) over a time window
(and optional ROI crop), filtering out ~0.5/255 codec keyframe jitter so:
  - Contemplative static shots (e.g., SHOT-14 12s moss macro) can be verified rock-steady.
  - Camera-motion shots can be verified to actually move smoothly without freezes or spikes.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np


def probe_video_size(video_path: Path) -> tuple[int, int, float]:
    cmd = [
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,avg_frame_rate",
        "-print_format", "json", str(video_path),
    ]
    data = json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout)
    s = data["streams"][0]
    rate = s.get("avg_frame_rate", "24/1")
    num, den = rate.split("/") if "/" in rate else (rate, "1")
    fps = float(num) / float(den) if float(den) != 0 else 24.0
    return int(s["width"]), int(s["height"]), fps


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure frame-to-frame pixel MAD over a time window.")
    parser.add_argument("video", type=Path, help="Path to MP4 file")
    parser.add_argument("--start", type=float, default=0.0, help="Start time in seconds")
    parser.add_argument("--end", type=float, required=True, help="End time in seconds")
    parser.add_argument("--roi", type=str, default=None, help="Optional crop ROI as x,y,w,h in pixels")
    parser.add_argument("--jitter-floor", type=float, default=0.5, help="Codec keyframe jitter floor (default: 0.5/255)")
    parser.add_argument("--expect", choices=["static", "moving", "any"], default="any", help="Optional assertion mode")
    parser.add_argument("--json", action="store_true", help="Output JSON")
    args = parser.parse_args()

    if not args.video.exists():
        print(f"ERROR: video not found: {args.video}", file=sys.stderr)
        return 1
    if args.end <= args.start:
        print("ERROR: --end must be greater than --start", file=sys.stderr)
        return 1

    w, h, fps = probe_video_size(args.video)
    vf_parts = []
    if args.roi:
        rx, ry, rw, rh = [int(v) for v in args.roi.split(",")]
        vf_parts.append(f"crop={rw}:{rh}:{rx}:{ry}")
        out_w, out_h = rw, rh
    else:
        # Downscale cleanly to 320px width for fast, accurate pixel MAD
        out_w = 320
        out_h = max(2, int(round(h * (out_w / w))) // 2 * 2)
        vf_parts.append(f"scale={out_w}:{out_h}")

    duration = args.end - args.start
    cmd = [
        "ffmpeg", "-v", "error",
        "-ss", f"{args.start:.3f}", "-t", f"{duration:.3f}",
        "-i", str(args.video),
        "-vf", ",".join(vf_parts),
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    frame_bytes = out_w * out_h * 3
    n_frames = len(raw) // frame_bytes
    if n_frames < 2:
        print("ERROR: fewer than 2 frames decoded in window", file=sys.stderr)
        return 1

    arr = np.frombuffer(raw[: n_frames * frame_bytes], dtype=np.uint8).reshape((n_frames, out_h, out_w, 3))
    diffs = np.abs(arr[1:].astype(np.float32) - arr[:-1].astype(np.float32)).mean(axis=(1, 2, 3))
    active_diffs = np.maximum(0.0, diffs - args.jitter_floor)

    mad_mean = float(diffs.mean())
    mad_p95 = float(np.percentile(diffs, 95))
    mad_max = float(diffs.max())
    active_mean = float(active_diffs.mean())

    if active_mean < 0.25 and mad_p95 < 1.2:
        classification = "STATIC_STABLE"
    elif active_mean < 1.2:
        classification = "SUBTLE_MOTION"
    else:
        classification = "ACTIVE_MOTION"

    passed = True
    if args.expect == "static" and classification != "STATIC_STABLE":
        passed = False
    elif args.expect == "moving" and classification == "STATIC_STABLE":
        passed = False

    report = {
        "video": str(args.video),
        "windowSec": [args.start, args.end],
        "roi": args.roi,
        "framesAnalyzed": n_frames,
        "fps": round(fps, 3),
        "jitterFloor": args.jitter_floor,
        "madMean": round(mad_mean, 4),
        "madP95": round(mad_p95, 4),
        "madMax": round(mad_max, 4),
        "activeMadMean": round(active_mean, 4),
        "classification": classification,
        "expect": args.expect,
        "passed": passed,
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"=== Motion Check [{classification}] : {args.video.name} ({args.start:.2f}s - {args.end:.2f}s) ===")
        print(f"Frames : {n_frames} (@ {round(fps, 2)} fps) | ROI={args.roi or f'full->scaled({out_w}x{out_h})'}")
        print(
            f"MAD    : mean={report['madMean']:.4f} | p95={report['madP95']:.4f} | "
            f"max={report['madMax']:.4f} | jitter-filtered activeMean={report['activeMadMean']:.4f} (floor={args.jitter_floor})"
        )
        print(f"Result : {'PASS' if passed else 'FAIL'} (expect={args.expect})")

    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
