"""Tests for the Phase-1 report generator (figures, tables, Markdown, LaTeX, PDF)."""

from __future__ import annotations

from pathlib import Path

import orjson

from kobs.report.build import build_report_bundle
from kobs.store.typetable import build_domain_typetable


def test_build_report_bundle_creates_all_artifacts(tmp_path: Path) -> None:
    root = tmp_path / "ws"
    (root / "config").mkdir(parents=True)
    (root / "data" / "interim" / "wiki").mkdir(parents=True)
    (root / "data" / "cache" / "typetables").mkdir(parents=True)

    lines = (Path(__file__).parent / "fixtures" / "sample_corpus.txt").read_text(encoding="utf-8").splitlines()
    docs = [
        {"doc_id": f"w_{i}", "domain": "wiki", "title": f"W{i}", "text": "\n".join(lines[i : i + 30])}
        for i in range(0, len(lines), 30)
    ]
    jsonl = root / "data" / "interim" / "wiki" / "docs.jsonl"
    jsonl.write_bytes(b"".join(orjson.dumps(d) + b"\n" for d in docs))
    build_domain_typetable(
        jsonl,
        root / "data" / "cache" / "typetables" / "wiki.parquet",
        root / "data" / "cache" / "typetables" / "wiki_docs.parquet",
        domain="wiki",
    )

    res = build_report_bundle(root, include_pdf=True)
    report_dir = Path(res["report_dir"])
    assert (report_dir / "REPORT.md").exists()
    assert (report_dir / "REPORT.tex").exists()
    assert (report_dir / "figures_bundle.pdf").exists()

    md_text = (report_dir / "REPORT.md").read_text(encoding="utf-8")
    assert "DRAFT: replace with team's analysis" in md_text
    assert "Zipf" in md_text and "Heaps" in md_text

    assert (report_dir / "tables" / "cleaning_waterfall.csv").exists()
    assert (report_dir / "tables" / "cleaning_waterfall.tex").exists()
    assert (report_dir / "tables" / "coverage_targets.csv").exists()
    assert (report_dir / "figures" / "fig_waterfall.png").exists()
    assert (report_dir / "figures" / "fig_waterfall.pdf").exists()
    assert (report_dir / "figures" / "fig_zipf.pdf").exists()
