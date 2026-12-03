"""Web corpus sampler (AI4Bharat Sangraha / IndicCorpV2 / CC-100) + cross-domain overlap."""

from __future__ import annotations

import hashlib
import random
from pathlib import Path

import httpx
import orjson
import pyarrow.parquet as pq
from datasketch import MinHash, MinHashLSH

from kobs.ingest.http_utils import make_http_client


def _fetch_hf_parquet_urls(dataset: str, config: str, split: str, user_agent: str) -> list[str]:
    """Query HuggingFace Hub (hf-mirror first, then huggingface.co) parquet API."""
    bases = ["https://hf-mirror.com", "https://huggingface.co"]
    with make_http_client(user_agent=user_agent, timeout=20.0) as client:
        for base in bases:
            url = f"{base}/api/datasets/{dataset}/parquet/{config}/{split}"
            try:
                resp = client.get(url)
                if resp.status_code != 200:
                    continue
                data = resp.json()
                urls: list[str] = []
                if isinstance(data, list):
                    urls = [str(u) for u in data]
                elif isinstance(data, dict):
                    urls = [str(u) for u in data.get(split, [])]
                if urls:
                    if base == "https://hf-mirror.com":
                        urls = [u.replace("https://huggingface.co/", "https://hf-mirror.com/") for u in urls]
                    return urls
            except httpx.HTTPError:
                continue
    return []


def _sample_via_datasets_server(
    dataset: str,
    config: str,
    split: str,
    user_agent: str,
    max_docs: int,
    target_tokens: int,
) -> list[str]:
    """Fast sampling of HF rows via datasets-server without downloading full shards."""
    texts: list[str] = []
    offset = 0
    batch = 100
    toks = 0
    with make_http_client(user_agent=user_agent, timeout=25.0) as client:
        while len(texts) < max_docs and toks < target_tokens:
            url = (
                "https://datasets-server.huggingface.co/rows"
                f"?dataset={dataset.replace('/', '%2F')}&config={config}&split={split}"
                f"&offset={offset}&length={min(batch, max_docs - len(texts))}"
            )
            try:
                resp = client.get(url)
                if resp.status_code != 200:
                    break
                rows = resp.json().get("rows", [])
                if not rows:
                    break
                for item in rows:
                    row = item.get("row", {})
                    val = row.get("text") or ""
                    if isinstance(val, str) and len(val.strip()) >= 80:
                        cleaned = val.strip()
                        texts.append(cleaned)
                        toks += len(cleaned.split())
                offset += len(rows)
                if len(rows) < batch:
                    break
            except httpx.HTTPError:
                break
    return texts


