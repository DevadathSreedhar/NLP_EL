"""End-to-end ingestion coordinator: sources, format audit, legacy exclusions, manifest."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import orjson
import yaml

from kobs.ingest.format_audit import (
    FormatAuditRecord,
    LegacyExclusionRecord,
    is_legacy_ascii_kannada,
    normalize_file_format,
    save_audit_log,
)
from kobs.ingest.literature import ingest_literature
from kobs.ingest.news import ingest_news
from kobs.ingest.web import compute_cross_domain_overlap, ingest_web_slice
from kobs.ingest.wiki import download_dump, extract_mediawiki_bz2, ingest_wiki_via_hf_api


def _filter_legacy_ascii_docs(
    docs_jsonl: Path,
    domain: str,
    exclusions_path: Path,
) -> tuple[int, int, int]:
    """Filter out legacy Nudi/Baraha ASCII-Kannada docs from ``docs_jsonl`` and log exclusions."""
    if not docs_jsonl.exists():
        return 0, 0, 0

    kept_lines: list[bytes] = []
    kept_tokens = 0
    excluded_count = 0

    with docs_jsonl.open("rb") as fh, exclusions_path.open("ab") as ex_fh:
        for line in fh:
            if not line.strip():
                continue
            rec = orjson.loads(line)
            text = rec.get("text", "")
            is_legacy, latin_ratio, reason = is_legacy_ascii_kannada(text)
            if is_legacy:
                excluded_count += 1
                ex = LegacyExclusionRecord(
                    domain=domain,
                    doc_id=rec.get("doc_id", ""),
                    reason=reason,
                    latin_ratio=latin_ratio,
                    kannada_chars=0,
                    sample_snippet=text[:180],
                )
                ex_fh.write(orjson.dumps(ex.model_dump()) + b"\n")
            else:
                kept_lines.append(line if line.endswith(b"\n") else line + b"\n")
                kept_tokens += len(text.split())

    docs_jsonl.write_bytes(b"".join(kept_lines))
    return len(kept_lines), kept_tokens, excluded_count


def run_ingestion(
    root_dir: Path,
    domains: list[str],
    sample_mode: bool = False,
    max_docs_sample: int = 300,
    user_agent: str = "KannadaCorpusObservatory/0.1 (Academic NLP Research; mailto:kobs-nlp@example.org)",
) -> dict[str, Any]:
    """Run ingestion, format audit, legacy exclusion, and manifest update for selected domains."""
    cfg_path = root_dir / "config" / "corpus.yaml"
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))

    data_dir = root_dir / "data"
    raw_dir = data_dir / "raw"
    interim_dir = data_dir / "interim"
    docs_dir = root_dir / "docs"
    rules_doc_path = docs_dir / "CLEANING_RULES.md"
    exclusions_path = raw_dir / "exclusions.jsonl"
    exclusions_path.parent.mkdir(parents=True, exist_ok=True)
    if not exclusions_path.exists():
        exclusions_path.write_bytes(b"")

    manifest_path = data_dir / "manifest.json"
    if manifest_path.exists():
        manifest: dict[str, Any] = orjson.loads(manifest_path.read_bytes())
    else:
        manifest = {
            "corpus_version": cfg.get("corpus_version", "1.0.0"),
            "seed": cfg.get("seed", 42),
            "sample_mode": sample_mode,
            "sources": {},
            "cross_domain_overlap": {},
        }

    manifest["sample_mode"] = sample_mode
    manifest["updated_at"] = datetime.now(UTC).isoformat()

    audit_path = data_dir / "format_audit.json"
    existing_audits: dict[str, FormatAuditRecord] = {}
    if audit_path.exists():
        for item in orjson.loads(audit_path.read_bytes()):
            rec = FormatAuditRecord(**item)
            existing_audits[rec.domain] = rec

    domain_cfg = cfg.get("domains", {})

    for dom in domains:
        if dom not in domain_cfg:
            raise ValueError(f"Unknown domain: {dom}")
        print(f"[ingest] Starting domain '{dom}' (sample_mode={sample_mode})...", flush=True)
        dcfg = domain_cfg[dom]
        source_url = dcfg.get("dump_url") or ""

        if dom == "wiki":
            out_raw_txt = raw_dir / "wiki" / "wiki_raw.txt"
            out_docs_jsonl = interim_dir / "wiki" / "docs.jsonl"
            if sample_mode:
                try:
                    ingest_wiki_via_hf_api(
                        out_raw_txt, out_docs_jsonl, user_agent=user_agent, max_docs=max_docs_sample
                    )
                    source_url = "https://huggingface.co/datasets/wikimedia/wikipedia"
                except Exception:
                    bz2_path = raw_dir / "wiki" / "knwiki-latest-pages-articles.xml.bz2"
                    download_dump(dcfg["dump_url"], bz2_path, user_agent=user_agent)
                    extract_mediawiki_bz2(
                        bz2_path, out_raw_txt, out_docs_jsonl, max_docs=max_docs_sample
                    )
            else:
                bz2_path = raw_dir / "wiki" / "knwiki-latest-pages-articles.xml.bz2"
                try:
                    download_dump(dcfg["dump_url"], bz2_path, user_agent=user_agent, timeout=300.0)
                    extract_mediawiki_bz2(bz2_path, out_raw_txt, out_docs_jsonl)
                except Exception:
                    ingest_wiki_via_hf_api(
                        out_raw_txt, out_docs_jsonl, user_agent=user_agent, max_docs=50000
                    )
                    source_url = "https://huggingface.co/datasets/wikimedia/wikipedia"
            raw_file = out_raw_txt
            docs_jsonl = out_docs_jsonl

        elif dom == "news":
            res = ingest_news(
                raw_dir=raw_dir,
                interim_dir=interim_dir,
                sites=dcfg.get("sites", []),
                user_agent=user_agent,
                delay_seconds=float(dcfg.get("delay_seconds", 1.5)),
                target_tokens=60_000 if sample_mode else int(dcfg.get("target_tokens", 3_000_000)),
                max_pages_total=40 if sample_mode else int(dcfg.get("max_pages_per_site", 5000)),
            )
            raw_file = Path(str(res["source_file"]))
            docs_jsonl = Path(str(res["docs_jsonl"]))
            source_url = ", ".join(s["base_url"] for s in dcfg.get("sites", []))

        elif dom == "web":
            res = ingest_web_slice(
                raw_dir=raw_dir,
                interim_dir=interim_dir,
                candidates=dcfg.get("hf_candidates", []),
                user_agent=user_agent,
                seed=int(cfg.get("seed", 42)),
                target_tokens=80_000 if sample_mode else int(dcfg.get("target_tokens", 3_000_000)),
                max_docs=max_docs_sample if sample_mode else None,
            )
            raw_file = Path(str(res["source_file"]))
            docs_jsonl = Path(str(res["docs_jsonl"]))
            source_url = str(res.get("source_name", "HuggingFace web slice"))

        elif dom == "lit":
            res = ingest_literature(
                raw_dir=raw_dir,
                interim_dir=interim_dir,
                dump_url=dcfg["dump_url"],
                user_agent=user_agent,
                max_docs=max_docs_sample if sample_mode else None,
            )
            raw_file = Path(str(res["source_file"]))
            docs_jsonl = Path(str(res["docs_jsonl"]))

        else:
            continue

        # Format audit: convert raw plain-text dump to guaranteed UTF-8 LF
        if raw_file.exists():
            norm_path = interim_dir / dom / f"{dom}_norm.txt"
            audit_rec = normalize_file_format(raw_file, norm_path, domain=dom, rules_doc_path=rules_doc_path)
            existing_audits[dom] = audit_rec
            raw_bytes = raw_file.stat().st_size
            raw_sha256 = hashlib.sha256(raw_file.read_bytes()).hexdigest()
        else:
            raw_bytes = 0
            raw_sha256 = ""

        kept_docs, kept_tokens, excluded_legacy = _filter_legacy_ascii_docs(
            docs_jsonl, domain=dom, exclusions_path=exclusions_path
        )

        manifest["sources"][dom] = {
            "name": dcfg.get("name", dom),
            "domain": dom,
            "url": source_url,
            "retrieved_at": datetime.now(UTC).isoformat(),
            "license": dcfg.get("license", "Unknown"),
            "sha256": raw_sha256,
            "raw_bytes": raw_bytes,
            "doc_count": kept_docs,
            "excluded_legacy_docs": excluded_legacy,
            "token_counts": {"raw_s0": kept_tokens},
        }

    # Compute web vs news overlap if both present
    web_jsonl = interim_dir / "web" / "docs.jsonl"
    news_jsonl = interim_dir / "news" / "docs.jsonl"
    if web_jsonl.exists() and news_jsonl.exists():
        manifest["cross_domain_overlap"]["news_vs_web"] = compute_cross_domain_overlap(
            news_jsonl, web_jsonl
        )

    save_audit_log(list(existing_audits.values()), audit_path)
    manifest_path.write_bytes(orjson.dumps(manifest, option=orjson.OPT_INDENT_2))
    _write_data_sources_md(manifest, docs_dir / "DATA_SOURCES.md")
    return manifest


def _write_data_sources_md(manifest: dict[str, Any], out_path: Path) -> None:
    lines = [
        "# Data Sources & Licensing (`docs/DATA_SOURCES.md`)",
        "",
        f"- **Corpus version:** `{manifest.get('corpus_version')}`",
        f"- **Sample mode:** `{manifest.get('sample_mode')}`",
        f"- **Last updated:** `{manifest.get('updated_at')}`",
        "",
        "## Policy",
        "- **Academic Use Only:** Scraped news articles (`news`) are stored strictly locally for academic NLP research and must never be redistributed.",
        "- **Open Licenses:** Kannada Wikipedia (`wiki`) is CC BY-SA 4.0; Kannada Wikisource (`lit`) is Public Domain / CC BY-SA; web slice (`web`) follows upstream open dataset licenses.",
        "",
        "## Domain Inventory",
        "",
        "| Domain | Source | License | Docs | Raw S0 Tokens | Raw Bytes | Legacy Excluded |",
        "| :--- | :--- | :--- | ---: | ---: | ---: | ---: |",
    ]
    for dom, info in manifest.get("sources", {}).items():
        s0 = info.get("token_counts", {}).get("raw_s0", 0)
        lines.append(
            f"| `{dom}` | {info.get('name')} | {info.get('license')} | "
            f"{info.get('doc_count', 0):,} | {s0:,} | {info.get('raw_bytes', 0):,} | "
            f"{info.get('excluded_legacy_docs', 0):,} |"
        )
    overlap = manifest.get("cross_domain_overlap", {}).get("news_vs_web")
    if overlap:
        lines.extend(
            [
                "",
                "## Cross-Domain Overlap (`news` vs `web`)",
                f"- News docs indexed: {overlap.get('docs_a', 0):,}",
                f"- Web docs checked: {overlap.get('docs_b', 0):,}",
                f"- Near-duplicates in web matching news (MinHash Jaccard >= 0.85): {overlap.get('near_dups_in_b', 0):,} ({overlap.get('overlap_rate', 0.0):.2%})",
            ]
        )
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
