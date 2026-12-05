# MSN-DV-IDENTITY-001 — Root-Cause Report & Applicant Identity Consistency Gate Design

**Mission ID:** `MSN-DV-IDENTITY-001`  
**Repository:** `atharva-pawar-dev/maharashtra-scheme-navigator`  
**Branch:** `feat/dv-001`  
**Starting Baseline Commit:** `1c6a1712209d3aa5586636afbf16f5c9fd079306`  
**Date:** 2026-12-05  

---

## 1. Root-Cause Verification (Code Inspection Findings)

Inspecting `src/scheme_navigator/documents/audit.py`, `src/scheme_navigator/services/document_prep.py`, `src/scheme_navigator/domain/models.py`, `src/scheme_navigator/api/main.py`, `src/scheme_navigator/dv/slots.py`, and `static/index.html` confirmed the exact causal chain behind the identity-bypass defect:

### 1.1 How `compare_person_names()` works (`documents/audit.py:1049–1099`)
- Detects writing script via `_script_family()` (`latin`, `devanagari`, `mixed`, `other`); returns `("cross_script", None)` whenever scripts differ.
- Otherwise NFKC-normalizes, casefolds, collapses whitespace, and computes `JaroWinkler.normalized_similarity(left, right)`:
  - `score >= 0.88` -> `"match"` (note: `"Sunita Patil"` vs `"Sunita Patel"` scores `0.967 >= 0.88` and `"Sunita Ramesh Patil"` vs `"Suneeta Ramesh Patel"` scores `0.899 >= 0.88`, falsely returning `"match"` on minor spelling/surname differences)
  - `score < 0.88` with identical Latin `_phonetic_signature()` -> `"phonetic_review"`
  - otherwise -> `"mismatch"`
- Compares strings in isolation without `date_of_birth`, subject roles, or missing-name guards.

### 1.2 How cross-document name and DOB mismatches are generated (`documents/audit.py:1340–1428`, `services/document_prep.py:624–707`, `services/assessment.py:180–420`)
- `audit_extracted_documents()` pairs all documents with non-empty `person_name` -> emits `NAME_MISMATCH` (`severity="error"`), `NAME_MISMATCH_REVIEW` (`warning`), or `CROSS_SCRIPT_NAME_REVIEW` (`warning`), and checks `len({doc.date_of_birth}) == 1` across documents with `date_of_birth` -> emits `DOB_MISMATCH` (`error`).
- `prepare_intelligent_document_audit()` separately compares `doc.person_name` vs `profile.name` (`PROFILE_DOCUMENT_NAME_MISMATCH`, `severity="warning"`) and `doc.date_of_birth` vs `profile.age_years` (`AGE_DOB_MISMATCH`, `severity="warning"`).
- `LocalFallbackDocumentExtractor` (`documents/audit.py`) did not extract `date_of_birth` from `DOB: DD/MM/YYYY` lines (even on `name_mismatch_aadhaar.pdf`), leaving cross-doc DOB checks blind in fallback OCR mode.
- Neither layer knew **subject role** (applicant vs household/ration card vs deceased spouse vs parent/guardian vs landowner), nor did profile-mismatch findings block requirements.

### 1.3 How `_match_document_type()` determines document matching (`services/document_prep.py:504–570`)
- Evaluates only `document_type`, title/note keywords (`text_haystack`), and `OFFICIAL_ALTERNATIVE_DOCUMENTS`.
- In `detailed_reqs` (`759–765`) and fallback `scheme.required_documents` (`1010–1016`), it loops `for doc in extracted_documents` and picks the **first** document whose type matches (`break`), ignoring whether `doc` belongs to the intended applicant, another person, or has an identity conflict.

### 1.4 Why identity findings do not prevent requirement satisfaction (`services/document_prep.py:767–1139`)
- When `matched_doc` is found, `prepare_intelligent_document_audit()` ONLY checks:
  1. `is_purged` -> `EXPIRED_OR_STALE` / `REPLACEMENT_REQUIRED`
  2. `confidence < 0.50` -> `UNREADABLE`
  3. `valid_until < now` -> `EXPIRED` / `EXPIRED_OR_STALE`
  4. `valid_financial_year != target_financial_year` -> `FY_MISMATCH` / `REPLACEMENT_REQUIRED`
  5. `confidence < 0.75` (`detailed_reqs` only) -> **BUG:** sets `match_status = MATCHED` alongside `state = MANUAL_REVIEW_REQUIRED`
  6. Otherwise -> `match_status = MATCHED` (or `ALTERNATIVE_MATCHED`) and `state = MATCHED_FOR_PREPARATION`.
