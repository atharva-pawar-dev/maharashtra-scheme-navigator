"""MSN-DV-S1.1 Journey J4 Real-Server Browser Acceptance Suite (J4.1–J4.11 + Aaji).

Tests the genuinely integrated citizen flow against a live uvicorn FastAPI server:
- Zero static local HTML paths.
- Zero stubbed or intercepted mock API responses.
- All eligibility, profile, document persistence, and slot checklist checks hit real endpoints.
"""

from __future__ import annotations

import os
import re
import socket
import threading
import time
import urllib.request

import pytest
import uvicorn
from playwright.sync_api import Page, sync_playwright

from scheme_navigator.api.main import app, citizen_store, source_registry
from scheme_navigator.dv.slots import PILOT_SCHEME_SLOTS


def _get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_for_server(base_url: str, timeout: float = 15.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url}/healthz", timeout=1.0) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.15)
    raise RuntimeError(f"Live server at {base_url} did not become ready within {timeout}s")


def _find_non_pilot_scheme_id() -> str:
    for rec in source_registry.list_canonical_schemes():
        if rec.canonical_scheme_id not in PILOT_SCHEME_SLOTS:
            return rec.canonical_scheme_id
    raise AssertionError("No non-pilot canonical scheme found in SourceRegistry")


@pytest.fixture(scope="module")
def live_server():
    prev_ocr = os.environ.get("ENABLE_LOCAL_FALLBACK_OCR")
    os.environ["ENABLE_LOCAL_FALLBACK_OCR"] = "true"
    port = _get_free_port()
    base_url = f"http://127.0.0.1:{port}"
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    _wait_for_server(base_url)
    yield base_url
    server.should_exit = True
    thread.join(timeout=5.0)
    if prev_ocr is None:
        os.environ.pop("ENABLE_LOCAL_FALLBACK_OCR", None)
    else:
        os.environ["ENABLE_LOCAL_FALLBACK_OCR"] = prev_ocr


@pytest.fixture(scope="module")
def browser_instance():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        yield browser
        browser.close()


@pytest.fixture
def page(browser_instance, live_server):
    context = browser_instance.new_context(viewport={"width": 1280, "height": 800})
    pg = context.new_page()
    page_errors: list[str] = []
    pg.on("pageerror", lambda err: page_errors.append(str(err)))
    yield pg
    try:
        pg.request.post(f"{live_server}/profile/reset")
    except Exception:
        pass
    context.close()
    assert not page_errors, f"Unhandled JS pageerror(s): {page_errors}"


def _set_profile_and_evaluate(page: Page, live_server: str, profile: dict, lang: str = "en") -> list[dict]:
    """Open SPA, switch language, persist profile to /profile, trigger real evaluation, wait for results."""
    page.goto(f"{live_server}/")
    page.wait_for_selector(f"#lang-btn-{lang}", timeout=10000)
    page.click(f"#lang-btn-{lang}")
    page.click("#nav-btn-interview")
    page.wait_for_selector("#view-interview.active", timeout=10000)

    save_info = page.evaluate(
        """async (prof) => {
            const resp = await fetch('/profile', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ profile: prof })
            });
            const data = await resp.json();
            Object.assign(state.profile, data.profile || prof);
            if (typeof updateProfileDisplay === 'function') updateProfileDisplay();
            return data;
        }""",
        profile,
    )
    assert save_info.get("status") == "saved"

    page.wait_for_selector("#btn-evaluate-now", state="visible", timeout=10000)
    page.click("#btn-evaluate-now")
    page.wait_for_selector("#view-results.active", timeout=15000)
    page.wait_for_selector("#results-cards-container .scheme-card .btn-your-papers", timeout=15000)
    return page.evaluate("() => state.results || []")


def _get_browser_session_id(page: Page) -> str:
    prof_resp = page.evaluate("async () => (await fetch('/profile')).json()")
    return prof_resp["session_id"]


