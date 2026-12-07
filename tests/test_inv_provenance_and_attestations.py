"""Step 4 Invariant Proof Suite: Provenance, Attestations, AST Timestamp Guards, Quarantine Migration & Two-Axis Gate."""

from __future__ import annotations

import ast
import hashlib
import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from scheme_navigator.core.db import POSTGRES_ROLLBACK_DDL
from scheme_navigator.core.migrations import INGESTION_MIGRATIONS, apply_migrations
from scheme_navigator.domain.evidence import (
    OfficialSourceType,
    RuleEvidence,
    RuleVerificationStatus,
)
from scheme_navigator.domain.models import (
    CitizenProfile,
    EligibilityStatus,
    RuleNode,
    Scheme,
    SourceReference,
)
from scheme_navigator.governance.attestation_store import AttestationStore
from scheme_navigator.governance.models import CompletenessAttestation, RuleApprovalRecord
from scheme_navigator.security.models import UserRole
from scheme_navigator.services.catalog import canonical_catalog
from scheme_navigator.services.rule_engine import (
    check_production_eligibility_gate,
    evaluate_node,
    evaluate_scheme,
)
from scheme_navigator.source_registry.models import CanonicalSchemeRecord

PROVENANCE_MODEL_FILES = [
    Path("src/scheme_navigator/domain/evidence.py"),
    Path("src/scheme_navigator/domain/models.py"),
    Path("src/scheme_navigator/governance/models.py"),
    Path("src/scheme_navigator/source_registry/models.py"),
]

TIMESTAMP_FIELDS_FORBIDDEN_DEFAULT_FACTORY = {
    "verification_timestamp",
    "reviewed_at",
    "attested_at",
    "last_verified_at",
    "last_source_verification_date",
}


def test_ast_no_synthetic_timestamp_default_factory_on_provenance_models():
    """AST guard: provenance/governance timestamp fields must not auto-populate via datetime.now default_factory."""
    repo_root = Path(__file__).resolve().parent.parent
    for rel_path in PROVENANCE_MODEL_FILES:
        src = (repo_root / rel_path).read_text(encoding="utf-8")
        tree = ast.parse(src, filename=str(rel_path))
        for node in ast.walk(tree):
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                fname = node.target.id
                if fname in TIMESTAMP_FIELDS_FORBIDDEN_DEFAULT_FACTORY and node.value is not None:
                    dump = ast.dump(node.value)
                    assert "default_factory" not in dump, f"{rel_path}:{fname} uses forbidden default_factory"
                    assert "now" not in dump.lower(), f"{rel_path}:{fname} synthesizes current timestamp"


def _sample_quote_and_hash(text: str = "Official statutory eligibility clause excerpt from GR.") -> tuple[str, str]:
    return text, hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_inv_01_02_reject_principal_secretary_and_placeholder_gr_and_empty_sha():
    """I1/I2: Synthesized approvers, placeholder GRs, and empty-input SHA-256 are rejected."""
    quote, qhash = _sample_quote_and_hash()
    empty_sha = hashlib.sha256(b"").hexdigest()

    with pytest.raises(ValueError):
        RuleEvidence(
            condition_id="c_age",
            source_title="Official GR",
            official_reference="GR-2024-" + "APPROVED",
            official_source_url="https://wcd.maharashtra.gov.in/gr.pdf",
            source_type=OfficialSourceType.GOVERNMENT_RESOLUTION,
            publication_date=date(2024, 6, 28),
            effective_from=date(2024, 7, 1),
            verbatim_excerpt=quote,
            excerpt_language="en",
            source_document_sha256=qhash,
            verification_status=RuleVerificationStatus.LEGAL_APPROVED,
            verified_by="Legal Counsel",
            verification_timestamp=datetime(2024, 7, 1, tzinfo=UTC),
        )

    with pytest.raises(ValueError):
        RuleEvidence(
            condition_id="c_age",
            source_title="Official GR",
            official_reference="WCD-2024-01",
            official_source_url="https://wcd.maharashtra.gov.in/gr.pdf",
            source_type=OfficialSourceType.GOVERNMENT_RESOLUTION,
            publication_date=date(2024, 6, 28),
            effective_from=date(2024, 7, 1),
            verbatim_excerpt=quote,
            excerpt_language="en",
            source_document_sha256=qhash,
            verification_status=RuleVerificationStatus.LEGAL_APPROVED,
            verified_by="Principal Secretary, " + "Government of Maharashtra",
            verification_timestamp=datetime(2024, 7, 1, tzinfo=UTC),
        )

    with pytest.raises(ValueError):
        RuleEvidence(
            condition_id="c_age",
            source_title="Official GR",
            official_reference="WCD-2024-01",
            official_source_url="https://wcd.maharashtra.gov.in/gr.pdf",
            source_type=OfficialSourceType.GOVERNMENT_RESOLUTION,
            publication_date=date(2024, 6, 28),
            effective_from=date(2024, 7, 1),
            verbatim_excerpt=quote,
            excerpt_language="en",
            source_document_sha256=empty_sha,
            verification_status=RuleVerificationStatus.EXTRACTED_UNVERIFIED,
        )


