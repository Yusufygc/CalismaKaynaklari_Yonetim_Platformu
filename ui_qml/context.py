"""Alt-bridge'lerin paylastigi baglam: controller'lar, is parcacigi havuzu, bildirim kanali ve ortak yardimcilar.

Composition root `QmlBridge`'dir (bkz. ui_qml/bridge.py); bagimliliklar buradan `__init__` uzerinden
verilir (DI). Testler `ctx.thread_pool`'u senkron havuzla degistirebilir.
"""
from dataclasses import dataclass

from PySide6.QtCore import QThreadPool
from sqlalchemy.orm import Session, sessionmaker

from controllers.category_controller import CategoryController
from controllers.highlight_controller import HighlightController
from controllers.linkedin_controller import LinkedInController
from controllers.resource_controller import ResourceController
from controllers.saved_search_controller import SavedSearchController
from controllers.tag_controller import TagController
from controllers.triage_controller import TriageController
from controllers.vocabulary_controller import VocabularyController
from core.events import event_bus
from core.user_settings import UserSettings, default_settings_path
from pdfkit.api import DEFAULT_VAULT_CELL_LIMIT, ImportOutcome, MatrixOptions, PdfLibrary, TextIndexer, VaultSync
from services.library_index import LibraryIndex
from services.pdf_download_service import stream_fetch
from ui_qml.full_text import FullTextExtractor
from ui_qml.notifier import Notifier
from ui_qml.pdf_catalog import ResourceCatalog
from ui_qml.pdf_files import PdfFileManager
from ui_qml.pdf_web_scheme import PdfPathRegistry
from ui_qml.serializers import ResourceSerializer

SETTING_MATRIX_COLUMNS = "matrix_columns"  # literatur matrisi sutun sirasi (anahtar listesi; yoksa varsayilan)
SETTING_MATRIX_VAULT_COLUMNS = "matrix_vault_columns"  # Obsidian `_Matris.md`'ye yazilacak sutunlar (yoksa hepsi)
SETTING_MATRIX_CELL_LIMIT = "matrix_cell_limit"  # o dosyada hucre basina en cok alinti (0 = hepsi)
SETTING_AUTO_METADATA = "auto_metadata"  # kullanici ayari: yeni PDF'in kunyesi OpenAlex'ten otomatik doldurulsun mu (varsayilan acik)
AUTO_INDEX = True  # PDF'ler ice aktarilinca/acilista tam metin dizinine kendiliginden alinir (testler kapatir)


def read_session_factory(session: Session):
    """Dosya tabanli SQLite'ta arka plan okumalari icin ayri oturum ureten fabrika; bellek ici/baska veritabaninda None
    (bellek ici SQLite'ta her baglanti ayri bos bir veritabanidir, okuma ana oturumda kalir)."""
    bind = session.get_bind()
    database = bind.url.database
    if bind.url.get_backend_name() != "sqlite" or not database or database == ":memory:" or database.startswith("file::memory:"):
        return None
    return sessionmaker(bind=bind, autoflush=False, expire_on_commit=False)


@dataclass
class Controllers:
    """UI sinirindaki controller'lar (eski `MainController` facade'inin yerine dogrudan enjekte edilir)."""

    resources: ResourceController
    categories: CategoryController
    tags: TagController
    highlights: HighlightController
    vocabulary: VocabularyController
    saved_searches: SavedSearchController
    linkedin: LinkedInController
    triage: TriageController
    session: Session

    @classmethod
    def build(cls, session: Session) -> "Controllers":
        return cls(
            resources=ResourceController(session),
            categories=CategoryController(session),
            tags=TagController(session),
            highlights=HighlightController(session),
            vocabulary=VocabularyController(session),
            saved_searches=SavedSearchController(session),
            linkedin=LinkedInController(session),
            triage=TriageController(session),
            session=session,
        )


class LibraryIndexCache:
    """Kutuphane indeksi (DOI / OpenAlex kimligi -> kaynak) onbellegi: kaynaklar degisince (olaylar
    ya da acik `invalidate`) gecersiz kilinir; boylece her arama/kayit tum kaynaklari yeniden cekmez."""

    def __init__(self, resources: ResourceController) -> None:
        self._resources = resources
        self._index: LibraryIndex | None = None
        for signal in (event_bus.resource_added, event_bus.resource_updated, event_bus.resource_deleted):
            signal.connect(self._on_resource_event)

    def _on_resource_event(self, _resource_id: int) -> None:
        self.invalidate()

    def invalidate(self) -> None:
        self._index = None

    def get(self) -> LibraryIndex:
        if self._index is None:
            self._index = LibraryIndex(self._resources.load_resources_with_filters({}))
        return self._index


class BridgeContext:
    def __init__(
        self,
        controllers: Controllers,
        thread_pool: QThreadPool | None = None,
        notifier: Notifier | None = None,
        user_settings: UserSettings | None = None,
    ) -> None:
        self.controllers = controllers
        self.user_settings = user_settings or UserSettings(default_settings_path())
        self.thread_pool = thread_pool or QThreadPool.globalInstance()
        self.notify = notifier or Notifier()
        self.pdf_paths = PdfPathRegistry()
        self.pdf_files = PdfFileManager(self)
        self.pdf_library = PdfLibrary(
            controllers.session,
            storage_dir=self.pdf_files.storage_dir,
            catalog=ResourceCatalog(controllers.resources),
            thread_pool=lambda: self.thread_pool,  # testler havuzu sonradan degistirebilir
            fetch=stream_fetch,
            read_session=read_session_factory(controllers.session),
        )
        self.pdf_library.downloadFinished.connect(self.pdf_files.on_download_finished)
        self.vault_sync = VaultSync(self.pdf_library, thread_pool=lambda: self.thread_pool)
        self.vault_sync.set_matrix_options(self.matrix_options())
        self.text_indexer = TextIndexer(self.pdf_library, thread_pool=lambda: self.thread_pool)
        if AUTO_INDEX:
            self.pdf_library.importFinished.connect(self._index_imported)
            self.pdf_library.attachFinished.connect(self._index_attached)
            self.pdf_library.downloadFinished.connect(self._index_downloaded)
            self.pdf_library.legacyAdoptionFinished.connect(lambda _count: self.text_indexer.scan())
        self.extractor = FullTextExtractor(self)
        self.library_index = LibraryIndexCache(controllers.resources)
        self.serializer = ResourceSerializer(self.pdf_files, self.pdf_library)

    def matrix_options(self) -> MatrixOptions:
        """Kullanici ayarlarindaki matris secenekleri (bozuk/eksik degerler guvenli hale getirilir)."""
        get = self.user_settings.get
        return MatrixOptions.normalized(get(SETTING_MATRIX_COLUMNS), get(SETTING_MATRIX_VAULT_COLUMNS), get(SETTING_MATRIX_CELL_LIMIT, DEFAULT_VAULT_CELL_LIMIT))

    def auto_metadata_enabled(self) -> bool:
        return self.user_settings.get(SETTING_AUTO_METADATA, True) is not False

    def _index_imported(self, outcome: ImportOutcome) -> None:
        if outcome.status == "created" and outcome.document is not None:
            self.text_indexer.enqueue(outcome.document.id)

    def _index_attached(self, _resource_id: int, outcome: ImportOutcome) -> None:
        if outcome.status == "attached" and outcome.document is not None:
            self.text_indexer.enqueue(outcome.document.id)

    def _index_downloaded(self, resource_id: int, path: object) -> None:
        if path is None:
            return
        document = self.pdf_library.documents().document_for_resource(resource_id)
        if document is not None:
            self.text_indexer.enqueue(document.id)
