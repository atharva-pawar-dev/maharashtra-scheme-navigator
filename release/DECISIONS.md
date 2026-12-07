# Architecture & Operational Decisions Log (`MSN-LAST-SHOT-001 v2`)

## ADR-001: Branch & Baseline Governance
- **Date (UTC):** 2026-12-07T16:30:00Z
- **Context:** Repository `feat/dv-001` at `6ba56f944ab7b67ebb2c9511ab866d5ceefb6964` was clean with `core.autocrlf = true` on Windows (`Python 3.11.4` venv). Pre-change baseline capture found `791 passed, 2 failed, 1 skipped` in `pytest` and `36` Appendix B HARD-FAIL hits (`source`, `data_json_csv`, `docs`, `tests_fixtures`, `other`).
- **Options Considered:**
  1. Work directly on `feat/dv-001`.
  2. Create dedicated closure branch `release/msn-last-shot-001` from `6ba56f944ab7b67ebb2c9511ab866d5ceefb6964` with pre-change baseline evidence preserved before modifying any tracked file.
- **Choice:** Option 2 (`release/msn-last-shot-001`), per §3.1.4–5.
- **Rationale:** Preserves exact audit trail from clean baseline `6ba56f9` and protects upstream branches.
- **Reversal Path:** `git checkout feat/dv-001 && git branch -D release/msn-last-shot-001`.

## ADR-002: Default-Closed Owner Inputs & Gate State
- **Date (UTC):** 2026-12-07T16:30:00Z
- **Context:** Local workstation lacks `docker`, `psql`, `mutmut`, `pip-audit`, staging credentials, external VAPT, Indian legal counsel, and native MR/HI reviewers.
- **Choice:** Initialize all `release/OWNER_INPUTS.yaml` entries to `null` and all `release/GATES.yaml` entries to `NOT_RUN` until machine-verified by committed scripts and evidence manifests.
- **Rationale:** Prevents self-approval (Invariant I8) and ungrounded release claims (Invariant I11).
- **Reversal Path:** Owner supplies verified evidence artifacts referencing `release/owner_inputs/` and re-runs `scripts/release/gate_check.py`.

## ADR-003: Two-Axis Fail-Closed Eligibility Gate & Legacy Quarantine Migration
- **Date (UTC):** 2026-12-07T17:04:00Z
- **Context:** Pre-directive runtime synthesized `LEGAL_APPROVED` evidence (`verified_primary`), seeded 16 synthetic governance-board attestations, minted dynamic runtime attestation IDs in `rule_engine.py`, and emitted `INELIGIBLE` on unattested/geographic mismatches before checking `check_production_eligibility_gate()`.
- **Choice:** Strip all runtime synthesis; enforce irreversible SQLite/PostgreSQL v3 forward quarantine migration (`quarantined_legacy_attestations`); enforce Two-Axis Gate in `evaluate_scheme()` so unattested schemes always yield `NEEDS_REVIEW` while preserving `matched_conditions`, `failed_conditions` (including geographic mismatch reasons), and `unknown_conditions`.
- **Rationale:** Satisfies Invariants I1–I6 without sacrificing deterministic condition explainability or rewriting the protected `schemes.json` catalogue.
- **Reversal Path:** Only reversible by schema/code rollback; `quarantined_legacy_attestations` intentionally remains non-restoring on rollback to prevent synthetic approval resurrection.

## ADR-004: Owner-Input-Gated Privacy Notices (`DRAFT_NOT_IN_FORCE`)
- **Date (UTC):** 2026-12-07T17:20:00Z
- **Context:** Committed privacy notices contained unverified `.gov.in` contact strings and an unreviewed `effective_date` despite empty `OWNER_INPUTS.yaml`.
- **Choice:** Gate `GET /legal/privacy-notice` and committed `data/legal/privacy_notice_{en,mr,hi}.json` via `src/scheme_navigator/governance/legal_notices.py` against `release/OWNER_INPUTS.yaml`, returning `DRAFT_NOT_IN_FORCE` (and HTTP `503` on `?published_only=true`) until `operator.*` and `contacts.privacy` are supplied and `counsel_reviewed` is `true`.
- **Rationale:** Eliminates unverified legal/contact claims (Invariants I7–I8, I11).
- **Reversal Path:** Complete `release/OWNER_INPUTS.yaml` with signed operator/counsel artifacts.
