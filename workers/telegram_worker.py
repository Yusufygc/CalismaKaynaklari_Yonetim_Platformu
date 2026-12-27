"""Telegram Bot API ag ve PDF hazirligi icin arka plan QRunnable worker'lari."""
from __future__ import annotations

from PySide6.QtCore import QObject, QRunnable, Signal

from core.constants.telegram import TelegramConfig
from core.exceptions import TelegramError
from core.logger import log
from pdfkit.infra.file_store import FileStore
from services.telegram_source import TelegramBotApiSource, TelegramQueueSource, mask_bot_token
from services.telegram_sync_service import (
    TelegramApplyReport,
    fetch_telegram_batch,
    finalize_telegram_batch,
)
from workers.emit import emit_safely


class TelegramSyncWorkerSignals(QObject):
    finished = Signal(object)
    failed = Signal(str)


class TelegramSyncWorker(QRunnable):
    """Bekleyen Telegram mesajlarini arka planda ceker ve PDF'leri hazirlar (DB'ye dokunmaz)."""

    def __init__(self, source: TelegramQueueSource, config: TelegramConfig, pdf_store: FileStore) -> None:
        super().__init__()
        self._source = source
        self._config = config
        self._pdf_store = pdf_store
        self.signals = TelegramSyncWorkerSignals()

    def run(self) -> None:
        try:
            batch = fetch_telegram_batch(self._source, self._config, self._pdf_store)
        except TelegramError as exc:
            message = mask_bot_token(str(exc), self._config.bot_token)
            log.warning("Telegram esitlemesi basarisiz: %s", message)
            emit_safely(self.signals, "failed", message)
            return
        except Exception as exc:
            message = mask_bot_token(str(exc), self._config.bot_token)
            log.exception("Telegram esitlemesinde beklenmeyen hata: %s", message)
            emit_safely(self.signals, "failed", f"Beklenmeyen hata: {message}")
            return
        emit_safely(self.signals, "finished", batch)


class TelegramFinalizeWorker(QRunnable):
    """DB yazimindan sonra Telegram offset onayini ve yanit mesajlarini gonderir."""

    def __init__(self, source: TelegramQueueSource, report: TelegramApplyReport) -> None:
        super().__init__()
        self._source = source
        self._report = report

    def run(self) -> None:
        try:
            finalize_telegram_batch(self._source, self._report)
        except Exception:
            log.warning("Telegram onay/yanit adimi tamamlanamadi", exc_info=True)


class TelegramVerifyWorkerSignals(QObject):
    finished = Signal(dict)
    failed = Signal(str)


class TelegramVerifyWorker(QRunnable):
    """Bot token'ini `getMe` ile dogrular ve son mesajdan sohbet kimligini bulmaya calisir."""

    def __init__(self, token: str, source: TelegramBotApiSource | None = None) -> None:
        super().__init__()
        self._token = token
        self._source = source
        self.signals = TelegramVerifyWorkerSignals()

    def run(self) -> None:
        try:
            source = self._source or TelegramBotApiSource(self._token)
            bot = source.verify_bot()
            chat = source.detect_latest_chat()
        except TelegramError as exc:
            emit_safely(self.signals, "failed", mask_bot_token(str(exc), self._token))
            return
        except Exception as exc:
            emit_safely(self.signals, "failed", mask_bot_token(str(exc), self._token))
            return
        payload = {
            "bot_username": str(bot.get("username") or ""),
            "bot_first_name": str(bot.get("first_name") or ""),
            "chat_id": str(chat[0]) if chat is not None else "",
            "sender_name": str(chat[1]) if chat is not None else "",
        }
        emit_safely(self.signals, "finished", payload)
