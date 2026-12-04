"""Gelen Kutusu ayiklama: kuyruk kurma (siteye gore gruplu, grup icinde en eski once) ve kararlar."""
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from models import Resource, ResourceStatus
from repositories.resource_repo import ResourceFilter, ResourceRepository
from services.linkedin_import_service import METADATA_KEY, LinkedInImportService
from utils.linkedin_utils import activity_published_at

POST_GROUP = "LinkedIn gönderisi"
OTHER_GROUP = "diğer"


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
    host = (urlparse(resource.url or "").hostname or "").lower()
    return host.removeprefix("www.") or OTHER_GROUP


class TriageService:
    def __init__(self, session: Session) -> None:
        self._repo = ResourceRepository(session)

    def inbox_queue(self) -> list[Resource]:
        """Gruplar buyukten kucuge (esitlikte ada gore), grup icinde yayin tarihi artan, sonra id."""
        resources = self._repo.query_filtered(ResourceFilter(statuses=(ResourceStatus.INBOX,)))
        keys = {r.id: group_key(r) for r in resources}
        sizes = Counter(keys.values())
        return sorted(resources, key=lambda r: (-sizes[keys[r.id]], keys[r.id], published_at(r), r.id))
