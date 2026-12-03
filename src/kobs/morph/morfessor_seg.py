"""Frequency-weighted Morfessor Baseline morphological segmentation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import morfessor


def train_morfessor_model(
    freq_map: dict[str, int],
    model_path: Path | None = None,
    max_types: int = 50_000,
) -> morfessor.BaselineModel:
    """Train Morfessor Baseline on frequency-weighted Kannada vocabulary."""
    model = morfessor.BaselineModel()
    items = sorted(
        ((tok, cnt) for tok, cnt in freq_map.items() if cnt > 0 and not tok.startswith("<")),
        key=lambda x: x[1],
        reverse=True,
    )[:max_types]

    data = [(cnt, tok) for tok, cnt in items]
    if data:
        model.load_data(data, count_modifier=lambda c: max(1, int(c ** 0.5)))
        model.train_batch()

    if model_path is not None:
        model_path.parent.mkdir(parents=True, exist_ok=True)
        io = morfessor.MorfessorIO()
        io.write_binary_model_file(str(model_path), model)
    return model


def segment_with_morfessor(
    model: morfessor.BaselineModel,
    words: list[str],
) -> dict[str, list[str]]:
    """Segment a list of words into Morfessor morph sequences."""
    out: dict[str, list[str]] = {}
    for w in words:
        morphs, _ = model.viterbi_segment(w)
        out[w] = list(morphs)
    return out


def morfessor_vocab_stats(
    model: morfessor.BaselineModel,
    freq_map: dict[str, int],
    max_eval_types: int = 50_000,
) -> dict[str, Any]:
    """Compute unique morph count and average morphs per word type."""
    items = sorted(
        ((tok, cnt) for tok, cnt in freq_map.items() if cnt > 0 and not tok.startswith("<")),
        key=lambda x: x[1],
        reverse=True,
    )[:max_eval_types]
    morph_vocab: set[str] = set()
    total_morphs = 0
    for tok, _ in items:
        morphs, _ = model.viterbi_segment(tok)
        morph_vocab.update(morphs)
        total_morphs += len(morphs)
    return {
        "evaluated_word_types": len(items),
        "unique_morphs": len(morph_vocab),
        "avg_morphs_per_type": round(total_morphs / len(items), 3) if items else 0.0,
    }
