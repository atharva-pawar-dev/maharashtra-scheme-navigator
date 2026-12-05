"""TRIMURTI / MSN-DV-001 Models, Slots & Denominator Honesty Tests (S1 & S1.1.1).

Tests:
- Top 5 Global DocType Profiles + Extended DOC-DISABILITY-CERT completeness (EN, MR, HI).
- 10 Pilot Schemes Requirement Slots traceability, source provenance, and conservative trust tiers.
- No DocType mismatch on SLOT-VAYO-DISABILITY (never accepts DOC-INCOME-CERT).
- Alternatives handling (one accepted document satisfies slot; others not demanded).
- Denominator honesty counting logic (Formula: N of M needs covered, §4.3).
- Unsupported / conflicting / under-research / non-pilot slots stay REQUIREMENT_UNCONFIRMED.
"""

from __future__ import annotations

from scheme_navigator.domain.models import CitizenProfile
from scheme_navigator.dv.models import (
    AcceptedDocType,
    RequirementKind,
    RequirementSlot,
    RequirementTrustTier,
    SlotState,
)
from scheme_navigator.dv.slots import (
    ALL_DOCTYPES,
    CONFIRMED_TRUST_TIERS,
    EXTENDED_DOCTYPES,
    PILOT_SCHEME_SLOTS,
    TOP_5_DOCTYPES,
    evaluate_slots_for_citizen,
    extract_slot_relevant_profile,
    map_persisted_doc_to_dv_record,
)


def test_top_5_doctypes_profiles_completeness():
    """Verify Top 5 DocType Profiles have complete trilingual metadata and field schemas."""
    expected_ids = {
        "DOC-INCOME-CERT",
        "DOC-DOMICILE-CERT",
        "DOC-RATION-CARD",
        "DOC-BANK-PASSBOOK",
        "DOC-AADHAAR-CARD",
    }
    assert set(TOP_5_DOCTYPES.keys()) == expected_ids

    for dt_id, profile in TOP_5_DOCTYPES.items():
        assert profile.id == dt_id
        for lang in ("en", "mr", "hi"):
            assert lang in profile.names and len(profile.names[lang]) > 0
            assert lang in profile.plain_description and len(profile.plain_description[lang]) > 0
            assert lang in profile.where_to_get and len(profile.where_to_get[lang]) > 0
        assert len(profile.fields) >= 3


def test_disability_doctype_profile_and_vayo_no_income_substitute():
    """S1.1.1 §2: Disability Cert / UDID has its own trilingual profile and never substitutes DOC-INCOME-CERT."""
    assert "DOC-DISABILITY-CERT" in EXTENDED_DOCTYPES
    assert "DOC-DISABILITY-CERT" in ALL_DOCTYPES
    dis_prof = ALL_DOCTYPES["DOC-DISABILITY-CERT"]
    for lang in ("en", "mr", "hi"):
        assert len(dis_prof.names[lang]) > 0
        assert len(dis_prof.plain_description[lang]) > 0
        assert len(dis_prof.where_to_get[lang]) > 0
    assert len(dis_prof.fields) >= 4

    vayo_slots = {s.slot_id: s for s in PILOT_SCHEME_SLOTS["scheme-mukhyamantri-vayoshri"]}
    vayo_dis = vayo_slots["SLOT-VAYO-DISABILITY"]
    accepted_ids = {a.doctype_id for a in vayo_dis.accepted}
    assert "DOC-INCOME-CERT" not in accepted_ids
    assert accepted_ids == {"DOC-DISABILITY-CERT"}
    assert vayo_dis.trust_tier == RequirementTrustTier.UNDER_RESEARCH

    # IGNDPS explicitly mandates 80%+ disability certification in primary NSAP guidelines
    igndps_slots = {s.slot_id: s for s in PILOT_SCHEME_SLOTS["scheme-igndps-disability-pension"]}
    assert "SLOT-IGNDPS-DISABILITY" in igndps_slots
    igndps_dis = igndps_slots["SLOT-IGNDPS-DISABILITY"]
    assert igndps_dis.trust_tier == RequirementTrustTier.SOURCE_VERIFIED
    assert igndps_dis.accepted[0].doctype_id == "DOC-DISABILITY-CERT"
    assert igndps_dis.accepted[0].constraints.get("min_disability_pct") == 80


