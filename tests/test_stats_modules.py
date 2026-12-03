"""Unit and synthetic-recovery tests for all statistics modules (stats/)."""

from __future__ import annotations

import math

import pytest

from kobs.stats.coverage import compute_coverage, coverage_for_top_n, types_for_target_pct
from kobs.stats.domain_compare import compute_domain_comparison, compute_monroe_log_odds
from kobs.stats.heaps import compute_heaps
from kobs.stats.lengths import (
    compute_abbreviation_law,
    compute_sentence_length_stats,
    compute_word_length_stats,
)
from kobs.stats.lexdiv import compute_lexdiv, compute_mattr, compute_size_matched_ttr
from kobs.stats.typetoken import compute_typetoken
from kobs.stats.zipf import compute_zipf_analysis


def test_typetoken_closed_form_and_pagination() -> None:
    fm = {"ಕನ್ನಡ": 10, "ಭಾಷೆ": 5, "ನಾಡು": 2, "ನುಡಿ": 2, "ಕವಿ": 1, "ಪದ": 1, "ಹಾಡು": 1}
    res = compute_typetoken(fm, offset=1, limit=3)
    assert res.tokens == 22
    assert res.types == 7
    assert math.isclose(res.ttr, 7 / 22, rel_tol=1e-4)
    assert res.hapax_count == 3
    assert res.dislegomena_count == 2
    assert len(res.rows) == 3
    assert res.rows[0].rank == 2
    assert res.rows[0].token == "ಭಾಷೆ"
    assert res.rows[0].cum_freq == 15


def test_lexdiv_entropy_mattr_and_matched_ttr() -> None:
    # Uniform 4-word vocab -> Shannon entropy = log2(4) = 2.0 bits
    fm_unif = {"ಅ": 10, "ಆ": 10, "ಇ": 10, "ಈ": 10}
    rep = compute_lexdiv(fm_unif)
    assert math.isclose(rep.shannon_entropy, 2.0, rel_tol=1e-5)
    assert math.isclose(rep.guiraud_r, 4 / math.sqrt(40), rel_tol=1e-4)

    # Periodic token stream with exact window=4 -> every window sees all 4 unique tokens => MATTR = 1.0
    stream = ["ಅ", "ಆ", "ಇ", "ಈ"] * 25
    assert math.isclose(compute_mattr(stream, window=4), 1.0, rel_tol=1e-6)

    matched = compute_size_matched_ttr(
        {"a": {"x": 500, "y": 500}, "b": {f"w{i}": 10 for i in range(500)}},
        n_seeds=10,
    )
    assert matched["a"]["sample_size"] == 1000.0
    assert matched["b"]["mean"] > matched["a"]["mean"]


def test_coverage_targets_and_inverse_queries() -> None:
    fm = {f"w{i}": max(1, 500 // (i + 1)) for i in range(200)}
    cov = compute_coverage(fm)
    assert len(cov.targets) == 10
    t50 = next(t for t in cov.targets if t.target_pct == 50)
    t90 = next(t for t in cov.targets if t.target_pct == 90)
    assert t50.types_needed < t90.types_needed

    inv_cov = coverage_for_top_n(fm, t50.types_needed)
    assert float(inv_cov["coverage_pct"]) >= 50.0
    inv_n = types_for_target_pct(fm, 50.0)
    assert int(inv_n["types_needed"]) == t50.types_needed


@pytest.mark.parametrize("true_s", [0.95, 1.15])
def test_zipf_recovers_known_synthetic_exponent(true_s: float) -> None:
    v = 5000
    c_scale = 200_000.0
    fm = {f"ಪದ{r}": max(1, round(c_scale / (r ** true_s))) for r in range(1, v + 1)}

    rep = compute_zipf_analysis(fm, r_min=5, r_max=2000)
    assert abs(rep.ols.slope_s - true_s) < 0.05
    assert rep.ols.r2 > 0.98
    assert abs(rep.mandelbrot.s_exponent - true_s) < 0.10
    assert rep.mle.alpha_mle > 1.2
    assert len(rep.sensitivity_r_min) >= 4
    assert len(rep.scatter_points) > 100


def test_heaps_law_growth_and_fit() -> None:
    # Build 40 synthetic documents with Zipf-like draws -> sublinear vocabulary growth
    docs: list[list[str]] = []
    for d in range(40):
        doc = [f"common_{i % 20}" for i in range(60)] + [f"doc_{d}_{j}" for j in range(15)]
        docs.append(doc)
    rep = compute_heaps(docs, n_seeds=6, n_checkpoints=30)
    assert rep.n_docs == 40
    assert 0.1 < rep.beta_ols < 0.95
    assert rep.r2_ols > 0.90
    assert rep.terminal_growth_rate >= 0.0


def test_lengths_three_metrics_and_abbreviation_law() -> None:
    fm = {"ಕನ್ನಡ": 200, "ಕರ್ನಾಟಕ": 100, "ಸ್ವಾತಂತ್ರ್ಯ": 10, "ಮನೆ": 500, "ವಿದ್ಯಾರ್ಥಿನಿಲಯ": 5}
    w_ak = compute_word_length_stats(fm, metric="aksharas")
    w_gr = compute_word_length_stats(fm, metric="graphemes")
    w_cp = compute_word_length_stats(fm, metric="codepoints")
    assert w_ak.mean <= w_gr.mean <= w_cp.mean

    s_rep = compute_sentence_length_stats(["ಕನ್ನಡ ನಾಡು.", "ಕರ್ನಾಟಕ ರಾಜ್ಯ ಸುಂದರವಾಗಿದೆ."], metric="tokens")
    assert s_rep.mean == 2.5

    abbr = compute_abbreviation_law(fm, metric="aksharas")
    assert abbr.spearman_rho < 0.0


def test_domain_compare_jsd_upset_and_monroe_log_odds() -> None:
    fa = {"ಕನ್ನಡ": 100, "ಸಾಹಿತ್ಯ": 80, "ಕಾವ್ಯ": 50, "ಭಾಷೆ": 30}
    fb = {"ಕನ್ನಡ": 100, "ತಂತ್ರಜ್ಞಾನ": 90, "ಗಣಕ": 60, "ಭಾಷೆ": 30}
    fc = {"ಕ್ರಿಕೆಟ್": 70, "ಕ್ರೀಡೆ": 50, "ಕನ್ನಡ": 20}

    comp = compute_domain_comparison({"a": fa, "b": fb, "c": fc})
    assert comp.jsd_matrix["a"]["a"] == 0.0
    assert 0.0 < comp.jsd_matrix["a"]["b"] < 1.0
    # Disjoint partition counts must sum to union vocab size
    union_size = len(set(fa) | set(fb) | set(fc))
    assert sum(item.count for item in comp.upset_intersections) == union_size

    lo = compute_monroe_log_odds(fa, fb, "a", "b", top_k=5)
    assert lo.top_a[0].token in ("ಸಾಹಿತ್ಯ", "ಕಾವ್ಯ")
    assert lo.top_a[0].z_score > 0
    assert lo.top_b[0].token in ("ತಂತ್ರಜ್ಞಾನ", "ಗಣಕ")
    assert lo.top_b[0].z_score < 0
