"""Live API vs Rendered Browser DOM Parity Snapshot Generator (MSN-DV-S1.1.1).

Boots an in-process Uvicorn server against ``scheme_navigator.api.main:app`` and verifies
exact live API vs Chromium DOM parity across all 10 pilot schemes, 1 non-pilot canonical
scheme, and 1 invalid scheme (404), writing ``reports/dv/s1_1_api_ui_parity.json``.
"""

from __future__ import annotations

import json
import socket
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright

from scheme_navigator.api.main import app, source_registry
from scheme_navigator.dv.slots import PILOT_SCHEME_SLOTS

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_PATH = REPO_ROOT / "reports" / "dv" / "s1_1_api_ui_parity.json"


def _get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_server(base_url: str, timeout: float = 15.0) -> None:
    import urllib.request

    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url}/healthz", timeout=2.0) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.15)
    raise RuntimeError(f"Live server failed to start at {base_url}")


def _find_non_pilot_scheme_id() -> str:
    if source_registry.get_canonical_scheme("candidate-majhi-ladki-bahin"):
        return "candidate-majhi-ladki-bahin"
    for rec in source_registry.list_canonical_schemes():
        if rec.canonical_scheme_id not in PILOT_SCHEME_SLOTS:
            return rec.canonical_scheme_id
    raise RuntimeError("No non-pilot canonical scheme found in SourceRegistry")


def main() -> int:
    port = _get_free_port()
    base_url = f"http://127.0.0.1:{port}"
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    _wait_for_server(base_url)

    schemes_to_check = list(PILOT_SCHEME_SLOTS.keys()) + [_find_non_pilot_scheme_id()]
    results: list[dict] = []
    invalid_check: dict = {}

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1280, "height": 800})
            page = context.new_page()

            for scheme_id in schemes_to_check:
                captured: dict[str, dict] = {}

                def _capture(response, expected_sid=scheme_id, box=captured):
                    if f"/dv/schemes/{expected_sid}/slots" in response.url and response.status == 200:
                        try:
                            box["payload"] = response.json()
                        except Exception:
                            pass

                page.on("response", _capture)
                page.goto(f"{base_url}/dv/schemes/{scheme_id}/papers", wait_until="domcontentloaded")
                page.wait_for_selector("#headline-title", timeout=10000)
                page.wait_for_function(
                    "() => document.getElementById('scheme-id-badge').textContent.trim() !== '-'",
                    timeout=10000,
                )
                with page.expect_response(
                    lambda r, sid=scheme_id: f"/dv/schemes/{sid}/slots" in r.url and "lang=en" in r.url and r.status == 200,
                    timeout=10000,
                ):
                    page.click('.dv-btn-lang[data-lang="en"]')
                page.wait_for_function(
                    "() => document.documentElement.lang === 'en' && document.getElementById('scheme-id-badge').textContent.trim() !== '-'",
                    timeout=10000,
                )
                page.wait_for_timeout(150)
                page.remove_listener("response", _capture)

                api_data = captured.get("payload")
                if not api_data:
                    api_data = page.evaluate(
                        "async (sid) => (await fetch(`/dv/schemes/${sid}/slots?lang=en`)).json()",
                        scheme_id,
                    )

                dom_badge = page.locator("#scheme-id-badge").inner_text().strip()
                dom_headline_en = page.locator("#headline-title").inner_text().strip()
                dom_slots = {
                    item["id"]: item["state"]
                    for item in page.eval_on_selector_all(
                        "[data-slot-id]",
                        "els => els.map(e => ({ id: e.getAttribute('data-slot-id'), state: e.getAttribute('data-slot-state') }))",
                    )
                }
                api_slots = {s["slot_id"]: s["state"] for s in api_data["slots"]}

                results.append(
                    {
                        "requested_scheme_id": scheme_id,
                        "is_pilot_scheme": api_data["is_pilot_scheme"],
                        "api_scheme_id": api_data["scheme_id"],
                        "dom_scheme_id_badge": dom_badge,
                        "scheme_id_match": dom_badge == api_data["scheme_id"],
                        "api_applicable_m": api_data["total_applicable_needs_m"],
                        "api_satisfied_n": api_data["satisfied_needs_n"],
                        "api_unknown_conditional": api_data["unknown_conditional_count"],
                        "api_unconfirmed": api_data["unconfirmed_requirements_count"],
                        "dom_headline_en": dom_headline_en,
                        "api_headline_en": api_data["headline_en"],
                        "headline_match": dom_headline_en == api_data["headline_en"],
                        "api_slots": api_slots,
                        "dom_slots": dom_slots,
                        "slots_exact_match": dom_slots == api_slots,
                    }
                )

            invalid_sid = "invalid-scheme-parity-check"
            resp = page.goto(f"{base_url}/dv/schemes/{invalid_sid}/papers", wait_until="domcontentloaded")
            page.wait_for_selector("#headline-title", timeout=10000)
            invalid_check = {
                "requested_scheme_id": invalid_sid,
                "http_status": resp.status if resp else None,
                "dom_slot_count": page.locator("[data-slot-id]").count(),
                "safe_404_rendered": (resp is not None and resp.status == 404 and page.locator("[data-slot-id]").count() == 0),
            }

            context.close()
            browser.close()
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)

    all_exact = all(
        r["scheme_id_match"] and r["headline_match"] and r["slots_exact_match"] for r in results
    ) and bool(invalid_check.get("safe_404_rendered"))

    report = {
        "mission_id": "MSN-DV-S1.1.1",
        "generated_at": datetime.now(UTC).isoformat(),
        "schemes_checked": len(results),
        "all_schemes_exact_parity": all_exact,
        "invalid_scheme_check": invalid_check,
        "results": results,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Parity report written to {OUT_PATH} (schemes={len(results)}, all_exact={all_exact})")
    return 0 if all_exact else 1


if __name__ == "__main__":
    raise SystemExit(main())
