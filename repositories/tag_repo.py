from sqlalchemy import func
from sqlalchemy.orm import Session

from models import Tag, resource_tags_link
from .base_repository import BaseRepository
from utils.text_utils import lower_tr


class TagRepository(BaseRepository[Tag]):

    def __init__(self, session: Session) -> None:
        super().__init__(Tag, session)

    def get_by_name(self, name: str) -> Tag | None:
        return (
            self._session.query(Tag)
            .filter(Tag.name == lower_tr(name).strip())
            .first()
        )

    def resource_counts(self) -> dict[int, int]:
        """Tek GROUP BY sorgusuyla etiket id -> kaynak sayisi."""
        rows = (
            self._session.query(
                resource_tags_link.c.tag_id,
                func.count(resource_tags_link.c.resource_id),
            )
            .group_by(resource_tags_link.c.tag_id)
            .all()
        )
        return {int(tag_id): int(count) for tag_id, count in rows}
