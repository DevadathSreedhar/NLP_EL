"""Typer CLI entrypoint for Kannada Corpus Observatory (kobs)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import orjson
import typer

from kobs import __version__
from kobs.ingest.format_audit import normalize_file_format
from kobs.ingest.pipeline import run_ingestion
from kobs.store.typetable import TypeTablePipelineEngine, build_domain_typetable
from kobs.text.akshara import explain_aksharas

app = typer.Typer(
    name="kobs",
    help="Kannada Corpus Observatory — reproducible corpus pipeline, analytics, and web server.",
    no_args_is_help=True,
)


def _project_root() -> Path:
    return Path.cwd()


@app.command()
def version() -> None:
    """Print kobs version."""
    typer.echo(f"kobs {__version__}")


@app.command()
def akshara(word: str) -> None:
    """Inspect orthographic-syllable (akshara) segmentation and length metrics for a word."""
    info = explain_aksharas(word)
    typer.echo(f"Text:       {info.text}")
    typer.echo(f"Aksharas:   {info.aksharas} ({info.metrics.aksharas})")
    typer.echo(f"Graphemes:  {info.graphemes} ({info.metrics.graphemes})")
    typer.echo(f"Codepoints: {info.metrics.codepoints}")


@app.command()
def ingest(
    all_domains: Annotated[bool, typer.Option("--all", help="Ingest all configured domains.")] = False,
    domain: Annotated[list[str] | None, typer.Option("--domain", help="Specific domain(s): wiki, news, web, lit.")] = None,
    sample: Annotated[bool, typer.Option("--sample", help="Run in fast --sample mode.")] = False,
    max_docs: Annotated[int, typer.Option("--max-docs", help="Max docs per domain in --sample mode.")] = 300,
) -> None:
    """Acquire corpora, run format audit (file/iconv/dos2unix), filter legacy ASCII, update manifest."""
    root = _project_root()
    targets = ["wiki", "news", "web", "lit"] if all_domains else (domain or ["wiki", "news", "web"])
    manifest = run_ingestion(root, domains=targets, sample_mode=sample, max_docs_sample=max_docs)
    typer.echo("Ingestion complete. Summary:")
    for dom, info in manifest.get("sources", {}).items():
        s0 = info.get("token_counts", {}).get("raw_s0", 0)
        typer.echo(f"  {dom}: docs={info.get('doc_count', 0):,}, raw_tokens={s0:,}, excluded_legacy={info.get('excluded_legacy_docs', 0)}")


@app.command("audit-file")
def audit_file(
    raw_path: Annotated[Path, typer.Argument(help="Input raw file path.")],
    out_path: Annotated[Path, typer.Argument(help="Output UTF-8 LF normalized path.")],
    domain: Annotated[str, typer.Option("--domain", help="Domain label.")] = "custom",
) -> None:
    """Run file/charset-normalizer audit and convert to UTF-8 + LF."""
    rec = normalize_file_format(raw_path, out_path, domain=domain)
    typer.echo(orjson.dumps(rec.model_dump(), option=orjson.OPT_INDENT_2).decode("utf-8"))


@app.command()
def precompute(
    domain: Annotated[list[str] | None, typer.Option("--domain", help="Domain(s) to precompute.")] = None,
    force: Annotated[bool, typer.Option("--force", help="Rebuild existing TypeTables.")] = False,
) -> None:
    """Build Parquet TypeTables and precompute presets, ladders, and leave-one-out ablations."""
    root = _project_root()
    interim_dir = root / "data" / "interim"
    cache_dir = root / "data" / "cache"
    targets = domain or sorted(p.name for p in interim_dir.iterdir() if p.is_dir() and (p / "docs.jsonl").exists())

    built: list[str] = []
    for dom in targets:
        docs_jsonl = interim_dir / dom / "docs.jsonl"
        if not docs_jsonl.exists():
            continue
        tt_path = cache_dir / "typetables" / f"{dom}.parquet"
        meta_path = cache_dir / "typetables" / f"{dom}_docs.parquet"
        if not force and tt_path.exists() and meta_path.exists():
            built.append(dom)
            typer.echo(f"[typetable] {dom}: using existing {tt_path.name}")
            continue
        stats = build_domain_typetable(
            docs_jsonl=docs_jsonl,
            out_typetable_parquet=tt_path,
            out_docs_meta_parquet=meta_path,
            domain=dom,
        )
        built.append(dom)
        typer.echo(
            f"[typetable] {dom}: docs={stats['docs_total']:,}, raw_tokens={stats['raw_tokens']:,}, "
            f"raw_types={stats['distinct_raw_types']:,}, near_dup_docs={stats['near_dup_docs']:,}"
        )

    engine = TypeTablePipelineEngine(cache_dir)
    res = engine.precompute_ladders_and_ablations(built)
    std = res["presets"]["standard"]["domains"]
    typer.echo(f"[precompute] Standard config hash: {res['presets']['standard']['config_hash']}")
    for dom, info in std.items():
        typer.echo(
            f"  {dom}: tokens={info['tokens']:,}, types={info['types']:,}, "
            f"TTR={info['ttr']:.4f}, hapax%={info['hapax_pct']:.2f}%, time={info['elapsed_ms']}ms"
        )


@app.command()
def dev(
    host: Annotated[str, typer.Option("--host", help="Bind host.")] = "127.0.0.1",
    port: Annotated[int, typer.Option("--port", help="API port.")] = 8000,
) -> None:
    """Start the FastAPI backend server."""
    import uvicorn

    uvicorn.run("kobs.api.main:app", host=host, port=port, reload=False)


@app.command()
def report(
    config_hash: Annotated[str | None, typer.Option("--hash", help="Pipeline config hash.")] = None,
) -> None:
    """Generate the Phase 1 report bundle (Markdown, LaTeX, PNG/PDF figures, CSV/LaTeX tables)."""
    from kobs.report.build import build_report_bundle

    res = build_report_bundle(_project_root(), config_hash=config_hash, include_pdf=True)
    typer.echo(f"Report generated at: {res['report_dir']}")
    typer.echo(f"  Markdown: {res['markdown']}")
    typer.echo(f"  PDF bundle: {res['figures_bundle_pdf']}")


@app.command("sample-seg")
def sample_seg(
    count: Annotated[int, typer.Option("--count", help="Number of stratified candidates (>=400).")] = 420,
    seed: Annotated[int, typer.Option("--seed", help="Random seed.")] = 42,
) -> None:
    """Sample >=400 stratified segmentation candidate windows into SQLite and train Punkt."""
    from kobs.seg.eval import sample_stratified_candidates
    from kobs.seg.punkt_seg import train_punkt_model
    from kobs.store.db import AppDB

    root = _project_root()
    db = AppDB(root / "data" / "kobs.sqlite")
    n_sampled = sample_stratified_candidates(root / "data" / "interim", db, target_count=count, seed=seed)
    typer.echo(f"Sampled {n_sampled} stratified segmentation candidates into data/kobs.sqlite")

    # Train Punkt unsupervised on up to 500 docs across domains
    train_texts: list[str] = []
    interim = root / "data" / "interim"
    for dom_dir in sorted(interim.iterdir()):
        jsonl = dom_dir / "docs.jsonl"
        if not jsonl.exists():
            continue
        with jsonl.open("rb") as fh:
            for idx, line in enumerate(fh):
                if idx >= 150:
                    break
                if line.strip():
                    train_texts.append(str(orjson.loads(line).get("text", "")))
    train_punkt_model(train_texts, model_path=root / "data" / "cache" / "seg" / "punkt.pkl")
    typer.echo(f"Trained Punkt tokenizer on {len(train_texts)} corpus documents.")
