"""Cross-domain comparisons: JSD, Jaccard/UpSet overlap, Spearman rank, Monroe log-odds."""

from __future__ import annotations

import math
from itertools import combinations

import numpy as np
from pydantic import BaseModel
from scipy import stats
from scipy.spatial.distance import jensenshannon

from kobs.stats.lexdiv import compute_lexdiv, compute_size_matched_ttr


class DomainOverlapIntersection(BaseModel):
    """UpSet-compatible subset intersection count across domains."""

    domains: list[str]
    count: int


class LogOddsWord(BaseModel):
    """Word ranked by Monroe et al. (2008) informative-Dirichlet log-odds z-score."""

    token: str
    z_score: float
    log_odds: float
    freq_a: int
    freq_b: int


class LogOddsPairReport(BaseModel):
    """Top distinctive words in both directions between domain A and domain B."""

    domain_a: str
    domain_b: str
    top_a: list[LogOddsWord]
    top_b: list[LogOddsWord]


class DomainComparisonReport(BaseModel):
    """Full cross-domain similarity, overlap, and feature comparison."""

    domains: list[str]
    jsd_matrix: dict[str, dict[str, float]]
    jaccard_matrix: dict[str, dict[str, float]]
    spearman_matrix: dict[str, dict[str, float]]
    upset_intersections: list[DomainOverlapIntersection]
    size_matched_ttr: dict[str, dict[str, float]]
    feature_vectors: dict[str, dict[str, float]]


def compute_monroe_log_odds(
    freq_a: dict[str, int],
    freq_b: dict[str, int],
    domain_a: str,
    domain_b: str,
    background_alpha: float = 0.05,
    top_k: int = 50,
) -> LogOddsPairReport:
    """Monroe et al. (2008) Fightin' Words: log-odds ratio with informative Dirichlet prior."""
    vocab = set(freq_a.keys()) | set(freq_b.keys())
    if not vocab:
        return LogOddsPairReport(domain_a=domain_a, domain_b=domain_b, top_a=[], top_b=[])

    n_a = float(sum(freq_a.values()))
    n_b = float(sum(freq_b.values()))
    n_bg = n_a + n_b
    alpha_0 = max(1.0, background_alpha * n_bg)

    scored: list[LogOddsWord] = []
    for w in vocab:
        ca = freq_a.get(w, 0)
        cb = freq_b.get(w, 0)
        if ca + cb < 3:
            continue
        p_bg = (ca + cb) / n_bg
        alpha_w = max(0.01, alpha_0 * p_bg)

        num_a = ca + alpha_w
        den_a = n_a + alpha_0 - num_a
        num_b = cb + alpha_w
        den_b = n_b + alpha_0 - num_b
        if den_a <= 0 or den_b <= 0:
            continue

        delta = math.log(num_a / den_a) - math.log(num_b / den_b)
        var = (1.0 / num_a) + (1.0 / num_b)
        z = delta / math.sqrt(var)
        scored.append(
            LogOddsWord(
                token=w,
                z_score=round(z, 4),
                log_odds=round(delta, 4),
                freq_a=ca,
                freq_b=cb,
            )
        )

    scored.sort(key=lambda x: x.z_score, reverse=True)
    top_a = scored[:top_k]
    top_b = sorted(scored, key=lambda x: x.z_score)[:top_k]
    return LogOddsPairReport(domain_a=domain_a, domain_b=domain_b, top_a=top_a, top_b=top_b)


def compute_domain_comparison(
    domain_freqs: dict[str, dict[str, int]],
    extra_features: dict[str, dict[str, float]] | None = None,
) -> DomainComparisonReport:
    """Compute pairwise JSD, Jaccard, Spearman rank, UpSet overlaps, and feature vectors."""
    domains = sorted(domain_freqs.keys())
    jsd_mat: dict[str, dict[str, float]] = {d: {} for d in domains}
    jac_mat: dict[str, dict[str, float]] = {d: {} for d in domains}
    spr_mat: dict[str, dict[str, float]] = {d: {} for d in domains}

    vocabs = {d: set(domain_freqs[d].keys()) for d in domains}

    for da in domains:
        for db in domains:
            if da == db:
                jsd_mat[da][db] = 0.0
                jac_mat[da][db] = 1.0
                spr_mat[da][db] = 1.0
                continue

            va, vb = vocabs[da], vocabs[db]
            union_v = va | vb
            inter_v = va & vb
            jac = (len(inter_v) / len(union_v)) if union_v else 0.0
            jac_mat[da][db] = round(jac, 4)

            if not union_v:
                jsd_mat[da][db] = 0.0
                spr_mat[da][db] = 0.0
                continue

            # JSD over union support (base 2 -> bounded in [0, 1])
            union_list = list(union_v)
            fa = domain_freqs[da]
            fb = domain_freqs[db]
            pa = np.array([fa.get(w, 0) for w in union_list], dtype=np.float64)
            pb = np.array([fb.get(w, 0) for w in union_list], dtype=np.float64)
            sa, sb = float(pa.sum()), float(pb.sum())
            if sa > 0 and sb > 0:
                d_js = float(jensenshannon(pa / sa, pb / sb, base=2.0))
                jsd_val = (d_js * d_js) if math.isfinite(d_js) else 0.0
            else:
                jsd_val = 1.0
            jsd_mat[da][db] = round(jsd_val, 5)

            # Spearman rank correlation over shared types
            if len(inter_v) >= 5:
                shared = list(inter_v)
                xa = [fa[w] for w in shared]
                xb = [fb[w] for w in shared]
                rho_val = float(stats.spearmanr(xa, xb).statistic)
                spr_mat[da][db] = round(rho_val if math.isfinite(rho_val) else 0.0, 4)
            else:
                spr_mat[da][db] = 0.0

    # UpSet-style exact disjoint subset intersections
    upset: list[DomainOverlapIntersection] = []
    if domains:
        for r in range(1, len(domains) + 1):
            for comb in combinations(domains, r):
                comb_set = set(comb)
                others = [d for d in domains if d not in comb_set]
                present = set.intersection(*(vocabs[d] for d in comb))
                for od in others:
                    present -= vocabs[od]
                upset.append(DomainOverlapIntersection(domains=list(comb), count=len(present)))

    matched_ttr = compute_size_matched_ttr(domain_freqs)
    feat_vecs: dict[str, dict[str, float]] = {}
    for d in domains:
        fm = domain_freqs[d]
        ld = compute_lexdiv(fm)
        hapax = sum(1 for c in fm.values() if c == 1)
        hapax_pct = (hapax / ld.types * 100.0) if ld.types > 0 else 0.0
        vec: dict[str, float] = {
            "tokens": float(ld.tokens),
            "types": float(ld.types),
            "ttr_raw": ld.ttr,
            "ttr_matched": matched_ttr.get(d, {}).get("mean", ld.ttr),
            "mattr_1000": ld.mattr_1000,
            "hapax_pct": round(hapax_pct, 2),
            "shannon_entropy": ld.shannon_entropy,
        }
        if extra_features and d in extra_features:
            vec.update(extra_features[d])
        feat_vecs[d] = vec

    return DomainComparisonReport(
        domains=domains,
        jsd_matrix=jsd_mat,
        jaccard_matrix=jac_mat,
        spearman_matrix=spr_mat,
        upset_intersections=upset,
        size_matched_ttr=matched_ttr,
        feature_vectors=feat_vecs,
    )
