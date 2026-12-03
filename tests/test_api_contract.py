"""API contract tests for the FastAPI /api/v1 backend and SSE jobs."""

from __future__ import annotations

import asyncio
import json
import shutil
import time
from collections.abc import Coroutine
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import orjson

from kobs.api.main import create_app
from kobs.store.typetable import build_domain_typetable


class _NoSocketEventLoop:
    """Minimal single-threaded coroutine driver for ASGI tests (avoids Windows socketpair)."""

    @staticmethod
    def run(coro: Coroutine[Any, Any, Any]) -> Any:
        try:
            while True:
                step = coro.send(None)
                if isinstance(step, (int, float)):
                    time.sleep(min(0.05, float(step)))
                else:
                    time.sleep(0.01)
        except StopIteration as stop:
            return stop.value


class _ASGIResponse:
    def __init__(self, status_code: int, headers: dict[str, str], content: bytes) -> None:
        self.status_code = status_code
        self.headers = headers
        self.content = content

    def json(self) -> Any:
        return orjson.loads(self.content)

    @property
    def text(self) -> str:
        return self.content.decode("utf-8")


class _SyncASGIClient:
    """Zero-socket ASGI client for FastAPI contract testing inside restricted sandboxes."""

    def __init__(self, app: Any) -> None:
        self.app = app

    def request(
        self,
        method: str,
        url: str,
        json_body: Any = None,
        headers: dict[str, str] | None = None,
    ) -> _ASGIResponse:
        parsed = urlsplit(url)
        raw_headers: list[tuple[bytes, bytes]] = [(b"host", b"testserver")]
        if headers:
            for k, v in headers.items():
                raw_headers.append((k.lower().encode("latin-1"), v.encode("latin-1")))
        body_bytes = b""
        if json_body is not None:
            body_bytes = json.dumps(json_body).encode("utf-8")
            raw_headers.append((b"content-type", b"application/json"))
            raw_headers.append((b"content-length", str(len(body_bytes)).encode("latin-1")))

        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": method.upper(),
            "scheme": "http",
            "path": parsed.path,
            "raw_path": parsed.path.encode("utf-8"),
            "query_string": parsed.query.encode("utf-8"),
            "headers": raw_headers,
            "client": ("127.0.0.1", 12345),
            "server": ("testserver", 80),
        }

        req_sent = False
        status_code = 500
        resp_headers: dict[str, str] = {}
        chunks: list[bytes] = []

        async def receive() -> dict[str, Any]:
            nonlocal req_sent
            if not req_sent:
                req_sent = True
                return {"type": "http.request", "body": body_bytes, "more_body": False}
            return {"type": "http.disconnect"}

        async def send(message: dict[str, Any]) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                for hk, hv in message.get("headers", []):
                    resp_headers[hk.decode("latin-1").lower()] = hv.decode("latin-1")
            elif message["type"] == "http.response.body":
                chunks.append(bytes(message.get("body", b"")))

        # Temporarily patch asyncio.sleep, threadpool, and StreamingResponse for zero-socket ASGI testing
        import anyio.to_thread as anyio_thread
        import fastapi.concurrency as fa_conc
        import fastapi.dependencies.utils as fa_deps
        import fastapi.routing as fa_routing
        import starlette.concurrency as st_conc
        import starlette.responses as st_resp

        orig_sleep = asyncio.sleep
        orig_fa_conc = getattr(fa_conc, "run_in_threadpool", None)
        orig_fa_deps = getattr(fa_deps, "run_in_threadpool", None)
        orig_fa_rt = getattr(fa_routing, "run_in_threadpool", None)
        orig_st_conc = st_conc.run_in_threadpool
        orig_anyio_run_sync = anyio_thread.run_sync
        orig_stream_call = st_resp.StreamingResponse.__call__

        async def _yield_sleep(delay: float) -> None:
            time.sleep(min(0.05, delay))

        async def _inline_threadpool(func: Any, *args: Any, **kwargs: Any) -> Any:
            return func(*args, **kwargs)

        async def _inline_anyio_run_sync(func: Any, *args: Any, **kwargs: Any) -> Any:
            return func(*args)

        async def _inline_stream_call(self_resp: Any, _scope: Any, _receive: Any, send_fn: Any) -> None:
            await send_fn(
                {
                    "type": "http.response.start",
                    "status": self_resp.status_code,
                    "headers": self_resp.raw_headers,
                }
            )
            async for chunk in self_resp.body_iterator:
                bchunk = chunk if isinstance(chunk, bytes) else str(chunk).encode("utf-8")
                await send_fn({"type": "http.response.body", "body": bchunk, "more_body": True})
            await send_fn({"type": "http.response.body", "body": b"", "more_body": False})

        asyncio.sleep = _yield_sleep  # type: ignore[assignment]
        st_conc.run_in_threadpool = _inline_threadpool
        anyio_thread.run_sync = _inline_anyio_run_sync  # type: ignore[assignment]
        st_resp.StreamingResponse.__call__ = _inline_stream_call  # type: ignore[method-assign]
        if orig_fa_conc is not None:
            fa_conc.run_in_threadpool = _inline_threadpool
        if orig_fa_deps is not None:
            fa_deps.run_in_threadpool = _inline_threadpool
        if orig_fa_rt is not None:
            fa_routing.run_in_threadpool = _inline_threadpool
        try:
            _NoSocketEventLoop.run(self.app(scope, receive, send))
        finally:
            asyncio.sleep = orig_sleep
            st_conc.run_in_threadpool = orig_st_conc
            anyio_thread.run_sync = orig_anyio_run_sync
            st_resp.StreamingResponse.__call__ = orig_stream_call  # type: ignore[method-assign]
            if orig_fa_conc is not None:
                fa_conc.run_in_threadpool = orig_fa_conc
            if orig_fa_deps is not None:
                fa_deps.run_in_threadpool = orig_fa_deps
            if orig_fa_rt is not None:
                fa_routing.run_in_threadpool = orig_fa_rt

        return _ASGIResponse(status_code=status_code, headers=resp_headers, content=b"".join(chunks))

    def get(self, url: str, headers: dict[str, str] | None = None) -> _ASGIResponse:
        return self.request("GET", url, headers=headers)

    def post(self, url: str, json: Any = None, headers: dict[str, str] | None = None) -> _ASGIResponse:
        return self.request("POST", url, json_body=json, headers=headers)

    def put(self, url: str, json: Any = None, headers: dict[str, str] | None = None) -> _ASGIResponse:
        return self.request("PUT", url, json_body=json, headers=headers)

    def delete(self, url: str, headers: dict[str, str] | None = None) -> _ASGIResponse:
        return self.request("DELETE", url, headers=headers)


