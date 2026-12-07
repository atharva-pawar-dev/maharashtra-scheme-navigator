"""Comprehensive Unit, API, Restart-Persistence & Security Tests for MSN-DV-IDENTITY-001.

Verifies all 17 mandatory rules for the Applicant Identity Consistency Gate:
1. Same-applicant Caste Validity + Aadhaar -> IDENTITY_MATCHED & satisfied
2. Person A Caste Validity + Person B Aadhaar -> blocking IDENTITY_MISMATCH on BOTH
3. Same name + different DOB -> IDENTITY_MISMATCH
4. Different names + same DOB -> IDENTITY_REVIEW_REQUIRED (conservative)
5. Marathi vs English transliteration -> IDENTITY_REVIEW_REQUIRED (not auto-rejected)
6. Minor spelling variation -> IDENTITY_REVIEW_REQUIRED
7. Missing DOB -> IDENTITY_UNCONFIRMED (name alone never confirms)
8. Missing extracted name -> IDENTITY_UNCONFIRMED (never assumes match)
9. Profile name differs from all docs -> IDENTITY_REVIEW_REQUIRED, profile never auto-mutated
10. Legitimate household/guardian/spouse subject roles -> role rule honored
11. Conflict updates requirement status cleanly
12. Conflict never contributes to mandatory_satisfied / READY
13. Deleting conflicting doc recomputes state cleanly
14. Replacing conflicting doc recomputes state cleanly & preserves lineage
15. Persistence & backend restart preserves identity assessment
16. Upload order does not change final identity decision
17. Zero full 12-digit Aadhaar identifiers appear in logs, reports, storage or API output
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import UTC, date, datetime

import pymupdf as fitz
from fastapi.testclient import TestClient

import scheme_navigator.api.main as api_module
from scheme_navigator.documents.audit import LocalFallbackDocumentExtractor
from scheme_navigator.domain.models import (
    CitizenProfile,
    DocumentIdentityStatus,
    ExtractedDocument,
    Language,
    RuleNode,
    Scheme,
    SourceReference,
    SubjectRole,
)
from scheme_navigator.security.auth import UserRole, session_manager
from scheme_navigator.services.document_prep import (
    DocumentMatchStatus,
    prepare_intelligent_document_audit,
)

FULL_AADHAAR_RE = re.compile(r"(?<![0-9a-fA-F])\d{4}[- ]?\d{4}[- ]?\d{4}(?![0-9a-fA-F])")


def _make_scheme(
    scheme_id: str = "test-identity-scheme",
    req_docs: list[str] | None = None,
) -> Scheme:
    excerpt = "Official synthetic test scheme guidelines."
    return Scheme(
        scheme_id=scheme_id,
        name="Test Scholarship Scheme",
        department="Social Justice Department",
        summary="Test scheme for identity gate validation.",
        required_documents=req_docs or ["Aadhaar Card", "Caste Validity Certificate"],
        eligibility_rule=RuleNode(
            op="all",
            children=[RuleNode(op="gte", field="age", value=18, condition_id="c_age")],
        ),
        sources=[
            SourceReference(
                source_name="Test Official Source",
                source_url="https://mahadbt.maharashtra.gov.in",
                source_kind="official_scheme_page",
                retrieved_at=datetime.now(UTC),
                evidence_excerpt=excerpt,
                evidence_sha256=hashlib.sha256(excerpt.encode("utf-8")).hexdigest(),
            )
        ],
    )


def _doc(
    doc_id: str,
    doc_type: str,
    *,
    name: str | None = "Priya Anand Shinde",
    dob: date | None = date(1998, 4, 10),
    confidence: float = 0.96,
    title: str | None = None,
    cert_masked: str | None = "XXXX-XXXX-4321",
    evidence: dict[str, str] | None = None,
) -> ExtractedDocument:
    fe = dict(evidence or {})
    if title:
        fe["document_title"] = title
    return ExtractedDocument(
        document_id=doc_id,
        document_type=doc_type,
        person_name=name,
        date_of_birth=dob,
        certificate_number_masked=cert_masked,
        confidence=confidence,
        source_file_sha256=hashlib.sha256(f"{doc_id}:{name}:{dob}".encode()).hexdigest(),
        field_evidence=fe,
    )


def _pdf_bytes(lines: list[str]) -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    y = 90
    for line in lines:
        page.insert_text(fitz.Point(50, y), line, fontsize=11, fontname="helv")
        y += 22
    out = doc.tobytes()
    doc.close()
    return out


def test_01_same_applicant_caste_validity_and_aadhaar_consistent():
    scheme = _make_scheme()
    profile = CitizenProfile(name="Priya Anand Shinde", date_of_birth=date(1998, 4, 10), age_years=28)
    caste_doc = _doc("caste_a", "caste_validity_certificate", name="Priya Anand Shinde", dob=date(1998, 4, 10))
    aadhaar_doc = _doc("aadhaar_a", "aadhaar_card", name="Priya Anand Shinde", dob=date(1998, 4, 10))

    rep = prepare_intelligent_document_audit(scheme, [caste_doc, aadhaar_doc], profile=profile, language=Language.EN)

    assert rep.overall_identity_status == DocumentIdentityStatus.IDENTITY_MATCHED
    assert rep.all_mandatory_satisfied is True
    assert rep.mandatory_satisfied == 2
    assert rep.mandatory_total == 2
    assert rep.readiness_percentage == 100
    assert rep.readiness_status == "PRE_AUDIT_COMPLETE"
    assert "validated" not in rep.audit_summary.lower()
    assert "approved" not in rep.audit_summary.lower()
    for r in rep.requirements:
        assert r.document_type_matched is True
        assert r.identity_status == DocumentIdentityStatus.IDENTITY_MATCHED
        assert r.state == DocumentMatchStatus.MATCHED_FOR_PREPARATION


def test_02_person_a_caste_and_person_b_aadhaar_blocking_mismatch():
    scheme = _make_scheme()
    profile = CitizenProfile(name="Priya Anand Shinde", date_of_birth=date(1998, 4, 10))
    caste_a = _doc("caste_a", "caste_validity_certificate", name="Priya Anand Shinde", dob=date(1998, 4, 10))
    aadhaar_b = _doc("aadhaar_b", "aadhaar_card", name="Rajesh Mohan Kulkarni", dob=date(1992, 8, 15))

    rep = prepare_intelligent_document_audit(scheme, [caste_a, aadhaar_b], profile=profile, language=Language.EN)

    assert rep.overall_identity_status == DocumentIdentityStatus.IDENTITY_MISMATCH
    assert rep.readiness_status == "IDENTITY_CONFLICT"
    assert rep.all_mandatory_satisfied is False
    assert rep.mandatory_satisfied == 0
    assert rep.readiness_percentage == 0
    assert len(rep.document_conflicts) >= 1

    # Both requirements individually match document type, yet BOTH are blocked by identity conflict
    for r in rep.requirements:
        assert r.document_type_matched is True
        assert r.identity_status == DocumentIdentityStatus.IDENTITY_MISMATCH
        assert r.state == DocumentMatchStatus.INCONSISTENT_INFORMATION
        assert r.application_readiness_state == "IDENTITY_MISMATCH"
        assert "belong to a different person" in r.explanation


def test_03_same_name_different_dob_is_mismatch():
    scheme = _make_scheme()
    doc1 = _doc("d1", "caste_validity_certificate", name="Sunita Ramesh Patil", dob=date(1994, 5, 12))
    doc2 = _doc("d2", "aadhaar_card", name="Sunita Ramesh Patil", dob=date(1988, 2, 1))

    rep = prepare_intelligent_document_audit(scheme, [doc1, doc2])

    assert rep.overall_identity_status == DocumentIdentityStatus.IDENTITY_MISMATCH
    assert rep.readiness_status == "IDENTITY_CONFLICT"
    assert rep.all_mandatory_satisfied is False
    assert rep.mandatory_satisfied == 0
    assert any("date_of_birth" in a.conflicting_fields for a in rep.identity_assessments)


def test_04_different_names_same_dob_requests_review():
    scheme = _make_scheme()
    doc1 = _doc("d1", "caste_validity_certificate", name="Sunita Mahesh Deshmukh", dob=date(1994, 5, 12))
    doc2 = _doc("d2", "aadhaar_card", name="Sunita Ramesh Patil", dob=date(1994, 5, 12))

    rep = prepare_intelligent_document_audit(scheme, [doc1, doc2])

    assert rep.overall_identity_status == DocumentIdentityStatus.IDENTITY_REVIEW_REQUIRED
    assert rep.all_mandatory_satisfied is False
    assert rep.mandatory_satisfied == 0
    assert rep.needs_human_audit is True
    for r in rep.requirements:
        assert r.identity_status == DocumentIdentityStatus.IDENTITY_REVIEW_REQUIRED
        assert r.state == DocumentMatchStatus.MANUAL_REVIEW_REQUIRED


def test_05_marathi_and_english_transliteration_is_manual_review_not_mismatch():
    scheme = _make_scheme()
    doc_en = _doc("d_en", "aadhaar_card", name="Sunita Ramesh Patil", dob=date(1994, 5, 12))
    doc_mr = _doc("d_mr", "caste_validity_certificate", name="सुनीता रमेश पाटील", dob=date(1994, 5, 12))

    rep = prepare_intelligent_document_audit(scheme, [doc_en, doc_mr])

    assert rep.overall_identity_status == DocumentIdentityStatus.IDENTITY_REVIEW_REQUIRED
    assert rep.readiness_status != "IDENTITY_CONFLICT"
    assert rep.all_mandatory_satisfied is False
    assert rep.mandatory_satisfied == 0
    assert all(a.identity_status == DocumentIdentityStatus.IDENTITY_REVIEW_REQUIRED for a in rep.identity_assessments)


def test_06_minor_spelling_variation_requests_review():
    scheme = _make_scheme()
    profile = CitizenProfile(name="Sunita Ramesh Patil", date_of_birth=date(1994, 5, 12))
    doc1 = _doc("d1", "aadhaar_card", name="Sunita Ramesh Patil", dob=date(1994, 5, 12))
    doc2 = _doc("d2", "caste_validity_certificate", name="Suneeta Ramesh Patel", dob=date(1994, 5, 12))

    rep = prepare_intelligent_document_audit(scheme, [doc1, doc2], profile=profile)

    assert rep.overall_identity_status == DocumentIdentityStatus.IDENTITY_REVIEW_REQUIRED
    assert rep.all_mandatory_satisfied is False
    assert rep.mandatory_satisfied == 0


def test_07_missing_dob_returns_identity_unconfirmed():
    scheme = _make_scheme()
    profile = CitizenProfile(name="Sunita Ramesh Patil")
    doc1 = _doc("d1", "aadhaar_card", name="Sunita Ramesh Patil", dob=None)
    doc2 = _doc("d2", "caste_validity_certificate", name="Sunita Ramesh Patil", dob=None)

    rep = prepare_intelligent_document_audit(scheme, [doc1, doc2], profile=profile)

    assert rep.overall_identity_status == DocumentIdentityStatus.IDENTITY_UNCONFIRMED
    assert rep.all_mandatory_satisfied is False
    assert rep.mandatory_satisfied == 0
    for r in rep.requirements:
        assert r.identity_status == DocumentIdentityStatus.IDENTITY_UNCONFIRMED
        assert r.state == DocumentMatchStatus.IDENTITY_UNCONFIRMED


def test_08_missing_extracted_name_never_assumes_match():
    scheme = _make_scheme()
    profile = CitizenProfile(name="Sunita Ramesh Patil", date_of_birth=date(1994, 5, 12))
    doc1 = _doc("d1", "aadhaar_card", name=None, dob=date(1994, 5, 12))
    doc2 = _doc("d2", "caste_validity_certificate", name="Sunita Ramesh Patil", dob=date(1994, 5, 12))

    rep = prepare_intelligent_document_audit(scheme, [doc1, doc2], profile=profile)

    req_aadhaar = next(r for r in rep.requirements if "aadhaar" in r.document_name.lower())
    assert req_aadhaar.identity_status == DocumentIdentityStatus.IDENTITY_UNCONFIRMED
    assert req_aadhaar.state == DocumentMatchStatus.IDENTITY_UNCONFIRMED
    assert rep.all_mandatory_satisfied is False
    assert rep.mandatory_satisfied < rep.mandatory_total


def test_09_profile_name_differs_from_all_docs_requests_review_and_never_mutates_profile():
    scheme = _make_scheme()
    profile = CitizenProfile(name="Kiran Deshmukh", date_of_birth=date(1994, 5, 12))
    doc1 = _doc("d1", "aadhaar_card", name="Sunita Ramesh Patil", dob=date(1994, 5, 12))
    doc2 = _doc("d2", "caste_validity_certificate", name="Sunita Ramesh Patil", dob=date(1994, 5, 12))

    rep = prepare_intelligent_document_audit(scheme, [doc1, doc2], profile=profile)

    assert profile.name == "Kiran Deshmukh"
    assert rep.overall_identity_status == DocumentIdentityStatus.IDENTITY_REVIEW_REQUIRED
    assert rep.all_mandatory_satisfied is False
    assert rep.mandatory_satisfied == 0


def test_10_legitimate_household_guardian_and_unknown_subject_roles():
    scheme = _make_scheme(
        req_docs=[
            "Aadhaar Card",
            "Ration Card",
            "Guardian Aadhaar and Bank Details",
            "Death Certificate of Husband",
        ]
    )
    profile = CitizenProfile(name="Sunita Ramesh Patil", date_of_birth=date(1994, 5, 12))
    doc_aadhaar = _doc("d_app", "aadhaar_card", name="Sunita Ramesh Patil", dob=date(1994, 5, 12))
    doc_ration = _doc(
        "d_hh",
        "ration_card",
        name="Ramesh Govind Patil",
        dob=date(1965, 1, 10),
        title="Yellow Ration Card",
    )
    doc_guardian = _doc(
        "d_guard",
        "aadhaar_card",
        name="Govind Patil",
        dob=date(1960, 2, 15),
        title="Guardian Aadhaar",
    )
    doc_husband_death = _doc(
        "d_spouse",
        "other",
        name="Ramesh Patil",
        dob=date(1988, 3, 20),
        title="Death Certificate of Husband",
    )

    rep = prepare_intelligent_document_audit(
        scheme,
        [doc_aadhaar, doc_ration, doc_guardian, doc_husband_death],
        profile=profile,
    )
    by_name = {r.document_name: r for r in rep.requirements}
    # Ration card is household role; Death Certificate is spouse role; applicant Aadhaar stays applicant
    assert by_name["Ration Card"].expected_subject_role == SubjectRole.HOUSEHOLD_OR_FAMILY
    assert by_name["Ration Card"].identity_status == DocumentIdentityStatus.IDENTITY_NOT_APPLICABLE
    assert by_name["Ration Card"].state == DocumentMatchStatus.MATCHED_FOR_PREPARATION

    assert by_name["Death Certificate of Husband"].expected_subject_role == SubjectRole.SPOUSE
    assert by_name["Death Certificate of Husband"].identity_status == DocumentIdentityStatus.IDENTITY_NOT_APPLICABLE
    assert by_name["Death Certificate of Husband"].state == DocumentMatchStatus.MATCHED_FOR_PREPARATION

    # Unknown document without scheme grounding requires review
    unk_scheme = _make_scheme(req_docs=["Miscellaneous Supporting Paper"])
    unk_doc = _doc("d_unk", "unknown", name="Sunita Ramesh Patil", dob=date(1994, 5, 12))
    rep_unk = prepare_intelligent_document_audit(unk_scheme, [unk_doc], profile=profile)
    assert rep_unk.overall_identity_status == DocumentIdentityStatus.IDENTITY_REVIEW_REQUIRED


def test_11_12_16_upload_order_invariance_and_separated_metrics():
    scheme = _make_scheme(req_docs=["Aadhaar Card", "Caste Validity Certificate", "Income Certificate"])
    profile = CitizenProfile(name="Priya Anand Shinde", date_of_birth=date(1998, 4, 10), annual_family_income=120000)
    caste_a = _doc("doc_caste_a", "caste_validity_certificate", name="Priya Anand Shinde", dob=date(1998, 4, 10))
    aadhaar_b = _doc("doc_aadhaar_b", "aadhaar_card", name="Rajesh Mohan Kulkarni", dob=date(1992, 8, 15))
    inc_a = _doc("doc_inc_a", "income_certificate", name="Priya Anand Shinde", dob=date(1998, 4, 10))

    rep_order_1 = prepare_intelligent_document_audit(scheme, [caste_a, aadhaar_b, inc_a], profile=profile)
    rep_order_2 = prepare_intelligent_document_audit(scheme, [aadhaar_b, inc_a, caste_a], profile=profile)

    assert rep_order_1.overall_identity_status == rep_order_2.overall_identity_status == DocumentIdentityStatus.IDENTITY_MISMATCH
    assert rep_order_1.mandatory_satisfied == rep_order_2.mandatory_satisfied == 0
    assert rep_order_1.readiness_percentage == rep_order_2.readiness_percentage == 0
    assert rep_order_1.readiness_status == rep_order_2.readiness_status == "IDENTITY_CONFLICT"
    assert rep_order_1.document_type_metrics["matched"] == rep_order_2.document_type_metrics["matched"] == 3
    assert rep_order_1.identity_consistency_metrics == rep_order_2.identity_consistency_metrics
    assert [a.document_id for a in rep_order_1.identity_assessments] == [
        a.document_id for a in rep_order_2.identity_assessments
    ]


def test_13_14_15_delete_replace_and_restart_durability_recompute_identity(monkeypatch):
    monkeypatch.setenv("ENABLE_LOCAL_FALLBACK_OCR", "true")
    session, token = session_manager.create_session(role=UserRole.CITIZEN, user_id="id_gate_citizen")
    client = TestClient(api_module.app, cookies={"sn_session": token})
    scheme_id = "candidate-post-matric-sc"

    # Authoritative profile for Person A
    prof_resp = client.post(
        "/profile",
        json={
            "profile": {
                "name": "Priya Anand Shinde",
                "date_of_birth": "1998-04-10",
                "age_years": 28,
                "caste_category": "SC",
                "resident_state": "maharashtra",
            }
        },
    )
    assert prof_resp.status_code == 200

    caste_bytes = _pdf_bytes(
        [
            "SYNTHETIC TEST SPECIMEN - NOT A REAL GOVERNMENT DOCUMENT",
            "Caste Validity Certificate - Caste Scrutiny Committee",
            "Certificate No: MH/CV/2026/001122",
            "Name: Priya Anand Shinde",
            "DOB: 10/04/1998",
            "Caste Category: SC",
        ]
    )
    aadhaar_b_bytes = _pdf_bytes(
        [
            "SYNTHETIC TEST SPECIMEN - NOT A REAL GOVERNMENT DOCUMENT",
            "Unique Identification Authority of India",
            "Aadhaar Card",
            "Name: Rajesh Mohan Kulkarni",
            "DOB: 15/08/1992",
            "Aadhaar Number: 9876-5432-4321",
        ]
    )
    aadhaar_a_bytes = _pdf_bytes(
        [
            "SYNTHETIC TEST SPECIMEN - NOT A REAL GOVERNMENT DOCUMENT",
            "Unique Identification Authority of India",
            "Aadhaar Card",
            "Name: Priya Anand Shinde",
            "DOB: 10/04/1998",
            "Aadhaar Number: 1234-5678-9012",
        ]
    )

    up_caste = client.post(
        "/documents/audit-upload",
        files={"file": ("caste_validity.pdf", caste_bytes, "application/pdf")},
        data={"scheme_id": scheme_id, "target_financial_year": "2026-27"},
    )
    assert up_caste.status_code == 200
    caste_doc_id = up_caste.json()["persisted_documents"][0]["document_id"]

    up_aadhaar_b = client.post(
        "/documents/audit-upload",
        files={"file": ("aadhaar_b.pdf", aadhaar_b_bytes, "application/pdf")},
        data={"scheme_id": scheme_id, "target_financial_year": "2026-27"},
    )
    assert up_aadhaar_b.status_code == 200
    aadhaar_b_id = up_aadhaar_b.json()["persisted_documents"][0]["document_id"]

    state_mid = client.get(f"/canonical-schemes/{scheme_id}/documents/state").json()
    audit_conflict = client.post(
        f"/canonical-schemes/{scheme_id}/documents/audit",
        json={
            "scheme_id": scheme_id,
            "documents": state_mid["active_documents"],
            "profile": {"name": "Priya Anand Shinde", "date_of_birth": "1998-04-10"},
            "target_financial_year": "2026-27",
            "language": "en",
        },
    ).json()
    assert audit_conflict["overall_identity_status"] == "IDENTITY_MISMATCH"
    assert audit_conflict["readiness_status"] == "IDENTITY_CONFLICT"
    assert audit_conflict["all_mandatory_satisfied"] is False

    # Simulate backend restart recovery of conflicted audit
    session_manager._thread_owners.clear()
    client_restarted = TestClient(api_module.app, cookies={"sn_session": token})
    persisted_state = client_restarted.get(f"/canonical-schemes/{scheme_id}/documents/state").json()
    assert persisted_state["latest_audit"]["overall_identity_status"] == "IDENTITY_MISMATCH"

    # Replace Person B's Aadhaar with Person A's Aadhaar
    up_replace = client_restarted.post(
        "/documents/audit-upload",
        files={"file": ("aadhaar_a.pdf", aadhaar_a_bytes, "application/pdf")},
        data={
            "scheme_id": scheme_id,
            "target_financial_year": "2026-27",
            "replaces_document_id": aadhaar_b_id,
            "replacement_reason": "Replaced conflicting third-party Aadhaar with applicant Aadhaar",
        },
    )
    assert up_replace.status_code == 200

    state_after_replace = client_restarted.get(f"/canonical-schemes/{scheme_id}/documents/state").json()
    audit_resolved = client_restarted.post(
        f"/canonical-schemes/{scheme_id}/documents/audit",
        json={
            "scheme_id": scheme_id,
            "documents": state_after_replace["active_documents"],
            "profile": {"name": "Priya Anand Shinde", "date_of_birth": "1998-04-10"},
            "target_financial_year": "2026-27",
            "language": "en",
        },
    ).json()
    assert audit_resolved["overall_identity_status"] == "IDENTITY_MATCHED"
    assert audit_resolved["readiness_status"] != "IDENTITY_CONFLICT"
    assert audit_resolved["mandatory_satisfied"] >= 1

    # Also test deleting Caste Cert recomputes state via DELETE endpoint directly
    del_resp = client_restarted.delete(f"/canonical-schemes/{scheme_id}/documents/{caste_doc_id}")
    assert del_resp.status_code == 200
    assert del_resp.json()["latest_audit"]["overall_identity_status"] == "IDENTITY_MATCHED"

    # Assert zero raw 12-digit Aadhaar numbers appear anywhere in persisted state or responses
    serialized_all = json.dumps([audit_conflict, persisted_state, audit_resolved])
    assert not FULL_AADHAAR_RE.search(serialized_all)


def test_17_no_full_aadhaar_in_extractor_identity_assessments_or_logs(caplog):
    extractor = LocalFallbackDocumentExtractor()
    pdf_raw = _pdf_bytes(
        [
            "SYNTHETIC TEST SPECIMEN - NOT A REAL GOVERNMENT DOCUMENT",
            "Unique Identification Authority of India",
            "Aadhaar Card",
            "Name: Priya Anand Shinde",
            "DOB: 10/04/1998",
            "Aadhaar Number: 1234 5678 9012",
        ]
    )
    with caplog.at_level(logging.DEBUG):
        extracted = extractor.extract(pdf_raw, "test_aadhaar.pdf")
        assert extracted.certificate_number_masked == "XXXX-XXXX-9012"
        scheme = _make_scheme()
        bad_doc = _doc(
            "doc_leak_test",
            "income_certificate",
            name="Other Name 9988 7766 5544",
            dob=date(1990, 1, 1),
            cert_masked="9988-7766-5544",
            evidence={"raw_snippet": "ID 1234-5678-9012"},
        )
        rep = prepare_intelligent_document_audit(
            scheme,
            [extracted, bad_doc],
            profile=CitizenProfile(name="Priya Anand Shinde", date_of_birth=date(1998, 4, 10)),
        )

    payload_text = json.dumps(rep.model_dump(mode="json"))
    assert not FULL_AADHAAR_RE.search(payload_text), f"Full Aadhaar leaked in audit report: {payload_text}"
    assert not FULL_AADHAAR_RE.search(caplog.text), f"Full Aadhaar leaked in logs: {caplog.text}"


# =============================================================================
# MSN-DV-IDENTITY-002 — Phase 1 Extraction Parity, Matching & Subject Roles
# =============================================================================


def test_18_gemini_and_local_extractor_taxonomy_parity_with_mocked_adapter():
    """Verify GeminiCertificateExtraction schema and GeminiVisionExtractor cover full doc taxonomy."""
    import base64
    from io import BytesIO
    from types import SimpleNamespace
    from typing import get_args

    from PIL import Image

    from scheme_navigator.documents.audit import (
        GeminiCertificateExtraction,
        GeminiVisionExtractor,
    )

    schema_types = set(get_args(GeminiCertificateExtraction.model_fields["document_type"].annotation))
    expected_types = {
        "caste_certificate",
        "caste_validity_certificate",
        "aadhaar_card",
        "bank_passbook",
        "income_certificate",
        "domicile_certificate",
        "seven_twelve_extract",
        "disability_certificate",
        "ration_card",
        "other",
        "unknown",
    }
    assert expected_types.issubset(schema_types)

    class _FakeInteractions:
        def __init__(self, payloads_by_sha: dict[str, str]):
            self.payloads_by_sha = payloads_by_sha
            self.calls: list[dict] = []

        def create(self, **kwargs):
            img_b64 = kwargs["input"][1]["data"]
            raw_sha = hashlib.sha256(base64.b64decode(img_b64)).hexdigest()
            self.calls.append({"model": kwargs["model"], "mime": kwargs["input"][1]["mime_type"]})
            return SimpleNamespace(output_text=self.payloads_by_sha[raw_sha])

    def _png_bytes(color: tuple[int, int, int]) -> tuple[bytes, str]:
        buf = BytesIO()
        Image.new("RGB", (320, 320), color=color).save(buf, format="PNG")
        raw = buf.getvalue()
        return raw, hashlib.sha256(raw).hexdigest()

    img_cv, sha_cv = _png_bytes((200, 10, 10))
    img_bank, sha_bank = _png_bytes((10, 200, 10))
    fake_client = SimpleNamespace(
        interactions=_FakeInteractions(
            {
                sha_cv: json.dumps(
                    {
                        "document_type": "caste_validity_certificate",
                        "person_name": "Priya Anand Shinde",
                        "date_of_birth": "10/04/1998",
                        "caste_category": "SC",
                        "certificate_number_masked": "1234 5678 9012",
                        "field_evidence": {
                            "document_title": "Caste Validity Certificate",
                            "raw_aadhaar": "1234 5678 9012",
                        },
                        "confidence": 0.95,
                        "extraction_notes": ["Committee certificate note"],
                    }
                ),
                sha_bank: json.dumps(
                    {
                        "document_type": "bank_passbook",
                        "person_name": "Priya Anand Shinde",
                        "date_of_birth": None,
                        "certificate_number_masked": "XXXX-4411",
                        "field_evidence": {"document_title": "State Bank Passbook"},
                        "confidence": 0.93,
                        "extraction_notes": [],
                    }
                ),
            }
        )
    )

    gemini_ext = GeminiVisionExtractor(client=fake_client)
    doc_cv = gemini_ext.extract(img_cv, "caste_validity.png")
    doc_bank = gemini_ext.extract(img_bank, "passbook.png")

    assert doc_cv.document_type == "caste_validity_certificate"
    assert doc_cv.date_of_birth == date(1998, 4, 10)
    assert doc_cv.caste_category == "SC"
    assert doc_cv.processing_method == "MULTIMODAL_VLM_OCR"
    assert doc_cv.certificate_number_masked == "XXXX-XXXX-9012"
    assert not FULL_AADHAAR_RE.search(json.dumps(doc_cv.model_dump(mode="json")))

    assert doc_bank.document_type == "bank_passbook"
    assert doc_bank.person_name == "Priya Anand Shinde"
    assert doc_bank.date_of_birth is None

    # Local fallback also distinguishes Ration Card vs Caste Validity vs Bank Passbook
    local_ext = LocalFallbackDocumentExtractor()
    ration_pdf = _pdf_bytes(
        [
            "Public Distribution System Ration Card",
            "Ration Card No: RC-MH-12345",
            "Head of Family: Priya Anand Shinde",
        ]
    )
    local_ration = local_ext.extract(ration_pdf, "ration.pdf")
    assert local_ration.document_type == "ration_card"


def test_19_caste_certificate_never_satisfies_caste_validity_requirement():
    """Wrong document type with matching applicant identity must NEVER satisfy Caste Validity."""
    scheme = _make_scheme(
        scheme_id="test-caste-validity-strict",
        req_docs=["Caste Validity Certificate", "Aadhaar Card"],
    )
    profile = CitizenProfile(name="Priya Anand Shinde", date_of_birth=date(1998, 4, 10), caste_category="SC")
    plain_caste_cert = _doc("caste_plain", "caste_certificate", name="Priya Anand Shinde", dob=date(1998, 4, 10), title="SC Caste Certificate")
    aadhaar = _doc("aadhaar_a", "aadhaar_card", name="Priya Anand Shinde", dob=date(1998, 4, 10), title="Aadhaar Card")

    rep = prepare_intelligent_document_audit(scheme, [plain_caste_cert, aadhaar], profile=profile, language=Language.EN)

    cv_req = next(r for r in rep.requirements if "validity" in r.document_name.lower())
    assert cv_req.document_type_matched is False
    assert cv_req.match_status == DocumentMatchStatus.MISSING
    assert cv_req.state == DocumentMatchStatus.NOT_PROVIDED
    assert rep.all_mandatory_satisfied is False
    assert rep.mandatory_satisfied == 1
    assert rep.readiness_percentage == 50


def test_20_explicit_source_backed_subject_roles_and_unknown_role_uncertainty():
    """Verify explicit source-backed roles in scheme_document_requirements.json and unknown preservation."""
    from scheme_navigator.services.document_prep import get_scheme_document_requirements

    # Verified spouse role (IGNWPS Husband Death Certificate)
    ignwps = get_scheme_document_requirements("scheme-ignwps-widow-pension")
    assert ignwps is not None
    husband_req = next(r for r in ignwps["requirements"] if "Husband Death Certificate" in r["document_name"])
    assert husband_req["subject_role"] == "spouse"
    assert husband_req["role_source"] == "NSAP Guidelines 2014"

    # Unverified scheme keeps 'unknown' role (never silently exempts from identity checks)
    unverified = get_scheme_document_requirements("rural-zp-shetkari-sheti-shala")
    assert unverified is not None
    assert all(r["subject_role"] == "unknown" for r in unverified["requirements"])

    from scheme_navigator.api.main import catalog

    zp_scheme = catalog.get("rural-zp-shetkari-sheti-shala")
    if zp_scheme:
        aadhaar = _doc("zp_a", "aadhaar_card", name="Priya Anand Shinde", dob=date(1998, 4, 10), title="Aadhaar Card")
        rep = prepare_intelligent_document_audit(
            zp_scheme,
            [aadhaar],
            profile=CitizenProfile(name="Priya Anand Shinde", date_of_birth=date(1998, 4, 10)),
            scheme_id="rural-zp-shetkari-sheti-shala",
        )
        assert rep.overall_identity_status == DocumentIdentityStatus.IDENTITY_REVIEW_REQUIRED
        assert rep.all_mandatory_satisfied is False


def test_21_bank_passbook_without_dob_corroboration_and_weak_evidence_rejection():
    """Bank Passbook lacks DOB normally: confirmed ONLY when corroborated by verified anchor."""
    scheme = _make_scheme(
        scheme_id="test-bank-scheme",
        req_docs=["Aadhaar Card", "Bank Passbook"],
    )
    passbook_a = _doc(
        "bank_a",
        "bank_passbook",
        name="Priya Anand Shinde",
        dob=None,
        title="Bank Passbook",
    )

    # Case A: Weak evidence alone (only bank passbook, no DOB/age on profile, no peer DOB doc)
    rep_weak = prepare_intelligent_document_audit(scheme, [passbook_a], profile=None, language=Language.EN)
    bank_weak = next(r for r in rep_weak.requirements if "bank" in r.document_name.lower())
    assert bank_weak.identity_status == DocumentIdentityStatus.IDENTITY_UNCONFIRMED
    assert rep_weak.mandatory_satisfied == 0

    # Case B: Bank passbook holder matches DOB-corroborated Aadhaar + Profile
    profile = CitizenProfile(name="Priya Anand Shinde", date_of_birth=date(1998, 4, 10))
    aadhaar_a = _doc("aadhaar_a", "aadhaar_card", name="Priya Anand Shinde", dob=date(1998, 4, 10), title="Aadhaar Card")
    rep_ok = prepare_intelligent_document_audit(scheme, [aadhaar_a, passbook_a], profile=profile, language=Language.EN)
    assert rep_ok.overall_identity_status == DocumentIdentityStatus.IDENTITY_MATCHED
    assert rep_ok.all_mandatory_satisfied is True
    assert rep_ok.mandatory_satisfied == 2
    bank_ok = next(r for r in rep_ok.requirements if "bank" in r.document_name.lower())
    assert bank_ok.identity_status == DocumentIdentityStatus.IDENTITY_MATCHED
    assert bank_ok.state == DocumentMatchStatus.MATCHED_FOR_PREPARATION

    # Case C: Bank passbook belongs to Person B while Aadhaar belongs to Person A -> blocking conflict
    passbook_b = _doc("bank_b", "bank_passbook", name="Rajesh Mohan Kulkarni", dob=None, title="Bank Passbook")
    rep_bad = prepare_intelligent_document_audit(scheme, [aadhaar_a, passbook_b], profile=profile, language=Language.EN)
    assert rep_bad.overall_identity_status == DocumentIdentityStatus.IDENTITY_MISMATCH
    assert rep_bad.all_mandatory_satisfied is False
    assert rep_bad.mandatory_satisfied == 0


def test_22_multiple_candidate_documents_never_mask_conflict():
    """Uploading both a consistent and conflicting candidate Aadhaar still blocks completion."""
    scheme = _make_scheme(req_docs=["Aadhaar Card", "Caste Validity Certificate"])
    profile = CitizenProfile(name="Priya Anand Shinde", date_of_birth=date(1998, 4, 10))
    caste_a = _doc("doc_1_caste", "caste_validity_certificate", name="Priya Anand Shinde", dob=date(1998, 4, 10))
    aadhaar_a = _doc("doc_2_aadhaar_ok", "aadhaar_card", name="Priya Anand Shinde", dob=date(1998, 4, 10))
    aadhaar_b = _doc("doc_3_aadhaar_bad", "aadhaar_card", name="Rajesh Mohan Kulkarni", dob=date(1992, 8, 15))

    rep = prepare_intelligent_document_audit(scheme, [caste_a, aadhaar_a, aadhaar_b], profile=profile)
    assert rep.overall_identity_status == DocumentIdentityStatus.IDENTITY_MISMATCH
    assert rep.readiness_status == "IDENTITY_CONFLICT"
    assert rep.all_mandatory_satisfied is False
    assert rep.mandatory_satisfied == 0