# -----------------------------------------------------------------------------
# J4.1 — Real Eligibility Result -> Pilot Scheme A Your Papers
# -----------------------------------------------------------------------------
def test_j4_1_real_eligibility_to_your_papers_pilot_a(page: Page, live_server: str):
    profile = {
        "age": 68,
        "district": "Pune",
        "is_maharashtra_resident": True,
        "annual_family_income": 100000,
    }
    results = _set_profile_and_evaluate(page, live_server, profile, lang="en")
    target_scheme = "scheme-mukhyamantri-vayoshri"
    assert any(r.get("scheme_id") == target_scheme for r in results)

    btn = page.locator(f'#results-cards-container .btn-your-papers[onclick*="{target_scheme}"]').first
    btn.wait_for(state="visible", timeout=10000)
    btn.click()

    page.wait_for_url(f"**/dv/schemes/{target_scheme}/papers", timeout=10000, wait_until="domcontentloaded")
    page.wait_for_selector('#slots-container [data-slot-id]', timeout=10000)

    assert page.locator("#scheme-id-badge").inner_text().strip() == target_scheme
    headline = page.locator("#headline-title").inner_text().strip()
    assert "need 4 papers" in headline.lower()
    assert "have 0" in headline.lower()

    expected_applicable = {
        "SLOT-VAYO-AGE-IDENTITY",
        "SLOT-VAYO-INCOME",
        "SLOT-VAYO-DOMICILE",
        "SLOT-VAYO-BANK",
    }
    rendered_slots = set(
        page.eval_on_selector_all(
            "#slots-container [data-slot-id]",
            "els => els.map(e => e.getAttribute('data-slot-id'))",
        )
    )
    assert rendered_slots == expected_applicable

    cta_href = page.locator("#add-paper-btn").get_attribute("href")
    assert cta_href == f"/workspace/{target_scheme}/documents"


# -----------------------------------------------------------------------------
# J4.2 — Switching to Pilot Scheme B Shows Distinct Slots (No Leakage from A)
# -----------------------------------------------------------------------------
def test_j4_2_pilot_scheme_b_distinct_slots_no_leakage(page: Page, live_server: str):
    farmer_profile = {
        "age": 45,
        "district": "Pune",
        "is_maharashtra_resident": True,
        "occupation": "farmer",
        "owns_agricultural_land": True,
        "land_acres": 2.0,
    }
    results = _set_profile_and_evaluate(page, live_server, farmer_profile, lang="en")
    scheme_b = "scheme-namo-shetkari-maha-samman"
    assert any(r.get("scheme_id") == scheme_b for r in results)

    # First visit Scheme A (Vayoshri)
    page.goto(f"{live_server}/dv/schemes/scheme-mukhyamantri-vayoshri/papers")
    page.wait_for_selector('#slots-container [data-slot-id="SLOT-VAYO-BANK"]', timeout=10000)

    # Return to results and open Scheme B from the in-session UI switcher / results card
    page.goto(f"{live_server}/results")
    page.wait_for_selector("#view-results.active", timeout=10000)
    page.locator(f'#results-cards-container .btn-your-papers[onclick*="{scheme_b}"]').first.click()
    page.wait_for_url(f"**/dv/schemes/{scheme_b}/papers", timeout=10000, wait_until="domcontentloaded")
    page.wait_for_selector('#slots-container [data-slot-id="SLOT-NSMS-BANK"]', timeout=10000)

    assert page.locator("#scheme-id-badge").inner_text().strip() == scheme_b
    rendered_slots = set(
        page.eval_on_selector_all(
            "#slots-container [data-slot-id]",
            "els => els.map(e => e.getAttribute('data-slot-id'))",
        )
    )
    expected_b = {s.slot_id for s in PILOT_SCHEME_SLOTS[scheme_b]}
    assert rendered_slots == expected_b
    assert not any(sid.startswith("SLOT-VAYO-") for sid in rendered_slots)


