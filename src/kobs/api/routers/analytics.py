"""Frequency, Coverage, Zipf, Heaps, Lengths, and Domain Comparison API endpoints."""

from __future__ import annotations

from typing import Annotated, Any, Literal

import regex
from fastapi import APIRouter, Depends, Query, Request, Response

from kobs.api.context import AppContext
from kobs.stats.coverage import compute_coverage, coverage_for_top_n, types_for_target_pct
from kobs.stats.domain_compare import compute_domain_comparison, compute_monroe_log_odds
from kobs.stats.heaps import compute_heaps
from kobs.stats.lengths import (
    compute_abbreviation_law,
    compute_sentence_length_stats,
    compute_word_length_stats,
)
from kobs.stats.typetoken import compute_typetoken
from kobs.stats.zipf import compute_zipf_analysis
from kobs.text.clean_stages import apply_token_stages, preset_config
from kobs.text.tokenize import tokenize_raw

router = APIRouter(tags=["analytics"])


def get_ctx(request: Request) -> AppContext:
    ctx: AppContext = request.app.state.ctx
    return ctx


CtxDep = Annotated[AppContext, Depends(get_ctx)]


@router.get("/freq")
def get_frequency_table(
    response: Response,
    ctx: CtxDep,
    hash: str | None = Query(default=None),
    domain: str = Query(default="all"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=500),
    sort: Literal["freq_desc", "freq_asc", "token"] = Query(default="freq_desc"),
    q: str = Query(default=""),
    is_regex: bool = Query(default=False, alias="regex"),
) -> dict[str, Any]:
    """Paginated, searchable, regex-filterable frequency table."""
    fm = ctx.load_domain_freq_map(hash, domain)
    items = list(fm.items())
    if q:
        if is_regex:
            try:
                pat = regex.compile(q)
                items = [(t, c) for t, c in items if pat.search(t)]
            except regex.error:
                items = []
        else:
            items = [(t, c) for t, c in items if q in t]

    if sort == "freq_desc":
        items.sort(key=lambda x: (-x[1], x[0]))
    elif sort == "freq_asc":
        items.sort(key=lambda x: (x[1], x[0]))
    else:
        items.sort(key=lambda x: x[0])

    total_tokens = sum(fm.values()) or 1
    total_filtered = len(items)
    start = (page - 1) * page_size
    page_slice = items[start : start + page_size]

    # Build cumulative rank using global frequency map if unfiltered, else local order
    rows = []
    cum = sum(c for _, c in items[:start])
    for idx, (tok, cnt) in enumerate(page_slice, start=start + 1):
        cum += cnt
        rows.append(
            {
                "rank": idx,
                "token": tok,
                "freq": cnt,
                "rel_freq": round(cnt / total_tokens, 8),
                "cum_freq": cum,
                "cum_pct": round(cum / total_tokens * 100.0, 4),
            }
        )

    tt_summary = compute_typetoken(fm, top_k=0)
    if hash:
        response.headers["ETag"] = f'"{hash}"'
    return {
        "domain": domain,
        "tokens": tt_summary.tokens,
        "types": tt_summary.types,
        "ttr": tt_summary.ttr,
        "hapax_count": tt_summary.hapax_count,
        "hapax_pct": tt_summary.hapax_pct,
        "dislegomena_count": tt_summary.dislegomena_count,
        "total_matching": total_filtered,
        "page": page,
        "page_size": page_size,
        "rows": rows,
    }


@router.get("/coverage")
def get_coverage(
    response: Response,
    ctx: CtxDep,
    hash: str | None = Query(default=None),
    domain: str = Query(default="all"),
) -> dict[str, Any]:
    """Return coverage targets (10..99%) and downsampled coverage curve."""
    fm = ctx.load_domain_freq_map(hash, domain)
    rep = compute_coverage(fm, max_points=1200)
    if hash:
        response.headers["ETag"] = f'"{hash}"'
    return {"domain": domain, **rep.model_dump()}


