# Kannada Corpus Observatory — Phase 1 NLP Report

- **Generated:** 2026-12-03T19:15:47.759536+00:00
- **Active Pipeline Config Hash:** `a873566ded1639a9`
- **Domains:** lit, news, web, wiki

## 1. Introduction & Kannada Language Background
Kannada (`kn`, ISO 639-1; Unicode block `U+0C80-U+0CFF`) is an agglutinative Dravidian language written in an alphasyllabic abugida where consonant clusters (`virama U+0CCD`) form conjunct aksharas and morphological affixation frequently inserts sandhi glides (`ವ`/`ಯ`).

## 2. Corpus Collection & Format Audit
Raw sources were audited via `file`, `charset-normalizer`, BOM, and line-ending scans, normalized to UTF-8 LF (`iconv`/`dos2unix`), and screened for legacy Nudi/Baraha ASCII encodings.

## 3. Type-Token & Coverage Results
- **Cleaned Corpus Tokens (N):** 25,396,421
- **Cleaned Vocabulary Types (V):** 1,098,484
- **Type-Token Ratio (TTR):** 0.043253
- **Hapax Legomena:** 434,687 (39.57%)

### Observation & Inference Prompt (Step 3-4)
> **DRAFT: replace with team's analysis.** Note that 50% of all corpus tokens are covered by just 2,632 types, whereas 95% coverage requires 295,796 types. Explain why Kannada agglutinative inflections lengthen the vocabulary tail compared to analytic languages.

## 4. Iterative Cleaning Pipeline Impact
On `lit`, tokens changed from 8,293,135 (S0) to 8,207,577 (S9), while hapax types moved from 983,753 to 712,626.

### Observation & Inference Prompt (Step 5)
> **DRAFT: replace with team's analysis.** Inspect why S4/S6/S7 shifted hapax counts and type-token ratio; which noise sources dominated raw web vs literary vs Wikipedia text?

## 5. Zipf's Law & Heaps' Law
- **Zipf OLS s:** 0.8749 (R²=0.99511, window [10, 10000])
- **Clauset Discrete MLE:** alpha=1.9552, implied s=1.0469 (x_min=151)
- **Zipf-Mandelbrot:** C=1360337.68, q=16.0289, s=0.9015
- **Heaps' Law:** K=3.1062, beta=0.81165 (R²=0.9997), terminal dV/dn=0.254996

## 6. Word Length Analysis (Aksharas)
- **Mean word length (aksharas):** 3.4996 (SD=1.4328, median=3.0, lognormal KS p=0.0)

## 7. Team Lab Notebook Entries
### [M6] Playwright E2E Observation (`#a873566ded1639a9`)
- **Observation:** S6 script filter removes Latin/mixed noise tokens cleanly.
- **Inference:** Web domain contains higher code-mixing than literary Wikisource.