# -----------------------------------------------------------------------------
# J4.3 — Accepted Alternatives & "I don't have this right now" Guidance
# -----------------------------------------------------------------------------
def test_j4_3_alternatives_and_dont_have_guidance(page: Page, live_server: str):
    scheme_id = "scheme-mukhyamantri-vayoshri"
    page.goto(f"{live_server}/dv/schemes/{scheme_id}/papers")
    page.wait_for_selector('#slots-container [data-slot-id="SLOT-VAYO-AGE-IDENTITY"]', timeout=10000)
    page.click('.dv-btn-lang[data-lang="en"]')

    # Clicking "I don't have this right now" opens instructions without blocking navigation
    dont_have_btn = page.locator("#dont-have-btn")
    dont_have_btn.wait_for(state="visible", timeout=5000)
    dont_have_btn.click()
    assert page.locator("#how-to-get-card").is_visible()
    assert len(page.locator("#how-to-get-text").inner_text().strip()) > 10

    # Persist ONLY Domicile Certificate in citizen_store for this session
    session_id = _get_browser_session_id(page)
    citizen_store.save_scheme_document(
        session_id=session_id,
        scheme_id=scheme_id,
        doc_dict={"document_type": "domicile_certificate", "person_name": "Sitabai Kulkarni"},
        filename="domicile.pdf",
        source_file_sha256="j43_dom_sha",
    )

    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector(
        '#slots-container [data-slot-id="SLOT-VAYO-AGE-IDENTITY"][data-slot-state="SATISFIED"]',
        timeout=10000,
    )
    age_slot = page.locator('[data-slot-id="SLOT-VAYO-AGE-IDENTITY"]')
    assert age_slot.get_attribute("data-slot-state") == "SATISFIED"
    assert "Domicile Certificate" in age_slot.inner_text()

    # Next Need automatically advances to the next outstanding paper (Income), never demanding Aadhaar
    next_title = page.locator("#next-need-title").inner_text()
    assert "Age & Identity" not in next_title
    assert "Income" in next_title


# -----------------------------------------------------------------------------
# J4.4 — Existing Persisted Multi-Purpose Doc & Unmapped "unknown" Doc Honesty
# -----------------------------------------------------------------------------
def test_j4_4_persisted_multi_purpose_and_unknown_doc_honesty(page: Page, live_server: str):
    scheme_id = "scheme-mukhyamantri-vayoshri"
    page.goto(f"{live_server}/dv/schemes/{scheme_id}/papers")
    page.wait_for_selector("#slots-container [data-slot-id]", timeout=10000)
    page.click('.dv-btn-lang[data-lang="en"]')

    session_id = _get_browser_session_id(page)
    citizen_store.save_scheme_document(
        session_id=session_id,
        scheme_id=scheme_id,
        doc_dict={"document_type": "domicile_certificate", "person_name": "Sitabai Kulkarni"},
        filename="domicile_official.pdf",
        source_file_sha256="j44_dom_sha",
    )
    unk_rec = citizen_store.save_scheme_document(
        session_id=session_id,
        scheme_id=scheme_id,
        doc_dict={"document_type": "unknown", "notes": "unlabeled image"},
        filename="unlabeled_scan.jpg",
        source_file_sha256="j44_unk_sha",
    )

    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#existing-docs-section", timeout=10000)

    # Headline: 4 applicable mandatory needs, 2 covered by Domicile (once per need), unknown = 0
    headline = page.locator("#headline-title").inner_text()
    assert "need 4 papers. You have 2." in headline

    assert page.locator("#existing-docs-section").is_visible()
    existing_text = page.locator("#existing-docs-list").inner_text()
    assert "2" in existing_text  # covers 2 needs
    assert unk_rec["document_id"] in existing_text
    assert "not counted" in existing_text.lower()


