"""Per-document Unicode-block distribution, noise scoring, and code-mixing analytics."""

from __future__ import annotations

from collections import Counter

import regex
from pydantic import BaseModel

from kobs.text.tokenize import tokenize_raw

_KANNADA_BLOCK_RE = regex.compile(r"[\u0c80-\u0cff]")
_LATIN_CHAR_RE = regex.compile(r"[A-Za-z]")
_OTHER_INDIC_RE = regex.compile(
    r"(?V1)[\p{Script=Devanagari}\p{Script=Tamil}\p{Script=Telugu}\p{Script=Malayalam}"
    r"\p{Script=Bengali}\p{Script=Gujarati}\p{Script=Gurmukhi}\p{Script=Oriya}--\u0964--\u0965]"
)
_DIGIT_CHAR_RE = regex.compile(r"\p{Nd}")
_SYMBOL_OR_PUNCT_RE = regex.compile(r"[\p{P}\p{S}\u0964\u0965]")


class DocScriptProfile(BaseModel):
    """Unicode-block breakdown and noise score for a single document."""

    doc_id: str
    domain: str
    total_chars: int
    kannada_ratio: float
    latin_ratio: float
    digit_ratio: float
    other_indic_ratio: float
    symbol_punct_ratio: float
    other_ratio: float
    token_count: int
    code_mixing_rate: float
    noise_score: float
    preview: str


class DomainScriptSummary(BaseModel):
    """Aggregated script & code-mixing stats for a domain."""

    domain: str
    doc_count: int
    mean_kannada_ratio: float
    mean_noise_score: float
    code_mixing_rate: float
    top_latin_tokens: list[tuple[str, int]]
    worst_docs: list[DocScriptProfile]


def compute_doc_noise_score(
    kannada_ratio: float,
    symbol_punct_ratio: float,
    other_ratio: float,
    token_count: int,
    repeated_ngram_ratio: float = 0.0,
) -> float:
    """Documented document noise score in [0.0, 1.0] (higher = noisier).

    Formula:
      0.55 * (1 - kannada_ratio)
      + 0.20 * min(1.0, symbol_punct_ratio * 2.5)
      + 0.15 * min(1.0, repeated_ngram_ratio * 2.0)
      + 0.10 * (1.0 if token_count < 10 else 0.0)
      + 0.00 * other_ratio (already reflected in 1 - kannada_ratio)
    Clamped to [0.0, 1.0].
    """
    _ = other_ratio
    raw = (
        0.55 * max(0.0, 1.0 - kannada_ratio)
        + 0.20 * min(1.0, symbol_punct_ratio * 2.5)
        + 0.15 * min(1.0, repeated_ngram_ratio * 2.0)
        + (0.10 if token_count < 10 else 0.0)
    )
    return round(min(1.0, max(0.0, raw)), 4)


def repeated_trigram_ratio(tokens: list[str]) -> float:
    """Compute fraction of token trigrams that are repeated within a document."""
    if len(tokens) < 6:
        return 0.0
    trigrams = [tuple(tokens[i : i + 3]) for i in range(len(tokens) - 2)]
    counts = Counter(trigrams)
    repeated = sum(c - 1 for c in counts.values() if c > 1)
    return repeated / len(trigrams)


def profile_document_script(doc_id: str, domain: str, text: str) -> DocScriptProfile:
    """Compute Unicode-block ratios, code-mixing rate, and noise score for a document."""
    kn_n = 0
    lat_n = 0
    dig_n = 0
    ind_n = 0
    sym_n = 0
    total = 0

    for ch in text:
        if ch.isspace():
            continue
        total += 1
        cp = ord(ch)
        if 0x0C80 <= cp <= 0x0CFF:
            if 0x0CE6 <= cp <= 0x0CEF:
                dig_n += 1
            elif cp == 0x0C84:
                sym_n += 1
            else:
                kn_n += 1
        elif (65 <= cp <= 90) or (97 <= cp <= 122):
            lat_n += 1
        elif 48 <= cp <= 57:
            dig_n += 1
        elif 0x0900 <= cp <= 0x0C7F or 0x0D00 <= cp <= 0x0D7F:
            if cp in (0x0964, 0x0965):
                sym_n += 1
            else:
                ind_n += 1
        elif ch in ".,!?;:'\"()-[]{}/*&%#@~^`|\\+=<>_":
            sym_n += 1

    if total == 0:
        return DocScriptProfile(
            doc_id=doc_id,
            domain=domain,
            total_chars=0,
            kannada_ratio=0.0,
            latin_ratio=0.0,
            digit_ratio=0.0,
            other_indic_ratio=0.0,
            symbol_punct_ratio=0.0,
            other_ratio=1.0,
            token_count=0,
            code_mixing_rate=0.0,
            noise_score=1.0,
            preview="",
        )

    other_n = max(0, total - (kn_n + lat_n + dig_n + ind_n + sym_n))

    kn_r = kn_n / total
    lat_r = lat_n / total
    dig_r = dig_n / total
    ind_r = ind_n / total
    sym_r = sym_n / total
    oth_r = other_n / total

    tokens = tokenize_raw(text)
    tok_count = len(tokens)
    latin_toks = sum(
        1 for t in tokens if any(("a" <= c <= "z") or ("A" <= c <= "Z") for c in t)
    )
    cm_rate = (latin_toks / tok_count) if tok_count > 0 else 0.0
    rep_ratio = repeated_trigram_ratio(tokens)
    noise = compute_doc_noise_score(kn_r, sym_r, oth_r, tok_count, rep_ratio)

    return DocScriptProfile(
        doc_id=doc_id,
        domain=domain,
        total_chars=total,
        kannada_ratio=round(kn_r, 4),
        latin_ratio=round(lat_r, 4),
        digit_ratio=round(dig_r, 4),
        other_indic_ratio=round(ind_r, 4),
        symbol_punct_ratio=round(sym_r, 4),
        other_ratio=round(oth_r, 4),
        token_count=tok_count,
        code_mixing_rate=round(cm_rate, 4),
        noise_score=noise,
        preview=text[:200].replace("\n", " "),
    )
