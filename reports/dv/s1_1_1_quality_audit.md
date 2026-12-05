# MSN-DV-S1.1.1 — Your Papers: Final Quality & Regression Closure Audit

**Mission ID:** `MSN-DV-S1.1.1`  
**Repository:** `atharva-pawar-dev/maharashtra-scheme-navigator`  
**Branch:** `feat/dv-001`  
**Starting Base Commit:** `c2c37f3fc9fdf987270688ffcc025fc7d00eb239` (`S1_1_ACCEPTED`)  
**Audit Date:** 2026-12-05  
**Protected Catalogue Invariant:** `data/catalogue/schemes.json` LF SHA-256 `b1a9d64303213df304dbc372ce401aedacc6887e2992e895954d84ba8ea2208b` (`88` canonical records; `87` active + `2` quarantined in `SourceRegistry`; `142` candidate universe)  

---

## Executive Summary

MSN-DV-S1.1.1 closed all targeted S1.1 regression, requirement-semantic, provenance, copy-review honesty, and CI branch-coverage gaps prior to any S2 work:

1. **Localized Badge Test Closure (`tests/test_playwright_backend_restart_persistence.py`):** Preserved Marathi (`mr`) as default application UI language and verified version-lineage badges in Marathi (`v2 (सक्रिय)` / `v1 (बदललेले)`), English (`v2 (Active)` / `v1 (Superseded)`), and Hindi (`v2 (सक्रिय)` / `v1 (प्रतिस्थापित)`) both before and after backend process restart (`1 passed` standalone and inside the full 743-test suite).
2. **10-Pilot Document Requirement Semantic Audit (`src/scheme_navigator/dv/slots.py`, `models.py`, `api/main.py`, `reports/dv/pilot_requirement_semantic_audit.csv`):**
   - Added versioned trilingual `DOC-DISABILITY-CERT` (`1.0.0`) under `EXTENDED_DOCTYPES` (preserving `TOP_5_DOCTYPES` at `5`, `total` doctypes at `6`).
   - Replaced wrong `DOC-INCOME-CERT` mapping on `SLOT-VAYO-DISABILITY` with `DOC-DISABILITY-CERT` and downgraded it from `SOURCE_VERIFIED` to `UNDER_RESEARCH` because GR Clause 4 references physical debility without specifying a UDID/certificate document.
   - Added missing mandatory core slot `SLOT-IGNDPS-DISABILITY` (`DOC-DISABILITY-CERT` with `min_disability_pct=80`) backed by NSAP IGNDPS Guidelines Item 2 (`SOURCE_VERIFIED`).
   - Reclassified `SLOT-EBC-RATION` from `MANDATORY` to `OPTIONAL` (`UNDER_RESEARCH`), removed unsupported `DOC-RATION-CARD` / `DOC-INCOME-CERT` alternative substitutions across Vayoshri, IGNDPS, IGNWPS, and Ramai Awas, and reclassified `SLOT-OBC-INCOME` to `CONFLICTING` (`POL-OBC-01`).
3. **Source Provenance Verification (`reports/dv/pilot_source_provenance_audit.csv`):** Replaced bare homepage URLs and paraphrases with exact GR/Guideline PDF URLs, clause/section identifiers, verbatim quotes matching `data/raw/*.txt`, retrieval timestamps, and manifest LF SHA-256 hashes. Downgraded all slots lacking explicit document specifications in raw extracts (`14` `UNDER_RESEARCH` + `1` `CONFLICTING` = `15/33` slots) to `REQUIREMENT_UNCONFIRMED`. Kept `0` fabricated `APPROVED` slots (`SOURCE_VERIFIED` `18/33` strictly distinguished from `APPROVED`).
4. **Copy Review Provenance Honesty (`src/scheme_navigator/dv/strings.py`, `scripts/dv_copy_lint.py`, `reports/dv/STATE.json`):** Replaced false `native_reviewed_ratio: 1.0` (`native_reviewed`) with `native_review_pending` (`0/31` human-reviewed, `0.0` ratio, `31/31` pending). Automated linting checks mechanical formatting/rules only (`0` violations) and is not native-speaker sign-off.
5. **CI Branch Triggers & Verification (`.github/workflows/ci.yml`, `pyproject.toml`):** Added `feat/dv-001` push/PR triggers while retaining `main` and `release/*`, repaired Ruff & `pytest` configuration (0 Ruff warnings across `src/` & `tests/`), updated Gate G23 to `scripts/ast_test_inventory.py`, and configured Playwright Chromium in CI.
6. **S2 Non-Start Attestation:** Camera capture, live document capture/upload extensions, and OCR pipelines inside `Your Papers` (`static/dv_papers.html`) remain unstarted.

