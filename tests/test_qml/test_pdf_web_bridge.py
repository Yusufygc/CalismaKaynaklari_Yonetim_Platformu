"""PDF.js (`QtWebEngine`) altyapisi: `PdfSchemeHandler`, `PdfThumbImageProvider`, `PdfWebBridge` ve
Bilgi Havuzu -> acik okuyucu silme senkronu."""
import json
from pathlib import Path

from PySide6.QtCore import QObject, QSize, QUrl

from tests.pdf_factory import write_text_pdf
from tests.test_qml.qml_harness import SyncThreadPool
from ui_qml.bridge import QmlBridge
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


def _make_pdf_env(session, tmp_path, monkeypatch):
    storage = tmp_path / "depo"
    storage.mkdir()
    monkeypatch.setattr("ui_qml.pdf_files.pdf_storage_dir", lambda: storage)
    bridge = QmlBridge(session)
    bridge.ctx.thread_pool = SyncThreadPool()
    monkeypatch.setattr(bridge.ctx.extractor, "schedule", lambda *args: None)
    monkeypatch.setattr(bridge.ctx, "auto_metadata_enabled", lambda: False)
    pdf_path = write_text_pdf(tmp_path / "ornek.pdf", ["Sample PDF text layer for web bridge testing " * 3])
    bridge.library.importLocalPdf(pdf_path.as_uri())
    resource = bridge.controllers.resources.load_resources_with_filters({})[0]
    assert bridge.pdf.openDocument(resource.id)
    doc_id = bridge.pdf.currentDocument["documentId"]
    return bridge, resource, doc_id


def test_scheme_handler_serves_viewer_qwebchannel_pdf_and_blocks_traversal(qapp, session, tmp_path, monkeypatch):
    bridge, _res, doc_id = _make_pdf_env(session, tmp_path, monkeypatch)
    handler = PdfSchemeHandler(bridge.ctx.pdf_paths)

    index_job = _FakeJob("pkm-pdf://viewer/index.html")
    handler.requestStarted(index_job)
    assert index_job.error is None and b"PKM PDF Okuyucu" in index_job.data

    qwc_job = _FakeJob("pkm-pdf://viewer/qwebchannel.js")
    handler.requestStarted(qwc_job)
    assert qwc_job.error is None and b"QWebChannel" in qwc_job.data

    pdf_job = _FakeJob(f"pkm-pdf://doc/{doc_id}.pdf")
    handler.requestStarted(pdf_job)
    assert pdf_job.error is None and pdf_job.content_type == b"application/pdf"
    assert pdf_job.data.startswith(b"%PDF-")

    traversal_job = _FakeJob("pkm-pdf://viewer/../../CLAUDE.md")
    handler.requestStarted(traversal_job)
    assert traversal_job.error is not None

    bad_doc_job = _FakeJob("pkm-pdf://doc/notanid.pdf")
    handler.requestStarted(bad_doc_job)
    assert bad_doc_job.error is not None


def test_thumb_provider_renders_and_caches_page_image(qapp, session, tmp_path, monkeypatch):
    bridge, _res, doc_id = _make_pdf_env(session, tmp_path, monkeypatch)
    provider = PdfThumbImageProvider(bridge.ctx.pdf_paths)

    img1 = provider.requestImage(f"{doc_id}/0", QSize(), QSize(180, 0))
    img2 = provider.requestImage(f"{doc_id}/0", QSize(), QSize(180, 0))

    assert not img1.isNull() and img1.width() > 50
    assert img1.size() == img2.size()
    assert provider.requestImage(f"{doc_id}/999", QSize(), QSize(180, 0)).isNull()


def test_web_bridge_rich_highlight_underline_area_note_term_and_embedded(qapp, session, tmp_path, monkeypatch):
    bridge, _res, doc_id = _make_pdf_env(session, tmp_path, monkeypatch)
    web = bridge.pdf.web
    payloads = []
    web.annotationsUpdated.connect(lambda raw: payloads.append(json.loads(raw)))

    # Highlight (multi-segment)
    hl_res = json.loads(web.invoke("addHighlight", json.dumps({
        "kind": "highlight", "labelKey": "finding", "quote": "bulgu metni",
        "segments": [
            {"page": 0, "start": 0, "end": 5, "text": "bulgu", "polygons": [[[10, 10], [50, 10], [50, 20], [10, 20]]]},
            {"page": 0, "start": 6, "end": 11, "text": "metni", "polygons": [[[10, 25], [50, 25], [50, 35], [10, 35]]]},
        ],
    })))["result"]
    assert hl_res > 0

    # Underline
    ul_res = json.loads(web.invoke("addHighlight", json.dumps({
        "kind": "underline", "labelKey": "method", "quote": "yontem",
        "segments": [{"page": 0, "start": 20, "end": 26, "text": "yontem", "polygons": [[[10, 40], [60, 40], [60, 50], [10, 50]]]}],
    })))["result"]
    assert ul_res > 0

    # Area
    area_res = json.loads(web.invoke("addHighlight", json.dumps({
        "kind": "area", "labelKey": "important", "quote": "[Alan]",
        "segments": [{"page": 0, "start": 0, "end": 0, "text": "", "polygons": [[[5, 5], [90, 5], [90, 90], [5, 90]]]}],
    })))["result"]
    assert area_res > 0

    # Update + Note + Term
    assert json.loads(web.invoke("updateHighlight", json.dumps({
        "id": hl_res, "labelKey": "critique", "comment": "guzel not", "tags": ["tez", "onemli"],
    })))["result"] is True
    note_id = json.loads(web.invoke("addNote", json.dumps({"page": 0, "x": 15, "y": 15, "text": "sayfa notu"})))["result"]
    assert note_id > 0
    term_id = json.loads(web.invoke("addTerm", json.dumps({
        "word": "sample", "translation": "ornek", "contextSentence": "Sample text",
        "segments": [{"page": 0, "start": 0, "end": 6, "text": "Sample"}],
    })))["result"]
    assert term_id > 0

    # Embedded import deduplicates by page+quote
    imported = json.loads(web.invoke("importEmbedded", json.dumps({
        "items": [
            {"kind": "highlight", "labelKey": "important", "quote": "bulgu metni",
             "segments": [{"page": 0, "start": 0, "end": 1, "text": "bulgu metni", "polygons": [[[1, 1], [9, 1], [9, 9], [1, 9]]]}]},
            {"kind": "highlight", "labelKey": "important", "quote": "gomulu yeni",
             "segments": [{"page": 0, "start": 0, "end": 1, "text": "gomulu yeni", "polygons": [[[1, 1], [9, 1], [9, 9], [1, 9]]]}]},
        ]
    })))["result"]
    assert imported == 1
    assert payloads  # JS'e guncel alinti/not listesi gitti

    stored = bridge.ctx.pdf_library.annotations().list_highlights(doc_id)
    kinds = {a.id: a.kind for a in stored}
    assert kinds[hl_res] == "highlight" and kinds[ul_res] == "underline" and kinds[area_res] == "area"


