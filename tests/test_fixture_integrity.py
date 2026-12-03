"""Integrity checks for the hand-written Kannada fixture corpus."""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path

from kobs.text.unicode_utils import ZWJ, ZWNJ, count_nfc_collapses

FIXTURE_DIR = Path(__file__).parent / "fixtures"


def test_sample_corpus_meets_size_and_coverage_requirements() -> None:
    corpus_path = FIXTURE_DIR / "sample_corpus.txt"
    expected = json.loads((FIXTURE_DIR / "expected_stages.json").read_text(encoding="utf-8"))

    lines = corpus_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) >= expected["min_lines"]

    full_text = "\n".join(lines)
    assert ZWJ in full_text
    assert ZWNJ in full_text
    assert not unicodedata.is_normalized("NFC", full_text)  # Must include NFD test variants
    assert "http://" in full_text and "https://" in full_text
    assert "&nbsp;" in full_text and "<ref>" in full_text
    assert "[[" in full_text and "{{" in full_text
    assert "।" in full_text or "॥" in full_text
    assert "भारत" in full_text and "Bengaluru" in full_text

    tokens = full_text.split()
    nfc_report = count_nfc_collapses(tokens)
    assert nfc_report.collapsed_types >= expected["stage_assertions"]["S2_unicode_norm"]["nfc_collapse_min_pairs"]
