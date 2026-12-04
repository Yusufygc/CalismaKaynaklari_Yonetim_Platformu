from datetime import datetime, timezone

from models import Resource, ResourceStatus
from services.resource_service import ResourceService
from services.schemas import ResourceCreateSchema
from services.triage_service import TriageService, group_key, published_at


def _urn(year: int, month: int) -> str:
    ms = int(datetime(year, month, 1, tzinfo=timezone.utc).timestamp() * 1000)
    return f"urn:li:activity:{ms << 22}"


def _add(session, url, urn=None, status=ResourceStatus.INBOX, post_only=False):
    meta = {}
    if urn:
        post = f"https://www.linkedin.com/feed/update/{urn}/"
        meta = {"linkedin": {"urn": urn, "post_url": post}}
        url = post if post_only else url
    return ResourceService(session).add_new_resource(
        ResourceCreateSchema(title=url or "kayit", url=url, status=status, extra_metadata=meta)
    )


def test_queue_groups_by_size_then_oldest_first(session):
    g_may = _add(session, "https://github.com/a/may", _urn(2026, 5))
    g_old = _add(session, "https://www.github.com/a/old", _urn(2025, 1))
    g_nov = _add(session, "https://github.com/a/nov", _urn(2026, 11))
    p_new = _add(session, "", _urn(2026, 10), post_only=True)
    p_old = _add(session, "", _urn(2024, 2), post_only=True)
    x = _add(session, "https://x.com/u/status/1", _urn(2026, 1))
    _add(session, "https://github.com/a/planned", _urn(2020, 1), status=ResourceStatus.PLANNED)

    queue = TriageService(session).inbox_queue()

    assert [r.id for r in queue] == [g_old.id, g_may.id, g_nov.id, p_old.id, p_new.id, x.id]


def test_group_ties_sorted_by_name(session):
    x = _add(session, "https://x.com/u/status/1")
    a = _add(session, "https://arxiv.org/abs/1")
    assert [r.id for r in TriageService(session).inbox_queue()] == [a.id, x.id]


def test_group_key_without_host():
    assert group_key(Resource(title="t", url="")) == "diğer"
    assert group_key(Resource(title="t", url="https://www.github.com/a")) == "github.com"
    post = "https://www.linkedin.com/feed/update/urn:li:activity:1/"
    linked = Resource(title="t", url=post, extra_metadata={"linkedin": {"urn": "urn:li:activity:1", "post_url": post}})
    assert group_key(linked) == "LinkedIn gönderisi"


def test_published_at_falls_back_to_created_at():
    created = datetime(2026, 1, 2, 3, 4)
    assert published_at(Resource(title="t", url="u", created_at=created)) == created.replace(tzinfo=timezone.utc)
    bad = Resource(title="t", url="u", created_at=created, extra_metadata={"linkedin": {"urn": "urn:li:activity:x"}})
    assert published_at(bad) == created.replace(tzinfo=timezone.utc)
    good = Resource(title="t", url="u", created_at=created, extra_metadata={"linkedin": {"urn": _urn(2025, 3)}})
    assert published_at(good) == datetime(2025, 3, 1, tzinfo=timezone.utc)


def test_keep_sets_planned(session):
    r = _add(session, "https://github.com/a/b")
    assert TriageService(session).set_status(r.id, ResourceStatus.PLANNED) is True
    assert ResourceService(session).get_by_id(r.id).status is ResourceStatus.PLANNED


def test_keep_missing_resource_returns_false(session):
    assert TriageService(session).set_status(999, ResourceStatus.PLANNED) is False


def test_linkedin_urn(session):
    urn = _urn(2025, 3)
    linked = _add(session, "https://github.com/a/b", urn)
    plain = _add(session, "https://x.com/a")
    svc = TriageService(session)
    assert svc.linkedin_urn(linked.id) == urn
    assert svc.linkedin_urn(plain.id) is None
    assert svc.linkedin_urn(999) is None


def test_group_key_malformed_url():
    assert group_key(Resource(title="t", url="http://[::1")) == "diğer"
