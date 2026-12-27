"""Iki asamali Telegram senkronizasyon servisi.

1) `fetch_telegram_batch`: ag ve PDF hazirligi (arka plan thread'inde guvenle calisir, DB'ye dokunmaz).
2) `apply_telegram_batch`: SQLite yazimi ve ayar guncellemesi (ana thread veya headless CLI).
3) `finalize_telegram_batch`: Telegram offset onayi ve kullaniciya durum yanitlari (best-effort)."""
from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

from core.constants.telegram import (
    TELEGRAM_MAX_PDF_BYTES,
    TelegramConfig,
    load_telegram_config,
    save_telegram_sync_state,
)
from core.exceptions import TelegramError
from core.logger import log
from models import ResourceStatus
from pdfkit.app.documents import DocumentService
from pdfkit.app.importing import prepare_pdf
from pdfkit.domain.errors import NotAPdfError
from pdfkit.domain.models import PreparedPdf
from pdfkit.infra.file_store import FileStore
from services.identifier_resolver import IdentifierResolver
from services.resource_service import ResourceService
from services.schemas import ResourceCreateSchema
from services.scraper_service import ScraperService
from services.telegram_enrichment import (
    apply_reply_update,
    apply_telegram_entry_item,
    choose_url_title,
    command_reply_text as _command_reply,
    find_reply_target,
    short_reply_title as _short_title,
    telegram_base_meta,
)
from services.telegram_parser import (
    ParsedTelegramItem,
    TelegramMessage,
    coalesce_share_sheet_messages,
    is_bot_command,
    parse_telegram_message,
)
from services.telegram_source import TelegramBotApiSource, TelegramQueueSource, mask_bot_token

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from core.user_settings import UserSettings


@dataclass(frozen=True)
class TelegramReply:
    chat_id: int
    message_id: int
    text: str


@dataclass(frozen=True)
class PreparedTelegramImport:
    kind: str  # "url" | "identifier" | "pdf" | "note" | "reply_note"
    message_id: int
    chat_id: int
    title: str
    url: str | None = None
    content: str | None = None
    tag_names: tuple[str, ...] = ()
    extra_metadata: dict = field(default_factory=dict)
    prepared_pdf: PreparedPdf | None = None
    reply_to_message_id: int | None = None
    reply_to_url: str | None = None
    user_note: str | None = None
    is_edited: bool = False
    message_date: int = 0


@dataclass
class TelegramFetchBatch:
    items: list[PreparedTelegramImport] = field(default_factory=list)
    replies: list[TelegramReply] = field(default_factory=list)
    max_update_id: int = 0
    ignored_count: int = 0


@dataclass
class TelegramApplyReport:
    added_resource_ids: list[int] = field(default_factory=list)
    updated_resource_ids: list[int] = field(default_factory=list)
    added_pdf_document_ids: list[int] = field(default_factory=list)
    duplicate_count: int = 0
    failed_count: int = 0
    replies: list[TelegramReply] = field(default_factory=list)
    max_update_id: int = 0

    def summary_text(self) -> str:
        added = len(self.added_resource_ids)
        updated = len(self.updated_resource_ids)
        if not (added or updated or self.duplicate_count or self.failed_count):
            return "Yeni oge yok."
        parts: list[str] = []
        if added:
            parts.append(f"{added} eklendi")
        if updated:
            parts.append(f"{updated} güncellendi")
        if self.duplicate_count:
            parts.append(f"{self.duplicate_count} zaten vardi")
        if self.failed_count:
            parts.append(f"{self.failed_count} basarisiz")
        return ", ".join(parts) + "."


def _safe_scrape(scraper: ScraperService, url: str) -> dict:
    try:
        return scraper.extract_metadata(url) or {}
    except Exception:
        log.warning("Telegram URL metadata cekilemedi: %s", url)
        return {}


def _prepare_url_item(item: ParsedTelegramItem, msg: TelegramMessage, scraper: ScraperService) -> PreparedTelegramImport:
    meta = _safe_scrape(scraper, item.url or "")
    scraped_title = str(meta.get("og_title") or "").strip()
    title = choose_url_title(scraped_title, item.content, item.url or item.title)
    content = item.content or (str(meta.get("og_description") or "").strip() or None)
    extra = {**meta, **telegram_base_meta(msg.message_id, msg.chat_id, content, title, msg.date)}
    return PreparedTelegramImport(
        kind="url",
        message_id=msg.message_id,
        chat_id=msg.chat_id,
        title=title,
        url=item.url,
        content=content,
        tag_names=item.tag_names,
        extra_metadata=extra,
        user_note=item.content,
        is_edited=msg.is_edited,
        message_date=msg.date,
    )


