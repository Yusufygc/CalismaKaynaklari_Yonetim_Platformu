"""Telegram kuyruk portu (`Protocol`) ve host'suz Bot API adaptoru.

Ileride cPanel PHP webhook relay eklenirse `TelegramQueueSource` arayuzunu uygulayan ikinci bir adaptor
yazilip senkronizasyon servisine dogrudan verilebilir."""
from __future__ import annotations

import uuid
from pathlib import Path, PurePosixPath
from typing import Protocol

import requests

from core.exceptions import TelegramError
from core.logger import log
from services.telegram_parser import TelegramDocument, TelegramMessage

_API_BASE = "https://api.telegram.org"
_CHUNK_BYTES = 64 * 1024


def mask_bot_token(text: str, token: str) -> str:
    """Log veya hata mesajlarinda bot token'inin acikta kalmasini onler."""
    cleaned = str(text or "")
    secret = (token or "").strip()
    return cleaned.replace(secret, "***") if secret else cleaned


class TelegramQueueSource(Protocol):
    """Telegram veya gelecekteki cPanel relay kuyrugunun ortak sozlesmesi."""

    def fetch_pending(self, offset: int) -> list[TelegramMessage]:
        """`offset` ve sonrasindaki bekleyen mesajlari getirir."""

    def acknowledge(self, last_update_id: int) -> None:
        """`last_update_id`'ye kadar islenen mesajlari kuyruktan onaylar."""

    def download_file(self, file_id: str, dest_dir: Path, max_bytes: int) -> Path:
        """Telegram dosya kimligini `dest_dir` altina gecici PDF olarak indirir."""

    def send_reply(self, chat_id: int, text: str, reply_to: int | None = None) -> None:
        """Kullaniciya kisa durum yaniti gonderir (best-effort)."""

    def verify_bot(self) -> dict:
        """Bot kimligini dogrular ve `{id, username, first_name}` doner."""


def _is_safe_remote_path(file_path: str) -> bool:
    if not file_path or file_path.startswith("/") or "\\" in file_path:
        return False
    return ".." not in PurePosixPath(file_path).parts


def _sender_name(msg: dict) -> str:
    sender = msg.get("from") or {}
    first = str(sender.get("first_name") or "").strip()
    last = str(sender.get("last_name") or "").strip()
    full = f"{first} {last}".strip()
    return full or str(sender.get("username") or "").strip()


def _parse_document(doc_raw: object) -> TelegramDocument | None:
    if not isinstance(doc_raw, dict) or not doc_raw.get("file_id"):
        return None
    return TelegramDocument(
        file_id=str(doc_raw["file_id"]),
        file_name=str(doc_raw.get("file_name") or "belge.pdf"),
        mime_type=str(doc_raw.get("mime_type") or ""),
        file_size=int(doc_raw.get("file_size") or 0),
    )


def _parse_reply_info(msg: dict) -> tuple[int | None, str]:
    replied = msg.get("reply_to_message")
    if not isinstance(replied, dict):
        return None, ""
    replied_id = replied.get("message_id")
    reply_text = str(replied.get("text") or replied.get("caption") or "")
    return (replied_id if isinstance(replied_id, int) else None), reply_text


def _extract_raw_message(update: dict) -> tuple[dict | None, bool]:
    msg = update.get("message")
    if isinstance(msg, dict):
        return msg, False
    edited = update.get("edited_message")
    if isinstance(edited, dict):
        return edited, True
    return None, False


def _parse_update(update: dict) -> TelegramMessage | None:
    update_id = update.get("update_id")
    msg, is_edited = _extract_raw_message(update)
    if not isinstance(update_id, int) or msg is None:
        return None
    chat_id = (msg.get("chat") or {}).get("id")
    message_id = msg.get("message_id")
    if not isinstance(chat_id, int) or not isinstance(message_id, int):
        return None
    reply_id, reply_text = _parse_reply_info(msg)
    return TelegramMessage(
        update_id=update_id,
        message_id=message_id,
        chat_id=chat_id,
        text=str(msg.get("text") or ""),
        caption=str(msg.get("caption") or ""),
        sender_name=_sender_name(msg),
        document=_parse_document(msg.get("document")),
        reply_to_message_id=reply_id,
        reply_to_text=reply_text,
        is_edited=is_edited,
        date=int(msg.get("date") or 0),
    )


