"""Pipeline execution, SSE jobs, waterfall, removed tokens, format audit, and diff endpoints."""

from __future__ import annotations

import random
from typing import Annotated, Any, Literal

import orjson
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse

from kobs.api.context import AppContext
from kobs.api.schemas import PipelineRunRequest, PipelineRunResponse
from kobs.text.clean_stages import (
    STAGE_METADATA,
    PipelineConfig,
    StageId,
    apply_single_stage,
    default_standard_config,
    preset_config,
)
from kobs.text.tokenize import classify_script, tokenize_raw

router = APIRouter(tags=["pipeline"])


def get_ctx(request: Request) -> AppContext:
    ctx: AppContext = request.app.state.ctx
    return ctx


CtxDep = Annotated[AppContext, Depends(get_ctx)]


@router.get("/meta")
def get_meta(ctx: CtxDep) -> dict[str, Any]:
    """Return available domains, corpus version, stage schemas/rationales, and presets."""
    std = default_standard_config()
    presets = {
        name: {
            "hash": preset_config(name).canonical_hash(ctx.corpus_version),
            "stages": {k: v.model_dump() for k, v in preset_config(name).stages.items()},
        }
        for name in ("raw", "minimal", "standard", "aggressive")
    }
    param_schemas = {
        "S0": {},
        "S1": {
            "url_mode": ["remove", "placeholder"],
            "email_mode": ["remove", "placeholder"],
            "mention_mode": ["remove", "placeholder"],
        },
        "S2": {
            "form": ["NFC"],
            "strip_controls": "bool",
            "normalize_confusables": "bool",
        },
        "S3": {"mode": ["keep", "strip_all", "strip_redundant", "report_only"]},
        "S4": {"mode": ["strip", "keep_separate", "drop"]},
        "S5": {"mode": ["drop", "placeholder", "keep", "normalize_ascii"]},
        "S6": {"mode": ["pure_kannada", "keep_latin_placeholder", "drop_foreign", "keep_all"]},
        "S7": {"exact_line": "bool", "near_doc": "bool", "jaccard_threshold": "float"},
        "S8": {"min_kannada_ratio": "float", "min_tokens": "int", "max_repeated_ngram_ratio": "float"},
        "S9": {"hapax_threshold": "int", "suggest_levenshtein": "bool"},
    }
    stages_info = [
        {
            "id": sid,
            **STAGE_METADATA[sid],
            "params_schema": param_schemas.get(sid, {}),
        }
        for sid in ("S0", "S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9")
    ]
    return {
        "corpus_version": ctx.corpus_version,
        "domains": ctx.available_domains(),
        "default_config_hash": std.canonical_hash(ctx.corpus_version),
        "stages": stages_info,
        "presets": presets,
    }


@router.get("/audit")
def get_audit(ctx: CtxDep) -> dict[str, Any]:
    """Return format audit records, manifest, and legacy ASCII exclusions."""
    manifest_path = ctx.data_dir / "manifest.json"
    audit_path = ctx.data_dir / "format_audit.json"
    exclusions_path = ctx.raw_dir / "exclusions.jsonl"

    manifest = orjson.loads(manifest_path.read_bytes()) if manifest_path.exists() else {}
    audits = orjson.loads(audit_path.read_bytes()) if audit_path.exists() else []
    exclusions: list[dict[str, Any]] = []
    if exclusions_path.exists():
        for line in exclusions_path.read_bytes().splitlines():
            if line.strip():
                exclusions.append(orjson.loads(line))
    return {
        "manifest": manifest,
        "format_audit": audits,
        "legacy_exclusions": exclusions[:500],
        "legacy_exclusion_total": len(exclusions),
    }


def _resolve_req_config(req: PipelineRunRequest) -> PipelineConfig:
    if req.preset is not None:
        return preset_config(req.preset)
    cfg = default_standard_config()
    if req.stages:
        for sid, scfg in req.stages.items():
            cfg.stages[sid] = scfg
    return cfg


