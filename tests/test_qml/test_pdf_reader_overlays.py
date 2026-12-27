"""PDF.js okuyucu yan panel ve katman akislari (gercek QML + `PdfWebBridge` + veritabani)."""
import json

import pytest
from PySide6.QtTest import QSignalSpy

from pdfkit.domain.annotations import STATUS_OK, STATUS_ORPHANED, Segment
from tests.pdf_factory import write_text_pdf
from tests.test_qml.qml_harness import SyncThreadPool, click, find_item, find_named, open_window, pump
from ui_qml.bridge import QmlBridge


class _ReaderEnv:
    def __init__(self, app, bridge, window, engine):
        self.app, self.bridge, self.window, self.engine = app, bridge, window, engine

    def visible(self, object_name):
        return find_item(self.window, lambda i: i.objectName() == object_name)

    def invoke(self, action: str, payload: dict):
        return json.loads(self.bridge.pdf.web.invoke(action, json.dumps(payload)))["result"]

    @property
    def annotations(self):
        return self.bridge.ctx.pdf_library.annotations()

    @property
    def document_id(self):
        return self.bridge.pdf.currentDocument["documentId"]


@pytest.fixture()
def reader(qapp, session, tmp_path, monkeypatch):
    bridge = QmlBridge(session)
    bridge.ctx.thread_pool = SyncThreadPool()
    monkeypatch.setattr(bridge.ctx.extractor, "schedule", lambda *args: None)
    storage = tmp_path / "depo"
    storage.mkdir()
    monkeypatch.setattr("ui_qml.pdf_files.pdf_storage_dir", lambda: storage)
    bridge.library.importLocalPdf(write_text_pdf(tmp_path / "makale.pdf").as_uri())
    resource = bridge.controllers.resources.load_resources_with_filters({})[0]
    engine, window = open_window(qapp, bridge, "showcase", width=1400, height=900)
    bridge.reader.openReader(resource.id)
    pump(qapp, 60)
    yield _ReaderEnv(qapp, bridge, window, engine), resource
    del engine


def _open_notebook_with_an_orphan(view: _ReaderEnv):
    orphan = view.annotations.create_highlight(
        view.document_id, "belgede artik olmayan metin", [Segment(0, 1, 28, "belgede artik olmayan metin")],
        "critique", comment="eski yorum", tags=["yontem"], status=STATUS_ORPHANED,
    )
    view.bridge.pdf.openDocument(view.bridge.pdf.currentDocument["resourceId"])
    find_named(view.window, "pdfReaderView").setProperty("sidePanelOpen", True)
    find_named(view.window, "sidePanel").setProperty("activeTab", 2)
    pump(view.app, 40)
    return orphan


def test_web_bridge_saves_term_with_context_and_segment_polygons(reader):
    view, _resource = reader
    term_id = view.invoke("addTerm", {
        "word": "tilki",
        "translation": "fox",
        "contextSentence": "Hizli kahverengi tilki tembel kopegin ustunden atlar.",
        "segments": [{"page": 0, "start": 17, "end": 22, "text": "tilki", "polygons": [[[10, 10], [40, 10], [40, 22], [10, 22]]]}],
    })
    assert term_id > 0

    (vocab,) = view.annotations.list_terms(view.document_id)
    assert vocab.word == "tilki" and vocab.translation == "fox"
    assert vocab.context_sentence.startswith("Hizli kahverengi tilki")
    assert vocab.segments[0].polygons
    assert view.engine.captured_warnings == []


def test_web_bridge_creates_and_updates_highlight_with_comment_and_free_tags(reader):
    view, _resource = reader
    hl_id = view.invoke("addHighlight", {
        "kind": "highlight",
        "labelKey": "important",
        "quote": "kopegin",
        "segments": [{"page": 0, "start": 30, "end": 37, "text": "kopegin", "polygons": [[[10, 20], [60, 20], [60, 32], [10, 32]]]}],
    })
    assert hl_id > 0

    ok = view.invoke("updateHighlight", {
        "id": hl_id,
        "labelKey": "finding",
        "comment": "onemli",
        "tags": ["#Hipotez", "ornek", "hipotez"],
    })
    assert ok is True

    (updated,) = view.annotations.list_highlights(view.document_id)
    assert updated.id == hl_id and updated.label_key == "finding" and updated.comment == "onemli"
    assert updated.tags == ["hipotez", "ornek"]
    assert view.engine.captured_warnings == []


def test_web_bridge_creates_updates_and_deletes_page_note(reader):
    view, _resource = reader
    note_id = view.invoke("addNote", {"page": 0, "x": 250, "y": 450, "text": "not"})
    assert note_id > 0

    (note,) = view.annotations.list_notes(view.document_id)
    assert note.text == "not" and note.page == 0 and note.x == pytest.approx(250) and note.y == pytest.approx(450)

    assert view.invoke("updateNote", {"id": note_id, "text": "guncel not"}) is True
    assert view.annotations.list_notes(view.document_id)[0].text == "guncel not"
    assert view.invoke("deleteNote", {"id": note_id}) is True
    assert view.bridge.pdf.notes.count == 0
    assert view.engine.captured_warnings == []


