"""Step 5 Regression Suite: Legal Notice Publication Gate, Privacy/BOLA Isolation, and Citizen Browser Journeys."""

from __future__ import annotations

import json
import re
import socket
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

import pytest
import uvicorn
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

from scheme_navigator.api.main import app
from scheme_navigator.governance.legal_notices import (
    UNRESOLVED_PLACEHOLDER_PATTERNS,
    LegalNoticeNotInForceError,
    check_owner_legal_readiness,
    load_privacy_notice,
    validate_published_notice_payload,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_legal_privacy_notice_fails_closed_with_null_owner_inputs():
    """§8.6: When OWNER_INPUTS.yaml has null operator/counsel fields, privacy notice stays Draft — not in force."""
    ready, missing, _ = check_owner_legal_readiness()
    assert ready is False
    assert len(missing) >= 4

    for lang in ("en", "mr", "hi"):
        notice = load_privacy_notice(language=lang, require_in_force=False)
        assert notice["status"] == "DRAFT_NOT_IN_FORCE"
        assert notice["in_force"] is False
        assert notice["effective_date"] is None
        assert notice["counsel_reviewed"] is False
        assert notice["data_fiduciary"]["contact_email"] is None
        assert notice["data_fiduciary"]["entity_name"] is None

    with pytest.raises(LegalNoticeNotInForceError):
        load_privacy_notice(language="en", require_in_force=True)

    client = TestClient(app)
    res_draft = client.get("/legal/privacy-notice?lang=mr")
    assert res_draft.status_code == 200
    assert res_draft.json()["status"] == "DRAFT_NOT_IN_FORCE"
    assert res_draft.json()["in_force"] is False

    res_pub = client.get("/legal/privacy-notice?lang=en&published_only=true")
    assert res_pub.status_code == 503


def test_legal_privacy_notices_on_disk_have_no_placeholders_or_fake_gov_contacts():
    """Fail build if committed privacy notice files contain <...>, TBD, TODO, or fictitious @maharashtra.gov.in contacts."""
    gov_email_re = re.compile(r"[A-Za-z0-9._%+-]+@maharashtra\.gov\.in", re.IGNORECASE)
    for lang in ("en", "mr", "hi"):
        p = REPO_ROOT / "data" / "legal" / f"privacy_notice_{lang}.json"
        txt = p.read_text(encoding="utf-8")
        for pat in UNRESOLVED_PLACEHOLDER_PATTERNS:
            assert not pat.search(txt), f"{p.name} matched unresolved placeholder {pat.pattern}"
        assert not gov_email_re.search(txt), f"{p.name} contains unverified @maharashtra.gov.in contact"
        payload = json.loads(txt)
        assert payload["status"] == "DRAFT_NOT_IN_FORCE"
        assert payload["in_force"] is False


def test_legal_notice_in_force_gate_validates_payload_when_owner_inputs_supplied(tmp_path: Path):
    """When OWNER_INPUTS.yaml is complete, validator blocks unbacked .gov.in contacts or <TBD> tokens and allows clean payload."""
    owner_yaml = tmp_path / "OWNER_INPUTS.yaml"
    owner_yaml.write_text(
        """operator:
  legal_name: {value: "Test Operator Org", provided_by: "test", provided_at: "2026-12-07", evidence_ref: "DOC-1"}
  registered_address: {value: "Mantralaya Annex, Mumbai 400032", provided_by: "test", provided_at: "2026-12-07", evidence_ref: "DOC-1"}
  authorization: {value: "AUTH-1", provided_by: "test", provided_at: "2026-12-07", evidence_ref: "DOC-1"}
  counsel_reviewed: {value: true, provided_by: "counsel", provided_at: "2026-12-07", evidence_ref: "LEGAL-OK"}
contacts:
  privacy: {value: "privacy@example.invalid", provided_by: "test", provided_at: "2026-12-07", evidence_ref: "DOC-1"}
  grievance: {value: "grievance@example.invalid", provided_by: "test", provided_at: "2026-12-07", evidence_ref: "DOC-1"}
staging:
  url: {value: "https://staging.example.invalid", provided_by: "test", provided_at: "2026-12-07", evidence_ref: "DOC-1"}
""",
        encoding="utf-8",
    )

    notice = load_privacy_notice("en", require_in_force=True, owner_inputs_path=owner_yaml)
    assert notice["status"] == "IN_FORCE"
    assert notice["in_force"] is True
    assert notice["data_fiduciary"]["entity_name"] == "Test Operator Org"
    assert notice["data_fiduciary"]["contact_email"] == "privacy@example.invalid"

    bad_issues = validate_published_notice_payload(
        {"title": "TBD Notice", "contact": "fake.officer@" + "maharashtra.gov.in"},
        {"contacts": {"privacy": {"value": "privacy@example.invalid"}}},
    )
    assert len(bad_issues) == 2


def test_cross_session_bola_idor_isolation():
    """CITIZEN session B cannot read or mutate CITIZEN session A's interview or application tracking records."""
    c_a = TestClient(app)
    c_b = TestClient(app)

    s_a = c_a.post("/auth/session")
    s_b = c_b.post("/auth/session")
    assert s_a.status_code == 200
    assert s_b.status_code == 200

    # Session A starts a fresh interview
    thread_id = "thread_bola_test_a"
    start_res = c_a.post(
        "/interview/start",
        json={"thread_id": thread_id, "profile": {}, "language": "en", "fresh_start": True},
    )
    assert start_res.status_code == 200
    thread_id = start_res.json().get("thread_id", thread_id)

    # Session A can track its own thread
    track_ok = c_a.post(
        "/application/track",
        json={
            "thread_id": thread_id,
            "scheme_id": "candidate-majhi-ladki-bahin",
            "status": "preparation_in_progress",
        },
    )
    assert track_ok.status_code == 200

    # Session B is blocked (403 Forbidden) from Session A's interview state, results, and tracking
    assert c_b.get(f"/interview/{thread_id}").status_code == 403
    assert c_b.get(f"/interview/{thread_id}/results").status_code == 403
    assert c_b.get(f"/application/track/{thread_id}").status_code == 403
    assert (
        c_b.post(
            "/application/track",
            json={
                "thread_id": thread_id,
                "scheme_id": "candidate-majhi-ladki-bahin",
                "status": "ready_to_apply",
            },
        ).status_code
        == 403
    )


@pytest.fixture(scope="module")
def live_server():
    port = 0
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    base_url = f"http://127.0.0.1:{port}"
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 15.0
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url}/healthz", timeout=1.0) as resp:
                if resp.status == 200:
                    break
        except Exception:
            time.sleep(0.1)
    else:
        raise RuntimeError(f"Live server failed to become ready at {base_url}")
    yield base_url
    server.should_exit = True
    thread.join(timeout=2.0)


