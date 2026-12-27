import socket

import pytest
import requests

from services.scraper_service import ScraperService
from tests.test_services.http_fakes import FakeRedirectResponse, FakeResponse

pytestmark = pytest.mark.usefixtures("fake_dns")


def _extract_metadata(monkeypatch, html: str) -> dict:
    """`requests.get`i verilen HTML'i donduren sahteyle degistirip ornek sayfanin metadatasini cikarir."""
    monkeypatch.setattr(
        "core.net_utils.guarded_get",
        lambda *args, **kwargs: FakeResponse(html),
    )
    return ScraperService().extract_metadata("https://example.com/page")


def test_extract_metadata_from_open_graph_html(monkeypatch):
    html = """
    <html>
      <head>
        <meta property="og:title" content="OG Title">
        <meta property="og:description" content="OG Description">
        <meta property="og:image" content="/image.png">
        <link rel="shortcut icon" href="/favicon.ico">
      </head>
    </html>
    """

    metadata = _extract_metadata(monkeypatch, html)

    assert metadata == {
        "og_title": "OG Title",
        "og_description": "OG Description",
        "thumbnail": "https://example.com/image.png",
        "favicon": "https://example.com/favicon.ico",
    }


def test_extract_metadata_uses_twitter_card_and_canonical(monkeypatch):
    html = """
    <html>
      <head>
        <meta name="twitter:title" content="Twitter Title">
        <meta name="twitter:description" content="Twitter Description">
        <meta name="twitter:image" content="https://cdn.example.com/card.jpg">
        <link rel="canonical" href="/canonical">
        <link rel="icon" href="/favicon.svg">
      </head>
    </html>
    """

    metadata = _extract_metadata(monkeypatch, html)

    assert metadata == {
        "og_title": "Twitter Title",
        "og_description": "Twitter Description",
        "thumbnail": "https://cdn.example.com/card.jpg",
        "favicon": "https://example.com/favicon.svg",
        "canonical_url": "https://example.com/canonical",
    }


def test_extract_metadata_returns_youtube_fallback_on_request_error(monkeypatch):
    def _raise_timeout(*args, **kwargs):
        raise requests.Timeout("timeout")

    monkeypatch.setattr("core.net_utils.guarded_get", _raise_timeout)

    assert ScraperService().extract_metadata("https://youtu.be/abc123") == {
        "thumbnail": "https://img.youtube.com/vi/abc123/hqdefault.jpg",
        "canonical_url": "https://www.youtube.com/watch?v=abc123",
        "site_name": "YouTube",
    }


def test_extract_metadata_returns_empty_dict_on_request_error(monkeypatch):
    def _raise_timeout(*args, **kwargs):
        raise requests.Timeout("timeout")

    monkeypatch.setattr("core.net_utils.guarded_get", _raise_timeout)

    assert ScraperService().extract_metadata("https://example.com") == {}


def test_extract_metadata_returns_empty_dict_for_html_without_metadata(monkeypatch):
    monkeypatch.setattr(
        "core.net_utils.guarded_get",
        lambda *args, **kwargs: FakeResponse("<html><head></head></html>"),
    )

    assert ScraperService().extract_metadata("https://example.com") == {}


def _refuse_network_call(*args, **kwargs):
    raise AssertionError("requests.get cagrilmamali - SSRF korumasi engellemeliydi")


@pytest.mark.parametrize(
    ("resolved_ip",),
    [
        ("127.0.0.1",),  # loopback
        ("10.0.0.5",),  # private
        ("169.254.169.254",),  # link-local (bulut metadata servisi)
    ],
)
def test_extract_metadata_blocks_internal_addresses(monkeypatch, resolved_ip):
    monkeypatch.setattr("core.net_utils.guarded_get", _refuse_network_call)
    monkeypatch.setattr(
        "core.net_utils.socket.getaddrinfo",
        lambda host, *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (resolved_ip, 0))],
    )

    assert ScraperService().extract_metadata("http://internal.example/") == {}


def test_extract_metadata_blocks_redirect_to_internal_address(monkeypatch):
    """Disardan erisilebilir bir URL, ic ag adresine yonlendirirse istek durmali (SSRF/TOCTOU)."""

    calls = []

    def _fake_get(url, *args, **kwargs):
        calls.append(url)
        if url == "https://external.example/start":
            return FakeRedirectResponse("http://internal.example/secret")
        raise AssertionError("yonlendirme hedefi tekrar dogrulanmadan istek atildi")

    def _fake_getaddrinfo(host, *a, **k):
        if host == "internal.example":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))]
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    monkeypatch.setattr("core.net_utils.guarded_get", _fake_get)
    monkeypatch.setattr("core.net_utils.socket.getaddrinfo", _fake_getaddrinfo)

    assert ScraperService().extract_metadata("https://external.example/start") == {}
    assert calls == ["https://external.example/start"]


def test_extract_metadata_stops_after_max_redirects(monkeypatch):
    def _fake_get(url, *args, **kwargs):
        n = int(url.rsplit("/", 1)[-1])
        return FakeRedirectResponse(f"https://external.example/{n + 1}")

    monkeypatch.setattr("core.net_utils.guarded_get", _fake_get)

    assert ScraperService().extract_metadata("https://external.example/0") == {}


def test_extract_metadata_blocks_when_dns_resolution_fails(monkeypatch):
    monkeypatch.setattr("core.net_utils.guarded_get", _refuse_network_call)

    def _raise_gaierror(host, *args, **kwargs):
        raise socket.gaierror("cozumlenemedi")

    monkeypatch.setattr(
        "core.net_utils.socket.getaddrinfo", _raise_gaierror
    )

    assert ScraperService().extract_metadata("http://does-not-resolve.invalid/") == {}


def test_extract_metadata_reads_academic_citation_tags(monkeypatch):
    html = """
    <html><head>
      <meta name="citation_title" content="Deep Academic Study">
      <meta name="citation_author" content="Lovelace, Ada">
      <meta name="citation_author" content="Turing, Alan">
      <meta name="citation_publication_date" content="2023/05/01">
      <meta name="citation_journal_title" content="Journal of Testing">
      <meta name="citation_doi" content="10.1000/jtest.2023.1">
      <meta name="citation_pdf_url" content="/articles/deep.pdf">
    </head></html>
    """
    monkeypatch.setattr(
        "core.net_utils.guarded_get",
        lambda *args, **kwargs: FakeResponse(html, url="https://dergipark.example/paper/1"),
    )

    meta = ScraperService().extract_metadata("https://dergipark.example/paper/1")

    assert meta["og_title"] == "Deep Academic Study"
    assert meta["authors"] == ["Lovelace, Ada", "Turing, Alan"]
    assert meta["year"] == 2023
    assert meta["venue"] == "Journal of Testing"
    assert meta["doi"] == "10.1000/jtest.2023.1"
    assert meta["oa_pdf_url"] == "https://dergipark.example/articles/deep.pdf"
