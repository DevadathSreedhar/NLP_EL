"""Tests for cleaning pipeline stages S0-S9, TypeTable engine, and recompute budget."""

from __future__ import annotations

import json
import time
from pathlib import Path

import orjson
from hypothesis import given
from hypothesis import strategies as st

from kobs.store.typetable import (
    TypeTablePipelineEngine,
    apply_token_stages_fast,
    build_domain_typetable,
)
from kobs.text.clean_stages import (
    PipelineConfig,
    apply_s1_markup_strip,
    apply_s2_unicode_norm,
    apply_s3_joiner_policy,
    apply_s4_punct_policy,
    apply_s5_numeral_policy,
    apply_s6_script_filter,
    apply_token_stages,
    default_standard_config,
    preset_config,
)
from kobs.text.unicode_utils import ZWJ, ZWNJ


def test_individual_cleaning_stages() -> None:
    # S1 markup_strip
    assert apply_s1_markup_strip("https://kn.wikipedia.org/wiki/ಕರ್ನಾಟಕ", {"url_mode": "remove"}) == []
    assert apply_s1_markup_strip("https://example.com", {"url_mode": "placeholder"}) == ["<URL>"]
    assert apply_s1_markup_strip("a@b.org", {"email_mode": "placeholder"}) == ["<EMAIL>"]
    assert apply_s1_markup_strip("#ಕನ್ನಡ", {"mention_mode": "remove"}) == []
    assert apply_s1_markup_strip("<ref>ಉಲ್ಲೇಖ</ref>", {}) == ["ಉಲ್ಲೇಖ"]
    assert apply_s1_markup_strip("ಸಾಹಿತ್ಯ&nbsp;ಪರಿಷತ್ತು", {}) == ["ಸಾಹಿತ್ಯ", "ಪರಿಷತ್ತು"]

    # S2 unicode_norm
    nfd = "\u0c95\u0cc6\u0cc2\u200e"
    assert apply_s2_unicode_norm(nfd, {"form": "NFC", "strip_controls": True}) == ["ಕೊ"]
    assert apply_s2_unicode_norm("\u201cಕನ್ನಡ\u201d", {"normalize_confusables": True}) == ['"ಕನ್ನಡ"']

    # S3 joiner_policy
    assert apply_s3_joiner_policy(f"ಕ್{ZWNJ}ಷ", {"mode": "strip_redundant"}) == [f"ಕ್{ZWNJ}ಷ"]
    assert apply_s3_joiner_policy(f"ಕ{ZWNJ}ನ್ನ{ZWJ}ಡ", {"mode": "strip_redundant"}) == ["ಕನ್ನಡ"]
    assert apply_s3_joiner_policy(f"ಕ್{ZWNJ}ಷ", {"mode": "strip_all"}) == ["ಕ್ಷ"]

    # S4 punct_policy
    assert apply_s4_punct_policy('"ಕನ್ನಡ,"', {"mode": "strip"}) == ["ಕನ್ನಡ"]
    assert apply_s4_punct_policy('"ಕನ್ನಡ,"', {"mode": "keep_separate"}) == ['"', "ಕನ್ನಡ", ',"']
    assert apply_s4_punct_policy("ಕನ್ನಡ।", {"mode": "strip"}) == ["ಕನ್ನಡ"]

    # S5 numeral_policy
    assert apply_s5_numeral_policy("೨೦೨೫", {"mode": "normalize_ascii"}) == ["2025"]
    assert apply_s5_numeral_policy("೨೦೨೫", {"mode": "placeholder"}) == ["<NUM>"]
    assert apply_s5_numeral_policy("2025", {"mode": "drop"}) == []
    assert apply_s5_numeral_policy("2025", {"mode": "keep"}) == ["2025"]

    # S6 script_filter
    assert apply_s6_script_filter("ಕನ್ನಡ", {"mode": "pure_kannada"}) == ["ಕನ್ನಡ"]
    assert apply_s6_script_filter("Bengaluru", {"mode": "pure_kannada"}) == []
    assert apply_s6_script_filter("Bengaluru", {"mode": "keep_latin_placeholder"}) == ["<LATIN>"]
    assert apply_s6_script_filter("भारत", {"mode": "pure_kannada"}) == []


def test_config_canonical_hash_determinism() -> None:
    c1 = default_standard_config()
    c2 = preset_config("standard")
    assert c1.canonical_hash() == c2.canonical_hash()
    c2.stages["S5"].params["mode"] = "drop"
    assert c1.canonical_hash() != c2.canonical_hash()


