from services.resource_service import ResourceService
from services.schemas import ResourceCreateSchema


def test_find_by_url_matches_normalized_and_respects_exclude(session):
    svc = ResourceService(session)
    res = svc.add_new_resource(ResourceCreateSchema(title="A", url="https://www.example.com/x/"))
    assert svc.find_by_url("https://example.com/x?utm_source=li").id == res.id
    assert svc.find_by_url("https://example.com/x", exclude_id=res.id) is None
    assert svc.find_by_url("") is None
