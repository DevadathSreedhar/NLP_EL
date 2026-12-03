"""Unit tests for heuristic Kannada stemmer, gold evaluation, Morfessor, SPM, and AksharaTrie."""

from __future__ import annotations

from pathlib import Path

from kobs.morph.morfessor_seg import morfessor_vocab_stats, train_morfessor_model
from kobs.morph.spm import train_and_eval_spm
from kobs.morph.stem_explorer import AksharaTrie, compute_type_reduction_summary, query_stem_family
from kobs.morph.suffix_strip import evaluate_stemmer_gold, strip_kannada_suffixes

ROOT = Path(__file__).resolve().parents[1]
SUFFIXES_PATH = ROOT / "config" / "suffixes_kn.txt"
GOLD_PATH = ROOT / "data" / "annotations" / "stems_gold.jsonl"


def test_sandhi_and_suffix_stripping() -> None:
    assert strip_kannada_suffixes("ಮರವನ್ನು", SUFFIXES_PATH).stem == "ಮರ"
    assert strip_kannada_suffixes("ಮನೆಯಿಂದ", SUFFIXES_PATH).stem == "ಮನೆ"
    assert strip_kannada_suffixes("ಶಾಲೆಯಲ್ಲಿ", SUFFIXES_PATH).stem == "ಶಾಲೆ"
    assert strip_kannada_suffixes("ಬೆಂಗಳೂರಿಗೆ", SUFFIXES_PATH).stem == "ಬೆಂಗಳೂರು"
    assert strip_kannada_suffixes("ಪುಸ್ತಕಗಳು", SUFFIXES_PATH).stem == "ಪುಸ್ತಕ"


def test_gold_stemmer_accuracy_and_size() -> None:
    res = evaluate_stemmer_gold(GOLD_PATH, SUFFIXES_PATH)
    assert res["total"] >= 100
    assert res["accuracy"] >= 0.70
    assert len(res["failure_modes"]) >= 3


def test_akshara_trie_and_type_reduction(tmp_path: Path) -> None:
    fm = {
        "ಮರ": 50,
        "ಮರವನ್ನು": 40,
        "ಮರಗಳು": 30,
        "ಮರದಿಂದ": 20,
        "ಮನೆ": 45,
        "ಮನೆಯಲ್ಲಿ": 25,
        "ಕನ್ನಡ": 80,
        "ಕನ್ನಡದ": 35,
    }
    trie = AksharaTrie()
    for w in fm:
        trie.insert(w)
    assert "ಮರವನ್ನು" in trie.prefix_words("ಮರ")

    fam = query_stem_family("ಮರವನ್ನು", fm, SUFFIXES_PATH)
    assert fam["resolved_stem"] == "ಮರ"
    assert fam["total_surface_forms"] >= 4

    red = compute_type_reduction_summary(fm, SUFFIXES_PATH, tmp_path / "morph")
    assert red["units"][1]["types"] < red["units"][0]["types"]

    m_model = train_morfessor_model(fm)
    m_stats = morfessor_vocab_stats(m_model, fm)
    assert m_stats["unique_morphs"] >= 1


def test_sentencepiece_bpe_and_unigram(tmp_path: Path) -> None:
    lines = (Path(__file__).parent / "fixtures" / "sample_corpus.txt").read_text(encoding="utf-8").splitlines()
    m_uni = train_and_eval_spm(lines[:240], lines[240:], tmp_path / "spm", model_type="unigram", vocab_size=400)
    m_bpe = train_and_eval_spm(lines[:240], lines[240:], tmp_path / "spm", model_type="bpe", vocab_size=400)
    assert m_uni["fertility"] >= 1.0
    assert m_bpe["fertility"] >= 1.0
    assert m_uni["avg_subword_aksharas"] >= 0.5
