import re
import threading
from pathlib import Path

import pypdfium2 as pdfium

from pdfkit.domain.errors import NotAPdfError
from pdfkit.domain.identifiers import extract_arxiv_id, extract_doi, extract_isbn
from pdfkit.domain.models import PdfInspection

_SAMPLE_PAGES = 5  # metin katmani ve kimlik tespiti icin bakilan ilk sayfa sayisi
_XMP_SCAN_BYTES = 64 * 1024  # dosya basinda/sonunda XMP metadata arama penceresi
_MIN_ALNUM_PER_PAGE = 40
_JUNK_TITLE = re.compile(r"^(microsoft word\b|untitled|adsiz|document\d*$)|\.(docx?|tex|indd)$", re.IGNORECASE)

# PDFium thread-safe degildir; ayni surecteki tum pypdfium2 cagrilari tek kilitle siralanir.
PDFIUM_LOCK = threading.RLock()


def _clean(value: str | None) -> str | None:
    text = " ".join((value or "").split())
    return text or None


def _usable_title(raw: str | None) -> str | None:
    title = _clean(raw)
    if title is None or len(title) < 4 or _JUNK_TITLE.search(title):
        return None
    return title


def _xmp_snippet(path: Path) -> str:
    """Dosyanin ilk ve son 64 KB'inda `<x:xmpmeta>...</x:xmpmeta>` bloklarini dondurur (yoksa '')."""
    try:
        size = path.stat().st_size
        with path.open("rb") as handle:
            head = handle.read(_XMP_SCAN_BYTES)
            tail = b""
            if size > _XMP_SCAN_BYTES:
                handle.seek(max(_XMP_SCAN_BYTES, size - _XMP_SCAN_BYTES))
                tail = handle.read(_XMP_SCAN_BYTES)
    except OSError:
        return ""
    raw = (head + b"\n" + tail).decode("utf-8", errors="ignore")
    blocks = re.findall(r"<x:xmpmeta\b.*?</x:xmpmeta>", raw, re.DOTALL | re.IGNORECASE)
    return "\n".join(blocks)


def _find_first(extractor, *sources: str | None) -> str | None:
    for source in sources:
        found = extractor(source)
        if found:
            return found
    return None


def inspect_pdf(path: Path) -> PdfInspection:
    """PDF'i acip sayfa sayisi, metin katmani varligi, metadata, DOI, arXiv ve ISBN'i cikarir.

    pypdfium2 kullanilir (C, GIL'i birakir); metin indeksleri alinti capasi icin KULLANILMAZ (Qt'nin kendi
    PDFium'unun indeksleri ile birebir ayni olmayabilir)."""
    xmp = _xmp_snippet(path)
    with PDFIUM_LOCK:
        try:
            pdf = pdfium.PdfDocument(str(path))
        except (pdfium.PdfiumError, OSError) as exc:
            raise NotAPdfError(f"PDF acilamadi: {path.name} ({exc})") from exc
        try:
            page_count = len(pdf)
            if page_count == 0:
                raise NotAPdfError(f"PDF bos: {path.name}")
            metadata = pdf.get_metadata_dict()
            sampled = [page_text(pdf, index) for index in range(min(page_count, _SAMPLE_PAGES))]
            last_page = ""
            if page_count > _SAMPLE_PAGES:
                last_page = page_text(pdf, page_count - 1)
        finally:
            pdf.close()

    has_text = any(sum(ch.isalnum() for ch in text) >= _MIN_ALNUM_PER_PAGE for text in sampled)
    front_text = " ".join(sampled)
    subject, keywords = metadata.get("Subject"), metadata.get("Keywords")
    doi = _find_first(extract_doi, subject, keywords, xmp, front_text, last_page)
    arxiv_id = _find_first(extract_arxiv_id, subject, keywords, xmp, front_text, last_page)
    isbn = _find_first(extract_isbn, xmp, front_text)
    return PdfInspection(
        page_count=page_count,
        has_text_layer=has_text,
        title=_usable_title(metadata.get("Title")),
        author=_clean(metadata.get("Author")),
        doi=doi,
        arxiv_id=arxiv_id,
        isbn=isbn,
    )


def page_text(pdf: "pdfium.PdfDocument", index: int) -> str:
    """Acik belgenin `index`. sayfasinin duz metni (cagiran PDFIUM_LOCK'u tutmali)."""
    page = pdf[index]
    try:
        textpage = page.get_textpage()
        try:
            return textpage.get_text_bounded()
        finally:
            textpage.close()
    finally:
        page.close()
