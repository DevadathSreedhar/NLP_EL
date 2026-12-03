"""Type-token distribution statistics (N, V, TTR, hapax, dis-legomena, paginated frequency table)."""

from __future__ import annotations

from pydantic import BaseModel


class FreqRow(BaseModel):
    """Single row in the sorted frequency distribution."""

    rank: int
    token: str
    freq: int
    rel_freq: float
    cum_freq: int
    cum_pct: float


class TypeTokenSummary(BaseModel):
    """Core type-token statistics and top-K frequency table."""

    tokens: int
    types: int
    ttr: float
    hapax_count: int
    hapax_pct: float
    dislegomena_count: int
    dislegomena_pct: float
    rows: list[FreqRow]
    total_rows: int


def compute_typetoken(
    freq_map: dict[str, int],
    top_k: int = 1000,
    offset: int = 0,
    limit: int | None = None,
) -> TypeTokenSummary:
    """Compute N, V, TTR, hapax/dis-legomena counts, and sorted frequency table."""
    sorted_items = sorted(freq_map.items(), key=lambda x: (-x[1], x[0]))
    n_tokens = sum(c for _, c in sorted_items)
    v_types = len(sorted_items)
    ttr = (v_types / n_tokens) if n_tokens > 0 else 0.0

    hapax = sum(1 for _, c in sorted_items if c == 1)
    disleg = sum(1 for _, c in sorted_items if c == 2)

    hapax_pct = (hapax / v_types * 100.0) if v_types > 0 else 0.0
    dis_pct = (disleg / v_types * 100.0) if v_types > 0 else 0.0

    page_limit = limit if limit is not None else top_k
    end_idx = min(v_types, offset + page_limit)

    # Precompute cumulative sum up to offset so paginated slices have exact cum_freq
    cum = sum(c for _, c in sorted_items[:offset])
    rows: list[FreqRow] = []
    for idx in range(offset, end_idx):
        tok, freq = sorted_items[idx]
        cum += freq
        rows.append(
            FreqRow(
                rank=idx + 1,
                token=tok,
                freq=freq,
                rel_freq=(freq / n_tokens) if n_tokens > 0 else 0.0,
                cum_freq=cum,
                cum_pct=(cum / n_tokens * 100.0) if n_tokens > 0 else 0.0,
            )
        )

    return TypeTokenSummary(
        tokens=n_tokens,
        types=v_types,
        ttr=round(ttr, 6),
        hapax_count=hapax,
        hapax_pct=round(hapax_pct, 4),
        dislegomena_count=disleg,
        dislegomena_pct=round(dis_pct, 4),
        rows=rows,
        total_rows=v_types,
    )
