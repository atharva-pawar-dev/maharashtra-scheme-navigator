# Maharashtra Scheme Navigator — Privacy Engineering & Indian Legal Readiness
## DPDP Act 2023, DPDP Rules 2025 Phased Commencement Matrix, CERT-In Directions, RTS & Counsel Question Register

**Document Review Date:** `2026-12-07`  
**Status:** Engineering Control & Legal Readiness Register (`Pending Designated Legal Counsel Review`)

---

## 1. Statutory Notice & Engineering Disclaimer

> [!IMPORTANT]
> **Engineering Disclaimer (Protocol A1 / B12):** This document records software privacy-by-design controls and pending legal verification items for Maharashtra Scheme Navigator. Engineering authors do **not** issue formal legal opinions or certify statutory compliance. Any claim of being "DPDP-compliant" or "CERT-In certified" is strictly prohibited until designated legal counsel and accredited auditors sign off in `release/OWNER_INPUTS.yaml`.

---

## 2. DPDP Act, 2023 & DPDP Rules, 2025 Current-Status Matrix (as of `2026-12-07`)

Reference Gazette / MeitY / PIB Phased Notification Timeline (**DPDP Rules, 2025** notified November 13/14, 2025):

| Instrument / Provision | Statutory Subject | Official Commencement Status (`2026-12-07`) | Codebase Engineering Control | Legal Sign-Off State |
|---|---|---|---|---|
| **DPDP Rules, 2025 — Rules 1, 2, 17–21** | Preliminary definitions & institutional/techno-legal provisions | **In Force** (Immediate upon Gazette publication: Nov 13/14, 2025) | Software architecture supports structured audit trails and data minimization flags | Pending Counsel Review |
| **DPDP Rules, 2025 — Rule 4** | Consent Manager registration framework | **In Force** (1-year commencement: Nov 13, 2026) | Explicit consent check endpoint (`/bhashini/consent`) for external speech pipelines; Consent Manager interoperability not implemented | Pending Counsel Review |
| **DPDP Rules, 2025 — Rules 3, 5–16, 22–23** | Data Fiduciary notice (s.5), consent (s.6), security safeguards (s.8(5)), retention/erasure (s.8(7)), child verifiable consent (s.9), data principal rights (s.11–14), breach notice (s.8(6)) | **Scheduled — Not Yet in Force** (18-month commencement: **May 14, 2027**) | Privacy notices gated fail-closed (`DRAFT_NOT_IN_FORCE` via `legal_notices.py` + `OWNER_INPUTS.yaml`); 24h ephemeral profile/file TTL + hourly purge; Aadhaar masking `XXXX-XXXX-NNNN` | Pending Counsel Review |
| **CERT-In Directions, 2022 (`20(3)/2022-CERT-In`, Apr 28, 2022)** | s.70B(6): 180-day ICT system log retention in India, 6-hour incident reporting, NIC/NPL NTP sync | **In Force** (Effective 60 days post-Apr 28, 2022) | App emits UTC-timestamped `security_audit.log` events; infrastructure 180-day storage, NTP sync & CISO reporting targets remain unconfigured (`OWNER_INPUTS.yaml` = `null`) | Deployment / Audit Blocked |
| **Maharashtra Right to Public Services (RTS) Act, 2015 (s.3–4)** | Notified public service timelines & appellate authorities | **In Force** | Public service descriptors & portal references catalogued in draft registry | Pending Source & Counsel Verification |
| **IT Act, 2000 (s.43A & SPDI Rules)** | Reasonable security practices & sensitive personal data safeguards | **In Force** | TLS expected at ingress; HMAC-SHA256 session tokens, BOLA isolation checks, file-type/size/25MP guards | Pending VAPT & Counsel Review |

---

## 3. Privacy Notice Publication Gate (`release/OWNER_INPUTS.yaml`)

- Active/published legal rendering in `src/scheme_navigator/governance/legal_notices.py` (`GET /legal/privacy-notice`) **fails closed** (`DRAFT_NOT_IN_FORCE`, HTTP `503` when `?published_only=true`) until `release/OWNER_INPUTS.yaml` supplies:
  - `operator.legal_name.value`
  - `operator.registered_address.value`
  - `operator.counsel_reviewed.value == true`
  - `contacts.privacy.value`
- Committed notices in `data/legal/privacy_notice_{en,mr,hi}.json` contain zero unverified `@maharashtra.gov.in` emails and zero `<...>`, `TBD`, or `TODO` tokens (`tests/test_release_browser_and_privacy.py`).
- UI displays a persistent `"unreviewed translation; English authoritative"` banner whenever Marathi (`mr`) or Hindi (`hi`) is selected (`needs_human_translation_review: true`).

---

## 4. Open Counsel Question Register

| Question ID | Statutory / Operational Question | Current Engineering Assumption | Decision Required From |
|---|---|---|---|
| **CQ-01** | Who is the legal Data Fiduciary (`State instrumentality` vs private/PPP operator) and does any DPDP Act s.17(2)(b) exemption apply? | Assumes standard Data Fiduciary notice/consent applies unless counsel instructs otherwise | Legal Counsel & Deploying Authority |
| **CQ-02** | What exact grievance, DPO, and privacy contact channels (`contacts.*`) apply to production notices? | `null` in `OWNER_INPUTS.yaml`; notices forced to `DRAFT_NOT_IN_FORCE` | Operator Legal / Governance |
| **CQ-03** | How is parent/guardian "verifiable consent" under DPDP s.9 / Rule 10 verified for minor beneficiaries without storing unmasked IDs? | Self-declared guardian metadata only; minor data minimized to 24h TTL | Legal Counsel |
| **CQ-04** | Does the 24-hour ephemeral profile TTL plus 180-day CERT-In security log policy satisfy purpose-limitation & statutory retention schedules (`retention.chosen_periods_ref`)? | Application purges citizen profiles/files in 24h; audit log retention is configured only in deployment infra | CISO / Legal Counsel |
| **CQ-05** | Have Marathi and Hindi legal notices (`privacy_notice_{mr,hi}.json`, `terms_of_service_*`) completed certified legal-linguistic review? | Marked `needs_human_translation_review: true`; English authoritative banner displayed in UI | Accredited MR/HI Legal Translators |

---

## 5. Subprocessors & Data Minimization Summary

| Subprocessor / Store | Condition | Data Handling & Safeguards |
|---|---|---|
| **Local SQLite / PostgreSQL** | Ephemeral session/profile/interview state | Auto-purged on 24h expiry by `purge_expired_data()`; zero unmasked 12-digit Aadhaar stored |
| **Google Gemini Vision API** (`gemini_api_key`) | Disabled (`LLM_MODE=off`) by default; invoked only on explicit document upload when configured | Deterministic rule evaluation never calls LLMs; extracted Aadhaar masked to `XXXX-XXXX-NNNN` |
| **Bhashini ULCA** (`bhashini_*`) | Disabled by default; requires explicit `/bhashini/consent` | Transient audio only when opted in; third-party browser network calls are blocked (`test_browser_privacy_zero_third_party_requests_and_honest_notices`) |
