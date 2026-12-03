"""Zipf's Law analysis: OLS rank-frequency fit, Clauset discrete MLE, Zipf-Mandelbrot, and sensitivity."""

from __future__ import annotations

import math

import numpy as np
from pydantic import BaseModel
from scipy import optimize, stats


class ZipfOLSEstimate(BaseModel):
    """Log-log OLS estimate over [r_min, r_max]."""

    r_min: int
    r_max: int
    slope_s: float
    intercept: float
    r2: float
    ci_low: float | None = None
    ci_high: float | None = None


class ZipfMLEEstimate(BaseModel):
    """Clauset et al. (2009) discrete power-law MLE on frequency values."""

    x_min: int
    alpha_mle: float
    implied_zipf_s: float
    ks_stat: float
    n_tail: int


class ZipfMandelbrotEstimate(BaseModel):
    """Zipf-Mandelbrot nonlinear fit: f(r) ~ C / (r + q)^s."""

    c_scale: float
    q_shift: float
    s_exponent: float
    r2_log: float


class ZipfSensitivityPoint(BaseModel):
    """Exponent sensitivity across varying r_min or r_max."""

    cutoff: int
    slope_s: float
    r2: float


class ZipfScatterPoint(BaseModel):
    """Downsampled point for WebGL rank-frequency plot."""

    rank: int
    freq: int
    fit_ols: float
    fit_zm: float


class ZipfAnalysisReport(BaseModel):
    """Combined Zipf estimators, sensitivity sweeps, and downsampled plot points."""

    tokens: int
    types: int
    ols: ZipfOLSEstimate
    mle: ZipfMLEEstimate
    mandelbrot: ZipfMandelbrotEstimate
    sensitivity_r_min: list[ZipfSensitivityPoint]
    sensitivity_r_max: list[ZipfSensitivityPoint]
    scatter_points: list[ZipfScatterPoint]


def _fit_ols_window(counts: np.ndarray, r_min: int, r_max: int) -> tuple[float, float, float]:
    v = len(counts)
    lo = max(1, r_min)
    hi = min(v, max(lo + 2, r_max))
    ranks = np.arange(lo, hi + 1, dtype=np.float64)
    freqs = counts[lo - 1 : hi].astype(np.float64)
    valid = freqs > 0
    if np.count_nonzero(valid) < 3:
        return 1.0, 0.0, 0.0
    lx = np.log10(ranks[valid])
    ly = np.log10(freqs[valid])
    reg = stats.linregress(lx, ly)
    slope = float(reg.slope)
    intercept = float(reg.intercept)
    r2 = float(reg.rvalue ** 2)
    return -slope, intercept, r2


def fit_clauset_discrete_mle(counts: np.ndarray) -> ZipfMLEEstimate:
    """Estimate discrete power-law P(X=x) ~ x^-alpha via approximate discrete MLE & KS x_min."""
    freqs = counts[counts > 0].astype(np.int64)
    if len(freqs) < 10:
        return ZipfMLEEstimate(x_min=1, alpha_mle=2.0, implied_zipf_s=1.0, ks_stat=0.0, n_tail=len(freqs))

    unique_vals = np.unique(freqs)
    if len(unique_vals) > 25:
        candidates = np.unique(np.quantile(unique_vals, np.linspace(0.0, 0.7, 15)).astype(np.int64))
    else:
        candidates = unique_vals[:-3] if len(unique_vals) > 3 else unique_vals[:1]

    best_ks = float("inf")
    best_xmin = int(candidates[0])
    best_alpha = 2.0
    best_ntail = len(freqs)

    for xm in candidates:
        tail = freqs[freqs >= xm]
        if len(tail) < 10:
            continue
        # Clauset discrete MLE approximation: alpha = 1 + n / sum(ln(x / (xm - 0.5)))
        denom = float(np.sum(np.log(tail / (xm - 0.5))))
        if denom <= 0:
            continue
        alpha = 1.0 + len(tail) / denom
        if alpha <= 1.05 or alpha > 10.0:
            continue
        # Empirical vs theoretical CDF on integer support [xm .. max(tail)]
        uniq_t, cnt_t = np.unique(tail, return_counts=True)
        emp_cdf = np.cumsum(cnt_t) / float(len(tail))
        # Theoretical discrete zeta CDF approximation via Hurwitz zeta ratio
        max_x = int(uniq_t[-1])
        support = np.arange(int(xm), min(max_x, int(xm) + 5000) + 1, dtype=np.float64)
        pmf = support ** (-alpha)
        norm_const = float(np.sum(pmf))
        if norm_const <= 0:
            continue
        cdf_vals = np.cumsum(pmf) / norm_const
        idx = np.clip(uniq_t - int(xm), 0, len(cdf_vals) - 1)
        theo_cdf = cdf_vals[idx]
        ks = float(np.max(np.abs(emp_cdf - theo_cdf)))
        if ks < best_ks:
            best_ks = ks
            best_xmin = int(xm)
            best_alpha = float(alpha)
            best_ntail = len(tail)

    implied_s = 1.0 / (best_alpha - 1.0) if best_alpha > 1.05 else 1.0
    return ZipfMLEEstimate(
        x_min=best_xmin,
        alpha_mle=round(best_alpha, 4),
        implied_zipf_s=round(implied_s, 4),
        ks_stat=round(best_ks if math.isfinite(best_ks) else 0.0, 4),
        n_tail=best_ntail,
    )


