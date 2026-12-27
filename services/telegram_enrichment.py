"""Telegram kaynaklari icin akilli baslik, kart aciklamasi ve Yanitla (Reply) guncelleme yardimcilari."""
from __future__ import annotations

from typing import TYPE_CHECKING

from services.schemas import ResourceCreateSchema, ResourceUpdateSchema
from utils.text_utils import lower_tr

if TYPE_CHECKING:
    from models import Resource
    from services.resource_service import ResourceService
    from services.telegram_sync_service import PreparedTelegramImport

_MAX_TITLE_LEN = 120
_MAX_REPLY_TITLE = 80
_GENERIC_EXACT_TITLES = frozenset(
    {
        "instagram",
        "x",
        "twitter",
        "linkedin",
        "tiktok",
        "facebook",
        "reddit",
        "threads",
        "pinterest",
        "youtube",
    }
)
_GENERIC_PREFIXES = (
    "log in",
    "login",
    "sign in",
    "giris yap",
    "giriş yap",
    "instagram'a giris",
    "instagram'a giriş",
    "just a moment",
    "access denied",
    "page not found",
)


def is_generic_title(title: str | None, url: str | None) -> bool:
    """Basligin bos, ham URL veya giris duvari/platform adi gibi jenerik olup olmadigini denetler."""
    cleaned = (title or "").strip()
    if not cleaned:
        return True
    if url and cleaned == url.strip():
        return True
    lowered = lower_tr(cleaned)
    if lowered in _GENERIC_EXACT_TITLES:
        return True
    return any(lowered.startswith(prefix) for prefix in _GENERIC_PREFIXES)


def card_description(text: str | None, max_len: int = 300) -> str | None:
    """Kart altinda gosterilecek tek satirlik kisa aciklama uretir."""
    normalized = " ".join((text or "").split())
    if not normalized:
        return None
    if len(normalized) <= max_len:
        return normalized
    return normalized[: max_len - 3].rstrip() + "..."


def card_description_for_title(text: str | None, title: str | None, max_len: int = 300) -> str | None:
    """Baslik zaten aciklamanin ilk satiriysa onu tekrar etmeden kalan satirlardan kart ozeti uretir."""
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    if not lines:
        return None
    title_clean = (title or "").strip()
    if title_clean and lines[0] == title_clean:
        return card_description(" ".join(lines[1:]), max_len)
    return card_description(" ".join(lines), max_len)


def note_heading(text: str | None) -> str:
    """Aciklama metninin ilk satirini baslik uzunluguna kirpar."""
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return lines[0][:_MAX_TITLE_LEN] if lines else ""


def choose_url_title(scraped_title: str, user_note: str | None, fallback_url: str) -> str:
    """Anlamli sayfa basligi varsa onu; bos/jenerikse kullanici aciklamasinin ilk satirini secer."""
    scraped = (scraped_title or "").strip()
    if scraped and not is_generic_title(scraped, fallback_url):
        return scraped
    heading = note_heading(user_note)
    if heading:
        return heading
    return scraped or fallback_url


def telegram_base_meta(
    message_id: int,
    chat_id: int,
    user_note: str | None,
    title: str | None = None,
    message_date: int = 0,
) -> dict:
    """Telegram'dan gelen kayitlarin ortak ust veri alanlarini uretir."""
    meta: dict = {
        "source": "telegram",
        "telegram_message_id": message_id,
        "telegram_chat_id": chat_id,
    }
    if message_date > 0:
        meta["telegram_message_date"] = message_date
    desc = card_description_for_title(user_note, title)
    if desc:
        meta["description"] = desc
    return meta


def find_reply_target(
    resources: ResourceService,
    *,
    reply_to_message_id: int | None,
    chat_id: int,
    reply_to_url: str | None,
) -> Resource | None:
    """Yanit verilen Telegram mesajina bagli kaynagi once mesaj kimligi, sonra URL ile bulur."""
    if reply_to_message_id is not None:
        for res in resources.query_resources({}):
            meta = res.extra_metadata or {}
            if meta.get("telegram_message_id") != reply_to_message_id:
                continue
            stored_chat = meta.get("telegram_chat_id")
            if stored_chat is None or stored_chat == chat_id:
                return res
    if reply_to_url:
        return resources.find_by_url(reply_to_url)
    return None


def short_reply_title(title: str) -> str:
    """Bot yanitlarinda gosterilecek kisaltilmis kaynak basligi."""
    text = (title or "").strip()
    return text if len(text) <= _MAX_REPLY_TITLE else text[: _MAX_REPLY_TITLE - 3] + "..."


def command_reply_text(cmd: str) -> str:
    """Bilinen Telegram bot komutlari icin kisa yardim metni."""
    if cmd == "/ping":
        return "Aktifim. Link, not, #etiket, DOI/arXiv veya PDF gonderebilirsin."
    return (
        "Kaynak Yonetim Platformu botu hazir.\n"
        "- Link + kisa not + #etiket\n"
        "- Mevcut bir link mesajina Yanitla ile aciklama/#etiket ekleyebilirsin\n"
        "- DOI / arXiv / ISBN / PMID\n"
        "- PDF dosyasi (en fazla 20 MB)\n"
        "- Duz metin notu"
    )


