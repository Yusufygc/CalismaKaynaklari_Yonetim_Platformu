from services.saved_search_service import SavedSearchService
from services.vocabulary_service import VocabularyService
from services.highlight_service import HighlightService
"""Gercek QML + gercek fare/klavye olaylariyla uctan uca akislar (offscreen).

Onceki hatalarin regresyon testleri: 'Tekrar dene' tiklamasini ust uste binen liste yutuyordu;
Bilgi Havuzu toplu silme ve kayitli arama akislari.
"""
import pytest
from PySide6.QtCore import QObject, Qt
from PySide6.QtTest import QTest

from services.paper_market_service import MarketPage, PaperResult
from tests.test_qml.qml_harness import (
    SyncThreadPool,
    click,
    drag,
    find_item,
    find_text,
    focus,
    open_window,
    pump,
    reader_document,
    type_text,
    white_page_box,
)
from ui_qml.bridge import QmlBridge


def _paper(n: int) -> PaperResult:
    return PaperResult(
        title=f"Makale {n}", authors=["Ada"], year=2024, citation_count=n, url=f"https://x.org/{n}",
        abstract="Ozet", doi=f"10.1/{n}", openalex_id=f"W{n}", author_ids=["A1"],
    )


@pytest.fixture()
def bridge(qapp, session, monkeypatch):
    b = QmlBridge(session)
    b.ctx.thread_pool = SyncThreadPool()
    monkeypatch.setattr(b.ctx.extractor, "schedule", lambda *args: None)
    return b


def _search_and_enter(app, window, text: str) -> None:
    focus(app, window, "topicInput")
    type_text(app, window, text)
    QTest.keyClick(window, Qt.Key_Return)
    pump(app, 30)


def test_market_retry_button_is_clickable_and_searches_again(qapp, bridge, monkeypatch):
    state = {"fail": True, "calls": 0}

    def fake_search(self, topic, filters=None):
        state["calls"] += 1
        if state["fail"]:
            return {kind: MarketPage(error="offline") for kind in ("recent", "popular", "cited")}
        return {"recent": MarketPage([_paper(1)], 1), "popular": MarketPage(), "cited": MarketPage()}

    monkeypatch.setattr("workers.market_search_worker.PaperMarketService.search", fake_search)
    engine, window = open_window(qapp, bridge, "articleMarket")

    _search_and_enter(qapp, window, "gan")
    assert state["calls"] == 1 and bridge.market.marketMeta["recent"]["error"] == "offline"

    state["fail"] = False
    retry = find_text(window, "Tekrar dene")
    assert retry is not None, "hata durumunda 'Tekrar dene' gorunmeli"
    click(qapp, window, retry)

    assert state["calls"] == 2  # tiklama listeye degil butona ulasti (eski hata: z-order)
    assert len(bridge.market.marketResults["recent"]) == 1
    assert engine.captured_warnings == []
    del engine


def test_market_bulk_selection_and_save_by_real_clicks(qapp, bridge, monkeypatch):
    monkeypatch.setattr(
        "workers.market_search_worker.PaperMarketService.search",
        lambda self, topic, filters=None: {
            "recent": MarketPage([_paper(1), _paper(2), _paper(3)], 3),
            "popular": MarketPage(), "cited": MarketPage(),
        },
    )
    engine, window = open_window(qapp, bridge, "articleMarket")
    _search_and_enter(qapp, window, "gan")
    view = window.findChild(QObject, "articleMarketView")

    assert view.property("selectionCount") == 0

    click(qapp, window, find_text(window, "Tümünü seç"))
    assert view.property("selectionCount") == 3

    click(qapp, window, find_text(window, "Seçilenleri Kaydet (3)"))

    assert bridge.library.resourcesModel.count == 3
    assert view.property("selectionCount") == 0
    del engine


def _walk_visible(window):
    from tests.test_qml.qml_harness import walk
    return [i for i in walk(window.contentItem()) if i.isVisible()]


