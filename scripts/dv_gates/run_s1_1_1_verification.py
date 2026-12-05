"""Sequential Verification Runner for MSN-DV-S1.1.1 (Section 7).

Executes Section 7 verification steps 1-9 sequentially and writes exact observed
commands, parsed test counts, failures, durations, exit codes, and git HEAD SHA
to ``reports/dv/s1_1_1_test_results.json``.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PYTHON_EXE = sys.executable
OUT_FILE = REPO_ROOT / "reports" / "dv" / "s1_1_1_test_results.json"

RELEVANT_PLAYWRIGHT_SUITES = [
    "tests/dv/test_j4_checklist_logic.py",
    "tests/dv/test_age_inclusion_battery.py",
    "tests/i18n/test_language_consistency.py",
    "tests/test_playwright_backend_restart_persistence.py",
    "tests/test_browser_document_auditor_journey.py",
    "tests/test_browser_citizen_experience.py",
    "tests/test_browser_municipal_citizen_journey.py",
    "tests/test_trilingual_parity.py",
    "tests/test_playwright_15_citizen_journeys.py",
    "tests/test_playwright_five_citizen_acceptance.py",
    "tests/test_playwright_sc_g2_reconciliation.py",
    "tests/test_playwright_scheme_issue_reporting.py",
    "tests/test_playwright_trimurti_v4_acceptance.py",
]


def _ruff_cmd() -> list[str]:
    ruff_bin = Path(PYTHON_EXE).with_name("ruff.exe" if sys.platform == "win32" else "ruff")
    if ruff_bin.exists():
        return [str(ruff_bin), "check", "src", "tests"]
    return [PYTHON_EXE, "-m", "ruff", "check", "src", "tests"]


def _git_head() -> str:
    proc = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    return proc.stdout.strip() if proc.returncode == 0 else "UNKNOWN"


def _parse_pytest_counts(output: str) -> dict[str, int | str | None]:
    counts: dict[str, int | str | None] = {
        "collected": None,
        "passed": None,
        "failed": 0,
        "skipped": 0,
        "errors": 0,
        "summary_line": None,
    }
    m_coll = re.search(r"collected\s+(\d+)\s+items?", output)
    if m_coll:
        counts["collected"] = int(m_coll.group(1))
    summary_lines = [
        ln.strip()
        for ln in output.splitlines()
        if ("passed" in ln or "failed" in ln or "error" in ln)
        and ("===" in ln or re.search(r"\bin\s+\d+(?:\.\d+)?s\b", ln))
    ]
    if summary_lines:
        last_summary = summary_lines[-1]
        counts["summary_line"] = last_summary
        for key in ("passed", "failed", "skipped", "errors"):
            m = re.search(rf"(\d+)\s+{key}\b", last_summary)
            if m:
                counts[key] = int(m.group(1))
    return counts


def _run_step(name: str, cmd: list[str], *, is_pytest: bool = False) -> dict:
    print(f"\n>>> [{name}] Running: {' '.join(cmd)}", flush=True)
    env = os.environ.copy()
    env.setdefault("PYTHONUTF8", "1")
    env.setdefault("PYTHONIOENCODING", "utf-8")

    start = time.time()
    proc = subprocess.run(
        cmd,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    duration = round(time.time() - start, 2)
    combined = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")

    result: dict = {
        "step": name,
        "command": " ".join(cmd),
        "exit_code": proc.returncode,
        "duration_seconds": duration,
        "passed": proc.returncode == 0,
    }
    if is_pytest:
        result["counts"] = _parse_pytest_counts(combined)
    result["stdout_tail"] = "\n".join((proc.stdout or "").splitlines()[-40:])
    if proc.stderr:
        result["stderr_tail"] = "\n".join(proc.stderr.splitlines()[-25:])

    print(
        f"<<< [{name}] exit={proc.returncode} passed={result['passed']} duration={duration}s"
        + (f" summary={result['counts'].get('summary_line')}" if is_pytest else ""),
        flush=True,
    )
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sequential S1.1.1 verification runner")
    parser.add_argument(
        "--phase",
        choices=("all", "1", "2", "3"),
        default="all",
        help="1: steps 1-5; 2: step 6 (full pytest); 3: steps 7-9; all: steps 1-9",
    )
    parser.add_argument(
        "--steps",
        default=None,
        help="Comma-separated exact step names to execute sequentially and merge into OUT_FILE",
    )
    args = parser.parse_args(argv)

    tested_commit = _git_head()
    print(f"Starting MSN-DV-S1.1.1 Sequential Verification (phase={args.phase}, steps={args.steps}) at commit {tested_commit}", flush=True)

    phase_map: dict[str, list[tuple[str, list[str], bool]]] = {
        "1": [
            ("1_s0_exit_gate", [PYTHON_EXE, "scripts/dv_gates/s0_gate.py"], False),
            ("2_s1_exit_gate", [PYTHON_EXE, "scripts/dv_gates/s1_gate.py"], False),
            ("3_s1_1_exit_gate", [PYTHON_EXE, "scripts/dv_gates/s1_1_gate.py"], False),
            ("4_localization_gate", [PYTHON_EXE, "scripts/i18n_gate.py"], False),
            (
                "5_backend_restart_persistence",
                [PYTHON_EXE, "-m", "pytest", "tests/test_playwright_backend_restart_persistence.py", "-v"],
                True,
            ),
        ],
        "2": [
            ("6_full_pytest_suite", [PYTHON_EXE, "-m", "pytest", "tests/", "--tb=short", "-q"], True),
        ],
        "3": [
            (
                "7_relevant_playwright_suites",
                [PYTHON_EXE, "-m", "pytest", *RELEVANT_PLAYWRIGHT_SUITES, "--tb=short", "-q"],
                True,
            ),
            (
                "8_catalogue_and_provenance_audit",
                [PYTHON_EXE, "scripts/dv_gates/s1_1_1_gate.py", "--audit-only"],
                False,
            ),
            ("9a_ruff_linter", _ruff_cmd(), False),
            ("9b_security_audit_scanner", [PYTHON_EXE, "scripts/security_audit_scanner.py"], False),
            ("9c_ast_test_inventory_g23", [PYTHON_EXE, "scripts/ast_test_inventory.py"], False),
            ("9d_verify_deployment_in_process", [PYTHON_EXE, "scripts/verify_deployment.py", "--in-process"], False),
        ],
    }

    all_steps = phase_map["1"] + phase_map["2"] + phase_map["3"]
    by_name = {name: (name, cmd, is_py) for name, cmd, is_py in all_steps}

    if args.steps:
        requested = [s.strip() for s in args.steps.split(",") if s.strip()]
        ordered = [by_name[s] for s in requested]
        existing_steps = (
            json.loads(OUT_FILE.read_text(encoding="utf-8")).get("steps", [])
            if OUT_FILE.is_file()
            else []
        )
    elif args.phase == "all":
        ordered = all_steps
        existing_steps = []
    else:
        ordered = phase_map[args.phase]
        if args.phase != "1" and OUT_FILE.is_file():
            existing_steps = json.loads(OUT_FILE.read_text(encoding="utf-8")).get("steps", [])
        else:
            existing_steps = []

    new_steps: list[dict] = []
    for name, cmd, is_pytest in ordered:
        new_steps.append(_run_step(name, cmd, is_pytest=is_pytest))

    step_names = {s["step"] for s in new_steps}
    steps = [s for s in existing_steps if s.get("step") not in step_names] + new_steps

    all_passed = all(s["passed"] for s in steps)
    payload = {
        "mission_id": "MSN-DV-S1.1.1",
        "tested_base_commit": tested_commit,
        "timestamp": datetime.now(UTC).isoformat(),
        "all_local_checks_passed": all_passed,
        "steps": steps,
        "github_actions_ci": {
            "status": "PENDING_PUSH_AFTER_LOCAL_VERIFICATION",
            "run_url": None,
            "commit_sha": None,
            "conclusion": None,
        },
    }
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nVerification results written to {OUT_FILE} (phase={args.phase}, all_passed={all_passed})", flush=True)
    return 0 if all(s["passed"] for s in new_steps) else 1


if __name__ == "__main__":
    raise SystemExit(main())
