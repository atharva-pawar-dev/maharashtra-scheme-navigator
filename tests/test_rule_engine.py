from __future__ import annotations

import pytest

from scheme_navigator.domain.models import CitizenProfile, EligibilityStatus, RuleNode, Scheme
from scheme_navigator.services.catalog import SchemeCatalog
from scheme_navigator.services.rule_engine import evaluate_node, evaluate_scheme


def test_missing_field_is_unknown_not_false():
    rule = RuleNode.model_validate({"op": "lte", "field": "annual_family_income", "value": 250000})
    result = evaluate_node(rule, CitizenProfile())
    assert result.value is None
    assert result.missing_fields == ("annual_family_income",)


def test_conjunction_with_unknown_evaluates_unknown_not_false():
    """Canary 2 verification: Under Kleene logic, TRUE and UNKNOWN in conjunction must evaluate to UNKNOWN (None), never FALSE."""
    rule = RuleNode.model_validate({
        "op": "all",
        "children": [
            {"op": "eq", "field": "resident_state", "value": "maharashtra"},
            {"op": "lte", "field": "annual_family_income", "value": 250000},
        ],
    })
    result = evaluate_node(rule, CitizenProfile(resident_state="maharashtra"))
    assert result.value is None
    assert result.missing_fields == ("annual_family_income",)


def test_all_short_circuits_false_even_when_another_field_missing():
    rule = RuleNode.model_validate({"op": "all", "children": [
        {"op": "eq", "field": "resident_state", "value": "maharashtra"},
        {"op": "lte", "field": "annual_family_income", "value": 250000},
    ]})
    result = evaluate_node(rule, CitizenProfile(resident_state="gujarat"))
    assert result.value is False


def test_catalog_fixtures_have_hash_valid_sources():
    catalog = SchemeCatalog.from_json()
    assert len(catalog.all()) >= 2
    for scheme in catalog.all():
        assert scheme.sources
        assert len(scheme.sources[0].evidence_sha256) == 64


def test_active_rule_requires_audit_trail():
    base = {
        "scheme_id": "test-scheme", "name": "Test Scheme", "department": "Test Department",
        "summary": "A valid summary of at least ten characters.",
        "eligibility_rule": {"op": "eq", "field": "bpl", "value": True},
        "sources": [SchemeCatalog.from_json().all()[0].sources[0].model_dump(mode="json")],
        "rule_status": "active",
    }
    with pytest.raises(ValueError, match="approved_by"):
        Scheme.model_validate(base)


def _make_attested_test_scheme(tmp_path, monkeypatch, approval_reference: str) -> Scheme:
    from datetime import UTC, date, datetime
    from hashlib import sha256

    import scheme_navigator.governance.attestation_store as att_mod
    from scheme_navigator.domain.evidence import (
        OfficialSourceType,
        RuleEvidence,
        RuleVerificationStatus,
    )
    from scheme_navigator.governance.attestation_store import (
        AttestationStore,
        compute_scheme_rule_set_hash,
    )
    from scheme_navigator.security.auth import session_manager
    from scheme_navigator.security.models import UserRole

    base = next(s for s in SchemeCatalog.from_json().all() if s.scheme_id == "demo-majhi-ladki-bahin")
    cond_ids = []

    def _assign_ids(node: RuleNode) -> RuleNode:
        if node.children:
            return node.model_copy(update={"children": [_assign_ids(ch) for ch in node.children]})
        cid = node.condition_id or f"c_eval_{len(cond_ids)}_{node.field}"
        cond_ids.append(cid)
        return node.model_copy(update={"condition_id": cid})

    rule_with_ids = _assign_ids(base.eligibility_rule)
    quote = "Statutory rule excerpt for isolated evaluator test fixture."
    q_hash = sha256(quote.encode("utf-8")).hexdigest()
    evs = [
        RuleEvidence(
            condition_id=cid,
            source_title="Test Statutory GR",
            official_reference=approval_reference,
            official_source_url="https://wcd.maharashtra.gov.in/test-gr.pdf",
            source_type=OfficialSourceType.GOVERNMENT_RESOLUTION,
            publication_date=date(2024, 6, 28),
            effective_from=date(2024, 7, 1),
            verbatim_excerpt=quote,
            excerpt_language="en",
            source_document_sha256=q_hash,
            verification_status=RuleVerificationStatus.LEGAL_APPROVED,
            verified_by="Advocate R. Deshmukh",
            verification_timestamp=datetime(2024, 7, 1, 10, 0, tzinfo=UTC),
        )
        for cid in cond_ids
    ]
    scheme = base.model_copy(
        update={
            "scheme_id": "test-rule-eval-ladki-fixture",
            "eligibility_rule": rule_with_ids,
            "rule_status": "active",
            "approved_by": "Under Secretary WCD",
            "approval_reference": approval_reference,
            "last_verified_at": datetime(2024, 7, 1, 10, 0, tzinfo=UTC),
            "publication_authorized": True,
            "evidence": evs,
        }
    )
    isolated_store = AttestationStore(db_path=str(tmp_path / f"att_{approval_reference}.sqlite3"))
    monkeypatch.setattr(att_mod, "attestation_store", isolated_store)
    rev_session, _ = session_manager.create_session(role=UserRole.LEGAL_REVIEWER, user_id="SYNTHETIC-TEST-REVIEWER")
    isolated_store.record_completeness_attestation(
        session=rev_session,
        scheme_id=scheme.scheme_id,
        scheme_version=scheme.rule_version,
        source_hashes=[s.evidence_sha256 for s in scheme.sources],
        rule_set_hash=compute_scheme_rule_set_hash(scheme),
        exclusion_pass_reference=f"EXCLUSION-PASS-{approval_reference}",
        scope="Isolated evaluator test attestation",
        is_fixture=True,
    )
    return scheme


