from __future__ import annotations

import math
from dataclasses import dataclass

from .profiling import BenchmarkResult, MemoryReport


def _require_finite(label: str, value: float, *, allow_zero: bool = False) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{label} must be a number")
    if not math.isfinite(value) or value < 0 or (not allow_zero and value == 0):
        boundary = "non-negative" if allow_zero else "positive"
        raise ValueError(f"{label} must be finite and {boundary}")


@dataclass(frozen=True)
class PerformanceBudget:
    max_latency_ratio: float = 1.15
    max_peak_kib: float = 512.0

    def __post_init__(self) -> None:
        # NaN would make a threshold comparison false and conceal a failure.
        _require_finite("max_latency_ratio", self.max_latency_ratio)
        _require_finite("max_peak_kib", self.max_peak_kib)


@dataclass(frozen=True)
class BudgetDecision:
    passed: bool
    latency_ratio: float
    peak_kib: float
    notes: tuple[str, ...]


def evaluate_budget(
    baseline: BenchmarkResult,
    candidate: BenchmarkResult,
    memory: MemoryReport,
    budget: PerformanceBudget,
) -> BudgetDecision:
    _require_finite("baseline median", baseline.median_seconds)
    _require_finite("candidate median", candidate.median_seconds)
    _require_finite("peak memory", memory.peak_kib, allow_zero=True)
    latency_ratio = candidate.median_seconds / baseline.median_seconds
    notes: list[str] = []
    if latency_ratio > budget.max_latency_ratio:
        notes.append(f"latency ratio {latency_ratio:.3f} exceeds {budget.max_latency_ratio:.3f}")
    if memory.peak_kib > budget.max_peak_kib:
        notes.append(f"peak memory {memory.peak_kib:.3f} KiB exceeds {budget.max_peak_kib:.3f} KiB")
    if not notes:
        notes.append("performance budget passed")
    return BudgetDecision(
        passed=not any("exceeds" in note for note in notes),
        latency_ratio=round(latency_ratio, 3),
        peak_kib=memory.peak_kib,
        notes=tuple(notes),
    )