def ingest_web_slice(
    raw_dir: Path,
    interim_dir: Path,
    candidates: list[dict],
    user_agent: str,
    seed: int = 42,
    target_tokens: int = 3_000_000,
    max_docs: int | None = None,
) -> dict[str, int | str]:
    """Sample Kannada web documents at document level with a fixed seed."""
    web_raw_dir = raw_dir / "web"
    web_raw_dir.mkdir(parents=True, exist_ok=True)
    out_raw_txt = web_raw_dir / "web_raw.txt"
    out_docs_jsonl = interim_dir / "web" / "docs.jsonl"
    out_docs_jsonl.parent.mkdir(parents=True, exist_ok=True)

    rng = random.Random(seed)
    chosen_source = ""
    doc_count = 0
    total_tokens = 0

    # Fast path for --sample mode using datasets-server rows API
    if max_docs is not None and max_docs <= 1000:
        for cand in candidates:
            ds, cfg, spl = cand["dataset"], cand["config"], cand["split"]
            sampled = _sample_via_datasets_server(
                ds, cfg, spl, user_agent=user_agent, max_docs=max_docs, target_tokens=target_tokens
            )
            if sampled:
                chosen_source = f"{ds} ({cfg}/{spl})"
                with (
                    out_raw_txt.open("w", encoding="utf-8", newline="\n") as txt_fh,
                    out_docs_jsonl.open("wb") as jsonl_fh,
                ):
                    for text in sampled:
                        doc_id = f"web_{hashlib.sha1(text[:256].encode('utf-8')).hexdigest()[:12]}"
                        total_tokens += len(text.split())
                        doc_count += 1
                        txt_fh.write(f"===DOC {doc_id}===\n{text}\n\n")
                        record = {
                            "doc_id": doc_id,
                            "domain": "web",
                            "source": chosen_source,
                            "url": None,
                            "title": "",
                            "date": None,
                            "section": "web",
                            "text": text,
                        }
                        jsonl_fh.write(orjson.dumps(record) + b"\n")
                return {
                    "source_name": chosen_source,
                    "source_file": str(out_raw_txt),
                    "docs_jsonl": str(out_docs_jsonl),
                    "docs": doc_count,
                    "raw_tokens": total_tokens,
                }

    parquet_urls: list[str] = []
    for cand in candidates:
        ds, cfg, spl = cand["dataset"], cand["config"], cand["split"]
        urls = _fetch_hf_parquet_urls(ds, cfg, spl, user_agent)
        if urls:
            parquet_urls = urls
            chosen_source = f"{ds} ({cfg}/{spl})"
            break

    if parquet_urls:
        shard_order = list(parquet_urls)
        rng.shuffle(shard_order)
        shard_cache = web_raw_dir / "shards"
        shard_cache.mkdir(parents=True, exist_ok=True)

        with (
            make_http_client(user_agent=user_agent, timeout=180.0) as client,
            out_raw_txt.open("w", encoding="utf-8", newline="\n") as txt_fh,
            out_docs_jsonl.open("wb") as jsonl_fh,
        ):
            for idx, shard_url in enumerate(shard_order):
                if total_tokens >= target_tokens:
                    break
                if max_docs is not None and doc_count >= max_docs:
                    break

                shard_path = shard_cache / f"shard_{idx}.parquet"
                if not shard_path.exists():
                    with client.stream("GET", shard_url) as resp:
                        resp.raise_for_status()
                        tmp = shard_path.with_suffix(".parquet.part")
                        with tmp.open("wb") as sfh:
                            for chunk in resp.iter_bytes(chunk_size=1024 * 256):
                                sfh.write(chunk)
                        tmp.replace(shard_path)

                table = pq.read_table(shard_path)
                text_col = "text" if "text" in table.column_names else table.column_names[0]
                texts = table[text_col].to_pylist()
                indices = list(range(len(texts)))
                rng.shuffle(indices)

                for row_idx in indices:
                    raw_val = texts[row_idx]
                    if not isinstance(raw_val, str):
                        continue
                    text = raw_val.strip()
                    if len(text) < 80:
                        continue
                    doc_id = f"web_{hashlib.sha1(text[:256].encode('utf-8')).hexdigest()[:12]}"
                    toks = len(text.split())
                    total_tokens += toks
                    doc_count += 1

                    txt_fh.write(f"===DOC {doc_id}===\n{text}\n\n")
                    record = {
                        "doc_id": doc_id,
                        "domain": "web",
                        "source": chosen_source,
                        "url": None,
                        "title": "",
                        "date": None,
                        "section": "web",
                        "text": text,
                    }
                    jsonl_fh.write(orjson.dumps(record) + b"\n")

                    if total_tokens >= target_tokens:
                        break
                    if max_docs is not None and doc_count >= max_docs:
                        break

    return {
        "source_name": chosen_source or "unavailable",
        "source_file": str(out_raw_txt),
        "docs_jsonl": str(out_docs_jsonl),
        "docs": doc_count,
        "raw_tokens": total_tokens,
    }


def _char_5gram_minhash(text: str, num_perm: int = 64) -> MinHash:
    mh = MinHash(num_perm=num_perm)
    norm = " ".join(text.split())
    if len(norm) < 5:
        mh.update(norm.encode("utf-8"))
        return mh
    for i in range(len(norm) - 4):
        mh.update(norm[i : i + 5].encode("utf-8"))
    return mh


def compute_cross_domain_overlap(
    docs_a_jsonl: Path,
    docs_b_jsonl: Path,
    threshold: float = 0.85,
) -> dict[str, float | int]:
    """Estimate near-duplicate rate between two domain JSONLs (e.g., web vs news) via MinHash LSH."""
    if not docs_a_jsonl.exists() or not docs_b_jsonl.exists():
        return {"docs_a": 0, "docs_b": 0, "near_dups_in_b": 0, "overlap_rate": 0.0}

    lsh = MinHashLSH(threshold=threshold, num_perm=64)
    docs_a = 0
    with docs_a_jsonl.open("rb") as fh:
        for idx, line in enumerate(fh):
            if not line.strip():
                continue
            rec = orjson.loads(line)
            mh = _char_5gram_minhash(rec.get("text", ""), num_perm=64)
            lsh.insert(f"a_{idx}", mh)
            docs_a += 1

    docs_b = 0
    near_dups = 0
    with docs_b_jsonl.open("rb") as fh:
        for line in fh:
            if not line.strip():
                continue
            rec = orjson.loads(line)
            mh = _char_5gram_minhash(rec.get("text", ""), num_perm=64)
            if lsh.query(mh):
                near_dups += 1
            docs_b += 1

    return {
        "docs_a": docs_a,
        "docs_b": docs_b,
        "near_dups_in_b": near_dups,
        "overlap_rate": (near_dups / docs_b) if docs_b > 0 else 0.0,
    }
