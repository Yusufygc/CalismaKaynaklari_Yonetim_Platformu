import faulthandler
import sys
import threading
from pathlib import Path

# Dev modunda proje kökünü sys.path'e ekle. Frozen exe'de PyInstaller
# bundle'ı kendi çözer, ek yol enjeksiyonu hatalı path'lere yol açabilir.
if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import QCoreApplication, QThreadPool
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtWebEngineQuick import QtWebEngineQuick
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from core.config import settings
from core.fonts import register_bundled_fonts
from core.logger import install_qt_message_handler, log
from core.paths import pdf_storage_dir, resource_path, user_data_dir
from core.single_instance import (
    ACTIVATE_MESSAGE,
    SYNC_TELEGRAM_MESSAGE,
    SingleInstance,
    default_name,
    send_message,
)
from core.user_settings import UserSettings, default_settings_path
from services.pdf_storage_service import PdfStorageService
from services.telegram_sync_service import run_headless_telegram_sync
from services.update_service import cleanup_update_dir
from ui_qml.bridge import QmlBridge
from ui_qml.context import Controllers
from ui_qml.image_provider import IconImageProvider
from ui_qml.network_factory import install_http1_network_factory
from ui_qml.pdf_thumb_provider import PdfThumbImageProvider
from ui_qml.pdf_web_scheme import register_pdf_scheme
from utils.db_utils import get_session, init_db, snapshot_database_daily


_FAULT_LOG_HANDLE = None


def _enable_faulthandler(crash_log_path: Path | None = None) -> Path | None:
    """Native cokmelerde (PySide6/WebEngine/pypdfium2) C-seviyesi izi `crash.log`'a yazar."""
    global _FAULT_LOG_HANDLE
    target = Path(crash_log_path) if crash_log_path is not None else Path(settings.LOG_FILE).with_name("crash.log")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        handle = target.open("a", encoding="utf-8")
        faulthandler.enable(file=handle, all_threads=True)
    except OSError:
        log.warning("Faulthandler acilamadi: %s", target, exc_info=True)
        return None
    if _FAULT_LOG_HANDLE is not None and _FAULT_LOG_HANDLE is not handle:
        _FAULT_LOG_HANDLE.close()
    _FAULT_LOG_HANDLE = handle
    return target


def _install_global_exception_hook() -> None:
    """Son çare güvenlik ağı: `PKMBaseError` dışındaki, servis/controller
    katmanının hiç beklemediği bir hata (örn. gerçek bir programlama hatası)
    olursa PySide6 bunu sessizce stderr'e yazıp yutuyordu -- artık tam
    traceback ile `app.log`'a da düşüyor, konsol gürültüsü kuralı bozulmadan
    (core/logger.py: konsol sadece WARNING+, dosya her şeyi tutuyor)."""

    def _hook(exc_type, exc_value, exc_tb) -> None:
        if not issubclass(exc_type, KeyboardInterrupt):
            log.critical("Yakalanmamis/beklenmeyen hata:", exc_info=(exc_type, exc_value, exc_tb))
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    def _thread_hook(args: threading.ExceptHookArgs) -> None:
        if args.exc_type is not SystemExit:
            thread_name = getattr(args.thread, "name", "?")
            log.critical(
                "Arka plan thread'inde yakalanmamis hata (%s):",
                thread_name,
                exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
            )
        threading.__excepthook__(args)

    sys.excepthook = _hook
    threading.excepthook = _thread_hook


def _install_runtime_diagnostics() -> None:
    _install_global_exception_hook()
    _enable_faulthandler()
    install_qt_message_handler()


def _create_application() -> QGuiApplication:
    # Windows görev çubuğunda uygulamanın kendi kimliği ve ikonuyla gruplanması için AppUserModelID
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("KaynakYonetimPlatformu.PKM.1.0.0")
        except Exception:
            log.warning("AppUserModelID ayarlanamadi", exc_info=True)

    # Native (Windows) stil ComboBox/Popup gibi kontrollerin background/contentItem
    # ozellestirmesini yok sayip OS'un kendi acik renkli dropdown'unu gosteriyordu
    # (koyu temayla cakisiyordu). Basic stil tum ozellestirmeleri uyguluyor.
    QQuickStyle.setStyle("Basic")

    # `pkm-pdf://` ozel semasi ve WebEngine (PDF.js okuyucu) uygulama nesnesinden once baslatilmali.
    register_pdf_scheme()
    QtWebEngineQuick.initialize()

    app = QGuiApplication(sys.argv)
    app.setApplicationName("Kaynak Yönetim Platformu")
    app.setOrganizationName("PKM")

    # Pencere başlığı ve görev çubuğu ikonu
    icon_ico = resource_path("assets/icon.ico")
    icon_png = resource_path("assets/icon.png")
    if icon_ico.exists():
        app.setWindowIcon(QIcon(str(icon_ico)))
    elif icon_png.exists():
        app.setWindowIcon(QIcon(str(icon_png)))

    # Uygulamayla gelen yazi tipleri (Ayarlar > Gorunum): QML motoru yuklenmeden once kaydedilir.
    register_bundled_fonts()
    return app


