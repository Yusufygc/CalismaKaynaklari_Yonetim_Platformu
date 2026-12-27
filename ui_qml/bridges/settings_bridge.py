from PySide6.QtCore import Property, QObject, Signal, Slot

from controllers._guard import run_guarded
from core.constants.appearance import (
    DEFAULT_FONT_PAIR,
    DEFAULT_PALETTE,
    FONT_PAIR_IDS,
    PALETTE_IDS,
    SETTING_FONT_PAIR,
    SETTING_PALETTE,
)
from core.constants.strings import AppStrings
from core.events import event_bus
from services.category_service import CategoryService
from services.tag_service import TagService
from ui_qml.bridges.telegram_bridge import TelegramBridge
from ui_qml.context import SETTING_AUTO_METADATA, BridgeContext

_DEFAULT_CATEGORY_COLOR = "#64748B"


def _stored_setting(ctx: BridgeContext, key: str, allowed: tuple[str, ...], default: str) -> str:
    value = ctx.user_settings.get(key, default)
    return value if value in allowed else default


class SettingsBridge(QObject):
    """Ayarlar sayfasi: kategori/etiket yonetimi, kunye otomatik doldurma ve gorunum (tema/yazi tipi) ayarlari.

    Kategori/etiket degisince acik kaynak listesi/cekmece/okuyucu tazelemesi bu sinifin isi degildir:
    `category_*` / `tag_*` olaylarini `LibraryBridge` ve `ReaderBridge` dinler.
    """

    categoriesChanged = Signal()
    tagsChanged = Signal()
    autoFillChanged = Signal()
    paletteChanged = Signal()
    fontPairChanged = Signal()

    def __init__(self, ctx: BridgeContext, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self._categories_cache: list[dict] = []
        self._tags_cache: list[dict] = []
        self._palette = _stored_setting(ctx, SETTING_PALETTE, PALETTE_IDS, DEFAULT_PALETTE)
        self._font_pair = _stored_setting(ctx, SETTING_FONT_PAIR, FONT_PAIR_IDS, DEFAULT_FONT_PAIR)
        self._telegram = TelegramBridge(ctx, self)

    @Property(QObject, constant=True)
    def telegram(self) -> QObject:
        return self._telegram

    @Property(list, notify=categoriesChanged)
    def categories(self) -> list:
        return self._categories_cache

    @Property(list, notify=tagsChanged)
    def tags(self) -> list:
        return self._tags_cache

    @Property(bool, notify=autoFillChanged)
    def autoFill(self) -> bool:
        return self._ctx.auto_metadata_enabled()

    @Property(str, notify=paletteChanged)
    def paletteId(self) -> str:
        return self._palette

    @Property(str, notify=fontPairChanged)
    def fontPairId(self) -> str:
        return self._font_pair

    def refresh(self) -> None:
        self.reload_categories()
        self.reload_tags()

    def reload_categories(self) -> None:
        cats = CategoryService(self._ctx.controllers.session).get_all_with_counts()
        self._categories_cache = [
            {
                "id": c.id,
                "name": c.name,
                "color_hex": c.color_hex or _DEFAULT_CATEGORY_COLOR,
                "icon": c.icon or "",
                "resource_count": count,
            }
            for c, count in cats
        ]
        self.categoriesChanged.emit()

    def reload_tags(self) -> None:
        tags = TagService(self._ctx.controllers.session).get_all_with_counts()
        self._tags_cache = [
            {
                "id": t.id,
                "name": t.name,
                "resource_count": count,
            }
            for t, count in tags
        ]
        self.tagsChanged.emit()

    # ------------------------------------------------------------------ #
    # Kategori
    # ------------------------------------------------------------------ #

    @Slot(str, str, str)
    def createCategory(self, name: str, color_hex: str, icon: str = "") -> None:
        if not name.strip():
            return
        svc = CategoryService(self._ctx.controllers.session)
        result = run_guarded(
            lambda: svc.create_category(name.strip(), color_hex.strip() or _DEFAULT_CATEGORY_COLOR, icon.strip()),
            "Kategori eklenemedi",
        )
        if result is None:
            return
        self.reload_categories()
        self._ctx.notify.info(AppStrings.NOTIFICATION_CATEGORY_ADDED_FMT.format(name=name))

    @Slot(int, str, str, str)
    def updateCategory(self, category_id: int, name: str, color_hex: str, icon: str = "") -> None:
        if not name.strip():
            return
        svc = CategoryService(self._ctx.controllers.session)
        result = run_guarded(
            lambda: svc.update_category(category_id, name.strip(), color_hex.strip(), icon.strip()),
            "Kategori guncellenemedi",
        )
        if result is None:
            return
        event_bus.category_updated.emit(result.id)
        self.reload_categories()
        self._ctx.notify.info(AppStrings.NOTIFICATION_CATEGORY_UPDATED)

    @Slot(int)
    def deleteCategory(self, category_id: int) -> None:
        svc = CategoryService(self._ctx.controllers.session)
        if not run_guarded(lambda: (svc.delete_category(category_id), True)[1], "Kategori silinemedi", False):
            return
        event_bus.category_deleted.emit(category_id)
        self.reload_categories()
        self._ctx.notify.info(AppStrings.NOTIFICATION_CATEGORY_DELETED)

    # ------------------------------------------------------------------ #
    # Etiket
    # ------------------------------------------------------------------ #

    @Slot(str)
    def createTag(self, name: str) -> None:
        if not name.strip():
            return
        svc = TagService(self._ctx.controllers.session)
        if run_guarded(lambda: svc.create_tag(name.strip()), "Etiket eklenemedi") is None:
            return
        self.reload_tags()
        self._ctx.notify.info(AppStrings.NOTIFICATION_TAG_ADDED_FMT.format(name=name))

    @Slot(int, str)
    def updateTag(self, tag_id: int, new_name: str) -> None:
        if not new_name.strip():
            return
        svc = TagService(self._ctx.controllers.session)
        result = run_guarded(lambda: svc.update_tag(tag_id, new_name.strip()), "Etiket guncellenemedi")
        if result is None:
            return
        event_bus.tag_updated.emit(result.id)
        self.reload_tags()
        self._ctx.notify.info(AppStrings.NOTIFICATION_TAG_UPDATED)

    @Slot(int)
    def deleteTag(self, tag_id: int) -> None:
        svc = TagService(self._ctx.controllers.session)
        if not run_guarded(lambda: (svc.delete_tag(tag_id), True)[1], "Etiket silinemedi", False):
            return
        event_bus.tag_deleted.emit(tag_id)
        self.reload_tags()
        self._ctx.notify.info(AppStrings.NOTIFICATION_TAG_DELETED)

    # ------------------------------------------------------------------ #
    # Kunye & Gorunum
    # ------------------------------------------------------------------ #

    @Slot(bool)
    def setAutoFill(self, enabled: bool) -> None:
        if not self._ctx.user_settings.set(SETTING_AUTO_METADATA, bool(enabled)):
            self._ctx.notify.error("Ayar kaydedilemedi.")
            return
        self.autoFillChanged.emit()

    @Slot(str)
    def setPalette(self, palette_id: str) -> None:
        if palette_id not in PALETTE_IDS or palette_id == self._palette:
            return
        if not self._ctx.user_settings.set(SETTING_PALETTE, palette_id):
            self._ctx.notify.error("Ayar kaydedilemedi.")
            return
        self._palette = palette_id
        self.paletteChanged.emit()

    @Slot(str)
    def setFontPair(self, pair_id: str) -> None:
        if pair_id not in FONT_PAIR_IDS or pair_id == self._font_pair:
            return
        if not self._ctx.user_settings.set(SETTING_FONT_PAIR, pair_id):
            self._ctx.notify.error("Ayar kaydedilemedi.")
            return
        self._font_pair = pair_id
        self.fontPairChanged.emit()

    @Slot()
    def resetAppearance(self) -> None:
        self.setPalette(DEFAULT_PALETTE)
        self.setFontPair(DEFAULT_FONT_PAIR)
