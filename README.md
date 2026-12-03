# Kannada Corpus Observatory (`kobs`)

Academic NLP Phase 1 pipeline, analytics engine, report generator, and interactive web workbench (**Kannada Corpus Observatory**) for **Kannada (`kn`, ISO 639-1; Unicode block `U+0C80–U+0CFF`)**.

---

## Key Features & Linguistic Ground Rules

- **Unicode- & Akshara-Correct Kannada Processing:**
  - Normalizes all text to **Unicode NFC** (`src/kobs/text/unicode_utils.py`) and logs canonical NFD→NFC type collapses.
  - Uses `regex` (`(?V1)[\p{Script=Kannada}--\p{Nd}]` + ZWJ/ZWNJ) for Kannada word matching (`src/kobs/text/tokenize.py`), keeping Kannada digits (`U+0CE6–U+0CEF`) and Devanagari dandas (`U+0964/U+0965`) out of word tokens.
  - Measures word & sentence length in **3 metrics**: orthographic syllables (**aksharas**, `src/kobs/text/akshara.py`), Unicode grapheme clusters (`\X` / `Intl.Segmenter`), and codepoints—defaulting to aksharas in all charts.
- **Format Audit & Legacy Encoding Screen (`src/kobs/ingest/format_audit.py`):**
  - Audits raw files with `file`, `charset-normalizer`, BOM, CRLF/CR/LF, and NUL scans; converts to `UTF-8` with `LF` line endings (`iconv`/`dos2unix` equivalents logged in `docs/CLEANING_RULES.md`).
  - Detects and excludes legacy ASCII-encoded Kannada (Nudi/Baraha) documents (`data/raw/exclusions.jsonl`).
- **Toggleable Cleaning Pipeline (`S0–S9`) with Sub-3s TypeTable Recomputation:**
  - Single-pass Parquet `TypeTable` per domain (`src/kobs/store/typetable.py`) + S5→S6 prefix memoization and SHA-256 config hashing (`src/kobs/store/cache.py`).
  - Supports interactive stage toggles (`S0` raw → `S9` frequency filter), parameter sweeps, and A/B config diffs.
- **Statistical, Morphological & Segmentation Modules:**
  - Type-token metrics, MATTR (`w=1000`), Guiraud's $R$, Herdan's $C$, Yule's $K$, Shannon entropy, 20-seed size-matched TTR (`src/kobs/stats/`).
  - Vocabulary coverage (10%–99% + inverse queries), Zipf's Law (OLS + bootstrap, Clauset discrete MLE, Zipf-Mandelbrot), and multi-seed Heaps' Law ($V(n) = K n^\beta$).
  - Cross-domain comparison: JSD, Jaccard/UpSet overlaps, Spearman rank correlation, and Monroe et al. (2008) informative-Dirichlet log-odds.
  - Heuristic sandhi-aware suffix stripper (`ವ`/`ಯ` glides + lopa rules), Morfessor Baseline, and SentencePiece (`src/kobs/morph/`).
  - Four sentence segmenters (`naive`, `rules`, `Punkt`, `ML`) + stratified gold annotation & Cohen's $\kappa$ evaluation (`src/kobs/seg/`).

---

## Corpus Summary (Standard Preset `#a873566ded1639a9`)

| Domain | Source | Docs | Raw (`S0`) Tokens | Cleaned (`S9`) Tokens |
| :--- | :--- | ---: | ---: | ---: |
| `wiki` | Kannada Wikipedia (`knwiki`) | 35,954 | 19,510,007 | 14,913,502 |
| `lit` | Kannada Wikisource (Public Domain) | 14,788 | 8,293,135 | 8,207,577 |
| `web` | Sangraha (`verified/kan` doc sample) | 11,696 | 2,999,584 | 2,274,672 |
| `news` | Kannada News Portals (polite sample crawl) | 17 | 1,514 | 670 |
| **Combined** | **All Domains** | **62,455** | **30,804,240** | **25,396,421** |

- **Cleaned Vocabulary ($V$):** `1,098,484` distinct types (`TTR = 0.043253`, `434,687` hapax types = `39.57%`)
- **Coverage:** 50% of corpus tokens covered by `2,632` types; 95% by `295,796` types
- **Zipf & Heaps:** OLS $s = 0.8749$ ($R^2 = 0.99511$), Clauset MLE $s = 1.0469$; Heaps NLS $K = 3.1062, \beta = 0.81165$ ($R^2 = 0.9997$)
- **Word Length & Stemmer:** Mean word length `3.4996` aksharas (`SD = 1.4328`); heuristic stemmer achieves `80.83%` (`97/120`) on `data/annotations/stems_gold.jsonl`

---

## Quickstart (Windows / `uv`)

### 1. Environment Setup
```powershell
# From the project root:
uv venv --python 3.11
uv pip install -e ".[dev]"

cd web
npm install
```

### 2. Run the Observatory (Backend + Frontend)
Start the FastAPI backend (Terminal 1):
```powershell
.\.venv\Scripts\python.exe -m uvicorn kobs.api.main:app --host 127.0.0.1 --port 8000
```

Start the React + Vite frontend (Terminal 2):
```powershell
cd web
npm run dev -- --host 127.0.0.1 --port 5173
```

Open **http://127.0.0.1:5173/** in your browser.

---

## CLI Reference (`kobs`)

Run via `.\.venv\Scripts\kobs.exe <command>` (or `uv run --no-sync kobs <command>`):

