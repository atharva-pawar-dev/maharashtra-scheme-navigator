"""Real-Browser Chromium Playwright End-to-End Tests for MSN-DV-IDENTITY-001.

Verifies against the running FastAPI + Uvicorn + SQLite app:
1. Caste Validity Certificate (Person A) + Aadhaar Card (Person B):
   - Shows 'Document type matched' alongside 'Identity mismatch — replace the document'
   - NEVER displays 'Matched for Application' or 100% readiness
   - Renders #doc-identity-conflicts-box identifying conflicted docs & fields without full Aadhaar numbers
   - Never mutates citizen profile automatically
   - Preserves Marathi, English, and Hindi localization cleanly
2. Replacing Person B's Aadhaar with Person A's Aadhaar recomputes UI to identity-consistent
3. Restarting backend Uvicorn process preserves identity conflict / resolution state from SQLite
4. Upload-order invariance & DELETE conflicting document recomputation in live browser
"""

from __future__ import annotations

import os
import re
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import pymupdf as fitz
import pytest
from playwright.sync_api import sync_playwright

REPO_ROOT = Path(__file__).resolve().parents[1]
FULL_AADHAAR_RE = re.compile(r"(?<!\d)\d{4}[- ]?\d{4}[- ]?\d{4}(?!\d)")


def _get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _make_pdf(path: Path, lines: list[str]) -> Path:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    y = 90
    for line in lines:
        page.insert_text(fitz.Point(50, y), line, fontsize=11, fontname="helv")
        y += 22
    doc.save(str(path))
    doc.close()
    return path


class ManagedServer:
    def __init__(self, port: int):
        self.port = port
        self.base_url = f"http://127.0.0.1:{port}"
        self.proc: subprocess.Popen[str] | None = None

    def start(self) -> None:
        env = os.environ.copy()
        env["ENABLE_LOCAL_FALLBACK_OCR"] = "true"
        env["PYTHONUTF8"] = "1"
        env["PYTHONPATH"] = str(REPO_ROOT / "src")
        env["SCHEME_NAVIGATOR_AUTH_SECRET"] = "fixed_identity_gate_restart_secret_32bytes_min!"
        self.proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "scheme_navigator.api.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(self.port),
                "--log-level",
                "error",
            ],
            cwd=str(REPO_ROOT),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        import urllib.request

        deadline = time.time() + 20.0
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"{self.base_url}/healthz", timeout=1.0) as resp:
                    if resp.status == 200:
                        return
            except Exception:
                time.sleep(0.15)
        raise RuntimeError(f"Server failed to bind on {self.base_url}")

    def stop(self) -> None:
        if self.proc:
            try:
                if os.name == "nt":
                    self.proc.terminate()
                else:
                    self.proc.send_signal(signal.SIGTERM)
                self.proc.wait(timeout=10)
            except Exception:
                self.proc.kill()
            self.proc = None


