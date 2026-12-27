import re
from urllib.parse import quote

import requests

from core.logger import log
from utils.doi_utils import normalize_doi

_API_URL = "https://api.openalex.org/works/doi:"
_SEARCH_URL = "https://api.openalex.org/works"
_UNPAYWALL_URL = "https://api.unpaywall.org/v2/"
_UNPAYWALL_EMAIL = "pkm-app@users.noreply.github.com"
_S2_URL = "https://api.semanticscholar.org/graph/v1/paper/DOI:"
_SELECT = "open_access,best_oa_location,locations"
_MIN_TITLE_KEY = 12  # bundan kisa/genel basliklar (yalnizca harf+rakam sayilir) yanlis makaleyle eslesir
_TIMEOUT_SECONDS = 10
_DOI = re.compile(r"^10\.\d{4,9}/\S+$")
_ARXIV_DOI = re.compile(r"^10\.48550/arxiv\.(.+)$", re.IGNORECASE)


def _title_key(title: object) -> str:
    """Basliklari kiyaslamak icin: kucuk harf, yalnizca harf/rakam."""
    return "".join(ch for ch in str(title or "").casefold() if ch.isalnum())


def _http_url(value: object) -> str | None:
    return value if isinstance(value, str) and value.lower().startswith(("http://", "https://")) else None


class OpenAccessService:
    """Bir makalenin (DOI'si ya da tam basligi) **acik erisimli PDF** kopyasini (arXiv, OpenAlex, Unpaywall,
    Semantic Scholar) sirasiyla arar.

    Hedef host'lar sabittir; kullanici girdisi yalnizca DOI/basliktir ve dogrulanip kacirilir. Ag/API hatasinda
    ya da kopya yoksa None doner (log'lanir)."""

    def find_pdf_url(self, doi: str | None = None, title: str | None = None) -> str | None:
        """arXiv DOI kisayolu -> OpenAlex -> Unpaywall -> Semantic Scholar -> OpenAlex kesin baslik eslesmesi."""
        normalized = normalize_doi(doi)
        if _DOI.match(normalized):
            found = self._find_by_doi(normalized)
            if found:
                return found
        return self._find_by_title(title)

    def _find_by_doi(self, normalized: str) -> str | None:
        arxiv_match = _ARXIV_DOI.match(normalized)
        if arxiv_match:
            return f"https://arxiv.org/pdf/{arxiv_match.group(1)}.pdf"
        for finder in (self._find_in_openalex, self._find_in_unpaywall, self._find_in_semantic_scholar):
            found = finder(normalized)
            if found:
                return found
        return None

    def _find_in_openalex(self, normalized: str) -> str | None:
        work = self._get_json(_API_URL + quote(normalized, safe="/"), {"select": _SELECT}, normalized)
        return self._pick_pdf_url(work) if work else None

    def _find_in_unpaywall(self, normalized: str) -> str | None:
        data = self._get_json(
            _UNPAYWALL_URL + quote(normalized, safe="/"),
            {"email": _UNPAYWALL_EMAIL},
            f"unpaywall:{normalized}",
        )
        if not data:
            return None
        best = _http_url((data.get("best_oa_location") or {}).get("url_for_pdf"))
        if best:
            return best
        for location in data.get("oa_locations") or []:
            found = _http_url(location.get("url_for_pdf"))
            if found:
                return found
        return None

    def _find_in_semantic_scholar(self, normalized: str) -> str | None:
        data = self._get_json(
            _S2_URL + quote(normalized, safe="/"),
            {"fields": "openAccessPdf"},
            f"s2:{normalized}",
        )
        return _http_url(((data or {}).get("openAccessPdf") or {}).get("url"))

    def _find_by_title(self, title: str | None) -> str | None:
        wanted = _title_key(title)
        if len(wanted) < _MIN_TITLE_KEY:
            return None
        data = self._get_json(
            _SEARCH_URL, {"search": title, "per-page": 5, "select": "title,display_name," + _SELECT}, wanted[:40]
        )
        for work in (data or {}).get("results") or []:
            if _title_key(work.get("title") or work.get("display_name")) == wanted:
                found = self._pick_pdf_url(work)
                if found:
                    return found
        return None

    def _get_json(self, url: str, params: dict, label: str) -> dict | None:
        try:
            response = requests.get(
                url, params=params, headers={"User-Agent": "PKM-Kaynak-Yonetim/1.0"}, timeout=_TIMEOUT_SECONDS
            )
            if response.status_code != 200:
                return None
            return response.json()
        except (requests.RequestException, ValueError) as exc:
            log.warning("Acik erisimli PDF sorgusu basarisiz: %s - %s", label, exc)
            return None

    @staticmethod
    def _pick_pdf_url(work: dict) -> str | None:
        """En iyi acik konumun PDF'i; yoksa acik erisimli herhangi bir konumun PDF'i."""
        best = work.get("best_oa_location") or {}
        found = _http_url(best.get("pdf_url"))
        if found:
            return found
        for location in work.get("locations") or []:
            if location.get("is_oa") and _http_url(location.get("pdf_url")):
                return location["pdf_url"]
        return None
