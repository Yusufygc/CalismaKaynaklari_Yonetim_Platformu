"""`services/ports.py::ResourceStore` siniri: servisler sahte depoyla, veritabani olmadan calisir."""
from datetime import datetime, timezone
from types import SimpleNamespace

from services.linkedin_import_service import LinkedInImportService
from services.triage_service import TriageService, triage_card

NOW = datetime(2026, 12, 5, tzinfo=timezone.utc)


def _resource(rid, url, days_old, **extra):
    return SimpleNamespace(
        id=rid, url=url, title=f"Kaynak {rid}", content="satir 1\nsatir 2", extra_metadata=extra or None,
        created_at=datetime(2026, 12, 5 - days_old, tzinfo=timezone.utc),
    )


class FakeStore:
    def __init__(self, resources=(), urns=()):
        self.resources = list(resources)
        self.urns = set(urns)

    def get_by_id(self, record_id):
        return next((r for r in self.resources if r.id == record_id), None)

    def query_filtered(self, criteria=None):
        return list(self.resources)

    def linkedin_urns(self):
        return set(self.urns)

    def has_linkedin_urn(self, urn):
        return urn in self.urns


def test_triage_queue_groups_by_site_from_a_fake_store():
    store = FakeStore([
        _resource(1, "https://arxiv.org/abs/1", 1),
        _resource(2, "https://github.com/a/b", 3),
        _resource(3, "https://arxiv.org/abs/2", 2),
    ])
    queue = TriageService(None, repo=store).inbox_queue()
    assert [r.id for r in queue] == [3, 1, 2]  # buyuk grup (arxiv) once, grup icinde en eski once
    assert TriageService(None, repo=store).exists(2) and not TriageService(None, repo=store).exists(9)


def test_triage_card_is_a_plain_dict_for_qml():
    card = triage_card(_resource(7, "https://www.github.com/a/b", 0), NOW)
    assert (card["id"], card["site"], card["content"]) == (7, "github.com", "satir 1\nsatir 2")
    assert set(card) >= {"freshnessLabel", "freshnessBand", "author", "postUrl"}


def test_linkedin_import_reads_known_urns_from_the_store():
    service = LinkedInImportService(None, repo=FakeStore(urns={"urn:li:activity:1"}))
    assert service.known_urns() == {"urn:li:activity:1"}
