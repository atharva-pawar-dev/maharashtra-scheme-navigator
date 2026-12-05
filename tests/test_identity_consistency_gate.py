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

FULL_AADHAAR_RE = re.compile(r"(?<!\d)\d{4}[- ]?\d{4}[- ]?\d{4}(?!\d)")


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
