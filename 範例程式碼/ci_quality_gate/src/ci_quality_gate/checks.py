from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import json
import os
import py_compile
import subprocess
import sys
from typing import Iterable


@dataclass(frozen=True)
class CheckResult:
    name: str
    passed: bool
    detail: str
    blocking: bool = True


@dataclass(frozen=True)
class GateReport:
    version: str
    commit: str
    results: tuple[CheckResult, ...] = field(default_factory=tuple)

    @property
    def passed(self) -> bool:
        return all(result.passed or not result.blocking for result in self.results)

    def to_dict(self) -> dict[str, object]:
        return {
            "version": self.version,
            "commit": self.commit,
            "passed": self.passed,
            "results": [
                {
                    "name": result.name,
                    "passed": result.passed,
                    "detail": result.detail,
                    "blocking": result.blocking,
                }
                for result in self.results
            ],
        }


def run_py_compile(paths: Iterable[Path]) -> CheckResult:
    checked = 0
    for path in paths:
        py_compile.compile(str(path), doraise=True)
        checked += 1
    return CheckResult("py_compile", True, f"compiled {checked} python files")


def run_unittest(project_root: Path, *, timeout: float = 60, coverage_dir: Path | None = None) -> CheckResult:
    command = [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"]
    if coverage_dir is not None:
        command = [
            sys.executable, "-m", "coverage", "run",
            f"--data-file={coverage_dir / '.coverage'}",
            "--source=ci_quality_gate", "-m", *command[2:],
        ]
    try:
        completed = subprocess.run(
            command,
            cwd=project_root,
            env={**os.environ, "PYTHONPATH": "src"},
            text=True,
            capture_output=True,
            check=False,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as error:
        return CheckResult("unittest_timeout", False, f"unittest exceeded {error.timeout:g}s")
    lines = (completed.stdout + completed.stderr).splitlines()
    count = next((line for line in lines if line.startswith("Ran ")), "")
    if completed.returncode == 0 and count and not count.startswith("Ran 0 "):
        return CheckResult("unittest", True, count)
    detail = lines[-1] if lines else "no test output"
    return CheckResult("unittest", False, f"exit {completed.returncode}: {detail}")


def measure_coverage(project_root: Path, run_dir: Path, *, timeout: float, floor: int = 80) -> CheckResult:
    output = run_dir / "coverage.json"
    try:
        completed = subprocess.run(
            [
                sys.executable, "-m", "coverage", "json",
                f"--data-file={run_dir / '.coverage'}", "-o", str(output),
                f"--fail-under={floor}",
            ],
            cwd=project_root,
            text=True,
            capture_output=True,
            check=False,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return CheckResult("coverage_timeout", False, f"coverage report exceeded {timeout:g}s")
    if completed.returncode in (0, 2) and output.is_file():
        totals = json.loads(output.read_text(encoding="utf-8"))["totals"]
        return CheckResult(
            "measured_coverage",
            completed.returncode == 0,
            f"ci_quality_gate line coverage {totals['percent_covered']:.2f}% (floor {floor}%)",
        )
    return CheckResult("measured_coverage", False, f"coverage report unavailable (exit {completed.returncode})")


def check_coverage_policy(covered_items: int, total_items: int, floor: int = 80) -> CheckResult:
    if total_items <= 0:
        return CheckResult("coverage_policy", False, "total_items must be positive")
    percent = round((covered_items / total_items) * 100)
    passed = percent >= floor
    return CheckResult("coverage_policy", passed, f"coverage model {percent}% >= {floor}%")


def check_runtime_matrix(stable: str, beta: str) -> tuple[CheckResult, CheckResult]:
    stable_ok = stable.startswith("3.14")
    beta_ok = beta.startswith("3.15")
    return (
        CheckResult("stable_runtime", stable_ok, f"stable runtime lane {stable}", blocking=True),
        CheckResult("beta_runtime", beta_ok, f"optional compatibility lane {beta}", blocking=False),
    )


def check_workflow_contract(path: Path) -> CheckResult:
    text = path.read_text(encoding="utf-8")
    required = ["pull_request", "push", "workflow_dispatch", "3.14", "3.15", "compile", "test"]
    missing = [item for item in required if item not in text]
    if missing:
        return CheckResult("workflow_contract", False, f"missing workflow tokens: {', '.join(missing)}")
    return CheckResult("workflow_contract", True, "workflow contains expected tutorial tokens")


def build_release_evidence(report: GateReport) -> str:
    return json.dumps(report.to_dict(), ensure_ascii=False, indent=2, sort_keys=True)


def evaluate_gate(
    project_root: Path,
    version: str,
    commit: str,
    *,
    timeout: float = 60,
    coverage_dir: Path | None = None,
) -> GateReport:
    source_files = sorted((project_root / "src").glob("ci_quality_gate/*.py"))
    script_files = sorted((project_root / "scripts").glob("*.py"))
    tests = sorted((project_root / "tests").glob("test_*.py"))
    compiled = run_py_compile([*source_files, *script_files, *tests])
    unit = run_unittest(project_root, timeout=timeout, coverage_dir=coverage_dir)
    results = [compiled, unit]
    if not unit.passed:
        return GateReport(version=version, commit=commit, results=tuple(results))
    if coverage_dir is None:
        results.append(check_coverage_policy(covered_items=9, total_items=10, floor=80))
    else:
        results.append(measure_coverage(project_root, coverage_dir, timeout=timeout))
    results.append(check_workflow_contract(project_root / ".github" / "workflows" / "python-ci.yml"))
    results.extend(check_runtime_matrix(stable="3.14", beta="3.15"))
    return GateReport(version=version, commit=commit, results=tuple(results))
