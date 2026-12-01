from __future__ import annotations

from datetime import date
import json
from pathlib import Path
import tempfile
import unittest

from architecture_governance.policy import GovernanceError, evaluate_governance, render_report


FIXTURE = Path(__file__).resolve().parents[1]
AS_OF = date(2026, 11, 30)

ADR_OK = "## ADR-001\n- context: x\n- decision: y\n- tradeoff: z\n- replacement_trigger: t\n"
OWNERS_OK = {
    "domain": "team-domain",
    "application": "team-core",
    "adapters": "team-integrations",
    "interfaces": "team-platform",
    "legacy_gateway": "team-core",
}
RULES_OK = {
    "domain": [],
    "application": ["domain"],
    "adapters": ["application", "domain"],
    "interfaces": ["application", "domain"],
    "legacy_gateway": ["application"],
}
DEPRECATIONS_OK = [
    {"component": "legacy_gateway.run", "replacement": "gateway_service.start", "sunset_date": "2027-03-31"}
]


def write_fixture(
    base: Path,
    *,
    adr: str = ADR_OK,
    owners: object = OWNERS_OK,
    rules: object = RULES_OK,
    deprecations: object = DEPRECATIONS_OK,
) -> Path:
    (base / "architecture_decisions.md").write_text(adr, encoding="utf-8")
    (base / "module_ownership.json").write_text(json.dumps(owners), encoding="utf-8")
    (base / "import_rules.json").write_text(json.dumps(rules), encoding="utf-8")
    (base / "deprecations.json").write_text(json.dumps(deprecations), encoding="utf-8")
    return base


class ArchitectureGovernanceTests(unittest.TestCase):
    def assert_rejected(self, message: str, **overrides: object) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = write_fixture(Path(tmp), **overrides)
            with self.assertRaises(GovernanceError) as caught:
                evaluate_governance(base, as_of=AS_OF)
            self.assertIn(message, str(caught.exception))

    def test_report_generation(self) -> None:
        report = evaluate_governance(FIXTURE, as_of=AS_OF)
        self.assertTrue(report["evidence"]["governance_passed"])
        self.assertEqual(report["evidence"]["adr_count"], 3)
        self.assertEqual(report["as_of"], "2026-11-30")
        self.assertEqual(report["deprecations"][0]["days_left"], 121)

    def test_render_report_writes_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "report.json"
            render_report(FIXTURE, output, as_of=AS_OF)
            self.assertIn('"governance_passed": true', output.read_text(encoding="utf-8"))

    def test_minimal_fixture_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report = evaluate_governance(write_fixture(Path(tmp)), as_of=AS_OF)
            self.assertEqual(report["evidence"]["adr_count"], 1)

    def test_missing_owner_is_rejected(self) -> None:
        self.assert_rejected("Ownership missing for module: application", owners={"domain": "team-domain"})

    def test_blank_owner_is_rejected(self) -> None:
        self.assert_rejected("Ownership missing for module: adapters", owners={**OWNERS_OK, "adapters": " "})

    def test_owner_for_unknown_module_is_rejected(self) -> None:
        self.assert_rejected("Ownership lists unknown module: reporting", owners={**OWNERS_OK, "reporting": "team-data"})

    def test_disallowed_import_is_rejected(self) -> None:
        self.assert_rejected(
            "Module adapters imports disallowed dependencies: application",
            rules={**RULES_OK, "adapters": ["domain"]},
        )

    def test_missing_rule_is_not_treated_as_empty_allowlist(self) -> None:
        rules = {key: value for key, value in RULES_OK.items() if key != "domain"}
        self.assert_rejected("Import rule missing for module: domain", rules=rules)

    def test_misspelled_rule_target_is_rejected(self) -> None:
        self.assert_rejected(
            "Import rule application allows unknown modules: domian",
            rules={**RULES_OK, "application": ["domain", "domian"]},
        )

    def test_rule_cycle_is_rejected(self) -> None:
        self.assert_rejected(
            "Import rules allow a cycle: adapters -> application -> adapters",
            rules={**RULES_OK, "application": ["domain", "adapters"]},
        )

    def test_missing_adr_fields_is_rejected(self) -> None:
        self.assert_rejected("missing fields: tradeoff, replacement_trigger", adr="## ADR-001\n- context: x\n- decision: y\n")

    def test_blank_adr_field_is_rejected(self) -> None:
        self.assert_rejected("missing fields: tradeoff", adr=ADR_OK.replace("- tradeoff: z", "- tradeoff:"))

    def test_expired_sunset_is_rejected_while_module_exists(self) -> None:
        expired = [{**DEPRECATIONS_OK[0], "sunset_date": "2026-08-31"}]
        self.assert_rejected("past sunset_date 2026-08-31 by 91 days", deprecations=expired)

    def test_invalid_sunset_date_is_rejected(self) -> None:
        self.assert_rejected("invalid sunset_date: 2026/08/31", deprecations=[{**DEPRECATIONS_OK[0], "sunset_date": "2026/08/31"}])

    def test_missing_deprecations_file_is_a_governance_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = write_fixture(Path(tmp))
            (base / "deprecations.json").unlink()
            with self.assertRaises(GovernanceError):
                evaluate_governance(base, as_of=AS_OF)


if __name__ == "__main__":
    unittest.main()
