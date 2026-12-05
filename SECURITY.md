# Security Policy (`Maharashtra Scheme Navigator`)

## Supported Versions & Baseline Controls
Security updates target the active release branch (`feat/dv-001` / `main`). Key implemented engineering controls:
- **Protocol C8 Production Startup Guard (`src/scheme_navigator/core/config.py`)**: Refuses `APP_ENV=production` startup when `debug=True`, `reload=True`, demo fixtures are enabled, SQLite is used instead of PostgreSQL, or cryptographic keys are short/default.
- **No Hardcoded Container Secrets (`docker-compose.yml`)**: Database, object storage, bootstrap, and HMAC signing secrets must be supplied via required environment variables (`${VAR:?must be set}`).
- **Upload Hardening (`src/scheme_navigator/security/upload.py`)**: Enforces magic-byte validation, forbidden-extension blocking, strict 15 MiB PDF / 12 MiB image size ceilings, and a 25-megapixel Pillow decompression-bomb guard.
- **Aadhaar & PII Protection**: 12-digit Aadhaar patterns are masked (`XXXX-XXXX-NNNN`) or suppressed before persistence, audit logging, and citizen-facing UI responses.
- **Reverse Proxy & Transport**: Production TLS termination template with HSTS and rate limits is provided at [`ops/nginx/scheme-navigator.conf`](ops/nginx/scheme-navigator.conf).

## Reporting a Vulnerability
Do not open public GitHub issues containing exploit payloads, credentials, or citizen test artifacts. Report vulnerabilities privately to the repository maintainers with reproduction steps, affected endpoint/file, and impact summary. See [`docs/production/security.md`](docs/production/security.md) and [`docs/production/vapt_pack/`](docs/production/vapt_pack/) for architecture scope and external VAPT readiness details.
