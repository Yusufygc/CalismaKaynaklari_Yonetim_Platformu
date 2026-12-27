"""Telegram mesajlarini kaynak/not/etiket/PDF ogelerine ayristiran saf modul (ag ve DB yok)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from pdfkit.api import parse_identifier
from utils.text_utils import lower_tr

_URL_RE = re.compile(r"https?://[^\s<>]+", re.IGNORECASE)
_HASHTAG_RE = re.compile(r"(?<!\S)#([^\s#.,;:!?()\[\]{}\"'<>]+)[.,;:!?]*")
_TRAILING_PUNCT = ".,;:!?)]}>\"'"
_KNOWN_COMMANDS = {"/start", "/ping", "/yardim", "/help"}
_MAX_NOTE_TITLE = 120


@dataclass(frozen=True)
class TelegramDocument:
    """Telegram mesajina ekli dosya ust verisi."""

    file_id: str
    file_name: str
    mime_type: str = ""
    file_size: int = 0


@dataclass(frozen=True)
class TelegramMessage:
    """Kuyruk kaynagindan gelen normalize edilmis Telegram mesaji."""

    update_id: int
    message_id: int
    chat_id: int
    text: str = ""
    caption: str = ""
    sender_name: str = ""
    document: TelegramDocument | None = None
    reply_to_message_id: int | None = None
    reply_to_text: str = ""
    is_edited: bool = False
    date: int = 0


@dataclass(frozen=True)
class ParsedTelegramItem:
    """Mesajdan cikarilmis, iceri alinmaya hazir oge."""

    kind: str  # "url" | "identifier" | "pdf" | "note" | "reply_note"
    title: str
    url: str | None = None
    identifier: str | None = None
    content: str | None = None
    tag_names: tuple[str, ...] = ()
    file_id: str | None = None
    file_name: str | None = None
    file_size: int = 0
    reply_to_message_id: int | None = None
    reply_to_url: str | None = None


def is_bot_command(text: str) -> str | None:
    """Metin bilinen bir bot komutuysa normalize adini (`/start` vb.), degilse None dondurur."""
    stripped = (text or "").strip()
    if not stripped.startswith("/"):
        return None
    token = stripped.split(None, 1)[0].split("@", 1)[0].lower()
    return token if token in _KNOWN_COMMANDS else None


def is_pdf_document(document: TelegramDocument) -> bool:
    """Dokumanin MIME tipi veya uzantisina gore PDF olup olmadigini denetler."""
    return document.mime_type.lower() == "application/pdf" or document.file_name.lower().endswith(".pdf")


def _strip_trailing_punctuation(url: str) -> str:
    cleaned = url
    while cleaned and cleaned[-1] in _TRAILING_PUNCT:
        if cleaned[-1] == ")" and cleaned.count("(") >= cleaned.count(")"):
            break
        cleaned = cleaned[:-1]
    return cleaned


def _extract_urls(text: str) -> tuple[list[str], str]:
    """Metinden http(s) URL'lerini sirasini koruyarak cikarir; URL'siz kalan metni dondurur."""
    urls: list[str] = []
    seen: set[str] = set()
    parts: list[str] = []
    cursor = 0
    for match in _URL_RE.finditer(text):
        parts.append(text[cursor : match.start()])
        raw = match.group(0)
        url = _strip_trailing_punctuation(raw)
        remainder = raw[len(url) :]
        parts.append(remainder)
        if url and url not in seen:
            urls.append(url)
            seen.add(url)
        cursor = match.end()
    parts.append(text[cursor:])
    return urls, "".join(parts)


def extract_tags_and_note(text: str) -> tuple[tuple[str, ...], str]:
    """URL'leri zaten ayiklanmis metinden `#etiket`'leri cikarir ve temiz notu dondurur."""
    tags: list[str] = []
    seen: set[str] = set()

    def _collect(match: re.Match[str]) -> str:
        name = lower_tr(match.group(1)).strip()
        if name and name not in seen:
            tags.append(name)
            seen.add(name)
        return ""

    without_tags = _HASHTAG_RE.sub(_collect, text or "")
    lines = [" ".join(line.split()) for line in without_tags.splitlines()]
    note = "\n".join(line for line in lines if line).strip()
    return tuple(tags), note


def _note_title(note: str, fallback: str) -> str:
    if not note:
        return fallback
    first_line = note.splitlines()[0].strip()
    return first_line[:_MAX_NOTE_TITLE] or fallback


def _parse_pdf_message(message: TelegramMessage) -> list[ParsedTelegramItem]:
    doc = message.document
    if doc is None or not is_pdf_document(doc):
        return []
    raw_caption = message.caption or message.text or ""
    _urls, without_urls = _extract_urls(raw_caption)
    tags, note = extract_tags_and_note(without_urls)
    fallback_title = Path(doc.file_name or "belge.pdf").stem.strip() or "Belge"
    return [
        ParsedTelegramItem(
            kind="pdf",
            title=_note_title(note, fallback_title),
            content=note or None,
            tag_names=tags,
            file_id=doc.file_id,
            file_name=doc.file_name or "belge.pdf",
            file_size=max(0, int(doc.file_size or 0)),
        )
    ]


def _parse_url_items(urls: list[str], note: str, tags: tuple[str, ...]) -> list[ParsedTelegramItem]:
    items: list[ParsedTelegramItem] = []
    for url in urls:
        parsed = parse_identifier(url)
        if parsed is not None:
            items.append(
                ParsedTelegramItem(
                    kind="identifier",
                    title=url,
                    url=url,
                    identifier=url,
                    content=note or None,
                    tag_names=tags,
                )
            )
        else:
            items.append(
                ParsedTelegramItem(
                    kind="url",
                    title=url,
                    url=url,
                    content=note or None,
                    tag_names=tags,
                )
            )
    return items


def _parse_text_only(message: TelegramMessage, note: str, tags: tuple[str, ...]) -> list[ParsedTelegramItem]:
    if note and parse_identifier(note) is not None:
        return [
            ParsedTelegramItem(
                kind="identifier",
                title=note[:_MAX_NOTE_TITLE],
                identifier=note,
                content=None,
                tag_names=tags,
            )
        ]
    if message.reply_to_message_id is not None and (note or tags):
        reply_urls, _ = _extract_urls(message.reply_to_text or "")
        return [
            ParsedTelegramItem(
                kind="reply_note",
                title=_note_title(note, "Açıklama"),
                content=note or None,
                tag_names=tags,
                reply_to_message_id=message.reply_to_message_id,
                reply_to_url=reply_urls[0] if reply_urls else None,
            )
        ]
    if note:
        return [
            ParsedTelegramItem(
                kind="note",
                title=_note_title(note, "Telegram Notu"),
                content=note,
                tag_names=tags,
            )
        ]
    return []


def parse_telegram_message(message: TelegramMessage) -> list[ParsedTelegramItem]:
    """Telegram mesajini 0 veya daha fazla `ParsedTelegramItem` ogesine donusturur."""
    if message.document is not None:
        return _parse_pdf_message(message)

    raw = (message.text or message.caption or "").strip()
    if not raw or is_bot_command(raw):
        return []

    urls, without_urls = _extract_urls(raw)
    tags, note = extract_tags_and_note(without_urls)
    if urls:
        return _parse_url_items(urls, note, tags)
    return _parse_text_only(message, note, tags)


def _is_plain_unreplied_text(message: TelegramMessage) -> bool:
    if message.document is not None or message.is_edited or message.reply_to_message_id is not None:
        return False
    raw = (message.text or message.caption or "").strip()
    return bool(raw) and is_bot_command(raw) is None


def _is_bare_url_message(message: TelegramMessage) -> bool:
    if not _is_plain_unreplied_text(message):
        return False
    urls, without_urls = _extract_urls((message.text or message.caption or "").strip())
    tags, note = extract_tags_and_note(without_urls)
    return bool(urls) and not note and not tags


def _is_share_comment_message(message: TelegramMessage) -> bool:
    if not _is_plain_unreplied_text(message):
        return False
    urls, without_urls = _extract_urls((message.text or message.caption or "").strip())
    if urls:
        return False
    tags, note = extract_tags_and_note(without_urls)
    if note and parse_identifier(note) is not None:
        return False
    return bool(note or tags)


def _can_coalesce_pair(prev: TelegramMessage, curr: TelegramMessage, max_gap_seconds: int) -> bool:
    if prev.chat_id != curr.chat_id or curr.message_id != prev.message_id + 1:
        return False
    if prev.date <= 0 or curr.date <= 0:
        return False
    gap = curr.date - prev.date
    return 0 <= gap <= max_gap_seconds and _is_bare_url_message(prev) and _is_share_comment_message(curr)


def coalesce_share_sheet_messages(
    messages: list[TelegramMessage],
    max_gap_seconds: int = 5,
) -> list[TelegramMessage]:
    """Mobilden Paylas > Telegram ile arka arkaya giden ciplak URL ve aciklamayi tek mesajda birlestirir."""
    merged: list[TelegramMessage] = []
    idx = 0
    while idx < len(messages):
        current = messages[idx]
        if idx + 1 < len(messages) and _can_coalesce_pair(current, messages[idx + 1], max_gap_seconds):
            comment = messages[idx + 1]
            url_text = (current.text or current.caption or "").strip()
            note_text = (comment.text or comment.caption or "").strip()
            merged.append(
                TelegramMessage(
                    update_id=comment.update_id,
                    message_id=current.message_id,
                    chat_id=current.chat_id,
                    text=f"{url_text}\n{note_text}",
                    sender_name=current.sender_name,
                    date=current.date,
                )
            )
            idx += 2
            continue
        merged.append(current)
        idx += 1
    return merged
