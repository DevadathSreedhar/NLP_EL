"""Kannada-aware tokenization and script classification."""

from __future__ import annotations

from typing import Literal

import regex

# Mandatory regex V1 set expression: Kannada script minus decimal digits, plus ZWNJ/ZWJ joiners.
KANNADA_WORD_RE = regex.compile(r"(?V1)[[\p{Script=Kannada}--\p{Nd}]\u200c\u200d]+")
_PURE_KANNADA_WORD_RE = regex.compile(r"(?V1)^[[\p{Script=Kannada}--\p{Nd}]\u200c\u200d]+$")
_HAS_KANNADA_NON_JOINER_RE = regex.compile(r"(?V1)[\p{Script=Kannada}--\p{Nd}]")

_KANNADA_DIGIT_RE = regex.compile(r"^[\u0ce6-\u0cef]+$")
_ASCII_DIGIT_RE = regex.compile(r"^[0-9]+$")
_ANY_DIGIT_RE = regex.compile(r"^\p{Nd}+$")
_LATIN_WORD_RE = regex.compile(r"^[\p{Script=Latin}]+$")
_PUNCT_ONLY_RE = regex.compile(r"^[\p{P}\u0964\u0965]+$")
_SYMBOL_ONLY_RE = regex.compile(r"^[\p{S}]+$")

# Other Indic scripts (excluding Kannada and Devanagari danda U+0964/U+0965 which is punctuation)
_OTHER_INDIC_CHAR_RE = regex.compile(
    r"(?V1)[\p{Script=Devanagari}\p{Script=Tamil}\p{Script=Telugu}\p{Script=Malayalam}"
    r"\p{Script=Bengali}\p{Script=Gujarati}\p{Script=Gurmukhi}\p{Script=Oriya}--\u0964--\u0965]"
)
_PURE_OTHER_INDIC_RE = regex.compile(
    r"(?V1)^[\p{Script=Devanagari}\p{Script=Tamil}\p{Script=Telugu}\p{Script=Malayalam}"
    r"\p{Script=Bengali}\p{Script=Gujarati}\p{Script=Gurmukhi}\p{Script=Oriya}\u200c\u200d--\u0964--\u0965]+$"
)

# Punctuation boundary pattern for splitting attached punctuation (includes Devanagari danda/double danda)
_PUNCT_RUN_RE = regex.compile(r"([\p{P}\u0964\u0965]+)")

ScriptClass = Literal[
    "pure_kannada",
    "kannada_digits",
    "ascii_digits",
    "latin",
    "other_indic",
    "mixed",
    "punctuation",
    "symbol",
    "other",
]


def tokenize_raw(text: str) -> list[str]:
    """Raw S0 baseline tokenizer: whitespace split."""
    if not text:
        return []
    return text.split()


def is_kannada_word(token: str) -> bool:
    """Return True if token consists solely of Kannada word chars (+ optional ZWNJ/ZWJ)."""
    if not token:
        return False
    return bool(_PURE_KANNADA_WORD_RE.match(token) and _HAS_KANNADA_NON_JOINER_RE.search(token))


def classify_script(token: str) -> ScriptClass:
    """Classify a single token into script/character categories."""
    if not token:
        return "other"
    if _PUNCT_ONLY_RE.match(token):
        return "punctuation"
    if _SYMBOL_ONLY_RE.match(token):
        return "symbol"
    if _KANNADA_DIGIT_RE.match(token):
        return "kannada_digits"
    if _ASCII_DIGIT_RE.match(token):
        return "ascii_digits"
    if _ANY_DIGIT_RE.match(token):
        return "ascii_digits"
    if is_kannada_word(token):
        return "pure_kannada"
    if _LATIN_WORD_RE.match(token):
        return "latin"
    if _PURE_OTHER_INDIC_RE.match(token) and _OTHER_INDIC_CHAR_RE.search(token):
        return "other_indic"
    if _HAS_KANNADA_NON_JOINER_RE.search(token) or _LATIN_WORD_RE.search(token):
        return "mixed"
    return "mixed"


PunctMode = Literal["strip", "keep_separate", "drop"]


def split_punctuation(token: str, mode: PunctMode = "strip") -> list[str]:
    """Split a token on punctuation boundaries.

    - strip: return non-empty non-punctuation segments.
    - keep_separate: return both non-punctuation segments and punctuation tokens in order.
    - drop: drop the entire token if it contains only punctuation; otherwise same as strip.
    """
    if not token:
        return []
    parts = [p for p in _PUNCT_RUN_RE.split(token) if p]
    if mode == "keep_separate":
        return parts
    if mode in ("strip", "drop"):
        return [p for p in parts if not _PUNCT_ONLY_RE.match(p)]
    raise ValueError(f"Unknown punct mode: {mode}")
