"""Toggleable cleaning pipeline DAG (S0-S9) with versioned parameters and StageReports."""

from __future__ import annotations

import hashlib
import html
from collections import Counter
from typing import Any, Literal

import orjson
import regex
from pydantic import BaseModel, Field

from kobs.text.tokenize import classify_script, split_punctuation
from kobs.text.unicode_utils import (
    JoinerMode,
    apply_joiner_policy,
    normalize_confusable_punct,
    normalize_nfc,
    strip_invisible_and_controls,
)

StageId = Literal["S0", "S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9"]

STAGE_METADATA: dict[StageId, dict[str, str]] = {
    "S0": {
        "name": "raw",
        "title": "Raw Format-Normalized Baseline",
        "rationale": "UTF-8 + LF format-normalized baseline tokenized by whitespace splitting.",
    },
    "S1": {
        "name": "markup_strip",
        "title": "Markup, Entity, URL & Social Strip",
        "rationale": "Remove residual HTML/XML tags, entities, URLs, emails, and @/# social tokens.",
    },
    "S2": {
        "name": "unicode_norm",
        "title": "Unicode NFC & Confusable Normalization",
        "rationale": "Canonicalize decomposed Kannada vowel signs (NFC), remove control/bidi chars, unify quotes/dashes.",
    },
    "S3": {
        "name": "joiner_policy",
        "title": "ZWJ / ZWNJ Joiner Policy",
        "rationale": "Handle U+200C/U+200D joiners; strip redundant joiners while preserving virama conjunct semantics.",
    },
    "S4": {
        "name": "punct_policy",
        "title": "Punctuation Policy",
        "rationale": "Split attached punctuation (including Devanagari danda U+0964/U+0965) and strip or separate tokens.",
    },
    "S5": {
        "name": "numeral_policy",
        "title": "Numeral Policy",
        "rationale": "Standardize ASCII and Kannada digits (U+0CE6-U+0CEF) via drop, <NUM>, keep, or ASCII mapping.",
    },
    "S6": {
        "name": "script_filter",
        "title": "Script & Code-Mixing Filter",
        "rationale": "Retain pure Kannada script tokens (or <LATIN> placeholders) and quantify code-mixing.",
    },
    "S7": {
        "name": "dedup",
        "title": "Exact Line & MinHash Document Dedup",
        "rationale": "Eliminate exact duplicate lines and near-duplicate boilerplate documents (Jaccard >= 0.85).",
    },
    "S8": {
        "name": "short_noise_filter",
        "title": "Quality & Noise Threshold Filter",
        "rationale": "Drop short/noisy fragments below Kannada character ratio, min token count, or repetition bounds.",
    },
    "S9": {
        "name": "min_freq_flag",
        "title": "Hapax & Typo Flagging (Analysis Only)",
        "rationale": "Flag frequency=1 hapaxes and Levenshtein-1 neighbor candidates without removing tokens.",
    },
}

_HTML_TAG_RE = regex.compile(r"<[^>]+>")
_WIKI_LINK_RE = regex.compile(r"\[\[([^|\]]+\|)?([^\]]+)\]\]")
_WIKI_TPL_RE = regex.compile(r"\{\{[^}]*\}\}")
_URL_RE = regex.compile(r"^(?:https?://|www\.)\S+$", regex.IGNORECASE)
_EMBEDDED_URL_RE = regex.compile(r"(?:https?://|www\.)\S+", regex.IGNORECASE)
_EMAIL_RE = regex.compile(r"^[\w.+-]+@[\w-]+\.[\w.-]+$")
_MENTION_HASHTAG_RE = regex.compile(r"^[@#][\w\p{Script=Kannada}_-]+$")
_KANNADA_DIGIT_TRANS = str.maketrans("೦೧೨೩೪೫೬೭೮೯", "0123456789")
_HAS_DIGIT_RE = regex.compile(r"\p{Nd}")
_PUNCT_ONLY_RE = regex.compile(r"^[\p{P}\u0964\u0965]+$")

