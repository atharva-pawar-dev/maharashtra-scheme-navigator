"""Unified SQLite and PostgreSQL database connectivity, schema parity, and health utilities."""

from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger("scheme_navigator.db")

_INSERT_OR_REPLACE_RE = re.compile(
    r"INSERT\s+OR\s+REPLACE\s+INTO\s+([a-zA-Z0-9_]+)\s*\(([^)]+)\)\s*VALUES\s*\(([^)]+)\)",
    re.IGNORECASE | re.DOTALL,
)

# Primary keys for tables where stores use INSERT OR REPLACE
_TABLE_PK_MAP: dict[str, tuple[str, ...]] = {
    "interview_sessions": ("thread_id",),
    "citizen_profiles": ("session_id",),
    "interview_runs": ("thread_id",),
    "citizen_progress": ("session_id",),
    "citizen_scheme_documents": ("document_id",),
    "citizen_scheme_audit_history": ("audit_id",),
    "document_reviews": ("review_id",),
    "source_snapshots": ("snapshot_id",),
    "review_queue": ("item_id",),
    "scheme_completeness_attestations": ("attestation_id",),
    "scheme_rule_approvals": ("approval_id",),
    "schema_migrations": ("version",),
}

POSTGRES_CANONICAL_DDL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    applied_at TEXT NOT NULL,
    checksum TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS interview_sessions (
    thread_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    last_activity_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pg_interview_sessions_expiry ON interview_sessions(expires_at);

CREATE TABLE IF NOT EXISTS interview_checkpoints (
    thread_id TEXT NOT NULL,
    checkpoint_ns TEXT NOT NULL DEFAULT '',
    checkpoint_id TEXT NOT NULL,
    parent_checkpoint_id TEXT,
    type TEXT NOT NULL,
    checkpoint_b64 TEXT NOT NULL,
    metadata_b64 TEXT NOT NULL,
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)
);

CREATE TABLE IF NOT EXISTS interview_checkpoint_blobs (
    thread_id TEXT NOT NULL,
    checkpoint_ns TEXT NOT NULL DEFAULT '',
    channel TEXT NOT NULL,
    version TEXT NOT NULL,
    type TEXT NOT NULL,
    blob_b64 TEXT NOT NULL,
    PRIMARY KEY (thread_id, checkpoint_ns, channel, version)
);

CREATE TABLE IF NOT EXISTS interview_checkpoint_writes (
    thread_id TEXT NOT NULL,
    checkpoint_ns TEXT NOT NULL DEFAULT '',
    checkpoint_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    idx INTEGER NOT NULL,
    channel TEXT NOT NULL,
    type TEXT NOT NULL,
    value_b64 TEXT NOT NULL,
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id, task_id, idx)
);

