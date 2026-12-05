"""Applicant Identity Consistency Gate (MSN-DV-IDENTITY-001).

Evaluates subject roles and applicant identity consistency between document
extraction and final scheme-requirement acceptance. This is an automated pre-audit
consistency check and never constitutes official government verification.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Any

from rapidfuzz.distance import JaroWinkler

from scheme_navigator.documents.audit import compare_person_names
from scheme_navigator.domain.models import (
    CitizenProfile,
    DocumentFinding,
    DocumentIdentityAssessment,
    DocumentIdentityStatus,
    ExtractedDocument,
    Language,
    SubjectRole,
)

_SENSITIVE_FULL_ID_RE = re.compile(r"(?<!\d)\d{4}[- ]?\d{4}[- ]?\d{4}(?!\d)")

_LOCALIZED_MESSAGES: dict[str, dict[str, str]] = {
    "mismatch": {
        "en": (
            "The uploaded document appears to belong to a different person. "
            "This document cannot satisfy this applicant's requirement. "
            "Please upload the correct document."
        ),
        "mr": (
            "अपलोड केलेले कागदपत्र दुसऱ्या व्यक्तीचे असल्याचे दिसते. "
            "हे कागदपत्र अर्जदाराची ही आवश्यकता पूर्ण करू शकत नाही. "
            "कृपया योग्य कागदपत्र अपलोड करा."
        ),
        "hi": (
            "अपलोड किया गया दस्तावेज़ किसी अन्य व्यक्ति का प्रतीत होता है। "
            "यह दस्तावेज़ आवेदक की इस आवश्यकता को पूरा नहीं कर सकता। "
            "कृपया सही दस्तावेज़ अपलोड करें।"
        ),
    },
    "review": {
        "en": "Identity details require manual review before this requirement can be marked as satisfied.",
        "mr": "ही आवश्यकता पूर्ण मानण्यापूर्वी ओळखीच्या तपशीलांची व्यक्तिशः तपासणी आवश्यक आहे.",
        "hi": "इस आवश्यकता को पूर्ण मानने से पहले पहचान विवरण की मैनुअल समीक्षा आवश्यक है।",
    },
    "unconfirmed": {
        "en": "Applicant identity could not be established from extracted evidence (missing name or date of birth).",
        "mr": "निष्कर्षित माहितीतून अर्जदाराची ओळख निश्चित होऊ शकली नाही (नाव किंवा जन्मतारीख उपलब्ध नाही).",
        "hi": "निष्कर्षित विवरण से आवेदक की पहचान स्थापित नहीं हो सकी (नाम या जन्म तिथि उपलब्ध नहीं है)।",
    },
    "matched": {
        "en": "Applicant identity consistent with available evidence (automated pre-audit check, not government verification).",
        "mr": "उपलब्ध पुराव्यांशी अर्जदाराची ओळख सुसंगत आहे (स्वयंचलित पूर्व-तपासणी, शासकीय पडताळणी नव्हे).",
        "hi": "उपलब्ध साक्ष्यों के साथ आवेदक की पहचान संगत है (स्वचालित पूर्व-जाँच, सरकारी सत्यापन नहीं)।",
    },
    "not_applicable": {
        "en": "Document subject role is permitted for non-applicant household or related beneficiary evidence.",
        "mr": "योजनेच्या नियमांनुसार हे कागदपत्र कुटुंब किंवा संबंधित व्यक्तीच्या नावावर ग्राह्य आहे.",
        "hi": "योजना के नियमों के अनुसार यह दस्तावेज़ परिवार या संबंधित व्यक्ति के नाम पर मान्य है।",
    },
}

_LOCALIZED_ACTIONS: dict[str, dict[str, str]] = {
    "mismatch": {
        "en": "Replace with a document issued in the intended applicant's name and matching date of birth.",
        "mr": "अर्जदाराच्या नावाचे आणि जुळणाऱ्या जन्मतारखेचे योग्य कागदपत्र अपलोड करा.",
        "hi": "आवेदक के नाम और मेल खाती जन्म तिथि वाला सही दस्तावेज़ अपलोड करें।",
    },
    "review": {
        "en": "Verify spelling, script transliteration, or profile name manually; do not auto-overwrite profile.",
        "mr": "स्पेलिंग, लिपी किंवा प्रोफाईल नावाची व्यक्तिशः खात्री करा; प्रोफाईल परस्पर बदलू नका.",
        "hi": "वर्तनी, लिपि या प्रोफ़ाइल नाम की मैन्युअल जांच करें; प्रोफ़ाइल स्वतः न बदलें।",
    },
    "unconfirmed": {
        "en": "Provide supporting document or clearer scan containing both applicant name and date of birth.",
        "mr": "अर्जदाराचे नाव व जन्मतारीख स्पष्ट असलेले पूरक कागदपत्र किंवा स्पष्ट प्रत द्या.",
        "hi": "आवेदक का नाम और जन्म तिथि स्पष्ट रूप से दर्शाने वाला सहायक दस्तावेज़ या स्पष्ट स्कैन दें।",
    },
    "matched": {
        "en": "Keep original certificate ready for official departmental verification.",
        "mr": "शासकीय विभागाच्या अंतिम पडताळणीसाठी मूळ प्रमाणपत्र सोबत ठेवा.",
        "hi": "सरकारी विभाग के अंतिम सत्यापन के लिए मूल प्रमाण-पत्र तैयार रखें।",
    },
    "not_applicable": {
        "en": "Confirm household or statutory relationship with the applicant during submission.",
        "mr": "अर्ज सादर करताना अर्जदारासोबतचे नाते / कौटुंबिक संबंध तपासा.",
        "hi": "आवेदन जमा करते समय आवेदक के साथ पारिवारिक या वैधानिक संबंध की पुष्टि करें।",
    },
}


def redact_sensitive_identifiers(value: str | None) -> str | None:
    """Scrub any full 12-digit Aadhaar-like identifiers before logging or reporting."""
    if value is None:
        return None
    return _SENSITIVE_FULL_ID_RE.sub("[REDACTED-ID]", value)


def _norm_name(name: str | None) -> str:
    if not name:
        return ""
    return unicodedata.normalize("NFKC", " ".join(name.split())).casefold()


def _lang_str(language: Language | str) -> str:
    if isinstance(language, Language):
        return language.value
    val = str(language).lower()
    return val if val in {"en", "mr", "hi"} else "en"


def _msg(bucket: dict[str, dict[str, str]], key: str, lang: str) -> str:
    return bucket.get(key, {}).get(lang) or bucket[key]["en"]


def _evaluate_name_pair(left: str, right: str) -> tuple[str, float | None]:
    """Compare two names conservatively: minor non-exact spelling variations require review."""
    comp, score = compare_person_names(left, right)
    if comp == "cross_script":
        return "cross_script", None
    if comp == "phonetic_review":
        return "phonetic_review", score
    if comp == "match":
        left_n = _norm_name(left)
        right_n = _norm_name(right)
        if left_n == right_n:
            return "exact_match", 1.0
        return "spelling_review", score
    # Also catch near-miss single-edit Latin variations down to 0.82 before declaring mismatch
    if score is not None and score >= 0.82:
        left_n = _norm_name(left)
        right_n = _norm_name(right)
        tokens_l = left_n.split()
        tokens_r = right_n.split()
        if tokens_l and tokens_r and (tokens_l[0] == tokens_r[0] or tokens_l[-1] == tokens_r[-1]):
            if JaroWinkler.normalized_similarity(left_n, right_n) >= 0.82:
                return "spelling_review", score
    return "material_mismatch", score


def resolve_expected_subject_role(
    *,
    requirement_name: str | None = None,
    document_type: str | None = None,
    explicit_subject_role: SubjectRole | str | None = None,
    source_basis: str | None = None,
    alternative_used: str | None = None,
    alternative_subject_role: SubjectRole | str | None = None,
    alternative_role_source: str | None = None,
    field_evidence: dict[str, Any] | None = None,
) -> tuple[SubjectRole, str]:
    """Establish expected subject role conservatively from authoritative requirement metadata."""
    if alternative_used and alternative_subject_role:
        alt_role = (
            alternative_subject_role
            if isinstance(alternative_subject_role, SubjectRole)
            else SubjectRole(str(alternative_subject_role).lower())
        )
        return alt_role, alternative_role_source or f"explicit_scheme_alternative:{alt_role.value}"

    if explicit_subject_role:
        role = (
            explicit_subject_role
            if isinstance(explicit_subject_role, SubjectRole)
            else SubjectRole(str(explicit_subject_role).lower())
        )
        return role, source_basis or f"explicit_scheme_requirement:{role.value}"

    req_l = (requirement_name or "").casefold()
    alt_l = (alternative_used or "").casefold()
    title_l = str((field_evidence or {}).get("document_title", "")).casefold()
    dtype_l = (document_type or "").casefold()

    # Conservative fallback ONLY when scheme requirement metadata is absent (e.g., unit fixtures)
    if any(k in req_l for k in ("husband death", "death certificate of husband", "sc/st spouse")):
        return SubjectRole.SPOUSE, source_basis or "scheme_requirement_spouse_role"

    if any(k in req_l for k in ("guardian", "death certificates of parents", "foster parent")):
        return SubjectRole.PARENT_OR_GUARDIAN, source_basis or "scheme_requirement_guardian_role"

    if (
        any(k in req_l for k in ("ration card", "bpl", "all family members", "household"))
        or ("ration card" in alt_l and bool(req_l))
    ):
        return SubjectRole.HOUSEHOLD_OR_FAMILY, source_basis or "scheme_requirement_household_role"

    if dtype_l == "unknown" or (
        dtype_l == "other"
        and "passbook" not in title_l
        and "bank" not in title_l
        and not req_l
    ):
        return SubjectRole.UNKNOWN, "source_subject_role_unestablished"

    if not req_l and dtype_l in ("ration_card",):
        return SubjectRole.UNKNOWN, "source_subject_role_unestablished"

    return SubjectRole.APPLICANT, source_basis or "default_applicant_personal_document"


def _safe_extracted_summary(doc: ExtractedDocument, role: SubjectRole) -> dict[str, Any]:
    masked = redact_sensitive_identifiers(doc.certificate_number_masked)
    return {
        "person_name": redact_sensitive_identifiers(doc.person_name),
        "date_of_birth": doc.date_of_birth.isoformat() if doc.date_of_birth else None,
        "has_name": bool(doc.person_name and doc.person_name.strip()),
        "has_dob": doc.date_of_birth is not None,
        "certificate_number_masked": masked,
        "document_type": doc.document_type,
        "expected_subject_role": role.value,
    }


_DOB_NOT_EXPECTED_DOC_TYPES = {"bank_passbook", "seven_twelve_extract"}


def _is_dob_optional_doctype(doc: ExtractedDocument) -> bool:
    dtype_l = (doc.document_type or "").casefold()
    if dtype_l in _DOB_NOT_EXPECTED_DOC_TYPES:
        return True
    title_l = str((doc.field_evidence or {}).get("document_title", "")).casefold()
    return dtype_l == "other" and ("bank" in title_l or "passbook" in title_l)


def _age_at(dob: date, today: date) -> int:
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def assess_documents_identity(
    documents: list[ExtractedDocument],
    *,
    profile: CitizenProfile | dict[str, Any] | None = None,
    document_roles: dict[str, tuple[SubjectRole, str]] | None = None,
    language: Language | str = Language.EN,
    today: date | None = None,
) -> tuple[dict[str, DocumentIdentityAssessment], list[DocumentFinding]]:
    """Assess identity consistency symmetrically across all uploaded documents and profile.

    Upload order never affects outcomes: the first document is never treated as an anchor
    and the citizen profile is never modified.
    """
    now = today or date.today()
    lang = _lang_str(language)
    roles_map = document_roles or {}

    p_name: str | None = None
    p_dob: date | None = None
    p_age: int | None = None
    if isinstance(profile, CitizenProfile):
        p_name = profile.name.strip() if profile.name else None
        p_dob = profile.date_of_birth
        p_age = profile.age_years
    elif isinstance(profile, dict):
        raw_pn = profile.get("name")
        p_name = str(raw_pn).strip() if isinstance(raw_pn, str) and raw_pn.strip() else None
        raw_pdob = profile.get("date_of_birth")
        if isinstance(raw_pdob, date):
            p_dob = raw_pdob
        elif isinstance(raw_pdob, str) and raw_pdob.strip():
            try:
                p_dob = date.fromisoformat(raw_pdob.strip()[:10])
            except ValueError:
                p_dob = None
        raw_page = profile.get("age_years") if profile.get("age_years") is not None else profile.get("age")
        if isinstance(raw_page, int):
            p_age = raw_page

    # Partition documents by resolved subject role (sorted by document_id for order-invariance)
    sorted_docs = sorted(documents, key=lambda item: item.document_id)
    applicant_docs: list[ExtractedDocument] = []
    assessments: dict[str, DocumentIdentityAssessment] = {}
    findings: list[DocumentFinding] = []

    for doc in sorted_docs:
        role, role_basis = roles_map.get(
            doc.document_id,
            resolve_expected_subject_role(
                document_type=doc.document_type,
                field_evidence=doc.field_evidence,
            ),
        )
        if role in (
            SubjectRole.HOUSEHOLD_OR_FAMILY,
            SubjectRole.PARENT_OR_GUARDIAN,
            SubjectRole.SPOUSE,
            SubjectRole.LANDOWNER_OR_PERMITTED_BENEFICIARY,
        ):
            assessments[doc.document_id] = DocumentIdentityAssessment(
                document_id=doc.document_id,
                document_type=doc.document_type,
                expected_subject_role=role,
                role_basis=role_basis,
                identity_status=DocumentIdentityStatus.IDENTITY_NOT_APPLICABLE,
                extracted_fields_used=_safe_extracted_summary(doc, role),
                comparison_outcome=f"non_applicant_role:{role.value}",
                evidence_references=[f"Subject role: {role.value} ({role_basis})"],
                explanation=_msg(_LOCALIZED_MESSAGES, "not_applicable", lang),
                recommended_next_action=_msg(_LOCALIZED_ACTIONS, "not_applicable", lang),
                blocks_requirement_satisfaction=False,
            )
        elif role == SubjectRole.UNKNOWN:
            assessments[doc.document_id] = DocumentIdentityAssessment(
                document_id=doc.document_id,
                document_type=doc.document_type,
                expected_subject_role=SubjectRole.UNKNOWN,
                role_basis=role_basis,
                identity_status=DocumentIdentityStatus.IDENTITY_REVIEW_REQUIRED,
                extracted_fields_used=_safe_extracted_summary(doc, SubjectRole.UNKNOWN),
                comparison_outcome="unknown_subject_role_review",
                evidence_references=["Expected subject role could not be established from scheme sources."],
                explanation=_msg(_LOCALIZED_MESSAGES, "review", lang),
                recommended_next_action=_msg(_LOCALIZED_ACTIONS, "review", lang),
                blocks_requirement_satisfaction=True,
            )
        else:
            applicant_docs.append(doc)

    # Pairwise cross-document tracking (strictly symmetric regardless of upload order)
    mismatch_peers: dict[str, set[str]] = {d.document_id: set() for d in applicant_docs}
    mismatch_fields: dict[str, set[str]] = {d.document_id: set() for d in applicant_docs}
    review_peers: dict[str, set[str]] = {d.document_id: set() for d in applicant_docs}
    review_fields: dict[str, set[str]] = {d.document_id: set() for d in applicant_docs}
    review_reasons: dict[str, list[str]] = {d.document_id: [] for d in applicant_docs}
    mismatch_reasons: dict[str, list[str]] = {d.document_id: [] for d in applicant_docs}
    corroborated_dob_match: dict[str, bool] = {d.document_id: False for d in applicant_docs}

    for i, left in enumerate(applicant_docs):
        l_name = left.person_name.strip() if left.person_name and left.person_name.strip() else None
        l_dob = left.date_of_birth

        for right in applicant_docs[i + 1 :]:
            r_name = right.person_name.strip() if right.person_name and right.person_name.strip() else None
            r_dob = right.date_of_birth

            dob_both = l_dob is not None and r_dob is not None
            dob_same = dob_both and l_dob == r_dob
            dob_diff = dob_both and l_dob != r_dob

            name_comp: str | None = None
            if l_name and r_name:
                name_comp, _score = _evaluate_name_pair(l_name, r_name)

            # Conflict rules between two applicant documents
            if dob_diff:
                c_fields = {"date_of_birth"}
                if name_comp in {"material_mismatch", "cross_script", "phonetic_review", "spelling_review"}:
                    c_fields.add("person_name")
                for d_id in (left.document_id, right.document_id):
                    other_id = right.document_id if d_id == left.document_id else left.document_id
                    mismatch_peers[d_id].add(other_id)
                    mismatch_fields[d_id].update(c_fields)
                    mismatch_reasons[d_id].append(
                        f"Date of birth conflict with document {other_id}"
                        + (" and name conflict" if "person_name" in c_fields else "")
                    )
            elif name_comp == "material_mismatch":
                if dob_same:
                    # Same DOB, materially different name (e.g. maiden vs married name): manual review
                    for d_id in (left.document_id, right.document_id):
                        other_id = right.document_id if d_id == left.document_id else left.document_id
                        review_peers[d_id].add(other_id)
                        review_fields[d_id].add("person_name")
                        review_reasons[d_id].append(
                            f"Materially different names with matching DOB vs {other_id} (check gazette/name change)"
                        )
                else:
                    # Materially different names without matching DOB => blocking mismatch on BOTH
                    for d_id in (left.document_id, right.document_id):
                        other_id = right.document_id if d_id == left.document_id else left.document_id
                        mismatch_peers[d_id].add(other_id)
                        mismatch_fields[d_id].add("person_name")
                        mismatch_reasons[d_id].append(f"Applicant name differs materially from {other_id}")
            elif name_comp in {"cross_script", "phonetic_review", "spelling_review"}:
                for d_id in (left.document_id, right.document_id):
                    other_id = right.document_id if d_id == left.document_id else left.document_id
                    review_peers[d_id].add(other_id)
                    review_fields[d_id].add("person_name")
                    review_reasons[d_id].append(f"{name_comp} vs {other_id}")
            elif name_comp == "exact_match" and dob_same:
                corroborated_dob_match[left.document_id] = True
                corroborated_dob_match[right.document_id] = True

    # Track whether profile name disagrees with all named applicant docs (for Test 8.9)
    any_profile_name_exact_match = False
    if p_name:
        for d in applicant_docs:
            d_n = d.person_name.strip() if d.person_name and d.person_name.strip() else None
            if d_n and _evaluate_name_pair(d_n, p_name)[0] == "exact_match":
                any_profile_name_exact_match = True
                break

    # Precompute DOB-corroborated applicant normalized names (for docs like Bank Passbook without DOB)
    dob_corroborated_names: set[str] = set()
    for d in applicant_docs:
        dn = d.person_name.strip() if d.person_name and d.person_name.strip() else None
        if not dn or d.date_of_birth is None or mismatch_peers[d.document_id] or review_peers[d.document_id]:
            continue
        p_ok_dob = p_dob is not None and d.date_of_birth == p_dob and (p_name is None or _evaluate_name_pair(dn, p_name)[0] == "exact_match")
        p_ok_age = (
            p_name is not None
            and _evaluate_name_pair(dn, p_name)[0] == "exact_match"
            and p_age is not None
            and abs(_age_at(d.date_of_birth, now) - p_age) <= 1
        )
        if p_ok_dob or p_ok_age or corroborated_dob_match[d.document_id]:
            dob_corroborated_names.add(_norm_name(dn))

    # Finalize assessment for each applicant document
    for doc in applicant_docs:
        did = doc.document_id
        d_name = doc.person_name.strip() if doc.person_name and doc.person_name.strip() else None
        d_dob = doc.date_of_birth
        role, role_basis = roles_map.get(
            did,
            resolve_expected_subject_role(document_type=doc.document_type, field_evidence=doc.field_evidence),
        )
        safe_fields = _safe_extracted_summary(doc, role)

        # Profile checks (never mutate profile!)
        prof_dob_conflict = p_dob is not None and d_dob is not None and d_dob != p_dob
        prof_age_conflict = (
            p_dob is None
            and p_age is not None
            and d_dob is not None
            and abs(_age_at(d_dob, now) - p_age) > 1
        )
        prof_name_comp: str | None = None
        if p_name and d_name:
            prof_name_comp, _ = _evaluate_name_pair(d_name, p_name)

        c_docs = sorted(mismatch_peers[did])
        c_fields = sorted(mismatch_fields[did])
        r_docs = sorted(review_peers[did])
        r_fields = sorted(review_fields[did])
        ev_refs: list[str] = []

        # Priority 1: Blocking identity mismatch (cross-doc conflict OR profile DOB conflict)
        if c_docs or prof_dob_conflict:
            if prof_dob_conflict:
                c_fields = sorted(set(c_fields) | {"date_of_birth"})
                if prof_name_comp in {"material_mismatch", "cross_script", "spelling_review", "phonetic_review"}:
                    c_fields = sorted(set(c_fields) | {"person_name"})
            ev_refs.extend(mismatch_reasons[did])
            if prof_dob_conflict:
                ev_refs.append("Extracted DOB conflicts with citizen profile DOB.")
            if d_name:
                ev_refs.append(f"Extracted name: {redact_sensitive_identifiers(d_name)}")
            if d_dob:
                ev_refs.append(f"Extracted DOB: {d_dob.isoformat()}")

            outcome = "name_and_dob_mismatch" if len(c_fields) >= 2 else (
                "dob_mismatch" if "date_of_birth" in c_fields else "cross_doc_name_mismatch"
            )
            assessments[did] = DocumentIdentityAssessment(
                document_id=did,
                document_type=doc.document_type,
                expected_subject_role=role,
                role_basis=role_basis,
                identity_status=DocumentIdentityStatus.IDENTITY_MISMATCH,
                extracted_fields_used=safe_fields,
                comparison_outcome=outcome,
                conflicting_document_ids=c_docs,
                conflicting_fields=c_fields,
                evidence_references=[r for r in ev_refs if r][:10],
                explanation=_msg(_LOCALIZED_MESSAGES, "mismatch", lang),
                recommended_next_action=_msg(_LOCALIZED_ACTIONS, "mismatch", lang),
                blocks_requirement_satisfaction=True,
            )
            continue

        # Priority 2: Missing extracted person_name -> always unconfirmed (never assumes match)
        if not d_name:
            assessments[did] = DocumentIdentityAssessment(
                document_id=did,
                document_type=doc.document_type,
                expected_subject_role=role,
                role_basis=role_basis,
                identity_status=DocumentIdentityStatus.IDENTITY_UNCONFIRMED,
                extracted_fields_used=safe_fields,
                comparison_outcome="missing_name_unconfirmed",
                conflicting_fields=["person_name"],
                evidence_references=["Person name was not extracted from the document."],
                explanation=_msg(_LOCALIZED_MESSAGES, "unconfirmed", lang),
                recommended_next_action=_msg(_LOCALIZED_ACTIONS, "unconfirmed", lang),
                blocks_requirement_satisfaction=True,
            )
            continue

        # Priority 3: Manual review required (cross-doc review OR profile mismatch/review)
        prof_name_issue = prof_name_comp in {
            "material_mismatch",
            "cross_script",
            "phonetic_review",
            "spelling_review",
        }
        if r_docs or prof_name_issue or prof_age_conflict:
            all_r_fields = set(r_fields)
            if prof_name_issue:
                all_r_fields.add("person_name")
                ev_refs.append(
                    "Citizen profile name differs from uploaded document(s); manual review required without altering profile."
                    if not any_profile_name_exact_match
                    else f"Profile name comparison status: {prof_name_comp}"
                )
            if prof_age_conflict:
                all_r_fields.add("date_of_birth")
                ev_refs.append("Document DOB indicates age differing from declared profile age.")
            ev_refs.extend(review_reasons[did])
            ev_refs.append(f"Extracted name: {redact_sensitive_identifiers(d_name)}")

            outcome = (
                "profile_name_review_required"
                if (prof_name_issue and not r_docs)
                else (review_reasons[did][0] if review_reasons[did] else "manual_identity_review")
            )
            assessments[did] = DocumentIdentityAssessment(
                document_id=did,
                document_type=doc.document_type,
                expected_subject_role=role,
                role_basis=role_basis,
                identity_status=DocumentIdentityStatus.IDENTITY_REVIEW_REQUIRED,
                extracted_fields_used=safe_fields,
                comparison_outcome=outcome,
                conflicting_document_ids=r_docs,
                conflicting_fields=sorted(all_r_fields),
                evidence_references=[r for r in ev_refs if r][:10],
                explanation=_msg(_LOCALIZED_MESSAGES, "review", lang),
                recommended_next_action=_msg(_LOCALIZED_ACTIONS, "review", lang),
                blocks_requirement_satisfaction=True,
            )
            continue

        # Priority 4: Missing DOB
        # - Ordinarily required docs -> identity unconfirmed (name alone never proves identity)
        # - Docs that ordinarily lack DOB (e.g. Bank Passbook) -> confirm ONLY if holder name
        #   matches a DOB-corroborated applicant identity anchor (profile DOB/age OR verified peer doc)
        if d_dob is None:
            if _is_dob_optional_doctype(doc):
                norm_dn = _norm_name(d_name)
                has_profile_anchor = (
                    p_name is not None
                    and prof_name_comp == "exact_match"
                    and (p_dob is not None or p_age is not None)
                )
                has_peer_anchor = norm_dn in dob_corroborated_names
                if has_profile_anchor or has_peer_anchor:
                    assessments[did] = DocumentIdentityAssessment(
                        document_id=did,
                        document_type=doc.document_type,
                        expected_subject_role=role,
                        role_basis=role_basis,
                        identity_status=DocumentIdentityStatus.IDENTITY_MATCHED,
                        extracted_fields_used=safe_fields,
                        comparison_outcome="confirmed_name_corroborated_doc_without_expected_dob",
                        evidence_references=[
                            f"Extracted holder name: {redact_sensitive_identifiers(d_name)}",
                            f"Document type '{doc.document_type}' does not ordinarily include DOB; holder name matches DOB-corroborated applicant identity evidence.",
                        ],
                        explanation=_msg(_LOCALIZED_MESSAGES, "matched", lang),
                        recommended_next_action=_msg(_LOCALIZED_ACTIONS, "matched", lang),
                        blocks_requirement_satisfaction=False,
                    )
                    continue
                assessments[did] = DocumentIdentityAssessment(
                    document_id=did,
                    document_type=doc.document_type,
                    expected_subject_role=role,
                    role_basis=role_basis,
                    identity_status=DocumentIdentityStatus.IDENTITY_UNCONFIRMED,
                    extracted_fields_used=safe_fields,
                    comparison_outcome="missing_corroboration_for_no_dob_document",
                    conflicting_fields=["date_of_birth"],
                    evidence_references=[
                        f"Extracted holder name: {redact_sensitive_identifiers(d_name)}",
                        "Document type lacks DOB and no DOB-corroborated applicant anchor is present.",
                    ],
                    explanation=_msg(_LOCALIZED_MESSAGES, "unconfirmed", lang),
                    recommended_next_action=_msg(_LOCALIZED_ACTIONS, "unconfirmed", lang),
                    blocks_requirement_satisfaction=True,
                )
                continue

            assessments[did] = DocumentIdentityAssessment(
                document_id=did,
                document_type=doc.document_type,
                expected_subject_role=role,
                role_basis=role_basis,
                identity_status=DocumentIdentityStatus.IDENTITY_UNCONFIRMED,
                extracted_fields_used=safe_fields,
                comparison_outcome="missing_dob_unconfirmed",
                conflicting_fields=["date_of_birth"],
                evidence_references=[
                    f"Extracted name: {redact_sensitive_identifiers(d_name)}",
                    "Date of birth is missing; matching name alone is insufficient to confirm applicant identity.",
                ],
                explanation=_msg(_LOCALIZED_MESSAGES, "unconfirmed", lang),
                recommended_next_action=_msg(_LOCALIZED_ACTIONS, "unconfirmed", lang),
                blocks_requirement_satisfaction=True,
            )
            continue

        # Priority 5: Confirmed match iff corroborated by profile DOB/age OR agreeing peer doc (name + DOB)
        profile_dob_confirmed = p_dob is not None and d_dob == p_dob and (p_name is None or prof_name_comp == "exact_match")
        profile_name_and_age_confirmed = (
            p_name is not None
            and prof_name_comp == "exact_match"
            and p_age is not None
            and abs(_age_at(d_dob, now) - p_age) <= 1
        )
        peer_confirmed = corroborated_dob_match[did]

        if profile_dob_confirmed or profile_name_and_age_confirmed or peer_confirmed:
            assessments[did] = DocumentIdentityAssessment(
                document_id=did,
                document_type=doc.document_type,
                expected_subject_role=role,
                role_basis=role_basis,
                identity_status=DocumentIdentityStatus.IDENTITY_MATCHED,
                extracted_fields_used=safe_fields,
                comparison_outcome="confirmed_match",
                evidence_references=[
                    f"Extracted name: {redact_sensitive_identifiers(d_name)}",
                    f"Extracted DOB: {d_dob.isoformat()}",
                ],
                explanation=_msg(_LOCALIZED_MESSAGES, "matched", lang),
                recommended_next_action=_msg(_LOCALIZED_ACTIONS, "matched", lang),
                blocks_requirement_satisfaction=False,
            )
        else:
            assessments[did] = DocumentIdentityAssessment(
                document_id=did,
                document_type=doc.document_type,
                expected_subject_role=role,
                role_basis=role_basis,
                identity_status=DocumentIdentityStatus.IDENTITY_UNCONFIRMED,
                extracted_fields_used=safe_fields,
                comparison_outcome="insufficient_corroborating_evidence",
                evidence_references=[
                    f"Extracted name: {redact_sensitive_identifiers(d_name)}",
                    f"Extracted DOB: {d_dob.isoformat()}",
                    "No corroborating profile DOB or second agreeing document found.",
                ],
                explanation=_msg(_LOCALIZED_MESSAGES, "unconfirmed", lang),
                recommended_next_action=_msg(_LOCALIZED_ACTIONS, "unconfirmed", lang),
                blocks_requirement_satisfaction=True,
            )

    # Emit actionable, redacted findings for identity blocks not already represented or needing emphasis
    mismatched_docs = [a for a in assessments.values() if a.identity_status == DocumentIdentityStatus.IDENTITY_MISMATCH]
    if mismatched_docs:
        findings.append(
            DocumentFinding(
                code="APPLICANT_IDENTITY_MISMATCH",
                severity="error",
                category="document_consistency",
                message=_msg(_LOCALIZED_MESSAGES, "mismatch", lang),
                recommended_action=_msg(_LOCALIZED_ACTIONS, "mismatch", lang),
                document_ids=[a.document_id for a in mismatched_docs],
                evidence=[
                    f"{a.document_type} ({a.document_id}): conflicts on {', '.join(a.conflicting_fields) or 'identity'}"
                    for a in mismatched_docs
                ][:20],
            )
        )

    review_docs = [a for a in assessments.values() if a.identity_status == DocumentIdentityStatus.IDENTITY_REVIEW_REQUIRED]
    if review_docs:
        findings.append(
            DocumentFinding(
                code="APPLICANT_IDENTITY_REVIEW_REQUIRED",
                severity="warning",
                category="document_consistency",
                message=_msg(_LOCALIZED_MESSAGES, "review", lang),
                recommended_action=_msg(_LOCALIZED_ACTIONS, "review", lang),
                document_ids=[a.document_id for a in review_docs],
                evidence=[
                    f"{a.document_type} ({a.document_id}): {a.comparison_outcome}"
                    for a in review_docs
                ][:20],
            )
        )

    unconfirmed_docs = [a for a in assessments.values() if a.identity_status == DocumentIdentityStatus.IDENTITY_UNCONFIRMED]
    if unconfirmed_docs:
        findings.append(
            DocumentFinding(
                code="APPLICANT_IDENTITY_UNCONFIRMED",
                severity="warning",
                category="document_consistency",
                message=_msg(_LOCALIZED_MESSAGES, "unconfirmed", lang),
                recommended_action=_msg(_LOCALIZED_ACTIONS, "unconfirmed", lang),
                document_ids=[a.document_id for a in unconfirmed_docs],
                evidence=[
                    f"{a.document_type} ({a.document_id}): {a.comparison_outcome}"
                    for a in unconfirmed_docs
                ][:20],
            )
        )

    return assessments, findings
