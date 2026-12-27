"""Cok kaynakli akademik kimlik cozumleyici: DOI (OpenAlex/Crossref), arXiv, ISBN (OpenLibrary), PMID (PubMed).

Testlerde `get_json` / `get_text` / `market` / `open_access` enjekte edilerek cevrimdisi calisir."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections.abc import Callable
from urllib.parse import quote

import requests

from core.logger import log
from pdfkit.api import parse_identifier
from services.metadata_autofill import titles_conflict
from services.open_access_service import OpenAccessService
from services.paper_market_service import PaperMarketService, PaperResult

_TIMEOUT = 10
_HEADERS = {"User-Agent": "PKM-Kaynak-Yonetim/1.0"}
_CROSSREF_URL = "https://api.crossref.org/works/"
_ARXIV_URL = "https://export.arxiv.org/api/query"
_OPENLIBRARY_URL = "https://openlibrary.org/api/books"
_PUBMED_SUMMARY_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
_ATOM_NS = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
_YEAR_RE = re.compile(r"\b(1[5-9]\d{2}|20\d{2})\b")
_MIN_PDF_TITLE_WORDS = 3


def _default_get_json(url: str, params: dict) -> dict | None:
    response = requests.get(url, params=params, headers=_HEADERS, timeout=_TIMEOUT)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()


def _default_get_text(url: str, params: dict) -> str | None:
    response = requests.get(url, params=params, headers=_HEADERS, timeout=_TIMEOUT)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.text


def _extract_year(raw: object) -> int | None:
    match = _YEAR_RE.search(str(raw or ""))
    return int(match.group(0)) if match else None


def _clean_text(raw: str | None) -> str:
    return " ".join((raw or "").split())


def _crossref_authors(raw: list[dict]) -> list[str]:
    return [
        _clean_text(f"{a.get('given', '')} {a.get('family', '')}")
        for a in raw
        if a.get("family") or a.get("given")
    ]


def _crossref_year(msg: dict) -> int | None:
    parts = ((msg.get("issued") or {}).get("date-parts") or [[]])[0]
    return int(parts[0]) if parts and str(parts[0]).isdigit() else None


def _parse_crossref_message(msg: dict, doi: str) -> PaperResult | None:
    titles = msg.get("title") or []
    title = _clean_text(titles[0]) if titles else ""
    if not title:
        return None
    container = msg.get("container-title") or []
    return PaperResult(
        title=title,
        authors=_crossref_authors(msg.get("author") or []),
        year=_crossref_year(msg),
        citation_count=int(msg.get("is-referenced-by-count") or 0),
        url=msg.get("URL") or f"https://doi.org/{doi}",
        abstract=None,
        doi=doi,
        venue=_clean_text(container[0]) if container else None,
    )


def _atom_authors(entry: ET.Element) -> list[str]:
    names = (_clean_text(n.findtext("a:name", default="", namespaces=_ATOM_NS)) for n in entry.findall("a:author", _ATOM_NS))
    return [n for n in names if n]


def _atom_doi(entry: ET.Element) -> str | None:
    node = entry.find("arxiv:doi", _ATOM_NS)
    return _clean_text(node.text) if node is not None and node.text else None


def _parse_arxiv_atom(xml_text: str, arxiv_id: str) -> PaperResult | None:
    try:
        entry = ET.fromstring(xml_text).find("a:entry", _ATOM_NS)
    except ET.ParseError:
        return None
    if entry is None:
        return None
    title = _clean_text(entry.findtext("a:title", default="", namespaces=_ATOM_NS))
    if not title or title.lower() == "error":
        return None
    published = entry.findtext("a:published", default="", namespaces=_ATOM_NS)
    return PaperResult(
        title=title,
        authors=_atom_authors(entry),
        year=_extract_year(published),
        citation_count=0,
        url=f"https://arxiv.org/abs/{arxiv_id}",
        abstract=_clean_text(entry.findtext("a:summary", default="", namespaces=_ATOM_NS)) or None,
        doi=_atom_doi(entry),
        venue="arXiv",
        is_open_access=True,
        has_pdf=True,
        pdf_url=f"https://arxiv.org/pdf/{arxiv_id}.pdf",
    )


def _parse_openlibrary(book: dict, isbn: str) -> PaperResult | None:
    title = _clean_text(book.get("title"))
    if not title:
        return None
    authors = [_clean_text(a.get("name")) for a in (book.get("authors") or []) if a.get("name")]
    publishers = [_clean_text(p.get("name")) for p in (book.get("publishers") or []) if p.get("name")]
    return PaperResult(
        title=title,
        authors=authors,
        year=_extract_year(book.get("publish_date")),
        citation_count=0,
        url=book.get("url") or f"https://openlibrary.org/isbn/{isbn}",
        abstract=None,
        venue=publishers[0] if publishers else None,
    )


def _extract_pubmed_ids(item: dict) -> tuple[str | None, str | None]:
    doi, pmc = None, None
    for entry in item.get("articleids") or []:
        idtype = str(entry.get("idtype") or "").lower()
        value = _clean_text(entry.get("value"))
        if idtype == "doi" and value:
            doi = value.lower()
        elif idtype == "pmc" and value:
            pmc = value.upper()
    return doi, pmc


class IdentifierResolver:
    """DOI, arXiv, ISBN, PMID kimliklerinden akademik kunye ve acik erisimli PDF URL'si getirir."""

    def __init__(
        self,
        market: PaperMarketService | None = None,
        open_access: OpenAccessService | None = None,
        get_json: Callable[[str, dict], dict | None] | None = None,
        get_text: Callable[[str, dict], str | None] | None = None,
    ) -> None:
        self._market = market or PaperMarketService()
        self._open_access = open_access or OpenAccessService()
        self._get_json = get_json or _default_get_json
        self._get_text = get_text or _default_get_text

    def resolve(self, raw: str) -> PaperResult | None:
        parsed = parse_identifier(raw)
        if parsed is None:
            return None
        kind, value = parsed
        handlers = {
            "doi": self._resolve_doi,
            "arxiv": self._resolve_arxiv,
            "isbn": self._resolve_isbn,
            "pmid": self._resolve_pmid,
        }
        return handlers[kind](value)

    def resolve_for_pdf(
        self,
        doi: str | None = None,
        arxiv_id: str | None = None,
        isbn: str | None = None,
        title: str | None = None,
    ) -> PaperResult | None:
        """Zotero oncelik sirasi: arXiv -> DOI -> ISBN -> (cok sozcuklu ve celismeyen) baslik."""
        candidates = (
            (arxiv_id, self._resolve_arxiv),
            (doi, self._resolve_doi),
            (isbn, self._resolve_isbn),
        )
        for value, finder in candidates:
            if value:
                found = finder(value)
                if found is not None:
                    return found
        return self._resolve_by_title(title)

    def _resolve_doi(self, doi: str) -> PaperResult | None:
        paper = self._try_openalex_doi(doi) or self._try_crossref_doi(doi)
        if paper is None:
            return None
        if not paper.pdf_url:
            pdf_url = self._open_access.find_pdf_url(doi=doi, title=paper.title)
            if pdf_url:
                paper.pdf_url = pdf_url
                paper.has_pdf = True
                paper.is_open_access = True
        return paper

    def _try_openalex_doi(self, doi: str) -> PaperResult | None:
        try:
            return self._market.find_paper_strict(doi=doi)
        except Exception as exc:
            log.warning("OpenAlex DOI sorgusu basarisiz: %s - %s", doi, exc)
            return None

    def _try_crossref_doi(self, doi: str) -> PaperResult | None:
        try:
            data = self._get_json(_CROSSREF_URL + quote(doi, safe="/"), {})
        except Exception as exc:
            log.warning("Crossref DOI sorgusu basarisiz: %s - %s", doi, exc)
            return None
        message = (data or {}).get("message")
        return _parse_crossref_message(message, doi) if isinstance(message, dict) else None

    def _resolve_arxiv(self, arxiv_id: str) -> PaperResult | None:
        try:
            xml_text = self._get_text(_ARXIV_URL, {"id_list": arxiv_id})
        except Exception as exc:
            log.warning("arXiv sorgusu basarisiz: %s - %s", arxiv_id, exc)
            return None
        return _parse_arxiv_atom(xml_text, arxiv_id) if xml_text else None

    def _resolve_isbn(self, isbn: str) -> PaperResult | None:
        key = f"ISBN:{isbn}"
        try:
            data = self._get_json(_OPENLIBRARY_URL, {"bibkeys": key, "format": "json", "jscmd": "data"})
        except Exception as exc:
            log.warning("OpenLibrary ISBN sorgusu basarisiz: %s - %s", isbn, exc)
            return None
        book = (data or {}).get(key)
        return _parse_openlibrary(book, isbn) if isinstance(book, dict) else None

    def _build_pubmed_result(self, pmid: str, item: dict) -> PaperResult:
        doi, pmc = _extract_pubmed_ids(item)
        authors = [_clean_text(a.get("name")) for a in (item.get("authors") or []) if a.get("name")]
        pdf_url = f"https://pmc.ncbi.nlm.nih.gov/articles/{pmc}/pdf/" if pmc else None
        if not pdf_url and doi:
            pdf_url = self._open_access.find_pdf_url(doi=doi)
        return PaperResult(
            title=_clean_text(item.get("title")).rstrip("."),
            authors=authors,
            year=_extract_year(item.get("pubdate")),
            citation_count=0,
            url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            abstract=None,
            doi=doi,
            venue=_clean_text(item.get("fulljournalname") or item.get("source")) or None,
            is_open_access=bool(pdf_url),
            has_pdf=bool(pdf_url),
            pdf_url=pdf_url,
        )

    def _resolve_pmid(self, pmid: str) -> PaperResult | None:
        try:
            data = self._get_json(_PUBMED_SUMMARY_URL, {"db": "pubmed", "id": pmid, "retmode": "json"})
        except Exception as exc:
            log.warning("PubMed sorgusu basarisiz: %s - %s", pmid, exc)
            return None
        item = ((data or {}).get("result") or {}).get(pmid)
        if not isinstance(item, dict) or not item.get("title"):
            return None
        return self._build_pubmed_result(pmid, item)

    def _resolve_by_title(self, title: str | None) -> PaperResult | None:
        clean = _clean_text(title)
        if len(clean.split()) < _MIN_PDF_TITLE_WORDS:
            return None
        try:
            found = self._market.find_paper_strict(title=clean)
        except Exception as exc:
            log.warning("PDF baslik eslestirmesi basarisiz: %s - %s", clean, exc)
            return None
        if found is None or titles_conflict(clean, found.title):
            return None
        return found