def test_deleting_from_knowledge_pool_syncs_open_reader(qapp, session, tmp_path, monkeypatch):
    bridge, _res, _doc_id = _make_pdf_env(session, tmp_path, monkeypatch)
    hl_id = json.loads(bridge.pdf.web.invoke("addHighlight", json.dumps({
        "kind": "highlight", "labelKey": "important", "quote": "havuzdan silinecek",
        "segments": [{"page": 0, "start": 0, "end": 10, "text": "havuzdan silinecek", "polygons": [[[1, 1], [20, 1], [20, 10], [1, 10]]]}],
    })))["result"]
    assert bridge.pdf.annotations.rowCount() == 1

    bridge.annotations.deleteHighlight(f"pdf:{hl_id}")

    assert bridge.pdf.annotations.rowCount() == 0  # hayalet alinti kalmadi!


def test_web_bridge_emits_delta_payloads_for_add_update_and_delete(qapp, session, tmp_path, monkeypatch):
    bridge, _res, _doc_id = _make_pdf_env(session, tmp_path, monkeypatch)
    web = bridge.pdf.web
    payloads = []
    web.annotationsUpdated.connect(lambda raw: payloads.append(json.loads(raw)))

    hl_id = json.loads(web.invoke("addHighlight", json.dumps({
        "kind": "highlight", "labelKey": "finding", "quote": "delta alinti",
        "segments": [{"page": 0, "start": 0, "end": 12, "text": "delta alinti", "polygons": [[[1, 1], [30, 1], [30, 10], [1, 10]]]}],
    })))["result"]
    assert payloads[-1]["delta"] is True
    assert [a["id"] for a in payloads[-1]["upsertAnnotations"]] == [hl_id]
    assert payloads[-1]["removeAnnotationIds"] == []

    payloads.clear()
    web.invoke("updateHighlight", json.dumps({
        "id": hl_id, "labelKey": "critique", "comment": "guncel", "tags": ["t1"],
    }))
    assert payloads[-1]["delta"] is True
    assert payloads[-1]["upsertAnnotations"][0]["comment"] == "guncel"

    payloads.clear()
    web.invoke("deleteHighlight", json.dumps({"id": hl_id}))
    assert payloads[-1]["delta"] is True
    assert payloads[-1]["removeAnnotationIds"] == [hl_id]

    payloads.clear()
    note_id = json.loads(web.invoke("addNote", json.dumps({"page": 0, "x": 10, "y": 10, "text": "ilk"})))["result"]
    assert payloads[-1]["delta"] is True
    assert [n["id"] for n in payloads[-1]["upsertNotes"]] == [note_id]

    payloads.clear()
    web.invoke("updateNote", json.dumps({"id": note_id, "text": "ikinci"}))
    assert payloads[-1]["delta"] is True
    assert payloads[-1]["upsertNotes"][0]["text"] == "ikinci"

    payloads.clear()
    web.invoke("deleteNote", json.dumps({"id": note_id}))
    assert payloads[-1]["delta"] is True
    assert payloads[-1]["removeNoteIds"] == [note_id]


def test_pdfjs_vendor_uses_legacy_build_and_profile_reinstalls_cleanly(qapp, tmp_path):
    from ui_qml.pdf_web_scheme import PDF_SCHEME, PdfPathRegistry, create_pdf_web_profile

    vendor = Path(__file__).resolve().parents[2] / "assets" / "pdfviewer" / "vendor"
    for name in ("pdf.mjs", "pdf.worker.mjs"):
        text = (vendor / name).read_text(encoding="utf-8", errors="ignore")
        assert "pdfjsVersion = 6.5.438" in text
        assert "core-js" in text, f"{name} legacy/build olmali (Chrome 140 uyumlulugu)"

    parent = QObject()
    profile1 = create_pdf_web_profile(PdfPathRegistry(), parent)
    profile2 = create_pdf_web_profile(PdfPathRegistry(), parent)
    assert profile1 is profile2
    assert profile1.isOffTheRecord()
    assert profile1.urlSchemeHandler(PDF_SCHEME.encode("ascii")) is not None
