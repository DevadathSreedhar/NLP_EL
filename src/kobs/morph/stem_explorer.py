"""Akshara-aligned stem trie, Root Explorer queries, and unit type-reduction curves."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from kobs.morph.morfessor_seg import morfessor_vocab_stats, train_morfessor_model
from kobs.morph.suffix_strip import load_suffix_rules, strip_kannada_suffixes
from kobs.stats.coverage import compute_coverage
from kobs.text.akshara import segment_aksharas


class _TrieNode:
    __slots__ = ("children", "words")

    def __init__(self) -> None:
        self.children: dict[str, _TrieNode] = {}
        self.words: list[str] = []


class AksharaTrie:
    """Prefix trie indexed by Kannada orthographic syllables (aksharas), never raw codepoints."""

    def __init__(self) -> None:
        self.root = _TrieNode()

    def insert(self, word: str) -> None:
        node = self.root
        for ak in segment_aksharas(word):
            child = node.children.get(ak)
            if child is None:
                child = _TrieNode()
                node.children[ak] = child
            node = child
        node.words.append(word)

    def prefix_words(self, prefix: str, limit: int = 300) -> list[str]:
        node = self.root
        for ak in segment_aksharas(prefix):
            child = node.children.get(ak)
            if child is None:
                return []
            node = child
        out: list[str] = []
        stack = [node]
        while stack and len(out) < limit:
            cur = stack.pop()
            out.extend(cur.words)
            stack.extend(cur.children.values())
        return out[:limit]


def query_stem_family(
    query: str,
    freq_map: dict[str, int],
    suffixes_path: Path,
    domain_freqs: dict[str, dict[str, int]] | None = None,
    limit: int = 120,
) -> dict[str, Any]:
    """Find all surface forms sharing the given stem or akshara prefix, grouped by suffix."""
    q = query.strip()
    if not q:
        return {"query": "", "total_surface_forms": 0, "total_tokens": 0, "by_suffix": [], "items": []}

    rules = load_suffix_rules(suffixes_path)
    q_stem = strip_kannada_suffixes(q, suffixes_path, _cached_rules=rules).stem

    trie = AksharaTrie()
    top_vocab = sorted(
        ((w, c) for w, c in freq_map.items() if c > 0 and not w.startswith("<")),
        key=lambda x: x[1],
        reverse=True,
    )[:80_000]
    for w, _ in top_vocab:
        trie.insert(w)

    candidates = set(trie.prefix_words(q_stem, limit=limit * 4))
    if q != q_stem:
        candidates.update(trie.prefix_words(q, limit=limit * 2))

    items: list[dict[str, Any]] = []
    suffix_counts: Counter[str] = Counter()
    total_toks = 0

    for w in candidates:
        res = strip_kannada_suffixes(w, suffixes_path, _cached_rules=rules)
        if res.stem != q_stem and not w.startswith(q):
            continue
        freq = freq_map.get(w, 0)
        total_toks += freq
        suf_key = " + ".join(res.suffixes) if res.suffixes else "(bare stem)"
        suffix_counts[suf_key] += freq
        dom_split = (
            {d: dfm.get(w, 0) for d, dfm in domain_freqs.items()} if domain_freqs else {}
        )
        items.append(
            {
                "word": w,
                "stem": res.stem,
                "suffix_chain": suf_key,
                "categories": res.categories,
                "freq": freq,
                "domain_split": dom_split,
            }
        )

    items.sort(key=lambda x: x["freq"], reverse=True)
    return {
        "query": q,
        "resolved_stem": q_stem,
        "total_surface_forms": len(items),
        "total_tokens": total_toks,
        "by_suffix": [{"suffix": s, "tokens": c} for s, c in suffix_counts.most_common(30)],
        "items": items[:limit],
    }


def compute_type_reduction_summary(
    freq_map: dict[str, int],
    suffixes_path: Path,
    morph_dir: Path,
    max_eval_types: int = 30_000,
) -> dict[str, Any]:
    """Compare type counts and coverage curves across word, stem, Morfessor, and SPM units."""
    items = sorted(
        ((w, c) for w, c in freq_map.items() if c > 0 and not w.startswith("<")),
        key=lambda x: x[1],
        reverse=True,
    )[:max_eval_types]
    if not items:
        return {"units": [], "coverage_curves": {}, "suffix_frequencies": []}

    rules = load_suffix_rules(suffixes_path)
    word_map = dict(items)
    stem_map: Counter[str] = Counter()
    suffix_freq: Counter[str] = Counter()

    for w, c in items:
        st = strip_kannada_suffixes(w, suffixes_path, _cached_rules=rules)
        stem_map[st.stem] += c
        for s in st.suffixes:
            suffix_freq[s] += c

    # Train or load cached Morfessor Baseline on top slice
    import morfessor as _morf

    morf_bin = morph_dir / "morfessor_baseline.bin"
    if morf_bin.exists():
        morf_model = _morf.MorfessorIO().read_binary_model_file(str(morf_bin))
    else:
        morf_model = train_morfessor_model(word_map, model_path=morf_bin, max_types=min(8_000, len(word_map)))
    morf_map: Counter[str] = Counter()
    for w, c in items[:8_000]:
        morphs, _ = morf_model.viterbi_segment(w)
        for m in morphs:
            morf_map[m] += c
    morf_stats = morfessor_vocab_stats(morf_model, word_map, max_eval_types=8_000)

    units = [
        {
            "unit": "Word (Surface)",
            "types": len(word_map),
            "reduction_pct": 0.0,
        },
        {
            "unit": "Heuristic Stem",
            "types": len(stem_map),
            "reduction_pct": round((1.0 - len(stem_map) / len(word_map)) * 100.0, 2),
        },
        {
            "unit": "Morfessor Morphs",
            "types": morf_stats["unique_morphs"],
            "reduction_pct": round((1.0 - morf_stats["unique_morphs"] / max(1, len(word_map))) * 100.0, 2),
        },
    ]

    # Add SPM entries if trained
    from kobs.morph.spm import get_spm_metrics

    spm_info = get_spm_metrics(morph_dir)
    for m in spm_info.get("all_models", []):
        units.append(
            {
                "unit": f"SPM {m['model_type'].upper()} {m['requested_vocab'] // 1000}k",
                "types": m["actual_vocab_size"],
                "reduction_pct": round((1.0 - m["actual_vocab_size"] / max(1, len(word_map))) * 100.0, 2),
                "fertility": m["fertility"],
                "oov_rate": m["oov_rate"],
                "avg_subword_aksharas": m["avg_subword_aksharas"],
            }
        )

    cov_word = compute_coverage(word_map, max_points=300)
    cov_stem = compute_coverage(dict(stem_map), max_points=300)
    cov_morf = compute_coverage(dict(morf_map), max_points=300)

    return {
        "units": units,
        "coverage_curves": {
            "word": [p.model_dump() for p in cov_word.curve],
            "stem": [p.model_dump() for p in cov_stem.curve],
            "morfessor": [p.model_dump() for p in cov_morf.curve],
        },
        "suffix_frequencies": [{"suffix": s, "tokens": c} for s, c in suffix_freq.most_common(40)],
    }
