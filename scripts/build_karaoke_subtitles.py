#!/usr/bin/env python3
"""
Build high-contrast, word-synced ASS karaoke subtitles (DEC-010) and
720p bottom ink gradient scrim for Poetry Cinema episodes.

Reads:
  - episodes/<ep>/audio/words.json
  - episodes/<ep>/audio/timing-delta-report.json
  - episodes/<ep>/screenplay/storyboard-5col.json

Writes:
  - episodes/<ep>/audio/subtitles-karaoke.ass  (full episode, all VO segments)
  - episodes/<ep>/audio/scrim-bottom-720p.png  (1280x720 smooth dark ink bottom scrim)
"""

import argparse
import json
import math
import re
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

OPEN_PUNCT = set("「『《（(“‘")
CLOSE_OR_SEP_PUNCT = set("，。、？！：；」』》）)”’·…—　 ")

# Explicit clean punctuated overrides where storyboard lacks VO text (e.g. SHOT-24 closing)
# or where poem title needs clean spacing.
VO_TEXT_OVERRIDES: dict[str, str] = {
    "VO-05": "鹿柴　唐 · 王维",
    "VO-21": "下次路过一片安静的树林，不妨也停下来，看看光影。这里是《诗境》，我们下一首诗再见。",
}


def strip_pinyin_parens(text: str) -> str:
    """Remove inline pinyin annotations like （Wǎngchuān） or （Lù Zhài）."""
    return re.sub(r"（[^）]*）", "", text).strip()


def format_ass_time(sec: float) -> str:
    sec = max(0.0, sec)
    total_cs = int(round(sec * 100))
    cs = total_cs % 100
    total_s = total_cs // 100
    s = total_s % 60
    total_m = total_s // 60
    m = total_m % 60
    h = total_m // 60
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def build_scrim_png(out_path: Path, width: int = 1280, height: int = 720,
                    y_start: int = 530, max_alpha: int = 178) -> None:
    """Generate a smooth ease-in dark ink bottom gradient scrim PNG."""
    arr = np.zeros((height, width, 4), dtype=np.uint8)
    # Deep ink tone #0A0E12
    arr[:, :, 0] = 10
    arr[:, :, 1] = 14
    arr[:, :, 2] = 18

    span = max(1, height - y_start)
    for y in range(y_start, height):
        u = (y - y_start) / float(span)
        # Smoothstep cubic ease-in-out biased to reach rich opacity behind text
        eased = u * u * (3.0 - 2.0 * u)
        eased = math.pow(eased, 0.85)
        alpha = int(round(max_alpha * min(1.0, max(0.0, eased))))
        arr[y, :, 3] = alpha

    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr, mode="RGBA").save(out_path)


def align_punctuation(words: list[dict[str, Any]], ref_text: str) -> list[dict[str, Any]]:
    """
    Attach leading/trailing punctuation from ref_text onto each spoken character
    in words while preserving 100% of exact start/end timestamps from words.json.
    """
    clean_ref = strip_pinyin_parens(ref_text)
    tokens: list[dict[str, Any]] = [
        {
            "word": w["word"],
            "start": float(w["start"]),
            "end": float(w["end"]),
            "lead": "",
            "trail": "",
        }
        for w in words
    ]

    wi = 0
    pending_lead = ""
    for ch in clean_ref:
        if wi < len(tokens) and ch == tokens[wi]["word"]:
            if pending_lead:
                tokens[wi]["lead"] += pending_lead
                pending_lead = ""
            wi += 1
        elif ch in OPEN_PUNCT:
            pending_lead += ch
        elif ch in CLOSE_OR_SEP_PUNCT:
            if wi > 0:
                tokens[wi - 1]["trail"] += ch
            else:
                pending_lead += ch
        else:
            pass

    if wi != len(tokens):
        raise ValueError(
            f"Alignment mismatch: matched {wi}/{len(tokens)} chars. "
            f"Spoken='{''.join(t['word'] for t in tokens)}' vs Ref='{clean_ref}'"
        )
    return tokens