@router.get("/coverage/inverse")
def get_coverage_inverse(
    ctx: CtxDep,
    hash: str | None = Query(default=None),
    domain: str = Query(default="all"),
    n: int | None = Query(default=None, ge=1),
    pct: float | None = Query(default=None, gt=0.0, le=100.0),
) -> dict[str, Any]:
    """Inverse coverage query: N types -> coverage % OR target % -> N types."""
    fm = ctx.load_domain_freq_map(hash, domain)
    if n is not None:
        return {"domain": domain, "mode": "n_to_pct", **coverage_for_top_n(fm, n)}
    if pct is not None:
        return {"domain": domain, "mode": "pct_to_n", **types_for_target_pct(fm, pct)}
    return {"domain": domain, "mode": "none"}


@router.get("/zipf")
def get_zipf(
    ctx: CtxDep,
    hash: str | None = Query(default=None),
    domain: str = Query(default="all"),
    r_min: int | None = Query(default=None, ge=1),
    r_max: int | None = Query(default=None, ge=3),
    method: Literal["all", "ols", "mle", "mandelbrot"] = Query(default="all"),
) -> dict[str, Any]:
    """Compute Zipf OLS, Clauset discrete MLE, and Zipf-Mandelbrot fits."""
    _ = method
    eff_hash = ctx.resolve_config(hash).canonical_hash(ctx.corpus_version)
    cache_key = f"zipf:{eff_hash}:{domain}:{r_min}:{r_max}"
    cached = ctx.cache.get(cache_key)
    if cached is not None:
        return dict(cached)
    fm = ctx.load_domain_freq_map(hash, domain)
    rep = compute_zipf_analysis(fm, r_min=r_min, r_max=r_max, max_points=1200)
    out = {"domain": domain, **rep.model_dump()}
    ctx.cache.set(cache_key, out)
    return out


@router.get("/zipf/sensitivity")
def get_zipf_sensitivity(
    ctx: CtxDep,
    hash: str | None = Query(default=None),
    domain: str = Query(default="all"),
    r_min: int | None = Query(default=None, ge=1),
    r_max: int | None = Query(default=None, ge=3),
) -> dict[str, Any]:
    """Return sensitivity curves of Zipf exponent s vs r_min and r_max."""
    fm = ctx.load_domain_freq_map(hash, domain)
    rep = compute_zipf_analysis(fm, r_min=r_min, r_max=r_max, max_points=200)
    return {
        "domain": domain,
        "sensitivity_r_min": [p.model_dump() for p in rep.sensitivity_r_min],
        "sensitivity_r_max": [p.model_dump() for p in rep.sensitivity_r_max],
    }


@router.get("/heaps")
def get_heaps(
    ctx: CtxDep,
    hash: str | None = Query(default=None),
    domain: str = Query(default="all"),
    raw: bool = Query(default=False),
) -> dict[str, Any]:
    """Compute multi-seed Heaps' Law curve and OLS/NLS fits (cached)."""
    cfg = preset_config("raw") if raw else ctx.resolve_config(hash)
    eff_hash = cfg.canonical_hash(ctx.corpus_version)
    cache_key = f"heaps:{eff_hash}:{domain}"
    cached = ctx.cache.get(cache_key)
    if cached is not None:
        return dict(cached)

    domains = ctx.available_domains() if domain == "all" else [domain]
    doc_token_lists: list[list[str]] = []
    for dom in domains:
        for doc in ctx.load_domain_docs(dom, limit=150):
            toks: list[str] = []
            for rt in tokenize_raw(str(doc.get("text", ""))):
                toks.extend(apply_token_stages(rt, cfg, up_to_stage="S6"))
            if toks:
                doc_token_lists.append(toks)

    rep = compute_heaps(doc_token_lists, n_seeds=5, n_checkpoints=40)
    out = {"domain": domain, "raw": raw, **rep.model_dump()}
    ctx.cache.set(cache_key, out)
    return out


