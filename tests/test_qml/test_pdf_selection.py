from services.highlight_service import HighlightService
"""HTML okuyucu konum haritasi ve okunamayan PDF'in acilamamasi."""
from tests.test_qml.qml_harness import SyncThreadPool
from ui_qml.bridge import QmlBridge


def test_unreadable_pdf_cannot_be_opened(qapp, session, tmp_path):
    bridge = QmlBridge(session)
    bridge.ctx.thread_pool = SyncThreadPool()
    resource = bridge.controllers.resources.add_resource(
        {"title": "Bozuk", "url": (tmp_path / "yok.pdf").as_uri(), "category_id": None, "priority": 2}
    )

    assert bridge.pdf.openDocument(resource.id) is False
    assert HighlightService(bridge.controllers.session).get_by_resource(resource.id) == []


def test_html_reader_highlight_position_map(qapp, session):
    bridge = QmlBridge(session)
    resource = bridge.controllers.resources.add_resource({"title": "Web", "url": "https://x.org/a", "category_id": None, "priority": 2})

    bridge.annotations.addHighlight(resource.id, "konumsuz", "#EAB308")
    bridge.annotations.addHighlight(resource.id, "konumlu", "#EAB308", {"page": 1, "startIndex": 5, "length": 7})
    bridge.annotations.addHighlight(resource.id, "eksi", "#EAB308", {"page": -1, "startIndex": -1, "length": -1})

    by_content = {h.content: h for h in HighlightService(bridge.controllers.session).get_by_resource(resource.id)}
    assert by_content["konumsuz"].page_number is None
    assert (by_content["konumlu"].page_number, by_content["konumlu"].start_index, by_content["konumlu"].length) == (1, 5, 7)
    assert by_content["eksi"].page_number is None
