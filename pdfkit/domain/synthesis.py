"""Literatur matrisi: satir = makale, sutun = anlam etiketi, hucre = o makalenin o turdeki alintilari. Saf Python.

Matris, "tum makalelerin yontemlerini yan yana karsilastir" gibi sentez sorularinin cevabidir. Bu modul veriyi (satirlar) ve
suzgecleri (etiket alt kumesi, serbest etiket, kaynak alt kumesi) bilir; veritabani, dosya ya da Qt bilmez. Cikti
Markdown tablosudur; icerigi dis girdi sayar ve tabloyu bozabilecek her seyi kacirir."""
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace

from pdfkit.domain.annotations import STATUS_ORPHANED, Annotation
from pdfkit.domain.labels import GENERAL_KEY, GENERAL_NAME, LABELS, is_known_label, name_for_label
from pdfkit.domain.models import Document, SourceInfo
from pdfkit.domain.search import fold
from pdfkit.domain.text import inline_text, lower_tr

MAX_QUOTE_LENGTH = 220
CELL_SEPARATOR = "<br>"
_NO_PAGE_SORT = 10**6


def annotation_sort_key(annotation: Annotation) -> tuple[int, int, int]:
    """Alinti sirasi: once sayfa, sonra metin ici konum, sonra kimlik; yetim/sayfasiz alintilar sonda."""
    if annotation.status == STATUS_ORPHANED or annotation.page is None:
        return (_NO_PAGE_SORT, 0, annotation.id)
    start = annotation.segments[0].start if annotation.segments else 0
    return (annotation.page, start, annotation.id)


def column_keys() -> tuple[str, ...]:
    """Matris sutunlari: bes anlam etiketi (tanim sirasiyla) + genel."""
    return tuple(label.key for label in LABELS) + (GENERAL_KEY,)


def ordered_columns(order: Sequence[str] | None = None) -> tuple[str, ...]:
    """`order`daki bilinen sutunlar (tekrarsiz) verilen sirayla, eksik kalanlar varsayilan sirayla sona eklenir. Bilinmeyen
    anahtarlar atilir; boylece bozuk bir ayar matrisi bozmaz."""
    known = column_keys()
    chosen = list(dict.fromkeys(key for key in (order or ()) if key in known))
    return tuple(chosen) + tuple(key for key in known if key not in chosen)


@dataclass(frozen=True)
class MatrixOptions:
    """Kullanici ayarlari: `order` sutun sirasi (bos = varsayilan)."""

    order: tuple[str, ...] = field(default_factory=tuple)

    @classmethod
    def normalized(cls, order=None) -> "MatrixOptions":
        """Disaridan (ayar dosyasi) gelen degerleri guvenli hale getirir: bilinmeyen anahtarlar atilir."""
        known = column_keys()
        ordered = ordered_columns(order if isinstance(order, (list, tuple)) else ())
        return cls(ordered if tuple(ordered) != known else ())


@dataclass(frozen=True)
class MatrixRow:
    """Bir belgenin tum alintilari etiketlerine gore gruplu (suzgec uygulanmamis)."""

    document: Document
    title: str
    year: int | None
    resource_id: int | None
    cells: Mapping[str, tuple[Annotation, ...]]
    authors: tuple[str, ...] = ()

    @property
    def annotation_count(self) -> int:
        return sum(len(items) for items in self.cells.values())


@dataclass(frozen=True)
class MatrixFilter:
    """`labels`: gosterilecek sutunlar (None = hepsi); `tag`: yalniz bu serbest etiketi tasiyan alintilar; `document_ids`:
    yalniz bu belgeler (None = hepsi)."""

    labels: tuple[str, ...] | None = None
    tag: str | None = None
    document_ids: frozenset[int] | None = None


@dataclass(frozen=True)
class Matrix:
    columns: tuple[str, ...]
    rows: tuple[MatrixRow, ...]

    @property
    def annotation_count(self) -> int:
        return sum(row.annotation_count for row in self.rows)


def build_row(
    document: Document,
    info: SourceInfo,
    annotations: Iterable[Annotation],
    resource_id: int | None = None,
) -> MatrixRow:
    """Bir belgenin alintilarini etiketlerine gore gruplar. Bilinmeyen etiket 'genel' sutununa duser."""
    grouped: dict[str, list[Annotation]] = {key: [] for key in column_keys()}
    for annotation in annotations:
        key = annotation.label_key if is_known_label(annotation.label_key) else GENERAL_KEY
        grouped[key].append(annotation)
    cells = {key: tuple(sorted(items, key=annotation_sort_key)) for key, items in grouped.items() if items}
    title = info.title or document.pdf_title or document.original_filename or ""
    return MatrixRow(document, title, info.year, resource_id, cells, tuple(info.authors))


def _normalize_tag(tag: str | None) -> str:
    return lower_tr((tag or "").strip().lstrip("#").strip())


