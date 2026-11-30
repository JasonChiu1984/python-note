from __future__ import annotations

import math
from dataclasses import dataclass

from .profiling import BenchmarkResult, MemoryReport


@dataclass(frozen=True)
class PerformanceBudget:
    max_latency_ratio: float = 1.15
    max_peak_kib: float = 512.0

    def __post_init__(self) -> None:
        # NaN compares False with everything, so a NaN limit would pass any result.
        for name in ("max_latency_ratio", "max_peak_kib"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError(f"{name} must be a number")
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be a finite positive number")


@dataclass(frozen=True)
class BudgetDecision:
    passed: bool
    latency_ratio: float
    peak_kib: float
    notes: tuple[str, ...]


def _require_positive(label: str, value: float) -> None:
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{label} must be a finite positive number, got {value!r}")


def evaluate_budget(
    *,
    baseline: BenchmarkResult,
    candidate: BenchmarkResult,
    memory: MemoryReport,
    budget: PerformanceBudget,
) -> BudgetDecision:
    """Keyword-only: swapping baseline and candidate must not be possible silently."""
    _require_positive("baseline median", baseline.median_seconds)
    _require_positive("candidate median", candidate.median_seconds)
    if not math.isfinite(memory.peak_kib) or memory.peak_kib < 0:
        raise ValueError(f"peak memory must be finite and non-negative, got {memory.peak_kib!r}")
    if baseline.result_size != candidate.result_size:
        raise ValueError("baseline and candidate returned different result sizes")

    latency_ratio = candidate.median_seconds / baseline.median_seconds
    failures: list[str] = []
    if latency_ratio > budget.max_latency_ratio:
        failures.append(f"latency ratio {latency_ratio:.3f} exceeds {budget.max_latency_ratio:.3f}")
    if memory.peak_kib > budget.max_peak_kib:
        failures.append(f"peak memory {memory.peak_kib:.3f} KiB exceeds {budget.max_peak_kib:.3f} KiB")
    return BudgetDecision(
        passed=not failures,
        latency_ratio=round(latency_ratio, 3),
        peak_kib=memory.peak_kib,
        notes=tuple(failures) or ("performance budget passed",),
    )
