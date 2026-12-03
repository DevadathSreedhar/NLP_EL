"""Stratified candidate sampler, 4-segmenter comparison, Cohen's kappa, WindowDiff, and P/R/F1 eval."""

from __future__ import annotations

import pickle
import random
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import orjson
import regex

from kobs.seg import ml_seg, naive, punkt_seg, rules
from kobs.store.db import AppDB

_CAND_POS_RE = regex.compile(r"(?:\.{3}|\u2026|[.?!\u0964\u0965]+)(?:[\"\'\u201d\u2019\u00bb\)\]]*)")
_HARD_ABBR_RE = regex.compile(r"(?:ಡಾ\.|ಶ್ರೀ\.|ಪ್ರೊ\.|ಉದಾ\.|ಸಂ\.|ಪು\.|ಎಂ\.ಎ\.|ವಿ\.ವಿ\.)")
_HARD_INITIAL_RE = regex.compile(r"(?:^|\s)(?:[A-Za-z]|[\u0c85-\u0cb9][\u0cbe-\u0ccd]?)\.\s+(?:[A-Za-z]|[\u0c85-\u0cb9][\u0cbe-\u0ccd]?)\.")
_HARD_DEC_DATE_RE = regex.compile(r"(?:\d|[\u0ce6-\u0cef])\.(?:\d|[\u0ce6-\u0cef])")
_HARD_QUOTE_RE = regex.compile(r"[\"\'\u201c\u201d\u2018\u2019\u00ab\u00bb]")


def _classify_window(window: str) -> tuple[str, str]:
    if _HARD_INITIAL_RE.search(window):
        diff = "initials"
    elif _HARD_ABBR_RE.search(window):
        diff = "abbreviation"
    elif _HARD_DEC_DATE_RE.search(window):
        diff = "decimal_date"
    elif _HARD_QUOTE_RE.search(window):
        diff = "quoted_speech"
    else:
        diff = "standard"

    if "?" in window:
        term = "question"
    elif "!" in window:
        term = "exclamation"
    elif "\u0964" in window or "\u0965" in window:
        term = "danda"
    elif "..." in window or "\u2026" in window:
        term = "ellipsis"
    elif "." in window:
        term = "period"
    else:
        term = "no_punct"
    return term, diff