class TelegramBotApiSource:
    """Dogrudan Telegram Bot API uzerinden calisan host'suz kuyruk adaptoru."""

    def __init__(
        self,
        token: str,
        *,
        session: requests.Session | None = None,
        timeout: int = 15,
    ) -> None:
        cleaned = (token or "").strip()
        if not cleaned:
            raise TelegramError("Telegram bot token'i bos olamaz.")
        self._token = cleaned
        self._session = session or requests.Session()
        self._timeout = timeout

    def _call(self, method: str, payload: dict | None = None) -> object:
        url = f"{_API_BASE}/bot{self._token}/{method}"
        try:
            response = self._session.post(url, json=payload or {}, timeout=self._timeout)
            response.raise_for_status()
            body = response.json()
        except (requests.RequestException, ValueError) as exc:
            raise TelegramError(f"Telegram API hatasi ({method}): {mask_bot_token(str(exc), self._token)}") from exc
        if not isinstance(body, dict) or not body.get("ok"):
            desc = body.get("description", "bilinmeyen hata") if isinstance(body, dict) else "gecersiz yanit"
            raise TelegramError(f"Telegram API reddedildi ({method}): {mask_bot_token(str(desc), self._token)}")
        return body.get("result")

    def verify_bot(self) -> dict:
        result = self._call("getMe")
        if not isinstance(result, dict):
            raise TelegramError("Telegram bot bilgisi alinamadi.")
        return {
            "id": result.get("id"),
            "username": str(result.get("username") or ""),
            "first_name": str(result.get("first_name") or ""),
        }

    def fetch_pending(self, offset: int) -> list[TelegramMessage]:
        payload: dict[str, object] = {"timeout": 0, "allowed_updates": ["message", "edited_message"]}
        if offset > 0:
            payload["offset"] = offset
        result = self._call("getUpdates", payload)
        if not isinstance(result, list):
            return []
        parsed = [_parse_update(item) for item in result if isinstance(item, dict)]
        return [item for item in parsed if item is not None]

    def detect_latest_chat(self) -> tuple[int, str] | None:
        """Son gelen mesajin `(chat_id, gonderen_adi)` bilgisini dondurur (offset ilerletmez)."""
        messages = self.fetch_pending(0)
        if not messages:
            return None
        latest = messages[-1]
        return latest.chat_id, latest.sender_name

    def acknowledge(self, last_update_id: int) -> None:
        if last_update_id <= 0:
            return
        self._call("getUpdates", {"offset": last_update_id + 1, "limit": 1, "timeout": 0})

    def _stream_to_file(self, url: str, target: Path, max_bytes: int) -> None:
        downloaded = 0
        try:
            with self._session.get(url, stream=True, timeout=max(self._timeout, 30)) as response:
                response.raise_for_status()
                with target.open("wb") as handle:
                    for chunk in response.iter_content(chunk_size=_CHUNK_BYTES):
                        if not chunk:
                            continue
                        downloaded += len(chunk)
                        if downloaded > max_bytes:
                            raise TelegramError(f"PDF boyut siniri asildi ({max_bytes // (1024 * 1024)} MB).")
                        handle.write(chunk)
        except TelegramError:
            target.unlink(missing_ok=True)
            raise
        except (requests.RequestException, OSError) as exc:
            target.unlink(missing_ok=True)
            raise TelegramError(f"Telegram dosyasi indirilemedi: {mask_bot_token(str(exc), self._token)}") from exc

    def download_file(self, file_id: str, dest_dir: Path, max_bytes: int) -> Path:
        meta = self._call("getFile", {"file_id": file_id})
        if not isinstance(meta, dict):
            raise TelegramError("Telegram dosya bilgisi alinamadi.")
        remote_path = str(meta.get("file_path") or "")
        file_size = int(meta.get("file_size") or 0)
        if not _is_safe_remote_path(remote_path):
            raise TelegramError("Gecersiz Telegram dosya yolu reddedildi.")
        if file_size > max_bytes:
            raise TelegramError(f"PDF boyut siniri asildi ({max_bytes // (1024 * 1024)} MB).")
        dest_dir.mkdir(parents=True, exist_ok=True)
        target = dest_dir / f"tg_{uuid.uuid4().hex[:12]}.pdf"
        file_url = f"{_API_BASE}/file/bot{self._token}/{remote_path}"
        self._stream_to_file(file_url, target, max_bytes)
        return target

    def send_reply(self, chat_id: int, text: str, reply_to: int | None = None) -> None:
        payload: dict[str, object] = {"chat_id": chat_id, "text": text[:4000]}
        if reply_to is not None:
            payload["reply_to_message_id"] = reply_to
        try:
            self._call("sendMessage", payload)
        except TelegramError as exc:
            log.warning("Telegram yaniti gonderilemedi: %s", mask_bot_token(str(exc), self._token))
