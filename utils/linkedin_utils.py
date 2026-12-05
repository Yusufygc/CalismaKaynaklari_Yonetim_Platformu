"""LinkedIn gonderi adresleri: aktivite URN'si, gonderi adresi, dis baglanti suzme ve `lnkd.in` cozumu."""
import re
from datetime import datetime, timezone
from typing import Any, Callable
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from core.logger import log
from core.net_utils import guarded_get, is_blocked_host
from utils.url_utils import normalize_url

_ACTIVITY_URN = re.compile(r"urn:li:activity:(\d+)")
_SHORT_HOST = "lnkd.in"
# Kaydedilenler listesi gonderi metnini duz yazi olarak verir: baglantilar <a> degil, metnin icinde.
_TEXT_URL = re.compile(r"(?:https?://|www\.)[^\s<>\"']+", re.IGNORECASE)
_TRAILING_PUNCT = ".,;:!?)]}'\""


def extract_activity_urn(text: str | None) -> str | None:
    """Metin ya da adresteki `urn:li:activity:<id>`; yoksa None (share/ugcPost kabul edilmez)."""
    match = _ACTIVITY_URN.search(text or "")
    return f"urn:li:activity:{match.group(1)}" if match else None


def urls_in_text(text: str | None) -> list[str]:
    """Metne duz yazilmis adresler (sondaki noktalama atilir, `www.` ile baslayana https eklenir)."""
    result = []
    for match in _TEXT_URL.findall(text or ""):
        url = match.rstrip(_TRAILING_PUNCT)
        result.append(url if "://" in url else f"https://{url}")
    return result


def post_url(urn: str) -> str:
    return f"https://www.linkedin.com/feed/update/{urn}/"


def activity_published_at(urn: str | None) -> datetime | None:
    """Gonderinin yayin zamani (UTC): aktivite kimliginin ust 41 biti Unix milisaniyesidir."""
    match = _ACTIVITY_URN.search(urn or "")
    if not match:
        return None
    try:
        return datetime.fromtimestamp((int(match.group(1)) >> 22) / 1000, timezone.utc)
    except (OverflowError, OSError, ValueError):  # bozuk/asiri buyuk kimlik
        return None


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


def resolve_short_link(url: str, *, requester: Callable[..., Any] | None = None, max_hops: int = 5) -> str:
    """`lnkd.in` kisa baglantisini gercek adrese cozer; her hata ya da engelli hedefte girdiyi aynen dondurur.

    Yonlendirme zinciri `lnkd.in` disina ilk ciktigi adimda durur: hedef sayfa hic istenmez (403/404 veren
    ya da buyuk PDF olan hedefte cozum kaybolmasin). Govde yalnizca `lnkd.in` ara sayfasi icin okunur.
    """
    if _host(url) != _SHORT_HOST:
        return url
    get = requester or guarded_get
    current = url
    try:
        for _ in range(max_hops):
            if is_blocked_host(current):
                return url
            response = get(current, timeout=5, allow_redirects=False)
            if not response.is_redirect:
                response.raise_for_status()
                target = _first_external_anchor(response.text)
                return target if target and not is_blocked_host(target) else url
            location = response.headers.get("Location")
            if not location:
                return url
            current = urljoin(current, location)
            if _host(current) != _SHORT_HOST:
                return url if is_blocked_host(current) else current
    except (requests.RequestException, OSError):
        log.warning("Kisa baglanti cozulemedi: %s", url)
    return url
