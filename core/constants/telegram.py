"""Telegram bot yapilandirma anahtarlari, sabitler ve ayar okuyucu/yazici."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.user_settings import UserSettings

SETTING_TELEGRAM_ENABLED = "telegram_enabled"
SETTING_TELEGRAM_BOT_TOKEN = "telegram_bot_token"
SETTING_TELEGRAM_CHAT_ID = "telegram_chat_id"
SETTING_TELEGRAM_BOT_USERNAME = "telegram_bot_username"
SETTING_TELEGRAM_LAST_UPDATE_ID = "telegram_last_update_id"
SETTING_TELEGRAM_LAST_SYNC_AT = "telegram_last_sync_at"
SETTING_TELEGRAM_LAST_SUMMARY = "telegram_last_summary"

TELEGRAM_POLL_INTERVAL_MS = 30_000
TELEGRAM_MAX_PDF_BYTES = 20 * 1024 * 1024
TELEGRAM_TASK_NAME = "KaynakYonetimPlatformu_TelegramSync"


@dataclass(frozen=True)
class TelegramConfig:
    """Kullanici ayarlarindan okunan Telegram bot yapilandirmasi."""

    enabled: bool = False
    bot_token: str = ""
    chat_id: int | None = None
    bot_username: str = ""
    last_update_id: int = 0
    last_sync_at: str = ""
    last_summary: str = ""

    @property
    def configured(self) -> bool:
        return bool(self.bot_token.strip()) and self.chat_id is not None


def _parse_int(raw: object) -> int | None:
    if raw is None or isinstance(raw, bool):
        return None
    text = str(raw).strip()
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        return None


def load_telegram_config(user_settings: UserSettings) -> TelegramConfig:
    """`UserSettings` nesnesinden Telegram ayarlarini guvenli sekilde okur."""
    last_update = _parse_int(user_settings.get(SETTING_TELEGRAM_LAST_UPDATE_ID, 0)) or 0
    return TelegramConfig(
        enabled=bool(user_settings.get(SETTING_TELEGRAM_ENABLED, False)),
        bot_token=str(user_settings.get(SETTING_TELEGRAM_BOT_TOKEN, "") or "").strip(),
        chat_id=_parse_int(user_settings.get(SETTING_TELEGRAM_CHAT_ID)),
        bot_username=str(user_settings.get(SETTING_TELEGRAM_BOT_USERNAME, "") or "").strip(),
        last_update_id=max(0, last_update),
        last_sync_at=str(user_settings.get(SETTING_TELEGRAM_LAST_SYNC_AT, "") or "").strip(),
        last_summary=str(user_settings.get(SETTING_TELEGRAM_LAST_SUMMARY, "") or "").strip(),
    )


def save_telegram_config(user_settings: UserSettings, config: TelegramConfig) -> bool:
    """Telegram yapilandirma alanlarini `UserSettings`'e yazar; tumu basariliysa True."""
    pairs = (
        (SETTING_TELEGRAM_ENABLED, bool(config.enabled)),
        (SETTING_TELEGRAM_BOT_TOKEN, config.bot_token.strip() or None),
        (SETTING_TELEGRAM_CHAT_ID, config.chat_id),
        (SETTING_TELEGRAM_BOT_USERNAME, config.bot_username.strip() or None),
    )
    ok = True
    for key, value in pairs:
        if not user_settings.set(key, value):
            ok = False
    return ok


def save_telegram_sync_state(
    user_settings: UserSettings,
    *,
    last_update_id: int | None = None,
    last_sync_at: str | None = None,
    last_summary: str | None = None,
) -> bool:
    """Son esitleme durumunu (`offset`, zaman, ozet) atomik olarak gunceller."""
    ok = True
    if last_update_id is not None and last_update_id > 0:
        ok = user_settings.set(SETTING_TELEGRAM_LAST_UPDATE_ID, int(last_update_id)) and ok
    if last_sync_at is not None:
        ok = user_settings.set(SETTING_TELEGRAM_LAST_SYNC_AT, last_sync_at) and ok
    if last_summary is not None:
        ok = user_settings.set(SETTING_TELEGRAM_LAST_SUMMARY, last_summary) and ok
    return ok
