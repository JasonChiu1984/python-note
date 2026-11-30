from __future__ import annotations

import math
from typing import Iterable

from .config import ServiceConfig
from .domain import TRUSTED_STATUSES, CycleReport, Snapshot


class MemoryOutbox:
    def __init__(self) -> None:
        self.events: list[dict[str, object]] = []

    def publish(self, payload: dict[str, object]) -> None:
        self.events.append(payload)


def classify(snapshot: Snapshot, alarm_c: float) -> str | None:
    """回傳 fail-safe 原因；讀值可信且未超溫時回傳 None。"""
    if snapshot.status not in TRUSTED_STATUSES:
        return f"status:{snapshot.status}"
    value = snapshot.temperature_c
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        # NaN 與任何門檻比較都是 False，不先擋下就會被當成「正常」。
        return "invalid_reading"
    if value >= alarm_c:
        return "high_temperature"
    return None


class DeliveryCoordinator:
    def __init__(self, config: ServiceConfig, outbox: MemoryOutbox) -> None:
        self.config = config
        self.outbox = outbox
        self._processed_ids: set[str] = set()

    def run_cycle(self, snapshots: Iterable[Snapshot]) -> CycleReport:
        processed_count = 0
        duplicate_count = 0
        alarm_count = 0
        reasons: list[tuple[str, str]] = []

        items = list(snapshots)
        batch = items[: self.config.max_batch_size]
        deferred = tuple(items[self.config.max_batch_size :])

        for snapshot in batch:
            if snapshot.message_id in self._processed_ids:
                duplicate_count += 1
                continue

            reason = classify(snapshot, self.config.temperature_alarm_c)
            trusted = reason in (None, "high_temperature")
            self.outbox.publish(
                {
                    "kind": "device.snapshot.accepted" if trusted else "device.snapshot.fail_safe",
                    "site_name": self.config.site_name,
                    "device_id": snapshot.device_id,
                    "message_id": snapshot.message_id,
                    "temperature_c": snapshot.temperature_c,
                    "status": snapshot.status,
                    "alarm": reason == "high_temperature",
                    "fail_safe_reason": reason,
                }
            )
            # publish 成功後才記錄已處理；publish 拋例外時，下一輪重送不會被誤判為重複。
            self._processed_ids.add(snapshot.message_id)
            processed_count += 1
            if reason == "high_temperature":
                alarm_count += 1
            if reason is not None:
                reasons.append((snapshot.device_id, reason))

        return CycleReport(
            site_name=self.config.site_name,
            processed_count=processed_count,
            duplicate_count=duplicate_count,
            alarm_count=alarm_count,
            fail_safe_devices=tuple(dict.fromkeys(device for device, _ in reasons)),
            deferred=deferred,
            fail_safe_reasons=tuple(reasons),
        )


def build_release_evidence(report: CycleReport) -> dict[str, object]:
    evidence: dict[str, object] = {
        "site_name": report.site_name,
        "processed_count": report.processed_count,
        "duplicate_count": report.duplicate_count,
        "alarm_count": report.alarm_count,
        "deferred_count": report.deferred_count,
        "fail_safe_devices": list(report.fail_safe_devices),
        "fail_safe_reasons": [list(item) for item in report.fail_safe_reasons],
    }
    evidence["release_gate"] = "pass" if report.processed_count >= 1 else "hold"
    if report.fail_safe_devices:
        evidence["operator_action"] = "notify_and_hold_fail_safe_devices"
    elif report.deferred_count:
        evidence["operator_action"] = "resend_deferred_snapshots"
    else:
        evidence["operator_action"] = "continue_monitoring"
    return evidence
