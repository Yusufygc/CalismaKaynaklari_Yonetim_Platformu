"""Okuma durumu uctan uca (gercek QML + PDF.js koprusu): kaldigin yer kaydedilir, okuyucu yeniden
acilinca `documentPayloadChanged` icinde `readingState` ile geri verilir; kartta ilerleme gorunur."""
import json

import pytest
from PySide6.QtTest import QSignalSpy

from tests.pdf_factory import write_outline_pdf
from tests.test_qml.qml_harness import SyncThreadPool, find_named, open_window, pump
from ui_qml.bridge import QmlBridge

PAGES = ["A", "B", "C", "D", "E", "F"]


@pytest.fixture()
def env(qapp, session, tmp_path, monkeypatch):
    bridge = QmlBridge(session)
    bridge.ctx.thread_pool = SyncThreadPool()
    monkeypatch.setattr(bridge.ctx.extractor, "schedule", lambda *args: None)
    storage = tmp_path / "depo"
    storage.mkdir()
    monkeypatch.setattr("ui_qml.pdf_files.pdf_storage_dir", lambda: storage)
    bridge.library.importLocalPdf(write_outline_pdf(tmp_path / "altı-sayfa.pdf", PAGES).as_uri())
    resource = bridge.controllers.resources.load_resources_with_filters({})[0]
    engine, window = open_window(qapp, bridge, "showcase", width=1400, height=900)
    yield qapp, bridge, window, engine, resource
    del engine


def _open(qapp, bridge, resource):
    spy = QSignalSpy(bridge.pdf.web.documentPayloadChanged)
    bridge.reader.openReader(resource.id)
    pump(qapp, 60)
    return [json.loads(spy.at(i)[0]) for i in range(spy.count())]


def _document_id(bridge, resource) -> int:
    return bridge.ctx.pdf_library.documents().document_for_resource(resource.id).id


def test_reader_returns_to_the_saved_position_and_zoom_after_reopening(env):
    qapp, bridge, window, engine, resource = env
    _open(qapp, bridge, resource)
    assert find_named(window, "pdfReaderView") is not None

    bridge.pdf.web.onReadingState(2, 12.0, 140.5, 1.2, 2)
    bridge.reader.closeReader()  # kapanista bekleyen kayit hemen yazilir
    pump(qapp, 30)

    state = bridge.ctx.pdf_library.reading().get(_document_id(bridge, resource))
    assert state is not None and state.last_page == 2 and state.zoom == pytest.approx(1.2, abs=0.01)
    assert state.loc_x == pytest.approx(12.0, abs=0.5) and state.loc_y == pytest.approx(140.5, abs=0.5)

    payloads = _open(qapp, bridge, resource)
    assert payloads
    restored = payloads[-1]["readingState"]
    assert restored["hasState"] is True
    assert restored["page"] == 2
    assert restored["x"] == pytest.approx(12.0, abs=0.5)
    assert restored["y"] == pytest.approx(140.5, abs=0.5)
    assert restored["zoom"] == pytest.approx(1.2, abs=0.01)
    assert engine.captured_warnings == []


def test_first_open_starts_at_the_top_and_does_not_write_a_state_by_itself(env):
    qapp, bridge, _window, engine, resource = env

    payloads = _open(qapp, bridge, resource)

    assert bridge.pdf.web.metrics["currentPage"] == 0
    assert payloads[-1]["readingState"]["hasState"] is False
    assert bridge.ctx.pdf_library.reading().get(_document_id(bridge, resource)) is None
    assert engine.captured_warnings == []


def test_reopening_does_not_overwrite_the_saved_state_with_page_zero(env):
    qapp, bridge, _window, engine, resource = env
    _open(qapp, bridge, resource)
    bridge.pdf.web.onReadingState(3, 0.0, 200.0, 1.1, 3)
    bridge.reader.closeReader()
    pump(qapp, 30)

    _open(qapp, bridge, resource)
    bridge.reader.closeReader()  # hicbir sey yapmadan kapat
    pump(qapp, 30)

    state = bridge.ctx.pdf_library.reading().get(_document_id(bridge, resource))
    assert state.last_page == 3
    assert engine.captured_warnings == []


def test_library_card_shows_reading_progress_after_the_reader_closes(env):
    qapp, bridge, _window, engine, resource = env
    model = bridge.library.resourcesModel
    index = model.index(0, 0)
    role = next(r for r, n in model.roleNames().items() if bytes(n) == b"readingProgress")
    assert model.data(index, role) == 0.0

    _open(qapp, bridge, resource)
    bridge.pdf.web.onReadingState(2, 0.0, 100.0, 1.0, 2)
    bridge.reader.closeReader()
    pump(qapp, 30)

    state = bridge.ctx.pdf_library.reading().get(_document_id(bridge, resource))
    assert state.max_page == 2
    assert model.data(index, role) == pytest.approx(3 / len(PAGES))
    assert engine.captured_warnings == []
