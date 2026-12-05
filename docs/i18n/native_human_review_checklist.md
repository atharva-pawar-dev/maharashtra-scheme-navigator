# Native Marathi & Hindi Human Review Checklist (`MSN-PUBLIC-RELEASE-MASTER-001`)

> [!IMPORTANT]
> Automated key-symmetry, Devanagari rendering, and trilingual leakage tests pass locally, **but native human linguistic and statutory review of Marathi (`mr`) and Hindi (`hi`) text has NOT been completed yet and remains `BLOCKED` pending review by designated bilingual reviewers.**

| Surface / Artifact | Automated Checks | Native MR Sign-Off | Native HI Sign-Off | Notes |
|---|---|---|---|---|
| `static/index.html` (`I18N_PAGE`, 139 symmetric keys) | `PASS` (`scripts/i18n_gate.py`) | `BLOCKED` | `BLOCKED` | Must check plain-citizen phrasing, gender neutrality, and absence of machine-translation awkwardness. |
| `static/dv_papers.html` ("Your Papers" citizen guidance, upload prompts, identity badges) | `PASS` | `BLOCKED` | `BLOCKED` | Must review Aadhaar masking warnings, identity mismatch instructions, and document-type titles. |
| `src/scheme_navigator/dv/doctypes.py` & `slots.py` (`16` DocTypes, `33` pilot slots) | `PASS` (`0/31` copy reviewed in `s1_1_1_gate.py`) | `BLOCKED` | `BLOCKED` | Native wording confirmation needed for `DOC-UDID-DISABILITY` and alternative certificate notes. |
| `data/legal/privacy_notice_*.json` & `terms_of_service_*.json` (`needs_human_translation_review: true`) | `PASS` (schema/completeness) | `BLOCKED` | `BLOCKED` | Requires legal + native language approval prior to public release. |
| `data/catalogue/schemes.json` scheme titles & summaries | Protected SHA-256 preserved | `BLOCKED` | `BLOCKED` | Verify official Marathi GR titles match Mahila/Senior Citizen/SC/ST welfare schemes accurately. |
| `src/scheme_navigator/services/nlu.py` voice & text patterns | `PASS` (`test_nlu.py`, `test_multilingual_voice.py`) | `BLOCKED` | `BLOCKED` | Regional rural Marathi dialect phrase validation recommended post-pilot. |
