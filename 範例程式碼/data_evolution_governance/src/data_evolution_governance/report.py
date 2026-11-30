from __future__ import annotations

import json
from pathlib import Path

from .migration import MigrationManifest, MigrationSummary


def write_migration_report(
    path: Path,
    *,
    manifest: MigrationManifest,
    summary: MigrationSummary,
    preflight_issues: list[str],
) -> dict[str, object]:
    payload = {
        "manifest": {
            "from_version": manifest.from_version,
            "to_version": manifest.to_version,
            "expand_steps": list(manifest.expand_steps),
            "contract_condition": manifest.contract_condition,
        },
        "summary": {
            "upgraded": summary.upgraded,
            "already_current": summary.already_current,
            "skipped": summary.skipped,
            "drifted": summary.drifted,
            "last_processed_id": summary.last_processed_id,
            "rollback_validated": summary.rollback_validated,
        },
        "preflight_issues": preflight_issues,
        # manifest 的 contract_condition：舊版 reader 驗證通過、零漂移、預檢無問題。
        "contract_ready": summary.rollback_validated and summary.drifted == 0 and not preflight_issues,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload
