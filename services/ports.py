"""Servislerin depoya bagimliligi icin sinir arayuzleri (DIP; `pdfkit/app/ports.py` kalibi).

Kural (docs/wiki/rules.md): Protocol yalnizca ikinci bir uygulamasi ya da test sahtesi olan sinirda yazilir; her
repository icin soyut sinif yazilmaz. Uygulamasi `repositories/resource_repo.py::ResourceRepository`."""
from typing import Protocol

from models import Resource
from repositories.resource_repo import ResourceFilter


class ResourceStore(Protocol):
    """Ayiklama ve LinkedIn ice aktarimin kaynak tablosundan okudugu kadari."""

    def get_by_id(self, record_id: int) -> Resource | None:
        """Kaynak ya da None."""

    def query_filtered(self, criteria: ResourceFilter | None = None) -> list[Resource]:
        """Suzgece uyan kaynaklar."""

    def linkedin_urns(self) -> set[str]:
        """Ice alinmis LinkedIn gonderilerinin URN'leri."""

    def has_linkedin_urn(self, urn: str) -> bool:
        """Bu URN'li gonderi daha once ice alindi mi."""