def _identifier_fallback(item: ParsedTelegramItem, msg: TelegramMessage, scraper: ScraperService) -> PreparedTelegramImport:
    if item.url:
        return _prepare_url_item(item, msg, scraper)
    fallback_note = item.content or item.identifier
    return PreparedTelegramImport(
        kind="note",
        message_id=msg.message_id,
        chat_id=msg.chat_id,
        title=item.title,
        content=fallback_note,
        tag_names=item.tag_names,
        extra_metadata=telegram_base_meta(msg.message_id, msg.chat_id, fallback_note, item.title, msg.date),
        user_note=fallback_note,
        is_edited=msg.is_edited,
        message_date=msg.date,
    )


def _prepare_identifier_item(
    item: ParsedTelegramItem,
    msg: TelegramMessage,
    scraper: ScraperService,
    resolver: IdentifierResolver,
) -> PreparedTelegramImport:
    paper = None
    try:
        paper = resolver.resolve(item.identifier or "")
    except Exception:
        log.warning("Telegram kimlik cozumlenemedi: %s", item.identifier)
    if paper is None:
        return _identifier_fallback(item, msg, scraper)
    content = item.content or paper.abstract
    title = (paper.title or "").strip() or item.title
    extra = {**paper.to_metadata(), **telegram_base_meta(msg.message_id, msg.chat_id, content, title, msg.date)}
    return PreparedTelegramImport(
        kind="identifier",
        message_id=msg.message_id,
        chat_id=msg.chat_id,
        title=title,
        url=paper.url or item.url,
        content=content,
        tag_names=item.tag_names,
        extra_metadata=extra,
        user_note=item.content,
        is_edited=msg.is_edited,
        message_date=msg.date,
    )


def _prepare_pdf_item(
    item: ParsedTelegramItem,
    msg: TelegramMessage,
    source: TelegramQueueSource,
    pdf_store: FileStore,
) -> PreparedTelegramImport | TelegramReply:
    if item.file_size > TELEGRAM_MAX_PDF_BYTES:
        return TelegramReply(msg.chat_id, msg.message_id, "⚠️ PDF 20 MB sinirini asiyor, eklenmedi.")
    temp_path: Path | None = None
    try:
        temp_path = source.download_file(item.file_id or "", pdf_store.temp_dir, TELEGRAM_MAX_PDF_BYTES)
        prepared = prepare_pdf(temp_path, pdf_store, original_filename=item.file_name)
    except NotAPdfError:
        return TelegramReply(msg.chat_id, msg.message_id, "⚠️ Dosya gecerli bir PDF degil veya sifreli.")
    except (TelegramError, OSError) as exc:
        log.warning("Telegram PDF hazirlanamadi: %s", exc)
        return TelegramReply(msg.chat_id, msg.message_id, "⚠️ PDF indirilemedi veya kaydedilemedi.")
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
    title = item.title if item.content else (prepared.inspection.title or item.title)
    extra: dict = {
        **telegram_base_meta(msg.message_id, msg.chat_id, item.content, title, msg.date),
        "original_filename": prepared.original_filename,
    }
    if prepared.inspection.doi:
        extra["doi"] = prepared.inspection.doi
    if prepared.inspection.author:
        extra["authors"] = [prepared.inspection.author]
    return PreparedTelegramImport(
        kind="pdf",
        message_id=msg.message_id,
        chat_id=msg.chat_id,
        title=title,
        content=item.content,
        tag_names=item.tag_names,
        extra_metadata=extra,
        prepared_pdf=prepared,
    )


def _prepare_item(
    item: ParsedTelegramItem,
    msg: TelegramMessage,
    source: TelegramQueueSource,
    deps: tuple[FileStore, ScraperService, IdentifierResolver],
) -> PreparedTelegramImport | TelegramReply:
    pdf_store, scraper, resolver = deps
    if item.kind == "pdf":
        return _prepare_pdf_item(item, msg, source, pdf_store)
    if item.kind == "identifier":
        return _prepare_identifier_item(item, msg, scraper, resolver)
    if item.kind == "url":
        return _prepare_url_item(item, msg, scraper)
    if item.kind == "reply_note":
        return PreparedTelegramImport(
            kind="reply_note",
            message_id=msg.message_id,
            chat_id=msg.chat_id,
            title=item.title,
            content=item.content,
            tag_names=item.tag_names,
            extra_metadata=telegram_base_meta(msg.message_id, msg.chat_id, item.content, item.title, msg.date),
            reply_to_message_id=item.reply_to_message_id,
            reply_to_url=item.reply_to_url,
            user_note=item.content,
            is_edited=msg.is_edited,
            message_date=msg.date,
        )
    return PreparedTelegramImport(
        kind="note",
        message_id=msg.message_id,
        chat_id=msg.chat_id,
        title=item.title,
        content=item.content,
        tag_names=item.tag_names,
        extra_metadata=telegram_base_meta(msg.message_id, msg.chat_id, item.content, item.title, msg.date),
        user_note=item.content,
        is_edited=msg.is_edited,
        message_date=msg.date,
    )