def _seed_test_workspace(tmp_path: Path) -> Path:
    """Create a realistic 2-domain workspace in tmp_path from tests/fixtures/sample_corpus.txt."""
    root = tmp_path / "ws"
    (root / "config").mkdir(parents=True)
    (root / "data" / "raw").mkdir(parents=True)
    (root / "data" / "interim" / "wiki").mkdir(parents=True)
    (root / "data" / "interim" / "news").mkdir(parents=True)
    (root / "data" / "cache" / "typetables").mkdir(parents=True)

    proj_cfg = Path(__file__).resolve().parents[1] / "config"
    for fname in ("suffixes_kn.txt", "abbreviations_kn.txt", "corpus.yaml", "pipeline.yaml"):
        if (proj_cfg / fname).exists():
            shutil.copy2(proj_cfg / fname, root / "config" / fname)

    lines = (Path(__file__).parent / "fixtures" / "sample_corpus.txt").read_text(encoding="utf-8").splitlines()
    mid = len(lines) // 2
    wiki_docs = [
        {"doc_id": f"w_{i}", "domain": "wiki", "title": f"W{i}", "text": "\n".join(lines[i : i + 25])}
        for i in range(0, mid, 25)
    ]
    news_docs = [
        {"doc_id": f"n_{i}", "domain": "news", "title": f"N{i}", "text": "\n".join(lines[i : i + 25])}
        for i in range(mid, len(lines), 25)
    ]

    for dom, docs in (("wiki", wiki_docs), ("news", news_docs)):
        jsonl = root / "data" / "interim" / dom / "docs.jsonl"
        jsonl.write_bytes(b"".join(orjson.dumps(d) + b"\n" for d in docs))
        build_domain_typetable(
            jsonl,
            root / "data" / "cache" / "typetables" / f"{dom}.parquet",
            root / "data" / "cache" / "typetables" / f"{dom}_docs.parquet",
            domain=dom,
        )

    (root / "data" / "manifest.json").write_bytes(
        orjson.dumps(
            {
                "corpus_version": "1.0.0",
                "sources": {"wiki": {"doc_count": len(wiki_docs)}, "news": {"doc_count": len(news_docs)}},
            }
        )
    )
    (root / "data" / "format_audit.json").write_bytes(b"[]")
    return root