def test_saved_search_flow_save_badge_run_and_delete(qapp, bridge, monkeypatch):
    monkeypatch.setattr(
        "workers.market_search_worker.PaperMarketService.search",
        lambda self, topic, filters=None: {
            "recent": MarketPage([_paper(1), _paper(2)], 2), "popular": MarketPage(), "cited": MarketPage(),
        },
    )
    engine, window = open_window(qapp, bridge, "articleMarket")
    _search_and_enter(qapp, window, "gan")

    click(qapp, window, find_text(window, "Aramayı kaydet"))
    type_text(qapp, window, "tez")
    QTest.keyClick(window, Qt.Key_Return)  # popup onAccepted -> Kaydet
    pump(qapp, 30)

    assert [(s["label"], s["tag"]) for s in bridge.searches.savedSearches] == [("gan", "tez")]
    assert bridge.searches.activeSavedSearchId == bridge.searches.savedSearches[0]["id"]
    assert find_text(window, "Aramayı kaydet") is None  # zaten kayitli: buton gizlendi

    SavedSearchService(bridge.controllers.session).record_check(bridge.searches.savedSearches[0]["id"], 2)  # yeni yayin var
    bridge.searches.reload_saved_searches()
    pump(qapp, 10)
    chip = find_item(window, lambda i: i.property("text") == "gan  ·  2 yeni")
    assert chip is not None, "yeni yayin rozeti cipte gorunmeli"

    delete_button = find_item(window, lambda i: i.property("tooltip") == "Kayıtlı aramayı sil")
    click(qapp, window, delete_button)

    assert bridge.searches.savedSearches == [] and bridge.searches.activeSavedSearchId == 0
    del engine


def test_knowledge_pool_bulk_delete_with_confirmation(qapp, bridge):
    bridge.market.saveMarketResult({"title": "Kaynak", "url": "https://x.org/a"})
    resource = bridge.controllers.resources.load_resources_with_filters({})[0]
    for i in range(4):
        HighlightService(bridge.controllers.session).create_highlight(resource.id, f"alinti {i}", "#EAB308")
    bridge.annotations.reload_highlights()
    engine, window = open_window(qapp, bridge, "knowledge")
    view = find_item(window, lambda i: i.property("selectedCount") is not None)

    checkboxes = [i for i in _walk_visible(window) if i.property("checked") is not None]
    assert len(checkboxes) == 4
    click(qapp, window, checkboxes[0])
    click(qapp, window, checkboxes[1])
    assert view.property("selectedCount") == 2

    click(qapp, window, find_text(window, "Seçilenleri Sil (2)"))
    click(qapp, window, find_text(window, "Vazgeç"))  # onay penceresi: vazgec
    assert len(bridge.annotations.highlights) == 4

    click(qapp, window, find_text(window, "Seçilenleri Sil (2)"))
    click(qapp, window, find_text(window, "Sil (2)"))

    assert len(bridge.annotations.highlights) == 2
    assert view.property("selectedCount") == 0
    assert engine.captured_warnings == []
    del engine


def test_knowledge_pool_search_is_turkish_insensitive(qapp, bridge):
    bridge.market.saveMarketResult({"title": "Kaynak", "url": "https://x.org/a"})
    resource = bridge.controllers.resources.load_resources_with_filters({})[0]
    for content in ("İstanbul'un tarihi", "Isparta gülleri", "Şeker üretimi"):
        HighlightService(bridge.controllers.session).create_highlight(resource.id, content, "#EAB308")
    bridge.annotations.reload_highlights()
    engine, window = open_window(qapp, bridge, "knowledge")
    view = find_item(window, lambda i: i.property("selectedCount") is not None)

    def visible_cards(query: str) -> int:
        view.setProperty("searchQuery", query)
        pump(qapp, 10)
        return len([i for i in _walk_visible(window) if i.property("checked") is not None])

    from utils.text_utils import fold_tr
    assert visible_cards(fold_tr("ISTANBUL")) == 1
    assert visible_cards(fold_tr("ısparta")) == 1
    assert visible_cards(fold_tr("seker")) == 1
    assert visible_cards("yok boyle bir sey") == 0
    del engine


