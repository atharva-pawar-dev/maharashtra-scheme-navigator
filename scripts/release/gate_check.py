"""Computed release gate validator & closure report generator (§12)."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

VALID_STATES = {"PASS", "FAIL", "BLOCKED", "NOT_RUN", "NOT_APPLICABLE"}
MANDATORY_FOR_LAUNCH = {
    "ENGINEERING_CLOSURE",
    "LOCAL_CONTAINER_VERIFIED",
    "STAGING_DEPLOYED",
    "INDEPENDENT_SECURITY_ASSESSMENT_COMPLETE",
    "LEGAL_AND_PRIVACY_REVIEWED",
    "SCHEME_SOURCE_VERIFICATION_ACCEPTED",
    "MARATHI_HINDI_HUMAN_REVIEWED",
    "OPERATIONAL_READINESS_ACCEPTED",
}

METADATA_ONLY_ALLOWLIST = (
    "release/evidence/**",
    "release/EVIDENCE_MANIFEST.json",
    "release/GATES.yaml",
    "release/OWNER_INPUTS.yaml",
    "release/LAST_SHOT_STATE.md",
    "release/DECISIONS.md",
    "release/*_REPORT.md",
    "release/FINAL_SHOT_DEFECT_REGISTER.md",
    "release/SCHEME_SOURCE_VERIFICATION_LEDGER.csv",
    "README*",
    "CHANGELOG*",
    "docs/**",
)


def _is_metadata_only_path(rel_path: str) -> bool:
    norm = rel_path.replace("\\", "/")
    for pat in METADATA_ONLY_ALLOWLIST:
        if pat.endswith("/**"):
            prefix = pat[:-3]
            if norm.startswith(prefix + "/"):
                return True
        elif fnmatch(norm, pat):
            return True
    return False


def _git_is_ancestor(repo_root: Path, ancestor: str, head: str) -> bool:
    res = subprocess.run(
        ["git", "-C", str(repo_root), "merge-base", "--is-ancestor", ancestor, head],
        capture_output=True,
        text=True,
    )
    return res.returncode == 0


def _git_tree_sha(repo_root: Path, commit: str) -> str | None:
    res = subprocess.run(
        ["git", "-C", str(repo_root), "rev-parse", f"{commit}^{{tree}}"],
        capture_output=True,
        text=True,
    )
    return res.stdout.strip() if res.returncode == 0 else None


def _git_changed_paths_between(repo_root: Path, base_sha: str, head_sha: str) -> list[str]:
    if base_sha == head_sha:
        return []
    out = subprocess.check_output(
        ["git", "-C", str(repo_root), "diff", "--name-only", f"{base_sha}..{head_sha}"],
        text=True,
    )
    return [line.strip() for line in out.splitlines() if line.strip()]


def validate_and_compute_gates(
    repo_root: Path = REPO_ROOT,
    *,
    gates_path: Path | None = None,
    manifest_path: Path | None = None,
    owner_inputs_path: Path | None = None,
    head_commit: str | None = None,
    check_git_clean: bool = False,
) -> dict[str, Any]:
    g_path = gates_path or (repo_root / "release" / "GATES.yaml")
    m_path = manifest_path or (repo_root / "release" / "EVIDENCE_MANIFEST.json")
    o_path = owner_inputs_path or (repo_root / "release" / "OWNER_INPUTS.yaml")

    gates_doc = yaml.safe_load(g_path.read_text(encoding="utf-8"))
    manifest_entries: dict[str, dict[str, Any]] = {}
    if m_path.exists():
        m_data = json.loads(m_path.read_text(encoding="utf-8"))
        manifest_entries = {e["path"]: e for e in m_data.get("entries", [])}

    owner_inputs = yaml.safe_load(o_path.read_text(encoding="utf-8")) if o_path.exists() else {}
    head_sha = head_commit or subprocess.check_output(["git", "-C", str(repo_root), "rev-parse", "HEAD"], text=True).strip()

    errors: list[str] = []
    if check_git_clean:
        dirty = subprocess.check_output(["git", "-C", str(repo_root), "status", "--porcelain"], text=True).strip()
        if dirty:
            errors.append(f"Working tree is not clean:\n{dirty}")

    gate_map: dict[str, dict[str, Any]] = {}
    for g in gates_doc.get("gates", []):
        name = g.get("gate")
        state = g.get("state")
        if state not in VALID_STATES:
            errors.append(f"Gate {name}: invalid state '{state}'")
            continue
        gate_map[name] = g

        if state == "BLOCKED":
            blocker = g.get("blocker") or {}
            for req_field in ("blocker_owner_role", "needed_action", "acceptance_test"):
                if not blocker.get(req_field):
                    errors.append(f"Gate {name} BLOCKED requires blocker.{req_field}")

        elif state in {"NOT_RUN", "NOT_APPLICABLE"}:
            if not g.get("reason"):
                errors.append(f"Gate {name} {state} requires a written reason")

        elif state == "PASS":
            ev_list = g.get("evidence") or []
            if not ev_list:
                errors.append(f"Gate {name} PASS requires >= 1 evidence path")
            for ev_rel in ev_list:
                ev_fp = repo_root / ev_rel
                if not ev_fp.is_file():
                    errors.append(f"Gate {name} evidence missing on disk: {ev_rel}")
                    continue
                if ev_rel not in manifest_entries:
                    errors.append(f"Gate {name} evidence not registered in EVIDENCE_MANIFEST.json: {ev_rel}")
                    continue
                actual_sha = hashlib.sha256(ev_fp.read_bytes()).hexdigest()
                if actual_sha != manifest_entries[ev_rel]["sha256"]:
                    errors.append(f"Gate {name} evidence hash mismatch for {ev_rel}")

            if name != "PUBLIC_LAUNCH_ACCEPTED":
                tested_sha = g.get("tested_commit_sha")
                tested_tree = g.get("tested_tree_sha")
                if not tested_sha or not tested_tree:
                    errors.append(f"Gate {name} PASS requires tested_commit_sha and tested_tree_sha")
                else:
                    if not _git_is_ancestor(repo_root, tested_sha, head_sha):
                        errors.append(f"Gate {name} tested_commit_sha {tested_sha} is not an ancestor of HEAD {head_sha}")
                    real_tree = _git_tree_sha(repo_root, tested_sha)
                    if real_tree != tested_tree:
                        errors.append(f"Gate {name} tested_tree_sha mismatch: {tested_tree} != {real_tree}")
                    changed = _git_changed_paths_between(repo_root, tested_sha, head_sha)
                    disallowed = [p for p in changed if not _is_metadata_only_path(p)]
                    if disallowed:
                        errors.append(
                            f"Gate {name} invalidated by post-test non-metadata changes after {tested_sha}: {disallowed}"
                        )

    # Compute overall ENGINEERING_CLOSURE decision
    eng = gate_map.get("ENGINEERING_CLOSURE", {})
    eng_state = eng.get("state")
    if eng_state == "PASS":
        computed_eng = "ENGINEERING_CLOSURE_ACCEPTED"
    elif eng_state == "BLOCKED":
        computed_eng = "ENGINEERING_CLOSURE_BLOCKED"
    else:
        computed_eng = "ENGINEERING_CLOSURE_PARTIAL"

    # Compute PUBLIC_LAUNCH_ACCEPTED
    operator_authorized = bool(
        isinstance(owner_inputs, dict)
        and (owner_inputs.get("operator", {}) or {}).get("authorization", {}).get("value")
    )
    all_mandatory_pass = all(gate_map.get(m, {}).get("state") == "PASS" for m in MANDATORY_FOR_LAUNCH)
    if all_mandatory_pass and operator_authorized and gate_map.get("PUBLIC_LAUNCH_ACCEPTED", {}).get("state") == "PASS":
        computed_launch = "PUBLIC_LAUNCH_ACCEPTED"
    else:
        computed_launch = "PUBLIC_LAUNCH_BLOCKED"
        if gate_map.get("PUBLIC_LAUNCH_ACCEPTED", {}).get("state") == "PASS":
            errors.append("PUBLIC_LAUNCH_ACCEPTED cannot be PASS unless all mandatory gates pass and operator authorizes")

    declared = gates_doc.get("overall_decisions") or {}
    if declared.get("engineering_closure") != computed_eng:
        errors.append(
            f"Declared engineering_closure='{declared.get('engineering_closure')}' disagrees with computed '{computed_eng}'"
        )
    if declared.get("public_launch") != computed_launch:
        errors.append(
            f"Declared public_launch='{declared.get('public_launch')}' disagrees with computed '{computed_launch}'"
        )

    return {
        "head_commit": head_sha,
        "computed_engineering_closure": computed_eng,
        "computed_public_launch": computed_launch,
        "gates": {k: v.get("state") for k, v in gate_map.items()},
        "errors": errors,
        "passed": len(errors) == 0,
    }


def regenerate_closure_report(repo_root: Path, computed: dict[str, Any], gates_doc: dict[str, Any]) -> None:
    report_path = repo_root / "release" / "PUBLIC_RELEASE_CLOSURE_REPORT.md"
    lines = [
        "# Public Release Closure Report (`MSN-LAST-SHOT-001 v2`)",
        "",
        f"**Computed Engineering Closure:** `{computed['computed_engineering_closure']}`  ",
        f"**Computed Public Launch:** `{computed['computed_public_launch']}`  ",
        "**Repository / Branch:** `atharva-pawar-dev/maharashtra-scheme-navigator` / `release/msn-last-shot-001`  ",
        f"**Evaluated HEAD Commit:** `{computed['head_commit']}`  ",
        "",
        "## Computed Gate Summary (from `release/GATES.yaml`)",
        "",
        "| Gate | State | Tested Commit SHA | Evidence / Reason / Blocker |",
        "|---|---|---|---|",
    ]
    for g in gates_doc.get("gates", []):
        ev_or_reason = (
            ", ".join(g.get("evidence", []))
            if g.get("state") == "PASS"
            else (
                f"{(g.get('blocker') or {}).get('blocker_owner_role')}: {(g.get('blocker') or {}).get('needed_action')}"
                if g.get("state") == "BLOCKED"
                else str(g.get("reason") or "")
            )
        )
        lines.append(
            f"| `{g.get('gate')}` | `{g.get('state')}` | `{g.get('tested_commit_sha')}` | {ev_or_reason} |"
        )
    with open(report_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate release/GATES.yaml and compute release decisions")
    parser.add_argument("--check-clean", action="store_true", help="Require clean git working tree")
    parser.add_argument("--write-report", action="store_true", help="Regenerate release/PUBLIC_RELEASE_CLOSURE_REPORT.md")
    args = parser.parse_args()

    res = validate_and_compute_gates(check_git_clean=args.check_clean)
    if args.write_report:
        gates_doc = yaml.safe_load((REPO_ROOT / "release" / "GATES.yaml").read_text(encoding="utf-8"))
        regenerate_closure_report(REPO_ROOT, res, gates_doc)

    print(json.dumps(res, indent=2))
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
