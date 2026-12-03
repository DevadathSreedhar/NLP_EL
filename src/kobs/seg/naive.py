"""Naive baseline sentence segmenter: split on [.?!।]+ followed by whitespace."""

from __future__ import annotations

import regex

_NAIVE_BOUNDARY_RE = regex.compile(r"[.?!\u0964\u0965]+(?=\s+|$)")


def segment(text: str) -> list[tuple[int, int]]:
    """Segment ``text`` into sentence (start, end) character offset spans."""
    if not text or not text.strip():
        return []
    spans: list[tuple[int, int]] = []
    start = 0
    for m in _NAIVE_BOUNDARY_RE.finditer(text):
        end = m.end()
        seg = text[start:end].strip()
        if seg:
            # Adjust offsets to stripped slice
            l_ws = len(text[start:end]) - len(text[start:end].lstrip())
            r_ws = len(text[start:end]) - len(text[start:end].rstrip())
            spans.append((start + l_ws, end - r_ws))
        start = end
    if start < len(text):
        tail = text[start:].strip()
        if tail:
            l_ws = len(text[start:]) - len(text[start:].lstrip())
            r_ws = len(text[start:]) - len(text[start:].rstrip())
            spans.append((start + l_ws, len(text) - r_ws))
    return spans