def split_tokens_into_lines(tokens: list[dict[str, Any]], max_chars: int = 18) -> list[list[dict[str, Any]]]:
    """
    Split a long VO segment into sequential 1-line subtitle cues (each <= max_chars
    spoken Chinese characters) at natural sentence/clause boundaries.
    """
    n = len(tokens)
    if n <= max_chars:
        return [tokens]

    candidates: list[tuple[int, float, int]] = []
    mid = n / 2.0
    for i in range(3, n - 3):
        trail = tokens[i - 1]["trail"]
        pause = tokens[i]["start"] - tokens[i - 1]["end"]
        dist = abs(i - mid)
        if any(p in trail for p in "。？！"):
            candidates.append((0, dist - pause * 8.0, i))
        elif any(p in trail for p in "，；、"):
            candidates.append((1, dist - pause * 5.0, i))
        elif pause >= 0.25:
            candidates.append((2, dist - pause * 5.0, i))

    if candidates:
        candidates.sort()
        split_idx = candidates[0][2]
    else:
        split_idx = n // 2

    return split_tokens_into_lines(tokens[:split_idx], max_chars) + split_tokens_into_lines(tokens[split_idx:], max_chars)


def build_karaoke_text(line_tokens: list[dict[str, Any]], line_start: float) -> str:
    """
    Build ASS karaoke text with {\\kf<cs>} smooth sweep tags and zero cumulative drift.
    """
    parts: list[str] = []
    emitted_cs = 0

    def advance_to(target_sec: float) -> int:
        nonlocal emitted_cs
        target_cs = max(emitted_cs, int(round((target_sec - line_start) * 100)))
        delta = target_cs - emitted_cs
        emitted_cs = target_cs
        return delta

    for tok in line_tokens:
        gap_cs = advance_to(tok["start"])
        if gap_cs > 0:
            parts.append("{\\k" + str(gap_cs) + "}" + tok["lead"])
        elif tok["lead"]:
            parts.append("{\\k0}" + tok["lead"])

        dur_cs = advance_to(tok["end"])
        if dur_cs < 1:
            dur_cs = 1
            emitted_cs += 1
        parts.append("{\\kf" + str(dur_cs) + "}" + tok["word"])

        if tok["trail"]:
            parts.append("{\\k0}" + tok["trail"])

    return "".join(parts)