_PLACEHOLDERS = frozenset({"<URL>", "<EMAIL>", "<MENTION>", "<NUM>", "<LATIN>"})


class StageConfig(BaseModel):
    """Configuration for a single pipeline stage."""

    enabled: bool = True
    params: dict[str, Any] = Field(default_factory=dict)


class PipelineConfig(BaseModel):
    """Full pipeline configuration across S0-S9."""

    stages: dict[StageId, StageConfig]

    def canonical_json(self) -> str:
        """Deterministic sorted JSON representation for hashing and caching."""
        ordered = {
            sid: {
                "enabled": self.stages[sid].enabled,
                "params": self.stages[sid].params,
            }
            for sid in sorted(self.stages.keys())
        }
        return orjson.dumps(ordered, option=orjson.OPT_SORT_KEYS).decode("utf-8")

    def canonical_hash(self, corpus_version: str = "1.0.0") -> str:
        """Compute canonical SHA-256 cache key combining sorted stage config and corpus version."""
        payload = f"{corpus_version}:{self.canonical_json()}".encode()
        return hashlib.sha256(payload).hexdigest()[:16]

    def token_prefix_hash(self, up_to_stage: StageId, corpus_version: str = "1.0.0") -> str:
        """Compute hash for stages S0..up_to_stage (used for prefix memoization)."""
        order: list[StageId] = ["S0", "S1", "S2", "S3", "S4", "S5", "S6"]
        sub = {
            sid: {
                "enabled": self.stages[sid].enabled,
                "params": self.stages[sid].params,
            }
            for sid in order
            if order.index(sid) <= order.index(up_to_stage) and sid in self.stages
        }
        raw = f"{corpus_version}:{orjson.dumps(sub, option=orjson.OPT_SORT_KEYS).decode('utf-8')}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


class ChangedTokenSample(BaseModel):
    """Sample removed or transformed token with corpus frequency."""

    raw_token: str
    after_tokens: list[str]
    frequency: int
    action: Literal["removed", "transformed"]


class StageReport(BaseModel):
    """Quantified before/after report emitted by every pipeline stage."""

    stage_id: StageId
    stage_name: str
    enabled: bool
    tokens_before: int
    tokens_after: int
    types_before: int
    types_after: int
    hapax_before: int
    hapax_after: int
    sample_changed: list[ChangedTokenSample] = Field(default_factory=list)
    summary: str
    extra: dict[str, Any] = Field(default_factory=dict)


def default_standard_config() -> PipelineConfig:
    """Return the default 'standard' pipeline configuration."""
    return PipelineConfig(
        stages={
            "S0": StageConfig(enabled=True, params={}),
            "S1": StageConfig(
                enabled=True,
                params={"url_mode": "remove", "email_mode": "remove", "mention_mode": "remove"},
            ),
            "S2": StageConfig(
                enabled=True,
                params={"form": "NFC", "strip_controls": True, "normalize_confusables": True},
            ),
            "S3": StageConfig(enabled=True, params={"mode": "strip_redundant"}),
            "S4": StageConfig(enabled=True, params={"mode": "strip"}),
            "S5": StageConfig(enabled=True, params={"mode": "placeholder"}),
            "S6": StageConfig(enabled=True, params={"mode": "pure_kannada"}),
            "S7": StageConfig(
                enabled=True,
                params={"exact_line": True, "near_doc": True, "jaccard_threshold": 0.85},
            ),
            "S8": StageConfig(
                enabled=True,
                params={"min_kannada_ratio": 0.6, "min_tokens": 3, "max_repeated_ngram_ratio": 0.4},
            ),
            "S9": StageConfig(
                enabled=True,
                params={"hapax_threshold": 1, "suggest_levenshtein": True},
            ),
        }
    )


