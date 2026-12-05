from sqlalchemy.orm import Session

from controllers._guard import guarded
from core.events import event_bus
from services.tag_service import TagService


class TagController:
    """Etiket islemleri icin UI sinirindaki hata yakalama/sinyal katmani."""

    def __init__(self, session: Session) -> None:
        self._svc = TagService(session)

    def load_tags(self) -> list:
        return self._svc.get_all()

    @guarded("Etiket eklenemedi")
    def create_tag(self, name: str) -> object:
        tag = self._svc.create_tag(name)
        event_bus.tag_added.emit(tag.id)
        return tag

    @guarded("Etiket guncellenemedi")
    def update_tag(self, tag_id: int, new_name: str) -> object:
        tag = self._svc.update_tag(tag_id, new_name)
        event_bus.tag_updated.emit(tag.id)
        return tag

    @guarded("Etiket silinemedi", False)
    def delete_tag(self, tag_id: int) -> bool:
        self._svc.delete_tag(tag_id)
        event_bus.tag_deleted.emit(tag_id)
        return True
