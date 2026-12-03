"""Word-length and sentence-length distributions across codepoints, graphemes, and aksharas."""

from __future__ import annotations

import math
from collections import Counter
from typing import Literal

import numpy as np
from pydantic import BaseModel
from scipy import stats

from kobs.text.akshara import count_aksharas, count_codepoints, count_graphemes

LengthMetric = Literal["aksharas", "graphemes", "codepoints", "tokens"]


class LengthDistributionSummary(BaseModel):
    """Descriptive stats, percentiles, histogram, and log-normal KS test."""

    metric: str
    count: int
    mean: float
    median: float
    mode: int
    sd: float
    skew: float
    percentiles: dict[str, float]
    histogram: list[dict[str, float | int]]
    lognormal_mu: float
    lognormal_sigma: float
    lognormal_ks_stat: float
    lognormal_ks_pvalue: float


class AbbreviationLawReport(BaseModel):
    """Zipf's Law of Abbreviation: correlation between token frequency and length."""

    metric: str
    spearman_rho: float
    spearman_pvalue: float
    sample_points: list[dict[str, float | int | str]]


def _summarize_weighted_lengths(
    lengths: np.ndarray,
    weights: np.ndarray,
    metric_name: str,
    n_bins: int = 30,
) -> LengthDistributionSummary:
    if len(lengths) == 0 or int(weights.sum()) == 0:
        return LengthDistributionSummary(
            metric=metric_name,
            count=0,
            mean=0.0,
            median=0.0,
            mode=0,
            sd=0.0,
            skew=0.0,
            percentiles={},
            histogram=[],
            lognormal_mu=0.0,
            lognormal_sigma=0.0,
            lognormal_ks_stat=0.0,
            lognormal_ks_pvalue=1.0,
        )

    total_w = float(weights.sum())
    mean = float(np.sum(lengths * weights) / total_w)
    var = float(np.sum(weights * ((lengths - mean) ** 2)) / total_w)
    sd = math.sqrt(max(0.0, var))
    skew = (
        float(np.sum(weights * ((lengths - mean) ** 3)) / (total_w * (sd ** 3)))
        if sd > 1e-9
        else 0.0
    )

    # Sort by length for exact weighted median / percentiles / mode
    order = np.argsort(lengths)
    s_len = lengths[order]
    s_w = weights[order]
    cum_w = np.cumsum(s_w) / total_w

    def _wpct(q: float) -> float:
        idx = min(int(np.searchsorted(cum_w, q, side="left")), len(s_len) - 1)
        return float(s_len[idx])

    pcts = {
        "p5": _wpct(0.05),
        "p25": _wpct(0.25),
        "p50": _wpct(0.50),
        "p75": _wpct(0.75),
        "p90": _wpct(0.90),
        "p95": _wpct(0.95),
        "p99": _wpct(0.99),
    }

    # Mode
    mode_map: Counter[int] = Counter()
    for lv, wv in zip(lengths.tolist(), weights.tolist(), strict=True):
        mode_map[int(lv)] += int(wv)
    mode_val = mode_map.most_common(1)[0][0]

    # Histogram capped sensibly at p99 * 1.2 or max observed
    hi_edge = max(int(pcts["p99"] * 1.2), int(s_len[-1]))
    unique_ints = sorted(mode_map.keys())
    if len(unique_ints) <= n_bins and hi_edge <= 40:
        hist = [
            {"bin_start": k, "bin_end": k + 1, "count": mode_map[k], "density": round(mode_map[k] / total_w, 6)}
            for k in range(1, max(unique_ints) + 1)
        ]
    else:
        edges = np.linspace(float(s_len[0]), float(max(s_len[-1], s_len[0] + 1)), num=n_bins + 1)
        counts_h, _ = np.histogram(lengths, bins=edges, weights=weights)
        hist = [
            {
                "bin_start": round(float(edges[i]), 2),
                "bin_end": round(float(edges[i + 1]), 2),
                "count": int(counts_h[i]),
                "density": round(float(counts_h[i]) / total_w, 6),
            }
            for i in range(n_bins)
        ]

    # Log-normal fit & KS test on deterministic subsample up to 5000 points
    pos_mask = lengths > 0
    pos_l = lengths[pos_mask]
    pos_w = weights[pos_mask]
    if len(pos_l) >= 5:
        lw = np.log(pos_l.astype(np.float64))
        pw = float(pos_w.sum())
        mu = float(np.sum(lw * pos_w) / pw)
        sig = math.sqrt(max(1e-6, float(np.sum(pos_w * ((lw - mu) ** 2)) / pw)))
        rng = np.random.default_rng(42)
        probs = pos_w / pw
        sample = rng.choice(pos_l, size=min(4000, int(pw)), replace=True, p=probs)
        ks_res = stats.kstest(sample, "lognorm", args=(sig, 0.0, math.exp(mu)))
        ks_stat = float(ks_res.statistic)
        ks_pval = float(ks_res.pvalue)
    else:
        mu, sig, ks_stat, ks_pval = 0.0, 0.0, 0.0, 1.0

    return LengthDistributionSummary(
        metric=metric_name,
        count=int(total_w),
        mean=round(mean, 4),
        median=round(pcts["p50"], 4),
        mode=mode_val,
        sd=round(sd, 4),
        skew=round(skew, 4),
        percentiles=pcts,
        histogram=hist,
        lognormal_mu=round(mu, 4),
        lognormal_sigma=round(sig, 4),
        lognormal_ks_stat=round(ks_stat, 4),
        lognormal_ks_pvalue=round(ks_pval, 6),
    )


