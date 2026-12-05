"""LinkedIn'de kaydedilen gonderileri kaynaga donusturur (tarayicidan bagimsiz is mantigi).

Kaynagin adresi gonderinin paylastigi ilk dis baglantidir; yoksa gonderinin kendisi.
Ayni adres kutuphanede zaten varsa yeni kaynak acilmaz, mevcut kayda yalnizca LinkedIn
bilgisi ve `linkedin` etiketi eklenir (baslik, not, icerik korunur).
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Callable

from sqlalchemy.orm import Session

from core.logger import log
from models import Resource, ResourceStatus
from repositories.resource_repo import ResourceRepository
from services.ports import ResourceStore
from services.resource_service import ResourceService, is_valid_web_url
from services.schemas import ResourceCreateSchema, ResourceUpdateSchema
from utils.linkedin_utils import extract_activity_urn, external_links, post_url, urls_in_text

LINKEDIN_TAG = "linkedin"
METADATA_KEY = "linkedin"
SYNC_LIMIT = 300
_TITLE_MAX = 120
_FALLBACK_TITLE = "LinkedIn gönderisi"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _text(value) -> str:
    return str(value).strip() if value else ""


@dataclass(frozen=True)
class SavedPost:
    """Kaydedilenler sayfasindan okunmus tek gonderi (ham, cozulmus baglantilarla)."""

    urn: str
    author: str = ""
    author_url: str = ""
    text: str = ""
    reshare_note: str = ""
    links: tuple[str, ...] = ()
    preview_title: str = ""

    @classmethod
    def from_dict(cls, data: dict, include_text_links: bool = True) -> "SavedPost | None":
        """Sayfadan gelen sozluk; gecerli aktivite URN'si yoksa None, bilinmeyen anahtarlar yok sayilir.

        `include_text_links=False`: `links` zaten metindeki adresleri iceriyor ve cozuldu; metinden yeniden
        eklenirse cozulmemis `lnkd.in` adresleri geri gelir.
        """
        urn = extract_activity_urn(_text(data.get("urn")))
        if urn is None:
            return None
        text = _text(data.get("text"))
        return cls(
            urn=urn,
            author=_text(data.get("author")),
            author_url=_text(data.get("author_url")),
            text=text,
            reshare_note=_text(data.get("reshare_note")),
            links=_merge_links(data.get("links"), text if include_text_links else ""),
            preview_title=_text(data.get("preview_title")),
        )


def _merge_links(anchors, text: str) -> tuple[str, ...]:
    """Sayfadaki <a> baglantilari + metne duz yazilmis adresler; ayni adres bir kez, sira korunur."""
    links = [_text(link) for link in (anchors or []) if _text(link)] + urls_in_text(text)
    return tuple(dict.fromkeys(links))


class ImportOutcome(Enum):
    ADDED = "added"
    MERGED = "merged"
    SKIPPED = "skipped"
    ERROR = "error"


def compose_text(post: SavedPost) -> str:
    note, text = post.reshare_note.strip(), post.text.strip()
    return f"{note}\n\n{text}" if note and text else (note or text)


def build_title(post: SavedPost) -> str:
    """Onizleme basligi -> metnin ilk satiri -> 'LinkedIn gonderisi — yazar' -> 'LinkedIn gonderisi'."""
    if post.preview_title:
        return post.preview_title[:_TITLE_MAX]
    first_line = next((line.strip() for line in compose_text(post).splitlines() if line.strip()), "")
    if first_line:
        return first_line[:_TITLE_MAX]
    if post.author:
        return f"{_FALLBACK_TITLE} — {post.author}"[:_TITLE_MAX]
    return _FALLBACK_TITLE


def sync_should_stop(
    batch_urns: list[str], known: set[str], full_scan_done: bool, processed: int, limit: int = SYNC_LIMIT
) -> bool:
    """Tek senkron sinirina ulasildiysa ya da gecmis taramasi bitmisken bilinen bir gonderiye gelindiyse dur."""
    if processed >= limit:
        return True
    return full_scan_done and any(urn in known for urn in batch_urns)


class LinkedInImportService:
    def __init__(
        self, session: Session, clock: Callable[[], datetime] = _utc_now, *, repo: ResourceStore | None = None
    ) -> None:
        self._resources = ResourceService(session)
        self._repo = repo if repo is not None else ResourceRepository(session)
        self._clock = clock

    def known_urns(self) -> set[str]:
        return self._repo.linkedin_urns()

    @staticmethod
    def is_post_only(resource: Resource) -> bool:
        """Kaynagin adresi gonderinin kendisi mi (giris gerektirir; metadata cekimi sonuc vermez)."""
        meta = (resource.extra_metadata or {}).get(METADATA_KEY) or {}
        return bool(meta.get("post_url")) and resource.url == meta["post_url"]

    def import_post(self, post: SavedPost) -> tuple[ImportOutcome, Resource | None]:
        if self._repo.has_linkedin_urn(post.urn):
            return ImportOutcome.SKIPPED, None
        # Gecersiz adres (ornegin noktasiz host) kaydi dusurmesin: sonraki gecerli baglantiya, yoksa gonderiye dus.
        links = [link for link in external_links(list(post.links)) if is_valid_web_url(link)]
        url = links[0] if links else post_url(post.urn)
        metadata = self._metadata(post, links[1:])

        existing = self._resources.find_by_url(url)
        if existing is not None:
            if (existing.extra_metadata or {}).get(METADATA_KEY):
                return ImportOutcome.SKIPPED, existing
            tag_names = [tag.name for tag in existing.tags]
            merged = self._resources.update_resource(
                existing.id,
                ResourceUpdateSchema(
                    extra_metadata={**(existing.extra_metadata or {}), METADATA_KEY: metadata},
                    tag_names=tag_names if LINKEDIN_TAG in tag_names else [*tag_names, LINKEDIN_TAG],
                ),
            )
            log.info("LinkedIn gonderisi mevcut kaynaga baglandi: id=%d urn=%s", merged.id, post.urn)
            return ImportOutcome.MERGED, merged

        resource = self._resources.add_new_resource(
            ResourceCreateSchema(
                title=build_title(post),
                url=url,
                status=ResourceStatus.INBOX,
                content=compose_text(post) or None,
                tag_names=[LINKEDIN_TAG],
                extra_metadata={METADATA_KEY: metadata},
            )
        )
        return ImportOutcome.ADDED, resource

    def _metadata(self, post: SavedPost, other_links: list[str]) -> dict:
        return {
            "urn": post.urn,
            "post_url": post_url(post.urn),
            "author": post.author,
            "author_url": post.author_url,
            "other_links": other_links,
            "imported_at": self._clock().isoformat(),
        }
