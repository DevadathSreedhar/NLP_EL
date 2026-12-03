"""Kannada orthographic-syllable (akshara) segmentation and length metrics.

Never use Python's ``len()`` or codepoint slicing for Kannada linguistic length or truncation.
"""

from __future__ import annotations

import regex
from pydantic import BaseModel

# Kannada Unicode blocks & sub-classes (U+0C80..U+0CFF)
_INDEP_VOWEL = r"[\u0c85-\u0c94\u0ce0\u0ce1]"
_CONSONANT = r"[\u0c95-\u0cb9\u0cde]"
_NUKTA = r"\u0cbc"
_VIRAMA = r"\u0ccd"
_ZWJ = r"\u200d"
# Matras (dependent vowel signs) including archaic vocalic matras & two-part length marks
_MATRA = r"[\u0cbe-\u0ccc\u0ce2\u0ce3][\u0cd5\u0cd6\u0cc2]?"
# Anusvara, visarga, candrabindu, and spacing combining marks
_MODIFIER = r"[\u0c81-\u0c83\u0cbd]"

# Akshara grammar:
# 1. Consonant cluster: C [nukta] (virama [ZWJ] C [nukta])* (virama [ZWNJ/ZWJ]? | matra)? modifier*
#    Note: virama + ZWNJ before another consonant breaks the cluster, so ZWNJ ends the current akshara.
# 2. Independent vowel: V modifier*
# 3. Standalone Kannada sign/digit or any fallback grapheme cluster (\X) for lossless segmentation.
_KANNADA_AKSHARA_CORE = (
    rf"(?:{_CONSONANT}{_NUKTA}?(?:{_VIRAMA}{_ZWJ}?{_CONSONANT}{_NUKTA}?)*"
    rf"(?:{_VIRAMA}[\u200c\u200d]?|{_MATRA})?{_MODIFIER}*)"
    rf"|(?:{_INDEP_VOWEL}{_MODIFIER}*)"
)

_AKSHARA_TOKEN_RE = regex.compile(rf"{_KANNADA_AKSHARA_CORE}|\X", regex.DOTALL)
_KANNADA_AKSHARA_ONLY_RE = regex.compile(_KANNADA_AKSHARA_CORE)
_GRAPHEME_RE = regex.compile(r"\X", regex.DOTALL)
_HAS_KANNADA_LETTER_RE = regex.compile(r"[\u0c85-\u0cb9\u0cde\u0ce0\u0ce1]")


class LengthMetrics(BaseModel):
    """All three mandatory linguistic length representations."""

    codepoints: int
    graphemes: int
    aksharas: int


class AksharaBreakdown(BaseModel):
    """Detailed segmentation view for UI inspection ('explain' popover)."""

    text: str
    aksharas: list[str]
    graphemes: list[str]
    metrics: LengthMetrics


def segment_aksharas(text: str) -> list[str]:
    """Losslessly segment ``text`` into Kannada orthographic syllables and fallback graphemes.

    Guarantees ``"".join(segment_aksharas(text)) == text``.
    """
    if not text:
        return []
    return list(_AKSHARA_TOKEN_RE.findall(text))


def extract_kannada_aksharas(text: str) -> list[str]:
    """Return only Kannada orthographic syllables (excluding digits, spaces, punctuation, Latin)."""
    if not text:
        return []
    return list(_KANNADA_AKSHARA_ONLY_RE.findall(text))


def segment_graphemes(text: str) -> list[str]:
    """Segment ``text`` into Unicode extended grapheme clusters using ``\\X``."""
    if not text:
        return []
    return list(_GRAPHEME_RE.findall(text))


def count_codepoints(text: str) -> int:
    """Count Unicode codepoints (raw ``len()`` — exposed explicitly for comparison)."""
    return len(text)


def count_graphemes(text: str) -> int:
    """Count Unicode extended grapheme clusters."""
    return len(segment_graphemes(text))


def count_aksharas(text: str, kannada_only: bool = False) -> int:
    """Count orthographic syllables.

    When ``kannada_only=True``, counts only Kannada-script syllables (useful on mixed strings).
    For pure Kannada words, both modes return identical counts.
    """
    if kannada_only:
        return len(extract_kannada_aksharas(text))
    return len(segment_aksharas(text))


def measure_lengths(text: str, kannada_only_aksharas: bool = False) -> LengthMetrics:
    """Compute codepoint, grapheme, and akshara lengths together."""
    return LengthMetrics(
        codepoints=count_codepoints(text),
        graphemes=count_graphemes(text),
        aksharas=count_aksharas(text, kannada_only=kannada_only_aksharas),
    )


def explain_aksharas(text: str) -> AksharaBreakdown:
    """Return akshara and grapheme lists plus all three length metrics for UI inspection."""
    aksharas = segment_aksharas(text)
    graphemes = segment_graphemes(text)
    return AksharaBreakdown(
        text=text,
        aksharas=aksharas,
        graphemes=graphemes,
        metrics=LengthMetrics(
            codepoints=len(text),
            graphemes=len(graphemes),
            aksharas=len(aksharas),
        ),
    )


def has_kannada_letter(text: str) -> bool:
    """Return True if ``text`` contains at least one Kannada vowel or consonant."""
    return bool(_HAS_KANNADA_LETTER_RE.search(text))