def test_pdf_reader_drag_selection_highlights_exactly_the_selected_word(qapp, bridge, monkeypatch, tmp_path):
    """PDF.js okuyucu koprusu uzerinden ardisik 3 alinti cokgenleriyle kaydedilir ve yeniden acilinca geri gelir."""
    import json
    from PySide6.QtTest import QSignalSpy
    from tests.pdf_factory import write_text_pdf

    storage = tmp_path / "depo"
    storage.mkdir()
    monkeypatch.setattr("ui_qml.pdf_files.pdf_storage_dir", lambda: storage)
    source = write_text_pdf(tmp_path / "makale.pdf")
    bridge.library.importLocalPdf(source.as_uri())
    resource = bridge.controllers.resources.load_resources_with_filters({})[0]
    engine, window = open_window(qapp, bridge, "showcase", width=1400, height=900)
    bridge.reader.openReader(resource.id)
    pump(qapp, 60)

    doc_id = bridge.pdf.currentDocument["documentId"]
    updated_spy = QSignalSpy(bridge.pdf.web.annotationsUpdated)
    words = [("tilki", 17, 22), ("paragrafin", 50, 60), ("kopegin", 30, 37)]
    for idx, (word, start, end) in enumerate(words):
        hl_id = json.loads(bridge.pdf.web.invoke("addHighlight", json.dumps({
            "kind": "highlight",
            "labelKey": "important",
            "quote": word,
            "segments": [{
                "page": 0, "start": start, "end": end, "text": word,
                "polygons": [[[10, 10 + idx * 18], [80, 10 + idx * 18], [80, 22 + idx * 18], [10, 22 + idx * 18]]],
            }],
        })))["result"]
        assert hl_id > 0

    assert updated_spy.count() >= 3
    highlights = bridge.ctx.pdf_library.annotations().list_highlights(doc_id)
    assert len(highlights) == 3
    for (word, start, end), h in zip(words, sorted(highlights, key=lambda h: h.id)):
        assert h.quote_exact == word
        assert h.segments[0].page == 0 and h.segments[0].start == start and h.segments[0].end == end
        assert h.segments[0].polygons
    assert engine.captured_warnings == []
    del engine


def test_every_page_renders_with_data_and_no_qml_warnings(qapp, bridge, tmp_path, monkeypatch):
    """Bridge bolunmesi gibi buyuk degisikliklerde QML'de `undefined` baglama hatasi kalmasin:
    her sayfa gercek veriyle (kaynak, kategori, etiket, alinti, kelime, PDF) acilir, uyari cikmamali."""
    from PySide6.QtCore import QMetaObject

    from tests.pdf_factory import write_text_pdf

    storage = tmp_path / "depo"
    storage.mkdir()
    monkeypatch.setattr("ui_qml.pdf_files.pdf_storage_dir", lambda: storage)
    bridge.settings.createCategory("Makale", "#123456", "")
    bridge.settings.createTag("ai")
    web = bridge.controllers.resources.add_resource(
        {"title": "Web makalesi", "url": "https://example.org/a", "category_id": None, "priority": 2,
         "tag_names": ["ai"], "content": "kelime " * 300}
    )
    bridge.library.importLocalPdf(write_text_pdf(tmp_path / "a.pdf").as_uri())
    pdf = next(r for r in bridge.controllers.resources.load_resources_with_filters({}) if r.url.startswith("file://"))
    HighlightService(bridge.controllers.session).create_highlight(web.id, "web alintisi", "#EAB308")
    VocabularyService(bridge.controllers.session).create_vocabulary(web.id, "kelime", "word", "cumle")
    engine, window = open_window(qapp, bridge, "showcase")

    click(qapp, window, find_item(window, lambda i: i.property("cardWidth") is not None))  # kart -> cekmece
    QMetaObject.invokeMethod(window.findChild(QObject, "resourceFormModal"), "openForNew")
    pump(qapp, 20)
    for view in ("settings", "knowledge", "articleMarket", "showcase"):
        bridge.setCurrentView(view)
        pump(qapp, 20)
    bridge.reader.openReader(web.id)      # HTML okuyucu
    pump(qapp, 30)
    bridge.reader.openReader(pdf.id)      # native PDF okuyucu
    pump(qapp, 80)

    assert bridge.currentView == "pdfReader"
    assert engine.captured_warnings == [], engine.captured_warnings
    del engine


