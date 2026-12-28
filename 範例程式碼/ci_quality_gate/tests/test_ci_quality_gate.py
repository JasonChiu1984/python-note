from __future__ import annotations

import json
from pathlib import Path
import py_compile
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from ci_quality_gate.checks import (
    CheckResult,
    GateReport,
    build_release_evidence,
    check_coverage_policy,
    check_runtime_matrix,
    check_workflow_contract,
    evaluate_gate,
    measure_coverage,
    run_py_compile,
    run_unittest,
)
from ci_quality_gate.pipeline import CIJob, Pipeline


class QualityGateTests(unittest.TestCase):
    def test_coverage_policy_blocks_low_coverage(self) -> None:
        result = check_coverage_policy(covered_items=7, total_items=10, floor=80)
        self.assertFalse(result.passed)
        self.assertTrue(result.blocking)

    def test_runtime_matrix_marks_beta_non_blocking(self) -> None:
        stable, beta = check_runtime_matrix("3.14", "3.15-dev")
        self.assertTrue(stable.passed)
        self.assertTrue(beta.passed)
        self.assertFalse(beta.blocking)

    def test_gate_report_allows_non_blocking_failure(self) -> None:
        report = GateReport(
            version="0.1.0",
            commit="abc123",
            results=(
                CheckResult("unit", True, "ok"),
                CheckResult("beta", False, "preview failed", blocking=False),
            ),
        )
        self.assertTrue(report.passed)

    def test_release_evidence_is_json(self) -> None:
        report = GateReport(version="0.1.0", commit="abc123", results=(CheckResult("unit", True, "ok"),))
        evidence = build_release_evidence(report)
        self.assertIn('"passed": true', evidence)
        self.assertIn('"commit": "abc123"', evidence)

    def test_workflow_contract_detects_required_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "python-ci.yml"
            path.write_text("pull_request\npush\nworkflow_dispatch\n3.14\n3.15-dev\ncompile\ntest\n", encoding="utf-8")
            self.assertTrue(check_workflow_contract(path).passed)

    def test_pipeline_stops_on_blocking_failure(self) -> None:
        jobs = [
            CIJob("compile", lambda: CheckResult("compile", False, "syntax error"), blocking=True),
            CIJob("test", lambda: CheckResult("test", True, "should not run"), blocking=True),
        ]
        results = Pipeline(jobs).run()
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].name, "compile")

    def test_invalid_syntax_surfaces_a_compile_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "invalid.py"
            path.write_text("def invalid(\n", encoding="utf-8")
            with self.assertRaises(py_compile.PyCompileError):
                run_py_compile([path])

    def test_unittest_rejects_empty_test_discovery_and_nonzero_exit(self) -> None:
        for completed in (
            subprocess.CompletedProcess([], 0, "", "Ran 0 tests\nOK\n"),
            subprocess.CompletedProcess([], 1, "", "Ran 1 test\nFAILED (failures=1)\n"),
        ):
            with self.subTest(completed=completed), patch(
                "ci_quality_gate.checks.subprocess.run", return_value=completed,
            ):
                self.assertFalse(run_unittest(Path(".")).passed)

    def test_unittest_reports_timeout(self) -> None:
        with patch("ci_quality_gate.checks.subprocess.run", side_effect=subprocess.TimeoutExpired("test", 1)):
            result = run_unittest(Path("."), timeout=1)
        self.assertEqual(result.name, "unittest_timeout")
        self.assertFalse(result.passed)

    def test_measured_coverage_keeps_the_report_when_below_floor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = root / "coverage.json"
            report.write_text(json.dumps({"totals": {"percent_covered": 71.5}}), encoding="utf-8")
            completed = subprocess.CompletedProcess([], 2, "", "")
            with patch("ci_quality_gate.checks.subprocess.run", return_value=completed):
                result = measure_coverage(root, root, timeout=1)
            self.assertFalse(result.passed)
            self.assertIn("71.50%", result.detail)
            self.assertTrue(report.is_file())

    def test_measured_coverage_reports_unavailable_and_timeout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            completed = subprocess.CompletedProcess([], 1, "", "")
            with patch("ci_quality_gate.checks.subprocess.run", return_value=completed):
                self.assertFalse(measure_coverage(root, root, timeout=1).passed)
            with patch("ci_quality_gate.checks.subprocess.run", side_effect=subprocess.TimeoutExpired("coverage", 1)):
                self.assertEqual(measure_coverage(root, root, timeout=1).name, "coverage_timeout")

    def test_gate_uses_actual_coverage_in_measured_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workflow = root / ".github" / "workflows" / "python-ci.yml"
            workflow.parent.mkdir(parents=True)
            workflow.write_text("pull_request push workflow_dispatch 3.14 3.15 compile test", encoding="utf-8")
            (root / "coverage.json").write_text(
                json.dumps({"totals": {"percent_covered": 84}}), encoding="utf-8",
            )
            test_result = subprocess.CompletedProcess([], 0, "", "Ran 1 test\nOK\n")
            coverage_result = subprocess.CompletedProcess([], 0, "", "")
            with patch("ci_quality_gate.checks.subprocess.run", side_effect=[test_result, coverage_result]) as run:
                report = evaluate_gate(root, "0.1.0", "abc123", coverage_dir=root)
            self.assertTrue(report.passed)
            self.assertIn("coverage", run.call_args_list[0].args[0])
            self.assertIn("measured_coverage", [check.name for check in report.results])
            self.assertNotIn("coverage_policy", [check.name for check in report.results])

    def test_gate_preserves_test_failure_as_the_blocking_result(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, patch(
            "ci_quality_gate.checks.subprocess.run",
            return_value=subprocess.CompletedProcess([], 1, "", "FAILED\n"),
        ):
            report = evaluate_gate(Path(tmp), "0.1.0", "abc123")
        self.assertFalse(report.passed)
        self.assertEqual([check.name for check in report.results], ["py_compile", "unittest"])


if __name__ == "__main__":
    unittest.main()