def fit_zipf_mandelbrot(counts: np.ndarray, r_min: int, r_max: int) -> ZipfMandelbrotEstimate:
    """Fit f(r) ~ C / (r + q)^s in log10 space over [1..r_max]."""
    v = len(counts)
    hi = min(v, max(10, r_max))
    ranks = np.arange(1, hi + 1, dtype=np.float64)
    freqs = counts[:hi].astype(np.float64)
    ly = np.log10(np.maximum(freqs, 1.0))

    s_init, b_init, _ = _fit_ols_window(counts, r_min, hi)
    c_init = 10.0 ** b_init

    def _model(r: np.ndarray, log_c: float, q: float, s: float) -> np.ndarray:
        return log_c - s * np.log10(np.maximum(r + q, 0.5))

    try:
        popt, _ = optimize.curve_fit(
            _model,
            ranks,
            ly,
            p0=[math.log10(max(c_init, 1.0)), 2.0, max(0.2, min(3.0, s_init))],
            bounds=([-5.0, -0.4, 0.1], [15.0, 200.0, 5.0]),
            maxfev=3000,
        )
        log_c, q, s_zm = float(popt[0]), float(popt[1]), float(popt[2])
        pred = _model(ranks, log_c, q, s_zm)
        ss_res = float(np.sum((ly - pred) ** 2))
        ss_tot = float(np.sum((ly - np.mean(ly)) ** 2))
        r2 = (1.0 - ss_res / ss_tot) if ss_tot > 0 else 1.0
        return ZipfMandelbrotEstimate(
            c_scale=round(10.0 ** log_c, 2),
            q_shift=round(q, 4),
            s_exponent=round(s_zm, 4),
            r2_log=round(r2, 5),
        )
    except Exception:
        return ZipfMandelbrotEstimate(
            c_scale=round(c_init, 2),
            q_shift=0.0,
            s_exponent=round(s_init, 4),
            r2_log=0.0,
        )