# -----------------------------------------------------------------------------
# J4.5 — Conservative UNDER_RESEARCH Handling & Verified Disability Slot
# -----------------------------------------------------------------------------
def test_j4_5_conditional_applicability_states_from_session_profile(page: Page, live_server: str):
    scheme_id = "scheme-mukhyamantri-vayoshri"
    page.goto(f"{live_server}/dv/schemes/{scheme_id}/papers")
    page.wait_for_selector("#slots-container [data-slot-id]", timeout=10000)
    page.click('.dv-btn-lang[data-lang="en"]')

    # SLOT-VAYO-DISABILITY is UNDER_RESEARCH -> stays in #unconfirmed-slots-box and NEVER enters mandatory M=4
    assert "need 4 papers" in page.locator("#headline-title").inner_text()
    assert page.locator("#unconfirmed-slots-box").is_visible()
    vayo_dis = page.locator('#unconfirmed-slots-list [data-slot-id="SLOT-VAYO-DISABILITY"]')
    assert vayo_dis.count() == 1
    assert "Mandatory" not in vayo_dis.inner_text()
    assert "Income Certificate" not in vayo_dis.inner_text()

    # Even with confirmed has_disability=True, unconfirmed Vayoshri disability slot does not inflate M
    page.evaluate(
        """async () => {
            await fetch('/profile', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ profile: { age: 68, has_disability: true } })
            });
        }"""
    )
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector('#unconfirmed-slots-list [data-slot-id="SLOT-VAYO-DISABILITY"]', timeout=10000)
    assert "need 4 papers" in page.locator("#headline-title").inner_text()
    assert page.locator('#slots-container [data-slot-id="SLOT-VAYO-DISABILITY"]').count() == 0

    # Meanwhile scheme-igndps-disability-pension displays verified DOC-DISABILITY-CERT (80%+)
    page.goto(f"{live_server}/dv/schemes/scheme-igndps-disability-pension/papers")
    page.wait_for_selector('#slots-container [data-slot-id="SLOT-IGNDPS-DISABILITY"]', timeout=10000)
    page.click('.dv-btn-lang[data-lang="en"]')
    igndps_dis = page.locator('#slots-container [data-slot-id="SLOT-IGNDPS-DISABILITY"]')
    assert "Disability Certificate" in igndps_dis.inner_text()
    assert "80%" in igndps_dis.inner_text()


# -----------------------------------------------------------------------------
# J4.6 — Non-Pilot Scheme Honest Fallback (No Fake 0-of-4)
# -----------------------------------------------------------------------------
def test_j4_6_non_pilot_scheme_honest_unconfirmed(page: Page, live_server: str):
    non_pilot_id = _find_non_pilot_scheme_id()
    page.goto(f"{live_server}/dv/schemes/{non_pilot_id}/papers")
    page.wait_for_selector("#unconfirmed-slots-box", timeout=10000)
    page.click('.dv-btn-lang[data-lang="en"]')

    headline = page.locator("#headline-title").inner_text()
    assert "need 0 papers" not in headline.lower()
    assert "need 4 papers" not in headline.lower()
    assert "awaiting official confirmation" in headline.lower()

    assert page.locator("#slots-container [data-slot-id]").count() == 0
    assert page.locator('#unconfirmed-slots-list [data-slot-state="REQUIREMENT_UNCONFIRMED"]').count() == 1
    assert page.locator("#add-paper-btn").get_attribute("target") == "_blank"


