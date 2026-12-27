from datetime import datetime, timezone
from typing import Any, Callable

from PySide6.QtCore import Property, QAbstractListModel, QModelIndex, Qt, Signal

from models import Resource, status_label
from services.triage_service import published_at
from utils.date_utils import DATE_FORMAT, format_local_datetime
from utils.freshness import freshness
from utils.url_utils import format_display_url, is_video_url

DEFAULT_CATEGORY_COLOR = "#64748B"


def _meta(resource: Resource) -> dict:
    return resource.extra_metadata or {}


def _thumbnail_url(resource: Resource) -> str:
    meta = _meta(resource)
    return str(meta.get("image") or meta.get("og:image") or meta.get("thumbnail") or "")


def _duration_label(resource: Resource) -> str:
    """Video suresi ("1:02:03" / "4:05"); yoksa ya da sayi degilse bos."""
    try:
        total_seconds = int(_meta(resource).get("duration_seconds") or 0)
    except (TypeError, ValueError):
        return ""
    if not total_seconds:
        return ""
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"


def _category_color(resource: Resource) -> str:
    category = resource.category
    return category.color_hex if category and category.color_hex else DEFAULT_CATEGORY_COLOR


def _freshness(resource: Resource) -> tuple[str, str]:
    return freshness(published_at(resource), datetime.now(timezone.utc))


def _paper_meta(resource: Resource) -> str:
    """Kartta gosterilecek kisa akademik kunye: 'Vaswani vd. · 2017' (yoksa bos)."""
    meta = _meta(resource)
    parts: list[str] = []
    authors = [str(a).strip() for a in (meta.get("authors") or []) if str(a).strip()]
    if authors:
        surname = authors[0].split()[-1]
        parts.append(f"{surname} vd." if len(authors) > 1 else surname)
    year = meta.get("year")
    if year:
        parts.append(str(year))
    return " · ".join(parts)


def _status_value(resource: Resource) -> str:
    return resource.status.value if hasattr(resource.status, "value") else str(resource.status)


