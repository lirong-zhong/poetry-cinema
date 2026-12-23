#!/usr/bin/env python3
"""Control-plane and episode approval-gate validator for Poetry Cinema (诗境).

Validates:
  1. flow/project.json schema, studio registry, and requiredFiles existence
  2. Local relative file paths referenced in AGENTS.md
  3. Each episode's episode.json contract (fps, aspect ratios, safeArea, dependencies, gates)
  4. Gate monotonicity & approval metadata (approved gates must have approvedAt, approvedBy, and existing artifacts)

Exits 0 on PASS, 1 on FAIL.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
VALID_GATE_STATUSES = {"pending", "in-progress", "in-review", "approved", "rejected"}


def load_json(path: Path, errors: list[str]) -> Any:
    if not path.exists():
        errors.append(f"Missing JSON file: {path.relative_to(REPO_ROOT)}")
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        errors.append(f"Invalid JSON in {path.relative_to(REPO_ROOT)}: {exc}")
        return None


def check_markdown_pointers(md_path: Path, errors: list[str], warnings: list[str]) -> int:
    if not md_path.exists():
        errors.append(f"Missing Markdown index: {md_path.relative_to(REPO_ROOT)}")
        return 0
    text = md_path.read_text(encoding="utf-8")
    # Match backtick-wrapped paths like flow/project.json or scripts/check_episode.py
    candidates = set(re.findall(r"\x60([A-Za-z0-9_./\-\u4e00-\u9fff]+)\x60", text))
    checked = 0
    for token in sorted(candidates):
        if "/" not in token and not token.endswith((".md", ".json", ".py", ".html")):
            continue
        if token.startswith(("http://", "https://")) or "*" in token:
            continue
        target = REPO_ROOT / token
        checked += 1
        if not target.exists():
            errors.append(f"Broken path pointer in {md_path.relative_to(REPO_ROOT)}: {token}")
    return checked


def validate_episode(ep_entry: dict[str, Any], errors: list[str], warnings: list[str]) -> dict[str, Any]:
    contract_rel = ep_entry.get("contractPath")
    summary: dict[str, Any] = {"id": ep_entry.get("id", "unknown"), "gates": {}}
    if not contract_rel:
        errors.append(f"Episode entry missing contractPath: {ep_entry}")
        return summary
    ep_data = load_json(REPO_ROOT / contract_rel, errors)
    if not isinstance(ep_data, dict):
        return summary

    for field in ("episodeId", "aspectRatio", "mobileAspectRatio", "fps", "safeArea", "voicePolicy", "dependencies", "gates"):
        if field not in ep_data:
            errors.append(f"{contract_rel}: missing required field '{field}'")

    if ep_data.get("fps") != 24:
        warnings.append(f"{contract_rel}: fps is {ep_data.get('fps')}, expected 24")

    safe_area = ep_data.get("safeArea", {})
    for ratio in ("16:9", "9:16"):
        if ratio not in safe_area:
            errors.append(f"{contract_rel}: safeArea missing '{ratio}'")

    deps = ep_data.get("dependencies", {})
    for key, val in deps.items():
        paths = val if isinstance(val, list) else [val]
        for rel in paths:
            if not rel:
                continue
            p = REPO_ROOT / rel
            if not p.exists():
                if key in ("hotwords",):
                    warnings.append(f"{contract_rel}: optional/pending dependency '{key}' not yet generated: {rel}")
                else:
                    errors.append(f"{contract_rel}: missing dependency '{key}': {rel}")

    gates = ep_data.get("gates", {})
    expected_order = ["G0", "G1", "G2", "G3", "G4", "G5", "G6"]
    seen_unapproved = False
    for gid in expected_order:
        g = gates.get(gid)
        if not isinstance(g, dict):
            errors.append(f"{contract_rel}: missing gate '{gid}'")
            continue
        status = g.get("status")
        summary["gates"][gid] = status
        if status not in VALID_GATE_STATUSES:
            errors.append(f"{contract_rel}: gate {gid} has invalid status '{status}'")
        if status == "approved":
            if seen_unapproved:
                warnings.append(f"{contract_rel}: gate {gid} is approved while an earlier gate is not approved")
            if not g.get("approvedAt") or not g.get("approvedBy"):
                errors.append(f"{contract_rel}: approved gate {gid} must specify approvedAt and approvedBy")
            for art in g.get("artifacts", []):
                if not (REPO_ROOT / art).exists():
                    errors.append(f"{contract_rel}: approved gate {gid} references missing artifact: {art}")
        else:
            seen_unapproved = True

    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Poetry Cinema control plane and episode gates.")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON summary.")
    args = parser.parse_args()

    errors: list[str] = []
    warnings: list[str] = []

    project = load_json(REPO_ROOT / "flow/project.json", errors)
    checked_pointers = check_markdown_pointers(REPO_ROOT / "AGENTS.md", errors, warnings)

    ep_summaries = []
    if isinstance(project, dict):
        for rel in project.get("requiredFiles", []):
            if not (REPO_ROOT / rel).exists():
                errors.append(f"Missing requiredFile from flow/project.json: {rel}")

        studio = project.get("studio", {})
        specialists = studio.get("specialists", [])
        if len(specialists) < 6:
            warnings.append(f"Expected 6 specialists in flow/project.json, found {len(specialists)}")

        for ep in project.get("episodes", []):
            ep_summaries.append(validate_episode(ep, errors, warnings))

    status = "PASS" if not errors else "FAIL"
    report = {
        "status": status,
        "repoRoot": str(REPO_ROOT),
        "agentsPointersChecked": checked_pointers,
        "episodes": ep_summaries,
        "warnings": warnings,
        "errors": errors,
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"=== Poetry Cinema Control-Plane Check: {status} ===")
        print(f"Repo Root        : {REPO_ROOT}")
        print(f"AGENTS.md links  : {checked_pointers} checked")
        for ep in ep_summaries:
            gate_str = ", ".join(f"{k}={v}" for k, v in ep["gates"].items())
            print(f"Episode [{ep['id']}]: {gate_str}")
        if warnings:
            print(f"Warnings ({len(warnings)}):")
            for w in warnings:
                print(f"  [WARN] {w}")
        if errors:
            print(f"Errors ({len(errors)}):")
            for e in errors:
                print(f"  [ERR ] {e}")
        else:
            print("Errors           : 0")

    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