- Identity findings (`NAME_MISMATCH`, `DOB_MISMATCH`, `NAME_MISMATCH_REVIEW`, `CROSS_SCRIPT_NAME_REVIEW`, `PROFILE_DOCUMENT_NAME_MISMATCH`, `AGE_DOB_MISMATCH`), missing `person_name`, and missing `date_of_birth` are **never** checked before marking `MATCHED_FOR_PREPARATION`.
- Thus, a Caste Validity Certificate for Person A and an Aadhaar Card for Person B both pass type matching and BOTH become `MATCHED_FOR_PREPARATION`, with `NAME_MISMATCH` only appearing as a passive top-level warning in `conflicts_detected`.

### 1.5 How `mandatory_satisfied` and `readiness_percentage` are calculated (`services/document_prep.py:1208–1257`)
- `mand_satisfied = sum(1 for r in mand_reqs if r.match_status in {MATCHED, ALTERNATIVE_MATCHED} or r.state == MATCHED_FOR_PREPARATION)`
- `readiness_pct = int(mand_satisfied / mand_total * 100) if mand_total > 0 else 100`
- Because conflicted requirements kept `MATCHED` / `MATCHED_FOR_PREPARATION`, `mand_satisfied` counted them (`2/2 = 100%`), `all_mandatory_satisfied` stayed `True`, and `audit_summary` printed `"All N mandatory documents are present and validated. (Readiness: 100%)"`.

### 1.6 How the UI translates requirement states & profile conflicts (`static/index.html:4767–4980, 5100–5139`)
- Line `4810`: `if (stVal.includes('MATCH') || stVal === 'MATCHED' || ...)` renders every status containing the substring `MATCH` as **`✓ Matched for Application`** / `तपासले व जुळले` / `सत्यापित व मान्य` (even an `IDENTITY_MISMATCH` string would have matched `.includes('MATCH')`!).
- Line `4785`: `#btn-sync-profile-mismatch` calls `syncProfileFromFirstDocument()`, inviting the citizen to overwrite `state.profile.name` with `uploadedDocuments[0]` — treating the first uploaded document as an authoritative identity anchor and mutating citizen profile identity to match a conflicting file.
- Line `4978`: `#preparation-completion-card` unlocks purely on `report.all_mandatory_satisfied && state.uploadedDocuments.length > 0`.

---

## 2. Target Architecture & Gate Specification

### 2.1 Separate Data Models (`domain/models.py`, `documents/identity_gate.py`)
1. `SubjectRole(StrEnum)`: `applicant`, `household_or_family`, `parent_or_guardian`, `spouse`, `landowner_or_permitted_beneficiary`, `unknown`.
2. `DocumentIdentityStatus(StrEnum)`:
   - `IDENTITY_MATCHED`
   - `IDENTITY_MISMATCH`
   - `IDENTITY_REVIEW_REQUIRED`
   - `IDENTITY_UNCONFIRMED`
   - `IDENTITY_NOT_APPLICABLE`
3. `DocumentIdentityAssessment(BaseModel)`:
   - `document_id`, `document_type`, `expected_subject_role`, `role_basis`
   - `identity_status`, `extracted_fields_used` (masked/non-sensitive only; `\d{4}[- ]?\d{4}[- ]?\d{4}` strictly scrubbed)
   - `comparison_outcome`, `conflicting_document_ids`, `conflicting_fields`, `evidence_references`
   - `explanation`, `recommended_next_action`, `blocks_requirement_satisfaction`
4. `DocumentRequirementStatus` & `IntelligentDocumentPreparationReport` extensions:
   - Requirement-level: `expected_subject_role`, `document_type_matched`, `quality_passed`, `validity_passed`, `identity_status`, `identity_assessment`, `application_readiness_state`, `conflicting_document_ids`, `conflicting_fields`.
   - Report-level metrics (strictly separated): `identity_assessments`, `document_conflicts`, `document_type_metrics`, `document_quality_metrics`, `identity_consistency_metrics`, `requirement_completion_metrics`, `preparation_readiness_metrics`, `overall_identity_status`.

