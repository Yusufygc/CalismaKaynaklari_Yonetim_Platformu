from contextlib import contextmanager

from PySide6.QtCore import Property, QObject, Signal, Slot

from core.constants.strings import AppStrings
from core.logger import log
from models import ResourceStatus
from services.workspace import WORKSPACE_GENERAL, classify_workspace, filter_by_workspace
from ui_qml.context import BridgeContext
from ui_qml.importers import MetadataScraper, PdfImporter
from ui_qml.library_events import LibraryEventRouter
from ui_qml.models.resource_list_model import ResourceListModel
from ui_qml.resource_form import ResourceFormHandler
from utils.url_utils import normalize_url


def _library_stats(resources: list) -> dict:
    """Kenar cubugu sayaclari: toplam, durum bazinda, favori ve kategori sayilari."""
    by_status = {status: 0 for status in ResourceStatus}
    by_category: dict[str, int] = {}
    for resource in resources:
        by_status[resource.status] = by_status.get(resource.status, 0) + 1
        if resource.category_id is not None:
            key = str(resource.category_id)
            by_category[key] = by_category.get(key, 0) + 1
    return {
        "total": len(resources),
        "inbox": by_status[ResourceStatus.INBOX],
        "planned": by_status[ResourceStatus.PLANNED],
        "in_progress": by_status[ResourceStatus.IN_PROGRESS],
        "completed": by_status[ResourceStatus.COMPLETED],
        "favorites": sum(1 for r in resources if r.is_favorite),
        "category_counts": by_category,
    }


def _positive_id(value: str) -> int | None:
    """QML'den gelen kimlik metni; bos, "0" ya da sayisal olmayan deger filtre yok demektir."""
    return int(value) if value and value.isdigit() and value != "0" else None


def _status_key_of(filters: dict) -> str:
    statuses = filters.get("statuses") or []
    return statuses[0].name if statuses else "ALL"


def _has_active_filters(filters: dict) -> bool:
    return bool(
        filters.get("keyword")
        or filters.get("category_id") is not None
        or filters.get("tag_ids")
        or filters.get("statuses")
        or filters.get("priorities")
        or filters.get("favorites_only")
        or filters.get("urls_only")
    )


def _stats_from_rows(rows: list[tuple], pdf_ids: set[int], workspace_mode: str) -> dict:
    """Hafif (id, status, is_favorite, url, extra_metadata, category_id) satirlarindan calisma alani sayaclari."""
    by_status = {status: 0 for status in ResourceStatus}
    by_category: dict[str, int] = {}
    total = 0
    favorites = 0
    for resource_id, status, is_favorite, url, meta, category_id in rows:
        if classify_workspace(resource_id, url, meta, pdf_ids) != workspace_mode:
            continue
        total += 1
        by_status[status] = by_status.get(status, 0) + 1
        if is_favorite:
            favorites += 1
        if category_id is not None:
            key = str(category_id)
            by_category[key] = by_category.get(key, 0) + 1
    return {
        "total": total,
        "inbox": by_status[ResourceStatus.INBOX],
        "planned": by_status[ResourceStatus.PLANNED],
        "in_progress": by_status[ResourceStatus.IN_PROGRESS],
        "completed": by_status[ResourceStatus.COMPLETED],
        "favorites": favorites,
        "category_counts": by_category,
    }


def _delete_many(library: "LibraryBridge", resource_ids: list) -> int:
    unique_ids = []
    for raw_id in resource_ids:
        try:
            rid = int(raw_id)
        except (TypeError, ValueError):
            continue
        if rid > 0 and rid not in unique_ids:
            unique_ids.append(rid)
    if not unique_ids:
        return 0
    deleted = 0
    with library.suspend_events():
        for rid in unique_ids:
            if library.delete_quietly(rid):
                deleted += 1
    if deleted > 0:
        library.reload()
        msg = (
            AppStrings.NOTIFICATION_RESOURCE_DELETED
            if deleted == 1
            else AppStrings.NOTIFICATION_RESOURCES_DELETED_FMT.format(count=deleted)
        )
        library._ctx.notify.info(msg)
    return deleted


