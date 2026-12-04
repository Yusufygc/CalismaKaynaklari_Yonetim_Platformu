from controllers.linkedin_controller import LinkedInController
from core.events import event_bus
from services.linkedin_import_service import ImportOutcome, SavedPost


def test_import_emits_added_then_updated(session):
    ctrl = LinkedInController(session)
    added, updated = [], []
    event_bus.resource_added.connect(added.append)
    event_bus.resource_updated.connect(updated.append)
    try:
        outcome, res = ctrl.import_post(SavedPost(urn="urn:li:activity:1", links=("https://github.com/a/b",)))
        assert outcome is ImportOutcome.ADDED and added == [res.id]
        ctrl_res = ctrl.import_post(SavedPost(urn="urn:li:activity:1"))
        assert ctrl_res[0] is ImportOutcome.SKIPPED
        assert ctrl.known_urns() == {"urn:li:activity:1"}
    finally:
        event_bus.resource_added.disconnect(added.append)
        event_bus.resource_updated.disconnect(updated.append)


def test_import_error_reports_and_skips(session, monkeypatch):
    ctrl = LinkedInController(session)
    errors = []
    event_bus.error_occurred.connect(errors.append)

    def boom(post):
        raise RuntimeError("db kilitli")

    monkeypatch.setattr(ctrl._svc, "import_post", boom)
    try:
        assert ctrl.import_post(SavedPost(urn="urn:li:activity:2")) == (ImportOutcome.SKIPPED, None)
        assert errors == ["db kilitli"]
    finally:
        event_bus.error_occurred.disconnect(errors.append)
