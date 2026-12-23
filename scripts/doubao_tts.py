#!/usr/bin/env python3
"""
Volcengine Doubao TTS 2.0 (Seed-TTS 2.0) reusable synthesis & living-poem assembly CLI
for 《诗境》 Poetry Cinema.

Security:
  - Reads VOLC_SPEECH_API_KEY strictly from os.environ at runtime.
  - Never prints, logs, or persists the API key.

Quota tracking:
  - Persists cumulative billed characters in /workspace/poetry-cinema-demo/flow/doubao-tts-usage.json
  - Default trial quota: 20,000 chars; emits QUOTA_ALERT_85 at >= 85% (17,000 chars).
"""

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import uuid
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

API_ENDPOINT = "https://openspeech.bytedance.com/api/v3/tts/unidirectional"
DEFAULT_RESOURCE_ID = "seed-tts-2.0"
DEFAULT_USAGE_PATH = Path("/workspace/poetry-cinema-demo/flow/doubao-tts-usage.json")
QUOTA_CHARS = 20000
ALERT_THRESHOLD_RATIO = 0.85
ALERT_THRESHOLD_CHARS = int(QUOTA_CHARS * ALERT_THRESHOLD_RATIO)

# Default DEC-006 classical poetry pronunciation dictionary for 《鹿柴》
DEFAULT_PRONUNCIATION_TONES = [
    "鹿柴/(lu4)(zhai4)",
    "返景/(fan3)(jing3)",
    "青苔/(qing1)(tai2)",
    "辋川/(wang3)(chuan1)",
    "复照/(fu4)(zhao4)",
    "柴就是/(zhai4)(jiu4)(shi4)",
]


def load_usage(usage_path: Path = DEFAULT_USAGE_PATH) -> Dict[str, Any]:
    if usage_path.exists():
        with usage_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = {}
    used = int(data.get("usedChars", 0))
    quota = int(data.get("quotaChars", QUOTA_CHARS))
    ratio = float(data.get("alertThresholdRatio", ALERT_THRESHOLD_RATIO))
    threshold = int(data.get("alertThresholdChars", int(quota * ratio)))
    return {
        "quotaChars": quota,
        "alertThresholdRatio": ratio,
        "alertThresholdChars": threshold,
        "usedChars": used,
        "remainingChars": max(0, quota - used),
        "percentUsed": round((used / quota) * 100.0, 2) if quota > 0 else 0.0,
        "alertTriggered": used >= threshold,
        "updatedAt": data.get("updatedAt", ""),
        "calls": data.get("calls", []),
    }


def record_usage(
    chars: int,
    speaker: str,
    resource_id: str,
    billing_source: str,
    text_preview: str,
    log_id: str = "",
    usage_path: Path = DEFAULT_USAGE_PATH,
) -> Dict[str, Any]:
    usage_path.parent.mkdir(parents=True, exist_ok=True)
    data = load_usage(usage_path)
    now_iso = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    data["usedChars"] = int(data["usedChars"]) + int(chars)
    quota = int(data["quotaChars"])
    threshold = int(data["alertThresholdChars"])
    data["remainingChars"] = max(0, quota - data["usedChars"])
    data["percentUsed"] = round((data["usedChars"] / quota) * 100.0, 2) if quota > 0 else 0.0
    data["alertTriggered"] = data["usedChars"] >= threshold
    data["updatedAt"] = now_iso
    data["calls"].append(
        {
            "timestamp": now_iso,
            "chars": int(chars),
            "billingSource": billing_source,
            "speaker": speaker,
            "resourceId": resource_id,
            "textPreview": text_preview[:40],
            "logId": log_id,
        }
    )

    tmp_path = usage_path.with_suffix(".json.tmp")
    with tmp_path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, usage_path)

    if data["alertTriggered"]:
        msg = (
            f"QUOTA_ALERT_85: Doubao TTS usage reached {data['usedChars']} / {quota} chars "
            f"({data['percentUsed']}%, threshold {threshold} chars / 85%)."
        )
        print(msg, file=sys.stdout)
        print(msg, file=sys.stderr)

    return data


