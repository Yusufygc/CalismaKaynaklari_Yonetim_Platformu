"""Ayarlar > Telegram alt koprusu (`bridge.settings.telegram`).

Calisma aninda `models` veya `sqlalchemy` import etmez (katman kurali). Ag ve PDF hazirligi
`TelegramSyncWorker` uzerinden arka plan thread'inde kosar; SQLite yazimi ana thread'de yapilir."""
from __future__ import annotations

import os
from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from core.constants.telegram import (
    SETTING_TELEGRAM_BOT_USERNAME,
    TELEGRAM_POLL_INTERVAL_MS,
    TelegramConfig,
    load_telegram_config,
    save_telegram_config,
)
from core.events import event_bus
from core.exceptions import TelegramError
from core.logger import log
from services.telegram_source import TelegramBotApiSource, TelegramQueueSource
from services.telegram_sync_service import TelegramFetchBatch, apply_telegram_batch
from services.windows_startup_service import WindowsStartupService
from utils.date_utils import format_local_datetime
from workers.telegram_worker import (
    TelegramFinalizeWorker,
    TelegramSyncWorker,
    TelegramVerifyWorker,
)

if TYPE_CHECKING:
    from ui_qml.context import BridgeContext


def _format_sync_time(raw: str) -> str:
    if not raw:
        return "Henüz eşitlenmedi"
    try:
        return format_local_datetime(datetime.fromisoformat(raw))
    except (TypeError, ValueError):
        return str(raw)


def _mask_token_hint(token: str) -> str:
    cleaned = (token or "").strip()
    if not cleaned:
        return ""
    if len(cleaned) < 8:
        return "****"
    return f"{cleaned[:3]}****{cleaned[-4:]}"


def _parse_chat_id(raw: str) -> int | None:
    text = (raw or "").strip()
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        return None


def _validate_telegram_input(bot_token: str, chat_id: str, enabled: bool) -> tuple[str, int | None, str | None]:
    token = (bot_token or "").strip()
    chat_raw = (chat_id or "").strip()
    parsed_chat = _parse_chat_id(chat_raw)
    if chat_raw and parsed_chat is None:
        return token, None, "Chat ID yalnızca rakamlardan oluşmalıdır (negatif grup kimliği dahil)."
    if enabled and (not token or parsed_chat is None):
        return token, None, "Otomatik eşitlemeyi açmak için Bot Token ve Chat ID gerekli."
    return token, parsed_chat, None


