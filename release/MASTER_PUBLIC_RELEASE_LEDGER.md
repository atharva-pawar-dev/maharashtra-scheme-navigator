# Master Public Release Ledger (`MSN-PUBLIC-RELEASE-MASTER-001`)

**Repository:** `atharva-pawar-dev/maharashtra-scheme-navigator`  
**Branch:** `feat/dv-001`  
**Baseline Commit at Phase 0 Start:** `50e16968e701d22a5643578d88280d1495f7092b`  
**Current Milestone Commit:** `50e16968e701d22a5643578d88280d1495f7092b` (synced with `origin/feat/dv-001`, working tree clean at Phase 0 audit)  
**Last Updated:** 2026-12-05  

---

## 1. Phase 0 Audit Baseline Summary

- **Git State Verified:**
  - Branch: `feat/dv-001` (matches `origin/feat/dv-001` at `50e16968e701d22a5643578d88280d1495f7092b`).
  - Working tree: Clean (`0` dirty files).
  - Prior GitHub Actions CI run (`50e16968e701d22a5643578d88280d1495f7092b`): Run `47506235371` (`completed` -> `success` across `Security Scan & AST Linting`, `Test Suite & AST Baseline Invariance (G23)`, `Container Build & Verification`).
- **Test & Quality Baseline:**
  - Full `pytest tests/` suite: `758 passed, 0 failed` (`365.95s`).
  - AST Test Inventory (Gate G23): `PASS` (`88` files, `708` tests, `3292` assertions vs `44`/`398`/`1902` baseline).
  - Ruff & AST Security Scanner: Clean (`0` findings across `67` files in `src/`).
  - I18N Gate: `LOCALIZATION_ACCEPTED` (`139` keys symmetric, `10/10` tests).
  - DV Gate: `S1_1_1_ACCEPTED` (canonical catalogue SHA-256 `b1a9d64303213df304dbc372ce401aedacc6887e2992e895954d84ba8ea2208b` preserved; `18/33` pilot slots `SOURCE_VERIFIED`; `15/33` `UNDER_RESEARCH`/`CONFLICTING` kept `REQUIREMENT_UNCONFIRMED`; `0/31` native copy reviewed).
- **Local Host Infrastructure Constraints Verified:**
  - OS: Windows, Python `3.11.4` (`.venv`), Chromium Playwright `1.64.1` installed.
  - Docker CLI / daemon: Absent on host (`docker` command not installed).
  - PostgreSQL CLI / local daemon: Absent on host (`psql` command not installed, port `5432` inactive).
  - Paid external cloud services / credentials: `BHASHINI_*` unset; live AWS S3 bucket/MinIO absent locally; external legal counsel / VAPT vendor / native MR & HI human reviewers unavailable locally.

---

## 2. Public-Release Gate Matrix

Valid statuses: `PASS`, `FAIL`, `BLOCKED`, `NOT_STARTED`, `NOT_APPLICABLE`.

