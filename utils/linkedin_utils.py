"""LinkedIn gonderi adresleri: aktivite URN'si, gonderi adresi, dis baglanti suzme ve `lnkd.in` cozumu."""
import re
from typing import Any, Callable
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from core.logger import log
from core.net_utils import is_blocked_host, safe_http_get
from utils.url_utils import normalize_url

_ACTIVITY_URN = re.compile(r"urn:li:activity:(\d+)")
_SHORT_HOST = "lnkd.in"


def extract_activity_urn(text: str | None) -> str | None:
    """Metin ya da adresteki `urn:li:activity:<id>`; yoksa None (share/ugcPost kabul edilmez)."""
    match = _ACTIVITY_URN.search(text or "")
    return f"urn:li:activity:{match.group(1)}" if match else None


def post_url(urn: str) -> str:
    return f"https://www.linkedin.com/feed/update/{urn}/"


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def is_linkedin_host(url: str) -> bool:
    host = _host(url)
    return host == "linkedin.com" or host.endswith(".linkedin.com")


def external_links(links: list[str]) -> list[str]:
    """LinkedIn disina giden http(s) baglantilari; sira korunur, ayni adres (normalize_url) bir kez."""
    seen: set[str] = set()
    result: list[str] = []
    for link in links:
        url = (link or "").strip()
        if urlparse(url).scheme.lower() not in ("http", "https") or is_linkedin_host(url):
            continue
        key = normalize_url(url)
        if key in seen:
            continue
        seen.add(key)
        result.append(url)
    return result


def _first_external_anchor(html: str) -> str | None:
    """`lnkd.in` ara sayfasindaki ilk LinkedIn disi baglanti."""
    soup = BeautifulSoup(html or "", "html.parser")
    for anchor in soup.find_all("a", href=True):
        found = external_links([anchor["href"]])
        if found and _host(found[0]) != _SHORT_HOST:
            return found[0]
    return None


def resolve_short_link(url: str, *, requester: Callable[..., Any] | None = None) -> str:
    """`lnkd.in` kisa baglantisini gercek adrese cozer; her hata ya da engelli hedefte girdiyi aynen dondurur."""
    if _host(url) != _SHORT_HOST:
        return url
    try:
        response = safe_http_get(url, requester=requester)
    except (requests.RequestException, OSError):
        log.warning("Kisa baglanti cozulemedi: %s", url)
        return url
    if response is None:
        return url
    target = response.url
    if _host(target) == _SHORT_HOST:
        target = _first_external_anchor(response.text) or url
    if target != url and is_blocked_host(target):
        return url
    return target
