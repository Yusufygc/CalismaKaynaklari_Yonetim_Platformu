"""Gelen Kutusu ayiklama: kuyruk kurma (siteye gore gruplu, grup icinde en eski once) ve kararlar."""
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from core.exceptions import ResourceNotFoundError
from models import Resource, ResourceStatus
from repositories.resource_repo import ResourceFilter, ResourceRepository
from services.ports import ResourceStore
from services.resource_service import ResourceService
from services.schemas import ResourceUpdateSchema
from services.workspace import VALID_WORKSPACES, filter_by_workspace
from utils.freshness import freshness

OTHER_GROUP = "diğer"
PREVIEW_LINES = 8  # kartta gosterilen icerik satiri


def published_at(resource: Resource) -> datetime:
    """Kaynagin eklenme zamani; her zaman UTC."""
    created = resource.created_at or datetime.now(timezone.utc)
    return created if created.tzinfo else created.replace(tzinfo=timezone.utc)


def group_key(resource: Resource) -> str:
    try:
        host = (urlparse(resource.url or "").hostname or "").lower()
    except ValueError:  # ornegin kapanmamis IPv6 koseli parantezi
        return OTHER_GROUP
    return host.removeprefix("www.") or OTHER_GROUP


def triage_card(resource: Resource, now: datetime) -> dict:
    """Ayiklama karti (QML icin duz sozluk): site grubu, kisa icerik, tazelik."""
    label, band = freshness(published_at(resource), now)
    return {
        "id": resource.id,
        "title": resource.title or "",
        "url": resource.url or "",
        "site": group_key(resource),
        "content": "\n".join((resource.content or "").splitlines()[:PREVIEW_LINES]),
        "freshnessLabel": label,
        "freshnessBand": band,
    }


class TriageService:
    def __init__(self, session: Session, repo: ResourceStore | None = None) -> None:
        self._repo = repo if repo is not None else ResourceRepository(session)
        self._resources = ResourceService(session)

    def set_status(self, resource_id: int, status: ResourceStatus) -> bool:
        """Kaydin durumunu yazar (commit ResourceService'te); kayit bu arada silinmisse False."""
        try:
            self._resources.update_resource(resource_id, ResourceUpdateSchema(status=status))
        except ResourceNotFoundError:
            return False
        return True

    def exists(self, resource_id: int) -> bool:
        return self._repo.get_by_id(resource_id) is not None

    def keep(self, resource_id: int) -> bool:
        return self.set_status(resource_id, ResourceStatus.PLANNED)

    def return_to_inbox(self, resource_id: int) -> bool:
        return self.set_status(resource_id, ResourceStatus.INBOX)

    def inbox_queue(
        self, *, pdf_ids: set[int] | None = None, workspace_mode: str | None = None
    ) -> list[Resource]:
        """Gruplar buyukten kucuge (esitlikte ada gore), grup icinde eklenme tarihi artan, sonra id."""
        resources = self._repo.query_filtered(ResourceFilter(statuses=(ResourceStatus.INBOX,)))
        if workspace_mode in VALID_WORKSPACES:
            resources = filter_by_workspace(resources, pdf_ids or set(), workspace_mode)
        keys = {r.id: group_key(r) for r in resources}
        sizes = Counter(keys.values())
        return sorted(resources, key=lambda r: (-sizes[keys[r.id]], keys[r.id], published_at(r), r.id))

    def inbox_cards(
        self, now: datetime, *, pdf_ids: set[int] | None = None, workspace_mode: str | None = None
    ) -> list[dict]:
        """Ayiklama kuyrugu, QML'e hazir kart sozlukleri olarak."""
        return [
            triage_card(resource, now)
            for resource in self.inbox_queue(pdf_ids=pdf_ids, workspace_mode=workspace_mode)
        ]