def synthesize_line(
    text: str,
    speaker: str,
    *,
    resource_id: str = DEFAULT_RESOURCE_ID,
    audio_format: str = "pcm",
    sample_rate: int = 48000,
    speech_rate: int = 0,
    loudness_rate: int = 0,
    pitch: int = 0,
    context_texts: Optional[List[str]] = None,
    pronunciation_tones: Optional[List[str]] = None,
    enable_subtitle: bool = False,
    usage_path: Path = DEFAULT_USAGE_PATH,
    timeout_s: int = 60,
) -> Tuple[bytes, Dict[str, Any]]:
    api_key = os.environ.get("VOLC_SPEECH_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Missing environment variable VOLC_SPEECH_API_KEY")

    req_id = str(uuid.uuid4())
    headers = {
        "X-Api-Key": api_key,
        "X-Api-Resource-Id": resource_id,
        "X-Api-Request-Id": req_id,
        "X-Control-Require-Usage-Tokens-Return": "*",
        "Content-Type": "application/json",
        "Connection": "keep-alive",
    }

    additions_obj: Dict[str, Any] = {
        "explicit_language": "zh-cn",
        "disable_markdown_filter": True,
        "disable_emoji_filter": True,
    }
    if context_texts:
        additions_obj["context_texts"] = context_texts
    if pronunciation_tones:
        additions_obj["pronunciation_dict"] = {"tone": pronunciation_tones}
    if pitch != 0:
        additions_obj["post_process"] = {"pitch": int(pitch)}

    audio_params: Dict[str, Any] = {
        "format": audio_format,
        "sample_rate": int(sample_rate),
        "speech_rate": int(speech_rate),
        "loudness_rate": int(loudness_rate),
    }
    if audio_format == "mp3":
        audio_params["bit_rate"] = 160000
    if enable_subtitle:
        audio_params["enable_subtitle"] = True

    payload = {
        "req_params": {
            "text": text,
            "speaker": speaker,
            "audio_params": audio_params,
            "additions": json.dumps(additions_obj, ensure_ascii=False),
        }
    }

    resp = requests.post(
        API_ENDPOINT,
        headers=headers,
        json=payload,
        stream=True,
        timeout=timeout_s,
    )
    log_id = resp.headers.get("X-Tt-Logid", "")
    if resp.status_code != 200:
        body_snippet = resp.text[:400]
        raise RuntimeError(
            f"Doubao TTS HTTP {resp.status_code} (logId={log_id}): {body_snippet}"
        )

    audio_chunks: List[bytes] = []
    words: List[Dict[str, Any]] = []
    billed_chars: Optional[int] = None

    for raw_line in resp.iter_lines(decode_unicode=True):
        if not raw_line:
            continue
        line = raw_line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue

        code = obj.get("code")
        if code not in (0, 20000000, None):
            raise RuntimeError(
                f"Doubao TTS API error code={code} message={obj.get('message')} (logId={log_id})"
            )

        data_b64 = obj.get("data")
        if data_b64:
            audio_chunks.append(base64.b64decode(data_b64))

        sentence = obj.get("sentence")
        if isinstance(sentence, dict) and sentence.get("words"):
            words.extend(sentence["words"])

        usage = obj.get("usage")
        if isinstance(usage, dict) and usage.get("text_words") is not None:
            billed_chars = int(usage["text_words"])

    audio_bytes = b"".join(audio_chunks)
    if not audio_bytes:
        raise RuntimeError(f"Doubao TTS returned empty audio stream (logId={log_id})")

    billing_source = "api_usage_text_words" if billed_chars is not None else "local_len_fallback"
    chars_used = billed_chars if billed_chars is not None else len(text)
    usage_state = record_usage(
        chars=chars_used,
        speaker=speaker,
        resource_id=resource_id,
        billing_source=billing_source,
        text_preview=text,
        log_id=log_id,
        usage_path=usage_path,
    )

    meta = {
        "logId": log_id,
        "requestId": req_id,
        "speaker": speaker,
        "resourceId": resource_id,
        "format": audio_format,
        "sampleRate": sample_rate,
        "charsBilled": chars_used,
        "billingSource": billing_source,
        "bytes": len(audio_bytes),
        "words": words,
        "usage": {
            "usedChars": usage_state["usedChars"],
            "quotaChars": usage_state["quotaChars"],
            "percentUsed": usage_state["percentUsed"],
            "alertTriggered": usage_state["alertTriggered"],
        },
    }
    return audio_bytes, meta


