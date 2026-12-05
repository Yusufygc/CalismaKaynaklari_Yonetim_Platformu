from datetime import timedelta

from sqlalchemy.orm import Session

from controllers._guard import guarded
from core.events import event_bus
from services.saved_search_service import SavedSearchService


class SavedSearchController:
    """Kayitli arama islemleri icin UI sinirindaki hata yakalama/sinyal katmani."""

    def __init__(self, session: Session) -> None:
        self._svc = SavedSearchService(session)

    def load_saved_searches(self) -> list:
        return self._svc.list_all()

    @guarded("Arama kaydedilemedi")
    def create_saved_search(
        self, topic: str, filters: dict | None, tag_name: str | None, seen_ids: list[str] | None
    ) -> object:
        search = self._svc.create(topic, filters, tag_name, seen_ids)
        event_bus.saved_search_changed.emit()
        return search

    @guarded("Kayitli arama silinemedi", False)
    def delete_saved_search(self, search_id: int) -> bool:
        self._svc.delete(search_id)
        event_bus.saved_search_changed.emit()
        return True

    @guarded("Kayitli arama guncellenemedi", notify=False)  # Arka plan bakim islemi: kullaniciya hata gosterilmez.
    def mark_saved_search_seen(self, search_id: int, ids: list[str]) -> object:
        search = self._svc.mark_seen(search_id, ids)
        event_bus.saved_search_changed.emit()
        return search

    @guarded("Kayitli arama kontrolu yazilamadi", notify=False)  # Arka plan bakim islemi: kullaniciya hata gosterilmez.
    def record_saved_search_check(self, search_id: int, new_count: int) -> object:
        search = self._svc.record_check(search_id, new_count)
        event_bus.saved_search_changed.emit()
        return search

    def load_due_saved_searches(self, max_age: timedelta) -> list:
        return self._svc.due_for_check(max_age)
