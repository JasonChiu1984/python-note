from __future__ import annotations

from collections import deque
from dataclasses import asdict
from typing import Callable

from .models import DomainEvent, EventEnvelope, OutboxEntry, ReliabilityReport


class FakeBroker:
    def __init__(self, publish_results: list[bool] | None = None) -> None:
        self.publish_results = deque(publish_results or [])
        self.published: list[EventEnvelope] = []

    def publish(self, envelope: EventEnvelope) -> None:
        result = self.publish_results.popleft() if self.publish_results else True
        if not result:
            raise RuntimeError("broker publish failed")
        self.published.append(envelope)


class IdempotentConsumer:
    def __init__(self, handler: Callable[[EventEnvelope], None]) -> None:
        self.handler = handler
        self.processed_event_ids: set[str] = set()
        self.handled: list[str] = []
        self.duplicate_skips = 0

    def consume(self, envelope: EventEnvelope) -> bool:
        if envelope.event_id in self.processed_event_ids:
            self.duplicate_skips += 1
            return False
        self.handler(envelope)
        self.processed_event_ids.add(envelope.event_id)
        self.handled.append(envelope.event_id)
        return True


class InMemoryEventStore:
    def __init__(self) -> None:
        self.pending: list[OutboxEntry] = []
        self.dlq: list[OutboxEntry] = []

    def record_change(self, event: DomainEvent) -> None:
        self.pending.append(OutboxEntry(event=event))


def _positive_int(name: str, value: object) -> int:
    # bool 是 int 的子類別，True 會被當成 1，要先排除。
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer, got {value!r}")
    return value


def _describe(exc: Exception) -> str:
    return f"{type(exc).__name__}: {exc}"


class EventPipeline:
    def __init__(
        self,
        broker: FakeBroker,
        consumer: IdempotentConsumer,
        *,
        max_delivery_attempts: int = 3,
        dispatch_batch_size: int = 50,
    ) -> None:
        self.store = InMemoryEventStore()
        self.broker = broker
        self.consumer = consumer
        self.max_delivery_attempts = _positive_int("max_delivery_attempts", max_delivery_attempts)
        self.dispatch_batch_size = _positive_int("dispatch_batch_size", dispatch_batch_size)
        self.report = ReliabilityReport()

    def enqueue_change(self, event: DomainEvent) -> None:
        self.store.record_change(event)

    def _to_envelope(self, event: DomainEvent) -> EventEnvelope:
        return EventEnvelope(
            event_id=event.event_id,
            stream_key=event.stream_key,
            event_type=event.event_type,
            version=event.version,
            payload=event.payload,
        )

    def blocked_streams(self) -> set[str]:
        """DLQ 裡還有事件的 stream：後續事件要等 replay 完成才可送出。"""
        return {entry.event.stream_key for entry in self.store.dlq}

    def dispatch_pending(self) -> None:
        remaining: list[OutboxEntry] = []
        blocked = self.blocked_streams()
        for entry in self.store.pending[: self.dispatch_batch_size]:
            if entry.event.stream_key in blocked:
                # 同一 stream 前面的事件還沒成功，先送後面的會亂序。
                self.report.held_for_order += 1
                remaining.append(entry)
                continue
            envelope = self._to_envelope(entry.event)
            try:
                self.broker.publish(envelope)
            except Exception as exc:
                self.report.publish_failures += 1
                self._record_failure(entry, exc, remaining)
                blocked.add(entry.event.stream_key)
                continue
            self.report.dispatched += 1
            if not self._consume_entry(entry, envelope, remaining):
                blocked.add(entry.event.stream_key)
        remaining.extend(self.store.pending[self.dispatch_batch_size :])
        self.store.pending = remaining
        self._sync_report()

    def _record_failure(self, entry: OutboxEntry, exc: Exception, remaining: list[OutboxEntry]) -> None:
        entry.delivery_attempts += 1
        entry.last_error = _describe(exc)
        if entry.delivery_attempts >= self.max_delivery_attempts:
            self.store.dlq.append(entry)
        else:
            remaining.append(entry)

    def _consume_entry(self, entry: OutboxEntry, envelope: EventEnvelope, remaining: list[OutboxEntry]) -> bool:
        try:
            consumed = self.consumer.consume(envelope)
        except Exception as exc:
            # 任何 handler 例外都算這則訊息失敗；只接 RuntimeError 的話，
            # KeyError 之類的壞資料會讓 dispatcher 每輪崩潰，永遠進不了 DLQ。
            self.report.consume_failures += 1
            self._record_failure(entry, exc, remaining)
            return False
        if consumed:
            self.report.processed += 1
        return True

    def replay_dlq(self, index: int, replay_reason: str) -> None:
        if not isinstance(replay_reason, str) or not replay_reason.strip():
            raise ValueError("replay_reason is required for the audit trail")
        entry = self.store.dlq.pop(index)
        entry.replay_count += 1
        entry.last_error = None
        entry.delivery_attempts = 0
        envelope = self._to_envelope(entry.event)
        self.report.last_replay_reason = replay_reason
        try:
            consumed = self.consumer.consume(envelope)
        except Exception as exc:
            entry.last_error = _describe(exc)
            self.store.dlq.insert(index, entry)
            self.report.replay_failures += 1
            self._sync_report()
            return
        self.report.replayed += 1
        if consumed:
            self.report.processed += 1
        self._sync_report()

    def _sync_report(self) -> None:
        # 計數一律從實際狀態重算，避免直接呼叫 consumer.consume() 後報告停在舊值。
        self.report.duplicate_skips = self.consumer.duplicate_skips
        self.report.dlq_count = len(self.store.dlq)
        self.report.processed_event_ids = sorted(self.consumer.processed_event_ids)

    def snapshot_report(self) -> dict[str, object]:
        self._sync_report()
        data = asdict(self.report)
        data["pending_count"] = len(self.store.pending)
        data["blocked_streams"] = sorted(self.blocked_streams())
        data["handled_order"] = list(self.consumer.handled)
        return data