def test_inv_03_source_reference_and_canonical_record_fail_closed_defaults():
    """I3: CanonicalSchemeRecord defaults are UNKNOWN/DISCOVERED; empty SHA-256 rejected."""
    rec = CanonicalSchemeRecord(
        canonical_scheme_id="scheme-test-1",
        official_scheme_name="Test Canonical Scheme",
        responsible_department="Social Justice Department",
    )
    assert str(rec.publication_status) in {"DISCOVERED", "REVIEW_REQUIRED", "UNKNOWN"}
    assert rec.publication_status != "PUBLISHED"
    assert rec.application_window_status == "UNKNOWN"
    assert rec.last_source_verification_date is None

    empty_sha = hashlib.sha256(b"").hexdigest()
    with pytest.raises(ValueError):
        SourceReference(
            source_name="Official Document",
            source_url="https://sjsa.maharashtra.gov.in/doc.pdf",
            source_kind="official_portal",
            retrieved_at=datetime(2026, 11, 18, tzinfo=UTC),
            evidence_excerpt="Valid excerpt with placeholder hash.",
            evidence_sha256=empty_sha,
        )


def test_inv_04_canonical_catalog_has_zero_runtime_fabricated_approvals():
    """I4/I1: Runtime canonical_catalog never emits Principal Secretary or pre-authorized schemes."""
    schemes = canonical_catalog.all()
    assert len(schemes) >= 80
    for s in schemes:
        assert s.publication_authorized is False
        assert s.rule_status == "draft"
        assert s.approved_by != ("Principal Secretary, " + "Government of Maharashtra")
        assert s.application_window_status != "APPLICATION_WINDOW_OPEN"


def test_inv_05_06_governance_models_reject_dyn_id_and_prod_rejects_fixture(tmp_path: Path, monkeypatch):
    """I5/I6: CompletenessAttestation forbids dynamic prefix and prod/staging rejects SYNTHEIC-* fixtures."""
    _, qhash = _sample_quote_and_hash()
    dyn_id = "attest_" + "dyn_scheme_x"
    with pytest.raises(ValueError):
        CompletenessAttestation(
            attestation_id=dyn_id,
            scheme_id="scheme-x",
            scheme_version="2.0.0",
            source_hashes=[qhash],
            rule_set_hash="a" * 32,
            exclusion_pass_reference="EX-1",
            attested_by="SYNTHETIC-REVIEWER",
            reviewer_role=UserRole.LEGAL_REVIEWER,
            attested_at=datetime(2026, 12, 1, tzinfo=UTC),
            scope="Test",
        )

    from scheme_navigator.core.config import settings
    from scheme_navigator.security.auth import session_manager

    store = AttestationStore(db_path=str(tmp_path / "prod_att.sqlite3"))
    rev_session, _ = session_manager.create_session(role=UserRole.LEGAL_REVIEWER, user_id="SYNTHETIC-TEST-REVIEWER")
    monkeypatch.setattr(settings, "app_env", "production")
    with pytest.raises(PermissionError):
        store.record_completeness_attestation(
            session=rev_session,
            scheme_id="scheme-x",
            scheme_version="2.0.0",
            source_hashes=[qhash],
            rule_set_hash="a" * 32,
            exclusion_pass_reference="EX-1",
            scope="Should fail in production",
            is_fixture=True,
        )


