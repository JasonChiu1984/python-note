from __future__ import annotations

from dataclasses import dataclass, field

# 設備自報的狀態。ok／warning 代表讀值可信；fault／offline 與任何未知字串都走 fail-safe。
TRUSTED_STATUSES = frozenset({"ok", "warning"})


@dataclass(frozen=True)
class Snapshot:
    device_id: str
    message_id: str
    temperature_c: float
    status: str


@dataclass(frozen=True)
class CycleReport:
    site_name: str
    processed_count: int
    duplicate_count: int
    alarm_count: int
    fail_safe_devices: tuple[str, ...] = field(default_factory=tuple)
    # 超過 max_batch_size 的快照不丟棄，留給下一輪；呼叫端必須重送。
    deferred: tuple[Snapshot, ...] = field(default_factory=tuple)
    # (device_id, reason)，reason 為 high_temperature、invalid_reading 或 status:<值>。
    fail_safe_reasons: tuple[tuple[str, str], ...] = field(default_factory=tuple)

    @property
    def deferred_count(self) -> int:
        return len(self.deferred)
