"""`controllers/_guard.py::guarded` ve her controller'in hata yolu: hata arayuze tasmaz, bildirilir, varsayilan doner."""
from contextlib import contextmanager

import pytest

from controllers._guard import guarded
from controllers.category_controller import CategoryController
from controllers.highlight_controller import HighlightController
from controllers.resource_controller import ResourceController
from controllers.saved_search_controller import SavedSearchController
from controllers.tag_controller import TagController
from controllers.vocabulary_controller import VocabularyController
from core.events import event_bus


@contextmanager
def _errors():
    received = []
    event_bus.error_occurred.connect(received.append)
    try:
        yield received
    finally:
        event_bus.error_occurred.disconnect(received.append)


def test_guarded_returns_default_and_reports(qapp):
    @guarded("Islem yapilamadi", False)
    def boom():
        raise RuntimeError("db kilitli")

    with _errors() as errors:
        assert boom() is False
    assert errors == ["db kilitli"]


def test_guarded_factory_default_is_not_shared(qapp):
    @guarded("x", dict, notify=False)
    def boom():
        raise RuntimeError("x")

    first = boom()
    first["kirli"] = 1
    assert boom() == {}


def test_guarded_silent_mode_does_not_notify(qapp):
    @guarded("Arka plan", notify=False)
    def boom():
        raise RuntimeError("x")

    with _errors() as errors:
        assert boom() is None
    assert errors == []


def test_guarded_passes_through_success(qapp):
    assert guarded("x")(lambda a, b=2: a + b)(1, b=3) == 4


@pytest.mark.parametrize(
    ("controller_cls", "call", "expected"),
    [
        (CategoryController, lambda c: c.delete_category(999), False),
        (TagController, lambda c: c.update_tag(999, "yeni"), None),
        (HighlightController, lambda c: c.create_highlight(999, "metin"), None),
        (VocabularyController, lambda c: c.create_vocabulary(999, "kelime", "word"), None),
        (SavedSearchController, lambda c: c.delete_saved_search(999), False),
        (ResourceController, lambda c: c.toggle_favorite(999), False),
    ],
)
def test_each_controller_reports_failure_and_returns_default(qapp, session, controller_cls, call, expected):
    with _errors() as errors:
        assert call(controller_cls(session)) == expected
    assert len(errors) == 1
