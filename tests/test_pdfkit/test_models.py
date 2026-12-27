import pytest
from PySide6.QtCore import QModelIndex

from pdfkit.domain.annotations import STATUS_OK, Annotation, PageNote, Segment
from pdfkit.ui.models import BULK_RESET_THRESHOLD, AnnotationListModel, NoteListModel

SQUARE = [(10.0, 20.0), (50.0, 20.0), (50.0, 30.0), (10.0, 30.0)]


def _annotation(annotation_id, page=0, start=0, label="finding", color=None, polygons=True, comment=None):
    return Annotation(
        id=annotation_id, uid=f"U{annotation_id:025d}", document_id=1, label_key=label, color=color, comment=comment,
        tags=["a"], quote_exact=f"alinti {annotation_id}", quote_prefix=None, quote_suffix=None,
        segments=[Segment(page, start, start + 5, "metin", [SQUARE] if polygons else None)],
        engine_fp="pdfjs", status=STATUS_OK,
    )


def _roles(model):
    return {bytes(name).decode(): role for role, name in model.roleNames().items()}


def _value(model, row, name):
    return model.data(model.index(row), _roles(model)[name])


@pytest.fixture()
def model(qapp):
    return AnnotationListModel()


class Recorder:
    def __init__(self, model):
        self.events = []
        model.rowsInserted.connect(lambda p, a, b: self.events.append(("inserted", a, b)))
        model.rowsRemoved.connect(lambda p, a, b: self.events.append(("removed", a, b)))
        model.dataChanged.connect(lambda a, b, r=None: self.events.append(("changed", a.row(), b.row())))
        model.modelReset.connect(lambda: self.events.append(("reset",)))


def test_items_are_sorted_by_page_then_position_and_expose_qml_roles(model):
    model.set_annotations([_annotation(1, page=2), _annotation(2, page=0, start=40), _annotation(3, page=0, start=5)])

    assert [_value(model, r, "annotationId") for r in range(3)] == [3, 2, 1]
    assert model.rowCount() == 3 and model.count == 3
    assert _value(model, 0, "color") == "#22C55E" and _value(model, 0, "label") == "Bulgu / Sonuç"
    assert _value(model, 0, "polygons") == [[[10.0, 20.0], [50.0, 20.0], [50.0, 30.0], [10.0, 30.0]]]
    assert _value(model, 0, "boundingRect") == [10.0, 20.0, 40.0, 10.0]
    assert _value(model, 0, "hasGeometry") is True and _value(model, 0, "pages") == [0]


def test_effective_color_prefers_explicit_color_then_label_then_default(model):
    model.set_annotations([_annotation(1, color="#123456"), _annotation(2, start=10, label="general")])

    assert _value(model, 0, "color") == "#123456"
    assert _value(model, 1, "color") == "#B45309"


def test_annotation_without_geometry_has_empty_rect(model):
    model.set_annotations([_annotation(1, polygons=False)])

    assert _value(model, 0, "polygons") == [] and _value(model, 0, "boundingRect") == []
    assert _value(model, 0, "hasGeometry") is False


def test_insert_remove_and_update_emit_only_row_level_signals(model):
    model.set_annotations([_annotation(1, start=0), _annotation(3, start=20)])
    recorder = Recorder(model)

    model.upsert(_annotation(2, start=10))
    model.upsert(_annotation(2, start=10, comment="yorum"))
    assert model.remove(1)
    assert not model.remove(999)

    assert recorder.events == [("inserted", 1, 1), ("changed", 1, 1), ("removed", 0, 0)]
    assert [_value(model, r, "annotationId") for r in range(2)] == [2, 3]
    assert _value(model, 0, "comment") == "yorum"


def test_moved_annotation_is_removed_and_reinserted_at_its_new_place(model):
    model.set_annotations([_annotation(1, page=0), _annotation(2, page=1)])
    recorder = Recorder(model)

    model.upsert(_annotation(1, page=3))

    assert recorder.events == [("removed", 0, 0), ("inserted", 1, 1)]
    assert [_value(model, r, "annotationId") for r in range(2)] == [2, 1]


def test_count_signal_follows_content(model):
    changes = []
    model.countChanged.connect(lambda: changes.append(model.count))

    model.set_annotations([_annotation(1)])
    model.upsert(_annotation(2, start=9))
    model.remove(1)
    model.clear()

    assert changes == [1, 2, 1, 0]


def test_invalid_index_returns_none(model):
    model.set_annotations([_annotation(1)])

    assert model.data(QModelIndex(), _roles(model)["annotationId"]) is None
    assert model.data(model.index(5), _roles(model)["annotationId"]) is None


def test_note_model_exposes_roles_and_sorts_by_page(qapp):
    def note(note_id, page, text="not"):
        return PageNote(id=note_id, uid=f"N{note_id:025d}", document_id=1, page=page, x=1.5, y=2.5, text=text)

    notes = NoteListModel()
    notes.set_notes([note(1, 4), note(2, 0), note(3, 4)])
    roles = {bytes(name).decode(): role for role, name in notes.roleNames().items()}

    assert [notes.data(notes.index(r), roles["noteId"]) for r in range(3)] == [2, 1, 3]
    assert (notes.data(notes.index(0), roles["noteX"]), notes.data(notes.index(0), roles["noteText"])) == (1.5, "not")
    assert notes.data(notes.index(9), roles["noteId"]) is None

    notes.upsert(note(1, 4, text="guncel"))
    assert notes.note(1).text == "guncel" and notes.note(99) is None
    assert notes.remove(2) and notes.count == 2 and not notes.remove(2)


def test_removing_a_few_items_emits_row_removals_and_missing_ids_are_ignored(model):
    model.set_annotations([_annotation(i, start=i * 10) for i in range(1, 6)])
    recorder = Recorder(model)

    assert model.remove_many([2, 4, 999]) == 2

    assert [e[0] for e in recorder.events] == ["removed", "removed"]
    assert [_value(model, r, "annotationId") for r in range(model.rowCount())] == [1, 3, 5]


def test_removing_many_items_resets_the_model_once_and_keeps_order(model):
    total = BULK_RESET_THRESHOLD * 3
    model.set_annotations([_annotation(i, start=i * 10) for i in range(1, total + 1)])
    recorder = Recorder(model)

    removed = model.remove_many(list(range(1, total + 1, 2)))

    assert removed == total // 2
    assert recorder.events == [("reset",)]
    assert [_value(model, r, "annotationId") for r in range(model.rowCount())] == list(range(2, total + 1, 2))
    assert model.count == total // 2
    assert model.remove(2) and model.rowCount() == total // 2 - 1
