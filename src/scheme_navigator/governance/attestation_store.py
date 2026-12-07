"""SQLite-backed Completeness Attestation & Rule Approval Store.

Enforces:
- Invariant I-04: Only approved rules and completeness-attested schemes produce definitive eligibility.
- Invariant I-05: Humans approve; agents do not approve themselves. Reviewer identity derived
  strictly from authenticated server-side principal.
- Invariant I-06: Completeness attestation is separate from rule approval and binds to rule hashes.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from scheme_navigator.core.db import (
    PostgresConnectionAdapter,
    ensure_postgres_schema,
    resolve_database_target,
)
from scheme_navigator.domain.models import RuleNode, Scheme
from scheme_navigator.governance.models import (
    CompletenessAttestation,
)
from scheme_navigator.security.models import UserRole, UserSession


def _serialize_rule_tree(node: RuleNode) -> dict[str, Any]:
    """Deterministically serialize a RuleNode tree for hashing."""
    d: dict[str, Any] = {"op": node.op}
    if node.field:
        d["field"] = node.field
    if node.value is not None:
        d["value"] = node.value
    if node.condition_id:
        d["condition_id"] = node.condition_id
    if node.children:
        d["children"] = [_serialize_rule_tree(c) for c in node.children]
    return d


def compute_scheme_rule_set_hash(scheme: Scheme) -> str:
    """Compute a deterministic cryptographic hash of the scheme's rule tree."""
    rule_dict = _serialize_rule_tree(scheme.eligibility_rule)
    canonical_repr = json.dumps(rule_dict, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical_repr.encode("utf-8")).hexdigest()


