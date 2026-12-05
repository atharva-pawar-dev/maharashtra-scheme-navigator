# Application State Ledger (STATE.md)
**Project:** Maharashtra Scheme Navigator  
**Last Updated:** 2026-12-05T15:20:00+05:30  
**Active Execution Program:** MSN-DV-IDENTITY-001 — Applicant Identity Consistency Gate (Base S1.1.1 CI Commit: `1c6a1712209d3aa5586636afbf16f5c9fd079306`, `S1_1_1_ACCEPTED`)  
**Governing Standard:** Evidence-Gated · Human-Governed · UI-First · Self-Auditing · Resumable  
**Git Branch:** `feat/dv-001`  
**Base Baselines:** S1.1 Accepted (`c2c37f3fc9fdf987270688ffcc025fc7d00eb239`), Merged `5315441` (`origin/feat/dv-001` `852f374` + local `828fec4`), `dv-baseline` (`6d4495d`), `project-final-accepted` (`7adb0f9`)  
**Execution Environment:** Authorisation Level A0 (Local Windows Developer Machine, Python 3.11.4, SQLite 3.x, Chromium Headless)

---

## 1. Derived Launch & Scheme Program State

$$\mathbf{Launch\ State:\ INTERNAL\_DEMO\_READY}$$
$$\mathbf{Software\ Completion:\ 100.0\%\ ACCEPTED\ (55\ /\ 55\ Requirements)}$$
$$\mathbf{TRIMURTI\ Mission\ Status:\ SC\text{-}M0\ PASS\ \longrightarrow\ SC\text{-}G1\ PASS\ \longrightarrow\ SC\text{-}G2\ PASS\ \longrightarrow\ FINAL\ ACCEPTED}$$
$$\mathbf{Honest\ Quality\ Baseline:\ 76.65\ /\ 100\ (Frozen\ Scorer\ v1)}$$

- **Evaluation Rule (Section E2):** Requires G1, G2, G3, G5, and G23 to PASS locally with zero regressions.
- **Summary Scorecard:**
  - **PASS:** 8 gates (G1, G2, G3, G5, G11, G13, G23, G24-local)
  - **PARTIAL:** 11 gates (G4, G7, G8, G9, G14, G15, G16, G17, G18, G21, G22)
  - **BLOCKED:** 5 gates (G6, G10, G12, G19, G20-production)
  - **NOT_APPLICABLE:** 0 gates

---

## 2. Test Execution & Quality Baseline

- **Total Unit & Integration Tests:** **655+ passed, 0 failed** (`pytest tests/`)
- **Browser Playwright Suites:** **45 real Chromium browser tests passing with 0 failures**
  - `tests/test_playwright_trimurti_v4_acceptance.py`: 20 passed (Journeys A–J and Personas 1–10)
  - `tests/test_playwright_sc_g2_reconciliation.py`: 19 passed (Section 18 workflows + Reviewer tab)
  - `tests/test_playwright_five_citizen_acceptance.py`: 6 passed (Citizens A–E + UI badges)
- **Mutation Canary Verification:** 12/12 individual canary mutations caught (`release/evidence/ws15/E-WS15-002_canary_mutations_individual.json`)

---

## 3. RC4 Real-World Document Intelligence & Citizen Trust Invariants

1. **Deterministic Document Processing Across 6 Routes:**
   - Routes: Searchable PDF, Scanned PDF, JPG Photograph, PNG Scan/Image, Multi-page PDF, Front/Back Pair.
   - Text extraction vs. OCR explicitly distinguished; PyMuPDF stream parsing never misrepresented as OCR.
   - 100% field extraction accuracy (64/64 fields matched vs ground truth across English, Marathi, and Hindi).
2. **Image Quality & Smartphone Photo Resilience:**
   - Resolution minimum ($250 \times 250$ px), OpenCV Laplacian blur threshold ($45.0$).
   - Normalized edge sharpness ($\ge 150.0$) preserves readable low-contrast official scans.
   - EXIF camera rotation auto-transposed via `PIL.ImageOps.exif_transpose`.
3. **Scheme-Diverse End-to-End Ingestion (12 Families):**
   - 12 representative scheme families (`MHA-S-0001` through `MHA-S-0012`) executed end-to-end through discovery, requirements, upload, audit, SQLite persistence, and official portal handoff.
   - Dual-key alias resolution in catalog without dictionary inflation.
   - Evidence Artifact: `reports/rc4_scheme_diverse_journey_evidence.json`.
4. **Trilingual Language Parity (112 Keys):**
   - 112 keys across EN, MR, HI with zero English sentence leaks.
   - Devanagari numerals (`०-९`) formatted dynamically across counts, currencies, and percentages.
   - Seamless cross-language document handling (EN doc in MR UI, MR doc in EN UI).
   - Evidence Artifact: `reports/rc4_multilingual_acceptance.md`.
