from PySide6.QtCore import QObject, QRunnable, Signal

from core.logger import log
from services.identifier_resolver import IdentifierResolver
from workers.emit import emit_safely


class IdentifierResolveWorkerSignals(QObject):
    # PaperResult | None, options dict, hata mesaji ("" = hata yok)
    finished = Signal(object, dict, str)


class IdentifierResolveWorker(QRunnable):
    """DOI / arXiv / ISBN / PMID girdisini arka planda akademik kunyeye ve PDF adresine cozer."""

    def __init__(self, raw_identifier: str, options: dict) -> None:
        super().__init__()
        self._raw = raw_identifier
        self._options = options
        self.signals = IdentifierResolveWorkerSignals()

    def run(self) -> None:
        paper, error = None, ""
        try:
            paper = IdentifierResolver().resolve(self._raw)
        except Exception as exc:
            log.exception("Kimlik cozumleme worker'i basarisiz: %s", self._raw)
            error = str(exc) or exc.__class__.__name__
        emit_safely(self.signals, "finished", paper, self._options, error)
