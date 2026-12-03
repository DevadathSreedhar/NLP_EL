"""Lexical diversity metrics (MATTR, Guiraud's R, Herdan's C, Yule's K, entropy, matched TTR)."""

from __future__ import annotations

import math
from collections import Counter

import numpy as np
from pydantic import BaseModel


class LexDivReport(BaseModel):
    """Comprehensive lexical diversity report for a single corpus/domain."""

    tokens: int
    types: int
    ttr: float
    mattr_1000: float
    guiraud_r: float
    herdan_c: float
    yule_k: float
    shannon_entropy: float
    matched_ttr_mean: float | None = None
    matched_ttr_sd: float | None = None
    matched_sample_size: int | None = None


def compute_mattr(tokens: list[str], window: int = 1000) -> float:
    """Compute Moving-Average Type-Token Ratio (Covington & McFall 2010)."""
    n = len(tokens)
    if n == 0:
        return 0.0
    if n <= window:
        return len(set(tokens)) / n

    counts: Counter[str] = Counter(tokens[:window])
    ttr_sum = len(counts) / window
    steps = 1
    for i in range(window, n):
        out_tok = tokens[i - window]
        counts[out_tok] -= 1
        if counts[out_tok] == 0:
            del counts[out_tok]
        counts[tokens[i]] += 1
        ttr_sum += len(counts) / window
        steps += 1
    return ttr_sum / steps


def compute_lexdiv(
    freq_map: dict[str, int],
    token_stream: list[str] | None = None,
    mattr_window: int = 1000,
) -> LexDivReport:
    """Compute lexical diversity metrics from a frequency map (and optional token stream for MATTR)."""
    n = sum(freq_map.values())
    v = len(freq_map)
    if n == 0 or v == 0:
        return LexDivReport(
            tokens=0,
            types=0,
            ttr=0.0,
            mattr_1000=0.0,
            guiraud_r=0.0,
            herdan_c=0.0,
            yule_k=0.0,
            shannon_entropy=0.0,
        )

    ttr = v / n
    guiraud_r = v / math.sqrt(n)
    herdan_c = (math.log(v) / math.log(n)) if n > 1 and v > 0 else 0.0

    # Yule's K = 10^4 * (sum(i^2 * V_i) - N) / N^2
    m2 = sum(c * c for c in freq_map.values())
    yule_k = 10000.0 * (m2 - n) / (n * n)

    # Unigram Shannon entropy (bits)
    entropy = 0.0
    for c in freq_map.values():
        if c > 0:
            p = c / n
            entropy -= p * math.log2(p)

    if token_stream is not None:
        mattr = compute_mattr(token_stream, window=mattr_window)
    else:
        # Approximate MATTR from hypergeometric expected distinct types in window w when stream unavailable
        w = min(mattr_window, n)
        if w == n:
            mattr = ttr
        else:
            # E[V_w] = sum_i (1 - C(N - f_i, w) / C(N, w)) ~= sum_i (1 - (1 - f_i/N)^w)
            expected_v = sum(1.0 - math.exp(w * math.log1p(-min(c / n, 0.999999))) for c in freq_map.values())
            mattr = expected_v / w

    return LexDivReport(
        tokens=n,
        types=v,
        ttr=round(ttr, 6),
        mattr_1000=round(mattr, 6),
        guiraud_r=round(guiraud_r, 4),
        herdan_c=round(herdan_c, 6),
        yule_k=round(yule_k, 4),
        shannon_entropy=round(entropy, 4),
    )


def compute_size_matched_ttr(
    domain_freqs: dict[str, dict[str, int]],
    n_seeds: int = 20,
    base_seed: int = 42,
) -> dict[str, dict[str, float]]:
    """Subsample each domain to the minimum domain token count across 20 seeds and report TTR mean/sd."""
    totals = {dom: sum(fm.values()) for dom, fm in domain_freqs.items() if sum(fm.values()) > 0}
    if not totals:
        return {}
    min_n = min(totals.values())

    out: dict[str, dict[str, float]] = {}
    for dom, fm in domain_freqs.items():
        dom_n = totals.get(dom, 0)
        if dom_n == 0:
            continue
        counts = np.array([c for c in fm.values() if c > 0], dtype=np.int64)
        if dom_n == min_n:
            ttr = len(counts) / min_n
            out[dom] = {"mean": round(ttr, 6), "sd": 0.0, "sample_size": float(min_n)}
            continue

        probs = counts / float(dom_n)
        ttrs: list[float] = []
        for s in range(n_seeds):
            rng = np.random.default_rng(base_seed + s)
            draw = rng.multinomial(min_n, probs)
            v_sub = int(np.count_nonzero(draw))
            ttrs.append(v_sub / min_n)
        out[dom] = {
            "mean": round(float(np.mean(ttrs)), 6),
            "sd": round(float(np.std(ttrs, ddof=1)) if len(ttrs) > 1 else 0.0, 6),
            "sample_size": float(min_n),
        }
    return out
