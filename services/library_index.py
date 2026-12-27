from typing import Iterable

from utils.doi_utils import doi_from_url, normalize_doi
from utils.url_utils import normalize_url


class LibraryIndex:
    """Kutuphanedeki kaynaklari DOI / OpenAlex kimligi ve normalize URL ile arar (yinelenen kaydi ve
    "kutuphanede var" rozetini belirlemek icin). Saf, veritabanina dokunmaz."""

    def __init__(self, resources: Iterable) -> None:
        self._by_doi: dict[str, int] = {}
        self._by_openalex: dict[str, int] = {}
        self._by_url: dict[str, list[tuple[int, str]]] = {}
        for resource in resources:
            metadata = getattr(resource, "extra_metadata", None) or {}
            url = getattr(resource, "url", None)
            self.add(
                resource.id,
                metadata.get("doi") or doi_from_url(url),
                metadata.get("openalex_id"),
                url=url,
                title=getattr(resource, "title", None) or "",
            )

    def add(
        self,
        resource_id: int,
        doi: str | None = None,
        openalex_id: str | None = None,
        *,
        url: str | None = None,
        title: str = "",
    ) -> None:
        """Yeni eklenen kaynagi indekse yazar (ayni toplu islemde tekrar eklenmesin diye)."""
        key = normalize_doi(doi)
        if key:
            self._by_doi.setdefault(key, resource_id)
        oa_key = (openalex_id or "").strip().lower()
        if oa_key:
            self._by_openalex.setdefault(oa_key, resource_id)
        url_key = normalize_url(url)
        if url_key:
            entries = self._by_url.setdefault(url_key, [])
            if not any(rid == resource_id for rid, _ in entries):
                entries.append((resource_id, title))

    def find(self, doi: str | None = None, openalex_id: str | None = None) -> int | None:
        """Eslesen kaynagin id'si; yoksa None."""
        key = normalize_doi(doi)
        if key and key in self._by_doi:
            return self._by_doi[key]
        oa_key = (openalex_id or "").strip().lower()
        if oa_key and oa_key in self._by_openalex:
            return self._by_openalex[oa_key]
        return None

    def find_url(self, url: str | None, exclude_id: int = 0) -> tuple[int, str] | None:
        """Normalize URL ile eslesen ilk kaynagin (id, title) ikilisi; `exclude_id` atlanir."""
        url_key = normalize_url(url)
        if not url_key:
            return None
        for resource_id, title in self._by_url.get(url_key, ()):
            if resource_id != exclude_id:
                return resource_id, title
        return None
