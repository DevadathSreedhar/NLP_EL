"""Unit tests for all 4 Kannada sentence segmenters, kappa, WindowDiff, and gold evaluation."""

from __future__ import annotations

from pathlib import Path

from kobs.seg import ml_seg, naive, punkt_seg, rules
from kobs.seg.eval import (
    compare_all_segmenters,
    compute_cohens_kappa,
    compute_windowdiff,
    evaluate_segmenters_on_db,
)
from kobs.store.db import AppDB

ABBR_PATH = Path(__file__).resolve().parents[1] / "config" / "abbreviations_kn.txt"


def test_rules_protects_abbreviations_initials_decimals_and_dates() -> None:
    text = (
        "ಡಾ. ರಾಜ್‌ಕುಮಾರ್ ಕನ್ನಡದ ಮೇರು ನಟರಾಗಿದ್ದರು. "
        "ಎಸ್. ಎಲ್. ಭೈರಪ್ಪ ಮತ್ತು ಪ್ರೊ. ಯು. ಆರ್. ಅನಂತಮೂರ್ತಿ ಪ್ರಸಿದ್ಧ ಸಾಹಿತಿಗಳು. "
        "ಇಂದು 12.05.2020 ರಂದು ತಾಪಮಾನ 3.5 ಡಿಗ್ರಿ ಇತ್ತು!"
    )
    naive_spans = naive.segment(text)
    rule_spans = rules.segment(text, abbreviations_path=ABBR_PATH)

    # Naive over-splits on ಡಾ., ಎಸ್., ಎಲ್., ಪ್ರೊ., ಯು., ಆರ್., 12.05., 3.5
    assert len(naive_spans) > len(rule_spans)
    # Rule-based must recover exactly 3 sentences!
    assert len(rule_spans) == 3


def test_punkt_and_ml_segmenters(tmp_path: Path) -> None:
    lines = (Path(__file__).parent / "fixtures" / "sample_corpus.txt").read_text(encoding="utf-8").splitlines()
    tok = punkt_seg.train_punkt_model(lines[:200], model_path=tmp_path / "punkt.pkl")
    spans = punkt_seg.segment("ಕನ್ನಡ ಭಾಷೆ ಸುಂದರವಾಗಿದೆ. ಇದು ಪ್ರಾಚೀನ ಭಾಷೆ.", tokenizer=tok)
    assert len(spans) == 2

    # Train ML boundary classifier on synthetic gold candidates
    ann_items = [
        {"text": "ಡಾ. ರಾಜ್ ಬಂದರು. ನಾನು ನೋಡಿದೆ.", "gold_offsets": [15]},
        {"text": "ಬೆಲೆ 3.5 ರೂಪಾಯಿ. ತೆಗೆದುಕೊಳ್ಳಿ.", "gold_offsets": [16]},
        {"text": "ಶ್ರೀ. ಕುವೆಂಪು ಕವಿ. ಅವರ ಕವನ ಚೆನ್ನಾಗಿದೆ.", "gold_offsets": [18]},
        {"text": "ದಿನಾಂಕ 12.05.2020 ರಂದು ಸಭೆ ಇದೆ. ಬನ್ನಿ.", "gold_offsets": [31]},
        {"text": "ಕನ್ನಡ ನಾಡು. ಕರ್ನಾಟಕ ರಾಜ್ಯ!", "gold_offsets": [11]},
    ] * 4
    clf = ml_seg.train_boundary_classifier(ann_items, abbr_path=ABBR_PATH, model_path=tmp_path / "ml.pkl")
    assert clf is not None
    ml_spans = ml_seg.segment("ಕನ್ನಡ ನಾಡು. ಕರ್ನಾಟಕ ರಾಜ್ಯ!", model=clf, abbr_path=ABBR_PATH)
    assert len(ml_spans) == 2


def test_kappa_windowdiff_and_db_evaluation(tmp_path: Path) -> None:
    cands = [
        {"candidate_id": "c1", "domain": "wiki", "doc_id": "d1", "terminator_type": "period", "difficulty": "abbreviation", "text": "ಡಾ. ಕುವೆಂಪು ಬಂದರು. ಎಲ್ಲರೂ ಸಂತೋಷಪಟ್ಟರು.", "candidate_offsets": [3, 19, 39]},
        {"candidate_id": "c2", "domain": "news", "doc_id": "d2", "terminator_type": "period", "difficulty": "standard", "text": "ಮಳೆ ಬಂತು. ಬೆಳೆ ಬೆಳೆಯಿತು.", "candidate_offsets": [9, 24]},
        {"candidate_id": "c3", "domain": "web", "doc_id": "d3", "terminator_type": "exclamation", "difficulty": "decimal_date", "text": "ಬೆಲೆ 3.5 ರೂ. ಆಗಿದೆ! ಇಂದು ಬನ್ನಿ.", "candidate_offsets": [7, 12, 19, 30]},
        {"candidate_id": "c4", "domain": "lit", "doc_id": "d4", "terminator_type": "period", "difficulty": "standard", "text": "ಕವಿ ಹಾಡು ಹಾಡಿದರು. ಜನರು ಕೇಳಿದರು.", "candidate_offsets": [17, 31]},
        {"candidate_id": "c5", "domain": "wiki", "doc_id": "d5", "terminator_type": "question", "difficulty": "standard", "text": "ನಿಮ್ಮ ಹೆಸರೇನು? ದಯವಿಟ್ಟು ಹೇಳಿ.", "candidate_offsets": [14, 29]},
    ]
    db = AppDB(tmp_path / "kobs.sqlite")
    db.upsert_seg_candidates(cands)
    for c in cands:
        g = [c["candidate_offsets"][-2]] if len(c["candidate_offsets"]) >= 2 else c["candidate_offsets"]
        db.save_seg_annotation(c["candidate_id"], "ann1", g, adjudicated=True)
        db.save_seg_annotation(c["candidate_id"], "ann2", g, adjudicated=False)

    kappa = compute_cohens_kappa(
        {c["candidate_id"]: {c["candidate_offsets"][-2]} for c in cands},
        {c["candidate_id"]: {c["candidate_offsets"][-2]} for c in cands},
        cands,
    )
    assert kappa["kappa"] == 1.0
    assert compute_windowdiff({10}, {10}, 40) == 0.0

    ev = evaluate_segmenters_on_db(db, ABBR_PATH, tmp_path / "seg_cache")
    assert ev["annotations_count"] == 5
    assert len(ev["metrics"]) == 4

    cmp_res = compare_all_segmenters("ಡಾ. ರಾಜ್ ಬಂದರು. ನಾನು ನೋಡಿದೆ.", ABBR_PATH, tmp_path / "seg_cache")
    assert cmp_res["disagreement"] is True