def test_api_contracts_end_to_end(tmp_path: Path) -> None:
    root = _seed_test_workspace(tmp_path)
    app = create_app(root_dir=root)
    client = _SyncASGIClient(app)

    # Health & OpenAPI
    assert client.get("/api/v1/health").json()["status"] == "ok"
    openapi = client.get("/api/openapi.json")
    assert openapi.status_code == 200
    assert "/api/v1/pipeline/run" in openapi.json()["paths"]

    # Meta & Audit
    meta = client.get("/api/v1/meta").json()
    assert set(meta["domains"]) == {"news", "wiki"}
    assert len(meta["stages"]) == 10
    assert client.get("/api/v1/audit").status_code == 200

    # Pipeline run (sync) + ETag 304 check
    run_res = client.post("/api/v1/pipeline/run", json={"preset": "standard", "domains": ["wiki", "news"]})
    assert run_res.status_code == 200
    payload = run_res.json()
    cfg_hash = payload["config_hash"]
    assert payload["result"]["domains"]["wiki"]["tokens"] > 0

    sum_res = client.get(f"/api/v1/pipeline/{cfg_hash}/summary")
    assert sum_res.status_code == 200
    assert sum_res.headers.get("etag") == f'"{cfg_hash}"'
    not_mod = client.get(f"/api/v1/pipeline/{cfg_hash}/summary", headers={"If-None-Match": f'"{cfg_hash}"'})
    assert not_mod.status_code == 304

    # Async job + SSE stream
    async_res = client.post("/api/v1/pipeline/run", json={"preset": "minimal", "async_mode": True}).json()
    job_id = async_res["job_id"]
    assert job_id is not None
    sse_res = client.get(f"/api/v1/jobs/{job_id}/events")
    assert sse_res.status_code == 200
    assert "completed" in sse_res.text

    # Waterfall, Removed, Diff
    wf = client.get(f"/api/v1/pipeline/{cfg_hash}/waterfall?domain=wiki").json()
    assert len(wf["stages"]) == 10
    rem = client.get(f"/api/v1/pipeline/{cfg_hash}/removed?stage=S6&domain=wiki").json()
    assert "items" in rem
    diff = client.get(f"/api/v1/diff?domain=wiki&config_b={cfg_hash}").json()
    assert len(diff["lines"]) > 0

    # Freq, Word Card, Coverage, Zipf, Heaps, Lengths, Compare, KWIC, Script
    freq = client.get(f"/api/v1/freq?hash={cfg_hash}&domain=all&page=1&page_size=20")
    assert freq.status_code == 200
    assert len(freq.content) < 1_000_000
    top_word = freq.json()["rows"][0]["token"]

    wc = client.get(f"/api/v1/word/{top_word}?hash={cfg_hash}").json()
    assert wc["token"] == top_word
    assert wc["akshara_breakdown"]["metrics"]["aksharas"] >= 1

    cov = client.get(f"/api/v1/coverage?hash={cfg_hash}&domain=all").json()
    assert len(cov["targets"]) == 10
    assert client.get(f"/api/v1/coverage/inverse?hash={cfg_hash}&pct=50").json()["types_needed"] >= 1

    zipf = client.get(f"/api/v1/zipf?hash={cfg_hash}&domain=all").json()
    assert "ols" in zipf and "mle" in zipf and "mandelbrot" in zipf
    assert client.get(f"/api/v1/zipf/sensitivity?hash={cfg_hash}&domain=all").status_code == 200

    heaps = client.get(f"/api/v1/heaps?hash={cfg_hash}&domain=all").json()
    assert heaps["n_docs"] > 0

    lengths = client.get(f"/api/v1/lengths?hash={cfg_hash}&domain=all&metric=aksharas").json()
    assert lengths["word_lengths"]["mean"] > 0
    assert client.get(f"/api/v1/lengths/abbreviation?hash={cfg_hash}&domain=all").status_code == 200

    comp = client.get(f"/api/v1/compare?hash={cfg_hash}&matched=true").json()
    assert "wiki" in comp["jsd_matrix"]
    lo = client.get(f"/api/v1/compare/logodds?hash={cfg_hash}&a=wiki&b=news&top=10").json()
    assert "top_a" in lo and "top_b" in lo

    assert client.get(f"/api/v1/kwic?q={top_word}&domain=all").status_code == 200
    assert len(client.get("/api/v1/script/heatmap?domain=all").json()["docs"]) > 0
    assert len(client.get("/api/v1/script/worst-docs?domain=all").json()["docs"]) > 0

    # Notebook CRUD
    created = client.post(
        "/api/v1/notebook/entries",
        json={"view": "M1", "title": "S6 check", "config_hash": cfg_hash, "observation": "Draft obs"},
    ).json()
    eid = created["id"]
    assert len(client.get("/api/v1/notebook/entries").json()["entries"]) == 1
    assert (
        client.put(f"/api/v1/notebook/entries/{eid}", json={"inference": "Updated inf"}).json()["inference"]
        == "Updated inf"
    )
    assert client.delete(f"/api/v1/notebook/entries/{eid}").json()["deleted"] is True
