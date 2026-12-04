"""QML - LinkedIn kaydedilenler senkronu kopru katmani.

Giris ve sayfa okuma QML `WebEngineView` icinde, bu kopru'nun sundugu kalici profille yapilir.
Sayfadan okunan ham gonderiler once arka planda `lnkd.in` cozumunden gecer, sonra ana
thread'de controller uzerinden kaynaga donusur. Uygulama kodu cerezlere hic dokunmaz.
"""
from __future__ import annotations

import shutil
from typing import Any
from urllib.parse import urlparse

from PySide6.QtCore import Property, QObject, Signal, Slot
from PySide6.QtWebEngineQuick import QQuickWebEngineProfile

from core.logger import log
from core.paths import linkedin_profile_dir, resource_path
from services.linkedin_import_service import ImportOutcome, SavedPost, sync_should_stop
from ui_qml.importers import MetadataScraper
from utils.linkedin_utils import is_linkedin_host, resolve_short_link
from workers.linkedin_resolve_worker import LinkedInResolveWorker

SETTING_CONNECTED = "linkedin.connected"
SETTING_FULL_SCAN_DONE = "linkedin.full_scan_done"
_EXTRACT_SCRIPT = ("qml", "linkedin", "saved_posts.js")
_EXPIRED_PATHS = ("/login", "/uas/login", "/authwall")


def url_action(mode: str, url: str) -> str:
    """Tarayici adresine gore pencerenin yapacagi is: connected / expired / challenge / saved / goto_saved / ''."""
    if not is_linkedin_host(url):
        return ""
    path = urlparse(url).path
    if mode == "login":
        return "connected" if path.startswith("/feed") else ""
    if path.startswith(_EXPIRED_PATHS):
        return "expired"
    if path.startswith("/checkpoint"):
        return "challenge"
    if path.startswith("/my-items/saved-posts"):
        return "saved"
    if path.startswith("/feed"):
        return "goto_saved"  # dogrulama sonrasi akisa dondurulduyse kaydedilenlere geri git
    return ""


