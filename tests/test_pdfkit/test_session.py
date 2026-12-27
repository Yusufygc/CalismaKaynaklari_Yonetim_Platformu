import time

import pytest

from models import Resource
from pdfkit.api import PdfBridge
from pdfkit.domain.annotations import Segment
from pdfkit.ui.models import AnnotationListModel
from pdfkit.ui.session import DocumentSession

POLYGON = [[(1.0, 2.0), (30.0, 2.0), (30.0, 12.0), (1.0, 12.0)]]


@pytest.fixture()
def session_under_test(pdf_library):
    model = AnnotationListModel()
    return DocumentSession(pdf_library, model), model


def test_open_without_a_pdf_document_fails_cleanly(session, session_under_test):
    plain = Resource(title="Web yazisi", url="https://example.com/yazi")
    session.add(plain)
    session.commit()
    pdf_session, model = session_under_test

    assert pdf_session.open(plain.id) is False
    assert not pdf_session.is_open and model.count == 0


def test_open_missing_file_on_disk_fails_cleanly(session_under_test, resource_with_document):
    resource, _document, path = resource_with_document
    path.unlink()
    pdf_session, model = session_under_test

    assert pdf_session.open(resource.id) is False
    assert not pdf_session.is_open and model.count == 0


def test_open_loads_annotations_notes_and_terms_and_close_clears_them(session_under_test, resource_with_document, pdf_library):
    resource, document, _path = resource_with_document
    annotations = pdf_library.annotations()
    annotations.create_highlight(document.id, "tilki", [Segment(0, 1, 6, "tilki", POLYGON)], engine_fp="pdfjs")
    annotations.create_note(document.id, 0, 10.0, 20.0, "sayfa notu")
    annotations.create_term(document.id, "tilki", "fox")
    pdf_session, model = session_under_test

    assert pdf_session.open(resource.id) is True
    assert pdf_session.document.id == document.id
    assert model.count == 1 and pdf_session.notes_model.count == 1 and len(pdf_session.terms) == 1

    pdf_session.close()
    assert model.count == 0 and pdf_session.notes_model.count == 0 and pdf_session.terms == []
    assert not pdf_session.is_open


def test_bridge_exposes_document_header_and_labels(resource_with_document, pdf_library):
    resource, document, path = resource_with_document
    pdf_library.annotations().create_highlight(
        document.id, "tilki", [Segment(0, 1, 6, "tilki", POLYGON)], engine_fp="pdfjs"
    )
    bridge = PdfBridge(pdf_library)
    changes = []
    bridge.currentDocumentChanged.connect(lambda: changes.append(1))

    assert bridge.openDocument(resource.id) is True

    header = bridge.currentDocument
    assert header["resourceId"] == resource.id and header["documentId"] == document.id
    assert header["pageCount"] == 1 and header["hasTextLayer"] is True and header["fileUrl"] == path.as_uri()
    assert bridge.annotations.count == 1
    assert [label["key"] for label in bridge.labels][:2] == ["important", "finding"]
    bridge.closeDocument()
    assert bridge.currentDocument == {} and bridge.annotations.count == 0
    assert len(changes) == 2


def test_opening_a_missing_document_clears_a_previously_open_one(session, resource_with_document, pdf_library):
    resource, _document, _path = resource_with_document
    plain = Resource(title="Web", url="https://example.com/x")
    session.add(plain)
    session.commit()
    bridge = PdfBridge(pdf_library)
    bridge.openDocument(resource.id)

    assert bridge.openDocument(plain.id) is False
    assert bridge.currentDocument == {}


def test_opening_a_document_with_a_thousand_annotations_stays_fast(session_under_test, resource_with_document, pdf_library):
    resource, document, _path = resource_with_document
    annotations = pdf_library.annotations()
    for i in range(1000):
        annotations.create_highlight(
            document.id, f"alinti metni {i}", [Segment(0, i, i + 10, f"alinti metni {i}", POLYGON)],
            engine_fp="pdfjs",
        )
    pdf_session, model = session_under_test

    started = time.perf_counter()
    assert pdf_session.open(resource.id)
    elapsed_ms = (time.perf_counter() - started) * 1000

    assert model.count == 1000
    assert elapsed_ms < 600, f"1000 alintili belge acilisi {elapsed_ms:.0f} ms"