def preset_config(name: Literal["raw", "minimal", "standard", "aggressive"]) -> PipelineConfig:
    """Construct one of the 4 named pipeline presets."""
    cfg = default_standard_config()
    if name == "standard":
        return cfg
    if name == "raw":
        raw_sids: tuple[StageId, ...] = ("S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9")
        for sid in raw_sids:
            cfg.stages[sid].enabled = False
        return cfg
    if name == "minimal":
        cfg.stages["S3"].params = {"mode": "keep"}
        min_sids: tuple[StageId, ...] = ("S5", "S6", "S7", "S8")
        for sid in min_sids:
            cfg.stages[sid].enabled = False
        return cfg
    if name == "aggressive":
        cfg.stages["S3"].params = {"mode": "strip_all"}
        cfg.stages["S5"].params = {"mode": "drop"}
        cfg.stages["S7"].params = {"exact_line": True, "near_doc": True, "jaccard_threshold": 0.80}
        cfg.stages["S8"].params = {
            "min_kannada_ratio": 0.8,
            "min_tokens": 5,
            "max_repeated_ngram_ratio": 0.3,
        }
        return cfg
    raise ValueError(f"Unknown preset: {name}")


def apply_s1_markup_strip(token: str, params: dict[str, Any]) -> list[str]:
    """S1: Strip HTML/XML/wiki markup, entities, URLs, emails, and hashtags/mentions."""
    # Fast guard: S1 only touches tokens containing markup, entities, URLs, emails, or @/# tags
    if (
        "<" not in token
        and "&" not in token
        and "[" not in token
        and "{" not in token
        and "=" not in token
        and "@" not in token
        and "#" not in token
        and "http" not in token
        and "HTTP" not in token
        and "www." not in token
        and "WWW." not in token
    ):
        return [token]

    url_mode = str(params.get("url_mode", "remove"))
    email_mode = str(params.get("email_mode", "remove"))
    mention_mode = str(params.get("mention_mode", "remove"))

    if _URL_RE.match(token):
        return ["<URL>"] if url_mode == "placeholder" else []
    if _EMAIL_RE.match(token):
        return ["<EMAIL>"] if email_mode == "placeholder" else []
    if _MENTION_HASHTAG_RE.match(token):
        return ["<MENTION>"] if mention_mode == "placeholder" else []

    t = html.unescape(token)
    t = _EMBEDDED_URL_RE.sub("<URL>" if url_mode == "placeholder" else "", t)
    t = _HTML_TAG_RE.sub("", t)
    t = _WIKI_TPL_RE.sub("", t)
    t = _WIKI_LINK_RE.sub(r"\2", t)
    t = t.replace("==", "").strip()
    if not t:
        return []
    return t.split()


def apply_s2_unicode_norm(token: str, params: dict[str, Any]) -> list[str]:
    """S2: Apply NFC, strip invisible/control chars, and normalize confusable punctuation."""
    t = token
    if bool(params.get("strip_controls", True)):
        t = strip_invisible_and_controls(t, strip_controls=True)
    if bool(params.get("normalize_confusables", True)):
        t = normalize_confusable_punct(t)
    if str(params.get("form", "NFC")).upper() == "NFC":
        t = normalize_nfc(t)
    t = t.strip()
    return t.split() if t else []


def apply_s3_joiner_policy(token: str, params: dict[str, Any]) -> list[str]:
    """S3: Apply ZWJ/ZWNJ policy (keep, strip_all, strip_redundant, report_only)."""
    mode: JoinerMode = params.get("mode", "strip_redundant")
    t = apply_joiner_policy(token, mode=mode)
    return [t] if t else []


def apply_s4_punct_policy(token: str, params: dict[str, Any]) -> list[str]:
    """S4: Split attached punctuation according to strip | keep_separate | drop."""
    if token in _PLACEHOLDERS:
        return [token]
    mode = params.get("mode", "strip")
    if mode not in ("strip", "keep_separate", "drop"):
        mode = "strip"
    return split_punctuation(token, mode=mode)


