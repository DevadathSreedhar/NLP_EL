"""Polite, robots.txt-compliant, resumable Kannada news crawler using trafilatura."""

from __future__ import annotations

import hashlib
import sqlite3
import time
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
import orjson
import trafilatura
from bs4 import BeautifulSoup

from kobs.ingest.http_utils import make_http_client


def _init_crawl_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS crawl_urls (
            url TEXT PRIMARY KEY,
            site TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            http_status INTEGER,
            doc_id TEXT,
            token_count INTEGER DEFAULT 0,
            updated_at TEXT
        )
        """
    )
    conn.commit()
    return conn


def _load_robots(base_url: str, client: httpx.Client) -> RobotFileParser:
    parsed = urlparse(base_url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    rp = RobotFileParser()
    rp.set_url(robots_url)
    try:
        resp = client.get(robots_url, timeout=10.0)
        if resp.status_code == 200:
            rp.parse(resp.text.splitlines())
        else:
            rp.allow_all = True
    except Exception:
        rp.allow_all = True
    return rp


def _is_likely_article_url(url: str) -> bool:
    low = url.lower()
    bad_parts = (
        "/tag/", "/tags/", "/topic/", "/topics/", "/author/", "/epaper",
        "/login", "/signup", "/subscribe", "/video", "/videos", "/photo",
        "/photos", "/gallery", "/podcast", "/live-tv", "/about", "/contact",
        "/privacy", "/terms", "mailto:", "javascript:", "#",
    )
    if any(b in low for b in bad_parts):
        return False
    # Favor deep paths (articles usually have >=2 path segments or numeric/article IDs)
    path = urlparse(url).path.strip("/")
    return path.count("/") >= 1 or any(ch.isdigit() for ch in path)


def _discover_urls_from_sitemap_or_page(
    site_name: str,
    base_url: str,
    feeds: list[str],
    client: httpx.Client,
    rp: RobotFileParser,
    user_agent: str,
    max_discover: int = 4000,
) -> list[str]:
    discovered: list[str] = []
    seen: set[str] = set()
    parsed_base = urlparse(base_url)
    domain = parsed_base.netloc

    def _add(u: str) -> None:
        if u in seen or len(discovered) >= max_discover:
            return
        pu = urlparse(u)
        if pu.scheme not in ("http", "https") or pu.netloc != domain:
            return
        if any(ext in pu.path.lower() for ext in (".jpg", ".jpeg", ".png", ".webp", ".pdf", ".mp4", ".css", ".js")):
            return
        if not _is_likely_article_url(u):
            return
        if rp.can_fetch(user_agent, u):
            seen.add(u)
            discovered.append(u)

    # Try RSS / sitemap feeds first, then /sitemap.xml and base_url links
    candidates = [*feeds, f"{parsed_base.scheme}://{domain}/sitemap.xml", base_url]
    for feed_url in candidates:
        if len(discovered) >= max_discover:
            break
        if not rp.can_fetch(user_agent, feed_url):
            continue
        try:
            resp = client.get(feed_url, timeout=15.0)
            if resp.status_code != 200:
                continue
            ct = resp.headers.get("content-type", "").lower()
            body = resp.text
            if "xml" in ct or body.lstrip().startswith("<?xml"):
                try:
                    root = ET.fromstring(body)
                    for loc in root.iter():
                        if loc.tag.endswith(("loc", "link")) and loc.text:
                            u = loc.text.strip()
                            if u.endswith(".xml") and len(discovered) < max_discover:
                                try:
                                    sub = client.get(u, timeout=15.0)
                                    if sub.status_code == 200:
                                        sub_root = ET.fromstring(sub.text)
                                        for sloc in sub_root.iter():
                                            if sloc.tag.endswith("loc") and sloc.text:
                                                _add(sloc.text.strip())
                                except Exception:
                                    pass
                            else:
                                _add(u)
                except ET.ParseError:
                    pass
            else:
                soup = BeautifulSoup(body, "lxml")
                section_pages: list[str] = []
                for a_tag in soup.find_all("a", href=True):
                    href = str(a_tag["href"]).strip()
                    abs_url = urljoin(feed_url, href)
                    _add(abs_url)
                    pu = urlparse(abs_url)
                    if (
                        pu.netloc == domain
                        and abs_url != feed_url
                        and len(section_pages) < 12
                        and pu.path.count("/") in (1, 2)
                        and not any(x in abs_url.lower() for x in ("login", "epaper", "video", "photo"))
                    ):
                        section_pages.append(abs_url)
                # Follow up to 12 section pages 1 hop deep to discover rich article URLs
                for sec_url in section_pages:
                    if len(discovered) >= max_discover:
                        break
                    if not rp.can_fetch(user_agent, sec_url):
                        continue
                    try:
                        sresp = client.get(sec_url, timeout=12.0)
                        if sresp.status_code == 200:
                            ssoup = BeautifulSoup(sresp.text, "lxml")
                            for a_tag in ssoup.find_all("a", href=True):
                                _add(urljoin(sec_url, str(a_tag["href"]).strip()))
                    except Exception:
                        continue
        except Exception:
            continue

    return discovered


def ingest_news(
    raw_dir: Path,
    interim_dir: Path,
    sites: list[dict],
    user_agent: str,
    delay_seconds: float = 1.5,
    target_tokens: int = 3_000_000,
    max_pages_total: int | None = None,
) -> dict[str, int | str]:
    """Resumable polite news crawl with trafilatura extraction."""
    news_raw_dir = raw_dir / "news"
    news_raw_dir.mkdir(parents=True, exist_ok=True)
    out_raw_txt = news_raw_dir / "news_raw.txt"
    out_docs_jsonl = interim_dir / "news" / "docs.jsonl"
    out_docs_jsonl.parent.mkdir(parents=True, exist_ok=True)

    db_path = news_raw_dir / "crawl_state.sqlite"
    conn = _init_crawl_db(db_path)

    doc_count = 0
    total_tokens = 0

    # Count any previously crawled docs if resuming
    if out_docs_jsonl.exists():
        with out_docs_jsonl.open("rb") as fh:
            for line in fh:
                if line.strip():
                    rec = orjson.loads(line)
                    doc_count += 1
                    total_tokens += len((rec.get("text") or "").split())

    with (
        make_http_client(user_agent=user_agent, timeout=20.0) as client,
        out_raw_txt.open("a", encoding="utf-8", newline="\n") as txt_fh,
        out_docs_jsonl.open("ab") as jsonl_fh,
    ):
        robots_cache: dict[str, RobotFileParser] = {}
        for site in sites:
            site_name = site["name"]
            base_url = site["base_url"]
            feeds = site.get("sitemap_or_feeds", [])
            rp = _load_robots(base_url, client)
            robots_cache[site_name] = rp
            urls = _discover_urls_from_sitemap_or_page(
                site_name, base_url, feeds, client, rp, user_agent,
                max_discover=max_pages_total or 2500,
            )
            now = datetime.now(UTC).isoformat()
            for u in urls:
                conn.execute(
                    "INSERT OR IGNORE INTO crawl_urls (url, site, status, updated_at) VALUES (?, ?, 'pending', ?)",
                    (u, site_name, now),
                )
            conn.commit()

        # Fetch pending URLs (randomized/interleaved across sites for balanced coverage)
        cur = conn.execute("SELECT url, site FROM crawl_urls WHERE status = 'pending' ORDER BY RANDOM()")
        pending = cur.fetchall()

        fetched_this_run = 0
        for url, site_name in pending:
            if total_tokens >= target_tokens:
                break
            if max_pages_total is not None and fetched_this_run >= max_pages_total:
                break

            rp = robots_cache.get(site_name)
            if rp is not None and not rp.can_fetch(user_agent, url):
                conn.execute(
                    "UPDATE crawl_urls SET status='disallowed', updated_at=? WHERE url=?",
                    (datetime.now(UTC).isoformat(), url),
                )
                conn.commit()
                continue

            time.sleep(delay_seconds)
            fetched_this_run += 1
            try:
                resp = client.get(url)
                if resp.status_code != 200:
                    conn.execute(
                        "UPDATE crawl_urls SET status='http_error', http_status=?, updated_at=? WHERE url=?",
                        (resp.status_code, datetime.now(UTC).isoformat(), url),
                    )
                    conn.commit()
                    continue

                extracted = trafilatura.bare_extraction(
                    resp.text,
                    url=url,
                    include_comments=False,
                    include_tables=False,
                    favor_precision=True,
                )
                text = (extracted.get("text") if isinstance(extracted, dict) else getattr(extracted, "text", None)) or ""
                text = text.strip()
                # Require meaningful Kannada content
                kn_chars = sum(1 for ch in text if "\u0c80" <= ch <= "\u0cff")
                if len(text) < 120 or kn_chars < 60:
                    conn.execute(
                        "UPDATE crawl_urls SET status='skipped_short_or_non_kn', http_status=200, updated_at=? WHERE url=?",
                        (datetime.now(UTC).isoformat(), url),
                    )
                    conn.commit()
                    continue

                doc_id = f"news_{hashlib.sha1(url.encode('utf-8')).hexdigest()[:12]}"
                title = (
                    (extracted.get("title") if isinstance(extracted, dict) else getattr(extracted, "title", None))
                    or ""
                )
                date = (
                    (extracted.get("date") if isinstance(extracted, dict) else getattr(extracted, "date", None))
                    or None
                )
                toks = len(text.split())
                total_tokens += toks
                doc_count += 1

                txt_fh.write(f"===DOC {doc_id} {title}===\n{text}\n\n")
                record = {
                    "doc_id": doc_id,
                    "domain": "news",
                    "source": site_name,
                    "url": url,
                    "title": title,
                    "date": date,
                    "section": urlparse(url).path.strip("/").split("/")[0] if "/" in urlparse(url).path else "news",
                    "text": text,
                }
                jsonl_fh.write(orjson.dumps(record) + b"\n")
                conn.execute(
                    "UPDATE crawl_urls SET status='done', http_status=200, doc_id=?, token_count=?, updated_at=? WHERE url=?",
                    (doc_id, toks, datetime.now(UTC).isoformat(), url),
                )
                conn.commit()
            except Exception:
                conn.execute(
                    "UPDATE crawl_urls SET status='error', updated_at=? WHERE url=?",
                    (datetime.now(UTC).isoformat(), url),
                )
                conn.commit()

    conn.close()
    return {
        "source_file": str(out_raw_txt),
        "docs_jsonl": str(out_docs_jsonl),
        "docs": doc_count,
        "raw_tokens": total_tokens,
    }
