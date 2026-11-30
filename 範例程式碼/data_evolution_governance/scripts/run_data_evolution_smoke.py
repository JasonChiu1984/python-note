from __future__ import annotations

import json
import tempfile
from pathlib import Path

from data_evolution_governance.migration import Checkpoint, backfill_records, preflight_check
from data_evolution_governance.report import write_migration_report
from data_evolution_governance.testing import sample_manifest, sample_records


def main() -> None:
    records = sample_records()
    issues = preflight_check(records)
    if issues:
        raise SystemExit(f"unexpected preflight issues: {issues}")
    checkpoint = Checkpoint()
    first_pass, partial = backfill_records(records, checkpoint=checkpoint, stop_after=2)
    if len(first_pass) != len(records):
        raise SystemExit("partial run dropped unprocessed records")
    if partial.last_processed_id != 2:
        raise SystemExit("checkpoint did not advance to expected id")
    # 續跑直接吃上一輪的輸出：已處理的 id 會被跳過，第 3 筆才轉換。
    resumed, summary = backfill_records(first_pass, checkpoint=checkpoint)
    if summary.last_processed_id != 3 or not summary.rollback_validated:
        raise SystemExit("rollback validation failed")
    if not all(int(item.get("schema_version", 1)) == 2 for item in resumed):
        raise SystemExit("records were not upgraded")
    with tempfile.TemporaryDirectory() as tmpdir:
        report_path = Path(tmpdir) / "migration_report.json"
        report = write_migration_report(report_path, manifest=sample_manifest(), summary=summary, preflight_issues=issues)
        if json.loads(report_path.read_text(encoding="utf-8")) != report:
            raise SystemExit("migration report not written")
    if not report["contract_ready"]:
        raise SystemExit("contract condition not met")
    print("partial :", partial)
    print("resumed :", summary)
    print("report  :", json.dumps({"summary": report["summary"], "contract_ready": report["contract_ready"]}, ensure_ascii=False))
    print("data evolution smoke passed: compat + checkpoint + rollback + evidence")


if __name__ == "__main__":
    main()
