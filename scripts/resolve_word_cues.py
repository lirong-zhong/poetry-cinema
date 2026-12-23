#!/usr/bin/env python3
"""Word-anchored frame-level cue resolver for Poetry Cinema (诗境).

Adapted from explainer-video-cy's word-anchored timing mechanism:
  - Anchors cues to spoken words (say, within, occ, edge) instead of hardcoded seconds.
  - Rounds every timestamp DOWN to frame (int(math.floor(sec * fps))) so visuals are
    never late by a frame ("画面宁早一帧，不晚一帧").
  - Supports --self-test / --demo-test to verify end-to-end resolution on《鹿柴》poem lines.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any


def sec_to_frame_floor(sec: float, fps: int = 24) -> int:
    """Floor-to-frame rounding: visual never arrives 1 frame late."""
    return max(0, int(math.floor(sec * fps + 1e-9)))


def _normalize(text: str) -> str:
    return "".join(ch for ch in text if ch.strip() and ch not in "，。、？！；：“”‘’《》—,.!?;:")


def find_phrase_matches(
    words: list[dict[str, Any]],
    phrase: str,
    within: tuple[float, float] | None = None,
) -> list[tuple[float, float, list[int]]]:
    """Find contiguous word spans whose concatenated normalized text matches phrase."""
    target = _normalize(phrase)
    if not target:
        return []

    matches: list[tuple[float, float, list[int]]] = []
    n = len(words)
    for i in range(n):
        w_start = float(words[i]["start"])
        if within is not None and w_start < within[0] - 1e-6:
            continue
        acc = ""
        indices: list[int] = []
        for j in range(i, n):
            w_end = float(words[j]["end"])
            if within is not None and w_end > within[1] + 1e-6:
                break
            tok = _normalize(str(words[j].get("word", words[j].get("text", ""))))
            if not tok:
                continue
            acc += tok
            indices.append(j)
            if acc == target:
                matches.append((float(words[indices[0]]["start"]), float(words[indices[-1]]["end"]), list(indices)))
                break
            if not target.startswith(acc):
                break
    return matches


def resolve_cues(
    words: list[dict[str, Any]],
    cues: list[dict[str, Any]],
    fps: int = 24,
) -> dict[str, Any]:
    resolved: list[dict[str, Any]] = []
    errors: list[str] = []

    for cue in cues:
        cid = cue.get("id", "unnamed")
        say = cue.get("say", "")
        within_raw = cue.get("within")
        within = (float(within_raw[0]), float(within_raw[1])) if within_raw else None
        occ = int(cue.get("occ", 1))
        edge = str(cue.get("edge", "start")).lower()
        offset_sec = float(cue.get("offsetSec", 0.0))

        matches = find_phrase_matches(words, say, within=within)
        if len(matches) < occ or occ < 1:
            errors.append(
                f"Cue '{cid}': phrase '{say}' (occ={occ}, within={within}) not found (matches={len(matches)})"
            )
            continue

        span_start, span_end, indices = matches[occ - 1]
        if edge == "start":
            anchor_sec = span_start
        elif edge == "end":
            anchor_sec = span_end
        elif edge == "mid":
            anchor_sec = (span_start + span_end) / 2.0
        else:
            errors.append(f"Cue '{cid}': invalid edge '{edge}' (expected start|mid|end)")
            continue

        final_sec = max(0.0, anchor_sec + offset_sec)
        frame = sec_to_frame_floor(final_sec, fps=fps)

        entry = {
            "id": cid,
            "say": say,
            "occ": occ,
            "edge": edge,
            "matchedSpan": {"startSec": round(span_start, 4), "endSec": round(span_end, 4), "wordIndices": indices},
            "offsetSec": offset_sec,
            "resolvedSec": round(final_sec, 4),
            "frame": frame,
            "fps": fps,
        }
        if "action" in cue:
            entry["action"] = cue["action"]
        resolved.append(entry)

    return {
        "schemaVersion": 1,
        "fps": fps,
        "roundingPolicy": "floor_to_frame",
        "resolvedCount": len(resolved),
        "errors": errors,
        "cues": resolved,
    }


def run_self_test() -> int:
    """Built-in end-to-end verification using《鹿柴》four-line recitation word timestamps."""
    sample_words = [
        {"word": "空山", "start": 1.00, "end": 1.62},
        {"word": "不见", "start": 1.64, "end": 2.18},
        {"word": "人", "start": 2.20, "end": 2.68},
        {"word": "但闻", "start": 4.10, "end": 4.65},
        {"word": "人语", "start": 4.68, "end": 5.30},
        {"word": "响", "start": 5.32, "end": 5.95},
        {"word": "返景", "start": 8.03, "end": 8.71},
        {"word": "入", "start": 8.74, "end": 9.02},
        {"word": "深林", "start": 9.05, "end": 9.88},
        {"word": "复照", "start": 11.40, "end": 12.12},
        {"word": "青苔", "start": 12.15, "end": 12.84},
        {"word": "上", "start": 12.86, "end": 13.55},
    ]
    sample_cues = [
        {"id": "sub-line1-in", "say": "空山不见人", "occ": 1, "edge": "start", "action": "subtitle_in"},
        {"id": "sfx-echo-hit", "say": "人语响", "within": [3.5, 6.5], "occ": 1, "edge": "end", "action": "valley_echo"},
        {"id": "vfx-godray-peak", "say": "返景", "within": [7.5, 10.5], "occ": 1, "edge": "start", "action": "godray_surge"},
        {"id": "cam-moss-macro", "say": "青苔上", "within": [11.0, 14.0], "occ": 1, "edge": "start", "action": "macro_focus"},
    ]

    result = resolve_cues(sample_words, sample_cues, fps=24)
    assert not result["errors"], f"Unexpected errors: {result['errors']}"
    assert result["resolvedCount"] == 4

    by_id = {c["id"]: c for c in result["cues"]}
    assert by_id["vfx-godray-peak"]["frame"] == 192, f"Expected 192, got {by_id['vfx-godray-peak']['frame']}"
    assert by_id["cam-moss-macro"]["frame"] == 291, f"Expected 291, got {by_id['cam-moss-macro']['frame']}"
    assert by_id["sfx-echo-hit"]["frame"] == 142, f"Expected 142, got {by_id['sfx-echo-hit']['frame']}"

    print("=== resolve_word_cues.py --self-test: PASS ===")
    for c in result["cues"]:
        print(
            f"  {c['id']:18s} | say='{c['say']}' edge={c['edge']:5s} "
            f"-> {c['resolvedSec']:6.3f}s -> frame {c['frame']:4d} (@24fps)"
        )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Resolve word-anchored cues into floor-rounded 24fps frame numbers.")
    parser.add_argument("--words", type=Path, help="Path to words.json (list or {words: [...]})")
    parser.add_argument("--cues", type=Path, help="Path to cues input JSON (list or {cues: [...]})")
    parser.add_argument("--out", type=Path, help="Path to write cues.resolved.json")
    parser.add_argument("--fps", type=int, default=24, help="Target frame rate (default: 24)")
    parser.add_argument("--self-test", "--demo-test", action="store_true", dest="self_test", help="Run built-in self-test")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    if not args.words or not args.cues:
        parser.error("Provide --words and --cues, or run with --self-test.")

    words_raw = json.loads(args.words.read_text(encoding="utf-8"))
    words = words_raw["words"] if isinstance(words_raw, dict) else words_raw
    cues_raw = json.loads(args.cues.read_text(encoding="utf-8"))
    cues = cues_raw["cues"] if isinstance(cues_raw, dict) else cues_raw

    result = resolve_cues(words, cues, fps=args.fps)
    out_text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(out_text, encoding="utf-8")
        print(f"Wrote {args.out} ({result['resolvedCount']} resolved, {len(result['errors'])} errors)")
    else:
        print(out_text)

    return 0 if not result["errors"] else 1


if __name__ == "__main__":
    sys.exit(main())
