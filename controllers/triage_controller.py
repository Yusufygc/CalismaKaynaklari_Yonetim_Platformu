from datetime import datetime

from sqlalchemy.orm import Session

from models import ResourceStatus
from services.triage_service import TriageService, triage_card


class TriageController:
    """Gelen Kutusu ayiklamasi icin UI sinirindaki katman (is mantigi TriageService'te)."""

    def __init__(self, session: Session) -> None:
        self._svc = TriageService(session)

    def inbox_cards(self, now: datetime) -> list[dict]:
        """Ayiklama kuyrugu, QML'e hazir kart sozlukleri olarak (kopru ORM nesnesi gormez)."""
        return [triage_card(resource, now) for resource in self._svc.inbox_queue()]

    def keep(self, resource_id: int) -> bool:
        return self._svc.set_status(resource_id, ResourceStatus.PLANNED)

    def return_to_inbox(self, resource_id: int) -> bool:
        return self._svc.set_status(resource_id, ResourceStatus.INBOX)

    def exists(self, resource_id: int) -> bool:
        return self._svc.exists(resource_id)

    def linkedin_urn(self, resource_id: int) -> str | None:
        return self._svc.linkedin_urn(resource_id)