def sample_stratified_candidates(
    interim_dir: Path,
    db: AppDB,
    target_count: int = 420,
    seed: int = 42,
) -> int:
    """Sample >=400 candidate windows stratified across domains, terminators, and hard cases."""
    rng = random.Random(seed)
    domains = sorted(p.name for p in interim_dir.iterdir() if p.is_dir() and (p / "docs.jsonl").exists())
    if not domains:
        return 0

    pool_by_bucket: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for dom in domains:
        jsonl = interim_dir / dom / "docs.jsonl"
        with jsonl.open("rb") as fh:
            for d_idx, line in enumerate(fh):
                if d_idx >= 800:
                    break
                if not line.strip():
                    continue
                rec = orjson.loads(line)
                text = str(rec.get("text", "")).strip()
                doc_id = str(rec.get("doc_id", f"{dom}_{d_idx}"))
                if len(text) < 80:
                    continue
                # Extract up to 3 windows of ~280 chars per doc
                for start in range(0, min(len(text) - 80, 900), 300):
                    win = text[start : start + 300].strip()
                    if len(win) < 60:
                        continue
                    term, diff = _classify_window(win)
                    cands = [m.end() for m in _CAND_POS_RE.finditer(win)]
                    for nl_m in regex.finditer(r"\n", win):
                        cands.append(nl_m.start())
                    cands = sorted(set(cands))
                    if not cands:
                        continue
                    pool_by_bucket.setdefault((dom, diff), []).append(
                        {
                            "candidate_id": f"{dom}_{doc_id}_{start}",
                            "domain": dom,
                            "doc_id": doc_id,
                            "terminator_type": term,
                            "difficulty": diff,
                            "text": win,
                            "candidate_offsets": cands,
                        }
                    )

    chosen: list[dict[str, Any]] = []
    # Oversample hard cases (abbreviation, initials, decimal_date, quoted_speech)
    hard_diffs = ("initials", "abbreviation", "decimal_date", "quoted_speech", "standard")
    per_bucket = max(12, target_count // max(1, len(domains) * len(hard_diffs)))

    for dom in domains:
        for diff in hard_diffs:
            bucket = pool_by_bucket.get((dom, diff), [])
            rng.shuffle(bucket)
            take = bucket[: per_bucket * (2 if diff != "standard" else 1)]
            chosen.extend(take)

    # Top up from remaining pool to reach target_count
    chosen_ids = {c["candidate_id"] for c in chosen}
    rem = [c for lst in pool_by_bucket.values() for c in lst if c["candidate_id"] not in chosen_ids]
    rng.shuffle(rem)
    if len(chosen) < target_count:
        chosen.extend(rem[: target_count - len(chosen)])

    chosen = chosen[: max(target_count, len(chosen))]
    db.upsert_seg_candidates(chosen)
    return len(chosen)


def _spans_to_sentences(text: str, spans: list[tuple[int, int]]) -> list[dict[str, Any]]:
    return [{"start": s, "end": e, "text": text[s:e]} for s, e in spans]


def compare_all_segmenters(
    text: str,
    abbr_path: Path | None,
    seg_cache_dir: Path,
) -> dict[str, Any]:
    """Run all 4 segmenters on ``text`` and detect boundary disagreements."""
    punkt_path = seg_cache_dir / "punkt.pkl"
    punkt_tok = punkt_seg.load_or_train_punkt(punkt_path) if punkt_path.exists() else None

    ml_path = seg_cache_dir / "ml_clf.pkl"
    ml_clf = pickle.loads(ml_path.read_bytes()) if ml_path.exists() else None

    res_spans = {
        "naive": naive.segment(text),
        "rules": rules.segment(text, abbreviations_path=abbr_path),
        "punkt": punkt_seg.segment(text, tokenizer=punkt_tok),
        "ml": ml_seg.segment(text, model=ml_clf, abbr_path=abbr_path),
    }

    end_sets = {name: {e for _, e in spans[:-1]} for name, spans in res_spans.items()}
    disagreement = len({frozenset(s) for s in end_sets.values()}) > 1

    return {
        "text": text,
        "disagreement": disagreement,
        "segmenters": {
            name: {
                "sentences": _spans_to_sentences(text, spans),
                "boundaries": sorted(end_sets[name]),
            }
            for name, spans in res_spans.items()
        },
    }


def compute_windowdiff(
    ref_bounds: set[int],
    hyp_bounds: set[int],
    text_len: int,
    k: int | None = None,
) -> float:
    """Pevzner & Hearst (2002) WindowDiff adapted to character boundary positions."""
    if text_len <= 4:
        return 0.0
    n_sents = max(1, len(ref_bounds) + 1)
    win = k if k is not None else max(4, text_len // (2 * n_sents))
    if win >= text_len:
        win = max(2, text_len // 2)

    ref_sorted = sorted(ref_bounds)
    hyp_sorted = sorted(hyp_bounds)
    diffs = 0
    steps = max(1, text_len - win)
    for start in range(0, steps, max(1, win // 4)):
        end = start + win
        rc = sum(1 for b in ref_sorted if start < b <= end)
        hc = sum(1 for b in hyp_sorted if start < b <= end)
        if rc != hc:
            diffs += 1
    total_wins = len(range(0, steps, max(1, win // 4)))
    return round(diffs / max(1, total_wins), 4)


def compute_cohens_kappa(
    anns_a: dict[str, set[int]],
    anns_b: dict[str, set[int]],
    candidates: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute Cohen's kappa across candidate boundary slots annotated by both annotators."""
    n11 = n10 = n01 = n00 = 0
    disagreements: list[dict[str, Any]] = []

    for c in candidates:
        cid = c["candidate_id"]
        if cid not in anns_a or cid not in anns_b:
            continue
        ga = anns_a[cid]
        gb = anns_b[cid]
        slots = sorted(set(c["candidate_offsets"]) | ga | gb)
        diff_slots = []
        for pos in slots:
            pa = any(abs(pos - x) <= 1 for x in ga)
            pb = any(abs(pos - x) <= 1 for x in gb)
            if pa and pb:
                n11 += 1
            elif pa and not pb:
                n10 += 1
                diff_slots.append(pos)
            elif not pa and pb:
                n01 += 1
                diff_slots.append(pos)
            else:
                n00 += 1
        if diff_slots:
            disagreements.append(
                {
                    "candidate_id": cid,
                    "text": c["text"],
                    "annotator_a": sorted(ga),
                    "annotator_b": sorted(gb),
                    "diff_positions": diff_slots,
                }
            )

    total = n11 + n10 + n01 + n00
    if total == 0:
        return {"kappa": None, "paired_items": 0, "agreement_pct": 0.0, "disagreements": []}

    po = (n11 + n00) / total
    pe = (((n11 + n10) * (n11 + n01)) + ((n01 + n00) * (n10 + n00))) / (total * total)
    kappa = ((po - pe) / (1.0 - pe)) if (1.0 - pe) > 1e-9 else 1.0
    return {
        "kappa": round(kappa, 4),
        "paired_items": sum(1 for c in candidates if c["candidate_id"] in anns_a and c["candidate_id"] in anns_b),
        "agreement_pct": round(po * 100.0, 2),
        "disagreements": disagreements[:50],
    }


def _match_bounds(gold: set[int], pred: set[int], tol: int = 1) -> tuple[int, int, int]:
    tp = 0
    matched_p: set[int] = set()
    for g in gold:
        hit = next((p for p in pred if p not in matched_p and abs(p - g) <= tol), None)
        if hit is not None:
            tp += 1
            matched_p.add(hit)
    fp = len(pred) - len(matched_p)
    fn = len(gold) - tp
    return tp, fp, fn


def _prf(tp: int, fp: int, fn: int) -> dict[str, float]:
    p = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    r = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * p * r / (p + r)) if (p + r) > 0 else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4)}


def evaluate_segmenters_on_db(
    db: AppDB,
    abbr_path: Path | None,
    seg_cache_dir: Path,
    annotator: str | None = None,
    adjudicated: bool = True,
) -> dict[str, Any]:
    """Evaluate all 4 segmenters against gold annotations with CIs, WindowDiff, and error taxonomy."""
    candidates = db.list_seg_candidates(limit=2000)
    cand_map = {c["candidate_id"]: c for c in candidates}

    all_anns = db.list_seg_annotations()
    anns_by_user: dict[str, dict[str, set[int]]] = {}
    adjudicated_map: dict[str, set[int]] = {}
    for a in all_anns:
        anns_by_user.setdefault(a["annotator"], {})[a["candidate_id"]] = set(a["gold_offsets"])
        if a["adjudicated"]:
            adjudicated_map[a["candidate_id"]] = set(a["gold_offsets"])

    # Choose gold set
    if adjudicated and adjudicated_map:
        gold_map = adjudicated_map
    elif annotator and annotator in anns_by_user:
        gold_map = anns_by_user[annotator]
    elif adjudicated_map:
        gold_map = adjudicated_map
    elif anns_by_user:
        first_ann = sorted(anns_by_user.keys())[0]
        gold_map = anns_by_user[first_ann]
    else:
        gold_map = {}

    users = sorted(anns_by_user.keys())
    kappa_info = (
        compute_cohens_kappa(anns_by_user[users[0]], anns_by_user[users[1]], candidates)
        if len(users) >= 2
        else {"kappa": None, "paired_items": 0, "agreement_pct": 0.0, "disagreements": []}
    )

    if not gold_map:
        return {
            "annotations_count": 0,
            "candidates_total": len(candidates),
            "kappa": kappa_info,
            "metrics": [],
            "error_taxonomy": [],
        }

    punkt_path = seg_cache_dir / "punkt.pkl"
    punkt_tok = punkt_seg.load_or_train_punkt(punkt_path) if punkt_path.exists() else None
    ml_path = seg_cache_dir / "ml_clf.pkl"
    ml_clf = pickle.loads(ml_path.read_bytes()) if ml_path.exists() else None

    eval_items = [(cand_map[cid], gset) for cid, gset in gold_map.items() if cid in cand_map]
    seg_names = ("naive", "rules", "punkt", "ml")
    metrics_out: list[dict[str, Any]] = []
    error_taxonomy: list[dict[str, Any]] = []

    rng = np.random.default_rng(42)

    for sname in seg_names:
        per_item_scores: list[tuple[int, int, int, float]] = []
        by_domain: dict[str, list[int]] = {}
        by_diff: dict[str, list[int]] = {}
        err_counts: Counter[str] = Counter()

        for cand, gold_set in eval_items:
            text = cand["text"]
            if sname == "naive":
                spans = naive.segment(text)
            elif sname == "rules":
                spans = rules.segment(text, abbreviations_path=abbr_path)
            elif sname == "punkt":
                spans = punkt_seg.segment(text, tokenizer=punkt_tok)
            else:
                spans = ml_seg.segment(text, model=ml_clf, abbr_path=abbr_path)

            pred_set = {e for _, e in spans[:-1]} if len(spans) > 1 else set()
            tp, fp, fn = _match_bounds(gold_set, pred_set)
            wd = compute_windowdiff(gold_set, pred_set, len(text))
            per_item_scores.append((tp, fp, fn, wd))

            db_b = by_domain.setdefault(cand["domain"], [0, 0, 0])
            db_b[0] += tp
            db_b[1] += fp
            db_b[2] += fn

            df_b = by_diff.setdefault(cand["difficulty"], [0, 0, 0])
            df_b[0] += tp
            df_b[1] += fp
            df_b[2] += fn

            if fp > 0:
                err_counts[f"false_split_{cand['difficulty']}"] += fp
            if fn > 0:
                err_counts[f"missed_{cand['terminator_type']}"] += fn

        tot_tp = sum(x[0] for x in per_item_scores)
        tot_fp = sum(x[1] for x in per_item_scores)
        tot_fn = sum(x[2] for x in per_item_scores)
        mean_wd = sum(x[3] for x in per_item_scores) / max(1, len(per_item_scores))
        overall = _prf(tot_tp, tot_fp, tot_fn)

        # Bootstrap 95% CI on F1
        f1_boots: list[float] = []
        n_ev = len(per_item_scores)
        if n_ev >= 5:
            for _ in range(200):
                idxs = rng.integers(0, n_ev, size=n_ev)
                btp = sum(per_item_scores[int(i)][0] for i in idxs)
                bfp = sum(per_item_scores[int(i)][1] for i in idxs)
                bfn = sum(per_item_scores[int(i)][2] for i in idxs)
                f1_boots.append(_prf(btp, bfp, bfn)["f1"])
            ci_lo = round(float(np.percentile(f1_boots, 2.5)), 4)
            ci_hi = round(float(np.percentile(f1_boots, 97.5)), 4)
        else:
            ci_lo = ci_hi = overall["f1"]

        metrics_out.append(
            {
                "segmenter": sname,
                **overall,
                "f1_ci_low": ci_lo,
                "f1_ci_high": ci_hi,
                "windowdiff": round(mean_wd, 4),
                "by_domain": {d: _prf(*vals) for d, vals in by_domain.items()},
                "by_difficulty": {df: _prf(*vals) for df, vals in by_diff.items()},
            }
        )
        for etype, ecnt in err_counts.most_common(10):
            error_taxonomy.append({"segmenter": sname, "error_type": etype, "count": ecnt})

    return {
        "annotations_count": len(eval_items),
        "candidates_total": len(candidates),
        "kappa": kappa_info,
        "metrics": metrics_out,
        "error_taxonomy": error_taxonomy,
    }


def export_seg_gold_jsonl(db: AppDB, out_path: Path) -> int:
    """Export gold/adjudicated segmentation annotations to data/annotations/seg_gold.jsonl."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cands = {c["candidate_id"]: c for c in db.list_seg_candidates(limit=5000)}
    anns = db.list_seg_annotations()
    by_cid: dict[str, dict[str, Any]] = {}
    for a in anns:
        cid = a["candidate_id"]
        if cid not in cands:
            continue
        if cid not in by_cid or a["adjudicated"]:
            by_cid[cid] = {**cands[cid], "gold_offsets": a["gold_offsets"], "adjudicated": a["adjudicated"]}

    with out_path.open("wb") as fh:
        for row in by_cid.values():
            fh.write(orjson.dumps(row) + b"\n")
    return len(by_cid)
