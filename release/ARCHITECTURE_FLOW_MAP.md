# Maharashtra Scheme Navigator — Architecture & Public Exposure Flow Map

## 1. End-to-End Subsystem Flows

1. **Catalogue & Canonical Registry Load (`src/scheme_navigator/services/catalog.py`)**:
   - `SchemeCatalog` loads JSON/runtime schemes (`SchemeCatalog.for_runtime`).
   - `CanonicalCatalogService._load()` reads `data/catalogue/schemes.json` (`88` records) and reconciles against `data/source_registry/canonical_schemes.json` (`89` records), `data/demo/schemes.json`, and `data/candidates/candidate_schemes.json`.
   - **Observed T0 Defects at Baseline (Resolved in Step 4 `@ 142ac92`):** `CanonicalCatalogService._load()` previously promoted `verified_primary` into synthetic `RuleEvidence` (`LEGAL_APPROVED`), synthesized official approver titles (`H-01`), placeholder GR numbers (`H-02`), generic scheme portal URLs (`H-03`), `"Aadhaar Card"` default documents (`H-05`), `"APPLICATION_WINDOW_OPEN"`, and `datetime.now(UTC)` approval timestamps.
2. **Source Registry Validation (`src/scheme_navigator/source_registry/models.py`, `registry.py`, `lifecycle_monitor.py`)**:
   - `CanonicalSchemeRecord` stores canonical metadata, sources, and publication states.
   - **Observed T0 Defects at Baseline (Resolved in Step 4 `@ 142ac92`):** `CanonicalSchemeRecord.model_post_init()` previously synthesized fallback portal references with hardcoded retrieval timestamps and empty-input SHA-256 placeholders (`H-04`), plus open-window/availability defaults (`H-05`).
3. **Search, Ranking & Discovery (`api/main.py`, `canonical-schemes`, `schemes`)**:
   - `GET /schemes`, `GET /canonical-schemes`, `GET /canonical-schemes/{scheme_id}`, `GET /canonical-schemes/{scheme_id}/factsheet`, `GET /local-governments/corporations/{corp_id}/schemes`.
4. **Guided Interview & Session State (`agents/interview_store.py`, `api/main.py`, `citizen_store.py`)**:
   - `POST /interview/start` (`DISCOVERY` vs `FOCUSED_SCHEME`, `fresh_start`), `POST /interview/answer`, `GET /interview/{thread_id}`, `GET /interview/{thread_id}/results`, persisted via SQLite (`interviews.sqlite3`, `citizen_profiles.sqlite3`) or PostgreSQL (`DATABASE_URL=postgresql://...`).
5. **Eligibility Engine & Attestation Gate (`services/rule_engine.py`, `governance/attestation_store.py`)**:
   - Three-valued Kleene evaluator (`evaluate_node`, `evaluate_scheme`) + `check_production_eligibility_gate()` + `AttestationStore`.
   - **Observed T0 Defects at Baseline (Resolved in Step 4 `@ 142ac92`):** (a) `rule_engine.py` previously synthesized dynamic attestation IDs (`H-06`); (b) `attestation_store.py` seeded synthetic governance-board attestations at runtime (`H-06`); (c) `evaluate_scheme()` could emit `INELIGIBLE` on failed geography or failed conditions before checking `check_production_eligibility_gate()` (fixed via Two-Axis Gate in `rule_engine.py`).
6. **Document Requirements & Upload Pre-Audit (`dv/slots.py`, `services/document_prep.py`, `documents/audit.py`, `documents/identity_gate.py`, `security/storage.py`)**:
   - `GET /dv/schemes/{scheme_id}/slots`, `GET /dv/schemes/{scheme_id}/papers`, `GET /canonical-schemes/{scheme_id}/documents`, `POST /documents/audit-upload`, `POST /canonical-schemes/{scheme_id}/documents/audit`, `DELETE /canonical-schemes/{scheme_id}/documents/{document_id}`.
   - Upload validation via `validate_uploaded_document_security()` (magic bytes, extensions, size limits, 25MP Pillow decompression guard) and extraction via `GeminiVisionExtractor` / `LocalFallbackDocumentExtractor`, audited via identity consistency gate before slot readiness.
7. **Authentication, Sessions & Isolation (`security/auth.py`, `security/audit_logger.py`, `security/retention.py`)**:
   - HMAC-signed session tokens (`__Host-sn_session` in prod / `sn_session` dev), fail-closed RBAC (`CITIZEN`, `ANALYST`, `LEGAL_REVIEWER`, `CATALOGUE_ADMIN`), per-session/thread/review ownership checks, sliding-window rate limits, SSRF transport guard, hourly retention purge.
8. **Frontend Pages & Citizen Rendering (`static/`)**:
   - Main SPA: `/` (`/explore`, `/interview`, `/results`, `/progress`, `/workspace/{scheme_id}/documents`) backed by `static/index.html` (`I18N_PAGE` EN/MR/HI).
   - Document Readiness Screen: `/dv/schemes/{scheme_id}/papers` & `/static/dv_papers.html`.
   - Design Kit Gallery: `/dv/gallery` (`static/dv_gallery.html`).
   - Reviewer UI: `static/reviewer.html`.

## 2. Public Endpoints Exposing Scheme / Source / Eligibility / Document / Legal Surfaces

- **Catalogue / Sources / Factsheets:** `GET /schemes`, `GET /canonical-schemes`, `GET /canonical-schemes/categories`, `GET /canonical-schemes/{scheme_id}`, `GET /canonical-schemes/{scheme_id}/factsheet`, `GET /source-registry/sources`, `GET /source-registry/coverage`, `GET /public-services`, `GET /channels`, `GET /channels/{scheme_id}`, `GET /local-governments/**`, `GET /schemes/trust/all`, `GET /schemes/{scheme_id}/trust`.
- **Eligibility & Interview:** `POST /eligibility/evaluate`, `POST /schemes/{scheme_id}/explain`, `POST /assessment/{scheme_id}`, `POST /plans/{scheme_id}`, `POST /interview/start`, `POST /interview/answer`, `GET /interview/{thread_id}`, `GET /interview/{thread_id}/results`.
- **Documents & Tracking:** `GET /dv/doctypes`, `GET /dv/schemes/{scheme_id}/slots`, `GET /dv/schemes/{scheme_id}/papers`, `GET /canonical-schemes/{scheme_id}/documents`, `GET /canonical-schemes/{scheme_id}/documents/state`, `POST /documents/audit`, `POST /documents/audit-upload`, `POST /canonical-schemes/{scheme_id}/documents/audit`, `DELETE /canonical-schemes/{scheme_id}/documents/{document_id}`, `POST /assistance/documents/audit-and-prepare`, `POST /assistance/portal/guidance`, `POST /application/track`, `GET /application/track/{thread_id}`.
- **HTML UI Pages:** `/`, `/explore`, `/interview`, `/results`, `/progress`, `/workspace/{scheme_id}`, `/workspace/{scheme_id}/documents`, `/dv/schemes/{scheme_id}/papers`, `/static/dv_papers.html`, `/static/reviewer.html`, `/static/index.html`.
