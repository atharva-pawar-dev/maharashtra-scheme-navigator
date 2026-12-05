# MSN-DV-IDENTITY-001 — Applicant Identity Consistency Gate Acceptance Evidence

**Mission ID:** `MSN-DV-IDENTITY-001`  
**Repository:** `atharva-pawar-dev/maharashtra-scheme-navigator`  
**Branch:** `feat/dv-001`  
**Starting Baseline Commit:** `1c6a1712209d3aa5586636afbf16f5c9fd079306` (`S1_1_1_ACCEPTED`)  
**Scope Status:** Audit gate remediation complete; **S2 has NOT started** (no camera capture, new document storage, or upload redesign introduced).  

---

## 1. Executive Summary & Root-Cause Closure

Prior to this fix, `prepare_intelligent_document_audit()` in `src/scheme_navigator/services/document_prep.py` evaluated individual document types via `_match_document_type()` and freshness/confidence checks without gating requirement satisfaction (`MATCHED_FOR_PREPARATION`), `mandatory_satisfied`, or `readiness_percentage` on applicant identity consistency. As a result, uploading **Person A's Caste Validity Certificate** alongside **Person B's Aadhaar Card** raised passive warnings while still counting both requirements as matched and presenting `"Matched for Application"` badges and `100%` readiness in the UI (`static/index.html`).

A hard, order-independent, source-backed **Applicant Identity Consistency Gate** (`src/scheme_navigator/documents/identity_gate.py`) now sits between document extraction (`src/scheme_navigator/documents/audit.py`) and requirement acceptance (`src/scheme_navigator/services/document_prep.py`, `/dv/schemes/{scheme_id}/slots`, and `static/index.html`).

Detailed pre-edit forensics are recorded in [`reports/dv/identity_gate_root_cause_and_design.md`](identity_gate_root_cause_and_design.md).

---

## 2. Before vs. After Synthetic Worked Examples

### 2.1 Conflicting Applicants — Person A Caste Validity + Person B Aadhaar (`candidate-post-matric-sc`)

- **Citizen Profile:** `Priya Anand Shinde`, DOB `1998-04-10`, Category `SC`
- **Uploaded Document 1 (`doc_caste_a`):** `caste_validity_certificate` — Name: `Priya Anand Shinde`, DOB: `10/04/1998`
- **Uploaded Document 2 (`doc_aadhaar_b`):** `aadhaar_card` — Name: `Rajesh Mohan Kulkarni`, DOB: `15/08/1992`, Aadhaar Masked: `XXXX-XXXX-4321` (raw 12-digit number scrubbed)

| Dimension / Field | BEFORE (`1c6a171`) | AFTER (`MSN-DV-IDENTITY-001`) |
| :--- | :--- | :--- |
| Document Type Classification | Both matched (`caste_validity_certificate`, `aadhaar_card`) | Separate `document_type_metrics.matched >= 2`; UI shows Type Match badge (`Document type matched`) separately |
| Document Quality / Validity | Passed | Separate `document_quality_metrics.passed >= 2` |
| Cross-Document Identity Assessment | Passive warning only; not modeled per document | Both `doc_caste_a` and `doc_aadhaar_b` receive `DocumentIdentityAssessment(identity_status=IDENTITY_MISMATCH, blocks_requirement_satisfaction=True)` regardless of upload order (`[A, B]` or `[B, A]`) |
| Requirement `match_status` / `state` | Both `MATCHED` / `MATCHED_FOR_PREPARATION` (`"Matched for Application"`) | Both `INCONSISTENT_INFORMATION`; `application_readiness_state = "IDENTITY_MISMATCH"`; UI badge: `❌ Identity mismatch — replace the document` |
| `mandatory_satisfied` / `readiness_percentage` | Counted both (`2+`), `all_mandatory_satisfied=True` possible, up to `100%` | `mandatory_satisfied = 0`, `readiness_percentage = 0`, `all_mandatory_satisfied = False`, `readiness_status = "IDENTITY_CONFLICT"` |
| Profile Auto-Mutation | UI rendered `#btn-sync-profile-mismatch` (`syncProfileFromFirstDocument()`) | Removed; profile stays `Priya Anand Shinde` unchanged |
| Completion Card (`#preparation-completion-card`) | Visible when mandatory types matched | Hidden whenever `overall_identity_status != IDENTITY_MATCHED` or `readiness_status != PRE_AUDIT_COMPLETE` |
| PII Protection | Partial masking | Zero `\d{4}[- ]?\d{4}[- ]?\d{4}` full 12-digit Aadhaar patterns in extractor outputs, `identity_assessments`, `document_conflicts`, `conflicts_detected`, or browser DOM |

### 2.2 Separated Metrics & Readiness Calculation Examples