def test_10_pilot_schemes_slots_evidence():
    """S1.1.1 §3: SOURCE_VERIFIED slots require non-homepage source_url, section, relationship, quote, timestamp & hash."""
    expected_pilot_schemes = [
        "scheme-namo-shetkari-maha-samman",
        "scheme-pm-kisan",
        "scheme-mukhyamantri-vayoshri",
        "scheme-igndps-disability-pension",
        "scheme-ignwps-widow-pension",
        "scheme-ebc-tuition-waiver",
        "candidate-post-matric-obc",
        "scheme-cmegp-self-employment",
        "scheme-annasaheb-patil-ir2",
        "scheme-ramai-awas-yojana",
    ]
    assert len(PILOT_SCHEME_SLOTS) == 10
    for s_id in expected_pilot_schemes:
        assert s_id in PILOT_SCHEME_SLOTS, f"Missing pilot scheme {s_id}!"
        slots = PILOT_SCHEME_SLOTS[s_id]
        assert len(slots) >= 2, f"Scheme {s_id} has fewer than 2 slots!"

        for slot in slots:
            assert slot.scheme_id == s_id
            assert slot.source_type in ("GOVERNMENT_RESOLUTION", "OFFICIAL_PORTAL", "ACT", "GAZETTE")
            assert slot.source_reference and len(slot.source_reference.strip()) > 3
            assert len(slot.accepted) >= 1
            if slot.trust_tier in CONFIRMED_TRUST_TIERS:
                assert slot.source_url and slot.source_url.rstrip("/") not in {
                    "https://pmkisan.gov.in",
                    "https://nsap.nic.in",
                    "https://mahadbt.maharashtra.gov.in",
                    "https://cmegp.gov.in",
                    "https://apamv.maharashtra.gov.in",
                    "https://sjsa.maharashtra.gov.in",
                }
                assert slot.source_section and len(slot.source_section.strip()) > 3
                assert slot.source_relationship and len(slot.source_relationship.strip()) > 3
                assert slot.retrieved_at and len(slot.retrieved_at.strip()) > 10
                assert slot.source_quote and len(slot.source_quote.strip()) > 10
                assert slot.evidence_sha256 and len(slot.evidence_sha256) == 64

    # EBC Ration Card must stay OPTIONAL & UNDER_RESEARCH (not fabricated mandatory)
    ebc_slots = {s.slot_id: s for s in PILOT_SCHEME_SLOTS["scheme-ebc-tuition-waiver"]}
    assert ebc_slots["SLOT-EBC-RATION"].kind == RequirementKind.OPTIONAL
    assert ebc_slots["SLOT-EBC-RATION"].trust_tier == RequirementTrustTier.UNDER_RESEARCH

    # OBC POL-OBC-01 income conflict must never appear SOURCE_VERIFIED
    obc_slots = {s.slot_id: s for s in PILOT_SCHEME_SLOTS["candidate-post-matric-obc"]}
    assert obc_slots["SLOT-OBC-INCOME"].trust_tier == RequirementTrustTier.CONFLICTING


def test_alternatives_one_accepted_doctype_satisfies_slot():
    """Uploading one accepted alternative satisfies the slot; the others are NOT demanded."""
    scheme_id = "scheme-mukhyamantri-vayoshri"
    uploaded = [{"doc_id": "doc-001", "doctype_id": "DOC-DOMICILE-CERT"}]

    summary = evaluate_slots_for_citizen(scheme_id, citizen_profile={"is_divyang": False}, uploaded_docs=uploaded)

    age_slot_eval = next(e for e in summary.evaluations if e.slot.slot_id == "SLOT-VAYO-AGE-IDENTITY")
    assert age_slot_eval.state == SlotState.SATISFIED
    assert age_slot_eval.satisfied_by_doctype_id == "DOC-DOMICILE-CERT"


def test_single_document_can_satisfy_multiple_slots():
    """One document may satisfy multiple slots (e.g. Domicile satisfies Age & Residence)."""
    scheme_id = "scheme-mukhyamantri-vayoshri"
    uploaded = [{"doc_id": "doc-domicile-99", "doctype_id": "DOC-DOMICILE-CERT"}]

    summary = evaluate_slots_for_citizen(scheme_id, citizen_profile={"is_divyang": False}, uploaded_docs=uploaded)

    satisfied_slots = [e for e in summary.evaluations if e.state == SlotState.SATISFIED]
    satisfied_ids = {e.slot.slot_id for e in satisfied_slots}
    assert "SLOT-VAYO-AGE-IDENTITY" in satisfied_ids
    assert "SLOT-VAYO-DOMICILE" in satisfied_ids
    assert summary.satisfied_needs_n == 2


