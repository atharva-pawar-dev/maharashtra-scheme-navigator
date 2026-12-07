# Scheme & Source Verification Report (`MSN-LAST-SHOT-001 v2`)

**Run Timestamp (UTC):** `2026-12-07T17:37:26.526095+00:00`  
**Politeness Policy:** `MaharashtraSchemeNavigator-SourceAudit/1.0 (honest-public-audit; <=1rps-per-host)`, `>= 1.05s/host`, `robots.txt` respected, timeout `8.0s`  
**Baseline Comparison File:** `reports/final_source_health.csv` (`135` source entries, `135` unique URLs)  

## 1. Recomputed Repository Data Snapshot

| Dataset | Total Records | Breakdown |
|---|---|---|
| `data/catalogue/schemes.json` | 88 | {'single_source_secondary': 27, 'unverified': 44, 'verified_primary': 17} |
| `data/source_registry/canonical_schemes.json` | 89 | {'ACTIVE_DEMO_FIXTURE': 2, 'POLICY_UNRESOLVED': 2, 'REVIEW_REQUIRED': 20, 'VERIFIED_FOR_INFORMATION': 65} |
| `data/source_registry/sources.json` | 72 | Registered source records |
| `scheme_document_requirements.json` | 75 | {'DOCUMENT_REQUIREMENTS_NOT_VERIFIED': 2, 'VERIFIED': 73} |

## 2. Live HTTP Re-Verification Summary & Baseline Deltas

- **HTTP Status Distribution (`current_http_status`):** `{'0': 50, '200': 73, '404': 11, '500': 1}`
- **Robots Policy Outcomes:** `{'ALLOWED': 61, 'ROBOTS_NONE_404': 28, 'ROBOTS_UNREACHABLE': 46}`
- **Content Check Outcomes (separated from retrieval):** `{'not_checked': 62, 'retrieved_unhashed_baseline': 73}`
- **Deltas vs `reports/final_source_health.csv`:** `{'CHANGED_0_TO_404': 3, 'CHANGED_206_TO_200': 1, 'CHANGED_400_TO_0': 1, 'CHANGED_404_TO_0': 4, 'RECOVERED_0_TO_200': 3, 'RECOVERED_404_TO_200': 14, 'RECOVERED_500_TO_200': 1, 'REGRESSED_200_TO_0': 2, 'REGRESSED_200_TO_500': 1, 'UNCHANGED': 105}`

## 3. Fail-Closed Legal & Eligibility Standing

- **Human Completeness Attestations in Active Store:** `0` (`16` legacy seeded rows quarantined irreversibly into `quarantined_legacy_attestations`).
- **Published / Decision-Ready Canonical Schemes:** `0` (`PUBLISHED` count in `canonical_schemes.json` = `0`; `test_ui_distinguishes_decision_ready_from_limited_info` confirms `0` `.badge-decision-ready` cards in runtime UI).
- **Restricted / Non-200 Source Entries Below:** Citizen links and eligibility claims never treat non-200 or `not_checked` sources as legally verified.

### Non-200 / Blocked / Timeout Entries

