"""TRIMURTI / MSN-DV-001 Requirement Slots & DocType Profiles Engine (Annex A & ADR 001).

Implements:
- Top 5 Global DocType Profiles (`DOC-INCOME-CERT`, `DOC-DOMICILE-CERT`, etc.)
- Controlled Extended DocType Profiles (`DOC-DISABILITY-CERT` added in S1.1.1)
- Requirement Slots for 10 Pilot Schemes with verified source provenance & conservative tiers.
- Alternatives handling (one accepted document satisfies the slot).
- Denominator honesty counting logic (Formula: N of M needs covered, §4.3).
- Graceful fallback (`REQUIREMENT_UNCONFIRMED`) for non-pilot and unconfirmed/conflicting slots.
"""

from __future__ import annotations

from typing import Any

from scheme_navigator.dv.models import (
    AcceptedDocType,
    DocTypeProfile,
    FieldSchemaItem,
    NeedsSummary,
    RequirementKind,
    RequirementSlot,
    RequirementTrustTier,
    SlotEvaluation,
    SlotState,
)

CONFIRMED_TRUST_TIERS = frozenset({
    RequirementTrustTier.APPROVED,
    RequirementTrustTier.SOURCE_VERIFIED,
})


# -------------------------------------------------------------------------
# TOP 5 GLOBAL DOCTYPE PROFILES (ADR 001)
# -------------------------------------------------------------------------
TOP_5_DOCTYPES: dict[str, DocTypeProfile] = {
    "DOC-INCOME-CERT": DocTypeProfile(
        id="DOC-INCOME-CERT",
        names={
            "en": "Income Certificate",
            "mr": "उत्पन्नाचा दाखला",
            "hi": "आय प्रमाण-पत्र",
        },
        plain_description={
            "en": "Official certificate issued by Tahsildar showing annual family income.",
            "mr": "तहसीलदार किंवा सेतू केंद्राकडून मिळणारा वार्षिक कौटुंबिक उत्पन्नाचा दाखला.",
            "hi": "तहसीलदार द्वारा जारी वार्षिक पारिवारिक आय प्रमाण-पत्र।",
        },
        where_to_get={
            "en": "Aaple Sarkar portal (aaplesarkar.mahaonline.gov.in) or nearest Tahsil / Setu Kendra. Fee: ₹33. Time: 15 days.",
            "mr": "आपले सरकार पोर्टल किंवा नजीकचे सेतू केंद्र / तहसील कार्यालय. शुल्क: ₹३३. मुदत: १५ दिवस.",
            "hi": "आपले सरकार पोर्टल या नज़दीकी सेतु केंद्र। शुल्क: ₹33, समय: 15 दिन।",
        },
        fields=[
            FieldSchemaItem("annual_income", "amount", "CONFIDENTIAL", "Annual Family Income", "वार्षिक कौटुंबिक उत्पन्न", "वार्षिक पारिवारिक आय"),
            FieldSchemaItem("financial_year", "string", "PUBLIC", "Financial Year", "आर्थिक वर्ष", "वित्तीय वर्ष"),
            FieldSchemaItem("beneficiary_name", "string", "CONFIDENTIAL", "Beneficiary Name", "लाभार्थ्याचे नाव", "लाभार्थी का नाम"),
            FieldSchemaItem("issued_date", "date", "PUBLIC", "Issued Date", "जारी केल्याचा दिनांक", "जारी करने की तिथि"),
            FieldSchemaItem("certificate_no", "string", "PUBLIC", "Certificate Number", "दाखला क्रमांक", "प्रमाण-पत्र संख्या"),
        ],
        version="1.0.0",
    ),
    "DOC-DOMICILE-CERT": DocTypeProfile(
        id="DOC-DOMICILE-CERT",
        names={
            "en": "Domicile Certificate",
            "mr": "अधिवास दाखला (रहिवासी दाखला)",
            "hi": "अधिवास प्रमाण-पत्र",
        },
        plain_description={
            "en": "Proof of 15 years continuous residence in Maharashtra.",
            "mr": "महाराष्ट्रात सलग १५ वर्षे वास्तव्याचा अधिकृत शासकीय दाखला.",
            "hi": "महाराष्ट्र में 15 वर्ष से निवास का आधिकारिक प्रमाण।",
        },
        where_to_get={
            "en": "Aaple Sarkar portal or Sub-Divisional Officer (SDO) / Tahsildar office. Fee: ₹33. Time: 15 days.",
            "mr": "आपले सरकार पोर्टल किंवा उपविभागीय अधिकारी (SDO) / तहसील कार्यालय. शुल्क: ₹३३. मुदत: १५ दिवस.",
            "hi": "आपले सरकार पोर्टल या एसडीओ/तहसील कार्यालय। शुल्क: ₹33, समय: 15 दिन।",
        },
        fields=[
            FieldSchemaItem("beneficiary_name", "string", "CONFIDENTIAL", "Beneficiary Name", "लाभार्थ्याचे नाव", "लाभार्थी का नाम"),
            FieldSchemaItem("residence_years", "number", "PUBLIC", "Years of Residence", "महाराष्ट्रातील वास्तव्याची वर्षे", "निवास के वर्ष"),
            FieldSchemaItem("issued_date", "date", "PUBLIC", "Issued Date", "जारी केल्याचा दिनांक", "जारी करने की तिथि"),
            FieldSchemaItem("certificate_no", "string", "PUBLIC", "Certificate Number", "दाखला क्रमांक", "प्रमाण-पत्र संख्या"),
        ],
        version="1.0.0",
    ),
    "DOC-RATION-CARD": DocTypeProfile(
        id="DOC-RATION-CARD",
        names={
            "en": "Ration Card",
            "mr": "शिधापत्रिका",
            "hi": "राशन कार्ड",
        },
        plain_description={
            "en": "Yellow (BPL), Orange (AAY/APL), or White ration card showing family members.",
            "mr": "पिवळे (दारिद्र्यरेषेखालील), केशरी किंवा पांढरे रेशन कार्ड.",
            "hi": "पीला, केसरी या सफेद राशन कार्ड जिसमें परिवार के सदस्यों के नाम हों।",
        },
        where_to_get={
            "en": "District Food & Civil Supplies Department / Aaple Sarkar. Fee: ₹20-50. Time: 30 days.",
            "mr": "अन्न व नागरी पुरवठा विभाग किंवा आपले सरकार. शुल्क: ₹२०-५०. मुदत: ३० दिवस.",
            "hi": "खाद्य एवं नागरिक आपूर्ति विभाग। शुल्क: ₹20-50, समय: 30 दिन।",
        },
        fields=[
            FieldSchemaItem("card_type", "enum", "PUBLIC", "Card Type (Yellow/Orange/White)", "शिधापत्रिका प्रकार", "राशन कार्ड प्रकार"),
            FieldSchemaItem("head_of_family", "string", "CONFIDENTIAL", "Head of Family", "कुटुंब प्रमुखाचे नाव", "मुखिया का नाम"),
            FieldSchemaItem("members_count", "number", "PUBLIC", "Family Members Count", "एकूण सदस्य", "कुल सदस्य"),
        ],
        version="1.0.0",
    ),
    "DOC-BANK-PASSBOOK": DocTypeProfile(
        id="DOC-BANK-PASSBOOK",
        names={
            "en": "Bank Passbook",
            "mr": "बँक पासबुक",
            "hi": "बैंक पासबुक",
        },
        plain_description={
            "en": "First page of bank passbook or cancelled cheque with clear IFSC and Account number.",
            "mr": "बँक खात्याचे पासबुक (पहिले पान) किंवा बँक स्टेटमेंट, ज्यावर खाते क्रमांक व IFSC कोड स्पष्ट दिसेल.",
            "hi": "बैंक पासबुक का पहला पृष्ठ या कैंसल्ड चेक जिस पर खाता संख्या और IFSC साफ़ दिखे।",
        },
        where_to_get={
            "en": "Your bank branch or downloaded account statement from mobile banking.",
            "mr": "तुमच्या बँक शाखेतून किंवा मोबाइल बँकिंगमधून.",
            "hi": "आपकी बैंक शाखा या मोबाइल बैंकिंग ऐप से।",
        },
        fields=[
            FieldSchemaItem("account_holder_name", "string", "CONFIDENTIAL", "Account Holder Name", "खातेदाराचे नाव", "खाताधारक का नाम"),
            FieldSchemaItem("account_number", "string", "STRICTLY_PRIVATE", "Account Number", "खाते क्रमांक", "खाता संख्या"),
            FieldSchemaItem("ifsc_code", "string", "PUBLIC", "IFSC Code", "आयएफएससी कोड", "आईएफएससी कोड"),
            FieldSchemaItem("bank_name", "string", "PUBLIC", "Bank Name", "बँकेचे नाव", "बैंक का नाम"),
        ],
        version="1.0.0",
    ),
    "DOC-AADHAAR-CARD": DocTypeProfile(
        id="DOC-AADHAAR-CARD",
        names={
            "en": "Aadhaar Card",
            "mr": "आधार कार्ड",
            "hi": "आधार कार्ड",
        },
        plain_description={
            "en": "UIDAI identity proof with masked 12-digit number (only last 4 digits stored).",
            "mr": "युआयडीएआय (UIDAI) कडून मिळणारे अधिकृत ओळखपत्र.",
            "hi": "यूआईडीएआई द्वारा जारी पहचान पत्र।",
        },
        where_to_get={
            "en": "Download masked e-Aadhaar from uidai.gov.in or nearest Aadhaar Seva Kendra.",
            "mr": "uidai.gov.in वरून मास्क केलेले ई-आधार किंवा आधार सेवा केंद्र.",
            "hi": "uidai.gov.in से मास्क किया हुआ ई-आधार डाउनलोड करें।",
        },
        fields=[
            FieldSchemaItem("name", "string", "CONFIDENTIAL", "Full Name", "पूर्ण नाव", "पूरा नाम"),
            FieldSchemaItem("dob", "date", "PUBLIC", "Date of Birth", "जन्मदिनांक", "जन्म तिथि"),
            FieldSchemaItem("gender", "enum", "PUBLIC", "Gender", "लिंग", "लिंग"),
            FieldSchemaItem("masked_aadhaar", "string", "STRICTLY_PRIVATE", "Masked Aadhaar Number", "मास्क आधार क्रमांक", "मास्क आधार संख्या"),
        ],
        version="1.0.0",
    ),
}


