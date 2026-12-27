"""Kaynak formu (ekle/duzenle) yardimcilari: form verisini controller yukune cevirme ve duzenleme oncesi/sonrasi
yerel PDF temizligi."""
from dataclasses import dataclass, field

from core.constants.strings import AppStrings
from models import Resource, ResourceStatus
from services.tag_service import TagService
from services.workspace import WORKSPACE_ACADEMIC, WORKSPACE_GENERAL
from ui_qml.context import BridgeContext


@dataclass
class PreviousResource:
    """Duzenlemeden onceki kaynagin temizlik icin gereken bilgileri."""

    url: str | None = None
    pdf_urls: list[str] = field(default_factory=list)
    had_local_pdf: bool = False


class ResourceFormHandler:
    def __init__(self, ctx: BridgeContext) -> None:
        self._ctx = ctx

    def parse_payload(self, data: dict, workspace_mode: str = WORKSPACE_GENERAL) -> dict | None:
        """Form verisini controller yukune cevirir; gecersiz sayisal alanda bildirim verip None doner."""
        status = ResourceStatus.__members__.get(data.get("status", "INBOX"), ResourceStatus.INBOX)
        try:
            category_id = int(data["category_id"]) if data.get("category_id") else None
            priority = int(data.get("priority", 2))
        except (TypeError, ValueError):
            self._ctx.notify.error(AppStrings.NOTIFICATION_INVALID_FORM_DATA)
            return None
        payload = {
            "title": data.get("title", "").strip(),
            "url": data.get("url", "").strip() or None,
            "category_id": category_id,
            "status": status,
            "priority": priority,
            "content": data.get("content", ""),
            "tag_names": self._tag_names(data),
        }
        if not data.get("id") and workspace_mode == WORKSPACE_ACADEMIC:
            payload["extra_metadata"] = {"workspace": WORKSPACE_ACADEMIC}
        return payload

    def find_duplicate_title(self, url: str, exclude_id: int = 0) -> str:
        """Ayni adrese sahip baska bir kaynagin basligi (bellek ici indeksten O(1)); yoksa bos dizge."""
        hit = self._ctx.library_index.get().find_url(url, exclude_id)
        return hit[1] if hit else ""

    def find_duplicate(self, url: str, exclude_id: int = 0) -> Resource | None:
        """Ayni adrese (bkz. `normalize_url`) sahip baska bir kaynak; yoksa None."""
        hit = self._ctx.library_index.get().find_url(url, exclude_id)
        if hit is None:
            return None
        return self._ctx.controllers.resources.get_resource(hit[0])

    def _tag_names(self, data: dict) -> list[str]:
        if "tag_names" in data:
            return [str(t) for t in data["tag_names"]]
        selected_ids = set(data.get("tag_ids") or [])
        return [t.name for t in TagService(self._ctx.controllers.session).get_all() if t.id in selected_ids]

    def snapshot(self, resource_id: int) -> PreviousResource:
        """Duzenlemeden onceki URL/yerel PDF bilgisi (URL degisirse eski dosyalar temizlensin diye)."""
        old = self._ctx.controllers.resources.get_resource(resource_id)
        if old is None:
            return PreviousResource()
        return PreviousResource(
            url=old.url,
            pdf_urls=self._ctx.pdf_files.owned_pdf_urls(old),
            had_local_pdf="local_pdf" in (old.extra_metadata or {}),
        )

    def cleanup_replaced_url(self, previous: PreviousResource, res: Resource) -> None:
        """Duzenlemede URL degistiyse/kaldirildiysa, eski URL bizim kopyaladigimiz bir yerel PDF'e
        isaret ediyorsa dosyasi/onbellek girdisi oksuz kalirdi."""
        if not previous.url or previous.url == (res.url or None):
            return
        for pdf_url in previous.pdf_urls:
            self._ctx.pdf_files.cleanup_local_pdf(pdf_url)
        self._ctx.pdf_files.clear_failed(res.id)
        if previous.had_local_pdf:
            metadata = {k: v for k, v in (res.extra_metadata or {}).items() if k != "local_pdf"}
            self._ctx.controllers.resources.update_resource(res.id, {"extra_metadata": metadata})
