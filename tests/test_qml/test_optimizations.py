"""Performans optimizasyonlari icin regresyon testleri (N+1, cift sorgu, deferred full_text, O(1) URL, FTS5 id)."""
from contextlib import contextmanager

from sqlalchemy import event

from models import Category, Resource, ResourceStatus, Tag
from pdfkit.app.search import IndexService, SearchService
from pdfkit.infra.orm import PdfDocumentRow, PdfResourceLinkRow
from services.library_index import LibraryIndex
from ui_qml.bridge import QmlBridge


@contextmanager
def _capture_sql(session):
    statements: list[str] = []

    def _listener(_conn, _cursor, statement, _params, _ctx, _executemany):
        statements.append(statement)

    engine = session.get_bind()
    event.listen(engine, "before_cursor_execute", _listener)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", _listener)


def test_settings_bridge_counts_categories_and_tags_without_n_plus_one(qapp, session):
    cats = [Category(name=f"Kat{i}", color_hex="#1E4FA8") for i in range(8)]
    tags = [Tag(name=f"etiket{i}") for i in range(8)]
    session.add_all(cats + tags)
    session.flush()
    for i in range(4):
        res = Resource(title=f"R{i}", status=ResourceStatus.PLANNED, category_id=cats[i].id)
        res.tags.extend([tags[i], tags[i + 4]])
        session.add(res)
    session.commit()

    bridge = QmlBridge(session)
    session.expire_all()
    with _capture_sql(session) as sql:
        bridge.settings.refresh()

    # Kategori + sayim (2) + Etiket + sayim (2) = 4 sorgu (N+1 degil)
    assert len(sql) <= 4
    cat_counts = {c["name"]: c["resource_count"] for c in bridge.settings.categories}
    tag_counts = {t["name"]: t["resource_count"] for t in bridge.settings.tags}
    assert cat_counts["Kat0"] == 1 and cat_counts["Kat7"] == 0
    assert tag_counts["etiket0"] == 1 and tag_counts["etiket4"] == 1


def test_library_reload_avoids_double_query_and_select_skips_full_text(qapp, session):
    res = Resource(
        title="Uzun Makale",
        url="https://example.com/makale",
        status=ResourceStatus.INBOX,
        full_text="COK UZUN TAM METIN " * 100,
    )
    session.add(res)
    session.commit()

    bridge = QmlBridge(session)
    with _capture_sql(session) as sql_unfiltered:
        bridge.library.reload()
    resource_selects = [s for s in sql_unfiltered if s.startswith("SELECT resources.id AS resources_id")]
    assert len(resource_selects) == 1
    assert bridge.library.stats["total"] == 1 and bridge.library.stats["inbox"] == 1

    bridge.library.filters["keyword"] = "uzun"
    with _capture_sql(session) as sql_filtered:
        bridge.library.reload()
    stats_selects = [
        s for s in sql_filtered
        if "SELECT resources.id AS resources_id, resources.status AS resources_status" in s
    ]
    assert len(stats_selects) == 1
    assert bridge.library.stats["total"] == 1

    session.expire_all()
    with _capture_sql(session) as sql_select:
        bridge.library.selectResource(res.id)
    assert bridge.library.selectedResource["fullText"] == ""
    assert not any("full_text" in s for s in sql_select)


def test_library_index_find_url_is_cached_and_excludes_self(qapp, session):
    r1 = Resource(title="Ilk", url="https://example.com/a?utm_source=x", status=ResourceStatus.PLANNED)
    r2 = Resource(title="Ikinci", url="https://example.com/b", status=ResourceStatus.PLANNED)
    session.add_all([r1, r2])
    session.commit()

    idx = LibraryIndex([r1, r2])
    assert idx.find_url("https://example.com/a/") == (r1.id, "Ilk")
    assert idx.find_url("https://example.com/a/", exclude_id=r1.id) is None

    bridge = QmlBridge(session)
    assert bridge.library.duplicateTitleFor("https://example.com/a/") == "Ilk"
    with _capture_sql(session) as sql:
        assert bridge.library.duplicateTitleFor("https://example.com/b") == "Ikinci"
        assert bridge.library.duplicateTitleFor("https://example.com/b", exclude_id=r2.id) == ""
    assert sql == []


def test_search_service_matching_resource_ids(session):
    r1 = Resource(title="PDF Kaynak 1", status=ResourceStatus.PLANNED)
    r2 = Resource(title="PDF Kaynak 2", status=ResourceStatus.PLANNED)
    session.add_all([r1, r2])
    session.flush()
    d1 = PdfDocumentRow(sha256="a" * 64, rel_path="store/a.pdf", byte_size=10, page_count=1, has_text_layer=True, source="local", original_filename="a.pdf")
    d2 = PdfDocumentRow(sha256="b" * 64, rel_path="store/b.pdf", byte_size=10, page_count=1, has_text_layer=True, source="local", original_filename="b.pdf")
    session.add_all([d1, d2])
    session.flush()
    session.add_all([
        PdfResourceLinkRow(resource_id=r1.id, document_id=d1.id),
        PdfResourceLinkRow(resource_id=r2.id, document_id=d2.id),
    ])
    session.commit()

    indexer = IndexService(session)
    assert indexer.available()
    indexer.begin(d1.id)
    indexer.add_pages(d1.id, 0, ["Türkçe transformer mimarisi"])
    indexer.finish(d1.id, 1)
    indexer.begin(d2.id)
    indexer.add_pages(d2.id, 0, ["Bambaşka bir konu"])
    indexer.finish(d2.id, 1)

    searcher = SearchService(session)
    assert searcher.matching_resource_ids("transformer") == [r1.id]
    assert searcher.matching_resource_ids("olmayan_terim") == []
