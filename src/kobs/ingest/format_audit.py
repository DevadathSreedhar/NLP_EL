"""Raw file format audit (file, charset-normalizer, BOM, CRLF/LF/NUL) and conversion."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import orjson
import regex
from charset_normalizer import from_bytes
from pydantic import BaseModel

_KANNADA_CHAR_RE = regex.compile(r"[\u0c80-\u0cff]")
_ASCII_LETTER_RE = regex.compile(r"[A-Za-z]")
# Nudi/Baraha legacy ASCII Kannada typically mixes high-bit Latin-1 / weird symbols & case inside words
_NUDI_SIGNATURE_RE = regex.compile(r"(?:À|£À|gÀ|vÀ|\u00b8À|AiÀÄ|ªÀ|PÀ|¢|Ã|È|Ê|Ë|Ì|Í|Î|Ï)")
_BARAHA_WEIRD_BIGRAM_RE = regex.compile(r"[a-z][A-Z][a-z]|[A-Z]{2,}[a-z]|[a-z][~^`|\\][a-z]")


def _find_tool(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    candidates = [
        Path(rf"C:\Program Files\Git\usr\bin\{name}.exe"),
        Path(rf"C:\mingw64\bin\{name}.exe"),
        Path(rf"C:\msys64\usr\bin\{name}.exe"),
    ]
    for cand in candidates:
        if cand.exists():
            return str(cand)
    return None


class FileAuditMetrics(BaseModel):
    """Encoding and line-ending audit snapshot for a single file."""

    file_mime_encoding: str
    charset_normalizer_encoding: str | None
    charset_normalizer_confidence: float | None
    has_bom: bool
    bom_type: str | None
    crlf_count: int
    cr_count: int
    lf_count: int
    nul_bytes: int
    byte_size: int
    sha256: str


class FormatAuditRecord(BaseModel):
    """Before-and-after format audit entry with reproducible shell commands."""

    domain: str
    raw_path: str
    normalized_path: str
    before: FileAuditMetrics
    after: FileAuditMetrics
    commands_run: list[str]
    audited_at: str


class LegacyExclusionRecord(BaseModel):
    """Record of a document excluded due to legacy ASCII Kannada encoding (Nudi/Baraha)."""

    domain: str
    doc_id: str
    reason: str
    latin_ratio: float
    kannada_chars: int
    sample_snippet: str


def detect_bom(raw_bytes: bytes) -> tuple[bool, str | None]:
    """Detect UTF BOM signatures."""
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        return True, "UTF-8-BOM"
    if raw_bytes.startswith(b"\xff\xfe\x00\x00"):
        return True, "UTF-32-LE"
    if raw_bytes.startswith(b"\x00\x00\xfe\xff"):
        return True, "UTF-32-BE"
    if raw_bytes.startswith(b"\xff\xfe"):
        return True, "UTF-16-LE"
    if raw_bytes.startswith(b"\xfe\xff"):
        return True, "UTF-16-BE"
    return False, None


def _utf8_safe_prefix(data: bytes, limit: int) -> bytes:
    """Slice ``data`` up to ``limit`` bytes without splitting a multi-byte UTF-8 character."""
    if len(data) <= limit:
        return data
    end = limit
    while end > 0 and (data[end] & 0xC0) == 0x80:
        end -= 1
    return data[:end]


def run_file_mime_encoding(path: Path) -> str:
    """Run ``file -b --mime-encoding`` on ``path`` if available, else UTF-8-safe check."""
    file_bin = _find_tool("file")
    if file_bin:
        try:
            proc = subprocess.run(
                [file_bin, "-b", "--mime-encoding", str(path)],
                capture_output=True,
                text=True,
                check=False,
                timeout=15,
            )
            out = proc.stdout.strip().lower()
            if proc.returncode == 0 and out and "fatal error" not in out:
                return out
        except OSError:
            pass
    data = path.read_bytes()
    if b"\x00" in data:
        return "binary"
    try:
        data.decode("ascii")
        return "us-ascii"
    except UnicodeDecodeError:
        pass
    try:
        data.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        return "unknown-8bit"


def inspect_file_metrics(path: Path) -> FileAuditMetrics:
    """Measure encoding, BOM, line-ending counts, NUL bytes, and SHA-256 of a file."""
    data = path.read_bytes()
    has_bom, bom_type = detect_bom(data)
    crlf = data.count(b"\r\n")
    # Standalone CR (not part of CRLF)
    cr_only = data.count(b"\r") - crlf
    lf_only = data.count(b"\n") - crlf
    nul_bytes = data.count(b"\x00")
    sha = hashlib.sha256(data).hexdigest()

    cn_best = from_bytes(_utf8_safe_prefix(data, 200_000)).best()
    cn_enc = cn_best.encoding if cn_best else None
    cn_conf = float(1.0 - cn_best.chaos) if cn_best else None

    mime_enc = run_file_mime_encoding(path)
    return FileAuditMetrics(
        file_mime_encoding=mime_enc,
        charset_normalizer_encoding=cn_enc,
        charset_normalizer_confidence=cn_conf,
        has_bom=has_bom,
        bom_type=bom_type,
        crlf_count=crlf,
        cr_count=max(0, cr_only),
        lf_count=max(0, lf_only),
        nul_bytes=nul_bytes,
        byte_size=len(data),
        sha256=sha,
    )


def normalize_file_format(
    raw_path: Path,
    out_path: Path,
    domain: str,
    rules_doc_path: Path | None = None,
) -> FormatAuditRecord:
    """Audit ``raw_path``, convert to UTF-8 + LF without BOM/NUL, and re-audit ``out_path``."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    before = inspect_file_metrics(raw_path)
    commands: list[str] = [f"file -b --mime-encoding {raw_path.as_posix()}  # -> {before.file_mime_encoding}"]

    raw_bytes = raw_path.read_bytes()
    src_encoding = "utf-8"
    if before.bom_type == "UTF-16-LE":
        src_encoding = "UTF-16LE"
    elif before.bom_type == "UTF-16-BE":
        src_encoding = "UTF-16BE"
    elif before.file_mime_encoding not in ("utf-8", "us-ascii", "unknown-8bit", "binary"):
        src_encoding = before.file_mime_encoding
    elif before.charset_normalizer_encoding and before.charset_normalizer_encoding.lower() not in (
        "utf_8",
        "utf-8",
        "ascii",
    ):
        src_encoding = before.charset_normalizer_encoding

    iconv_bin = _find_tool("iconv")
    dos2unix_bin = _find_tool("dos2unix")

    # Step 1: Convert encoding to UTF-8 (use iconv if non-UTF-8 and binary exists, else Python)
    if src_encoding.lower() not in ("utf-8", "utf_8", "us-ascii", "ascii"):
        commands.append(f"iconv -f {src_encoding} -t UTF-8 {raw_path.as_posix()} > {out_path.as_posix()}")
        if iconv_bin:
            proc = subprocess.run(
                [iconv_bin, "-f", src_encoding, "-t", "UTF-8", str(raw_path)],
                capture_output=True,
                check=False,
            )
            if proc.returncode == 0:
                text = proc.stdout.decode("utf-8", errors="replace")
            else:
                text = raw_bytes.decode(src_encoding, errors="replace")
        else:
            text = raw_bytes.decode(src_encoding, errors="replace")
    else:
        text = raw_bytes.decode("utf-8", errors="replace")

    # Strip BOM & NUL bytes
    if text.startswith("\ufeff"):
        text = text.lstrip("\ufeff")
        commands.append(f"sed -i '1s/^\\xEF\\xBB\\xBF//' {out_path.as_posix()}")
    if "\x00" in text:
        text = text.replace("\x00", "")
        commands.append(f"tr -d '\\000' < {raw_path.as_posix()} > {out_path.as_posix()}")

    # Step 2: Line endings CRLF/CR -> LF
    if before.crlf_count > 0 or before.cr_count > 0:
        commands.append(f"dos2unix {out_path.as_posix()}")
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    out_path.write_bytes(text.encode("utf-8"))
    if dos2unix_bin and (before.crlf_count > 0 or before.cr_count > 0):
        subprocess.run([dos2unix_bin, "-q", str(out_path)], check=False)

    after = inspect_file_metrics(out_path)
    commands.append(f"file -b --mime-encoding {out_path.as_posix()}  # -> {after.file_mime_encoding}")

    record = FormatAuditRecord(
        domain=domain,
        raw_path=str(raw_path),
        normalized_path=str(out_path),
        before=before,
        after=after,
        commands_run=commands,
        audited_at=datetime.now(UTC).isoformat(),
    )

    if rules_doc_path is not None:
        append_audit_to_cleaning_rules(record, rules_doc_path)

    return record


