from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
from importlib import metadata
import json
import math
import os
from pathlib import Path
import py_compile
import subprocess
import sys
import tempfile
import tomllib
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def git_provenance() -> dict[str, object]:
    def git(*args: str) -> str:
        return subprocess.check_output(
            ["git", *args],
            cwd=ROOT,
            env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        ).strip()

    try:
        commit = git("rev-parse", "--verify", "HEAD^{commit}")
    except (OSError, subprocess.SubprocessError) as error:
        return {"commit": None, "worktree_dirty": None, "reason": type(error).__name__}
    try:
        return {"commit": commit, "worktree_dirty": bool(git("status", "--porcelain", "--", "."))}
    except (OSError, subprocess.SubprocessError) as error:
        return {"commit": commit, "worktree_dirty": None, "reason": type(error).__name__}


def write_json(path: Path, data: dict[str, object]) -> None:
    temporary = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", delete=False,
    )
    draft = Path(temporary.name)
    try:
        with temporary:
            json.dump(data, temporary, ensure_ascii=False, indent=2)
            temporary.write("\n")
        os.replace(draft, path)
    finally:
        draft.unlink(missing_ok=True)


def run_gate(evidence: dict[str, object], run_dir: Path, *, timeout: float, measured: bool) -> int:
    step = "import"
    try:
        sys.path.insert(0, str(ROOT / "src"))
        from ci_quality_gate import evaluate_gate

        step = "configuration"
        policy = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        step = "evaluation"
        report = evaluate_gate(
            ROOT,
            version=policy["project"]["version"],
            commit=str(evidence["commit"] or "unavailable"),
            timeout=timeout,
            coverage_dir=run_dir if measured else None,
        )
        result = report.to_dict()
        evidence.update(version=result["version"], results=result["results"])
        if report.passed:
            evidence.update(status="passed", stage="complete", reason=None)
            return 0
        blocked = next(check for check in report.results if check.blocking and not check.passed)
        timed_out = blocked.name.endswith("_timeout")
        evidence.update(status="timeout" if timed_out else "failed", stage=blocked.name, reason=blocked.detail)
        return 124 if timed_out else 1
    except (py_compile.PyCompileError, SyntaxError) as error:
        evidence.update(status="failed", stage="compile", reason=type(error).__name__)
        return 1
    except KeyboardInterrupt:
        evidence.update(status="interrupted", stage=step, reason="KeyboardInterrupt")
        return 130
    except Exception as error:
        evidence.update(status="failed", stage=step, reason=type(error).__name__)
        return 1


def cli() -> int:
    parser = argparse.ArgumentParser(description="Run the tutorial CI gate and save per-run evidence.")
    parser.add_argument("--output-dir", type=Path, default=ROOT, help="Parent of the evidence and manifest.")
    parser.add_argument("--timeout", type=float, default=60, help="Seconds allowed per test or coverage subprocess.")
    parser.add_argument("--measure-coverage", action="store_true", help="Require measured coverage using coverage.py.")
    args = parser.parse_args()
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout must be positive and finite")

    run_id = uuid4().hex
    created_at = utc_now()
    output = args.output_dir.resolve()
    run_dir = output / "ci-runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    provenance = git_provenance()
    try:
        coverage_version = metadata.version("coverage") if args.measure_coverage else None
    except metadata.PackageNotFoundError:
        coverage_version = None
    evidence = {
        "schema_version": 1, "run_id": run_id, "created_at": created_at,
        "command": [sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]],
        "cwd": str(ROOT), "python": sys.version, "coverage_version": coverage_version,
        "coverage_mode": "measured" if args.measure_coverage else "model",
        "commit": provenance["commit"], "git": provenance, "results": [],
    }
    exit_code = run_gate(evidence, run_dir, timeout=args.timeout, measured=args.measure_coverage)
    evidence.update(passed=exit_code == 0, exit_code=exit_code, finished_at=utc_now())
    report_path = run_dir / "ci_gate_evidence.json"
    write_json(report_path, evidence)
    files = [report_path]
    if (run_dir / "coverage.json").is_file():
        files.append(run_dir / "coverage.json")
    write_json(run_dir / "manifest.json", {
        "schema_version": 1, "run_id": run_id, "created_at": created_at,
        "commit": evidence["commit"], "command": evidence["command"],
        "python": evidence["python"], "coverage_version": coverage_version,
        "sha256": {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in files},
    })
    write_json(output / report_path.name, evidence)
    print(f"CI gate {evidence['status']} at {evidence['stage']}: {report_path}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(cli())
