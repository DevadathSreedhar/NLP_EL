# Report Template (`docs/REPORT_TEMPLATE.md`)

1. **Introduction & Kannada Language Background** (Kannada script `U+0C80–U+0CFF`, akshara orthography, agglutination, sandhi)
2. **Corpus Acquisition & Format Audit** (`file`, `iconv`, `dos2unix`, manifest, legacy-encoding exclusions)
3. **Methodology: Toggleable Cleaning Pipeline & Type-Level Architecture**
4. **Type-Token & Lexical Diversity Analysis** (N, V, TTR, MATTR, size-matched comparisons)
5. **Vocabulary Coverage Analysis** (10%–99% targets, raw vs cleaned)
6. **Iterative Cleaning Impact** (S0–S9 waterfall, removed-token audits, NFC collapses, ZWJ/ZWNJ policy)
7. **Zipf's Law & Heaps' Law** (OLS, Clauset MLE, Zipf-Mandelbrot, r_min/r_max sensitivity, Heaps growth rate)
8. **Cross-Domain Comparison** (JSD, overlap, Monroe log-odds, domain feature vectors)
9. **Morphology Lens** (heuristic sandhi-aware suffix stripping, gold accuracy, Morfessor, SentencePiece fertility/OOV)
10. **Sentence Segmentation Evaluation** (Naive, Rules, Punkt, ML; >=400-item gold set, kappa, error taxonomy)
11. **Word & Sentence Length Distributions** (aksharas vs graphemes vs codepoints, log-normal KS, abbreviation law)
12. **Limitations & Phase-2 Readiness**