def _content_matches(pdf_library, enabled: bool, keyword: str) -> list[int]:
    """Anahtar kelimenin PDF metninde gectigi kaynaklar (tam metin dizininden); kapaliysa/bossa/hatada bos."""
    if not enabled or not keyword:
        return []
    try:
        return pdf_library.searching().matching_resource_ids(keyword)
    except Exception:
        log.exception("Kutuphane aramasinda PDF icerigi taranamadi")
        return []


class LibraryBridge(QObject):
    """Kaynak kutuphanesi: vitrin listesi/filtreleri, detay cekmecesi, kaynak ekleme-duzenleme-silme,
    yerel PDF iceri aktarma ve istatistikler."""

    selectedResourceChanged = Signal()
    isDrawerOpenChanged = Signal(bool)
    statsChanged = Signal()
    searchInContentChanged = Signal()
    urlScraped = Signal(dict)
    pdfImportFinished = Signal(bool)  # her importLocalPdf istegi tam bir kez yayar
    resourcesReloaded = Signal()  # Liste yenilendi (diger bridge'ler kutuphane bayraklarini tazeler)

    def __init__(self, ctx: BridgeContext, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self._resources = ctx.controllers.resources
        self._model = ResourceListModel(self)
        self._selected_resource: dict = {}
        self._is_drawer_open = False
        self.workspace_mode: str = WORKSPACE_GENERAL
        self._search_in_content = False  # oturumluk: arama kutusu PDF'lerin icindeki metne de bakar
        self._stats_cache: dict = {}
        # Acik alanlar (bridge disindan `LibraryEventRouter` ve `MarketSaver` kullanir).
        self.events_suspended = False
        self.filters: dict = {
            "keyword": "",
            "category_id": None,
            "tag_ids": None,
            "statuses": None,
            "favorites_only": False,
        }
        self._form = ResourceFormHandler(ctx)
        self._scraper = MetadataScraper(ctx, self)
        self._scraper.formScraped.connect(self.urlScraped)
        self._importer = PdfImporter(ctx, self)
        self._importer.finished.connect(self.pdfImportFinished)
        self.intake_bridge: QObject | None = None
        LibraryEventRouter(self)

    # ------------------------------------------------------------------ #
    # Properties
    # ------------------------------------------------------------------ #

    @Property(QObject, constant=True)
    def intake(self) -> QObject:
        return self.intake_bridge

    @Property(QObject, constant=True)
    def resourcesModel(self) -> QObject:
        return self._model

    @Property(dict, notify=selectedResourceChanged)
    def selectedResource(self) -> dict:
        return self._selected_resource

    @Property(bool, notify=isDrawerOpenChanged)
    def isDrawerOpen(self) -> bool:
        return self._is_drawer_open

    @Property(dict, notify=statsChanged)
    def stats(self) -> dict:
        return self._stats_cache

    # ------------------------------------------------------------------ #
    # Yukleme / yenileme
    # ------------------------------------------------------------------ #

    def reload(self) -> None:
        """Vitrin listesini (mevcut filtrelerle) ve istatistikleri yeniler; kutuphane indeksi gecersiz olur."""
        self._ctx.library_index.invalidate()
        pdf_ids = self._ctx.pdf_library.documents().linked_resource_ids()
        if _has_active_filters(self.filters):
            filtered = filter_by_workspace(
                self._resources.load_resources_with_filters(self.filters), pdf_ids, self.workspace_mode
            )
            stats = _stats_from_rows(self._resources.stats_rows(), pdf_ids, self.workspace_mode)
        else:
            filtered = filter_by_workspace(
                self._resources.load_resources_with_filters({}), pdf_ids, self.workspace_mode
            )
            stats = _library_stats(filtered)
        self._model.set_progress(self._ctx.pdf_library.progress_map())
        self._model.set_pdf_resources(pdf_ids)
        self._model.set_resources(filtered)
        self._stats_cache = stats
        self.statsChanged.emit()
        self.resourcesReloaded.emit()

    def refresh_progress(self) -> None:
        """PDF okuma ilerlemesi degisti: yalnizca kartlardaki ilerleme cubugunu tazeler (liste yeniden kurulmaz)."""
        self._model.set_progress(self._ctx.pdf_library.progress_map())

    @contextmanager
    def suspend_events(self):
        """Toplu islemde her kayit icin liste yenilemek yerine islem sonunda tek `reload()` yapilsin diye
        kaynak olaylarini gecici olarak susturur."""
        self.events_suspended = True
        try:
            yield
        finally:
            self.events_suspended = False

    def update_selected_if_matches(self, resource_id: int | None = None) -> None:
        """Acik cekmece `resource_id` kaynagindaysa (verilmezse acik olan kaynak icin) yeniden serilestirir."""
        selected_id = self._selected_resource.get("id")
        if selected_id is None or (resource_id is not None and resource_id != selected_id):
            return
        res = self._resources.get_resource(selected_id)
        if res:
            self._selected_resource = self._ctx.serializer.serialize(res, include_full_text=False)
            self.selectedResourceChanged.emit()

    # ------------------------------------------------------------------ #
    # Cekmece / secim
    # ------------------------------------------------------------------ #

    @Slot(int)
    def selectResource(self, resource_id: int) -> None:
        resource = self._resources.get_resource(resource_id)
        if resource:
            self._selected_resource = self._ctx.serializer.serialize(resource, include_full_text=False)
            self._is_drawer_open = True
            self.selectedResourceChanged.emit()
            self.isDrawerOpenChanged.emit(True)

    @Slot()
    def closeDrawer(self) -> None:
        if self._is_drawer_open:
            self._is_drawer_open = False
            self.isDrawerOpenChanged.emit(False)

    # ------------------------------------------------------------------ #
    # Filtreleme
    # ------------------------------------------------------------------ #

    @Property(bool, notify=searchInContentChanged)
    def searchInContent(self) -> bool:
        return self._search_in_content

    @Slot(bool)
    def setSearchInContent(self, enabled: bool) -> None:
        """Kutuphane arama kutusu, basligin/URL'nin/notun yani sira PDF'lerin icindeki metinde de arasin."""
        if enabled == self._search_in_content:
            return
        self._search_in_content = enabled
        self.searchInContentChanged.emit()
        if self.filters.get("keyword"):
            self.applyFilter(
                self.filters["keyword"],
                str(self.filters.get("category_id") or 0),
                "0",
                _status_key_of(self.filters),
                bool(self.filters.get("favorites_only")),
            )

    @Slot(str, str, str, str, bool)
    def applyFilter(
        self,
        keyword: str,
        category_id_str: str,
        tag_id_str: str,
        status_str: str,
        favorite_only: bool,
    ) -> None:
        category_id = _positive_id(category_id_str)
        tag_id = _positive_id(tag_id_str)
        status = None
        if status_str and status_str != "ALL":
            status = ResourceStatus.__members__.get(status_str)

        clean_keyword = keyword.strip() if keyword else ""
        self.filters = {
            "keyword": clean_keyword,
            "category_id": category_id,
            "tag_ids": [tag_id] if tag_id else None,
            "statuses": [status] if status else None,
            "favorites_only": favorite_only,
            "content_resource_ids": _content_matches(self._ctx.pdf_library, self._search_in_content, clean_keyword),
        }
        self.reload()

    # ------------------------------------------------------------------ #
    # Kaynak islemleri
    # ------------------------------------------------------------------ #

    @Slot(int)
    def togglePin(self, resource_id: int) -> None:
        if self._resources.toggle_pin(resource_id):
            self.reload()
            self.update_selected_if_matches(resource_id)

    @Slot(int)
    def toggleFavorite(self, resource_id: int) -> None:
        if self._resources.toggle_favorite(resource_id):
            self.reload()
            self.update_selected_if_matches(resource_id)

    @Slot(int, str)
    def updateResourceStatus(self, resource_id: int, status_str: str) -> None:
        status = ResourceStatus.__members__.get(status_str, ResourceStatus.PLANNED)
        if self._resources.update_resource(resource_id, {"status": status}) is None:
            return
        self.reload()
        self.update_selected_if_matches(resource_id)

    @Slot(int, str)
    def updateResourceNotes(self, resource_id: int, notes: str) -> None:
        if self._resources.update_resource(resource_id, {"content": notes}) is None:
            return
        self.reload()
        self.update_selected_if_matches(resource_id)
        self._ctx.notify.info(AppStrings.NOTIFICATION_NOTES_SAVED)

    @Slot(int)
    @Slot("QVariantList")
    def deleteResource(self, target) -> None:
        if isinstance(target, (list, tuple)):
            _delete_many(self, list(target))
            return
        if not self.delete_quietly(int(target)):
            return
        self.reload()
        self._ctx.notify.info(AppStrings.NOTIFICATION_RESOURCE_DELETED)

    def delete_quietly(self, resource_id: int) -> bool:
        """Kaydi ve ona ait yerel PDF'leri siler; listeyi yenilemez, bildirim gostermez (toplu silme icin)."""
        if self._selected_resource.get("id") == resource_id:
            self.closeDrawer()
        resource = self._resources.get_resource(resource_id)
        pdf_urls = self._ctx.pdf_files.owned_pdf_urls(resource) if resource else []
        # Acik okuyucu `resource_deleted` olayini dinleyip kendini kapatir (bkz. ReaderBridge).
        if not self._resources.delete_resource(resource_id):
            return False
        self._ctx.pdf_files.clear_failed(resource_id)
        for pdf_url in pdf_urls:
            self._ctx.pdf_files.cleanup_local_pdf(pdf_url)
        return True

    @Slot(str, int, result=str)
    def duplicateTitleFor(self, url: str, exclude_id: int = 0) -> str:
        """Ayni adrese sahip baska bir kaynagin basligi (form uyarisi icin); yoksa bos dizge."""
        return self._form.find_duplicate_title(url, exclude_id)

    @Slot(dict, result=bool)
    def saveResource(self, data: dict) -> bool:
        """Yeni kaynak ekler veya mevcudu gunceller. Basariliysa True; hata/kopya adreste False doner (form acik kalir,
        kullanici girdisini kaybetmez)."""
        payload = self._form.parse_payload(data, self.workspace_mode)
        if payload is None:
            return False

        resource_id = data.get("id")
        previous = self._form.snapshot(int(resource_id)) if resource_id else None
        url_changed = previous is None or normalize_url(previous.url) != normalize_url(payload["url"])
        duplicate = self._form.find_duplicate(payload["url"] or "", int(resource_id or 0)) if url_changed else None
        if duplicate is not None:  # adres degismeden duzenleme (baslik/etiket) eski kopyalari engellemez
            self._ctx.notify.error(AppStrings.NOTIFICATION_URL_DUPLICATE_FMT.format(title=duplicate.title))
            return False
        if resource_id:
            res = self._resources.update_resource(int(resource_id), payload)
            action_text = AppStrings.NOTIFICATION_ACTION_UPDATED
        else:
            res = self._resources.add_resource(payload)
            action_text = AppStrings.NOTIFICATION_ACTION_SAVED
            if res and res.url:
                self._scraper.schedule(res.id, res.url)  # Otomatik arka plan metadata cekimi

        if res is None:
            return False
        if previous is not None:
            self._form.cleanup_replaced_url(previous, res)

        self.reload()
        self.selectResource(res.id)
        self._ctx.notify.info(AppStrings.NOTIFICATION_RESOURCE_SAVED_FMT.format(action=action_text))
        return True

    @Slot(str)
    def scrapeUrl(self, url: str) -> None:
        """Yeni ekleme formundayken URL'den otomatik başlık/açıklama/görsel çeker (sonuç `urlScraped`)."""
        self._scraper.scrape_for_form(url)

    @Slot(str)
    def importLocalPdf(self, file_url: str) -> None:
        """Surukle-birak ile gelen yerel bir PDF'i kopyalayip kaynak olarak ekler (bkz. `PdfImporter`).
        Her cagri sonunda tam bir kez `pdfImportFinished(bool)` yayilir."""
        self._importer.import_pdf(file_url)
