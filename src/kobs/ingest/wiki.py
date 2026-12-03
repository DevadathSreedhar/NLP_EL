"""Kannada Wikipedia & Wikisource streaming ingestion and markup stripping."""

from __future__ import annotations

import bz2
import contextlib
import xml.etree.ElementTree as ET
from pathlib import Path

import mwparserfromhell
import orjson
import regex

from kobs.ingest.http_utils import make_http_client

_WIKI_TABLE_RE = regex.compile(r"\{\|.*?\|\}", regex.DOTALL)
_REF_TAG_RE = regex.compile(r"<ref[^>]*>.*?</ref>|<ref[^/]*/>", regex.DOTALL | regex.IGNORECASE)
_HTML_COMMENT_RE = regex.compile(r"<!--.*?-->", regex.DOTALL)
_CATEGORY_LINK_RE = regex.compile(
    r"\[\[(?:Category|ವರ್ಗ|File|ಚಿತ್ರ|Image|Media):[^\]]*\]\]", regex.IGNORECASE
)
_MULTI_NL_RE = regex.compile(r"\n{3,}")


def strip_wiki_markup(wikitext: str) -> str:
    """Strip MediaWiki templates, tables, refs, categories, and formatting to plain Kannada text."""
    if not wikitext:
        return ""
    text = _HTML_COMMENT_RE.sub(" ", wikitext)
    text = _REF_TAG_RE.sub(" ", text)
    text = _WIKI_TABLE_RE.sub("\n", text)
    text = _CATEGORY_LINK_RE.sub(" ", text)
    try:
        parsed = mwparserfromhell.parse(text)
        # Remove templates ({{...}}) and tags cleanly
        for tpl in list(parsed.filter_templates(recursive=False)):
            with contextlib.suppress(ValueError):
                parsed.remove(tpl)
        plain = parsed.strip_code(normalize=True, collapse=True)
    except Exception:
        plain = regex.sub(r"\{\{[^}]*\}\}", " ", text)
        plain = regex.sub(r"\[\[([^|\]]+\|)?([^\]]+)\]\]", r"\2", plain)
    plain = _MULTI_NL_RE.sub("\n\n", plain)
    return plain.strip()


