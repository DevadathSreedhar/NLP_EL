"""Shared application context holding paths, TypeTable engine, caches, and DB."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import orjson
import polars as pl

from kobs.api.jobs import JobManager
from kobs.store.cache import ConfigCache
from kobs.store.db import AppDB
from kobs.store.typetable import TypeTablePipelineEngine
from kobs.text.clean_stages import PipelineConfig, default_standard_config


class AppContext:
    """Dependency container bound to a workspace root directory."""

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = root_dir
        self.data_dir = root_dir / "data"
        self.raw_dir = self.data_dir / "raw"
        self.interim_dir = self.data_dir / "interim"
        self.processed_dir = self.data_dir / "processed"
        self.cache_dir = self.data_dir / "cache"
        self.annotations_dir = self.data_dir / "annotations"
        self.config_dir = root_dir / "config"
        self.docs_dir = root_dir / "docs"
        self.report_dir = root_dir / "report"

        self.cache = ConfigCache(self.cache_dir / "api_cache")
        self.db = AppDB(self.data_dir / "kobs.sqlite")
        self.jobs = JobManager()
        self.corpus_version = self._read_corpus_version()
        self.engine = TypeTablePipelineEngine(self.cache_dir, corpus_version=self.corpus_version)
        self._config_registry: dict[str, PipelineConfig] = {}

        std = default_standard_config()
        self._config_registry[std.canonical_hash(self.corpus_version)] = std

    def _read_corpus_version(self) -> str:
        manifest_path = self.data_dir / "manifest.json"
        if manifest_path.exists():
            try:
                data = orjson.loads(manifest_path.read_bytes())
                return str(data.get("corpus_version", "1.0.0"))
            except Exception:
                pass
        return "1.0.0"

    def register_config(self, cfg: PipelineConfig) -> str:
        h = cfg.canonical_hash(self.corpus_version)
        self._config_registry[h] = cfg
        self.cache.set(f"cfg:{h}", cfg.model_dump())
        return h

    def resolve_config(self, cfg_hash: str | None) -> PipelineConfig:
        if not cfg_hash:
            return default_standard_config()
        if cfg_hash in self._config_registry:
            return self._config_registry[cfg_hash]
        cached = self.cache.get(f"cfg:{cfg_hash}")
        if cached:
            cfg = PipelineConfig(**cached)
            self._config_registry[cfg_hash] = cfg
            return cfg
        return default_standard_config()

    def available_domains(self) -> list[str]:
        return self.engine.available_domains()

    def load_domain_freq_map(self, cfg_hash: str | None, domain: str) -> dict[str, int]:
        """Return frequency map for one domain (or 'all' combined across domains) under cfg_hash."""
        cfg = self.resolve_config(cfg_hash)
        resolved_hash = cfg.canonical_hash(self.corpus_version)
        cache_key = f"freqmap:{resolved_hash}:{domain}"
        cached = self.cache.get(cache_key)
        if cached is not None:
            return {str(k): int(v) for k, v in cached.items()}

        domains = self.available_domains() if domain == "all" else [domain]
        combined: dict[str, int] = {}
        for dom in domains:
            if dom not in self.available_domains():
                continue
            self.engine.evaluate_domain(dom, cfg, include_stage_reports=False)
            freq_path = self.engine.cfg_dir / resolved_hash / f"{dom}_freq.parquet"
            if not freq_path.exists():
                continue
            df = pl.read_parquet(freq_path)
            for tok, cnt in zip(df["out_token"].to_list(), df["freq"].to_list(), strict=True):
                combined[str(tok)] = combined.get(str(tok), 0) + int(cnt)
        self.cache.set(cache_key, combined)
        return combined

    def load_domain_docs(self, domain: str, limit: int | None = None) -> list[dict[str, Any]]:
        """Stream documents from data/interim/<domain>/docs.jsonl."""
        docs_path = self.interim_dir / domain / "docs.jsonl"
        if not docs_path.exists():
            return []
        rows: list[dict[str, Any]] = []
        with docs_path.open("rb") as fh:
            for line in fh:
                if not line.strip():
                    continue
                rows.append(orjson.loads(line))
                if limit is not None and len(rows) >= limit:
                    break
        return rows
