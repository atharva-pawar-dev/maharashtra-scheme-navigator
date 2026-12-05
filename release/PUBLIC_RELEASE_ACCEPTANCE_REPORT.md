# Public Release Acceptance Report — Maharashtra Scheme Navigator (`MSN-PUBLIC-RELEASE-MASTER-001`)

- **Repository:** `atharva-pawar-dev/maharashtra-scheme-navigator`
- **Branch:** `feat/dv-001`
- **Starting Baseline Commit:** `50e16968e701d22a5643578d88280d1495f7092b`
- **Date:** 2026-12-06
- **Overall Classification:** **`RELEASE_CANDIDATE_READY_BUT_DEPLOYMENT_BLOCKED`**

---

## 1. Executive Decision

All engineering, security-hardening, database-parity, AI-reliability, citizen UX, responsive/accessibility, documentation, and CI pipeline objectives achievable inside this repository and environment are **COMPLETE AND VERIFIED**.

However, public citizen launch **MUST NOT proceed** solely on repository completion because **6 external operational, legal, and linguistic approvals remain `BLOCKED`** outside engineering control (Section 4 below).

### Release Readiness Breakdown (Transparent Calculation)
- **Engineering & Quality Gates Implemented & Verified:** `11 / 11` internal codebase/CI/doc milestones **`PASS`** (`Phase 0` through `Phase 11–12`).
- **External Production Launch Gate:** **`BLOCKED`** (requires external cloud hosting, PostgreSQL/S3 infrastructure, domain DNS + TLS certs, independent VAPT vendor attestation, designated Government/Indian legal counsel opinion on DPDP Act 2023 & CERT-In, and native Marathi/Hindi human copy sign-off).
- **Combined Public Go-Live Readiness:** Software Engineering **Ready** (`100%` of in-repo milestones green locally); Public Deployment **Blocked** until external prerequisites in Section 4 are resolved and live CI PostgreSQL/Docker jobs pass.

---

## 2. Preserved Invariants & Baselines

1. **Protected Canonical Catalogue:** `data/catalogue/schemes.json` preserved unchanged (LF SHA-256 `b1a9d64303213df304dbc372ce401aedacc6887e2992e895954d84ba8ea2208b`; `87` active schemes + `2` quarantined demo entries).
2. **DV S1.1.1 Exit Gate:** `CLASSIFICATION: S1_1_1_ACCEPTED` (`18/33` pilot slots `SOURCE_VERIFIED`; `15/33` `UNDER_RESEARCH` / `CONFLICTING` kept unconfirmed/fail-closed).
3. **Localization Gate:** `LOCALIZATION_ACCEPTED` (`139` symmetric EN/MR/HI keys in `I18N_PAGE`, `10/10` consistency tests, `3/3` trilingual parity tests).
4. **AST Test Inventory Invariance (Gate G23):** Strictly non-weakening (`94` test files, `742` tests, `3462` assertions vs baseline `44` / `398` / `1902` -> Delta `+50` files, `+344` tests, `+1560` assertions).

---

## 3. Verified Execution Evidence Summary (Post-Final Code/Test Edits)

| Verification Command / Suite | Result | Observed Details |
|---|---|---|
| Complete Pytest Suite (`pytest tests/ --tb=short -q`, `APP_ENV=test`, `LLM_MODE=off`) | `PASS` (with 1 expected env skip) | **`793 passed, 1 skipped`** in `576.45s`. The single skipped test is `test_postgres_persistence.py::test_live_postgres_end_to_end_stores_immutability_and_migration`, gated automatically when `TEST_POSTGRES_URL` is absent on Windows; wired to run live against `postgres:16-alpine` in GitHub Actions CI. |
| Ruff Linter (`ruff check src tests`) | `PASS` | All checks passed (`0` errors). |
| Static AST Security Scanner (`scripts/security_audit_scanner.py`) | `PASS` | `Scanned 69 files in src/. Findings: 0.` |
| Gate G23 AST Test Inventory (`scripts/ast_test_inventory.py`) | `PASS` | `94 files, 742 tests, 3462 assertions`. |
| I18N Gate (`scripts/i18n_gate.py`) | `PASS` | `LOCALIZATION_ACCEPTED` (`139` symmetric keys, `10 passed, 0 failed`). |
| DV S1.1.1 Gate (`scripts/dv_gates/s1_1_1_gate.py --audit-only`) | `PASS` | `CLASSIFICATION: S1_1_1_ACCEPTED`. |
| In-Process Deployment Smoke (`scripts/verify_deployment.py --in-process`) | `PASS` | `/healthz` (`200`), security headers, `/readyz` (`200`), `/schemes` (`200`), anonymous session cookie (`200`). |
| DR Backup/Restore Drill (`scripts/dr_drill.py`) | `PASS` | `10/10` manifest entries restored & integrity-verified in sandbox (`0.643s` total drill vs `900s` SLA). |
| Rollback Drill (`scripts/rollback.py --target code --commit HEAD --dry-run --verify`) | `PASS` | Verified git target resolution & post-rollback health checks cleanly. |

---

## 4. Explicit Remaining External & Operational Blockers (`BLOCKED`)

1. **Live Production Cloud Infrastructure & Domain / TLS (`BLOCKED`):** No production server, managed PostgreSQL 16 instance, S3/R2/MinIO bucket, domain DNS record, or TLS certificate is provisioned on this host. Production reverse-proxy template is delivered at `ops/nginx/scheme-navigator.conf`.
2. **Local Docker / PostgreSQL Daemon Verification (`BLOCKED` on Windows Host; Automated in GitHub CI):** `docker` CLI and `psql` are absent on this Windows workstation. Docker image build, container `/healthz`/`/readyz`/`/metrics` smoke check, and live `postgres:16-alpine` integration run inside `.github/workflows/ci.yml`.
3. **Third-Party VAPT Security Certification (`BLOCKED`):** Requires an independent CERT-In empaneled security auditor against a deployed staging instance (`docs/production/vapt_pack/` prepared).
4. **Formal Indian Legal & Statutory Opinion (`BLOCKED`):** DPDP Act 2023 Data Fiduciary compliance, subprocessor DPAs (Google Gemini Vision / optional Bhashini ULCA), and CERT-In regulatory sign-off require designated legal counsel (`docs/production/privacy_and_legal.md`).
5. **Native Marathi & Hindi Human Copy Sign-Off (`BLOCKED`):** Technical key symmetry passes (`139` keys), while `0/31` pilot DV slots and statutory privacy/TOS notices carry `needs_human_translation_review: true` (`docs/i18n/native_human_review_checklist.md`).
6. **Ongoing Authoritative Verification for `LIMITED_INFORMATION` Schemes:** Schemes marked `DOCUMENT_REQUIREMENTS_NOT_VERIFIED` fail closed honestly until official GRs/PDFs are human-verified and signed via `/admin/catalogue/sign-release`.