1. **Both Conflicting (`Priya` Caste Validity + `Rajesh` Aadhaar):**
   - `document_type_metrics`: `{"matched": 2, "total_requirements": N}`
   - `document_quality_metrics`: `{"passed": 2, "failed_or_low": 0}`
   - `identity_consistency_metrics`: `{"matched": 0, "mismatch": 2, "review_required": 0, "unconfirmed": 0, "not_applicable": 0}`
   - `requirement_completion_metrics`: `{"mandatory_satisfied": 0, "mandatory_total": N, "completion_percentage": 0}`
   - `preparation_readiness_metrics`: `{"readiness_percentage": 0, "readiness_status": "IDENTITY_CONFLICT", "all_mandatory_satisfied": False, "blocked_by_identity_conflict": True, ...}`

2. **Conservative Uncertainty Rules (No Unconfirmed Auto-Green):**
   - **Same name, missing DOB** (`"Priya Anand Shinde"` with `date_of_birth=None` and no DOB on profile): `identity_status = IDENTITY_UNCONFIRMED`; requirement state = `IDENTITY_UNCONFIRMED`; does NOT count toward `mandatory_satisfied`.
   - **Same name, differing DOB** (`"Priya Anand Shinde"`, DOB `1998-04-10` vs `1999-04-10`): `IDENTITY_MISMATCH`.
   - **Differing names, matching DOB** (`1998-04-10` vs `1998-04-10`): `IDENTITY_REVIEW_REQUIRED` (`MANUAL_REVIEW_REQUIRED`, `needs_human_audit=True`); does NOT count toward `mandatory_satisfied`.
   - **Cross-script / phonetic / minor spelling variance** (`"Priya Shinde"` vs `"प्रिया शिंदे"` or `"Sunita Patil"` vs `"Sunita Patel"`): `IDENTITY_REVIEW_REQUIRED`; never falsely auto-matched and never harshly labelled a hard mismatch without contradiction.
   - **Profile differs from consistent docs** (`profile.name = "Asha..."`, docs consistently `"Priya..."`): `IDENTITY_REVIEW_REQUIRED` (`needs_human_audit=True`); profile never overwritten.

3. **Legitimate Non-Applicant Subject Roles (Source-Backed Only):**
   - `spouse` (e.g., *Husband Death Certificate* / *Caste Certificate of SC/ST spouse* in eligible spouse-linked schemes): assigned `expected_subject_role = SubjectRole.SPOUSE`, `identity_status = IDENTITY_NOT_APPLICABLE`, permitted when type & quality pass without falsely failing for having a spouse's name.
   - `household_or_family` (e.g., *Ration Card*): assigned `SubjectRole.HOUSEHOLD_OR_FAMILY`, `IDENTITY_NOT_APPLICABLE`.
   - `parent_or_guardian` (e.g., *Death Certificates of Parents* / explicit guardian role): assigned `SubjectRole.PARENT_OR_GUARDIAN`, `IDENTITY_NOT_APPLICABLE`.
   - `unknown` (unrecognized `document_type == "other"` or ambiguous role without authoritative metadata): `SubjectRole.UNKNOWN` -> `IDENTITY_REVIEW_REQUIRED`.

4. **Replacement / Deletion Recovery (`v1 -> v2`):**
   - Replacing `Rajesh`'s Aadhaar with `Priya`'s Aadhaar (`v2`) or removing `Rajesh`'s Aadhaar cleanly recomputes identity consistency, clears `IDENTITY_CONFLICT`, persists recomputed `latest_audit` to SQLite across hard server restarts, and restores proportional satisfaction of Priya's matched mandatory requirements.

---

## 3. Diff Review Summary (All Modified & Created Files)

### Core Architecture & Application Logic
- **`src/scheme_navigator/domain/models.py`**: Added `SubjectRole`, `DocumentIdentityStatus`, and `DocumentIdentityAssessment`; extended `DocumentRequirementStatus` and `IntelligentDocumentPreparationReport` with explicit identity fields and separated metrics dimensions; added `caste_validity_certificate`, `disability_certificate`, `bank_passbook`, `ration_card` literals.
- **`src/scheme_navigator/documents/identity_gate.py`** *(new)*: Implemented symmetric, order-independent `assess_documents_identity()`, conservative `_evaluate_name_pair()`, `resolve_expected_subject_role()`, and `redact_sensitive_identifiers()`.
- **`src/scheme_navigator/documents/audit.py`**: Added `date_of_birth` (`DOB:` / `जन्म तारीख`) extraction, `caste_validity_certificate` & `bank_passbook` classification in `LocalFallbackDocumentExtractor`, and 12-digit ID redaction on masked certificate numbers.
- **`src/scheme_navigator/services/document_prep.py`**: Unified requirement evaluation into `_normalize_requirement_descriptors()`, `_select_candidate_document()`, and `_evaluate_requirement_item()`; enforced the hard identity consistency gate before allowing `MATCHED_FOR_PREPARATION` or incrementing `mandatory_satisfied` / `readiness_percentage`; populated separated metrics and `document_conflicts`.
- **`src/scheme_navigator/core/citizen_store.py`**: Serialized enum-bearing `document_fields` via `json.dumps(..., default=str)` in `save_scheme_document()`; exposed top-level `readiness_status` and `overall_identity_status` in `get_latest_scheme_audit()`.
- **`src/scheme_navigator/api/main.py`**: Updated `GET /dv/schemes/{scheme_id}/slots` to prevent false `OK` readiness when active scheme documents carry an `IDENTITY_MISMATCH`; updated `DELETE /canonical-schemes/{scheme_id}/documents/{document_id}` to recompute and persist `latest_audit`.
- **`static/index.html`**: Added trilingual identity badges (`.state-identity-mismatch`, `.state-identity-review`, `.state-identity-unconfirmed`, `.state-type-matched`), `#doc-separated-metrics`, and `#doc-identity-conflicts-box`; eliminated `.includes('MATCH')` false green rendering and removed auto-overwrite buttons (`#btn-sync-profile-mismatch` / `syncProfileFromFirstDocument()`); added editable DOB field in document review drawer; gated `#preparation-completion-card` on consistent identity.

