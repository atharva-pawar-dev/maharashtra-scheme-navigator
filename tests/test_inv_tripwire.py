"""Invariant fabrication tripwire & protected baseline enforcement tests (§11.1, §11.4)."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.release.check_protected_baselines import check_protected_baselines
from scripts.release.fabrication_tripwire import DEFAULT_POLICY, run_tripwire_scan


def test_tripwire_policy_has_no_broad_exclusions():
    policy = json.loads(DEFAULT_POLICY.read_text(encoding="utf-8"))
    for pat in policy.get("pinned_exclusions", {}):
        assert "*" not in pat
        assert not pat.endswith("/")


def test_protected_baselines_intact():
    res = check_protected_baselines(run_ast_script=False)
    assert res["passed"] is True, res["errors"]


def test_inv_00_fabrication_tripwire_zero_hard_fails():
    res = run_tripwire_scan()
    assert res["hard_fail_total"] == 0, (
        f"Fabrication tripwire found {res['hard_fail_total']} HARD-FAIL hits: {res['hard_fail_hits'][:10]}"
    )


def test_gate_and_release_tools_exist():
    repo_root = Path(__file__).resolve().parent.parent
    for rel in (
        "scripts/release/fabrication_tripwire.py",
        "scripts/release/provenance_lint.py",
        "scripts/release/claim_lint.py",
        "scripts/release/check_protected_baselines.py",
        "scripts/release/build_evidence_manifest.py",
        "scripts/release/gate_check.py",
    ):
        assert (repo_root / rel).is_file()
