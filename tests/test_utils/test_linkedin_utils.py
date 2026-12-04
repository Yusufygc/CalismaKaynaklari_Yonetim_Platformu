from tests.test_services.http_fakes import FakeRedirectResponse, FakeResponse
from utils.linkedin_utils import external_links, extract_activity_urn, is_linkedin_host, post_url, resolve_short_link


def _allow_all_hosts(monkeypatch):
    monkeypatch.setattr("core.net_utils.is_blocked_host", lambda url: False)
    monkeypatch.setattr("utils.linkedin_utils.is_blocked_host", lambda url: False)


def test_extract_activity_urn_from_url_and_attr():
    assert extract_activity_urn("https://www.linkedin.com/feed/update/urn:li:activity:7123/") == "urn:li:activity:7123"
    assert extract_activity_urn("urn:li:activity:42") == "urn:li:activity:42"
    assert extract_activity_urn("urn:li:share:42") is None
    assert extract_activity_urn(None) is None


def test_post_url():
    assert post_url("urn:li:activity:7") == "https://www.linkedin.com/feed/update/urn:li:activity:7/"


def test_is_linkedin_host():
    assert is_linkedin_host("https://tr.linkedin.com/in/x")
    assert is_linkedin_host("https://linkedin.com/feed")
    assert not is_linkedin_host("https://lnkd.in/abc")
    assert not is_linkedin_host("https://github.com/a/b")
    assert not is_linkedin_host("https://notlinkedin.com/x")


def test_external_links_filters_and_dedupes():
    links = [
        "https://www.linkedin.com/feed/hashtag/ai",
        "https://lnkd.in/a",
        "mailto:x@y.z",
        "https://arxiv.org/abs/1?utm_source=li",
        "https://arxiv.org/abs/1",
        "https://github.com/a/b",
    ]
    assert external_links(links) == ["https://lnkd.in/a", "https://arxiv.org/abs/1?utm_source=li", "https://github.com/a/b"]


def test_external_links_only_internal_returns_empty():
    assert external_links(["https://www.linkedin.com/in/someone", "https://www.linkedin.com/company/x"]) == []


def test_resolve_short_link_follows_redirect(monkeypatch):
    _allow_all_hosts(monkeypatch)
    replies = iter([FakeRedirectResponse("https://arxiv.org/abs/9"), FakeResponse(url="https://arxiv.org/abs/9")])
    assert resolve_short_link("https://lnkd.in/x", requester=lambda *a, **k: next(replies)) == "https://arxiv.org/abs/9"


def test_resolve_short_link_interstitial_page(monkeypatch):
    _allow_all_hosts(monkeypatch)
    html = '<a href="https://www.linkedin.com/help">yardım</a><a href="https://github.com/a/b">git</a>'
    reply = FakeResponse(text=html, url="https://lnkd.in/x")
    assert resolve_short_link("https://lnkd.in/x", requester=lambda *a, **k: reply) == "https://github.com/a/b"


def test_resolve_short_link_failure_keeps_input(monkeypatch):
    _allow_all_hosts(monkeypatch)

    def boom(*a, **k):
        raise TimeoutError

    assert resolve_short_link("https://lnkd.in/x", requester=boom) == "https://lnkd.in/x"


def test_resolve_short_link_blocked_target_keeps_input(monkeypatch):
    monkeypatch.setattr("core.net_utils.is_blocked_host", lambda url: False)
    monkeypatch.setattr("utils.linkedin_utils.is_blocked_host", lambda url: "127.0.0.1" in url)
    replies = iter([FakeRedirectResponse("http://127.0.0.1/admin"), FakeResponse(url="http://127.0.0.1/admin")])
    assert resolve_short_link("https://lnkd.in/x", requester=lambda *a, **k: next(replies)) == "https://lnkd.in/x"


def test_resolve_short_link_non_short_untouched():
    assert resolve_short_link("https://github.com/a/b", requester=None) == "https://github.com/a/b"


def test_resolve_short_link_stops_at_first_external_hop(monkeypatch):
    _allow_all_hosts(monkeypatch)
    requested = []

    def requester(url, **kwargs):
        requested.append(url)
        if url == "https://lnkd.in/x":
            return FakeRedirectResponse("https://arxiv.org/pdf/9.pdf")
        raise AssertionError("hedef sayfa indirilmemeli (403/404 ya da buyuk PDF olabilir)")

    assert resolve_short_link("https://lnkd.in/x", requester=requester) == "https://arxiv.org/pdf/9.pdf"
    assert requested == ["https://lnkd.in/x"]


def test_resolve_short_link_relative_redirect_within_lnkd(monkeypatch):
    _allow_all_hosts(monkeypatch)
    replies = iter([FakeRedirectResponse("/y"), FakeRedirectResponse("https://github.com/a/b")])
    assert resolve_short_link("https://lnkd.in/x", requester=lambda *a, **k: next(replies)) == "https://github.com/a/b"


def test_urls_in_text_finds_plain_links_and_trims_punctuation():
    from utils.linkedin_utils import urls_in_text

    text = "Kaynak (https://lnkd.in/dbcqMhdx). Ayrica https://vellkam.com.tr, ve www.ornek.org/x!"
    assert urls_in_text(text) == ["https://lnkd.in/dbcqMhdx", "https://vellkam.com.tr", "https://www.ornek.org/x"]
    assert urls_in_text("") == []