@router.post("/pipeline/run", response_model=PipelineRunResponse)
def run_pipeline(req: PipelineRunRequest, ctx: CtxDep) -> PipelineRunResponse:
    """Evaluate a cleaning pipeline config across domains (sync fast-path or async job)."""
    cfg = _resolve_req_config(req)
    cfg_hash = ctx.register_config(cfg)
    domains = req.domains or ctx.available_domains()

    if req.async_mode:
        def _work(progress_cb: Any) -> dict[str, Any]:
            progress_cb(0.1, f"Evaluating {len(domains)} domains...")
            res = ctx.engine.evaluate_all_domains(domains, cfg, include_stage_reports=False)
            progress_cb(1.0, "Done")
            return res

        job_id = ctx.jobs.submit(f"pipeline:{cfg_hash}", _work)
        return PipelineRunResponse(config_hash=cfg_hash, job_id=job_id, result=None)

    res = ctx.engine.evaluate_all_domains(domains, cfg, include_stage_reports=False)
    return PipelineRunResponse(config_hash=cfg_hash, job_id=None, result=res)


@router.get("/jobs/{job_id}")
def get_job_status(job_id: str, ctx: CtxDep) -> dict[str, Any]:
    st = ctx.jobs.get(job_id)
    if st is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return st.model_dump()


@router.get("/jobs/{job_id}/events")
async def stream_job_events(job_id: str, ctx: CtxDep) -> StreamingResponse:
    """SSE stream of progress events for a background job."""
    if ctx.jobs.get(job_id) is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return StreamingResponse(ctx.jobs.stream_events(job_id), media_type="text/event-stream")


@router.get("/pipeline/{cfg_hash}/summary")
def get_pipeline_summary(
    cfg_hash: str,
    request: Request,
    response: Response,
    ctx: CtxDep,
    domains: str | None = Query(default=None),
) -> dict[str, Any]:
    """Return per-domain summary KPIs and StageReports for a config hash."""
    if request.headers.get("if-none-match") == f'"{cfg_hash}"':
        response.status_code = 304
        return {}
    cfg = ctx.resolve_config(cfg_hash)
    target_domains = (
        [d.strip() for d in domains.split(",") if d.strip()]
        if domains
        else ctx.available_domains()
    )
    res = ctx.engine.evaluate_all_domains(target_domains, cfg, include_stage_reports=True)
    response.headers["ETag"] = f'"{cfg_hash}"'
    return res


@router.get("/pipeline/{cfg_hash}/waterfall")
def get_pipeline_waterfall(
    cfg_hash: str,
    response: Response,
    ctx: CtxDep,
    domain: str = Query(default="wiki"),
) -> dict[str, Any]:
    """Return stage-by-stage token & type waterfall for a domain."""
    cfg = ctx.resolve_config(cfg_hash)
    if domain not in ctx.available_domains():
        avail = ctx.available_domains()
        if not avail:
            return {"domain": domain, "config_hash": cfg_hash, "stages": []}
        domain = avail[0]
    res = ctx.engine.evaluate_domain(domain, cfg, include_stage_reports=True)
    response.headers["ETag"] = f'"{cfg_hash}"'
    stages = [
        {
            "stage_id": r["stage_id"],
            "stage_name": r["stage_name"],
            "enabled": r["enabled"],
            "tokens_before": r["tokens_before"],
            "tokens_after": r["tokens_after"],
            "tokens_delta": r["tokens_before"] - r["tokens_after"],
            "types_before": r["types_before"],
            "types_after": r["types_after"],
            "types_delta": r["types_before"] - r["types_after"],
            "hapax_before": r["hapax_before"],
            "hapax_after": r["hapax_after"],
            "summary": r["summary"],
            "extra": r.get("extra", {}),
        }
        for r in res.get("stage_reports", [])
    ]
    return {"domain": domain, "config_hash": cfg_hash, "stages": stages}


