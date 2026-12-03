"""Corpus inspection, Word Card, KWIC, Script Inspector, Morph/Seg bridges, Notebook, and Export."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Annotated, Any, Literal

import polars as pl
import regex
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse

from kobs.api.context import AppContext
from kobs.api.schemas import (
    ExportPhase2Request,
    ExportReportRequest,
    NotebookEntryCreate,
    NotebookEntryUpdate,
    SegAnnotationSubmit,
    SegCompareRequest,
)
from kobs.text.akshara import explain_aksharas
from kobs.text.tokenize import classify_script, tokenize_raw

router = APIRouter(tags=["corpus"])


def get_ctx(request: Request) -> AppContext:
    ctx: AppContext = request.app.state.ctx
    return ctx


CtxDep = Annotated[AppContext, Depends(get_ctx)]


def _kwic_search_impl(
    ctx: AppContext,
    q: str,
    is_regex: bool,
    domain: str,
    window: int,
    limit: int,
    offset: int,
    sort_by: Literal["center", "left", "right"],
) -> dict[str, Any]:
    if not q:
        return {"total": 0, "items": []}

    domains = ctx.available_domains() if domain == "all" else [domain]
    pat = None
    if is_regex:
        try:
            pat = regex.compile(q)
        except regex.error as exc:
            raise HTTPException(status_code=400, detail=f"Invalid regex: {exc}") from exc

    hits: list[dict[str, Any]] = []
    max_scan_docs = 600
    for dom in domains:
        for doc in ctx.load_domain_docs(dom, limit=max_scan_docs):
            doc_id = doc.get("doc_id", "")
            toks = tokenize_raw(str(doc.get("text", "")))
            for i, tok in enumerate(toks):
                matched = bool(pat.search(tok)) if pat is not None else (q == tok or q in tok)
                if matched:
                    left = toks[max(0, i - window) : i]
                    right = toks[i + 1 : i + 1 + window]
                    hits.append(
                        {
                            "domain": dom,
                            "doc_id": doc_id,
                            "left": " ".join(left),
                            "match": tok,
                            "right": " ".join(right),
                            "left_key": left[-1] if left else "",
                            "right_key": right[0] if right else "",
                        }
                    )
                    if len(hits) >= 1500:
                        break
            if len(hits) >= 1500:
                break

    if sort_by == "left":
        hits.sort(key=lambda x: x["left_key"])
    elif sort_by == "right":
        hits.sort(key=lambda x: x["right_key"])

    total = len(hits)
    return {
        "query": q,
        "domain": domain,
        "total": total,
        "items": hits[offset : offset + limit],
    }


@router.get("/kwic")
def get_kwic(
    ctx: CtxDep,
    q: str = Query(default=""),
    is_regex: bool = Query(default=False, alias="regex"),
    domain: str = Query(default="all"),
    window: int = Query(default=5, ge=1, le=15),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    sort_by: Literal["center", "left", "right"] = Query(default="center"),
) -> dict[str, Any]:
    """Concordance search across corpus documents."""
    return _kwic_search_impl(ctx, q, is_regex, domain, window, limit, offset, sort_by)


@router.get("/word/{token}")
def get_word_card(
    token: str,
    ctx: CtxDep,
    hash: str | None = Query(default=None),
    domain: str = Query(default="all"),
) -> dict[str, Any]:
    """Universal Word Card: freq, rank, per-domain rel freq, aksharas, stem, neighbors, KWIC."""
    all_fm = ctx.load_domain_freq_map(hash, "all")
    total_tokens = sum(all_fm.values()) or 1
    freq = all_fm.get(token, 0)

    # Compute rank among all types
    sorted_toks = sorted(all_fm.items(), key=lambda x: (-x[1], x[0]))
    rank = next((idx for idx, (t, _) in enumerate(sorted_toks, 1) if t == token), None)

    per_domain: dict[str, dict[str, float | int]] = {}
    for dom in ctx.available_domains():
        dfm = ctx.load_domain_freq_map(hash, dom)
        dn = sum(dfm.values()) or 1
        df = dfm.get(token, 0)
        per_domain[dom] = {
            "freq": df,
            "rel_freq_per_million": round(df / dn * 1_000_000.0, 2),
        }

    # Co-occurrence window=5 and 5 KWIC lines
    kwic = _kwic_search_impl(ctx, token, False, domain, window=5, limit=50, offset=0, sort_by="center")
    neighbors: Counter[str] = Counter()
    for item in kwic["items"]:
        for w in (item["left"] + " " + item["right"]).split():
            if w and w != token:
                neighbors[w] += 1

    # Heuristic stemmer integration (real morph module loaded if available)
    stem_info: dict[str, Any] = {"stem": token, "suffixes": [], "heuristic": True}
    try:
        from kobs.morph.suffix_strip import strip_kannada_suffixes  # type: ignore[import-not-found]

        st_res = strip_kannada_suffixes(token, ctx.config_dir / "suffixes_kn.txt")
        stem_info = {
            "stem": st_res.stem,
            "suffixes": st_res.suffixes,
            "heuristic": True,
        }
    except Exception:
        pass

    ak = explain_aksharas(token)
    return {
        "token": token,
        "freq": freq,
        "rel_freq": round(freq / total_tokens, 8),
        "rank": rank,
        "is_hapax": freq == 1,
        "script_class": classify_script(token),
        "akshara_breakdown": ak.model_dump(),
        "morphology": stem_info,
        "per_domain": per_domain,
        "top_neighbors": [{"token": w, "cooc": c} for w, c in neighbors.most_common(12)],
        "kwic_sample": kwic["items"][:5],
    }


@router.get("/script/heatmap")
def get_script_heatmap(
    ctx: CtxDep,
    domain: str = Query(default="all"),
    limit: int = Query(default=100, ge=10, le=300),
) -> dict[str, Any]:
    """Document x Unicode-block distribution matrix and noise-score histogram."""
    domains = ctx.available_domains() if domain == "all" else [domain]
    docs: list[dict[str, Any]] = []
    for dom in domains:
        meta_path = ctx.cache_dir / "typetables" / f"{dom}_docs.parquet"
        if not meta_path.exists():
            continue
        df = pl.read_parquet(meta_path)
        per_dom = max(10, limit // max(1, len(domains)))
        docs.extend(df.head(per_dom).to_dicts())

    bins = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.01]
    hist = []
    for i in range(len(bins) - 1):
        cnt = sum(1 for d in docs if bins[i] <= float(d["noise_score"]) < bins[i + 1])
        hist.append({"bin": f"{bins[i]:.1f}-{min(1.0, bins[i+1]):.1f}", "count": cnt})

    return {
        "domain": domain,
        "docs": docs[:limit],
        "noise_histogram": hist,
    }


@router.get("/script/worst-docs")
def get_script_worst_docs(
    ctx: CtxDep,
    domain: str = Query(default="all"),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    """Return documents with highest noise scores for inspection."""
    domains = ctx.available_domains() if domain == "all" else [domain]
    frames = []
    for dom in domains:
        meta_path = ctx.cache_dir / "typetables" / f"{dom}_docs.parquet"
        if meta_path.exists():
            frames.append(pl.read_parquet(meta_path))
    if not frames:
        return {"domain": domain, "docs": []}
    all_df = pl.concat(frames).sort("noise_score", descending=True).head(limit)
    return {"domain": domain, "docs": all_df.to_dicts()}


# --- Morphology & Segmentation Bridges (full implementations added in M-H and M-I) ---
@router.get("/morph/stem")
def morph_stem_explorer(
    ctx: CtxDep,
    q: str = Query(default=""),
    hash: str | None = Query(default=None),
) -> dict[str, Any]:
    try:
        from kobs.morph.stem_explorer import query_stem_family  # type: ignore[import-not-found]

        fm = ctx.load_domain_freq_map(hash, "all")
        return query_stem_family(q, fm, ctx.config_dir / "suffixes_kn.txt")
    except ImportError:
        return {"query": q, "families": [], "status": "morph module pending (M-H)"}


@router.get("/morph/reduction")
def morph_reduction(ctx: CtxDep, hash: str | None = Query(default=None)) -> dict[str, Any]:
    eff_hash = ctx.resolve_config(hash).canonical_hash(ctx.corpus_version)
    cache_key = f"morph_red:{eff_hash}"
    cached = ctx.cache.get(cache_key)
    if cached is not None:
        return dict(cached)
    try:
        from kobs.morph.stem_explorer import compute_type_reduction_summary  # type: ignore[import-not-found]
        from kobs.morph.suffix_strip import evaluate_stemmer_gold  # type: ignore[import-not-found]

        fm = ctx.load_domain_freq_map(hash, "all")
        res = compute_type_reduction_summary(fm, ctx.config_dir / "suffixes_kn.txt", ctx.cache_dir / "morph")
        res["gold_eval"] = evaluate_stemmer_gold(
            ctx.annotations_dir / "stems_gold.jsonl", ctx.config_dir / "suffixes_kn.txt"
        )
        ctx.cache.set(cache_key, res)
        return res
    except ImportError:
        return {"units": [], "status": "morph module pending (M-H)"}


@router.get("/morph/spm")
def morph_spm(ctx: CtxDep, vocab: int = Query(default=8000)) -> dict[str, Any]:
    try:
        from kobs.morph.spm import get_spm_metrics  # type: ignore[import-not-found]

        return get_spm_metrics(ctx.cache_dir / "morph", vocab_size=vocab)
    except ImportError:
        return {"vocab_size": vocab, "status": "morph module pending (M-H)"}


@router.get("/seg/sample")
def seg_sample(
    ctx: CtxDep,
    domain: str | None = Query(default=None),
    difficulty: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
) -> dict[str, Any]:
    items = ctx.db.list_seg_candidates(domain=domain, difficulty=difficulty, limit=limit)
    return {"items": items, "total": len(items)}


@router.post("/seg/compare")
def seg_compare(req: SegCompareRequest, ctx: CtxDep) -> dict[str, Any]:
    try:
        from kobs.seg.eval import compare_all_segmenters  # type: ignore[import-not-found]

        return compare_all_segmenters(req.text, ctx.config_dir / "abbreviations_kn.txt", ctx.cache_dir / "seg")
    except ImportError:
        # Minimal fallback until M-I
        return {"text": req.text, "segmenters": {}, "disagreement": False}


@router.post("/seg/annotations")
def seg_save_annotation(req: SegAnnotationSubmit, ctx: CtxDep) -> dict[str, Any]:
    ctx.db.save_seg_annotation(
        req.candidate_id, req.annotator, req.gold_offsets, adjudicated=req.adjudicated, notes=req.notes
    )
    return {"ok": True, "candidate_id": req.candidate_id, "annotator": req.annotator}


@router.get("/seg/eval")
def seg_evaluate(
    ctx: CtxDep,
    annotator: str | None = Query(default=None),
    adjudicated: bool = Query(default=True),
) -> dict[str, Any]:
    try:
        from kobs.seg.eval import evaluate_segmenters_on_db  # type: ignore[import-not-found]

        return evaluate_segmenters_on_db(
            ctx.db, ctx.config_dir / "abbreviations_kn.txt", ctx.cache_dir / "seg",
            annotator=annotator, adjudicated=adjudicated,
        )
    except ImportError:
        anns = ctx.db.list_seg_annotations(annotator=annotator, adjudicated_only=adjudicated)
        return {"annotations_count": len(anns), "metrics": []}


# --- Lab Notebook CRUD ---
@router.get("/notebook/entries")
def list_notebook_entries(ctx: CtxDep) -> dict[str, Any]:
    return {"entries": ctx.db.list_notebook_entries()}


@router.post("/notebook/entries")
def create_notebook_entry(req: NotebookEntryCreate, ctx: CtxDep) -> dict[str, Any]:
    return ctx.db.create_notebook_entry(req.model_dump())


@router.put("/notebook/entries/{entry_id}")
def update_notebook_entry(
    entry_id: int, req: NotebookEntryUpdate, ctx: CtxDep
) -> dict[str, Any]:
    payload = {k: v for k, v in req.model_dump().items() if v is not None}
    updated = ctx.db.update_notebook_entry(entry_id, payload)
    if updated is None:
        raise HTTPException(status_code=404, detail="Notebook entry not found")
    return updated


@router.delete("/notebook/entries/{entry_id}")
def delete_notebook_entry(entry_id: int, ctx: CtxDep) -> dict[str, Any]:
    ok = ctx.db.delete_notebook_entry(entry_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Notebook entry not found")
    return {"deleted": True, "id": entry_id}


# --- Exports ---
@router.post("/export/report")
def export_report(req: ExportReportRequest, ctx: CtxDep) -> dict[str, Any]:
    try:
        from kobs.report.build import build_report_bundle  # type: ignore[import-not-found]

        out = build_report_bundle(
            ctx.root_dir, config_hash=req.config_hash, include_pdf=req.include_pdf, ctx=ctx
        )
        return {"ok": True, **out}
    except ImportError:
        return {"ok": False, "detail": "Report builder implemented in M-G"}


@router.post("/export/phase2")
def export_phase2(req: ExportPhase2Request, ctx: CtxDep) -> dict[str, Any]:
    try:
        from kobs.export.phase2 import run_phase2_export  # type: ignore[import-not-found]

        out = run_phase2_export(ctx.root_dir, config_hash=req.config_hash, seed=req.seed)
        return {"ok": True, **out}
    except ImportError:
        return {"ok": False, "detail": "Phase-2 exporter implemented in M-J"}


@router.get("/export/download/{file_name}")
def download_export_file(file_name: str, ctx: CtxDep) -> FileResponse:
    safe_name = Path(file_name).name
    for base in (ctx.report_dir, ctx.processed_dir, ctx.data_dir):
        cand = base / safe_name
        if cand.exists() and cand.is_file():
            return FileResponse(path=str(cand), filename=safe_name)
    raise HTTPException(status_code=404, detail="Export file not found")
