"""`controllers/_guard.py::guarded`, `run_guarded` ve `ResourceController` hata yolu."""
from contextlib import contextmanager

from controllers._guard import guarded, run_guarded
from controllers.resource_controller import ResourceController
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


def test_run_guarded_returns_default_and_reports(qapp):
    def boom():
        raise RuntimeError("servis hatasi")

    with _errors() as errors:
        assert run_guarded(boom, "Hata", False) is False
    assert errors == ["servis hatasi"]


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