def write_pcm_to_wav(pcm_bytes: bytes, wav_path: Path, sample_rate: int = 48000) -> None:
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)  # 16-bit signed LE PCM
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)


def run_ffmpeg(args: List[str]) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", *args],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed ({proc.returncode}): {proc.stderr[-600:]}")
    return proc


def trim_segment_boundary(
    in_wav: Path,
    out_wav: Path,
    threshold_db: float = -40.0,
    pad_edge_s: float = 0.03,
    sample_rate: int = 48000,
) -> float:
    """
    Following ban-ge/living-poem: trim leading and trailing silence below -40 dBFS
    to find true dry speech boundaries, preserving a tiny natural edge cushion (30ms)
    and smooth 15ms micro-fades so no consonant or breath is clipped.
    """
    af = (
        f"silenceremove=start_periods=1:start_duration=0.01:start_threshold={threshold_db}dB,"
        f"areverse,"
        f"silenceremove=start_periods=1:start_duration=0.01:start_threshold={threshold_db}dB,"
        f"areverse,"
        f"apad=pad_dur={pad_edge_s},"
        f"afade=t=in:st=0:d=0.015"
    )
    run_ffmpeg(
        [
            "-i",
            str(in_wav),
            "-af",
            af,
            "-ar",
            str(sample_rate),
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ]
    )
    # Measure exact duration
    return get_duration_s(out_wav)