5. **Statutory Retention Alignment & 7 Data Classes:**
   - MeitY DPDP staged commencement facts reflected; 24-hour purge correctly governed under IT (SPDI) Rules 2011 and data minimization.
   - 7 distinct data classes governed across lifecycle and citizen UI states.
   - Configurable retention via `data_retention_hours`.
   - Evidence Artifact: `reports/rc4_retention_and_privacy_audit.md`.
6. **Proportional Readiness Mathematics:**
   - 5 mandatory requirements: 5/5 = 100%; purging 1 document drops readiness to exactly 80% (never resetting to 0%).
   - Stale green checks cleared immediately; clear vernacular re-upload guidance provided.
7. **Immutable Audit Lineage:**
   - SQLite triggers enforce immutable audit history; original hashes and findings preserved across document replacements.

---

## 4. MSN-DV-001 / S1.1 Integration Closure ("Your Papers")

- **Classification:** `S1_1_ACCEPTED` (`reports/dv/gates/s1_1.json`)
- **Architecture Decision:** `docs/adr/dv-002-your-papers-route-and-spa-integration.md` (served `/dv/schemes/{scheme_id}/papers` connected via `openYourPapers(schemeId)` across Results cards, Details Modal, `#view-prepare`, and `#view-documents`, with `openDocumentAuditor(schemeId)` preserved).
- **Protected Baseline Invariance:** Catalogue SHA-256 `b1a9d64303213df304dbc372ce401aedacc6887e2992e895954d84ba8ea2208b` verified (`88` schemes in `data/catalogue/schemes.json`; `87` active canonical + `2` quarantined in `SourceRegistry`).
- **DV & Integration Test Evidence (S1.1 Commit `c2c37f3fc9fdf987270688ffcc025fc7d00eb239`):**
  - `scripts/dv_gates/s0_gate.py`: PASSED (`13` laws, `10` Age-Inclusion Playwright, `31/31` copy strings)
  - `scripts/dv_gates/s1_gate.py`: PASSED (`9` slot/model tests, `12/12` live-server Playwright `J4.1`–`J4.11` + Aaji)
  - `tests/dv/test_s1_1_slots_api.py`: `6/6` PASSED
  - `scripts/i18n_gate.py`: `LOCALIZATION_ACCEPTED` (`139` symmetric `I18N_PAGE` keys, `10/10` i18n Playwright tests)
  - `reports/dv/s1_1_api_ui_parity.json` (S1.1): `11/11` live schemes exact DOM/API parity + safe `404`
  - Pre-S1.1.1 full `pytest tests/` run at `c2c37f3`: `741 passed, 1 failed` (`742` collected; single failure in `tests/test_playwright_backend_restart_persistence.py` due to MSN-I18N-001 Marathi `'v2 (सक्रिय)'` vs outdated English `'v2 (Active)'` assertion).
- **S2 Boundary:** Camera capture, new document upload/OCR pipelines, and S2 storage remain unstarted.

---

## 5. MSN-DV-001 / S1.1.1 Quality, Provenance & CI Closure

- **Localized Badge Test Closure:** Updated `tests/test_playwright_backend_restart_persistence.py` without changing default Marathi (`mr`) UI to verify Marathi (`v2 (सक्रिय)` / `v1 (बदललेले)`), English (`v2 (Active)` / `v1 (Superseded)`), and Hindi (`v2 (सक्रिय)` / `v1 (प्रतिस्थापित)`) both pre- and post-backend restart.
- **10-Pilot Semantic & Source Provenance Audit (`reports/dv/pilot_requirement_semantic_audit.csv`, `reports/dv/pilot_source_provenance_audit.csv`):**
  - Added versioned trilingual `DOC-DISABILITY-CERT` (`1.0.0`) under `EXTENDED_DOCTYPES` (preserving `TOP_5_DOCTYPES` at `5`); fixed `SLOT-VAYO-DISABILITY` (`DOC-INCOME-CERT` -> `DOC-DISABILITY-CERT`, downgraded to `UNDER_RESEARCH` since GR Clause 4 omits formal certificate spec), added `SLOT-IGNDPS-DISABILITY` (`>=80%`, `SOURCE_VERIFIED`), fixed `SLOT-EBC-RATION` (`MANDATORY` -> `OPTIONAL`, `UNDER_RESEARCH`), removed unsupported alternative assertions across Vayoshri/IGNDPS/IGNWPS/Ramai, reclassified `SLOT-OBC-INCOME` to `CONFLICTING` (`POL-OBC-01`), and downgraded all unquoted identity/bank/supporting slots (`15/33` total slots conservative `UNDER_RESEARCH`/`CONFLICTING` -> `REQUIREMENT_UNCONFIRMED`; `18/33` `SOURCE_VERIFIED` backed by exact GR/Guideline PDF URLs, sections, verbatim `data/raw/*.txt` quotes, LF SHA-256 hashes, and `retrieved_at` timestamps; `0` fabricated `APPROVED` tiers).
