"""Zotero tarzı tek kapı içerik alımı: kimlik (DOI/arXiv/ISBN/PMID) ile ekleme,
mevcut kaynağa PDF bağlama ve toplu PDF / klasör / BibTeX / RIS içe aktarma.

Çalışma anında `models` veya `sqlalchemy` import etmez (katman kuralı)."""
from collections import deque
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot

from core.constants.strings import AppStrings
from pdfkit.api import ImportOutcome, parse_identifier
from services.bib_import_service import parse_bibliography_file
from services.metadata_autofill import fill_missing, titles_conflict
from ui_qml.context import BridgeContext
from workers import IdentifierResolveWorker, PaperMetadataWorker

if TYPE_CHECKING:
    from ui_qml.bridges.library_bridge import LibraryBridge
    from ui_qml.bridges.reader_bridge import ReaderBridge

_BIB_SUFFIXES = (".bib", ".bibtex", ".ris")


def _to_local_path(raw_url: str) -> Path:
    parsed = QUrl(str(raw_url))
    return Path(parsed.toLocalFile() or str(raw_url))


def _collect_paths(urls: list) -> tuple[list[Path], list[Path]]:
    """Verilen URL/yol listesinden (pdf_dosyalari, bib_ris_dosyalari) ayirir; klasorleri ozyinelemeli tarar."""
    pdfs: list[Path] = []
    bibs: list[Path] = []
    for raw in urls or []:
        path = _to_local_path(raw)
        if path.is_dir():
            pdfs.extend(sorted(p for p in path.rglob("*.pdf") if p.is_file()))
            continue
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            pdfs.append(path)
        elif suffix in _BIB_SUFFIXES:
            bibs.append(path)
    return pdfs, bibs


def _paper_payload(paper, options: dict) -> dict:
    category_id = int(options.get("category_id") or 0) or None
    return {
        "title": (paper.title or "").strip() or "(Başlık yok)",
        "url": paper.url or None,
        "category_id": category_id,
        "status": str(options.get("status") or "INBOX"),
        "priority": int(options.get("priority") or 2),
        "content": None,
        "tag_names": [],
        "extra_metadata": paper.to_metadata(),
    }


def _bib_payload(entry) -> dict:
    return {
        "title": entry.title.strip() or "(Başlık yok)",
        "url": entry.url or None,
        "category_id": None,
        "status": "INBOX",
        "priority": 2,
        "content": None,
        "tag_names": list(entry.tags),
        "extra_metadata": entry.to_metadata(),
    }