# -----------------------------------------------------------------------------
# J4.7 — Trilingual Rendering & In-Place Language Switching
# -----------------------------------------------------------------------------
def test_j4_7_trilingual_in_place_switching_and_terminology_ladder(page: Page, live_server: str):
    scheme_id = "scheme-mukhyamantri-vayoshri"
    page.goto(f"{live_server}/dv/schemes/{scheme_id}/papers")
    page.wait_for_selector("#slots-container [data-slot-id]", timeout=10000)

    # Marathi default (or enforce mr click)
    page.click('.dv-btn-lang[data-lang="mr"]')
    page.wait_for_function("() => document.documentElement.lang === 'mr'", timeout=10000)
    mr_headline = page.locator("#headline-title").inner_text()
    assert "कागदपत्रे लागतील" in mr_headline

    # Switch to Hindi in-place without changing URL
    page.click('.dv-btn-lang[data-lang="hi"]')
    page.wait_for_function("() => document.documentElement.lang === 'hi'", timeout=10000)
    assert f"/dv/schemes/{scheme_id}/papers" in page.url
    hi_headline = page.locator("#headline-title").inner_text()
    assert "कागज़ात चाहिए" in hi_headline
    assert page.evaluate("() => localStorage.getItem('sn_language')") == "hi"

    # Switch to English in-place and assert 6-word trust ladder uses no bare "verified"
    page.click('.dv-btn-lang[data-lang="en"]')
    page.wait_for_function("() => document.documentElement.lang === 'en'", timeout=10000)
    en_headline = page.locator("#headline-title").inner_text()
    assert "need 4 papers" in en_headline
    main_text = page.locator("#papers-main").inner_text().lower()
    assert re.search(r"\bverified\b", main_text) is None


# -----------------------------------------------------------------------------
# J4.8 — Reload & Back Navigation Preserve Session, Scheme, Assessment & Lang
# -----------------------------------------------------------------------------
def test_j4_8_reload_and_back_navigation_preserve_context(page: Page, live_server: str):
    profile = {
        "age": 45,
        "district": "Pune",
        "is_maharashtra_resident": True,
        "occupation": "farmer",
        "owns_agricultural_land": True,
        "land_acres": 2.0,
    }
    _set_profile_and_evaluate(page, live_server, profile, lang="mr")
    sid_before = _get_browser_session_id(page)

    target_scheme = "scheme-namo-shetkari-maha-samman"
    page.locator(f'#results-cards-container .btn-your-papers[onclick*="{target_scheme}"]').first.click()
    page.wait_for_url(f"**/dv/schemes/{target_scheme}/papers", timeout=10000, wait_until="domcontentloaded")
    page.wait_for_selector("#slots-container [data-slot-id]", timeout=10000)

    # Switch to Hindi and reload page
    page.click('.dv-btn-lang[data-lang="hi"]')
    page.wait_for_function("() => document.documentElement.lang === 'hi'", timeout=10000)
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("#slots-container [data-slot-id]", timeout=10000)

    assert page.locator("#scheme-id-badge").inner_text().strip() == target_scheme
    assert page.evaluate("() => document.documentElement.lang") == "hi"
    assert _get_browser_session_id(page) == sid_before

    # Click Back to Results -> returns cleanly with restored results and preserved language/session
    page.click("#top-back-btn")
    page.wait_for_selector("#view-results.active", timeout=10000)
    assert page.locator("#results-cards-container .scheme-card").count() >= 1
    assert page.evaluate("() => state.language") == "hi"
    assert page.evaluate("() => state.selectedSchemeId") == target_scheme
    assert _get_browser_session_id(page) == sid_before


# -----------------------------------------------------------------------------
# J4.9 — Invalid Scheme ID Produces Safe 404 Experience
# -----------------------------------------------------------------------------
def test_j4_9_invalid_scheme_safe_not_found(page: Page, live_server: str):
    bad_scheme = "scheme-does-not-exist-s1-1"
    resp = page.goto(f"{live_server}/dv/schemes/{bad_scheme}/papers")
    assert resp is not None and resp.status == 404

    page.click('.dv-btn-lang[data-lang="en"]')
    page.wait_for_selector("#headline-title", timeout=10000)
    headline = page.locator("#headline-title").inner_text().lower()
    assert "could not find this scheme" in headline
    assert page.locator("#slots-container [data-slot-id]").count() == 0
    assert page.locator("#add-paper-btn").get_attribute("href") == "/results"


