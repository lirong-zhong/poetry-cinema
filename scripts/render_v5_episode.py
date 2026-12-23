#!/usr/bin/env python3
"""
Poetry Cinema (《诗境》) — Universal v5 Concept-Art-Driven Episode Renderer & Compositor.

Library-wide production engine generalized from the verified S01E01 《鹿柴》 v5 master
(episodes/wang-wei-lu-zhai/renders/v5-full-92s/build_v5_full.py) and DEC-010 karaoke
subtitle pipeline (scripts/build_karaoke_subtitles.py).

Core capabilities:
  1. Standardized Episode JSON Manifest input + --validate-only / --dry-run mode
  2. Automatic dual-track hybrid support:
       - I2V video clips (.mp4/.mov/.webm/.mkv) with trim/speed/short-clip handling
       - 2.5D supersampled optical slow-push/pan on 35mm concept stills (.png/.jpg/.webp)
     chained with configurable xfade cross-dissolves (default 0.40s) and end fade-to-black (default 2.0s)
  3. Unified 35mm Kodak Vision3 optical film post-processing (low-sat tonal grade, grain, vignette)
  4. Automatic DEC-010 compliance:
       - Preserves Clean Plate output (no burned subtitles or scrim)
       - Auto-generates or uses DEC-010 bottom dark-ink gradient scrim + ASS word-by-word karaoke subtitles
  5. One-click dual-edition output:
       - Archive Master: H.264 CRF 17, AAC 192k, yuv420p, +faststart
       - Mobile Preview: H.264 CRF 21, AAC 160k, guaranteed <50 MB (auto-steps CRF/bitrate if needed)
     plus 4x4 QC contact sheet PNG and ffprobe-verified render-manifest.json.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

# Allow sibling imports from scripts/
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}
VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v"}

DEFAULT_FILM_GRADE: dict[str, Any] = {
    "enabled": True,
    "preset": "kodak-vision3-tang",
    "saturation": 0.92,
    "contrast": 1.03,
    "brightness": 0.0,
    "gamma": 1.0,
    "grain_strength": 3,
    "grain_flags": "t+u",
    "vignette_angle": "PI/7",
}

DEFAULT_TRANSITIONS: dict[str, Any] = {
    "xfade_duration": 0.40,
    "xfade_transition": "fade",
    "end_fade_black_sec": 2.0,
}

DEFAULT_OUTPUTS: dict[str, Any] = {
    "keep_clean_plate": True,
    "clean_plate_crf": 15,
    "archive_crf": 17,
    "archive_preset": "medium",
    "archive_audio_bitrate": "192k",
    "mobile_crf": 21,
    "mobile_preset": "medium",
    "mobile_audio_bitrate": "160k",
    "mobile_max_mb": 50.0,
    "keep_work_dir": False,
    "contact_sheet": {
        "enabled": True,
        "cols": 4,
        "rows": 4,
        "tile_width": 480,
        "tile_height": 270,
    },
}

DEFAULT_SUBTITLES: dict[str, Any] = {
    "enabled": True,
    "ass_path": None,
    "scrim_png": None,
    "words_json": None,
    "timing_report_json": None,
    "cues_json": None,
    "storyboard_json": None,
    "karaoke_options": {
        "font_name": "Noto Serif CJK SC",
        "max_chars_per_line": 18,
        "narration_font_size": 46,
        "poem_font_size": 56,
        "primary_colour": "&H0066D1FF",
        "secondary_colour": "&H00DCE6EA",
        "poem_secondary_colour": "&H00F0ECE2",
        "outline_colour": "&H00130F0B",
        "back_colour": "&H96060A0D",
        "scrim_y_start_ratio": 530.0 / 720.0,
        "scrim_max_alpha": 178,
        "vo_text_overrides": {},
    },
}

MOTION_PRESETS: dict[str, dict[str, float]] = {
    "push_in": {"zoom_start": 1.00, "zoom_end": 1.08, "pan_x_start": 0.0, "pan_x_end": 0.0, "pan_y_start": 0.0, "pan_y_end": 0.0},
    "gentle_push": {"zoom_start": 1.00, "zoom_end": 1.05, "pan_x_start": 0.0, "pan_x_end": 0.0, "pan_y_start": 0.0, "pan_y_end": 0.0},
    "pull_out": {"zoom_start": 1.08, "zoom_end": 1.00, "pan_x_start": 0.0, "pan_x_end": 0.0, "pan_y_start": 0.0, "pan_y_end": 0.0},
    "pan_right": {"zoom_start": 1.08, "zoom_end": 1.08, "pan_x_start": -0.35, "pan_x_end": 0.35, "pan_y_start": 0.0, "pan_y_end": 0.0},
    "pan_left": {"zoom_start": 1.08, "zoom_end": 1.08, "pan_x_start": 0.35, "pan_x_end": -0.35, "pan_y_start": 0.0, "pan_y_end": 0.0},
    "pan_up": {"zoom_start": 1.08, "zoom_end": 1.08, "pan_x_start": 0.0, "pan_x_end": 0.0, "pan_y_start": 0.35, "pan_y_end": -0.35},
    "pan_down": {"zoom_start": 1.08, "zoom_end": 1.08, "pan_x_start": 0.0, "pan_x_end": 0.0, "pan_y_start": -0.35, "pan_y_end": 0.35},
    "drift_ne": {"zoom_start": 1.02, "zoom_end": 1.09, "pan_x_start": -0.25, "pan_x_end": 0.25, "pan_y_start": 0.20, "pan_y_end": -0.20},
    "drift_nw": {"zoom_start": 1.02, "zoom_end": 1.09, "pan_x_start": 0.25, "pan_x_end": -0.25, "pan_y_start": 0.20, "pan_y_end": -0.20},
    "static": {"zoom_start": 1.00, "zoom_end": 1.00, "pan_x_start": 0.0, "pan_x_end": 0.0, "pan_y_start": 0.0, "pan_y_end": 0.0},
}


# ---------------------------------------------------------------------------
# Utility helpers
# ---------------------------------------------------------------------------

def deep_merge(base: dict[str, Any], override: dict[str, Any] | None) -> dict[str, Any]:
    out = json.loads(json.dumps(base))
    if not override:
        return out
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def resolve_path(raw: str | Path | None, base_dir: Path) -> Path | None:
    if raw is None or raw == "":
        return None
    p = Path(raw)
    if p.is_absolute():
        return p
    return (base_dir / p).resolve()


def detect_shot_type(source: Path, declared: str = "auto") -> str:
    d = (declared or "auto").lower().strip()
    if d in ("image", "video"):
        return d
    if d != "auto":
        raise ValueError(f"Unsupported shot type '{declared}' for {source}; use 'auto', 'image', or 'video'.")
    ext = source.suffix.lower()
    if ext in IMAGE_EXTS:
        return "image"
    if ext in VIDEO_EXTS:
        return "video"
    raise ValueError(f"Cannot auto-detect shot type from extension '{ext}' ({source}). Set shot.type explicitly.")


def run_cmd(cmd: list[str], desc: str = "") -> subprocess.CompletedProcess[str]:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        err_tail = (res.stderr or res.stdout or "").strip()[-2000:]
        raise RuntimeError(f"Command failed ({desc or cmd[0]}), exit={res.returncode}:\n{err_tail}")
    return res


def ffprobe_media(path: Path) -> dict[str, Any]:
    res = run_cmd(
        [
            "ffprobe", "-v", "error",
            "-show_format", "-show_streams",
            "-print_format", "json",
            str(path),
        ],
        desc=f"ffprobe {path.name}",
    )
    return json.loads(res.stdout)


def parse_fps(rate_str: str) -> float:
    if not rate_str:
        return 0.0
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        return float(num) / float(den) if float(den) != 0 else 0.0
    return float(rate_str)


def probe_summary(path: Path) -> dict[str, Any]:
    info = ffprobe_media(path)
    fmt = info.get("format", {})
    streams = info.get("streams", [])
    vstreams = [s for s in streams if s.get("codec_type") == "video"]
    astreams = [s for s in streams if s.get("codec_type") == "audio"]
    size_bytes = path.stat().st_size
    dur = float(fmt.get("duration", 0.0))

    summary: dict[str, Any] = {
        "path": str(path),
        "size_bytes": size_bytes,
        "size_mb": round(size_bytes / (1024 * 1024), 3),
        "duration_sec": round(dur, 4),
        "bit_rate": int(fmt["bit_rate"]) if fmt.get("bit_rate") else None,
        "sha256": sha256_file(path),
    }
    if vstreams:
        vs = vstreams[0]
        fps_val = parse_fps(vs.get("r_frame_rate") or vs.get("avg_frame_rate") or "0")
        nb_frames = int(vs["nb_frames"]) if vs.get("nb_frames") and str(vs["nb_frames"]).isdigit() else int(round(dur * fps_val))
        summary["video"] = {
            "codec": vs.get("codec_name"),
            "width": int(vs.get("width", 0)),
            "height": int(vs.get("height", 0)),
            "fps": round(fps_val, 4),
            "r_frame_rate": vs.get("r_frame_rate"),
            "pix_fmt": vs.get("pix_fmt"),
            "nb_frames": nb_frames,
        }
    if astreams:
        aus = astreams[0]
        summary["audio"] = {
            "codec": aus.get("codec_name"),
            "sample_rate": int(aus.get("sample_rate", 0)) if aus.get("sample_rate") else None,
            "channels": int(aus.get("channels", 0)) if aus.get("channels") else None,
        }
    return summary


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def check_font_available(font_name: str) -> bool:
    if not shutil.which("fc-list"):
        return True
    res = subprocess.run(["fc-list", ":", "family"], capture_output=True, text=True)
    return font_name.lower() in res.stdout.lower()


def escape_ffmpeg_filter_path(path: Path) -> str:
    # Escape characters meaningful to FFmpeg filtergraph single-quoted arguments
    s = str(path).replace("\\", "/")
    s = s.replace(":", "\\:").replace("'", "\\'")
    return s


# ---------------------------------------------------------------------------
# DEC-010 Scrim & Karaoke Subtitle Builder
# ---------------------------------------------------------------------------

def build_dec010_scrim_png(
    out_path: Path,
    width: int = 1280,
    height: int = 720,
    y_start_ratio: float = 530.0 / 720.0,
    max_alpha: int = 178,
) -> Path:
    """Generate smooth ease-in dark ink (#0A0E12) bottom gradient scrim PNG (DEC-010)."""
    y_start = max(0, min(height - 1, int(round(height * y_start_ratio))))
    arr = np.zeros((height, width, 4), dtype=np.uint8)
    arr[:, :, 0] = 10
    arr[:, :, 1] = 14
    arr[:, :, 2] = 18

    span = max(1, height - y_start)
    for y in range(y_start, height):
        u = (y - y_start) / float(span)
        eased = u * u * (3.0 - 2.0 * u)
        eased = math.pow(eased, 0.85)
        arr[y, :, 3] = int(round(max_alpha * min(1.0, max(0.0, eased))))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr, mode="RGBA").save(out_path)
    return out_path


