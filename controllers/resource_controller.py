from sqlalchemy.orm import Session

from controllers._guard import guarded
from core.events import event_bus
from models import Resource
from repositories.resource_repo import ResourceRepository
from services.resource_service import ResourceService
from services.schemas import ResourceCreateSchema, ResourceUpdateSchema


class ResourceController:
    """Kaynak (Resource) islemleri icin UI sinirindaki hata yakalama/sinyal katmani."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._svc = ResourceService(session)

    def load_resources_with_filters(self, filters: dict) -> list[Resource]:
        return self._svc.query_resources(filters)

    def stats_rows(self) -> list[tuple]:
        return ResourceRepository(self._session).stats_rows()

    def find_by_url(self, url: str, exclude_id: int = 0) -> Resource | None:
        return self._svc.find_by_url(url, exclude_id)

    @guarded("Kaynaklar getirilemedi", dict)
    def get_resources(self, resource_ids: list[int]) -> dict[int, Resource]:
        """Kimlik -> kaynak, tek sorguyla (toplu okuyanlar icin; N+1 yerine). Hatada bos sozluk."""
        return self._svc.get_many(resource_ids)

    @guarded("Kaynak getirilemedi")
    def get_resource(self, resource_id: int) -> Resource | None:
        return self._svc.get_by_id(resource_id)

    @guarded("Kaynak eklenemedi")
    def add_resource(self, data: dict) -> Resource | None:
        payload = ResourceCreateSchema(**data)
        resource = self._svc.add_new_resource(payload)
        event_bus.resource_added.emit(resource.id)
        return resource

    @guarded("Kaynak guncellenemedi")
    def update_resource(self, resource_id: int, data: dict) -> Resource | None:
        payload = ResourceUpdateSchema(**data)
        resource = self._svc.update_resource(resource_id, payload)
        event_bus.resource_updated.emit(resource_id)
        return resource

    def merge_metadata(self, resource_id: int, changes: dict) -> Resource | None:
        """`extra_metadata`'ya alan ekler/gunceller (digerleri korunur); kaynak yoksa ya da yazilamazsa None."""
        resource = self.get_resource(resource_id)
        if resource is None:
            return None
        return self.update_resource(resource_id, {"extra_metadata": {**(resource.extra_metadata or {}), **changes}})

    @guarded("Pin durumu degistirilemedi", False)
    def toggle_pin(self, resource_id: int) -> bool:
        self._svc.toggle_pin(resource_id)
        event_bus.resource_updated.emit(resource_id)
        return True

    @guarded("Favori durumu degistirilemedi", False)
    def toggle_favorite(self, resource_id: int) -> bool:
        self._svc.toggle_favorite(resource_id)
        event_bus.resource_updated.emit(resource_id)
        return True

    @guarded("Kaynak silinemedi", False)
    def delete_resource(self, resource_id: int) -> bool:
        self._svc.delete_resource(resource_id)
        event_bus.resource_deleted.emit(resource_id)
        return True
