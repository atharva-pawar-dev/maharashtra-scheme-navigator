# MSN-DV-S1.1 Real Citizen Integration Audit

**Mission:** `MSN-DV-S1.1` — Real Citizen Integration: Your Papers  
**Branch:** `feat/dv-001`  
**Reconciled Starting Base Commit:** `5315441ae9e8b189f070d8b0c713917a863dda7e` (non-destructive merge of local `828fec4` and `origin/feat/dv-001` `852f374b5d19d4f0df8204d1ba7c563444878872`)  
**Gate Classification:** `S1_1_ACCEPTED` (`reports/dv/gates/s1_1.json`)

---

## 1. Git State Reconciliation (Step 0)
- Local `HEAD` started at `828fec49e75a4def6b5e12191f3836f32693f3c8`, while `origin/feat/dv-001` pointed to `852f374b5d19d4f0df8204d1ba7c563444878872` (cleaned history minus 34 backup/zip/log/xml files plus updated `.gitignore` and sanitized deployment docs).
- Reconciled non-destructively with `git merge --no-commit --allow-unrelated-histories origin/feat/dv-001`, preserving `origin`'s `.gitignore` and sanitized deployment guides, removing the 34 tracked backup/log artifacts from index tracking (`git rm --cached`), and preserving all local history and repository tags (`dv-baseline`, `project-final-accepted`, etc.) in commit `5315441ae9e8b189f070d8b0c713917a863dda7e`.

---

## 2. Integration Gaps Resolved
1. **Static Demo Assets & URL Paths:** `static/dv_papers.html` previously used relative `dv_design_kit.css`/`dv_design_kit.js` paths (which 404 when served under `/dv/schemes/{scheme_id}/papers`) and hardcoded 4 example slots with `"To apply for this scheme you need 4 papers. You have 0."`. Replaced with `/static/dv_design_kit.css`, `/static/dv_design_kit.js`, and 100% live `/dv/doctypes` + `/dv/schemes/{scheme_id}/slots` API rendering.
2. **Backend Session Authority (`src/scheme_navigator/api/main.py`, `src/scheme_navigator/dv/slots.py`):**
   - `GET /dv/schemes/{scheme_id}/slots` now authenticates via `Depends(get_current_session)`, verifies `scheme_id` against `SourceRegistry`, runtime/canonical catalog, and `PILOT_SCHEME_SLOTS` (returning HTTP `404` on unknown schemes), reads confirmed `CitizenProfile` fields via `extract_slot_relevant_profile()` (preserving `None` as `UNKNOWN`, falling back to `?is_divyang` only when unconfirmed in session), and deterministically maps active `citizen_scheme_documents` rows via `map_persisted_doc_to_dv_record()`.
   - Unknown/unrecognized persisted documents (`"unknown"`, `"other"`) stay `UNMAPPED_UNCERTAIN` (`doctype_id=None`, `doc_status="UNSURE"`) and remain visible in `existing_documents` without falsely satisfying any slot.
   - Quality-failed (`QUALITY_FAILURE`) and OCR-uncertain (`ocr_uncertainty=True`) persisted documents transition matching slots honestly to `NEEDS_FIXING` / `UNSURE` without incrementing `satisfied_needs_n`.
   - Non-pilot schemes preserve `REQUIREMENT_UNCONFIRMED` without fabricating mandatory denominators (`NeedsSummary.get_headline_text()` outputs trilingual confirmation-pending headlines).
3. **Eligibility Results -> Your Papers Continuity (`docs/adr/dv-002-your-papers-route-and-spa-integration.md`, `static/index.html`):**
   - Added `openYourPapers(schemeId)` actions on Eligibility Results cards (`.btn-your-papers`), the Scheme Details modal (`#btn-modal-your-papers`), Progress (`#btn-prepare-your-papers`), and `#view-documents` (`#btn-doc-open-your-papers` + live `#doc-slot-summary-strip`).
   - Preserved `openDocumentAuditor(schemeId)` -> `#view-documents` for existing upload/OCR regression coverage.
   - Kept `saveSession()`'s `snapshot` object strictly limited to the 7 non-PII allowlisted keys tested by `tests/test_multilingual_voice.py::test_no_sensitive_browser_storage_in_ui`, persisting non-PII evaluation results in `sessionStorage['scheme_nav_results_session']` and reading confirmed citizen profile data exclusively from `/profile`.

---

## 3. Verification Summary
- **Exit Gate (`scripts/dv_gates/s1_1_gate.py`):** `S1_1_ACCEPTED` (all 11 gate checks passed, including S0 gate, S1 gate, S1.1 API integration tests, i18n gate with 139 symmetric keys, regression Playwright suites, catalogue SHA-256 `b1a9d64303213df304dbc372ce401aedacc6887e2992e895954d84ba8ea2208b`, static truth/anti-mock checks, and live API contract check).
- **Live Parity Report (`reports/dv/s1_1_api_ui_parity.json`):** 10/10 pilot schemes + 1 active non-pilot canonical scheme (`candidate-majhi-ladki-bahin`) verified in Chromium with exact scheme ID, headline, and slot-state parity (`all_schemes_exact_parity: true`), plus safe 404 rendering (`safe_404_rendered: true`).
- **Full Repository Test Run (`pytest tests/ --tb=short -q`, clean env):** **741 passed, 1 failed** (742 collected). The single failure (`tests/test_playwright_backend_restart_persistence.py::test_browser_restart_durability_and_document_replacement`) is a pre-existing mismatch from MSN-I18N-001 (`828fec4`), which localized the Marathi badge to `v2 (सक्रिय)` while that older test asserts `'v2 (Active)'`. Per preservation rules 5 and 6, both the localization fix and the existing test assertion were preserved untouched.
- **S2 Exclusion Confirmed:** Zero camera capture, OCR ingestion changes, or new upload/storage flows were added on `/dv/schemes/{scheme_id}/papers`.
