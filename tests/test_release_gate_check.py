"""Unit tests for scripts/release/gate_check.py computed gate validation (§12)."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import yaml

from scripts.release.gate_check import validate_and_compute_gates


def _init_temp_git_repo(tmp_path: Path) -> tuple[str, str]:
    subprocess.run(["git", "init", str(tmp_path)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.email", "test@example.invalid"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.name", "Test User"], check=True)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("print('ok')\n", encoding="utf-8")
    (tmp_path / "release" / "evidence" / "smoke").mkdir(parents=True)
    ev = tmp_path / "release" / "evidence" / "smoke" / "out.txt"
    ev.write_text("PASS\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-m", "code"], check=True, capture_output=True)
    sha = subprocess.check_output(["git", "-C", str(tmp_path), "rev-parse", "HEAD"], text=True).strip()
    tree = subprocess.check_output(["git", "-C", str(tmp_path), "rev-parse", f"{sha}^{{tree}}"], text=True).strip()

    ev_sha = hashlib.sha256(ev.read_bytes()).hexdigest()
    (tmp_path / "release" / "EVIDENCE_MANIFEST.json").write_text(
        json.dumps({"entries": [{"path": "release/evidence/smoke/out.txt", "sha256": ev_sha}]}),
        encoding="utf-8",
    )
    return sha, tree


def _base_gates(sha: str | None = None, tree: str | None = None, eng_state: str = "NOT_RUN") -> dict:
    gates = []
    for name in (
        "ENGINEERING_CLOSURE",
        "LOCAL_CONTAINER_VERIFIED",
        "STAGING_DEPLOYED",
        "INDEPENDENT_SECURITY_ASSESSMENT_COMPLETE",
        "LEGAL_AND_PRIVACY_REVIEWED",
        "SCHEME_SOURCE_VERIFICATION_ACCEPTED",
        "MARATHI_HINDI_HUMAN_REVIEWED",
        "OPERATIONAL_READINESS_ACCEPTED",
        "PUBLIC_LAUNCH_ACCEPTED",
    ):
        entry = {
            "gate": name,
            "state": eng_state if name == "ENGINEERING_CLOSURE" else "NOT_RUN",
            "tested_commit_sha": sha if (name == "ENGINEERING_CLOSURE" and eng_state == "PASS") else None,
            "tested_tree_sha": tree if (name == "ENGINEERING_CLOSURE" and eng_state == "PASS") else None,
            "evidence": ["release/evidence/smoke/out.txt"] if (name == "ENGINEERING_CLOSURE" and eng_state == "PASS") else [],
            "reason": None if (name == "ENGINEERING_CLOSURE" and eng_state == "PASS") else "Not yet executed",
            "blocker": {"blocker_owner_role": None, "needed_action": None, "acceptance_test": None},
        }
        gates.append(entry)
    return {
        "schema_version": 1,
        "overall_decisions": {
            "engineering_closure": "ENGINEERING_CLOSURE_ACCEPTED" if eng_state == "PASS" else "ENGINEERING_CLOSURE_PARTIAL",
            "public_launch": "PUBLIC_LAUNCH_BLOCKED",
        },
        "gates": gates,
    }


def test_gate_check_rejects_hand_edited_overall_decision(tmp_path: Path):
    sha, tree = _init_temp_git_repo(tmp_path)
    gates = _base_gates(sha, tree, eng_state="NOT_RUN")
    gates["overall_decisions"]["engineering_closure"] = "ENGINEERING_CLOSURE_ACCEPTED"  # lie
    (tmp_path / "release" / "GATES.yaml").write_text(yaml.safe_dump(gates), encoding="utf-8")
    (tmp_path / "release" / "OWNER_INPUTS.yaml").write_text(yaml.safe_dump({"operator": {"authorization": {"value": None}}}), encoding="utf-8")

    res = validate_and_compute_gates(repo_root=tmp_path)
    assert res["passed"] is False
    assert any("disagrees with computed" in e for e in res["errors"])


def test_gate_check_allows_metadata_commit_after_tested_sha_but_rejects_code_commit(tmp_path: Path):
    sha, tree = _init_temp_git_repo(tmp_path)
    gates = _base_gates(sha, tree, eng_state="PASS")
    (tmp_path / "release" / "GATES.yaml").write_text(yaml.safe_dump(gates), encoding="utf-8")
    (tmp_path / "release" / "OWNER_INPUTS.yaml").write_text(yaml.safe_dump({"operator": {"authorization": {"value": None}}}), encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-m", "metadata"], check=True, capture_output=True)

    # Only release metadata changed -> PASS
    res_meta = validate_and_compute_gates(repo_root=tmp_path, check_git_clean=True)
    assert res_meta["passed"] is True, res_meta["errors"]
    assert res_meta["computed_engineering_closure"] == "ENGINEERING_CLOSURE_ACCEPTED"
    assert res_meta["computed_public_launch"] == "PUBLIC_LAUNCH_BLOCKED"

    # Now modify executable code AFTER tested_commit_sha -> must invalidate ENGINEERING_CLOSURE
    (tmp_path / "src" / "app.py").write_text("print('mutated')\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-m", "code change"], check=True, capture_output=True)

    res_code = validate_and_compute_gates(repo_root=tmp_path, check_git_clean=True)
    assert res_code["passed"] is False
    assert any("invalidated by post-test non-metadata changes" in e for e in res_code["errors"])
