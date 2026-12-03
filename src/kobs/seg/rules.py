"""Rule-based Kannada sentence segmenter protecting abbreviations, initials, decimals, dates, URLs, and quotes."""

from __future__ import annotations

from pathlib import Path

import regex

from kobs.text.akshara import count_aksharas

_CANDIDATE_END_RE = regex.compile(r"(?:\.{3}|\u2026|[.?!\u0964\u0965]+)(?:[\"\'\u201d\u2019\u00bb\)\]]*)")
_DECIMAL_OR_DATE_RE = regex.compile(r"(?:\d|[\u0ce6-\u0cef])\.(?:\d|[\u0ce6-\u0cef])")
_URL_SPAN_RE = regex.compile(r"(?:https?://|www\.)\S+", regex.IGNORECASE)
_NUMBERING_RE = regex.compile(r"(?:^|\n|\s)(\d{1,3}|[\u0ce6-\u0cef]{1,3})\.$")
_INITIAL_RE = regex.compile(
    r"(?:^|\s)(?:[A-Za-z]{1,2}|[\u0c85-\u0cb9][\u0cbe-\u0ccd\u0c82\u0c83]?|[\u0c85-\u0c94][\u0c95-\u0cb9]\u0ccd)\.$"
)


def load_abbreviations(path: Path | None) -> set[str]:
    """Load Kannada & English abbreviations from config/abbreviations_kn.txt."""
    if path is None or not path.exists():
        return {"ಡಾ.", "ಶ್ರೀ.", "ಪ್ರೊ.", "ಉದಾ.", "ಸಂ.", "ಪು.", "ನಂ.", "ರೂ.", "ಕಿ.ಮೀ.", "ಎಂ.ಎ.", "ವಿ.ವಿ."}
    abbrs: set[str] = set()
    for ln in path.read_text(encoding="utf-8").splitlines():
        s = ln.strip()
        if s and not s.startswith("#"):
            abbrs.add(s)
    return abbrs


def _inside_any_span(pos: int, spans: list[tuple[int, int]]) -> bool:
    return any(s <= pos < e for s, e in spans)


def segment(text: str, abbreviations_path: Path | None = None) -> list[tuple[int, int]]:
    """Segment Kannada text into (start, end) sentence character offsets."""
    if not text or not text.strip():
        return []

    abbrs = load_abbreviations(abbreviations_path)
    url_spans = [(m.start(), m.end()) for m in _URL_SPAN_RE.finditer(text)]
    num_date_spans = [(m.start(), m.end()) for m in _DECIMAL_OR_DATE_RE.finditer(text)]

    split_points: list[int] = []
    for m in _CANDIDATE_END_RE.finditer(text):
        p_start = m.start()
        p_end = m.end()

        # Must be followed by whitespace or end-of-string (except newlines)
        if p_end < len(text) and not text[p_end].isspace():
            # Allow closing quote/paren already consumed; if next is non-space letter/digit, skip
            continue

        # Protect URLs, decimals, and dates (12.05.2020, 3.5)
        if _inside_any_span(p_start, url_spans) or _inside_any_span(p_start, num_date_spans):
            continue

        # Token ending at the period
        tok_start = p_start
        while tok_start > 0 and not text[tok_start - 1].isspace():
            tok_start -= 1
        token_with_punct = text[tok_start : p_start + 1]

        # Protect known abbreviations (ಡಾ., ಶ್ರೀ., ಪ್ರೊ., ...)
        if token_with_punct in abbrs or token_with_punct.lstrip("\"'(") in abbrs:
            continue

        # Protect dotted multi-initials (ಕೆ.ಎಸ್., ಎಸ್. ಎಲ್., ಯು. ಆರ್., ಎಂ.ಎ.)
        if text[p_start] == ".":
            prefix_ctx = text[max(0, tok_start - 1) : p_start + 1]
            bare_tok = token_with_punct.rstrip(".")
            is_kn_initial = (
                count_aksharas(bare_tok) == 1
                or (count_aksharas(bare_tok) == 2 and bare_tok.endswith("\u0ccd"))
                or len(bare_tok) == 1
            ) and len(bare_tok) <= 4
            if is_kn_initial:
                after = text[p_end:].lstrip(" \t")
                if after and not after.startswith("\n"):
                    continue
            if _NUMBERING_RE.search(prefix_ctx):
                # List numbering like "1. ಮೊದಲನೆಯದಾಗಿ..."
                after = text[p_end:].lstrip(" \t")
                if after and not after.startswith("\n"):
                    continue
            if _INITIAL_RE.search(prefix_ctx):
                after = text[p_end:].lstrip(" \t")
                if after and not after.startswith("\n"):
                    continue

        split_points.append(p_end)

    # Also treat explicit newlines as boundaries when previous line has content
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
