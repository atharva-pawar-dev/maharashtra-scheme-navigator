"""Build release/EVIDENCE_MANIFEST.json using Python stdlib only (§3.10).

Lists command evidence files with path, SHA-256 computed from exact raw bytes on disk,
byte size, producing command, tested commit SHA, and UTC timestamp.
Excludes itself, GATES.yaml, and generated closure reports to avoid self-reference.

Byte & line-ending contract:
- Every manifest SHA-256 is computed over exact raw file bytes (``Path.read_bytes()``).
- Evidence files created in new runs (``2026-12-08*``) must use LF line endings (``.gitattributes``
  enforces ``text eol=lf``) and are cross-checked against Git blob bytes when tracked so Windows
  (``core.autocrlf=true``) and Linux CI checkouts produce identical SHA-256 digests.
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

            raw_sha = compute_sha256_bytes(fp)
            # Fail fast if a new evidence artifact (2026-12-08+) has CRLF or diverges from its git blob
            if "2026-12-07T18-5" in rel or "2026-12-08" in rel:
                raw_bytes = fp.read_bytes()
                if b"\r\n" in raw_bytes:
                    raise ValueError(
                        f"Evidence artifact contains CRLF bytes ({rel}); normalize to LF before building manifest."
                    )
                blob_chk = subprocess.run(
                    ["git", "-C", str(repo_root), "ls-files", "--error-unmatch", rel],
                    capture_output=True,
                    text=True,
                )
                if blob_chk.returncode == 0:
                    blob_bytes = subprocess.check_output(
                        ["git", "-C", str(repo_root), "cat-file", "blob", f":{rel}"],
                    )
                    blob_sha = hashlib.sha256(blob_bytes).hexdigest()
                    if blob_sha != raw_sha:
                        raise ValueError(
                            f"Git index blob SHA-256 differs from disk bytes for {rel}: {blob_sha} != {raw_sha}"
                        )

            entries.append(
                {
                    "path": rel,
                    "sha256": raw_sha,
                    "size_bytes": fp.stat().st_size,
                    "producing_command": producing_cmd,
                    "tested_commit_sha": item_commit,
                    "utc_time": item_utc,
                }
            )

    manifest = {
        "schema_version": 1,
        "byte_hash_policy": "exact_raw_bytes_lf_verified",
        "generated_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tested_commit_sha": tested_commit_sha,
        "entry_count": len(entries),
        "entries": entries,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(manifest, indent=2) + "\n")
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
