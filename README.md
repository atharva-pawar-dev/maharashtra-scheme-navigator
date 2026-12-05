# Maharashtra Scheme Navigator (महाराष्ट्र योजना मार्गदर्शक)
### Independent Citizen Guidance Platform for Government Welfare Schemes

[![Python 3.11](https://img.shields.io/badge/python-3.11-blue.svg)](https://www.python.org/downloads/release/python-3114/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg)](https://fastapi.tiangolo.com)
[![Pydantic v2](https://img.shields.io/badge/Pydantic-v2.10+-e92063.svg)](https://docs.pydantic.dev)
[![Canonical Schemes](https://img.shields.io/badge/canonical%20schemes-75%20covered-blue.svg)](docs/scheme_knowledge_base.md)
[![Document Requirements](https://img.shields.io/badge/document%20requirements-319%20catalogued-success.svg)](docs/document_requirements_inventory.md)

---

## 1. Product Overview & Core Mission
**Maharashtra Scheme Navigator** is an independent, source-grounded citizen guidance platform designed to help residents of Maharashtra:
1. **Discover Welfare Schemes**: Explore Central Government, Maharashtra State, District, and Urban Local Body (ULB) schemes across all 36 districts and 29 Municipal Corporations.
2. **Evaluate Eligibility Deterministically**: Three-valued logic (`ELIGIBLE`, `PARTIAL`, `NEEDS_INFORMATION`, `INELIGIBLE`, `NEEDS_REVIEW`) backed by an immutable Rule AST — zero cloud LLMs decide statutory eligibility.
3. **Understand Requirements**: Transparent breakdowns showing matched conditions, failed thresholds, missing fields, and operative Government Resolutions (GRs), failing closed to `DOCUMENT_REQUIREMENTS_NOT_VERIFIED` when evidence is absent or under research.
4. **Intelligent Document Auditor & Applicant Identity Consistency Gate**: Step-by-step readiness checklists, "Your Papers" trilingual flow, explicit identity-consistency checks preventing cross-person document mismatches (`IDENTITY_MATCHED` / `IDENTITY_MISMATCH` / `IDENTITY_REVIEW_REQUIRED` / `IDENTITY_UNCONFIRMED`), and audit lineage preservation.
5. **Privacy-Safe Architecture**: Short-lived 24h retention default, Aadhaar masking (`XXXX-XXXX-NNNN`), decompression-bomb & magic-byte upload checks, Protocol C8 fail-closed production startup guards, and PostgreSQL + S3-compatible runtime support.
6. **Navigate Official Channels**: Direct routing to verified official government portals or designated civic offices (Setu Suvidha Kendra, Ward Prabhag Karyalaya, Tahsildar Office).

> **Statutory Notice & Operational Boundary:**
> Scheme Navigator is an **independent citizen guidance platform**. It does **not** grant benefits, guarantee statutory approval, collect government portal passwords/OTPs, or represent itself as an official Government of Maharashtra agency. All formal applications must be submitted directly through competent government authorities. Legal compliance reviews (DPDP Act 2023, CERT-In, VAPT) and native Marathi/Hindi human copy approvals are tracked as explicit release gates in [release/PUBLIC_RELEASE_ACCEPTANCE_REPORT.md](release/PUBLIC_RELEASE_ACCEPTANCE_REPORT.md).

---

## 2. Canonical Data & Architecture Summary
- **Protected Canonical Catalogue**: `data/catalogue/schemes.json` (`87` active schemes + `2` quarantined demo entries; LF SHA-256 preserved).
- **Source-Backed Canonical Knowledge Base**: **75** schemes in `data/source_registry/canonical_schemes.json` with **319** document requirements (annotated with explicit `subject_role` & source rationale) in `data/source_registry/scheme_document_requirements.json` and **72** official source records in `data/source_registry/sources.json`.
- **Persistence & Storage**: Dual SQLite (local/dev) and PostgreSQL 16 (`DATABASE_URL=postgresql://...` with `psycopg` + LangGraph checkpoint persistence + immutability triggers), plus S3-compatible private object storage or local traversal-guarded storage.

---

## 3. Quickstart: Local & Container Setup

### 3.1 Prerequisites
- Python 3.11+ (`python -m pip install -e ".[dev,test]"`)
- Playwright Chromium (`python -m playwright install chromium`) for end-to-end browser verification
- Optional production stack: Docker / PostgreSQL 16 / S3-compatible object store (see `docker-compose.yml`, which requires explicit secret injection via environment variables)

### 3.2 Running the Development Server
```bash
python -m uvicorn scheme_navigator.api.main:app --host 127.0.0.1 --port 8000 --reload
```
Key URLs:
- **Citizen Portal**: `http://127.0.0.1:8000/`
- **Your Papers Workspace**: `http://127.0.0.1:8000/static/dv_papers.html`
- **Reviewer Workbench**: `http://127.0.0.1:8000/reviewer`
- **Health / Readiness / Metrics Probes**: `/healthz`, `/readyz`, `/metrics`
- **OpenAPI Documentation**: `http://127.0.0.1:8000/docs`

---

## 4. Verification & Quality Gates

```bash
# Lint & Static AST Security Scan
ruff check src tests
python scripts/security_audit_scanner.py

# Gate G23 AST Test Inventory & Governance Gates
python scripts/ast_test_inventory.py
python scripts/i18n_gate.py
python scripts/dv_gates/s1_1_1_gate.py --audit-only
python scripts/verify_deployment.py --in-process

# Complete Pytest Suite (Backend, API, Security, Identity Gate, Playwright Chromium, Responsive & A11y)
pytest tests/ --tb=short -q
```

---

## 5. Production, Security, Privacy & Operations Documentation
- [Security Engineering & Hardening](docs/production/security.md) & [Vulnerability Disclosure Policy](SECURITY.md)
- [Privacy Engineering & Legal Posture](docs/production/privacy_and_legal.md)
- [System Architecture](docs/production/architecture.md) & [Data Layer & PostgreSQL Schema](docs/production/data_layer.md)
- [Backup, DR Drill & Rollback](docs/production/backup_and_dr.md) & [CI/CD & Rollback](docs/production/ci_cd_and_rollback.md)
- [NGINX Reverse Proxy & TLS Template](ops/nginx/scheme-navigator.conf)
- [Native Marathi/Hindi Human Review Checklist](docs/i18n/native_human_review_checklist.md)
- [Public Release Acceptance Report](release/PUBLIC_RELEASE_ACCEPTANCE_REPORT.md) & [Master Release Ledger](release/MASTER_PUBLIC_RELEASE_LEDGER.md)

---

## 6. Licensing & Compliance Disclaimer
See [`pyproject.toml`](pyproject.toml) (`Proprietary - replace before distribution`). Engineering controls for data minimization, session hardening, and third-party AI transparency are implemented in code; formal statutory certifications (DPDP Act 2023 legal opinion, CERT-In audit, VAPT sign-off) remain external blockers prior to public production launch.