def test_denominator_honesty_counting_formula():
    """Counting rules: N of M needs covered, and UNDER_RESEARCH slots never enter M."""
    scheme_id = "scheme-mukhyamantri-vayoshri"
    # Vayoshri has 4 SOURCE_VERIFIED mandatory slots + 1 UNDER_RESEARCH conditional slot
    for prof in ({}, {"is_divyang": False}, {"is_divyang": True}):
        summary = evaluate_slots_for_citizen(scheme_id, citizen_profile=prof, uploaded_docs=[])
        assert summary.total_applicable_needs_m == 4
        assert summary.unconfirmed_requirements_count == 1
        dis_eval = next(e for e in summary.evaluations if e.slot.slot_id == "SLOT-VAYO-DISABILITY")
        assert dis_eval.state == SlotState.REQUIREMENT_UNCONFIRMED

    # Verify three-valued conditional logic when a CONDITIONAL slot is SOURCE_VERIFIED
    confirmed_cond_slot = RequirementSlot(
        slot_id="SLOT-TEST-COND",
        scheme_id="test-scheme",
        requirement_version="1.0.0",
        need_label={"en": "Cond", "mr": "अट", "hi": "शर्त"},
        kind=RequirementKind.CONDITIONAL,
        applicability_condition={"is_divyang": True},
        accepted=[AcceptedDocType("DOC-DISABILITY-CERT")],
        trust_tier=RequirementTrustTier.SOURCE_VERIFIED,
        source_type="GOVERNMENT_RESOLUTION",
        source_reference="GR-TEST",
    )
    sum_unk = evaluate_slots_for_citizen("test-scheme", citizen_profile={}, slots_override=[confirmed_cond_slot])
    assert sum_unk.total_applicable_needs_m == 0
    assert sum_unk.unknown_conditional_count == 1

    sum_false = evaluate_slots_for_citizen("test-scheme", citizen_profile={"is_divyang": False}, slots_override=[confirmed_cond_slot])
    assert sum_false.total_applicable_needs_m == 0
    assert sum_false.evaluations[0].state == SlotState.NOT_APPLICABLE

    sum_true = evaluate_slots_for_citizen("test-scheme", citizen_profile={"is_divyang": True}, slots_override=[confirmed_cond_slot])
    assert sum_true.total_applicable_needs_m == 1
    assert sum_true.evaluations[0].state == SlotState.NOT_STARTED

    assert sum_true.get_headline_text("Test", lang="en") == "To apply for Test you need 1 papers. You have 0."


def test_non_pilot_scheme_fallback_unconfirmed():
    """Non-pilot scheme returns unconfirmed requirement without fabricating fake checklist (Law L1 & L12)."""
    fake_scheme_id = "scheme-random-non-pilot-999"
    summary = evaluate_slots_for_citizen(fake_scheme_id, citizen_profile={}, uploaded_docs=[])

    assert summary.total_applicable_needs_m == 0
    assert summary.unconfirmed_requirements_count == 1
    assert len(summary.evaluations) == 1
    eval_item = summary.evaluations[0]
    assert eval_item.state == SlotState.REQUIREMENT_UNCONFIRMED
    assert eval_item.slot.trust_tier == RequirementTrustTier.UNKNOWN
    assert "aaplesarkar" in eval_item.slot.source_reference
    assert "0 papers" not in summary.get_headline_text("Test Scheme", lang="en")
    assert "awaiting official confirmation" in summary.get_headline_text("Test Scheme", lang="en").lower()
    assert "पडताळणी प्रक्रियेत आहे" in summary.get_headline_text("चाचणी योजना", lang="mr")
    assert "सत्यापन प्रक्रिया में है" in summary.get_headline_text("परीक्षण योजना", lang="hi")


