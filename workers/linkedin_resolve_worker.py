from typing import Callable

from PySide6.QtCore import QObject, QRunnable, Signal

from core.logger import log
from utils.linkedin_utils import resolve_short_link


class LinkedInResolveWorkerSignals(QObject):
    finished = Signal(list)


class LinkedInResolveWorker(QRunnable):
    """Gonderilerdeki `lnkd.in` kisa baglantilarini arka planda cozer (ag istegi UI thread'ini bloklamasin)."""

    def __init__(self, posts: list[dict], resolver: Callable[[str], str] = resolve_short_link) -> None:
        super().__init__()
        self._posts = posts
        self._resolver = resolver
        self.signals = LinkedInResolveWorkerSignals()

    def _resolve(self, url: str) -> str:
        try:
            return self._resolver(url)
        except Exception:
            log.exception("Baglanti cozulemedi: %s", url)
            return url

    def run(self) -> None:
        resolved = [{**post, "links": [self._resolve(link) for link in post.get("links") or []]} for post in self._posts]
        self.signals.finished.emit(resolved)
