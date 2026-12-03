"""CSV and LaTeX table exporters for the report bundle."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any


def _latex_escape(val: Any) -> str:
    s = str(val)
    for ch, rep in (("&", r"\&"), ("%", r"\%"), ("_", r"\_"), ("#", r"\#")):
        s = s.replace(ch, rep)
    return s


def write_csv_and_latex_table(
    rows: list[dict[str, Any]],
    out_dir: Path,
    name: str,
    caption: str,
) -> dict[str, str]:
    """Write ``rows`` to both CSV (UTF-8 BOM for Excel) and LaTeX tabular files."""
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / f"{name}.csv"
    tex_path = out_dir / f"{name}.tex"

    if not rows:
        csv_path.write_text("", encoding="utf-8")
        tex_path.write_text(f"% Empty table: {caption}\n", encoding="utf-8")
        return {"csv": str(csv_path), "tex": str(tex_path)}

    cols = list(rows[0].keys())
    with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=cols)
        writer.writeheader()
        writer.writerows(rows)

    align = "l" * len(cols)
    tex_lines = [
        r"\begin{table}[htbp]",
        r"\centering",
        rf"\caption{{{_latex_escape(caption)}}}",
        rf"\begin{{tabular}}{{{align}}}",
        r"\toprule",
        " & ".join(_latex_escape(c) for c in cols) + r" \\",
        r"\midrule",
    ]
    for r in rows:
        tex_lines.append(" & ".join(_latex_escape(r.get(c, "")) for c in cols) + r" \\")
    tex_lines.extend([r"\bottomrule", r"\end{tabular}", r"\end{table}"])
    tex_path.write_text("\n".join(tex_lines) + "\n", encoding="utf-8", newline="\n")
    return {"csv": str(csv_path), "tex": str(tex_path)}
