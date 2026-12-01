from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from data_evolution_governance.migration import Checkpoint, backfill_records, preflight_check
from data_evolution_governance.models import LegacyReader, read_record
from data_evolution_governance.report import write_migration_report
from data_evolution_governance.testing import drift_record, sample_manifest, sample_records


class DataEvolutionGovernanceTests(unittest.TestCase):
    def test_read_record_supports_v1_payload(self) -> None:
        record = read_record(sample_records()[0])
        self.assertEqual(record.severity, "warning")
        self.assertEqual(record.schema_version, 2)

    def test_backfill_updates_checkpoint(self) -> None:
        checkpoint = Checkpoint()
        upgraded, summary = backfill_records(sample_records(), checkpoint=checkpoint, stop_after=2)
        self.assertEqual(summary.last_processed_id, 2)
        self.assertTrue(any(int(item.get("schema_version", 1)) == 2 for item in upgraded))

    def test_resume_skips_processed_records(self) -> None:
        checkpoint = Checkpoint(last_processed_id=2)
        _, summary = backfill_records(sample_records(), checkpoint=checkpoint)
        self.assertEqual(summary.skipped, 2)

    def test_preflight_detects_drift(self) -> None:
        issues = preflight_check(sample_records() + [drift_record()])
        self.assertEqual(len(issues), 1)
        self.assertIn("missing device_id", issues[0])

    def test_legacy_reader_can_read_upgraded_record(self) -> None:
        upgraded, _ = backfill_records(sample_records())
        legacy = LegacyReader().read(upgraded[0])
        self.assertEqual(legacy["level"], "warning")
        self.assertEqual(legacy["schema_version"], 1)

    def test_report_writes_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            _, summary = backfill_records(sample_records())
            target = Path(tmpdir) / "migration_report.json"
            write_migration_report(target, manifest=sample_manifest(), summary=summary, preflight_issues=[])
            payload = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(payload["manifest"]["to_version"], 2)
        self.assertTrue(payload["summary"]["rollback_validated"])

    def test_partial_run_keeps_unprocessed_records(self) -> None:
        records = sample_records()
        output, _ = backfill_records(records, checkpoint=Checkpoint(), stop_after=2)
        self.assertEqual(len(output), len(records))
        self.assertIs(output[2], records[2])

    def test_already_current_records_are_not_counted_as_upgraded(self) -> None:
        _, summary = backfill_records(sample_records())
        self.assertEqual((summary.upgraded, summary.already_current), (2, 1))

    def test_missing_or_invalid_record_id_is_drift(self) -> None:
        bad = [
            {"device_id": "x", "timestamp": "t", "value": 1.0},
            {"record_id": "A-7", "device_id": "x", "timestamp": "t", "value": 1.0},
        ]
        _, summary = backfill_records(bad)
        self.assertEqual((summary.skipped, summary.drifted), (0, 2))

    def test_resume_retries_drifted_ids(self) -> None:
        records = [{**drift_record(), "record_id": 1}, sample_records()[1]]
        checkpoint = Checkpoint()
        _, first = backfill_records(records, checkpoint=checkpoint)
        self.assertEqual((first.drifted, checkpoint.drifted_ids), (1, [1]))
        _, second = backfill_records(records, checkpoint=checkpoint)
        self.assertEqual((second.drifted, second.skipped), (1, 1))
        fixed = [{**records[0], "device_id": "boiler-09"}, records[1]]
        _, third = backfill_records(fixed, checkpoint=checkpoint)
        self.assertEqual((third.upgraded, third.drifted, checkpoint.drifted_ids), (1, 0, []))

    def test_v2_without_severity_is_drift(self) -> None:
        payload = {**sample_records()[2], "record_id": 4, "severity": " "}
        _, summary = backfill_records([payload])
        self.assertEqual(summary.drifted, 1)
        self.assertFalse(summary.rollback_validated)

    def test_report_blocks_contract_when_drifted(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            _, summary = backfill_records(sample_records() + [drift_record()])
            report = write_migration_report(
                Path(tmpdir) / "r.json", manifest=sample_manifest(), summary=summary, preflight_issues=[]
            )
        self.assertEqual(report["summary"]["drifted"], 1)
        self.assertFalse(report["contract_ready"])


if __name__ == "__main__":
    unittest.main()
