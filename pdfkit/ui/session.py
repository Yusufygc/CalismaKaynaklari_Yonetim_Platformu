from PySide6.QtCore import QObject

from core.logger import log
from pdfkit.domain.annotations import Term
from pdfkit.domain.models import Document
from pdfkit.ui.library import PdfLibrary
from pdfkit.ui.models import AnnotationListModel, NoteListModel


class DocumentSession(QObject):
    """Acik belge: metadata + alinti/not/kelime modelleri (goruntuleme PDF.js tarafindadir).

    Qt nesneleri yalnizca UI thread'inde kullanilir."""

    def __init__(
        self,
        library: PdfLibrary,
        model: AnnotationListModel,
        notes_model: NoteListModel | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._library = library
        self._model = model
        self._notes_model = notes_model if notes_model is not None else NoteListModel(self)
        self._terms: list[Term] = []
        self._document: Document | None = None

    @property
    def document(self) -> Document | None:
        return self._document

    @property
    def is_open(self) -> bool:
        return self._document is not None

    @property
    def annotations_model(self) -> AnnotationListModel:
        return self._model

    @property
    def notes_model(self) -> NoteListModel:
        return self._notes_model

    @property
    def terms(self) -> list[Term]:
        return self._terms

    def reload_terms(self) -> None:
        self._terms = self._library.annotations().list_terms(self._document.id) if self._document else []

    def open(self, resource_id: int) -> bool:
        """Kaynagin PDF belgesini acar ve alinti/not/kelimelerini modele yukler. Belge yoksa/dosya bulunamazsa False."""
        self.close()
        document = self._library.documents().document_for_resource(resource_id)
        if document is None:
            return False
        if not self._library.file_path(document).is_file():
            log.warning("Belge dosyasi bulunamadi: %s", document.rel_path)
            return False
        self._document = document
        service = self._library.annotations()
        self._model.set_annotations(service.list_highlights(document.id))
        self._notes_model.set_notes(service.list_notes(document.id))
        self.reload_terms()
        return True

    def close(self) -> None:
        self._model.clear()
        self._notes_model.clear()
        self._terms = []
        self._document = None