def apply_s5_numeral_policy(token: str, params: dict[str, Any]) -> list[str]:
    """S5: Handle ASCII digits, Kannada digits (U+0CE6-U+0CEF), and mixed numeral tokens."""
    if token in _PLACEHOLDERS:
        return [token]
    mode = str(params.get("mode", "placeholder"))
    if mode == "keep":
        return [token]
    if not _HAS_DIGIT_RE.search(token):
        return [token]
    if mode == "drop":
        return []
    if mode == "placeholder":
        return ["<NUM>"]
    if mode == "normalize_ascii":
        return [token.translate(_KANNADA_DIGIT_TRANS)]
    raise ValueError(f"Unknown numeral policy mode: {mode}")


def apply_s6_script_filter(token: str, params: dict[str, Any]) -> list[str]:
    """S6: Filter tokens by script classification (pure_kannada | keep_latin_placeholder | drop_foreign | keep_all)."""
    mode = str(params.get("mode", "pure_kannada"))
    if mode == "keep_all":
        return [token]
    if token in _PLACEHOLDERS:
        return [token] if mode != "pure_kannada" or token == "<NUM>" else []
    sclass = classify_script(token)
    if sclass == "pure_kannada":
        return [token]
    if mode == "pure_kannada":
        return []
    if mode == "keep_latin_placeholder":
        if sclass == "latin":
            return ["<LATIN>"]
        if sclass in ("ascii_digits", "kannada_digits", "punctuation"):
            return [token]
        return []
    if mode == "drop_foreign":
        if sclass in ("ascii_digits", "kannada_digits", "punctuation"):
            return [token]
        return []
    raise ValueError(f"Unknown script_filter mode: {mode}")


def apply_token_stages(
    raw_token: str,
    config: PipelineConfig,
    up_to_stage: StageId = "S6",
) -> list[str]:
    """Apply enabled token-level stages (S1..up_to_stage) to a single raw whitespace token."""
    tokens: list[str] = [raw_token]
    order: list[StageId] = ["S1", "S2", "S3", "S4", "S5", "S6"]
    limit_idx = order.index(up_to_stage) if up_to_stage in order else len(order) - 1

    for idx, sid in enumerate(order):
        if idx > limit_idx:
            break
        scfg = config.stages.get(sid)
        if scfg is None or not scfg.enabled:
            continue
        next_tokens: list[str] = []
        for tok in tokens:
            if sid == "S1":
                next_tokens.extend(apply_s1_markup_strip(tok, scfg.params))
            elif sid == "S2":
                next_tokens.extend(apply_s2_unicode_norm(tok, scfg.params))
            elif sid == "S3":
                next_tokens.extend(apply_s3_joiner_policy(tok, scfg.params))
            elif sid == "S4":
                next_tokens.extend(apply_s4_punct_policy(tok, scfg.params))
            elif sid == "S5":
                next_tokens.extend(apply_s5_numeral_policy(tok, scfg.params))
            elif sid == "S6":
                next_tokens.extend(apply_s6_script_filter(tok, scfg.params))
        tokens = next_tokens
        if not tokens:
            break
    return tokens


def apply_single_stage(token: str, stage_id: StageId, params: dict[str, Any]) -> list[str]:
    """Apply exactly one token-level stage (S1..S6) to a single token."""
    if stage_id == "S1":
        return apply_s1_markup_strip(token, params)
    if stage_id == "S2":
        return apply_s2_unicode_norm(token, params)
    if stage_id == "S3":
        return apply_s3_joiner_policy(token, params)
    if stage_id == "S4":
        return apply_s4_punct_policy(token, params)
    if stage_id == "S5":
        return apply_s5_numeral_policy(token, params)
    if stage_id == "S6":
        return apply_s6_script_filter(token, params)
    return [token]


