"""Heuristic sandhi-aware Kannada suffix stripper driven by config/suffixes_kn.txt."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import orjson
from pydantic import BaseModel, Field

from kobs.text.akshara import count_aksharas

KNOWN_FAILURE_MODES: list[str] = [
    "Suppletive/irregular past verb stems (e.g., ಬಂದರು -> ಬರು, ಹೋದರು -> ಹೋಗು) cannot be recovered by suffix stripping.",
    "Homophonous endings on monomorphemic nouns (e.g., ಪದ ending in ದ, ಕಲೆ ending in ಎ) may trigger false or skipped strips.",
    "Lopa sandhi ambiguity: consonant-ending loanwords vs u-ending native stems (e.g., ಬಸ್ಸಿನಲ್ಲಿ vs ಊರಿನಲ್ಲಿ).",
    "Compound nouns (samasa) retain internal compound boundaries without splitting.",
]

# Vowel matras corresponding to initial Kannada vowels when attached to a consonant
_MATRA_TO_HALANT_CANDIDATES: dict[str, str] = {
    "\u0cbf": "\u0ccd",  # ಇ-matra (ಿ) before ಇಂದ/ಇಗೆ/ಇನ -> restore virama first, then optionally ಉ
    "\u0cc1": "\u0ccd",  # ಉ-matra (ು)
    "\u0cc6": "\u0ccd",  # ಎ-matra (ೆ)
}


@dataclass(frozen=True)
class SuffixRule:
    suffix: str
    category: str
    glide: str


class StemResult(BaseModel):
    """Heuristic stemming output for a single Kannada word."""

    word: str
    stem: str
    suffixes: list[str] = Field(default_factory=list)
    categories: list[str] = Field(default_factory=list)
    layers_stripped: int = 0
    heuristic: bool = True


def load_suffix_rules(suffixes_path: Path) -> list[SuffixRule]:
    """Load and length-sort suffix rules from config/suffixes_kn.txt."""
    if not suffixes_path.exists():
        return []
    rules: list[SuffixRule] = []
    for raw_ln in suffixes_path.read_text(encoding="utf-8").splitlines():
        ln = raw_ln.strip()
        if not ln or ln.startswith("#"):
            continue
        parts = ln.split("|")
        suf = parts[0].strip()
        cat = parts[1].strip() if len(parts) > 1 else "suffix"
        glide = parts[2].strip() if len(parts) > 2 else ""
        if suf:
            rules.append(SuffixRule(suffix=suf, category=cat, glide=glide))
    # Longest match first
    rules.sort(key=lambda r: len(r.suffix), reverse=True)
    return rules


def _strip_one_layer(word: str, rules: list[SuffixRule]) -> tuple[str, SuffixRule | None]:
    """Attempt one longest-match suffix strip handling vowel matras and ವ/ಯ sandhi glides."""
    # Check matra-fused lopa-sandhi & verbal endings first when they strip >=3 chars cleanly
    matra_patterns: tuple[tuple[str, str, str, str], ...] = (
        ("\u0cc1\u0ca4\u0ccd\u0ca4\u0cbf\u0ca6\u0ccd\u0ca6\u0cbe\u0cb0\u0cc6", "ಉತ್ತಿದ್ದಾರೆ", "verbal_prog_pl", "\u0cc1"),
        ("\u0cc1\u0ca4\u0ccd\u0ca4\u0cbf\u0ca6\u0cc6", "ಉತ್ತಿದೆ", "verbal_prog_n", "\u0cc1"),
        ("\u0cc1\u0ca4\u0ccd\u0ca4\u0cbe\u0cb0\u0cc6", "ಉತ್ತಾರೆ", "verbal_pres_pl", "\u0cc1"),
        ("\u0cc1\u0ca4\u0ccd\u0ca4\u0cbe\u0ca8\u0cc6", "ಉತ್ತಾನೆ", "verbal_pres_m", "\u0cc1"),
        ("\u0cc1\u0ca4\u0ccd\u0ca4\u0cbe\u0cb3\u0cc6", "ಉತ್ತಾಳೆ", "verbal_pres_f", "\u0cc1"),
        ("\u0cbf\u0caf\u0cc1\u0ca4\u0ccd\u0ca4\u0cbf\u0ca6\u0ccd\u0ca6\u0cbe\u0cb0\u0cc6", "ಇಯುತ್ತಿದ್ದಾರೆ", "verbal_prog_pl", ""),
        ("\u0cb0\u0cbf\u0ca8\u0cb2\u0ccd\u0cb2\u0cbf", "ಇನಲ್ಲಿ", "locative_lopa", "\u0cb0\u0cc1"),
        ("\u0cb0\u0cbf\u0ca8\u0cbf\u0c82\u0ca6", "ಇನಿಂದ", "instrumental_lopa", "\u0cb0\u0cc1"),
        ("\u0cb0\u0cbf\u0c97\u0cc6", "ಇಗೆ", "dative_lopa", "\u0cb0\u0cc1"),
        ("\u0cb0\u0cbf\u0ca8", "ಇನ", "genitive_lopa", "\u0cb0\u0cc1"),
        ("\u0cbf\u0ca6\u0cb0\u0cc1", "ಇದರು", "verbal_past_pl", "\u0cc1"),
        ("\u0cbf\u0ca6\u0cc6", "ಇದೆ", "verbal_aux", "\u0cc1"),
    )
    for matra_suf, label, cat, restore_tail in matra_patterns:
        if len(word) > len(matra_suf) + 1 and word.endswith(matra_suf):
            base = word[: -len(matra_suf)] + restore_tail
            if count_aksharas(base) >= 2:
                return base, SuffixRule(suffix=label, category=cat, glide="")

    # Direct suffix match
    for rule in rules:
        suf = rule.suffix
        if len(word) <= len(suf):
            continue
        if word.endswith(suf):
            cand = word[: -len(suf)]
            if count_aksharas(cand) < 2 and len(cand) < 2:
                continue
            # If stripping vowel-initial suffix (e.g., ಅನ್ನು from ಬೆಂಗಳೂರನ್ನು) left trailing virama, restore ಉ
            if cand.endswith("\u0ccd"):
                cand_u = cand[:-1] + "\u0cc1"
                if count_aksharas(cand_u) >= 2:
                    return cand_u, rule
            return cand, rule

    return word, None


def strip_kannada_suffixes(
    word: str,
    suffixes_path: Path,
    max_layers: int = 3,
    _cached_rules: list[SuffixRule] | None = None,
) -> StemResult:
    """Heuristically strip up to ``max_layers`` Kannada inflectional/clitic suffixes."""
    rules = _cached_rules if _cached_rules is not None else load_suffix_rules(suffixes_path)
    cur = word.strip()
    stripped: list[str] = []
    cats: list[str] = []

    for _ in range(max_layers):
        nxt, rule = _strip_one_layer(cur, rules)
        if rule is None or nxt == cur:
            break
        stripped.append(rule.suffix)
        cats.append(rule.category)
        cur = nxt
        if rule.category.endswith("_lopa"):
            break

    return StemResult(
        word=word,
        stem=cur,
        suffixes=stripped,
        categories=cats,
        layers_stripped=len(stripped),
        heuristic=True,
    )


def evaluate_stemmer_gold(
    gold_path: Path,
    suffixes_path: Path,
) -> dict[str, Any]:
    """Evaluate heuristic suffix stripper against hand-verified gold pairs."""
    if not gold_path.exists():
        return {"total": 0, "correct": 0, "accuracy": 0.0, "errors": [], "failure_modes": KNOWN_FAILURE_MODES}

    rules = load_suffix_rules(suffixes_path)
    total = 0
    correct = 0
    errors: list[dict[str, Any]] = []
    by_category: dict[str, list[int]] = {}

    for line in gold_path.read_bytes().splitlines():
        if not line.strip():
            continue
        item = orjson.loads(line)
        w = str(item["word"])
        gold_stem = str(item["stem"])
        cat = str(item.get("category", "unknown"))
        pred = strip_kannada_suffixes(w, suffixes_path, _cached_rules=rules)

        total += 1
        ok = pred.stem == gold_stem
        if ok:
            correct += 1
        else:
            errors.append(
                {
                    "word": w,
                    "gold_stem": gold_stem,
                    "pred_stem": pred.stem,
                    "suffixes": pred.suffixes,
                    "category": cat,
                }
            )
        bucket = by_category.setdefault(cat, [0, 0])
        bucket[1] += 1
        if ok:
            bucket[0] += 1

    return {
        "total": total,
        "correct": correct,
        "accuracy": round((correct / total) if total else 0.0, 4),
        "errors": errors,
        "by_category": {
            c: {"correct": v[0], "total": v[1], "accuracy": round(v[0] / v[1], 4)}
            for c, v in sorted(by_category.items())
        },
        "failure_modes": KNOWN_FAILURE_MODES,
    }