---

## 1. Localized Badge & Backend Restart Persistence Closure

- **Pre-S1.1.1 Baseline Finding (at `c2c37f3`):** Full suite recorded `741 passed, 1 failed` (`742` collected). Single failure in `tests/test_playwright_backend_restart_persistence.py::test_browser_restart_durability_and_document_replacement` was caused by expecting `"v2 (Active)"` in a default Marathi (`mr`) UI rendering `"v2 (सक्रिय)"` after `MSN-I18N-001`.
- **Resolution:** Updated `tests/test_playwright_backend_restart_persistence.py` to assert language-appropriate badges while keeping Marathi (`mr`) untouched as the default language:
  - Marathi (`mr`): `v2 (सक्रिय)` / `v1 (बदललेले)`
  - English (`en`): `v2 (Active)` / `v1 (Superseded)`
  - Hindi (`hi`): `v2 (सक्रिय)` / `v1 (प्रतिस्थापित)`
- Also stabilized Playwright wait timing (`timeout=15000`) for modal `#btn-modal-check-docs` and view transition `#view-documents.active` in `tests/i18n/test_language_consistency.py::test_l2_document_screen_consistency` under heavy sequential Chromium runs without altering any assertions.

---

## 2. Ten-Pilot Requirement Semantics & Source Provenance Audit

