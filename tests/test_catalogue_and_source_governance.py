"""Phase 3 Catalogue & Source Governance Tests (MSN-PUBLIC-RELEASE-MASTER-001).

Verifies:
1. Canonical catalogue SHA-256 baseline invariance and registry disposition integrity.
2. SC-G2 alias resolution and fail-closed DOCUMENT_REQUIREMENTS_NOT_VERIFIED for unverified schemes.
3. Source freshness auditing (> 90 days) and attributed SourceLifecycleMonitor change resolution.
4. Rule-threshold mutation / effective-date expiry invalidating prior completeness attestations.
5. IngestionStore snapshot SHA-256 change detection and attributed human review queue.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from scheme_navigator.api.main import app, canonical_catalog, source_registry
from scheme_navigator.domain.evidence import RuleEvidence, RuleVerificationStatus
from scheme_navigator.domain.models import (
    CitizenProfile,
    EligibilityStatus,
    RuleNode,
    Scheme,
    SourceReference,
)
from scheme_navigator.governance.attestation_store import (
    AttestationStore,
    compute_scheme_rule_set_hash,
)
from scheme_navigator.ingestion.models import (
    IngestedSnapshot,
    IngestionReviewItem,
    IngestionReviewStatus,
    IngestionSourceKind,
)
from scheme_navigator.ingestion.store import IngestionStore
from scheme_navigator.security.auth import UserRole
from scheme_navigator.security.models import UserSession
from scheme_navigator.services.document_prep import get_scheme_document_requirements
from scheme_navigator.services.rule_engine import (
    check_production_eligibility_gate,
    evaluate_scheme,
)
from scheme_navigator.source_registry.lifecycle_monitor import SourceLifecycleMonitor

REPO_ROOT = Path(__file__).resolve().parents[1]
EXPECTED_CATALOGUE_LF_SHA256 = "b1a9d64303213df304dbc372ce401aedacc6887e2992e895954d84ba8ea2208b"


def test_canonical_catalogue_baseline_and_registry_invariance():
    cat_bytes = (REPO_ROOT / "data" / "catalogue" / "schemes.json").read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(cat_bytes).hexdigest() == EXPECTED_CATALOGUE_LF_SHA256

    canonical = source_registry.list_canonical_schemes()
    demo_count = sum(1 for c in canonical if c.public_status_category == "DEMO_FIXTURE")
    active_count = len(canonical) - demo_count
    assert active_count == 87
    assert demo_count == 2
    assert len(canonical_catalog.all()) >= 88


def test_sc_g2_candidate_doc_requirements_fail_closed_when_unverified():
    client = TestClient(app)

    # Known mapped candidate resolves real sourced specification
    mapped = get_scheme_document_requirements("candidate-pmay-gramin")
    assert mapped is not None
    assert mapped["verification_status"] == "VERIFIED"

    # Truly unverified candidate must NEVER fabricate VERIFIED or Departmental Guidelines
    resp = client.get("/canonical-schemes/candidate-mslsa-free-legal-aid/documents")
    assert resp.status_code == 200
    body = resp.json()
    assert body["verification_status"] == "DOCUMENT_REQUIREMENTS_NOT_VERIFIED"
    assert body["source_reference"] == "DOCUMENT_REQUIREMENTS_NOT_VERIFIED"
    assert body["mandatory_count"] == 0
    assert all(r["subject_role"] == "unknown" for r in body["requirements"])


def test_source_freshness_monitor_and_attributed_change_resolution():
    monitor = SourceLifecycleMonitor(source_registry)
    now = datetime(2026, 12, 5, tzinfo=UTC)
    fresh_excerpt = "Fresh GR excerpt."
    stale_excerpt = "Stale GR excerpt."
    ref_fresh = SourceReference(
        source_name="Official GR",
        source_url="https://mahadbt.maharashtra.gov.in/gr.pdf",
        source_kind="government_resolution",
        retrieved_at=now - timedelta(days=15),
        evidence_excerpt=fresh_excerpt,
        evidence_sha256=hashlib.sha256(fresh_excerpt.encode()).hexdigest(),
    )
    ref_stale = SourceReference(
        source_name="Old GR",
        source_url="https://mahadbt.maharashtra.gov.in/old.pdf",
        source_kind="government_resolution",
        retrieved_at=now - timedelta(days=120),
        evidence_excerpt=stale_excerpt,
        evidence_sha256=hashlib.sha256(stale_excerpt.encode()).hexdigest(),
    )
    schemes = [
        Scheme(
            scheme_id="fresh-scheme",
            name="Fresh Scheme",
            department="Social Justice",
            summary="Recently verified.",
            last_verified_at=now - timedelta(days=15),
            sources=[ref_fresh],
            eligibility_rule=RuleNode(op="gte", field="age", value=18, condition_id="c1"),
        ),
        Scheme(
            scheme_id="stale-scheme",
            name="Stale Scheme",
            department="Revenue",
            summary="Old citation.",
            last_verified_at=now - timedelta(days=120),
            rule_status="draft",
            sources=[ref_stale],
            eligibility_rule=RuleNode(op="gte", field="age", value=18, condition_id="c1"),
        ),
    ]
    report = monitor.audit_catalogue_freshness(schemes, as_of=now, threshold_days=90)
    assert "fresh-scheme" in report["fresh_scheme_ids"]
    assert "stale-scheme" in report["stale_scheme_ids"]
    assert "stale-scheme" in report["unverified_scheme_ids"]

    chg = monitor.record_change(
        source_id="SRC-MAHA-01",
        change_type="AMENDMENT",
        summary="Updated income ceiling in official GR amendment",
        previous_hash="a" * 64,
        current_hash="b" * 64,
        affected_scheme_ids=["fresh-scheme"],
    )
    monitor.suspend_scheme("fresh-scheme", "Pending GR amendment review")
    assert monitor.is_suspended("fresh-scheme") is True

    resolved = monitor.resolve_change(
        chg.change_id,
        reviewer_id="legal_reviewer_01",
        approved=True,
        notes="Verified updated threshold against signed GR.",
    )
    assert resolved.is_reviewed is True
    assert resolved.reviewer_id == "legal_reviewer_01"
    assert monitor.is_suspended("fresh-scheme") is False


def test_rule_threshold_mutation_and_expiry_invalidate_attestation(tmp_path):
    store = AttestationStore(db_path=tmp_path / "attest.sqlite3")
    excerpt = "Annual income <= INR 2,50,000 per GR 2024."
    src_sha = hashlib.sha256(excerpt.encode()).hexdigest()

    base_scheme = Scheme(
        scheme_id="test-rule-change-scheme",
        name="Rule Change Test Scheme",
        department="Social Justice",
        summary="Threshold change invalidation test.",
        rule_status="active",
        publication_authorized=True,
        approved_by="Legal Reviewer",
        approval_reference="REV-2026-01",
        last_verified_at=datetime.now(UTC),
        sources=[
            SourceReference(
                source_name="Official GR",
                source_url="https://socialjustice.maharashtra.gov.in/gr.pdf",
                source_kind="government_resolution",
                retrieved_at=datetime.now(UTC),
                evidence_excerpt=excerpt,
                evidence_sha256=src_sha,
            )
        ],
        evidence=[
            RuleEvidence(
                condition_id="c_age",
                source_title="Official GR",
                official_reference="GR-2024-SJ-01",
                official_source_url="https://socialjustice.maharashtra.gov.in/gr.pdf",
                effective_from=date(2024, 1, 1),
                effective_until=date(2027, 12, 31),
                verbatim_excerpt="Minimum age 18 per GR 2024",
                source_document_sha256=src_sha,
                verification_status=RuleVerificationStatus.LEGAL_APPROVED,
                verified_by="Legal Reviewer",
                verification_timestamp=datetime.now(UTC),
            ),
            RuleEvidence(
                condition_id="c_inc",
                source_title="Official GR",
                official_reference="GR-2024-SJ-01",
                official_source_url="https://socialjustice.maharashtra.gov.in/gr.pdf",
                effective_from=date(2024, 1, 1),
                effective_until=date(2026, 6, 30),
                verbatim_excerpt="Annual income <= 250000 per GR 2024",
                source_document_sha256=src_sha,
                verification_status=RuleVerificationStatus.LEGAL_APPROVED,
                verified_by="Legal Reviewer",
                verification_timestamp=datetime.now(UTC),
            ),
        ],
        eligibility_rule=RuleNode(
            op="all",
            children=[
                RuleNode(op="gte", field="age", value=18, condition_id="c_age"),
                RuleNode(op="lte", field="annual_family_income", value=250000, condition_id="c_inc"),
            ],
        ),
    )

    old_hash = compute_scheme_rule_set_hash(base_scheme)
    now_utc = datetime.now(UTC)
    session = UserSession(
        session_id="s_rev",
        user_id="rev_01",
        role=UserRole.LEGAL_REVIEWER,
        created_at=now_utc,
        expires_at=now_utc + timedelta(hours=1),
    )
    store.record_completeness_attestation(
        session=session,
        scheme_id=base_scheme.scheme_id,
        scheme_version="2.0.0",
        source_hashes=[src_sha],
        rule_set_hash=old_hash,
        exclusion_pass_reference="EXCL-TEST-01",
    )
    assert store.get_valid_attestation(base_scheme.scheme_id, old_hash) is not None

    # Outdated effective_until window fails closed in production gate
    gate_expired, msg_expired = check_production_eligibility_gate(base_scheme, evaluation_date=date(2026, 12, 5))
    assert gate_expired is False
    assert "expired on" in msg_expired.lower()

    # Mutating rule threshold changes hash -> old attestation no longer valid
    mutated_scheme = base_scheme.model_copy(
        update={
            "eligibility_rule": RuleNode(
                op="all",
                children=[
                    RuleNode(op="gte", field="age", value=18, condition_id="c_age"),
                    RuleNode(op="lte", field="annual_family_income", value=300000, condition_id="c_inc"),
                ],
            )
        }
    )
    new_hash = compute_scheme_rule_set_hash(mutated_scheme)
    assert new_hash != old_hash
    assert store.get_valid_attestation(mutated_scheme.scheme_id, new_hash) is None

    # Unattested candidate scheme also fails closed to NEEDS_REVIEW rather than ELIGIBLE
    res = evaluate_scheme(
        mutated_scheme.model_copy(update={"rule_status": "draft"}),
        CitizenProfile(age_years=25, annual_family_income=100000),
        reference_date=date(2026, 5, 1),
    )
    assert res.status != EligibilityStatus.ELIGIBLE


def test_ingestion_store_change_detection_and_review_attribution(tmp_path):
    store = IngestionStore(db_path=tmp_path / "ingest.sqlite3")
    snap1 = IngestedSnapshot(
        snapshot_id="snap_gr_0001",
        source_url="https://mahadbt.maharashtra.gov.in/gr1.pdf",
        final_url="https://mahadbt.maharashtra.gov.in/gr1.pdf",
        source_kind=IngestionSourceKind.GOVERNMENT_RESOLUTION,
        sha256="1" * 64,
        byte_size=1024,
        retrieved_at=datetime.now(UTC).isoformat(),
        title="GR Version 1",
        extracted_text="Income <= 250000",
    )
    snap2 = IngestedSnapshot(
        snapshot_id="snap_gr_0002",
        source_url="https://mahadbt.maharashtra.gov.in/gr1.pdf",
        final_url="https://mahadbt.maharashtra.gov.in/gr1.pdf",
        source_kind=IngestionSourceKind.GOVERNMENT_RESOLUTION,
        sha256="2" * 64,
        byte_size=1080,
        retrieved_at=datetime.now(UTC).isoformat(),
        title="GR Version 2",
        extracted_text="Income <= 300000",
    )
    _, ev1 = store.save_snapshot(snap1)
    assert ev1 is None
    _, ev2 = store.save_snapshot(snap2)
    assert ev2 is not None
    assert ev2.previous_sha256 == "1" * 64
    assert ev2.new_sha256 == "2" * 64

    item = IngestionReviewItem(
        item_id="rev_gr_0002",
        source_url=snap2.source_url,
        source_title=snap2.title,
        source_kind=snap2.source_kind,
        sha256=snap2.sha256,
        retrieved_at=snap2.retrieved_at,
        extracted_scheme_data={"scheme_id": "test-scheme", "income_limit": 300000},
        created_at=datetime.now(UTC).isoformat(),
        updated_at=datetime.now(UTC).isoformat(),
    )
    store.enqueue_for_review(item)
    ok = store.update_review_status(
        item.item_id,
        status=IngestionReviewStatus.READY_FOR_LEGAL_GATE,
        reviewer_id="analyst_maharashtra_01",
        notes="Verified amendment text matches cached snapshot.",
    )
    assert ok is True
    updated = store.get_review_item(item.item_id)
    assert updated is not None
    assert updated.reviewer_id == "analyst_maharashtra_01"
    assert updated.review_status == IngestionReviewStatus.READY_FOR_LEGAL_GATE
