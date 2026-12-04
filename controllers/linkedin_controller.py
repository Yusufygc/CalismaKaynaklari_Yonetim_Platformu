from sqlalchemy.orm import Session

from core.events import event_bus
from core.logger import log
from models import Resource
from services.linkedin_import_service import ImportOutcome, LinkedInImportService, SavedPost


class LinkedInController:
    """LinkedIn ice aktarimi icin UI sinirindaki hata yakalama/sinyal katmani."""

    def __init__(self, session: Session) -> None:
        self._svc = LinkedInImportService(session)

    def known_urns(self) -> set[str]:
        return self._svc.known_urns()

    def is_post_only(self, resource: Resource) -> bool:
        return self._svc.is_post_only(resource)

    def import_post(self, post: SavedPost) -> tuple[ImportOutcome, Resource | None]:
        try:
            outcome, resource = self._svc.import_post(post)
        except Exception as exc:
            log.exception("LinkedIn gonderisi ice aktarilamadi: urn=%s", post.urn)
            event_bus.error_occurred.emit(str(exc))
            return ImportOutcome.SKIPPED, None
        if outcome is ImportOutcome.ADDED:
            event_bus.resource_added.emit(resource.id)
        elif outcome is ImportOutcome.MERGED:
            event_bus.resource_updated.emit(resource.id)
        return outcome, resource