def _process_single_message(
    msg: TelegramMessage,
    batch: TelegramFetchBatch,
    source: TelegramQueueSource,
    deps: tuple[FileStore, ScraperService, IdentifierResolver],
) -> None:
    cmd = is_bot_command(msg.text or msg.caption)
    if cmd is not None:
        batch.replies.append(TelegramReply(msg.chat_id, msg.message_id, _command_reply(cmd)))
        return
    parsed = parse_telegram_message(msg)
    if not parsed:
        if msg.document is not None:
            batch.replies.append(TelegramReply(msg.chat_id, msg.message_id, "⚠️ Su an yalnizca PDF dosyalari destekleniyor."))
        return
    for item in parsed:
        outcome = _prepare_item(item, msg, source, deps)
        if isinstance(outcome, TelegramReply):
            batch.replies.append(outcome)
        else:
            batch.items.append(outcome)


def fetch_telegram_batch(
    source: TelegramQueueSource,
    config: TelegramConfig,
    pdf_store: FileStore,
    *,
    scraper: ScraperService | None = None,
    resolver: IdentifierResolver | None = None,
) -> TelegramFetchBatch:
    """Bekleyen mesajlari ceker, filtreler ve DB'ye dokunmadan iceri almaya hazirlar."""
    offset = config.last_update_id + 1 if config.last_update_id > 0 else 0
    messages = source.fetch_pending(offset)
    batch = TelegramFetchBatch()
    deps = (pdf_store, scraper or ScraperService(), resolver or IdentifierResolver())
    authorized: list[TelegramMessage] = []
    for msg in messages:
        batch.max_update_id = max(batch.max_update_id, msg.update_id)
        if config.chat_id is not None and msg.chat_id != config.chat_id:
            batch.ignored_count += 1
            log.warning("Yetkisiz Telegram chat_id yok sayildi: %s", msg.chat_id)
            continue
        authorized.append(msg)
    for msg in coalesce_share_sheet_messages(authorized):
        _process_single_message(msg, batch, source, deps)
    return batch


def _apply_pdf_item(
    item: PreparedTelegramImport,
    resources: ResourceService,
    documents: DocumentService,
    pdf_store: FileStore,
) -> tuple[int | None, int | None, str]:
    prepared = item.prepared_pdf
    if prepared is None:
        return None, None, "failed"
    existing = documents.find_by_sha(prepared.stored.sha256)
    if existing is not None and documents.resources_with_document(existing.id):
        return None, None, "duplicate"
    file_url = pdf_store.absolute(prepared.stored.rel_path).as_uri()
    resource = resources.add_new_resource(
        ResourceCreateSchema(
            title=item.title,
            url=file_url,
            status=ResourceStatus.INBOX,
            priority=2,
            content=item.content,
            tag_names=list(item.tag_names),
            extra_metadata=item.extra_metadata,
        )
    )
    doc = documents.register(prepared, resource.id, source="telegram")
    return resource.id, doc.id, "added"


def _apply_reply_note_item(item: PreparedTelegramImport, resources: ResourceService) -> tuple[int | None, str, str]:
    target = find_reply_target(
        resources,
        reply_to_message_id=item.reply_to_message_id,
        chat_id=item.chat_id,
        reply_to_url=item.reply_to_url,
    )
    if target is not None:
        updated = apply_reply_update(resources, target, note=item.content, tag_names=item.tag_names)
        return updated.id, "updated", updated.title
    if not item.content:
        return None, "skipped", item.title
    return apply_telegram_entry_item(item, resources, ResourceStatus.INBOX)


def _apply_single_item(
    item: PreparedTelegramImport,
    resources: ResourceService,
    documents: DocumentService,
    pdf_store: FileStore,
) -> tuple[int | None, int | None, str, str]:
    if item.kind == "pdf":
        res_id, doc_id, status = _apply_pdf_item(item, resources, documents, pdf_store)
        return res_id, doc_id, status, item.title
    if item.kind == "reply_note":
        res_id, status, title = _apply_reply_note_item(item, resources)
        return res_id, None, status, title
    res_id, status, title = apply_telegram_entry_item(item, resources, ResourceStatus.INBOX)
    return res_id, None, status, title