def test_map_persisted_doc_to_dv_record_deterministic_and_honest():
    """Valid types map deterministically; unknown/uncertain/quality-failed never falsely satisfy slots."""
    income_rec = {
        "document_id": "doc_inc_1",
        "document_type": "income_certificate",
        "status": "active",
        "version": 1,
        "filename": "income.pdf",
        "source_file_sha256": "abc123",
        "extracted": {"document_type": "income_certificate", "annual_family_income": 85000, "confidence": 0.92},
    }
    mapped_inc = map_persisted_doc_to_dv_record(income_rec)
    assert mapped_inc["doc_id"] == "doc_inc_1"
    assert mapped_inc["doctype_id"] == "DOC-INCOME-CERT"
    assert mapped_inc["mapping_status"] == "MAPPED"
    assert mapped_inc["doc_status"] == "RECEIVED"

    dis_rec = {
        "document_id": "doc_dis_1",
        "document_type": "disability_certificate",
        "status": "active",
        "extracted": {"document_type": "disability_certificate"},
    }
    mapped_dis = map_persisted_doc_to_dv_record(dis_rec)
    assert mapped_dis["doctype_id"] == "DOC-DISABILITY-CERT"

    unknown_rec = {
        "document_id": "doc_unk_1",
        "document_type": "unknown",
        "status": "active",
        "extracted": {"document_type": "other"},
    }
    mapped_unk = map_persisted_doc_to_dv_record(unknown_rec)
    assert mapped_unk["doctype_id"] is None
    assert mapped_unk["mapping_status"] == "UNMAPPED_UNCERTAIN"
    assert mapped_unk["doc_status"] == "UNSURE"

    blurry_rec = {
        "document_id": "doc_blur_1",
        "document_type": "ration_card",
        "status": "active",
        "extracted": {"document_type": "ration_card", "processing_method": "QUALITY_FAILURE"},
    }
    mapped_blur = map_persisted_doc_to_dv_record(blurry_rec)
    assert mapped_blur["doctype_id"] == "DOC-RATION-CARD"
    assert mapped_blur["mapping_status"] == "QUALITY_NEEDS_FIXING"
    assert mapped_blur["doc_status"] == "NEEDS_FIXING"

    uncertain_rec = {
        "document_id": "doc_ocr_1",
        "document_type": "bank_passbook",
        "status": "active",
        "extracted": {"document_type": "bank_passbook", "ocr_uncertainty": True},
    }
    mapped_ocr = map_persisted_doc_to_dv_record(uncertain_rec)
    assert mapped_ocr["doctype_id"] == "DOC-BANK-PASSBOOK"
    assert mapped_ocr["doc_status"] == "UNSURE"


def test_extract_slot_relevant_profile_preserves_none():
    """Missing has_disability stays omitted/UNKNOWN and is never converted to False."""
    p_none = CitizenProfile(age=68, district="Pune")
    assert extract_slot_relevant_profile(p_none) == {}

    p_true = CitizenProfile(age=68, district="Pune", has_disability=True)
    assert extract_slot_relevant_profile(p_true) == {"is_divyang": True}

    p_false = CitizenProfile(age=68, district="Pune", has_disability=False)
    assert extract_slot_relevant_profile(p_false) == {"is_divyang": False}


def test_quality_and_ocr_uncertain_docs_do_not_satisfy_slots():
    """Documents with QUALITY_FAILURE or ocr_uncertainty stay pending and never count in satisfied N."""
    scheme_id = "scheme-mukhyamantri-vayoshri"
    docs = [
        {"doc_id": "doc_q", "doctype_id": "DOC-BANK-PASSBOOK", "doc_status": "NEEDS_FIXING"},
        {"doc_id": "doc_u", "doctype_id": "DOC-INCOME-CERT", "doc_status": "UNSURE"},
    ]
    summary = evaluate_slots_for_citizen(scheme_id, citizen_profile={"is_divyang": None}, uploaded_docs=docs)
    assert summary.total_applicable_needs_m == 4
    assert summary.satisfied_needs_n == 0
    assert summary.unconfirmed_requirements_count == 1

    by_slot = {e.slot.slot_id: e for e in summary.evaluations}
    assert by_slot["SLOT-VAYO-BANK"].state == SlotState.NEEDS_FIXING
    assert by_slot["SLOT-VAYO-BANK"].pending_doc_id == "doc_q"
    assert by_slot["SLOT-VAYO-INCOME"].state == SlotState.UNSURE
    assert by_slot["SLOT-VAYO-INCOME"].pending_doc_id == "doc_u"
    assert by_slot["SLOT-VAYO-DISABILITY"].state == SlotState.REQUIREMENT_UNCONFIRMED
