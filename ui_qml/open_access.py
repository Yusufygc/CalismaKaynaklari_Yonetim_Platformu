"""Acik erisimli PDF kopyasi aramasi (yayinci sayfasi okunamayan DOI'li/akademik kaynak icin).

Durum kaynak basina tutulur: "searching" | "none" | "found". Bulunan adres kaynagin `oa_pdf_url` alanina yazilir;
okuyucunun ne yapacagina (`found` sinyali) `ReaderBridge` karar verir."""
from typing import Any

from PySide6.QtCore import QObject, Signal

from workers import OpenAccessWorker


class OpenAccessFinder(QObject):
    changed = Signal(int)  # kaynak kimligi: arama durumu degisti
    found = Signal(int, str)  # kaynak kimligi, PDF adresi (kayda yazildi)

    def __init__(self, ctx: Any, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self._state: dict[int, str] = {}

    def state(self, resource_id: int) -> str | None:
        return self._state.get(resource_id)

    def forget(self, resource_id: int) -> None:
        self._state.pop(resource_id, None)

    def start(self, resource_id: int, doi: str, title: str) -> None:
        if self._state.get(resource_id) == "searching":
            return
        self._state[resource_id] = "searching"
        self.changed.emit(resource_id)
        worker = OpenAccessWorker(resource_id, doi, title)
        worker.signals.finished.connect(self._on_result)  # bagli metot: sonuc ana thread'de islenir
        self._ctx.thread_pool.start(worker)

    def _on_result(self, resource_id: int, pdf_url: str | None) -> None:
        resources = self._ctx.controllers.resources
        if not pdf_url or resources.get_resource(resource_id) is None:
            self._state[resource_id] = "none"
            self.changed.emit(resource_id)
            return
        self._state[resource_id] = "found"
        resources.merge_metadata(resource_id, {"oa_pdf_url": pdf_url})
        self._ctx.pdf_files.clear_failed(resource_id)
        self.found.emit(resource_id, pdf_url)
        self.changed.emit(resource_id)