class ResourceListModel(QAbstractListModel):
    """QML GridView ve ListView için optimize edilmiş sanallaştırılmış liste modeli."""

    IdRole = Qt.ItemDataRole.UserRole + 1
    TitleRole = Qt.ItemDataRole.UserRole + 2
    UrlRole = Qt.ItemDataRole.UserRole + 3
    DomainRole = Qt.ItemDataRole.UserRole + 4
    CategoryIdRole = Qt.ItemDataRole.UserRole + 5
    CategoryNameRole = Qt.ItemDataRole.UserRole + 6
    CategoryColorRole = Qt.ItemDataRole.UserRole + 7
    StatusRole = Qt.ItemDataRole.UserRole + 8
    StatusLabelRole = Qt.ItemDataRole.UserRole + 9
    PriorityRole = Qt.ItemDataRole.UserRole + 10
    IsPinnedRole = Qt.ItemDataRole.UserRole + 11
    IsFavoriteRole = Qt.ItemDataRole.UserRole + 12
    ContentRole = Qt.ItemDataRole.UserRole + 13
    ThumbnailUrlRole = Qt.ItemDataRole.UserRole + 15
    DescriptionRole = Qt.ItemDataRole.UserRole + 16
    ReadingMinutesRole = Qt.ItemDataRole.UserRole + 17
    TagsRole = Qt.ItemDataRole.UserRole + 18
    CreatedAtRole = Qt.ItemDataRole.UserRole + 19
    DurationLabelRole = Qt.ItemDataRole.UserRole + 20
    IsVideoRole = Qt.ItemDataRole.UserRole + 22  # YouTube video adresi: okuyucu acilmaz, tarayicida acilir
    FreshnessLabelRole = Qt.ItemDataRole.UserRole + 23  # yas etiketi: LinkedIn'de yayin, digerlerinde eklenme tarihi
    FreshnessBandRole = Qt.ItemDataRole.UserRole + 24
    ReadingProgressRole = Qt.ItemDataRole.UserRole + 21  # PDF okuma orani 0..1 (kaynak degil, pdfkit'ten gelir)
    HasPdfRole = Qt.ItemDataRole.UserRole + 25  # pdfkit belge baglantisi var mi (kaynak degil, pdfkit'ten gelir)
    PaperMetaRole = Qt.ItemDataRole.UserRole + 26  # kisa akademik kunye ("Soyad vd. · 2024")

    # QML `rowCount()` cagrisi degisimi bildirmez (binding bir kez hesaplanip donar);
    # bildirimli `count` property'si QML'in bos-durum/grid gorunurlugunu gunceller.
    countChanged = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._resources: list[Resource] = []
        self._progress: dict[int, float] = {}
        self._pdf_resource_ids: set[int] = set()

    @Property(int, notify=countChanged)
    def count(self) -> int:
        return len(self._resources)

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return len(self._resources)

    # Rol -> (QML'deki ad, kaynaktan deger ureten fonksiyon). Yeni kart alani eklemek tek satir:
    # rol sabitini tanimlayip buraya bir girdi eklemek yeterli (data()/roleNames() degismez).
    _ROLES: dict[int, tuple[bytes, Callable[[Resource], Any]]] = {
        IdRole: (b"id", lambda r: r.id),
        TitleRole: (b"title", lambda r: r.title or "İsimsiz Kaynak"),
        UrlRole: (b"url", lambda r: r.url or ""),
        DomainRole: (b"domain", lambda r: format_display_url(r.url) if r.url else ""),
        CategoryIdRole: (b"categoryId", lambda r: r.category_id or 0),
        CategoryNameRole: (b"categoryName", lambda r: r.category.name if r.category else ""),
        CategoryColorRole: (b"categoryColor", _category_color),
        StatusRole: (b"status", _status_value),
        StatusLabelRole: (b"statusLabel", lambda r: status_label(r.status)),
        PriorityRole: (b"priority", lambda r: r.priority),
        IsPinnedRole: (b"isPinned", lambda r: bool(r.is_pinned)),
        IsFavoriteRole: (b"isFavorite", lambda r: bool(r.is_favorite)),
        ContentRole: (b"content", lambda r: r.content or ""),
        ThumbnailUrlRole: (b"thumbnailUrl", _thumbnail_url),
        DescriptionRole: (b"description", lambda r: _meta(r).get("description") or ""),
        ReadingMinutesRole: (b"readingMinutes", lambda r: r.reading_minutes or 0),
        TagsRole: (b"tags", lambda r: [{"id": t.id, "name": t.name} for t in r.tags]),
        CreatedAtRole: (b"createdAt", lambda r: format_local_datetime(r.created_at, DATE_FORMAT)),
        DurationLabelRole: (b"durationLabel", _duration_label),
        FreshnessLabelRole: (b"freshnessLabel", lambda r: _freshness(r)[0]),
        FreshnessBandRole: (b"freshnessBand", lambda r: _freshness(r)[1]),
        IsVideoRole: (b"isVideo", lambda r: is_video_url(r.url)),
        PaperMetaRole: (b"paperMeta", _paper_meta),
    }

    def roleNames(self) -> dict[int, bytes]:
        names = {role: name for role, (name, _getter) in self._ROLES.items()}
        names[self.ReadingProgressRole] = b"readingProgress"
        names[self.HasPdfRole] = b"hasPdf"
        return names

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        if not index.isValid() or not (0 <= index.row() < len(self._resources)):
            return None
        resource = self._resources[index.row()]
        if role == self.ReadingProgressRole:
            return self._progress.get(resource.id, 0.0)
        if role == self.HasPdfRole:
            return resource.id in self._pdf_resource_ids
        spec = self._ROLES.get(role)
        return spec[1](resource) if spec else None

    def set_progress(self, progress: dict[int, float]) -> None:
        """Kaynak kimligi -> okuma orani; yalnizca degistiyse kartlara bildirilir."""
        if progress == self._progress:
            return
        self._progress = dict(progress)
        if self._resources:
            self.dataChanged.emit(self.index(0), self.index(len(self._resources) - 1), [self.ReadingProgressRole])

    def set_pdf_resources(self, resource_ids: set[int]) -> None:
        """PDF bagli kaynak kimlikleri; yalnizca degistiyse kartlara bildirilir."""
        updated = set(resource_ids)
        if updated == self._pdf_resource_ids:
            return
        self._pdf_resource_ids = updated
        if self._resources:
            self.dataChanged.emit(self.index(0), self.index(len(self._resources) - 1), [self.HasPdfRole])

    def set_resources(self, resources: list[Resource]) -> None:
        self.beginResetModel()
        self._resources = list(resources)
        self.endResetModel()
        self.countChanged.emit()

