from PySide6.QtCore import QObject, QRunnable, Signal

from core.logger import log
from services.identifier_resolver import IdentifierResolver
from services.paper_market_service import PaperMarketService
from workers.emit import emit_safely


class PaperMetadataWorkerSignals(QObject):
    # resource_id, PaperResult | None, hata mesaji ("" = hata yok; None sonuc + bos hata = bulunamadi)
    finished = Signal(int, object, str)


class PaperMetadataWorker(QRunnable):
    """Bir kaynagin akademik bilgilerini getirir: yalniz DOI/baslik varsa OpenAlex, arXiv/ISBN varsa cok kaynakli cozucu."""

    def __init__(
        self,
        resource_id: int,
        doi: str | None,
        title: str | None,
        arxiv_id: str | None = None,
        isbn: str | None = None,
    ) -> None:
        super().__init__()
        self._resource_id = resource_id
        self._doi = doi
        self._title = title
        self._arxiv_id = arxiv_id
        self._isbn = isbn
        self.signals = PaperMetadataWorkerSignals()

    def run(self) -> None:
        paper, error = None, ""
        try:
            market = PaperMarketService()
            if self._arxiv_id or self._isbn:
                paper = IdentifierResolver(market=market).resolve_for_pdf(
                    doi=self._doi, arxiv_id=self._arxiv_id, isbn=self._isbn, title=self._title
                )
            else:
                paper = market.find_paper_strict(doi=self._doi, title=self._title)
        except Exception as exc:
            log.exception("Makale bilgisi getirme worker'i basarisiz: id=%d", self._resource_id)
            error = str(exc) or exc.__class__.__name__
        emit_safely(self.signals, "finished", self._resource_id, paper, error)