def _classify(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    parsed = parse_identifier(text)
    if parsed is not None:
        return parsed[0]
    if text.lower().startswith(("http://", "https://")):
        return "url"
    return ""


class _BatchPdfQueue:
    """Toplu PDF aktarım sırasını yönetir; her dosya bittiğinde bir sonrakini başlatır ve özet döner."""

    def __init__(self, pdf_library) -> None:
        self._pdf_library = pdf_library
        self._queue: deque[Path] = deque()
        self.done = 0
        self.total = 0
        self.added = 0
        self.skipped = 0
        self.failed = 0
        self.in_flight = False

    @property
    def running(self) -> bool:
        return self.total > 0 and self.done < self.total

    def enqueue(self, pdfs: list[Path]) -> None:
        if not self.running:
            self.done = self.total = self.added = self.skipped = self.failed = 0
        self._queue.extend(pdfs)
        self.total += len(pdfs)
        self.pump()

    def pump(self) -> None:
        if self.in_flight or not self._queue:
            return
        self.in_flight = True
        self._pdf_library.import_local(self._queue.popleft())

    def record(self, status: str) -> str | None:
        if not self.in_flight:
            return None
        self.in_flight = False
        self.done += 1
        if status == "created":
            self.added += 1
        elif status == "duplicate":
            self.skipped += 1
        else:
            self.failed += 1
        if self._queue:
            self.pump()
            return None
        summary = AppStrings.NOTIFICATION_BATCH_IMPORT_SUMMARY_FMT.format(
            added=self.added, skipped=self.skipped, failed=self.failed
        )
        self.done = self.total = 0
        return summary


class IntakeBridge(QObject):
    """Tek kapı akademik içerik alımı (`bridge.library.intake`)."""

    identifierResolved = Signal(bool, int)  # basarili mi, kaynak kimligi
    pdfAttached = Signal(int, bool)  # kaynak kimligi, basarili mi
    batchProgressChanged = Signal()
    resolvingChanged = Signal(bool)

    def __init__(
        self,
        ctx: BridgeContext,
        library: "LibraryBridge",
        reader: "ReaderBridge",
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self._library = library
        self._reader = reader
        self._resolving = False
        self._batch = _BatchPdfQueue(ctx.pdf_library)
        ctx.pdf_library.importFinished.connect(self._on_batch_import_item)
        ctx.pdf_library.attachFinished.connect(self._on_attach_finished)

    # ------------------------------------------------------------------ #
    # Properties
    # ------------------------------------------------------------------ #

    @Property(bool, notify=resolvingChanged)
    def isResolving(self) -> bool:
        return self._resolving

    @Property(bool, notify=batchProgressChanged)
    def isBatchRunning(self) -> bool:
        return self._batch.running

    @Property(int, notify=batchProgressChanged)
    def batchDone(self) -> int:
        return self._batch.done

    @Property(int, notify=batchProgressChanged)
    def batchTotal(self) -> int:
        return self._batch.total

    # ------------------------------------------------------------------ #
    # Kimlik ile ekleme (DOI / arXiv / ISBN / PMID)
    # ------------------------------------------------------------------ #

    @Slot(str, result=str)
    def classifyInput(self, raw: str) -> str:
        """Girdiyi 'doi' | 'arxiv' | 'isbn' | 'pmid' | 'url' | '' olarak siniflandirir."""
        return _classify(raw)

    @Slot(str, int, str, int)
    def addByIdentifier(self, raw: str, category_id: int = 0, status: str = "INBOX", priority: int = 2) -> None:
        text = (raw or "").strip()
        if parse_identifier(text) is None:
            self._ctx.notify.error(AppStrings.NOTIFICATION_IDENTIFIER_NOT_FOUND)
            self.identifierResolved.emit(False, 0)
            return
        self._resolving = True
        self.resolvingChanged.emit(True)
        options = {"category_id": category_id, "status": status, "priority": priority}
        worker = IdentifierResolveWorker(text, options)
        worker.signals.finished.connect(self._on_identifier_resolved)
        self._ctx.thread_pool.start(worker)

    def _on_identifier_resolved(self, paper, options: dict, error: str) -> None:
        self._resolving = False
        self.resolvingChanged.emit(False)
        if error:
            self._ctx.notify.error(AppStrings.NOTIFICATION_IDENTIFIER_FAILED)
            self.identifierResolved.emit(False, 0)
            return
        if paper is None:
            self._ctx.notify.info(AppStrings.NOTIFICATION_IDENTIFIER_NOT_FOUND)
            self.identifierResolved.emit(False, 0)
            return
        existing_id = self._ctx.library_index.get().find(paper.doi, paper.openalex_id)
        if existing_id:
            self._ctx.notify.info(AppStrings.NOTIFICATION_MARKET_DUPLICATE_FMT.format(title=paper.title))
            self._library.selectResource(existing_id)
            self.identifierResolved.emit(True, existing_id)
            return
        res = self._ctx.controllers.resources.add_resource(_paper_payload(paper, options))
        if res is None:
            self.identifierResolved.emit(False, 0)
            return
        self._library.reload()
        self._library.selectResource(res.id)
        if self._ctx.pdf_files.remote_pdf_url(res):
            self._ctx.pdf_files.start_download(res)
        elif res.url:
            self._ctx.extractor.schedule(res.id, res.url)
        self._ctx.notify.info(AppStrings.NOTIFICATION_MARKET_SAVED_FMT.format(title=res.title))
        self.identifierResolved.emit(True, res.id)

    # ------------------------------------------------------------------ #
    # Mevcut kaynağa PDF bağlama
    # ------------------------------------------------------------------ #

    @Slot(int, str)
    def attachPdf(self, resource_id: int, file_url: str) -> None:
        local_path = _to_local_path(file_url)
        if resource_id <= 0 or local_path.suffix.lower() != ".pdf" or not local_path.is_file():
            self._ctx.notify.error(AppStrings.NOTIFICATION_PDF_IMPORT_INVALID)
            self.pdfAttached.emit(resource_id, False)
            return
        self._ctx.pdf_library.attach_local(resource_id, local_path)

    def _on_attach_finished(self, resource_id: int, outcome: ImportOutcome) -> None:
        if outcome.status != "attached" or outcome.document is None:
            msg = (
                AppStrings.NOTIFICATION_PDF_IMPORT_INVALID
                if outcome.status == "invalid"
                else AppStrings.NOTIFICATION_PDF_IMPORT_FAILED
            )
            self._ctx.notify.error(msg)
            self.pdfAttached.emit(resource_id, False)
            return
        stored_path = self._ctx.pdf_library.file_path(outcome.document)
        res = self._ctx.controllers.resources.merge_metadata(resource_id, {"local_pdf": str(stored_path)})
        if res is None:
            self.pdfAttached.emit(resource_id, False)
            return
        self._ctx.pdf_files.clear_failed(resource_id)
        self._library.reload()
        self._library.update_selected_if_matches(resource_id)
        self._ctx.notify.info(AppStrings.NOTIFICATION_PDF_ATTACHED_FMT.format(title=res.title))
        self._after_attached_inspection(resource_id, outcome.inspection)
        if self._reader.currentReaderResource.get("id") == resource_id:
            self._reader.openReader(resource_id)
        self.pdfAttached.emit(resource_id, True)

    def _after_attached_inspection(self, resource_id: int, inspection) -> None:
        if inspection is None:
            return
        if not inspection.has_text_layer:
            self._ctx.notify.info(AppStrings.NOTIFICATION_PDF_NO_TEXT_LAYER)
        has_identifier = bool(inspection.doi or inspection.arxiv_id or inspection.isbn)
        if has_identifier and self._ctx.auto_metadata_enabled():
            worker = PaperMetadataWorker(
                resource_id, inspection.doi, None,
                arxiv_id=inspection.arxiv_id, isbn=inspection.isbn,
            )
            worker.signals.finished.connect(self._on_attach_metadata_found)
            self._ctx.thread_pool.start(worker)

    def _on_attach_metadata_found(self, resource_id: int, paper, error: str) -> None:
        if error or paper is None:
            return
        res = self._ctx.controllers.resources.get_resource(resource_id)
        if res is None or titles_conflict(res.title, paper.title):
            return
        merged, added = fill_missing(res.extra_metadata or {}, paper.to_metadata())
        if added:
            self._ctx.controllers.resources.update_resource(resource_id, {"extra_metadata": merged})
            self._library.reload()
            self._library.update_selected_if_matches(resource_id)
            self._reader.refresh_if_open(resource_id)

    # ------------------------------------------------------------------ #
    # Toplu PDF / klasör / BibTeX / RIS içe aktarma
    # ------------------------------------------------------------------ #

    @Slot("QVariantList")
    def importPaths(self, urls: list) -> None:
        pdfs, bibs = _collect_paths(urls)
        for bib in bibs:
            self._import_bib_file(bib)
        if pdfs:
            self._batch.enqueue(pdfs)
            self.batchProgressChanged.emit()

    @Slot(str)
    def importFolder(self, folder_url: str) -> None:
        self.importPaths([folder_url])

    @Slot(str)
    def importBibliography(self, file_url: str) -> None:
        self.importPaths([file_url])

    def _import_bib_file(self, path: Path) -> None:
        entries = parse_bibliography_file(path)
        if not entries:
            self._ctx.notify.info(AppStrings.NOTIFICATION_BIB_EMPTY)
            return
        index = self._ctx.library_index.get()
        added, skipped = 0, 0
        with self._library.suspend_events():
            for entry in entries:
                if entry.doi and index.find(entry.doi, None):
                    skipped += 1
                    continue
                res = self._ctx.controllers.resources.add_resource(_bib_payload(entry))
                if res is None:
                    continue
                index.add(res.id, entry.doi, None)
                added += 1
        if added:
            self._library.reload()
        self._ctx.notify.info(AppStrings.NOTIFICATION_BIB_IMPORTED_FMT.format(added=added, skipped=skipped))

    def _on_batch_import_item(self, outcome: ImportOutcome) -> None:
        if not self._batch.in_flight:
            return
        summary = self._batch.record(outcome.status)
        self.batchProgressChanged.emit()
        if summary is not None:
            self._ctx.notify.info(summary)
