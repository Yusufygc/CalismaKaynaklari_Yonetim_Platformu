from contextlib import contextmanager

from controllers.resource_controller import ResourceController
from core.events import event_bus


@contextmanager
def _capture(signal):
    """event_bus sinyalini test suresince yakalar, sonunda baglantiyi kaldirir."""
    received = []
    handler = lambda *args: received.append(args)
    signal.connect(handler)
    try:
        yield received
    finally:
        signal.disconnect(handler)


def test_get_resource_returns_none_when_missing(qapp, session):
    controller = ResourceController(session)

    assert controller.get_resource(999) is None


def test_add_resource_success_emits_resource_added(qapp, session):
    controller = ResourceController(session)
    with _capture(event_bus.resource_added) as received:
        resource = controller.add_resource({"title": "Test Kaynak"})

        assert resource is not None
        assert received == [(resource.id,)]


def test_add_resource_failure_emits_error_and_returns_none(qapp, session):
    controller = ResourceController(session)
    with _capture(event_bus.error_occurred) as received:
        result = controller.add_resource({"title": ""})

        assert result is None
        assert len(received) == 1


def test_delete_resource_failure_emits_error(qapp, session):
    controller = ResourceController(session)
    with _capture(event_bus.error_occurred) as received:
        controller.delete_resource(999)

        assert len(received) == 1


def test_toggle_pin_flips_value_and_emits_resource_updated(qapp, session):
    controller = ResourceController(session)
    resource = controller.add_resource({"title": "Pin Me"})
    with _capture(event_bus.resource_updated) as received:
        controller.toggle_pin(resource.id)

        assert received == [(resource.id,)]
        assert controller.get_resource(resource.id).is_pinned is True


def test_merge_metadata_keeps_other_keys_and_skips_missing_resource(qapp, session):
    controller = ResourceController(session)
    resource = controller.add_resource({"title": "PDF", "extra_metadata": {"doi": "10.1/x"}})

    merged = controller.merge_metadata(resource.id, {"local_pdf": "C:/a.pdf"})

    assert merged.extra_metadata == {"doi": "10.1/x", "local_pdf": "C:/a.pdf"}
    assert controller.merge_metadata(999, {"local_pdf": "x"}) is None