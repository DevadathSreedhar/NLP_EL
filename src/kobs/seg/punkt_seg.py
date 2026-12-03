"""NLTK Punkt sentence segmenter trained on Kannada corpus with Kannada-aware tokenization."""

from __future__ import annotations

import pickle
from pathlib import Path

from nltk.tokenize.punkt import PunktLanguageVars, PunktSentenceTokenizer, PunktTrainer


class KannadaLangVars(PunktLanguageVars):
    """Punkt language variables adding Kannada danda/double-danda terminators."""

    sent_end_chars = (".", "?", "!", "\u0964", "\u0965")


def train_punkt_model(
    train_texts: list[str],
    model_path: Path | None = None,
) -> PunktSentenceTokenizer:
    """Train NLTK Punkt unsupervised on a corpus slice."""
    trainer = PunktTrainer(lang_vars=KannadaLangVars())
    joined = "\n\n".join(t for t in train_texts if t.strip())
    if joined:
        trainer.train(joined, finalize=True, verbose=False)
    tok = PunktSentenceTokenizer(trainer.get_params(), lang_vars=KannadaLangVars())
    if model_path is not None:
        model_path.parent.mkdir(parents=True, exist_ok=True)
        model_path.write_bytes(pickle.dumps(tok))
    return tok


def load_or_train_punkt(model_path: Path, train_texts: list[str] | None = None) -> PunktSentenceTokenizer:
    if model_path.exists():
        return pickle.loads(model_path.read_bytes())  # type: ignore[no-any-return]
    return train_punkt_model(train_texts or [], model_path=model_path if train_texts else None)


def segment(text: str, tokenizer: PunktSentenceTokenizer | None = None) -> list[tuple[int, int]]:
    """Segment ``text`` using trained Punkt tokenizer into (start, end) spans."""
    if not text or not text.strip():
        return []
    tok = tokenizer or PunktSentenceTokenizer(lang_vars=KannadaLangVars())
    spans: list[tuple[int, int]] = []
    for s, e in tok.span_tokenize(text):
        sub = text[s:e]
        if sub.strip():
            l_ws = len(sub) - len(sub.lstrip())
            r_ws = len(sub) - len(sub.rstrip())
            spans.append((s + l_ws, e - r_ws))
    return spans
