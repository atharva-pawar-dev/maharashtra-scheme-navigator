"""Fail-closed Legal Notice Publication Gate driven by release/OWNER_INPUTS.yaml (§8.6)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OWNER_INPUTS_PATH = REPO_ROOT / "release" / "OWNER_INPUTS.yaml"
DEFAULT_LEGAL_DIR = REPO_ROOT / "data" / "legal"

UNRESOLVED_PLACEHOLDER_PATTERNS = (
    re.compile(r"<[^>]{1,80}>"),
    re.compile(r"\bTBD\b", re.IGNORECASE),
    re.compile(r"\bTODO\b", re.IGNORECASE),
    re.compile(r"PENDING_OWNER_INPUTS"),
)
GOV_IN_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@maharashtra\.gov\.in", re.IGNORECASE)


class LegalNoticeNotInForceError(RuntimeError):
    """Raised when an active/in-force legal notice is requested before OWNER_INPUTS readiness."""


def _val(owner_inputs: dict[str, Any], section: str, key: str) -> Any:
    sec = owner_inputs.get(section)
    if not isinstance(sec, dict):
        return None
    entry = sec.get(key)
    if isinstance(entry, dict):
        return entry.get("value")
    return entry


def check_owner_legal_readiness(
    owner_inputs_path: Path | None = None,
) -> tuple[bool, list[str], dict[str, Any]]:
    """Return (is_ready, missing_requirements, parsed_owner_inputs)."""
    path = owner_inputs_path or DEFAULT_OWNER_INPUTS_PATH
    if not path.exists():
        return False, ["release/OWNER_INPUTS.yaml is missing"], {}

    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    missing: list[str] = []

    legal_name = _val(data, "operator", "legal_name")
    reg_addr = _val(data, "operator", "registered_address")
    counsel_reviewed = _val(data, "operator", "counsel_reviewed")
    privacy_contact = _val(data, "contacts", "privacy")

    if not legal_name or not str(legal_name).strip():
        missing.append("operator.legal_name.value is null or empty")
    if not reg_addr or not str(reg_addr).strip():
        missing.append("operator.registered_address.value is null or empty")
    if counsel_reviewed is not True:
        missing.append("operator.counsel_reviewed.value is not true")
    if not privacy_contact or not str(privacy_contact).strip():
        missing.append("contacts.privacy.value is null or empty")

    return len(missing) == 0, missing, data


def validate_published_notice_payload(
    payload: dict[str, Any],
    owner_inputs: dict[str, Any],
) -> list[str]:
    """Ensure no active legal notice ships unresolved placeholders or unbacked .gov.in emails."""
    issues: list[str] = []
    serialized = json.dumps(payload, ensure_ascii=False)

    for pat in UNRESOLVED_PLACEHOLDER_PATTERNS:
        if pat.search(serialized):
            issues.append(f"Published notice contains unresolved placeholder matching {pat.pattern}")

    allowed_gov_emails = {
        str(_val(owner_inputs, "contacts", k)).strip().lower()
        for k in ("privacy", "grievance", "dpo_if_applicable", "incident_escalation")
        if _val(owner_inputs, "contacts", k)
    }
    for found_email in GOV_IN_EMAIL_RE.findall(serialized):
        if found_email.lower() not in allowed_gov_emails:
            issues.append(f"Unverified government email address in published notice: {found_email}")

    return issues


def load_privacy_notice(
    language: str = "en",
    *,
    require_in_force: bool = False,
    owner_inputs_path: Path | None = None,
    legal_dir: Path | None = None,
) -> dict[str, Any]:
    """Load privacy notice JSON gated strictly by OWNER_INPUTS.yaml readiness."""
    lang = language if language in {"en", "mr", "hi"} else "en"
    ldir = legal_dir or DEFAULT_LEGAL_DIR
    notice_path = ldir / f"privacy_notice_{lang}.json"
    if not notice_path.exists():
        notice_path = ldir / "privacy_notice_en.json"

    notice: dict[str, Any] = json.loads(notice_path.read_text(encoding="utf-8"))
    is_ready, missing, owner_inputs = check_owner_legal_readiness(owner_inputs_path)

    if not is_ready:
        if require_in_force:
            raise LegalNoticeNotInForceError(
                "Privacy notice is Draft — not in force: " + "; ".join(missing)
            )
        notice["status"] = "DRAFT_NOT_IN_FORCE"
        notice["in_force"] = False
        notice["effective_date"] = None
        notice["counsel_reviewed"] = False
        notice["missing_owner_inputs"] = missing
        if lang == "mr":
            notice["notice_banner"] = "मसुदा — लागू नाही (ऑपरेटर व कायदेशीर पडताळणी प्रलंबित; English authoritative)."
        elif lang == "hi":
            notice["notice_banner"] = "प्रारूप — लागू नहीं (ऑपरेटर व विधिक समीक्षा लंबित; English authoritative)."
        else:
            notice["notice_banner"] = "Draft — not in force (operator identity, privacy contact, and counsel review pending)."
        notice["data_fiduciary"] = {
            "entity_name": None,
            "registered_address": None,
            "portal": None,
            "contact_email": None,
        }
        return notice

    # Operator inputs are complete & counsel_reviewed == True: bind verified operator fields
    notice["status"] = "IN_FORCE"
    notice["in_force"] = True
    notice["counsel_reviewed"] = True
    notice["missing_owner_inputs"] = []
    notice["data_fiduciary"] = {
        "entity_name": str(_val(owner_inputs, "operator", "legal_name")),
        "registered_address": str(_val(owner_inputs, "operator", "registered_address")),
        "portal": _val(owner_inputs, "staging", "url"),
        "contact_email": str(_val(owner_inputs, "contacts", "privacy")),
    }
    notice_issues = validate_published_notice_payload(notice, owner_inputs)
    if notice_issues:
        raise LegalNoticeNotInForceError(
            "Privacy notice failed publication hygiene check: " + "; ".join(notice_issues)
        )
    return notice
