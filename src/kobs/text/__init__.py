"""Kannada text normalization, orthographic-syllable segmentation, and tokenization."""

from kobs.text.akshara import (
    LengthMetrics,
    count_aksharas,
    count_codepoints,
    count_graphemes,
    explain_aksharas,
    extract_kannada_aksharas,
    measure_lengths,
    segment_aksharas,
    segment_graphemes,
)
from kobs.text.tokenize import (
    KANNADA_WORD_RE,
    ScriptClass,
    classify_script,
    is_kannada_word,
    split_punctuation,
    tokenize_raw,
)
from kobs.text.unicode_utils import (
    NFCCollapseReport,
    apply_joiner_policy,
    count_nfc_collapses,
    normalize_confusable_punct,
    normalize_nfc,
    strip_invisible_and_controls,
)

__all__ = [
    "KANNADA_WORD_RE",
    "LengthMetrics",
    "NFCCollapseReport",
    "ScriptClass",
    "apply_joiner_policy",
    "classify_script",
    "count_aksharas",
    "count_codepoints",
    "count_graphemes",
    "count_nfc_collapses",
    "explain_aksharas",
    "extract_kannada_aksharas",
    "is_kannada_word",
    "measure_lengths",
    "normalize_confusable_punct",
    "normalize_nfc",
    "segment_aksharas",
    "segment_graphemes",
    "split_punctuation",
    "strip_invisible_and_controls",
    "tokenize_raw",
]