def suggest_levenshtein_neighbors(
    freq_map: dict[str, int],
    hapax_threshold: int = 1,
    min_high_freq_ratio: int = 10,
    max_candidates: int = 200,
) -> list[dict[str, Any]]:
    """S9 helper: Find low-frequency types within Levenshtein distance 1 of much more frequent types."""
    high_freqs = sorted(
        ((w, c) for w, c in freq_map.items() if c >= min_high_freq_ratio and w not in _PLACEHOLDERS and len(w) >= 2),
        key=lambda x: x[1],
        reverse=True,
    )[:4000]
    # Index high-freq words by (length, first_char) and also bucket by (length, second_char)
    # so Levenshtein-1 lookup is O(1) bucketed with zero missed matches.
    by_len_first: dict[tuple[int, str], list[tuple[str, int]]] = {}
    by_len_second: dict[tuple[int, str], list[tuple[str, int]]] = {}
    for w, c in high_freqs:
        by_len_first.setdefault((len(w), w[0]), []).append((w, c))
        by_len_second.setdefault((len(w), w[1]), []).append((w, c))

    low_freqs = sorted(
        ((w, c) for w, c in freq_map.items() if c <= hapax_threshold and len(w) >= 3 and w not in _PLACEHOLDERS),
        key=lambda x: x[0],
    )[:2000]

    suggestions: list[dict[str, Any]] = []
    for lw, lc in low_freqs:
        L = len(lw)
        matched = False
        for cand_len in (L - 1, L, L + 1):
            seen_hw: set[str] = set()
            candidates = (
                by_len_first.get((cand_len, lw[0]), [])
                + by_len_first.get((cand_len, lw[1]), [])
                + by_len_second.get((cand_len, lw[0]), [])
                + by_len_second.get((cand_len, lw[1]), [])
            )
            for hw, hc in candidates:
                if hw in seen_hw or hc < lc * min_high_freq_ratio or lw == hw:
                    continue
                seen_hw.add(hw)
                if _is_levenshtein_1(lw, hw):
                    suggestions.append(
                        {"token": lw, "freq": lc, "suggestion": hw, "suggestion_freq": hc}
                    )
                    matched = True
                    break
            if matched:
                break
        if len(suggestions) >= max_candidates:
            break
    return suggestions


def _is_levenshtein_1(a: str, b: str) -> bool:
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la == lb:
        diffs = 0
        for ca, cb in zip(a, b, strict=True):
            if ca != cb:
                diffs += 1
                if diffs > 1:
                    return False
        return diffs == 1
    if la > lb:
        a, b = b, a
        la, lb = lb, la
    i = j = 0
    found_diff = False
    while i < la and j < lb:
        if a[i] != b[j]:
            if found_diff:
                return False
            found_diff = True
            j += 1
        else:
            i += 1
            j += 1
    return True


def build_stage_report_from_counts(
    stage_id: StageId,
    enabled: bool,
    before_counts: Counter[str],
    after_counts: Counter[str],
    sample_changed: list[ChangedTokenSample],
    extra: dict[str, Any] | None = None,
) -> StageReport:
    """Construct a StageReport comparing before vs after token frequency maps."""
    toks_before = sum(before_counts.values())
    toks_after = sum(after_counts.values())
    types_before = len(before_counts)
    types_after = len(after_counts)
    hapax_before = sum(1 for c in before_counts.values() if c == 1)
    hapax_after = sum(1 for c in after_counts.values() if c == 1)

    tok_diff = toks_before - toks_after
    typ_diff = types_before - types_after
    pct = (tok_diff / toks_before * 100.0) if toks_before > 0 else 0.0
    name = STAGE_METADATA[stage_id]["name"]

    if not enabled:
        summary = f"{stage_id} ({name}) disabled — 0 tokens changed."
    elif stage_id == "S9":
        summary = f"{stage_id} ({name}) flagged {hapax_after:,} hapaxes (analysis only)."
    else:
        summary = (
            f"{stage_id} ({name}) removed {tok_diff:,} tokens ({pct:.2f}%) "
            f"and {typ_diff:,} types."
        )

    return StageReport(
        stage_id=stage_id,
        stage_name=name,
        enabled=enabled,
        tokens_before=toks_before,
        tokens_after=toks_after,
        types_before=types_before,
        types_after=types_after,
        hapax_before=hapax_before,
        hapax_after=hapax_after,
        sample_changed=sample_changed[:200],
        summary=summary,
        extra=extra or {},
    )