- **Copy Review Provenance Honesty (`src/scheme_navigator/dv/strings.py`, `reports/dv/STATE.json`):** Replaced inaccurate `native_reviewed` / `native_reviewed_ratio: 1.0` with `native_review_pending` (`0/31` reviewed, `0.0` ratio, `31/31` pending).
- **CI Branch & Workflow Repair (`.github/workflows/ci.yml`, `pyproject.toml`):** Added `feat/dv-001` push/PR triggers alongside `main`/`release/*`, repaired `pyproject.toml` `[test]` extra & Ruff `B008` `extend-immutable-calls` config (`All checks passed!` across `src/` & `tests/`), switched Gate G23 step to `scripts/ast_test_inventory.py`, and added Playwright Chromium setup in CI.
- **S1.1.1 Sequential Verification & Gate Results (Local Closure Prior to CI Push):**
  - `s0_gate.py`: `PASSED`; `s1_gate.py`: `PASSED`; `s1_1_gate.py`: `S1_1_ACCEPTED`; `s1_1_1_gate.py --audit-only`: `S1_1_1_ACCEPTED` (`18/33` `SOURCE_VERIFIED`, `15/33` `REQUIREMENT_UNCONFIRMED`, `0/31` native reviewed).
  - `i18n_gate.py`: `LOCALIZATION_ACCEPTED` (`139` keys symmetric); `test_playwright_backend_restart_persistence.py`: `1 passed`.
  - Full `pytest tests/`: `743 passed, 0 failed` (`exit=0`); 13 Playwright suites: `127 passed, 0 failed` (`exit=0`); `scripts/security_audit_scanner.py`: `0` findings; `scripts/ast_test_inventory.py` (Gate G23): `PASS` (`86` files, `694` tests, `3186` assertions); `scripts/verify_deployment.py --in-process`: `all_passed=true`.
  - Evidence Artifacts: `reports/dv/s1_1_1_quality_audit.md`, `reports/dv/pilot_requirement_semantic_audit.csv`, `reports/dv/pilot_source_provenance_audit.csv`, `reports/dv/s1_1_1_test_results.json`, `reports/dv/gates/s1_1_1.json`.
  - **GitHub Actions CI Verification:** Passed (`conclusion: success`) at commit `40f23fc0264ef631c14e9bdbf860dcab856de0cc` — Run `https://github.com/atharva-pawar-dev/maharashtra-scheme-navigator/actions/runs/47500229412` (`Security Scan & AST Linting`, `Test Suite & AST Baseline Invariance (G23)`, and `Container Build & Verification` all `success`).

---

## 6. MSN-DV-IDENTITY-001 Applicant Identity Consistency Gate Closure

- **Root-Cause & Design Dossier:** `reports/dv/identity_gate_root_cause_and_design.md` (starting baseline `1c6a1712209d3aa5586636afbf16f5c9fd079306`).
- **Hard Identity Consistency Gate (`src/scheme_navigator/documents/identity_gate.py`, `domain/models.py`, `services/document_prep.py`, `api/main.py`, `static/index.html`):**
  - Added per-document `DocumentIdentityAssessment` (`IDENTITY_MATCHED`, `IDENTITY_MISMATCH`, `IDENTITY_REVIEW_REQUIRED`, `IDENTITY_UNCONFIRMED`, `IDENTITY_NOT_APPLICABLE`) and explicit `SubjectRole` (`applicant`, `household_or_family`, `parent_or_guardian`, `spouse`, `landowner_or_permitted_beneficiary`, `unknown`).
  - Symmetric, upload-order-independent comparison never treats `doc[0]` as an anchor and never auto-mutates `CitizenProfile` (`#btn-sync-profile-mismatch` and `syncProfileFromFirstDocument()` removed).
  - Conservative confirmation: missing DOB or missing `person_name` returns `IDENTITY_UNCONFIRMED`; same-name/different-DOB returns `IDENTITY_MISMATCH`; differing-names/same-DOB, cross-script Devanagari/Latin pairs, and minor spelling/phonetic variance request `IDENTITY_REVIEW_REQUIRED`.
  - Requirement satisfaction (`MATCHED_FOR_PREPARATION`), `mandatory_satisfied`, and `readiness_percentage` stay `0%` (`readiness_status = "IDENTITY_CONFLICT"`) when applicant documents conflict; type matching, document quality, identity consistency, requirement completion, and preparation readiness are reported separately.
  - Full 12-digit Aadhaar numbers are scrubbed across extractor outputs, assessments, findings, and browser DOM.
- **Verification Results:** `tests/test_identity_consistency_gate.py` (`13/13` passed), `tests/test_playwright_identity_consistency_gate.py` (`2/2` Chromium passed across both upload orders + restart + replacement/deletion), `ruff check src tests` (`0` errors), `scripts/i18n_gate.py` (`LOCALIZATION_ACCEPTED`), `scripts/dv_gates/s1_1_1_gate.py --audit-only` (`S1_1_1_ACCEPTED`), `scripts/security_audit_scanner.py` (`0` findings), `scripts/ast_test_inventory.py` (`PASS`: `88` files, `708` tests, `3292` assertions), and full `pytest tests/` (`758 passed, 0 failed`).
- **Acceptance Evidence Report:** `reports/dv/identity_gate_acceptance_evidence.md`.