def test_inv_07_rule_approval_requires_explicit_timestamp():
    """Governance approval record must not synthesize timestamps and rejects empty SHA."""
    empty_sha = hashlib.sha256(b"").hexdigest()
    with pytest.raises(ValueError):
        RuleApprovalRecord(
            approval_id="apr-1",
            scheme_id="scheme-x",
            rule_id="c_age",
            rule_version="2.0.0",
            stage="LEGAL_REVIEW",
            review_subtype="STATUTORY",
            status="APPROVED",
            reviewer_id="reviewer-1",
            reviewer_role=UserRole.LEGAL_REVIEWER,
            reviewed_at=None,
            source_hash="b" * 64,
            notes="Missing timestamp",
        )
    with pytest.raises(ValueError):
        RuleApprovalRecord(
            approval_id="apr-2",
            scheme_id="scheme-x",
            rule_id="c_age",
            rule_version="2.0.0",
            stage="LEGAL_REVIEW",
            review_subtype="STATUTORY",
            status="DRAFT",
            reviewer_id="reviewer-1",
            reviewer_role=UserRole.LEGAL_REVIEWER,
            reviewed_at=datetime(2026, 12, 1, tzinfo=UTC),
            source_hash=empty_sha,
            notes="Empty sha",
        )


def test_inv_08_two_axis_fail_closed_gate_and_condition_breakdown():
    """I4 Two-Axis Gate: Unattested rules NEVER yield ELIGIBLE or INELIGIBLE, preserving breakdown."""
    quote, qhash = _sample_quote_and_hash()
    src = SourceReference(
        source_name="Official GR",
        source_url="https://sjsa.maharashtra.gov.in/gr.pdf",
        source_kind="government_resolution",
        retrieved_at=datetime(2026, 11, 18, tzinfo=UTC),
        evidence_excerpt=quote,
        evidence_sha256=qhash,
    )
    rule = RuleNode.model_validate({
        "op": "all",
        "children": [
            {"op": "gte", "field": "age", "value": 21, "condition_id": "c_age"},
            {"op": "eq", "field": "resident_state", "value": "maharashtra", "condition_id": "c_state"},
        ],
    })
    unattested = Scheme(
        scheme_id="maha-two-axis-test",
        name="Two Axis Test",
        department="Social Justice",
        summary="Valid scheme summary for two-axis test.",
        eligibility_rule=rule,
        sources=[src],
        rule_status="draft",
        publication_authorized=False,
        jurisdiction_scope="MUNICIPAL_CORPORATION",
        included_local_bodies=["mc-pune"],
    )

    # Matching profile -> NEEDS_REVIEW
    res_match = evaluate_scheme(unattested, CitizenProfile(age_years=30, resident_state="maharashtra", municipal_corporation="mc-pune"))
    assert res_match.status == EligibilityStatus.NEEDS_REVIEW
    assert len(res_match.matched_conditions) == 2

    # Failing hard condition + mismatched geography -> STILL NEEDS_REVIEW (not INELIGIBLE!), breakdown preserved
    res_fail = evaluate_scheme(unattested, CitizenProfile(age_years=16, resident_state="maharashtra", municipal_corporation="mc-nagpur"))
    assert res_fail.status == EligibilityStatus.NEEDS_REVIEW
    assert any("Geographically inapplicable" in f for f in res_fail.failed_conditions)
    assert len(res_fail.matched_conditions) >= 1