# -------------------------------------------------------------------------
# EXTENDED GLOBAL DOCTYPE PROFILES (MSN-DV-S1.1.1)
# -------------------------------------------------------------------------
EXTENDED_DOCTYPES: dict[str, DocTypeProfile] = {
    "DOC-DISABILITY-CERT": DocTypeProfile(
        id="DOC-DISABILITY-CERT",
        names={
            "en": "Disability Certificate / UDID Card",
            "mr": "दिव्यांगत्व प्रमाणपत्र / युडीआयडी कार्ड",
            "hi": "दिव्यांगता प्रमाण-पत्र / यूडीआईडी कार्ड",
        },
        plain_description={
            "en": "Medical disability certificate or UDID card issued by District Civil Surgeon or competent medical board stating disability percentage.",
            "mr": "जिल्हा शल्यचिकित्सक किंवा सक्षम वैद्यकीय मंडळाने दिलेले दिव्यांगत्व प्रमाणपत्र अथवा युडीआयडी (UDID) कार्ड.",
            "hi": "जिला सिविल सर्जन या सक्षम चिकित्सा बोर्ड द्वारा जारी दिव्यांगता प्रमाण-पत्र या यूडीआईडी कार्ड।",
        },
        where_to_get={
            "en": "Swavlamban UDID portal (swavlambancard.gov.in), Aaple Sarkar, or District Civil Hospital Medical Board.",
            "mr": "स्वावलंबन युडीआयडी पोर्टल (swavlambancard.gov.in), आपले सरकार किंवा जिल्हा शासकीय रुग्णालय वैद्यकीय मंडळ.",
            "hi": "स्वावलंबन यूडीआईडी पोर्टल (swavlambancard.gov.in), आपले सरकार या जिला सिविल अस्पताल चिकित्सा बोर्ड।",
        },
        fields=[
            FieldSchemaItem("beneficiary_name", "string", "CONFIDENTIAL", "Beneficiary Name", "लाभार्थ्याचे नाव", "लाभार्थी का नाम"),
            FieldSchemaItem("disability_percentage", "number", "CONFIDENTIAL", "Disability Percentage", "दिव्यांगत्वाची टक्केवारी", "दिव्यांगता प्रतिशत"),
            FieldSchemaItem("disability_type", "string", "CONFIDENTIAL", "Disability Type", "दिव्यांगत्वाचा प्रकार", "दिव्यांगता प्रकार"),
            FieldSchemaItem("udid_or_certificate_no", "string", "STRICTLY_PRIVATE", "UDID / Certificate Number", "युडीआयडी / प्रमाणपत्र क्रमांक", "यूडीआईडी / प्रमाण-पत्र संख्या"),
            FieldSchemaItem("issued_date", "date", "PUBLIC", "Issued Date", "जारी केल्याचा दिनांक", "जारी करने की तिथि"),
        ],
        version="1.0.0",
    ),
}

ALL_DOCTYPES: dict[str, DocTypeProfile] = {
    **TOP_5_DOCTYPES,
    **EXTENDED_DOCTYPES,
}