### Test Suites & Fixture Alignment
- **`tests/test_identity_consistency_gate.py`** *(new)*: 13 focused unit & API tests verifying same-applicant matching, Person A vs Person B blocking mismatch, same-name/different-DOB mismatch, differing-names/same-DOB review, cross-script transliteration & spelling variance review, missing DOB/name non-confirmation, profile mismatch without profile mutation, subject role handling (`spouse`, `household_or_family`, `parent_or_guardian`, `unknown`), upload order invariance, delete/replace/restart recomputation, separated metrics, and Aadhaar redaction.
- **`tests/test_playwright_identity_consistency_gate.py`** *(new)*: Parametrized (`reverse_upload=False/True`) real-Chromium end-to-end Playwright journey with live Uvicorn + SQLite backend restart durability, EN/MR/HI localization checks, document replacement (`v1 -> v2`), deletion recomputation, and DOM PII redaction checks.
- **Existing test fixture updates (no weakened assertions):** Updated pre-identity fixtures that omitted matching `date_of_birth` or used inconsistent synthetic identities across documents in `tests/i18n/test_language_consistency.py`, `tests/test_application_assistance.py`, `tests/test_document_requirements_api.py`, `tests/test_document_retention_and_readiness.py`, `tests/test_document_review_overhaul.py`, `tests/test_playwright_15_citizen_journeys.py`, `tests/test_rc4_retention_and_readiness_math.py`, `tests/test_scheme_diverse_document_requirements.py`, and `tests/test_sqlite_persistence_and_replacement.py`.

---

## 4. Verification & Gate Results (All Executed After Final Code Edit)

| Check / Command | Scope | Result |
| :--- | :--- | :--- |
| `pytest tests/test_identity_consistency_gate.py tests/test_playwright_identity_consistency_gate.py -v` | 13 unit/API + 2 Chromium restart/order Playwright tests | **15 passed, 0 failed** (`85.80s`) |
| `pytest tests/i18n/ -v` | EN/MR/HI localization & browser E2E checks (L1–L10) | **10 passed, 0 failed** (`53.96s`) |
| `ruff check src tests` | Python static lint across `src/` and `tests/` | **All checks passed (`exit 0`)** |
| `python scripts/i18n_gate.py` | 139 symmetric keys + markup + i18n Playwright battery | **`LOCALIZATION_ACCEPTED` (`10 passed`, `exit 0`)** |
| `python scripts/dv_gates/s1_1_1_gate.py --audit-only` | 10-pilot semantics, provenance, & copy review invariance | **`S1_1_1_ACCEPTED` (`exit 0`, SHA `b1a9...208b` preserved)** |
| `python scripts/security_audit_scanner.py` | Static AST security scan across `src/` | **67 files scanned, `0` findings (`exit 0`)** |
| `python scripts/ast_test_inventory.py` | Gate G23 non-weakening test baseline audit | **PASS (`88` files, `708` tests, `3292` assertions)** |
| `python scripts/verify_deployment.py --in-process` | Health, readiness, security headers, schemes, session cookie | **`all_passed: true` (`exit 0`)** |
| `pytest tests/ --tb=short -q` *(full suite run alone)* | Complete unit, API, invariant, DV, i18n & Playwright suite | **758 passed, 0 failed in `365.95s`** (`exit 0`) |

---

## 5. Non-Start Attestation (Slice S2 Scope Boundary)

Per `MSN-DV-001` governance rules:
- Slice S2 (camera capture, live webcam/mobile photo UX inside Your Papers, new OCR pipeline rewrites, or new binary document storage) has **NOT been started**.
- Existing scheme catalogue (`data/catalogue/schemes.json`), canonical scheme IDs, `S1_1_1_ACCEPTED` provenance rules, and all 13 DV laws (`tests/dv/test_law_tripwires.py`) remain intact.
