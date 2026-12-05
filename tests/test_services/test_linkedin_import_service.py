from datetime import datetime, timezone

from models import ResourceStatus
from services.linkedin_import_service import (
    ImportOutcome,
    LinkedInImportService,
    SavedPost,
    build_title,
    compose_text,
    sync_should_stop,
)
from services.resource_service import ResourceService
from services.schemas import ResourceCreateSchema


def _svc(session):
    return LinkedInImportService(session, clock=lambda: datetime(2026, 12, 4, tzinfo=timezone.utc))


def test_import_uses_first_external_link(session):
    post = SavedPost(
        urn="urn:li:activity:1",
        author="Ada",
        text="Harika makale\nikinci satır",
        links=("https://www.linkedin.com/feed/hashtag/ai", "https://arxiv.org/abs/1", "https://github.com/a/b"),
    )
    outcome, res = _svc(session).import_post(post)
    assert outcome is ImportOutcome.ADDED
    assert res.url == "https://arxiv.org/abs/1"
    assert res.status is ResourceStatus.INBOX
    assert res.title == "Harika makale"
    assert res.content == "Harika makale\nikinci satır"
    assert "linkedin" in [t.name for t in res.tags]
    meta = res.extra_metadata["linkedin"]
    assert meta["urn"] == "urn:li:activity:1"
    assert meta["post_url"] == "https://www.linkedin.com/feed/update/urn:li:activity:1/"
    assert meta["author"] == "Ada"
    assert meta["other_links"] == ["https://github.com/a/b"]
    assert meta["imported_at"].startswith("2026-12-04")


def test_preview_title_wins(session):
    _, res = _svc(session).import_post(
        SavedPost(urn="urn:li:activity:11", text="metin", preview_title="Makale Başlığı", links=("https://a.org/x",))
    )
    assert res.title == "Makale Başlığı"


def test_import_without_external_link_uses_post_url(session):
    svc = _svc(session)
    _, res = svc.import_post(SavedPost(urn="urn:li:activity:2", links=("https://www.linkedin.com/in/x",)))
    assert res.url == "https://www.linkedin.com/feed/update/urn:li:activity:2/"
    assert svc.is_post_only(res)


def test_external_link_resource_is_not_post_only(session):
    svc = _svc(session)
    _, res = svc.import_post(SavedPost(urn="urn:li:activity:12", links=("https://github.com/a/b",)))
    assert not svc.is_post_only(res)


def test_empty_post_gets_fallback_title(session):
    _, res = _svc(session).import_post(SavedPost(urn="urn:li:activity:3"))
    assert res.title == "LinkedIn gönderisi"


def test_author_fallback_title():
    assert build_title(SavedPost(urn="urn:li:activity:4", author="Ada")) == "LinkedIn gönderisi — Ada"


def test_title_truncated_to_120():
    assert len(build_title(SavedPost(urn="urn:li:activity:5", text="x" * 300))) <= 120


def test_reshare_note_prefixed():
    assert compose_text(SavedPost(urn="urn:li:activity:6", text="asıl", reshare_note="notum")) == "notum\n\nasıl"
    assert compose_text(SavedPost(urn="urn:li:activity:6", text=" asıl ")) == "asıl"


def test_merge_into_existing_resource_preserves_user_data(session):
    existing = ResourceService(session).add_new_resource(
        ResourceCreateSchema(
            title="Benim başlığım",
            url="https://arxiv.org/abs/1",
            content="notlarım",
            tag_names=["okunacak"],
            extra_metadata={"doi": "10.1/x"},
        )
    )
    svc = _svc(session)
    outcome, res = svc.import_post(SavedPost(urn="urn:li:activity:7", links=("https://arxiv.org/abs/1?utm_source=li",)))
    assert outcome is ImportOutcome.MERGED and res.id == existing.id
    assert res.title == "Benim başlığım" and res.content == "notlarım"
    assert res.extra_metadata["doi"] == "10.1/x"
    assert res.extra_metadata["linkedin"]["urn"] == "urn:li:activity:7"
    tag_names = [t.name for t in res.tags]
    assert "linkedin" in tag_names and "okunacak" in tag_names
    assert "urn:li:activity:7" in svc.known_urns()


