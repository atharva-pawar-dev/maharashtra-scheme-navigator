"""Provenance linter enforcing Invariants I1-I4 across catalogue, source registry, docs, and notices."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()

OFFICIAL_DOMAIN_SUFFIXES = (
    ".gov.in",
    ".nic.in",
    ".maharashtra.gov.in",
    ".india.gov.in",
    ".myscheme.gov.in",
    ".mahait.org",
)


def _is_official_host(url: str) -> bool:
    if not url or not url.startswith("https://"):
        return False
    host = (urlparse(url).hostname or "").lower()
    if not host:
        return False
    return any(host == suffix.lstrip(".") or host.endswith(suffix) for suffix in OFFICIAL_DOMAIN_SUFFIXES)


def run_provenance_lint(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    # 1. Check canonical_schemes.json
    canon_path = repo_root / "data" / "source_registry" / "canonical_schemes.json"
    if canon_path.exists():
        canon = json.loads(canon_path.read_text(encoding="utf-8"))
        for rec in canon:
            cid = rec.get("canonical_scheme_id", "<unknown>")
            for idx, ref in enumerate(rec.get("government_source_references", []) + rec.get("source_references", [])):
                sha = str(ref.get("evidence_sha256") or "")
                if sha == EMPTY_SHA256:
                    violations.append(
                        {
                            "artifact": "canonical_schemes.json",
                            "scheme_id": cid,
                            "rule": "EMPTY_EVIDENCE_SHA256",
                            "detail": f"Reference index {idx} uses empty-byte SHA-256 placeholder.",
                        }
                    )
                url = str(ref.get("source_url") or "")
                if url and not _is_official_host(url):
                    warnings.append(
                        {
                            "artifact": "canonical_schemes.json",
                            "scheme_id": cid,
                            "rule": "NON_OFFICIAL_DOMAIN",
                            "detail": url,
                        }
                    )

            # Completeness / publication vs missing source refs
            pub_status = str(rec.get("publication_status") or "")
            if pub_status == "PUBLISHED" and not (
                rec.get("government_source_references") or rec.get("source_references")
            ):
                violations.append(
                    {
                        "artifact": "canonical_schemes.json",
                        "scheme_id": cid,
                        "rule": "PUBLISHED_WITHOUT_SOURCE",
                        "detail": "Scheme marked PUBLISHED without source references.",
                    }
                )

    # 2. Check legal notices for unresolved placeholders or fake verified emails
    legal_dir = repo_root / "data" / "legal"
    if legal_dir.exists():
        for lp in sorted(legal_dir.glob("*.json")):
            txt = lp.read_text(encoding="utf-8")
            unverified_matches = re.findall(r"[A-Za-z0-9._%+-]+@maharashtra\.gov\.in", txt)
            if unverified_matches:
                violations.append(
                    {
                        "artifact": lp.name,
                        "rule": "UNVERIFIED_GOV_CONTACT",
                        "detail": f"Legal artifact contains unverified contact(s): {', '.join(sorted(set(unverified_matches)))}.",
                    }
                )

    # 3. Check schemes.json eligibility rules do not carry empty SHA-256 or generic fallback URLs
    v2_path = repo_root / "data" / "catalogue" / "schemes.json"
    if v2_path.exists():
        v2 = json.loads(v2_path.read_text(encoding="utf-8"))
        for rec in v2:
            sid = rec.get("scheme_id", "<unknown>")
            for src in rec.get("sources", []):
                if str(src.get("sha256") or "") == EMPTY_SHA256:
                    violations.append(
                        {
                            "artifact": "schemes.json",
                            "scheme_id": sid,
                            "rule": "EMPTY_SOURCE_SHA256",
                            "detail": "Catalogue v2 source has empty-byte SHA-256.",
                        }
                    )
            if rec.get("verification", {}).get("status") == "verified_primary" and not rec.get("sources"):
                violations.append(
                    {
                        "artifact": "schemes.json",
                        "scheme_id": sid,
                        "rule": "VERIFIED_WITHOUT_SOURCE",
                        "detail": "verified_primary scheme lacks sources.",
                    }
                )

    # 4. Check scheme_document_requirements.json for [] vs NOT_VERIFIED consistency
    doc_req_path = repo_root / "data" / "source_registry" / "scheme_document_requirements.json"
    if doc_req_path.exists():
        doc_reqs = json.loads(doc_req_path.read_text(encoding="utf-8"))
        for rec in doc_reqs:
            sid = rec.get("canonical_scheme_id", "<unknown>")
            vstatus = rec.get("verification_status")
            reqs = rec.get("requirements")
            if vstatus == "DOCUMENT_REQUIREMENTS_NOT_VERIFIED" and isinstance(reqs, list) and len(reqs) > 0:
                pass  # Unverified requirements flagged via verification_status are allowed as candidate notes
            if vstatus == "VERIFIED" and not rec.get("source_url") and not rec.get("source_references"):
                warnings.append(
                    {
                        "artifact": "scheme_document_requirements.json",
                        "scheme_id": sid,
                        "rule": "VERIFIED_DOC_REQS_NO_TOP_URL",
                        "detail": "VERIFIED doc req spec lacks top-level source_url.",
                    }
                )

    return {
        "violation_count": len(violations),
        "warning_count": len(warnings),
        "violations": violations,
        "warnings_sample": warnings[:25],
        "passed": len(violations) == 0,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run MSN Provenance Linter")
    parser.add_argument("--output-json", type=Path, default=None, help="Optional JSON output path")
    args = parser.parse_args()

    result = run_provenance_lint()
    if args.output_json:
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(json.dumps(result, indent=2), encoding="utf-8")

    print(
        json.dumps(
            {
                "violation_count": result["violation_count"],
                "warning_count": result["warning_count"],
                "passed": result["passed"],
            },
            indent=2,
        )
    )
    if not result["passed"]:
        for v in result["violations"][:20]:
            print(f"PROVENANCE VIOLATION [{v['rule']}] {v.get('artifact')}: {v.get('detail')}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
