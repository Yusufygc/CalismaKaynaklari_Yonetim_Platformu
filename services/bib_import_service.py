"""BibTeX (.bib) ve RIS (.ris) kaynakca dosyalarini harici bagimlilik olmadan ayristirir."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from pdfkit.api import extract_doi

_ENTRY_START = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,")
_FIELD_NAME = re.compile(r"([a-zA-Z_][\w\-]*)\s*=\s*")
_YEAR_RE = re.compile(r"\b(1[5-9]\d{2}|20\d{2})\b")
_RIS_LINE = re.compile(r"^([A-Z][A-Z0-9])\s{1,2}-\s?(.*)$")
_SKIP_TYPES = {"string", "preamble", "comment"}


@dataclass
class BibEntry:
    title: str
    authors: list[str] = field(default_factory=list)
    year: int | None = None
    venue: str | None = None
    doi: str | None = None
    url: str | None = None
    abstract: str | None = None
    tags: list[str] = field(default_factory=list)

    def to_metadata(self) -> dict:
        raw = {
            "authors": self.authors,
            "year": self.year,
            "venue": self.venue,
            "doi": self.doi,
            "abstract": self.abstract,
            "source": "bibtex_ris",
        }
        return {k: v for k, v in raw.items() if v not in (None, "", [])}


def _strip_braces(value: str) -> str:
    return " ".join(value.replace("{", "").replace("}", "").split())


def _parse_year(raw: str | None) -> int | None:
    match = _YEAR_RE.search(raw or "")
    return int(match.group(0)) if match else None


def _normalize_author(raw: str) -> str:
    clean = _strip_braces(raw).strip()
    if "," in clean:
        parts = [p.strip() for p in clean.split(",", 1)]
        if len(parts) == 2 and parts[1]:
            return f"{parts[1]} {parts[0]}"
    return clean


def _read_braced(text: str, pos: int) -> tuple[str, int]:
    depth = 1
    end = pos + 1
    while end < len(text) and depth > 0:
        ch = text[end]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        end += 1
    return text[pos + 1 : end - 1], end


def _read_quoted(text: str, pos: int) -> tuple[str, int]:
    end = pos + 1
    while end < len(text):
        if text[end] == '"' and text[end - 1] != "\\":
            return text[pos + 1 : end], end + 1
        end += 1
    return text[pos + 1 :], end


def _read_value(text: str, pos: int) -> tuple[str, int]:
    if pos >= len(text):
        return "", pos
    ch = text[pos]
    if ch == "{":
        return _read_braced(text, pos)
    if ch == '"':
        return _read_quoted(text, pos)
    end = pos
    while end < len(text) and text[end] not in ",}\r\n":
        end += 1
    return text[pos:end].strip(), end


def _parse_fields(body: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    pos = 0
    while pos < len(body):
        match = _FIELD_NAME.search(body, pos)
        if match is None:
            break
        key = match.group(1).lower()
        value, pos = _read_value(body, match.end())
        fields[key] = value
        while pos < len(body) and body[pos] in " \t\r\n,":
            pos += 1
    return fields


def _first_nonempty(mapping: dict[str, str], *keys: str) -> str:
    for key in keys:
        value = _strip_braces(mapping.get(key) or "")
        if value:
            return value
    return ""


def _split_authors(raw: str) -> list[str]:
    return [name for name in (_normalize_author(a) for a in re.split(r"\s+and\s+", raw, flags=re.IGNORECASE)) if name]


def _split_keywords(raw: str) -> list[str]:
    return [k.strip() for k in re.split(r"[,;]", _strip_braces(raw)) if k.strip()]


def _doi_and_url(raw_doi: str | None, raw_url: str | None) -> tuple[str | None, str | None]:
    doi = extract_doi(raw_doi)
    url = _strip_braces(raw_url or "") or (f"https://doi.org/{doi}" if doi else None)
    return doi, url


def _entry_from_bibtex(fields: dict[str, str]) -> BibEntry | None:
    title = _strip_braces(fields.get("title") or "")
    if not title:
        return None
    doi, url = _doi_and_url(fields.get("doi"), fields.get("url"))
    return BibEntry(
        title=title,
        authors=_split_authors(fields.get("author") or ""),
        year=_parse_year(_first_nonempty(fields, "year", "date")),
        venue=_first_nonempty(fields, "journal", "booktitle", "publisher") or None,
        doi=doi,
        url=url,
        abstract=_strip_braces(fields.get("abstract") or "") or None,
        tags=_split_keywords(fields.get("keywords") or ""),
    )


def parse_bibtex(text: str) -> list[BibEntry]:
    """BibTeX metnindeki kayitlari dengeli parantez destegiyle ayristirir."""
    entries: list[BibEntry] = []
    pos = 0
    while pos < len(text):
        match = _ENTRY_START.search(text, pos)
        if match is None:
            break
        entry_type = match.group(1).lower()
        brace_pos = text.find("{", match.start())
        body, next_pos = _read_braced(text, brace_pos)
        pos = max(next_pos, match.end())
        if entry_type in _SKIP_TYPES:
            continue
        comma = body.find(",")
        if comma < 0:
            continue
        entry = _entry_from_bibtex(_parse_fields(body[comma + 1 :]))
        if entry is not None:
            entries.append(entry)
    return entries


def _first_ris(record: dict[str, list[str]], *keys: str) -> str:
    for key in keys:
        values = record.get(key)
        if values:
            return values[0].strip()
    return ""


def _entry_from_ris(record: dict[str, list[str]]) -> BibEntry | None:
    title = _first_ris(record, "TI", "T1")
    if not title:
        return None
    raw_authors = record.get("AU", []) + record.get("A1", [])
    doi, url = _doi_and_url(_first_ris(record, "DO"), _first_ris(record, "UR", "L1"))
    return BibEntry(
        title=title,
        authors=[name for name in (_normalize_author(a) for a in raw_authors) if name],
        year=_parse_year(_first_ris(record, "PY", "Y1")),
        venue=_first_ris(record, "JO", "JF", "T2", "PB") or None,
        doi=doi,
        url=url,
        abstract=_first_ris(record, "AB", "N2") or None,
        tags=[k.strip() for k in record.get("KW", []) if k.strip()],
    )


def parse_ris(text: str) -> list[BibEntry]:
    """RIS metnindeki TY ... ER bloklarini ayristirir."""
    entries: list[BibEntry] = []
    record: dict[str, list[str]] | None = None
    for line in text.splitlines():
        match = _RIS_LINE.match(line.rstrip())
        if match is None:
            continue
        tag, value = match.group(1), match.group(2).strip()
        if tag == "TY":
            record = {}
        elif tag == "ER" and record is not None:
            entry = _entry_from_ris(record)
            if entry is not None:
                entries.append(entry)
            record = None
        elif record is not None and value:
            record.setdefault(tag, []).append(value)
    return entries


def parse_bibliography_file(path: Path) -> list[BibEntry]:
    """`.bib` veya `.ris` dosyasini UTF-8 / utf-8-sig / latin-1 yedegiyle okuyup ayristirir."""
    suffix = path.suffix.lower()
    if suffix not in (".ris", ".bib", ".bibtex") or not path.is_file():
        return []
    raw = path.read_bytes()
    text = None
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        return []
    return parse_ris(text) if suffix == ".ris" else parse_bibtex(text)