def get_duration_s(audio_path: Path) -> float:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(audio_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(proc.stdout.strip())


def measure_loudness(audio_path: Path) -> Dict[str, float]:
    proc = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-i",
            str(audio_path),
            "-af",
            "ebur128=peak=true",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    stderr = proc.stderr
    # Parse Summary block at end of ebur128 output
    summary_idx = stderr.rfind("Summary:")
    tail = stderr[summary_idx:] if summary_idx != -1 else stderr

    def _find(pattern: str) -> float:
        m = re.search(pattern, tail)
        return float(m.group(1)) if m else float("nan")

    return {
        "integratedLufs": _find(r"I:\s*(-?[0-9.]+)\s*LUFS"),
        "lraLu": _find(r"LRA:\s*(-?[0-9.]+)\s*LU"),
        "truePeakDbfs": _find(r"Peak:\s*(-?[0-9.]+)\s*dBFS"),
    }


def master_broadcast(
    in_wav: Path,
    out_mp3: Path,
    out_wav: Optional[Path] = None,
    target_lufs: float = -14.0,
    target_tp: float = -1.5,
    target_lra: float = 7.0,
    sample_rate: int = 48000,
) -> Dict[str, Any]:
    """
    Clean broadcast mastering:
      - Gentle 80Hz high-pass filter (removes sub-rumble, zero aggressive denoising)
      - Two-pass linear EBU R128 loudnorm (-14.0 LUFS, TP <= -1.5 dBFS)
      - 48kHz stereo 256kbps MP3 (+ optional 48kHz 16-bit WAV)
    """
    pass1 = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-i",
            str(in_wav),
            "-af",
            f"aformat=channel_layouts=stereo,highpass=f=80,loudnorm=I={target_lufs}:TP={target_tp}:LRA={target_lra}:print_format=json",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    m = re.search(r'\{[^{}]*"input_i"[^{}]*\}', pass1.stderr, re.DOTALL)
    if not m:
        raise RuntimeError(f"Failed to parse loudnorm pass1 JSON: {pass1.stderr[-500:]}")
    stats = json.loads(m.group(0))

    ln_filter = (
        f"aformat=channel_layouts=stereo,highpass=f=80,"
        f"loudnorm=I={target_lufs}:TP={target_tp}:LRA={target_lra}:"
        f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
        f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
        f"offset={stats['target_offset']}:linear=true:print_format=summary"
    )

    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    if out_wav is not None:
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        run_ffmpeg(
            [
                "-i",
                str(in_wav),
                "-af",
                ln_filter,
                "-ar",
                str(sample_rate),
                "-ac",
                "2",
                "-c:a",
                "pcm_s16le",
                str(out_wav),
            ]
        )
        run_ffmpeg(
            [
                "-i",
                str(out_wav),
                "-ar",
                str(sample_rate),
                "-ac",
                "2",
                "-c:a",
                "libmp3lame",
                "-b:a",
                "256k",
                str(out_mp3),
            ]
        )
    else:
        run_ffmpeg(
            [
                "-i",
                str(in_wav),
                "-af",
                ln_filter,
                "-ar",
                str(sample_rate),
                "-ac",
                "2",
                "-c:a",
                "libmp3lame",
                "-b:a",
                "256k",
                str(out_mp3),
            ]
        )

    duration_s = get_duration_s(out_mp3)
    loudness = measure_loudness(out_mp3)
    return {
        "mp3Path": str(out_mp3),
        "wavPath": str(out_wav) if out_wav else None,
        "bytes": out_mp3.stat().st_size,
        "durationS": round(duration_s, 3),
        **loudness,
    }


def assemble_manifest(
    manifest_path: Path,
    out_mp3: Path,
    out_wav: Optional[Path] = None,
    usage_path: Path = DEFAULT_USAGE_PATH,
) -> Dict[str, Any]:
    with manifest_path.open("r", encoding="utf-8") as f:
        manifest = json.load(f)

    default_speaker = manifest.get("defaultSpeaker", "zh_male_ruyayichen_uranus_bigtts")
    default_tones = manifest.get("pronunciationTones", DEFAULT_PRONUNCIATION_TONES)
    sample_rate = int(manifest.get("sampleRate", 48000))
    lead_silence_s = float(manifest.get("leadSilenceS", 0.25))
    tail_silence_s = float(manifest.get("tailSilenceS", 0.45))
    threshold_db = float(manifest.get("trimThresholdDb", -40.0))

    segments_info: List[Dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="doubao_tts_") as td:
        tmp = Path(td)
        concat_files: List[Path] = []

        def make_silence(dur_s: float, name: str) -> Path:
            p = tmp / name
            run_ffmpeg(
                [
                    "-f",
                    "lavfi",
                    "-i",
                    f"anullsrc=r={sample_rate}:cl=mono",
                    "-t",
                    f"{dur_s:.3f}",
                    "-c:a",
                    "pcm_s16le",
                    str(p),
                ]
            )
            return p

        if lead_silence_s > 0:
            concat_files.append(make_silence(lead_silence_s, "sil_lead.wav"))

        for idx, seg in enumerate(manifest["segments"]):
            seg_id = seg.get("id", f"seg-{idx+1:02d}")
            text = seg["text"]
            speaker = seg.get("speaker", default_speaker)
            speech_rate = int(seg.get("speechRate", 0))
            pitch = int(seg.get("pitch", 0))
            context_texts = seg.get("contextTexts")
            tones = seg.get("pronunciationTones", default_tones)
            pause_after_s = float(seg.get("pauseAfterS", 0.4))

            pcm_bytes, meta = synthesize_line(
                text=text,
                speaker=speaker,
                audio_format="pcm",
                sample_rate=sample_rate,
                speech_rate=speech_rate,
                pitch=pitch,
                context_texts=context_texts,
                pronunciation_tones=tones,
                usage_path=usage_path,
            )

            raw_wav = tmp / f"{idx:02d}_{seg_id}_raw.wav"
            trim_wav = tmp / f"{idx:02d}_{seg_id}_trim.wav"
            write_pcm_to_wav(pcm_bytes, raw_wav, sample_rate=sample_rate)
            dur_s = trim_segment_boundary(
                raw_wav, trim_wav, threshold_db=threshold_db, sample_rate=sample_rate
            )
            concat_files.append(trim_wav)

            if pause_after_s > 0 and idx < len(manifest["segments"]) - 1:
                concat_files.append(make_silence(pause_after_s, f"sil_{idx:02d}.wav"))

            segments_info.append(
                {
                    "id": seg_id,
                    "speaker": speaker,
                    "text": text,
                    "trimmedDurationS": round(dur_s, 3),
                    "pauseAfterS": pause_after_s if idx < len(manifest["segments"]) - 1 else tail_silence_s,
                    "charsBilled": meta["charsBilled"],
                    "logId": meta["logId"],
                }
            )

        if tail_silence_s > 0:
            concat_files.append(make_silence(tail_silence_s, "sil_tail.wav"))

        list_file = tmp / "concat.txt"
        with list_file.open("w", encoding="utf-8") as lf:
            for p in concat_files:
                lf.write(f"file '{p.as_posix()}'\n")

        merged_wav = tmp / "merged.wav"
        run_ffmpeg(
            [
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(list_file),
                "-ar",
                str(sample_rate),
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                str(merged_wav),
            ]
        )

        master_info = master_broadcast(
            in_wav=merged_wav,
            out_mp3=out_mp3,
            out_wav=out_wav,
            sample_rate=sample_rate,
        )

    usage_now = load_usage(usage_path)
    return {
        "title": manifest.get("title", ""),
        "master": master_info,
        "segments": segments_info,
        "usage": {
            "usedChars": usage_now["usedChars"],
            "quotaChars": usage_now["quotaChars"],
            "remainingChars": usage_now["remainingChars"],
            "percentUsed": usage_now["percentUsed"],
            "alertTriggered": usage_now["alertTriggered"],
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Doubao Seed-TTS 2.0 CLI for Poetry Cinema")
    parser.add_argument(
        "--usage-file",
        type=Path,
        default=DEFAULT_USAGE_PATH,
        help="Path to persistent usage JSON",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_synth = sub.add_parser("synth", help="Synthesize a single line")
    p_synth.add_argument("--text", required=True)
    p_synth.add_argument("--speaker", default="zh_male_ruyayichen_uranus_bigtts")
    p_synth.add_argument("--out", type=Path, required=True)
    p_synth.add_argument("--speech-rate", type=int, default=0)
    p_synth.add_argument("--pitch", type=int, default=0)
    p_synth.add_argument("--context", action="append", default=None)
    p_synth.add_argument("--no-default-dict", action="store_true")
    p_synth.add_argument("--subtitle", action="store_true")

    p_asm = sub.add_parser("assemble", help="Assemble a multi-segment living-poem manifest")
    p_asm.add_argument("--manifest", type=Path, required=True)
    p_asm.add_argument("--out-mp3", type=Path, required=True)
    p_asm.add_argument("--out-wav", type=Path, default=None)

    sub.add_parser("usage", help="Show current character quota usage")

    args = parser.parse_args()

    if args.cmd == "usage":
        u = load_usage(args.usage_file)
        print(json.dumps({k: v for k, v in u.items() if k != "calls"}, ensure_ascii=False, indent=2))
        print(f"Total recorded calls: {len(u['calls'])}")
        return

    if args.cmd == "synth":
        tones = None if args.no_default_dict else DEFAULT_PRONUNCIATION_TONES
        pcm_bytes, meta = synthesize_line(
            text=args.text,
            speaker=args.speaker,
            audio_format="pcm",
            sample_rate=48000,
            speech_rate=args.speech_rate,
            pitch=args.pitch,
            context_texts=args.context,
            pronunciation_tones=tones,
            enable_subtitle=args.subtitle,
            usage_path=args.usage_file,
        )
        args.out.parent.mkdir(parents=True, exist_ok=True)
        if args.out.suffix.lower() == ".wav":
            write_pcm_to_wav(pcm_bytes, args.out, sample_rate=48000)
        else:
            with tempfile.TemporaryDirectory(prefix="doubao_single_") as td:
                raw_wav = Path(td) / "raw.wav"
                write_pcm_to_wav(pcm_bytes, raw_wav, sample_rate=48000)
                master_broadcast(raw_wav, args.out, sample_rate=48000)
        meta["outPath"] = str(args.out)
        meta["durationS"] = round(get_duration_s(args.out), 3)
        print(json.dumps(meta, ensure_ascii=False, indent=2))
        return

    if args.cmd == "assemble":
        res = assemble_manifest(
            manifest_path=args.manifest,
            out_mp3=args.out_mp3,
            out_wav=args.out_wav,
            usage_path=args.usage_file,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return


if __name__ == "__main__":
    main()
