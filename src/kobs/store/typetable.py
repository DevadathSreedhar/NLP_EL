"""Type-level pre-aggregation engine (Parquet TypeTables + prefix-memoized pipeline evaluation)."""

from __future__ import annotations

import hashlib
import re as std_re
import time
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

import orjson
import polars as pl
from datasketch import MinHash, MinHashLSH

from kobs.text.clean_stages import (
    ChangedTokenSample,
    PipelineConfig,
    StageId,
    apply_single_stage,
    apply_token_stages,
    build_stage_report_from_counts,
    default_standard_config,
    preset_config,
    suggest_levenshtein_neighbors,
)
from kobs.text.script_detect import profile_document_script, repeated_trigram_ratio
from kobs.text.tokenize import classify_script, is_kannada_word, tokenize_raw

# Compiled C-level regex matching exact assigned Kannada word codepoints (excludes punct/digits/joiners)
_FAST_KN_CHARS = "".join(
    chr(cp)
    for cp in range(0x0C80, 0x0D00)
    if is_kannada_word(chr(cp)) and unicodedata.category(chr(cp))[0] not in ("P", "S", "C", "Z")
)
_PURE_FAST_KANNADA_RE = std_re.compile(rf"^[{_FAST_KN_CHARS}]+$")


def _doc_minhash(text: str, num_perm: int = 64) -> MinHash:
    mh = MinHash(num_perm=num_perm)
    norm = " ".join(text.split())
    if len(norm) < 5:
        mh.update(norm.encode("utf-8"))
        return mh
    # Sample up to 250 5-grams and batch-update MinHash for C/NumPy speed
    step = max(1, (len(norm) - 4) // 250)
    grams = [norm[i : i + 5].encode("utf-8") for i in range(0, len(norm) - 4, step)]
    mh.update_batch(grams)
    return mh


def _can_fastpath_token(token: str) -> bool:
    """Return True if a token is pure Kannada NFC without joiners, digits, markup, or punct."""
    return bool(_PURE_FAST_KANNADA_RE.match(token)) and unicodedata.is_normalized("NFC", token)


def apply_token_stages_fast(
    raw_token: str,
    config: PipelineConfig,
    up_to_stage: StageId = "S6",
) -> list[str]:
    """Fast-path wrapper around apply_token_stages for pure NFC Kannada tokens."""
    if _can_fastpath_token(raw_token):
        return [raw_token]
    return apply_token_stages(raw_token, config, up_to_stage=up_to_stage)


def build_domain_typetable(
    docs_jsonl: Path,
    out_typetable_parquet: Path,
    out_docs_meta_parquet: Path,
    domain: str,
    jaccard_threshold: float = 0.85,
    min_kannada_ratio: float = 0.6,
    min_tokens: int = 3,
    max_repeated_ngram_ratio: float = 0.4,
) -> dict[str, Any]:
    """Build per-domain Parquet TypeTable and doc-level metadata in a single pass."""
    out_typetable_parquet.parent.mkdir(parents=True, exist_ok=True)
    out_docs_meta_parquet.parent.mkdir(parents=True, exist_ok=True)

    lsh = MinHashLSH(threshold=jaccard_threshold, num_perm=64)
    seen_lines: set[bytes] = set()

    # [count_all, count_dedup, count_filtered, count_dedup_filtered, n_docs, last_doc_idx]
    stats_map: dict[str, list[int]] = {}
    doc_rows: list[dict[str, Any]] = []

    total_docs = 0
    near_dup_docs = 0
    filtered_out_docs = 0
    total_lines = 0
    exact_dup_lines = 0

    with docs_jsonl.open("rb") as fh:
        for doc_idx, line in enumerate(fh):
            if not line.strip():
                continue
            rec = orjson.loads(line)
            doc_id = str(rec.get("doc_id", f"{domain}_{doc_idx}"))
            text = str(rec.get("text", ""))
            total_docs += 1
            if total_docs % 5000 == 0:
                print(f"[typetable:{domain}] processed {total_docs:,} docs...", flush=True)

            # Document-level near-dedup
            mh = _doc_minhash(text, num_perm=64)
            is_near_dup = bool(lsh.query(mh))
            if not is_near_dup:
                lsh.insert(f"{doc_idx}_{doc_id}", mh)
            else:
                near_dup_docs += 1

            # Document-level script profile & quality check
            prof = profile_document_script(doc_id, domain, text)
            doc_tokens = tokenize_raw(text)
            rep_ratio = repeated_trigram_ratio(doc_tokens)
            doc_passes_quality = (
                prof.kannada_ratio >= min_kannada_ratio
                and prof.token_count >= min_tokens
                and rep_ratio <= max_repeated_ngram_ratio
            )
            if not doc_passes_quality:
                filtered_out_docs += 1

            doc_rows.append(
                {
                    "doc_id": doc_id,
                    "domain": domain,
                    "title": str(rec.get("title") or ""),
                    "url": str(rec.get("url") or ""),
                    "source": str(rec.get("source") or ""),
                    "token_count": prof.token_count,
                    "kannada_ratio": prof.kannada_ratio,
                    "latin_ratio": prof.latin_ratio,
                    "digit_ratio": prof.digit_ratio,
                    "other_indic_ratio": prof.other_indic_ratio,
                    "symbol_punct_ratio": prof.symbol_punct_ratio,
                    "other_ratio": prof.other_ratio,
                    "code_mixing_rate": prof.code_mixing_rate,
                    "noise_score": prof.noise_score,
                    "is_near_dup": is_near_dup,
                    "is_filtered_out": not doc_passes_quality,
                    "preview": prof.preview,
                }
            )

            # Line-by-line tokenization
            for raw_ln in text.splitlines():
                stripped_ln = raw_ln.strip()
                if not stripped_ln:
                    continue
                total_lines += 1
                ln_digest = hashlib.blake2b(stripped_ln.encode("utf-8"), digest_size=16).digest()
                is_dup_ln = ln_digest in seen_lines
                if is_dup_ln:
                    exact_dup_lines += 1
                else:
                    seen_lines.add(ln_digest)

                toks = tokenize_raw(stripped_ln)
                line_passes = doc_passes_quality and (len(toks) >= min_tokens)
                dedup_keep = (not is_near_dup) and (not is_dup_ln)

                for tok in toks:
                    entry = stats_map.get(tok)
                    if entry is None:
                        entry = [0, 0, 0, 0, 0, -1]
                        stats_map[tok] = entry
                    entry[0] += 1
                    if dedup_keep:
                        entry[1] += 1
                    if line_passes:
                        entry[2] += 1
                    if dedup_keep and line_passes:
                        entry[3] += 1
                    if entry[5] != doc_idx:
                        entry[4] += 1
                        entry[5] = doc_idx

    if stats_map:
        tt_df = pl.DataFrame(
            {
                "raw_token": list(stats_map.keys()),
                "count_all": [v[0] for v in stats_map.values()],
                "count_dedup": [v[1] for v in stats_map.values()],
                "count_filtered": [v[2] for v in stats_map.values()],
                "count_dedup_filtered": [v[3] for v in stats_map.values()],
                "n_docs": [v[4] for v in stats_map.values()],
            },
            schema={
                "raw_token": pl.Utf8,
                "count_all": pl.Int64,
                "count_dedup": pl.Int64,
                "count_filtered": pl.Int64,
                "count_dedup_filtered": pl.Int64,
                "n_docs": pl.Int64,
            },
        )
    else:
        tt_df = pl.DataFrame(
            schema={
                "raw_token": pl.Utf8,
                "count_all": pl.Int64,
                "count_dedup": pl.Int64,
                "count_filtered": pl.Int64,
                "count_dedup_filtered": pl.Int64,
                "n_docs": pl.Int64,
            }
        )
    tt_df.write_parquet(out_typetable_parquet, compression="zstd")

    if doc_rows:
        pl.DataFrame(doc_rows).write_parquet(out_docs_meta_parquet, compression="zstd")
    else:
        pl.DataFrame(
            schema={
                "doc_id": pl.Utf8,
                "domain": pl.Utf8,
                "title": pl.Utf8,
                "url": pl.Utf8,
                "source": pl.Utf8,
                "token_count": pl.Int64,
                "kannada_ratio": pl.Float64,
                "latin_ratio": pl.Float64,
                "digit_ratio": pl.Float64,
                "other_indic_ratio": pl.Float64,
                "symbol_punct_ratio": pl.Float64,
                "other_ratio": pl.Float64,
                "code_mixing_rate": pl.Float64,
                "noise_score": pl.Float64,
                "is_near_dup": pl.Boolean,
                "is_filtered_out": pl.Boolean,
                "preview": pl.Utf8,
            }
        ).write_parquet(out_docs_meta_parquet, compression="zstd")

    return {
        "domain": domain,
        "docs_total": total_docs,
        "near_dup_docs": near_dup_docs,
        "near_dup_doc_rate": (near_dup_docs / total_docs) if total_docs else 0.0,
        "filtered_out_docs": filtered_out_docs,
        "lines_total": total_lines,
        "exact_dup_lines": exact_dup_lines,
        "exact_dup_line_rate": (exact_dup_lines / total_lines) if total_lines else 0.0,
        "distinct_raw_types": len(stats_map),
        "raw_tokens": int(tt_df["count_all"].sum()) if len(tt_df) else 0,
    }


class TypeTablePipelineEngine:
    """Fast type-level pipeline evaluator with prefix memoization and disk caching."""

    def __init__(self, cache_dir: Path, corpus_version: str = "1.0.0") -> None:
        self.cache_dir = cache_dir
        self.tt_dir = cache_dir / "typetables"
        self.cfg_dir = cache_dir / "configs"
        self.map_dir = cache_dir / "token_maps"
        self.corpus_version = corpus_version
        self.cfg_dir.mkdir(parents=True, exist_ok=True)
        self.map_dir.mkdir(parents=True, exist_ok=True)
        self._tt_mem: dict[str, pl.DataFrame] = {}

    def available_domains(self) -> list[str]:
        if not self.tt_dir.exists():
            return []
        return sorted(
            p.stem for p in self.tt_dir.glob("*.parquet") if not p.stem.endswith("_docs")
        )

    def load_typetable(self, domain: str) -> pl.DataFrame:
        if domain not in self._tt_mem:
            path = self.tt_dir / f"{domain}.parquet"
            self._tt_mem[domain] = pl.read_parquet(path)
        return self._tt_mem[domain]

    @staticmethod
    def select_count_column(config: PipelineConfig) -> str:
        s7_on = config.stages.get("S7") is not None and config.stages["S7"].enabled
        s8_on = config.stages.get("S8") is not None and config.stages["S8"].enabled
        if s7_on and s8_on:
            return "count_dedup_filtered"
        if s7_on:
            return "count_dedup"
        if s8_on:
            return "count_filtered"
        return "count_all"

    def _get_or_build_token_map(
        self, raw_tokens: list[str], config: PipelineConfig, up_to_stage: StageId
    ) -> pl.DataFrame:
        """Compute or load memoized raw_token -> out_token mapping up to S1..S6."""
        prefix_hash = config.token_prefix_hash(up_to_stage, self.corpus_version)
        map_path = self.map_dir / f"{prefix_hash}.parquet"
        if map_path.exists():
            return pl.read_parquet(map_path)

        # If evaluating S6 and S5 prefix map already exists, transform only the distinct S5 outputs!
        if up_to_stage == "S6":
            s5_hash = config.token_prefix_hash("S5", self.corpus_version)
            s5_path = self.map_dir / f"{s5_hash}.parquet"
            if s5_path.exists():
                s5_df = pl.read_parquet(s5_path)
                s6_cfg = config.stages.get("S6")
                s6_enabled = s6_cfg is not None and s6_cfg.enabled
                if not s6_enabled:
                    s5_df.write_parquet(map_path, compression="zstd")
                    return s5_df
                uniq_s5 = s5_df["out_token"].unique().to_list()
                s6_src: list[str] = []
                s6_dst: list[str] = []
                s6_params = s6_cfg.params if s6_cfg is not None else {}
                for tok in uniq_s5:
                    if _can_fastpath_token(tok):
                        s6_src.append(tok)
                        s6_dst.append(tok)
                    else:
                        for ot in apply_single_stage(tok, "S6", s6_params):
                            s6_src.append(tok)
                            s6_dst.append(ot)
                s6_map = pl.DataFrame(
                    {"mid_token": s6_src, "out_token": s6_dst},
                    schema={"mid_token": pl.Utf8, "out_token": pl.Utf8},
                )
                mdf = (
                    s5_df.rename({"out_token": "mid_token"})
                    .join(s6_map, on="mid_token", how="inner")
                    .select(["raw_token", "out_token"])
                )
                mdf.write_parquet(map_path, compression="zstd")
                return mdf

        src_list: list[str] = []
        dst_list: list[str] = []
        for rt in raw_tokens:
            outs = apply_token_stages_fast(rt, config, up_to_stage=up_to_stage)
            for ot in outs:
                src_list.append(rt)
                dst_list.append(ot)

        mdf = pl.DataFrame(
            {"raw_token": src_list, "out_token": dst_list},
            schema={"raw_token": pl.Utf8, "out_token": pl.Utf8},
        )
        mdf.write_parquet(map_path, compression="zstd")
        return mdf

    def evaluate_domain(
        self,
        domain: str,
        config: PipelineConfig,
        include_stage_reports: bool = True,
    ) -> dict[str, Any]:
        """Evaluate pipeline config for one domain, returning final freq table & StageReports."""
        t0 = time.perf_counter()
        cfg_hash = config.canonical_hash(self.corpus_version)
        out_dir = self.cfg_dir / cfg_hash
        summary_path = out_dir / f"{domain}_summary.json"
        freq_path = out_dir / f"{domain}_freq.parquet"

        if summary_path.exists() and freq_path.exists():
            summary = orjson.loads(summary_path.read_bytes())
            if include_stage_reports and not summary.get("stage_reports"):
                tt = self.load_typetable(domain)
                summary["stage_reports"] = self._compute_stage_reports(tt, config)
                summary_path.write_bytes(orjson.dumps(summary))
            summary["cached"] = True
            return summary

        out_dir.mkdir(parents=True, exist_ok=True)
        tt = self.load_typetable(domain)
        count_col = self.select_count_column(config)
        raw_tokens = tt["raw_token"].to_list()

        # Final counts via S1..S6 mapping joined onto selected count column
        tok_map = self._get_or_build_token_map(raw_tokens, config, up_to_stage="S6")
        joined = (
            tt.select(["raw_token", pl.col(count_col).alias("cnt")])
            .filter(pl.col("cnt") > 0)
            .join(tok_map, on="raw_token", how="inner")
            .group_by("out_token")
            .agg(pl.col("cnt").sum().alias("freq"))
            .sort("freq", descending=True)
        )
        joined.write_parquet(freq_path, compression="zstd")

        final_counts = dict(zip(joined["out_token"].to_list(), joined["freq"].to_list(), strict=True))
        n_tokens = int(sum(final_counts.values()))
        v_types = len(final_counts)
        hapax = sum(1 for c in final_counts.values() if c == 1)

        stage_reports: list[dict[str, Any]] = []
        if include_stage_reports:
            stage_reports = self._compute_stage_reports(tt, config)

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        summary = {
            "domain": domain,
            "config_hash": cfg_hash,
            "tokens": n_tokens,
            "types": v_types,
            "ttr": round((v_types / n_tokens) if n_tokens else 0.0, 6),
            "hapax_count": hapax,
            "hapax_pct": round((hapax / v_types * 100.0) if v_types else 0.0, 2),
            "stage_reports": stage_reports,
            "elapsed_ms": elapsed_ms,
            "cached": False,
        }
        summary_path.write_bytes(orjson.dumps(summary))
        return summary

    def _compute_stage_reports(
        self, tt: pl.DataFrame, config: PipelineConfig
    ) -> list[dict[str, Any]]:
        """Compute stage-by-stage waterfall reports across S0..S9 on the TypeTable."""
        raw_pairs = list(zip(tt["raw_token"].to_list(), tt["count_all"].to_list(), strict=True))
        cur_counts: Counter[str] = Counter()
        for tok, cnt in raw_pairs:
            if cnt > 0:
                cur_counts[tok] += int(cnt)

        reports: list[dict[str, Any]] = []
        reports.append(
            build_stage_report_from_counts("S0", True, cur_counts, cur_counts, []).model_dump()
        )

        # Token-level stages S1..S6 (partition fast-path pure Kannada tokens once before looping)
        fast_tokens: dict[str, int] = {}
        slow_tokens: dict[str, int] = {}
        for tok, cnt in cur_counts.items():
            if _can_fastpath_token(tok):
                fast_tokens[tok] = cnt
            else:
                slow_tokens[tok] = cnt

        for sid in ("S1", "S2", "S3", "S4", "S5", "S6"):
            scfg = config.stages[sid]
            if not scfg.enabled:
                reports.append(
                    build_stage_report_from_counts(sid, False, cur_counts, cur_counts, []).model_dump()
                )
                continue

            next_slow: dict[str, int] = {}
            samples: list[ChangedTokenSample] = []
            punct_inv: Counter[str] = Counter()
            latin_inv: Counter[str] = Counter()
            extra: dict[str, Any] = {}

            for tok, cnt in slow_tokens.items():
                outs = apply_single_stage(tok, sid, scfg.params)
                if sid == "S4":
                    for o in outs:
                        if classify_script(o) == "punctuation":
                            punct_inv[o] += cnt
                if sid == "S6" and classify_script(tok) == "latin":
                    latin_inv[tok] += cnt

                for o in outs:
                    if _can_fastpath_token(o):
                        fast_tokens[o] = fast_tokens.get(o, 0) + cnt
                    else:
                        next_slow[o] = next_slow.get(o, 0) + cnt

                if outs != [tok] and len(samples) < 200:
                    samples.append(
                        ChangedTokenSample(
                            raw_token=tok,
                            after_tokens=outs,
                            frequency=cnt,
                            action="removed" if not outs else "transformed",
                        )
                    )
            samples.sort(key=lambda s: s.frequency, reverse=True)

            if sid == "S4" and punct_inv:
                extra["punct_inventory"] = punct_inv.most_common(40)
            if sid == "S6":
                total_cur = sum(cur_counts.values())
                lat_total = sum(latin_inv.values())
                extra["code_mixing_rate"] = round((lat_total / total_cur) if total_cur else 0.0, 5)
                extra["top_latin_tokens"] = latin_inv.most_common(30)

            next_counts_c: Counter[str] = Counter(fast_tokens)
            next_counts_c.update(next_slow)
            reports.append(
                build_stage_report_from_counts(
                    sid, True, cur_counts, next_counts_c, samples, extra=extra
                ).model_dump()
            )
            cur_counts = next_counts_c
            slow_tokens = next_slow

        # S7 dedup & S8 short_noise_filter via precomputed column deltas
        s6_hash = config.token_prefix_hash("S6", self.corpus_version)
        tok_map = self._get_or_build_token_map(tt["raw_token"].to_list(), config, up_to_stage="S6")
        _ = s6_hash

        def _counts_for_col(col_name: str) -> Counter[str]:
            jdf = (
                tt.select(["raw_token", pl.col(col_name).alias("cnt")])
                .filter(pl.col("cnt") > 0)
                .join(tok_map, on="raw_token", how="inner")
                .group_by("out_token")
                .agg(pl.col("cnt").sum().alias("freq"))
            )
            return Counter(dict(zip(jdf["out_token"].to_list(), jdf["freq"].to_list(), strict=True)))

        s7_on = config.stages["S7"].enabled
        if s7_on:
            after_s7 = _counts_for_col("count_dedup")
            reports.append(
                build_stage_report_from_counts("S7", True, cur_counts, after_s7, []).model_dump()
            )
            cur_counts = after_s7
        else:
            reports.append(
                build_stage_report_from_counts("S7", False, cur_counts, cur_counts, []).model_dump()
            )

        s8_on = config.stages["S8"].enabled
        if s8_on:
            after_s8 = _counts_for_col("count_dedup_filtered" if s7_on else "count_filtered")
            reports.append(
                build_stage_report_from_counts("S8", True, cur_counts, after_s8, []).model_dump()
            )
            cur_counts = after_s8
        else:
            reports.append(
                build_stage_report_from_counts("S8", False, cur_counts, cur_counts, []).model_dump()
            )

        # S9 min_freq_flag (analysis only)
        s9_cfg = config.stages["S9"]
        extra_s9: dict[str, Any] = {}
        if s9_cfg.enabled and bool(s9_cfg.params.get("suggest_levenshtein", True)):
            extra_s9["levenshtein_suggestions"] = suggest_levenshtein_neighbors(
                dict(cur_counts),
                hapax_threshold=int(s9_cfg.params.get("hapax_threshold", 1)),
                max_candidates=100,
            )
        reports.append(
            build_stage_report_from_counts(
                "S9", s9_cfg.enabled, cur_counts, cur_counts, [], extra=extra_s9
            ).model_dump()
        )
        return reports

    def evaluate_all_domains(
        self,
        domains: list[str],
        config: PipelineConfig,
        include_stage_reports: bool = True,
    ) -> dict[str, Any]:
        """Evaluate config across all requested domains."""
        t0 = time.perf_counter()
        per_domain: dict[str, Any] = {}
        for dom in domains:
            per_domain[dom] = self.evaluate_domain(
                dom, config, include_stage_reports=include_stage_reports
            )
        return {
            "config_hash": config.canonical_hash(self.corpus_version),
            "domains": per_domain,
            "total_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }

    def precompute_ladders_and_ablations(self, domains: list[str]) -> dict[str, Any]:
        """Precompute presets, cumulative stage ladder (S0..S9), and leave-one-out ablations."""
        results: dict[str, Any] = {"presets": {}, "ladder": {}, "ablations": {}}

        for pname in ("raw", "minimal", "standard", "aggressive"):
            pcfg = preset_config(pname)
            results["presets"][pname] = self.evaluate_all_domains(domains, pcfg)

        # Cumulative ladder on standard config
        order: list[StageId] = ["S0", "S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8", "S9"]
        std = default_standard_config()
        for idx, sid in enumerate(order):
            lcfg = default_standard_config()
            for j, other in enumerate(order):
                if j > idx:
                    lcfg.stages[other].enabled = False
            results["ladder"][f"up_to_{sid}"] = self.evaluate_all_domains(
                domains, lcfg, include_stage_reports=False
            )

        # Leave-one-out ablations
        for sid in ("S1", "S2", "S3", "S4", "S5", "S6", "S7", "S8"):
            acfg = std.model_copy(deep=True)
            acfg.stages[sid].enabled = False
            results["ablations"][f"without_{sid}"] = self.evaluate_all_domains(
                domains, acfg, include_stage_reports=False
            )

        return results
