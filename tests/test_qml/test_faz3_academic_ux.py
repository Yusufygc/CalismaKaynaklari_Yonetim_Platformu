from services.highlight_service import HighlightService
"""Faz 3 UX testleri: vitrin PDF/kunye rozetleri, cekmece akademik ozeti ve APA kopyalama,
HTML okuyucu alinti paneli ve PDF baglama dugmesi."""
from PySide6.QtGui import QGuiApplication

from tests.pdf_factory import write_text_pdf
from tests.test_qml.qml_harness import SyncThreadPool, click, find_item, find_named, open_window, pump
from ui_qml.bridge import QmlBridge


def _make_bridge(session, tmp_path, monkeypatch) -> QmlBridge:
    storage = tmp_path / "depo"
    storage.mkdir()
    monkeypatch.setattr("ui_qml.pdf_files.pdf_storage_dir", lambda: storage)
    bridge = QmlBridge(session)
    bridge.ctx.thread_pool = SyncThreadPool()
    monkeypatch.setattr(bridge.ctx.extractor, "schedule", lambda *args: None)
    monkeypatch.setattr(bridge.ctx, "auto_metadata_enabled", lambda: False)
    return bridge


def test_showcase_card_shows_pdf_badge_and_paper_meta(qapp, session, tmp_path, monkeypatch):
    bridge = _make_bridge(session, tmp_path, monkeypatch)
    pdf_path = write_text_pdf(tmp_path / "attention.pdf", ["Attention mechanism sample text layer"])
    bridge.library.importLocalPdf(pdf_path.as_uri())
    pdf_res = bridge.controllers.resources.load_resources_with_filters({})[0]
    bridge.controllers.resources.update_resource(pdf_res.id, {
        "title": "Attention Is All You Need",
        "extra_metadata": {
            "authors": ["Ashish Vaswani", "Noam Shazeer"],
            "year": 2017,
            "venue": "NeurIPS",
            "doi": "10.5555/3295222.3295349",
            "citation_count": 120000,
        },
    })
    bridge.controllers.resources.add_resource({
        "title": "Düz Web Yazısı", "url": "https://example.org/blog", "category_id": None, "priority": 2,
    })
    bridge.library.reload()

    engine, window = open_window(qapp, bridge, "showcase", width=1300, height=900)
    pump(qapp, 30)

    badges = [i for i in _walk_visible(window) if i.objectName() == "pdfBadge"]
    metas = [i.property("text") for i in _walk_visible(window) if i.objectName() == "cardPaperMeta"]
    assert len(badges) == 1
    assert "Vaswani vd. · 2017" in metas
    assert engine.captured_warnings == []
    del engine


def test_inspector_drawer_shows_academic_summary_pdf_label_and_copies_apa(qapp, session, tmp_path, monkeypatch):
    bridge = _make_bridge(session, tmp_path, monkeypatch)
    pdf_path = write_text_pdf(tmp_path / "paper.pdf", ["Sample academic paper content"])
    bridge.library.importLocalPdf(pdf_path.as_uri())
    pdf_res = bridge.controllers.resources.load_resources_with_filters({})[0]
    bridge.controllers.resources.update_resource(pdf_res.id, {
        "title": "Deep Learning Survey",
        "extra_metadata": {
            "authors": ["Yann LeCun", "Yoshua Bengio", "Geoffrey Hinton"],
            "year": 2015,
            "venue": "Nature",
            "doi": "10.1038/nature14539",
        },
    })
    bridge.library.reload()

    engine, window = open_window(qapp, bridge, "showcase", width=1300, height=900)
    bridge.library.selectResource(pdf_res.id)
    pump(qapp, 40)

    assert find_named(window, "inspectorPaperMeta").isVisible()
    assert find_named(window, "openReaderButton").property("text") == "PDF'i Aç"

    QGuiApplication.clipboard().clear()
    click(qapp, window, find_named(window, "drawerCopyApaButton"))
    apa = QGuiApplication.clipboard().text()
    assert "Deep Learning Survey" in apa and "2015" in apa
    assert engine.captured_warnings == []
    del engine


