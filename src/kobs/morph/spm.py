"""SentencePiece (BPE and Unigram) training and evaluation (fertility, OOV, subword aksharas)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import orjson
import sentencepiece as spm

from kobs.text.akshara import count_aksharas

SPM_VOCAB_SIZES: tuple[int, ...] = (4000, 8000, 16000, 32000)


def train_and_eval_spm(
    train_lines: list[str],
    eval_lines: list[str],
    out_dir: Path,
    model_type: Literal["bpe", "unigram"] = "unigram",
    vocab_size: int = 8000,
) -> dict[str, Any]:
    """Train a SentencePiece model and evaluate fertility, OOV rate, and avg subword aksharas."""
    out_dir.mkdir(parents=True, exist_ok=True)
    train_txt = out_dir / f"spm_train_{model_type}_{vocab_size}.txt"
    train_txt.write_text("\n".join(train_lines) + "\n", encoding="utf-8", newline="\n")

    # Estimate max feasible vocab on small test corpora so SentencePiece never errors out
    uniq_words = {w for ln in train_lines for w in ln.split() if w}
    uniq_chars = {ch for ln in train_lines for ch in ln if not ch.isspace()}
    eff_vocab = min(vocab_size, max(len(uniq_chars) + 20, len(uniq_words) + len(uniq_chars)))
    if len(uniq_words) > 2000:
        eff_vocab = vocab_size

    prefix = out_dir / f"spm_{model_type}_{vocab_size}"
    spm.SentencePieceTrainer.Train(
        input=str(train_txt),
        model_prefix=str(prefix),
        vocab_size=max(32, eff_vocab),
        model_type=model_type,
        character_coverage=0.9995,
        unk_id=0,
        bos_id=1,
        eos_id=2,
        pad_id=3,
        hard_vocab_limit=False,
    )

    sp = spm.SentencePieceProcessor()
    sp.Load(f"{prefix}.model")

    eval_words = [w for ln in eval_lines for w in ln.split() if w]
    total_words = len(eval_words)
    total_pieces = 0
    unk_count = 0
    piece_aksharas: list[int] = []

    for w in eval_words:
        ids = sp.EncodeAsIds(w)
        pieces = sp.EncodeAsPieces(w)
        total_pieces += len(pieces)
        unk_count += sum(1 for pid in ids if pid == 0)
        for pc in pieces:
            clean_pc = pc.lstrip("▁")
            if clean_pc:
                piece_aksharas.append(count_aksharas(clean_pc, kannada_only=True) or 1)

    metrics = {
        "model_type": model_type,
        "requested_vocab": vocab_size,
        "actual_vocab_size": sp.GetPieceSize(),
        "model_path": f"{prefix}.model",
        "eval_words": total_words,
        "total_subwords": total_pieces,
        "fertility": round(total_pieces / total_words, 4) if total_words else 0.0,
        "oov_rate": round(unk_count / max(1, total_pieces), 6),
        "avg_subword_aksharas": round(sum(piece_aksharas) / len(piece_aksharas), 4)
        if piece_aksharas
        else 0.0,
    }
    (out_dir / f"spm_{model_type}_{vocab_size}_metrics.json").write_bytes(orjson.dumps(metrics))
    return metrics


def get_spm_metrics(morph_dir: Path, vocab_size: int = 8000) -> dict[str, Any]:
    """Load precomputed SPM BPE & Unigram metrics for ``vocab_size`` (or all sizes)."""
    results: list[dict[str, Any]] = []
    for mt in ("bpe", "unigram"):
        for vs in SPM_VOCAB_SIZES:
            p = morph_dir / f"spm_{mt}_{vs}_metrics.json"
            if p.exists():
                results.append(orjson.loads(p.read_bytes()))
    selected = [r for r in results if r.get("requested_vocab") == vocab_size]
    return {
        "vocab_size": vocab_size,
        "selected": selected,
        "all_models": results,
    }
