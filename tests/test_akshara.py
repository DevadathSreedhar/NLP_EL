"""Unit and property tests for Kannada orthographic-syllable (akshara) segmentation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from kobs.text.akshara import (
    count_aksharas,
    count_codepoints,
    count_graphemes,
    explain_aksharas,
    extract_kannada_aksharas,
    measure_lengths,
    segment_aksharas,
    segment_graphemes,
)


@pytest.mark.parametrize(
    ("word", "expected_count", "expected_segments"),
    [
        # 5 required canonical test words
        ("ಕನ್ನಡ", 3, ["ಕ", "ನ್ನ", "ಡ"]),
        ("ಕರ್ನಾಟಕ", 4, ["ಕ", "ರ್ನಾ", "ಟ", "ಕ"]),
        ("ಪ್ರಸ್ತಾಪ", 3, ["ಪ್ರ", "ಸ್ತಾ", "ಪ"]),
        ("ಸ್ವಾತಂತ್ರ್ಯ", 3, ["ಸ್ವಾ", "ತಂ", "ತ್ರ್ಯ"]),
        ("ವಿದ್ಯಾರ್ಥಿ", 3, ["ವಿ", "ದ್ಯಾ", "ರ್ಥಿ"]),
        # 35+ additional cases: conjuncts, arkavattu, anusvara, visarga, vowels, halant, ZWJ/ZWNJ
        ("ಬೆಂಗಳೂರು", 4, ["ಬೆಂ", "ಗ", "ಳೂ", "ರು"]),
        ("ಮೈಸೂರು", 3, ["ಮೈ", "ಸೂ", "ರು"]),
        ("ಹಂಪಿ", 2, ["ಹಂ", "ಪಿ"]),
        ("ದುಃಖ", 2, ["ದುಃ", "ಖ"]),
        ("ಅಂತಃಕರಣ", 5, ["ಅಂ", "ತಃ", "ಕ", "ರ", "ಣ"]),
        ("ಓಂ", 1, ["ಓಂ"]),
        ("ಅ", 1, ["ಅ"]),
        ("ಆಕಾಶ", 3, ["ಆ", "ಕಾ", "ಶ"]),
        ("ಇತಿಹಾಸ", 4, ["ಇ", "ತಿ", "ಹಾ", "ಸ"]),
        ("ಈಶ್ವರ", 3, ["ಈ", "ಶ್ವ", "ರ"]),
        ("ಉದ್ಯೋಗ", 3, ["ಉ", "ದ್ಯೋ", "ಗ"]),
        ("ಊರು", 2, ["ಊ", "ರು"]),
        ("ಋಷಿ", 2, ["ಋ", "ಷಿ"]),
        ("ಎಲ್ಲ", 2, ["ಎ", "ಲ್ಲ"]),
        ("ಏಕತೆ", 3, ["ಏ", "ಕ", "ತೆ"]),
        ("ಐಕ್ಯ", 2, ["ಐ", "ಕ್ಯ"]),
        ("ಒಂದು", 2, ["ಒಂ", "ದು"]),
        ("ಔಷಧ", 3, ["ಔ", "ಷ", "ಧ"]),
        ("ಕ್ಷೇತ್ರ", 2, ["ಕ್ಷೇ", "ತ್ರ"]),
        ("ಜ್ಞಾನ", 2, ["ಜ್ಞಾ", "ನ"]),
        ("ಶ್ರೇಷ್ಠ", 2, ["ಶ್ರೇ", "ಷ್ಠ"]),
        ("ಬ್ರಹ್ಮಾಂಡ", 3, ["ಬ್ರ", "ಹ್ಮಾಂ", "ಡ"]),
        ("ರಾಷ್ಟ್ರ", 2, ["ರಾ", "ಷ್ಟ್ರ"]),
        ("ಸಂಸ್ಕೃತಿ", 3, ["ಸಂ", "ಸ್ಕೃ", "ತಿ"]),
        ("ಅಭಿವೃದ್ಧಿ", 4, ["ಅ", "ಭಿ", "ವೃ", "ದ್ಧಿ"]),
        ("ಕಾರ್ಯಕ್ರಮ", 4, ["ಕಾ", "ರ್ಯ", "ಕ್ರ", "ಮ"]),
        ("ಸೂರ್ಯ", 2, ["ಸೂ", "ರ್ಯ"]),
        ("ಧರ್ಮ", 2, ["ಧ", "ರ್ಮ"]),
        ("ವರ್ಷ", 2, ["ವ", "ರ್ಷ"]),
        ("ಪುಸ್ತಕ", 3, ["ಪು", "ಸ್ತ", "ಕ"]),
        ("ಲಕ್ಷ್ಮಿ", 2, ["ಲ", "ಕ್ಷ್ಮಿ"]),
        ("ಸ್ತ್ರೀ", 1, ["ಸ್ತ್ರೀ"]),
        ("ಶ್ರೀಮತಿ", 3, ["ಶ್ರೀ", "ಮ", "ತಿ"]),
        ("ಪ್ರಜ್ಞೆ", 2, ["ಪ್ರ", "ಜ್ಞೆ"]),
        ("ಸತ್", 2, ["ಸ", "ತ್"]),
        ("ಕ್\u200cಷ", 2, ["ಕ್\u200c", "ಷ"]),
        ("ರ್\u200dಕ", 1, ["ರ್\u200dಕ"]),
        ("ಪುನಃ", 2, ["ಪು", "ನಃ"]),
        ("ಮತ್ತೊಂದು", 3, ["ಮ", "ತ್ತೊಂ", "ದು"]),
    ],
)
def test_akshara_segmentation_counts_and_slices(
    word: str, expected_count: int, expected_segments: list[str]
) -> None:
    segments = segment_aksharas(word)
    assert segments == expected_segments
    assert count_aksharas(word) == expected_count
    assert "".join(segments) == word


def test_required_fixture_akshara_counts() -> None:
    expected_path = Path(__file__).parent / "fixtures" / "expected_stages.json"
    data = json.loads(expected_path.read_text(encoding="utf-8"))
    for word, expected in data["required_akshara_counts"].items():
        assert count_aksharas(word) == expected


def test_three_length_metrics_and_explain() -> None:
    word = "ಸ್ವಾತಂತ್ರ್ಯ"
    metrics = measure_lengths(word)
    assert metrics.aksharas == 3
    assert metrics.codepoints == count_codepoints(word) == 11
    assert metrics.graphemes == count_graphemes(word)
    assert metrics.codepoints > metrics.aksharas

    info = explain_aksharas(word)
    assert info.aksharas == ["ಸ್ವಾ", "ತಂ", "ತ್ರ್ಯ"]
    assert len(info.graphemes) == metrics.graphemes
    assert extract_kannada_aksharas("ಕನ್ನಡ 2025!") == ["ಕ", "ನ್ನ", "ಡ"]


@given(
    st.text(
        alphabet=st.one_of(
            st.characters(min_codepoint=0x0C80, max_codepoint=0x0CFF),
            st.sampled_from(["\u200c", "\u200d", " ", ".", "1", "a"]),
        ),
        min_size=0,
        max_size=60,
    )
)
def test_akshara_segmentation_is_lossless(text: str) -> None:
    segments = segment_aksharas(text)
    assert "".join(segments) == text
    assert "".join(segment_graphemes(text)) == text
