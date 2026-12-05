"""ReaderBridge.openResourceUrl: yalnizca guvenli semalar ve var olan yerel PDF dis uygulamada acilir."""
import pytest
from PySide6.QtCore import QUrl

from tests.test_qml.qml_harness import SyncThreadPool
from ui_qml.bridge import QmlBridge


@pytest.fixture()
def opened(monkeypatch):
    calls = []
    monkeypatch.setattr("ui_qml.bridges.reader_bridge.QDesktopServices.openUrl", lambda url: calls.append(url))
    return calls


@pytest.fixture()
def bridge(qapp, session):
    b = QmlBridge(session)
    b.ctx.thread_pool = SyncThreadPool()
    return b


@pytest.mark.parametrize("url", ["javascript:alert(1)", "ms-msdt:/id PCWDiagnostic", "file:///C:/Windows/notepad.exe",
                                 "", "kaynak-adi"])
def test_unsafe_urls_blocked(bridge, opened, url):
    errors = []
    bridge.notificationEmitted.connect(lambda kind, msg: errors.append(kind))
    bridge.reader.openResourceUrl(url)
    assert opened == []
    assert errors


def test_https_opened(bridge, opened):
    bridge.reader.openResourceUrl("https://example.com/a")
    assert [u.toString() for u in opened] == ["https://example.com/a"]


def test_existing_local_pdf_opened(bridge, opened, tmp_path):
    pdf = tmp_path / "makale.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    url = QUrl.fromLocalFile(str(pdf)).toString()
    bridge.reader.openResourceUrl(url)
    assert [u.toLocalFile() for u in opened] == [QUrl(url).toLocalFile()]


def test_missing_local_pdf_blocked(bridge, opened, tmp_path):
    bridge.reader.openResourceUrl(QUrl.fromLocalFile(str(tmp_path / "yok.pdf")).toString())
    assert opened == []


@pytest.mark.parametrize("name", ["notlar.docx", "sunum.pptx", "kitap.epub"])
def test_existing_local_document_opened(bridge, opened, tmp_path, name):
    doc = tmp_path / name
    doc.write_bytes(b"x")
    bridge.reader.openResourceUrl(QUrl.fromLocalFile(str(doc)).toString())
    assert len(opened) == 1


@pytest.mark.parametrize("name", ["kur.exe", "betik.bat", "kisayol.lnk", "sayfa.html"])
def test_existing_local_executable_blocked(bridge, opened, tmp_path, name):
    path = tmp_path / name
    path.write_bytes(b"x")
    bridge.reader.openResourceUrl(QUrl.fromLocalFile(str(path)).toString())
    assert opened == []