class LinkedInBridge(QObject):
    connectedChanged = Signal()
    syncingChanged = Signal()
    progressChanged = Signal()
    batchProcessed = Signal(bool)  # True: senkron dursun
    syncFinished = Signal(int, int, int)  # eklenen, birlestirilen, atlanan

    def __init__(self, ctx: Any, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self._scraper = MetadataScraper(ctx, self)
        self._profile: QQuickWebEngineProfile | None = None
        self._syncing = False
        self._reset_counts()

    def _reset_counts(self) -> None:
        self._seen: set[str] = set()
        self._known: set[str] = set()
        self._full_scan_done = False
        self._processed = self._added = self._merged = self._skipped = 0

    # ------------------------------------------------------------------ #
    # Durum
    # ------------------------------------------------------------------ #

    @Property(bool, notify=connectedChanged)
    def connected(self) -> bool:
        return self._ctx.user_settings.get(SETTING_CONNECTED, False) is True

    def _set_connected(self, value: bool) -> None:
        self._ctx.user_settings.set(SETTING_CONNECTED, value)
        self.connectedChanged.emit()

    @Property(bool, notify=syncingChanged)
    def syncing(self) -> bool:
        return self._syncing

    def _set_syncing(self, value: bool) -> None:
        if self._syncing != value:
            self._syncing = value
            self.syncingChanged.emit()

    @Property(int, notify=progressChanged)
    def processedCount(self) -> int:
        return self._processed

    @Property(int, notify=progressChanged)
    def addedCount(self) -> int:
        return self._added

    @Property(QObject, constant=True)
    def profile(self) -> QObject:
        """Kalici, adlandirilmis tarayici profili; ilk eristimde olusturulur (WebEngine baslatilmis olmali)."""
        if self._profile is None:
            path = str(linkedin_profile_dir())
            self._profile = QQuickWebEngineProfile("linkedin", self)
            self._profile.setPersistentStoragePath(path)
            self._profile.setCachePath(path)
            self._profile.setPersistentCookiesPolicy(QQuickWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)
        return self._profile

    @Property(str, constant=True)
    def extractScript(self) -> str:
        return resource_path(*_EXTRACT_SCRIPT).read_text(encoding="utf-8")

    # ------------------------------------------------------------------ #
    # Oturum
    # ------------------------------------------------------------------ #

    @Slot(str, str, result=str)
    def urlAction(self, mode: str, url: str) -> str:
        return url_action(mode, url)

    @Slot()
    def markConnected(self) -> None:
        self._set_connected(True)

    @Slot()
    def disconnectAccount(self) -> None:
        """Cerezleri ve onbellegi siler; profil bu oturumda hic acilmadiysa klasoru tamamen kaldirir."""
        if self._profile is not None:
            self._profile.cookieStore().deleteAllCookies()
            self._profile.clearHttpCache()
        else:
            shutil.rmtree(linkedin_profile_dir(), ignore_errors=True)
        self._ctx.user_settings.set(SETTING_FULL_SCAN_DONE, False)
        self._set_connected(False)
        log.info("LinkedIn oturumu kapatildi.")

    @Slot()
    def sessionExpired(self) -> None:
        self._set_connected(False)
        self._set_syncing(False)
        self._ctx.notify.error("LinkedIn oturumu düştü, ayarlardan yeniden bağlanın.")

    # ------------------------------------------------------------------ #
    # Senkron
    # ------------------------------------------------------------------ #

    @Slot()
    def startSync(self) -> None:
        if self._syncing:
            return
        self._reset_counts()
        self._known = self._ctx.controllers.linkedin.known_urns()
        self._full_scan_done = self._ctx.user_settings.get(SETTING_FULL_SCAN_DONE, False) is True
        self._set_syncing(True)
        self.progressChanged.emit()

    @Slot("QVariantList")
    def submitBatch(self, posts: list) -> None:
        """Sayfadan okunan gorunur gonderiler; bitince `batchProcessed(stop)` yayinlanir."""
        if not self._syncing:
            return
        batch_urns: list[str] = []
        fresh: list[dict] = []
        for raw in posts:
            post = SavedPost.from_dict(raw) if isinstance(raw, dict) else None
            if post is None:
                continue
            batch_urns.append(post.urn)
            if post.urn not in self._seen:  # DOM yeniden cizimi ayni gonderiyi tekrar verebilir
                self._seen.add(post.urn)
                fresh.append({**raw, "urn": post.urn})
        if not fresh:
            self._emit_stop(batch_urns)
            return
        worker = LinkedInResolveWorker(fresh, resolver=resolve_short_link)
        worker.signals.finished.connect(lambda resolved: self._import(resolved, batch_urns))
        self._ctx.thread_pool.start(worker)

    def _import(self, resolved: list[dict], batch_urns: list[str]) -> None:
        if not self._syncing:  # pencere kapatildi / oturum dustu
            return
        controller = self._ctx.controllers.linkedin
        for raw in resolved:
            post = SavedPost.from_dict(raw)
            outcome, resource = controller.import_post(post)
            self._processed += 1
            if outcome is ImportOutcome.ADDED:
                self._added += 1
                if not controller.is_post_only(resource):
                    self._scraper.schedule(resource.id, resource.url)
            elif outcome is ImportOutcome.MERGED:
                self._merged += 1
            else:
                self._skipped += 1
        self.progressChanged.emit()
        self._emit_stop(batch_urns)

    def _emit_stop(self, batch_urns: list[str]) -> None:
        self.batchProcessed.emit(sync_should_stop(batch_urns, self._known, self._full_scan_done, self._processed))

    @Slot(bool)
    def finishSync(self, reached_end: bool) -> None:
        if not self._syncing:
            return
        if reached_end:
            self._ctx.user_settings.set(SETTING_FULL_SCAN_DONE, True)
        self._set_syncing(False)
        self.syncFinished.emit(self._added, self._merged, self._skipped)
        self._ctx.notify.info(
            f"LinkedIn senkronu bitti: {self._added} yeni, {self._merged} mevcut kayda bağlandı."
        )
        log.info("LinkedIn senkronu: islenen=%d eklenen=%d birlesen=%d atlanan=%d",
                 self._processed, self._added, self._merged, self._skipped)
