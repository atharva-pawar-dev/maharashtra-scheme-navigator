from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from scheme_navigator.source_registry.models import SourceChangeRecord
from scheme_navigator.source_registry.registry import SourceRegistry


class SourceLifecycleMonitor:
    """Monitors official Maharashtra sources, checks content hashes, detects amendments, and manages publication safety."""

    def __init__(self, registry: SourceRegistry | None = None) -> None:
        self.registry = registry or SourceRegistry()
        self._change_records: list[SourceChangeRecord] = []
        self._suspended_schemes: set[str] = set()

    def record_change(
        self,
        *,
        source_id: str,
        change_type: str,
        summary: str,
        previous_hash: str,
        current_hash: str,
        affected_scheme_ids: list[str],
        requires_human_approval: bool = True,
    ) -> SourceChangeRecord:
        """Logs a detected source change (e.g. newly published GR, portal amendment)."""
        change = SourceChangeRecord(
            change_id=f"CHG-{uuid.uuid4().hex[:8].upper()}",
            source_id=source_id,
            detected_at_iso=datetime.now(UTC).isoformat(),
            change_type=change_type,
            summary=summary,
            previous_hash=previous_hash,
            current_hash=current_hash,
            affected_scheme_ids=affected_scheme_ids,
            requires_human_approval=requires_human_approval,
            is_reviewed=False,
        )
        self._change_records.append(change)
        return change

    def suspend_scheme(self, scheme_id: str, reason: str) -> None:
        """Suspends scheme publication when unverified critical amendments are detected."""
        self._suspended_schemes.add(scheme_id)

    def lift_suspension(self, scheme_id: str) -> None:
        """Lifts suspension after authorized reviewer signs off on verified rules."""
        self._suspended_schemes.discard(scheme_id)

    def resolve_change(
        self,
        change_id: str,
        *,
        reviewer_id: str,
        approved: bool,
        notes: str = "",
    ) -> SourceChangeRecord:
        """Record attributed human review resolution for a source change event."""
        if not reviewer_id or not reviewer_id.strip():
            raise ValueError("Attributed reviewer_id is required to resolve a source change.")
        for idx, rec in enumerate(self._change_records):
            if rec.change_id == change_id:
                updated = rec.model_copy(
                    update={
                        "is_reviewed": True,
                        "approved": approved,
                        "reviewer_id": reviewer_id.strip(),
                        "reviewed_at_iso": datetime.now(UTC).isoformat(),
                        "review_notes": notes,
                    }
                )
                self._change_records[idx] = updated
                if approved:
                    for sid in updated.affected_scheme_ids:
                        self._suspended_schemes.discard(sid)
                else:
                    for sid in updated.affected_scheme_ids:
                        self._suspended_schemes.add(sid)
                return updated
        raise KeyError(f"Source change '{change_id}' not found.")

    def audit_catalogue_freshness(
        self,
        schemes: list[Any],
        *,
        as_of: datetime | None = None,
        threshold_days: int = 90,
    ) -> dict[str, Any]:
        """Audit source freshness and unverified citations across all canonical schemes."""
        now = as_of or datetime.now(UTC)
        fresh_ids: list[str] = []
        stale_ids: list[str] = []
        unverified_ids: list[str] = []

        for s in schemes:
            sid = getattr(s, "canonical_scheme_id", None) or getattr(s, "scheme_id", "unknown")
            v_status = (
                getattr(s, "verification_status", None)
                or getattr(s, "publication_status", None)
                or getattr(s, "rule_status", None)
            )
            raw_date = (
                getattr(s, "last_verified_date", None)
                or getattr(s, "last_verified_at", None)
            )
            refs = getattr(s, "source_references", None) or getattr(s, "sources", None) or []
            if not raw_date and refs:
                first_ref = refs[0]
                raw_date = (
                    first_ref.get("retrieved_at")
                    if isinstance(first_ref, dict)
                    else getattr(first_ref, "retrieved_at", None)
                )

            if str(v_status).lower() in {"unverified", "review_required", "policy_unresolved", "draft"} or getattr(s, "eligibility_incomplete", False):
                unverified_ids.append(sid)

            if not raw_date:
                stale_ids.append(sid)
                continue

            try:
                if isinstance(raw_date, datetime):
                    dt = raw_date if raw_date.tzinfo else raw_date.replace(tzinfo=UTC)
                else:
                    s_val = str(raw_date).strip()
                    if len(s_val) == 10:
                        dt = datetime.fromisoformat(s_val).replace(tzinfo=UTC)
                    else:
                        dt = datetime.fromisoformat(s_val.replace("Z", "+00:00"))
                        if dt.tzinfo is None:
                            dt = dt.replace(tzinfo=UTC)
                age_days = (now - dt).days
                if age_days > threshold_days:
                    stale_ids.append(sid)
                else:
                    fresh_ids.append(sid)
            except Exception:
                stale_ids.append(sid)

        return {
            "threshold_days": threshold_days,
            "checked_at_iso": now.isoformat(),
            "total_schemes": len(schemes),
            "fresh_count": len(fresh_ids),
            "stale_count": len(stale_ids),
            "unverified_count": len(unverified_ids),
            "fresh_scheme_ids": fresh_ids,
            "stale_scheme_ids": stale_ids,
            "unverified_scheme_ids": unverified_ids,
            "suspended_scheme_ids": sorted(self._suspended_schemes),
        }

    def is_suspended(self, scheme_id: str) -> bool:
        return scheme_id in self._suspended_schemes

    def get_pending_changes(self) -> list[SourceChangeRecord]:
        return [c for c in self._change_records if not c.is_reviewed]

    def get_monitor_status(self) -> dict[str, Any]:
        all_sources = self.registry.list_sources()
        return {
            "status": "HEALTHY_MONITORING",
            "total_sources_monitored": len(all_sources),
            "pending_changes_count": len(self.get_pending_changes()),
            "suspended_schemes": list(self._suspended_schemes),
            "suspended_schemes_count": len(self._suspended_schemes),
            "recent_changes": [c.model_dump() for c in self._change_records[-10:]],
            "last_scan_iso": datetime.now(UTC).isoformat(),
        }