def test_web_bridge_supports_area_and_underline_annotations(reader):
    view, _resource = reader
    ul_id = view.invoke("addHighlight", {
        "kind": "underline",
        "labelKey": "method",
        "quote": "yontem",
        "segments": [{"page": 0, "start": 0, "end": 6, "text": "yontem", "polygons": [[[5, 5], [50, 5], [50, 15], [5, 15]]]}],
    })
    area_id = view.invoke("addHighlight", {
        "kind": "area",
        "labelKey": "important",
        "quote": "[Alan]",
        "segments": [{"page": 0, "start": 0, "end": 0, "text": "", "polygons": [[[10, 10], [100, 10], [100, 80], [10, 80]]]}],
    })

    kinds = {a.id: a.kind for a in view.annotations.list_highlights(view.document_id)}
    assert kinds[ul_id] == "underline" and kinds[area_id] == "area"
    assert view.engine.captured_warnings == []


def test_orphan_is_listed_in_the_notebook_and_relinking_reattaches_it(reader):
    view, _resource = reader
    orphan = _open_notebook_with_an_orphan(view)
    spy = QSignalSpy(view.bridge.pdf.web.commandSent)
    assert view.visible("orphanFilterChip") is not None
    assert view.visible("relinkBanner") is None

    click(view.app, view.window, view.visible("relinkButton"))
    assert view.visible("relinkBanner") is not None
    assert any(json.loads(spy.at(i)[0]) == {"cmd": "setRelinkMode", "id": orphan.id} for i in range(spy.count()))

    ok = view.invoke("relinkHighlight", {
        "id": orphan.id,
        "quote": "kopegin",
        "segments": [{"page": 0, "start": 30, "end": 37, "text": "kopegin", "polygons": [[[12, 22], [62, 22], [62, 34], [12, 34]]]}],
    })
    pump(view.app, 30)

    relinked = view.annotations.get_highlight(orphan.id)
    assert ok is True and relinked.status == STATUS_OK and relinked.quote_exact == "kopegin"
    assert relinked.segments[0].polygons
    assert (relinked.label_key, relinked.comment, relinked.tags) == ("critique", "eski yorum", ["yontem"])
    assert view.visible("orphanFilterChip") is None
    assert len(view.annotations.list_highlights(view.document_id)) == 1
    assert view.engine.captured_warnings == []


def test_cancelling_a_relink_keeps_the_orphan_and_sends_reset_command(reader):
    view, _resource = reader
    orphan = _open_notebook_with_an_orphan(view)
    click(view.app, view.window, view.visible("relinkButton"))
    spy = QSignalSpy(view.bridge.pdf.web.commandSent)

    click(view.app, view.window, view.visible("cancelRelinkButton"))

    assert view.visible("relinkBanner") is None
    assert view.annotations.get_highlight(orphan.id).status == STATUS_ORPHANED
    assert any(json.loads(spy.at(i)[0]) == {"cmd": "setRelinkMode", "id": 0} for i in range(spy.count()))
    assert view.engine.captured_warnings == []


def test_notebook_filters_by_free_tag_and_inline_search(reader):
    view, _resource = reader
    first_id = view.invoke("addHighlight", {
        "kind": "highlight", "labelKey": "important", "quote": "tilki cumlesi",
        "segments": [{"page": 0, "start": 0, "end": 5, "text": "tilki", "polygons": [[[1, 1], [10, 1], [10, 10], [1, 10]]]}],
    })
    view.invoke("addHighlight", {
        "kind": "highlight", "labelKey": "important", "quote": "kopegin cumlesi",
        "segments": [{"page": 0, "start": 10, "end": 17, "text": "kopegin", "polygons": [[[1, 12], [10, 12], [10, 22], [1, 22]]]}],
    })
    view.bridge.pdf.setTags(first_id, ["hipotez"])
    panel = find_named(view.window, "sidePanel")
    find_named(view.window, "pdfReaderView").setProperty("sidePanelOpen", True)
    panel.setProperty("activeTab", 2)
    pump(view.app, 40)

    click(view.app, view.window, view.visible("tagFilterChip"))
    pump(view.app, 20)
    assert panel.property("tagFilter") == "hipotez"
    assert [i["id"] for i in view.bridge.pdf.notebookItems("", "hipotez", False, view.bridge.pdf.revision)] == [first_id]

    search = find_named(view.window, "noteSearchInput")
    search.setProperty("text", "kopegin")
    pump(view.app, 20)
    assert panel.property("noteSearch") == "kopegin"
    assert view.engine.captured_warnings == []