def _merge_content(existing: str | None, note: str | None) -> str | None:
    new_text = (note or "").strip()
    if not new_text:
        return existing
    old_text = (existing or "").strip()
    if not old_text:
        return new_text
    if new_text in old_text:
        return old_text
    return f"{old_text}\n\n{new_text}"


def _merge_tags(existing_tags: list, new_tags: tuple[str, ...]) -> list[str] | None:
    if not new_tags:
        return None
    existing_names = [t.name for t in existing_tags]
    existing_set = {lower_tr(name) for name in existing_names}
    additions = [name for name in new_tags if lower_tr(name) not in existing_set]
    if not additions:
        return None
    return [*existing_names, *additions]


def _apply_note_changes(target: Resource, note: str, changes: dict) -> None:
    changes["content"] = _merge_content(target.content, note)
    meta = dict(target.extra_metadata or {})
    if is_generic_title(target.title, target.url):
        heading = note_heading(note)
        if heading:
            changes["title"] = heading
    effective_title = changes.get("title") or target.title
    desc = card_description_for_title(note, effective_title)
    if desc:
        meta["description"] = desc
    elif meta.get("description") == effective_title:
        meta.pop("description", None)
    changes["extra_metadata"] = meta


def find_existing_telegram_entry(
    resources: ResourceService,
    *,
    url: str | None,
    is_edited: bool,
    message_id: int,
    chat_id: int,
) -> Resource | None:
    """URL veya (duzenlenen mesajda) mesaj kimligi ile mevcut kaynagi bulur."""
    existing = resources.find_by_url(url) if url else None
    if existing is None and is_edited:
        return find_reply_target(
            resources,
            reply_to_message_id=message_id,
            chat_id=chat_id,
            reply_to_url=url,
        )
    return existing


def _matches_recent_bare_link(
    res: Resource,
    target_msg_id: int,
    chat_id: int,
    message_date: int,
    max_gap_seconds: int,
) -> bool:
    meta = res.extra_metadata or {}
    if meta.get("telegram_message_id") != target_msg_id or meta.get("telegram_chat_id") != chat_id:
        return False
    prev_date = int(meta.get("telegram_message_date") or 0)
    return bool(res.url) and not (res.content or "").strip() and 0 <= message_date - prev_date <= max_gap_seconds


def find_recent_bare_link_target(
    resources: ResourceService,
    *,
    message_id: int,
    chat_id: int,
    message_date: int,
    max_gap_seconds: int = 5,
) -> Resource | None:
    """Polling araya girerse hemen onceki ciplak URL kaydini (id N-1, 0..5 sn) bulur."""
    if message_date <= 0:
        return None
    for res in resources.query_resources({}):
        if _matches_recent_bare_link(res, message_id - 1, chat_id, message_date, max_gap_seconds):
            return res
    return None


def _try_update_existing(
    resources: ResourceService,
    existing: Resource,
    item: PreparedTelegramImport,
) -> tuple[int | None, str, str]:
    if item.user_note or item.tag_names:
        updated = apply_reply_update(resources, existing, note=item.user_note, tag_names=item.tag_names)
        return updated.id, "updated", updated.title
    return None, "duplicate", existing.title


def apply_telegram_entry_item(
    item: PreparedTelegramImport,
    resources: ResourceService,
    inbox_status,
) -> tuple[int | None, str, str]:
    """URL/not/kimlik ogelerini kopya ve Share Sheet kontrolu ile kaydeder veya gunceller."""
    existing = find_existing_telegram_entry(
        resources, url=item.url, is_edited=item.is_edited, message_id=item.message_id, chat_id=item.chat_id
    )
    if existing is not None:
        return _try_update_existing(resources, existing, item)
    if item.kind == "note" and not item.url and item.message_date > 0:
        recent = find_recent_bare_link_target(
            resources, message_id=item.message_id, chat_id=item.chat_id, message_date=item.message_date
        )
        if recent is not None:
            return _try_update_existing(resources, recent, item)
    resource = resources.add_new_resource(
        ResourceCreateSchema(
            title=item.title,
            url=item.url,
            status=inbox_status,
            priority=2,
            content=item.content,
            tag_names=list(item.tag_names),
            extra_metadata=item.extra_metadata,
        )
    )
    return resource.id, "added", resource.title


def apply_reply_update(
    resources: ResourceService,
    target: Resource,
    *,
    note: str | None,
    tag_names: tuple[str, ...],
) -> Resource:
    """Mevcut kaynaga yanit aciklamasini, kart ozetini, etiketlerini ve (jenerikse) basligini uygular."""
    changes: dict = {}
    if note:
        _apply_note_changes(target, note, changes)
    merged_tags = _merge_tags(target.tags or [], tag_names)
    if merged_tags is not None:
        changes["tag_names"] = merged_tags
    if not changes:
        return target
    return resources.update_resource(target.id, ResourceUpdateSchema(**changes))
