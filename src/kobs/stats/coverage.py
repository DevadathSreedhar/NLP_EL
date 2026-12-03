"""Vocabulary coverage targets, inverse queries, and log-spaced coverage curves."""

from __future__ import annotations

import numpy as np
from pydantic import BaseModel

COVERAGE_TARGETS: tuple[int, ...] = (10, 25, 50, 75, 80, 85, 90, 95, 98, 99)


class CoverageTargetRow(BaseModel):
    """Types and vocabulary percentage required to cover ``target_pct`` of tokens."""

    target_pct: int
    types_needed: int
    vocab_pct: float
    actual_coverage_pct: float


class CoveragePoint(BaseModel):
    """Single point on the downsampled coverage curve."""

    rank: int
    coverage_pct: float
    vocab_pct: float


class CoverageReport(BaseModel):
    """Full coverage analysis for a corpus/domain."""

    tokens: int
    types: int
    targets: list[CoverageTargetRow]
    curve: list[CoveragePoint]


def compute_coverage(
    freq_map: dict[str, int],
    max_points: int = 2000,
) -> CoverageReport:
    """Compute coverage targets (10..99%) and a log-spaced downsampled coverage curve."""
    if not freq_map:
        return CoverageReport(tokens=0, types=0, targets=[], curve=[])

    counts = np.sort(np.fromiter((c for c in freq_map.values() if c > 0), dtype=np.int64))[::-1]
    v = len(counts)
    n = int(counts.sum())
    if n == 0 or v == 0:
        return CoverageReport(tokens=0, types=0, targets=[], curve=[])

    cum = np.cumsum(counts)
    cov_pct = (cum / float(n)) * 100.0

    targets: list[CoverageTargetRow] = []
    for t in COVERAGE_TARGETS:
        idx = int(np.searchsorted(cov_pct, float(t), side="left"))
        idx = min(idx, v - 1)
        types_needed = idx + 1
        targets.append(
            CoverageTargetRow(
                target_pct=t,
                types_needed=types_needed,
                vocab_pct=round((types_needed / v) * 100.0, 4),
                actual_coverage_pct=round(float(cov_pct[idx]), 4),
            )
        )

    # Log-spaced rank sampling capped at max_points
    if v <= max_points:
        indices = np.arange(v, dtype=np.int64)
    else:
        raw_idx = np.unique(np.geomspace(1, v, num=max_points).astype(np.int64) - 1)
        if raw_idx[-1] != v - 1:
            raw_idx = np.append(raw_idx, v - 1)
        indices = raw_idx

    curve = [
        CoveragePoint(
            rank=int(i + 1),
            coverage_pct=round(float(cov_pct[i]), 4),
            vocab_pct=round(((int(i) + 1) / v) * 100.0, 4),
        )
        for i in indices
    ]

    return CoverageReport(tokens=n, types=v, targets=targets, curve=curve)


def coverage_for_top_n(freq_map: dict[str, int], top_n: int) -> dict[str, float | int]:
    """Inverse query: given top N types, return token coverage % and vocab %."""
    if not freq_map or top_n <= 0:
        return {"top_n": top_n, "coverage_pct": 0.0, "vocab_pct": 0.0}
    counts = np.sort(np.fromiter((c for c in freq_map.values() if c > 0), dtype=np.int64))[::-1]
    v = len(counts)
    n = int(counts.sum())
    k = min(top_n, v)
    covered = int(counts[:k].sum())
    return {
        "top_n": k,
        "coverage_pct": round((covered / n) * 100.0, 4) if n > 0 else 0.0,
        "vocab_pct": round((k / v) * 100.0, 4) if v > 0 else 0.0,
    }


def types_for_target_pct(freq_map: dict[str, int], target_pct: float) -> dict[str, float | int]:
    """Inverse query: given target coverage %, return minimum number of types required."""
    if not freq_map or target_pct <= 0.0:
        return {"target_pct": target_pct, "types_needed": 0, "vocab_pct": 0.0}
    counts = np.sort(np.fromiter((c for c in freq_map.values() if c > 0), dtype=np.int64))[::-1]
    v = len(counts)
    n = int(counts.sum())
    cov = (np.cumsum(counts) / float(n)) * 100.0
    idx = min(int(np.searchsorted(cov, min(target_pct, 100.0), side="left")), v - 1)
    k = idx + 1
    return {
        "target_pct": target_pct,
        "types_needed": k,
        "vocab_pct": round((k / v) * 100.0, 4) if v > 0 else 0.0,
        "actual_coverage_pct": round(float(cov[idx]), 4),
    }
