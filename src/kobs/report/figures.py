"""Matplotlib vector PDF & PNG figure generation with embedded Kannada font support."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.backends.backend_pdf import PdfPages


def resolve_kannada_font(root_dir: Path) -> font_manager.FontProperties | None:
    """Locate Noto Sans Kannada TTF (or Nirmala.ttc fallback) for crisp Kannada glyph rendering."""
    candidates = [
        root_dir / "assets" / "fonts" / "NotoSansKannada-Regular.ttf",
        Path(r"C:\Windows\Fonts\Nirmala.ttc"),
        Path("/usr/share/fonts/truetype/noto/NotoSansKannada-Regular.ttf"),
    ]
    for p in candidates:
        if p.exists():
            font_manager.fontManager.addfont(str(p))
            return font_manager.FontProperties(fname=str(p))
    return None


def _save_fig(fig: plt.Figure, out_dir: Path, name: str, pdf_bundle: PdfPages | None) -> dict[str, str]:
    png_path = out_dir / f"{name}.png"
    pdf_path = out_dir / f"{name}.pdf"
    fig.savefig(png_path, dpi=200, bbox_inches="tight")
    fig.savefig(pdf_path, bbox_inches="tight")
    if pdf_bundle is not None:
        pdf_bundle.savefig(fig, bbox_inches="tight")
    plt.close(fig)
    return {"png": str(png_path), "pdf": str(pdf_path)}


def generate_report_figures(
    root_dir: Path,
    figures_dir: Path,
    waterfall_data: list[dict[str, Any]],
    coverage_data: dict[str, Any],
    zipf_data: dict[str, Any],
    heaps_data: dict[str, Any],
    lengths_data: dict[str, Any],
    compare_data: dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    """Render publication-quality PNG + vector PDF figures for the report bundle."""
    figures_dir.mkdir(parents=True, exist_ok=True)
    font_prop = resolve_kannada_font(root_dir)
    if font_prop is not None:
        plt.rcParams["font.family"] = font_prop.get_name()

    bundle_pdf_path = figures_dir.parent / "figures_bundle.pdf"
    generated: list[dict[str, str]] = []

    with PdfPages(bundle_pdf_path) as pdf_bundle:
        # 1. Cleaning Pipeline Waterfall
        if waterfall_data:
            fig, ax = plt.subplots(figsize=(8.5, 4.2))
            sids = [r["stage_id"] for r in waterfall_data]
            toks = [r["tokens_after"] for r in waterfall_data]
            ax.bar(sids, toks, color="#4f46e5")
            ax.set_title("Token Count Across Cleaning Pipeline Stages (S0-S9)")
            ax.set_xlabel("Pipeline Stage")
            ax.set_ylabel("Remaining Tokens")
            ax.grid(axis="y", alpha=0.3)
            generated.append({"id": "fig_waterfall", **_save_fig(fig, figures_dir, "fig_waterfall", pdf_bundle)})

        # 2. Coverage Curve
        curve = coverage_data.get("curve", [])
        if curve:
            fig, ax = plt.subplots(figsize=(8.0, 4.2))
            ax.plot([p["rank"] for p in curve], [p["coverage_pct"] for p in curve], color="#059669", lw=2)
            ax.set_xscale("log")
            ax.set_title("Vocabulary Coverage Curve (Log Rank)")
            ax.set_xlabel("Top N Types (log scale)")
            ax.set_ylabel("Corpus Token Coverage (%)")
            ax.grid(True, alpha=0.3)
            generated.append({"id": "fig_coverage", **_save_fig(fig, figures_dir, "fig_coverage", pdf_bundle)})

        # 3. Zipf Log-Log + Sensitivity
        scatter = zipf_data.get("scatter_points", [])
        if scatter:
            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.0, 4.2))
            ranks = [p["rank"] for p in scatter]
            freqs = [p["freq"] for p in scatter]
            ols_f = [p["fit_ols"] for p in scatter]
            ax1.loglog(ranks, freqs, ".", alpha=0.45, ms=3, color="#4f46e5", label="Observed")
            ax1.loglog(ranks, ols_f, "--", lw=1.8, color="#d97706", label=f"OLS s={zipf_data['ols']['slope_s']}")
            ax1.set_title("Zipf Rank-Frequency (Log-Log)")
            ax1.set_xlabel("Rank")
            ax1.set_ylabel("Frequency")
            ax1.legend()
            ax1.grid(True, alpha=0.3)

            s_min = zipf_data.get("sensitivity_r_min", [])
            if s_min:
                ax2.plot([p["cutoff"] for p in s_min], [p["slope_s"] for p in s_min], "o-", color="#0284c7")
                ax2.set_xscale("log")
            ax2.set_title("Zipf Slope Sensitivity vs r_min")
            ax2.set_xlabel("r_min cutoff")
            ax2.set_ylabel("Slope s")
            ax2.grid(True, alpha=0.3)
            generated.append({"id": "fig_zipf", **_save_fig(fig, figures_dir, "fig_zipf", pdf_bundle)})

        # 4. Heaps' Law
        hcurve = heaps_data.get("curve", [])
        if hcurve:
            fig, ax = plt.subplots(figsize=(8.0, 4.2))
            ns = [p["tokens_n"] for p in hcurve]
            ax.fill_between(
                ns,
                [p["vocab_low"] for p in hcurve],
                [p["vocab_high"] for p in hcurve],
                alpha=0.2,
                color="#6366f1",
            )
            ax.plot(ns, [p["vocab_mean"] for p in hcurve], lw=2, color="#4f46e5", label="Mean V(n)")
            ax.plot(ns, [p["fit_nls"] for p in hcurve], "--", lw=1.8, color="#10b981", label=f"NLS beta={heaps_data['beta_nls']}")
            ax.set_title("Heaps' Law Vocabulary Growth")
            ax.set_xlabel("Tokens Seen (n)")
            ax.set_ylabel("Distinct Types V(n)")
            ax.legend()
            ax.grid(True, alpha=0.3)
            generated.append({"id": "fig_heaps", **_save_fig(fig, figures_dir, "fig_heaps", pdf_bundle)})

        # 5. Word Lengths (Aksharas)
        whist = lengths_data.get("word_lengths", {}).get("histogram", [])
        if whist:
            fig, ax = plt.subplots(figsize=(8.0, 4.0))
            ax.bar([b["bin_start"] for b in whist], [b["density"] for b in whist], color="#0891b2")
            ax.set_title("Word Length Distribution (Kannada Aksharas)")
            ax.set_xlabel("Aksharas per Word")
            ax.set_ylabel("Density")
            ax.grid(axis="y", alpha=0.3)
            generated.append({"id": "fig_lengths", **_save_fig(fig, figures_dir, "fig_lengths", pdf_bundle)})

        # 6. Domain JSD Heatmap
        if compare_data and compare_data.get("domains"):
            doms = compare_data["domains"]
            jsd = compare_data["jsd_matrix"]
            mat = [[jsd[r][c] for c in doms] for r in doms]
            fig, ax = plt.subplots(figsize=(5.5, 4.5))
            im = ax.imshow(mat, cmap="viridis")
            ax.set_xticks(range(len(doms)), labels=doms)
            ax.set_yticks(range(len(doms)), labels=doms)
            ax.set_title("Cross-Domain Jensen-Shannon Divergence")
            fig.colorbar(im, ax=ax)
            generated.append({"id": "fig_domain_jsd", **_save_fig(fig, figures_dir, "fig_domain_jsd", pdf_bundle)})

    return generated
