from sqlalchemy.orm import Session

from models import Resource, ResourceStatus
from services.triage_service import TriageService


class TriageController:
    """Gelen Kutusu ayiklamasi icin UI sinirindaki katman (is mantigi TriageService'te)."""

    def __init__(self, session: Session) -> None:
        self._svc = TriageService(session)

    def inbox_queue(self) -> list[Resource]:
        return self._svc.inbox_queue()

    def set_status(self, resource_id: int, status: ResourceStatus) -> bool:
        return self._svc.set_status(resource_id, status)

    def exists(self, resource_id: int) -> bool:
        return self._svc.exists(resource_id)

    def linkedin_urn(self, resource_id: int) -> str | None:
        return self._svc.linkedin_urn(resource_id)
