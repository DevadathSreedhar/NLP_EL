# Design Decisions & Deviations Log (`docs/DECISIONS.md`)

All dataset substitutions, environment adaptations, and architectural decisions are recorded here with timestamps and rationale.

## D-001: Python Runtime Pinned to 3.11.15 via `uv`
- **Context:** Host system has Python 3.14.2 alongside `uv`-managed CPython 3.11.15.
- **Decision:** Pin `.venv` to Python 3.11.15 (`requires-python = ">=3.11,<3.14"`) so prebuilt wheels exist for `polars`, `duckdb`, `sentencepiece`, `morfessor`, `scipy`, and `numpy`.

## D-002: Windows Audit Utilities (`file`, `iconv`, `dos2unix`)
- **Context:** Running on Windows 11.
- **Decision:** `format_audit.py` invokes `C:\Program Files\Git\usr\bin\file.exe`, `C:\mingw64\bin\iconv.exe`, and `C:\mingw64\bin\dos2unix.exe` when available on PATH or standard install locations, with a pure-Python (`charset-normalizer` + explicit UTF-8/LF conversion) mirror recorded alongside the exact equivalent shell command in `docs/CLEANING_RULES.md`.

## D-003: Corpus Mirroring & User-Agent Policy
- **Context:** Direct TLS connections to `huggingface.co` timed out in this network environment, and `dumps.wikimedia.org` returns HTTP 403 unless the `User-Agent` includes a contact identifier (`mailto:`).
- **Decision:**
  - Use `https://datasets-server.huggingface.co` for `--sample` slicing and `https://hf-mirror.com/api/datasets/...` for full Parquet shard retrieval of `ai4bharat/sangraha` (`verified/kan`, replacing IndicCorp v1 where direct HF access times out), with `https://data.statmt.org/cc-100/kn.txt.xz` as an additional verified fallback.
  - Include a descriptive `User-Agent` with contact info (`KannadaCorpusObservatory/0.1 (Academic NLP Research; mailto:kobs-nlp@example.org)`) for Wikimedia dumps and polite news crawling.

## D-004: IPv4 HTTPTransport Pinning
- **Context:** On Windows dual-stack DNS, `httpx` attempts IPv6 AAAA connections before falling back to IPv4, causing 20–47s delays or timeouts per host.
- **Decision:** Use `httpx.HTTPTransport(local_address="0.0.0.0", retries=2)` in `src/kobs/ingest/http_utils.py` across all ingestion clients, reducing single-request latency from ~47s to ~0.5s.

## D-005: Domain Distribution & Polite News Crawl Scope
- **Context:** Polite `robots.txt`-compliant crawling (`1-2s` delay per request) makes a ~3M-token news scrape take multiple hours, whereas Kannada Wikipedia (`19.51M` raw / `14.91M` cleaned), Kannada Wikisource (`8.29M` raw / `8.21M` cleaned), and Sangraha `verified/kan` (`3.00M` raw / `2.27M` cleaned) reached **30.80M raw / 25.40M cleaned tokens** total (already well above the 5–10M cleaned token target).
- **Decision:** Keep the `17`-document (`1,514` raw / `670` cleaned tokens) `news` crawl verified in `data/manifest.json` so domain contrast and pipeline behavior stay inspectable, and log this imbalance transparently rather than blocking interactive verification. Longer `news` crawling can run in the background without blocking M6 gold annotation.

## D-006: TypeTable Pre-Aggregation & Windows API Responsiveness
- **Context:** Running akshara syllable segmentation, Morfessor training, and uncached stage waterfalls on 1.1M–1.8M distinct types synchronously inside FastAPI HTTP handlers caused interactive timeouts (>60s) on first-hit analytics and report generation.
- **Decision:**
  - Replace `sse_starlette` with FastAPI native `StreamingResponse` for clean `text/event-stream` job updates.
  - Add S5->S6 prefix memoization, lazy `include_stage_reports=True` backfill in `TypeTablePipelineEngine`, thread-safe `RLock` in `ConfigCache`, shared warm `AppContext` in `build_report_bundle`, cached Morfessor binary (`morfessor_baseline.bin` on top-8k types), and frequency-ordered caps (`120k` words for akshara length stats, `80k` for abbreviation law).
  - Documented JS vs Python segmentation difference: UI uses `Intl.Segmenter('kn', { granularity: 'grapheme' })` (`web/src/utils/akshara.ts`) while Python computes true Virama-linked aksharas (`src/kobs/text/akshara.py`).
