from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from .loader import LoadedConfig, expired_flags


def write_config_report(target: Path, loaded: LoadedConfig, *, as_of: date | None = None) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": loaded.config.schema_version,
        "precedence": loaded.precedence,
        "source_map": loaded.source_map,
        "effective_values": loaded.effective_values,
        "redacted_fields": sorted(loaded.redacted_fields),
    }
    if as_of is not None:
        # Enabled flags past expires_on are flag debt to review before release.
        payload["flag_check_date"] = as_of.isoformat()
        payload["expired_flags"] = expired_flags(loaded.config, as_of)
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