# -------------------------------------------------------------------------
# PILOT SCHEMES REQUIREMENT SLOTS (AUDITED S1.1.1)
# -------------------------------------------------------------------------
PILOT_SCHEME_SLOTS: dict[str, list[RequirementSlot]] = {
    # 1. Namo Shetkari Maha Samman
    "scheme-namo-shetkari-maha-samman": [
        RequirementSlot(
            slot_id="SLOT-NSMS-IDENTITY",
            scheme_id="scheme-namo-shetkari-maha-samman",
            requirement_version="1.1.0",
            need_label={"en": "Identity Proof", "mr": "ओळख पुरावा", "hi": "पहचान प्रमाण"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-AADHAAR-CARD")],
            trust_tier=RequirementTrustTier.SOURCE_VERIFIED,
            source_type="GOVERNMENT_RESOLUTION",
            source_reference="GR किसन-२०२३/प्र.क्र.८८/११-अ (15-06-2023)",
            source_url="https://krishi.maharashtra.gov.in/gr/Namo_Shetkari_2023.pdf",
            source_section="Eligibility Criteria, Clauses 1(2)–1(3)",
            source_relationship="PRIMARY_SCHEME_GR",
            retrieved_at="2026-11-18T15:35:16.371246+00:00",
            evidence_sha256="f21ceb9f2e840d8cadad144bc8a73cddca3fff832b8ed1d7a04a022ff43c564d",
            source_quote="(३) शेतकरी कुटुंबाचे बँक खाते आधार संलग्न असणे आवश्यक आहे.",
        ),
        RequirementSlot(
            slot_id="SLOT-NSMS-BANK",
            scheme_id="scheme-namo-shetkari-maha-samman",
            requirement_version="1.1.0",
            need_label={"en": "Bank Account Proof", "mr": "बँक खाते पुरावा", "hi": "बैंक खाता प्रमाण"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-BANK-PASSBOOK", constraints={"aadhaar_seeded": True})],
            trust_tier=RequirementTrustTier.SOURCE_VERIFIED,
            source_type="GOVERNMENT_RESOLUTION",
            source_reference="GR किसन-२०२३/प्र.क्र.८८/११-अ (15-06-2023)",
            source_url="https://krishi.maharashtra.gov.in/gr/Namo_Shetkari_2023.pdf",
            source_section="Eligibility Criteria, Clause 1(3)",
            source_relationship="PRIMARY_SCHEME_GR",
            retrieved_at="2026-11-18T15:35:16.371246+00:00",
            evidence_sha256="f21ceb9f2e840d8cadad144bc8a73cddca3fff832b8ed1d7a04a022ff43c564d",
            source_quote="(३) शेतकरी कुटुंबाचे बँक खाते आधार संलग्न असणे आवश्यक आहे.",
        ),
    ],

    # 2. PM Kisan
    "scheme-pm-kisan": [
        RequirementSlot(
            slot_id="SLOT-PMK-IDENTITY",
            scheme_id="scheme-pm-kisan",
            requirement_version="1.1.0",
            need_label={"en": "Aadhaar Identity", "mr": "आधार ओळख", "hi": "आधार पहचान"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-AADHAAR-CARD")],
            trust_tier=RequirementTrustTier.SOURCE_VERIFIED,
            source_type="OFFICIAL_PORTAL",
            source_reference="PM-KISAN Operational Guidelines",
            source_url="https://pmkisan.gov.in/Documents/Revised_Guidelines_PMKISAN.pdf",
            source_section="Eligibility Criteria, Item 3",
            source_relationship="CENTRAL_SCHEME_GUIDELINES",
            retrieved_at="2026-11-18T15:35:16.374425+00:00",
            evidence_sha256="73f3457ee474f6c0afa99f4fc17164e6a9b2b7dbd0ad360e155102e849d374d8",
            source_quote="3. Beneficiary farmer must have land registered in state revenue records and active bank account with Aadhaar seeding.",
        ),
        RequirementSlot(
            slot_id="SLOT-PMK-BANK",
            scheme_id="scheme-pm-kisan",
            requirement_version="1.1.0",
            need_label={"en": "Bank Passbook", "mr": "बँक पासबुक", "hi": "बैंक पासबुक"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-BANK-PASSBOOK")],
            trust_tier=RequirementTrustTier.SOURCE_VERIFIED,
            source_type="OFFICIAL_PORTAL",
            source_reference="PM-KISAN Operational Guidelines",
            source_url="https://pmkisan.gov.in/Documents/Revised_Guidelines_PMKISAN.pdf",
            source_section="Eligibility Criteria, Item 3",
            source_relationship="CENTRAL_SCHEME_GUIDELINES",
            retrieved_at="2026-11-18T15:35:16.374425+00:00",
            evidence_sha256="73f3457ee474f6c0afa99f4fc17164e6a9b2b7dbd0ad360e155102e849d374d8",
            source_quote="3. Beneficiary farmer must have land registered in state revenue records and active bank account with Aadhaar seeding.",
        ),
    ],

    # 3. Mukhyamantri Vayoshri Yojana (Senior Citizens 65+)
    "scheme-mukhyamantri-vayoshri": [
        RequirementSlot(
            slot_id="SLOT-VAYO-AGE-IDENTITY",
            scheme_id="scheme-mukhyamantri-vayoshri",
            requirement_version="1.1.0",
            need_label={"en": "Proof of Age & Identity", "mr": "वय व ओळख पुरावा", "hi": "आयु एवं पहचान प्रमाण"},
            kind=RequirementKind.MANDATORY,
            accepted=[
                AcceptedDocType("DOC-AADHAAR-CARD", constraints={"min_age": 65}),
                AcceptedDocType("DOC-DOMICILE-CERT"),
            ],
            trust_tier=RequirementTrustTier.SOURCE_VERIFIED,
            source_type="GOVERNMENT_RESOLUTION",
            source_reference="GR वयोश्री-२०२४/प्र.क्र.२५/सं.गा.यो (05-02-2024)",
            source_url="https://sjsa.maharashtra.gov.in/gr/Mukhyamantri_Vayoshri_2024.pdf",
            source_section="Eligibility Criteria, Clause 1",
            source_relationship="PRIMARY_SCHEME_GR",
            retrieved_at="2026-11-18T15:35:16.400713+00:00",
            evidence_sha256="132b3b49f69df82ee051462198509b442dd1afef0012bf2bf07f106718ce66d4",
            source_quote="१. अर्जदाराचे वय दिनांक ३१ डिसेंबर २०२३ रोजी ६५ वर्षे व त्यावरील ज्येष्ठ नागरिक असणे आवश्यक आहे.",
        ),
        RequirementSlot(
            slot_id="SLOT-VAYO-INCOME",
            scheme_id="scheme-mukhyamantri-vayoshri",
            requirement_version="1.1.0",
            need_label={"en": "Proof of Income", "mr": "उत्पन्न पुरावा", "hi": "आय प्रमाण"},
            kind=RequirementKind.MANDATORY,
            accepted=[
                AcceptedDocType("DOC-INCOME-CERT", constraints={"max_annual_income": 200000}),
            ],
            trust_tier=RequirementTrustTier.SOURCE_VERIFIED,
            source_type="GOVERNMENT_RESOLUTION",
            source_reference="GR वयोश्री-२०२४/प्र.क्र.२५/सं.गा.यो (05-02-2024)",
            source_url="https://sjsa.maharashtra.gov.in/gr/Mukhyamantri_Vayoshri_2024.pdf",
            source_section="Eligibility Criteria, Clause 3",
            source_relationship="PRIMARY_SCHEME_GR",
            retrieved_at="2026-11-18T15:35:16.400713+00:00",
            evidence_sha256="132b3b49f69df82ee051462198509b442dd1afef0012bf2bf07f106718ce66d4",
            source_quote="३. अर्जदाराचे वार्षिक उत्पन्न रु. २,००,०००/- च्या मर्यादेत असावे.",
        ),
        RequirementSlot(
            slot_id="SLOT-VAYO-DOMICILE",
            scheme_id="scheme-mukhyamantri-vayoshri",
            requirement_version="1.1.0",
            need_label={"en": "Proof of Residence", "mr": "रहिवासी पुरावा", "hi": "निवास प्रमाण"},
            kind=RequirementKind.MANDATORY,
            accepted=[
                AcceptedDocType("DOC-DOMICILE-CERT"),
            ],
            trust_tier=RequirementTrustTier.SOURCE_VERIFIED,
            source_type="GOVERNMENT_RESOLUTION",
            source_reference="GR वयोश्री-२०२४/प्र.क्र.२५/सं.गा.यो (05-02-2024)",
            source_url="https://sjsa.maharashtra.gov.in/gr/Mukhyamantri_Vayoshri_2024.pdf",
            source_section="Eligibility Criteria, Clause 2",
            source_relationship="PRIMARY_SCHEME_GR",
            retrieved_at="2026-11-18T15:35:16.400713+00:00",
            evidence_sha256="132b3b49f69df82ee051462198509b442dd1afef0012bf2bf07f106718ce66d4",
            source_quote="२. अर्जदार महाराष्ट्र राज्याचा रहिवासी असावा.",
        ),
        RequirementSlot(
            slot_id="SLOT-VAYO-BANK",
            scheme_id="scheme-mukhyamantri-vayoshri",
            requirement_version="1.1.0",
            need_label={"en": "Bank Account", "mr": "बँक खाते", "hi": "बैंक खाता"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-BANK-PASSBOOK")],
            trust_tier=RequirementTrustTier.SOURCE_VERIFIED,
            source_type="GOVERNMENT_RESOLUTION",
            source_reference="GR वयोश्री-२०२४/प्र.क्र.२५/सं.गा.यो (05-02-2024)",
            source_url="https://sjsa.maharashtra.gov.in/gr/Mukhyamantri_Vayoshri_2024.pdf",
            source_section="Eligibility Criteria, Clause 4",
            source_relationship="PRIMARY_SCHEME_GR",
            retrieved_at="2026-11-18T15:35:16.400713+00:00",
            evidence_sha256="132b3b49f69df82ee051462198509b442dd1afef0012bf2bf07f106718ce66d4",
            source_quote="४. शारीरिक दुर्बलता असणाऱ्या ज्येष्ठ नागरिकांना सहाय्यक उपकरणे खरेदीसाठी एकरकमी रु. ३,०००/- थेट बँक खात्यात जमा केले जातात.",
        ),
        RequirementSlot(
            slot_id="SLOT-VAYO-DISABILITY",
            scheme_id="scheme-mukhyamantri-vayoshri",
            requirement_version="1.1.0",
            need_label={"en": "Disability / Physical Debility Certificate", "mr": "दिव्यांगत्व / शारीरिक दुर्बलता प्रमाणपत्र", "hi": "दिव्यांगता / शारीरिक दुर्बलता प्रमाण-पत्र"},
            kind=RequirementKind.CONDITIONAL,
            applicability_condition={"is_divyang": True},
            accepted=[AcceptedDocType("DOC-DISABILITY-CERT", notes="UDID or Disability Medical Certificate (formal certificate requirement under research)")],
            trust_tier=RequirementTrustTier.UNDER_RESEARCH,
            source_type="GOVERNMENT_RESOLUTION",
            source_reference="GR वयोश्री-२०२४/प्र.क्र.२५/सं.गा.यो (05-02-2024)",
            source_url="https://sjsa.maharashtra.gov.in/gr/Mukhyamantri_Vayoshri_2024.pdf",
            source_section="Eligibility Criteria, Clause 4 (UDID/medical certificate clause not explicitly specified in excerpt)",
            source_relationship="PRIMARY_SCHEME_GR",
            retrieved_at="2026-11-18T15:35:16.400713+00:00",
            evidence_sha256="132b3b49f69df82ee051462198509b442dd1afef0012bf2bf07f106718ce66d4",
            source_quote="४. शारीरिक दुर्बलता असणाऱ्या ज्येष्ठ नागरिकांना सहाय्यक उपकरणे खरेदीसाठी एकरकमी रु. ३,०००/- थेट बँक खात्यात जमा केले जातात.",
        ),
    ],

    # 4. IGNDPS Disability Pension
    "scheme-igndps-disability-pension": [
        RequirementSlot(
            slot_id="SLOT-IGNDPS-DISABILITY",
            scheme_id="scheme-igndps-disability-pension",
            requirement_version="1.1.0",
            need_label={"en": "Disability Certificate (80%+ Severe Disability)", "mr": "दिव्यांगत्व प्रमाणपत्र (८०% किंवा अधिक)", "hi": "दिव्यांगता प्रमाण-पत्र (80% या अधिक)"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-DISABILITY-CERT", constraints={"min_disability_pct": 80})],
            trust_tier=RequirementTrustTier.SOURCE_VERIFIED,
            source_type="OFFICIAL_PORTAL",
            source_reference="NSAP IGNDPS Guidelines",
            source_url="https://nsap.nic.in/guidelines/IGNDPS_Guidelines.pdf",
            source_section="Eligibility Criteria, Item 2",
            source_relationship="CENTRAL_SCHEME_GUIDELINES",
            retrieved_at="2026-11-18T15:35:16.354927+00:00",
            evidence_sha256="8cfa2a47da085158cfa28a2b872c6bb908e56c2d339588f6283c975a6dded5c4",
            source_quote="2. Minimum disability percentage must be 80% or severe multiple disability as certified by competent medical authority.",
        ),
        RequirementSlot(
            slot_id="SLOT-IGNDPS-INCOME",
            scheme_id="scheme-igndps-disability-pension",
            requirement_version="1.1.0",
            need_label={"en": "BPL Household Proof", "mr": "दारिद्र्यरेषेखालील (BPL) कुटुंब पुरावा", "hi": "बीपीएल परिवार प्रमाण"},
            kind=RequirementKind.MANDATORY,
            accepted=[
                AcceptedDocType("DOC-RATION-CARD", constraints={"card_type": "YELLOW"}),
            ],
            trust_tier=RequirementTrustTier.SOURCE_VERIFIED,
            source_type="OFFICIAL_PORTAL",
            source_reference="NSAP IGNDPS Guidelines",
            source_url="https://nsap.nic.in/guidelines/IGNDPS_Guidelines.pdf",
            source_section="Eligibility Criteria, Item 3",
            source_relationship="CENTRAL_SCHEME_GUIDELINES",
            retrieved_at="2026-11-18T15:35:16.354927+00:00",
            evidence_sha256="8cfa2a47da085158cfa28a2b872c6bb908e56c2d339588f6283c975a6dded5c4",
            source_quote="3. The applicant must belong to a household living below poverty line according to BPL list.",
        ),
        RequirementSlot(
            slot_id="SLOT-IGNDPS-IDENTITY",
            scheme_id="scheme-igndps-disability-pension",
            requirement_version="1.1.0",
            need_label={"en": "Age & Identity Proof (18–79 Years)", "mr": "वय व ओळख पुरावा (१८–७९ वर्षे)", "hi": "आयु एवं पहचान प्रमाण (18–79 वर्ष)"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-AADHAAR-CARD")],
            trust_tier=RequirementTrustTier.UNDER_RESEARCH,
            source_type="OFFICIAL_PORTAL",
            source_reference="NSAP IGNDPS Guidelines",
            source_url="https://nsap.nic.in/guidelines/IGNDPS_Guidelines.pdf",
            source_section="Eligibility Criteria, Item 1 (specific identity card not quoted in guideline excerpt)",
            source_relationship="CENTRAL_SCHEME_GUIDELINES",
            retrieved_at="2026-11-18T15:35:16.354927+00:00",
            evidence_sha256="8cfa2a47da085158cfa28a2b872c6bb908e56c2d339588f6283c975a6dded5c4",
            source_quote="1. The applicant must be a person with severe disability aged 18 to 79 years.",
        ),
        RequirementSlot(
            slot_id="SLOT-IGNDPS-BANK",
            scheme_id="scheme-igndps-disability-pension",
            requirement_version="1.1.0",
            need_label={"en": "Bank Account", "mr": "बँक खाते", "hi": "बैंक खाता"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-BANK-PASSBOOK")],
            trust_tier=RequirementTrustTier.UNDER_RESEARCH,
            source_type="OFFICIAL_PORTAL",
            source_reference="NSAP IGNDPS Guidelines",
            source_url="https://nsap.nic.in/guidelines/IGNDPS_Guidelines.pdf",
            source_section="Guideline excerpt omits explicit bank document specification",
            source_relationship="CENTRAL_SCHEME_GUIDELINES",
            retrieved_at="2026-11-18T15:35:16.354927+00:00",
            evidence_sha256="8cfa2a47da085158cfa28a2b872c6bb908e56c2d339588f6283c975a6dded5c4",
            source_quote=None,
        ),
    ],

    # 5. IGNWPS Widow Pension
    "scheme-ignwps-widow-pension": [
        RequirementSlot(
            slot_id="SLOT-IGNWPS-INCOME",
            scheme_id="scheme-ignwps-widow-pension",
            requirement_version="1.1.0",
            need_label={"en": "BPL Household Proof", "mr": "दारिद्र्यरेषेखालील (BPL) कुटुंब पुरावा", "hi": "बीपीएल परिवार प्रमाण"},
            kind=RequirementKind.MANDATORY,
            accepted=[
                AcceptedDocType("DOC-RATION-CARD", constraints={"card_type": "YELLOW"}),
            ],
            trust_tier=RequirementTrustTier.SOURCE_VERIFIED,
            source_type="OFFICIAL_PORTAL",
            source_reference="NSAP IGNWPS Guidelines",
            source_url="https://nsap.nic.in/guidelines/IGNWPS_Guidelines.pdf",
            source_section="Eligibility Criteria, Item 2",
            source_relationship="CENTRAL_SCHEME_GUIDELINES",
            retrieved_at="2026-11-18T15:35:16.352772+00:00",
            evidence_sha256="08ffc59841fd2d9909b47febbf6b70987df44d41490700e4dcc18e2542e5b4d8",
            source_quote="2. The applicant must belong to a household living below poverty line according to the BPL census.",
        ),
        RequirementSlot(
            slot_id="SLOT-IGNWPS-IDENTITY",
            scheme_id="scheme-ignwps-widow-pension",
            requirement_version="1.1.0",
            need_label={"en": "Age & Identity Proof (40–79 Years)", "mr": "वय व ओळख पुरावा (४०–७९ वर्षे)", "hi": "आयु एवं पहचान प्रमाण (40–79 वर्ष)"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-AADHAAR-CARD")],
            trust_tier=RequirementTrustTier.UNDER_RESEARCH,
            source_type="OFFICIAL_PORTAL",
            source_reference="NSAP IGNWPS Guidelines",
            source_url="https://nsap.nic.in/guidelines/IGNWPS_Guidelines.pdf",
            source_section="Eligibility Criteria, Item 1 (specific identity card not quoted in guideline excerpt)",
            source_relationship="CENTRAL_SCHEME_GUIDELINES",
            retrieved_at="2026-11-18T15:35:16.352772+00:00",
            evidence_sha256="08ffc59841fd2d9909b47febbf6b70987df44d41490700e4dcc18e2542e5b4d8",
            source_quote="1. The applicant must be a widow aged between 40 and 79 years.",
        ),
        RequirementSlot(
            slot_id="SLOT-IGNWPS-BANK",
            scheme_id="scheme-ignwps-widow-pension",
            requirement_version="1.1.0",
            need_label={"en": "Bank Passbook", "mr": "बँक पासबुक", "hi": "बैंक पासबुक"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-BANK-PASSBOOK")],
            trust_tier=RequirementTrustTier.UNDER_RESEARCH,
            source_type="OFFICIAL_PORTAL",
            source_reference="NSAP IGNWPS Guidelines",
            source_url="https://nsap.nic.in/guidelines/IGNWPS_Guidelines.pdf",
            source_section="Guideline excerpt omits explicit bank document specification",
            source_relationship="CENTRAL_SCHEME_GUIDELINES",
            retrieved_at="2026-11-18T15:35:16.352772+00:00",
            evidence_sha256="08ffc59841fd2d9909b47febbf6b70987df44d41490700e4dcc18e2542e5b4d8",
            source_quote=None,
        ),
    ],

    # 6. EBC Tuition Waiver
    "scheme-ebc-tuition-waiver": [
        RequirementSlot(
            slot_id="SLOT-EBC-DOMICILE",
            scheme_id="scheme-ebc-tuition-waiver",
            requirement_version="1.1.0",
            need_label={"en": "Domicile Certificate", "mr": "अधिवास दाखला", "hi": "अधिवास प्रमाण-पत्र"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-DOMICILE-CERT")],
            trust_tier=RequirementTrustTier.SOURCE_VERIFIED,
            source_type="GOVERNMENT_RESOLUTION",
            source_reference="GR संकीर्ण-२०१७/प्र.क्र.१२२/विशि-३ (07-10-2017)",
            source_url="https://mahadbt.maharashtra.gov.in/scheme_rules/EBC_Shahu_Maharaj.pdf",
            source_section="Eligibility Conditions, Clause 2",
            source_relationship="PRIMARY_SCHEME_GR",
            retrieved_at="2026-11-18T15:35:16.367284+00:00",
            evidence_sha256="51dda36bfec27f237eb4b0b572e36afaf9995095a10233a1af2e982a024bce95",
            source_quote="२. अर्जदार विद्यार्थी महाराष्ट्र राज्याचा रहिवासी असणे आवश्यक आहे.",
        ),
        RequirementSlot(
            slot_id="SLOT-EBC-INCOME",
            scheme_id="scheme-ebc-tuition-waiver",
            requirement_version="1.1.0",
            need_label={"en": "Income Certificate (Under ₹8 Lakh)", "mr": "उत्पन्नाचा दाखला (८ लाखांच्या आत)", "hi": "आय प्रमाण-पत्र (8 लाख के भीतर)"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-INCOME-CERT", constraints={"max_annual_income": 800000})],
            trust_tier=RequirementTrustTier.SOURCE_VERIFIED,
            source_type="GOVERNMENT_RESOLUTION",
            source_reference="GR संकीर्ण-२०१७/प्र.क्र.१२२/विशि-३ (07-10-2017)",
            source_url="https://mahadbt.maharashtra.gov.in/scheme_rules/EBC_Shahu_Maharaj.pdf",
            source_section="Eligibility Conditions, Clause 3",
            source_relationship="PRIMARY_SCHEME_GR",
            retrieved_at="2026-11-18T15:35:16.367284+00:00",
            evidence_sha256="51dda36bfec27f237eb4b0b572e36afaf9995095a10233a1af2e982a024bce95",
            source_quote="३. कौटुंबिक वार्षिक उत्पन्न मर्यादा रु. ८,००,०००/- पर्यंत असणे आवश्यक आहे.",
        ),
        RequirementSlot(
            slot_id="SLOT-EBC-BANK",
            scheme_id="scheme-ebc-tuition-waiver",
            requirement_version="1.1.0",
            need_label={"en": "Student Bank Passbook", "mr": "विद्यार्थ्याचे बँक पासबुक", "hi": "विद्यार्थी बैंक पासबुक"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-BANK-PASSBOOK")],
            trust_tier=RequirementTrustTier.UNDER_RESEARCH,
            source_type="GOVERNMENT_RESOLUTION",
            source_reference="GR संकीर्ण-२०१७/प्र.क्र.१२२/विशि-३ (07-10-2017)",
            source_url="https://mahadbt.maharashtra.gov.in/scheme_rules/EBC_Shahu_Maharaj.pdf",
            source_section="Excerpt omits explicit student passbook requirement",
            source_relationship="PRIMARY_SCHEME_GR",
            retrieved_at="2026-11-18T15:35:16.367284+00:00",
            evidence_sha256="51dda36bfec27f237eb4b0b572e36afaf9995095a10233a1af2e982a024bce95",
            source_quote=None,
        ),
        RequirementSlot(
            slot_id="SLOT-EBC-RATION",
            scheme_id="scheme-ebc-tuition-waiver",
            requirement_version="1.1.0",
            need_label={"en": "Ration Card (Optional Supporting Proof)", "mr": "शिधापत्रिका (पर्यायी साहाय्यक पुरावा)", "hi": "राशन कार्ड (वैकल्पिक सहायक प्रमाण)"},
            kind=RequirementKind.OPTIONAL,
            accepted=[AcceptedDocType("DOC-RATION-CARD")],
            trust_tier=RequirementTrustTier.UNDER_RESEARCH,
            source_type="GOVERNMENT_RESOLUTION",
            source_reference="GR संकीर्ण-२०१७/प्र.क्र.१२२/विशि-३ (07-10-2017)",
            source_url="https://mahadbt.maharashtra.gov.in/scheme_rules/EBC_Shahu_Maharaj.pdf",
            source_section="Canonical record lists Ration Card as optional; not quoted in raw excerpt",
            source_relationship="PRIMARY_SCHEME_GR",
            retrieved_at="2026-11-18T15:35:16.367284+00:00",
            evidence_sha256="51dda36bfec27f237eb4b0b572e36afaf9995095a10233a1af2e982a024bce95",
            source_quote=None,
        ),
    ],

    # 7. Post-Matric OBC Scholarship (POLICY_UNRESOLVED: POL-OBC-01)
    "candidate-post-matric-obc": [
        RequirementSlot(
            slot_id="SLOT-OBC-INCOME",
            scheme_id="candidate-post-matric-obc",
            requirement_version="1.1.0",
            need_label={"en": "Income Certificate (Income Cap Policy Unresolved)", "mr": "उत्पन्नाचा दाखला (उत्पन्न मर्यादा धोरण अनिर्णित)", "hi": "आय प्रमाण-पत्र (आय सीमा नीति अनिर्णीत)"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-INCOME-CERT")],
            trust_tier=RequirementTrustTier.CONFLICTING,
            source_type="GOVERNMENT_RESOLUTION",
            source_reference="GR बीबीसी-२०१३/प्र.क्र.५५/मावक (POL-OBC-01: ₹1.0L GR vs ₹1.5L–₹2.5L Portal)",
            source_url="https://mahadbt.maharashtra.gov.in/scheme_rules/Post_Matric_OBC.pdf",
            source_section="Eligibility Conditions, Item 2 (conflicting ceiling across GR vs MahaDBT portal)",
            source_relationship="POLICY_CONFLICTING_GR_VS_PORTAL",
            retrieved_at="2026-11-18T15:35:16.362763+00:00",
            evidence_sha256="b33b768a9c0110eb9c8c8d9c105964ef4f9cd0a2ba3c53defe934791591b4521",
            source_quote="2. Family annual income ceiling of Rs. 1,50,000 to Rs. 2,50,000 for maintenance allowance and tuition fees.",
        ),
        RequirementSlot(
            slot_id="SLOT-OBC-DOMICILE",
            scheme_id="candidate-post-matric-obc",
            requirement_version="1.1.0",
            need_label={"en": "Domicile Certificate", "mr": "अधिवास दाखला", "hi": "अधिवास प्रमाण-पत्र"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-DOMICILE-CERT")],
            trust_tier=RequirementTrustTier.UNDER_RESEARCH,
            source_type="OFFICIAL_PORTAL",
            source_reference="GR बीबीसी-२०१३/प्र.क्र.५५/मावक / MahaDBT Rules",
            source_url="https://mahadbt.maharashtra.gov.in/scheme_rules/Post_Matric_OBC.pdf",
            source_section="Excerpt omits explicit domicile certificate requirement",
            source_relationship="DEPARTMENTAL_PORTAL_RULES",
            retrieved_at="2026-11-18T15:35:16.362763+00:00",
            evidence_sha256="b33b768a9c0110eb9c8c8d9c105964ef4f9cd0a2ba3c53defe934791591b4521",
            source_quote=None,
        ),
        RequirementSlot(
            slot_id="SLOT-OBC-BANK",
            scheme_id="candidate-post-matric-obc",
            requirement_version="1.1.0",
            need_label={"en": "Bank Account", "mr": "बँक खाते", "hi": "बैंक खाता"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-BANK-PASSBOOK")],
            trust_tier=RequirementTrustTier.UNDER_RESEARCH,
            source_type="OFFICIAL_PORTAL",
            source_reference="GR बीबीसी-२०१३/प्र.क्र.५५/मावक / MahaDBT Rules",
            source_url="https://mahadbt.maharashtra.gov.in/scheme_rules/Post_Matric_OBC.pdf",
            source_section="Excerpt omits explicit bank account requirement",
            source_relationship="DEPARTMENTAL_PORTAL_RULES",
            retrieved_at="2026-11-18T15:35:16.362763+00:00",
            evidence_sha256="b33b768a9c0110eb9c8c8d9c105964ef4f9cd0a2ba3c53defe934791591b4521",
            source_quote=None,
        ),
    ],

    # 8. CMEGP Self-Employment
    "scheme-cmegp-self-employment": [
        RequirementSlot(
            slot_id="SLOT-CMEGP-DOMICILE",
            scheme_id="scheme-cmegp-self-employment",
            requirement_version="1.1.0",
            need_label={"en": "Domicile Certificate", "mr": "अधिवास दाखला", "hi": "अधिवास प्रमाण-पत्र"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-DOMICILE-CERT")],
            trust_tier=RequirementTrustTier.SOURCE_VERIFIED,
            source_type="GOVERNMENT_RESOLUTION",
            source_reference="Industries Dept GR 01-08-2019 / CMEGP Rules",
            source_url="https://maha-cmegp.gov.in/docs/CMEGP_Rules.pdf",
            source_section="Eligibility Criteria, Item 1",
            source_relationship="PRIMARY_SCHEME_GUIDELINES",
            retrieved_at="2026-11-18T15:35:16.387284+00:00",
            evidence_sha256="d8f5ea840cf0df4d7da532a6f282ba1942490878bb70b7399f6b987e0de491ec",
            source_quote="1. Applicant must be a permanent resident of Maharashtra.",
        ),
        RequirementSlot(
            slot_id="SLOT-CMEGP-IDENTITY",
            scheme_id="scheme-cmegp-self-employment",
            requirement_version="1.1.0",
            need_label={"en": "Aadhaar Card", "mr": "आधार कार्ड", "hi": "आधार कार्ड"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-AADHAAR-CARD")],
            trust_tier=RequirementTrustTier.UNDER_RESEARCH,
            source_type="OFFICIAL_PORTAL",
            source_reference="Industries Dept GR 01-08-2019 / CMEGP Rules",
            source_url="https://maha-cmegp.gov.in/docs/CMEGP_Rules.pdf",
            source_section="Excerpt omits explicit Aadhaar card citation",
            source_relationship="PRIMARY_SCHEME_GUIDELINES",
            retrieved_at="2026-11-18T15:35:16.387284+00:00",
            evidence_sha256="d8f5ea840cf0df4d7da532a6f282ba1942490878bb70b7399f6b987e0de491ec",
            source_quote=None,
        ),
        RequirementSlot(
            slot_id="SLOT-CMEGP-BANK",
            scheme_id="scheme-cmegp-self-employment",
            requirement_version="1.1.0",
            need_label={"en": "Bank Passbook", "mr": "बँक पासबुक", "hi": "बैंक पासबुक"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-BANK-PASSBOOK")],
            trust_tier=RequirementTrustTier.UNDER_RESEARCH,
            source_type="OFFICIAL_PORTAL",
            source_reference="Industries Dept GR 01-08-2019 / CMEGP Rules",
            source_url="https://maha-cmegp.gov.in/docs/CMEGP_Rules.pdf",
            source_section="Item 4 references bank loan facilitation; passbook proof not specified in excerpt",
            source_relationship="PRIMARY_SCHEME_GUIDELINES",
            retrieved_at="2026-11-18T15:35:16.387284+00:00",
            evidence_sha256="d8f5ea840cf0df4d7da532a6f282ba1942490878bb70b7399f6b987e0de491ec",
            source_quote=None,
        ),
    ],

    # 9. Annasaheb Patil IR2 (Credit Subsidy)
    "scheme-annasaheb-patil-ir2": [
        RequirementSlot(
            slot_id="SLOT-AP-DOMICILE",
            scheme_id="scheme-annasaheb-patil-ir2",
            requirement_version="1.1.0",
            need_label={"en": "Domicile Certificate", "mr": "अधिवास दाखला", "hi": "अधिवास प्रमाण-पत्र"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-DOMICILE-CERT")],
            trust_tier=RequirementTrustTier.SOURCE_VERIFIED,
            source_type="GOVERNMENT_RESOLUTION",
            source_reference="AMVDC Guidelines / GR 07-02-2018",
            source_url="https://annasahebpatil.maharashtra.gov.in/gr/Vyaj_Partava_2023.pdf",
            source_section="Eligibility Criteria, Clause 1(2)",
            source_relationship="PRIMARY_SCHEME_GR",
            retrieved_at="2026-11-18T15:35:16.389297+00:00",
            evidence_sha256="e2a6ede4fe1257e902f4a63c0ca4d735070829098ac7a7d422e87d222f9cfb6e",
            source_quote="(२) अर्जदार महाराष्ट्र राज्याचा नागरिक असावा.",
        ),
        RequirementSlot(
            slot_id="SLOT-AP-INCOME",
            scheme_id="scheme-annasaheb-patil-ir2",
            requirement_version="1.1.0",
            need_label={"en": "Income Certificate (Up to ₹8 Lakh)", "mr": "उत्पन्नाचा दाखला (८ लाखांच्या आत)", "hi": "आय प्रमाण-पत्र (8 लाख तक)"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-INCOME-CERT", constraints={"max_annual_income": 800000})],
            trust_tier=RequirementTrustTier.SOURCE_VERIFIED,
            source_type="GOVERNMENT_RESOLUTION",
            source_reference="AMVDC Guidelines / GR 07-02-2018",
            source_url="https://annasahebpatil.maharashtra.gov.in/gr/Vyaj_Partava_2023.pdf",
            source_section="Eligibility Criteria, Clause 1(4)",
            source_relationship="PRIMARY_SCHEME_GR",
            retrieved_at="2026-11-18T15:35:16.389297+00:00",
            evidence_sha256="e2a6ede4fe1257e902f4a63c0ca4d735070829098ac7a7d422e87d222f9cfb6e",
            source_quote="(४) वार्षिक कौटुंबिक उत्पन्न रु. ८,००,०००/- पर्यंत असावे.",
        ),
        RequirementSlot(
            slot_id="SLOT-AP-IDENTITY",
            scheme_id="scheme-annasaheb-patil-ir2",
            requirement_version="1.1.0",
            need_label={"en": "Aadhaar Card", "mr": "आधार कार्ड", "hi": "आधार कार्ड"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-AADHAAR-CARD")],
            trust_tier=RequirementTrustTier.UNDER_RESEARCH,
            source_type="OFFICIAL_PORTAL",
            source_reference="AMVDC Guidelines / GR 07-02-2018",
            source_url="https://annasahebpatil.maharashtra.gov.in/gr/Vyaj_Partava_2023.pdf",
            source_section="Excerpt omits explicit Aadhaar card requirement",
            source_relationship="PRIMARY_SCHEME_GR",
            retrieved_at="2026-11-18T15:35:16.389297+00:00",
            evidence_sha256="e2a6ede4fe1257e902f4a63c0ca4d735070829098ac7a7d422e87d222f9cfb6e",
            source_quote=None,
        ),
    ],

    # 10. Ramai Awas Yojana (Rural Housing)
    "scheme-ramai-awas-yojana": [
        RequirementSlot(
            slot_id="SLOT-RAMAI-DOMICILE",
            scheme_id="scheme-ramai-awas-yojana",
            requirement_version="1.1.0",
            need_label={"en": "15-Year Maharashtra Domicile Proof", "mr": "१५ वर्षे वास्तव्याचा रहिवासी दाखला", "hi": "15 वर्ष महाराष्ट्र निवास प्रमाण"},
            kind=RequirementKind.MANDATORY,
            accepted=[
                AcceptedDocType("DOC-DOMICILE-CERT"),
            ],
            trust_tier=RequirementTrustTier.SOURCE_VERIFIED,
            source_type="GOVERNMENT_RESOLUTION",
            source_reference="GR घरायो-२०१५/प्र.क्र.५५/बांधकाम (24-06-2015)",
            source_url="https://sjsa.maharashtra.gov.in/gr/Ramai_Gharkul_Guidelines.pdf",
            source_section="Eligibility Criteria, Clause 2",
            source_relationship="PRIMARY_SCHEME_GR",
            retrieved_at="2026-11-18T15:35:16.392854+00:00",
            evidence_sha256="171c5b680196307f0c5e52cade482e4ca59b1a9c6d0a9f8e1223fd5e8603c20e",
            source_quote="२. अर्जदार महाराष्ट्र राज्यातील किमान १५ वर्षे वास्तव्य असणारा रहिवासी असावा.",
        ),
        RequirementSlot(
            slot_id="SLOT-RAMAI-INCOME",
            scheme_id="scheme-ramai-awas-yojana",
            requirement_version="1.1.0",
            need_label={"en": "Income Certificate (₹1L Rural / ₹3L Urban)", "mr": "उत्पन्न पुरावा (ग्रामीण ₹१ लाख / नागरी ₹३ लाख)", "hi": "आय प्रमाण (ग्रामीण ₹1 लाख / शहरी ₹3 लाख)"},
            kind=RequirementKind.MANDATORY,
            accepted=[
                AcceptedDocType("DOC-INCOME-CERT", constraints={"max_annual_income": 100000}, notes="Rural ceiling ₹1,00,000; Urban ceiling ₹3,00,000 per Clause 3"),
            ],
            trust_tier=RequirementTrustTier.SOURCE_VERIFIED,
            source_type="GOVERNMENT_RESOLUTION",
            source_reference="GR घरायो-२०१५/प्र.क्र.५५/बांधकाम (24-06-2015)",
            source_url="https://sjsa.maharashtra.gov.in/gr/Ramai_Gharkul_Guidelines.pdf",
            source_section="Eligibility Criteria, Clause 3",
            source_relationship="PRIMARY_SCHEME_GR",
            retrieved_at="2026-11-18T15:35:16.392854+00:00",
            evidence_sha256="171c5b680196307f0c5e52cade482e4ca59b1a9c6d0a9f8e1223fd5e8603c20e",
            source_quote="३. वार्षिक कौटुंबिक उत्पन्न ग्रामीण भागासाठी रु. १,००,०००/- व नागरी भागासाठी रु. ३,००,०००/- पर्यंत असणे आवश्यक आहे.",
        ),
        RequirementSlot(
            slot_id="SLOT-RAMAI-IDENTITY",
            scheme_id="scheme-ramai-awas-yojana",
            requirement_version="1.1.0",
            need_label={"en": "Identity Proof", "mr": "ओळख पुरावा", "hi": "पहचान प्रमाण"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-AADHAAR-CARD")],
            trust_tier=RequirementTrustTier.UNDER_RESEARCH,
            source_type="GOVERNMENT_RESOLUTION",
            source_reference="GR घरायो-२०१५/प्र.क्र.५५/बांधकाम (24-06-2015)",
            source_url="https://sjsa.maharashtra.gov.in/gr/Ramai_Gharkul_Guidelines.pdf",
            source_section="Excerpt omits explicit Aadhaar card citation",
            source_relationship="PRIMARY_SCHEME_GR",
            retrieved_at="2026-11-18T15:35:16.392854+00:00",
            evidence_sha256="171c5b680196307f0c5e52cade482e4ca59b1a9c6d0a9f8e1223fd5e8603c20e",
            source_quote=None,
        ),
        RequirementSlot(
            slot_id="SLOT-RAMAI-BANK",
            scheme_id="scheme-ramai-awas-yojana",
            requirement_version="1.1.0",
            need_label={"en": "Bank Account", "mr": "बँक खाते", "hi": "बैंक खाता"},
            kind=RequirementKind.MANDATORY,
            accepted=[AcceptedDocType("DOC-BANK-PASSBOOK")],
            trust_tier=RequirementTrustTier.UNDER_RESEARCH,
            source_type="GOVERNMENT_RESOLUTION",
            source_reference="GR घरायो-२०१५/प्र.क्र.५५/बांधकाम (24-06-2015)",
            source_url="https://sjsa.maharashtra.gov.in/gr/Ramai_Gharkul_Guidelines.pdf",
            source_section="Excerpt omits explicit bank passbook citation",
            source_relationship="PRIMARY_SCHEME_GR",
            retrieved_at="2026-11-18T15:35:16.392854+00:00",
            evidence_sha256="171c5b680196307f0c5e52cade482e4ca59b1a9c6d0a9f8e1223fd5e8603c20e",
            source_quote=None,
        ),
    ],
}


LEGACY_DOCTYPE_TO_DV: dict[str, str] = {
    "income_certificate": "DOC-INCOME-CERT",
    "domicile_certificate": "DOC-DOMICILE-CERT",
    "aadhaar_card": "DOC-AADHAAR-CARD",
    "ration_card": "DOC-RATION-CARD",
    "bank_passbook": "DOC-BANK-PASSBOOK",
    "disability_certificate": "DOC-DISABILITY-CERT",
    "udid_card": "DOC-DISABILITY-CERT",
}


def map_persisted_doc_to_dv_record(record: dict[str, Any]) -> dict[str, Any]:
    """Deterministically map a persisted citizen_scheme_documents row to the DV slot evaluator contract.

    Never fabricates a DocTypeProfile ID from OCR predictions or fuzzy filename guesses.
    If document_type is 'unknown', 'other', or unrecognized, doctype_id remains None and the
    record is preserved with mapping_status='UNMAPPED_UNCERTAIN'.
    """
    doc_id = record.get("document_id") or record.get("doc_id")
    status = str(record.get("status") or "").strip().lower()
    ext = record.get("extracted") if isinstance(record.get("extracted"), dict) else {}
    raw_doc_type = str(ext.get("document_type") or record.get("document_type") or "unknown").strip().lower()

    explicit_dt = ext.get("doctype_id") or record.get("doctype_id")
    if isinstance(explicit_dt, str) and explicit_dt in ALL_DOCTYPES:
        mapped_dt: str | None = explicit_dt
    elif raw_doc_type in LEGACY_DOCTYPE_TO_DV:
        mapped_dt = LEGACY_DOCTYPE_TO_DV[raw_doc_type]
    else:
        mapped_dt = None

    processing_method = str(ext.get("processing_method") or "").strip().upper()
    ocr_uncertainty = bool(ext.get("ocr_uncertainty", False))
    confidence_val = ext.get("confidence")

    if status and status != "active":
        mapping_status = "INACTIVE"
        doc_status = "NOT_ACTIVE"
    elif mapped_dt is None:
        mapping_status = "UNMAPPED_UNCERTAIN"
        doc_status = "UNSURE"
    elif processing_method == "QUALITY_FAILURE":
        mapping_status = "QUALITY_NEEDS_FIXING"
        doc_status = "NEEDS_FIXING"
    elif ocr_uncertainty or (isinstance(confidence_val, (int, float)) and 0 < float(confidence_val) < 0.5):
        mapping_status = "OCR_UNCERTAIN"
        doc_status = "UNSURE"
    else:
        mapping_status = "MAPPED"
        doc_status = "RECEIVED"

    return {
        "doc_id": doc_id,
        "doctype_id": mapped_dt,
        "document_type": raw_doc_type,
        "mapping_status": mapping_status,
        "doc_status": doc_status,
        "version": record.get("version"),
        "record_status": record.get("status"),
        "source_file_sha256": record.get("source_file_sha256"),
        "filename": record.get("filename"),
        "ration_card_type": ext.get("ration_card_type") or ext.get("card_type"),
        "annual_family_income": ext.get("annual_family_income"),
    }


def extract_slot_relevant_profile(citizen_profile: Any) -> dict[str, Any]:
    """Extract only confirmed slot-relevant fields from a CitizenProfile without inferring False from None."""
    if citizen_profile is None:
        return {}

    def _get(field_name: str) -> Any:
        if isinstance(citizen_profile, dict):
            return citizen_profile.get(field_name)
        return getattr(citizen_profile, field_name, None)

    extracted: dict[str, Any] = {}
    has_disability = _get("has_disability")
    disability_pct = _get("disability_percentage")
    if has_disability is not None:
        extracted["is_divyang"] = bool(has_disability)
    elif disability_pct is not None:
        extracted["is_divyang"] = float(disability_pct) > 0
    return extracted


def get_scheme_slots(scheme_id: str) -> list[RequirementSlot]:
    """Retrieve requirement slots for a scheme, or return honest unconfirmed fallback (§4.4)."""
    if scheme_id in PILOT_SCHEME_SLOTS:
        return PILOT_SCHEME_SLOTS[scheme_id]

    # Non-pilot scheme: honest fallback per ADR 001 and Law L1 & L12
    return [
        RequirementSlot(
            slot_id=f"SLOT-UNCONFIRMED-{scheme_id}",
            scheme_id=scheme_id,
            requirement_version="1.0.0",
            need_label={
                "en": "Official Document Requirements Pending Verification",
                "mr": "अधिकृत कागदपत्रांची यादी पडताळणी प्रक्रियेत आहे",
                "hi": "आधिकारिक दस्तावेज़ सूची सत्यापन प्रक्रिया में है",
            },
            kind=RequirementKind.MANDATORY,
            accepted=[],
            trust_tier=RequirementTrustTier.UNKNOWN,
            source_type="OFFICIAL_PORTAL",
            source_reference="https://aaplesarkar.mahaonline.gov.in",
            source_quote="Official document list is being verified against Government Resolutions. Please consult the nearest Setu / Tahsil Kendra.",
        )
    ]


def _doc_matches_accepted_constraints(doc: dict[str, Any], accepted: AcceptedDocType) -> bool:
    """Check deterministic constraints only when the field is explicitly recorded on the document."""
    constraints = accepted.constraints or {}
    if not constraints:
        return True
    expected_card = constraints.get("card_type")
    recorded_card = doc.get("ration_card_type") or doc.get("card_type")
    if expected_card and recorded_card:
        rec_upper = str(recorded_card).strip().upper()
        if expected_card.upper() not in rec_upper:
            return False
    return True


def evaluate_slots_for_citizen(
    scheme_id: str,
    citizen_profile: dict[str, Any] | None = None,
    uploaded_docs: list[dict[str, Any]] | None = None,
    *,
    slots_override: list[RequirementSlot] | None = None,
) -> NeedsSummary:
    """Evaluate slots for a citizen and compute honest denominator (§4.3).

    Formula:
    'N of M needs covered'
    M = applicable mandatory slots + conditional slots whose applicability is True.
    Slots whose trust_tier is not APPROVED or SOURCE_VERIFIED (e.g. UNKNOWN,
    UNDER_RESEARCH, SECONDARY_ONLY, CONFLICTING) never enter the mandatory
    denominator M and always evaluate to REQUIREMENT_UNCONFIRMED.
    """
    profile = citizen_profile or {}
    docs = uploaded_docs or []
    slots = slots_override if slots_override is not None else get_scheme_slots(scheme_id)

    evaluations: list[SlotEvaluation] = []
    applicable_count = 0
    satisfied_count = 0
    unknown_conditional_count = 0
    unconfirmed_count = 0

    # Index uploaded docs by doctype_id (preserving all candidates per doctype_id)
    docs_by_doctype: dict[str, list[dict[str, Any]]] = {}
    for doc in docs:
        dt = doc.get("doctype_id")
        if dt and doc.get("doc_status") != "NOT_ACTIVE":
            docs_by_doctype.setdefault(dt, []).append(doc)

    for slot in slots:
        # Unsupported, conflicting, under-research or unconfirmed requirements never become mandatory
        if slot.trust_tier not in CONFIRMED_TRUST_TIERS:
            unconfirmed_count += 1
            evaluations.append(
                SlotEvaluation(
                    slot=slot,
                    state=SlotState.REQUIREMENT_UNCONFIRMED,
                    is_applicable=None,
                    explanation_key="slot.unconfirmed",
                )
            )
            continue

        # Check applicability
        is_applicable: bool | None = True
        if slot.kind == RequirementKind.CONDITIONAL:
            if not slot.applicability_condition:
                is_applicable = None
            else:
                # Three-valued condition check e.g. {"is_divyang": True}: missing or None stays UNKNOWN
                is_met = True
                has_unknown = False
                for k, expected_v in slot.applicability_condition.items():
                    if k not in profile or profile[k] is None:
                        has_unknown = True
                        break
                    if profile[k] != expected_v:
                        is_met = False
                        break

                if has_unknown:
                    is_applicable = None
                else:
                    is_applicable = is_met

        if is_applicable is None:
            unknown_conditional_count += 1
            evaluations.append(
                SlotEvaluation(
                    slot=slot,
                    state=SlotState.NOT_STARTED,
                    is_applicable=None,
                    explanation_key="slot.conditional_unknown",
                )
            )
            continue

        if is_applicable is False:
            evaluations.append(
                SlotEvaluation(
                    slot=slot,
                    state=SlotState.NOT_APPLICABLE,
                    is_applicable=False,
                    explanation_key="slot.conditional_not_applicable",
                )
            )
            continue

        # Slot is applicable -> increments denominator M
        if slot.kind != RequirementKind.OPTIONAL:
            applicable_count += 1

        # Check alternatives: does any valid uploaded doc satisfy one of the accepted doctypes?
        satisfied_doc = None
        satisfied_dt = None
        needs_fixing_doc = None
        unsure_doc = None

        for accepted in slot.accepted:
            candidates = docs_by_doctype.get(accepted.doctype_id, [])
            for cand in candidates:
                d_stat = cand.get("doc_status")
                if d_stat in (None, "RECEIVED", "SATISFIED"):
                    if _doc_matches_accepted_constraints(cand, accepted):
                        satisfied_doc = cand
                        satisfied_dt = accepted.doctype_id
                        break
                    elif unsure_doc is None:
                        unsure_doc = cand
                elif d_stat == "NEEDS_FIXING" and needs_fixing_doc is None:
                    needs_fixing_doc = cand
                elif d_stat == "UNSURE" and unsure_doc is None:
                    unsure_doc = cand
            if satisfied_doc:
                break

        if satisfied_doc:
            if slot.kind != RequirementKind.OPTIONAL:
                satisfied_count += 1
            evaluations.append(
                SlotEvaluation(
                    slot=slot,
                    state=SlotState.SATISFIED,
                    is_applicable=True,
                    satisfied_by_doc_id=satisfied_doc.get("doc_id"),
                    satisfied_by_doctype_id=satisfied_dt,
                    explanation_key="ladder.received",
                )
            )
        elif needs_fixing_doc:
            evaluations.append(
                SlotEvaluation(
                    slot=slot,
                    state=SlotState.NEEDS_FIXING,
                    is_applicable=True,
                    pending_doc_id=needs_fixing_doc.get("doc_id"),
                    explanation_key="slot.needs_fixing",
                )
            )
        elif unsure_doc:
            evaluations.append(
                SlotEvaluation(
                    slot=slot,
                    state=SlotState.UNSURE,
                    is_applicable=True,
                    pending_doc_id=unsure_doc.get("doc_id"),
                    explanation_key="slot.unsure_document",
                )
            )
        else:
            evaluations.append(
                SlotEvaluation(
                    slot=slot,
                    state=SlotState.NOT_STARTED,
                    is_applicable=True,
                    explanation_key="slot.not_started",
                )
            )

    pending_count = applicable_count - satisfied_count
    return NeedsSummary(
        total_applicable_needs_m=applicable_count,
        satisfied_needs_n=satisfied_count,
        pending_needs_count=pending_count,
        unknown_conditional_count=unknown_conditional_count,
        unconfirmed_requirements_count=unconfirmed_count,
        evaluations=evaluations,
    )