@pytest.mark.parametrize("reverse_upload", [False, True])
def test_browser_identity_mismatch_replace_restart_and_order_invariance(tmp_path: Path, reverse_upload: bool):
    caste_a = _make_pdf(
        tmp_path / "caste_validity_person_a.pdf",
        [
            "SYNTHETIC TEST SPECIMEN - NOT A REAL GOVERNMENT DOCUMENT",
            "Caste Validity Certificate - Caste Scrutiny Committee",
            "Certificate No: MH/CV/2026/771122",
            "Name: Priya Anand Shinde",
            "DOB: 10/04/1998",
            "Caste Category: SC",
        ],
    )
    aadhaar_b = _make_pdf(
        tmp_path / "aadhaar_person_b.pdf",
        [
            "SYNTHETIC TEST SPECIMEN - NOT A REAL GOVERNMENT DOCUMENT",
            "Unique Identification Authority of India",
            "Aadhaar Card",
            "Name: Rajesh Mohan Kulkarni",
            "DOB: 15/08/1992",
            "Aadhaar Number: 9876 5432 4321",
        ],
    )
    aadhaar_a = _make_pdf(
        tmp_path / "aadhaar_person_a.pdf",
        [
            "SYNTHETIC TEST SPECIMEN - NOT A REAL GOVERNMENT DOCUMENT",
            "Unique Identification Authority of India",
            "Aadhaar Card",
            "Name: Priya Anand Shinde",
            "DOB: 10/04/1998",
            "Aadhaar Number: 1234 5678 9012",
        ],
    )

    port = _get_free_port()
    srv = ManagedServer(port)
    srv.start()

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1280, "height": 900})
            page = context.new_page()

            page.goto(f"{srv.base_url}/workspace/candidate-post-matric-sc/documents")
            page.wait_for_selector("#doc-file-input", timeout=15000)
            page.wait_for_selector(".req-item-card", timeout=15000)

            # Save citizen profile (Person A) cleanly via browser flow
            page.evaluate(
                """async () => {
                    state.profile = {
                        name: 'Priya Anand Shinde',
                        date_of_birth: '1998-04-10',
                        age_years: 28,
                        caste_category: 'SC',
                        resident_state: 'maharashtra'
                    };
                    await fetch('/profile', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ profile: state.profile })
                    });
                }"""
            )

            first_file, second_file = (aadhaar_b, caste_a) if reverse_upload else (caste_a, aadhaar_b)
            page.set_input_files("#doc-file-input", str(first_file))
            page.locator("#btn-do-upload").click()
            page.wait_for_selector(".uploaded-doc-card", timeout=20000)

            page.set_input_files("#doc-file-input", str(second_file))
            page.locator("#btn-do-upload").click()
            page.wait_for_function("() => document.querySelectorAll('.uploaded-doc-card').length === 2", timeout=20000)

            # Switch to English & wait until async re-render completes
            page.click("#lang-btn-en")
            page.wait_for_selector(".state-identity-mismatch:has-text('Identity mismatch')", timeout=15000)
            page.wait_for_selector("#doc-identity-conflicts-box", timeout=15000)

            checklist_text = page.locator("#doc-requirements-list").inner_text()
            assert "Matched for Application" not in checklist_text
            assert page.locator(".req-state-badge.state-matched").count() == 0
            assert page.locator(".req-state-badge.state-identity-mismatch").count() >= 2
            assert page.locator(".req-state-badge.state-type-matched").count() >= 2
            assert "Identity mismatch — replace the document" in checklist_text
            assert (
                "The uploaded document appears to belong to a different person. "
                "This document cannot satisfy this applicant's requirement. "
                "Please upload the correct document."
            ) in page.locator("#doc-identity-conflicts-box").inner_text()

            # Completion card hidden, 0% readiness, profile intact, zero full Aadhaar in DOM
            assert page.locator("#doc-readiness-badge").inner_text().strip() == "0%"
            assert not page.locator("#preparation-completion-card").is_visible()
            assert page.evaluate("() => state.profile.name") == "Priya Anand Shinde"
            assert not FULL_AADHAAR_RE.search(page.locator("#view-documents").inner_text())

            # Check Marathi & Hindi conflict badges
            page.click("#lang-btn-mr")
            page.wait_for_selector(".state-identity-mismatch:has-text('ओळख तफावत')", timeout=15000)
            page.click("#lang-btn-hi")
            page.wait_for_selector(".state-identity-mismatch:has-text('पहचान बेमेल')", timeout=15000)
            page.click("#lang-btn-mr")
            page.wait_for_selector(".state-identity-mismatch:has-text('ओळख तफावत')", timeout=15000)

            # Restart backend while conflicted & verify SQLite preserves identity conflict after reload
            srv.stop()
            page.evaluate("() => { sessionStorage.clear(); localStorage.clear(); }")
            srv2 = ManagedServer(port)
            srv2.start()
            try:
                page.reload()
                page.wait_for_selector(".state-identity-mismatch", timeout=15000)
                page.wait_for_selector("#doc-identity-conflicts-box", timeout=15000)
                assert page.locator(".req-state-badge.state-identity-mismatch").count() >= 2
                assert page.locator(".req-state-badge.state-matched").count() == 0

                if not reverse_upload:
                    # Replace Person B's Aadhaar with Person A's Aadhaar (clean resolution + lineage)
                    aadhaar_card_idx = 1
                    page.locator(".uploaded-doc-card").nth(aadhaar_card_idx).locator(".btn-replace-doc").click()
                    page.set_input_files("#doc-file-input", str(aadhaar_a))
                    page.locator("#btn-do-upload").click()
                    page.wait_for_selector(".badge:has-text('v2 (सक्रिय)')", timeout=20000)

                    page.click("#lang-btn-en")
                    page.wait_for_selector(".req-state-badge.state-matched", timeout=10000)
                    assert page.locator(".req-state-badge.state-identity-mismatch").count() == 0
                    assert page.locator(".req-state-badge.state-matched").count() >= 2
                    assert not FULL_AADHAAR_RE.search(page.locator("#view-documents").inner_text())
                else:
                    # Delete Person B's Aadhaar via Remove button -> Person A Caste Validity recomputes cleanly
                    aadhaar_card_idx = 0
                    page.locator(".uploaded-doc-card").nth(aadhaar_card_idx).locator(".btn-remove-doc").click()
                    page.wait_for_function("() => document.querySelectorAll('.uploaded-doc-card').length === 1", timeout=15000)
                    page.click("#lang-btn-en")
                    page.wait_for_selector("#doc-requirements-list .req-state-badge.state-matched", timeout=10000)
                    assert page.locator(".req-state-badge.state-identity-mismatch").count() == 0
                    assert page.locator("#doc-uploaded-list .req-state-badge.state-matched").count() == 1
                    assert page.locator("#doc-requirements-list .req-state-badge.state-matched").count() >= 1
            finally:
                srv2.stop()
            browser.close()
    finally:
        srv.stop()