| Gate / Workstream | Phase | Baseline Status | Current Status | Implementation vs Operational Distinction & Notes |
| :--- | :---: | :---: | :---: | :--- |
| Repository & Release Baseline Audit | Phase 0 | `NOT_STARTED` | `PASS` | Git, CI, code, infra, DB, registry, and environment audited cleanly at `50e1696`. |
| Extraction Schema Parity & Matching (`MSN-DV-IDENTITY-002`) | Phase 1 | `FAIL` | `PASS` | `GeminiCertificateExtraction` aligned with all 11 document types + `caste_category`; plain `caste_certificate` strictly blocked from satisfying `Caste Validity Certificate`. |
| Source-Backed Subject Roles & Doc-Specific Identity Fields | Phase 1 | `FAIL` | `PASS` | All 319 requirements in `scheme_document_requirements.json` annotated with explicit `subject_role`, `role_source`, `role_reason`; Bank Passbook without DOB corroborated only by verified DOB anchor; 21/21 identity tests (incl. normal mocked Gemini Playwright) passed. |
| Citizen End-to-End Journeys & Guided Eligibility Mode Separation | Phase 2 | `NOT_STARTED` | `PASS` | `Explore -> Check My Eligibility` clears stale answers via `fresh_start=True`, `DISCOVERY` mode enforces `target_scheme_id=None`, hardcoded freshness date replaced with `new Date()`; `80/80` Playwright & backend journey/governance tests passed. |
| Scheme Catalogue & Source Registry Governance (88/75 audit) | Phase 3 | `FAIL` | `PASS` | Preserved `schemes.json` baseline SHA-256 (`87` active + `2` demo quarantined); added SC-G2 alias mappings, fail-closed `DOCUMENT_REQUIREMENTS_NOT_VERIFIED` & `subject_role=unknown` for unverified schemes, `audit_catalogue_freshness()` + `resolve_change()` attribution, and rule-change attestation invalidation tests (`60/60` passed). Ongoing authoritative legal/source verification for remaining `LIMITED_INFORMATION` schemes tracked transparently. |
| PostgreSQL Runtime Adapter & Persistent Storage Lifecycle | Phase 4 | `FAIL` | `PASS` | Implemented unified `core/db.py`, wired all 5 stores (`CitizenProfileStore`, `DocumentReviewStore`, `IngestionStore`, `AttestationStore`, `InterviewSessionStore` + `_PostgresCheckpointSaver`) to support PostgreSQL via `DATABASE_URL` (`psycopg[binary]`, `boto3` declared in `pyproject.toml`), updated `/readyz` fail-closed DB health probe, synchronized `docs/production/postgres_schema.sql` & `scripts/migrate_sqlite_to_postgres.py` (data load + `--rollback`), added storage expiry/orphan cleanup & traversal guards (`28 passed`, `1` live `TEST_POSTGRES_URL` test gated for CI `postgres:16-alpine`; local daemon remains `BLOCKED` by host `psql`/`docker` absence). |
| Security, Secrets, Uploads & Privacy Audit | Phase 5 | `FAIL` | `PASS` | Removed all hardcoded DB/MinIO/secret defaults from `docker-compose.yml` (`${VAR:?}` required, `no-new-privileges:true`, internal backend network); aligned `.env.example` `SCHEME_NAVIGATOR_RELEASE_KEY`; hardened `config.py` against former default secrets and short bootstrap keys; added 25MP Pillow decompression-bomb check to `upload.py`; updated `security.md` & `privacy_and_legal.md` with third-party AI transfer disclosure & honest `BLOCKED` external legal/VAPT markers (`71 passed`, AST scan `0` findings). |
| AI Reliability & Responsible Operation | Phase 6 | `NOT_STARTED` | `PASS` | Added bounded timeout (`timeout_seconds=45.0` regardless of IPv4 toggle), bounded exponential retry (`max_retries=2` on transient 429/503/timeout, immediate fail on 401/403), fenced-JSON cleanup, Aadhaar suppression/masking, and non-PII structured telemetry in `GeminiVisionExtractor`; fail-closed HTTPS/local endpoint guard before Ollama execution in `llm/compiler.py`; HTTPS callback enforcement & transient retry in `BhashiniASRTranscriber` (`23/23` AI tests + `90` total AI/NLU/voice/identity/compiler tests passed). |
| Trilingual Quality (EN/MR/HI) & Human Review Checklists | Phase 7 | `NOT_STARTED` | `PASS` | `scripts/i18n_gate.py` passes (`139` keys symmetric, `10/10` consistency tests, `3/3` trilingual parity); dynamic `<html lang>` sync & `aria-pressed` added; created `docs/i18n/native_human_review_checklist.md` (strictly keeping native MR/HI copy sign-off `BLOCKED`). |
| Accessibility & Real-World Usability (Mobile/Tablet/Desktop/A11y) | Phase 8 | `NOT_STARTED` | `PASS` | Removed mobile nav hiding (`@media (max-width: 600px)`), fixed 7px tablet overflow (`@media (max-width: 992px)` flex-wrap), fixed duplicate `</main>`, added modal `aria-label` & `Enter`/`Space`/`Escape` keyboard handlers in `static/index.html`; verified all 3 viewports (`360x780`, `768x1024`, `1280x800`) & a11y flows in Chromium (`4/4` Playwright tests passed). |
| Testing & CI/CD Pipeline Completion | Phase 9 | `FAIL` | `PASS` | Removed obsolete `--ignore=tests/browser/` from `.github/workflows/ci.yml`; added real `services: postgres:16-alpine` (`TEST_POSTGRES_URL`), `pip check`, `scripts/i18n_gate.py`, `scripts/dv_gates/s1_1_1_gate.py --audit-only`, and real `docker run` container probe checks. Verified `20/20` CI/ops/DR/container tests. |
| Production Infrastructure, Ops, Monitoring, DR & Rollback | Phase 10 | `FAIL` | `PASS` | Added thread-safe PII-free `GET /metrics` telemetry (`core/metrics.py`), created `ops/nginx/scheme-navigator.conf` (TLS 1.2/1.3, HSTS, upload limits), executed live DR drill (`scripts/dr_drill.py` PASS, `0.643s` RTO) & `scripts/rollback.py --target code --commit HEAD --dry-run --verify` PASS. Live cloud hosting / DNS / TLS cert issuance remains `BLOCKED`. |
| Release Documentation & Public Release Acceptance Report | Phase 11–12 | `NOT_STARTED` | `PASS` | Updated `README.md`, created `SECURITY.md`, updated `docs/production/security.md` & `privacy_and_legal.md`, verified full `docs/production/` runbooks & `docs/i18n/native_human_review_checklist.md`, published `release/PUBLIC_RELEASE_ACCEPTANCE_REPORT.md`, and verified full suite (`793 passed, 1 skipped` locally — live Postgres test gated for CI `postgres:16-alpine`), `ruff`, `security_audit_scanner.py` (`0` findings), Gate G23 (`94` files / `742` tests / `3462` assertions), `i18n_gate.py`, and `s1_1_1_gate.py`. |
| External Approvals (Domain/DNS/TLS, Staging/Prod Infra, VAPT, Legal, Human Translation) | Phase 12 | `BLOCKED` | `BLOCKED` | Requires external credentials, infrastructure provisioning, certified VAPT vendor, Indian legal counsel, and native MR/HI human reviewers. |

