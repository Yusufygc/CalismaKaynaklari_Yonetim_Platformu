"""PDF sayfa kucuk resimleri (`image://pdfthumb/<document_id>/<page>`) pypdfium2 uzerinden.

`PdfSidePanel` artik `QtQuick.Pdf` (`PdfPageImage`) gerektirmez."""
from __future__ import annotations

from collections import OrderedDict
import threading
from typing import TYPE_CHECKING

import pypdfium2 as pdfium
from PySide6.QtCore import QSize
from PySide6.QtGui import QImage
from PySide6.QtQuick import QQuickImageProvider

from core.logger import log
from pdfkit.infra.inspector import PDFIUM_LOCK

if TYPE_CHECKING:
    from ui_qml.pdf_web_scheme import PdfPathRegistry

_MAX_CACHE = 128
_DEFAULT_WIDTH = 220


def _render_thumbnail(path_str: str, page_index: int, target_width: int) -> QImage:
    with PDFIUM_LOCK:
        pdf = pdfium.PdfDocument(path_str)
        try:
            if page_index < 0 or page_index >= len(pdf):
                return QImage()
            page = pdf[page_index]
            try:
                width, _height = page.get_size()
                scale = max(0.1, min(2.0, target_width / width)) if width > 0 else 0.5
                bitmap = page.render(scale=scale)
                try:
                    raw = bytes(bitmap.buffer)
                    fmt = QImage.Format.Format_BGR888 if bitmap.mode == "BGR" else QImage.Format.Format_ARGB32
                    qimg = QImage(raw, bitmap.width, bitmap.height, bitmap.stride, fmt)
                    return qimg.copy()
                finally:
                    bitmap.close()
            finally:
                page.close()
        finally:
            pdf.close()


class PdfThumbImageProvider(QQuickImageProvider):
    """LRU onbellekli PDF sayfa onizleme saglayicisi (`image://pdfthumb/<docId>/<page>`)."""

    def __init__(self, pdf_paths: "PdfPathRegistry") -> None:
        super().__init__(QQuickImageProvider.ImageType.Image)
        self._paths = pdf_paths
        self._lock = threading.Lock()
        self._cache: OrderedDict[tuple[int, int, int], QImage] = OrderedDict()

    def requestImage(self, image_id: str, size: QSize, requested_size: QSize) -> QImage:
        parts = image_id.split("/")
        if len(parts) < 2 or not parts[0].isdigit() or not parts[1].isdigit():
            return QImage()
        doc_id, page_index = int(parts[0]), int(parts[1])
        width = requested_size.width() if requested_size.width() > 0 else _DEFAULT_WIDTH
        key = (doc_id, page_index, width)
        with self._lock:
            cached = self._cache.get(key)
            if cached is not None:
                self._cache.move_to_end(key)
                return cached
        path = self._paths.get(doc_id)
        if path is None:
            return QImage()
        try:
            image = _render_thumbnail(str(path), page_index, width)
        except Exception as exc:
            log.warning("PDF kucuk resim olusturulamadi (doc=%d, sayfa=%d): %s", doc_id, page_index, exc)
            return QImage()
        if not image.isNull():
            with self._lock:
                self._cache[key] = image
                self._cache.move_to_end(key)
                if len(self._cache) > _MAX_CACHE:
                    self._cache.popitem(last=False)
        return image
