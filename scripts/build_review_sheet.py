#!/usr/bin/env python3
"""Standalone single-file HTML Review Sheet generator for Poetry Cinema (诗境).

Generates qa/review-sheet.html with base64-embedded frame images (extracted from an MP4
at each shot's anchor timestamp via ffmpeg, or falling back to LookDev/keyframe PNGs in
pre-render mode). Displays one row per shot/beat:
  - Shot ID, timecode & 24fps frame range
  - VO / subtitle text
  - Camera / asset summary
  - 4-level honest verification badges (已抽帧 / 已观看运动 / 已听音轨 / 老板认可)
  - Upstream SHA-256 freshness status
  - Embedded frame preview with click-to-zoom lightbox
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import subprocess
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent


def extract_frame_base64(video_path: Path, timestamp_sec: float, width: int = 640) -> str | None:
    cmd = [
        "ffmpeg", "-v", "error",
        "-ss", f"{max(0.0, timestamp_sec):.3f}",
        "-i", str(video_path),
        "-vframes", "1",
        "-vf", f"scale={width}:-1",
        "-f", "image2pipe", "-vcodec", "png", "-",
    ]
    res = subprocess.run(cmd, capture_output=True)
    if res.returncode != 0 or not res.stdout:
        return None
    return "data:image/png;base64," + base64.b64encode(res.stdout).decode("ascii")


def encode_image_base64(img_path: Path) -> str | None:
    if not img_path.exists():
        return None
    mime = "image/jpeg" if img_path.suffix.lower() in (".jpg", ".jpeg") else "image/png"
    return f"data:{mime};base64," + base64.b64encode(img_path.read_bytes()).decode("ascii")


def check_fingerprint_status(episode_id: str) -> tuple[str, str]:
    fp_path = REPO_ROOT / "episodes" / episode_id / "qa" / "review-fingerprint.json"
    if not fp_path.exists():
        return "UNRECORDED", "尚未运行 review_fingerprint.py --write"
    res = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "review_fingerprint.py"), "--episode", episode_id, "--check"],
        capture_output=True, text=True,
    )
    first_line = (res.stdout.strip().splitlines() or ["UNKNOWN"])[0]
    if res.returncode == 0:
        return "FRESH", first_line
    return "STALE", first_line


def fmt_tc(sec: float) -> str:
    m = int(sec // 60)
    s = sec - m * 60
    return f"{m:02d}:{s:05.2f}"


def load_shots_for_sheet(episode_id: str, demo_mode: bool) -> tuple[list[dict[str, Any]], int]:
    ep_dir = REPO_ROOT / "episodes" / episode_id
    poem_lines = []
    poem_path = ep_dir / "poem.json"
    if poem_path.exists():
        poem_data = json.loads(poem_path.read_text(encoding="utf-8"))
        poem_lines = [ln.get("simplified", "") for ln in poem_data.get("lines", [])]

    sb_path = ep_dir / ("storyboard.json" if demo_mode else "screenplay/storyboard-5col.json")
    if not sb_path.exists():
        sb_path = ep_dir / "storyboard.json"

    sb = json.loads(sb_path.read_text(encoding="utf-8"))
    fps = int(sb.get("video", {}).get("fps", 24))
    raw_shots = sb.get("shots", [])

    rows: list[dict[str, Any]] = []
    for idx, sh in enumerate(raw_shots):
        sid = sh.get("id") or sh.get("shotId") or f"SHOT-{idx+1:02d}"
        name = sh.get("name") or sh.get("title") or sid
        start = float(sh.get("startTime", sh.get("startSec", 0.0)))
        end = float(sh.get("endTime", sh.get("endSec", start + 5.0)))
        anchor = round((start + end) / 2.0, 2)
        start_f = int(round(start * fps))
        end_f = int(round(end * fps))

        subtitle = sh.get("subtitle") or sh.get("voText") or (poem_lines[idx] if idx < len(poem_lines) else "（纯声景留白）")
        easing = sh.get("easing", "-")
        fov_s = sh.get("fovStart", sh.get("fov", "-"))
        fov_e = sh.get("fovEnd", fov_s)
        assets = sh.get("assets", [])
        cam_summary = f"FOV {fov_s}°→{fov_e}° · 缓动 {easing}"
        if assets:
            cam_summary += " · 资产: " + ", ".join(str(a) for a in assets[:4])

        rows.append({
            "shotId": sid,
            "name": name,
            "startSec": start,
            "endSec": end,
            "anchorSec": anchor,
            "startFrame": start_f,
            "endFrame": end_f,
            "subtitle": subtitle,
            "cameraSummary": cam_summary,
        })
    return rows, fps


def render_html(
    episode_id: str,
    title: str,
    mode_label: str,
    fp_status: str,
    fp_detail: str,
    rows: list[dict[str, Any]],
    fps: int,
) -> str:
    tz_paris = timezone(timedelta(hours=1))
    now_str = datetime.now(tz_paris).strftime("%Y-%m-%d %H:%M CET")
    fp_color = "#2e8b57" if fp_status == "FRESH" else ("#c0392b" if fp_status == "STALE" else "#b78628")

    row_html_parts: list[str] = []
    for r in rows:
        img_tag = (
            f'<img src="{r["imgDataUri"]}" alt="{html.escape(r["shotId"])}" '
            f'class="thumb" onclick="openLightbox(this.src, \'{html.escape(r["shotId"] + " · " + r["name"])}\')" />'
            if r.get("imgDataUri")
            else '<div class="no-img">待渲染抽帧</div>'
        )
        badges = []
        for label, ok in r["verification"].items():
            cls = "badge ok" if ok else "badge pending"
            mark = "✓" if ok else "○"
            badges.append(f'<span class="{cls}">{mark} {label}</span>')

        row_html_parts.append(f"""
        <tr>
          <td class="col-id">
            <div class="shot-id">{html.escape(r["shotId"])}</div>
            <div class="shot-name">{html.escape(r["name"])}</div>
          </td>
          <td class="col-time">
            <div>{fmt_tc(r["startSec"])} – {fmt_tc(r["endSec"])}</div>
            <div class="meta">锚点 {r["anchorSec"]:.2f}s</div>
            <div class="meta">F{r["startFrame"]}–F{r["endFrame"]} @{fps}fps</div>
          </td>
          <td class="col-text">
            <div class="poem-line">{html.escape(r["subtitle"])}</div>
            <div class="meta">{html.escape(r["cameraSummary"])}</div>
          </td>
          <td class="col-verify">
            <div class="badge-wrap">{''.join(badges)}</div>
          </td>
          <td class="col-frame">{img_tag}</td>
        </tr>
        """)

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>诗境审片表 · {html.escape(title)}</title>
<style>
  :root {{
    --bg: #0f1c24;
    --panel: #162a36;
    --border: #2b463c;
    --ink: #f2ece1;
    --muted: #9eb5b8;
    --gold: #e8a248;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 28px;
    background: var(--bg); color: var(--ink);
    font-family: "Noto Serif CJK SC", "Songti SC", Georgia, serif;
    line-height: 1.55;
  }}
  header {{
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-end;
    border-bottom: 1px solid var(--border); padding-bottom: 16px; margin-bottom: 20px; gap: 12px;
  }}
  h1 {{ margin: 0; font-size: 24px; color: var(--gold); letter-spacing: 2px; }}
  .sub {{ color: var(--muted); font-size: 13px; margin-top: 4px; }}
  .fp-pill {{
    padding: 6px 12px; border-radius: 6px; font-size: 12px;
    background: {fp_color}; color: #fff; font-family: monospace;
  }}
  table {{ width: 100%; border-collapse: collapse; background: var(--panel); border-radius: 8px; overflow: hidden; }}
  th, td {{ padding: 12px 14px; border-bottom: 1px solid #223b47; vertical-align: top; text-align: left; }}
  th {{ background: #102029; color: var(--gold); font-size: 13px; font-weight: 600; letter-spacing: 1px; }}
  .shot-id {{ font-family: monospace; color: var(--gold); font-weight: 700; font-size: 13px; }}
  .shot-name {{ font-size: 14px; margin-top: 3px; }}
  .col-time {{ white-space: nowrap; font-family: monospace; font-size: 13px; }}
  .poem-line {{ font-size: 16px; color: #f7f3e8; margin-bottom: 6px; }}
  .meta {{ font-size: 12px; color: var(--muted); }}
  .badge-wrap {{ display: flex; flex-direction: column; gap: 5px; }}
  .badge {{ display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 12px; width: fit-content; }}
  .badge.ok {{ background: #1f4d3a; color: #a9f0cb; border: 1px solid #2f7a5b; }}
  .badge.pending {{ background: #1d2c35; color: #8ca1ad; border: 1px solid #324a58; }}
  .thumb {{
    width: 240px; height: auto; border-radius: 6px; border: 1px solid var(--border);
    cursor: zoom-in; display: block; transition: transform .15s ease;
  }}
  .thumb:hover {{ transform: scale(1.02); border-color: var(--gold); }}
  .no-img {{
    width: 240px; height: 135px; display: flex; align-items: center; justify-content: center;
    background: #102029; border: 1px dashed var(--border); border-radius: 6px; color: var(--muted); font-size: 12px;
  }}
  #lightbox {{
    display: none; position: fixed; inset: 0; background: rgba(6, 12, 16, 0.92);
    z-index: 999; align-items: center; justify-content: center; flex-direction: column; padding: 24px;
  }}
  #lightbox img {{ max-width: 92vw; max-height: 82vh; border: 1px solid var(--gold); border-radius: 8px; }}
  #lb-cap {{ margin-top: 12px; color: var(--gold); font-size: 14px; }}
</style>
</head>
<body>
  <header>
    <div>
      <h1>诗境 · 逐镜图文审片表 — {html.escape(title)}</h1>
      <div class="sub">剧集：{html.escape(episode_id)} · 模式：{html.escape(mode_label)} · 共 {len(rows)} 镜 · 生成时间：{now_str}</div>
    </div>
    <div class="fp-pill" title="{html.escape(fp_detail)}">上游指纹：{fp_status}</div>
  </header>
  <table>
    <thead>
      <tr>
        <th style="width:14%">镜头</th>
        <th style="width:14%">时间码 / 帧区间</th>
        <th style="width:30%">旁白 / 字幕与调度摘要</th>
        <th style="width:16%">诚实验证状态</th>
        <th style="width:26%">锚点实帧预览（点击放大）</th>
      </tr>
    </thead>
    <tbody>
      {''.join(row_html_parts)}
    </tbody>
  </table>
  <div id="lightbox" onclick="this.style.display='none'">
    <img id="lb-img" src="" alt="" />
    <div id="lb-cap"></div>
  </div>
  <script>
    function openLightbox(src, cap) {{
      document.getElementById('lb-img').src = src;
      document.getElementById('lb-cap').textContent = cap + '（点击任意处关闭）';
      document.getElementById('lightbox').style.display = 'flex';
    }}
  </script>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Build standalone single-file HTML review sheet.")
    parser.add_argument("--episode", default="wang-wei-lu-zhai", help="Episode folder name under episodes/")
    parser.add_argument("--demo-mp4", type=Path, default=None, help="Path to MP4 to extract anchor frames from")
    parser.add_argument("--out", type=Path, default=None, help="Output HTML path")
    args = parser.parse_args()

    ep_dir = REPO_ROOT / "episodes" / args.episode
    ep_json = json.loads((ep_dir / "episode.json").read_text(encoding="utf-8"))
    title = ep_json.get("title", args.episode)
    demo_mode = bool(args.demo_mp4)
    out_path = args.out or (ep_dir / "qa" / "review-sheet.html")

    rows, fps = load_shots_for_sheet(args.episode, demo_mode=demo_mode)
    fp_status, fp_detail = check_fingerprint_status(args.episode)

    lookdev_plates = sorted((ep_dir / "art" / "lookdev").glob("*.png"))
    extracted_count = 0

    for idx, r in enumerate(rows):
        uri = None
        if args.demo_mp4 and args.demo_mp4.exists():
            uri = extract_frame_base64(args.demo_mp4, r["anchorSec"])
        elif idx < len(lookdev_plates):
            uri = encode_image_base64(lookdev_plates[idx])
        if uri:
            extracted_count += 1
        r["imgDataUri"] = uri
        r["verification"] = {
            "已抽帧": bool(uri),
            "已观看运动": False,
            "已听音轨": False,
            "老板认可": False,
        }

    mode_label = f"MP4 实帧抽检 ({args.demo_mp4.name})" if (args.demo_mp4 and args.demo_mp4.exists()) else "预渲染 LookDev 静态板"
    html_str = render_html(args.episode, title, mode_label, fp_status, fp_detail, rows, fps)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html_str, encoding="utf-8")

    print(f"Generated standalone review sheet: {out_path} ({len(rows)} rows, {extracted_count} embedded PNG frames, {out_path.stat().st_size:,} bytes)")
    print(f"Upstream fingerprint status      : {fp_status}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