def _create_engine(bridge: QmlBridge) -> QQmlApplicationEngine:
    """QML motorunu kurar ve `main.qml`'i yukler (ikon saglayici, import yolu, `bridge` context'i)."""
    engine = QQmlApplicationEngine()
    install_http1_network_factory(engine)
    engine.addImageProvider("icon", IconImageProvider())  # qtawesome: image://icon/...
    engine.addImageProvider("pdfthumb", PdfThumbImageProvider(bridge.ctx.pdf_paths))

    qml_dir = resource_path("qml")
    engine.addImportPath(str(qml_dir))
    engine.rootContext().setContextProperty("bridge", bridge)
    engine.load(str(qml_dir / "main.qml"))
    return engine


def _claim_single_instance() -> SingleInstance:
    """Tek ornek: ikinci baslatma calisan ornegi one getirip kapanir; bu ayni
    SQLite dosyasinin iki surecte birlikte acilmasini da onler."""
    if send_message(default_name(), ACTIVATE_MESSAGE):
        log.info("Uygulama zaten calisiyor; istek calisan ornege iletildi.")
        sys.exit(0)
    instance = SingleInstance()
    if not instance.listen():
        log.warning("Tek ornek sunucusu baslatilamadi: %s", instance.name)
    return instance


def _acquire_telegram_lock(lock_path: Path):
    """Ayni anda iki headless senkronizasyon surecinin calismasini onler."""
    handle = lock_path.open("a+b")
    try:
        if sys.platform == "win32":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        handle.close()
        return None
    return handle


def _release_telegram_lock(handle) -> None:
    try:
        if sys.platform == "win32":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    except OSError:
        pass
    finally:
        handle.close()


def _run_headless_telegram_sync() -> int:
    """GUI/WebEngine acmadan bekleyen Telegram ogelerini SQLite'a aktarir (`--telegram-sync`)."""
    _install_runtime_diagnostics()
    QCoreApplication(sys.argv)
    if send_message(default_name(), SYNC_TELEGRAM_MESSAGE):
        log.info("Uygulama acik; Telegram esitleme istegi calisan ornege iletildi.")
        return 0
    lock = _acquire_telegram_lock(user_data_dir() / "telegram_sync.lock")
    if lock is None:
        log.info("Baska bir Telegram esitleme sureci zaten calisiyor.")
        return 0
    session = None
    try:
        init_db()
        session = get_session()
        report = run_headless_telegram_sync(session, UserSettings(default_settings_path()), pdf_storage_dir())
        if report is not None:
            log.info("Headless Telegram esitlemesi tamamlandi: %s", report.summary_text())
        return 0
    except Exception:
        log.exception("Headless Telegram esitlemesi basarisiz.")
        return 1
    finally:
        if session is not None:
            session.close()
        _release_telegram_lock(lock)


def _handle_instance_message(message: str, bridge: QmlBridge) -> None:
    if message == SYNC_TELEGRAM_MESSAGE:
        bridge.settings.telegram.syncNow(False)
        return
    bridge.windowActivationRequested.emit()


def main() -> None:
    if "--telegram-sync" in sys.argv[1:]:
        sys.exit(_run_headless_telegram_sync())
    _install_runtime_diagnostics()
    app = _create_application()
    log.info("Uygulama baslatiliyor (QML Arayuzu)...")
    instance = _claim_single_instance()

    init_db()
    snapshot_database_daily()
    session = get_session()
    controllers = Controllers.build(session)
    # Onceki oturumda Windows dosya kilidi yuzunden silinememis PDF'leri temizle.
    PdfStorageService(pdf_storage_dir()).sweep_orphans(controllers.resources.load_resources_with_filters({}))
    cleanup_update_dir()  # eski/yarim guncelleme indirmeleri %TEMP%'te birikmesin (denetim kapali olsa da)
    bridge = QmlBridge(controllers=controllers)
    engine = _create_engine(bridge)

    # Yok etme sirasi onemli (motor -> bridge -> oturum), bu yuzden `del`ler burada, helper'da degil.
    if not engine.rootObjects():
        log.error("QML ana penceresi yuklenemedi!")
        del engine
        del bridge
        session.close()
        sys.exit(-1)

    log.info("QML Arayuzu basariyla calisiyor.")
    instance.messageReceived.connect(lambda msg: _handle_instance_message(msg, bridge))
    bridge.run_startup_tasks()
    exit_code = app.exec()
    instance.close()

    # Pencere kapanirken hala calisan bir arka plan worker'i (scrape/extract/
    # market-search) varsa, onu bitene kadar bekle -- aksi halde worker daha
    # sonra artik yok edilmis bridge'e sinyal atmaya calisip "Internal C++
    # object already deleted" hatasi/kararsizligina yol acabiliyordu.
    bridge.ctx.text_indexer.cancel()  # calisan metin cikarimi sayfalar arasinda durur; yarim dizin sonraki acilista yeniden yapilir
    QThreadPool.globalInstance().waitForDone(5000)

    del engine
    del bridge
    session.close()
    log.info("Uygulama kapatildi.")
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
