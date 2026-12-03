"""Unit tests for Kannada tokenization and script classification."""

from __future__ import annotations

from kobs.text.tokenize import (
    KANNADA_WORD_RE,
    classify_script,
    is_kannada_word,
    split_punctuation,
    tokenize_raw,
)


def test_kannada_word_regex_excludes_kannada_digits_and_includes_joiners() -> None:
    text = "ಕನ್ನಡ ೨೦೨೫ ಕ್\u200cಷ ರ್\u200dಕ Bengalore 123 । ॥"
    matches = KANNADA_WORD_RE.findall(text)
    assert matches == ["ಕನ್ನಡ", "ಕ್\u200cಷ", "ರ್\u200dಕ"]


def test_is_kannada_word() -> None:
    assert is_kannada_word("ಕರ್ನಾಟಕ")
    assert is_kannada_word("ಕ್\u200cಷ")
    assert not is_kannada_word("೨೦೨೫")
    assert not is_kannada_word("\u200c\u200d")
    assert not is_kannada_word("Bengaluru")
    assert not is_kannada_word("ಕನ್ನಡ123")


def test_classify_script() -> None:
    assert classify_script("ಬೆಂಗಳೂರು") == "pure_kannada"
    assert classify_script("೨೦೨೫") == "kannada_digits"
    assert classify_script("2025") == "ascii_digits"
    assert classify_script("Kannada") == "latin"
    assert classify_script("भारत") == "other_indic"
    assert classify_script("।") == "punctuation"
    assert classify_script("॥") == "punctuation"
    assert classify_script("ಕನ್ನಡ2025") == "mixed"


def test_split_punctuation() -> None:
    assert split_punctuation('"ಕನ್ನಡ,"', mode="strip") == ["ಕನ್ನಡ"]
    assert split_punctuation('"ಕನ್ನಡ,"', mode="keep_separate") == ['"', "ಕನ್ನಡ", ',"']
    assert split_punctuation("...", mode="drop") == []
    assert split_punctuation("ಕನ್ನಡ।", mode="strip") == ["ಕನ್ನಡ"]


def test_tokenize_raw() -> None:
    assert tokenize_raw("ಕನ್ನಡ   ಭಾಷೆ\tಸಾಹಿತ್ಯ\n") == ["ಕನ್ನಡ", "ಭಾಷೆ", "ಸಾಹಿತ್ಯ"]