def append_audit_to_cleaning_rules(record: FormatAuditRecord, rules_doc_path: Path) -> None:
    """Append shell-equivalent format conversion log to docs/CLEANING_RULES.md."""
    rules_doc_path.parent.mkdir(parents=True, exist_ok=True)
    if not rules_doc_path.exists():
        rules_doc_path.write_text("# Cleaning Rules & Format Conversion Log\n\n", encoding="utf-8")

    lines = [
        f"\n## Format Audit: `{record.domain}` ({record.audited_at})",
        f"- Raw: `{record.raw_path}` ({record.before.byte_size:,} bytes, `{record.before.file_mime_encoding}`, CRLF={record.before.crlf_count}, BOM={record.before.bom_type})",
        f"- Normalized: `{record.normalized_path}` ({record.after.byte_size:,} bytes, `{record.after.file_mime_encoding}`, CRLF={record.after.crlf_count}, NUL={record.after.nul_bytes})",
        "```bash",
        *record.commands_run,
        "```",
    ]
    with rules_doc_path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")


def is_legacy_ascii_kannada(text: str) -> tuple[bool, float, str]:
    """Detect Nudi/Baraha-style legacy ASCII-encoded Kannada gibberish.

    Criteria:
    - Zero Kannada Unicode block characters (U+0C80..U+0CFF).
    - Meaningful text length (>= 20 non-whitespace chars).
    - Either Nudi Latin-1 mojibake signatures (À, £À, gÀ, vÀ, AiÀÄ...)
      OR high Latin-letter ratio (>= 0.50) paired with dense mixed-case/symbol bigrams
      characteristic of Baraha/Nudi ASCII encodings (not normal English prose).
    """
    stripped = text.strip()
    if len(stripped) < 20:
        return False, 0.0, ""

    kn_count = len(_KANNADA_CHAR_RE.findall(stripped))
    if kn_count > 0:
        return False, 0.0, ""

    non_ws = sum(1 for ch in stripped if not ch.isspace())
    latin_count = len(_ASCII_LETTER_RE.findall(stripped))
    latin_ratio = (latin_count / non_ws) if non_ws > 0 else 0.0

    nudi_hits = len(_NUDI_SIGNATURE_RE.findall(stripped))
    if nudi_hits >= 3:
        return True, latin_ratio, f"nudi_latin1_signature (hits={nudi_hits})"

    weird_bigrams = len(_BARAHA_WEIRD_BIGRAM_RE.findall(stripped))
    word_count = max(1, len(stripped.split()))
    if latin_ratio >= 0.50 and (weird_bigrams / word_count) >= 0.25:
        return True, latin_ratio, f"baraha_ascii_bigrams (ratio={weird_bigrams / word_count:.2f})"

    return False, latin_ratio, ""


def save_audit_log(records: list[FormatAuditRecord], out_path: Path) -> None:
    """Persist format audit records as JSON."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = [r.model_dump() for r in records]
    out_path.write_bytes(orjson.dumps(payload, option=orjson.OPT_INDENT_2))
