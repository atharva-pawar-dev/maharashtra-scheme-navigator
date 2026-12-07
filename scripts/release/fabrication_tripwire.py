"""Mechanical fabrication tripwire scanning all tracked repository surfaces (Invariant I2 / S11.1)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_POLICY = Path(__file__).resolve().parent / "tripwire_policy.json"


def _classify_surface(rel_path: str) -> str:
    norm = rel_path.replace("\\", "/")
    if norm.startswith("src/"):
        return "source"
    if norm.startswith("tests/"):
        return "tests_fixtures"
    if norm.startswith("data/"):
        return "data_json_csv"
    if norm.startswith("static/"):
        return "static_frontend"
    if norm.startswith("docs/"):
        return "docs"
    if norm.startswith("release/"):
        return "release_artifacts"
    if norm.startswith("reports/"):
        return "reports"
    if norm.startswith("scripts/"):
        return "scripts"
    if norm.startswith(".github/") or norm in {"Dockerfile", "docker-compose.yml", ".env.example", "pyproject.toml"}:
        return "config_ci_container"
    return "other"


def run_tripwire_scan(
    repo_root: Path = REPO_ROOT,
    policy_path: Path = DEFAULT_POLICY,
) -> dict[str, Any]:
    """Scan every tracked text surface for Appendix B HARD-FAIL and REVIEW patterns."""
    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    binary_exts = {ext.lower() for ext in policy.get("binary_extensions", [])}
    exclusions = dict(policy.get("pinned_exclusions", {}))
    # Never allow broad directory/glob exclusions
    for excluded_path in exclusions:
        if "*" in excluded_path or excluded_path.endswith("/"):
            raise ValueError(f"Forbidden broad exclusion in tripwire policy: {excluded_path}")

    directive_pin = policy.get("directive_sha256_pin")
    hard_rules = [(r["id"], re.compile(r["regex"]), r["description"]) for r in policy["hard_fail_patterns"]]
    review_rules = [(r["id"], re.compile(r["regex"])) for r in policy["review_patterns"]]

    tracked_files = subprocess.check_output(
        ["git", "-C", str(repo_root), "ls-files"],
        text=True,
    ).splitlines()

    hard_hits: list[dict[str, Any]] = []
    hard_by_surface: dict[str, int] = {}
    review_by_surface: dict[str, dict[str, int]] = {}
    scanned_count = 0

    for rel in tracked_files:
        norm = rel.replace("\\", "/")
        if norm in exclusions:
            continue
        fp = repo_root / norm
        if not fp.is_file() or fp.suffix.lower() in binary_exts:
            continue
        raw_bytes = fp.read_bytes()
        if directive_pin and norm == directive_pin.get("path"):
            actual_sha = hashlib.sha256(raw_bytes.replace(b"\r\n", b"\n")).hexdigest()
            if actual_sha == directive_pin.get("lf_sha256"):
                continue

        txt = raw_bytes.decode("utf-8", errors="replace")
        surface = _classify_surface(norm)
        scanned_count += 1

        for line_no, line in enumerate(txt.splitlines(), start=1):
            for rule_id, pat, desc in hard_rules:
                if pat.search(line):
                    hard_hits.append(
                        {
                            "file": norm,
                            "line": line_no,
                            "surface": surface,
                            "token": rule_id,
                            "description": desc,
                            "snippet": line.strip()[:160],
                        }
                    )
                    hard_by_surface[surface] = hard_by_surface.get(surface, 0) + 1
            for rule_id, pat in review_rules:
                if pat.search(line):
                    surf_map = review_by_surface.setdefault(surface, {})
                    surf_map[rule_id] = surf_map.get(rule_id, 0) + 1

    return {
        "scanned_files": scanned_count,
        "hard_fail_total": len(hard_hits),
        "hard_fail_by_surface": hard_by_surface,
        "hard_fail_hits": hard_hits,
        "review_counts_by_surface": review_by_surface,
        "passed": len(hard_hits) == 0,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Appendix B Fabrication Tripwire Scan")
    parser.add_argument("--output-json", type=Path, default=None, help="Optional path to write JSON report")
    args = parser.parse_args()

    result = run_tripwire_scan()
    if args.output_json:
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(json.dumps(result, indent=2), encoding="utf-8")

    print(
        json.dumps(
            {
                "scanned_files": result["scanned_files"],
                "hard_fail_total": result["hard_fail_total"],
                "hard_fail_by_surface": result["hard_fail_by_surface"],
                "passed": result["passed"],
            },
            indent=2,
        )
    )
    if not result["passed"]:
        for hit in result["hard_fail_hits"][:25]:
            print(f"HARD-FAIL [{hit['token']}] {hit['file']}:{hit['line']} -> {hit['snippet']}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