- `kobs version` — Print package version
- `kobs akshara <word>` — Inspect akshara, grapheme, and codepoint segmentation for a Kannada word
- `kobs ingest [--all | --domain wiki] [--sample]` — Acquire corpora, run format audit, filter legacy ASCII, update `data/manifest.json`
- `kobs audit-file <raw_path> <out_path>` — Run `file` / `charset-normalizer` audit and normalize to UTF-8 + LF
- `kobs precompute [--domain wiki] [--force]` — Build Parquet TypeTables and precompute presets, stage ladders, and ablations
- `kobs sample-seg --count 420` — Seed stratified sentence-boundary candidates into `data/kobs.sqlite` and train Punkt
- `kobs report [--hash <cfg_hash>]` — Build `report/REPORT.md`, `REPORT.tex`, PNG/PDF figures, and CSV/LaTeX tables
- `kobs dev` — Start the FastAPI backend on `127.0.0.1:8000`

---

## Observatory Modules

- **M0 Audit:** Source cards, `file`/`iconv`/`dos2unix` before/after table, legacy ASCII exclusion log, `manifest.json` viewer
- **M1 Pipeline:** Toggleable `S0–S9` stepper with parameter popovers, presets, KPI deltas, stage waterfall, removed-tokens table, raw-vs-cleaned diff, A/B compare
- **M2 Coverage:** Interactive rank marker + inverse target lookup (`10%–99%`) and virtualized `>1M`-row frequency explorer with **Universal Word Card**
- **M3 Zipf/Heaps:** WebGL `scattergl` rank-frequency plot with live OLS/MLE/Zipf-Mandelbrot refit, sensitivity sweeps, and Heaps' Law growth band
- **M4 Compare:** Size-matched radar, JSD heatmap, disjoint UpSet overlaps, and Monroe Log-Odds diverging bar chart
- **M5 Morphology:** Akshara-aligned Root Explorer, type-reduction comparison, suffix frequencies, gold stemmer error browser, and akshara vs grapheme explainer
- **M6 Segment:** Parallel 4-segmenter comparison arena, **Annotation Mode** (`497` candidates in `data/kobs.sqlite`), Precision/Recall/F1, and Cohen's $\kappa$
- **M7 Lengths:** Word & sentence length distributions across aksharas, graphemes, and codepoints + Zipf's Law of Abbreviation scatter
- **M8 KWIC:** Concordance search (`plain` / `regex`, left/center/right sort) linked to the Universal Word Card drawer
- **M9 Script:** Document × Unicode-block heatmap, noise histogram, worst-docs preview, and code-mixing breakdown
- **M10 Notebook:** Pinned chart snapshots, Observation/Inference editor, assignment rubric checklist (steps 1–10), and one-click Report Bundle export
- **M11 Phase 2 & Export:** Phase-2 handoff shell *(pending completion of the M-I gold annotation gate)*

---

## 5-Minute Live Demo Script

1. **M0 Audit:** Verify all 4 domains pass `UTF-8` + `LF` format normalization and inspect the excluded legacy ASCII document log.
2. **M1 Pipeline:** Toggle stage `S6` (`script_filter`) off/on to watch KPI deltas update in real time, then click `S6` in the waterfall to inspect removed Latin/mixed tokens.
3. **M2 Coverage + Word Card:** Slide the coverage marker to `50%` (`2,632` types) and click `ಮತ್ತು` in the frequency table to open its akshara breakdown, per-domain relative frequency, neighbors, and KWIC lines.
4. **M3 Zipf/Heaps & M4 Compare:** Inspect Zipf OLS vs Clauset MLE vs Zipf-Mandelbrot fits, Heaps' $\beta \approx 0.81$, and cross-domain JSD / UpSet vocabulary overlaps.
5. **M5 Morphology & M6 Segment:** Query a stem in Root Explorer, inspect the `80.83%` gold stemmer breakdown, and switch to **M6 Annotation Mode** to mark sentence boundaries across `497` candidates.
6. **M10 Notebook:** Pin any chart observation, review the rubric checklist, and click **Export Report Bundle** to generate `report/REPORT.md`, `REPORT.tex`, and `figures_bundle.pdf`.

---

## Testing & Verification

```powershell
# Python lint, strict typing, and test suite (86 tests)
.\.venv\Scripts\ruff.exe check src tests
.\.venv\Scripts\mypy.exe src/kobs/text src/kobs/stats
.\.venv\Scripts\pytest.exe -q

# Frontend checks & build
cd web
npm run typecheck
npm run lint
npm test
npm run build

# End-to-end UI + screenshot suite (requires backend + frontend running)
npx playwright test --reporter=list
```

---

## Project Layout & Documentation

- `src/kobs/` — Core Python package (`text/`, `ingest/`, `store/`, `stats/`, `morph/`, `seg/`, `api/`, `report/`)
- `web/` — React 18 + Vite + TypeScript + Tailwind + Plotly frontend
- `config/` — `corpus.yaml`, `pipeline.yaml`, `suffixes_kn.txt`, `abbreviations_kn.txt`
- `data/` — Raw/interim corpora, Parquet TypeTables (`data/cache/typetables/`), `manifest.json`, `format_audit.json`, `kobs.sqlite`, `annotations/`
- `docs/` — [ARCHITECTURE.md](docs/ARCHITECTURE.md), [DECISIONS.md](docs/DECISIONS.md), [DATA_SOURCES.md](docs/DATA_SOURCES.md), [CLEANING_RULES.md](docs/CLEANING_RULES.md), [REPORT_TEMPLATE.md](docs/REPORT_TEMPLATE.md)
- `report/` — Auto-generated [REPORT.md](report/REPORT.md), `REPORT.tex`, `figures/`, and `tables/`
- `tests/` — Unit, Hypothesis property, API contract, report, morphology, segmentation, and fixture tests
