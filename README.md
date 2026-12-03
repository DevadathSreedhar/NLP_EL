# Kannada Corpus Observatory (`kobs`)

Academic NLP Phase 1 project for collecting, auditing, cleaning, analyzing, segmenting, and inspecting a multi-domain **Kannada (`kn`, U+0C80–U+0CFF)** text corpus, plus producing Phase-2-ready splits and artifacts.

## Quickstart

```bash
make setup
make data
make precompute
make dev
```

On Windows without `make` in `PATH`, use `mingw32-make` or run `uv` commands directly:

```powershell
uv venv --python 3.11
uv pip install -e ".[dev]"
uv run pytest
```

## Project Layout

- `src/kobs/` — Core Python package (`text/`, `ingest/`, `store/`, `stats/`, `morph/`, `seg/`, `api/`, `report/`, `export/`)
- `config/` — Corpus sources, pipeline stage presets, suffix & abbreviation lexicons
- `docs/` — Architecture, data sources, cleaning log, design decisions, report template
- `tests/` — Unit, property (`hypothesis`), benchmark, and contract tests + fixture corpus
- `web/` — React 18 + Vite + TypeScript + Plotly frontend (modules M0–M11)
