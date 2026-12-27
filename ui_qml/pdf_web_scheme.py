"""PDF.js okuyucu icin `pkm-pdf://` ozel URL sema isleyicisi ve bellek ici WebEngine profili.

`pkm-pdf://viewer/<dosya>` -> `assets/pdfviewer/` (ve `qwebchannel.js` -> Qt dahili kaynagi)
`pkm-pdf://doc/<id>.pdf` -> `pdfkit` deposundaki PDF dosyasi (`QFile` akisi ile)."""
from __future__ import annotations

import mimetypes
import threading
from pathlib import Path

from PySide6.QtCore import QBuffer, QFile, QIODevice, QObject
from PySide6.QtWebEngineCore import (
    QWebEngineUrlRequestJob,
    QWebEngineUrlScheme,
    QWebEngineUrlSchemeHandler,
)
from PySide6.QtWebEngineQuick import QQuickWebEngineProfile

from core.logger import log
from core.paths import resource_path

PDF_SCHEME = "pkm-pdf"
VIEWER_URL = f"{PDF_SCHEME}://viewer/index.html"

_MIME_OVERRIDES = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".wasm": "application/wasm",
    ".bcmap": "application/octet-stream",
    ".pfb": "application/octet-stream",
    ".ttf": "font/ttf",
    ".pdf": "application/pdf",
}

_registered = False


def register_pdf_scheme() -> None:
    """`pkm-pdf://` semasini QtWebEngineQuick.initialize() ONCESINDE bir kez kaydeder."""
    global _registered
    if _registered:
        return
    flags = (
        QWebEngineUrlScheme.Flag.SecureScheme
        | QWebEngineUrlScheme.Flag.LocalScheme
        | QWebEngineUrlScheme.Flag.LocalAccessAllowed
        | QWebEngineUrlScheme.Flag.CorsEnabled
        | QWebEngineUrlScheme.Flag.FetchApiAllowed
    )
    scheme = QWebEngineUrlScheme(PDF_SCHEME.encode("ascii"))
    scheme.setFlags(flags)
    QWebEngineUrlScheme.registerScheme(scheme)
    _registered = True


def _mime_for(path_str: str) -> bytes:
    suffix = Path(path_str).suffix.lower()
    mime = _MIME_OVERRIDES.get(suffix) or mimetypes.guess_type(path_str)[0] or "application/octet-stream"
    return mime.encode("ascii")


def _reply_bytes(job: QWebEngineUrlRequestJob, content_type: bytes, data: bytes) -> None:
    buf = QBuffer(job)  # ebeveyn job: yanit tamamlanana kadar GC tarafindan silinmez
    buf.setData(data)
    buf.open(QIODevice.OpenModeFlag.ReadOnly)
    job.reply(content_type, buf)


def _reply_file(job: QWebEngineUrlRequestJob, content_type: bytes, path: Path) -> bool:
    """Dosyayi Python bellegine kopyalamadan dogrudan `QFile` akisi olarak sunar."""
    qfile = QFile(str(path), job)  # ebeveyn job: yanit bitince otomatik kapanir ve silinir
    if not qfile.open(QIODevice.OpenModeFlag.ReadOnly):
        qfile.deleteLater()
        return False
    job.reply(content_type, qfile)
    return True


def _read_qwebchannel() -> bytes | None:
    qfile = QFile(":/qtwebchannel/qwebchannel.js")
    if not qfile.open(QIODevice.OpenModeFlag.ReadOnly):
        return None
    try:
        return bytes(qfile.readAll())
    finally:
        qfile.close()


class PdfPathRegistry:
    """Ana is parcaciginda doldurulan, IO/goruntu is parcaciklarindan guvenle okunan belge yolu kaydi."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._paths: dict[int, Path] = {}

    def register(self, doc_id: int, path: Path) -> None:
        with self._lock:
            self._paths[int(doc_id)] = path

    def get(self, doc_id: int) -> Path | None:
        with self._lock:
            return self._paths.get(int(doc_id))


class PdfSchemeHandler(QWebEngineUrlSchemeHandler):
    """PDF.js statik dosyalarini ve depo PDF'lerini dizin kacisina karsi guvenle sunar."""

    def __init__(self, pdf_paths: PdfPathRegistry, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._paths = pdf_paths
        self._viewer_root = resource_path("assets/pdfviewer").resolve()

    def requestStarted(self, job: QWebEngineUrlRequestJob) -> None:
        url = job.requestUrl()
        host = url.host().lower()
        rel = url.path().lstrip("/")
        if host == "viewer":
            self._serve_viewer(job, rel)
        elif host == "doc":
            self._serve_document(job, rel)
        else:
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)

    def _serve_viewer(self, job: QWebEngineUrlRequestJob, rel: str) -> None:
        if rel == "qwebchannel.js":
            data = _read_qwebchannel()
            if data is None:
                job.fail(QWebEngineUrlRequestJob.Error.RequestFailed)
                return
            _reply_bytes(job, b"application/javascript; charset=utf-8", data)
            return
        candidate = (self._viewer_root / (rel or "index.html")).resolve()
        if self._viewer_root not in candidate.parents or not candidate.is_file():
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
            return
        if not _reply_file(job, _mime_for(candidate.name), candidate):
            job.fail(QWebEngineUrlRequestJob.Error.RequestFailed)

    def _serve_document(self, job: QWebEngineUrlRequestJob, rel: str) -> None:
        stem = rel[:-4] if rel.lower().endswith(".pdf") else rel
        if not stem.isdigit():
            job.fail(QWebEngineUrlRequestJob.Error.UrlInvalid)
            return
        path = self._paths.get(int(stem))
        if path is None:
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
            return
        if not _reply_file(job, b"application/pdf", path):
            log.warning("PDF dosyasi acilamadi: %s", path)
            job.fail(QWebEngineUrlRequestJob.Error.RequestFailed)


def create_pdf_web_profile(pdf_paths: PdfPathRegistry, parent: QObject | None = None) -> QQuickWebEngineProfile:
    """Varsayilan off-the-record QML profiline `pkm-pdf://` isleyicisini kurar (Qt 6.9+ uyarisiz)."""
    profile = QQuickWebEngineProfile.defaultProfile()
    scheme = PDF_SCHEME.encode("ascii")
    profile.removeUrlScheme(scheme)
    handler = PdfSchemeHandler(pdf_paths, parent or profile)
    profile.installUrlSchemeHandler(scheme, handler)
    return profile
