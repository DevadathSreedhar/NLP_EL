"""Kannada Wikisource public-domain literary corpus ingestion."""

from __future__ import annotations

from pathlib import Path

import orjson

from kobs.ingest.http_utils import make_http_client
from kobs.ingest.wiki import download_dump, extract_mediawiki_bz2


def _ingest_wikisource_via_api(
    out_raw_txt: Path,
    out_docs_jsonl: Path,
    user_agent: str,
    max_docs: int = 100,
) -> dict[str, int]:
    """Fetch public-domain Kannada Wikisource pages via MediaWiki Action API."""
    out_raw_txt.parent.mkdir(parents=True, exist_ok=True)
    out_docs_jsonl.parent.mkdir(parents=True, exist_ok=True)

    doc_count = 0
    raw_tokens = 0
    gapcontinue: str | None = None

    with (
        make_http_client(user_agent=user_agent, timeout=30.0) as client,
        out_raw_txt.open("w", encoding="utf-8", newline="\n") as txt_fh,
        out_docs_jsonl.open("wb") as jsonl_fh,
    ):
        while doc_count < max_docs:
            params: dict[str, str | int] = {
                "action": "query",
                "generator": "allpages",
                "gapnamespace": 0,
                "gaplimit": min(20, max_docs - doc_count),
                "prop": "extracts",
                "explaintext": 1,
                "exlimit": "max",
                "format": "json",
            }
            if gapcontinue:
                params["gapcontinue"] = gapcontinue
            resp = client.get("https://kn.wikisource.org/w/api.php", params=params)
            if resp.status_code != 200:
                break
            data = resp.json()
            pages = data.get("query", {}).get("pages", {})
            if not pages:
                break
            for page_id, page in pages.items():
                text = (page.get("extract") or "").strip()
                if len(text) < 80:
                    continue
                title = page.get("title", "")
                doc_id = f"lit_{page_id}"
                raw_tokens += len(text.split())
                doc_count += 1
                txt_fh.write(f"===DOC {doc_id} {title}===\n{text}\n\n")
                record = {
                    "doc_id": doc_id,
                    "domain": "lit",
                    "source": "Kannada Wikisource",
                    "url": f"https://kn.wikisource.org/wiki/{title.replace(' ', '_')}",
                    "title": title,
                    "date": None,
                    "section": "literature",
                    "text": text,
                }
                jsonl_fh.write(orjson.dumps(record) + b"\n")
                if doc_count >= max_docs:
                    break
            cont = data.get("continue", {}).get("gapcontinue")
            if not cont:
                break
            gapcontinue = str(cont)

    return {"docs": doc_count, "raw_tokens": raw_tokens, "skipped_redirects": 0}


def ingest_literature(
    raw_dir: Path,
    interim_dir: Path,
    dump_url: str,
    user_agent: str,
    max_docs: int | None = None,
) -> dict[str, int | str]:
    """Download and extract Kannada Wikisource articles as the `lit` register domain."""
    out_raw_txt = raw_dir / "lit" / "lit_raw.txt"
    out_docs_jsonl = interim_dir / "lit" / "docs.jsonl"

    if max_docs is not None and max_docs <= 500:
        stats = _ingest_wikisource_via_api(
            out_raw_txt, out_docs_jsonl, user_agent=user_agent, max_docs=max_docs
        )
        return {
            "source_file": str(out_raw_txt),
            "docs_jsonl": str(out_docs_jsonl),
            **stats,
        }

    bz2_path = raw_dir / "lit" / "knwikisource-latest-pages-articles.xml.bz2"
    download_dump(dump_url, bz2_path, user_agent=user_agent)

    stats = extract_mediawiki_bz2(
        bz2_path=bz2_path,
        out_raw_txt=out_raw_txt,
        out_docs_jsonl=out_docs_jsonl,
        domain="lit",
        source_name="Kannada Wikisource",
        max_docs=max_docs,
        min_chars=80,
    )
    return {
        "source_file": str(out_raw_txt),
        "docs_jsonl": str(out_docs_jsonl),
        **stats,
    }
