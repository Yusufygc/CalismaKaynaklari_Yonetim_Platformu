from functools import partial

from PySide6.QtCore import Property, QCoreApplication, QObject, QTimer, Signal, Slot

from pdfkit.domain.annotations import STATUS_ORPHANED
from pdfkit.domain.labels import LABELS
from pdfkit.ui.commands import AnnotationCommands
from pdfkit.ui.jump import find_text_position, locate_target, polygon_bounds
from pdfkit.ui.library import PdfLibrary
from pdfkit.ui.models import AnnotationListModel, NoteListModel
from pdfkit.ui.notebook import notebook_items, term_item
from pdfkit.ui.reading_state import ReadingStateKeeper
from pdfkit.ui.session import DocumentSession


_FOCUS_HIGHLIGHT_MS = 2500  # derin baglantiyla acilan alintinin vurgu suresi


def _document_header(resource_id: int, document, library: PdfLibrary) -> dict:
    return {
        "resourceId": resource_id,
        "documentId": document.id,
        "fileUrl": library.file_path(document).as_uri(),
        "pageCount": document.page_count,
        "hasTextLayer": document.has_text_layer,
    }


class PdfBridge(QObject):
    """QML'in PDF okuyucu icin tek giris noktasi (`bridge.pdf`): belge acma/kapama, alinti/not modelleri ve
    yazma islemleri.

    `annotations` ve `notes` kalici tek modellerdir (belge degisince icerikleri yenilenir); sayfa katmanlari
    `pageModel(page)` / `notePageModel(page)` ile kendi sayfalarinin filtreli gorunumunu alir. Yazma
    islemleri modeli artimli gunceller; kullaniciya bildirim `notification` sinyaliyle gider."""

    currentDocumentChanged = Signal()
    revisionChanged = Signal()
    termsChanged = Signal()
    notification = Signal(str, str)  # tur (info/error), mesaj
    readingStateChanged = Signal()
    jumpTargetChanged = Signal()
    focusedAnnotationChanged = Signal()
    readingProgressChanged = Signal(int)  # kaynak kimligi: okuma durumu yazildi (kart ilerlemesi tazelenir)
    contentChanged = Signal(int)  # kaynak kimligi: alinti/not/kelime degisti (havuz, cekmece, disa aktarim tazelenir)

    def __init__(self, library: PdfLibrary, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._library = library
        self._model = AnnotationListModel(self)
        self._notes = NoteListModel(self)
        self._session = DocumentSession(library, self._model, self._notes, self)
        self._commands = AnnotationCommands(self._session, library, self.notification.emit)
        self._header: dict = {}
        self._revision = 0
        self._reading_state: dict = {}
        self._pending_jump: tuple[int, int, str, str] | None = None  # (kaynak, sayfa, uid, aranan): belge acilinca cozulur
        self._jump_target: dict = {}
        self._jump_token = 0
        self._focused_annotation = 0
        self._focus_timer = QTimer(self)
        self._focus_timer.setSingleShot(True)
        self._focus_timer.setInterval(_FOCUS_HIGHLIGHT_MS)
        self._focus_timer.timeout.connect(lambda: self._set_focused_annotation(0))
        self._reading = ReadingStateKeeper(library, self)
        self._reading.timer.timeout.connect(self._flush_reading_state)
        app = QCoreApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self._flush_reading_state)  # uygulama kapanirken son konum kaybolmasin

    # ------------------------------------------------------------------ #
    # Okuma
    # ------------------------------------------------------------------ #

    @Property(QObject, constant=True)
    def annotations(self) -> QObject:
        return self._model

    @Property(QObject, constant=True)
    def notes(self) -> QObject:
        return self._notes

    @Property(dict, notify=currentDocumentChanged)
    def currentDocument(self) -> dict:
        """Acik belgenin ozeti: {resourceId, documentId, fileUrl, pageCount, hasTextLayer}; kapaliysa {}."""
        return self._header

    @Property(list, notify=termsChanged)
    def terms(self) -> list:
        return [term_item(t) for t in self._session.terms]

    @Property(dict, notify=readingStateChanged)
    def readingState(self) -> dict:
        """Belge acilirken okuma durumu: {hasState, page, x, y, zoom}; kayit yoksa hasState=False."""
        return self._reading_state

    @Property(int, notify=revisionChanged)
    def revision(self) -> int:
        """Belge acilip kapaninca ve her basarili yazmadan sonra artar; `notebookItems` gibi turetilmis
        listelerin QML baglamalarini yeniden degerlendirmek icin kullanilir."""
        return self._revision

    @Property(dict, notify=jumpTargetChanged)
    def jumpTarget(self) -> dict:
        """Derin baglantiyla istenen atlama: {token, page, x, y, annotationId}; yoksa {}. `token` her istekte artar
        (ayni hedefe tekrar atlanabilsin)."""
        return self._jump_target

    @Property(int, notify=focusedAnnotationChanged)
    def focusedAnnotationId(self) -> int:
        """Derin baglantiyla acilan ve kisa sure vurgulanan alinti (0 = yok)."""
        return self._focused_annotation

    @Slot(int, int, str)
    def requestJump(self, resource_id: int, page: int, ann_uid: str) -> None:
        """`resource_id` kaynaginin belgesinde `page` (0 tabanli; -1 = belirtilmedi) sayfasina ya da `ann_uid`
        kimlikli alinti/nota/kelimeye gitmeyi ister. Belge zaten aciksa hemen, degilse `openDocument` sonrasinda
        cozulur."""
        self._request_jump(resource_id, page, ann_uid, "")

    @Slot(int, int, str)
    def requestJumpToText(self, resource_id: int, page: int, find: str) -> None:
        """`page` (0 tabanli) sayfasinda `find` metninin ilk gectigi satira gitmeyi ister (tam metin aramasi sonucu).
        Okuyucu ayrica arama cubugunu `find` ile doldurup sayfadaki eslesmeleri vurgular. Metin bulunamazsa sayfanin
        basina gidilir."""
        self._request_jump(resource_id, page, "", find)

    def _request_jump(self, resource_id: int, page: int, ann_uid: str, find: str) -> None:
        if self._header.get("resourceId") == resource_id:
            self._resolve_jump(page, ann_uid, find)
        else:
            self._pending_jump = (resource_id, page, ann_uid, find)

    def _resolve_jump(self, page: int, ann_uid: str, find: str = "") -> None:
        target = locate_target(
            page, ann_uid, find, model=self._model, notes=self._notes, session=self._session,
            find_position=partial(find_text_position, self._library, self._session),
        )
        if target is None:
            return
        self._jump_token += 1
        self._jump_target = {"token": self._jump_token, **target}
        self.jumpTargetChanged.emit()
        self._set_focused_annotation(target["annotationId"])
        if target["annotationId"]:
            self._focus_timer.start()

    def _set_focused_annotation(self, annotation_id: int) -> None:
        if annotation_id != self._focused_annotation:
            self._focused_annotation = annotation_id
            self.focusedAnnotationChanged.emit()

    @Property(int, notify=revisionChanged)
    def orphanCount(self) -> int:
        """Acik belgede konumu bulunamayan (yetim) alinti sayisi."""
        return self._model.count_with_status(STATUS_ORPHANED)

    @Property(list, notify=revisionChanged)
    def tags(self) -> list:
        """Acik belgedeki serbest alinti etiketleri: [{name, count}], cok kullanilandan aza."""
        return [{"name": name, "count": count} for name, count in self._model.tag_counts()]

    @Slot(str, str, bool, int, result="QVariantList")
    def notebookItems(self, label_key: str, tag: str, only_orphaned: bool, _revision: int = 0) -> list:
        """Yan paneldeki 'Notlarim' listesi: alintilar (istenirse tek anlam etiketine, serbest etikete ya da yalniz
        yetim olanlara gore suzulur) ve sayfa notlari, sayfa/konum sirali. Suzgec varken sayfa notlari gizlenir.
        `_revision` kullanilmaz; QML baglamasinin `revision` degisince yeniden calismasi icin gecilir."""
        return notebook_items(self._model.rows_with_rect(), self._notes.all_notes(), label_key, tag, only_orphaned)

    @Property(list, constant=True)
    def labels(self) -> list:
        return [{"key": label.key, "name": label.name, "color": label.color} for label in LABELS]

    @Slot("QVariantList", result="QVariantMap")
    def polygonBounds(self, polygons: list) -> dict:
        """QML'in `PdfSelection.geometry` (QPolygonF listesi; JS'ten okunamaz) cokgenlerinin ortak sinir kutusu:
        {x, y, width, height}; cokgen yoksa bos sozluk. Secim araci cubugu bunu secili metne binmemek icin kullanir."""
        return polygon_bounds(polygons)

    @Slot(int, result=bool)
    def openDocument(self, resource_id: int) -> bool:
        self._flush_reading_state()
        opened = self._session.open(resource_id)
        document = self._session.document
        self._load_reading_state(document.id if opened and document else None)
        # Atlama hedefi baslik yayilmadan ONCE cozulur: baslik degisince QML kayitli konuma donmeye calisir ve hedefin
        # varligini bu sinyalden once bilmelidir.
        pending, self._pending_jump = self._pending_jump, None
        if opened and pending and pending[0] == resource_id:
            self._resolve_jump(pending[1], pending[2], pending[3])
        self._set_header(_document_header(resource_id, document, self._library) if opened and document else {})
        self.termsChanged.emit()
        self._bump_revision()
        return opened

    @Slot()
    def closeDocument(self) -> None:
        # Bekleyen atlama BURADA silinmez: QML kaynak degisiminde kisa sure once kapatip sonra acar (ozellik baglamalari
        # sirayla guncellenir); atlama hedefi yeni belge acilinca tuketilir.
        self._flush_reading_state()
        self._session.close()
        self._load_reading_state(None)
        self._set_header({})
        self.termsChanged.emit()
        self._bump_revision()

    @Slot(int, result=QObject)
    def pageModel(self, page: int) -> QObject:
        return self._session.page_model(page)

    @Slot(int, result=QObject)
    def notePageModel(self, page: int) -> QObject:
        return self._session.note_page_model(page)

    @Slot(int, result=int)
    def ensureGeometry(self, page: int) -> int:
        """Sayfa gorunur olunca cagrilir; eksik geometriyi dilimler halinde hesaplar. Ilk dilimde hesaplanan sayi doner."""
        return self._session.request_geometry(page)

    # ------------------------------------------------------------------ #
    # Okuma durumu
    # ------------------------------------------------------------------ #

    @Slot(int, float, float, float, int)
    def saveReadingState(self, page: int, x: float, y: float, zoom: float, seen_page: int) -> None:
        """Kalinan yeri kaydeder: gorunumun ustundeki sayfa + sayfa ici konum + yakinlastirma; `seen_page` ilerleme
        icin gorunumun ortasindaki sayfa. Sik cagrilir; yazma 1 sn birlestirilir, belge kapanirken anında yazilir."""
        document = self._session.document
        if document is not None:
            self._reading.schedule(document.id, page, x, y, zoom, seen_page=seen_page)

    def _flush_reading_state(self) -> None:
        if self._reading.flush(write=bool(self._header)):
            self.readingProgressChanged.emit(self._header["resourceId"])

    def _load_reading_state(self, document_id: int | None) -> None:
        self._reading_state = self._reading.load(document_id)
        self.readingStateChanged.emit()

    # ------------------------------------------------------------------ #
    # Alinti
    # ------------------------------------------------------------------ #

    @Slot("QVariantMap", str, result=int)
    def addHighlight(self, selection: dict, label_key: str) -> int:
        """Secili metni alinti olarak kaydeder. `selection`: {page, fromX, fromY, toX, toY} (sayfa noktasi uzayi).
        Ayni metin zaten alintiliysa yeni kayit olusturmaz, anlam etiketini gunceller. Alinti kimligi ya da 0."""
        return self._changed(self._commands.add_highlight(selection, label_key))

    @Slot(int, str, result=bool)
    def setLabel(self, annotation_id: int, label_key: str) -> bool:
        return self._changed(self._commands.set_label(annotation_id, label_key))

    @Slot(int, str, result=bool)
    def setComment(self, annotation_id: int, comment: str) -> bool:
        return self._changed(self._commands.set_comment(annotation_id, comment))

    @Slot(int, "QVariantList", result=bool)
    def setTags(self, annotation_id: int, tags: list) -> bool:
        return self._changed(self._commands.set_tags(annotation_id, [str(tag) for tag in tags]))

    @Slot(int, "QVariantMap", result=bool)
    def relinkAnnotation(self, annotation_id: int, selection: dict) -> bool:
        """Yetim alintiyi sayfada yeni secilen metne baglar (`selection` addHighlight ile ayni harita)."""
        return self._changed(self._commands.relink(annotation_id, selection))

    @Slot(int, result=bool)
    def deleteAnnotation(self, annotation_id: int) -> bool:
        return self._changed(self._commands.delete(annotation_id))

    @Slot("QVariantList", result=int)
    def deleteAnnotations(self, annotation_ids: list) -> int:
        return self._changed(self._commands.delete_many([int(i) for i in annotation_ids]))

    # ------------------------------------------------------------------ #
    # Sayfa notu
    # ------------------------------------------------------------------ #

    @Slot(int, float, float, str, result=int)
    def addNote(self, page: int, x: float, y: float, text: str) -> int:
        return self._changed(self._commands.add_note(page, x, y, text))

    @Slot(int, str, result=bool)
    def updateNote(self, note_id: int, text: str) -> bool:
        return self._changed(self._commands.update_note(note_id, text))

    @Slot(int, result=bool)
    def deleteNote(self, note_id: int) -> bool:
        return self._changed(self._commands.delete_note(note_id))

    # ------------------------------------------------------------------ #
    # Kelime
    # ------------------------------------------------------------------ #

    @Slot("QVariantMap", str, result=int)
    def addTerm(self, selection: dict, translation: str) -> int:
        """Secili kelimeyi, gectigi cumleyle birlikte kelime havuzuna ekler. Kelime kimligi ya da 0."""
        term_id = self._commands.add_term(selection, translation)
        if term_id:
            self.termsChanged.emit()
        return self._changed(term_id)

    @Slot(int, result=bool)
    def deleteTerm(self, term_id: int) -> bool:
        deleted = self._commands.delete_term(term_id)
        if deleted:
            self.termsChanged.emit()
        return self._changed(deleted)

    # ------------------------------------------------------------------ #

    def _changed(self, result):
        """Basarili (sifir olmayan / True) yazma sonrasi `contentChanged` yayar; sonucu aynen dondurur."""
        if result and self._header:
            self._bump_revision()
            self.contentChanged.emit(self._header["resourceId"])
        return result

    def _bump_revision(self) -> None:
        self._revision += 1
        self.revisionChanged.emit()

    def _set_header(self, header: dict) -> None:
        if header != self._header:
            self._header = header
            self.currentDocumentChanged.emit()