def test_browser_privacy_zero_third_party_requests_and_honest_notices(live_server):
    """Browser loads cleanly with zero 3rd-party requests, visible translation notice in MR/HI, and honest leaving/doc notices."""
    parsed_base = urlparse(live_server)
    external_urls: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 800})

        def _inspect_request(req) -> None:
            parsed = urlparse(req.url)
            if parsed.scheme in {"http", "https"} and parsed.hostname not in {
                parsed_base.hostname,
                "127.0.0.1",
                "localhost",
            }:
                external_urls.append(req.url)

        page.on("request", _inspect_request)

        page.goto(f"{live_server}/")
        page.wait_for_selector("#view-home.active", timeout=10000)

        # Marathi (default) shows unreviewed translation + English authoritative advisory
        banner = page.locator("#translation-advisory-banner")
        assert banner.is_visible()
        assert "English authoritative" in banner.inner_text()

        # English hides the non-English translation advisory
        page.locator("#lang-btn-en").click()
        page.wait_for_function(
            "() => document.getElementById('translation-advisory-banner')?.style.display === 'none'",
            timeout=5000,
        )

        # Hindi shows it again
        page.locator("#lang-btn-hi").click()
        page.wait_for_function(
            "() => document.getElementById('translation-advisory-banner')?.style.display !== 'none'",
            timeout=5000,
        )
        assert "English authoritative" in banner.inner_text()

        # Back to English, navigate Explore -> open scheme modal & verify leaving-MSN + unreviewed notices
        page.locator("#lang-btn-en").click()
        page.locator("#hero-cta-explore").click()
        page.wait_for_selector(".scheme-card", timeout=10000)

        # Open scheme modal & check honest status (never Decision Ready under fail-closed DB)
        page.locator(".scheme-card .btn-scheme-details").first.click()
        page.wait_for_selector("#modal-scheme-detail.active", timeout=10000)
        modal_html = page.locator("#modal-content").inner_text()
        assert "leaving Maharashtra Scheme Navigator" in modal_html or "Official sources not available" in modal_html
        assert "Decision Ready" not in modal_html

        # Close modal cleanly and navigate back to Home via back nav
        page.evaluate("() => closeModal()")
        page.locator("#view-explore .back-nav-btn").click()
        page.wait_for_selector("#view-home.active", timeout=5000)

        # Verify zero third-party browser requests
        assert external_urls == [], f"Unexpected third-party browser network calls: {external_urls}"

        # Verify document [] vs not_verified distinction when scheme has required_documents=[] & not_verified
        page.evaluate(
            """() => {
                state.schemes.push({
                    scheme_id: 'test-unverified-docs',
                    name: 'Unverified Docs Test',
                    department: 'Test Dept',
                    summary: 'Testing null/unverified doc list distinction',
                    benefits: [],
                    required_documents: [],
                    document_requirements_state: 'not_verified',
                    sources: [{ source_name: 'Official Portal', source_url: 'https://sjsa.maharashtra.gov.in' }],
                    application_portal_url: 'https://sjsa.maharashtra.gov.in',
                    isLimitedInfo: true,
                    isDecisionReady: false,
                    isDemo: false
                });
                openSchemeDetail('test-unverified-docs');
            }"""
        )
        page.wait_for_selector("#modal-scheme-detail.active", timeout=5000)
        unver_text = page.locator("#modal-content").inner_text()
        assert "Document requirements not yet verified" in unver_text
        assert "No specific documents specified" not in unver_text
        assert "You are leaving Maharashtra Scheme Navigator" in unver_text

        browser.close()
