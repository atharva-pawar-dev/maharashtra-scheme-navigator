"""Build release/EVIDENCE_MANIFEST.json using Python stdlib only (§3.10).

Lists command evidence files with path, SHA-256 computed from actual bytes,
byte size, producing command, tested commit SHA, and UTC timestamp.
Excludes itself, GATES.yaml, and generated closure reports to avoid self-reference.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_MANIFEST = REPO_ROOT / "release" / "EVIDENCE_MANIFEST.json"

EXCLUDED_BASENAMES = {
    "EVIDENCE_MANIFEST.json",
    "GATES.yaml",
    "PUBLIC_RELEASE_CLOSURE_REPORT.md",
}


def compute_sha256_bytes(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def build_evidence_manifest(
    repo_root: Path = REPO_ROOT,
    *,
    tested_commit_sha: str | None = None,
    output_path: Path = DEFAULT_MANIFEST,
) -> dict[str, Any]:
    if tested_commit_sha is None:
        tested_commit_sha = subprocess.check_output(
            ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
            text=True,
        ).strip()

    evidence_root = repo_root / "release" / "evidence"
    entries: list[dict[str, Any]] = []

    if evidence_root.exists():
        for fp in sorted(evidence_root.rglob("*")):
            if not fp.is_file():
                continue
            rel = fp.relative_to(repo_root).as_posix()
            if fp.name in EXCLUDED_BASENAMES:
                continue
            # Do not index prior legacy ws*/baseline folders if empty; index all actual files cleanly
            cmd_txt = fp.parent / "cmd.txt"
            meta_json = fp.parent / "meta.json"
            producing_cmd = "recorded_artifact"
            item_commit = tested_commit_sha
            item_utc = datetime.fromtimestamp(fp.stat().st_mtime, tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

            if meta_json.is_file():
                try:
                    m = json.loads(meta_json.read_text(encoding="utf-8"))
                    producing_cmd = str(m.get("command") or producing_cmd)
                    item_commit = str(m.get("tested_commit_sha") or item_commit)
                    item_utc = str(m.get("utc_time") or item_utc)
                except Exception:
                    pass
            elif cmd_txt.is_file():
                producing_cmd = cmd_txt.read_text(encoding="utf-8", errors="replace").strip()

            entries.append(
                {
                    "path": rel,
                    "sha256": compute_sha256_bytes(fp),
                    "size_bytes": fp.stat().st_size,
                    "producing_command": producing_cmd,
                    "tested_commit_sha": item_commit,
                    "utc_time": item_utc,
                }
            )

    manifest = {
        "schema_version": 1,
        "generated_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tested_commit_sha": tested_commit_sha,
        "entry_count": len(entries),
        "entries": entries,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate release/EVIDENCE_MANIFEST.json")
    parser.add_argument("--tested-commit-sha", type=str, default=None)
    parser.add_argument("--output", type=Path, default=DEFAULT_MANIFEST)
    args = parser.parse_args()

    manifest = build_evidence_manifest(tested_commit_sha=args.tested_commit_sha, output_path=args.output)
    print(json.dumps({"entry_count": manifest["entry_count"], "tested_commit_sha": manifest["tested_commit_sha"]}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
