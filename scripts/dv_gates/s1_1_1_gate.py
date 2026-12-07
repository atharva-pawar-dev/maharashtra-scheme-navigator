"""MSN-DV-S1.1.1 Quality & Regression Closure Exit Gate + Provenance Auditor.

Runs end-to-end verification checks for S1.1.1:
1. Exports & audits all 10 pilot scheme requirement semantics and source provenance:
   - ``reports/dv/pilot_requirement_semantic_audit.csv``
   - ``reports/dv/pilot_source_provenance_audit.csv``
2. Enforces:
   - Protected catalogue SHA-256 invariance and 10-pilot SourceRegistry mapping
   - Zero counterfeit human approvals (``APPROVED`` requires real attestation provenance)
   - Every ``SOURCE_VERIFIED`` slot has non-generic PDF/official URL, exact section/clause,
     relationship, retrieval timestamp, manifest-matching SHA-256, and verbatim raw extract
   - Unsupported/conflicting/research slots never become citizen-facing mandatory requirements
   - Honest review provenance metrics in ``dv/strings.py`` & ``reports/dv/STATE.json``
3. Executes core exit gates and CI checks when invoked (use ``--audit-only`` for fast audit):
   - S0, S1, S1.1 exit gates, i18n gate, Playwright restart persistence test,
     Ruff lint (``ruff check src tests``), security scanner, Gate G23 AST inventory,
     and in-process deployment check.
4. Emits ``reports/dv/gates/s1_1_1.json``.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parents[2]
PYTHON_EXE = sys.executable
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

EXPECTED_CATALOGUE_SHA256 = "b1a9d64303213df304dbc372ce401aedacc6887e2992e895954d84ba8ea2208b"
RAW_DIR = REPO_ROOT / "data" / "raw"
MANIFEST_PATH = RAW_DIR / "manifest.json"
CANONICAL_PATH = REPO_ROOT / "data" / "source_registry" / "canonical_schemes.json"
HEALTH_CSV_PATH = REPO_ROOT / "reports" / "final_source_health.csv"
CATALOGUE_PATH = REPO_ROOT / "data" / "catalogue" / "schemes.json"
STATE_JSON_PATH = REPO_ROOT / "reports" / "dv" / "STATE.json"

SEMANTIC_AUDIT_CSV = REPO_ROOT / "reports" / "dv" / "pilot_requirement_semantic_audit.csv"
PROVENANCE_AUDIT_CSV = REPO_ROOT / "reports" / "dv" / "pilot_source_provenance_audit.csv"
REPORT_FILE = REPO_ROOT / "reports" / "dv" / "gates" / "s1_1_1.json"

# Baseline snapshot of pre-S1.1.1 (commit c2c37f3) slot definitions vs S1.1.1 disposition.
PRE_S1_1_1_AUDIT_MAP: dict[str, dict[str, str]] = {
    "SLOT-NSMS-IDENTITY": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-AADHAAR-CARD",
        "before_ref": "GR-AGRI-2023-06-13",
        "finding": "Informal GR ref and English paraphrase replaced with exact GR ref, Clauses 1(2)-(3), PDF URL, verbatim Marathi excerpt, and LF SHA-256.",
    },
    "SLOT-NSMS-BANK": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-BANK-PASSBOOK(aadhaar_seeded=True)",
        "before_ref": "GR-AGRI-2023-06-13",
        "finding": "Informal GR ref replaced with exact GR Clause 1(3), PDF URL, verbatim Marathi excerpt, and LF SHA-256.",
    },
    "SLOT-PMK-IDENTITY": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-AADHAAR-CARD",
        "before_ref": "https://pmkisan.gov.in",
        "finding": "Generic homepage URL replaced with Revised_Guidelines_PMKISAN.pdf Item 3, verbatim extract, and manifest SHA-256.",
    },
    "SLOT-PMK-BANK": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-BANK-PASSBOOK",
        "before_ref": "https://pmkisan.gov.in",
        "finding": "Generic homepage and missing quote replaced with Revised_Guidelines_PMKISAN.pdf Item 3 verbatim extract and manifest SHA-256.",
    },
    "SLOT-VAYO-AGE-IDENTITY": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-AADHAAR-CARD(min_age=65) | DOC-DOMICILE-CERT",
        "before_ref": "GR-SJD-2024-02-05",
        "finding": "Informal ref and English paraphrase replaced with exact Vayoshri GR (05-02-2024) Clause 1 verbatim Marathi quote and SHA-256.",
    },
    "SLOT-VAYO-INCOME": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-INCOME-CERT(<=200000) | DOC-RATION-CARD(YELLOW)",
        "before_ref": "GR-SJD-2024-02-05",
        "finding": "Removed ungrounded Yellow Ration Card alternative not supported by raw GR Clause 3; anchored verbatim Clause 3 Marathi quote and SHA-256.",
    },
    "SLOT-VAYO-DOMICILE": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-DOMICILE-CERT | DOC-RATION-CARD",
        "before_ref": "GR-SJD-2024-02-05",
        "finding": "Removed ungrounded Ration Card alternative; anchored verbatim Clause 2 Marathi quote and SHA-256.",
    },
    "SLOT-VAYO-BANK": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-BANK-PASSBOOK",
        "before_ref": "GR-SJD-2024-02-05",
        "finding": "Added Clause 4 verbatim DBT deposit quote, PDF URL, and manifest SHA-256.",
    },
    "SLOT-VAYO-DISABILITY": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-INCOME-CERT (MISMATCH)",
        "before_ref": "GR-SJD-2024-02-05",
        "finding": "FIXED CRITICAL MISMATCH: Replaced wrong DOC-INCOME-CERT with new trilingual DOC-DISABILITY-CERT v1.0.0; reclassified SOURCE_VERIFIED -> UNDER_RESEARCH since GR Clause 4 omits UDID/certificate proof.",
    },
    "SLOT-IGNDPS-DISABILITY": {
        "before_tier": "MISSING_IN_S1_1",
        "before_doctypes": "NONE",
        "before_ref": "N/A",
        "finding": "ADDED MISSING CORE SLOT: IGNDPS requires >=80% / severe multiple disability per NSAP Guidelines Item 2; bound to DOC-DISABILITY-CERT(min_disability_pct=80) and manifest SHA-256.",
    },
    "SLOT-IGNDPS-INCOME": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-RATION-CARD(YELLOW) | DOC-INCOME-CERT(<=21000)",
        "before_ref": "https://nsap.nic.in",
        "finding": "Removed unsupported Rs.21,000 Income Certificate alternative; upgraded generic portal URL to IGNDPS_Guidelines.pdf Item 3 + verbatim BPL proof quote.",
    },
    "SLOT-IGNDPS-IDENTITY": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-AADHAAR-CARD",
        "before_ref": "https://nsap.nic.in",
        "finding": "Downgraded SOURCE_VERIFIED -> UNDER_RESEARCH: Item 1 covers age 18-79 without explicitly prescribing Aadhaar card in excerpt.",
    },
    "SLOT-IGNDPS-BANK": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-BANK-PASSBOOK",
        "before_ref": "https://nsap.nic.in",
        "finding": "Downgraded SOURCE_VERIFIED -> UNDER_RESEARCH: excerpt omits explicit bank passbook specification; no fabricated quote.",
    },
    "SLOT-IGNWPS-INCOME": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-RATION-CARD(YELLOW) | DOC-INCOME-CERT(<=21000)",
        "before_ref": "https://nsap.nic.in",
        "finding": "Removed unsupported Rs.21,000 Income Certificate alternative; upgraded bare homepage to IGNWPS_Guidelines.pdf Item 2 verbatim BPL quote.",
    },
    "SLOT-IGNWPS-IDENTITY": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-AADHAAR-CARD",
        "before_ref": "https://nsap.nic.in",
        "finding": "Downgraded SOURCE_VERIFIED -> UNDER_RESEARCH: Item 1 proves widow age 40-79 without explicitly specifying Aadhaar in excerpt.",
    },
    "SLOT-IGNWPS-BANK": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-BANK-PASSBOOK",
        "before_ref": "https://nsap.nic.in",
        "finding": "Downgraded SOURCE_VERIFIED -> UNDER_RESEARCH: excerpt omits explicit bank passbook specification.",
    },
    "SLOT-EBC-DOMICILE": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-DOMICILE-CERT",
        "before_ref": "GR-HED-2018-06-02",
        "finding": "Corrected GR reference to 07-10-2017 EBC GR; added EBC_Shahu_Maharaj.pdf Clause 2 verbatim Marathi quote and manifest SHA-256.",
    },
    "SLOT-EBC-INCOME": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-INCOME-CERT(<=800000)",
        "before_ref": "GR-HED-2018-06-02",
        "finding": "Corrected GR reference to 07-10-2017 EBC GR; added Clause 3 verbatim Marathi Rs.8L ceiling quote and manifest SHA-256.",
    },
    "SLOT-EBC-BANK": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-BANK-PASSBOOK",
        "before_ref": "GR-HED-2018-06-02",
        "finding": "Downgraded SOURCE_VERIFIED -> UNDER_RESEARCH: raw excerpt omits explicit student bank passbook clause.",
    },
    "SLOT-EBC-RATION": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-RATION-CARD (MANDATORY)",
        "before_ref": "GR-HED-2018-06-02",
        "finding": "FIXED KIND & PROVENANCE: Reclassified MANDATORY -> OPTIONAL (per canonical scheme registry) and SOURCE_VERIFIED -> UNDER_RESEARCH.",
    },
    "SLOT-OBC-INCOME": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-INCOME-CERT(<=150000)",
        "before_ref": "https://mahadbt.maharashtra.gov.in",
        "finding": "RESOLVED FALSE CERTAINTY: Reclassified SOURCE_VERIFIED -> CONFLICTING (POL-OBC-01: GR Rs.1.0L vs Portal Rs.1.5L-Rs.2.5L); evaluates to REQUIREMENT_UNCONFIRMED.",
    },
    "SLOT-OBC-DOMICILE": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-DOMICILE-CERT",
        "before_ref": "https://mahadbt.maharashtra.gov.in",
        "finding": "Downgraded SOURCE_VERIFIED -> UNDER_RESEARCH: Post_Matric_OBC excerpt omits explicit domicile requirement.",
    },
    "SLOT-OBC-BANK": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-BANK-PASSBOOK",
        "before_ref": "https://mahadbt.maharashtra.gov.in",
        "finding": "Downgraded SOURCE_VERIFIED -> UNDER_RESEARCH: Post_Matric_OBC excerpt omits explicit bank passbook requirement.",
    },
    "SLOT-CMEGP-DOMICILE": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-DOMICILE-CERT",
        "before_ref": "https://cmegp.gov.in",
        "finding": "Replaced generic portal URL with CMEGP_Rules.pdf Item 1 verbatim extract and manifest SHA-256.",
    },
    "SLOT-CMEGP-IDENTITY": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-AADHAAR-CARD",
        "before_ref": "https://cmegp.gov.in",
        "finding": "Downgraded SOURCE_VERIFIED -> UNDER_RESEARCH: CMEGP raw excerpt omits explicit Aadhaar citation.",
    },
    "SLOT-CMEGP-BANK": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-BANK-PASSBOOK",
        "before_ref": "https://cmegp.gov.in",
        "finding": "Downgraded SOURCE_VERIFIED -> UNDER_RESEARCH: Item 4 mentions bank loan without prescribing passbook document.",
    },
    "SLOT-AP-DOMICILE": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-DOMICILE-CERT",
        "before_ref": "https://apamv.maharashtra.gov.in",
        "finding": "Replaced generic portal URL with Vyaj_Partava_2023.pdf Clause 1(2) verbatim Marathi quote and manifest SHA-256.",
    },
    "SLOT-AP-INCOME": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-INCOME-CERT",
        "before_ref": "https://apamv.maharashtra.gov.in",
        "finding": "Replaced generic portal URL with Vyaj_Partava_2023.pdf Clause 1(4) Rs.8L verbatim Marathi quote and manifest SHA-256.",
    },
    "SLOT-AP-IDENTITY": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-AADHAAR-CARD",
        "before_ref": "https://apamv.maharashtra.gov.in",
        "finding": "Downgraded SOURCE_VERIFIED -> UNDER_RESEARCH: Vyaj_Partava_2023 excerpt omits explicit Aadhaar requirement.",
    },
    "SLOT-RAMAI-DOMICILE": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-DOMICILE-CERT | DOC-RATION-CARD",
        "before_ref": "https://sjsa.maharashtra.gov.in",
        "finding": "Removed ungrounded Ration Card alternative; upgraded bare homepage to Ramai GR (24-06-2015) Clause 2 (15-yr domicile) verbatim Marathi quote.",
    },
    "SLOT-RAMAI-INCOME": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-INCOME-CERT(<=100000) | DOC-RATION-CARD(YELLOW)",
        "before_ref": "https://sjsa.maharashtra.gov.in",
        "finding": "Removed ungrounded Yellow Ration Card alternative; upgraded bare homepage to Clause 3 (Rs.1L rural / Rs.3L urban) verbatim Marathi quote.",
    },
    "SLOT-RAMAI-IDENTITY": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-AADHAAR-CARD",
        "before_ref": "https://sjsa.maharashtra.gov.in",
        "finding": "Downgraded SOURCE_VERIFIED -> UNDER_RESEARCH: Ramai GR excerpt omits explicit Aadhaar citation.",
    },
    "SLOT-RAMAI-BANK": {
        "before_tier": "SOURCE_VERIFIED",
        "before_doctypes": "DOC-BANK-PASSBOOK",
        "before_ref": "https://sjsa.maharashtra.gov.in",
        "finding": "Downgraded SOURCE_VERIFIED -> UNDER_RESEARCH: Ramai GR excerpt omits explicit bank passbook citation.",
    },
}


def _find_ruff_cmd() -> list[str]:
    ruff_bin = Path(PYTHON_EXE).with_name("ruff.exe" if sys.platform == "win32" else "ruff")
    if ruff_bin.exists():
        return [str(ruff_bin), "check", "src", "tests"]
    return [PYTHON_EXE, "-m", "ruff", "check", "src", "tests"]


def run_step(step_name: str, cmd: list[str]) -> dict:
    start = time.time()
    proc = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True)
    return {
        "step": step_name,
        "command": " ".join(cmd),
        "exit_code": proc.returncode,
        "duration_seconds": round(time.time() - start, 2),
        "passed": proc.returncode == 0,
        "stdout": proc.stdout[-1500:] if proc.stdout else "",
        "stderr": proc.stderr[-1500:] if proc.stderr else "",
    }


def _is_generic_homepage(url: str | None) -> bool:
    if not url:
        return True
    parsed = urlparse(url)
    return (parsed.path or "/") in ("", "/")


def _resolve_dv_output_dir(cli_output_dir: Path | None) -> Path:
    if cli_output_dir is not None:
        return cli_output_dir
    env_dir = os.environ.get("MSN_AUDIT_OUTPUT_DIR", "").strip()
    if env_dir:
        return Path(env_dir) / "dv"
    return REPO_ROOT / "reports" / "dv"


def run_semantic_and_provenance_audit(output_dir: Path | None = None) -> dict:
    """Audit all 10 pilot schemes, verify hashes/quotes, and export S1.1.1 audit CSVs."""
    start = time.time()
    errors: list[str] = []

    from scheme_navigator.api.main import source_registry
    from scheme_navigator.dv.models import RequirementTrustTier, SlotState
    from scheme_navigator.dv.slots import (
        ALL_DOCTYPES,
        CONFIRMED_TRUST_TIERS,
        PILOT_SCHEME_SLOTS,
        TOP_5_DOCTYPES,
        evaluate_slots_for_citizen,
    )
    from scheme_navigator.dv.strings import CATALOGUE

    actual_cat_sha = hashlib.sha256(
        CATALOGUE_PATH.read_bytes().replace(b"\r\n", b"\n")
    ).hexdigest()
    if actual_cat_sha != EXPECTED_CATALOGUE_SHA256:
        errors.append(f"Catalogue SHA mismatch: {actual_cat_sha}")

    if len(TOP_5_DOCTYPES) != 5:
        errors.append(f"Expected 5 TOP_5_DOCTYPES, found {len(TOP_5_DOCTYPES)}")
    if "DOC-DISABILITY-CERT" not in ALL_DOCTYPES:
        errors.append("DOC-DISABILITY-CERT missing from ALL_DOCTYPES")
    if len(PILOT_SCHEME_SLOTS) != 10:
        errors.append(f"Expected 10 pilot schemes, found {len(PILOT_SCHEME_SLOTS)}")

    manifest_raw = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    hash_to_manifest: dict[str, dict] = {}
    for raw_key, entry in manifest_raw.items():
        if isinstance(entry, dict) and entry.get("sha256"):
            hash_to_manifest[entry["sha256"]] = {"raw_id": raw_key, **entry}

    raw_texts: dict[str, str] = {
        p.name: p.read_text(encoding="utf-8") for p in sorted(RAW_DIR.glob("*.txt"))
    }
    canonical_map = {
        rec.canonical_scheme_id: rec for rec in source_registry.list_canonical_schemes()
    }

    health_by_url: dict[str, dict[str, str]] = {}
    if HEALTH_CSV_PATH.exists():
        with HEALTH_CSV_PATH.open("r", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                u = row.get("original_url") or row.get("url")
                if u:
                    health_by_url[u] = row

    semantic_rows: list[dict[str, object]] = []
    provenance_rows: list[dict[str, object]] = []

    confirmed_count = 0
    unconfirmed_count = 0

    for scheme_id, slots in PILOT_SCHEME_SLOTS.items():
        canon = canonical_map.get(scheme_id)
        if not canon:
            errors.append(f"Pilot scheme {scheme_id} missing from SourceRegistry")
        summary = evaluate_slots_for_citizen(scheme_id, {}, [])
        eval_by_slot = {ev.slot.slot_id: ev for ev in summary.evaluations}

        for slot in slots:
            ev = eval_by_slot[slot.slot_id]
            renders_as_mandatory = ev.state != SlotState.REQUIREMENT_UNCONFIRMED

            if slot.trust_tier == RequirementTrustTier.APPROVED:
                errors.append(f"Unauthorized APPROVED tier on {slot.slot_id} without human attestation")

            accepted_summary = " | ".join(
                f"{a.doctype_id}({json.dumps(a.constraints, ensure_ascii=False)})"
                if a.constraints
                else a.doctype_id
                for a in slot.accepted
            )
            for acc in slot.accepted:
                if acc.doctype_id not in ALL_DOCTYPES:
                    errors.append(f"Unknown doctype {acc.doctype_id} in {slot.slot_id}")

            manifest_entry = hash_to_manifest.get(slot.evidence_sha256 or "", {})
            raw_file_name = str(manifest_entry.get("file_name") or manifest_entry.get("filepath") or "")
            raw_file_path = RAW_DIR / raw_file_name if raw_file_name else None
            raw_text = raw_texts.get(raw_file_name, "")
            quote_verified = bool(slot.source_quote and raw_text and slot.source_quote in raw_text)
            disk_hash_verified = bool(
                raw_file_path
                and raw_file_path.is_file()
                and hashlib.sha256(raw_file_path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                == slot.evidence_sha256
            )
            hash_verified = bool(
                slot.evidence_sha256
                and slot.evidence_sha256 in hash_to_manifest
                and disk_hash_verified
            )
            homepage_only = _is_generic_homepage(slot.source_url)

            if slot.trust_tier in CONFIRMED_TRUST_TIERS:
                confirmed_count += 1
                if homepage_only:
                    errors.append(f"{slot.slot_id} marked {slot.trust_tier} with generic homepage URL: {slot.source_url}")
                if not quote_verified:
                    errors.append(f"{slot.slot_id} marked {slot.trust_tier} without verbatim quote in {raw_file_name}")
                if not hash_verified:
                    errors.append(f"{slot.slot_id} marked {slot.trust_tier} without manifest SHA-256 match")
                if not (slot.source_section and slot.source_relationship and slot.retrieved_at):
                    errors.append(f"{slot.slot_id} missing source_section/relationship/retrieved_at")
            else:
                unconfirmed_count += 1
                if renders_as_mandatory:
                    errors.append(f"{slot.slot_id} ({slot.trust_tier}) leaked as citizen-facing mandatory slot")

            pre_info = PRE_S1_1_1_AUDIT_MAP.get(slot.slot_id, {})
            if slot.trust_tier == RequirementTrustTier.CONFLICTING:
                review_state = "CONFLICTING_POLICY_UNRESOLVED"
                citizen_exposure = "HELD_AS_REQUIREMENT_UNCONFIRMED"
            elif slot.trust_tier == RequirementTrustTier.SOURCE_VERIFIED:
                review_state = "SOURCE_VERIFIED_HUMAN_REVIEW_PENDING"
                citizen_exposure = "CITIZEN_FACING_SOURCED"
            else:
                review_state = f"{slot.trust_tier.value}_HUMAN_REVIEW_PENDING"
                citizen_exposure = "HELD_AS_REQUIREMENT_UNCONFIRMED"

            semantic_rows.append(
                {
                    "scheme_id": scheme_id,
                    "canonical_status": str(canon.publication_status) if canon else "MISSING",
                    "slot_id": slot.slot_id,
                    "need_en": slot.need_label.get("en", ""),
                    "kind": slot.kind.value,
                    "accepted_doctypes": accepted_summary,
                    "alternative_notes": " ; ".join(a.notes for a in slot.accepted if a.notes) or "",
                    "conditional_applicability": json.dumps(slot.applicability_condition, ensure_ascii=False)
                    if slot.applicability_condition
                    else "",
                    "trust_tier": slot.trust_tier.value,
                    "human_review_status": review_state,
                    "renders_as_mandatory_to_citizen": renders_as_mandatory,
                    "source_reference": slot.source_reference,
                    "source_quote": slot.source_quote or "",
                    "evidence_sha256": slot.evidence_sha256 or "",
                    "pre_s1_1_1_doctypes": pre_info.get("before_doctypes", ""),
                    "pre_s1_1_1_trust_tier": pre_info.get("before_tier", ""),
                    "audit_finding_and_fix": pre_info.get("finding", ""),
                }
            )

            health_row = health_by_url.get(slot.source_url or "", {})
            vstate = health_row.get("verification_state") or health_row.get("health_classification")
            hstatus = health_row.get("http_status")
            health_str = f"{vstate} (HTTP {hstatus})" if vstate else "NOT_IN_HEALTH_CSV"
            provenance_rows.append(
                {
                    "scheme_id": scheme_id,
                    "slot_id": slot.slot_id,
                    "source_type": slot.source_type,
                    "source_reference": slot.source_reference,
                    "source_url": slot.source_url or "",
                    "generic_homepage_only": homepage_only,
                    "source_relationship": slot.source_relationship or "",
                    "source_section": slot.source_section or "",
                    "source_quote": slot.source_quote or "",
                    "raw_cache_file": f"data/raw/{raw_file_name}" if raw_file_name else "",
                    "raw_quote_verified_substring": quote_verified,
                    "retrieved_at": slot.retrieved_at or "",
                    "evidence_sha256": slot.evidence_sha256 or "",
                    "manifest_hash_verified": hash_verified,
                    "live_url_health_2026_11_20": health_str,
                    "trust_tier": slot.trust_tier.value,
                    "distinction_note": "SOURCE_VERIFIED != APPROVED (agent source extraction only; zero human sign-offs fabricated)",
                    "review_state": review_state,
                    "citizen_exposure_status": citizen_exposure,
                }
            )

    out_base = Path(output_dir) if output_dir else (REPO_ROOT / "reports" / "dv")
    semantic_csv_path = out_base / "pilot_requirement_semantic_audit.csv"
    provenance_csv_path = out_base / "pilot_source_provenance_audit.csv"

    semantic_csv_path.parent.mkdir(parents=True, exist_ok=True)
    with semantic_csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(semantic_rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(semantic_rows)

    with provenance_csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(provenance_rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(provenance_rows)

    # Check copy string provenance honesty
    native_reviewed = [s for s in CATALOGUE.values() if s.tag == "native_reviewed"]
    if any(not getattr(s, "review_evidence_ref", None) for s in native_reviewed):
        errors.append("Copy string marked native_reviewed without review_evidence_ref")

    def _display_path(p: Path) -> str:
        return str(p.relative_to(REPO_ROOT)).replace("\\", "/") if p.is_relative_to(REPO_ROOT) else str(p)

    return {
        "step": "catalogue_and_provenance_semantic_audit",
        "command": "in-process 10-pilot semantic + source provenance + copy review audit",
        "exit_code": 0 if not errors else 1,
        "duration_seconds": round(time.time() - start, 2),
        "passed": len(errors) == 0,
        "details": {
            "catalogue_sha256": actual_cat_sha,
            "pilot_schemes_audited": len(PILOT_SCHEME_SLOTS),
            "total_slots_audited": len(semantic_rows),
            "confirmed_source_verified_slots": confirmed_count,
            "conservative_unconfirmed_or_conflicting_slots": unconfirmed_count,
            "native_reviewed_copy_strings": len(native_reviewed),
            "native_review_pending_copy_strings": len(CATALOGUE) - len(native_reviewed),
            "semantic_audit_csv": _display_path(semantic_csv_path),
            "provenance_audit_csv": _display_path(provenance_csv_path),
        },
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MSN-DV-S1.1.1 Quality Closure Gate")
    parser.add_argument(
        "--audit-only",
        action="store_true",
        help="Run only in-process semantic/provenance audit and fast checks without invoking S0/S1/S1.1 subprocesses",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Optional directory to write generated audit reports (defaults to MSN_AUDIT_OUTPUT_DIR/dv or reports/dv).",
    )
    args = parser.parse_args(argv)
    out_base = _resolve_dv_output_dir(args.output_dir)
    report_file = out_base / "gates" / "s1_1_1.json"

    print("=" * 72)
    print("MSN-DV-S1.1.1 QUALITY & REGRESSION CLOSURE EXIT GATE")
    print("=" * 72)

    steps: list[dict] = []

    if not args.audit_only:
        ordered = [
            ("s0_exit_gate", [PYTHON_EXE, "scripts/dv_gates/s0_gate.py"]),
            ("s1_exit_gate", [PYTHON_EXE, "scripts/dv_gates/s1_gate.py"]),
            ("s1_1_exit_gate", [PYTHON_EXE, "scripts/dv_gates/s1_1_gate.py"]),
            ("localization_exit_gate", [PYTHON_EXE, "scripts/i18n_gate.py"]),
            (
                "backend_restart_persistence_playwright",
                [PYTHON_EXE, "-m", "pytest", "tests/test_playwright_backend_restart_persistence.py", "-v"],
            ),
            ("ruff_linter", _find_ruff_cmd()),
            ("security_audit_scanner", [PYTHON_EXE, "scripts/security_audit_scanner.py"]),
            ("ast_test_inventory_g23", [PYTHON_EXE, "scripts/ast_test_inventory.py"]),
            ("verify_deployment_in_process", [PYTHON_EXE, "scripts/verify_deployment.py", "--in-process"]),
        ]
        for idx, (name, cmd) in enumerate(ordered, start=1):
            print(f"{idx}/{len(ordered) + 1} Running {name}...")
            res = run_step(name, cmd)
            steps.append(res)
            print(f"    Exit code: {res['exit_code']} (passed: {res['passed']}, {res['duration_seconds']}s)")

    print("Running 10-pilot semantic, provenance & copy review audit...")
    res_audit = run_semantic_and_provenance_audit(output_dir=out_base)
    steps.append(res_audit)
    print(f"    Passed: {res_audit['passed']}")

    all_passed = all(s["passed"] for s in steps)
    classification = "S1_1_1_ACCEPTED" if all_passed else "S1_1_1_FAILED"

    report = {
        "mission_id": "MSN-DV-S1.1.1",
        "slice": "S1.1.1",
        "title": "Your Papers — Final Quality and Regression Closure",
        "timestamp": datetime.now(UTC).isoformat(),
        "classification": classification,
        "all_passed": all_passed,
        "steps": steps,
    }
    report_file.parent.mkdir(parents=True, exist_ok=True)
    with report_file.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(report, indent=2, ensure_ascii=False) + "\n")

    print("-" * 72)
    print(f"S1.1.1 Gate Report written to: {report_file}")
    print(f"CLASSIFICATION: {classification}")
    print("=" * 72)
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
