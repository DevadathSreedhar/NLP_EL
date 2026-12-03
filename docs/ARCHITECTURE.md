# Architecture & Performance Benchmarks (`docs/ARCHITECTURE.md`)

## Type-Level Pre-Aggregation Architecture
1. Raw domain documents (format-normalized UTF-8, LF) are tokenized once via whitespace splitting into per-domain **Parquet `TypeTable`** files:
   `(raw_token: str, count_all: int64, count_dedup: int64, count_filtered: int64, count_dedup_filtered: int64, n_docs: int64)`.
2. Token-level pipeline stages (`S1`–`S6`) execute only on distinct `raw_token` strings (memoized per canonical config prefix) and aggregate via `count_col * multiplicity`.
3. Document/line-level stages (`S7` dedup, `S8` short/noise filter) select among the 4 precomputed count columns.
4. Cumulative stage ladders, leave-one-out ablations, and preset configs are precomputed to disk; ad-hoc toggles are cached by `sha256(canonical_json(config) + corpus_version)`.

## Benchmarks
- **Full-Corpus Scale (Standard Preset `#a873566ded1639a9`):**
  - `wiki`: `35,954` docs · `19,510,007` raw S0 tokens -> `14,913,502` cleaned S9 tokens
  - `lit`: `14,788` docs · `8,293,135` raw S0 tokens -> `8,207,577` cleaned S9 tokens
  - `web` (Sangraha `verified/kan`): `11,696` docs · `2,999,584` raw S0 tokens -> `2,274,672` cleaned S9 tokens (`1` legacy ASCII doc excluded)
  - `news` (sample crawl): `17` docs · `1,514` raw S0 tokens -> `670` cleaned S9 tokens
  - **Combined Cleaned Corpus:** `25,396,421` tokens, `1,098,484` distinct types (`TTR = 0.043253`, `434,687` hapax = `39.57%`)
- **Precomputed Artifacts (`kobs precompute`):** 4 Parquet TypeTables + 22 preset/ladder/ablation configs cached in `data/cache/configs/`.
- **Interactive Latencies (Live FastAPI Server on 25.4M-token corpus):**
  - Cached `/compare`, `/heaps`, `/zipf`: `0.005s - 0.03s`
  - Uncached `/morph/reduction`: `~9.0s` (`~0.01s` cached); gold stemmer accuracy (`stems_gold.jsonl`, 120 pairs): `80.83%` (`97/120`)
  - Full Playwright E2E walkthrough (`M1 -> M0 -> M2 -> WordCard -> M3 -> M4 -> M5 -> M6 -> Pin -> M10 -> Export Report Bundle`): `48.9s` (`0` console/page errors)