def test_approved_rule_decision_uses_deterministic_rules(tmp_path, monkeypatch):
    scheme = _make_attested_test_scheme(tmp_path, monkeypatch, "TEST-APPROVAL-001")

    profile = CitizenProfile(
        age_years=25,
        gender="female",
        resident_state="Maharashtra",
        annual_family_income=200000,
        aadhaar_linked_bank_account=True,
    )

    result = evaluate_scheme(scheme, profile)

    assert result.status == EligibilityStatus.ELIGIBLE


def test_missing_field_results_in_needs_information(tmp_path, monkeypatch):
    scheme = _make_attested_test_scheme(tmp_path, monkeypatch, "TEST-APPROVAL-002")

    result = evaluate_scheme(
        scheme,
        CitizenProfile(gender="female", resident_state="Maharashtra"),
    )

    assert result.status == EligibilityStatus.NEEDS_INFORMATION
    assert "age" in result.missing_fields
    assert "annual_family_income" in result.missing_fields


def test_rule_schema_rejects_unapproved_fields():
    with pytest.raises(ValueError, match="Unsupported profile field"):
        RuleNode.model_validate({"op": "eq", "field": "model_dump", "value": "x"})

def test_demo_fixtures_cannot_claim_confirmed_eligibility():
    catalog = SchemeCatalog.from_json()

    profile = CitizenProfile(
        age_years=25,
        gender="female",
        resident_state="Maharashtra",
        annual_family_income=200000,
        aadhaar_linked_bank_account=True,
        bpl=True,
        receiving_other_pension=False,
    )

    demo_scheme_ids = [
        "demo-majhi-ladki-bahin",
        "demo-indira-gandhi-old-age-pension",
    ]

    for scheme_id in demo_scheme_ids:
        scheme = catalog.get(scheme_id)
        assert scheme is not None

        result = evaluate_scheme(scheme, profile)

        assert result.status == EligibilityStatus.NEEDS_REVIEW
        assert "demo fixture" in result.reason.lower()

def test_condition_breakdown_identifies_matched_failed_and_unknown(tmp_path, monkeypatch):
    scheme = _make_attested_test_scheme(tmp_path, monkeypatch, "TEST-APPROVAL-003")

    profile = CitizenProfile(
        age_years=25,
        gender="female",
        resident_state="Maharashtra",
        annual_family_income=300000,
    )

    result = evaluate_scheme(scheme, profile)

    assert result.status == EligibilityStatus.INELIGIBLE

    assert any(
        "gender" in item for item in result.matched_conditions
    )

    assert any(
        "annual_family_income" in item for item in result.failed_conditions
    )

    assert any(
        "aadhaar_linked_bank_account" in item
        for item in result.unknown_conditions
    )

def test_any_passes_when_one_alternative_matches():
    rule = RuleNode.model_validate({
        "op": "any",
        "children": [
            {"op": "eq", "field": "gender", "value": "female"},
            {"op": "eq", "field": "bpl", "value": True},
        ],
    })

    result = evaluate_node(
        rule,
        CitizenProfile(gender="male", bpl=True),
    )

    assert result.value is True

def test_not_reverses_a_condition():
    rule = RuleNode.model_validate({
        "op": "not",
        "children": [
            {"op": "eq", "field": "receiving_other_pension", "value": True},
        ],
    })

    result = evaluate_node(
        rule,
        CitizenProfile(receiving_other_pension=False),
    )

    assert result.value is True

def test_not_does_not_convert_missing_information_to_true():
    rule = RuleNode.model_validate({
        "op": "not",
        "children": [
            {"op": "eq", "field": "bpl", "value": True},
        ],
    })

    result = evaluate_node(rule, CitizenProfile())

    assert result.value is None
    assert result.missing_fields == ("bpl",)

def test_condition_tree_preserves_any_group_result():
    scheme = SchemeCatalog.from_json().all()[0]

    scheme = scheme.model_copy(update={
        "eligibility_rule": RuleNode.model_validate({
            "op": "any",
            "children": [
                {"op": "eq", "field": "gender", "value": "female"},
                {"op": "eq", "field": "bpl", "value": True},
            ],
        }),
        "approved_by": "Test Approval Authority",
        "approval_reference": "TEST-APPROVAL-004",
    })

    result = evaluate_scheme(
        scheme,
        CitizenProfile(gender="male", bpl=True),
    )

    tree = result.condition_tree

    assert tree is not None
    assert tree.operator == "any"
    assert tree.result == "matched"
    assert tree.children[0].result == "failed"
    assert tree.children[1].result == "matched"

def test_condition_tree_preserves_not_group_result():
    scheme = SchemeCatalog.from_json().all()[0]

    scheme = scheme.model_copy(update={
        "eligibility_rule": RuleNode.model_validate({
            "op": "not",
            "children": [
                {
                    "op": "eq",
                    "field": "receiving_other_pension",
                    "value": True,
                },
            ],
        }),
        "approved_by": "Test Approval Authority",
        "approval_reference": "TEST-APPROVAL-005",
    })

    result = evaluate_scheme(
        scheme,
        CitizenProfile(receiving_other_pension=False),
    )

    tree = result.condition_tree

    assert tree is not None
    assert tree.operator == "not"
    assert tree.result == "matched"
    assert tree.children[0].result == "failed"