def test_inv_09_kleene_three_valued_logic_properties():
    """Property check: Kleene 3-valued truth table and missing_fields propagation."""
    rule_and = RuleNode.model_validate({
        "op": "all",
        "children": [
            {"op": "eq", "field": "resident_state", "value": "maharashtra"},
            {"op": "lte", "field": "annual_family_income", "value": 250000},
        ],
    })
    assert evaluate_node(rule_and, CitizenProfile(resident_state="maharashtra")).value is None
    assert evaluate_node(rule_and, CitizenProfile(resident_state="gujarat")).value is False
    assert evaluate_node(rule_and, CitizenProfile(resident_state="maharashtra", annual_family_income=100000)).value is True


def test_inv_10_forward_quarantine_migration_and_immutability_trigger(tmp_path: Path):
    """Quarantine v3 migration moves legacy seeded rows irreversibly & triggers block tampering."""
    from scheme_navigator.security.auth import session_manager

    db_file = tmp_path / "quarantine_test.sqlite3"
    # Clean store creation initializes v1-equivalent attestation tables & triggers
    AttestationStore(db_path=str(db_file))
    apply_migrations(db_file, INGESTION_MIGRATIONS[:2])

    # Simulate legacy seeded governance_board row from pre-fix DB
    conn = sqlite3.connect(str(db_file))
    conn.execute(
        """
        INSERT INTO scheme_completeness_attestations (
            attestation_id, scheme_id, scheme_version, source_hashes_json,
            rule_set_hash, exclusion_pass_reference, document_requirement_graph_version,
            attested_by, reviewer_role, attested_at, scope,
            mandatory_conditions_confirmed, exclusions_confirmed,
            alternative_tracks_confirmed, benefit_limitations_confirmed,
            explicit_limitations_json, is_valid, is_fixture
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "attest_seed_1",
            "candidate-majhi-ladki-bahin",
            "2.0.0",
            '["aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"]',
            "b" * 32,
            "EX-SEED",
            "1.0.0",
            "legal_reviewer_governance_board",
            "legal_reviewer",
            "2026-11-18T00:00:00Z",
            "Legacy seeded board approval",
            1,
            1,
            1,
            1,
            "[]",
            1,
            0,
        ),
    )
    conn.commit()
    conn.close()

    apply_migrations(db_file, INGESTION_MIGRATIONS)

    conn = sqlite3.connect(str(db_file))
    active_count = conn.execute("SELECT COUNT(*) FROM scheme_completeness_attestations").fetchone()[0]
    quarantined_count = conn.execute("SELECT COUNT(*) FROM quarantined_legacy_attestations").fetchone()[0]
    assert active_count == 0
    assert quarantined_count == 1
    conn.close()

    # Rollback DDL must NOT drop or restore quarantined rows
    assert "quarantined_legacy_attestations" not in POSTGRES_ROLLBACK_DDL

    # Now record a real human attestation and confirm UPDATE trigger blocks tampering
    store = AttestationStore(db_path=str(db_file))
    rev_session, _ = session_manager.create_session(role=UserRole.LEGAL_REVIEWER, user_id="adv_real_reviewer")
    att = store.record_completeness_attestation(
        session=rev_session,
        scheme_id="candidate-sanjay-gandhi-niradhar-anudan",
        scheme_version="2.0.0",
        source_hashes=["0c98518ea91d34bccaefaec49c1479f54b891490eba09adb27dcf0420f54a7f3"],
        rule_set_hash="c" * 32,
        exclusion_pass_reference="EX-REAL-1",
        scope="Test immutability trigger",
    )
    conn = sqlite3.connect(str(db_file))
    with pytest.raises(sqlite3.DatabaseError):
        conn.execute(
            "UPDATE scheme_completeness_attestations SET attested_by = 'tampered' WHERE attestation_id = ?",
            (att.attestation_id,),
        )
    conn.close()


def test_gate_returns_false_without_persisted_attestation():
    """Sanity check: check_production_eligibility_gate returns False for unattested canonical scheme."""
    scheme = canonical_catalog.get("candidate-majhi-ladki-bahin")
    assert scheme is not None
    ok, _ = check_production_eligibility_gate(scheme)
    assert ok is False
