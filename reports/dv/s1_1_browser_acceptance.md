# MSN-DV-S1.1 Browser Acceptance Report

**Mission:** `MSN-DV-S1.1`  
**Server Mode:** Live in-process FastAPI `uvicorn` over loopback HTTP (`http://127.0.0.1:{free_port}`)  
**Static File Shortcuts (`file://`):** None  
**API Route Stubbing (`page.route` / `route.fulfill`):** None

---

## 1. J4.1–J4.11 & Aaji Accessibility Suite (`tests/dv/test_j4_checklist_logic.py`)

| Test Case | Scope Covered | Observed Result |
|---|---|---|
| `test_j4_1_real_eligibility_to_your_papers_pilot_a` | Real `/profile` + `#btn-evaluate-now` -> `.btn-your-papers` -> `scheme-mukhyamantri-vayoshri` | **PASSED** (`need 4 papers`, `have 0`, 4 applicable slots) |
| `test_j4_2_pilot_scheme_b_distinct_slots_no_leakage` | Switch from Vayoshri to `scheme-namo-shetkari-maha-samman` with zero Vayoshri slot leakage | **PASSED** (`SLOT-NSMS-IDENTITY`, `SLOT-NSMS-BANK`) |
| `test_j4_3_alternatives_and_dont_have_guidance` | `#dont-have-btn` reveals `#how-to-get-card`; persisted `DOC-DOMICILE-CERT` satisfies Age & Identity without demanding Aadhaar | **PASSED** |
| `test_j4_4_persisted_multi_purpose_and_unknown_doc_honesty` | Multi-purpose Domicile covers 2 slots (`N=2`, counted once per need); persisted `unknown` stays in `#existing-docs-list` as uncounted | **PASSED** |
| `test_j4_5_conditional_applicability_states_from_session_profile` | Real `/profile` updates verify `has_disability` `None` (`UNKNOWN`, `M=4`), `True` (`M=5`), and `False` (`NOT_APPLICABLE`, `M=4`) | **PASSED** |
| `test_j4_6_non_pilot_scheme_honest_unconfirmed` | Non-pilot canonical scheme displays `REQUIREMENT_UNCONFIRMED` confirmation-pending UI (never fake 0-of-4) | **PASSED** |
| `test_j4_7_trilingual_in_place_switching_and_terminology_ladder` | In-place `mr` -> `hi` -> `en` switching on same scheme URL with `sn_language` sync and zero bare `"verified"` | **PASSED** |
| `test_j4_8_reload_and_back_navigation_preserve_context` | Page reload & `#top-back-btn` -> `/results` preserve `sn_session`, `selectedSchemeId`, eligibility results, and `hi` language | **PASSED** |
| `test_j4_9_invalid_scheme_safe_404_experience` | Unknown scheme returns HTTP `404` and renders safe localized recovery UI without raw JSON or fake slots | **PASSED** |
| `test_j4_10_api_ui_parity_across_multiple_schemes` | Real `/slots` API response vs DOM attributes match 1:1 across pilot + non-pilot schemes | **PASSED** |
| `test_j4_11_stale_overlapping_requests_never_overwrite_latest` | Delayed real-HTTP `fetch` promises verify stale scheme (`vayoshri`) and stale language (`hi`) never overwrite latest selection | **PASSED** |
| `test_j4_aaji_mobile_zoom_touch_targets_and_read_aloud` | Viewports `320x568`, `360x640`, `390x844`, `1366x768`, `A++` (`1.5x`) zoom zero overflow, targets `>=48px`, primary CTA `>=56px`, focus ring `>=3px`, Devanagari line height, `#dv-read-aloud` | **PASSED** |

---

## 2. Regression & Localization Browser Suites
- `tests/dv/test_age_inclusion_battery.py`: **10/10 PASSED**
- `tests/i18n/test_language_consistency.py` & `scripts/i18n_gate.py`: **10/10 PASSED**, **`139 keys, symmetric=True` (`LOCALIZATION_ACCEPTED`)**
- `tests/test_browser_document_auditor_journey.py`: **4/4 PASSED**
- `tests/test_playwright_15_citizen_journeys.py`: **15/15 PASSED**
- `tests/test_trilingual_parity.py`: **3/3 PASSED**
- `tests/dv/s1_1_api_ui_parity.json` (`reports/dv/s1_1_api_ui_parity.json`): **11/11 live schemes exact DOM/API match + 404 safe check**
- **Known Pre-Existing Baseline Note:** `tests/test_playwright_backend_restart_persistence.py::test_browser_restart_durability_and_document_replacement` failed in the full repository run due to a pre-existing mismatch from commit `828fec4` (MSN-I18N-001 localized the Marathi badge from `'v2 (Active)'` to `'v2 (सक्रिय)'`). Both MSN-I18N-001 and existing test files were preserved unmodified.
