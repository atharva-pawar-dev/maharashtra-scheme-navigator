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
