"""Tests for format_audit (file/iconv/dos2unix), legacy ASCII detection, and wiki extraction."""

from __future__ import annotations

import bz2
from pathlib import Path

from kobs.ingest.format_audit import (
    inspect_file_metrics,
    is_legacy_ascii_kannada,
    normalize_file_format,
)
from kobs.ingest.news import _is_likely_article_url
from kobs.ingest.wiki import extract_mediawiki_bz2, strip_wiki_markup


def test_format_audit_converts_utf16le_bom_crlf_and_nul(tmp_path: Path) -> None:
    raw = tmp_path / "dirty_utf16.txt"
    out = tmp_path / "clean_utf8.txt"
    rules = tmp_path / "CLEANING_RULES.md"

    text = "ಕನ್ನಡ ಭಾಷೆ\r\nಕರ್ನಾಟಕ ರಾಜ್ಯ\r\n"
    payload = b"\xff\xfe" + text.encode("utf-16-le") + b"\x00\x00"
    raw.write_bytes(payload)

    rec = normalize_file_format(raw, out, domain="test_utf16", rules_doc_path=rules)
    assert rec.before.has_bom is True
    assert rec.before.bom_type == "UTF-16-LE"
    assert rec.after.has_bom is False
    assert rec.after.crlf_count == 0
    assert rec.after.cr_count == 0
    assert rec.after.nul_bytes == 0
    assert rec.after.file_mime_encoding in ("utf-8", "us-ascii")
    assert out.read_text(encoding="utf-8") == "ಕನ್ನಡ ಭಾಷೆ\nಕರ್ನಾಟಕ ರಾಜ್ಯ\n"
    assert rules.exists() and "iconv" in rules.read_text(encoding="utf-8")


def test_format_audit_converts_utf8_bom_crlf(tmp_path: Path) -> None:
    raw = tmp_path / "bom_crlf.txt"
    out = tmp_path / "clean.txt"
    raw.write_bytes(b"\xef\xbb\xbf\xe0\xb2\x95\xe0\xb2\xa8\xe0\xb3\x8d\xe0\xb2\xa8\xe0\xb2\xa1\r\n")

    rec = normalize_file_format(raw, out, domain="test_utf8_bom")
    assert rec.before.has_bom is True
    assert rec.before.crlf_count == 1
    assert rec.after.has_bom is False
    assert rec.after.crlf_count == 0
    assert rec.after.file_mime_encoding == "utf-8"
    assert out.read_text(encoding="utf-8") == "ಕನ್ನಡ\n"


def test_legacy_ascii_kannada_detection() -> None:
    nudi_sample = "PÀ£ÀßqÀ ¨sÁµÉAiÀÄ°è AiÀiÁªÀÅzÉÃ vÉÆAzÀgÉ E®è vÀAvÀæeÁÕ£À ¨É¼ÉAiÀÄÄwÛzÉ."
    flagged, _ratio, reason = is_legacy_ascii_kannada(nudi_sample)
    assert flagged is True
    assert "nudi" in reason

    english = "Natural language processing for Dravidian languages has grown rapidly in recent years."
    flagged_en, _, _ = is_legacy_ascii_kannada(english)
    assert flagged_en is False

    kannada = "ಕನ್ನಡ ಭಾಷೆ ಭಾರತದ ಪ್ರಾಚೀನ ದ್ರಾವಿಡ ಭಾಷೆಗಳಲ್ಲಿ ಒಂದಾಗಿದೆ."
    flagged_kn, _, _ = is_legacy_ascii_kannada(kannada)
    assert flagged_kn is False


def test_wiki_markup_strip_and_bz2_extract(tmp_path: Path) -> None:
    xml_doc = """<mediawiki xmlns="http://www.mediawiki.org/xml/export-0.10/">
  <page>
    <title>ಕರ್ನಾಟಕ</title>
    <ns>0</ns>
    <id>101</id>
    <revision>
      <text>{{Infobox state|name=Karnataka}}
'''ಕರ್ನಾಟಕ''' ಭಾರತದ ದಕ್ಷಿಣ ಭಾಗದ ಪ್ರಮುಖ ರಾಜ್ಯವಾಗಿದೆ.<ref>ಉಲ್ಲೇಖ 1</ref>
{| class="wikitable"
| ಜಿಲ್ಲೆಗಳು || 31
|}
[[ವರ್ಗ:ಭಾರತದ ರಾಜ್ಯಗಳು]]
[[ಬೆಂಗಳೂರು]] ರಾಜ್ಯದ ರಾಜಧಾನಿ ಆಗಿದೆ ಮತ್ತು ಕನ್ನಡ ಇಲ್ಲಿನ ಆಡಳಿತ ಭಾಷೆಯಾಗಿದೆ.</text>
    </revision>
  </page>
  <page>
    <title>ಮರುನಿರ್ದೇಶನ</title>
    <ns>0</ns>
    <id>102</id>
    <redirect title="ಕರ್ನಾಟಕ" />
    <revision><text>#REDIRECT [[ಕರ್ನಾಟಕ]]</text></revision>
  </page>
</mediawiki>"""
    bz2_path = tmp_path / "test.xml.bz2"
    bz2_path.write_bytes(bz2.compress(xml_doc.encode("utf-8")))

    out_txt = tmp_path / "wiki_raw.txt"
    out_jsonl = tmp_path / "docs.jsonl"
    stats = extract_mediawiki_bz2(bz2_path, out_txt, out_jsonl, min_chars=20)
    assert stats["docs"] == 1
    assert stats["skipped_redirects"] == 1
    content = out_txt.read_text(encoding="utf-8")
    assert "ಕರ್ನಾಟಕ" in content
    assert "Infobox" not in content
    assert "wikitable" not in content
    assert "ಉಲ್ಲೇಖ" not in content

    plain = strip_wiki_markup("{{cite|a=b}} ಕನ್ನಡ [[ಸಾಹಿತ್ಯ|Literature]]<!-- hide -->")
    assert "ಕನ್ನಡ" in plain and "cite" not in plain and "hide" not in plain


def test_news_article_url_filter() -> None:
    assert _is_likely_article_url("https://www.prajavani.net/news/karnataka-news/article-123")
    assert not _is_likely_article_url("https://www.prajavani.net/tag/karnataka")
    assert not _is_likely_article_url("https://www.prajavani.net/epaper")


def test_normalized_interim_files_are_utf8_lf() -> None:
    interim_dir = Path(__file__).resolve().parents[1] / "data" / "interim"
    if not interim_dir.exists():
        return
    for norm_file in interim_dir.glob("*/*_norm.txt"):
        if norm_file.stat().st_size == 0:
            continue
        metrics = inspect_file_metrics(norm_file)
        assert metrics.file_mime_encoding in ("utf-8", "us-ascii")
        assert metrics.crlf_count == 0
        assert metrics.cr_count == 0
        assert metrics.nul_bytes == 0
        assert metrics.has_bom is False
