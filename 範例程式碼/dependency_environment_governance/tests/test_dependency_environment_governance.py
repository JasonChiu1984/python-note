from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from dependency_environment_governance.policy import GovernanceError, evaluate_governance, render_report


FIXTURE = Path(__file__).resolve().parents[1]


class DependencyEnvironmentGovernanceTests(unittest.TestCase):
    def test_report_generation(self) -> None:
        report = evaluate_governance(FIXTURE)
        self.assertTrue(report["evidence"]["governance_passed"])
        self.assertIn("fastapi", report["dependency_policy"]["prod_dependencies"])

    def test_render_report_writes_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "report.json"
            render_report(FIXTURE, output)
            self.assertTrue(output.exists())
            self.assertIn('"governance_passed": true', output.read_text(encoding="utf-8"))

    def test_dev_requirements_must_reference_prod(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "requirements.txt").write_text("fastapi==0.115.0\n", encoding="utf-8")
            (base / "requirements-dev.txt").write_text("pytest==8.3.3\n", encoding="utf-8")
            (base / "constraints.txt").write_text("fastapi==0.115.0\npytest==8.3.3\n", encoding="utf-8")
            with self.assertRaises(GovernanceError):
                evaluate_governance(base)

    def test_constraints_must_cover_all_packages(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "requirements.txt").write_text("fastapi==0.115.0\n", encoding="utf-8")
            (base / "requirements-dev.txt").write_text("-r requirements.txt\npytest==8.3.3\n", encoding="utf-8")
            (base / "constraints.txt").write_text("fastapi==0.115.0\n", encoding="utf-8")
            with self.assertRaises(GovernanceError):
                evaluate_governance(base)

    def test_unpinned_dependency_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "requirements.txt").write_text("fastapi>=0.115.0\n", encoding="utf-8")
            (base / "requirements-dev.txt").write_text("-r requirements.txt\npytest==8.3.3\n", encoding="utf-8")
            (base / "constraints.txt").write_text("fastapi==0.115.0\npytest==8.3.3\n", encoding="utf-8")
            with self.assertRaises(GovernanceError):
                evaluate_governance(base)

    def _write_pins(self, base: Path, prod: str, dev: str, constraints: str) -> None:
        (base / "requirements.txt").write_text(prod, encoding="utf-8")
        (base / "requirements-dev.txt").write_text("-r requirements.txt\n" + dev, encoding="utf-8")
        (base / "constraints.txt").write_text(constraints, encoding="utf-8")

    def test_constraints_must_match_production_version(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            self._write_pins(base, "fastapi==0.115.0\n", "", "fastapi==0.116.0\n")
            output = base / "report.json"
            with self.assertRaisesRegex(GovernanceError, r"requirements.txt pins fastapi==0.115.0; constraints.txt pins fastapi==0.116.0"):
                render_report(base, output)
            self.assertFalse(output.exists())

    def test_constraints_must_match_development_version(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            self._write_pins(base, "fastapi==0.115.0\n", "pytest==8.3.3\n", "fastapi==0.115.0\npytest==8.3.4\n")
            with self.assertRaisesRegex(GovernanceError, r"requirements-dev.txt pins pytest"):
                evaluate_governance(base)

    def test_distribution_names_are_normalized_for_pin_comparison(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            self._write_pins(base, "Factory_Math==1.2.0\n", "factory.math==1.2.0\n", "factory-math==1.2.0\n")
            self.assertTrue(evaluate_governance(base)["evidence"]["governance_passed"])

    def test_conflicting_duplicate_constraint_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            self._write_pins(base, "factory-math==1.2.0\n", "", "factory-math==1.2.0\nFactory_Math==1.3.0\n")
            with self.assertRaisesRegex(GovernanceError, r"constraints.txt has conflicting pins for factory-math"):
                evaluate_governance(base)

    def test_policy_deliberately_requires_same_version_spelling(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            self._write_pins(base, "factory-math==1.0\n", "", "factory-math==1.0.0\n")
            with self.assertRaisesRegex(GovernanceError, r"requirements.txt pins factory-math"):
                evaluate_governance(base)