@router.get("/pipeline/{cfg_hash}/removed")
def get_removed_tokens(
    cfg_hash: str,
    ctx: CtxDep,
    stage: Annotated[StageId, Query()] = "S6",
    domain: str = Query(default="wiki"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    q: str = Query(default=""),
    sort: Literal["freq_desc", "freq_asc", "token"] = Query(default="freq_desc"),
) -> dict[str, Any]:
    """Return paginated sample of removed or transformed tokens for a stage."""
    cfg = ctx.resolve_config(cfg_hash)
    if domain not in ctx.available_domains():
        avail = ctx.available_domains()
        if not avail:
            return {"items": [], "total": 0, "page": page, "page_size": page_size}
        domain = avail[0]
    res = ctx.engine.evaluate_domain(domain, cfg, include_stage_reports=True)
    target_report = next(
        (r for r in res.get("stage_reports", []) if r["stage_id"] == stage), None
    )
    items = list(target_report.get("sample_changed", [])) if target_report else []
    for it in items:
        it["script_class"] = classify_script(it["raw_token"])

    if q:
        q_low = q.lower()
        items = [it for it in items if q_low in it["raw_token"].lower()]

    if sort == "freq_desc":
        items.sort(key=lambda x: x["frequency"], reverse=True)
    elif sort == "freq_asc":
        items.sort(key=lambda x: x["frequency"])
    else:
        items.sort(key=lambda x: x["raw_token"])

    total = len(items)
    start = (page - 1) * page_size
    return {
        "domain": domain,
        "stage": stage,
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": items[start : start + page_size],
    }


def _annotate_line_tokens(line: str, cfg: PipelineConfig) -> dict[str, Any]:
    raw_toks = tokenize_raw(line)
    spans: list[dict[str, Any]] = []
    cleaned_toks: list[str] = []
    order: tuple[StageId, ...] = ("S1", "S2", "S3", "S4", "S5", "S6")

    for rtok in raw_toks:
        cur = [rtok]
        changed_by: list[str] = []
        for sid in order:
            scfg = cfg.stages.get(sid)
            if scfg is None or not scfg.enabled:
                continue
            nxt: list[str] = []
            for t in cur:
                nxt.extend(apply_single_stage(t, sid, scfg.params))
            if nxt != cur:
                changed_by.append(sid)
            cur = nxt
            if not cur:
                break

        cleaned_toks.extend(cur)
        status = "kept" if cur == [rtok] else ("removed" if not cur else "transformed")
        spans.append(
            {
                "raw": rtok,
                "cleaned": cur,
                "status": status,
                "stages": changed_by,
            }
        )

    return {
        "raw_line": line,
        "cleaned_line": " ".join(cleaned_toks),
        "spans": spans,
    }


@router.get("/diff")
def get_diff(
    ctx: CtxDep,
    domain: str = Query(default="wiki"),
    doc_id: str | None = Query(default=None),
    random_doc: int = Query(default=0, alias="random"),
    config_a: str | None = Query(default=None),
    config_b: str | None = Query(default=None),
) -> dict[str, Any]:
    """Return line-level raw-vs-cleaned spans with per-stage attribution."""
    docs = ctx.load_domain_docs(domain, limit=250)
    if not docs:
        return {"domain": domain, "doc_id": None, "lines": []}

    chosen = None
    if doc_id:
        chosen = next((d for d in docs if d.get("doc_id") == doc_id), None)
    if chosen is None:
        chosen = random.choice(docs) if random_doc else docs[0]

    cfg_b = ctx.resolve_config(config_b)
    cfg_a = ctx.resolve_config(config_a) if config_a else preset_config("raw")

    text_lines = [ln for ln in str(chosen.get("text", "")).splitlines() if ln.strip()][:40]
    annotated_b = [_annotate_line_tokens(ln, cfg_b) for ln in text_lines]
    annotated_a = [_annotate_line_tokens(ln, cfg_a) for ln in text_lines]

    return {
        "domain": domain,
        "doc_id": chosen.get("doc_id"),
        "title": chosen.get("title", ""),
        "config_a_hash": cfg_a.canonical_hash(ctx.corpus_version),
        "config_b_hash": cfg_b.canonical_hash(ctx.corpus_version),
        "lines": annotated_b,
        "lines_a": annotated_a,
    }
