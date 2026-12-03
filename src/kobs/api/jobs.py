"""In-process background job runner with Server-Sent Events (SSE) progress streaming."""

from __future__ import annotations

import asyncio
import threading
import uuid
from collections.abc import AsyncGenerator, Callable
from datetime import UTC, datetime
from typing import Any

import orjson
from pydantic import BaseModel, Field


class JobState(BaseModel):
    """Status snapshot for a background computation job."""

    job_id: str
    name: str
    status: LiteralStatus = "queued"
    progress: float = 0.0
    message: str = "Queued"
    result: Any = None
    error: str | None = None
    created_at: str
    updated_at: str
    events: list[dict[str, Any]] = Field(default_factory=list)


LiteralStatus = str


class JobManager:
    """Thread-backed background job runner with SSE event emission."""

    def __init__(self) -> None:
        self._jobs: dict[str, JobState] = {}
        self._lock = threading.Lock()

    def submit(
        self,
        name: str,
        fn: Callable[[Callable[[float, str], None]], Any],
    ) -> str:
        job_id = uuid.uuid4().hex[:12]
        now = datetime.now(UTC).isoformat()
        state = JobState(
            job_id=job_id,
            name=name,
            status="running",
            progress=0.0,
            message="Started",
            created_at=now,
            updated_at=now,
            events=[{"progress": 0.0, "message": "Started", "status": "running", "ts": now}],
        )
        with self._lock:
            self._jobs[job_id] = state

        def _report(progress: float, message: str) -> None:
            ts = datetime.now(UTC).isoformat()
            with self._lock:
                st = self._jobs[job_id]
                st.progress = max(0.0, min(1.0, progress))
                st.message = message
                st.updated_at = ts
                st.events.append(
                    {"progress": st.progress, "message": message, "status": st.status, "ts": ts}
                )

        def _worker() -> None:
            try:
                res = fn(_report)
                ts = datetime.now(UTC).isoformat()
                with self._lock:
                    st = self._jobs[job_id]
                    st.status = "completed"
                    st.progress = 1.0
                    st.message = "Completed"
                    st.result = res
                    st.updated_at = ts
                    st.events.append(
                        {"progress": 1.0, "message": "Completed", "status": "completed", "ts": ts}
                    )
            except Exception as exc:
                ts = datetime.now(UTC).isoformat()
                with self._lock:
                    st = self._jobs[job_id]
                    st.status = "failed"
                    st.error = str(exc)
                    st.message = f"Failed: {exc}"
                    st.updated_at = ts
                    st.events.append(
                        {"progress": st.progress, "message": st.message, "status": "failed", "ts": ts}
                    )

        thread = threading.Thread(target=_worker, daemon=True)
        thread.start()
        return job_id

    def get(self, job_id: str) -> JobState | None:
        with self._lock:
            st = self._jobs.get(job_id)
            return st.model_copy(deep=True) if st is not None else None

    async def stream_events(self, job_id: str) -> AsyncGenerator[str, None]:
        """Yield SSE formatted frames for ``job_id`` until completion or failure."""
        sent = 0
        while True:
            state = self.get(job_id)
            if state is None:
                err = orjson.dumps({"error": "Job not found"}).decode("utf-8")
                yield f"event: error\ndata: {err}\n\n"
                return
            while sent < len(state.events):
                ev = state.events[sent]
                payload = dict(ev)
                if state.status == "completed" and sent == len(state.events) - 1:
                    payload["result"] = state.result
                data_str = orjson.dumps(payload).decode("utf-8")
                yield f"event: progress\ndata: {data_str}\n\n"
                sent += 1
            if state.status in ("completed", "failed"):
                return
            await asyncio.sleep(0.1)
