from __future__ import annotations

from dataclasses import dataclass, field

from .models import DataEvolutionError, LegacyReader, read_record


@dataclass(frozen=True)
class MigrationManifest:
    from_version: int
    to_version: int
    expand_steps: tuple[str, ...]
    contract_condition: str


@dataclass
class Checkpoint:
    last_processed_id: int = 0
    # 已越過但轉換失敗的 id：續跑時要重試並重新計入 drifted，
    # 否則第二輪報告會變成「零漂移」，誤放行 contract。
    drifted_ids: list[int] = field(default_factory=list)


@dataclass(frozen=True)
class MigrationSummary:
    upgraded: int
    already_current: int
    skipped: int
    drifted: int
    last_processed_id: int
    rollback_validated: bool


def preflight_check(records: list[dict[str, object]]) -> list[str]:
    issues: list[str] = []
    required = {"record_id", "device_id", "timestamp", "value"}
    for payload in records:
        missing = sorted(required - payload.keys())
        if missing:
            issues.append(f"record {payload.get('record_id', 'unknown')}: missing {','.join(missing)}")
    return issues


def apply_expand(payload: dict[str, object]) -> dict[str, object]:
    record = read_record(payload)
    expanded = record.to_payload()
    expanded["schema_version"] = 2
    expanded["severity"] = record.severity
    expanded["device_group"] = record.device_group
    return expanded


def _record_id(payload: dict[str, object]) -> int | None:
    """取出正整數 record_id；缺少或格式錯誤回傳 None（算 drift，不可當成 0 跳過）。"""
    raw = payload.get("record_id")
    if isinstance(raw, bool) or not isinstance(raw, (int, str)):
        return None
    try:
        record_id = int(raw)
    except ValueError:
        return None
    return record_id if record_id > 0 else None


def rollback_view_matches(item: dict[str, object]) -> bool:
    """舊版 reader 讀升版後的資料，必須得到相同的識別欄位、數值與等級。"""
    try:
        legacy = LegacyReader().read(item)
    except (KeyError, TypeError, ValueError):
        return False
    return (
        legacy["level"] == item.get("severity")
        and legacy["record_id"] == item.get("record_id")
        and legacy["device_id"] == item.get("device_id")
        and legacy["value"] == item.get("value")
    )


def backfill_records(
    records: list[dict[str, object]],
    *,
    checkpoint: Checkpoint | None = None,
    stop_after: int | None = None,
) -> tuple[list[dict[str, object]], MigrationSummary]:
    """依 record_id 遞增順序回填。

    回傳的 output 一定與 records 等長、同順序：stop_after 提前結束時，
    尚未處理的資料原樣附在後面，呼叫端把 output 寫回也不會遺失資料。
    """
    active_checkpoint = checkpoint if checkpoint is not None else Checkpoint()
    retry_ids = set(active_checkpoint.drifted_ids)
    still_drifted: list[int] = []
    upgraded = 0
    already_current = 0
    skipped = 0
    drifted = 0
    output: list[dict[str, object]] = []
    converted: list[dict[str, object]] = []
    processed_in_run = 0
    for index, payload in enumerate(records):
        if stop_after is not None and processed_in_run >= stop_after:
            output.extend(records[index:])
            break
        record_id = _record_id(payload)
        if record_id is None:
            drifted += 1
            output.append(payload)
            continue
        if record_id <= active_checkpoint.last_processed_id and record_id not in retry_ids:
            output.append(payload)
            skipped += 1
            continue
        try:
            expanded = apply_expand(payload)
        except (KeyError, TypeError, ValueError, DataEvolutionError):
            drifted += 1
            still_drifted.append(record_id)
            output.append(payload)
        else:
            output.append(expanded)
            converted.append(expanded)
            if int(payload.get("schema_version", 1)) == 2:
                already_current += 1
            else:
                upgraded += 1
        retry_ids.discard(record_id)
        active_checkpoint.last_processed_id = max(active_checkpoint.last_processed_id, record_id)
        processed_in_run += 1
    # 本輪沒碰到的舊漂移 id（例如 stop_after 提前結束）要保留，下一輪繼續重試。
    active_checkpoint.drifted_ids = sorted(retry_ids.union(still_drifted))
    # 只驗本輪轉換出的資料；本輪什麼都沒轉換時沒有證據，回報 False 而不是空集合的 True。
    rollback_validated = bool(converted) and all(rollback_view_matches(item) for item in converted)
    return output, MigrationSummary(
        upgraded=upgraded,
        already_current=already_current,
        skipped=skipped,
        drifted=drifted,
        last_processed_id=active_checkpoint.last_processed_id,
        rollback_validated=rollback_validated,
    )