def _format_ass_time(sec: float) -> str:
    sec = max(0.0, sec)
    total_cs = int(round(sec * 100))
    cs = total_cs % 100
    total_s = total_cs // 100
    s = total_s % 60
    total_m = total_s // 60
    m = total_m % 60
    h = total_m // 60
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def build_karaoke_ass_from_words(
    words_json: Path,
    out_ass: Path,
    width: int,
    height: int,
    title: str,
    karaoke_opts: dict[str, Any],
    timing_report_json: Path | None = None,
    cues_json: Path | None = None,
    storyboard_json: Path | None = None,
) -> dict[str, Any]:
    r"""
    Generate DEC-010 word-synced ASS karaoke subtitles.
    Reuses build_karaoke_subtitles helpers for punctuation alignment, line splitting, and {\kf} tags,
    while working both for full Poetry Cinema episode folders and standalone words.json inputs.
    """
    import build_karaoke_subtitles as bks  # sibling module in scripts/

    words_data = json.loads(words_json.read_text(encoding="utf-8"))
    words_list = words_data.get("words", words_data if isinstance(words_data, list) else [])

    # Group words by voSegmentId (or fallback to a single segment)
    words_by_vo: dict[str, list[dict[str, Any]]] = {}
    vo_order: list[str] = []
    for w in words_list:
        vo_id = str(w.get("voSegmentId", "VO-01"))
        if vo_id not in words_by_vo:
            vo_order.append(vo_id)
            words_by_vo[vo_id] = []
        words_by_vo[vo_id].append(w)

    sb_map: dict[str, dict[str, Any]] = {}
    if storyboard_json and storyboard_json.exists():
        sb_data = json.loads(storyboard_json.read_text(encoding="utf-8"))
        for item in (sb_data.get("shots", sb_data) if isinstance(sb_data, dict) else sb_data):
            if isinstance(item, dict) and item.get("shotId"):
                sb_map[item["shotId"]] = item

    # Optional cue text map from cues.resolved.json
    cue_text_by_vo: dict[str, str] = {}
    if cues_json and cues_json.exists():
        cues_data = json.loads(cues_json.read_text(encoding="utf-8"))
        cues_list = cues_data.get("cues", cues_data if isinstance(cues_data, list) else [])
        for c in cues_list:
            if isinstance(c, dict) and c.get("voSegmentId") and c.get("text"):
                cue_text_by_vo.setdefault(str(c["voSegmentId"]), str(c["text"]))

    overrides = dict(bks.VO_TEXT_OVERRIDES)
    overrides.update(karaoke_opts.get("vo_text_overrides") or {})

    # Determine segment descriptors
    segments: list[dict[str, Any]] = []
    if timing_report_json and timing_report_json.exists():
        timing_data = json.loads(timing_report_json.read_text(encoding="utf-8"))
        for shot in timing_data.get("shots", []):
            vo_id = shot.get("voSegmentId")
            if not vo_id or vo_id not in words_by_vo:
                continue
            segments.append({
                "shotId": shot.get("shotId", vo_id),
                "voSegmentId": vo_id,
                "type": shot.get("type", "narrative_vo"),
                "shotStartSec": float(shot["shotStartSec"]),
                "shotEndSec": float(shot["shotEndSec"]),
            })
    else:
        for idx, vo_id in enumerate(vo_order, start=1):
            ws = words_by_vo[vo_id]
            s0 = min(float(w["start"]) for w in ws)
            s1 = max(float(w["end"]) for w in ws)
            seg_type = str(ws[0].get("type", "narrative_vo"))
            segments.append({
                "shotId": f"SHOT-{idx:02d}",
                "voSegmentId": vo_id,
                "type": seg_type,
                "shotStartSec": max(0.0, s0 - 0.16),
                "shotEndSec": s1 + 0.30,
            })

    max_chars = int(karaoke_opts.get("max_chars_per_line", 18))
    raw_cues: list[dict[str, Any]] = []
    for seg in segments:
        vo_id = seg["voSegmentId"]
        ws = words_by_vo[vo_id]
        shot_id = seg["shotId"]
        shot_start = seg["shotStartSec"]
        shot_end = seg["shotEndSec"]

        if vo_id in overrides:
            ref_text = overrides[vo_id]
        elif shot_id in sb_map:
            subs = sb_map[shot_id].get("subtitles", [])
            chosen = ""
            for s in subs:
                if s.get("style") in ("narration", "poemLine"):
                    chosen = s.get("text", "")
                    break
            if not chosen and subs:
                chosen = subs[-1].get("text", "")
            ref_text = chosen or cue_text_by_vo.get(vo_id) or "".join(w["word"] for w in ws)
        else:
            ref_text = cue_text_by_vo.get(vo_id) or "".join(w["word"] for w in ws)

        try:
            tokens = bks.align_punctuation(ws, ref_text)
        except ValueError:
            # Graceful fallback if ref_text punctuation mismatches spoken chars
            tokens = [
                {"word": w["word"], "start": float(w["start"]), "end": float(w["end"]), "lead": "", "trail": ""}
                for w in ws
            ]

        lines = bks.split_tokens_into_lines(tokens, max_chars=max_chars)
        style = "Poem" if seg["type"] == "poem_recitation" else "Narration"

        for idx, line_toks in enumerate(lines):
            first_start = line_toks[0]["start"]
            last_end = line_toks[-1]["end"]
            line_start = max(shot_start + 0.04, first_start - 0.12)
            line_end = min(shot_end - 0.04, last_end + 0.24)
            if line_end <= line_start:
                line_end = last_end + 0.15
            if idx > 0:
                prev_end = lines[idx - 1][-1]["end"]
                mid_gap = (prev_end + first_start) / 2.0
                line_start = max(mid_gap + 0.02, first_start - 0.12)
            raw_cues.append({
                "shotId": shot_id,
                "voSegmentId": vo_id,
                "style": style,
                "tokens": line_toks,
                "start": line_start,
                "end": line_end,
                "plain": "".join(t["lead"] + t["word"] + t["trail"] for t in line_toks),
            })

    # Prevent overlap between consecutive cues
    for i in range(len(raw_cues) - 1):
        nxt_start = raw_cues[i + 1]["start"]
        if raw_cues[i]["end"] > nxt_start - 0.04:
            raw_cues[i]["end"] = max(raw_cues[i]["tokens"][-1]["end"] + 0.02, nxt_start - 0.04)
            if raw_cues[i]["end"] >= nxt_start:
                raw_cues[i + 1]["start"] = raw_cues[i]["end"] + 0.02

    scale_y = height / 720.0
    font_name = karaoke_opts.get("font_name", "Noto Serif CJK SC")
    nar_size = int(round(int(karaoke_opts.get("narration_font_size", 46)) * scale_y))
    poem_size = int(round(int(karaoke_opts.get("poem_font_size", 56)) * scale_y))
    prim = karaoke_opts.get("primary_colour", "&H0066D1FF")
    sec = karaoke_opts.get("secondary_colour", "&H00DCE6EA")
    poem_sec = karaoke_opts.get("poem_secondary_colour", "&H00F0ECE2")
    outline = karaoke_opts.get("outline_colour", "&H00130F0B")
    back = karaoke_opts.get("back_colour", "&H96060A0D")
    margin_lr = int(round(72 * (width / 1280.0)))
    margin_v_nar = int(round(52 * scale_y))
    margin_v_poem = int(round(50 * scale_y))

    header = f"""[Script Info]
Title: {title} (Karaoke Subtitles - DEC-010)
ScriptType: v4.00+
WrapStyle: 2
ScaledBorderAndShadow: yes
PlayResX: {width}
PlayResY: {height}
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Narration,{font_name},{nar_size},{prim},{sec},{outline},{back},-1,0,0,0,100,100,1.5,0,1,2.8,1.8,2,{margin_lr},{margin_lr},{margin_v_nar},1
Style: Poem,{font_name},{poem_size},{prim},{poem_sec},{outline},{back},-1,0,0,0,100,100,6,0,1,3.0,2.0,2,{margin_lr},{margin_lr},{margin_v_poem},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    events: list[str] = []
    for cue in raw_cues:
        ktext = bks.build_karaoke_text(cue["tokens"], cue["start"])
        tagged = r"{\fad(90,120)}" + ktext
        events.append(
            f"Dialogue: 0,{_format_ass_time(cue['start'])},{_format_ass_time(cue['end'])},"
            f"{cue['style']},{cue['voSegmentId']},0,0,0,,{tagged}"
        )

    out_ass.parent.mkdir(parents=True, exist_ok=True)
    out_ass.write_text(header + "\n".join(events) + "\n", encoding="utf-8")

    return {
        "cue_count": len(raw_cues),
        "word_count": len(words_list),
        "ass_path": str(out_ass),
    }


# ---------------------------------------------------------------------------
# Manifest Loading, Resolution & Validation
# ---------------------------------------------------------------------------

def load_and_validate_manifest(manifest_path: Path) -> dict[str, Any]:
    manifest_path = manifest_path.resolve()
    base_dir = manifest_path.parent
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))

    errors: list[str] = []
    warnings: list[str] = []

    episode_id = str(raw.get("episode_id") or "").strip()
    if not episode_id:
        errors.append("Missing required field: 'episode_id'.")

    title = str(raw.get("title") or episode_id)
    output_prefix = str(raw.get("output_prefix") or f"{episode_id}-v5")

    res_cfg = raw.get("resolution") or {}
    width = int(res_cfg.get("width", 1280))
    height = int(res_cfg.get("height", 720))
    fps = int(raw.get("fps", 24))
    if width <= 0 or height <= 0 or width % 2 != 0 or height % 2 != 0:
        errors.append(f"Invalid resolution {width}x{height} (must be positive even integers).")
    if fps <= 0:
        errors.append(f"Invalid fps: {fps}.")

    output_dir = resolve_path(raw.get("output_dir"), base_dir)
    if not output_dir:
        errors.append("Missing required field: 'output_dir'.")

    work_dir = resolve_path(raw.get("work_dir"), base_dir) or (output_dir / "_work" if output_dir else None)
    episode_dir = resolve_path(raw.get("episode_dir"), base_dir)

    audio_wav = resolve_path(raw.get("audio_wav"), base_dir)
    audio_duration: float | None = None
    if not audio_wav:
        errors.append("Missing required field: 'audio_wav'.")
    elif not audio_wav.exists():
        errors.append(f"audio_wav does not exist: {audio_wav}")
    else:
        try:
            ainfo = ffprobe_media(audio_wav)
            audio_duration = float(ainfo["format"]["duration"])
        except Exception as exc:
            errors.append(f"Failed to probe audio_wav ({audio_wav}): {exc}")

    transitions = deep_merge(DEFAULT_TRANSITIONS, raw.get("transitions"))
    default_xfade = float(transitions["xfade_duration"])
    end_fade_sec = float(transitions["end_fade_black_sec"])
    if default_xfade < 0:
        errors.append(f"transitions.xfade_duration must be >= 0 (got {default_xfade}).")
    if end_fade_sec < 0:
        errors.append(f"transitions.end_fade_black_sec must be >= 0 (got {end_fade_sec}).")

    film_grade = deep_merge(DEFAULT_FILM_GRADE, raw.get("film_grade"))
    outputs = deep_merge(DEFAULT_OUTPUTS, raw.get("outputs"))
    subtitles = deep_merge(DEFAULT_SUBTITLES, raw.get("subtitles"))

    # Resolve subtitle paths
    ass_path = resolve_path(subtitles.get("ass_path"), base_dir)
    scrim_png = resolve_path(subtitles.get("scrim_png"), base_dir)
    words_json = resolve_path(subtitles.get("words_json"), base_dir)
    timing_report_json = resolve_path(subtitles.get("timing_report_json"), base_dir)
    cues_json = resolve_path(subtitles.get("cues_json"), base_dir)
    storyboard_json = resolve_path(subtitles.get("storyboard_json"), base_dir)

    # Auto-discover standard files inside episode_dir when not explicitly set
    if episode_dir and episode_dir.exists():
        if not words_json and (episode_dir / "audio/words.json").exists():
            words_json = episode_dir / "audio/words.json"
        if not timing_report_json and (episode_dir / "audio/timing-delta-report.json").exists():
            timing_report_json = episode_dir / "audio/timing-delta-report.json"
        if not cues_json and (episode_dir / "audio/cues.resolved.json").exists():
            cues_json = episode_dir / "audio/cues.resolved.json"
        if not storyboard_json and (episode_dir / "screenplay/storyboard-5col.json").exists():
            storyboard_json = episode_dir / "screenplay/storyboard-5col.json"

    if subtitles.get("enabled", True):
        if ass_path:
            if not ass_path.exists():
                errors.append(f"subtitles.ass_path does not exist: {ass_path}")
        elif words_json:
            if not words_json.exists():
                errors.append(f"subtitles.words_json does not exist: {words_json}")
        else:
            errors.append("Subtitles enabled, but neither subtitles.ass_path nor subtitles.words_json (or episode_dir) was provided.")

        font_name = subtitles["karaoke_options"].get("font_name", "Noto Serif CJK SC")
        if not check_font_available(font_name):
            warnings.append(f"Font '{font_name}' not found via fc-list; libass may fall back to a default font.")

    # Validate shots
    raw_shots = raw.get("shots")
    if not isinstance(raw_shots, list) or len(raw_shots) == 0:
        errors.append("Manifest must contain a non-empty 'shots' array.")
        raw_shots = []

    resolved_shots: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    cur_dur = 0.0

    for idx, sh in enumerate(raw_shots):
        sid = str(sh.get("id") or f"S{idx + 1:02d}")
        if sid in seen_ids:
            errors.append(f"Duplicate shot id: '{sid}'.")
        seen_ids.add(sid)

        src = resolve_path(sh.get("source"), base_dir)
        if not src:
            errors.append(f"Shot {sid}: missing 'source'.")
            continue
        if not src.exists():
            errors.append(f"Shot {sid}: source file does not exist: {src}")

        try:
            stype = detect_shot_type(src, sh.get("type", "auto"))
        except ValueError as exc:
            errors.append(f"Shot {sid}: {exc}")
            stype = "unknown"

        dur = float(sh.get("duration", 0.0))
        if dur <= 0:
            errors.append(f"Shot {sid}: duration must be > 0 (got {dur}).")

        xf_in = 0.0 if idx == 0 else float(sh.get("xfade_duration", default_xfade))
        if idx > 0 and xf_in >= dur:
            errors.append(f"Shot {sid}: xfade_duration ({xf_in}s) must be < shot duration ({dur}s).")
        if idx > 0 and xf_in >= resolved_shots[-1]["duration"]:
            errors.append(f"Shot {sid}: xfade_duration ({xf_in}s) must be < previous shot duration ({resolved_shots[-1]['duration']}s).")

        if idx == 0:
            xfade_offset = None
            tl_start = 0.0
            cur_dur = dur
        else:
            xfade_offset = cur_dur - xf_in
            tl_start = xfade_offset + xf_in / 2.0
            cur_dur = xfade_offset + dur

        shot_entry: dict[str, Any] = {
            "index": idx,
            "id": sid,
            "label": str(sh.get("label") or sid),
            "source": src,
            "type": stype,
            "duration": dur,
            "xfade_in": xf_in,
            "xfade_offset": xfade_offset,
            "timeline_start": tl_start,
            "timeline_end": cur_dur,
            "motion": sh.get("motion") or {},
            "trim_start": float(sh.get("trim_start", 0.0)),
            "speed": float(sh.get("speed", 1.0)),
            "short_clip_policy": str(sh.get("short_clip_policy", "slowdown")),
        }
        resolved_shots.append(shot_entry)

    # Finalize clean non-overlapping display midpoints for QC contact sheet
    for i, sh in enumerate(resolved_shots):
        s_end = sh["timeline_end"]
        if i < len(resolved_shots) - 1:
            s_end -= resolved_shots[i + 1]["xfade_in"] / 2.0
        sh["midpoint_sec"] = (sh["timeline_start"] + s_end) / 2.0

    expected_video_dur = cur_dur
    av_delta = abs(expected_video_dur - audio_duration) if audio_duration is not None else None
    max_av_delta = float(raw.get("max_av_delta_sec", 0.15))
    if av_delta is not None and av_delta > max_av_delta:
        warnings.append(
            f"Video timeline ({expected_video_dur:.3f}s) differs from audio_wav ({audio_duration:.3f}s) "
            f"by {av_delta:.3f}s (> {max_av_delta:.3f}s)."
        )

    if end_fade_sec > expected_video_dur:
        warnings.append(f"end_fade_black_sec ({end_fade_sec}s) exceeds total duration ({expected_video_dur:.3f}s); will clamp.")

    return {
        "manifest_path": manifest_path,
        "episode_id": episode_id,
        "title": title,
        "output_prefix": output_prefix,
        "width": width,
        "height": height,
        "fps": fps,
        "output_dir": output_dir,
        "work_dir": work_dir,
        "episode_dir": episode_dir,
        "audio_wav": audio_wav,
        "audio_duration": audio_duration,
        "expected_video_duration": expected_video_dur,
        "av_delta_sec": av_delta,
        "transitions": transitions,
        "film_grade": film_grade,
        "outputs": outputs,
        "subtitles": {
            **subtitles,
            "ass_path": ass_path,
            "scrim_png": scrim_png,
            "words_json": words_json,
            "timing_report_json": timing_report_json,
            "cues_json": cues_json,
            "storyboard_json": storyboard_json,
        },
        "shots": resolved_shots,
        "errors": errors,
        "warnings": warnings,
    }


def print_execution_plan(plan: dict[str, Any]) -> None:
    shots = plan["shots"]
    n_vid = sum(1 for s in shots if s["type"] == "video")
    n_img = sum(1 for s in shots if s["type"] == "image")
    sum_dur = sum(s["duration"] for s in shots)
    total_xf = sum(s["xfade_in"] for s in shots[1:])
    target_frames = int(round(plan["expected_video_duration"] * plan["fps"]))

    print("=" * 78)
    print(f"Poetry Cinema v5 Render Plan — {plan['title']} ({plan['episode_id']})")
    print("=" * 78)
    print(f"Manifest     : {plan['manifest_path']}")
    print(f"Output Dir   : {plan['output_dir']}  (prefix: {plan['output_prefix']})")
    print(f"Format       : {plan['width']}x{plan['height']} @ {plan['fps']}fps")
    print(f"Shots        : {len(shots)} total ({n_vid} I2V video + {n_img} 2.5D image)")
    print(f"Timeline     : sum={sum_dur:.3f}s - xfade={total_xf:.3f}s = {plan['expected_video_duration']:.3f}s ({target_frames} frames)")
    if plan["audio_duration"] is not None:
        print(f"Audio Master : {plan['audio_wav']} ({plan['audio_duration']:.3f}s, delta={plan['av_delta_sec']:.4f}s)")
    fg = plan["film_grade"]
    print(f"35mm Grade   : {'ON' if fg['enabled'] else 'OFF'} (sat={fg['saturation']}, contrast={fg['contrast']}, grain={fg['grain_strength']}, vignette={fg['vignette_angle']})")
    sub = plan["subtitles"]
    sub_mode = "prebuilt ASS" if sub["ass_path"] else ("auto-karaoke from words.json" if sub["words_json"] else "OFF")
    print(f"DEC-010 Subs : {'ON' if sub['enabled'] else 'OFF'} ({sub_mode}) | Clean Plate: {plan['outputs']['keep_clean_plate']}")
    print("-" * 78)
    print(f"{'ID':<6} {'TRACK':<10} {'DUR':>7} {'XFADE':>6} {'TIMELINE':>15}  {'SOURCE / MOTION'}")
    for s in shots:
        track = "I2V-VID" if s["type"] == "video" else "2.5D-IMG"
        tl = f"{s['timeline_start']:5.2f}..{s['timeline_end']:5.2f}s"
        detail = s["source"].name
        if s["type"] == "image":
            preset = s["motion"].get("preset", "push_in")
            detail += f" [preset={preset}]"
        elif s["trim_start"] or s["speed"] != 1.0:
            detail += f" [trim={s['trim_start']}s, speed={s['speed']}x]"
        print(f"{s['id']:<6} {track:<10} {s['duration']:6.3f}s {s['xfade_in']:5.2f}s {tl:>15}  {detail}")
    print("-" * 78)
    for w in plan["warnings"]:
        print(f"[WARN]  {w}")
    for e in plan["errors"]:
        print(f"[ERROR] {e}")


# ---------------------------------------------------------------------------
# Track Normalization (Dual-Track: I2V Video + 2.5D Supersampled Optical Still)
# ---------------------------------------------------------------------------

def _easing_expr(easing: str, total_frames: int) -> str:
    denom = max(1, total_frames - 1)
    p = f"(on/{denom})"
    e = (easing or "sine").lower()
    if e == "linear":
        return p
    if e == "cubic":
        # Smoothstep 3p^2 - 2p^3
        return f"(3*pow({p},2)-2*pow({p},3))"
    # Default: smooth cosine ease-in-out 0.5*(1 - cos(PI*p))
    return f"(0.5*(1-cos(PI*{p})))"


def normalize_image_shot(
    shot: dict[str, Any],
    dst: Path,
    width: int,
    height: int,
    fps: int,
) -> None:
    """
    Render a 35mm concept still into a jitter-free 2.5D supersampled optical slow-push/pan clip.
    Upsamples to supersample * (W, H) before zoompan, then Lanczos-downsamples to exact (W, H).
    """
    motion_raw = shot.get("motion") or {}
    preset_name = str(motion_raw.get("preset", "push_in"))
    preset = MOTION_PRESETS.get(preset_name, MOTION_PRESETS["push_in"])

    z0 = float(motion_raw.get("zoom_start", preset["zoom_start"]))
    z1 = float(motion_raw.get("zoom_end", preset["zoom_end"]))
    px0 = float(motion_raw.get("pan_x_start", preset["pan_x_start"]))
    px1 = float(motion_raw.get("pan_x_end", preset["pan_x_end"]))
    py0 = float(motion_raw.get("pan_y_start", preset["pan_y_start"]))
    py1 = float(motion_raw.get("pan_y_end", preset["pan_y_end"]))
    easing = str(motion_raw.get("easing", "sine"))
    supersample = max(1, min(4, int(motion_raw.get("supersample", 2))))

    # Ensure sufficient zoom headroom when panning so the crop window stays inside frame
    if (abs(px0) > 0 or abs(px1) > 0 or abs(py0) > 0 or abs(py1) > 0) and min(z0, z1) < 1.04:
        z0 = max(z0, 1.06)
        z1 = max(z1, 1.06)

    dur = shot["duration"]
    total_frames = max(1, int(round(dur * fps)))
    ss_w = width * supersample
    ss_h = height * supersample

    t_expr = _easing_expr(easing, total_frames)
    z_expr = f"{z0:.6f}+({z1 - z0:.6f})*{t_expr}"
    # Pan normalized -1..+1 maps across the available slack (iw - iw/zoom)
    px_expr = f"({px0:.6f}+({px1 - px0:.6f})*{t_expr})"
    py_expr = f"({py0:.6f}+({py1 - py0:.6f})*{t_expr})"
    x_expr = f"(iw-iw/zoom)*0.5*(1+{px_expr})"
    y_expr = f"(ih-ih/zoom)*0.5*(1+{py_expr})"

    vf = (
        f"scale={ss_w}:{ss_h}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={ss_w}:{ss_h},"
        f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d={total_frames}:s={ss_w}x{ss_h}:fps={fps},"
        f"scale={width}:{height}:flags=lanczos,"
        f"setsar=1,fps={fps},format=yuv420p"
    )

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-i", str(shot["source"]),
        "-vf", vf,
        "-t", f"{dur:.6f}",
        "-c:v", "libx264", "-crf", "14", "-preset", "fast", "-an",
        str(dst),
    ]
    run_cmd(cmd, desc=f"2.5D supersampled still {shot['id']}")


def normalize_video_shot(
    shot: dict[str, Any],
    dst: Path,
    width: int,
    height: int,
    fps: int,
) -> None:
    """
    Normalize an I2V video clip to exact WxH @ fps, yuv420p, SAR=1, frame-accurate duration.
    Gracefully handles source clips slightly shorter than target duration via slowdown/hold/loop.
    """
    src: Path = shot["source"]
    dur: float = shot["duration"]
    trim_start: float = max(0.0, float(shot.get("trim_start", 0.0)))
    speed: float = max(0.1, float(shot.get("speed", 1.0)))
    policy: str = str(shot.get("short_clip_policy", "slowdown")).lower()

    info = ffprobe_media(src)
    src_dur = float(info["format"].get("duration", dur))
    avail_dur = max(0.05, (src_dur - trim_start) / speed)

    input_args: list[str] = []
    vf_chain: list[str] = []

    if trim_start > 0.0:
        input_args += ["-ss", f"{trim_start:.6f}"]

    if avail_dur + 0.02 < dur and policy == "loop":
        input_args += ["-stream_loop", "-1"]

    effective_pts_scale = 1.0 / speed
    tpad_sec = 0.0

    if avail_dur + 0.02 < dur:
        if policy == "slowdown":
            # Gently stretch PTS up to 1.65x (0.606x speed); clone tail if still short
            needed_scale = dur / avail_dur
            applied_scale = min(1.65, needed_scale)
            effective_pts_scale *= applied_scale
            stretched_dur = avail_dur * applied_scale
            if stretched_dur + 0.01 < dur:
                tpad_sec = dur - stretched_dur + 0.25
        elif policy == "hold":
            tpad_sec = dur - avail_dur + 0.25

    if abs(effective_pts_scale - 1.0) > 1e-4:
        vf_chain.append(f"setpts={effective_pts_scale:.6f}*PTS")

    vf_chain.append(f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos")
    vf_chain.append(f"crop={width}:{height}")
    vf_chain.append("setsar=1")
    vf_chain.append(f"fps={fps}")

    if tpad_sec > 0.0:
        vf_chain.append(f"tpad=stop_mode=clone:stop_duration={tpad_sec:.4f}")

    vf_chain.append("format=yuv420p")

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        *input_args,
        "-i", str(src),
        "-t", f"{dur:.6f}",
        "-vf", ",".join(vf_chain),
        "-c:v", "libx264", "-crf", "14", "-preset", "fast", "-an",
        str(dst),
    ]
    run_cmd(cmd, desc=f"normalize I2V video {shot['id']}")


# ---------------------------------------------------------------------------
# Assembly, 35mm Optical Post, DEC-010 Compositing, Dual-Edition & QC Sheet
# ---------------------------------------------------------------------------

def build_film_grade_filter(fg: dict[str, Any]) -> list[str]:
    if not fg.get("enabled", True):
        return []
    parts: list[str] = []
    eq_params = [
        f"saturation={float(fg.get('saturation', 0.92)):.4f}",
        f"contrast={float(fg.get('contrast', 1.03)):.4f}",
    ]
    if abs(float(fg.get("brightness", 0.0))) > 1e-5:
        eq_params.append(f"brightness={float(fg['brightness']):.4f}")
    if abs(float(fg.get("gamma", 1.0)) - 1.0) > 1e-5:
        eq_params.append(f"gamma={float(fg['gamma']):.4f}")
    parts.append("eq=" + ":".join(eq_params))

    grain = int(fg.get("grain_strength", 3))
    if grain > 0:
        flags = str(fg.get("grain_flags", "t+u"))
        parts.append(f"noise=alls={grain}:allf={flags}")

    vig = fg.get("vignette_angle", "PI/7")
    if vig not in (None, "", 0, "0"):
        parts.append(f"vignette={vig}")
    return parts


def render_clean_plate(
    plan: dict[str, Any],
    norm_paths: list[Path],
    clean_plate_path: Path,
) -> None:
    """
    Assemble xfade-chained timeline + 35mm optical post + end fade-to-black into
    a DEC-010 Clean Plate MP4 (no scrim, no burned subtitles).
    """
    shots = plan["shots"]
    fps = plan["fps"]
    xf_trans = str(plan["transitions"]["xfade_transition"])
    total_dur = plan["expected_video_duration"]
    end_fade = min(float(plan["transitions"]["end_fade_black_sec"]), max(0.0, total_dur - 0.1))

    inputs: list[str] = []
    for p in norm_paths:
        inputs += ["-i", str(p)]
    inputs += ["-i", str(plan["audio_wav"])]
    audio_idx = len(norm_paths)

    fc_parts: list[str] = []
    for i in range(len(norm_paths)):
        fc_parts.append(f"[{i}:v]settb=AVTB,fps={fps},format=yuv420p[v{i}]")

    cur_label = "v0"
    for i in range(1, len(shots)):
        offset = shots[i]["xfade_offset"]
        xf_dur = shots[i]["xfade_in"]
        next_label = f"xf{i}"
        fc_parts.append(
            f"[{cur_label}][v{i}]xfade=transition={xf_trans}:duration={xf_dur:.3f}:offset={offset:.6f}[{next_label}]"
        )
        cur_label = next_label

    post_filters = build_film_grade_filter(plan["film_grade"])
    if end_fade > 0.0:
        fade_st = max(0.0, total_dur - end_fade)
        post_filters.append(f"fade=t=out:st={fade_st:.3f}:d={end_fade:.3f}")
    post_filters.append("format=yuv420p")

    fc_parts.append(f"[{cur_label}]{','.join(post_filters)}[vclean]")
    filter_complex = ";\n".join(fc_parts)

    clean_crf = str(plan["outputs"].get("clean_plate_crf", 15))
    cmd = [
        "ffmpeg", "-y", "-v", "warning",
        *inputs,
        "-filter_complex", filter_complex,
        "-map", "[vclean]",
        "-map", f"{audio_idx}:a:0",
        "-t", f"{total_dur:.3f}",
        "-c:v", "libx264", "-preset", "medium", "-crf", clean_crf, "-pix_fmt", "yuv420p", "-color_range", "tv",
        "-c:a", "aac", "-b:a", str(plan["outputs"]["archive_audio_bitrate"]), "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart",
        str(clean_plate_path),
    ]
    run_cmd(cmd, desc="assemble DEC-010 clean plate")


def render_archive_with_dec010_subtitles(
    plan: dict[str, Any],
    clean_plate_path: Path,
    scrim_png: Path | None,
    ass_path: Path | None,
    archive_path: Path,
) -> None:
    """Composite DEC-010 dark-ink bottom scrim + karaoke ASS subtitles onto Clean Plate -> Archive Master (CRF 17)."""
    out_cfg = plan["outputs"]
    total_dur = plan["expected_video_duration"]

    if plan["subtitles"].get("enabled", True) and scrim_png and ass_path:
        ass_escaped = escape_ffmpeg_filter_path(ass_path)
        fc = f"[0:v][1:v]overlay=0:0:format=auto,ass='{ass_escaped}',format=yuv420p[vout]"
        cmd = [
            "ffmpeg", "-y", "-v", "warning",
            "-i", str(clean_plate_path),
            "-i", str(scrim_png),
            "-filter_complex", fc,
            "-map", "[vout]",
            "-map", "0:a:0",
            "-t", f"{total_dur:.3f}",
            "-c:v", "libx264", "-preset", str(out_cfg["archive_preset"]),
            "-crf", str(out_cfg["archive_crf"]), "-pix_fmt", "yuv420p", "-color_range", "tv",
            "-c:a", "aac", "-b:a", str(out_cfg["archive_audio_bitrate"]), "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart",
            str(archive_path),
        ]
    else:
        cmd = [
            "ffmpeg", "-y", "-v", "warning",
            "-i", str(clean_plate_path),
            "-t", f"{total_dur:.3f}",
            "-c:v", "libx264", "-preset", str(out_cfg["archive_preset"]),
            "-crf", str(out_cfg["archive_crf"]), "-pix_fmt", "yuv420p", "-color_range", "tv",
            "-c:a", "copy",
            "-movflags", "+faststart",
            str(archive_path),
        ]
    run_cmd(cmd, desc="encode archive master (CRF 17)")


def render_mobile_under_limit(
    plan: dict[str, Any],
    archive_path: Path,
    mobile_path: Path,
) -> dict[str, Any]:
    """
    Encode Mobile Preview (CRF 21, AAC 160k) guaranteed under mobile_max_mb (default 50 MB).
    If initial CRF 21 exceeds the cap on a long episode, steps CRF up or computes a strict target bitrate.
    """
    out_cfg = plan["outputs"]
    max_mb = float(out_cfg.get("mobile_max_mb", 50.0))
    base_crf = int(out_cfg.get("mobile_crf", 21))
    preset = str(out_cfg.get("mobile_preset", "medium"))
    audio_br = str(out_cfg.get("mobile_audio_bitrate", "160k"))

    attempts = [base_crf, max(base_crf + 2, 23), max(base_crf + 4, 25), max(base_crf + 6, 27)]
    used_crf: int | None = None
    size_mb = 0.0

    for crf in attempts:
        cmd = [
            "ffmpeg", "-y", "-v", "warning",
            "-i", str(archive_path),
            "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p", "-color_range", "tv",
            "-c:a", "aac", "-b:a", audio_br, "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart",
            str(mobile_path),
        ]
        run_cmd(cmd, desc=f"encode mobile preview (CRF {crf})")
        size_mb = mobile_path.stat().st_size / (1024 * 1024)
        used_crf = crf
        if size_mb < max_mb:
            return {"used_crf": used_crf, "mode": "crf", "size_mb": round(size_mb, 3), "under_limit": True}

    # Final fallback: strict ABR cap to guarantee < max_mb
    dur = max(1.0, plan["expected_video_duration"])
    target_total_kbps = int((max_mb * 0.92 * 8192) / dur)
    audio_kbps = 128
    video_kbps = max(400, target_total_kbps - audio_kbps)
    cmd = [
        "ffmpeg", "-y", "-v", "warning",
        "-i", str(archive_path),
        "-c:v", "libx264", "-preset", preset, "-b:v", f"{video_kbps}k", "-maxrate", f"{int(video_kbps * 1.25)}k",
        "-bufsize", f"{video_kbps * 2}k", "-pix_fmt", "yuv420p", "-color_range", "tv",
        "-c:a", "aac", "-b:a", f"{audio_kbps}k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart",
        str(mobile_path),
    ]
    run_cmd(cmd, desc=f"encode mobile preview (ABR {video_kbps}k)")
    size_mb = mobile_path.stat().st_size / (1024 * 1024)
    return {"used_crf": None, "mode": f"abr_{video_kbps}k", "size_mb": round(size_mb, 3), "under_limit": size_mb < max_mb}


def _find_shot_for_time(shots: list[dict[str, Any]], t: float) -> str:
    for s in shots:
        if s["timeline_start"] <= t <= s["timeline_end"]:
            return s["id"]
    return shots[-1]["id"] if shots else "S01"


def build_qc_contact_sheet(
    plan: dict[str, Any],
    video_path: Path,
    work_dir: Path,
    out_sheet: Path,
) -> Path:
    """
    Generate a 4x4 (16-frame) QC contact sheet PNG evenly sampled across the final Archive Master,
    with timestamp & shot ID badges on every tile and an end-fade verification frame in slot 16.
    """
    cs_cfg = plan["outputs"]["contact_sheet"]
    cols = int(cs_cfg.get("cols", 4))
    rows = int(cs_cfg.get("rows", 4))
    tw = int(cs_cfg.get("tile_width", 480))
    th = int(cs_cfg.get("tile_height", 270))
    total_slots = cols * rows

    total_dur = max(0.2, plan["expected_video_duration"])
    end_fade = float(plan["transitions"]["end_fade_black_sec"])
    shots = plan["shots"]

    # Pick timestamps: if len(shots) == total_slots - 1 (like 15 shots + 1 end-fade), use exact shot midpoints!
    # Otherwise evenly sample across the timeline, reserving final slot for end-fade check.
    sample_points: list[tuple[str, float]] = []
    if len(shots) == total_slots - 1:
        for s in shots:
            sample_points.append((s["id"], min(total_dur - 0.1, max(0.05, s["midpoint_sec"]))))
    else:
        n_main = total_slots - 1
        usable_end = max(0.2, total_dur - min(end_fade * 0.6, total_dur * 0.15))
        for i in range(n_main):
            t = (i + 0.5) * usable_end / float(n_main)
            sid = _find_shot_for_time(shots, t)
            sample_points.append((sid, t))

    fade_t = max(0.05, total_dur - min(max(0.4, end_fade * 0.45), total_dur * 0.25))
    sample_points.append(("END FADE", fade_t))

    frames_dir = work_dir / "qc_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    sheet = Image.new("RGB", (cols * tw, rows * th), (16, 18, 20))
    draw = ImageDraw.Draw(sheet)

    for idx, (tag, t_sec) in enumerate(sample_points[:total_slots]):
        fpath = frames_dir / f"frame_{idx + 1:02d}.png"
        run_cmd(
            [
                "ffmpeg", "-y", "-v", "error",
                "-ss", f"{t_sec:.3f}",
                "-i", str(video_path),
                "-frames:v", "1",
                str(fpath),
            ],
            desc=f"extract QC frame {idx + 1}",
        )
        im = Image.open(fpath).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        x = (idx % cols) * tw
        y = (idx // cols) * th
        sheet.paste(im, (x, y))
        label = f"{tag} @{t_sec:.1f}s"
        box_w = max(130, 18 + len(label) * 8)
        draw.rectangle([x + 6, y + 6, x + box_w, y + 32], fill=(0, 0, 0))
        draw.text((x + 12, y + 11), label, fill=(255, 215, 102))

    out_sheet.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_sheet)
    return out_sheet


# ---------------------------------------------------------------------------
# Main Pipeline Orchestrator
# ---------------------------------------------------------------------------

def render_episode(manifest_path: Path, validate_only: bool = False) -> dict[str, Any]:
    plan = load_and_validate_manifest(manifest_path)
    print_execution_plan(plan)

    if plan["errors"]:
        raise SystemExit(f"Manifest validation failed with {len(plan['errors'])} error(s).")

    if validate_only:
        print("[Validate-Only] Manifest is valid. No files were written or encoded.")
        return {"status": "validated", "plan": {
            "episode_id": plan["episode_id"],
            "shots": len(plan["shots"]),
            "expected_video_duration": round(plan["expected_video_duration"], 4),
            "audio_duration": round(plan["audio_duration"], 4) if plan["audio_duration"] else None,
            "av_delta_sec": round(plan["av_delta_sec"], 4) if plan["av_delta_sec"] is not None else None,
            "warnings": plan["warnings"],
        }}

    out_dir: Path = plan["output_dir"]
    work_dir: Path = plan["work_dir"]
    norm_dir = work_dir / "norm"
    out_dir.mkdir(parents=True, exist_ok=True)
    norm_dir.mkdir(parents=True, exist_ok=True)

    prefix = plan["output_prefix"]
    width, height, fps = plan["width"], plan["height"], plan["fps"]

    # Step 1: Normalize all shots (dual-track: I2V video + 2.5D supersampled still)
    print(f"[Step 1/6] Normalizing {len(plan['shots'])} shots ({width}x{height} @ {fps}fps)...")
    norm_paths: list[Path] = []
    for sh in plan["shots"]:
        dst = norm_dir / f"{sh['id']}_norm.mp4"
        if sh["type"] == "image":
            normalize_image_shot(sh, dst, width, height, fps)
        else:
            normalize_video_shot(sh, dst, width, height, fps)
        norm_paths.append(dst)

    # Step 2: Assemble DEC-010 Clean Plate (xfade + 35mm optical post + end fade-to-black, NO subtitles)
    clean_plate_path = out_dir / f"{prefix}-clean-plate.mp4"
    print(f"[Step 2/6] Assembling DEC-010 Clean Plate -> {clean_plate_path.name}")
    render_clean_plate(plan, norm_paths, clean_plate_path)

    # Step 3: Prepare DEC-010 bottom scrim & karaoke ASS subtitles
    sub_cfg = plan["subtitles"]
    scrim_path: Path | None = None
    ass_path: Path | None = None
    sub_summary: dict[str, Any] | None = None

    if sub_cfg.get("enabled", True):
        print("[Step 3/6] Preparing DEC-010 bottom dark-ink scrim & karaoke ASS subtitles...")
        kopts = sub_cfg["karaoke_options"]
        if sub_cfg.get("scrim_png") and Path(sub_cfg["scrim_png"]).exists():
            scrim_path = Path(sub_cfg["scrim_png"])
        else:
            scrim_path = out_dir / f"scrim-bottom-{height}p.png"
            build_dec010_scrim_png(
                scrim_path,
                width=width,
                height=height,
                y_start_ratio=float(kopts.get("scrim_y_start_ratio", 530.0 / 720.0)),
                max_alpha=int(kopts.get("scrim_max_alpha", 178)),
            )

        if sub_cfg.get("ass_path"):
            ass_path = Path(sub_cfg["ass_path"])
            sub_summary = {"mode": "prebuilt_ass", "ass_path": str(ass_path), "scrim_path": str(scrim_path)}
        else:
            ass_path = out_dir / "subtitles-karaoke.ass"
            res = build_karaoke_ass_from_words(
                words_json=Path(sub_cfg["words_json"]),
                out_ass=ass_path,
                width=width,
                height=height,
                title=plan["title"],
                karaoke_opts=kopts,
                timing_report_json=sub_cfg.get("timing_report_json"),
                cues_json=sub_cfg.get("cues_json"),
                storyboard_json=sub_cfg.get("storyboard_json"),
            )
            sub_summary = {"mode": "auto_karaoke", **res, "scrim_path": str(scrim_path)}
    else:
        print("[Step 3/6] Subtitles disabled in manifest; skipping scrim & ASS.")

    # Step 4: Composite Archive Master (CRF 17)
    archive_path = out_dir / f"{prefix}-archive-crf17.mp4"
    print(f"[Step 4/6] Encoding Archive Master (CRF {plan['outputs']['archive_crf']}) -> {archive_path.name}")
    render_archive_with_dec010_subtitles(plan, clean_plate_path, scrim_path, ass_path, archive_path)

    # Step 5: Encode Mobile Preview (CRF 21, guaranteed <50 MB)
    mobile_path = out_dir / f"{prefix}-mobile-crf21.mp4"
    print(f"[Step 5/6] Encoding Mobile Preview (CRF {plan['outputs']['mobile_crf']}, <{plan['outputs']['mobile_max_mb']} MB) -> {mobile_path.name}")
    mobile_enc = render_mobile_under_limit(plan, archive_path, mobile_path)
    if not mobile_enc["under_limit"]:
        raise RuntimeError(f"Mobile preview exceeded limit: {mobile_enc['size_mb']} MB >= {plan['outputs']['mobile_max_mb']} MB")

    # Step 6: Build 4x4 QC Contact Sheet & write render-manifest.json
    contact_sheet_path: Path | None = None
    if plan["outputs"]["contact_sheet"].get("enabled", True):
        contact_sheet_path = out_dir / "contact-sheet-4x4.png"
        print(f"[Step 6/6] Generating 4x4 QC contact sheet -> {contact_sheet_path.name}")
        build_qc_contact_sheet(plan, archive_path, work_dir, contact_sheet_path)

    clean_probe = probe_summary(clean_plate_path)
    archive_probe = probe_summary(archive_path)
    mobile_probe = probe_summary(mobile_path)

    # Remove clean plate only if explicitly requested not to keep
    if not plan["outputs"].get("keep_clean_plate", True):
        clean_plate_path.unlink(missing_ok=True)
        clean_probe = None

    if not plan["outputs"].get("keep_work_dir", False):
        shutil.rmtree(work_dir, ignore_errors=True)

    render_manifest = {
        "schema_version": "1.0",
        "engine": "render_v5_episode.py",
        "rendered_at_utc": datetime.now(timezone.utc).isoformat(),
        "episode_id": plan["episode_id"],
        "title": plan["title"],
        "manifest_source": str(plan["manifest_path"]),
        "format": {
            "width": width,
            "height": height,
            "fps": fps,
            "expected_duration_sec": round(plan["expected_video_duration"], 4),
            "audio_duration_sec": round(plan["audio_duration"], 4) if plan["audio_duration"] else None,
            "av_delta_sec": round(plan["av_delta_sec"], 4) if plan["av_delta_sec"] is not None else None,
        },
        "transitions": plan["transitions"],
        "film_grade": plan["film_grade"],
        "subtitles": sub_summary,
        "outputs": {
            "clean_plate": clean_probe,
            "archive_crf17": archive_probe,
            "mobile_crf21": {
                **mobile_probe,
                "encoding": mobile_enc,
                "under_50mb_pass": mobile_probe["size_mb"] < float(plan["outputs"]["mobile_max_mb"]),
            },
            "contact_sheet_4x4": str(contact_sheet_path) if contact_sheet_path else None,
        },
        "shots": [
            {
                "id": s["id"],
                "label": s["label"],
                "type": s["type"],
                "source": str(s["source"]),
                "duration_sec": round(s["duration"], 4),
                "xfade_in_sec": round(s["xfade_in"], 4),
                "timeline_start_sec": round(s["timeline_start"], 4),
                "timeline_end_sec": round(s["timeline_end"], 4),
                "midpoint_sec": round(s["midpoint_sec"], 4),
            }
            for s in plan["shots"]
        ],
    }

    manifest_out = out_dir / "render-manifest.json"
    manifest_out.write_text(json.dumps(render_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print("=" * 78)
    print("[DONE] Render complete!")
    if clean_probe:
        print(f"  Clean Plate : {clean_probe['path']} ({clean_probe['size_mb']:.2f} MB, {clean_probe['duration_sec']:.3f}s)")
    print(f"  Archive     : {archive_probe['path']} ({archive_probe['size_mb']:.2f} MB, {archive_probe['duration_sec']:.3f}s)")
    print(f"  Mobile      : {mobile_probe['path']} ({mobile_probe['size_mb']:.2f} MB, {mobile_probe['duration_sec']:.3f}s, <50MB={'PASS' if mobile_probe['size_mb'] < 50 else 'FAIL'})")
    if contact_sheet_path:
        print(f"  QC Sheet    : {contact_sheet_path}")
    print(f"  Manifest    : {manifest_out}")
    print("=" * 78)
    return render_manifest


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Poetry Cinema (《诗境》) Universal v5 Concept-Art-Driven Episode Renderer",
    )
    parser.add_argument(
        "manifest",
        type=Path,
        help="Path to the episode v5 JSON manifest",
    )
    parser.add_argument(
        "--validate-only", "--dry-run",
        dest="validate_only",
        action="store_true",
        help="Validate manifest paths, shot types, timeline math, and print execution plan without encoding",
    )
    args = parser.parse_args()
    render_episode(args.manifest, validate_only=args.validate_only)


if __name__ == "__main__":
    main()