---

## 3. Milestone Execution Log

- **Phase 0 (`2026-12-05`):** Audited repo at `50e16968e701d22a5643578d88280d1495f7092b` (`feat/dv-001`), created `release/MASTER_PUBLIC_RELEASE_LEDGER.md`.
- **Phase 1 (`MSN-DV-IDENTITY-002`, `2026-12-05`):** Closed Gemini/Local extraction taxonomy parity (`GeminiCertificateExtraction`), stopped plain Caste Certificate from satisfying Caste Validity Certificate, enriched all 319 entries in `data/source_registry/scheme_document_requirements.json` with source-backed `subject_role` metadata, implemented Bank Passbook no-DOB corroboration without weak-evidence auto-confirmation, and verified `21/21` identity tests (including live Chromium mocked `GeminiVisionExtractor` E2E).
- **Phase 2 (`2026-12-06`):** Enforced fresh guided interview initialization (`fresh_start=True` on `InterviewStart`), isolated `DISCOVERY` mode (`target_scheme_id=None`), replaced hardcoded `new Date('2026-11-14')` in `getFreshnessInfo()`, verified RBAC/reviewer separation, and passed `80/80` citizen journey, municipal, Trimurti v4, Five-Citizen, and governance tests (`8ca23e2`).
- **Phase 3 (`2026-12-06`):** Preserved protected catalogue SHA-256 (`87` active + `2` demo), mapped SC-G2 candidate document aliases while failing closed (`DOCUMENT_REQUIREMENTS_NOT_VERIFIED`, `subject_role="unknown"`) for unverified entries, implemented `audit_catalogue_freshness()` and attributed `resolve_change()` on `SourceLifecycleMonitor`, and verified `60/60` catalogue, rule-invalidation, ingestion, and law tripwire tests (`0ddb938`).
- **Phase 4 (`2026-12-06`):** Completed PostgreSQL runtime support across all 5 stores (`core/db.py`, `citizen_store`, `review_store`, `ingestion/store`, `attestation_store`, `interview_store`), added `_PostgresCheckpointSaver`, synced `docs/production/postgres_schema.sql` & `migrate_sqlite_to_postgres.py` (with live row transfer + `--rollback`), added storage orphan/expiry cleanup and fail-closed `/readyz` database health check (`9a75bf6`, `28 passed`, `1` live Postgres test gated for CI).
- **Phase 5 (`2026-12-06`):** Eliminated all hardcoded DB/MinIO/signing defaults from `docker-compose.yml`, fixed `.env.example` key naming, hardened `config.py` & `upload.py` (25MP decompression-bomb check), documented AI subprocessor transparency & honest external VAPT/DPDP blockers (`2ba6213`, `71 passed`, AST security scan `0` findings, `ruff` clean).
- **Phase 6 (`2026-12-06`):** Added bounded timeouts/retries, fenced JSON recovery, immediate auth error fail-closed, Aadhaar masking/suppression parity, pre-call Ollama endpoint checks, and HTTPS Bhashini enforcement (`f444fcc`, `23/23` AI reliability & extractor tests + NLU/voice/identity suites passing).
- **Phases 7 & 8 (`2026-12-06`):** Verified `LOCALIZATION_ACCEPTED` (`139` symmetric keys, `13/13` i18n/parity tests), added `docs/i18n/native_human_review_checklist.md` (marking native MR/HI human review `BLOCKED`), removed mobile nav suppression & tablet overflow in `static/index.html`, added `<html lang>` sync, `aria-label`s, and keyboard handlers (`07e5ee4`, `4/4` Chromium responsive/a11y tests passed).
- **Phases 9 & 10 (`2026-12-06`):** Hardened `.github/workflows/ci.yml` with `postgres:16-alpine` service, complete pytest Chromium + Playwright run, and live container probe verification; added PII-free `GET /metrics` & `ops/nginx/scheme-navigator.conf`; exercised DR drill (`0.643s`) and rollback dry-run (`9ee48ba`, `20/20` passed).
- **Phases 11 & 12 (`2026-12-06`):** Updated `README.md`, created `SECURITY.md`, published `release/PUBLIC_RELEASE_ACCEPTANCE_REPORT.md`, ran full local verification (`793 passed, 1 skipped` live Postgres test in `576.45s`; `ruff=0 sec=0 ast=0 i18n=0 dv=0 dep=0`). Final verdict: **`RELEASE_CANDIDATE_READY_BUT_DEPLOYMENT_BLOCKED`**.
