"""Bilgi Havuzu > Metinde Ara (gercek QML): yazinca sonuc, tiklayinca okuyucu o sayfada acilir."""
from PySide6.QtTest import QSignalSpy, QTest

from tests.test_pdfkit.test_search_bridge import PAGES, _import, bridge  # noqa: F401  (fixture)
from tests.test_qml.qml_harness import click, find_item, find_named, open_window, pump, wait_until, walk


def _open_tab(qapp, bridge):
    engine, window = open_window(qapp, bridge, "knowledge", width=1400, height=900)
    click(qapp, window, find_named(window, "contentSearchTab"))
    pump(qapp, 10)
    return engine, window


def _type_query(qapp, window, bridge, text):
    bar = find_item(window, lambda i: i.property("placeholder") == "PDF'lerin içinde ara...")
    shown = QSignalSpy(bridge.contentSearch.resultsChanged)
    bar.setProperty("text", text)  # alias -> TextInput.onTextChanged -> searchChanged: gercek yol
    wait_until(lambda: shown.count())
    pump(qapp, 20)


def _reader_opened(bridge):
    return bridge.currentView == "pdfReader" and bool(bridge.reader.currentReaderResource)


def _visible(window, name):
    return [i for i in walk(window.contentItem()) if i.objectName() == name and i.isVisible()]


def test_tab_explains_itself_until_something_is_typed_then_lists_grouped_hits(bridge, qapp, tmp_path):
    resource = _import(bridge, tmp_path, "kuantum", PAGES)
    engine, window = _open_tab(qapp, bridge)
    assert "Yukarıdaki kutuya" in find_named(window, "contentSearchEmpty").property("text")
    assert "Arama, PDF'lerin içindeki metinde" in find_named(window, "indexStatusText").property("text")

    _type_query(qapp, window, bridge, "kuantum")

    assert [t.property("text") for t in _visible(window, "groupTitle")] == [resource.title]
    rows = _visible(window, "hitRow")
    assert len(rows) == 2
    snippets = [s.property("text") for s in _visible(window, "hitSnippet")]
    assert all("<b>Kuantum</b>" in s for s in snippets)
    assert not find_named(window, "contentSearchEmpty").property("visible")
    assert engine.captured_warnings == []


def test_a_query_without_matches_says_so(bridge, qapp, tmp_path):
    _import(bridge, tmp_path, "kuantum", PAGES)
    engine, window = _open_tab(qapp, bridge)

    _type_query(qapp, window, bridge, "olmayankelimexyz")

    assert find_named(window, "contentSearchEmpty").property("text") == "Eşleşme bulunamadı."
    assert engine.captured_warnings == []


def test_clicking_a_hit_opens_the_pdf_reader_on_that_page(bridge, qapp, tmp_path):
    resource = _import(bridge, tmp_path, "kuantum", PAGES)
    engine, window = _open_tab(qapp, bridge)
    _type_query(qapp, window, bridge, "kuantum")
    third_page = next(r for r in _visible(window, "hitRow") if any(i.property("text") == "s. 3" for i in walk(r)))

    click(qapp, window, third_page)  # sonuc sirasi alaka puanina gore: satiri sayfa etiketinden bul
    wait_until(lambda: _reader_opened(bridge) and bridge.pdf.jumpTarget.get("page") == 2)
    pump(qapp, 30)

    assert bridge.currentView == "pdfReader" and bridge.reader.currentReaderResource["id"] == resource.id
    assert bridge.pdf.jumpTarget["page"] == 2
    assert engine.captured_warnings == []


def test_leaving_the_tab_clears_the_results_and_returning_searches_again(bridge, qapp, tmp_path):
    _import(bridge, tmp_path, "kuantum", PAGES)
    engine, window = _open_tab(qapp, bridge)
    _type_query(qapp, window, bridge, "kuantum")
    assert bridge.contentSearch.groups
    view = find_item(window, lambda i: i.property("rawQuery") is not None and i.property("activeTab") is not None)

    view.setProperty("activeTab", 0)  # Alintilar sekmesi
    pump(qapp, 10)
    assert bridge.contentSearch.groups == [] and bridge.contentSearch.query == ""
    shown = QSignalSpy(bridge.contentSearch.resultsChanged)
    view.setProperty("activeTab", 2)
    wait_until(lambda: shown.count())
    pump(qapp, 10)

    assert len(bridge.contentSearch.groups) == 1  # sorgu (kutuda duruyor) yeniden arandi
    assert engine.captured_warnings == []