def make_matrix(rows: Iterable[MatrixRow], matrix_filter: MatrixFilter | None = None, order: Sequence[str] | None = None) -> Matrix:
    """Suzgeci uygular: sutunlari kisitlar, alintilari etikete gore eler, hicbir alintisi kalmayan satiri atar.
    Satirlar basliga gore sirali. Sutunlar `order` sirasindadir."""
    flt = matrix_filter or MatrixFilter()
    all_columns = ordered_columns(order)
    columns = tuple(key for key in all_columns if flt.labels is None or key in flt.labels)
    tag = _normalize_tag(flt.tag)
    kept: list[MatrixRow] = []
    for row in rows:
        if flt.document_ids is not None and row.document.id not in flt.document_ids:
            continue
        cells = _filtered_cells(row, columns, tag)
        if cells:
            kept.append(replace(row, cells=cells))
    kept.sort(key=lambda r: (r.title.casefold(), r.document.id))
    return Matrix(columns, tuple(kept))


def _filtered_cells(row: MatrixRow, columns: Sequence[str], tag: str) -> dict:
    """Satirin `columns` sutunlarindaki, `tag` verilmisse onu tasiyan alintilari; bos kalan sutun dusmez, hic eklenmez."""
    cells = {}
    for key in columns:
        items = tuple(a for a in row.cells.get(key, ()) if not tag or tag in a.tags)
        if items:
            cells[key] = items
    return cells


def document_ids_matching(rows: Iterable[MatrixRow], query: str | None) -> frozenset[int] | None:
    """Baslik/yil Turkce-duyarsiz alt metin eslesmesiyle kaynak suzgeci icin belge kimlikleri; sorgu bos ise
    None (suzgec yok)."""
    wanted = fold((query or "").strip())
    if not wanted:
        return None
    return frozenset(row.document.id for row in rows if wanted in fold(f"{row.title} {row.year or ''}"))


def tag_counts(rows: Iterable[MatrixRow]) -> list[tuple[str, int]]:
    """Alintilardaki serbest etiketler ve sayilari (cok kullanilandan aza, esitlikte ada gore)."""
    counts: dict[str, int] = {}
    for row in rows:
        for items in row.cells.values():
            for annotation in items:
                for tag in annotation.tags:
                    counts[tag] = counts.get(tag, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


# ---------------------------------------------------------------------- #
# Markdown
# ---------------------------------------------------------------------- #


def _cell_text(text: str) -> str:
    """Tablo hucresi icin guvenli metin: tek satir, `|` ve `<` `>` kacirilmis."""
    cleaned = inline_text(text).replace("\\", "\\\\")  # ters bolu once: yoksa `\|` kacisi bozulur
    return cleaned.replace("|", "\\|").replace("<", "&lt;").replace(">", "&gt;")


def shorten(text: str) -> str:
    return text if len(text) <= MAX_QUOTE_LENGTH else text[: MAX_QUOTE_LENGTH - 1].rstrip() + "…"


def quote_markdown(annotation: Annotation) -> str:
    """Hucredeki tek alinti: `• “alinti” (s. 3) — yorum`."""
    line = f"• “{shorten(_cell_text(annotation.quote_exact))}”"
    if annotation.status != STATUS_ORPHANED and annotation.page is not None:
        line += f" (s. {annotation.page + 1})"
    comment = _cell_text(annotation.comment or "")
    if comment:
        line += f" — {shorten(comment)}"
    return line


def row_header(row: MatrixRow) -> str:
    title = _cell_text(row.title) or "İsimsiz"
    year = f" ({row.year})" if row.year else ""
    return f"{title}{year}"


def column_name(key: str) -> str:
    return GENERAL_NAME if key == GENERAL_KEY else name_for_label(key)


def _cell_markdown(row: MatrixRow, key: str) -> str:
    return CELL_SEPARATOR.join(quote_markdown(a) for a in row.cells.get(key, ()))


def render_table(matrix: Matrix) -> list[str]:
    """Matrisin Markdown tablosu (satir listesi). Satir yoksa bos liste."""
    if not matrix.rows:
        return []
    header = ["Kaynak"] + [column_name(key) for key in matrix.columns]
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for row in matrix.rows:
        cells = [_cell_markdown(row, key) for key in matrix.columns]
        lines.append("| " + " | ".join([row_header(row)] + cells) + " |")
    return lines


def matrix_summary(matrix: Matrix) -> str:
    return f"{len(matrix.rows)} kaynak · {matrix.annotation_count} alıntı"


def render_markdown(matrix: Matrix, title: str = "Literatür Matrisi", note: str = "") -> str:
    """Disa aktarilacak tam Markdown (baslik + ozet + varsa suzgec notu + tablo). Satir yoksa yalniz baslik ve aciklama."""
    lines = [f"# {title}", ""]
    table = render_table(matrix)
    if not table:
        return "\n".join(lines + ["_Eşleşen alıntı yok._"]) + "\n"
    summary = [f"_{matrix_summary(matrix)}_"] + ([f"_Süzgeç: {_cell_text(note)}_"] if note else [])
    return "\n".join(lines + summary + [""] + table) + "\n"

