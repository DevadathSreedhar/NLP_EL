"""Unicode normalization, invisible/control cleanup, confusable punctuation, and ZWJ/ZWNJ policy."""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable
from typing import Literal

import regex
from pydantic import BaseModel

ZWNJ = "\u200c"
ZWJ = "\u200d"
VIRAMA = "\u0ccd"

# Invisible formatting chars excluding ZWNJ/ZWJ (handled explicitly by joiner_policy)
_STRIP_INVISIBLE_RE = regex.compile(
    r"[\ufeff\u00ad\u200e\u200f\u202a-\u202e\u2060\u2066-\u2069\ufe00-\ufe0f]"
)

# C0/C1 control characters except \n (\x0a) and \t (\x09)
_CONTROL_CHARS_RE = regex.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")

# Kannada consonant range including obsolete rra/llla (U+0C95..U+0CB9, U+0CDE)
_KN_CONSONANT_CLASS = r"[\u0c95-\u0cb9\u0cde]"

# Redundant joiner rules:
# - ZWNJ is meaningful only right after virama (U+0CCD) before a Kannada consonant (forces halant).
# - ZWJ is meaningful after virama (U+0CCD) before a Kannada consonant (eyelash-ra / alternate form)
#   or immediately after ra+virama (U+0CB0 U+0CCD).
_VALID_ZWNJ_RE = regex.compile(rf"(?<=\u0ccd)\u200c(?={_KN_CONSONANT_CLASS})")
_VALID_ZWJ_RE = regex.compile(
    rf"(?<=\u0ccd)\u200d(?={_KN_CONSONANT_CLASS})|(?<=\u0cb0\u0ccd)\u200d"
)

_CONFUSABLE_PUNCT_TABLE = str.maketrans(
    {
        "\u2018": "'",   # left single quote
        "\u2019": "'",   # right single quote
        "\u201a": "'",   # single low-9 quote
        "\u201b": "'",   # single high-reversed-9 quote
        "\u201c": '"',   # left double quote
        "\u201d": '"',   # right double quote
        "\u201e": '"',   # double low-9 quote
        "\u201f": '"',   # double high-reversed-9 quote
        "\u2010": "-",   # hyphen
        "\u2011": "-",   # non-breaking hyphen
        "\u2012": "-",   # figure dash
        "\u2013": "-",   # en dash
        "\u2014": "-",   # em dash
        "\u2015": "-",   # horizontal bar
        "\u2212": "-",   # minus sign
        "\u00a0": " ",   # non-breaking space
        "\u2000": " ",   # en quad
        "\u2001": " ",   # em quad
        "\u2002": " ",   # en space
        "\u2003": " ",   # em space
        "\u2004": " ",   # three-per-em space
        "\u2005": " ",   # four-per-em space
        "\u2006": " ",   # six-per-em space
        "\u2007": " ",   # figure space
        "\u2008": " ",   # punctuation space
        "\u2009": " ",   # thin space
        "\u200a": " ",   # hair space
        "\u202f": " ",   # narrow no-break space
        "\u205f": " ",   # medium mathematical space
        "\u3000": " ",   # ideographic space
        "\u2026": "...", # horizontal ellipsis
        "\uff0c": ",",   # fullwidth comma
        "\uff0e": ".",   # fullwidth full stop
        "\uff1a": ":",   # fullwidth colon
        "\uff1b": ";",   # fullwidth semicolon
        "\uff1f": "?",   # fullwidth question mark
        "\uff01": "!",   # fullwidth exclamation mark
    }
)


class NFCCollapseExample(BaseModel):
    """Sample raw variants that collapsed into one canonical NFC token."""

    nfc_token: str
    raw_variants: list[str]


class NFCCollapseReport(BaseModel):
    """Quantifies distinct token types merged by Unicode NFC normalization."""

    raw_distinct_types: int
    nfc_distinct_types: int
    collapsed_types: int
    collapse_rate: float
    examples: list[NFCCollapseExample]


def normalize_nfc(text: str) -> str:
    """Normalize text to Unicode Canonical Composition (NFC)."""
    return unicodedata.normalize("NFC", text)


def count_nfc_collapses(tokens: Iterable[str], max_examples: int = 25) -> NFCCollapseReport:
    """Count how many distinct raw token strings collapse under NFC normalization."""
    raw_seen: set[str] = set()
    groups: dict[str, set[str]] = {}
    for tok in tokens:
        raw_seen.add(tok)
        nfc_tok = unicodedata.normalize("NFC", tok)
        bucket = groups.get(nfc_tok)
        if bucket is None:
            groups[nfc_tok] = {tok}
        else:
            bucket.add(tok)

    raw_n = len(raw_seen)
    nfc_n = len(groups)
    collapsed = raw_n - nfc_n
    rate = (collapsed / raw_n) if raw_n > 0 else 0.0

    examples: list[NFCCollapseExample] = []
    for nfc_tok, variants in groups.items():
        if len(variants) > 1:
            examples.append(
                NFCCollapseExample(
                    nfc_token=nfc_tok,
                    raw_variants=sorted(variants),
                )
            )
            if len(examples) >= max_examples:
                break

    return NFCCollapseReport(
        raw_distinct_types=raw_n,
        nfc_distinct_types=nfc_n,
        collapsed_types=collapsed,
        collapse_rate=rate,
        examples=examples,
    )


def strip_invisible_and_controls(text: str, strip_controls: bool = True) -> str:
    """Remove BOM, soft hyphens, bidi marks, variation selectors, and optionally control chars."""
    cleaned = _STRIP_INVISIBLE_RE.sub("", text)
    if strip_controls:
        cleaned = _CONTROL_CHARS_RE.sub("", cleaned)
    return cleaned


def normalize_confusable_punct(text: str) -> str:
    """Map visually confusable quotes, dashes, spaces, and ellipsis to canonical ASCII."""
    return text.translate(_CONFUSABLE_PUNCT_TABLE)


JoinerMode = Literal["keep", "strip_all", "strip_redundant", "report_only"]


def apply_joiner_policy(text: str, mode: JoinerMode = "strip_redundant") -> str:
    """Apply ZWJ (U+200D) / ZWNJ (U+200C) policy to text.

    Modes:
    - keep / report_only: leave joiners untouched.
    - strip_all: remove all ZWJ and ZWNJ.
    - strip_redundant: remove ZWNJ/ZWJ except where visually functional after virama (U+0CCD).
    """
    if mode in ("keep", "report_only"):
        return text
    if mode == "strip_all":
        return text.replace(ZWNJ, "").replace(ZWJ, "")
    if mode == "strip_redundant":
        if ZWNJ not in text and ZWJ not in text:
            return text
        # Protect valid ZWNJ/ZWJ positions with private sentinel tokens, strip the rest, restore.
        s_zwnj = "\uf000"
        s_zwj = "\uf001"
        protected = _VALID_ZWNJ_RE.sub(s_zwnj, text)
        protected = _VALID_ZWJ_RE.sub(s_zwj, protected)
        protected = protected.replace(ZWNJ, "").replace(ZWJ, "")
        return protected.replace(s_zwnj, ZWNJ).replace(s_zwj, ZWJ)
    raise ValueError(f"Unknown joiner policy mode: {mode}")
