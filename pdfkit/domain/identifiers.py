"""Akademik kimlik cikarimi ve siniflandirma: DOI, arXiv ID, ISBN-10/13, PMID. Saf Python."""
import re

_DOI = re.compile(r"10\.\d{4,9}/[^\s\"'<>\]\)\}]+", re.IGNORECASE)
_DOI_PREFIX = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.IGNORECASE)
_TRAILING = ".,;:"

_ARXIV_LABELLED = re.compile(
    r"(?:arxiv:\s*|arxiv\.org/(?:abs|pdf)/)([a-z\-]+(?:\.[a-z\-]+)?/\d{7}|\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?",
    re.IGNORECASE,
)
_ARXIV_BARE = re.compile(r"^([a-z\-]+(?:\.[a-z\-]+)?/\d{7}|\d{4}\.\d{4,5})(?:v\d+)?$", re.IGNORECASE)

_PMID_LABELLED = re.compile(
    r"(?:pmid:\s*|pubmed\.ncbi\.nlm\.nih\.gov/)(\d{5,9})\b",
    re.IGNORECASE,
)

_ISBN_CANDIDATE = re.compile(
    r"(?<![\dX])((?:97[89][-\s]?)?(?:\d[-\s]?){9}[\dX])(?![\dX])",
    re.IGNORECASE,
)
_ISBN_PREFIX = re.compile(r"^isbn(?:-1[03])?:\s*", re.IGNORECASE)


def extract_doi(text: str | None) -> str | None:
    """Metindeki ilk DOI'yi kucuk harfle dondurur (sondaki noktalama atilir); yoksa None."""
    if not text:
        return None
    match = _DOI.search(text)
    if match is None:
        return None
    return match.group(0).rstrip(_TRAILING).lower() or None


def extract_arxiv_id(text: str | None) -> str | None:
    """Etiketli/URL bicimindeki ilk arXiv kimligini surum eksiz kanonik halde dondurur."""
    if not text:
        return None
    match = _ARXIV_LABELLED.search(text)
    return match.group(1).lower() if match else None


def _is_valid_isbn13(digits: str) -> bool:
    if len(digits) != 13 or not digits.isdigit() or not digits.startswith(("978", "979")):
        return False
    total = sum(int(ch) * (1 if i % 2 == 0 else 3) for i, ch in enumerate(digits))
    return total % 10 == 0


def _is_valid_isbn10(digits: str) -> bool:
    if len(digits) != 10 or not digits[:9].isdigit():
        return False
    last = 10 if digits[9] == "X" else (int(digits[9]) if digits[9].isdigit() else -1)
    if last < 0:
        return False
    total = sum(int(ch) * (10 - i) for i, ch in enumerate(digits[:9])) + last
    return total % 11 == 0


def _canonical_isbn(candidate: str) -> str | None:
    cleaned = re.sub(r"[-\s]", "", candidate).upper()
    if _is_valid_isbn13(cleaned) or _is_valid_isbn10(cleaned):
        return cleaned
    return None


def extract_isbn(text: str | None) -> str | None:
    """Checksum dogrulamasindan gecen ilk ISBN-13/ISBN-10 degerini kanonik halde dondurur."""
    if not text:
        return None
    for match in _ISBN_CANDIDATE.finditer(text):
        isbn = _canonical_isbn(match.group(1))
        if isbn is not None:
            return isbn
    return None


def extract_pmid(text: str | None) -> str | None:
    """Etiketli/URL bicimindeki ilk PubMed kimligini (PMID) dondurur."""
    if not text:
        return None
    match = _PMID_LABELLED.search(text)
    return match.group(1) if match else None


def _parse_doi(text: str) -> tuple[str, str] | None:
    if _DOI_PREFIX.match(text) or _DOI.match(text):
        doi = extract_doi(_DOI_PREFIX.sub("", text))
        return ("doi", doi) if doi else None
    return None


def _parse_arxiv(text: str) -> tuple[str, str] | None:
    arxiv = extract_arxiv_id(text)
    if arxiv:
        return ("arxiv", arxiv)
    bare = _ARXIV_BARE.match(text)
    return ("arxiv", bare.group(1).lower()) if bare else None


def _parse_isbn(text: str) -> tuple[str, str] | None:
    isbn_text = _ISBN_PREFIX.sub("", text)
    if _ISBN_PREFIX.match(text) or _canonical_isbn(isbn_text):
        isbn = _canonical_isbn(isbn_text)
        return ("isbn", isbn) if isbn else None
    return None


def parse_identifier(raw: str | None) -> tuple[str, str] | None:
    """Kullanici girdisini ('doi'|'arxiv'|'pmid'|'isbn', kanonik_deger) olarak siniflandirir; degilse None."""
    text = (raw or "").strip()
    if not text:
        return None
    for parser in (_parse_doi, _parse_arxiv, lambda t: ("pmid", p) if (p := extract_pmid(t)) else None, _parse_isbn):
        result = parser(text)
        if result is not None:
            return result
    return None
