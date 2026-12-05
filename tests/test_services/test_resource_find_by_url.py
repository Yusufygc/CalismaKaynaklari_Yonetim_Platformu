from services.resource_service import ResourceService
from services.schemas import ResourceCreateSchema


def test_find_by_url_matches_normalized_and_respects_exclude(session):
    svc = ResourceService(session)
    res = svc.add_new_resource(ResourceCreateSchema(title="A", url="https://www.example.com/x/"))
    assert svc.find_by_url("https://example.com/x?utm_source=li").id == res.id
    assert svc.find_by_url("https://example.com/x", exclude_id=res.id) is None
    assert svc.find_by_url("") is None


def test_find_by_url_prefers_pinned_duplicate(session):
    from services.resource_service import ResourceService
    from services.schemas import ResourceCreateSchema

    service = ResourceService(session)
    service.add_new_resource(ResourceCreateSchema(title="a", url="https://ex.com/kopya"))
    pinned = service.add_new_resource(ResourceCreateSchema(title="b", url="https://ex.com/kopya/"))
    pinned.is_pinned = True
    session.commit()
    assert service.find_by_url("https://ex.com/kopya").id == pinned.id