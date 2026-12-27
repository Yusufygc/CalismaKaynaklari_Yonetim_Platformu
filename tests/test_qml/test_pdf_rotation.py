"""Dondurulmus (/Rotate 90/180/270) PDF'lerin PDF.js sema + kucuk resim destegi ve okuyucu arac komutlari."""
import json

import pytest
from PySide6.QtCore import QObject, QSize, QUrl
from PySide6.QtTest import QSignalSpy

from tests.pdf_factory import write_text_pdf
from tests.test_qml.qml_harness import SyncThreadPool, click, find_item, find_named, open_window, pump
from ui_qml.pdf_thumb_provider import PdfThumbImageProvider
from ui_qml.pdf_web_scheme import PdfSchemeHandler


class _FakeJob(QObject):
    def __init__(self, url: str) -> None:
        super().__init__()
        self._url = QUrl(url)
        self.content_type = None
        self.data = None
        self.error = None

    def requestUrl(self) -> QUrl:
        return self._url

    def reply(self, content_type, device) -> None:
        self.content_type = bytes(content_type)
        self.data = bytes(device.readAll())
        device.close()

    def fail(self, error) -> None:
        self.error = error


@pytest.fixture(params=[90, 180, 270], ids=lambda r: f"rotate{r}")
def view(request, qapp, session, tmp_path, monkeypatch):
    from ui_qml.bridge import QmlBridge

    bridge = QmlBridge(session)
    bridge.ctx.thread_pool = SyncThreadPool()
    monkeypatch.setattr(bridge.ctx.extractor, "schedule", lambda *args: None)
    storage = tmp_path / "depo"
    storage.mkdir()
    monkeypatch.setattr("ui_qml.pdf_files.pdf_storage_dir", lambda: storage)
    bridge.library.importLocalPdf(write_text_pdf(tmp_path / "donuk.pdf", rotate=request.param).as_uri())
    resource = bridge.controllers.resources.load_resources_with_filters({})[0]
    engine, window = open_window(qapp, bridge, "showcase", width=1400, height=900)
    bridge.reader.openReader(resource.id)
    pump(qapp, 60)
    yield qapp, bridge, window, engine, request.param
    del engine


def test_rotated_pdf_is_served_and_thumbnailed_with_correct_orientation(view):
    qapp, bridge, window, engine, rotation = view
    doc_id = bridge.pdf.currentDocument["documentId"]

    handler = PdfSchemeHandler(bridge.ctx.pdf_paths)
    job = _FakeJob(f"pkm-pdf://doc/{doc_id}.pdf")
    handler.requestStarted(job)
    assert job.error is None and job.content_type == b"application/pdf" and job.data.startswith(b"%PDF-")

    thumb = PdfThumbImageProvider(bridge.ctx.pdf_paths).requestImage(f"{doc_id}/0", QSize(), QSize(180, 0))
    assert not thumb.isNull()
    if rotation in (90, 270):
        assert thumb.width() > thumb.height()
    else:
        assert thumb.height() > thumb.width()
    assert engine.captured_warnings == []


def test_topbar_controls_dispatch_rotate_spread_theme_and_page_commands(view):
    qapp, bridge, window, engine, _rotation = view
    spy = QSignalSpy(bridge.pdf.web.commandSent)
    reader = find_named(window, "pdfReaderView")

    click(qapp, window, find_item(window, lambda i: i.property("tooltip") == "90 derece döndür"))
    click(qapp, window, find_item(window, lambda i: i.property("tooltip") == "Çift Sayfa Görünümü"))
    click(qapp, window, find_item(window, lambda i: str(i.property("tooltip") or "").startswith("Okuma Teması:")))
    reader.sendCmd("goToPage", {"page": 0})
    pump(qapp, 20)

    cmds = [json.loads(spy.at(i)[0]) for i in range(spy.count())]
    assert {"cmd": "rotate"} in cmds
    assert {"cmd": "setSpread", "mode": "odd"} in cmds
    assert {"cmd": "setReadingTheme", "theme": "sepia"} in cmds
    assert {"cmd": "goToPage", "page": 0} in cmds
    assert reader.property("spreadMode") == "odd"
    assert reader.property("readingTheme") == "sepia"
    assert engine.captured_warnings == []
