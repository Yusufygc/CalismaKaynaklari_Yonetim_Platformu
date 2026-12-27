from sqlalchemy import func
from sqlalchemy.orm import Session

from models import Category, Resource
from .base_repository import BaseRepository


class CategoryRepository(BaseRepository[Category]):

    def __init__(self, session: Session) -> None:
        super().__init__(Category, session)

    def get_by_name(self, name: str) -> Category | None:
        return (
            self._session.query(Category)
            .filter(Category.name == name.strip())
            .first()
        )

    def resource_counts(self) -> dict[int, int]:
        """Tek GROUP BY sorgusuyla kategori id -> kaynak sayisi."""
        rows = (
            self._session.query(Resource.category_id, func.count(Resource.id))
            .filter(Resource.category_id.isnot(None))
            .group_by(Resource.category_id)
            .all()
        )
        return {int(category_id): int(count) for category_id, count in rows}