def _record_item_outcome(
    report: TelegramApplyReport,
    item: PreparedTelegramImport,
    outcome: tuple[int | None, int | None, str, str],
    on_resource_added: Callable[[int], None] | None,
) -> None:
    res_id, doc_id, status, title = outcome
    if doc_id is not None:
        report.added_pdf_document_ids.append(doc_id)
    if status == "duplicate":
        report.duplicate_count += 1
        report.replies.append(TelegramReply(item.chat_id, item.message_id, f"⚠️ Zaten kutuphanede: {_short_title(title)}"))
    elif status == "updated" and res_id is not None:
        report.updated_resource_ids.append(res_id)
        report.replies.append(TelegramReply(item.chat_id, item.message_id, f"📝 Açıklama eklendi: {_short_title(title)}"))
    elif status == "added" and res_id is not None:
        report.added_resource_ids.append(res_id)
        report.replies.append(TelegramReply(item.chat_id, item.message_id, f"✅ Gelen Kutusuna eklendi: {_short_title(title)}"))
        if on_resource_added is not None:
            on_resource_added(res_id)


def apply_telegram_batch(
    session: Session,
    batch: TelegramFetchBatch,
    pdf_store: FileStore,
    user_settings: UserSettings,
    *,
    on_resource_added: Callable[[int], None] | None = None,
) -> TelegramApplyReport:
    """Hazirlanan Telegram ogelerini SQLite'a yazar ve `offset`/ozet durumunu kaydeder."""
    resources = ResourceService(session)
    documents = DocumentService(session, pdf_store)
    report = TelegramApplyReport(replies=list(batch.replies), max_update_id=batch.max_update_id)
    for item in batch.items:
        try:
            outcome = _apply_single_item(item, resources, documents, pdf_store)
        except Exception:
            session.rollback()
            report.failed_count += 1
            log.exception("Telegram ogesi kaydedilemedi: msg=%d kind=%s", item.message_id, item.kind)
            report.replies.append(TelegramReply(item.chat_id, item.message_id, f"⚠️ Eklenemedi: {_short_title(item.title)}"))
            continue
        _record_item_outcome(report, item, outcome, on_resource_added)
    save_telegram_sync_state(
        user_settings,
        last_update_id=batch.max_update_id if batch.max_update_id > 0 else None,
        last_sync_at=datetime.now(timezone.utc).isoformat(),
        last_summary=report.summary_text(),
    )
    return report


def finalize_telegram_batch(source: TelegramQueueSource, report: TelegramApplyReport) -> None:
    """Islem DB'ye yazildiktan sonra Telegram offset'ini onaylar ve yanitlari yollar."""
    if report.max_update_id > 0:
        try:
            source.acknowledge(report.max_update_id)
        except TelegramError as exc:
            log.warning("Telegram offset onaylanamadi: %s", exc)
    for reply in report.replies:
        source.send_reply(reply.chat_id, reply.text, reply_to=reply.message_id)


def _fetch_with_retries(
    source: TelegramQueueSource,
    config: TelegramConfig,
    pdf_store: FileStore,
    retries: int,
    retry_delay: float,
) -> TelegramFetchBatch:
    last_error: TelegramError | None = None
    for attempt in range(max(0, retries) + 1):
        try:
            return fetch_telegram_batch(source, config, pdf_store)
        except TelegramError as exc:
            last_error = exc
            log.warning("Telegram senkronizasyon denemesi %d basarisiz: %s", attempt + 1, mask_bot_token(str(exc), config.bot_token))
            if attempt < retries and retry_delay > 0:
                time.sleep(retry_delay)
    raise last_error or TelegramError("Telegram senkronizasyonu basarisiz.")


def run_headless_telegram_sync(
    session: Session,
    user_settings: UserSettings,
    pdf_dir: Path,
    *,
    source: TelegramQueueSource | None = None,
    retries: int = 2,
) -> TelegramApplyReport | None:
    """GUI olmadan (Task Scheduler `--telegram-sync`) tek seferlik senkronizasyon calistirir."""
    config = load_telegram_config(user_settings)
    if not config.enabled or not config.configured:
        return None
    active_source = source or TelegramBotApiSource(config.bot_token)
    pdf_store = FileStore(pdf_dir)
    delay = 0.0 if source is not None else 5.0
    batch = _fetch_with_retries(active_source, config, pdf_store, retries, delay)
    report = apply_telegram_batch(session, batch, pdf_store, user_settings)
    finalize_telegram_batch(active_source, report)
    return report