@router.get("/lengths")
def get_lengths(
    ctx: CtxDep,
    hash: str | None = Query(default=None),
    domain: str = Query(default="all"),
    metric: Literal["aksharas", "graphemes", "codepoints"] = Query(default="aksharas"),
) -> dict[str, Any]:
    """Return word-length and sentence-length distributions for a domain & metric."""
    fm = ctx.load_domain_freq_map(hash, domain)
    word_stats = compute_word_length_stats(fm, metric=metric)

    domains = ctx.available_domains() if domain == "all" else [domain]
    sents: list[str] = []
    for dom in domains:
        for doc in ctx.load_domain_docs(dom, limit=250):
            for ln in str(doc.get("text", "")).splitlines():
                for seg in regex.split(r"[.?!।]+", ln):
                    if seg.strip():
                        sents.append(seg.strip())

    sent_metric: Literal["tokens", "aksharas", "codepoints"] = (
        "tokens" if metric == "aksharas" else ("codepoints" if metric == "codepoints" else "aksharas")
    )
    sent_stats = compute_sentence_length_stats(sents, metric=sent_metric)
    sent_akshara_stats = compute_sentence_length_stats(sents, metric="aksharas")
    return {
        "domain": domain,
        "metric": metric,
        "word_lengths": word_stats.model_dump(),
        "sentence_lengths_tokens": compute_sentence_length_stats(sents, metric="tokens").model_dump(),
        "sentence_lengths_aksharas": sent_akshara_stats.model_dump(),
        "sentence_lengths_selected": sent_stats.model_dump(),
    }


@router.get("/lengths/abbreviation")
def get_abbreviation_law(
    ctx: CtxDep,
    hash: str | None = Query(default=None),
    domain: str = Query(default="all"),
    metric: Literal["aksharas", "graphemes", "codepoints"] = Query(default="aksharas"),
) -> dict[str, Any]:
    """Return frequency-vs-word-length correlation (Zipf's Law of Abbreviation)."""
    fm = ctx.load_domain_freq_map(hash, domain)
    rep = compute_abbreviation_law(fm, metric=metric, max_points=1000)
    return {"domain": domain, **rep.model_dump()}


@router.get("/compare")
def get_domain_comparison(
    ctx: CtxDep,
    hash: str | None = Query(default=None),
    metric_set: str = Query(default="all"),
    matched: bool = Query(default=True),
) -> dict[str, Any]:
    """Compare all available domains across JSD, Jaccard, Spearman, UpSet, and feature vectors."""
    _ = metric_set
    eff_hash = ctx.resolve_config(hash).canonical_hash(ctx.corpus_version)
    cache_key = f"compare:{eff_hash}:{matched}"
    cached = ctx.cache.get(cache_key)
    if cached is not None:
        return dict(cached)

    domains = ctx.available_domains()
    domain_freqs = {d: ctx.load_domain_freq_map(hash, d) for d in domains}
    extra: dict[str, dict[str, float]] = {}
    for d, fm in domain_freqs.items():
        if fm:
            z = compute_zipf_analysis(fm, max_points=50)
            wl = compute_word_length_stats(fm, metric="aksharas")
            extra[d] = {
                "zipf_s": z.ols.slope_s,
                "mean_word_aksharas": wl.mean,
            }
    rep = compute_domain_comparison(domain_freqs, extra_features=extra)
    out = {"matched_mode": matched, **rep.model_dump()}
    ctx.cache.set(cache_key, out)
    return out


@router.get("/compare/logodds")
def get_compare_logodds(
    ctx: CtxDep,
    hash: str | None = Query(default=None),
    a: str = Query(default="wiki"),
    b: str = Query(default="news"),
    top: int = Query(default=50, ge=5, le=200),
) -> dict[str, Any]:
    """Compute Monroe et al. (2008) informative-Dirichlet log-odds distinctive words for A vs B."""
    fa = ctx.load_domain_freq_map(hash, a)
    fb = ctx.load_domain_freq_map(hash, b)
    rep = compute_monroe_log_odds(fa, fb, domain_a=a, domain_b=b, top_k=top)
    return rep.model_dump()
