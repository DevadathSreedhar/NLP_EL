"""Shared HTTP client factory forcing IPv4 transport to avoid dual-stack stalls."""

from __future__ import annotations

import httpx


def make_http_client(
    user_agent: str,
    timeout: float = 30.0,
    follow_redirects: bool = True,
) -> httpx.Client:
    """Create an httpx.Client pinned to IPv4 (0.0.0.0) with retries."""
    transport = httpx.HTTPTransport(local_address="0.0.0.0", retries=2)
    return httpx.Client(
        transport=transport,
        follow_redirects=follow_redirects,
        timeout=timeout,
        headers={"User-Agent": user_agent},
    )
