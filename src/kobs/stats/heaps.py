"""Heaps' Law vocabulary growth V(n) = K * n^beta with multi-seed document permutations."""

from __future__ import annotations

import random

import numpy as np
import numpy.typing as npt
from pydantic import BaseModel
from scipy import optimize, stats


class HeapsCurvePoint(BaseModel):
    """Single checkpoint on the Heaps vocabulary-growth curve."""

    tokens_n: int
    vocab_mean: float
    vocab_std: float
    vocab_low: float
    vocab_high: float
    fit_ols: float
    fit_nls: float


class HeapsReport(BaseModel):
    """Heaps' Law fit parameters, curve band, and terminal vocabulary growth rate."""

    n_docs: int
    total_tokens: int
    total_types: int
    k_ols: float
    beta_ols: float
    r2_ols: float
    k_nls: float
    beta_nls: float
    r2_nls: float
    terminal_growth_rate: float
    curve: list[HeapsCurvePoint]


def compute_heaps(
    doc_token_lists: list[list[str]],
    n_seeds: int = 10,
    n_checkpoints: int = 60,
    base_seed: int = 42,
) -> HeapsReport:
    """Compute multi-seed document-shuffled Heaps' Law curve and OLS + NLS fits."""
    non_empty = [d for d in doc_token_lists if d]
    if not non_empty:
        return HeapsReport(
            n_docs=0,
            total_tokens=0,
            total_types=0,
            k_ols=0.0,
            beta_ols=0.0,
            r2_ols=0.0,
            k_nls=0.0,
            beta_nls=0.0,
            r2_nls=0.0,
            terminal_growth_rate=0.0,
            curve=[],
        )

    total_tokens = sum(len(d) for d in non_empty)
    min_cp = min(total_tokens, max(10, total_tokens // 1000))
    if total_tokens <= n_checkpoints:
        checkpoints = np.arange(1, total_tokens + 1, dtype=np.int64)
    else:
        checkpoints = np.unique(
            np.geomspace(max(1, min_cp), total_tokens, num=n_checkpoints).astype(np.int64)
        )
        if checkpoints[-1] != total_tokens:
            checkpoints = np.append(checkpoints, total_tokens)

    n_cp = len(checkpoints)
    mat = np.zeros((n_seeds, n_cp), dtype=np.float64)

    for s in range(n_seeds):
        order = list(range(len(non_empty)))
        random.Random(base_seed + s).shuffle(order)
        seen: set[str] = set()
        n_seen = 0
        cp_idx = 0
        for doc_i in order:
            doc = non_empty[doc_i]
            for tok in doc:
                seen.add(tok)
                n_seen += 1
                while cp_idx < n_cp and n_seen >= checkpoints[cp_idx]:
                    mat[s, cp_idx] = float(len(seen))
                    cp_idx += 1
        while cp_idx < n_cp:
            mat[s, cp_idx] = float(len(seen))
            cp_idx += 1

    mean_v = np.mean(mat, axis=0)
    std_v = np.std(mat, axis=0, ddof=1) if n_seeds > 1 else np.zeros(n_cp)
    total_types = int(mean_v[-1])

    x = checkpoints.astype(np.float64)
    valid = (x > 0) & (mean_v > 0)
    if np.count_nonzero(valid) >= 3:
        lx = np.log10(x[valid])
        ly = np.log10(mean_v[valid])
        reg = stats.linregress(lx, ly)
        beta_ols = float(reg.slope)
        k_ols = 10.0 ** float(reg.intercept)
        r2_ols = float(reg.rvalue ** 2)
    else:
        k_ols, beta_ols, r2_ols = 1.0, 0.5, 0.0

    # Nonlinear least squares
    def _heaps_fn(
        n_arr: npt.NDArray[np.float64], k_val: float, beta_val: float
    ) -> npt.NDArray[np.float64]:
        res: npt.NDArray[np.float64] = k_val * np.power(n_arr, beta_val)
        return res

    try:
        popt, _ = optimize.curve_fit(
            _heaps_fn,
            x[valid],
            mean_v[valid],
            p0=[max(0.1, k_ols), max(0.05, min(1.0, beta_ols))],
            bounds=([1e-4, 0.0], [1e6, 1.2]),
            maxfev=3000,
        )
        k_nls, beta_nls = float(popt[0]), float(popt[1])
        pred_nls = _heaps_fn(x[valid], k_nls, beta_nls)
        ss_res = float(np.sum((mean_v[valid] - pred_nls) ** 2))
        ss_tot = float(np.sum((mean_v[valid] - np.mean(mean_v[valid])) ** 2))
        r2_nls = (1.0 - ss_res / ss_tot) if ss_tot > 0 else 1.0
    except Exception:
        k_nls, beta_nls, r2_nls = k_ols, beta_ols, r2_ols

    # Terminal growth rate dV/dn over final segment (last 20% of checkpoints)
    tail_idx = max(0, n_cp - max(2, n_cp // 5))
    dn = float(checkpoints[-1] - checkpoints[tail_idx])
    dv = float(mean_v[-1] - mean_v[tail_idx])
    growth_rate = (dv / dn) if dn > 0 else 0.0

    curve = [
        HeapsCurvePoint(
            tokens_n=int(checkpoints[i]),
            vocab_mean=round(float(mean_v[i]), 2),
            vocab_std=round(float(std_v[i]), 2),
            vocab_low=round(max(0.0, float(mean_v[i] - std_v[i])), 2),
            vocab_high=round(float(mean_v[i] + std_v[i]), 2),
            fit_ols=round(k_ols * (float(checkpoints[i]) ** beta_ols), 2),
            fit_nls=round(k_nls * (float(checkpoints[i]) ** beta_nls), 2),
        )
        for i in range(n_cp)
    ]

    return HeapsReport(
        n_docs=len(non_empty),
        total_tokens=total_tokens,
        total_types=total_types,
        k_ols=round(k_ols, 4),
        beta_ols=round(beta_ols, 5),
        r2_ols=round(r2_ols, 5),
        k_nls=round(k_nls, 4),
        beta_nls=round(beta_nls, 5),
        r2_nls=round(r2_nls, 5),
        terminal_growth_rate=round(growth_rate, 6),
        curve=curve,
    )