class TelegramBridge(QObject):
    """Telegram bot yapilandirmasi, elle/otomatik esitleme ve Windows baslangic gorevi."""

    stateChanged = Signal()
    syncingChanged = Signal(bool)
    chatDetected = Signal(str, str)  # chat_id, gonderen adi

    def __init__(
        self,
        ctx: BridgeContext,
        parent: QObject | None = None,
        *,
        source_factory: Callable[[str], TelegramQueueSource] | None = None,
        startup_service: WindowsStartupService | None = None,
    ) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self._source_factory = source_factory or TelegramBotApiSource
        self._startup = startup_service or WindowsStartupService()
        self._is_syncing = False
        self._manual_sync = False
        self._startup_installed: bool | None = None
        self._active_source: TelegramQueueSource | None = None
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(TELEGRAM_POLL_INTERVAL_MS)
        self._poll_timer.timeout.connect(lambda: self.syncNow(False))

    @Property("QVariantMap", notify=stateChanged)
    def state(self) -> dict:
        cfg = load_telegram_config(self._ctx.user_settings)
        if self._startup_installed is None:
            self._startup_installed = self._startup.is_installed()
        return {
            "enabled": cfg.enabled,
            "configured": cfg.configured,
            "hasBotToken": bool(cfg.bot_token),
            "tokenHint": _mask_token_hint(cfg.bot_token),
            "chatId": str(cfg.chat_id) if cfg.chat_id is not None else "",
            "botUsername": cfg.bot_username,
            "lastSyncText": _format_sync_time(cfg.last_sync_at),
            "lastSummary": cfg.last_summary or "Henüz kayıt yok",
            "startupTaskInstalled": self._startup_installed,
            "startupTaskSupported": self._startup.is_supported(),
        }

    @Property(bool, notify=syncingChanged)
    def isSyncing(self) -> bool:
        return self._is_syncing

    def _set_syncing(self, value: bool) -> None:
        if self._is_syncing != value:
            self._is_syncing = value
            self.syncingChanged.emit(value)

    @Slot(str, str, bool)
    def saveConfig(self, bot_token: str, chat_id: str, enabled: bool) -> None:
        current = load_telegram_config(self._ctx.user_settings)
        effective_token = (bot_token or "").strip() or current.bot_token
        cleaned_token, parsed_chat, error = _validate_telegram_input(effective_token, chat_id, enabled)
        if error:
            self._ctx.notify.error(error)
            return
        cfg = TelegramConfig(
            enabled=bool(enabled),
            bot_token=cleaned_token,
            chat_id=parsed_chat,
            bot_username=current.bot_username if cleaned_token == current.bot_token else "",
        )
        if not save_telegram_config(self._ctx.user_settings, cfg):
            self._ctx.notify.error("Telegram ayarları kaydedilemedi.")
            return
        self._poll_timer.start() if (cfg.enabled and cfg.configured) else self._poll_timer.stop()
        self.stateChanged.emit()
        self._ctx.notify.info("Telegram ayarları kaydedildi.")

    @Slot()
    def clearConfig(self) -> None:
        self._poll_timer.stop()
        if not save_telegram_config(self._ctx.user_settings, TelegramConfig()):
            self._ctx.notify.error("Telegram ayarları temizlenemedi.")
            return
        self.stateChanged.emit()
        self._ctx.notify.info("Telegram bağlantısı kaldırıldı.")

    @Slot(str)
    def testAndDetectChat(self, bot_token: str) -> None:
        token = (bot_token or "").strip() or load_telegram_config(self._ctx.user_settings).bot_token
        if not token:
            self._ctx.notify.error("Önce BotFather token'ını girin.")
            return
        try:
            source = self._source_factory(token)
        except TelegramError as exc:
            self._ctx.notify.error(str(exc))
            return
        worker = TelegramVerifyWorker(token, source=source)
        worker.signals.finished.connect(self._on_verify_finished)
        worker.signals.failed.connect(self._on_verify_failed)
        self._ctx.thread_pool.start(worker)

    def _on_verify_finished(self, info: dict) -> None:
        username = str(info.get("bot_username") or "")
        chat_id = str(info.get("chat_id") or "")
        sender = str(info.get("sender_name") or "")
        if username:
            self._ctx.user_settings.set(SETTING_TELEGRAM_BOT_USERNAME, username)
        if chat_id:
            self.chatDetected.emit(chat_id, sender)
            who = f" ({sender})" if sender else ""
            self._ctx.notify.info(f"Bot @{username} doğrulandı; sohbet bulundu{who}.")
        else:
            self._ctx.notify.info(f"Bot @{username} doğrulandı. Chat ID için bota Telegram'dan /start yazıp tekrar deneyin.")
        self.stateChanged.emit()

    def _on_verify_failed(self, error_msg: str) -> None:
        self._ctx.notify.error(f"Bot doğrulanamadı: {error_msg}")

    @Slot()
    @Slot(bool)
    def syncNow(self, manual: bool = True) -> None:
        if self._is_syncing:
            return
        cfg = load_telegram_config(self._ctx.user_settings)
        if not cfg.configured:
            if manual:
                self._ctx.notify.error("Önce Telegram Bot Token ve Chat ID ayarlarını kaydedin.")
            return
        try:
            source = self._source_factory(cfg.bot_token)
        except TelegramError as exc:
            if manual:
                self._ctx.notify.error(str(exc))
            return
        self._active_source = source
        self._manual_sync = manual
        self._set_syncing(True)
        worker = TelegramSyncWorker(source, cfg, self._ctx.pdf_library.documents().store)
        worker.signals.finished.connect(self._on_sync_finished)
        worker.signals.failed.connect(self._on_sync_failed)
        self._ctx.thread_pool.start(worker)

    @Slot()
    def startupSync(self) -> None:
        if os.environ.get("PKM_NO_TELEGRAM_SYNC") == "1":
            return
        cfg = load_telegram_config(self._ctx.user_settings)
        if not cfg.enabled or not cfg.configured:
            return
        self._poll_timer.start()
        self.syncNow(False)

    def _on_sync_finished(self, batch: TelegramFetchBatch) -> None:
        self._set_syncing(False)
        store = self._ctx.pdf_library.documents().store
        report = apply_telegram_batch(
            self._ctx.controllers.session,
            batch,
            store,
            self._ctx.user_settings,
            on_resource_added=event_bus.resource_added.emit,
        )
        for doc_id in report.added_pdf_document_ids:
            self._ctx.text_indexer.enqueue(doc_id)
        for res_id in report.updated_resource_ids:
            event_bus.resource_updated.emit(res_id)
        if self._active_source is not None and (report.max_update_id > 0 or report.replies):
            self._ctx.thread_pool.start(TelegramFinalizeWorker(self._active_source, report))
        self.stateChanged.emit()
        if report.added_resource_ids or report.updated_resource_ids or self._manual_sync:
            self._ctx.notify.info(f"Telegram: {report.summary_text()}")

    def _on_sync_failed(self, error_msg: str) -> None:
        self._set_syncing(False)
        log.warning("Telegram esitleme hatasi: %s", error_msg)
        if self._manual_sync:
            self._ctx.notify.error(f"Telegram eşitlenemedi: {error_msg}")

    @Slot(bool)
    def setStartupTaskEnabled(self, enabled: bool) -> None:
        try:
            if enabled:
                self._startup.install()
                self._ctx.notify.info("Windows başlangıç görevi kuruldu.")
            else:
                self._startup.uninstall()
                self._ctx.notify.info("Windows başlangıç görevi kaldırıldı.")
        except TelegramError as exc:
            self._ctx.notify.error(str(exc))
        finally:
            self._startup_installed = self._startup.is_installed()
        self.stateChanged.emit()
