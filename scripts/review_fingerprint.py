#!/usr/bin/env python3
"""Upstream dependency SHA-256 fingerprint tool for Poetry Cinema (诗境).

Computes hashes of all upstream files declared in episodes/<ep>/episode.json and
writes/checks episodes/<ep>/qa/review-fingerprint.json.
Reports FRESH (exit 0) when all tracked files match, or STALE (exit 2) with exact
changed/added/removed files so stale approvals are automatically invalidated.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def collect_upstream_files(episode_id: str) -> dict[str, dict[str, Any]]:
    ep_json_path = REPO_ROOT / "episodes" / episode_id / "episode.json"
    ep = json.loads(ep_json_path.read_text(encoding="utf-8"))
    deps = ep.get("dependencies", {})

    rel_paths: list[str] = [str(ep_json_path.relative_to(REPO_ROOT))]
    for _, val in deps.items():
        if isinstance(val, list):
            rel_paths.extend(v for v in val if v)
        elif isinstance(val, str) and val:
            rel_paths.append(val)

    fingerprints: dict[str, dict[str, Any]] = {}
    for rel in sorted(set(rel_paths)):
        p = REPO_ROOT / rel
        if p.exists() and p.is_file():
            stat = p.stat()
            fingerprints[rel] = {
                "exists": True,
                "sizeBytes": stat.st_size,
                "sha256": sha256_file(p),
            }
        else:
            fingerprints[rel] = {
                "exists": False,
                "sizeBytes": 0,
                "sha256": None,
            }
    return fingerprints


def main() -> int:
    parser = argparse.ArgumentParser(description="Write or check upstream SHA-256 fingerprint for an episode.")
    parser.add_argument("--episode", default="wang-wei-lu-zhai", help="Episode folder name under episodes/")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--write", action="store_true", help="Compute and write qa/review-fingerprint.json")
    group.add_argument("--check", action="store_true", help="Compare current files against qa/review-fingerprint.json")
    args = parser.parse_args()

    fp_path = REPO_ROOT / "episodes" / args.episode / "qa" / "review-fingerprint.json"
    current = collect_upstream_files(args.episode)

    if args.write:
        tz_paris = timezone(timedelta(hours=1))
        payload = {
            "schemaVersion": 1,
            "episodeId": args.episode,
            "recordedAt": datetime.now(tz_paris).isoformat(timespec="seconds"),
            "fileCount": len(current),
            "files": current,
        }
        fp_path.parent.mkdir(parents=True, exist_ok=True)
        fp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote fingerprint: {fp_path.relative_to(REPO_ROOT)} ({len(current)} tracked files)")
        return 0

    if not fp_path.exists():
        print(f"STALE: fingerprint file not found at {fp_path.relative_to(REPO_ROOT)}")
        return 2

    saved = json.loads(fp_path.read_text(encoding="utf-8")).get("files", {})
    changed: list[str] = []
    added: list[str] = []
    removed: list[str] = []

    all_keys = sorted(set(saved.keys()) | set(current.keys()))
    for k in all_keys:
        if k not in saved:
            added.append(k)
        elif k not in current:
            removed.append(k)
        elif saved[k].get("sha256") != current[k].get("sha256"):
            changed.append(k)

    if not changed and not added and not removed:
        print(f"FRESH: all {len(current)} upstream files match {fp_path.relative_to(REPO_ROOT)}")
        return 0

    print(f"STALE: upstream changes detected against {fp_path.relative_to(REPO_ROOT)}")
    for c in changed:
        print(f"  [CHANGED] {c}")
    for a in added:
        print(f"  [ADDED  ] {a}")
    for r in removed:
        print(f"  [REMOVED] {r}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
