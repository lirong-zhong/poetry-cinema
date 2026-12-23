#!/usr/bin/env python3
"""Real-font subtitle pixel-width checker for Poetry Cinema (诗境).

Measures exact rendered pixel width of Chinese subtitle lines using Pillow (PIL.ImageFont)
with a real installed CJK Serif/Songti font on the box (auto-discovered via fc-list or
passed via --font), against both 16:9 and 9:16 safeArea widths from episode.json.
Flags any line that would wrap unexpectedly.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from PIL import ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent


def discover_cjk_serif_font() -> tuple[Path, int]:
    """Auto-discover a real CJK Serif/Songti font on the box via fc-list."""
    preferred = [
        Path("/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc"),
        Path("/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc"),
        Path("/usr/share/fonts/truetype/noto/NotoSerifCJK-Regular.ttc"),
    ]
    for p in preferred:
        if p.exists():
            # Index 2 in NotoSerifCJK .ttc is typically SC (Simplified Chinese); 0 also covers CJK
            return p, 0

    try:
        out = subprocess.run(["fc-list", ":lang=zh", "file", "family"], capture_output=True, text=True, check=True).stdout
        lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
        # Prefer Serif / Song / Ming
        for kw in ("Serif", "Song", "Ming", "FangSong", "Kai"):
            for ln in lines:
                if kw.lower() in ln.lower():
                    fpath = Path(ln.split(":", 1)[0].strip())
                    if fpath.exists():
                        return fpath, 0
        if lines:
            fpath = Path(lines[0].split(":", 1)[0].strip())
            if fpath.exists():
                return fpath, 0
    except Exception:
        pass

    raise FileNotFoundError("No CJK font found on system; pass --font /path/to/font.ttc")


def load_safe_areas(episode_id: str) -> dict[str, int]:
    ep_path = REPO_ROOT / "episodes" / episode_id / "episode.json"
    if ep_path.exists():
        ep = json.loads(ep_path.read_text(encoding="utf-8"))
        sa = ep.get("safeArea", {})
        return {
            "16:9": int(sa.get("16:9", {}).get("maxSubtitleWidthPx", 1024)),
            "9:16": int(sa.get("9:16", {}).get("maxSubtitleWidthPx", 592)),
        }
    return {"16:9": 1024, "9:16": 592}


def measure_line_px(text: str, font: ImageFont.FreeTypeFont, letter_spacing_px: float = 0.0) -> int:
    if not text:
        return 0
    bbox = font.getbbox(text)
    width = bbox[2] - bbox[0]
    if letter_spacing_px > 0 and len(text) > 1:
        width += int(round(letter_spacing_px * (len(text) - 1)))
    return int(width)


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure subtitle lines against 16:9 and 9:16 safeArea pixel widths.")
    parser.add_argument("--episode", default="wang-wei-lu-zhai", help="Episode id for safeArea lookup")
    parser.add_argument("--font", type=Path, default=None, help="Path to .ttf/.otf/.ttc CJK font")
    parser.add_argument("--size-16x9", type=int, default=42, help="Font size in px for 16:9 (1280x720, default: 42)")
    parser.add_argument("--size-9x16", type=int, default=36, help="Font size in px for 9:16 (720x1280, default: 36)")
    parser.add_argument("--letter-spacing", type=float, default=4.0, help="Extra letter spacing in px (default: 4.0)")
    parser.add_argument("--lines", nargs="+", help="Subtitle lines to check")
    parser.add_argument("--file", type=Path, help="Optional text file with one subtitle line per line")
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    args = parser.parse_args()

    lines: list[str] = list(args.lines or [])
    if args.file and args.file.exists():
        lines.extend(ln.strip() for ln in args.file.read_text(encoding="utf-8").splitlines() if ln.strip())
    if not lines:
        parser.error("Provide --lines or --file.")

    font_path, font_idx = (args.font, 0) if args.font else discover_cjk_serif_font()
    font_16 = ImageFont.truetype(str(font_path), size=args.size_16x9, index=font_idx)
    font_9 = ImageFont.truetype(str(font_path), size=args.size_9x16, index=font_idx)
    safe = load_safe_areas(args.episode)

    rows: list[dict[str, Any]] = []
    overflow_count = 0
    for text in lines:
        w16 = measure_line_px(text, font_16, letter_spacing_px=args.letter_spacing)
        w9 = measure_line_px(text, font_9, letter_spacing_px=args.letter_spacing)
        fit16 = w16 <= safe["16:9"]
        fit9 = w9 <= safe["9:16"]
        if not fit16 or not fit9:
            overflow_count += 1
        rows.append({
            "text": text,
            "chars": len(text),
            "width16x9Px": w16,
            "limit16x9Px": safe["16:9"],
            "fit16x9": fit16,
            "width9x16Px": w9,
            "limit9x16Px": safe["9:16"],
            "fit9x16": fit9,
        })

    report = {
        "status": "PASS" if overflow_count == 0 else "OVERFLOW",
        "fontPath": str(font_path),
        "size16x9Px": args.size_16x9,
        "size9x16Px": args.size_9x16,
        "letterSpacingPx": args.letter_spacing,
        "safeAreaLimitsPx": safe,
        "overflowCount": overflow_count,
        "lines": rows,
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"=== Subtitle Text-Fit Check [{report['status']}] ===")
        print(f"Font   : {font_path} (16:9={args.size_16x9}px, 9:16={args.size_9x16}px, tracking={args.letter_spacing}px)")
        print(f"Limits : 16:9 <= {safe['16:9']}px | 9:16 <= {safe['9:16']}px")
        for r in rows:
            s16 = "OK" if r["fit16x9"] else "WRAP!"
            s9 = "OK" if r["fit9x16"] else "WRAP!"
            print(
                f"  「{r['text']}」 ({r['chars']}字) | "
                f"16:9: {r['width16x9Px']:4d}/{r['limit16x9Px']}px [{s16}] | "
                f"9:16: {r['width9x16Px']:4d}/{r['limit9x16Px']}px [{s9}]"
            )

    return 0 if overflow_count == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
