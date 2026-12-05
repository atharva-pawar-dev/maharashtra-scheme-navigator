# Progress Tracker: Verified Catalogue v2 & Document Review Overhaul (PROGRESS.md)
**Last Updated:** 2026-12-05T15:20:00+05:30  
**Active Phase:** MSN-DV-IDENTITY-001 — Applicant Identity Consistency Gate (Base S1.1.1 CI Commit: `1c6a1712209d3aa5586636afbf16f5c9fd079306`)  
**Branch:** `feat/dv-001`  
**Milestone Tags:** `rc4-accepted`, `sc-m0-accepted`, `sc-g1-accepted`, `sc-g2-accepted`, `project-final-accepted`, `dv-baseline`

---

## 0. TRIMURTI Scheme Universe Intelligence & Final Completion Ladder

| Milestone | Target Scope | Status | Audit Score / Evidence |
| :--- | :--- | :---: | :--- |
| **SC-M0** | Baseline, Safety & Overclaim Prevention | **PASS** | 64.8/100 Honest Baseline; 621 pytest tests, 19 Playwright tests, 12 canaries; Thin-rule lint & DB attestations active. |
| **SC-G1** | P0 High-Impact Scheme Depth | **PASS** | **69.74/100 Scorer v1**; 17 Appendix E dossiers, 17 review packets, dedicated exclusion pass, `/governance/review-queue` API, trilingual search & decision-ready UI badges, 6-test Five-Citizen Playwright acceptance suite. |
| **SC-G2** | Complete Universe & Department Reconciliation | **PASS** | **76.65/100 Frozen Scorer v1**; 137 official authorities mapped (Snapshot `U-20261120`), 142 candidates reconciled across 9 dispositions, canonical catalogue expanded to 88 schemes (14 newly integrated candidates), 135 source URLs verified, 19-test Playwright acceptance suite passing, Reviewer UI Universe Dashboard live. |
| **TRIMURTI v4 (FINAL)** | Complete Product Integration, Verification & Release | **PASS** | **100.0% ACCEPTED (55/55 Requirements)**; 20-test Master Acceptance suite (`test_playwright_trimurti_v4_acceptance.py`) covering Journeys A–J and Personas 1–10; Prerequisite DAG; Document Auditor; Application handoff; Reviewer Governance; 12/12 mutation canaries caught; 655+ pytest passing. |

---

---

## 1. Scheme Counts by Verification & Coverage Tier

