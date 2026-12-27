"""pdfkit'in dis dunyaya acik tek yuzeyi. Uygulamanin geri kalani paketin icine dogrudan erismez."""
from pdfkit.app.ports import LegacyPdf, ResourceCatalogPort
from pdfkit.domain.annotations import STATUS_ORPHANED, Annotation, PageNote, Term
from pdfkit.domain.errors import (
    DownloadError,
    NotAPdfError,
    PdfkitError,
    TooLargeError,
)
from pdfkit.domain.identifiers import extract_arxiv_id, extract_doi, extract_isbn, extract_pmid, parse_identifier
from pdfkit.domain.labels import color_for_label, effective_color, name_for_label
from pdfkit.domain.models import Document, PdfInspection, SourceInfo
from pdfkit.domain.text import format_markdown_tag
from pdfkit.infra.outline import read_outline
from pdfkit.infra.text import extract_page_texts
from pdfkit.ui.bridge import PdfBridge
from pdfkit.domain.search import SearchHit, Snippet
from pdfkit.domain.synthesis import (
    Matrix,
    MatrixFilter,
    MatrixOptions,
    MatrixRow,
    column_keys,
    column_name,
    document_ids_matching,
    make_matrix,
    ordered_columns,
    render_markdown,
    tag_counts,
)
from pdfkit.domain.synthesis import shorten as shorten_text
from pdfkit.ui.indexer import TextIndexer
from pdfkit.ui.library import ImportOutcome, PdfLibrary, ResourceAnnotations

__all__ = [
    "Annotation",
    "Matrix",
    "MatrixFilter",
    "MatrixOptions",
    "MatrixRow",
    "STATUS_ORPHANED",
    "Document",
    "DownloadError",
    "ImportOutcome",
    "LegacyPdf",
    "NotAPdfError",
    "PageNote",
    "PdfBridge",
    "PdfInspection",
    "PdfLibrary",
    "PdfkitError",
    "ResourceAnnotations",
    "ResourceCatalogPort",
    "SearchHit",
    "Snippet",
    "SourceInfo",
    "Term",
    "TextIndexer",
    "TooLargeError",
    "color_for_label",
    "column_keys",
    "column_name",
    "document_ids_matching",
    "effective_color",
    "extract_arxiv_id",
    "extract_doi",
    "extract_isbn",
    "extract_page_texts",
    "extract_pmid",
    "format_markdown_tag",
    "make_matrix",
    "ordered_columns",
    "name_for_label",
    "parse_identifier",
    "read_outline",
    "render_markdown",
    "shorten_text",
    "tag_counts",
]
