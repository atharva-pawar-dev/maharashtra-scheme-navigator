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
FULL_AADHAAR_RE = re.compile(r"(?<![0-9a-fA-F])\d{4}[- ]?\d{4}[- ]?\d{4}(?![0-9a-fA-F])")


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

        deadline = time.time() + 45.0
        while time.time() < deadline:
            if self.proc.poll() is not None:
                out, err = self.proc.communicate()
                raise RuntimeError(f"Server exited early ({self.proc.returncode}): {err or out}")
            try:
                with urllib.request.urlopen(f"{self.base_url}/healthz", timeout=1.0) as resp:
                    if resp.status == 200:
                        return
            except Exception:
                time.sleep(0.25)
        out, err = ("", "")
        if self.proc.poll() is not None:
            out, err = self.proc.communicate()
        raise RuntimeError(f"Server failed to bind on {self.base_url}: {err or out}")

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


def test_browser_normal_gemini_extraction_path_and_bank_passbook(tmp_path: Path, monkeypatch):
    """Verify ENABLE_LOCAL_FALLBACK_OCR=false routes real browser PNG uploads through GeminiVisionExtractor,
    handles Bank Passbook without DOB cleanly when corroborated by Aadhaar, and persists results."""
    import hashlib
    import json
    import threading
    from io import BytesIO
    from types import SimpleNamespace

    import uvicorn
    from PIL import Image

    import scheme_navigator.api.main as api_module
    from scheme_navigator.documents.audit import GeminiVisionExtractor

    def _make_png(name: str, color: tuple[int, int, int]) -> tuple[Path, str]:
        p = tmp_path / name
        buf = BytesIO()
        Image.new("RGB", (320, 320), color=color).save(buf, format="PNG")
        raw = buf.getvalue()
        p.write_bytes(raw)
        return p, hashlib.sha256(raw).hexdigest()

    aadhaar_png, aadhaar_sha = _make_png("aadhaar_priya.png", (12, 34, 56))
    bank_ok_png, bank_ok_sha = _make_png("passbook_priya.png", (65, 43, 21))
    bank_bad_png, bank_bad_sha = _make_png("passbook_rajesh.png", (111, 222, 111))

    responses_by_sha = {
        aadhaar_sha: json.dumps(
            {
                "document_type": "aadhaar_card",
                "person_name": "Priya Anand Shinde",
                "date_of_birth": "1998-04-10",
                "certificate_number_masked": "XXXX-XXXX-9012",
                "field_evidence": {"document_title": "Aadhaar Card"},
                "confidence": 0.97,
                "extraction_notes": [],
            }
        ),
        bank_ok_sha: json.dumps(
            {
                "document_type": "bank_passbook",
                "person_name": "Priya Anand Shinde",
                "date_of_birth": None,
                "certificate_number_masked": "XXXX-5501",
                "field_evidence": {"document_title": "Bank Passbook"},
                "confidence": 0.94,
                "extraction_notes": [],
            }
        ),
        bank_bad_sha: json.dumps(
            {
                "document_type": "bank_passbook",
                "person_name": "Rajesh Mohan Kulkarni",
                "date_of_birth": None,
                "certificate_number_masked": "XXXX-7788",
                "field_evidence": {"document_title": "Bank Passbook"},
                "confidence": 0.94,
                "extraction_notes": [],
            }
        ),
    }

    gemini_call_count = {"n": 0}

    class _MockGenAIClient:
        class _Interactions:
            def create(self, **kwargs):
                import base64

                gemini_call_count["n"] += 1
                img_bytes = base64.b64decode(kwargs["input"][1]["data"])
                sha = hashlib.sha256(img_bytes).hexdigest()
                return SimpleNamespace(output_text=responses_by_sha[sha])

        interactions = _Interactions()

    monkeypatch.setenv("ENABLE_LOCAL_FALLBACK_OCR", "false")
    monkeypatch.setattr(
        api_module,
        "GeminiVisionExtractor",
        lambda *args, **kwargs: GeminiVisionExtractor(client=_MockGenAIClient()),
    )

    port = _get_free_port()
    config = uvicorn.Config(api_module.app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    try:
        import urllib.request

        deadline = time.time() + 15
        while time.time() < deadline:
            try:
                if urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=1).status == 200:
                    break
            except Exception:
                time.sleep(0.2)

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1280, "height": 900})
            page = context.new_page()
            page.goto(f"http://127.0.0.1:{port}/workspace/candidate-majhi-ladki-bahin/documents")
            page.wait_for_selector("#doc-file-input", timeout=15000)
            page.wait_for_selector(".req-item-card", timeout=15000)

            page.evaluate(
                """async () => {
                    state.profile = {
                        name: 'Priya Anand Shinde',
                        date_of_birth: '1998-04-10',
                        age_years: 28,
                        resident_state: 'maharashtra'
                    };
                    await fetch('/profile', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ profile: state.profile })
                    });
                }"""
            )

            # 1. Upload Priya's Aadhaar PNG + Priya's Bank Passbook PNG (lacks DOB, corroborated by Aadhaar)
            page.set_input_files("#doc-file-input", str(aadhaar_png))
            page.locator("#btn-do-upload").click()
            page.wait_for_selector(".uploaded-doc-card", timeout=15000)

            page.set_input_files("#doc-file-input", str(bank_ok_png))
            page.locator("#btn-do-upload").click()
            page.wait_for_function("() => document.querySelectorAll('.uploaded-doc-card').length === 2", timeout=15000)

            page.click("#lang-btn-en")
            page.wait_for_selector("#doc-requirements-list .req-state-badge.state-matched", timeout=10000)
            assert gemini_call_count["n"] >= 2
            assert page.locator(".req-state-badge.state-identity-mismatch").count() == 0
            assert page.locator("#doc-requirements-list .req-state-badge.state-matched").count() >= 2

            # 2. Replace Bank Passbook with Person B's Bank Passbook PNG -> blocks with Identity Mismatch
            page.locator(".uploaded-doc-card:has-text('Bank Passbook') .btn-replace-doc").click()
            page.set_input_files("#doc-file-input", str(bank_bad_png))
            page.locator("#btn-do-upload").click()
            page.wait_for_selector(".state-identity-mismatch", timeout=15000)
            assert page.locator("#doc-identity-conflicts-box").is_visible()
            assert page.locator("#doc-readiness-badge").inner_text().strip() == "0%"

            browser.close()
    finally:
        server.should_exit = True
        t.join(timeout=10)
