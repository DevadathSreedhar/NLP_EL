"""Report bundle builder: Markdown + LaTeX + figures + tables + observation prompts."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from kobs.api.context import AppContext
from kobs.report.figures import generate_report_figures
from kobs.report.tables import write_csv_and_latex_table
from kobs.stats.coverage import compute_coverage
from kobs.stats.domain_compare import DomainComparisonReport, compute_domain_comparison
from kobs.stats.heaps import HeapsReport, compute_heaps
from kobs.stats.lengths import compute_word_length_stats
from kobs.stats.typetoken import compute_typetoken
from kobs.stats.zipf import ZipfAnalysisReport, compute_zipf_analysis
from kobs.text.clean_stages import apply_token_stages
from kobs.text.tokenize import tokenize_raw


def build_report_bundle(
    root_dir: Path,
    config_hash: str | None = None,
    include_pdf: bool = True,
    ctx: AppContext | None = None,
) -> dict[str, Any]:
    """Generate report/ Markdown, LaTeX, PNG/PDF figures, and CSV/LaTeX tables."""
    _ = include_pdf
    ctx = ctx or AppContext(root_dir)
    cfg = ctx.resolve_config(config_hash)
    eff_hash = cfg.canonical_hash(ctx.corpus_version)

    report_dir = root_dir / "report"
    figures_dir = report_dir / "figures"
    tables_dir = report_dir / "tables"
    report_dir.mkdir(parents=True, exist_ok=True)

    domains = ctx.available_domains()
    primary_dom = domains[0] if domains else "wiki"
    eval_res = ctx.engine.evaluate_all_domains(domains, cfg, include_stage_reports=False)
    primary_eval = ctx.engine.evaluate_domain(primary_dom, cfg, include_stage_reports=True)
    all_fm = ctx.load_domain_freq_map(eff_hash, "all")
    tt = compute_typetoken(all_fm, top_k=50)
    cov = compute_coverage(all_fm)

    zipf_cached = ctx.cache.get(f"zipf:{eff_hash}:all:None:None")
    zipf = (
        ZipfAnalysisReport.model_validate(zipf_cached)
        if zipf_cached is not None
        else compute_zipf_analysis(all_fm)
    )

    heaps_cached = ctx.cache.get(f"heaps:{eff_hash}:all")
    if heaps_cached is not None:
        heaps = HeapsReport.model_validate(heaps_cached)
    else:
        doc_toks: list[list[str]] = []
        for d in domains:
            for doc in ctx.load_domain_docs(d, limit=100):
                toks: list[str] = []
                for rt in tokenize_raw(str(doc.get("text", ""))):
                    toks.extend(apply_token_stages(rt, cfg, up_to_stage="S6"))
                if toks:
                    doc_toks.append(toks)
        heaps = compute_heaps(doc_toks, n_seeds=4, n_checkpoints=35)

    word_len = compute_word_length_stats(all_fm, metric="aksharas")

    comp_cached = ctx.cache.get(f"compare:{eff_hash}:True")
    if comp_cached is not None:
        comp = DomainComparisonReport.model_validate(comp_cached)
    else:
        domain_freqs = {d: ctx.load_domain_freq_map(eff_hash, d) for d in domains}
        comp = compute_domain_comparison(domain_freqs)

    _ = eval_res
    primary_stages = primary_eval.get("stage_reports", [])
    waterfall_rows = [
        {
            "stage_id": r["stage_id"],
            "stage_name": r["stage_name"],
            "tokens_before": r["tokens_before"],
            "tokens_after": r["tokens_after"],
            "types_before": r["types_before"],
            "types_after": r["types_after"],
            "hapax_after": r["hapax_after"],
        }
        for r in primary_stages
    ]

    # Tables
    write_csv_and_latex_table(
        waterfall_rows, tables_dir, "cleaning_waterfall", f"Cleaning Pipeline Waterfall ({primary_dom})"
    )
    write_csv_and_latex_table(
        [t.model_dump() for t in cov.targets], tables_dir, "coverage_targets", "Vocabulary Coverage Targets (10%-99%)"
    )
    write_csv_and_latex_table(
        [r.model_dump() for r in tt.rows[:25]], tables_dir, "top_25_types", "Top 25 Kannada Token Types"
    )
    dom_rows = [{"domain": d, **comp.feature_vectors[d]} for d in domains]
    write_csv_and_latex_table(dom_rows, tables_dir, "domain_summary", "Cross-Domain Summary Features")

    # Figures
    figs = generate_report_figures(
        root_dir=root_dir,
        figures_dir=figures_dir,
        waterfall_data=waterfall_rows,
        coverage_data=cov.model_dump(),
        zipf_data=zipf.model_dump(),
        heaps_data=heaps.model_dump(),
        lengths_data={"word_lengths": word_len.model_dump()},
        compare_data=comp.model_dump(),
    )

    # Notebook entries & automated observation prompts
    nb_entries = ctx.db.list_notebook_entries()
    s0_toks = waterfall_rows[0]["tokens_before"] if waterfall_rows else tt.tokens
    s9_toks = waterfall_rows[-1]["tokens_after"] if waterfall_rows else tt.tokens
    s0_hapax = primary_stages[0]["hapax_before"] if primary_stages else tt.hapax_count
    s9_hapax = primary_stages[-1]["hapax_after"] if primary_stages else tt.hapax_count

    md_lines = [
        "# Kannada Corpus Observatory — Phase 1 NLP Report",
        "",
        f"- **Generated:** {datetime.now(UTC).isoformat()}",
        f"- **Active Pipeline Config Hash:** `{eff_hash}`",
        f"- **Domains:** {', '.join(domains)}",
        "",
        "## 1. Introduction & Kannada Language Background",
        "Kannada (`kn`, ISO 639-1; Unicode block `U+0C80-U+0CFF`) is an agglutinative Dravidian language "
        "written in an alphasyllabic abugida where consonant clusters (`virama U+0CCD`) form conjunct aksharas "
        "and morphological affixation frequently inserts sandhi glides (`ವ`/`ಯ`).",
        "",
        "## 2. Corpus Collection & Format Audit",
        "Raw sources were audited via `file`, `charset-normalizer`, BOM, and line-ending scans, normalized to "
        "UTF-8 LF (`iconv`/`dos2unix`), and screened for legacy Nudi/Baraha ASCII encodings.",
        "",
        "## 3. Type-Token & Coverage Results",
        f"- **Cleaned Corpus Tokens (N):** {tt.tokens:,}",
        f"- **Cleaned Vocabulary Types (V):** {tt.types:,}",
        f"- **Type-Token Ratio (TTR):** {tt.ttr:.6f}",
        f"- **Hapax Legomena:** {tt.hapax_count:,} ({tt.hapax_pct:.2f}%)",
        "",
        "### Observation & Inference Prompt (Step 3-4)",
        f"> **DRAFT: replace with team's analysis.** Note that 50% of all corpus tokens are covered by just "
        f"{next((t.types_needed for t in cov.targets if t.target_pct == 50), 0):,} types, whereas 95% coverage "
        f"requires {next((t.types_needed for t in cov.targets if t.target_pct == 95), 0):,} types. Explain why "
        f"Kannada agglutinative inflections lengthen the vocabulary tail compared to analytic languages.",
        "",
        "## 4. Iterative Cleaning Pipeline Impact",
        f"On `{primary_dom}`, tokens changed from {s0_toks:,} (S0) to {s9_toks:,} (S9), while hapax types moved "
        f"from {s0_hapax:,} to {s9_hapax:,}.",
        "",
        "### Observation & Inference Prompt (Step 5)",
        "> **DRAFT: replace with team's analysis.** Inspect why S4/S6/S7 shifted hapax counts and type-token ratio; "
        "which noise sources dominated raw web vs literary vs Wikipedia text?",
        "",
        "## 5. Zipf's Law & Heaps' Law",
        f"- **Zipf OLS s:** {zipf.ols.slope_s} (R²={zipf.ols.r2}, window [{zipf.ols.r_min}, {zipf.ols.r_max}])",
        f"- **Clauset Discrete MLE:** alpha={zipf.mle.alpha_mle}, implied s={zipf.mle.implied_zipf_s} (x_min={zipf.mle.x_min})",
        f"- **Zipf-Mandelbrot:** C={zipf.mandelbrot.c_scale}, q={zipf.mandelbrot.q_shift}, s={zipf.mandelbrot.s_exponent}",
        f"- **Heaps' Law:** K={heaps.k_nls}, beta={heaps.beta_nls} (R²={heaps.r2_nls}), terminal dV/dn={heaps.terminal_growth_rate}",
        "",
        "## 6. Word Length Analysis (Aksharas)",
        f"- **Mean word length (aksharas):** {word_len.mean} (SD={word_len.sd}, median={word_len.median}, lognormal KS p={word_len.lognormal_ks_pvalue})",
        "",
        "## 7. Team Lab Notebook Entries",
    ]
    if nb_entries:
        for ent in nb_entries:
            md_lines.extend(
                [
                    f"### [{ent['view']}] {ent['title']} (`#{ent['config_hash']}`)",
                    f"- **Observation:** {ent['observation'] or 'DRAFT: replace with team observation'}",
                    f"- **Inference:** {ent['inference'] or 'DRAFT: replace with team inference'}",
                    "",
                ]
            )
    else:
        md_lines.append("*(No Lab Notebook entries pinned yet; pin charts in the Observatory UI.)*")

    md_path = report_dir / "REPORT.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8", newline="\n")

    tex_path = report_dir / "REPORT.tex"
    tex_body = (
        "\\documentclass[11pt]{article}\n"
        "\\usepackage{booktabs}\n"
        "\\usepackage{graphicx}\n"
        "\\title{Kannada Corpus Observatory — Phase 1 NLP Report}\n"
        "\\begin{document}\n\\maketitle\n"
        f"Config Hash: \\texttt{{{eff_hash}}}, Tokens: {tt.tokens:,}, Types: {tt.types:,}.\n\n"
        "\\input{tables/cleaning_waterfall.tex}\n"
        "\\input{tables/coverage_targets.tex}\n"
        "\\input{tables/domain_summary.tex}\n"
        "\\end{document}\n"
    )
    tex_path.write_text(tex_body, encoding="utf-8", newline="\n")

    return {
        "report_dir": str(report_dir),
        "markdown": str(md_path),
        "latex": str(tex_path),
        "figures": figs,
        "figures_bundle_pdf": str(report_dir / "figures_bundle.pdf"),
    }
