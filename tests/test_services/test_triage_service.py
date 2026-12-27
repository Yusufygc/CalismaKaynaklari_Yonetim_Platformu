from datetime import datetime, timezone

from models import Resource, ResourceStatus
from services.resource_service import ResourceService
from services.schemas import ResourceCreateSchema
from services.triage_service import TriageService, group_key, published_at


def _add(session, url, status=ResourceStatus.INBOX, created_at=None):
    resource = ResourceService(session).add_new_resource(
        ResourceCreateSchema(title=url or "kayit", url=url, status=status)
    )
    if created_at is not None:
        resource.created_at = created_at
        session.commit()
    return resource


def test_queue_groups_by_size_then_oldest_first(session):
    g_may = _add(session, "https://github.com/a/may", created_at=datetime(2026, 5, 1, tzinfo=timezone.utc))
    g_old = _add(session, "https://www.github.com/a/old", created_at=datetime(2025, 1, 1, tzinfo=timezone.utc))
    g_nov = _add(session, "https://github.com/a/nov", created_at=datetime(2026, 11, 1, tzinfo=timezone.utc))
    x = _add(session, "https://x.com/u/status/1", created_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
    _add(session, "https://github.com/a/planned", status=ResourceStatus.PLANNED)

    queue = TriageService(session).inbox_queue()

    assert [r.id for r in queue] == [g_old.id, g_may.id, g_nov.id, x.id]


def test_group_ties_sorted_by_name(session):
    x = _add(session, "https://x.com/u/status/1")
    a = _add(session, "https://arxiv.org/abs/1")
    assert [r.id for r in TriageService(session).inbox_queue()] == [a.id, x.id]


def test_group_key_without_host():
    assert group_key(Resource(title="t", url="")) == "diğer"
    assert group_key(Resource(title="t", url="https://www.github.com/a")) == "github.com"


def test_published_at_uses_created_at_as_utc():
    created = datetime(2026, 1, 2, 3, 4)
    assert published_at(Resource(title="t", url="u", created_at=created)) == created.replace(tzinfo=timezone.utc)


def test_keep_sets_planned(session):
    r = _add(session, "https://github.com/a/b")
    assert TriageService(session).set_status(r.id, ResourceStatus.PLANNED) is True
    assert ResourceService(session).get_by_id(r.id).status is ResourceStatus.PLANNED


def test_keep_missing_resource_returns_false(session):
    assert TriageService(session).set_status(999, ResourceStatus.PLANNED) is False


def test_group_key_malformed_url():
    assert group_key(Resource(title="t", url="http://[::1")) == "diğer"