def test_existing_linkedin_resource_with_other_urn_is_skipped(session):
    svc = _svc(session)
    svc.import_post(SavedPost(urn="urn:li:activity:20", links=("https://github.com/a/b",)))
    outcome, _ = svc.import_post(SavedPost(urn="urn:li:activity:21", links=("https://github.com/a/b",)))
    assert outcome is ImportOutcome.SKIPPED


def test_same_urn_twice_imported_once(session):
    svc = _svc(session)
    post = SavedPost(urn="urn:li:activity:8", links=("https://github.com/a/b",))
    assert svc.import_post(post)[0] is ImportOutcome.ADDED
    assert svc.import_post(post)[0] is ImportOutcome.SKIPPED


def test_from_dict_rejects_missing_urn():
    assert SavedPost.from_dict({"text": "x"}) is None
    assert SavedPost.from_dict({"urn": "urn:li:share:9"}) is None
    post = SavedPost.from_dict({"urn": "urn:li:activity:9", "links": ["a"], "extra": 1, "author": None})
    assert post.links == ("a",) and post.author == ""


def test_sync_should_stop():
    assert sync_should_stop(["u1"], {"u1"}, full_scan_done=True, processed=10)
    assert not sync_should_stop(["u1"], {"u1"}, full_scan_done=False, processed=10)
    assert not sync_should_stop(["u2"], {"u1"}, full_scan_done=True, processed=10)
    assert sync_should_stop([], set(), full_scan_done=False, processed=300)


def test_invalid_first_link_falls_back_to_next(session):
    _, res = _svc(session).import_post(
        SavedPost(urn="urn:li:activity:30", links=("https://intranet/x", "https://github.com/a/b"))
    )
    assert res.url == "https://github.com/a/b"


def test_only_invalid_links_falls_back_to_post_url(session):
    _, res = _svc(session).import_post(SavedPost(urn="urn:li:activity:31", links=("https://intranet/x",)))
    assert res.url == "https://www.linkedin.com/feed/update/urn:li:activity:31/"


def test_post_text_not_written_to_log(session, monkeypatch):
    messages = []
    monkeypatch.setattr("services.resource_service.log.info", lambda msg, *args: messages.append(msg % args))
    _svc(session).import_post(SavedPost(urn="urn:li:activity:32", text="GIZLI gonderi metni"))
    assert messages and not any("GIZLI" in m for m in messages)


def test_from_dict_adds_links_written_in_text():
    post = SavedPost.from_dict({
        "urn": "urn:li:activity:40",
        "text": "Makale: https://lnkd.in/a ve repo https://github.com/a/b",
        "links": ["https://www.linkedin.com/in/x", "https://github.com/a/b"],
    })
    assert post.links == ("https://www.linkedin.com/in/x", "https://github.com/a/b", "https://lnkd.in/a")


def test_import_does_not_load_whole_library(session):
    """Her gonderide tum kaynaklar (icerik + etiketlerle) yuklenmemeli: URN ve adres kontrolu hafif sorgular."""
    from sqlalchemy import event

    for n in range(20):
        ResourceService(session).add_new_resource(ResourceCreateSchema(title=f"k{n}", url=f"https://ex.com/{n}",
                                                                        content="uzun metin " * 50, tag_names=["t"]))
    statements = []
    engine = session.get_bind()
    listener = lambda conn, cursor, sql, params, context, many: statements.append(" ".join(sql.split()))
    event.listen(engine, "before_cursor_execute", listener)
    try:
        _svc(session).import_post(SavedPost(urn="urn:li:activity:9", author="Ada", text="t",
                                            links=("https://ex.com/yeni",)))
    finally:
        event.remove(engine, "before_cursor_execute", listener)
    full_scans = [s for s in statements if s.startswith("SELECT") and "resources.content" in s and "WHERE" not in s]
    url_scans = [s for s in statements if "resources.content" in s and "resources.url IS NOT NULL" in s]
    urn_scans = [s for s in statements if "json_extract" in s and "IS NOT NULL" in s]
    assert full_scans == [] and url_scans == [] and urn_scans == []