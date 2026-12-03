"""FastAPI application factory for Kannada Corpus Observatory (/api/v1)."""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from kobs import __version__
from kobs.api.context import AppContext
from kobs.api.routers import analytics, corpus, pipeline

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)


def create_app(root_dir: Path | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    resolved_root = root_dir or Path.cwd()
    app = FastAPI(
        title="Kannada Corpus Observatory API",
        version=__version__,
        description="Reproducible Kannada corpus cleaning, statistics, morphology, and segmentation API.",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.ctx = AppContext(resolved_root)

    @app.get("/api/v1/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    app.include_router(pipeline.router, prefix="/api/v1")
    app.include_router(analytics.router, prefix="/api/v1")
    app.include_router(corpus.router, prefix="/api/v1")
    return app


app = create_app()
