import re
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from core.logger import log
from core.net_utils import safe_http_get
from pdfkit.api import extract_doi
from utils.url_utils import youtube_video_id

_YOUTUBE_DURATION_RE = re.compile(r'"lengthSeconds"\s*:\s*"(\d+)"')
_YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")


class ScraperService:
    """URL metadata extraction service for rich link cards."""

    _TIMEOUT_SECONDS = 5
    _MAX_REDIRECTS = 5
    _HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0 Safari/537.36"
        )
    }

    def extract_metadata(self, url: str) -> dict:
        try:
            response = self._safe_get(url)
        except requests.RequestException as exc:
            log.warning("URL metadata alinamadi: %s - %s", url, exc)
            return self._platform_fallback(url)

        if response is None:
            log.warning(
                "URL ic ag/loopback adresine cozumlendigi veya yonlendirme sinirini astigi icin reddedildi: %s",
                url,
            )
            return self._platform_fallback(url)

        try:
            metadata = self._parse_html(response.text, response.url)
            duration = self._youtube_duration_seconds(response.url, response.text)
            if duration:
                metadata["duration_seconds"] = duration
            return {**self._platform_fallback(response.url), **metadata}
        except Exception as exc:
            log.warning("URL metadata parse edilemedi: %s - %s", url, exc)
            return self._platform_fallback(url)

    def _safe_get(self, url: str) -> requests.Response | None:
        """Her yonlendirme adiminda hedefi is_blocked_host ile tekrar dogrular (SSRF)."""
        return safe_http_get(
            url,
            timeout=self._TIMEOUT_SECONDS,
            max_redirects=self._MAX_REDIRECTS,
            headers=self._HEADERS,
        )

    def _parse_html(self, html: str, base_url: str) -> dict:
        soup = BeautifulSoup(html, "html.parser")

        metadata = {
            "og_title": self._first_content(
                soup, ("property", "og:title"), ("name", "twitter:title"), ("property", "twitter:title")
            )
            or self._text(soup.find("title")),
            "og_description": self._first_content(
                soup,
                ("property", "og:description"),
                ("name", "twitter:description"),
                ("property", "twitter:description"),
                ("name", "description"),
            ),
            "thumbnail": self._absolute(
                self._first_content(
                    soup, ("property", "og:image"), ("name", "twitter:image"), ("property", "twitter:image")
                ),
                base_url,
            ),
            "favicon": self._absolute(self._favicon(soup), base_url),
            "canonical_url": self._absolute(self._link_href(soup, "canonical"), base_url),
            "site_name": self._content(soup, "property", "og:site_name"),
        }
        academic = self._academic_meta(soup, base_url)
        if not metadata.get("og_title") and academic.get("citation_title"):
            metadata["og_title"] = academic["citation_title"]
        academic.pop("citation_title", None)
        merged = {**metadata, **academic}
        return {key: value for key, value in merged.items() if value}

    def _academic_meta(self, soup: BeautifulSoup, base_url: str) -> dict:
        """Google Scholar / DergiPark / OJS / arXiv / PubMed `citation_*` ve `dc.*` meta etiketleri."""
        authors = [
            tag["content"].strip()
            for tag in soup.find_all("meta", attrs={"name": "citation_author"})
            if isinstance(tag.get("content"), str) and tag["content"].strip()
        ]
        date_raw = self._first_content(
            soup,
            ("name", "citation_publication_date"),
            ("name", "citation_date"),
            ("name", "citation_year"),
        )
        year_match = _YEAR_RE.search(date_raw or "")
        raw_doi = self._first_content(soup, ("name", "citation_doi"), ("name", "dc.identifier"), ("name", "DC.Identifier"))
        return {
            "citation_title": self._content(soup, "name", "citation_title"),
            "authors": authors or None,
            "year": int(year_match.group(0)) if year_match else None,
            "venue": self._first_content(
                soup,
                ("name", "citation_journal_title"),
                ("name", "citation_conference_title"),
                ("name", "citation_inbook_title"),
            ),
            "doi": extract_doi(raw_doi),
            "oa_pdf_url": self._absolute(self._content(soup, "name", "citation_pdf_url"), base_url),
        }

    @staticmethod
    def _first_content(soup: BeautifulSoup, *candidates: tuple[str, str]) -> str | None:
        """Sirayla verilen (oznitelik, deger) meta adaylarindan ilk dolu `content`i dondurur."""
        for attr_name, attr_value in candidates:
            value = ScraperService._content(soup, attr_name, attr_value)
            if value:
                return value
        return None

    @staticmethod
    def _content(soup: BeautifulSoup, attr_name: str, attr_value: str) -> str | None:
        tag = soup.find("meta", attrs={attr_name: attr_value})
        if tag is None:
            return None
        value = tag.get("content")
        return value.strip() if isinstance(value, str) and value.strip() else None

    @staticmethod
    def _text(tag) -> str | None:
        if tag is None:
            return None
        value = tag.get_text(strip=True)
        return value or None

    @staticmethod
    def _favicon(soup: BeautifulSoup) -> str | None:
        expected = {"icon", "shortcut", "apple-touch-icon"}
        for tag in soup.find_all("link"):
            rel_values = tag.get("rel") or []
            if isinstance(rel_values, str):
                rel_values = rel_values.split()
            if not expected.intersection(rel_values):
                continue
            href = tag.get("href")
            if isinstance(href, str) and href.strip():
                return href.strip()
        return None

    @staticmethod
    def _link_href(soup: BeautifulSoup, rel: str) -> str | None:
        tag = soup.find("link", rel=rel)
        if tag is None:
            return None
        href = tag.get("href")
        return href.strip() if isinstance(href, str) and href.strip() else None

    @staticmethod
    def _absolute(value: str | None, base_url: str) -> str | None:
        if not value:
            return None
        return urljoin(base_url, value)

    def _platform_fallback(self, url: str) -> dict:
        youtube_id = self._youtube_video_id(url)
        if not youtube_id:
            return {}
        return {
            "thumbnail": f"https://img.youtube.com/vi/{youtube_id}/hqdefault.jpg",
            "canonical_url": f"https://www.youtube.com/watch?v={youtube_id}",
            "site_name": "YouTube",
        }

    def _youtube_duration_seconds(self, url: str, html: str) -> int | None:
        """YouTube video sayfasinin ytInitialPlayerResponse JSON'undaki
        `lengthSeconds` alanini regex ile cikarir (ayri bir oEmbed/API
        cagrisi gerektirmez, sayfa zaten GET edilmis durumda)."""
        if not self._youtube_video_id(url):
            return None
        match = _YOUTUBE_DURATION_RE.search(html)
        if not match:
            return None
        try:
            return int(match.group(1))
        except ValueError:
            return None

    @staticmethod
    def _youtube_video_id(url: str) -> str | None:
        return youtube_video_id(url)
