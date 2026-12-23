#!/usr/bin/env python3
"""
Build the complete 92.333s Episode 1 《鹿柴》 (唐·王维) v5 Concept-First 35mm Real-Film Master.
Outputs:
  1. High-bitrate archive master: output/lu-zhai-v5-archive-720p.mp4 (CRF 17, AAC 192k)
  2. Mobile preview (<50 MB):     output/lu-zhai-v5-mobile-preview.mp4 (CRF 21, AAC 160k)
  3. 15-shot final QC contact sheet: renders/v5-full-92s/v5-full-contact-sheet.png
"""
import os
import subprocess
import json
from PIL import Image, ImageDraw

BASE = "/workspace/poetry-cinema-demo/episodes/wang-wei-lu-zhai"
WORK = f"{BASE}/renders/v5-full-92s"
CLIPS = f"{WORK}/clips"
NORM = f"{WORK}/norm"
os.makedirs(NORM, exist_ok=True)
os.makedirs(f"{BASE}/output", exist_ok=True)

AUDIO_MASTER = f"{BASE}/audio/preview-mix-105s.wav"
SCRIM_PNG = f"{BASE}/audio/scrim-bottom-720p.png"
ASS_SUBS = f"{BASE}/audio/subtitles-karaoke.ass"

ARCHIVE_MP4 = f"{BASE}/output/lu-zhai-v5-archive-720p.mp4"
MOBILE_MP4 = f"{BASE}/output/lu-zhai-v5-mobile-preview.mp4"
CONTACT_SHEET = f"{WORK}/v5-full-contact-sheet.png"

XFADE_DUR = 0.40

# 15 shots, exact durations summing to 97.933s; minus 14 * 0.40s = 92.333s exact!
SHOTS = [
    ("S01", 5.000, "VO-01 终南辋川远山"),
    ("S02", 4.280, "VO-02 王维幽静山谷"),
    ("S03", 5.319, "VO-03 鹿柴木头篱笆"),
    ("S04", 8.450, "VO-04/05 竹径诗题"),
    ("S05", 8.854, "VO-06-08 诵诗深林"),
    ("S06", 3.365, "VO-09 复照青苔上"),
    ("S07", 7.335, "VO-10/11 空山幽谷"),
    ("S08", 7.240, "VO-12 竹林清溪衬静"),
    ("S09", 8.296, "VO-13/14 返景松枝夕阳"),
    ("S10", 3.548, "VO-15 山径鹿蹄印"),
    ("S11", 6.473, "VO-16 松根湿润青苔"),
    ("S12", 6.440, "VO-17/18a 唐风木亭书案"),
    ("S13", 5.701, "VO-18b/19 石上静观光影"),
    ("S14", 6.628, "VO-20 辋川诗中有画"),
    ("S15", 11.004, "VO-21 暮色林径尾声"),
]

# Verify total duration math
total_sum = sum(d for _, d, _ in SHOTS)
expected_total = total_sum - (len(SHOTS) - 1) * XFADE_DUR
print(f"[Plan] {len(SHOTS)} shots, sum={total_sum:.3f}s, xfade={XFADE_DUR}s x {len(SHOTS)-1}, expected={expected_total:.3f}s")
assert abs(expected_total - 92.333) < 0.002, f"Expected 92.333s, got {expected_total:.3f}s"

# Step 1: Normalize every clip to exact 1280x720 @ 24fps, yuv420p, exact frame-accurate duration
norm_paths = []
for sid, dur, label in SHOTS:
    src = f"{CLIPS}/{sid}.mp4"
    dst = f"{NORM}/{sid}_norm.mp4"
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-i", src,
        "-t", f"{dur:.6f}",
        "-vf", "scale=1280:720:force_original_aspect_ratio=increase:flags=lanczos,crop=1280:720,setsar=1,fps=24,format=yuv420p",
        "-c:v", "libx264", "-crf", "14", "-preset", "fast", "-an",
        dst
    ]
    subprocess.run(cmd, check=True)
    norm_paths.append(dst)
print("[Step 1] Normalized all 15 clips to 1280x720 @ 24fps.")

# Step 2: Assemble full 92.333s clean picture with 0.40s xfade cross-dissolves + 35mm optical post + 2.0s fade-to-black
# Build filter_complex cleanly
inputs = []
for p in norm_paths:
    inputs += ["-i", p]
inputs += ["-i", SCRIM_PNG, "-i", AUDIO_MASTER]

scrim_idx = len(norm_paths)
audio_idx = len(norm_paths) + 1

fc_parts = []
# Ensure uniform timebase on all video inputs
for i in range(len(norm_paths)):
    fc_parts.append(f"[{i}:v]settb=AVTB,fps=24,format=yuv420p[v{i}]")

cur_label = "v0"
cur_dur = SHOTS[0][1]
shot_midpoints = []
shot_start = 0.0
shot_midpoints.append((SHOTS[0][0], SHOTS[0][2], (SHOTS[0][1] - XFADE_DUR / 2) / 2))

for i in range(1, len(SHOTS)):
    offset = cur_dur - XFADE_DUR
    next_label = f"xf{i}"
    fc_parts.append(
        f"[{cur_label}][v{i}]xfade=transition=fade:duration={XFADE_DUR:.3f}:offset={offset:.6f}[{next_label}]"
    )
    # Record midpoint of shot i on final timeline
    s_start = offset + XFADE_DUR / 2
    cur_dur = offset + SHOTS[i][1]
    s_end = cur_dur - (XFADE_DUR / 2 if i < len(SHOTS) - 1 else 0.0)
    shot_midpoints.append((SHOTS[i][0], SHOTS[i][2], (s_start + s_end) / 2))
    cur_label = next_label