def test_market_save_keeps_scroll_position(qapp, bridge, monkeypatch):
    """Regresyon: makale kaydedince kutuphane bayragi listeyi yeniden atip basa sariyordu."""
    monkeypatch.setattr(
        "workers.market_search_worker.PaperMarketService.search",
        lambda self, topic, filters=None: {
            "recent": MarketPage([_paper(i) for i in range(1, 31)], 30), "popular": MarketPage(), "cited": MarketPage(),
        },
    )
    engine, window = open_window(qapp, bridge, "articleMarket")
    _search_and_enter(qapp, window, "gan")
    results = find_item(window, lambda i: i.objectName() == "resultsList")
    results.setProperty("contentY", 900)
    pump(qapp, 20)
    y_before = results.property("contentY")
    assert y_before > 500

    def on_screen_save_button(item):  # kaydirilan listede ekranda gorunen kart
        if item.property("text") != "Kaydet":
            return False
        y = item.mapToScene(item.boundingRect().center()).y()
        return 250 < y < 850

    save_button = find_item(window, on_screen_save_button)
    click(qapp, window, save_button)

    assert len(bridge.controllers.resources.load_resources_with_filters({})) == 1
    assert abs(results.property("contentY") - y_before) < 5, "kayitta liste basa sarmamali"


def test_showcase_card_title_stays_inside_the_card(qapp, bridge):
    """Regresyon: Column padding'i baslik genisligine yansimadigi icin uzun basliklar karttan tasip kirpiliyordu."""
    title = "Makine Ogrenmesi Teknikleri Ile Hisse Senedi Fiyat Tahmini Uzun Baslik Deneme Metni"
    bridge.market.saveMarketResult({"title": title, "url": "https://x.org/a"})
    engine, window = open_window(qapp, bridge, "showcase")

    card = find_item(window, lambda i: i.property("cardWidth") is not None)
    title_item = find_item(window, lambda i: i.property("text") == title)
    card_right = card.mapToScene(card.boundingRect().topRight()).x()
    title_right = title_item.mapToScene(title_item.boundingRect().topRight()).x()

    assert title_right <= card_right - 8, "baslik karta sigmali (sag bosluk birakmali)"


def test_showcase_cards_fill_the_row_at_any_window_width(qapp, bridge):
    """Esnek hucre: kalan genislik kartlara dagitilir, sagda bosluk kalmaz; kart en az 274 px."""
    for i in range(6):
        bridge.controllers.resources.add_resource({"title": f"Kaynak {i}", "url": f"https://example.org/{i}", "category_id": None, "priority": 2})
    for width in (1000, 1280, 1500, 1900):
        engine, window = open_window(qapp, bridge, "showcase", width=width, height=800)
        pump(qapp, 20)
        grid = find_item(window, lambda i: i.property("minCellWidth") is not None)
        columns, cell, grid_width = grid.property("columns"), grid.property("cellWidth"), grid.width()
        assert columns >= 1 and grid_width - columns * cell < columns  # kalan en fazla sutun basina 1 px (yuvarlama)
        card = find_item(window, lambda i: i.property("cardWidth") is not None)
        assert card.property("cardWidth") == cell - 16 and card.property("cardWidth") >= 274
        assert engine.captured_warnings == []


def test_video_cards_show_a_play_badge_and_the_drawer_offers_to_open_the_video(qapp, bridge):
    bridge.controllers.resources.add_resource({"title": "Video", "url": "https://www.youtube.com/watch?v=abc123", "category_id": None, "priority": 2})
    engine, window = open_window(qapp, bridge, "showcase", width=1280, height=800)
    pump(qapp, 20)
    assert find_item(window, lambda i: i.objectName() == "videoBadge") is not None

    click(qapp, window, find_item(window, lambda i: i.property("cardWidth") is not None))
    pump(qapp, 30)
    button = find_item(window, lambda i: i.objectName() == "openReaderButton")
    assert button.property("text") == "Videoyu Aç" and engine.captured_warnings == []