class AttestationStore:
    """Thread-safe persistence engine for completeness attestations and rule approvals."""

    def __init__(self, db_path: Path | str | None = None, *, database_url: str | None = None) -> None:
        if db_path is None:
            env_p = os.getenv("ATTESTATION_DB_PATH") or os.getenv("INGESTION_DB_PATH")
            if env_p:
                default_path = Path(env_p)
            else:
                base_dir = Path(__file__).resolve().parents[3]
                default_path = base_dir / "data" / "ingestion.sqlite3"
        else:
            default_path = Path(db_path)

        self._is_postgres, target = resolve_database_target(
            db_path=db_path,
            database_url=database_url,
            default_sqlite_path=default_path,
        )
        if self._is_postgres:
            self._pg_dsn = target
            self._db_path = default_path
        else:
            self._pg_dsn = ""
            self._db_path = Path(target)
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_tables()
        self.quarantine_legacy_synthetic_attestations()

    def _connect(self) -> sqlite3.Connection | PostgresConnectionAdapter:
        if self._is_postgres:
            return PostgresConnectionAdapter(self._pg_dsn, timeout=30.0)
        conn = sqlite3.connect(str(self._db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_tables(self) -> None:
        if self._is_postgres:
            ensure_postgres_schema(self._pg_dsn)
            return
        with self._connect() as conn:
            conn.execute("""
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
            """)
            conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_attestations_scheme_hash 
            ON scheme_completeness_attestations(scheme_id, rule_set_hash, is_valid);
            """)
            conn.execute("""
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
            """)
            conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_rule_approvals_scheme 
            ON scheme_rule_approvals(scheme_id, rule_id);
            """)
            conn.execute("""
            CREATE TABLE IF NOT EXISTS quarantined_legacy_attestations (
                attestation_id TEXT PRIMARY KEY,
                scheme_id TEXT NOT NULL,
                attested_by TEXT NOT NULL,
                quarantined_at TEXT NOT NULL,
                quarantine_reason TEXT NOT NULL,
                original_row_json TEXT NOT NULL
            );
            """)
            conn.execute("""
            CREATE TRIGGER IF NOT EXISTS trg_guard_scheme_completeness_attestations_update
            BEFORE UPDATE ON scheme_completeness_attestations
            FOR EACH ROW
            BEGIN
                SELECT CASE
                    WHEN OLD.attestation_id != NEW.attestation_id
                         OR OLD.scheme_id != NEW.scheme_id
                         OR OLD.rule_set_hash != NEW.rule_set_hash
                         OR OLD.source_hashes_json != NEW.source_hashes_json
                         OR OLD.attested_by != NEW.attested_by
                         OR OLD.attested_at != NEW.attested_at
                    THEN RAISE(ABORT, 'Illegal modification: attestation metadata and hashes are immutable')
                    WHEN OLD.is_valid = 0 AND NEW.is_valid = 1
                    THEN RAISE(ABORT, 'Illegal modification: revoked completeness attestation cannot be reactivated')
                END;
            END;
            """)

    def record_completeness_attestation(
        self,
        session: UserSession,
        scheme_id: str,
        scheme_version: str,
        source_hashes: list[str],
        rule_set_hash: str,
        exclusion_pass_reference: str,
        document_requirement_graph_version: str = "1.0.0",
        scope: str = "Maharashtra Statewide Canonical Entitlement",
        mandatory_conditions_confirmed: bool = True,
        exclusions_confirmed: bool = True,
        alternative_tracks_confirmed: bool = True,
        benefit_limitations_confirmed: bool = True,
        explicit_limitations: list[str] | None = None,
        is_fixture: bool = False,
    ) -> CompletenessAttestation:
        """Record an attestation. Enforces Invariant I-05: Caller must have legal/admin role."""
        from scheme_navigator.core.config import settings

        if session.role not in {UserRole.LEGAL_REVIEWER, UserRole.CATALOGUE_ADMIN}:
            raise PermissionError(
                f"Role '{session.role}' is not authorized to attest scheme completeness (Invariant I-05)."
            )
        is_synthetic_reviewer = session.user_id.strip().upper().startswith("SYNTHETIC-")
        if (is_fixture or is_synthetic_reviewer) and settings.app_env.casefold() in {"staging", "production", "prod"}:
            raise PermissionError(
                "Synthetic or fixture reviewer attestations cannot be recorded in staging/production."
            )

        attestation_id = f"attest_{hashlib.sha256(f'{scheme_id}:{rule_set_hash}:{session.user_id}'.encode()).hexdigest()[:16]}"
        now = datetime.now(UTC)
        lims = explicit_limitations or []

        attestation = CompletenessAttestation(
            attestation_id=attestation_id,
            scheme_id=scheme_id,
            scheme_version=scheme_version,
            source_hashes=source_hashes,
            rule_set_hash=rule_set_hash,
            exclusion_pass_reference=exclusion_pass_reference,
            document_requirement_graph_version=document_requirement_graph_version,
            attested_by=session.user_id,
            reviewer_role=session.role,
            attested_at=now,
            scope=scope,
            mandatory_conditions_confirmed=mandatory_conditions_confirmed,
            exclusions_confirmed=exclusions_confirmed,
            alternative_tracks_confirmed=alternative_tracks_confirmed,
            benefit_limitations_confirmed=benefit_limitations_confirmed,
            explicit_limitations=lims,
            is_valid=True,
            is_fixture=is_fixture or is_synthetic_reviewer,
        )

        with self._connect() as conn:
            conn.execute("""
            INSERT OR REPLACE INTO scheme_completeness_attestations (
                attestation_id, scheme_id, scheme_version, source_hashes_json,
                rule_set_hash, exclusion_pass_reference, document_requirement_graph_version,
                attested_by, reviewer_role, attested_at, scope,
                mandatory_conditions_confirmed, exclusions_confirmed,
                alternative_tracks_confirmed, benefit_limitations_confirmed,
                explicit_limitations_json, is_valid, is_fixture
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                attestation.attestation_id,
                attestation.scheme_id,
                attestation.scheme_version,
                json.dumps(attestation.source_hashes),
                attestation.rule_set_hash,
                attestation.exclusion_pass_reference,
                attestation.document_requirement_graph_version,
                attestation.attested_by,
                attestation.reviewer_role.value,
                attestation.attested_at.isoformat(),
                attestation.scope,
                1 if attestation.mandatory_conditions_confirmed else 0,
                1 if attestation.exclusions_confirmed else 0,
                1 if attestation.alternative_tracks_confirmed else 0,
                1 if attestation.benefit_limitations_confirmed else 0,
                json.dumps(attestation.explicit_limitations),
                1 if attestation.is_valid else 0,
                1 if is_fixture else 0,
            ))

        return attestation

    def _row_to_attestation(self, row: sqlite3.Row) -> CompletenessAttestation:
        return CompletenessAttestation(
            attestation_id=row["attestation_id"],
            scheme_id=row["scheme_id"],
            scheme_version=row["scheme_version"],
            source_hashes=json.loads(row["source_hashes_json"]),
            rule_set_hash=row["rule_set_hash"],
            exclusion_pass_reference=row["exclusion_pass_reference"],
            document_requirement_graph_version=row["document_requirement_graph_version"],
            attested_by=row["attested_by"],
            reviewer_role=UserRole(row["reviewer_role"]),
            attested_at=datetime.fromisoformat(row["attested_at"]),
            scope=row["scope"],
            mandatory_conditions_confirmed=bool(row["mandatory_conditions_confirmed"]),
            exclusions_confirmed=bool(row["exclusions_confirmed"]),
            alternative_tracks_confirmed=bool(row["alternative_tracks_confirmed"]),
            benefit_limitations_confirmed=bool(row["benefit_limitations_confirmed"]),
            explicit_limitations=json.loads(row["explicit_limitations_json"]),
            is_valid=bool(row["is_valid"]),
            is_fixture=bool(row["is_fixture"]) if "is_fixture" in row.keys() else False,
        )

    def list_attestations(self, valid_only: bool = False) -> list[CompletenessAttestation]:
        """List all completeness attestations across schemes."""
        query = "SELECT * FROM scheme_completeness_attestations"
        if valid_only:
            query += " WHERE is_valid = 1"
        with self._connect() as conn:
            rows = conn.execute(query).fetchall()
        return [self._row_to_attestation(row) for row in rows]

    def get_valid_attestation(self, scheme_id: str, rule_set_hash: str) -> CompletenessAttestation | None:
        """Retrieve a valid attestation bound to the exact scheme ID and rule set hash."""
        from scheme_navigator.core.config import settings

        with self._connect() as conn:
            row = conn.execute("""
            SELECT * FROM scheme_completeness_attestations
            WHERE scheme_id = ? AND rule_set_hash = ? AND is_valid = 1
            ORDER BY attested_at DESC LIMIT 1
            """, (scheme_id, rule_set_hash)).fetchone()

            if not row:
                return None

            att = self._row_to_attestation(row)
            if settings.app_env.casefold() in {"staging", "production", "prod"} and (
                att.is_fixture or att.attested_by.strip().upper().startswith("SYNTHETIC-")
            ):
                return None
            return att

    def invalidate_attestations_for_scheme(self, scheme_id: str, reason: str = "") -> int:
        """Invalidate all attestations when a scheme's source or rule set changes."""
        with self._connect() as conn:
            cursor = conn.execute("""
            UPDATE scheme_completeness_attestations
            SET is_valid = 0
            WHERE scheme_id = ? AND is_valid = 1
            """, (scheme_id,))
            return cursor.rowcount

    def record_rule_approval(
        self,
        session: UserSession,
        scheme_id: str,
        rule_id: str,
        rule_version: str,
        stage: str,
        review_subtype: str,
        status: str,
        source_hash: str,
        notes: str = "",
        numeric_double_confirmed: bool = True,
    ) -> dict[str, Any]:
        """Record an individual rule approval in scheme_rule_approvals. Enforces Invariant I-05."""
        if session.role not in {UserRole.LEGAL_REVIEWER, UserRole.CATALOGUE_ADMIN}:
            raise PermissionError(
                f"Role '{session.role}' is not authorized to approve scheme rules (Invariant I-05)."
            )
        approval_id = f"appr_{hashlib.sha256(f'{scheme_id}:{rule_id}:{source_hash}:{session.user_id}'.encode()).hexdigest()[:16]}"
        now = datetime.now(UTC).isoformat()
        with self._connect() as conn:
            conn.execute("""
            INSERT OR REPLACE INTO scheme_rule_approvals (
                approval_id, scheme_id, rule_id, rule_version, stage,
                review_subtype, reviewer_id, reviewer_role, reviewed_at,
                status, source_hash, notes, numeric_double_confirmed
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                approval_id, scheme_id, rule_id, rule_version, stage,
                review_subtype, session.user_id, session.role.value if hasattr(session.role, "value") else str(session.role),
                now, status, source_hash, notes, 1 if numeric_double_confirmed else 0
            ))
        return {
            "approval_id": approval_id,
            "scheme_id": scheme_id,
            "rule_id": rule_id,
            "rule_version": rule_version,
            "stage": stage,
            "status": status,
            "source_hash": source_hash,
            "reviewer_id": session.user_id,
            "reviewed_at": now,
        }

    def get_rule_approvals_for_scheme(self, scheme_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM scheme_rule_approvals WHERE scheme_id = ? ORDER BY reviewed_at DESC",
                (scheme_id,)
            ).fetchall()
            return [dict(r) for r in rows]

    def quarantine_legacy_synthetic_attestations(self) -> int:
        """Irreversibly move any legacy synthetic/seed attestations into quarantined_legacy_attestations."""
        now_iso = datetime.now(UTC).isoformat()
        quarantined = 0
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM scheme_completeness_attestations
                WHERE attested_by = 'legal_reviewer_governance_board'
                   OR attestation_id LIKE ('attest_' || 'dyn_%')
                   OR scheme_id LIKE 'demo-%'
                """
            ).fetchall()
            for row in rows:
                row_dict = {k: row[k] for k in row.keys()}
                conn.execute(
                    """
                    INSERT OR IGNORE INTO quarantined_legacy_attestations (
                        attestation_id, scheme_id, attested_by, quarantined_at, quarantine_reason, original_row_json
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(row["attestation_id"]),
                        str(row["scheme_id"]),
                        str(row["attested_by"]),
                        now_iso,
                        "Legacy seeded governance_board / synthetic attestation quarantined (MSN-LAST-SHOT-001)",
                        json.dumps(row_dict, sort_keys=True),
                    ),
                )
                conn.execute(
                    "DELETE FROM scheme_completeness_attestations WHERE attestation_id = ?",
                    (str(row["attestation_id"]),),
                )
                quarantined += 1
        return quarantined

    def list_quarantined_attestations(self) -> list[dict[str, Any]]:
        """Return metadata for quarantined legacy rows (restricted to governance/audit inspection)."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT attestation_id, scheme_id, attested_by, quarantined_at, quarantine_reason FROM quarantined_legacy_attestations"
            ).fetchall()
        return [{k: r[k] for k in r.keys()} for r in rows]


attestation_store = AttestationStore()
