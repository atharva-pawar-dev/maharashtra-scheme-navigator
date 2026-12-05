"""PostgreSQL connectivity, DDL parity, storage lifecycle, and live DB verification tests."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scheme_navigator.api.main import app, settings
from scheme_navigator.core.db import (
    POSTGRES_CANONICAL_DDL,
    POSTGRES_ROLLBACK_DDL,
    check_database_health,
    is_postgres_url,
    resolve_database_target,
    translate_sqlite_sql_to_postgres,
)
from scheme_navigator.security.storage import LocalStorageService, StorageValidationError

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_sqlite_sql_translation_preserves_quoted_literals_and_upserts():
    sql = "INSERT OR REPLACE INTO citizen_profiles (session_id, profile_json) VALUES (?, ?)"
    translated = translate_sqlite_sql_to_postgres(sql)
    assert "ON CONFLICT (session_id) DO UPDATE SET profile_json = EXCLUDED.profile_json" in translated
    assert translated.count("%s") == 2

    literal_sql = "SELECT * FROM citizen_profiles WHERE profile_json LIKE '%what?%' AND session_id = ?"
    translated_lit = translate_sqlite_sql_to_postgres(literal_sql)
    assert "'%what?%'" in translated_lit
    assert "AND session_id = %s" in translated_lit


def test_resolve_database_target_priority():
    assert is_postgres_url("postgresql://user:pass@localhost:5432/db") is True
    assert is_postgres_url("sqlite:///tmp/test.db") is False

    # Explicit db_path always wins (preserves isolated test fixtures)
    use_pg, target = resolve_database_target(
        db_path="data/test.sqlite3",
        database_url="postgresql://user:pass@localhost:5432/msn",
        default_sqlite_path="data/citizen_profiles.sqlite3",
    )
    assert use_pg is False
    assert target.endswith("test.sqlite3")

    # Postgres URL wins when db_path is None
    use_pg, target = resolve_database_target(
        db_path=None,
        database_url="postgresql://user:pass@localhost:5432/msn",
        default_sqlite_path="data/citizen_profiles.sqlite3",
    )
    assert use_pg is True
    assert target == "postgresql://user:pass@localhost:5432/msn"


def test_postgres_canonical_ddl_and_docs_parity():
    required_runtime_tables = [
        "schema_migrations",
        "interview_sessions",
        "interview_checkpoints",
        "interview_checkpoint_blobs",
        "interview_checkpoint_writes",
        "document_reviews",
        "document_review_events",
        "source_snapshots",
        "document_changes",
        "review_queue",
        "citizen_profiles",
        "interview_runs",
        "citizen_progress",
        "citizen_scheme_documents",
        "citizen_scheme_audit_history",
        "scheme_completeness_attestations",
        "scheme_rule_approvals",
    ]
    schema_doc = (REPO_ROOT / "docs" / "production" / "postgres_schema.sql").read_text(encoding="utf-8")
    for tbl in required_runtime_tables:
        assert f"CREATE TABLE IF NOT EXISTS {tbl}" in POSTGRES_CANONICAL_DDL
        assert f"CREATE TABLE IF NOT EXISTS {tbl}" in schema_doc
        assert f"DROP TABLE IF EXISTS {tbl}" in POSTGRES_ROLLBACK_DDL


def test_readyz_fails_closed_when_postgres_unreachable(monkeypatch):
    monkeypatch.setattr(settings, "database_url", "postgresql://msn:bad@127.0.0.1:59999/unreachable")
    client = TestClient(app)
    resp = client.get("/readyz")
    assert resp.status_code == 503
    data = resp.json()
    assert data["status"] == "degraded"
    assert data["database_ready"] is False
    assert data["database_backend"] == "postgresql"


def test_local_storage_lifecycle_and_path_traversal_guard(tmp_path):
    storage = LocalStorageService(root_dir=tmp_path)
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"

    storage.put_object("citizens", "session-1/active.pdf", pdf_bytes)
    storage.put_object("citizens", "session-1/orphan.pdf", pdf_bytes)
    listed = storage.list_objects("citizens", prefix="session-1/")
    keys = {item["key"] for item in listed}
    assert keys == {"session-1/active.pdf", "session-1/orphan.pdf"}

    # Orphan cleanup removes only unreferenced files
    deleted_orphans = storage.delete_orphaned_objects("citizens", {"session-1/active.pdf"})
    assert deleted_orphans == 1
    assert storage.object_exists("citizens", "session-1/active.pdf") is True
    assert storage.object_exists("citizens", "session-1/orphan.pdf") is False

    # Expiry cleanup removes files older than max_age_hours
    meta_file = tmp_path / "citizens" / "session-1" / "active.pdf.meta.json"
    old_ts = (datetime.now(UTC) - timedelta(hours=30)).isoformat()
    import json

    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    meta["stored_at"] = old_ts
    meta_file.write_text(json.dumps(meta), encoding="utf-8")

    purge_res = storage.purge_expired_objects("citizens", max_age_hours=24)
    assert purge_res == {"checked": 1, "deleted": 1}
    assert storage.object_exists("citizens", "session-1/active.pdf") is False

    with pytest.raises(StorageValidationError):
        storage.put_object("citizens", "../escape.pdf", pdf_bytes)


@pytest.mark.skipif(
    not is_postgres_url(os.getenv("TEST_POSTGRES_URL")),
    reason="Live PostgreSQL daemon (TEST_POSTGRES_URL) not available in this environment",
)
def test_live_postgres_end_to_end_stores_immutability_and_migration(tmp_path, monkeypatch):
    pg_url = os.environ["TEST_POSTGRES_URL"]
    monkeypatch.setenv("DATABASE_URL", pg_url)

    import psycopg

    from scheme_navigator.agents.interview_store import InterviewSessionStore
    from scheme_navigator.core.citizen_store import CitizenProfileStore
    from scheme_navigator.core.db import PostgresConnectionAdapter, ensure_postgres_schema
    from scheme_navigator.documents.review_store import DocumentReviewStore
    from scheme_navigator.governance.attestation_store import AttestationStore
    from scheme_navigator.ingestion.store import IngestionStore
    from scripts.migrate_sqlite_to_postgres import migrate_sqlite_to_postgres

    ensure_postgres_schema(pg_url, force=True)
    health = check_database_health(pg_url)
    assert health["healthy"] is True
    assert health["backend"] == "postgresql"

    # 1. Exercise CitizenProfileStore across restart
    c_store1 = CitizenProfileStore(db_path=None)
    c_store1.upsert_profile("pg-sess-1", {"age": 28, "state": "Maharashtra"}, {"age": "citizen"})
    doc_v1 = c_store1.record_scheme_document(
        session_id="pg-sess-1",
        scheme_id="scheme-ladki-bahin",
        document_type="aadhaar_card",
        filename="aadhaar.pdf",
        source_file_sha256="abc123",
        extracted={"holder_name": "Asha"},
        findings=[],
    )
    c_store1.append_scheme_audit_history(
        session_id="pg-sess-1",
        scheme_id="scheme-ladki-bahin",
        readiness_percentage=50,
        audit_summary="First upload",
        report={"readiness": 50},
    )

    c_store2 = CitizenProfileStore(db_path=None)
    loaded = c_store2.get_profile("pg-sess-1")
    assert loaded is not None
    assert loaded["profile"]["age"] == 28

    # Verify PostgreSQL immutability trigger rejects tampering
    with pytest.raises(psycopg.Error):
        with PostgresConnectionAdapter(pg_url) as conn:
            conn.execute(
                "UPDATE citizen_scheme_documents SET source_file_sha256 = 'tampered' WHERE document_id = ?",
                (doc_v1["document_id"],),
            )

    # 2. Exercise InterviewSessionStore + Checkpointer on Postgres
    i_store = InterviewSessionStore(db_path=None, database_url=pg_url)
    i_store.create_session("pg-thread-1")
    assert i_store.is_active("pg-thread-1") is True
    assert i_store.touch_session("pg-thread-1") is True
    assert i_store.delete_session("pg-thread-1") is True

    # 3. Exercise DocumentReviewStore, IngestionStore, AttestationStore instantiation
    _ = DocumentReviewStore(db_path=None)
    _ = IngestionStore(db_path=None)
    _ = AttestationStore(db_path=None)

    # 4. Exercise SQLite -> Postgres migration from a temporary SQLite store + rollback
    sq_store = CitizenProfileStore(db_path=tmp_path / "citizen_profiles.sqlite3")
    sq_store.upsert_profile("migrated-sess-1", {"age": 42}, {"age": "citizen"})
    mig_res = migrate_sqlite_to_postgres(tmp_path, pg_url)
    assert mig_res["status"] == "migrated"
    assert mig_res["migrated_rows"]["citizen_profiles"] >= 1
