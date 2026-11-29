"""S1.1 API & Session Persistence Integration Tests for /dv/* Endpoints.

Tests real FastAPI TestClient endpoints against:
- /dv/doctypes complete trilingual catalog + field labels
- /dv/schemes/{scheme_id}/slots across all 10 pilot schemes
- Non-pilot canonical schemes returning honest REQUIREMENT_UNCONFIRMED without fabricating counts
- Unknown/invalid scheme IDs returning HTTP 404 on both /slots and /papers
- Authoritative citizen session profile precedence over arbitrary query params
- Deterministic mapping of persisted SQLite citizen_scheme_documents (valid, multi-purpose, unknown, blurry, ocr_uncertain)
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from scheme_navigator.api.main import app, citizen_store, source_registry
from scheme_navigator.dv.slots import PILOT_SCHEME_SLOTS


def _reset_test_session(client: TestClient) -> None:
    client.post("/profile/reset")


def _find_non_pilot_canonical_scheme_id() -> str:
    for rec in source_registry.list_canonical_schemes():
        if rec.canonical_scheme_id not in PILOT_SCHEME_SLOTS:
            return rec.canonical_scheme_id
    raise AssertionError("Expected at least one non-pilot scheme in SourceRegistry")


def test_dv_doctypes_catalog_contract():
    client = TestClient(app)
    resp = client.get("/dv/doctypes")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 5
    doctypes = {dt["id"]: dt for dt in body["doctypes"]}
    assert set(doctypes.keys()) == {
        "DOC-INCOME-CERT",
        "DOC-DOMICILE-CERT",
        "DOC-RATION-CARD",
        "DOC-BANK-PASSBOOK",
        "DOC-AADHAAR-CARD",
    }
    for dt in doctypes.values():
        assert set(dt["names"].keys()) >= {"en", "mr", "hi"}
        assert set(dt["plain_description"].keys()) >= {"en", "mr", "hi"}
        assert set(dt["where_to_get"].keys()) >= {"en", "mr", "hi"}
        for fld in dt["fields"]:
            assert set(fld["labels"].keys()) == {"en", "mr", "hi"}


def test_all_10_pilot_schemes_slots_and_papers_routes():
    client = TestClient(app)
    try:
        for scheme_id in PILOT_SCHEME_SLOTS:
            slots_resp = client.get(f"/dv/schemes/{scheme_id}/slots")
            assert slots_resp.status_code == 200, f"Failed slots API for {scheme_id}"
            payload = slots_resp.json()
            assert payload["scheme_id"] == scheme_id
            assert payload["is_pilot_scheme"] is True
            assert payload["scheme_registry_status"] == "PILOT_CONFIGURED"
            assert payload["unconfirmed_requirements_count"] == 0
            assert payload["total_applicable_needs_m"] >= 1
            assert set(payload["scheme_names"].keys()) >= {"en", "mr", "hi"}
            assert payload["headline_en"] and payload["headline_mr"] and payload["headline_hi"]
            assert len(payload["slots"]) == len(PILOT_SCHEME_SLOTS[scheme_id])

            for slot in payload["slots"]:
                assert slot["scheme_id"] == scheme_id
                assert slot["source_type"]
                assert slot["source_reference"]
                assert slot["applicability"] in ("TRUE", "FALSE", "UNKNOWN")
                assert slot["validity_policy"]["policy_status"] in ("KNOWN", "VALIDITY_RULE_UNKNOWN")
                for acc in slot["accepted_doctype_profiles"]:
                    assert set(acc["names"].keys()) >= {"en", "mr", "hi"}
                    assert set(acc["plain_description"].keys()) >= {"en", "mr", "hi"}

            papers_resp = client.get(f"/dv/schemes/{scheme_id}/papers")
            assert papers_resp.status_code == 200
            assert "text/html" in papers_resp.headers["content-type"]
    finally:
        _reset_test_session(client)


def test_non_pilot_canonical_scheme_honest_unconfirmed():
    client = TestClient(app)
    non_pilot_id = _find_non_pilot_canonical_scheme_id()
    try:
        resp = client.get(f"/dv/schemes/{non_pilot_id}/slots")
        assert resp.status_code == 200
        body = resp.json()
        assert body["scheme_id"] == non_pilot_id
        assert body["is_pilot_scheme"] is False
        assert body["scheme_registry_status"] == "NON_PILOT_UNCONFIRMED"
        assert body["total_applicable_needs_m"] == 0
        assert body["satisfied_needs_n"] == 0
        assert body["unconfirmed_requirements_count"] == 1
        assert "need 0 papers" not in body["headline_en"].lower()
        assert len(body["slots"]) == 1
        assert body["slots"][0]["state"] == "REQUIREMENT_UNCONFIRMED"
        assert body["slots"][0]["trust_tier"] == "UNKNOWN"

        papers_resp = client.get(f"/dv/schemes/{non_pilot_id}/papers")
        assert papers_resp.status_code == 200
    finally:
        _reset_test_session(client)


def test_unknown_scheme_returns_404_predictably():
    client = TestClient(app)
    try:
        bad_id = "scheme-nonexistent-s1-1-xyz"
        slots_resp = client.get(f"/dv/schemes/{bad_id}/slots")
        assert slots_resp.status_code == 404
        papers_resp = client.get(f"/dv/schemes/{bad_id}/papers")
        assert papers_resp.status_code == 404
    finally:
        _reset_test_session(client)


def test_session_profile_authority_over_query_parameter():
    """Confirmed CitizenProfile.has_disability in session takes precedence over ?is_divyang query param."""
    client = TestClient(app)
    scheme_id = "scheme-mukhyamantri-vayoshri"
    try:
        # Step 1: Initialize empty profile (has_disability=None -> UNKNOWN)
        p_init = client.get("/profile")
        assert p_init.status_code == 200
        r_unknown = client.get(f"/dv/schemes/{scheme_id}/slots")
        assert r_unknown.status_code == 200
        d_unknown = r_unknown.json()
        assert d_unknown["profile_context"]["is_divyang"] is None
        assert d_unknown["total_applicable_needs_m"] == 4
        assert d_unknown["unknown_conditional_count"] == 1
        dis_slot = next(s for s in d_unknown["slots"] if s["slot_id"] == "SLOT-VAYO-DISABILITY")
        assert dis_slot["applicability"] == "UNKNOWN"

        # Step 2: Confirm has_disability=True in session profile
        save_resp = client.post("/profile", json={"profile": {"age": 68, "has_disability": True}})
        assert save_resp.status_code == 200

        # Arbitrary ?is_divyang=false query param MUST NOT override confirmed session profile
        r_true = client.get(f"/dv/schemes/{scheme_id}/slots?is_divyang=false")
        d_true = r_true.json()
        assert d_true["profile_context"]["is_divyang"] is True
        assert d_true["total_applicable_needs_m"] == 5
        assert d_true["unknown_conditional_count"] == 0
        dis_true = next(s for s in d_true["slots"] if s["slot_id"] == "SLOT-VAYO-DISABILITY")
        assert dis_true["applicability"] == "TRUE"

        # Step 3: Update has_disability=False in session profile -> ignores ?is_divyang=true
        save_false = client.post("/profile", json={"profile": {"age": 68, "has_disability": False}})
        assert save_false.status_code == 200
        r_false = client.get(f"/dv/schemes/{scheme_id}/slots?is_divyang=true")
        d_false = r_false.json()
        assert d_false["profile_context"]["is_divyang"] is False
        assert d_false["total_applicable_needs_m"] == 4
        assert d_false["unknown_conditional_count"] == 0
        dis_false = next(s for s in d_false["slots"] if s["slot_id"] == "SLOT-VAYO-DISABILITY")
        assert dis_false["applicability"] == "FALSE"
        assert dis_false["state"] == "NOT_APPLICABLE"
    finally:
        _reset_test_session(client)


def test_persisted_citizen_documents_mapping_and_uncertainty():
    """Persisted SQLite docs map deterministically; unknown/blurry/uncertain records do not falsely satisfy."""
    client = TestClient(app)
    scheme_id = "scheme-mukhyamantri-vayoshri"
    try:
        prof_resp = client.post("/profile", json={"profile": {"age": 70, "has_disability": False}})
        assert prof_resp.status_code == 200
        session_id = prof_resp.json()["session_id"]

        # 1. Valid multi-purpose domicile certificate -> satisfies 2 slots (AGE-IDENTITY + DOMICILE)
        dom_rec = citizen_store.save_scheme_document(
            session_id=session_id,
            scheme_id=scheme_id,
            doc_dict={"document_type": "domicile_certificate", "person_name": "Aaji Test"},
            filename="domicile.pdf",
            source_file_sha256="111aaa",
        )
        # 2. Unknown document -> stays UNMAPPED_UNCERTAIN, preserved in existing_documents, satisfies 0 slots
        unk_rec = citizen_store.save_scheme_document(
            session_id=session_id,
            scheme_id=scheme_id,
            doc_dict={"document_type": "unknown", "notes": "scan without label"},
            filename="misc_scan.jpg",
            source_file_sha256="222bbb",
        )
        # 3. Blurry bank passbook -> NEEDS_FIXING on bank slot, N unchanged
        blur_rec = citizen_store.save_scheme_document(
            session_id=session_id,
            scheme_id=scheme_id,
            doc_dict={"document_type": "bank_passbook", "processing_method": "QUALITY_FAILURE"},
            filename="blurry_passbook.jpg",
            source_file_sha256="333ccc",
        )
        # 4. OCR uncertain income certificate -> UNSURE on income slot, N unchanged
        ocr_rec = citizen_store.save_scheme_document(
            session_id=session_id,
            scheme_id=scheme_id,
            doc_dict={"document_type": "income_certificate", "ocr_uncertainty": True},
            filename="faint_income.jpg",
            source_file_sha256="444ddd",
        )

        resp = client.get(f"/dv/schemes/{scheme_id}/slots")
        assert resp.status_code == 200
        body = resp.json()

        assert body["total_applicable_needs_m"] == 4
        assert body["satisfied_needs_n"] == 2
        assert body["pending_needs_count"] == 2
        assert body["multi_purpose_docs"][dom_rec["document_id"]] == [
            "SLOT-VAYO-AGE-IDENTITY",
            "SLOT-VAYO-DOMICILE",
        ]

        existing_by_id = {d["doc_id"]: d for d in body["existing_documents"]}
        assert existing_by_id[unk_rec["document_id"]]["doctype_id"] is None
        assert existing_by_id[unk_rec["document_id"]]["mapping_status"] == "UNMAPPED_UNCERTAIN"
        assert existing_by_id[unk_rec["document_id"]]["doc_status"] == "UNSURE"

        slots_by_id = {s["slot_id"]: s for s in body["slots"]}
        assert slots_by_id["SLOT-VAYO-AGE-IDENTITY"]["state"] == "SATISFIED"
        assert slots_by_id["SLOT-VAYO-AGE-IDENTITY"]["satisfied_by_doc_id"] == dom_rec["document_id"]
        assert slots_by_id["SLOT-VAYO-DOMICILE"]["state"] == "SATISFIED"
        assert slots_by_id["SLOT-VAYO-BANK"]["state"] == "NEEDS_FIXING"
        assert slots_by_id["SLOT-VAYO-BANK"]["pending_doc_id"] == blur_rec["document_id"]
        assert slots_by_id["SLOT-VAYO-INCOME"]["state"] == "UNSURE"
        assert slots_by_id["SLOT-VAYO-INCOME"]["pending_doc_id"] == ocr_rec["document_id"]
    finally:
        _reset_test_session(client)