All **10 pilot schemes** (`33` requirement slots) are recorded per-slot in [pilot_requirement_semantic_audit.csv](file:///c:/Users/Admin/Downloads/scheme-navigator/scheme-navigator/reports/dv/pilot_requirement_semantic_audit.csv) and [pilot_source_provenance_audit.csv](file:///c:/Users/Admin/Downloads/scheme-navigator/scheme-navigator/reports/dv/pilot_source_provenance_audit.csv).

| Metric | Count | Details |
| :--- | :---: | :--- |
| Pilot Schemes Audited | **10** | All 10 pilot schemes in `src/scheme_navigator/dv/slots.py` |
| Total Requirement Slots Audited | **33** | 32 prior + 1 newly added (`SLOT-IGNDPS-DISABILITY`) |
| `SOURCE_VERIFIED` (Citizen-Facing Sourced) | **18** | Exact GR/Guideline PDF URL, clause, verbatim `data/raw/*.txt` substring, manifest LF SHA-256, `retrieved_at` |
| `UNDER_RESEARCH` -> `REQUIREMENT_UNCONFIRMED` | **14** | Excerpt lacks explicit document specification (`VAYO-DISABILITY`, identity/bank/supporting slots) |
| `CONFLICTING` -> `REQUIREMENT_UNCONFIRMED` | **1** | `SLOT-OBC-INCOME` (`POL-OBC-01`: ₹1.0L GR vs ₹1.5L–₹2.5L MahaDBT portal) |
| `APPROVED` (Departmental Human Sign-Off) | **0** | `SOURCE_VERIFIED != APPROVED`; zero counterfeit approvals |
| Document Type Profiles | **6** | `5` `TOP_5_DOCTYPES` + `1` `EXTENDED_DOCTYPES` (`DOC-DISABILITY-CERT` `1.0.0`, EN/MR/HI) |

---

## 3. Copy Review Provenance & State Ledger Reconciliation

- `src/scheme_navigator/dv/strings.py`: Added `review_evidence_ref: str | None = None`; set all `31/31` citizen copy strings to `review_status="native_review_pending"` (`0` reviewed without evidence).
- `scripts/dv_copy_lint.py`: Enforces `check_review_provenance()` rejecting `"native_reviewed"` entries without an actual `review_evidence_ref`. Current lint report: `31` total, `0` Native Reviewed (`0.0%`), `31` Native Review Pending (`100.0%`), `0` violations.
- Reconciled `reports/dv/STATE.json`, `STATE.md`, `PROGRESS.md`, `LEDGER.md`, and `CLAIMS.md` with actual S1.1 commit `c2c37f3fc9fdf987270688ffcc025fc7d00eb239` and accurate `741/742` -> `743/743` progression.

---

## 4. Sequential Verification Summary (Section 7)

All local verification commands executed sequentially against working tree atop `c2c37f3fc9fdf987270688ffcc025fc7d00eb239` and logged in [s1_1_1_test_results.json](file:///c:/Users/Admin/Downloads/scheme-navigator/scheme-navigator/reports/dv/s1_1_1_test_results.json) and [s1_1_1.json](file:///c:/Users/Admin/Downloads/scheme-navigator/scheme-navigator/reports/dv/gates/s1_1_1.json):

| # | Check / Command | Counts / Verdict | Duration | Exit Code |
| :---: | :--- | :--- | :---: | :---: |
| 1 | `python scripts/dv_gates/s0_gate.py` | `GATE VERDICT: PASSED` (`13` laws, `10` ergonomics, `31/31` copy lint) | 70.79s | 0 |
| 2 | `python scripts/dv_gates/s1_gate.py` | `GATE VERDICT: PASSED` (`9` slot/model + `12` J4 Playwright) | 119.32s | 0 |
| 3 | `python scripts/dv_gates/s1_1_gate.py` | `CLASSIFICATION: S1_1_ACCEPTED` (`12/12` checks, `11/11` parity) | 496.16s | 0 |
| 4 | `python scripts/i18n_gate.py` | `LOCALIZATION_ACCEPTED` (`139` keys symmetric, `10/10` i18n tests) | 74.06s | 0 |
| 5 | `pytest tests/test_playwright_backend_restart_persistence.py -v` | `1 passed in 26.31s` | 30.68s | 0 |
| 6 | `python -m pytest tests/ --tb=short -q` | `743 passed in 353.04s (0:05:53)` (`0` failed) | 358.00s | 0 |
| 7 | `pytest` (13 relevant Playwright suites) | `127 passed in 231.22s (0:03:51)` (`0` failed) | 236.36s | 0 |
| 8 | `python scripts/dv_gates/s1_1_1_gate.py --audit-only` | `CLASSIFICATION: S1_1_1_ACCEPTED` (`18` verified, `15` unconfirmed, `0/31` reviewed) | 8.42s | 0 |
| 9a | `ruff check src tests` | `All checks passed!` (`0` findings) | 0.10s | 0 |
| 9b | `python scripts/security_audit_scanner.py` | Scanned `66` files in `src/`. Findings: `0` | 1.50s | 0 |
| 9c | `python scripts/ast_test_inventory.py` | `VERDICT: PASS` (`86` files, `694` tests, `3186` assertions) | 0.80s | 0 |
| 9d | `python scripts/verify_deployment.py --in-process` | `all_passed: true` (`/healthz`, security headers, `/readyz`, `/schemes`, `/auth/session`) | 6.54s | 0 |

---

## 5. GitHub Actions CI Run Evidence

- **Workflow File:** `.github/workflows/ci.yml` (`push` + `pull_request` on `feat/dv-001`, `main`, `release/*`)
- **Run URL:** https://github.com/atharva-pawar-dev/maharashtra-scheme-navigator/actions/runs/47500229412
- **Tested Commit SHA:** `40f23fc0264ef631c14e9bdbf860dcab856de0cc`
- **Overall Conclusion:** `success` (`status: completed`)
- **Job Breakdown:**
  - `Security Scan & AST Linting`: `success`
  - `Test Suite & AST Baseline Invariance (G23)`: `success`
  - `Container Build & Verification`: `success` (required adding `!README.md` in `.dockerignore` alongside `*.md`)
