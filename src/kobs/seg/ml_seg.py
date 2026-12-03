"""Logistic-regression sentence-boundary classifier over candidate terminator features."""

from __future__ import annotations

import pickle
from pathlib import Path
from typing import Any

import numpy as np
import regex
from sklearn.linear_model import LogisticRegression

from kobs.seg.rules import load_abbreviations
from kobs.text.akshara import count_aksharas

_CAND_RE = regex.compile(r"(?:\.{3}|\u2026|[.?!\u0964\u0965]+)(?:[\"\'\u201d\u2019\u00bb\)\]]*)")


def extract_boundary_features(
    text: str,
    pos_start: int,
    pos_end: int,
    abbreviations: set[str],
) -> list[float]:
    """Extract numeric feature vector for a candidate terminator position."""
    tok_start = pos_start
    while tok_start > 0 and not text[tok_start - 1].isspace():
        tok_start -= 1
    prev_tok = text[tok_start : pos_start + 1]
    bare_prev = prev_tok.rstrip(".?!।॥")

    prev_aksharas = float(count_aksharas(bare_prev))
    is_abbr = 1.0 if prev_tok in abbreviations else 0.0
    is_period = 1.0 if text[pos_start] == "." else 0.0
    is_q_or_excl = 1.0 if text[pos_start] in ("?", "!", "\u0964", "\u0965") else 0.0
    is_single_akshara = 1.0 if prev_aksharas <= 1.0 and is_period else 0.0
    digit_before = 1.0 if pos_start > 0 and text[pos_start - 1].isdigit() else 0.0
    digit_after = 1.0 if pos_end < len(text) and text[pos_end].isdigit() else 0.0
    ws_after = 1.0 if (pos_end >= len(text) or text[pos_end].isspace()) else 0.0
    nl_after = 1.0 if (pos_end < len(text) and text[pos_end] == "\n") else 0.0
    quote_adj = 1.0 if pos_end > pos_start + 1 else 0.0

    after_slice = text[pos_end:].lstrip(" \t")
    next_is_kn = 1.0 if (after_slice and "\u0c80" <= after_slice[0] <= "\u0cff") else 0.0
    next_is_upper = 1.0 if (after_slice and after_slice[0].isupper()) else 0.0

    return [
        prev_aksharas,
        is_abbr,
        is_period,
        is_q_or_excl,
        is_single_akshara,
        digit_before,
        digit_after,
        ws_after,
        nl_after,
        quote_adj,
        next_is_kn,
        next_is_upper,
    ]


def train_boundary_classifier(
    annotated_items: list[dict[str, Any]],
    abbr_path: Path | None = None,
    model_path: Path | None = None,
) -> LogisticRegression | None:
    """Train a logistic-regression boundary classifier from annotated gold candidates."""
    abbrs = load_abbreviations(abbr_path)
    x_rows: list[list[float]] = []
    y_rows: list[int] = []

    for item in annotated_items:
        text = str(item["text"])
        gold_set = set(int(o) for o in item.get("gold_offsets", []))
        for m in _CAND_RE.finditer(text):
            feats = extract_boundary_features(text, m.start(), m.end(), abbrs)
            label = 1 if any(abs(m.end() - g) <= 1 for g in gold_set) else 0
            x_rows.append(feats)
            y_rows.append(label)

    if len(set(y_rows)) < 2 or len(x_rows) < 10:
        return None

    clf = LogisticRegression(max_iter=500, class_weight="balanced", random_state=42)
    clf.fit(np.array(x_rows, dtype=np.float64), np.array(y_rows, dtype=np.int64))
    if model_path is not None:
        model_path.parent.mkdir(parents=True, exist_ok=True)
        model_path.write_bytes(pickle.dumps(clf))
    return clf


def segment(
    text: str,
    model: LogisticRegression | None = None,
    abbr_path: Path | None = None,
) -> list[tuple[int, int]]:
    """Segment ``text`` using trained ML boundary classifier (falls back to rules if untrained)."""
    if model is None:
        from kobs.seg.rules import segment as rules_segment

        return rules_segment(text, abbreviations_path=abbr_path)

    if not text or not text.strip():
        return []

    abbrs = load_abbreviations(abbr_path)
    split_points: list[int] = []
    for m in _CAND_RE.finditer(text):
        if m.end() < len(text) and not text[m.end()].isspace():
            continue
        feats = extract_boundary_features(text, m.start(), m.end(), abbrs)
        pred = int(model.predict(np.array([feats], dtype=np.float64))[0])
        if pred == 1:
            split_points.append(m.end())

    spans: list[tuple[int, int]] = []
    start = 0
    for sp in split_points:
        seg = text[start:sp]
        if seg.strip():
            l_ws = len(seg) - len(seg.lstrip())
            r_ws = len(seg) - len(seg.rstrip())
            spans.append((start + l_ws, sp - r_ws))
        start = sp
    if start < len(text):
        seg = text[start:]
        if seg.strip():
            l_ws = len(seg) - len(seg.lstrip())
            r_ws = len(seg) - len(seg.rstrip())
            spans.append((start + l_ws, len(text) - r_ws))
    return spans
