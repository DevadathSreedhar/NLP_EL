"""Unit and property tests for Unicode normalization, invisible chars, and joiner policy."""

from __future__ import annotations

import unicodedata

from hypothesis import given
from hypothesis import strategies as st

from kobs.text.unicode_utils import (
    ZWJ,
    ZWNJ,
    apply_joiner_policy,
    count_nfc_collapses,
    normalize_confusable_punct,
    normalize_nfc,
    strip_invisible_and_controls,
)


def test_nfc_normalization_and_collapse_counting() -> None:
    # Kannada two-part vowel sign decomposed forms vs NFC composed forms
    nfc_ko = "ಕೊ"
    nfd_ko = "\u0c95\u0cc6\u0cc2"
    assert nfc_ko != nfd_ko
    assert normalize_nfc(nfd_ko) == nfc_ko

    nfc_kii = "ಕೀ"
    nfd_kii = "\u0c95\u0cbf\u0cd5"
    assert normalize_nfc(nfd_kii) == nfc_kii

    nfc_koo = "ಕೋ"
    nfd_koo = "\u0c95\u0cca\u0cd5"
    assert normalize_nfc(nfd_koo) == nfc_koo

    report = count_nfc_collapses([nfc_ko, nfd_ko, nfc_kii, nfd_kii, nfc_koo, nfd_koo, "ಮರ"])
    assert report.raw_distinct_types == 7
    assert report.nfc_distinct_types == 4
    assert report.collapsed_types == 3
    assert len(report.examples) == 3


def test_strip_invisible_and_controls() -> None:
    raw = "\ufeffಕನ್ನಡ\u00adಭಾಷೆ\u200e\x00\x07\nಸಾಹಿತ್ಯ\ufe0f"
    cleaned = strip_invisible_and_controls(raw, strip_controls=True)
    assert cleaned == "ಕನ್ನಡಭಾಷೆ\nಸಾಹಿತ್ಯ"
    # ZWNJ and ZWJ must NOT be stripped here (handled by S3 joiner_policy)
    with_joiner = f"ಕ್{ZWNJ}ಷ ಮತ್ತು ರ್{ZWJ}ಕ"
    assert strip_invisible_and_controls(with_joiner) == with_joiner


def test_normalize_confusable_punct() -> None:
    raw = "\u201cಕನ್ನಡ\u201d \u2014 \u2018ಭಾಷೆ\u2019\u2026\u00a0ಅಭಿವೃದ್ಧಿ"
    assert normalize_confusable_punct(raw) == '"ಕನ್ನಡ" - \'ಭಾಷೆ\'... ಅಭಿವೃದ್ಧಿ'


def test_joiner_policies() -> None:
    # Functional joiners after virama vs redundant joiners
    functional_zwnj = f"ಕ್{ZWNJ}ಷ"
    functional_zwj = f"ರ್{ZWJ}ಕ"
    redundant = f"ಕ{ZWNJ}ನ್ನ{ZWJ}ಡ"

    assert apply_joiner_policy(functional_zwnj, "keep") == functional_zwnj
    assert apply_joiner_policy(functional_zwnj, "report_only") == functional_zwnj
    assert apply_joiner_policy(functional_zwnj, "strip_all") == "ಕ್ಷ"
    assert apply_joiner_policy(functional_zwj, "strip_all") == "ರ್ಕ"

    assert apply_joiner_policy(functional_zwnj, "strip_redundant") == functional_zwnj
    assert apply_joiner_policy(functional_zwj, "strip_redundant") == functional_zwj
    assert apply_joiner_policy(redundant, "strip_redundant") == "ಕನ್ನಡ"


@given(st.text(alphabet=st.characters(min_codepoint=0x0C80, max_codepoint=0x0CFF), min_size=0, max_size=40))
def test_nfc_idempotence(text: str) -> None:
    once = normalize_nfc(text)
    twice = normalize_nfc(once)
    assert once == twice
    assert unicodedata.is_normalized("NFC", once)