| Metric | Target | Final Release Status | Gate Result |
| :--- | :--- | :--- | :--- |
| **Total Schemes Catalogued** | 85+ | **89 schemes (88 canonical + 1 demo fixture)** | **PASS** |
| **Discovered Candidate Register** | 120+ | **142 candidates reconciled across 9 dispositions** | **PASS** |
| **Official Authorities Universe** | 100+ | **137 authorities mapped in Snapshot U-20261120** | **PASS** |
| **Tier A (Flagship / Full Verification)** | 15+ fully verified | **17 schemes (100% verified quotes)** | **PASS** |
| **Tier B (Municipal / Secondary)** | 10+ | **27 schemes (PMC, PCMC, BMC, TMC, NMMC, etc.)** | **PASS** |
| **Tier C (Discovered / Exploratory)** | Remainder | **44 schemes (explicitly unverified / limited)** | **PASS** |
| **Schemes with Residency-Only Rules** | 0 in Tier A / B | **0 schemes** | **PASS** |
| **Schemes with < 2 Substantive Criteria** | 0 in Tier A / B | **0 schemes** | **PASS** |
| **Schemes with Verbatim Sourced Quotes** | 100% of Tier A | **100% of Tier A criteria verified against data/raw/** | **PASS** |
| **Document Consistency Checks** | Mismatch + Expiry | **Income mismatch, Caste mismatch, Expiry, Unreadable** | **PASS** |
| **Official Source Links Verified** | 100+ URLs | **135 unique URLs audited with latency & error classes** | **PASS** |
| **Regression Test Invariance** | 0 Regressions | **635+ Pytest + 44 Playwright Browser PASSED** | **PASS** |
| **Canary Mutation Detection** | 12/12 caught | **12/12 Individual Appendix H5 Canaries Caught** | **PASS** |

---

## 2. Phase Completion Status

- [x] **Phase 0: Read-Only Audit & Baseline Analysis** (Completed 2026-11-18)
  - Baseline pytest suite verified: 518 tests collected.
  - Criteria distribution mapped across all 75 canonical schemes.
  - Deliverables: `reports/audit.md`, `DECISIONS.md`, `PROGRESS.md`, `CHANGELOG.md`.

- [x] **Phase 1: Contract-First Data Model** (Completed 2026-11-18)
  - Canonical Profile Vocabulary registry (`profile_vocabulary.py`).
  - Pydantic v2 domain models (`SchemeV2`, `Criterion`, `DocRequirement`, `SourceEvidence`, `LegalBasis`, `BenefitDetails`).
  - JSON Schema export: `schemas/catalogue_v2.json`.
  - SQLite Migration 2 (`catalogue_v2_provenance_and_rules`) implemented and verified.

- [x] **Phase 2 & 3: Source Crawl, Cache & Verbatim Quote Verification** (Completed 2026-11-18)
  - Built raw source caching infrastructure (`raw_cache.py`) managing `data/raw/`.
  - Cached 17 raw Government Resolutions and central guidelines with SHA-256 digests.
  - Programmatic substring verification of original Marathi quotes against raw files.

- [x] **Phase 4: Structured Data Compilation & Audit Dossier** (Completed 2026-11-18)
  - Generated `data/catalogue/schemes.json`, `schemes.csv`, `schemes.xlsx`, `discovery_index.csv`.
  - Audited 75 schemes with geographic isolation in `docs/catalogue/catalogue_integrity_audit.md`.

- [x] **Phase 5: Document Review Overhaul & Readiness Engine Rebuild** (Completed 2026-11-18)
  - Rebuilt Document Auditor with multi-page PDF support, magic-byte validation, and local deterministic fallback.
  - Implemented 9 consistency & verification checks (`PROFILE_DOCUMENT_INCOME_MISMATCH`, `EXPIRED_OR_STALE`, etc.).
  - Added inline controls (`[Confirm / Correct Extracted Value]`, `[Update My Profile to Match Document]`, `[Replace Document]`).
  - Implemented mathematical `ReadinessEngine` with dynamic reactive invalidation.
  - Synthetic Fixture Generator: `tests/fixtures/generate_synthetic_documents.py` (9 watermarked specimens).

- [x] **Phase 6: 15 Mandatory End-to-End Playwright Browser Journeys** (Completed 2026-11-18)
  - Executed and passed all 15 journeys in `tests/test_playwright_15_citizen_journeys.py`.
  - Total browser tests: 46 passed (0 failed).

- [x] **Phase 7: RC2 Forensic Acceptance & Hard Restart Invariance** (Completed 2026-11-19)
  - SQLite Migration 4: durable document and audit history schema across hard server restarts.
  - Non-destructive document replacement lineage ($v1 \to v2$) with hash and reason tracking.
  - Tagged `rc2-forensic-accepted` at commit `f10a0a0`.

- [x] **Phase 8: RC3 Document Intelligence, Scheme Coverage & Citizen Trust Hardening** (Completed 2026-11-19)
  - Multimodal document processing distinguishing `SEARCHABLE_PDF`, `SCANNED_PDF`, `PHOTOGRAPH`, `IMAGE`.
  - Image quality rejection: resolution < 250px (`LOW_RESOLUTION_IMAGE`) and blur variance < 45.0 (`IMAGE_EXCESSIVE_BLUR`).
  - Devanagari numerals (`०-९`), currency, and FY extraction; separated OCR uncertainty from rule failures.
  - Multi-page missing page detection (`MISSING_PAGE_IN_SEQUENCE`).
  - Scheme-diverse document requirement coverage across 12 families (`docs/quality/scheme_diverse_document_coverage.md`).
  - SQLite Migration 5 triggers enforcing append-only immutability on document content, hashes, and audit history.
  - 24-hr retention ceiling purge with reactive readiness invalidation and localized re-upload notices in EN, MR, HI.
  - Normalized eligibility status `MEETS_VERIFIED_CRITERIA` with fail-closed protection for demo fixtures.
  - Exact trilingual symmetry across 112 keys in `static/index.html` verified via Playwright in Chromium.
  - Full test suite: **606/606 tests passing**, **12/12 canaries caught**.
  - Tagged `rc3-hardened`.

- [x] **Phase 9: RC4 Real-World Document Intelligence & Citizen Trust Acceptance** (Completed 2026-11-19)
  - Verified 6 document processing routes end-to-end: Searchable PDF, Scanned PDF (Tesseract OCR), Multi-page with gap detection, Mobile phone photo (EXIF orientation), Low-contrast official scan handling, and Trilingual extraction (EN, MR, HI).
  - Field-level ground truth accuracy: 64/64 fields matched across Marathi, Hindi, and English specimens with 0 false rejections on readable low-contrast scans.
  - Scheme-diverse document coverage: 12/12 scheme families executed end-to-end through discovery, requirements, upload, OCR, persistence, readiness, and official handoff (`reports/rc4_scheme_diverse_journey_evidence.json`).
  - Proportional readiness math: Verified monotonic, non-collapsing score adjustments ($N \to N-1$, 100% $\to$ 80% $\to$ 60%) upon purge of individual documents, with valid ANY_OF alternate requirements logic.
  - Staged DPDP commencement vs IT SPDI Rules 2011 distinction established across 7 data classes with concrete retention policies (`reports/rc4_retention_and_privacy_audit.md`).
  - Trilingual UI & notices: Full 112-key parity across English, Marathi, Hindi with Devanagari numeral conversions and localized expiry notifications.
  - Full regression test suite: **613/613 Pytest tests passing**, **47/47 Playwright browser tests passing**, **12/12 canaries caught**.
  - Milestone Tag: `rc4-accepted`.

- [x] **Phase 10: TRIMURTI Milestone SC-M0 — Baseline, Safety & Overclaim Prevention** (Completed 2026-11-20)
  - Enforced 7 hard architectural safeguards preventing overclaims and AI self-authorization.
  - Implemented Thin-Rule Protection (`thin_rule_lint.py`) failing closed schemes with < 2 substantive criteria or residency-only rules (Invariant I-07).
  - Built SQLite-backed Attestation Store (`attestation_store.py`) enforcing server-side human reviewer role check and binding approvals to rule set SHA-256 hashes (Invariants I-04, I-05, I-06).
  - Audited 64 official government links & GRs (`reports/source_link_health_report.md`).
  - Implemented 10-dimension auditable quality scorecard (`scorer.py`) deriving an honest baseline score of **64.8 / 100** (`reports/scheme_coverage_scorecard.md`).
  - Integrated public trilingual error reporting (`#modal-report-issue`) directly into citizen UI with immutable audit logging (`tests/test_playwright_scheme_issue_reporting.py`).
  - Authored comprehensive catalogue documentation: Universe Scope (`U-20261120`), Department Source Inventory (32 departments), Provenance Matrix, Lifecycle Register, Canonical Reconciliation, and Rule Completeness Register.
  - Test Suite: **621/621 Pytest tests passing**, **19/19 Playwright browser tests passing**, **12/12 canaries caught**.
  - Milestone Tag: `sc-m0-accepted`.

- [x] **Phase 11: MSN-DV-001 S0, S1 & S1.1 Real Citizen Integration (`Your Papers`)** (Completed 2026-11-29 at commit `c2c37f3fc9fdf987270688ffcc025fc7d00eb239`)
  - Reconciled local `828fec4` and `origin/feat/dv-001` (`852f374`) cleanly via merge commit `5315441`.
  - Enforced session-authoritative profile & persisted SQLite `citizen_scheme_documents` mapping in `GET /dv/schemes/{scheme_id}/slots` (`src/scheme_navigator/dv/slots.py`, `src/scheme_navigator/api/main.py`).
  - Integrated `/dv/schemes/{scheme_id}/papers` into Eligibility Results, Details Modal, `#view-prepare`, and `#view-documents` via `openYourPapers(schemeId)` per `docs/adr/dv-002-your-papers-route-and-spa-integration.md`.
  - Refactored `static/dv_papers.html` and `static/dv_design_kit.js` to be 100% live API-driven with dynamic `N of M` / unconfirmed headlines, stale-request guards, trilingual in-place switching (`sn_language`), and Aaji ergonomic compliance.
  - Verified `S1_1_ACCEPTED` in `scripts/dv_gates/s1_1_gate.py` (`50/50` DV unit/API/Playwright checks, `11/11` live API-UI parity, `139` symmetric `I18N_PAGE` keys, zero S2 features implemented); full-suite run recorded `741 passed, 1 failed` (`test_playwright_backend_restart_persistence.py` pre-existing Marathi badge localization mismatch).

- [x] **Phase 12: MSN-DV-001 S1.1.1 Final Quality, Provenance & CI Closure** (Completed & CI-Verified 2026-12-05 at commit `40f23fc0264ef631c14e9bdbf860dcab856de0cc`)
  - Closed localized badge regression in `tests/test_playwright_backend_restart_persistence.py` across Marathi (`v2 (सक्रिय)` / `v1 (बदललेले)`), English (`v2 (Active)` / `v1 (Superseded)`), and Hindi (`v2 (सक्रिय)` / `v1 (प्रतिस्थापित)`) pre/post restart while keeping app default language `mr`.
  - Audited all 10 pilot schemes (`33` requirement slots) in `src/scheme_navigator/dv/slots.py`: added `DOC-DISABILITY-CERT` v1.0.0 (`EXTENDED_DOCTYPES`), fixed `SLOT-VAYO-DISABILITY`, added `SLOT-IGNDPS-DISABILITY` (`>=80%`), fixed `SLOT-EBC-RATION` (`OPTIONAL`), reclassified `SLOT-OBC-INCOME` (`CONFLICTING` `POL-OBC-01`), removed unsupported alternatives/bare homepages, and verified `18/33` `SOURCE_VERIFIED` slots + `15/33` conservative `REQUIREMENT_UNCONFIRMED` slots in `reports/dv/pilot_requirement_semantic_audit.csv` & `reports/dv/pilot_source_provenance_audit.csv`.
  - Corrected `src/scheme_navigator/dv/strings.py` & `reports/dv/STATE.json` copy review provenance from `native_reviewed` (`1.0`) to honest `native_review_pending` (`0/31` reviewed, `0.0`).
  - Repaired `.github/workflows/ci.yml` branch triggers (`feat/dv-001`, `main`, `release/*`), `pyproject.toml`, and Ruff cleanliness (`0` errors across `src/` and `tests/`).
  - Sequential Verification Results (`reports/dv/s1_1_1_test_results.json`): `S0` PASSED, `S1` PASSED, `S1.1` `S1_1_ACCEPTED`, `S1.1.1` audit `S1_1_1_ACCEPTED`, `LOCALIZATION_ACCEPTED`, restart persistence `1/1`, full `pytest tests/` `743 passed, 0 failed`, 13 Playwright suites `127 passed, 0 failed`, Security Scan `0` findings, Gate G23 `PASS` (`86` files, `694` tests, `3186` assertions), in-process deploy `all_passed=true`.
  - GitHub Actions CI (`feat/dv-001`): `success` (`47500229412` at commit `40f23fc0264ef631c14e9bdbf860dcab856de0cc`, all 3 jobs `success`: `Security Scan & AST Linting`, `Test Suite & AST Baseline Invariance (G23)`, `Container Build & Verification`).

- [x] **Phase 13: MSN-DV-IDENTITY-001 Applicant Identity Consistency Gate Closure** (Completed 2026-12-05 atop base `1c6a1712209d3aa5586636afbf16f5c9fd079306`)
  - Implemented explicit per-document `DocumentIdentityAssessment` (`IDENTITY_MATCHED`, `IDENTITY_MISMATCH`, `IDENTITY_REVIEW_REQUIRED`, `IDENTITY_UNCONFIRMED`, `IDENTITY_NOT_APPLICABLE`) and conservative `SubjectRole` (`applicant`, `household_or_family`, `parent_or_guardian`, `spouse`, `landowner_or_permitted_beneficiary`, `unknown`) in `src/scheme_navigator/domain/models.py` and `src/scheme_navigator/documents/identity_gate.py`.
  - Enforced hard identity gating across `src/scheme_navigator/services/document_prep.py`, `src/scheme_navigator/api/main.py` (`/dv/schemes/{scheme_id}/slots` & `DELETE`), and `static/index.html`: conflicting applicants (e.g., Person A Caste Validity + Person B Aadhaar) cannot satisfy requirements (`0%`, `IDENTITY_CONFLICT`, separated metrics, zero auto-overwrite of citizen profile, zero `.includes('MATCH')` false greens, zero full Aadhaar exposure).
  - Verified cleanly via `tests/test_identity_consistency_gate.py` (`13/13`), `tests/test_playwright_identity_consistency_gate.py` (`2/2` Chromium across both upload orders + restart + replacement/deletion), `ruff check src tests` (`0` errors), `i18n_gate.py` (`LOCALIZATION_ACCEPTED`), `s1_1_1_gate.py --audit-only` (`S1_1_1_ACCEPTED`), Security Scan (`0` findings), Gate G23 `PASS` (`88` files, `708` tests, `3292` assertions), and full `pytest tests/` (`758 passed, 0 failed`).
  - Evidence Artifacts: `reports/dv/identity_gate_root_cause_and_design.md`, `reports/dv/identity_gate_acceptance_evidence.md`.
