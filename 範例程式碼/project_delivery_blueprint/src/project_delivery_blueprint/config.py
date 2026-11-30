from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Mapping

KNOWN_KEYS = frozenset(
    {"site_name", "poll_interval_seconds", "temperature_alarm_c", "max_batch_size"}
)


def _int(values: Mapping[str, str], key: str, default: str) -> int:
    raw = values.get(key, default)
    try:
        return int(raw)
    except (TypeError, ValueError):
        raise ValueError(f"{key} must be an integer, got {raw!r}") from None


@dataclass(frozen=True)
class ServiceConfig:
    site_name: str
    poll_interval_seconds: int = 15
    temperature_alarm_c: float = 45.0
    max_batch_size: int = 50

    @classmethod
    def from_mapping(cls, values: Mapping[str, str]) -> "ServiceConfig":
        unknown = sorted(set(values) - KNOWN_KEYS)
        if unknown:
            # 拼錯的鍵（例如 temperature_alarm）若被忽略，就會悄悄改用預設門檻。
            raise ValueError(f"unknown config keys: {', '.join(unknown)}")

        site_name = values.get("site_name", "").strip()
        if not site_name:
            raise ValueError("site_name is required")

        poll_interval = _int(values, "poll_interval_seconds", "15")
        if poll_interval < 1:
            raise ValueError("poll_interval_seconds must be >= 1")

        raw_alarm = values.get("temperature_alarm_c", "45.0")
        try:
            alarm_c = float(raw_alarm)
        except (TypeError, ValueError):
            raise ValueError(f"temperature_alarm_c must be a number, got {raw_alarm!r}") from None
        if not math.isfinite(alarm_c):
            # float("nan") 合法，但任何 x >= nan 都是 False：告警永遠不會觸發。
            raise ValueError("temperature_alarm_c must be finite")

        max_batch_size = _int(values, "max_batch_size", "50")
        if max_batch_size < 1:
            raise ValueError("max_batch_size must be >= 1")

        return cls(
            site_name=site_name,
            poll_interval_seconds=poll_interval,
            temperature_alarm_c=alarm_c,
            max_batch_size=max_batch_size,
        )