# Apply unified restrained 35mm Kodak Vision3 optical post + 2.0s fade-to-black synced to guqin tail (90.333s -> 92.333s)
# Then overlay DEC-010 bottom scrim and burn DEC-010 voice-synced karaoke ASS subtitles
ass_escaped = ASS_SUBS.replace("\\", "/").replace(":", "\\:")
fc_parts.append(
    f"[{cur_label}]"
    f"eq=saturation=0.92:contrast=1.03,"
    f"noise=alls=3:allf=t+u,"
    f"vignette=PI/7,"
    f"fade=t=out:st=90.333:d=2.000"
    f"[graded]"
)
fc_parts.append(
    f"[graded][{scrim_idx}:v]overlay=0:0:format=auto,"
    f"ass='{ass_escaped}',"
    f"format=yuv420p[vout]"
)

filter_complex = ";\n".join(fc_parts)

# Export High-Bitrate Archive Master (CRF 17, AAC 192k)
cmd_archive = [
    "ffmpeg", "-y", "-v", "warning",
    *inputs,
    "-filter_complex", filter_complex,
    "-map", "[vout]",
    "-map", f"{audio_idx}:a:0",
    "-t", "92.333",
    "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
    "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
    "-movflags", "+faststart",
    ARCHIVE_MP4
]
print("[Step 2] Rendering Archive Master (CRF 17, AAC 192k)...")
subprocess.run(cmd_archive, check=True)
print("[Step 2] Archive Master done:", ARCHIVE_MP4)

# Export Mobile Preview (<50 MB, CRF 21, AAC 160k) directly from Archive Master (fast & exact!)
cmd_mobile = [
    "ffmpeg", "-y", "-v", "warning",
    "-i", ARCHIVE_MP4,
    "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p",
    "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
    "-movflags", "+faststart",
    MOBILE_MP4
]
print("[Step 3] Rendering Mobile Preview (CRF 21, AAC 160k)...")
subprocess.run(cmd_mobile, check=True)
print("[Step 3] Mobile Preview done:", MOBILE_MP4)

# Step 4: Verify both outputs with ffprobe
for name, path in [("ARCHIVE", ARCHIVE_MP4), ("MOBILE", MOBILE_MP4)]:
    size_bytes = os.path.getsize(path)
    size_mb = size_bytes / (1024 * 1024)
    probe = subprocess.check_output([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration,size,bit_rate:stream=codec_type,codec_name,width,height,r_frame_rate,pix_fmt",
        "-of", "json", path
    ], text=True)
    info = json.loads(probe)
    dur = float(info["format"]["duration"])
    vstream = [s for s in info["streams"] if s["codec_type"] == "video"][0]
    astream = [s for s in info["streams"] if s["codec_type"] == "audio"][0]
    print(f"[QC {name}] {path}")
    print(f"  Size: {size_mb:.2f} MB ({size_bytes} bytes) | Duration: {dur:.3f}s")
    print(f"  Video: {vstream['codec_name']} {vstream['width']}x{vstream['height']} @ {vstream['r_frame_rate']} ({vstream['pix_fmt']})")
    print(f"  Audio: {astream['codec_name']}")
    if name == "MOBILE":
        assert size_mb < 50.0, f"Mobile preview exceeded 50 MB: {size_mb:.2f} MB!"

# Step 5: Extract 1 midpoint frame from every shot in the final ARCHIVE_MP4 and build 4x4 QC contact sheet
frames_dir = f"{WORK}/qc_frames"
os.makedirs(frames_dir, exist_ok=True)
cols, rows = 4, 4
tw, th = 480, 270
sheet = Image.new("RGB", (cols * tw, rows * th), (16, 18, 20))
draw = ImageDraw.Draw(sheet)

for idx, (sid, label, t_mid) in enumerate(shot_midpoints):
    fpath = f"{frames_dir}/{sid}.png"
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{t_mid:.3f}",
        "-i", ARCHIVE_MP4,
        "-frames:v", "1",
        fpath
    ], check=True)
    im = Image.open(fpath).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
    x = (idx % cols) * tw
    y = (idx // cols) * th
    sheet.paste(im, (x, y))
    draw.rectangle([x + 6, y + 6, x + 130, y + 32], fill=(0, 0, 0))
    draw.text((x + 12, y + 11), f"{sid} @{t_mid:.1f}s", fill=(255, 215, 102))

# Add final fade-to-black check frame at 91.2s in slot 16
fade_path = f"{frames_dir}/S15_fade.png"
subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "91.200", "-i", ARCHIVE_MP4, "-frames:v", "1", fade_path], check=True)
im_f = Image.open(fade_path).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
x = (15 % cols) * tw
y = (15 // cols) * th
sheet.paste(im_f, (x, y))
draw.rectangle([x + 6, y + 6, x + 165, y + 32], fill=(0, 0, 0))
draw.text((x + 12, y + 11), "END FADE @91.2s", fill=(255, 215, 102))

sheet.save(CONTACT_SHEET)
print("[QC Sheet] Saved:", CONTACT_SHEET, sheet.size)
