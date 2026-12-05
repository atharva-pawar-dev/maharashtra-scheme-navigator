"""Phases 7 & 8: Accessibility, keyboard navigation, <html lang>, and responsive viewport Playwright tests."""

from __future__ import annotations

import socket
import threading
import time

import pytest
import uvicorn
from playwright.sync_api import sync_playwright

from scheme_navigator.api.main import app


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def live_server_url():
    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 15.0
    while not server.started and time.time() < deadline:
        time.sleep(0.1)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5.0)


@pytest.mark.parametrize(
    "viewport",
    [
        {"width": 360, "height": 780},   # Mobile
        {"width": 768, "height": 1024},  # Tablet
        {"width": 1280, "height": 800},  # Desktop
    ],
)
def test_responsive_layout_no_overflow_and_nav_visible(live_server_url, viewport):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport=viewport)
            page.goto(live_server_url, wait_until="networkidle")

            # Verify primary nav remains reachable even on 360px mobile
            assert page.locator("#nav-btn-explore").is_visible()
            assert page.locator("#hero-cta-find").is_visible()

            metrics = page.evaluate(
                "() => ({ scrollW: document.documentElement.scrollWidth, innerW: window.innerWidth })"
            )
            assert metrics["scrollW"] <= metrics["innerW"] + 4, f"Horizontal overflow at {viewport}: {metrics}"

            # Check /static/dv_papers.html at same viewport
            page.goto(
                f"{live_server_url}/static/dv_papers.html?scheme_id=scheme-ladki-bahin",
                wait_until="networkidle",
            )
            dv_metrics = page.evaluate(
                "() => ({ scrollW: document.documentElement.scrollWidth, innerW: window.innerWidth })"
            )
            assert dv_metrics["scrollW"] <= dv_metrics["innerW"] + 4, (
                f"DV Papers horizontal overflow at {viewport}: {dv_metrics}"
            )
        finally:
            browser.close()


def test_accessibility_lang_sync_aria_and_keyboard_navigation(live_server_url):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto(live_server_url, wait_until="networkidle")

            # Default Marathi <html lang="mr"> and aria-pressed
            assert page.get_attribute("html", "lang") == "mr"
            assert page.get_attribute("#lang-btn-mr", "aria-pressed") == "true"

            # Switch to English -> Hindi -> verify live <html lang> update
            page.click("#lang-btn-en")
            assert page.get_attribute("html", "lang") == "en"
            assert page.get_attribute("#lang-btn-en", "aria-pressed") == "true"
            assert page.get_attribute("#lang-btn-mr", "aria-pressed") == "false"

            page.click("#lang-btn-hi")
            assert page.get_attribute("html", "lang") == "hi"
            assert page.get_attribute("#lang-btn-hi", "aria-pressed") == "true"

            # Verify skip-link target exists and modal close buttons have aria-label
            assert page.locator("#skip-link-text").get_attribute("href") == "#main-content"
            close_buttons = page.locator("button.modal-close")
            for idx in range(close_buttons.count()):
                assert close_buttons.nth(idx).get_attribute("aria-label")

            # Keyboard activation of [role="button"] card triggers Explore view
            explore_card = page.locator("article.journey-card", has=page.locator("#entry2-title"))
            explore_card.focus()
            explore_card.press("Enter")
            page.wait_for_selector("#view-explore.active", timeout=5000)
        finally:
            browser.close()