def compute_word_length_stats(
    freq_map: dict[str, int],
    metric: Literal["aksharas", "graphemes", "codepoints"] = "aksharas",
) -> LengthDistributionSummary:
    """Compute word-length distribution weighted by token frequencies."""
    items = sorted(
        ((tok, cnt) for tok, cnt in freq_map.items() if cnt > 0 and not tok.startswith("<")),
        key=lambda x: x[1],
        reverse=True,
    )[:120_000]
    if not items:
        return _summarize_weighted_lengths(np.array([], dtype=np.int64), np.array([], dtype=np.int64), metric)

    if metric == "aksharas":
        lens = np.array([count_aksharas(tok) for tok, _ in items], dtype=np.int64)
    elif metric == "graphemes":
        lens = np.array([count_graphemes(tok) for tok, _ in items], dtype=np.int64)
    else:
        lens = np.array([count_codepoints(tok) for tok, _ in items], dtype=np.int64)

    wts = np.array([cnt for _, cnt in items], dtype=np.int64)
    return _summarize_weighted_lengths(lens, wts, metric)


def compute_sentence_length_stats(
    sentences: list[str],
    metric: Literal["tokens", "aksharas", "codepoints"] = "tokens",
) -> LengthDistributionSummary:
    """Compute sentence-length distribution across token, akshara, or character counts."""
    non_empty = [s.strip() for s in sentences if s.strip()]
    if not non_empty:
        return _summarize_weighted_lengths(np.array([], dtype=np.int64), np.array([], dtype=np.int64), metric)

    if metric == "tokens":
        lens = np.array([len(s.split()) for s in non_empty], dtype=np.int64)
    elif metric == "aksharas":
        lens = np.array([count_aksharas(s, kannada_only=True) for s in non_empty], dtype=np.int64)
    else:
        lens = np.array([len(s) for s in non_empty], dtype=np.int64)
    wts = np.ones(len(lens), dtype=np.int64)
    return _summarize_weighted_lengths(lens, wts, metric)


def compute_abbreviation_law(
    freq_map: dict[str, int],
    metric: Literal["aksharas", "graphemes", "codepoints"] = "aksharas",
    max_points: int = 1500,
) -> AbbreviationLawReport:
    """Test Zipf's Law of Abbreviation: Spearman correlation between frequency and word length."""
    items = sorted(
        ((tok, cnt) for tok, cnt in freq_map.items() if cnt > 0 and not tok.startswith("<")),
        key=lambda x: x[1],
        reverse=True,
    )[:80_000]
    if len(items) < 5:
        return AbbreviationLawReport(metric=metric, spearman_rho=0.0, spearman_pvalue=1.0, sample_points=[])

    if metric == "aksharas":
        lens = np.array([count_aksharas(tok) for tok, _ in items], dtype=np.float64)
    elif metric == "graphemes":
        lens = np.array([count_graphemes(tok) for tok, _ in items], dtype=np.float64)
    else:
        lens = np.array([count_codepoints(tok) for tok, _ in items], dtype=np.float64)
    freqs = np.array([cnt for _, cnt in items], dtype=np.float64)

    res = stats.spearmanr(freqs, lens)
    rho = float(res.statistic) if math.isfinite(float(res.statistic)) else 0.0
    pval = float(res.pvalue) if math.isfinite(float(res.pvalue)) else 1.0

    # Sample log-spaced across ranks for scatter plot
    n_items = len(items)
    if n_items <= max_points:
        idxs = np.arange(n_items, dtype=np.int64)
    else:
        idxs = np.unique(np.geomspace(1, n_items, num=max_points).astype(np.int64) - 1)

    pts: list[dict[str, float | int | str]] = [
        {
            "rank": int(i + 1),
            "token": items[int(i)][0],
            "freq": int(freqs[int(i)]),
            "length": int(lens[int(i)]),
        }
        for i in idxs
    ]
    return AbbreviationLawReport(
        metric=metric,
        spearman_rho=round(rho, 4),
        spearman_pvalue=round(pval, 8),
        sample_points=pts,
    )