def test_html_reader_highlights_panel_and_attach_pdf_button(qapp, session, tmp_path, monkeypatch):
    bridge = _make_bridge(session, tmp_path, monkeypatch)
    web = bridge.controllers.resources.add_resource({
        "title": "Web Makalesi",
        "url": "https://example.org/makale",
        "category_id": None,
        "priority": 2,
        "content": "Bu birinci cumle ornektir. Ikinci cumlede terim gecmektedir.",
    })
    HighlightService(bridge.controllers.session).create_highlight(web.id, "birinci cumle", "#EAB308")
    bridge.annotations.reload_highlights()

    engine, window = open_window(qapp, bridge, "showcase", width=1300, height=900)
    bridge.reader.openReader(web.id)
    pump(qapp, 40)

    assert find_named(window, "readerTopAttachPdfButton").isVisible()
    panel = find_named(window, "readerHighlightsPanel")
    assert not panel.isVisible()

    click(qapp, window, find_named(window, "readerHighlightsToggle"))
    pump(qapp, 20)
    assert panel.isVisible()
    assert find_item(window, lambda i: i.property("text") == "birinci cumle") is not None

    click(qapp, window, find_named(window, "readerDeleteHighlightButton"))
    pump(qapp, 20)
    assert HighlightService(bridge.controllers.session).get_all() == []
    assert engine.captured_warnings == []
    del engine


def test_card_pin_and_favorite_buttons_toggle_without_opening_drawer(qapp, session, tmp_path, monkeypatch):
    bridge = _make_bridge(session, tmp_path, monkeypatch)
    res = bridge.controllers.resources.add_resource({
        "title": "Pin Favori Test", "url": "https://example.org/test", "category_id": None, "priority": 2,
    })
    bridge.library.reload()
    engine, window = open_window(qapp, bridge, "showcase", width=1300, height=900)
    pump(qapp, 30)

    click(qapp, window, find_item(window, lambda i: i.objectName() == "cardPinButton"))
    click(qapp, window, find_item(window, lambda i: i.objectName() == "cardFavoriteButton"))
    updated = bridge.controllers.resources.get_resource(res.id)
    assert updated.is_pinned is True
    assert updated.is_favorite is True
    assert bridge.library.isDrawerOpen is False

    click(qapp, window, find_item(window, lambda i: i.property("cardWidth") is not None))
    assert bridge.library.isDrawerOpen is True
    assert engine.captured_warnings == []
    del engine


def test_inspector_top_bar_url_pill_never_overlaps_action_buttons(qapp, session, tmp_path, monkeypatch):
    bridge = _make_bridge(session, tmp_path, monkeypatch)
    long_name = "1-Makine-Ogrenmesi-ve-Derin-Ogrenme-Algoritmalarini-Kullanarak-Hisse-Senedi-Fiyat-Tahmini.pdf"
    pdf_path = write_text_pdf(tmp_path / long_name, ["Sample"])
    bridge.library.importLocalPdf(pdf_path.as_uri())
    pdf_res = bridge.controllers.resources.load_resources_with_filters({})[0]
    bridge.library.reload()
    engine, window = open_window(qapp, bridge, "showcase", width=1300, height=900)
    bridge.library.selectResource(pdf_res.id)
    pump(qapp, 40)

    pill = find_named(window, "inspectorUrlPill")
    actions = find_named(window, "inspectorTopActions")
    pill_right = pill.mapToScene(pill.boundingRect().topRight()).x()
    actions_left = actions.mapToScene(actions.boundingRect().topLeft()).x()
    assert pill_right <= actions_left - 4
    assert engine.captured_warnings == []
    del engine


def test_http1_network_factory_disables_http2(qapp, monkeypatch):
    from PySide6.QtCore import QUrl
    from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
    from PySide6.QtQml import QQmlApplicationEngine
    from ui_qml.network_factory import Http1NetworkAccessManagerFactory, install_http1_network_factory

    seen = []

    def fake_create_request(self, op, req, data=None):
        seen.append(req.attribute(QNetworkRequest.Attribute.Http2AllowedAttribute))
        return None

    monkeypatch.setattr(QNetworkAccessManager, "createRequest", fake_create_request)
    nam = Http1NetworkAccessManagerFactory().create(None)
    nam.createRequest(QNetworkAccessManager.Operation.GetOperation, QNetworkRequest(QUrl("https://i.ytimg.com/vi/x/hqdefault.jpg")))
    assert seen == [False]

    engine = QQmlApplicationEngine()
    install_http1_network_factory(engine)
    assert engine.networkAccessManagerFactory() is engine._http1_nam_factory
    del engine


def _walk_visible(window):
    from tests.test_qml.qml_harness import walk
    return [i for i in walk(window.contentItem()) if i.isVisible()]