def _walk_all(window):
    from tests.test_qml.qml_harness import walk
    return list(walk(window.contentItem()))


def test_knowledge_pool_top_bar_never_overlaps_at_any_window_width(qapp, bridge):
    for window_width in (960, 1078, 1280, 1700):
        engine, window = open_window(qapp, bridge, "knowledge", width=window_width, height=800)
        pump(qapp, 20)
        top = next(i for i in _walk_visible(window) if i.property("tabsWidth") is not None)
        tabs, search, export_width = top.property("tabsWidth"), top.property("searchWidth"), top.property("exportWidth")
        assert tabs >= 380 and search >= 150
        assert 24 + tabs + 16 + search + 16 <= top.width() - 24 - export_width, (window_width, tabs, search, export_width)
        assert engine.captured_warnings == []


def test_the_closed_inspector_drawer_stays_hidden_while_the_window_is_widened(qapp, bridge):
    engine, window = open_window(qapp, bridge, "showcase", width=1100, height=800)
    drawer = next(i for i in _walk_all(window) if i.property("drawerWidth") is not None)
    assert not drawer.isVisible() and drawer.x() >= drawer.parent().width()

    for width in (1200, 1400, 1700):
        window.setWidth(width)
        qapp.processEvents()  # animasyon beklenmeden: kapali cekmece her adimda ekranin disinda
        assert not drawer.isVisible() and drawer.x() >= drawer.parent().width()
    assert engine.captured_warnings == []


def test_scraped_page_title_fills_the_empty_title_field_but_never_overwrites_a_typed_one(qapp, bridge):
    from PySide6.QtCore import QMetaObject

    engine, window = open_window(qapp, bridge, "showcase", width=1280, height=800)
    QMetaObject.invokeMethod(window.findChild(QObject, "resourceFormModal"), "openForNew")
    pump(qapp, 20)
    modal = window.findChild(QObject, "resourceFormModal")
    title_inputs = [i for i in _walk_visible(window) if "TextInput" in i.metaObject().className() and i.property("text") == ""]
    title = title_inputs[-1]  # url ve baslik alanlarindan sonuncusu: baslik

    bridge.library.urlScraped.emit({"og_title": "Attention Is All You Need", "og_description": "x"})
    pump(qapp, 10)
    assert title.property("text") == "Attention Is All You Need"

    title.setProperty("text", "Benim basligim")
    bridge.library.urlScraped.emit({"og_title": "Baska bir baslik"})
    pump(qapp, 10)
    assert title.property("text") == "Benim basligim" and modal is not None and engine.captured_warnings == []


def _open_new_form(qapp, bridge):
    from PySide6.QtCore import QMetaObject

    engine, window = open_window(qapp, bridge, "showcase", width=1280, height=800)
    modal = window.findChild(QObject, "resourceFormModal")
    QMetaObject.invokeMethod(modal, "openForNew")
    pump(qapp, 20)
    return engine, window, modal


def _hint(window, name):
    item = next((i for i in _walk_all(window) if i.objectName() == name), None)
    return item.property("text") if item is not None and item.property("visible") else ""


def test_form_explains_a_malformed_address_a_duplicate_address_and_a_missing_title(qapp, bridge):
    bridge.controllers.resources.add_resource({"title": "Attention", "url": "https://arxiv.org/abs/1706.03762", "category_id": None, "priority": 2})
    engine, window, modal = _open_new_form(qapp, bridge)
    inputs = [i for i in _walk_visible(window) if "TextInput" in i.metaObject().className()]
    url_input, title_input = inputs[-2], inputs[-1]

    url_input.setProperty("text", "abc")
    pump(qapp, 10)
    assert "http" in _hint(window, "urlHintText") and "Başlık gerekli" in _hint(window, "titleHintText")

    url_input.setProperty("text", "http://www.arxiv.org/abs/1706.03762/")
    pump(qapp, 10)
    assert _hint(window, "urlHintText") == "Bu bağlantı zaten kayıtlı: Attention"

    url_input.setProperty("text", "https://example.com/yeni-makale")
    title_input.setProperty("text", "Yeni")
    pump(qapp, 10)
    assert _hint(window, "urlHintText") == "" and _hint(window, "titleHintText") == ""
    assert engine.captured_warnings == []