def download_dump(url: str, dest_path: Path, user_agent: str, timeout: float = 120.0) -> Path:
    """Stream-download a compressed Wikimedia XML dump with resume/existing check."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    if dest_path.exists() and dest_path.stat().st_size > 1024:
        return dest_path

    with (
        make_http_client(user_agent=user_agent, timeout=timeout) as client,
        client.stream("GET", url) as resp,
    ):
        resp.raise_for_status()
        tmp_path = dest_path.with_suffix(dest_path.suffix + ".part")
        with tmp_path.open("wb") as fh:
            for chunk in resp.iter_bytes(chunk_size=1024 * 256):
                fh.write(chunk)
        tmp_path.replace(dest_path)
    return dest_path


def extract_mediawiki_bz2(
    bz2_path: Path,
    out_raw_txt: Path,
    out_docs_jsonl: Path,
    domain: str = "wiki",
    source_name: str = "Kannada Wikipedia",
    max_docs: int | None = None,
    min_chars: int = 80,
) -> dict[str, int]:
    """Stream-parse a MediaWiki pages-articles.xml.bz2 dump into plain text and doc JSONL."""
    out_raw_txt.parent.mkdir(parents=True, exist_ok=True)
    out_docs_jsonl.parent.mkdir(parents=True, exist_ok=True)

    doc_count = 0
    raw_tokens = 0
    skipped_redirect = 0

    with (
        bz2.BZ2File(bz2_path, "rb") as xml_stream,
        out_raw_txt.open("w", encoding="utf-8", newline="\n") as txt_fh,
        out_docs_jsonl.open("wb") as jsonl_fh,
    ):
        context = ET.iterparse(xml_stream, events=("end",))
        for _event, elem in context:
            tag = elem.tag.split("}")[-1]
            if tag != "page":
                continue

            ns_el = elem.find("./{*}ns")
            ns = ns_el.text.strip() if ns_el is not None and ns_el.text else ""
            if ns != "0":
                elem.clear()
                continue

            if elem.find("./{*}redirect") is not None:
                skipped_redirect += 1
                elem.clear()
                continue

            title_el = elem.find("./{*}title")
            id_el = elem.find("./{*}id")
            text_el = elem.find("./{*}revision/{*}text")

            title = title_el.text.strip() if title_el is not None and title_el.text else ""
            page_id = id_el.text.strip() if id_el is not None and id_el.text else str(doc_count)
            wikitext = text_el.text if text_el is not None and text_el.text else ""

            elem.clear()

            plain = strip_wiki_markup(wikitext)
            if len(plain) < min_chars:
                continue

            doc_id = f"{domain}_{page_id}"
            tokens = plain.split()
            raw_tokens += len(tokens)
            doc_count += 1

            txt_fh.write(f"===DOC {doc_id} {title}===\n{plain}\n\n")
            record = {
                "doc_id": doc_id,
                "domain": domain,
                "source": source_name,
                "url": f"https://kn.wikipedia.org/wiki/{title.replace(' ', '_')}"
                if domain == "wiki"
                else f"https://kn.wikisource.org/wiki/{title.replace(' ', '_')}",
                "title": title,
                "date": None,
                "section": "encyclopedia" if domain == "wiki" else "literature",
                "text": plain,
            }
            jsonl_fh.write(orjson.dumps(record) + b"\n")

            if max_docs is not None and doc_count >= max_docs:
                break

    return {
        "docs": doc_count,
        "raw_tokens": raw_tokens,
        "skipped_redirects": skipped_redirect,
    }


def ingest_wiki_via_hf_api(
    out_raw_txt: Path,
    out_docs_jsonl: Path,
    user_agent: str,
    max_docs: int | None = None,
    domain: str = "wiki",
) -> dict[str, int]:
    """Fallback: fetch Kannada Wikipedia pages via Wikimedia REST/Action API or HF datasets server."""
    out_raw_txt.parent.mkdir(parents=True, exist_ok=True)
    out_docs_jsonl.parent.mkdir(parents=True, exist_ok=True)

    # Use HuggingFace datasets-server rows API for wikimedia/wikipedia (20231101.kn) if dump unavailable
    doc_count = 0
    raw_tokens = 0
    offset = 0
    batch = 100
    target_docs = max_docs or 5000

    with (
        make_http_client(user_agent=user_agent, timeout=30.0) as client,
        out_raw_txt.open("w", encoding="utf-8", newline="\n") as txt_fh,
        out_docs_jsonl.open("wb") as jsonl_fh,
    ):
        while doc_count < target_docs:
            url = (
                "https://datasets-server.huggingface.co/rows"
                f"?dataset=wikimedia%2Fwikipedia&config=20231101.kn&split=train"
                f"&offset={offset}&length={min(batch, target_docs - doc_count)}"
            )
            resp = client.get(url)
            if resp.status_code != 200:
                break
            rows = resp.json().get("rows", [])
            if not rows:
                break
            for item in rows:
                row = item.get("row", {})
                text = (row.get("text") or "").strip()
                if len(text) < 80:
                    continue
                doc_id = f"{domain}_{row.get('id', doc_count)}"
                title = row.get("title", "")
                raw_tokens += len(text.split())
                doc_count += 1
                txt_fh.write(f"===DOC {doc_id} {title}===\n{text}\n\n")
                record = {
                    "doc_id": doc_id,
                    "domain": domain,
                    "source": "wikimedia/wikipedia (20231101.kn)",
                    "url": row.get("url", ""),
                    "title": title,
                    "date": None,
                    "section": "encyclopedia",
                    "text": text,
                }
                jsonl_fh.write(orjson.dumps(record) + b"\n")
            offset += len(rows)
            if len(rows) < batch:
                break

    return {"docs": doc_count, "raw_tokens": raw_tokens, "skipped_redirects": 0}
