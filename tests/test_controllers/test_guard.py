"""`controllers/_guard.py::guarded`, `run_guarded` ve `ResourceController` hata yolu."""
from contextlib import contextmanager

from controllers._guard import guarded, run_guarded
from controllers.resource_controller import ResourceController
from core.events import event_bus
from core.exceptions import ValidationError
from pdfkit.domain.errors import NotAPdfError


@contextmanager
def _errors():
    received = []
    event_bus.error_occurred.connect(received.append)
    try:
        yield received
    finally:
        event_bus.error_occurred.disconnect(received.append)


def test_guarded_returns_default_and_reports_domain_error(qapp):
    @guarded("Islem yapilamadi", False)
    def boom():
        raise ValidationError("Başlık boş olamaz.")

    with _errors() as errors:
        assert boom() is False
    assert errors == ["Başlık boş olamaz."]


def test_run_guarded_reports_pdfkit_error_message(qapp):
    def boom():
        raise NotAPdfError("PDF bozuk")

    with _errors() as errors:
        assert run_guarded(boom, "Dosya acilamadi", False) is False
    assert errors == ["PDF bozuk"]


def test_guarded_masks_unexpected_exception_details(qapp):
    @guarded("Islem yapilamadi", False)
    def boom():
        raise RuntimeError("sqlite3.OperationalError: database is locked")

    with _errors() as errors:
        assert boom() is False
    assert errors == ["Islem yapilamadi: beklenmeyen bir hata oluştu."]


def test_run_guarded_masks_unexpected_exception_details(qapp):
    def boom():
        raise RuntimeError("servis hatasi")

    with _errors() as errors:
        assert run_guarded(boom, "Hata", False) is False
    assert errors == ["Hata: beklenmeyen bir hata oluştu."]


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


def test_resource_controller_reports_failure_and_returns_default(qapp, session):
    with _errors() as errors:
        assert ResourceController(session).toggle_favorite(999) is False
    assert len(errors) == 1
