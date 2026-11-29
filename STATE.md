# Application State Ledger (STATE.md)
**Project:** Maharashtra Scheme Navigator  
**Last Updated:** 2026-11-29T17:02:00+05:30  
**Active Execution Program:** MSN-DV-001 / S1.1 — Real Citizen Integration: Your Papers (`S1_1_ACCEPTED`)  
**Governing Standard:** Evidence-Gated · Human-Governed · UI-First · Self-Auditing · Resumable  
**Git Branch:** `feat/dv-001`  
**Base Baselines:** Merged `5315441` (`origin/feat/dv-001` `852f374` + local `828fec4`), `dv-baseline` (`6d4495d`), `project-final-accepted` (`7adb0f9`)  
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
- **DV & Integration Test Evidence:**
  - `scripts/dv_gates/s0_gate.py`: PASSED (`13` laws, `10` Age-Inclusion Playwright, `31/31` copy strings)
  - `scripts/dv_gates/s1_gate.py`: PASSED (`9` slot/model tests, `12/12` live-server Playwright `J4.1`–`J4.11` + Aaji)
  - `tests/dv/test_s1_1_slots_api.py`: `6/6` PASSED
  - `scripts/i18n_gate.py`: `LOCALIZATION_ACCEPTED` (`139` symmetric `I18N_PAGE` keys, `10/10` i18n Playwright tests)
  - `reports/dv/s1_1_api_ui_parity.json`: `11/11` live schemes exact DOM/API parity + safe `404`
  - Clean full `pytest tests/` run: `741 passed, 1 failed` (`tests/test_playwright_backend_restart_persistence.py` pre-existing MSN-I18N-001 Marathi `'v2 (सक्रिय)'` vs `'v2 (Active)'` assertion mismatch preserved per Rules 5 & 6).
- **S2 Boundary:** Camera capture, new document upload/OCR pipelines, and S2 storage remain unstarted.