| source_id | baseline_http | current_http | robots_state | delta | scheme_relationship | original_url |
|---|---|---|---|---|---|---|
| SRC-URL-0004 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | scheme-dairy-cow-buffalo-subsidy | https://ahd.maharashtra.gov.in/ |
| SRC-URL-0005 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | Portal Direct Access | https://amvdc.maharashtra.gov.in/ |
| SRC-URL-0006 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | scheme-annasaheb-patil-ir2 | https://annasahebpatil.maharashtra.gov.in |
| SRC-URL-0007 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | scheme-annasaheb-patil-ir2 | https://annasahebpatil.maharashtra.gov.in/gr/Vyaj_Partava_2023.pdf |
| SRC-URL-0008 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | Portal Direct Access | https://arogya.maharashtra.gov.in/ |
| SRC-URL-0009 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | Portal Direct Access | https://aurangabad.gov.in/ |
| SRC-URL-0010 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | scheme-pmay-gramin | https://awaassoft.nic.in/ |
| SRC-URL-0012 | 200 | 500 | ROBOTS_NONE_404 | REGRESSED_200_TO_500 | Portal Direct Access | https://barti.maharashtra.gov.in/ |
| SRC-URL-0013 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | Portal Direct Access | https://cooperation.maharashtra.gov.in/ |
| SRC-URL-0017 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | Portal Direct Access | https://disaster.maharashtra.gov.in/ |
| SRC-URL-0018 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | scheme-divyang-motorized-tricycle; scheme-divyan | https://divyang.maharashtra.gov.in/ |
| SRC-URL-0021 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | Portal Direct Access | https://environment.maharashtra.gov.in/ |
| SRC-URL-0028 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | Portal Direct Access | https://hted.maharashtra.gov.in/ |
| SRC-URL-0029 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | Portal Direct Access | https://igod.gov.in/sg/MH/categories |
| SRC-URL-0030 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | scheme-mjpjay-ayushman-bharat | https://jeevandayee.gov.in/gr/MJPJAY_Universal_2023.pdf |
| SRC-URL-0033 | 0 | 404 | ALLOWED | CHANGED_0_TO_404 | scheme-bhausaheb-fundkar-phalbag | https://krishi.maharashtra.gov.in/gr/Bhausaheb_Fundkar_Phalbag.pdf |
| SRC-URL-0034 | 0 | 404 | ALLOWED | CHANGED_0_TO_404 | scheme-namo-shetkari-maha-samman | https://krishi.maharashtra.gov.in/gr/Namo_Shetkari_2023.pdf |
| SRC-URL-0036 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | candidate-majhi-ladki-bahin | https://ladkibahin.maharashtra.gov.in |
| SRC-URL-0037 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | candidate-majhi-ladki-bahin | https://ladkibahin.maharashtra.gov.in/gr/GR_28_06_2024.pdf |
| SRC-URL-0038 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | Portal Direct Access | https://lasvm.maharashtra.gov.in/ |
| SRC-URL-0039 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | candidate-mslsa-free-legal-aid | https://legalservices.maharashtra.gov.in |
| SRC-URL-0041 | 404 | 404 | ROBOTS_NONE_404 | UNCHANGED | scheme-cmegp-self-employment | https://maha-cmegp.gov.in/docs/CMEGP_Rules.pdf |
| SRC-URL-0047 | 404 | 404 | ROBOTS_NONE_404 | UNCHANGED | scheme-ebc-tuition-waiver | https://mahadbt.maharashtra.gov.in/scheme_rules/EBC_Shahu_Maharaj.pdf |
| SRC-URL-0048 | 404 | 404 | ROBOTS_NONE_404 | UNCHANGED | candidate-post-matric-sc | https://mahadbt.maharashtra.gov.in/scheme_rules/GOI_Post_Matric_SC.pdf |
| SRC-URL-0049 | 404 | 404 | ROBOTS_NONE_404 | UNCHANGED | candidate-post-matric-obc | https://mahadbt.maharashtra.gov.in/scheme_rules/Post_Matric_OBC.pdf |
| SRC-URL-0055 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | scheme-asmita-yojana | https://mahaparinaam.org/ |
| SRC-URL-0057 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | Portal Direct Access | https://mahaschemes.maharashtra.gov.in/ |
| SRC-URL-0058 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | scheme-mamfdc-minority-loan | https://mamfdc.maharashtra.gov.in/ |
| SRC-URL-0059 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | Portal Direct Access | https://med-edu.maharashtra.gov.in/ |
| SRC-URL-0060 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | Portal Direct Access | https://minority.maharashtra.gov.in/ |
| SRC-URL-0061 | 404 | 0 | ROBOTS_UNREACHABLE | CHANGED_404_TO_0 | scheme-mpbcdc-seed-capital | https://mpbcdc.maharashtra.gov.in/ |
| SRC-URL-0071 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | demo-indira-gandhi-old-age-pension; scheme-igndp | https://nsap.nic.in |
| SRC-URL-0072 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | Portal Direct Access | https://nsap.nic.in/ |
| SRC-URL-0073 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | scheme-igndps-disability-pension | https://nsap.nic.in/guidelines/IGNDPS_Guidelines.pdf |
| SRC-URL-0074 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | demo-indira-gandhi-old-age-pension | https://nsap.nic.in/guidelines/IGNOAPS_Guidelines.pdf |
| SRC-URL-0075 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | scheme-ignwps-widow-pension | https://nsap.nic.in/guidelines/IGNWPS_Guidelines.pdf |
| SRC-URL-0077 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | candidate-pmay-gramin | https://pmayg.nic.in |
| SRC-URL-0078 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | Portal Direct Access | https://pmayg.nic.in/ |
| SRC-URL-0079 | 404 | 0 | ALLOWED | CHANGED_404_TO_0 | candidate-pmay-urban | https://pmaymis.gov.in |
| SRC-URL-0080 | 404 | 0 | ALLOWED | CHANGED_404_TO_0 | scheme-pmay-urban | https://pmaymis.gov.in/ |
| SRC-URL-0083 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | scheme-pm-kisan | https://pmkisan.gov.in |
| SRC-URL-0084 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | Portal Direct Access | https://pmkisan.gov.in/ |
| SRC-URL-0085 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | scheme-pm-kisan | https://pmkisan.gov.in/Documents/Revised_Guidelines_PMKISAN.pdf |
| SRC-URL-0095 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | Portal Direct Access | https://revenue.maharashtra.gov.in/ |
| SRC-URL-0096 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | candidate-sarthi-csmnrf | https://sarthi-maharashtragov.in |
| SRC-URL-0097 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | scheme-sarthi-fellowship | https://sarthimaharashtragov.in/ |
| SRC-URL-0098 | 404 | 0 | ROBOTS_UNREACHABLE | CHANGED_404_TO_0 | scheme-begum-hazrat-mahal | https://scholarships.gov.in/ |
| SRC-URL-0100 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | Portal Direct Access | https://shabari.maharashtra.gov.in/ |
| SRC-URL-0103 | 0 | 404 | ALLOWED | CHANGED_0_TO_404 | scheme-mukhyamantri-vayoshri | https://sjsa.maharashtra.gov.in/gr/Mukhyamantri_Vayoshri_2024.pdf |
| SRC-URL-0104 | 404 | 404 | ALLOWED | UNCHANGED | scheme-ramai-awas-yojana | https://sjsa.maharashtra.gov.in/gr/Ramai_Gharkul_Guidelines.pdf |
| SRC-URL-0105 | 404 | 404 | ALLOWED | UNCHANGED | candidate-sanjay-gandhi-niradhar-anudan | https://sjsa.maharashtra.gov.in/gr/SGNAY_Consolidated_2023.pdf |
| SRC-URL-0106 | 404 | 404 | ALLOWED | UNCHANGED | candidate-shravanbal-sewa-rajya-nivruttivetan | https://sjsa.maharashtra.gov.in/gr/Shravanbal_Rules.pdf |
| SRC-URL-0108 | 200 | 0 | ALLOWED | REGRESSED_200_TO_0 | Portal Direct Access | https://sports.maharashtra.gov.in/ |
| SRC-URL-0109 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | Portal Direct Access | https://srdc.maharashtra.gov.in/ |
| SRC-URL-0112 | 400 | 0 | ROBOTS_NONE_404 | CHANGED_400_TO_0 | tmc-divyang-kalyan | https://thanecity.gov.in |
| SRC-URL-0117 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | scheme-umed-msrlm-livelihood | https://umed.maharashtra.gov.in/ |
| SRC-URL-0119 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | Portal Direct Access | https://vjnt.maharashtra.gov.in/ |
| SRC-URL-0120 | 200 | 0 | ROBOTS_UNREACHABLE | REGRESSED_200_TO_0 | scheme-bal-sangopan-yojana; scheme-majhi-kanya-b | https://womenchild.maharashtra.gov.in/ |
| SRC-URL-0122 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | Portal Direct Access | https://wsd.maharashtra.gov.in/ |
| SRC-URL-0123 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | scheme-mjpjay-ayushman-bharat | https://www.jeevandayee.gov.in |
| SRC-URL-0124 | 0 | 0 | ROBOTS_UNREACHABLE | UNCHANGED | Portal Direct Access | https://www.jeevandayee.gov.in/ |
| SRC-URL-0126 | 404 | 404 | ALLOWED | UNCHANGED | candidate-saur-krushi-pump | https://www.mahadiscom.in/solar_mskvy/ |
