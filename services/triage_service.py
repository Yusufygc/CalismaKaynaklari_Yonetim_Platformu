"""Gelen Kutusu ayiklama: kuyruk kurma (siteye gore gruplu, grup icinde en eski once) ve kararlar."""
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from core.exceptions import ResourceNotFoundError
from models import Resource, ResourceStatus
from repositories.resource_repo import ResourceFilter, ResourceRepository
from services.linkedin_import_service import METADATA_KEY, LinkedInImportService
from services.ports import ResourceStore
from services.resource_service import ResourceService
from services.schemas import ResourceUpdateSchema
from utils.freshness import freshness
from utils.linkedin_utils import activity_published_at

POST_GROUP = "LinkedIn gönderisi"
OTHER_GROUP = "diğer"
PREVIEW_LINES = 8  # kartta gosterilen icerik satiri


def _linkedin_meta(resource: Resource) -> dict:
    return (resource.extra_metadata or {}).get(METADATA_KEY) or {}


def published_at(resource: Resource) -> datetime:
    """LinkedIn kaydinda gonderinin yayin zamani (URN'den), digerlerinde eklenme zamani; her zaman UTC."""
    published = activity_published_at(_linkedin_meta(resource).get("urn"))
    if published is not None:
        return published
    created = resource.created_at or datetime.now(timezone.utc)
    return created if created.tzinfo else created.replace(tzinfo=timezone.utc)


def group_key(resource: Resource) -> str:
    if LinkedInImportService.is_post_only(resource):
        return POST_GROUP
    try:
        host = (urlparse(resource.url or "").hostname or "").lower()
    except ValueError:  # ornegin kapanmamis IPv6 koseli parantezi
        return OTHER_GROUP
    return host.removeprefix("www.") or OTHER_GROUP


def triage_card(resource: Resource, now: datetime) -> dict:
    """Ayiklama karti (QML icin duz sozluk): site grubu, kisa icerik, LinkedIn yazari/gonderisi, tazelik."""
    meta = _linkedin_meta(resource)
    label, band = freshness(published_at(resource), now)
    return {
        "id": resource.id,
        "title": resource.title or "",
        "url": resource.url or "",
        "site": group_key(resource),
        "content": "\n".join((resource.content or "").splitlines()[:PREVIEW_LINES]),
        "author": meta.get("author") or "",
        "postUrl": meta.get("post_url") or "",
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

    def linkedin_urn(self, resource_id: int) -> str | None:
        resource = self._repo.get_by_id(resource_id)
        return _linkedin_meta(resource).get("urn") if resource is not None else None

    def inbox_queue(self) -> list[Resource]:
        """Gruplar buyukten kucuge (esitlikte ada gore), grup icinde yayin tarihi artan, sonra id."""
        resources = self._repo.query_filtered(ResourceFilter(statuses=(ResourceStatus.INBOX,)))
        keys = {r.id: group_key(r) for r in resources}
        sizes = Counter(keys.values())
        return sorted(resources, key=lambda r: (-sizes[keys[r.id]], keys[r.id], published_at(r), r.id))