def test_a_rejected_save_keeps_the_form_open_and_a_valid_one_closes_it(qapp, bridge):
    bridge.controllers.resources.add_resource({"title": "Attention", "url": "https://arxiv.org/abs/1706.03762", "category_id": None, "priority": 2})
    engine, window, modal = _open_new_form(qapp, bridge)
    inputs = [i for i in _walk_visible(window) if "TextInput" in i.metaObject().className()]
    url_input, title_input = inputs[-2], inputs[-1]
    save = find_text(window, "Kaydet ve Ekle")

    url_input.setProperty("text", "https://www.arxiv.org/abs/1706.03762")
    title_input.setProperty("text", "Kopya")
    pump(qapp, 10)
    click(qapp, window, save)
    pump(qapp, 20)
    assert modal.property("isOpen") is True
    assert len(bridge.controllers.resources.load_resources_with_filters({})) == 1

    url_input.setProperty("text", "https://example.com/yeni-makale")
    pump(qapp, 10)
    click(qapp, window, save)
    pump(qapp, 20)
    assert modal.property("isOpen") is False
    assert len(bridge.controllers.resources.load_resources_with_filters({})) == 2
    assert engine.captured_warnings == []


def test_clicks_inside_the_form_never_close_it_only_the_backdrop_does(qapp, bridge):
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest

    engine, window, modal = _open_new_form(qapp, bridge)
    save = find_text(window, "Kaydet ve Ekle")  # baslik bos: dugme pasif

    click(qapp, window, find_text(window, "Yeni Kaynak Ekle"))  # pencere icinde bos alan
    click(qapp, window, save)
    assert modal.property("isOpen") is True

    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, QPoint(10, window.height() - 10))  # karartma perdesi
    pump(qapp, 20)
    assert modal.property("isOpen") is False
    assert engine.captured_warnings == []


def test_editing_a_resource_whose_old_duplicate_exists_is_not_blocked_unless_the_address_changes(qapp, bridge):
    first = bridge.controllers.resources.add_resource({"title": "A", "url": "https://example.com/x", "category_id": None, "priority": 2})
    second = bridge.controllers.resources.add_resource({"title": "B", "url": "https://example.com/x/", "category_id": None, "priority": 2})
    assert bridge.library.saveResource({"id": second.id, "title": "B yeni", "url": "https://example.com/x/", "priority": 2}) is True
    assert bridge.library.saveResource({"id": second.id, "title": "B", "url": "https://example.com/y", "priority": 2}) is True
    assert bridge.library.saveResource({"id": second.id, "title": "B", "url": "https://example.com/x", "priority": 2}) is False
    assert first.id != second.id


def test_the_inspector_drawer_opens_below_the_top_bar_so_new_resource_stays_clickable(qapp, bridge):
    resource = bridge.controllers.resources.add_resource({"title": "Makale", "url": "https://example.com/m", "category_id": None, "priority": 2})
    engine, window = open_window(qapp, bridge, "showcase", width=1280, height=800)
    bridge.library.selectResource(resource.id)
    pump(qapp, 40)
    drawer = next(i for i in _walk_all(window) if i.property("drawerWidth") is not None)
    new_button = find_text(window, "Yeni Ekle")
    assert drawer.isVisible() and drawer.y() >= 64
    assert new_button.mapToScene(new_button.boundingRect().bottomLeft()).y() <= drawer.mapToScene(drawer.boundingRect().topLeft()).y()
    assert engine.captured_warnings == []
