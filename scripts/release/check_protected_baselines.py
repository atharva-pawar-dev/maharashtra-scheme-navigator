"""Protected baseline invariance checker verifying immutable catalogue SHA-256 and AST inventory (§11.4)."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
EXPECTED_CATALOGUE_LF_SHA256 = "b1a9d64303213df304dbc372ce401aedacc6887e2992e895954d84ba8ea2208b"
EXPECTED_TEST_INVENTORY_LF_SHA256 = "58947ed4078a958f4a755e8bff38c9d3db7069eb45a175238def755724f5a2c1"


def lf_sha256(path: Path) -> str:
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(raw).hexdigest()


def check_protected_baselines(repo_root: Path = REPO_ROOT, *, run_ast_script: bool = True) -> dict[str, Any]:
    errors: list[str] = []

    cat_path = repo_root / "data" / "catalogue" / "schemes.json"
    if not cat_path.exists():
        errors.append("Missing protected file: data/catalogue/schemes.json")
        cat_sha = ""
    else:
        cat_sha = lf_sha256(cat_path)
        if cat_sha != EXPECTED_CATALOGUE_LF_SHA256:
            errors.append(
                f"data/catalogue/schemes.json LF SHA-256 mismatch: {cat_sha} != {EXPECTED_CATALOGUE_LF_SHA256}"
            )

    inv_path = repo_root / "release" / "evidence" / "baseline" / "test_inventory.json"
    if not inv_path.exists():
        errors.append("Missing baseline file: release/evidence/baseline/test_inventory.json")
        inv_sha = ""
    else:
        inv_sha = lf_sha256(inv_path)
        if inv_sha != EXPECTED_TEST_INVENTORY_LF_SHA256:
            errors.append(
                f"release/evidence/baseline/test_inventory.json LF SHA-256 mismatch: {inv_sha} != {EXPECTED_TEST_INVENTORY_LF_SHA256}"
            )

    ast_rc = 0
    if run_ast_script and (repo_root / "scripts" / "ast_test_inventory.py").exists():
        res = subprocess.run(
            [sys.executable, str(repo_root / "scripts" / "ast_test_inventory.py")],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
        )
        ast_rc = res.returncode
        if ast_rc != 0:
            errors.append(f"ast_test_inventory.py failed (rc={ast_rc}): {res.stdout.strip()} {res.stderr.strip()}")

    return {
        "catalogue_lf_sha256": cat_sha,
        "test_inventory_lf_sha256": inv_sha,
        "ast_inventory_exit_code": ast_rc,
        "errors": errors,
        "passed": len(errors) == 0,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify protected catalogue and AST test inventory baselines")
    parser.add_argument("--no-ast-exec", action="store_true")
    parser.add_argument("--output-json", type=Path, default=None)
    args = parser.parse_args()

    res = check_protected_baselines(run_ast_script=not args.no_ast_exec)
    if args.output_json:
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(json.dumps(res, indent=2), encoding="utf-8")

    print(json.dumps(res, indent=2))
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