CREATE TABLE IF NOT EXISTS document_reviews (
    review_id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    is_pdf INTEGER NOT NULL DEFAULT 0,
    source_file_sha256 TEXT NOT NULL,
    target_financial_year TEXT NOT NULL,
    original_documents_json TEXT NOT NULL DEFAULT '[]',
    current_documents_json TEXT NOT NULL DEFAULT '[]',
    original_page_extractions_json TEXT NOT NULL DEFAULT '[]',
    current_page_extractions_json TEXT NOT NULL DEFAULT '[]',
    original_document_groups_json TEXT NOT NULL DEFAULT '[]',
    current_document_groups_json TEXT NOT NULL DEFAULT '[]',
    original_audit_json TEXT NOT NULL DEFAULT '{}',
    current_audit_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_pg_document_reviews_expiry ON document_reviews(expires_at);
CREATE INDEX IF NOT EXISTS idx_pg_document_reviews_status ON document_reviews(status);
CREATE INDEX IF NOT EXISTS idx_pg_document_reviews_sha ON document_reviews(source_file_sha256);

CREATE TABLE IF NOT EXISTS document_review_events (
    event_id SERIAL PRIMARY KEY,
    review_id TEXT NOT NULL REFERENCES document_reviews(review_id) ON DELETE CASCADE,
    action TEXT NOT NULL,
    reviewer_id TEXT NOT NULL,
    document_id TEXT,
    field_name TEXT,
    original_value_json TEXT,
    previous_value_json TEXT,
    new_value_json TEXT,
    note TEXT NOT NULL DEFAULT '',
    page_numbers_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pg_review_events_review ON document_review_events(review_id, event_id);

CREATE TABLE IF NOT EXISTS source_snapshots (
    snapshot_id TEXT PRIMARY KEY,
    source_url TEXT NOT NULL,
    final_url TEXT NOT NULL,
    source_kind TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    byte_size BIGINT NOT NULL,
    retrieved_at TEXT NOT NULL,
    publication_date TEXT,
    official_reference TEXT,
    title TEXT NOT NULL,
    extracted_text TEXT NOT NULL,
    is_aggregator INTEGER NOT NULL DEFAULT 0,
    etag TEXT,
    last_modified TEXT,
    notes TEXT
);
CREATE INDEX IF NOT EXISTS idx_pg_snapshots_url ON source_snapshots(source_url);
CREATE INDEX IF NOT EXISTS idx_pg_snapshots_sha256 ON source_snapshots(sha256);

CREATE TABLE IF NOT EXISTS document_changes (
    change_id TEXT PRIMARY KEY,
    source_url TEXT NOT NULL,
    previous_sha256 TEXT NOT NULL,
    new_sha256 TEXT NOT NULL,
    detected_at TEXT NOT NULL,
    previous_snapshot_id TEXT NOT NULL,
    new_snapshot_id TEXT NOT NULL,
    change_type TEXT NOT NULL,
    summary TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pg_changes_url ON document_changes(source_url);

CREATE TABLE IF NOT EXISTS review_queue (
    item_id TEXT PRIMARY KEY,
    source_url TEXT NOT NULL,
    source_title TEXT NOT NULL,
    source_kind TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    retrieved_at TEXT NOT NULL,
    review_status TEXT NOT NULL,
    extracted_data_json TEXT NOT NULL DEFAULT '{}',
    reviewer_id TEXT,
    review_notes TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pg_review_status ON review_queue(review_status);

CREATE TABLE IF NOT EXISTS citizen_profiles (
    session_id TEXT PRIMARY KEY,
    profile_json TEXT NOT NULL DEFAULT '{}',
    provenance_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    local_government_type TEXT,
    municipal_corporation TEXT,
    municipal_council TEXT,
    nagar_panchayat TEXT,
    gram_panchayat TEXT,
    ward TEXT,
    locality TEXT,
    residence_years INTEGER,
    pin_code TEXT
);

CREATE TABLE IF NOT EXISTS interview_runs (
    thread_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    scheme_id TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    state_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'DISCOVERY',
    target_scheme_id TEXT,
    catalogue_version TEXT NOT NULL DEFAULT '2026.11',
    rule_version TEXT NOT NULL DEFAULT '1.0.0',
    language TEXT NOT NULL DEFAULT 'en',
    completed_at TEXT,
    results_json TEXT,
    target_jurisdiction_id TEXT
);
CREATE INDEX IF NOT EXISTS idx_pg_interview_runs_session ON interview_runs(session_id);

CREATE TABLE IF NOT EXISTS citizen_progress (
    session_id TEXT PRIMARY KEY,
    active_scheme_id TEXT,
    active_scheme_version TEXT,
    paused_schemes_json TEXT NOT NULL DEFAULT '{}',
    dismissed_schemes_json TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS citizen_scheme_documents (
    document_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    scheme_id TEXT NOT NULL,
    document_type TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'active',
    source_file_sha256 TEXT NOT NULL,
    filename TEXT NOT NULL,
    extracted_json TEXT NOT NULL DEFAULT '{}',
    findings_json TEXT NOT NULL DEFAULT '[]',
    superseded_by TEXT,
    replacement_reason TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pg_scheme_docs_session_scheme ON citizen_scheme_documents(session_id, scheme_id, status);

CREATE TABLE IF NOT EXISTS citizen_scheme_audit_history (
    audit_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    scheme_id TEXT NOT NULL,
    readiness_percentage INTEGER NOT NULL DEFAULT 0,
    audit_summary TEXT NOT NULL DEFAULT '',
    report_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pg_audit_history_session_scheme ON citizen_scheme_audit_history(session_id, scheme_id);

CREATE TABLE IF NOT EXISTS scheme_completeness_attestations (
    attestation_id TEXT PRIMARY KEY,
    scheme_id TEXT NOT NULL,
    scheme_version TEXT NOT NULL,
    source_hashes_json TEXT NOT NULL,
    rule_set_hash TEXT NOT NULL,
    exclusion_pass_reference TEXT NOT NULL,
    document_requirement_graph_version TEXT NOT NULL,
    attested_by TEXT NOT NULL,
    reviewer_role TEXT NOT NULL,
    attested_at TEXT NOT NULL,
    scope TEXT NOT NULL,
    mandatory_conditions_confirmed INTEGER NOT NULL,
    exclusions_confirmed INTEGER NOT NULL,
    alternative_tracks_confirmed INTEGER NOT NULL,
    benefit_limitations_confirmed INTEGER NOT NULL,
    explicit_limitations_json TEXT NOT NULL,
    is_valid INTEGER NOT NULL,
    is_fixture INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_pg_attestations_scheme_hash ON scheme_completeness_attestations(scheme_id, rule_set_hash, is_valid);

CREATE TABLE IF NOT EXISTS scheme_rule_approvals (
    approval_id TEXT PRIMARY KEY,
    scheme_id TEXT NOT NULL,
    rule_id TEXT NOT NULL,
    rule_version TEXT NOT NULL,
    stage TEXT NOT NULL,
    review_subtype TEXT NOT NULL,
    reviewer_id TEXT NOT NULL,
    reviewer_role TEXT NOT NULL,
    reviewed_at TEXT NOT NULL,
    status TEXT NOT NULL,
    source_hash TEXT NOT NULL,
    notes TEXT NOT NULL,
    numeric_double_confirmed INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pg_rule_approvals_scheme ON scheme_rule_approvals(scheme_id, rule_id);

CREATE TABLE IF NOT EXISTS quarantined_legacy_attestations (
    attestation_id TEXT PRIMARY KEY,
    scheme_id TEXT NOT NULL,
    attested_by TEXT NOT NULL,
    quarantined_at TEXT NOT NULL,
    quarantine_reason TEXT NOT NULL,
    original_row_json TEXT NOT NULL
);
"""

POSTGRES_IMMUTABILITY_FUNCTIONS = [
    """
    CREATE OR REPLACE FUNCTION fn_guard_citizen_scheme_documents_update()
    RETURNS TRIGGER AS $$
    BEGIN
        IF OLD.source_file_sha256 IS DISTINCT FROM NEW.source_file_sha256
           OR OLD.extracted_json IS DISTINCT FROM NEW.extracted_json
           OR OLD.findings_json IS DISTINCT FROM NEW.findings_json
           OR OLD.filename IS DISTINCT FROM NEW.filename
           OR OLD.version IS DISTINCT FROM NEW.version
           OR OLD.created_at IS DISTINCT FROM NEW.created_at THEN
            RAISE EXCEPTION 'Illegal modification: document audit content, hashes, version, and created_at are immutable';
        END IF;
        IF OLD.status = 'superseded' AND NEW.status IS DISTINCT FROM 'superseded' THEN
            RAISE EXCEPTION 'Illegal modification: superseded audit document record cannot be reactivated';
        END IF;
        RETURN NEW;
    END;
    $$ LANGUAGE plpgsql
    """,
    "DROP TRIGGER IF EXISTS trg_guard_citizen_scheme_documents_update ON citizen_scheme_documents",
    """
    CREATE TRIGGER trg_guard_citizen_scheme_documents_update
    BEFORE UPDATE ON citizen_scheme_documents
    FOR EACH ROW EXECUTE FUNCTION fn_guard_citizen_scheme_documents_update()
    """,
    """
    CREATE OR REPLACE FUNCTION fn_guard_citizen_scheme_audit_history_update()
    RETURNS TRIGGER AS $$
    BEGIN
        RAISE EXCEPTION 'Illegal modification: citizen_scheme_audit_history records are strictly append-only';
    END;
    $$ LANGUAGE plpgsql
    """,
    "DROP TRIGGER IF EXISTS trg_guard_citizen_scheme_audit_history_update ON citizen_scheme_audit_history",
    """
    CREATE TRIGGER trg_guard_citizen_scheme_audit_history_update
    BEFORE UPDATE ON citizen_scheme_audit_history
    FOR EACH ROW EXECUTE FUNCTION fn_guard_citizen_scheme_audit_history_update()
    """,
    """
    CREATE OR REPLACE FUNCTION fn_guard_scheme_completeness_attestations_update()
    RETURNS TRIGGER AS $$
    BEGIN
        IF OLD.attestation_id IS DISTINCT FROM NEW.attestation_id
           OR OLD.scheme_id IS DISTINCT FROM NEW.scheme_id
           OR OLD.rule_set_hash IS DISTINCT FROM NEW.rule_set_hash
           OR OLD.source_hashes_json IS DISTINCT FROM NEW.source_hashes_json
           OR OLD.attested_by IS DISTINCT FROM NEW.attested_by
           OR OLD.attested_at IS DISTINCT FROM NEW.attested_at THEN
            RAISE EXCEPTION 'Illegal modification: attestation identity, hashes, reviewer, and attested_at are immutable';
        END IF;
        IF OLD.is_valid = 0 AND NEW.is_valid = 1 THEN
            RAISE EXCEPTION 'Illegal modification: revoked completeness attestation cannot be reactivated';
        END IF;
        RETURN NEW;
    END;
    $$ LANGUAGE plpgsql
    """,
    "DROP TRIGGER IF EXISTS trg_guard_scheme_completeness_attestations_update ON scheme_completeness_attestations",
    """
    CREATE TRIGGER trg_guard_scheme_completeness_attestations_update
    BEFORE UPDATE ON scheme_completeness_attestations
    FOR EACH ROW EXECUTE FUNCTION fn_guard_scheme_completeness_attestations_update()
    """,
]

POSTGRES_ROLLBACK_DDL = """
DROP TRIGGER IF EXISTS trg_guard_scheme_completeness_attestations_update ON scheme_completeness_attestations;
DROP TRIGGER IF EXISTS trg_guard_citizen_scheme_audit_history_update ON citizen_scheme_audit_history;
DROP TRIGGER IF EXISTS trg_guard_citizen_scheme_documents_update ON citizen_scheme_documents;
DROP FUNCTION IF EXISTS fn_guard_scheme_completeness_attestations_update();
DROP FUNCTION IF EXISTS fn_guard_citizen_scheme_audit_history_update();
DROP FUNCTION IF EXISTS fn_guard_citizen_scheme_documents_update();
DROP TABLE IF EXISTS scheme_rule_approvals;
DROP TABLE IF EXISTS scheme_completeness_attestations;
DROP TABLE IF EXISTS citizen_scheme_audit_history;
DROP TABLE IF EXISTS citizen_scheme_documents;
DROP TABLE IF EXISTS citizen_progress;
DROP TABLE IF EXISTS interview_runs;
DROP TABLE IF EXISTS citizen_profiles;
DROP TABLE IF EXISTS review_queue;
DROP TABLE IF EXISTS document_changes;
DROP TABLE IF EXISTS source_snapshots;
DROP TABLE IF EXISTS document_review_events;
DROP TABLE IF EXISTS document_reviews;
DROP TABLE IF EXISTS interview_checkpoint_writes;
DROP TABLE IF EXISTS interview_checkpoint_blobs;
DROP TABLE IF EXISTS interview_checkpoints;
DROP TABLE IF EXISTS interview_sessions;
DROP TABLE IF EXISTS schema_migrations;
"""


def is_postgres_url(value: str | None) -> bool:
    if not value:
        return False
    low = value.strip().lower()
    return low.startswith("postgresql://") or low.startswith("postgres://")


def resolve_database_target(
    *,
    db_path: Path | str | None = None,
    database_url: str | None = None,
    default_sqlite_path: Path | str,
) -> tuple[bool, str]:
    """Decide whether a store runs on PostgreSQL or SQLite."""
    if db_path is not None:
        return False, str(Path(db_path).expanduser().resolve())
    effective_url = database_url or os.getenv("DATABASE_URL")
    if is_postgres_url(effective_url):
        assert effective_url is not None
        return True, effective_url.strip()
    return False, str(Path(default_sqlite_path).expanduser().resolve())


def translate_sqlite_sql_to_postgres(sql: str) -> str:
    """Translate portable SQLite query syntax (INSERT OR REPLACE, ?) into PostgreSQL SQL."""
    text = sql.strip()
    match = _INSERT_OR_REPLACE_RE.search(text)
    if match:
        table = match.group(1)
        cols = [c.strip() for c in match.group(2).split(",")]
        vals_raw = match.group(3).strip()
        pks = _TABLE_PK_MAP.get(table, (cols[0],))
        non_pk_cols = [c for c in cols if c not in pks]
        if non_pk_cols:
            set_clause = ", ".join(f"{col} = EXCLUDED.{col}" for col in non_pk_cols)
            conflict_action = f"ON CONFLICT ({', '.join(pks)}) DO UPDATE SET {set_clause}"
        else:
            conflict_action = f"ON CONFLICT ({', '.join(pks)}) DO NOTHING"
        text = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({vals_raw}) {conflict_action}"

    # Replace '?' bind parameters cleanly outside single-quoted literals
    out: list[str] = []
    in_quote = False
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "'":
            out.append(ch)
            if in_quote and i + 1 < len(text) and text[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            in_quote = not in_quote
        elif ch == "?" and not in_quote:
            out.append("%s")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


class _NormalizedPgRow(dict):
    """Row mapping compatible with sqlite3.Row indexing & .keys(), keeping ISO/JSON strings normalized."""

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, int):
            val = list(self.values())[key]
            if isinstance(val, datetime):
                return val.isoformat()
            return val
        val = super().__getitem__(key)
        if isinstance(val, datetime):
            return val.isoformat()
        if isinstance(val, (dict, list)) and isinstance(key, str) and key.endswith("_json"):
            return json.dumps(val, ensure_ascii=False)
        return val


class _PostgresCursorAdapter:
    def __init__(self, cur: Any) -> None:
        self._cur = cur

    @property
    def rowcount(self) -> int:
        return int(self._cur.rowcount) if self._cur.rowcount is not None else 0

    @property
    def lastrowid(self) -> Any:
        return getattr(self._cur, "lastrowid", None)

    def fetchone(self) -> _NormalizedPgRow | None:
        row = self._cur.fetchone()
        if row is None:
            return None
        return _NormalizedPgRow(row)

    def fetchall(self) -> list[_NormalizedPgRow]:
        return [_NormalizedPgRow(r) for r in self._cur.fetchall()]


class PostgresConnectionAdapter:
    """Thin DB-API 2 connection adapter around psycopg matching sqlite3.Connection usage in stores."""

    def __init__(self, dsn: str, timeout: float = 15.0) -> None:
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as exc:
            raise RuntimeError(
                "psycopg is required when DATABASE_URL points to PostgreSQL. "
                "Install it with: pip install 'psycopg[binary]>=3.2'"
            ) from exc

        self._conn = psycopg.connect(
            dsn,
            connect_timeout=int(max(1, timeout)),
            row_factory=dict_row,
        )

    def __enter__(self) -> PostgresConnectionAdapter:
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        try:
            if exc_type is not None:
                self._conn.rollback()
            else:
                self._conn.commit()
        finally:
            self._conn.close()

    def execute(self, sql: str, params: tuple[Any, ...] | list[Any] | None = None) -> _PostgresCursorAdapter:
        stripped = sql.strip()
        upper = stripped.upper()
        if upper.startswith("PRAGMA") or upper in {"BEGIN IMMEDIATE", "BEGIN IMMEDIATE TRANSACTION", "BEGIN"}:
            cur = self._conn.cursor()
            cur.execute("SELECT 1")
            return _PostgresCursorAdapter(cur)
        pg_sql = translate_sqlite_sql_to_postgres(stripped)
        cur = self._conn.cursor()
        cur.execute(pg_sql, tuple(params) if params is not None else None)
        return _PostgresCursorAdapter(cur)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()


_INITIALIZED_PG_DSNS: set[str] = set()


def ensure_postgres_schema(dsn: str, force: bool = False) -> None:
    """Idempotently initialize all PostgreSQL canonical tables and immutability triggers."""
    if not force and dsn in _INITIALIZED_PG_DSNS:
        return
    with PostgresConnectionAdapter(dsn) as conn:
        for stmt in POSTGRES_CANONICAL_DDL.split(";"):
            stmt_clean = stmt.strip()
            if stmt_clean:
                conn.execute(stmt_clean)
        for fn_stmt in POSTGRES_IMMUTABILITY_FUNCTIONS:
            fn_clean = fn_stmt.strip()
            if fn_clean:
                conn.execute(fn_clean)
    _INITIALIZED_PG_DSNS.add(dsn)


def check_database_health(database_url: str | None = None) -> dict[str, Any]:
    """Verify live database connectivity and basic integrity."""
    eff_url = database_url if database_url is not None else os.getenv("DATABASE_URL")
    if is_postgres_url(eff_url):
        assert eff_url is not None
        try:
            with PostgresConnectionAdapter(eff_url, timeout=3.0) as conn:
                row = conn.execute("SELECT 1 AS ok").fetchone()
                ok = bool(row and row.get("ok") == 1)
            return {"backend": "postgresql", "healthy": ok, "error": None}
        except Exception as exc:
            logger.warning("postgres_health_check_failed: %s", exc)
            return {"backend": "postgresql", "healthy": False, "error": str(exc)}

    # Local SQLite health check
    default_db = Path(__file__).resolve().parents[3] / "data" / "citizen_profiles.sqlite3"
    try:
        default_db.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(str(default_db), timeout=3.0) as conn:
            res = conn.execute("SELECT 1").fetchone()
            ok = bool(res and res[0] == 1)
        return {"backend": "sqlite", "healthy": ok, "error": None}
    except Exception as exc:
        logger.warning("sqlite_health_check_failed: %s", exc)
        return {"backend": "sqlite", "healthy": False, "error": str(exc)}