@given(
    st.text(
        alphabet=st.one_of(
            st.characters(min_codepoint=0x0C80, max_codepoint=0x0CFF),
            st.sampled_from(["a", "Z", "1", ".", ",", "<", ">", "&", "\u200c", "\u200d"]),
        ),
        min_size=0,
        max_size=24,
    )
)
def test_fastpath_equivalence_and_determinism(tok: str) -> None:
    cfg = default_standard_config()
    r1 = apply_token_stages(tok, cfg)
    r2 = apply_token_stages_fast(tok, cfg)
    assert r1 == r2
    assert apply_token_stages(tok, cfg) == r1


def test_fixture_corpus_pipeline_and_expected_stages(tmp_path: Path) -> None:
    fixture_txt = Path(__file__).parent / "fixtures" / "sample_corpus.txt"
    expected = json.loads(
        (Path(__file__).parent / "fixtures" / "expected_stages.json").read_text(encoding="utf-8")
    )

    lines = fixture_txt.read_text(encoding="utf-8").splitlines()
    docs_jsonl = tmp_path / "fixture_docs.jsonl"
    # Group every 20 lines as a synthetic document
    with docs_jsonl.open("wb") as fh:
        for i in range(0, len(lines), 20):
            chunk = "\n".join(lines[i : i + 20])
            fh.write(
                orjson.dumps({"doc_id": f"fix_{i}", "domain": "fixture", "text": chunk}) + b"\n"
            )

    tt_parquet = tmp_path / "cache" / "typetables" / "fixture.parquet"
    meta_parquet = tmp_path / "cache" / "typetables" / "fixture_docs.parquet"
    build_stats = build_domain_typetable(docs_jsonl, tt_parquet, meta_parquet, domain="fixture")
    assert build_stats["exact_dup_lines"] >= 2

    engine = TypeTablePipelineEngine(tmp_path / "cache")
    t0 = time.perf_counter()
    res = engine.evaluate_domain("fixture", default_standard_config())
    elapsed = time.perf_counter() - t0
    assert elapsed < 3.0
    assert res["tokens"] > 0
    assert res["types"] > 0
    assert len(res["stage_reports"]) == 10

    freq_path = tmp_path / "cache" / "configs" / res["config_hash"] / "fixture_freq.parquet"
    import polars as pl

    freq_df = pl.read_parquet(freq_path)
    vocab = set(freq_df["out_token"].to_list())
    for excl in expected["stage_assertions"]["S6_script_filter"]["pure_kannada_excludes_latin"]:
        assert excl not in vocab
    for excl in expected["stage_assertions"]["S6_script_filter"]["pure_kannada_excludes_devanagari"]:
        assert excl not in vocab


def test_one_million_token_synthetic_recompute_budget(tmp_path: Path) -> None:
    """Assert type-level recomputation on a 1M-token synthetic corpus stays well within 3s budget."""
    import polars as pl

    # Build a synthetic 1M-token TypeTable with ~45,000 distinct raw types (realistic Zipfian tail)
    n_types = 45_000
    raw_tokens = [f"ಕನ್ನಡಪದ{i}" for i in range(n_types - 500)] + [
        f"word{i}." for i in range(250)
    ] + [f"https://ex.org/{i}" for i in range(250)]
    counts = [max(1, int(80_000 / (r + 5))) for r in range(n_types)]
    # Scale top token so total ~= 1,000,000
    diff = 1_000_000 - sum(counts)
    if diff > 0:
        counts[0] += diff

    tt_dir = tmp_path / "cache" / "typetables"
    tt_dir.mkdir(parents=True, exist_ok=True)
    pl.DataFrame(
        {
            "raw_token": raw_tokens,
            "count_all": counts,
            "count_dedup": [max(0, int(c * 0.92)) for c in counts],
            "count_filtered": [max(0, int(c * 0.95)) for c in counts],
            "count_dedup_filtered": [max(0, int(c * 0.88)) for c in counts],
            "n_docs": [min(500, c) for c in counts],
        }
    ).write_parquet(tt_dir / "synth1m.parquet")

    engine = TypeTablePipelineEngine(tmp_path / "cache")
    cfg = PipelineConfig(stages=default_standard_config().stages)

    # Uncached cold run
    t0 = time.perf_counter()
    res_cold = engine.evaluate_domain("synth1m", cfg, include_stage_reports=True)
    cold_sec = time.perf_counter() - t0
    assert res_cold["tokens"] > 500_000
    assert cold_sec < 3.0, f"Cold 1M recompute took {cold_sec:.2f}s (exceeds 3.0s budget)"

    # Toggle S7/S8 (reuses memoized S1..S6 token map)
    cfg2 = cfg.model_copy(deep=True)
    cfg2.stages["S7"].enabled = False
    t1 = time.perf_counter()
    res_toggle = engine.evaluate_domain("synth1m", cfg2, include_stage_reports=True)
    toggle_sec = time.perf_counter() - t1
    assert res_toggle["tokens"] > res_cold["tokens"]
    assert toggle_sec < 3.0, f"Toggle 1M recompute took {toggle_sec:.2f}s (exceeds 3.0s budget)"
