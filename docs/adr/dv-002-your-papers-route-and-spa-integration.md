# ADR dv-002: Integrating "Your Papers" (`/dv/schemes/{scheme_id}/papers`) with Eligibility Results and Existing SPA Views

## Status
ACCEPTED (MSN-DV-S1.1)

## Context
The existing citizen portal (`static/index.html`) is a single-page application (SPA) serving `/`, `/explore`, `/interview`, `/results`, `/progress`, `/workspace/{scheme_id}`, and `/workspace/{scheme_id}/documents`. Its `#view-documents` view (`openDocumentAuditor(schemeId)`) powers the legacy Document Auditor upload/OCR/audit lifecycle, which is covered by 15 end-to-end Playwright journeys, trilingual consistency tests (`tests/i18n/test_language_consistency.py`), and `tests/test_browser_document_auditor_journey.py`.

Meanwhile, Slice 1 introduced the two-layer `DocTypeProfile` + `RequirementSlot` engine (`src/scheme_navigator/dv/slots.py`) and an Aaji-first "Your Papers" template (`static/dv_papers.html`) served at `GET /dv/schemes/{scheme_id}/papers`, which was previously disconnected from the citizen journey and contained hardcoded demonstration slots.

## Decision
1. **Preserve `/dv/schemes/{scheme_id}/papers` as the dedicated, Aaji-first "Your Papers" page served by FastAPI (`static/dv_papers.html`)** with `/static/dv_design_kit.css` and `/static/dv_design_kit.js`, rather than replacing `#view-documents` in-place or embedding an iframe.
2. **Connect Eligibility Results and Scheme Workspace directly to Your Papers** via `openYourPapers(schemeId)` on every eligible, partial, needs-information, and review card in `#view-results`, inside the Scheme Details modal, in `#view-prepare`, and in `#view-documents` (which also displays a live slot-coverage summary strip from `GET /dv/schemes/{scheme_id}/slots`).
3. **Preserve `openDocumentAuditor(schemeId)` -> `#view-documents`** for the existing "Check My Documents" upload/OCR workspace so all existing Document Auditor Playwright journeys and MSN-I18N-001 localization tests remain intact without regression.
4. **Preserve full citizen continuity across SPA <-> Your Papers navigation**:
   - The same HTTP-only `sn_session` cookie identifies the citizen session on both routes (no second session is minted, and `citizen_progress` is never reset).
   - `localStorage['sn_language']` remains the single authoritative locale key (`en`, `mr`, `hi`), keeping language synchronized across views.
   - `sessionStorage['scheme_nav_session']` preserves `selectedSchemeId`, `threadId`, `interviewMode`, `targetSchemeId`, `results`, `runResults`, and `profile` across navigation to `/dv/schemes/{scheme_id}/papers` and back to `/results` or `/workspace/{scheme_id}/documents`.

## Alternatives Considered
- **Replacing `#view-documents` completely with `dv_papers.html`:** Rejected because S1.1 explicitly excludes implementing new upload/OCR/capture (S2 scope), and existing Playwright regression suites (`test_playwright_15_citizen_journeys.py`, `test_browser_document_auditor_journey.py`, `tests/i18n/test_language_consistency.py`) test `#view-documents` DOM IDs and upload workflows.
- **Embedding `dv_papers.html` inside an `<iframe>`:** Rejected due to `X-Frame-Options: DENY` / `frame-ancestors 'none'` security headers, accessibility/focus-trap risks, and explicit mission prohibition on iframe-only integration.

## Cost of Reversal
Low. `openYourPapers(schemeId)` and `/dv/schemes/{scheme_id}/papers` are cleanly decoupled; once S2–S6 deliver full capture, confirm-with-crop, and remediation inside the DV flow, `#view-documents` can be retired or unified behind the same route without breaking backend slot contracts.