### 2.2 Subject Role Resolution (Conservative, Source-Backed)
- Explicit scheme requirement metadata (`subject_role` in requirement spec or DV slot notes/title) determines permitted non-applicant roles:
  - `Husband Death Certificate`, `Caste Certificate of SC/ST spouse` -> `spouse` (exempt from applicant personal name match -> `IDENTITY_NOT_APPLICABLE` unless conflicting against another spouse document).
  - `Ration Card`, `Yellow/Orange/Antyodaya Ration Card`, `BPL Card/Survey List`, `Family Income Certificate (household)` only when explicitly family/household -> `household_or_family`.
  - `Guardian Aadhaar`, `Death Certificates of Parents` -> `parent_or_guardian`.
  - Applicant personal documents (`Aadhaar Card`, `Caste Certificate`, `Caste Validity Certificate`, `Domicile Certificate`, `Disability Certificate`, `Income Certificate` default, `Bank Passbook`, student marksheets/fee receipts) -> `applicant`.
  - `document_type == "other"` / unrecognized ambiguous role without scheme evidence -> `unknown` -> `IDENTITY_REVIEW_REQUIRED`.

### 2.3 Order-Independent Identity Comparison Rules (No First-Doc Anchor)
Evaluated symmetrically across the **unordered set** of active applicant-subject documents plus confirmed `CitizenProfile`:
1. **Extracted Name Missing:** -> `IDENTITY_UNCONFIRMED` (unless an explicit DOB contradiction exists -> `IDENTITY_MISMATCH`). Never assume identity match without `person_name`.
2. **Cross-Document Contradiction (both conflicting docs marked!):**
   - Active applicant doc vs active applicant doc with `DOB_A != DOB_B` (even if names match) -> `IDENTITY_MISMATCH` on both docs.
   - Material name difference (`mismatch`) with differing DOB or without identical matching DOB -> `IDENTITY_MISMATCH` on both docs (`conflicting_document_ids` links both).
   - Material name difference (`mismatch`) with identical matching `DOB_A == DOB_B` -> `IDENTITY_REVIEW_REQUIRED` (manual review / gazette name-change proof).
   - Cross-script (`Devanagari` vs `Latin`), phonetic similarity (`phonetic_review`), or minor non-exact spelling variance (`0.80 <= JaroWinkler < 1.0`) -> `IDENTITY_REVIEW_REQUIRED` on both docs.
3. **Profile Comparison (Profile never auto-mutated; never uses doc[0] as anchor):**
   - `doc.date_of_birth != profile.date_of_birth` -> `IDENTITY_MISMATCH`.
   - `profile.name` materially differs from all uploaded docs (without cross-doc conflict) -> `IDENTITY_REVIEW_REQUIRED` (profile kept untouched).
   - `doc` age contradicts `profile.age_years` by `> 1` year -> `IDENTITY_REVIEW_REQUIRED` (or `IDENTITY_MISMATCH` if combined with name mismatch).
4. **Confirmed Match vs Unconfirmed:**
   - **Rule:** *Name match alone OR missing DOB is NOT confirmation.*
   - `IDENTITY_MATCHED` requires: non-empty normalized `person_name` AND corroborating `date_of_birth` matching either `profile.date_of_birth` OR at least one agreeing peer active document's `person_name` + `date_of_birth`, with **zero** unresolved name/DOB conflicts across all active applicant documents and profile.
   - Single or multiple docs with matching name(s) but missing `date_of_birth` (and no profile `date_of_birth`) -> `IDENTITY_UNCONFIRMED`.

### 2.4 Hard Requirement Acceptance Gate & UI Separation
- Requirement satisfies (`MATCHED_FOR_PREPARATION`) **iff**:
  `type_matched AND quality_passed AND validity_passed AND (identity_status in {IDENTITY_MATCHED, IDENTITY_NOT_APPLICABLE})`.
- `IDENTITY_MISMATCH` -> requirement state `INCONSISTENT_INFORMATION` (`match_status = CONFLICTING`), both conflicted requirements show conflict link, `mandatory_satisfied` excludes it, `all_mandatory_satisfied = False`, `readiness_status = "IDENTITY_CONFLICT"` (never `"READY"`).
- `IDENTITY_REVIEW_REQUIRED` / `IDENTITY_UNCONFIRMED` -> requirement state `MANUAL_REVIEW_REQUIRED` / `NEEDS_IDENTITY_CONFIRMATION` (mapped cleanly so legacy enum stays compatible), never counted in `mandatory_satisfied`, never shows green `"Matched for Application"`.
- UI (`static/index.html`): distinct trilingual badges (`Type Matched`, `Identity Consistent`, `Identity Mismatch — Replace Document`, `Identity Review Required`, `Identity Unconfirmed`), explicit conflict panel naming affected documents & fields without sensitive IDs, required mismatch message, removal of first-document profile auto-sync (`#btn-sync-profile-mismatch`), and 4-metric separation strip.
