"""Claim linter scanning docs, README, UI, translations, and templates for overclaiming language (§11.3)."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_ALLOWLIST = Path(__file__).resolve().parent / "claim_allowlist.json"


def run_claim_lint(
    repo_root: Path = REPO_ROOT,
    allowlist_path: Path = DEFAULT_ALLOWLIST,
) -> dict[str, Any]:
    cfg = json.loads(allowlist_path.read_text(encoding="utf-8"))
    patterns = [(p["id"], re.compile(p["regex"])) for p in cfg["overclaim_patterns"]]
    exempt_ctxs = [re.compile(r) for r in cfg.get("exempt_context_regexes", [])]
    justified = set(cfg.get("justified_locations", {}).keys())

    tracked = subprocess.check_output(
        ["git", "-C", str(repo_root), "ls-files"],
        text=True,
    ).splitlines()

    findings: list[dict[str, Any]] = []
    scanned = 0
    for rel in tracked:
        norm = rel.replace("\\", "/")
        if not (
            norm.startswith(("docs/", "static/", "data/legal/", "README"))
            or norm == "SECURITY.md"
        ):
            continue
        if norm in justified:
            continue
        if "index.backup" in norm or "index.before-" in norm:
            continue
        fp = repo_root / norm
        if not fp.is_file() or fp.suffix.lower() not in {".md", ".html", ".json", ".txt", ".js"}:
            continue

        scanned += 1
        txt = fp.read_text(encoding="utf-8", errors="replace")
        for line_no, line in enumerate(txt.splitlines(), start=1):
            for cid, pat in patterns:
                if pat.search(line):
                    if any(ex.search(line) for ex in exempt_ctxs):
                        continue
                    findings.append(
                        {
                            "file": norm,
                            "line": line_no,
                            "claim_id": cid,
                            "snippet": line.strip()[:160],
                        }
                    )

    return {
        "scanned_files": scanned,
        "finding_count": len(findings),
        "findings": findings,
        "passed": len(findings) == 0,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Claim Linter over docs/UI/legal surfaces")
    parser.add_argument("--output-json", type=Path, default=None)
    args = parser.parse_args()

    result = run_claim_lint()
    if args.output_json:
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(json.dumps(result, indent=2), encoding="utf-8")

    print(
        json.dumps(
            {
                "scanned_files": result["scanned_files"],
                "finding_count": result["finding_count"],
                "passed": result["passed"],
            },
            indent=2,
        )
    )
    if not result["passed"]:
        for f in result["findings"][:20]:
            print(f"OVERCLAIM [{f['claim_id']}] {f['file']}:{f['line']} -> {f['snippet']}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