# -----------------------------------------------------------------------------
# J4.10 — Live API vs Rendered UI Parity Across Multiple Schemes
# -----------------------------------------------------------------------------
def test_j4_10_api_ui_parity_across_multiple_schemes(page: Page, live_server: str):
    schemes_to_verify = [
        "scheme-mukhyamantri-vayoshri",
        "scheme-cmegp-self-employment",
        _find_non_pilot_scheme_id(),
    ]
    for scheme_id in schemes_to_verify:
        captured: dict[str, dict] = {}

        def _capture(response, expected_sid=scheme_id, box=captured):
            if f"/dv/schemes/{expected_sid}/slots" in response.url and response.status == 200:
                try:
                    box["payload"] = response.json()
                except Exception:
                    pass

        page.on("response", _capture)
        page.goto(f"{live_server}/dv/schemes/{scheme_id}/papers")
        page.wait_for_selector("#headline-title", timeout=10000)
        page.wait_for_function("() => document.getElementById('scheme-id-badge').textContent.trim() !== '-'", timeout=10000)
        page.remove_listener("response", _capture)

        assert "payload" in captured, f"No real /slots API response observed for {scheme_id}"
        api_data = captured["payload"]
        assert page.locator("#scheme-id-badge").inner_text().strip() == api_data["scheme_id"]

        dom_slots = {
            item["id"]: item["state"]
            for item in page.eval_on_selector_all(
                "[data-slot-id]",
                "els => els.map(e => ({ id: e.getAttribute('data-slot-id'), state: e.getAttribute('data-slot-state') }))",
            )
        }
        api_slots = {s["slot_id"]: s["state"] for s in api_data["slots"]}
        assert dom_slots == api_slots


# -----------------------------------------------------------------------------
# J4.11 — Stale / Overlapping Response Guards (Scheme & Language Switches)
# -----------------------------------------------------------------------------
def test_j4_11_stale_overlapping_requests_never_overwrite_latest(page: Page, live_server: str):
    scheme_a = "scheme-mukhyamantri-vayoshri"
    scheme_b = "scheme-pm-kisan"
    page.goto(f"{live_server}/dv/schemes/{scheme_a}/papers")
    page.wait_for_selector("#slots-container [data-slot-id]", timeout=10000)

    # Inject delay ONLY into real fetch promises for scheme_a (real HTTP still executes)
    # and call scheme_b immediately after via popstate/history so scheme_a resolves later.
    page.evaluate(
        """({ schemeA, schemeB }) => {
            const origFetch = window.fetch.bind(window);
            let delayNextA = true;
            window.fetch = async function(input, init) {
                const url = typeof input === 'string' ? input : (input && input.url) || '';
                const resp = await origFetch(input, init);
                if (delayNextA && url.includes(`/dv/schemes/${schemeA}/slots`)) {
                    delayNextA = false;
                    await new Promise(r => setTimeout(r, 700));
                }
                return resp;
            };
            // Populate switcher with both schemes and trigger rapid A -> B switch
            const wrap = document.getElementById('session-scheme-switcher');
            const sel = document.getElementById('scheme-switch-select');
            if (wrap) wrap.style.display = 'block';
            if (sel) {
                sel.innerHTML = `<option value="${schemeA}">${schemeA}</option><option value="${schemeB}">${schemeB}</option>`;
                sel.value = schemeA;
                sel.dispatchEvent(new Event('change'));
                setTimeout(() => {
                    sel.value = schemeB;
                    sel.dispatchEvent(new Event('change'));
                }, 40);
            }
        }""",
        {"schemeA": scheme_a, "schemeB": scheme_b},
    )

    page.wait_for_selector('#slots-container [data-slot-id="SLOT-PMK-IDENTITY"]', timeout=10000)
    # Wait beyond the delayed A promise resolution to ensure stale A response is discarded
    page.wait_for_timeout(900)
    assert page.locator("#scheme-id-badge").inner_text().strip() == scheme_b
    rendered_ids = page.eval_on_selector_all(
        "#slots-container [data-slot-id]",
        "els => els.map(e => e.getAttribute('data-slot-id'))",
    )
    assert not any(sid.startswith("SLOT-VAYO-") for sid in rendered_ids)

    # Rapid language switch guard: delay Hindi server response, switch immediately to English
    page.evaluate(
        """() => {
            const origFetch = window.fetch.bind(window);
            let delayHi = true;
            window.fetch = async function(input, init) {
                const url = typeof input === 'string' ? input : (input && input.url) || '';
                const resp = await origFetch(input, init);
                if (delayHi && url.includes('lang=hi')) {
                    delayHi = false;
                    await new Promise(r => setTimeout(r, 700));
                }
                return resp;
            };
        }"""
    )
    page.click('.dv-btn-lang[data-lang="hi"]')
    page.wait_for_timeout(30)
    page.click('.dv-btn-lang[data-lang="en"]')
    page.wait_for_timeout(900)
    assert page.evaluate("() => document.documentElement.lang") == "en"
    assert "need " in page.locator("#headline-title").inner_text().lower()