def compute_zipf_analysis(
    freq_map: dict[str, int],
    r_min: int | None = None,
    r_max: int | None = None,
    doc_freq_samples: list[dict[str, int]] | None = None,
    n_bootstrap: int = 200,
    max_points: int = 2000,
) -> ZipfAnalysisReport:
    """Run OLS, Clauset discrete MLE, Zipf-Mandelbrot, and sensitivity sweeps."""
    if not freq_map:
        empty_ols = ZipfOLSEstimate(r_min=1, r_max=1, slope_s=0.0, intercept=0.0, r2=0.0)
        empty_mle = ZipfMLEEstimate(x_min=1, alpha_mle=0.0, implied_zipf_s=0.0, ks_stat=0.0, n_tail=0)
        empty_zm = ZipfMandelbrotEstimate(c_scale=0.0, q_shift=0.0, s_exponent=0.0, r2_log=0.0)
        return ZipfAnalysisReport(
            tokens=0,
            types=0,
            ols=empty_ols,
            mle=empty_mle,
            mandelbrot=empty_zm,
            sensitivity_r_min=[],
            sensitivity_r_max=[],
            scatter_points=[],
        )

    counts = np.sort(np.fromiter((c for c in freq_map.values() if c > 0), dtype=np.int64))[::-1]
    v = len(counts)
    n = int(counts.sum())

    eff_r_min = r_min if r_min is not None else min(10, max(1, v // 10))
    eff_r_max = r_max if r_max is not None else min(max(eff_r_min + 5, v // 2), 10_000)
    eff_r_max = min(v, max(eff_r_min + 2, eff_r_max))

    s_ols, intercept, r2 = _fit_ols_window(counts, eff_r_min, eff_r_max)

    ci_low: float | None = None
    ci_high: float | None = None
    if doc_freq_samples and len(doc_freq_samples) >= 5:
        rng = np.random.default_rng(42)
        boot_slopes: list[float] = []
        n_docs = len(doc_freq_samples)
        for _ in range(min(n_bootstrap, 200)):
            idxs = rng.integers(0, n_docs, size=n_docs)
            agg: dict[str, int] = {}
            for di in idxs:
                for tok, cnt in doc_freq_samples[int(di)].items():
                    agg[tok] = agg.get(tok, 0) + cnt
            b_counts = np.sort(np.fromiter(agg.values(), dtype=np.int64))[::-1]
            bs, _, _ = _fit_ols_window(b_counts, eff_r_min, min(len(b_counts), eff_r_max))
            boot_slopes.append(bs)
        ci_low = round(float(np.percentile(boot_slopes, 2.5)), 4)
        ci_high = round(float(np.percentile(boot_slopes, 97.5)), 4)

    ols_est = ZipfOLSEstimate(
        r_min=eff_r_min,
        r_max=eff_r_max,
        slope_s=round(s_ols, 4),
        intercept=round(intercept, 4),
        r2=round(r2, 5),
        ci_low=ci_low,
        ci_high=ci_high,
    )
    mle_est = fit_clauset_discrete_mle(counts)
    zm_est = fit_zipf_mandelbrot(counts, eff_r_min, eff_r_max)

    # Sensitivity sweeps
    sens_min: list[ZipfSensitivityPoint] = []
    for c_min in (1, 2, 5, 10, 20, 50, 100, 250):
        if c_min < eff_r_max - 5:
            sm, _, rm = _fit_ols_window(counts, c_min, eff_r_max)
            sens_min.append(ZipfSensitivityPoint(cutoff=c_min, slope_s=round(sm, 4), r2=round(rm, 4)))

    sens_max: list[ZipfSensitivityPoint] = []
    for frac in (0.1, 0.25, 0.5, 0.75, 1.0):
        c_max = min(v, max(eff_r_min + 5, int(v * frac)))
        sx, _, rx = _fit_ols_window(counts, eff_r_min, c_max)
        sens_max.append(ZipfSensitivityPoint(cutoff=c_max, slope_s=round(sx, 4), r2=round(rx, 4)))

    if v <= max_points:
        idxs = np.arange(v, dtype=np.int64)
    else:
        idxs = np.unique(np.geomspace(1, v, num=max_points).astype(np.int64) - 1)
        if idxs[-1] != v - 1:
            idxs = np.append(idxs, v - 1)

    scatter = [
        ZipfScatterPoint(
            rank=int(i + 1),
            freq=int(counts[i]),
            fit_ols=round(10.0 ** (intercept - s_ols * math.log10(int(i) + 1)), 4),
            fit_zm=round(
                zm_est.c_scale / ((int(i) + 1 + zm_est.q_shift) ** zm_est.s_exponent)
                if zm_est.c_scale > 0
                else 0.0,
                4,
            ),
        )
        for i in idxs
    ]

    return ZipfAnalysisReport(
        tokens=n,
        types=v,
        ols=ols_est,
        mle=mle_est,
        mandelbrot=zm_est,
        sensitivity_r_min=sens_min,
        sensitivity_r_max=sens_max,
        scatter_points=scatter,
    )
