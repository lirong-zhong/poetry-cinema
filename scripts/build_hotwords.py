#!/usr/bin/env python3
"""Generate phoneticGuard hotwords.json for ASR/TTS alignment from research dossier, archive, and poem metadata.

Reads:
  - episodes/<ep>/research/archive.json
  - episodes/<ep>/research/full-dossier.md
  - episodes/<ep>/poem.json (if present)

Writes:
  - episodes/<ep>/audio/hotwords.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent

CURATED_TERMS: list[dict[str, Any]] = [
    {
        "term": "鹿柴",
        "pinyin": "Lù Zhài",
        "avoidPinyin": ["Lù Chái"],
        "avoidText": [],
        "priority": "P0",
        "note": "“柴”通“寨”，指以木栅栏围成的山间鹿苑，必读 zhài。",
    },
    {
        "term": "返景",
        "pinyin": "fǎn jǐng",
        "avoidPinyin": ["fǎn jǐng"],
        "avoidText": ["返影"],
        "priority": "P0",
        "note": "“景”古同“影”，指夕阳返照之日光；字幕严禁擅改作「返影」，读音锁死 yǐng。",
    },
    {
        "term": "青苔",
        "pinyin": "qīng tái",
        "avoidPinyin": [],
        "avoidText": ["青莓"],
        "priority": "P0",
        "note": "原诗末句核心意象；字幕严禁 OCR/输入错作「青莓」。",
    },
    {
        "term": "辋川",
        "pinyin": "Wǎng Chuān",
        "avoidPinyin": ["Gāng Chuān"],
        "avoidText": ["网川"],
        "priority": "P0",
        "note": "王维蓝田别业所在地，读 wǎng chuān。",
    },
    {
        "term": "麏麚",
        "pinyin": "jūn jiā",
        "avoidPinyin": ["qún jiā", "jūn lù"],
        "avoidText": [],
        "priority": "P0",
        "note": "裴迪同题《鹿柴》“但有麏麚迹”中之獐与牡鹿，读 jūn jiā。",
    },
    {
        "term": "裴迪",
        "pinyin": "Péi Dí",
        "avoidPinyin": [],
        "avoidText": ["培迪"],
        "priority": "P1",
        "note": "王维《辋川集》唱和诗友。",
    },
    {
        "term": "摩诘",
        "pinyin": "Mó Jié",
        "avoidPinyin": ["Mó Jí"],
        "avoidText": [],
        "priority": "P1",
        "note": "王维字摩诘，取自《维摩诘经》，读 jié。",
    },
    {
        "term": "斤竹岭",
        "pinyin": "Jīn Zhú Lǐng",
        "avoidPinyin": [],
        "avoidText": [],
        "priority": "P1",
        "note": "《辋川集》二十景之一。",
    },
    {
        "term": "蓝田",
        "pinyin": "Lán Tián",
        "avoidPinyin": [],
        "avoidText": [],
        "priority": "P2",
        "note": "今陕西西安蓝田县，辋川别业所在。",
    },
    {
        "term": "商山道",
        "pinyin": "Shāng Shān Dào",
        "avoidPinyin": [],
        "avoidText": [],
        "priority": "P2",
        "note": "唐代秦岭交通古道（亦涉武关道），“但闻人语响”之地理背景考据。",
    },
]


def extract_dossier_phonetics(dossier_text: str) -> list[dict[str, str]]:
    """Extract inline phonetic hints such as 鹿柴（Lù Zhài） from full-dossier.md."""
    found: list[dict[str, str]] = []
    pattern = re.compile(
        r"([\u4e00-\u9fff]{2,4})\s*[（(]\s*([A-Za-zāáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜ\s]{2,24})\s*[）)]"
    )
    for term, py in pattern.findall(dossier_text):
        py_clean = " ".join(py.split())
        if len(py_clean.split()) <= 4 and re.search(r"[āáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜ]", py_clean):
            found.append({"term": term, "pinyin": py_clean})
    return found


def build_hotwords(episode_id: str) -> Path:
    ep_dir = REPO_ROOT / "episodes" / episode_id
    archive_path = ep_dir / "research" / "archive.json"
    dossier_path = ep_dir / "research" / "full-dossier.md"
    poem_path = ep_dir / "poem.json"
    out_path = ep_dir / "audio" / "hotwords.json"

    if not archive_path.exists():
        raise FileNotFoundError(f"Missing {archive_path}")
    if not dossier_path.exists():
        raise FileNotFoundError(f"Missing {dossier_path}")

    archive_text = archive_path.read_text(encoding="utf-8")
    dossier_text = dossier_path.read_text(encoding="utf-8")
    combined_corpus = archive_text + "\n" + dossier_text

    merged: dict[str, dict[str, Any]] = {}
    sources = [
        str(archive_path.relative_to(REPO_ROOT)),
        str(dossier_path.relative_to(REPO_ROOT)),
    ]

    if poem_path.exists():
        sources.append(str(poem_path.relative_to(REPO_ROOT)))
        poem = json.loads(poem_path.read_text(encoding="utf-8"))
        for item in poem.get("phoneticGuard", []):
            term = item.get("term")
            if not term:
                continue
            merged[term] = {
                "term": term,
                "pinyin": item.get("correctPinyin", ""),
                "avoidPinyin": [item["commonMistake"]] if item.get("commonMistake") else [],
                "avoidText": [],
                "priority": "P0",
                "note": item.get("explanation", ""),
                "source": "poem.json:phoneticGuard",
            }

    for item in CURATED_TERMS:
        term = item["term"]
        if term in combined_corpus or term in merged:
            if term not in merged:
                merged[term] = {**item, "source": "research/archive+dossier"}
            else:
                merged[term]["avoidPinyin"] = sorted(
                    set(merged[term].get("avoidPinyin", [])) | set(item.get("avoidPinyin", []))
                )
                merged[term]["avoidText"] = sorted(
                    set(merged[term].get("avoidText", [])) | set(item.get("avoidText", []))
                )
                if not merged[term].get("note"):
                    merged[term]["note"] = item["note"]
                merged[term]["source"] = "poem.json+research"

    for hit in extract_dossier_phonetics(dossier_text):
        term = hit["term"]
        if term not in merged:
            merged[term] = {
                "term": term,
                "pinyin": hit["pinyin"],
                "avoidPinyin": [],
                "avoidText": [],
                "priority": "P2",
                "note": "Auto-extracted from full-dossier.md phonetic annotation.",
                "source": "full-dossier.md",
            }

    priority_rank = {"P0": 0, "P1": 1, "P2": 2}
    entries = sorted(merged.values(), key=lambda x: (priority_rank.get(x["priority"], 9), x["term"]))

    tz_paris = timezone(timedelta(hours=1))
    payload = {
        "schemaVersion": 1,
        "episodeId": episode_id,
        "generatedAt": datetime.now(tz_paris).isoformat(timespec="seconds"),
        "sources": sources,
        "hotwordList": [e["term"] for e in entries],
        "phoneticGuard": entries,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Build phoneticGuard hotwords.json from research files.")
    parser.add_argument("--episode", default="wang-wei-lu-zhai", help="Episode folder name under episodes/")
    args = parser.parse_args()

    out_path = build_hotwords(args.episode)
    data = json.loads(out_path.read_text(encoding="utf-8"))
    print(f"Generated: {out_path.relative_to(REPO_ROOT)}")
    print(f"Hotwords ({len(data['hotwordList'])}): {', '.join(data['hotwordList'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