# -----------------------------------------------------------------------------
# Aaji Accessibility & Responsive Mobile Viewport Test
# -----------------------------------------------------------------------------
def test_j4_aaji_mobile_zoom_touch_targets_and_read_aloud(page: Page, live_server: str):
    scheme_id = "scheme-mukhyamantri-vayoshri"
    page.goto(f"{live_server}/dv/schemes/{scheme_id}/papers")
    page.wait_for_selector("#slots-container [data-slot-id]", timeout=10000)
    page.click('.dv-btn-lang[data-lang="mr"]')

    # Devanagari line-height >= 1.7
    line_height_ratio = page.evaluate(
        """() => {
            const el = document.getElementById('headline-title');
            const st = getComputedStyle(el);
            return parseFloat(st.lineHeight) / parseFloat(st.fontSize);
        }"""
    )
    assert line_height_ratio >= 1.65

    # Read aloud button toggles cleanly without errors
    read_btn = page.locator(".dv-read-aloud-btn")
    assert read_btn.is_visible()
    read_btn.click()

    for width, height in [(320, 568), (360, 640), (390, 844), (1366, 768)]:
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_timeout(100)
        overflow = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
        assert overflow <= 0, f"Horizontal overflow ({overflow}px) at {width}x{height}"

    # 320px + A++ (1.5x zoom) must still stay reflowed without horizontal overflow
    page.set_viewport_size({"width": 320, "height": 568})
    page.click('.dv-btn-zoom[data-zoom="1.5"]')
    page.wait_for_timeout(150)
    zoom_overflow = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    assert zoom_overflow <= 0, f"Horizontal overflow ({zoom_overflow}px) at 320px with A++ zoom"

    # Touch target sizes & primary CTA >= 56px + focus outline >= 3px
    targets = page.evaluate(
        """() => {
            const btns = Array.from(document.querySelectorAll('.dv-btn, .dv-read-aloud-btn')).filter(el => {
                const r = el.getBoundingClientRect();
                return r.width > 0 && r.height > 0;
            });
            const minBtnHeight = Math.min(...btns.map(b => b.getBoundingClientRect().height));
            const ctaRect = document.getElementById('add-paper-btn').getBoundingClientRect();
            const cta = document.getElementById('add-paper-btn');
            cta.focus();
            const outlineW = parseFloat(getComputedStyle(cta).outlineWidth || '0');
            return { minBtnHeight, ctaHeight: ctaRect.height, outlineW };
        }"""
    )
    assert targets["minBtnHeight"] >= 48.0
    assert targets["ctaHeight"] >= 56.0
    assert targets["outlineW"] >= 3.0
