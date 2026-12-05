"""MSN-DV-S1.1 Integration Closure Exit Gate Runner.

Verifies all mandatory S1.1 acceptance gates before declaring S1_1_ACCEPTED:
1. S0 Gate (`scripts/dv_gates/s0_gate.py`)
2. S1 Gate (`scripts/dv_gates/s1_gate.py` — includes copy lint, L1-L13 tripwires,
   slot model unit tests, age-inclusion Playwright battery, and J4.1-J4.11 + Aaji browser suite)
3. S1.1 Slots & Session API Integration Tests (`tests/dv/test_s1_1_slots_api.py`)
4. MSN-I18N-001 Language Consistency Suite (`tests/i18n/test_language_consistency.py`)
5. MSN-I18N-001 Localization Gate (`scripts/i18n_gate.py`)
6. Browser Document Auditor Regression (`tests/test_browser_document_auditor_journey.py`)
7. 15 Citizen Journeys Regression (`tests/test_playwright_15_citizen_journeys.py`)
8. Trilingual Parity Regression (`tests/test_trilingual_parity.py`)
9. Protected Baseline Catalogue SHA-256 & 10-Pilot Registry Integrity
10. Static Truth / Honesty / Anti-Mock / No-S2 Checks
11. Live API Contract & Parity Spot Check across Pilot / Non-Pilot / Invalid Schemes

Emits:
`reports/dv/gates/s1_1.json`
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

PYTHON_EXE = sys.executable
GATES_REPORT_DIR = REPO_ROOT / "reports" / "dv" / "gates"
GATES_REPORT_DIR.mkdir(parents=True, exist_ok=True)
REPORT_FILE = GATES_REPORT_DIR / "s1_1.json"

BASELINE_CATALOGUE_SHA256 = "b1a9d64303213df304dbc372ce401aedacc6887e2992e895954d84ba8ea2208b"


def _sub_env() -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env.setdefault("ENABLE_LOCAL_FALLBACK_OCR", "true")
    return env


def run_step(step_name: str, cmd: list[str]) -> dict:
    start = time.time()
    proc = subprocess.run(
        cmd,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=_sub_env(),
    )
    duration = time.time() - start
    return {
        "step": step_name,
        "command": " ".join(cmd),
        "exit_code": proc.returncode,
        "duration_seconds": round(duration, 2),
        "passed": proc.returncode == 0,
        "stdout": proc.stdout[-2000:] if proc.stdout else "",
        "stderr": proc.stderr[-2000:] if proc.stderr else "",
    }


def run_catalogue_and_registry_check() -> dict:
    start = time.time()
    errors: list[str] = []
    details: dict = {}
    try:
        cat_path = REPO_ROOT / "data" / "catalogue" / "schemes.json"
        if not cat_path.exists():
            errors.append("data/catalogue/schemes.json is missing")
        else:
            norm = cat_path.read_bytes().replace(b"\r\n", b"\n")
            sha = hashlib.sha256(norm).hexdigest()
            details["catalogue_sha256"] = sha
            if sha != BASELINE_CATALOGUE_SHA256:
                errors.append(
                    f"Catalogue SHA-256 mismatch: expected {BASELINE_CATALOGUE_SHA256}, got {sha}"
                )
            raw_json = json.loads(norm.decode("utf-8"))
            schemes = raw_json if isinstance(raw_json, list) else raw_json.get("schemes", [])
            details["catalogue_scheme_count"] = len(schemes)
            if len(schemes) != 88:
                errors.append(f"Expected 88 baseline schemes in schemes.json, found {len(schemes)}")

        from scheme_navigator.dv.slots import PILOT_SCHEME_SLOTS
        from scheme_navigator.source_registry.registry import SourceRegistry

        sr = SourceRegistry()
        missing_in_registry = [
            sid for sid in PILOT_SCHEME_SLOTS if sr.get_canonical_scheme(sid) is None
        ]
        details["pilot_scheme_count"] = len(PILOT_SCHEME_SLOTS)
        details["missing_in_source_registry"] = missing_in_registry
        if len(PILOT_SCHEME_SLOTS) != 10:
            errors.append(f"Expected 10 pilot schemes, found {len(PILOT_SCHEME_SLOTS)}")
        if missing_in_registry:
            errors.append(f"Pilot schemes missing from SourceRegistry: {missing_in_registry}")
    except Exception as exc:
        errors.append(str(exc))

    return {
        "step": "catalogue_and_pilot_registry_integrity",
        "command": "in-process SHA-256 + SourceRegistry pilot check",
        "exit_code": 0 if not errors else 1,
        "duration_seconds": round(time.time() - start, 2),
        "passed": len(errors) == 0,
        "details": details,
        "errors": errors,
    }


def run_static_truth_and_antimock_check() -> dict:
    start = time.time()
    errors: list[str] = []
    papers_path = REPO_ROOT / "static" / "dv_papers.html"
    j4_path = REPO_ROOT / "tests" / "dv" / "test_j4_checklist_logic.py"

    if not papers_path.is_file():
        errors.append("static/dv_papers.html not found")
    else:
        papers_text = papers_path.read_text(encoding="utf-8")
        # No hardcoded demo denominator copy
        forbidden_demo_phrases = [
            "To apply for this scheme you need 4 papers",
            "या योजनेसाठी तुम्हाला ४ कागदपत्रे लागतील. तुमच्याकडे ० आहेत",
            "Need 4 papers · You have 0",
        ]
        for phrase in forbidden_demo_phrases:
            if phrase in papers_text:
                errors.append(f"Hardcoded demo phrase left in dv_papers.html: {phrase!r}")

        # No S2 camera capture / inline upload inputs on dv_papers.html
        if re.search(r'<input[^>]*type=["\']file["\']', papers_text, re.IGNORECASE):
            errors.append("Forbidden S2 file input found in static/dv_papers.html")
        if re.search(r'<input[^>]*capture\b', papers_text, re.IGNORECASE):
            errors.append("Forbidden S2 camera capture attribute found in static/dv_papers.html")

        # No bare 'verified' inside COPY object strings (citizen UI copy)
        copy_block_match = re.search(r"const COPY = \{(.*?)\n\s{6}\};", papers_text, re.DOTALL)
        if copy_block_match:
            copy_block = copy_block_match.group(1)
            # Exclude internal dict lookup key 'meets_verified_criteria:'
            cleaned_copy = copy_block.replace("meets_verified_criteria", "")
            if re.search(r"\bverified\b", cleaned_copy, re.IGNORECASE):
                errors.append("Bare 'verified' found inside dv_papers.html COPY citizen strings")
            if re.search(r"\bApproved\b", cleaned_copy):
                errors.append("Forbidden bare 'Approved' found inside dv_papers.html COPY citizen strings")

    if not j4_path.is_file():
        errors.append("tests/dv/test_j4_checklist_logic.py not found")
    else:
        j4_text = j4_path.read_text(encoding="utf-8")
        if re.search(r"file://", j4_text, re.IGNORECASE):
            errors.append("Forbidden file:// URL usage detected in test_j4_checklist_logic.py")
        if re.search(r"route\.fulfill|\.route\(", j4_text):
            errors.append("Forbidden Playwright route mocking detected in test_j4_checklist_logic.py")

    return {
        "step": "static_truth_and_antimock_checks",
        "command": "static AST/regex audit on dv_papers.html & test_j4_checklist_logic.py",
        "exit_code": 0 if not errors else 1,
        "duration_seconds": round(time.time() - start, 2),
        "passed": len(errors) == 0,
        "errors": errors,
    }


def run_live_api_contract_check() -> dict:
    start = time.time()
    errors: list[str] = []
    verified_schemes: list[str] = []
    try:
        from scheme_navigator.api.main import app, source_registry
        from scheme_navigator.dv.slots import PILOT_SCHEME_SLOTS

        client = TestClient(app)
        try:
            dt_resp = client.get("/dv/doctypes")
            dt_json = dt_resp.json() if dt_resp.status_code == 200 else {}
            if (
                dt_resp.status_code != 200
                or dt_json.get("top_5_count") != 5
                or dt_json.get("total", 0) < 5
            ):
                errors.append(f"/dv/doctypes failed or missing 5 core profiles: {dt_resp.status_code}")

            for sid in PILOT_SCHEME_SLOTS:
                r = client.get(f"/dv/schemes/{sid}/slots")
                if r.status_code != 200:
                    errors.append(f"{sid} /slots returned {r.status_code}")
                    continue
                payload = r.json()
                if payload.get("scheme_id") != sid or not payload.get("slots"):
                    errors.append(f"{sid} payload scheme_id/slots invalid")
                verified_schemes.append(sid)

            non_pilot = next(
                (
                    rec.canonical_scheme_id
                    for rec in source_registry.list_canonical_schemes()
                    if rec.canonical_scheme_id not in PILOT_SCHEME_SLOTS
                    and not rec.canonical_scheme_id.startswith("demo-")
                ),
                None,
            )
            if non_pilot:
                r_np = client.get(f"/dv/schemes/{non_pilot}/slots")
                if r_np.status_code != 200 or r_np.json().get("is_pilot_scheme") is not False:
                    errors.append(f"Non-pilot {non_pilot} contract failed")

            r_404 = client.get("/dv/schemes/nonexistent-gate-check-xyz/slots")
            if r_404.status_code != 404:
                errors.append(f"Expected 404 for unknown scheme, got {r_404.status_code}")
        finally:
            client.post("/profile/reset")
    except Exception as exc:
        errors.append(str(exc))

    return {
        "step": "live_api_contract_check",
        "command": "FastAPI TestClient contract verification across 10 pilots + non-pilot + 404",
        "exit_code": 0 if not errors else 1,
        "duration_seconds": round(time.time() - start, 2),
        "passed": len(errors) == 0,
        "verified_pilot_schemes": len(verified_schemes),
        "errors": errors,
    }


def main() -> int:
    print("=" * 72)
    print("MSN-DV-S1.1 INTEGRATION CLOSURE EXIT GATE")
    print("=" * 72)

    steps: list[dict] = []

    ordered_commands = [
        ("s0_exit_gate", [PYTHON_EXE, "scripts/dv_gates/s0_gate.py"]),
        ("s1_exit_gate", [PYTHON_EXE, "scripts/dv_gates/s1_gate.py"]),
        ("s1_1_slots_api_tests", [PYTHON_EXE, "-m", "pytest", "tests/dv/test_s1_1_slots_api.py", "-v"]),
        ("i18n_consistency_tests", [PYTHON_EXE, "-m", "pytest", "tests/i18n/test_language_consistency.py", "-v"]),
        ("i18n_exit_gate", [PYTHON_EXE, "scripts/i18n_gate.py"]),
        ("browser_auditor_regression", [PYTHON_EXE, "-m", "pytest", "tests/test_browser_document_auditor_journey.py", "-v"]),
        ("playwright_15_journeys_regression", [PYTHON_EXE, "-m", "pytest", "tests/test_playwright_15_citizen_journeys.py", "-v"]),
        ("trilingual_parity_regression", [PYTHON_EXE, "-m", "pytest", "tests/test_trilingual_parity.py", "-v"]),
        ("multilingual_voice_storage_contract", [PYTHON_EXE, "-m", "pytest", "tests/test_multilingual_voice.py", "-v"]),
    ]

    total_steps = len(ordered_commands) + 3
    for idx, (step_name, cmd) in enumerate(ordered_commands, start=1):
        print(f"{idx}/{total_steps} Running {step_name}...")
        res = run_step(step_name, cmd)
        steps.append(res)
        print(f"    Exit code: {res['exit_code']} (passed: {res['passed']}, {res['duration_seconds']}s)")

    print(f"{total_steps - 2}/{total_steps} Checking catalogue SHA-256 and 10-pilot registry...")
    res_cat = run_catalogue_and_registry_check()
    steps.append(res_cat)
    print(f"    Passed: {res_cat['passed']}")

    print(f"{total_steps - 1}/{total_steps} Running static truth, honesty & anti-mock audit...")
    res_static = run_static_truth_and_antimock_check()
    steps.append(res_static)
    print(f"    Passed: {res_static['passed']}")

    print(f"{total_steps}/{total_steps} Running live API contract verification...")
    res_api = run_live_api_contract_check()
    steps.append(res_api)
    print(f"    Passed: {res_api['passed']}")

    all_passed = all(s["passed"] for s in steps)
    classification = "S1_1_ACCEPTED" if all_passed else "S1_1_FAILED"

    report = {
        "mission_id": "MSN-DV-S1.1",
        "slice": "S1.1",
        "title": "Real Citizen Integration: Your Papers",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "classification": classification,
        "all_passed": all_passed,
        "steps": steps,
    }
    REPORT_FILE.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("-" * 72)
    print(f"S1.1 Gate Report written to: {REPORT_FILE}")
    print(f"CLASSIFICATION: {classification}")
    print("=" * 72)
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