def test_the_more_link_expands_the_card_to_all_matching_pages(bridge, qapp, tmp_path):
    _import(bridge, tmp_path, "uzun", [[f"kuantum sayfa {i} bu cumle yeterince uzun bir metin olsun diye eklendi"] for i in range(8)])
    engine, window = _open_tab(qapp, bridge)
    _type_query(qapp, window, bridge, "kuantum")
    assert len(_visible(window, "hitRow")) == 5
    more = find_named(window, "moreHits")
    assert "tümünü göster" in more.property("text")

    click(qapp, window, more)
    pump(qapp, 20)

    assert len(_visible(window, "hitRow")) == 8
    assert not find_named(window, "moreHits").property("visible")
    assert engine.captured_warnings == []


def test_unsearchable_pdfs_are_listed_in_a_panel_and_open_in_the_reader(bridge, qapp, tmp_path):
    from tests.pdf_factory import write_outline_pdf

    bridge.library.importLocalPdf(write_outline_pdf(tmp_path / "taranmis.pdf", ["A", "B"]).as_uri())
    QTest.qWait(80)
    engine, window = _open_tab(qapp, bridge)
    link = find_named(window, "unsearchableLink")
    assert link.property("visible") and link.property("text") == "1 PDF aranamıyor"
    assert not find_named(window, "unsearchablePanel").property("visible")

    click(qapp, window, link)
    pump(qapp, 10)
    item = _visible(window, "unsearchableItem")[0]
    click(qapp, window, item)
    wait_until(lambda: _reader_opened(bridge))
    pump(qapp, 20)

    assert bridge.currentView == "pdfReader"
    assert engine.captured_warnings == []


def test_a_hit_opens_the_reader_with_the_word_in_the_search_bar_and_the_page_scrolled_to_it(bridge, qapp, tmp_path):
    lines = [f"satir {i} bu cumle yeterince uzun bir metin olsun diye eklendi" for i in range(24)] + ["ÖRNEK burada geciyor ve devam ediyor"]
    resource = _import(bridge, tmp_path, "uzunsayfa", [lines])
    engine, window = _open_tab(qapp, bridge)
    _type_query(qapp, window, bridge, "ornek")

    click(qapp, window, _visible(window, "hitRow")[0])

    def jump_applied():
        found = find_item(window, lambda i: i.property("searchOpen") is not None and i.property("appliedJumpToken") is not None)
        return _reader_opened(bridge) and found and found.property("appliedJumpToken") == bridge.pdf.jumpTarget.get("token")

    wait_until(jump_applied)
    pump(qapp, 30)

    assert bridge.currentView == "pdfReader" and bridge.reader.currentReaderResource["id"] == resource.id
    reader = find_item(window, lambda i: i.property("searchOpen") is not None and i.property("appliedJumpToken") is not None)
    assert reader.property("searchOpen") is True
    assert find_named(window, "searchInput").property("text") == "ÖRNEK"  # PDFium'un eslestirecegi ozgun yazim
    assert reader.property("appliedJumpToken") == bridge.pdf.jumpTarget["token"]
    assert bridge.pdf.jumpTarget["y"] > 400
    assert engine.captured_warnings == []


def test_the_library_search_box_is_debounced_and_has_a_pdf_content_toggle(bridge, qapp, tmp_path):
    _import(bridge, tmp_path, "belge", [["Birinci sayfa papatya bahcesi hakkinda bir metin. bu cumle yeterince uzun bir metin olsun diye eklendi"]])
    engine, window = open_window(qapp, bridge, "showcase", width=1400, height=900)
    toggle = find_named(window, "contentSearchToggle")
    assert toggle.property("visible") and bridge.library.searchInContent is False

    click(qapp, window, toggle)
    assert bridge.library.searchInContent is True

    bar = find_item(window, lambda i: i.property("placeholder") == "Kaynaklarda ara (başlık, not veya URL)...")
    bar.setProperty("text", "papatya")
    assert bridge.library.resourcesModel.rowCount() == 1 and bridge.library.filters["keyword"] == ""  # duraklayana dek suzulmedi
    wait_until(lambda: bridge.library.filters["keyword"] == "papatya")
    pump(qapp, 10)
    assert bridge.library.filters["keyword"] == "papatya" and bridge.library.resourcesModel.rowCount() == 1
    assert engine.captured_warnings == []