def generate_ass(episode_dir: Path, out_ass: Path, out_scrim: Path) -> dict[str, Any]:
    words_data = json.loads((episode_dir / "audio/words.json").read_text(encoding="utf-8"))
    timing_data = json.loads((episode_dir / "audio/timing-delta-report.json").read_text(encoding="utf-8"))
    sb_data = json.loads((episode_dir / "screenplay/storyboard-5col.json").read_text(encoding="utf-8"))

    sb_map: dict[str, dict[str, Any]] = {}
    for item in (sb_data.get("shots", sb_data) if isinstance(sb_data, dict) else sb_data):
        if isinstance(item, dict) and item.get("shotId"):
            sb_map[item["shotId"]] = item

    words_by_vo: dict[str, list[dict[str, Any]]] = {}
    for w in words_data["words"]:
        words_by_vo.setdefault(w["voSegmentId"], []).append(w)

    raw_cues: list[dict[str, Any]] = []
    for shot in timing_data["shots"]:
        vo_id = shot.get("voSegmentId")
        if not vo_id or vo_id not in words_by_vo:
            continue
        ws = words_by_vo[vo_id]
        shot_id = shot["shotId"]
        shot_type = shot.get("type", "narrative_vo")
        shot_start = float(shot["shotStartSec"])
        shot_end = float(shot["shotEndSec"])

        if vo_id in VO_TEXT_OVERRIDES:
            ref_text = VO_TEXT_OVERRIDES[vo_id]
        else:
            sb = sb_map.get(shot_id, {})
            subs = sb.get("subtitles", [])
            chosen = ""
            for s in subs:
                if s.get("style") in ("narration", "poemLine"):
                    chosen = s.get("text", "")
                    break
            if not chosen and subs:
                chosen = subs[-1].get("text", "")
            ref_text = chosen or "".join(w["word"] for w in ws)

        tokens = align_punctuation(ws, ref_text)
        lines = split_tokens_into_lines(tokens, max_chars=18)
        style = "Poem" if shot_type == "poem_recitation" else "Narration"

        for idx, line_toks in enumerate(lines):
            first_start = line_toks[0]["start"]
            last_end = line_toks[-1]["end"]
            line_start = max(shot_start + 0.04, first_start - 0.12)
            line_end = min(shot_end - 0.04, last_end + 0.24)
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

    # Prevent any overlap between consecutive cues
    for i in range(len(raw_cues) - 1):
        nxt_start = raw_cues[i + 1]["start"]
        if raw_cues[i]["end"] > nxt_start - 0.04:
            raw_cues[i]["end"] = max(raw_cues[i]["tokens"][-1]["end"] + 0.02, nxt_start - 0.04)
            if raw_cues[i]["end"] >= nxt_start:
                raw_cues[i + 1]["start"] = raw_cues[i]["end"] + 0.02

    # ASS Header (1280x720 PlayRes, Noto Serif CJK SC Bold)
    # Spoken (PrimaryColour):   Radiant Tang Gold #FFD166 -> &H0066D1FF
    # Unspoken (SecondaryColour): Soft Warm Ivory  #EAE6DC -> &H00DCE6EA
    # Outline (OutlineColour):  Deep Ink          #0B0F13 -> &H00130F0B
    header = """[Script Info]
Title: 诗境 · 鹿柴 (Karaoke Subtitles - DEC-010)
ScriptType: v4.00+
WrapStyle: 2
ScaledBorderAndShadow: yes
PlayResX: 1280
PlayResY: 720
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Narration,Noto Serif CJK SC,46,&H0066D1FF,&H00DCE6EA,&H00130F0B,&H96060A0D,-1,0,0,0,100,100,1.5,0,1,2.8,1.8,2,72,72,52,1
Style: Poem,Noto Serif CJK SC,56,&H0066D1FF,&H00F0ECE2,&H00130F0B,&H96060A0D,-1,0,0,0,100,100,6,0,1,3.0,2.0,2,72,72,50,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    events: list[str] = []
    for cue in raw_cues:
        ktext = build_karaoke_text(cue["tokens"], cue["start"])
        tagged = "{\\fad(90,120)}" + ktext
        events.append(
            f"Dialogue: 0,{format_ass_time(cue['start'])},{format_ass_time(cue['end'])},"
            f"{cue['style']},{cue['voSegmentId']},0,0,0,,{tagged}"
        )

    out_ass.parent.mkdir(parents=True, exist_ok=True)
    out_ass.write_text(header + "\n".join(events) + "\n", encoding="utf-8")

    build_scrim_png(out_scrim, width=1280, height=720, y_start=530, max_alpha=178)

    return {
        "cueCount": len(raw_cues),
        "wordCount": len(words_data["words"]),
        "assPath": str(out_ass),
        "scrimPath": str(out_scrim),
        "cues": [
            {
                "shotId": c["shotId"],
                "voSegmentId": c["voSegmentId"],
                "style": c["style"],
                "start": round(c["start"], 2),
                "end": round(c["end"], 2),
                "chars": len(c["tokens"]),
                "plain": c["plain"],
            }
            for c in raw_cues
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build ASS karaoke subtitles + bottom scrim PNG (DEC-010)")
    parser.add_argument(
        "--episode-dir",
        type=Path,
        default=Path("/workspace/poetry-cinema-demo/episodes/wang-wei-lu-zhai"),
    )
    parser.add_argument("--out-ass", type=Path, default=None)
    parser.add_argument("--out-scrim", type=Path, default=None)
    args = parser.parse_args()

    out_ass = args.out_ass or (args.episode_dir / "audio/subtitles-karaoke.ass")
    out_scrim = args.out_scrim or (args.episode_dir / "audio/scrim-bottom-720p.png")
    summary = generate_ass(args.episode_dir, out_ass, out_scrim)
    print(f"Generated {summary['cueCount']} karaoke cues ({summary['wordCount']} words) -> {summary['assPath']}")
    print(f"Generated bottom scrim -> {summary['scrimPath']}")
    for c in summary["cues"]:
        print(f"  {c['shotId']} {c['voSegmentId']} [{c['start']:5.2f}..{c['end']:5.2f}s] ({c['style']:9s}, {c['chars']:2d}ch): {c['plain']}")


if __name__ == "__main__":
    main()
