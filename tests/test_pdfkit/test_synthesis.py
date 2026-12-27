"""Literatur matrisi: gruplama, suzgecler, Markdown tablosu (kacirma, kisaltma, sayfa bilgisi)."""
from pathlib import Path

from pdfkit.domain.annotations import STATUS_ORPHANED, Annotation, Segment
from pdfkit.domain.models import Document, SourceInfo
from pdfkit.domain.synthesis import (
    MAX_QUOTE_LENGTH,
    MatrixFilter,
    MatrixOptions,
    build_row,
    column_keys,
    make_matrix,
    ordered_columns,
    render_markdown,
    render_table,
)

GOLDEN = Path(__file__).parent / "golden" / "matrix.golden"
DOCUMENT = Document(1, "ab" * 32, "store/ab/x.pdf", 10, 8, True, None, None, None, "local", None, None)
INFO = SourceInfo("Deep learning", ("Y. LeCun",), 2015, None, "Tamamlandı")
OTHER_DOCUMENT = Document(2, "cd" * 32, "store/cd/y.pdf", 10, 8, True, None, None, None, "local", None, None)
OTHER_INFO = SourceInfo("Attention is all you need", ("A. Vaswani",), 2017, None, "Tamamlandı")


def _annotation(tail, label, quote, comment=None, tags=(), *, page=0, start=0, status="ok", annotation_id=1):
    return Annotation(
        id=annotation_id,
        uid=f"01HZX3K9M2P4Q6R8S0T1V2{tail}",
        document_id=DOCUMENT.id,
        label_key=label,
        color=None,
        comment=comment,
        tags=list(tags),
        quote_exact=quote,
        quote_prefix=None,
        quote_suffix=None,
        segments=[Segment(page, start, start + len(quote), quote)],
        engine_fp="pdfjs",
        status=status,
    )


def sample_rows():
    first = build_row(
        DOCUMENT, INFO,
        [
            _annotation("W3X4", "method", "Evrişimli ağlar kullanıldı.", "Yöntem bölümü", ["hipotez"], page=2, start=10, annotation_id=1),
            _annotation("WA11", "method", "Geri yayılım ile eğitildi.", None, ["hipotez", "ortak"], page=1, start=4, annotation_id=2),
            _annotation("WB22", "finding", "Doğruluk %92 oldu.", None, [], page=4, annotation_id=3),
            _annotation("WC33", "critique", "Kayıp metin", None, [], page=0, status=STATUS_ORPHANED, annotation_id=4),
        ],
        resource_id=7,
    )
    second = build_row(
        OTHER_DOCUMENT, OTHER_INFO,
        [
            _annotation("WD44", "method", "Yalnızca dikkat katmanları.", None, ["ortak"], page=0, annotation_id=5),
            _annotation("WE55", "general", "Genel not", None, [], page=3, annotation_id=6),
        ],
        resource_id=9,
    )
    return [first, second]


def test_columns_are_the_five_labels_in_definition_order_plus_general():
    assert column_keys() == ("important", "finding", "method", "concept", "critique", "general")


def test_a_row_groups_annotations_by_label_in_page_order_and_keeps_unknown_labels_in_general():
    row = sample_rows()[0]

    assert [a.page for a in row.cells["method"]] == [1, 2]
    assert set(row.cells) == {"method", "finding", "critique"} and row.annotation_count == 4
    odd = build_row(DOCUMENT, INFO, [_annotation("WZZ9", "uydurma", "x")])
    assert set(odd.cells) == {"general"}


def test_rows_are_sorted_by_title():
    matrix = make_matrix(sample_rows())

    assert [r.title for r in matrix.rows] == ["Attention is all you need", "Deep learning"]


def test_label_filter_restricts_columns_and_drops_rows_left_without_annotations():
    matrix = make_matrix(sample_rows(), MatrixFilter(labels=("finding",)))

    assert matrix.columns == ("finding",)
    assert [r.title for r in matrix.rows] == ["Deep learning"]


def test_tag_filter_keeps_only_tagged_annotations_and_is_normalized():
    matrix = make_matrix(sample_rows(), MatrixFilter(tag="#Ortak"))

    cells = {r.title: {k: [a.uid[-4:] for a in v] for k, v in r.cells.items()} for r in matrix.rows}
    assert cells == {"Attention is all you need": {"method": ["WD44"]}, "Deep learning": {"method": ["WA11"]}}


def test_document_filter_limits_rows_and_an_unmatched_filter_gives_an_empty_matrix():
    only = make_matrix(sample_rows(), MatrixFilter(document_ids=frozenset({2})))

    assert [r.title for r in only.rows] == ["Attention is all you need"]
    empty = make_matrix(sample_rows(), MatrixFilter(tag="yok"))
    assert empty.rows == () and render_table(empty) == []
    assert "_Eşleşen alıntı yok._" in render_markdown(empty)


def test_markdown_table_matches_the_golden_file():
    assert render_markdown(make_matrix(sample_rows())) == GOLDEN.read_text(encoding="utf-8")


def test_table_keeps_one_row_per_line_and_cells_cannot_break_it():
    nasty = build_row(
        DOCUMENT, SourceInfo("Başlık | ile\nsatır sonu", year=2020),
        [_annotation("WG77", "method", "a | b <script>x</script> c\\|d\nsatır", "yorum | boru", [], page=0)],
    )

    lines = render_table(make_matrix([nasty]))

    assert len(lines) == 3
    row = lines[2]
    cells = [c for c in row.replace("\\|", "\x00").split("|")]
    assert len(cells) == 1 + 7 + 1
    assert "<script>" not in row and "&lt;script&gt;" in row and "a \\| b" in row
    assert "c\\\\\\|d" in row


def test_long_quotes_are_shortened_with_an_ellipsis():
    long = build_row(DOCUMENT, INFO, [_annotation("WH88", "method", "kelime " * 100, None, [], page=0)])

    row = render_table(make_matrix([long]))[2]

    assert "…”" in row and row.count("kelime") < 100 and len(row) < MAX_QUOTE_LENGTH + 400


def test_orphans_are_listed_without_page_and_located_ones_show_plain_page():
    row = render_table(make_matrix(sample_rows()))[3]  # Deep learning

    assert "• “Kayıp metin”" in row and "Kayıp metin” (" not in row
    assert "(s. 3)" in row and "pkm://" not in row


def test_column_order_is_user_defined_with_missing_columns_appended_and_unknown_dropped():
    assert ordered_columns(None) == column_keys() and ordered_columns(()) == column_keys()
    assert ordered_columns(["method", "uydurma", "method", "general"]) == ("method", "general", "important", "finding", "concept", "critique")
    assert [key for key in make_matrix(sample_rows(), order=["critique", "method"]).columns][:2] == ["critique", "method"]
    assert make_matrix(sample_rows(), MatrixFilter(labels=("finding", "method")), order=["method", "finding"]).columns == ("method", "finding")


def test_options_from_settings_are_sanitized():
    assert MatrixOptions.normalized(None) == MatrixOptions(())
    assert MatrixOptions.normalized(column_keys()).order == ()
    assert MatrixOptions.normalized("bozuk").order == ()
    assert MatrixOptions.normalized(["method", "uydurma"]).order[0] == "method"
