.PHONY: setup data precompute dev check test lint typecheck report export-phase2

PYTHON := uv run --no-sync python
PYTEST := uv run --no-sync pytest
RUFF := uv run --no-sync ruff
MYPY := uv run --no-sync mypy

setup:
	uv venv --python 3.11
	uv pip install -e ".[dev]"
	@if exist web\package.json (cd web && npm install)

data:
	uv run --no-sync kobs ingest --all

precompute:
	uv run --no-sync kobs precompute

dev:
	uv run --no-sync kobs dev

lint:
	$(RUFF) check src tests

typecheck:
	$(MYPY) src/kobs/text src/kobs/stats

test:
	$(PYTEST)

check: lint typecheck test
	@if exist web\package.json (cd web && npm run lint && npm run typecheck && npm test)

report:
	uv run --no-sync kobs report

export-phase2:
	uv run --no-sync kobs export-phase2
