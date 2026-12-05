from PySide6.QtCore import QObject, QRunnable, Signal

from core.logger import log
from services.article_extraction_service import ArticleExtractionService
from workers.emit import emit_safely


class ExtractWorkerSignals(QObject):
    finished = Signal(int, object)  # resource_id, str | None
    pdfDetected = Signal(int)  # URL web sayfasi sanilirken aslinda bir PDF dosyasiydi


class ExtractWorker(QRunnable):
    """Makalenin zengin HTML tam metnini arka plan thread'inde çeker (UI thread'i bloklamaz)."""

    def __init__(self, resource_id: int, url: str) -> None:
        super().__init__()
        self._resource_id = resource_id
        self._url = url
        self.signals = ExtractWorkerSignals()

    def run(self) -> None:
        detected_pdf = False
        try:
            service = ArticleExtractionService()
            text = service.extract_full_text(self._url)
            detected_pdf = getattr(service, "detected_pdf", False) is True
        except Exception:
            log.exception(
                "Arka planda tam metin cikarma basarisiz: id=%d url=%s",
                self._resource_id,
                self._url,
            )
            text = None
        if detected_pdf:
            emit_safely(self.signals, "pdfDetected", self._resource_id)
        emit_safely(self.signals, "finished", self._resource_id, text)
